#!/usr/bin/env bash
# Vérifie un paquet Skolastix dans un conteneur de la distribution visée (specs/architecture.md
# §27.J) : installation par apt, droits des fichiers, création d'une base, démarrage du serveur,
# moteur SolverForge, rendu PDF, certificats TLS, aucune écriture sous /opt/skolastix, purge.
#
# Usage :
#   deploy/deb/test_deb.sh deploy/deb/dist/skolastix_X.Y.Z_arm64.deb
#   IMAGE=ubuntu:26.04 deploy/deb/test_deb.sh <paquet>      # image (défaut : ubuntu:26.04)
#
# Le conteneur n'a pas systemd : postinst ne fait que la partie fichiers, et le serveur est lancé
# directement par `skolastix serve`, la commande même du service.
set -euo pipefail

die() { echo "❌ $*" >&2; exit 1; }

[[ $# -eq 1 ]] || die "Usage : $0 <paquet .deb>"
DEB="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
[[ -f "$DEB" ]] || die "Paquet introuvable : $1"
IMAGE="${IMAGE:-ubuntu:26.04}"
command -v docker >/dev/null || die "docker introuvable."

echo "==> $(basename "$DEB") dans $IMAGE"
docker run --rm -v "$(dirname "$DEB"):/pkg:ro" -e DEB_NAME="$(basename "$DEB")" "$IMAGE" \
  bash -euo pipefail -c '
step() { echo "--> $*"; }
fail() { echo "❌ $*" >&2; exit 1; }
export DEBIAN_FRONTEND=noninteractive

step "Installation par apt (dépendances du système comprises)"
apt-get update -qq
apt-get install -y -qq --no-install-recommends "/pkg/$DEB_NAME" curl >/tmp/apt.log 2>&1 || { cat /tmp/apt.log; fail "apt-get install"; }
skolastix version

step "Fichiers et droits"
[ "$(stat -c "%U:%G %a" /etc/skolastix/instance.yaml)" = "root:skolastix 640" ] || fail "droits de instance.yaml : $(stat -c "%U:%G %a" /etc/skolastix/instance.yaml)"
grep -q "^secret_key: \"@SECRET_KEY@\"" /etc/skolastix/instance.yaml && fail "secret_key non générée"
grep -q "^modules:" /etc/skolastix/instance.yaml || fail "liste des modules absente d instance.yaml"
[ "$(stat -c "%U" /var/lib/skolastix/data)" = skolastix ] || fail "propriétaire de /var/lib/skolastix/data"
find /opt/skolastix | sort > /tmp/opt-before

step "Base par défaut (init-db), puis refus d une seconde initialisation sans --force"
skolastix init-db >/tmp/init.log 2>&1 || { cat /tmp/init.log; fail "init-db"; }
[ "$(stat -c "%U" /var/lib/skolastix/data/timetable.db)" = skolastix ] || fail "base créée sous un autre compte que skolastix"
if skolastix init-db >/dev/null 2>&1; then fail "init-db a accepté d effacer la base existante"; fi
skolastix modules list >/dev/null

step "Moteur SolverForge, certificats TLS, rendu PDF (Pango du système)"
skolastix python -c "import klepsydrix_solver_py"
# OpenSSL lit le dossier de certificats d Ubuntu à la demande (le compteur de certificats chargés
# reste à 0) : on vérifie que le Python embarqué pointe sur ce dossier, et qu il est rempli.
skolastix python -c "
import glob, ssl
capath = ssl.get_default_verify_paths().capath
assert capath and glob.glob(capath + \"/*.0\"), capath
"
skolastix python -c "
import weasyprint
pdf = weasyprint.HTML(string=\"<h1>Emploi du temps — é</h1>\").write_pdf()
assert pdf.startswith(b\"%PDF\"), pdf[:20]
"

step "Serveur : /api/health et interface"
skolastix serve >/tmp/serve.log 2>&1 &
server=$!
for _ in $(seq 1 60); do
  curl -fsS http://127.0.0.1:8000/api/health >/dev/null 2>&1 && break
  kill -0 "$server" 2>/dev/null || { cat /tmp/serve.log; fail "le serveur s est arrêté"; }
  sleep 1
done
curl -fsS http://127.0.0.1:8000/api/health || { cat /tmp/serve.log; fail "/api/health"; }
echo
curl -fsS http://127.0.0.1:8000/ | grep -qi "<html" || fail "page d accueil non servie"
kill -TERM "$server"; wait "$server" || true

step "Rien d écrit sous /opt/skolastix, fichiers du paquet intacts"
find /opt/skolastix | sort > /tmp/opt-after
diff /tmp/opt-before /tmp/opt-after || fail "fichiers créés sous /opt/skolastix"
dpkg --verify skolastix || fail "fichiers du paquet modifiés"

step "Purge : configuration supprimée, bases conservées"
apt-get purge -y -qq skolastix >/tmp/purge.log 2>&1 || { cat /tmp/purge.log; fail "purge"; }
[ ! -e /etc/skolastix ] || fail "/etc/skolastix subsiste après la purge"
[ ! -e /opt/skolastix ] || { find /opt/skolastix | head; fail "/opt/skolastix subsiste après la purge"; }
[ -e /var/lib/skolastix/data/timetable.db ] || fail "la base a été supprimée par la purge"
echo "✅ Paquet vérifié."
'
