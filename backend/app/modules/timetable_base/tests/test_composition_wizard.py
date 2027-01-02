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


def _field(fields, key):
    """Champ `key` d'une étape, groupes traversés."""
    for f in fields:
        if f.get("key") == key:
            return f
        found = _field(f.get("children") or [], key)
        if found:
            return found
    return None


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
    mapping_field = _field(step["fields"], "composition_mapping")
    columns = {c["key"]: c for c in mapping_field["widgetParams"]["columns"]}
    for key, parent_field in (("teacher_ids", "teacher_ids"), ("group_ids", "group_ids"),
                              ("class_part_ids", "class_part_ids"), ("division_targets", "division_ids")):
        assert columns[key]["domain"] == [["id", "in", {"field": f"parent.{parent_field}"}]]
    # Les salles restent ouvertes : la plupart des cours n'en déclarent aucune.
    assert "domain" not in columns["classroom_ids"]


def test_organisation_en_boutons_radio_avec_texte_d_attente():
    step = _compose_action()["steps"][0]
    mode_field = _field(step["fields"], "composition_mode")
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


# --- Lot 3 : mode simplifié (P2, D2, D3, D10) ---

@pytest.mark.parametrize("cases, mode", [
    ((True, False, False), 1), ((True, False, True), 2), ((True, True, False), 3), ((True, True, True), 4),
    ((False, True, False), 10), ((False, False, False), None), ((False, False, True), None),
])
def test_cases_du_mode_simplifie_vers_le_mode_d_edt(cases, mode):
    assert CompositionModes.mode_from_organisation(*cases) == mode
    if mode is not None:
        assert CompositionModes.organisation_from_mode(mode) == cases


def test_les_unes_en_dessous_des_autres_seule(db_session):  # noqa: F811 — fixture importée ci-dessus, reçue en paramètre
    """D3 (revue le 1er janvier) : la succession seule est le mode 10, ouvert avec l'étape 1 du calcul
    par séance. Les séances se suivent, la durée partagée en heures de grille ; le mode simplifié la
    garde, et l'organisation se retrouve d'après les séances."""
    assert CompositionModes.SUCCESSION_MODE == 10
    parent, *_rest, mapping = _prepare_parent_course(db_session)
    result = parent.rpc_preview_composition(db_session, None, mapping, side_by_side=False, stacked=True, alternate_weeks=False, use_full_mode=False)
    assert result["composition_mode"] == 10
    children = sorted(result["children_vals"], key=lambda c: c["parent_timeslot_offset"])
    assert sum(c["duration_minutes"] for c in children) == parent.duration_minutes
    assert children[0]["parent_timeslot_offset"] == 0 and children[1]["parent_timeslot_offset"] > 0
    parent.update(db_session, {"composition_config": {"mapping": mapping, "mode": 10}})
    assert (parent.composition_side_by_side, parent.composition_stacked, parent.composition_alternate_weeks) == (False, True, False)
    assert parent.composition_use_full_mode is False


def test_apercu_en_mode_simplifie(db_session):  # noqa: F811 — fixture importée ci-dessus, reçue en paramètre
    parent, *_rest, mapping = _prepare_parent_course(db_session)
    result = parent.rpc_preview_composition(db_session, None, mapping, side_by_side=True, stacked=False, alternate_weeks=True, use_full_mode=False)
    assert result["composition_mode"] == 2
    assert sorted(c["week_type"] for c in result["children_vals"]) == ["A", "A", "B", "B"]
    # Mode complet : le mode choisi l'emporte sur les cases.
    full = parent.rpc_preview_composition(db_session, 1, mapping, side_by_side=True, stacked=True, alternate_weeks=True, use_full_mode=True)
    assert full["composition_mode"] == 1


def test_apercu_refuse_une_organisation_sans_equivalent(db_session):  # noqa: F811 — fixture importée ci-dessus, reçue en paramètre
    from backend.app.modules.timetable_base.models.composition_mode import CompositionError
    parent, *_rest, mapping = _prepare_parent_course(db_session)
    with pytest.raises(CompositionError):
        parent.rpc_preview_composition(db_session, None, mapping, side_by_side=False, stacked=False, alternate_weeks=False, use_full_mode=False)


def test_cases_pre_cochees_d_apres_la_derniere_organisation(db_session):  # noqa: F811 — fixture importée ci-dessus, reçue en paramètre
    parent, *_rest, mapping = _prepare_parent_course(db_session)
    parent.update(db_session, {"composition_config": {"mapping": mapping, "mode": 4}})
    assert (parent.composition_side_by_side, parent.composition_stacked, parent.composition_alternate_weeks) == (True, True, True)
    assert parent.composition_use_full_mode is False
    parent.update(db_session, {"composition_config": {"mapping": mapping, "mode": 6}})
    assert parent.composition_use_full_mode is True


def test_deux_seances_de_meme_matiere_sur_une_classe_deux_moities(db_session):  # noqa: F811 — fixture importée ci-dessus, reçue en paramètre
    """D10 : une classe entière, deux professeurs de même matière : deux moitiés de classe (une
    partie par matière ne les distinguerait pas) ; de matières différentes : une partie par matière."""
    parent, teachers, _groups, divisions, *_ = _prepare_parent_course(db_session)
    for teacher in teachers:
        teacher.update(db_session, {"preferred_subject_id": parent.subject_id})
    course = Course.create(db_session, {
        "school_id": parent.school_id, "subject_id": parent.subject_id, "duration_minutes": 60, "week_type": "W",
        "teacher_ids": [t.id for t in teachers], "division_ids": [divisions[0].id],
    })
    rows = CompositionModes.default_mapping(course)
    assert [r["division_targets"] for r in rows] == [[{"id": divisions[0].id, "mode": "HALF_ALPHA"}]] * 2
    # L'aperçu annonce les deux moitiés à créer, sans rien créer.
    from backend.app.modules.base_school.models.group import Partition
    before = db_session.query(Partition).count()
    preview = course.rpc_preview_composition(db_session, 1, rows)
    assert any("à créer" in (c.get("pending_summary") or "") for c in preview["children_vals"])
    assert db_session.query(Partition).count() == before


# --- Lot 5 : décomposer un cours placé (P6, D5), cours simples à décomposer (D7) ---

def _place(db, course, minutes=480, slots=8):
    from backend.app.modules.timetable_base.models.timeslot import Timeslot
    created = [Timeslot.create(db, {"day_of_week": 2, "minutes_from_midnight": minutes + 30 * i}) for i in range(slots)]
    course.update(db, {"timeslot_id": created[0].id})
    return created


def test_decomposer_n_est_plus_reserve_aux_cours_non_places():
    assert "condition" not in _compose_action()
    ungroup = next(a for a in Course.__actions__ if a["id"] == "ungroup_courses_bulk")
    assert ungroup["condition"] == [["is_composed", "=", True]]


def test_cours_place_les_seances_prennent_son_creneau_plus_leur_decalage(db_session):  # noqa: F811 — fixture importée ci-dessus, reçue en paramètre
    parent, *_rest, mapping = _prepare_parent_course(db_session)
    slots = _place(db_session, parent)
    preview = parent.rpc_preview_composition(db_session, 3, mapping)
    labels = sorted({c["slot_label"] for c in preview["children_vals"]})
    assert labels == ["mar. 8 h – 9 h", "mar. 9 h – 10 h"]
    parent.rpc_save_composition(db_session, preview["children_vals"], mapping, 3)
    db_session.refresh(parent)
    assert parent.timeslot_id == slots[0].id
    assert sorted(c.timeslot_id for c in parent.children) == [slots[0].id, slots[0].id, slots[2].id, slots[2].id]
    assert all(c.status.value == "PLACED" for c in parent.children)


def test_cours_place_seance_hors_du_cours_refusee(db_session):  # noqa: F811 — fixture importée ci-dessus, reçue en paramètre
    parent, *_rest, mapping = _prepare_parent_course(db_session)
    _place(db_session, parent)
    preview = parent.rpc_preview_composition(db_session, 1, mapping)
    preview["children_vals"][1]["parent_timeslot_offset"] = 3  # 1 h 30 + 2 h > 2 h
    with pytest.raises(ValueError):
        parent.rpc_save_composition(db_session, preview["children_vals"], mapping, 1)


def test_cours_simple_a_plusieurs_professeurs_non_decompose(db_session):  # noqa: F811 — fixture importée ci-dessus, reçue en paramètre
    """D7 : plusieurs professeurs sans co-enseignement — « Non décomposé » ; co-enseignement, un seul
    professeur, ou séance d'un cours composé : pas de statut."""
    parent, teachers, _groups, divisions, *_ = _prepare_parent_course(db_session)
    course = Course.create(db_session, {
        "school_id": parent.school_id, "subject_id": parent.subject_id, "duration_minutes": 60, "week_type": "W",
        "teacher_ids": [t.id for t in teachers], "division_ids": [divisions[0].id],
    })
    assert course.decomposition_status.value == "UNVENTILATED"
    course.update(db_session, {"is_co_teaching": True})
    assert course.decomposition_status is None
    course.update(db_session, {"is_co_teaching": False, "teacher_ids": [teachers[0].id]})
    assert course.decomposition_status is None


def test_migration_statut_des_cours_simples(db_session):  # noqa: F811 — fixture importée ci-dessus, reçue en paramètre
    from sqlalchemy import text

    from backend.app.modules.timetable_base.migrations.v1_15_0 import (
        post_decomposition_status_of_simple_courses as migration,
    )
    parent, teachers, _groups, divisions, *_ = _prepare_parent_course(db_session)
    course = Course.create(db_session, {
        "school_id": parent.school_id, "subject_id": parent.subject_id, "duration_minutes": 60, "week_type": "W",
        "teacher_ids": [t.id for t in teachers], "division_ids": [divisions[0].id],
    })
    db_session.execute(text("UPDATE courses SET decomposition_status = NULL WHERE id = :id"), {"id": course.id})
    migration.migrate(db_session, "1.14.0")
    value = db_session.execute(text("SELECT decomposition_status FROM courses WHERE id = :id"), {"id": course.id}).scalar()
    assert value == "UNVENTILATED"
