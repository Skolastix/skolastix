"""
Assistant « Décomposer le cours », lot 1 de specs/proposition_decomposition_cours.md (P1) : repartir
des séances existantes, donner son public à chaque ligne d'une barrette de groupes, des
organisations lisibles (libellé, explication, pictogramme), des listes limitées au cours (D1).
"""
import json

import pytest

from backend.app.modules.base_school.models.group import ClassPart, Group, Partition
from backend.app.modules.timetable_base.models.composition_mode import CompositionModeOption, CompositionModes
from backend.app.modules.timetable_base.models.course import Course
from backend.app.modules.timetable_base.tests.test_composition_mode import _prepare_parent_course, db_session  # noqa: F401

pytestmark = pytest.mark.requires_modules("base_school_french")


def _compose_action():
    return next(a for a in Course.__actions__ if a["id"] == "compose_course")


def test_lignes_reprises_des_seances_existantes(db_session):  # noqa: F811 — fixture importée ci-dessus, reçue en paramètre
    parent, teachers, groups, _divisions, _periods, mapping = _prepare_parent_course(db_session)
    CompositionModes.apply(db_session, parent, 1, mapping)
    db_session.refresh(parent)
    assert not parent.composition_config

    rows = parent.composition_mapping
    assert [r["teacher_ids"] for r in rows] == [[teachers[0].id], [teachers[1].id]]
    assert [r["group_ids"] for r in rows] == [[groups[0].id], [groups[1].id]]
    assert all(r["id"] for r in rows)
    # Toutes les séances couvrent le cours entier, même semaine : « côte à côte ».
    assert parent.composition_mode == 1


def test_seance_avec_groupe_et_ses_parties_un_seul_type_de_public(db_session):  # noqa: F811 — fixture importée ci-dessus, reçue en paramètre
    """Une séance porte souvent un groupe ET ses parties de classe : la ligne garde le groupe, sinon
    l'assistant refuse la ligne (un seul type de public par ligne)."""
    parent, _teachers, groups, divisions, _periods, mapping = _prepare_parent_course(db_session)
    children = CompositionModes.apply(db_session, parent, 1, mapping)
    partition = Partition.create(db_session, {"code": "PX", "name": "PX", "division_id": divisions[0].id})
    part = ClassPart.create(db_session, {"name": "PX1", "partition_id": partition.id})
    children[0].update(db_session, {"class_part_ids": [part.id]})
    db_session.refresh(parent)
    row = parent.composition_mapping[0]
    assert row["group_ids"] == [groups[0].id]
    assert row["class_part_ids"] == [] and row["division_targets"] == []


def test_organisation_non_deduite_d_un_echange_a_mi_cours(db_session):  # noqa: F811 — fixture importée ci-dessus, reçue en paramètre
    parent, *_rest, mapping = _prepare_parent_course(db_session)
    CompositionModes.apply(db_session, parent, 3, mapping)
    db_session.refresh(parent)
    assert parent.composition_mode is None
    assert len(parent.composition_mapping) == 4


def test_barrette_de_groupes_chaque_ligne_recoit_le_groupe_de_sa_matiere(db_session):  # noqa: F811 — fixture importée ci-dessus, reçue en paramètre
    parent, teachers, _groups, divisions, *_ = _prepare_parent_course(db_session)
    subjects = [parent.subject_id]
    from backend.app.modules.base_school.models.subject import Subject
    other = db_session.query(Subject).filter(Subject.id != parent.subject_id).first()
    subjects.append(other.id)
    partition = Partition.create(db_session, {"code": "LV", "name": "LV2", "division_id": divisions[0].id})
    groups = []
    for index, subject_id in enumerate(subjects):
        part = ClassPart.create(db_session, {"name": f"P{index}", "partition_id": partition.id, "subject_id": subject_id})
        groups.append(Group.create(db_session, {"name": f"LV{index}", "class_part_ids": [part.id]}))
    # Le second professeur enseigne la seconde matière, le premier la première.
    teachers[0].update(db_session, {"preferred_subject_id": subjects[0]})
    teachers[1].update(db_session, {"preferred_subject_id": subjects[1]})
    course = Course.create(db_session, {
        "school_id": parent.school_id, "subject_id": subjects[0], "duration_minutes": 60, "week_type": "W",
        "teacher_ids": [t.id for t in teachers], "group_ids": [g.id for g in reversed(groups)],
    })

    rows = CompositionModes.default_mapping(course)
    assert [r["group_ids"] for r in rows] == [[groups[0].id], [groups[1].id]]
    # Chaque ligne a un professeur et un public : les organisations s'affichent.
    assert CompositionModes.get_available_modes(db_session, course, rows)


def test_organisations_lisibles(db_session):  # noqa: F811 — fixture importée ci-dessus, reçue en paramètre
    parent, *_rest, mapping = _prepare_parent_course(db_session)
    options = CompositionModeOption.read(db_session, {"course_id": parent.id, "mapping": json.dumps(mapping)})
    by_id = {o.id: o for o in options}
    assert by_id[1].name == "Côte à côte"
    assert by_id[3].name == "Échange à mi-cours"
    assert by_id[1].help
    assert by_id[1].image.startswith("data:image/svg+xml,")
    assert set(CompositionModeOption._fields) >= {"id", "name", "help", "image"}


def test_listes_de_l_assistant_limitees_au_cours():
    step = _compose_action()["steps"][0]
    mapping_field = next(f for f in step["fields"] if f["key"] == "composition_mapping")
    columns = {c["key"]: c for c in mapping_field["widgetParams"]["columns"]}
    for key, parent_field in (("teacher_ids", "teacher_ids"), ("group_ids", "group_ids"),
                              ("class_part_ids", "class_part_ids"), ("division_targets", "division_ids")):
        assert columns[key]["domain"] == [["id", "in", {"field": f"parent.{parent_field}"}]]
    # Les salles restent ouvertes : la plupart des cours n'en déclarent aucune.
    assert "domain" not in columns["classroom_ids"]


def test_organisation_en_boutons_radio_avec_texte_d_attente():
    step = _compose_action()["steps"][0]
    mode_field = next(f for f in step["fields"] if f["key"] == "composition_mode")
    assert mode_field["widget"] == "radio"
    assert mode_field["widgetParams"]["emptyText"]
    assert mode_field["dynamicOptionsFilter"]["sourceField"] == "composition_mapping"


# --- Lot 2 : mise en évidence des cours à décomposer (P5, D6) ---

def test_decomposer_mis_en_avant_tant_que_le_cours_est_a_decomposer():
    assert _compose_action()["highlight"] == [["decomposition_status", "in", ["UNVENTILATED", "PARTIALLY_VENTILATED"]]]


def test_statut_de_decomposition_en_pastille():
    info = Course.__table__.c.decomposition_status.info
    assert info["widget"] == "badge"
    assert info["widgetParams"]["colors"]["PARTIALLY_VENTILATED"] == "warning"
    assert {o["label"] for o in info["options"]} == {"Non décomposé", "Partiel", "Décomposé"}


def test_ecran_des_cours_bandeau_colonne_et_anomalie():
    from pathlib import Path
    ui = json.loads((Path(__file__).parents[1] / "ui.json").read_text(encoding="utf-8"))
    text = json.dumps(ui, ensure_ascii=False)
    assert '"id": "alert_partial_decomposition"' in text
    assert '"singleRecordAction": "compose_course"' in text
