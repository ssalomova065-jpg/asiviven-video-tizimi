"""Qisqa realistik reel (POV va h.k.): Gemini Omni Flash bilan matndan video.

Eslatma: Google'ning eski Veo preview modellari Gemini API'da 2026-yil 22-oktyabrda
o'chirildi, o'rniga gemini-omni-1.1-flash keldi. U tekin rejada ishlamaydi:
GEMINI_API_KEY to'lovli (billing yoqilgan) loyihadan bo'lishi kerak.

  python -m asiviven.omni_reel --prompt "..." --aspect 9:16 --resolution 720p --out output/reel.mp4
"""
from __future__ import annotations

import argparse
import base64
import os
import sys
import time
from pathlib import Path

MODEL = os.environ.get("OMNI_MODEL", "gemini-omni-1.1-flash")


def generate(prompt: str, aspect: str, resolution: str, out: Path) -> Path:
    from google import genai  # pip install google-genai

    if not os.environ.get("GEMINI_API_KEY"):
        sys.exit("GEMINI_API_KEY berilmagan")
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    out.parent.mkdir(parents=True, exist_ok=True)

    print(f"{MODEL}: video so'raldi ({aspect}, {resolution})", flush=True)
    interaction = client.interactions.create(
        model=MODEL,
        input=prompt,
        response_format={
            "type": "video",
            "aspect_ratio": aspect,
            "resolution": resolution,
            "delivery": "uri",
        },
    )
    video = interaction.output_video
    uri = getattr(video, "uri", None)
    if uri:
        # URI oxirida ":download?alt=media" kabi qo'shimcha bo'lishi mumkin
        file_id = uri.split("/files/")[-1].split(":")[0].split("?")[0]
        for _ in range(180):  # 15 daqiqagacha kutamiz
            info = client.files.get(name=f"files/{file_id}")
            state = info.state.name
            if state == "ACTIVE":
                break
            if state == "FAILED":
                sys.exit("Video yaratilmadi (FAILED)")
            time.sleep(5)
        else:
            sys.exit("Video 15 daqiqada tayyor bo'lmadi")
        client.files.download(file=uri, destination=str(out))
    else:
        out.write_bytes(base64.b64decode(video.data))
    print(f"Tayyor: {out} ({out.stat().st_size // 1024} KB)", flush=True)
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prompt", required=True)
    p.add_argument("--aspect", default="9:16", choices=["9:16", "16:9"])
    p.add_argument("--resolution", default="720p", choices=["360p", "720p", "1080p", "4k"])
    p.add_argument("--out", default="output/reel.mp4")
    a = p.parse_args()
    generate(a.prompt, a.aspect, a.resolution, Path(a.out))


if __name__ == "__main__":
    main()
