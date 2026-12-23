#!/usr/bin/env bash
# Transforme un dossier de paquets .deb en dépôt APT « plat », signé (specs/architecture.md §27.J) :
# ajoute Packages, Packages.gz, Release, InRelease, Release.gpg et la clé publique
# skolastix-archive-keyring.gpg. Publié tel quel sur une Release GitHub, le dossier est lisible par
# APT à l'adresse https://github.com/skolastix/skolastix/releases/latest/download/ (« Suites: ./ »).
#
# Usage :
#   APT_SIGNING_KEY="$(cat cle-privee.asc)" deploy/deb/build_apt_repo.sh <dossier>
#
# APT_SIGNING_KEY : clé privée OpenPGP, exportée en ASCII (--armor), SANS phrase de passe — secret
# du dépôt GitHub du même nom. La créer une fois (sur une machine de confiance, puis la garder hors
# ligne en lieu sûr) :
#   export GNUPGHOME="$(mktemp -d)"
#   gpg --batch --passphrase '' --quick-gen-key "Skolastix (dépôt APT)" ed25519 sign never
#   gpg --armor --export-secret-keys > skolastix-apt-signing-key.asc   # → secret APT_SIGNING_KEY
# Changer de clé oblige chaque serveur abonné à télécharger la nouvelle clé publique : la garder.
set -euo pipefail

die() { echo "❌ $*" >&2; exit 1; }

[[ $# -eq 1 && -d "$1" ]] || die "Usage : $0 <dossier contenant les .deb>"
REPO_DIR="$(cd "$1" && pwd)"
[[ -n "${APT_SIGNING_KEY:-}" ]] || die "APT_SIGNING_KEY vide : clé privée de signature requise (voir l'en-tête de ce script)."
command -v apt-ftparchive >/dev/null || die "apt-ftparchive introuvable (paquet apt-utils)."
command -v gpg >/dev/null || die "gpg introuvable."
compgen -G "$REPO_DIR/*.deb" >/dev/null || die "Aucun .deb dans $REPO_DIR."

GNUPGHOME="$(mktemp -d)"
export GNUPGHOME
trap 'rm -rf "$GNUPGHOME"' EXIT
printf '%s\n' "$APT_SIGNING_KEY" | gpg --batch --quiet --import
FINGERPRINT="$(gpg --batch --with-colons --list-secret-keys | awk -F: '/^fpr:/ {print $10; exit}')"
[[ -n "$FINGERPRINT" ]] || die "Aucune clé privée dans APT_SIGNING_KEY."

cd "$REPO_DIR"
ARCHITECTURES="$(for deb in *.deb; do dpkg-deb --field "$deb" Architecture; done | sort -u | tr '\n' ' ' | sed 's/ $//')"
echo "==> Dépôt APT plat : $(ls *.deb | tr '\n' ' ')(architectures : $ARCHITECTURES)"

rm -f Packages Packages.gz Release InRelease Release.gpg
apt-ftparchive packages . > Packages
gzip -9nk Packages
apt-ftparchive \
  -o APT::FTPArchive::Release::Origin=Skolastix \
  -o APT::FTPArchive::Release::Label=Skolastix \
  -o "APT::FTPArchive::Release::Architectures=$ARCHITECTURES" \
  -o "APT::FTPArchive::Release::Description=Skolastix — https://skolastix.app" \
  release . > "$GNUPGHOME/Release"
mv "$GNUPGHOME/Release" Release

gpg --batch --yes --local-user "$FINGERPRINT" --digest-algo SHA512 --clearsign --output InRelease Release
gpg --batch --yes --local-user "$FINGERPRINT" --digest-algo SHA512 --armor --detach-sign --output Release.gpg Release
gpg --batch --yes --export "$FINGERPRINT" > skolastix-archive-keyring.gpg

gpg --batch --quiet --verify InRelease 2>/dev/null || die "Signature de InRelease invalide."
echo "==> Signé par $FINGERPRINT : Packages, Packages.gz, Release, InRelease, Release.gpg, skolastix-archive-keyring.gpg"
