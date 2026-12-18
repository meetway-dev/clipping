"""
Test Suite for Episode Multi-Clip Timeline Studio Editor
Verifies:
1. GET /api/projects/{id}: Retrieves project details, clips, and transcript segments.
2. GET /api/projects/{id}/source-video: Streams source video with byte-range support.
3. POST /api/projects/{id}/apply-timeline-edits: Re-renders vertical clips from source video,
   generates 2 distinct covers & docs per clip, replaces old clips in DB.
4. GET /api/projects/{id}/download-zip: Packages newly edited clips in topic folders with thumbnails & docs.
"""

import sys
import os
import io
import json
import zipfile
import gc
import tempfile
import time
import unittest
import sqlite3
from pathlib import Path
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient

root_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root_dir))

from app import app, OUTPUTS_DIR, TEMP_DIR, UPLOADS_DIR
import core.history_manager as history_manager
from core.history_manager import HistoryManager

client = TestClient(app)

class TestTimelineEditor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.test_vid = root_dir / "storage" / "uploads" / "yt_uslV_dz6APY.mp4"
        if not cls.test_vid.exists():
            raise unittest.SkipTest(f"Source test video not found at {cls.test_vid}")

        cls._original_db_path = history_manager.DB_PATH
        cls._db_temp_dir = tempfile.TemporaryDirectory()
        history_manager.DB_PATH = Path(cls._db_temp_dir.name) / "clipforge_v2.db"
        HistoryManager.init_db()
        OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
        TEMP_DIR.mkdir(parents=True, exist_ok=True)

        cls.project_id = "test_timeline_project_1"
        HistoryManager.delete_project(cls.project_id)
        # Seed test project with 1 initial clip
        HistoryManager.save_project_with_clips(
            project_id=cls.project_id,
            title="Podcast on Health & Statins",
            source_type="upload",
            source_identifier="yt_uslV_dz6APY.mp4",
            thumbnail_url="/media/test.jpg",
            duration=666.85,
            source_video=str(cls.test_vid),
            clips=[
                {
                    "id": "old_clip_1",
                    "filename": "old_clip.mp4",
                    "title": "Old Clip 1",
                    "hook": "OLD HOOK",
                    "start": 0.0,
                    "end": 30.0,
                    "duration": 30.0
                }
            ],
            transcript_segments=[
                {"start": 0.0, "end": 15.0, "text": "Statins are widely prescribed for cholesterol."},
                {"start": 15.0, "end": 35.0, "text": "However there is controversy around diabetes risk."},
                {"start": 35.0, "end": 60.0, "text": "Let us examine the clinical trials."}
            ]
        )

    @classmethod
    def tearDownClass(cls):
        try:
            HistoryManager.delete_project(cls.project_id)
        finally:
            history_manager.DB_PATH = cls._original_db_path
            gc.collect()
            cls._db_temp_dir.cleanup()

    def test_01_get_project_details(self):
        """Verify GET /api/projects/{id} returns project with clips and segments."""
        resp = client.get(f"/api/projects/{self.project_id}")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["id"], self.project_id)
        self.assertEqual(data["title"], "Podcast on Health & Statins")
        self.assertEqual(len(data["clips"]), 1)
        self.assertTrue(len(data.get("transcript_segments", [])) >= 3)
        self.assertTrue(data.get("source_video"))

    def test_02_stream_source_video(self):
        """Verify GET /api/projects/{id}/source-video serves video with Range support."""
        resp = client.get(
            f"/api/projects/{self.project_id}/source-video",
            headers={"Range": "bytes=0-1024"}
        )
        self.assertIn(resp.status_code, [200, 206])
        self.assertEqual(resp.headers.get("content-type"), "video/mp4")
        self.assertTrue(len(resp.content) > 0)

    def test_03_source_directory_falls_back_to_real_file(self):
        """A directory stored as source_video must not be passed to FileResponse."""
        db_path = history_manager.DB_PATH
        with sqlite3.connect(db_path, timeout=10.0) as conn:
            conn.execute(
                "UPDATE projects SET source_video = ? WHERE id = ?",
                (str(OUTPUTS_DIR), self.project_id)
            )
            conn.commit()

        try:
            resp = client.get(
                f"/api/projects/{self.project_id}/source-video",
                headers={"Range": "bytes=0-1024"}
            )
            self.assertIn(resp.status_code, [200, 206])
            self.assertEqual(resp.headers.get("content-type"), "video/mp4")
            self.assertTrue(len(resp.content) > 0)
        finally:
            with sqlite3.connect(db_path, timeout=10.0) as conn:
                conn.execute(
                    "UPDATE projects SET source_video = ? WHERE id = ?",
                    (str(self.test_vid), self.project_id)
                )
                conn.commit()

    def test_04_apply_timeline_edits(self):
        """
        Verify POST /api/projects/{id}/apply-timeline-edits renders 2 adjusted clips,
        produces 2 distinct covers & docs each, and updates the database.
        """
        payload = {
            "clips": [
                {
                    "id": "edited_clip_1",
                    "start": 5.0,
                    "end": 10.0,
                    "title": "Statin Myths Debunked",
                    "hook": "THE STATIN TRUTH",
                    "subtitle_style": "hormozi",
                    "layout_mode": "speaker_focus"
                },
                {
                    "id": "edited_clip_2",
                    "start": 18.0,
                    "end": 23.0,
                    "title": "Diabetes and Cholesterol",
                    "hook": "DO NOT IGNORE THIS",
                    "subtitle_style": "hype",
                    "layout_mode": "fit_canvas"
                }
            ]
        }

        resp = client.post(f"/api/projects/{self.project_id}/apply-timeline-edits", json=payload)
        self.assertEqual(resp.status_code, 200, f"Error: {resp.text}")
        data = resp.json()
        self.assertEqual(data["status"], "success")

        updated_project = data["project"]
        self.assertEqual(updated_project["clip_count"], 2)
        self.assertEqual(len(updated_project["clips"]), 2)

        # Verify both clips exist in DB and on disk
        for c in updated_project["clips"]:
            self.assertIn(c["title"], ["Statin Myths Debunked", "Diabetes and Cholesterol"])
            folder_name = c.get("folder_name")
            self.assertTrue(folder_name)
            clip_folder = OUTPUTS_DIR / folder_name
            self.assertTrue(clip_folder.exists(), f"Folder {clip_folder} not found")

            # Check the editorial cover and the grounded key-points cover.
            editorial_thumb = list(clip_folder.glob("*_thumb_1.jpg"))
            takeaways_thumb = list(clip_folder.glob("*_thumb_2.jpg"))
            self.assertTrue(len(editorial_thumb) > 0, "Editorial cover missing")
            self.assertTrue(len(takeaways_thumb) > 0, "Key-points cover missing")
            self.assertTrue(list(clip_folder.glob("*_thumb_3.jpg")), "Third cover missing")

            # Check docs files
            docx_files = list(clip_folder.glob("*_docs.docx"))
            self.assertTrue(len(docx_files) > 0, "Docx file missing")

    def test_05_save_and_restore_editor_state(self):
        """Verify normalized editor state is persisted and returned unchanged."""
        payload = {
            "editor_project": {
                "projectId": self.project_id,
                "title": "Podcast on Health & Statins",
                "fps": 29.97,
                "width": 1080,
                "height": 1920,
                "durationFrames": 19974,
                "tracks": [
                    {"id": "video-main", "type": "video", "name": "Main Video", "clips": []},
                    {"id": "text-main", "type": "text", "name": "Text", "clips": []}
                ],
                "clips": [{"id": "clip-a", "start": 5.0, "end": 10.0}],
                "settings": {"aspectRatio": "9:16", "resolution": "1080x1920"}
            }
        }
        resp = client.post(f"/api/projects/{self.project_id}/editor-state", json=payload)
        self.assertEqual(resp.status_code, 200, f"Error: {resp.text}")
        data = resp.json()
        self.assertEqual(data["status"], "success")

        restored = client.get(f"/api/projects/{self.project_id}")
        self.assertEqual(restored.status_code, 200)
        editor = restored.json()["editor_project"]
        self.assertEqual(editor["fps"], 29.97)
        self.assertEqual(editor["width"], 1080)
        self.assertEqual(len(editor["tracks"]), 2)
        self.assertEqual(editor["clips"][0]["id"], "clip-a")

    def test_06_background_render_job_reports_completion(self):
        """The editor can poll a background render job through to its final result."""
        with patch("app.apply_timeline_edits", new_callable=MagicMock) as render:
            render.return_value = {"status": "success", "project": {}, "clips": []}
            response = client.post(
                f"/api/projects/{self.project_id}/apply-timeline-edits/start",
                json={"clips": [{"start": 5, "end": 10}]}
            )
            self.assertEqual(response.status_code, 202, response.text)
            job_id = response.json()["job_id"]

            for _ in range(100):
                status = client.get(f"/api/editor-render-jobs/{job_id}")
                self.assertEqual(status.status_code, 200, status.text)
                if status.json()["status"] in ("completed", "failed"):
                    break
                time.sleep(0.01)

            self.assertEqual(status.json()["status"], "completed")
            self.assertEqual(status.json()["progress"], 100)
            self.assertEqual(status.json()["result"]["status"], "success")

    def test_07_background_render_job_exposes_failure_detail(self):
        """A worker failure is returned to the editor instead of a generic toast."""
        with patch("app.apply_timeline_edits", new_callable=MagicMock) as render:
            render.side_effect = RuntimeError("FFmpeg encoder failed")
            response = client.post(
                f"/api/projects/{self.project_id}/apply-timeline-edits/start",
                json={"clips": [{"start": 5, "end": 10}]}
            )
            self.assertEqual(response.status_code, 202, response.text)
            job_id = response.json()["job_id"]

            for _ in range(100):
                status = client.get(f"/api/editor-render-jobs/{job_id}")
                if status.json()["status"] in ("completed", "failed"):
                    break
                time.sleep(0.01)

            self.assertEqual(status.json()["status"], "failed")
            self.assertIn("FFmpeg encoder failed", status.json()["error"])

    def test_08_chapter_extract_runs_as_background_job(self):
        """A topic chapter can be queued and its saved clip is reported as complete."""
        with patch("app.extract_custom_clip", new_callable=MagicMock) as extract:
            extract.return_value = {
                "status": "success",
                "clip": {"id": "chapter-clip", "title": "Training Intervals"}
            }
            response = client.post(
                "/api/clips/custom-extract/start",
                json={
                    "project_id": self.project_id,
                    "start_sec": 15,
                    "end_sec": 35,
                    "title": "Training Intervals"
                }
            )
            self.assertEqual(response.status_code, 202, response.text)
            job_id = response.json()["job_id"]

            for _ in range(100):
                status = client.get(f"/api/render-jobs/{job_id}")
                self.assertEqual(status.status_code, 200, status.text)
                if status.json()["status"] in ("completed", "failed"):
                    break
                time.sleep(0.01)

            self.assertEqual(status.json()["kind"], "chapter_extraction")
            self.assertEqual(status.json()["status"], "completed")
            self.assertEqual(status.json()["result"]["clip_id"], "chapter-clip")

    def test_09_chapter_extract_rejects_out_of_range_times(self):
        response = client.post(
            "/api/clips/custom-extract/start",
            json={
                "project_id": self.project_id,
                "start_sec": 700,
                "end_sec": 800,
                "title": "Invalid Chapter"
            }
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("outside the source video", response.json()["detail"])

    def test_10_custom_extract_uses_transcribed_word_for_hook(self):
        pipeline = MagicMock()
        pipeline.return_value.transcriber.transcribe_segment.return_value = [
            {"word": "Running", "start": 15.0, "end": 15.3}
        ]
        tracker = MagicMock()
        tracker.return_value.build_layout_filter.return_value = ("crop-filter", "speaker_focus")
        renderer = MagicMock()
        renderer.return_value.render_clip.return_value = OUTPUTS_DIR / "mock_custom_extract.mp4"
        social_kit = {"caption": "Test"}

        with patch("app.ClipForgePipeline", pipeline), \
             patch("app.ClipBriefAgent") as clip_brief_agent, \
             patch("app.SmartFaceTracker", tracker), \
             patch("app.SubtitleGenerator.create_ass_file"), \
             patch("app.VideoRenderer", renderer), \
             patch("app.TikTokThumbnailDesigner.create_tiktok_thumbnail"), \
             patch("app.ViralDetector") as detector, \
             patch("app.HistoryManager.add_single_clip") as add_clip:
            detector.return_value.generate_social_kit.return_value = social_kit
            clip_brief_agent.return_value.create_brief.return_value = {
                "summary": "A test clip brief.",
                "key_points": ["A grounded test point."],
                "source": "test",
                "model": None,
                "warning": None,
            }
            response = client.post(
                "/api/clips/custom-extract",
                json={
                    "project_id": self.project_id,
                    "start_sec": 15,
                    "end_sec": 35,
                    "title": "Running Training"
                }
            )

        self.assertEqual(response.status_code, 200, response.text)
        clip = response.json()["clip"]
        self.assertEqual(clip["hook"], "Running")
        add_clip.assert_called_once()

    def test_11_download_project_zip_with_edited_clips(self):
        """Verify ZIP download organizes newly edited clips in topic folders."""
        resp = client.get(f"/api/projects/{self.project_id}/download-zip")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers.get("content-type"), "application/zip")

        # Inspect ZIP archive contents
        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            namelist = zf.namelist()
            self.assertTrue(any("Statin_Myths" in name for name in namelist))
            self.assertTrue(any("Diabetes_and_Cholesterol" in name for name in namelist))
            self.assertTrue(any("docs" in name.lower() for name in namelist))
            self.assertTrue(any("_thumb_1" in name for name in namelist))

if __name__ == "__main__":
    unittest.main()
