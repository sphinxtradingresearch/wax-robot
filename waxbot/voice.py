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
  "elevenlabs" - her voice cloned in ElevenLabs (closest to her; Starter plan ~$6/month).
            Needs GitHub secrets ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID. Nothing to install.
            Settings in config.yaml -> reels: eleven_model, eleven_stability, eleven_similarity, eleven_speed.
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


def eleven_ready() -> bool:
    import os
    return bool(os.environ.get("ELEVENLABS_API_KEY", "").strip() and os.environ.get("ELEVENLABS_VOICE_ID", "").strip())


def eleven_voice(text: str, out: Path) -> Path | None:
    """Her ElevenLabs voice. Returns a .wav (same as Chatterbox) so the rest of the robot is unchanged."""
    import os
    import re
    import subprocess
    import requests
    from .config import load_config
    if not eleven_ready():
        return None
    rc = load_config().get("reels", {})
    text = re.sub(r"\[chuckle\]", "[chuckles]", text)          # ElevenLabs' spelling of the tag
    body = {"text": text.strip(), "model_id": rc.get("eleven_model", "eleven_v4"),
            "voice_settings": {"stability": float(rc.get("eleven_stability", 0.55)),
                               "similarity_boost": float(rc.get("eleven_similarity", 0.8)),
                               "speed": float(rc.get("eleven_speed", 1.0)),
                               "use_speaker_boost": True}}
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{os.environ['ELEVENLABS_VOICE_ID'].strip()}"
    r = requests.post(url, params={"output_format": "mp3_44100_128"}, json=body, timeout=120,
                      headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"].strip(), "accept": "audio/mpeg"})
    if r.status_code != 200:
        raise RuntimeError(f"ElevenLabs said {r.status_code}: {r.text[:300]}")
    out.parent.mkdir(parents=True, exist_ok=True)
    mp3 = out.with_suffix(".mp3")
    mp3.write_bytes(r.content)
    if out.suffix.lower() == ".mp3":
        return mp3
    subprocess.run(["ffmpeg", "-y", "-i", str(mp3), "-ar", "44100", str(out)], check=True, capture_output=True)
    return out


def clone_available() -> bool:
    if eleven_ready():
        return True
    if not reference():
        return False
    import importlib.util
    return importlib.util.find_spec("chatterbox") is not None


_MODELS = {}
TAGS = ("[chuckle]", "[laugh]", "[sigh]", "[gasp]")


def _model(kind: str):
    """'turbo' (newer, more natural, understands [chuckle]) or 'classic'. Loaded once per run."""
    import torch
    device = "cuda" if torch.cuda.is_available() else "cpu"
    if kind not in _MODELS:
        if kind == "turbo":
            from chatterbox.tts_turbo import ChatterboxTurboTTS
            _MODELS[kind] = ChatterboxTurboTTS.from_pretrained(device=device)
        else:
            from chatterbox.tts import ChatterboxTTS
            _MODELS[kind] = ChatterboxTTS.from_pretrained(device=device)
    return _MODELS[kind]


def _sentences(text: str) -> list[str]:
    import re
    text = re.sub(r"\s+", " ", text or "").strip()
    parts = [p.strip() for p in re.split(r"(?<=[.!?\]])\s+(?=[A-Z\"\u201c])", text) if p.strip()]
    out = []
    for p in parts:                       # keep tiny bits ("Hair?") with the line before, so jokes flow
        if out and len(re.sub(r"\[\w+\]", "", p).split()) <= 2:
            out[-1] += " " + p
        else:
            out.append(p)
    return out


def cloned_voice(text: str, out: Path, expression: float | None = None, pace: float | None = None,
                 temperature: float | None = None, model_kind: str | None = None) -> Path | None:
    """Her AI voice, made to sound as human as possible:
      - one sentence at a time, joined with short natural pauses (a little longer after ? and !)
      - soft fades so there are no clicks, then light polish (gentle compression, a touch of room)
    config.yaml -> reels:
      voice_model: turbo | classic     turbo is newer and more natural, and can do [chuckle] / [laugh]
      voice_variety: 0.7               how much the delivery varies (both models)
      voice_expression / voice_pace    classic model only: 0.5 / 0.5 natural
      voice_room: 0.15                 0 = studio-dry, 0.3 = more 'in a room'
    """
    import random
    import re
    import subprocess
    import tempfile
    from .config import load_config
    rc = load_config().get("reels", {})
    kind = (model_kind or rc.get("voice_model", "turbo")).lower()
    expression = float(expression if expression is not None else rc.get("voice_expression", 0.5))
    pace = float(pace if pace is not None else rc.get("voice_pace", 0.5))
    temperature = float(temperature if temperature is not None else rc.get("voice_variety", 0.7))
    room = float(rc.get("voice_room", 0.15))
    ref = reference()
    if not ref:
        return None
    try:
        import torch
        import torchaudio as ta
        try:
            model = _model(kind)
        except Exception as e:  # noqa: BLE001 - turbo unavailable: fall back to the classic model
            print(f"[voice] {kind} model unavailable ({e}); using classic")
            kind = "classic"
            model = _model(kind)
    except ImportError:
        return None
    rnd = random.Random(hash(text) & 0xFFFF)
    sr = model.sr
    pieces = []
    for i, sentence in enumerate(_sentences(text)):
        if kind != "turbo":
            for t in TAGS:                              # only Turbo understands these
                sentence = sentence.replace(t, "")
        if kind == "turbo":
            wav = model.generate(sentence, audio_prompt_path=str(ref), temperature=temperature, top_p=0.95,
                                 repetition_penalty=1.2)
        else:
            wav = model.generate(sentence, audio_prompt_path=str(ref), exaggeration=expression,
                                 cfg_weight=pace, temperature=temperature)
        wav = wav.reshape(1, -1).float()
        fade = int(sr * 0.015)                          # soft edges: no clicks between sentences
        if wav.shape[1] > 2 * fade:
            ramp = torch.linspace(0, 1, fade)
            wav[0, :fade] *= ramp
            wav[0, -fade:] *= ramp.flip(0)
        pieces.append(wav)
        gap = rnd.uniform(0.38, 0.6) if re.search(r"[?!]\W*$", sentence) else rnd.uniform(0.25, 0.42)
        pieces.append(torch.zeros(1, int(sr * gap)))
    if not pieces:
        return None
    joined = torch.cat(pieces[:-1] or pieces, dim=1)
    out.parent.mkdir(parents=True, exist_ok=True)
    raw = Path(tempfile.gettempdir()) / f"raw-{out.stem}.wav"
    ta.save(str(raw), joined, sr)
    chain = ["highpass=f=70", "acompressor=threshold=-20dB:ratio=2.5:attack=15:release=200:makeup=2"]
    if room > 0:
        chain.append(f"aecho=0.85:0.6:28|47:{room * 0.35:.3f}|{room * 0.2:.3f}")
    chain.append("loudnorm=I=-16:TP=-1.5:LRA=11")
    r = subprocess.run(["ffmpeg", "-y", "-i", str(raw), "-af", ",".join(chain), "-ar", str(sr), str(out)],
                       capture_output=True)
    if r.returncode != 0 or not out.exists():
        raw.replace(out)                               # polish failed: keep the plain version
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
    if mode in ("clone", "elevenlabs") and post.get("voice") == "clone":
        out = GENERATED / f"{post['id']}.wav"
        if out.exists():
            return out, True
        if mode == "elevenlabs" or eleven_ready():
            f = eleven_voice(words.get("voiceover") or f"{words.get('h1', '')} {words.get('h2', '')}", out)
            return f, f is not None
        f = cloned_voice(words.get("voiceover") or f"{words.get('h1', '')} {words.get('h2', '')}", out)
        return f, f is not None
    return None, False
