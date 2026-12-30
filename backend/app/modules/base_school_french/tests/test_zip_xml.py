"""
Lecture d'un export SIECLE zippé (models/zip_xml.py) : la « bombe ZIP » (audit d'architecture du
2026-12-29, SEC-5 point 1). Un .zip de quelques kilo-octets peut contenir un XML de plusieurs
giga-octets ; le membre ne doit jamais être décompressé en entier avant le contrôle de taille.
"""
import io
import struct
import zipfile

import pytest

from backend.app.core.config import ServerConfig, settings
from backend.app.modules.base_school_french.models import zip_xml
from backend.app.modules.base_school_french.models.zip_xml import extract_xml

_MB = 1024 * 1024


@pytest.fixture(autouse=True)
def _small_limits():
    original = settings.server
    settings.server = ServerConfig(max_upload_mb=1, max_restore_upload_mb=5)
    yield
    settings.server = original


def _zip(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def _bomb(size: int = 20 * _MB) -> bytes:
    """Un XML de `size` octets très compressible : quelques dizaines de Ko une fois zippé."""
    return _zip({"ExportXML_Eleves.xml": b"<x>" + b"\0" * size + b"</x>"})


def _lie_about_size(data: bytes, declared: int) -> bytes:
    """Réécrit la taille décompressée annoncée (en-tête local et répertoire central)."""
    raw = bytearray(data)
    local = raw.find(b"PK\x03\x04")
    struct.pack_into("<I", raw, local + 22, declared)
    central = raw.find(b"PK\x01\x02")
    struct.pack_into("<I", raw, central + 24, declared)
    return bytes(raw)


class TestOrdinaryArchive:
    def test_the_matching_member_is_returned(self):
        data = _zip({"Nomenclature.xml": b"<n/>", "ExportXML_Eleves.xml": b"<eleves/>"})
        assert extract_xml(data, "Eleves", "Le fichier élèves") == b"<eleves/>"

    def test_raw_xml_is_returned_unchanged(self):
        assert extract_xml(b"<eleves/>", "Eleves", "Le fichier élèves") == b"<eleves/>"

    def test_a_member_just_under_the_limit_is_read(self):
        content = b"a" * (_MB - 10)
        assert extract_xml(_zip({"Eleves.xml": content}), "Eleves", "Le fichier élèves") == content


class TestZipBomb:
    def test_the_bomb_is_small_but_its_member_is_huge(self):
        data = _bomb()
        assert len(data) < 100 * 1024
        assert zipfile.ZipFile(io.BytesIO(data)).infolist()[0].file_size > 20 * _MB

    def test_announced_size_is_refused_before_any_decompression(self, monkeypatch):
        data = _bomb()

        def no_decompression(*args, **kwargs):
            raise AssertionError("le membre ne doit pas être décompressé")
        monkeypatch.setattr(zipfile.ZipFile, "open", no_decompression)
        monkeypatch.setattr(zipfile.ZipFile, "read", no_decompression)
        with pytest.raises(ValueError, match="dépasse la taille maximale"):
            extract_xml(data, "Eleves", "Le fichier élèves")

    def test_a_lying_announced_size_does_not_let_the_bomb_through(self):
        # La taille annoncée est fausse (10 octets) : le fichier est refusé comme illisible, sans
        # que le membre entier soit jamais produit.
        with pytest.raises(ValueError, match="illisible"):
            extract_xml(_lie_about_size(_bomb(), 10), "Eleves", "Le fichier élèves")

    def test_counted_bytes_stop_the_read_as_soon_as_the_limit_is_crossed(self, monkeypatch):
        # Un flux qui produit bien plus que la taille annoncée (archive malformée, autre
        # implémentation de zipfile) : seul le comptage des octets lus peut l'arrêter.
        reads: list[int] = []

        class EndlessStream(io.RawIOBase):
            def read(self, size: int = -1) -> bytes:
                reads.append(size)
                return b"\0" * size

        data = _zip({"Eleves.xml": b"<x/>"})
        monkeypatch.setattr(zipfile.ZipFile, "open", lambda self, member: EndlessStream())
        with pytest.raises(ValueError, match="dépasse la taille maximale"):
            extract_xml(data, "Eleves", "Le fichier élèves")
        assert sum(reads) <= _MB + zip_xml._READ_CHUNK_BYTES
