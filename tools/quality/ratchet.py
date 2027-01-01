"""Cliquet des analyseurs statiques : seules les NOUVELLES erreurs bloquent.

Audit d'architecture du 2026-12-29, TRANS-2 point 1 (specs/architecture.md § 9.M). Les analyseurs
(ruff, mypy, ESLint, knip) ont été introduits sur un code qui avait déjà des erreurs : tout
corriger d'un coup n'était ni sûr ni utile. On compte donc, pour chaque fichier et chaque règle,
le nombre d'erreurs, et on compare ce compte à une référence versionnée
(`tools/quality/baselines/<outil>.json`) :

- un compte en HAUSSE pour un couple (fichier, règle) fait échouer la commande (code 1), avec la
  liste des erreurs de ce couple ;
- un compte en BAISSE est signalé : la référence peut être resserrée (`--update`), ce qui fixe le
  nouveau plafond — le seuil ne fait que baisser ;
- quelques règles sont seulement signalées, jamais bloquantes (`WARN_ONLY`, par exemple le
  `except Exception:` trop large de ruff, BLE001).

Pourquoi des comptes par (fichier, règle) et pas des numéros de ligne : une erreur existante qui
se déplace parce qu'on a ajouté des lignes au-dessus ne doit pas passer pour nouvelle.

Usage (depuis la racine du dépôt, avec le Python du venv du backend) :

    backend/.venv/bin/python tools/quality/ratchet.py ruff            # vérifier
    backend/.venv/bin/python tools/quality/ratchet.py eslint --update # réécrire la référence
    backend/.venv/bin/python tools/quality/ratchet.py all             # les quatre
    backend/.venv/bin/python tools/quality/ratchet.py ruff --files a.py b.py   # ces fichiers seuls

`--files` (ruff et ESLint) analyse les seuls fichiers donnés, relatifs à la racine du dépôt, et ne
compare que leurs comptes : c'est ce que fait le crochet avant commit (tools/git-hooks), sur les
fichiers indexés.

ruff et mypy sont lancés par le Python courant (`-m ruff`, `-m mypy`, backend/requirements-dev.txt),
ESLint et knip par `npx --no-install` dans frontend/ (devDependencies). Leur configuration est dans
pyproject.toml (racine) et frontend/eslint.config.js ; knip se contente de sa détection automatique
(Vite, Vitest, Playwright, ESLint), restreinte ici aux dépendances.

Sans dépendance hors de la bibliothèque standard.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

REPO = Path(__file__).resolve().parents[2]
FRONTEND = REPO / "frontend"
BASELINES = Path(__file__).resolve().parent / "baselines"


@dataclass(frozen=True)
class Finding:
    """Une erreur d'un analyseur, ramenée à une forme commune."""
    path: str      # relatif à la racine du dépôt, séparateurs « / »
    rule: str
    line: int
    message: str


@dataclass(frozen=True)
class Tool:
    name: str
    command: list[str]
    cwd: Path
    parse: Callable[[str], list[Finding]]
    # Règles signalées sans jamais bloquer.
    warn_only: frozenset[str] = frozenset()


def _relative(path: str, base: Path = REPO) -> str:
    absolute = Path(path) if Path(path).is_absolute() else (base / path)
    try:
        return absolute.resolve().relative_to(REPO).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _parse_ruff(output: str) -> list[Finding]:
    return [
        Finding(_relative(item["filename"]), item["code"] or "syntax", item["location"]["row"], item["message"])
        for item in json.loads(output or "[]")
    ]


def _parse_mypy(output: str) -> list[Finding]:
    findings = []
    for line in output.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        item = json.loads(line)
        if item.get("severity") != "error":
            continue  # les notes accompagnent une erreur déjà comptée
        findings.append(Finding(_relative(item["file"]), item.get("code") or "misc", item["line"], item["message"]))
    return findings


def _parse_eslint(output: str) -> list[Finding]:
    findings = []
    for result in json.loads(output or "[]"):
        path = _relative(result["filePath"], FRONTEND)
        for message in result["messages"]:
            findings.append(Finding(path, message.get("ruleId") or "parsing", message.get("line") or 0, message["message"]))
    return findings


def _parse_knip(output: str) -> list[Finding]:
    """knip --reporter json : une entrée par fichier, une liste par type de problème. La règle est
    « type:nom » (par exemple `dependencies:vue3-swatches`) : une nouvelle dépendance inutilisée est
    un nouveau couple, même dans un fichier qui en avait déjà une."""
    findings = []
    data = json.loads(output or "{}")
    for issue in data.get("issues", []):
        path = _relative(issue["file"], FRONTEND)
        for kind, entries in issue.items():
            if kind in ("file", "owners") or not isinstance(entries, list):
                continue
            for entry in entries:
                name = entry.get("name") if isinstance(entry, dict) else str(entry)
                line = entry.get("line", 0) if isinstance(entry, dict) else 0
                findings.append(Finding(path, f"{kind}:{name}", line or 0, f"{kind} : {name}"))
    return findings


TOOLS: dict[str, Tool] = {
    "ruff": Tool("ruff", [sys.executable, "-m", "ruff", "check", "--output-format", "json", "--no-cache", "."],
                 REPO, _parse_ruff, frozenset({"BLE001"})),
    "mypy": Tool("mypy", [sys.executable, "-m", "mypy", "--output", "json"], REPO, _parse_mypy),
    "eslint": Tool("eslint", ["npx", "--no-install", "eslint", "--format", "json", "."], FRONTEND, _parse_eslint),
    # Dépendances seulement (inutilisées, absentes de package.json, binaires, imports introuvables) :
    # les exports et fichiers inutilisés relèvent d'un chantier à part.
    "knip": Tool("knip", ["npx", "--no-install", "knip", "--reporter", "json",
                          "--include", "dependencies,unlisted,binaries,unresolved"], FRONTEND, _parse_knip),
}


def run_tool(tool: Tool) -> list[Finding]:
    """Lance l'analyseur ; un code de sortie non nul est normal (il a trouvé des erreurs), une
    sortie illisible ne l'est pas."""
    process = subprocess.run(tool.command, cwd=tool.cwd, capture_output=True, text=True)
    try:
        return tool.parse(process.stdout)
    except (json.JSONDecodeError, KeyError, TypeError) as error:
        sys.stderr.write(process.stdout[-4000:] + process.stderr[-4000:])
        raise SystemExit(f"{tool.name} : sortie illisible ({error}), code {process.returncode}")


def count(findings: Iterable[Finding]) -> dict[str, dict[str, int]]:
    counter = Counter((finding.path, finding.rule) for finding in findings)
    result: dict[str, dict[str, int]] = {}
    for (path, rule), number in sorted(counter.items()):
        result.setdefault(path, {})[rule] = number
    return result


def baseline_path(tool: Tool) -> Path:
    return BASELINES / f"{tool.name}.json"


def load_baseline(tool: Tool) -> dict[str, dict[str, int]]:
    path = baseline_path(tool)
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))["counts"]


def write_baseline(tool: Tool, counts: dict[str, dict[str, int]]) -> None:
    BASELINES.mkdir(parents=True, exist_ok=True)
    total = sum(sum(rules.values()) for rules in counts.values())
    document = {
        "_comment": "Référence du cliquet de tools/quality/ratchet.py (specs/architecture.md § 9.M) : "
                    "nombre d'erreurs tolérées par fichier et par règle. Ne se réécrit qu'avec "
                    f"`ratchet.py {tool.name} --update`, après avoir CORRIGÉ des erreurs.",
        "tool": tool.name,
        "total": total,
        "counts": counts,
    }
    baseline_path(tool).write_text(json.dumps(document, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


def _annotation(level: str, finding: Finding, title: str) -> str:
    message = finding.message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if os.environ.get("GITHUB_ACTIONS"):
        return f"::{level} file={finding.path},line={finding.line},title={title}::{message}"
    return f"  {finding.path}:{finding.line}: [{finding.rule}] {finding.message}"


def compare(tool: Tool, findings: list[Finding], only: set[str] | None = None) -> int:
    """Affiche la comparaison avec la référence ; renvoie le code de sortie (1 si régression).
    `only` : chemins analysés (option `--files`) — la référence est restreinte à ces fichiers."""
    current = count(findings)
    reference = load_baseline(tool)
    if only is not None:
        reference = {path: rules for path, rules in reference.items() if path in only}
    regressions: list[tuple[str, str, int, int]] = []
    warnings: list[tuple[str, str, int, int]] = []
    improvements = 0
    for path in sorted(set(current) | set(reference)):
        for rule in sorted(set(current.get(path, {})) | set(reference.get(path, {}))):
            now, before = current.get(path, {}).get(rule, 0), reference.get(path, {}).get(rule, 0)
            if now > before:
                (warnings if rule in tool.warn_only else regressions).append((path, rule, before, now))
            elif now < before:
                improvements += before - now

    total_now = sum(sum(r.values()) for r in current.values())
    total_before = sum(sum(r.values()) for r in reference.values())
    print(f"{tool.name} : {total_now} erreurs (référence : {total_before}).")
    for kind, level, items in (("nouvelles erreurs", "error", regressions), ("à surveiller", "warning", warnings)):
        if not items:
            continue
        print(f"{tool.name} — {kind} :")
        for path, rule, before, now in items:
            print(f"- {path} [{rule}] : {before} → {now}")
            for finding in findings:
                if finding.path == path and finding.rule == rule:
                    print(_annotation(level, finding, f"{tool.name} {rule} ({before} → {now} dans ce fichier)"))
    if improvements and only is None:
        print(f"{tool.name} : {improvements} erreur(s) de moins que la référence — la resserrer : "
              f"backend/.venv/bin/python tools/quality/ratchet.py {tool.name} --update")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            status = "nouvelles erreurs" if regressions else "aucune nouvelle erreur"
            handle.write(f"| {tool.name} | {total_now} | {total_before} | {status} |\n")
    return 1 if regressions else 0


# Analyseurs qui acceptent une liste de fichiers : extensions qu'ils lisent, et dossier depuis
# lequel ils sont lancés (les chemins leur sont donnés relatifs à ce dossier).
FILE_TOOLS = {"ruff": ((".py",), REPO), "eslint": ((".js", ".mjs", ".cjs", ".ts", ".tsx", ".vue"), FRONTEND)}


def check_files(tool: Tool, paths: list[str]) -> int:
    """Le cliquet sur quelques fichiers seulement (option `--files`)."""
    extensions, cwd = FILE_TOOLS[tool.name]
    prefix = cwd.relative_to(REPO).as_posix()
    wanted = sorted({Path(p).as_posix() for p in paths if p.endswith(extensions)
                     and (prefix == "." or p.startswith(prefix + "/")) and (REPO / p).exists()})
    if not wanted:
        return 0
    arguments = [str((REPO / p).relative_to(cwd)) for p in wanted]
    if tool.name == "ruff":
        # Les fichiers nommés passeraient outre les exclusions de pyproject.toml sans --force-exclude.
        command = [*tool.command[:-1], "--force-exclude", *arguments]
    else:
        command = [*tool.command[:-1], "--no-warn-ignored", *arguments]
    findings = run_tool(Tool(tool.name, command, tool.cwd, tool.parse, tool.warn_only))
    return compare(tool, findings, only=set(wanted))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("tool", choices=[*TOOLS, "all"])
    parser.add_argument("--update", action="store_true",
                        help="réécrire la référence avec les comptes actuels (après correction)")
    parser.add_argument("--files", nargs="*", metavar="CHEMIN",
                        help="ruff ou eslint : analyser ces seuls fichiers (relatifs à la racine du dépôt)")
    args = parser.parse_args(argv)

    if args.files is not None:
        if args.tool not in FILE_TOOLS or args.update:
            parser.error("--files : ruff ou eslint seulement, sans --update")
        return check_files(TOOLS[args.tool], args.files)

    status = 0
    for name in (TOOLS if args.tool == "all" else [args.tool]):
        tool = TOOLS[name]
        findings = run_tool(tool)
        if args.update:
            if baseline_path(tool).exists() and compare(tool, findings):
                print(f"{name} : ATTENTION, la nouvelle référence tolère des erreurs de plus (ci-dessus) : "
                      "à justifier dans la demande de fusion (fichier renommé, règle ajoutée…).")
            write_baseline(tool, count(findings))
            print(f"{name} : référence réécrite ({len(findings)} erreurs), {baseline_path(tool).relative_to(REPO)}.")
        else:
            status |= compare(tool, findings)
    return status


if __name__ == "__main__":
    sys.exit(main())
