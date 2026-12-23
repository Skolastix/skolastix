#!/usr/bin/env bash
# Régénère tous les logos et icônes de Skolastix à partir d'une source unique : le favicon de
# l'application (frontend/public/favicon.svg, couleur d'accent de frontend/src/assets/tokens.css).
#
# Produit :
#   - branding/discourse/ : logos du forum (large clair/sombre, carré), en SVG et PNG 1x/2x ;
#   - site/public/favicon.svg et site/public/logo.svg : copies du favicon ;
#   - desktop/skolastix_desktop/resources/icon.png (zone de notification, 64 px) ;
#   - desktop/windows/skolastix.ico (exécutable et installateur Windows, 16 à 256 px) ;
#   - frontend/public/icons/ : icônes de l'application installable (PWA, specs/archive/plan_pwa_mobile.md lot 2) —
#     192 et 512 px (« any »), 512 px « maskable » (fond plein, logo dans la zone sûre centrale de
#     80 %, qu'Android découpe en rond ou en carré arrondi) et apple-touch-icon 180 px (fond plein,
#     iOS arrondit lui-même les coins).
#
# Dépendances : rsvg-convert (librsvg2-bin), fontTools + brotli et Pillow (environnement
# Python du backend), et la police Inter installée avec le site (npm --prefix site install).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
FAVICON="$ROOT/frontend/public/favicon.svg"
INTER="${INTER:-$ROOT/site/node_modules/vitepress/dist/client/theme-default/fonts/inter-roman-latin.woff2}"
PYTHON="${PYTHON:-$ROOT/backend/.venv/bin/python}"
DISCOURSE="$ROOT/branding/discourse"

# Logos Discourse : SVG (texte vectorisé), puis PNG à 1x et 2x.
"$PYTHON" "$ROOT/branding/make_logos.py" "$INTER" "$DISCOURSE"
for svg in "$DISCOURSE"/*.svg; do
  base="${svg%.svg}"
  rsvg-convert --zoom 1 "$svg" -o "$base.png"
  rsvg-convert --zoom 2 "$svg" -o "$base@2x.png"
done

# Site public.
cp "$FAVICON" "$ROOT/site/public/favicon.svg"
cp "$FAVICON" "$ROOT/site/public/logo.svg"

# Version de bureau.
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
rsvg-convert -w 64 -h 64 "$FAVICON" -o "$ROOT/desktop/skolastix_desktop/resources/icon.png"
sizes=(16 24 32 48 64 128 256)
pngs=()
for size in "${sizes[@]}"; do
  rsvg-convert -w "$size" -h "$size" "$FAVICON" -o "$TMP/$size.png"
  pngs+=("$TMP/$size.png")
done
# Pillow plutôt qu'ImageMagick : il garde chaque taille compressée en PNG (14 Ko au lieu de 370).
"$PYTHON" - "$ROOT/desktop/windows/skolastix.ico" "${pngs[@]}" <<'EOF'
import sys
from PIL import Image
out, *paths = sys.argv[1:]
images = [Image.open(p) for p in paths]
images[-1].save(out, sizes=[im.size for im in images], append_images=images[:-1])
EOF
echo "icônes de bureau : icon.png (64 px), skolastix.ico (${sizes[*]} px)"

# Application installable (PWA). Variante plein cadre : le même dessin sans coins arrondis, réduit
# au centre (72 %) pour tenir dans la zone sûre des icônes « maskable ».
ICONS="$ROOT/frontend/public/icons"
mkdir -p "$ICONS"
FULL="$TMP/full-bleed.svg"
sed -e 's/ rx="5"//' -e 's#<path #<g transform="translate(3.36 3.36) scale(0.72)"><path #' \
    -e 's#</svg>#</g></svg>#' "$FAVICON" > "$FULL"
# Le premier <path> ouvre le groupe ; le second y reste : un seul <g> autour des deux tracés.
sed -i -e '0,/<g transform/! s#<g transform="translate(3.36 3.36) scale(0.72)">##' "$FULL"
rsvg-convert -w 192 -h 192 "$FAVICON" -o "$ICONS/icon-192.png"
rsvg-convert -w 512 -h 512 "$FAVICON" -o "$ICONS/icon-512.png"
rsvg-convert -w 512 -h 512 "$FULL" -o "$ICONS/maskable-512.png"
rsvg-convert -w 180 -h 180 "$FULL" -o "$ICONS/apple-touch-icon.png"
echo "icônes de l'application installable : $ICONS"
