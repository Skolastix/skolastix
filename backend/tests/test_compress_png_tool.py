"""
Compression des captures PNG (`tools/media/compress_png.py`, audit d'architecture TRANS-2 point 2) :
une capture d'interface est réduite à une palette sans perte visible ; une image que la palette
abîmerait, ou qui a une transparence réelle, est laissée telle quelle.
"""
import importlib.util
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def tool():
    spec = importlib.util.spec_from_file_location("compress_png", REPO / "tools" / "media" / "compress_png.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["compress_png"] = module
    spec.loader.exec_module(module)
    return module


def _interface_like(path: Path) -> None:
    """Fond clair, texte, pastilles saturées et un dégradé discret : une capture typique."""
    image = Image.new("RGB", (600, 400), (248, 250, 252))
    draw = ImageDraw.Draw(image)
    for y in range(400):
        draw.line([(0, y), (80, y)], fill=(240 - y // 20, 244 - y // 25, 248))
    for row in range(12):
        draw.text((100, 20 + row * 30), "Emploi du temps — Collège Jean Jaurès 6eA", fill=(30, 41, 59))
        draw.ellipse([(560, 20 + row * 30), (576, 36 + row * 30)], fill=(220, 38, 38))
    draw.rectangle([(300, 200), (500, 300)], fill=(15, 118, 110))
    image.save(path, "PNG")


def test_an_interface_capture_is_compressed_without_visible_loss(tool, tmp_path):
    path = tmp_path / "capture.png"
    _interface_like(path)
    original = Image.open(path).convert("RGB")
    outcome = tool.compress(path)
    assert outcome.replaced and outcome.after < outcome.before
    reduced = Image.open(path).convert("RGB")
    assert tool.psnr(original, reduced) >= tool.DEFAULT_MIN_PSNR
    assert tool.off_share(original, reduced) <= tool.MAX_OFF_SHARE
    # Rejouée sur sa propre sortie : rien à refaire (idempotente).
    assert tool.compress(path).replaced is False


def test_a_photograph_like_image_is_left_untouched(tool, tmp_path):
    """Bruit coloré : 256 couleurs ne suffisent pas, l'original est gardé tel quel."""
    path = tmp_path / "bruit.png"
    Image.merge("RGB", [
        Image.effect_noise((300, 300), 120), Image.effect_noise((300, 300), 90), Image.effect_noise((300, 300), 60),
    ]).save(path)
    before = path.read_bytes()
    outcome = tool.compress(path)
    assert not outcome.replaced
    assert path.read_bytes() == before


def test_real_transparency_is_left_untouched(tool, tmp_path):
    path = tmp_path / "transparent.png"
    image = Image.new("RGBA", (200, 200), (255, 255, 255, 0))
    ImageDraw.Draw(image).ellipse([(20, 20), (180, 180)], fill=(15, 118, 110, 200))
    image.save(path)
    assert tool.compress(path).reason == "transparence"


def test_dry_run_writes_nothing(tool, tmp_path):
    path = tmp_path / "capture.png"
    _interface_like(path)
    before = path.read_bytes()
    assert tool.compress(path, dry_run=True).replaced
    assert path.read_bytes() == before
