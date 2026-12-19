import tempfile
import unittest
from pathlib import Path
from unittest import mock

import app as app_module


class SourceResolutionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.uploads, self.temp, self.outputs = root / "uploads", root / "temp", root / "outputs"
        for d in (self.uploads, self.temp, self.outputs):
            d.mkdir()
        self.patches = [
            mock.patch.object(app_module, "UPLOADS_DIR", self.uploads),
            mock.patch.object(app_module, "TEMP_DIR", self.temp),
            mock.patch.object(app_module, "OUTPUTS_DIR", self.outputs),
            mock.patch.object(
                app_module.HistoryManager,
                "get_project_by_id",
                return_value={"source_video": str(root / "missing.mp4")},
            ),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_rendered_clip_is_never_used_as_source(self):
        (self.outputs / "reburn_abcdef12_c1_1.mp4").write_bytes(b"x")
        (self.uploads / "unrelated.mp4").write_bytes(b"x")
        self.assertIsNone(app_module._resolve_video_source("abcdef12-project"))

    def test_project_upload_still_resolves(self):
        (self.outputs / "reburn_abcdef12_c1_1.mp4").write_bytes(b"x")
        original = self.uploads / "abcdef12_source.mp4"
        original.write_bytes(b"x")
        self.assertEqual(app_module._resolve_video_source("abcdef12-project"), original)

    def test_unknown_source_does_not_fall_back_to_newest_upload(self):
        (self.uploads / "unrelated.mp4").write_bytes(b"x")
        with mock.patch.object(app_module.HistoryManager, "get_project_by_id", return_value=None):
            self.assertIsNone(app_module._resolve_video_source("no-such-project-id"))
            self.assertIsNone(app_module._resolve_video_source("a"))

    def test_empty_source_uses_newest_upload(self):
        newest = self.uploads / "latest.mp4"
        newest.write_bytes(b"x")
        self.assertEqual(app_module._resolve_video_source(""), newest)


if __name__ == "__main__":
    unittest.main()
