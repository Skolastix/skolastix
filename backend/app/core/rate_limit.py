"""
Limitation de débit applicative sur les points d'entrée d'authentification (voir architecture.md
§17.H et §19.A).

**Ce que ce module change par rapport à la décision antérieure.** Jusqu'ici, la protection
anti-brute-force était ENTIÈREMENT déléguée à fail2ban : l'application se contentait de journaliser
chaque échec dans un format que le filtre déployé sait lire (`deploy/fail2ban/`, contrat vérifié par
`tests/test_fail2ban_filter_contracts.py`), et n'opposait elle-même aucune limite. La décision était
raisonnée — fail2ban bannit au niveau réseau, ce qui coûte moins cher et protège toute la machine —
mais elle était BINAIRE : là où fail2ban n'est pas déployé, il ne restait rien. Or ces cas sont
ordinaires : conteneur sans accès aux journaux de l'hôte, instance de démonstration, hébergement
sans main sur le pare-feu, ou simple erreur d'installation — laquelle ne se voit pas, un service
sans anti-brute-force se comportant exactement comme un service protégé.

Ce limiteur ne remplace donc pas fail2ban (toujours préférable : plus tôt dans la pile, et il couvre
tous les services de la machine) : il garantit un plancher qui suit le code partout où il tourne.
Les deux cohabitent sans se gêner — les journaux restent émis à l'identique.

**Portée assumée** : compteur EN MÉMOIRE du process. Un redémarrage remet les compteurs à zéro (un
attaquant ne peut pas le provoquer), et chaque copie du serveur (worker uvicorn) a les siens : avec
N workers, chaque plafond est multiplié par N — 4 au plus avec les réglages du paquet Debian (un
worker par cœur, 4 au plus). **Décision de l'utilisateur du 2026-12-30** (audit d'architecture,
BACK-8) : le compteur n'est PAS partagé entre workers (ni table, ni fichier, ni Redis) ; la fenêtre
passe de 15 minutes à 1 heure (`auth.rate_limit_window_minutes: 60`), ce qui laisse au pire, à 4
workers, 40 essais par heure sur un compte depuis une adresse ; fail2ban, qui lit le journal commun
à toutes les copies, reste la protection principale. Voir architecture.md §17.H.
"""
import logging
import threading
import time
from collections import OrderedDict, deque
from typing import Optional

from fastapi import HTTPException

from backend.app.core.config import settings
from backend.app.core.i18n import _

logger = logging.getLogger(__name__)

# Nombre maximal de compteurs tenus en mémoire (audit d'architecture, SEC-4 « compteur borné ») :
# une pulvérisation sur des identifiants inventés crée un compteur par identifiant, qui faisait
# grossir le dictionnaire sans fin. Au-delà, le compteur le moins récemment touché est oublié.
# Aucune clé légitime n'approche ce nombre : 100 000 compteurs tiennent dans quelques dizaines de Mo.
MAX_KEYS = 100_000

# {(seau, clé): (fenêtre en secondes, deque des horodatages des tentatives retenues)}, dans l'ordre
# de la dernière tentative enregistrée — la tête est donc toujours la plus ancienne, celle que le
# balayage examine en premier.
_attempts: "OrderedDict[tuple[str, str], tuple[int, deque]]" = OrderedDict()
# Les routes `def` tournent dans un pool de threads : enregistrement et balayage sous verrou.
_lock = threading.Lock()


def reset_all() -> None:
    """Vide les compteurs — réservé aux tests (l'état est process-wide, il fuirait d'un test à
    l'autre)."""
    with _lock:
        _attempts.clear()


def counter_count() -> int:
    """Nombre de compteurs en mémoire (tests, supervision)."""
    return len(_attempts)


def _window_seconds() -> int:
    return settings.auth.rate_limit_window_minutes * 60


def _live(key: tuple[str, str], now: float) -> Optional[deque]:
    """Tentatives encore dans la fenêtre ; le compteur vidé est RETIRÉ (jamais d'entrée vide)."""
    entry = _attempts.get(key)
    if entry is None:
        return None
    window, timestamps = entry
    horizon = now - window
    while timestamps and timestamps[0] < horizon:
        timestamps.popleft()
    if not timestamps:
        del _attempts[key]
        return None
    return timestamps


def _sweep(now: float) -> None:
    """Retire les compteurs expirés en tête (les moins récemment touchés), puis plafonne."""
    while _attempts:
        key = next(iter(_attempts))
        window, timestamps = _attempts[key]
        if timestamps and timestamps[-1] >= now - window:
            break
        del _attempts[key]
    while len(_attempts) > MAX_KEYS:
        _attempts.popitem(last=False)


def enforce(bucket: str, key: str, *, ip: str = "?", limit: Optional[int] = None, window_seconds: Optional[int] = None,
            message: Optional[str] = None) -> None:
    """
    Refuse (429) si `key` a déjà épuisé son quota dans la fenêtre glissante. À appeler AVANT de
    faire le travail coûteux (vérification Argon2, envoi d'email).

    `bucket` sépare les compteurs par usage (une tentative de connexion ne doit pas consommer le
    quota de réinitialisation de mot de passe) ; `key` identifie l'auteur ou la cible — l'IP, le
    compte visé, ou les deux (voir auth_endpoints.py::login_local, qui en tient trois à la fois).

    `limit` et `window_seconds` : bornes propres à un usage autre que l'authentification (ex. les
    requêtes de l'assistant, module llm_base) ; par défaut, celles de `auth` dans instance.yaml.
    `message` : texte du refus, si celui des tentatives de connexion ne convient pas.
    """
    limit = settings.auth.rate_limit_attempts if limit is None else limit
    if limit <= 0:  # 0 = désactivé (voir instance.example.yaml)
        return
    with _lock:
        timestamps = _live((bucket, key), time.monotonic())
        exhausted = timestamps is not None and len(timestamps) >= limit
    if exhausted:
        logger.warning(
            "Limite de débit atteinte sur %s depuis %s — requête refusée (429)", bucket, ip,
        )
        raise HTTPException(
            status_code=429,
            detail=message or _("Trop de tentatives. Réessayez plus tard."),
        )


def record(bucket: str, key: str, *, limit: Optional[int] = None, window_seconds: Optional[int] = None) -> None:
    """Enregistre une tentative retenue. Appelé APRÈS coup pour les connexions (seuls les ÉCHECS
    comptent — une session légitime qui se reconnecte souvent ne doit pas s'auto-bloquer), et à
    chaque appel pour ce qui n'a pas de notion d'échec (réinitialisation de mot de passe, dont la
    réponse est toujours la même par construction)."""
    if (settings.auth.rate_limit_attempts if limit is None else limit) <= 0:
        return
    now = time.monotonic()
    window = window_seconds if window_seconds is not None else _window_seconds()
    with _lock:
        timestamps = _live((bucket, key), now)
        if timestamps is None:
            timestamps = deque()
        _attempts[(bucket, key)] = (window, timestamps)
        _attempts.move_to_end((bucket, key))
        timestamps.append(now)
        _sweep(now)
