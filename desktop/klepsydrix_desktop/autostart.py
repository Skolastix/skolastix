"""
Démarrage automatique à l'ouverture de session (plan §3.3, point 6) — OPTIONNEL et DÉSACTIVÉ PAR
DÉFAUT : rien n'est posé tant que l'utilisateur ne l'a pas demandé explicitement, en cochant
- la case « Démarrer Klepsydrix à l'ouverture de session » de l'installateur (décochée par
  défaut, voir desktop/windows/installer.nsi), ou
- l'entrée « Démarrer avec Windows » du menu de l'icône de notification (tray.py).

Mécanisme : une valeur `Klepsydrix` sous `HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run`
— branche UTILISATEUR, aucun droit administrateur, aucun service Windows. La présence de cette
valeur est l'UNIQUE source de vérité du réglage (aucune copie dans desktop.json). Décocher la
supprime purement et simplement.

`--background` : lancé à l'ouverture de session, le serveur démarre sans ouvrir le navigateur
(simple notification de l'icône).
"""
import logging
from pathlib import Path
from typing import Optional

from .paths import is_windows, python_executable
from .versions import CURRENT_LINK, link_target, current_name

logger = logging.getLogger("klepsydrix_desktop.autostart")

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "Klepsydrix"


def supported() -> bool:
    return is_windows()


def expected_command(install_root: Path) -> str:
    """Commande de l'entrée Run — via la jonction `current` (stable d'une version à l'autre) si
    elle est en place, sinon directement vers la version active (réécrite à chaque bascule, voir
    `repair`). DOIT rester identique à celle écrite par installer.nsi."""
    name = current_name(install_root)
    if link_target(install_root) == name and name:
        base = install_root / CURRENT_LINK
    else:
        base = install_root / (name or CURRENT_LINK)
    return f'"{python_executable(base)}" -m klepsydrix_desktop --background'


def _read_value() -> Optional[str]:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
            value, _ = winreg.QueryValueEx(key, VALUE_NAME)
            return value
    except FileNotFoundError:
        return None


def is_enabled() -> bool:
    return supported() and _read_value() is not None


def enable(install_root: Path) -> None:
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, expected_command(install_root))
    logger.info("Démarrage automatique activé.")


def disable() -> None:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, VALUE_NAME)
    except FileNotFoundError:
        pass
    logger.info("Démarrage automatique désactivé.")


def repair(install_root: Optional[Path]) -> None:
    """Si (et seulement si) le démarrage automatique est DÉJÀ activé, réaligne la commande sur
    l'emplacement réel (dossier portable déplacé, jonction indisponible). N'active jamais rien."""
    if not supported() or install_root is None:
        return
    current = _read_value()
    if current is None:
        return
    expected = expected_command(install_root)
    if current != expected:
        enable(install_root)
