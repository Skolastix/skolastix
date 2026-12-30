"""
Envoi d'une notification Web Push (architecture.md § 32.E) : chiffrement du message (RFC 8291, codage
`aes128gcm` de la RFC 8188) et identification du serveur par une clé VAPID (RFC 8292).

Écrit avec `cryptography`, déjà présent, plutôt qu'une bibliothèque de plus (pywebpush) : quarante
lignes qui suivent les RFC pas à pas, vérifiées sur l'exemple chiffré de la RFC 8291 (annexe A,
backend/tests/test_push_notifications.py).

Le service de notification (Google, Mozilla, Apple…) ne voit que l'adresse d'envoi et la taille du
message, jamais son contenu.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import struct
import time
from typing import Optional
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

RECORD_SIZE = 4096
# Durée de vie d'un message chez le service de notification, s'il ne peut pas le remettre tout de
# suite (appareil éteint) : un jour.
DEFAULT_TTL = 24 * 3600


def b64url_decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _hmac(key: bytes, data: bytes) -> bytes:
    return hmac.new(key, data, hashlib.sha256).digest()


def _public_bytes(public_key: ec.EllipticCurvePublicKey) -> bytes:
    return public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def private_key_from_b64(value: str) -> ec.EllipticCurvePrivateKey:
    """Clé privée P-256 donnée comme les outils Web Push la notent : 32 octets en base64url."""
    return ec.derive_private_key(int.from_bytes(b64url_decode(value), "big"), ec.SECP256R1())


def public_key_b64(private_key: ec.EllipticCurvePrivateKey) -> str:
    """Clé publique (point non compressé, 65 octets) en base64url : `applicationServerKey` du navigateur."""
    return b64url_encode(_public_bytes(private_key.public_key()))


def generate_vapid_private_key() -> str:
    key = ec.generate_private_key(ec.SECP256R1())
    return b64url_encode(key.private_numbers().private_value.to_bytes(32, "big"))


def encrypt(plaintext: bytes, ua_public: str, auth_secret: str, *,
            sender_private: Optional[ec.EllipticCurvePrivateKey] = None, salt: Optional[bytes] = None) -> bytes:
    """Corps chiffré `aes128gcm` pour l'abonnement (`p256dh`, `auth`) — RFC 8291 § 3.4 et RFC 8188 § 2.
    `sender_private` et `salt` ne se fixent que dans les tests (exemple de la RFC) : sinon tirés au sort."""
    ua_public_bytes = b64url_decode(ua_public)
    ua_key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_public_bytes)
    sender_private = sender_private or ec.generate_private_key(ec.SECP256R1())
    sender_public_bytes = _public_bytes(sender_private.public_key())
    salt = salt or os.urandom(16)

    ecdh_secret = sender_private.exchange(ec.ECDH(), ua_key)
    # RFC 8291 § 3.4 : clé d'entrée combinant le secret ECDH et le secret d'authentification.
    prk_key = _hmac(b64url_decode(auth_secret), ecdh_secret)
    ikm = _hmac(prk_key, b"WebPush: info\x00" + ua_public_bytes + sender_public_bytes + b"\x01")
    # RFC 8188 § 2.2 et 2.3 : clé de chiffrement et nonce du premier (et seul) enregistrement.
    prk = _hmac(salt, ikm)
    cek = _hmac(prk, b"Content-Encoding: aes128gcm\x00\x01")[:16]
    nonce = _hmac(prk, b"Content-Encoding: nonce\x00\x01")[:12]
    # Délimiteur 0x02 : dernier enregistrement, sans remplissage.
    ciphertext = AESGCM(cek).encrypt(nonce, plaintext + b"\x02", None)
    header = salt + struct.pack("!IB", RECORD_SIZE, len(sender_public_bytes)) + sender_public_bytes
    return header + ciphertext


def vapid_authorization(endpoint: str, private_key: ec.EllipticCurvePrivateKey, subject: str,
                        expires_in: int = 12 * 3600) -> str:
    """En-tête `Authorization` VAPID (RFC 8292 § 2 et 3) : jeton ES256 limité à l'origine du service."""
    parts = urlsplit(endpoint)
    claims = {"aud": f"{parts.scheme}://{parts.netloc}", "exp": int(time.time()) + expires_in, "sub": subject}
    signing_input = (b64url_encode(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
                     + "." + b64url_encode(json.dumps(claims, separators=(",", ":")).encode()))
    r, s = decode_dss_signature(private_key.sign(signing_input.encode("ascii"), ec.ECDSA(hashes.SHA256())))
    token = signing_input + "." + b64url_encode(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
    return f"vapid t={token}, k={public_key_b64(private_key)}"


def send(subscription: dict, payload: dict, private_key: ec.EllipticCurvePrivateKey, subject: str,
         *, ttl: int = DEFAULT_TTL, client=None) -> int:
    """Poste le message à l'adresse de l'abonnement ; rend le code HTTP du service de notification
    (201 : accepté ; 404 et 410 : abonnement expiré, à supprimer ; 429 : trop de messages).

    Refuse (BlockedDestination) une adresse hors de `push.allowed_hosts` — un abonnement enregistré
    avant cette liste n'est donc plus servi — et ne se connecte qu'à une adresse publique, vérifiée
    après résolution DNS (core/outbound.py, audit d'architecture SEC-4)."""
    import httpx

    from backend.app.core.notifications import endpoint_allowed
    from backend.app.core.outbound import BlockedDestination, GuardedTransport

    if not endpoint_allowed(subscription["endpoint"]):
        raise BlockedDestination("Service de notification hors de push.allowed_hosts.")

    body = encrypt(json.dumps(payload, ensure_ascii=False).encode("utf-8"), subscription["p256dh"], subscription["auth"])
    headers = {
        "Authorization": vapid_authorization(subscription["endpoint"], private_key, subject),
        "Content-Encoding": "aes128gcm",
        "Content-Type": "application/octet-stream",
        "TTL": str(ttl),
        "Urgency": "normal",
    }
    if client is not None:
        return client.post(subscription["endpoint"], content=body, headers=headers, timeout=10).status_code
    with httpx.Client(transport=GuardedTransport()) as http:
        return http.post(subscription["endpoint"], content=body, headers=headers, timeout=10).status_code
