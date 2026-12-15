"""Tekin ispancha ovoz: Kokoro-82M (Apache 2.0). Ovozlar: em_alex, ef_dora, em_santa.

ACCENT muhit o'zgaruvchisi: "latam" (standart, Lotin Amerikasi talaffuzi) yoki "es" (Ispaniya).
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 24000
SENTENCE_GAP = 0.22
SCENE_GAP = 0.45
_pipe = None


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
