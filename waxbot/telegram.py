"""Approval on her phone through a free Telegram bot.

Secrets: TELEGRAM_BOT_TOKEN (from @BotFather) and TELEGRAM_CHAT_ID (her chat id; see README).
"""
import json
from pathlib import Path

import requests

from .config import secret


def _url(method: str) -> str:
    return f"https://api.telegram.org/bot{secret('TELEGRAM_BOT_TOKEN')}/{method}"


def _chat() -> str:
    return secret("TELEGRAM_CHAT_ID")


def enabled() -> bool:
    return bool(secret("TELEGRAM_BOT_TOKEN", required=False) and secret("TELEGRAM_CHAT_ID", required=False))


def send_text(text: str, buttons: list[list[tuple[str, str]]] | None = None) -> int | None:
    if not enabled():
        print("[telegram off]", text)
        return None
    payload = {"chat_id": _chat(), "text": text[:4000], "disable_web_page_preview": True}
    if buttons:
        payload["reply_markup"] = json.dumps({"inline_keyboard": [
            [{"text": t, "callback_data": d} for t, d in row] for row in buttons]})
    r = requests.post(_url("sendMessage"), data=payload, timeout=30)
    return r.json().get("result", {}).get("message_id")


def send_preview(files: list[Path], is_video: bool) -> None:
    if not enabled():
        return
    if is_video:
        with open(files[0], "rb") as f:
            requests.post(_url("sendVideo"), data={"chat_id": _chat(), "supports_streaming": "true"},
                          files={"video": f}, timeout=300)
        return
    if len(files) == 1:
        with open(files[0], "rb") as f:
            requests.post(_url("sendPhoto"), data={"chat_id": _chat()}, files={"photo": f}, timeout=120)
        return
    media, handles = [], {}
    for i, p in enumerate(files[:10]):
        handles[f"f{i}"] = open(p, "rb")
        media.append({"type": "photo", "media": f"attach://f{i}"})
    try:
        requests.post(_url("sendMediaGroup"), data={"chat_id": _chat(), "media": json.dumps(media)},
                      files=handles, timeout=300)
    finally:
        for h in handles.values():
            h.close()


def get_updates(offset: int) -> list[dict]:
    if not enabled():
        return []
    r = requests.get(_url("getUpdates"), params={"offset": offset, "timeout": 0,
                                                  "allowed_updates": json.dumps(["message", "callback_query"])},
                     timeout=30)
    return r.json().get("result", [])


def answer_button(callback_id: str, text: str) -> None:
    if enabled():
        requests.post(_url("answerCallbackQuery"), data={"callback_query_id": callback_id, "text": text}, timeout=30)


def clear_buttons(message_id: int) -> None:
    if enabled() and message_id:
        requests.post(_url("editMessageReplyMarkup"), data={"chat_id": _chat(), "message_id": message_id,
                                                             "reply_markup": json.dumps({"inline_keyboard": []})},
                      timeout=30)
