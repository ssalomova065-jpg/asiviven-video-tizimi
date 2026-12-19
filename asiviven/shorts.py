"""YouTube Short (1080x1920): o'z qisqa ssenariysi, o'z ovozi va haqiqiy vertikal kadrlari bilan.

Eski usul uzun videoni markazdan qirqardi: chapdagi yozuvlar yarmi kesilib qolardi va hikoya
58-soniyada o'rtasida uzilardi. Endi:
- Gemini 50-55 soniyalik to'liq qisqa hikoya yozadi (boshi, o'rtasi, oxiri) va oxirida
  "to'liq video kanalda" degan chaqiruv bo'ladi;
- har jumla alohida ovozlanadi, kadrlar o'sha sahnaning tekshiruvdan o'tgan rasmlaridan
  vertikal holda qayta yasaladi, yozuvlar 9:16 ekranga sig'adigan qilib joylanadi.
"""
from __future__ import annotations

import math
import random
import textwrap
from pathlib import Path

import numpy as np
import soundfile as sf

from .render import FONT, FPS, SUB_STYLE, X264, clean_text, run

SW, SH = 1080, 1920
MAX_SHORT = 57.0
SHOT = 2.6  # Shortda kadr tezroq almashadi
GAP = 0.18
CTA_TEXT = "Historia completa en el canal"
QUESTION = "¿Tú lo habrías aguantado?"  # zaxira savol
LINE_STEP = 114  # yozuv qatorlari orasidagi masofa (shrift 62 + quti chetlari)


def write_lines(data: dict) -> list[dict]:
    """Short matni: [{"text": jumla, "scene": sahna raqami}], oxirida chaqiruv va tomoshabinga savol."""
    scenes = data["scenes"]
    plan = data.get("plan") or {}
    listing = "\n".join(f"{i}: {s['text'][:300]}" for i, s in enumerate(scenes))
    try:
        from .llm import generate_json
        r = generate_json(f"""Tema: {plan.get('topic') or data['meta'].get('title', '')}
Escenas del video largo (número: narración):
{listing}

Escribe el guion de un YouTube Short en español que cuente la historia COMPLETA en 50-55 segundos:
gancho fuerte en la primera frase, el momento clave y el desenlace (cómo termina). 140-155 palabras en total
(la voz lee unas 2,9 palabras por segundo), 9-12 frases cortas. Solo hechos de la narración de arriba, nada inventado.
La última frase invita a ver el video completo en el canal (ej. "La historia completa, en el video del canal.").
Además "question": una pregunta muy corta a los espectadores para que comenten (máx. 40 caracteres,
ej. "¿Tú aguantarías 60 días ahí dentro?"); no la repitas en "lines".
Para cada frase indica la escena del video largo que mejor la ilustra.
Devuelve JSON: {{"lines": [{{"text": "...", "scene": 0}}], "question": "..."}}""")
        lines = [{"text": str(x["text"]).strip(), "scene": int(x.get("scene", 0))}
                 for x in r.get("lines", []) if str(x.get("text", "")).strip()]
        if len(lines) >= 4:
            for ln in lines:
                ln["scene"] = min(max(ln["scene"], 0), len(scenes) - 1)
            q = clean_text(str(r.get("question") or ""))
            q = q if 5 <= len(q) <= 60 and q.endswith("?") else QUESTION
            lines.append({"text": q, "scene": lines[-1]["scene"], "question": True})
            return lines
    except Exception as e:  # noqa: BLE001
        print(f"    [short] Gemini ssenariy yozmadi, videoning boshidan olaman: {str(e)[:150]}")
    # zaxira: birinchi sahnalardagi jumlalar ~150 so'zgacha + chaqiruv
    from .tts import split_sentences
    lines, words = [], 0
    for i, s in enumerate(scenes):
        for sent in split_sentences(s["text"]):
            if words + len(sent.split()) > 150:
                break
            lines.append({"text": sent, "scene": i})
            words += len(sent.split())
        else:
            continue
        break
    last = lines[-1]["scene"] if lines else 0
    lines.append({"text": "La historia completa, en el video del canal.", "scene": last})
    lines.append({"text": QUESTION, "scene": last, "question": True})
    return lines


def _top_caption(caption: str | None, folder: Path, name: str, dur: float, cta: bool,
                 question: str = "") -> str:
    """Yuqoridagi yozuv (sana/joy yoki chaqiruv va savol): o'rtada, 9:16 ga sig'adigan qatorlarda.
    Har qator alohida chiziladi: bitta matnda yangi qator FFmpeg'da bo'sh kvadrat (□) bo'lib chiqardi."""
    if cta:
        rows = textwrap.wrap(f"▶ {CTA_TEXT}", 22)[:2] + textwrap.wrap(clean_text(question), 22)[:2]
    else:
        rows = textwrap.wrap(clean_text(caption or ""), 22)[:3]
    if not rows:
        return ""
    fade = f"if(lt(t,0.3),t/0.3,if(gt(t,{dur - 0.3:.2f}),max(0,({dur:.2f}-t)/0.3),1))"
    color = "0xE53935@0.85" if cta else "black@0.55"
    parts = []
    for i, row in enumerate(rows):
        txt = folder / f"{name}_{i}.txt"
        txt.write_text(row, encoding="utf-8")
        parts.append(f",drawtext=fontfile={FONT}:textfile={txt.resolve()}:fontsize=62:fontcolor=white:"
                     f"box=1:boxcolor={color}:boxborderw=26:x=(w-text_w)/2:y={230 + i * LINE_STEP}:alpha='{fade}'")
    return "".join(parts)


def _clip(media: tuple | None, detail: bool, dur: float, out: Path, overlay: str) -> None:
    frames = max(1, int(round(dur * FPS)))
    n = max(1, frames - 1)
    try:
        if media is None:
            raise RuntimeError("rasm yo'q")
        if media[1] == "video":
            vf = (f"scale={SW}:{SH}:force_original_aspect_ratio=increase,crop={SW}:{SH},"
                  f"fps={FPS},setsar=1,eq=saturation=0.9" + overlay)
            run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(media[0]), "-t", f"{dur:.3f}",
                 "-vf", vf, "-an", *X264, str(out)])
            return
        if detail:
            z = f"{random.uniform(1.3, 1.5):.3f}+0.1*on/{n}"
            x = f"(iw-iw/zoom)*{random.uniform(0.2, 0.8):.2f}"
        else:
            move = random.choice(["in", "in", "left", "right"])
            z = f"1+0.18*on/{n}" if move == "in" else "1.18"
            x = {"in": "iw/2-(iw/zoom/2)", "left": f"(iw-iw/zoom)*on/{n}",
                 "right": f"(iw-iw/zoom)*(1-on/{n})"}[move]
        # yotiq rasm vertikal ekranni to'ldiradi, keyin sekin siljiydi
        vf = (f"scale={SW * 3 // 2}:{SH * 3 // 2}:force_original_aspect_ratio=increase,"
              f"crop={SW * 3 // 2}:{SH * 3 // 2},"
              f"zoompan=z='{z}':x='{x}':y='ih/2-(ih/zoom/2)':d={frames}:s={SW}x{SH}:fps={FPS},setsar=1"
              + overlay)
        run(["ffmpeg", "-y", "-i", str(media[0]), "-vf", vf, "-frames:v", str(frames), *X264, str(out)])
    except RuntimeError:
        run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c=0x1c2833:s={SW}x{SH}:r={FPS}",
             "-t", f"{dur:.3f}"] + (["-vf", overlay.lstrip(",")] if overlay else []) + [*X264, str(out)])


def make_short(data: dict, scene_media: dict[int, list], voice: str, speed: float,
               mood: str, work: Path, out: Path) -> Path:
    """scene_media: {sahna: [(hit, detail, caption)]} - tekshiruvdan o'tgan kadrlar."""
    from . import render, sfx, tts

    folder = work / "short"
    folder.mkdir(parents=True, exist_ok=True)
    lines = write_lines(data)
    print(f"    [short] {len(lines)} jumla, {sum(len(x['text'].split()) for x in lines)} so'z")

    def voice_all(sp: float):
        parts, cues, durs, t = [], [], [], 0.0
        for ln in lines:
            wav = tts.synth(ln["text"], voice, sp)
            d = len(wav) / tts.SR
            cues.extend(tts._sub_lines(ln["text"], t, t + d, max_words=5))
            parts += [wav, np.zeros(int(tts.SR * GAP), dtype=np.float32)]
            durs.append(d + GAP)
            t += d + GAP
        return parts, cues, durs

    parts, cues, durs = voice_all(speed)
    total = sum(durs)
    if total > MAX_SHORT:  # sig'masa biroz tezroq o'qiladi (ko'pi bilan 15%)
        parts, cues, durs = voice_all(speed * min(1.15, total / (MAX_SHORT - 1)))
        total = sum(durs)
    narration = folder / "narration.wav"
    sf.write(narration, np.concatenate(parts), tts.SR)
    srt = folder / "subs.srt"
    tts.write_srt(cues, srt)

    all_media = [m for v in scene_media.values() for m in v if m[0]]
    question = next((x["text"] for x in lines if x.get("question")), QUESTION)
    cta_from = max(0, len(lines) - 2)  # oxirgi ikki jumla: chaqiruv va savol
    clips, k, shown, prev = [], 0, set(), None
    for li, (ln, d) in enumerate(zip(lines, durs)):
        cta = li >= cta_from
        pool = [m for m in scene_media.get(ln["scene"], []) if m[0]]
        for s in sorted(scene_media, key=lambda s: abs(s - ln["scene"])):  # kam bo'lsa qo'shni sahnadan
            if len(pool) >= 3:
                break
            pool += [m for m in scene_media.get(s, []) if m[0] and m not in pool]
        pool = pool or all_media
        shots = max(1, math.ceil(d / SHOT))  # hech bir kadr SHOT soniyadan uzoq turmaydi
        seg = d / shots
        for j in range(shots):
            hit, detail, caption = (None, False, None)
            if pool:  # ketma-ket bir xil rasm chiqmasin (uzoq turib qolgandek ko'rinadi)
                cand = [m for m in pool if m[0][0] != prev] or pool
                hit, detail, caption = cand[(li + j) % len(cand)]
                if prev is not None and hit[0] == prev:
                    detail = not detail
            prev = hit[0] if hit else None
            if j or caption in shown:  # sana/joy yozuvi bir marta chiqadi
                caption = None
            shown.add(caption)
            clip = folder / f"s{k:03d}.mp4"
            _clip(hit, detail, seg, clip, _top_caption(caption, folder, f"s{k:03d}", seg, cta, question))
            clips.append(clip)
            k += 1

    body = folder / "body.mp4"
    render.concat(clips, body)
    music = folder / "music.wav"
    sf.write(music, sfx.music(mood, total + 1), sfx.SR)
    mixed = folder / "mixed.mp4"
    render.mux_full(body, narration, mixed, music, None)
    style = SUB_STYLE.replace("FontSize=20", "FontSize=15").replace("MarginV=40", "MarginV=60")
    fade = max(0.0, total - 0.6)
    run(["ffmpeg", "-y", "-i", mixed.name,
         "-vf", f"subtitles={srt.name}:force_style='{style}',fade=t=out:st={fade:.2f}:d=0.6",
         "-af", f"afade=t=out:st={fade:.2f}:d=0.6",
         *X264, "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out.resolve())], cwd=folder)
    (out.parent / "short_text.txt").write_text("\n".join(x["text"] for x in lines), encoding="utf-8")
    print(f"    [short] tayyor: {total:.1f} s")
    return out
