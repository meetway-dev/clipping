# Data Model — ClipForge

## SQLite (`storage/clipforge_v2.db`, owned by `core/history_manager.py`)

Only `DB_PATH = STORAGE_DIR / "clipforge_v2.db"` is live. `clipforge.db` and `history.db` in
`storage/` are stale leftovers — do not write to them.

Connection: `sqlite3.connect(..., timeout=10.0)`, `row_factory = sqlite3.Row`,
`PRAGMA busy_timeout = 10000`. Every method is a `@classmethod` and calls `init_db()` first.

### `projects`
| Column | Type | Notes |
|---|---|---|
| `id` TEXT PK | | uuid4 from the job |
| `title` TEXT NOT NULL | | derived from yt info or filename |
| `source_type` TEXT NOT NULL | | `"youtube"` or `"upload"` |
| `source_identifier` TEXT | | url or original filename |
| `source_video` TEXT DEFAULT '' | | absolute path on disk |
| `thumbnail_url` TEXT | | remote yt thumbnail |
| `duration` REAL DEFAULT 0 | | |
| `created_at` REAL NOT NULL | | `time.time()` |
| `timeline_json` TEXT | | virality heatmap |
| `summary_json` TEXT | | `podcast_summary` |
| `transcript_json` TEXT | | segment list |
| `editor_json` TEXT | | timeline editor v2 document |

### `clips`
| Column | Type | Notes |
|---|---|---|
| `id` TEXT PK | | |
| `project_id` TEXT NOT NULL | | FK → projects(id) ON DELETE CASCADE |
| `filename` TEXT NOT NULL | | basename inside `OUTPUTS_DIR` |
| `title` TEXT NOT NULL | | the burned top caption |
| `hook` TEXT | | opening sentence |
| `top_caption` TEXT | | usually == title |
| `virality_score` INTEGER DEFAULT 90 | | |
| `hook_score`, `story_score`, `conclusion_score` INTEGER | | re-assembled into `narrative_breakdown` on read |
| `duration` REAL DEFAULT 30 | | |
| `start_sec`, `end_sec` REAL | | source-video range |
| `subtitle_style` TEXT DEFAULT 'hormozi' | | |
| `layout_mode` TEXT DEFAULT 'speaker_focus' | | |
| `social_kit` TEXT | | JSON blob |
| `full_transcript` TEXT | | |
| `part_info` TEXT DEFAULT '' | | "Part 1/2" |
| `series_id` TEXT DEFAULT '' | | |
| `words_json` TEXT | | `[{word, start, end}]` |
| `top_padding`, `bottom_padding` REAL DEFAULT 0 | | percent 0–45 |
| `cover` TEXT DEFAULT '' | | primary cover rel path |
| `covers_json` TEXT | | list of cover rel paths |
| `folder_name` TEXT DEFAULT '' | | `Clip_N_Topic_Name` |
| `created_at` REAL NOT NULL | | |

Schema evolution pattern — append to the `alter_sql` list in `init_db()`; each statement is
wrapped in `try/except` so re-runs are safe.

## Rehydrated project dict (`get_project_by_id` / `get_all_projects`)
```python
{
  "id","title","source_type","source_identifier","source_video","thumbnail_url",
  "duration","created_at",
  "virality_timeline": [...],   # from timeline_json
  "podcast_summary": {...}|None,# from summary_json
  "transcript_segments": [...], # from transcript_json
  "editor_project": {...}|None, # from editor_json
  "clips": [ <rehydrated clip dicts> ],
  "clip_count": int,
}
```

Rehydrated clip dict adds: `narrative_breakdown {hook_score, story_score, conclusion_score}`,
`social_kit` (parsed), `words` (parsed list), `top_caption` (falls back to
`social_kit.top_caption`), `top_padding`/`bottom_padding` as floats.

## Clip dict produced by the pipeline (`rendered_clips[]` entry)
```python
{
  "id", "project_id", "topic", "title", "hook",
  "virality_score", "narrative_breakdown",
  "start", "end", "start_sec", "end_sec", "duration",
  "output_file",                        # abs path into the topic folder
  "filename",                           # basename
  "folder_name", "folder_video",
  "cover", "covers": [rel_path, ...],
  "docs_file", "docs_paths": {...},
  "clip_brief": {...},
  "part_info", "series_id",
  "subtitle_style", "top_caption_style", "layout_mode",
  "top_caption", "title_score", "title_candidates", "top_caption_details",
  "top_caption_analysis",
  "top_padding", "bottom_padding",
  "social_kit": {
     "topic_keyword","titles[]","description","hashtags[]","hashtags_string",
     "full_caption","twitter_thread[]","pinned_comment",
     "tiktok","instagram","youtube_shorts","best_posting_times",
     "clip_brief","top_caption","top_caption_score","top_caption_source",
     "video_overview","source","model"
  },
  "words": [{"word","start","end"}],
  "model_provenance": {"source","processing_mode","reason","models"},
}
```

## `podcast_summary`
```python
{"main_topic": str, "overview": str, "key_takeaways": [str],
 "chapters": [{"title","summary","start","end"}], ...}
```

## Result of `ClipForgePipeline.process_video`
```python
{"source_video","duration","language","ai_processing_mode","total_clips",
 "clips":[<above>], "virality_timeline":[{"start","end","score","in_clip","text"}],
 "podcast_summary", "transcript_segments":[{"start","end","text"}],
 "transcript_summary":[str]}
```

## Editor project v2 (`core/editor_project.py`)
`normalize_editor_project(document, source_duration)` — validates and migrates. Raises
`ValueError` with a human-readable message on any problem (routes convert to HTTP 400).

```python
{
  "schemaVersion": 2,                 # accepts 1 (migrates) or 2
  "mode": "individual"|"sequence",
  "fps": 30,                          # 1..120
  "tracks": [...],                    # <= 16, defaults to DEFAULT_TRACKS
  "clips": [
    {"id": str,
     "start"/"end"                -> normalized to sourceInSec/sourceOutSec,
     "sourceInSec", "sourceOutSec",       # 0 <= in < out <= source_duration
     "timelineStartSec",                  # >= 0
     "timelineDurationSec",               # out - in
     "title",
     "audioVolume": 0..2 (optional),
     ...passthrough of every other key (style/layout/padding/hook/words/...) }
  ],
  "timelineDurationSec": float,       # max(clip.timelineStartSec + duration)
  "sourceDurationSec": float,
}
```
Limits: `MAX_EDITOR_CLIPS=1000`, `MAX_EDITOR_TRACKS=16`, `MAX_TIMELINE_SECONDS=86400`.
Input aliases accepted: `sourceStartSec`/`start`/`start_sec`,
`sourceEndSec`/`end`/`end_sec`, `timelineStart`.

`DEFAULT_TRACKS` ids: `video-main` (video), `captions` (caption), `hooks` (text),
`audio` (audio).

Sequence mode rule enforced in `apply_timeline_edits`: clips sorted by `timelineStartSec`
must be contiguous within one frame (tolerance `1/fps`), otherwise 400.

## On-disk output layout (`storage/outputs/`)
```
Topic_Name.mp4                        # flat copy (compat)
Topic_Name.jpg                        # primary cover copy
Topic_Name_thumb_1.jpg                # flat cover copies
Topic_Name_thumb_2.jpg
Clip_3_Topic_Name/                    # per-clip folder (folder_name)
  Topic_Name.mp4
  Topic_Name.jpg
  Topic_Name_thumb_1.jpg
  Topic_Name_thumb_2.jpg
  Topic_Name_docs.docx / .txt / .md
```
`storage/temp/` holds `*.ass`, extracted WAVs, `<stem>_transcript.json` caches, sequence
concat manifests, and intermediate tinycut files. All of `storage/*` is gitignored except
`assets/` and `models/`.

## AI settings file (`storage/ai_engine_config.json`)
```json
{"base_url":"http://127.0.0.1:11434","processing_mode":"maximum_quality",
 "routing_mode":"auto",
 "model_assignments":{"primary","reviewer","fallback","embedding"},
 "cloud_providers":{"gemini":{"enabled","api_key","model","priority"},
                    "groq":{...},"openrouter":{...}}}
```
Never print or commit `api_key`; `get_settings(redact_keys=True)` masks it via
`cloud_providers.mask_api_key()`.

## gDrive files
- `storage/gdrive_config.json` — client id/secret/redirect/folder name
- `storage/gdrive_token.json` — access + refresh token
Both gitignored. `GoogleDriveManager` is a singleton (`get_instance()`).
