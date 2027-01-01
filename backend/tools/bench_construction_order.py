"""
Banc de mesure du lot 3 (roadmap.md) : l'ordre de construction « les cours les plus contraints
d'abord » (course_placement_common.py::order_courses_for_construction) accélère-t-il le placement
automatique ? Compare, sur des jeux d'essai serrés générés, le placement complet SANS tri (ordre de
la base) et AVEC tri, sur le moteur SolverForge, par le même chemin que la production (lecture de
la base, adaptateur, résolution).

Deux mesures par jeu et par variante :
- « faisable » : la politique du placement automatique (arrêt à la première solution sans
  infraction aux règles strictes, plafond `--ceiling` secondes) — temps, et succès ou non ;
- « qualité » : budget fixe (`--budget` secondes, pas d'arrêt à la première solution faisable) —
  score dur et score des objectifs atteints.

Usage (base dédiée, jamais la base de développement) :

    SKOLASTIX_CONFIG=/chemin/instance-bench.yaml PYTHONPATH=. backend/.venv/bin/python \\
        -m backend.tools.bench_construction_order generate --size moyen --seed 1
    SKOLASTIX_CONFIG=... PYTHONPATH=. backend/.venv/bin/python -m backend.tools.bench_construction_order run

`instance-bench.yaml` : une configuration d'instance dont `database.directory` pointe vers un
dossier jetable. `generate` y (ré)écrit la base `timetable` ; `run` remet tous les cours à
« non placé » avant chaque mesure et ne garde aucun résultat en base.
"""
import argparse
import json
import random
import statistics
import time

from sqlalchemy import text

# Jeux d'essai : nombre de classes. Chaque classe reçoit le même volume hebdomadaire (27 h sur
# 40 h ouvertes : lundi, mardi, jeudi, vendredi 8 h-17 h, mercredi 8 h-12 h), avec des cours de 1 h
# et de 2 h ; chaque enseignant (18 h au plus) a une ou deux demi-journées d'indisponibilité, au
# hasard. À 31 h par classe, aucune des deux variantes ne trouvait de solution faisable en 30 s sur
# le petit jeu : trop serré pour mesurer un « temps jusqu'à faisable ».
SIZES = {"petit": 6, "moyen": 12, "gros": 24}
# (matière, [durées des cours hebdomadaires d'une classe, en minutes]) — 27 h par classe.
CURRICULUM = [
    ("FR", [120, 60, 60, 60]), ("MATH", [120, 60, 60]), ("HG", [60, 60, 60]), ("LV1", [60, 60, 60]),
    ("LV2", [60, 60]), ("SVT", [120]), ("PC", [120]), ("TECH", [120]), ("EPS", [120, 60]),
    ("ART", [60]),
]
TEACHER_LOAD_MINUTES = 18 * 60


def _grid(db):
    from backend.app.modules.timetable_base.models.timeslot import Timeslot
    db.execute(text("UPDATE system_settings SET value='30' WHERE key='STANDARD_TIMESLOT_DURATION'"))
    db.execute(text("UPDATE grid_day_settings SET hour_day_start_minutes_after_midnight=480, hour_day_end_minutes_after_midnight=1020 WHERE day_of_week IN (1, 2, 4, 5)"))
    db.execute(text("UPDATE grid_day_settings SET hour_day_start_minutes_after_midnight=480, hour_day_end_minutes_after_midnight=720 WHERE day_of_week = 3"))
    db.execute(text("UPDATE grid_day_settings SET hour_day_start_minutes_after_midnight=NULL, hour_day_end_minutes_after_midnight=NULL WHERE day_of_week IN (6, 7)"))
    db.commit()
    Timeslot.reconcile_all_days(db)
    db.commit()


def generate(size: str, seed: int) -> dict:
    # La base d'abord (schéma, référentiels, grille par défaut) : init_prod_data importe les
    # modèles dans le bon ordre, comme backend/app/demo/init_demo.py.
    from backend.app.core.init_db import init_prod_data
    init_prod_data()
    from backend.app.core.database import SessionLocal
    from backend.app.modules.base_school.models.discipline import Discipline
    from backend.app.modules.base_school.models.division import Division
    from backend.app.modules.base_school.models.school import School
    from backend.app.modules.base_school.models.subject import Subject
    from backend.app.modules.base_school.models.teacher import Teacher
    from backend.app.modules.timetable_base.models.course import Course
    from backend.app.modules.timetable_base.models.preference import ResourcePreference
    from backend.app.modules.timetable_base.models.timeslot import Timeslot

    rng = random.Random(seed)
    db = SessionLocal()
    _grid(db)
    school = School.create(db, {"uai": "0999999Z", "name": f"Collège banc {size} {seed}"})
    discipline = Discipline.create(db, {"code": "GEN", "name": "Général"})
    divisions = [Division.create(db, {"code": f"C{i:02d}", "name": f"C{i:02d}", "student_count": 25, "school_id": school.id})
                 for i in range(SIZES[size])]
    slots = db.query(Timeslot).all()
    half_days = sorted({(s.day_of_week, s.minutes_from_midnight < 720) for s in slots})
    courses = 0
    for code, durations in CURRICULUM:
        subject = Subject.create(db, {"code": code, "code_nomenclature": f"N_{code}", "short_name": code, "name": code,
                                      "discipline_id": discipline.id})
        teachers, load = [], []
        for division in divisions:
            needed = sum(durations)
            if not teachers or load[-1] + needed > TEACHER_LOAD_MINUTES:
                number = len(teachers) + 1
                teacher = Teacher.create(db, {"code": f"{code}{number}", "first_name": code, "last_name": str(number), "school_id": school.id})
                teachers.append(teacher)
                load.append(0)
                for day, morning in rng.sample(half_days, rng.choice([1, 1, 2])):
                    for slot in slots:
                        if slot.day_of_week == day and (slot.minutes_from_midnight < 720) == morning:
                            ResourcePreference.create(db, {"resource_type": "Teacher", "resource_id": teacher.id, "timeslot_id": slot.id,
                                                           "preference_level": "Unsuited", "week_type": "W"})
            load[-1] += needed
            for duration in durations:
                Course.create(db, {"subject_id": subject.id, "school_id": school.id, "duration_minutes": duration,
                                   "teacher_ids": [teachers[-1].id], "division_ids": [division.id], "week_type": "W"})
                courses += 1
    db.commit()
    summary = {"size": size, "seed": seed, "divisions": len(divisions), "courses": courses,
               "teachers": db.query(Teacher).count(), "timeslots": len(slots)}
    db.close()
    return summary


def _solve(db, ordered: bool, best_score_feasible: bool, seconds: int) -> dict:
    from backend.app.modules.timetable_solver.models import course_placement_common
    from backend.app.modules.timetable_solver.models.engine_protocol import TerminationPolicy
    from backend.app.modules.timetable_solver.models.solverforge_engine.course_placement_adapter import (
        SOLVERFORGE_COURSE_PLACEMENT as engine,
    )

    db.execute(text("UPDATE courses SET timeslot_id = NULL, is_pinned = :false"), {"false": False})
    db.commit()
    course_placement_common.ORDER_COURSES_BY_DIFFICULTY = ordered
    problem = engine.build_problem(db, None)
    started = time.monotonic()
    first_feasible = []

    def on_progress(hard, *rest):
        if hard >= 0 and not first_feasible:
            first_feasible.append(time.monotonic() - started)

    policy = TerminationPolicy(spent_limit_seconds=seconds, best_score_feasible=best_score_feasible)
    solution = engine.run_solve(problem, policy, on_progress, lambda handle: None)
    elapsed = time.monotonic() - started
    unplaced = sum(1 for timeslot, _ in solution.assignments.values() if timeslot is None)
    return {"elapsed": round(elapsed, 2), "first_feasible": round(first_feasible[0], 2) if first_feasible else None,
            "hard": solution.hard_score, "medium": solution.medium_score, "unplaced": unplaced}


def run(runs: int, ceiling: int, budget: int) -> dict:
    from backend.app.core.database import SessionLocal
    db = SessionLocal()
    results = {}
    for ordered in (False, True):
        label = "avec tri" if ordered else "sans tri"
        results[label] = {
            "faisable": [_solve(db, ordered, True, ceiling) for _ in range(runs)],
            "qualite": [_solve(db, ordered, False, budget) for _ in range(runs)],
        }
    db.execute(text("UPDATE courses SET timeslot_id = NULL"))
    db.commit()
    db.close()
    return results


def _summary(results: dict) -> str:
    lines = ["| Variante | Faisable (réussites) | Temps jusqu'à faisable (médiane, s) | Qualité : dur (médiane) | Qualité : objectifs (médiane) |",
             "|---|---|---|---|---|"]
    for label, mesures in results.items():
        feasible = [m for m in mesures["faisable"] if m["hard"] >= 0]
        times = [m["first_feasible"] or m["elapsed"] for m in feasible]
        lines.append(
            f"| {label} | {len(feasible)}/{len(mesures['faisable'])} | "
            f"{statistics.median(times) if times else '—'} | "
            f"{statistics.median(m['hard'] for m in mesures['qualite'])} | "
            f"{statistics.median(m['medium'] for m in mesures['qualite'])} |"
        )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate", help="(ré)écrit la base d'essai")
    gen.add_argument("--size", choices=sorted(SIZES), default="moyen")
    gen.add_argument("--seed", type=int, default=1)
    bench = sub.add_parser("run", help="mesure sans tri / avec tri")
    bench.add_argument("--runs", type=int, default=2)
    bench.add_argument("--ceiling", type=int, default=60, help="plafond de la mesure « faisable », en secondes")
    bench.add_argument("--budget", type=int, default=20, help="budget de la mesure « qualité », en secondes")
    bench.add_argument("--json", help="fichier où écrire les mesures détaillées")
    args = parser.parse_args()
    if args.command == "generate":
        print(json.dumps(generate(args.size, args.seed), ensure_ascii=False))
        return
    # Mesure : l'application d'abord (la base existe) — ses modules s'importent dans l'ordre voulu,
    # un import direct d'un modèle bute sinon sur un import circulaire entre modules.
    import backend.app.main  # noqa: F401
    results = run(args.runs, args.ceiling, args.budget)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump(results, handle, ensure_ascii=False, indent=2)
    print(_summary(results))


if __name__ == "__main__":
    main()
