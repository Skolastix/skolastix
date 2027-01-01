"""Lecture des exceptions de l'audit des dépendances (security/exceptions.yaml).

Audit d'architecture du 2026-12-29, vague 0 bis : une faille connue d'une dépendance est soit
corrigée, soit inscrite dans `security/exceptions.yaml` avec sa justification et une date de
réexamen. Ce script en tire, pour chaque outil d'audit, les options qui excluent ces failles, et
seulement tant que leur date de réexamen n'est pas passée :

    python security/audit_exceptions.py check            # valide le fichier, liste les échues
    python security/audit_exceptions.py pip-audit        # --ignore-vuln ID … (une par faille)
    python security/audit_exceptions.py cargo-audit      # --ignore ID …
    python security/audit_exceptions.py osv-scanner      # fichier de configuration (TOML)
    python security/audit_exceptions.py ids              # tous les identifiants, un par ligne

`check` sort en erreur (code 1) si le fichier est mal formé ou si une exception est échue : la
CI (.github/workflows/dependency-audit.yml) le lance avant osv-scanner. `npm audit` n'ayant pas
d'option d'exclusion, un audit à la main compare ses identifiants à la sortie de `ids`.

Sans dépendance hors de PyYAML (déjà dans backend/requirements.txt).
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

EXCEPTIONS_FILE = Path(__file__).resolve().parent / "exceptions.yaml"
ECOSYSTEMS = {"PyPI", "npm", "crates.io", "Maven"}
SEVERITIES = {"critical", "high", "moderate", "low"}
STATUSES = {"accepted", "pending"}
REQUIRED = ("ids", "ecosystem", "package", "versions", "where", "shipped", "severity", "reason",
            "status", "decided", "review_by")


@dataclass(frozen=True)
class AuditException:
    ids: tuple[str, ...]
    ecosystem: str
    package: str
    severity: str
    status: str
    review_by: dt.date

    def is_active(self, today: dt.date) -> bool:
        return today <= self.review_by


def load(path: Path = EXCEPTIONS_FILE) -> tuple[list[AuditException], list[str]]:
    """Lit et valide le fichier : (exceptions, erreurs de forme)."""
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    errors: list[str] = []
    result: list[AuditException] = []
    for index, raw in enumerate(data.get("exceptions") or []):
        where = f"exception n° {index + 1}"
        missing = [key for key in REQUIRED if key not in raw]
        if missing:
            errors.append(f"{where} : champs manquants {missing}")
            continue
        ids = raw["ids"]
        if not isinstance(ids, list) or not ids or not all(isinstance(i, str) and i for i in ids):
            errors.append(f"{where} : `ids` doit être une liste non vide d'identifiants")
            continue
        where = f"{where} ({ids[0]})"
        if raw["ecosystem"] not in ECOSYSTEMS:
            errors.append(f"{where} : écosystème inconnu {raw['ecosystem']!r}")
        if raw["severity"] not in SEVERITIES:
            errors.append(f"{where} : gravité inconnue {raw['severity']!r}")
        if raw["status"] not in STATUSES:
            errors.append(f"{where} : statut inconnu {raw['status']!r}")
        if not str(raw["reason"]).strip():
            errors.append(f"{where} : justification vide")
        decided, review_by = raw["decided"], raw["review_by"]
        if not isinstance(decided, dt.date) or not isinstance(review_by, dt.date):
            errors.append(f"{where} : `decided` et `review_by` doivent être des dates AAAA-MM-JJ")
            continue
        if review_by < decided:
            errors.append(f"{where} : date de réexamen antérieure à la décision")
        result.append(AuditException(tuple(ids), raw["ecosystem"], raw["package"],
                                     raw["severity"], raw["status"], review_by))
    return result, errors


def active_ids(exceptions: list[AuditException], today: dt.date, ecosystem: str | None = None) -> list[str]:
    """Identifiants (alias compris) des exceptions encore valables, sans doublon, dans l'ordre."""
    seen: dict[str, None] = {}
    for exc in exceptions:
        if exc.is_active(today) and (ecosystem is None or exc.ecosystem == ecosystem):
            for vuln_id in exc.ids:
                seen.setdefault(vuln_id, None)
    return list(seen)


def osv_scanner_config(exceptions: list[AuditException], today: dt.date) -> str:
    """Configuration d'osv-scanner (`--config`) : une entrée par identifiant, jusqu'au réexamen."""
    lines: list[str] = []
    for exc in exceptions:
        if not exc.is_active(today):
            continue
        for vuln_id in exc.ids:
            lines += ["[[IgnoredVulns]]", f'id = "{vuln_id}"',
                      f"effectiveUntil = {exc.review_by.isoformat()}T23:59:59Z",
                      f'reason = "security/exceptions.yaml : {exc.package} ({exc.status})"', ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("command", choices=["check", "pip-audit", "cargo-audit", "osv-scanner", "ids"])
    parser.add_argument("--today", type=dt.date.fromisoformat, default=dt.date.today(),
                        help="date de référence (AAAA-MM-JJ), aujourd'hui par défaut")
    args = parser.parse_args(argv)

    exceptions, errors = load()
    if args.command == "check":
        expired = [exc for exc in exceptions if not exc.is_active(args.today)]
        for error in errors:
            print(f"ERREUR : {error}", file=sys.stderr)
        for exc in expired:
            print(f"ÉCHUE : {exc.ids[0]} ({exc.package}), réexamen prévu le {exc.review_by}",
                  file=sys.stderr)
        print(f"{len(exceptions)} exception(s), dont {len(expired)} échue(s) et "
              f"{sum(exc.status == 'pending' for exc in exceptions)} en attente de décision.")
        return 1 if errors or expired else 0
    if errors:
        print("security/exceptions.yaml mal formé : lancer `check`.", file=sys.stderr)
        return 1
    if args.command == "pip-audit":
        print(" ".join(f"--ignore-vuln {i}" for i in active_ids(exceptions, args.today, "PyPI")))
    elif args.command == "cargo-audit":
        print(" ".join(f"--ignore {i}" for i in active_ids(exceptions, args.today, "crates.io")
                       if i.startswith("RUSTSEC-")))
    elif args.command == "osv-scanner":
        print(osv_scanner_config(exceptions, args.today))
    else:
        print("\n".join(active_ids(exceptions, args.today)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
