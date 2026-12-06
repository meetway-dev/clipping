# API Routes — Complete Reference (Part 1)

Base URL: `http://localhost:8000`

## SPA / Static Routes

| Method | Route | Description |
|--------|-------|-------------|
| `GET` | `/` | Serve SPA index.html |
| `GET` | `/app` | Serve SPA index.html |
| `GET` | `/app/{rest:path}` | Catch-all SPA route |
| `GET` | `/brand/{name}` | Serve brand asset (logo, favicon, demo media) |
| `GET` | `/assets/{name}` | Serve static asset (CSS, JS) |
| `GET` | `/media/{name}` | Serve flat media file |
| `GET` | `/media/{jid}/{name:path}` | Serve media inside topic subfolder |

## System & Status Routes

| Method | Route | Description |
|--------|-------|-------------|
| `GET` | `/api/status` | System status: AI config, styles, layouts, speech |
| `GET` | `/api/sync` | Sync all jobs, projects, clips, AI status |
| `GET` | `/api/preview` | Preview YouTube video info |
| `POST` | `/api/preview/upload_draft` | Upload draft video for layout preview |

## Source Fetch Routes

| Method | Route | Description |
|--------|-------|-------------|
| `POST` | `/api/custom-sources/fetch` | Fetch source (YouTube URL or file upload) |
| `GET` | `/api/source-fetch-jobs/{job_id}` | Get source fetch job status |

## Preview Routes

| Method | Route | Description |
|--------|-------|-------------|
| `GET` | `/api/preview/layout_frame` | Render a 9:16 preview frame |
| `GET` | `/api/preview/layout_info` | Get layout telemetry (crop, FOV, faces) |

## Clip Render Route

| Method | Route | Description |
|--------|-------|-------------|
| `POST` | `/api/jobs/{jid}/clips/{cid}/render` | Re-render a single clip with custom options |

# API Routes — Complete Reference (Part 2)

## AI Engine Routes

| Method | Route | Description |
|--------|-------|-------------|
| `GET` | `/api/ai/config` | Get AI engine config (models, routing, processing mode) |
| `POST` | `/api/ai/save` | Save AI settings |
| `POST` | `/api/ai/test` | Test AI connection (primary model) |
| `POST` | `/api/ai/chat` | AI chat endpoint |
| `POST` | `/api/clip-brief` | Generate clip brief (explanation + key points) |

### POST /api/ai/save — Body (JSON)

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `base_url` | string | `http://127.0.0.1:11434` | Ollama host URL |
| `processing_mode` | string | `maximum_quality` | `fast`, `balanced`, `maximum_quality` |
| `routing_mode` | string | `auto` | `auto`, `cloud_only`, `offline_only` |
| `model_assignments` | object | — | `{ primary, reviewer, fallback, embedding }` |
| `cloud_providers` | object | — | Cloud provider configs |
| `gemini_api_key` | string | — | Shorthand to set Gemini API key |

## Editor Routes

| Method | Route | Description |
|--------|-------|-------------|
| `POST` | `/api/editor/render` | Render timeline editor sequence |
| `GET` | `/api/editor/render-jobs/{job_id}` | Get editor render job status |
| `POST` | `/api/editor/custom-clip` | Extract a custom clip from timeline |

## History Routes

| Method | Route | Description |
|--------|-------|-------------|
| `GET` | `/api/history/projects` | List all projects with clips |
| `GET` | `/api/history/projects/{id}` | Get single project with clips |
| `GET` | `/api/history/clips/{id}` | Get single clip by ID |
| `GET` | `/api/history/clips/filename/{name}` | Get clip by filename |
| `PUT` | `/api/history/clips/{id}` | Update clip fields |
| `DELETE` | `/api/history/projects/{id}` | Delete project and files |
| `DELETE` | `/api/history/clips/{id}` | Delete single clip and files |
| `POST` | `/api/history/editor-project` | Save editor project JSON |
| `POST` | `/api/history/transcript` | Save transcript segments |
| `POST` | `/api/history/replace-clips` | Replace all clips for a project |

### PUT /api/history/clips/{id} — Allowed Fields

`filename`, `title`, `hook`, `top_caption`, `virality_score`, `duration`, `start_sec`, `end_sec`, `subtitle_style`, `layout_mode`, `social_kit`, `full_transcript`, `part_info`, `words_json`, `top_padding`, `bottom_padding`, `cover`, `covers_json`, `folder_name`

## Google Drive Routes

| Method | Route | Description |
|--------|-------|-------------|
| `POST` | `/api/gdrive/connect` | Connect Google Drive |
| `POST` | `/api/gdrive/disconnect` | Disconnect Google Drive |
| `POST` | `/api/gdrive/upload` | Upload clips to Google Drive |
| `GET` | `/api/gdrive/status` | Google Drive connection status |
| `POST` | `/api/gdrive/auth-url` | Get Google Drive OAuth URL |

## Media / Asset Routes

| Method | Route | Description |
|--------|-------|-------------|
| `GET` | `/api/bgm/tracks` | List background music tracks |
| `GET` | `/api/thumbnail/styles` | List thumbnail styles |
| `GET` | `/api/caption/styles` | List caption styles |

## Frontend (Client-Side) Routes

| Path | View | Description |
|------|------|-------------|
| `/` | overview | Home — system overview, clips activity |
| `/app/videos` | library | All videos/projects library |
| `/app/chat` | chat | AI chat with Gemini/Ollama |
| `/app/settings` | settings | AI engine settings (tab: ai) |
| `/app/settings/gdrive` | settings | Google Drive settings (tab: gdrive) |
| `/app/settings/apps` | settings | Connected apps (tab: apps) |
| `/app/settings/speech` | settings | Speech/transcription settings (tab: speech) |
| `/app/settings/storage` | settings | Storage settings (tab: storage) |
| `/app/creator/{id}` | creator | Creator studio view |

## Detailed: GET /api/preview/layout_frame — Query Parameters

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `source` | string | null | Video source path/ID |
| `time_sec` | float | 5.0 | Timestamp to preview |
| `layout` | string | `speaker_focus` | Camera layout mode |
| `top_padding` | float | 0.0 | Top padding % (0–45) |
| `bottom_padding` | float | 0.0 | Bottom padding % (0–45) |
| `canvas_bg` | string | `solid_black` | Canvas background |
| `banner_text` | string | null | Custom banner text |
| `show_banner` | bool | true | Show topic banner |
| `subtitle_style` | string | `hormozi` | Caption style |
| `caption_text` | string | null | Caption text |
| `show_caption` | bool | true | Show captions |
| `caption_font_size` | int | null | Override font size |
| `caption_bottom_margin` | int | null | Override bottom margin |
| `headline_top_margin` | int | null | Override headline top margin |
| `top_caption_style` | string | `editorial_glass` | Top caption style |

Returns: JPEG image

## Detailed: POST /api/jobs/{jid}/clips/{cid}/render — Body (JSON)

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `start` | float | 0 | Start time (seconds) |
| `end` | float | start + 30 | End time (seconds) |
| `hook` | string | "" | Hook text |
| `style` | string | `hormozi` | Caption style |
| `layout` | string | `speaker_focus` | Camera layout |
| `top_space` | int | 450 | Canvas top space |
| `canvas_bg` | string | `solid_black` | Canvas background |
| `top_padding` | float | 0.0 | Top safe area % |
| `bottom_padding` | float | 0.0 | Bottom safe area % |
| `color_preset` | string | `none` | Color grading preset |
| `watermark` | string | null | Watermark text |
| `watermark_pos` | string | `top_right` | Watermark position |
| `voice_clarifier` | bool | true | Enable voice clarifier |
| `pitch_preset` | string | `none` | Pitch shift preset |
| `custom_pitch` | float | null | Custom pitch (0.8–1.25) |
| `custom_tempo` | float | null | Custom tempo (0.8–1.25) |
| `top_caption_style` | string | `editorial_glass` | Top caption style |
| `words` | array | null | Edited word timestamps |