from core.quiz import defaults
from core.quiz.timeline import normalize_settings


def test_defaults_round_trip_and_reset(tmp_path):
    path = tmp_path / "defaults.json"
    assert not defaults.is_custom(path)
    assert defaults.load(path)["template"] == normalize_settings({})["template"]
    saved = defaults.save({"channel_name": "My Channel", "format": "16:9", "logo": "x.png", "intro_title": "Old quiz",
                           "thumbnail": {"headline": "Old", "enabled": False}, "stickman": {"explain": "hold"},
                           "timing": {"countdown": 99}}, path)
    assert defaults.is_custom(path)
    loaded = defaults.load(path)
    assert loaded == saved
    assert loaded["channel_name"] == "My Channel" and loaded["format"] == "16:9"
    assert loaded["logo"] == "" and loaded["intro_title"] == "" and loaded["thumbnail"]["headline"] == ""
    assert loaded["thumbnail"]["enabled"] is False and loaded["stickman"]["explain"] == "hold"
    assert loaded["timing"]["countdown"] == 30.0
    assert defaults.reset(path)["channel_name"] == normalize_settings({})["channel_name"]
    assert not defaults.is_custom(path)


def test_broken_file_falls_back(tmp_path):
    path = tmp_path / "defaults.json"
    path.write_text("{not json", encoding="utf-8")
    assert defaults.load(path)["format"] == "9:16"
