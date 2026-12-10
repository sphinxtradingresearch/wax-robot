"""High-end 'editorial spa' look: photo with a soft cream wash at top and bottom, a thin
frame, an elegant serif headline (one upright line + one italic line), fine spaced-out
capitals, and a gold rule. Used for single-image posts and Reels.

Fonts (free, open licence, in fonts/): Cormorant Garamond and Jost.
"""
import random
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from .config import ROOT

try:  # iPhone photos
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

FONTS = ROOT / "fonts"
INK = (58, 42, 34)
GOLD = (184, 135, 92)
MUTED = (154, 117, 82)
CREAM = (246, 238, 230)


class palette:
    """with palette(name): ... temporarily switches the text and wash colours."""
    def __init__(self, name):
        self.name = name or "cream"

    def __enter__(self):
        from .styles import PALETTES
        global INK, GOLD, MUTED, CREAM, FRAME, MONO
        self.saved = (INK, GOLD, MUTED, CREAM, FRAME, MONO)
        p = PALETTES.get(self.name, PALETTES["cream"])
        INK, GOLD, MUTED, CREAM = p["ink"], p["gold"], p["muted"], p["wash"]
        FRAME, MONO = p["ink"], p.get("mono", False)
        return self

    def __exit__(self, *exc):
        global INK, GOLD, MUTED, CREAM, FRAME, MONO
        INK, GOLD, MUTED, CREAM, FRAME, MONO = self.saved


FRAME = INK
MONO = False


def top_line(words: dict, cfg: dict) -> str:
    """The small line at the top: her business name, unless she asked for something else on that post
    (or config.yaml -> brand_on_top: false lets the AI choose a label like 'Festive preparation')."""
    if words.get("top_set_by_her"):
        return words.get("kicker") or cfg["business"]["name"]
    if cfg.get("brand_on_top", True):
        return cfg["business"]["name"]
    return words.get("kicker") or cfg["business"]["name"]


def _font(kind: str, px: int) -> ImageFont.FreeTypeFont:
    name = {"serif": "lux-serif.ttf", "italic": "lux-serif-italic.ttf", "caps": "lux-caps.ttf"}[kind]
    return ImageFont.truetype(str(FONTS / name), px)


# ------------------------------------------------------------------ layers
def photo(path: Path | None, size, focus=(0.6, 0.5)) -> Image.Image:
    if path is None:                                   # no photo: soft cream linen tone
        img = Image.new("RGB", size, (236, 224, 212))
        glow = Image.new("L", size, 0)
        ImageDraw.Draw(glow).ellipse([-size[0] * .3, -size[1] * .2, size[0] * .9, size[1] * .7], fill=140)
        from PIL import ImageFilter
        return Image.composite(Image.new("RGB", size, (250, 244, 238)), img, glow.filter(ImageFilter.GaussianBlur(160)))
    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    if MONO:                                           # "noir" palette: always true black and white
        img = ImageOps.autocontrast(ImageOps.grayscale(img), cutoff=1).convert("RGB")
    return ImageOps.fit(img, size, method=Image.LANCZOS, centering=focus)


def veil(size) -> Image.Image:
    """Cream wash top and bottom + hairline frame (transparent in the middle)."""
    w, h = size
    tall = h > w * 1.5
    stops = ([(0, .85), (.22, .45), (.36, 0), (.66, 0), (.80, .80), (1, .92)] if tall else
             [(0, .86), (.24, .55), (.40, 0), (.72, 0), (.88, .82), (1, .92)])
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for y in range(h):
        t = y / h
        for (t0, a0), (t1, a1) in zip(stops, stops[1:]):
            if t0 <= t <= t1:
                a = a0 + (a1 - a0) * (t - t0) / (t1 - t0)
                break
        d.line([(0, y), (w, y)], fill=CREAM + (int(a * 255),))
    d.rectangle([34, 34, w - 35, h - 35], outline=FRAME + (72,), width=2)
    return layer


def _caps(d, text, cx, y, px, color=INK, track=0.42):
    f = _font("caps", px)
    text = text.upper()
    sp = px * track
    widths = [f.getlength(ch) for ch in text]
    total = sum(widths) + sp * (len(text) - 1)
    x = cx - total / 2
    for ch, wd in zip(text, widths):
        d.text((x, y), ch, font=f, fill=color, anchor="ls")
        x += wd + sp


def _fit(kind, text, max_w, start, minimum=40):
    px = start
    while px > minimum and _font(kind, px).getlength(text) > max_w:
        px -= 2
    return px


def clean(text: str) -> str:
    """Removes chat formatting the AI sometimes adds (*bold*, _italic_, `code`)."""
    import re
    return re.sub(r"(?<!\w)[*_`]+|[*_`]+(?!\w)", "", text or "").strip()


def text_layer(size, items) -> Image.Image:
    """items: dicts with kind caps|serif|italic|rule, text, y (baseline), px, color."""
    w, _ = size
    items = [dict(it, text=clean(it["text"])) if "text" in it else it for it in items]
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for it in items:
        color = it.get("color", INK)
        if it["kind"] == "rule":
            d.line([(w / 2 - 45, it["y"]), (w / 2 + 45, it["y"])], fill=GOLD, width=2)
        elif it["kind"] == "caps":
            _caps(d, it["text"], w / 2, it["y"], it["px"], color, it.get("track", 0.42))
        else:
            d.text((w / 2, it["y"]), it["text"], font=_font(it["kind"], it["px"]), fill=color, anchor="ms")
    return _with_halo(layer)


def _with_halo(layer: Image.Image) -> Image.Image:
    """A soft glow in the wash colour right behind the letters, so text stays readable on busy photos."""
    from PIL import ImageFilter
    a = layer.getchannel("A")
    glow = a.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(14))
    glow = glow.point(lambda v: min(255, int(v * 1.6)) * 0.82)
    halo = Image.new("RGBA", layer.size, CREAM + (0,))
    halo.putalpha(glow.convert("L"))
    return Image.alpha_composite(halo, layer)


def headline_items(h1, h2, top, w, start_px):
    """Upright line + italic line, same size, auto-fitted to the width."""
    max_w = w - 220
    px = min(_fit("serif", h1, max_w, start_px), _fit("italic", h2, max_w, start_px)) if h2 else _fit("serif", h1, max_w, start_px)
    y1 = top + px * 0.80
    items = [dict(kind="serif", text=h1, y=y1, px=px)]
    y_end = y1
    if h2:
        y_end = y1 + px * 1.0
        items.append(dict(kind="italic", text=h2, y=y_end, px=px))
    items.append(dict(kind="rule", y=y_end + px * 0.55))
    return items


def cta_items(cfg, w, h, tall):
    b = cfg["business"]
    site = b["website"].replace("https://", "").replace("http://", "").rstrip("/")
    if tall:
        return [dict(kind="caps", text="Book your appointment", y=1420, px=40, track=.28),
                dict(kind="italic", text=site, y=1505, px=68),
                dict(kind="caps", text="Link in bio", y=1575, px=32, color=MUTED, track=.4)]
    return [dict(kind="caps", text="Book online  ·  link in bio", y=h - 140, px=34, track=.28),
            dict(kind="caps", text=site, y=h - 96, px=24, color=MUTED, track=.35),
            dict(kind="caps", text=f"{b['city']}  ·  British Columbia", y=h - 60, px=20, color=MUTED, track=.4)]


# ------------------------------------------------------------------ still image post
def compose_image(photo_path: Path, words: dict, cfg: dict, out: Path, size=(1080, 1350)) -> Path:
    layout = words.get("layout", "luxe")
    with palette(words.get("palette")):
        if layout == "funny":
            return compose_funny(photo_path, words, cfg, out, size)
        if layout == "greeting":
            return compose_greeting(photo_path, words, cfg, out, size)
        return _compose_image(photo_path, words, cfg, out, size)


def _var_font(name: str, px: int, weight: str = "Bold") -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(str(FONTS / name), px)
    try:
        f.set_variation_by_name(weight)
    except Exception:  # noqa: BLE001 - static font
        pass
    return f


def _wrap(text: str, font, max_w: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if font.getlength(trial) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    return lines + ([cur] if cur else [])


def _save(img: Image.Image, out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out, "JPEG", quality=93)
    return out


def compose_funny(photo_path, words, cfg, out, size=(1080, 1350)) -> Path:
    """Her funny-post look: a playful illustration, the joke in white on a black rounded box."""
    w, h = size
    base = (photo(photo_path, size) if photo_path else Image.new("RGB", size, (240, 226, 210))).convert("RGBA")
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    text = clean(words.get("h1", ""))
    px = 58
    while True:
        font = _var_font("fun-bold.ttf", px)
        lines = _wrap(text, font, 820)
        if len(lines) <= 5 or px <= 38:
            break
        px -= 4
    lh = px * 1.18
    box_h = lh * len(lines) + 60
    box_w = max(font.getlength(l) for l in lines) + 90
    x0, y0 = (w - box_w) / 2, 70
    d.rounded_rectangle([x0, y0, x0 + box_w, y0 + box_h], radius=44, fill=(14, 12, 12, 238))
    for i, line in enumerate(lines):
        d.text((w / 2, y0 + 30 + lh * (i + 0.5)), line, font=font, fill=(255, 255, 255), anchor="mm")
    small = _font("caps", 22)
    tag = f"{cfg['business']['name']}  ·  book online  ·  link in bio".upper()
    sp = 22 * 0.22
    tw = sum(small.getlength(c) for c in tag) + sp * (len(tag) - 1)
    d.rounded_rectangle([(w - tw) / 2 - 30, h - 96, (w + tw) / 2 + 30, h - 46], radius=25, fill=(14, 12, 12, 225))
    _caps(d, tag, w / 2, h - 62, 22, (255, 255, 255), .22)
    return _save(Image.alpha_composite(base, layer), out)


def compose_greeting(photo_path, words, cfg, out, size=(1080, 1350)) -> Path:
    """Holiday greeting: a big handwritten-style greeting over a seasonal photo."""
    from PIL import ImageFilter
    w, h = size
    base = photo(photo_path, size).convert("RGBA")
    base = Image.alpha_composite(base, veil(size))
    glow = Image.new("L", size, 0)
    ImageDraw.Draw(glow).ellipse([w * .02, h * .06, w * .98, h * .52], fill=200)
    wash = Image.new("RGBA", size, CREAM + (0,))
    wash.putalpha(glow.filter(ImageFilter.GaussianBlur(70)))
    base = Image.alpha_composite(base, wash)
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    greet = clean(words.get("h1", ""))
    px = 150
    font = _var_font("script.ttf", px)
    lines = [greet]
    if font.getlength(greet) > 900:
        parts = greet.split()
        best = min(range(1, len(parts)), key=lambda k: abs(len(" ".join(parts[:k])) - len(" ".join(parts[k:]))))
        lines = [" ".join(parts[:best]), " ".join(parts[best:])]
    while px > 70 and max(font.getlength(l) for l in lines) > 900:
        px -= 6
        font = _var_font("script.ttf", px)
    _caps(d, cfg["business"]["name"].upper(), w / 2, 126, 30, INK, .32)
    y = 200 + px * .85
    for line in lines:
        d.text((w / 2, y), line, font=font, fill=INK, anchor="ms")
        y += px * 1.02
    if words.get("h2"):
        _caps(d, words["h2"], w / 2, y + 10, 26, INK, .3)
    base = Image.alpha_composite(base, layer)
    base = Image.alpha_composite(base, text_layer(size, cta_items(cfg, w, h, tall=False)))
    return _save(base, out)


def _compose_image(photo_path: Path, words: dict, cfg: dict, out: Path, size=(1080, 1350)) -> Path:
    w, h = size
    base = photo(photo_path, size).convert("RGBA")
    base = Image.alpha_composite(base, veil(size))
    items = [dict(kind="caps", text=top_line(words, cfg), y=126, px=32, track=.32)]
    items += headline_items(clean(words["h1"]), clean(words.get("h2", "")), 175, w, 120)
    items += cta_items(cfg, w, h, tall=False)
    img = Image.alpha_composite(base, text_layer(size, items)).convert("RGB")
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "JPEG", quality=93)   # Instagram's API takes JPEG only
    return out


# ------------------------------------------------------------------ Reel
def _run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg failed:\n" + r.stderr[-1500:])


def _duration(path: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def ambient_music(out: Path, seconds: float, seed: int) -> Path:
    """A soft, calm pad made from scratch (no copyright at all) when music/ is empty."""
    roots = [220.0, 196.0, 246.9, 174.6, 261.6]
    r = random.Random(seed).choice(roots)
    ratios = [1, 1.26, 1.5, 2.0]          # major chord + octave
    expr = "+".join(f"{a}*sin(2*PI*{r * k:.1f}*t)" for a, k in zip([.09, .07, .06, .04], ratios))
    _run(["ffmpeg", "-y", "-f", "lavfi", "-i",
          f"aevalsrc='({expr})*(0.7+0.3*sin(2*PI*0.2*t))':s=48000:d={seconds + 1:.1f}",
          "-af", f"lowpass=f=1500,aecho=0.8:0.7:160|320:0.35|0.25,afade=t=in:d=1.5,"
                 f"afade=t=out:st={max(0, seconds - 1.5):.1f}:d=1.5",
          "-ac", "2", "-c:a", "aac", str(out)])
    return out


VIDEO_EXT = {".mp4", ".mov", ".m4v"}


def build_reel(photo_path: Path | None, words: dict, cfg: dict, workdir: Path, out: Path,
               music: Path | None = None, voice: Path | None = None, seed: int = 0) -> Path:
    with palette(words.get("palette")):
        return _build_reel(photo_path, words, cfg, workdir, out, music, voice, seed)


def _build_reel(photo_path: Path | None, words: dict, cfg: dict, workdir: Path, out: Path,
                music: Path | None = None, voice: Path | None = None, seed: int = 0) -> Path:
    """photo_path may also be one of her own video clips: it then plays as the background."""
    W, H = 1080, 1920
    workdir.mkdir(parents=True, exist_ok=True)
    is_clip = photo_path is not None and photo_path.suffix.lower() in VIDEO_EXT
    if not is_clip:
        photo(photo_path, (W, H), focus=(0.62, 0.5)).save(workdir / "bg.png")
    veil((W, H)).save(workdir / "veil.png")

    pairs = [(words["h1"], words.get("h2", ""))] + [tuple(p) for p in words.get("pairs", [])][:2]
    step = 3.4
    layers = []   # (png, fade_in_start, fade_out_start)
    kicker = text_layer((W, H), [dict(kind="caps", text=top_line(words, cfg),
                                      y=250, px=38, track=.3)])
    kicker.save(workdir / "k.png")
    layers.append((workdir / "k.png", 0.3, step))
    for i, (a, b) in enumerate(pairs):
        t0 = i * step
        last = i == len(pairs) - 1
        end = t0 + step + (2.6 if last else 0)
        items = headline_items(a, b, 300, W, 140)
        first, rest = [items[0]], items[1:]
        text_layer((W, H), first).save(workdir / f"p{i}a.png")
        text_layer((W, H), rest).save(workdir / f"p{i}b.png")
        layers.append((workdir / f"p{i}a.png", t0 + 0.5, end))
        layers.append((workdir / f"p{i}b.png", t0 + 1.2, end))
    total = len(pairs) * step + 2.6
    text_layer((W, H), cta_items(cfg, W, H, tall=True)).save(workdir / "cta.png")
    layers.append((workdir / "cta.png", total - 3.6, total + 5))

    clip_audio = False
    if is_clip:
        clip_len = _duration(photo_path)
        total = min(max(total, clip_len), 90.0)
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                            "-of", "csv=p=0", str(photo_path)], capture_output=True, text=True)
        clip_audio = bool(r.stdout.strip())
        if clip_audio:                                   # she is talking: the Reel is exactly her clip,
            total = min(max(clip_len, 6.0), 90.0)        # with the booking card over its last 4 seconds
            layers[-1] = (layers[-1][0], max(0.5, total - 4.0), total + 5)
    if voice and voice.exists():
        total = max(total, _duration(voice) + 1.0)
    if not music:
        music = ambient_music(workdir / "music.m4a", total, seed)

    frames = int(total * 30)
    if is_clip:
        inputs = ["-stream_loop", "-1", "-i", str(photo_path), "-loop", "1", "-i", str(workdir / "veil.png")]
    else:
        inputs = ["-loop", "1", "-i", str(workdir / "bg.png"), "-loop", "1", "-i", str(workdir / "veil.png")]
    for png, _, _ in layers:
        inputs += ["-loop", "1", "-i", str(png)]
    if is_clip:
        fc = [f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps=30,setsar=1[bg]",
              "[bg][1:v]overlay[v1]"]
    else:
        fc = [f"[0:v]scale={W * 2}:{H * 2},zoompan=z='min(1+0.00045*on,1.16)':d={frames}:"
              f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps=30[bg]", "[bg][1:v]overlay[v1]"]
    cur = "v1"
    for i, (_, t_in, t_out) in enumerate(layers):
        n = i + 2
        fc.append(f"[{n}:v]format=rgba,fade=t=in:st={t_in:.2f}:d=0.8:alpha=1,"
                  f"fade=t=out:st={t_out:.2f}:d=0.6:alpha=1[o{n}]")
        fc.append(f"[{cur}][o{n}]overlay[v{n}]")
        cur = f"v{n}"
    fc.append(f"[{cur}]format=yuv420p[vout]")
    a_idx = len(layers) + 2
    inputs += ["-stream_loop", "-1", "-i", str(music)]
    vol = cfg["reels"].get("music_volume", 0.25) * (0.5 if (voice or clip_audio) else 1.0) * 3
    fc.append(f"[{a_idx}:a]volume={vol:.2f},afade=t=out:st={max(0, total - 1.5):.2f}:d=1.5[m]")
    amap = "[m]"
    if clip_audio:                                       # her voice from the video, music underneath
        fc.append("[0:a]aresample=48000,aformat=channel_layouts=stereo,volume=1.2[cv];"
                  "[m][cv]amix=inputs=2:duration=first:normalize=0[mc]")
        amap = "[mc]"
    if voice and voice.exists():
        inputs += ["-i", str(voice)]
        fc.append(f"[{a_idx + 1}:a]adelay=500|500,volume=1.4[vo];{amap}[vo]amix=inputs=2:duration=first:normalize=0[am]")
        amap = "[am]"
    _run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[vout]", "-map", amap,
          "-t", f"{total:.2f}", "-r", "30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
          "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)])
    return out
