"""FFmpeg bilan videoni yig'ish (1920x1080, 30 fps)."""
from __future__ import annotations

import random
import re
import subprocess
import unicodedata
from pathlib import Path

W, H, FPS = 1920, 1080, 30
X264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-r", str(FPS)]
SUB_STYLE = ("FontName=DejaVu Sans,FontSize=20,Bold=1,PrimaryColour=&H00FFFFFF,"
             "OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=0,MarginV=40")
FALLBACK_COLORS = ["0x10202c", "0x1c2833", "0x22313f", "0x2c3e50"]
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def clean_text(text: str) -> str:
    """Ekrandagi yozuv uchun: shriftda yo'q belgilar bo'sh kvadrat (□) bo'lib chiqmasin.
    Maxsus bo'sh joylar oddiy bo'sh joyga, ko'rinmas belgilar va emoji olib tashlanadi."""
    t = unicodedata.normalize("NFC", text or "")
    t = re.sub(r"[\u00a0\u2000-\u200a\u202f\u205f\u3000\t\r\n]", " ", t)
    t = "".join(c for c in t if ord(c) <= 0xFFFF and unicodedata.category(c) not in ("Cc", "Cf", "Co", "Cs", "Cn", "So")
                or c in "▶°·")
    return re.sub(r" {2,}", " ", t).strip()


def caption_filter(caption: str | None, out: Path, dur: float) -> str:
    """Ekrandagi yozuv (sana, joy, raqam yoki bob nomi): pastki chapda, yumshoq paydo bo'ladi."""
    caption = clean_text(caption or "")
    if not caption:
        return ""
    txt = out.with_suffix(".txt")
    txt.write_text(caption, encoding="utf-8")
    fade = f"if(lt(t,0.35),t/0.35,if(gt(t,{dur - 0.35:.2f}),max(0,({dur:.2f}-t)/0.35),1))"
    return (f",drawtext=fontfile={FONT}:textfile={txt.resolve()}:fontsize=58:fontcolor=white:"
            f"box=1:boxcolor=black@0.55:boxborderw=24:x=90:y=h-230:alpha='{fade}',"
            f"drawbox=x=90:y=ih-268:w=140:h=8:color=0xE53935@1:t=fill")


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


def clip_from_video(src: Path, dur: float, out: Path, caption: str | None = None) -> None:
    vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
          f"fps={FPS},setsar=1,eq=saturation=0.9" + caption_filter(caption, out, dur))
    run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(src), "-t", f"{dur:.3f}",
         "-vf", vf, "-an", *X264, str(out)])


def clip_from_photo(src: Path, dur: float, out: Path, caption: str | None = None,
                    detail: bool = False) -> None:
    """Rasmdan harakatli klip (Ken Burns): yaqinlashish, uzoqlashish, yon tomonga siljish.
    detail=True: rasmning bir qismiga yaqin kadr (o'sha rasmdan yangi kadr sifatida)."""
    frames = max(1, int(round(dur * FPS)))
    n = max(1, frames - 1)
    zmax = 1.22 if dur < 5 else 1.15  # qisqa kadrda harakat sezilarli bo'lsin
    move = random.choices(["in", "out", "left", "right"], weights=[4, 2, 2, 2])[0]
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if detail:
        z0 = random.uniform(1.45, 1.7)
        fx, fy = random.uniform(0.15, 0.85), random.uniform(0.2, 0.8)
        z = f"{z0:.3f}+0.12*on/{n}"
        x, y = f"(iw-iw/zoom)*{fx:.2f}", f"(ih-ih/zoom)*{fy:.2f}"
    elif move == "in":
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
          f"setsar=1" + caption_filter(caption, out, dur))
    run(["ffmpeg", "-y", "-i", str(src), "-vf", vf, "-frames:v", str(frames), *X264, str(out)])


def clip_color(dur: float, out: Path, caption: str | None = None) -> None:
    color = random.choice(FALLBACK_COLORS)
    cmd = ["ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c={color}:s={W}x{H}:r={FPS}", "-t", f"{dur:.3f}"]
    vf = caption_filter(caption, out, dur).lstrip(",")
    run(cmd + (["-vf", vf] if vf else []) + [*X264, str(out)])


def clip_card(src: Path | None, dur: float, out: Path, caption: str) -> None:
    """Katta raqam/sana kartasi (retention uchun): xira fon ustida markazda yirik yozuv va qizil chiziq."""
    text = clean_text(caption)
    txt = out.with_suffix(".txt")
    txt.write_text(text, encoding="utf-8")
    size = max(60, min(130, int(1700 / (0.66 * max(1, len(text))))))
    fade = f"if(lt(t,0.4),t/0.4,if(gt(t,{dur - 0.3:.2f}),max(0,({dur:.2f}-t)/0.3),1))"
    draw = (f"drawtext=fontfile={FONT}:textfile={txt.resolve()}:fontsize={size}:fontcolor=white:"
            f"x=(w-text_w)/2:y=(h-text_h)/2:alpha='{fade}',"
            f"drawbox=x=(iw-360)/2:y=ih/2+{size // 2 + 40}:w=360:h=10:color=0xE53935@1:t=fill")
    if src is not None:
        vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=18:2,"
              f"eq=brightness=-0.28:saturation=0.6,fps={FPS},setsar=1,{draw}")
        run(["ffmpeg", "-y", "-loop", "1", "-i", str(src), "-t", f"{dur:.3f}", "-vf", vf, *X264, str(out)])
    else:
        run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c=0x111a22:s={W}x{H}:r={FPS}", "-t", f"{dur:.3f}",
             "-vf", draw, *X264, str(out)])


def make_clip(media: tuple | None, dur: float, out: Path, caption: str | None = None,
              detail: bool = False, card: bool = False) -> None:
    try:
        if card and caption:
            clip_card(media[0] if media and media[1] == "photo" else None, dur, out, caption)
        elif media is None:
            clip_color(dur, out, caption)
        elif media[1] == "video":
            clip_from_video(media[0], dur, out, caption)
        else:
            clip_from_photo(media[0], dur, out, caption, detail)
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


def mux_full(body: Path, narration: Path, out: Path, music: Path | None, sfx: Path | None,
             music_volume: float = 0.35, sfx_volume: float = 0.8) -> None:
    """Ovoz + kinematik musiqa (ovoz paytida pasayadi, "ducking") + ovoz effektlari."""
    inputs = ["-i", str(body), "-i", str(narration)]
    parts, mix = ["[1:a]aresample=48000,asplit=2[nar][key]"], ["[nar]"]
    k = 2
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        parts.append(f"[{k}:a]aresample=48000,volume={music_volume}[mraw]")
        parts.append("[mraw][key]sidechaincompress=threshold=0.02:ratio=6:attack=30:release=600[mus]")
        mix.append("[mus]")
        k += 1
    else:
        parts.append("[key]anullsink")
    if sfx:
        inputs += ["-i", str(sfx)]
        parts.append(f"[{k}:a]aresample=48000,volume={sfx_volume}[fx]")
        mix.append("[fx]")
    parts.append("".join(mix) + f"amix=inputs={len(mix)}:duration=first:dropout_transition=0:normalize=0,"
                 "loudnorm=I=-15:TP=-1.5:LRA=11[a]")
    run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(parts), "-map", "0:v", "-map", "[a]",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest",
         "-movflags", "+faststart", str(out)])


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
