import pytest
from fastapi.testclient import TestClient

from app import app
from core.metaphor import DURATION, PALETTES, SCENES, MetaphorRenderer, W, H, fallback_script, normalize_spec


def test_normalize_spec_clamps_and_cleans():
    spec = normalize_spec({"scene": "nope", "hero": "  self-control <b>", "rival": "", "duration": 999, "bgm": "x", "title": "a" * 200})
    assert spec["scene"] == "stairs"
    assert spec["hero"] == "SELF-CONTROL B"
    assert spec["rival"] == "COMFORT"
    assert spec["duration"] == DURATION[1]
    assert spec["bgm"] == "deep_mystery"
    assert len(spec["title"]) == 80
    assert normalize_spec({"duration": "nan"})["duration"] == 15.0
    assert normalize_spec(None)["scene"] in SCENES


def test_normalize_spec_look_settings():
    spec = normalize_spec({"palette": "custom", "custom_tones": ["#000000", "bad", "#ffffff"], "hero_color": "red", "glow": 5,
                           "zoom": 0.2, "fps": 25, "particles": "lava", "message_pos": "left", "labels": False, "intro_title": "yes"})
    assert spec["custom_tones"] == ["#000000", "#3C2A6E", "#FFFFFF"]
    assert spec["hero_color"] == "#F2F4F8"
    assert (spec["glow"], spec["zoom"], spec["fps"]) == (1.0, 1.0, 30)
    assert (spec["particles"], spec["message_pos"]) == ("dust", "top")
    assert spec["labels"] is False and spec["intro_title"] is False


def test_fallback_script_splits_versus_and_picks_scene():
    spec = fallback_script("Hard work vs talent in a race")
    assert (spec["hero"], spec["rival"]) == ("HARD WORK", "TALENT IN A RACE")
    assert spec["scene"] == "track"


@pytest.mark.parametrize("scene", list(SCENES))
def test_every_scene_renders_frames(scene):
    r = MetaphorRenderer({"scene": scene, "duration": 8, "message": "Keep going."})
    for t in (0.0, 4.0, 7.9):
        img = r.frame(t)
        assert img.size == (W, H) and img.mode == "RGB"


@pytest.mark.parametrize("palette", [p for p in PALETTES])
def test_every_palette_and_option_renders(palette):
    r = MetaphorRenderer({"scene": "gap", "palette": palette, "particles": "rain", "camera": "handheld", "zoom": 1.5,
                          "intro_title": True, "watermark": "@me", "message_pos": "bottom", "duration": 8})
    assert r.frame(1.0).size == (W, H)


def test_metaphor_routes_validate_input():
    client = TestClient(app)
    opts = client.get("/api/metaphor/options").json()
    assert {s["id"] for s in opts["scenes"]} == set(SCENES)
    assert {p["id"] for p in opts["palettes"]} == set(PALETTES)
    assert client.post("/api/metaphor/script", json={"theme": "  "}).status_code == 400
    assert client.post("/api/metaphor/render", json={}).status_code == 400
    assert client.post("/api/metaphor/preview", json={"spec": {}, "t": "x"}).status_code == 400
    shot = client.post("/api/metaphor/preview", json={"spec": {"scene": "couch"}, "t": 3})
    assert shot.status_code == 200 and shot.headers["content-type"] == "image/jpeg"
    assert client.get("/api/metaphor/thumbs/nope").status_code == 404
    assert client.get("/api/metaphor/thumbs/gap?palette=crimson").status_code == 200
    assert client.get("/api/metaphor/videos/../../app.py").status_code == 404
    assert client.get("/api/metaphor/videos/" + "a" * 32).status_code == 404
