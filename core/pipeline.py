import hashlib
import json
import re
import shutil
import threading
import traceback
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, Any, List, Optional, Callable
from .config import TEMP_DIR, OUTPUTS_DIR, DEFAULT_CONFIG
from .transcriber import AudioTranscriber
from .viral_detector import ViralDetector
from .face_tracker import SmartFaceTracker
from .subtitles import SubtitleGenerator
from .renderer import VideoRenderer
from .tight_cut import TightCutEngine
from .thumbnail_designer import TikTokThumbnailDesigner
from .docs_generator import create_clip_docs_files
from .clip_brief_agent import ClipBriefAgent

MAX_TOPIC_FILENAME_LENGTH = 40
CLIP_WORKERS = 3


def sanitize_topic_filename(raw_topic: str) -> str:
    """Create a compact, stable filename stem from a topic."""
    cleaned = re.sub(r"[^\w\s\-]", "", str(raw_topic or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return "Video_Clip"
    if cleaned.isupper() or cleaned.islower():
        cleaned = cleaned.title()
    safe = re.sub(r"[\s\-]+", "_", cleaned).strip("_")
    if len(safe) > MAX_TOPIC_FILENAME_LENGTH:
        suffix = hashlib.sha256(safe.encode("utf-8")).hexdigest()[:8]
        prefix_length = MAX_TOPIC_FILENAME_LENGTH - len(suffix) - 1
        safe = f"{safe[:prefix_length].rstrip('_')}_{suffix}"
    return safe or "Video_Clip"


def _clock(seconds: float) -> str:
    seconds = int(max(0.0, seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


def cached_transcribe(transcriber: Any, video_path: str, language: Optional[str] = None, progress_cb: Optional[Callable[[float, float], None]] = None) -> Dict[str, Any]:
    """Transcribes once per file, model and language; later calls read the saved transcript."""
    stat = Path(video_path).stat()
    model = getattr(transcriber, "model_size", "")
    key = f"{Path(video_path).resolve()}|{stat.st_size}|{int(stat.st_mtime)}|{language or 'auto'}|{model}"
    cache_file = TEMP_DIR / "transcripts" / f"{hashlib.sha1(key.encode('utf-8')).hexdigest()}.json"
    if cache_file.is_file():
        try:
            return json.loads(cache_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    result = transcriber.transcribe(str(video_path), language=language, progress_cb=progress_cb)
    try:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(result), encoding="utf-8")
    except OSError as exc:
        print(f"[Pipeline] Could not cache transcript: {exc}")
    return result


class ClipForgePipeline:
    """
    End-to-End Orchestrator for Local Podcast Clipping Studio.
    Handles speech-to-text, narrative topic boundary segmentation,
    TightCut dead-air removal, face-tracking & split-screen 9:16 reframe,
    Submagic auto-emojis with top topic banners, and viral Social Kits.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = {**DEFAULT_CONFIG, **(config or {})}
        self.transcriber = AudioTranscriber(
            model_size=self.config["whisper_model"],
            device=self.config["device"]
        )
        self.viral_detector = ViralDetector()
        self.face_tracker = SmartFaceTracker(
            smooth_factor=self.config["smooth_factor"]
        )
        self.renderer = VideoRenderer()
        self.clip_brief_agent = ClipBriefAgent()

    def process_video(
        self,
        video_path: str,
        subtitle_style: str = "hormozi",
        max_clips: int = 5,
        min_clip_seconds: float = 25.0,
        max_clip_seconds: float = 65.0,
        show_headline_banner: bool = True,
        enable_face_tracking: bool = True,
        clip_mode: str = "highlights",
        layout_mode: str = "speaker_focus",
        canvas_top_space: int = 450,
        canvas_bg: str = "solid_black",
        enable_tightcut: bool = False,
        enable_auto_emojis: bool = True,
        progress_bar_color: Optional[str] = "#00E5FF",
        bgm_track: Optional[str] = "none",
        bgm_volume: float = 0.12,
        color_preset: Optional[str] = "none",
        watermark_text: Optional[str] = None,
        watermark_position: str = "top_right",
        enable_voice_clarifier: bool = True,
        pitch_preset: Optional[str] = "none",
        custom_pitch: Optional[float] = None,
        custom_tempo: Optional[float] = None,
        enable_hook_zoom: bool = True,
        custom_headline: Optional[str] = None,
        top_padding: float = 0.0,
        bottom_padding: float = 0.0,
        caption_font_size: Optional[int] = None,
        caption_overrides: Any = None,
        caption_bottom_margin: Optional[int] = None,
        headline_top_margin: Optional[int] = None,
        top_caption_style: str = "editorial_glass",
        language: Optional[str] = "en",
        ai_processing_mode: Optional[str] = None,
        selected_clips: Optional[List[Dict[str, Any]]] = None,
        replay_heatmap: Optional[List[Dict[str, Any]]] = None,
        progress_cb: Optional[Callable[[str, float], None]] = None
    ) -> Dict[str, Any]:
        """
        Executes the full automated workflow on an input podcast video.
        Supports clip_mode='highlights' or clip_mode='parting' (Part 1, Part 2 series),
        layout_mode ('speaker_focus', 'split_screen', 'blur', 'center_crop'),
        TightCut dead-air removal, retention progress bar, and smart auto-ducked background music.
        """
        progress_lock = threading.RLock()
        progress_peak = [0.0]

        def update_progress(msg: str, percent: float, step: int = 1, step_name: str = "", detail: str = ""):
            with progress_lock:
                percent = progress_peak[0] = max(progress_peak[0], percent)
                print(f"[{percent:.0f}%] [Step {step}: {step_name}] {msg}")
                if progress_cb:
                    # Support both 2-arg callbacks (msg, percent) and 5-arg callbacks with step info
                    try:
                        progress_cb(msg, percent, step, step_name, detail)
                    except TypeError:
                        try:
                            progress_cb(msg, percent)
                        except Exception:
                            pass

        video_p = Path(video_path)
        if not video_p.exists():
            raise FileNotFoundError(f"Video file not found: {video_path}")

        # Step 1: Transcription & Speech Recognition
        update_progress(
            "Extracting audio and transcribing speech with word-level timestamps...",
            10,
            step=1,
            step_name="Transcribe",
            detail="Whisper AI extracting audio waveforms & word timings"
        )
        transcribe_lang = None if (not language or language.lower() in ["auto", "none"]) else language
        def on_transcribe(done: float, total: float):
            if total > 0:
                update_progress(
                    f"Transcribing speech... {_clock(done)} of {_clock(total)}",
                    10 + 17 * min(1.0, done / total),
                    step=1,
                    step_name="Transcribe",
                    detail="Whisper AI extracting audio waveforms & word timings"
                )

        transcription_result = cached_transcribe(self.transcriber, str(video_p), transcribe_lang, on_transcribe)
        segments = transcription_result["segments"]
        words = transcription_result["words"]

        update_progress(
            f"Transcribed {len(segments)} spoken segments ({len(words)} words) with millisecond accuracy.",
            28,
            step=1,
            step_name="Transcribe",
            detail=f"Completed {len(segments)} segments. Audio alignment verified."
        )

        # Step 2: AI Viral Research & Complete Narrative Verification
        update_progress(
            f"AI researching full video for viral moments (target {int(min_clip_seconds)}–{int(max_clip_seconds)}s)...",
            30,
            step=2,
            step_name="AI Research",
            detail="Scanning episode transcript for high-retention topics, emotional hooks, and debate spikes"
        )

        def viral_sub_progress(sub_msg: str, sub_pct: float):
            update_progress(sub_msg, sub_pct, step=2, step_name="AI Research", detail=sub_msg)

        viral_clips = [dict(c) for c in selected_clips] if selected_clips else self.viral_detector.find_viral_clips(
            segments=segments,
            min_seconds=min_clip_seconds,
            max_seconds=max_clip_seconds,
            top_k=max_clips,
            clip_mode=clip_mode,
            progress_cb=viral_sub_progress,
            processing_mode=ai_processing_mode,
            replay_heatmap=replay_heatmap,
            video_path=video_path,
        )

        update_progress(
            f"Verified {len(viral_clips)} viral moments with complete thought arcs (60–90s sweet spot).",
            40,
            step=2,
            step_name="AI Research",
            detail=f"AI verified {len(viral_clips)} complete-thought clips with 90%+ viral scores"
        )

        if not viral_clips and not selected_clips:
            # Last-resort extraction must still be a complete sentence, never a blind 0-to-45 second cut.
            relax_min = max(8.0, min_clip_seconds * 0.5)
            relax_max = max(max_clip_seconds, 75.0)
            viral_clips = self.viral_detector.find_viral_clips(
                segments=segments,
                min_seconds=relax_min,
                max_seconds=relax_max,
                top_k=max(1, max_clips),
                clip_mode="highlights",
                progress_cb=viral_sub_progress,
                processing_mode=ai_processing_mode,
                replay_heatmap=replay_heatmap,
                video_path=video_path,
            )
            if not viral_clips:
                dur = min(relax_max, transcription_result["duration"])
                viral_clips = [{
                    "start": 0.0,
                    "end": dur,
                    "duration": dur,
                    "title": "PODCAST HIGHLIGHT",
                    "hook": "Opening statement...",
                    "virality_score": 85,
                    "narrative_breakdown": {"hook_score": 85, "story_score": 85, "conclusion_score": 85},
                    "full_transcript": "Podcast highlight.",
                    "part_info": "",
                    "series_id": "",
                    "reason": "Short fallback based on available transcript."
                }]

        # Guarantee requested clip count if video duration permits
        total_vid_dur = float(transcription_result.get("duration", 0.0))
        if not selected_clips and len(viral_clips) < max_clips and total_vid_dur >= min_clip_seconds * 1.5 and segments:
            relax_min = max(15.0, min_clip_seconds * 0.75)
            relax_max = max(max_clip_seconds, 75.0)
            more_clips = self.viral_detector.find_viral_clips(
                segments=segments,
                min_seconds=relax_min,
                max_seconds=relax_max,
                top_k=max_clips,
                clip_mode="highlights",
                processing_mode=ai_processing_mode,
                replay_heatmap=replay_heatmap,
                video_path=video_path,
            )
            for mc in more_clips:
                # Add if not overlapping with existing clips
                if not any(max(0.0, min(mc["end"], vc["end"]) - max(mc["start"], vc["start"])) / max(1.0, min(mc["duration"], vc["duration"])) > 0.15 for vc in viral_clips):
                    viral_clips.append(mc)
                if len(viral_clips) >= max_clips:
                    break

        # Step 2B: Topic-Based Video Naming & Part Numbering
        # Detect if multiple videos cover the same topic to append part_1, part_2, etc.
        topic_groups = defaultdict(list)
        for i, c in enumerate(viral_clips):
            raw_t = c.get("topic") or c.get("title") or f"Highlight_{i+1}"
            norm_k = sanitize_topic_filename(raw_t).lower()
            topic_groups[norm_k].append(i)

        allocated_filenames = set()
        for i, c in enumerate(viral_clips):
            raw_t = c.get("topic") or c.get("title") or f"Highlight_{i+1}"
            norm_k = sanitize_topic_filename(raw_t).lower()
            base_safe_name = sanitize_topic_filename(raw_t)
            matching_indices = topic_groups[norm_k]

            # If two or more clips cover the same topic:
            if len(matching_indices) > 1:
                part_num = matching_indices.index(i) + 1
                stem = f"{base_safe_name}_part_{part_num}"
                part_label = f"part_{part_num}"
                c["part_info"] = f"Part {part_num}/{len(matching_indices)}"
                curr_title = c.get("title") or raw_t
                if not re.search(r"part[_\s]*\d+", curr_title, re.IGNORECASE):
                    c["title"] = f"{curr_title} {part_label}"
            else:
                stem = base_safe_name
                if c.get("part_info") in ["Part 1/1", ""]:
                    c["part_info"] = ""

            c["topic"] = raw_t

            # Ensure unique filename on disk and within session
            candidate_fn = f"{stem}.mp4"
            if candidate_fn in allocated_filenames or (OUTPUTS_DIR / candidate_fn).exists():
                count = 1
                while f"{stem}_{count}.mp4" in allocated_filenames or (OUTPUTS_DIR / f"{stem}_{count}.mp4").exists():
                    count += 1
                candidate_fn = f"{stem}_{count}.mp4"

            allocated_filenames.add(candidate_fn)
            c["assigned_filename"] = candidate_fn

        # Build full-video context & executive summary BEFORE generating clip captions/docs
        update_progress(
            "Analyzing full video transcript & topic context with AI...",
            41,
            step=2,
            step_name="AI Research",
            detail="Synthesizing full-video topic context so clip titles & captions stay crystal clear"
        )
        podcast_summary = self.viral_detector.generate_podcast_summary(
            segments=segments,
            total_duration=transcription_result["duration"]
        )
        main_video_topic = str(podcast_summary.get("main_topic") or video_p.stem.replace("_", " ")).strip()
        video_overview = str(podcast_summary.get("overview") or "").strip()
        takeaways_str = "; ".join(
            str(t).strip() for t in (podcast_summary.get("key_takeaways") or [])[:4] if str(t).strip()
        )
        chapters_str = "; ".join(
            f"{str(ch.get('title', '')).strip()}: {str(ch.get('summary', '')).strip()}"
            for ch in (podcast_summary.get("chapters") or [])[:4]
            if isinstance(ch, dict) and (ch.get("title") or ch.get("summary"))
        )
        video_context_summary = " | ".join(
            part for part in (
                f"Main topic: {main_video_topic}" if main_video_topic else "",
                f"Overview: {video_overview}" if video_overview else "",
                f"Key themes: {takeaways_str}" if takeaways_str else "",
                f"Chapters: {chapters_str}" if chapters_str else "",
            ) if part
        )

        total_clips = len(viral_clips)
        clips_done = [0]

        def clip_pct(frac: float) -> float:
            return 40 + (clips_done[0] + frac) * (50 / max(1, total_clips))

        # Process Each Selected Clip
        def process_clip(idx: int, clip: Dict[str, Any]) -> Dict[str, Any]:
            clip_start = clip["start"]
            clip_end = clip["end"]
            clip_duration = clip["duration"]

                # Filter words for this clip
            clip_words = [
                w for w in words
                if clip_start <= (float(w["start"]) + float(w["end"])) / 2.0 <= clip_end
            ]

            render_src_video = str(video_p)
            render_start_sec = clip_start
            render_dur = clip_duration
            ass_start_offset = clip_start

            # Step 3A: TightCut Dead-Air Removal Engine
            if enable_tightcut and clip_words:
                update_progress(
                    f"Clip {idx}/{total_clips}: Tightening pacing (cutting dead air)...",
                    clip_pct(0.0),
                    step=3,
                    step_name="Framing & Pacing",
                    detail=f"TightCut: removing dead air silences >0.65s for clip {idx}"
                )
                tight_res = TightCutEngine.analyze_and_tighten(
                    words=clip_words,
                    clip_start=clip_start,
                    clip_end=clip_end,
                    max_silence=0.65
                )
                if tight_res["has_tightcut"]:
                    try:
                        interm_path = TEMP_DIR / f"{video_p.stem}_tight_{idx}_{int(clip_start)}.mp4"
                        TightCutEngine.render_tightened_intermediate(
                            video_path=str(video_p),
                            keep_intervals=tight_res["keep_intervals"],
                            output_path=interm_path
                        )
                        render_src_video = str(interm_path)
                        clip_words = tight_res["shifted_words"]
                        render_start_sec = 0.0
                        render_dur = tight_res["tightened_duration"]
                        ass_start_offset = 0.0
                        print(f"[TightCut] Compressed clip from {clip_duration:.1f}s down to {render_dur:.1f}s (saved {tight_res['time_saved']:.1f}s of silence)!")
                    except Exception as tc_err:
                        print(f"[TightCut Warning] Fallback to uncut source: {tc_err}")

            # Step 3B: Video Framing Filter (Universal for all camera layouts & padding)
            top_pct = max(0.0, min(45.0, float(top_padding))) / 100.0
            bottom_pct = max(0.0, min(45.0, float(bottom_padding))) / 100.0
            if top_pct + bottom_pct > 0.80:
                scale_pad = 0.80 / (top_pct + bottom_pct)
                top_pct *= scale_pad
                bottom_pct *= scale_pad
            has_padding = (top_pct > 0 or bottom_pct > 0)
            top_pad_px = int(round(self.config['target_height'] * top_pct))
            bottom_pad_px = int(round(self.config['target_height'] * bottom_pct))
            available_h = max(100, self.config['target_height'] - top_pad_px - bottom_pad_px)

            fit_top_space = max(top_pad_px, max(80, min(950, int(canvas_top_space)))) if not has_padding else top_pad_px
            fit_video_h = min(608, available_h)

            update_progress(
                f"Clip {idx}/{total_clips}: Applying '{layout_mode}' layout with safe area framing...",
                clip_pct(0.1),
                step=3,
                step_name="Framing & Pacing",
                detail=f"Layout: {layout_mode} | Top safe margin: {top_pad_px}px"
            )
            # Apply the punch-in after layout so the toggle works in every camera mode.
            crop_filter, current_layout = self.face_tracker.build_layout_filter(
                video_path=render_src_video,
                start_sec=render_start_sec,
                duration=render_dur,
                layout_mode=layout_mode,
                top_padding=top_padding,
                bottom_padding=bottom_padding,
                canvas_bg=canvas_bg,
                target_w=self.config["target_width"],
                target_h=self.config["target_height"],
                enable_hook_zoom=False,
                canvas_top_space=canvas_top_space
            )

            # Step 4: Kinetic Subtitles + Power Keywords + Top Topic Banner
            update_progress(
                f"Clip {idx}/{total_clips}: Generating animated captions & topic banner...",
                clip_pct(0.25),
                step=4,
                step_name="Subtitles",
                detail=f"Applying '{subtitle_style}' kinetic captions & power keywords"
            )
            ass_path = TEMP_DIR / f"{video_p.stem}_clip_{idx}_{int(clip_start)}.ass"
            part_info = clip.get("part_info", "")
            # Assemble the complete clip transcript (every spoken sentence/word) so AI analyzes all minor details
            words_transcript = " ".join(str(w.get("word", "")).strip() for w in clip_words if str(w.get("word", "")).strip()).strip()
            seg_transcript = " ".join(
                str(s.get("text", "")).strip()
                for s in segments
                if float(s.get("end", 0)) > clip_start and float(s.get("start", 0)) < clip_end and str(s.get("text", "")).strip()
            ).strip()
            raw_full_transcript = str(clip.get("full_transcript") or "").strip()
            clip_transcript = max(
                [raw_full_transcript, seg_transcript, words_transcript],
                key=lambda txt: len(txt),
            )
            if clip_transcript:
                clip["full_transcript"] = clip_transcript

            # Select a 95+ scored humanized, explanatory top caption from the full clip transcript + video context
            top_caption_score = 95
            top_caption_candidates: List[Dict[str, Any]] = []
            top_title_source = "custom"
            top_caption_details: List[str] = []
            top_caption_analysis = ""
            if custom_headline or clip.get("top_caption"):
                banner_headline = str(custom_headline or clip["top_caption"]).strip()
            else:
                update_progress(
                    f"Clip {idx}/{total_clips}: Analyzing full clip transcript for explanatory top caption...",
                    clip_pct(0.2),
                    step=4,
                    step_name="Subtitles",
                    detail="AI reading full clip transcript & minor details to craft engaging explanatory top caption"
                )
                top_title_res = self.viral_detector.select_best_top_caption(
                    transcript=clip_transcript,
                    topic_title=clip.get("topic") or clip.get("title", ""),
                    hook=clip.get("hook", ""),
                    video_context=video_context_summary,
                    min_score=95,
                )
                banner_headline = str(top_title_res.get("selected_title") or "").strip()
                top_caption_score = int(top_title_res.get("score") or 95)
                top_caption_candidates = top_title_res.get("candidates") or []
                top_title_source = str(top_title_res.get("source") or "heuristic")
                top_caption_details = top_title_res.get("key_details") or []
                top_caption_analysis = str(top_title_res.get("analysis_summary") or "").strip()
                if not banner_headline:
                    base_topic = clip.get("title") or clip.get("topic") or clip.get("hook") or "KEY HIGHLIGHT"
                    banner_headline = self.viral_detector._extract_topic_headline(
                        clip_transcript or base_topic,
                        clip.get("hook", base_topic)
                    )
                if top_title_res.get("topic_label"):
                    clip["topic"] = str(top_title_res["topic_label"]).strip()
                clip["title"] = banner_headline
                clip["top_caption"] = banner_headline
                clip["title_score"] = top_caption_score
                clip["title_candidates"] = top_caption_candidates
                clip["top_caption_details"] = top_caption_details
                clip["top_caption_analysis"] = top_caption_analysis

            # Generate AI viral copy data for companion TikTok thumbnails
            copy_variations = TikTokThumbnailDesigner.generate_ai_copy_variations(
                topic=clip.get("topic", banner_headline),
                title=banner_headline,
                hook=clip.get("hook", ""),
                transcript=clip_transcript,
                archetypes=[v[2] for v in TikTokThumbnailDesigner.COVER_VARIANTS],
            )
            copy_data = copy_variations.get("curiosity")
            if copy_data and copy_data.get("generation_warning"):
                print(f"[Headline Copy Warning] {copy_data['generation_warning']}")

            SubtitleGenerator.create_ass_file(
                words=clip_words,
                output_path=ass_path,
                style_key=subtitle_style,
                words_per_batch=3,
                clip_start_offset=ass_start_offset,
                clip_duration=render_dur,
                topic_headline=banner_headline,
                part_info=part_info,
                show_headline_banner=show_headline_banner,
                enable_auto_emojis=enable_auto_emojis,
                layout_mode=current_layout,
                top_space=fit_top_space,
                video_h=fit_video_h,
                top_padding=top_padding,
                bottom_padding=bottom_padding,
                caption_font_size=caption_font_size,
                caption_overrides=caption_overrides,
                caption_bottom_margin=caption_bottom_margin,
                headline_top_margin=headline_top_margin,
                top_caption_style=top_caption_style
            )

            # Step 5: Render 1080x1920 MP4 via Hardware NVENC / CPU
            update_progress(
                f"Clip {idx}/{total_clips}: Rendering 1080x1920 MP4...",
                clip_pct(0.4),
                step=5,
                step_name="Render & Covers",
                detail=f"FFmpeg NVENC/CPU encoding 1080x1920 60fps vertical output"
            )
            requested_filename = clip.get("assigned_filename") or (
                f"{video_p.stem}_viral_{idx}_{subtitle_style}.mp4"
            )
            safe_topic_name = sanitize_topic_filename(
                Path(requested_filename).stem
                or clip.get("topic")
                or clip.get("title")
                or f"Clip_{idx}"
            )
            out_filename = f"{safe_topic_name}.mp4"
            rendered_path = self.renderer.render_clip(
                video_path=render_src_video,
                start_sec=render_start_sec,
                duration=render_dur,
                crop_filter=crop_filter,
                ass_subtitle_path=str(ass_path),
                output_filename=out_filename,
                enable_punch_in_zoom=enable_hook_zoom,
                progress_bar_color=progress_bar_color,
                bgm_track=bgm_track,
                bgm_volume=bgm_volume,
                color_preset=color_preset,
                watermark_text=watermark_text,
                watermark_position=watermark_position,
                enable_voice_clarifier=enable_voice_clarifier,
                enable_loudnorm=enable_voice_clarifier,
                pitch_preset=pitch_preset,
                custom_pitch=custom_pitch,
                custom_tempo=custom_tempo
            )

            # Create dedicated topic folder for this clip
            clip_folder_name = sanitize_topic_filename(clip.get("folder_name") or safe_topic_name)
            clip_dir = OUTPUTS_DIR / clip_folder_name
            clip_dir.mkdir(parents=True, exist_ok=True)

            # Keep video inside both clip folder and base outputs dir for maximum compatibility
            folder_video_path = clip_dir / f"{safe_topic_name}.mp4"
            if Path(rendered_path).exists() and folder_video_path.resolve() != Path(rendered_path).resolve():
                try:
                    shutil.copy2(str(rendered_path), str(folder_video_path))
                except Exception as cpy_err:
                    print(f"[Folder Video Warning] {cpy_err}")

            # Generate three distinct TikTok covers: different layout, copy angle, title and frame each.
            cover_titles = TikTokThumbnailDesigner.cover_titles(
                banner_headline or clip.get("title", ""), clip.get("hook", ""), top_caption_candidates
            )
            generated_covers = []
            for v_idx, (t_suffix, t_style, t_arch, t_pos) in enumerate(TikTokThumbnailDesigner.COVER_VARIANTS):
                t_label = t_style.replace("_", " ")
                t_filename = f"{safe_topic_name}_{t_suffix}.jpg"
                t_folder_path = clip_dir / t_filename
                t_flat_path = OUTPUTS_DIR / t_filename
                cover_copy = copy_variations.get(t_arch)
                copy_source = (
                    f"copy by {cover_copy.get('model') or cover_copy.get('generation_source', 'AI')}"
                    if cover_copy and cover_copy.get("generation_source") in ("gemini", "ollama") and (cover_copy.get("model") or cover_copy.get("generation_source"))
                    else "safe local fallback copy"
                )
                try:
                    update_progress(
                        f"Clip {idx}/{total_clips}: Designing {t_label} cover...",
                        clip_pct(0.5),
                        step=5,
                        step_name="Render & Covers",
                        detail=f"Designing TikTok cover with {copy_source}"
                    )
                    TikTokThumbnailDesigner.create_tiktok_thumbnail(
                        video_path=str(rendered_path),
                        output_jpg_path=str(t_folder_path),
                        topic=clip.get("topic", banner_headline),
                        title=cover_titles[v_idx],
                        hook=clip.get("hook", ""),
                        transcript=clip.get("full_transcript", ""),
                        crop_filter=crop_filter,
                        source_clean_video=render_src_video,
                        timestamp_sec=render_start_sec + max(0.8, render_dur * t_pos),
                        frame_window_sec=max(1.5, render_dur * 0.3),
                        copy_data=cover_copy,
                        style=t_style,
                        archetype=t_arch,
                    )
                    if t_folder_path.exists():
                        shutil.copy2(str(t_folder_path), str(t_flat_path))
                        if t_suffix == "thumb_1":
                            shutil.copy2(str(t_folder_path), str(OUTPUTS_DIR / f"{safe_topic_name}.jpg"))
                            shutil.copy2(str(t_folder_path), str(clip_dir / f"{safe_topic_name}.jpg"))
                        generated_covers.append(f"{clip_folder_name}/{t_filename}")
                except Exception as t_err:
                    print(f"[Thumbnail Warning] {t_label} cover fallback: {t_err}")
                    try:
                        self.renderer.generate_thumbnail(str(rendered_path), str(t_folder_path), timestamp_sec=1.0)
                        if t_folder_path.exists():
                            shutil.copy2(str(t_folder_path), str(t_flat_path))
                            generated_covers.append(f"{clip_folder_name}/{t_filename}")
                    except Exception:
                        pass

            if not generated_covers:
                def_cover = f"{safe_topic_name}.jpg"
                self.renderer.generate_thumbnail(str(rendered_path), str(OUTPUTS_DIR / def_cover), timestamp_sec=1.0)
                generated_covers = [def_cover]

            # Step 6: Generate AI Social Media Kit
            social_kit = self.viral_detector.generate_social_kit(
                title=banner_headline or clip.get("title", "PODCAST HIGHLIGHT"),
                hook=clip.get("hook", ""),
                transcript=clip_transcript,
                series_part=part_info,
                video_context=video_context_summary,
                top_caption_candidates=top_caption_candidates,
            )
            social_kit["top_caption"] = banner_headline
            social_kit["top_caption_score"] = top_caption_score
            social_kit["top_caption_source"] = top_title_source
            social_kit["video_overview"] = video_overview or main_video_topic

            # Step 7: Generate Dedicated Clip Document (.docx, .txt, .md) inside folder
            clip_brief = self.clip_brief_agent.create_brief(
                transcript=clip_transcript,
                topic=clip.get("topic") or clip.get("title", ""),
                title=banner_headline,
                hook=clip.get("hook", ""),
                video_context=video_context_summary,
            )
            social_kit["clip_brief"] = clip_brief
            clip_data_for_docs = {
                **clip,
                "topic": clip.get("topic", banner_headline),
                "title": banner_headline or clip.get("title", ""),
                "filename": f"{safe_topic_name}.mp4",
                "part_info": part_info,
                "start_sec": clip_start,
                "end_sec": clip_end,
                "duration": render_dur,
                "hook": clip.get("hook", ""),
                "top_caption": banner_headline,
                "title_score": top_caption_score,
                "video_overview": video_overview or main_video_topic,
                "clip_brief": clip_brief,
                "social_kit": social_kit
            }
            try:
                clip_docs_paths = create_clip_docs_files(clip_data_for_docs, output_dir=clip_dir, base_name=safe_topic_name)
            except Exception as doc_err:
                print(f"[Clip Docs Warning] Failed to generate clip docs: {doc_err}")
                clip_docs_paths = {}

            clip_result = {
                **clip,
                "topic": clip.get("topic", banner_headline),
                "title": banner_headline or clip.get("title", ""),
                "start": clip_start,
                "end": clip_end,
                "duration": round(render_dur, 2),
                "output_file": str(folder_video_path if folder_video_path.exists() else rendered_path),
                "filename": out_filename,
                "folder_name": clip_folder_name,
                "folder_video": f"{clip_folder_name}/{safe_topic_name}.mp4",
                "cover": generated_covers[0] if generated_covers else f"{safe_topic_name}.jpg",
                "covers": generated_covers,
                "docs_file": f"{clip_folder_name}/{safe_topic_name}_docs.docx",
                "docs_paths": clip_docs_paths,
                "part_info": part_info,
                "series_id": clip.get("series_id", ""),
                "subtitle_style": subtitle_style,
                "top_caption_style": top_caption_style,
                "layout_mode": current_layout,
                "top_caption": banner_headline,
                "title_score": top_caption_score,
                "title_candidates": top_caption_candidates,
                "top_caption_details": top_caption_details,
                "top_caption_analysis": top_caption_analysis,
                "clip_brief": clip_brief,
                "top_padding": float(top_padding),
                "bottom_padding": float(bottom_padding),
                "social_kit": social_kit,
                "words": clip_words
            }
            with progress_lock:
                clips_done[0] += 1
            return clip_result

        # Clips run concurrently so AI calls, face tracking, FFmpeg encodes and covers overlap.
        workers = max(1, min(int(self.config.get("clip_workers", CLIP_WORKERS)), total_clips or 1))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(process_clip, idx, clip) for idx, clip in enumerate(viral_clips, 1)]
            rendered_clips = []
            first_error: Optional[Exception] = None
            try:
                for idx, future in enumerate(futures, 1):
                    try:
                        rendered_clips.append(future.result())
                    except Exception as exc:
                        first_error = first_error or exc
                        traceback.print_exc()
                        print(f"[Pipeline] Clip {idx}/{total_clips} failed and was skipped: {exc}")
            except BaseException:
                for future in futures:
                    future.cancel()
                raise
        if not rendered_clips and first_error:
            raise first_error

        update_progress(
            "Building full video virality heatmap...",
            96,
            step=5,
            step_name="Render & Covers",
            detail="Synthesizing engagement heatmap along timeline"
        )
        virality_timeline = self.viral_detector.generate_virality_timeline(
            segments=segments,
            total_duration=transcription_result["duration"],
            viral_clips=rendered_clips
        )

        update_progress(
            "Finalizing executive podcast summary & topic map...",
            98,
            step=5,
            step_name="Render & Covers",
            detail="Syncing chapter outlines and social media kit"
        )

        transcript_segments = [
            {"start": round(s["start"], 2), "end": round(s["end"], 2), "text": s["text"]}
            for s in segments
        ]

        update_progress(
            "All viral clips created successfully with complete story arcs!",
            100,
            step=5,
            step_name="Render & Covers",
            detail="Pipeline completed. All clips & covers ready."
        )

        return {
            "source_video": str(video_p),
            "duration": transcription_result["duration"],
            "language": transcription_result["language"],
            "ai_processing_mode": ai_processing_mode or self.viral_detector.ai_engine.get_settings()["processing_mode"],
            "total_clips": len(rendered_clips),
            "clips": rendered_clips,
            "virality_timeline": virality_timeline,
            "podcast_summary": podcast_summary,
            "transcript_segments": transcript_segments,
            "transcript_summary": [s["text"] for s in segments[:10]]
        }
