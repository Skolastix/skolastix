"""
Le dossier d'architecture suit le code (audit d'architecture du 2026-12-29, TRANS-2 point 3 ;
specs/architecture.md § 9.O).

- `specs/architecture.md` est un sommaire : chaque section est un fichier de `specs/architecture/`
  qui garde son numéro, et le sommaire les cite toutes ;
- chaque renvoi « architecture.md § N » ou « § N.X » écrit dans le dépôt (code, tests, documents)
  désigne une section, et une sous-section (titre `### X.`), qui existent ;
- chaque chemin de fichier cité entre accents graves dans `specs/architecture/*.md` existe encore
  (chemin complet, ou fin de chemin : `core/api/generic.py`, `GenericForm.vue`) ;
- la référence générée (`specs/architecture/reference-genere.md`) suit le code : à réécrire par
  `backend/.venv/bin/python tools/docs/architecture_reference.py`.
"""
from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SUMMARY = REPO / "specs" / "architecture.md"
SECTIONS_DIR = REPO / "specs" / "architecture"

# Chemins cités volontairement alors qu'ils n'existent pas (ou plus) dans le dépôt : chacun est
# présenté comme tel dans le texte. Ne pas y ajouter un chemin qui a simplement changé de place :
# corriger le texte.
CITED_PATH_EXCEPTIONS = {
    # Supprimés ou renommés, et décrits comme tels (« ex- », « supprimé », « anciennement »…).
    "CourseCompositionMapping.vue": "§ 15 : anciens widgets de l'assistant de décomposition",
    "CourseCompositionPreview.vue": "§ 15 : idem",
    "CourseCompositionWizard.vue": "§ 15 : ancien assistant, supprimé",
    "DynamicFilteredSelect.vue": "§ 15 : version intermédiaire rejetée",
    "ImpactConfirmDialog.vue": "§ 15 : supprimé (impact d'une suppression)",
    "MenuIcon.vue": "§ 30 : remplacé par BaseIcon",
    "ModulePanel.vue": "§ 15, § 28 : ex-nom de ScreenView.vue",
    "SystemSettingValueField.vue": "§ 28.I : widget supprimé",
    "services/displayNames.ts": "§ 18.D : supprimé avec la route display_name",
    "utils/domainContext.ts": "§ 15 : supprimé",
    "utils/resourceFormatters.ts": "§ 15 : ex-nom de timetable_base/resourceNames.ts",
    "timetable_base/models/course_access.py": "§ 18.F, § 28.S : remplacé par require_model_access",
    "core/write_token_middleware.py": "§ 15.T : remplacé par check_write_token",
    "core/time_utils.py": "§ 28.K : a rejoint timetable_base",
    "solver.py": "§ 9, § 12, § 16 : ancien nom de l'orchestration",
    "backend/app/solver": "§ 28.H : ancien emplacement des moteurs",
    "backend/tools/iso_reference.py": "§ 28.A : outil retiré à la fin du chantier",
    "iso_accepted.json": "§ 28.A : idem",
    "admin.html": "§ 19 : second point d'entrée envisagé, jamais créé",
    # Hors du dépôt : fichiers produits à la construction ou à l'exécution, outils et exemples.
    "avatar_mixin.py": "§ 31 : fichier d'Odoo",
    "coverage.py": "§ 9.E : l'outil de mesure de couverture",
    "latest.json": "§ 27 : publié avec chaque version",
    "versions.json": "§ 27.G : écrit par la construction du site",
    "robots.txt": "§ 24 : absent à dessein",
    "last_meta_edgetts.json": "§ 27.L : état local du script de démonstration, ignoré",
    "../install.sh": "§ 27.G : exemple de lien relatif que le site ne sert pas",
    "site/guide": "§ 27.G : copie de user_doc/ écrite par la construction du site",
    "site/news/AAAA-MM-JJ-titre-en-anglais.md": "§ 27.G : gabarit de nom",
}
# Dossiers et fichiers produits à l'exécution ou à la construction, jamais suivis par git.
RUNTIME_PREFIXES = ("logs/", "run/", "dist/", "node_modules", "frontend/dist", "frontend/node_modules",
                    "instance.yaml", "guide/", "releases/", "lib/python")

_SECTION_FILE = re.compile(r"^(\d\d)-[a-z0-9-]+\.md$")
_SUBSECTION = re.compile(r"^### ([A-Z]{1,2}(?:\.\d+)?(?: bis| ter)?)[.\s]")
# « architecture.md § 16.F », « architecture.md, § 9.C bis », « specs/architecture.md §27.G » —
# mais pas « audit_architecture.md § … ».
_REFERENCE = re.compile(
    r"(?<![\w.-])architecture\.md[\s,;:()«»\"'`]{0,4}§\s?(\d+)"
    r"(?:\.([A-Z]{1,2}(?![a-zà-ÿ])(?:\.\d+)?)(?:\s(bis|ter)\b)?)?"
)
_BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".woff", ".woff2", ".ttf", ".jar", ".zip",
                    ".gz", ".mo", ".pdf", ".wasm", ".db", ".mp4", ".webm", ".xlsx", ".ods", ".odt", ".lock"}
_CODE_SPAN = re.compile(r"`([^`\n]+)`")
_TOKEN = re.compile(r"^[\w.@\-/]+$")
_FILE_SUFFIX = re.compile(
    r"\.(py|ts|vue|js|mjs|cjs|rs|sh|java|json|ya?ml|toml|md|html|css|txt|po|pot|ps1|iss|svg|png|conf|service"
    r"|example|lock|cfg|ini|xml|sql)$"
)


@lru_cache(maxsize=1)
def _tracked() -> tuple[str, ...]:
    """Fichiers suivis par git, et ceux qui le seront (nouveaux, non ignorés), encore présents."""
    output = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=REPO, capture_output=True, text=True, check=True,
    ).stdout
    return tuple(path for path in output.split("\0") if path and (REPO / path).exists())


@lru_cache(maxsize=1)
def _known_paths() -> frozenset[str]:
    """Fichiers suivis et leurs dossiers."""
    paths = set(_tracked())
    for path in _tracked():
        parts = path.split("/")
        paths.update("/".join(parts[:index]) for index in range(1, len(parts)))
    return frozenset(paths)


def _section_files() -> dict[int, Path]:
    files = {}
    for path in SECTIONS_DIR.glob("*.md"):
        match = _SECTION_FILE.match(path.name)
        if match:
            files[int(match.group(1))] = path
    return files


def _outside_fences(path: Path):
    fence = False
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.startswith("```"):
            fence = not fence
            continue
        if not fence:
            yield number, line


@lru_cache(maxsize=1)
def _subsections() -> dict[int, frozenset[str]]:
    result = {}
    for number, path in _section_files().items():
        result[number] = frozenset(
            match.group(1) for _, line in _outside_fences(path) if (match := _SUBSECTION.match(line))
        )
    return result


def test_one_file_per_section_listed_by_the_summary():
    files = _section_files()
    assert sorted(files) == list(range(1, max(files) + 1)), "numéros de section manquants"
    summary = SUMMARY.read_text(encoding="utf-8")
    for number, path in files.items():
        first_heading = next(line for _, line in _outside_fences(path) if line.startswith("## "))
        assert first_heading.startswith(f"## {number}. "), f"{path.name} : le titre ne porte pas le numéro {number}"
        assert f"](architecture/{path.name})" in summary, f"{path.name} absent du sommaire"
    for target in re.findall(r"\]\((architecture/[^)#]+)\)", summary):
        assert (SUMMARY.parent / target).exists(), f"lien du sommaire cassé : {target}"


def test_architecture_references_point_to_existing_sections():
    sections = _subsections()
    broken, count = [], 0
    for relative in _tracked():
        path = REPO / relative
        if path.suffix.lower() in _BINARY_SUFFIXES or "/vendor/" in relative:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if "architecture.md" not in text:
            continue
        for number, line in enumerate(text.splitlines(), 1):
            for match in _REFERENCE.finditer(line):
                count += 1
                section, subsection = int(match.group(1)), match.group(2)
                if subsection and match.group(3):
                    subsection = f"{subsection} {match.group(3)}"
                if section not in sections or (subsection and subsection not in sections[section]):
                    broken.append(f"{relative}:{number} : {match.group(0)}")
    assert count > 500, f"seulement {count} renvois trouvés : l'expression ne les reconnaît plus"
    assert not broken, "renvois vers une section absente :\n" + "\n".join(broken)


def _cited_path(span: str) -> str | None:
    """Le chemin de fichier cité par un texte entre accents graves, ou None si ce n'en est pas un."""
    span = re.split(r"::|#|:\d", span.strip())[0].rstrip("/")
    if not span or not _TOKEN.match(span) or "*" in span:
        return None
    if span.startswith(("/", "http")) or (span.startswith(".") and not span.startswith(("./", "../"))):
        return None
    if "/" in span:
        roots = {path.split("/")[0] for path in _tracked() if "/" in path}
        return span if _FILE_SUFFIX.search(span) or span.split("/")[0] in roots else None
    return span if _FILE_SUFFIX.search(span) else None


def _exists(cited: str) -> bool:
    known = _known_paths()
    cited = cited.removeprefix("./")
    # `module.py` peut être un paquet ; `backend/requirements` désigne la paire `.in` / `.txt`.
    candidates = [cited, cited + ".in"] + ([cited[:-3] + "/__init__.py"] if cited.endswith(".py") else [])
    return any(c in known or any(path.endswith("/" + c) for path in known) for c in candidates)


def test_paths_cited_in_the_architecture_exist():
    missing = {}
    for path in sorted(SECTIONS_DIR.glob("*.md")):
        for number, line in _outside_fences(path):
            for match in _CODE_SPAN.finditer(line):
                cited = _cited_path(match.group(1))
                if not cited or cited.startswith(RUNTIME_PREFIXES) or "/pkg" in cited:
                    continue
                if cited not in CITED_PATH_EXCEPTIONS and not _exists(cited):
                    missing.setdefault(cited, []).append(f"{path.name}:{number}")
    assert not missing, "chemins cités introuvables (corriger le texte) :\n" + "\n".join(
        f"{cited} ({', '.join(places)})" for cited, places in sorted(missing.items())
    )


def test_path_exceptions_are_still_needed():
    cited = {
        _cited_path(match.group(1))
        for path in SECTIONS_DIR.glob("*.md")
        for _, line in _outside_fences(path)
        for match in _CODE_SPAN.finditer(line)
    }
    unused = sorted(path for path in CITED_PATH_EXCEPTIONS if path not in cited or _exists(path))
    assert not unused, f"exceptions devenues inutiles, à retirer : {unused}"


@pytest.fixture(scope="module")
def reference_tool():
    spec = importlib.util.spec_from_file_location("architecture_reference", REPO / "tools" / "docs" / "architecture_reference.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["architecture_reference"] = module
    spec.loader.exec_module(module)
    return module


def test_generated_reference_is_up_to_date(reference_tool):
    committed = reference_tool.OUTPUT.read_text(encoding="utf-8")
    if f"<!-- modules: {', '.join(reference_tool.loaded_module_names())} -->" not in committed:
        # Passe « socle » de la CI (§ 28.D) : la référence est tirée avec tous les modules.
        pytest.skip("référence tirée avec d'autres modules que ceux de cette instance")
    assert reference_tool.render() == committed, (
        "Référence de l'architecture périmée : lancer "
        "`backend/.venv/bin/python tools/docs/architecture_reference.py` et commiter le résultat."
    )
