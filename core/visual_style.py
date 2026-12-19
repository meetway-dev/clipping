from typing import Any, Optional, Tuple

RGB = Tuple[int, int, int]

YELLOW: RGB = (255, 212, 0)
YELLOW_2: RGB = (255, 234, 0)
WHITE: RGB = (255, 255, 255)
DARK: RGB = (17, 17, 17)
BLACK: RGB = (0, 0, 0)
RED: RGB = (255, 51, 51)
MUTED: RGB = (217, 217, 217)

PALETTE = {
    "yellow": "#FFD400",
    "yellow_2": "#FFEA00",
    "white": "#FFFFFF",
    "dark": "#111111",
    "black": "#000000",
    "red": "#FF3333",
    "muted": "#D9D9D9",
}

TEXT_MIN_CONTRAST = 4.5


def hex_to_rgb(value: Any, default: Optional[RGB] = None) -> Optional[RGB]:
    if isinstance(value, (tuple, list)) and len(value) >= 3:
        return tuple(max(0, min(255, int(c))) for c in value[:3])
    text = str(value or "").strip().lstrip("#")
    if len(text) == 3:
        text = "".join(c * 2 for c in text)
    if len(text) != 6:
        return default
    try:
        return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return default


def rgb_to_hex(rgb: RGB) -> str:
    return "#{:02X}{:02X}{:02X}".format(*rgb[:3])


def luminance(rgb: RGB) -> float:
    def channel(c: int) -> float:
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(c) for c in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(a: RGB, b: RGB) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def readable_ink(bg: RGB) -> RGB:
    return DARK if contrast_ratio(DARK, bg) >= contrast_ratio(WHITE, bg) else WHITE


def legible_fill(color: Any, against: RGB = DARK, fallback: RGB = YELLOW, min_ratio: float = TEXT_MIN_CONTRAST) -> RGB:
    rgb = hex_to_rgb(color)
    if rgb is None or contrast_ratio(rgb, against) < min_ratio:
        return fallback
    return rgb


def rgb_to_ass(rgb: RGB, alpha: int = 0) -> str:
    r, g, b = rgb[:3]
    return f"&H{max(0, min(255, alpha)):02X}{b:02X}{g:02X}{r:02X}"


def ass_to_rgb(value: str) -> Optional[RGB]:
    text = str(value or "").strip().upper().replace("&H", "").rstrip("&")
    if len(text) < 6:
        return None
    try:
        bb, gg, rr = text[-6:-4], text[-4:-2], text[-2:]
        return int(rr, 16), int(gg, 16), int(bb, 16)
    except ValueError:
        return None
