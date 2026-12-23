"""
Routes du module llm_base sous /api/llm (voir specs/archive/reflexion_integration_llm.md §6.B) :

- `GET /api/llm/status` : configuration de la base (jamais la clé) et droit de l'utilisateur ;
- `POST /api/llm/docs/search`, `GET /api/llm/skills` : base de connaissance (voir plus bas) ;
- `POST /api/llm/chat` : relais vers le fournisseur. Le navigateur n'appelle jamais le fournisseur
  lui-même : il faudrait lui remettre la clé. Le relais ajoute la clé, impose le modèle configuré et
  COMPOSE LE PROMPT SYSTÈME (prompt.py : rôle, périmètre, règles) — un message `system` venu du
  client est refusé, sinon le relais servirait d'accès généraliste au modèle. Il limite le débit par
  utilisateur, applique le quota quotidien de jetons par compte (models/usage.py) et ne journalise que
  des métadonnées, jamais le contenu (qui contient des données personnelles).

Le relais est une route `async` : l'attente du fournisseur n'occupe aucun thread du serveur. Les
paramètres et les droits sont lus dans un thread (accès à la base, synchrone), puis la session est
fermée AVANT l'appel au fournisseur, pour ne pas garder une connexion SQL pendant l'attente.
"""
import json
import logging
import time
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from backend.app.core import db_registry, rate_limit
from backend.app.core.database import current_db_user, get_db
from backend.app.core.i18n import _
from backend.app.modules.llm_base import provider
from backend.app.modules.llm_base.models.usage import record_usage, tokens_used
from backend.app.modules.llm_base.models.user import ASSISTANT_GROUP
from backend.app.modules.llm_base.prompt import ScreenContext, build_system_prompt

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/llm")

# Plafonds du relais (spec §6.B) : requêtes par utilisateur, taille d'une requête.
REQUESTS_PER_MINUTE = 30
MAX_MESSAGES = 200
MAX_TOOLS = 64
MAX_REQUEST_CHARS = 1_500_000


class ChatMessage(BaseModel):
    # Pas de rôle « system » : le prompt système est l'affaire du relais (prompt.py).
    role: Literal["user", "assistant", "tool"]
    content: Optional[Any] = None
    tool_calls: Optional[list[dict]] = None
    tool_call_id: Optional[str] = None
    name: Optional[str] = None


class ChatContext(BaseModel):
    """Ce que l'utilisateur regarde (ligne de contexte du panneau) : une donnée pour le prompt."""
    screen_title: Optional[str] = Field(default=None, max_length=500)
    record_label: Optional[str] = Field(default=None, max_length=500)
    resource: Optional[str] = Field(default=None, max_length=64, pattern=r"^[a-z][a-z0-9_]*$")
    record_id: Optional[int] = None
    language: Literal["fr", "en"] = "fr"


class ChatPayload(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1)
    tools: Optional[list[dict]] = None
    context: ChatContext = Field(default_factory=ChatContext)


def _is_allowed(user) -> bool:
    from backend.app.core.access_control import resolve_effective_group_objects
    return any(group.name == ASSISTANT_GROUP for group in resolve_effective_group_objects(user))


def _is_admin(user) -> bool:
    from backend.app.core.access_control import resolve_effective_group_objects
    return any(group.name == "Admin" for group in resolve_effective_group_objects(user))


def _read_context(db: Session, user) -> tuple[provider.LlmConfig, bool, bool, str]:
    return provider.read_config(db), _is_allowed(user), _is_admin(user), db_registry.slug_for_session(db)


def _read_chat_context(db: Session, user) -> tuple[provider.LlmConfig, bool, str, int, list[tuple[str, str]]]:
    """Tout ce que le relais lit en base avant l'appel : configuration, droit, consommation du jour,
    skills des modules actifs (pour le prompt)."""
    from backend.app.core.modules.activation import inactive_modules
    from backend.app.modules.llm_base.knowledge import list_skills as skills_of

    config, allowed, _is_adm, slug = _read_context(db, user)
    used = tokens_used(db, user.id) if allowed else 0
    skills = [(skill.name, skill.description) for skill in skills_of(inactive_modules(db))] if allowed else []
    return config, allowed, slug, used, skills


def _record(engine, user_id: int, usage: dict) -> None:
    """Compteur du jour, dans une session à part : celle de la requête est fermée avant l'appel."""
    with Session(bind=engine) as db:
        record_usage(db, user_id, usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0)
        db.commit()


@router.get("/status")
async def get_status(db: Session = Depends(get_db), user=Depends(current_db_user)):
    config, allowed, is_admin, _slug = await run_in_threadpool(_read_context, db, user)
    used = await run_in_threadpool(tokens_used, db, user.id) if allowed else 0
    await run_in_threadpool(db.close)
    status = {
        "configured": config.configured,
        "allowed": allowed,
        "is_admin": is_admin,
        "provider": config.provider if config.endpoint else None,
        "model": config.model or None,
        "context_window": None,
        "daily_token_quota": config.daily_token_quota,
        "tokens_used_today": used,
    }
    if config.configured and allowed:
        status["context_window"] = await provider.context_window(config)
    return status


@router.post("/chat")
async def chat(payload: ChatPayload, db: Session = Depends(get_db), user=Depends(current_db_user)):
    config, allowed, slug, used_today, skills = await run_in_threadpool(_read_chat_context, db, user)
    user_id = user.id
    engine = db.get_bind()
    await run_in_threadpool(db.close)

    if not allowed:
        raise HTTPException(status_code=403, detail=_("L'assistant n'est pas ouvert à votre compte : demandez à l'administrateur de la base."))
    if not config.configured:
        raise HTTPException(status_code=409, detail=_("L'assistant n'est pas configuré : renseignez l'adresse, la clé et le modèle dans les paramètres système."))
    if len(payload.messages) > MAX_MESSAGES or len(payload.tools or []) > MAX_TOOLS:
        raise HTTPException(status_code=413, detail=_("Conversation trop longue : effacez-la pour en commencer une nouvelle."))
    if config.daily_token_quota and used_today >= config.daily_token_quota:
        raise HTTPException(status_code=429, detail=_(
            "Vous avez atteint le quota quotidien de l'assistant pour votre compte. Il sera rétabli demain ; "
            "l'administrateur de la base peut le relever dans les paramètres système."))
    context = payload.context
    system_prompt = build_system_prompt(
        ScreenContext(screen_title=context.screen_title, record_label=context.record_label,
                      resource=context.resource, record_id=context.record_id, language=context.language),
        skills, slug,
    )
    messages = [{"role": "system", "content": system_prompt}] + [message.model_dump(exclude_none=True) for message in payload.messages]
    if len(json.dumps(messages, ensure_ascii=False)) + len(json.dumps(payload.tools or [], ensure_ascii=False)) > MAX_REQUEST_CHARS:
        raise HTTPException(status_code=413, detail=_("Conversation trop longue : effacez-la pour en commencer une nouvelle."))

    bucket_key = f"{slug}|{user_id}"
    rate_limit.enforce("llm_chat", bucket_key, limit=REQUESTS_PER_MINUTE, window_seconds=60,
                       message=_("Trop de questions en peu de temps. Réessayez dans une minute."))
    rate_limit.record("llm_chat", bucket_key, limit=REQUESTS_PER_MINUTE, window_seconds=60)

    started = time.monotonic()
    status_code = 200
    usage: dict = {}
    try:
        data = await provider.chat_completion(config, messages, payload.tools)
        usage = data.get("usage") or {}
        await run_in_threadpool(_record, engine, user_id, usage)
        choice = data["choices"][0]
        return {"message": choice["message"], "finish_reason": choice.get("finish_reason"), "usage": usage}
    except provider.ProviderError as error:
        status_code = error.status_code
        raise HTTPException(status_code=error.status_code, detail=error.message)
    finally:
        # Métadonnées seulement : jamais le contenu des échanges (données personnelles).
        logger.info(
            "Assistant : base=%s utilisateur=%s fournisseur=%s modèle=%s messages=%d outils=%d "
            "jetons=%s/%s durée=%.1fs statut=%d",
            slug, user_id, config.provider, config.model, len(messages), len(payload.tools or []),
            usage.get("prompt_tokens", "?"), usage.get("completion_tokens", "?"),
            time.monotonic() - started, status_code,
        )


# --------------------------------------------------------------------------------------------
# Skills et documentation (spec §6.H, §6.K) — rien de la base : ni données, ni droits d'objet.
# --------------------------------------------------------------------------------------------

def _require_assistant(db: Session, user) -> frozenset:
    from backend.app.core.modules.activation import inactive_modules
    if not _is_allowed(user):
        raise HTTPException(status_code=403, detail=_("L'assistant n'est pas ouvert à votre compte : demandez à l'administrateur de la base."))
    return inactive_modules(db)


@router.get("/skills")
def list_skills(db: Session = Depends(get_db), user=Depends(current_db_user)):
    from backend.app.modules.llm_base.knowledge import list_skills as skills_of
    inactive = _require_assistant(db, user)
    return [{"name": skill.name, "description": skill.description, "module": skill.module} for skill in skills_of(inactive)]


@router.get("/skills/{name}")
def get_skill(name: str, db: Session = Depends(get_db), user=Depends(current_db_user)):
    from backend.app.modules.llm_base.knowledge import get_skill as skill_named
    skill = skill_named(name, _require_assistant(db, user))
    if skill is None:
        raise HTTPException(status_code=404, detail=_("Procédure inconnue : {name}.", name=name))
    return {"name": skill.name, "description": skill.description, "module": skill.module, "content": skill.content}


class DocsQuery(BaseModel):
    query: str = Field(max_length=2000)


# POST, et non GET : la recherche est rédigée par le modèle à partir de la question (elle peut citer
# un nom) ; dans l'URL, elle serait recopiée par le journal d'accès du serveur et par tout proxy, alors
# que rien du contenu des échanges ne doit être journalisé.
@router.post("/docs/search")
def search_docs(payload: DocsQuery, db: Session = Depends(get_db), user=Depends(current_db_user)):
    from backend.app.modules.llm_base.knowledge import search_documentation
    inactive = _require_assistant(db, user)
    query = payload.query.strip()[:500]
    passages = search_documentation(query, inactive) if query else []
    return {"query": query, "passages": passages}
