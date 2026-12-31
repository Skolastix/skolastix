"""
Requêtes sortantes vers une adresse choisie par un utilisateur : audit d'architecture du
2026-12-29, SEC-4 « SSRF » (core/outbound.py ; architecture.md § 24.F). Les usages (assistant IA,
Web Push) ont leurs propres tests ; ici, les deux règles communes.
"""
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx
import pytest

from backend.app.core.outbound import (
    BlockedDestination,
    GuardedTransport,
    host_allowed,
    is_public_address,
    resolve_checked,
    url_host,
)

PUSH = ["fcm.googleapis.com", "*.notify.windows.com"]


class TestAllowList:
    @pytest.mark.parametrize("host", ["fcm.googleapis.com", "FCM.googleapis.com.", "wns2-par02p.notify.windows.com"])
    def test_listed_hosts_are_allowed(self, host):
        assert host_allowed(host, PUSH)

    @pytest.mark.parametrize("host", [
        "notify.windows.com",                 # le domaine nu n'est pas un de ses sous-domaines
        "evilnotify.windows.com",
        "fcm.googleapis.com.evil.example",
        "googleapis.com",
        "",
    ])
    def test_other_hosts_are_refused(self, host):
        assert not host_allowed(host, PUSH)

    @pytest.mark.parametrize("url, host", [
        ("https://fcm.googleapis.com@127.0.0.1/x", "127.0.0.1"),
        ("https://FCM.googleapis.com:443/x", "fcm.googleapis.com"),
        ("pas une adresse", None),
    ])
    def test_the_host_is_read_as_the_client_will_contact_it(self, url, host):
        assert url_host(url) == host


class TestAddresses:
    @pytest.mark.parametrize("address", [
        "127.0.0.1", "10.1.2.3", "172.16.0.1", "192.168.1.1", "169.254.169.254", "100.64.0.1", "0.0.0.0",
        "224.0.0.1", "::1", "fe80::1", "fd00:ec2::254", "::ffff:127.0.0.1", "2002:7f00:1::1", "pas-une-ip",
    ])
    def test_non_public_addresses_are_refused(self, address):
        assert not is_public_address(address)

    @pytest.mark.parametrize("address", ["142.250.74.234", "2a00:1450:4007:80b::200a"])
    def test_public_addresses_are_accepted(self, address):
        assert is_public_address(address)

    def test_every_address_of_the_name_must_be_public(self, monkeypatch):
        """Un nom qui répond une adresse publique ET une adresse interne est refusé : la connexion
        pourrait partir vers la seconde."""
        monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("142.250.74.234", 443)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 443)),
        ])
        with pytest.raises(BlockedDestination):
            resolve_checked("fcm.googleapis.com", 443)

    def test_the_checked_address_is_the_one_returned(self, monkeypatch):
        monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("142.250.74.234", 443))])
        assert resolve_checked("fcm.googleapis.com", 443) == "142.250.74.234"


@pytest.fixture
def local_server():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(204)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}/"
    server.shutdown()


class TestGuardedTransport:
    def test_a_local_service_is_never_contacted(self, local_server):
        with httpx.Client(transport=GuardedTransport()) as client, pytest.raises(BlockedDestination):
            client.get(local_server)
        with httpx.Client(transport=GuardedTransport()) as client, pytest.raises(BlockedDestination):
            client.get(local_server.replace("127.0.0.1", "localhost"))

    def test_the_super_admin_can_allow_an_internal_provider(self, local_server):
        with httpx.Client(transport=GuardedTransport(allow_private=True)) as client:
            assert client.get(local_server).status_code == 204
