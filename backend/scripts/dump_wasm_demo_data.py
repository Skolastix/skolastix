"""
Dumpe le jeu de données de démo réel (`timetable.db`, `init_demo.py`) en JSON, au format attendu
par le harnais de test runtime WASM (`klepsydrix_solver_wasm/demo/`, plan_migration_multi_solver.md
§2.3 point 1) — réutilise `course_placement_problem_to_json`/`classroom_assignment_problem_to_json`
(`solverforge_engine/*_adapter.py`, promues depuis CE script lors de la construction de l'endpoint
générique `GET /api/solver/{kind}/problem`, §5.2) : zéro logique de sérialisation dupliquée entre
ce script et l'endpoint réel.

N'écrit JAMAIS sur `timetable.db` (`db.rollback()` avant fermeture, pas de `db.commit()`) — lit
seulement.

Usage :
    backend/.venv/bin/python -m backend.scripts.dump_wasm_demo_data
"""
import json
from pathlib import Path

from backend.app.core.database import SessionLocal
from backend.app.solver.solverforge_engine.classroom_assignment_adapter import (
    SOLVERFORGE_CLASSROOM_ASSIGNMENT, classroom_assignment_problem_to_json,
)
from backend.app.solver.solverforge_engine.course_placement_adapter import (
    SOLVERFORGE_COURSE_PLACEMENT, course_placement_problem_to_json,
)

OUT_DIR = Path(__file__).resolve().parents[1] / "app/solver/solverforge_engine/rust/klepsydrix_solver_wasm/demo"


def main() -> None:
    db = SessionLocal()
    try:
        cp_problem = SOLVERFORGE_COURSE_PLACEMENT.build_problem(db, school_id=None)
        cp = course_placement_problem_to_json(
            cp_problem, spent_limit_seconds=20, best_score_feasible=True, unimproved_spent_limit_seconds=None,
        )
        ca_problem = SOLVERFORGE_CLASSROOM_ASSIGNMENT.build_problem(db, school_id=None)
        ca = classroom_assignment_problem_to_json(
            ca_problem, spent_limit_seconds=20, best_score_feasible=False, unimproved_spent_limit_seconds=10,
        )
    finally:
        db.rollback()
        db.close()

    (OUT_DIR / "course_placement_demo.json").write_text(json.dumps(cp))
    (OUT_DIR / "classroom_assignment_demo.json").write_text(json.dumps(ca))
    print(f"COURSE_PLACEMENT : {len(cp['courses'])} cours, {len(cp['timeslots'])} créneaux")
    print(f"CLASSROOM_ASSIGNMENT : {len(ca['assignments'])} affectations, {len(ca['classrooms'])} salles")


if __name__ == "__main__":
    main()
