"""Command line for the Wax Whisperer robot.

  python run.py tick              # the hourly job: approvals, making posts, preparing due posts in site/
  python run.py publish-staged    # after site/ is on GitHub Pages: posts the prepared files to Instagram
  python run.py sample            # make 1 sample carousel + 1 sample reel into samples/ (no posting)
  python run.py chatid            # after messaging your Telegram bot, prints your chat id
  python run.py check             # checks every secret and the Instagram connection
  python run.py test-approval     # sends samples/test-post.jpg for approval and waits for her reply
  python run.py test-idea         # practice run of her IDEA email (nothing saved or posted)
"""
import random
import sys

from waxbot import captions, robot, telegram
from waxbot.config import ROOT, load_config, secret
from waxbot.ideas import IDEAS


def sample():
    """Makes one still image and one Reel in the high-end style into samples/ (nothing is posted)."""
    cfg = load_config()
    out = ROOT / "samples"
    out.mkdir(exist_ok=True)
    state = {"posts": [], "used_ideas": []}
    for fmt, idea_id in (("image", "wax-vs-shave-vs-laser"), ("reel", "first-wax-5-steps")):
        idea = next(i for i in IDEAS if i["id"] == idea_id)
        words = captions.write_words(idea, fmt, cfg)
        seed = random.randint(1, 10**6)
        post = {"id": f"sample-{fmt}", "seed": seed, "words": words, "idea_id": idea_id, "style": "luxe",
                "media": robot.choose_luxe_media(idea, fmt, state, random.Random(seed))}
        print(f"{fmt}: photo from {post['media']['source']}")
        if fmt == "image":
            robot.QUEUE = out
            print("  ", robot.render_image(post, cfg))
        else:
            robot.TMP = out / "work"
            video, _ = robot.render_reel(post, cfg)
            video.replace(out / video.name)
            print("  ", out / video.name)
        (out / f"sample-{fmt}-caption.txt").write_text(words["caption"], encoding="utf-8")


def chatid():
    for u in telegram.get_updates(0):
        m = u.get("message") or {}
        if m:
            print("chat id:", m["chat"]["id"], "from", m["chat"].get("first_name"))


def check():
    """Checks every secret and that the robot can reach her Instagram and is allowed to post.
    The result is emailed to the robot's own Gmail (you), not to her. Nothing is posted."""
    import requests
    from waxbot import instagram, channel
    lines, ok = [], True
    for name in ("IG_ACCESS_TOKEN", "IG_USER_ID", "TOKEN_KEY", "GMAIL_ADDRESS", "GMAIL_APP_PASSWORD", "GEMINI_API_KEY"):
        lines.append(f"{name:20s} {'set' if secret(name, required=False) else 'missing'}")
    lines.append(f"Token type: {'Meta business token (EAA)' if instagram._login() == 'facebook' else 'Instagram Login token'}")
    try:
        ig_id, tok = instagram._creds()
        info = requests.get(f"{instagram.api()}/{ig_id}", params={
            "fields": "username,followers_count,media_count", "access_token": tok}, timeout=30).json()
        if "username" in info:
            lines.append(f"Instagram account: @{info['username']} - {info.get('followers_count')} followers, "
                         f"{info.get('media_count')} posts")
        else:
            ok = False
            lines.append(f"Instagram account: PROBLEM - {str(info.get('error', info))[:300]}")
        lim = requests.get(f"{instagram.api()}/{ig_id}/content_publishing_limit", params={
            "fields": "quota_usage,config", "access_token": tok}, timeout=30).json()
        if "data" in lim:
            lines.append("Permission to post: yes")
        else:
            ok = False
            lines.append(f"Permission to post: PROBLEM - {str(lim.get('error', lim))[:300]}")
        stats = instagram.account_stats(days=7)
        lines.append("Stats permission: " + ("yes" if any(k in stats for k in ("reach", "profile_views", "website_clicks"))
                                             else "not yet (add instagram_manage_insights later)"))
    except Exception as e:  # noqa: BLE001
        ok = False
        lines.append(f"Instagram check failed: {str(e)[:300]}")
    report = "\n".join(lines)
    print(report)
    c = channel.get()
    if getattr(c, "user", None):
        c.to = c.user                       # send to the robot's own Gmail, not to her
    c.send_text(("All good - the robot can post to Instagram.\n\n" if ok else "Something needs fixing:\n\n") + report,
                subject="[WW] Setup check: " + ("OK" if ok else "needs fixing"))
    sys.exit(0 if ok else 1)


def test_approval(image="samples/test-post.jpg", wait_minutes=15):
    """Sends one finished post for approval (email or Telegram, per config.yaml), waits for her
    reply, and reports the result. Nothing is posted to Instagram."""
    import time
    from waxbot import channel
    cfg = load_config()
    c = channel.get(cfg)
    if not c.enabled():
        sys.exit("Approval channel secrets are missing (GMAIL_ADDRESS / GMAIL_APP_PASSWORD, or the Telegram ones).")
    state = {"telegram_offset": 0, "email_seen": []}
    c.poll(state)                                    # mark older messages as already seen
    body = ("CAPTION:\nSmooth for weeks, not days. Gentle, calm waxing in Langley.\n\n" + captions.cta_text(cfg)
            + "\n\n(TEST - nothing will be posted to Instagram.)")
    c.send_post("test", [ROOT / image], False, "TEST - approval check", body, ["a", "s", "r"])
    deadline = time.time() + wait_minutes * 60
    print(f"Sent by {c.name}. Waiting up to {wait_minutes} minutes for her reply...")
    while time.time() < deadline:
        for ev in c.poll(state):
            if ev.get("kind") == "action" and ev.get("post_id") == "test":
                result = {"a": "APPROVED", "s": "NOT APPROVED", "r": "REDO"}[ev["action"]]
                c.ack(ev, f"Got it: {result.lower()}")
                c.send_text(f"Test passed: the robot received your reply ({result}). Approvals are working.")
                print(f"RESULT: {result}")
                return
        time.sleep(20)
    print("RESULT: no reply received in time")
    sys.exit(1)


def test_idea(wait_minutes=15):
    """Practice run for her IDEA emails: finds her newest IDEA email (or waits for one), makes the
    post, emails it to her with the buttons and waits for her answer. Nothing is saved and nothing
    is posted to Instagram, so the real robot doesn't need to be running."""
    import copy
    import time
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    from waxbot import channel, robot, specials, state as st
    cfg = load_config()
    c = channel.get(cfg)
    if not c.enabled():
        sys.exit("Email secrets are missing (GMAIL_ADDRESS / GMAIL_APP_PASSWORD).")
    seen = {"telegram_offset": 0, "email_seen": []}
    deadline = time.time() + wait_minutes * 60
    ideas = [ev for ev in c.poll(seen) if ev.get("kind") == "idea"]
    if not ideas:
        print(f"No IDEA email from her in the last 10 days - waiting up to {wait_minutes} minutes for one...")
    while not ideas and time.time() < deadline:
        time.sleep(20)
        ideas = [ev for ev in c.poll(seen) if ev.get("kind") == "idea"]
    if not ideas:
        print("RESULT: no IDEA email found")
        sys.exit(1)
    ev = ideas[-1]                                    # her newest idea
    tz = ZoneInfo(cfg["timezone"])
    now = datetime.now(tz)
    item = specials.parse_idea_email(ev.get("text", ""), ev.get("attachments", []), now.strftime("%Y%m%d%H%M%S"))
    print("Her idea:", item["idea"].get("brief", "")[:200])
    state = copy.deepcopy(st.DEFAULT)
    when = (now + timedelta(days=1)).replace(hour=12, minute=0, second=0, microsecond=0)
    fmt = item.get("format") or "image"
    c.send_text("TEST: I got your idea and I'm making it now - it will arrive in a minute or two. "
                "This is only a practice run; nothing will be posted to Instagram.")
    post = robot.make_post(cfg, state, -1, when, fmt, idea_override=item["idea"])
    print(f"Sent: {post['id']} (photo source: {post['media'].get('source') or 'none'})")
    redos = 0
    while time.time() < deadline + 15 * 60:
        for e in c.poll(seen):
            if e.get("kind") != "action" or e.get("post_id") != post["id"]:
                continue
            if e["action"] == "r" and redos < 2:
                redos += 1
                c.ack(e, "Making a new version of your idea...")
                post = robot.make_post(cfg, state, -1, when, fmt, idea_override=item["idea"])
                continue
            result = {"a": "APPROVED", "s": "NOT APPROVED", "r": "REDO"}[e["action"]]
            c.send_text(f"Test done: you answered {result}. Your IDEA emails work. "
                        "(Practice only - nothing was posted.)")
            print(f"RESULT: {result}")
            return
        time.sleep(20)
    print("RESULT: no answer received in time")
    sys.exit(1)


_LAUNCH_CAPTION_USED_DEC_8 = """Smooth for weeks, not days.

Waxing takes the hair out from the root, so it grows back slower, softer and finer - no daily razor, no stubble by tomorrow. Gentle, calm and quick, right here in Langley.

\U0001F4C5 Book online anytime: tap the booking link in our bio
\U0001F4CD Langley, BC
.
#waxing #langley #langleybc #langleywaxing #fraservalley #legwax #smoothskin #waxingsalon"""


def post_now(wait_minutes=30):
    """Makes a brand-new picture post right now (new topic, AI photo, current layout) and emails it
    to her. If she taps APPROVED within the wait it goes on Instagram straight away; REDO makes
    another one (up to 2 times)."""
    import time
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from waxbot import channel, robot, state as st
    cfg = load_config()
    tz = ZoneInfo(cfg["timezone"])
    c = channel.get(cfg)
    state = st.load()
    now = datetime.now(tz)
    post = robot.make_post(cfg, state, -1, now, "image", send_now=True)
    st.save(state)
    print(f"Sent {post['id']}. Waiting up to {wait_minutes} minutes for her answer...")
    redos = 0
    deadline = time.time() + wait_minutes * 60
    while time.time() < deadline:
        for ev in c.poll(state):
            if ev.get("kind") != "action" or ev.get("post_id") != post["id"]:
                continue
            if ev["action"] == "a":
                post["status"] = "approved"
                state["approved_count"] += 1
                robot._record(state, post, "a", datetime.now(tz))
                post["slot_time"] = datetime.now(tz).isoformat()
                robot.stage_due(cfg, state, datetime.now(tz))
                c.send_text("Approved - posting it to Instagram now. You'll get the link in a few minutes.")
                st.save(state)
                print("RESULT: approved and staged")
                return
            if ev["action"] == "r" and redos < 2:
                redos += 1
                post["status"] = "replaced"
                robot._record(state, post, "r", datetime.now(tz))
                c.send_text("Making a different one...")
                post = robot.make_post(cfg, state, -1, datetime.now(tz), "image", avoid={post["idea_id"]},
                                       send_now=True)
                st.save(state)
                deadline = max(deadline, time.time() + 15 * 60)
                continue
            post["status"] = "skipped"
            robot._record(state, post, "s", datetime.now(tz))
            c.send_text("OK - not posting it. Nothing went to Instagram.")
            st.save(state)
            print("RESULT: not approved")
            return
        time.sleep(20)
    post["status"] = "expired"
    st.save(state)
    print("RESULT: no answer in time")


PREVIEW = [("does-brazilian-hurt", "leg", "blush"), ("fun-smooth-man", None, None),
           ("holiday-christmas", "holiday", "cream"), ("try-us", "relax", "champagne"),
           ("fun-razor-replaced", None, None), ("how-often", "brows", "mocha")]


def preview_styles():
    """Makes 6 sample picture posts (spa looks in different palettes, funny ones, a holiday one)
    and emails them to the robot's own Gmail (you). Nothing is saved, sent to her, or posted."""
    import copy
    import random
    from datetime import date
    from waxbot import channel, luxe, photosource, specials, state as st
    from waxbot.ideas import IDEAS
    cfg = load_config()
    state = copy.deepcopy(st.load())
    out_dir = ROOT / "preview"
    out_dir.mkdir(exist_ok=True)
    hol = {h["key"].rsplit("-", 1)[0]: h for h in specials.holiday_specials(cfg, date.today(), date(date.today().year + 1, 12, 31))}
    files, lines = [], []
    for n, (iid, scene, pal) in enumerate(PREVIEW, 1):
        if iid.startswith("holiday-"):
            idea = hol[iid]["idea"]
            pal = idea.get("palette") or pal
        else:
            idea = next(i for i in IDEAS if i["id"] == iid)
        style = {"palette": pal, "scene": scene} if scene else None
        words = captions.write_words(idea, "image", cfg, state)
        words["palette"] = pal or "cream"
        words["layout"] = idea.get("layout", "luxe")
        state["posts"].append({"words": words})
        path, src = photosource.fetch(idea, "image", random.Random(n), style)
        out = out_dir / f"{n}-{words['layout']}-{pal or 'cartoon'}.jpg"
        luxe.compose_image(ROOT / path if path else None, words, cfg, out)
        files.append(out)
        lines += [f"{n}. {words['layout']} / {pal or 'cartoon'} / {scene or 'cartoon'}  "
                  f"(photo: {src or 'none'}, words: {'AI' if words.get('ai_text') else 'template'})",
                  words["caption"], ""]
        print(lines[-3])
    c = channel.get(cfg)
    if getattr(c, "user", None):
        c.to = c.user                                   # to you, not to her
    c._send("[WW] Style preview - 6 samples", "\n".join(lines) + "\n- Your Wax Whisperer robot", files)


VOICE_LINES = [
    "Hi, I'm the Wax Whisperer! Nervous about your first wax? Don't be.",
    "I'll walk you through every step, and most people are surprised how quick it is!",
    "Smooth for weeks, not days. Come try us out. What have you got to lose? Hair?",
    "Book online anytime. The link is in my bio!",
]
VOICE_TRIES = [("A - natural", 0.5, 0.5), ("B - lively", 0.75, 0.3), ("C - very lively", 1.0, 0.25)]


def voice_sample():
    """Makes a short clip in her cloned voice and emails it to the robot's own Gmail (you), with
    her original recording for comparison. Nothing is posted and nothing is sent to her."""
    import subprocess
    import traceback
    from waxbot import channel, voice
    cfg = load_config()
    c = channel.get(cfg)
    if getattr(c, "user", None):
        c.to = c.user
    out_dir = ROOT / "preview"
    out_dir.mkdir(exist_ok=True)
    ref = voice.reference()
    if not ref:
        c.send_text("Voice sample: no voice/reference.m4a found on GitHub.", subject="[WW] Voice sample: problem")
        sys.exit(1)
    try:
        files = []
        rc = cfg.get("reels", {})
        tries = [("from config", float(rc.get("voice_expression", 0.75)), float(rc.get("voice_pace", 0.3)))]
        for label, expr, pace in tries:
            parts = []
            for i, line in enumerate(VOICE_LINES):
                p = voice.cloned_voice(line, out_dir / f"{label[0]}{i}.wav", expression=expr, pace=pace)
                if not p:
                    raise RuntimeError("Chatterbox is not installed (the install step failed)")
                parts.append(p)
                print("made", p)
            lst = out_dir / f"{label[0]}.txt"
            lst.write_text("".join(f"file '{p.name}'\n" for p in parts))
            joined = out_dir / f"{label[0]}-joined.wav"
            subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), str(joined)],
                           check=True, capture_output=True)
            mp3 = out_dir / f"Voice {label}.mp3"
            subprocess.run(["ffmpeg", "-y", "-i", str(joined), "-af", "loudnorm=I=-16", "-b:a", "128k", str(mp3)],
                           check=True, capture_output=True)
            files.append(mp3)
        orig = out_dir / "Her real recording.mp3"
        subprocess.run(["ffmpeg", "-y", "-i", str(ref), "-b:a", "128k", str(orig)], check=True, capture_output=True)
        files.append(orig)
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        c.send_text(f"Voice sample failed: {e}", subject="[WW] Voice sample: problem")
        sys.exit(1)
    c._send("[WW] Voice sample - her AI voice with your current settings",
            f"Attached:\n  Voice from config.mp3  (voice_expression {tries[0][1]}, voice_pace {tries[0][2]})"
            "  <- exactly what the robot uses\n  Her real recording.mp3\n\n"
            "To change it: config.yaml -> reels: voice_expression / voice_pace, then run Voice sample again.\n\n"
            "What it says:\n  " + "\n  ".join(VOICE_LINES) + "\n\nNothing was posted. - Your Wax Whisperer robot",
            files)
    print("RESULT: emailed")


def needs_voice():
    """Prints 'true' when this run will make a new Reel that should get her cloned voice,
    so the workflow only installs the (large) voice cloner when it is actually needed."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from waxbot import state as st
    cfg = load_config()
    has_sample = any((ROOT / "voice" / f"reference{e}").exists() for e in (".wav", ".m4a", ".mp3", ".aac", ".ogg"))
    if str(cfg["reels"].get("voiceover", "off")).lower() != "clone" or not has_sample:
        print("false")
        return
    state = st.load()
    now = datetime.now(ZoneInfo(cfg["timezone"]))
    taken = {p["slot_time"] for p in state["posts"] if p["status"] not in ("skipped", "replaced")}
    upcoming_reel = any(fmt == "reel" and dt.isoformat() not in taken
                        for _, dt, fmt in robot.upcoming_slots(cfg, state, now))
    print("true" if upcoming_reel else "false")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "tick"
    {"tick": robot.tick, "publish-staged": robot.publish_staged, "sample": sample, "chatid": chatid,
     "check": check, "test-approval": test_approval, "test-idea": test_idea, "post-now": post_now, "preview-styles": preview_styles, "voice-sample": voice_sample, "needs-voice": needs_voice}[cmd]()
