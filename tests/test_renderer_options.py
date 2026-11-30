import subprocess
import unittest
from unittest.mock import patch

from core.renderer import VideoRenderer


class TestRendererOptions(unittest.TestCase):
    def render_command(self, **options):
        renderer = VideoRenderer.__new__(VideoRenderer)
        renderer.ffmpeg_path = "ffmpeg"
        renderer._nvenc_supported = False

        result = subprocess.CompletedProcess(args=["ffmpeg"], returncode=0, stdout="", stderr="")
        with patch("core.renderer.subprocess.run", return_value=result) as run:
            with patch.object(renderer, "generate_thumbnail"):
                render_options = {
                    "enable_punch_in_zoom": False,
                    "enable_loudnorm": False
                }
                render_options.update(options)
                renderer.render_clip(
                    video_path="input.mp4",
                    start_sec=0,
                    duration=4,
                    crop_filter="scale=1080:1920",
                    output_filename="test_hook_zoom.mp4",
                    **render_options
                )

        return run.call_args[0][0]

    def render_filter(self, enable_punch_in_zoom=False):
        command = self.render_command(enable_punch_in_zoom=enable_punch_in_zoom)
        return command[command.index("-vf") + 1]

    def test_hook_zoom_is_centered_and_respects_toggle(self):
        enabled_filter = self.render_filter(True)
        self.assertIn("0.95238", enabled_filter)
        self.assertIn("lt(t,3.0)", enabled_filter)
        self.assertIn("(iw-ow)/2", enabled_filter)
        self.assertIn("(ih-oh)/2", enabled_filter)

        disabled_filter = self.render_filter()
        self.assertNotIn("0.95238", disabled_filter)

    def test_voice_clarifier_controls_denoising_and_loudness(self):
        command = self.render_command(enable_voice_clarifier=True, enable_loudnorm=True)
        audio_filter = command[command.index("-af") + 1]
        self.assertIn("afftdn=", audio_filter)
        self.assertIn("loudnorm=I=-14", audio_filter)

        unprocessed_command = self.render_command(
            enable_voice_clarifier=False,
            enable_loudnorm=False
        )
        self.assertNotIn("-af", unprocessed_command)


if __name__ == "__main__":
    unittest.main()
