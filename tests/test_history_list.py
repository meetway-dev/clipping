from core.history_manager import HistoryManager


def test_list_view_rehydrates_editor_project_when_transcript_exists():
    HistoryManager.save_project_with_clips(
        "p1", "Talk", "upload", "talk.mp4", "", 60.0, [],
        transcript_segments=[{"start": 0, "end": 1, "text": "hi"}],
    )
    assert HistoryManager.save_editor_project("p1", {"version": 2, "tracks": []})
    project = next(p for p in HistoryManager.get_all_projects() if p["id"] == "p1")
    assert project["transcript_segments"]
    assert project["editor_project"] == {"version": 2, "tracks": []}


def test_light_list_skips_words_and_transcript():
    HistoryManager.save_project_with_clips(
        "p2", "Talk", "upload", "talk.mp4", "", 60.0,
        [{"id": "c1", "filename": "c1.mp4", "words": [{"word": "hi", "start": 0, "end": 1}]}],
        transcript_segments=[{"start": 0, "end": 1, "text": "hi"}],
    )
    light = next(p for p in HistoryManager.get_all_projects(light=True) if p["id"] == "p2")
    assert light["has_transcript"] and "transcript_segments" not in light
    assert light["clips"][0]["filename"] == "c1.mp4" and "words" not in light["clips"][0]
    full = next(p for p in HistoryManager.get_all_projects() if p["id"] == "p2")
    assert full["clips"][0]["words"] and full["transcript_segments"]
