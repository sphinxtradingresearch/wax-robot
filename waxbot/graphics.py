"""Draws branded slides with Pillow: carousel slides (1080x1350) and Reel scenes (1080x1920)."""
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from .config import ROOT, font_path

try:  # iPhone photos (.heic)
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

PHOTO_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic"}


def hex2rgb(h: str) -> tuple:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def list_photos(folder: str | None) -> list[Path]:
    if not folder:
        return []
    d = ROOT / "photos" / folder
    return sorted(p for p in d.glob("*") if p.suffix.lower() in PHOTO_EXT) if d.exists() else []


def choose_photos(folder: str | None, n: int, recently_used: list[str]) -> list[Path]:
    photos = list_photos(folder)
    if not photos:
        return []
    fresh = [p for p in photos if p.name not in recently_used] or photos
    random.shuffle(fresh)
    out = fresh[:n]
    while len(out) < n:                     # reuse if there are fewer photos than scenes
        out.append(random.choice(photos))
    return out


def _wrap(draw, text, font, max_w):
    words, lines, line = text.split(), [], ""
    for w in words:
        test = (line + " " + w).strip()
        if draw.textlength(test, font=font) <= max_w:
            line = test
        else:
            if line:
                lines.append(line)
            line = w
    if line:
        lines.append(line)
    return lines


def _fit_text(draw, text, kind, cfg, max_w, max_h, start_size, min_size=40):
    size = start_size
    while size >= min_size:
        font = ImageFont.truetype(font_path(cfg, kind), size)
        lines = _wrap(draw, text, font, max_w)
        line_h = int(size * 1.22)
        if len(lines) * line_h <= max_h:
            return font, lines, line_h
        size -= 4
    font = ImageFont.truetype(font_path(cfg, kind), min_size)
    return font, _wrap(draw, text, font, max_w), int(min_size * 1.22)


def _cover(photo: Path, size) -> Image.Image:
    img = Image.open(photo)
    img = ImageOps.exif_transpose(img).convert("RGB")
    return ImageOps.fit(img, size, method=Image.LANCZOS, centering=(0.5, 0.4))


def _plain_background(size, cfg, seed: int) -> Image.Image:
    rnd = random.Random(seed)
    bg = Image.new("RGB", size, hex2rgb(cfg["brand"]["background"]))
    d = ImageDraw.Draw(bg)
    w, h = size
    soft = hex2rgb(cfg["brand"]["soft"])
    # two soft circles for a calm, spa-like look
    r1 = int(w * rnd.uniform(0.45, 0.6))
    cx, cy = int(w * rnd.uniform(0.75, 1.0)), int(h * rnd.uniform(0.0, 0.2))
    d.ellipse([cx - r1, cy - r1, cx + r1, cy + r1], fill=soft)
    r2 = int(w * rnd.uniform(0.3, 0.42))
    cx, cy = int(w * rnd.uniform(0.0, 0.2)), int(h * rnd.uniform(0.8, 1.0))
    d.ellipse([cx - r2, cy - r2, cx + r2, cy + r2], fill=soft)
    return bg.filter(ImageFilter.GaussianBlur(2))


def _photo_background(photo: Path, size) -> Image.Image:
    img = _cover(photo, size)
    shade = Image.new("L", size, 0)
    sd = ImageDraw.Draw(shade)
    h = size[1]
    for y in range(h):                      # darken the lower half so text reads well
        a = int(min(1, max(0, (y - h * 0.45) / (h * 0.35))) * 200)
        sd.line([(0, y), (size[0], y)], fill=a)
    dark = Image.new("RGB", size, (25, 18, 16))
    return Image.composite(dark, img, shade)


def render(kind: str, text: str, cfg: dict, out: Path, photo: Path | None = None,
           label: str | None = None, size=(1080, 1350), seed: int = 0, step=None) -> Path:
    """kind: 'cover', 'slide' or 'cta' (Reel-style look from reelstyle.py)."""
    from . import reelstyle
    k = {"cover": "hook", "slide": "tip", "cta": "cta"}[kind]
    img = reelstyle.compose(k, text, cfg, size, seed, photo_path=photo, step=step)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.suffix.lower() in (".jpg", ".jpeg"):
        img.save(out, "JPEG", quality=92)   # Instagram's API only accepts JPEG images
    else:
        img.save(out)
    return out
