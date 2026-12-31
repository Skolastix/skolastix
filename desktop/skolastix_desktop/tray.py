"""
Icône de la zone de notification (plan §3.3, point 7) — `pystray`, dans le process du lanceur :
la boucle d'icône occupe le thread principal (exigence Win32), le serveur uvicorn tourne dans un
thread d'arrière-plan (server.py). Option retenue plutôt qu'un lanceur natif séparé : un seul
process à surveiller, et l'état des résolutions est consulté directement (SolverState) au lieu
d'être sondé par HTTP.

Menu : Ouvrir (action par défaut, double-clic) · état serveur/résolution · dossiers données/
journaux · « Démarrer avec Windows » (case, DÉCOCHÉE par défaut) · mises à jour · retour à la
version précédente · Redémarrer · Quitter (arrêt propre, port libéré).
"""
import logging
import threading
from pathlib import Path

from .app import DesktopApp
from .paths import APP_NAME

logger = logging.getLogger("skolastix_desktop.tray")

REFRESH_SECONDS = 3.0


def _load_icon_image():
    from PIL import Image, ImageDraw
    path = Path(__file__).resolve().parent / "resources" / "icon.png"
    if path.exists():
        return Image.open(path)
    # Repli : carré sarcelle (#0F766E, couleur du favicon) si la ressource manquait.
    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    ImageDraw.Draw(image).rounded_rectangle((0, 0, 63, 63), radius=12, fill=(15, 118, 110, 255))
    return image


def run_tray(app: DesktopApp, show_started_notification: bool) -> None:
    import pystray
    from pystray import Menu, MenuItem

    def spawn(action):
        # Les actions peuvent ouvrir une boîte de dialogue modale ou télécharger : jamais dans le
        # thread de la boucle d'icône, qui doit rester réactif.
        def handler(icon, item):
            threading.Thread(target=action, daemon=True).start()
        return handler

    def update_label(item):
        info = app.available_update
        return f"Installer la version {info.version}" if info else "Installer la mise à jour"

    menu = Menu(
        MenuItem("Ouvrir Skolastix", lambda icon, item: app.open_ui(), default=True),
        MenuItem(lambda item: app.status_text(), None, enabled=False),
        Menu.SEPARATOR,
        MenuItem("Ouvrir le dossier des données", lambda icon, item: app.open_folder(app.layout.data_root)),
        MenuItem("Ouvrir le dossier des journaux", lambda icon, item: app.open_folder(app.layout.logs_dir)),
        Menu.SEPARATOR,
        MenuItem(
            "Démarrer avec Windows", lambda icon, item: app.toggle_autostart(),
            checked=lambda item: app.autostart_enabled(),
            visible=lambda item: app.layout.packaged,
        ),
        MenuItem(
            "Rechercher les mises à jour au démarrage", lambda icon, item: app.toggle_update_check(),
            checked=lambda item: app.settings.update.check_on_startup,
            visible=lambda item: app.updates_supported,
        ),
        MenuItem("Rechercher une mise à jour maintenant",
                 spawn(lambda: _check_now(app)), visible=lambda item: app.updates_supported),
        MenuItem(update_label, spawn(lambda: app.install_update()),
                 visible=lambda item: app.available_update is not None and not app.available_update.requires_manual_install),
        MenuItem(lambda item: f"Revenir à la version précédente ({app.previous_version()})",
                 spawn(app.rollback), visible=lambda item: app.previous_version() is not None),
        Menu.SEPARATOR,
        MenuItem("Redémarrer le serveur", spawn(app.restart)),
        MenuItem("Quitter", spawn(app.quit)),
    )

    icon = pystray.Icon("skolastix", _load_icon_image(), f"{APP_NAME} {app.layout.version}", menu)
    stop_refresh = threading.Event()

    def notify(message: str):
        logger.info("Notification : %s", message)
        try:
            icon.notify(message, APP_NAME)
        except Exception:  # noqa: BLE001 — notifications indisponibles (certains bureaux Linux) : non bloquant
            pass

    app.notify = notify

    def quit_tray():
        stop_refresh.set()
        icon.stop()

    app.set_quit_callback(quit_tray)

    def refresh_loop():
        # pystray n'évalue les libellés dynamiques (état, résolution en cours) qu'à la
        # reconstruction du menu : rafraîchissement périodique léger.
        while not stop_refresh.wait(REFRESH_SECONDS):
            try:
                icon.update_menu()
            except Exception:  # noqa: BLE001 — rafraîchissement au mieux : un échec n'arrête pas la boucle
                pass

    def setup(icon):
        icon.visible = True
        threading.Thread(target=refresh_loop, daemon=True).start()
        if show_started_notification:
            notify(f"Skolastix est démarré — {app.url}")

    icon.run(setup=setup)


def _check_now(app: DesktopApp) -> None:
    info = app.check_for_update(interactive=True)
    if info is not None:
        app.offer_update(info)
