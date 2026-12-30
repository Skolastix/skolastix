"""
Routes des notifications Web Push (architecture.md § 32.E), toutes limitées au compte connecté :
un utilisateur ne voit et ne modifie que ses propres appareils. Aucun droit de groupe à configurer :
un abonnement n'est pas une donnée de l'établissement mais un réglage de l'appareil de la personne.

- `GET /api/push/config` : notifications disponibles ou non, clé publique VAPID, types d'événements ;
- `GET /api/push/subscriptions` : appareils abonnés du compte ;
- `POST /api/push/subscriptions` : abonne cet appareil (ou met à jour ses événements) ;
- `DELETE /api/push/subscriptions/{id}` : retire un appareil ;
- `POST /api/push/test` : envoie une notification d'essai aux appareils du compte.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.core import notifications
from backend.app.core.database import current_db_user, get_db
from backend.app.core.db_registry import slug_for_session
from backend.app.core.i18n import N_, _

router = APIRouter(prefix="/api/push", dependencies=[Depends(current_db_user)])

notifications.register_event("push_test", N_("Notification d'essai"))


class SubscriptionKeys(BaseModel):
    p256dh: str = Field(max_length=200)
    auth: str = Field(max_length=100)


class SubscriptionIn(BaseModel):
    endpoint: str = Field(max_length=2000)
    keys: SubscriptionKeys
    label: Optional[str] = Field(default=None, max_length=150)
    disabled_events: Optional[list[str]] = None


def _require_enabled():
    if not notifications.is_enabled():
        raise HTTPException(status_code=404, detail=_("Les notifications ne sont pas disponibles sur cette instance."))


@router.get("/config")
def push_config():
    return {
        "enabled": notifications.is_enabled(),
        "public_key": notifications.vapid_public_key(),
        "events": [{"code": e.code, "label": _(e.label), "default": e.default}
                   for e in notifications.events() if e.code != "push_test"],
    }


@router.get("/subscriptions")
def list_push_subscriptions(db: Session = Depends(get_db), user=Depends(current_db_user)):
    return notifications.list_subscriptions(db, user.id)


@router.post("/subscriptions")
def save_push_subscription(payload: SubscriptionIn, db: Session = Depends(get_db), user=Depends(current_db_user)):
    _require_enabled()
    # Seuls les services de notification des navigateurs (push.allowed_hosts) : le serveur enverra
    # ses requêtes à cette adresse, choisie par le navigateur, donc par n'importe quel utilisateur
    # connecté (audit d'architecture, SEC-4 « SSRF », voir core/outbound.py).
    if not notifications.endpoint_allowed(payload.endpoint):
        raise HTTPException(status_code=400, detail=_("Adresse d'abonnement invalide : ce service de notification n'est pas accepté par l'instance."))
    return notifications.save_subscription(
        db, user.id, payload.endpoint, payload.keys.p256dh, payload.keys.auth, payload.label, payload.disabled_events)


@router.delete("/subscriptions/{subscription_id}")
def delete_push_subscription(subscription_id: int, db: Session = Depends(get_db), user=Depends(current_db_user)):
    if not notifications.delete_subscription(db, user.id, subscription_id):
        raise HTTPException(status_code=404, detail=_("Appareil introuvable."))
    return {"status": "deleted"}


@router.post("/test")
def send_test_notification(db: Session = Depends(get_db), user=Depends(current_db_user)):
    _require_enabled()
    notifications.notify(slug_for_session(db), user.id, "push_test", _("Skolastix"),
                         _("Les notifications fonctionnent sur cet appareil."), "/")
    return {"status": "sent"}
