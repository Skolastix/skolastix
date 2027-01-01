"""
Moteur de test partagé par tous les fichiers de `backend/tests/` — SQLite en mémoire par défaut,
PostgreSQL local si la variable d'environnement SKOLASTIX_TEST_DB_BACKEND=postgres est positionnée
(voir architecture.md, compatibilité multi-SGBD). Rejouer toute la suite deux fois (une par
backend) est la façon de vérifier que rien ne dépend implicitement des spécificités de SQLite.

Prérequis PostgreSQL (une fois, en local — pas de CI pour ce chantier, voir architecture.md §16.B) :
    createdb -h /var/run/postgresql skolastix_test
Le rôle "ubuntu" (superutilisateur local, authentification "peer" par socket unix) est utilisé
tel quel, sans mot de passe.

Chaque fichier de test garde son propre fixture `db_session` (create_all/drop_all par test,
scope="function") — ce module ne fabrique que le moteur, pas la session.

Fournit aussi `make_admin_user_override()`, le substitut de `current_db_user` utilisé par les
suites qui appellent l'API via TestClient (voir plus bas).
"""
import os

from fastapi import Depends
from sqlalchemy import create_engine, event
from sqlalchemy.pool import StaticPool

POSTGRES_TEST_URL = "postgresql+psycopg://ubuntu@/skolastix_test?host=/var/run/postgresql"


def is_postgres_backend() -> bool:
    return os.environ.get("SKOLASTIX_TEST_DB_BACKEND") == "postgres"


def foreign_keys_enforced_in_tests() -> bool:
    """
    Le moteur SQLite partagé des tests applique-t-il les clés étrangères ? Non par défaut.

    L'application les fait appliquer à toute connexion SQLite depuis l'audit d'architecture (BACK-7,
    models/base.py). Mais les jeux de données des tests créent des tables vides, sans les lignes de
    référence que les valeurs par défaut des modèles supposent (`Course.modality_id = 1`,
    `weighting_coefficient_id = 1`, seedées par init_db dans une vraie base) : appliquées, les clés
    font échouer quelques centaines de tests sur leur seule préparation. Elles restent donc
    suspendues ici, comme avant, en attendant que ces données de départ soient posées par les tests ;
    `SKOLASTIX_TEST_SQLITE_FOREIGN_KEYS=1` les applique (pour trier ce qu'elles révèlent). Les tests
    qui créent leur propre moteur (fichiers temporaires) les ont, comme l'application, et
    `test_sqlite_connection.py` vérifie les réglages des vraies bases.
    """
    return os.environ.get("SKOLASTIX_TEST_SQLITE_FOREIGN_KEYS") == "1"


def make_test_engine(**engine_kwargs):
    engine_kwargs.pop("connect_args", None)
    engine_kwargs.pop("poolclass", None)
    if is_postgres_backend():
        return create_engine(POSTGRES_TEST_URL, **engine_kwargs)
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        **engine_kwargs,
    )
    if not foreign_keys_enforced_in_tests():
        @event.listens_for(engine, "connect")
        def _foreign_keys_off(dbapi_connection, _connection_record):
            # Après l'écouteur de l'application (models/base.py), qui les a activées.
            dbapi_connection.execute("PRAGMA foreign_keys = OFF")
    return engine


TEST_USER_EMAIL = "tests@skolastix.local"


def make_admin_user_override(get_db_dependency):
    """
    Substitut de `current_db_user` pour les suites qui appellent l'API via TestClient : évite de
    simuler une vraie session instance (cookie signé, fournisseur d'identité) à chaque requête,
    mais pose bien `db.skolastix_user_id` comme le fait la vraie dépendance à la frontière HTTP.

    Une version antérieure retournait simplement `None`, laissant le drapeau absent : ces suites
    s'exécutaient alors en MODE SYSTÈME, moteur de droits entièrement désactivé (voir
    base.py::_apply_access_read_filter). Elles ne validaient donc rien du comportement réel des
    routes vis-à-vis des droits, et obligeaient les vérifications explicites (ex:
    core/access_control.py::require_model_access) à tolérer un drapeau absent plutôt qu'à refuser.

    L'utilisateur posé est un admin complet, via le MÊME amorçage qu'en production
    (`init_db.seed_admin_access`) : ce que les tests existants observent est inchangé — un admin
    voit tout — mais c'est désormais obtenu EN PASSANT par le moteur de droits au lieu de le
    court-circuiter.

    `get_db_dependency` est passé en paramètre plutôt qu'importé : la dépendance à déclarer est
    celle que l'appelant a lui-même substituée dans `app.dependency_overrides`, pour que FastAPI
    réutilise la session de la requête (mise en cache par dépendance) et non une seconde session.
    """
    def override_current_db_user(db=Depends(get_db_dependency)):
        from backend.app.core.init_db import seed_admin_access
        from backend.app.core.models.access import ResGroup
        from backend.app.core.models.user import User

        admin_group = db.query(ResGroup).filter(ResGroup.name == "Admin").first()
        if admin_group is None:
            # Amorçage paresseux : les tables ne sont créées que par la fixture `db_session`, pas
            # au moment où les overrides sont posés. Fait une fois par test, à la 1re requête.
            seed_admin_access(db)
            admin_group = db.query(ResGroup).filter(ResGroup.name == "Admin").first()

        user = db.query(User).filter(User.email == TEST_USER_EMAIL).first()
        if user is None:
            # Le drapeau n'est pas encore posé : création en mode système, jamais bloquée.
            user = User.create(db, {"first_name": "Tests", "last_name": "Automatisés", "email": TEST_USER_EMAIL})
            admin_group.update(db, {"user_ids": [user.id]})
            db.commit()

        db.skolastix_user_id = user.id
        return user

    return override_current_db_user


def seed_standard_timeslot_duration(db, value: str = "30") -> None:
    """
    Pas horaire de la grille (paramètre déclaré par le module timetable_base), posé par les données
    de départ des tests qui ne dépendent pas de l'emploi du temps : sans ce module (suite
    « base_school seul », specs/archive/plan_modularite.md § 5.11), la clé n'existe pas et il n'y a rien à poser.
    """
    from backend.app.core.models.system_setting import SystemSetting
    from backend.app.core.modules import module_manifest

    if module_manifest("timetable_base") is not None:
        SystemSetting.create(db, {"key": "STANDARD_TIMESLOT_DURATION", "value": value})


def drop_sqlite_unique_constraint(engine, table_name: str, constraint_name: str) -> None:
    """
    Retire d'une table SQLite une contrainte d'unicité de table (`CONSTRAINT <nom> UNIQUE (…)`),
    pour reproduire une base créée avant une règle `_unique` (core/models/unique.py) : SQLite ne sait
    pas supprimer une contrainte, la table est recréée d'après sa propre définition, sans la clause.
    """
    import re

    from backend.app.core.models.base import sqlite_foreign_keys_suspended
    from backend.app.core.modules.schema import _rebuild_sqlite_from_master

    clause = re.compile(rf',\s*CONSTRAINT\s+"?{re.escape(constraint_name)}"?\s+UNIQUE\s*\([^)]*\)', re.IGNORECASE)
    with sqlite_foreign_keys_suspended(engine) as connection:
        _rebuild_sqlite_from_master(connection, table_name, lambda sql: clause.subn("", sql, count=1))
        connection.commit()


def postgres_server_available() -> bool:
    """Un serveur PostgreSQL local répond-il (socket unix, rôle courant) ? Pour les tests qui créent
    leur propre base PostgreSQL jetable, à côté de la passe SQLite."""
    try:
        import psycopg
    except ImportError:
        return False
    try:
        with psycopg.connect("dbname=postgres host=/var/run/postgresql", connect_timeout=3):
            return True
    except psycopg.Error:
        return False
