"""Points d'entrée du bloc provisoire (voir core/modules/upgrade.py)."""
import json
from datetime import date

from sqlalchemy import text
from sqlalchemy.orm import Session


def post_install(db):
    # Réglages système et tables de référence d'une base neuve. Jamais rejoué sur une base
    # existante : celles d'avant les modules sont inscrites sans réinstallation.
    seed_reference_data(db)


def seed_reference_data(db: Session):
    """
    Réglages système et tables de référence d'une base neuve — `post_install` du bloc provisoire
    `timetable_base`, joué une seule fois, à l'installation (venu de core/init_db.py).
    Ces lignes rejoindront les dossiers `data/` des modules qui les portent à mesure qu'ils seront
    détachés (plan_modularite.md § 5.12) ; l'ordre d'insertion, donc les identifiants, ne change pas.
    """
    # Réglages système globaux
    db.execute(text("INSERT INTO system_settings (key, value) VALUES ('STANDARD_TIMESLOT_DURATION', '30')"))
    # Année scolaire de la base : millésime de septembre, l'année scolaire EN COURS au moment
    # de l'initialisation (2026 = année 2026-2027). Une base vaut pour une année et une seule,
    # comme toute base d'emploi du temps. Toujours modifiable ensuite depuis « Paramètres système ».
    db.execute(
        text("INSERT INTO system_settings (key, value) VALUES ('SCHOOL_YEAR', :value)"),
        {"value": str(date.today().year if date.today().month >= 6 else date.today().year - 1)},
    )
    # Nommage automatique des parties de classe et des groupes générés lors de la composition
    # de cours (voir CompositionModes._compute_class_part_name / _compute_group_name)
    for setting_key, setting_value in [
        ('DIVISION_PART_NAME_HAS_DIV_CODE', 'true'),
        ('DIVISION_PART_NAME_HAS_SUBJECT_CODE', 'true'),
        ('DIVISION_PART_NAME_SEPARATOR', 'P'),
        ('DIVISION_PART_NAME_NUMBER_FORMAT', 'numerique'),
        ('GROUP_NAME_HAS_DIV_CODE', 'true'),
        ('GROUP_NAME_HAS_SUBJECT_CODE', 'true'),
        ('GROUP_NAME_SEPARATOR', 'G'),
        ('GROUP_NAME_NUMBER_FORMAT', 'numerique'),
        ('MUTUALIZE_REDUCED_GROUPS_WITHOUT_ALIGNMENT', 'false'),
        # Grille horaire (voir spec.md §0bis, architecture.md §10.D) : FIRST_DAY_OF_THE_WEEK et
        # les horaires de récréation n'ont volontairement aucune valeur par défaut ici (repli
        # applicatif géré côté wizard_grid_settings.py/time_utils.py). PUBLIC_DISPLAY_HOURS_
        # BY_SEQUENCE, lui, EST seedé — voir plus bas, une fois grid_day_settings inséré (calcul
        # dépendant de cette grille). L'affichage des lignes de récréation n'est PAS un
        # SystemSetting : c'est un paramètre du composant graphique (BaseGrid.vue::displayBreaks,
        # défaut true).
    ]:
        db.execute(text("INSERT INTO system_settings (key, value) VALUES (:key, :value)"), {"key": setting_key, "value": setting_value})

    # Grille horaire : 7 lignes fixes (une par jour, voir GridDaySettings — création/suppression
    # bloquées au niveau du modèle, seul ce seed raw SQL peut en produire). Défauts alignés sur
    # les logiciels du marché comparés (spec.md §0bis) : lundi-vendredi 8h-18h, samedi fermé
    # l'après-midi (8h-12h), dimanche entièrement fermé. Aucun Timeslot n'est généré ici : la
    # grille reste vide tant que le wizard « Grille horaire » n'a pas été confirmé une première
    # fois (auto-lancé à la connexion si la base n'en a aucun, voir NotebooksTree.vue).
    grid_day_defaults = [
        (1, 480, 1080), (2, 480, 1080), (3, 480, 1080), (4, 480, 1080), (5, 480, 1080),
        (6, 480, 720),
        (7, None, None),
    ]
    for day_of_week, start, end in grid_day_defaults:
        db.execute(
            text(
                "INSERT INTO grid_day_settings (day_of_week, hour_day_start_minutes_after_midnight, hour_day_end_minutes_after_midnight) "
                "VALUES (:day_of_week, :start, :end)"
            ),
            {"day_of_week": day_of_week, "start": start, "end": end},
        )

    # PUBLIC_DISPLAY_HOURS_BY_SEQUENCE en cohérence avec la grille ci-dessus (voir spec.md
    # §0bis) : un couple [début, fin] par numéro de séquence, calculé sur la même base que
    # Timeslot.intraday_sequence_number (heure d'ouverture la plus matinale, tous jours
    # confondus, jusqu'à l'heure de fermeture la plus tardive). Exercice délibéré du mécanisme
    # de repli PAR VALEUR (voir Timeslot.public_display_start/end_minutes_after_midnight) :
    # séquence impaire -> seul le début est renseigné (fin = null, retombe sur l'heure réelle
    # à la lecture) ; séquence paire -> seule la fin est renseignée (début = null, idem).
    standard_duration = 30
    starts = [s for _, s, _ in grid_day_defaults if s is not None]
    ends = [e for _, _, e in grid_day_defaults if e is not None]
    min_start, max_end = min(starts), max(ends)
    public_display_hours_by_sequence = {}
    for seq, minute in enumerate(range(min_start, max_end, standard_duration), start=1):
        if seq % 2 == 1:
            public_display_hours_by_sequence[str(seq)] = [minute, None]
        else:
            public_display_hours_by_sequence[str(seq)] = [None, minute + standard_duration]
    db.execute(
        text("INSERT INTO system_settings (key, value) VALUES ('PUBLIC_DISPLAY_HOURS_BY_SEQUENCE', :value)"),
        {"value": json.dumps(public_display_hours_by_sequence)},
    )

    # Nomenclatures (civilités, régimes, responsables légaux, dispositifs d'accompagnement, niveaux,
    # diplômes, corps, grades, modalités d'affectation et de service, fonctions, supports, modes
    # d'élection) : livrées par le module base_school_french (modules/base_school_french/data/),
    # dans le même ordre — leurs valeurs sont celles de l'Éducation nationale.

    # Modalité de cours par défaut (« CG », cours général) — la seule que fournit ce bloc : sans
    # elle, on ne peut pas créer de cours (Course.modality_id vaut 1 par défaut, d'où son insertion
    # EN PREMIER). Les huit autres modalités de la nomenclature nationale (CODE_MOD_COURS du flux
    # STS) et leur conformité STS-web sont livrées par le module timetable_french
    # (modules/timetable_french/data/modalities.json), dans le même ordre.
    db.execute(
        text("INSERT INTO modalities (code, name, long_name) VALUES (:code, :name, :long_name)"),
        {"code": "CG", "name": "COURS", "long_name": "COURS GENERAL"},
    )

    # Pondérations autorisées (1.00 en premier : c'est le défaut, id=1) : livrées par le module
    # timetable_preparation (modules/timetable_preparation/data/ref_weighting_coefficients.json).
