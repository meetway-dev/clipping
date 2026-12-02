import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

import cv2
from fastapi.testclient import TestClient

root_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root_dir))

import app as app_module
from app import app

client = TestClient(app)


class TestCustomSourceFetch(unittest.TestCase):
    def test_fetch_requires_exactly_one_source(self):
        response = client.post("/api/custom-sources/fetch")
        self.assertEqual(response.status_code, 400)

    def test_youtube_fetch_is_queued_without_starting_clip_pipeline(self):
        with patch("app.threading.Thread") as thread:
            response = client.post(
                "/api/custom-sources/fetch",
                data={
                    "youtube_url": "https://www.youtube.com/watch?v=abcdefghijk",
                    "studio_settings": '{"top_padding":12,"bottom_padding":18}'
                }
            )

        self.assertEqual(response.status_code, 202)
        job_id = response.json()["job_id"]
        self.assertEqual(client.get(f"/api/source-fetch-jobs/{job_id}").json()["status"], "queued")
        thread.assert_called_once()
        self.assertIs(thread.call_args.kwargs["target"], app_module._run_source_fetch_job)
        self.assertEqual(thread.call_args.kwargs["args"][-1], {
            "top_padding": 12,
            "bottom_padding": 18
        })

    def test_fetch_rejects_malformed_studio_settings(self):
        response = client.post(
            "/api/custom-sources/fetch",
            data={
                "youtube_url": "https://www.youtube.com/watch?v=abcdefghijk",
                "studio_settings": "not-json"
            }
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("studio_settings", response.json()["detail"])

    def test_fetch_worker_persists_source_only_project(self):
        job_id = str(uuid.uuid4())
        app_module.SOURCE_FETCH_JOBS[job_id] = {"job_id": job_id, "status": "queued", "progress": 0}
        try:
            with tempfile.NamedTemporaryFile(suffix=".mp4") as source:
                with patch("app.cv2.VideoCapture") as video_capture:
                    video_capture.return_value.isOpened.return_value = True
                    video_capture.return_value.get.side_effect = lambda prop: {
                        cv2.CAP_PROP_FPS: 30,
                        cv2.CAP_PROP_FRAME_COUNT: 300
                    }[prop]
                    with patch("app.YouTubeDownloader.get_info", return_value={
                        "title": "Fetched source", "thumbnail": "https://example.test/thumb.jpg"
                    }), patch("app.YouTubeDownloader.download", return_value=Path(source.name)), \
                         patch("app.HistoryManager.save_project_with_clips") as save_project, \
                         patch("app.HistoryManager.save_editor_project", return_value=True) as save_editor:
                        app_module._run_source_fetch_job(
                            job_id,
                            "https://www.youtube.com/watch?v=abcdefghijk",
                            None,
                            "https://www.youtube.com/watch?v=abcdefghijk",
                            "",
                            studio_settings={
                                "top_padding": 12,
                                "bottom_padding": 18,
                                "layout_mode": "fit_canvas"
                            }
                        )

            save_project.assert_called_once()
            self.assertEqual(save_project.call_args.kwargs["clips"], [])
            saved_editor_project = save_editor.call_args.args[1]
            self.assertEqual(saved_editor_project["settings"]["top_padding"], 12)
            self.assertEqual(saved_editor_project["settings"]["bottom_padding"], 18)
            self.assertEqual(saved_editor_project["settings"]["layout_mode"], "fit_canvas")
            self.assertEqual(save_project.call_args.kwargs["duration"], 10)
            self.assertEqual(app_module.SOURCE_FETCH_JOBS[job_id]["status"], "completed")
        finally:
            app_module.SOURCE_FETCH_JOBS.pop(job_id, None)

    def test_custom_render_transcribes_words_and_applies_studio_audio_settings(self):
        project_id = str(uuid.uuid4())
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "source.mp4"
            source.write_bytes(b"test source")
            output_dir = root / "outputs"
            temp_output = root / "temp"
            project = {
                "id": project_id,
                "title": "Custom source",
                "source_video": str(source),
                "duration": 60,
                "transcript_segments": []
            }
            transcript = [{
                "start": 10,
                "end": 12,
                "text": "spoken words",
                "words": [{"word": "Spoken", "start": 10.2, "end": 10.5, "probability": 0.99}]
            }]
            renderer = MagicMock()

            def render_clip(**kwargs):
                rendered = output_dir / "rendered.mp4"
                rendered.parent.mkdir(parents=True, exist_ok=True)
                rendered.write_bytes(b"rendered")
                return rendered

            renderer.return_value.render_clip.side_effect = render_clip
            payload = {
                "clips": [{
                    "id": "manual-clip",
                    "start": 10,
                    "end": 15,
                    "title": "Selected moment",
                    "hook": "",
                    "subtitle_style": "hormozi",
                    "word_case": "lower",
                    "inject_emojis": False,
                    "audioVolume": 0.5
                }],
                "editor_project": {
                    "title": "Custom source",
                    "settings": {
                        "voice_clarifier": False,
                        "pitch_preset": "deep_radio",
                        "bgm_track": "podcast_ambient",
                        "bgm_volume": 0.1,
                        "layout_mode": "fit_canvas",
                        "top_padding": 12,
                        "bottom_padding": 18,
                        "canvas_top_space": 620,
                        "canvas_bg": "heavy_blur",
                        "color_preset": "cinematic_pop",
                        "watermark": "@clipforge",
                        "watermark_position": "bottom_left",
                        "inject_emojis": False,
                        "progress_bar_color": "#FFB800",
                        "enable_hook_zoom": False,
                        "show_headline_banner": False,
                        "caption_font_size": 84,
                        "caption_bottom_margin": 510,
                        "headline_top_margin": 160
                    }
                }
            }

            with patch.object(app_module, "OUTPUTS_DIR", output_dir), \
                 patch.object(app_module, "TEMP_DIR", temp_output), \
                 patch.object(app_module.HistoryManager, "get_project_by_id", side_effect=[project, project]), \
                 patch.object(app_module.HistoryManager, "save_editor_project", return_value=True), \
                 patch.object(app_module.HistoryManager, "save_project_transcript", return_value=True) as save_transcript, \
                 patch.object(app_module.HistoryManager, "replace_project_clips") as save_clips, \
                 patch.object(app_module, "AudioTranscriber") as transcriber, \
                 patch.object(app_module, "SmartFaceTracker") as tracker, \
                 patch.object(app_module, "VideoRenderer", renderer), \
                 patch.object(app_module, "SubtitleGenerator") as subtitles, \
                 patch.object(app_module, "TikTokThumbnailDesigner"), \
                 patch.object(app_module, "ViralDetector"), \
                 patch.object(app_module, "create_clip_docs_files", return_value={}):
                transcriber.return_value.transcribe.return_value = {"segments": transcript}
                tracker.return_value.build_layout_filter.return_value = ("crop-filter", "speaker_focus")
                response = client.post(
                    f"/api/projects/{project_id}/apply-timeline-edits",
                    json=payload
                )

        self.assertEqual(response.status_code, 200, response.text)
        save_transcript.assert_called_once_with(project_id, transcript)
        render_args = renderer.return_value.render_clip.call_args.kwargs
        self.assertFalse(render_args["enable_voice_clarifier"])
        self.assertEqual(render_args["pitch_preset"], "deep_radio")
        self.assertEqual(render_args["bgm_track"], "podcast_ambient")
        self.assertEqual(render_args["bgm_volume"], 0.1)
        self.assertEqual(render_args["audio_volume"], 0.5)
        tracker_args = tracker.return_value.build_layout_filter.call_args.kwargs
        self.assertEqual(tracker_args["layout_mode"], "fit_canvas")
        self.assertEqual(tracker_args["top_padding"], 12)
        self.assertEqual(tracker_args["bottom_padding"], 18)
        self.assertEqual(tracker_args["canvas_top_space"], 620)
        self.assertEqual(tracker_args["canvas_bg"], "heavy_blur")
        self.assertEqual(render_args["color_preset"], "cinematic_pop")
        self.assertEqual(render_args["watermark_text"], "@clipforge")
        self.assertEqual(render_args["watermark_position"], "bottom_left")
        self.assertEqual(render_args["progress_bar_color"], "#FFB800")
        self.assertFalse(render_args["enable_punch_in_zoom"])
        caption_args = subtitles.create_ass_file.call_args.kwargs
        self.assertFalse(caption_args["enable_auto_emojis"])
        self.assertFalse(caption_args["show_headline_banner"])
        self.assertEqual(caption_args["top_padding"], 12)
        self.assertEqual(caption_args["bottom_padding"], 18)
        self.assertEqual(caption_args["caption_font_size"], 84)
        self.assertEqual(caption_args["caption_bottom_margin"], 510)
        self.assertEqual(caption_args["headline_top_margin"], 160)
        rendered_clips = save_clips.call_args.args[1]
        self.assertEqual(rendered_clips[0]["words"][0]["word"], "spoken")


if __name__ == "__main__":
    unittest.main()
