import sys
from pathlib import Path

# Le paquet du lanceur (desktop/klepsydrix_desktop) et le backend (racine du dépôt) importables
# sans installation — même disposition que dans la distribution (app-X/app/…).
DESKTOP_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = DESKTOP_DIR.parent
for path in (DESKTOP_DIR, REPO_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
