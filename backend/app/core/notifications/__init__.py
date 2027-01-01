"""
Notifications Web Push (architecture.md § 32.E, specs/archive/plan_pwa_mobile.md lot 3).

- **Clé VAPID d'instance** (`push.vapid_private_key`, instance.yaml) : une seule pour toute l'instance,
  partagée par les futures cellules (plan de montée en charge § 3.6). Sans clé, ou sur l'instance de
  démonstration, les notifications sont coupées : rien n'est proposé à l'utilisateur.
- **Abonnements rangés dans chaque base** (`push_subscriptions`) : un par appareil, rattaché à son
  compte, avec les événements que l'utilisateur a décochés sur cet appareil. Table hors ORM, comme
  `exclusive_mode_state` : jamais exposée par l'API générique, seules les routes de
  `api/push_endpoints.py`, limitées au compte connecté, y touchent.
- **Types d'événements déclarés par les modules** (`register_event`) : le socle ne connaît pas le
  métier. Premier utilisateur : `timetable_solver` (fin d'un calcul serveur).
- **Envoi hors des requêtes et des calculs** : `notify()` ne fait que remettre l'envoi à un petit
  groupe de threads, qui supprime les abonnements expirés (404, 410). Pas de file en base tant que les
  volumes restent ceux des personnels (quelques messages par jour) ; elle viendra avec l'emploi du
  temps quotidien et les familles.
"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String, Table, Text, delete, select, update

from backend.app.core.models.base import Base

logger = logging.getLogger(__name__)

push_subscriptions = Table(
    "push_subscriptions",
    Base.metadata,
    Column("id", Integer, primary_key=True),
    Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
    # Adresse d'envoi chez le service de notification : identifie l'appareil (et le navigateur).
    Column("endpoint", Text, nullable=False, unique=True),
    Column("p256dh", String(200), nullable=False),
    Column("auth", String(100), nullable=False),
    # Libellé lisible de l'appareil (« Chrome sur Android »), déduit du navigateur.
    Column("label", String(150), nullable=True),
    # Codes des événements décochés sur cet appareil (liste JSON).
    Column("disabled_events", JSON, nullable=True),
    Column("created_at", DateTime, nullable=False),
    Column("last_success_at", DateTime, nullable=True),
)


@dataclass(frozen=True)
class PushEvent:
    code: str
    label: str  # texte à traduire (N_), traduit à l'affichage
    default: bool = True


_EVENTS: dict[str, PushEvent] = {}


def register_event(code: str, label: str, default: bool = True) -> None:
    """Déclare un type d'événement (appelé à l'import d'un module). `default` : coché sur un nouvel
    appareil."""
    _EVENTS[code] = PushEvent(code, label, default)


def events() -> list[PushEvent]:
    return list(_EVENTS.values())


def _config():
    from backend.app.core.config import settings
    return settings


def is_enabled() -> bool:
    settings = _config()
    return bool(settings.push.vapid_private_key) and not settings.demo_instance


def vapid_public_key() -> Optional[str]:
    if not is_enabled():
        return None
    from backend.app.core.notifications.webpush import private_key_from_b64, public_key_b64
    return public_key_b64(private_key_from_b64(_config().push.vapid_private_key))


def _subject() -> str:
    settings = _config()
    return settings.push.subject or settings.server.public_base_url


def endpoint_allowed(endpoint: str) -> bool:
    """Adresse d'abonnement acceptable : https, vers un service de `push.allowed_hosts` (SEC-4)."""
    from backend.app.core.outbound import host_allowed, url_host

    host = url_host(endpoint)
    return endpoint.startswith("https://") and host is not None and host_allowed(host, _config().push.allowed_hosts)


def _disabled_by_default() -> list[str]:
    return [event.code for event in _EVENTS.values() if not event.default]


# -- enregistrement des appareils (routes du compte connecté) ----------------------------------

def save_subscription(db, user_id: int, endpoint: str, p256dh: str, auth: str,
                      label: Optional[str], disabled_events: Optional[list[str]]) -> dict:
    """Crée ou met à jour l'abonnement de cet appareil pour ce compte. Un appareil déjà abonné sous
    un autre compte (poste partagé, changement d'utilisateur) passe à celui-ci : un appareil ne
    reçoit que les notifications de la personne connectée en dernier."""
    known = set(_EVENTS)
    values = {
        "user_id": user_id, "p256dh": p256dh, "auth": auth, "label": label,
        "disabled_events": sorted(set(disabled_events if disabled_events is not None else _disabled_by_default()) & known),
    }
    existing = db.execute(select(push_subscriptions.c.id).where(push_subscriptions.c.endpoint == endpoint)).first()
    if existing:
        db.execute(update(push_subscriptions).where(push_subscriptions.c.id == existing.id).values(**values))
    else:
        db.execute(push_subscriptions.insert().values(endpoint=endpoint, created_at=datetime.now(timezone.utc), **values))
    db.commit()
    return next(s for s in list_subscriptions(db, user_id) if s["endpoint"] == endpoint)


def list_subscriptions(db, user_id: int) -> list[dict]:
    rows = db.execute(select(push_subscriptions).where(push_subscriptions.c.user_id == user_id)
                      .order_by(push_subscriptions.c.created_at)).mappings().all()
    db.commit()
    return [{
        "id": row["id"], "endpoint": row["endpoint"], "label": row["label"],
        "disabled_events": row["disabled_events"] or [],
        "created_at": row["created_at"], "last_success_at": row["last_success_at"],
    } for row in rows]


def delete_subscription(db, user_id: int, subscription_id: int) -> bool:
    result = db.execute(delete(push_subscriptions).where(
        push_subscriptions.c.id == subscription_id, push_subscriptions.c.user_id == user_id))
    db.commit()
    return result.rowcount == 1


# -- envoi ----------------------------------------------------------------------------------------

_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="push")


def notify(slug: str, user_id: Optional[int], event: str, title: str, body: str, path: str = "/") -> None:
    """Envoie une notification à tous les appareils de ce compte, dans cette base, qui n'ont pas
    décoché `event`. Ne lève jamais et ne bloque pas l'appelant : l'envoi part dans un thread.
    `path` : écran ouvert par un clic (dans la bonne base, voir le service worker)."""
    if user_id is None or not is_enabled():
        return
    if event not in _EVENTS:
        logger.warning("Notification « %s » non déclarée (register_event) : ignorée.", event)
        return
    try:
        _pool.submit(_deliver, slug, int(user_id), event, title, body, path)
    except Exception:
        logger.exception("Notification « %s » de la base « %s » non envoyée.", event, slug)


def _deliver(slug: str, user_id: int, event: str, title: str, body: str, path: str) -> None:
    from backend.app.core.db_registry import sessionmaker_for
    from backend.app.core.models.user import User
    from backend.app.core.notifications import webpush

    try:
        private_key = webpush.private_key_from_b64(_config().push.vapid_private_key)
        payload = {"title": title, "body": body, "path": path, "db": slug, "event": event}
        # Session hors requête, en mode système (aucun droit appliqué) : légitime ici, l'envoi part
        # d'un thread après l'événement et ne lit et n'écrit que les abonnements du destinataire.
        db = sessionmaker_for(slug)()
        try:
            # Un compte désactivé ne reçoit plus rien (ses appareils restent jusqu'à sa suppression).
            rows = db.execute(
                select(push_subscriptions).join(User.__table__, User.__table__.c.id == push_subscriptions.c.user_id)
                .where(push_subscriptions.c.user_id == user_id, User.__table__.c.active.is_(True))
            ).mappings().all()
            for row in rows:
                if event in (row["disabled_events"] or []):
                    continue
                try:
                    status = webpush.send(dict(row), payload, private_key, _subject())
                except Exception:
                    logger.warning("Service de notification injoignable (%s).", row["endpoint"][:60], exc_info=True)
                    continue
                if status in (404, 410):
                    db.execute(delete(push_subscriptions).where(push_subscriptions.c.id == row["id"]))
                elif 200 <= status < 300:
                    db.execute(update(push_subscriptions).where(push_subscriptions.c.id == row["id"])
                               .values(last_success_at=datetime.now(timezone.utc)))
                else:
                    logger.warning("Notification refusée par le service (%s, HTTP %s).", row["endpoint"][:60], status)
            db.commit()
        finally:
            db.close()
    except Exception:
        logger.exception("Envoi des notifications « %s » de la base « %s » impossible.", event, slug)
