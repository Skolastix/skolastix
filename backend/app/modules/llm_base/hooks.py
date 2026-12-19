"""Points d'entrée du module llm_base (voir core/modules/upgrade.py)."""
from sqlalchemy import text
from sqlalchemy.orm import Session


def post_install(db: Session):
    """Paramètres d'une base neuve (Albert, clé vide) et groupe « Assistant » pour tous les comptes."""
    from backend.app.core.modules.security import sync_rights
    from backend.app.models.user import User
    from backend.app.modules.llm_base.models.settings import DEFAULTS
    from backend.app.modules.llm_base.models.user import ASSISTANT_GROUP, add_to_assistant_group

    for key, value in DEFAULTS:
        exists = db.execute(text("SELECT 1 FROM system_settings WHERE key = :key"), {"key": key}).first()
        if not exists:
            db.execute(text("INSERT INTO system_settings (key, value) VALUES (:key, :value)"), {"key": key, "value": value})
    # Les groupes des modules ne sont écrits qu'après post_install (upgrade.py, étape 4) : celui-ci
    # l'est tout de suite, pour y ranger les comptes existants. L'étape 4 le retrouvera par son nom.
    sync_rights(db, only_groups={ASSISTANT_GROUP})
    add_to_assistant_group(db, db.query(User).all())
