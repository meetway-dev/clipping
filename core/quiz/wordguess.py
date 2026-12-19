import random
import re
from typing import Any, Dict, List, Optional, Tuple

WORDS = {
    "fruits": ("Fruit", "APPLE BANANA ORANGE MANGO GRAPE CHERRY LEMON PEACH PEAR MELON KIWI PAPAYA COCONUT APRICOT GUAVA LYCHEE PLUM STRAWBERRY PINEAPPLE WATERMELON"),
    "animals": ("Animal", "TIGER LION ELEPHANT GIRAFFE ZEBRA MONKEY RABBIT HORSE DONKEY KANGAROO PENGUIN DOLPHIN CAMEL TURTLE SQUIRREL LEOPARD CHEETAH GORILLA HIPPO PANDA"),
    "countries": ("Country", "FRANCE BRAZIL CANADA EGYPT INDIA JAPAN MEXICO NORWAY PAKISTAN SPAIN TURKEY CHINA GERMANY ITALY KENYA GREECE ARGENTINA AUSTRALIA PORTUGAL SWEDEN"),
    "food": ("Food", "PIZZA BURGER PASTA SANDWICH NOODLES PANCAKE CHOCOLATE COOKIE BISCUIT CHEESE BUTTER YOGURT POPCORN OMELETTE SALAD BREAD DONUT WAFFLE SUSHI KEBAB"),
    "home": ("Thing at home", "TABLE CHAIR PILLOW BLANKET MIRROR WINDOW CURTAIN KETTLE SPOON FORK BUCKET LADDER CANDLE CLOCK SOFA TOASTER FRIDGE CARPET HAMMER BASKET"),
    "jobs": ("Job", "DOCTOR TEACHER PILOT FARMER CHEF DENTIST LAWYER NURSE BAKER ARTIST SINGER DRIVER POLICE PLUMBER ENGINEER SOLDIER WAITER TAILOR BUTCHER SCIENTIST"),
    "math": ("Math term", "ANGLE DIVIDE PERCENT TRIANGLE FRACTION DECIMAL RADIUS VOLUME PRIME GRAPH SQUARE CIRCLE NUMBER EQUAL MINUS DIAMETER PERIMETER AVERAGE INTEGER PARALLEL"),
    "science": ("Science word", "ATOM ENERGY GRAVITY PLANET MAGNET OXYGEN CARBON PROTON NEUTRON GALAXY FOSSIL ORBIT VOLCANO CELL ENZYME ELECTRON FRICTION MOLECULE CLIMATE BACTERIA"),
    "sports": ("Sport", "FOOTBALL CRICKET TENNIS HOCKEY BOXING GOLF RUGBY CYCLING SKIING ARCHERY BASEBALL KARATE SURFING ROWING BOWLING CHESS DIVING FENCING SQUASH SWIMMING"),
}
CATEGORIES = (*WORDS, "mixed")
HIDE = {"easy": 0.3, "medium": 0.45, "hard": 0.6, "expert": 0.75}
LADDER = ("easy", "medium", "hard", "expert")
MAX_WORDS = 60
WORD_RE = re.compile(r"^[^\W\d_]+$")


def mask(word: str, level: str, rnd: random.Random) -> str:
    slots = [i for i, ch in enumerate(word) if ch != " "]
    hide = max(1, min(len(slots) - 1, round(len(slots) * HIDE[level])))
    gone = set(rnd.sample(slots, hide))
    return " ".join("_" if i in gone else ("/" if ch == " " else ch) for i, ch in enumerate(word))


def parse_words(text: str) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    for line in str(text or "").splitlines():
        word, _, hint = line.partition("|")
        word = re.sub(r"\s+", " ", word).strip().upper()
        if 2 <= len(word.replace(" ", "")) <= 24 and all(WORD_RE.match(w) for w in word.split()):
            out.append((word, hint.strip()[:40]))
    return out[:MAX_WORDS]


def generate(count: int = 20, difficulty: str = "ramp", category: str = "mixed", words: str = "", seed: Optional[int] = None) -> Dict[str, Any]:
    rnd = random.Random(seed)
    custom = parse_words(words)
    if custom or str(words or "").strip():
        deck = custom[:]
        count = max(1, len(deck))
    else:
        cats = list(WORDS) if category not in WORDS else [category]
        deck = [(w, WORDS[c][0]) for c in cats for w in WORDS[c][1].split()]
        rnd.shuffle(deck)
        count = max(1, min(MAX_WORDS, int(count), len(deck)))
        deck = sorted(deck[:count], key=lambda p: len(p[0]))
    questions: List[Dict[str, Any]] = []
    for i, (word, hint) in enumerate(deck[:count]):
        level = LADDER[min(3, i * 4 // count)] if difficulty not in HIDE else difficulty
        prompt = f"Guess the {hint.lower()}:" if hint else "Guess the word:"
        questions.append({"type": "open", "question": f"{prompt} {mask(word, level, rnd)}", "answer": word,
                          "options": [], "correctAnswer": None, "explanation": "", "difficulty": level})
    name = WORDS[category][0] if category in WORDS and not custom else "Word"
    return {"title": f"Guess the {name}", "questions": questions}


def spoken(text: str) -> str:
    return re.sub(r"_", "blank", text) if "_" in text else text


def puzzle(q: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if q.get("type") != "open":
        return None
    head, sep, tail = str(q.get("question") or "").rpartition(":")
    shown = re.findall(r"[^\W\d]", tail)
    answer = re.sub(r"\s+", " ", str(q.get("answer") or "")).strip().upper()
    if not sep or "_" not in shown or len(shown) != len(answer.replace(" ", "")):
        return None
    cells: List[Optional[Tuple[str, bool]]] = []
    it = iter(shown)
    for ch in answer:
        if ch == " ":
            cells.append(None)
            continue
        mark = next(it)
        if mark != "_" and mark.upper() != ch:
            return None
        cells.append((ch, mark == "_"))
    return {"prompt": head.strip(), "cells": cells}
