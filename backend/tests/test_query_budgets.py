"""
Budgets de requêtes SQL des routes chaudes — audit d'architecture du 2026-12-29, TRANS-1 (voir
architecture.md § 9.L, « Budgets de requêtes SQL »).

Pourquoi : les lenteurs mesurées par l'audit (score après chaque dépôt, ouverture de la grille,
listes des grosses ressources, problème du solveur) viennent toutes de requêtes faites ligne par
ligne (N+1). Elles ne se voient pas dans les tests fonctionnels, qui tournent sur quelques lignes.
Ce fichier compte les requêtes de chaque route sur un même établissement construit à deux tailles
(`UNITS_SMALL`, puis `UNITS_LARGE` « unités »), et en tire deux nombres :

- le **coût fixe** (requêtes faites quelle que soit la taille : authentification, droits,
  paramètres, réglages de la grille…) ;
- le **coût par unité** (pente entre les deux tailles) : c'est lui qui trahit un N+1.

Une unité, c'est une classe avec ses 8 élèves, 2 parties de classe (et leurs liens élève–partie),
un groupe, 2 professeurs, une salle et 5 cours (classe entière, partie de classe, groupe ; 3 placés,
dont un avec une salle demandée).

Les bornes de `BUDGETS` sont celles **mesurées le 2026-12-29**, plus une petite marge : elles
empêchent toute régression, et les étapes suivantes du plan d'action (BACK-1 collecte en lot, BACK-2
champs calculés par lot, BACK-8 surcoût fixe, SEP-5 projection) les **resserrent** — une borne
trop large de plus de `SLACK_REPORT` déclenche un message qui invite à le faire (sans échouer).

Le comptage passe par l'écouteur `before_cursor_execute` du moteur de test (toutes les requêtes,
SAVEPOINT compris). Chaque route est appelée une première fois pour rien (caches et droits de
l'administrateur amorcés), puis mesurée.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Callable, Optional

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.database import current_db_user, get_db
from backend.app.core.models.base import Base
from backend.app.core.models.system_setting import SystemSetting
from backend.app.main import app
from backend.tests.db_test_utils import is_postgres_backend, make_admin_user_override, make_test_engine

# Mesuré dans la configuration complète (tous les modules de instance.example.yaml) : chaque module
# ajoute des champs aux mêmes ressources, donc des requêtes. Ignoré dans la passe « sans module ».
# Mesuré sur SQLite, le moteur de la CI : PostgreSQL applique les clés étrangères (l'établissement
# de test ne crée pas toutes les lignes de référence par défaut des cours) et compte autrement.
pytestmark = [
    pytest.mark.requires_modules("base_school_french", "timetable_preparation", "timetable_solver", "timetable_french"),
    pytest.mark.skipif(is_postgres_backend(), reason="budgets mesurés sur SQLite"),
]

UNITS_SMALL = 2
UNITS_LARGE = 4
STUDENTS_PER_UNIT = 8
# Au-delà de cet écart entre borne et mesure, le test signale (sans échouer) que la borne peut être
# resserrée.
SLACK_REPORT = 10

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_get_db():
    db = TestSessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@dataclass(frozen=True)
class Budget:
    """Bornes d'une route : requêtes fixes, et requêtes par unité ajoutée."""
    fixed: int
    per_unit: float


# Mesures du 2026-12-29 (fixe / par unité), resserrées après BACK-1 point 2 (collecte du solveur en
# lot) et BACK-8 point 3 (surcoût fixe), puis après BACK-2 et GEN-6 point 3 (2026-12-30 : champs
# calculés par lot, relations lues par les champs calculés chargées en lot, ligne de contraintes
# devenue une relation) ; la marge est de 3 requêtes sur le fixe et d'une demi-requête sur la pente
# (un N+1 sur une relation de cours, à 5 cours par unité, en ajoute au moins 5 par unité). Plus
# aucune liste n'a de pente : `teachers` 28 + 51 → 31 + 0, `courses` 45 + 42 → 50 + 0, `divisions`
# 25 + 15 → 26 + 0, `course_classroom_requirements` 18 + 2 → 19 + 0 ; le fixe monte d'une requête
# par relation chargée en lot. Score et problème : 36 + 45 et 41 + 54 avant BACK-1, 48 + 0 et 55 + 0.
# Champs calculés stockés (2026-12-30, core/models/stored.py) : les heures des enseignants, les
# effectifs des classes et les salles à attribuer d'un cours sont des colonnes, plus rien à charger
# pour les calculer à la lecture — `teachers` 31 → 28, `divisions` 26 → 25, `courses` 50 → 48.
BUDGETS: dict[str, Budget] = {
    # Ouverture de la grille et filtre par élève.
    "liste teachers": Budget(fixed=31, per_unit=0.5),
    "liste classrooms": Budget(fixed=21, per_unit=0.5),
    "liste divisions": Budget(fixed=28, per_unit=0.5),
    "liste non_teaching_staffs": Budget(fixed=18, per_unit=0.5),
    "liste courses": Budget(fixed=51, per_unit=0.5),
    "liste timeslots": Budget(fixed=20, per_unit=0.5),
    "liste course_classroom_requirements": Budget(fixed=22, per_unit=0.5),
    "liste sites": Budget(fixed=18, per_unit=0.5),
    "liste students": Budget(fixed=29, per_unit=0.5),
    # Projection légère de la grille (`?projection=grid`, architecture.md § 5.H) : 34 + 0, contre
    # 50 + 0 pour la liste complète.
    "liste courses (projection grid)": Budget(fixed=37, per_unit=0.5),
    # Recherche au serveur (SEP-5 temps 2, architecture.md § 5.I) : liste filtrée par un domaine
    # (relation traversée, recherche par nom d'un lien) et triée sur le nom d'un lien ; groupes
    # d'un many2one et d'un many2many avec agrégat. Aucune pente : une requête groupée, les noms
    # des groupes en une requête par modèle cible. Mesuré le 2026-12-30 : 22 + 0, 15 + 0 et 15 + 0.
    "liste courses (domaine et tri)": Budget(fixed=25, per_unit=0.5),
    "read_group courses (many2one)": Budget(fixed=18, per_unit=0.5),
    "read_group courses (many2many)": Budget(fixed=18, per_unit=0.5),
    # Champ calculé à méthode de recherche (décision n° 20 du suivi de l'audit, architecture.md § 5.I
    # point 6) : le comptage du point à traiter des projets d'accompagnement sans accompagnant, un
    # projet par unité ; la méthode calcule tous les projets lisibles en lot. Mesuré le 2026-12-30 :
    # 29 + 0 (avant le calcul en lot des heures d'accompagnement, la liste des 3 projets de la base de
    # démo coûtait 322 requêtes ; 40 après).
    "liste student_accompaniment_projects (méthode de recherche)": Budget(fixed=32, per_unit=0.5),
    # `read_group` avec `expand` (groupes dépliés d'office d'une liste, architecture.md § 5.I) : les
    # groupes et toutes leurs lignes complètes (les lignes de la liste des cours), lues pour tous les
    # groupes en une requête (fonction de fenêtre), puis comme une page de la liste (une requête par
    # relation chargée en lot) — mesuré le 2026-12-30 : 50 + 0 et 50 + 0, soit le `read_group` (15)
    # et la page de liste des cours (48) moins leurs requêtes communes ; sans pente, quel que soit le
    # nombre de groupes.
    "read_group courses (many2one, expand)": Budget(fixed=53, per_unit=0.5),
    "read_group courses (many2many, expand)": Budget(fixed=53, per_unit=0.5),
    # Calcul.
    "score": Budget(fixed=51, per_unit=0.5),
    "problème du solveur": Budget(fixed=58, per_unit=0.5),
    # Geste de la grille (audit GEN-5, `set_placement` par l'appel générique) : 69 + 0, mesuré le
    # 2026-12-30 ; 74 + 0 depuis le contrôle des parties de classe au placement (commit a56c056a,
    # « Placement à la main : contrôle des parties de classe ») — mesuré à l'identique sans les
    # écouteurs des champs stockés : un placement ne touche aucune de leurs dépendances.
    "geste de la grille (set_placement)": Budget(fixed=77, per_unit=0.5),
    # Écritures qui déclenchent le recalcul de champs stockés (core/models/stored.py, architecture.md
    # § 5.I), mesurées le 2026-12-30 : un élève qui change de classe (effectifs des deux classes et
    # de leurs liens MEF–classe), la durée d'un cours (heures de son enseignant) : 43 + 0 et 65 + 0.
    # Sans pente : le recalcul est fait en lot. Il coûte lui-même 8 et 12 requêtes (mesuré en
    # retirant ses écouteurs : 35 et 53 sans lui).
    "écriture students (effectifs recalculés)": Budget(fixed=46, per_unit=0.5),
    "écriture courses (heures des enseignants recalculées)": Budget(fixed=68, per_unit=0.5),
}


# --- Établissement de test -----------------------------------------------------------------------

def _build_school(db: Session, units: int) -> int:
    """Crée l'établissement à `units` unités ; renvoie l'identifiant de l'établissement."""
    from backend.app.modules.base_school.models.discipline import Discipline
    from backend.app.modules.base_school.models.division import Division
    from backend.app.modules.base_school.models.group import ClassPart, Group, Partition
    from backend.app.modules.base_school.models.mef import Mef, MefDivision
    from backend.app.modules.base_school.models.ref_grade import RefGrade
    from backend.app.modules.base_school.models.school import School
    from backend.app.modules.base_school.models.student import Student, StudentClassPartLink
    from backend.app.modules.base_school.models.subject import Subject
    from backend.app.modules.base_school.models.teacher import Teacher
    from backend.app.modules.timetable_base.models.classroom import Classroom
    from backend.app.modules.timetable_base.models.course import Course
    from backend.app.modules.timetable_base.models.course_classroom_requirement import CourseClassroomRequirement
    from backend.app.modules.timetable_base.models.modality import Modality
    from backend.app.modules.timetable_base.models.timeslot import Timeslot

    SystemSetting.create(db, {"key": "STANDARD_TIMESLOT_DURATION", "value": "60"})
    # Modalité par défaut des cours (`Course.modality_id`, défaut 1), comme dans une vraie base.
    Modality.create(db, {"code": "CG", "name": "COURS", "long_name": "COURS GENERAL"})
    school = School.create(db, {"uai": "1234567A", "name": "Collège Test"})
    discipline = Discipline.create(db, {"code": "GEN", "name": "Général"})
    subjects = [
        Subject.create(db, {"code": code, "code_nomenclature": f"NOM_{code}", "short_name": code,
                            "name": name, "discipline_id": discipline.id})
        for code, name in (("MATH", "Mathématiques"), ("FRAN", "Français"), ("LV2", "Langue vivante 2"))
    ]
    grade = RefGrade.create(db, {"name": "6EME"})
    mef = Mef.create(db, {
        "school_id": school.id, "code_national": "MEF_6", "name": "6e", "ref_grade_id": grade.id,
        "max_students_per_class": 30, "forecast_student_count": STUDENTS_PER_UNIT * units,
    })
    timeslots = [
        Timeslot.create(db, {"day_of_week": day, "minutes_from_midnight": minutes})
        for day in (1, 2) for minutes in (480, 540, 600)
    ]
    db.commit()

    for unit in range(units):
        letter = chr(ord("A") + unit)
        division = Division.create(db, {"code": f"6{letter}", "name": f"6e {letter}", "school_id": school.id,
                                        "student_count": STUDENTS_PER_UNIT})
        MefDivision.create(db, {"mef_id": mef.id, "division_id": division.id,
                                "forecast_student_count": STUDENTS_PER_UNIT})
        partition = Partition.create(db, {"code": f"6{letter}-LV", "name": "Langues", "division_id": division.id})
        parts = [ClassPart.create(db, {"partition_id": partition.id, "name": name}) for name in ("Allemand", "Espagnol")]
        group = Group.create(db, {"name": f"G6{letter}", "student_count": STUDENTS_PER_UNIT // 2,
                                  "class_part_ids": [parts[0].id]})
        teachers = [
            Teacher.create(db, {"code": f"T{letter}{index}", "first_name": "Prof", "last_name": f"{letter}{index}",
                                "school_id": school.id})
            for index in range(2)
        ]
        room = Classroom.create(db, {"code": f"S{letter}", "name": f"Salle {letter}", "school_id": school.id})
        for index in range(STUDENTS_PER_UNIT):
            student = Student.create(db, {"first_name": f"Élève {index}", "last_name": f"{letter}{index}",
                                          "mef_id": mef.id, "division_id": division.id})
            StudentClassPartLink.create(db, {"student_id": student.id, "class_part_id": parts[index % 2].id,
                                             "begin_date": date(2026, 9, 1)})
        db.commit()

        common = {"school_id": school.id, "duration_minutes": 60}
        placed = Course.create(db, {**common, "subject_id": subjects[0].id, "teacher_ids": [teachers[0].id],
                                    "division_ids": [division.id], "timeslot_id": timeslots[0].id})
        CourseClassroomRequirement.create(db, {"course_id": placed.id, "classroom_id": room.id, "quantity": 1})
        Course.create(db, {**common, "subject_id": subjects[1].id, "teacher_ids": [teachers[0].id],
                           "division_ids": [division.id], "timeslot_id": timeslots[1].id})
        Course.create(db, {**common, "subject_id": subjects[2].id, "teacher_ids": [teachers[1].id],
                           "class_part_ids": [parts[0].id], "timeslot_id": timeslots[2].id})
        Course.create(db, {**common, "subject_id": subjects[2].id, "teacher_ids": [teachers[1].id],
                           "class_part_ids": [parts[1].id]})
        Course.create(db, {**common, "subject_id": subjects[0].id, "teacher_ids": [teachers[1].id],
                           "group_ids": [group.id]})
        db.commit()
    return school.id


@pytest.fixture
def client():
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[current_db_user] = make_admin_user_override(get_db)
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(current_db_user, None)


def _count(client: TestClient, url: str) -> int:
    """Nombre de requêtes SQL d'un appel (déjà amorcé par un premier appel)."""
    assert client.get(url).status_code == 200
    statements: list[str] = []

    def count(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(test_engine, "before_cursor_execute", count)
    try:
        response = client.get(url)
    finally:
        event.remove(test_engine, "before_cursor_execute", count)
    assert response.status_code == 200, response.text
    return len(statements)


def _measure(client: TestClient, url_for: Callable[[int], str],
             extra: Optional[Callable[[Session], None]] = None) -> tuple[int, int]:
    """Requêtes de la route aux deux tailles, sur deux bases reconstruites de zéro. `extra` : données
    de plus, ajoutées à l'établissement de test (une par unité)."""
    counts = []
    for units in (UNITS_SMALL, UNITS_LARGE):
        Base.metadata.create_all(bind=test_engine)
        try:
            session = TestSessionLocal()
            try:
                school_id = _build_school(session, units)
                if extra is not None:
                    extra(session)
            finally:
                session.close()
            counts.append(_count(client, url_for(school_id)))
        finally:
            Base.metadata.drop_all(bind=test_engine)
    return counts[0], counts[1]


def _check(name: str, small: int, large: int) -> None:
    per_unit = (large - small) / (UNITS_LARGE - UNITS_SMALL)
    fixed = small - per_unit * UNITS_SMALL
    budget = BUDGETS.get(name)
    measured = f"{name} : {small} requêtes à {UNITS_SMALL} unités, {large} à {UNITS_LARGE} (fixe {fixed:g}, par unité {per_unit:g})"
    print(measured)
    assert budget is not None, f"pas de budget pour {measured}"
    assert per_unit <= budget.per_unit, f"N+1 ? {measured} ; budget par unité : {budget.per_unit:g}"
    assert fixed <= budget.fixed, f"surcoût fixe en hausse : {measured} ; budget fixe : {budget.fixed}"
    if budget.per_unit - per_unit >= 1 or budget.fixed - fixed >= SLACK_REPORT:
        print(f"  -> budget à resserrer : {budget}")


# Ouverture de la grille (timetable.ts::loadData : huit listes, puis les élèves pour le filtre) et
# listes des grosses ressources, à la taille de page du front (fetchAllGenericItems : 500).
GRID_LISTS = [
    "teachers", "classrooms", "divisions", "non_teaching_staffs", "courses", "timeslots?active=true",
    "course_classroom_requirements", "sites", "students",
]


@pytest.mark.parametrize("resource", GRID_LISTS)
def test_grid_and_resource_lists_query_budget(client, resource):
    path, _, query = resource.partition("?")
    suffix = f"&{query}" if query else ""
    small, large = _measure(client, lambda school_id: f"/api/generic/{path}?skip=0&limit=500{suffix}")
    _check(f"liste {path}", small, large)


def test_grid_projection_query_budget(client):
    """`GET /api/generic/courses?projection=grid` : les cours de la grille sans leurs champs coûteux
    (élèves, contraintes entre cours, durées pondérées…), à utiliser par la grille (SEP-5 temps 1)."""
    small, large = _measure(client, lambda school_id: "/api/generic/courses?skip=0&limit=500&projection=grid")
    _check("liste courses (projection grid)", small, large)


def test_filtered_list_query_budget(client):
    """`?domain=` et `order=` (SEP-5 temps 2) : la liste filtrée et triée au serveur, sans N+1."""
    # Tous les cours vérifient le domaine : la page grandit avec l'établissement.
    domain = '[["teacher_ids.first_name", "ilike", "prof"], ["subject_id", "ilike", "a"]]'
    small, large = _measure(client, lambda school_id: (
        f"/api/generic/courses?skip=0&limit=500&order=subject_id%20desc&domain={domain}"
        "&fields=subject_id,teacher_ids,division_ids,display_name"))
    _check("liste courses (domaine et tri)", small, large)


def _accompaniment_projects(session: Session) -> None:
    """Un projet d'accompagnement par classe, pour son premier élève, avec un accompagnant actif
    affecté au premier cours de la classe : les autres cours de l'élève sont « sans accompagnant »."""
    from backend.app.modules.base_school.models.division import Division
    from backend.app.modules.base_school.models.non_teaching_staff import NonTeachingStaff
    from backend.app.modules.base_school.models.ref_accompaniment_project_type import RefAccompanimentProjectType
    from backend.app.modules.base_school.models.student import (
        Student,
        StudentAccompanimentProject,
        StudentAccompanimentStaffLink,
    )
    from backend.app.modules.timetable_base.models.course import Course

    project_type = RefAccompanimentProjectType.create(session, {"code": "PPS", "name": "PPS", "has_timetable_adjustment": True})
    for division in session.query(Division).order_by(Division.id).all():
        student = session.query(Student).filter(Student.division_id == division.id).order_by(Student.id).first()
        staff = NonTeachingStaff.create(session, {"first_name": "AESH", "last_name": division.code, "role": "AESH",
                                                  "school_id": division.school_id})
        project = StudentAccompanimentProject.create(session, {"student_id": student.id, "project_type_id": project_type.id})
        StudentAccompanimentStaffLink.create(session, {"project_id": project.id, "non_teaching_staff_id": staff.id})
        course = session.query(Course).filter(Course.divisions.any(Division.id == division.id)).order_by(Course.id).first()
        course.update(session, {"non_teaching_staff_ids": [staff.id]})
    session.commit()


def test_computed_search_method_query_budget(client):
    """Filtre sur un champ calculé à méthode de recherche (`@exposed(search=…)`, architecture.md § 5.I
    point 6) : le comptage du point à traiter « Projets d'accompagnement dont des cours n'ont aucun
    accompagnant » (`?domain=&fields=id&limit=1`). La méthode calcule en lot, sans pente."""
    domain = '[["unaccompanied_course_count", ">", 0]]'
    small, large = _measure(
        client, lambda school_id: f"/api/generic/student_accompaniment_projects?domain={domain}&fields=id&limit=1",
        extra=_accompaniment_projects)
    _check("liste student_accompaniment_projects (méthode de recherche)", small, large)


@pytest.mark.parametrize("groupby, name", [("subject_id", "many2one"), ("teacher_ids", "many2many")])
def test_read_group_query_budget(client, groupby, name):
    """`read_group` (SEP-5 temps 2) : groupes, effectifs et somme des durées, sans N+1."""
    small, large = _measure(client, lambda school_id: (
        f"/api/generic/courses/read_group?groupby={groupby}&fields=duration_minutes:sum"))
    _check(f"read_group courses ({name})", small, large)


@pytest.mark.parametrize("groupby, name", [("subject_id", "many2one"), ("teacher_ids", "many2many")])
def test_read_group_expand_query_budget(client, groupby, name):
    """`read_group` avec `expand` : les premières lignes de chaque groupe en une requête, sans N+1
    (ni par groupe, ni par ligne)."""
    small, large = _measure(client, lambda school_id: (
        f"/api/generic/courses/read_group?groupby={groupby}&fields=duration_minutes:sum"
        "&expand=true&expand_limit=500&expand_orderby=subject_id"))
    _check(f"read_group courses ({name}, expand)", small, large)


def test_score_query_budget(client):
    """`GET /api/solver/score` : appelé après chaque dépôt en mode serveur (BACK-1)."""
    small, large = _measure(client, lambda school_id: f"/api/solver/score?school_id={school_id}")
    _check("score", small, large)


def test_solver_problem_query_budget(client):
    """`GET /api/solver/COURSE_PLACEMENT/problem` : problème du calcul navigateur, de l'aide au
    placement et du score locaux (lecture sans bail, `preview=true`)."""
    small, large = _measure(
        client, lambda school_id: f"/api/solver/COURSE_PLACEMENT/problem?school_id={school_id}&preview=true")
    _check("problème du solveur", small, large)


def test_grid_gesture_query_budget(client):
    """Geste de la grille : `set_placement`, méthode de `Course` appelée par le mécanisme générique
    (audit GEN-5) — placer un cours sur un créneau (contrôles de chevauchement compris), sans pente.
    Mesuré le 2026-12-30, quand les six routes de placement sont devenues des méthodes de `Course`."""
    from backend.app.modules.timetable_base.models.course import Course

    counts = []
    for units in (UNITS_SMALL, UNITS_LARGE):
        Base.metadata.create_all(bind=test_engine)
        try:
            session = TestSessionLocal()
            try:
                _build_school(session, units)
                course_id, timeslot_id = session.query(Course.id, Course.timeslot_id).filter(
                    Course.timeslot_id.isnot(None), Course.parent_id.is_(None)).order_by(Course.id).first()
            finally:
                session.close()
            url = f"/api/generic/courses/{course_id}/call/set_placement"
            # Amorçage : le cours est retiré, puis on compte sa remise en place.
            assert client.post(url, json={"kwargs": {"timeslot_id": None}}).status_code == 200
            statements: list[str] = []

            def count(conn, cursor, statement, parameters, context, executemany):
                statements.append(statement)

            event.listen(test_engine, "before_cursor_execute", count)
            try:
                response = client.post(url, json={"kwargs": {"timeslot_id": timeslot_id}})
            finally:
                event.remove(test_engine, "before_cursor_execute", count)
            assert response.status_code == 200, response.text
            counts.append(len(statements))
        finally:
            Base.metadata.drop_all(bind=test_engine)
    _check("geste de la grille (set_placement)", counts[0], counts[1])


# --- Surcoût fixe d'une requête (BACK-8 point 3) -------------------------------------------------

# Requêtes d'une lecture minimale (`GET /api/generic/timeslots/{id}`) avec la VRAIE chaîne
# d'authentification (cookie de session signé, `current_db_user`, `check_write_token`), mesurées le
# 2026-12-29 après BACK-8 point 3 : identité et compte (1), jeton d'écriture (1), modules inactifs
# (1), compte et groupes vus par la session système (1 + 1 par niveau de groupes), droits (2),
# la ligne demandée (1), paramètres et réglages de la grille (2). Avant : 23 sur la base de démo,
# dont 7 doublons exacts (relus après le commit de `get_write_token`).
SIMPLE_READ_BUDGET = 12


def test_simple_read_fixed_overhead_with_real_authentication():
    """Chaque requête de l'application paie ce surcoût : borné, et sans aucune requête refaite à
    l'identique (même texte, mêmes paramètres) — signe d'objets expirés par un commit en cours de
    requête, ou d'une relation chargée deux fois."""
    from collections import Counter
    from datetime import datetime, timezone

    from backend.app.core.instance_session import COOKIE_NAME, _serializer
    from backend.app.core.models.access import ResGroup
    from backend.app.core.models.user import User, UserIdentityProvider
    from backend.app.core.modules.security import sync_rights
    from backend.app.modules.timetable_base.models.timeslot import Timeslot

    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    try:
        session = TestSessionLocal()
        try:
            _build_school(session, UNITS_SMALL)
            sync_rights(session)  # tous les groupes, avec leurs groupes impliqués, comme une vraie base
            user = User.create(session, {"first_name": "Ada", "last_name": "Admin", "email": "ada@example.org"})
            session.query(ResGroup).filter(ResGroup.name == "Admin").one().update(session, {"user_ids": [user.id]})
            UserIdentityProvider.create(session, {"user_id": user.id, "provider_key": "local", "external_subject": "ada"})
            timeslot_id = session.query(Timeslot.id).first()[0]
            session.commit()
        finally:
            session.close()

        client = TestClient(app)
        client.cookies.set(COOKIE_NAME, _serializer.dumps({
            "provider_key": "local", "subject": "ada", "db_slug": "timetable", "sid": "budget",
            "logged_in_at": datetime.now(timezone.utc).isoformat(),
        }))
        url = f"/api/generic/timeslots/{timeslot_id}"
        assert client.get(url).status_code == 200, "amorçage (et première connexion : last_login_at)"
        statements: list[tuple[str, str]] = []

        def record(conn, cursor, statement, parameters, context, executemany):
            statements.append((statement, repr(parameters)))

        event.listen(test_engine, "before_cursor_execute", record)
        try:
            response = client.get(url)
        finally:
            event.remove(test_engine, "before_cursor_execute", record)
        assert response.status_code == 200, response.text
        print(f"lecture simple : {len(statements)} requêtes")
        duplicates = [statement for statement, count in Counter(statements).items() if count > 1]
        assert not duplicates, f"requêtes refaites à l'identique : {duplicates}"
        assert len(statements) <= SIMPLE_READ_BUDGET, (
            f"surcoût fixe en hausse : {len(statements)} requêtes ; budget : {SIMPLE_READ_BUDGET}\n"
            + "\n".join(" ".join(statement.split())[:120] for statement, _ in statements))
    finally:
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=test_engine)


# --- Photos hors des listes (FRONT-7) ------------------------------------------------------------

# Ce qu'une photo ajoute au plus à une ligne de liste : l'empreinte de sa vignette (12 caractères à
# la place de `null`), jamais la photo (30 ko encodée en base64, architecture.md § 15.AR).
PHOTO_BYTES_PER_ROW = 16


def _photo_value() -> dict:
    """Photo d'identité de synthèse d'environ 22 ko (du bruit, qui se compresse mal)."""
    import base64
    import io

    from PIL import Image

    out = io.BytesIO()
    Image.effect_noise((200, 260), 40).convert("RGB").save(out, "JPEG", quality=70)
    return {"filename": "photo.jpg", "mime_type": "image/jpeg", "data_base64": base64.b64encode(out.getvalue()).decode()}


def _list_size_and_queries(client: TestClient, url: str) -> tuple[int, int, bytes]:
    queries = _count(client, url)
    body = client.get(url).content
    return len(body), queries, body


@pytest.mark.parametrize("resource", ["teachers", "students", "non_teaching_staffs"])
def test_list_response_size_does_not_grow_with_photos(client, resource):
    """Taille d'une liste avec et sans photos, et nombre de requêtes : la photo n'est ni lue dans la
    base (colonne chargée à la demande) ni renvoyée ; la ligne ne gagne que l'empreinte."""
    from backend.app.core.api.generic import MODEL_MAP

    model = MODEL_MAP[resource]
    url = f"/api/generic/{resource}?skip=0&limit=500"
    Base.metadata.create_all(bind=test_engine)
    try:
        session = TestSessionLocal()
        try:
            school_id = _build_school(session, UNITS_SMALL)
            if not session.query(model).count():  # personnels : absents de l'établissement de test
                for index in range(3):
                    model.create(session, {"first_name": "Ada", "last_name": f"Personnel {index}",
                                           "role": "AESH", "school_id": school_id})
                session.commit()
            size_before, queries_before, _ = _list_size_and_queries(client, url)
            records = session.query(model).all()
            photo = _photo_value()
            for record in records:
                record.update(session, {"photo": photo})
            session.commit()
            rows = len(records)
        finally:
            session.close()
        size_after, queries_after, body = _list_size_and_queries(client, url)
    finally:
        Base.metadata.drop_all(bind=test_engine)
    print(f"liste {resource} : {rows} lignes, {size_before} octets sans photos, {size_after} avec")
    assert b"data_base64" not in body
    assert queries_after == queries_before, "la liste lit les photos dans la base"
    assert size_after - size_before <= PHOTO_BYTES_PER_ROW * rows, (
        f"liste {resource} : {size_after - size_before} octets de plus avec des photos, "
        f"budget {PHOTO_BYTES_PER_ROW} par ligne ({rows} lignes)")


# Requêtes d'un avatar (`GET /api/avatar/...`) avec la VRAIE chaîne d'authentification : la route
# allégée n'a pas de jeton d'écriture et lit la vignette en une requête, sans relation ; le reste est
# le surcoût fixe de toute requête authentifiée (identité, modules inactifs, compte et groupes vus
# par la session système, droits) — 8 mesurées le 2026-12-30, contre 12 pour une lecture simple.
AVATAR_BUDGET = 8


def test_avatar_fixed_overhead_with_real_authentication():
    from collections import Counter
    from datetime import datetime, timezone

    from backend.app.core.instance_session import COOKIE_NAME, _serializer
    from backend.app.core.models.access import ResGroup
    from backend.app.core.models.user import User, UserIdentityProvider
    from backend.app.core.modules.security import sync_rights
    from backend.app.modules.base_school.models.teacher import Teacher

    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    try:
        session = TestSessionLocal()
        try:
            _build_school(session, UNITS_SMALL)
            sync_rights(session)
            user = User.create(session, {"first_name": "Ada", "last_name": "Admin", "email": "ada@example.org"})
            session.query(ResGroup).filter(ResGroup.name == "Admin").one().update(session, {"user_ids": [user.id]})
            UserIdentityProvider.create(session, {"user_id": user.id, "provider_key": "local", "external_subject": "ada"})
            teacher = session.query(Teacher).first()
            teacher.update(session, {"photo": _photo_value()})
            session.commit()
            url = f"/api/avatar/timetable/teachers/{teacher.id}/photo?v={teacher.photo_128_version}"
        finally:
            session.close()

        client = TestClient(app)
        client.cookies.set(COOKIE_NAME, _serializer.dumps({
            "provider_key": "local", "subject": "ada", "db_slug": "timetable", "sid": "budget",
            "logged_in_at": datetime.now(timezone.utc).isoformat(),
        }))
        assert client.get(url).status_code == 200, "amorçage (et première connexion : last_login_at)"
        statements: list[tuple[str, str]] = []

        def record(conn, cursor, statement, parameters, context, executemany):
            statements.append((statement, repr(parameters)))

        event.listen(test_engine, "before_cursor_execute", record)
        try:
            response = client.get(url)
        finally:
            event.remove(test_engine, "before_cursor_execute", record)
        assert response.status_code == 200, response.text
        assert response.headers["cache-control"] == "private, max-age=31536000, immutable"
        print(f"avatar : {len(statements)} requêtes")
        duplicates = [statement for statement, count in Counter(statements).items() if count > 1]
        assert not duplicates, f"requêtes refaites à l'identique : {duplicates}"
        assert len(statements) <= AVATAR_BUDGET, (
            f"avatar : {len(statements)} requêtes ; budget : {AVATAR_BUDGET}\n"
            + "\n".join(" ".join(statement.split())[:120] for statement, _ in statements))
    finally:
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=test_engine)


def _measure_write(client: TestClient, request_for: Callable[[Session], tuple[str, dict, dict]]) -> tuple[int, int]:
    """Requêtes d'une écriture (`PATCH`) aux deux tailles. `request_for(session)` renvoie l'adresse, le
    corps d'amorçage (une écriture différente, qui chauffe les caches et les droits) et le corps
    mesuré."""
    counts = []
    for units in (UNITS_SMALL, UNITS_LARGE):
        Base.metadata.create_all(bind=test_engine)
        try:
            session = TestSessionLocal()
            try:
                _build_school(session, units)
                url, priming, measured = request_for(session)
            finally:
                session.close()
            assert client.patch(url, json=priming).status_code == 200
            statements: list[str] = []

            def count(conn, cursor, statement, parameters, context, executemany):
                statements.append(statement)

            event.listen(test_engine, "before_cursor_execute", count)
            try:
                response = client.patch(url, json=measured)
            finally:
                event.remove(test_engine, "before_cursor_execute", count)
            assert response.status_code == 200, response.text
            counts.append(len(statements))
        finally:
            Base.metadata.drop_all(bind=test_engine)
    return counts[0], counts[1]


def test_stored_fields_write_query_budget(client):
    """Écritures qui recalculent des champs stockés : un élève change de classe, un cours change de
    durée. Le recalcul est fait en lot, dans la même transaction : aucune pente."""
    from backend.app.modules.base_school.models.division import Division
    from backend.app.modules.base_school.models.student import Student
    from backend.app.modules.timetable_base.models.course import Course

    def move_student(session):
        first, second = session.query(Division).order_by(Division.id).limit(2).all()
        student = session.query(Student).filter(Student.division_id == first.id).order_by(Student.id).first()
        return f"/api/generic/students/{student.id}", {"first_name": "Amorce"}, {"division_id": second.id}

    small, large = _measure_write(client, move_student)
    _check("écriture students (effectifs recalculés)", small, large)

    def course_duration(session):
        course = session.query(Course).filter(Course.parent_id.is_(None), Course.timeslot_id.is_(None)).order_by(Course.id).first()
        return f"/api/generic/courses/{course.id}", {"duration_minutes": 120}, {"duration_minutes": 60}

    small, large = _measure_write(client, course_duration)
    _check("écriture courses (heures des enseignants recalculées)", small, large)
