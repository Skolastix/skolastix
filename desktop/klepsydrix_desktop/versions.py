"""
Dossiers versionnés + pointeur (plan §3.3 point 5) : une mise à jour extrait une NOUVELLE version
dans son propre dossier (`app-0.2.0`) au lieu d'écraser des fichiers en cours d'exécution (Windows
verrouille un .exe/.dll chargé) ; la bascule se résume ensuite à changer le pointeur. Retour
arrière immédiat en prime : l'ancienne version reste sur le disque.

Pointeur = DEUX représentations, toujours réécrites ensemble :
- `current.txt` — la source de vérité (un nom de dossier), lisible par `Klepsydrix.cmd` ;
- `current` — une JONCTION NTFS (lien symbolique hors Windows) vers ce dossier, cible stable des
  raccourcis (menu Démarrer, entrée Run) : `...\\current\\python\\pythonw.exe` désigne toujours la
  version active, sans réécrire aucun raccourci. Une jonction se crée SANS droits administrateur,
  contrairement à un lien symbolique Windows (qui exige l'élévation ou le mode développeur).

La bascule n'a lieu que dans le NOUVEAU process, une fois l'ancien terminé (voir __main__.py,
`--activate`/`--wait-pid`) : plus aucun fichier de l'ancienne version n'est ouvert à ce moment-là.
"""
import logging
import os
import re
import shutil
from pathlib import Path
from typing import Optional

from .paths import VERSION_DIR_PREFIX, is_windows

logger = logging.getLogger("klepsydrix_desktop.versions")

CURRENT_TXT = "current.txt"
PREVIOUS_TXT = "previous.txt"
CURRENT_LINK = "current"

_VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


def parse_version(text: str) -> tuple:
    """Version `MAJEUR.MINEUR.CORRECTIF` stricte (celle de `workspace.package.version`, Cargo.toml)
    — toute autre forme est refusée plutôt que comparée approximativement."""
    match = _VERSION_RE.match(text.strip())
    if not match:
        raise ValueError(f"Version invalide : {text!r} (attendu : X.Y.Z)")
    return tuple(int(part) for part in match.groups())


def version_dir_name(version: str) -> str:
    parse_version(version)
    return f"{VERSION_DIR_PREFIX}{version}"


def _read_pointer(install_root: Path, name: str) -> Optional[str]:
    try:
        value = (install_root / name).read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return value or None


def _write_pointer(install_root: Path, name: str, value: str) -> None:
    tmp = install_root / (name + ".tmp")
    tmp.write_text(value + "\n", encoding="utf-8")
    os.replace(tmp, install_root / name)


def current_name(install_root: Path) -> Optional[str]:
    return _read_pointer(install_root, CURRENT_TXT)


def previous_name(install_root: Path) -> Optional[str]:
    name = _read_pointer(install_root, PREVIOUS_TXT)
    if name and (install_root / name).is_dir():
        return name
    return None


def installed_versions(install_root: Path) -> list:
    """Noms des dossiers de version COMPLETS (les extractions inachevées `*.partial-*` sont
    ignorées), du plus ancien au plus récent."""
    found = []
    for entry in install_root.iterdir():
        if not entry.is_dir() or entry.is_symlink() or not entry.name.startswith(VERSION_DIR_PREFIX):
            continue
        try:
            found.append((parse_version(entry.name[len(VERSION_DIR_PREFIX):]), entry.name))
        except ValueError:
            continue
    return [name for _, name in sorted(found)]


# --- Jonction / lien ---------------------------------------------------------------------------

def _is_link(path: Path) -> bool:
    if path.is_symlink():
        return True
    is_junction = getattr(os.path, "isjunction", None)  # Python ≥ 3.12
    return bool(is_junction and is_junction(path))


def _remove_link(path: Path) -> None:
    if not os.path.lexists(path):
        return
    if not _is_link(path):
        raise RuntimeError(f"{path} existe et n'est pas une jonction/un lien : refus de le supprimer.")
    if is_windows() and not path.is_symlink():
        os.rmdir(path)  # supprime la jonction elle-même, jamais le contenu de sa cible
    else:
        path.unlink()


def _create_link(link: Path, target: Path) -> None:
    if is_windows():
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
    else:
        os.symlink(target, link, target_is_directory=True)


def link_target(install_root: Path) -> Optional[str]:
    link = install_root / CURRENT_LINK
    if not os.path.lexists(link):
        return None
    try:
        return Path(os.path.realpath(link)).name
    except OSError:
        return None


def ensure_link(install_root: Path) -> bool:
    """(Re)crée la jonction `current` si elle ne désigne pas `current.txt`. Retourne False si la
    création a échoué (volume FAT/exFAT sans jonctions…) — le lanceur reste fonctionnel, seuls les
    raccourcis pointant sur `current\\` seraient alors périmés (autostart.py les réécrit)."""
    name = current_name(install_root)
    if not name:
        return False
    if link_target(install_root) == name:
        return True
    link = install_root / CURRENT_LINK
    try:
        _remove_link(link)
        _create_link(link, install_root / name)
        return True
    except (OSError, RuntimeError) as exc:
        logger.warning("Jonction %s -> %s impossible : %s", link, name, exc)
        return False


def activate(install_root: Path, name: str) -> None:
    """Bascule le pointeur vers le dossier de version `name` (qui doit exister et être complet)."""
    target = install_root / name
    if not (target / "build-info.json").exists():
        raise RuntimeError(f"Version incomplète ou absente : {target}")
    old = current_name(install_root)
    if old and old != name:
        _write_pointer(install_root, PREVIOUS_TXT, old)
    _write_pointer(install_root, CURRENT_TXT, name)
    ensure_link(install_root)
    logger.info("Version active : %s (précédente : %s)", name, old)


def ensure_pointer(install_root: Path, running: str) -> None:
    """Pointeur absent ou désignant un dossier inexistant (archive portable lancée sans
    Klepsydrix.cmd, current.txt supprimé à la main…) : on l'aligne sur la version QUI TOURNE —
    jamais laissé vide, sans quoi `prune` ne saurait plus quelle version protéger."""
    name = current_name(install_root)
    if name and (install_root / name / "build-info.json").exists():
        return
    logger.warning("Pointeur de version absent ou invalide (%r) — réaligné sur %s.", name, running)
    activate(install_root, running)


def prune(install_root: Path, running: str) -> list:
    """Supprime les versions ni actives ni précédentes (une seule version de retour arrière est
    conservée — le gain d'en garder davantage ne justifie pas l'espace disque). Best-effort : un
    dossier encore verrouillé est simplement laissé pour un prochain démarrage. Les extractions
    inachevées (`*.partial-*`) sont nettoyées aussi.

    `running` (la version de CE process) est toujours protégée, quoi que disent les pointeurs :
    un pointeur incohérent ne doit jamais pouvoir faire supprimer le code en cours d'exécution."""
    keep = {running, current_name(install_root), previous_name(install_root)}
    removed = []
    for entry in install_root.iterdir():
        if _is_link(entry) or not entry.is_dir() or not entry.name.startswith(VERSION_DIR_PREFIX):
            continue
        if entry.name in keep:
            continue
        try:
            shutil.rmtree(entry)
            removed.append(entry.name)
        except OSError as exc:
            logger.info("Ancienne version %s non supprimée pour l'instant : %s", entry.name, exc)
    return removed
