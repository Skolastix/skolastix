"""
Consommation de l'assistant, par compte et par jour (quota quotidien, paramètre LLM_DAILY_TOKEN_QUOTA).

Une table brute (pas un modèle ORM) : l'API générique expose tout modèle ORM (generic.py parcourt
Base.registry.mappers), or ce compteur est interne au relais — personne n'a à le modifier depuis
l'interface. Même choix que `ir_modules` (core/modules/state.py). La table est créée par les ajouts
automatiques à l'installation ou à la mise à jour du module.

En base plutôt qu'en mémoire : le quota doit survivre à un redémarrage et valoir pour tous les
processus du serveur (plusieurs workers possibles). Le jour est celui du serveur.
"""
from datetime import date

from sqlalchemy import Column, Date, ForeignKey, Integer, Table, UniqueConstraint, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.models.base import Base, execute_dml

llm_usage = Table(
    "llm_usage",
    Base.metadata,
    Column("id", Integer, primary_key=True),
    Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("day", Date, nullable=False),
    Column("requests", Integer, nullable=False, server_default="0"),
    Column("prompt_tokens", Integer, nullable=False, server_default="0"),
    Column("completion_tokens", Integer, nullable=False, server_default="0"),
    UniqueConstraint("user_id", "day", name="uq_llm_usage_user_day"),
)


def tokens_used(db: Session, user_id: int, day: date | None = None) -> int:
    """Jetons consommés par ce compte ce jour-là (question et réponse comptées)."""
    day = day or date.today()
    row = db.execute(
        select(func.coalesce(llm_usage.c.prompt_tokens + llm_usage.c.completion_tokens, 0))
        .where(llm_usage.c.user_id == user_id, llm_usage.c.day == day)
    ).first()
    return int(row[0]) if row else 0


def record_usage(db: Session, user_id: int, prompt_tokens: int, completion_tokens: int, day: date | None = None) -> None:
    """Ajoute un appel au compteur du jour (créé au premier appel ; deux appels simultanés : le second
    retombe sur la mise à jour)."""
    day = day or date.today()
    increment = {
        "requests": llm_usage.c.requests + 1,
        "prompt_tokens": llm_usage.c.prompt_tokens + int(prompt_tokens or 0),
        "completion_tokens": llm_usage.c.completion_tokens + int(completion_tokens or 0),
    }
    where = (llm_usage.c.user_id == user_id) & (llm_usage.c.day == day)
    if execute_dml(db, update(llm_usage).where(where).values(**increment)).rowcount:
        return
    try:
        with db.begin_nested():
            db.execute(llm_usage.insert().values(
                user_id=user_id, day=day, requests=1,
                prompt_tokens=int(prompt_tokens or 0), completion_tokens=int(completion_tokens or 0),
            ))
    except IntegrityError:
        db.execute(update(llm_usage).where(where).values(**increment))
