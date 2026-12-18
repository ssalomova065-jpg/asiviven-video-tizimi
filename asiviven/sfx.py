"""Tekin fon musiqasi va ovoz effektlari (SFX), hammasi kod bilan sintez qilinadi.

Hech qanday kalit yoki internet kerak emas, mualliflik huquqi muammosi yo'q.
assets/music/<kayfiyat>/ papkasiga (tense, epic, mystery, sad) haqiqiy musiqa fayli
qo'ysangiz, o'sha fayl sintez musiqadan ustun turadi.

SFX turlari (Gemini har sahnaga bittasini tanlaydi):
  wind, ice, sea, storm, engine, metal, explosion, footsteps, radio, heartbeat, clock, crowd, fire, none
Sahnalar orasida, yangi bob boshida "whoosh" o'zi qo'shiladi.
"""
from __future__ import annotations

import random
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 48000
MOODS = ("tense", "epic", "mystery", "sad")
AMBIENT = {"wind", "sea", "storm", "engine", "radio", "crowd", "fire", "clock", "footsteps", "heartbeat"}
ONESHOT = {"ice", "metal", "explosion"}
SFX_TYPES = sorted(AMBIENT | ONESHOT | {"none"})


def _rng(seed: int = 0) -> np.random.Generator:
    return np.random.default_rng(seed)


def _band(x: np.ndarray, lo: float, hi: float) -> np.ndarray:
    """FFT orqali oddiy polosali filtr (scipy kerak emas)."""
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    mask = ((f >= lo) & (f <= hi)).astype(np.float32)
    out = np.fft.irfft(spec * mask, n=len(x))
    return out.astype(np.float32)


def _norm(x: np.ndarray, peak: float = 0.9) -> np.ndarray:
    m = float(np.max(np.abs(x))) if x.size else 0.0
    return (x / m * peak).astype(np.float32) if m > 0 else x.astype(np.float32)


def _env(n: int, attack: float, release: float) -> np.ndarray:
    e = np.ones(n, dtype=np.float32)
    a, r = min(n, int(attack * SR)), min(n, int(release * SR))
    if a:
        e[:a] = np.linspace(0, 1, a)
    if r:
        e[n - r:] *= np.linspace(1, 0, r)
    return e


def _lfo(n: int, rate: float, depth: float, rng) -> np.ndarray:
    t = np.arange(n) / SR
    ph = rng.uniform(0, 2 * np.pi)
    return (1 - depth + depth * (0.5 + 0.5 * np.sin(2 * np.pi * rate * t + ph))).astype(np.float32)


def _decay(n: int, tau: float) -> np.ndarray:
    return np.exp(-np.arange(n) / SR / tau).astype(np.float32)


# ---------- ovoz effektlari ----------

def sound(kind: str, dur: float, seed: int = 0) -> np.ndarray:
    rng = _rng(seed)
    n = max(1, int(dur * SR))
    noise = rng.standard_normal(n).astype(np.float32)
    t = np.arange(n) / SR
    if kind == "wind":
        x = _band(noise, 150, 1200) * _lfo(n, 0.13, 0.7, rng) + 0.4 * _band(noise, 600, 2500) * _lfo(n, 0.31, 0.9, rng)
    elif kind == "storm":
        x = _band(noise, 80, 900) * _lfo(n, 0.2, 0.6, rng) + 0.5 * _band(noise, 1500, 6000) * _lfo(n, 0.5, 0.8, rng)
    elif kind == "sea":
        x = _band(noise, 100, 2000) * _lfo(n, 0.09, 0.85, rng)
    elif kind == "engine":
        f0 = rng.uniform(38, 55)
        x = sum(np.sin(2 * np.pi * f0 * k * t) / k for k in range(1, 7)).astype(np.float32)
        x = 0.6 * x + 0.5 * _band(noise, 60, 400)
    elif kind == "radio":
        x = 0.5 * _band(noise, 1200, 3500) * _lfo(n, 2.5, 0.6, rng)
        for s in np.arange(rng.uniform(0.3, 1.0), dur - 0.3, rng.uniform(1.8, 3.0)):
            i, m = int(s * SR), int(0.12 * SR)
            x[i:i + m] += 0.8 * np.sin(2 * np.pi * 1000 * t[:m])[: len(x[i:i + m])]
    elif kind == "crowd":
        x = _band(noise, 250, 3000) * _lfo(n, 0.7, 0.4, rng) * _lfo(n, 0.23, 0.5, rng)
    elif kind == "fire":
        x = 0.4 * _band(noise, 200, 1500)
        for s in rng.uniform(0, dur, int(dur * 12)):
            i, m = int(s * SR), int(0.01 * SR)
            x[i:i + m] += rng.uniform(0.5, 1.5) * noise[:m][: len(x[i:i + m])]
    elif kind in ("clock", "footsteps", "heartbeat"):
        x = np.zeros(n, dtype=np.float32)
        step = {"clock": 1.0, "footsteps": rng.uniform(0.55, 0.7), "heartbeat": 0.95}[kind]
        for s in np.arange(0.1, dur - 0.2, step):
            if kind == "clock":
                m = int(0.03 * SR)
                hit = np.sin(2 * np.pi * 2600 * t[:m]) * _decay(m, 0.006)
                hits = [(s, hit)]
            elif kind == "footsteps":
                m = int(0.18 * SR)
                hit = _band(rng.standard_normal(m).astype(np.float32), 60, 900) * _decay(m, 0.03)
                hits = [(s + rng.uniform(-0.03, 0.03), hit)]
            else:
                m = int(0.2 * SR)
                hit = np.sin(2 * np.pi * 50 * t[:m]) * _decay(m, 0.05)
                hits = [(s, hit), (s + 0.28, 0.7 * hit)]
            for st, h in hits:
                i = int(max(0, st) * SR)
                seg = x[i:i + len(h)]
                seg += h[: len(seg)]
    elif kind == "ice":
        x = np.zeros(n, dtype=np.float32)
        for s in [0.05] + list(rng.uniform(0.2, min(dur, 1.6), 4)):
            m = int(0.25 * SR)
            h = _band(rng.standard_normal(m).astype(np.float32), 800, 7000) * _decay(m, 0.02)
            i = int(s * SR)
            seg = x[i:i + m]
            seg += h[: len(seg)]
        x += 0.6 * np.sin(2 * np.pi * 70 * t) * _decay(n, 0.5) * (rng.standard_normal(n) * 0.3 + 1)
    elif kind == "metal":
        x = sum(np.sin(2 * np.pi * f * t) * _decay(n, d) for f, d in
                [(220, 1.2), (563, 0.9), (1187, 0.6), (1990, 0.4), (3100, 0.25)]).astype(np.float32)
        x += _band(noise, 2000, 8000) * _decay(n, 0.01)
    elif kind == "explosion":
        x = _band(noise, 20, 600) * _decay(n, 0.8) + 0.8 * np.sin(2 * np.pi * (55 - 25 * t / max(dur, 1)) * t) * _decay(n, 0.6)
        x += 0.5 * _band(noise, 800, 5000) * _decay(n, 0.08)
    elif kind == "whoosh":
        x = _band(noise, 300, 4000) * np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 2
    else:
        return np.zeros(n, dtype=np.float32)
    x = np.asarray(x, dtype=np.float32)
    if kind in AMBIENT:
        x *= _env(n, 0.8, 0.8)
    return _norm(x)


# ---------- musiqa ----------

NOTE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def _hz(semi_from_a: float) -> float:
    return 440.0 * 2 ** (semi_from_a / 12)


def _pad(freqs: list[float], dur: float, rng, bright: float = 0.3) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = np.zeros(n, dtype=np.float32)
    for f in freqs:
        for det in (-0.12, 0.0, 0.13):  # bir oz farqli sozlangan 3 ovoz: "torli" tovush
            ff = f * 2 ** (det / 12)
            ph = rng.uniform(0, 2 * np.pi)
            x += (np.sin(2 * np.pi * ff * t + ph) + bright * np.sin(4 * np.pi * ff * t + ph)
                  + 0.5 * bright * np.sin(6 * np.pi * ff * t + ph)).astype(np.float32)
    return x * _env(n, dur * 0.35, dur * 0.35)


# Kichik (minor) akkordlar ketma-ketligi, A dan yarim tonlarda: i - VI - III - VII
PROGRESSIONS = {
    "tense":   [[-24, -12, -9, -5], [-28, -16, -12, -9], [-24, -12, -9, -5], [-23, -11, -8, -4]],
    "epic":    [[-24, -12, -9, -5], [-28, -16, -12, -9], [-21, -9, -5, -2], [-26, -14, -10, -7]],
    "mystery": [[-24, -12, -5, 2], [-25, -13, -6, 1], [-24, -12, -5, 2], [-22, -10, -3, 4]],
    "sad":     [[-24, -12, -9, -5], [-19, -7, -4, 0], [-28, -16, -12, -9], [-26, -14, -11, -7]],
}


def music(mood: str, total: float, seed: int = 1) -> np.ndarray:
    """Kinematik fon: sekin akkordlar, past dron, kayfiyatga qarab urg'u (puls yoki baraban)."""
    mood = mood if mood in MOODS else "tense"
    rng = _rng(seed)
    bar = {"tense": 6.0, "epic": 5.0, "mystery": 8.0, "sad": 7.0}[mood]
    prog = PROGRESSIONS[mood]
    n = int(total * SR) + SR
    out = np.zeros(n, dtype=np.float32)
    t0, k = 0.0, 0
    while t0 < total:
        chord = [_hz(s) for s in prog[k % len(prog)]]
        seg = _pad(chord, bar * 1.5, rng, bright=0.35 if mood == "epic" else 0.2)
        i = int(t0 * SR)
        part = out[i:i + len(seg)]
        part += seg[: len(part)]
        t0 += bar
        k += 1
    tt = np.arange(n) / SR
    out += 0.8 * np.sin(2 * np.pi * _hz(-36) * tt).astype(np.float32) * _lfo(n, 0.05, 0.4, rng)  # past dron
    if mood in ("tense", "epic"):
        step = 0.75 if mood == "tense" else 2.5
        m = int(0.5 * SR)
        hit = (np.sin(2 * np.pi * 48 * tt[:m]) * _decay(m, 0.18)).astype(np.float32)
        if mood == "epic":
            hit = hit + 0.4 * _band(rng.standard_normal(m).astype(np.float32), 60, 400) * _decay(m, 0.12)
        for s in np.arange(4.0, total, step):
            i = int(s * SR)
            part = out[i:i + m]
            part += (1.6 * hit)[: len(part)]
    out = out[: int(total * SR)]
    out *= _env(len(out), 3.0, 4.0)
    return _norm(out, 0.8)


def pick_music_file(music_dir: Path, mood: str) -> Path | None:
    exts = (".mp3", ".m4a", ".wav", ".ogg")
    for folder in (music_dir / mood, music_dir):
        if folder.is_dir():
            files = [p for p in folder.glob("*") if p.suffix.lower() in exts]
            if files:
                return random.choice(files)
    return None


def build_tracks(scenes: list[dict], durations: list[float], mood: str, out_dir: Path,
                 music_dir: Path | None = None) -> tuple[Path | None, Path]:
    """music.wav (agar papkada fayl bo'lmasa) va sfx.wav yasaydi."""
    total = sum(durations)
    music_path = pick_music_file(music_dir, mood) if music_dir else None
    if music_path is None:
        music_path = out_dir / "music.wav"
        sf.write(music_path, music(mood, total), SR)
        print(f"    musiqa: sintez, kayfiyat '{mood}'")
    else:
        print(f"    musiqa: {music_path.name}")
    track = np.zeros(int(total * SR) + SR, dtype=np.float32)
    t, prev_ch, used = 0.0, None, []
    for i, (scene, d) in enumerate(zip(scenes, durations)):
        kind = (scene.get("sfx") or "none").strip().lower()
        if scene.get("chapter") != prev_ch and i > 0:
            w = sound("whoosh", 1.0, seed=i) * 0.35
            j = int(max(0.0, t - 0.5) * SR)
            seg = track[j:j + len(w)]
            seg += w[: len(seg)]
        prev_ch = scene.get("chapter")
        if kind in AMBIENT:
            x = sound(kind, d, seed=i) * (0.22 if kind not in ("heartbeat", "clock", "footsteps") else 0.35)
        elif kind in ONESHOT:
            x = sound(kind, min(d, 2.5), seed=i) * 0.45
        else:
            x = None
        if x is not None:
            used.append(kind)
            j = int(t * SR)
            seg = track[j:j + len(x)]
            seg += x[: len(seg)]
        t += d
    sfx_path = out_dir / "sfx.wav"
    sf.write(sfx_path, np.clip(track, -1, 1), SR)
    names = ", ".join(sorted(set(used))) or "yo'q"
    print(f"    ovoz effektlari: {len(used)} ta ({names})")
    return music_path, sfx_path
