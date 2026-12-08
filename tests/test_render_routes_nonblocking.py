import inspect

import pytest

import app as app_module


@pytest.mark.parametrize("name", [
    "remake_clip",
    "apply_timeline_edits",
    "trim_clip",
    "reburn_clip_subtitles",
    "extract_custom_clip",
])
def test_render_routes_run_in_threadpool(name):
    assert not inspect.iscoroutinefunction(getattr(app_module, name))
