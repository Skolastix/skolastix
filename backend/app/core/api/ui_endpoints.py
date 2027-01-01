from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from backend.app.core.database import current_db_user, get_db
from backend.app.core.i18n import _
from backend.app.core.instance_session import InstanceSession, require_instance_session
from backend.app.core.modules.ui import iter_panels

router = APIRouter(prefix="/api/ui")


def validate_menu_ids(nodes: list, parent_label: str = "racine") -> None:
    """
    Vérifie qu'aucun id n'est dupliqué parmi des nœuds frères (même niveau, même parent) de
    l'arbre ui.json — condition nécessaire à la résolution d'un chemin d'URL de navigation (ex:
    /timetable_root/courses_setting/courses_constraints_tab, voir architecture.md) : deux
    frères partageant le même id rendraient cette résolution ambiguë côté frontend. Lève
    ValueError plutôt que de laisser un ui.json cassé produire une navigation incohérente en
    silence.
    """
    seen = set()
    for node in nodes:
        node_id = node.get("id")
        if node_id in seen:
            raise ValueError(_("ui.json invalide : id « {node_id} » dupliqué parmi les nœuds enfants de « {parent_label} ».", node_id=node_id, parent_label=parent_label))
        seen.add(node_id)
        children = node.get("children")
        if children:
            validate_menu_ids(children, parent_label=node_id)


def _resource_model(resource_key: str):
    from backend.app.core.api.generic import MODEL_MAP
    return MODEL_MAP.get(resource_key)


def _has_access(db: Session, resource_key: str, user, operation: str) -> bool:
    """Ressource inconnue de MODEL_MAP : ne bloque pas silencieusement (pas le rôle de ce filtre de
    valider ui.json), laisse passer — validate_menu_ids et les tests couvrent déjà la cohérence du fichier."""
    model = _resource_model(resource_key)
    if model is None:
        return True
    from backend.app.core.access_control import access_rows_for
    return bool(access_rows_for(db, model, user, operation))


def filter_menu_for_user(nodes: list, db: Session, user, group_names: set) -> list:
    """
    Filtrage bottom-up de l'arbre ui.json par droits (voir architecture.md, moteur de droits) :
    - Balise `groups` (liste de noms de ResGroup) sur N'IMPORTE QUEL nœud : l'utilisateur doit
      appartenir à au moins un de ces groupes (héritage compris) pour que la branche entière soit
      affichée — vérifié EN PLUS des règles ci-dessous, pas à la place.
    - Nœud intermédiaire (`children`) : affiché seulement si au moins un enfant filtré subsiste.
    - Feuille `panels` : affichée seulement si l'utilisateur a au moins un droit de LECTURE sur
      CHAQUE `resourceKey` référencé par ses panels (un panel sans resourceKey — ex: TimetableGrid,
      PreferenceGrid — n'est pas concerné, pas de ressource unique à vérifier). Chaque panel avec
      `resourceKey` reçoit en plus `panel.access.readOnly` (pas de droit d'ÉCRITURE sur cette
      ressource) — lu par le frontend pour désactiver l'édition, voir App.vue — et
      `panel.access.create` (droit de CRÉATION), qui conditionne « Dupliquer » (§ 15.AM).
    - Feuille `action` (ex: "Générer les cours") : affichée seulement si l'utilisateur a un droit
      d'ÉCRITURE sur son `resourceKey` — une action est par nature une opération de mutation, pas
      une simple consultation.
    - Tuiles d'un panneau `GenericDashboard` (`tiles`) : filtrées une à une, selon le droit de
      LECTURE sur leur `resourceKey` et leur balise `groups` ; le panneau, sans `resourceKey`,
      reste affiché même si toutes ses tuiles disparaissent.
    """
    filtered = []
    for node in nodes:
        node_groups = node.get("groups")
        if node_groups and not (set(node_groups) & group_names):
            continue

        # Rubrique : affichée seulement si au moins un enfant subsiste — y compris une rubrique
        # VIDE dès le départ (`children: []`), qu'un module peut créer pour que d'autres y
        # déplacent leurs menus (specs/archive/plan_modularite.md § 6.4) : sans eux, elle n'a rien à montrer.
        if isinstance(node.get("children"), list):
            kept_children = filter_menu_for_user(node["children"], db, user, group_names)
            if not kept_children:
                continue
            filtered.append({**node, "children": kept_children})
            continue

        if "action" in node:
            resource_key = node["action"].get("resourceKey")
            if resource_key and not _has_access(db, resource_key, user, "write"):
                continue
            filtered.append(node)
            continue

        panels = node.get("panels", [])
        # Panneaux imbriqués (architecture.md § 15) : les ressources des panneaux d'un conteneur
        # comptent comme les autres.
        resource_keys = {p["resourceKey"] for p in iter_panels(panels) if "resourceKey" in p}
        if resource_keys and not all(_has_access(db, rk, user, "read") for rk in resource_keys):
            continue

        def with_access(panel: dict) -> dict:
            new_panel = dict(panel)
            if isinstance(panel.get("panels"), list):
                new_panel["panels"] = [with_access(child) for child in panel["panels"]]
            if "resourceKey" in panel:
                new_panel["access"] = {
                    "readOnly": not _has_access(db, panel["resourceKey"], user, "write"),
                    # Duplication (architecture.md § 15.AM) : exige le droit de création.
                    "create": _has_access(db, panel["resourceKey"], user, "create"),
                }
            if isinstance(panel.get("tiles"), list):
                # Tableau de bord (architecture.md § 28.Q) : le panneau reste affiché, chaque tuile
                # l'est seulement si l'utilisateur lit sa ressource (et appartient à ses `groups`).
                new_panel["tiles"] = [
                    tile for tile in panel["tiles"]
                    if not (tile.get("groups") and not (set(tile["groups"]) & group_names))
                    and (not tile.get("resourceKey") or _has_access(db, tile["resourceKey"], user, "read"))
                ]
            return new_panel

        filtered.append({**node, "panels": [with_access(panel) for panel in panels]})

    return filtered


@router.get("/menus")
def get_menus(db: Session = Depends(get_db), user=Depends(current_db_user)):
    # Arbre des menus et écrans assemblé à partir du `ui.json` de chaque module chargé (voir
    # core/modules/ui.py, architecture.md § 28), filtré selon les droits de l'utilisateur. L'arbre
    # assemblé n'est jamais modifié : le filtrage en produit une copie, débarrassée ensuite des clés
    # internes du mécanisme de modules. (Commentaire plutôt que docstring : une docstring de route
    # devient la description publiée dans le schéma OpenAPI, qui doit rester identique.)
    from backend.app.core.access_control import resolve_effective_group_objects
    from backend.app.core.modules.activation import inactive_modules
    from backend.app.core.modules.ui import assembled_ui, menus_for_output
    group_names = {g.name for g in resolve_effective_group_objects(user)}
    from backend.app.core.i18n import translate_tree
    # Arbre assemblé une fois par ensemble de modules actifs (lot 10 : sans les modules désactivés
    # dans cette base), en français ; traduit à la sortie dans la langue de l'utilisateur.
    tree = assembled_ui(inactive_modules(db))
    return translate_tree(menus_for_output(filter_menu_for_user(tree, db, user, group_names)))


_ACCESS_OPERATIONS = ("read", "write", "create", "unlink")


def resource_access(db: Session, resource_keys: list, user) -> dict:
    """
    Droits de l'utilisateur sur chaque ressource demandée, opération par opération — lus par les
    widgets de relation (architecture.md § 31.E) pour masquer d'office « Créer « xxx » », « Créer
    et modifier… » et le bouton d'ouverture de la fiche liée quand le droit manque. Même règle que
    filter_menu_for_user (_has_access : une ressource inconnue n'est pas bloquée ici) ; ce n'est
    qu'un affichage, le moteur de droits reste seul juge à l'écriture.
    """
    return {
        key: {op: _has_access(db, key, user, op) for op in _ACCESS_OPERATIONS}
        for key in dict.fromkeys(k for k in resource_keys if k)
    }


@router.get("/access", include_in_schema=False)
def get_access(resources: str = "", db: Session = Depends(get_db), user=Depends(current_db_user)):
    return resource_access(db, [k.strip() for k in resources.split(",")], user)


@router.get("/whoami")
def whoami(
    request: Request,
    session: InstanceSession = Depends(require_instance_session),
    db: Session = Depends(get_db),
    user=Depends(current_db_user),
):
    """
    Identité de l'utilisateur connecté sur la base courante, et son statut d'admin — sert à l'IHM
    (NotebooksTree.vue) pour afficher qui est connecté et proposer un lien vers la console
    d'administration (voir architecture.md §19) SANS dupliquer d'appel à /api/instance/admin/
    databases. `is_admin` : super-admin d'instance (indépendant de toute base, voir
    instance_admin.py::is_super_admin) OU membre du groupe "Admin" DANS CETTE base précise — les
    deux donnent accès à au moins une action de la console pour la base courante.

    `must_change_password` : reflète l'identité locale de l'utilisateur (voir models/user.py::
    UserIdentityProvider), `False` si aucune (compte purement OIDC). Cette route est explicitement
    EXEMPTÉE du blocage `PASSWORD_CHANGE_REQUIRED` (voir database.py::current_db_user) — c'est le
    seul moyen pour le frontend de détecter l'état et de rediriger (NotebooksTree.vue), toute autre
    route étant bloquée tant que le flag est posé.
    """
    from backend.app.core.access_control import resolve_effective_group_objects
    from backend.app.core.instance_admin import is_super_admin
    from backend.app.core.models.user import UserIdentityProvider
    from backend.app.core.modules.security import EXPORT_GROUP, IMPORT_GROUP
    from backend.app.core.system_mode import sudo
    group_names = {g.name for g in resolve_effective_group_objects(user)}
    # Mode système délibéré et étroit : l'état de la connexion locale de l'appelant lui-même
    # (un compte ordinaire ne lit pas `user_identity_providers`) ; seul un booléen en sort.
    with sudo(db) as sdb:
        local_idp = sdb.query(UserIdentityProvider).filter(
            UserIdentityProvider.provider_key == "local",
            UserIdentityProvider.user_id == user.id,
        ).first()
        must_change_password = bool(local_idp and local_idp.must_change_password)
    from backend.app.core.config import settings
    return {
        "id": user.id,
        "display_name": user.display_name,
        "email": user.email,
        "is_admin": is_super_admin(session) or "Admin" in group_names,
        "must_change_password": must_change_password,
        # Import et export génériques (architecture.md § 29) : l'interface n'affiche le menu
        # « Importer / Exporter » qu'à qui peut s'en servir ; le serveur le revérifie à chaque appel.
        "capabilities": {
            "export": EXPORT_GROUP in group_names,
            "import": IMPORT_GROUP in group_names,
        },
        # Plafond d'envoi de fichier, servi ici plutôt que recopié en dur côté frontend : le
        # contrôle client (widgets/BinaryFileField.vue) n'est qu'un confort — il évite de charger
        # 400 Mo en mémoire pour se faire répondre 413 — et doit annoncer la MÊME valeur que celle
        # réellement appliquée (core/upload_limits.py). whoami est déjà appelé au démarrage de
        # l'IHM (NotebooksTree.vue) : aucun aller-retour supplémentaire.
        "max_upload_mb": settings.server.max_upload_mb,
        # Version du schéma de l'interface (audit FRONT-6 point 2) : le front demande
        # `/api/ui/schema?v=<version>`, gardé par le navigateur tant qu'elle ne change pas.
        "ui_schema_version": ui_schema(request, db).version,
    }


@router.get("/modules", include_in_schema=False)
def get_modules(db: Session = Depends(get_db), user=Depends(current_db_user)):
    # Modules chargés par l'instance et ACTIVÉS dans cette base (lot 10, voir
    # core/modules/activation.py), avec les dossiers frontend qu'ils attendent (voir
    # frontend/src/modules/registry.ts) : l'interface active leurs composants et signale ceux qui
    # manquent à sa compilation. Hors du schéma publié : route technique de l'interface.
    from backend.app.core.modules.activation import active_manifests, inactive_modules
    return [
        {"name": manifest.name, "frontend_depends": list(manifest.frontend_depends)}
        for manifest in active_manifests(inactive_modules(db))
    ]


# --------------------------------------------------------------------------------------------
# Traductions (voir core/i18n, specs/archive/plan_modularite.md § 5.8) — routes techniques de l'interface, hors
# du schéma publié.
# --------------------------------------------------------------------------------------------

import gzip  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
from dataclasses import dataclass  # noqa: E402
from typing import Dict, FrozenSet, Optional, Tuple  # noqa: E402

from fastapi import Response  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from backend.app.core.route_guard import system_scoped  # noqa: E402


@router.get("/language", include_in_schema=False)
@system_scoped("Langue de l'interface, nécessaire dès l'écran de connexion, avant toute session. Aucune donnée de base.")
def get_interface_language():
    """
    Langue de l'interface avant la connexion : celle du navigateur (Accept-Language) parmi les
    langues proposées, à défaut celle de l'instance. Les textes de l'interface ne passent pas par le
    serveur : ils sont compilés avec elle (frontend/src/i18n, specs/architecture.md § 28.L).

    `demo_instance` : instance de démonstration publique (specs/architecture.md §27.I). Porté par
    cette route parce qu'elle est publique : le bandeau d'avertissement doit s'afficher dès l'écran
    de connexion, et le frontend en a besoin pour masquer les liens de mot de passe.
    """
    from backend.app.core.config import settings
    from backend.app.core.i18n import LANGUAGES, get_language

    return {"language": get_language(), "languages": LANGUAGES, "demo_instance": settings.demo_instance}


@router.get("/preferences", include_in_schema=False)
def get_preferences(user=Depends(current_db_user)):
    """Langue choisie par l'utilisateur (vide : celle de l'instance) et langue effective."""
    from backend.app.core.i18n import LANGUAGES, get_language

    return {"language": user.language, "effective_language": get_language(), "languages": LANGUAGES}


class PreferencesPayload(BaseModel):
    language: Optional[str] = None


@router.put("/preferences", include_in_schema=False)
def set_preferences(payload: PreferencesPayload, db: Session = Depends(get_db), user=Depends(current_db_user)):
    """
    L'utilisateur change SA langue. Écriture limitée à ce champ de son propre compte : un compte
    ordinaire n'a aucun droit d'écriture sur `users`. Bypass ÉTROIT du moteur de droits, même idiome
    que le changement de mot de passe (auth_endpoints.py::change_password).
    """
    from backend.app.core.i18n import LANGUAGES, _, normalize

    language = normalize(payload.language) if payload.language else None
    if payload.language and language is None:
        raise HTTPException(status_code=400, detail=_("Langue non proposée : {language}.", language=payload.language))
    from backend.app.core.system_mode import sudo, system_copy

    with sudo(db) as sdb:  # mode système délibéré et étroit : la langue de son propre compte
        system_copy(sdb, user).update(sdb, {"language": language})
    db.commit()
    return {"language": language, "languages": LANGUAGES}


_FILTERED_SCHEMAS: dict = {}


@dataclass(frozen=True)
class EncodedSchema:
    """Schéma de l'interface prêt à servir : JSON encodé une fois, sa version compressée, et sa
    version (empreinte du contenu, donc de l'application, des modules actifs et de la langue)."""

    version: str
    body: bytes
    gzipped: bytes


# Une entrée par (schéma de l'application, modules inactifs, langue) : quelques-unes par processus.
_ENCODED_SCHEMAS: Dict[Tuple[int, FrozenSet[str], str], EncodedSchema] = {}

# Adresse versionnée (`?v=` égal à la version courante) : le navigateur garde la réponse sans jamais
# la redemander ; `private` : propre à l'utilisateur (langue, modules de sa base), aucun cache
# partagé ne la garde.
IMMUTABLE_CACHE_CONTROL = "private, max-age=31536000, immutable"
# Sans version, ou avec une version périmée : revalidation à chaque fois (`ETag`).
REVALIDATE_CACHE_CONTROL = "private, no-cache"


def ui_schema(request: Request, db: Session) -> EncodedSchema:
    """
    Schéma de l'API (libellés des champs, des listes et des formulaires) dans la langue de
    l'utilisateur, sans ce qu'apportent les modules désactivés dans cette base (lot 10). Le schéma
    public (`/api/openapi.json`) est calculé une fois, en français, pour toute l'instance ; il est
    filtré ici (une copie par ensemble de modules actifs) puis traduit (une copie par langue).

    Audit d'architecture FRONT-6 point 2 : le résultat est encodé en JSON et compressé UNE fois
    (2,2 Mo de JSON réencodés à chaque appel auparavant), avec sa version, que `whoami` annonce.
    """
    from backend.app.core.i18n import get_language, translate_cached
    from backend.app.core.modules.activation import filter_openapi, inactive_modules

    inactive = inactive_modules(db)
    source = request.app.openapi()
    language = get_language()
    key = (id(source), frozenset(inactive), language)
    encoded = _ENCODED_SCHEMAS.get(key)
    if encoded is not None:
        return encoded
    if not inactive:
        schema = translate_cached("openapi", source)
    else:
        filtered = _FILTERED_SCHEMAS.get(inactive)
        if filtered is None:
            filtered = _FILTERED_SCHEMAS[inactive] = filter_openapi(source, inactive)
        schema = translate_cached("openapi:" + ",".join(sorted(inactive)), filtered)
    # Même encodage que la réponse JSON de FastAPI (compact, UTF-8 sans échappement).
    body = json.dumps(schema, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    encoded = EncodedSchema(
        version=hashlib.sha256(body).hexdigest()[:16],
        body=body,
        gzipped=gzip.compress(body, compresslevel=6),
    )
    _ENCODED_SCHEMAS[key] = encoded
    return encoded


@router.get("/schema", include_in_schema=False)
def get_schema(request: Request, v: Optional[str] = None, db: Session = Depends(get_db), user=Depends(current_db_user)):
    """
    Schéma de l'interface (voir `ui_schema`). `v` : la version annoncée par `whoami` ; quand elle
    est la version courante, la réponse se garde un an (`immutable`). Toujours compressée si le
    navigateur l'accepte (déjà compressée en mémoire : le proxy la laisse telle quelle).
    """
    encoded = ui_schema(request, db)
    etag = f'"{encoded.version}"'
    headers = {
        "Cache-Control": IMMUTABLE_CACHE_CONTROL if v == encoded.version else REVALIDATE_CACHE_CONTROL,
        "ETag": etag,
        "Vary": "Accept-Encoding",
    }
    if etag in request.headers.get("if-none-match", ""):
        return Response(status_code=304, headers=headers)
    if "gzip" in request.headers.get("accept-encoding", "").lower():
        return Response(encoded.gzipped, media_type="application/json", headers={**headers, "Content-Encoding": "gzip"})
    return Response(encoded.body, media_type="application/json", headers=headers)
