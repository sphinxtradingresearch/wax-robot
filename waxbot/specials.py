"""Her own post ideas and special days.

Two ways in:
1. specials.yaml - a calendar of dated posts (Valentine's, Mother's Day, gift-card season...).
2. An email to the robot whose subject starts with IDEA. The body is the idea in her words.
   Optional lines:  date: 2027-02-14   time: 10:00   format: reel   headline: Smooth for / Valentine's.
   Attach a photo to use it in the post. Without a date, the idea replaces the next regular post
   that isn't approved yet (or waits for the next free slot).
Every one of these posts always comes back to her for a YES, even in automatic mode.
"""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import yaml

from .config import ROOT

SPECIALS_FILE = ROOT / "specials.yaml"
SPECIAL_PHOTOS = ROOT / "photos" / "specials"


def custom_idea(key: str, brief: str, headline=None, scene=None, photo=None, kicker=None,
                layout=None, palette=None, caption=None) -> dict:
    """An idea in the same shape as the built-in ones, so the rest of the robot treats it the same."""
    if isinstance(headline, str):
        parts = [p.strip() for p in headline.split("/")]
        headline = (parts + [""])[:2]
    return {
        "id": key, "pillar": "offer", "custom": True, "brief": brief.strip(),
        "hook": brief.strip(), "slides": [brief.strip()], "caption": (caption or brief).strip(),
        "headline": headline, "scene": scene, "photo_path": photo, "kicker": kicker,
        "photo": None, "layout": layout or "luxe", "palette": palette,
    }


def load_calendar() -> list[dict]:
    if not SPECIALS_FILE.exists():
        return []
    data = yaml.safe_load(SPECIALS_FILE.read_text(encoding="utf-8")) or []
    out = []
    for i, s in enumerate(data):
        if not s or not s.get("date") or s.get("enabled") is False:
            continue
        d = s["date"] if isinstance(s["date"], date) else date.fromisoformat(str(s["date"]))
        key = f"special-{d:%Y%m%d}-{i}"
        out.append({"key": key, "date": d.isoformat(), "time": str(s.get("time") or ""),
                    "format": s.get("format", "image"),
                    "idea": custom_idea(key, s["idea"], s.get("headline"), s.get("photo_scene"),
                                        s.get("photo"), s.get("kicker"))})
    return out


def holiday_specials(cfg, start, end) -> list[dict]:
    from .holidays import upcoming
    hc = cfg.get("holidays", {}) or {}
    if hc.get("enabled", True) is False:
        return []
    out = []
    for h in upcoming(start, end, hc.get("skip", [])):
        brief = (f"A short, warm {h['greeting']} greeting from the studio to clients and followers. "
                 f"No offers, no prices.")
        out.append({"key": h["key"], "date": h["date"], "time": "", "format": "image",
                    "idea": custom_idea(h["key"], brief, [h["greeting"], h["sub"]], h["scene"],
                                        layout="greeting", palette=h["palette"],
                                        caption=f"{h['greeting']} from all of us at {cfg['business']['name']}! "
                                                f"{h['sub']}.")})
    return out


def when(spec: dict, cfg: dict, slot_times_that_day: list[str]) -> datetime:
    tz = ZoneInfo(cfg["timezone"])
    hhmm = spec.get("time") or (slot_times_that_day[0] if slot_times_that_day else "10:00")
    hh, mm = map(int, hhmm.split(":"))
    d = date.fromisoformat(spec["date"])
    return datetime(d.year, d.month, d.day, hh, mm, tzinfo=tz)


def due(state: dict, cfg: dict, now: datetime) -> list[dict]:
    """Dated specials (calendar + emailed) whose day is within the planning window and not made yet."""
    done = set(state.setdefault("specials_done", []))
    horizon = (now + timedelta(days=cfg["schedule"]["days_ahead"])).date()
    items = load_calendar() + state.setdefault("dated_ideas", []) + holiday_specials(cfg, now.date(), horizon)
    return [s for s in items if s["key"] not in done and now.date() <= date.fromisoformat(s["date"]) <= horizon]


def parse_idea_email(text: str, attachments: list[tuple[str, bytes]], stamp: str) -> dict:
    """Turns her IDEA email into a special (dated) or a queued idea."""
    fields, lines = {}, []
    for raw in text.splitlines():
        line = raw.strip()
        low = line.lower()
        if low.startswith(("cheers", "thanks", "thank you", "--", "sent from my")) and lines:
            break
        for k in ("date", "time", "format", "headline", "photo", "ai", "style", "joke", "caption"):
            if low.startswith(k + ":"):
                fields[k] = line.split(":", 1)[1].strip()
                break
        else:
            if line:
                lines.append(line)
    key = f"idea-{stamp}"
    photo = None
    for name, data in attachments:
        if name.lower().endswith((".jpg", ".jpeg", ".png", ".heic", ".webp")):
            SPECIAL_PHOTOS.mkdir(parents=True, exist_ok=True)
            p = SPECIAL_PHOTOS / f"{key}{'.jpg' if name.lower().endswith(('.jpg', '.jpeg')) else name[name.rfind('.'):]}"
            p.write_bytes(data)
            photo = str(p.relative_to(ROOT))
            break
    clip = None
    for name, data in attachments:
        if name.lower().endswith((".mp4", ".mov", ".m4v")):
            folder = ROOT / "clips" / "specials"
            folder.mkdir(parents=True, exist_ok=True)
            p = folder / f"{key}{name[name.rfind('.'):].lower()}"
            p.write_bytes(data)
            clip = str(p.relative_to(ROOT))
            break
    idea = custom_idea(key, " ".join(lines) or "A post for The Wax Whisperer", fields.get("headline"), None, photo)
    idea["clip_path"] = clip
    idea["ai_video"] = fields.get("ai", "").lower().startswith("y")
    brief = " ".join(lines)
    if fields.get("style", "").lower().startswith(("fun", "cartoon", "joke")) or fields.get("joke"):
        # her funny-post look: a cartoon of what she described, the joke in the black box
        joke = fields.get("joke") or fields.get("headline") or (brief.split(". ")[0] if brief else "")
        idea.update(layout="funny", joke=joke.strip(), scene=brief or joke, photo=None,
                    caption=fields.get("caption") or "Send this to someone who needs a laugh today.")
        idea["funny_custom"] = True
    fmt = fields.get("format", "").lower() or ("reel" if clip else "")
    out = {"key": key, "idea": idea,
           "format": ("reel" if fmt.startswith(("reel", "video")) else "image") if fmt else None}
    if fields.get("date"):
        try:
            out["date"] = date.fromisoformat(fields["date"]).isoformat()
        except ValueError:
            try:
                out["date"] = datetime.strptime(fields["date"], "%b %d %Y").date().isoformat()
            except ValueError:
                pass
        out["time"] = fields.get("time", "")
    return out
