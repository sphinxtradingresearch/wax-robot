"""Talking videos from a script: her face (Gemini Omni, from her FACE photos) in spa scenes,
speaking the script in her own voice (ElevenLabs), joined into one vertical Reel.

  script -> split into short lines (one scene each, ~4-8 seconds)
         -> Gemini Omni films her saying each line in a different scene (lips match its AI voice)
         -> her voice, two ways, so you can compare:
              A "voice changer": ElevenLabs turns the AI voice into hers - same timing, lips match
              B "same script":  ElevenLabs reads the same line in her voice, laid where the AI voice spoke
         -> brand on top + caption under her, scenes joined into one Reel

Cost: about $0.10 per second of video (Gemini) + a few cents of ElevenLabs credits.
"""
import json
import re
import subprocess
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont

from . import facevideo, voice
from .config import secret

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "fonts"
W, H = 720, 1280

LOOK = ("Warm, soft, flattering light like a luxury spa; cream, gold and soft blush tones; shallow depth of "
        "field; realistic vertical phone video. She looks into the camera and talks directly to the viewer "
        "with natural lip movement and a warm, friendly expression. Natural skin and realistic hands. "
        "No text on screen, no music.")

SCENES = [
    "She opens the glass front door of her bright, elegant waxing studio and welcomes the viewer in with a warm smile.",
    "She stands at her treatment station wearing black nitrile gloves, slowly stirring warm golden wax in a small "
    "wax warmer, then looks up at the camera.",
    "She sits on the edge of a crisp white-linen treatment bed in a softly lit spa room with candles and eucalyptus.",
    "She stands at a cream reception desk with a small plant and gold accents, smiling at the camera.",
    "She stands beside a shelf of neatly arranged skincare bottles and folded white towels in a calm spa room.",
]


# ------------------------------------------------------------------ script
def split_script(script: str, max_scenes: int = 4, max_words: int = 18) -> list[str]:
    """Short spoken lines, one per scene. Sentences are kept whole; tiny ones are merged."""
    text = re.sub(r"\s+", " ", script).strip()
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    lines: list[str] = []
    for s in sentences:
        if lines and len(lines[-1].split()) + len(s.split()) <= max_words and len(lines[-1].split()) < 7:
            lines[-1] += " " + s
        else:
            lines.append(s)
    while len(lines) > max_scenes:                  # too many: join the two shortest neighbours
        i = min(range(len(lines) - 1), key=lambda k: len(lines[k].split()) + len(lines[k + 1].split()))
        lines[i:i + 2] = [lines[i] + " " + lines[i + 1]]
    return lines


# ------------------------------------------------------------------ audio helpers
def _run(*cmd):
    subprocess.run([str(c) for c in cmd], check=True, capture_output=True)


def duration(f: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def speech_span(clip: Path) -> tuple[float, float]:
    """(start, end) of the longest stretch of sound - the spoken line (door clicks etc. are short)."""
    r = subprocess.run(["ffmpeg", "-i", str(clip), "-af", "silencedetect=noise=-32dB:d=0.25", "-f", "null", "-"],
                       capture_output=True, text=True)
    total = duration(clip) or 8.0
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    sounds, pos = [], 0.0
    for st, en in zip(starts, ends + [total] * (len(starts) - len(ends))):
        if st - pos > 0.05:
            sounds.append((pos, st))
        pos = en
    if total - pos > 0.05:
        sounds.append((pos, total))
    return max(sounds, key=lambda x: x[1] - x[0]) if sounds else (0.4, total - 0.4)


def trim(audio: Path, out: Path) -> Path:
    """Cut the silence before and after the spoken line, so timing math uses only the speech."""
    f = "silenceremove=start_periods=1:start_threshold=-40dB:start_silence=0.03"
    _run("ffmpeg", "-y", "-i", audio, "-af", f"{f},areverse,{f},areverse", out)
    return out


def voice_changer(audio_in: Path, out: Path) -> Path:
    """ElevenLabs Voice Changer: same words and timing, her voice."""
    vid = secret("ELEVENLABS_VOICE_ID").strip()
    settings = json.dumps({"stability": 0.5, "similarity_boost": 0.85})
    with open(audio_in, "rb") as fh:
        blob = fh.read()
    last = None
    for url in (f"https://api.elevenlabs.io/v1/speech-to-speech/{vid}",
                f"https://api.elevenlabs.io/v1/voice-changer/{vid}"):
        r = requests.post(url, params={"output_format": "mp3_44100_128"},
                          headers={"xi-api-key": secret("ELEVENLABS_API_KEY").strip()},
                          files={"audio": ("line.wav", blob, "audio/wav")},
                          data={"model_id": "eleven_multilingual_sts_v2", "voice_settings": settings,
                                "remove_background_noise": "true"}, timeout=180)
        if r.status_code == 200:
            out.write_bytes(r.content)
            return out
        last = f"{r.status_code}: {r.text[:300]}"
        if r.status_code != 404:
            break
    raise RuntimeError(f"ElevenLabs voice changer said {last}")


# ------------------------------------------------------------------ picture helpers
def _font(name: str, size: int):
    try:
        return ImageFont.truetype(str(FONTS / name), size)
    except OSError:
        return ImageFont.load_default()


def _wrap(draw, text, font, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= width:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def overlay_png(caption: str, out: Path) -> Path:
    """Transparent 720x1280 layer: THE WAX WHISPERER on top, the spoken line as a caption lower down."""
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # soft dark veil top and bottom so white text reads on any scene
    for y in range(170):
        d.line([(0, y), (W, y)], fill=(0, 0, 0, int(120 * (1 - y / 170))))
    for y in range(H - 380, H):
        d.line([(0, y), (W, y)], fill=(0, 0, 0, int(150 * (y - (H - 380)) / 380)))
    brand = _font("heading.ttf", 46)
    t = "THE WAX WHISPERER"
    d.text(((W - d.textlength(t, font=brand)) / 2, 58), t, font=brand, fill=(255, 255, 255, 245))
    f = _font("body.ttf", 38)
    lines = _wrap(d, caption, f, W - 110)
    y = H - 150 - 50 * len(lines)
    for ln in lines:
        x = (W - d.textlength(ln, font=f)) / 2
        d.text((x + 2, y + 2), ln, font=f, fill=(0, 0, 0, 160))
        d.text((x, y), ln, font=f, fill=(255, 255, 255, 250))
        y += 50
    im.save(out)
    return out


def finish_scene(clip: Path, voice_audio: Path, caption: str, out: Path, at: float = 0.0, tempo: float = 1.0) -> Path:
    """Scene with her voice (AI voice removed), brand + caption, normalized for joining."""
    png = overlay_png(caption, out.with_suffix(".png"))
    ms = int(at * 1000)
    a = f"[1:a]{'atempo=%.3f,' % tempo if abs(tempo - 1) > 0.01 else ''}adelay={ms}|{ms},volume=1.6,apad[a]"
    _run("ffmpeg", "-y", "-i", clip, "-i", voice_audio, "-i", png, "-filter_complex",
         f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps=30[v0];"
         f"[v0][2:v]overlay=0:0[v];{a}",
         "-map", "[v]", "-map", "[a]", "-t", f"{duration(clip):.2f}", "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "160k", out)
    return out


def join(scenes: list[Path], out: Path) -> Path:
    inputs, chain = [], ""
    for i, s in enumerate(scenes):
        inputs += ["-i", s]
        chain += f"[{i}:v][{i}:a]"
    _run("ffmpeg", "-y", *inputs, "-filter_complex", f"{chain}concat=n={len(scenes)}:v=1:a=1[v][a]",
         "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out)
    return out


# ------------------------------------------------------------------ the whole thing
def make_talk_video(script: str, refs: list[bytes], work: Path, max_scenes: int = 4,
                    avoid: str = "necklaces or jewelry", log=print) -> dict:
    """Returns {"lines": [...], "A": path or None, "B": path or None, "raw": [clips], "notes": [...]}."""
    work.mkdir(parents=True, exist_ok=True)
    lines = split_script(script, max_scenes=max_scenes)
    notes, raw, a_scenes, b_scenes = [], [], [], []
    for i, line in enumerate(lines):
        scene = SCENES[i % len(SCENES)]
        prompt = (f"{scene} {LOOK} She says, clearly and warmly, in English: \"{line}\" "
                  f"Then she smiles. About {max(4, min(8, round(len(line.split()) / 2.4) + 2))} seconds long.")
        try:
            clip = facevideo.make_clip(prompt, refs, work / f"scene {i + 1} - original.mp4", avoid=avoid)
        except Exception as e:  # noqa: BLE001
            notes.append(f"Scene {i + 1}: Gemini could not make it - {str(e)[:250]}")
            continue
        raw.append(clip)
        at, end = speech_span(clip)
        log(f"scene {i + 1}: {duration(clip):.1f}s, AI voice {at:.2f}-{end:.2f}s")
        # A: voice changer on the clip's own speech (same timing as the lips)
        try:
            wav = work / f"scene {i + 1} ai voice.wav"
            _run("ffmpeg", "-y", "-i", clip, "-vn", "-ac", "1", "-ar", "44100", wav)
            hers = voice_changer(wav, work / f"scene {i + 1} A.mp3")
            a_scenes.append(finish_scene(clip, hers, line, work / f"scene {i + 1} A.mp4"))
        except Exception as e:  # noqa: BLE001
            notes.append(f"Scene {i + 1}, version A (voice changer): failed - {str(e)[:250]}")
        # B: ElevenLabs reads the same script line, placed where the AI voice spoke
        try:
            tts = trim(voice.eleven_voice(line, work / f"scene {i + 1} B raw.wav"), work / f"scene {i + 1} B.wav")
            spoken, room = duration(tts), max(end - at, 0.5)
            tempo = min(1.15, spoken / room) if spoken > room + 0.25 else 1.0
            b_scenes.append(finish_scene(clip, tts, line, work / f"scene {i + 1} B.mp4", at=max(at - 0.05, 0),
                                         tempo=tempo))
            if tempo > 1.0:
                notes.append(f"Scene {i + 1}, version B: her line was sped up {round((tempo - 1) * 100)}% to fit the lips")
        except Exception as e:  # noqa: BLE001
            notes.append(f"Scene {i + 1}, version B (same script): failed - {str(e)[:250]}")
    res = {"lines": lines, "raw": raw, "notes": notes, "A": None, "B": None}
    if a_scenes and len(a_scenes) == len(raw):
        res["A"] = join(a_scenes, work / "Talk video A - voice changer.mp4")
    if b_scenes and len(b_scenes) == len(raw):
        res["B"] = join(b_scenes, work / "Talk video B - same script.mp4")
    return res
