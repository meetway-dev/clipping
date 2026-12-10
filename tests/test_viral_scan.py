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
