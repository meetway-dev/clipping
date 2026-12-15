import ast
import math
import operator
import random
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

LADDER = ("easy", "medium", "hard", "expert")
LEVEL_NAMES = {"easy": "Easy", "medium": "Medium", "hard": "Hard", "expert": "Impossible"}
MAX_QUESTIONS = 100
LETTERS = "ABC"

Problem = Tuple[str, int, List[int]]


def _easy(r: random.Random) -> Problem:
    kind = r.choice("+-x")
    if kind == "+":
        a, b = r.randint(2, 15), r.randint(2, 15)
        return f"{a} + {b} = ?", a + b, [a + b + 1, a + b - 1, a + b + 10]
    if kind == "-":
        a = r.randint(8, 25)
        b = r.randint(2, a - 2)
        return f"{a} - {b} = ?", a - b, [a + b, a - b + 1, a - b - 1]
    a, b = r.randint(2, 5), r.randint(2, 9)
    return f"{a} × {b} = ?", a * b, [a + b, a * b + a, a * b - b]


def _medium(r: random.Random) -> Problem:
    kind = r.choice(["x", "/", "+", "-"])
    if kind == "x":
        a, b = r.randint(3, 12), r.randint(3, 12)
        return f"{a} × {b} = ?", a * b, [a * b + a, a * b - b, a * (b + 1) + 2]
    if kind == "/":
        b, q = r.randint(2, 12), r.randint(2, 12)
        return f"{b * q} ÷ {b} = ?", q, [q + 1, q - 1, q + 2]
    if kind == "+":
        a, b = r.randint(18, 89), r.randint(12, 79)
        return f"{a} + {b} = ?", a + b, [a + b + 10, a + b - 10, a + b + 1]
    a = r.randint(40, 99)
    b = r.randint(11, a - 10)
    return f"{a} - {b} = ?", a - b, [a - b + 10, a - b - 10, a - b + 1]


def _hard(r: random.Random) -> Problem:
    kind = r.choice(["mul", "order", "square", "percent"])
    if kind == "mul":
        a, b = r.randint(12, 49), r.randint(3, 9)
        return f"{a} × {b} = ?", a * b, [a * b + 10, a * b - b, a * b + a]
    if kind == "order":
        a, b, c = r.randint(2, 20), r.randint(2, 9), r.randint(2, 9)
        return f"{a} + {b} × {c} = ?", a + b * c, [(a + b) * c, a + b * c + 1, a + b * c - c]
    if kind == "square":
        a = r.randint(11, 20)
        return f"{a}² = ?", a * a, [a * 2, a * a + a, a * a - 1]
    p, base = r.choice([(10, 10), (20, 10), (25, 4), (50, 2), (75, 4)])
    n = base * r.randint(2, 20)
    ans = n * p // 100
    return f"{p}% of {n} = ?", ans, [ans + base, ans * 2, n - ans]


def _expert(r: random.Random) -> Problem:
    kind = r.choice(["order", "paren", "root", "algebra"])
    if kind == "order":
        b, q = r.randint(2, 9), r.randint(2, 12)
        c, d = r.randint(2, 9), r.randint(2, 9)
        ans = q + c * d
        return f"{b * q} ÷ {b} + {c} × {d} = ?", ans, [(q + c) * d, ans + 2, ans - 2]
    if kind == "paren":
        a, b, c, d = r.randint(2, 15), r.randint(2, 15), r.randint(2, 9), r.randint(2, 20)
        ans = (a + b) * c - d
        return f"({a} + {b}) × {c} - {d} = ?", ans, [a + b * c - d, ans + c, ans - 10]
    if kind == "root":
        a, b = r.randint(6, 15), r.randint(2, 9)
        return f"√{a * a} + {b} = ?", a + b, [a * a + b, a + b + 1, a * b]
    a, x, b = r.randint(2, 9), r.randint(2, 15), r.randint(1, 30)
    return f"{a}x + {b} = {a * x + b}, x = ?", x, [x + 1, x - 1, (a * x + b) // a]


MAKERS: Dict[str, Callable[[random.Random], Problem]] = {"easy": _easy, "medium": _medium, "hard": _hard, "expert": _expert}


def _options(answer: int, wrong: List[int], r: random.Random) -> Tuple[List[Dict[str, str]], str]:
    picks: List[int] = []
    for w in wrong + [answer + d for d in (2, -2, 3, 5, -5, 11)]:
        if w != answer and (w >= 0 or answer < 0) and w not in picks:
            picks.append(w)
        if len(picks) == 2:
            break
    values = [answer] + picks
    r.shuffle(values)
    return [{"id": LETTERS[i], "text": str(v)} for i, v in enumerate(values)], LETTERS[values.index(answer)]


OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow}


def _calc(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        v = _calc(node.operand)
        return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        a, b = _calc(node.left), _calc(node.right)
        if isinstance(node.op, ast.Pow) and (abs(b) > 4 or abs(a) > 1000):
            raise ValueError("power too big")
        return OPS[type(node.op)](a, b)
    raise ValueError("not plain arithmetic")


def tidy(line: str) -> str:
    text = re.sub(r"\s*=\s*\?\s*$", "", line.strip())
    text = re.sub(r"(?<=[\d)])\s*[xX*]\s*(?=[\d(])", " × ", text)
    text = re.sub(r"(?<=[\d)])\s*/\s*(?=[\d(])", " ÷ ", text)
    text = re.sub(r"\s*\^\s*2|\s*\*\*\s*2", "²", text)
    text = re.sub(r"(?i)sqrt\s*\(?\s*(\d+)\s*\)?|√\s*(\d+)", lambda m: f"√{m[1] or m[2]}", text)
    text = re.sub(r"\s*([+\-×÷])\s*", r" \1 ", text)
    text = " ".join(text.split()).replace("( ", "(").replace(" )", ")").replace("(- ", "(-")
    return text[0] + text[2:] if text.startswith("- ") else text


def solve(text: str) -> Optional[int]:
    expr = re.sub(r"(\d+(?:\.\d+)?)\s*% of\s*(\d+(?:\.\d+)?)", r"(\1*\2/100)", text)

    def root(m):
        n = int(m[1])
        if math.isqrt(n) ** 2 != n:
            raise ValueError("not a perfect square")
        return str(math.isqrt(n))
    try:
        expr = re.sub(r"√(\d+)", root, expr).replace("×", "*").replace("÷", "/").replace("²", "**2")
        if not re.fullmatch(r"[\d\s+\-*/().]+", expr):
            return None
        v = _calc(ast.parse(expr, mode="eval").body)
    except (ValueError, SyntaxError, ZeroDivisionError, OverflowError, RecursionError):
        return None
    return int(round(v)) if abs(v - round(v)) < 1e-9 and abs(v) < 10 ** 9 else None


def parse_sums(raw: str) -> List[Problem]:
    out: List[Problem] = []
    for line in str(raw or "").splitlines():
        sum_text, bar, given = line.partition("|")
        sum_text = sum_text.strip()
        if not sum_text:
            continue
        shown = tidy(sum_text)
        answer = None
        if bar:
            g = given.strip()
            answer = int(g) if re.fullmatch(r"-?\d+", g) else None
        else:
            answer = solve(shown)
        if answer is None or len(shown) > 60:
            continue
        out.append((f"{shown} = ?", answer, [answer + 1, answer - 1, answer + 10]))
    return out[:MAX_QUESTIONS]


def generate(count: int = 40, difficulty: str = "ramp", seed: Optional[int] = None, text: str = "") -> Dict[str, Any]:
    r = random.Random(seed)
    custom = parse_sums(text) if str(text or "").strip() else None
    count = len(custom) if custom is not None else max(1, min(MAX_QUESTIONS, int(count)))
    questions: List[Dict[str, Any]] = []
    seen = set()
    for i in range(count):
        level = difficulty if difficulty in MAKERS else LADDER[min(3, i * 4 // count)]
        if custom is not None:
            text_q, answer, wrong = custom[i]
            options, correct = _options(answer, r.sample(wrong, 3), r)
            questions.append({"question": text_q, "options": options, "correctAnswer": correct, "explanation": "",
                              "difficulty": level, "kind": "math"})
            continue
        for _ in range(30):
            text, answer, wrong = MAKERS[level](r)
            key = re.sub(r"\W+", "", text)
            if key not in seen:
                break
        seen.add(key)
        options, correct = _options(answer, wrong, r)
        questions.append({"question": text, "options": options, "correctAnswer": correct, "explanation": "",
                          "difficulty": level, "kind": "math"})
    title = "Math Challenge" if difficulty not in MAKERS else f"{LEVEL_NAMES[difficulty]} Math Challenge"
    return {"title": title, "questions": questions}


def spoken(text: str) -> str:
    for a, b in (("×", " times "), ("÷", " divided by "), ("²", " squared"), ("√", "square root of "), (", x = ?", ". What is x?"), ("= ?", "equals what?")):
        text = text.replace(a, b)
    return " ".join(text.split())
