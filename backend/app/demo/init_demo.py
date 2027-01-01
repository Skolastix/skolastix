import argparse
from datetime import date
from pathlib import Path
from typing import Optional

from argon2 import PasswordHasher
from sqlalchemy import text

from backend.app.core.database import SessionLocal
from backend.app.core.init_db import init_prod_data
from backend.app.core.richtext import sanitize_richtext

DATA_DIR = Path(__file__).resolve().parent / "data"
COLLEGE_DIR = DATA_DIR / "college_0750001A"
LYCEE_DIR = DATA_DIR / "lycee_0750002B"
SCHOOL_YEAR_START = date(2026, 9, 2)

# Discipline des matières qu'aucun enseignant ne porte dans le flux STS (l'assistant d'import la
# fait choisir à l'utilisateur, voir sts_imports.py) : la discipline la plus proche, par son code.
COLLEGE_SUBJECT_DISCIPLINES = {
    "008400": "020700",   # vie de classe -> français (professeur principal, le plus souvent)
    "030102": "030101", "030202": "030201",          # LV2 -> LV1 de la même langue
    "081000": "081300", "081100": "081300", "084300": "081300",   # musique, chorale -> éducation musicale
    "024000": "020300",   # latin-grec -> latin
    "109800": "100100",   # accompagnement sportif -> EPS
}
LYCEE_SUBJECT_DISCIPLINES = {
    "043800": "043700", "043900": "043700",          # EMC, HGGSP -> histoire-géographie
    "010500": "020700",   # HLP -> lettres
    "030208": "030201",   # LLCER anglais -> anglais
    "065300": "062300",   # enseignement scientifique -> physique-chimie
    "074600": "074700",   # SNT -> NSI
    "480300": "061300", "480400": "061300",          # maths complémentaires, expertes -> maths
}
LYCEE_SPECIALTY_CODES = ("061300", "062300", "062900", "050700", "043900", "010500", "030208", "074700")

SUBJECT_COLORS = {
    "020700": "#f9a8d4", "010300": "#d6d3d1", "061300": "#a5b4fc", "480300": "#c7d2fe", "480400": "#c7d2fe",
    "043700": "#fcd34d", "043800": "#fde68a", "043900": "#fbbf24", "062300": "#5eead4", "065300": "#99f6e4",
    "062900": "#86efac", "070800": "#7dd3fc", "074600": "#94a3b8", "074700": "#cbd5e1", "090100": "#c4b5fd",
    "081300": "#fda4af", "081000": "#fda4af", "081100": "#fecdd3", "084200": "#fecdd3", "084300": "#fecdd3",
    "100100": "#bef264", "101300": "#d9f99d", "109800": "#d9f99d", "050700": "#fdba74", "010500": "#e9d5ff",
    "008400": "#e5e7eb", "020300": "#f5d0fe", "024000": "#f5d0fe",
    "030101": "#67e8f9", "030102": "#67e8f9", "030201": "#a5f3fc", "030202": "#a5f3fc", "030208": "#a5f3fc",
    "030602": "#bae6fd", "030902": "#e0f2fe",
}


def seed_demo_data():
    """
    Remplit la base avec le jeu de démonstration : une cité scolaire Claude Bernard, un collège et
    un lycée (architecture.md § 34).

    - **Le collège** (`0750001A`) est celui du jeu d'exemple STS-web/SIECLE « exemple2 »
      (data/college_0750001A/) : 20 classes, 60 enseignants, 500 élèves, 507 séances placées. Il
      passe par les assistants d'import de l'application elle-même (sts_imports.py), puis par la
      lecture du fichier montant `emp_sts` pour les groupes et les cours (emp_sts_courses.py).
    - **Le lycée** (`0750002B`) a les mêmes fichiers (data/lycee_0750002B/, construits par son
      generer_lycee.py à partir de ceux du collège) : 13 classes de la
      voie générale, 29 enseignants, 455 élèves, langues et spécialités en barrettes, 318 cours
      **non placés** — un vrai problème pour le placement automatique.
    - Par-dessus, ce que les fichiers ne portent pas et que la démonstration doit montrer :
      calendrier, demi-pension, salles et sites, élèves détachés, vœux, contraintes entre matières,
      budgets TRMD, compte de connexion.

    Reseeder une base de démo commence toujours par ce qui initialise une base de production
    (schéma + réglages système + tables de référence) — d'où l'appel à init_prod_data() en tout
    premier.
    """
    init_prod_data()
    print("[SEED DEMO] Ajout du jeu d'essai de démonstration...")
    from backend.app.demo.emp_sts_courses import import_emp_sts
    from backend.app.demo.sts_imports import import_siecle, import_sts, upload
    from backend.app.modules.timetable_base.models.timeslot import Timeslot

    # Mode système : script hors requête, la session n'est liée à aucun utilisateur.
    db = SessionLocal()
    try:
        # 1. Réglages, établissements, calendrier -------------------------------------------------
        # SCHOOL_YEAR : init_db.py seede le millésime de l'année réellement en cours ; le jeu de
        # démonstration est bâti sur 2026-2027, et l'import d'un flux STS-web/SIECLE refuse un
        # fichier d'une autre année que celle de la base.
        db.execute(text("UPDATE system_settings SET value = '2026' WHERE key = 'SCHOOL_YEAR'"))
        # Récréations — démo UNIQUEMENT : init_prod_data() n'en seede volontairement aucune (ces
        # réglages n'ont pas de valeur par défaut légitime pour un établissement réel). Matin à
        # 10h00 (600 min après minuit), après-midi à 15h30 (930 min).
        db.execute(text("INSERT INTO system_settings (key, value) VALUES ('HOUR_MORNING_BREAK_START_MINUTES_AFTER_MIDNIGHT', '600')"))
        db.execute(text("INSERT INTO system_settings (key, value) VALUES ('HOUR_AFTERNOON_BREAK_START_MINUTES_AFTER_MIDNIGHT', '930')"))
        # Nom de la base, affiché par le sélecteur de base (voir core/database_summary.py).
        db.execute(text("INSERT INTO system_settings (key, value) VALUES ('DATABASE_LABEL', 'Emploi du temps')"))
        # Demi-pension (spec.md BR-006) — démo UNIQUEMENT : deux services d'une heure dans la pause
        # méridienne du collège (12h00-13h30), du lundi au vendredi sauf le mercredi.
        for name, start in (("1er service", 720), ("2e service", 750)):
            db.execute(text(
                "INSERT INTO half_board_services (name, start_minutes_after_midnight, duration_minutes, days_of_week, "
                "for_divisions, for_teachers, capacity) VALUES (:name, :start, 60, '[1, 2, 4, 5]', TRUE, TRUE, 500)"
            ), {"name": name, "start": start})
        # Les deux établissements de la cité scolaire, que les flux STS-web/SIECLE désignent par
        # leur RNE (un fichier par RNE) : l'import refuse un fichier dont le RNE est inconnu.
        for uai, name in (("0750001A", "Collège Claude Bernard"), ("0750002B", "Lycée Claude Bernard")):
            db.execute(text(
                "INSERT INTO schools (uai, name, student_start_date, student_end_date) VALUES (:uai, :name, '2026-09-02', '2027-07-04')"
            ), {"uai": uai, "name": name})
        db.commit()
        clg_id = db.execute(text("SELECT id FROM schools WHERE uai = '0750001A'")).scalar()
        lyc_id = db.execute(text("SELECT id FROM schools WHERE uai = '0750002B'")).scalar()

        db.execute(text("INSERT INTO period_types (name) VALUES ('Trimestre')"))
        db.execute(text("INSERT INTO period_types (name) VALUES ('Semestre')"))
        sem_type_id = db.execute(text("SELECT id FROM period_types WHERE name = 'Semestre'")).scalar()
        for code, name, school_id, start, end in (
            ("S1_CLG", "Semestre 1 Collège", clg_id, "2026-09-02", "2027-01-31"),
            ("S2_CLG", "Semestre 2 Collège", clg_id, "2027-02-01", "2027-07-04"),
            ("S1_LYC", "Semestre 1 Lycée", lyc_id, "2026-09-02", "2027-01-31"),
            ("S2_LYC", "Semestre 2 Lycée", lyc_id, "2027-02-01", "2027-07-04"),
        ):
            db.execute(text(
                "INSERT INTO periods (period_type_id, school_id, code, name, start_date, end_date) VALUES (:t, :s, :c, :n, :b, :e)"
            ), {"t": sem_type_id, "s": school_id, "c": code, "n": name, "b": start, "e": end})
        # Alternances : leur code est déterministe, composé du type de semaine puis des codes de
        # période (voir Alternation.search_or_create). Les trois seedées ici sont les alternances
        # annuelles — celles du fichier emp_sts (H, A, B).
        db.execute(text("INSERT INTO alternations (code, name, long_name, week_type, color) VALUES ('W', 'Toutes semaines - Annee', 'Toutes les semaines de l annee', 'W', '#2ECC71')"))
        db.execute(text("INSERT INTO alternations (code, name, long_name, week_type, color) VALUES ('A', 'Semaine A - Annee', 'Semaines A de l annee', 'A', '#3498DB')"))
        db.execute(text("INSERT INTO alternations (code, name, long_name, week_type, color) VALUES ('B', 'Semaine B - Annee', 'Semaines B de l annee', 'B', '#E74C3C')"))
        # Vacances scolaires (zone C), nécessaires au calendrier des semaines (voir WeekCalendar).
        for name, begin, end in (
            ("Vacances de la Toussaint", "2026-10-17", "2026-11-01"),
            ("Vacances de Noel", "2026-12-19", "2027-01-03"),
            ("Vacances d hiver", "2027-02-13", "2027-03-01"),
            ("Vacances de printemps", "2027-04-10", "2027-04-25"),
        ):
            db.execute(text("INSERT INTO holidays (name, begin_date, end_date) VALUES (:n, :b, :e)"), {"n": name, "b": begin, "e": end})
        db.commit()
        # Créneaux de la grille horaire déjà seedée par init_prod_data() (lundi-vendredi 8h-18h,
        # samedi 8h-12h, pas de 30 min) : nécessaires avant la lecture des cours placés.
        Timeslot.reconcile_all_days(db)
        db.commit()

        # 2. Collège : STS-web, SIECLE, emploi du temps -------------------------------------------
        print("[SEED DEMO] Collège : import STS-web, SIECLE, emploi du temps...")
        print("  " + import_sts(db, upload(COLLEGE_DIR / "sts_emp_0750001A_2026.xml"), COLLEGE_SUBJECT_DISCIPLINES)[:160])
        print("  " + import_siecle(
            db, upload(COLLEGE_DIR / "ElevesAvecAdresses_0750001A_2026.xml"), upload(COLLEGE_DIR / "ResponsablesAvecAdresses_0750001A_2026.xml"),
        )[:160])
        print(f"  {import_emp_sts(db, COLLEGE_DIR / 'emp_sts_0750001A_2026.xml', clg_id, SCHOOL_YEAR_START)}")
        db.commit()

        # 3. Lycée : mêmes fichiers, cours non placés --------------------------------------------
        print("[SEED DEMO] Lycée : import STS-web, SIECLE, cours non placés...")
        print("  " + import_sts(db, upload(LYCEE_DIR / "sts_emp_0750002B_2026.xml"), LYCEE_SUBJECT_DISCIPLINES)[:160])
        print("  " + import_siecle(
            db, upload(LYCEE_DIR / "ElevesAvecAdresses_0750002B_2026.xml"), upload(LYCEE_DIR / "ResponsablesAvecAdresses_0750002B_2026.xml"),
        )[:160])
        print(f"  {import_emp_sts(db, LYCEE_DIR / 'emp_sts_0750002B_2026.xml', lyc_id, SCHOOL_YEAR_START)}")
        db.commit()

        # 4. Ce que les flux ne portent pas ------------------------------------------------------
        # Noms d'usage : l'import reprend la dénomination en capitales du flux (DENOM_PRINC).
        db.execute(text("UPDATE schools SET name = 'Collège Claude Bernard' WHERE id = :id"), {"id": clg_id})
        db.execute(text("UPDATE schools SET name = 'Lycée Claude Bernard' WHERE id = :id"), {"id": lyc_id})
        for code, color in SUBJECT_COLORS.items():
            db.execute(text("UPDATE subjects SET color = :color WHERE code_nomenclature = :code"), {"color": color, "code": code})
        db.execute(text(
            f"UPDATE subjects SET is_specialty = TRUE WHERE code_nomenclature IN ({', '.join(repr(c) for c in LYCEE_SPECIALTY_CODES)})"
        ))
        # Seuils des groupes de spécialité (Pré-rentrée › 1. Besoins › Groupes de spécialité) : une
        # ligne par spécialité demandée et par niveau, effectif max par défaut — l'action
        # « Ajouter les spécialités demandées » de l'écran. Les groupes eux-mêmes viennent des flux.
        from backend.app.modules.timetable_preparation.models.specialty_group_config import SpecialtyGroupConfig
        print(f"  {SpecialtyGroupConfig.add_requested_specialties(db)['created_count']} lignes de seuils de spécialité")
        # Matières enseignées et matière préférée (pré-saisie de l'assistant de décomposition de
        # cours) : celles des cours de chaque enseignant, la plus lourde en préférée. Ici comme
        # pour les budgets et les besoins de salle ci-dessous, seuls les cours réels comptent : un
        # cours composé (barrette, emp_sts_courses.py) reprend les ressources de ses enfants.
        rows = db.execute(text(
            "SELECT ct.teacher_id, c.subject_id, SUM(c.duration_minutes) FROM course_teachers ct "
            "JOIN courses c ON c.id = ct.course_id WHERE c.is_composed = FALSE "
            "GROUP BY ct.teacher_id, c.subject_id ORDER BY ct.teacher_id, 3 DESC"
        )).all()
        preferred = {}
        for teacher_id, subject_id, _minutes in rows:
            db.execute(text("INSERT INTO teacher_subjects (teacher_id, subject_id) VALUES (:t, :s)"), {"t": teacher_id, "s": subject_id})
            preferred.setdefault(teacher_id, subject_id)
        for teacher_id, subject_id in preferred.items():
            db.execute(text("UPDATE teachers SET preferred_subject_id = :s WHERE id = :t"), {"s": subject_id, "t": teacher_id})
        # Budgets TRMD : par établissement et discipline, les heures des cours, arrondies.
        budgets = db.execute(text(
            "SELECT c.school_id, sub.discipline_id, SUM(c.duration_minutes * CASE WHEN c.week_type = 'W' THEN 1.0 ELSE 0.5 END) / 60.0 "
            "FROM courses c JOIN subjects sub ON sub.id = c.subject_id WHERE sub.discipline_id IS NOT NULL AND c.is_composed = FALSE GROUP BY 1, 2"
        )).all()
        for school_id, discipline_id, hours in budgets:
            db.execute(text(
                "INSERT INTO trmd_budgets (school_id, discipline_id, allocated_hp, allocated_hsa, allocated_posts) VALUES (:s, :d, :hp, 2.0, :posts)"
            ), {"s": school_id, "d": discipline_id, "hp": round(float(hours)), "posts": round(float(hours) / 18, 1)})
        # DHG de chaque établissement (écran « TRMD et dotation ») : la somme de sa ventilation par
        # discipline (heures postes + HSA), dont HSA, et 10 h d'IMP.
        db.execute(text(
            "UPDATE schools SET dhg_total_minutes = COALESCE((SELECT ROUND(SUM(allocated_hp + allocated_hsa) * 60) FROM trmd_budgets b WHERE b.school_id = schools.id), 0), "
            "dhg_hsa_minutes = COALESCE((SELECT ROUND(SUM(allocated_hsa) * 60) FROM trmd_budgets b WHERE b.school_id = schools.id), 0), "
            "dhg_imp_minutes = 600"
        ))
        db.commit()

        # Personnels non enseignants, quatre par établissement.
        for school_id, prefix in ((clg_id, "Collège"), (lyc_id, "Lycée")):
            for first, last, role in (("Samia", "Haddad", "AESH"), ("Paul", "Morel", "Technicien de laboratoire"),
                                      ("Léna", "Roux", "Surveillant"), ("Claire", "Faure", "Infirmière")):
                db.execute(text(
                    "INSERT INTO non_teaching_staffs (first_name, last_name, role, school_id) VALUES (:f, :l, :r, :s)"
                ), {"f": first, "l": f"{last} ({prefix})", "r": role, "s": school_id})
        db.commit()

        # Vœux (ResourcePreference) : un enseignant par établissement ne souhaite pas travailler le
        # mercredi à 8h en semaine A au premier semestre. « Unsuited » compte au niveau dur : au
        # collège, l'enseignant est choisi parmi ceux qui n'y ont pas cours, pour que l'emploi du
        # temps importé reste faisable.
        wednesday_8h = db.execute(text("SELECT id FROM timeslots WHERE day_of_week = 3 AND minutes_from_midnight = 480")).scalar()
        for school_id, period_code in ((clg_id, "S1_CLG"), (lyc_id, "S1_LYC")):
            teacher_id = db.execute(text(
                "SELECT t.id FROM teachers t WHERE t.school_id = :s AND NOT EXISTS ("
                "  SELECT 1 FROM course_teachers ct JOIN courses c ON c.id = ct.course_id WHERE ct.teacher_id = t.id AND c.timeslot_id = :ts"
                ") ORDER BY t.epp_id LIMIT 1"
            ), {"s": school_id, "ts": wednesday_8h}).scalar()
            db.execute(text(
                "INSERT INTO resource_preferences (resource_type, resource_id, timeslot_id, preference_level, week_type) "
                "VALUES ('Teacher', :t, :ts, 'Unsuited', 'A')"
            ), {"t": teacher_id, "ts": wednesday_8h})
            pref_id = db.execute(text("SELECT last_insert_rowid()")).scalar()
            period_id = db.execute(text("SELECT id FROM periods WHERE code = :c"), {"c": period_code}).scalar()
            db.execute(text("INSERT INTO preference_periods (preference_id, period_id) VALUES (:p, :s)"), {"p": pref_id, "s": period_id})
        db.commit()

        # Deux nouveaux inscrits de 6e pas encore affectés à une classe (spec.md §6ter, « Élève
        # sans classe ») : « Affecter les élèves aux classes » les placera.
        mef_6_id = db.execute(text("SELECT id FROM mefs WHERE code_national = '10010012110'")).scalar()
        for fn, ln in (("Inès", "NOUVELLE"), ("Tom", "NOUVEAU")):
            db.execute(text("INSERT INTO students (first_name, last_name, division_id, mef_id) VALUES (:fn, :ln, NULL, :mef_id)"),
                       {"fn": fn, "ln": ln, "mef_id": mef_6_id})
        db.commit()

        # 5. Salles et sites -----------------------------------------------------------------------
        # Référentiel des types de salles (nomenclature ministérielle) — pas de contrainte d'unicité
        # sur code (voir ref_classroom_type.py) : la donnée fournie contient plusieurs lignes « 22 ».
        ref_classroom_types_data = [
            ("01", "COURS DE RECREATION", "Cours de récréation"),
            ("02", "ESPACE DES PERSONNEL", "Espace de travail et de convivialité des personnels"),
            ("03", "SALLE ENS. GENERAL", "Salle d'enseignement général"),
            ("04", "ESPACE PROFESSIONNEL", "Espace professionnel, plateaux technique et ateliers d'application"),
            ("05", "SANITAIRES ELEVE", "Sanitaires élèves"),
            ("06", "ATELIERS MAINTENANCE", "Atelier de maintenance"),
            ("07", "BUREAUX ADMINIS.", "Bureau de direction et espace administratifs"),
            ("08", "ESPACE CIRCULATION", "Hall et espace de circulation"),
            ("09", "ESPACE VIE SCOLAIRE", "Espace vie scolaire"),
            ("10", "ESPACE PARENTS", "Espace parents"),
            ("11", "ESPACE SANTE", "Espace santé"),
            ("12", "SERVICE SOCIAL", "Espace service social"),
            ("13", "FOYERS DES ELEVES", "Foyers des élèves"),
            ("14", "CUISINE", "Office ou cuisine de restauration"),
            ("15", "PARVIS ET ENCEINTES", "Parvis et enceinte"),
            ("16", "SALLE PHYS&SPORTIVE", "Salle d'activités physiques et sportives"),
            ("17", "SALLE D'ARTS", "Salle d'arts plastiques-arts appliqués et culture artistique"),
            ("18", "SALLE DE MUSIQUE", "Salle d'éducation musicale - salle de musique"),
            ("19", "SALLE RESTAURATION", "Salle de restauration"),
            ("20", "SALLE D'ETUDE", "Salle d'étude"),
            ("21", "SALLE POLYVALENTE", "Salle polyvalente"),
            ("22", "SALLE SCIENTIFIQUE", "Salle scientifique et technologique"),
            ("27", "SALLE ENS. TECHNO", "Salle d'enseignement technologique"),
            ("28", "SALLE DE TP", "Salle de travaux pratiques"),
            ("29", "SALLE INFORMATIQUE", "Salle informatique"),
            ("23", "SANITAIRES ADULTES", "Sanitaire adulte"),
            ("24", "VESTIAIRES", "Vestiaire et local d'entretien"),
            ("25", "SALLE VIRTUELLE", "Salle virtuelle"),
            ("26", "CDI", "Centre de documentation et d'information"),
        ]
        for code, name, long_name in ref_classroom_types_data:
            db.execute(text("INSERT INTO ref_classroom_types (code, name, long_name) VALUES (:c, :n, :l)"), {"c": code, "n": name, "l": long_name})
        db.commit()
        room_type = {name: db.execute(text("SELECT id FROM ref_classroom_types WHERE name = :n"), {"n": name}).scalar()
                     for name in ("SALLE ENS. GENERAL", "SALLE DE TP", "SALLE ENS. TECHNO", "SALLE INFORMATIQUE",
                                  "SALLE D'ARTS", "SALLE DE MUSIQUE", "SALLE PHYS&SPORTIVE")}

        # Arbre des groupes de salles (parent_classroom_id) : la seed insère en SQL brut, donc
        # classroom_closure — maintenue d'ordinaire par Classroom à chaque écriture ORM — est écrite
        # ici pour CHAQUE salle : sa ligne réflexive (id, id, 0), que le modèle garantit à toute
        # salle, puis une ligne par ancêtre. Sans elles, leaf_classroom_ids_under() ne résoudrait
        # aucune salle sous un groupe.
        def add_room(code, name, school_id, type_name=None, capacity=30, parent_id=None) -> int:
            db.execute(text(
                "INSERT INTO classrooms (code, name, capacity, school_id, ref_classroom_type_id, parent_classroom_id) "
                "VALUES (:c, :n, :cap, :s, :t, :p)"
            ), {"c": code, "n": name, "cap": capacity, "s": school_id, "t": room_type.get(type_name), "p": parent_id})
            room_id = db.execute(text("SELECT id FROM classrooms WHERE code = :c"), {"c": code}).scalar()
            db.execute(text("INSERT INTO classroom_closure (ancestor_id, descendant_id, depth) VALUES (:r, :r, 0)"), {"r": room_id})
            if parent_id is not None:
                db.execute(text(
                    "INSERT INTO classroom_closure (ancestor_id, descendant_id, depth) "
                    "SELECT ancestor_id, :r, depth + 1 FROM classroom_closure WHERE descendant_id = :p"
                ), {"r": room_id, "p": parent_id})
            return room_id

        def add_group(code, name, school_id, parent_id=None) -> int:
            # Les groupes n'ont ni capacité ni type (réservés aux salles-feuilles,
            # Classroom._validate_group_has_no_type) ; les salles d'un groupe ont toutes la même
            # capacité (Classroom._validate_capacity_homogeneity).
            return add_room(code, name, school_id, capacity=None, parent_id=parent_id)

        def require_group(school_id, group_id, subject_codes, exclude=False):
            """Un besoin d'une salle du groupe pour chaque cours de ces matières (ou de toutes les
            autres, `exclude`), au choix du placement des salles (CLASSROOM_ASSIGNMENT)."""
            codes = ", ".join(repr(code) for code in subject_codes)
            db.execute(text(
                "INSERT INTO course_classroom_requirements (course_id, classroom_id, quantity) "
                "SELECT c.id, :g, 1 FROM courses c JOIN subjects s ON s.id = c.subject_id "
                f"WHERE c.school_id = :school AND c.is_composed = FALSE AND s.code_nomenclature {'NOT IN' if exclude else 'IN'} ({codes})"
            ), {"g": group_id, "school": school_id})

        # Collège. Ses groupes suivent l'emploi du temps placé du fichier emp_sts : jusqu'à 19 cours
        # en salle ordinaire, 4 de physique-chimie et 4 de SVT en même temps — d'où 22 salles
        # banalisées et 4 labos de chaque sorte. Technologie, arts, musique et EPS ont chacun leur
        # salle, sans besoin déclaré (une seule salle, alors que plusieurs de ces cours ont lieu en
        # même temps).
        general_group = add_group("CLG_BANAL_GRP", "Salles banalisées", clg_id)
        for i in range(1, 23):
            add_room(f"C{100 + i}", f"Salle {100 + i}", clg_id, "SALLE ENS. GENERAL", parent_id=general_group)
        clg_science = add_group("CLG_SCI_GRP", "Salles de sciences du collège", clg_id)
        clg_labs = {}
        for group_code, group_name, prefix, room_name in (("CLG_PC_GRP", "Salles de physique-chimie", "CPC", "Salle de physique-chimie"),
                                                         ("CLG_SVT_GRP", "Salles de SVT", "CSVT", "Salle de SVT")):
            clg_labs[group_code] = add_group(group_code, group_name, clg_id, parent_id=clg_science)
            for i in range(1, 5):
                add_room(f"{prefix}{i}", f"{room_name} {i}", clg_id, "SALLE DE TP", parent_id=clg_labs[group_code])
        for code, name, type_name in (("CTECH", "Salle de technologie", "SALLE ENS. TECHNO"), ("CARTS", "Salle d'arts plastiques", "SALLE D'ARTS"),
                                      ("CMUS", "Salle de musique", "SALLE DE MUSIQUE"), ("CGYM", "Gymnase", "SALLE PHYS&SPORTIVE")):
            add_room(code, name, clg_id, type_name, capacity=60 if code == "CGYM" else 30)

        # Lycée : salles banalisées sans besoin déclaré, et « Salles de sciences » : 3 sous-groupes
        # de 4 salles-feuilles.
        for i in range(1, 16):
            add_room(f"L{200 + i}", f"Salle {200 + i}", lyc_id, "SALLE ENS. GENERAL", capacity=36)
        sci_group = add_group("SCI_GRP", "Salles de sciences", lyc_id)
        science_groups = {}
        for group_code, group_name, prefix, room_name, type_name in (
            ("SCI_SVT_GRP", "Labos de SVT", "SVT", "Labo de SVT", "SALLE DE TP"),
            ("SCI_PHYS_GRP", "Labos de physique-chimie", "PHYS", "Labo de physique-chimie", "SALLE DE TP"),
            ("SCI_INFO_GRP", "Salles informatique", "INFO", "Salle informatique", "SALLE INFORMATIQUE"),
        ):
            science_groups[group_code] = add_group(group_code, group_name, lyc_id, parent_id=sci_group)
            for i in range(1, 5):
                add_room(f"{prefix}{i}", f"{room_name} {i}", lyc_id, type_name, capacity=36, parent_id=science_groups[group_code])
        db.commit()

        # Besoins en salle : un labo du bon sous-groupe pour les sciences, une salle banalisée pour
        # les autres cours du collège.
        clg_special = ("062300", "062900", "070800", "081300", "081000", "081100", "084200", "090100", "100100", "101300")
        require_group(clg_id, general_group, clg_special, exclude=True)
        require_group(clg_id, clg_labs["CLG_PC_GRP"], ("062300",))
        require_group(clg_id, clg_labs["CLG_SVT_GRP"], ("062900",))
        for subject_codes, group_code in ((("062300", "065300"), "SCI_PHYS_GRP"), (("062900",), "SCI_SVT_GRP"),
                                          (("074700", "074600"), "SCI_INFO_GRP")):
            require_group(lyc_id, science_groups[group_code], subject_codes)
        db.commit()
        # Sites distants (spec.md BR-007) : le bâtiment du collège et celui du lycée, à 10 minutes à
        # pied, changement permis à tout moment. Le collège est créé en premier : la ligne de trajet
        # range les deux sites dans l'ordre de leurs identifiants (from_site_id < to_site_id).
        db.execute(text("INSERT INTO sites (code, name, color) VALUES ('CLG', 'Bâtiment collège', '#0F766E')"))
        db.execute(text("INSERT INTO sites (code, name, color) VALUES ('LYC', 'Bâtiment lycée', '#B45309')"))
        clg_site_id = db.execute(text("SELECT id FROM sites WHERE code = 'CLG'")).scalar()
        lyc_site_id = db.execute(text("SELECT id FROM sites WHERE code = 'LYC'")).scalar()
        db.execute(text("UPDATE classrooms SET site_id = :site WHERE school_id = :school"), {"site": clg_site_id, "school": clg_id})
        db.execute(text("UPDATE classrooms SET site_id = :site WHERE school_id = :school"), {"site": lyc_site_id, "school": lyc_id})
        db.execute(text(
            "INSERT INTO site_travel_times (from_site_id, to_site_id, duration_minutes, teacher_change_moment, division_change_moment) "
            "VALUES (:a, :b, 10, 'anytime', 'anytime')"
        ), {"a": min(clg_site_id, lyc_site_id), "b": max(clg_site_id, lyc_site_id)})
        db.commit()

        # 5 bis. Cours composés laissés non décomposés -------------------------------------------
        # La moitié des barrettes de chaque établissement redevient un seul cours qui porte toutes
        # les ressources de ses séances, sans séance (le « cours complexe non précisé » d'un import
        # d'EDT) : la démonstration montre les deux états, et l'assistant « Décomposer le cours » a
        # de quoi travailler. Après les étapes 4 et 5, qui lisent les cours réels (matières des
        # enseignants, budgets TRMD, besoins de salle, sommés sur le cours non décomposé).
        from backend.app.demo.emp_sts_courses import leave_half_undecomposed
        for school_id, label in ((clg_id, "collège"), (lyc_id, "lycée")):
            print(f"  {leave_half_undecomposed(db, school_id)} cours composés laissés non décomposés ({label})")
        db.commit()

        # 6. Élèves détachés et aménagements d'emploi du temps (spec.md, section du même nom) ------
        # Un élève de 6E1 en ULIS (projets ULIS et PPS, accompagnante AESH), détaché dans un
        # regroupement ULIS sans classe ; un élève allophone de 6E2 (projet UPE2A), détaché dans un
        # cours de français langue seconde et qui ne suit pas un cours de français de sa classe.
        # Projets sur l'année scolaire de la démonstration, lignes sans dates (elles suivent le
        # projet), sauf le cours non suivi. Les cours sans classe restent à placer.
        from backend.app.modules.timetable_base.models.course import Course
        year_end = date(2027, 7, 4)
        project_type_ids = {
            code: db.execute(text("SELECT id FROM ref_accompaniment_project_types WHERE code = :code"), {"code": code}).scalar()
            for code in ("ULIS", "PPS", "UPE2A")
        }
        french_id = db.execute(text("SELECT id FROM subjects WHERE code_nomenclature = '020700'")).scalar()
        french_teachers = [row[0] for row in db.execute(text(
            "SELECT DISTINCT ct.teacher_id FROM course_teachers ct JOIN courses c ON c.id = ct.course_id "
            "WHERE c.school_id = :s AND c.subject_id = :f ORDER BY ct.teacher_id"
        ), {"s": clg_id, "f": french_id})]

        def first_student_of(div_code: str) -> int:
            return db.execute(text(
                "SELECT s.id FROM students s JOIN divisions d ON d.id = s.division_id WHERE d.code = :code ORDER BY s.id LIMIT 1"
            ), {"code": div_code}).scalar()

        def add_project(student_id: int, type_code: str, notes: str) -> int:
            db.execute(text(
                "INSERT INTO student_accompaniment_projects (student_id, project_type_id, start_date, end_date, notes) "
                "VALUES (:student_id, :type_id, :start, :end, :notes)"
            ), {"student_id": student_id, "type_id": project_type_ids[type_code], "start": SCHOOL_YEAR_START, "end": year_end, "notes": sanitize_richtext(notes)})
            return db.execute(text("SELECT last_insert_rowid()")).scalar()

        def add_course_without_class(duration: int, teacher_id: int) -> int:
            return Course.create(db, {"school_id": clg_id, "subject_id": french_id, "duration_minutes": duration,
                                      "teacher_ids": [teacher_id], "week_type": "W"}).id

        def add_line(student_id: int, course_id: int, mode: str, project_id=None, begin=None, comment=None):
            db.execute(text(
                "INSERT INTO student_course_adjustments (student_id, course_id, mode, accompaniment_project_id, begin_date, comment) "
                "VALUES (:student_id, :course_id, :mode, :project_id, :begin, :comment)"
            ), {"student_id": student_id, "course_id": course_id, "mode": mode, "project_id": project_id, "begin": begin, "comment": sanitize_richtext(comment)})

        ulis_student = first_student_of("6E1")
        ulis_project = add_project(ulis_student, "ULIS", "Regroupement ULIS les lundis et jeudis")
        pps_project = add_project(ulis_student, "PPS", "Notification MDPH, aide humaine mutualisée")
        # Accompagnante (AESH) du PPS, 12 h par semaine notifiées ; lien sans dates : il suit le projet.
        db.execute(text("UPDATE student_accompaniment_projects SET notified_accompaniment_minutes = 720 WHERE id = :id"), {"id": pps_project})
        db.execute(text("INSERT INTO non_teaching_staffs (first_name, last_name, role, school_id) VALUES ('Nora', 'Benali', 'AESH', :s)"), {"s": clg_id})
        aesh_id = db.execute(text("SELECT last_insert_rowid()")).scalar()
        db.execute(text("INSERT INTO student_accompaniment_staff_links (project_id, non_teaching_staff_id) VALUES (:p, :s)"),
                   {"p": pps_project, "s": aesh_id})
        add_line(ulis_student, add_course_without_class(120, french_teachers[0]), "DETACHED", project_id=ulis_project, comment="Regroupement ULIS")

        upe2a_student = first_student_of("6E2")
        upe2a_project = add_project(upe2a_student, "UPE2A", "Français langue seconde, 6 h par semaine")
        add_line(upe2a_student, add_course_without_class(60, french_teachers[-1]), "DETACHED", project_id=upe2a_project, comment="FLS")
        class_french_course = db.execute(text(
            "SELECT c.id FROM courses c JOIN course_divisions cd ON cd.course_id = c.id JOIN divisions d ON d.id = cd.division_id "
            "WHERE d.code = '6E2' AND c.subject_id = :f ORDER BY c.id LIMIT 1"
        ), {"f": french_id}).scalar()
        add_line(upe2a_student, class_french_course, "NOT_FOLLOWED", begin=SCHOOL_YEAR_START, comment="Remplacé par le FLS")
        db.commit()

        # 7. Élèves à regrouper ou à séparer (Pré-rentrée › Élèves) --------------------------------
        # Contraintes nominatives dures de l'assistant « Affecter les élèves aux classes ». Il ne
        # place que les élèves sans classe, mais ceux déjà placés comptent dans les contraintes :
        # aucune ne contredit donc la répartition importée. Six cas sur quatre niveaux, bâtis sur
        # des élèves que le jeu met déjà en scène : en 6e, les jumeaux du flux SIECLE (même nom,
        # même date de naissance, déjà en classes différentes), l'élève ULIS de 6E1 et les deux
        # nouveaux inscrits — l'assistant met Tom NOUVEAU en 6E1 et Inès NOUVELLE hors de 6E2. Par
        # l'ORM : la contrainte exige au moins deux élèves (StudentGroupingConstraint).
        from backend.app.modules.timetable_preparation.models.student_grouping_constraint import (
            StudentGroupingConstraint,
        )

        def student_id(first_name: str, last_name: str, div_code: Optional[str]) -> int:
            return db.execute(text(
                "SELECT s.id FROM students s LEFT JOIN divisions d ON d.id = s.division_id "
                "WHERE s.first_name = :fn AND s.last_name = :ln AND COALESCE(d.code, '') = :code"
            ), {"fn": first_name, "ln": last_name, "code": div_code or ""}).scalar_one()

        for name, constraint_type, notes, members in (
            ("Jumeaux LEROY", "separate", "Demande de la famille : classes différentes.",
             (("Louise", "LEROY", "6E2"), ("Baptiste", "LEROY", "6E5"))),
            ("Aide humaine mutualisée", "group", "Même AESH (Nora Benali) : notification MDPH en cours pour le nouvel inscrit.",
             (ulis_student, ("Tom", "NOUVEAU", None))),
            ("Conflit signalé par l'école", "separate", "Signalement de l'école élémentaire, suivi par la CPE.",
             (("Inès", "NOUVELLE", None), ("Louise", "LEROY", "6E2"))),
            ("Groupe à disperser", "separate", "Même classe de 6e l'an dernier, avis du conseil de classe : à ne pas remettre ensemble.",
             (("Rose", "CHEVALIER", "5E1"), ("Ethan", "LEFEBVRE", "5E2"), ("Hugo", "MOREAU", "5E3"))),
            ("Tutorat entre pairs", "group", "Élève tuteur et élève tutoré : même classe pour le tutorat.",
             (("Nina", "PETIT", "4E3"), ("Noah", "NGUYEN", "4E3"))),
            ("Sportifs de haut niveau", "group", "Pôle espoir natation : aménagement d'horaires commun, entraînements les mardis et jeudis après-midi.",
             (("Louise", "HENRY", "1G1"), ("Hugo", "DAVID", "1G1"), ("Jules", "ROUX", "1G1"))),
        ):
            StudentGroupingConstraint.create(db, {
                "name": name, "constraint_type": constraint_type, "notes": notes,
                "student_ids": [member if isinstance(member, int) else student_id(*member) for member in members],
            })
        db.commit()

        # 8. Calendrier des semaines, contraintes entre matières -----------------------------------
        # Calendrier : un lundi par semaine ouvrée, étiqueté A et B en alternance, vacances sautées.
        # Par l'ORM : la génération est un algorithme, ses contrôles (hors année, en vacances)
        # doivent s'appliquer.
        from backend.app.modules.timetable_base.models.week_calendar import generate_week_calendar
        print(f"[SEED DEMO] Calendrier des semaines : {generate_week_calendar(db)} semaines engendrées.")
        db.commit()

        print("[SEED DEMO] Ajout des contraintes matière (SubjectToSubjectConstraint)...")
        subject_id = {code: db.execute(text("SELECT id FROM subjects WHERE code_nomenclature = :c"), {"c": code}).scalar()
                      for code in ("020700", "061300", "100100", "062300", "062900", "030201", "090100", "070800")}
        columns = "target_subject_a_id, target_subject_b_id, is_optional, incompatible_same_day, incompatible_same_half_day, incompatible_two_consecutive_days, weekly_order, group_course_order, max_separation"

        def add_subject_rule(a: str, b: str, optional: bool, extra: dict, same_day=0, same_half_day=0) -> None:
            extra_columns = "".join(f", {k}" for k in extra)
            extra_values = "".join(f", :{k}" for k in extra)
            db.execute(text(
                f"INSERT INTO subject_to_subject_constraints ({columns}{extra_columns}) "
                f"VALUES (:a, :b, :opt, :same_day, :same_half_day, 0, 'NONE', 'NONE', 'NONE'{extra_values})"
            ), {"a": subject_id[a], "b": subject_id[b], "opt": 1 if optional else 0, "same_day": same_day, "same_half_day": same_half_day, **extra})

        # Pas de maths juste après l'EPS ; au plus 2 h de français par jour ; deux demi-journées
        # libres au moins entre deux cours d'EPS ; physique-chimie et SVT pas la même demi-journée
        # (vœu, contrainte souple) ; au plus 4 h cumulées de maths et de français par jour ; pas
        # deux cours de langue à la suite (anglais puis français, ni l'inverse) ; arts plastiques et
        # technologie pas le même jour, pour les seules 5E1 et 5E2 (une contrainte limitée à
        # certaines classes — sans classe désignée, une contrainte s'applique à toutes).
        add_subject_rule("100100", "061300", True, {"prevent_consecutive_a_then_b": 1})
        add_subject_rule("020700", "020700", False, {"max_hours_per_day": 2.0})
        add_subject_rule("100100", "100100", True, {"min_free_half_days_between": 2})
        add_subject_rule("062300", "062900", True, {}, same_half_day=1)
        add_subject_rule("061300", "020700", False, {"max_hours_per_day": 4.0})
        add_subject_rule("030201", "020700", True, {"prevent_consecutive_a_then_b": 1, "prevent_consecutive_b_then_a": 1})
        add_subject_rule("090100", "070800", True, {}, same_day=1)
        arts_techno_id = db.execute(text("SELECT last_insert_rowid()")).scalar()
        for division_code in ("5E1", "5E2"):
            db.execute(text(
                "INSERT INTO subject_constraint_division_associations (constraint_id, division_id) SELECT :c, id FROM divisions WHERE code = :code"
            ), {"c": arts_techno_id, "code": division_code})
        db.commit()

        # 9. Compte de connexion locale de démonstration (voir architecture.md, provider "local")
        # — identifiants en clair UNIQUEMENT ici, dans un jeu de démo : le hash Argon2id est calculé
        # au moment du seed, jamais stocké en clair. Mot de passe conforme à la politique de
        # robustesse (UserIdentityProvider._validate_password_strength, models/user.py) : ce seed
        # contourne le validateur, mais un mot de passe de démo qu'aucun vrai formulaire ne
        # laisserait poser serait un exemple trompeur.
        print("[SEED DEMO] Ajout du compte de connexion locale de démonstration (demo@skolastix.app / Demo1234!)...")
        db.execute(text("INSERT INTO users (first_name, last_name, email, active) VALUES ('Démo', 'Skolastix', 'demo@skolastix.app', true)"))
        db.commit()
        demo_user_id = db.execute(text("SELECT id FROM users WHERE email = 'demo@skolastix.app'")).scalar()
        password_hash = PasswordHasher().hash("Demo1234!")
        db.execute(text(
            "INSERT INTO user_identity_providers (user_id, provider_key, external_subject, password_hash) "
            "VALUES (:user_id, 'local', 'demo@skolastix.app', :password_hash)"
        ), {"user_id": demo_user_id, "password_hash": password_hash})
        # Membre du groupe "Admin" (créé par seed_admin_access(), voir init_prod_data()) — sans ça,
        # le compte de démo n'aurait plus aucun accès dès que le moteur de droits est actif.
        admin_group_id = db.execute(text("SELECT id FROM res_groups WHERE name = 'Admin'")).scalar()
        db.execute(text("INSERT INTO res_group_users (group_id, user_id) VALUES (:group_id, :user_id)"), {"group_id": admin_group_id, "user_id": demo_user_id})
        # Groupe « Assistant » (module llm_base, s'il est chargé) : attribué à tout compte créé par
        # User.create (modules/llm_base/models/user.py), que ce SQL brut contourne.
        assistant_group_id = db.execute(text("SELECT id FROM res_groups WHERE name = 'Assistant'")).scalar()
        if assistant_group_id:
            db.execute(text("INSERT INTO res_group_users (group_id, user_id) VALUES (:group_id, :user_id)"), {"group_id": assistant_group_id, "user_id": demo_user_id})
        # Droits complets (groupes du socle « Export de données » et « Import de données », qu'Admin
        # implique — architecture.md § 29), puis identifiants externes des lignes insérées ci-dessus
        # en SQL brut, qui contourne leur attribution à la création.
        from backend.app.core.data_exchange.external_ids import backfill_external_ids
        from backend.app.core.models.stored import recompute_stored_fields
        from backend.app.core.modules.security import sync_rights
        sync_rights(db)
        backfill_external_ids(db.connection())
        # Champs calculés stockés (effectifs, heures des enseignants…, core/models/stored.py) : les
        # insertions en SQL brut ci-dessus contournent l'ORM, qui les tient à jour d'ordinaire.
        recompute_stored_fields(db)
        db.commit()

        counts = {table: db.execute(text(f"SELECT count(*) FROM {table}")).scalar()
                  for table in ("schools", "teachers", "divisions", "students", "courses", "groups", "classrooms")}
        print(f"[SEED DEMO] Succès ! Jeu de démonstration Claude Bernard : {counts}.")

    except Exception as e:
        db.rollback()
        print(f"[SEED DEMO ERREUR] Échec de la génération du jeu de démonstration : {e}")
        raise e
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Reset complet d'une base de données de démonstration Skolastix (appelle d'abord init_db.py, puis ajoute le jeu de démonstration Claude Bernard).")
    parser.parse_args()
    seed_demo_data()
