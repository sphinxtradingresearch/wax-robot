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
import copy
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
YES = {"yes", "y", "approve", "approved", "ok", "okay", "yep", "yeah", "yup", "good", "post", "post it", "sure",
       "perfect", "great", "love", "lovely", "go", "absolutely", "definitely", "\U0001F44D"}
SKIP = {"skip", "no", "nope", "pass", "don't", "dont"}
REDO = {"redo", "remake", "again", "new", "another", "change"}
REVISE = {"make", "use", "swap", "replace", "more", "less", "shorter", "longer", "different", "fix", "edit",
          "switch", "add", "remove", "drop", "try", "can", "could", "please"}
REDO_PROMPT = "What should change? (leave empty for a brand-new post)"


def _note(msg) -> str:
    """Her instructions in a REDO reply, e.g. 'change calm to warm' or 'new background'."""
    text, _ = _body_and_files(msg)
    out = []
    for line in text.splitlines():
        t = line.strip()
        low = t.lower()
        if low.startswith(("cheers", "thanks", "thank you", "--", "sent from", "regards", "best,", "xo")):
            break
        if not t or low.strip(" .!") in ("redo",) or REDO_PROMPT.lower()[:20] in low:
            continue
        out.append(re.sub(r"^redo\b[\s:,\-]*", "", t, flags=re.I))
    return " ".join(x for x in out if x).strip()[:500]


# ====================================================================== email
class EmailChannel:
    name = "email"

    def __init__(self, cfg):
        self.cfg = cfg
        self.user = secret("GMAIL_ADDRESS", required=False)
        self.pw = (secret("GMAIL_APP_PASSWORD", required=False) or "").replace(" ", "")
        extra = secret("APPROVER_EMAIL", required=False)
        listed = cfg.get("approval", {}).get("approver_emails", [])
        self.approvers = {a.strip().lower() for a in ([self.user or ""] + listed + ([extra] if extra else [])) if a}
        self.to = extra or (listed[0] if listed else self.user)
        self.admin = cfg.get("approval", {}).get("admin_email") or self.user

    def alert(self, what, details="", info=False):
        """URGENT email to the admin (him) when the robot is stuck or didn't understand her.
        info=True: just letting him know, nothing to do (subject says FYI)."""
        if not self.enabled():
            print("[alert]", what, details)
            return
        msg = EmailMessage()
        msg["From"] = f"Wax Whisperer Robot <{self.user}>"
        msg["To"] = self.admin
        msg["Subject"] = (f"FYI - Wax robot: {what}" if info else f"URGENT - Wax robot: {what}")[:150]
        if not info:
            msg["X-Priority"] = "1"
            msg["Importance"] = "High"
        msg[ROBOT_HEADER] = "1"
        footer = ("Nothing for you to do - this is just to let you know." if info
                  else "The robot is waiting on you - reply to her or fix it on GitHub.")
        msg.set_content(f"{what}\n\n{details}\n\n{footer}\n- Your Wax Whisperer robot")
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as s:
            s.login(self.user, self.pw)
            s.send_message(msg)

    def enabled(self):
        return bool(self.user and self.pw)

    # ---------------- sending
    def _send(self, subject, body, files=(), html=None):
        if not self.enabled():
            print("[email off]", subject, "\n", body)
            return
        msg = EmailMessage()
        msg["From"] = f"Wax Whisperer Robot <{self.user}>"
        msg["To"] = self.to
        msg["Subject"] = subject
        msg[ROBOT_HEADER] = "1"
        msg.set_content(body)
        if html:
            msg.add_alternative(html, subtype="html")
        for f in files:
            f = Path(f)
            data = f.read_bytes()
            kind = {".mp4": ("video", "mp4"), ".mp3": ("audio", "mpeg"), ".wav": ("audio", "wav"),
                    ".png": ("image", "png")}.get(f.suffix.lower(), ("image", "jpeg"))
            msg.add_attachment(data, maintype=kind[0], subtype=kind[1], filename=f.name)
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as s:
            s.login(self.user, self.pw)
            s.send_message(msg)

    def _button(self, label, subject, color):
        from urllib.parse import quote
        body = f"{label}\n\n{REDO_PROMPT}\n\n" if label == "REDO" else label
        href = f"mailto:{self.user}?subject={quote(subject)}&body={quote(body)}"
        return (f'<a href="{href}" style="display:inline-block;margin:4px 6px 4px 0;padding:12px 18px;'
                f'border-radius:6px;background:{color};color:#ffffff;text-decoration:none;'
                f'font:bold 15px Arial,sans-serif;letter-spacing:1px">{label}</a>')

    def send_post(self, post_id, files, is_video, head, body, actions):
        import html as h
        files = [_email_sized(Path(f)) if is_video else Path(f) for f in files]
        tag = f"[{TAG} {post_id}]"
        auto = "a" not in actions
        typed = ("This will post automatically. To stop it, reply NO (or REDO for a different one)."
                 if auto else "Reply:  YES (approve)  ·  NO (don't post)  ·  REDO (make a different one)\n"
                 "Or REDO plus what to change, e.g. \"REDO change calm to warm\" or \"REDO new background\".")
        text = f"{head}\n\n{body}\n\n{typed}\n\n- Your Wax Whisperer robot"
        buttons = ("" if auto else self._button("APPROVED", f"{tag} APPROVED", "#2e7d4f")) + \
            self._button("NOT APPROVED", f"{tag} NOT APPROVED", "#9b3b3b") + \
            self._button("REDO", f"{tag} REDO", "#8a6a45")
        preview = ""
        if not is_video and files:
            preview = '<img src="cid:preview" width="360" style="display:block;border:1px solid #e4d8cc;margin:10px 0">'
        html = (f'<div style="font-family:Arial,sans-serif;color:#3a2a22;max-width:440px;font-size:14px;line-height:1.5">'
                f'<p style="font-size:16px;margin:0 0 6px"><b>{h.escape(head)}</b></p>'
                f'<p style="margin:0 0 4px">Tap one, then press <b>Send</b>:</p><div>{buttons}</div>{preview}'
                f'<p style="white-space:pre-line;margin-top:12px">{h.escape(body)}</p>'
                f'<p style="color:#8a7a70;font-size:12px">Or reply YES, NO or REDO. Want just one thing changed? '
                f'Tap REDO and write it, e.g. <i>change calm to warm</i>, <i>new background</i>, <i>make it pink</i>.<br>'
                f'- Your Wax Whisperer robot</p></div>')
        self._send_post_mail(f"{tag} {head}", text, html, files, inline=not is_video)

    def send_batch(self, batch_id, items):
        """One email with every waiting post: APPROVE ALL at the top, buttons under each post."""
        import html as h
        tag = f"[{TAG} {batch_id}]"
        need = [i for i in items if "a" in i["actions"]]
        n = len(items)
        subject = f"{tag} {n} posts ready: {items[0]['when'].split(',')[0]} to {items[-1]['when'].split(',')[0]}"
        top = (self._button(f"APPROVE ALL {len(need)}", f"{tag} APPROVED", "#2e7d4f") if need else "")
        text = [f"{n} posts are ready.", ""]
        parts, attach = [], []
        for k, it in enumerate(items):
            ptag = f"[{TAG} {it['post_id']}]"
            btns = ("" if "a" not in it["actions"] else self._button("APPROVED", f"{ptag} APPROVED", "#2e7d4f")) + \
                self._button("NOT APPROVED", f"{ptag} NOT APPROVED", "#9b3b3b") + \
                self._button("REDO", f"{ptag} REDO", "#8a6a45")
            if it["is_video"]:
                vid = _email_sized(Path(it["files"][0]), limit=7_000_000, width=540)
                name = f"{k + 1}-reel-{it['when'].split(',')[0].replace(' ', '-')}.mp4"
                attach.append((vid, name, ("video", "mp4")))
                pic = f'<p style="margin:8px 0;color:#8a6a45"><b>Reel</b> - open the attachment <b>{name}</b> to watch it.</p>'
            else:
                attach.append((Path(it["files"][0]), f"{k + 1}.jpg", ("image", "jpeg"), f"<p{k}>"))
                pic = f'<img src="cid:p{k}" width="320" style="display:block;border:1px solid #e4d8cc;margin:8px 0">'
            parts.append(f'<div style="border-top:1px solid #e4d8cc;padding:14px 0">'
                         f'<p style="font-size:15px;margin:0 0 4px"><b>{k + 1}. {h.escape(it["when"])}</b> '
                         f'<span style="color:#8a7a70">({it["format"]})</span></p>{pic}<div>{btns}</div>'
                         f'<p style="white-space:pre-line;margin-top:8px">{h.escape(it["body"])}</p></div>')
            text += [f"{k + 1}. {it['when']} ({it['format']})", it["body"], ""]
        html = (f'<div style="font-family:Arial,sans-serif;color:#3a2a22;max-width:460px;font-size:14px;line-height:1.5">'
                f'<p style="font-size:16px;margin:0 0 6px"><b>{n} posts are ready</b></p>'
                f'<p style="margin:0 0 6px">Happy with all of them? Tap once, then press <b>Send</b>:</p>{top}'
                f'<p style="color:#8a7a70;font-size:12px;margin:6px 0 0">Or answer each post with its own buttons below. '
                f'Posts you don\'t answer still need your OK before they go out.</p>{"".join(parts)}'
                f'<p style="color:#8a7a70;font-size:12px">Or reply YES to approve them all. Want one thing changed on a post? '
                f'Tap its REDO and write it, e.g. <i>change calm to warm</i>, <i>new background</i>, <i>make it pink</i>.'
                f'<br>- Your Wax Whisperer robot</p></div>')
        text += ["Reply YES to approve them all, or use the buttons in the email.", "", "- Your Wax Whisperer robot"]
        if not self.enabled():
            print("[email off]", subject, "\n", "\n".join(text))
            return
        msg = EmailMessage()
        msg["From"] = f"Wax Whisperer Robot <{self.user}>"
        msg["To"] = self.to
        msg["Subject"] = subject
        msg[ROBOT_HEADER] = "1"
        msg.set_content("\n".join(text))
        msg.add_alternative(html, subtype="html")
        for a in attach:
            data = Path(a[0]).read_bytes()
            if len(a) == 4:                              # picture shown inside the email
                msg.get_payload()[1].add_related(data, maintype="image", subtype="jpeg", cid=a[3], filename=a[1])
            else:
                msg.add_attachment(data, maintype=a[2][0], subtype=a[2][1], filename=a[1])
        self._deliver(msg, review_copy=True)

    def _deliver(self, msg, review_copy=False):
        """Sends to her; for post emails also sends a button-free COPY to config approval.review_copy_to."""
        copies = []
        if review_copy:
            for addr in self.cfg.get("approval", {}).get("review_copy_to") or []:
                c = copy.deepcopy(msg)
                del c["To"]
                c["To"] = addr
                subj = re.sub(rf"\[{TAG} [^\]]+\]\s*", "", c["Subject"])
                del c["Subject"]
                c["Subject"] = f"COPY for review (she approves): {subj}"
                for part in c.walk():
                    if part.get_content_type() == "text/html":
                        h = part.get_content()
                        h = re.sub(r'<a href="mailto:[^"]*"[^>]*>.*?</a>', "", h, flags=re.S)
                        h = h.replace("<div style=", '<p style="background:#fff3cd;padding:8px;font:13px Arial">'
                                      "<b>Review copy</b> - only she can approve, say no or redo. "
                                      "Nothing you do with this email changes the post.</p><div style=", 1)
                        part.set_content(h, subtype="html")
                    elif part.get_content_type() == "text/plain" and not part.get_filename():
                        part.set_content("REVIEW COPY - only she can approve, say no or redo.\n\n" + part.get_content())
                copies.append(c)
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=120) as s:
            s.login(self.user, self.pw)
            s.send_message(msg)
            for c in copies:
                try:
                    s.send_message(c)
                except Exception as e:  # noqa: BLE001 - a copy must never block her email
                    print("[copy failed]", e)

    def _send_post_mail(self, subject, text, html, files, inline):
        if not self.enabled():
            print("[email off]", subject, "\n", text)
            return
        msg = EmailMessage()
        msg["From"] = f"Wax Whisperer Robot <{self.user}>"
        msg["To"] = self.to
        msg["Subject"] = subject
        msg[ROBOT_HEADER] = "1"
        msg.set_content(text)
        msg.add_alternative(html, subtype="html")
        for i, f in enumerate(files):
            data = Path(f).read_bytes()
            if inline and i == 0:                       # show the picture inside the email
                msg.get_payload()[1].add_related(data, maintype="image", subtype="jpeg", cid="<preview>",
                                                 filename=Path(f).name)
            kind = ("video", "mp4") if Path(f).suffix.lower() == ".mp4" else ("image", "jpeg")
            if not (inline and i == 0):
                msg.add_attachment(data, maintype=kind[0], subtype=kind[1], filename=Path(f).name)
        self._deliver(msg, review_copy=True)

    def send_text(self, text, subject=None, buttons=None):
        import html as h
        subject = subject or f"[{TAG}] {text.splitlines()[0][:70]}"
        html = None
        if buttons:                                   # e.g. [("AUTO", "#2e7d4f"), ("KEEP 30", "#8a6a45")]
            from urllib.parse import quote
            links = "".join(
                f'<a href="mailto:{self.user}?subject={quote("Re: " + subject)}&body={quote(label)}" '
                f'style="display:inline-block;margin:4px 6px 4px 0;padding:12px 18px;border-radius:6px;'
                f'background:{color};color:#fff;text-decoration:none;font:bold 15px Arial,sans-serif">{label}</a>'
                for label, color in buttons)
            html = (f'<div style="font-family:Arial,sans-serif;color:#3a2a22;max-width:460px;font-size:14px;'
                    f'line-height:1.5"><p style="white-space:pre-line">{h.escape(text)}</p>'
                    f'<p>Tap one, then press <b>Send</b>:</p>{links}</div>')
        self._send(subject, text + "\n\n- Your Wax Whisperer robot", html=html)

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
                    if not ev and sender != (self.user or "").lower():   # from her, but nothing the robot knows
                        text, _ = _body_and_files(msg)
                        subj = msg.get("Subject", "")
                        ev = {"kind": "unknown", "subject": subj, "text": text.strip()[:1500], "from": sender,
                              "tagged": bool(re.search(rf"\[{TAG}", subj))}
                    if ev:
                        if sender == (self.user or "").lower() and ev.get("kind") == "unclear":
                            continue                              # his own odd replies: ignore
                        ev.setdefault("from", sender)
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
    first = re.sub(r"[^a-z]", "", word.split()[0]) if word else ""
    if m:
        post_id = m.group(1).strip()
        rest = subject[m.end():].strip().upper()          # a tapped button puts the answer in the subject
        if rest.startswith("NOT APPROVED") or word.startswith("not approved"):
            return {"kind": "action", "action": "s", "post_id": post_id}
        if rest.startswith("APPROVED"):
            return {"kind": "action", "action": "a", "post_id": post_id}
        if rest.startswith("REDO"):
            return {"kind": "action", "action": "r", "post_id": post_id, "note": _note(msg)}
        if word in YES or first in YES:
            return {"kind": "action", "action": "a", "post_id": post_id}
        if word in SKIP or first in SKIP:
            return {"kind": "action", "action": "s", "post_id": post_id}
        if word in REDO or first in REDO or first in REVISE:
            return {"kind": "action", "action": "r", "post_id": post_id, "note": _note(msg)}
        if "\U0001F44D" in word:
            return {"kind": "action", "action": "a", "post_id": post_id}
        if post_id not in ("mode",) and word:
            return {"kind": "unclear", "post_id": post_id, "said": word[:80]}
    # a command only counts when the SUBJECT starts with it ("PAUSE", "Re: AUTO") - never a word
    # somewhere else in a subject (e.g. another program's "AUTO TRADER" alerts in the same inbox)
    cm = re.match(r"^\s*(?:(?:re|fwd?)\s*:\s*)*(pause|resume|status|auto|manual)\b", subject, re.I)
    if cm and not m:
        return {"kind": "command", "cmd": cm.group(1).lower()}
    return None


def _email_sized(video: Path, limit: int = 15_000_000, width: int = 720) -> Path:
    """Gmail attachments max out at 25 MB; send a lighter preview copy of the Reel."""
    if video.stat().st_size < limit:
        return video
    out = Path(tempfile.gettempdir()) / f"preview-{width}-{video.name}"
    subprocess.run(["ffmpeg", "-y", "-i", str(video), "-vf", f"scale={width}:-2", "-c:v", "libx264", "-crf", "30",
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

    def send_text(self, text, subject=None, buttons=None):
        telegram.send_text(text)

    def alert(self, what, details="", info=False):
        telegram.send_text(f"URGENT: {what}\n{details[:800]}")

    def send_batch(self, batch_id, items):
        for it in items:
            self.send_post(it["post_id"], it["files"], it["is_video"], it["head"], it["body"], it["actions"])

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
