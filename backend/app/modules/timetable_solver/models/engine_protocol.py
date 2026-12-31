"""
Contrat partagé entre les moteurs de résolution (SolverForge par défaut, Timefold optionnel) —
voir plan_migration_multi_solver.md §1.E pour le détail des corrections apportées à ce contrat
pendant sa conception (TerminationPolicy neutre, retrait de get_solver_factory du contrat).
"""
import importlib
import importlib.util
from dataclasses import dataclass, field
from typing import Any, Callable, Literal, Optional, Protocol, get_args

from backend.app.core.errors import AppError, declare_error_code
from backend.app.core.i18n import N_

# Moteurs connus de la configuration (`timetable_solver.engine`, config.py) : une valeur hors de
# cette liste est refusée AU DÉMARRAGE par la validation de la configuration, avec la liste des
# valeurs possibles — plus au premier calcul (audit d'architecture, MOD-3).
EngineName = Literal["solverforge", "timefold"]
ENGINE_NAMES: tuple[str, ...] = get_args(EngineName)

# Domaines de calcul des moteurs livrés. Un module peut en inscrire d'autres (register_engine).
COURSE_PLACEMENT = "COURSE_PLACEMENT"
CLASSROOM_ASSIGNMENT = "CLASSROOM_ASSIGNMENT"


class HeatmapUnavailableError(AppError, RuntimeError):
    """L'aide au placement (`compute_heatmap`) n'a pas pu être calculée. Le moteur journalise la
    cause (pile d'appels comprise) ; seul un message générique part au navigateur : code
    `HEATMAP_UNAVAILABLE`, 500 (core/errors.py). Avant, l'adaptateur Timefold renvoyait
    `{"error": ..., "traceback": ...}` : la pile d'appels du serveur arrivait dans le navigateur
    (audit d'architecture du 2026-12-29, MOD-4)."""
    code = declare_error_code("HEATMAP_UNAVAILABLE", 500, N_("L'aide au placement n'a pas pu être calculée pour ce cours."))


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


class RunSolve(Protocol):
    """Signature de `SolverEngine.run_solve` (voir ci-dessous) : `on_metrics(dict)`, facultatif, reçoit
    les mesures du suivi d'un calcul (architecture.md § 26.N) ; un moteur qui n'en a pas l'ignore."""

    def __call__(self, problem: Any, policy: TerminationPolicy, on_progress: Callable[..., Any],
                 on_started: Callable[[Any], Any], on_metrics: Optional[Callable[[dict], Any]] = None) -> Any: ...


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

    `run_solve(problem, policy, on_progress, on_started, on_metrics=None) -> solution` (`RunSolve`) :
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
    run_solve: RunSolve
    write_back: Callable[..., None]
    explain: Optional[Callable[..., dict]] = None
    compute_heatmap: Optional[Callable[..., dict]] = None


@dataclass(frozen=True)
class EngineEntry:
    """Une inscription du registre : où trouver le `SolverEngine` (« module.chemin:NOM », chargé au
    premier usage seulement) et ce qu'il exige d'installé (`requires`, vérifié au démarrage sans
    rien charger)."""
    ref: str
    requires: tuple[str, ...] = field(default=())


class EngineUnavailableError(NotImplementedError):
    """Le moteur choisi ne traite pas ce domaine, ou n'est pas installé. Sous-classe de
    `NotImplementedError` (le type levé avant le registre unique) : les appelants existants qui
    l'attrapent continuent de le faire."""


# Registre unique des moteurs : {domaine: {moteur: inscription}}. Rempli par les moteurs
# eux-mêmes (`register_engine`, appelé à l'import de leur paquet), jamais par les points d'entrée.
_REGISTRY: dict[str, dict[str, EngineEntry]] = {}


def register_engine(domain: str, name: str, ref: str, *, requires: tuple[str, ...] = ()) -> None:
    """Inscrit le moteur `name` pour le domaine de calcul `domain` (audit d'architecture, MOD-3).

    Appelée par chaque moteur, pour chaque domaine qu'il sait traiter, depuis le `__init__.py` de
    son paquet (`solverforge_engine/`, `timefold_engine/`) : ajouter un moteur ou un domaine ne
    touche plus aux points d'entrée (`*_solver.py`). `ref` vaut « module.chemin:NOM » : rien n'est
    importé ici, le `SolverEngine` est chargé au premier `resolve_engine` qui le choisit — Timefold
    et sa JVM ne sont jamais chargés si on ne les choisit pas. `requires` : modules Python dont le
    moteur a besoin (ex. `timefold.solver`), cherchés sans être chargés par
    `assert_engine_available`. Réinscrire la même chose est sans effet ; inscrire une autre
    référence sous le même nom est une erreur de programmation."""
    if name not in ENGINE_NAMES:
        raise ValueError(f"Moteur inconnu : {name!r} (moteurs possibles : {', '.join(ENGINE_NAMES)}).")
    module_name, _, attr = ref.partition(":")
    if not module_name or not attr:
        raise ValueError(f"Référence de moteur invalide : {ref!r} (attendu « module.chemin:NOM »).")
    entry = EngineEntry(ref, tuple(requires))
    existing = _REGISTRY.setdefault(domain, {}).get(name)
    if existing is not None and existing != entry:
        raise ValueError(f"Moteur {name!r} déjà inscrit pour {domain} avec une autre référence ({existing.ref}).")
    _REGISTRY[domain][name] = entry


def registered_domains() -> list[str]:
    return sorted(_REGISTRY)


def registered_engines(domain: str) -> dict[str, EngineEntry]:
    return dict(_REGISTRY.get(domain, {}))


def _selected_engine(engine_name: Optional[str]) -> str:
    if engine_name is not None:
        return engine_name
    # Lu à chaque appel (et non figé à l'import) : les tests changent `solver_config.engine`.
    from backend.app.modules.timetable_solver.models.config import solver_config
    return solver_config.engine


def _entry(domain: str, name: str) -> EngineEntry:
    engines = _REGISTRY.get(domain)
    if not engines:
        raise EngineUnavailableError(f"Domaine de calcul inconnu : {domain}.")
    if name not in engines:
        raise EngineUnavailableError(
            f"Moteur '{name}' non disponible pour le domaine {domain} (moteurs inscrits : "
            f"{', '.join(sorted(engines))})."
        )
    return engines[name]


def resolve_engine(domain: str, engine_name: Optional[str] = None) -> SolverEngine:
    """Le `SolverEngine` du moteur configuré (`timetable_solver.engine`), ou de `engine_name`, pour
    `domain`. Charge son module au premier appel (chargement paresseux) ; erreur explicite si le
    moteur ne traite pas ce domaine ou n'est pas installé, plutôt qu'un KeyError brut."""
    name = _selected_engine(engine_name)
    entry = _entry(domain, name)
    module_name, _, attr = entry.ref.partition(":")
    try:
        module = importlib.import_module(module_name)
    except ImportError as exc:
        raise EngineUnavailableError(
            f"Moteur '{name}' indisponible dans cette installation ({exc}) — le paquet .deb et la "
            f"distribution Windows autonome n'embarquent que SolverForge (plan_migration_multi_"
            f"solver.md §3.3)."
        ) from exc
    return getattr(module, attr)


def missing_requirements(domain: str, engine_name: Optional[str] = None) -> list[str]:
    """Ce qui manque à l'installation pour que le moteur traite `domain` : son module, ou un module
    qu'il exige. Cherché par `importlib.util.find_spec`, SANS charger le moteur (ni la JVM)."""
    entry = _entry(domain, _selected_engine(engine_name))
    module_name = entry.ref.partition(":")[0]
    missing = []
    for required in (module_name, *entry.requires):
        try:
            found = importlib.util.find_spec(required) is not None
        except (ImportError, ValueError):
            found = False
        if not found:
            missing.append(required)
    return missing


def assert_engine_available(engine_name: Optional[str] = None) -> None:
    """Vérification au démarrage (hooks.on_startup, executor_service) : le moteur choisi est inscrit
    pour CHAQUE domaine de calcul, et installé. L'erreur apparaît au lancement du service, pas
    devant un utilisateur au premier calcul (audit d'architecture, MOD-3). Ne charge rien."""
    name = _selected_engine(engine_name)
    problems = []
    for domain in registered_domains():
        try:
            missing = missing_requirements(domain, name)
        except EngineUnavailableError as error:
            problems.append(str(error))
            continue
        if missing:
            problems.append(f"{domain} : {', '.join(missing)} introuvable(s)")
    if problems:
        hint = " Pour Timefold : ./install.sh --with-timefold." if name == "timefold" else ""
        raise EngineUnavailableError(
            f"Moteur de calcul '{name}' (timetable_solver.engine) indisponible : " + " ; ".join(problems) + "." + hint
        )
