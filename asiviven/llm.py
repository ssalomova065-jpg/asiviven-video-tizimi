"""Tekin AI matn generatorlari: Gemini (asosiy) va Groq (zaxira).

Kalitlar muhit o'zgaruvchilaridan olinadi:
  GEMINI_API_KEY  - Google AI Studio'dan tekin kalit
  GROQ_API_KEY    - Groq'dan tekin kalit (ixtiyoriy, zaxira)
  OPENAI_API_KEY  - ixtiyoriy, keyinroq pullik sifat uchun
  LLM_ORDER       - tartib, masalan "gemini,groq" (standart) yoki "openai,gemini,groq"
"""
from __future__ import annotations

import json
import os
import re
import time

import requests

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
OPENAI_URL = "https://api.openai.com/v1/chat/completions"


class LLMError(RuntimeError):
    pass


class RateLimited(LLMError):
    pass


def _check(r: requests.Response, name: str) -> None:
    if r.status_code == 429:
        raise RateLimited(f"{name}: limit tugadi (429)")
    if r.status_code != 200:
        raise LLMError(f"{name} {r.status_code}: {r.text[:400]}")


GEMINI_FALLBACK_MODELS = ["gemini-3.5-flash", "gemini-3.1-flash-lite", "gemini-2.5-flash"]


def _gemini_models() -> list[str]:
    first = os.environ.get("GEMINI_MODEL", "").strip()
    return list(dict.fromkeys([m for m in [first] + GEMINI_FALLBACK_MODELS if m]))


def _gemini(prompt: str, system: str, want_json: bool) -> str:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise LLMError("GEMINI_API_KEY berilmagan")
    cfg = {"temperature": 0.8}
    if want_json:
        cfg["responseMimeType"] = "application/json"
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": cfg,
    }
    gone, busy, limited = [], [], []
    for model in _gemini_models():
        for attempt in range(3):
            try:
                r = requests.post(
                    GEMINI_URL.format(model=model),
                    headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                    json=body,
                    timeout=300,
                )
            except requests.RequestException as e:
                print(f"  [AI] Gemini ({model}) tarmoq xatosi: {e}")
                time.sleep(10)
                continue
            if r.status_code == 404:  # model yopilgan yoki yangi foydalanuvchilarga berilmaydi
                gone.append(model)
                print(f"  [AI] Gemini modeli {model} mavjud emas, keyingisini sinayman")
                break
            if r.status_code in (500, 502, 503, 504):  # model band, odatda vaqtinchalik
                if attempt < 2:
                    wait = 15 * (attempt + 1)
                    print(f"  [AI] Gemini ({model}) band ({r.status_code}), {wait} soniya kutyapman")
                    time.sleep(wait)
                    continue
                busy.append(model)
                print(f"  [AI] Gemini ({model}) hali ham band, keyingi modelni sinayman")
                break
            if r.status_code == 429:  # tekin limit modelga alohida, keyingisini sinaymiz
                limited.append(model)
                print(f"  [AI] Gemini ({model}) limiti tugadi, keyingi modelni sinayman")
                break
            _check(r, f"Gemini ({model})")
            data = r.json()
            try:
                parts = data["candidates"][0]["content"]["parts"]
                text = "".join(p.get("text", "") for p in parts)
            except (KeyError, IndexError):
                print(f"  [AI] Gemini ({model}) bo'sh javob qaytardi, keyingisini sinayman")
                break
            if text.strip():
                return text
            break
    parts = []
    if busy:
        parts.append("band: " + ", ".join(busy))
    if limited:
        parts.append("limit: " + ", ".join(limited))
    if gone:
        parts.append("mavjud emas: " + ", ".join(gone) + " (GEMINI_MODEL variable'ni yangilang)")
    msg = "Gemini: birorta model javob bermadi (" + "; ".join(parts or ["noma'lum"]) + ")"
    if busy or limited:  # vaqtinchalik: generate() kutib, qayta urinadi
        raise RateLimited(msg)
    raise LLMError(msg)


def _chat_compatible(url: str, key_env: str, model_env: str, default_model: str,
                     name: str, prompt: str, system: str, want_json: bool) -> str:
    key = os.environ.get(key_env)
    if not key:
        raise LLMError(f"{key_env} berilmagan")
    body = {
        "model": os.environ.get(model_env, default_model),
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.8,
    }
    if want_json:
        body["response_format"] = {"type": "json_object"}
    r = requests.post(url, headers={"Authorization": f"Bearer {key}"}, json=body, timeout=300)
    _check(r, name)
    return r.json()["choices"][0]["message"]["content"]


PROVIDERS = {
    "gemini": _gemini,
    "groq": lambda p, s, j: _chat_compatible(
        GROQ_URL, "GROQ_API_KEY", "GROQ_MODEL", "openai/gpt-oss-120b", "Groq", p, s, j),
    "openai": lambda p, s, j: _chat_compatible(
        OPENAI_URL, "OPENAI_API_KEY", "OPENAI_MODEL", "gpt-6.1-terra", "OpenAI", p, s, j),
}


def generate(prompt: str, system: str = "", want_json: bool = False, retries: int = 3) -> str:
    order = [p.strip() for p in os.environ.get("LLM_ORDER", "gemini,groq").split(",") if p.strip()]
    errors = []
    for name in order:
        fn = PROVIDERS.get(name)
        if fn is None:
            continue
        for attempt in range(retries):
            try:
                text = fn(prompt, system, want_json)
                if text and text.strip():
                    print(f"  [AI] {name} javob berdi")
                    return text
                raise LLMError(f"{name}: bo'sh matn")
            except RateLimited as e:
                errors.append(str(e))
                wait = 20 * (attempt + 1)
                print(f"  [AI] {e}; {wait} soniya kutyapman")
                time.sleep(wait)
            except LLMError as e:
                errors.append(str(e))
                print(f"  [AI] {e}")
                break
            except requests.RequestException as e:
                errors.append(f"{name}: tarmoq xatosi {e}")
                time.sleep(5)
    raise LLMError("Hech bir AI javob bermadi:\n" + "\n".join(errors))


def gemini_vision(prompt: str, images: list[bytes]) -> str | None:
    """Gemini'ga matn va JPEG rasmlarni yuboradi (kadr tekshiruvi uchun). Bo'lmasa None."""
    import base64
    key = os.environ.get("GEMINI_API_KEY")
    if not key or not images:
        return None
    parts = [{"text": prompt}] + [
        {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(b).decode()}} for b in images]
    body = {"contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}}
    for model in _gemini_models():
        for attempt in range(2):
            try:
                r = requests.post(GEMINI_URL.format(model=model), json=body, timeout=180,
                                  headers={"x-goog-api-key": key, "Content-Type": "application/json"})
            except requests.RequestException:
                time.sleep(5)
                continue
            if r.status_code == 200:
                try:
                    return "".join(p.get("text", "") for p in r.json()["candidates"][0]["content"]["parts"])
                except (KeyError, IndexError, ValueError):
                    break
            if r.status_code in (429, 500, 502, 503, 504) and attempt == 0:
                time.sleep(20)
                continue
            break
    return None


def parse_json(text: str):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            return json.loads(m.group(0))
        raise


def generate_json(prompt: str, system: str = "", tries: int = 3):
    last = None
    for _ in range(tries):
        raw = generate(prompt + "\n\nResponde SOLO con JSON válido.", system, want_json=True)
        try:
            return parse_json(raw)
        except (json.JSONDecodeError, ValueError) as e:
            last = e
            print("  [AI] JSON noto'g'ri keldi, qayta so'rayapman")
    raise LLMError(f"JSON olinmadi: {last}")
