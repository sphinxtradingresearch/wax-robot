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

SYSTEM = """You write Instagram content for {name}, a waxing studio in {city}, BC, Canada.
Voice: warm, calm, discreet, a little cheeky, never crude, never medical claims.
Canadian spelling. Short sentences. Speak as the owner ("I").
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
  "caption": "2-4 short, warm sentences. Then a blank line, then exactly: {cta}",
  "voiceover": "what she would say out loud over the reel, 25-45 words, first person"}}"""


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
                         fmt=fmt, cta=cta_text(cfg))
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


def hashtags(cfg: dict) -> str:
    h = cfg["hashtags"]
    picks = random.sample(h["pool"], k=max(0, min(len(h["pool"]), h["per_post"] - len(h["always"]))))
    return " ".join(h["always"] + picks)


CUSTOM = """She (the owner) asked for this post, in her own words:
\"\"\"{brief}\"\"\"
Keep every fact, date and offer exactly as she wrote it; add nothing she didn't say.
Write it as a {fmt}. Return the same JSON shape as below with "slides" holding exactly 1 short line."""


def write_words(idea: dict, fmt: str, cfg: dict) -> dict:
    idea = dict(idea)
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
    if idea.get("headline"):                       # her own headline always wins
        words["h1"], words["h2"] = idea["headline"][0], idea["headline"][1]
    if idea.get("kicker"):
        words["kicker"] = idea["kicker"]
    words["caption"] = words["caption"].strip() + "\n.\n" + hashtags(cfg)
    return words
