"""
Décodage d'un champ binaire pouvant être un XML brut ou un .zip contenant un XML.

Utilisé par le wizard d'import élèves/responsables (SIECLE dépose souvent son export XML dans un
.zip — voir les manuels comparés, `ExportXML_ElevesAvecAdresses.zip`). `sts_flux.py`/
`wizard_sts_import.py` n'a jamais eu ce besoin (le fichier `sts_emp` de STS-web est toujours déposé
nu) et reste inchangé : ce module est propre au nouveau wizard.
"""
import io
import zipfile
import zlib

from backend.app.core.config import settings
from backend.app.core.i18n import _

_MB = 1024 * 1024
# Taille des morceaux lus dans le membre décompressé : assez gros pour ne pas multiplier les appels,
# assez petit pour que le dépassement soit vu avant d'avoir alloué beaucoup plus que la limite.
_READ_CHUNK_BYTES = 256 * 1024

ZIP_MAGIC = b"PK\x03\x04"
# Défense contre un .zip à des milliers d'entrées minuscules (l'équivalent, pour une archive, du
# risque « billion laughs » que defusedxml écarte côté XML — voir sts_flux.py).
_MAX_ZIP_ENTRIES = 50


def extract_xml(data: bytes, filename_hint: str, label: str) -> bytes:
    """
    Si `data` est un .zip, retourne le contenu du membre XML dont le nom contient `filename_hint`
    (insensible à la casse) — un export SIECLE zippé peut contenir plusieurs fichiers
    (Nomenclature.xml, Communs.xml...) dans la même archive. À défaut de correspondance, retient
    l'unique membre .xml du zip s'il n'y en a qu'un. Sinon, `data` est retourné tel quel (déjà du
    XML brut).

    Le membre est lu **par morceaux**, en comptant les octets décompressés (`_read_member`) : une
    « bombe ZIP » (quelques Mo compressés, des Go une fois décompressés) est arrêtée dès que le compte
    dépasse `server.max_upload_mb`, sans jamais tenir le membre entier en mémoire. La taille
    annoncée par l'archive (`file_size`) permet un refus immédiat, mais elle peut mentir : le
    comptage reste la vraie garde (audit d'architecture du 2026-12-29, SEC-5).
    """
    if data[:4] != ZIP_MAGIC:
        return data

    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise ValueError(_("{label} : le fichier .zip est illisible.", label=label)) from exc

    membres = [i for i in archive.infolist() if not i.is_dir() and i.filename.lower().endswith(".xml")]
    if not membres:
        raise ValueError(_("{label} : le fichier .zip ne contient aucun fichier .xml.", label=label))
    if len(membres) > _MAX_ZIP_ENTRIES:
        raise ValueError(_("{label} : le fichier .zip contient trop de membres ({count}).", label=label, count=len(membres)))

    cible = next((m for m in membres if filename_hint.lower() in m.filename.lower()), None)
    if cible is None:
        if len(membres) > 1:
            noms = ", ".join(m.filename for m in membres)
            raise ValueError(
                _("{label} : ce .zip contient plusieurs fichiers XML ({noms}) et aucun ne correspond à « {filename_hint} ». Déposez-le seul dans son propre .zip, ou déposez directement le fichier XML.", label=label, noms=noms, filename_hint=filename_hint)
            )
        cible = membres[0]

    return _read_member(archive, cible, label)


def _too_large(label: str) -> ValueError:
    return ValueError(
        _("{label} dépasse la taille maximale autorisée ({max_upload_mb} Mo, voir server.max_upload_mb).", label=label, max_upload_mb=settings.server.max_upload_mb)
    )


def _read_member(archive: zipfile.ZipFile, member: zipfile.ZipInfo, label: str) -> bytes:
    """Lit `member` par morceaux et s'arrête dès que les octets décompressés dépassent la limite.

    Même message que `assert_within_limit` (upload_limits.py), le contrôle de confort des fichiers
    déposés : pour l'utilisateur, un XML trop gros reste un fichier trop gros, zippé ou non."""
    limit = settings.server.max_upload_mb * _MB
    if member.file_size > limit:
        raise _too_large(label)
    buffer = bytearray()
    try:
        with archive.open(member) as stream:
            while chunk := stream.read(_READ_CHUNK_BYTES):
                buffer += chunk
                if len(buffer) > limit:
                    raise _too_large(label)
    except (zipfile.BadZipFile, zlib.error, EOFError) as exc:
        # Taille annoncée fausse (CRC ou longueur incohérents) ou flux tronqué.
        raise ValueError(_("{label} : le fichier .zip est illisible.", label=label)) from exc
    return bytes(buffer)
