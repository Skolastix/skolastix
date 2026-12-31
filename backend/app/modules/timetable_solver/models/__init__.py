"""Code des moteurs de calcul (specs/archive/plan_modularite.md § 5.9) : orchestration, SolverForge (Rust) et
Timefold (Java). Aucun modèle de données ici : rien n'est importé au chargement du module. Chaque
fichier est importé à l'usage — les assistants et les routes le font à l'appel —, et le moteur
Timefold seulement s'il est choisi (`timetable_solver.engine`, voir config.py)."""
import importlib as _importlib
import pkgutil as _pkgutil

# Registre unique des moteurs (engine_protocol.register_engine, audit d'architecture MOD-3) : chaque
# sous-paquet `*_engine/` de ce dossier s'y inscrit lui-même dans son `__init__.py`, qui n'importe
# rien de lourd (ni Rust ni JVM). Découverts par leur nom plutôt que listés : un moteur absent de
# l'installation (Timefold, retiré du paquet .deb et de la distribution Windows) n'est simplement
# pas inscrit.
for _engine in _pkgutil.iter_modules(__path__):
    if _engine.ispkg and _engine.name.endswith("_engine"):
        _importlib.import_module(f"{__name__}.{_engine.name}")

# Exception : les mesures du tableau de bord sont des ressources de l'API générique (deux
# TransientModel, plus la répartition au réfectoire de la demi-pension), qui doivent donc être
# connues au chargement. Le fichier n'importe le moteur
# (klepsydrix_solver_py) qu'à la lecture.
from . import half_board_distribution, timetable_quality  # noqa: F401,E402
