#!/usr/bin/env bash
# Construit la distribution Windows autonome de Skolastix (plan_migration_multi_solver.md §3.3) —
# depuis Linux (ou n'importe quel hôte), sans machine Windows :
#
#   desktop/dist/Skolastix-<version>-win-x64.zip     archive PORTABLE et paquet de MISE À JOUR
#                                                      (même fichier : app-<version>/ + Skolastix.cmd)
#   desktop/dist/Skolastix-<version>-setup.exe       installateur NSIS « utilisateur courant », sans UAC
#   desktop/dist/latest.json                          manifeste du flux de mise à jour
#   desktop/dist/SHA256SUMS
#
# À publier tels quels sur une GitHub Release `v<version>` (le manifeste pointe sur
# releases/download/v<version>/…, et chaque installation interroge releases/latest/download/latest.json).
#
# Contenu de app-<version>/ — AUCUNE JVM, aucun service : seul le moteur Rust (SolverForge) est
# embarqué, avec SQLite (module standard de Python) :
#   python/     CPython autonome Windows x86_64 (python-build-standalone, via `uv python install`),
#               même version MINEURE que le venv de développement (les .pyd en dépendent) ;
#               dépendances installées dans python/Lib/site-packages (wheels win_amd64 uniquement,
#               versions et empreintes verrouillées par desktop/requirements-windows.txt, elles-mêmes
#               imposées par backend/requirements.txt), dont klepsydrix_solver_py ;
#               python312._pth : chemins figés (PYTHONPATH et site utilisateur ignorés).
#   app/        backend/app (SANS timefold_engine/ ni les sources Rust) + skolastix_desktop/
#   frontend/   sortie de `vite build` (binaire WASM du mode client compris)
#   gtk/        Pango & co. pour WeasyPrint (impression PDF), depuis MSYS2, SHA-256 vérifiés
#   build-info.json
#
# Tous les .py sont précompilés (--invalidation-mode unchecked-hash) : le dossier de version reste
# en lecture seule après extraction, aucun .pyc écrit au premier lancement.
#
# Usage :
#   desktop/windows/build_windows_package.sh                    # tout : wheel Windows, WASM, IHM, paquet
#   desktop/windows/build_windows_package.sh --skip-wheel --skip-wasm --skip-frontend   # réutilise l'existant
#   desktop/windows/build_windows_package.sh --sign-cmd 'osslsigncode sign -pkcs12 c.pfx -readpass p.txt -t http://timestamp.digicert.com -in "$IN" -out "$OUT"'
#
# Options :
#   --version X.Y.Z        Défaut : workspace.package.version (solverforge_engine/rust/Cargo.toml),
#                          la version unique du produit — VersionInfo de l'installateur comprise.
#   --min-version X.Y.Z    Plus ancienne version qui peut se mettre à jour AUTOMATIQUEMENT vers
#                          celle-ci (latest.json) — à relever en cas de rupture. Défaut : aucune.
#   --release-url URL      Défaut : https://github.com/skolastix/skolastix/releases
#   --skip-wheel | --skip-wasm | --skip-frontend | --skip-gtk | --skip-installer
#   --sign-cmd CMD         Commande de signature Authenticode appliquée à chaque .exe/.dll/.pyd
#                          produit ou embarqué puis à l'installateur ($IN/$OUT en variables). Active
#                          "signed": true dans build-info.json : la mise à jour automatique exigera
#                          alors une signature valide sur toute version suivante.
#   --out DIR / --work DIR Défaut : desktop/dist et desktop/build (tous deux gitignorés), à côté
#                          du code qu'ils empaquettent plutôt qu'à la racine du dépôt.
set -euo pipefail

# Racine du dépôt : ce script vit dans desktop/windows/.
BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
RUST_DIR="$BASE_DIR/backend/app/modules/timetable_solver/models/solverforge_engine/rust"
VENV_PY="$BASE_DIR/backend/.venv/bin/python"
TARGET="x86_64-pc-windows-msvc"
OUT_DIR="$BASE_DIR/desktop/dist"
WORK_DIR="$BASE_DIR/desktop/build"
RELEASE_URL="https://github.com/skolastix/skolastix/releases"
VERSION=""
MIN_VERSION=""
SIGN_CMD=""
SKIP_WHEEL=0; SKIP_WASM=0; SKIP_FRONTEND=0; SKIP_GTK=0; SKIP_INSTALLER=0
# Marge disque minimale (Go) avant chaque étape lourde — un disque plein en cours de build a déjà
# fait tomber l'environnement (voir plan §3.2, « point ouvert »).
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
    --min-version) MIN_VERSION="$2"; shift 2 ;;
    --release-url) RELEASE_URL="${2%/}"; shift 2 ;;
    --sign-cmd) SIGN_CMD="$2"; shift 2 ;;
    --out) OUT_DIR="$2"; shift 2 ;;
    --work) WORK_DIR="$2"; shift 2 ;;
    --skip-wheel) SKIP_WHEEL=1; shift ;;
    --skip-wasm) SKIP_WASM=1; shift ;;
    --skip-frontend) SKIP_FRONTEND=1; shift ;;
    --skip-gtk) SKIP_GTK=1; shift ;;
    --skip-installer) SKIP_INSTALLER=1; shift ;;
    -h|--help) sed -n '2,52p' "$0"; exit 0 ;;
    *) die "Argument inconnu : $1 (voir --help)" ;;
  esac
done

check_disk() {
  local avail_kb
  avail_kb="$(df -Pk "$BASE_DIR" | awk 'NR==2 {print $4}')"
  if (( avail_kb < MIN_FREE_GB * 1024 * 1024 )); then
    die "Moins de ${MIN_FREE_GB} Go libres sur le disque ($((avail_kb / 1024)) Mo) avant « $1 » — libérer de la place (ex. cargo clean sur une cible inutilisée) avant de continuer."
  fi
}

# --- Versions & outillage -----------------------------------------------------------------------
[[ -x "$VENV_PY" ]] || die "venv de développement introuvable ($VENV_PY) — voir install.sh."
if [[ -z "$VERSION" ]]; then
  VERSION="$(awk '/^\[workspace.package\]/{f=1;next} /^\[/{f=0} f && /^version *=/{gsub(/[" ]/,"",$0); split($0,a,"="); print a[2]; exit}' "$RUST_DIR/Cargo.toml")"
fi
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "Version invalide : '$VERSION' (attendu X.Y.Z)."
[[ -z "$MIN_VERSION" || "$MIN_VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "--min-version invalide : '$MIN_VERSION'."
PY_MINOR="$("$VENV_PY" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
PY_TAG="cp${PY_MINOR/./}"
PTH_NAME="python${PY_MINOR/./}._pth"
APP_NAME="app-$VERSION"
STAGE="$WORK_DIR/stage"
APP="$STAGE/$APP_NAME"
ZIP_NAME="Skolastix-$VERSION-win-x64.zip"
SETUP_NAME="Skolastix-$VERSION-setup.exe"

command_exists uv || die "uv introuvable (https://docs.astral.sh/uv/) — sert à obtenir CPython Windows et à installer les wheels win_amd64."
(( SKIP_FRONTEND )) || command_exists npm || die "npm introuvable (ou --skip-frontend)."
(( SKIP_GTK )) || command_exists zstd || die "zstd introuvable (ou --skip-gtk)."
MAKENSIS="${MAKENSIS:-makensis}"
(( SKIP_INSTALLER )) || command_exists "$MAKENSIS" || die "makensis introuvable (apt install nsis, ou MAKENSIS=<chemin> NSISDIR=<share/nsis>, ou --skip-installer)."

log "Skolastix $VERSION — Windows x86_64, CPython $PY_MINOR ($PY_TAG), sortie $OUT_DIR"
mkdir -p "$OUT_DIR" "$WORK_DIR"

# --- 1. Moteur SolverForge (wheel win_amd64) ---------------------------------------------------
WHEEL_DIR="$RUST_DIR/target/wheels/$TARGET"
if (( ! SKIP_WHEEL )); then
  check_disk "compilation du wheel Windows"
  "$RUST_DIR/build_solverforge.sh" --target "$TARGET"
fi
WHEEL="$(ls -t "$WHEEL_DIR"/klepsydrix_solver_py-*-"$PY_TAG"-*win_amd64.whl 2>/dev/null | head -n1 || true)"
[[ -n "$WHEEL" ]] || die "Aucun wheel klepsydrix_solver_py $PY_TAG win_amd64 dans $WHEEL_DIR (relancer sans --skip-wheel)."
log "Wheel SolverForge : $(basename "$WHEEL")"

# --- 2. Moteur WASM + IHM ------------------------------------------------------------------------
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

# --- 3. Dossier de version ----------------------------------------------------------------------
check_disk "assemblage du paquet"
rm -rf "$STAGE"
mkdir -p "$APP/app"

log "CPython $PY_MINOR Windows x86_64 (python-build-standalone, checksum vérifié par uv)"
uv python install "cpython-$PY_MINOR-windows-x86_64-none" --install-dir "$WORK_DIR/python-cache" --no-bin >/dev/null
PY_SRC="$(ls -d "$WORK_DIR/python-cache"/cpython-"$PY_MINOR".*-windows-x86_64-none | sort -V | tail -n1)"
[[ -f "$PY_SRC/pythonw.exe" ]] || die "Interpréteur Windows introuvable dans $PY_SRC."
PY_FULL="$(basename "$PY_SRC" | sed -E 's/^cpython-([0-9.]+)-.*/\1/')"
cp -a "$PY_SRC" "$APP/python"
# uv ajoute un lien symbolique de commodité (python -> …) sans objet sous Windows, et qu'une
# archive de mise à jour n'a pas le droit de contenir (updater.py refuse tout lien).
find "$APP/python" -type l -delete
# Inutile à l'exécution : en-têtes/bibliothèques de compilation, scripts, tests, IDLE, pip.
rm -rf "$APP/python/include" "$APP/python/libs" "$APP/python/Scripts" \
       "$APP/python/Lib/test" "$APP/python/Lib/idlelib" "$APP/python/Lib/turtledemo" \
       "$APP/python/Lib/ensurepip" "$APP/python/Lib/site-packages/"pip*
# Chemins de recherche FIGÉS (relatifs à ce fichier) : la présence d'un ._pth isole l'interpréteur
# de tout Python global, de PYTHONPATH et du site utilisateur du poste.
printf '%s\r\n' "DLLs" "Lib" "Lib\\site-packages" "..\\app" "import site" > "$APP/python/$PTH_NAME"

log "Dépendances Python win_amd64 (desktop/requirements-windows.txt : versions verrouillées, empreintes vérifiées)"
# Fichier VERROUILLÉ (audit d'architecture du 2026-12-29, SEC-5 point 7), produit pour cette
# plateforme depuis desktop/requirements-windows.in avec les versions de backend/requirements.txt :
# `--require-hashes` refuse tout fichier téléchargé qui n'est pas celui-là. Wheels seulement, sauf
# les dépendances en pur Python publiées seulement en sources (backend/tools/sdist_only_packages.sh),
# construites depuis leurs sources vérifiées.
uv pip install --quiet --target "$APP/python/Lib/site-packages" \
  --python-platform "$TARGET" --python-version "$PY_MINOR" --require-hashes \
  --only-binary :all: "${SDIST_ONLY_ARGS[@]}" -r "$BASE_DIR/desktop/requirements-windows.txt"
# Le moteur SolverForge, construit par ce script : sans empreinte connue d'avance, et sans dépendance.
uv pip install --quiet --target "$APP/python/Lib/site-packages" \
  --python-platform "$TARGET" --python-version "$PY_MINOR" --no-deps "$WHEEL"
for forbidden in timefold jpype JPype1 psycopg; do
  if ls "$APP/python/Lib/site-packages" | grep -qi "^$forbidden"; then
    die "$forbidden présent dans le paquet — ce mode de distribution n'embarque ni JVM ni PostgreSQL."
  fi
done
# Suites de tests embarquées par certaines bibliothèques : jamais importées à l'exécution.
rm -rf "$APP/python/Lib/site-packages/networkx/"*/tests "$APP/python/Lib/site-packages/networkx/"*/*/tests
# Données CLDR de Babel (34 Mo, 1 149 langues et variantes) : seules celles des langues proposées
# (core/i18n.LANGUAGES : français, anglais) et la racine commune servent — Babel lit un fichier par
# langue utilisée, à la demande. Ajouter ici toute nouvelle langue proposée.
find "$APP/python/Lib/site-packages/babel/locale-data" -name '*.dat' \
  ! -name 'root.dat' ! -name 'fr.dat' ! -name 'fr_*.dat' ! -name 'en.dat' ! -name 'en_*.dat' -delete

# compare_solver_engines.py : outil de développement qui importe Timefold dès son chargement —
# inutilisable sans JVM, donc exclu comme timefold_engine.
log "Code applicatif (sans timefold_engine, compare_solver_engines ni sources Rust)"
tar -C "$BASE_DIR/backend" \
  --exclude='__pycache__' --exclude='*.pyc' \
  --exclude='app/modules/timetable_solver/models/timefold_engine' --exclude='app/modules/timetable_solver/models/solverforge_engine/rust' \
  --exclude='app/modules/timetable_solver/models/compare_solver_engines.py' \
  -cf - app | { mkdir -p "$APP/app/backend" && tar -C "$APP/app/backend" -xf -; }
tar -C "$BASE_DIR/desktop" --exclude='__pycache__' --exclude='*.pyc' -cf - skolastix_desktop | tar -C "$APP/app" -xf -
cp "$BASE_DIR/desktop/windows/skolastix.ico" "$APP/app/skolastix_desktop/resources/skolastix.ico"
[[ -d "$APP/app/backend/app/modules/timetable_solver/models/timefold_engine" ]] && die "timefold_engine copié par erreur."
cp -a "$BASE_DIR/frontend/dist" "$APP/frontend"
cp "$BASE_DIR/desktop/windows/Skolastix.cmd" "$APP/Skolastix.cmd"
cp "$BASE_DIR/desktop/windows/Skolastix.cmd" "$STAGE/Skolastix.cmd"
cp "$BASE_DIR/LICENSE" "$APP/LICENSE.txt"
cp "$BASE_DIR/desktop/windows/LISEZMOI.txt" "$STAGE/LISEZMOI.txt"

if (( ! SKIP_GTK )); then
  log "Pango/GLib pour WeasyPrint (MSYS2 UCRT64)"
  python3 -I "$BASE_DIR/desktop/windows/fetch_pango_runtime.py" --out "$APP/gtk" --cache "$WORK_DIR/msys2-cache"
else
  warn "--skip-gtk : impression PDF indisponible dans ce paquet."
fi

log "Précompilation .pyc (CPython $PY_MINOR, unchecked-hash)"
"$VENV_PY" -m compileall -q -j 0 --invalidation-mode unchecked-hash "$APP/app" "$APP/python/Lib" >"$WORK_DIR/compileall.log" 2>&1 \
  || { tail -20 "$WORK_DIR/compileall.log" >&2; warn "compileall a signalé des erreurs (fichiers ignorés, voir $WORK_DIR/compileall.log)."; }

# --- 4. Signature (optionnelle) -----------------------------------------------------------------
SIGNED=false
sign_file() {
  local in="$1" out="$1.signed"
  IN="$in" OUT="$out" bash -c "$SIGN_CMD" || die "Signature de $in échouée."
  mv -f "$out" "$in"
}
if [[ -n "$SIGN_CMD" ]]; then
  log "Signature Authenticode des binaires embarqués"
  while IFS= read -r -d '' file; do sign_file "$file"; done < <(find "$APP" -type f \( -iname '*.exe' -o -iname '*.dll' -o -iname '*.pyd' \) -print0)
  SIGNED=true
else
  warn "Paquet NON signé (--sign-cmd absent) : SmartScreen avertira à la première exécution de l'installateur. À prévoir avant toute diffusion large (plan §3.3 point 4)."
fi

GIT_COMMIT="$(git -C "$BASE_DIR" rev-parse --short HEAD 2>/dev/null || echo unknown)"
GIT_DIRTY="$( [[ -n "$(git -C "$BASE_DIR" status --porcelain --untracked-files=no 2>/dev/null)" ]] && echo true || echo false)"
cat > "$APP/build-info.json" <<EOF
{
  "version": "$VERSION",
  "target": "$TARGET",
  "python": "$PY_FULL",
  "commit": "$GIT_COMMIT",
  "dirty": $GIT_DIRTY,
  "built_at": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "solver_engine": "solverforge",
  "database_backend": "sqlite",
  "signed": $SIGNED,
  "update_manifest_url": "$RELEASE_URL/latest/download/latest.json"
}
EOF

# --- 5. Archive (portable + mise à jour) ---------------------------------------------------------
check_disk "archive"
log "Archive $ZIP_NAME"
rm -f "$OUT_DIR/$ZIP_NAME"
python3 -I - "$STAGE" "$APP_NAME" "$OUT_DIR/$ZIP_NAME" <<'PY'
import os, sys, zipfile
stage, app_name, out = sys.argv[1:]
# Ordre et dates FIXES : deux builds du même commit produisent la même archive (hash comparable).
stamp = (2020, 1, 1, 0, 0, 0)
entries = ["Skolastix.cmd", "LISEZMOI.txt"]
for root, dirs, files in os.walk(os.path.join(stage, app_name)):
    dirs.sort()
    for f in sorted(files):
        full = os.path.join(root, f)
        if os.path.islink(full):
            sys.exit(f"Lien symbolique dans le paquet : {full} — refusé (updater.py le rejetterait).")
        entries.append(os.path.relpath(full, stage))
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
    for rel in entries:
        info = zipfile.ZipInfo(rel.replace(os.sep, "/"), stamp)
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o644 << 16
        with open(os.path.join(stage, rel), "rb") as fh:
            archive.writestr(info, fh.read())
PY

# --- 6. Installateur ----------------------------------------------------------------------------
if (( ! SKIP_INSTALLER )); then
  log "Installateur NSIS $SETUP_NAME"
  rm -f "$OUT_DIR/$SETUP_NAME"
  "$MAKENSIS" -V2 -DVERSION="$VERSION" -DSTAGE="$STAGE" -DOUTFILE="$OUT_DIR/$SETUP_NAME" \
    "$BASE_DIR/desktop/windows/installer.nsi" >"$WORK_DIR/makensis.log" 2>&1 \
    || { cat "$WORK_DIR/makensis.log" >&2; die "makensis a échoué."; }
  [[ -n "$SIGN_CMD" ]] && sign_file "$OUT_DIR/$SETUP_NAME"
fi

# --- 7. Manifeste + sommes de contrôle ----------------------------------------------------------
ZIP_SHA="$(sha256sum "$OUT_DIR/$ZIP_NAME" | cut -d' ' -f1)"
ZIP_SIZE="$(stat -c %s "$OUT_DIR/$ZIP_NAME")"
python3 -I - "$OUT_DIR/latest.json" "$VERSION" "$RELEASE_URL/download/v$VERSION/$ZIP_NAME" "$ZIP_SHA" "$ZIP_SIZE" "$MIN_VERSION" <<'PY'
import json, sys
out, version, url, sha, size, min_version = sys.argv[1:]
manifest = {"version": version, "url": url, "sha256": sha, "size": int(size)}
if min_version:
    manifest["min_version"] = min_version
with open(out, "w", encoding="utf-8") as fh:
    json.dump(manifest, fh, indent=2)
    fh.write("\n")
PY
(cd "$OUT_DIR" && sha256sum "$ZIP_NAME" $( (( SKIP_INSTALLER )) || echo "$SETUP_NAME") latest.json > SHA256SUMS)

log "Terminé :"
ls -la "$OUT_DIR"
log "Taille du dossier de version : $(du -sh "$APP" | cut -f1)"
