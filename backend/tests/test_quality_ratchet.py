"""
Cliquet des analyseurs statiques (`tools/quality/ratchet.py`, architecture.md § 9.M) : seules les
erreurs nouvelles bloquent ; une erreur qui change de ligne n'est pas nouvelle ; les règles
« à surveiller » ne bloquent jamais. Les analyseurs eux-mêmes ne sont pas lancés ici (la CI le
fait) : on vérifie la lecture de leurs sorties et la comparaison avec la référence.
"""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def ratchet(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("quality_ratchet", REPO / "tools" / "quality" / "ratchet.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["quality_ratchet"] = module
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "BASELINES", tmp_path)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    yield module
    sys.modules.pop("quality_ratchet", None)


def test_tool_outputs_are_read_into_repository_relative_findings(ratchet):
    ruff = ratchet._parse_ruff(json.dumps([{
        "filename": str(REPO / "backend/app/core/x.py"), "code": "F401", "location": {"row": 3}, "message": "unused",
    }]))
    mypy = ratchet._parse_mypy("\n".join([
        json.dumps({"file": "backend/app/core/x.py", "line": 7, "code": "arg-type", "message": "m", "severity": "error"}),
        json.dumps({"file": "backend/app/core/x.py", "line": 7, "code": None, "message": "n", "severity": "note"}),
        "Found 1 error",
    ]))
    eslint = ratchet._parse_eslint(json.dumps([{
        "filePath": str(REPO / "frontend/src/a.ts"),
        "messages": [{"ruleId": "@typescript-eslint/no-explicit-any", "line": 2, "message": "any"},
                     {"ruleId": None, "line": 1, "message": "Parsing error"}],
    }]))
    knip = ratchet._parse_knip(json.dumps({"issues": [{
        "file": "package.json", "owners": [], "dependencies": [{"name": "vue3-swatches", "line": 27}], "unlisted": [],
    }]}))
    assert [(f.path, f.rule, f.line) for f in ruff] == [("backend/app/core/x.py", "F401", 3)]
    assert [(f.path, f.rule, f.line) for f in mypy] == [("backend/app/core/x.py", "arg-type", 7)]
    assert [(f.path, f.rule) for f in eslint] == [("frontend/src/a.ts", "@typescript-eslint/no-explicit-any"),
                                                   ("frontend/src/a.ts", "parsing")]
    assert [(f.path, f.rule) for f in knip] == [("frontend/package.json", "dependencies:vue3-swatches")]


def _finding(ratchet, rule, line=1, path="backend/app/core/x.py"):
    return ratchet.Finding(path, rule, line, "message")


def test_only_new_errors_fail(ratchet, capsys):
    tool = ratchet.TOOLS["ruff"]
    ratchet.write_baseline(tool, ratchet.count([_finding(ratchet, "F401", 3), _finding(ratchet, "BLE001", 9)]))

    # Même erreur, déplacée de quelques lignes : pas nouvelle.
    assert ratchet.compare(tool, [_finding(ratchet, "F401", 30), _finding(ratchet, "BLE001", 9)]) == 0
    # Une erreur de plus pour la même règle dans le même fichier : bloquée, et désignée.
    assert ratchet.compare(tool, [_finding(ratchet, "F401", 3), _finding(ratchet, "F401", 40),
                                  _finding(ratchet, "BLE001", 9)]) == 1
    assert "backend/app/core/x.py [F401] : 1 → 2" in capsys.readouterr().out
    # Règle « à surveiller » (BLE001 pour ruff) : signalée, jamais bloquante.
    assert ratchet.compare(tool, [_finding(ratchet, "F401", 3), _finding(ratchet, "BLE001", 9),
                                  _finding(ratchet, "BLE001", 12)]) == 0
    assert "à surveiller" in capsys.readouterr().out
    # Une erreur corrigée : invitation à resserrer la référence.
    assert ratchet.compare(tool, [_finding(ratchet, "BLE001", 9)]) == 0
    assert "--update" in capsys.readouterr().out


def test_files_option_compares_only_the_files_analysed(ratchet, capsys):
    """`--files` (crochet avant commit) : les autres fichiers de la référence ne comptent pas, ni
    comme erreurs corrigées, ni comme erreurs en moins à resserrer."""
    tool = ratchet.TOOLS["ruff"]
    other = "backend/app/core/y.py"
    ratchet.write_baseline(tool, ratchet.count([_finding(ratchet, "F401", 3), _finding(ratchet, "F401", 5, other)]))

    assert ratchet.compare(tool, [_finding(ratchet, "F401", 3)], only={"backend/app/core/x.py"}) == 0
    out = capsys.readouterr().out
    assert "référence : 1" in out and "--update" not in out
    assert ratchet.compare(tool, [_finding(ratchet, "F401", 3), _finding(ratchet, "F401", 8)],
                           only={"backend/app/core/x.py"}) == 1


def test_versioned_baselines_are_well_formed(ratchet):
    """Les références versionnées existent pour les quatre analyseurs et se relisent."""
    baselines = REPO / "tools" / "quality" / "baselines"
    for name in ratchet.TOOLS:
        document = json.loads((baselines / f"{name}.json").read_text(encoding="utf-8"))
        assert document["tool"] == name
        assert document["total"] == sum(sum(rules.values()) for rules in document["counts"].values())
        assert all(not path.startswith("/") for path in document["counts"])
