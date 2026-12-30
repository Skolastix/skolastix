"""
Aucun texte affiché à l'utilisateur sans traduction (audit d'architecture, SEP-6 point 1).

Le relevé des textes (`python -m backend.app.core.i18n extract`) ne voit que les chaînes passées à
`_()`, `N_()`, `ngettext()`… Une chaîne française écrite telle quelle reste en français pour tout le
monde, sans que rien ne le signale. Ce test parcourt l'**arbre syntaxique** de chaque fichier Python
du socle et des modules, et refuse une chaîne non traduite là où elle s'affiche à coup sûr :

1. **valeur d'une clé d'interface** (`label`, `title`, `submitLabel`, `help`, `message`) dans un
   dictionnaire écrit dans le code — y compris passée en argument à une fonction du même fichier
   dont le paramètre porte ce nom (`_anomalie(code, gravité, message, …)`) ;
2. **texte d'une fonction qui produit un champ `*_html`** d'assistant (nom de la fonction, clé
   `*_html` d'un dictionnaire renvoyé, argument nommé `*_html`) ;
3. **fragment HTML** (`<p>`, `<li>`, `<strong>`…) qui contient du texte, où qu'il soit (constante
   de module comprise).

Une chaîne est un texte si, balises et `{…}` retirés, il reste un mot et une espace ou une lettre
accentuée (« Fermer » seul n'est pas vu par la règle 2, mais l'est par la règle 1). Les chaînes
passées à une fonction de traduction, les docstrings, les clés et indices de dictionnaire, les
comparaisons, les journaux et les messages d'exception (couverts par `translate_detail` et les
revues) ne sont pas examinés.

**Exceptions** (`EXCLUDED`) : données de démonstration, ligne de commande destinée à
l'administrateur, manifestes (leurs libellés sont relevés par `extract_manifest`, sans `N_()`), tests.
Une exception ponctuelle se déclare dans `ALLOWED`, avec sa raison.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[1] / "app"

UI_KEYS = frozenset({"label", "title", "submitLabel", "help", "message"})
TRANSLATION_FUNCTIONS = frozenset({"_", "N_", "gettext", "ngettext", "pgettext", "npgettext"})
# Appels dont les arguments ne sont jamais affichés tels quels.
NON_DISPLAY_CALLS = frozenset({
    "get", "getattr", "setdefault", "pop", "strftime", "strptime", "startswith", "endswith", "split",
    "replace", "filter_by", "text", "execute", "debug", "info", "warning", "error", "exception",
    "critical", "log",
})

# Chemins relatifs à backend/app, exclus en entier (préfixes).
EXCLUDED = (
    "demo/",                     # données et scénarios de démonstration (init_demo.py compris)
    "core/i18n/",                # le mécanisme de traduction lui-même, et sa ligne de commande
    "core/init_db.py",           # ligne de commande d'initialisation, seeds SQL bruts
    "modules/timetable_solver/models/compare_solver_engines.py",  # script de mesure (argparse)
)
# Ligne de commande des modules (`python -m backend.app.core.modules`) et manifestes.
EXCLUDED_NAMES = frozenset({"__manifest__.py", "__main__.py"})

# Exceptions ponctuelles : (chemin relatif, texte) → raison.
ALLOWED: dict[tuple[str, str], str] = {
    ("core/modules/ui_schema.py", "ui.json d'un module Skolastix"):
        "titre du JSON Schema des ui.json, lu par les éditeurs de code, jamais affiché aux utilisateurs",
    ("core/api/contract.py", "Skolastix — contrat de l'API pour l'interface"):
        "titre du contrat d'où sont générés les types TypeScript, jamais affiché aux utilisateurs",
    ("modules/timetable_base/models/time_utils.py", "{} min"):
        "unité identique dans les langues proposées, options évaluées au chargement",
    ("modules/base_school/models/group.py", "SPEC_{}"):
        "code technique de partition (paramètre nommé `label` de _partition_code), jamais affiché",
}

_TAG = re.compile(r"<[^>]*>|&[a-zA-Z#0-9]+;")
_HTML_TAG = re.compile(r"<(p|li|ul|div|strong|em|br|span|code|a|h\d|table|tr|td)\b[^>]*>", re.IGNORECASE)
_WORD = re.compile(r"[A-Za-zÀ-ÿ]{2,}")


def _template(node: ast.AST) -> str | None:
    """Texte d'une chaîne littérale, f-string ou concaténation, `{}` à la place de chaque valeur."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _template(node.left), _template(node.right)
        if left is None and right is None:
            return None
        return (left if left is not None else "{}") + (right if right is not None else "{}")
    return None


def _visible_text(template: str) -> str:
    return _TAG.sub(" ", template).replace("{}", " ").strip()


def _has_word(template: str) -> bool:
    return bool(_WORD.search(_visible_text(template)))


def _is_prose(template: str) -> bool:
    text = _visible_text(template)
    return bool(_WORD.search(text)) and bool(re.search(r"\s", text) or re.search(r"[À-ÿ]", text))


def _call_name(call: ast.Call) -> str | None:
    if isinstance(call.func, ast.Name):
        return call.func.id
    if isinstance(call.func, ast.Attribute):
        return call.func.attr
    return None


def _displayed_strings(root: ast.AST):
    """(nœud, texte) des chaînes d'un sous-arbre qui peuvent s'afficher (voir docstring)."""
    found = []

    def visit(node: ast.AST) -> None:
        if isinstance(node, ast.Call):
            name = _call_name(node)
            if name in TRANSLATION_FUNCTIONS:
                return
            if name in NON_DISPLAY_CALLS:
                visit(node.func)
                return
        if isinstance(node, ast.Dict):
            for value in node.values:
                visit(value)
            return
        if isinstance(node, ast.Subscript):
            visit(node.value)
            return
        if isinstance(node, (ast.Compare, ast.Raise, ast.Assert)):
            return
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            return  # docstring
        if isinstance(node, (ast.Constant, ast.JoinedStr, ast.BinOp)):
            template = _template(node)
            if template is not None:
                found.append((node, template))
                for child in ast.walk(node):
                    if isinstance(child, ast.FormattedValue):
                        visit(child.value)
                return
        for child in ast.iter_child_nodes(node):
            visit(child)

    visit(root)
    return found


def _ui_value_strings(node: ast.AST):
    template = _template(node)
    if template is not None:
        return [(node, template)] if _has_word(template) else []
    if isinstance(node, ast.IfExp):
        return _ui_value_strings(node.body) + _ui_value_strings(node.orelse)
    if isinstance(node, ast.BoolOp):
        return [found for value in node.values for found in _ui_value_strings(value)]
    return []


def _produces_html(function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    if "html" in function.name.lower():
        return True
    for node in ast.walk(function):
        if isinstance(node, ast.Dict) and any(
            isinstance(k, ast.Constant) and isinstance(k.value, str) and k.value.endswith("_html") for k in node.keys
        ):
            return True
        if isinstance(node, ast.keyword) and node.arg and node.arg.endswith("_html"):
            return True
        if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store) and node.attr.endswith("_html"):
            return True
    return False


def untranslated_texts(source: str) -> list[tuple[int, str, str]]:
    """(ligne, règle, texte) de chaque texte affiché non traduit d'un fichier source."""
    tree = ast.parse(source)
    results: dict[tuple[int, str], str] = {}

    # Paramètres des fonctions du fichier, pour la règle 1 appliquée aux arguments positionnels.
    params: dict[str, list[str]] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            params[node.name] = [a.arg for a in node.args.posonlyargs + node.args.args]

    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if isinstance(key, ast.Constant) and key.value in UI_KEYS and value is not None:
                    for found, template in _ui_value_strings(value):
                        results.setdefault((found.lineno, template), f"clé « {key.value} »")
        elif isinstance(node, ast.Call):
            name = _call_name(node)
            if name in TRANSLATION_FUNCTIONS:
                continue
            arguments = [(kw.arg, kw.value) for kw in node.keywords if kw.arg in UI_KEYS]
            if isinstance(node.func, ast.Name) and name in params:
                arguments += [
                    (param, arg) for param, arg in zip(params[name], node.args) if param in UI_KEYS
                ]
            for param, value in arguments:
                for found, template in _ui_value_strings(value):
                    results.setdefault((found.lineno, template), f"argument « {param} »")
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and _produces_html(node):
            for found, template in _displayed_strings(node):
                if _is_prose(template):
                    results.setdefault((found.lineno, template), f"HTML de {node.name}()")

    # Règle 3 : fragment HTML porteur de texte, où qu'il soit.
    for found, template in _displayed_strings(tree):
        if _HTML_TAG.search(template) and _is_prose(template):
            results.setdefault((found.lineno, template), "fragment HTML")

    return sorted((line, rule, text) for (line, text), rule in results.items())


def _scanned_files() -> list[Path]:
    files = []
    for path in sorted(APP_DIR.rglob("*.py")):
        relative = path.relative_to(APP_DIR).as_posix()
        if "/tests/" in f"/{relative}" or path.name.startswith("test_") or path.name in EXCLUDED_NAMES:
            continue
        if any(relative.startswith(prefix) or f"/{prefix}" in f"/{relative}" for prefix in EXCLUDED):
            continue
        files.append(path)
    return files


def test_no_untranslated_displayed_text():
    problems = []
    for path in _scanned_files():
        relative = path.relative_to(APP_DIR).as_posix()
        for line, rule, text in untranslated_texts(path.read_text(encoding="utf-8")):
            if (relative, text) in ALLOWED:
                continue
            problems.append(f"{relative}:{line} ({rule}) : {text[:100]!r}")
    assert not problems, (
        "Textes affichés sans traduction — passez-les par _() (exécuté pendant une requête) ou N_() "
        "(évalué au chargement), puis relevez les catalogues (`python -m backend.app.core.i18n extract`). "
        "Exception légitime : ALLOWED ou EXCLUDED de ce test.\n" + "\n".join(problems)
    )


def test_allowed_exceptions_still_exist():
    """Une exception devenue inutile est retirée : la liste ne grossit pas en silence."""
    stale = []
    for (relative, text), _reason in ALLOWED.items():
        path = APP_DIR / relative
        if not path.is_file() or all(found != text for _l, _r, found in untranslated_texts(path.read_text(encoding="utf-8"))):
            stale.append((relative, text))
    assert not stale, f"Exceptions qui ne servent plus : {stale}"


# --------------------------------------------------------------------------------------------
# Le détecteur lui-même
# --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("source", [
    'STEP = {"submitLabel": "Lancer la simulation"}',
    'STEP = {"label": f"Classe {name}"}',
    'def f():\n    return {"message": "Résolution annulée."}',
    'def make(code, message):\n    return {}\nmake("X", "Ce cours n\'a aucun public.")',
    'def f(x):\n    return {"result_html": f"<p>{x} cours générés</p>"}',
    'def _skipped_html(x):\n    return "<p>Aucun objet laissé de côté.</p>"',
    'NOTICE = "<p><strong>Fonction expérimentale.</strong> Le format…</p>"',
    'def read(cls):\n    return cls(info_html="<p>Ce wizard paramètre la grille.</p>")',
])
def test_detector_refuses_untranslated_text(source):
    assert untranslated_texts(source), source


@pytest.mark.parametrize("source", [
    'STEP = {"submitLabel": N_("Lancer la simulation"), "label": " ", "title": None}',
    'def f():\n    return {"message": _("Résolution annulée.")}',
    'def f(x):\n    return {"result_html": "<p>" + _("{n} cours générés", n=x) + "</p>"}',
    'def f_html(x):\n    """Docstring : du texte, pas un affichage."""\n    return f\'<div class="sk-callout is-{x}">\' + x + "</div>"',
    'def f_html(row):\n    if row.get("status") == "en cours":\n        return ""\n    return "<ul></ul>"',
    'NOTICE = N_("<p><strong>Fonction expérimentale.</strong></p>")',
])
def test_detector_accepts_translated_or_non_text(source):
    assert untranslated_texts(source) == [], source
