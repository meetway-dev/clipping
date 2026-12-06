# Pipeline & Signatures — ClipForge

Exact signatures, extracted with `ast`. Use these verbatim; do not guess parameter names.

## Stage 1 — Transcription (`core/transcriber.py`)
```python
AudioTranscriber(model_size="base", device="auto")   # device: auto|cuda|cpu
  .extract_audio(video_path, output_audio_path=None) -> Path      # 16kHz mono PCM WAV
  .load_audio_numpy(wav_path) -> np.ndarray
  .transcribe(video_path, language=None) -> {"segments","words","duration","language"}
  .transcribe_segment(video_path, start_sec, duration, language=None) -> [{word,start,end}]
```
Model cache lives on the instance; `device="auto"` probes CUDA via `ctranslate2`, falls back
to CPU `int8`. `faster-whisper` needs the PyAV shim in `core/__init__.py`.

## Stage 2 — Sentence reconstruction (`core/sentence_aligner.py`)
```python
SemanticSentenceAligner.reconstruct_sentences(segments) -> [
  {"text","start","end","words":[...],"word_count",
   "is_hook","is_conclusion","is_dependent_start","is_hanging_end","is_hanging_start"}]
```
These narrative flags are the entire basis of "never cut mid-thought" logic. Any change here
affects clip selection, snapping, and the researcher.

## Stage 3 — Clip selection (`core/viral_detector.py`)
```python
ViralDetector(ai_engine=None)          # defaults to MultiModelAIEngine.get_instance()
  .find_viral_clips(segments, min_seconds=25.0, max_seconds=65.0, top_k=5,
                    clip_mode="highlights", progress_cb=None, processing_mode=None)
  .research_viral_clips(segments, query="", archetype="all",
                        min_seconds=60.0, max_seconds=90.0, top_k=5)
  .generate_social_kit(title, hook, transcript, series_part=None,
                       video_context="", top_caption_candidates=None)
  .generate_virality_timeline(segments, total_duration, viral_clips=None)   # classmethod
  .generate_podcast_summary(segments, total_duration)
  .select_best_top_caption(transcript, topic_title="", hook="",
                           video_context="", min_score=95)
  .generate_viral_hooks(transcript, topic_title="", video_context="", min_score=95)
  .translate_clip(transcript, target_lang="es")
  .suggest_b_roll(transcript)
  ._extract_topic_headline(full_text, fallback_hook) -> str    # used as caption fallback
```
Selection order: `_detect_with_llm` → `_snap_llm_clips` (snap to sentence boundaries) →
`_detect_viral_highlights` or `_detect_topic_parting`. Overlap suppression uses a
proportional ratio (default 0.35, relaxed to 0.50 when backfilling), then a guaranteed
timeline backfill pass. `archetype` values: `controversial`, `mindset`, `story`,
`blueprint`, `reveal`.

## Stage 3b — Dead air (`core/tight_cut.py`)
```python
TightCutEngine.analyze_and_tighten(words, clip_start, clip_end,
                                   max_silence=0.65, pause_pad=0.1)
  -> {"has_tightcut", "keep_intervals", "shifted_words",
      "tightened_duration", "time_saved"}
TightCutEngine.render_tightened_intermediate(video_path, keep_intervals, output_path,
                                             ffmpeg_path=FFMPEG_PATH)
```
After tightening, render offsets reset to 0 and the ASS timestamps come from
`shifted_words`.

## Stage 4 — Framing (`core/face_tracker.py`)
```python
SmartFaceTracker(smooth_factor=0.10, model_path=None)
  .detect_faces(frame_bgr) -> [{"x","y","w","h","score",...}]
  .detect_face_center(frame_bgr) -> (cx, cy, size) | None
  .compute_mouth_activity(frames, face) -> float
  .compute_crop_trajectory(video_path, start_sec, duration, sample_fps=1.0,
                           layout_mode="speaker_focus", top_padding=0.0,
                           bottom_padding=0.0, target_w=1080, target_h=1920)
  .get_ffmpeg_crop_filter(trajectory, target_w=1080, target_h=1920,
                          enable_hook_zoom=True, top_padding=0.0,
                          bottom_padding=0.0, canvas_bg="solid_black")
  .get_split_screen_filter(top_box, bottom_box, target_w=1080, target_h=1920,
                           top_padding=0.0, bottom_padding=0.0,
                           canvas_bg="solid_black")
  .detect_dual_speakers(...)
  .build_layout_filter(video_path, start_sec, duration,
                       layout_mode="speaker_focus", top_padding=0.0,
                       bottom_padding=0.0, canvas_bg="solid_black",
                       target_w=1080, target_h=1920,
                       enable_hook_zoom=False, canvas_top_space=450)
    -> (crop_filter: str, actual_layout: str)
```
`build_layout_filter` is the ONLY entry point callers should use. `canvas_bg` values:
`solid_black`, plus blur/canvas variants handled internally.

## Stage 5 — Subtitles (`core/subtitles.py`)
```python
SubtitleGenerator.create_ass_file(
    words, output_path, style_key="hormozi", words_per_batch=3,
    clip_start_offset=0.0, clip_duration=None, topic_headline=None, part_info=None,
    show_headline_banner=True, enable_auto_emojis=True,
    layout_mode="speaker_focus", top_space=450, video_h=608,
    top_padding=0.0, bottom_padding=0.0,
    caption_font_size=None, caption_bottom_margin=None, headline_top_margin=None,
    top_caption_style="editorial_glass")   # classmethod
```
Emits ASS v4+ with `\kf` karaoke tags, power-word color spans, auto emojis, and a
`TopicHeader`/`TopicHeaderBg`/`TopicHeaderAccent` style trio for the banner. Word dicts must be
`{word, start, end}` in **absolute** source seconds; `clip_start_offset` rebases them.

## Stage 6 — Render (`core/renderer.py`)
```python
VideoRenderer(ffmpeg_path=FFMPEG_PATH)
  .render_clip(video_path, start_sec, duration, crop_filter,
               ass_subtitle_path=None, output_filename=None,
               enable_punch_in_zoom=False, progress_bar_color=None,
               bgm_track=None, bgm_volume=0.12, audio_volume=1.0,
               color_preset="none", watermark_text=None,
               watermark_position="top_right",
               enable_voice_clarifier=False, enable_loudnorm=True,
               pitch_preset="none", custom_pitch=None, custom_tempo=None,
               progress_cb=None) -> Path
  .generate_thumbnail(video_path, output_jpg_path, timestamp_sec=1.0,
                      target_w=1080, target_h=1920) -> Path
```
`progress_cb(percent)` is 0–100 within the encode. NVENC is auto-detected
(`_detect_nvenc`); falls back to `libx264`. Audio chain is built by
`MediaEnhancer.get_audio_filter_chain(...)`; video grading by
`MediaEnhancer.get_color_filter(preset)`; watermark by
`MediaEnhancer.get_watermark_filter(text, position, opacity)`.

## Stage 7 — Covers (`core/thumbnail_designer.py`)
```python
TikTokThumbnailDesigner.generate_ai_copy(topic="", title="", hook="", transcript="",
                                         archetype="curiosity") -> dict
TikTokThumbnailDesigner.generate_ai_copy_variations(topic="", title="", hook="",
                                                    transcript="", archetypes=None)
   -> {archetype: copy_dict}
TikTokThumbnailDesigner.create_tiktok_thumbnail(
    video_path, output_jpg_path, topic="", title="", hook="", transcript="",
    crop_filter=None, source_clean_video=None, timestamp_sec=1.2,
    copy_data=None, style="editorial_premium", accent_color="#FFE600",
    archetype="curiosity")   # classmethod
```
`generate_ai_copy` returns `{headline, subhead, takeaway, hook_words, accent_color,
generation_source, model, generation_warning, ...}`. Always pass `copy_data` through so both
covers share one grounded AI pass. Composition dispatch is the `style` if/elif chain around
L1280 — add new styles there. Pillow only; fonts are hardcoded Windows paths
(`C:/Windows/Fonts/impact.ttf` etc.) with `get_font()` fallback.

## Stage 8 — Docs (`core/docs_generator.py`)
```python
create_clip_docs_files(clip, output_dir, base_name) -> {"docx","txt","md"}  # paths
generate_clip_docx(clip) -> bytes
generate_clip_text(clip) -> str
generate_clip_markdown(clip) -> str
generate_session_docx(clips, session_title="ClipForge Session") -> bytes
generate_session_text(clips, session_title=...) -> str
generate_session_markdown(clips, session_title=...) -> str
add_session_docs_to_zip(zf, clips, session_title=...)
extract_clip_metadata(clip, index=1) -> dict
```
`.docx` is hand-built OOXML inside a `zipfile` — no `python-docx` dependency. Keep it that way
unless you deliberately add the dep.

## Stage 9 — Brief & social (`core/clip_brief_agent.py`, `ollama_manager.py`)
```python
ClipBriefAgent().create_brief(*, transcript, topic="", title="", hook="", video_context="")
   -> {"explanation","key_points":[...], ...}
OllamaManager.get_instance()
  .generate(prompt, system_prompt="", model=None, timeout=30.0, json_mode=False)
  .summarize_podcast(full_transcript, duration)
  .generate_viral_hooks(transcript, ...)
  .select_best_humanized_top_title(clip_transcript, topic_title="", hook="",
                                   video_context="", min_score=95)
  .generate_social_distribution_kit(transcript, title="", hook="", video_context="")
  .translate_transcript(transcript, target_lang="es")
  .suggest_b_roll_moments(transcript)
  .ai_edit_copilot(clip_data, instruction)
  .last_generation   # {"source","model","error"} of the most recent call
```
`OllamaManager` is a facade over `MultiModelAIEngine`; it records `last_generation` for
provenance in API responses.

## AI engine (`core/ai_engine.py`)
```python
MultiModelAIEngine.get_instance()          # singleton, thread-safe init
  .get_settings(redact_keys=False), .update_settings(payload)
  .discover_models(force=False) -> [{name, ...}]
  .decide_backend(refresh=False) -> {"routing_mode","backend","provider","model",
                                     "free_api_working","reason","cloud_checks"}
  .get_status(refresh=False) -> {connected, url, available_models, models,
                                 model_assignments, processing_mode, routing_mode,
                                 decision, cloud_providers, provider_catalog,
                                 hardware, running_models, missing_assignments, error}
  .generate_text(prompt, system_prompt="", role="primary", model=None, timeout=120.0,
                 json_mode=False, allow_fallback=True, allow_cloud=True, provider=None)
  .generate_json(prompt, **kwargs) -> (parsed_obj, meta)    # classmethod-style JSON parse
  .chat_messages(messages, system_prompt="", role="primary", model=None, provider=None,
                 timeout=90.0, json_mode=False, allow_fallback=True, allow_cloud=True)
  .select_clip_candidates(sentences, min_seconds, max_seconds, top_k,
                          processing_mode=None, progress_cb=None)
     -> {"candidates":[...], "provenance":{...}}
  .embed_texts(texts, timeout=90.0) -> (vectors, model)
  .ensure_ollama_running(timeout=45.0), .initialize_primary_model()
  .parse_json_response(text)  (static)
  .hardware_info() (static)
```
Routing: `offline_only` → always Ollama. Otherwise cloud providers sorted by
`(priority, id)`; first healthy check wins → `backend="cloud"`, else `backend="offline"`.
Failed providers enter a cooldown (`_cloud_cooldown_until`). Roles: `primary`, `reviewer`,
`fallback`, `embedding`.

`OllamaClient` (same file) is the raw HTTP layer: `list_models`, `running_models`, `load`,
`chat`, `chat_history`, `embed`, `unload`.

## Cloud providers (`core/cloud_providers.py`)
```
ProviderSpec(provider_id, display_name, description, default_model, recommended_models,
             key_placeholder, docs_url, implemented, free_tier_notes)
BaseCloudProvider.health_check(api_key, model) / .chat(messages, api_key, model, ...)
GeminiProvider           # implemented
OpenAICompatibleFreeProvider(spec, base_url)   # groq, openrouter slots
CloudProviderRegistry.get(pid) / .list_specs() / .provider_ids() / .register_provider(p)
mask_api_key(key) -> "••••abcd"
```

## Google Drive (`core/gdrive_manager.py`) — singleton
```python
GoogleDriveManager.get_instance()
  .configure(client_id=None, client_secret=None, redirect_uri=None, folder_name=None)
  .get_auth_url(redirect_uri=None) -> str
  .exchange_code(code, redirect_uri=None)
  .get_valid_access_token() -> str     # auto-refreshes
  .is_connected() -> bool
  .disconnect()
  .get_status() -> {"connected","email","folder_name","has_credentials",...}
  .get_or_create_folder(folder_name=None)
  .upload_file(file_path, title=None, folder_name=None)
```
Raw REST against `oauth2.googleapis.com` + `www.googleapis.com/drive/v3` via `requests`.

## YouTube (`core/youtube_downloader.py`) — all classmethods
```python
YouTubeDownloader.is_valid_url(url) -> bool
  .get_info(url) -> {id,title,channel,duration,duration_formatted,thumbnail,description,...}
  .get_research_context(url) -> {info fields..., chapters:[], transcript_segments:[]}
  .download(url, output_dir=None, progress_cb=None) -> Path
  ._extract_caption_segments(info)
  ._format_duration(seconds)
```
`get_research_context` never downloads the video — it pulls metadata + captions only. Used by
`/api/ai/chat` and `/api/ai/youtube-research`.

## Pipeline orchestrator (`core/pipeline.py`)
```python
sanitize_topic_filename(raw_topic) -> str       # <=40 chars, [\w-], sha1 suffix if long
ClipForgePipeline(config=None)
  .process_video(video_path, subtitle_style="hormozi", max_clips=5,
                 min_clip_seconds=25.0, max_clip_seconds=65.0,
                 show_headline_banner=True, enable_face_tracking=True,
                 clip_mode="highlights", layout_mode="speaker_focus",
                 canvas_top_space=450, canvas_bg="solid_black",
                 enable_tightcut=False, enable_auto_emojis=True,
                 progress_bar_color="#00E5FF", bgm_track="none", bgm_volume=0.12,
                 color_preset="none", watermark_text=None,
                 watermark_position="top_right", enable_voice_clarifier=True,
                 pitch_preset="none", custom_pitch=None, custom_tempo=None,
                 enable_hook_zoom=True, custom_headline=None,
                 top_padding=0.0, bottom_padding=0.0, caption_font_size=None,
                 caption_bottom_margin=None, headline_top_margin=None,
                 top_caption_style="editorial_glass", language="en",
                 ai_processing_mode=None, progress_cb=None) -> dict
```
`progress_cb` is called with either 2 args `(msg, percent)` or 5 args
`(msg, percent, step, step_name, detail)` — it tries 5 first and falls back on `TypeError`.

## Progress semantics in the UI
`run_pipeline_task.on_progress` writes `progress`, `status_message`, `step_index`,
`step_name`, `step_detail` into `JOBS[job_id]`. `app.js pipelineTrackerHtml()` renders the
step tracker from those keys. Steps: 1 Transcribe, 2 AI Research, 3 Framing & Pacing,
4 Subtitles, 5 Render & Covers.
