"""
Modules de Skolastix (voir specs/archive/plan_modularite.md, architecture.md § 28).

Chaque sous-dossier pourvu d'un `__manifest__.py` est un module. Seuls ceux que liste
`instance.yaml` (clé `modules`) sont chargés, par `backend.app.core.modules.load_modules()`. Les
dossiers de `modules_paths` sont ajoutés au chemin de ce paquet au chargement : un module tiers
s'importe lui aussi comme `backend.app.modules.<nom>`.
"""

# Ordre de chargement : importer un module directement (`from backend.app.modules.base_school.models
# .teacher import Teacher`, premier import d'un test, `python -m backend.app.modules.….executor`)
# passe d'abord par ce paquet. On charge donc ici les modèles du socle, qui chargent à leur tour les
# modules de l'instance dans l'ordre de leurs dépendances (`load_modules`, idempotent). Sans cela,
# le module visé commencerait à s'importer avant le socle, et l'import circulaire qui en résulte
# échouerait (« partially initialized module »). Pendant `load_modules`, ce paquet est déjà dans
# `sys.modules` : la ligne ci-dessous ne fait alors rien.
import backend.app.core.models  # noqa: E402,F401
