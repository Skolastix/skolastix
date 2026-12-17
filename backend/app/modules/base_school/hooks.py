"""Points d'entrée du module base_school (voir core/modules/upgrade.py)."""
from datetime import date

from sqlalchemy import text
from sqlalchemy.orm import Session


def post_install(db: Session):
    # Avec timetable_base, c'est lui qui pose ces réglages, intercalés dans ses propres données
    # initiales : l'ordre d'insertion, donc les identifiants, reste celui d'avant les modules.
    from backend.app.core.modules import module_manifest

    if module_manifest("timetable_base") is None:
        seed_school_settings(db)


def current_school_year() -> str:
    """Millésime de septembre de l'année scolaire en cours (2026 = année 2026-2027)."""
    today = date.today()
    return str(today.year if today.month >= 6 else today.year - 1)


def seed_school_settings(db: Session, include_school_year: bool = True, include_naming: bool = True):
    """
    Réglages du module d'une base neuve : année scolaire, puis nommage automatique des parties de
    classe et des groupes. Une clé déjà présente n'est pas touchée (module ajouté à une base qui a
    déjà ces réglages).
    """
    from backend.app.modules.base_school.models.settings import NAMING_DEFAULTS, SCHOOL_YEAR

    values = []
    if include_school_year:
        # Année scolaire de la base : l'année EN COURS au moment de l'initialisation. Une base vaut
        # pour une année et une seule. Toujours modifiable ensuite depuis « Paramètres système ».
        values.append((SCHOOL_YEAR, current_school_year()))
    if include_naming:
        values.extend(NAMING_DEFAULTS)
    for key, value in values:
        exists = db.execute(text("SELECT 1 FROM system_settings WHERE key = :key"), {"key": key}).first()
        if not exists:
            db.execute(text("INSERT INTO system_settings (key, value) VALUES (:key, :value)"), {"key": key, "value": value})
