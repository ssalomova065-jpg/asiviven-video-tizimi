"""Navbatdagi video mavzusi (jadval bo'yicha ishga tushganda).

scripts/topics.txt dagi navbatdan hali ishlatilmagan birinchi mavzu olinadi va
scripts/used_topics.txt ga yoziladi (video muvaffaqiyatli bo'lsa, repoga saqlanadi).
Navbat tugasa, Gemini ishlatilganlarni takrorlamaydigan yangi viral mavzu taklif qiladi.
Ishlatish: python -m asiviven.topics  (oxirgi qator = mavzu)
"""
from __future__ import annotations

import re
from pathlib import Path

QUEUE = Path("scripts/topics.txt")
USED = Path("scripts/used_topics.txt")


def _norm(text: str) -> str:
    return re.sub(r"\W+", " ", text.lower()).strip()


def _lines(path: Path) -> list[str]:
    if not path.exists():
        return []
    return [x.strip() for x in path.read_text(encoding="utf-8").splitlines()
            if x.strip() and not x.strip().startswith("#")]


def _suggest(used: list[str]) -> str:
    from .llm import generate_json
    from .script import CHANNEL
    done = "\n".join(f"- {u}" for u in used[-80:])
    r = generate_json(f"""{CHANNEL}
Temas ya publicados (no repetir ni proponer uno parecido):
{done}

Propón UN tema nuevo para el próximo video largo: una historia real, muy conocida y bien documentada,
con gran potencial viral (supervivencia extrema, desastre histórico, vida en un lugar imposible),
con una cifra o un dato que impacte desde el título.
Devuelve JSON: {{"topic": "tema en español, máximo 90 caracteres"}}""")
    topic = str(r.get("topic", "")).strip()
    if not topic:
        raise SystemExit("Yangi mavzu topilmadi")
    return topic


def pick() -> str:
    used = _lines(USED)
    seen = {_norm(u) for u in used}
    topic = next((t for t in _lines(QUEUE) if _norm(t) not in seen), "") or _suggest(used)
    USED.parent.mkdir(parents=True, exist_ok=True)
    with USED.open("a", encoding="utf-8") as f:
        f.write(topic + "\n")
    return topic


if __name__ == "__main__":
    print(pick())
