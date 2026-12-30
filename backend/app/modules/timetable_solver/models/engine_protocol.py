"""
Contrat partagé entre les moteurs de résolution (SolverForge par défaut, Timefold optionnel) —
voir plan_migration_multi_solver.md §1.E pour le détail des corrections apportées à ce contrat
pendant sa conception (TerminationPolicy neutre, retrait de get_solver_factory du contrat).
"""
from dataclasses import dataclass
from typing import Callable, Any, Optional


class HeatmapUnavailableError(RuntimeError):
    """L'aide au placement (`compute_heatmap`) n'a pas pu être calculée. Le moteur journalise la
    cause (pile d'appels comprise) ; seul un message générique part au navigateur, traduit en 500
    par core/error_handlers.py (`HTTP_EXCEPTIONS` du module). Avant, l'adaptateur Timefold renvoyait
    `{"error": ..., "traceback": ...}` : la pile d'appels du serveur arrivait dans le navigateur
    (audit d'architecture du 2026-12-29, MOD-4)."""


@dataclass(frozen=True)
class TerminationPolicy:
    """Représentation neutre du budget de résolution — zéro type Timefold. Construite directement
    par les fichiers d'entrée (*_solver.py), sans aucun import Timefold ; chaque implémentation de
    `run_solve` la traduit en interne vers son propre mécanisme (TerminationConfig côté Timefold,
    un mécanisme Rust équivalent côté SolverForge). Les 3 paramètres sont déjà ceux de l'ancien
    `_course_placement_termination_config`, juste dépouillés de leur habillage Timefold."""
    spent_limit_seconds: int
    best_score_feasible: bool = False
    unimproved_spent_limit_seconds: Optional[int] = None


@dataclass(frozen=True)
class SolverEngine:
    """Les 3 points que l'orchestrateur générique (solver_orchestration.py) a besoin d'appeler,
    indépendamment du moteur et du domaine.

    Pas de `get_solver_factory` ici : chaque implémentation de `run_solve`/`explain`/
    `compute_heatmap` gère en interne le détail de construction/mise en cache de son propre moteur,
    s'il y en a un — exposer ce point dans le contrat générique aurait forcé SolverForge à
    implémenter une optimisation (le cache de traduction bytecode JPype) qui ne lui sert à rien, sa
    liaison aux contraintes se faisant par monomorphisation à la compilation du crate, jamais à
    l'exécution.

    `run_solve(problem, policy, on_progress, on_started) -> solution` :
      - `on_progress(hard_score, soft_score)` pour CLASSROOM_ASSIGNMENT (2 niveaux) ou
        `on_progress(hard_score, medium_score, soft_score)` pour COURSE_PLACEMENT (3 niveaux,
        `HardMediumSoftScore` — plan_migration_multi_solver.md, annexe "stabilité comme pur
        départage") : notifié à chaque amélioration de score pendant la résolution. Arité variable
        tolérée côté appelant générique (`solver_orchestration.py::SolverState.set_progress`),
        jamais un `Callable[...]` figé ici.
      - `on_started(handle)` : notifié dès qu'un objet annulable existe (avant que l'appel ne
        bloque) — `handle` doit exposer une méthode `terminate_early()`. Nécessaire pour que
        `SolverState.stop_solving` puisse annuler une résolution déjà en cours : `run_solve` étant
        un appel bloquant unique, c'est le seul moyen de faire remonter une référence utilisable
        pour l'annulation pendant qu'il tourne encore.

    `explain`/`compute_heatmap` sont optionnels (None par défaut) : seul le domaine
    COURSE_PLACEMENT en a besoin aujourd'hui — CLASSROOM_ASSIGNMENT n'a ni explication de score ni
    heatmap exposées.
    """
    build_problem: Callable[..., Any]
    run_solve: Callable[[Any, TerminationPolicy, Callable, Callable], Any]
    write_back: Callable[..., None]
    explain: Optional[Callable[..., dict]] = None
    compute_heatmap: Optional[Callable[..., dict]] = None


def resolve_engine(registry: dict, engine_name: str) -> SolverEngine:
    """Résout `engine_name` dans le registre {"timefold": ..., "solverforge": ...} d'un domaine,
    avec une erreur explicite plutôt qu'un KeyError brut. Petit helper partagé pour éviter de
    dupliquer ce garde-fou dans chacun des 3 fichiers d'entrée (course_placement_solver.py,
    classroom_assignment_solver.py, optimize_pipeline_solver.py), qui construisent chacun leur
    propre registre plutôt que de passer par un registre central (voir solver_orchestration.py,
    qui ne connaît ni domaine ni moteur)."""
    if engine_name not in registry:
        raise NotImplementedError(f"Moteur '{engine_name}' non disponible pour ce domaine.")
    entry = registry[engine_name]
    if isinstance(entry, str):
        # Entrée paresseuse "module.chemin:NOM" — voir docstring de `lazy_engine`.
        module_name, _, attr = entry.partition(":")
        import importlib
        try:
            module = importlib.import_module(module_name)
        except ImportError as exc:
            raise NotImplementedError(
                f"Moteur '{engine_name}' indisponible dans cette installation ({exc}) — la "
                f"distribution Windows autonome n'embarque que SolverForge (plan_migration_multi_"
                f"solver.md §3.3)."
            ) from exc
        return getattr(module, attr)
    return entry


def lazy_engine(module_name: str, attr: str) -> str:
    """Référence paresseuse à un `SolverEngine` (résolue par `resolve_engine` seulement si CE
    moteur est réellement choisi). Les registres des fichiers d'entrée importaient tous les moteurs
    au chargement : impossible alors de démarrer sans le paquet `timefold` (JPype/JVM) installé,
    même avec SOLVER_ENGINE="solverforge" — or la distribution Windows autonome (§3.3) n'embarque
    délibérément aucune JVM. Une chaîne plutôt qu'un lambda : lisible telle quelle dans un registre,
    et sans risque de capturer une variable de boucle par erreur."""
    return f"{module_name}:{attr}"
