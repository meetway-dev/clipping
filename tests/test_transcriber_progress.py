from types import SimpleNamespace
from unittest.mock import patch

from core.transcriber import AudioTranscriber, CPU_THREADS


class FakeModel:
    def transcribe(self, *_args, **_kwargs):
        segs = [SimpleNamespace(id=i, start=i * 10.0, end=i * 10.0 + 10.0, text=" hi ", words=[]) for i in range(3)]
        return iter(segs), SimpleNamespace(language="en", duration=30.0)


def test_transcribe_reports_progress_per_segment(tmp_path):
    t = AudioTranscriber()
    t._model = FakeModel()
    wav = tmp_path / "a.wav"
    seen = []
    with patch.object(AudioTranscriber, "extract_audio", return_value=wav), \
         patch.object(AudioTranscriber, "load_audio_numpy", return_value=[0.0]):
        result = t.transcribe("x.mp4", progress_cb=lambda done, total: seen.append((done, total)))
    assert seen == [(10.0, 30.0), (20.0, 30.0), (30.0, 30.0)]
    assert len(result["segments"]) == 3


def test_cpu_uses_more_than_default_threads():
    assert CPU_THREADS >= 4
