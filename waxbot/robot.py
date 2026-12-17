"""The robot's hourly routine:
1. read her taps/commands from Telegram
2. make posts for the next 7 days of slots and send each one to her phone
3. publish anything that is due (approved, or automatic once she chooses AUTO)
4. once a week, read each post's reach and learn her best posting times
"""
import os
import random
import re
import shutil
import statistics
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from . import captions, channel, graphics, instagram, luxe, photosource, reels, specials, state as st, styles, voice
from .config import ROOT, load_config
from .ideas import IDEAS, pick_idea

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
QUEUE = ROOT / "queue"          # previews (not stored in the repository)
SITE = ROOT / "site"            # files published on GitHub Pages for Instagram to fetch
TMP = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "waxbot"
_CH = None


def ch():
    """The approval channel (email or Telegram, from config.yaml)."""
    global _CH
    if _CH is None:
        _CH = channel.get()
    return _CH


# ---------------------------------------------------------------- helpers
def now_local(cfg) -> datetime:
    return datetime.now(ZoneInfo(cfg["timezone"]))


def nice_time(iso: str) -> str:
    dt = datetime.fromisoformat(iso)
    return dt.strftime("%a %b %-d, %-I:%M %p")


def slot_time(cfg, state, idx: int) -> str:
    return state["slot_overrides"].get(str(idx), cfg["schedule"]["slots"][idx]["time"])


def upcoming_slots(cfg, state, now: datetime):
    tz = ZoneInfo(cfg["timezone"])
    for d in range(cfg["schedule"]["days_ahead"] + 1):
        day = (now + timedelta(days=d)).date()
        for idx, slot in enumerate(cfg["schedule"]["slots"]):
            if DAYS[day.weekday()] != slot["day"].lower()[:3]:
                continue
            hh, mm = map(int, slot_time(cfg, state, idx).split(":"))
            dt = datetime(day.year, day.month, day.day, hh, mm, tzinfo=tz)
            if dt > now:
                yield idx, dt, slot["format"]


def recently_used_media(state) -> list[str]:
    names = []
    for p in state["posts"][-12:]:
        m = p.get("media", {})
        names += [Path(x).name for x in m.get("photos", [])]
        if m.get("clip"):
            names.append(Path(m["clip"]).name)
    return names


def media_base_url() -> str:
    base = os.environ.get("MEDIA_BASE_URL")
    if base:
        return base.rstrip("/") + "/"
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not repo:
        raise RuntimeError("Set MEDIA_BASE_URL (or run inside GitHub Actions)")
    owner, name = repo.split("/", 1)
    return f"https://{owner.lower()}.github.io/{name}/"


# ---------------------------------------------------------------- making posts
def render_carousel(post, cfg) -> list[str]:
    folder = QUEUE / post["id"]
    folder.mkdir(parents=True, exist_ok=True)
    words, photos = post["words"], [ROOT / p for p in post["media"]["photos"]]
    files = [graphics.render("cover", words["hook"], cfg, folder / "01.jpg",
                             photo=photos[0] if photos else None, seed=post["seed"])]
    n = len(words["slides"])
    for i, line in enumerate(words["slides"], start=1):
        files.append(graphics.render("slide", line, cfg, folder / f"{i + 1:02d}.jpg",
                                     photo=photos[i] if len(photos) > i else None,
                                     step=(i, n), seed=post["seed"] + i))
    files.append(graphics.render("cta", cfg["business"]["booking_cta"], cfg,
                                 folder / f"{len(files) + 1:02d}.jpg",
                                 photo=photos[-1] if photos else None, seed=post["seed"] + 99))
    return [str(f.relative_to(ROOT)) for f in files]


def render_reel(post, cfg) -> tuple[Path, bool]:
    """Builds the Reel video (also rebuilt identically at posting time; videos are not stored)."""
    work = TMP / post["id"]
    shutil.rmtree(work, ignore_errors=True)
    idea = post.get("custom_idea") or next(i for i in IDEAS if i["id"] == post["idea_id"])
    vfile, ai_voice = voice.voice_for(post, idea, post["words"], cfg, work)
    m = post["media"]
    if post.get("style") == "luxe":
        bg = ROOT / (m.get("clip") or m.get("photo") or "")
        music = ROOT / m["music"] if m.get("music") and (ROOT / m["music"]).exists() else None
        out = luxe.build_reel(bg if bg.is_file() else None, post["words"], cfg, work, work / f"{post['id']}.mp4",
                              music=music, voice=vfile, seed=post["seed"])
        return out, ai_voice
    return reels.build_reel(post, cfg, work, vfile), ai_voice


def render_image(post, cfg) -> list[str]:
    out = QUEUE / post["id"] / "01.jpg"
    p = post["media"].get("photo")
    luxe.compose_image(ROOT / p if p else None, post["words"], cfg, out)
    return [str(out.relative_to(ROOT))]


def choose_luxe_media(idea, fmt, state, rnd) -> dict:
    """Her own photo/clip first, then a generated photo (Gemini, then free fallbacks), plus music."""
    recent = recently_used_media(state)
    style = styles.pick(state, idea, rnd)
    media = {"photo": None, "clip": None, "music": None, "source": "design", "style": style,
             "palette": style["palette"]}
    tracks = sorted(p for p in (ROOT / "music").glob("*") if p.suffix.lower() in reels.AUDIO_EXT)
    if fmt == "reel" and idea.get("clip_path") and (ROOT / idea["clip_path"]).exists():  # her video for this idea
        media.update(clip=idea["clip_path"], source="own", photos=[], ai_images=False,
                     ai_video=bool(idea.get("ai_video")), clip_has_voice=reels._has_audio(ROOT / idea["clip_path"]),
                     music=str(rnd.choice(tracks).relative_to(ROOT)) if tracks else None)
        return media
    if idea.get("photo_path") and (ROOT / idea["photo_path"]).exists():      # her own photo for this idea
        media.update(photo=idea["photo_path"], source="own", ai_images=False, photos=[idea["photo_path"]])
        tracks = sorted(p for p in (ROOT / "music").glob("*") if p.suffix.lower() in reels.AUDIO_EXT)
        media["music"] = str(rnd.choice(tracks).relative_to(ROOT)) if tracks else None
        return media
    clips = []
    if fmt == "reel":
        pool = reels.list_clips(idea.get("clip"))
        if idea["pillar"] in ("meet", "calm", "offer", "aftercare"):
            pool += reels.list_clips("ai")                # AI videos of her (clips/ai/)
        clips = [c for c in pool if c.name not in recent]
    own = graphics.choose_photos(idea.get("photo"), 1, recent)
    if clips:
        pick = rnd.choice(clips)
        media.update(clip=str(pick.relative_to(ROOT)), source="own", ai_video=pick.parent.name == "ai",
                     clip_has_voice=reels._has_audio(pick))
    elif own and (own[0].name not in recent or idea.get("photo") == "results"):
        media.update(photo=str(own[0].relative_to(ROOT)), source="own")
    else:
        path, src = photosource.fetch(idea, fmt, rnd, media.get("style"))
        if path:
            media.update(photo=str(path), source=src)
        elif own:
            media.update(photo=str(own[0].relative_to(ROOT)), source="own")
    tracks = sorted(p for p in (ROOT / "music").glob("*") if p.suffix.lower() in reels.AUDIO_EXT)
    if tracks:
        media["music"] = str(rnd.choice(tracks).relative_to(ROOT))
    media["ai_images"] = media["source"] in ("gemini", "ai")
    media["photos"] = [media["photo"]] if media["photo"] else []
    return media


def make_post(cfg, state, idx: int, dt: datetime, fmt: str, avoid: set[str] = frozenset(),
              idea_override: dict | None = None, send_now: bool = False) -> dict:
    idea = idea_override or pick_idea(state, cfg, fmt)
    if not idea_override and idea["id"] in avoid:        # "remake" asked for something different
        state["used_ideas"].append(idea["id"])
        idea = pick_idea(state, cfg, fmt)
    words = captions.write_words(idea, fmt, cfg, state)
    seed = random.randint(1, 10**6)
    n_scenes = len(words["slides"]) + 2
    post = {
        "id": f"{dt:%Y%m%d-%H%M}-{idea['id']}",
        "slot_index": idx, "slot_time": dt.isoformat(), "slot_hhmm": f"{dt:%H:%M}",
        "format": fmt, "idea_id": idea["id"], "pillar": idea["pillar"],
        "words": words, "seed": seed, "status": "new", "errors": 0,
        "style": "luxe" if fmt in ("image", "reel") else "classic",
        "media": (choose_luxe_media(idea, fmt, state, random.Random(seed)) if fmt in ("image", "reel")
                  else reels.pick_media(idea, n_scenes, recently_used_media(state), random.Random(seed))),
        "created": datetime.now(ZoneInfo(cfg["timezone"])).isoformat(),
    }
    post["words"]["palette"] = post["media"].get("palette", "cream")
    post["words"]["layout"] = idea.get("layout", "luxe")
    if fmt == "reel" and str(cfg["reels"].get("voiceover", "off")).lower() in ("clone", "elevenlabs") \
            and not post["media"].get("clip_has_voice") and voice.clone_available() \
            and random.Random(seed).random() < float(cfg["reels"].get("voiceover_share", 0.5)):
        post["voice"] = "clone"
    if idea.get("custom"):
        post["custom_idea"] = idea
        post["id"] = f"{dt:%Y%m%d-%H%M}-{idea['id']}-{seed % 1000}"
    else:
        state["used_ideas"].append(idea["id"])
    state["posts"].append(post)

    preview, is_video = render_preview(post, cfg)
    auto = st.auto_mode(state, cfg) and not idea.get("custom")     # her ideas always need a YES
    post["status"] = "scheduled" if auto else "pending"
    if batch_size(cfg) > 1 and not idea.get("custom") and not send_now:
        post["unsent"] = True                     # goes out in the next batch email
        return post
    head, body, actions = describe(post, state, cfg)
    ch().send_post(post["id"], preview, is_video, head, body, actions)
    return post


def batch_size(cfg) -> int:
    return int(cfg["approval"].get("batch_size", 1) or 1)


def render_preview(post, cfg) -> tuple[list[Path], bool]:
    if post["format"] == "carousel":
        post["files"] = render_carousel(post, cfg)
        return [ROOT / f for f in post["files"]], False
    if post["format"] == "image":
        post["files"] = render_image(post, cfg)
        return [ROOT / f for f in post["files"]], False
    video, ai_voice = render_reel(post, cfg)
    post["ai_likeness"] = ai_voice
    return [video], True


def describe(post, state, cfg) -> tuple[str, str, list[str]]:
    fmt, words, idea = post["format"], post["words"], post.get("custom_idea") or {}
    auto = post["status"] == "scheduled"
    head = f"{'Scheduled' if auto else 'Needs your OK'}: {nice_time(post['slot_time'])} ({fmt})"
    if idea.get("custom"):
        kind = "Special post" if idea["id"].startswith("special") else "Your idea"
        head = f"{kind}, ready for your OK: {nice_time(post['slot_time'])} ({fmt})"
    note = "" if words.get("ai_text") else "\n(written from the built-in template)"
    src = post["media"].get("source")
    if src in ("gemini", "ai"):
        note += "\n(AI photo - Instagram will show its 'AI info' label)"
    if post["media"].get("ai_video"):
        note += "\n(AI video of you - Instagram will show its 'AI info' label)"
    if post.get("voice") == "clone":
        note += "\n(Voiceover in your AI-cloned voice - Instagram will show its 'AI info' label)"
    elif src == "design":
        note += f"\nNo photo available - add some to photos/{idea.get('photo') or 'studio'}."
    actions = ["s", "r"] if auto else ["a", "s", "r"]
    return head, f"CAPTION:\n{words['caption']}{note}", actions


def send_batch(cfg, state, now, force=False):
    """Sends every post that is waiting to be shown to her in ONE email."""
    waiting = sorted((p for p in state["posts"] if p.get("unsent") and p["status"] in ("pending", "scheduled")),
                     key=lambda p: p["slot_time"])
    if not waiting:
        return
    soonest = datetime.fromisoformat(waiting[0]["slot_time"])
    if not force and len(waiting) < batch_size(cfg) and soonest - now > timedelta(hours=48):
        return
    items = []
    for p in waiting:
        files, is_video = render_preview(p, cfg)
        head, body, actions = describe(p, state, cfg)
        items.append({"post_id": p["id"], "files": files, "is_video": is_video, "head": head, "body": body,
                      "actions": actions, "when": nice_time(p["slot_time"]), "format": p["format"]})
    bid = f"batch-{now:%Y%m%d%H%M}"
    ch().send_batch(bid, items)
    state.setdefault("batches", {})[bid] = [p["id"] for p in waiting]
    for p in waiting:
        p.pop("unsent", None)
        p["batch"] = bid


def ensure_queue(cfg, state, now):
    # 1) dated specials (calendar + emailed ideas with a date) take over that day's time slot
    for spec in specials.due(state, cfg, now):
        day = spec["date"]
        slots = [dt for _, dt, _ in upcoming_slots(cfg, state, now - timedelta(days=1)) if dt.date().isoformat() == day]
        dt = specials.when(spec, cfg, [f"{d:%H:%M}" for d in slots])
        if dt <= now:
            state["specials_done"].append(spec["key"])
            continue
        for p in state["posts"]:                       # the regular post at that time steps aside
            if p["slot_time"] == dt.isoformat() and p["status"] in ("pending", "approved", "scheduled") \
                    and not p.get("custom_idea"):
                p["status"] = "replaced"
        make_post(cfg, state, -1, dt, spec.get("format") or "image", idea_override=spec["idea"])
        state["specials_done"].append(spec["key"])

    # 2) regular slots (her queued ideas first)
    taken = {p["slot_time"] for p in state["posts"] if p["status"] not in ("skipped", "replaced")}
    skipped = {p["slot_time"] for p in state["posts"] if p["status"] == "skipped"}
    for idx, dt, fmt in upcoming_slots(cfg, state, now):
        iso = dt.isoformat()
        if iso in taken or iso in skipped:
            continue
        try:
            queued = state.setdefault("idea_queue", [])
            if queued:
                item = queued.pop(0)
                make_post(cfg, state, idx, dt, item.get("format") or fmt, idea_override=item["idea"])
            else:
                make_post(cfg, state, idx, dt, fmt)
        except Exception as e:  # noqa: BLE001
            ch().alert(f"Could not make the post for {nice_time(iso)}", str(e)[:800])
            raise


def take_idea(cfg, state, now, ev):
    """She emailed an IDEA: make it now in the next slot that isn't approved yet, or keep it for later."""
    stamp = now.strftime("%Y%m%d%H%M%S")
    item = specials.parse_idea_email(ev.get("text", ""), ev.get("attachments", []), stamp)
    if item.get("date"):
        state.setdefault("dated_ideas", []).append(item)
        ch().send_text(f"Got your idea for {item['date']}. I'll make it about a week before and send it "
                       f"to you for a YES.\n\n\"{item['idea']['brief'][:200]}\"")
        return
    lead = timedelta(hours=float(cfg["approval"].get("idea_lead_hours", 6)))
    busy = {p["slot_time"] for p in state["posts"] if p.get("custom_idea")
            and p["status"] in ("pending", "approved", "scheduled", "staged")}
    for idx, dt, fmt in upcoming_slots(cfg, state, now + lead):
        if dt.isoformat() in busy:
            continue                                   # another of her ideas is already there
        moved = []
        for p in list(state["posts"]):
            if p["slot_time"] == dt.isoformat() and p["status"] in ("pending", "approved", "scheduled") \
                    and not p.get("custom_idea"):
                _bump(state, p, moved)
        make_post(cfg, state, idx, dt, item.get("format") or fmt, idea_override=item["idea"], send_now=True)
        if moved:
            ch().send_text("Your idea takes the next spot. To make room:\n"
                           + "\n".join(f"  the post for {a} moved to {b}" for a, b in reversed(moved)))
        return
    state.setdefault("idea_queue", []).append(item)
    ch().send_text("Got your idea - I'll use it for the next open slot and send it to you for a YES.")


def _bump(state, post, moved):
    """Moves a post one week later, pushing along any post already in that spot."""
    old = datetime.fromisoformat(post["slot_time"])
    new = (old + timedelta(days=7)).isoformat()
    for other in list(state["posts"]):
        if other is not post and other["slot_time"] == new \
                and other["status"] in ("pending", "approved", "scheduled") and not other.get("custom_idea"):
            _bump(state, other, moved)
    post["slot_time"] = new
    if not post.get("unsent"):
        moved.append((nice_time(old.isoformat()), nice_time(new)))


# ---------------------------------------------------------------- her taps
def _record(state, post, action, now):
    if post.get("_counted"):
        return
    post["_counted"] = True
    state.setdefault("decisions", []).append({"post": post["id"], "action": action, "at": now.isoformat()})


def _from_her(ev, cfg) -> bool:
    her = {a.lower() for a in cfg["approval"].get("approver_emails", [])}
    return (ev.get("from") or "").lower() in her


def check_mode_gate(cfg, state, now):
    """After 50+ answered posts at 90%+ YES, ask her: fully automatic, or keep approving (check in again later)."""
    if st.auto_mode(state, cfg) and not state.get("auto_by_her"):
        state["mode"] = "approval"                     # automatic was never her choice: undo it
        for p in state["posts"]:
            if p["status"] == "scheduled":
                p["status"] = "pending"
        ch().alert("Automatic mode was switched on without her - switched back to approval",
                   "Every post again waits for her OK.", info=True)
    if st.auto_mode(state, cfg) or state.get("mode_question_open"):
        return
    nxt = state.get("next_checkin")
    if nxt and now < datetime.fromisoformat(nxt):
        return
    n, rate = st.approval_stats(state, cfg)
    need, min_rate = cfg["approval"].get("auto_after_posts", 50), cfg["approval"].get("auto_min_rate", 0.9)
    if n < need or rate < min_rate:
        return
    days = cfg["approval"].get("default_checkin_days", 30)
    ch().send_text(
        f"Great news - you've approved {rate:.0%} of the last {n} posts, so the robot has reached a "
        f"{int(min_rate * 100)}% approval rating.\n\n"
        "Do you want it to post fully automatically from now on, or keep final approval?\n\n"
        "AUTO - post automatically (you still get every post by email first and can tap NOT APPROVED or REDO)\n"
        f"KEEP {days} - keep approving every post; I'll ask again in {days} days (reply KEEP 60 etc. for a different number)\n\n"
        "You can switch any time: email MANUAL to go back to approving, or AUTO to go automatic.",
        subject="[WW mode] 90% approval reached - fully automatic or keep approving?",
        buttons=[("AUTO", "#2e7d4f"), (f"KEEP {days}", "#8a6a45")])
    state["mode_question_open"] = True


def set_mode(cfg, state, now, answer):
    words = answer.lower().split()
    c = ch()
    if words and words[0] in ("auto", "automatic", "yes"):
        state.update(mode="auto", mode_question_open=False, next_checkin=None, auto_by_her=True)
        for p in state["posts"]:
            if p["status"] == "pending" and not p.get("custom_idea"):
                p["status"] = "scheduled"
        c.send_text("Fully automatic is on. You'll still get every post by email ahead of time and can tap "
                    "NOT APPROVED or REDO. Your own ideas and special-day posts still wait for your YES. "
                    "Email MANUAL any time to go back to approving every post.")
    elif words and words[0] in ("keep", "manual", "no"):
        days = next((int(w) for w in words if w.isdigit()), cfg["approval"].get("default_checkin_days", 30))
        state.update(mode="approval", mode_question_open=False, auto_by_her=False,
                     next_checkin=(now + timedelta(days=days)).isoformat())
        for p in state["posts"]:
            if p["status"] == "scheduled":
                p["status"] = "pending"
        c.send_text(f"Got it - you'll keep final approval on every post. I'll check in again in {days} days.")


def handle_updates(cfg, state):
    c = ch()
    now = now_local(cfg)
    for ev in c.poll(state):
        if ev["kind"] == "mode":
            set_mode(cfg, state, now, ev["answer"])
            continue
        if ev["kind"] == "action" and ev["post_id"].startswith("batch-"):
            answer_batch(cfg, state, now, ev)
            continue
        if ev["kind"] == "action":
            post = st.find_post(state, ev["post_id"])
            if post and post["status"] == "replaced" and ev["action"] == "a":
                # she APPROVED an older version: that's the one she wants. Bring it back, retire the others.
                for other in state["posts"]:
                    if other is not post and other["slot_time"] == post["slot_time"] \
                            and other["status"] in ("pending", "scheduled"):
                        other["status"] = "replaced"
                post["status"] = "pending"
            while post and post["status"] == "replaced":          # REDO/NO on an older version:
                newer = [p for p in state["posts"] if p.get("revised_from") == post["id"]]
                if not newer:
                    break
                post = newer[-1]                                  # applies to the newest one
                ev["post_id"] = post["id"]
            if not post or post["status"] not in ("pending", "scheduled", "approved"):
                c.ack(ev, "Already handled")
                continue
            when = nice_time(post["slot_time"])
            needed_ok = post["status"] == "pending"
            if ev["action"] == "a":
                if not needed_ok:
                    c.ack(ev, "Already scheduled")
                    continue
                post["status"] = "approved"
                state["approved_count"] += 1
                _record(state, post, "a", now)
                n, rate = st.approval_stats(state, cfg)
                c.ack(ev, "Approved")
                if c.name == "email":
                    c.send_text(f"Approved: {when} is scheduled." + (f" (approval rate {rate:.0%} of {n})" if n >= 10 else ""))
            elif ev["action"] == "s":
                post["status"] = "skipped"
                if needed_ok:
                    _record(state, post, "s", now)
                c.ack(ev, "Skipped - that slot stays empty")
                if c.name == "email":
                    c.send_text(f"Not approved: nothing will post on {when}.")
            elif ev["action"] == "r":
                post["status"] = "replaced"
                if needed_ok:
                    _record(state, post, "r", now)
                note = (ev.get("note") or "").strip()
                if note:
                    c.ack(ev, "Making your changes...")
                    try:
                        revise_post(cfg, state, post, note)
                        continue
                    except Exception as e:  # noqa: BLE001 - fall back to a brand-new post
                        c.alert("Couldn't make her requested change",
                                f"Post: {nice_time(post['slot_time'])}\nShe asked: {note}\nError: {str(e)[:300]}\n\n"
                                "She was sent a fresh version instead.")
                        c.send_text("I couldn't make that exact change, so here's a fresh version - "
                                    "and I've passed your note on so it can be sorted out.")
                else:
                    c.ack(ev, "Making a new one...")
                dt = datetime.fromisoformat(post["slot_time"])
                make_post(cfg, state, post["slot_index"], dt, post["format"], avoid={post["idea_id"]},
                          idea_override=post.get("custom_idea"), send_now=True)
        elif ev["kind"] == "idea":
            take_idea(cfg, state, now, ev)
        elif ev["kind"] in ("unclear", "unknown") and _just_thanks(ev.get("said") or ev.get("text") or ""):
            continue                                       # "thank you!" / "ok" - nothing to do
        elif ev["kind"] in ("unclear", "unknown"):
            post = st.find_post(state, ev.get("post_id", "")) if ev.get("post_id") else None
            about = f" about the post for {nice_time(post['slot_time'])}" if post else ""
            said = ev.get("said") or ev.get("text") or ""
            c.alert(f"She wrote something I didn't understand{about}",
                    f"Subject: {ev.get('subject', ev.get('post_id', ''))}\nFrom: {ev.get('from', '')}\n\n{said}")
            if ev["kind"] == "unclear" or ev.get("tagged"):
                c.send_text("Thanks - I've passed your message on and it'll be sorted out for you. "
                            "Nothing else you need to do.")
        elif ev["kind"] == "command":
            if ev["cmd"] == "pause":
                state["paused"] = True
                c.send_text("Paused. Nothing will post until you send RESUME.")
            elif ev["cmd"] == "resume":
                state["paused"] = False
                c.send_text("Back on. Next posts will go out as scheduled.")
            elif ev["cmd"] == "auto" and not _from_her(ev, cfg):
                c.alert("Someone other than her sent AUTO - ignored", f"From: {ev.get('from', '?')}")
            elif ev["cmd"] in ("auto", "manual"):
                set_mode(cfg, state, now, ev["cmd"])
            elif ev["cmd"] == "status":
                nxt = [p for p in state["posts"] if p["status"] in ("pending", "approved", "scheduled")]
                lines = [f"{nice_time(p['slot_time'])}: {p['format']} - {p['status']}" for p in nxt[:8]]
                n, rate = st.approval_stats(state, cfg)
                mode = "fully automatic" if st.auto_mode(state, cfg) else "you approve every post"
                c.send_text(f"Status - {mode}{' (PAUSED)' if state['paused'] else ''}\n"
                            f"Approval rate: {rate:.0%} of the last {n} posts\n\n" + "\n".join(lines))
    check_mode_gate(cfg, state, now)


def _just_thanks(text: str) -> bool:
    t = re.sub(r"[^a-z' ]", " ", (text or "").lower()).split()
    return 0 < len(t) <= 6 and t[0] in ("thanks", "thank", "thx", "ty", "ok", "okay", "great", "awesome", "love",
                                         "perfect", "cool", "nice", "lovely", "amazing", "yay", "wow", "k")


# ---------------------------------------------------------------- her REDO notes
PHOTO_WORDS = ("photo", "picture", "pic", "image", "background", "backdrop", "scene")
PALETTE_WORDS = {"noir": ("black and white", "black & white", "b&w", "noir", "monochrome", "black"),
                 "hotpink": ("hot pink", "fuchsia", "magenta", "bright pink"),
                 "blush": ("pink", "blush", "rose"), "sage": ("green", "sage"), "lavender": ("purple", "lavender", "lilac"),
                 "champagne": ("gold", "champagne"), "terracotta": ("orange", "terracotta", "rust"),
                 "mocha": ("dark", "darker", "brown", "mocha", "moody"), "cream": ("cream", "beige", "light", "lighter", "white")}
TEXT_FIELDS = ("kicker", "h1", "h2", "hook", "caption", "voiceover")


def _swaps(note: str) -> list[tuple[str, str]]:
    """'change calm to warm', 'replace "calm" with "warm"', 'calm -> warm'"""
    pairs = []
    for m in re.finditer(r'(?:change|replace|swap)\s+["\u201c\u2018\']?(.+?)["\u201d\u2019\']?\s+(?:to|with|for)\s+'
                         r'["\u201c\u2018\']?(.+?)["\u201d\u2019\']?(?=$|[.;,]\s|\s+and\s)', note, re.I):
        pairs.append((m.group(1).strip(), m.group(2).strip()))
    for m in re.finditer(r'["\u201c]?([\w\' ]+?)["\u201d]?\s*(?:->|\u2192)\s*["\u201c]?([\w\' ]+)["\u201d]?', note):
        pairs.append((m.group(1).strip(), m.group(2).strip()))
    return pairs


def _swap_in(text: str, old: str, new: str) -> str:
    def fix(m):
        w = m.group(0)
        return new[:1].upper() + new[1:] if w[:1].isupper() else new[:1].lower() + new[1:]
    return re.sub(rf"\b{re.escape(old)}\b", fix, text, flags=re.I)


def revise_post(cfg, state, post, note):
    """Keeps the post and changes only what she asked: words swapped, new photo, new colour, or a rewrite."""
    import copy
    low = note.lower()
    new = copy.deepcopy(post)
    for k in ("unsent", "batch", "_counted", "files", "site_files"):
        new.pop(k, None)
    new["id"] = f"{post['id'].split('-v')[0]}-v{sum(1 for p in state['posts'] if p['id'].startswith(post['id'].split('-v')[0]))}"
    new["revised_from"], new["note"] = post["id"], note
    words, changed = new["words"], []
    pairs = _swaps(note)
    for old, rep_ in pairs:
        hit = False
        for f in TEXT_FIELDS:
            if words.get(f) and re.search(rf"\b{re.escape(old)}\b", words[f], re.I):
                words[f] = _swap_in(words[f], old, rep_)
                hit = True
        for lst in ("slides", "pairs"):
            for i, item in enumerate(words.get(lst, [])):
                if isinstance(item, list):
                    words[lst][i] = [_swap_in(x, old, rep_) for x in item]
                else:
                    words[lst][i] = _swap_in(item, old, rep_)
        changed.append(f'"{old}" \u2192 "{rep_}"' + ("" if hit else " (that word wasn't in the post)"))
    top = None
    for clause in re.split(r"\s*(?:[,;.]|\band\b|\balso\b|\bthen\b)\s*", note, flags=re.I):
        top = re.match(r'^(?:please\s+)?(?:put|have|place|set|use|show|add)\s+["\u201c]?(.+?)["\u201d]?'
                       r'\s+(?:at|on|as|across|in)\s+the\s+top(?:\s+line)?\s*$', clause.strip(), re.I) or \
            re.match(r'^(?:the\s+)?top\s+(?:line|text)\s*(?:should\s+say|to\s+say|says|:|=|to)\s*["\u201c]?(.+?)["\u201d]?\s*$',
                     clause.strip(), re.I)
        if top:
            break
    if top:
        words["kicker"] = top.group(1).strip()
        words["top_set_by_her"] = True
        changed.append(f'top line \u2192 "{words["kicker"]}"')
        note_rest = note.replace(top.group(0), " ")
    else:
        note_rest = note
    leftover = note_rest
    for old, rep_ in pairs:
        leftover = re.sub(rf"(?:change|replace|swap)?\s*[\"\u201c']?{re.escape(old)}[\"\u201d']?\s*(?:to|with|for|->|\u2192)\s*"
                          rf"[\"\u201c']?{re.escape(rep_)}[\"\u201d']?", " ", leftover, flags=re.I)
    leftover = re.sub(r"\s+(and|,)\s*$|^\s*(and|,)\s+", "", leftover.strip(" .,;")).strip()
    want_photo = any(w in low for w in PHOTO_WORDS)
    pal = next((k for k, ws in PALETTE_WORDS.items() if any(re.search(rf"\b{w}\b", low) for w in ws)), None)
    if pal and any(w in low for w in ("colour", "color", "tone", "make it", "palette", "background")) or \
            (pal and not pairs):
        words["palette"] = pal
        new["media"]["palette"] = pal
        changed.append(f"colours \u2192 {pal}")
    if want_photo and not new["media"].get("source") == "own":
        idea = post.get("custom_idea") or next((i for i in IDEAS if i["id"] == post["idea_id"]), {"id": post["idea_id"]})
        idea = dict(idea)
        photo_note = re.sub(r"\b(new|different|another|change|background|photo|picture|pic|image|please)\b",
                            " ", leftover, flags=re.I)
        photo_note = re.sub(r"\s+", " ", photo_note).strip(" ,.:;-")
        style = {"palette": new["media"].get("palette", "cream"),
                 "scene": new["media"].get("style", {}).get("scene", "leg")}
        if photo_note and len(photo_note.split()) >= 3:
            idea["scene_override"] = photo_note[:1].upper() + photo_note[1:] + "."   # her words become the scene
        elif photo_note:
            idea["photo_note"] = photo_note
        path, src = photosource.fetch(idea, post["format"], random.Random(), style)
        if path:
            new["media"].update(photo=str(path), source=src, style=style, photos=[str(path)])
            changed.append("new photo")
        leftover = ""                                   # the rest of the note described the photo
    elif leftover and not (pal and len(re.sub(r"\b(and|it|make|a|bit|little|more|the|please)\b", " ", leftover, flags=re.I).split()) <= 2) \
            and len(leftover.split()) > 1:
        words.update(captions.revise(words, leftover, cfg))
        changed.append(f"rewrote: {leftover}")
    if not changed:
        raise RuntimeError("nothing to change")
    new["status"] = "scheduled" if (st.auto_mode(state, cfg) and not new.get("custom_idea")) else "pending"
    post["status"] = "replaced"
    state["posts"].append(new)
    preview, is_video = render_preview(new, cfg)
    head, body, actions = describe(new, state, cfg)
    head = "Updated: " + head.split(": ", 1)[-1]
    ch().send_post(new["id"], preview, is_video, head, "Changed: " + "; ".join(changed) + "\n\n" + body, actions)
    return new


def answer_batch(cfg, state, now, ev):
    c = ch()
    ids = state.get("batches", {}).get(ev["post_id"], [])
    if ev["action"] != "a":
        c.send_text("To say no to (or redo) one post, tap the buttons under that post in the email. "
                    "APPROVE ALL approves every post still waiting.")
        return
    done = []
    for pid in ids:
        p = st.find_post(state, pid)
        if p and p["status"] == "pending":
            p["status"] = "approved"
            state["approved_count"] += 1
            _record(state, p, "a", now)
            done.append(nice_time(p["slot_time"]))
    c.ack(ev, "Approved")
    if done:
        n, rate = st.approval_stats(state, cfg)
        c.send_text("Approved and scheduled:\n" + "\n".join(f"  {d}" for d in done)
                    + (f"\n\n(approval rate {rate:.0%} of {n})" if n >= 10 else ""))
    else:
        c.send_text("Those posts were already answered - nothing changed.")


# ---------------------------------------------------------------- publishing
def stage_due(cfg, state, now):
    """Step 1 of posting (runs inside 'tick'): render every due, approved post into site/ so the
    workflow can put it on GitHub Pages, where Instagram fetches it in step 2 (publish_staged)."""
    grace = timedelta(hours=cfg["approval"]["late_grace_hours"])
    shutil.rmtree(SITE, ignore_errors=True)
    for post in state["posts"]:
        if post["status"] not in ("pending", "approved", "scheduled", "staged"):
            continue
        due = datetime.fromisoformat(post["slot_time"])
        if due > now:
            continue
        if now - due > (grace if post["status"] == "pending" else max(grace, timedelta(hours=48))):
            why = "approved" if post["status"] == "pending" else "published"
            post["status"] = "expired"
            ch().send_text(f"Missed: the post for {nice_time(post['slot_time'])} was not {why} in time.")
            ch().alert(f"Missed post: {nice_time(post['slot_time'])} was not {why} in time")
            continue
        if post["status"] == "pending" or state["paused"]:
            continue
        try:
            folder = SITE / post["id"]
            folder.mkdir(parents=True, exist_ok=True)
            if post.get("ready_file"):                     # a finished picture: post it exactly as is
                shutil.copy(ROOT / post["ready_file"], folder / "01.jpg")
                files = ["01.jpg"]
            elif post["format"] == "image":
                p = post["media"].get("photo")
                luxe.compose_image(ROOT / p if p else None, post["words"], cfg, folder / "01.jpg")
                files = ["01.jpg"]
            elif post["format"] == "carousel":
                old_q = globals()["QUEUE"]
                globals()["QUEUE"] = SITE
                files = [Path(f).name for f in render_carousel(post, cfg)]
                globals()["QUEUE"] = old_q
            else:
                video, ai_voice = render_reel(post, cfg)
                post["ai_likeness"] = ai_voice
                shutil.copy(video, folder / "reel.mp4")
                files = ["reel.mp4"]
            post["site_files"] = [f"{post['id']}/{f}" for f in files]
            post["status"] = "staged"
        except Exception as e:  # noqa: BLE001
            post["errors"] = post.get("errors", 0) + 1
            if post["errors"] >= 3:
                post["status"] = "failed"
            ch().alert(f"Problem preparing {nice_time(post['slot_time'])} (try {post['errors']} of 3)", str(e)[:800])


def publish_staged(cfg=None, state=None):
    """Step 2 of posting (run after GitHub Pages is updated): Instagram fetches the files and posts them."""
    own_state = state is None
    cfg = cfg or load_config()
    state = state or st.load()
    instagram.use_state(state)
    now = now_local(cfg)
    try:
        for post in [p for p in state["posts"] if p["status"] == "staged"]:
            urls = [media_base_url() + f for f in post.get("site_files", [])]
            live = False
            for _ in range(18):                          # wait up to ~3 minutes for Pages to go live
                if urls and requests.head(urls[0], timeout=20).status_code == 200:
                    live = True
                    break
                time.sleep(10)
            if not live:
                continue                                  # stays staged; tried again next hour
            label = ((post["media"].get("ai_images", False) or post.get("ai_likeness", False)
                      or post["media"].get("ai_video", False) or post.get("voice") == "clone")
                     and cfg["ai"].get("label_ai_likeness", True))
            try:
                cap = post["words"]["caption"]
                if post["format"] == "image":
                    media_id = instagram.publish_image(urls[0], cap, ai_label=label)
                elif post["format"] == "carousel":
                    media_id = instagram.publish_carousel(urls, cap, ai_label=label)
                else:
                    media_id = instagram.publish_reel(urls[0], cap, ai_label=label)
                post.update(status="published", ig_media_id=media_id, published_at=now.isoformat(),
                            permalink=instagram.permalink(media_id))
                ch().send_text(f"Posted: {post['words'].get('h1', '')} {post['words'].get('h2', '')}\n"
                               f"{post.get('permalink') or ''}")
            except Exception as e:  # noqa: BLE001
                post["errors"] = post.get("errors", 0) + 1
                if post["errors"] >= 3:
                    post["status"] = "failed"
                ch().alert(f"Problem posting {nice_time(post['slot_time'])} "
                               f"(try {post['errors']} of 3): {str(e)[:300]}")
    finally:
        if own_state:
            st.save(state)


# ---------------------------------------------------------------- learning best times
def learn(cfg, state, now):
    last = state.get("last_learn")
    if last and now - datetime.fromisoformat(last) < timedelta(days=7):
        return
    state["last_learn"] = now.isoformat()
    for p in state["posts"]:
        if p["status"] == "published" and "reach" not in p:
            if now - datetime.fromisoformat(p["published_at"]) > timedelta(days=3):
                r = instagram.reach(p["ig_media_id"])
                if r is not None:
                    p["reach"] = r
    measured = [p for p in state["posts"] if "reach" in p and p.get("slot_index", -1) >= 0]
    if len(measured) < cfg["schedule"]["learn_after_posts"]:
        return
    last_swap = state.get("last_swap")
    if last_swap and now - datetime.fromisoformat(last_swap) < timedelta(days=28):
        return
    recent = measured[-32:]
    overall = statistics.median(p["reach"] for p in recent)
    by_slot = {}
    for p in recent:
        if p["slot_hhmm"] == slot_time(cfg, state, p["slot_index"]):
            by_slot.setdefault(p["slot_index"], []).append(p["reach"])
    scored = {i: statistics.median(v) for i, v in by_slot.items() if len(v) >= 3}
    if not scored:
        return
    worst = min(scored, key=scored.get)
    if scored[worst] >= 0.8 * overall:
        return                                            # every slot is pulling its weight
    tried = state.setdefault("tried_times", {}).setdefault(str(worst), [])
    current = slot_time(cfg, state, worst)
    tried.append(current)
    untried = [t for t in cfg["schedule"]["candidate_times"] if t not in tried]
    if untried:
        new = untried[0]
    else:                                                  # all tried: keep the best one seen
        seen = {}
        for p in measured:
            if p["slot_index"] == worst:
                seen.setdefault(p["slot_hhmm"], []).append(p["reach"])
        new = max(seen, key=lambda t: statistics.median(seen[t]))
    if new != current:
        state["slot_overrides"][str(worst)] = new
        state["last_swap"] = now.isoformat()
        day = cfg["schedule"]["slots"][worst]["day"]
        ch().send_text(f"Learning: {day} {current} posts reach fewer people "
                           f"({int(scored[worst])} vs {int(overall)} typical). Trying {day} {new} next.")


def weekly_report(cfg, state, now):
    sc = cfg.get("stats", {})
    if not sc.get("weekly_report", True) or not os.environ.get("IG_ACCESS_TOKEN"):
        return
    if DAYS[now.weekday()] != str(sc.get("report_day", "mon"))[:3] or now.hour < int(sc.get("report_hour", 8)):
        return
    last = state.get("last_report")
    if last and now - datetime.fromisoformat(last) < timedelta(days=6):
        return
    state["last_report"] = now.isoformat()
    acct = instagram.account_stats(days=7)
    hist = state.setdefault("followers_hist", [])
    lines = ["Your Instagram this past week", ""]
    f = acct.get("followers_count")
    if f is not None:
        change = f"  ({f - hist[-1]:+d} this week)" if hist else ""
        lines.append(f"Followers: {f}{change}")
        hist.append(f)
        del hist[:-60]
    labels = [("reach", "Accounts reached"), ("profile_views", "Profile visits"),
              ("website_clicks", "Booking-link taps (link in bio)"), ("accounts_engaged", "Accounts that interacted"),
              ("follows", "New follows")]
    for key, label in labels:
        if acct.get(key) is not None:
            lines.append(f"{label}: {acct[key]}")
    week = [p for p in state["posts"] if p["status"] == "published" and p.get("ig_media_id")
            and now - datetime.fromisoformat(p["published_at"]) <= timedelta(days=7)]
    if week:
        lines += ["", "Posts this week:"]
        for p in week:
            m = instagram.media_stats(p["ig_media_id"])
            p["stats"] = m
            bits = ", ".join(f"{m[k]} {k}" for k in ("views", "likes", "comments", "saved", "shares") if m.get(k) is not None)
            lines.append(f"  {nice_time(p['slot_time'])} ({p['format']}): {bits or 'no numbers yet'}")
            if p.get("permalink"):
                lines.append(f"    {p['permalink']}")
    if len(lines) <= 2:
        return
    lines += ["", "Bookings themselves show up in Acuity."]
    ch().send_text("\n".join(lines), subject="[WW] Weekly Instagram report")


# ---------------------------------------------------------------- cleanup + main
def cleanup(state, now):
    for p in state["posts"]:
        if p["status"] in ("published", "skipped", "replaced", "expired", "failed") and p.get("files"):
            if now - datetime.fromisoformat(p["slot_time"]) > timedelta(days=3):
                shutil.rmtree(QUEUE / p["id"], ignore_errors=True)
                p["files_removed"] = True
    state["posts"] = state["posts"][-400:]


def tick():
    cfg = load_config()
    state = st.load()
    now = now_local(cfg)
    try:
        instagram.use_state(state)
        try:
            msg = instagram.refresh_token(state)
            if msg and not state.get("warned_token"):
                ch().send_text(msg)
                state["warned_token"] = True
        except Exception as e:  # noqa: BLE001
            ch().alert("Could not renew the Instagram login", str(e)[:800])
        handle_updates(cfg, state)
        stage_due(cfg, state, now)
        ensure_queue(cfg, state, now)
        send_batch(cfg, state, now)
        learn(cfg, state, now)
        weekly_report(cfg, state, now)
        cleanup(state, now)
    finally:
        st.save(state)
