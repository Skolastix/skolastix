"""
Tests du garde-fou de portée des routes (core/route_guard.py) — voir architecture.md, moteur de
droits. Deux niveaux :

1. Le garde-fou fait bien son travail : une route non authentifiée et non marquée fait échouer le
   contrôle (sinon le garde-fou lui-même pourrait être cassé sans que rien ne le signale) ;
2. L'application réelle le passe, et pour les bonnes raisons — chaque dérogation est explicite.
"""
import pytest
from fastapi import Depends, FastAPI

from backend.app.core.database import current_db_user
from backend.app.core.instance_session import require_instance_session
from backend.app.core.route_guard import assert_all_routes_scoped, assert_unique_routes, system_scoped


def test_route_non_protegee_fait_echouer_le_controle():
    """Le cas que le garde-fou existe pour attraper : un routeur monté sans dépendance de portée."""
    app = FastAPI()

    @app.get("/api/fuite")
    def fuite():
        return {}

    with pytest.raises(RuntimeError) as exc:
        assert_all_routes_scoped(app)
    assert "/api/fuite" in str(exc.value)


def test_route_protegee_par_current_db_user_passe():
    app = FastAPI()

    @app.get("/api/donnees", dependencies=[Depends(current_db_user)])
    def donnees():
        return {}

    assert_all_routes_scoped(app)


def test_dependance_posee_sur_le_routeur_est_vue():
    """
    Cas réel de l'application : les endpoints de generic.py ne déclarent que Depends(get_db), la
    protection vient de include_router(dependencies=[...]). Si le parcours ne voyait pas ce niveau,
    le garde-fou refuserait de démarrer sur 800+ routes pourtant correctes.
    """
    from fastapi import APIRouter

    app = FastAPI()
    router = APIRouter(prefix="/api/generique")

    @router.get("/chose")
    def chose():
        return {}

    app.include_router(router, dependencies=[Depends(current_db_user)])
    assert_all_routes_scoped(app)


def test_route_de_portee_instance_passe():
    """L'administration de l'instance n'agit sur aucune ligne : require_instance_session suffit."""
    app = FastAPI()

    @app.get("/api/instance/chose", dependencies=[Depends(require_instance_session)])
    def chose():
        return {}

    assert_all_routes_scoped(app)


def test_marqueur_system_scoped_dispense():
    app = FastAPI()

    @app.get("/api/auth/quelque-chose")
    @system_scoped("Authentification : ne peut pas exiger une session.")
    def sans_session():
        return {}

    assert_all_routes_scoped(app)


def test_application_reelle_passe_le_controle():
    """Le contrat de démarrage lui-même : `import main` + contrôle, sans lever."""
    from backend.app.main import app
    assert_all_routes_scoped(app)


def test_inventaire_des_derogations():
    """
    Verrouille la LISTE des routes dispensées : ajouter un @system_scoped devient un acte
    délibéré qui casse ce test, plutôt qu'une ligne qui passe inaperçue en revue. Chaque entrée
    ici est une route qui s'exécute sans moteur de droits — la liste doit rester courte et
    n'appartenir qu'à l'authentification (+ healthcheck + sélecteur de base).
    """
    from fastapi.routing import APIRoute

    from backend.app.main import app

    derogations = {
        route.path
        for route in app.routes
        if isinstance(route, APIRoute) and getattr(route.endpoint, "_system_scoped_reason", None)
    }
    assert derogations == {
        # Healthcheck, sous /api depuis que `/` sert l'IHM compilée dans tous les déploiements
        # (core/spa.py). Ne sert aucune donnée de base.
        "/api/health",
        "/api/auth/providers",
        "/api/auth/login/local",
        "/api/auth/login/master",
        "/api/auth/logout",
        "/api/auth/password-reset/request",
        "/api/auth/password-reset/confirm",
        "/api/auth/oidc/login/{provider_key}",
        "/api/auth/oidc/callback/{provider_key}",
        # Langue de l'interface (core/i18n) : nécessaire dès l'écran de connexion. Aucune donnée de
        # base ; les textes de l'interface, eux, sont compilés avec elle (specs/archive/plan_traductions.md).
        "/api/ui/language",
        # `/api/instance/databases` a été SUPPRIMÉE : elle servait la liste de tous les
        # établissements hébergés à n'importe quel anonyme. Le sélecteur passe désormais par
        # `/api/instance/my-databases`, sous session (voir instance_admin.py).
    }


def test_toute_derogation_est_motivee():
    """Un @system_scoped("") passerait le test précédent — la raison doit être réellement écrite."""
    from fastapi.routing import APIRoute

    from backend.app.main import app

    for route in app.routes:
        if isinstance(route, APIRoute):
            raison = getattr(route.endpoint, "_system_scoped_reason", None)
            if raison is not None:
                assert len(raison.strip()) > 20, f"Dérogation non motivée sur {route.path}"


# --- Routes en double (audit d'architecture MOD-4) -------------------------------------------------

def test_deux_routes_de_meme_methode_et_meme_chemin_font_echouer_le_controle():
    """Deux modules sous le même préfixe déclarent la même adresse : FastAPI servirait la première
    en silence. Les noms des paramètres ne comptent pas."""
    from fastapi import APIRouter

    app = FastAPI()
    first, second = APIRouter(prefix="/api/solver"), APIRouter(prefix="/api/solver")

    @first.get("/courses/{course_id}/heatmap")
    def heatmap():
        return {}

    @second.get("/courses/{id}/heatmap")
    def other_heatmap():
        return {}

    app.include_router(first)
    app.include_router(second)
    with pytest.raises(RuntimeError) as exc:
        assert_unique_routes(app)
    assert "GET /api/solver/courses/{id}/heatmap" in str(exc.value)
    assert "heatmap puis" in str(exc.value) and "other_heatmap" in str(exc.value)


def test_meme_chemin_autre_methode_passe():
    app = FastAPI()

    @app.get("/api/chose/{chose_id}")
    def lire():
        return {}

    @app.patch("/api/chose/{chose_id}")
    def modifier():
        return {}

    assert_unique_routes(app)


def test_application_reelle_sans_route_en_double():
    from backend.app.main import app

    assert_unique_routes(app)


@pytest.mark.requires_modules("timetable_solver")
@pytest.mark.parametrize("method, path, endpoint", [
    ("GET", "/api/solver/status", "get_status"),
    ("GET", "/api/solver/score", "get_score"),
    ("GET", "/api/solver/courses/7/heatmap", "get_course_heatmap"),
    ("POST", "/api/solver/stop", "stop_solve"),
    ("GET", "/api/solver/mode", "get_solver_mode"),
    ("GET", "/api/solver/COURSE_PLACEMENT/problem", "get_solver_problem"),
    ("POST", "/api/solver/COURSE_PLACEMENT/claim", "claim_client_solve"),
    ("POST", "/api/solver/lease/renew", "renew_client_solve_lease"),
])
def test_routes_du_calcul_servies_par_la_bonne_fonction(method, path, endpoint):
    """Les quatre routes de `timetable_solver` passées de /api/timetable à /api/solver (décision n° 12
    du suivi de l'audit, 2026-12-30) : aucune n'est captée par une route à paramètre du même préfixe
    (`/{kind}/problem`, `/{kind}/claim`…), ni ne capte les leurs. `assert_unique_routes` ne voit que
    les doublons exacts : ici, la route qui sert vraiment l'adresse (la première qui la reconnaît
    entièrement, comme Starlette) est vérifiée."""
    from fastapi.routing import APIRoute
    from starlette.routing import Match

    from backend.app.main import app

    scope = {"type": "http", "method": method, "path": path, "root_path": ""}
    served = next(route for route in app.routes
                  if isinstance(route, APIRoute) and route.matches(scope)[0] == Match.FULL)
    assert served.endpoint.__name__ == endpoint
    assert served.endpoint.__module__.startswith("backend.app.modules.timetable_solver.")


def test_plus_aucune_route_sous_api_timetable():
    """/api/timetable n'a plus de route : les quatre du calcul sont passées sous /api/solver
    (décision n° 12 du suivi de l'audit), la dernière de `timetable_base`, l'emploi du temps d'un
    élève, est devenue une méthode de lecture de l'élève appelée par le mécanisme générique
    (`/api/generic/students/{id}/call/timetable`, décision n° 13). Le préfixe n'appartient plus à
    aucun module : une route qui y reviendrait doit être une décision, pas un oubli."""
    from fastapi.routing import APIRoute

    from backend.app.main import app

    left = [f"{sorted(route.methods)} {route.path} ({route.endpoint.__module__})" for route in app.routes
            if isinstance(route, APIRoute) and (route.path == "/api/timetable" or route.path.startswith("/api/timetable/"))]
    assert left == []
