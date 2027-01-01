"""
Répartition au réfectoire (spec.md BR-006, règle 2, « Restitution ») : pour l'emploi du temps EN
BASE, chaque jour et chaque service, les classes ou groupes d'élèves qui y déjeunent et combien
d'élèves — pour la vie scolaire et le service de restauration.

Même répartition que la contrainte `half_board_capacity` (half_board_capacity_penalty, Rust et
Timefold), mais avec l'affectation elle-même, pas seulement le nombre d'élèves sans place : un flot
maximal (chemins augmentants, Edmonds-Karp) entre les profils et les services où ils sont libres.
Une ligne par jour, semaine réelle (A/B seulement si l'emploi du temps alterne), service et profil ;
les élèves sans place, ou d'un profil sans service libre, ont une ligne « Sans place ». Les périodes
ne sont pas distinguées : tous les cours placés sont pris en compte, ce qui donne la journée la plus
chargée de l'année.

Avec l'équilibrage des services (paramètre HALF_BOARD_BALANCE), la répartition montrée est la plus
égale possible : chaque service est plafonné à la plus petite charge maximale qui ne laisse pas plus
d'élèves sans place (`balanced_capacities`, même calcul que `half_board_min_max_load` des moteurs).
"""
from __future__ import annotations

from collections import deque
from typing import Optional

from sqlalchemy.orm import Session

from backend.app.core.i18n import N_, _
from backend.app.core.models.base import TransientModel
from backend.app.modules.timetable_solver.models.timetable_quality import _slice


def assign_seats(units: list[tuple[int, set]], capacities: list[Optional[int]]) -> tuple[list[dict], int]:
    """
    Répartition maximale : `units` = [(places, {services libres})], `capacities` = capacité par
    service (None = illimitée). Retourne ([{service_index: places}] par unité, places non placées).
    Chemins augmentants sur un petit graphe source → unités → services → puits.
    """
    unit_count, service_count = len(units), len(capacities)
    source, sink = unit_count + service_count, unit_count + service_count + 1
    size = sink + 1
    big = sum(seats for seats, _ in units) + 1
    cap = [[0] * size for _ in range(size)]
    for u, (seats, free) in enumerate(units):
        cap[source][u] = seats
        for s in free:
            cap[u][unit_count + s] = big
    for s, capacity in enumerate(capacities):
        cap[unit_count + s][sink] = big if capacity is None else capacity
    flow = [[0] * size for _ in range(size)]
    while True:
        parent = [-1] * size
        parent[source] = source
        queue = deque([source])
        while queue and parent[sink] == -1:
            node = queue.popleft()
            for nxt in range(size):
                if parent[nxt] == -1 and cap[node][nxt] - flow[node][nxt] > 0:
                    parent[nxt] = node
                    queue.append(nxt)
        if parent[sink] == -1:
            break
        push, node = big, sink
        while node != source:
            push = min(push, cap[parent[node]][node] - flow[parent[node]][node])
            node = parent[node]
        node = sink
        while node != source:
            flow[parent[node]][node] += push
            flow[node][parent[node]] -= push
            node = parent[node]
    assignment = [{s: flow[u][unit_count + s] for s in range(service_count) if flow[u][unit_count + s] > 0} for u in range(unit_count)]
    unplaced = sum(seats for seats, _ in units) - sum(sum(a.values()) for a in assignment)
    return assignment, unplaced


def balanced_capacities(units: list[tuple[int, set]], capacities: list[Optional[int]]) -> list[Optional[int]]:
    """
    Capacités plafonnées pour une répartition la plus égale possible : la plus petite charge `c`
    telle que plafonner chaque service à `c` (sans dépasser sa capacité) ne laisse pas plus d'élèves
    sans place qu'avec les seules capacités. Recherche dichotomique sur `assign_seats`.
    """
    if len(capacities) < 2:
        return list(capacities)
    total = sum(seats for seats, free in units if free)
    if total == 0:
        return list(capacities)

    def capped(limit: int) -> list[Optional[int]]:
        return [limit if capacity is None else min(capacity, limit) for capacity in capacities]

    base = assign_seats(units, capacities)[1]
    low, high = -(-total // len(capacities)), total
    while low < high:
        middle = (low + high) // 2
        if assign_seats(units, capped(middle))[1] <= base:
            high = middle
        else:
            low = middle + 1
    return capped(low)


class HalfBoardDistributionLine(TransientModel):
    __tablename__ = "half_board_distribution_lines"

    _fields = ["id", "day", "week", "service", "division_id", "name", "student_count", "unplaced"]
    _field_info = {
        "day": {"label": N_("Jour"), "type": "text", "readOnly": True},
        "week": {"label": N_("Semaine"), "type": "text", "readOnly": True},
        "service": {"label": N_("Service"), "type": "text", "readOnly": True},
        "division_id": {"label": N_("Classe"), "resource": "divisions", "type": "select", "readOnly": True},
        "name": {"label": N_("Élèves"), "type": "text", "readOnly": True},
        "student_count": {"label": N_("Effectif"), "type": "number", "readOnly": True},
        "unplaced": {"label": N_("Sans place"), "type": "boolean", "readOnly": True},
    }

    def __init__(self, **values):
        for name in self._fields:
            setattr(self, name, values.get(name))

    @classmethod
    def read(cls, db: Session, domain: Optional[dict] = None, limit: Optional[int] = None, offset: Optional[int] = None):
        return _slice(distribution_lines(db, cls), domain, limit, offset)


def distribution_lines(db: Session, line_class=HalfBoardDistributionLine) -> list:
    from backend.app.modules.timetable_base.models.half_board import format_minutes_as_hhmm
    from backend.app.modules.timetable_base.models.time_utils import day_of_week_label
    from backend.app.modules.timetable_solver.models.course_placement_common import gather_course_placement_data

    data = gather_course_placement_data(db)
    services = [s for s in data.half_board_services if s.for_divisions]
    if not services or not data.half_board_profiles:
        return []
    timeslots = {t.id: t for t in data.timeslots}
    placed = [(c, timeslots[c.timeslot_id]) for c in data.courses if c.timeslot_id in timeslots and c.half_board_profile_ids]
    alternating = any(c.week_type in ("A", "B") for c, _ts in placed)
    weeks = ["A", "B"] if alternating else ["W"]
    rows: list = []
    for day in range(1, 8):
        day_services = [s for s in services if day in s.days]
        if not day_services:
            continue
        for week in weeks:
            busy: dict[int, list[tuple[int, int]]] = {}
            for course, ts in placed:
                if ts.day_of_week != day or (week != "W" and course.week_type not in ("W", week, None)):
                    continue
                for profile_id in course.half_board_profile_ids:
                    busy.setdefault(profile_id, []).append((ts.minutes_from_midnight, ts.minutes_from_midnight + course.duration_minutes))
            profiles = [p for p in data.half_board_profiles if p.seats_by_day[day] > 0]
            units = []
            for profile in profiles:
                intervals = busy.get(profile.id, [])
                free = {i for i, s in enumerate(day_services)
                        if all(end <= s.start_minutes or start >= s.end_minutes for start, end in intervals)}
                units.append((profile.seats_by_day[day], free))
            capacities = [s.capacity for s in day_services]
            if data.half_board_balance:
                capacities = balanced_capacities(units, capacities)
            assignment, _unplaced = assign_seats(units, capacities)
            week_label = _("Toutes") if week == "W" else week
            for profile, (seats, _free), placed_seats in zip(profiles, units, assignment):
                for index, count in sorted(placed_seats.items()):
                    service = day_services[index]
                    label = f"{service.name} ({format_minutes_as_hhmm(service.start_minutes)}–{format_minutes_as_hhmm(service.end_minutes)})"
                    rows.append(line_class(
                        id=len(rows) + 1, day=day_of_week_label(day), week=week_label, service=label,
                        division_id=profile.division_id, name=profile.name, student_count=count, unplaced=False,
                    ))
                missing = seats - sum(placed_seats.values())
                if missing > 0:
                    rows.append(line_class(
                        id=len(rows) + 1, day=day_of_week_label(day), week=week_label, service=_("Sans place"),
                        division_id=profile.division_id, name=profile.name, student_count=missing, unplaced=True,
                    ))
    return rows
