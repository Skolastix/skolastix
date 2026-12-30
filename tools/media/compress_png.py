"""
Compression des captures PNG du dépôt, sans perte visible (audit d'architecture du 2026-12-29,
TRANS-2 point 2).

Chaque version d'un binaire versionné reste dans l'historique pour toujours : une capture de
maquette de 1,5 Mo, refaite trois fois, pèse 4,5 Mo dans tout clone. Ce script réduit chaque
capture à une palette de 256 couleurs, ce qui divise souvent sa taille par deux à quatre.

**Méthode.** Pillow seulement (déjà installé avec le back : aucun outil système à installer) :
quantification par coupe médiane (`MEDIANCUT`) affinée par deux passes de k-moyennes
(`kmeans=2`), sans tramage, puis `optimize=True`. Une image n'est remplacée que si les trois
conditions sont réunies :

- **écart moyen invisible** : rapport signal/bruit (PSNR) d'au moins `--min-psnr` décibels (40 par
  défaut) entre l'original et la version réduite ;
- **aucune couleur faussée** : au plus `MAX_OFF_SHARE` (0,1 %) des pixels s'écartent de plus de
  `OFF_THRESHOLD` (32 sur 255) de leur couleur d'origine. Le PSNR seul ne suffit pas : une coupe
  médiane sans k-moyennes donnait 40,7 dB et assombrissait pourtant, à l'œil, les petites pastilles
  saturées (rouge, bleu des liens), peu nombreuses donc mal servies par la palette. Les k-moyennes
  corrigent ce défaut ; ce critère le garde. `FASTOCTREE`, plus rapide, a été écarté (37 dB, ombres
  des cartes effacées) ;
- **gain réel** : au moins `--min-gain` (20 % par défaut) de moins, sinon l'original est gardé.

Une image avec transparence réelle est laissée telle quelle (la coupe médiane de Pillow ne traite
pas la couche alpha). `oxipng` et `pngquant` feraient un peu mieux s'ils étaient installés ; ils ne
le sont pas sur les postes du projet, d'où ce choix.

Usage, depuis la racine du dépôt :
    backend/.venv/bin/python tools/media/compress_png.py <fichier.png | dossier> [...]
    backend/.venv/bin/python tools/media/compress_png.py --tracked --min-size 500000
`--tracked` prend les PNG suivis par git ; `--dry-run` montre ce qui serait fait. Les scripts de
capture l'appellent sur les images qu'ils écrivent (`tools/media/compress_png.mjs`).
"""
from __future__ import annotations

import argparse
import io
import math
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

DEFAULT_MIN_PSNR = 40.0
DEFAULT_MIN_GAIN = 0.20
OFF_THRESHOLD = 32
MAX_OFF_SHARE = 0.001


@dataclass
class Outcome:
    path: Path
    before: int
    after: int
    psnr: float
    replaced: bool
    reason: str


def psnr(original: Image.Image, reduced: Image.Image) -> float:
    """Rapport signal/bruit en décibels (infini si les deux images sont identiques)."""
    difference = ImageChops.difference(original, reduced)
    squares = ImageStat.Stat(difference).sum2
    mse = sum(squares) / (len(squares) * original.size[0] * original.size[1])
    return math.inf if mse == 0 else 10 * math.log10(255 ** 2 / mse)


def off_share(original: Image.Image, reduced: Image.Image, threshold: int = OFF_THRESHOLD) -> float:
    """Part des pixels dont un canal s'écarte de plus de `threshold` de l'original."""
    red, green, blue = ImageChops.difference(original, reduced).split()
    worst = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    histogram = worst.histogram()
    return sum(histogram[threshold + 1:]) / sum(histogram)


def _opaque_rgb(image: Image.Image) -> Image.Image | None:
    """L'image en RGB, ou None si elle a une transparence réelle (laissée telle quelle)."""
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        if rgba.getextrema()[3][0] < 255:
            return None
        return rgba.convert("RGB")
    return image.convert("RGB")


def compress(path: Path, *, min_psnr: float = DEFAULT_MIN_PSNR, min_gain: float = DEFAULT_MIN_GAIN,
             dry_run: bool = False) -> Outcome:
    before = path.stat().st_size
    with Image.open(path) as source:
        source.load()
        if source.mode == "P" and len(source.getcolors(256) or []) <= 256 and "transparency" not in source.info:
            return Outcome(path, before, before, math.inf, False, "déjà en palette")
        rgb = _opaque_rgb(source)
    if rgb is None:
        return Outcome(path, before, before, math.inf, False, "transparence")
    reduced = rgb.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE, kmeans=2)
    reduced_rgb = reduced.convert("RGB")
    quality = psnr(rgb, reduced_rgb)
    buffer = io.BytesIO()
    reduced.save(buffer, "PNG", optimize=True)
    after = len(buffer.getvalue())
    if quality < min_psnr:
        return Outcome(path, before, after, quality, False, f"PSNR {quality:.1f} dB < {min_psnr:g}")
    share = off_share(rgb, reduced_rgb)
    if share > MAX_OFF_SHARE:
        return Outcome(path, before, after, quality, False, f"couleurs faussées {share:.2%}")
    if after > before * (1 - min_gain):
        return Outcome(path, before, after, quality, False, "gain insuffisant")
    if not dry_run:
        path.write_bytes(buffer.getvalue())
    return Outcome(path, before, after, quality, True, "compressée")


def _collect(targets: list[str], tracked: bool, min_size: int) -> list[Path]:
    paths: list[Path] = []
    if tracked:
        listed = subprocess.run(["git", "ls-files", "-z", "*.png"], capture_output=True, check=True).stdout
        paths += [Path(name) for name in listed.decode().split("\0") if name]
    for target in targets:
        candidate = Path(target)
        paths += sorted(candidate.rglob("*.png")) if candidate.is_dir() else [candidate]
    return [p for p in dict.fromkeys(paths) if p.is_file() and p.stat().st_size >= min_size]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compresse des captures PNG sans perte visible.")
    parser.add_argument("targets", nargs="*", help="fichiers PNG ou dossiers")
    parser.add_argument("--tracked", action="store_true", help="tous les PNG suivis par git")
    parser.add_argument("--exclude", action="append", default=[], help="préfixe de chemin à laisser de côté")
    parser.add_argument("--min-size", type=int, default=0, help="taille minimale en octets")
    parser.add_argument("--min-psnr", type=float, default=DEFAULT_MIN_PSNR)
    parser.add_argument("--min-gain", type=float, default=DEFAULT_MIN_GAIN)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    paths = [p for p in _collect(args.targets, args.tracked, args.min_size)
             if not any(p.as_posix().startswith(prefix) for prefix in args.exclude)]
    saved = 0
    for path in paths:
        outcome = compress(path, min_psnr=args.min_psnr, min_gain=args.min_gain, dry_run=args.dry_run)
        if outcome.replaced:
            saved += outcome.before - outcome.after
        print(f"{outcome.reason:<22} {outcome.before / 1024:8.0f} Ko → {outcome.after / 1024:8.0f} Ko"
              f"  PSNR {outcome.psnr:5.1f} dB  {outcome.path}")
    print(f"{len(paths)} image(s), {saved / 1024 / 1024:.1f} Mo gagnés{' (essai à blanc)' if args.dry_run else ''}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
