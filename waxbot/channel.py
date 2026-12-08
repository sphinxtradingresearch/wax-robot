"""How the robot talks to her: email (Gmail) or Telegram. Pick in config.yaml -> approval.channel.

EMAIL
  Each new post arrives in her inbox with the preview attached and the caption in the email.
  She replies with one word:  YES (approve)  ·  SKIP  ·  REDO (make a different one).
  Commands (a new email whose subject is just the word): PAUSE · RESUME · STATUS
  Secrets: GMAIL_ADDRESS (the robot's sending account) and GMAIL_APP_PASSWORD (a Gmail app
  password, which needs 2-Step Verification on that Google account). Optional APPROVER_EMAIL if
  she approves from a different address. Only replies from approver addresses are obeyed.

TELEGRAM
  Buttons Approve / Skip / Remake and commands /pause /resume /status (see telegram.py).
"""
import email
import imaplib
import re
import smtplib
import subprocess
import tempfile
from datetime import datetime, timedelta
from email.message import EmailMessage
from email.utils import parseaddr
from pathlib import Path

from . import telegram
from .config import load_config, secret

TAG = "WW"                       # subject tag: [WW 20261209-1200-room-tour]
ROBOT_HEADER = "X-Wax-Robot"
YES = {"yes", "y", "approve", "approved", "ok", "okay", "yep", "yeah", "good", "post", "post it", "\U0001F44D"}
SKIP = {"skip", "no", "nope", "pass", "don't", "dont"}
REDO = {"redo", "remake", "again", "new", "another", "change"}


# ====================================================================== email
class EmailChannel:
    name = "email"

    def __init__(self, cfg):
        self.user = secret("GMAIL_ADDRESS", required=False)
        self.pw = (secret("GMAIL_APP_PASSWORD", required=False) or "").replace(" ", "")
        extra = secret("APPROVER_EMAIL", required=False)
        listed = cfg.get("approval", {}).get("approver_emails", [])
        self.approvers = {a.strip().lower() for a in ([self.user or ""] + listed + ([extra] if extra else [])) if a}
        self.to = extra or (listed[0] if listed else self.user)

    def enabled(self):
        return bool(self.user and self.pw)

    # ---------------- sending
    def _send(self, subject, body, files=()):
        if not self.enabled():
            print("[email off]", subject, "\n", body)
            return
        msg = EmailMessage()
        msg["From"] = f"Wax Whisperer Robot <{self.user}>"
        msg["To"] = self.to
        msg["Subject"] = subject
        msg[ROBOT_HEADER] = "1"
        msg.set_content(body)
        for f in files:
            f = Path(f)
            data = f.read_bytes()
            kind = ("video", "mp4") if f.suffix.lower() == ".mp4" else ("image", "jpeg")
            msg.add_attachment(data, maintype=kind[0], subtype=kind[1], filename=f.name)
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as s:
            s.login(self.user, self.pw)
            s.send_message(msg)

    def send_post(self, post_id, files, is_video, head, body, actions):
        files = [_email_sized(Path(f)) if is_video else Path(f) for f in files]
        how = ["Reply with one word:"]
        if "a" in actions:
            how.append("   YES  - approve and schedule it")
        how += ["   SKIP - don't post anything in this slot", "   REDO - make me a different post"]
        if "a" not in actions:
            how.insert(0, "This will post automatically. To stop it,")
        text = f"{head}\n\n{body}\n\n" + "\n".join(how) + "\n\n- Your Wax Whisperer robot"
        self._send(f"[{TAG} {post_id}] {head}", text, files)

    def send_text(self, text, subject=None):
        self._send(subject or f"[{TAG}] {text.splitlines()[0][:70]}", text + "\n\n- Your Wax Whisperer robot")

    # ---------------- reading replies
    def poll(self, state):
        if not self.enabled():
            return []
        seen = state.setdefault("email_seen", [])
        events = []
        box = imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=60)
        try:
            box.login(self.user, self.pw)
            if box.select('"[Gmail]/All Mail"')[0] != "OK":     # replies to yourself skip the inbox
                box.select("INBOX")
            since = (datetime.now() - timedelta(days=10)).strftime("%d-%b-%Y")
            for crit in (f'(SINCE {since} SUBJECT "[{TAG}")', f'(SINCE {since} SUBJECT "IDEA")',
                         f'(SINCE {since} SUBJECT "PAUSE")',
                         f'(SINCE {since} SUBJECT "RESUME")', f'(SINCE {since} SUBJECT "STATUS")',
                         f'(SINCE {since} SUBJECT "AUTO")', f'(SINCE {since} SUBJECT "MANUAL")'):
                typ, data = box.search(None, crit)
                for num in (data[0].split() if typ == "OK" else []):
                    typ, raw = box.fetch(num, "(BODY.PEEK[])")
                    if typ != "OK":
                        continue
                    msg = email.message_from_bytes(raw[0][1])
                    mid = msg.get("Message-ID", "") or f"{num}"
                    if mid in seen or msg.get(ROBOT_HEADER):
                        continue
                    seen.append(mid)
                    sender = parseaddr(msg.get("From", ""))[1].lower()
                    if sender not in self.approvers:
                        continue                              # ignore anyone else
                    ev = _parse(msg)
                    if ev:
                        events.append(ev)
        finally:
            try:
                box.logout()
            except Exception:  # noqa: BLE001
                pass
        state["email_seen"] = seen[-500:]
        return events

    def ack(self, event, text):
        pass                                                  # the robot emails a short confirmation instead


def _first_line(msg) -> str:
    body = ""
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and not part.get_filename():
                body = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
                break
        if not body:
            for part in msg.walk():
                if part.get_content_type() == "text/html":
                    html = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
                    body = re.sub(r"<[^>]+>", "\n", html)
                    break
    else:
        body = msg.get_payload(decode=True).decode(msg.get_content_charset() or "utf-8", "replace")
    for line in body.splitlines():
        line = line.strip()
        if not line or line.startswith(">"):
            continue
        if re.match(r"^On .+wrote:$", line) or line.startswith("-----"):
            break
        return line.lower().strip(" .!")
    return ""


def _body_and_files(msg):
    text, files = "", []
    for part in msg.walk():
        if part.get_content_maintype() == "multipart":
            continue
        name = part.get_filename()
        if name:
            files.append((name, part.get_payload(decode=True) or b""))
        elif part.get_content_type() == "text/plain" and not text:
            text = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
    if not text:
        for part in msg.walk():
            if part.get_content_type() == "text/html":
                html = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
                text = re.sub(r"<br\s*/?>|</p>|</div>", "\n", html)
                text = re.sub(r"<[^>]+>", "", text)
                break
    keep = []
    for line in text.splitlines():
        if line.strip().startswith(">") or re.match(r"^On .+wrote:$", line.strip()):
            break
        keep.append(line)
    return "\n".join(keep), files


def _parse(msg):
    subject = msg.get("Subject", "")
    if re.match(r"^\s*(fwd?:\s*)?idea\b", subject, re.I):
        text, files = _body_and_files(msg)
        extra = re.sub(r"^\s*(fwd?:\s*)?idea\s*[:\-]?\s*", "", subject, flags=re.I)
        return {"kind": "idea", "text": (extra + "\n" + text).strip(), "attachments": files}
    word = _first_line(msg)
    if re.search(rf"\[{TAG} mode\]", subject):
        return {"kind": "mode", "answer": word} if word else None
    m = re.search(rf"\[{TAG} ([^\]]+)\]", subject)
    first = word.split()[0] if word else ""
    if m:
        post_id = m.group(1).strip()
        if word in YES or first in YES:
            return {"kind": "action", "action": "a", "post_id": post_id}
        if word in SKIP or first in SKIP:
            return {"kind": "action", "action": "s", "post_id": post_id}
        if word in REDO or first in REDO:
            return {"kind": "action", "action": "r", "post_id": post_id}
    for cmd in ("pause", "resume", "status", "auto", "manual"):
        if cmd in subject.lower().split() or (not m and first == cmd):
            return {"kind": "command", "cmd": cmd}
    return None


def _email_sized(video: Path) -> Path:
    """Gmail attachments max out at 25 MB; send a lighter preview copy of the Reel."""
    if video.stat().st_size < 15_000_000:
        return video
    out = Path(tempfile.gettempdir()) / f"preview-{video.name}"
    subprocess.run(["ffmpeg", "-y", "-i", str(video), "-vf", "scale=720:-2", "-c:v", "libx264", "-crf", "28",
                    "-preset", "veryfast", "-c:a", "aac", "-b:a", "96k", str(out)], capture_output=True)
    return out if out.exists() else video


# ====================================================================== telegram
class TelegramChannel:
    name = "telegram"

    def enabled(self):
        return telegram.enabled()

    def send_post(self, post_id, files, is_video, head, body, actions):
        telegram.send_preview(files, is_video=is_video)
        labels = {"a": "Approve", "s": "Skip", "r": "Remake"}
        telegram.send_text(f"{head}\n\n{body}", [[(labels[a], f"{a}:{post_id}") for a in actions]])

    def send_text(self, text, subject=None):
        telegram.send_text(text)

    def poll(self, state):
        chat = str(secret("TELEGRAM_CHAT_ID", required=False) or "")
        events = []
        for upd in telegram.get_updates(state["telegram_offset"]):
            state["telegram_offset"] = upd["update_id"] + 1
            cq, msg = upd.get("callback_query"), upd.get("message")
            if cq and str(cq["message"]["chat"]["id"]) == chat:
                action, _, post_id = cq["data"].partition(":")
                events.append({"kind": "action", "action": action, "post_id": post_id, "_cq": cq})
            elif msg and str(msg["chat"]["id"]) == chat:
                text = (msg.get("text") or "").strip().lower()
                for cmd in ("pause", "resume", "status"):
                    if text.startswith("/" + cmd):
                        events.append({"kind": "command", "cmd": cmd})
        return events

    def ack(self, event, text):
        cq = event.get("_cq")
        if cq:
            telegram.answer_button(cq["id"], text)
            telegram.clear_buttons(cq["message"]["message_id"])


def get(cfg=None):
    cfg = cfg or load_config()
    kind = cfg.get("approval", {}).get("channel", "email")
    return TelegramChannel() if kind == "telegram" else EmailChannel(cfg)
