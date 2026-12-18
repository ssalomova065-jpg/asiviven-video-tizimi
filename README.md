# Así Viven: ispancha YouTube video tizimi (tekin versiya)

Bu tizim bitta mavzudan to'liq ispancha video yasaydi:

1. **Ssenariy**: Gemini (tekin) yozadi, limit tugasa Groq (tekin) davom ettiradi.
2. **Ovoz**: Kokoro (tekin, ochiq kodli) ispancha o'qiydi. Ovozlar: `em_alex`, `ef_dora`, `em_santa`.
3. **Tasvir**: ichida odamlar ko'rinadigan AI kesma rasmlar (Cloudflare Workers AI, tekin) va
   Pexels, Pixabay'dan tekin stok video va rasmlar. AI rasm chiqmasa, tizim o'zi stokka o'tadi.
4. **Yig'ish**: FFmpeg 1920x1080 video, subtitr (.srt), miniatyura va 1080x1920 Short yasaydi.
5. **Yuklash (ixtiyoriy)**: YouTube'ning rasmiy API'si orqali, parolsiz.

Hammasi GitHub Actions'da, sizning kompyuteringizsiz ishlaydi. Public repo uchun narxi **0 so'm**.
Uzunligi: 3, 10 yoki 20 daqiqa.

---

## 1. Tekin kalitlarni oling (hammasi bepul, karta so'ramaydi)

| Secret nomi | Qayerdan | Majburiymi |
|---|---|---|
| `GEMINI_API_KEY` | https://aistudio.google.com/apikey : "Create API key" | Ha |
| `PEXELS_API_KEY` | https://www.pexels.com/api/ : ro'yxatdan o'tib "Your API Key" | Tavsiya (bo'lmasa Pixabay ishlaydi) |
| `PIXABAY_API_KEY` | https://pixabay.com/api/docs/ : kirgandan keyin sahifada kalitingiz chiqadi | Tavsiya |
| `GROQ_API_KEY` | https://console.groq.com/keys | Zaxira, tavsiya |
| `CLOUDFLARE_ACCOUNT_ID` | Cloudflare > Workers AI > Use REST API (1a-bo'lim) | AI kesma rasmlar uchun |
| `CLOUDFLARE_API_TOKEN` | o'sha sahifada "Create a Workers AI API Token" (1a-bo'lim) | AI kesma rasmlar uchun |
| `YT_TOKEN_JSON` | 5-bo'lim (o'z kompyuteringizda bir marta) | Faqat avtomatik yuklash uchun |

Kalitlarni hech kimga, hech qaysi chatga yubormang. Ular faqat GitHub Secrets'ga kiritiladi.

Eslatma: Gemini'ning tekin rejasida Google yuborilgan matnlardan o'z mahsulotlarini yaxshilash uchun foydalanishi mumkin.
Ssenariy mavzulari ochiq ma'lumot bo'lgani uchun bu muammo emas.

## 1a. AI kesma rasmlar uchun Cloudflare kaliti (tekin)

Raqiblar ishlatadigan "ichini ochib ko'rsatilgan" rasmlarni stok saytlar bermaydi, shuning uchun
ularni FLUX.1 schnell modeli Cloudflare'da tekin chizadi.

1. https://dash.cloudflare.com/sign-up da tekin akkaunt oching (karta so'ralmaydi).
2. **Workers AI** sahifasini oching (chap menyudagi AI bo'limida), **Use REST API** ni bosing.
3. **Create a Workers AI API Token** ni bosing, tayyor shablonni o'zgartirmay **Create API Token** ni bosing.
   Chiqqan tokenni nusxalang: bu `CLOUDFLARE_API_TOKEN`.
4. Shu sahifadagi **Account ID** ni nusxalang: bu `CLOUDFLARE_ACCOUNT_ID`.
5. Ikkalasini 3-bo'limdagidek GitHub Secrets'ga qo'ying.

Tekin limit: kuniga 10 000 "neuron", har kuni 05:00 da (Toshkent vaqti) yangilanadi.
Bitta rasm taxminan 58 neuron, ya'ni kuniga ~170 ta rasm. 10 daqiqalik videoga `mix` rejimida
taxminan 30-40 ta, `all` rejimida 70-80 ta rasm ketadi. Limit tugasa, qolgan kadrlar stokdan olinadi.

Litsenziya: FLUX.1 schnell modeli Apache-2.0 litsenziyasida. Black Forest Labs shartlarida
chiqqan rasmlarga egalik da'vo qilinmaydi va o'z rasmingizdan tijoriy maqsadda (YouTube ham)
foydalanishga ruxsat bor. Rasm to'liq odam chizgan deb ko'rsatish taqiqlanadi, shuning uchun video
tavsifiga "Ilustraciones generadas con IA" qatori o'zi qo'shiladi.

## 2. GitHub'ga joylang

1. https://github.com da akkaunt oching (tekin).
2. **New repository**: nomi masalan `asiviven-video`, turi **Public**
   (public repoda Actions daqiqalari cheklanmagan tekin; secret'lar baribir yashirin qoladi).
3. **Add file > Upload files**: zip ichidagi hamma narsani tashlang, "Commit changes".
4. `.github` papkasi yashirin bo'lgani uchun ba'zan yuklanmay qoladi. Repoda `.github/workflows/make_video.yml`
   ko'rinmasa: **Add file > Create new file**, nomiga `.github/workflows/make_video.yml` yozing,
   zip'dagi shu faylning ichini nusxalab qo'ying, "Commit".

## 3. Kalitlarni Secrets'ga qo'ying

Repo > **Settings > Secrets and variables > Actions > New repository secret**.
1-bo'limdagi har bir kalitni jadvaldagi nom bilan aynan shunday kiriting.

Ixtiyoriy sozlamalar (**Variables** yorlig'i):
- `ACCENT`: `latam` (standart, Lotin Amerikasi talaffuzi) yoki `es` (Ispaniya talaffuzi)
- `GEMINI_MODEL`: standart `gemini-3.5-flash` (ishlamasa tizim o'zi `gemini-3.1-flash-lite` ga o'tadi)
- `LLM_ORDER`: standart `gemini,groq`
- `AI_IMAGE_STEPS`: AI rasm sifati, 1 dan 8 gacha (standart `4`; 8 chiroyliroq, lekin limit ikki baravar tez tugaydi)
- `AI_IMAGE_MAX`: bitta videoga eng ko'p nechta AI rasm (standart `120`)

## 4. Video yasash

Repo > **Actions** > chapda **Video yasash** > **Run workflow**.

**1-qadam, ssenariy** (2-5 daqiqa):
- `stage`: `script`
- `topic`: mavzu, masalan `La vida dentro del rompehielos nuclear Lenin`
- `minutes`: 3, 10 yoki 20
- Run. Tugagach repoda `scripts/<nom>.md` paydo bo'ladi.

**2-qadam, tekshirish**: `scripts/<nom>.md` ni oching, qalam belgisini bosib matnni tuzating.
Raqam va sanalarni, ayniqsa `## Fuentes` bo'limini tekshiring: AI ba'zan xato qiladi.
`_[video: icebreaker arctic]_` qatorlari qaysi tasvir qidirilishini bildiradi (inglizcha), ularni ham o'zgartirsa bo'ladi.
`_[ai: cutaway of ...]_` qatorlari AI kesma rasmda nima chizilishini bildiradi (inglizcha). Uslub (kesma, ichida odamlar)
o'zi qo'shiladi, siz faqat joy va odamlar nima qilayotganini yozasiz.

**3-qadam, video** (10 daqiqalik video taxminan 20-40 daqiqa ishlaydi):
- `stage`: `video`
- `script_file`: `scripts/<nom>.md`
- `voice`, `subtitles`, `shorts` ni tanlang, `upload` o'chiq qolsin (5-bo'limga qarang).
- `ai_images`: `mix` (standart: har sahna AI kesma rasm bilan boshlanadi, keyin stok video),
  `all` (hamma kadr AI rasm, stok faqat zaxira) yoki `off` (faqat stok).
  AI rasmlar sekin yaqinlashib yoki yonga siljib harakatlanadi; Short ham shu videodan qirqiladi.
- Tugagach, ishga tushirilgan jarayon sahifasining pastida **Artifacts > natija-N** ni yuklab oling.
  Ichida: `video.mp4`, `short.mp4`, `thumbnail.jpg`, `subs.srt`, `title.txt`, `description.txt`, `credits.txt`.
  Fayllar 3 kun saqlanadi.

`stage: all` hammasini tekshiruvsiz birdan qiladi. Sinash uchun qulay, lekin kanalga qo'yishdan oldin tekshirish yaxshiroq.

Fon musiqasi kerak bo'lsa, `assets/music/` ga ruxsatli .mp3 qo'ying (u yerdagi README'ga qarang).

## 4a. Video sifati (17-dekabr yangilanishi)

- Kadr har ~3.5 soniyada almashadi (Variables'da `SHOT_SECONDS` bilan o'zgartirish mumkin).
- Har sahna uchun: AI rasm (sahnaning o'zi va 2 ta qo'shimcha burchak), Wikimedia Commons'dan arxiv surati,
  mavzuga mos stok video. Stok natija teglari qidiruv so'zlariga mos kelmasa olinmaydi.
  Hech narsa topilmasa, o'sha sahna rasmining yaqin (detal) kadri qo'yiladi.
- Ekranda sana/joy/raqam yozuvi va bob nomi chiqadi.
- Ssenariy kuchli gancho bilan boshlanadi va tomoshabinga savol bilan tugaydi.
- Kayfiyatga mos kinematik fon musiqasi va ovoz effektlari (shamol, muz, radio, motor...) kod bilan
  sintez qilinadi; ovoz paytida musiqa pasayadi. O'z musiqangiz uchun: assets/music/README.md.
- AI rasm byudjeti `AI_IMAGE_MAX` (standart 120) sahnalarga teng bo'linadi. Cloudflare tekin limiti
  kuniga ~170 rasm: 20 daqiqalik video kuniga bittadan ko'p bo'lsa, ikkinchisi stok/arxivga tushadi.

## 5. YouTube'ga avtomatik yuklash (ixtiyoriy)

Parolingiz hech qachon kerak emas. Ruxsatni Google sahifasida o'zingiz berasiz.

1. https://console.cloud.google.com da yangi loyiha oching.
2. **APIs & Services > Library**: "YouTube Data API v3" ni yoqing (Enable).
3. **OAuth consent screen**: External, ilova nomi va emailingiz; **Test users** ga o'z Gmail'ingizni qo'shing.
4. **Credentials > Create credentials > OAuth client ID > Desktop app**. JSON'ni yuklab oling,
   nomini `client_secret.json` qiling.
5. O'z kompyuteringizda (Python 3.10+): shu papkaga `client_secret.json` ni qo'ying va
   ```
   pip install google-auth-oauthlib
   python auth_local.py
   ```
   Brauzer ochiladi, kanalingizni tanlab ruxsat bering. Chiqqan JSON'ni `YT_TOKEN_JSON` secret'iga qo'ying.

Muhim cheklovlar:
- **7 kun**: OAuth ilova "Testing" holatida bo'lsa, ruxsat 7 kundan keyin tugaydi va 5-qadamni qaytarish kerak.
  Buni oldini olish uchun consent screen'da **Publish app** ("In production") qiling.
- **Private qulf**: tekshiruvdan (audit) o'tmagan API loyihasi yuklagan videolar YouTube tomonidan
  doimiy **private** bo'lib qoladi va ularni ochib bo'lmaydi. Tekin audit uchun ariza:
  https://support.google.com/youtube/contact/yt_api_form
  (qoidalar: https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits)
  Audit o'tguncha videolarni Artifacts'dan yuklab olib, **YouTube Studio** orqali o'zingiz qo'ying.
- Kuniga 100 tagacha yuklash mumkin; miniatyura qo'yish uchun kanal telefon orqali tasdiqlangan bo'lishi kerak.

## 6. Kanal xavfsizligi va monetizatsiya

- YouTube 2026-yildan bir xil shablonda, takrorlanuvchi AI kontentni monetizatsiyadan chiqaradi.
  Har videoda bitta aniq savol bering, faktlarni tekshiring, mavzularni takrorlamang.
- Haqiqiy odam yoki voqeani realistik tarzda soxtalashtirgan kontent bo'lsa, Studio'da "Altered content" belgisini qo'ying.
  Kesma rasmlar chizma uslubida bo'lgani uchun odatda shart emas, lekin rasm haqiqiy fotoga o'xshab qolsa, belgilang.
- AI rasmdagi raqam, yozuv va texnik tafsilotlar noto'g'ri bo'lishi mumkin: videoni chiqarishdan oldin ko'rib chiqing.
- `credits.txt` dagi mualliflar tavsifda umumiy qilib eslatiladi (Pexels, Pixabay va AI rasmlar).

## 7. Keyinroq pullikka o'tish

- Ssenariy sifati: `OPENAI_API_KEY` secret qo'shing va Variables'da `LLM_ORDER` = `openai,gemini,groq`.
  Model `OPENAI_MODEL` variable bilan o'zgaradi.
- Ovoz va avtomatik rejalashtirish keyingi bosqichda qo'shiladi.

## Tekin limitlar (taxminiy)

| Xizmat | Limit |
|---|---|
| Gemini | Aniq raqam AI Studio'da; har kuni yarim tunda (Tinch okeani vaqti) yangilanadi |
| Groq | modelga qarab, masalan kuniga 100 so'rov |
| Pexels | soatiga 200, oyiga 20 000 so'rov |
| Pixabay | 60 soniyada 100 so'rov |
| Cloudflare Workers AI | kuniga 10 000 neuron, taxminan 170 ta AI rasm |
| GitHub Actions | public repoda tekin |
| YouTube API | kuniga 100 ta yuklash |

## O'z kompyuteringizda ishga tushirish (ixtiyoriy)

Python 3.10-3.12 va FFmpeg kerak.
```
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
set GEMINI_API_KEY=...          (Windows)   |   export GEMINI_API_KEY=...   (Mac/Linux)
python -m asiviven script --topic "La vida dentro de un submarino" --minutes 3
python -m asiviven video --script scripts/<nom>.md --shorts --ai-images mix
```
