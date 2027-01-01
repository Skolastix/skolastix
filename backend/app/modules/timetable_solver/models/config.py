"""Réglages d'instance du calcul automatique : section `timetable_solver:` d'instance.yaml.

Lus une fois au démarrage, valables pour toutes les bases servies (voir
core/modules/instance_config.py). Les anciens noms, au premier niveau d'instance.yaml (`SOLVER_*`)
ou dans `server:` (`shutdown_solver_timeout_seconds`), sont toujours lus : une installation
existante n'a rien à réécrire.
"""
import os
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.app.core.modules.instance_config import module_config
from backend.app.modules.timetable_solver.models.engine_protocol import EngineName


class SolverConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Moteur de résolution actif, toutes bases confondues : "solverforge" (défaut) ou "timefold"
    # (plan_migration_multi_solver.md § 0). Un nom, pas un import de moteur : chaque point d'entrée
    # le résout dans le registre unique (engine_protocol.resolve_engine). Une valeur inconnue est
    # refusée AU DÉMARRAGE, avec la liste des valeurs possibles ; un moteur choisi mais pas installé
    # aussi (solver_orchestration.assert_consistent_solver_configuration). Audit d'architecture MOD-3.
    engine: EngineName = "solverforge"

    # Où le calcul s'exécute pour les actions portables en WASM (plan_migration_multi_solver.md
    # § 5.1) : "client" (navigateur, défaut) ou "server". Découvert par le frontend via
    # GET /api/solver/mode. Les 4 points d'entrée (COURSE_PLACEMENT, CLASSROOM_ASSIGNMENT,
    # OPTIMIZE_*) et la heatmap interactive tournent en mode client. Exige engine="solverforge" :
    # Timefold ne peut pas tourner en WASM (solver_orchestration.py::
    # assert_consistent_solver_configuration).
    execution_mode: str = "client"

    # Limites de temps d'une résolution, en secondes : durée totale, et durée sans amélioration du
    # score.
    time_limit_seconds: int = 300
    unimproved_time_limit_seconds: int = 10

    # Placement automatique : s'arrête dès la 1re solution faisable (best_score_feasible), avec ce
    # plafond de durée comme filet de sécurité si aucune solution faisable n'est jamais atteinte.
    course_placement_ceiling_seconds: int = 300

    # Assistant « Optimiser l'emploi du temps » : borne et valeurs proposées des durées saisies.
    optimize_max_compute_ceiling_seconds: int = 43200   # 12 h, borne dure
    optimize_default_max_compute_seconds: int = 3600    # 1 h
    optimize_default_max_no_progress_seconds: int = 900  # 15 min

    # Nombre de résolutions serveur simultanées, toutes bases confondues (architecture.md,
    # « Concurrence des résolutions ») : au-delà, une demande passe en file d'attente (statut
    # QUEUED). Chaque résolution est mono-thread et s'arrête sur un budget de TEMPS : la diluer
    # sur trop peu de cœurs réduit sa qualité, pas sa durée. Défaut : nombre de cœurs de la machine
    # (repli à 4), à baisser pour garder des cœurs à l'API.
    max_concurrent_solves: int = Field(default_factory=lambda: os.cpu_count() or 4)

    # Où vit l'exécuteur des calculs serveur (architecture.md §9.J) :
    # "in_web" (défaut) dans le processus web, qui n'a alors qu'un seul worker ; "separate" dans son
    # propre programme (python -m backend.app.modules.timetable_solver.executor), le site pouvant
    # alors avoir autant de workers qu'on veut. Sans effet en execution_mode="client".
    server_executor: Literal["in_web", "separate"] = "in_web"

    # Comment l'exécuteur fait tourner chaque calcul (même plan, § 5.3) : "thread" (défaut, le moins
    # de mémoire, mais un plantage de moteur emporte tous les calculs) ou "process" (un processus par
    # place de calcul : un plantage n'emporte que son calcul). En "process" avec Timefold, chaque
    # processus a sa propre JVM : jvm_max_heap_mb borne alors CHAQUE calcul.
    server_calculations: Literal["thread", "process"] = "thread"

    # Tas maximal de la JVM (-Xmx, en Mo — Timefold uniquement, timefold_engine/constraints.py).
    # Sans borne, une JVM prend jusqu'à 1/4 de la RAM : la borne protège l'hôte du swap si plusieurs
    # résolutions volumineuses tournent en même temps. En server_calculations="thread", toutes les
    # résolutions partagent UNE JVM (architecture.md § 9.F) : la borne vaut pour toutes ensemble. En
    # "process", chaque processus de calcul a la sienne : la borne vaut pour chacun, et le total peut
    # atteindre max_concurrent_solves × jvm_max_heap_mb (l'exécuteur l'écrit dans le journal).
    jvm_max_heap_mb: int = 2048

    # Arrêt du process (SIGTERM, Ctrl+C, redémarrage) pendant une résolution serveur : délai
    # accordé aux résolutions en cours pour s'interrompre et ENREGISTRER leur meilleure solution,
    # comme un clic sur « Arrêter » (SolverState.stop_all). Au-delà, elles sont tuées avec le
    # process. Rester sous le délai de l'outil qui arrête le service : start_services.sh attend
    # 90 s avant un kill -9, comme TimeoutStopSec par défaut de systemd.
    shutdown_timeout_seconds: int = 60


# Anciens noms, toujours lus (voir la docstring de ce fichier).
LEGACY_NAMES = {
    "engine": "SOLVER_ENGINE",
    "execution_mode": "SOLVER_EXECUTION_MODE",
    "time_limit_seconds": "SOLVER_TIME_LIMIT_SECONDS",
    "unimproved_time_limit_seconds": "SOLVER_UNIMPROVED_TIME_LIMIT_SECONDS",
    "course_placement_ceiling_seconds": "SOLVER_COURSE_PLACEMENT_CEILING_SECONDS",
    "optimize_max_compute_ceiling_seconds": "SOLVER_OPTIMIZE_MAX_COMPUTE_CEILING_SECONDS",
    "optimize_default_max_compute_seconds": "SOLVER_OPTIMIZE_DEFAULT_MAX_COMPUTE_SECONDS",
    "optimize_default_max_no_progress_seconds": "SOLVER_OPTIMIZE_DEFAULT_MAX_NO_PROGRESS_SECONDS",
    "max_concurrent_solves": "SOLVER_MAX_CONCURRENT_SOLVES",
    "jvm_max_heap_mb": "SOLVER_JVM_MAX_HEAP_MB",
    "shutdown_timeout_seconds": "server.shutdown_solver_timeout_seconds",
}

solver_config: SolverConfig = module_config("timetable_solver", SolverConfig, LEGACY_NAMES)
