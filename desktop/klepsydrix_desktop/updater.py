"""
Mise à jour automatique sans droits administrateur (plan §3.3, point 5).

Flux publié sur GitHub Releases, à côté de l'archive et de `SHA256SUMS` (produits par
desktop/windows/build_windows_package.sh) :

    latest.json = {"version": "0.2.0",
                   "url": "https://github.com/…/releases/download/v0.2.0/Klepsydrix-0.2.0-win-x64.zip",
                   "sha256": "<64 hex>", "size": 123456789,
                   "min_version": "0.1.0"}

- `min_version` : plus ancienne version DEPUIS laquelle cette mise à jour s'applique
  automatiquement. En dessous, la mise à jour est signalée mais jamais appliquée : l'utilisateur
  est renvoyé vers l'installateur complet (rupture de format, migration à accompagner…).
- Le hash SHA-256 est vérifié SYSTÉMATIQUEMENT, sur le fichier téléchargé, avant toute
  extraction ; un écart supprime le fichier et n'applique rien. Pas de hash = pas de mise à jour.
- Si la version installée est signée (`build-info.json: "signed": true`), la signature
  Authenticode des exécutables de la nouvelle version est vérifiée en plus (WinVerifyTrust) : une
  version signée n'accepte jamais une mise à jour non signée.
- L'archive est extraite dans un dossier temporaire À CÔTÉ des versions (même volume : le renommage
  final est atomique), chaque chemin contrôlé (« zip slip »), puis renommée `app-<version>`.

Rien ici n'arrête le serveur ni ne bascule le pointeur : voir app.py (orchestration, accord de
l'utilisateur, résolutions en cours) et versions.py (bascule).
"""
import hashlib
import hmac
import json
import logging
import os
import shutil
import ssl
import urllib.parse
import urllib.request
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from .paths import BUILD_INFO, is_windows, python_executable
from .versions import parse_version, version_dir_name

logger = logging.getLogger("klepsydrix_desktop.updater")

MANIFEST_MAX_BYTES = 64 * 1024
ARCHIVE_MAX_BYTES = 1024 * 1024 * 1024
NETWORK_TIMEOUT = 20


class UpdateError(RuntimeError):
    """Échec réseau/format — aucune modification appliquée."""


class UpdateIntegrityError(UpdateError):
    """Hash ou signature invalide — fichier supprimé, rien appliqué."""


@dataclass(frozen=True)
class UpdateInfo:
    version: str
    url: str
    sha256: str
    size: Optional[int]
    min_version: Optional[str]
    requires_manual_install: bool


def _is_loopback_or_file(url: str) -> bool:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme == "file":
        return True
    return parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost", "::1")


def _check_url(url: str, manifest_url: str) -> None:
    """HTTPS obligatoire. Exception unique : un flux de TEST local (file:// ou http sur loopback,
    vérification du plan §3.3) — et dans ce cas seulement si le manifeste lui-même est local, jamais
    une archive locale référencée par un manifeste distant."""
    scheme = urllib.parse.urlparse(url).scheme
    if scheme == "https":
        return
    if _is_loopback_or_file(url) and _is_loopback_or_file(manifest_url):
        return
    raise UpdateError(f"URL refusée (HTTPS obligatoire) : {url}")


def _open(url: str):
    request = urllib.request.Request(url, headers={"User-Agent": "Klepsydrix-Updater"})
    context = ssl.create_default_context()
    if urllib.parse.urlparse(url).scheme == "https":
        return urllib.request.urlopen(request, timeout=NETWORK_TIMEOUT, context=context)
    return urllib.request.urlopen(request, timeout=NETWORK_TIMEOUT)


def fetch_manifest(manifest_url: str) -> dict:
    _check_url(manifest_url, manifest_url)
    try:
        with _open(manifest_url) as response:
            raw = response.read(MANIFEST_MAX_BYTES + 1)
    except OSError as exc:  # URLError, timeout, refus de connexion… : jamais fatal
        raise UpdateError(f"Flux de mise à jour injoignable : {exc}") from exc
    if len(raw) > MANIFEST_MAX_BYTES:
        raise UpdateError("Manifeste de mise à jour anormalement volumineux.")
    try:
        manifest = json.loads(raw.decode("utf-8"))
    except ValueError as exc:
        raise UpdateError(f"Manifeste de mise à jour illisible : {exc}") from exc
    if not isinstance(manifest, dict):
        raise UpdateError("Manifeste de mise à jour invalide.")
    return manifest


def evaluate_manifest(manifest: dict, current_version: str, manifest_url: str) -> Optional[UpdateInfo]:
    """UpdateInfo si `manifest` propose une version STRICTEMENT plus récente, None sinon."""
    try:
        version = str(manifest["version"])
        url = str(manifest["url"])
        sha256 = str(manifest["sha256"]).lower()
    except KeyError as exc:
        raise UpdateError(f"Manifeste incomplet : champ {exc} manquant.") from exc
    if len(sha256) != 64 or any(c not in "0123456789abcdef" for c in sha256):
        raise UpdateError("Manifeste invalide : sha256 doit être un hash SHA-256 hexadécimal.")
    try:
        remote = parse_version(version)
        local = parse_version(current_version)
    except ValueError as exc:
        raise UpdateError(str(exc)) from exc
    if remote <= local:
        return None
    _check_url(url, manifest_url)
    if not urllib.parse.urlparse(url).path.lower().endswith(".zip"):
        raise UpdateError("Manifeste invalide : l'archive de mise à jour doit être un .zip.")
    min_version = manifest.get("min_version")
    requires_manual = False
    if min_version:
        try:
            requires_manual = local < parse_version(str(min_version))
        except ValueError as exc:
            raise UpdateError(str(exc)) from exc
    size = manifest.get("size")
    return UpdateInfo(
        version=version, url=url, sha256=sha256,
        size=int(size) if isinstance(size, int) and size > 0 else None,
        min_version=str(min_version) if min_version else None,
        requires_manual_install=requires_manual,
    )


def check_for_update(manifest_url: str, current_version: str) -> Optional[UpdateInfo]:
    return evaluate_manifest(fetch_manifest(manifest_url), current_version, manifest_url)


def download(info: UpdateInfo, dest_dir: Path, progress: Optional[Callable[[int, Optional[int]], None]] = None) -> Path:
    """Télécharge l'archive dans `dest_dir` (%TEMP%\\Klepsydrix\\update) en calculant son SHA-256
    au fil de l'eau ; supprime le fichier et lève UpdateIntegrityError si le hash diffère."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / f"Klepsydrix-{info.version}.zip"
    partial = dest_dir / f"Klepsydrix-{info.version}.zip.part"
    limit = info.size if info.size else ARCHIVE_MAX_BYTES
    digest = hashlib.sha256()
    received = 0
    try:
        with _open(info.url) as response, open(partial, "wb") as out:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                received += len(chunk)
                if received > limit:
                    raise UpdateIntegrityError("Archive plus volumineuse qu'annoncé — téléchargement interrompu.")
                digest.update(chunk)
                out.write(chunk)
                if progress:
                    progress(received, info.size)
    except UpdateError:
        partial.unlink(missing_ok=True)
        raise
    except OSError as exc:
        partial.unlink(missing_ok=True)
        raise UpdateError(f"Téléchargement interrompu : {exc}") from exc
    if info.size and received != info.size:
        partial.unlink(missing_ok=True)
        raise UpdateIntegrityError(f"Taille reçue ({received}) différente de la taille annoncée ({info.size}).")
    if not hmac.compare_digest(digest.hexdigest(), info.sha256):
        partial.unlink(missing_ok=True)
        raise UpdateIntegrityError("Hash SHA-256 de l'archive téléchargée invalide — mise à jour refusée.")
    os.replace(partial, target)
    return target


# Fichiers autorisés à la RACINE de l'archive, à côté de `app-<version>/` : la même archive sert
# aussi de distribution portable (à extraire telle quelle, puis double-clic sur Klepsydrix.cmd).
# Jamais extraits lors d'une mise à jour — le lanceur recopie lui-même Klepsydrix.cmd depuis la
# version active (voir __main__.py).
ARCHIVE_ROOT_EXTRAS = {"Klepsydrix.cmd", "LISEZMOI.txt"}


def _safe_members(archive: zipfile.ZipFile, root_name: str) -> list:
    members = []
    for info in archive.infolist():
        name = info.filename.replace("\\", "/")
        parts = [p for p in name.split("/") if p not in ("", ".")]
        if len(parts) == 1 and parts[0] in ARCHIVE_ROOT_EXTRAS and not info.is_dir():
            continue
        if not parts or parts[0] != root_name or ".." in parts or name.startswith("/") or ":" in parts[0]:
            raise UpdateIntegrityError(f"Archive refusée : entrée hors de {root_name}/ ({info.filename!r}).")
        # Liens symboliques (bits Unix de type S_IFLNK) : jamais attendus dans une archive Windows.
        if (info.external_attr >> 16) & 0o170000 == 0o120000:
            raise UpdateIntegrityError(f"Archive refusée : lien symbolique ({info.filename!r}).")
        members.append(info)
    return members


def stage(archive_path: Path, install_root: Path, expected_version: str, require_signature: bool = False) -> str:
    """Extrait l'archive en un NOUVEAU dossier `app-<version>` à côté des autres versions et le
    valide. Retourne son nom. Ne touche jamais à la version active."""
    root_name = version_dir_name(expected_version)
    staging = install_root / f"{root_name}.partial-{uuid.uuid4().hex[:8]}"
    try:
        with zipfile.ZipFile(archive_path) as archive:
            members = _safe_members(archive, root_name)
            staging.mkdir(parents=True)
            for info in members:
                relative = Path(*[p for p in info.filename.replace("\\", "/").split("/") if p not in ("", ".")][1:])
                destination = staging / relative
                if info.is_dir():
                    destination.mkdir(parents=True, exist_ok=True)
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as source, open(destination, "wb") as out:
                    shutil.copyfileobj(source, out)
                # Bit exécutable (archives Linux de test uniquement — sans objet sous Windows).
                mode = (info.external_attr >> 16) & 0o777
                if os.name != "nt" and mode & 0o111:
                    os.chmod(destination, mode & 0o755)
    except zipfile.BadZipFile as exc:
        shutil.rmtree(staging, ignore_errors=True)
        raise UpdateIntegrityError(f"Archive de mise à jour corrompue : {exc}") from exc
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise

    try:
        info = json.loads((staging / BUILD_INFO).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        shutil.rmtree(staging, ignore_errors=True)
        raise UpdateIntegrityError(f"Archive sans {BUILD_INFO} valide : {exc}") from exc
    if info.get("version") != expected_version:
        shutil.rmtree(staging, ignore_errors=True)
        raise UpdateIntegrityError(
            f"L'archive contient la version {info.get('version')!r}, pas {expected_version!r} annoncée par le manifeste."
        )
    interpreter = python_executable(staging)
    if not interpreter.exists():
        shutil.rmtree(staging, ignore_errors=True)
        raise UpdateIntegrityError(f"Archive incomplète : interpréteur {interpreter.name} absent.")
    if require_signature:
        unsigned = [str(p.relative_to(staging)) for p in staging.rglob("*.exe") if not verify_authenticode(p)]
        if unsigned:
            shutil.rmtree(staging, ignore_errors=True)
            raise UpdateIntegrityError(f"Signature Authenticode absente ou invalide : {', '.join(unsigned[:5])}")

    final = install_root / root_name
    if final.exists():
        # Reste d'une tentative précédente, ou ancienne version déjà présente (jamais la version
        # active : le manifeste ne propose qu'une version strictement plus récente).
        shutil.rmtree(final)
    os.replace(staging, final)
    return root_name


def verify_authenticode(path: Path) -> bool:
    """Signature Authenticode valide et approuvée (WinVerifyTrust, sans interface, révocation
    vérifiée sur toute la chaîne). Toujours False hors Windows."""
    if not is_windows():
        return False
    import ctypes
    from ctypes import wintypes

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]

    class WINTRUST_FILE_INFO(ctypes.Structure):
        _fields_ = [("cbStruct", wintypes.DWORD), ("pcwszFilePath", wintypes.LPCWSTR),
                    ("hFile", wintypes.HANDLE), ("pgKnownSubject", ctypes.POINTER(GUID))]

    class WINTRUST_DATA(ctypes.Structure):
        _fields_ = [("cbStruct", wintypes.DWORD), ("pPolicyCallbackData", ctypes.c_void_p),
                    ("pSIPClientData", ctypes.c_void_p), ("dwUIChoice", wintypes.DWORD),
                    ("fdwRevocationChecks", wintypes.DWORD), ("dwUnionChoice", wintypes.DWORD),
                    ("pFile", ctypes.POINTER(WINTRUST_FILE_INFO)), ("dwStateAction", wintypes.DWORD),
                    ("hWVTStateData", wintypes.HANDLE), ("pwszURLReference", wintypes.LPCWSTR),
                    ("dwProvFlags", wintypes.DWORD), ("dwUIContext", wintypes.DWORD),
                    ("pSignatureSettings", ctypes.c_void_p)]

    # WINTRUST_ACTION_GENERIC_VERIFY_V2 {00AAC56B-CD44-11d0-8CC2-00C04FC295EE}
    action = GUID(0x00AAC56B, 0xCD44, 0x11D0, (ctypes.c_ubyte * 8)(0x8C, 0xC2, 0x00, 0xC0, 0x4F, 0xC2, 0x95, 0xEE))
    file_info = WINTRUST_FILE_INFO(ctypes.sizeof(WINTRUST_FILE_INFO), str(path), None, None)
    WTD_UI_NONE, WTD_REVOKE_WHOLECHAIN, WTD_CHOICE_FILE = 2, 1, 1
    WTD_STATEACTION_VERIFY, WTD_STATEACTION_CLOSE = 1, 2
    data = WINTRUST_DATA()
    data.cbStruct = ctypes.sizeof(WINTRUST_DATA)
    data.dwUIChoice = WTD_UI_NONE
    data.fdwRevocationChecks = WTD_REVOKE_WHOLECHAIN
    data.dwUnionChoice = WTD_CHOICE_FILE
    data.pFile = ctypes.pointer(file_info)
    data.dwStateAction = WTD_STATEACTION_VERIFY
    wintrust = ctypes.WinDLL("wintrust")
    wintrust.WinVerifyTrust.argtypes = [wintypes.HWND, ctypes.POINTER(GUID), ctypes.c_void_p]
    wintrust.WinVerifyTrust.restype = ctypes.c_long
    result = wintrust.WinVerifyTrust(None, ctypes.byref(action), ctypes.byref(data))
    data.dwStateAction = WTD_STATEACTION_CLOSE
    wintrust.WinVerifyTrust(None, ctypes.byref(action), ctypes.byref(data))
    return result == 0


def cleanup_downloads(dest_dir: Path) -> None:
    shutil.rmtree(dest_dir, ignore_errors=True)
