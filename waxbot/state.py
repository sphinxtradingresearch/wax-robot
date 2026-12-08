"""The robot's memory: a JSON file committed back to the repository after each run."""
import json

from .config import ROOT

STATE_FILE = ROOT / "state.json"

DEFAULT = {
    "approved_count": 0,      # posts she has approved by hand
    "decisions": [],          # her YES/SKIP/REDO answers on posts that needed approval
    "mode": "approval",       # "approval" (she approves every post) or "auto"
    "mode_question_open": False,
    "next_checkin": None,     # when to ask again if she chose to keep approving
    "paused": False,
    "telegram_offset": 0,
    "posts": [],              # every post the robot has made
    "used_ideas": [],         # idea ids in the order used
    "slot_overrides": {},     # slot index -> new "HH:MM" chosen by the learning step
    "last_learn": None,
    "notes": [],
}


def load() -> dict:
    if STATE_FILE.exists():
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        for k, v in DEFAULT.items():
            data.setdefault(k, v)
        return data
    return json.loads(json.dumps(DEFAULT))


def save(state: dict) -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def find_post(state: dict, post_id: str) -> dict | None:
    return next((p for p in state["posts"] if p["id"] == post_id), None)


def auto_mode(state: dict, cfg: dict) -> bool:
    return state.get("mode") == "auto"


def approval_stats(state: dict, cfg: dict) -> tuple[int, float]:
    """(number of her decisions counted, share that were YES) over the last N decisions."""
    n = cfg["approval"].get("auto_after_posts", 50)
    last = state.get("decisions", [])[-n:]
    if not last:
        return 0, 0.0
    return len(last), sum(1 for d in last if d["action"] == "a") / len(last)
