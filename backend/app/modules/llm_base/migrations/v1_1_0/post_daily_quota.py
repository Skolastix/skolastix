"""
Version 1.1.0 : quota quotidien de l'assistant par compte. La table `llm_usage` est créée par les
ajouts automatiques ; ce script, joué APRÈS eux (phase `post_`), ajoute le paramètre
LLM_DAILY_TOKEN_QUOTA avec sa valeur par défaut aux bases où le module était déjà installé (une base
neuve le reçoit de post_install).
"""
from sqlalchemy import text


def migrate(db, installed_version):
    from backend.app.modules.llm_base.models.settings import DEFAULT_DAILY_TOKEN_QUOTA, LLM_DAILY_TOKEN_QUOTA

    exists = db.execute(text("SELECT 1 FROM system_settings WHERE key = :key"), {"key": LLM_DAILY_TOKEN_QUOTA}).first()
    if not exists:
        db.execute(text("INSERT INTO system_settings (key, value) VALUES (:key, :value)"),
                   {"key": LLM_DAILY_TOKEN_QUOTA, "value": DEFAULT_DAILY_TOKEN_QUOTA})
