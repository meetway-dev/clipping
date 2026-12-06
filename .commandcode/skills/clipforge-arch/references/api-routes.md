# API Routes — ClipForge (authoritative, parsed from app.py)

`app.py` = 3955 lines, 73 route decorators. Base `http://127.0.0.1:8000`. CORS `*`.
Ignore `docs/api-routes.md` — it documents several routes that no longer exist.

## Static / SPA
| Route | Notes |
|---|---|
| `GET /`, `/app`, `/app/{rest:path}` | Serve `web/templates/index.html`, no-cache headers |
| `GET /brand/{name}` | `web/static/brand/*` |
| `GET /assets/{name}` | `web/static/*` (top level only) |
| `GET /media/{name}` | Flat lookup in `OUTPUTS_DIR`, `TEMP_DIR`, `UPLOADS_DIR`; rejects `/` and `\` |
| `GET /media/{jid}/{name:path}` | Recursive lookup in `OUTPUTS_DIR`; for images, generates a TikTok thumbnail on demand if missing |

## Status / sync
- `GET /api/status` → user, ai (via `get_ai_config()`), styles, layouts, speech, no_ffmpeg
- `GET /api/sync` → `{v, jobs[], creators[], accounts[], ai}` — normalizes `JOBS` + every
  project from `HistoryManager.get_all_projects()` into one job list. Frontend polls this.
- `GET /api/overview` → aggregate clip counts for the home dashboard
- `GET /api/system/status` → ffmpeg path, cuda_available, gpu_name, ollama_alive,
  ai_processing_mode, ai_model_assignments, ai_hardware, whisper_model
- `GET /api/outputs` → flat clip list with `project_title`/`project_id` merged in

## Source ingestion
- `POST /api/custom-sources/fetch` (202) — multipart: `file` **or** `youtube_url`, plus
  `source_title`, `thumbnail_url`, `studio_settings` (JSON string). Returns `{job_id}`.
  Worker = `_run_source_fetch_job` → saves project with zero clips + optional editor settings.
- `GET /api/source-fetch-jobs/{job_id}` → `{status, progress, stage, detail, error, result}`
- `GET /api/preview?url=` → YouTube title/uploader/duration/thumb
- `POST /api/youtube/info` body `{url}` → full yt-dlp info
- `POST /api/preview/upload_draft` (multipart `file`) → dimension/duration probe

## Preview rendering (no persistence)
- `GET /api/preview/layout_frame` — query: `source, time_sec=5.0, layout=speaker_focus,
  top_padding=0, bottom_padding=0, canvas_bg=solid_black, banner_text, show_banner=true,
  subtitle_style=hormozi, caption_text, show_caption=true, caption_font_size,
  caption_bottom_margin, headline_top_margin, top_caption_style=editorial_glass`
  → JPEG bytes. Renders one frame with crop filter + burned ASS in `TEMP_DIR`.
- `GET /api/preview/layout_info` — query: `source, time_sec, layout, top_padding,
  bottom_padding` → canvas/crop/FOV telemetry + detected faces

## Clipping pipeline
- `POST /api/clips/create` (multipart form) — the main entry. Fields: `file`, `youtube_url`,
  `custom_headline`, `language=en`, `subtitle_style=hormozi`, `clip_mode=highlights`,
  `layout_mode=speaker_focus`, `canvas_top_space=450`, `canvas_bg=solid_black`,
  `max_clips=5`, `min_clip_seconds=25.0`, `max_clip_seconds=65.0`, `face_tracking=true`,
  `show_headline_banner=true`, `enable_tightcut=false`, `enable_auto_emojis=true`,
  `progress_bar_color=#00E5FF`, `bgm_track=none`, `bgm_volume=0.12`, `color_preset=none`,
  `watermark_text`, `watermark_position=top_right`, `enable_voice_clarifier=true`,
  `pitch_preset=none`, `custom_pitch`, `custom_tempo`, `enable_hook_zoom=true`,
  `top_padding=0`, `bottom_padding=0`, `pad_top`, `pad_bottom`, `caption_font_size`,
  `caption_bottom_margin`, `headline_top_margin`, `top_caption_style=editorial_glass`,
  `ai_processing_mode`. Returns `{job_id, status:"started"}`. Worker = `run_pipeline_task`.
- `GET /api/jobs/{job_id}` → full job dict from `JOBS` (404 if gone after restart)
- `POST /api/jobs/{jid}/clips/{cid}/render` — re-render one clip. Body: `start, end, hook,
  style, layout, top_space, canvas_bg, top_padding, bottom_padding, color_preset,
  watermark, watermark_pos, voice_clarifier, pitch_preset, custom_pitch, custom_tempo,
  top_caption_style, words[]`. Updates the DB row via `HistoryManager.update_clip`.
- `POST /api/clips/trim` — `TrimClipRequest` (pydantic), ±1s/±2s nudge re-encode
- `POST /api/clips/reburn` — body `{clip_id, words[]}`; re-burns subtitles only
- `POST /api/clips/custom-extract/start` (202) — `{project_id, ...}` → `{job_id}`, worker
  `_run_custom_extract_job`
- `POST /api/clips/custom-extract` — synchronous version; snaps to transcript sentence
  boundaries, re-transcribes the segment with `transcribe_segment`

## Projects / history
- `GET /api/projects` → `{projects: [...]}` newest first
- `GET /api/projects/{id}` → full project (clips, transcript_segments, podcast_summary,
  editor_project)
- `GET /api/projects/{id}/source-video` → source MP4, byte-range streaming
- `POST /api/projects/{id}/editor-state` → body `{editor_project | project, title}`; runs
  `normalize_editor_project()` then `save_editor_project()`
- `POST /api/projects/{id}/apply-timeline-edits/start` (202) → `{job_id}`; 409 if a render is
  already running for that project. Worker `_run_editor_render_job`.
- `POST /api/projects/{id}/apply-timeline-edits` — synchronous render of all clips; body may
  carry `editor_project`, `clips[]`, `export_mode` (`individual`|`sequence`),
  `persist_clips`, `_progress_job_id`. Sequence mode requires contiguous `timelineStartSec`.
- `GET /api/render-jobs/{job_id}` **and** `/api/editor-render-jobs/{job_id}` (same handler)
- `DELETE /api/projects/{id}`, `DELETE /api/clips/{id}`, `DELETE /api/jobs/{jid}`,
  `DELETE /api/jobs/{jid}/clips/{cid}`, `POST /api/bulk/delete` (`{videos[], clips[]}`)

## Downloads
- `GET /api/clips/{clip_id}/download-zip` — single clip package
- `GET /api/clips.zip?ids=` — comma-separated `projectId.clipId` or bare clip ids
- `GET /api/projects/{id}/download-zip`, `GET /api/jobs/{job_id}/download-zip`
- `GET /api/projects/{id}/download-docs?format=docx|txt|md`
- `GET /api/jobs/{job_id}/download-docs?format=`

ZIP layout (`package_clips_into_zip`): one folder per clip `NN_Topic_Name/` containing
`Topic_Name.mp4`, `Topic_Name.jpg`, `Topic_Name_thumb_1_editorial.jpg`,
`Topic_Name_thumb_2_key_points.jpg`, `Topic_Name_docs.docx`, `Topic_Name_docs.txt`, plus
`session_clips_info.{docx,txt,md}` at the root.

## AI engine
- `GET /api/ai` — ready, ollama_ready, free_api_working, provider, models, model_details,
  model_assignments, processing_mode, routing_mode, decision, cloud_providers,
  provider_catalog, base_url, connected, error, hardware, running_models, missing_assignments
- `POST /api/ai/models` — force rediscovery
- `POST /api/ai/save` — body = settings patch (`base_url`, `processing_mode`, `routing_mode`,
  `model_assignments`, `cloud_providers`, `gemini_api_key`)
- `POST /api/ai/provider/models` `{provider, api_key}`; `POST /api/ai/provider/test`
  `{provider, api_key, model}`; `POST /api/ai/test` `{role, model, provider}`
- `POST /api/ai/chat` `{messages[] | prompt, system_prompt, youtube_url, provider}` —
  attaches YouTube context when `youtube_url` given
- `POST /api/ai/youtube-research` `{youtube_url, query, archetype, min_duration, max_duration, top_k}`
- `POST /api/ai/research-clips` `{project_id | source, query, archetype, min_duration,
  max_duration, top_k}` — falls back through project → JOBS → transcript cache → latest project
- `POST /api/ai/generate-hooks` `{transcript, topic, hook, clip_id, project_id, video_context}`
- `POST /api/ai/translate` `{transcript | clip_id, target_lang}`
- `POST /api/ai/b-roll` `{transcript}`
- `POST /api/ai/edit-copilot` `{clip_id, instruction, current_state}` → `OllamaManager.ai_edit_copilot`
- `POST /api/ai/social-kit` `{clip_id | transcript, title, hook}`
- `POST /api/ai/ollama-generate`, `GET /api/ai/ollama-status`
- `POST /api/podcast/summarize` `{project_id | ...}`

## Thumbnails / covers
- `POST /api/clips/{clip_id}/thumbnail/generate-hooks`
- `POST /api/clips/{clip_id}/thumbnail/regenerate`
- `POST /api/clips/{clip_id}/set-cover` `{cover}` → sets `cover` column, returns cache-busted URL

## Google Drive
- `GET /api/gdrive/status`
- `POST /api/gdrive/configure` `{client_id, client_secret, redirect_uri, folder_name}` →
  returns `auth_url` when credentials are present
- `GET /api/gdrive/auth-url?redirect_uri=`
- `GET /api/gdrive/callback?code=&error=` → HTML success/failure pages; posts
  `window.postMessage("gdrive_connected")` to the opener
- `POST /api/gdrive/upload` `{clip_ids[] | clip_id | cid | project_id | jid}`
- `POST /api/gdrive/disconnect`

## Misc
- `GET /api/bgm/tracks` → `BGMManager.get_tracks()`
- `GET /api/video/{filename}` → `OUTPUTS_DIR` file with streaming

## In-memory job store
```python
JOBS: Dict[str, Dict]                  # auto pipeline runs
EDITOR_RENDER_JOBS: Dict[str, Dict]    # + EDITOR_RENDER_JOBS_LOCK
SOURCE_FETCH_JOBS: Dict[str, Dict]     # + SOURCE_FETCH_JOBS_LOCK
```
Helpers: `_set_source_fetch_job(job_id, **updates)`,
`_set_editor_render_progress(job_id, progress, stage, detail)` (monotonic — never decreases),
`_public_editor_render_job(job)`.

## Route → codegen cheat sheet
| Need | Call |
|---|---|
| Frame preview | `SmartFaceTracker.build_layout_filter` + `SubtitleGenerator.create_ass_file` + ffmpeg 1 frame |
| Full clip render | `VideoRenderer.render_clip(...)` |
| Burnt captions only | `SubtitleGenerator.create_ass_file(...)` |
| Covers | `TikTokThumbnailDesigner.create_tiktok_thumbnail(...)` (twice: `thumb_1`, `thumb_2`) |
| Docs | `create_clip_docs_files(clip, output_dir, base_name)` |
| Persist | `HistoryManager.update_clip` / `replace_project_clips` / `save_project_with_clips` |
| AI text | `MultiModelAIEngine.get_instance().generate_text / generate_json` |
