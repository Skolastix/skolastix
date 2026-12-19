"""
Relais de l'assistant (/api/llm, lot 1 de specs/reflexion_integration_llm.md) : configuration, droits,
relais vers un faux fournisseur, erreurs, journal sans contenu, installation du module.
"""
import json
import logging

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend.app.core import rate_limit
from backend.app.core.database import current_db_user, get_db
from backend.app.main import app
from backend.app.models.base import Base
from backend.app.models.system_setting import SystemSetting
from backend.app.modules.llm_base import provider, routes
from backend.app.modules.llm_base.models.settings import ALBERT_ENDPOINT, LLM_API_KEY, LLM_ENDPOINT, LLM_MODEL
from backend.tests.db_test_utils import TEST_USER_EMAIL, make_admin_user_override, make_test_engine

pytestmark = pytest.mark.requires_modules("llm_base")

SECRET = "sk-albert-test-0123456789abcdef"
test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
client = TestClient(app)


def override_get_db():
    db = TestSessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


class FakeProvider:
    """Faux fournisseur compatible OpenAI : enregistre les requêtes, répond ce qu'on lui dit."""

    def __init__(self):
        self.requests: list[httpx.Request] = []
        self.status = 200
        self.reply = {"role": "assistant", "content": "Bonjour."}
        self.models = {"data": [{"id": "openai/gpt-oss-120b", "aliases": ["openweight-large"], "max_context_length": 128000}]}
        self.raise_timeout = False

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.raise_timeout:
            raise httpx.ReadTimeout("trop long", request=request)
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json=self.models)
        if self.status != 200:
            return httpx.Response(self.status, json={"detail": "erreur"})
        return httpx.Response(200, json={
            "choices": [{"message": self.reply, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 3},
        })

    def last_body(self) -> dict:
        return json.loads(self.requests[-1].content)


@pytest.fixture
def fake():
    fake_provider = FakeProvider()
    provider.set_transport_for_tests(httpx.MockTransport(fake_provider.handler))
    provider.reset_caches_for_tests()
    rate_limit.reset_all()
    yield fake_provider
    provider.set_transport_for_tests(None)
    rate_limit.reset_all()


@pytest.fixture
def db_session():
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[current_db_user] = make_admin_user_override(get_db)
    Base.metadata.create_all(bind=test_engine)
    db = TestSessionLocal()
    from backend.app.core.modules.security import sync_rights
    sync_rights(db, only_groups={"Assistant"})
    db.commit()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(current_db_user, None)


def _configure(db, key: str = SECRET):
    for name, value in ((LLM_ENDPOINT, ALBERT_ENDPOINT), (LLM_API_KEY, key), (LLM_MODEL, "openweight-large")):
        SystemSetting.create(db, {"key": name, "value": value})
    db.commit()


def _ask(text: str = "Combien de classes ?", **extra):
    return client.post("/api/llm/chat", json={"messages": [{"role": "user", "content": text}], **extra})


def test_status_without_key_says_not_configured_and_never_returns_the_key(db_session, fake):
    _configure(db_session, key="")
    status = client.get("/api/llm/status").json()
    assert status["configured"] is False
    assert status["provider"] == "Albert"
    assert status["model"] == "openweight-large"
    assert status["allowed"] is True  # le compte de test a été créé avec le groupe Assistant
    assert fake.requests == []
    assert _ask().status_code == 409


def test_status_reads_the_context_window_from_the_provider(db_session, fake):
    _configure(db_session)
    status = client.get("/api/llm/status").json()
    assert status["configured"] is True
    assert status["context_window"] == 128000
    assert SECRET not in json.dumps(status)


def test_relay_adds_the_key_imposes_the_model_and_asks_for_tools(db_session, fake):
    _configure(db_session)
    tools = [{"type": "function", "function": {"name": "list_resources", "parameters": {"type": "object", "properties": {}}}}]
    response = client.post("/api/llm/chat", json={
        "messages": [{"role": "system", "content": "Tu es l'assistant."}, {"role": "user", "content": "Bonjour"}],
        "tools": tools, "model": "un-autre-modele",
    })
    assert response.status_code == 200, response.text
    assert response.json()["message"] == {"role": "assistant", "content": "Bonjour."}
    request = fake.requests[-1]
    assert request.url == httpx.URL(f"{ALBERT_ENDPOINT}/chat/completions")
    assert request.headers["authorization"] == f"Bearer {SECRET}"
    body = fake.last_body()
    assert body["model"] == "openweight-large"
    assert body["tools"] == tools and body["tool_choice"] == "auto"
    assert [m["role"] for m in body["messages"]] == ["system", "user"]


def test_tool_calls_and_tool_results_go_through(db_session, fake):
    _configure(db_session)
    fake.reply = {"role": "assistant", "content": None, "tool_calls": [
        {"id": "call_1", "type": "function", "function": {"name": "list_resources", "arguments": "{}"}}]}
    first = _ask().json()["message"]
    assert first["tool_calls"][0]["function"]["name"] == "list_resources"
    response = client.post("/api/llm/chat", json={"messages": [
        {"role": "user", "content": "Bonjour"}, first,
        {"role": "tool", "tool_call_id": "call_1", "content": "[\"teachers\"]"},
    ]})
    assert response.status_code == 200
    assert fake.last_body()["messages"][2] == {"role": "tool", "tool_call_id": "call_1", "content": "[\"teachers\"]"}


def test_user_outside_the_assistant_group_is_refused(db_session, fake):
    _configure(db_session)
    from backend.app.models.access import ResGroup
    from backend.app.models.user import User
    client.get("/api/llm/status")  # crée le compte de test
    user = db_session.query(User).filter(User.email == TEST_USER_EMAIL).one()
    group = db_session.query(ResGroup).filter(ResGroup.name == "Assistant").one()
    user.groups.remove(group)
    db_session.commit()
    assert client.get("/api/llm/status").json()["allowed"] is False
    assert _ask().status_code == 403
    assert not any(r.url.path.endswith("/chat/completions") for r in fake.requests)


@pytest.mark.parametrize("status, expected", [(401, 502), (404, 502), (429, 429), (500, 502)])
def test_provider_errors_become_readable_messages(db_session, fake, status, expected):
    _configure(db_session)
    fake.status = status
    response = _ask()
    assert response.status_code == expected
    assert SECRET not in response.text


def test_a_connection_closed_by_the_provider_is_retried_once(db_session, fake):
    _configure(db_session)
    original = fake.handler
    failures = []

    def flaky(request):
        if request.url.path.endswith("/chat/completions") and not failures:
            failures.append(request)
            raise httpx.RemoteProtocolError("Server disconnected without sending a response.", request=request)
        return original(request)

    provider.set_transport_for_tests(httpx.MockTransport(flaky))
    assert _ask().status_code == 200
    assert len(failures) == 1


def test_provider_timeout_is_a_504(db_session, fake):
    _configure(db_session)
    fake.raise_timeout = True
    assert _ask().status_code == 504


def test_log_keeps_metadata_only(db_session, fake, caplog):
    _configure(db_session)
    with caplog.at_level(logging.INFO, logger="backend.app.modules.llm_base.routes"):
        _ask("Quel est le service de Mme Dupont ?")
    logged = "\n".join(record.getMessage() for record in caplog.records)
    assert "Assistant : " in logged and "jetons=12/3" in logged
    assert "Dupont" not in logged and SECRET not in logged


def test_rate_limit_per_user(db_session, fake, monkeypatch):
    _configure(db_session)
    monkeypatch.setattr(routes, "REQUESTS_PER_MINUTE", 2)
    assert _ask().status_code == 200
    assert _ask().status_code == 200
    assert _ask().status_code == 429


def test_oversized_conversation_is_refused(db_session, fake, monkeypatch):
    _configure(db_session)
    monkeypatch.setattr(routes, "MAX_REQUEST_CHARS", 100)
    assert _ask("x" * 200).status_code == 413
    assert fake.requests == []


def test_endpoint_setting_must_be_a_url(db_session):
    with pytest.raises(ValueError, match="URL complète"):
        SystemSetting.create(db_session, {"key": LLM_ENDPOINT, "value": "albert"})


def test_install_hook_seeds_albert_and_puts_every_account_in_the_group(db_session):
    from backend.app.models.user import User
    from backend.app.modules.llm_base.hooks import post_install
    existing = User.create(db_session, {"first_name": "Ancien", "last_name": "Compte", "email": "ancien@test.local"})
    db_session.commit()
    post_install(db_session)
    db_session.commit()
    assert SystemSetting.get_system_setting_value(db_session, LLM_ENDPOINT) == ALBERT_ENDPOINT
    assert SystemSetting.get_system_setting_value(db_session, LLM_API_KEY) == ""
    assert SystemSetting.get_system_setting_value(db_session, LLM_MODEL) == "openweight-large"
    db_session.refresh(existing)
    assert "Assistant" in {group.name for group in existing.groups}
    created = User.create(db_session, {"first_name": "Nouveau", "last_name": "Compte", "email": "nouveau@test.local"})
    assert "Assistant" in {group.name for group in created.groups}
