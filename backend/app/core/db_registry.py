"""
Registre des bases de l'instance : découverte (pas de fichier registre à maintenir — voir
architecture.md) et cache des moteurs SQLAlchemy par slug de base.

- SQLite : chaque fichier `*.db` du répertoire `database.directory` = une base, le nom de fichier
  (sans extension) est le slug.
- PostgreSQL : chaque base du serveur dont le nom commence par `database.database_prefix` = une
  base, le nom complet de la base est le slug.

Le cache d'engines est un simple dict en mémoire process : chaque copie du serveur (workers
uvicorn, exécuteur des calculs à part) a le sien. Une base SQLite remplacée (restauration) ou
supprimée par un AUTRE processus est repérée au prochain emprunt d'une connexion du pool
(`_follow_sqlite_file`) : sans cela, ses connexions déjà ouvertes continuaient de lire l'ancien
fichier, et d'y écrire en pure perte (audit d'architecture, BACK-8, entrée 29 du suivi).
"""
import os
import re
from pathlib import Path
from typing import Optional

from sqlalchemy import create_engine, event, exc, text
from sqlalchemy.orm import sessionmaker

from backend.app.core.config import REPO_ROOT, DatabaseBackend, build_database_url, settings
from backend.app.core.errors import AppError, declare_error_code
from backend.app.core.i18n import N_

# Base demandée absente de l'instance, ou en-tête de base manquant (core/database.py::resolve_database) ;
# l'interface renvoie alors au sélecteur de base.
DATABASE_UNKNOWN = declare_error_code("DATABASE_UNKNOWN", 404, N_("Base introuvable."))
DATABASE_REQUIRED = declare_error_code("DATABASE_REQUIRED", 428, N_("Aucune base choisie."))

# Un slug doit rester un identifiant simple : il finit dans un chemin de fichier (SQLite) et dans
# le nom de base d'une URL de connexion (PostgreSQL, voir build_database_url) — jamais de séparateur
# de chemin, jamais de caractère qui aurait un sens dans une DSN. `\A…\Z` plutôt que `^…$` : `$`
# accepte un saut de ligne final (« base\n »), et ce motif sert avec `.match()` un peu partout.
SLUG_PATTERN = re.compile(r"\A[A-Za-z0-9_-]+\Z")

# Nom de la base par défaut pour les usages mono-base restants (voir database.py, solver.py) —
# reproduit le comportement d'avant l'introduction du registre : le fichier s'appelait déjà
# "timetable.db".
DEFAULT_DB_NAME = "timetable"

_engines: dict[str, tuple] = {}
# Slugs dont l'existence a été constatée par la découverte (known_slugs) — distinct de `_engines` :
# le moteur de la base par défaut est créé à l'import de database.py, que sa base existe ou non
# (voir engine_for, `allow_missing`). Un moteur en cache ne prouve donc pas qu'une base existe.
_verified: set[str] = set()


class UnknownDatabaseError(AppError, LookupError):
    """
    Nom de base invalide (hors SLUG_PATTERN) ou absent de l'instance, refusé AVANT toute connexion
    (voir engine_for). Code `NOT_FOUND` (404, core/errors.py). Une route qui la laisse remonter
    a oublié son propre contrôle (`is_known_slug`) : le refus tient quand même, c'est le dernier
    rempart, mais le message ne cite jamais le nom reçu.
    """

    # `NOT_FOUND` et non `DATABASE_UNKNOWN` : ce code-là dit « la base de CET onglet n'existe plus »
    # (resolve_database) et renvoie l'interface au sélecteur de base ; ce dernier rempart peut viser
    # une autre base (console d'instance), où une simple erreur suffit.
    code = "NOT_FOUND"

    def __init__(self, slug: str):
        super().__init__(N_("Base introuvable."))
        self.slug = slug


def _sqlite_directory() -> Path:
    directory = Path(settings.database.sqlite_directory).expanduser()
    if not directory.is_absolute():
        directory = REPO_ROOT / directory
    return directory.resolve()


def is_valid_slug(slug) -> bool:
    """Forme seulement (SLUG_PATTERN) — ne dit rien de l'existence de la base, voir is_known_slug."""
    return isinstance(slug, str) and SLUG_PATTERN.match(slug) is not None


def known_slugs() -> set[str]:
    """
    Bases de l'instance. Un nom hors SLUG_PATTERN n'en fait jamais partie, même si un fichier
    (SQLite) ou une base (PostgreSQL) de ce nom existe : déposé à la main ou créé avant que ce
    contrôle n'existe, il serait ensuite refusé par engine_for, et une seule base inaccessible
    dans la liste faisait échouer toute la console (audit d'architecture, SEC-2).
    """
    cfg = settings.database
    if cfg.backend == DatabaseBackend.SQLITE:
        return {p.stem for p in _sqlite_directory().glob("*.db") if is_valid_slug(p.stem)}

    # PostgreSQL : connexion de maintenance dédiée (base "postgres"), jamais mise en cache dans
    # _engines — ce n'est pas une base applicative.
    maintenance_engine = create_engine(build_database_url("postgres"))
    try:
        with maintenance_engine.connect() as conn:
            rows = conn.execute(
                text("SELECT datname FROM pg_database WHERE datname LIKE :pattern"),
                {"pattern": f"{cfg.database_prefix}%"},
            )
            # Filtre refait en Python : dans LIKE, le `_` du préfixe (« skolastix_ ») est un joker.
            return {
                row[0] for row in rows
                if row[0].startswith(cfg.database_prefix) and is_valid_slug(row[0])
            }
    finally:
        maintenance_engine.dispose()


def is_known_slug(slug: str) -> bool:
    """
    Chemin rapide : un slug dont l'existence a déjà été constatée est accepté sans re-vérifier la
    liste (évite une requête PostgreSQL ou un `glob` du système de fichiers à chaque requête HTTP)
    — la découverte complète (known_slugs()) n'est appelée que pour un slug encore jamais vu par ce
    process. Le cache est `_verified`, pas `_engines` : voir la remarque sur `_verified`.
    """
    if not is_valid_slug(slug):
        return False
    if slug in _verified:
        return True
    if slug in known_slugs():
        _verified.add(slug)
        return True
    return False


def engine_for(slug: str, *, allow_missing: bool = False):
    """
    Moteur SQLAlchemy de la base `slug`, créé au premier appel puis mis en cache.

    Dernier rempart de SEC-2 (audit d'architecture du 2026-12-29) : le nom est validé AVANT de créer
    un moteur — forme (SLUG_PATTERN) puis existence (is_known_slug). Sans ce contrôle, un nom reçu
    d'une route créait un moteur, donc en SQLite un fichier `<nom>.db` dès la première connexion :
    n'importe quelle session authentifiée fabriquait des bases fantômes, et un nom hors motif
    faisait ensuite échouer la liste des bases. Les routes vérifient elles-mêmes le nom avant
    (réponse propre, sans connexion), mais un oubli ne rouvre plus rien.

    `allow_missing=True` : la forme reste vérifiée, pas l'existence. Réservé à un nom CONSTANT dont
    la base peut ne pas encore exister — la base par défaut (database.py), que `init_db`, `init_demo`
    et le premier lancement de l'application de bureau créent justement en s'y connectant. Les
    chemins de la console qui créent une base (création, duplication, restauration) n'en ont pas
    besoin : db_admin_ops crée d'abord le fichier ou la base, qui est alors connue.
    """
    if not is_valid_slug(slug):
        raise UnknownDatabaseError(slug)
    if not allow_missing and not is_known_slug(slug):
        raise UnknownDatabaseError(slug)
    if slug not in _engines:
        connect_args = {"check_same_thread": False} if settings.database.backend == DatabaseBackend.SQLITE else {}
        engine = create_engine(build_database_url(slug), connect_args=connect_args, pool_size=5)
        # SQLite : journal WAL (audit d'architecture, BACK-7) ; les autres réglages de connexion
        # (clés étrangères, attente d'un verrou) valent pour toute connexion, voir models/base.py.
        from backend.app.core.models.base import use_sqlite_wal
        use_sqlite_wal(engine)
        if settings.database.backend == DatabaseBackend.SQLITE:
            _follow_sqlite_file(engine, slug)
        _engines[slug] = (engine, sessionmaker(autocommit=False, autoflush=False, bind=engine))
    return _engines[slug][0]


def _file_identity(path: Path) -> Optional[tuple[int, int]]:
    try:
        stat = os.stat(path)
    except FileNotFoundError:
        return None
    return (stat.st_dev, stat.st_ino)


def _follow_sqlite_file(engine, slug: str) -> None:
    """
    Plusieurs processus (workers, exécuteur des calculs) tiennent chacun des connexions ouvertes sur
    la même base. La restauration remplace le fichier (`os.replace`, db_admin_ops), la suppression
    l'efface : une connexion ouverte avant reste attachée à l'ANCIEN fichier, qui n'a plus de nom.
    Le processus qui fait l'opération vide son propre pool (`dispose`) ; les autres ne le savent pas.

    Chaque connexion note le fichier qu'elle a ouvert (périphérique, inode) ; à chaque emprunt au
    pool, il est comparé au fichier qui porte le nom aujourd'hui (un `stat`, quelques
    microsecondes). Fichier remplacé : la connexion est jetée et le pool en ouvre une neuve
    (`DisconnectionError`), et la base sera revérifiée (mise à niveau des modules) au prochain
    accès. Fichier disparu : base introuvable, sans recréer un fichier vide (une base fantôme).
    Reste hors d'atteinte : une transaction déjà en cours au moment du remplacement.
    """
    path = Path(engine.url.database)

    @event.listens_for(engine, "connect")
    def _remember_file(_dbapi_connection, connection_record):
        connection_record.info["sqlite_file"] = _file_identity(path)

    @event.listens_for(engine, "checkout")
    def _same_file(_dbapi_connection, connection_record, _connection_proxy):
        current = _file_identity(path)
        if current == connection_record.info.get("sqlite_file"):
            return
        from backend.app.core.modules.upgrade import forget
        forget(slug)
        if current is None:
            _verified.discard(slug)
            raise UnknownDatabaseError(slug)
        raise exc.DisconnectionError(f"Base « {slug} » remplacée par un autre processus : nouvelle connexion.")


def sessionmaker_for(slug: str, *, allow_missing: bool = False):
    engine_for(slug, allow_missing=allow_missing)  # valide le nom, crée le couple (engine, sessionmaker) si absent
    return _engines[slug][1]


def slug_for_engine(engine) -> str | None:
    """
    Retrouve le slug d'un moteur déjà enregistré (identité d'objet, pas comparaison d'URL) — utilisé
    par le solveur (voir solver.py) pour retrouver la base d'une session déjà ouverte quand
    l'appelant ne connaît/ne fournit pas explicitement le slug (ex: un appel direct depuis les
    tests, dont le moteur SQLite/PostgreSQL de test n'est de toute façon jamais enregistré ici —
    retourne alors None, l'appelant retombe sur la base par défaut).
    """
    for slug, (eng, _) in _engines.items():
        if eng is engine:
            return slug
    return None


def slug_for_session(db) -> str:
    """Pendant de slug_for_engine() pour une Session déjà ouverte, avec repli sur DEFAULT_DB_NAME."""
    return slug_for_engine(db.bind) or DEFAULT_DB_NAME


def dispose(slug: str):
    # Existence à reconstater ensuite : la base vient peut-être d'être supprimée (delete_database).
    _verified.discard(slug)
    if slug in _engines:
        _engines[slug][0].dispose()
        del _engines[slug]
