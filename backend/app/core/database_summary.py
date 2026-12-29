"""
Résumé d'une base pour le sélecteur de base (voir architecture.md § 16.E, spec.md « Choisir sa
base ») : nom de la base, puis ce que les modules savent y lire — établissements, année scolaire.

Le socle ne connaît ni les établissements ni l'année scolaire (tables et paramètres du module
base_school) : chaque module enregistre une fonction qui complète le résumé
(`register_database_summary`), appelée seulement si le module est actif dans la base lue. Le socle
garde le nom de la base, paramètre système `DATABASE_LABEL`, en lecture seule à l'écran « Paramètres
système » : il est saisi par celui qui crée la base, dans la console d'administration, et modifié au
même endroit (`set_database_label`).

⚠️ Une session par base lue, comme `databases_for_identity` qui fournit la liste : acceptable pour
quelques dizaines de bases ; au-delà, le catalogue d'instance (plan de montée en charge, lot 3)
portera ces informations sans ouvrir les bases.
"""
import logging
from typing import Callable, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.core.i18n import N_
from backend.app.core.models.system_setting import declare_setting, declare_setting_section

logger = logging.getLogger(__name__)

SETTINGS_SECTION_ADMINISTRATION = declare_setting_section("administration", N_("Administration"), sequence=100)
DATABASE_LABEL = declare_setting("DATABASE_LABEL", N_("Nom de la base"), read_only=True, section=SETTINGS_SECTION_ADMINISTRATION,
                                 help=N_("Se modifie depuis la console d'administration."))
DATABASE_LABEL_MAX_LENGTH = 80

SummaryProvider = Callable[[Session, dict], None]
_PROVIDERS: list[tuple[str, SummaryProvider]] = []


def register_database_summary(module: str, provider: SummaryProvider) -> SummaryProvider:
    """
    Enregistre `provider(db, summary)`, qui complète `summary` (dictionnaire) avec ce que le module
    `module` sait lire dans la base `db`. Appelé dans l'ordre d'enregistrement, donc d'import des
    modules : un module qui en étend un autre passe après lui.
    """
    if all(existing is not provider for _module, existing in _PROVIDERS):
        _PROVIDERS.append((module, provider))
    return provider


def read_database_label(db: Session) -> Optional[str]:
    value = db.execute(text("SELECT value FROM system_settings WHERE key = :key"), {"key": DATABASE_LABEL}).scalar()
    return value.strip() if value and value.strip() else None


def set_database_label(db: Session, label: Optional[str]) -> None:
    """
    Écrit le nom de la base (vide : retiré). Écriture directe, sans passer par le modèle : la clé est
    en lecture seule à l'écran, et c'est la console d'administration, au niveau de l'instance, qui
    l'écrit, sans utilisateur de la base.
    """
    cleaned = (label or "").strip()[:DATABASE_LABEL_MAX_LENGTH]
    db.execute(text("DELETE FROM system_settings WHERE key = :key"), {"key": DATABASE_LABEL})
    if cleaned:
        db.execute(text("INSERT INTO system_settings (key, value) VALUES (:key, :value)"), {"key": DATABASE_LABEL, "value": cleaned})


def summarize_database(db: Session, slug: str) -> dict:
    """Résumé de la base ouverte par `db` : `{slug, label, schools, school_year}`."""
    from backend.app.core.modules.activation import inactive_modules

    summary: dict = {"slug": slug, "label": None, "schools": [], "school_year": None}
    try:
        summary["label"] = read_database_label(db)
        inactive = inactive_modules(db)
    except Exception:
        logger.exception("Résumé de la base %s : lecture impossible", slug)
        db.rollback()
        return summary
    for module, provider in _PROVIDERS:
        if module in inactive:
            continue
        try:
            provider(db, summary)
        except Exception:
            # Une base pas encore mise à niveau (table ou colonne absente) ne doit jamais empêcher
            # d'afficher les autres : on garde ce qui a pu être lu.
            logger.exception("Résumé de la base %s : échec du module %s", slug, module)
            db.rollback()
    return summary


def database_summary(slug: str) -> dict:
    """
    Résumé d'une base désignée par son nom technique. MODE SYSTÈME assumé (aucun utilisateur lié à la
    session) : question de portée instance, posée à une base qui n'est pas forcément celle de la
    requête ; seuls des libellés en sortent, à destination d'une identité qui a un compte dans
    cette base (voir `databases_for_identity`).
    """
    from backend.app.core import db_registry

    # Mode système assumé (voir la docstring) : lecture de libellés seulement, pour le sélecteur.
    db = db_registry.sessionmaker_for(slug)()
    try:
        return summarize_database(db, slug)
    finally:
        db.close()
