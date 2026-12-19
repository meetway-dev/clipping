import random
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
    base, odd = str(raw.get("base") or "")[:2], str(raw.get("odd") or "")[:2]
    if not (2 <= rows <= MAX_CELLS and 2 <= cols <= MAX_CELLS and 0 <= row < rows and 0 <= col < cols):
        return None
    if not base.strip() or not odd.strip() or base == odd:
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
        if not deck:
            deck = pairs[:]
            rnd.shuffle(deck)
        base, odd = deck.pop()
        grid = {"rows": rows, "cols": cols, "base": base, "odd": odd, "row": rnd.randrange(rows), "col": rnd.randrange(cols)}
        questions.append({"question": "Find the odd one out!", "options": [], "correctAnswer": None,
                          "explanation": "", "difficulty": level, "grid": grid})
    return {"title": "Find the Odd One Out", "questions": questions}
