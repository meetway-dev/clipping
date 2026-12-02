import unittest

from core.editor_project import normalize_editor_project


class TestEditorProject(unittest.TestCase):
    def test_migrates_legacy_source_ranges_to_separate_timeline_positions(self):
        project = normalize_editor_project({
            "clips": [
                {"id": "first", "start": 130, "end": 165},
                {"id": "second", "start": 500, "end": 545},
            ]
        }, source_duration=1800)

        first, second = project["clips"]
        self.assertEqual(project["schemaVersion"], 2)
        self.assertEqual((first["sourceInSec"], first["sourceOutSec"]), (130, 165))
        self.assertEqual((first["timelineStartSec"], first["timelineDurationSec"]), (0, 35))
        self.assertEqual((second["sourceInSec"], second["sourceOutSec"]), (500, 545))
        self.assertEqual((second["timelineStartSec"], second["timelineDurationSec"]), (35, 45))

    def test_rejects_clip_ranges_outside_source_media(self):
        with self.assertRaisesRegex(ValueError, "exceeds the source video duration"):
            normalize_editor_project({
                "clips": [{"start": 59, "end": 61}]
            }, source_duration=60)

    def test_rejects_non_finite_source_timestamps(self):
        with self.assertRaisesRegex(ValueError, "must be finite"):
            normalize_editor_project({
                "clips": [{"start": float("nan"), "end": 10}]
            }, source_duration=60)

    def test_preserves_v2_timeline_positions_and_audio_volume(self):
        project = normalize_editor_project({
            "schemaVersion": 2,
            "clips": [{
                "sourceInSec": 5,
                "sourceOutSec": 15,
                "timelineStartSec": 24,
                "audioVolume": 1.5,
            }]
        }, source_duration=60)

        clip = project["clips"][0]
        self.assertEqual(clip["timelineStartSec"], 24)
        self.assertEqual(clip["audioVolume"], 1.5)

    def test_rejects_out_of_range_audio_volume(self):
        with self.assertRaisesRegex(ValueError, "audio volume must be between 0 and 2"):
            normalize_editor_project({
                "clips": [{"start": 0, "end": 10, "audioVolume": 2.1}]
            }, source_duration=60)


if __name__ == "__main__":
    unittest.main()
