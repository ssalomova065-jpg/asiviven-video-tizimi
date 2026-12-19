"""Kadr tekshiruvi: Gemini har kadrga qaraydi va xatolarini topadi.

Olib tashlanadi: joy yoki iqlimga to'g'ri kelmaydigan narsa (Arktikada pingvin, muz ustida daraxt yoki uy),
noto'g'ri davr yoki noto'g'ri turdagi transport (muzyorar o'rniga 4 trubali yo'lovchi kemasi),
ko'rinib turgan yozuv yoki tushunarsiz harflar, mavzuga aloqasiz kadr.
Gemini kaliti bo'lmasa yoki javob bermasa, video tekshiruvsiz yasalaveradi.
"""
from __future__ import annotations

import io
import subprocess
import time
from pathlib import Path

from .llm import gemini_vision, generate_json, parse_json

BATCH = 8  # bitta so'rovda nechta kadr (tekin limitni tejash uchun)
MIN_SEVERITY = 2  # 1 = shunchaki shubha: almashtirilmaydi
MAX_BAD = 3  # 15-videoda 290 kadrdan 131 tasi almashib, bir xil yaqin kadrlar ko'payib ketgandi


def ensure_rules(plan: dict, scenes: list[dict]) -> None:
    """Eski ssenariylarda "setting" va "avoid" yo'q: bir marta Gemini'dan so'raymiz."""
    if plan.get("setting") and plan.get("avoid"):
        return
    sample = " ".join(s["text"] for s in scenes[:8])[:2000]
    try:
        r = generate_json(f"""Tema: {plan.get('topic') or plan.get('title', '')}
Narración: {sample}

Devuelve JSON: {{"setting": "...", "avoid": ["..."]}}
- "setting": 1 frase corta EN INGLÉS con los hechos visuales del lugar y la época
  (ej. "Arctic Ocean pack ice north of Svalbard, 1928, no land, no trees").
- "avoid": 4-10 palabras EN INGLÉS de cosas que NO deben verse porque serían un error de geografía,
  época o tema (ej. "penguin", "antarctica", "tree", "house", "modern ship").""")
        plan["setting"] = plan.get("setting") or str(r.get("setting", "")).strip()
        plan["avoid"] = plan.get("avoid") or [str(x).lower() for x in r.get("avoid") or []]
    except Exception as e:  # noqa: BLE001 - tekshiruv majburiy emas
        print(f"    [tekshiruv] joy/davr qoidalari olinmadi: {e}")
    print(f"    joy va davr: {plan.get('setting', '')}; bo'lmasin: {', '.join(plan.get('avoid') or [])}")


def _thumb(path: Path) -> bytes | None:
    try:
        if path.suffix.lower() in (".mp4", ".mov", ".webm"):
            r = subprocess.run(["ffmpeg", "-v", "error", "-ss", "1", "-i", str(path), "-frames:v", "1",
                                "-vf", "scale=512:-2", "-f", "image2pipe", "-vcodec", "mjpeg", "-"],
                               capture_output=True, timeout=60)
            return r.stdout or None
        from PIL import Image
        im = Image.open(path).convert("RGB")
        im.thumbnail((512, 512))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=80)
        return buf.getvalue()
    except Exception:  # noqa: BLE001
        return None


def review(shots: list[tuple[int, Path, int]], plan: dict, scenes: list[dict]) -> dict[int, str]:
    """shots: (kadr raqami, fayl, sahna raqami). Qaytaradi: {yaroqsiz kadr raqami: sabab}."""
    bad: dict[int, str] = {}
    for k in range(0, len(shots), BATCH):
        imgs, items = [], []
        for idx, path, si in shots[k:k + BATCH]:
            b = _thumb(Path(path))
            if b:
                imgs.append(b)
                items.append((idx, scenes[si]))
        if not imgs:
            continue
        desc = "\n".join(
            f"Image {m}: should show: {s.get('image') or s.get('query')} | narration: {s['text'][:160]}"
            for m, (_, s) in enumerate(items, 1))
        prompt = f"""You check the frames of a documentary video before it is published.
Topic: {plan.get('topic') or plan.get('title', '')}
Place and era: {plan.get('setting', '')}
Must not appear: {', '.join(plan.get('avoid') or [])}
The {len(imgs)} images below are numbered in order.
{desc}

Be lenient: these are illustrations, small inaccuracies are fine and most images should pass.
Mark an image as bad ONLY when a viewer would notice a clear error at first glance:
- something from the wrong place or climate (penguins in the Arctic, trees, houses or roofs on sea ice),
- the wrong era, or the wrong type of vehicle or object compared with what it should show
  (for example a four-funnel passenger liner instead of an icebreaker),
- visible text, letters, numbers or garbled writing,
- people whose face or mood contradicts the narration (smiling, grinning or relaxed while hardship,
  danger, fear, hunger or death is narrated),
- unrelated to the topic.
Give each bad image a severity: 3 = obvious error anyone notices, 2 = clear error, 1 = minor doubt.
Return JSON: {{"bad": [{{"image": 2, "reason": "short reason", "severity": 3}}]}} (empty list if all are fine)."""
        raw = gemini_vision(prompt, imgs)
        if raw is None:
            print("    [tekshiruv] Gemini kadrlarni ko'ra olmadi, qolganini tekshiruvsiz qo'yaman")
            break
        try:
            data = parse_json(raw)
        except ValueError:
            continue
        found = []
        for b in (data.get("bad") or []) if isinstance(data, dict) else []:
            try:
                m, sev = int(b.get("image")), int(b.get("severity", 3))
            except (TypeError, ValueError, AttributeError):
                continue
            if 1 <= m <= len(items) and sev >= MIN_SEVERITY:
                found.append((sev, m, str(b.get("reason", ""))[:120]))
        # juda qattiq bo'lmasin: bir guruhda ko'pi bilan MAX_BAD ta, eng aniq xatolar
        for sev, m, why in sorted(found, reverse=True)[:MAX_BAD]:
            bad[items[m - 1][0]] = why
        time.sleep(4)  # tekin limit: daqiqasiga bir necha so'rov
    for idx, why in sorted(bad.items()):
        print(f"    [tekshiruv] kadr {idx + 1} almashtirildi: {why}")
    return bad
