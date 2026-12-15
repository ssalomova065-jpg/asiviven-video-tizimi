"""FFmpeg bilan videoni yig'ish (1920x1080, 30 fps)."""
from __future__ import annotations

import random
import subprocess
from pathlib import Path

W, H, FPS = 1920, 1080, 30
X264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-r", str(FPS)]
SUB_STYLE = ("FontName=DejaVu Sans,FontSize=20,Bold=1,PrimaryColour=&H00FFFFFF,"
             "OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=0,MarginV=40")
FALLBACK_COLORS = ["0x10202c", "0x1c2833", "0x22313f", "0x2c3e50"]


def run(cmd: list[str], cwd: Path | None = None) -> None:
    res = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError("FFmpeg xatosi:\n" + " ".join(cmd) + "\n" + res.stderr[-2000:])


def probe_duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True)
    try:
        return float(out.stdout.strip())
    except ValueError:
        return 0.0


def clip_from_video(src: Path, dur: float, out: Path) -> None:
    vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
          f"fps={FPS},setsar=1,eq=saturation=0.9")
    run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(src), "-t", f"{dur:.3f}",
         "-vf", vf, "-an", *X264, str(out)])


def clip_from_photo(src: Path, dur: float, out: Path) -> None:
    """Rasmdan sekin harakatli klip (Ken Burns): yaqinlashish, uzoqlashish yoki yon tomonga siljish."""
    frames = max(1, int(round(dur * FPS)))
    n = max(1, frames - 1)
    zmax = 1.15
    move = random.choices(["in", "out", "left", "right"], weights=[4, 2, 2, 2])[0]
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if move == "in":
        z, x, y = f"1+{zmax - 1:.3f}*on/{n}", cx, cy
    elif move == "out":
        z, x, y = f"{zmax:.3f}-{zmax - 1:.3f}*on/{n}", cx, cy
    elif move == "left":
        z, x, y = f"{zmax:.3f}", f"(iw-iw/zoom)*on/{n}", cy
    else:
        z, x, y = f"{zmax:.3f}", f"(iw-iw/zoom)*(1-on/{n})", cy
    # 1.5x kattalashtirib keyin zoompan qilish titrashni kamaytiradi
    vf = (f"scale={W * 3 // 2}:{H * 3 // 2}:force_original_aspect_ratio=increase,"
          f"crop={W * 3 // 2}:{H * 3 // 2},"
          f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={W}x{H}:fps={FPS},"
          f"setsar=1")
    run(["ffmpeg", "-y", "-i", str(src), "-vf", vf, "-frames:v", str(frames), *X264, str(out)])


def clip_color(dur: float, out: Path) -> None:
    color = random.choice(FALLBACK_COLORS)
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c={color}:s={W}x{H}:r={FPS}",
         "-t", f"{dur:.3f}", *X264, str(out)])


def make_clip(media: tuple | None, dur: float, out: Path) -> None:
    try:
        if media is None:
            clip_color(dur, out)
        elif media[1] == "video":
            clip_from_video(media[0], dur, out)
        else:
            clip_from_photo(media[0], dur, out)
    except RuntimeError as e:
        print(f"    klip chiqmadi, rangli fon qo'yaman: {str(e)[:200]}")
        clip_color(dur, out)


def concat(clips: list[Path], out: Path) -> None:
    lst = out.with_suffix(".txt")
    lst.write_text("".join(f"file '{c.resolve()}'\n" for c in clips), encoding="utf-8")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)])


def pick_music(music_dir: Path) -> Path | None:
    files = [p for p in music_dir.glob("*") if p.suffix.lower() in (".mp3", ".m4a", ".wav", ".ogg")]
    return random.choice(files) if files else None


def mux(body: Path, narration: Path, out: Path, music: Path | None, music_volume: float = 0.07) -> None:
    if music:
        cmd = ["ffmpeg", "-y", "-i", str(body), "-i", str(narration), "-stream_loop", "-1", "-i", str(music),
               "-filter_complex",
               f"[2:a]volume={music_volume}[m];[1:a][m]amix=inputs=2:duration=first:dropout_transition=0,"
               f"loudnorm=I=-16:TP=-1.5:LRA=11[a]",
               "-map", "0:v", "-map", "[a]"]
    else:
        cmd = ["ffmpeg", "-y", "-i", str(body), "-i", str(narration),
               "-filter_complex", "[1:a]loudnorm=I=-16:TP=-1.5:LRA=11[a]", "-map", "0:v", "-map", "[a]"]
    run(cmd + ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest",
               "-movflags", "+faststart", str(out)])


def burn_subs(master: Path, srt: Path, out: Path) -> None:
    # subtitles filtri yo'lni qochirishni talab qiladi, shuning uchun papka ichidan ishlatamiz
    run(["ffmpeg", "-y", "-i", master.name,
         "-vf", f"subtitles={srt.name}:force_style='{SUB_STYLE}'",
         *X264, "-c:a", "copy", "-movflags", "+faststart", out.name], cwd=master.parent)


def grab_frame(video: Path, at: float, out: Path) -> None:
    run(["ffmpeg", "-y", "-ss", f"{at:.2f}", "-i", str(video), "-frames:v", "1", "-q:v", "2", str(out)])
