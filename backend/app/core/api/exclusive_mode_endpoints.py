"""
Bail d'un calcul fait dans le navigateur, marqué échu à la fermeture de la page (audit
d'architecture SEP-1 point 6 ; core/exclusive_mode.py::mark_lease_stale ; architecture.md §9.J).

À l'événement `pagehide`, l'onglet qui calcule envoie `navigator.sendBeacon` : une requête minuscule
qui part même pendant la fermeture, mais SANS en-têtes personnalisés. Cette route ne peut donc pas
passer par les dépendances des routes applicatives (`X-Skolastix-Database`, jeton d'écriture) : la
base est dans le corps, avec le bail. Elle est montée à part (main.py), sous le contrôle d'origine
habituel (`OriginCheckMiddleware` : un navigateur envoie `Origin` avec un `sendBeacon` en POST).

Ce qu'elle exige : une session d'instance valable dans cette base (`identity_valid_in`, même règle
que partout), et l'identifiant du bail en cours — un UUID tiré au hasard, connu du seul onglet qui
calcule. Elle ne rend rien et ne lève pas le verrou : le bail est seulement marqué échu, pour que le
premier qui a besoin de la base le reprenne sans attendre l'échéance de 3 minutes. Corps en
`text/plain` (JSON sérialisé) : un `Blob` de type `application/json` est refusé par certains
navigateurs dans `sendBeacon`.
"""
import json

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

from backend.app.core import db_registry
from backend.app.core.instance_session import InstanceSession, identity_valid_in, require_instance_session

router = APIRouter(prefix="/api/exclusive-mode")

_MAX_BODY_BYTES = 1024


def _mark_stale_in(slug: str, lease_id: str) -> None:
    from backend.app.core.exclusive_mode import mark_lease_stale

    # MODE SYSTÈME assumé : `sendBeacon` n'envoie pas l'en-tête de la base, la session ne peut donc
    # pas venir de `get_db`. Elle ne lit et n'écrit que la ligne du verrou, sous condition du bail
    # (identifiant tiré au hasard, connu du seul onglet qui calcule) ; l'identité a été vérifiée
    # pour cette base par la route (`identity_valid_in`).
    db = db_registry.sessionmaker_for(slug)()
    try:
        mark_lease_stale(db, lease_id)
    finally:
        db.close()


@router.post("/lease/stale", status_code=204)
async def mark_solve_lease_stale(request: Request, session: InstanceSession = Depends(require_instance_session)):
    raw = await request.body()
    if len(raw) > _MAX_BODY_BYTES:
        raise HTTPException(status_code=413)
    try:
        data = json.loads(raw.decode("utf-8") or "{}")
        slug, lease_id = data["database"], data["lease_id"]
    except (ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(status_code=400, detail="Corps attendu : {\"database\": …, \"lease_id\": …}.")
    if not isinstance(slug, str) or not isinstance(lease_id, str) or len(lease_id) > 36:
        raise HTTPException(status_code=400, detail="Corps attendu : {\"database\": …, \"lease_id\": …}.")
    if not db_registry.is_known_slug(slug) or not identity_valid_in(session, slug):
        # Même réponse pour une base inconnue et une base où cette identité n'a rien à faire : la
        # route ne sert pas à sonder les noms de base.
        raise HTTPException(status_code=403)
    await run_in_threadpool(_mark_stale_in, slug, lease_id)
    return Response(status_code=204)
