#!/usr/bin/env bash
# Compile le moteur SolverForge — serveur (klepsydrix_solver_py, PyO3/Maturin) OU navigateur
# (klepsydrix_solver_wasm, wasm-bindgen) — voir plan_migration_multi_solver.md §3.2.
#
# Un wheel serveur est spécifique à une architecture CPU (x86_64 vs aarch64) ET à un OS (le lien
# PyO3 diffère entre glibc Linux, MSVC Windows, Mach-O macOS) : ce script ne produit donc jamais
# "un" wheel universel, mais un wheel PAR cible explicitement demandée. Le binaire WASM, lui, est
# le même quel que soit l'OS/l'architecture de la machine de l'utilisateur final (il tourne dans
# un navigateur) — une seule cible (`wasm32-unknown-unknown`), compilable depuis n'importe quel
# hôte de build.
#
# Usage local serveur (itération rapide — compile pour CETTE machine, installe dans le venv) :
#   ./backend/app/modules/timetable_solver/models/solverforge_engine/rust/build_solverforge.sh
#   ./backend/app/modules/timetable_solver/models/solverforge_engine/rust/build_solverforge.sh --debug      # plus rapide à compiler, JAMAIS pour mesurer une
#                                                # performance ni lancer un vrai solve (voir
#                                                # solverforge_engine/rust/README.md : stack
#                                                # overflow possible en profil debug)
#
# Usage CI/distribution serveur (cible explicite, triplet Rust — PAS "x86"/"arm" en texte libre) :
#   ./backend/app/modules/timetable_solver/models/solverforge_engine/rust/build_solverforge.sh --target x86_64-unknown-linux-gnu
#   ./backend/app/modules/timetable_solver/models/solverforge_engine/rust/build_solverforge.sh --target aarch64-pc-windows-msvc
#
#   Cibles serveur visées (plan §3.3, packaging multi-plateforme) et ce qu'il faut pour les
#   compiler RÉELLEMENT (pas une promesse de ce script — un triplet qui n'a pas l'outillage
#   nécessaire sur la machine qui lance ce script échoue avec un message explicite, jamais un
#   succès silencieux) :
#     x86_64-unknown-linux-gnu    Linux x86_64   — natif sur un runner x86_64, cross via
#                                                  `rustup target add` + linker croisé sinon.
#     aarch64-unknown-linux-gnu   Linux ARM64    — natif sur cette machine.
#     x86_64-pc-windows-msvc      Windows x86_64 — cross via `cargo-xwin` (voir --install-xwin).
#     aarch64-pc-windows-msvc     Windows ARM64  — PAS tenté ici : cargo-xwin casse spécifiquement
#                                                  sur cette cible pour la crate `ring` (tirée
#                                                  transitivement via rand/chacha20/getrandom dans
#                                                  ce workspace). Nécessite un vrai runner Windows
#                                                  ARM64.
#     aarch64-apple-darwin        macOS (Apple Silicon) — PAS de cross-compilation fiable depuis
#                                                  Linux (SDK Apple, restrictions de licence) :
#                                                  nécessite une vraie machine macOS ou un runner
#                                                  CI macOS hébergé. Ce script le signale et
#                                                  s'arrête plutôt que de tenter quoi que ce soit.
#
# Usage WASM (navigateur — mode client, voir frontend/src/modules/timetable_solver/wasm-solver/README.md) :
#   ./backend/app/modules/timetable_solver/models/solverforge_engine/rust/build_solverforge.sh --wasm
#   ./backend/app/modules/timetable_solver/models/solverforge_engine/rust/build_solverforge.sh --wasm --out-dir frontend/src/modules/timetable_solver/wasm-solver/pkg
#
# Installer l'outillage de cross-compilation Windows (une fois, avant un --target *-pc-windows-msvc) :
#   ./backend/app/modules/timetable_solver/models/solverforge_engine/rust/build_solverforge.sh --install-xwin
set -euo pipefail

# Ce script vit dans le workspace Rust qu'il compile ; la racine du dépôt est 7 niveaux au-dessus
# (backend/app/modules/timetable_solver/models/solverforge_engine/rust/).
RUST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BASE_DIR="$(cd "$RUST_DIR/../../../../../../.." && pwd)"
SERVER_CRATE_DIR="$RUST_DIR/klepsydrix_solver_py"
VENV_DIR="$BASE_DIR/backend/.venv"
WASM_OUT_DIR="$BASE_DIR/frontend/src/modules/timetable_solver/wasm-solver/pkg"
WASM_OUT_NAME="klepsydrix_solver_wasm"

log()  { echo "==> $*"; }
warn() { echo "⚠️  $*" >&2; }
die()  { echo "❌ $*" >&2; exit 1; }

command_exists() { command -v "$1" >/dev/null 2>&1; }

usage() {
  cat <<'EOF'
Usage:
  backend/app/modules/timetable_solver/models/solverforge_engine/rust/build_solverforge.sh [--target <triplet-rust>] [--debug] [--venv <chemin>]
  backend/app/modules/timetable_solver/models/solverforge_engine/rust/build_solverforge.sh --wasm [--debug] [--out-dir <chemin>]
  backend/app/modules/timetable_solver/models/solverforge_engine/rust/build_solverforge.sh --install-xwin

  --target <triplet>   Cible serveur (ex. x86_64-unknown-linux-gnu, x86_64-pc-windows-msvc).
                        Omis : compile pour la machine courante via `maturin develop`.
  --wasm                Compile klepsydrix_solver_wasm (navigateur) au lieu du serveur.
  --out-dir <chemin>    (--wasm uniquement) Dossier de sortie du binaire wasm-bindgen
                        (défaut : frontend/src/modules/timetable_solver/wasm-solver/pkg).
  --debug               Compile en profil debug (itération rapide). Par défaut : release.
  --venv <chemin>       venv dans lequel installer le wheel compilé (défaut : backend/.venv).
  --install-xwin        Installe cargo-xwin (cross-compilation vers les cibles *-pc-windows-msvc)
                        et quitte — à lancer une fois, avant un --target Windows.
  -h, --help             Affiche cette aide (avec le détail des cibles serveur supportées).
EOF
}

TARGET=""
PROFILE="release"
MODE="server"
OUT_DIR=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --target) TARGET="$2"; shift 2 ;;
    --wasm) MODE="wasm"; shift ;;
    --out-dir) OUT_DIR="$2"; shift 2 ;;
    --debug) PROFILE="debug"; shift ;;
    --venv) VENV_DIR="$2"; shift 2 ;;
    --install-xwin) MODE="install-xwin"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "Argument inconnu : $1 (voir --help)" ;;
  esac
done

command_exists cargo || die "cargo introuvable dans le PATH (voir https://rustup.rs)."
CURRENT_TRIPLE="$(rustc -vV | sed -n 's/^host: //p')"
LOG_FILE="$(mktemp -t build_solverforge.XXXXXX.log)"

run_logged() {
  # Jamais `| tail` : masquerait le VRAI code de sortie de la commande derrière celui de `tail`,
  # piège déjà rencontré sur ce portage (voir solverforge_engine/rust/README.md) — on capture
  # toujours la sortie dans un fichier et on vérifie le code de sortie explicitement.
  if "$@" >"$LOG_FILE" 2>&1; then
    cat "$LOG_FILE"
    return 0
  fi
  cat "$LOG_FILE" >&2
  return 1
}

# --- Installation de l'outillage de cross-compilation Windows (cargo-xwin) --------------------
# maturin a une intégration DIRECTE avec cargo-xwin (PyO3/maturin#919) : une fois celui-ci dans
# le PATH, `maturin build --target x86_64-pc-windows-msvc` le détecte et l'utilise automatiquement
# pour télécharger le CRT/SDK Windows et lier — aucun flag/variable d'environnement à lui passer
# à la main (vérifié via la doc officielle https://www.maturin.rs/distribution.html, pas supposé).
if [[ "$MODE" == "install-xwin" ]]; then
  command_exists clang || die "clang introuvable — requis par cargo-xwin pour lier vers MSVC. Installer clang (ex. apt install clang) puis relancer."
  log "rustup component add llvm-tools (fournit llvm-dlltool, requis par les cibles *-pc-windows-msvc)."
  run_logged rustup component add llvm-tools || die "rustup component add llvm-tools a échoué (log ci-dessus)."
  # `--locked` nécessaire : bug maturin connu sans lui (versions de dépendances de cargo-xwin
  # incompatibles sinon) — vérifié via la doc officielle, pas une précaution gratuite.
  log "cargo install --locked cargo-xwin (une fois — met en cache le SDK/CRT Windows au premier build croisé)."
  run_logged cargo install --locked cargo-xwin || die "cargo install cargo-xwin a échoué (log ci-dessus)."
  log "cargo-xwin installé. Ajouter la cible Rust correspondante avant un build croisé, ex. :"
  log "  rustup target add x86_64-pc-windows-msvc"
  exit 0
fi

# --- Mode WASM (navigateur) ---------------------------------------------------------------------
if [[ "$MODE" == "wasm" ]]; then
  [[ -n "$OUT_DIR" ]] || OUT_DIR="$WASM_OUT_DIR"
  command_exists wasm-bindgen || die "wasm-bindgen (CLI) introuvable — installer la même version que celle verrouillée dans Cargo.lock : cargo install wasm-bindgen-cli --version \$(grep -A1 '^name = \"wasm-bindgen\"\$' \"$RUST_DIR/Cargo.lock\" | grep version | cut -d'\"' -f2)."
  rustup target list --installed 2>/dev/null | grep -qx wasm32-unknown-unknown \
    || die "cible wasm32-unknown-unknown non installée : rustup target add wasm32-unknown-unknown"

  log "cargo build --target wasm32-unknown-unknown -p klepsydrix_solver_wasm — profil=$PROFILE"
  cd "$RUST_DIR"
  CARGO_ARGS=(build --target wasm32-unknown-unknown -p klepsydrix_solver_wasm)
  [[ "$PROFILE" == "release" ]] && CARGO_ARGS+=(--release)
  WASM_SUBDIR="debug"; [[ "$PROFILE" == "release" ]] && WASM_SUBDIR="release"
  run_logged env CARGO_PROFILE_DEV_DEBUG=0 cargo "${CARGO_ARGS[@]}" \
    || die "cargo build (wasm) a échoué (log complet ci-dessus)."

  WASM_FILE="$RUST_DIR/target/wasm32-unknown-unknown/$WASM_SUBDIR/klepsydrix_solver_wasm.wasm"
  [[ -f "$WASM_FILE" ]] || die "build réussi mais $WASM_FILE introuvable."

  log "wasm-bindgen --target web --out-dir $OUT_DIR"
  mkdir -p "$OUT_DIR"
  run_logged wasm-bindgen "$WASM_FILE" --target web --out-dir "$OUT_DIR" --out-name "$WASM_OUT_NAME" \
    || die "wasm-bindgen a échoué (log complet ci-dessus)."
  log "Binaire WASM généré dans $OUT_DIR."
  exit 0
fi

# --- Mode serveur (klepsydrix_solver_py, PyO3/Maturin) -----------------------------------------
[[ -x "$VENV_DIR/bin/python" ]] || die "venv introuvable ou incomplet : $VENV_DIR (voir install.sh)."
PYO3_PYTHON="$VENV_DIR/bin/python"
MATURIN="$VENV_DIR/bin/maturin"
[[ -x "$MATURIN" ]] || die "maturin introuvable dans $VENV_DIR (pip install maturin dans ce venv)."

run_maturin() { run_logged env PYO3_PYTHON="$PYO3_PYTHON" CARGO_PROFILE_DEV_DEBUG=0 "$MATURIN" "$@"; }

cd "$SERVER_CRATE_DIR"

if [[ -z "$TARGET" ]]; then
  log "maturin develop — profil=$PROFILE, machine courante ($CURRENT_TRIPLE), venv=$VENV_DIR"
  MATURIN_ARGS=(develop)
  [[ "$PROFILE" == "release" ]] && MATURIN_ARGS+=(--release)
  run_maturin "${MATURIN_ARGS[@]}" || die "maturin develop a échoué (log complet ci-dessus)."
  log "Installé dans $VENV_DIR."
  exit 0
fi

case "$TARGET" in
  *-apple-darwin)
    die "Cible macOS ($TARGET) : pas de cross-compilation fiable depuis Linux (SDK Apple, restrictions de licence). Compiler depuis une vraie machine macOS ou un runner CI macOS hébergé."
    ;;
  aarch64-pc-windows-msvc)
    # cargo-xwin passe des flags MSVC (`/imsvc`) à `clang` au lieu de `clang-cl` spécifiquement
    # pour ARM64, ce qui casse la crate `ring` — tirée transitivement ici via `rand`/`chacha20`/
    # `getrandom` (voir klepsydrix_solver_core/Cargo.toml). Résultats mitigés selon les projets en
    # pratique (pas un échec garanti à 100%, mais pas fiable) : documenté comme échec plutôt que
    # tenté à l'aveugle — un vrai runner Windows ARM64 reste la voie fiable.
    die "Cible Windows ARM64 ($TARGET) : cargo-xwin est connu pour casser sur la crate 'ring' (tirée transitivement via rand/chacha20/getrandom dans ce workspace) spécifiquement pour cette cible. Pas tenté ici — compiler depuis un vrai runner Windows ARM64."
    ;;
  *-pc-windows-msvc)
    command_exists cargo-xwin || die "Cible Windows ($TARGET) : cargo-xwin requis. Lancer d'abord : $0 --install-xwin"
    rustup target list --installed 2>/dev/null | grep -qx "$TARGET" \
      || die "Cible Rust $TARGET non installée : rustup target add $TARGET"
    ;;
esac

OUT_DIR_WHEEL="$RUST_DIR/target/wheels/$TARGET"
# maturin détecte cargo-xwin automatiquement dans le PATH pour une cible *-pc-windows-msvc et
# l'utilise pour le CRT/SDK Windows + le lien — aucun flag/variable d'environnement supplémentaire
# à lui passer pour ÇA (PyO3/maturin#919, https://www.maturin.rs/distribution.html).
log "maturin build --target $TARGET — profil=$PROFILE, sortie=$OUT_DIR_WHEEL"
MATURIN_ARGS=(build --target "$TARGET" --out "$OUT_DIR_WHEEL")
[[ "$PROFILE" == "release" ]] && MATURIN_ARGS+=(--release)
if [[ "$TARGET" != "$CURRENT_TRIPLE" ]]; then
  # Compilation croisée (cette cible diffère de la machine courante, Windows ou pas) : maturin
  # introspecte normalement un interpréteur Python RÉEL pour connaître son ABI — impossible ici
  # (on ne peut pas exécuter un binaire d'une autre architecture/OS). Sans `-i <version>`, échec
  # immédiat et systématique : "Couldn't find any python interpreters. Please specify at least one
  # with -i" (confirmé empiriquement) — distinct du besoin de `generate-import-lib`
  # (klepsydrix_solver_py/Cargo.toml, cfg(windows)), qui lui résout le LIEN final, pas cette
  # introspection. Version dérivée du venv visé, jamais codée en dur.
  PY_VERSION="$("$PYO3_PYTHON" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
  MATURIN_ARGS+=(-i "$PY_VERSION")
fi
run_maturin "${MATURIN_ARGS[@]}" || die "maturin build --target $TARGET a échoué (log complet ci-dessus)."

WHEEL="$(find "$OUT_DIR_WHEEL" -maxdepth 1 -name '*.whl' -newer "$SERVER_CRATE_DIR/Cargo.toml" 2>/dev/null | head -n1)"
[[ -n "$WHEEL" ]] || WHEEL="$(find "$OUT_DIR_WHEEL" -maxdepth 1 -name '*.whl' | head -n1)"
[[ -n "$WHEEL" ]] || die "maturin build a réussi mais aucun .whl trouvé dans $OUT_DIR_WHEEL."
log "Wheel produit : $WHEEL"

if [[ "$TARGET" == "$CURRENT_TRIPLE" ]]; then
  log "Cible = machine courante — installation dans $VENV_DIR."
  "$VENV_DIR/bin/pip" install --force-reinstall "$WHEEL" || die "pip install du wheel a échoué."
  log "Installé dans $VENV_DIR."
else
  log "Cible ($TARGET) différente de la machine courante ($CURRENT_TRIPLE) — wheel laissé dans $OUT_DIR_WHEEL, jamais installé ici (ne s'exécuterait pas sur cette architecture/cet OS)."
fi
