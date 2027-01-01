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

**Machine au repos** : pendant chaque mesure, le banc note le processeur pris par les AUTRES
programmes (temps processeur de toute la machine, `/proc/stat`, moins celui du banc, `os.times`, qui
compte tous ses fils : la JVM de Timefold et le moteur Rust tournent dans le même processus), en
cœurs occupés en moyenne, et le compare à celui mesuré au repos juste avant de commencer (un
économiseur d'écran animé prend déjà plus d'un tiers de cœur sur la machine de développement).
Un demi-cœur de plus qu'au repos, et le résultat le signale : des mesures prises
pendant que d'autres tâches lourdes tournent ne se comparent pas. La charge moyenne du système
(`getloadavg`) ne convient pas : elle compte les fils du banc lui-même, plusieurs pour Timefold.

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

_TICK = os.sysconf("SC_CLK_TCK")


def _cpu() -> tuple[float, float, float]:
    """(horloge, processeur occupé de toute la machine, processeur du banc), en secondes."""
    with open("/proc/stat", encoding="ascii") as handle:
        user, nice, system, _idle, _iowait, irq, softirq, steal = map(int, handle.readline().split()[1:9])
    own = os.times()
    return time.monotonic(), (user + nice + system + irq + softirq + steal) / _TICK, own.user + own.system


def _others(since: tuple[float, float, float]) -> float:
    """Cœurs occupés en moyenne par les autres programmes depuis `since`."""
    now = _cpu()
    elapsed = max(now[0] - since[0], 1e-6)
    return round(max((now[1] - since[1]) - (now[2] - since[2]), 0) / elapsed, 2)


BUSY = 0.5  # cœur de plus qu'au repos, pris par les autres programmes, au-delà duquel une mesure est à refaire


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
    except ImportError as exc:  # Timefold absent de l'environnement : on mesure SolverForge seul.
        print(f"Timefold indisponible : {exc}")
    return engines


def _unplace_all(db) -> None:
    db.execute(text("UPDATE courses SET timeslot_id = NULL, is_pinned = :false"), {"false": False})
    db.commit()


def _solve(db, engine, feasible_stop: bool, seconds: int) -> dict:
    """Un calcul, sans rien écrire dans la base (pas de `write_back`) : la base reste telle qu'elle
    était, un scénario peut en suivre un autre."""
    from backend.app.modules.timetable_solver.models.engine_protocol import TerminationPolicy
    since = _cpu()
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
            "hard": hard, "medium": medium, "unplaced": unplaced, "others": _others(since)}


def _timed(fn, repeat: int) -> float:
    durations = []
    for _ in range(repeat):
        started = time.monotonic()
        fn()
        durations.append(time.monotonic() - started)
    return round(statistics.median(durations) * 1000, 1)


def measure(runs: int, ceiling: int, budget: int, heatmap_courses: int, idle: float, only: str = "") -> dict:
    from backend.app.core.database import SessionLocal
    from backend.app.modules.timetable_base.models.course import Course
    from backend.app.modules.timetable_solver.models.course_placement_solver import calculate_course_heatmap
    from backend.app.modules.timetable_solver.models.timetable_quality import TimetableQualityLine

    db = SessionLocal()
    top = db.query(Course).filter(Course.parent_id.is_(None))
    result: dict = {
        "cpus": os.cpu_count(), "others_idle": idle, "ceiling": ceiling, "budget": budget, "runs": runs,
        "courses": top.count(),
        "placed_at_start": top.filter(Course.timeslot_id.isnot(None)).count(),
        "composed": db.query(Course).filter(Course.is_composed.is_(True)).count(),
    }
    # Sur la base telle qu'elle est (placements d'origine) : carte de chaleur et statistiques.
    since = _cpu()
    ids = [c.id for c in top.order_by(Course.id).limit(heatmap_courses)]
    heat = [_timed(lambda cid=cid: calculate_course_heatmap(db, cid), 1) for cid in ids]
    result["heatmap_ms_median"] = round(statistics.median(heat), 1) if heat else None
    result["heatmap_ms_max"] = max(heat) if heat else None
    result["quality_ms"] = _timed(lambda: TimetableQualityLine.read(db), 3)
    result["others_reads"] = _others(since)

    engines = {name: engine for name, engine in _engines().items() if not only or name in only.split(",")}
    scenarios: dict = {}
    if result["placed_at_start"]:
        scenarios["existant"] = {name: [_solve(db, engine, True, ceiling) for _ in range(runs)] for name, engine in engines.items()}
    _unplace_all(db)
    scenarios["à partir de rien"] = {name: [_solve(db, engine, True, ceiling) for _ in range(runs)] for name, engine in engines.items()}
    if budget > 0:
        scenarios["qualité"] = {name: [_solve(db, engine, False, budget) for _ in range(runs)] for name, engine in engines.items()}
    result["scenarios"] = scenarios
    db.close()
    result["max_rss_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    return result


def summary(label: str, result: dict) -> str:
    med = lambda values: statistics.median(values) if values else "—"  # noqa: E731
    others = [m["others"] for runs in result["scenarios"].values() for ms in runs.values() for m in ms] + [result["others_reads"]]
    warning = " — **machine occupée par d'autres programmes, résultat à refaire**" if max(others) > result["others_idle"] + BUSY else ""
    lines = [
        f"### {label} — {result['courses']} cours de premier niveau ({result['placed_at_start']} placés au départ), "
        f"dont {result['composed']} composés",
        f"autres programmes : {result['others_idle']} cœur au repos, au plus {max(others)} pendant une mesure "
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
    parser.add_argument("--engines", default="", help="moteurs à mesurer, séparés par des virgules (solverforge,timefold) ; tous par défaut")
    parser.add_argument("--json", help="fichier où écrire les mesures détaillées")
    args = parser.parse_args()
    since = _cpu()
    time.sleep(10)
    idle = _others(since)
    print(f"Au repos, les autres programmes occupent {idle} cœur.")
    result = measure(args.runs, args.ceiling, args.budget, args.heatmap_courses, idle, args.engines)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=1)
    print(summary(args.label, result))


if __name__ == "__main__":
    main()
