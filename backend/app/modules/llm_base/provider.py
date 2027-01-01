"""
Client du fournisseur de modèle de langage (interface compatible OpenAI), utilisé par le relais
/api/llm/chat (voir routes.py et specs/archive/reflexion_integration_llm.md §6.B).

Tout est asynchrone : une réponse du modèle prend de une à plusieurs dizaines de secondes, et l'attendre
dans un thread du serveur (routes `def`) bloquerait le reste de l'API dès quelques conversations
simultanées. Le client HTTP est partagé d'un appel à l'autre, pour garder la connexion ouverte.

La clé ne quitte jamais le serveur : elle est lue dans les paramètres système de la base, ajoutée à la
requête ici, et n'apparaît dans aucun journal.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
from dataclasses import dataclass
from typing import Any, Optional
from urllib.parse import urlparse

import httpx

from backend.app.core.i18n import _
from backend.app.core.outbound import AsyncGuardedTransport, BlockedDestination, host_allowed, url_host

logger = logging.getLogger(__name__)

# Délais : la réponse d'un grand modèle peut prendre plus d'une minute avec des outils.
REQUEST_TIMEOUT_SECONDS = 120.0
MODELS_TIMEOUT_SECONDS = 5.0

# Fenêtre de contexte retenue quand le fournisseur ne la publie pas (valeur prudente).
DEFAULT_CONTEXT_WINDOW = 32_768
_CONTEXT_CACHE_SECONDS = 3600


@dataclass(frozen=True)
class LlmConfig:
    endpoint: str
    api_key: str
    model: str
    # Jetons par compte et par jour ; 0 = sans plafond (paramètre LLM_DAILY_TOKEN_QUOTA).
    daily_token_quota: int = 0

    @property
    def configured(self) -> bool:
        return bool(self.endpoint and self.api_key and self.model)

    @property
    def provider(self) -> str:
        """Nom lisible du fournisseur (« Albert » pour la plateforme de la DINUM, l'hôte sinon)."""
        host = urlparse(self.endpoint).netloc
        if host.endswith("etalab.gouv.fr") or host.endswith("numerique.gouv.fr"):
            return "Albert"
        return host


def read_config(db) -> LlmConfig:
    from backend.app.core.models.system_setting import SystemSetting
    from backend.app.modules.llm_base.models.settings import (
        DEFAULT_DAILY_TOKEN_QUOTA,
        LLM_API_KEY,
        LLM_DAILY_TOKEN_QUOTA,
        LLM_ENDPOINT,
        LLM_MODEL,
    )

    def value(key: str) -> str:
        return (SystemSetting.get_system_setting_value(db, key) or "").strip()

    # Paramètre absent ou vide : la valeur par défaut, jamais « sans plafond » par accident.
    quota = value(LLM_DAILY_TOKEN_QUOTA) or DEFAULT_DAILY_TOKEN_QUOTA
    return LlmConfig(endpoint=value(LLM_ENDPOINT).rstrip("/"), api_key=value(LLM_API_KEY), model=value(LLM_MODEL),
                     daily_token_quota=int(quota) if quota.isdigit() else int(DEFAULT_DAILY_TOKEN_QUOTA))


class ProviderError(Exception):
    """Échec du fournisseur, traduit en message pour l'utilisateur et en code HTTP du relais."""

    def __init__(self, status_code: int, message: str, provider_status: Optional[int] = None):
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.provider_status = provider_status


def endpoint_allowed(endpoint: str) -> bool:
    """L'hôte de cette adresse figure-t-il dans `llm_base.allowed_hosts` (config.py) ?"""
    from backend.app.modules.llm_base.config import llm_instance_config

    host = url_host(endpoint)
    return host is not None and host_allowed(host, llm_instance_config().allowed_hosts)


def allowed_hosts_label() -> str:
    from backend.app.modules.llm_base.config import llm_instance_config

    return ", ".join(llm_instance_config().allowed_hosts) or "—"


def _assert_endpoint_allowed(config: LlmConfig) -> None:
    """Revérifié à chaque appel : une adresse enregistrée avant la liste blanche, ou retirée de
    celle-ci depuis, n'est plus contactée."""
    if not endpoint_allowed(config.endpoint):
        logger.warning("Assistant : fournisseur hors de llm_base.allowed_hosts refusé (%s)", url_host(config.endpoint))
        raise ProviderError(502, _("Ce fournisseur n'est pas autorisé sur cette instance : choisissez-en un autre dans les paramètres système de l'assistant."))


# Un client par boucle d'événements (une seule en production, celle d'uvicorn) : un client httpx ne
# peut pas servir dans une autre boucle que celle où il a ouvert ses connexions.
_client: Optional[httpx.AsyncClient] = None
_client_loop: Optional[asyncio.AbstractEventLoop] = None
_transport: Optional[httpx.AsyncBaseTransport] = None


def set_transport_for_tests(transport: Optional[httpx.AsyncBaseTransport]) -> None:
    """Remplace le réseau par un faux fournisseur (tests) ; `None` rétablit le réseau."""
    global _client, _transport
    _transport = transport
    _client = None


def _get_client() -> httpx.AsyncClient:
    global _client, _client_loop
    loop = asyncio.get_running_loop()
    if _client is None or _client_loop is not loop:
        # Transport gardé : connexion seulement vers une adresse publique, vérifiée après résolution
        # DNS (core/outbound.py), sauf décision contraire du super-administrateur.
        from backend.app.modules.llm_base.config import llm_instance_config

        transport = _transport or AsyncGuardedTransport(allow_private=llm_instance_config().allow_private_addresses)
        _client = httpx.AsyncClient(transport=transport, timeout=httpx.Timeout(REQUEST_TIMEOUT_SECONDS, connect=10.0))
        _client_loop = loop
    return _client


async def close_client() -> None:
    global _client, _client_loop
    if _client is not None:
        await _client.aclose()
        _client = None
        _client_loop = None


def _headers(config: LlmConfig) -> dict:
    return {"Authorization": f"Bearer {config.api_key}", "Content-Type": "application/json"}


MAX_REASON_CHARS = 300


def provider_reason(response: httpx.Response, config: LlmConfig) -> Optional[str]:
    """
    La raison d'un refus, telle que le fournisseur la donne (« This model is unavailable for free…
    use this slug instead: … ») : souvent la seule indication utile pour corriger un paramètre. Lue
    dans les formes courantes — OpenAI et OpenRouter (`error.message`, et `error.metadata.raw` pour
    l'erreur d'un fournisseur en amont), FastAPI et Albert (`detail`), ou `message` —, ramenée à une
    ligne courte, jamais du HTML (page d'erreur d'un proxy), et la clé d'accès toujours retirée.
    """
    try:
        body = response.json()
    except ValueError:
        body = None
    reason = None
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict):
            raw = (error.get("metadata") or {}).get("raw") if isinstance(error.get("metadata"), dict) else None
            reason = raw if isinstance(raw, str) and raw.strip() else error.get("message")
        elif isinstance(error, str):
            reason = error
        if not reason:
            detail = body.get("detail")
            if isinstance(detail, list):
                detail = "; ".join(str(item.get("msg", item)) if isinstance(item, dict) else str(item) for item in detail)
            reason = detail if isinstance(detail, str) else body.get("message")
    elif body is None:
        text = response.text.strip()
        reason = text if text and not text.startswith("<") else None
    if not isinstance(reason, str):
        return None
    reason = " ".join(reason.split())
    if config.api_key:
        reason = reason.replace(config.api_key, "…")
    # Toute autre chaîne qui ressemble à une clé (jeton Bearer, clé « sk-… »).
    reason = re.sub(r"(?i)\b(bearer\s+)?sk-[A-Za-z0-9_-]{8,}", "…", reason)
    if len(reason) > MAX_REASON_CHARS:
        reason = reason[:MAX_REASON_CHARS - 1] + "…"
    return reason or None


def _error_for_status(status: int) -> ProviderError:
    if status in (401, 403):
        error = ProviderError(502, _("Le fournisseur refuse la clé d'accès : vérifiez le paramètre système de la clé."), status)
    elif status == 404:
        error = ProviderError(502, _("Le fournisseur ne connaît pas ce modèle ou cette adresse : vérifiez les paramètres système de l'assistant."), status)
    elif status == 429:
        error = ProviderError(429, _("Le quota du fournisseur est atteint. Réessayez dans quelques minutes."), status)
    else:
        error = ProviderError(502, _("Le fournisseur a répondu par une erreur ({status}). Réessayez plus tard.", status=status), status)
    return error


async def chat_completion(config: LlmConfig, messages: list[dict], tools: Optional[list[dict]] = None) -> dict:
    """Une requête de complétion ; renvoie la réponse du fournisseur (format OpenAI)."""
    _assert_endpoint_allowed(config)
    body: dict[str, Any] = {"model": config.model, "messages": messages}
    if tools:
        body["tools"] = tools
        # Explicite : certains modèles d'Albert n'appellent aucun outil sans cette valeur.
        body["tool_choice"] = "auto"
    try:
        try:
            response = await _get_client().post(f"{config.endpoint}/chat/completions", json=body, headers=_headers(config))
        except (httpx.RemoteProtocolError, httpx.ConnectError):
            # Connexion gardée ouverte que le fournisseur a fermée entre-temps (inactivité), ou refus
            # passager : une seule nouvelle tentative, sur une connexion neuve.
            response = await _get_client().post(f"{config.endpoint}/chat/completions", json=body, headers=_headers(config))
    except httpx.TimeoutException:
        raise ProviderError(504, _("Le fournisseur n'a pas répondu à temps. Réessayez, ou posez une question plus simple."))
    except BlockedDestination as error:
        logger.warning("Assistant : connexion refusée vers %s (%s)", url_host(config.endpoint), error)
        raise ProviderError(502, _("L'adresse du fournisseur mène à un réseau interne : connexion refusée."))
    except httpx.HTTPError:
        raise ProviderError(502, _("Le fournisseur est injoignable : vérifiez l'adresse dans les paramètres système de l'assistant."))
    if response.status_code >= 400:
        # La raison donnée par le fournisseur part au journal, jamais dans le message affiché : il
        # reprenait le texte de la réponse, ce qui faisait de l'assistant une sonde du réseau
        # (SEC-4). Le journal, lui, la garde pour qui administre l'instance.
        logger.warning("Assistant : le fournisseur %s a répondu %s : %s", url_host(config.endpoint),
                       response.status_code, provider_reason(response, config) or "(sans motif lisible)")
        raise _error_for_status(response.status_code)
    try:
        data = response.json()
        data["choices"][0]["message"]
    except (ValueError, KeyError, IndexError, TypeError):
        raise ProviderError(502, _("Réponse du fournisseur illisible."))
    return data


_context_cache: dict[tuple[str, str], tuple[float, int]] = {}

# Noms sous lesquels les fournisseurs publient la longueur de contexte d'un modèle (/v1/models).
_CONTEXT_KEYS = ("max_context_length", "max_model_len", "context_length", "context_window", "max_input_tokens")


async def context_window(config: LlmConfig) -> int:
    """
    Fenêtre de contexte du modèle configuré, lue dans la liste des modèles du fournisseur quand il la
    publie (mise en cache une heure), sinon une valeur prudente. Sert au budget de taille des
    résultats d'outils (spec §6.D).
    """
    if not endpoint_allowed(config.endpoint):
        return DEFAULT_CONTEXT_WINDOW
    key = (config.endpoint, config.model)
    cached = _context_cache.get(key)
    now = time.monotonic()
    if cached and now - cached[0] < _CONTEXT_CACHE_SECONDS:
        return cached[1]
    window = DEFAULT_CONTEXT_WINDOW
    try:
        response = await _get_client().get(f"{config.endpoint}/models", headers=_headers(config), timeout=MODELS_TIMEOUT_SECONDS)
        if response.status_code < 400:
            for model in response.json().get("data", []):
                names = {model.get("id")} | set(model.get("aliases") or [])
                if config.model in names:
                    for name in _CONTEXT_KEYS:
                        if isinstance(model.get(name), int) and model[name] > 0:
                            window = model[name]
                            break
                    break
    except (httpx.HTTPError, ValueError, AttributeError, TypeError):
        pass
    _context_cache[key] = (now, window)
    return window


def reset_caches_for_tests() -> None:
    _context_cache.clear()
