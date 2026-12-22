"""
Modules de Skolastix (voir specs/archive/plan_modularite.md, architecture.md § 28).

Chaque sous-dossier pourvu d'un `__manifest__.py` est un module. Seuls ceux que liste
`instance.yaml` (clé `modules`) sont chargés, par `backend.app.core.modules.load_modules()`. Les
dossiers de `modules_paths` sont ajoutés au chemin de ce paquet au chargement : un module tiers
s'importe lui aussi comme `backend.app.modules.<nom>`.
"""
