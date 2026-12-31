#!/usr/bin/env bash
# Installation (et mise à jour) de Skolastix depuis un clone du dépôt — voir
# user_doc/superadmin_doc.md §2.
#
# Produit une installation qui fonctionne dans la configuration PAR DÉFAUT (SQLite, moteur
# SolverForge, résolutions dans le navigateur) :
#   1. dépendances système (apt ou Homebrew, sudo requis), dont la chaîne Rust (rustup) ;
#   2. venv backend + dépendances Python (fichiers verrouillés, empreintes vérifiées) ;
#   3. dépendances npm (npm ci : versions exactes de package-lock.json) ;
#   4. moteur SolverForge compilé : module Python du serveur (maturin develop) et binaire WASM du
#      navigateur (backend/app/modules/timetable_solver/models/solverforge_engine/rust/build_solverforge.sh) ;
#   5. IHM compilée (npm run build) — servie par le backend lui-même (server.frontend_dist) ;
#   6. instance.yaml créé depuis instance.example.yaml s'il n'existe pas, avec une secret_key tirée au
#      hasard (sinon, liste des modules complétée).
#
# Idempotent, et c'est aussi la procédure de MISE À JOUR après un `git pull` : paquets déjà
# installés ignorés, venv et instance.yaml jamais recréés, compilations Rust incrémentales.
#
# Sous Windows, lancer ce script DANS WSL2 (voir user_doc/superadmin_doc.md §2.4) — pour un poste
# autonome sans droits administrateur, voir plutôt la distribution Windows (desktop/README.md).
#
#   ./install.sh                  installation complète
#   ./install.sh --skip-system    sans les paquets système (pas de sudo) : mise à jour courante
#   ./install.sh --with-timefold  installe aussi le moteur Timefold et le JDK qu'il exige
#                                 (optionnel : comparaisons entre moteurs, tests différentiels)
#   ./install.sh --skip-build     sans les compilations (Rust, WASM, IHM) : dépendances seules
#   ./install.sh --dev            installe aussi les outils de test (backend/requirements-dev.txt :
#                                 pytest, ruff, mypy), pour les tests et les analyseurs, et
#                                 branche les crochets git du dépôt (tools/git-hooks : contrat de
#                                 l'API régénéré à chaque commit)
set -euo pipefail

BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$BASE_DIR/backend"
FRONTEND_DIR="$BASE_DIR/frontend"
RUST_DIR="$BACKEND_DIR/app/modules/timetable_solver/models/solverforge_engine/rust"

# JDK minimum requis par Timefold/JPype (voir dist-info de timefold : "Install JDK 17 or later").
MIN_JAVA_VERSION=17
# Node minimum requis par l'outillage frontend (Vite 6 / vue-tsc / vitest 4).
MIN_NODE_VERSION=20
# Espace disque minimal avant les compilations Rust (dossier target/ : plusieurs Go en release).
MIN_FREE_GB=3

SKIP_SYSTEM=false
WITH_TIMEFOLD=false
SKIP_BUILD=false
WITH_DEV=false
for arg in "$@"; do
  case "$arg" in
    --skip-system) SKIP_SYSTEM=true ;;
    --with-timefold) WITH_TIMEFOLD=true ;;
    --skip-build) SKIP_BUILD=true ;;
    --dev) WITH_DEV=true ;;
    -h|--help) sed -n '2,28p' "$0"; exit 0 ;;
    *) echo "❌ Option inconnue : $arg (voir --help)" >&2; exit 1 ;;
  esac
done

log()  { echo "==> $*"; }
warn() { echo "⚠️  $*" >&2; }
die()  { echo "❌ $*" >&2; exit 1; }

command_exists() { command -v "$1" >/dev/null 2>&1; }

# --- 1. Dépendances système, selon l'OS -------------------------------------------------------
install_system_deps_debian() {
  log "Debian/Ubuntu détecté — installation des paquets système (sudo requis)."
  local packages=(
    git curl
    python3 python3-venv python3-pip
    nodejs npm
    # Compilateur C et éditeur de liens : requis par cargo pour compiler le moteur SolverForge.
    build-essential pkg-config
    # WeasyPrint (rapports PDF).
    libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b
  )
  if $WITH_TIMEFOLD; then
    packages+=(default-jdk)
  fi
  sudo apt-get update
  sudo apt-get install -y "${packages[@]}"
}

install_system_deps_macos() {
  command_exists brew || die "Homebrew requis (https://brew.sh) — installez-le puis relancez ce script."
  log "macOS détecté — installation des paquets système via Homebrew."
  brew install git python@3.12 node pango
  if $WITH_TIMEFOLD; then
    brew install openjdk@17
    # openjdk@17 n'est pas placé sur le PATH par Homebrew par défaut.
    export JAVA_HOME="$(brew --prefix openjdk@17)/libexec/openjdk.jdk/Contents/Home"
    warn "Ajoutez à votre shell (~/.zshrc ou ~/.bash_profile) :"
    warn "  export JAVA_HOME=\"$JAVA_HOME\""
    warn "  export PATH=\"\$JAVA_HOME/bin:\$PATH\""
  fi
}

if $SKIP_SYSTEM; then
  log "Paquets système ignorés (--skip-system)."
else
  OS_NAME="$(uname -s)"
  case "$OS_NAME" in
    Linux)
      if command_exists apt-get; then
        install_system_deps_debian
      else
        die "Distribution Linux non-Debian/Ubuntu détectée — installez manuellement : git, curl, python3 (+venv), Node.js $MIN_NODE_VERSION+/npm, un compilateur C (gcc/clang), les bibliothèques Pango/harfbuzz de WeasyPrint (et un JDK $MIN_JAVA_VERSION+ avec --with-timefold), puis relancez avec --skip-system."
      fi
      ;;
    Darwin)
      install_system_deps_macos
      ;;
    *)
      die "OS '$OS_NAME' non supporté par ce script. Sous Windows, lancez ce script dans WSL2 (voir user_doc/superadmin_doc.md §2.4)."
      ;;
  esac
fi

# Chaîne Rust : installée pour l'utilisateur courant (~/.cargo), sans sudo, par l'installeur
# officiel rustup. Requise pour compiler le moteur SolverForge (serveur et navigateur).
if ! $SKIP_BUILD; then
  if ! command_exists cargo && [ -f "$HOME/.cargo/env" ]; then
    # shellcheck disable=SC1091
    . "$HOME/.cargo/env"
  fi
  if ! command_exists cargo; then
    command_exists curl || die "curl introuvable — requis pour installer Rust (rustup)."
    log "Installation de Rust via rustup (https://rustup.rs), dans ~/.cargo."
    curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal
    # shellcheck disable=SC1091
    . "$HOME/.cargo/env"
  fi
fi

# --- 2. Vérification des versions --------------------------------------------------------------
if $WITH_TIMEFOLD; then
  command_exists java || die "java introuvable après installation — vérifiez JAVA_HOME et le PATH."
  JAVA_VERSION="$(java -version 2>&1 | head -1 | grep -oE '"[0-9]+' | tr -d '"' | head -1)"
  [ "${JAVA_VERSION:-0}" -ge "$MIN_JAVA_VERSION" ] || warn "Java $JAVA_VERSION détecté, JDK $MIN_JAVA_VERSION+ recommandé par Timefold."
fi

command_exists node || die "node introuvable après installation."
NODE_VERSION="$(node -v | tr -d 'v' | cut -d. -f1)"
[ "$NODE_VERSION" -ge "$MIN_NODE_VERSION" ] || warn "Node.js $NODE_VERSION détecté, $MIN_NODE_VERSION+ recommandé (apt fournit parfois une version ancienne — voir nvm/nodesource si besoin)."

# --- 3. Backend : venv + dépendances Python ----------------------------------------------------
if [ ! -d "$BACKEND_DIR/.venv" ]; then
  log "Création du venv backend ($BACKEND_DIR/.venv)."
  python3 -m venv "$BACKEND_DIR/.venv"
else
  log "venv backend déjà présent, réutilisé."
fi

# Fichiers VERROUILLÉS (audit d'architecture du 2026-12-29, SEC-5 point 7 ; specs/architecture.md
# § 27.A) : versions exactes de toutes les dépendances, avec les empreintes SHA-256 de chaque
# fichier publié. `--require-hashes` refuse tout fichier qui n'est pas celui-là. Ils sont produits
# depuis les `.in` du même dossier (dépendances directes, bornes larges), voir backend/requirements.in.
#   requirements.txt              exécution (toujours) ;
#   requirements-build.txt        maturin, pour compiler le moteur SolverForge (sauf --skip-build) ;
#   requirements-dev.txt          pytest, ruff, mypy (--dev) ;
#   requirements-with-timefold.txt  moteur Timefold (--with-timefold).
REQUIREMENTS=(-r "$BACKEND_DIR/requirements.txt")
$SKIP_BUILD || REQUIREMENTS+=(-r "$BACKEND_DIR/requirements-build.txt")
$WITH_DEV && REQUIREMENTS+=(-r "$BACKEND_DIR/requirements-dev.txt")
$WITH_TIMEFOLD && REQUIREMENTS+=(-r "$BACKEND_DIR/requirements-with-timefold.txt")
log "Installation des dépendances Python (fichiers verrouillés de backend/ : ${REQUIREMENTS[*]//$BACKEND_DIR\//})."
"$BACKEND_DIR/.venv/bin/pip" install --upgrade pip
"$BACKEND_DIR/.venv/bin/pip" install --require-hashes "${REQUIREMENTS[@]}"

# --- 4. Frontend : dépendances npm --------------------------------------------------------------
# npm ci, PAS npm install : installe exactement les versions de package-lock.json sans jamais le
# réécrire (npm install le modifie selon la version de npm et la plateforme — constaté : 485
# lignes de variantes d'autres plateformes supprimées). Repart d'un node_modules vierge.
log "Installation des dépendances frontend (npm ci, selon package-lock.json)."
(cd "$FRONTEND_DIR" && npm ci)

# --- 5. Compilations : moteur SolverForge (serveur + navigateur), puis IHM ----------------------
if $SKIP_BUILD; then
  log "Compilations ignorées (--skip-build)."
else
  FREE_GB="$(df -Pk "$RUST_DIR" | awk 'NR==2 {print int($4/1024/1024)}')"
  [ "$FREE_GB" -ge "$MIN_FREE_GB" ] || warn "Seulement ${FREE_GB} Go libres — les compilations Rust en demandent plusieurs (dossier $RUST_DIR/target)."

  log "Cible Rust wasm32-unknown-unknown (moteur du navigateur)."
  rustup target add wasm32-unknown-unknown

  # wasm-bindgen (CLI) doit être EXACTEMENT de la version de la bibliothèque verrouillée dans
  # Cargo.lock, sinon le binaire produit est refusé.
  WASM_BINDGEN_VERSION="$(grep -A1 '^name = "wasm-bindgen"$' "$RUST_DIR/Cargo.lock" | sed -n 's/^version = "\(.*\)"$/\1/p' | head -1)"
  [ -n "$WASM_BINDGEN_VERSION" ] || die "Version de wasm-bindgen introuvable dans $RUST_DIR/Cargo.lock."
  if ! command_exists wasm-bindgen || [ "$(wasm-bindgen --version | awk '{print $2}')" != "$WASM_BINDGEN_VERSION" ]; then
    log "Installation de wasm-bindgen-cli $WASM_BINDGEN_VERSION (compilation, quelques minutes)."
    cargo install --locked wasm-bindgen-cli --version "$WASM_BINDGEN_VERSION"
  else
    log "wasm-bindgen $WASM_BINDGEN_VERSION déjà installé."
  fi

  log "Moteur SolverForge du serveur (module Python, compilation release)."
  "$RUST_DIR/build_solverforge.sh"

  log "Moteur SolverForge du navigateur (WASM)."
  "$RUST_DIR/build_solverforge.sh" --wasm

  log "Compilation de l'IHM (npm run build -> frontend/dist, servie par le backend)."
  (cd "$FRONTEND_DIR" && npm run build)
fi

# --- 6. Fichier de configuration instance.yaml --------------------------------------------------
if [ ! -f "$BASE_DIR/instance.yaml" ]; then
  log "Copie d'instance.example.yaml vers instance.yaml (à adapter — voir user_doc/superadmin_doc.md §3)."
  # Clé secret_key tirée au hasard pour cette installation, comme le paquet .deb
  # (deploy/deb/postinst) : il n'existe plus de clé de démonstration (audit d'architecture du
  # 2026-12-29, SEC-5). Fichier lisible par ce seul compte, puisqu'il la contient.
  secret="$("$BACKEND_DIR/.venv/bin/python" -c 'import secrets; print(secrets.token_urlsafe(48))')"
  (umask 077 && sed "s|^secret_key: .*|secret_key: \"$secret\"|" "$BASE_DIR/instance.example.yaml" > "$BASE_DIR/instance.yaml.tmp")
  mv "$BASE_DIR/instance.yaml.tmp" "$BASE_DIR/instance.yaml"
  grep -q "^secret_key: \"$secret\"" "$BASE_DIR/instance.yaml" || die "secret_key non générée dans instance.yaml."
  log "secret_key tirée au hasard pour cette installation (instance.yaml, lisible par ce seul compte)."
else
  log "instance.yaml déjà présent, laissé tel quel (sauf la liste des modules, complétée si besoin)."
  # Liste des modules (voir specs/architecture.md § 28) : ajoutée la première fois avec tous les
  # modules ; ensuite, seuls les modules extraits d'un module déjà listé sont ajoutés, les autres
  # nouveautés sont signalées. Le reste du fichier n'est jamais modifié.
  (cd "$BASE_DIR" && "$BACKEND_DIR/.venv/bin/python" -m backend.app.core.modules ensure-config "$BASE_DIR/instance.yaml")
fi

# --- 7. Crochets git (--dev) ---------------------------------------------------------------------
# Contrat de l'API et types de l'interface régénérés à chaque commit qui touche le backend
# (tools/git-hooks/regenerate_api_types.py, specs/architecture.md § 5.J).
if $WITH_DEV && git -C "$BASE_DIR" rev-parse --git-dir >/dev/null 2>&1; then
  git -C "$BASE_DIR" config core.hooksPath tools/git-hooks
  log "Crochets git branchés (core.hooksPath = tools/git-hooks)."
fi

cat <<'EOF'

✅ Installation terminée.

Prochaines étapes :
  1. Adapter instance.yaml (voir user_doc/superadmin_doc.md §3), notamment server.public_base_url
     avant toute exposition hors localhost (secret_key y est déjà tirée au hasard).
  2. Créer la première base :
       - démonstration : backend/.venv/bin/python -m backend.app.demo.init_demo
       - vide (production) : backend/.venv/bin/python -m backend.app.core.init_db
  3. Démarrer :
       - développement : ./start_services.sh start   (Vite + rechargement automatique)
       - production    : service systemd, voir deploy/systemd/skolastix.service.example
                         (derrière le reverse proxy de deploy/reverse-proxy/)

Mise à jour ultérieure : git pull && ./install.sh --skip-system, puis redémarrer le service.
EOF
