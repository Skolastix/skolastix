"""Skills et recherche documentaire de l'assistant (lots 3 et 5 de specs/archive/reflexion_integration_llm.md)."""
from dataclasses import dataclass
from pathlib import Path

import pytest

from backend.app.modules.llm_base import knowledge

pytestmark = pytest.mark.requires_modules("llm_base")


@dataclass
class FakeManifest:
    name: str
    path: Path


@pytest.fixture
def modules(tmp_path, monkeypatch):
    """Deux modules factices, l'un avec un skill valide, un skill invalide et une doc."""
    planning = tmp_path / "planning"
    (planning / "llm" / "skills").mkdir(parents=True)
    (planning / "llm" / "skills" / "trouver_salle.md").write_text(
        "---\nname: trouver_salle\ndescription: Trouver une salle libre pour un cours.\n---\n1. Appeler find_free_rooms.\n",
        encoding="utf-8")
    (planning / "llm" / "skills" / "sans_entete.md").write_text("Pas d'en-tête.", encoding="utf-8")
    (planning / "doc").mkdir()
    (planning / "doc" / "salles.md").write_text("# Salles\n\n## Salles spécialisées\n\nLes laboratoires de sciences accueillent les travaux pratiques.\n", encoding="utf-8")
    other = tmp_path / "other"
    (other / "llm" / "skills").mkdir(parents=True)
    (other / "llm" / "skills" / "bilan.md").write_text("---\nname: bilan_avant_calcul\ndescription: Faire le point avant un calcul.\n---\nÉtapes.", encoding="utf-8")
    manifests = [FakeManifest("planning", planning), FakeManifest("other", other)]
    monkeypatch.setattr(knowledge, "_active_modules", lambda inactive: [m for m in manifests if m.name not in inactive])
    knowledge._index_cache.clear()
    return manifests


def test_skills_of_active_modules_only(modules):
    assert [skill.name for skill in knowledge.list_skills()] == ["bilan_avant_calcul", "trouver_salle"]
    assert [skill.name for skill in knowledge.list_skills(frozenset({"other"}))] == ["trouver_salle"]
    skill = knowledge.get_skill("trouver_salle")
    assert skill.module == "planning" and skill.content == "1. Appeler find_free_rooms."
    assert knowledge.get_skill("sans_entete") is None


def test_documentation_includes_module_docs_and_ranks_by_keywords(modules):
    results = knowledge.search_documentation("laboratoire sciences")
    assert results and results[0]["source"] == "planning/doc/salles.md"
    assert results[0]["title"] == "Salles › Salles spécialisées"
    assert knowledge.search_documentation("laboratoire", frozenset({"planning"})) == [] or all(
        r["source"].startswith("user_doc/") for r in knowledge.search_documentation("laboratoire", frozenset({"planning"})))


def test_markdown_is_split_by_section_with_its_title_trail():
    passages = knowledge.split_markdown("# Guide\n\nIntro.\n\n## Connexion\n\nTexte A.\n\n### Mot de passe\n\nTexte B.\n\n```\n# pas un titre\n```\n", "guide.md")
    assert [p.title for p in passages] == ["Guide", "Guide › Connexion", "Guide › Connexion › Mot de passe"]
    assert "# pas un titre" in passages[-1].text


def test_tokenizer_ignores_accents_case_and_plural():
    assert knowledge.tokenize("Les Créneaux réservés") == knowledge.tokenize("creneau reserve")


def test_real_user_guides_are_indexed():
    knowledge._index_cache.clear()
    results = knowledge.search_documentation("mot de passe oublié")
    assert results and results[0]["source"].startswith("user_doc/")


def test_candidate_skill_drafts_are_well_formed():
    """Les brouillons de skills (llm/skill_drafts) s'activent en les déplaçant : ils doivent déjà se lire."""
    drafts = sorted(knowledge.REPO_ROOT.glob("backend/app/modules/*/llm/skill_drafts/*.md"))
    assert {path.stem for path in drafts} == {"expliquer_cours_non_place", "bilan_avant_calcul", "trouver_salle", "verifier_service_enseignant"}
    for path in drafts:
        skill = knowledge._parse_skill(path, path.parts[-4])
        assert skill is not None and skill.name == path.stem and skill.content
