"""Loads config.yaml and secrets (environment variables)."""
import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def load_config(path: Path = ROOT / "config.yaml") -> dict:
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    cfg["_root"] = ROOT
    return cfg


def secret(name: str, required: bool = True) -> str | None:
    value = os.environ.get(name, "").strip()
    if required and not value:
        raise RuntimeError(f"Missing secret {name}. Add it under GitHub > Settings > Secrets > Actions.")
    return value or None


def font_path(cfg: dict, kind: str) -> str:
    """Brand font if present, otherwise a font that ships with Linux."""
    wanted = ROOT / cfg["brand"][f"font_{kind}"]
    if wanted.exists():
        return str(wanted)
    fallbacks = {
        "heading": ["/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
                    "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf"],
        "body": ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                 "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"],
    }
    for f in fallbacks[kind]:
        if Path(f).exists():
            return f
    raise RuntimeError("No font found. Put a .ttf file in the fonts/ folder.")
