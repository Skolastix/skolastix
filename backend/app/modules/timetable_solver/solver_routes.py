"""
Endpoints génériques pour le mode client (navigateur/WASM) de la Phase 5
(plan_migration_multi_solver.md §5.1-§5.3) — UN SEUL endpoint par sens, paramétré par domaine
(`kind`), plutôt qu'un par domaine : le comportement est dérivé des fonctions déjà exposées par
les adaptateurs SolverForge (`build_problem`/`write_back`, via les fonctions `*_to_json`/
`parse_*_solution` ci-dessous), jamais réécrit ici. Ajouter un domaine WASM-portable de plus =
une entrée dans les dicts `_PROBLEM_BUILDERS`/`_RESULT_HANDLERS`, pas un nouvel endpoint.

Ces endpoints sont TOUJOURS SolverForge, indépendamment de `solver_config.engine` (qui ne pilote
QUE le mode serveur, orthogonal à `SOLVER_EXECUTION_MODE`) : Timefold (JVM/JPype) ne peut
structurellement pas tourner dans un navigateur — WASM-en-navigateur n'a donc de sens qu'avec
SolverForge, rien à résoudre via `resolve_engine`/un registre ici.

Le pipeline "Optimiser" (`OPTIMIZE_COURSE_PLACEMENT`/`OPTIMIZE_CLASSROOM_ASSIGNMENT`, annexe point
22/28) EST branché ici : ce sont les 2 MÊMES domaines (COURSE_PLACEMENT/CLASSROOM_ASSIGNMENT —
`write_back`/`parse_*_solution` réutilisés tels quels, seule la politique de terminaison change),
chaînés via le champ `next` de la réponse `/result` plutôt qu'un 3ème jeu d'endpoints (voir
`_reset_classroom_requirements_to_groups`, réutilisée telle quelle depuis
`optimize_pipeline_solver.py` — même mutation intermédiaire que le chemin serveur).

**Mode exclusif avec bail** (audit d'architecture SEP-1, architecture.md §9.J) : le calcul fait dans
le navigateur prend le MÊME verrou que le calcul serveur, avant de lire le problème
(`POST /{kind}/claim`, après vérification de la version du moteur), et rend un identifiant de bail
présenté ensuite partout : `GET /{kind}/problem?lease=…`, `POST /lease/renew` (toutes les 60 s,
depuis le Worker du calcul), `POST /{kind}/result` (enregistrement et levée du verrou dans le même
commit), `POST /lease/release` (échec, abandon), `POST /lease/resume` (reprise après la fermeture
de l'onglet, nouvel identifiant de bail). La fermeture de la page marque le bail échu
(`POST /api/exclusive-mode/lease/stale`, route du socle, `navigator.sendBeacon`). Le contenu du
résultat n'est pas revérifié (décision du 2026-12-29, SEP-1 point 5).
"""
import logging
from typing import Any, Callable, Dict, List, Literal, Optional, Union

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.core.access_control import require_model_access
from backend.app.core.database import get_db
from backend.app.core.errors import AppError, declare_error_code
from backend.app.core.exclusive_mode import (
    CLIENT_KIND_PREFIX,
    LEASE_RENEW_SECONDS,
    LEASE_SECONDS,
    ExclusiveModeActiveError,
    claim_lease,
    lease_status,
    read_job,
    release_lease,
    renew_lease,
    resume_lease,
    settle_lease,
    user_display_name,
)
from backend.app.core.i18n import N_, _
from backend.app.core.system_mode import sudo
from backend.app.modules.timetable_base.models.course import Course
from backend.app.modules.timetable_solver.models.config import solver_config
from backend.app.modules.timetable_solver.models.optimize_pipeline_solver import _reset_classroom_requirements_to_groups
from backend.app.modules.timetable_solver.models.solverforge_engine.classroom_assignment_adapter import (
    SOLVERFORGE_CLASSROOM_ASSIGNMENT,
    classroom_assignment_problem_to_json,
    parse_classroom_assignment_solution,
)
from backend.app.modules.timetable_solver.models.solverforge_engine.course_placement_adapter import (
    SOLVERFORGE_COURSE_PLACEMENT,
    course_placement_problem_to_json,
    parse_course_placement_solution,
)

logger = logging.getLogger(__name__)

# Codes des refus du calcul dans le navigateur (audit d'architecture SEP-1, architecture.md § 9.K).
SOLVE_LEASE_LOST = declare_error_code(
    "SOLVE_LEASE_LOST", 409, N_("Le calcul a été interrompu : le verrou de la grille a été repris."))
SOLVE_LEASE_REQUIRED = declare_error_code(
    "SOLVE_LEASE_REQUIRED", 422, N_("Cette opération demande l'identifiant du bail du calcul."))
SOLVER_ENGINE_OUTDATED = declare_error_code(
    "SOLVER_ENGINE_OUTDATED", 409, N_("Une nouvelle version du moteur de calcul est disponible : rechargez la page."))
SOLVE_RESUME_FORBIDDEN = declare_error_code(
    "SOLVE_RESUME_FORBIDDEN", 403, N_("Seul l'auteur d'un calcul peut le reprendre."))

router = APIRouter(prefix="/api/solver")


# ---------------------------------------------------------------------------------------------
# Version du moteur et bail (audit d'architecture SEP-1, points 1 à 4)
# ---------------------------------------------------------------------------------------------

def server_engine_version() -> Optional[str]:
    """Version des règles du moteur du serveur (`klepsydrix_solver_core::RULES_VERSION`, exposée par
    la liaison Python) ; None si le module compilé est absent ou antérieur à cette version."""
    try:
        import klepsydrix_solver_py
    except ImportError:
        return None
    rules_version = getattr(klepsydrix_solver_py, "rules_version", None)
    return rules_version() if rules_version is not None else None


def _assert_same_engine(engine_version: Optional[str]) -> None:
    """Le navigateur calcule avec le MÊME cœur Rust que le serveur, compilé en WASM ; un onglet
    resté sur un ancien moteur (mise à jour du serveur, service worker) est refusé avant de
    calculer, et l'interface propose de recharger la page."""
    server_version = server_engine_version()
    if server_version is None:
        logger.warning("Version du moteur du serveur inconnue (klepsydrix_solver_py absent ou ancien) : "
                       "calcul dans le navigateur refusé. Recompiler le moteur (build_solverforge.sh).")
    if server_version is None or engine_version != server_version:
        raise AppError(_("Une nouvelle version du moteur de calcul est disponible : rechargez la page, puis relancez le "
                         "calcul."), code=SOLVER_ENGINE_OUTDATED)


def _lease_lost(db: Session, lease_id: str) -> AppError:
    """409 `SOLVE_LEASE_LOST` : le bail a été repris (une écriture ou un autre calcul pendant que
    l'onglet ne donnait plus de nouvelles), ou n'existe plus. Rien n'est écrit. Nomme celui qui l'a
    repris, et quand (`taken_at`, UTC), si c'est ce qui s'est passé."""
    job = read_job(db)
    taken_by = taken_at = None
    if job and job["last_lease_id"] == lease_id and job["last_lease_outcome"] == "interrupted":
        taken_by = user_display_name(db, job["last_lease_taken_by"])
        taken_at = job["last_lease_taken_at"]
    if taken_by:
        message = _("Le calcul a été interrompu : {name} a repris la main sur la grille pendant qu'il ne donnait plus "
                    "de nouvelles. Le résultat n'est pas enregistré.", name=taken_by)
    else:
        message = _("Le calcul a été interrompu : le verrou de la grille a été repris pendant qu'il ne donnait plus "
                    "de nouvelles. Le résultat n'est pas enregistré.")
    return AppError(message, code=SOLVE_LEASE_LOST, details={
        "taken_by_name": taken_by, "taken_at": taken_at.isoformat() + "Z" if taken_at is not None else None,
    })


def _requester(db: Session) -> Optional[str]:
    user_id = getattr(db, "skolastix_user_id", None)
    return str(user_id) if user_id is not None else None


class ClaimBody(BaseModel):
    # Version des règles du moteur WASM de l'onglet (`rules_version()` du module WASM).
    engine_version: str = Field(..., max_length=100)
    # Réglages du calcul (sélection, budget…), gardés dans la ligne du verrou pour information.
    params: Dict[str, Any] = Field(default_factory=dict)


class LeaseBody(BaseModel):
    lease_id: str = Field(..., max_length=36)


class ReleaseBody(LeaseBody):
    # `failed` (échec du calcul ou de l'envoi), `stopped` (abandon avant tout résultat),
    # `interrupted` (calcul interrompu par la fermeture de son onglet, que son auteur abandonne au
    # lieu de le reprendre).
    outcome: Literal["failed", "stopped", "interrupted"] = "failed"


class ResumeBody(LeaseBody):
    # Version des règles du moteur WASM de l'onglet qui reprend le calcul.
    engine_version: str = Field(..., max_length=100)


class SolverResultBody(BaseModel):
    """Résultat d'un calcul fait dans le navigateur (`POST /{kind}/result`, audit SEP-3 : corps typé,
    plus un `dict` libre). Voir `post_solver_result` pour le sens de chaque champ."""

    # `Schedule` résolu, JSON brut sérialisé par serde : opaque ici, lu par la fonction d'analyse
    # du moteur (`parse_*_solution`).
    schedule: Dict[str, Any]
    # Écho de `id_by_index` reçu avec le problème : jamais régénéré ici.
    id_by_index: List[int]
    # Facultatif dans le corps : son absence est refusée par `SOLVE_LEASE_REQUIRED`, pas par 422.
    lease_id: Optional[str] = Field(None, max_length=36)
    engine_version: Optional[str] = Field(None, max_length=100)
    # Rang du calcul sous ce bail (1, puis 2 pour la phase « salles » du pipeline « Optimiser »).
    step: Optional[int] = Field(None, ge=0)
    course_ids: Optional[List[int]] = None
    soft_freeze: bool = False
    replace_rooms_with_groups: bool = False
    keep_lease: bool = False
    cancelled: bool = False


# Calculs que le navigateur sait faire (`_PROBLEM_BUILDERS`, `_RESULT_HANDLERS`).
ClientSolveKind = Literal["COURSE_PLACEMENT", "CLASSROOM_ASSIGNMENT", "OPTIMIZE_COURSE_PLACEMENT", "OPTIMIZE_CLASSROOM_ASSIGNMENT"]


class SolverNext(BaseModel):
    """Calcul suivant d'un enchaînement (phase « salles » du pipeline « Optimiser »)."""

    kind: ClientSolveKind


class SolverResultResponse(BaseModel):
    status: Literal["success", "already_saved"]
    hard_score: Optional[int] = None
    medium_score: Optional[int] = None
    soft_score: Optional[int] = None
    next: Optional[SolverNext] = None


class SolverClaimResponse(BaseModel):
    lease_id: str
    lease_seconds: int
    renew_seconds: int


class SolverRenewResponse(BaseModel):
    status: Literal["renewed"]
    lease_seconds: int


class SolverResumedResponse(SolverClaimResponse):
    status: Literal["resumed"]
    kind: ClientSolveKind
    params: Dict[str, Any]


class SolverAlreadySavedResponse(BaseModel):
    status: Literal["already_saved"]


class SolverReleaseResponse(BaseModel):
    status: Literal["released", "gone"]


class SolverModeResponse(BaseModel):
    execution_mode: Literal["server", "client"]


class SolverProblemResponse(BaseModel):
    """Problème d'un calcul pour le moteur du navigateur : le `Schedule` (JSON brut de serde, transmis
    tel quel au Worker) et la correspondance index → identifiant à renvoyer avec le résultat."""

    schedule: Dict[str, Any]
    id_by_index: List[int]


@router.post("/{kind}/claim", response_model=SolverClaimResponse)
def claim_client_solve(kind: str, body: ClaimBody, db: Session = Depends(get_db)):
    """Prise du verrou par le navigateur, AVANT de lire le problème (SEP-1 point 1). 409
    `SOLVER_ENGINE_OUTDATED` si le moteur de l'onglet n'est pas celui du serveur, 423
    `SOLVE_IN_PROGRESS` si un calcul (serveur ou navigateur) est déjà demandé ou en cours. Un bail
    échu est repris au passage (expiration paresseuse)."""
    require_model_access(db, Course, "write")
    if kind not in _PROBLEM_BUILDERS:
        raise HTTPException(status_code=404, detail=_("Domaine solveur inconnu ou non WASM-portable : {kind!r}.", kind=kind))
    _assert_same_engine(body.engine_version)
    lease_id = claim_lease(db, kind, body.params, user=_requester(db))
    if lease_id is None:
        job = read_job(db)
        name = user_display_name(db, job["requested_by"]) if job else None
        message = (_("Un calcul lancé par {name} est déjà en cours sur cette base : réessayez quand il sera terminé.", name=name)
                   if name else _("Un calcul est déjà en cours sur cette base : réessayez quand il sera terminé."))
        raise ExclusiveModeActiveError(message)
    return {"lease_id": lease_id, "lease_seconds": LEASE_SECONDS, "renew_seconds": LEASE_RENEW_SECONDS}


@router.post("/lease/renew", response_model=SolverRenewResponse)
def renew_client_solve_lease(body: LeaseBody, db: Session = Depends(get_db)):
    """Renouvellement du bail (toutes les 60 s, depuis le Worker du calcul, entre deux paquets).
    409 `SOLVE_LEASE_LOST` s'il a été repris : l'onglet arrête aussitôt le calcul."""
    if not renew_lease(db, body.lease_id):
        raise _lease_lost(db, body.lease_id)
    return {"status": "renewed", "lease_seconds": LEASE_SECONDS}


@router.post("/lease/resume", response_model=Union[SolverResumedResponse, SolverAlreadySavedResponse])
def resume_client_solve(body: ResumeBody, db: Session = Depends(get_db)):
    """Reprise d'un calcul après la fermeture de son onglet (SEP-1 point 7) : le navigateur qui a
    gardé la sauvegarde du calcul (IndexedDB) présente l'ancien bail et la version de son moteur.

    - Bail toujours là (personne n'a écrit ni lancé de calcul entre-temps) et même moteur : il est
      remplacé par un NOUVEL identifiant (`resume_lease`, `UPDATE` conditionnel : de deux reprises
      simultanées, une seule réussit). Réponse `resumed`, avec le travail en cours (`kind`,
      `params`).
    - Résultat déjà enregistré sous ce bail (l'onglet s'est fermé juste après l'envoi) :
      `already_saved`.
    - Bail repris ou rendu : 409 `SOLVE_LEASE_LOST`, avec qui l'a repris et quand.
    - Calcul d'un autre utilisateur (navigateur partagé) : 403 `SOLVE_RESUME_FORBIDDEN`, rien ne change.
    - Autre version du moteur : le verrou est rendu (issue `interrupted`), puis 409
      `SOLVER_ENGINE_OUTDATED` : l'onglet propose de recharger la page et de relancer le calcul."""
    require_model_access(db, Course, "write")
    job = read_job(db)
    state = lease_status(db, body.lease_id, job)
    if state == "saved":
        return {"status": "already_saved"}
    if state != "current":
        raise _lease_lost(db, body.lease_id)
    assert job is not None  # « current » suppose la ligne du calcul (lease_status)
    if (job["requested_by"] or None) != _requester(db):
        raise AppError(_("Ce calcul a été lancé par un autre utilisateur : seul son auteur peut le reprendre."),
                       code=SOLVE_RESUME_FORBIDDEN)
    if body.engine_version != server_engine_version():
        release_lease(db, body.lease_id, outcome="interrupted")
        _assert_same_engine(body.engine_version)
    new_lease_id = resume_lease(db, body.lease_id)
    if new_lease_id is None:
        raise _lease_lost(db, body.lease_id)
    kind = job["kind"] or ""
    return {
        "status": "resumed", "lease_id": new_lease_id, "lease_seconds": LEASE_SECONDS, "renew_seconds": LEASE_RENEW_SECONDS,
        "kind": kind[len(CLIENT_KIND_PREFIX):] if kind.startswith(CLIENT_KIND_PREFIX) else kind,
        "params": job["params"] or {},
    }


@router.post("/lease/release", response_model=SolverReleaseResponse)
def release_client_solve_lease(body: ReleaseBody, db: Session = Depends(get_db)):
    """Rend le verrou sans résultat (échec, abandon). Sans effet si le bail n'est plus là."""
    released = release_lease(db, body.lease_id, outcome=body.outcome)
    return {"status": "released" if released else "gone"}


@router.get("/mode", response_model=SolverModeResponse)
def get_solver_mode():
    """Découverte du mode serveur/navigateur (§5.1) — le navigateur lit cette valeur avant toute
    action plutôt que de la coder en dur, pour qu'une granularité plus fine (par établissement...)
    n'exige plus tard qu'un changement serveur."""
    return {"execution_mode": solver_config.execution_mode}


def _assert_half_board_ready(db: Session) -> None:
    """Services de demi-pension non conformes à la grille : le calcul ne démarre pas (spec.md §0ter)."""
    from backend.app.modules.timetable_base.models.half_board import assert_half_board_services_conform
    try:
        assert_half_board_services_conform(db)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


def _course_placement_problem(
    db: Session, school_id: Optional[int], course_ids: Optional[List[int]] = None,
    max_no_progress_seconds: Optional[int] = None, soft_freeze: bool = False,
) -> dict:
    """`course_ids` : placement d'une sélection (même contrôle et mêmes réglages que l'assistant,
    wizards/course_placement.py) — arrêt « sans amélioration » et gel souple éventuel."""
    _assert_half_board_ready(db)
    unimproved = None
    if course_ids is not None:
        from backend.app.modules.timetable_solver.models.course_placement_common import movable_selected_course_ids
        from backend.app.modules.timetable_solver.wizards.course_placement import (
            check_selection_max_no_progress_seconds,
        )
        try:
            course_ids = movable_selected_course_ids(db, course_ids)
            unimproved = check_selection_max_no_progress_seconds(max_no_progress_seconds)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    soft_freeze = soft_freeze and course_ids is not None
    problem = SOLVERFORGE_COURSE_PLACEMENT.build_problem(db, school_id, course_ids=course_ids, soft_freeze=soft_freeze)
    schedule = course_placement_problem_to_json(
        problem,
        spent_limit_seconds=solver_config.course_placement_ceiling_seconds,
        # Gel souple : pas d'arrêt à la 1re solution faisable (même règle que le chemin serveur,
        # course_placement_solver.py::build_course_placement_phases).
        best_score_feasible=not soft_freeze,
        unimproved_spent_limit_seconds=unimproved,
    )
    return {"schedule": schedule, "id_by_index": problem.timeslot_id_by_index}


def _classroom_assignment_problem(db: Session, school_id: Optional[int], optimize_target: str) -> dict:
    problem = SOLVERFORGE_CLASSROOM_ASSIGNMENT.build_problem(db, school_id, optimize_target=optimize_target)
    schedule = classroom_assignment_problem_to_json(
        problem,
        spent_limit_seconds=solver_config.time_limit_seconds,
        best_score_feasible=False,
        unimproved_spent_limit_seconds=solver_config.unimproved_time_limit_seconds,
    )
    return {"schedule": schedule, "id_by_index": problem.classroom_id_by_index}


def _optimize_course_placement_problem(
    db: Session, school_id: Optional[int], max_compute_seconds: Optional[int], max_no_progress_seconds: Optional[int],
) -> dict:
    """Phase 4a du pipeline "Optimiser" (wizard_optimize_timetable.py) — MÊME domaine que
    COURSE_PLACEMENT, seule la politique de terminaison change : budget complet choisi par
    l'utilisateur (`max_compute_seconds`/`max_no_progress_seconds`, requis ici, PAS de valeur par
    défaut serveur) et `best_score_feasible=False` (voir optimize_pipeline_solver.py), là où
    COURSE_PLACEMENT seul s'arrête dès qu'une solution faisable existe."""
    if max_compute_seconds is None or max_no_progress_seconds is None:
        raise HTTPException(
            status_code=422,
            detail=_("OPTIMIZE_COURSE_PLACEMENT exige max_compute_seconds et max_no_progress_seconds en query params."),
        )
    _assert_half_board_ready(db)
    problem = SOLVERFORGE_COURSE_PLACEMENT.build_problem(db, school_id)
    schedule = course_placement_problem_to_json(
        problem,
        spent_limit_seconds=max_compute_seconds,
        best_score_feasible=False,
        unimproved_spent_limit_seconds=max_no_progress_seconds,
    )
    return {"schedule": schedule, "id_by_index": problem.timeslot_id_by_index}


# `id_by_index` : nom générique (ni "timeslot_id_by_index" ni "classroom_id_by_index") — le
# navigateur ne l'interprète jamais, il le reçoit ici et le renvoie tel quel à `/result` (voir
# plus bas). Chaque constructeur reçoit les 4 paramètres possibles, même ceux qu'il ignore
# (`optimize_target` n'a pas d'équivalent pour COURSE_PLACEMENT, `max_compute_seconds`/
# `max_no_progress_seconds` ne concernent que OPTIMIZE_COURSE_PLACEMENT — la phase salles du
# pipeline reste sur les valeurs par défaut serveur, voir wizard_optimize_timetable.py : ces 2
# réglages avancés n'y sont volontairement PAS exposés).
# `course_ids`/`soft_freeze` (placement d'une sélection, PlacementScope) : COURSE_PLACEMENT seul
# les lit, avec `max_no_progress_seconds` pour son arrêt « sans amélioration ».
_PROBLEM_BUILDERS: Dict[str, Callable[..., dict]] = {
    "COURSE_PLACEMENT": lambda db, school_id, optimize_target, max_compute_seconds, max_no_progress_seconds, course_ids, soft_freeze:
        _course_placement_problem(db, school_id, course_ids, max_no_progress_seconds, soft_freeze),
    "CLASSROOM_ASSIGNMENT": lambda db, school_id, optimize_target, max_compute_seconds, max_no_progress_seconds, course_ids, soft_freeze:
        _classroom_assignment_problem(db, school_id, optimize_target),
    "OPTIMIZE_COURSE_PLACEMENT": lambda db, school_id, optimize_target, max_compute_seconds, max_no_progress_seconds, course_ids, soft_freeze:
        _optimize_course_placement_problem(db, school_id, max_compute_seconds, max_no_progress_seconds),
    "OPTIMIZE_CLASSROOM_ASSIGNMENT": lambda db, school_id, optimize_target, max_compute_seconds, max_no_progress_seconds, course_ids, soft_freeze:
        _classroom_assignment_problem(db, school_id, "TEACHER"),
}


def _parse_course_ids(raw: Optional[str]) -> Optional[List[int]]:
    """`course_ids=4,9,12` (même forme compacte que le filtre `?ids=` de l'API générique) ; absent
    ou vide : pas de restriction."""
    if raw is None or not str(raw).strip():
        return None
    try:
        return [int(part) for part in str(raw).split(",") if part.strip()]
    except ValueError:
        raise HTTPException(status_code=422, detail=_("Liste de cours illisible : {raw!r}.", raw=raw))


@router.get("/{kind}/problem", response_model=SolverProblemResponse)
def get_solver_problem(
    kind: str, school_id: Optional[int] = None, optimize_target: str = "TEACHER",
    max_compute_seconds: Optional[int] = None, max_no_progress_seconds: Optional[int] = None,
    course_ids: Optional[str] = None, soft_freeze: bool = False,
    lease: Optional[str] = None, preview: bool = False,
    db: Session = Depends(get_db),
):
    """Le problème d'un calcul se lit sous bail (`lease`), verrou posé : personne ne peut modifier
    les données entre cette lecture et l'enregistrement du résultat. `preview=true` : lecture sans
    bail, pour l'aide au placement et le score calculés dans le navigateur (useLocalHeatmap.ts) —
    ils n'enregistrent rien.

    Lu en MODE SYSTÈME (architecture.md § 18.F, « Le problème du calcul »), comme le score et la
    carte de chaleur du serveur : filtré par les droits de l'utilisateur, le problème était partiel
    (élèves, enseignants ou contraintes illisibles pour lui), et le calcul, le score et l'aide au
    placement du navigateur différaient de ceux du serveur. Deux cas :
    - sous bail : le verrou n'a été accordé qu'à un droit d'écriture sans domaine sur les cours
      (`claim`), et le résultat est écrit sur tous les cours — exactement un calcul serveur, qui lit
      tout ;
    - en aperçu : seulement si le droit de lecture des cours n'a pas de domaine. Un lecteur
      restreint à une partie des cours garde le problème filtré (il ne reçoit pas les données
      brutes des cours qu'il ne voit pas : ce n'est pas un agrégat comme le score)."""
    require_model_access(db, Course, "read")
    builder = _PROBLEM_BUILDERS.get(kind)
    if builder is None:
        raise HTTPException(status_code=404, detail=_("Domaine solveur inconnu ou non WASM-portable : {kind!r}.", kind=kind))
    if lease:
        if lease_status(db, lease) != "current":
            raise _lease_lost(db, lease)
    elif not preview:
        raise AppError(_("Le problème d'un calcul se lit après la prise du verrou (identifiant de bail manquant)."),
                       code=SOLVE_LEASE_REQUIRED)
    args = (school_id, optimize_target, max_compute_seconds, max_no_progress_seconds, _parse_course_ids(course_ids), soft_freeze)
    if lease or _reads_all_courses(db):
        # Mode système délibéré (voir la docstring et architecture.md § 18.F) : calcul sous bail
        # (droit d'écriture total), ou lecteur de tous les cours.
        with sudo(db) as sdb:
            return builder(sdb, *args)
    return builder(db, *args)


def _reads_all_courses(db: Session) -> bool:
    """Le droit de lecture des cours de l'utilisateur est-il sans domaine ?"""
    from backend.app.core.access_control import access_domain_clause, current_user

    has_access, clause = access_domain_clause(db, Course, current_user(db), "read")
    return has_access and clause is None


# (write_back, parse_solution) par domaine — `write_back` est la fonction DÉJÀ mutualisée avec le
# chemin serveur (voir course_placement_common.py/classroom_assignment_common.py, §5.3 annexe
# point 22) : ce endpoint ne sait traduire QUE la forme JSON du `Schedule` résolu vers la forme
# commune, jamais l'écriture elle-même. OPTIMIZE_COURSE_PLACEMENT/OPTIMIZE_CLASSROOM_ASSIGNMENT
# réutilisent tels quels les handlers de leur domaine respectif : une politique de terminaison
# différente ne change rien à la FORME du `Schedule` résolu ni à son écriture.
_RESULT_HANDLERS: Dict[str, "tuple[Callable[..., Any], Callable[[dict, List[int]], Any]]"] = {
    "COURSE_PLACEMENT": (SOLVERFORGE_COURSE_PLACEMENT.write_back, parse_course_placement_solution),
    "CLASSROOM_ASSIGNMENT": (SOLVERFORGE_CLASSROOM_ASSIGNMENT.write_back, parse_classroom_assignment_solution),
    "OPTIMIZE_COURSE_PLACEMENT": (SOLVERFORGE_COURSE_PLACEMENT.write_back, parse_course_placement_solution),
    "OPTIMIZE_CLASSROOM_ASSIGNMENT": (SOLVERFORGE_CLASSROOM_ASSIGNMENT.write_back, parse_classroom_assignment_solution),
}


@router.post("/{kind}/result", response_model=SolverResultResponse, response_model_exclude_none=True)
def post_solver_result(
    kind: str, body: SolverResultBody, school_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    """Reçoit le `Schedule` résolu côté navigateur (`body.schedule`, JSON brut sérialisé par
    serde) et `body.id_by_index` (échos du même champ reçu depuis `GET .../problem` — JAMAIS
    régénéré ici : si la base a changé entre temps, seul CE solve est invalidé, pas un autre cours
    silencieusement). Persiste via la MÊME fonction `write_back` que le chemin serveur.

    Pour `OPTIMIZE_COURSE_PLACEMENT` avec `body.replace_rooms_with_groups` vrai (wizard
    wizard_optimize_timetable.py, même sémantique que `start_optimize_pipeline_async`) : applique
    la MÊME mutation intermédiaire que le chemin serveur
    (`_reset_classroom_requirements_to_groups`, voir optimize_pipeline_solver.py) puis annonce la
    phase suivante via `next` plutôt qu'un 3ème jeu d'endpoints — le navigateur enchaîne alors sur
    `GET/POST .../OPTIMIZE_CLASSROOM_ASSIGNMENT/...` de lui-même. Sans cette case cochée (ou pour
    OPTIMIZE_CLASSROOM_ASSIGNMENT lui-même), `next` est absent : le pipeline s'arrête là, comme
    côté serveur.

    Bail (SEP-1 point 4) : `lease_id` obligatoire ; `engine_version` comparée à celle du serveur ;
    `keep_lease` (passe souple d'un placement de sélection à suivre) ou `next` gardent le verrou
    pour le calcul suivant ; sinon il est levé, avec nouveau jeton, dans le commit du résultat.
    `cancelled` : arrêté par l'utilisateur (issue `stopped`, meilleur résultat enregistré). `step` :
    rang du calcul sous ce bail (1, puis 2) — un renvoi d'une étape déjà enregistrée reçoit
    « déjà enregistré », sans rien réécrire."""
    require_model_access(db, Course, "write")
    handlers = _RESULT_HANDLERS.get(kind)
    if handlers is None:
        raise HTTPException(status_code=404, detail=_("Domaine solveur inconnu ou non WASM-portable : {kind!r}.", kind=kind))
    write_back, parse_solution = handlers
    schedule, id_by_index = body.schedule, body.id_by_index
    lease_id = body.lease_id
    if not lease_id:
        raise AppError(_("Le résultat d'un calcul s'enregistre avec son identifiant de bail."), code=SOLVE_LEASE_REQUIRED)
    # Bail (SEP-1 point 4) : toujours à cet onglet, déjà enregistré (renvoi après une réponse
    # perdue), ou repris entre-temps — dans ce dernier cas, rien n'est écrit. Lu avant toute
    # écriture : `read_job` termine sa transaction.
    job = read_job(db)
    state = lease_status(db, lease_id, job)
    if state == "saved":
        return {"status": "already_saved"}
    if state != "current":
        raise _lease_lost(db, lease_id)
    assert job is not None  # « current » suppose la ligne du calcul (lease_status)
    # Étape d'un calcul en plusieurs temps (`step`, 1 puis 2) déjà enregistrée sous ce bail : un
    # renvoi (réponse perdue) n'est pas rejoué — la mutation « salles → groupes » du pipeline n'est
    # pas idempotente. La réponse d'alors est redonnée (`next`).
    step = body.step or 1
    params = dict(job["params"] or {})
    if step <= int(params.get("settled_step") or 0):
        return {"status": "already_saved", **({"next": params["settled_next"]} if params.get("settled_next") else {})}
    # Déploiement pendant le calcul : le résultat d'un ancien moteur n'est pas enregistré, et le
    # verrou est rendu tout de suite (l'onglet propose de recharger).
    if body.engine_version != server_engine_version():
        release_lease(db, lease_id, outcome="failed")
        _assert_same_engine(body.engine_version)
    solution = parse_solution(schedule, id_by_index)
    # Même fin que `_run_job_phases` : écriture sous la session qui tient le verrou, levée du
    # verrou et nouveau jeton dans LE MÊME commit que le résultat.
    db.info["bypass_exclusive_mode"] = True
    # `course_ids` : renvoyé par le navigateur avec le résultat, comme `id_by_index` — même
    # périmètre qu'au `GET .../problem`, filet de sécurité de `write_back` (PlacementScope).
    if body.course_ids is not None and kind == "COURSE_PLACEMENT":
        write_back(db, school_id, solution, course_ids=body.course_ids, soft_freeze=body.soft_freeze)
    else:
        write_back(db, school_id, solution)
    response = {"status": "success", "hard_score": solution.hard_score, "soft_score": solution.soft_score}
    # COURSE_PLACEMENT/OPTIMIZE_COURSE_PLACEMENT seuls portent `medium_score` (HardMediumSoftScore,
    # plan_migration_multi_solver.md, annexe "stabilité comme pur départage") — CLASSROOM_
    # ASSIGNMENT reste à 2 niveaux, `getattr` évite de lui supposer un attribut qu'il n'a pas.
    medium_score = getattr(solution, "medium_score", None)
    if medium_score is not None:
        response["medium_score"] = medium_score
    if kind == "OPTIMIZE_COURSE_PLACEMENT" and body.replace_rooms_with_groups:
        _reset_classroom_requirements_to_groups(db)
        response["next"] = {"kind": "OPTIMIZE_CLASSROOM_ASSIGNMENT"}
    # Un calcul suit (phase « salles » du pipeline « Optimiser », passe souple d'un placement de
    # sélection) : le même bail est gardé jusqu'au dernier calcul.
    keep_lease = "next" in response or body.keep_lease
    outcome = "stopped" if body.cancelled else "done"
    if keep_lease:
        params.update(settled_step=step, settled_next=response.get("next"))
    if not settle_lease(db, lease_id, final=not keep_lease, outcome=outcome, params=params if keep_lease else None):
        db.rollback()
        raise _lease_lost(db, lease_id)
    db.commit()
    return response
