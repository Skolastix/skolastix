"""
Routes du calcul sous /api/timetable (état, score, aide au placement, arrêt) — venues de
api/endpoints.py, mêmes adresses et mêmes noms de fonctions (donc même schéma publié).
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.modules.timetable_base.timetable_routes import _require_course_access
from backend.app.core import db_registry
from backend.app.core.database import get_db
from backend.app.core.system_mode import sudo
from backend.app.core.i18n import _
from backend.app.modules.timetable_solver.models.executor import get_client

router = APIRouter(prefix="/api/timetable")


@router.get("/status")
def get_status(db: Session = Depends(get_db)):
    # Demandé à l'exécuteur (appel direct en `server_executor: in_web`, canal local en `separate`) :
    # l'état d'un calcul vit dans sa mémoire, jamais en base (architecture.md §9.J).
    return get_client().status(db_registry.slug_for_session(db), db=db)

from backend.app.modules.timetable_solver.models.course_placement_solver import explain_timetable_score, calculate_course_heatmap

@router.get("/score")
def get_score(school_id: Optional[int] = None, db: Session = Depends(get_db)):
    _require_course_access(db, "read")
    # Mode système délibéré : le score est un agrégat sur TOUS les cours, limite assumée et
    # documentée (architecture.md § 18.F) ; seul le résultat calculé (un dictionnaire) repart.
    with sudo(db) as sdb:
        return explain_timetable_score(sdb, school_id)

@router.get("/courses/{course_id}/heatmap")
def get_course_heatmap(course_id: int, school_id: Optional[int] = None, db: Session = Depends(get_db)):
    _require_course_access(db, "read")
    # Mode système délibéré : même limite assumée que le score (agrégat sur tous les cours).
    with sudo(db) as sdb:
        return calculate_course_heatmap(sdb, course_id, school_id)

@router.post("/stop")
def stop_solve(db: Session = Depends(get_db)):
    _require_course_access(db, "write")
    from backend.app.modules.timetable_solver.models.executor_channel import ExecutorUnavailableError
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
    return {"status": "success", "message": "Résolution annulée."}
