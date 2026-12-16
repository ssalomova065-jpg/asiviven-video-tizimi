"""Ssenariy: reja -> boblar -> sahnalar -> sarlavha/tavsif/teglar."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .llm import generate_json

WORDS_PER_MINUTE = 145  # ispancha hikoya tezligi (taxminiy)

CHANNEL = (
    "Canal de YouTube en español 'Así Viven': la vida dentro de los gigantes del mundo. "
    "Historias reales de personas que vivieron y trabajaron dentro de barcos, rompehielos, "
    "submarinos, plataformas, minas, estaciones polares y trenes extremos. Tono: documental, "
    "cercano, preciso, con cifras concretas. Nunca sensacionalista ni morboso, sin glorificar "
    "tragedias. Público: hispanohablantes de Latinoamérica y España."
)

SYSTEM = (
    "Eres guionista senior de documentales para YouTube. " + CHANNEL +
    " Escribes en español neutro, frases cortas para narración en voz alta, sin acotaciones, "
    "sin emojis, sin markdown dentro del texto narrado. Cada video responde UNA pregunta concreta. "
    "Si no estás seguro de un dato, no lo inventes: formula la frase sin la cifra."
)


def chapter_count(minutes: float) -> int:
    return max(3, min(10, round(minutes / 2.2)))


def make_plan(topic: str, minutes: float, notes: str = "") -> dict:
    n = chapter_count(minutes)
    prompt = f"""
Tema propuesto por el autor: {topic}
Duración objetivo: {minutes} minutos (unas {int(minutes * WORDS_PER_MINUTE)} palabras de narración).
Notas del autor: {notes or "ninguna"}

Crea el plan del video. Devuelve JSON con estas claves:
- "question": la pregunta única que responde el video (empieza con ¿Por qué / ¿Cómo / ¿Qué).
- "title": título para YouTube de máximo 70 caracteres, con número o año si existe.
- "hook": idea del gancho de los primeros 20 segundos.
- "chapters": lista de {n} capítulos; cada uno con "title" (corto, con dato concreto),
  "goal" (qué cuenta) y "share" (fracción del tiempo; la suma = 1).
  El primer capítulo es el gancho y la presentación de la pregunta; el último responde la pregunta.
- "sources": 3-6 fuentes reales y conocidas (libros, archivos, museos) que el autor debe verificar.
"""
    plan = generate_json(prompt, SYSTEM)
    chapters = plan.get("chapters") or []
    if not chapters:
        raise ValueError("Rejada boblar yo'q")
    total = sum(float(c.get("share", 1)) for c in chapters) or 1
    for c in chapters:
        c["share"] = float(c.get("share", 1)) / total
    plan["minutes"] = minutes
    plan["topic"] = topic
    return plan


def write_chapter(plan: dict, idx: int, previous_tail: str) -> list[dict]:
    ch = plan["chapters"][idx]
    words = max(60, int(plan["minutes"] * WORDS_PER_MINUTE * ch["share"]))
    scenes = max(2, round(words / 45))
    outline = "\n".join(f"{i + 1}. {c['title']}: {c.get('goal', '')}" for i, c in enumerate(plan["chapters"]))
    prompt = f"""
Pregunta del video: {plan['question']}
Título: {plan['title']}
Plan completo:
{outline}

Escribe SOLO el capítulo {idx + 1}: "{ch['title']}" ({ch.get('goal', '')}).
Extensión: unas {words} palabras en total, repartidas en {scenes} escenas.
{"Empieza con el gancho: " + plan.get('hook', '') if idx == 0 else "Continúa de forma natural desde: " + previous_tail}
{"Termina respondiendo claramente la pregunta y pide comentar qué gigante abrimos después." if idx == len(plan['chapters']) - 1 else "No cierres el video todavía."}

Devuelve JSON: {{"scenes": [{{"text": "...", "query": "...", "kind": "video", "image": "..."}}]}}
- "text": narración en español de esa escena (2-4 frases).
- "query": 2-4 palabras EN INGLÉS para buscar material de archivo (ej. "icebreaker ship arctic").
- "kind": "video" o "photo".
- "image": 1 frase EN INGLÉS que describe la imagen que debe verse MIENTRAS se narra este texto:
  muestra exactamente lo que dice la narración (el objeto, lugar o momento concreto, con su nombre real,
  las personas y lo que hacen, el ambiente). Empieza por el sujeto principal, nada genérico ni decorativo
  (ej. para "el conductor viaja recostado bajo el cañón": "M1 Abrams tank driver lying back in the narrow
  front hull compartment under the main gun, steering handles and periscope in front of him").
  Usa vista en corte solo si la escena habla de lo que hay dentro. Sin nombres de personas reales, sin texto,
  sin violencia explícita.
"""
    data = generate_json(prompt, SYSTEM)
    out = []
    for s in data.get("scenes", []):
        text = (s.get("text") or "").strip()
        if text:
            out.append({
                "text": text,
                "query": (s.get("query") or plan.get("topic", "ship")).strip(),
                "kind": s.get("kind", "video") if s.get("kind") in ("video", "photo") else "video",
                "chapter": idx,
                "image": (s.get("image") or "").strip(),
            })
    if not out:
        raise ValueError(f"{idx + 1}-bob bo'sh keldi")
    return out


def make_metadata(plan: dict, scenes: list[dict]) -> dict:
    sample = " ".join(s["text"] for s in scenes)[:6000]
    prompt = f"""
Título de trabajo: {plan['title']}
Pregunta: {plan['question']}
Guion (extracto): {sample}

Devuelve JSON con:
- "title": título final de YouTube (máx. 70 caracteres, pregunta o cifra fuerte, sin clickbait falso).
- "description": 2 párrafos en español que resumen el video sin revelar el final.
- "tags": 10-15 etiquetas en español relacionadas solo con el tema.
- "hashtags": 3 hashtags.
- "thumbnail_text": 1-3 palabras en MAYÚSCULAS para la miniatura (una cifra si existe, ej. "-50°C").
- "short_title": título para un YouTube Short de máximo 60 caracteres.
"""
    return generate_json(prompt, SYSTEM)


def build_script(topic: str, minutes: float, notes: str = "") -> dict:
    print("1/3 Reja tuzilyapti...")
    plan = make_plan(topic, minutes, notes)
    scenes: list[dict] = []
    for i in range(len(plan["chapters"])):
        print(f"2/3 {i + 1}-bob yozilyapti: {plan['chapters'][i]['title']}")
        tail = scenes[-1]["text"] if scenes else ""
        scenes.extend(write_chapter(plan, i, tail))
    print("3/3 Sarlavha, tavsif, teglar...")
    meta = make_metadata(plan, scenes)
    return {"plan": plan, "scenes": scenes, "meta": meta}


def save_script(data: dict, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "script.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    plan, meta = data["plan"], data["meta"]
    lines = [f"# {meta.get('title', plan['title'])}", "", f"**Pregunta:** {plan['question']}", ""]
    for i, ch in enumerate(plan["chapters"]):
        lines += [f"## {i + 1}. {ch['title']}", ""]
        for s in data["scenes"]:
            if s["chapter"] == i:
                lines.append(s["text"])
                if s.get("image"):
                    lines.append(f"_[ai: {s['image']}]_")
                lines += [f"_[{s['kind']}: {s['query']}]_", ""]
    lines += ["## Fuentes (TEKSHIRING!)", ""] + [f"- {x}" for x in plan.get("sources", [])]
    words = sum(len(s["text"].split()) for s in data["scenes"])
    lines += ["", f"_So'zlar: {words}, taxminiy uzunlik: {words / WORDS_PER_MINUTE:.1f} daqiqa_"]
    (folder / "script.md").write_text("\n".join(lines), encoding="utf-8")


SCENE_TAG = re.compile(r"^_\[(video|photo):\s*(.*?)\]_$")
AI_TAG = re.compile(r"^_\[ai:\s*(.*?)\]_$")


def scenes_from_markdown(md: str) -> tuple[str | None, list[dict], list[str]]:
    """Tahrirlangan script.md dan sarlavha, sahnalar va bob nomlarini qayta o'qiydi."""
    title, scenes, buf, chapter, headings, image = None, [], [], -1, [], ""
    for raw in md.splitlines():
        line = raw.strip()
        if line.startswith("# ") and title is None:
            title = line[2:].strip()
            continue
        if line.startswith("## "):
            if "Fuentes" in line:
                break
            chapter += 1
            headings.append(re.sub(r"^\d+\.\s*", "", line[3:].strip()))
            buf, image = [], ""
            continue
        if line.startswith("**Pregunta:**") or (line.startswith("_") and line.startswith("_So'zlar")):
            continue
        a = AI_TAG.match(line)
        if a:
            image = a.group(1).strip()
            continue
        m = SCENE_TAG.match(line)
        if m:
            text = " ".join(buf).strip()
            if text:
                scenes.append({"text": text, "kind": m.group(1), "query": m.group(2).strip() or "ocean",
                               "chapter": max(chapter, 0), "image": image})
            buf, image = [], ""
        elif line:
            buf.append(line)
    if buf and " ".join(buf).strip():
        scenes.append({"text": " ".join(buf).strip(), "kind": "photo", "query": "ocean ship",
                       "chapter": max(chapter, 0), "image": image})
    return title, scenes, headings


def load_script(path: Path) -> dict:
    """script.json yoki tahrirlangan script.md (yonida script.json bo'lishi kerak)."""
    path = Path(path)
    if path.suffix.lower() == ".md":
        js = path.with_suffix(".json")
        if not js.exists():
            raise FileNotFoundError(f"{path} yonida {js.name} topilmadi")
        data = json.loads(js.read_text(encoding="utf-8"))
        title, scenes, headings = scenes_from_markdown(path.read_text(encoding="utf-8"))
        if not scenes:
            raise ValueError(f"{path} ichida sahna topilmadi")
        data["scenes"] = scenes
        if headings:
            old = data["plan"].get("chapters", [])
            data["plan"]["chapters"] = [
                {**(old[i] if i < len(old) else {}), "title": h} for i, h in enumerate(headings)]
        if title:
            data["meta"]["title"] = title
    else:
        data = json.loads(path.read_text(encoding="utf-8"))
    for k in ("plan", "scenes", "meta"):
        if k not in data:
            raise ValueError(f"Ssenariy faylida '{k}' yo'q: {path}")
    return data
