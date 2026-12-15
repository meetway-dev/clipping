import logging
import re
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .timeline import frame_size, normalize_settings

logger = logging.getLogger(__name__)

MAX_QUESTION_IMAGES = 40
PLAN_CHUNK = 20
QUESTION_SIZE = (1024, 1024)
BANNED = re.compile(r"\b(flags?|maps?|logos?|brand names?|trademarks?|text|lettering|letters|signage|signs?|labels?|posters?|"
                    r"banners?|captions?|diagrams?|charts?|screenshots?|celebrit(?:y|ies))\b", re.I)
NEGATION = re.compile(r"\b(no|without|free of|avoid|never)\b", re.I)


def clean_prompt(prompt: Any) -> str:
    text = re.sub(r"\s+", " ", str(prompt or "")).strip()[:600]
    kept = [p for p in re.split(r"(?<=[.!?])\s+", text) if p and not (NEGATION.search(p) and BANNED.search(p))]
    text = " ".join(kept).strip()
    return "" if len(text) < 12 or BANNED.search(text) else text


def user_prompt(prompt: Any) -> str:
    text = re.sub(r"\s+", " ", str(prompt or "")).strip()[:600]
    text = " ".join(p for p in re.split(r"(?<=[.!?])\s+", text) if p and not (NEGATION.search(p) and BANNED.search(p))).strip()
    if len(text.split()) > 4:
        return text
    return f"{text.rstrip('.')}, as a detailed photographic background scene with a clear empty area in the center." if text else ""


def _question_digest(questions: List[Dict[str, Any]], limit: int = 40) -> str:
    return "\n".join(f"- {re.sub(r'\s+', ' ', str(q.get('question') or q.get('category') or '')).strip()[:140]}"
                     for q in questions[:limit] if q.get("question") or q.get("category"))

SYSTEM_PROMPT = (
    "You are the art director of a viral quiz channel. You write prompts for a photorealistic text-to-image model "
    "that cannot draw text, flags, maps, logos or real famous people accurately. Reply with JSON only."
)


def _orientation(settings: Dict[str, Any]) -> Tuple[str, str]:
    fmt = settings["format"]
    if fmt == "16:9":
        return "the right side of the frame", "the left half"
    if fmt == "1:1":
        return "the lower right of the frame", "the upper left"
    return "the lower half of the frame", "the upper half"


def needs(quiz: Dict[str, Any], settings: Dict[str, Any]) -> Dict[str, Any]:
    s = normalize_settings(settings)
    av = s["ai_visuals"]
    gen = av["generated"]
    out = {"background": False, "thumbnail": False, "questions": []}
    out["background"] = av["background"] and not s["background_image"] and "background_image" not in gen
    if out["background"]:
        from .creators import has_art
        out["background"] = not has_art(s["template"])
    out["thumbnail"] = (av["thumbnail"] and s["thumbnail"]["enabled"] and not s["thumbnail_image"]
                        and "thumbnail_image" not in gen)
    if av["questions"]:
        out["questions"] = [i for i, q in enumerate((quiz or {}).get("questions") or [])
                            if "grid" not in q and not q.get("image") and not q.get("visual")][:MAX_QUESTION_IMAGES]
    return out


def any_needed(n: Dict[str, Any]) -> bool:
    return bool(n["background"] or n["thumbnail"] or n["questions"])


def _answer_text(q: Dict[str, Any]) -> str:
    ans = q.get("correctAnswer")
    return next((o.get("text", "") for o in q.get("options") or [] if o.get("id") == ans), "")


def _leaks(prompt: str, q: Dict[str, Any]) -> bool:
    low = prompt.lower()
    for o in q.get("options") or []:
        text = str(o.get("text") or "").strip().lower()
        if len(text) >= 3 and re.search(r"(?<!\w)" + re.escape(text) + r"(?!\w)", low):
            return True
    return False


def safe_question_prompt(prompt: Any, q: Dict[str, Any]) -> str:
    text = clean_prompt(prompt)
    return "" if not text or _leaks(text, q) else text


def fallback_plan(quiz: Dict[str, Any], settings: Dict[str, Any]) -> Dict[str, Any]:
    s = normalize_settings(settings)
    title = re.sub(r"\s+", " ", str(quiz.get("title") or "general knowledge")).strip()[:80]
    subject, empty = _orientation(s)
    return {
        "background": (f"A calm, atmospheric photographic background inspired by the topic \"{title}\". Soft focus, gentle depth "
                       "of field, rich but not busy colors, large clean empty area in the center, no people."),
        "thumbnail": (f"A surprised young person with wide eyes and an open mouth, pointing toward {empty}, placed in {subject}, "
                      "in front of a flat solid bright yellow background. Crisp studio light, high contrast, sharp focus, photorealistic."),
        "questions": {},
    }


def _default_llm(prompt: str) -> Any:
    from core.ai_engine import MultiModelAIEngine
    data, _ = MultiModelAIEngine.get_instance().generate_json(prompt, system_prompt=SYSTEM_PROMPT, role="primary", task="quiz", timeout=180.0)
    return data


def plan(quiz: Dict[str, Any], settings: Dict[str, Any], wanted: Dict[str, Any],
         llm: Optional[Callable[[str], Any]] = None) -> Dict[str, Any]:
    s = normalize_settings(settings)
    base = fallback_plan(quiz, s)
    result = {"background": base["background"], "thumbnail": base["thumbnail"], "questions": {}, "source": "fallback"}
    questions = quiz.get("questions") or []
    own = user_prompt(s["ai_visuals"]["background_prompt"])
    if own and not wanted.get("thumbnail") and not wanted.get("questions"):
        return {**result, "background": own, "source": "user"}
    subject, empty = _orientation(s)
    idxs = list(wanted.get("questions") or [])
    chunks = [idxs[i:i + PLAN_CHUNK] for i in range(0, len(idxs), PLAN_CHUNK)] or [[]]
    for n, chunk in enumerate(chunks):
        listing = "\n".join(f'{i + 1}. Q: {questions[i].get("question", "")} | correct answer (never show it): {_answer_text(questions[i])}'
                            for i in chunk)
        first = n == 0
        prompt = (
            f"Quiz title: {quiz.get('title') or ''}\nVideo format: {s['format']}\n"
            + ("Sample questions:\n" + "\n".join(f"- {q.get('question', '')}" for q in questions[:6]) + "\n" if first else "")
            + (f"Questions that may get a picture:\n{listing}\n" if chunk else "")
            + "\nReturn JSON: {"
            + ('"background": "...", "thumbnail": "...", ' if first else "")
            + '"questions": [{"i": <the question\'s number exactly as listed>, "image": true|false, "prompt": "..."}]}\n\nRules:\n'
            "- Every prompt is English, 1 to 3 full descriptive sentences, photorealistic photography.\n"
            + ("- background: a calm atmospheric scene that matches the quiz topic, softly blurred, large empty area in the "
               "center for quiz cards, no people.\n"
               f"- thumbnail: one striking subject (an expressive person reacting with shock or excitement, or a dramatic hero "
               f"object for the topic) placed in {subject}, bold clean background, empty space in {empty} for a headline.\n"
               if first else "")
            + "- question prompt: illustrate the subject or setting of the question WITHOUT showing, naming or hinting at the correct "
            "answer or any answer option.\n"
            "- image=false when the question is abstract, about numbers, dates, words, spelling, grammar or math, or when a fitting "
            "picture would need a flag, map, logo, brand, written text, a real named person or one specific famous landmark."
        )
        try:
            data = (llm or _default_llm)(prompt)
        except Exception as exc:
            logger.warning("Quiz visual planning fell back to defaults: %s", exc)
            break
        if not isinstance(data, dict):
            continue
        result["source"] = "ai"
        if first:
            for key in ("background", "thumbnail"):
                text = clean_prompt(data.get(key))
                if text:
                    result[key] = text
        for item in data.get("questions") or []:
            if not isinstance(item, dict):
                continue
            try:
                i = int(item.get("i")) - 1
            except (TypeError, ValueError):
                continue
            if i not in chunk:
                continue
            result["questions"][i] = safe_question_prompt(item.get("prompt"), questions[i]) if item.get("image") else ""
    if own:
        result["background"] = own
    return result


def background_prompt(quiz: Dict[str, Any], settings: Dict[str, Any], avoid: str = "",
                      llm: Optional[Callable[[str], Any]] = None) -> Dict[str, Any]:
    s = normalize_settings(settings)
    questions = (quiz or {}).get("questions") or []
    prompt = (
        f"Quiz title: {(quiz or {}).get('title') or ''}\nVideo format: {s['format']}\n"
        + f"All {len(questions)} questions:\n{_question_digest(questions)}\n"
        + (f"\nThe last idea was: {avoid[:600]}\nWrite a clearly different scene for the same subject: new setting, mood and colors.\n" if avoid else "")
        + '\nReturn JSON: {"theme": "...", "background": "..."}\n\nSteps:\n'
        "1. theme: read every question and name, in 2 to 6 words, the subject they share (for example \"human body and medicine\", "
        "\"world geography\", \"90s movies\"). If they are mixed, name the strongest common thread.\n"
        "2. background: a scene that clearly belongs to that theme, built from objects, places or materials the questions are about.\n\nRules:\n"
        "- English, 1 to 3 full descriptive sentences, photorealistic photography.\n"
        "- Calm and atmospheric, softly blurred, large empty area in the center for quiz cards, no people."
    )
    theme = ""
    try:
        data = (llm or _default_llm)(prompt)
        text = clean_prompt(data.get("background")) if isinstance(data, dict) else ""
        theme = re.sub(r"\s+", " ", str(data.get("theme") or "")).strip()[:80] if isinstance(data, dict) else ""
    except Exception as exc:
        logger.warning("Background prompt fell back to default: %s", exc)
        text = ""
    return {"prompt": text or fallback_plan(quiz or {}, s)["background"], "theme": theme if text else "", "source": "ai" if text else "fallback"}


def fill(quiz: Dict[str, Any], settings: Dict[str, Any], assets_dir: Path, studio=None,
         llm: Optional[Callable[[str], Any]] = None, progress: Optional[Callable[[str, int, int], None]] = None,
         cancelled: Optional[Callable[[], bool]] = None, release_llm: Optional[Callable[[], Any]] = None,
         only: Optional[str] = None) -> Dict[str, Any]:
    from core.image_studio import ImageStudio, ImageStudioError
    studio = studio or ImageStudio.get()
    s = normalize_settings(settings)
    quiz = {**quiz, "questions": [dict(q) for q in quiz.get("questions") or []]}
    report: Dict[str, Any] = {"generated": [], "skipped": [], "errors": [], "models": [], "changed": False}
    wanted = needs(quiz, s)
    if only:
        wanted = {k: (v if k == only else ([] if k == "questions" else False)) for k, v in wanted.items()}
    if not any_needed(wanted):
        return {"quiz": quiz, "settings": s, "report": report}
    if not studio.models() or not studio.ensure_running():
        report["errors"].append(studio.last_error or "No local image model available")
        return {"quiz": quiz, "settings": s, "report": report}
    say = progress or (lambda *_: None)
    say("AI writing image prompts", 0, 1)
    p = plan(quiz, s, wanted, llm)
    report["planner"] = p["source"]
    if release_llm:
        try:
            release_llm()
        except Exception as exc:
            logger.warning("Could not release the language model: %s", exc)
    jobs: List[Tuple[str, Any, str, Tuple[int, int]]] = []
    fw, fh = frame_size(s)
    if wanted["background"]:
        jobs.append(("background", "background_image", p["background"], (fw, fh)))
    if wanted["thumbnail"]:
        tn = dict(s, resolution=720 if s["format"] == "16:9" else 1080)
        jobs.append(("hero", "thumbnail_image", p["thumbnail"], frame_size(tn)))
    for i in wanted["questions"]:
        prompt = p["questions"].get(i, "")
        if prompt:
            jobs.append(("question", i, prompt, QUESTION_SIZE))
        elif i in p["questions"] or p["source"] == "ai":
            quiz["questions"][i]["visual"] = "skip"
            report["skipped"].append(i)
            report["changed"] = True
    assets_dir = Path(assets_dir)
    assets_dir.mkdir(parents=True, exist_ok=True)
    try:
        for n, (task, target, prompt, size) in enumerate(jobs):
            if cancelled and cancelled():
                break
            label = {"background": "background", "hero": "thumbnail picture"}.get(task, f"question {target + 1 if isinstance(target, int) else ''} picture")
            say(f"AI painting the {label}", n, len(jobs))
            try:
                img, model = studio.generate(task, prompt, size, cancelled=cancelled)
            except ImageStudioError as exc:
                if str(exc) == "Cancelled":
                    break
                report["errors"].append(f"{label}: {exc}"[:240])
                continue
            name = f"{uuid.uuid4().hex}.png"
            img.save(assets_dir / name, format="PNG", optimize=True)
            if isinstance(target, int):
                quiz["questions"][target].update({"image": name, "visual": "ai"})
            else:
                s[target] = name
                s["ai_visuals"]["generated"][target] = name
            report["generated"].append(label)
            report["models"].append(model)
            report["changed"] = True
    finally:
        studio.free()
    say("AI images ready", len(jobs), len(jobs) or 1)
    return {"quiz": quiz, "settings": s, "report": report}


def merge_ai_visuals(stored: Optional[Dict[str, Any]], incoming_quiz: Optional[Dict[str, Any]],
                     incoming_settings: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
    if not stored:
        return incoming_quiz, incoming_settings
    old_s = normalize_settings(stored.get("settings"))
    new_s = dict(incoming_settings)
    av = dict(new_s.get("ai_visuals") or {})
    gen = dict(av.get("generated") or {})
    raw_gen = ((incoming_settings.get("ai_visuals") or {}).get("generated")) if isinstance(incoming_settings.get("ai_visuals"), dict) else None
    for key, name in old_s["ai_visuals"]["generated"].items():
        if raw_gen is not None and key in raw_gen:
            continue
        gen[key] = name
        if name and old_s.get(key) == name and not new_s.get(key):
            new_s[key] = name
    av["generated"] = gen
    new_s["ai_visuals"] = av
    old_q = (stored.get("quiz") or {}).get("questions") or []
    if incoming_quiz and isinstance(incoming_quiz.get("questions"), list):
        merged = []
        for i, q in enumerate(incoming_quiz["questions"]):
            q = dict(q) if isinstance(q, dict) else q
            prev = old_q[i] if i < len(old_q) else None
            if isinstance(q, dict) and prev and prev.get("visual") and "visual" not in q and prev.get("question") == q.get("question"):
                q["visual"] = prev["visual"]
                if prev["visual"] == "ai" and not q.get("image") and prev.get("image"):
                    q["image"] = prev["image"]
            merged.append(q)
        incoming_quiz = {**incoming_quiz, "questions": merged}
    return incoming_quiz, new_s
