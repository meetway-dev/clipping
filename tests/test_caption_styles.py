import pytest

from core.subtitles import SubtitleGenerator


REFERENCE_STYLE_FONTS = {
    "real_estate": "Arial",
    "viral_3d": "Impact",
    "gradient": "Poppins",
    "slide_up": "Anton",
    "apple": "Arial",
    "pop": "Anton",
    "highlighter": "Arial",
    "shine": "Poppins",
    "flicker": "Trebuchet MS",
    "premium_stack": "Arial Black",
}


def _render_style(tmp_path, style_key, words=None):
    output_path = tmp_path / f"{style_key}.ass"
    SubtitleGenerator.create_ass_file(
        words=words or [
            {"word": "Make", "start": 0.0, "end": 0.3},
            {"word": "these", "start": 0.35, "end": 0.6},
            {"word": "words", "start": 0.65, "end": 1.0},
            {"word": "visible", "start": 1.05, "end": 1.4},
        ],
        output_path=output_path,
        style_key=style_key,
        show_headline_banner=False,
        enable_auto_emojis=False,
    )
    return output_path.read_text(encoding="utf-8")


@pytest.mark.parametrize(("style_key", "fontname"), REFERENCE_STYLE_FONTS.items())
def test_reference_caption_styles_render_with_their_own_ass_style(tmp_path, style_key, fontname):
    content = _render_style(tmp_path, style_key)

    assert f"Style: Default,{fontname}," in content
    assert "Dialogue: 0," in content


@pytest.mark.parametrize(
    ("style_key", "effect"),
    [
        ("slide_up", r"\move(540,"),
        ("pop", r"\fscx72"),
        ("shine", r"\blur3"),
        ("flicker", r"\alpha&H80&"),
        ("premium_stack", r"\N"),
    ],
)
def test_animated_caption_styles_emit_their_effects(tmp_path, style_key, effect):
    content = _render_style(tmp_path, style_key)

    assert effect in content


def test_gradient_and_highlighter_styles_use_distinct_visual_treatments(tmp_path):
    gradient = _render_style(tmp_path, "gradient")
    highlighter = _render_style(tmp_path, "highlighter")
    highlighter_style = next(line for line in highlighter.splitlines() if line.startswith("Style: Default,"))

    assert r"\2c&H00CE4DFF" in gradient
    assert r"\2c&H00FF5C9B" in gradient
    assert r"\2c&H00FFD942" in gradient
    assert highlighter_style.split(",")[15] == "3"


def test_legacy_mrbeast_style_alias_still_renders_as_beast(tmp_path):
    content = _render_style(tmp_path, "mrbeast")

    assert "Style: Default,Arial Black," in content
