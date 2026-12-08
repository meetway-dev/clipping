import os
import time

import app as app_module


def _old(p):
    t = time.time() - 7200
    os.utime(p, (t, t))


def test_clear_temp_keeps_model_cache_and_recent_files():
    temp = app_module.TEMP_DIR
    (temp / "whisper_cache").mkdir()
    model = temp / "whisper_cache" / "model.bin"
    model.write_bytes(b"m" * 10)
    _old(model)

    stale = temp / "old_audio.wav"
    stale.write_bytes(b"a" * 100)
    _old(stale)

    stale_dir = temp / "quiz_abc"
    stale_dir.mkdir()
    inner = stale_dir / "frame.png"
    inner.write_bytes(b"f" * 50)
    _old(inner)

    fresh = temp / "rendering_now.ass"
    fresh.write_text("x")

    assert app_module.get_temp_usage()["bytes"] == 151

    r = app_module.clear_temp_files()

    assert r == {"freed_bytes": 150, "removed": 2, "skipped": 1}
    assert model.exists() and fresh.exists()
    assert not stale.exists() and not stale_dir.exists()
