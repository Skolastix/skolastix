"""
Point d'entrée : `pythonw.exe -m skolastix_desktop [options]`.

Séquence de démarrage :
 1. dossiers de données, journal du lanceur, sorties standard redirigées si absentes (pythonw) ;
 2. `--wait-pid` : attend la fin du lanceur précédent (redémarrage, mise à jour, retour arrière) ;
 3. verrou d'instance — déjà pris : ouvre le navigateur sur l'instance active et s'arrête ;
 4. `--activate` : bascule le pointeur de version (uniquement maintenant : l'ancien process est
    terminé, plus aucun de ses fichiers n'est ouvert) ;
 5. instance.yaml (premier lancement) + environnement du serveur ; refus de tout réglage hors
    périmètre (SQLite + SolverForge) ;
 6. premier lancement : assistant de création de la base par défaut ;
 7. serveur sur 127.0.0.1 ; en cas d'échec juste après une mise à jour, retour automatique à la
    version précédente ;
 8. navigateur (sauf `--background`), vérification des mises à jour (une fois, si activée),
    icône de notification — bloquant jusqu'à « Quitter ».
"""
import argparse
import logging
import os
import sys
import threading
import webbrowser
from logging.handlers import RotatingFileHandler

from . import autostart, dialogs, versions
from .instance_config import (
    DesktopConfigError,
    assert_supported_configuration,
    ensure_instance_yaml,
    environment,
    server_url,
)
from .paths import detect_layout, ensure_backend_importable
from .settings_store import DesktopSettings
from .single_instance import (
    InstanceLock,
    clear_instance_info,
    port_is_free,
    read_instance_info,
    wait_for_pid_exit,
    write_instance_info,
)

logger = logging.getLogger("skolastix_desktop")

EXIT_OK, EXIT_ERROR, EXIT_CANCELLED = 0, 1, 2


def parse_args(argv=None):
    parser = argparse.ArgumentParser(prog="skolastix_desktop", description="Lanceur Skolastix autonome (Windows).")
    parser.add_argument("--background", action="store_true",
                        help="Démarrer sans ouvrir le navigateur (ouverture de session).")
    parser.add_argument("--no-tray", action="store_true",
                        help="Sans icône de notification : serveur au premier plan jusqu'à Ctrl+C (diagnostic, tests).")
    parser.add_argument("--port", type=int, help="Port local (sinon desktop.json).")
    parser.add_argument("--wait-pid", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--activate", help=argparse.SUPPRESS)
    parser.add_argument("--post-update", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--update-now", action="store_true",
                        help="Vérifie le flux de mise à jour et installe sans question une version plus récente "
                             "(déploiement scripté ; refuse si une résolution est en cours).")
    parser.add_argument("--init-demo", action="store_true",
                        help="Premier lancement sans assistant : crée la base de démonstration.")
    parser.add_argument("--version", action="store_true", help="Affiche la version et quitte.")
    return parser.parse_args(argv)


def _setup_logging(layout) -> None:
    layout.ensure_data_dirs()
    # pythonw.exe : aucune sortie standard (None). Tout `print` (init_db…) ou handler de flux
    # échouerait en silence — redirigés vers un fichier pour ne rien perdre.
    if sys.stdout is None or sys.stderr is None:
        stream = open(layout.logs_dir / "console.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or stream
        sys.stderr = sys.stderr or stream
    handler = RotatingFileHandler(layout.logs_dir / "launcher.log", maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def _open_existing_instance(layout, background: bool) -> int:
    info = read_instance_info(layout.instance_json)
    logger.info("Une instance est déjà active (%s) — pas de second serveur.", info)
    if not background and info and info.get("url"):
        webbrowser.open(info["url"])
    return EXIT_OK


def _passthrough_args(args) -> list:
    """Options du lancement courant à conserver lors d'une relance (voir DesktopApp.relaunch)."""
    extra = ["--no-tray"] if args.no_tray else []
    if args.port:
        extra += ["--port", str(args.port)]
    return extra


def _rollback_after_failed_update(layout, args, reason: str) -> int:
    previous = versions.previous_name(layout.install_root)
    if not previous:
        dialogs.error(f"La nouvelle version n'a pas démarré ({reason}) et aucune version précédente n'est disponible.")
        return EXIT_ERROR
    logger.error("Échec du démarrage après mise à jour (%s) — retour à %s.", reason, previous)
    versions.activate(layout.install_root, previous)
    # Ne plus la reproposer au démarrage : elle échouerait de la même façon (reste installable à
    # la main depuis le menu de l'icône, une fois la cause corrigée).
    settings = DesktopSettings.load(layout.desktop_json)
    settings.update.skipped_version = layout.version
    settings.save(layout.desktop_json)
    from .app import _detached_popen
    from .paths import python_executable
    _detached_popen([str(python_executable(layout.install_root / previous)), "-m", "skolastix_desktop",
                     "--wait-pid", str(os.getpid()), "--background", *_passthrough_args(args)])
    dialogs.error(
        f"La version {layout.version} n'a pas pu démarrer ({reason}). Skolastix est revenu "
        f"automatiquement à la version précédente ({previous}). Détail dans le dossier des journaux."
    )
    return EXIT_ERROR


def _sync_portable_launcher(layout) -> None:
    """Skolastix.cmd (racine d'installation) suit la version active — une mise à jour n'extrait
    jamais rien hors de son propre dossier app-<version> (voir updater.ARCHIVE_ROOT_EXTRAS)."""
    source = layout.app_dir / "Skolastix.cmd"
    target = layout.install_root / "Skolastix.cmd"
    try:
        if source.exists() and (not target.exists() or target.read_bytes() != source.read_bytes()):
            target.write_bytes(source.read_bytes())
    except OSError as exc:
        logger.warning("Skolastix.cmd non mis à jour : %s", exc)


def main(argv=None) -> int:
    args = parse_args(argv)
    layout = detect_layout()
    if args.version:
        print(layout.version)
        return EXIT_OK
    _setup_logging(layout)
    logger.info("Démarrage du lanceur %s (%s), données : %s", layout.version, layout.app_dir, layout.data_root)

    if args.wait_pid:
        wait_for_pid_exit(args.wait_pid, timeout=90)

    lock = InstanceLock(layout.lock_file)
    if not lock.acquire(timeout=30 if args.wait_pid else 0):
        return _open_existing_instance(layout, args.background)

    try:
        return _run(args, layout, lock)
    except Exception as exc:
        logger.exception("Échec du lanceur")
        # Juste après une mise à jour, TOUTE erreur de démarrage (pas seulement celle du serveur)
        # ramène à la version précédente plutôt que de laisser le poste sur une version cassée.
        if args.post_update and layout.packaged:
            return _rollback_after_failed_update(layout, args, str(exc))
        if isinstance(exc, DesktopConfigError):
            dialogs.error(str(exc))
        else:
            dialogs.error(f"Erreur inattendue : {exc}\n\nDétail dans {layout.logs_dir}")
        return EXIT_ERROR
    finally:
        clear_instance_info(layout.instance_json)
        lock.release()


def _run(args, layout, lock) -> int:
    if args.activate:
        if not layout.packaged:
            raise DesktopConfigError("--activate n'a de sens que dans une installation (dossiers app-*).")
        versions.activate(layout.install_root, args.activate)
    elif layout.packaged:
        versions.ensure_pointer(layout.install_root, layout.app_dir.name)
        versions.ensure_link(layout.install_root)
    if layout.packaged:
        _sync_portable_launcher(layout)

    settings = DesktopSettings.load(layout.desktop_json)
    port = args.port or settings.port
    if not port_is_free(port):
        raise DesktopConfigError(
            f"Le port local {port} est déjà utilisé par une autre application. Choisissez un autre "
            f"port (clé \"port\") dans {layout.desktop_json}, puis relancez Skolastix."
        )

    ensure_instance_yaml(layout)
    os.environ.update(environment(layout, port))
    sys.dont_write_bytecode = True
    ensure_backend_importable(layout)
    assert_supported_configuration()

    from . import first_run
    if not first_run.default_database_exists():
        if args.init_demo:
            first_run.initialize_demo()
        elif first_run.run_wizard() is None:
            logger.info("Premier lancement annulé par l'utilisateur.")
            return EXIT_CANCELLED

    from .server import EmbeddedServer, ServerStartError
    server = EmbeddedServer(port)
    try:
        server.start()
    except ServerStartError as exc:
        raise DesktopConfigError(str(exc)) from exc

    url = server_url(port)
    write_instance_info(layout.instance_json, port, url, layout.version)
    if layout.packaged:
        autostart.repair(layout.install_root)
        removed = versions.prune(layout.install_root, running=layout.app_dir.name)
        if removed:
            logger.info("Anciennes versions supprimées : %s", removed)
    if args.post_update:
        logger.info("Mise à jour appliquée : version %s active.", layout.version)

    from .app import DesktopApp
    app = DesktopApp(layout, settings, server)
    app.passthrough_args = _passthrough_args(args)
    if not args.background and settings.open_browser_on_start:
        app.open_ui()
    if args.update_now:
        threading.Thread(target=app.update_now, name="skolastix-update-now", daemon=True).start()
    else:
        app.start_update_check_thread()

    try:
        if args.no_tray:
            _run_foreground(app)
        else:
            from .tray import run_tray
            run_tray(app, show_started_notification=args.background or args.post_update)
    finally:
        server.stop()
    return EXIT_OK


def _run_foreground(app) -> None:
    """Sans icône : jusqu'à Ctrl+C (ou un `quit` du contrôleur, ex. relance après mise à jour)."""
    import signal
    stop = threading.Event()
    app.set_quit_callback(stop.set)
    # Arrêt propre sur SIGTERM/SIGINT (y compris quand SIGINT était ignoré à l'héritage, cas d'un
    # lancement en arrière-plan) — jamais une mort brutale qui laisserait le port occupé.
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: stop.set())
    print(f"Skolastix {app.layout.version} — {app.url} (Ctrl+C pour arrêter)", flush=True)
    try:
        while not stop.wait(0.5):
            if not app.server.running:
                logger.error("Le serveur s'est arrêté de lui-même.")
                break
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    sys.exit(main())
