"""
Exceptions de l'audit des dépendances (`security/exceptions.yaml`, lu par
`security/audit_exceptions.py`) — audit d'architecture du 2026-12-29, vague 0 bis.

Le fichier est relu par la CI avant chaque audit : une faute de forme (champ manquant, date mal
écrite, écosystème inconnu) ferait ignorer une exception, ou toutes. Ce test le valide tel qu'il
est versionné. La date de réexamen n'y est PAS vérifiée par rapport à aujourd'hui (la suite de
tests ne doit pas échouer d'elle-même un jour donné) : c'est le rôle de `audit_exceptions.py check`
dans la CI ; seul le mécanisme d'échéance est testé, avec des dates fixées.
"""
import datetime as dt
import importlib.util
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "security" / "audit_exceptions.py"


@pytest.fixture(scope="module")
def audit_exceptions():
    spec = importlib.util.spec_from_file_location("audit_exceptions", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # exigé par @dataclass, qui relit le module de la classe
    try:
        spec.loader.exec_module(module)
        yield module
    finally:
        sys.modules.pop(spec.name, None)


def test_exceptions_file_is_well_formed(audit_exceptions):
    exceptions, errors = audit_exceptions.load()
    assert errors == []
    assert exceptions, "le fichier versionné doit être lu (aucune exception trouvée)"
    all_ids = [vuln_id for exc in exceptions for vuln_id in exc.ids]
    assert len(all_ids) == len(set(all_ids)), "un même identifiant inscrit deux fois"


def test_exception_expires_after_review_date(audit_exceptions):
    exceptions, _ = audit_exceptions.load()
    last_review = max(exc.review_by for exc in exceptions)
    assert audit_exceptions.active_ids(exceptions, last_review)
    assert audit_exceptions.active_ids(exceptions, last_review + dt.timedelta(days=1)) == []
    # `check` échoue dès qu'une exception est échue : la CI force le réexamen.
    assert audit_exceptions.main(["check", "--today", (last_review + dt.timedelta(days=1)).isoformat()]) == 1


def test_tool_options_are_filtered_by_ecosystem(audit_exceptions, capsys):
    exceptions, _ = audit_exceptions.load()
    today = min(exc.review_by for exc in exceptions)
    assert audit_exceptions.main(["cargo-audit", "--today", today.isoformat()]) == 0
    cargo_args = capsys.readouterr().out.split()
    crates_ids = set(audit_exceptions.active_ids(exceptions, today, "crates.io"))
    # Aucune exception Rust depuis PyO3 0.30 (2027-01-01) : la liste peut être vide.
    assert set(cargo_args) - {"--ignore"} == crates_ids
    assert all(arg == "--ignore" or arg.startswith(("RUSTSEC-", "GHSA-")) for arg in cargo_args)
    assert audit_exceptions.main(["pip-audit", "--today", today.isoformat()]) == 0
    pypi_ids = set(audit_exceptions.active_ids(exceptions, today, "PyPI"))
    assert set(capsys.readouterr().out.split()) - {"--ignore-vuln"} == pypi_ids
