"""
Placement à la main et parties de classe (spec.md BR-001, « Contrôle immédiat au placement à la
main » ; constat C13 de specs/archive/proposition_pre_rentree.md).

Le contrôle d'un placement (`Course.validate_placement_conflicts`) raisonne, côté élèves, comme le
moteur : un cours de classe entière occupe toutes les parties de sa classe, un cours de groupe les
parties de son groupe ; deux cours qui se chevauchent sont refusés s'ils ont une partie en commun,
ou deux parties liées (`ClassPartLink`).

Scénario : la 4e B a deux partitions, LV2 (Espagnol, Allemand) et LATIN (Latin). Les parties
d'Espagnol et d'Allemand sont liées d'office à celle de Latin (partitions différentes), pas entre
elles (même partition : disjointes). Chaque cours a son propre enseignant, pour que seul le
contrôle des élèves puisse refuser.
"""
import pytest
from sqlalchemy.orm import sessionmaker

from backend.app.core.models import SystemSetting
from backend.app.core.models.base import Base
from backend.app.modules.base_school.models.discipline import Discipline
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.group import ClassPart, ClassPartLink, Group, Partition
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.subject import Subject
from backend.app.modules.base_school.models.teacher import Teacher
from backend.app.modules.timetable_base.models.course import Course, PlacementConflictError
from backend.app.modules.timetable_base.models.grid_day_settings import GridDaySettings
from backend.app.modules.timetable_base.models.timeslot import Timeslot
from backend.tests.db_test_utils import make_test_engine

pytestmark = pytest.mark.requires_modules("base_school_french")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=test_engine)
    db = TestSessionLocal()
    try:
        SystemSetting.create(db, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        for day_of_week in range(1, 8):
            db.execute(Base.metadata.tables["grid_day_settings"].insert().values(day_of_week=day_of_week))
        db.commit()
        monday = db.query(GridDaySettings).filter(GridDaySettings.day_of_week == 1).first()
        monday.update(db, {"hour_day_start_minutes_after_midnight": 480, "hour_day_end_minutes_after_midnight": 720})
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


def _slot(db, minutes):
    return db.query(Timeslot).filter(Timeslot.day_of_week == 1, Timeslot.minutes_from_midnight == minutes).one()


@pytest.fixture
def ctx(db_session):
    db = db_session
    school = School.create(db, {"uai": "1234567A", "name": "Collège Test"})
    d4b = Division.create(db, {"code": "4B", "name": "4e B", "school_id": school.id})
    discipline = Discipline.create(db, {"code": "LET", "name": "Lettres"})
    subject = Subject.create(db, {"code": "LV2", "code_nomenclature": "LV2X", "short_name": "LV2", "name": "Langue", "discipline_id": discipline.id})
    lv2 = Partition.create(db, {"code": "4B-LV2", "name": "LV2", "division_id": d4b.id})
    latin = Partition.create(db, {"code": "4B-LATIN", "name": "LATIN", "division_id": d4b.id})
    esp = ClassPart.create(db, {"name": "ESP", "partition_id": lv2.id})
    alle = ClassPart.create(db, {"name": "ALL", "partition_id": lv2.id})
    lat = ClassPart.create(db, {"name": "LAT", "partition_id": latin.id})
    groups = {
        key: Group.create(db, {"name": name, "class_part_ids": [part.id]})
        for key, name, part in (("esp", "4BESP", esp), ("all", "4BALL", alle), ("lat", "4BLAT", lat))
    }
    teacher_count = [0]

    def teacher():
        teacher_count[0] += 1
        n = teacher_count[0]
        return Teacher.create(db, {"code": f"T{n}", "first_name": f"Prof{n}", "last_name": f"Nom{n}", "school_id": school.id})

    def course(minutes=600, **targets):
        vals = {"subject_id": subject.id, "school_id": school.id, "duration_minutes": 60, "teacher_ids": [teacher().id]}
        if minutes is not None:
            vals["timeslot_id"] = _slot(db, minutes).id
        vals.update(targets)
        return Course.create(db, vals)

    db.commit()
    return {"db": db, "d4b": d4b, "esp": esp, "all": alle, "lat": lat, "groups": groups, "course": course}


def _refused(ctx, **targets) -> PlacementConflictError:
    with pytest.raises(PlacementConflictError) as excinfo:
        ctx["course"](**targets)
    ctx["db"].rollback()
    return excinfo.value


def test_links_are_created_between_partitions_only(ctx):
    db = ctx["db"]
    pairs = {(l.class_part_a_id, l.class_part_b_id) for l in db.query(ClassPartLink).all()}
    esp, alle, lat = ctx["esp"].id, ctx["all"].id, ctx["lat"].id
    assert pairs == {(min(esp, lat), max(esp, lat)), (min(alle, lat), max(alle, lat))}


def test_whole_class_then_group_of_that_class_is_refused(ctx):
    whole = ctx["course"](division_ids=[ctx["d4b"].id])
    error = _refused(ctx, group_ids=[ctx["groups"]["esp"].id])
    assert "partie de classe commune" in str(error)
    assert [c["course_id"] for c in error.conflicts] == [whole.id]
    assert {r["type"] for r in error.conflicts[0]["resources"]} == {"class_part"}


def test_group_then_whole_class_is_refused(ctx):
    ctx["course"](group_ids=[ctx["groups"]["esp"].id])
    error = _refused(ctx, division_ids=[ctx["d4b"].id])
    assert "partie de classe commune" in str(error)


def test_two_courses_of_the_same_group_are_refused(ctx):
    ctx["course"](group_ids=[ctx["groups"]["esp"].id])
    error = _refused(ctx, group_ids=[ctx["groups"]["esp"].id])
    assert "partie de classe commune" in str(error)


def test_two_courses_of_the_same_class_part_are_refused(ctx):
    ctx["course"](class_part_ids=[ctx["esp"].id])
    error = _refused(ctx, class_part_ids=[ctx["esp"].id])
    assert "partie de classe commune" in str(error)


def test_linked_parts_are_refused(ctx):
    esp_course = ctx["course"](group_ids=[ctx["groups"]["esp"].id])
    error = _refused(ctx, group_ids=[ctx["groups"]["lat"].id])
    assert "parties de classe liées" in str(error)
    assert [c["course_id"] for c in error.conflicts] == [esp_course.id]


def test_parts_of_the_same_partition_can_run_together(ctx):
    """Espagnol et Allemand : même partition, donc jamais les mêmes élèves — aligner les LV2."""
    ctx["course"](group_ids=[ctx["groups"]["esp"].id])
    ctx["course"](group_ids=[ctx["groups"]["all"].id])


def test_removed_link_lets_the_parts_run_together(ctx):
    """Aucun latiniste n'est hispaniste : une fois le lien ôté, les deux cours se placent ensemble."""
    db, esp, lat = ctx["db"], ctx["esp"].id, ctx["lat"].id
    link = db.query(ClassPartLink).filter(
        ClassPartLink.class_part_a_id == min(esp, lat), ClassPartLink.class_part_b_id == max(esp, lat)
    ).one()
    link.delete(db)
    db.commit()
    ctx["course"](group_ids=[ctx["groups"]["esp"].id])
    ctx["course"](group_ids=[ctx["groups"]["lat"].id])


def test_non_overlapping_slots_are_accepted(ctx):
    ctx["course"](division_ids=[ctx["d4b"].id], minutes=600)
    ctx["course"](group_ids=[ctx["groups"]["esp"].id], minutes=660)


def test_moving_a_course_onto_a_busy_slot_is_refused(ctx):
    """Déplacer (update) suit la même règle que créer déjà placé."""
    db = ctx["db"]
    ctx["course"](division_ids=[ctx["d4b"].id], minutes=600)
    group_course = ctx["course"](group_ids=[ctx["groups"]["esp"].id], minutes=660)
    with pytest.raises(PlacementConflictError):
        group_course.update(db, {"timeslot_id": _slot(db, 600).id})
    db.rollback()


def test_adding_a_group_to_a_placed_course_is_checked(ctx):
    """Changer les groupes d'un cours placé repasse le contrôle (group_ids dans @constrains)."""
    db = ctx["db"]
    ctx["course"](group_ids=[ctx["groups"]["esp"].id], minutes=600)
    other = ctx["course"](group_ids=[ctx["groups"]["all"].id], minutes=600)
    with pytest.raises(PlacementConflictError):
        other.update(db, {"group_ids": [ctx["groups"]["all"].id, ctx["groups"]["lat"].id]})
    db.rollback()


def _composed(ctx, minutes, *group_keys):
    """Cours composé (alignement) placé à `minutes`, un enfant par groupe, chacun son enseignant."""
    db = ctx["db"]
    parent = ctx["course"](minutes=None)
    parent.update(db, {"is_composed": True})
    children = [ctx["course"](minutes=None, parent_id=parent.id, group_ids=[ctx["groups"][key].id]) for key in group_keys]
    parent.update(db, {"timeslot_id": _slot(db, minutes).id})
    db.commit()
    return parent, children


def test_aligned_children_of_one_composed_course_run_together(ctx):
    """Orthogonalité structurelle (BR-001, règle 1) : les enfants d'un même cours composé sont un
    seul événement — l'alignement est voulu, même sur des parties liées (Espagnol et Latin) ; le
    contrôle des parties de classe ne les oppose ni entre eux ni à leur parent."""
    db = ctx["db"]
    parent, children = _composed(ctx, 600, "esp", "lat")
    for child in children:
        db.refresh(child)
        assert child.timeslot_id == parent.timeslot_id  # les deux enfants au même créneau
    # Déplacer le cours composé entier reste possible ; les enfants suivent.
    parent.update(db, {"timeslot_id": _slot(db, 660).id})
    db.commit()
    for child in children:
        db.refresh(child)
        assert child.timeslot_id == _slot(db, 660).id


def test_course_of_the_class_against_an_aligned_course_is_refused(ctx):
    """L'alignement ne protège que ses propres enfants : un cours de la classe entière au même
    moment occupe les élèves des groupes alignés, il est refusé."""
    _composed(ctx, 600, "esp", "all")
    error = _refused(ctx, division_ids=[ctx["d4b"].id])
    assert "partie de classe commune" in str(error)


def _remove_esp_lat_link(ctx):
    db, esp, lat = ctx["db"], ctx["esp"].id, ctx["lat"].id
    db.query(ClassPartLink).filter(
        ClassPartLink.class_part_a_id == min(esp, lat), ClassPartLink.class_part_b_id == max(esp, lat)
    ).one().delete(db)
    db.commit()


def test_manual_link_refused_when_courses_already_run_together(ctx):
    """Lot 5 de proposition_pre_rentree.md : ajouter à la main un lien que des cours déjà placés
    contredisent est refusé, avec les cours en cause, comme le placement refuse un chevauchement."""
    _remove_esp_lat_link(ctx)
    esp_course = ctx["course"](group_ids=[ctx["groups"]["esp"].id])
    lat_course = ctx["course"](group_ids=[ctx["groups"]["lat"].id])

    with pytest.raises(ValueError, match="1 paire de cours déjà placés en même temps") as excinfo:
        ClassPartLink.create(ctx["db"], {"class_part_a_id": ctx["lat"].id, "class_part_b_id": ctx["esp"].id})
    assert esp_course.display_name in str(excinfo.value) and lat_course.display_name in str(excinfo.value)


def test_manual_link_accepted_when_courses_do_not_overlap(ctx):
    _remove_esp_lat_link(ctx)
    ctx["course"](group_ids=[ctx["groups"]["esp"].id], minutes=600)
    ctx["course"](group_ids=[ctx["groups"]["lat"].id], minutes=660)

    link = ClassPartLink.create(ctx["db"], {"class_part_a_id": ctx["lat"].id, "class_part_b_id": ctx["esp"].id})
    assert link.is_system_generated is False and link.division_id == ctx["d4b"].id


def test_system_link_is_not_blocked_by_placed_courses(ctx):
    """Un lien posé par l'application (élève inscrit dans les deux parties) ne bloque pas : le
    conflit est signalé par le placement."""
    _remove_esp_lat_link(ctx)
    ctx["course"](group_ids=[ctx["groups"]["esp"].id])
    ctx["course"](group_ids=[ctx["groups"]["lat"].id])

    link = ClassPartLink.create(ctx["db"], {"class_part_a_id": ctx["lat"].id, "class_part_b_id": ctx["esp"].id, "_system_write": True})
    assert link.is_system_generated is True
