"""
Demi-pension (spec.md BR-006, architecture.md § 26.D) : la part de la collecte COURSE_PLACEMENT qui
prépare les deux règles, sans aucune dépendance aux moteurs.

Le moteur ne voit jamais les élèves. Il reçoit :
- les services (horaires, jours, publics, capacité) ;
- les enseignants dispensés ;
- des **profils** : pour chaque classe, des groupes d'élèves qui suivent les mêmes cours, avec la
  liste des cours de premier niveau qui les concernent (portée par chaque cours,
  `CourseData.half_board_profile_ids`) et le nombre de places qu'ils occupent chaque jour.

Deux modes, résolus par établissement (`resolve_half_board_mode`, une seule fonction pour le calcul,
le score, l'aide au placement et le tableau de bord) à partir du paramètre système
HALF_BOARD_EVALUATION_MODE, commun à la base ; en position « Automatique », chaque établissement est
évalué selon ses propres élèves :
- « par classe » : un profil par classe, tous ses cours (classe entière, parties, groupes), son
  effectif prévisionnel tous les jours ;
- « par élèves » : les profils réels du tableau de bord (`timetable_quality.student_profiles`),
  avec leurs demi-pensionnaires du jour.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.modules.timetable_base.models.half_board import (
    EVALUATION_MODE_AUTO, EVALUATION_MODE_DIVISION, EVALUATION_MODE_STUDENTS, HalfBoardService,
    half_board_balance_enabled, half_board_evaluation_setting,
)

# Régimes qui déjeunent sur place (SIECLE `CODE_REGIME`) : demi-pensionnaires et internes, codes
# commençant par DP ou DI. Les externes (EX…) et les élèves sans régime ne comptent pas.
HALF_BOARD_REGIME_PREFIXES = ("DP", "DI")
DAYS = range(1, 8)


@dataclass
class HalfBoardServiceData:
    id: int
    start_minutes: int
    end_minutes: int
    days: List[int]
    for_divisions: bool = True
    for_teachers: bool = True
    capacity: Optional[int] = None
    name: str = ""


@dataclass
class HalfBoardProfileData:
    """Un groupe d'élèves d'une classe qui suivent les mêmes cours. `seats_by_day[d]` : places
    occupées le jour d (1 à 7 ; l'indice 0 est inutilisé)."""
    id: int
    division_id: int
    name: str
    seats_by_day: List[int] = field(default_factory=lambda: [0] * 8)


@dataclass
class HalfBoardData:
    services: List[HalfBoardServiceData] = field(default_factory=list)
    profiles: List[HalfBoardProfileData] = field(default_factory=list)
    exempt_teacher_ids: List[int] = field(default_factory=list)
    exempt_division_ids: List[int] = field(default_factory=list)
    # Pas horaire de la grille : unité de la pénalité « aucun service libre » (1000 points par pas).
    step_minutes: int = 30
    # course_id -> ids des profils concernés (recopiés sur CourseData.half_board_profile_ids)
    profile_ids_by_course: dict = field(default_factory=dict)
    mode_by_school: dict = field(default_factory=dict)
    # Paramètre HALF_BOARD_BALANCE : répartir les élèves également entre les services de chaque jour
    # (préférence souple, contrainte « Half board balance »).
    balance: bool = False


def eats_at_school(student) -> bool:
    regime = getattr(student, "regime", None)
    return bool(regime and regime.code and regime.code.upper().startswith(HALF_BOARD_REGIME_PREFIXES))


def student_eats_on(student, day: int) -> bool:
    """Demi-pensionnaire ou interne qui déjeune ce jour-là (jours vides = tous les jours)."""
    if not eats_at_school(student):
        return False
    days = getattr(student, "half_board_days", None)
    return not days or day in days


def school_students_query(db: Session, school_id: int):
    """Élèves d'un établissement : ceux de ses classes, et ceux sans classe rattachés par leur MEF."""
    from sqlalchemy import and_, or_
    from backend.app.modules.base_school.models.division import Division
    from backend.app.modules.base_school.models.mef import Mef
    from backend.app.modules.base_school.models.student import Student
    return (
        db.query(Student)
        .outerjoin(Division, Student.division_id == Division.id)
        .join(Mef, Student.mef_id == Mef.id)
        .filter(or_(Division.school_id == school_id, and_(Student.division_id.is_(None), Mef.school_id == school_id)))
    )


def resolve_half_board_mode(db: Session, school) -> str:
    """
    Mode effectif d'un établissement (spec.md BR-006, « Choix du mode ») : le paramètre système
    s'il est forcé (il vaut alors pour tous les établissements), ou, en « Automatique », « par
    élèves » quand l'établissement compte au moins un élève et aucun élève sans classe, « par
    classe » sinon.
    """
    from backend.app.modules.base_school.models.student import Student
    setting = half_board_evaluation_setting(db)
    if setting in (EVALUATION_MODE_DIVISION, EVALUATION_MODE_STUDENTS):
        return setting
    students = school_students_query(db, school.id)
    if students.count() == 0:
        return EVALUATION_MODE_DIVISION
    if students.filter(Student.division_id.is_(None)).count() > 0:
        return EVALUATION_MODE_DIVISION
    return EVALUATION_MODE_STUDENTS


def _division_seats(division) -> int:
    forecast = getattr(division, "total_forecast_student_count", 0) or 0
    return forecast or (division.student_count or 0)


def gather_half_board_data(db: Session, courses: list, divisions: list) -> HalfBoardData:
    """
    `courses` : les CourseData de premier niveau déjà collectés (class_part_ids, division_ids,
    all_division_ids calculés) ; `divisions` : les Division ORM. Rien n'est produit sans service.
    """
    from backend.app.modules.base_school.models.school import School
    from backend.app.modules.base_school.models.student import Student
    from backend.app.modules.timetable_base.models.constraint import ResourceConstraint

    services = db.execute(select(HalfBoardService)).scalars().all()
    data = HalfBoardData()
    if not services:
        return data
    data.services = [
        HalfBoardServiceData(
            id=s.id, start_minutes=s.start_minutes_after_midnight, end_minutes=s.end_minutes_after_midnight,
            days=sorted(int(d) for d in (s.days_of_week or [])), for_divisions=bool(s.for_divisions),
            for_teachers=bool(s.for_teachers), capacity=s.capacity, name=s.name,
        )
        for s in services
    ]
    exempt = db.execute(select(ResourceConstraint).filter(ResourceConstraint.half_board_exempt.is_(True))).scalars().all()
    data.exempt_teacher_ids = sorted({rc.resource_id for rc in exempt if rc.resource_type == "Teacher"})
    exempt_division_ids = {rc.resource_id for rc in exempt if rc.resource_type == "Division"}
    data.exempt_division_ids = sorted(exempt_division_ids)
    from backend.app.core.models.system_setting import SystemSetting
    raw_step = SystemSetting.get_system_setting_value(db, "STANDARD_TIMESLOT_DURATION")
    data.step_minutes = int(raw_step) if raw_step else 30
    data.balance = half_board_balance_enabled(db)

    schools = {s.id: s for s in db.execute(select(School)).scalars().all()}
    data.mode_by_school = {school_id: resolve_half_board_mode(db, school) for school_id, school in schools.items()}

    by_students_profiles: dict[int, list] = {}
    if EVALUATION_MODE_STUDENTS in data.mode_by_school.values():
        from backend.app.modules.timetable_solver.models.timetable_quality import student_profiles
        for profile in student_profiles(db):
            by_students_profiles.setdefault(profile["division_id"], []).append(profile)
    students_by_id = {}
    if by_students_profiles:
        ids = [sid for profiles in by_students_profiles.values() for p in profiles for sid in p["student_ids"]]
        students_by_id = {s.id: s for s in db.query(Student).filter(Student.id.in_(ids)).all()} if ids else {}

    next_id = 1
    for division in sorted(divisions, key=lambda d: d.id):
        if division.id in exempt_division_ids:
            continue  # classe dispensée : ni service libre exigé, ni places comptées
        mode = data.mode_by_school.get(division.school_id, EVALUATION_MODE_DIVISION)
        division_profiles = by_students_profiles.get(division.id) if mode == EVALUATION_MODE_STUDENTS else None
        if not division_profiles:
            # « Par classe » (ou classe sans élève en mode « par élèves ») : la classe entière.
            seats = _division_seats(division)
            profile = HalfBoardProfileData(next_id, division.id, division.name, [0] + [seats] * 7)
            data.profiles.append(profile)
            for course in courses:
                if division.id in course.all_division_ids:
                    data.profile_ids_by_course.setdefault(course.id, []).append(profile.id)
            next_id += 1
            continue
        # Deux profils qui suivent exactement les mêmes cours ont le même emploi du temps : fusionnés
        # (places additionnées), pour que le moteur ait le moins de profils possible.
        merged: dict[frozenset, HalfBoardProfileData] = {}
        course_sets: dict[int, frozenset] = {}
        for real in division_profiles:
            seats = [0] + [sum(1 for sid in real["student_ids"] if sid in students_by_id and student_eats_on(students_by_id[sid], day)) for day in DAYS]
            parts = set(real["class_part_ids"])
            added, removed = set(real["added_course_ids"]), set(real["removed_course_ids"])
            attended = frozenset(
                course.id for course in courses
                if (division.id in course.division_ids or parts & set(course.class_part_ids) or course.id in added)
                and course.id not in removed
            )
            profile = merged.get(attended)
            if profile is None:
                profile = merged[attended] = HalfBoardProfileData(next_id, division.id, real["name"], seats)
                course_sets[profile.id] = attended
                data.profiles.append(profile)
                next_id += 1
            else:
                profile.seats_by_day = [a + b for a, b in zip(profile.seats_by_day, seats)]
        for profile_id, attended in course_sets.items():
            for course_id in attended:
                data.profile_ids_by_course.setdefault(course_id, []).append(profile_id)
    return data


def resolve_half_board_mode_with_reason(db: Session, school) -> tuple[str, str]:
    """Mode effectif et sa raison, en clair, pour l'affichage dans les assistants de calcul."""
    from backend.app.core.i18n import _, ngettext
    from backend.app.modules.base_school.models.student import Student
    setting = half_board_evaluation_setting(db)
    mode = resolve_half_board_mode(db, school)
    if setting != EVALUATION_MODE_AUTO:
        return mode, _("réglage forcé")
    students = school_students_query(db, school.id)
    if mode == EVALUATION_MODE_STUDENTS:
        return mode, _("toutes les classes sont peuplées")
    without = students.filter(Student.division_id.is_(None)).count()
    if without:
        return mode, ngettext("{count} élève n'a pas encore de classe", "{count} élèves n'ont pas encore de classe", without, count=without)
    return mode, _("aucun élève n'est encore saisi")


def half_board_mode_summary_html(db: Session) -> str:
    """
    Paragraphe des assistants « Placement automatique » et « Optimiser l'emploi du temps » (spec.md
    BR-006, « Choix du mode ») : le mode qui va s'appliquer à chaque établissement et sa raison,
    l'équilibrage des services, et un lien vers les paramètres système. Rien sans service de
    demi-pension. Les assistants ne modifient jamais ces réglages.
    """
    from backend.app.core.html_text import esc
    from backend.app.core.i18n import _
    from backend.app.modules.base_school.models.school import School
    if db.query(HalfBoardService).count() == 0:
        return ""
    from backend.app.core.i18n import ngettext
    from backend.app.modules.base_school.models.student import Student
    labels = {EVALUATION_MODE_DIVISION: _("par classe"), EVALUATION_MODE_STUDENTS: _("par élèves")}
    balance = half_board_balance_enabled(db)
    # Les élèves comptés servent à la capacité et à l'équilibrage des services.
    counted = balance or db.query(HalfBoardService).filter(HalfBoardService.capacity.isnot(None)).count() > 0
    items = []
    for school in db.query(School).order_by(School.name).all():
        mode, reason = resolve_half_board_mode_with_reason(db, school)
        line = f"{esc(school.name)} : {esc(labels[mode])} ({esc(reason)})"
        # Avertissement non bloquant (BR-006) : un élève sans régime n'est pas compté dans la capacité
        # ni dans l'équilibrage ; une base dont les régimes n'ont pas été importés les rendrait muets.
        if counted and mode == EVALUATION_MODE_STUDENTS:
            without_regime = school_students_query(db, school.id).filter(Student.regime_id.is_(None)).count()
            if without_regime:
                line += " — " + esc(ngettext(
                    "{count} élève sans régime renseigné n'est pas compté pour la demi-pension",
                    "{count} élèves sans régime renseigné ne sont pas comptés pour la demi-pension",
                    without_regime, count=without_regime,
                ))
        items.append(f"<li>{line}</li>")
    balance_line = _("Équilibrage des services : activé.") if balance else _("Équilibrage des services : désactivé.")
    link = '<a href="/settings_root/system_settings_setting">' + esc(_("Régler ces paramètres")) + "</a>"
    return (
        f"<p>{esc(_('Demi-pension évaluée :'))}</p><ul>{''.join(items)}</ul>"
        f"<p>{esc(balance_line)} {link}</p>"
    )
