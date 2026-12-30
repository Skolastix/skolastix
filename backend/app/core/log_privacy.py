"""
Données personnelles dans les journaux (audit d'architecture du 2026-12-29, SEC-5 point 8).

Les journaux de sécurité (échecs de connexion, demandes de réinitialisation de mot de passe) ne
contiennent plus l'identifiant saisi — une adresse électronique, donc une donnée personnelle — mais
son **empreinte courte** : HMAC-SHA256 de l'identifiant normalisé (espaces retirés, minuscules),
avec la clé secrète de l'instance (`core/secret_key.py`), tronqué à 8 caractères hexadécimaux.

- On relie toujours les tentatives visant un même compte (même identifiant → même empreinte, sur
  une instance donnée), ce qui suffit à lire une attaque dans le journal.
- On ne retrouve pas l'adresse à partir du journal : sans la clé, un dictionnaire d'adresses ne sert
  à rien (c'est la différence avec un simple SHA-256, que l'on inverserait en hachant une liste
  d'adresses probables). L'administrateur qui a la clé peut, lui, vérifier si une adresse donnée
  correspond à une empreinte (`identifier_fingerprint("adresse")`), pour répondre à un utilisateur.
- 8 caractères (32 bits) : assez pour qu'une collision entre deux comptes d'une même instance soit
  improbable, trop peu pour servir d'identifiant ailleurs.
- fail2ban n'a besoin que de l'adresse IP : les filtres (`deploy/fail2ban/`) ne lisent pas ce champ.

Changer la clé secrète change toutes les empreintes : les lignes écrites avant ne se relient plus
à celles d'après. C'est voulu (la clé renouvelée ne doit rien révéler de l'ancienne).
"""
from __future__ import annotations

import hashlib
import hmac

FINGERPRINT_LENGTH = 8


def identifier_fingerprint(identifier: str | None) -> str:
    """Empreinte courte, stable sur l'instance, d'un identifiant de connexion (voir le module)."""
    from backend.app.core.secret_key import instance_secret_key

    normalized = (identifier or "").strip().lower()
    digest = hmac.new(instance_secret_key().encode("utf-8"), normalized.encode("utf-8"), hashlib.sha256)
    return digest.hexdigest()[:FINGERPRINT_LENGTH]
