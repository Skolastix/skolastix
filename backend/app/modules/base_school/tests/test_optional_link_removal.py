"""
« Supprimer les liens facultatifs » (wizards/optional_link_removal.py ; lot 5 de
proposition_pre_rentree.md) : seuls les liens créés automatiquement et sans élève en commun sont
ôtés ; un lien saisi à la main, ou qui a des élèves en commun, reste.
"""
from datetime import date

import pytest

from backend.app.modules.base_school.models.group import ClassPartLink
from backend.app.modules.base_school.models.student import StudentClassPartLink
from backend.app.modules.base_school.tests import test_student_class_part_link as _links
from backend.app.modules.base_school.tests.test_student_class_part_link import _scaffold
from backend.app.modules.base_school.wizards.optional_link_removal import (
    WizardOptionalLinkRemoval,
    link_summary,
    remove_optional_links,
)

pytestmark = pytest.mark.requires_modules("base_school_french")

# Fixture reprise de test_student_class_part_link.py (affectée, pas importée : ruff prenait chaque
# paramètre `db_session` pour la redéfinition d'un import inutilisé, F811).
db_session = _links.db_session


def _setup(db):
    """Allemand–Foot : élève en commun ; Anglais–Foot : automatique, sans élève ; plus un lien saisi
    à la main (recréé après suppression) — même partition interdite, donc Anglais–Foot rejoué."""
    ctx = _scaffold(db)
    for part in ("allemand", "foot"):
        StudentClassPartLink.create(db, {"student_id": ctx["student"].id, "class_part_id": ctx[part].id, "begin_date": date(2026, 9, 2)})
    return ctx


def test_summary_classifies_links(db_session):
    ctx = _setup(db_session)
    entry = link_summary(db_session, [ctx["division"].id])[ctx["division"].id]
    optional = entry["optional"]
    assert entry["total"] == 2 and entry["with_students"] == 1 and entry["manual"] == 0
    assert [(l.class_part_a_id, l.class_part_b_id) for l in optional] == [tuple(sorted((ctx["anglais"].id, ctx["foot"].id)))]


def test_removes_only_automatic_links_without_common_students(db_session):
    ctx = _setup(db_session)
    assert remove_optional_links(db_session, [ctx["division"].id]) == 1
    remaining = db_session.query(ClassPartLink).filter(ClassPartLink.division_id == ctx["division"].id).all()
    assert [(l.class_part_a_id, l.class_part_b_id) for l in remaining] == [tuple(sorted((ctx["allemand"].id, ctx["foot"].id)))]


def test_manual_link_is_kept(db_session):
    ctx = _setup(db_session)
    remove_optional_links(db_session, [ctx["division"].id])
    ClassPartLink.create(db_session, {"class_part_a_id": ctx["foot"].id, "class_part_b_id": ctx["anglais"].id})

    assert remove_optional_links(db_session, [ctx["division"].id]) == 0
    assert link_summary(db_session, [ctx["division"].id])[ctx["division"].id]["manual"] == 1


def test_wizard_preview_and_removal(db_session):
    ctx = _setup(db_session)
    wizard = WizardOptionalLinkRemoval()

    preview = wizard.rpc_preview(db_session, division_ids=[ctx["division"].id])
    assert preview["preview_rows"] == [{"id": ctx["division"].id, "division_label": "6A", "total": 2, "optional": 1, "with_students": 1, "manual": 0}]
    assert db_session.query(ClassPartLink).filter(ClassPartLink.division_id == ctx["division"].id).count() == 2

    result = wizard.rpc_remove(db_session, division_ids=[ctx["division"].id])
    assert "1 lien facultatif ôté" in result["result_html"]

    with pytest.raises(ValueError, match="au moins une classe"):
        wizard.rpc_preview(db_session, division_ids=[])
