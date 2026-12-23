"""
Génère la clé VAPID de l'instance (architecture.md § 32.E) :

    python -m backend.app.core.notifications.keys

Affiche la clé privée, à ranger dans instance.yaml (`push.vapid_private_key`, de préférence par une
variable d'environnement `${env:SKOLASTIX_VAPID_PRIVATE_KEY}`), et la clé publique correspondante,
pour information : l'interface la reçoit de l'API.
"""
from backend.app.core.notifications.webpush import generate_vapid_private_key, private_key_from_b64, public_key_b64

if __name__ == "__main__":
    private = generate_vapid_private_key()
    print(f"push.vapid_private_key : {private}")
    print(f"clé publique           : {public_key_b64(private_key_from_b64(private))}")
