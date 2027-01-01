"""
Banc du lot 3 bis de specs/proposition_decomposition_cours.md (calcul par séance, D3) : mesures de
performance AVANT et APRÈS le changement des moteurs, sur une même base, pour vérifier qu'il ne
dégrade pas trop le placement. Pour chaque moteur (SolverForge, Timefold), deux scénarios :

- « existant » : le placement automatique tel que l'application le lance, au départ de la base
  telle qu'elle est (cours déjà placés comme solution de départ, cours non placés à placer), arrêt
  à la première solution sans infraction aux règles strictes ou au plafond `--ceiling` s — le
  plafond réel de l'application est de 300 s (`course_placement_ceiling_seconds`). Sauté si la base
  n'a aucun cours placé (il serait identique au suivant) ;
- « à partir de rien » : tous les cours retirés de la grille, même arrêt ;

et, si `--budget` > 0, « qualité » : à partir de rien, budget fixe de `--budget` s, sans arrêt à
la première solution faisable (score dur, score des objectifs, cours non placés).

Aussi, sur la base telle qu'elle est : le temps de la carte de chaleur d'un cours au serveur
(`compute_heatmap`, `--heatmap-courses` cours) et celui des statistiques de qualité
(`TimetableQualityLine.read`), puis la mémoire maximale du processus. Médianes sur `--runs` calculs.

**Machine au repos** : la charge (`os.getloadavg`, moyenne sur 1 min) est notée au départ et avant
chaque calcul ; au-delà d'un cœur occupé sur deux, le résultat le signale — des mesures prises
pendant que d'autres tâches lourdes tournent ne se comparent pas (2026-12-31 : une carte de chaleur
à 8,7 s au lieu de 1,3 s).

Usage (base JETABLE : le scénario « à partir de rien » vide la grille) :

    SKOLASTIX_CONFIG=/chemin/instance-bench.yaml PYTHONPATH=. backend/.venv/bin/python \\
        -m backend.tools.bench_per_session_occupancy --label avant --json mesures-avant.json

`instance-bench.yaml` : une configuration d'instance dont `database.directory` pointe vers un
dossier où l'on a copié la base à mesurer (la démonstration, ou un jeu de
`bench_construction_order.py generate`). Les résultats vont dans la proposition, puis
`architecture.md` § 26.
"""
import argparse
import json
import os
import resource
import statistics
import time

from sqlalchemy import text


def _load() -> float:
    return round(os.getloadavg()[0], 2)


def _busy(load: float) -> bool:
    return load > (os.cpu_count() or 1) / 2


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
    """Un calcul, sans rien écrire dans la base (pas de `write_back`) : la base reste telle qu'elle
    était, un scénario peut en suivre un autre."""
    from backend.app.modules.timetable_solver.models.engine_protocol import TerminationPolicy
    load = _load()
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
            "hard": hard, "medium": medium, "unplaced": unplaced, "load": load}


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
    top = db.query(Course).filter(Course.parent_id.is_(None))
    result: dict = {
        "cpus": os.cpu_count(), "load_start": _load(), "ceiling": ceiling, "budget": budget, "runs": runs,
        "courses": top.count(),
        "placed_at_start": top.filter(Course.timeslot_id.isnot(None)).count(),
        "composed": db.query(Course).filter(Course.is_composed.is_(True)).count(),
    }
    # Sur la base telle qu'elle est (placements d'origine) : carte de chaleur et statistiques.
    ids = [c.id for c in top.order_by(Course.id).limit(heatmap_courses)]
    heat = [_timed(lambda cid=cid: calculate_course_heatmap(db, cid), 1) for cid in ids]
    result["heatmap_ms_median"] = round(statistics.median(heat), 1) if heat else None
    result["heatmap_ms_max"] = max(heat) if heat else None
    result["quality_ms"] = _timed(lambda: TimetableQualityLine.read(db), 3)

    engines = _engines()
    scenarios: dict = {}
    if result["placed_at_start"]:
        scenarios["existant"] = {name: [_solve(db, engine, True, ceiling) for _ in range(runs)] for name, engine in engines.items()}
    _unplace_all(db)
    scenarios["à partir de rien"] = {name: [_solve(db, engine, True, ceiling) for _ in range(runs)] for name, engine in engines.items()}
    if budget > 0:
        scenarios["qualité"] = {name: [_solve(db, engine, False, budget) for _ in range(runs)] for name, engine in engines.items()}
    result["scenarios"] = scenarios
    db.close()
    result["load_end"] = _load()
    result["max_rss_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    return result


def summary(label: str, result: dict) -> str:
    med = lambda values: statistics.median(values) if values else "—"  # noqa: E731
    loads = [m["load"] for runs in result["scenarios"].values() for ms in runs.values() for m in ms]
    warning = " — **machine chargée pendant la mesure, résultat à refaire**" if any(_busy(x) for x in loads + [result["load_start"]]) else ""
    lines = [
        f"### {label} — {result['courses']} cours de premier niveau ({result['placed_at_start']} placés au départ), "
        f"dont {result['composed']} composés",
        f"charge au départ {result['load_start']}, max pendant les calculs {max(loads) if loads else '—'} "
        f"({result['cpus']} cœurs){warning}",
        f"carte de chaleur (serveur) : médiane {result['heatmap_ms_median']} ms, max {result['heatmap_ms_max']} ms ; "
        f"statistiques de qualité : {result['quality_ms']} ms ; mémoire max : {result['max_rss_mb']} Mo",
        "",
        "| Scénario | Moteur | Faisable | Temps jusqu'à faisable (s) | Durée du calcul (s) | Non placés à la fin | Dur | Objectifs |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for scenario, engines in result["scenarios"].items():
        for name, ms in engines.items():
            ok = [m for m in ms if (m["hard"] or 0) >= 0]
            lines.append(
                f"| {scenario} | {name} | {len(ok)}/{len(ms)} | {med([m['first_feasible'] for m in ok if m['first_feasible'] is not None])} | "
                f"{med([m['elapsed'] for m in ms])} | {med([m['unplaced'] for m in ms])} | {med([m['hard'] for m in ms])} | "
                f"{med([m['medium'] for m in ms])} |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--label", default="mesure")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--ceiling", type=int, default=300, help="plafond des scénarios « existant » et « à partir de rien », en secondes")
    parser.add_argument("--budget", type=int, default=0, help="budget du scénario « qualité », en secondes (0 : pas de scénario)")
    parser.add_argument("--heatmap-courses", type=int, default=20)
    parser.add_argument("--json", help="fichier où écrire les mesures détaillées")
    args = parser.parse_args()
    if _busy(_load()):
        print(f"Attention : machine chargée au départ (charge {_load()} pour {os.cpu_count()} cœurs).")
    result = measure(args.runs, args.ceiling, args.budget, args.heatmap_courses)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=1)
    print(summary(args.label, result))


if __name__ == "__main__":
    main()
