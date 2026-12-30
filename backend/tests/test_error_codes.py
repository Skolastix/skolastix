"""
Codes d'erreur de l'API (core/errors.py, audit d'architecture SEP-6 point 4) : tout code levé est
déclaré (`declare_error_code`), avec son statut. La liste des codes déclarés documente le contrat
d'API ; un code levé sans déclaration y échapperait.

Deux contrôles complémentaires :
- toute sous-classe d'`AppError` des modules chargés a un code déclaré ;
- les codes écrits en toutes lettres dans le code source (`detail={"code": "…"}` d'une
  `HTTPException`, `code="…"` d'une `AppError`, `error_response(…, "…")`) sont déclarés.
"""
import importlib
import re
from pathlib import Path

import backend.app.main  # noqa: F401  (charge le socle, les modules et leurs routes)
from backend.app.core.errors import AppError, declared_error_codes, error_code

APP_DIR = Path(__file__).resolve().parents[1] / "app"

# Codes écrits en toutes lettres là où une erreur est levée ou renvoyée.
LITERAL_CODE_PATTERNS = [
    re.compile(r'detail\s*=\s*\{\s*"code"\s*:\s*"([A-Z][A-Z0-9_]+)"'),
    re.compile(r'\bcode\s*=\s*"([A-Z][A-Z0-9_]+)"'),
    re.compile(r'error_response\(\s*\d+\s*,\s*"([A-Z][A-Z0-9_]+)"'),
]


def _import_everything() -> None:
    """Importe les fichiers de l'application qui déclarent un code ou une `AppError` : une
    déclaration faite à l'import d'un fichier chargé à la demande (upgrade.py, moteurs…) est ainsi
    connue. Seulement ceux-là : importer toute l'application aurait des effets sur les autres tests."""
    for path in APP_DIR.rglob("*.py"):
        if "tests" in path.parts or "demo" in path.parts or path.name == "__main__.py":
            continue
        text = path.read_text(encoding="utf-8")
        if "declare_error_code" not in text and "AppError" not in text:
            continue
        relative = path.relative_to(APP_DIR.parent.parent).with_suffix("")
        name = ".".join(part for part in relative.parts if part != "__init__")
        try:
            importlib.import_module(name)
        except Exception:  # noqa: BLE001 — un moteur optionnel absent (Timefold…) ne cache aucun code
            continue


def _subclasses(cls):
    for sub in cls.__subclasses__():
        yield sub
        yield from _subclasses(sub)


def test_every_app_error_subclass_has_a_declared_code():
    _import_everything()
    undeclared = sorted(
        f"{cls.__module__}.{cls.__qualname__} ({cls.code})"
        for cls in _subclasses(AppError)
        if not cls.__module__.startswith(("backend.tests", "tests.")) and error_code(cls.code) is None
    )
    assert not undeclared, f"code d'erreur non déclaré : {undeclared}"


def test_every_literal_code_in_the_source_is_declared():
    _import_everything()
    declared = {entry.code for entry in declared_error_codes()}
    missing = set()
    for path in APP_DIR.rglob("*.py"):
        if "tests" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        for pattern in LITERAL_CODE_PATTERNS:
            for code in pattern.findall(text):
                if code not in declared:
                    missing.add(f"{path.relative_to(APP_DIR)} : {code}")
    assert not missing, f"codes d'erreur levés sans déclaration (declare_error_code) : {sorted(missing)}"


def test_declarations_are_well_formed():
    for entry in declared_error_codes():
        assert re.fullmatch(r"[A-Z][A-Z0-9_]+", entry.code), entry
        assert 400 <= entry.status <= 599, entry
        assert entry.description.strip(), entry
