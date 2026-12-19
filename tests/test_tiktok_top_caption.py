from core.subtitles import SubtitleGenerator


def test_tiktok_box_caption_draws_centered_line_boxes(tmp_path):
    words = [{"word": "hello", "start": 0.0, "end": 0.4}, {"word": "world", "start": 0.5, "end": 0.9}]
    path = SubtitleGenerator.create_ass_file(
        words,
        tmp_path / "c.ass",
        clip_duration=2.0,
        topic_headline="He made $10,000 in one week doing this simple thing",
        top_caption_style="tiktok_box",
    )
    text = path.read_text(encoding="utf-8")
    header_lines = [ln for ln in text.splitlines() if ",TopicHeader,," in ln]
    box_lines = [ln for ln in text.splitlines() if ",TopicHeaderBg,," in ln]
    assert 2 <= len(header_lines) <= 3
    assert len(box_lines) == len(header_lines)
    assert all("\\an8\\pos(540," in ln for ln in header_lines)
    assert "$10,000" in text and "&H00552CFE" in text
    assert "Poppins ExtraBold" in text


def test_ass_filter_includes_fonts_dir(tmp_path):
    f = SubtitleGenerator.ass_filter(tmp_path / "x.ass")
    assert f.startswith("ass='") and ":fontsdir='" in f and f.endswith("assets/fonts'")
