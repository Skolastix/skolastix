import logging
import threading
import time
from typing import Optional

from backend.app.core.exclusive_mode import clear_exclusive_mode, exit_exclusive_mode_and_rotate_token
from backend.app.modules.timetable_solver.models.config import solver_config
from backend.app.modules.timetable_solver.models.engine_protocol import SolverEngine, TerminationPolicy

logger = logging.getLogger(__name__)

# Le moteur de résolution actif (`solver_config.engine`) n'est plus lu ici : chaque point d'entrée
# le résout dans le registre unique des moteurs (engine_protocol.resolve_engine, audit
# d'architecture MOD-3). Ce fichier reste 100 % générique : il ne connaît ni domaine ni moteur.

# Mode d'exécution ("server"/"client") pour les actions portables en WASM (plan_migration_multi_
# solver.md §5.1) — lu depuis solver_config.execution_mode. Consommé par GET /api/solver/mode
# (solver_endpoints.py, §5.2/§5.3) et par le frontend réel (App.vue::solverRpcOverride).
SOLVER_EXECUTION_MODE = solver_config.execution_mode


class SolverConfigurationError(RuntimeError):
    """Configuration solveur refusée au démarrage — jamais rattrapée, le process ne doit pas
    servir (voir core/startup_checks.py::ConfigurationError pour le même principe, appliqué ici
    à la cohérence solveur plutôt qu'à l'authentification)."""


def assert_consistent_solver_configuration() -> None:
    """Appelée par main.py::lifespan, même esprit que core/startup_checks.assert_safe_
    configuration (un refus explicite au démarrage plutôt qu'une divergence silencieuse en cours
    de service). Lit `solver_config.engine`/`solver_config.execution_mode` directement (PAS
    les constantes module ci-dessus, figées une fois pour toutes à l'import) pour rester testable
    par mutation directe de `solver_config` (voir tests/test_solver_config.py).

    Les endpoints génériques `/api/solver/{kind}/problem`+`/result` (solver_endpoints.py) sont
    TOUJOURS SolverForge, quel que soit `engine` — Timefold (JVM/JPype) ne peut
    structurellement pas tourner en WASM, voir leur commentaire de module. Avec `engine:
    timefold` ET `execution_mode: client`, le mode client servirait quand même du
    SolverForge en douce pendant que le reste de l'application tourne sur Timefold — exactement
    le genre de divergence silencieuse qu'un refus de démarrer doit empêcher, plutôt qu'un
    comportement qui s'écarte sans avertissement de ce que l'admin croit avoir configuré."""
    if solver_config.execution_mode == "client" and solver_config.engine != "solverforge":
        raise SolverConfigurationError(
            f'timetable_solver.execution_mode="client" exige timetable_solver.engine="solverforge" '
            f'(configuré : "{solver_config.engine}") — il n\'existe aucun mode client pour Timefold '
            f'(JVM/JPype, structurellement incapable de tourner en WASM). Passez engine à '
            f'"solverforge", ou execution_mode à "server", dans la section timetable_solver '
            f'd\'instance.yaml (anciens noms : SOLVER_ENGINE, SOLVER_EXECUTION_MODE).'
        )
    # Puis le moteur choisi inscrit pour chaque domaine, et installé (Timefold : paquet `timefold`) —
    # vérifié sans rien charger (audit d'architecture, MOD-3).
    from backend.app.modules.timetable_solver.models.engine_protocol import (
        EngineUnavailableError,
        assert_engine_available,
    )
    try:
        assert_engine_available(solver_config.engine)
    except EngineUnavailableError as error:
        raise SolverConfigurationError(str(error)) from error
    # Instance de démonstration ouverte à tous (specs/architecture.md §27.I) : le calcul tourne dans
    # le navigateur du visiteur. En mode serveur, chaque visiteur occuperait le processeur de la
    # machine pendant toute la durée du calcul, et quelques-uns suffiraient à la saturer.
    from backend.app.core.config import settings
    if settings.demo_instance and solver_config.execution_mode != "client":
        raise SolverConfigurationError(
            f'demo_instance: true exige timetable_solver.execution_mode="client" (configuré : '
            f'"{solver_config.execution_mode}") : sur une instance de démonstration publique, le calcul '
            f'tourne dans le navigateur du visiteur, jamais sur le serveur.'
        )


class _PerDbSolverState:
    """État d'une résolution en cours (ou en file d'attente) pour UNE base — voir SolverState."""
    __slots__ = (
        "lock", "active_solver", "status", "progress", "last_progress_at", "started_at", "time_limit_seconds",
        # Voir plan salles §4 : `kind` distingue les 4 points d'entrée (COURSE_PLACEMENT,
        # CLASSROOM_ASSIGNMENT, OPTIMIZE_COURSE_PLACEMENT, OPTIMIZE_CLASSROOM_ASSIGNMENT) — un seul
        # job actif par base quel que soit son kind (pas de champ séparé par type). pipeline_step/
        # pipeline_total_steps : 1/1 pour un solve simple, 1 ou 2 sur 2 pour le pipeline
        # d'optimisation (endpoint /optimize). stop_requested : positionné par stop_solving(),
        # consulté par l'orchestrateur du pipeline ENTRE deux phases (pas seulement pendant
        # solver.solve()) — voir le cas limite documenté dans _run_job_phases.
        "kind", "pipeline_step", "pipeline_total_steps", "stop_requested",
        # Suivi d'un calcul (architecture.md § 26.N) : mesures de la phase (`initial_metrics`, la
        # première, `metrics`, la dernière), dernière amélioration, règle d'arrêt de la phase ;
        # pour tout le calcul, son début, ses phases, son échec éventuel, et son bilan (`report`),
        # qui survit au retour au repos jusqu'au calcul suivant.
        "initial_metrics", "metrics", "last_improvement_at", "stop_rule",
        "job_started_at", "job_phases", "failed", "report",
    )

    def __init__(self):
        self.lock = threading.Lock()
        self.active_solver = None
        self.status = "NOT_SOLVING"
        self.progress = None
        self.last_progress_at = None
        self.started_at = None
        self.time_limit_seconds = None
        self.kind = None
        self.pipeline_step = 1
        self.pipeline_total_steps = 1
        self.stop_requested = False
        self.initial_metrics = None
        self.metrics = None
        self.last_improvement_at = None
        self.stop_rule = None
        self.job_started_at = None
        self.job_phases = []
        self.failed = False
        self.report = None


class SolverState:
    """
    État des calculs serveur, indexé par slug de base (voir architecture.md, multi-base) — un
    attribut de CLASSE partagé par tout le process bloquerait à tort une résolution sur la base B
    pendant qu'une résolution tourne sur la base A.

    Vit dans le processus de l'EXÉCUTEUR (executor.py, architecture.md §9.J), le seul à faire tourner des calculs : c'est ce qui le rend juste même quand le site a
    plusieurs workers (`server_executor: separate`), qui le consultent par le canal local. Ce qui
    change pendant un calcul (score, temps écoulé, phase, poignée d'arrêt) n'est jamais écrit en
    base ; seuls les changements d'état y passent (core/exclusive_mode.py).

    `_queue_order` : la file d'attente de l'exécuteur, toutes bases confondues, dans l'ordre des
    demandes — séparée de l'état par base ci-dessus, une file étant par nature une notion
    transverse à toutes les bases.
    """
    _states: dict = {}
    _queue_lock = threading.Lock()
    _queue_order: list = []
    # Posé par stop_all : plus aucune demande en file ne démarre (l'exécuteur le consulte avant de
    # prendre une demande en charge) — sans quoi la place libérée par un calcul arrêté serait
    # aussitôt reprise par la demande suivante, pendant l'arrêt même. Levé au démarrage de
    # l'exécuteur.
    _dispatch_paused: bool = False

    @classmethod
    def _for(cls, slug: str) -> _PerDbSolverState:
        if slug not in cls._states:
            cls._states[slug] = _PerDbSolverState()
        return cls._states[slug]

    @classmethod
    def enqueue(cls, slug: str, kind: Optional[str] = None, pipeline_total_steps: int = 1):
        """
        Place `slug` en file d'attente — appelé par l'exécuteur dès qu'il apprend une demande
        (`wake`, ou reprise au démarrage). Idempotent : `_queue_order` n'accumule jamais deux fois
        le même slug.
        """
        state = cls._for(slug)
        with state.lock:
            state.status = "QUEUED"
            state.progress = None
            state.last_progress_at = None
            state.started_at = None
            state.time_limit_seconds = None
            state.kind = kind
            state.pipeline_step = 1
            state.pipeline_total_steps = pipeline_total_steps
            state.stop_requested = False
            state.initial_metrics = None
            state.metrics = None
            state.last_improvement_at = None
            state.stop_rule = None
            state.job_started_at = None
            state.job_phases = []
            state.failed = False
            state.report = None
        with cls._queue_lock:
            if slug not in cls._queue_order:
                cls._queue_order.append(slug)

    @classmethod
    def dequeue(cls, slug: str):
        """Retire `slug` de la file — un emplacement vient d'être obtenu (ou la demande a été
        annulée)."""
        with cls._queue_lock:
            if slug in cls._queue_order:
                cls._queue_order.remove(slug)

    @classmethod
    def queued_slugs(cls) -> list:
        """La file, dans l'ordre : la prochaine base à calculer en tête."""
        with cls._queue_lock:
            return list(cls._queue_order)

    @classmethod
    def queue_snapshot(cls, slug: str):
        """Position 1-based dans la file (None si pas en file) et longueur totale de la file —
        pour l'affichage IHM (« en file d'attente, position X sur Y »)."""
        with cls._queue_lock:
            position = cls._queue_order.index(slug) + 1 if slug in cls._queue_order else None
            return position, len(cls._queue_order)

    @classmethod
    def set_solving(cls, slug: str, solver, time_limit_seconds=None, kind: Optional[str] = None, pipeline_step: int = 1,
                    pipeline_total_steps: Optional[int] = None, stop_rule: Optional[dict] = None):
        """
        `solver` : le handle annulable remonté par `on_started` depuis `SolverEngine.run_solve`
        (voir engine_protocol.py) — pour Timefold, l'objet solveur natif lui-même (expose déjà
        `.terminate_early()`), pour un futur moteur, n'importe quel objet exposant cette même
        méthode. `pipeline_step`/`pipeline_total_steps` : identifie la phase courante d'un job à
        plusieurs étapes (voir _run_job_phases) — ex. "1/2" puis "2/2" pour le pipeline d'optimisation. Ne
        PAS repasser par NOT_SOLVING entre deux phases d'un même job (voir _run_job_phases) : ce
        changement de phase appelle set_solving() directement, jamais set_not_solving() entre les
        deux, pour éviter un flicker "pas de solve en cours" côté IHM entre les deux étapes.

        `stop_rule` : règle d'arrêt de la phase, pour l'affichage (`{"unimproved_seconds": …,
        "until_feasible": …}`, voir `_run_solve_phase`). La phase 1 ouvre un nouveau calcul (début,
        liste des phases, bilan précédent effacé) ; chaque phase y ajoute sa ligne.
        """
        state = cls._for(slug)
        with state.lock:
            now = time.monotonic()
            if pipeline_step == 1:
                state.job_started_at = now
                state.job_phases = []
                state.failed = False
                state.report = None
            state.job_phases.append({"kind": kind or state.kind, "initial_metrics": None, "metrics": None})
            state.initial_metrics = None
            state.metrics = None
            state.last_improvement_at = now
            state.stop_rule = stop_rule
            stop_already_requested = state.stop_requested
            state.active_solver = solver
            state.status = "SOLVING"
            state.progress = None
            state.last_progress_at = None
            state.started_at = now
            state.time_limit_seconds = time_limit_seconds
            if kind is not None:
                state.kind = kind
            state.pipeline_step = pipeline_step
            if pipeline_total_steps is not None:
                state.pipeline_total_steps = pipeline_total_steps
        # « Arrêter » cliqué pendant la préparation du calcul (aucune poignée encore) : appliqué dès
        # que la poignée existe, au lieu d'être perdu.
        if stop_already_requested and solver is not None:
            try:
                solver.terminate_early()
            except Exception:  # noqa: BLE001 — arrêt au mieux : le calcul a pu finir entre-temps
                pass

    @classmethod
    def set_solving_status(cls, slug: str):
        state = cls._for(slug)
        with state.lock:
            state.status = "SOLVING"

    @classmethod
    def set_not_solving(cls, slug: str):
        """Retour au repos. Si des phases ont tourné, leur bilan (`report`) est gardé pour l'onglet
        qui suivait le calcul : nature (celle de la 1re phase), issue (`done`, `stopped`,
        `failed`), durée totale, mesures de départ et de fin de chaque phase."""
        state = cls._for(slug)
        with state.lock:
            if state.job_phases:
                outcome = "failed" if state.failed else "stopped" if state.stop_requested else "done"
                elapsed = None if state.job_started_at is None else round(time.monotonic() - state.job_started_at, 1)
                state.report = {"kind": state.job_phases[0]["kind"], "outcome": outcome,
                                "elapsed_seconds": elapsed, "phases": state.job_phases}
            state.job_phases = []
            state.job_started_at = None
            state.failed = False
            state.initial_metrics = None
            state.metrics = None
            state.last_improvement_at = None
            state.stop_rule = None
            state.active_solver = None
            state.status = "NOT_SOLVING"
            state.progress = None
            state.last_progress_at = None
            state.started_at = None
            state.time_limit_seconds = None
            state.kind = None
            state.pipeline_step = 1
            state.pipeline_total_steps = 1
            state.stop_requested = False

    @classmethod
    def active_jobs(cls) -> list:
        """[(slug, status, kind)] de toutes les bases dont une résolution SERVEUR est en cours ou en
        file d'attente. Consommé par `stop_all` ci-dessous (arrêt du process, tout déploiement) et
        par le lanceur de la distribution Windows autonome (desktop/, plan_migration_multi_solver.md
        §3.3), qui demande en plus l'accord de l'utilisateur avant d'arrêter. Une résolution en mode
        client (WASM, navigateur) n'apparaît pas ici : elle n'a aucun état côté serveur."""
        jobs = []
        for slug, state in list(cls._states.items()):
            with state.lock:
                if state.status in ("SOLVING", "QUEUED"):
                    jobs.append((slug, state.status, state.kind))
        return jobs

    @classmethod
    def solving_jobs(cls) -> list:
        """Les seules résolutions EN COURS (pas celles en file) : [(slug, status, kind)]."""
        return [job for job in cls.active_jobs() if job[1] == "SOLVING"]

    @classmethod
    def stop_all(cls, timeout: float) -> bool:
        """Arrêt propre de toutes les résolutions serveur EN COURS, toutes bases — exactement le
        bouton « Arrêter » de l'IHM (`stop_solving`) appliqué à chacune : interrompue via
        `terminate_early()`, SA MEILLEURE SOLUTION EST ÉCRITE EN BASE par son propre calcul.
        Attend que ces écritures soient terminées, au plus `timeout` secondes.

        Les demandes encore EN FILE ne sont pas annulées : elles restent demandées en base
        (`job_status = queued`) et seront calculées au prochain démarrage de l'exécuteur
        (architecture.md §9.J). Plus aucune ne démarre à partir d'ici
        (`_dispatch_paused`).

        Appelé à l'arrêt de l'exécuteur (executor.py, tout déploiement) et par le lanceur de la
        version de bureau. Sans lui, un SIGTERM pendant un calcul le tuait net : meilleure solution
        perdue sans avertissement.

        Retourne False si des calculs tournent encore à l'expiration du délai — ils seront alors
        tués avec le process, comme avant."""
        cls._dispatch_paused = True
        jobs = cls.solving_jobs()
        if not jobs:
            return True
        logger.warning("Arrêt : interruption propre de %d résolution(s) en cours (%s).",
                       len(jobs), ", ".join(f"{slug}:{kind}" for slug, _, kind in jobs))
        for slug, _, _ in jobs:
            cls.stop_solving(slug)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if not cls.solving_jobs():
                logger.warning("Résolutions arrêtées, meilleures solutions enregistrées.")
                return True
            time.sleep(0.2)
        logger.error("Résolution(s) toujours active(s) après %ss : %s — interrompue(s) sans "
                     "enregistrement par l'arrêt du process.", timeout, cls.solving_jobs())
        return False

    @classmethod
    def get_status(cls, slug: str):
        state = cls._for(slug)
        with state.lock:
            return state.status

    @classmethod
    def stop_solving(cls, slug: str):
        """
        Interrompt la résolution EN COURS de `slug` via terminate_early() sur le handle remonté par
        `on_started` (quel que soit le moteur — voir engine_protocol.py ; en
        `server_calculations: process`, un handle de l'exécuteur qui transmet l'arrêt au processus
        de calcul). Une demande encore EN FILE est annulée par l'exécuteur lui-même, en base
        (executor.py::stop), jamais ici.

        `stop_requested` est positionné inconditionnellement (pas seulement quand un solveur est
        actif) : un pipeline à 2 phases doit aussi pouvoir être interrompu PENDANT la mutation entre
        les deux phases, un moment où aucun solveur n'est actif pour que terminate_early() ait quoi
        que ce soit à intercepter (voir plan salles §4, cas limite).
        """
        state = cls._for(slug)
        with state.lock:
            state.stop_requested = True
            if state.active_solver:
                try:
                    state.active_solver.terminate_early()
                except Exception:  # noqa: BLE001 — arrêt au mieux : le calcul a pu finir entre-temps
                    pass

    @classmethod
    def is_stop_requested(cls, slug: str) -> bool:
        state = cls._for(slug)
        with state.lock:
            return state.stop_requested

    @classmethod
    def set_progress(cls, slug: str, *scores: int):
        """
        Throttlé à 1 mise à jour/seconde : le listener de progression (voir chaque `run_solve`
        d'engine) peut être notifié plusieurs fois par seconde, surtout pendant la phase de
        construction — écrire à cette fréquence dans un état partagé verrouillé n'apporterait
        rien, le frontend ne pollant /status que toutes les 3s (App.vue::checkStatus). La toute
        première notification d'une résolution passe toujours immédiatement (pas d'attente
        initiale d'1s à vide).

        `*scores` plutôt que `hard_score, soft_score` fixes : COURSE_PLACEMENT est passé à un score
        à 3 niveaux (`HardMediumSoftScore`, plan_migration_multi_solver.md, annexe "stabilité comme
        pur départage") alors que CLASSROOM_ASSIGNMENT reste à 2 niveaux — cette méthode générique
        sert les deux domaines (voir `_run_solve_phase` ci-dessous, seul appelant). `scores` arrive
        déjà dans l'ordre hard/medium/soft (ou hard/soft pour 2 niveaux) depuis chaque `on_progress`
        d'engine — aucune réinterprétation positionnelle ici, juste le bon nombre de clés nommées.
        """
        now = time.monotonic()
        state = cls._for(slug)
        with state.lock:
            # Chaque notification est une nouvelle meilleure solution : la dernière amélioration
            # est notée avant le filtrage d'une mise à jour par seconde.
            state.last_improvement_at = now
            if state.last_progress_at is not None and now - state.last_progress_at < 1.0:
                return
            state.last_progress_at = now
            if len(scores) == 3:
                hard_score, medium_score, soft_score = scores
                state.progress = {"hard_score": hard_score, "medium_score": medium_score, "soft_score": soft_score}
            else:
                hard_score, soft_score = scores
                state.progress = {"hard_score": hard_score, "soft_score": soft_score}

    @classmethod
    def set_metrics(cls, slug: str, metrics: dict):
        """Mesures du suivi d'un calcul (architecture.md § 26.N), remises par le rappel `on_metrics`
        du moteur : la première de la phase est son état de départ."""
        state = cls._for(slug)
        with state.lock:
            if state.initial_metrics is None:
                state.initial_metrics = metrics
            state.metrics = metrics
            if state.job_phases:
                phase = state.job_phases[-1]
                if phase["initial_metrics"] is None:
                    phase["initial_metrics"] = metrics
                phase["metrics"] = metrics

    @classmethod
    def mark_failed(cls, slug: str):
        """Le calcul a échoué : son bilan le dira (`outcome: failed`)."""
        state = cls._for(slug)
        with state.lock:
            state.failed = True

    @classmethod
    def get_snapshot(cls, slug: str):
        """
        Réponse complète pour /status : statut, dernier score connu, temps écoulé/limite, position
        dans la file — tout ce dont le frontend a besoin pour afficher une progression, sans jamais
        exposer l'état interne des entités de la solution (voir la mise en garde dans
        _run_job_phases). `queue_position`/`queue_length` valent None/0 hors statut QUEUED.
        """
        state = cls._for(slug)
        with state.lock:
            elapsed = None if state.started_at is None else round(time.monotonic() - state.started_at, 1)
            status = state.status
            time_limit_seconds = state.time_limit_seconds
            progress = state.progress
            kind = state.kind
            pipeline_step = state.pipeline_step
            pipeline_total_steps = state.pipeline_total_steps
            tracking = {
                "metrics": state.metrics,
                "initial_metrics": state.initial_metrics,
                "seconds_since_improvement": None if state.last_improvement_at is None
                else round(time.monotonic() - state.last_improvement_at, 1),
                "stop_rule": state.stop_rule,
                "report": state.report,
            }
        queue_position, queue_length = cls.queue_snapshot(slug)
        return {
            "status": status,
            "progress": progress,
            "elapsed_seconds": elapsed,
            "time_limit_seconds": time_limit_seconds,
            "queue_position": queue_position,
            "queue_length": queue_length,
            "kind": kind,
            "pipeline_step": pipeline_step,
            "pipeline_total_steps": pipeline_total_steps,
            **tracking,
        }


# ---------------------------------------------------------------------------------------------
# Orchestration générique des 3 points d'entrée (plan_migration_multi_solver.md §0/§4) —
# COURSE_PLACEMENT seul (/course-placement), CLASSROOM_ASSIGNMENT seul (/classroom-assignment), et
# le pipeline à 2 phases (/optimize). 100% générique moteur/domaine : ne reçoit qu'un `SolverEngine`
# et un `TerminationPolicy` déjà résolus par l'appelant (voir engine_protocol.py) — ce fichier
# n'importe jamais un module de moteur concret (ni timefold_engine, ni solverforge_engine).
# ---------------------------------------------------------------------------------------------

def _run_job_phases(db, db_session, school_id, slug, kind, phases, state=None):
    """
    Exécute les 1 ou 2 phases du job l'une après l'autre, dans une seule fenêtre de mode exclusif
    (une seule entrée/sortie, pas une par phase — voir plan salles §4). Le verrou est DÉJÀ posé
    quand on arrive ici : par la prise en charge de la demande (core/exclusive_mode.py::claim_job,
    appelée par l'exécuteur), dans le même `UPDATE` que le passage « en cours ».

    `state` : où ranger la progression — `SolverState` (défaut, calcul dans le processus de
    l'exécuteur), ou son relais dans un processus de calcul (`server_calculations: process`,
    executor.py), qui la renvoie à l'exécuteur par son tube. Commits intermédiaires
    après chaque phase et après chaque mutation, pour la résilience (le mode exclusif reste actif
    en base tout du long, ces commits ne rouvrent l'écriture à personne d'autre que cette
    session).

    Cas limite documenté au plan §4 : arrêt demandé PENDANT la mutation intermédiaire d'un
    pipeline à 2 phases (le remplacement salle précise -> groupe, entre 4a et 4b) — ce n'est pas
    un solve, `terminate_early()` n'a donc rien à intercepter à ce moment. `SolverState.
    is_stop_requested` est donc consulté explicitement à DEUX points par phase, pas seulement
    pendant `engine.run_solve()` : juste avant la mutation elle-même, et juste avant de lancer la
    phase suivante — sans quoi un stop pendant la mutation laisserait les salles remises à l'état
    "groupe" sans jamais être réattribuées.
    """
    state = state or SolverState
    try:
        db.info["bypass_exclusive_mode"] = True

        total_steps = len(phases)
        last_solution = None
        for step_index, phase in enumerate(phases, start=1):
            if state.is_stop_requested(slug):
                break

            # Phase conditionnelle (`run_if(db)`, ex. la passe souple du placement d'une sélection,
            # utile seulement si la passe stricte a laissé des cours sélectionnés non placés).
            run_if = phase.get("run_if")
            if run_if is not None and not run_if(db):
                continue

            mutation_before = phase.get("mutation_before")
            if mutation_before is not None:
                mutation_before(db)
                db.commit()
                if state.is_stop_requested(slug):
                    break

            last_solution = _run_solve_phase(
                db, slug,
                phase_kind=phase["kind"],
                engine=phase["engine"],
                policy=phase["policy"],
                school_id=school_id,
                scope=phase.get("scope"),
                pipeline_step=step_index,
                pipeline_total_steps=total_steps,
                state=state,
            )
            db.commit()

        # exit_exclusive_mode_and_rotate_token ne commit pas elle-même : sa mise à jour part dans
        # LE MÊME commit que le résultat de la dernière phase exécutée — même raisonnement
        # d'atomicité que le write-back solveur en général (même schéma partout dans ce fichier).
        # `job_outcome` (stopped/done) part dans ce même commit, avec le retour au repos.
        exit_exclusive_mode_and_rotate_token(db, outcome="stopped" if state.is_stop_requested(slug) else "done")
        db.commit()
        return last_solution

    except Exception as e:
        db.rollback()
        logger.error("Job thread error: %s", e)
        state.mark_failed(slug)
        try:
            clear_exclusive_mode(db, outcome="failed")
        except Exception:  # noqa: BLE001 — nettoyage après échec : l'erreur d'origine est re-levée juste après
            db.rollback()
        raise e
    finally:
        if not db_session:
            db.close()
        state.set_not_solving(slug)


def _run_solve_phase(db, slug, phase_kind, engine: SolverEngine, policy: TerminationPolicy,
                      school_id, pipeline_step, pipeline_total_steps, state=None, scope=None):
    """
    Une phase = construire le problème (`engine.build_problem`), lancer `engine.run_solve` avec le
    `TerminationPolicy` de CETTE phase, écrire le résultat en base (`engine.write_back` ne commit
    pas — _run_job_phases s'en charge après chaque phase).

    `on_started` est appelé par `run_solve` dès qu'un handle annulable existe (avant que l'appel ne
    bloque) — c'est le seul moyen de faire remonter ce handle à `SolverState.set_solving` pendant
    que la résolution tourne encore, `run_solve` étant par ailleurs un appel bloquant unique (voir
    engine_protocol.py). `set_solving()` est appelé directement (jamais `set_not_solving()` entre
    deux phases, voir SolverState.set_solving) pour que le passage 1/2 -> 2/2 n'affiche jamais de
    "pas de solve en cours" côté IHM.

    `scope` : paramètres de périmètre propres au domaine, passés tels quels (en mots-clés) à
    `build_problem` et `write_back` — ex. `{"course_ids": [...]}` pour placer une sélection de
    cours (course_placement_solver.py). Absent : appel inchangé, ce fichier ne connaît aucun domaine.
    """
    state = state or SolverState
    scope = scope or {}
    problem = engine.build_problem(db, school_id, **scope)

    def _on_started(handle):
        state.set_solving(
            slug, handle, time_limit_seconds=policy.spent_limit_seconds, kind=phase_kind,
            pipeline_step=pipeline_step, pipeline_total_steps=pipeline_total_steps,
            stop_rule={"unimproved_seconds": policy.unimproved_spent_limit_seconds,
                       "until_feasible": policy.best_score_feasible},
        )

    def _on_progress(*scores):
        state.set_progress(slug, *scores)

    def _on_metrics(metrics):
        state.set_metrics(slug, metrics)

    solution = engine.run_solve(problem, policy, _on_progress, _on_started, on_metrics=_on_metrics)
    engine.write_back(db, school_id, solution, **scope)
    return solution
