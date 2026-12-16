"""
Boîtes de dialogue natives minimales — `MessageBoxW` via ctypes sous Windows (aucune dépendance,
aucune fenêtre console : le lanceur tourne sous pythonw.exe). Hors Windows (tests, poste de dev),
le message est journalisé et la réponse par défaut retenue.
"""
import logging
import sys

from .paths import APP_NAME, is_windows

logger = logging.getLogger("klepsydrix_desktop.dialogs")

_MB_OK, _MB_YESNO, _MB_YESNOCANCEL = 0x0, 0x4, 0x3
_MB_ICONERROR, _MB_ICONQUESTION, _MB_ICONWARNING, _MB_ICONINFORMATION = 0x10, 0x20, 0x30, 0x40
_MB_SETFOREGROUND, _MB_TOPMOST = 0x10000, 0x40000
_IDYES, _IDNO, _IDCANCEL = 6, 7, 2

YES, NO, CANCEL = "yes", "no", "cancel"


def _message_box(text: str, flags: int) -> int:
    import ctypes
    return ctypes.windll.user32.MessageBoxW(None, text, APP_NAME, flags | _MB_SETFOREGROUND | _MB_TOPMOST)


def error(text: str) -> None:
    logger.error(text)
    if is_windows():
        _message_box(text, _MB_OK | _MB_ICONERROR)
    elif sys.stderr:
        print(f"[{APP_NAME}] ERREUR : {text}", file=sys.stderr)


def info(text: str) -> None:
    logger.info(text)
    if is_windows():
        _message_box(text, _MB_OK | _MB_ICONINFORMATION)


def ask_yes_no(text: str, default: bool = False, warning: bool = False) -> bool:
    if not is_windows():
        logger.info("Question (réponse par défaut %s) : %s", default, text)
        return default
    icon = _MB_ICONWARNING if warning else _MB_ICONQUESTION
    return _message_box(text, _MB_YESNO | icon) == _IDYES


def ask_yes_no_cancel(text: str, default: str = NO) -> str:
    if not is_windows():
        logger.info("Question (réponse par défaut %s) : %s", default, text)
        return default
    answer = _message_box(text, _MB_YESNOCANCEL | _MB_ICONQUESTION)
    return {_IDYES: YES, _IDNO: NO}.get(answer, CANCEL)
