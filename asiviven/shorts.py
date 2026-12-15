"""Uzun videoning boshidan 1080x1920 YouTube Short qirqib olish."""
from __future__ import annotations

from pathlib import Path

from .render import SUB_STYLE, X264, run

MAX_SHORT = 58.0


def short_length(durations: list[float]) -> float:
    total = 0.0
    for d in durations:
        if total + d > MAX_SHORT:
            break
        total += d
    return total if total >= 15 else min(MAX_SHORT, sum(durations))


def make_short(master: Path, srt: Path, length: float, out: Path) -> Path:
    style = SUB_STYLE.replace("FontSize=20", "FontSize=14").replace("MarginV=40", "MarginV=70")
    vf = (f"crop=ih*9/16:ih,scale=1080:1920,setsar=1,"
          f"subtitles={srt.name}:force_style='{style}',"
          f"fade=t=out:st={max(0.0, length - 0.6):.2f}:d=0.6")
    af = f"afade=t=out:st={max(0.0, length - 0.6):.2f}:d=0.6"
    run(["ffmpeg", "-y", "-i", master.name, "-t", f"{length:.2f}", "-vf", vf, "-af", af,
         *X264, "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out.name], cwd=master.parent)
    return out
