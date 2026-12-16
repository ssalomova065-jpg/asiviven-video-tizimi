"""Tekin ispancha ovoz.

Asosiy dvigatel: Microsoft Edge neyron ovozlari (edge-tts paketi, kalit kerak emas, internet kerak).
Ular Kokoro'dan ancha tabiiy eshitiladi. Edge ishlamasa, tizim o'zi Kokoro-82M ga o'tadi.

Ovoz nomlari (workflow'dagi tanlov): em_alex (erkak), ef_dora (ayol), em_santa (erkak, boshqa tembr).
To'g'ridan-to'g'ri Edge ovoz nomini ham berish mumkin, masalan es-MX-JorgeNeural.

Muhit o'zgaruvchilari:
  TTS_ENGINE - edge (standart) yoki kokoro
  ACCENT     - latam (standart, Lotin Amerikasi) yoki es (Ispaniya)
"""
from __future__ import annotations

import asyncio
import os
import re
import subprocess
import time
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 24000
SENTENCE_GAP = 0.22
SCENE_GAP = 0.45
_pipe = None
_edge_failed = False

# Har ovoz uchun nomzodlar, eng tabiiysidan boshlab. Birinchi ishlagani tanlanadi.
# Multilingual ovozlar Microsoft'ning eng yangi avlodi (odam ovoziga eng yaqin),
# lekin bepul Edge xizmatida hammasi ham bo'lmasligi mumkin, shuning uchun zaxira bor.
EDGE_VOICES = {
    "latam": {
        "em_alex": ["es-ES-TristanMultilingualNeural", "es-MX-JorgeNeural"],
        "ef_dora": ["es-ES-XimenaMultilingualNeural", "es-MX-DaliaNeural"],
        "em_santa": ["es-US-AlonsoNeural", "es-MX-JorgeNeural"],
    },
    "es": {
        "em_alex": ["es-ES-TristanMultilingualNeural", "es-ES-AlvaroNeural"],
        "ef_dora": ["es-ES-XimenaMultilingualNeural", "es-ES-ElviraNeural"],
        "em_santa": ["es-ES-AlvaroNeural"],
    },
}
_resolved: dict[str, str] = {}


def _engine() -> str:
    return "kokoro" if os.environ.get("TTS_ENGINE", "edge").strip().lower() == "kokoro" else "edge"


def _candidates(voice: str) -> list[str]:
    if "Neural" in voice:
        return [voice]
    accent = "es" if os.environ.get("ACCENT", "latam").lower() == "es" else "latam"
    table = EDGE_VOICES[accent]
    return table.get(voice, table["em_alex"])


def _edge_voice(voice: str) -> str:
    """Nomzodlardan birinchi ishlaganini topadi va eslab qoladi."""
    if voice in _resolved:
        return _resolved[voice]
    cands = _candidates(voice)
    for name in cands:
        try:
            _edge_raw("Hola.", name, "+0%")
        except Exception as e:
            print(f"    [ovoz] {name} ishlamadi: {str(e)[:80]}")
            continue
        _resolved[voice] = name
        print(f"    [ovoz] tanlangan ovoz: {name}")
        return name
    _resolved[voice] = cands[-1]
    return cands[-1]


def _edge_raw(text: str, name: str, rate: str) -> bytes:
    import edge_tts

    async def _run() -> bytes:
        buf = bytearray()
        async for chunk in edge_tts.Communicate(text, name, rate=rate).stream():
            if chunk.get("type") == "audio":
                buf += chunk["data"]
        return bytes(buf)

    mp3 = asyncio.run(_run())
    if not mp3:
        raise RuntimeError("Edge bo'sh audio qaytardi")
    return mp3


def _edge_synth(text: str, voice: str, speed: float) -> np.ndarray:
    rate = f"{int(round((speed - 1.0) * 100)):+d}%"
    mp3 = _edge_raw(text, _edge_voice(voice), rate)
    pcm = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-f", "mp3", "-i", "pipe:0", "-f", "f32le", "-ac", "1", "-ar", str(SR), "pipe:1"],
        input=mp3, capture_output=True, check=True).stdout
    arr = np.frombuffer(pcm, dtype=np.float32).copy()
    # Edge boshida va oxirida qisqa jimlik qo'yadi; pauzalarni o'zimiz boshqaramiz
    loud = np.flatnonzero(np.abs(arr) > 0.01)
    if loud.size:
        pad = int(SR * 0.04)
        arr = arr[max(0, loud[0] - pad):loud[-1] + pad]
    return arr


def _pipeline():
    global _pipe
    if _pipe is None:
        from kokoro import KPipeline
        _pipe = KPipeline(lang_code="e", repo_id="hexgrad/Kokoro-82M")
        if os.environ.get("ACCENT", "latam").lower() != "es":
            from misaki import espeak
            _pipe.g2p = espeak.EspeakG2P(language="es-419")
    return _pipe


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[\.\!\?…])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def synth(text: str, voice: str, speed: float) -> np.ndarray:
    global _edge_failed
    if _engine() == "edge" and not _edge_failed:
        for attempt in range(3):
            try:
                return _edge_synth(text, voice, speed)
            except Exception as e:  # tarmoq yoki xizmat xatosi
                print(f"    [ovoz] Edge xatosi ({attempt + 1}/3): {str(e)[:120]}")
                time.sleep(3 * (attempt + 1))
        _edge_failed = True
        print("    [ovoz] Edge ishlamadi, qolgan qismi Kokoro ovozida yoziladi")
    return _kokoro_synth(text, voice, speed)


def _kokoro_synth(text: str, voice: str, speed: float) -> np.ndarray:
    if "Neural" in voice:
        voice = "em_alex"
    chunks = []
    for result in _pipeline()(text, voice=voice, speed=speed, split_pattern=None):
        audio = result.audio
        if audio is None:
            continue
        arr = audio.detach().cpu().numpy() if hasattr(audio, "detach") else np.asarray(audio)
        chunks.append(arr.astype(np.float32))
    if not chunks:
        return np.zeros(int(SR * 0.3), dtype=np.float32)
    return np.concatenate(chunks)


def _sub_lines(sentence: str, start: float, end: float, max_words: int = 9):
    words = sentence.split()
    groups = [words[i:i + max_words] for i in range(0, len(words), max_words)] or [[sentence]]
    total = sum(len(" ".join(g)) for g in groups) or 1
    t = start
    for g in groups:
        text = " ".join(g)
        dur = (end - start) * len(text) / total
        yield (t, t + dur, text)
        t += dur


def _ts(sec: float) -> str:
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def write_srt(cues, path: Path) -> None:
    out = []
    for i, (a, b, text) in enumerate(cues, 1):
        out += [str(i), f"{_ts(a)} --> {_ts(b)}", text, ""]
    path.write_text("\n".join(out), encoding="utf-8")


def narrate(scenes: list[dict], voice: str, speed: float, folder: Path) -> list[float]:
    """Barcha sahnalarni ovozga aylantiradi. Har sahna davomiyligini qaytaradi."""
    audio_parts, cues, durations = [], [], []
    t = 0.0
    gap_s = np.zeros(int(SR * SENTENCE_GAP), dtype=np.float32)
    gap_scene = np.zeros(int(SR * SCENE_GAP), dtype=np.float32)
    for n, scene in enumerate(scenes, 1):
        print(f"  ovoz {n}/{len(scenes)}")
        scene_start = t
        for sent in split_sentences(scene["text"]):
            wav = synth(sent, voice, speed)
            dur = len(wav) / SR
            cues.extend(_sub_lines(sent, t, t + dur))
            audio_parts += [wav, gap_s]
            t += dur + SENTENCE_GAP
        audio_parts.append(gap_scene)
        t += SCENE_GAP
        durations.append(t - scene_start)
    sf.write(folder / "narration.wav", np.concatenate(audio_parts), SR)
    write_srt(cues, folder / "subs.srt")
    return durations
