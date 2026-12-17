"""Routes du module timetable_solver, incluses par l'application (voir core/modules/)."""
from fastapi import APIRouter

from backend.app.modules.timetable_solver import solver_routes, timetable_routes

router = APIRouter()
router.include_router(timetable_routes.router)
router.include_router(solver_routes.router)
