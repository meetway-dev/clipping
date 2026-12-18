import logging
import re
import zlib
from typing import Any, Callable, Dict, Optional

logger = logging.getLogger(__name__)

HOOKS = {
    "math": ("ONLY 1% CAN SOLVE THIS!", "SOLVE IT IN {n} SECONDS!", "MOST ADULTS FAIL THIS!", "NO CALCULATOR ALLOWED!"),
    "word": ("CAN YOU GUESS THIS WORD?", "ONLY 1% GET THIS ONE!", "GUESS IT IN {n} SECONDS!", "THIS ONE IS TRICKY!"),
    "odd": ("FIND THE ODD ONE OUT!", "ONLY EAGLE EYES SEE IT!", "99% CAN'T FIND IT!", "SPOT IT IN {n} SECONDS!"),
    "quiz": ("99% GET THIS WRONG!", "ONLY GENIUSES KNOW THIS!", "BET YOU CAN'T ANSWER THIS!", "YOU HAVE {n} SECONDS!",
             "CAN YOU PASS THIS QUIZ?", "99% OVERTHINK THIS ONE!", "ONLY 1% KNOW THIS!",
             "THIS ONE FOOLS EVERYONE!", "THINK BEFORE YOU ANSWER!", "TOO EASY? PROVE IT!", "YOUR TEACHER GOT THIS WRONG!"),
}
MULTI_HOOKS = {
    "math": ("SOLVE ALL {q} IN {n} SECONDS EACH!", "ONLY 1% SOLVE ALL {q}!", "{q} SUMS. NO CALCULATOR!", "SCORE {q}/{q} = GENIUS!"),
    "word": ("CAN YOU GUESS ALL {q}?", "ONLY 1% GET ALL {q}!", "{q} WORDS. {n} SECONDS EACH!", "SCORE {q}/{q} = GENIUS!"),
    "odd": ("FIND ALL {q} ODD ONES!", "ONLY EAGLE EYES GET ALL {q}!", "{q} PUZZLES. {n} SECONDS EACH!", "SPOT ALL {q} = GENIUS!"),
    "quiz": ("CAN YOU PASS THIS {q}-QUESTION QUIZ?", "99% FAIL AT LEAST ONE!", "ONLY 1% GET ALL {q} RIGHT!", "SCORE {q}/{q} = GENIUS!",
             "{q} QUESTIONS. {n} SECONDS EACH!",
             "KEEP SCORE: {q} QUESTIONS!", "CAN YOU BEAT {q} IN A ROW?", "ZERO MISTAKES IN {q}?"),
}
LONG_HOOKS = {
    "math": ("ONLY 1% SOLVE ALL {q}", "NO CALCULATOR. {q} QUESTIONS.", "YOUR BRAIN VS {q} SUMS", "MOST PEOPLE QUIT BEFORE #{q}"),
    "word": ("ONLY 2% GUESS ALL {q}", "{q} WORDS. CAN YOU GET THEM ALL?", "MOST PEOPLE QUIT BEFORE #{q}", "GUESS ALL {q} = GENIUS"),
    "odd": ("ONLY EAGLE EYES FIND ALL {q}", "{q} PUZZLES. ZERO MISTAKES?", "MOST PEOPLE QUIT BEFORE #{q}", "SPOT ALL {q} = GENIUS"),
    "quiz": ("ONLY 2% GET ALL {q} RIGHT", "{q} QUESTIONS. ZERO MISTAKES?", "MOST PEOPLE QUIT BEFORE #{q}", "SCORE {q}/{q} = GENIUS",
             "{q} QUESTIONS TO PROVE YOUR IQ", "HOW FAR CAN YOU GET? {q} QUESTIONS", "THE ULTIMATE {q}-QUESTION TEST"),
}
LONG_SUBS = ("The last one is almost impossible.", "It gets harder every round. Keep score!", "Comment your score at the end!",
             "No pausing, no cheating. Ready?",
             "Grab a pen and keep score!", "Only true experts make it to the end.", "Be honest: how many will you get?")
SYSTEM_PROMPT = (
    "You write the first 3 seconds of viral YouTube quiz videos. Hooks open a curiosity gap and raise the stakes "
    "with a specific number or challenge, are honest about the content, and are in the same language as the quiz. Reply with JSON only."
)


def _kind(q: Dict[str, Any]) -> str:
    if q.get("kind") == "math":
        return "math"
    if q.get("grid"):
        return "odd"
    return "word" if q.get("type") == "open" and "_" in str(q.get("question")) else "quiz"


def hook_mode(quiz: Dict[str, Any], settings: Dict[str, Any]) -> str:
    questions = quiz.get("questions") or []
    if not settings.get("hook") or not questions:
        return ""
    return "short" if len(questions) == 1 or settings.get("split") == "multiple" else "long"


def batch_count(quiz: Dict[str, Any], settings: Dict[str, Any]) -> int:
    n = len(quiz.get("questions") or [])
    return min(n, max(1, int(settings.get("shorts_size") or 1))) if settings.get("split") == "multiple" else n


def batch_quiz(quiz: Dict[str, Any], settings: Dict[str, Any]) -> Dict[str, Any]:
    return {**quiz, "questions": (quiz.get("questions") or [])[:batch_count(quiz, settings)]}


def fill_count(text: str, quiz: Dict[str, Any], settings: Dict[str, Any]) -> str:
    return re.sub(r"\{q\}", str(batch_count(quiz, settings)), text, flags=re.IGNORECASE)


def _pick(pool, key: str) -> str:
    return pool[zlib.crc32(key.encode("utf-8")) % len(pool)]


def hook_text(quiz: Dict[str, Any], settings: Dict[str, Any]) -> str:
    mode = hook_mode(quiz, settings)
    if not mode:
        return ""
    custom = str(settings.get("hook_text") or "").strip()
    if custom:
        return fill_count(custom, quiz, settings).upper()
    questions = quiz["questions"]
    q, count = questions[0], batch_count(quiz, settings)
    if mode == "short":
        line = _pick((MULTI_HOOKS if count > 1 else HOOKS)[_kind(q)], str(q.get("question") or ""))
    else:
        line = _pick(LONG_HOOKS[_kind(q)], str(quiz.get("title") or "") + str(count))
    return line.format(n=int(round(settings.get("timing", {}).get("countdown", 5))), q=count)


def hook_sub(quiz: Dict[str, Any], settings: Dict[str, Any]) -> str:
    if hook_mode(quiz, settings) != "long":
        return ""
    return str(settings.get("hook_sub") or "").strip() or _pick(LONG_SUBS, str(quiz.get("title") or ""))


def teaser_index(quiz: Dict[str, Any]) -> int:
    qs = quiz.get("questions") or []
    order = {"expert": 3, "hard": 2, "medium": 1, "easy": 0}
    return max(range(len(qs)), key=lambda i: (order.get(qs[i].get("difficulty") or "", -1), i)) if qs else 0


def _clean(value: Any, chars: int) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[\"*#_`]", "", str(value or ""))).strip()[:chars]


def _default_llm(prompt: str) -> Any:
    from core.ai_engine import MultiModelAIEngine
    data, _ = MultiModelAIEngine.get_instance().generate_json(prompt, system_prompt=SYSTEM_PROMPT, role="primary", task="copywriting", timeout=60.0)
    return data


def ai_hook(quiz: Dict[str, Any], settings: Dict[str, Any], llm: Optional[Callable[[str], Any]] = None) -> Dict[str, str]:
    auto = {**settings, "hook": True, "hook_text": "", "hook_sub": ""}
    base = {"hook_text": hook_text(quiz, auto), "hook_sub": hook_sub(quiz, auto)}
    qs = batch_quiz(quiz, auto)["questions"]
    count = len(qs)
    batch = settings.get("split") == "multiple" and count > 1
    long = hook_mode(quiz, auto) == "long"
    sample = "\n".join(f"- {q.get('question', '')}" for q in qs[:8])
    prompt = (
        f"Quiz title: {quiz.get('title') or ''}\n{'Long video' if long else 'YouTube Short'} with {len(qs)} question(s):\n{sample[:2500]}\n\n"
        f'Return {{"hook_text": "max 6 words, ALL CAPS, a bold challenge with a number or stakes, e.g. ONLY 2% GET ALL {count} RIGHT", '
        '"hook_sub": "max 9 words, one sentence that makes them stay to the end, e.g. The last question breaks everyone."}'
    )
    try:
        data = (llm or _default_llm)(prompt)
    except Exception as exc:
        logger.warning("Quiz hook fell back to heuristic: %s", exc)
        return base
    if not isinstance(data, dict):
        return base
    text = _clean(data.get("hook_text"), 60).upper()
    if batch:
        text = re.sub(rf"(?<![\d%]){count}(?![\d%])", "{q}", text)
    out = {"hook_text": text, "hook_sub": _clean(data.get("hook_sub"), 80) if long else ""}
    return {k: v or base[k] for k, v in out.items()}
