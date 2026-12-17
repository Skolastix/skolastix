"""
Mise à jour des fichiers `.po` à partir du code (voir core/i18n, plan_modularite.md § 5.8).

    python -m backend.app.core.i18n extract            # toutes les langues proposées
    python -m backend.app.core.i18n extract --lang en
    python -m backend.app.core.i18n stats              # textes traduits / à traduire, par fichier

Ce qui est relevé (le texte français est la clé) :

- Python (`backend/app`, hors tests) : premier argument de `_()`/`gettext()` ; valeur des clés
  d'affichage (`label`, `help`, `placeholder`, `title`…) dans les dictionnaires écrits en dur
  (`info={…}`, `__actions__`, options) ; libellé de `declare_setting()` ; message littéral d'une
  exception (`ValueError("…")`, `HTTPException(detail="…")`), traduit tel quel à la sortie ;
- `ui.json` des modules : valeurs des clés d'affichage, noms des filtres prédéfinis ;
- gabarits de rapports (`*.html`) : `_("…")` ;
- frontend (`frontend/src`, `.vue` et `.ts`, hors tests) : `_t('…')`.

Chaque texte va dans le `.po` de son module (`backend/app/modules/<m>/` ou
`frontend/src/modules/<m>/`), ou dans celui du socle (`backend/app/core/i18n/`). Un texte présent dans
le socle n'est écrit que là ; un texte de plusieurs modules, dans chacun. Les traductions existantes
sont conservées ; un texte disparu du code est retiré du fichier.
"""
from __future__ import annotations

import ast
import json
import re
from collections import defaultdict
from pathlib import Path

from backend.app.core.i18n import CORE_I18N_DIR, DEFAULT_LANGUAGE, DISPLAY_KEYS, LANGUAGES, po

REPO_ROOT = Path(__file__).resolve().parents[4]
APP = REPO_ROOT / "backend" / "app"
FRONTEND = REPO_ROOT / "frontend" / "src"
CORE = "__core__"

_EXCLUDED_PARTS = {"tests", "__pycache__", "rust", "java_heatmap_hook", "node_modules", "wasm-solver", "target"}
_EXCEPTION_NAMES = {"ValueError", "HTTPException", "AccessDeniedError", "UnsupportedOperationError",
                    "PermissionError", "CompositionError", "ModuleError", "ExclusiveModeActiveError"}
_FRONTEND_CALL = re.compile(r"""\b_t\(\s*(?:'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)"|`((?:[^`\\$]|\\.)*)`)""")
_TEMPLATE_CALL = re.compile(r"""\b_\(\s*(?:'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)")""")
_HAS_LETTER = re.compile(r"[A-Za-zÀ-ÿ]")


def _module_of(path: Path) -> str:
    parts = path.relative_to(REPO_ROOT).parts
    if parts[:3] == ("backend", "app", "modules") and len(parts) > 4:
        return parts[3]
    if parts[:3] == ("frontend", "src", "modules") and len(parts) > 4:
        return parts[3]
    return CORE


def _files(root: Path, suffixes: tuple) -> list[Path]:
    return sorted(
        path for path in root.rglob("*")
        if path.suffix in suffixes and path.is_file() and not (set(path.relative_to(root).parts) & _EXCLUDED_PARTS)
        and ".test." not in path.name
    )


def _keep(text) -> bool:
    return isinstance(text, str) and bool(_HAS_LETTER.search(text)) and text.strip() == text and len(text) < 2000


def _unescape_js(text: str) -> str:
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), text)


# --------------------------------------------------------------------------------------------
# Relevé
# --------------------------------------------------------------------------------------------

def _python_messages(path: Path):
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError:
        return
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else None
            first = node.args[0] if node.args else None
            if name in ("_", "gettext", "N_") and isinstance(first, ast.Constant):
                yield first.value, node.lineno
            elif name == "declare_setting" and len(node.args) > 1 and isinstance(node.args[1], ast.Constant):
                yield node.args[1].value, node.lineno
            elif name in _EXCEPTION_NAMES:
                if isinstance(first, ast.Constant):
                    yield first.value, node.lineno
                for keyword in node.keywords:
                    if keyword.arg == "detail" and isinstance(keyword.value, ast.Constant):
                        yield keyword.value.value, node.lineno
        elif isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if isinstance(key, ast.Constant) and key.value in DISPLAY_KEYS and isinstance(value, ast.Constant):
                    yield value.value, node.lineno


def _json_messages(path: Path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return

    def walk(value, parent=None):
        if isinstance(value, dict):
            for key, item in value.items():
                if isinstance(item, str) and (key in DISPLAY_KEYS or (key == "name" and parent == "predefinedFilters")):
                    yield item
                else:
                    yield from walk(item, key)
        elif isinstance(value, list):
            for item in value:
                yield from walk(item, parent)

    for text in walk(data):
        yield text, 0


def _data_messages(path: Path):
    """Données livrées : textes des colonnes traduites à l'affichage (voir translate_delivered_values)."""
    from backend.app.core.i18n import DELIVERED_TEXT_COLUMNS

    document = json.loads(path.read_text(encoding="utf-8"))
    for record in document.get("records", []):
        for column in DELIVERED_TEXT_COLUMNS:
            if isinstance(record.get(column), str):
                yield record[column], 0


def _regex_messages(path: Path, pattern):
    content = path.read_text(encoding="utf-8")
    for match in pattern.finditer(content):
        raw = next(group for group in match.groups() if group is not None)
        yield _unescape_js(raw), content.count("\n", 0, match.start()) + 1


def collect() -> dict[str, dict[str, list[str]]]:
    """{module: {msgid: [références]}}"""
    found: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))

    def add(path: Path, messages):
        module = _module_of(path)
        relative = path.relative_to(REPO_ROOT).as_posix()
        for text, line in messages:
            if _keep(text):
                reference = f"{relative}:{line}" if line else relative
                if reference not in found[module][text]:
                    found[module][text].append(reference)

    for path in _files(APP, (".py",)):
        if path.parts[-2:] == ("i18n", "extract.py"):
            continue
        add(path, _python_messages(path))
    for path in _files(APP, (".json",)):
        if path.name == "ui.json":
            add(path, _json_messages(path))
        elif path.parent.name == "data":
            add(path, _data_messages(path))
    for path in _files(APP, (".html",)):
        add(path, _regex_messages(path, _TEMPLATE_CALL))
    if FRONTEND.is_dir():
        for path in _files(FRONTEND, (".vue", ".ts")):
            add(path, _regex_messages(path, _FRONTEND_CALL))

    core = found.get(CORE, {})
    for module, messages in found.items():
        if module != CORE:
            for text in list(messages):
                if text in core:
                    core[text].extend(r for r in messages.pop(text) if r not in core[text])
    return found


# --------------------------------------------------------------------------------------------
# Écriture
# --------------------------------------------------------------------------------------------

def po_path(module: str, language: str) -> Path:
    if module == CORE:
        return CORE_I18N_DIR / f"{language}.po"
    return APP / "modules" / module / "i18n" / f"{language}.po"


def _header(language: str) -> dict:
    return {
        "Project-Id-Version": "Klepsydrix",
        "Language": language,
        "MIME-Version": "1.0",
        "Content-Type": "text/plain; charset=UTF-8",
        "Content-Transfer-Encoding": "8bit",
    }


def update(language: str) -> dict[str, tuple[int, int]]:
    """Met à jour les `.po` de `language` ; {fichier: (textes, traduits)}."""
    found = collect()
    report = {}
    # Traductions déjà faites, tous fichiers confondus : un texte qui change de fichier (devenu
    # commun au socle, par exemple) garde sa traduction.
    known: dict[str, po.Entry] = {}
    for existing_path in [CORE_I18N_DIR / f"{language}.po", *(APP / "modules").glob(f"*/i18n/{language}.po")]:
        if existing_path.is_file():
            for entry in po.read(existing_path)[1]:
                if entry.msgstr:
                    known.setdefault(entry.msgid, entry)
    for module, messages in sorted(found.items()):
        if not messages:
            continue
        path = po_path(module, language)
        existing = {}
        if path.is_file():
            _, entries = po.read(path)
            existing = {entry.msgid: entry for entry in entries}
        entries = []
        for msgid in sorted(messages, key=lambda text: (messages[text][0], text)):
            old = existing.get(msgid) or known.get(msgid)
            entries.append(po.Entry(
                msgid, old.msgstr if old else "", sorted(messages[msgid]),
                old.flags if old else [], old.comments if old else [],
            ))
        po.write(path, _header(language), entries)
        report[path.relative_to(REPO_ROOT).as_posix()] = (len(entries), sum(1 for e in entries if e.msgstr and not e.fuzzy))
    return report


def stats(language: str) -> dict[str, tuple[int, int]]:
    report = {}
    for path in sorted([CORE_I18N_DIR / f"{language}.po", *(APP / "modules").glob(f"*/i18n/{language}.po")]):
        if path.is_file():
            _, entries = po.read(path)
            report[path.relative_to(REPO_ROOT).as_posix()] = (len(entries), sum(1 for e in entries if e.msgstr and not e.fuzzy))
    return report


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
