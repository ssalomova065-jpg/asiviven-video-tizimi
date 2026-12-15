"""Pillow bilan 1280x720 miniatyura (thumbnail)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

FONT_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "/Library/Fonts/Arial Bold.ttf",
]


def _font(size: int):
    for p in FONT_PATHS:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _wrap(draw, text, font, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if draw.textlength(test, font=font) <= max_w or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def make_thumbnail(frame: Path | None, big_text: str, small_text: str, out: Path) -> Path:
    W, H = 1280, 720
    if frame and frame.exists():
        img = Image.open(frame).convert("RGB")
        r = max(W / img.width, H / img.height)
        img = img.resize((int(img.width * r) + 1, int(img.height * r) + 1))
        left, top = (img.width - W) // 2, (img.height - H) // 2
        img = img.crop((left, top, left + W, top + H))
        img = ImageEnhance.Contrast(img).enhance(1.25)
        img = ImageEnhance.Brightness(img).enhance(0.65)
    else:
        img = Image.new("RGB", (W, H), (16, 32, 44))
    # chap tomonni qoraytirib, matnni o'qiladigan qilamiz
    shade = Image.new("L", (W, H), 0)
    sd = ImageDraw.Draw(shade)
    for x in range(W):
        sd.line([(x, 0), (x, H)], fill=int(190 * max(0, 1 - x / (W * 0.75))))
    shade = shade.filter(ImageFilter.GaussianBlur(4))
    img = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), img, shade)

    d = ImageDraw.Draw(img)
    big = (big_text or "").upper().strip()[:24]
    size = 170 if len(big) <= 8 else 130 if len(big) <= 14 else 100
    f_big = _font(size)
    lines = _wrap(d, big, f_big, W * 0.62)
    y = 70
    for line in lines[:2]:
        d.text((60, y), line, font=f_big, fill=(255, 214, 0), stroke_width=8, stroke_fill=(0, 0, 0))
        y += int(size * 1.08)
    d.rectangle([60, y + 10, 60 + 260, y + 24], fill=(220, 30, 30))
    f_small = _font(54)
    y += 50
    for line in _wrap(d, (small_text or "").strip(), f_small, W * 0.6)[:3]:
        d.text((60, y), line, font=f_small, fill=(255, 255, 255), stroke_width=5, stroke_fill=(0, 0, 0))
        y += 64
    img.save(out, "JPEG", quality=92)
    return out
