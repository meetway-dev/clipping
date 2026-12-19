import os
import time

from core import config, storage_cleanup
from core.history_manager import HistoryManager


def _old(*paths):
    t = time.time() - 7200
    for p in paths:
        os.utime(p, (t, t))


def _seed(pid, source, stem, folder):
    HistoryManager.save_project_with_clips(
        project_id=pid, title="T", source_type="upload", source_identifier="x", thumbnail_url="",
        duration=10, source_video=str(source),
        clips=[{"id": f"{pid}_c", "filename": f"{stem}.mp4", "folder_name": folder, "title": "C", "start": 0, "end": 5, "duration": 5}],
    )


def test_orphans_skip_library_files_and_delete_leftovers():
    up, out = config.UPLOADS_DIR, config.OUTPUTS_DIR
    kept_src = up / "aaaaaaaa_talk.mp4"
    kept_src.write_bytes(b"v" * 10)
    (out / "Keep.mp4").write_bytes(b"c")
    (out / "Keep_thumb_1.jpg").write_bytes(b"j")
    (out / "Keep").mkdir()
    (out / "Quiz").mkdir()
    _seed("aaaaaaaa-1111", kept_src, "Keep", "Keep")

    lost_src = up / "lost.mp4"
    lost_src.write_bytes(b"x" * 100)
    lost_clip = out / "Gone.mp4"
    lost_clip.write_bytes(b"y" * 20)
    lost_quiz = out / "Quiz" / "old.mp4"
    lost_quiz.write_bytes(b"q" * 5)
    fresh = out / "rendering.mp4"
    fresh.write_bytes(b"z")
    _old(kept_src, lost_src, lost_clip, lost_quiz)

    assert set(storage_cleanup.find_orphans()) == {lost_src, lost_clip, lost_quiz, fresh}
    assert storage_cleanup.usage()["unused"] == 126

    r = storage_cleanup.remove_entries(storage_cleanup.find_orphans())

    assert r == {"freed_bytes": 125, "removed": 3, "skipped": 1}
    assert kept_src.exists() and (out / "Keep.mp4").exists() and (out / "Keep").is_dir() and fresh.exists()


def test_delete_project_removes_clip_files_and_unshared_source():
    up, out = config.UPLOADS_DIR, config.OUTPUTS_DIR
    src_dir = up / "source_bbbbbbbb"
    src_dir.mkdir()
    src = src_dir / "video.mp4"
    src.write_bytes(b"v")
    for name in ("Clip.mp4", "Clip.jpg", "Clip_thumb_2.jpg"):
        (out / name).write_bytes(b"c")
    (out / "Clip").mkdir()
    (out / "Clip" / "Clip.mp4").write_bytes(b"c")
    _seed("bbbbbbbb-2222", src, "Clip", "Clip")

    HistoryManager.delete_project("bbbbbbbb-2222", delete_source=True)

    assert not src_dir.exists()
    assert not any(out.iterdir())


def test_delete_project_keeps_source_by_default():
    src = config.UPLOADS_DIR / "shared.mp4"
    src.write_bytes(b"v")
    _seed("cccccccc-3333", src, "Other", "")

    HistoryManager.delete_project("cccccccc-3333")

    assert src.exists()
