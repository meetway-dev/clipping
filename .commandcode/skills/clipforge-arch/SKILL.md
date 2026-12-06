---
name: clipforge-arch
description: Architecture map for the ClipForge AI Studio clipping app (FastAPI + vanilla JS). Use when adding or changing features, tracing a pipeline stage, touching an API route, editing the composer/timeline editor UI, or debugging transcription, viral detection, face tracking, subtitles, rendering, thumbnails, social kits, docs, Google Drive, or the AI engine. Load this before exploring the codebase.
---

# ClipForge AI Studio — Architecture Map

Local-first podcast/video clipper. Turns 16:9 long video into 1080×1920 9:16 clips with
face-tracked reframing, karaoke ASS subtitles, AI topic banners, TikTok thumbnails, social
kits, and docx/txt/md docs. Everything runs on the user's Windows machine.

**Stack:** FastAPI + uvicorn (`app.py`, 3956 lines, 72 routes) · vanilla JS SPA
(`web/static/js/app.js`, 7822 lines) · single HTML shell · SQLite · FFmpeg · faster-whisper ·
OpenCV YuNet · Ollama + Gemini.

Read this file first. Then pull only what you need:
- `references/api-routes.md` — every route with its request params
- `references/data-model.md` — SQLite schema, clip dict shape, editor project v2 schema
- `references/pipeline.md` — stage-by-stage detail + exact function signatures

## Ground rules

1. **Never re-read the whole codebase.** `app.py` and `app.js` are 165 KB / 381 KB. Grep with the
   `powershell` tool (`Select-String`) — the `grep` tool has been unreliable on this repo.
2. **`core/config.py` owns all paths.** `BASE_DIR`, `STORAGE_DIR`, `UPLOADS_DIR`,
   `OUTPUTS_DIR`, `TEMP_DIR`, `FFMPEG_PATH`, `DEFAULT_CONFIG`. Never hardcode paths.
3. **One canonical layout engine.** All framing goes through
   `SmartFaceTracker.build_layout_filter(...)` → `(crop_filter, actual_layout)`. The returned
   `crop_filter` is an FFmpeg filter string (sometimes a `filter_complex` ending in `[outv]`).
   Detect that: `if "[outv]" in crop_filter`.
4. **Progress jobs are in-memory.** `JOBS`, `EDITOR_RENDER_JOBS`, `SOURCE_FETCH_JOBS` are
   module-level dicts in `app.py` behind locks. They vanish on restart; SQLite is the truth.
5. **Two write paths for clips.** `ClipForgePipeline.process_video()` (auto pipeline) and
   `apply_timeline_edits()` / `extract_custom_clip()` in `app.py` (manual editing). They
   duplicate a lot of logic — change one, check the other. Both persist via `HistoryManager`.
6. **No comments in code.** Match existing style; the repo is comment-free except section
   banners (`/* ==== Section */` in JS/CSS).

## Request flow

```
Browser (app.js single event-delegation listener on [data-act])
  └─ api("/api/...")  ──►  FastAPI route in app.py
                              └─ core/* modules
                                   └─ FFmpeg / faster-whisper / OpenCV / Ollama / Gemini
                              └─ HistoryManager (SQLite clipforge_v2.db)
                                   └─ storage/outputs/<Topic>/{video, _thumb_1, _thumb_2, _docs}
```

`/api/sync` is the single polling endpoint. `loop()` in app.js polls it at 1000 ms while jobs
are running, 3000 ms idle, 10000 ms when the tab is hidden, then calls `render()`.

## Module map (core/, 21 files)

| Module | Lines | Owns |
|---|---|---|
| `config.py` | 57 | All paths, `FFMPEG_PATH` discovery, `DEFAULT_CONFIG` |
| `pipeline.py` | 718 | `ClipForgePipeline.process_video()` orchestrator + `sanitize_topic_filename()` |
| `transcriber.py` | 301 | `AudioTranscriber`: FFmpeg → 16 kHz WAV → faster-whisper, word timestamps |
| `sentence_aligner.py` | 133 | `SemanticSentenceAligner.reconstruct_sentences()` — words → sentences + narrative roles |
| `viral_detector.py` | 1306 | Clip selection, topic headlines, social kits, virality timeline, summary, research |
| `face_tracker.py` | 940 | YuNet detection, EMA crop trajectories, all layout filters |
| `subtitles.py` | 813 | ASS generation: `STYLES`, `TOP_CAPTION_STYLES`, karaoke tags |
| `renderer.py` | 324 | `render_clip()`, `generate_thumbnail()`, NVENC/CPU, audio filter chain |
| `audio_enhancer.py` | 161 | `COLOR_PRESETS`, `PITCH_PRESETS`, voice-clarifier + watermark filters |
| `bgm_manager.py` | 180 | 5 BGM tracks, synthesized on first use (numpy) |
| `tight_cut.py` | 185 | Dead-air removal, subtitle timestamp shifting |
| `thumbnail_designer.py` | 2839 | `TikTokThumbnailDesigner`: AI copy + ~15 Pillow compositions |
| `docs_generator.py` | 482 | Hand-rolled OOXML `.docx` via `zipfile` (no python-docx) + `.txt`/`.md` |
| `clip_brief_agent.py` | 105 | Per-clip explanation brief |
| `history_manager.py` | 664 | SQLite CRUD (all classmethods) |
| `editor_project.py` | 129 | `normalize_editor_project()` — the v2 timeline schema validator |
| `ai_engine.py` | 1377 | `MultiModelAIEngine` singleton: routing, model load, JSON parsing |
| `ollama_manager.py` | 890 | `OllamaManager` facade: summaries, hooks, social kits, translate, b-roll |
| `cloud_providers.py` | 622 | `CloudProviderRegistry`: Gemini + Groq/OpenRouter slots |
| `gdrive_manager.py` | 370 | Google OAuth + Drive upload |
| `youtube_downloader.py` | 315 | `yt-dlp` metadata, research context, download |

Dependency direction: `app.py` → `pipeline.py` → leaf modules. Leaf modules never import `app`.
`viral_detector` and `thumbnail_designer` import `ai_engine`; `viral_detector` also lazily
imports `core.ollama_manager` inside functions (avoids a cycle).

## The pipeline (what `process_video` does)

1. **Transcribe** — `AudioTranscriber.transcribe()` → `{segments, words, duration, language}`.
2. **Select clips** — `ViralDetector.find_viral_clips(segments, min_seconds, max_seconds,
   top_k, clip_mode)`; `clip_mode` is `highlights` or `parting`. Tries LLM first, falls back
   to heuristic sentence scoring. Then a retry + backfill pass guarantees `max_clips`.
3. **Name + dedupe** — `sanitize_topic_filename()` per topic; duplicate topics get
   `_part_N`; filenames deduped against `OUTPUTS_DIR`.
4. **Summarize** — `generate_podcast_summary()` → `video_context_summary` string that feeds
   caption and doc generation.
5. **Per clip** — filter words → optional TightCut → layout filter → pick 95+ top caption →
   `create_ass_file()` → `render_clip()` → 2 thumbnails → social kit → docs → append.
6. **Finalize** — `generate_virality_timeline()`, round transcript segments, return dict.

Return shape: `{source_video, duration, language, ai_processing_mode, total_clips, clips[],
virality_timeline, podcast_summary, transcript_segments, transcript_summary}`.

## Key catalogs (know these before changing UI copy)

- **Subtitle styles** (`subtitles.py STYLES`, 14): `hormozi`, `beast`, `cyber`, `clean`,
  `real_estate`, `viral_3d`, `gradient`, `slide_up`, `apple`, `pop`, `highlighter`, `shine`,
  `flicker`, `premium_stack`. Aliases (`STYLE_ALIASES`): `hype`→`beast`, `mrbeast`→`beast`.
  Frontend ids differ — `app.js CAPTION_STYLE_OPTIONS` uses `hype` (not `beast`) and its own
  `normalizeCaptionStyleId()` maps `beast`/`mrbeast`→`hype` for the *preview* only. The value
  sent to the API must be a real `STYLES` key or an alias; unknown keys silently fall back to
  `hormozi`.
- **Power words** (`POWER_CATEGORIES`, 5): `money`, `fire`, `growth`, `warning`, `brain` —
  these colour individual words inside captions.
- **Top caption styles** (`TOP_CAPTION_STYLES`): `editorial_glass` (default), `neon_cinema`,
  `clean_light`, `bold_impact`.
- **Layout modes** (`face_tracker.build_layout_filter`): `fit_canvas`/`fit`/`letterbox`,
  `face_center`/`face_focus`, `blur`/`blurred_fill`, `center_crop`/`crop`,
  `split_screen`/`split`, and `speaker_focus` (default = trajectory tracking).
- **Color presets**: `none`, `cinematic_pop`, `moody_studio`, `clean_crisp`, `warm_golden`.
- **Pitch presets**: `none`, `shield_subtle_up`, `shield_subtle_down`, `stealth_cloak`,
  `deep_radio`.
- **BGM tracks**: `none`, `chill_lofi`, `podcast_ambient`, `deep_mystery`, `viral_energy`.
- **Thumbnail styles** (dispatch at `create_tiktok_thumbnail` ~L1280): three compositions —
  `editorial_premium` (aka `editorial_dark`, `classic_editorial`) = thumb_1,
  `takeaway_card` = thumb_2, `viral_split` (aka `evidence_split`, `split_hook`).
  Modifiers layered on top: `red_alert`, `question_pill`, `translucent_card`, `curiosity`.
- **AI modes**: `PROCESSING_MODES = {fast, balanced, maximum_quality}`,
  `ROUTING_MODES = {auto, cloud_only, offline_only}`.

## Frontend map (app.js)

Single-file SPA, no framework, no build step. Everything is string templates + `put(el, html)`
(a WeakMap-cached `innerHTML` setter).

- **State:** `S` (global app state: view, jobs, creators, status.ai, gdrive, sel),
  `DRAFT` (composer input), `TL_STATE` (timeline editor), `D` (dialog ids).
- **Routing:** `ROUTES` + `pathFor()` / `routeFromPath()`; views are `overview`, `library`,
  `chat`, `settings` (+ tabs `ai|gdrive|apps|speech|storage`), `c:<creatorId>`. `go()` swaps
  `#view` innerHTML and re-renders.
- **Rendering:** `render()` → `drawShell()` + `drawJobs()` / `drawOverview()` / `drawCreator()`
  + `drawSelBar()`. Composer is `drawAdd()`. Dialogs render into `<dialog>` elements declared
  in `index.html`.
- **Events:** ONE delegated `click` listener matching `[data-act]` (~line 5535) plus delegated
  `input` / `change` / `keydown` listeners. To add a UI action, add a `data-act="..."` branch
  there — do not attach per-element listeners in templates.
- **Timeline editor:** `openTimelineEditor(projectId)` (~4084) builds the CapCut-style studio;
  `buildEditorProject()` serializes `TL_STATE` to the v2 schema; `applyCapCutEdits()` posts to
  `/api/projects/{id}/apply-timeline-edits/start` and polls `/api/render-jobs/{job_id}`.
- **Caption preview** (`updateCaptionPreviewWords`, ~1791) is client-side only; it mirrors the
  real ASS output but does not render video.
- CSS: `web/static/css/style.css` (9353 lines) is organised by banner comments — search the
  `/* ==== ... */` heading to find a section. Design tokens live in `:root` (warm dark frame
  `#18120E` + white canvas, brand orange `#FF8B33`).
- Cache-busting: `index.html` pins `style.css?v=4.50` and `app.js?v=4.50` — bump both when
  shipping UI changes.

## Where to add things (recipes)

**New REST endpoint** → add a route in `app.py` near related routes; reuse
`HistoryManager` for persistence; if long-running, follow the pattern:
create job dict under the right lock → `threading.Thread(..., daemon=True).start()` →
`_set_*_progress()` helpers → expose GET status route.

**New clipping option (toggle/slider)** → 5 touch points:
1. `app.js` composer template (`drawAdd`) + `DRAFT`/read-back in the submit handler
2. `POST /api/clips/create` `Form(...)` param + `options` dict in `app.py`
3. `run_pipeline_task` pass-through → `pipeline.process_video(**kwarg)`
4. `core/pipeline.py` `process_video()` param + use it
5. Also `apply_timeline_edits()` + `extract_custom_clip()` if the editor should honour it

**New subtitle style** → add entry to `subtitles.py STYLES` (fontname, colors, outline,
border_style, margins) **and** to `app.js CAPTION_STYLE_OPTIONS` so it appears as a tile.

**New thumbnail composition** → add a `_render_*` method in `TikTokThumbnailDesigner` and
wire it into the `style` dispatch inside `create_tiktok_thumbnail` (~L1280).

**New AI task** → use `MultiModelAIEngine.get_instance().generate_text/generate_json(...)`
for raw calls, or add a method to `OllamaManager` (which wraps the engine and tracks
`last_generation`). Never call Ollama/Gemini over HTTP directly.

**New DB column** → append an `ALTER TABLE ... ADD COLUMN` line to the `alter_sql` list in
`HistoryManager.init_db()` (it swallows errors, so it is idempotent), then read/write it in
`save_project_with_clips` / `update_clip` mapping, and rehydrate it in the `get_*` methods.

**New frontend view** → add to `ROUTES`, `pathFor()`, `routeFromPath()`, the `go()` branch that
sets `#view` innerHTML, and a `draw*()` called from `render()`.

## Gotchas that will bite you

- **`grep` tool returns no matches on this repo.** Use `powershell Select-String`.
- **`history_manager.py` bug:** in `get_all_projects()` the `editor_json` parsing block
  (L227–234) is accidentally nested inside the `else:` of the `transcript_json` check. Any
  project with a saved transcript never gets `editor_project` rehydrated there. `get_project_by_id()`
  is correct. Fix the indentation if you rely on it in list views.
- **`requirements.txt` is incomplete.** `yake`, `Pillow`, `yt-dlp` are imported but not listed
  (they are installed in the environment). Add them if you touch dependency setup.
- **Padding math is duplicated 5×.** The `top_pct/bottom_pct > 0.80 → scale down` clamp appears
  in `pipeline.py`, `apply_timeline_edits`, `extract_custom_clip`, `rebuild` route, and
  `/api/preview/layout_frame`. Keep them in sync.
- **`_resolve_video_source()`** in `app.py` is the single path resolver (path → project id →
  filename → glob by 8-char id prefix → newest upload fallback). Use it, don't re-implement.
- **Two DB files look live** (`clipforge.db`, `history.db`) but only `clipforge_v2.db` is used
  by `HistoryManager.DB_PATH`. The others are stale.
- **`.gitignore` excludes `storage/*`** except `storage/assets/` and `storage/models/`.
  Outputs and DBs are untracked — never assume they exist in a fresh clone.
- **ASS paths need escaping:** `Path.resolve().as_posix().replace(":", r"\:")` before use in an
  FFmpeg filter string.
- **Job dicts mutated under lock** — use the `_set_*_job` / `_set_editor_render_progress`
  helpers rather than assigning directly.
- **Version is `1.1.0`** in `app.py` and `core/__init__.py`; `core/__init__.py` also contains
  the PyAV `metadata_errors` shim that `faster-whisper` needs.
- **`on_event("startup")` is deprecated** by FastAPI but still used; leave it unless migrating.

## Commands

```powershell
python app.py                # http://127.0.0.1:8000 (exits if 8000 is taken)
run.bat                      # same + opens browser
python -m pytest tests -q    # 128 tests, ~3 s to collect
python test_pipeline.py      # manual end-to-end module smoke test
```

Tests live in `tests/` (20 files) with no `conftest.py`. They import from `core.*` and load
`app` directly. Prefer adding a test per behaviour change; existing suites cover captions,
padding/layout, thumbnails, timeline editor, docs naming, AI routing, and gDrive.

## Current repo state (as of this skill's authoring)

Branch `main`, uncommitted work on: `docs/README.md`, `docs/api-routes.md`,
`docs/app-architecture.md`, `docs/cli-reference.md` (staged); `web/static/css/style.css`,
`web/static/js/app.js`, `web/templates/index.html` (modified). `docs/` is accurate for the
high-level pipeline but **stale on routes** — `docs/api-routes.md` documents routes like
`/api/editor/render` and `/api/history/*` that do not exist. Trust `app.py`, not the docs.
