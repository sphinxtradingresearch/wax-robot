"""Writes the words for a post: on-screen hook, slide lines, caption, hashtags.

Uses the Google Gemini free tier when GEMINI_API_KEY is set; otherwise (or if the AI call
fails) it uses the idea bank's own wording, so a post is always produced at $0.
Note: Google may use free-tier prompts to improve its products - never put client names
or private details in config.yaml prompts.
"""
import json
import random

import requests

from .config import secret

SYSTEM = """You write Instagram content for {name}, a professional waxing studio in {city}, BC, Canada.
Voice: professional and polished first, warm and welcoming, discreet, with an occasional light touch of
humour - never crude, never medical claims. Canadian spelling. Clear, short sentences. Speak as the owner ("I").
Vary the wording: don't lean on the word "calm" - often say "experience" instead (e.g. "a comfortable,
professional experience"). Never start two captions the same way.
Never invent reviews, prices, discounts or results that are not given to you.
Never ask people to DM, message or comment - clients book themselves online with the link in the bio.
Keep every safety fact in the draft (medications, sun, timing) - you may reword, not remove."""

PROMPT = """Write a fresh, high-end Instagram post from this idea. Keep the same facts.

Idea: {hook}
Slides: {slides}
Caption idea: {caption}
Format: {fmt} (reel = short vertical video, carousel = swipeable slides)

The image text is elegant and minimal, like a luxury spa: an upright line then an italic line that completes it.
Example: "Warm wax." / "Calm hands."   or   "Your first wax," / "made easy."

Return JSON only:
{{"kicker": "2-4 words, small caps label, e.g. 'The art of smooth'",
  "h1": "2-4 words, upright line",
  "h2": "2-4 words, italic line that completes h1",
  "pairs": [["2-4 words", "2-4 words"], ["2-4 words", "2-4 words"]],
  "hook": "same idea as h1 + h2 as one sentence",
  "slides": ["max 12 words each", ...  same number of slides as given],
  "caption": "2-4 short, professional sentences in this style: {shape}. Don't open with any of these: {avoid}. {tag}Then a blank line, then exactly: {cta}",
  "voiceover": "what she says out loud over the reel, 25-45 words, first person, written the way people actually talk: contractions (I'll, you're), short sentences, a natural opener now and then (So, Honestly, Okay), commas where she'd breathe, no ad-speak, no hashtags or emoji. You may add ONE [chuckle] after a light joke, never more."}}"""


def cta_text(cfg: dict) -> str:
    """Instagram captions can't hold tappable links, so the caption points to the bio,
    where the Acuity booking link lives."""
    b = cfg["business"]
    return (f"\U0001F4C5 Book online anytime: tap the booking link in our bio\n"
            f"\U0001F4CD {b['city']}, BC")


def _lux(idea: dict) -> dict:
    from .ideas import LUX
    if idea.get("custom"):
        w = idea["brief"].split()
        h1, h2 = idea.get("headline") or (" ".join(w[:3]), " ".join(w[3:6]))
        return {"kicker": idea.get("kicker") or "The Wax Whisperer", "h1": h1, "h2": h2, "pairs": []}
    k, h1, h2, pairs = LUX.get(idea["id"], ("The Wax Whisperer", idea["hook"], "", []))
    return {"kicker": k, "h1": h1, "h2": h2, "pairs": [list(p) for p in pairs]}


def _fallback(idea: dict, cfg: dict) -> dict:
    caption = f"{idea['caption']}\n\n{cta_text(cfg)}"
    if idea["pillar"] in ("calm", "aftercare"):
        caption += "\n\nSend this to a friend who's nervous about waxing."
    return {
        **_lux(idea),
        "hook": idea["hook"],
        "slides": list(idea["slides"]),
        "caption": caption,
        "voiceover": idea["hook"] + ". " + ". ".join(idea["slides"]) + ".",
        "ai_text": False,
    }


def _gemini(idea: dict, fmt: str, cfg: dict) -> dict:
    key = secret("GEMINI_API_KEY", required=False)
    if not key or cfg["ai"]["provider"] != "gemini":
        raise RuntimeError("AI text off")
    url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
           f"{cfg['ai']['model']}:generateContent")
    text = PROMPT.format(hook=idea["hook"], slides=json.dumps(idea["slides"]), caption=idea["caption"],
                         fmt=fmt, cta=cta_text(cfg), shape=idea.get("_shape", "a warm, helpful note"),
                         avoid=json.dumps(idea.get("_avoid", [])),
                         tag=(f"End the sentences with her tagline, word for word: \"{cfg['business']['tagline']}\" "
                              if idea.get("_tagline") else ""))
    if idea.get("custom"):
        text = CUSTOM.format(brief=idea["brief"], fmt=fmt) + "\n\n" + text
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM.format(**cfg["business"])}]},
        "contents": [{"role": "user", "parts": [{"text": text}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.9},
    }
    r = requests.post(url, params={"key": key}, json=body, timeout=60)
    r.raise_for_status()
    text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    out = json.loads(text)
    if len(out.get("slides", [])) != len(idea["slides"]) or not out.get("caption") or not out.get("h1"):
        raise RuntimeError("AI answer had the wrong shape")
    if cta_text(cfg).split("\n")[0] not in out["caption"]:      # always carry the booking link
        out["caption"] = out["caption"].rstrip() + "\n\n" + cta_text(cfg)
    out["pairs"] = [list(p)[:2] for p in out.get("pairs", []) if len(p) >= 2][:2]
    out["ai_text"] = True
    return out


def revise(words: dict, instruction: str, cfg: dict) -> dict:
    """Rewrites the post's words as she asked (keeps the photo). Needs the AI; otherwise raises."""
    key = secret("GEMINI_API_KEY", required=False)
    if not key:
        raise RuntimeError("AI wording is off")
    keep = {k: words.get(k) for k in ("kicker", "h1", "h2", "pairs", "caption", "voiceover") if words.get(k) is not None}
    tags = ""
    if "\n.\n" in keep.get("caption", ""):
        keep["caption"], tags = keep["caption"].rsplit("\n.\n", 1)
    text = ("Here is an Instagram post as JSON. The owner asked for this change:\n"
            f"\"{instruction}\"\n\nMake ONLY that change. Keep everything else word for word, keep the same JSON keys, "
            f"keep this exact booking line in the caption: {cta_text(cfg).splitlines()[0]}\n"
            "Never invent prices, discounts or reviews. Return JSON only.\n\n" + json.dumps(keep, ensure_ascii=False))
    url = (f"https://generativelanguage.googleapis.com/v1beta/models/{cfg['ai']['model']}:generateContent")
    body = {"systemInstruction": {"parts": [{"text": SYSTEM.format(**cfg["business"])}]},
            "contents": [{"role": "user", "parts": [{"text": text}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.4}}
    r = requests.post(url, params={"key": key}, json=body, timeout=60)
    r.raise_for_status()
    out = json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
    out = {k: v for k, v in out.items() if k in keep and v}
    if "caption" in out:
        if cta_text(cfg).split("\n")[0] not in out["caption"]:
            out["caption"] = out["caption"].rstrip() + "\n\n" + cta_text(cfg)
        if tags:
            out["caption"] = out["caption"].rstrip() + "\n.\n" + tags
    return out


def hashtags(cfg: dict) -> str:
    h = cfg["hashtags"]
    picks = random.sample(h["pool"], k=max(0, min(len(h["pool"]), h["per_post"] - len(h["always"]))))
    return " ".join(h["always"] + picks)


CUSTOM = """She (the owner) asked for this post, in her own words:
\"\"\"{brief}\"\"\"
Keep every fact, date and offer exactly as she wrote it; add nothing she didn't say.
Write it as a {fmt}. Return the same JSON shape as below with "slides" holding exactly 1 short line."""


SHAPES = ["a quick professional tip", "a question to the reader, then the answer",
          "a short what-to-expect walkthrough", "a myth, then the fact", "two or three clear benefits",
          "a short welcoming note from the owner", "a seasonal or timely reminder", "a confident one-line promise, then detail"]


def write_words(idea: dict, fmt: str, cfg: dict, state: dict | None = None) -> dict:
    idea = dict(idea)
    rnd = random.Random()
    recent = [p.get("words", {}).get("caption", "") for p in (state or {}).get("posts", [])[-8:]]
    idea["_avoid"] = [c.split(".")[0][:40] for c in recent if c]
    idea["_shape"] = rnd.choice(SHAPES)
    tag = cfg["business"].get("tagline")
    idea["_tagline"] = bool(tag) and (idea.get("id") == "try-us" or rnd.random() < 0.3) and not idea.get("custom")
    if idea.get("layout") == "funny":            # the joke is used word for word
        tag_line = f"\n\n{tag}" if tag and rnd.random() < 0.5 else ""
        words = {"kicker": "", "h1": idea["joke"], "h2": "", "pairs": [], "hook": idea["joke"],
                 "slides": [idea["joke"]], "voiceover": idea["joke"], "ai_text": False,
                 "caption": f"{idea['joke']} \U0001F604\n\n{idea['caption']}{tag_line}\n\n{cta_text(cfg)}"}
        words["caption"] = words["caption"].strip() + "\n.\n" + hashtags(cfg)
        return words
    if idea.get("requires") == "reviews":
        review = random.choice(cfg["reviews"])
        idea["slides"] = [s.format(review=review["text"], reviewer=review["name"]) for s in idea["slides"]]
        words = _fallback(idea, cfg)   # never let the AI reword a real review
    else:
        try:
            words = _gemini(idea, fmt, cfg)
        except Exception as e:  # noqa: BLE001 - any failure falls back to the template
            words = _fallback(idea, cfg)
            words["ai_error"] = str(e)[:200]
    import re as _re
    for k in ("kicker", "h1", "h2", "hook"):        # no chat formatting like _italic_ or *bold* on pictures
        if isinstance(words.get(k), str):
            words[k] = _re.sub(r"(?<!\w)[*_`]+|[*_`]+(?!\w)", "", words[k]).strip()
    if idea.get("headline"):                       # her own headline always wins
        words["h1"], words["h2"] = idea["headline"][0], idea["headline"][1]
    if idea.get("kicker"):
        words["kicker"] = idea["kicker"]
    if idea["_tagline"] and tag and tag[:20] not in words["caption"]:
        first, _, rest = words["caption"].strip().partition("\n\n")
        words["caption"] = f"{first}\n\n{tag}\n\n{rest}" if rest else f"{first}\n\n{tag}"
    words["caption"] = words["caption"].strip() + "\n.\n" + hashtags(cfg)
    return words
