import logging
import threading
import time

from backend.app.core import db_registry
from backend.app.core.database import DEFAULT_DB_NAME
from backend.app.core.exclusive_mode import enter_exclusive_mode, exit_exclusive_mode_and_rotate_token, clear_exclusive_mode
from backend.app.modules.timetable_solver.models.config import solver_config
from backend.app.modules.timetable_solver.models.engine_protocol import SolverEngine, TerminationPolicy

logger = logging.getLogger(__name__)

# Nom du moteur de résolution actif, toutes bases confondues — lu depuis solver_config.engine
# (instance.yaml, voir config.py) plutôt que codé en dur ici (ancien état, corrigé) : ce fichier
# reste 100% générique, il ne connaît ni domaine ni moteur (voir plan_migration_multi_solver.md
# §0, principe d'injection de dépendance). Chacun des 3 fichiers d'entrée (course_placement_
# solver.py, classroom_assignment_solver.py, optimize_pipeline_solver.py) lit cette constante et
# la résout dans SON PROPRE registre via resolve_engine(). Capturée une fois au chargement du
# module, même moment que `solver_config` lui-même — ni l'un ni l'autre ne change en cours de process.
SOLVER_ENGINE = solver_config.engine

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
        # solver.solve()) — voir le cas limite documenté dans _run_job.
        "kind", "pipeline_step", "pipeline_total_steps", "stop_requested",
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


# Sémaphore GLOBAL (toutes bases confondues), pas par base — voir architecture.md, "Concurrence des
# résolutions" : chaque résolution Timefold est mono-thread côté JVM et CPU-intensive tout le temps
# de son budget (le solveur s'arrête sur une durée, pas un nombre d'itérations — diluer le CPU
# entre trop de résolutions à la fois ne les fait pas durer plus longtemps, ça dégrade leur QUALITÉ
# dans le même budget de temps). Taille fixée une fois au démarrage du process, sur
# `solver_config.max_concurrent_solves`.
_SOLVE_SEMAPHORE = threading.Semaphore(solver_config.max_concurrent_solves)


class SolverState:
    """
    État du solveur, indexé par slug de base (voir architecture.md, multi-base) — un attribut de
    CLASSE partagé par tout le process bloquerait à tort une résolution sur la base B pendant
    qu'une résolution tourne sur la base A. `_states` reste néanmoins un dict en mémoire process
    (pas en base, contrairement à exclusive_mode_state) : limite connue si Klepsydrix tournait un
    jour en plusieurs process/instances en parallèle (load balancing) — acceptable tant qu'un seul
    process tourne par déploiement, l'hypothèse implicite de toute l'architecture actuelle du
    solveur (thread du même process, pas un worker séparé).

    `_queue_order`/`_cancel_requested` : suivi de la file d'attente (voir _SOLVE_SEMAPHORE), séparé
    de l'état par base ci-dessus — une file est par nature une notion transverse à toutes les
    bases, pas un état qui appartient à une seule d'entre elles.
    """
    _states: dict = {}
    _queue_lock = threading.Lock()
    _queue_order: list = []
    _cancel_requested: set = set()

    @classmethod
    def _for(cls, slug: str) -> _PerDbSolverState:
        if slug not in cls._states:
            cls._states[slug] = _PerDbSolverState()
        return cls._states[slug]

    @classmethod
    def enqueue(cls, slug: str, kind: str = None, pipeline_total_steps: int = 1):
        """
        Place `slug` en file d'attente — appelé à la fois par les fonctions `start_*_async` (tout
        de suite, dans le thread de la requête HTTP, pour que `/status` reflète l'état QUEUED sans
        attendre que le thread de résolution démarre réellement) et par `_run_job` elle-même
        (idempotent : `_queue_order` n'accumule jamais deux fois le même slug).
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
        with cls._queue_lock:
            cls._cancel_requested.discard(slug)
            if slug not in cls._queue_order:
                cls._queue_order.append(slug)

    @classmethod
    def dequeue(cls, slug: str):
        """Retire `slug` de la file — un emplacement vient d'être obtenu (ou la file d'attente a
        été annulée)."""
        with cls._queue_lock:
            if slug in cls._queue_order:
                cls._queue_order.remove(slug)
            cls._cancel_requested.discard(slug)

    @classmethod
    def request_cancel_queued(cls, slug: str) -> bool:
        """Demande l'annulation d'un job encore EN FILE (pas encore démarré) — voir stop_solving.
        Retourne False si `slug` n'est plus dans la file (déjà démarré, ou déjà terminé/annulé) :
        l'appelant doit alors essayer d'interrompre une résolution active à la place."""
        with cls._queue_lock:
            if slug in cls._queue_order:
                cls._cancel_requested.add(slug)
                return True
            return False

    @classmethod
    def is_cancel_requested(cls, slug: str) -> bool:
        with cls._queue_lock:
            return slug in cls._cancel_requested

    @classmethod
    def queue_snapshot(cls, slug: str):
        """Position 1-based dans la file (None si pas en file) et longueur totale de la file —
        pour l'affichage IHM (« en file d'attente, position X sur Y »)."""
        with cls._queue_lock:
            position = cls._queue_order.index(slug) + 1 if slug in cls._queue_order else None
            return position, len(cls._queue_order)

    @classmethod
    def set_solving(cls, slug: str, solver, time_limit_seconds=None, kind: str = None, pipeline_step: int = 1, pipeline_total_steps: int = None):
        """
        `solver` : le handle annulable remonté par `on_started` depuis `SolverEngine.run_solve`
        (voir engine_protocol.py) — pour Timefold, l'objet solveur natif lui-même (expose déjà
        `.terminate_early()`), pour un futur moteur, n'importe quel objet exposant cette même
        méthode. `pipeline_step`/`pipeline_total_steps` : identifie la phase courante d'un job à
        plusieurs étapes (voir _run_job) — ex. "1/2" puis "2/2" pour le pipeline d'optimisation. Ne
        PAS repasser par NOT_SOLVING entre deux phases d'un même job (voir _run_job) : ce
        changement de phase appelle set_solving() directement, jamais set_not_solving() entre les
        deux, pour éviter un flicker "pas de solve en cours" côté IHM entre les deux étapes.
        """
        state = cls._for(slug)
        with state.lock:
            state.active_solver = solver
            state.status = "SOLVING"
            state.progress = None
            state.last_progress_at = None
            state.started_at = time.monotonic()
            state.time_limit_seconds = time_limit_seconds
            if kind is not None:
                state.kind = kind
            state.pipeline_step = pipeline_step
            if pipeline_total_steps is not None:
                state.pipeline_total_steps = pipeline_total_steps

    @classmethod
    def set_solving_status(cls, slug: str):
        state = cls._for(slug)
        with state.lock:
            state.status = "SOLVING"

    @classmethod
    def set_not_solving(cls, slug: str):
        state = cls._for(slug)
        with state.lock:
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
    def stop_all(cls, timeout: float) -> bool:
        """Arrêt propre de TOUTES les résolutions serveur, toutes bases — exactement le bouton
        « Arrêter » de l'IHM (`stop_solving`) appliqué à chacune : un job en file est annulé, un job
        en cours est interrompu via `terminate_early()` et SA MEILLEURE SOLUTION EST ÉCRITE EN BASE
        par son propre thread (`_run_job`). Attend que ces écritures soient terminées (plus aucun
        job actif), au plus `timeout` secondes.

        Appelé à l'arrêt du process (`main.py::lifespan`, tout déploiement : serveur Linux via
        start_services.sh, lanceur desktop). Sans lui, les threads de résolution étant des threads
        daemon, un SIGTERM pendant un calcul le tuait net : meilleure solution perdue sans
        avertissement, seul le verrou du mode exclusif était nettoyé au démarrage suivant.

        Retourne False si des jobs tournent encore à l'expiration du délai — ils seront alors tués
        avec le process, comme avant."""
        jobs = cls.active_jobs()
        if not jobs:
            return True
        logger.warning("Arrêt du serveur : interruption propre de %d résolution(s) en cours (%s).",
                       len(jobs), ", ".join(f"{slug}:{kind}:{status}" for slug, status, kind in jobs))
        for slug, _, _ in jobs:
            cls.stop_solving(slug)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if not cls.active_jobs():
                logger.warning("Résolutions arrêtées, meilleures solutions enregistrées.")
                return True
            time.sleep(0.2)
        logger.error("Résolution(s) toujours active(s) après %ss : %s — interrompue(s) sans "
                     "enregistrement par l'arrêt du process.", timeout, cls.active_jobs())
        return False

    @classmethod
    def get_status(cls, slug: str):
        state = cls._for(slug)
        with state.lock:
            return state.status

    @classmethod
    def stop_solving(cls, slug: str):
        """
        Deux cas distincts, essayés dans cet ordre : `slug` encore EN FILE (pas encore démarré) →
        annulé sans jamais avoir lu la base ni bloqué l'écriture (voir _run_job) ;
        `slug` déjà EN COURS de résolution → interruption via terminate_early() sur le handle
        remonté par `on_started` (comportement inchangé, quel que soit le moteur — voir
        engine_protocol.py). Rien à faire si ni l'un ni l'autre (déjà terminé, ou fenêtre très
        étroite entre la sortie de file et l'enregistrement de active_solver — best-effort, comme
        le reste du suivi de progression, voir set_progress ci-dessous).

        `stop_requested` est positionné inconditionnellement (pas seulement dans le cas
        "résolution active") : un pipeline à 2 phases (_run_job) doit aussi pouvoir être interrompu
        PENDANT la mutation entre les deux phases, un moment où aucun solveur n'est actif pour
        que terminate_early() ait quoi que ce soit à intercepter (voir plan salles §4, cas limite).
        """
        state = cls._for(slug)
        with state.lock:
            state.stop_requested = True
        if cls.request_cancel_queued(slug):
            return
        with state.lock:
            if state.active_solver:
                try:
                    state.active_solver.terminate_early()
                except Exception:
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
    def get_snapshot(cls, slug: str):
        """
        Réponse complète pour /status : statut, dernier score connu, temps écoulé/limite, position
        dans la file — tout ce dont le frontend a besoin pour afficher une progression, sans jamais
        exposer l'état interne des entités de la solution (voir la mise en garde dans
        _run_job). `queue_position`/`queue_length` valent None/0 hors statut QUEUED.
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
        }


# ---------------------------------------------------------------------------------------------
# Orchestration générique des 3 points d'entrée (plan_migration_multi_solver.md §0/§4) —
# COURSE_PLACEMENT seul (/course-placement), CLASSROOM_ASSIGNMENT seul (/classroom-assignment), et
# le pipeline à 2 phases (/optimize). 100% générique moteur/domaine : ne reçoit qu'un `SolverEngine`
# et un `TerminationPolicy` déjà résolus par l'appelant (voir engine_protocol.py) — ce fichier
# n'importe jamais un module de moteur concret (ni timefold_engine, ni solverforge_engine).
# ---------------------------------------------------------------------------------------------

def _run_job(school_id, slug, kind, phases, db_session=None):
    """
    Point d'entrée générique pour un job à 1 ou 2 phases. `phases` : liste de 1 (solve simple) ou 2
    (pipeline /optimize) dicts {"kind", "engine", "policy", "mutation_before"?} — voir
    _run_solve_phase pour leur usage.
    """
    if db_session is not None:
        db = db_session
        slug = slug or db_registry.slug_for_engine(db.bind) or DEFAULT_DB_NAME
    else:
        slug = slug or DEFAULT_DB_NAME
        # MODE SYSTÈME assumé : la résolution tourne dans un THREAD de fond, détaché de la requête
        # qui l'a déclenchée (voir architecture.md §9.F) — il n'y a plus de session HTTP, donc plus
        # d'utilisateur courant. Le solveur doit de toute façon voir TOUS les cours pour produire un
        # emploi du temps cohérent : le restreindre aux droits du demandeur produirait une solution
        # fausse, pas une solution filtrée. L'autorisation a eu lieu en amont, sur la route.
        db = db_registry.sessionmaker_for(slug)()

    SolverState.enqueue(slug, kind=kind, pipeline_total_steps=len(phases))
    acquired = False
    try:
        while not acquired:
            acquired = _SOLVE_SEMAPHORE.acquire(timeout=0.5)
            if not acquired and SolverState.is_cancel_requested(slug):
                SolverState.dequeue(slug)
                SolverState.set_not_solving(slug)
                return None
        SolverState.dequeue(slug)
        SolverState.set_solving_status(slug)
        return _run_job_phases(db, db_session, school_id, slug, kind, phases)
    finally:
        if acquired:
            _SOLVE_SEMAPHORE.release()


def _run_job_phases(db, db_session, school_id, slug, kind, phases):
    """
    Exécute les 1 ou 2 phases du job l'une après l'autre, dans une seule fenêtre de mode exclusif
    (une seule entrée/sortie, pas une par phase — voir plan salles §4). Commits intermédiaires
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
    entered_exclusive = False
    try:
        enter_exclusive_mode(db, user="admin")
        entered_exclusive = True
        db.info["bypass_exclusive_mode"] = True

        total_steps = len(phases)
        last_solution = None
        for step_index, phase in enumerate(phases, start=1):
            if SolverState.is_stop_requested(slug):
                break

            mutation_before = phase.get("mutation_before")
            if mutation_before is not None:
                mutation_before(db)
                db.commit()
                if SolverState.is_stop_requested(slug):
                    break

            last_solution = _run_solve_phase(
                db, slug,
                phase_kind=phase["kind"],
                engine=phase["engine"],
                policy=phase["policy"],
                school_id=school_id,
                pipeline_step=step_index,
                pipeline_total_steps=total_steps,
            )
            db.commit()

        # exit_exclusive_mode_and_rotate_token ne commit pas elle-même : sa mise à jour part dans
        # LE MÊME commit que le résultat de la dernière phase exécutée — même raisonnement
        # d'atomicité que le write-back solveur en général (même schéma partout dans ce fichier).
        exit_exclusive_mode_and_rotate_token(db)
        db.commit()
        return last_solution

    except Exception as e:
        db.rollback()
        logger.error("Job thread error: %s", e)
        if entered_exclusive:
            try:
                clear_exclusive_mode(db)
            except Exception:
                db.rollback()
        raise e
    finally:
        if not db_session:
            db.close()
        SolverState.set_not_solving(slug)


def _run_solve_phase(db, slug, phase_kind, engine: SolverEngine, policy: TerminationPolicy,
                      school_id, pipeline_step, pipeline_total_steps):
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
    """
    problem = engine.build_problem(db, school_id)

    def _on_started(handle):
        SolverState.set_solving(slug, handle, kind=phase_kind, pipeline_step=pipeline_step, pipeline_total_steps=pipeline_total_steps)

    def _on_progress(*scores):
        SolverState.set_progress(slug, *scores)

    solution = engine.run_solve(problem, policy, _on_progress, _on_started)
    engine.write_back(db, school_id, solution)
    return solution
