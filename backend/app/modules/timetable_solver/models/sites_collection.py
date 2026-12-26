"""
Sites distants (spec.md BR-007, lot 2) : la part de la collecte COURSE_PLACEMENT qui prépare les
règles de trajet et de changement de site, sans aucune dépendance aux moteurs — sur le modèle de
`half_board_collection.py`.

Le moteur ne place que les cours de premier niveau, mais un enseignant ou un groupe d'élèves se
trouve sur le site du cours ENFANT qui le porte (un cours composé réunit souvent des groupes dans
des salles, voire des sites, différents). La collecte produit donc, pour chaque cours de premier
niveau, des **segments** : une présence d'une ressource sur un site, avec son décalage et sa durée
relatifs au début du cours. Le moteur n'a qu'à y ajouter l'heure de début du cours placé.

Ressources évaluées :
- les enseignants et les personnels, un par un ;
- les classes, par **unités** selon le mode d'évaluation des classes (`CLASS_EVALUATION_MODE`,
  commun avec la demi-pension) : la classe entière en mode « par classe », des profils d'élèves en
  mode « par élèves ». Les profils sont fusionnés quand ils suivent exactement les mêmes cours
  ENFANTS — et non les mêmes cours de premier niveau, comme pour la demi-pension : deux demi-groupes
  qui suivent le même cours composé n'y sont pas forcément sur le même site.

Site effectif d'un cours (BR-007, « Site d'un cours ») : le site commun à toutes ses salles (salles
précises, et toutes les salles-feuilles des groupes demandés) ; inconnu sans salle, avec une salle
sans site ou avec des salles de plusieurs sites. Un segment de site inconnu interrompt
l'enchaînement : le moteur ne vérifie rien de part et d'autre.

Rien n'est produit tant qu'aucune donnée ne déclenche une règle (`SitesData.active`) : un temps de
trajet non nul, un changement permis « aux pauses » ou un maximum de changements saisi.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.modules.timetable_base.models.half_board import EVALUATION_MODE_DIVISION, EVALUATION_MODE_STUDENTS

RESOURCE_TEACHER = "teacher"
RESOURCE_STAFF = "staff"
RESOURCE_UNIT = "unit"


@dataclass
class SiteTravelData:
    """Une ligne de la matrice des trajets, valable dans les deux sens (site_a_id < site_b_id)."""
    site_a_id: int
    site_b_id: int
    duration_minutes: int = 0
    teacher_breaks_only: bool = False
    division_breaks_only: bool = False


@dataclass
class SiteSegmentData:
    """
    Présence d'une ressource sur un site pendant un cours de premier niveau. `offset_minutes` et
    `duration_minutes` sont relatifs au début du cours placé ; `site_id` None : site inconnu.
    `resource_kind` : RESOURCE_TEACHER, RESOURCE_STAFF ou RESOURCE_UNIT (classe ou profil d'élèves,
    voir SiteUnitData).
    """
    resource_kind: str
    resource_id: int
    offset_minutes: int
    duration_minutes: int
    site_id: Optional[int] = None


@dataclass
class SiteUnitData:
    """Une classe (mode « par classe ») ou un profil d'élèves (mode « par élèves »)."""
    id: int
    division_id: int
    name: str
    max_changes_per_day: Optional[int] = None
    max_changes_per_week: Optional[int] = None


@dataclass
class SiteMaxChangesData:
    """Maximums de changements de site d'un enseignant (fiche de contraintes ; vide = pas de limite)."""
    teacher_id: int
    max_changes_per_day: Optional[int] = None
    max_changes_per_week: Optional[int] = None


@dataclass
class SitesData:
    active: bool = False
    travels: List[SiteTravelData] = field(default_factory=list)
    units: List[SiteUnitData] = field(default_factory=list)
    teacher_max_changes: List[SiteMaxChangesData] = field(default_factory=list)
    # Instants de pause (minutes depuis minuit) : récréations du matin et de l'après-midi, quand
    # elles sont définies, et césure de midi. Un changement « aux pauses » exige qu'une pause tombe
    # entre la fin d'un cours et le début du suivant, bornes comprises.
    pause_minutes: List[int] = field(default_factory=list)
    # Pas horaire : unité de la pénalité de délai (1000 points par pas manquant).
    step_minutes: int = 30
    segments_by_course: dict = field(default_factory=dict)
    # Cours de premier niveau dont au moins un segment est de site inconnu (message des assistants).
    unknown_site_course_ids: List[int] = field(default_factory=list)
    mode_by_school: dict = field(default_factory=dict)


def travel_between(travels: List[SiteTravelData], site_x: int, site_y: int) -> SiteTravelData:
    """Ligne de trajet entre deux sites, dans un sens ou dans l'autre ; sans ligne : durée nulle,
    changement permis à tout moment (BR-007, règle 1)."""
    a, b = min(site_x, site_y), max(site_x, site_y)
    for travel in travels:
        if travel.site_a_id == a and travel.site_b_id == b:
            return travel
    return SiteTravelData(site_a_id=a, site_b_id=b)


class _SiteResolver:
    """Site effectif d'un cours, avec cache des salles-feuilles de chaque groupe."""

    def __init__(self, db: Session):
        from backend.app.modules.timetable_base.models.classroom import Classroom
        self.db = db
        self.site_of_room = dict(db.execute(select(Classroom.id, Classroom.site_id)).all())
        self._leaves: dict[int, list[int]] = {}

    def _leaf_ids(self, classroom) -> list[int]:
        if not classroom.children_classrooms:
            return [classroom.id]
        if classroom.id not in self._leaves:
            from backend.app.modules.timetable_base.models.classroom_closure import leaf_classroom_ids_under
            self._leaves[classroom.id] = leaf_classroom_ids_under(self.db, classroom.id)
        return self._leaves[classroom.id]

    def site_of(self, course) -> Optional[int]:
        sites = set()
        for requirement in course.classroom_requirements:
            for leaf_id in self._leaf_ids(requirement.classroom):
                sites.add(self.site_of_room.get(leaf_id))
        if len(sites) != 1:
            return None  # aucune salle, ou salles de plusieurs sites
        return next(iter(sites))  # None si les salles n'ont pas de site


def _leaf_courses(course, offset_slots: int = 0) -> list[tuple]:
    """Cours réels sous un cours de premier niveau, avec leur décalage cumulé en créneaux
    (`parent_timeslot_offset`) ; le cours lui-même s'il n'est pas composé."""
    children = list(course.children or [])
    if not children:
        return [(course, offset_slots)]
    leaves = []
    for child in children:
        leaves.extend(_leaf_courses(child, offset_slots + (child.parent_timeslot_offset or 0)))
    return leaves


def _course_class_parts(course) -> set[int]:
    parts = {cp.id for cp in course.class_parts}
    for group in course.groups:
        parts.update(cp.id for cp in group.class_parts)
    return parts


def _course_all_divisions(course) -> set[int]:
    divisions = {d.id for d in course.divisions}
    for cp in course.class_parts:
        if cp.division_id:
            divisions.add(cp.division_id)
    for group in course.groups:
        divisions.update(cp.division_id for cp in group.class_parts if cp.division_id)
    return divisions


def _triggered(db: Session) -> bool:
    from backend.app.modules.timetable_base.models.constraint import ResourceConstraint
    from backend.app.modules.timetable_base.models.site import CHANGE_MOMENT_BREAKS, SiteTravelTime
    travel = db.execute(select(SiteTravelTime.id).where(
        (SiteTravelTime.duration_minutes > 0)
        | (SiteTravelTime.teacher_change_moment == CHANGE_MOMENT_BREAKS)
        | (SiteTravelTime.division_change_moment == CHANGE_MOMENT_BREAKS)
    ).limit(1)).first()
    if travel is not None:
        return True
    maximum = db.execute(select(ResourceConstraint.id).where(
        ResourceConstraint.resource_type.in_(("Teacher", "Division")),
        ResourceConstraint.max_site_changes_per_day.isnot(None) | ResourceConstraint.max_site_changes_per_week.isnot(None),
    ).limit(1)).first()
    return maximum is not None


def gather_sites_data(db: Session, top_courses: list, divisions: list, timeslots: list) -> SitesData:
    """
    `top_courses` : les cours de premier niveau (ORM) que le moteur place ; `divisions` : les
    Division ORM ; `timeslots` : les TimeslotData déjà collectés (récréations, césure de midi).
    """
    from backend.app.core.models.system_setting import SystemSetting
    from backend.app.modules.base_school.models.school import School
    from backend.app.modules.timetable_base.models.constraint import ResourceConstraint
    from backend.app.modules.timetable_base.models.site import CHANGE_MOMENT_BREAKS, SiteTravelTime
    from backend.app.modules.timetable_solver.models.half_board_collection import resolve_half_board_mode

    data = SitesData()
    if not _triggered(db):
        return data
    data.active = True
    data.travels = [
        SiteTravelData(
            site_a_id=t.from_site_id, site_b_id=t.to_site_id, duration_minutes=t.duration_minutes or 0,
            teacher_breaks_only=t.teacher_change_moment == CHANGE_MOMENT_BREAKS,
            division_breaks_only=t.division_change_moment == CHANGE_MOMENT_BREAKS,
        )
        for t in db.execute(select(SiteTravelTime).order_by(SiteTravelTime.from_site_id, SiteTravelTime.to_site_id)).scalars().all()
    ]
    raw_step = SystemSetting.get_system_setting_value(db, "STANDARD_TIMESLOT_DURATION")
    step = int(raw_step) if raw_step and str(raw_step).isdigit() else 30
    data.step_minutes = step
    pauses = set()
    for ts in timeslots:
        pauses.add(ts.noon_boundary_minutes)
        for minutes in (ts.morning_break_minutes, ts.afternoon_break_minutes):
            if minutes is not None:
                pauses.add(minutes)
    data.pause_minutes = sorted(pauses)

    constraints = db.execute(select(ResourceConstraint).where(ResourceConstraint.resource_type.in_(("Teacher", "Division")))).scalars().all()
    maxima = {(rc.resource_type, rc.resource_id): (rc.max_site_changes_per_day, rc.max_site_changes_per_week) for rc in constraints}
    data.teacher_max_changes = [
        SiteMaxChangesData(teacher_id=resource_id, max_changes_per_day=day, max_changes_per_week=week)
        for (kind, resource_id), (day, week) in sorted(maxima.items())
        if kind == "Teacher" and (day is not None or week is not None)
    ]

    resolver = _SiteResolver(db)
    leaves_by_course = {c.id: _leaf_courses(c) for c in top_courses}
    site_by_course = {c.id: resolver.site_of(c) for c in top_courses}
    for leaves in leaves_by_course.values():
        for leaf, _ in leaves:
            if leaf.id not in site_by_course:
                site_by_course[leaf.id] = resolver.site_of(leaf)

    segments: dict[int, list[SiteSegmentData]] = {c.id: [] for c in top_courses}

    def segment(leaf, offset_slots, kind, resource_id):
        return SiteSegmentData(
            resource_kind=kind, resource_id=resource_id, offset_minutes=offset_slots * step,
            duration_minutes=leaf.duration_minutes, site_id=site_by_course.get(leaf.id),
        )

    # Enseignants et personnels : les cours enfants qui les portent, à défaut le cours parent.
    for top in top_courses:
        leaves = leaves_by_course[top.id]
        for kind, attribute in ((RESOURCE_TEACHER, "teachers"), (RESOURCE_STAFF, "non_teaching_staffs")):
            for resource in getattr(top, attribute):
                carried = [(leaf, offset) for leaf, offset in leaves if leaf is not top and resource in getattr(leaf, attribute)]
                for leaf, offset in carried or [(top, 0)]:
                    segments[top.id].append(segment(leaf, offset, kind, resource.id))

    # Classes : unités selon le mode d'évaluation de leur établissement.
    schools = {s.id: s for s in db.execute(select(School)).scalars().all()}
    data.mode_by_school = {school_id: resolve_half_board_mode(db, school) for school_id, school in schools.items()}
    profiles_by_division: dict[int, list] = {}
    if EVALUATION_MODE_STUDENTS in data.mode_by_school.values():
        from backend.app.modules.timetable_solver.models.timetable_quality import student_profiles
        for profile in student_profiles(db):
            profiles_by_division.setdefault(profile["division_id"], []).append(profile)

    def attended(division_id: int, parts: Optional[set], added: set, removed: set) -> tuple:
        """Couples (cours de premier niveau, cours réel, décalage) suivis : la classe entière
        (`parts` None) suit tout cours qui touche la classe ; un profil, les cours de la classe
        entière et ceux de ses parties."""
        result = []
        for top in top_courses:
            if top.id in removed:
                continue
            leaves = leaves_by_course[top.id]

            def concerns(course) -> bool:
                if parts is None:
                    return division_id in _course_all_divisions(course)
                return division_id in {d.id for d in course.divisions} or bool(parts & _course_class_parts(course))

            carried = [(leaf, offset) for leaf, offset in leaves if leaf is not top and concerns(leaf)]
            if carried:
                result.extend((top.id, leaf.id, offset) for leaf, offset in carried)
            elif concerns(top) or top.id in added:
                result.append((top.id, top.id, 0))
        return tuple(sorted(result))

    leaf_index = {leaf.id: leaf for leaves in leaves_by_course.values() for leaf, _ in leaves}
    leaf_index.update({c.id: c for c in top_courses})
    next_id = 1
    for division in sorted(divisions, key=lambda d: d.id):
        day_max, week_max = maxima.get(("Division", division.id), (None, None))
        mode = data.mode_by_school.get(division.school_id, EVALUATION_MODE_DIVISION)
        real_profiles = profiles_by_division.get(division.id) if mode == EVALUATION_MODE_STUDENTS else None
        if real_profiles:
            units = {}
            for real in real_profiles:
                key = attended(division.id, set(real["class_part_ids"]), set(real["added_course_ids"]), set(real["removed_course_ids"]))
                units.setdefault(key, real["name"])
        else:
            units = {attended(division.id, None, set(), set()): division.name}
        for key, name in units.items():
            unit = SiteUnitData(id=next_id, division_id=division.id, name=name, max_changes_per_day=day_max, max_changes_per_week=week_max)
            data.units.append(unit)
            next_id += 1
            for top_id, leaf_id, offset in key:
                segments[top_id].append(segment(leaf_index[leaf_id], offset, RESOURCE_UNIT, unit.id))

    data.segments_by_course = {course_id: items for course_id, items in segments.items() if items}
    data.unknown_site_course_ids = sorted(
        course_id for course_id, items in data.segments_by_course.items() if any(s.site_id is None for s in items)
    )
    return data


@dataclass
class SiteEngineResource:
    """Ressource évaluée telle que la voient les moteurs : une clé propre aux sites (`key`), son
    public (« teacher » pour les enseignants et les personnels, « division » pour les unités de
    classe, qui choisit les moments de changement des trajets) et ses maximums de changements."""
    key: int
    kind: str
    resource_id: int
    audience: str
    max_changes_per_day: Optional[int] = None
    max_changes_per_week: Optional[int] = None


@dataclass
class SiteEngineSegment:
    course_id: int
    resource_key: int
    offset_minutes: int
    duration_minutes: int
    site_id: Optional[int] = None


def site_engine_view(problem) -> tuple[list, list]:
    """
    Vue des données de site commune aux deux adaptateurs (`CoursePlacementProblemData`) : une clé
    par ressource (enseignant, personnel, unité de classe), dans un ordre stable, et les segments de
    tous les cours rattachés à ces clés. Vide sans donnée de site (`sites_active` faux).
    """
    if not getattr(problem, "sites_active", False):
        return [], []
    teacher_max = {m.teacher_id: (m.max_changes_per_day, m.max_changes_per_week) for m in problem.site_teacher_max_changes}
    unit_max = {u.id: (u.max_changes_per_day, u.max_changes_per_week) for u in problem.site_units}
    order = {RESOURCE_TEACHER: 0, RESOURCE_STAFF: 1, RESOURCE_UNIT: 2}
    pairs = sorted({(s.resource_kind, s.resource_id) for c in problem.courses for s in c.site_segments}, key=lambda p: (order[p[0]], p[1]))
    resources, key_of = [], {}
    for key, (kind, resource_id) in enumerate(pairs, start=1):
        if kind == RESOURCE_TEACHER:
            day, week = teacher_max.get(resource_id, (None, None))
        elif kind == RESOURCE_UNIT:
            day, week = unit_max.get(resource_id, (None, None))
        else:
            day, week = None, None  # personnels : pas de fiche de contraintes, pas de maximum
        audience = "division" if kind == RESOURCE_UNIT else "teacher"
        resources.append(SiteEngineResource(key, kind, resource_id, audience, day, week))
        key_of[(kind, resource_id)] = key
    segments = [
        SiteEngineSegment(c.id, key_of[(s.resource_kind, s.resource_id)], s.offset_minutes, s.duration_minutes, s.site_id)
        for c in problem.courses for s in c.site_segments
    ]
    return resources, segments


def sites_summary_html(db: Session) -> str:
    """
    Paragraphe des assistants « Placement automatique » et « Optimiser l'emploi du temps » (spec.md
    BR-007, « Application », transparence) : quand une donnée de site déclenche les règles, le mode
    d'évaluation des classes retenu par établissement et le nombre de cours de site inconnu, qui
    échappent aux règles de trajet. Rien sans donnée déclenchante.
    """
    from backend.app.core.html_text import esc
    from backend.app.core.i18n import _, ngettext
    from backend.app.modules.base_school.models.school import School
    from backend.app.modules.timetable_base.models.course import Course
    from backend.app.modules.timetable_solver.models.half_board_collection import resolve_half_board_mode_with_reason

    if not _triggered(db):
        return ""
    resolver = _SiteResolver(db)
    unknown = 0
    for top in db.execute(select(Course).where(Course.parent_id.is_(None))).scalars().all():
        if any(resolver.site_of(leaf) is None for leaf, _ in _leaf_courses(top)):
            unknown += 1
    labels = {EVALUATION_MODE_DIVISION: _("par classe"), EVALUATION_MODE_STUDENTS: _("par élèves")}
    items = []
    for school in db.query(School).order_by(School.name).all():
        mode, reason = resolve_half_board_mode_with_reason(db, school)
        items.append(f"<li>{esc(school.name)} : {esc(labels[mode])} ({esc(reason)})</li>")
    html = f"<p>{esc(_('Sites distants : classes évaluées'))}</p><ul>{''.join(items)}</ul>"
    if unknown:
        message = ngettext(
            "{count} cours n'a pas de site connu : il n'est pas soumis aux temps de trajet.",
            "{count} cours n'ont pas de site connu : ils ne sont pas soumis aux temps de trajet.",
            unknown, count=unknown,
        )
        link = '<a href="/timetable_root/courses_setting/courses_list_tab">' + esc(_("Voir les cours")) + "</a>"
        html += f"<p>{esc(message)} {link}</p>"
    return html
