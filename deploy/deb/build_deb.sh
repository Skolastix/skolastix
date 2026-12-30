#!/usr/bin/env bash
# Construit le paquet Debian/Ubuntu de Skolastix pour l'architecture de CETTE machine
# (specs/architecture.md §27.J) :
#
#   deploy/deb/dist/skolastix_<version>_<amd64|arm64>.deb
#
# Cible : la dernière Ubuntu LTS (26.04). Le paquet embarque son propre CPython (python-build-standalone,
# via `uv python install`), de la même version mineure que le venv de développement : le module Rust
# et les dépendances compilées n'existent que pour une version de Python (voir §27.J, « Python
# embarqué »). Pas de compilation croisée : un runner par architecture (x86_64 → amd64,
# aarch64 → arm64). Construire sur une distribution à glibc plus ancienne que la cible (Ubuntu
# 24.04 pour 26.04) : l'inverse donnerait un module Rust qui refuse de se charger.
#
# Prérequis : ./install.sh (venv de développement, Rust, npm), uv, dpkg-deb.
#
# Usage :
#   deploy/deb/build_deb.sh                                # tout : wheel, WASM, IHM, paquet
#   deploy/deb/build_deb.sh --skip-wasm --skip-frontend    # réutilise le WASM et l'IHM compilés
#
# Options :
#   --version X.Y.Z     Défaut : workspace.package.version (solverforge_engine/rust/Cargo.toml).
#   --skip-wheel | --skip-wasm | --skip-frontend
#   --out DIR / --work DIR
#                       Défaut : deploy/deb/dist et deploy/deb/build (tous deux gitignorés).
# Variable : DEB_MAINTAINER (champ Maintainer du paquet).
set -euo pipefail

# Racine du dépôt : ce script vit dans deploy/deb/
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BASE_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
RUST_DIR="$BASE_DIR/backend/app/modules/timetable_solver/models/solverforge_engine/rust"
VENV_PY="$BASE_DIR/backend/.venv/bin/python"
OUT_DIR="$SCRIPT_DIR/dist"
WORK_DIR="$SCRIPT_DIR/build"
VERSION=""
MAINTAINER="${DEB_MAINTAINER:-Skolastix <contact@skolastix.app>}"
SKIP_WHEEL=0; SKIP_WASM=0; SKIP_FRONTEND=0
MIN_FREE_GB="${MIN_FREE_GB:-3}"

log()  { echo "==> $*"; }
warn() { echo "⚠️  $*" >&2; }
die()  { echo "❌ $*" >&2; exit 1; }
command_exists() { command -v "$1" >/dev/null 2>&1; }
# Dépendances en pur Python publiées seulement en sources (SDIST_ONLY_ARGS).
# shellcheck source=../../backend/tools/sdist_only_packages.sh
. "$BASE_DIR/backend/tools/sdist_only_packages.sh"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --version) VERSION="$2"; shift 2 ;;
    --out) OUT_DIR="$2"; shift 2 ;;
    --work) WORK_DIR="$2"; shift 2 ;;
    --skip-wheel) SKIP_WHEEL=1; shift ;;
    --skip-wasm) SKIP_WASM=1; shift ;;
    --skip-frontend) SKIP_FRONTEND=1; shift ;;
    -h|--help) sed -n '2,27p' "$0"; exit 0 ;;
    *) die "Argument inconnu : $1 (voir --help)" ;;
  esac
done

check_disk() {
  local avail_kb
  avail_kb="$(df -Pk "$BASE_DIR" | awk 'NR==2 {print $4}')"
  if (( avail_kb < MIN_FREE_GB * 1024 * 1024 )); then
    die "Moins de ${MIN_FREE_GB} Go libres sur le disque ($((avail_kb / 1024)) Mo) avant « $1 »."
  fi
}

# --- Versions, architecture, outillage ----------------------------------------------------------
[[ -x "$VENV_PY" ]] || die "venv de développement introuvable ($VENV_PY) — voir install.sh."
if [[ -z "$VERSION" ]]; then
  VERSION="$(awk '/^\[workspace.package\]/{f=1;next} /^\[/{f=0} f && /^version *=/{gsub(/[" ]/,"",$0); split($0,a,"="); print a[2]; exit}' "$RUST_DIR/Cargo.toml")"
fi
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "Version invalide : '$VERSION' (attendu X.Y.Z)."

case "$(uname -m)" in
  x86_64)  DEB_ARCH=amd64; TRIPLE=x86_64-unknown-linux-gnu;  PBS_ARCH=x86_64 ;;
  aarch64) DEB_ARCH=arm64; TRIPLE=aarch64-unknown-linux-gnu; PBS_ARCH=aarch64 ;;
  *) die "Architecture non prise en charge : $(uname -m) (x86_64 ou aarch64)." ;;
esac

PY_MINOR="$("$VENV_PY" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
PY_TAG="cp${PY_MINOR/./}"
PACKAGE="skolastix_${VERSION}_${DEB_ARCH}.deb"
ROOT="$WORK_DIR/root"
APP="$ROOT/opt/skolastix"

command_exists uv || die "uv introuvable (https://docs.astral.sh/uv/) — sert à obtenir le CPython autonome et à installer les dépendances."
command_exists dpkg-deb || die "dpkg-deb introuvable (paquet dpkg)."
(( SKIP_FRONTEND )) || command_exists npm || die "npm introuvable (ou --skip-frontend)."

log "Skolastix $VERSION — $DEB_ARCH ($TRIPLE), CPython $PY_MINOR, sortie $OUT_DIR/$PACKAGE"
mkdir -p "$OUT_DIR" "$WORK_DIR"

# --- 1. Moteur SolverForge (wheel pour cette architecture) --------------------------------------
WHEEL_DIR="$RUST_DIR/target/wheels/$TRIPLE"
if (( ! SKIP_WHEEL )); then
  check_disk "compilation du wheel $TRIPLE"
  "$RUST_DIR/build_solverforge.sh" --target "$TRIPLE"
fi
WHEEL="$(ls -t "$WHEEL_DIR"/klepsydrix_solver_py-*-"$PY_TAG"-*.whl 2>/dev/null | head -n1 || true)"
[[ -n "$WHEEL" ]] || die "Aucun wheel klepsydrix_solver_py $PY_TAG dans $WHEEL_DIR (relancer sans --skip-wheel)."
log "Wheel SolverForge : $(basename "$WHEEL")"

# --- 2. Moteur WASM + IHM -----------------------------------------------------------------------
if (( ! SKIP_WASM )); then
  check_disk "compilation WASM"
  "$RUST_DIR/build_solverforge.sh" --wasm
fi
if (( ! SKIP_FRONTEND )); then
  [[ -f "$BASE_DIR/frontend/src/modules/timetable_solver/wasm-solver/pkg/klepsydrix_solver_wasm.js" ]] \
    || die "Binaire WASM absent (frontend/src/modules/timetable_solver/wasm-solver/pkg) — relancer sans --skip-wasm."
  log "vite build"
  (cd "$BASE_DIR/frontend" && npm run build >"$WORK_DIR/vite.log" 2>&1) || { cat "$WORK_DIR/vite.log" >&2; die "vite build a échoué."; }
fi
[[ -f "$BASE_DIR/frontend/dist/index.html" ]] || die "frontend/dist absent — relancer sans --skip-frontend."

# --- 3. Arborescence du paquet ------------------------------------------------------------------
check_disk "assemblage du paquet"
rm -rf "$ROOT"
mkdir -p "$APP/app" "$APP/share" "$ROOT/DEBIAN"

log "CPython $PY_MINOR linux-$PBS_ARCH (python-build-standalone, checksum vérifié par uv)"
uv python install "cpython-$PY_MINOR-linux-$PBS_ARCH-gnu" --install-dir "$WORK_DIR/python-cache" --no-bin >/dev/null
PY_SRC="$(ls -d "$WORK_DIR/python-cache"/cpython-"$PY_MINOR".*-linux-"$PBS_ARCH"-gnu | sort -V | tail -n1)"
[[ -x "$PY_SRC/bin/python$PY_MINOR" ]] || die "Interpréteur introuvable dans $PY_SRC."
PY_FULL="$(basename "$PY_SRC" | sed -E 's/^cpython-([0-9.]+)-.*/\1/')"
cp -a "$PY_SRC" "$APP/python"
PY_BIN="$APP/python/bin/python$PY_MINOR"
PY_LIB="$APP/python/lib/python$PY_MINOR"
SITE="$PY_LIB/site-packages"
# Inutile à l'exécution : en-têtes et bibliothèque statique de compilation, tests, IDLE, pip.
rm -rf "$APP/python/include" "$APP/python/share" "$PY_LIB/test" "$PY_LIB/idlelib" "$PY_LIB/turtledemo" \
       "$PY_LIB/ensurepip" "$SITE/"pip* "$PY_LIB"/config-*/*.a

log "Dépendances Python (backend/requirements.txt : versions verrouillées, empreintes vérifiées)"
# Fichier VERROUILLÉ (audit d'architecture du 2026-12-29, SEC-5 point 7) : versions exactes de
# toutes les dépendances, chacune avec ses empreintes SHA-256 ; `--require-hashes` refuse tout
# fichier téléchargé qui n'est pas celui-là. Les outils de test et de build (pytest, maturin) n'y
# sont pas (requirements-dev.txt, requirements-build.txt). Wheels seulement (jamais de compilation à
# l'assemblage), sauf les dépendances en pur Python publiées seulement en sources
# (backend/tools/sdist_only_packages.sh), construites depuis leurs sources vérifiées.
uv pip install --quiet --python "$PY_BIN" --target "$SITE" --require-hashes \
  --only-binary :all: "${SDIST_ONLY_ARGS[@]}" -r "$BASE_DIR/backend/requirements.txt"
# Le moteur SolverForge, construit à l'instant par ce script : sans empreinte connue d'avance, et
# sans dépendance.
uv pip install --quiet --python "$PY_BIN" --target "$SITE" --no-deps "$WHEEL"
for forbidden in timefold jpype JPype1 pytest maturin; do
  if ls "$SITE" | grep -qi "^$forbidden"; then
    die "$forbidden présent dans le paquet — ni JVM ni outils de développement dans ce mode de distribution."
  fi
done
# Scripts d'entrée générés par uv (chemin absolu de l'interpréteur de BUILD) : inutiles, l'application
# se lance par `python -m`.
rm -rf "${SITE:?}/bin"
# Suites de tests embarquées par certaines bibliothèques : jamais importées à l'exécution.
rm -rf "$SITE/networkx/"*/tests "$SITE/networkx/"*/*/tests
# Données CLDR de Babel : seules celles des langues proposées (core/i18n.LANGUAGES : français,
# anglais) et la racine commune servent. Ajouter ici toute nouvelle langue proposée (comme dans
# desktop/windows/build_windows_package.sh).
find "$SITE/babel/locale-data" -name '*.dat' \
  ! -name 'root.dat' ! -name 'fr.dat' ! -name 'fr_*.dat' ! -name 'en.dat' ! -name 'en_*.dat' -delete

# compare_solver_engines.py importe Timefold dès son chargement : exclu comme timefold_engine.
log "Code applicatif (sans timefold_engine, compare_solver_engines ni sources Rust)"
tar -C "$BASE_DIR/backend" \
  --exclude='__pycache__' --exclude='*.pyc' \
  --exclude='app/modules/timetable_solver/models/timefold_engine' --exclude='app/modules/timetable_solver/models/solverforge_engine/rust' \
  --exclude='app/modules/timetable_solver/models/compare_solver_engines.py' \
  -cf - app | { mkdir -p "$APP/app/backend" && tar -C "$APP/app/backend" -xf -; }
[[ -d "$APP/app/backend/app/modules/timetable_solver/models/timefold_engine" ]] && die "timefold_engine copié par erreur."
cp -a "$BASE_DIR/frontend/dist" "$APP/frontend"
cp "$BASE_DIR/instance.example.yaml" "$SCRIPT_DIR/instance.template.yaml" "$APP/share/"

log "Précompilation .pyc (CPython $PY_MINOR, unchecked-hash)"
"$PY_BIN" -m compileall -q -j 0 --invalidation-mode unchecked-hash "$APP/app" "$PY_LIB" >"$WORK_DIR/compileall.log" 2>&1 \
  || { tail -20 "$WORK_DIR/compileall.log" >&2; warn "compileall a signalé des erreurs (fichiers ignorés, voir $WORK_DIR/compileall.log)."; }

GIT_COMMIT="$(git -C "$BASE_DIR" rev-parse --short HEAD 2>/dev/null || echo unknown)"
GIT_DIRTY="$( [[ -n "$(git -C "$BASE_DIR" status --porcelain --untracked-files=no 2>/dev/null)" ]] && echo true || echo false)"
cat > "$APP/build-info.json" <<EOF
{
  "version": "$VERSION",
  "target": "$TRIPLE",
  "python": "$PY_FULL",
  "commit": "$GIT_COMMIT",
  "dirty": $GIT_DIRTY,
  "built_at": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "solver_engine": "solverforge",
  "distribution": "deb"
}
EOF

# Fichiers système : commande, services, rotation des journaux, licence.
install -D -m 0755 "$SCRIPT_DIR/skolastix" "$ROOT/usr/bin/skolastix"
install -D -m 0644 "$SCRIPT_DIR/skolastix.service" "$ROOT/usr/lib/systemd/system/skolastix.service"
install -D -m 0644 "$SCRIPT_DIR/skolastix-solver.service" "$ROOT/usr/lib/systemd/system/skolastix-solver.service"
install -D -m 0644 "$SCRIPT_DIR/logrotate" "$ROOT/etc/logrotate.d/skolastix"
install -D -m 0644 "$BASE_DIR/LICENSE" "$ROOT/usr/share/doc/skolastix/copyright"

# Droits : lisibles par tous, inscriptibles par root seul ; les bits d'exécution d'origine
# (interpréteur, bibliothèques partagées) sont conservés.
chmod -R u+rwX,go+rX,go-w "$ROOT"

# --- 4. Métadonnées et construction -------------------------------------------------------------
INSTALLED_KB="$(du -sk "$ROOT" | cut -f1)"
cat > "$ROOT/DEBIAN/control" <<EOF
Package: skolastix
Version: $VERSION
Architecture: $DEB_ARCH
Maintainer: $MAINTAINER
Installed-Size: $INSTALLED_KB
Depends: libpango-1.0-0 (>= 1.44), libpangoft2-1.0-0 (>= 1.44), libharfbuzz0b, ca-certificates, tzdata
Suggests: postgresql, caddy | nginx, fail2ban
Section: education
Priority: optional
Homepage: https://skolastix.app
Description: gestion des emplois du temps et de la préparation de rentrée des établissements scolaires
 Skolastix sert l'API et l'interface web d'une instance (une ou plusieurs bases d'établissement),
 avec le moteur de résolution SolverForge. Service systemd skolastix, écoutant sur 127.0.0.1,
 à placer derrière un reverse proxy HTTPS.
 .
 Python et toutes les dépendances sont embarqués dans /opt/skolastix ; configuration dans
 /etc/skolastix/instance.yaml, bases dans /var/lib/skolastix, commande d'exploitation skolastix.
EOF
echo "/etc/logrotate.d/skolastix" > "$ROOT/DEBIAN/conffiles"
install -m 0755 "$SCRIPT_DIR/postinst" "$SCRIPT_DIR/prerm" "$SCRIPT_DIR/postrm" "$ROOT/DEBIAN/"

check_disk "construction du .deb"
log "dpkg-deb --build $PACKAGE"
rm -f "$OUT_DIR/$PACKAGE"
dpkg-deb --root-owner-group -Zxz --build "$ROOT" "$OUT_DIR/$PACKAGE" >/dev/null

log "Terminé : $OUT_DIR/$PACKAGE ($(du -h "$OUT_DIR/$PACKAGE" | cut -f1), installé : $((INSTALLED_KB / 1024)) Mo)"
