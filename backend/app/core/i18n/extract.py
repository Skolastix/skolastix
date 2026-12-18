"""
Mise à jour des fichiers `.po` à partir du code (voir core/i18n, architecture.md § 28.L,
specs/plan_traductions.md), avec Babel.

    python -m backend.app.core.i18n extract            # toutes les langues proposées
    python -m backend.app.core.i18n extract --lang en
    python -m backend.app.core.i18n stats              # textes traduits / à traduire, par fichier

Ce qui est relevé (le texte français est la clé) :

- Python (`backend/app`, hors tests) : `_()`, `gettext()`, `N_()`, `ngettext()`, `pgettext()`,
  `npgettext()` — extracteur Python de Babel ;
- gabarits de rapports (`*.html`) : `_()`, `ngettext()` — extracteur Jinja (`jinja2.ext.babel_extract`) ;
- `ui.json` des modules (clés d'affichage, noms des filtres prédéfinis), `data/*.json` (textes livrés),
  `__manifest__.py` (libellé, description) — nos extracteurs, branchés sur Babel (`extractors.py`) ;
- frontend (`frontend/src`, `.vue` et `.ts`, hors tests) : `_t('…')` — jusqu'à ce que l'interface ait
  ses propres catalogues (étape 5 du plan des traductions).

Chaque texte va dans le `.po` de son module (`backend/app/modules/<m>/` ou
`frontend/src/modules/<m>/`), ou dans celui du socle (`backend/app/core/i18n/`). Un texte présent dans
le socle n'est écrit que là ; un texte de plusieurs modules, dans chacun. La fusion est celle de Babel
(`Catalog.update`) : les traductions existantes sont conservées ; un texte légèrement modifié garde
sa traduction, marquée `fuzzy` (« à relire ») ; un texte disparu du code est retiré du fichier. Un
texte qui change de fichier (devenu commun au socle, par exemple) garde sa traduction.
"""
from __future__ import annotations

import io
import re
from collections import defaultdict
from pathlib import Path
from typing import Optional

from babel.messages.catalog import Catalog
from babel.messages.extract import extract_from_file
from babel.messages.pofile import read_po, write_po

from backend.app.core.i18n import CORE_I18N_DIR, DEFAULT_LANGUAGE, LANGUAGES

REPO_ROOT = Path(__file__).resolve().parents[4]
APP = REPO_ROOT / "backend" / "app"
FRONTEND = REPO_ROOT / "frontend" / "src"
CORE = "__core__"
PROJECT = "Klepsydrix"

_EXCLUDED_PARTS = {"tests", "__pycache__", "rust", "java_heatmap_hook", "node_modules", "wasm-solver", "target"}
_EXTRACTORS = "backend.app.core.i18n.extractors"
_HAS_LETTER = re.compile(r"[A-Za-zÀ-ÿ]")

# Fonctions de traduction reconnues dans le code Python et les gabarits (spécification Babel :
# position des arguments ; « c » = contexte).
KEYWORDS = {
    "_": None,
    "gettext": None,
    "N_": None,
    "ngettext": (1, 2),
    "pgettext": ((1, "c"), 2),
    "npgettext": ((1, "c"), 2, 3),
}


def _method(path: Path) -> Optional[str]:
    """Extracteur Babel d'un fichier (None : fichier non relevé)."""
    if path.is_relative_to(FRONTEND):
        return f"{_EXTRACTORS}:extract_frontend" if path.suffix in (".vue", ".ts") else None
    if path.name == "__manifest__.py":
        return f"{_EXTRACTORS}:extract_manifest"
    if path.suffix == ".py":
        return None if path.parent == CORE_I18N_DIR else "python"
    if path.suffix == ".html":
        return "jinja2.ext:babel_extract"
    if path.name == "ui.json":
        return f"{_EXTRACTORS}:extract_ui_json"
    if path.suffix == ".json" and path.parent.name == "data":
        return f"{_EXTRACTORS}:extract_data_json"
    return None


def _module_of(path: Path) -> str:
    parts = path.relative_to(REPO_ROOT).parts
    if parts[:3] == ("backend", "app", "modules") and len(parts) > 4:
        return parts[3]
    if parts[:3] == ("frontend", "src", "modules") and len(parts) > 4:
        return parts[3]
    return CORE


def _files(root: Path) -> list[Path]:
    return sorted(
        path for path in root.rglob("*")
        if path.is_file() and not (set(path.relative_to(root).parts) & _EXCLUDED_PARTS)
        and ".test." not in path.name and _method(path)
    )


def _keep(text) -> bool:
    """Textes retenus : avec au moins une lettre, sans blancs en bordure (un « : » isolé, un
    identifiant technique entouré d'espaces ne sont pas des textes à traduire)."""
    texts = text if isinstance(text, tuple) else (text,)
    return all(isinstance(t, str) and bool(_HAS_LETTER.search(t)) and t.strip() == t and len(t) < 2000 for t in texts)


# --------------------------------------------------------------------------------------------
# Relevé
# --------------------------------------------------------------------------------------------

MessageKey = tuple  # (contexte, identifiant) ; identifiant : texte, ou (singulier, pluriel)


def collect() -> dict[str, dict[MessageKey, list[tuple[str, int]]]]:
    """{module: {(contexte, identifiant): [(fichier, ligne)]}}, dans l'ordre de première apparition."""
    found: dict[str, dict] = defaultdict(dict)
    for root in (APP, FRONTEND):
        if not root.is_dir():
            continue
        for path in _files(root):
            module = _module_of(path)
            relative = path.relative_to(REPO_ROOT).as_posix()
            for lineno, message, _comments, context in extract_from_file(
                _method(path), str(path), keywords=KEYWORDS, comment_tags=(), options={}, strip_comment_tags=True,
            ):
                if not _keep(message):
                    continue
                locations = found[module].setdefault((context, message), [])
                if (relative, lineno) not in locations:
                    locations.append((relative, lineno))

    core = found.get(CORE, {})
    for module, messages in found.items():
        if module != CORE:
            for key in list(messages):
                if key in core:
                    core[key].extend(location for location in messages.pop(key) if location not in core[key])
    return found


# --------------------------------------------------------------------------------------------
# Écriture
# --------------------------------------------------------------------------------------------

def po_path(module: str, language: str) -> Path:
    if module == CORE:
        return CORE_I18N_DIR / f"{language}.po"
    return APP / "modules" / module / "i18n" / f"{language}.po"


def existing_catalogs(language: str) -> list[Path]:
    return [path for path in [CORE_I18N_DIR / f"{language}.po", *sorted((APP / "modules").glob(f"*/i18n/{language}.po"))]
            if path.is_file()]


def read_catalog(path: Path, language: str) -> Catalog:
    with open(path, "rb") as handle:
        return read_po(handle, locale=language)


def write_catalog(path: Path, catalog: Catalog) -> None:
    catalog.project, catalog.version = PROJECT, "VERSION"  # en-tête « Project-Id-Version: Klepsydrix »
    for message in catalog:
        # Nos textes à trous utilisent `{nom}` (str.format) : le drapeau « python-format » que Babel
        # pose sur tout texte contenant « % » serait faux.
        message.flags.discard("python-format")
    buffer = io.BytesIO()
    write_po(buffer, catalog, width=0, ignore_obsolete=True)
    text = buffer.getvalue().decode("utf-8").lstrip("\n").replace(
        f"Project-Id-Version: {PROJECT} VERSION", f"Project-Id-Version: {PROJECT}", 1
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _new_catalog(language: str) -> Catalog:
    return Catalog(locale=language, project=PROJECT, header_comment="", fuzzy=False)


def update(language: str) -> dict[str, tuple[int, int]]:
    """Met à jour les `.po` de `language` ; {fichier: (textes, traduits)}."""
    found = collect()
    # Traductions déjà faites, tous fichiers confondus : un texte qui change de fichier garde sa
    # traduction.
    known: dict[MessageKey, object] = {}
    for existing_path in existing_catalogs(language):
        for message in read_catalog(existing_path, language):
            if message.id and message.string and not message.fuzzy:
                known.setdefault((message.context, message.id), message)

    report = {}
    for module, messages in sorted(found.items()):
        if not messages:
            continue
        path = po_path(module, language)
        template = _new_catalog(language)
        for (context, message_id), locations in messages.items():
            template.add(message_id, locations=locations, context=context)
        catalog = read_catalog(path, language) if path.is_file() else _new_catalog(language)
        for (context, message_id) in messages:
            if catalog.get(message_id, context) is None and (context, message_id) in known:
                previous = known[(context, message_id)]
                catalog.add(message_id, previous.string, context=context, auto_comments=previous.auto_comments,
                            user_comments=previous.user_comments)
        catalog.update(template, update_creation_date=False)
        write_catalog(path, catalog)
        report[_display(path)] = _counts(catalog)
    return report


def _display(path: Path) -> str:
    return path.relative_to(REPO_ROOT).as_posix() if path.is_relative_to(REPO_ROOT) else str(path)


def _translated(message) -> bool:
    strings = message.string if isinstance(message.string, (list, tuple)) else (message.string,)
    return all(strings) and not message.fuzzy


def _counts(catalog: Catalog) -> tuple[int, int]:
    messages = [message for message in catalog if message.id]
    return len(messages), sum(1 for message in messages if _translated(message))


def stats(language: str) -> dict[str, tuple[int, int]]:
    return {_display(path): _counts(read_catalog(path, language))
            for path in existing_catalogs(language)}


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="python -m backend.app.core.i18n")
    parser.add_argument("command", choices=["extract", "stats"])
    parser.add_argument("--lang", action="append", help="langue (par défaut : toutes celles proposées)")
    args = parser.parse_args(argv)
    languages = args.lang or [code for code in LANGUAGES if code != DEFAULT_LANGUAGE]
    for language in languages:
        report = update(language) if args.command == "extract" else stats(language)
        for path, (total, done) in report.items():
            print(f"{path} : {done}/{total} traduits")
    return 0
