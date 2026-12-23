"""Builds the Discourse logos (wide 120 px high, square 120x120) from the app's favicon.

The word "Skolastix" is converted to vector paths with Inter (the site's font, weight 600 like the
app's BaseLogo), so the SVG renders the same everywhere without the font installed.
Usage: python make_logos.py <inter-roman-latin.woff2> <output dir>
"""
import sys
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

FONT_PATH, OUT_DIR = Path(sys.argv[1]), Path(sys.argv[2])
OUT_DIR.mkdir(parents=True, exist_ok=True)

TEXT = "Skolastix"
HEIGHT = 120
ICON = 96          # icon side in the wide logo
GAP = 24           # icon to text
FONT_SIZE = 66
# Charte de l'application (frontend/src/assets/tokens.css): "sarcelle" accent, zinc neutrals.
ACCENT = "#0F766E"
TEXT_COLORS = {"light": "#18181B", "dark": "#FAFAFA"}

font = instantiateVariableFont(TTFont(FONT_PATH), {"wght": 600, "opsz": 32})
upem = font["head"].unitsPerEm
scale = FONT_SIZE / upem
glyph_set = font.getGlyphSet()
cmap = font.getBestCmap()
hmtx = font["hmtx"]

# Vertical centering on the ascender height of the word (k, l, t), no descender in "Skolastix".
bounds = []
for char in TEXT:
    glyph = font["glyf"][cmap[ord(char)]] if "glyf" in font else None
    if glyph is not None and glyph.numberOfContours:
        bounds.append((glyph.yMin, glyph.yMax))
y_min = min(b[0] for b in bounds) * scale
y_max = max(b[1] for b in bounds) * scale
baseline = HEIGHT / 2 + (y_max + y_min) / 2

paths, x = [], 0.0
for char in TEXT:
    name = cmap[ord(char)]
    pen = SVGPathPen(glyph_set)
    glyph_set[name].draw(TransformPen(pen, (scale, 0, 0, -scale, x, baseline)))
    paths.append(pen.getCommands())
    x += hmtx[name][0] * scale
text_width = x


def icon(x0: float, y0: float, size: float) -> str:
    """The favicon (24x24 viewBox) placed at (x0, y0) with the given side."""
    return (
        f'<g transform="translate({x0} {y0}) scale({size / 24})">'
        f'<rect width="24" height="24" rx="5" fill="{ACCENT}"/>'
        '<path d="M6 5h12L6 19h12Z" fill="none" stroke="#fff" stroke-width="1.6" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
        '<path d="M9 18.6h6L12 15Z" fill="#fff" stroke="#fff" stroke-width="1" stroke-linejoin="round"/>'
        "</g>"
    )


icon_y = (HEIGHT - ICON) / 2
text_x = ICON + GAP
width = round(text_x + text_width + 4)
for variant, color in TEXT_COLORS.items():
    word = "".join(f'<path d="{d}"/>' for d in paths)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{HEIGHT}" '
        f'viewBox="0 0 {width} {HEIGHT}">{icon(0, icon_y, ICON)}'
        f'<g transform="translate({text_x} 0)" fill="{color}">{word}</g></svg>\n'
    )
    (OUT_DIR / f"skolastix-logo-{variant}.svg").write_text(svg)

square = f'<svg xmlns="http://www.w3.org/2000/svg" width="120" height="120" viewBox="0 0 120 120">{icon(0, 0, 120)}</svg>\n'
(OUT_DIR / "skolastix-logo-small.svg").write_text(square)
print(f"wide logo: {width}x{HEIGHT}, square: 120x120 -> {OUT_DIR}")
