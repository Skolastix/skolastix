"""
Envoi d'emails sortants (réinitialisation de mot de passe, voir architecture.md §17.G) — enveloppe
fastapi-mail. `smtp:` (instance.yaml) absente ou incomplète = envoi IMPOSSIBLE, erreur explicite
levée ici plutôt qu'un repli silencieux (ex: journaliser le lien à la place enverrait un signal
dangereux si oublié actif en production) — voir SmtpConfig, config.py.
"""
from fastapi_mail import ConnectionConfig, FastMail, MessageSchema, MessageType
from pydantic import SecretStr

from backend.app.core.config import settings


def _connection_config() -> ConnectionConfig:
    # Instance de démonstration ouverte à tous (voir specs/architecture.md §27.I) : aucun envoi, quelle
    # que soit la section smtp:, sans quoi n'importe quel visiteur ferait envoyer des emails aux
    # adresses de son choix. Tout envoi passe par ici : un seul verrou, y compris pour les envois futurs.
    if settings.demo_instance:
        raise RuntimeError("Envoi d'email désactivé sur une instance de démonstration (demo_instance: true).")
    cfg = settings.smtp
    if not (cfg.host and cfg.user and cfg.password and cfg.from_address):
        raise RuntimeError(
            "Envoi d'email impossible : la section smtp: de instance.yaml est absente ou "
            "incomplète (host/user/password/from_address requis)."
        )
    return ConnectionConfig(
        MAIL_USERNAME=cfg.user,
        MAIL_PASSWORD=SecretStr(cfg.password),
        MAIL_FROM=cfg.from_address,
        MAIL_PORT=cfg.port,
        MAIL_SERVER=cfg.host,
        MAIL_STARTTLS=cfg.use_tls,
        MAIL_SSL_TLS=not cfg.use_tls,
        USE_CREDENTIALS=True,
    )


async def send_password_reset_email(to_email: str, reset_url: str) -> None:
    message = MessageSchema(
        subject="Skolastix — Réinitialisation de votre mot de passe",
        # Une adresse en texte, que pydantic valide en `NameEmail` (le type du champ) : ce que
        # fastapi-mail attend en entrée, ses annotations ne décrivant que le type stocké.
        recipients=[to_email],  # type: ignore[list-item]
        body=(
            "Une réinitialisation de mot de passe a été demandée pour ce compte.\n\n"
            f"{reset_url}\n\n"
            f"Ce lien expire dans {settings.auth.password_reset_ttl_minutes} minutes. "
            "Si vous n'êtes pas à l'origine de cette demande, ignorez cet email."
        ),
        subtype=MessageType.plain,
    )
    await FastMail(_connection_config()).send_message(message)
