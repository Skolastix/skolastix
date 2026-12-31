"""
Banc du lot 3 bis de specs/proposition_decomposition_cours.md (calcul par séance, D3) : mesures de
performance AVANT et APRÈS le changement des moteurs, sur une même base, pour vérifier qu'il ne
dégrade pas trop le placement. Mesuré, pour chaque moteur (SolverForge, Timefold) :

- « faisable » : placement automatique (arrêt à la première solution sans infraction aux règles
  strictes, plafond `--ceiling` s) — temps jusqu'à faisable, cours non placés ;
- « qualité » : budget fixe (`--budget` s) — score dur, score des objectifs, cours non placés ;

et, sur la base telle qu'elle est (placements d'origine) : le temps de la carte de chaleur d'un
cours (`compute_heatmap`, sur `--heatmap-courses` cours) et celui des statistiques de qualité
(`TimetableQualityLine.read`), puis la mémoire maximale du processus. Médianes sur `--runs` calculs.

Usage (base JETABLE — le banc remet les cours à « non placé » entre deux calculs) :

    SKOLASTIX_CONFIG=/chemin/instance-bench.yaml PYTHONPATH=. backend/.venv/bin/python \\
        -m backend.tools.bench_per_session_occupancy --label avant --json mesures-avant.json

`instance-bench.yaml` : une configuration d'instance dont `database.directory` pointe vers un
dossier où l'on a copié la base à mesurer (la démonstration, ou un jeu de
`bench_construction_order.py generate`). Les résultats vont dans `architecture.md` § 26.
"""
import argparse
import json
import resource
import statistics
import time

from sqlalchemy import text


def _engines() -> dict:
    from backend.app.modules.timetable_solver.models.solverforge_engine.course_placement_adapter import (
        SOLVERFORGE_COURSE_PLACEMENT,
    )
    engines = {"solverforge": SOLVERFORGE_COURSE_PLACEMENT}
    try:
        from backend.app.modules.timetable_solver.models.timefold_engine.course_placement_adapter import (
            TIMEFOLD_COURSE_PLACEMENT,
        )
        engines["timefold"] = TIMEFOLD_COURSE_PLACEMENT
    except Exception as exc:  # Timefold absent de l'environnement : on mesure SolverForge seul.
        print(f"Timefold indisponible : {exc}")
    return engines


def _unplace_all(db) -> None:
    db.execute(text("UPDATE courses SET timeslot_id = NULL, is_pinned = :false"), {"false": False})
    db.commit()


def _solve(db, engine, feasible_stop: bool, seconds: int) -> dict:
    from backend.app.modules.timetable_solver.models.engine_protocol import TerminationPolicy
    _unplace_all(db)
    problem = engine.build_problem(db, None)
    started = time.monotonic()
    first_feasible: list = []

    def on_progress(hard, *rest):
        if hard >= 0 and not first_feasible:
            first_feasible.append(time.monotonic() - started)

    policy = TerminationPolicy(spent_limit_seconds=seconds, best_score_feasible=feasible_stop)
    solution = engine.run_solve(problem, policy, on_progress, lambda handle: None)
    elapsed = time.monotonic() - started
    if hasattr(solution, "assignments"):  # SolverForge
        unplaced = sum(1 for timeslot, _ in solution.assignments.values() if timeslot is None)
        hard, medium = solution.hard_score, getattr(solution, "medium_score", None)
    else:  # Timefold : la solution est le problème planifié
        unplaced = sum(1 for course in solution.courses if course.timeslot is None)
        hard, medium = solution.score.hard_score, solution.score.medium_score
    return {"elapsed": round(elapsed, 2), "first_feasible": round(first_feasible[0], 2) if first_feasible else None,
            "hard": hard, "medium": medium, "unplaced": unplaced}


def _timed(fn, repeat: int) -> float:
    durations = []
    for _ in range(repeat):
        started = time.monotonic()
        fn()
        durations.append(time.monotonic() - started)
    return round(statistics.median(durations) * 1000, 1)


def measure(runs: int, ceiling: int, budget: int, heatmap_courses: int) -> dict:
    from backend.app.core.database import SessionLocal
    from backend.app.modules.timetable_base.models.course import Course
    from backend.app.modules.timetable_solver.models.course_placement_solver import calculate_course_heatmap
    from backend.app.modules.timetable_solver.models.timetable_quality import TimetableQualityLine

    db = SessionLocal()
    result: dict = {
        "courses": db.query(Course).filter(Course.parent_id.is_(None)).count(),
        "composed": db.query(Course).filter(Course.is_composed.is_(True)).count(),
    }
    # Sur la base telle qu'elle est (placements d'origine) : carte de chaleur et statistiques.
    ids = [c.id for c in db.query(Course).filter(Course.parent_id.is_(None)).order_by(Course.id).limit(heatmap_courses)]
    heat = [_timed(lambda cid=cid: calculate_course_heatmap(db, cid), 1) for cid in ids]
    result["heatmap_ms_median"] = round(statistics.median(heat), 1) if heat else None
    result["heatmap_ms_max"] = max(heat) if heat else None
    result["quality_ms"] = _timed(lambda: TimetableQualityLine.read(db), 3)
    for name, engine in _engines().items():
        result[name] = {
            "faisable": [_solve(db, engine, True, ceiling) for _ in range(runs)],
            "qualite": [_solve(db, engine, False, budget) for _ in range(runs)],
        }
    db.close()
    result["max_rss_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    return result


def summary(label: str, result: dict) -> str:
    lines = [f"### {label} — {result['courses']} cours de premier niveau, dont {result['composed']} composés",
             f"carte de chaleur : médiane {result['heatmap_ms_median']} ms, max {result['heatmap_ms_max']} ms ; "
             f"statistiques de qualité : {result['quality_ms']} ms ; mémoire max : {result['max_rss_mb']} Mo",
             "", "| Moteur | Faisable | Temps jusqu'à faisable (s) | Non placés (faisable) | Dur (qualité) | Objectifs (qualité) | Non placés (qualité) |",
             "|---|---|---|---|---|---|---|"]
    for name in ("solverforge", "timefold"):
        if name not in result:
            continue
        f, q = result[name]["faisable"], result[name]["qualite"]
        ok = [m for m in f if (m["hard"] or 0) >= 0]
        times = [m["first_feasible"] or m["elapsed"] for m in ok]
        med = lambda values: statistics.median(values) if values else "—"  # noqa: E731
        lines.append(f"| {name} | {len(ok)}/{len(f)} | {med(times)} | {med([m['unplaced'] for m in f])} | "
                     f"{med([m['hard'] for m in q])} | {med([m['medium'] for m in q])} | {med([m['unplaced'] for m in q])} |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--label", default="mesure")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--ceiling", type=int, default=30, help="plafond de la mesure « faisable », en secondes")
    parser.add_argument("--budget", type=int, default=15, help="budget de la mesure « qualité », en secondes")
    parser.add_argument("--heatmap-courses", type=int, default=20)
    parser.add_argument("--json", help="fichier où écrire les mesures détaillées")
    args = parser.parse_args()
    result = measure(args.runs, args.ceiling, args.budget, args.heatmap_courses)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=1)
    print(summary(args.label, result))


if __name__ == "__main__":
    main()
