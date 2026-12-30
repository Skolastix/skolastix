"""
Avatar d'un enregistrement : la vignette de sa photo, à sa propre adresse (audit d'architecture,
FRONT-7 ; architecture.md § 15.AR).

    GET /api/avatar/{base}/{ressource}/{id}/{champ}?v=<empreinte>

- **La base est dans l'adresse** (`{db_slug}`, lu par `database.py::resolve_database`) et non dans
  l'en-tête `X-Skolastix-Database` : c'est une balise `<img>` qui la demande, et elle ne sait pas
  envoyer d'en-tête. Le cookie de session, lui, part avec l'image (même origine).
- **Les droits sont ceux d'une lecture ordinaire de l'enregistrement** : `current_db_user` pose
  l'utilisateur, `CRUDMixin.read` applique ses droits et ses règles d'accès (sans droit de lecture,
  ou hors du domaine de la règle, elle ne trouve rien). Une fiche illisible ou inexistante, un
  champ qui n'est pas une image, une image sans vignette : 404, sans distinction — jamais la
  vignette.
- **Un cache qui ne redemande rien** : l'empreinte de la vignette (`<champ>_128_version`, la seule
  trace de la photo dans une ligne de liste) est dans l'adresse ; quand la photo change, l'adresse
  change. Avec l'empreinte courante, la réponse est gardée un an sans revalidation
  (`private, max-age=31536000, immutable` ; `private` : donnée personnelle, aucun cache partagé ne
  la garde) ; sans empreinte, ou avec une empreinte périmée, elle est revalidée à chaque fois
  (`no-cache`, `ETag`, 304).

**Route allégée.** Ni jeton d'écriture (`check_write_token`, une requête), ni relations chargées :
une seule requête lit l'enregistrement filtré par les droits, avec sa vignette et rien d'autre
(`load_only`, `lazyload("*")`). Reste le surcoût fixe de toute requête authentifiée — la session, le
compte, les groupes et les droits de l'utilisateur (`current_db_user`, `access_control.py`) : 8
requêtes SQL en tout, contre 12 pour une lecture ordinaire (borné par
`tests/test_query_budgets.py::test_avatar_fixed_overhead_with_real_authentication`). Ne pas résoudre ce contexte
reviendrait à réécrire le moteur de droits pour cette seule route ; avec le cache du navigateur, ce
coût ne se paie qu'une fois par photo et par navigateur.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session, lazyload, load_only, undefer

from backend.app.core.database import DATABASE_PATH_PARAM, current_db_user, get_db
from backend.app.core.i18n import _
from backend.app.core.images import (
    image_columns,
    thumbnail_column_name,
    thumbnail_media_type,
    thumbnail_version,
    thumbnail_version_column_name,
)

router = APIRouter(prefix="/api/avatar")

# Un an : la durée maximale d'usage ; l'adresse change avec la photo.
IMMUTABLE_CACHE_CONTROL = "private, max-age=31536000, immutable"
REVALIDATE_CACHE_CONTROL = "private, no-cache"


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail=_("Aucune image."))


@router.get(f"/{{{DATABASE_PATH_PARAM}}}/{{resource}}/{{record_id}}/{{field}}")
def get_avatar(
    request: Request,
    resource: str,
    record_id: int,
    field: str,
    v: Optional[str] = None,
    db: Session = Depends(get_db),
    _user=Depends(current_db_user),
):
    from backend.app.core.api.generic import MODEL_MAP

    model = MODEL_MAP.get(resource)
    if model is None or field not in image_columns(model):
        raise _not_found()
    thumbnail_key, version_key = thumbnail_column_name(field), thumbnail_version_column_name(field)
    records = model.read(db, domain={"id": record_id}, options=(
        load_only(getattr(model, "id"), getattr(model, version_key)),
        undefer(getattr(model, thumbnail_key)),
        lazyload("*"),
    ))
    thumbnail = getattr(records[0], thumbnail_key) if records else None
    if not thumbnail:
        raise _not_found()
    version = getattr(records[0], version_key) or thumbnail_version(thumbnail)
    etag = f'"{version}"'
    headers = {
        "Cache-Control": IMMUTABLE_CACHE_CONTROL if v == version else REVALIDATE_CACHE_CONTROL,
        "ETag": etag,
    }
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(content=thumbnail, media_type=thumbnail_media_type(thumbnail), headers=headers)
