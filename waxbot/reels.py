"""Builds a 9:16 Reel (1080x1920, 30 fps) from branded scenes, her photos and/or her real clips,
with optional music and voiceover. Uses ffmpeg (free)."""
import random
import subprocess
from pathlib import Path



from . import graphics
from .config import ROOT

W, H, FPS = 1080, 1920, 30
CLIP_EXT = {".mp4", ".mov", ".m4v"}
AUDIO_EXT = {".mp3", ".m4a", ".wav", ".aac", ".ogg"}


def _run(cmd: list[str]) -> None:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError("ffmpeg failed:\n" + res.stderr[-1500:])


def _duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True)
    try:
        return float(out.stdout.strip())
    except ValueError:
        return 0.0


def _has_audio(path: Path) -> bool:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
                          "stream=index", "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    return bool(out.stdout.strip())


def list_clips(folder: str | None) -> list[Path]:
    if not folder:
        return []
    d = ROOT / "clips" / folder
    return sorted(p for p in d.glob("*") if p.suffix.lower() in CLIP_EXT) if d.exists() else []


def _overlay_png(text: str, cfg: dict, out: Path) -> Path:
    """Reel-style hook text placed over the opening seconds of her real clip."""
    from . import reelstyle
    reelstyle.overlay("hook", text, cfg, (W, H)).save(out)
    return out


def _image_segment(bg: Path, seconds: float, out: Path, rnd: random.Random, text_png: Path | None = None) -> Path:
    """Slow zoom on the background; text pops in (fade + slide up) after 0.15 s."""
    frames = int(seconds * FPS)
    zoom = rnd.choice(["min(zoom+0.0009,1.12)", "max(1.12-0.0009*on,1.0)"])
    fc = (f"[0:v]scale={W * 2}:{H * 2},zoompan=z='{zoom}':d={frames}:"
          f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps={FPS}[bg]")
    cmd = ["ffmpeg", "-y", "-loop", "1", "-i", str(bg)]
    if text_png:
        cmd += ["-loop", "1", "-i", str(text_png)]
        fc += (";[1:v]format=rgba,fade=t=in:st=0.15:d=0.3:alpha=1[tx];"
               "[bg][tx]overlay=x=0:y='max(0,70*(1-max(0,t-0.15)/0.3))':shortest=1,format=yuv420p[v]")
    else:
        fc += ";[bg]format=yuv420p[v]"
    n_in = 2 if text_png else 1
    cmd += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-filter_complex", fc, "-map", "[v]", "-map", f"{n_in}:a", "-t", f"{seconds:.2f}", "-r", str(FPS),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", str(out)]
    _run(cmd)
    return out


def _clip_segment(clip: Path, overlay: Path, max_seconds: float, out: Path) -> Path:
    seconds = min(max_seconds, _duration(clip) or max_seconds)
    vf = (f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS}[v];"
          f"[v][1:v]overlay=0:0:enable='lt(t,3.5)',format=yuv420p[vo]")
    audio_in = ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
    cmd = ["ffmpeg", "-y", "-i", str(clip), "-i", str(overlay)]
    if _has_audio(clip):
        cmd += ["-filter_complex", vf + ";[0:a]aresample=48000,aformat=channel_layouts=stereo[ao]",
                "-map", "[vo]", "-map", "[ao]"]
    else:
        cmd += audio_in + ["-filter_complex", vf, "-map", "[vo]", "-map", "2:a", "-shortest"]
    cmd += ["-t", f"{seconds:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-c:a", "aac", str(out)]
    _run(cmd)
    return out


def pick_media(idea: dict, n_scenes: int, recently_used: list[str], rnd: random.Random) -> dict:
    """Choose photos, an opening clip and a music track once, so the same Reel can be
    rebuilt identically later (videos are not stored in the repository)."""
    clips_all = list_clips(idea.get("clip"))
    clips = [c for c in clips_all if c.name not in recently_used] or clips_all
    photos = graphics.choose_photos(idea.get("photo"), n_scenes, recently_used)
    auto = {}
    if not photos and not clips:
        from . import photosource
        photos, auto = photosource.fetch(idea, n_scenes, rnd)
    music = sorted(p for p in (ROOT / "music").glob("*") if p.suffix.lower() in AUDIO_EXT)
    return {
        "clip": str(rnd.choice(clips).relative_to(ROOT)) if clips else None,
        "photos": [str(p.relative_to(ROOT)) if Path(p).is_absolute() else str(p) for p in photos],
        "music": str(rnd.choice(music).relative_to(ROOT)) if music else None,
        "source": auto.get("source", "own" if photos or clips else "design"),
        "ai_images": auto.get("source") == "ai",
    }


def build_reel(post: dict, cfg: dict, workdir: Path, voice_file: Path | None = None) -> Path:
    workdir.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(post["seed"])
    words, media = post["words"], post["media"]
    per = float(cfg["reels"]["seconds_per_scene"])
    texts = [words["hook"]] + words["slides"] + [cfg["business"]["booking_cta"]]
    kinds = ["cover"] + ["slide"] * len(words["slides"]) + ["cta"]
    if voice_file and voice_file.exists():   # stretch scenes so the voice fits
        per = max(per, (_duration(voice_file) + 0.8) / len(texts))

    photos = [ROOT / p for p in media["photos"] if (ROOT / p).exists()]
    clip = ROOT / media["clip"] if media.get("clip") and (ROOT / media["clip"]).exists() else None
    segments = []
    for i, (text, kind) in enumerate(zip(texts, kinds)):
        seg = workdir / f"seg{i:02d}.mp4"
        if i == 0 and clip:                   # her real clip opens the reel with the hook on top
            _clip_segment(clip, _overlay_png(text, cfg, workdir / "overlay.png"), 9.0, seg)
        else:
            from . import reelstyle
            photo = photos[i % len(photos)] if photos else None
            k = {"cover": "hook", "slide": "tip", "cta": "cta"}[kind]
            bg = workdir / f"bg{i:02d}.png"
            reelstyle.background(cfg, (W, H), post["seed"] + i, photo).save(bg)
            tx = workdir / f"tx{i:02d}.png"
            reelstyle.overlay(k, text, cfg, (W, H), step=(i, len(words["slides"])) if k == "tip" else None).save(tx)
            secs = per * (1.4 if k == "cta" else 1.0)
            _image_segment(bg, secs, seg, rnd, tx)
        segments.append(seg)

    listing = workdir / "list.txt"
    listing.write_text("".join(f"file '{s.name}'\n" for s in segments))
    joined = workdir / "joined.mp4"
    _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(joined)])

    total = _duration(joined)
    inputs, mix, n, labels = ["-i", str(joined)], ["[0:a]volume=1.0[a0]"], 1, ["[a0]"]
    music = ROOT / media["music"] if media.get("music") and (ROOT / media["music"]).exists() else None
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        vol = cfg["reels"]["music_volume"] * (0.5 if voice_file else 1.0)
        mix.append(f"[{n}:a]volume={vol},afade=t=out:st={max(0, total - 1.2):.2f}:d=1.2[a{n}]")
        labels.append(f"[a{n}]")
        n += 1
    if voice_file and voice_file.exists():
        inputs += ["-i", str(voice_file)]
        mix.append(f"[{n}:a]adelay=400|400,volume=1.4[a{n}]")
        labels.append(f"[a{n}]")
        n += 1
    out = workdir / f"{post['id']}.mp4"
    graph = ";".join(mix) + f";{''.join(labels)}amix=inputs={len(labels)}:duration=first:normalize=0[aout]"
    _run(["ffmpeg", "-y", *inputs, "-filter_complex", graph, "-map", "0:v", "-map", "[aout]",
          "-t", f"{total:.2f}", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
          "-movflags", "+faststart", str(out)])
    return out
