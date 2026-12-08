---
name: api
description: FastAPI route workflow for ClipForge. Use when adding or changing an /api route in app.py.
---
- Check `.commandcode/skills/clipforge-arch/references/api-routes.md`, then Grep `app.py` for the nearest related route. Add the new one beside it.
- Reuse `HistoryManager`, `_resolve_video_source()` and existing helpers. Never duplicate path or project resolution.
- Validate inputs and use `HTTPException` with a clear `detail`. Never leak paths, keys or tokens in responses.
- Long work uses the job-dict + lock + daemon thread + `_set_*` helpers + GET status pattern.
- FastAPI serves its own OpenAPI docs (`/docs`); keep `Form`/`Query` params typed so they stay accurate.
- Test with the related `tests/test_*.py` file only.
