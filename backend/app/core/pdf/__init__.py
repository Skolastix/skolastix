"""
Moteurs de conversion HTML → PDF (voir architecture.md §22.J).

Un moteur ne fait QUE convertir : il reçoit une chaîne HTML déjà préparée par le serveur (données
lues avec les droits de l'utilisateur, traductions, gabarit Jinja — voir reports/base.py) et rend
des octets PDF. Il ne touche jamais à la base ni aux droits, ce qui permet de l'exécuter ailleurs
que dans le processus du serveur (pool d'impression, à venir).

Ce paquet vit dans `core/` et non dans `reports/` pour la même raison : importer
`backend.app.core.reports` charge Jinja, SQLAlchemy, la configuration et le registre des modules, alors
qu'un processus d'impression ne doit importer QUE son moteur. Aucune importation lourde ici, ni
dans les modules des moteurs (bibliothèque standard et moteur seulement).

Choix du moteur : `printing.engine` dans instance.yaml (voir core/config.py::PrintingConfig).
"""
from __future__ import annotations

import importlib
from typing import Protocol


class PdfEngine(Protocol):
    """Convertit un document HTML complet en PDF."""

    name: str

    def convert(self, html: str, base_url: str) -> bytes:
        """
        `base_url` : dossier où résoudre les ressources locales du document (feuilles de style,
        futur logo d'établissement). Aucune ressource distante n'est chargée : le rendu doit
        rester hors ligne et reproductible.
        """
        ...


# Nom du moteur (valeur de `printing.engine`) → "module:classe". Import paresseux : seul le moteur
# choisi est chargé, et ajouter un moteur (Paper Muncher…) n'ajoute aucune dépendance aux autres.
ENGINES: dict[str, str] = {
    "weasyprint": "backend.app.core.pdf.weasyprint_engine:WeasyPrintEngine",
}


def load_engine(name: str) -> PdfEngine:
    """Instancie le moteur `name`. `KeyError` si le nom est inconnu (refusé dès le chargement de la
    configuration, voir PrintingConfig : ne devrait jamais arriver ici)."""
    return load_engine_spec(ENGINES[name])


def load_engine_spec(spec: str) -> PdfEngine:
    """Instancie un moteur désigné par "module:classe". C'est sous cette forme que le pool transmet
    le moteur à ses processus : ils n'ont pas à relire la configuration."""
    module_name, _, class_name = spec.partition(":")
    return getattr(importlib.import_module(module_name), class_name)()


_engine: PdfEngine | None = None


def get_engine() -> PdfEngine:
    """Moteur configuré pour l'instance, créé une seule fois."""
    global _engine
    if _engine is None:
        from backend.app.core.config import settings

        _engine = load_engine(settings.printing.engine)
    return _engine
