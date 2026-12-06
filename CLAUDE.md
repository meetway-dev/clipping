# Hookline Studio (formerly ClipForge)

Local-first video clipper. Python 3.13 on Windows: FastAPI (`app.py`) + `core/*` modules + vanilla JS SPA (`web/`, no build step) + SQLite + FFmpeg / faster-whisper / OpenCV / Ollama / Gemini. No Node, no ORM, no TypeScript.

## Context: read once, don't explore
- Architecture map: `.commandcode/skills/clipforge-arch/SKILL.md` (details in its `references/`). Read it instead of scanning code. Trust `app.py` over `docs/` (routes there are stale).
- UI tokens: `.commandcode/design/design-system.md`. User taste: `.commandcode/taste/`.
- Huge files, never read whole: `app.py`, `web/static/js/app.js`, `web/static/css/style.css`, `core/thumbnail_designer.py`. Grep first, then Read with offset/limit. A hook blocks full reads of files over 60 KB.
- Off-limits (denied in settings): `storage/`, `outputs/`, `scratch/`, `*.db`, caches, media.
- The Grep tool works here; the skill's "use Select-String" note applies to other agents only.
- Don't re-read a file already read this session unless it changed.

## Conventions
- Paths only from `core/config.py`. Framing only via `SmartFaceTracker.build_layout_filter`.
- Clips are written in two places: `pipeline.process_video` and `apply_timeline_edits` / `extract_custom_clip` in `app.py`. Change one, check the other.
- Long jobs: job dict under its lock, daemon thread, `_set_*` helpers, GET status route.
- AI calls only through `MultiModelAIEngine` / `OllamaManager`, never raw HTTP.
- Routes report errors with `HTTPException`. Core modules degrade gracefully (LLM, then heuristic fallback).
- Frontend: one delegated `[data-act]` listener; CSS tokens from `:root`, no raw hex; bump both `?v=` in `index.html` when shipping UI.
- No code comments except existing section banners. Match surrounding style.

## Database
SQLite `storage/clipforge_v2.db` via `HistoryManager` classmethods. Schema changes are additive only: append `ALTER TABLE ... ADD COLUMN` to `alter_sql` in `init_db()`. Never drop or rename columns, and never touch DB contents.

## Security
- Never read or print `storage/*.json`, `.env*`, or tokens. Never log keys.
- Don't weaken Google OAuth, API-key handling, or input validation in routes.

## Testing
- Run only the related file: `python -m pytest tests/test_<area>.py -q`. Run the full suite (`python -m pytest tests -q`) only for cross-cutting changes or before a commit.
- Don't re-run unchanged passing tests. Don't run `test_pipeline.py` or real renders unless asked.

## Scope and output
- Edit only the files the task needs: no drive-by refactors, renames, reformatting, or dependency changes.
- Replies: what changed, where, and the test result. No restating the task, no long explanations.
- Prefer one targeted command over exploratory ones. No recursive listings of the repo.
- Workflows: `/fix`, `/feature`, `/ui`, `/api`, `/db`.

## Model and effort
- Haiku: copy tweaks, renames, one-line fixes, lookups.
- Sonnet: default for routine features and bugs.
- Opus: cross-module design, hard FFmpeg/render/face-tracking bugs, or after Sonnet fails.
- Keep effort low or default; raise it only for genuinely hard problems. `/compact` between related tasks, `/clear` between unrelated ones.
