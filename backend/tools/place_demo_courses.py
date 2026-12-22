"""
Places the courses of the default database (the demo one in practice) with the SolverForge engine,
then assigns rooms, and writes the result — without the web server.

Used by the "Publier une version" workflow (.github/workflows/release.yml) before taking the
documentation screenshots, so that the timetable grid shows placed courses rather than an empty
grid. Same building blocks as an automatic placement launched from the application
(solver_orchestration.py::_run_solve_phase): build the problem, solve, write back, commit, one phase
after the other. Writes to the database configured by instance.yaml (or SKOLASTIX_CONFIG): never run
it on a database whose timetable must be kept.

    backend/.venv/bin/python -m backend.tools.place_demo_courses [--placement-seconds 30] [--rooms-seconds 15]

Precondition: klepsydrix_solver_py built in release mode (install.sh does it), a debug build may
overflow its stack on a real solve.
"""
import argparse

from backend.app.core.database import SessionLocal
from backend.app.modules.timetable_solver.models.engine_protocol import TerminationPolicy
from backend.app.modules.timetable_solver.models.solverforge_engine.classroom_assignment_adapter import (
    SOLVERFORGE_CLASSROOM_ASSIGNMENT,
)
from backend.app.modules.timetable_solver.models.solverforge_engine.course_placement_adapter import (
    SOLVERFORGE_COURSE_PLACEMENT,
)


def _run_phase(label: str, engine, seconds: int) -> None:
    db = SessionLocal()
    try:
        problem = engine.build_problem(db, None)
        solution = engine.run_solve(
            problem,
            TerminationPolicy(spent_limit_seconds=seconds),
            lambda *scores: None,
            lambda handle: None,
        )
        engine.write_back(db, None, solution)
        db.commit()
        print(f"[place_demo_courses] {label} : terminé ({seconds} s au plus).")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0].strip())
    parser.add_argument("--placement-seconds", type=int, default=30)
    parser.add_argument("--rooms-seconds", type=int, default=15)
    args = parser.parse_args()
    _run_phase("placement des cours", SOLVERFORGE_COURSE_PLACEMENT, args.placement_seconds)
    _run_phase("attribution des salles", SOLVERFORGE_CLASSROOM_ASSIGNMENT, args.rooms_seconds)


if __name__ == "__main__":
    main()
