"""
Où vit quoi — séparation stricte code / données (plan §3.3, point 2).

Distribution installée (ou archive portable) :

    <racine d'installation>              %LOCALAPPDATA%\\Programs\\Klepsydrix (installateur)
        current.txt                      nom du dossier de version active ("app-0.2.0")
        previous.txt                     version précédente (retour arrière)
        current\\                         jonction NTFS -> app-<version active> (raccourcis, Run)
        app-0.2.0\\                       UNE version, jamais modifiée après extraction
            build-info.json              version, cible, URL du flux de mise à jour
            python\\                      CPython autonome (python-build-standalone) + dépendances
            app\\backend\\  app\\klepsydrix_desktop\\
            frontend\\                    sortie de `vite build`
            gtk\\                         bibliothèques Pango de WeasyPrint (impression PDF)
        Klepsydrix.cmd                   lanceur de secours (archive portable)

    %LOCALAPPDATA%\\Klepsydrix            DONNÉES — jamais touchées par une mise à jour
        instance.yaml                    généré au premier lancement (secret_key aléatoire)
        desktop.json                     préférences du lanceur (port, mises à jour)
        data\\*.db                        bases SQLite
        logs\\                            klepsydrix.log (backend), launcher.log, console.log
        klepsydrix.lock / instance.json  instance unique

Hors distribution (dépôt de développement), `app_dir` est la racine du dépôt et il n'y a pas de
racine d'installation : la mise à jour automatique est alors désactivée d'office.
"""
import json
import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

APP_NAME = "Klepsydrix"
BUILD_INFO = "build-info.json"
VERSION_DIR_PREFIX = "app-"

# Variable d'environnement de surcharge de la racine des données — tests et vérifications
# (« aucune écriture ailleurs que dans ce dossier », plan §3.3 point 2), jamais nécessaire en usage
# normal.
HOME_ENV = "KLEPSYDRIX_HOME"


def is_windows() -> bool:
    return os.name == "nt"


def default_data_root() -> Path:
    override = os.environ.get(HOME_ENV)
    if override:
        return Path(override).expanduser().resolve()
    if is_windows():
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / APP_NAME
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / APP_NAME.lower()


@dataclass(frozen=True)
class Layout:
    app_dir: Path                    # dossier de la version qui s'exécute (ou racine du dépôt)
    install_root: Optional[Path]     # parent des dossiers app-* (None hors distribution)
    data_root: Path
    build_info: dict

    # --- code ---------------------------------------------------------------------------------
    @property
    def packaged(self) -> bool:
        return self.install_root is not None

    @property
    def version(self) -> str:
        return self.build_info.get("version", "0.0.0-dev")

    @property
    def frontend_dist(self) -> Path:
        # Distribution : la sortie de `vite build` est copiée telle quelle dans `frontend/`. Dépôt :
        # `frontend/` est le SOURCE Vite (son index.html charge /src/main.ts — inutilisable sans
        # Vite), l'IHM compilée est dans `frontend/dist`.
        dist = self.app_dir / "frontend" / "dist"
        return dist if dist.is_dir() else self.app_dir / "frontend"

    @property
    def gtk_bin(self) -> Path:
        return self.app_dir / "gtk" / "bin"

    @property
    def instance_template(self) -> Path:
        return Path(__file__).resolve().parent / "resources" / "instance.template.yaml"

    # --- données ------------------------------------------------------------------------------
    @property
    def data_dir(self) -> Path:
        return self.data_root / "data"

    @property
    def logs_dir(self) -> Path:
        return self.data_root / "logs"

    @property
    def instance_yaml(self) -> Path:
        return self.data_root / "instance.yaml"

    @property
    def desktop_json(self) -> Path:
        return self.data_root / "desktop.json"

    @property
    def lock_file(self) -> Path:
        return self.data_root / "klepsydrix.lock"

    @property
    def instance_json(self) -> Path:
        return self.data_root / "instance.json"

    @property
    def update_tmp(self) -> Path:
        # %TEMP%\Klepsydrix\update — plan §3.3 point 5.
        return Path(tempfile.gettempdir()) / APP_NAME / "update"

    def ensure_data_dirs(self) -> None:
        for directory in (self.data_root, self.data_dir, self.logs_dir):
            directory.mkdir(parents=True, exist_ok=True)


def python_executable(version_dir: Path, windowed: bool = True) -> Path:
    """Interpréteur embarqué d'un dossier de version — `pythonw.exe` (aucune console) sous
    Windows, `python/bin/python3` pour une archive Linux de test."""
    if is_windows():
        return version_dir / "python" / ("pythonw.exe" if windowed else "python.exe")
    return version_dir / "python" / "bin" / "python3"


def read_build_info(app_dir: Path) -> dict:
    path = app_dir / BUILD_INFO
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def detect_layout(app_dir: Optional[Path] = None, data_root: Optional[Path] = None) -> Layout:
    """`app_dir` par défaut : deux niveaux au-dessus de ce paquet — `app-X/app/klepsydrix_desktop`
    en distribution, `<dépôt>/desktop/klepsydrix_desktop` en développement."""
    if app_dir is None:
        app_dir = Path(__file__).resolve().parents[2]
    app_dir = Path(app_dir).resolve()
    build_info = read_build_info(app_dir)
    install_root = app_dir.parent if build_info and app_dir.name.startswith(VERSION_DIR_PREFIX) else None
    return Layout(
        app_dir=app_dir,
        install_root=install_root,
        data_root=Path(data_root).resolve() if data_root else default_data_root(),
        build_info=build_info,
    )


def backend_import_root(layout: Layout) -> Path:
    """Dossier à placer dans sys.path pour `import backend.app.main` — `app-X/app` en distribution
    (le `._pth` de l'interpréteur embarqué l'y met déjà), la racine du dépôt en développement."""
    packaged = layout.app_dir / "app"
    return packaged if (packaged / "backend").is_dir() else layout.app_dir


def ensure_backend_importable(layout: Layout) -> None:
    root = str(backend_import_root(layout))
    if root not in sys.path:
        sys.path.insert(0, root)
