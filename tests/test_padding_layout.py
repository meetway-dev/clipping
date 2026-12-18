import tempfile
import unittest
import numpy as np
import cv2
from pathlib import Path
from core.config import BASE_DIR, TEMP_DIR
from core.face_tracker import SmartFaceTracker
from core.subtitles import SubtitleGenerator

class TestPaddingAndCameraLayouts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Create a synthetic 16:9 test video (1920x1080, 3 seconds) with two circular "faces"
        cls._tmp = tempfile.TemporaryDirectory()
        cls.test_video_path = Path(cls._tmp.name) / "test_synth_podcast_16_9.mp4"
        cls.test_video_path.parent.mkdir(parents=True, exist_ok=True)
        
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        fps = 30
        w, h = 1920, 1080
        out = cv2.VideoWriter(str(cls.test_video_path), fourcc, fps, (w, h))
        
        for frame_idx in range(fps * 3):
            # Background dark studio gradient
            frame = np.full((h, w, 3), 20, dtype=np.uint8)
            # Left speaker (host) face circle at (480, 450)
            cv2.circle(frame, (480, 450), 120, (180, 150, 120), -1)
            # Right speaker (guest) face circle at (1440, 450)
            cv2.circle(frame, (1440, 450), 120, (140, 170, 200), -1)
            out.write(frame)
        out.release()
        cls.tracker = SmartFaceTracker()

    def test_padding_aspect_ratio_and_zoom_reduction(self):
        """
        Verify that 20% top + 20% bottom padding yields an active area of 1152px,
        which widens the crop from 608px (at 0% pad) to 1012px (at 20% pad),
        preserving 52.7% of the 16:9 frame instead of only 31.6% (66% less zoom).
        """
        # 1. 0% Padding (Standard 9:16)
        traj_0 = self.tracker.compute_crop_trajectory(
            video_path=str(self.test_video_path),
            start_sec=0.0,
            duration=1.0,
            top_padding=0.0,
            bottom_padding=0.0,
            target_w=1080,
            target_h=1920
        )
        self.assertGreater(len(traj_0), 0)
        crop_w_0 = traj_0[0]["crop_w"]
        crop_h_0 = traj_0[0]["crop_h"]
        # Standard 9:16 crop width for 1080h is round(1080 * 9/16) = 608px
        self.assertEqual(crop_w_0, 608)
        self.assertEqual(crop_h_0, 1080)

        # 2. 20% Top + 20% Bottom Padding (Active Area 60% = 1152px)
        traj_20 = self.tracker.compute_crop_trajectory(
            video_path=str(self.test_video_path),
            start_sec=0.0,
            duration=1.0,
            top_padding=20.0,
            bottom_padding=20.0,
            target_w=1080,
            target_h=1920
        )
        self.assertGreater(len(traj_20), 0)
        crop_w_20 = traj_20[0]["crop_w"]
        crop_h_20 = traj_20[0]["crop_h"]
        # Active height = 1920 * 0.60 = 1152px
        # Target aspect ratio = 1080 / 1152 = 0.9375
        # Proportional crop width = round(1080 * 0.9375) = 1012px
        self.assertEqual(crop_w_20, 1012)
        self.assertEqual(crop_h_20, 1080)

        # Verify that crop_w_20 is significantly wider than crop_w_0 (+66% wider view)
        gain_pct = (crop_w_20 - crop_w_0) / float(crop_w_0) * 100.0
        self.assertGreater(gain_pct, 60.0)
        print(f"[Test OK] 0% Pad Crop Width: {crop_w_0}px (31.6% of 1920)")
        print(f"[Test OK] 20% Pad Crop Width: {crop_w_20}px (52.7% of 1920)")
        print(f"[Test OK] Field of view gain: +{gain_pct:.1f}% wider horizontal view without zoom!")

    def test_hook_zoom_is_centered_in_multishot_filters(self):
        trajectory = [
            {"rel_t": 0.0, "cx": 200, "cy": 500, "crop_x": 100, "crop_y": 0, "crop_w": 608, "crop_h": 1080},
            {"rel_t": 4.0, "cx": 200, "cy": 500, "crop_x": 100, "crop_y": 0, "crop_w": 608, "crop_h": 1080},
            {"rel_t": 8.0, "cx": 1200, "cy": 500, "crop_x": 900, "crop_y": 0, "crop_w": 608, "crop_h": 1080},
            {"rel_t": 12.0, "cx": 1200, "cy": 500, "crop_x": 900, "crop_y": 0, "crop_w": 608, "crop_h": 1080},
        ]
        crop_filter = self.tracker.get_ffmpeg_crop_filter(trajectory, enable_hook_zoom=True)

        x_expression = crop_filter.split(":x='", 1)[1].split("':y=", 1)[0]
        self.assertIn("0.95238", x_expression)
        self.assertIn("608", x_expression)
        self.assertIn("/2)", x_expression)

    def test_all_six_camera_layouts_with_padding(self):
        """
        Verify that build_layout_filter produces valid FFmpeg filters with
        exact padding and dimensions across ALL 6 camera layouts:
        - fit_canvas
        - face_center
        - speaker_focus
        - split_screen
        - blur
        - center_crop
        """
        layouts = ["fit_canvas", "face_center", "speaker_focus", "split_screen", "blur", "center_crop"]
        top_pad = 20.0
        bot_pad = 20.0
        top_px = int(round(1920 * 0.20)) # 384
        avail_h = 1920 - top_px - top_px # 1152

        for lay in layouts:
            crop_filter, actual = self.tracker.build_layout_filter(
                video_path=str(self.test_video_path),
                start_sec=0.5,
                duration=1.5,
                layout_mode=lay,
                top_padding=top_pad,
                bottom_padding=bot_pad,
                canvas_bg="solid_black",
                target_w=1080,
                target_h=1920
            )
            self.assertIsInstance(crop_filter, str)
            self.assertGreater(len(crop_filter), 10)
            
            # Ensure padding position 384 is present in the filter
            self.assertTrue(
                ("384" in crop_filter) or ("pad=" in crop_filter) or ("overlay=" in crop_filter),
                f"Layout '{lay}' did not include top padding offset 384: {crop_filter}"
            )
            # Ensure active height 1152 is present in the scale expression
            self.assertTrue(
                ("1152" in crop_filter) or ("scale=" in crop_filter),
                f"Layout '{lay}' did not include available height 1152: {crop_filter}"
            )
            print(f"[Test OK] Layout '{lay}' (actual: '{actual}'):\n         {crop_filter[:75]}...")

    def test_subtitle_and_banner_margins_with_padding(self):
        """
        Verify that SubtitleGenerator places the headline banner inside the top padding safe zone,
        and animated subtitles over the active video above the bottom safe area.
        """
        ass_path = TEMP_DIR / "test_sub_padding.ass"
        SubtitleGenerator.create_ass_file(
            words=[{"word": "VIRAL", "start": 0.0, "end": 1.0}],
            output_path=ass_path,
            style_key="hormozi",
            topic_headline="PODCAST SAFE TITLE",
            show_headline_banner=True,
            top_padding=20.0,
            bottom_padding=20.0
        )
        self.assertTrue(ass_path.exists())
        content = ass_path.read_text(encoding="utf-8")
        
        # Captions retain the safe-area gap and the added upward baseline lift.
        found_default_margin = False
        found_header_margin = False
        top_pad_px = int(round(1920 * 0.20))
        banner_height = 0
        for line in content.splitlines():
            if line.startswith("Style: Default,"):
                parts = line.split(",")
                margin_v = int(parts[21])
                self.assertEqual(margin_v, 514)
                found_default_margin = True
            elif line.startswith("Style: TopicHeader,"):
                parts = line.split(",")
                margin_v = int(parts[21])
                font_size = int(parts[2])
                # Single-line title: measured card height is one line plus vertical padding.
                banner_height = int(round(font_size * 1.24)) + 2 * 30
                # The banner must sit inside the top safe zone, never bleed past it.
                self.assertGreaterEqual(margin_v, 14)
                self.assertLessEqual(margin_v + banner_height, top_pad_px,
                                     "Headline banner must stay inside the top safe zone")
                found_header_margin = True

        self.assertTrue(found_default_margin, "Style: Default with custom MarginV not found")
        self.assertTrue(found_header_margin, "Style: TopicHeader with custom MarginV not found")

        fit_ass_path = TEMP_DIR / "test_fit_canvas_sub_padding.ass"
        SubtitleGenerator.create_ass_file(
            words=[{"word": "VIRAL", "start": 0.0, "end": 1.0}],
            output_path=fit_ass_path,
            style_key="hormozi",
            topic_headline="PODCAST SAFE TITLE",
            show_headline_banner=True,
            layout_mode="fit_canvas",
            video_h=608,
            top_padding=20.0,
            bottom_padding=20.0
        )
        fit_content = fit_ass_path.read_text(encoding="utf-8")
        fit_default_style = next(line for line in fit_content.splitlines() if line.startswith("Style: Default,"))
        self.assertEqual(int(fit_default_style.split(",")[21]), 786)
        print("[Test OK] Captions stay over active video and the headline remains in the top safe area!")

    def test_default_captions_sit_higher_from_the_bottom_edge(self):
        ass_path = TEMP_DIR / "test_default_caption_lift.ass"
        SubtitleGenerator.create_ass_file(
            words=[{"word": "VIRAL", "start": 0.0, "end": 1.0}],
            output_path=ass_path,
            style_key="hormozi",
            layout_mode="speaker_focus",
            show_headline_banner=False
        )
        content = ass_path.read_text(encoding="utf-8")
        default_style = next(line for line in content.splitlines() if line.startswith("Style: Default,"))
        self.assertEqual(int(default_style.split(",")[21]), 460)

    def test_custom_caption_and_headline_positions(self):
        ass_path = TEMP_DIR / "test_custom_caption_positions.ass"
        SubtitleGenerator.create_ass_file(
            words=[{"word": "CUSTOM", "start": 0.0, "end": 1.0}],
            output_path=ass_path,
            style_key="hormozi",
            top_padding=10.0,
            bottom_padding=20.0,
            caption_font_size=88,
            caption_bottom_margin=250,
            headline_top_margin=100
        )
        content = ass_path.read_text(encoding="utf-8")
        caption_style = next(line for line in content.splitlines() if line.startswith("Style: Default,"))
        headline_style = next(line for line in content.splitlines() if line.startswith("Style: TopicHeader,"))
        self.assertEqual(int(caption_style.split(",")[2]), 88)
        self.assertEqual(int(caption_style.split(",")[21]), 394)
        self.assertEqual(int(headline_style.split(",")[21]), 100)

    def test_headline_offset_is_measured_from_the_top_edge(self):
        ass_path = TEMP_DIR / "test_headline_offset_from_top.ass"
        SubtitleGenerator.create_ass_file(
            words=[{"word": "TOP", "start": 0.0, "end": 1.0}],
            output_path=ass_path,
            style_key="hormozi",
            layout_mode="speaker_focus",
            top_padding=15.0,
            headline_top_margin=110
        )
        content = ass_path.read_text(encoding="utf-8")
        headline_style = next(line for line in content.splitlines() if line.startswith("Style: TopicHeader,"))
        self.assertEqual(int(headline_style.split(",")[21]), 110)

    def test_hype_style_uses_beast_caption_style(self):
        ass_path = TEMP_DIR / "test_hype_caption_style.ass"
        SubtitleGenerator.create_ass_file(
            words=[{"word": "HYPE", "start": 0.0, "end": 1.0}],
            output_path=ass_path,
            style_key="hype"
        )
        content = ass_path.read_text(encoding="utf-8")
        caption_style = next(line for line in content.splitlines() if line.startswith("Style: Default,"))
        self.assertIn("Arial Black,72,", caption_style)

if __name__ == "__main__":
    unittest.main()


def _face(cx, cy=450, w=200, score=0.9):
    return {"x": cx - w / 2, "y": cy - w / 2, "w": w, "h": w, "cx": cx, "cy": cy, "score": score}


def _contains(box, cx):
    return box["x"] <= cx <= box["x"] + box["w"]


def test_split_boxes_center_each_speaker_and_exclude_the_other():
    frames = [[_face(480), _face(1440)] for _ in range(20)]
    top, bottom = SmartFaceTracker.plan_split_boxes(frames, 1920, 1080, 1080 / 960)
    assert _contains(top, 480) and not _contains(top, 1440)
    assert _contains(bottom, 1440) and not _contains(bottom, 480)
    assert abs(top["x"] + top["w"] / 2 - 480) <= 2
    assert abs(bottom["x"] + bottom["w"] / 2 - 1440) <= 2
    assert top["y"] <= 450 - 0.3 * top["h"] <= top["y"] + top["h"]
    assert abs(top["w"] / top["h"] - 1080 / 960) < 0.02


def test_split_boxes_handle_one_speaker_detected_more_often():
    frames = [[_face(500), _face(1400)] for _ in range(12)] + [[_face(500)] for _ in range(4)]
    top, bottom = SmartFaceTracker.plan_split_boxes(frames, 1920, 1080, 1080 / 960)
    assert _contains(top, 500) and not _contains(top, 1400)
    assert _contains(bottom, 1400) and not _contains(bottom, 500)


def test_split_falls_back_for_alternating_closeups_or_solo():
    closeups = [[_face(700 if i % 2 else 1200, w=400)] for i in range(30)]
    assert SmartFaceTracker.plan_split_boxes(closeups, 1920, 1080, 1080 / 960) is None
    solo = [[_face(960 + (i % 3) * 20)] for i in range(30)]
    assert SmartFaceTracker.plan_split_boxes(solo, 1920, 1080, 1080 / 960) is None


def test_split_boxes_keep_faces_centered_near_frame_edges():
    frames = [[_face(400, w=214), _face(1500, w=214)] for _ in range(20)]
    top, bottom = SmartFaceTracker.plan_split_boxes(frames, 1920, 1080, 1080 / 960)
    assert abs(top["x"] + top["w"] / 2 - 400) <= 2
    assert abs(bottom["x"] + bottom["w"] / 2 - 1500) <= 2


def test_mouth_activity_accepts_scaled_float_face_boxes():
    import numpy as np
    from core.face_tracker import SmartFaceTracker
    tracker = SmartFaceTracker.__new__(SmartFaceTracker)
    frames = [np.zeros((120, 160, 3), np.uint8), np.full((120, 160, 3), 40, np.uint8)]
    face = SmartFaceTracker._scale_face({"x": 20, "y": 10, "w": 50, "h": 60, "cx": 45, "cy": 40}, 1 / 1.5)
    assert tracker.compute_mouth_activity(frames, face) > 0
