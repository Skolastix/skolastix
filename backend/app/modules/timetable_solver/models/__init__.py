"""Code des moteurs de calcul (plan_modularite.md § 5.9) : orchestration, SolverForge (Rust) et
Timefold (Java). Aucun modèle de données ici : rien n'est importé au chargement du module. Chaque
fichier est importé à l'usage — les assistants et les routes le font à l'appel —, et le moteur
Timefold seulement s'il est choisi (`timetable_solver.engine`, voir config.py)."""
