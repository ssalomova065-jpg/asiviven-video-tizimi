"""Ssenariy: reja -> boblar -> sahnalar -> sarlavha/tavsif/teglar."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .llm import generate_json
from .sfx import MOODS, SFX_TYPES

WORDS_PER_MINUTE = 145  # ispancha hikoya tezligi (taxminiy)

CHANNEL = (
    "Canal de YouTube en español 'Así Viven': cómo vivieron y sobrevivieron personas reales en "
    "situaciones extremas: dentro de barcos, rompehielos, submarinos, minas, estaciones polares y naves, "
    "y supervivientes de desastres históricos famosos. Tono: documental, "
    "cercano, preciso, con cifras concretas. Nunca sensacionalista ni morboso, sin glorificar "
    "tragedias. Público: hispanohablantes de Latinoamérica y España."
)

SYSTEM = (
    "Eres guionista senior de documentales para YouTube. " + CHANNEL +
    " Escribes en español neutro, frases cortas para narración en voz alta, sin acotaciones, "
    "sin emojis, sin markdown dentro del texto narrado. Cada video responde UNA pregunta concreta. "
    "Si no estás seguro de un dato, no lo inventes: formula la frase sin la cifra. "
    "Narras como un documental de suspense: tensión, detalles sensoriales (frío, ruido, miedo), "
    "frases cortas que dejan una pregunta abierta para que el espectador siga mirando. "
    "Nunca empieces con saludos ni con 'En este video'."
)


def chapter_count(minutes: float) -> int:
    return max(3, min(10, round(minutes / 2.2)))


def make_plan(topic: str, minutes: float, notes: str = "") -> dict:
    n = chapter_count(minutes)
    prompt = f"""
Tema propuesto por el autor: {topic}
Duración objetivo: {minutes} minutos (unas {int(minutes * WORDS_PER_MINUTE)} palabras de narración).
Notas del autor: {notes or "ninguna"}
Las cifras y fechas del tema pueden ser aproximadas: compruébalas con lo que dicen las fuentes históricas
fiables y usa el dato correcto (no el del tema). Si las fuentes no coinciden, usa una forma prudente
("casi tres meses", "más de una semana") y nunca inventes una cifra exacta.

Crea el plan del video. Devuelve JSON con estas claves:
- "question": la pregunta única que responde el video (empieza con ¿Por qué / ¿Cómo / ¿Qué).
- "title": título para YouTube de máximo 70 caracteres, con número o año si existe.
- "hook": la PRIMERA FRASE del video, palabra por palabra. Debe ser un gancho fuerte: un año, una cifra
  extrema o un peligro concreto, y una pregunta o giro que obligue a seguir mirando. Ejemplo de estilo:
  "En 1928, a 25 grados bajo cero, dieciséis hombres estaban condenados a morir sobre el hielo... pero
  una pequeña radio lo cambió todo." Máximo 35 palabras. Sin saludos. Empieza en el momento más intenso
  de la historia (in medias res), no en el contexto.
- "mystery": UNA pregunta o misterio concreto que se plantea en los primeros 30 segundos y SOLO se
  resuelve en el último capítulo, para que el espectador se quede hasta el final.
- "final_question": pregunta directa al espectador para el final, que invite a comentar con su opinión
  (ej. "¿Tú habrías aguantado 48 días sobre el hielo? Escríbelo en los comentarios.").
- "music": ambiente musical del video, uno de {list(MOODS)}.
- "visual_keywords": 2-4 palabras EN INGLÉS que describen visualmente el tema (lugar, época, objeto),
  para buscar material de archivo (ej. "arctic ice airship 1928").
- "setting": 1 frase corta EN INGLÉS con los hechos visuales del lugar y la época (ej. "Arctic Ocean pack ice
  north of Svalbard, 1928, no land, no trees"). Se añade a cada imagen.
- "avoid": 4-10 palabras EN INGLÉS de cosas que NO deben verse porque serían un error de geografía, época o tema
  (ej. para el Ártico: "penguin", "antarctica", "tree", "house", "modern ship", "cruise ship").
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
    plan["avoid"] = [str(x).lower() for x in plan.get("avoid") or []]
    return plan


def write_chapter(plan: dict, idx: int, previous_tail: str) -> list[dict]:
    ch = plan["chapters"][idx]
    words = max(60, int(plan["minutes"] * WORDS_PER_MINUTE * ch["share"]))
    scenes = max(2, round(words / 30))
    outline = "\n".join(f"{i + 1}. {c['title']}: {c.get('goal', '')}" for i, c in enumerate(plan["chapters"]))
    prompt = f"""
Pregunta del video: {plan['question']}
Título: {plan['title']}
Lugar y época (las imágenes deben respetarlo): {plan.get('setting', '')}
Plan completo:
{outline}

Escribe SOLO el capítulo {idx + 1}: "{ch['title']}" ({ch.get('goal', '')}).
Extensión: unas {words} palabras en total, repartidas en {scenes} escenas.
{"La PRIMERA escena empieza exactamente con esta frase de gancho: " + plan.get('hook', '') + " Después presenta la pregunta del video en 1-2 frases y deja planteado este misterio sin resolverlo: " + plan.get('mystery', '') if idx == 0 else "El capítulo anterior terminó con esta frase: «" + previous_tail + "». NO la repitas ni la parafrasees: empieza directamente con lo que pasa después."}
{"Resuelve el misterio del inicio (" + plan.get('mystery', '') + "), responde claramente la pregunta y TERMINA la última escena con esta pregunta al espectador: " + plan.get('final_question', '¿Y tú qué opinas? Escríbelo en los comentarios.') if idx == len(plan['chapters']) - 1 else "No cierres el video todavía; termina el capítulo con una frase que dé ganas de seguir mirando."}

Devuelve JSON: {{"scenes": [{{"text": "...", "query": "...", "kind": "video", "image": "...", "shots": ["...", "..."], "caption": "", "sfx": "none", "archive": ""}}]}}
- "text": narración en español de esa escena (1-3 frases, unas 30 palabras).
- "query": 2-4 palabras EN INGLÉS, concretas y visuales, que SIEMPRE incluyen el sujeto o lugar de este tema
  (ej. "arctic sea ice", "airship over ice", nunca palabras sueltas genéricas como "giant", "machine", "people").
- "kind": "video" o "photo".
- "image": 1 frase EN INGLÉS que describe la imagen que debe verse MIENTRAS se narra este texto:
  muestra exactamente lo que dice la narración (el objeto, lugar o momento concreto, con su nombre real,
  las personas y lo que hacen, el ambiente). Empieza por el sujeto principal, nada genérico ni decorativo
  (ej. para "el conductor viaja recostado bajo el cañón": "M1 Abrams tank driver lying back in the narrow
  front hull compartment under the main gun, steering handles and periscope in front of him").
  Usa vista en corte solo si la escena habla de lo que hay dentro. Las caras y el ambiente deben tener el mismo
  tono que la narración (cansancio, miedo, tensión): nunca sonrisas si se narra sufrimiento. Sin nombres de personas reales, sin texto,
  sin violencia explícita. Respeta el lugar y la época: nada de animales, plantas, edificios o vehículos que
  no existan allí o entonces. Si aparece un barco, vehículo o aparato real, describe su aspecto real (tipo,
  número de chimeneas o motores, color del casco, época), no solo su nombre. Nunca objetos con letras o
  números (carteles, papeles, cuadernos, pantallas, etiquetas, esferas): la IA dibuja letras falsas.
- "shots": 2 frases EN INGLÉS más, cada una otra imagen distinta del MISMO momento (otro detalle, otro ángulo,
  un primer plano de un objeto o de las manos, el paisaje alrededor). Mismas reglas que "image".
- "caption": texto corto para la pantalla SOLO si la escena menciona una fecha, lugar o cifra clave
  (ej. "Mayo de 1928 · Ártico", "-25 °C", "48 días"); si no, "". Máximo 30 caracteres, en español.
- "sfx": sonido de ambiente que encaja con lo que se narra, uno de {SFX_TYPES} ("none" si nada encaja).
- "archive": si la escena trata de un hecho, lugar, persona o vehículo histórico real que tiene fotos de época,
  2-5 palabras EN INGLÉS para buscar esa foto en Wikimedia Commons (ej. "airship Italia 1928"); si no, "".
"""
    data = generate_json(prompt, SYSTEM)
    out = []
    for s in data.get("scenes", []):
        text = (s.get("text") or "").strip()
        if text:
            shots = [str(x).strip() for x in (s.get("shots") or []) if str(x).strip()][:3]
            sfx = (s.get("sfx") or "none").strip().lower()
            out.append({
                "text": text,
                "query": (s.get("query") or plan.get("visual_keywords") or plan.get("topic", "ship")).strip(),
                "kind": s.get("kind", "video") if s.get("kind") in ("video", "photo") else "video",
                "chapter": idx,
                "image": (s.get("image") or "").strip(),
                "shots": shots,
                "caption": (s.get("caption") or "").strip()[:40],
                "sfx": sfx if sfx in SFX_TYPES else "none",
                "archive": (s.get("archive") or "").strip(),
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


def _norm(t: str) -> str:
    return re.sub(r"[^a-z0-9áéíóúñü]+", " ", t.lower()).strip()


def ensure_hook_and_question(plan: dict, scenes: list[dict]) -> None:
    """Gemini unutgan bo'lsa ham: video gancho bilan boshlanadi va tomoshabinga savol bilan tugaydi."""
    if plan.get("music") not in MOODS:
        plan["music"] = "tense"
    hook = (plan.get("hook") or "").strip()
    if scenes and hook and _norm(hook)[:40] not in _norm(scenes[0]["text"]):
        scenes[0]["text"] = hook + " " + scenes[0]["text"]
    q = (plan.get("final_question") or "").strip()
    if scenes and q and _norm(q)[:30] not in _norm(scenes[-1]["text"]):
        scenes[-1]["text"] = scenes[-1]["text"].rstrip() + " " + q


def _key(sentence: str) -> str:
    return re.sub(r"\W+", " ", sentence.lower()).strip()


def drop_repeats(done: list[dict], new: list[dict]) -> list[dict]:
    """Yangi bob oldingi bob oxiridagi jumlalarni qaytarmasin (15-videoda 4 joyda gap ~7 s keyin
    qayta o'qilgandi): oldingi 3 sahnada bor jumla yangi bobdan olib tashlanadi."""
    import difflib
    recent = [_key(x) for s in done[-3:] for x in re.split(r"(?<=[.!?…])\s+", s["text"]) if x.strip()]
    before = sum(len(s["text"]) for s in new)
    out = []
    for s in new:
        keep = []
        for x in re.split(r"(?<=[.!?…])\s+", s["text"]):
            k = _key(x)
            if k and not any(difflib.SequenceMatcher(None, k, r).ratio() > 0.8 for r in recent):
                keep.append(x.strip())
        if keep:
            s["text"] = " ".join(keep)
            out.append(s)
        recent += [_key(x) for x in keep]
    if before != sum(len(s["text"]) for s in out):
        print("    [ssenariy] takrorlangan jumlalar olib tashlandi")
    return out


def build_script(topic: str, minutes: float, notes: str = "") -> dict:
    print("1/3 Reja tuzilyapti...")
    plan = make_plan(topic, minutes, notes)
    scenes: list[dict] = []
    for i in range(len(plan["chapters"])):
        print(f"2/3 {i + 1}-bob yozilyapti: {plan['chapters'][i]['title']}")
        tail = scenes[-1]["text"] if scenes else ""
        scenes.extend(drop_repeats(scenes, write_chapter(plan, i, tail)))
    ensure_hook_and_question(plan, scenes)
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
                extra = {k: s[k] for k in EXTRA_KEYS if s.get(k)}
                if extra:
                    lines.append(f"_[extra: {json.dumps(extra, ensure_ascii=False)}]_")
                lines += [f"_[{s['kind']}: {s['query']}]_", ""]
    lines += ["## Fuentes (TEKSHIRING!)", ""] + [f"- {x}" for x in plan.get("sources", [])]
    words = sum(len(s["text"].split()) for s in data["scenes"])
    lines += ["", f"_So'zlar: {words}, taxminiy uzunlik: {words / WORDS_PER_MINUTE:.1f} daqiqa_"]
    (folder / "script.md").write_text("\n".join(lines), encoding="utf-8")


SCENE_TAG = re.compile(r"^_\[(video|photo):\s*(.*?)\]_$")
AI_TAG = re.compile(r"^_\[ai:\s*(.*?)\]_$")
EXTRA_TAG = re.compile(r"^_\[extra:\s*(\{.*\})\]_$")
EXTRA_KEYS = ("shots", "caption", "sfx", "archive")


def scenes_from_markdown(md: str) -> tuple[str | None, list[dict], list[str]]:
    """Tahrirlangan script.md dan sarlavha, sahnalar va bob nomlarini qayta o'qiydi."""
    title, scenes, buf, chapter, headings, image, extra = None, [], [], -1, [], "", {}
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
            buf, image, extra = [], "", {}
            continue
        if line.startswith("**Pregunta:**") or (line.startswith("_") and line.startswith("_So'zlar")):
            continue
        a = AI_TAG.match(line)
        if a:
            image = a.group(1).strip()
            continue
        e = EXTRA_TAG.match(line)
        if e:
            try:
                extra = json.loads(e.group(1))
            except ValueError:
                extra = {}
            continue
        m = SCENE_TAG.match(line)
        if m:
            text = " ".join(buf).strip()
            if text:
                scenes.append({"text": text, "kind": m.group(1), "query": m.group(2).strip() or "ocean",
                               "chapter": max(chapter, 0), "image": image,
                               **{k: extra[k] for k in EXTRA_KEYS if k in extra}})
            buf, image, extra = [], "", {}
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
