import pytest

from core.subtitles import SubtitleGenerator


REFERENCE_STYLE_FONTS = {
    "viral_3d": "Impact",
    "slide_up": "Anton",
    "pop": "Anton",
    "premium_stack": "Arial Black",
    "bounce": "Arial Black",
    "one_word": "Anton",
    "typewriter": "Poppins",
    "neon_glow": "Arial Black",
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
        ("bounce", r"\fscx132"),
        ("neon_glow", r"\blur8"),
        ("typewriter", r"\alpha&HFF&"),
        ("premium_stack", r"\N"),
    ],
)
def test_animated_caption_styles_emit_their_effects(tmp_path, style_key, effect):
    content = _render_style(tmp_path, style_key)

    assert effect in content


def test_active_word_styles_emit_one_event_per_word(tmp_path):
    content = _render_style(tmp_path, "bounce")
    lines = [line for line in content.splitlines() if line.startswith("Dialogue: 0,")]

    assert len(lines) == 4
    assert lines[1].count(r"\fscx132") == 1


def test_one_word_style_shows_a_single_word_per_line(tmp_path):
    content = _render_style(tmp_path, "one_word")
    lines = [line for line in content.splitlines() if line.startswith("Dialogue: 0,")]

    assert len(lines) == 4


@pytest.mark.parametrize("legacy", ["cyber", "shine", "flicker", "gradient", "apple", "highlighter", "real_estate"])
def test_removed_styles_fall_back_to_a_kept_style(tmp_path, legacy):
    content = _render_style(tmp_path, legacy)

    assert SubtitleGenerator.STYLE_ALIASES[legacy] in SubtitleGenerator.STYLES
    assert "Style: Default,Impact," not in content
    assert "Dialogue: 0," in content


def test_legacy_mrbeast_style_alias_still_renders_as_beast(tmp_path):
    content = _render_style(tmp_path, "mrbeast")

    assert "Style: Default,Arial Black," in content
