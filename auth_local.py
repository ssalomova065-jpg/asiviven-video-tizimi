"""YouTube ruxsatini OLISH - buni FAQAT BIR MARTA o'z kompyuteringizda ishga tushirasiz.

1) Google Cloud'dan yuklab olgan client_secret.json faylini shu papkaga qo'ying.
2) pip install google-auth-oauthlib
3) python auth_local.py
4) Brauzer ochiladi: O'ZINGIZ Google akkauntingizga kirasiz va kanalni tanlab "Allow" bosasiz.
   Parolingiz faqat Google sahifasiga kiritiladi, bu dasturga emas.
5) Ekranga chiqqan JSON'ni to'liq nusxalab, GitHub Secrets'da YT_TOKEN_JSON nomi bilan saqlang.
   Bu JSON'ni hech kimga (chatga ham) yubormang.
"""
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]

secret = next(iter(sorted(Path(".").glob("client_secret*.json"))), None)
if secret is None:
    raise SystemExit("client_secret*.json fayli topilmadi. README'dagi 5-qadamni bajaring.")

flow = InstalledAppFlow.from_client_secrets_file(str(secret), SCOPES)
creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
Path("token.json").write_text(creds.to_json(), encoding="utf-8")
print("\n===== YT_TOKEN_JSON uchun quyidagini nusxalang =====\n")
print(creds.to_json())
print("\n(token.json fayliga ham saqlandi. Uni GitHub'ga yuklamang.)")
