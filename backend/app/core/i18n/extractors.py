"""
Extracteurs Babel propres au projet (voir extract.py) : les textes affichés écrits dans des fichiers
de données plutôt que dans du code. Même signature que les extracteurs fournis par Babel —
`(fichier, mots-clés, étiquettes de commentaires, options)` → `(ligne, fonction, texte, commentaires)` —
comme l'extracteur de vues XML qu'Odoo branche sur Babel.
"""
from __future__ import annotations

import ast
import json
import re
from typing import Iterator

from backend.app.core.i18n import DELIVERED_TEXT_COLUMNS, DISPLAY_KEYS

_Extracted = Iterator[tuple[int, None, str, list]]


def _line_finder(source: str):
    """Ligne (à partir de 1) de la première occurrence d'un texte JSON, pour les références."""
    def line_of(text: str) -> int:
        position = source.find(json.dumps(text, ensure_ascii=False))
        if position < 0:
            position = source.find(json.dumps(text))
        return source.count("\n", 0, position) + 1 if position >= 0 else 1
    return line_of


def _display_values(value, parent=None) -> Iterator[str]:
    """Valeurs des clés d'affichage d'une structure JSON (et noms des filtres prédéfinis)."""
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(item, str) and (key in DISPLAY_KEYS or (key == "name" and parent == "predefinedFilters")):
                yield item
            else:
                yield from _display_values(item, key)
    elif isinstance(value, list):
        for item in value:
            yield from _display_values(item, parent)


def extract_ui_json(fileobj, keywords, comment_tags, options) -> _Extracted:
    """`ui.json` des modules : menus, écrans, actions."""
    source = fileobj.read().decode("utf-8")
    line_of = _line_finder(source)
    for text in _display_values(json.loads(source)):
        yield line_of(text), None, text, []


def extract_data_json(fileobj, keywords, comment_tags, options) -> _Extracted:
    """`data/*.json` des modules : textes livrés, traduits à l'affichage (translate_delivered_values)."""
    source = fileobj.read().decode("utf-8")
    line_of = _line_finder(source)
    for record in json.loads(source).get("records", []):
        for column in DELIVERED_TEXT_COLUMNS:
            if isinstance(record.get(column), str):
                yield line_of(record[column]), None, record[column], []


def extract_manifest(fileobj, keywords, comment_tags, options) -> _Extracted:
    """`__manifest__.py` : dictionnaire littéral (lu par `ast.literal_eval`, donc sans `N_()`)."""
    source = fileobj.read().decode("utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if isinstance(key, ast.Constant) and key.value in DISPLAY_KEYS and isinstance(value, ast.Constant) \
                        and isinstance(value.value, str):
                    yield value.lineno, None, value.value, []


# Interface (jusqu'à l'étape 5 du plan des traductions, où elle aura ses propres catalogues).
# Les textes s'y écrivent `%{nom}` (vue3-gettext) ; les catalogues du serveur gardent `{nom}`.
_FRONTEND_CALL = re.compile(r"""\$gettext\(\s*(?:'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)"|`((?:[^`\\$]|\\.)*)`)""")


def _unescape_js(text: str) -> str:
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), text)


def extract_frontend(fileobj, keywords, comment_tags, options) -> _Extracted:
    content = fileobj.read().decode("utf-8")
    for match in _FRONTEND_CALL.finditer(content):
        raw = next(group for group in match.groups() if group is not None)
        text = re.sub(r"%\{(\w+)\}", r"{\1}", _unescape_js(raw))
        yield content.count("\n", 0, match.start()) + 1, None, text, []
