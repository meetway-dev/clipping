import pytest

from core.ai_engine import AIEngineError
from core.cloud_providers import GeminiProvider
from core.viral_detector import ViralDetector
from tests.test_ai_engine import make_engine
from tests.test_cloud_ai_routing import FakeCloudProvider, make_routed_engine


class FakeResponse:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code = status
        self._body = body or {}
        self.headers = headers or {}
        self.text = str(body)

    def json(self):
        return self._body


class FakeSession:
    def __init__(self):
        self.calls = []

    def post(self, url, **kwargs):
        self.calls.append(("post", url))
        if url == GeminiProvider.UPLOAD_URL:
            return FakeResponse(headers={"x-goog-upload-url": "https://upload/session"})
        if url == "https://upload/session":
            return FakeResponse(body={"file": {"name": "files/abc", "uri": "https://files/abc", "state": "PROCESSING"}})
        parts = kwargs["json"]["contents"][0]["parts"]
        assert parts[0]["file_data"]["file_uri"] == "https://files/abc"
        assert kwargs["json"]["generationConfig"]["mediaResolution"] == "MEDIA_RESOLUTION_LOW"
        return FakeResponse(body={"candidates": [{"content": {"parts": [{"text": '{"moments": []}'}]}}]})

    def get(self, url, **_kwargs):
        self.calls.append(("get", url))
        return FakeResponse(body={"name": "files/abc", "uri": "https://files/abc", "state": "ACTIVE"})

    def delete(self, url, **_kwargs):
        self.calls.append(("delete", url))
        return FakeResponse()


def test_gemini_video_upload_waits_generates_and_deletes(tmp_path, monkeypatch):
    monkeypatch.setattr("core.cloud_providers.time.sleep", lambda _s: None)
    video = tmp_path / "proxy.mp4"
    video.write_bytes(b"0" * 64)
    session = FakeSession()

    result = GeminiProvider(session=session).analyze_video("key", str(video), "Find moments", model="gemini-x")

    assert result["text"] == '{"moments": []}'
    assert [kind for kind, _ in session.calls] == ["post", "post", "get", "post", "delete"]
    assert session.calls[-1] == ("delete", f"{GeminiProvider.BASE_URL}/files/abc")


def test_video_analysis_respects_toggle_and_offline_routing(tmp_path):
    engine = make_routed_engine(tmp_path, gemini_provider=FakeCloudProvider("gemini"))
    engine.update_settings({"gemini_api_key": "AIzaSyTestKey123456"})
    assert engine.video_analysis_available()

    engine.update_settings({"video_analysis": False})
    assert not engine.video_analysis_available()
    with pytest.raises(AIEngineError):
        engine.analyze_video_json("x.mp4", "prompt")

    engine.update_settings({"video_analysis": True, "routing_mode": "offline_only"})
    assert not engine.video_analysis_available()


def test_visual_moments_are_offset_and_clamped():
    parsed = {"moments": [
        {"start": "1:05", "end": "1:30", "score": 88, "reason": "Big laugh"},
        {"start": 10, "end": 5, "score": 90},
        {"start": 2390, "end": 2500, "score": 70},
        {"start": "bad", "end": 3, "score": 50},
    ]}
    moments = ViralDetector._parse_visual_moments(parsed, 2400.0, 4800.0)

    assert moments[0] == {"start": 2465.0, "end": 2490.0, "value": 0.88, "reason": "Big laugh"}
    assert moments[1]["end"] == 4800.0
    assert len(moments) == 2


def test_vision_stretches_cover_long_sources_evenly():
    assert ViralDetector._vision_stretches(600) == [(0.0, 600.0)]
    assert len(ViralDetector._vision_stretches(5000)) == 3
    spread = ViralDetector._vision_stretches(10 * 3600)
    assert len(spread) == 6 and spread[0][0] == 0.0 and spread[-1][1] == 36000.0


class FakeVisionEngine:
    def __init__(self):
        self.calls = 0

    def video_analysis_available(self):
        return True

    def analyze_video_json(self, path, prompt):
        self.calls += 1
        assert path.endswith(".mp4") and "Watch AND listen" in prompt
        return {"moments": [{"start": 30, "end": 50, "score": 91, "reason": "Host jumps up"}]}, {}


def test_find_visual_moments_caches_and_cleans_proxy(monkeypatch):
    engine = FakeVisionEngine()
    detector = ViralDetector(ai_engine=engine)
    made = []

    def fake_proxy(_src, _start, _end, out):
        made.append(out)
        open(out, "wb").close()

    monkeypatch.setattr(ViralDetector, "_vision_proxy", staticmethod(fake_proxy))
    first = detector.find_visual_moments("source.mp4", 600.0)
    again = detector.find_visual_moments("source.mp4", 600.0)

    assert first == again and first[0]["value"] == 0.91
    assert engine.calls == 1
    assert not any(__import__("os").path.exists(p) for p in made)
    assert detector.find_visual_moments(None, 600.0) == []


def test_on_camera_moment_promotes_window_and_tags_candidate(tmp_path):
    engine = make_engine(tmp_path)
    sentences = [{"start": i * 40.0, "end": i * 40.0 + 40.0, "text": f"Window {i} line."} for i in range(8)]
    engine._chunk_sentences = lambda items: [[item] for item in items]
    visual = [{"start": 250.0, "end": 270.0, "value": 0.92, "reason": "Guest throws the mic"}]
    prompts, picked = [], []

    def fake_generate_json(prompt, **_kwargs):
        if "Score EVERY window" in prompt:
            prompts.append(prompt)
            return {"windows": [{"id": f"W{i}", "score": {1: 90, 2: 80, 3: 70}.get(i, 10)} for i in range(8)]}, {"model": "m"}
        sid = int(prompt.rsplit("\nS", 1)[1].split(" ", 1)[0])
        picked.append(sid)
        return {"clips": [{"start_id": sid, "end_id": sid, "title": "T", "hook": "A hook line here",
                           "virality_score": 70}]}, {"model": "m"}

    engine.generate_json = fake_generate_json
    result = engine.select_clip_candidates(sentences, 10, 50, 3, "fast", visual_moments=visual)

    assert "(on-camera moment 0.92: Guest throws the mic)" in "".join(prompts)
    assert sorted(picked) == [1, 2, 3, 6]
    tagged = [c for c in result["candidates"] if c["start"] == 240.0]
    assert tagged and tagged[0]["visual_score"] == 92
