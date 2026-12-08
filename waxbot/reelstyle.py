"""Reel-style visuals: full-screen background (her photo, a stock/AI photo, or a soft
candle-light bokeh), Instagram-style boxed text, step chips, stickers and a booking end card.

Everything is drawn in two layers so Reels can animate the text over a moving background:
  background(...)  -> RGB image
  overlay(...)     -> transparent RGBA image with the text
"""
import random
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

from .config import ROOT

try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

FONTS = ROOT / "fonts"
INK = (43, 30, 28)
WHITE = (255, 255, 255)
PALETTES = [  # candle-light, blush spa, honey, sage
    [(255, 196, 120), (255, 226, 170), (230, 150, 90), (255, 240, 210)],
    [(240, 190, 180), (255, 220, 210), (215, 150, 150), (250, 235, 225)],
    [(230, 180, 110), (250, 215, 150), (200, 140, 80), (255, 235, 200)],
    [(200, 210, 180), (235, 230, 205), (170, 185, 150), (250, 245, 230)],
]
BASES = [(40, 26, 20), (52, 34, 34), (46, 32, 22), (34, 38, 30)]


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    p = FONTS / f"{name}.ttf"
    if not p.exists():
        p = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
    return ImageFont.truetype(str(p), size)


def hex2rgb(h: str) -> tuple:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


# ------------------------------------------------------------------ backgrounds
def bokeh(size, seed: int) -> Image.Image:
    """Soft out-of-focus candle-light look, like a blurred spa photo."""
    rnd = random.Random(seed)
    k = rnd.randrange(len(PALETTES))
    pal, base = PALETTES[k], BASES[k]
    w, h = size
    sw, sh = w // 2, h // 2
    img = Image.new("RGB", (sw, sh), base)
    # warm glow from one side
    glow = Image.new("L", (sw, sh), 0)
    gd = ImageDraw.Draw(glow)
    gx, gy = rnd.uniform(0.1, 0.9) * sw, rnd.uniform(0.25, 0.75) * sh
    for r in range(int(sh * 0.9), 0, -12):
        gd.ellipse([gx - r, gy - r, gx + r, gy + r], fill=int(200 * (1 - r / (sh * 0.9)) ** 1.4))
    img = Image.composite(Image.new("RGB", (sw, sh), pal[0]), img, glow.filter(ImageFilter.GaussianBlur(40)))
    # bokeh discs in three depth layers, added like light (screen blend)
    for n, rmin, rmax, blur, bright in [(40, 30, 80, 12, 0.35), (22, 60, 130, 6, 0.55), (10, 90, 170, 2.5, 0.75)]:
        lay = Image.new("RGB", (sw, sh), (0, 0, 0))
        ld = ImageDraw.Draw(lay)
        for _ in range(n):
            r = rnd.uniform(rmin, rmax) / 2
            x, y = rnd.gauss(gx, sw * 0.38), rnd.gauss(gy, sh * 0.32)
            c = rnd.choice(pal)
            k2 = bright * rnd.uniform(0.35, 1.0)
            fillc = tuple(int(v * k2) for v in c)
            edge = tuple(min(255, int(v * k2 * 1.35)) for v in c)
            ld.ellipse([x - r, y - r, x + r, y + r], fill=fillc, outline=edge, width=3)
        img = ImageChops.screen(img, lay.filter(ImageFilter.GaussianBlur(blur)))
    img = img.resize(size, Image.LANCZOS)
    return _finish(img, seed)


def photo(path: Path, size) -> Image.Image:
    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    img = ImageOps.fit(img, size, method=Image.LANCZOS, centering=(0.5, 0.42))
    return _finish(img, 0, grain=False)


def _finish(img: Image.Image, seed: int, grain=True) -> Image.Image:
    w, h = img.size
    # vignette + darker top and bottom so white text boxes and Instagram's buttons read well
    shade = Image.new("L", (w, h), 0)
    sd = ImageDraw.Draw(shade)
    for y in range(h):
        t = y / h
        a = 110 * max(0, 0.22 - t) / 0.22 + 150 * max(0, t - 0.68) / 0.32
        sd.line([(0, y), (w, y)], fill=int(a))
    img = Image.composite(Image.new("RGB", (w, h), (0, 0, 0)), img, shade)
    if grain:  # light film grain makes the blur feel photographic
        noise = Image.effect_noise((w // 2, h // 2), 18).resize((w, h)).convert("RGB")
        img = Image.blend(img, noise, 0.05)
    return img


def background(cfg, size, seed: int, photo_path: Path | None) -> Image.Image:
    if photo_path and Path(photo_path).exists():
        return photo(Path(photo_path), size)
    return bokeh(size, seed)


# ------------------------------------------------------------------ text pieces
def _wrap(text, f, max_w):
    d = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    words, lines, line = text.split(), [], ""
    for wd in words:
        test = (line + " " + wd).strip()
        if d.textlength(test, font=f) <= max_w:
            line = test
        else:
            lines.append(line)
            line = wd
    lines.append(line)
    return [ln for ln in lines if ln]


def boxed(img, text, f, cx, y, max_w, fill=WHITE, ink=INK, pad=(34, 16), radius=20, gap=0):
    """Instagram 'classic' text: each line in its own rounded box, centred."""
    d = ImageDraw.Draw(img)
    lines = _wrap(text, f, max_w)
    asc, desc = f.getmetrics()
    lh = asc + desc + pad[1] * 2
    for ln in lines:
        tw = d.textlength(ln, font=f)
        x0 = cx - tw / 2 - pad[0]
        d.rounded_rectangle([x0, y, x0 + tw + pad[0] * 2, y + lh], radius=radius, fill=fill)
        d.text((cx - tw / 2, y + pad[1] + 2), ln, font=f, fill=ink)
        y += lh + gap
    return y


def fit_boxed_font(text, name, start, max_w, max_lines):
    size = start
    while size > 40:
        f = font(name, size)
        if len(_wrap(text, f, max_w)) <= max_lines:
            return f
        size -= 4
    return font(name, 40)


def pill(img, text, f, x, y, fill, ink, pad=(26, 12), anchor="left"):
    d = ImageDraw.Draw(img)
    tw = d.textlength(text, font=f)
    asc, desc = f.getmetrics()
    w, h = tw + pad[0] * 2, asc + desc + pad[1] * 2
    if anchor == "center":
        x -= w / 2
    d.rounded_rectangle([x, y, x + w, y + h], radius=h / 2, fill=fill)
    d.text((x + pad[0], y + pad[1]), text, font=f, fill=ink)
    return x, y, x + w, y + h


def bookmark_icon(d, x, y, s, color):
    d.polygon([(x, y), (x + s, y), (x + s, y + s * 1.3), (x + s / 2, y + s * 0.95), (x, y + s * 1.3)], fill=color)


def pin_icon(d, x, y, s, color):
    d.ellipse([x, y, x + s, y + s], fill=color)
    d.polygon([(x + s * 0.12, y + s * 0.62), (x + s * 0.88, y + s * 0.62), (x + s / 2, y + s * 1.35)], fill=color)
    d.ellipse([x + s * 0.32, y + s * 0.3, x + s * 0.68, y + s * 0.66], fill=WHITE)


def arrow_down(d, cx, y, s, color, width=10):
    d.line([(cx, y), (cx, y + s)], fill=color, width=width)
    d.polygon([(cx - s * 0.32, y + s * 0.62), (cx + s * 0.32, y + s * 0.62), (cx, y + s * 1.05)], fill=color)


# ------------------------------------------------------------------ overlays
def overlay(kind: str, text: str, cfg: dict, size, step: tuple[int, int] | None = None) -> Image.Image:
    """kind: hook | tip | cta.  Safe zones: text kept clear of Instagram's top bar,
    right-hand buttons and bottom caption."""
    w, h = size
    tall = h > w * 1.5
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    accent = hex2rgb(cfg["brand"]["accent"])
    cx = w // 2 - (20 if tall else 0)
    max_w = w - (230 if tall else 170)
    top = int(h * (0.20 if tall else 0.16))

    if kind == "hook":
        y = top
        _, _, _, by = pill(img, "SAVE THIS FOR LATER", font("heading", 34 if tall else 30), cx, y,
                           accent, INK, anchor="center")
        bookmark_icon(d, cx - 22, by + 26, 44, WHITE)
        f = fit_boxed_font(text, "black", 92 if tall else 84, max_w, 4)
        boxed(img, text, f, cx, by + 110, max_w)
    elif kind == "tip":
        i, n = step
        y = int(h * (0.30 if tall else 0.24))
        pill(img, f"{i}/{n}", font("black", 48 if tall else 42), cx, y, accent, INK, pad=(34, 10), anchor="center")
        f = fit_boxed_font(text, "heading", 72 if tall else 64, max_w, 5)
        boxed(img, text, f, cx, y + (110 if tall else 96), max_w)
    else:  # cta end card
        b = cfg["business"]
        y = int(h * (0.17 if tall else 0.10))
        f = fit_boxed_font("Ready for smooth skin?", "black", 96 if tall else 84, max_w, 3)
        y = boxed(img, "Ready for smooth skin?", f, cx, y, max_w)
        y += 50
        cf = font("black", 58 if tall else 50)
        cy0 = y
        boxed(img, f"Comment “{b['dm_keyword']}”", cf, cx, y, max_w, fill=accent, ink=INK, radius=26)
        sf = font("body", 40 if tall else 36)
        tw = d.textlength("& I'll DM you this week's openings", font=sf)
        d.text((cx - tw / 2, cy0 + 126), "& I'll DM you this week's openings", font=sf, fill=WHITE)
        arrow_down(d, cx, cy0 + 210, 110 if tall else 80, WHITE)
        y = cy0 + (360 if tall else 310)
        bf = font("black", 50 if tall else 44)
        x0, y0, x1, y1 = pill(img, f"BOOK: {b['website']}", bf, cx, y, WHITE, INK, pad=(44, 24), anchor="center")
        lf = font("heading", 36 if tall else 32)
        lt = f"{b['city']}, BC"
        tw = d.textlength(lt, font=lf)
        lx = cx - (tw + 50) / 2
        pin_icon(d, lx, y1 + 40, 34, accent)
        d.text((lx + 50, y1 + 36), lt, font=lf, fill=WHITE)
    return img


def compose(kind, text, cfg, size, seed, photo_path=None, step=None) -> Image.Image:
    bg = background(cfg, size, seed, photo_path).convert("RGBA")
    return Image.alpha_composite(bg, overlay(kind, text, cfg, size, step)).convert("RGB")
