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
