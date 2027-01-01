"""
Clé secrète de l'instance : signe les cookies de session (core/instance_session.py) et le cookie
d'aller-retour OIDC (SessionMiddleware, main.py). La connaître suffit à forger une session pour
n'importe qui, y compris celle du mot de passe maître.

**Plus de clé de démonstration** (audit d'architecture du 2026-12-29, SEC-5 point 3). Une valeur
écrite dans le dépôt, publique, servait par défaut ; `startup_checks.py` ne la refusait que si
`server.public_base_url` désignait un hôte non local. Or ce réglage décrit l'adresse AFFICHÉE, pas
celle ÉCOUTÉE : un poste de développement joignable sur le réseau acceptait une clé connue de tous.

Désormais :
- `secret_key` renseignée dans instance.yaml (ou par `${env:SKOLASTIX_SECRET_KEY}`) : elle sert
  telle quelle. C'est le cas du paquet `.deb`, d'`install.sh` et de la version de bureau, qui la
  tirent au hasard à l'installation, et le seul choix possible quand plusieurs machines doivent
  accepter les mêmes sessions ;
- absente, vide, ou égale à l'ancienne valeur de démonstration : l'application en génère une au
  premier démarrage, la range dans son répertoire d'exécution (`run/secret_key`, voir
  runtime_files.py), lisible par son seul compte (0600), et la réutilise ensuite. L'ancienne
  valeur de démonstration ne signe donc plus jamais rien.

Effacer `run/secret_key` déconnecte tout le monde au redémarrage suivant (une nouvelle clé est
tirée) : c'est aussi la façon de la renouveler.
"""
from __future__ import annotations

import logging
import os
import secrets
import stat
from functools import lru_cache
from pathlib import Path

from backend.app.core.config import DEMO_SECRET_KEY, settings

logger = logging.getLogger(__name__)

GENERATED_KEY_FILE = "secret_key"
# Même longueur que celle tirée par le paquet .deb, install.sh et la version de bureau.
_KEY_BYTES = 48


def configured_secret_key() -> str | None:
    """La clé écrite dans la configuration, si elle est utilisable ; None sinon (absente, vide,
    ou ancienne valeur de démonstration, publique)."""
    value = (settings.secret_key or "").strip()
    if not value or value == DEMO_SECRET_KEY:
        return None
    return value


def generated_key_path() -> Path:
    from backend.app.core.runtime_files import runtime_directory

    return runtime_directory() / GENERATED_KEY_FILE


@lru_cache(maxsize=1)
def instance_secret_key() -> str:
    """La clé qui signe réellement les sessions — calculée une fois par processus."""
    configured = configured_secret_key()
    if configured is not None:
        return configured
    return _read_or_create(generated_key_path())


def reset_cache() -> None:
    """Pour les tests : relire la configuration et le fichier au prochain appel."""
    instance_secret_key.cache_clear()


def _read_or_create(path: Path) -> str:
    existing = _read(path)
    if existing:
        return existing
    key = secrets.token_urlsafe(_KEY_BYTES)
    # Écrite d'abord dans un fichier temporaire (0600 dès sa création), puis liée sous son nom
    # définitif : `os.link` échoue si le fichier existe déjà. Deux workers qui démarrent ensemble
    # ne peuvent donc pas garder deux clés différentes, ni lire un fichier à moitié écrit.
    temporary = path.with_name(f".{path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(key + "\n")
        try:
            os.link(temporary, path)
        except FileExistsError:
            # Un autre processus l'a créée entre-temps : c'est la sienne qui fait foi. Un fichier
            # vide (vidé à la main) est remplacé.
            existing = _read(path)
            if existing:
                return existing
            os.replace(temporary, path)
        except OSError:
            # Système de fichiers sans liens physiques : création exclusive directe.
            try:
                descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            except FileExistsError:
                return _read(path) or key
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                handle.write(key + "\n")
    finally:
        temporary.unlink(missing_ok=True)
    logger.info("Aucune secret_key dans la configuration : clé tirée au hasard et rangée dans %s (0600).", path)
    return key


def _read(path: Path) -> str | None:
    try:
        mode = path.stat().st_mode
    except FileNotFoundError:
        return None
    if os.name == "posix" and mode & (stat.S_IRWXG | stat.S_IRWXO):
        # Lisible par d'autres comptes (copie, restauration de sauvegarde…) : on resserre.
        logger.warning("%s était lisible par d'autres comptes : droits ramenés à 0600.", path)
        os.chmod(path, 0o600)
    return path.read_text(encoding="utf-8").strip() or None
