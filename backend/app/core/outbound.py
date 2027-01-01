"""
Requêtes du serveur vers une adresse qu'un utilisateur a choisie (audit d'architecture du
2026-12-29, SEC-4 « SSRF » ; architecture.md § 24.F).

Deux usages en ont besoin aujourd'hui : le fournisseur de l'assistant IA (adresse réglée par
l'administrateur d'UN établissement, module `llm_base`) et les notifications Web Push (adresse
d'abonnement fournie par le navigateur de n'importe quel utilisateur connecté). Sans garde, le
serveur pouvait être envoyé vers `http://localhost:5432`, les métadonnées d'un hébergeur en nuage
(`169.254.169.254`) ou un service du réseau interne de l'instance, qui héberge aussi les autres
établissements.

Deux barrières, dans cet ordre :

1. **une liste blanche d'hôtes** (`host_allowed`), fixée au niveau de l'instance : le nom exact,
   ou `*.domaine` pour ses sous-domaines. C'est la vraie protection ;
2. **en défense supplémentaire, le refus des adresses non publiques au moment de la connexion**
   (`GuardedTransport`, `AsyncGuardedTransport`) : boucle locale, réseaux privés, lien local (dont
   les métadonnées), adresses partagées ou réservées. Le nom est résolu UNE fois, toutes ses
   adresses sont vérifiées, et la connexion part vers l'adresse vérifiée — jamais vers une seconde
   résolution : un nom qui changerait d'adresse entre le contrôle et la connexion (« DNS
   rebinding ») ne passe pas. Le certificat TLS reste vérifié contre le nom demandé.

Limite assumée : si un mandataire sortant est configuré (`HTTPS_PROXY`), c'est lui qui résout et se
connecte ; la liste blanche s'applique toujours, la seconde barrière non.
"""
from __future__ import annotations

import ipaddress
import socket
from typing import Iterable, Optional

import httpcore
import httpx


class BlockedDestination(httpx.ConnectError):
    """Destination refusée : hôte hors liste blanche ou adresse non publique."""


def host_allowed(host: str, patterns: Iterable[str]) -> bool:
    """`host` figure-t-il dans la liste ? `exemple.fr` : ce nom exact ; `*.exemple.fr` : ses
    sous-domaines (pas `exemple.fr` lui-même). Insensible à la casse et au point final."""
    host = (host or "").strip().rstrip(".").lower()
    if not host:
        return False
    for pattern in patterns:
        pattern = (pattern or "").strip().rstrip(".").lower()
        if pattern.startswith("*."):
            if host.endswith(pattern[1:]) and len(host) > len(pattern) - 1:
                return True
        elif pattern and host == pattern:
            return True
    return False


def url_host(url: str) -> Optional[str]:
    """Hôte d'une adresse, tel que le client HTTP le contactera (`user@` et casse traités), ou None."""
    try:
        parsed = httpx.URL(url)
    except (httpx.InvalidURL, TypeError, ValueError):
        return None
    return parsed.host or None


def is_public_address(address: str) -> bool:
    """Adresse joignable sur internet ? Refuse boucle locale, privé, lien local (métadonnées),
    partagé (100.64/10), réservé, multidiffusion, non spécifié — y compris sous forme IPv6
    (IPv4 encapsulée, 6to4, Teredo)."""
    try:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        embedded = ip.ipv4_mapped or ip.sixtofour or (ip.teredo[1] if ip.teredo else None)
        if embedded is not None and not is_public_address(str(embedded)):
            return False
    return ip.is_global and not ip.is_multicast


def _check_addresses(host: str, addresses: list[str], allow_private: bool) -> str:
    if not addresses:
        raise BlockedDestination(f"Aucune adresse pour {host}.")
    if not allow_private:
        refused = [address for address in addresses if not is_public_address(address)]
        if refused:
            raise BlockedDestination(f"Adresse non publique refusée pour {host} : {', '.join(refused)}.")
    return addresses[0]


def _addresses(infos) -> list[str]:
    seen: list[str] = []
    for info in infos:
        address = info[4][0]
        if address not in seen:
            seen.append(address)
    return seen


def resolve_checked(host: str, port: int, allow_private: bool = False) -> str:
    """Résout `host` et renvoie l'adresse à laquelle se connecter, si TOUTES ses adresses sont
    publiques ; lève BlockedDestination sinon."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as error:
        raise httpx.ConnectError(f"Résolution impossible de {host} : {error}") from error
    return _check_addresses(host, _addresses(infos), allow_private)


class _GuardedSyncBackend(httpcore.NetworkBackend):
    def __init__(self, allow_private: bool):
        self._inner = httpcore.SyncBackend()
        self._allow_private = allow_private

    def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        address = resolve_checked(host, port, self._allow_private)
        return self._inner.connect_tcp(address, port, timeout=timeout, local_address=local_address, socket_options=socket_options)

    def connect_unix_socket(self, path, timeout=None, socket_options=None):  # pragma: no cover - jamais demandé
        raise BlockedDestination("Connexion par socket local refusée.")

    def sleep(self, seconds):
        self._inner.sleep(seconds)


class _GuardedAsyncBackend(httpcore.AsyncNetworkBackend):
    def __init__(self, allow_private: bool):
        self._inner = httpcore.AnyIOBackend()
        self._allow_private = allow_private

    async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        import anyio

        try:
            infos = await anyio.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except socket.gaierror as error:
            raise httpx.ConnectError(f"Résolution impossible de {host} : {error}") from error
        address = _check_addresses(host, _addresses(infos), self._allow_private)
        return await self._inner.connect_tcp(address, port, timeout=timeout, local_address=local_address, socket_options=socket_options)

    async def connect_unix_socket(self, path, timeout=None, socket_options=None):  # pragma: no cover
        raise BlockedDestination("Connexion par socket local refusée.")

    async def sleep(self, seconds):
        await self._inner.sleep(seconds)


class GuardedTransport(httpx.HTTPTransport):
    """Transport HTTP synchrone qui ne se connecte qu'à des adresses publiques (voir la docstring
    du module). `allow_private` : décision explicite du super-administrateur (fournisseur interne)."""

    def __init__(self, *, allow_private: bool = False):
        super().__init__()
        self._pool = httpcore.ConnectionPool(ssl_context=httpx.create_ssl_context(), network_backend=_GuardedSyncBackend(allow_private))


class AsyncGuardedTransport(httpx.AsyncHTTPTransport):
    """Pendant asynchrone de GuardedTransport."""

    def __init__(self, *, allow_private: bool = False):
        super().__init__()
        self._pool = httpcore.AsyncConnectionPool(ssl_context=httpx.create_ssl_context(), network_backend=_GuardedAsyncBackend(allow_private))


__all__ = [
    "AsyncGuardedTransport", "BlockedDestination", "GuardedTransport", "host_allowed", "is_public_address",
    "resolve_checked", "url_host",
]
