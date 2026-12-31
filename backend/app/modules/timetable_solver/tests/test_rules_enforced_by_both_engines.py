"""
Règles saisissables dans l'IHM (formulaires « Vœux et contraintes » des enseignants, contraintes
entre matières) longtemps lues par AUCUN des deux moteurs de résolution — même situation que
`max_gap_hours_per_week` avant le point 38 du plan de migration. Ces tests ont d'abord été écrits
pour PROUVER l'absence (ils échouaient tous), puis les règles ont été implémentées dans les deux
moteurs, sous les mêmes noms de contrainte :

- `Teacher max presence hours per day` (amplitude quotidienne, `max_presence_hours_per_day`) ;
- `Teacher min free half days per week` (`min_free_half_days_per_week`) ;
- `Subject Min Free Half Days Between Mandatory/Optional` (`min_free_half_days_between`) ;
- `Subject Max Hours Per Day Mandatory/Optional` (`max_hours_per_day` d'une contrainte de matière) ;
- `Subject Max Hours Per Half Day Mandatory/Optional` (`max_hours_per_half_day`).

Chaque scénario évalue deux emplois du temps qui ne diffèrent QUE sur la règle testée : l'un la
viole, l'autre la respecte. `test_rule_is_enforced` vérifie, moteur par moteur, que l'emploi du
temps fautif a un score hard strictement moins bon ; `test_engines_agree_on_rule_penalty` vérifie
que les deux moteurs donnent EXACTEMENT le même score (hard et medium) et la pénalité attendue.

Sémantique retenue : celle que l'IHM promet à l'utilisateur (textes d'aide de
`backend/app/models/constraint.py`).
"""
import pytest
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.models.base import Base
from backend.app.modules.base_school.models.discipline import Discipline
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.subject import Subject
from backend.app.modules.base_school.models.teacher import Teacher
from backend.app.modules.timetable_base.models.constraint import ResourceConstraint, SubjectToSubjectConstraint
from backend.app.modules.timetable_base.models.course import Course
from backend.app.modules.timetable_base.models.timeslot import Timeslot
from backend.tests.db_test_utils import make_test_engine

# Données de départ qui utilisent des champs du module base_school_french (codes nationaux…) :
# ignoré quand la suite tourne sans lui (voir architecture.md § 28.D).
pytestmark = pytest.mark.requires_modules("base_school_french")

ENGINES = ["solverforge", "timefold"]

# Lundi = 1. Sans grille configurée, la césure matin/après-midi est à 12h00
# (Timeslot.get_noon_boundary_minutes) : 8h00 est un matin, 14h00 un après-midi.
MON, TUE, WED, THU, FRI = 1, 2, 3, 4, 5
H08, H08_30, H09, H09_30, H14, H15 = 480, 510, 540, 570, 840, 900

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture
def db():
    Base.metadata.create_all(bind=test_engine)
    session = TestSessionLocal()
    try:
        School.create(session, {"uai": "1234567A", "name": "Lycée Test"})
        from backend.app.core.models.system_setting import SystemSetting
        SystemSetting.create(session, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        discipline = Discipline.create(session, {"code": "GEN", "name": "Général"})
        for code, name in (("MATH", "Mathématiques"), ("PHYS", "Physique")):
            Subject.create(session, {"code": code, "code_nomenclature": f"NOM_{code}", "short_name": code.title(),
                                     "name": name, "discipline_id": discipline.id})
        session.commit()
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


def _scores(engine: str, db: Session, school_id: int) -> tuple[int, int]:
    if engine == "solverforge":
        from backend.app.modules.timetable_solver.models.solverforge_engine.course_placement_adapter import (
            SOLVERFORGE_COURSE_PLACEMENT as eng,
        )
    else:
        from backend.app.modules.timetable_solver.models.timefold_engine.course_placement_adapter import (
            TIMEFOLD_COURSE_PLACEMENT as eng,
        )
    explanation = eng.explain(db, school_id)
    return explanation["hard_score"], explanation["medium_score"]


class _Grid:
    """Créneaux de 30 min créés à la demande, mis en cache par (jour, minute)."""

    def __init__(self, db: Session):
        self.db, self._slots = db, {}

    def __call__(self, day: int, minutes: int) -> int:
        if (day, minutes) not in self._slots:
            self._slots[(day, minutes)] = Timeslot.create(self.db, {"day_of_week": day, "minutes_from_midnight": minutes}).id
        return self._slots[(day, minutes)]


def _place(db: Session, courses, slots) -> None:
    for course, slot in zip(courses, slots):
        course.update(db, {"timeslot_id": slot})
    db.commit()


def _setup(db: Session):
    school = db.query(School).first()
    maths = db.query(Subject).filter(Subject.code == "MATH").one()
    physics = db.query(Subject).filter(Subject.code == "PHYS").one()
    return school, maths, physics, _Grid(db)


def _teacher_courses(db, school, subject, rc_values: dict, count: int):
    teacher = Teacher.create(db, {"code": "T_RULE", "first_name": "Prof", "last_name": "Règle", "school_id": school.id})
    ResourceConstraint.create(db, {"resource_type": "Teacher", "resource_id": teacher.id, **rc_values})
    courses = [Course.create(db, {"subject_id": subject.id, "school_id": school.id, "duration_minutes": 30,
                                  "teacher_ids": [teacher.id]}) for _ in range(count)]
    db.commit()
    return courses


def _division_courses(db, school, subjects):
    division = Division.create(db, {"code": "DIV_RULE", "name": "Div Règle", "student_count": 25,
                                    "color": "#CCCCCC", "school_id": school.id})
    courses = [Course.create(db, {"subject_id": s.id, "school_id": school.id, "duration_minutes": 30,
                                  "division_ids": [division.id]}) for s in subjects]
    db.commit()
    return courses


# --- Scénarios : chacun prépare les données et renvoie (cours, placement fautif, placement
# conforme, pénalité hard attendue = écart de score hard entre les deux placements). Le medium
# n'est pas prédit : d'autres objectifs (trous, efficacité horaire…) y bougent aussi entre les
# deux placements ; le test différentiel exige seulement qu'il soit identique dans les deux moteurs.


def _teacher_max_presence_hours_per_day(db):
    """« Nombre maximum d'heures écoulées entre le premier et le dernier cours de la journée. »
    Limite 2 h : 8h00 puis 15h00 le même jour (amplitude 8h00-15h30, 7h30) la viole de 5h30
    = 330 min ; 8h00 puis 8h30 (amplitude 1h) la respecte. Pénalité : 330 min × hard 1000."""
    school, maths, _, slot = _setup(db)
    courses = _teacher_courses(db, school, maths, {"max_presence_hours_per_day": 2}, 2)
    return (courses, [slot(MON, H08), slot(MON, H15)], [slot(MON, H08), slot(MON, H08_30)],
            -330_000)


def _teacher_max_presence_hours_alternating_weeks(db):
    """Même règle avec des cours en alternance : un cours chaque semaine (W) à 8h00, un cours
    semaine A et un cours semaine B à 15h00. Chaque semaine réelle dépasse l'amplitude de 330 min ;
    la pénalité est celle de la PIRE semaine (330 min × hard 1000), pas la somme des deux — même
    principe que `Teacher gap tolerance`."""
    school, maths, _, slot = _setup(db)
    courses = _teacher_courses(db, school, maths, {"max_presence_hours_per_day": 2}, 3)
    for course, week_type in zip(courses, ("W", "A", "B")):
        course.update(db, {"week_type": week_type})
    db.commit()
    return (courses, [slot(MON, H08), slot(MON, H15), slot(MON, H15)],
            [slot(MON, H08), slot(MON, H08_30), slot(MON, H08_30)], -330_000)

def _teacher_min_free_half_days_per_week(db):
    """« Nombre minimum de demi-journées sans aucun cours dans la semaine. » Semaine de 5 jours
    (créneaux matin et après-midi du lundi au vendredi, soit 10 demi-journées), minimum 7 :
    4 cours sur 4 demi-journées (6 libres, il en manque 1) la violent ; les mêmes 4 cours tous le
    lundi matin (9 libres) la respectent. Pénalité : 1 × 10 × hard 1000, comme
    `Teacher min free days per week`."""
    school, maths, _, slot = _setup(db)
    for day in (MON, TUE, WED, THU, FRI):
        slot(day, H08), slot(day, H14)
    courses = _teacher_courses(db, school, maths, {"min_free_half_days_per_week": 7}, 4)
    return (courses,
            [slot(MON, H08), slot(MON, H14), slot(TUE, H08), slot(TUE, H14)],
            [slot(MON, H08), slot(MON, H08_30), slot(MON, H09), slot(MON, H09_30)],
            -10_000)


def _subject_min_free_half_days_between(db, is_optional=False):
    """« Nombre entier de demi-journées qui doivent obligatoirement séparer les deux matières. »
    Maths/Physique, minimum 2 : Maths lundi matin et Physique lundi après-midi (aucune
    demi-journée libre entre les deux) la violent ; Physique mercredi matin (3 demi-journées libres
    entre les deux) la respecte. Une paire fautive : hard 1000 si obligatoire ; en version optionnelle,
    aucune pénalité hard (seulement medium, vérifié par `test_rule_is_enforced`)."""
    school, maths, physics, slot = _setup(db)
    SubjectToSubjectConstraint.create(db, {"target_subject_a_id": maths.id, "target_subject_b_id": physics.id,
                                           "is_optional": is_optional, "min_free_half_days_between": 2})
    courses = _division_courses(db, school, [maths, physics])
    hard_penalty = 0 if is_optional else -1000
    return courses, [slot(MON, H08), slot(MON, H14)], [slot(MON, H08), slot(WED, H08)], hard_penalty


def _subject_max_hours_per_half_day(db):
    """Maths/Maths obligatoire, au plus 1 h par demi-journée : trois cours de 30 min le lundi
    matin (1h30, 30 min de trop) la violent ; un seul cours par demi-journée la respecte.
    Pénalité : 30 min × hard 1000. Une contrainte explicite Maths/Maths, case « même jour »
    décochée, lève l'interdiction par défaut de deux cours de la même matière le même jour — à
    décocher EXPLICITEMENT : une contrainte d'une matière sur elle-même coche « même jour » par
    défaut, et c'est elle, pas la limite horaire, qui faisait passer ce test dans sa première
    version."""
    school, maths, _, slot = _setup(db)
    SubjectToSubjectConstraint.create(db, {"target_subject_a_id": maths.id, "target_subject_b_id": maths.id,
                                           "is_optional": False, "incompatible_same_day": False,
                                           "max_hours_per_half_day": 1})
    courses = _division_courses(db, school, [maths, maths, maths])
    return (courses,
            [slot(MON, H08), slot(MON, H08_30), slot(MON, H09)],
            [slot(MON, H08), slot(MON, H14), slot(TUE, H08)],
            -30_000)


def _subject_max_hours_per_day(db):
    """Maths/Maths obligatoire, au plus 1 h par jour : trois cours de 30 min le lundi (1h30, 30 min
    de trop) la violent ; un cours par jour la respecte. Pénalité : 30 min × hard 1000. Les
    contraintes « max heures par jour » des enseignants et des classes ne lisent pas ce champ
    pour une matière. « Même jour » est décoché explicitement, pour les mêmes raisons qu'au
    scénario précédent."""
    school, maths, _, slot = _setup(db)
    SubjectToSubjectConstraint.create(db, {"target_subject_a_id": maths.id, "target_subject_b_id": maths.id,
                                           "is_optional": False, "incompatible_same_day": False,
                                           "max_hours_per_day": 1})
    courses = _division_courses(db, school, [maths, maths, maths])
    return (courses,
            [slot(MON, H08), slot(MON, H08_30), slot(MON, H14)],
            [slot(MON, H08), slot(TUE, H08), slot(WED, H08)],
            -30_000)


def _already_enforced_control(db):
    """Témoin du montage : une règle voisine appliquée depuis longtemps par les deux moteurs
    (`max_presence_days_per_week`, au plus 1 jour de présence). Si ce scénario échoue, c'est le
    montage qu'il faut suspecter, pas les moteurs."""
    school, maths, _, slot = _setup(db)
    courses = _teacher_courses(db, school, maths, {"max_presence_days_per_week": 1}, 2)
    return courses, [slot(MON, H08), slot(TUE, H08)], [slot(MON, H08), slot(MON, H08_30)], -10_000


SCENARIOS = {
    "teacher_max_presence_hours_per_day": _teacher_max_presence_hours_per_day,
    "teacher_max_presence_hours_alternating_weeks": _teacher_max_presence_hours_alternating_weeks,
    "teacher_min_free_half_days_per_week": _teacher_min_free_half_days_per_week,
    "subject_min_free_half_days_between": _subject_min_free_half_days_between,
    "subject_min_free_half_days_between_optional": lambda db: _subject_min_free_half_days_between(db, is_optional=True),
    "subject_max_hours_per_half_day": _subject_max_hours_per_half_day,
    "subject_max_hours_per_day": _subject_max_hours_per_day,
    "control_max_presence_days_per_week": _already_enforced_control,
}


def _scores_of(engine, db, courses, placement) -> tuple[int, int]:
    _place(db, courses, placement)
    return _scores(engine, db, db.query(School).first().id)


@pytest.mark.parametrize("scenario", SCENARIOS)
@pytest.mark.parametrize("engine", ENGINES)
def test_rule_is_enforced(engine, scenario, db):
    courses, violating, respecting, _ = SCENARIOS[scenario](db)
    score_violating = _scores_of(engine, db, courses, violating)
    score_respecting = _scores_of(engine, db, courses, respecting)
    assert score_violating < score_respecting, (
        f"{engine} : « {scenario} » n'est pas appliquée — score {score_violating} pour l'emploi du "
        f"temps fautif, {score_respecting} pour le conforme.")


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_engines_agree_on_rule_penalty(scenario, db):
    """Test différentiel : mêmes scores (hard ET medium) dans les deux moteurs, et la pénalité hard
    attendue. Nécessite Timefold (ignoré sans, voir conftest.py)."""
    courses, violating, respecting, expected_hard_penalty = SCENARIOS[scenario](db)
    results = {}
    for engine in ENGINES:
        score_violating = _scores_of(engine, db, courses, violating)
        score_respecting = _scores_of(engine, db, courses, respecting)
        results[engine] = (score_violating, score_respecting)
    assert results["solverforge"] == results["timefold"], results
    (hard_violating, _), (hard_respecting, _) = results["solverforge"]
    assert hard_violating - hard_respecting == expected_hard_penalty, results
