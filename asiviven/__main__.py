"""Buyruqlar:

  python -m asiviven script --topic "..." --minutes 10
  python -m asiviven video  --script scripts/mavzu.md [--shorts] [--subtitles] [--upload]
  python -m asiviven all    --topic "..." --minutes 3 [--shorts] [--upload]
"""
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "output"
SCRIPTS = ROOT / "scripts"
MUSIC = ROOT / "assets" / "music"
SEGMENT_SECONDS = 8.0  # bitta kadr shuncha soniyadan oshmasin


def slugify(text: str) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    t = re.sub(r"[^a-zA-Z0-9]+", "-", t).strip("-").lower()
    return (t or "video")[:60]


def fmt_time(sec: float) -> str:
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02}:{s:02}" if h else f"{m}:{s:02}"


def chapter_lines(data: dict, durations: list[float]) -> list[str]:
    starts, t, seen = [], 0.0, set()
    for scene, d in zip(data["scenes"], durations):
        ch = scene.get("chapter", 0)
        if ch not in seen:
            seen.add(ch)
            starts.append((t, ch))
        t += d
    total = t
    keep = []
    for i, (st, ch) in enumerate(starts):
        nxt = starts[i + 1][0] if i + 1 < len(starts) else total
        if keep and nxt - st < 10:  # YouTube bob kamida 10 soniya bo'lishi kerak
            continue
        keep.append((st, ch))
    if len(keep) < 3:
        return []
    chapters = data["plan"]["chapters"]
    lines = []
    for i, (st, ch) in enumerate(keep):
        name = chapters[ch]["title"] if ch < len(chapters) else f"Parte {ch + 1}"
        lines.append(f"{'0:00' if i == 0 else fmt_time(st)} {name}")
    return lines


def build_description(data: dict, durations: list[float], ai_used: bool = False) -> str:
    meta, plan = data["meta"], data["plan"]
    parts = [meta.get("description", "").strip()]
    chap = chapter_lines(data, durations)
    if chap:
        parts.append("Capítulos:\n" + "\n".join(chap))
    if plan.get("sources"):
        parts.append("Fuentes:\n" + "\n".join(f"- {s}" for s in plan["sources"]))
    visual = "Imágenes de archivo: Pexels y Pixabay."
    if ai_used:
        visual += " Ilustraciones generadas con IA (FLUX.1 schnell), recreaciones artísticas."
    parts.append(visual + " Narración con voz sintética.")
    tags = meta.get("hashtags") or []
    if tags:
        parts.append(" ".join(t if t.startswith("#") else "#" + t for t in tags))
    return "\n\n".join(p for p in parts if p)


def stage_script(args) -> Path:
    from .script import build_script, save_script

    data = build_script(args.topic, args.minutes, args.notes or "")
    slug = slugify(data["meta"].get("title") or args.topic)
    out = OUTPUT / slug
    save_script(data, out)
    SCRIPTS.mkdir(exist_ok=True)
    shutil.copy(out / "script.json", SCRIPTS / f"{slug}.json")
    shutil.copy(out / "script.md", SCRIPTS / f"{slug}.md")
    print(f"\nSsenariy tayyor: scripts/{slug}.md  (tahrirlang, keyin 'video' bosqichini ishga tushiring)")
    return SCRIPTS / f"{slug}.md"


def stage_video(args, script_path: Path) -> None:
    from . import images, media, render, shorts, thumbnail, tts
    from .script import load_script

    data = load_script(script_path)
    slug = Path(script_path).stem
    out = OUTPUT / slug
    work = out / "work"
    clips_dir = work / "clips"
    media_dir = work / "media"
    for d in (out, clips_dir, media_dir):
        d.mkdir(parents=True, exist_ok=True)
    scenes = data["scenes"]

    print(f"1/6 Ovoz yozilyapti ({len(scenes)} sahna, ovoz: {args.voice})...")
    durations = tts.narrate(scenes, args.voice, args.speed, out)
    (work / "durations.json").write_text(json.dumps(durations), encoding="utf-8")
    print(f"    uzunlik: {fmt_time(sum(durations))}")

    ai_mode = images.mode()
    topic = (data.get("plan") or {}).get("topic") or data["meta"].get("title", "")
    print(f"2/6 Rasm va video materiallar tayyorlanyapti (AI rasm: {ai_mode}), kliplar yasalyapti...")
    used, credits, clips, ai_frames = set(), [], [], []
    t = 0.0
    for i, (scene, dur) in enumerate(zip(scenes, durations)):
        parts = max(1, math.ceil(dur / SEGMENT_SECONDS))
        seg = dur / parts
        for j in range(parts):
            hit = None
            want_ai = not args.no_media and (ai_mode == "all" or (ai_mode == "mix" and j == 0))
            if want_ai:
                hit = images.generate(scene, j, media_dir, topic)
                if hit:
                    ai_frames.append((t, hit[0]))
            if hit is None and not args.no_media:
                hit = media.find_media(scene, used, media_dir)
            if hit and hit[2] != "AI":
                credits.append(hit[2])
            t += seg
            clip = clips_dir / f"{i:03d}_{j:02d}.mp4"
            render.make_clip(hit, seg, clip)
            clips.append(clip)
        print(f"    sahna {i + 1}/{len(scenes)}")
    if ai_frames:
        credits.append(f"Ilustraciones IA: {len(ai_frames)} (FLUX.1 schnell, Cloudflare Workers AI)")
        print(f"    AI rasmlar: {len(ai_frames)} ta")
    (out / "credits.txt").write_text("\n".join(dict.fromkeys(credits)), encoding="utf-8")

    print("3/6 Video yig'ilyapti...")
    body = work / "body.mp4"
    render.concat(clips, body)
    master = out / "master.mp4"
    render.mux(body, out / "narration.wav", master, render.pick_music(MUSIC))
    final = out / "video.mp4"
    if args.subtitles:
        render.burn_subs(master, out / "subs.srt", final)
    else:
        shutil.copy(master, final)

    print("4/6 Miniatyura...")
    frame = work / "frame.jpg"
    if ai_frames:  # miniatyura uchun videoning ~30% joyidagi AI rasmni olamiz
        target = sum(durations) * 0.3
        frame = min(ai_frames, key=lambda f: abs(f[0] - target))[1]
    else:
        try:
            render.grab_frame(master, sum(durations) * 0.3, frame)
        except RuntimeError:
            frame = None
    meta = data["meta"]
    thumbnail.make_thumbnail(frame, meta.get("thumbnail_text", ""), meta.get("title", ""), out / "thumbnail.jpg")

    short = None
    if args.shorts:
        print("5/6 Short (vertikal) qirqilyapti...")
        length = shorts.short_length(durations)
        short = shorts.make_short(master, out / "subs.srt", length, out / "short.mp4")

    description = build_description(data, durations, bool(ai_frames))
    (out / "description.txt").write_text(description, encoding="utf-8")
    (out / "title.txt").write_text(meta.get("title", ""), encoding="utf-8")

    if args.upload:
        from .upload import upload_short, upload_video

        print(f"6/6 YouTube'ga yuklanyapti ({args.privacy})...")
        tags = [t.lstrip("#") for t in meta.get("tags", [])]
        vid = upload_video(final, meta.get("title", slug), description, tags, args.privacy,
                           out / "thumbnail.jpg", None if args.subtitles else out / "subs.srt")
        if short:
            sdesc = f"Video completo: https://youtu.be/{vid}\n\n" + " ".join(
                t if t.startswith("#") else "#" + t for t in meta.get("hashtags", []))
            upload_short(short, meta.get("short_title") or meta.get("title", slug), sdesc, tags, args.privacy)
    else:
        print("6/6 Yuklash o'chirilgan: fayllarni Artifacts'dan yuklab olib, Studio orqali qo'yishingiz mumkin.")

    if not args.keep_work:
        shutil.rmtree(work, ignore_errors=True)
        master.unlink(missing_ok=True)
    print(f"\nTayyor: {out}")


def main() -> None:
    ap = argparse.ArgumentParser(prog="asiviven", description="Ispancha YouTube video tizimi")
    ap.add_argument("stage", choices=["script", "video", "all"])
    ap.add_argument("--topic", default="")
    ap.add_argument("--minutes", type=float, default=10)
    ap.add_argument("--notes", default="")
    ap.add_argument("--script", help="scripts/<nom>.md yoki .json")
    ap.add_argument("--voice", default="em_alex", help="em_alex, ef_dora, em_santa")
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--subtitles", action="store_true", help="subtitrni videoga yopishtirish")
    ap.add_argument("--shorts", action="store_true", help="qo'shimcha Short yasash")
    ap.add_argument("--upload", action="store_true", help="YouTube'ga yuklash")
    ap.add_argument("--privacy", default="private", choices=["private", "unlisted", "public"])
    ap.add_argument("--no-media", action="store_true", help="stok material o'rniga rangli fon (sinov)")
    ap.add_argument("--ai-images", choices=["off", "mix", "all"],
                    help="AI kesma rasmlar: off, mix (sahna boshida), all (hamma kadr)")
    ap.add_argument("--keep-work", action="store_true")
    args = ap.parse_args()
    if args.ai_images:
        import os
        os.environ["AI_IMAGES"] = args.ai_images

    if args.stage in ("script", "all") and not args.topic.strip():
        ap.error("--topic kerak")
    if args.stage == "script":
        stage_script(args)
    elif args.stage == "video":
        if not args.script:
            ap.error("--script kerak (masalan scripts/mavzu.md)")
        stage_video(args, Path(args.script))
    else:
        stage_video(args, stage_script(args))


if __name__ == "__main__":
    main()
