"""
Préférences du lanceur (`%LOCALAPPDATA%\\Klepsydrix\\desktop.json`) — distinctes d'instance.yaml,
qui reste la configuration du SERVEUR (même fichier, même format que toute autre instance).

Le démarrage automatique n'est PAS stocké ici : sa seule source de vérité est la présence de la
valeur `Klepsydrix` sous `HKCU\\...\\Run` (voir autostart.py) — posée par la case de l'installateur
ou par la bascule du menu de l'icône, désactivée par défaut dans les deux cas. Deux sources de
vérité pour un même réglage finiraient par diverger.
"""
import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

# Port local par défaut : loin des ports de développement courants (3000, 5173, 8000, 8080) pour
# limiter le risque de conflit sur un poste qui fait tourner autre chose.
DEFAULT_PORT = 47390


@dataclass
class UpdatePreferences:
    # Vérification au DÉMARRAGE uniquement, jamais en tâche de fond pendant une session (§3.3 pt 5).
    check_on_startup: bool = True
    # Surcharge de l'URL du manifeste (flux de test, miroir interne) — sinon celle de build-info.
    manifest_url: Optional[str] = None
    # Version que l'utilisateur a choisi d'ignorer (plus proposée au démarrage, reste installable
    # depuis le menu de l'icône).
    skipped_version: Optional[str] = None


@dataclass
class DesktopSettings:
    port: int = DEFAULT_PORT
    open_browser_on_start: bool = True
    update: UpdatePreferences = field(default_factory=UpdatePreferences)

    @classmethod
    def load(cls, path: Path) -> "DesktopSettings":
        if not path.exists():
            return cls()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            # Fichier illisible/corrompu : on repart des défauts plutôt que de refuser de démarrer
            # — rien d'irremplaçable n'est stocké ici.
            return cls()
        update_raw = raw.get("update") or {}
        update = UpdatePreferences(**{k: v for k, v in update_raw.items() if k in UpdatePreferences.__dataclass_fields__})
        port = raw.get("port", DEFAULT_PORT)
        if not isinstance(port, int) or not (1024 <= port <= 65535):
            port = DEFAULT_PORT
        return cls(port=port, open_browser_on_start=bool(raw.get("open_browser_on_start", True)), update=update)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
