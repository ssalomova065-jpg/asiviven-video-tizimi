"""Tekin stok video va rasmlar: Pexels va Pixabay.

Kalitlar: PEXELS_API_KEY, PIXABAY_API_KEY (ikkalasi ham tekin).
Pexels: soatiga 200, oyiga 20 000 so'rov. Pixabay: 60 soniyada 100 so'rov.
"""
from __future__ import annotations

import html
import os
import re
from pathlib import Path

import requests

UA = {"User-Agent": "asiviven-video-pipeline/1.0 (python-requests)"}
_CACHE: dict = {}

# Bu so'zlar yolg'iz o'zi mavzuni bildirmaydi: "giant" bilan qidirsa ekskavator chiqadi.
GENERIC = {
    "a", "an", "the", "of", "in", "on", "at", "to", "and", "with", "inside", "interior", "view", "close",
    "up", "giant", "big", "huge", "large", "massive", "machine", "people", "person", "man", "men", "woman",
    "crew", "worker", "workers", "life", "living", "old", "new", "dark", "night", "day", "scene", "background",
    "detail", "details", "world", "extreme", "real", "historic", "historical", "vintage",
}


def keywords(q: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", q.lower()) if w not in GENERIC and len(w) > 2]


AVOID: list[str] = []  # ssenariydagi "avoid": bu so'zlar teglarida bor natija olinmaydi (Arktikada pingvin)


def relevant(text: str, q: str, need: int = 2) -> bool:
    """Natija teglari/nomi qidiruvdagi muhim so'zlardan kamida ikkitasini (so'z bitta bo'lsa bittasini)
    o'z ichiga oladimi va taqiqlangan so'z yo'qmi. Faqat "ice" mos kelsa pingvin ham o'tib ketardi."""
    keys = list(dict.fromkeys(keywords(q)))
    if not keys:
        return False
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    if any(w.startswith(a[:6]) for a in AVOID for w in words if len(a) > 2):
        return False
    hits = sum(1 for k in keys if any(w[:5] == k[:5] for w in words if len(w) > 2))
    return hits >= min(need, len(keys))


class _Resp:
    def __init__(self, status_code: int, data):
        self.status_code, self._data = status_code, data

    def json(self):
        return self._data


def _get(url: str, headers: dict | None = None, params: dict | None = None):
    """Bir xil qidiruvni qayta so'ramaslik uchun kesh (API limitlarini tejaydi)."""
    key = (url, tuple(sorted((params or {}).items())))
    if key not in _CACHE:
        r = requests.get(url, headers=headers, params=params, timeout=30)
        _CACHE[key] = _Resp(r.status_code, r.json() if r.status_code == 200 else None)
    return _CACHE[key]


def _download(url: str, path: Path) -> Path | None:
    try:
        with requests.get(url, headers=UA, stream=True, timeout=120) as r:
            r.raise_for_status()
            with open(path, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
        return path if path.stat().st_size > 10_000 else None
    except requests.RequestException as e:
        print(f"    yuklab bo'lmadi: {e}")
        return None


def _pexels_video(q: str, used: set):
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        return None
    r = _get("https://api.pexels.com/videos/search", headers={"Authorization": key}, params={"query": q, "orientation": "landscape", "per_page": 40})
    if r.status_code != 200:
        return None
    for v in r.json().get("videos", []):
        vid = f"pexels-v-{v['id']}"
        if vid in used or not relevant(v.get("url", ""), q):
            continue
        files = [f for f in v.get("video_files", [])
                 if f.get("file_type") == "video/mp4" and (f.get("width") or 0) >= 1280]
        if not files:
            continue
        best = min(files, key=lambda f: abs((f.get("width") or 0) - 1920))
        credit = f"Video: {v.get('user', {}).get('name', 'Pexels')} (Pexels) {v.get('url', '')}"
        return vid, best["link"], "video", credit
    return None


def _pixabay_video(q: str, used: set):
    key = os.environ.get("PIXABAY_API_KEY")
    if not key:
        return None
    r = _get("https://pixabay.com/api/videos/", params={"key": key, "q": q, "per_page": 40})
    if r.status_code != 200:
        return None
    for h in r.json().get("hits", []):
        vid = f"pixabay-v-{h['id']}"
        if vid in used or not relevant(h.get("tags", ""), q):
            continue
        vids = h.get("videos", {})
        pick = vids.get("large") if (vids.get("large") or {}).get("url") else vids.get("medium")
        if pick and pick.get("url"):
            return vid, pick["url"], "video", f"Video: {h.get('user', 'Pixabay')} (Pixabay) {h.get('pageURL', '')}"
    return None


def _pexels_photo(q: str, used: set):
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        return None
    r = _get("https://api.pexels.com/v1/search", headers={"Authorization": key}, params={"query": q, "orientation": "landscape", "per_page": 40})
    if r.status_code != 200:
        return None
    for p in r.json().get("photos", []):
        pid = f"pexels-p-{p['id']}"
        if pid not in used and relevant(f"{p.get('alt', '')} {p.get('url', '')}", q):
            return pid, p["src"]["large2x"], "photo", f"Foto: {p.get('photographer', 'Pexels')} (Pexels) {p.get('url', '')}"
    return None


def _pixabay_photo(q: str, used: set):
    key = os.environ.get("PIXABAY_API_KEY")
    if not key:
        return None
    r = _get("https://pixabay.com/api/", params={
        "key": key, "q": q, "image_type": "photo", "orientation": "horizontal", "per_page": 40})
    if r.status_code != 200:
        return None
    for h in r.json().get("hits", []):
        pid = f"pixabay-p-{h['id']}"
        if pid not in used and relevant(h.get("tags", ""), q):
            return pid, h["largeImageURL"], "photo", f"Foto: {h.get('user', 'Pixabay')} (Pixabay) {h.get('pageURL', '')}"
    return None


def _commons_photo(q: str, used: set):
    """Wikimedia Commons: haqiqiy arxiv suratlari (kalit kerak emas, erkin litsenziyalar)."""
    r = _get("https://commons.wikimedia.org/w/api.php", headers=UA, params={
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
        "gsrsearch": f"{q} filetype:bitmap", "gsrlimit": 12, "prop": "imageinfo",
        "iiprop": "url|size|extmetadata", "iiurlwidth": 1920})
    if r.status_code != 200 or not r.json():
        return None
    pages = sorted((r.json().get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    for p in pages:
        pid = f"commons-{p.get('pageid')}"
        info = (p.get("imageinfo") or [{}])[0]
        if pid in used or (info.get("width") or 0) < 800 or not relevant(p.get("title", ""), q, need=1):
            continue
        meta = info.get("extmetadata") or {}
        artist = re.sub(r"<[^>]+>", "", html.unescape((meta.get("Artist") or {}).get("value", ""))).strip()
        lic = (meta.get("LicenseShortName") or {}).get("value", "")
        url = info.get("thumburl") or info.get("url")
        if url:
            credit = f"Foto: {artist or 'Wikimedia Commons'} ({lic}, Wikimedia Commons) {info.get('descriptionurl', '')}"
            return pid, url, "photo", credit[:300]
    return None


def find_archive(scene: dict, used: set, folder: Path):
    """Sahnada "archive" so'rovi bo'lsa, Wikimedia Commons'dan haqiqiy surat."""
    q = (scene.get("archive") or "").strip()
    if not q:
        return None
    for query in dict.fromkeys([q, " ".join(q.split()[:3])]):
        try:
            hit = _commons_photo(query, used)
        except (requests.RequestException, ValueError):
            hit = None
        if hit:
            mid, url, kind, credit = hit
            path = _download(url, folder / f"{mid}.jpg")
            if path:
                used.add(mid)
                return path, kind, credit
    return None


def find_media(scene: dict, used: set, folder: Path, fallback: str = "", avoid=None):
    """Sahna uchun mavzuga mos material topib yuklaydi. (fayl, tur, kredit) yoki None qaytaradi.
    Natija teglari qidiruv so'zlariga mos kelmasa olinmaydi; zaxira qidiruv mavzu so'zlari bilan
    (avval bitta umumiy so'z bilan qidirilardi va mavzuga aloqasiz kadrlar chiqardi)."""
    q = scene["query"]
    if isinstance(q, (list, tuple)):
        q = " ".join(map(str, q))
    if isinstance(fallback, (list, tuple)):
        fallback = " ".join(map(str, fallback))
    if avoid is not None:
        AVOID[:] = [a.lower() for a in avoid]
    keys = keywords(q)
    queries = [q]
    if len(keys) > 2:
        queries.append(" ".join(keys[:2]))
    if fallback:
        queries.append(fallback)
    order = [_pexels_video, _pixabay_video, _pexels_photo, _pixabay_photo]
    if scene.get("kind") == "photo":
        order = [_pexels_photo, _pixabay_photo, _pexels_video, _pixabay_video]
    for query in dict.fromkeys(queries):
        for fn in order:
            try:
                hit = fn(query, used)
            except (requests.RequestException, ValueError):
                hit = None
            if not hit:
                continue
            mid, url, kind, credit = hit
            ext = ".mp4" if kind == "video" else ".jpg"
            path = _download(url, folder / f"{mid}{ext}")
            if path:
                used.add(mid)
                return path, kind, credit
    return None
