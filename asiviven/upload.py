"""YouTube Data API v3 orqali rasmiy yuklash (parolsiz, OAuth token bilan).

YT_TOKEN_JSON - auth_local.py bir marta o'z kompyuteringizda chiqarib beradigan JSON.
Uni GitHub Secrets'ga qo'yasiz. Parol hech qachon kerak emas.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]


def _client():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    raw = (os.environ.get("YT_TOKEN_JSON") or "").strip().lstrip("\ufeff")
    if not raw:
        raise RuntimeError("YT_TOKEN_JSON berilmagan. README'dagi 'YouTube ruxsati' bo'limini bajaring.")
    if "{" in raw and "}" in raw:
        raw = raw[raw.find("{"):raw.rfind("}") + 1]  # oldi-ketidagi ortiqcha matnni olib tashlaymiz
    try:
        info = json.loads(raw)
    except ValueError:
        raise RuntimeError(f"YT_TOKEN_JSON ichida kalit emas, boshqa matn bor (uzunligi {len(raw)}, "
                           f"refresh_token {'bor' if 'refresh_token' in raw else 'yoq'}). "
                           "token.json'ni qayta nusxalab, secret'ni yangilang.") from None
    creds = Credentials.from_authorized_user_info(info, SCOPES)
    if not creds.valid:
        creds.refresh(Request())
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def _upload_file(yt, path: Path, body: dict) -> str:
    from googleapiclient.http import MediaFileUpload

    media = MediaFileUpload(str(path), chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            print(f"  yuklanmoqda: {int(status.progress() * 100)}%")
    return resp["id"]


def upload_video(video: Path, title: str, description: str, tags: list[str], privacy: str = "private",
                 thumbnail: Path | None = None, srt: Path | None = None) -> str:
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    yt = _client()
    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:4900],
            "tags": tags[:30],
            "categoryId": "27",  # Education
            "defaultLanguage": "es",
            "defaultAudioLanguage": "es",
        },
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
    }
    vid = _upload_file(yt, video, body)
    print(f"  Video yuklandi: https://youtu.be/{vid} ({privacy})")
    if thumbnail and thumbnail.exists():
        try:
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(thumbnail))).execute()
            print("  Miniatyura qo'yildi")
        except HttpError as e:
            print(f"  Miniatyura qo'yilmadi (kanal telefon orqali tasdiqlanmagan bo'lishi mumkin): {e}")
    if srt and srt.exists():
        try:
            yt.captions().insert(
                part="snippet",
                body={"snippet": {"videoId": vid, "language": "es", "name": "Español", "isDraft": False}},
                media_body=MediaFileUpload(str(srt), mimetype="application/octet-stream"),
            ).execute()
            print("  Ispancha subtitr qo'yildi")
        except HttpError as e:
            print(f"  Subtitr qo'yilmadi: {e}")
    return vid


def upload_short(video: Path, title: str, description: str, tags: list[str], privacy: str = "private") -> str:
    yt = _client()
    if "#shorts" not in title.lower():
        title = (title[:90] + " #Shorts")
    body = {
        "snippet": {"title": title[:100], "description": description[:4900], "tags": tags[:30],
                    "categoryId": "27", "defaultLanguage": "es", "defaultAudioLanguage": "es"},
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
    }
    vid = _upload_file(yt, video, body)
    print(f"  Short yuklandi: https://youtu.be/{vid} ({privacy})")
    return vid
