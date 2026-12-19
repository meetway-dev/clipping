import html
import re
from typing import Dict, Tuple

INVISIBLE_RE = re.compile(r"[​-‏⁠﻿­]")
HTML_BREAK_RE = re.compile(r"<\s*br\s*/?\s*>|</\s*(p|div|li|h[1-6])\s*>", re.I)
HTML_TAG_RE = re.compile(r"</?[a-zA-Z][^<>]{0,200}>")
RULE_RE = re.compile(r"^\s*([-*_=~#])(\s*\1){2,}\s*$")
HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s*")
QUOTE_RE = re.compile(r"^\s*(>\s*)+")
BULLET_RE = re.compile(r"^\s*(?:[-+•·▪▫◦‣⁃→➤➔►▶]|\*(?!\*))\s+")
LINK_RE = re.compile(r"!?\[([^\]]*)\]\((?:[^()]|\([^)]*\))*\)")
BOLD_RE = re.compile(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1")
ITALIC_RE = re.compile(r"(?<![\w*])([*_])(?=\S)([^*_\n]+?)(?<=\S)\1(?![\w*])")
CODE_RE = re.compile(r"`{1,3}([^`]*)`{1,3}")
FENCE_RE = re.compile(r"^\s*```.*$")
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
DECOR_RE = re.compile(r"^[\s☀-➿\U0001F000-\U0001FAFF️⃣]+(?=\S)")
KEYCAP_RE = re.compile(r"([0-9#*])️?⃣")
LABEL_ONLY_RE = re.compile(r"^\s*(options|choices|answers|answer choices)\s*:?\s*$", re.I)
QUESTION_LABEL_RE = re.compile(r"^\s*question\s*[:\-–]\s+(?=\S)", re.I)
STRAY_MARKS_RE = re.compile(r"(?<!\S)(\*{2,}|_{2,}|#{2,}|~{2,})(?!\S)")
KEEP_MARKS = "✅✔✓☑"
OPTION_START_RE = re.compile(r"^[\(\[]?[A-Fa-f]\s*[.):\]]")


def clean_quiz_text(text: str) -> Tuple[str, Dict[str, int]]:
    changes: Dict[str, int] = {}

    def count(key: str, n: int = 1):
        if n:
            changes[key] = changes.get(key, 0) + n

    text = str(text or "")
    text, n = INVISIBLE_RE.subn("", text)
    count("Invisible characters", n)
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace(" ", " ").replace("\t", "    ")
    text, n = HTML_BREAK_RE.subn("\n", text)
    count("HTML tags", n)
    text, n = HTML_TAG_RE.subn("", text)
    count("HTML tags", n)
    if "&" in text:
        unescaped = html.unescape(text)
        if unescaped != text:
            count("HTML entities")
            text = unescaped

    out = []
    for line in text.split("\n"):
        if FENCE_RE.match(line) or RULE_RE.match(line) or TABLE_SEP_RE.match(line):
            count("Divider lines")
            out.append("")
            continue
        line, n = HEADING_RE.subn("", line)
        count("Heading marks (#)", n)
        line, n = QUOTE_RE.subn("", line)
        count("Quote marks (>)", n)
        if line.strip().startswith("|") and line.strip().endswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            line = "  ".join(c for c in cells if c)
            count("Table pipes")
        line, n = LINK_RE.subn(r"\1", line)
        count("Links", n)
        line, n = CODE_RE.subn(r"\1", line)
        count("Code marks (`)", n)
        for _ in range(2):
            line, n = BOLD_RE.subn(r"\2", line)
            count("Bold marks (** __)", n)
        line, n = ITALIC_RE.subn(r"\2", line)
        count("Italic marks (* _)", n)
        line, n = KEYCAP_RE.subn(r"\1", line)
        count("Emoji", n)
        stripped = line.lstrip()
        if stripped and stripped[0] in KEEP_MARKS:
            rest = stripped.lstrip(KEEP_MARKS + "️ ").strip()
            line = f"{rest} ✅" if OPTION_START_RE.match(rest) else rest
            count("Emoji")
        elif stripped:
            line, n = DECOR_RE.subn("", line)
            count("Emoji", n)
        line, n = BULLET_RE.subn("", line)
        count("Bullets", n)
        line, n = STRAY_MARKS_RE.subn("", line)
        count("Stray symbols (*** ###)", n)
        line = re.sub(r"^\s*\*\*\s*|\s*\*\*\s*$", "", line) if line.count("**") == 1 else line
        if LABEL_ONLY_RE.match(line):
            count("Label lines")
            out.append("")
            continue
        line, n = QUESTION_LABEL_RE.subn("", line)
        count("Label lines", n)
        line = re.sub(r"[ ]{2,}", " ", line).strip()
        line = re.sub(r"\s+([,.;:?!])(?=\s|$)", r"\1", line)
        out.append(line)

    cleaned = "\n".join(out)
    collapsed = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    if collapsed != cleaned.strip():
        count("Extra blank lines")
    return collapsed + "\n" if collapsed else "", changes
