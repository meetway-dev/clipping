import re
from pathlib import Path

APP_JS = (Path(__file__).resolve().parent.parent / "web" / "static" / "js" / "app.js").read_text(encoding="utf-8")


def _function_body(name):
    start = APP_JS.index(f"function {name}(")
    depth = 0
    for i in range(APP_JS.index("{", start), len(APP_JS)):
        if APP_JS[i] == "{":
            depth += 1
        elif APP_JS[i] == "}":
            depth -= 1
            if depth == 0:
                return APP_JS[start:i + 1]
    raise AssertionError(f"{name} not closed")


def test_open_editor_resets_clips_before_loading_project():
    body = _function_body("openTimelineEditor")
    reset = body.index("TL_STATE.clips = [];")
    assert reset < body.index("const saved = proj.editor_project")
    assert reset < body.index("if (!TL_STATE.clips.length && proj.clips")
    assert body.index("TL_STATE.isDirty = false;") < body.index("TL_STATE.projectId = projectId;")


def test_open_editor_flushes_previous_project_save_first():
    body = _function_body("openTimelineEditor")
    assert body.index("await ccFlushPendingSave();") < body.index("await api(`/api/projects/${projectId}`)")


def test_dragging_clip_body_never_moves_source_range():
    assert not re.search(r'type:\s*"move"', APP_JS)
    assert 'type === "move"' not in APP_JS


def test_status_summary_counts_clip_time_not_padded_timeline():
    body = _function_body("ccStatusSummary")
    assert "timelineDuration" not in body
    assert 'count === 1 ? "" : "s"' in body
