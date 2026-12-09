"""Optional voiceover for Reels.

reels.voiceover in config.yaml:
  "off"   - music only
  "files" - she records her own voice once per idea: voice/<idea-id>.wav (or .m4a/.mp3)
  "clone" - her AI-cloned voice made with Chatterbox (MIT licence, free). Needs
            voice/reference.wav: 10-20 seconds of her talking clearly in a quiet room.
            On GitHub the workflow installs Chatterbox only on runs that make a new Reel
            (a few minutes on GitHub's computers, still free). reels.voiceover_share sets how many
            Reels get her voice. Every clip it makes carries an inaudible watermark, and the post
            gets Instagram's "AI info" label.
"""
from pathlib import Path

from .config import ROOT

VOICE_DIR = ROOT / "voice"


def recorded_file(idea_id: str) -> Path | None:
    for ext in (".wav", ".m4a", ".mp3"):
        p = VOICE_DIR / f"{idea_id}{ext}"
        if p.exists():
            return p
    return None


GENERATED = VOICE_DIR / "generated"


def reference() -> Path | None:
    """Her voice sample: voice/reference.wav, or a phone memo (.m4a/.mp3) converted automatically."""
    wav = VOICE_DIR / "reference.wav"
    if wav.exists():
        return wav
    for ext in (".m4a", ".mp3", ".aac", ".ogg"):
        src = VOICE_DIR / f"reference{ext}"
        if src.exists():
            import subprocess
            subprocess.run(["ffmpeg", "-y", "-i", str(src), "-af",       # trim silence at the start, max 30 s
                            "silenceremove=start_periods=1:start_threshold=-45dB", "-t", "30",
                            "-ac", "1", "-ar", "24000", str(wav)], capture_output=True)
            return wav if wav.exists() else None
    return None


def clone_available() -> bool:
    if not reference():
        return False
    import importlib.util
    return importlib.util.find_spec("chatterbox") is not None


_MODEL = None


def cloned_voice(text: str, out: Path, expression: float | None = None, pace: float | None = None,
                 temperature: float | None = None) -> Path | None:
    """expression: 0.25 flat ... 0.5 natural ... 0.8 lively ... 1.0+ very animated.
    pace (cfg_weight): lower = more relaxed, expressive delivery (0.3), higher = steadier (0.5).
    Defaults come from config.yaml -> reels: voice_expression / voice_pace / voice_variety."""
    global _MODEL
    from .config import load_config
    rc = load_config().get("reels", {})
    expression = float(expression if expression is not None else rc.get("voice_expression", 0.75))
    pace = float(pace if pace is not None else rc.get("voice_pace", 0.3))
    temperature = float(temperature if temperature is not None else rc.get("voice_variety", 0.85))
    ref = reference()
    if not ref:
        return None
    try:
        import torch
        import torchaudio as ta
        from chatterbox.tts import ChatterboxTTS
    except ImportError:
        return None
    device = "cuda" if torch.cuda.is_available() else "cpu"
    if _MODEL is None:
        _MODEL = ChatterboxTTS.from_pretrained(device=device)
    model = _MODEL
    wav = model.generate(text, audio_prompt_path=str(ref), exaggeration=expression, cfg_weight=pace,
                         temperature=temperature)
    out.parent.mkdir(parents=True, exist_ok=True)
    ta.save(str(out), wav, model.sr)
    return out


def voice_for(post: dict, idea: dict, words: dict, cfg: dict, workdir: Path) -> tuple[Path | None, bool]:
    """Returns (audio file or None, True if it is her AI-cloned voice).
    A cloned voiceover is made once, when the post is created, and kept in voice/generated/ so the
    preview she approves and the Reel that gets posted sound exactly the same."""
    if post.get("media", {}).get("clip_has_voice"):
        return None, False                       # her own video already has her talking
    mode = str(cfg["reels"].get("voiceover", "off")).lower()
    if mode == "files":
        return recorded_file(idea["id"]), False
    if mode == "clone" and post.get("voice") == "clone":
        out = GENERATED / f"{post['id']}.wav"
        if out.exists():
            return out, True
        f = cloned_voice(words.get("voiceover") or f"{words.get('h1', '')} {words.get('h2', '')}", out)
        return f, f is not None
    return None, False
