"""
Routes `async def` et session SQL (audit d'architecture du 2026-12-29, BACK-8 point 2).

Une route `async def` s'exécute SUR la boucle d'événements du worker : tant qu'elle fait un travail
synchrone, aucune autre requête de ce worker n'avance, pour aucun établissement. Une route `def` est
exécutée par FastAPI dans un fil à part. Or la session SQLAlchemy est synchrone. `create_database`
figeait ainsi le worker environ 3 s ; `password_reset_request` faisait son SQL sur la boucle.

Règle vérifiée ici, simple et sans exception : dans une route `async def`,
- la session reçue par `Depends(get_db)` ne sert QUE d'argument à `run_in_threadpool(...)` (seul
  `db.get_bind()`, qui ne parle pas à la base, est toléré en dehors) ;
- aucune session n'est ouverte à la main (`sessionmaker_for`, `Session(...)`) hors de
  `run_in_threadpool(...)`.
Sinon : écrire la route en `def`, ou passer son travail synchrone par `run_in_threadpool`, comme
`generate_report` et les routes de l'assistant IA (architecture.md § 22.J).
"""
import ast
import inspect
import textwrap

import pytest
from fastapi.routing import APIRoute

from backend.app.core.database import get_db
from backend.app.main import app

# Attributs de la session qui ne déclenchent aucune requête SQL.
_HARMLESS_SESSION_ATTRIBUTES = {"get_bind"}
# Fonctions qui ouvrent une session à la main.
_SESSION_OPENERS = {"sessionmaker_for", "Session"}


def _async_routes() -> list[APIRoute]:
    return [route for route in app.routes
            if isinstance(route, APIRoute) and inspect.iscoroutinefunction(inspect.unwrap(route.endpoint))]


def _session_parameters(route: APIRoute) -> set[str]:
    return {dependency.name for dependency in route.dependant.dependencies if dependency.call is get_db}


def _function_node(function) -> ast.AsyncFunctionDef:
    tree = ast.parse(textwrap.dedent(inspect.getsource(function)))
    return next(node for node in ast.walk(tree) if isinstance(node, ast.AsyncFunctionDef))


def _call_name(call: ast.Call) -> str | None:
    if isinstance(call.func, ast.Name):
        return call.func.id
    if isinstance(call.func, ast.Attribute):
        return call.func.attr
    return None


def _inside_threadpool_call(node: ast.AST, parents: dict) -> bool:
    child = node
    while child in parents:
        parent = parents[child]
        if isinstance(parent, ast.Call) and _call_name(parent) == "run_in_threadpool" and child is not parent.func:
            return True
        child = parent
    return False


def _violations(route: APIRoute) -> list[str]:
    function = inspect.unwrap(route.endpoint)
    node = _function_node(function)
    parents = {child: parent for parent in ast.walk(node) for child in ast.iter_child_nodes(parent)}
    sessions = _session_parameters(route)
    first_line = inspect.getsourcelines(function)[1] - 1
    where = f"{route.path} ({function.__module__}.{function.__name__})"
    found = []
    for statement in node.body:
        for child in ast.walk(statement):
            if isinstance(child, ast.Name) and child.id in sessions:
                parent = parents.get(child)
                harmless = isinstance(parent, ast.Attribute) and parent.attr in _HARMLESS_SESSION_ATTRIBUTES
                if not harmless and not _inside_threadpool_call(child, parents):
                    found.append(f"{where}, ligne {first_line + child.lineno} : la session « {child.id} » est utilisée sur la boucle d'événements")
            if isinstance(child, ast.Call) and _call_name(child) in _SESSION_OPENERS and not _inside_threadpool_call(child, parents):
                found.append(f"{where}, ligne {first_line + child.lineno} : session ouverte sur la boucle d'événements ({_call_name(child)})")
    return found


def test_async_routes_never_touch_the_sql_session_on_the_event_loop():
    violations = [message for route in _async_routes() for message in _violations(route)]
    assert not violations, "\n".join(violations)


@pytest.mark.requires_modules("llm_base")
def test_the_rule_sees_the_async_routes_that_receive_a_session():
    """Garde-fou du test lui-même : il examine bien les routes `async` qui reçoivent une session
    (rapports, assistant IA) ; sans quoi une règle qui ne voit rien passerait toujours."""
    with_session = {route.path for route in _async_routes() if _session_parameters(route)}
    assert "/api/report/{report_name}" in with_session
    assert {"/api/llm/status", "/api/llm/chat"} <= with_session


def test_the_rule_catches_a_route_that_queries_on_the_event_loop():
    from fastapi import APIRouter, Depends
    from sqlalchemy.orm import Session

    router = APIRouter()

    @router.get("/bad")
    async def bad(db: Session = Depends(get_db)):
        return db.query(object).count()

    @router.get("/also-bad")
    async def also_bad():
        from backend.app.core import db_registry
        return db_registry.sessionmaker_for("x")()

    routes = [route for route in router.routes if isinstance(route, APIRoute)]
    assert all(_violations(route) for route in routes)


def test_the_routes_fixed_by_the_audit_are_plain_functions():
    paths = {route.path for route in _async_routes()}
    assert "/api/instance/admin/databases" not in paths
    assert "/api/auth/password-reset/request" not in paths
