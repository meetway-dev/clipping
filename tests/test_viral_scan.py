import time
from unittest.mock import patch

from fastapi.testclient import TestClient

import app as app_module


def _seed_scan(tmp_path):
    video = tmp_path / "source.mp4"
    video.write_bytes(b"MP4")
    clips = [{"start": 10.0, "end": 40.0, "title": "A"}, {"start": 90.0, "end": 130.0, "title": "B"}]
    app_module.SCAN_JOBS["scan-1"] = {
        "job_id": "scan-1", "status": "completed",
        "result": {"title": "Talk", "thumbnail": "t.jpg", "source_url": "https://youtu.be/x", "source_video": str(video), "clips": clips},
    }
    return clips


def test_create_from_scan_uses_only_picked_clips(tmp_path):
    clips = _seed_scan(tmp_path)
    client = TestClient(app_module.app)
    with patch.object(app_module, "run_pipeline_task") as worker:
        response = client.post("/api/clips/create", data={"scan_id": "scan-1", "selected_clips": "[1]"})
        for _ in range(50):
            if worker.called:
                break
            time.sleep(0.02)
    assert response.status_code == 200, response.text
    job = app_module.JOBS[response.json()["job_id"]]
    assert job["options"]["selected_clips"] == [clips[1]]
    assert job["options"]["max_clips"] == 1
    assert job["options"]["source_url"] == "https://youtu.be/x"
    args = worker.call_args.args
    assert args[1].endswith("source.mp4") and args[2] is None


def test_create_from_scan_rejects_bad_selection(tmp_path):
    _seed_scan(tmp_path)
    client = TestClient(app_module.app)
    with patch.object(app_module, "run_pipeline_task"):
        assert client.post("/api/clips/create", data={"scan_id": "scan-1", "selected_clips": "[5]"}).status_code == 400
        assert client.post("/api/clips/create", data={"scan_id": "missing"}).status_code == 404


def test_scan_status_hides_server_path(tmp_path):
    _seed_scan(tmp_path)
    body = TestClient(app_module.app).get("/api/viral-scan/scan-1").json()
    assert "source_video" not in body["result"]


def test_timestamps_only_scan_needs_readable_times():
    client = TestClient(app_module.app)
    response = client.post("/api/viral-scan/start", data={"youtube_url": "https://youtu.be/dQw4w9WgXcQ", "hints": "hello", "include_ai": "false"})
    assert response.status_code == 400


def test_timestamps_only_scan_skips_ai(tmp_path):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"MP4")
    app_module.SCAN_JOBS["scan-notes"] = {"job_id": "scan-notes", "status": "queued", "result": None}
    segments = [{"start": 0.0, "end": 120.0, "text": "hello world"}]
    with patch.object(app_module, "AudioTranscriber"), \
         patch.object(app_module, "cached_transcribe", return_value={"segments": segments, "duration": 120.0}), \
         patch.object(app_module.SemanticSentenceAligner, "reconstruct_sentences", return_value=[{"start": 0, "end": 120}]), \
         patch.object(app_module, "ViralDetector") as detector_cls:
        detector = detector_cls.return_value
        detector._snap_llm_clips.side_effect = lambda s, reqs, *a: reqs
        detector._finalize_clip_edges.side_effect = lambda s, clips, **k: clips
        detector.generate_podcast_summary.return_value = {}
        app_module._run_viral_scan("scan-notes", None, str(video), {
            "hints": "Intro 0:10-0:40\nStory 1:00", "min_clip_seconds": 20, "max_clip_seconds": 60, "include_ai": False})
    job = app_module.SCAN_JOBS["scan-notes"]
    assert job["status"] == "completed", job
    detector.find_viral_clips.assert_not_called()
    assert [c["origin"] for c in job["result"]["clips"]] == ["notes_range", "notes_chapter"]


def test_topic_notes_run_ai_with_brief_and_are_preselected(tmp_path):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"MP4")
    app_module.SCAN_JOBS["scan-brief"] = {"job_id": "scan-brief", "status": "queued", "result": None}
    segments = [{"start": 0.0, "end": 120.0, "text": "hello world"}]
    ai_clip = {"start": 30.0, "end": 70.0, "duration": 40.0, "title": "Failed business", "hook": "h",
               "virality_score": 88, "model_provenance": {"source": "gemini"}}
    with patch.object(app_module, "AudioTranscriber"), \
         patch.object(app_module, "cached_transcribe", return_value={"segments": segments, "duration": 120.0}), \
         patch.object(app_module, "ViralDetector") as detector_cls:
        detector = detector_cls.return_value
        detector.find_viral_clips.return_value = [ai_clip]
        detector.generate_podcast_summary.return_value = {}
        app_module._run_viral_scan("scan-brief", None, str(video), {
            "hints": "Find where he talks about his first failed business", "min_clip_seconds": 20,
            "max_clip_seconds": 60, "include_ai": False})
    job = app_module.SCAN_JOBS["scan-brief"]
    assert job["status"] == "completed", job
    assert "first failed business" in detector.find_viral_clips.call_args.kwargs["brief"]
    assert [c["origin"] for c in job["result"]["clips"]] == ["brief"]
