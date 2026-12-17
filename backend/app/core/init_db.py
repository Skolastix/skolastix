import argparse
import json
from datetime import date
from sqlalchemy import text
from sqlalchemy.orm import Session
from backend.app.core.database import engine, SessionLocal


def _all_transient_model_subclasses(cls):
    """Même parcours récursif que generic.py::get_all_transient_models — dupliqué ici plutôt
    qu'importé pour ne pas faire dépendre init_db.py (bas niveau) du module API (haut niveau)."""
    subclasses = set(cls.__subclasses__())
    return subclasses.union(s for c in subclasses for s in _all_transient_model_subclasses(c))


def _all_tablenames() -> list:
    """
    Toutes les tables connues — ORM réelles (Base.registry.mappers, comme MODEL_MAP dans
    generic.py) ET ressources virtuelles (TransientModel, jamais dans Base.registry.mappers, qui ne
    connaît que les classes mappées sur une vraie table) — factorisé entre seed_admin_access et
    seed_readonly_access ci-dessous, qui n'en diffèrent que par les droits accordés.

    ⚠️ Trouvé en vérifiant le menu réel (pas seulement via pytest) : oublier les TransientModel ici
    aurait rendu invisibles, même pour Admin, deux entrées de menu existantes (génération des cours,
    synthèse TRMD) dès que le filtrage par droits du menu est devenu actif — les deux reposent sur
    un TransientModel (WizardCourseGeneration/TrmdLine), jamais une vraie table.
    """
    from backend.app.core.modules import load_modules
    from backend.app.models.base import Base, TransientModel
    import backend.app.models  # noqa: F401

    # Tous les modèles, extensions et assistants des modules de l'instance (voir core/modules/) :
    # ce sont les __init__.py des modules qui disent quoi importer, comme pour l'API générique.
    load_modules()

    tablenames = [mapper.class_.__tablename__ for mapper in Base.registry.mappers if getattr(mapper.class_, "__tablename__", None)]
    tablenames += [
        sub.__tablename__ for sub in _all_transient_model_subclasses(TransientModel)
        if getattr(sub, "__tablename__", None)
    ]
    # Ordre alphabétique : les deux sources ci-dessus sont des ensembles, dont l'ordre change d'un
    # démarrage à l'autre — et avec lui la numérotation des lignes de droits créées à partir de
    # cette liste (voir plan_modularite.md § 7.1, référence stable).
    return sorted(tablenames)


def seed_admin_access(db: Session):
    """
    Groupe "Admin" et droits complets sur TOUS les modèles de tous les modules chargés (tables ET
    ressources virtuelles), calculés par la synchronisation des droits des modules (voir
    core/modules/security.py, architecture.md § 28.C) — rien à faire pour un nouveau modèle, et le
    test dédié (test_access_control.py) échoue si un modèle est absent.

    Ne pose QUE le groupe Admin : appelable sur n'importe quelle session, y compris une session de
    test isolée qui n'a besoin que d'un administrateur. Une base réelle reçoit tous ses groupes à
    l'installation des modules (init_prod_data → install_new_database).
    """
    from backend.app.core.modules.security import ADMIN, sync_rights

    sync_rights(db, only_groups={ADMIN})
    db.commit()


def _core_security_overrides() -> list:
    from backend.app.core.modules.security import CORE_SECURITY_FILE

    return json.loads(CORE_SECURITY_FILE.read_text(encoding="utf-8")).get("override", [])


# Tables de gestion des comptes/groupes/droits/connexions SSO — fermées au groupe "Consultation" : un
# simple consultant en lecture seule sur tout le reste de la base ne doit PAS pouvoir lister les
# comptes, leurs emails, ni la configuration des droits. Aucune ligne ir_model_access pour ces tables
# → aucun accès du tout (même principe "aucune ligne = aucun accès" que pour tout autre modèle, voir
# access_control.py). Déclarées par le socle dans core/security.json (override à droits vides) ;
# recalculées ici pour les appelants historiques.
SECURITY_SENSITIVE_TABLENAMES = {
    o["model"] for o in _core_security_overrides() if o["group"] == "Consultation" and not o.get("perms")
}

# Domaine de lecture restreinte pour certains modèles, même au sein du groupe "Consultation" :
# custom_filters (voir models/custom_filter.py) ne doit exposer à un consultant que SES filtres ou
# les filtres marqués "partagé" par leur auteur. Déclaré lui aussi dans core/security.json.
READONLY_CUSTOM_DOMAINS = {
    o["model"]: json.dumps(o["domain"]) for o in _core_security_overrides()
    if o["group"] == "Consultation" and o.get("perms") and o.get("domain") is not None
}


def seed_readonly_access(db: Session):
    """
    Groupe "Consultation" et droits de LECTURE SEULE sur tous les modèles, à l'exception de
    SECURITY_SENSITIVE_TABLENAMES ci-dessus, avec le domaine de READONLY_CUSTOM_DOMAINS — même
    calcul que seed_admin_access (synchronisation des droits des modules), pour ce seul groupe.
    """
    from backend.app.core.modules.security import CONSULTATION, sync_rights

    sync_rights(db, only_groups={CONSULTATION})
    db.commit()


def init_prod_data(slug: str = None):
    """
    Initialise le schéma et les données de référence communes à TOUTE base de production
    Klepsydrix : réglages système globaux (system_settings) et tables de référence RH en texte
    libre (ref_*). Aucune donnée d'établissement, de matière, d'enseignant ou de cours ici —
    c'est un socle générique, valable pour n'importe quel établissement réel. Le jeu d'essai de
    démonstration (backend/app/core/init_demo.py) appelle cette fonction en premier, avant
    d'ajouter par-dessus tout son propre contenu.

    `slug` : cible une base précise via le registre multi-base (voir db_registry.py) — utilisé par
    la console d'administration lors de la création d'une nouvelle base (architecture.md §20). Sans
    lui (par défaut), cible la base par défaut mono-base historique (`DEFAULT_DB_NAME`,
    "timetable") — comportement inchangé pour le script CLI (`python -m backend.app.core.init_db`).
    """
    print(f"[INIT DB] Initialisation du schéma et des données de référence de production{f' (base {slug})' if slug else ''}...")
    from backend.app.models.base import Base
    import backend.app.models

    if slug:
        from backend.app.core import db_registry
        target_engine = db_registry.engine_for(slug)
        target_session_local = db_registry.sessionmaker_for(slug)
    else:
        target_engine = engine
        target_session_local = SessionLocal

    # Recréer toutes les tables pour repartir à blanc
    Base.metadata.drop_all(bind=target_engine)
    Base.metadata.create_all(bind=target_engine)

    # Installation de tous les modules de l'instance dans cette base neuve (voir
    # core/modules/upgrade.py) : données initiales et post_install de chaque module — pour le bloc
    # provisoire, seed_reference_data() ci-dessous —, puis groupes et droits (Admin, Consultation,
    # security.json des modules) et versions dans ir_modules.
    from backend.app.core.modules.upgrade import install_new_database
    try:
        install_new_database(target_session_local)
    except Exception as e:
        print(f"[INIT DB ERREUR] Échec de l'initialisation : {e}")
        raise e
    print("[INIT DB] Succès ! Schéma créé, réglages système, tables de référence RH et droits Admin/Consultation initialisés.")


def seed_reference_data(db: Session):
    """
    Réglages système et tables de référence d'une base neuve — `post_install` du bloc provisoire
    `timetable_base` (voir modules/timetable_base/hooks.py), joué une seule fois, à l'installation.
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

    # Pondérations autorisées (voir RefWeightingCoefficient, docstring). 1.00 est insérée EN
    # PREMIER à dessein : Course/CourseTeacherWeighting/MefService/Service.
    # weighting_coefficient_id valent tous 1 par défaut, et doivent donc pointer vers 1.00.
    weighting_coefficients_data = [1.00, 0.25, 0.5, 0.75, 1.25, 1.5]
    # Leur conformité STS-web (is_sts_compliant) est posée par le module timetable_french
    # (modules/timetable_french/data/ref_weighting_coefficients.json).
    for value in weighting_coefficients_data:
        db.execute(
            text("INSERT INTO ref_weighting_coefficients (weighting_coefficient) VALUES (:value)"),
            {"value": value},
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Initialisation d'une base de données de production Klepsydrix (schéma + réglages système + tables de référence RH). Pour un jeu de démonstration complet, voir backend/app/core/init_demo.py.")
    parser.parse_args()
    init_prod_data()
