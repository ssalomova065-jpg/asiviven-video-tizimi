"""Tekin AI kesma rasmlar: Cloudflare Workers AI (FLUX.1 schnell).

Kalitlar (ikkalasi ham tekin Cloudflare akkauntidan):
  CLOUDFLARE_ACCOUNT_ID  - Workers AI > Use REST API sahifasidagi Account ID
  CLOUDFLARE_API_TOKEN   - o'sha sahifadagi "Create a Workers AI API Token"

Sozlamalar:
  AI_IMAGES      - off | mix | all (standart: mix)
                   mix: har sahnaning birinchi kadri AI rasm, qolgani stok material
                   all: hamma kadr AI rasm (stok faqat zaxira)
  AI_IMAGE_MAX   - bitta videoga eng ko'p nechta AI rasm (standart 120)
  AI_IMAGE_STEPS - 1..8, sifat va limit o'rtasidagi muvozanat (standart 4)

Tekin limit: kuniga 10 000 "neuron" (00:00 UTC da yangilanadi).
4 qadamli bitta rasm taxminan 58 neuron, ya'ni kuniga ~170 rasm.
Limit tugasa yoki xizmat ishlamasa, tizim o'zi stok materialga o'tadi.
"""
from __future__ import annotations

import base64
import hashlib
import os
import re
import time
from pathlib import Path

import requests

MODEL = "@cf/black-forest-labs/flux-1-schnell"
URL = "https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/" + MODEL

# Hamma rasmlar bir xil uslubda chiqishi uchun har promptga qo'shiladi.
# Uslub neytral: rasmning mazmunini sahna tavsifi belgilaydi, uslub emas
# (avvalgi "har bo'linmada kichik odamlar" uslubi rasmlarni mavzudan uzoqlashtirardi).
STYLE = (
    "realistic documentary illustration, accurate real-world details, cinematic lighting, "
    "people with serious, tired or tense faces that fit a hard situation, nobody smiling or grinning, "
    "muted natural colors, main subject large and centered, "
    "no text, no letters, no writing, no signs, no labels, no logos, no watermark"
)
# Har kadr boshqacha ko'rinishi uchun ("all" rejimida bitta sahnadan bir nechta rasm)
VARIANTS = [
    "",
    "close-up view",
    "wide establishing view",
    "medium view from another angle",
]


def mode() -> str:
    m = os.environ.get("AI_IMAGES", "mix").strip().lower()
    if m in ("false", "0", "no", "none"):  # YAML "off" -> false bo'lib qolishi mumkin
        return "off"
    return m if m in ("off", "mix", "all") else "mix"


class _State:
    used = 0
    disabled_reason: str | None = None


def _key(name: str) -> str:
    """Secret qiymatini tozalaydi: nusxalashda qo'shilib qolgan bo'sh joy, yangi qator,
    qo'shtirnoq yoki "Bearer " so'zini olib tashlaydi."""
    v = os.environ.get(name, "")
    v = re.sub(r"\s+", "", v).strip("\"'")
    if v.lower().startswith("bearer"):
        v = v[6:]
    return v


def available() -> bool:
    if mode() == "off":
        return False
    if not (_key("CLOUDFLARE_ACCOUNT_ID") and _key("CLOUDFLARE_API_TOKEN")):
        if _State.disabled_reason is None:
            _State.disabled_reason = "CLOUDFLARE_ACCOUNT_ID yoki CLOUDFLARE_API_TOKEN berilmagan"
            print(f"    [AI rasm] o'chiq: {_State.disabled_reason}; stok material ishlatiladi")
        return False
    if _State.disabled_reason:
        return False
    return _State.used < int(os.environ.get("AI_IMAGE_MAX", "120"))


def build_prompt(scene: dict, variant: int = 0, topic: str = "", setting: str = "") -> str:
    """Rasm prompti: avval sahnaning aniq mavzusi, keyin uning tavsifi, oxirida uslub.
    FLUX promptning boshiga ko'proq e'tibor beradi, shuning uchun mavzu birinchi turadi."""
    shots = [x for x in (scene.get("shots") or []) if x]
    base = (scene.get("image") or "").strip().rstrip(".")
    if variant > 0 and variant <= len(shots):  # sahnaning boshqa kadri: boshqa detal yoki burchak
        base, variant = shots[variant - 1].strip().rstrip("."), 0
    query = (scene.get("query") or "").strip()
    subject = query or topic.strip()
    if not base:  # eski ssenariylar uchun: qidiruv so'zlaridan yasaymiz
        base = f"{subject or 'the scene'}, people at work"
    head = base
    if subject and subject.lower() not in base.lower():
        head = f"{subject}: {base}"
    extra = VARIANTS[variant % len(VARIANTS)]
    # joy va davr (masalan "Arctic pack ice, 1928, no land") rasm Antarktida yoki boshqa davrga ketmasin
    setting = setting.strip().rstrip(".")
    place = setting if setting and setting.lower() not in head.lower() else ""
    return ", ".join(p for p in (head, place, extra, STYLE) if p)[:1500]


def _stop(reason: str) -> None:
    _State.disabled_reason = reason
    print(f"    [AI rasm] to'xtatildi ({reason}); qolgan kadrlar stok materialdan olinadi")


def generate(scene: dict, variant: int, folder: Path, topic: str = "", setting: str = ""):
    """AI rasm yasaydi. (fayl, "photo", kredit) yoki None qaytaradi."""
    if not available():
        return None
    prompt = build_prompt(scene, variant, topic, setting)
    seed = int(hashlib.sha1(prompt.encode()).hexdigest()[:8], 16) % 2_000_000_000
    out = folder / f"ai-{seed}.jpg"
    if out.exists() and out.stat().st_size > 10_000:
        return out, "photo", "AI"
    steps = max(1, min(8, int(os.environ.get("AI_IMAGE_STEPS", "4"))))
    url = URL.format(account=_key("CLOUDFLARE_ACCOUNT_ID"))
    headers = {"Authorization": f"Bearer {_key('CLOUDFLARE_API_TOKEN')}"}
    for attempt in range(3):
        try:
            r = requests.post(url, headers=headers, json={"prompt": prompt, "steps": steps},
                              timeout=120)
        except (requests.exceptions.InvalidHeader, requests.exceptions.InvalidURL, ValueError) as e:
            _stop(f"kalit yoki Account ID formati noto'g'ri: {str(e)[:80]}")
            return None
        except requests.RequestException as e:
            print(f"    [AI rasm] tarmoq xatosi: {e}")
            time.sleep(5)
            continue
        if r.status_code == 200:
            try:
                img = base64.b64decode(r.json()["result"]["image"])
            except (KeyError, TypeError, ValueError):
                print(f"    [AI rasm] kutilmagan javob: {r.text[:200]}")
                return None
            if len(img) < 10_000:
                return None
            out.write_bytes(img)
            _State.used += 1
            print(f"    [AI rasm] {prompt[:120]}")
            return out, "photo", "AI"
        text = r.text[:300]
        if r.status_code in (401, 403):
            _stop(f"kalit noto'g'ri yoki ruxsati yo'q, {r.status_code}")
            return None
        if r.status_code == 429 or "allocation" in text.lower() or "neuron" in text.lower():
            if attempt == 0 and "allocation" not in text.lower():
                time.sleep(15)  # daqiqalik limit bo'lsa biroz kutib ko'ramiz
                continue
            _stop("kunlik tekin limit tugadi")
            return None
        if r.status_code >= 500:
            time.sleep(5 * (attempt + 1))
            continue
        if r.status_code == 400 and "not allowed" in text:
            _stop(f"so'rov formati qabul qilinmadi: {text[:160]}")  # har sahnada bir xil bo'ladi
            return None
        print(f"    [AI rasm] {r.status_code}: {text}")  # masalan xavfsizlik filtri: bu sahnani o'tkazamiz
        return None
    return None


def used_count() -> int:
    return _State.used
