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
import os
import sys
from pathlib import Path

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
    "Hi, I'm the Wax Whisperer.",
    "So, nervous about your first wax? Honestly, don't be.",
    "I'll walk you through every step, and most people are surprised how quick it is.",
    "Smooth for weeks, not days. Come try us out. What have you got to lose? Hair? [chuckle]",
    "Book online anytime, the link's in my bio.",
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
        kind = rc.get("voice_model", "turbo")
        tries = [(kind, rc.get("voice_variety", 0.7), rc.get("voice_room", 0.15))]
        if voice.eleven_ready():
            mp3 = voice.eleven_voice(" ".join(VOICE_LINES), out_dir / "Her voice - ElevenLabs.mp3")
            files.append(mp3)
        kinds = [] if voice.eleven_ready() else [kind, "classic" if kind == "turbo" else "turbo"]
        for k in kinds:          # yours first, then the other
            mp3 = out_dir / f"Her AI voice - {k}.mp3"
            wav = voice.cloned_voice(" ".join(VOICE_LINES), out_dir / f"sample-{k}.wav", model_kind=k)
            if not wav:
                raise RuntimeError("Chatterbox is not installed (the install step failed)")
            subprocess.run(["ffmpeg", "-y", "-i", str(wav), "-b:a", "160k", str(mp3)], check=True,
                           capture_output=True)
            files.append(mp3)
        orig = out_dir / "Her real recording.mp3"
        subprocess.run(["ffmpeg", "-y", "-i", str(ref), "-b:a", "128k", str(orig)], check=True, capture_output=True)
        files.append(orig)
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        c.send_text(f"Voice sample failed: {e}", subject="[WW] Voice sample: problem")
        sys.exit(1)
    c._send("[WW] Voice sample - Turbo vs classic",
            f"Attached:\n  Her AI voice - {tries[0][0]}.mp3  <- what the robot uses now "
            f"(voice_variety {tries[0][1]}, voice_room {tries[0][2]})\n"
            "  Her AI voice - (the other model).mp3  <- for comparison\n  Her real recording.mp3\n\n"
            "To change it: config.yaml -> reels: voice_model (turbo/classic), voice_variety, voice_room, "
            "then run Voice sample again.\n\n"
            "What it says:\n  " + "\n  ".join(VOICE_LINES) + "\n\nNothing was posted. - Your Wax Whisperer robot",
            files)
    print("RESULT: emailed")


FACE_TESTS = [
    ("1 - welcome", "A warm, photorealistic vertical video. The woman opens the door of her bright, spotless waxing "
     "studio, smiles warmly at the camera and says, in a friendly, natural voice: \"Hi, it's so good to see you "
     "again!\" Then she gestures the client inside. Gentle handheld camera. Soft room sound, no music.",
     True),
    ("2 - at work", "A photorealistic vertical video. The woman, wearing black nitrile gloves, stands at a treatment "
     "bed stirring a warm wax pot with a wooden spatula, then looks up at the camera and smiles. No dialogue, soft "
     "ambient room sound only.", False),
]


WELCOME_LINE = "Hi, it's so good to see you again!"


def _speech_span(clip: Path) -> tuple[float, float]:
    """(start, end) seconds of the AI voice in the clip: the longest stretch of sound
    (door clicks and footsteps are short, the spoken line is the longest)."""
    import re
    import subprocess
    r = subprocess.run(["ffmpeg", "-i", str(clip), "-af", "silencedetect=noise=-32dB:d=0.25", "-f", "null", "-"],
                       capture_output=True, text=True)
    dur = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    total = int(dur[1]) * 3600 + int(dur[2]) * 60 + float(dur[3]) if dur else 8.0
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    sounds, pos = [], 0.0                       # sound = between the end of one silence and the next start
    for st, en in zip(starts, ends + [total] * (len(starts) - len(ends))):
        if st - pos > 0.05:
            sounds.append((pos, st))
        pos = en
    if total - pos > 0.05:
        sounds.append((pos, total))
    if not sounds:
        return 0.5, 3.0
    return max(sounds, key=lambda x: x[1] - x[0])


def her_voice_on_clip(clip: Path, out_dir: Path) -> list[Path]:
    """Her voice (ElevenLabs if set up, otherwise Chatterbox) saying WELCOME_LINE, laid onto the welcome clip where the AI voice
    started talking (the AI voice is removed). Returns [video with her voice, her line as mp3].
    The lips were drawn for the AI voice saying the same words, so they line up roughly, not perfectly -
    a lip-sync tool (HeyGen, or later an automatic one) fixes that using the mp3."""
    import subprocess
    from waxbot import voice
    if voice.eleven_ready():
        wav = voice.eleven_voice(WELCOME_LINE, out_dir / "her-line.wav")
    else:
        wav = voice.cloned_voice(WELCOME_LINE, out_dir / "her-line.wav")
    if not wav:
        raise RuntimeError("no voice available (ElevenLabs secrets missing and Chatterbox not installed)")
    mp3 = out_dir / "Her voice - welcome line.mp3"
    subprocess.run(["ffmpeg", "-y", "-i", str(wav), "-b:a", "160k", str(mp3)], check=True, capture_output=True)
    at, end = _speech_span(clip)
    ms = int(at * 1000)
    out = out_dir / "Face test 1 - welcome - with her voice.mp4"
    # keep the room sounds (door, footsteps), mute only the AI voice, lay her line where it was
    subprocess.run(["ffmpeg", "-y", "-i", str(clip), "-i", str(wav), "-filter_complex",
                    f"[0:a]volume=enable='between(t,{max(at - 0.12, 0):.2f},{end + 0.12:.2f})':volume=0[bg];"
                    f"[1:a]adelay={ms}|{ms},volume=1.8[v];[bg][v]amix=inputs=2:duration=first:normalize=0[a]",
                    "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", str(out)],
                   check=True, capture_output=True)
    print(f"Her voice placed at {at:.2f}s")
    return [out, mp3]


def face_video_test():
    """Test clips that look like her (Gemini Omni Flash, ~8 s, 9:16, 720p, about $1 each) from the photos
    in the newest 'FACE' email, emailed to you only. Nothing is posted.
    Her photos first get necklaces/jewelry removed by Gemini's image editor (about 4c a photo); the
    cleaned photos are attached so you can check her face wasn't changed. Her originals stay in Gmail."""
    import traceback
    from waxbot import channel, facevideo
    cfg = load_config()
    fv = cfg.get("face_video", {}) or {}
    c = channel.get(cfg)
    if getattr(c, "user", None):
        c.to = c.user
    out_dir = ROOT / "preview"
    files, notes = [], []
    try:
        photos = facevideo.face_photos()
        print(f"Using {len(photos)} reference photos")
    except Exception as e:  # noqa: BLE001
        c.send_text(f"Face video test: {e}", subject="[WW] Face video test: problem")
        sys.exit(1)
    refs = photos
    if fv.get("clean_photos", True):
        refs = facevideo.clean_photos(photos)
        changed = sum(1 for a, b in zip(photos, refs) if a != b)
        notes.append(f"Necklaces removed from {changed} of {len(photos)} photos (cleaned copies attached).")
    avoid = "necklaces or jewelry" if fv.get("no_jewelry", True) else ""
    clips = []
    only = os.environ.get("FACE_ONLY", "").strip().lower()      # "welcome" = just the welcome clip (saves ~$1)
    for name, prompt, speaks in FACE_TESTS:
        if only and only not in name.lower():
            continue
        full = prompt + " About 8 seconds long. Natural skin and realistic hands. No text on screen."
        try:
            clips.append(facevideo.make_clip(full, refs, out_dir / f"Face test {name}.mp4", avoid=avoid))
            notes.append(f"  {name}: made" + (" (she speaks - the voice is AI-invented, not hers)" if speaks else ""))
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            notes.append(f"  {name}: FAILED - {str(e)[:300]}")
    files += clips
    welcome = next((f for f in clips if "welcome" in f.name), None)
    if welcome:
        try:
            extra = her_voice_on_clip(welcome, out_dir)
            files += extra
            notes.append("  Her Chatterbox voice: added (see 'with her voice' + the mp3 for HeyGen)")
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            notes.append(f"  Her Chatterbox voice: not added - {str(e)[:300]}")
    if refs is not photos:
        for i, p in enumerate(refs):
            f = out_dir / f"cleaned photo {i + 1}.jpg"
            f.write_bytes(p)
            files.append(f)
    body = (f"Made from {len(photos)} photos of her (Gemini Omni Flash, 720p vertical).\n\n" + "\n".join(notes) +
            "\n\nNothing was posted.\n- Your Wax Whisperer robot")
    c._send("[WW] Face video test - " + ("clips attached" if clips else "problem"), body, files)
    print(body)
    if not clips:
        sys.exit(1)


DEFAULT_TALK_SCRIPT = ("Hi, it's so good to see you again! Let's talk about ingrown hairs after waxing. "
                       "Two to three days after your wax, exfoliate gently and wear loose clothing. "
                       "Questions? Book your next visit with the link in my bio.")


def talk_video_test():
    """A talking video from a script (Actions -> Talk video test): her face in spa scenes (Gemini Omni),
    her ElevenLabs voice, brand on top and captions. Two versions to compare. Emailed to you only."""
    import traceback
    from waxbot import channel, facevideo, talkvideo, voice
    cfg = load_config()
    fv = cfg.get("face_video", {}) or {}
    c = channel.get(cfg)
    if getattr(c, "user", None):
        c.to = c.user
    script = os.environ.get("TALK_SCRIPT", "").strip() or DEFAULT_TALK_SCRIPT
    scenes = int(os.environ.get("TALK_SCENES", "") or 4)
    if not voice.eleven_ready():
        c.send_text("Talk video test: the ElevenLabs secrets (ELEVENLABS_API_KEY, ELEVENLABS_VOICE_ID) are missing.",
                    subject="[WW] Talk video test: problem")
        sys.exit(1)
    try:
        photos = facevideo.face_photos()
        refs = facevideo.clean_photos(photos) if fv.get("clean_photos", True) else photos
    except Exception as e:  # noqa: BLE001
        c.send_text(f"Talk video test: {e}", subject="[WW] Talk video test: problem")
        sys.exit(1)
    try:
        res = talkvideo.make_talk_video(script, refs, ROOT / "preview" / "talk", max_scenes=scenes)
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        c.send_text(f"Talk video test failed: {str(e)[:500]}", subject="[WW] Talk video test: problem")
        sys.exit(1)
    files = [f for f in (res["A"], res["B"]) if f]
    if not files:
        files = res["raw"]
    secs = sum(talkvideo.duration(f) for f in res["raw"])
    body = ("Your script, split into scenes:\n" + "\n".join(f"  {i + 1}. {l}" for i, l in enumerate(res["lines"])) +
            "\n\nTwo versions to compare:\n"
            "  A - voice changer: ElevenLabs turned the AI voice into hers (same timing, so lips should match best)\n"
            "  B - same script: ElevenLabs read your script in her voice, laid where the AI voice spoke\n" +
            ("\nNotes:\n" + "\n".join("  " + n for n in res["notes"]) if res["notes"] else "") +
            f"\n\nAbout {secs:.0f} seconds of Gemini video (~${secs * 0.10:.2f}). Nothing was posted.\n"
            "- Your Wax Whisperer robot")
    c._send("[WW] Talk video test - " + ("videos attached" if res["A"] or res["B"] else "problem"), body, files)
    print(body)
    if not (res["A"] or res["B"]):
        sys.exit(1)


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
     "check": check, "test-approval": test_approval, "test-idea": test_idea, "post-now": post_now, "preview-styles": preview_styles, "voice-sample": voice_sample, "face-video-test": face_video_test, "talk-video-test": talk_video_test, "needs-voice": needs_voice}[cmd]()
