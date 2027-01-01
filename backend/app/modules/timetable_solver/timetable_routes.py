"""
Routes du calcul sous /api/solver, l'espace de noms du module (état, score, aide au placement,
arrêt) : `GET /status`, `GET /score`, `GET /courses/{course_id}/heatmap`, `POST /stop`. Elles
étaient sous /api/timetable jusqu'au 2026-12-30 (audit d'architecture MOD-4, décision n° 12 du
suivi) : /api/timetable reste au seul `timetable_base`. Aucune ne recouvre une route de
`solver_routes.py` : celles-ci ont deux segments après le préfixe (`/{kind}/problem`,
`/{kind}/claim`, `/{kind}/result`, `/lease/…`) ou un nom fixe (`/mode`) ; `{kind}` ne capture
donc jamais `status`, `score` ni `stop` (vérifié par `test_route_guard.py`).
"""
from datetime import timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.core import db_registry
from backend.app.core.access_control import require_model_access
from backend.app.core.database import get_db
from backend.app.core.errors import AppError, declare_error_code
from backend.app.core.i18n import N_, _
from backend.app.core.system_mode import sudo
from backend.app.modules.timetable_base.models.course import Course
from backend.app.modules.timetable_solver.models.executor import get_client

router = APIRouter(prefix="/api/solver")

# Arrêt d'un calcul réservé à son auteur et aux administrateurs de la base (audit SEP-1 point 8).
SOLVE_STOP_FORBIDDEN = declare_error_code(
    "SOLVE_STOP_FORBIDDEN", 403, N_("Seuls l'auteur du calcul et les administrateurs de la base peuvent l'arrêter."))


def _current_user(db: Session) -> Optional[str]:
    user_id = getattr(db, "skolastix_user_id", None)
    return str(user_id) if user_id is not None else None


def _as_utc_iso(value) -> Optional[str]:
    """Heure gardée en UTC dans la ligne du verrou (avec ou sans fuseau selon le moteur SQL), en
    ISO 8601 avec fuseau : l'interface l'affiche à l'heure locale."""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def _job_overview(db: Session, job: Optional[dict], client_job: bool, active: bool) -> dict:
    """
    Qui calcule, pour l'interface (audit d'architecture SEP-1 point 8) : le voile, la progression
    et « Arrêter » sont réservés à l'auteur du calcul ; les autres voient un bandeau. `mode` :
    `client` (dans le navigateur de l'auteur) ou `server`. `is_mine` : le calcul a été lancé par
    l'utilisateur courant. `lease_stale` / `silent_seconds` : calcul navigateur sans nouvelles (bail
    échu, pas encore repris). `can_stop` : calcul serveur, et l'utilisateur en est l'auteur ou
    membre du groupe « Admin » de la base (recours) ; un calcul navigateur ne s'arrête que depuis
    l'onglet qui calcule.
    """
    from backend.app.core.access_control import user_has_group
    from backend.app.core.exclusive_mode import lease_is_stale, user_display_name, utcnow

    if not active or job is None:
        return {"mode": None, "is_mine": False, "requested_by_name": None, "requested_at": None,
                "lease_stale": False, "silent_seconds": None, "can_stop": False}
    user = _current_user(db)
    mine = user is not None and job["requested_by"] == user
    silent = None
    if client_job and job["lease_renewed_at"] is not None:
        silent = max(0, round((utcnow() - job["lease_renewed_at"]).total_seconds()))
    return {
        "mode": "client" if client_job else "server",
        "is_mine": mine,
        "requested_by_name": user_display_name(db, job["requested_by"]),
        "requested_at": _as_utc_iso(job["requested_at"]),
        "lease_stale": client_job and lease_is_stale(job),
        "silent_seconds": silent,
        "can_stop": not client_job and (mine or user_has_group(db, "Admin")),
    }


@router.get("/status")
def get_status(db: Session = Depends(get_db)):
    # Calcul serveur : demandé à l'exécuteur (appel direct en `server_executor: in_web`, canal local
    # en `separate`) — l'état d'un calcul vit dans sa mémoire, jamais en base (architecture.md §9.J).
    # Calcul fait dans un navigateur (mode client) : lu en base, « en cours » sans progression (elle
    # reste dans l'onglet qui calcule). Lecture seule : un bail échu n'est jamais repris ici.
    from backend.app.core.exclusive_mode import CLIENT_KIND_PREFIX, JOB_RUNNING, read_job
    from backend.app.modules.timetable_solver.models.executor_channel import _status_from_base

    slug = db_registry.slug_for_session(db)
    job = read_job(db)
    client_job = bool(job and job["status"] == JOB_RUNNING and (job["kind"] or "").startswith(CLIENT_KIND_PREFIX))
    snapshot = _status_from_base(slug, db, job) if client_job else get_client().status(slug, db=db)
    active = snapshot.get("status") in ("SOLVING", "QUEUED")
    return {**snapshot, **_job_overview(db, job, client_job, active)}

from backend.app.modules.timetable_solver.models.course_placement_solver import (
    calculate_course_heatmap,
    explain_timetable_score,
)


@router.get("/score")
def get_score(school_id: Optional[int] = None, db: Session = Depends(get_db)):
    require_model_access(db, Course, "read")
    # Mode système délibéré : le score est un agrégat sur TOUS les cours, limite assumée et
    # documentée (architecture.md § 18.F) ; seul le résultat calculé (un dictionnaire) repart.
    with sudo(db) as sdb:
        return explain_timetable_score(sdb, school_id)

@router.get("/courses/{course_id}/heatmap")
def get_course_heatmap(course_id: int, school_id: Optional[int] = None, db: Session = Depends(get_db)):
    require_model_access(db, Course, "read")
    # Mode système délibéré : même limite assumée que le score (agrégat sur tous les cours).
    with sudo(db) as sdb:
        return calculate_course_heatmap(sdb, course_id, school_id)

@router.post("/stop")
def stop_solve(db: Session = Depends(get_db)):
    """Arrête le calcul serveur en cours (ou annule la demande en file). Réservé à son auteur et,
    en recours, aux membres du groupe « Admin » de la base : 403 `SOLVE_STOP_FORBIDDEN` à tout
    autre (audit d'architecture SEP-1 point 8). Un calcul fait dans le navigateur ne s'arrête que
    depuis l'onglet qui calcule : aucune route ne permet à un autre de le faire."""
    require_model_access(db, Course, "write")
    from backend.app.core.access_control import user_has_group
    from backend.app.core.exclusive_mode import (
        CLIENT_KIND_PREFIX,
        JOB_QUEUED,
        JOB_RUNNING,
        read_job,
        record_stop_request,
        user_display_name,
    )
    from backend.app.modules.timetable_solver.models.executor_channel import ExecutorUnavailableError
    job = read_job(db)
    if job is not None and job["status"] in (JOB_QUEUED, JOB_RUNNING):
        user = _current_user(db)
        author = user_display_name(db, job["requested_by"]) or _("un autre utilisateur")
        if (job["kind"] or "").startswith(CLIENT_KIND_PREFIX):
            raise AppError(_("Ce calcul tourne dans le navigateur de {name} : seul son onglet peut l'arrêter.", name=author),
                           code=SOLVE_STOP_FORBIDDEN)
        if not (user is not None and job["requested_by"] == user) and not user_has_group(db, "Admin"):
            raise AppError(_("Seuls l'auteur du calcul ({name}) et les administrateurs de la base peuvent l'arrêter.",
                             name=author), code=SOLVE_STOP_FORBIDDEN)
        # Nommé dans la notification de fin de calcul quand ce n'est pas l'auteur (executor.py).
        record_stop_request(db, user)
    try:
        get_client().stop(db_registry.slug_for_session(db), db=db)
    except ExecutorUnavailableError:
        raise HTTPException(status_code=503, detail=_(
            "Le service de calcul ne répond pas : le calcul en cours n'a pas pu être arrêté."))
    # Annule aussi bien une résolution encore en file d'attente qu'une résolution déjà en cours
    # (voir executor.py::SolveExecutor.stop) — message générique pour les deux cas. Vaut aussi pour
    # le pipeline /optimize (voir SolverState.stop_solving/is_stop_requested, plan salles §4, cas
    # limite documenté dans solver_orchestration.py::_run_job_phases). Exécuteur injoignable
    # (`separate`) : erreur explicite, jamais ce faux « annulée » (executor_channel.py).
    return {"status": "success", "message": _("Résolution annulée.")}
