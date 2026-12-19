import colorsys
import random
import re
from typing import Any, Dict, List, Optional

PAIRS = {
    "numbers": [("8", "3"), ("6", "9"), ("9", "6"), ("3", "8"), ("1", "7"), ("7", "1"), ("5", "6"), ("2", "5"),
                ("5", "2"), ("0", "8"), ("4", "9"), ("8", "6"), ("6", "8"), ("3", "9"), ("9", "8")],
    "letters": [("E", "F"), ("F", "E"), ("O", "Q"), ("Q", "O"), ("P", "R"), ("R", "P"), ("M", "N"), ("N", "M"),
                ("b", "d"), ("d", "b"), ("p", "q"), ("q", "p"), ("C", "G"), ("V", "W"), ("u", "v"), ("n", "m"),
                ("K", "X"), ("U", "V"), ("D", "O"), ("h", "n")],
}
PAIRS["mixed"] = PAIRS["numbers"] + PAIRS["letters"]
SIZES = {"easy": (5, 6), "medium": (6, 8), "hard": (7, 9), "expert": (8, 10)}
LADDER = ("easy", "medium", "hard", "expert")
CHARSETS = (*PAIRS, "colors")
SHADE_GAP = {"easy": 0.12, "medium": 0.08, "hard": 0.055, "expert": 0.035}
HEX_RE = re.compile(r"#[0-9A-Fa-f]{6}")
MAX_PUZZLES = 60
MAX_CELLS = 12


def grid_answer(grid: Dict[str, Any]) -> str:
    return f"Row {grid['row'] + 1}, Column {grid['col'] + 1}"


def clean_grid(raw: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(raw, dict):
        return None
    try:
        rows, cols, row, col = (int(raw[k]) for k in ("rows", "cols", "row", "col"))
    except (KeyError, TypeError, ValueError):
        return None
    base, odd = str(raw.get("base") or ""), str(raw.get("odd") or "")
    if not (HEX_RE.fullmatch(base) and HEX_RE.fullmatch(odd)):
        base, odd = base[:2], odd[:2]
    if not (2 <= rows <= MAX_CELLS and 2 <= cols <= MAX_CELLS and 0 <= row < rows and 0 <= col < cols):
        return None
    if not base.strip() or not odd.strip() or base.casefold() == odd.casefold():
        return None
    return {"rows": rows, "cols": cols, "base": base, "odd": odd, "row": row, "col": col}


def generate(count: int = 20, difficulty: str = "ramp", charset: str = "mixed", seed: Optional[int] = None) -> Dict[str, Any]:
    rnd = random.Random(seed)
    count = max(1, min(MAX_PUZZLES, int(count)))
    pairs = PAIRS.get(charset, PAIRS["mixed"])
    questions: List[Dict[str, Any]] = []
    deck: List[tuple] = []
    for i in range(count):
        level = LADDER[min(3, i * 4 // count)] if difficulty not in SIZES else difficulty
        rows, cols = SIZES[level]
        if not deck and charset != "colors":
            deck = pairs[:]
            rnd.shuffle(deck)
        base, odd = _shades(rnd, level) if charset == "colors" else deck.pop()
        grid = {"rows": rows, "cols": cols, "base": base, "odd": odd, "row": rnd.randrange(rows), "col": rnd.randrange(cols)}
        questions.append({"question": "Find the different shade!" if charset == "colors" else "Find the odd one out!", "options": [], "correctAnswer": None,
                          "explanation": "", "difficulty": level, "grid": grid})
    return {"title": "Find the Odd Colour" if charset == "colors" else "Find the Odd One Out", "questions": questions}


def _shades(rnd: random.Random, level: str) -> tuple:
    h, light, sat = rnd.random(), rnd.uniform(0.42, 0.58), rnd.uniform(0.55, 0.8)
    gap = SHADE_GAP[level] * rnd.choice((-1, 1))
    hexes = ["#%02X%02X%02X" % tuple(round(v * 255) for v in colorsys.hls_to_rgb(h, lt, sat)) for lt in (light, light + gap)]
    return hexes[0], hexes[1]
