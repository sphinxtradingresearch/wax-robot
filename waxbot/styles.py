"""Variety: every post gets a colour palette and a kind of scene, rotated so that posts in a
row never look alike. Fonts and layout stay the same; only the photo mood and the wash/text
colours change.

Scene kinds (rotated):  treatment - someone being waxed (legs, arms, brows, underarms, back)
                        spa       - spa ambiance (room, candles, stones, robe and tea)
                        glow      - the result: smooth skin, someone relaxed and glowing
                        still     - colourful still life (wax, flowers, botanicals)
"""
import random

# wash = colour of the soft wash behind the text; ink/muted/gold = text colours; frame = hairline frame
PALETTES = {
    "cream": dict(mood="warm cream, beige and honey tones", wash=(246, 238, 230), ink=(58, 42, 34),
                  muted=(154, 117, 82), gold=(184, 135, 92), dark=False),
    "blush": dict(mood="soft blush pink, dusty rose and warm ivory, a few pale pink peonies",
                  wash=(248, 232, 230), ink=(78, 40, 48), muted=(170, 104, 110), gold=(196, 136, 128), dark=False),
    "sage": dict(mood="calming sage green, eucalyptus sprigs and warm white linen",
                 wash=(234, 238, 228), ink=(38, 54, 42), muted=(104, 128, 100), gold=(150, 140, 96), dark=False),
    "champagne": dict(mood="champagne gold, ivory and a soft amber glow, a touch of gold shimmer",
                      wash=(246, 238, 222), ink=(66, 48, 28), muted=(162, 128, 72), gold=(192, 150, 82), dark=False),
    "lavender": dict(mood="soft lavender, lilac and pale dove grey, a few sprigs of dried lavender",
                     wash=(238, 234, 244), ink=(52, 42, 70), muted=(124, 108, 152), gold=(160, 136, 172), dark=False),
    "terracotta": dict(mood="warm terracotta, sand and clay tones with dried pampas grass",
                       wash=(244, 230, 218), ink=(84, 44, 30), muted=(176, 110, 78), gold=(190, 120, 80), dark=False),
    "noir": dict(mood="dramatic black and white photograph, monochrome, glossy wet black spa stones, water droplets, "
                      "candlelight and a single leaf, high contrast, elegant", wash=(18, 18, 18), ink=(250, 250, 250),
                 muted=(205, 205, 205), gold=(235, 235, 235), dark=True, mono=True, weight=0.6),
    "hotpink": dict(mood="bold hot pink and fuchsia accents: magenta flowers, a hot pink towel and glossy pink wax, "
                         "on a clean white background, fun and confident",
                    wash=(253, 232, 242), ink=(84, 14, 52), muted=(214, 36, 120), gold=(230, 52, 140), dark=False,
                    weight=0.5),
    "mocha": dict(mood="deep mocha and espresso browns lit by warm candlelight, moody and luxurious",
                  wash=(44, 32, 26), ink=(248, 238, 226), muted=(214, 184, 146), gold=(204, 162, 110), dark=True),
}

SCENES = {
    # ---- treatment: someone being waxed
    "leg": ("treatment", "Close-up of an esthetician's hand in a black nitrile glove gliding a wooden spatula of "
            "warm, glossy wax across a woman's smooth lower leg as she rests on a treatment bed with crisp linen "
            "and a folded waffle towel."),
    "arm": ("treatment", "Close-up of an esthetician's gloved hand spreading a thin layer of warm wax with a "
            "wooden spatula along a woman's forearm resting on soft linen."),
    "brows": ("treatment", "A woman lying relaxed on a treatment bed with her eyes closed while an esthetician's "
              "gloved hand applies a little warm wax with a slim wooden applicator just above her eyebrow."),
    "underarm": ("treatment", "A woman relaxing on a treatment bed with one arm resting above her head, an "
                 "esthetician's gloved hand gently smoothing warm wax onto her underarm, tasteful and modest."),
    "back": ("treatment", "A relaxed man lying face down on a spa treatment bed covered with linen, an "
             "esthetician's gloved hand smoothing warm wax across his upper back."),
    # ---- spa ambiance
    "room": ("spa", "An inviting, spotless waxing studio: a treatment bed with crisp linen and a folded waffle "
             "towel, sheer curtains, a small plant and a shelf with neat wax pots and a candle."),
    "candles": ("spa", "A spa still life of glowing candles of different heights, neatly rolled towels and "
                "a small vase of fresh flowers on a stone ledge."),
    "stones": ("spa", "Smooth spa stones stacked beside a single orchid stem, rolled towels and a lit candle "
               "on a wooden tray."),
    "robe": ("spa", "A soft plush robe and slippers on a chair beside a cup of herbal tea and a candle in a "
             "serene spa lounge."),
    # ---- the result
    "smooth": ("glow", "A woman's smooth, glowing legs stretched out on soft linen, one hand resting on her knee."),
    "relax": ("glow", "A woman wrapped in a soft robe relaxing in a spa chair, eyes closed, a gentle smile, "
              "glowing skin, shot from the side."),
    "lotion": ("glow", "A woman's hands smoothing a light, fragrance-free moisturizer onto her smooth lower leg, "
               "linen and a folded towel nearby."),
    "shoulder": ("glow", "Close-up of a woman's smooth, glowing bare shoulder and arm, a towel wrapped around her, "
                 "soft and elegant."),
    # ---- colourful still life
    "pot": ("still", "A professional wax warmer with a wooden spatula lifting a glossy ribbon of melted wax, "
            "surrounded by fresh flowers and folded towels."),
    "honey": ("still", "Macro photo of a glossy ribbon of warm wax flowing from a wooden spatula, catching "
              "the light, with flower petals softly blurred behind."),
    "beads": ("still", "Hard wax beads in a small ceramic bowl beside fresh petals, a wooden spatula and a "
              "folded linen cloth, styled like a beauty magazine flat lay."),
    "gift": ("still", "An elegant gift card with a thin satin ribbon on a linen tray beside fresh flowers "
             "and a lit candle."),
}

ORDER = ["treatment", "spa", "glow", "still"]

# Her ideas that mention a season get a look that fits it (instead of the normal rotation)
SEASONS = [
    (r"christmas|xmas|holiday|festive|santa|december|mistletoe|new year",
     ("champagne", "cream", "mocha"),
     "A cozy, festive holiday spa scene: a warm crackling fireplace, twinkling fairy lights, fresh pine "
     "branches, a mug of hot spiced cider, soft knit blanket and candles. Warm, inviting and celebratory."),
    (r"valentine|galentine|romantic|love",
     ("blush", "hotpink"),
     "A romantic spa still life with red roses, rose petals, a lit candle and a soft folded towel."),
    (r"summer|beach|vacation|holiday trip|bikini|sunny",
     ("champagne", "terracotta", "sage"),
     "A bright summer scene: a sun hat, sunglasses, a beach towel and smooth legs in warm sunshine."),
    (r"halloween|pumpkin|spooky|autumn|fall|thanksgiving",
     ("terracotta", "mocha"),
     "A warm autumn spa still life with small pumpkins, maple leaves, candles and cozy towels."),
    (r"spring|easter|bloom",
     ("lavender", "sage", "blush"),
     "A fresh spring spa still life with tulips, pastel flowers and soft folded towels."),
]


def season_for(idea: dict):
    import re
    text = " ".join(str(idea.get(k, "")) for k in ("brief", "hook", "caption", "headline")).lower()
    for pattern, palettes, scene in SEASONS:
        if re.search(rf"\b({pattern})", text):
            return palettes, scene
    return None

PREFERRED = {   # the scene that best fits an idea, used when it is that idea's turn for that kind
    "first-wax-5-steps": "pot", "does-brazilian-hurt": "leg", "myth-thicker": "smooth", "minute-by-minute": "room",
    "wax-vs-shave-vs-laser": "smooth", "guys-welcome": "back", "meds-check": "lotion", "room-tour": "room",
    "first-48-hours": "lotion", "ingrown-fixes": "lotion", "dont-do-this": "robe", "how-often": "arm",
    "hi-im": "room", "why-i-started": "pot", "client-love": "candles", "openings": "room",
    "refer-friend": "relax", "gift-cards": "gift", "wedding-timeline": "shoulder", "smooth-legs": "leg",
    "brow-before-after": "brows", "brow-timelapse": "brows", "try-us": "relax",
}
FORCED = {"guys-welcome": "back", "gift-cards": "gift", "room-tour": "room"}   # these always use their scene


def pick(state: dict, idea: dict, rnd: random.Random) -> dict:
    """Chooses the palette and scene for the next post and remembers them."""
    hist = state.setdefault("style_hist", [])
    if idea.get("layout") == "funny":
        return {"palette": "cream", "scene": "cartoon"}
    if idea.get("layout") == "greeting":
        return {"palette": idea.get("palette", "cream"), "scene": "holiday"}
    season = season_for(idea) if idea.get("custom") else None
    if season and not idea.get("scene"):
        idea["scene"] = season[1]                        # her idea's photo matches the season
        pal = rnd.choice(season[0])
        hist.append({"palette": pal, "scene": "holiday"})
        del hist[:-30]
        return {"palette": pal, "scene": "holiday"}
    recent_pal = [h["palette"] for h in hist[-3:]]
    recent_scene = [h["scene"] for h in hist[-8:]]
    options = [p for p in PALETTES if p not in recent_pal] or list(PALETTES)
    pal = rnd.choices(options, weights=[PALETTES[p].get("weight", 1.0) for p in options])[0]
    if hist and hist[-1]["palette"] not in ("mocha", "noir") and rnd.random() < 0.08:
        pal = "mocha"                                    # a moody dark one now and then
    iid = idea.get("id", "")
    if iid in FORCED:
        scene = FORCED[iid]
    else:
        last_kind = SCENES.get(hist[-1]["scene"], ("spa",))[0] if hist else ORDER[-1]
        kind = ORDER[(ORDER.index(last_kind) + 1) % len(ORDER)]
        pref = PREFERRED.get(iid)
        special = ("gift", "back")                     # only for their own ideas (gift cards, guys welcome)
        options = [k for k, (c, _) in SCENES.items() if c == kind and k not in special and k not in recent_scene]
        if pref and SCENES.get(pref, ("",))[0] == kind:
            scene = pref
        else:
            scene = rnd.choice(options or [k for k, (c, _) in SCENES.items() if c == kind and k not in special])
    hist.append({"palette": pal, "scene": scene})
    del hist[:-30]
    return {"palette": pal, "scene": scene}
