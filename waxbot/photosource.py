"""Photorealistic photos for posts when her own photo folder for an idea is empty.

Order (config.yaml -> photos.sources), first one that works wins:
  gemini - Google's Gemini image model through the API (best quality; roughly 4 cents per image,
           needs GEMINI_API_KEY with billing switched on in Google AI Studio)
  ai     - Pollinations (free, lower quality, may be rate-limited)
  pexels - free stock photos (needs PEXELS_API_KEY)
Her own photos always win. "Results" ideas (before/after) never use AI or stock.
Downloaded files are kept under photos/_auto/ so a Reel can be rebuilt identically at post time.
"""
import base64
import hashlib
import random
import re
import time
import urllib.parse
from pathlib import Path

import requests

from .config import ROOT, load_config, secret

AUTO = ROOT / "photos" / "_auto"

# The wording that produced the approved test photo, with the scene swapped in.
TEMPLATE = ("Photorealistic editorial photo for a luxury waxing studio. {scene} "
            "Soft, warm window light from the left, gentle shadows, shallow depth of field with a creamy "
            "blurred background of beige walls and a lit candle. Natural skin texture, realistic hands. "
            "Calm, clean, high-end spa mood in cream, beige and honey tones. Shot on a 50mm lens at f/2. "
            "Vertical {ratio} format. Leave the top third of the frame soft and uncluttered for text. "
            "No text, no logos, no watermark.")

SCENES = {
    "leg": "Close-up of an esthetician's hand in a black nitrile glove gliding a wooden spatula of warm, glossy "
           "honey-gold wax across a woman's smooth lower leg. She rests on a treatment bed with crisp white linen "
           "and a folded waffle towel.",
    "arm": "Close-up of an esthetician's gloved hand spreading a thin layer of warm honey-gold wax with a wooden "
           "spatula along a woman's forearm resting on white linen.",
    "pot": "A professional wax warmer on a marble side table, a wooden spatula lifting a glossy ribbon of melted "
           "honey-gold wax, folded white towels and a candle beside it.",
    "room": "An inviting waxing studio room: treatment bed with crisp white linen and a folded waffle towel, "
            "sheer linen curtains, a small plant, a wooden shelf with neat wax pots and a candle.",
    "smooth": "A woman's smooth, glowing legs stretched out on crisp white linen, one hand resting on her knee, "
              "soft morning light.",
    "lotion": "A woman's hands smoothing a light, fragrance-free moisturizer onto her lower leg, cream linen "
              "and a folded towel nearby.",
    "brows": "Close-up of an esthetician's gloved hands holding a slim wooden applicator near a woman's relaxed, "
             "neatly shaped eyebrow, her eyes closed, soft focus.",
    "gift": "An elegant cream gift card with a thin gold ribbon on a linen tray beside dried flowers and a lit candle.",
    "towels": "Neatly rolled white and oatmeal waffle towels, a wax warmer and wooden spatulas on a light oak shelf.",
    "men": "A relaxed man lying face down on a spa treatment bed covered with white linen, an esthetician's gloved "
           "hand smoothing warm wax on his upper back.",
}
SCENE_FOR_IDEA = {
    "first-wax-5-steps": "pot", "does-brazilian-hurt": "leg", "myth-thicker": "smooth", "minute-by-minute": "room",
    "wax-vs-shave-vs-laser": "smooth", "guys-welcome": "men", "meds-check": "lotion", "room-tour": "room",
    "first-48-hours": "lotion", "ingrown-fixes": "lotion", "dont-do-this": "towels", "how-often": "arm",
    "hi-im": "room", "why-i-started": "pot", "client-love": "towels", "openings": "room",
    "refer-friend": "gift", "gift-cards": "gift", "wedding-timeline": "smooth",
}
STOCK_QUERY = {"leg": "waxing legs spa", "arm": "waxing arm", "pot": "wax warmer spa", "room": "spa treatment room",
               "smooth": "smooth legs", "lotion": "applying lotion legs", "brows": "eyebrow spa",
               "gift": "spa gift card", "towels": "spa towels", "men": "man spa massage"}


def _save(content: bytes, name: str) -> Path:
    AUTO.mkdir(parents=True, exist_ok=True)
    p = AUTO / name
    p.write_bytes(content)
    return p


STYLED = ("Photorealistic editorial photo for a luxury waxing studio. {scene} "
          "{light} Colour palette: {mood}. Shallow depth of field with a soft, creamy blurred background. "
          "Natural skin texture, realistic hands, adults only. Elegant, professional, high-end spa mood, "
          "like a beauty magazine. Shot on a 50mm lens at f/2. Vertical {ratio} format. Keep the top third "
          "and the bottom fifth of the frame soft and uncluttered for text. No text, no logos, no watermark.")


CARTOON = ("A warm, funny hand-drawn illustration in a coloured-pencil and gouache storybook style, "
           "soft beige and pink tones, expressive friendly characters, adults only, tasteful and family-friendly. "
           "{scene} The setting is a clean, cozy waxing studio unless the scene says otherwise. "
           "Vertical {ratio} format. Keep the top quarter of the picture plain and simple for a caption. "
           "No text, no letters, no speech bubbles, no logos.")


def prompt_for(idea: dict, ratio: str, style: dict | None = None) -> tuple[str, str]:
    if idea.get("layout") == "funny":
        scene = (idea.get("scene_override") or idea.get("scene", "")).strip().rstrip(".") + "."
        return "cartoon", CARTOON.format(scene=scene, ratio=ratio)
    if style and style.get("scene") == "holiday":
        from .styles import PALETTES
        pal = PALETTES[style["palette"]]
        scene = idea.get("scene_override") or idea.get("scene", "")
        light = ("Warm, glowing firelight and candlelight." if re.search(r"fire|candle|cozy|festive", scene, re.I)
                 else "Low, warm candlelight." if pal["dark"] else "Soft, flattering natural light.")
        return "holiday", STYLED.format(scene=scene, light=light, mood=pal["mood"], ratio=ratio)
    if style:
        from .styles import PALETTES, SCENES
        pal = PALETTES[style["palette"]]
        light = ("Low, warm candlelight with rich shadows." if pal["dark"]
                 else "Soft, flattering natural window light with gentle shadows.")
        scene = SCENES.get(style["scene"], ("", ""))[1]
        if idea.get("custom") and idea.get("scene"):
            scene = idea["scene"]
        if idea.get("scene_override"):
            scene = idea["scene_override"]
            if re.search(r"fire|candle|cozy|festive|christmas", scene, re.I):
                light = "Warm, glowing firelight and candlelight."
        return style["scene"], STYLED.format(scene=scene, light=light, mood=pal["mood"], ratio=ratio)
    if idea.get("custom"):
        scene = idea.get("scene") or (f"A calm still life that suits this post: {idea['brief']} "
                                      "Show the studio, products, flowers or hands only, no faces.")
        return "towels", TEMPLATE.format(scene=scene, ratio=ratio)
    key = SCENE_FOR_IDEA.get(idea["id"], "leg")
    return key, TEMPLATE.format(scene=SCENES[key], ratio=ratio)


def _gemini(prompt: str, ratio: str, model: str) -> Path | None:
    key = secret("GEMINI_API_KEY", required=False)
    if not key:
        return None
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": ratio}}}
    r = requests.post(url, params={"key": key}, json=body, timeout=180)
    if r.status_code != 200:
        raise RuntimeError(f"Gemini image error {r.status_code}: {r.text[:300]}")
    for part in r.json()["candidates"][0]["content"]["parts"]:
        data = part.get("inlineData") or part.get("inline_data")
        if data:
            raw = base64.b64decode(data["data"])
            ext = ".png" if "png" in data.get("mimeType", data.get("mime_type", "")) else ".jpg"
            return _save(raw, "gemini-" + hashlib.md5(raw[:4096]).hexdigest()[:12] + ext)
    raise RuntimeError("Gemini returned no image (the prompt may have been blocked)")


def _pollinations(prompt: str, ratio: str, rnd: random.Random) -> Path | None:
    w, h = (1080, 1350) if ratio == "4:5" else (1080, 1920)
    token = secret("POLLINATIONS_TOKEN", required=False)
    seed = rnd.randint(1, 10**6)
    url = (f"https://image.pollinations.ai/prompt/{urllib.parse.quote(prompt)}"
           f"?width={w}&height={h}&model=flux&nologo=true&seed={seed}")
    for attempt in range(3):
        r = requests.get(url, headers={"Authorization": f"Bearer {token}"} if token else {}, timeout=180)
        if r.ok and r.headers.get("content-type", "").startswith("image") and len(r.content) > 15000:
            return _save(r.content, f"ai-{seed}.jpg")
        time.sleep(60)
    return None


def _pexels(query: str, rnd: random.Random) -> Path | None:
    key = secret("PEXELS_API_KEY", required=False)
    if not key:
        return None
    r = requests.get("https://api.pexels.com/v1/search", headers={"Authorization": key}, timeout=30,
                     params={"query": query, "orientation": "portrait", "per_page": 30})
    r.raise_for_status()
    hits = r.json().get("photos", [])
    if not hits:
        return None
    ph = rnd.choice(hits)
    img = requests.get(ph["src"]["original"] + "?auto=compress&cs=tinysrgb&fit=crop&w=1080&h=1920", timeout=60)
    return _save(img.content, f"pexels-{ph['id']}.jpg") if img.ok else None


def fetch(idea: dict, fmt: str, rnd: random.Random, style: dict | None = None) -> tuple[Path | None, str]:
    """Returns (photo path relative to the project, source name)."""
    if idea.get("photo") == "results":          # before/after: only her real photos, never AI or stock
        return None, ""
    cfg = load_config().get("photos", {})
    ratio = "9:16" if fmt == "reel" else "4:5"
    key, prompt = prompt_for(idea, ratio, style)
    if idea.get("photo_note"):                       # her REDO note, e.g. "with flowers"
        prompt = prompt.replace(" No text,", f" Also: {idea['photo_note']}. No text,", 1)
    for src in cfg.get("sources", ["gemini", "ai"]):
        try:
            if src == "gemini":
                p = _gemini(prompt, ratio, cfg.get("gemini_model", "gemini-2.5-flash-image"))
            elif src == "ai":
                p = _pollinations(prompt, ratio, rnd)
            elif src == "pexels":
                p = _pexels(STOCK_QUERY.get(key, "spa waxing"), rnd)
            else:
                p = None
        except Exception as e:  # noqa: BLE001 - try the next source
            print(f"[photos] {src} failed: {e}")
            p = None
        if p:
            return p.relative_to(ROOT), src
    return None, ""
