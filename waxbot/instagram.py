"""Publishes to Instagram with Meta's free Instagram API.

Default: Instagram Login (no Facebook account or Page needed).
  Secrets: IG_ACCESS_TOKEN  - Instagram user token from the Meta app dashboard ("Generate token")
           IG_USER_ID       - optional; looked up automatically
           TOKEN_KEY        - any long random phrase; used to keep the auto-renewed token encrypted
  The token lasts 60 days; the robot renews it every ~30 days and stores the new one encrypted in
  state.json (see refresh_token below), so she never has to touch it again.

Alternative (config.yaml instagram.login: "facebook"): a Facebook Page token, as made by setup_token.py.

Images and Reels must be at a public web address when they are published; the robot puts them on
the repository's GitHub Pages site for that moment (see robot.stage_due / run.py publish-staged).
"""
import base64
import hashlib
import time
from datetime import datetime, timedelta, timezone

import requests

from .config import load_config, secret

VERSION = "v25.0"


class IGError(RuntimeError):
    pass


def _login() -> str:
    """"instagram" for an Instagram Login token (starts IG...), "facebook" for a Meta business /
    system-user token (starts EAA...). "auto" (default) decides from the token itself."""
    mode = load_config().get("instagram", {}).get("login", "auto")
    if mode in ("instagram", "facebook"):
        return mode
    tok = secret("IG_ACCESS_TOKEN", required=False) or ""
    return "facebook" if tok.startswith("EAA") else "instagram"


def api() -> str:
    host = "graph.facebook.com" if _login() == "facebook" else "graph.instagram.com"
    return f"https://{host}/{VERSION}"


API = api()


def _check(r: requests.Response) -> dict:
    try:
        data = r.json()
    except ValueError:
        raise IGError(f"HTTP {r.status_code}: {r.text[:300]}")
    if r.status_code >= 400 or "error" in data:
        raise IGError(str(data.get("error", data))[:500])
    return data


# ----------------------------------------------------------------- token (auto-renewing)
_STATE = None          # set by robot.tick so the renewed token can be stored


def _fernet():
    key = secret("TOKEN_KEY", required=False)
    if not key:
        return None
    from cryptography.fernet import Fernet
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(key.encode()).digest()))


def use_state(state: dict) -> None:
    global _STATE
    _STATE = state


def token() -> str:
    f = _fernet()
    if _STATE and f and _STATE.get("ig_token_enc"):
        try:
            return f.decrypt(_STATE["ig_token_enc"].encode()).decode()
        except Exception:  # noqa: BLE001 - key changed: fall back to the secret
            pass
    return secret("IG_ACCESS_TOKEN")


def refresh_token(state: dict) -> str | None:
    """Instagram Login tokens last 60 days; renew every 30 and keep the new one encrypted."""
    if _login() == "facebook":
        return None
    f = _fernet()
    if not f:
        return "TOKEN_KEY secret missing - the Instagram token can't renew itself and expires after 60 days."
    last = state.get("ig_token_refreshed")
    if last and datetime.now(timezone.utc) - datetime.fromisoformat(last) < timedelta(days=30):
        return None
    use_state(state)
    r = requests.get("https://graph.instagram.com/refresh_access_token",
                     params={"grant_type": "ig_refresh_token", "access_token": token()}, timeout=30)
    data = _check(r)
    state["ig_token_enc"] = f.encrypt(data["access_token"].encode()).decode()
    state["ig_token_refreshed"] = datetime.now(timezone.utc).isoformat()
    return None


def _creds():
    tok = token()
    ig_id = secret("IG_USER_ID", required=False)
    if not ig_id:
        if _login() == "facebook":
            raise IGError("IG_USER_ID secret is missing: add her Instagram account ID (a long number) as a "
                          "GitHub secret named IG_USER_ID")
        ig_id = str(_check(requests.get(f"{api()}/me", params={"fields": "user_id,username", "access_token": tok},
                                        timeout=30)).get("user_id"))
    return ig_id, tok


# ----------------------------------------------------------------- publishing
def _wait_ready(container_id: str, tok: str, timeout: int = 900) -> None:
    start = time.time()
    while time.time() - start < timeout:
        data = _check(requests.get(f"{api()}/{container_id}",
                                   params={"fields": "status_code,status", "access_token": tok}, timeout=30))
        code = data.get("status_code")
        if code in ("FINISHED", "PUBLISHED"):
            return
        if code in ("ERROR", "EXPIRED"):
            raise IGError(f"Instagram could not process the media: {data.get('status')}")
        time.sleep(10)
    raise IGError("Instagram took too long to process the media")


def _publish(ig_id: str, tok: str, creation_id: str) -> str:
    return _check(requests.post(f"{api()}/{ig_id}/media_publish",
                                data={"creation_id": creation_id, "access_token": tok}, timeout=60))["id"]


def permalink(media_id: str) -> str | None:
    try:
        return _check(requests.get(f"{api()}/{media_id}", params={"fields": "permalink", "access_token": token()},
                                   timeout=30)).get("permalink")
    except Exception:  # noqa: BLE001
        return None


def _create(params: dict, ai_label: bool) -> tuple[str, str, str]:
    ig_id, tok = _creds()
    params = dict(params, access_token=tok)
    if ai_label:
        params["is_ai_generated"] = "true"
    return ig_id, tok, _check(requests.post(f"{api()}/{ig_id}/media", data=params, timeout=60))["id"]


def publish_image(image_url: str, caption: str, ai_label: bool = False) -> str:
    ig_id, tok, cid = _create({"image_url": image_url, "caption": caption}, ai_label)
    _wait_ready(cid, tok)
    return _publish(ig_id, tok, cid)


def publish_reel(video_url: str, caption: str, ai_label: bool = False) -> str:
    ig_id, tok, cid = _create({"media_type": "REELS", "video_url": video_url, "caption": caption,
                               "share_to_feed": "true"}, ai_label)
    _wait_ready(cid, tok)
    return _publish(ig_id, tok, cid)


def publish_carousel(image_urls: list[str], caption: str, ai_label: bool = False) -> str:
    ig_id, tok = _creds()
    children = [_check(requests.post(f"{api()}/{ig_id}/media", data={
        "image_url": u, "is_carousel_item": "true", "access_token": tok}, timeout=60))["id"] for u in image_urls[:10]]
    ig_id, tok, cid = _create({"media_type": "CAROUSEL", "children": ",".join(children), "caption": caption}, ai_label)
    _wait_ready(cid, tok)
    return _publish(ig_id, tok, cid)


def reach(media_id: str) -> int | None:
    """How many accounts saw a post (used to learn her best posting times)."""
    try:
        data = _check(requests.get(f"{api()}/{media_id}/insights",
                                   params={"metric": "reach", "access_token": token()}, timeout=30))
        return int(data["data"][0]["values"][0]["value"])
    except Exception:  # noqa: BLE001
        return None


# ----------------------------------------------------------------- stats
def _metric_total(ig_id, tok, metric, since, until):
    data = _check(requests.get(f"{api()}/{ig_id}/insights", params={
        "metric": metric, "period": "day", "metric_type": "total_value",
        "since": since, "until": until, "access_token": tok}, timeout=30))
    for item in data.get("data", []):
        tv = item.get("total_value") or {}
        if "value" in tv:
            return int(tv["value"])
        vals = item.get("values") or []
        if vals:
            return int(sum(v.get("value", 0) or 0 for v in vals))
    return None


def account_stats(days: int = 7) -> dict:
    """Followers plus last-N-day totals. Any number Instagram won't give is simply left out."""
    out = {}
    try:
        ig_id, tok = _creds()
    except Exception as e:  # noqa: BLE001
        print("[stats]", e)
        return out
    try:
        info = _check(requests.get(f"{api()}/{ig_id}", params={
            "fields": "followers_count,media_count", "access_token": tok}, timeout=30))
        out["followers_count"] = info.get("followers_count")
    except Exception as e:  # noqa: BLE001
        print("[stats] followers:", e)
    until = int(time.time())
    since = until - days * 86400
    for metric in ("reach", "profile_views", "website_clicks", "accounts_engaged", "follows_and_unfollows"):
        try:
            v = _metric_total(ig_id, tok, metric, since, until)
            if v is not None:
                out["follows" if metric == "follows_and_unfollows" else metric] = v
        except Exception as e:  # noqa: BLE001
            print(f"[stats] {metric}:", str(e)[:200])
    return out


def media_stats(media_id: str) -> dict:
    out = {}
    tok = token()
    for metric in ("views", "reach", "likes", "comments", "saved", "shares"):
        try:
            data = _check(requests.get(f"{api()}/{media_id}/insights",
                                       params={"metric": metric, "access_token": tok}, timeout=30))
            out[metric] = int(data["data"][0]["values"][0]["value"])
        except Exception:  # noqa: BLE001 - not every metric exists for every post type
            pass
    return out
