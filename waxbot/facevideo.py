"""Short video clips that look like her, made with Google's Gemini Omni Flash (Veo's successor),
on the same Gemini API key and billing as the photos. About $0.10 per second at 720p.

Her photos are NEVER stored on GitHub (the repo is public). She or you email them to the robot's
Gmail with a subject starting FACE (e.g. "FACE photos"), 3-6 sharp, well-lit photos attached.
The robot reads the newest FACE email each time it needs them.
"""
import base64
import io
import imaplib
import json
import re
from email import message_from_bytes
from pathlib import Path

import requests
from PIL import Image, ImageOps

from .config import secret

MODEL = "gemini-omni-1.1-flash"
URL = "https://generativelanguage.googleapis.com/v1beta/interactions"


def face_photos(max_photos: int = 6, days: int = 120) -> list[bytes]:
    """JPEG bytes of the photos attached to the newest 'FACE' email (from her or from you)."""
    import datetime as dt
    user, pw = secret("GMAIL_ADDRESS", required=False), secret("GMAIL_APP_PASSWORD", required=False)
    if not (user and pw):
        raise RuntimeError("Gmail secrets missing")
    box = imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=60)
    box.login(user, pw)
    try:
        if box.select('"[Gmail]/All Mail"', readonly=True)[0] != "OK":
            box.select("INBOX", readonly=True)
        since = (dt.date.today() - dt.timedelta(days=days)).strftime("%d-%b-%Y")
        _, data = box.search(None, f'(SINCE {since} SUBJECT "FACE")')
        ids = data[0].split()
        for mid in reversed(ids):                       # newest first
            _, raw = box.fetch(mid, "(RFC822)")
            msg = message_from_bytes(raw[0][1])
            if not re.match(r"^\s*(?:(?:re|fwd?)\s*:\s*)*face\b", msg.get("Subject", ""), re.I):
                continue
            photos = []
            for part in msg.walk():
                name = (part.get_filename() or "").lower()
                if part.get_content_maintype() == "image" or name.endswith((".jpg", ".jpeg", ".png", ".webp")):
                    blob = part.get_payload(decode=True) or b""
                    try:
                        im = ImageOps.exif_transpose(Image.open(io.BytesIO(blob))).convert("RGB")
                    except Exception:  # noqa: BLE001 - not a picture we can read (e.g. HEIC)
                        continue
                    im.thumbnail((1536, 1536))
                    out = io.BytesIO()
                    im.save(out, "JPEG", quality=92)
                    photos.append(out.getvalue())
                if len(photos) >= max_photos:
                    break
            if photos:
                return photos
    finally:
        try:
            box.logout()
        except Exception:  # noqa: BLE001
            pass
    raise RuntimeError("No FACE email with photos found. Email 3-6 photos of her to the robot's Gmail "
                       "with the subject: FACE photos")


CLEAN_PROMPT = ("Edit this photo: remove {what}. Keep EVERYTHING else exactly the same - her face, eyes, "
                "skin, hair, expression, clothing, pose, lighting, background and framing. Only remove {what}, "
                "filling in natural skin or fabric where it was.")


def clean_photos(photos: list[bytes], what: str = "all necklaces and neck jewelry",
                 model: str = "gemini-2.5-flash-image") -> list[bytes]:
    """Removes jewelry (or anything else named) from her reference photos with Gemini's image editor.
    About 4 cents a photo. Her originals in Gmail are never changed. Falls back to the original photo
    if an edit fails."""
    key = secret("GEMINI_API_KEY")
    out = []
    for p in photos:
        body = {"contents": [{"parts": [
                    {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(p).decode()}},
                    {"text": CLEAN_PROMPT.format(what=what)}]}],
                "generationConfig": {"responseModalities": ["IMAGE"]}}
        try:
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              params={"key": key}, json=body, timeout=180)
            r.raise_for_status()
            img = None
            for part in r.json()["candidates"][0]["content"]["parts"]:
                data = part.get("inlineData") or part.get("inline_data")
                if data:
                    img = base64.b64decode(data["data"])
            if not img:
                raise RuntimeError("no image returned")
            im = Image.open(io.BytesIO(img)).convert("RGB")
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=92)
            out.append(buf.getvalue())
        except Exception as e:  # noqa: BLE001
            print("[clean photo] kept original:", str(e)[:200])
            out.append(p)
    return out


def _models() -> list[str]:
    """Model names to try, in order: config face_video.model (if set), then the current and next versions,
    so the robot keeps working when Google retires one."""
    from .config import load_config
    want = str((load_config().get("face_video", {}) or {}).get("model", "") or "").strip()
    names = [want] if want else []
    for m in (MODEL, "gemini-omni-1.2-flash", "gemini-omni-flash"):
        if m not in names:
            names.append(m)
    return names


def _find_video(obj):
    if isinstance(obj, dict):
        if obj.get("type") == "video" and (obj.get("data") or obj.get("uri")):
            return obj
        for v in obj.values():
            hit = _find_video(v)
            if hit:
                return hit
    elif isinstance(obj, list):
        for v in obj:
            hit = _find_video(v)
            if hit:
                return hit
    return None


def make_clip(prompt: str, photos: list[bytes], out: Path, aspect: str = "9:16",
              resolution: str = "720p", avoid: str = "") -> Path:
    """One clip of her from her reference photos. Returns the saved .mp4.
    avoid: things she must NOT be wearing/showing, e.g. "necklaces or jewelry"."""
    key = secret("GEMINI_API_KEY")
    if avoid:
        prompt = f"{prompt} She is not wearing any {avoid} - her neck and wrists are bare."
    refs = " ".join(f"<IMAGE_REF_{i}>" for i in range(len(photos)))
    body = {
        "model": MODEL,
        "input": [{"type": "image", "mime_type": "image/jpeg", "data": base64.b64encode(p).decode()}
                  for p in photos] + [{"type": "text", "text":
                      f"{prompt} The woman is the same person as in {refs}: keep her face, hair and features "
                      "exactly like the reference photos. Use the given images as references."}],
        "generation_config": {"video_config": {"task": "reference_to_video"}},
        "response_format": {"type": "video", "aspect_ratio": aspect, "resolution": resolution},
    }
    r = None
    for model in _models():                       # newest name we know of that Google accepts
        body["model"] = model
        r = requests.post(URL, headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                          data=json.dumps(body), timeout=600)
        gone = r.status_code == 404 or (r.status_code == 400 and "model" in r.text.lower()
                                        and ("not found" in r.text.lower() or "not supported" in r.text.lower()))
        if not gone:
            break
        print(f"[omni] {model} not available, trying the next name")
    if r.status_code >= 400:
        raise RuntimeError(f"Gemini Omni error {r.status_code}: {r.text[:500]}")
    vid = _find_video(r.json())
    if not vid:
        raise RuntimeError(f"No video in the reply: {r.text[:400]}")
    out.parent.mkdir(parents=True, exist_ok=True)
    if vid.get("data"):
        out.write_bytes(base64.b64decode(vid["data"]))
    else:
        uri = vid["uri"]
        d = requests.get(uri if "alt=media" in uri else uri + ("&" if "?" in uri else "?") + "alt=media",
                         headers={"x-goog-api-key": key}, timeout=300)
        d.raise_for_status()
        out.write_bytes(d.content)
    return out
