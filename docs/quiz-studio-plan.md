# Quiz Studio: implementation plan

## What the repo already has (checked)

| Need | What exists | Decision |
|---|---|---|
| Frontend | Vanilla JS SPA, `ROUTES` + `go()` + `draw*()`, one `[data-act]` listener, `<dialog>`s | New `quiz` view in the same pattern. No React, no build step. |
| Renderer | FFmpeg (`FFMPEG_PATH`, NVENC/CPU in `renderer.py`), Pillow, numpy, fonts in `assets/fonts` (Anton, Archivo Black, Poppins) | **No Node and no Remotion.** Adding them would mean a second runtime. Instead: a Python frame compositor (Pillow + numpy) that draws frame `n` at `t = n / fps` and pipes raw frames into one FFmpeg encode. Deterministic, frame-driven, no timers. |
| Local LLM | `MultiModelAIEngine.generate_json()` (Ollama, `allow_cloud` flag) | Called with `allow_cloud=False`, only for quiz blocks the deterministic parser cannot read. |
| TTS | `pyttsx3` installed, Windows SAPI voices (David, Zira) | Optional narration to WAV. If it fails, render without voice. |
| Music / SFX | `BGMManager` (5 tracks, numpy-synthesized) | Reuse tracks. Tick / reveal / whoosh SFX synthesized the same way. |
| Long jobs | `EDITOR_RENDER_JOBS` + lock + daemon thread + `_set_*` + GET status | `QUIZ_JOBS` copies that pattern and adds a cancel flag. |
| Persistence | SQLite via `HistoryManager` classmethods, additive schema | New `quiz_projects` table (`CREATE TABLE IF NOT EXISTS`), nothing existing changes. |
| Paths | `core/config.py` | Add `QUIZ_DIR = STORAGE_DIR / "quiz"`. Output goes to `OUTPUTS_DIR/Quiz/`. |

## Phase 0: sidebar and UI cleanup (before any quiz code)

Sidebar today mixes Home, All videos, AI Chat, Creators in one flat list. New grouping:

- **Clipping**: Home, All videos, Creators (list + New creator)
- **Studios**: Quiz Studio
- **Assistant**: AI Chat
- Footer unchanged (AI status card, Settings)

Also: each view owns its topbar actions (Drive pill and "Create clips" only on clipping views), the clipping hero only on Home, consistent section headers and spacing from `:root` tokens. No feature changes.

## Architecture

```
core/quiz/
  parser.py      deterministic parser + LLM fallback per block + validate()
  timeline.py    build_timeline(quiz, settings) -> scenes with exact start/end (pure, tested)
  templates.py   6 templates, each its own layout/background/countdown/reveal draw functions
  composer.py    QuizComposer.render_frame(t) -> RGB frame (used by preview AND export)
  audio.py       TTS (pyttsx3), SFX synthesis, ffmpeg mix graph
  render.py      run_quiz_render(job): frames -> ffmpeg stdin, audio mux, cancel, cleanup
```

Frame time is the only clock: countdown number = `ceil(countdown_end - t)`, ring fill = `(t - start) / duration`. Tests assert this at 24, 30 and 60 fps.

Scenes per question: entrance -> options -> countdown -> reveal -> explanation (skipped if empty) -> transition. Plus intro and outro (no fake score). Narration lengthens a scene to fit the audio, never cuts it.

Performance: static layers (background base, wrapped text, cards) are drawn once per question and cached; each frame only composites the moving parts. One FFmpeg process, no per-question videos, temp audio removed after success.

## Parser

1. Deterministic pass: splits on `QUESTION n` / `Q1.` / `1)` patterns, reads `A. / A) / (A)` options, `CORRECT ANSWER: B` / `Answer: Mars` / `Ans - c`, `EXPLANATION:`, `DIFFICULTY:`. Handles most real quizzes with zero LLM calls.
2. Blocks it cannot read go to the local LLM one small batch at a time, with a strict JSON schema, quiz text wrapped as data, max 2 retries.
3. `validate()` in code: answer must match an option, 2-6 options, duplicates flagged, missing answer = `needs_review` (never invented). Nothing is dropped silently.

## API (all in `app.py`)

```
POST   /api/quiz/parse                 {text} -> job (deterministic part returns instantly)
GET    /api/quiz/projects              list
POST   /api/quiz/projects              create / save
GET    /api/quiz/projects/{id}         load
DELETE /api/quiz/projects/{id}
POST   /api/quiz/projects/{id}/assets  image / logo upload
GET    /api/quiz/projects/{id}/frame?t=&w=   PNG from QuizComposer (preview scrubbing)
GET    /api/quiz/projects/{id}/timeline      scene list for the scrubber
POST   /api/quiz/projects/{id}/render  {preview: bool} -> job_id
GET    /api/quiz/jobs/{job_id}         status, progress, question i of n, ETA
POST   /api/quiz/jobs/{job_id}/cancel
GET    /api/quiz/templates             list + generated thumbnails
GET    /api/quiz/voices                SAPI voices
```

## UI (Quiz Studio view)

Left: project list. Center steps: **1 Input** (editor, paste, clear, import .txt, Parse) -> **2 Review** (stats bar, editable cards, drag reorder, add / duplicate / delete, warnings, Confirm) -> **3 Design** (template gallery, format, resolution, fps, timing, voice, music, SFX, logo, intro/outro text) -> **4 Preview** (frame scrubber with scene markers, prev/next question, jump to reveal, plus a fast 480p preview render played in `<video>` for true play/pause) -> **5 Export** (progress from real frame count, cancel, result player, open folder, export again, settings summary).

Preview and export use the same `QuizComposer`, so they cannot drift.

## Phases and tests

| Phase | Deliverable | Tests |
|---|---|---|
| 0 | Sidebar regroup, UI alignment | existing suite |
| 1 | `quiz_projects` table, save/load routes, `QUIZ_DIR` | `test_quiz_projects.py` |
| 2 | Quiz Studio view, Input step | manual in browser |
| 3 | Parser + validation + LLM fallback | `test_quiz_parser.py`: 3/4 options, answer formats, missing/invalid answer, long text, multilingual, 300 questions, duplicates |
| 4 | Review editor | browser check |
| 5 | Timeline + templates + composer | `test_quiz_timeline.py`: timer at 24/30/60 fps, reveal time, transitions, explanation skip |
| 6 | Audio: TTS, SFX, music mix | `test_quiz_audio.py`: narration offsets match scene starts |
| 7 | Preview (frames + proxy render) | browser check |
| 8 | Export job, cancel, failure recovery | `test_quiz_render.py`: real short render (2 questions, 360p), ffprobe checks H.264/AAC/duration, cancel leaves no file and keeps quiz data |
| 9 | Polish, regression run of full suite | `python -m pytest tests -q` |

## Limits to know

- Fonts in `assets/fonts` are Latin. Non-Latin quizzes (Arabic, Hindi, CJK) fall back to Windows system fonts (Segoe UI, Nirmala UI, Microsoft YaHei). Right-to-left shaping in Pillow needs `raqm`, which may not be present; that would be reported, not faked.
- SAPI voices are English unless the user installs more Windows voices.
- Python frame rendering is slower than GPU motion graphics: expect roughly 1-3x real time at 1080p. 4K is offered only if a test render proves it practical.
