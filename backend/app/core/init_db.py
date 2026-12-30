import argparse
import json
from datetime import date

from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.core.database import SessionLocal, engine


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
    import backend.app.core.models  # noqa: F401
    from backend.app.core.models.base import Base, TransientModel
    from backend.app.core.modules import load_modules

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
    # cette liste (voir specs/archive/plan_modularite.md § 7.1, référence stable).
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


def drop_existing_tables(target_engine) -> None:
    """
    Supprime toutes les tables de la base, y compris celles qu'aucun modèle ne déclare plus :
    restes d'anciens schémas (`student_class_parts`, `course_classrooms`, `missions`…, trouvés dans
    une base de développement le 2026-12-30). `Base.metadata.drop_all()` seul ne supprime que les
    tables des modèles ; une table orpheline qui référence encore l'une d'elles en cascade
    (`students`, `courses`…) faisait alors échouer sa suppression, et la réinitialisation s'arrêtait au milieu,
    base à moitié vidée. Les tables sont lues par réflexion et supprimées dans l'ordre de leurs clés
    étrangères ; `Base.metadata.drop_all()` passe ensuite pour ce que la réflexion ne voit pas (types
    énumérés de PostgreSQL).
    """
    from sqlalchemy import MetaData

    from backend.app.core.models.base import Base

    existing = MetaData()
    existing.reflect(bind=target_engine)
    existing.drop_all(bind=target_engine)
    Base.metadata.drop_all(bind=target_engine)


def init_prod_data(slug: str = None):
    """
    Initialise le schéma et les données de référence communes à TOUTE base de production
    Skolastix : réglages système globaux (system_settings) et tables de référence RH en texte
    libre (ref_*). Aucune donnée d'établissement, de matière, d'enseignant ou de cours ici —
    c'est un socle générique, valable pour n'importe quel établissement réel. Le jeu d'essai de
    démonstration (backend/app/demo/init_demo.py) appelle cette fonction en premier, avant
    d'ajouter par-dessus tout son propre contenu.

    `slug` : cible une base précise via le registre multi-base (voir db_registry.py) — utilisé par
    la console d'administration lors de la création d'une nouvelle base (architecture.md §20). Sans
    lui (par défaut), cible la base par défaut mono-base historique (`DEFAULT_DB_NAME`,
    "timetable") — comportement inchangé pour le script CLI (`python -m backend.app.core.init_db`).
    """
    print(f"[INIT DB] Initialisation du schéma et des données de référence de production{f' (base {slug})' if slug else ''}...")
    import backend.app.core.models
    from backend.app.core.models.base import Base

    if slug:
        from backend.app.core import db_registry
        target_engine = db_registry.engine_for(slug)
        target_session_local = db_registry.sessionmaker_for(slug)
    else:
        target_engine = engine
        target_session_local = SessionLocal

    # Recréer toutes les tables pour repartir à blanc
    drop_existing_tables(target_engine)
    Base.metadata.create_all(bind=target_engine)

    # Installation de tous les modules de l'instance dans cette base neuve (voir
    # core/modules/upgrade.py) : données initiales et post_install de chaque module — pour le bloc
    # provisoire, modules/timetable_base/hooks.py::seed_reference_data —, puis groupes et droits (Admin, Consultation,
    # security.json des modules) et versions dans ir_modules.
    from backend.app.core.modules.upgrade import install_new_database
    try:
        install_new_database(target_session_local)
    except Exception as e:
        # Jamais de base à moitié installée : elle passerait ensuite pour une base d'avant les
        # modules (table ir_modules vide) et resterait sans ses données initiales.
        Base.metadata.drop_all(bind=target_engine)
        print(f"[INIT DB ERREUR] Échec de l'initialisation : {e}")
        raise e
    print("[INIT DB] Succès ! Schéma créé, réglages système, tables de référence RH et droits Admin/Consultation initialisés.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Initialisation d'une base de données de production Skolastix (schéma + réglages système + tables de référence RH). Pour un jeu de démonstration complet, voir backend/app/demo/init_demo.py.")
    parser.parse_args()
    init_prod_data()
