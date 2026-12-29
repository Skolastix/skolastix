"""
Clé `guide` des menus (ui.json des modules) : chaque écran qui en porte une ouvre, depuis le menu
« Aide » de la barre du haut, une section du guide en ligne (voir spec.md, « Aide et forum »).
Ce test garantit qu'aucune ne pointe vers une page ou une ancre absente : un titre du guide
renommé dans `user_doc/` doit entraîner la correction de la clé.

Ancres : celles du site public, calculées comme GitHub (site/.vitepress/config.mts::githubSlugify) ;
nom de page de chaque guide : table GUIDES de site/scripts/sync-docs.mjs, lue ici plutôt que recopiée.
"""
import re
import unicodedata
from pathlib import Path

from backend.app.core.modules.ui import assembled_ui

ROOT = Path(__file__).resolve().parents[2]


def github_slug(title: str) -> str:
    kept = [
        char for char in title.strip().lower()
        if unicodedata.category(char)[0] in "LMN" or unicodedata.category(char) == "Pc" or char in "- "
    ]
    return "".join(kept).replace(" ", "-")


def guide_files() -> dict[str, Path]:
    source = (ROOT / "site" / "scripts" / "sync-docs.mjs").read_text(encoding="utf-8")
    pairs = re.findall(r"'([\w.]+\.md)':\s*\{\s*slug:\s*'([\w-]+)'", source)
    assert pairs, "table GUIDES introuvable dans site/scripts/sync-docs.mjs"
    return {slug: ROOT / "user_doc" / file for file, slug in pairs}


def anchors_of(path: Path) -> set[str]:
    anchors = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^#{1,6} (.+?)\s*$", line)
        if match:
            anchors.add(github_slug(match.group(1)))
    return anchors


def help_targets(nodes: list, found: list) -> list:
    for node in nodes:
        if node.get("guide"):
            found.append((node.get("id"), node["guide"]))
        help_targets(node.get("children") or [], found)
    return found


def test_every_menu_help_points_to_an_existing_guide_section():
    files = guide_files()
    targets = help_targets(assembled_ui(), [])
    assert targets, "aucun écran ne porte de clé guide"
    broken = []
    for node_id, target in targets:
        page, _, anchor = target.partition("#")
        if page not in files or not files[page].exists():
            broken.append(f"{node_id} : page inconnue « {page} »")
        elif anchor and anchor not in anchors_of(files[page]):
            broken.append(f"{node_id} : ancre absente « {anchor} » dans {files[page].name}")
    assert not broken, "\n".join(broken)


def test_the_slug_matches_the_site_rule():
    assert github_slug("8. Construire l'emploi du temps (Étape 5)") == "8-construire-lemploi-du-temps-étape-5"
    assert github_slug("10.1 Comptes & droits") == "101-comptes--droits"
