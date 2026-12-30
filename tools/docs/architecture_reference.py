#!/usr/bin/env python3
"""
Listes de référence de l'architecture, générées à partir du code (audit d'architecture du
2026-12-29, TRANS-2 point 3 ; specs/architecture.md § 9.O).

Le dossier d'architecture décrit des mécanismes et leurs raisons ; les listes qui suivent le code
(modules, routes, ressources virtuelles `TransientModel`, paramètres système) périmaient dès qu'on
les écrivait à la main (« il n'existe qu'un seul `TransientModel` », alors qu'on en comptait 21).
Elles sont donc générées dans `specs/architecture/reference-genere.md` :

    backend/.venv/bin/python tools/docs/architecture_reference.py

Le fichier est commité ; `backend/tests/test_architecture_docs.py` vérifie qu'il suit le code (même
principe que le contrat de l'API, § 5.J), avec l'instance de développement (tous les modules) : la
passe « socle » de la CI, qui charge moins de modules, saute cette vérification.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUTPUT = REPO / "specs" / "architecture" / "reference-genere.md"

if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))


def _owner(python_module: str) -> str:
    """Module Skolastix d'un module Python : son nom, ou « socle » pour `backend.app.core`."""
    parts = python_module.split(".")
    if parts[:3] == ["backend", "app", "modules"] and len(parts) > 3:
        return parts[3]
    return "socle"


def _source(python_module: str) -> str:
    return python_module.replace(".", "/") + ".py"


def loaded_module_names() -> list[str]:
    from backend.app.core.modules import loaded_modules

    return sorted(manifest.name for manifest in loaded_modules())


def _modules_section() -> list[str]:
    from backend.app.core.modules import loaded_modules

    lines = ["## Modules", "", "| Module | Libellé | Dépend de |", "|---|---|---|"]
    for manifest in sorted(loaded_modules(), key=lambda item: item.name):
        depends = ", ".join(f"`{name}`" for name in manifest.depends) or "—"
        lines.append(f"| `{manifest.name}` | {manifest.label or '—'} | {depends} |")
    return lines


def _routes_section() -> list[str]:
    from fastapi.routing import APIRoute

    from backend.app.core.api.generic import MODEL_MAP
    from backend.app.main import app

    generic: set[tuple[str, str]] = set()
    specific: dict[str, set[tuple[str, str]]] = {}
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        if route.path.startswith("/api/generic/"):
            segments = route.path.split("/")
            if len(segments) > 3 and segments[3] in MODEL_MAP:
                segments[3] = "{ressource}"
            generic.update(("/".join(segments), method) for method in route.methods)
        else:
            owner = _owner(route.endpoint.__module__)
            specific.setdefault(owner, set()).update((route.path, method) for method in route.methods)

    lines = [
        "## Routes",
        "",
        "### Routes génériques (§ 5.B), communes à chaque ressource",
        "",
        f"{len(MODEL_MAP)} ressources (`MODEL_MAP`). Une ressource virtuelle (`TransientModel`) refuse "
        "l'écriture (405), une route annexe peut être absente de certaines ressources.",
        "",
    ]
    lines += [f"- `{method} {path}`" for path, method in sorted(generic)]
    lines += ["", "### Routes spécifiques, par module", ""]
    for owner in sorted(specific, key=lambda name: (name != "socle", name)):
        lines += [f"**{owner}**", ""]
        lines += [f"- `{method} {path}`" for path, method in sorted(specific[owner])]
        lines.append("")
    return lines[:-1]


def _transient_models_section() -> list[str]:
    from backend.app.core.models.base import TransientModel

    found: dict[str, type] = {}
    pending = list(TransientModel.__subclasses__())
    while pending:
        cls = pending.pop()
        pending.extend(cls.__subclasses__())
        resource = getattr(cls, "__tablename__", None)
        if resource:
            found[resource] = cls
    lines = [
        "## Ressources virtuelles (`TransientModel`)",
        "",
        "Lignes calculées à chaque lecture, sans table (§ 5.A et 5.B) : assistants, synthèses, "
        "listes de contrôle.",
        "",
        "| Ressource | Classe | Module | Fichier |",
        "|---|---|---|---|",
    ]
    for resource in sorted(found):
        cls = found[resource]
        lines.append(f"| `{resource}` | `{cls.__name__}` | `{_owner(cls.__module__)}` | `{_source(cls.__module__)}` |")
    return lines


def _settings_section() -> list[str]:
    from backend.app.core.models.system_setting import _SECTIONS, declared_settings

    lines = [
        "## Paramètres système",
        "",
        "Déclarés par `declare_setting` (§ 28.I), dans l'ordre de la page **Paramètres › Réglages** "
        "(rubrique, puis place déclarée).",
        "",
        "| Clé | Type | Rubrique | Module | Libellé |",
        "|---|---|---|---|---|",
    ]
    declarations = declared_settings()
    # Ordre de la page : rubriques par `sequence` (sans rubrique : en fin), puis place déclarée.
    order = sorted(
        range(len(declarations)),
        key=lambda index: (
            _SECTIONS[declarations[index].section].sequence if declarations[index].section in _SECTIONS else 10**6,
            index,
        ),
    )
    for declaration in (declarations[index] for index in order):
        section = _SECTIONS.get(declaration.section) if declaration.section else None
        flags = [flag for flag, on in (("lecture seule", declaration.read_only), ("secret", declaration.secret)) if on]
        kind = declaration.value_type + (f" ({', '.join(flags)})" if flags else "")
        lines.append(
            f"| `{declaration.key}` | {kind} | {section.label if section else '—'} "
            f"| `{_owner(declaration.module)}` | {declaration.label} |"
        )
    return lines


def render() -> str:
    """Le fichier de référence, tel qu'il doit être commité."""
    modules = loaded_module_names()
    parts = [
        "[Architecture technique](../architecture.md) › Référence générée",
        "",
        "# Référence générée à partir du code",
        "",
        "<!-- Fichier GÉNÉRÉ par tools/docs/architecture_reference.py : ne pas le modifier à la main. -->",
        f"<!-- modules: {', '.join(modules)} -->",
        "",
        "Ne pas modifier à la main : `backend/.venv/bin/python tools/docs/architecture_reference.py` le "
        "réécrit, et `backend/tests/test_architecture_docs.py` vérifie qu'il suit le code (§ 9.O). "
        "Tiré de l'instance de développement, tous les modules chargés.",
        "",
    ]
    for section in (_modules_section(), _routes_section(), _transient_models_section(), _settings_section()):
        parts += section + [""]
    return "\n".join(parts)


def main() -> None:
    OUTPUT.write_text(render(), encoding="utf-8")
    print(f"Écrit : {OUTPUT.relative_to(REPO)}")


if __name__ == "__main__":
    main()
