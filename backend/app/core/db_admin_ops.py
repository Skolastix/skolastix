"""
Opérations physiques sur une base de l'instance (créer/dupliquer/sauvegarder/restaurer/supprimer)
— voir architecture.md §20, console d'administration. Séparé de `db_registry.py` (qui ne fait que
mettre en cache des moteurs) : ce module touche le système de fichiers ou lance des sous-processus
(`pg_dump`/`pg_restore`), une responsabilité distincte.
"""
import hashlib
import logging
import os
import secrets
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from backend.app.core import db_registry
from backend.app.core.config import DatabaseBackend, build_database_url, settings
from backend.app.core.i18n import _

logger = logging.getLogger(__name__)


def physical_slug_for_new_database(bare_name: str) -> str:
    """
    Le nom saisi par l'admin est "nu" (ex: "college-jean-jaures") ; le slug physique diffère selon
    le backend — SQLite : identique (nom de fichier) ; PostgreSQL : préfixé (database_prefix), sans
    quoi la base créée ne serait même pas redécouverte ensuite par known_slugs().
    """
    if settings.database.backend == DatabaseBackend.SQLITE:
        return bare_name
    prefix = settings.database.database_prefix
    return bare_name if bare_name.startswith(prefix) else f"{prefix}{bare_name}"


def _assert_valid_slug(slug: str) -> None:
    """Le nom finit dans un chemin de fichier (SQLite) ou dans une commande SQL entre guillemets
    (PostgreSQL) : les routes l'ont déjà validé, ce contrôle n'est qu'un rempart de plus (SEC-2)."""
    if not db_registry.is_valid_slug(slug):
        raise ValueError(_("Nom de base invalide (lettres, chiffres, tirets, underscores uniquement)."))


def _maintenance_engine():
    """Connexion PostgreSQL à la base "postgres" — jamais mise en cache dans db_registry (pas une
    base applicative), utilisée pour les commandes qui ne peuvent pas s'exécuter DANS la base cible
    (CREATE/DROP DATABASE, interdits dans une transaction sur la base elle-même)."""
    return create_engine(build_database_url("postgres"), isolation_level="AUTOCOMMIT")


# --------------------------------------------------------------------------------------------
# Rôle dédié à chaque base (PostgreSQL) — audit d'architecture du 2026-12-29, SEC-3
# --------------------------------------------------------------------------------------------
#
# Une restauration exécute le SQL d'une archive fournie par l'utilisateur. Sous le rôle applicatif
# (qui a CREATEDB et possède toutes les bases), une archive forgée pouvait agir sur toute l'instance.
# Elle s'exécute désormais sous un rôle propre à la base : sans LOGIN, sans CREATEDB, sans
# CREATEROLE, sans super-utilisateur, propriétaire de cette seule base. Le rôle applicatif en est
# membre, ce qui lui permet de le prendre le temps d'un `pg_restore --role=…` et d'accéder ensuite
# à ce que ce rôle possède. Voir architecture.md § 19.F.

_ROLE_PREFIX = "skolastix_db_"
_PG_NAME_MAX = 63   # longueur maximale d'un identifiant PostgreSQL, en octets


class DatabaseRoleUnavailable(RuntimeError):
    """Le rôle dédié d'une base ne peut pas être créé ni pris (rôle applicatif sans CREATEROLE)."""


def database_role_name(slug: str) -> str:
    """`skolastix_db_<base>` ; raccourci avec une empreinte si le nom dépasse 63 octets."""
    name = f"{_ROLE_PREFIX}{slug}"
    if len(name.encode()) <= _PG_NAME_MAX:
        return name
    digest = hashlib.sha256(slug.encode()).hexdigest()[:10]
    return f"{name[:_PG_NAME_MAX - 11]}_{digest}"


def ensure_database_role(conn, slug: str) -> str:
    """
    Crée au besoin le rôle dédié de `slug` et y rend le rôle applicatif membre ; renvoie son nom.
    Lève DatabaseRoleUnavailable si le rôle applicatif n'a pas le droit de le faire (CREATEROLE).
    `conn` : connexion de maintenance (AUTOCOMMIT).
    """
    role = database_role_name(slug)
    try:
        exists = conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = :role"), {"role": role}).first()
        if not exists:
            conn.execute(text(
                f'CREATE ROLE "{role}" NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS'
            ))
        member = conn.execute(text("SELECT pg_has_role(current_user, :role, 'MEMBER')"), {"role": role}).scalar()
        if not member:
            conn.execute(text(f'GRANT "{role}" TO CURRENT_USER'))
    except DBAPIError as error:
        raise DatabaseRoleUnavailable(str(getattr(error, "orig", error))) from error
    return role


def _role_or_none(conn, slug: str) -> Optional[str]:
    """Rôle dédié si le rôle applicatif peut le créer ; sinon None, avec un avertissement (la base
    reste alors au rôle applicatif, comme avant — la restauration, elle, sera refusée)."""
    try:
        return ensure_database_role(conn, slug)
    except DatabaseRoleUnavailable as error:
        logger.warning("Base %s : rôle dédié impossible à créer (le rôle applicatif a-t-il CREATEROLE ?) : %s", slug, error)
        return None


def _drop_database_role(conn, slug: str) -> None:
    """Supprime le rôle dédié d'une base supprimée — sans bruit s'il possède encore des objets
    ailleurs (copie d'une base dupliquée) : il reste alors, inutilisable sans LOGIN."""
    role = database_role_name(slug)
    try:
        conn.execute(text(f'DROP ROLE IF EXISTS "{role}"'))
    except DBAPIError as error:
        logger.info("Rôle %s conservé : %s", role, getattr(error, "orig", error))


def _temporary_name(slug: str, kind: str) -> str:
    """Nom d'une base de travail (restauration, ancienne base pendant l'échange). Le point la met hors
    de SLUG_PATTERN : elle n'apparaît jamais dans la liste des bases (known_slugs), ni pendant
    l'opération, ni si un arrêt brutal l'y laisse."""
    return f"{slug[:40]}.{kind}.{secrets.token_hex(4)}"


def create_database(slug: str):
    """Crée le fichier/la base vide. L'appelant est responsable d'y jouer le schéma ensuite
    (init_db.py::init_prod_data, sur une session ouverte via db_registry.sessionmaker_for(slug))."""
    _assert_valid_slug(slug)
    if settings.database.backend == DatabaseBackend.SQLITE:
        # Fichier vide créé ici, explicitement (un fichier vide est une base SQLite valide) : la
        # base devient ainsi connue (known_slugs), et engine_for, qui refuse d'ouvrir une base
        # inconnue (SEC-2, voir db_registry.engine_for), accepte ensuite de s'y connecter.
        # Auparavant, c'était la première connexion qui créait le fichier à la volée — exactement ce
        # qui permettait à n'importe quelle requête de fabriquer une base. `exist_ok=False` : jamais
        # par-dessus une base existante.
        (db_registry._sqlite_directory() / f"{slug}.db").touch(exist_ok=False)
        return
    engine = _maintenance_engine()
    try:
        with engine.connect() as conn:
            role = _role_or_none(conn, slug)
            owner = f' OWNER "{role}"' if role else ""
            conn.execute(text(f'CREATE DATABASE "{slug}"{owner}'))
    finally:
        engine.dispose()


def backup_database(slug: str) -> Path:
    """Copie cohérente vers un fichier temporaire (l'appelant est responsable de le supprimer après
    l'avoir servi) — jamais un simple `cp`/lecture directe du fichier vivant, qui pourrait capturer
    un état incohérent pendant une écriture concurrente."""
    if settings.database.backend == DatabaseBackend.SQLITE:
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        engine = db_registry.engine_for(slug)
        with engine.connect() as conn:
            conn.execute(text("VACUUM INTO :path"), {"path": tmp.name})
        return Path(tmp.name)

    tmp = tempfile.NamedTemporaryFile(suffix=".dump", delete=False)
    tmp.close()
    _run_pg_dump(slug, Path(tmp.name))
    return Path(tmp.name)


def duplicate_database(source_slug: str, new_slug: str):
    # La copie (VACUUM INTO, CREATE DATABASE … WITH TEMPLATE) crée la nouvelle base, connue dès lors
    # de known_slugs : la suite (nom de la base, voir instance_endpoints) l'ouvre normalement.
    _assert_valid_slug(new_slug)
    if settings.database.backend == DatabaseBackend.SQLITE:
        target_path = db_registry._sqlite_directory() / f"{new_slug}.db"
        engine = db_registry.engine_for(source_slug)
        with engine.connect() as conn:
            conn.execute(text("VACUUM INTO :path"), {"path": str(target_path)})
        return

    # PostgreSQL : CREATE DATABASE ... WITH TEMPLATE exige qu'aucune AUTRE connexion ne soit
    # ouverte sur la base modèle — on libère au moins celles de CE process (best-effort : une
    # connexion externe encore ouverte fera échouer la commande avec un message clair de PostgreSQL,
    # pas un échec silencieux).
    db_registry.dispose(source_slug)
    engine = _maintenance_engine()
    try:
        with engine.connect() as conn:
            role = _role_or_none(conn, new_slug)
            owner = f' OWNER "{role}"' if role else ""
            conn.execute(text(f'CREATE DATABASE "{new_slug}" WITH TEMPLATE "{source_slug}"{owner}'))
    finally:
        engine.dispose()


# Octets de tête d'une sauvegarde valide, par backend — voir assert_restorable().
_SQLITE_MAGIC = b"SQLite format 3\x00"     # en-tête du format de fichier SQLite (16 octets)
_PG_DUMP_MAGIC = b"PGDMP"                  # archive pg_dump au format custom (-Fc), produite par _run_pg_dump


def assert_restorable(uploaded_content: bytes) -> None:
    """
    Refuse tout ce qui n'a pas la tête d'une sauvegarde du backend courant. Lève `ValueError`
    (traduite en 400 par core/error_handlers.py, convention du projet).

    Ce n'est pas une protection contre un attaquant — l'appelant est déjà admin de la base — mais
    contre l'erreur la plus banale et la plus coûteuse : se tromper de fichier. Sans ce contrôle,
    les octets étaient écrits tels quels par-dessus la base ; l'échec ne se manifestait qu'à la
    requête suivante, sur une base devenue illisible et déjà perdue.
    """
    if settings.database.backend == DatabaseBackend.SQLITE:
        expected, label = _SQLITE_MAGIC, "un fichier SQLite"
    else:
        expected, label = _PG_DUMP_MAGIC, "une archive pg_dump (format custom)"
    if not uploaded_content.startswith(expected):
        raise ValueError(
            _("Ce fichier n'est pas {label} : la restauration est refusée avant toute écriture. Utilisez un fichier produit par le bouton « Sauvegarder » de cette console.", label=label)
        )


def restore_database(slug: str, uploaded_content: bytes, *, trusted: bool = False):
    """
    "Annule et remplace" — le contenu actuel de `slug` est intégralement perdu, mais seulement si
    TOUT a réussi (audit d'architecture du 2026-12-29, SEC-3 ; architecture.md § 19.F) :

    1. la sauvegarde est restaurée À CÔTÉ de la base cible (fichier ou base temporaire) ;
    2. PostgreSQL : sous le rôle dédié de la base (`pg_restore --role`), sans propriétaires ni droits
       de l'archive, arrêt à la première erreur ; SQLite : `PRAGMA integrity_check` ;
    3. son schéma est contrôlé (core/restore_check.py) : ni code, ni objet inconnu ;
    4. alors seulement, elle prend la place de la base cible.

    Un échec à n'importe quelle étape laisse la base cible intacte.

    `trusted=True` : sauvegarde faite par le serveur lui-même juste avant une opération qu'il annule
    (mise à niveau des modules, purge) — même déroulé, sans contrôle du schéma (la sauvegarde est
    d'une génération antérieure, par construction) ; sous PostgreSQL, sans rôle dédié si le rôle
    applicatif ne peut pas le créer, pour que l'annulation aboutisse toujours.
    """
    _assert_valid_slug(slug)
    assert_restorable(uploaded_content)
    if settings.database.backend == DatabaseBackend.SQLITE:
        _restore_sqlite(slug, uploaded_content, trusted=trusted)
    else:
        _restore_postgresql(slug, uploaded_content, trusted=trusted)


def _forget_database(slug: str) -> None:
    db_registry.dispose(slug)
    # Base remplacée : son état vis-à-vis des modules sera revérifié (et mis à niveau) au prochain
    # accès — voir core/modules/upgrade.py.
    from backend.app.core.modules.upgrade import forget
    forget(slug)


def _sqlite_check_engine(path: Path):
    """Moteur d'inspection d'un fichier pas encore adopté : lecture seule (`query_only`), et
    `trusted_schema=OFF` comme toute connexion SQLite du processus (models/base.py)."""
    from sqlalchemy import event
    from sqlalchemy.engine import URL
    from sqlalchemy.pool import NullPool

    engine = create_engine(URL.create("sqlite", database=str(path)), poolclass=NullPool)

    @event.listens_for(engine, "connect")
    def _read_only(dbapi_connection, _record):
        dbapi_connection.execute("PRAGMA query_only = ON")

    return engine


def _restore_sqlite(slug: str, content: bytes, *, trusted: bool) -> None:
    from backend.app.core.restore_check import RestoreRefused, verify_restored_schema

    directory = db_registry._sqlite_directory()
    target = directory / f"{slug}.db"
    # Même dossier que la cible (os.replace atomique) ; extension .tmp : jamais vu comme une base.
    candidate = directory / f".{_temporary_name(slug, 'restore')}.tmp"
    try:
        candidate.write_bytes(content)
        engine = _sqlite_check_engine(candidate)
        try:
            with engine.connect() as conn:
                try:
                    result = [row[0] for row in conn.execute(text("PRAGMA integrity_check"))]
                except DBAPIError as error:
                    raise RestoreRefused(_("Sauvegarde refusée : fichier SQLite illisible ({error}). Rien n'a été remplacé.", error=str(getattr(error, "orig", error)))) from error
                if result != ["ok"]:
                    raise RestoreRefused(_("Sauvegarde refusée : fichier SQLite endommagé ({error}). Rien n'a été remplacé.", error="; ".join(map(str, result[:3]))))
                if not trusted:
                    reference_engine = db_registry.engine_for(slug) if target.exists() else None
                    if reference_engine is None:
                        verify_restored_schema(conn, None)
                    else:
                        with reference_engine.connect() as reference:
                            verify_restored_schema(conn, reference)
        finally:
            engine.dispose()
        _forget_database(slug)
        # Un journal resté d'une connexion à l'ancienne base serait rejoué sur la nouvelle.
        for suffix in ("-journal", "-wal", "-shm"):
            Path(f"{target}{suffix}").unlink(missing_ok=True)
        os.replace(candidate, target)
    finally:
        candidate.unlink(missing_ok=True)


def _restore_postgresql(slug: str, content: bytes, *, trusted: bool) -> None:
    from backend.app.core.restore_check import verify_restored_schema

    temporary = _temporary_name(slug, "restore")
    retired = _temporary_name(slug, "old")
    engine = _maintenance_engine()
    try:
        with engine.connect() as conn:
            try:
                role: Optional[str] = ensure_database_role(conn, slug)
            except DatabaseRoleUnavailable as error:
                if not trusted:
                    logger.error("Base %s : restauration refusée, rôle dédié impossible : %s", slug, error)
                    raise ValueError(_(
                        "Restauration impossible : le rôle PostgreSQL de l'application doit pouvoir créer le rôle dédié de la base (droit CREATEROLE). Voir le guide du super-administrateur."
                    )) from error
                logger.warning("Base %s : annulation restaurée sans rôle dédié (%s)", slug, error)
                role = None
            owner = f' OWNER "{role}"' if role else ""
            # template0 : rien de ce qu'un administrateur aurait ajouté à template1 ne s'y glisse.
            conn.execute(text(f'CREATE DATABASE "{temporary}" TEMPLATE template0{owner}'))
        try:
            with tempfile.NamedTemporaryFile(suffix=".dump", delete=True) as tmp:
                tmp.write(content)
                tmp.flush()
                _run_pg_restore(temporary, Path(tmp.name), role=role)
            if not trusted:
                candidate_engine = create_engine(build_database_url(temporary))
                try:
                    with candidate_engine.connect() as candidate, db_registry.engine_for(slug).connect() as reference:
                        verify_restored_schema(candidate, reference)
                finally:
                    candidate_engine.dispose()
            _forget_database(slug)
            with engine.connect() as conn:
                conn.execute(text(f'ALTER DATABASE "{slug}" RENAME TO "{retired}"'))
                try:
                    conn.execute(text(f'ALTER DATABASE "{temporary}" RENAME TO "{slug}"'))
                except Exception:
                    conn.execute(text(f'ALTER DATABASE "{retired}" RENAME TO "{slug}"'))
                    raise
                try:
                    conn.execute(text(f'DROP DATABASE "{retired}"'))
                except DBAPIError as error:
                    # La nouvelle base est en place : l'ancienne, invisible (nom hors SLUG_PATTERN),
                    # reste à supprimer à la main.
                    logger.error("Base %s restaurée ; ancienne base %s non supprimée : %s", slug, retired, error)
        except Exception:
            with engine.connect() as conn:
                try:
                    conn.execute(text(f'DROP DATABASE IF EXISTS "{temporary}"'))
                except DBAPIError:
                    logger.exception("Base temporaire %s non supprimée", temporary)
            raise
    finally:
        engine.dispose()


def delete_database(slug: str):
    _assert_valid_slug(slug)
    db_registry.dispose(slug)
    from backend.app.core.modules.upgrade import forget
    forget(slug)
    if settings.database.backend == DatabaseBackend.SQLITE:
        target_path = db_registry._sqlite_directory() / f"{slug}.db"
        target_path.unlink(missing_ok=True)
        # Fichiers du journal WAL (models/base.py::use_sqlite_wal), normalement effacés à la
        # fermeture de la dernière connexion : une base recréée sous le même nom ne doit pas les
        # rejouer.
        for suffix in ("-wal", "-shm", "-journal"):
            Path(f"{target_path}{suffix}").unlink(missing_ok=True)
        return

    engine = _maintenance_engine()
    try:
        with engine.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{slug}"'))
            _drop_database_role(conn, slug)
    finally:
        engine.dispose()


def _pg_connection_args() -> list[str]:
    cfg = settings.database
    host = cfg.postgresql_host
    args = []
    if host:
        args += ["-h", host]
    if not host.startswith("/"):
        args += ["-p", str(cfg.port)]
    if cfg.user:
        args += ["-U", cfg.user]
    return args


def _pg_env() -> dict:
    import os
    env = os.environ.copy()
    if settings.database.password:
        env["PGPASSWORD"] = settings.database.password
    return env


def _run_pg_dump(slug: str, output_path: Path):
    cmd = ["pg_dump", "-Fc", "-f", str(output_path), *_pg_connection_args(), slug]
    result = subprocess.run(cmd, env=_pg_env(), capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"pg_dump a échoué : {result.stderr}")


def pg_restore_command(database: str, input_path: Path, role: Optional[str]) -> list[str]:
    """
    `--role` : tout le SQL de l'archive s'exécute sous le rôle dédié de la base, jamais sous le rôle
    applicatif ; `--no-owner` : aucun `ALTER … OWNER` de l'archive n'est rejoué (les objets
    appartiennent au rôle qui les crée) ; `--no-privileges` : aucun `GRANT`/`REVOKE` ;
    `--exit-on-error` : arrêt à la première erreur (une archive qui tente de créer une extension,
    un rôle ou une base échoue faute de droits, et la restauration avec elle).
    """
    cmd = ["pg_restore", "--no-owner", "--no-privileges", "--exit-on-error"]
    if role:
        cmd.append(f"--role={role}")
    return [*cmd, "-d", database, *_pg_connection_args(), str(input_path)]


def _run_pg_restore(database: str, input_path: Path, role: Optional[str] = None):
    result = subprocess.run(pg_restore_command(database, input_path, role), env=_pg_env(), capture_output=True, text=True)
    if result.returncode != 0:
        logger.warning("pg_restore a échoué (base %s) : %s", database, result.stderr[-4000:])
        # Le message de pg_restore peut citer le contenu de l'archive : il part au journal, et
        # l'utilisateur reçoit sa dernière ligne, le plus souvent la cause (« permission denied… »).
        last_line = next((line for line in reversed(result.stderr.splitlines()) if line.strip()), "")
        raise ValueError(_("La restauration a échoué, rien n'a été remplacé : {error}", error=last_line[:300]))
