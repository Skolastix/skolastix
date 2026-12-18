"""
Tests des moteurs PDF (backend/app/core/pdf/) — voir architecture.md §22.J.

Le branchement de `render_pdf` sur le moteur est testé dans test_reports.py, à côté du test qui
vérifie qu'un PDF sort réellement.
"""
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.app.core.config import PrintingConfig
from backend.app.core.pdf import ENGINES, load_engine
from backend.app.core.pdf.weasyprint_engine import WeasyPrintEngine

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_default_engine_is_weasyprint():
    assert PrintingConfig().engine == "weasyprint"


def test_default_workers_leave_one_core_to_the_server(monkeypatch):
    """`auto` par défaut (architecture.md §22.J) : cœurs moins un, entre 1 et 4."""
    import os

    assert PrintingConfig().workers == "auto"
    for cores, expected in ((1, 1), (2, 1), (4, 3), (16, 4)):
        monkeypatch.setattr(os, "cpu_count", lambda cores=cores: cores)
        assert PrintingConfig().resolved_workers() == expected


def test_unknown_engine_is_refused_at_configuration_time():
    """Un nom de moteur inconnu doit empêcher le démarrage, pas faire échouer la première
    impression des semaines plus tard."""
    with pytest.raises(ValidationError, match="moteur PDF inconnu"):
        PrintingConfig(engine="chromium")


def test_every_declared_engine_loads():
    for name in ENGINES:
        assert load_engine(name).name == name


def test_weasyprint_engine_converts_html_to_pdf(tmp_path):
    pdf = WeasyPrintEngine().convert("<html><body><p>Bonjour</p></body></html>", base_url=str(tmp_path))
    assert pdf.startswith(b"%PDF-")


def test_weasyprint_engine_imports_nothing_from_the_application():
    """
    Le moteur doit pouvoir être importé seul dans un processus d'impression (pool, §22.J) : ni la
    base, ni la configuration, ni Jinja, ni le registre des modules — donc jamais la JVM de
    Timefold, cause du plantage du §22.H. Vérifié dans un interpréteur neuf, seul moyen de voir
    ce que l'import charge réellement.
    """
    probe = (
        "import sys; sys.path.insert(0, sys.argv[1]);"
        "import backend.app.core.pdf.weasyprint_engine;"
        "print('\\n'.join(sorted(sys.modules)))"
    )
    loaded = subprocess.run(
        [sys.executable, "-I", "-c", probe, str(REPO_ROOT)], capture_output=True, text=True, check=True,
    ).stdout.split()
    app_modules = {name for name in loaded if name.startswith("backend")}
    assert app_modules == {
        "backend", "backend.app", "backend.app.core", "backend.app.core.pdf",
        "backend.app.core.pdf.weasyprint_engine",
    }
    for heavy in ("sqlalchemy", "jinja2", "pydantic", "jpype", "weasyprint"):
        assert heavy not in loaded, f"{heavy} chargé par le simple import du moteur"
