"""
Durcissement de l'analyse XML du flux STS-web — tests déplacés de backend/tests/test_upload_limits.py
avec models/sts_flux.py, vérifications inchangées.
"""
import pytest

from backend.app.modules.base_school_french.models.sts_flux import parse, StsFluxError


class TestXmlHardening:
    def test_an_entity_expansion_bomb_is_refused(self):
        """« Billion laughs » : quelques centaines d'octets, des gigaoctets de mémoire après
        expansion — le plafond de taille ne peut rien y voir, il mesure le fichier."""
        bomb = b"""<?xml version="1.0"?>
        <!DOCTYPE STS_EDT [
          <!ENTITY a "aaaaaaaaaa">
          <!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">
          <!ENTITY c "&b;&b;&b;&b;&b;&b;&b;&b;&b;&b;">
        ]>
        <STS_EDT>&c;</STS_EDT>"""

        with pytest.raises(StsFluxError):
            parse(bomb)

    def test_a_malformed_document_still_reports_clearly(self):
        with pytest.raises(StsFluxError, match="XML valide"):
            parse(b"<STS_EDT><PARAMETRES>")
