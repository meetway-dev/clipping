import os
import sys

# Compatibility patch for PyAV 19+ with faster-whisper
try:
    import av
    _orig_av_open = av.open
    def _safe_av_open(*args, **kwargs):
        kwargs.pop("metadata_errors", None)
        return _orig_av_open(*args, **kwargs)
    av.open = _safe_av_open
except Exception:
    pass

import html
import uuid
import hashlib
import glob
import shutil
import threading
import io
import re
import zipfile
import json
import time
import math
import subprocess
import cv2
from pathlib import Path
from typing import Dict, Any, Optional, List

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, BackgroundTasks, Body
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool
from starlette.background import BackgroundTask

from core.config import BASE_DIR, UPLOADS_DIR, OUTPUTS_DIR, TEMP_DIR, FFMPEG_PATH, DEFAULT_CONFIG
from core.pipeline import ClipForgePipeline, sanitize_topic_filename, cached_transcribe
from core.clip_hints import parse_clip_notes, hint_requests, merge_scan_clips, snap_hints_to_cues
from core.sentence_aligner import SemanticSentenceAligner
from core.transcriber import AudioTranscriber
from core.viral_detector import ViralDetector
from core.youtube_downloader import YouTubeDownloader
from core.history_manager import HistoryManager
from core import storage_cleanup
from core.editor_project import normalize_editor_project
from core.bgm_manager import BGMManager
from core.subtitles import SubtitleGenerator
from core.renderer import VideoRenderer
from core.face_tracker import SmartFaceTracker
from core.ollama_manager import OllamaManager
from core.clip_brief_agent import ClipBriefAgent
from core.gdrive_manager import GoogleDriveManager
from core.docs_generator import (
    generate_session_docx,
    generate_session_text,
    generate_clip_docx,
    create_clip_docs_files
)
from core.thumbnail_designer import TikTokThumbnailDesigner
from core.ai_engine import AIEngineError, MultiModelAIEngine, PROCESSING_MODES
from core.config import QUIZ_DIR
from core.audio_enhancer import MediaEnhancer
from core.quiz.parser import parse_quiz_text, validate_quiz
from core.quiz.cleaner import clean_quiz_text
from core.quiz.generator import generate_quiz, fact_check as quiz_fact_check, replace_used as quiz_replace_used, detect_category as quiz_detect_category, add_more as quiz_add_more, fix_questions as quiz_fix_questions, topic_words as quiz_topic_words, LEVELS as QUIZ_GEN_LEVELS, MAX_COUNT as QUIZ_GEN_MAX
from core.quiz.oddone import generate as generate_odd_one_out, CHARSETS as ODD_ONE_SETS, SIZES as ODD_ONE_SIZES, MAX_PUZZLES as ODD_ONE_MAX
from core.quiz.wordguess import generate as generate_word_guess, CATEGORIES as WORD_CATEGORIES, HIDE as WORD_LEVELS, MAX_WORDS as WORD_MAX
from core.quiz.mathquiz import generate as generate_math_quiz, LADDER as MATH_LEVELS, MAX_QUESTIONS as MATH_MAX
from core.quiz import stickman as quiz_stickman
from core.quiz import explain_style as quiz_explain
from core.quiz import used as quiz_used
from core.quiz import defaults as quiz_defaults
from core.quiz import copydeck as quiz_copydeck
from core.quiz.timeline import (
    FORMATS as QUIZ_FORMATS, SPLIT_COPY as QUIZ_SPLIT_COPY, RESOLUTIONS as QUIZ_RESOLUTIONS, FPS_CHOICES as QUIZ_FPS, TIMER_POSITIONS,
    THUMBNAIL_FONTS as QUIZ_THUMB_FONTS, THUMBNAIL_OUTLINES as QUIZ_THUMB_OUTLINES,
    build_timeline as build_quiz_timeline, frame_size as quiz_frame_size, normalize_settings as normalize_quiz_settings,
)
from core.quiz.templates import list_templates, get_template as get_quiz_template, COUNTDOWN_STYLES, REVEAL_STYLES, TRANSITION_STYLES
from core.quiz import publish as quiz_publish
from core.quiz.riddles import RIDDLES, PACK_VERSION as RIDDLE_PACK_VERSION
from core.quiz.wordtemplates import WORD_TEMPLATES, WORD_SAMPLE, PACK_VERSION as WORD_PACK_VERSION, word_templates
from core.quiz.listtemplates import LIST_TEMPLATES, LIST_SAMPLE, PACK_VERSION as LIST_PACK_VERSION, list_templates as quiz_list_templates
from core.quiz.mathtemplates import MATH_TEMPLATES, MATH_SAMPLE, PACK_VERSION as MATH_PACK_VERSION, math_templates
from core.quiz import creators as quiz_creators
from core.quiz.composer import QuizComposer
from core.quiz.render import (
    cleanup as quiz_render_cleanup, kill_tree as kill_quiz_render, missing_answers as quiz_missing_answers,
    start_process as start_quiz_render_process,
)
from core.quiz.thumbnail import ai_copy as quiz_thumbnail_copy, render_thumbnail as render_quiz_thumbnail, LAYOUTS as QUIZ_THUMB_LAYOUTS, STYLES as QUIZ_THUMB_STYLES, EFFECTS as QUIZ_THUMB_EFFECTS
from core.visual_style import rgb_to_hex
from core.quiz.hooks import ai_hook as quiz_ai_hook, batch_quiz as quiz_batch
from core.quiz.tts import list_voices as list_quiz_voices, preview as preview_quiz_voice, voice_warning as quiz_voice_warning, warm as warm_quiz_voice
from core.quiz import visuals as quiz_visuals
from core.quiz.batch import BatchManager, BatchCancelled
from core.metaphor import MetaphorRenderer, SCENES as METAPHOR_SCENES, DEFAULT_SPEC as METAPHOR_DEFAULTS, DURATION as METAPHOR_DURATION, normalize_spec as normalize_metaphor_spec, write_script as write_metaphor_script
from core.metaphor import PALETTES as METAPHOR_PALETTES, PARTICLES as METAPHOR_PARTICLES, CAMERAS as METAPHOR_CAMERAS, FPS_OPTIONS as METAPHOR_FPS, preview_jpeg as metaphor_preview_jpeg, scene_thumb as metaphor_scene_thumb
from core.config import METAPHOR_DIR
from core.image_studio import ImageStudio

# Initialize FastAPI Application
app = FastAPI(title="Hookline Studio", version="1.1.0")

@app.on_event("startup")
async def startup_event():
    """Start local Ollama if needed, then load the largest installed chat model."""
    def _bg_check():
        engine = MultiModelAIEngine.get_instance()
        try:
            engine.ensure_ollama_running()
            primary = engine.initialize_primary_model()
            status = engine.get_status(refresh=True)
            print(
                f"[Ollama] Startup model loaded: {primary} "
                f"(connected: {status.get('connected')})"
            )
        except AIEngineError as exc:
            print(f"[Ollama] Startup model initialization notice: {exc}")
    threading.Thread(target=_bg_check, daemon=True).start()
    ImageStudio.get().start_background()


@app.on_event("shutdown")
async def shutdown_event():
    ImageStudio.get().stop()


@app.get("/api/image-studio/status")
async def image_studio_status():
    return await run_in_threadpool(ImageStudio.get().status)

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:8000", "http://localhost:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount Static Directories
STATIC_DIR = BASE_DIR / "web" / "static"
TEMPLATES_DIR = BASE_DIR / "web" / "templates"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# In-Memory Jobs Tracker
JOBS: Dict[str, Dict[str, Any]] = {}
EDITOR_RENDER_JOBS: Dict[str, Dict[str, Any]] = {}
EDITOR_RENDER_JOBS_LOCK = threading.Lock()
SOURCE_FETCH_JOBS: Dict[str, Dict[str, Any]] = {}
SOURCE_FETCH_JOBS_LOCK = threading.Lock()
SCAN_JOBS: Dict[str, Dict[str, Any]] = {}
SCAN_JOBS_LOCK = threading.Lock()


def _set_source_fetch_job(job_id: str, **updates):
    with SOURCE_FETCH_JOBS_LOCK:
        job = SOURCE_FETCH_JOBS.get(job_id)
        if job:
            job.update(updates)


def _run_source_fetch_job(
    job_id: str,
    youtube_url: Optional[str],
    uploaded_path: Optional[str],
    source_identifier: str,
    source_title: str,
    thumbnail_url: str = "",
    studio_settings: Optional[Dict[str, Any]] = None
):
    working_dir = None
    try:
        _set_source_fetch_job(
            job_id, status="running", progress=2, stage="Preparing source",
            detail="Validating the video before adding it to Studio."
        )
        video_path = uploaded_path
        title = source_title
        if youtube_url:
            info = {}
            if not title or not thumbnail_url:
                _set_source_fetch_job(
                    job_id, progress=3, stage="Checking video",
                    detail="Reading the YouTube title and video details."
                )
                info = YouTubeDownloader.get_info(youtube_url)
            title = title or info.get("title") or "YouTube video"
            thumbnail_url = thumbnail_url or info.get("thumbnail") or ""
            working_dir = UPLOADS_DIR / f"source_{job_id}"
            working_dir.mkdir(parents=True, exist_ok=True)

            def on_download_progress(detail: str, progress: float):
                _set_source_fetch_job(
                    job_id,
                    progress=round(8 + max(0, min(100, progress)) * 0.82, 1),
                    stage="Downloading video",
                    detail=detail
                )

            video_path = str(YouTubeDownloader.download(
                youtube_url, output_dir=working_dir, progress_cb=on_download_progress
            ))
        if not video_path or not Path(video_path).is_file():
            raise FileNotFoundError("The fetched video could not be found.")

        _set_source_fetch_job(
            job_id, progress=92, stage="Reading video",
            detail="Checking duration and preparing your custom-edit project."
        )
        capture = cv2.VideoCapture(str(video_path))
        try:
            fps = capture.get(cv2.CAP_PROP_FPS) or 0
            frame_count = capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0
            duration = round(frame_count / fps, 2) if fps > 0 else 0
            is_open = capture.isOpened()
        finally:
            capture.release()
        if not is_open or duration <= 0:
            raise ValueError("This file does not contain a readable video track.")

        HistoryManager.save_project_with_clips(
            project_id=job_id,
            title=title or Path(video_path).stem,
            source_type="youtube" if youtube_url else "upload",
            source_identifier=youtube_url or source_identifier,
            thumbnail_url=thumbnail_url,
            duration=duration,
            clips=[],
            source_video=video_path,
            transcript_segments=[]
        )
        if studio_settings:
            editor_project = normalize_editor_project({
                "schemaVersion": 2,
                "mode": "individual",
                "fps": 30,
                "settings": studio_settings,
                "clips": []
            }, duration)
            if not HistoryManager.save_editor_project(job_id, editor_project, title):
                raise RuntimeError("The source was fetched, but its Studio Settings could not be saved.")
        _set_source_fetch_job(
            job_id, status="completed", progress=100, stage="Video ready",
            detail="Your source is ready to edit.",
            result={"project_id": job_id, "title": title or Path(video_path).stem, "duration": duration}
        )
    except Exception as exc:
        failure_detail = str(exc)
        if uploaded_path and Path(uploaded_path).is_file():
            try:
                Path(uploaded_path).unlink()
            except OSError as cleanup_exc:
                failure_detail += f" (could not remove incomplete upload: {cleanup_exc})"
        if working_dir and working_dir.exists():
            try:
                shutil.rmtree(working_dir)
            except OSError as cleanup_exc:
                failure_detail += f" (could not remove temporary download: {cleanup_exc})"
        _set_source_fetch_job(
            job_id, status="failed", stage="Fetch failed", error=failure_detail, detail=failure_detail
        )


def _set_editor_render_progress(job_id: Optional[str], progress: float, stage: str, detail: str = ""):
    if not job_id:
        return
    with EDITOR_RENDER_JOBS_LOCK:
        job = EDITOR_RENDER_JOBS.get(job_id)
        if job and job["status"] == "running":
            progress = max(progress, job.get("progress", 0))
            job.update({
                "progress": max(0, min(100, round(progress, 1))),
                "stage": stage,
                "detail": detail
            })


def _run_editor_render_job(job_id: str, project_id: str, payload: Dict[str, Any]):
    try:
        with EDITOR_RENDER_JOBS_LOCK:
            EDITOR_RENDER_JOBS[job_id].update({
                "status": "running",
                "stage": "Preparing render",
                "detail": "Checking project and source video",
                "progress": 2
            })
        result = apply_timeline_edits(project_id, payload)
        output_root = OUTPUTS_DIR.resolve()
        clip_files = []
        for clip in result.get("clips", []):
            output_path = Path(clip.get("output_file") or "").resolve()
            try:
                relative_path = output_path.relative_to(output_root).as_posix()
            except ValueError:
                raise RuntimeError("A rendered clip is outside the output directory.") from None
            clip_files.append({
                "id": clip.get("id"),
                "title": clip.get("title"),
                "url": f"/media/{relative_path}"
            })
        job_result = {
            "status": result.get("status"),
            "clip_files": clip_files,
            "sequence_url": result.get("sequence_url")
        }
        with EDITOR_RENDER_JOBS_LOCK:
            EDITOR_RENDER_JOBS[job_id].update({
                "status": "completed",
                "progress": 100,
                "stage": "Complete",
                "detail": f"Rendered {len(result.get('clips', []))} clips successfully",
                "result": job_result
            })
    except HTTPException as exc:
        error = exc.detail if isinstance(exc.detail, str) else json.dumps(exc.detail, ensure_ascii=False)
        with EDITOR_RENDER_JOBS_LOCK:
            EDITOR_RENDER_JOBS[job_id].update({
                "status": "failed",
                "stage": "Render failed",
                "detail": error,
                "error": error
            })
    except Exception as exc:
        print(f"[Editor Render Job {job_id}] {type(exc).__name__}: {exc}")
        with EDITOR_RENDER_JOBS_LOCK:
            EDITOR_RENDER_JOBS[job_id].update({
                "status": "failed",
                "stage": "Render failed",
                "detail": str(exc) or type(exc).__name__,
                "error": f"{type(exc).__name__}: {exc}"
            })


def _run_custom_extract_job(job_id: str, payload: Dict[str, Any]):
    try:
        with EDITOR_RENDER_JOBS_LOCK:
            EDITOR_RENDER_JOBS[job_id].update({
                "status": "running",
                "stage": "Preparing chapter",
                "detail": "Checking project and source video",
                "progress": 2
            })
        result = extract_custom_clip(payload)
        clip = result.get("clip") or {}
        with EDITOR_RENDER_JOBS_LOCK:
            EDITOR_RENDER_JOBS[job_id].update({
                "status": "completed",
                "progress": 100,
                "stage": "Chapter clip ready",
                "detail": f'Added "{clip.get("title", "Chapter clip")}" to the project',
                "result": {"status": result.get("status"), "clip_id": clip.get("id")}
            })
    except HTTPException as exc:
        error = exc.detail if isinstance(exc.detail, str) else json.dumps(exc.detail, ensure_ascii=False)
        with EDITOR_RENDER_JOBS_LOCK:
            EDITOR_RENDER_JOBS[job_id].update({
                "status": "failed",
                "stage": "Chapter extraction failed",
                "detail": error,
                "error": error
            })
    except Exception as exc:
        print(f"[Chapter Extract Job {job_id}] {type(exc).__name__}: {exc}")
        with EDITOR_RENDER_JOBS_LOCK:
            EDITOR_RENDER_JOBS[job_id].update({
                "status": "failed",
                "stage": "Chapter extraction failed",
                "detail": str(exc) or type(exc).__name__,
                "error": f"{type(exc).__name__}: {exc}"
            })


def _public_editor_render_job(job: Dict[str, Any]) -> Dict[str, Any]:
    result = job.get("result")
    return {
        "job_id": job["job_id"],
        "project_id": job["project_id"],
        "kind": job.get("kind", "timeline_render"),
        "status": job["status"],
        "progress": job["progress"],
        "stage": job["stage"],
        "detail": job.get("detail", ""),
        "error": job.get("error"),
        "result": result
    }


def _concat_editor_sequence(rendered_clips: List[Dict[str, Any]], progress_job_id: Optional[str] = None) -> str:
    if not rendered_clips:
        raise RuntimeError("No rendered clips are available to assemble.")

    output_root = OUTPUTS_DIR.resolve()
    clip_paths = []
    for clip in rendered_clips:
        path = Path(clip.get("output_file") or "").resolve()
        try:
            path.relative_to(output_root)
        except ValueError:
            raise RuntimeError("A rendered clip is outside the output directory.") from None
        if not path.is_file():
            raise RuntimeError(f"Rendered clip is missing: {path.name}")
        clip_paths.append(path)

    token = uuid.uuid4().hex
    manifest_path = TEMP_DIR / f"{token}_sequence.txt"
    partial_path = OUTPUTS_DIR / f"{token}_sequence.partial.mp4"
    output_path = OUTPUTS_DIR / f"{token}_sequence.mp4"
    try:
        lines = []
        for path in clip_paths:
            escaped = path.as_posix().replace("'", "'\\''")
            lines.append(f"file '{escaped}'")
        manifest_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        _set_editor_render_progress(
            progress_job_id, 96, "Assembling sequence",
            f"Joining {len(clip_paths)} rendered clips without re-encoding."
        )
        result = subprocess.run(
            [
                FFMPEG_PATH, "-y", "-f", "concat", "-safe", "0",
                "-i", str(manifest_path), "-c", "copy", "-movflags", "+faststart",
                str(partial_path)
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace"
        )
        if result.returncode != 0:
            details = (result.stdout or "").strip()[-1600:]
            raise RuntimeError(f"FFmpeg could not assemble the sequence: {details}")
        if not partial_path.is_file() or partial_path.stat().st_size == 0:
            raise RuntimeError("FFmpeg completed without creating a sequence file.")
        os.replace(str(partial_path), str(output_path))
        return output_path.name
    finally:
        for temporary_path in (manifest_path, partial_path):
            if temporary_path.exists():
                temporary_path.unlink()

@app.get("/", response_class=HTMLResponse)
@app.get("/app", response_class=HTMLResponse)
@app.get("/app/{rest:path}", response_class=HTMLResponse)
def serve_index(rest: Optional[str] = None):
    index_file = TEMPLATES_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="Template not found")
    return HTMLResponse(
        content=index_file.read_text(encoding="utf-8"),
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0"
        }
    )

def _safe_child(base: Path, name: str) -> Optional[Path]:
    root = base.resolve()
    p = (root / name).resolve()
    return p if p.is_relative_to(root) else None

@app.get("/brand/{name}")
def serve_brand_asset(name: str):
    p = _safe_child(STATIC_DIR / "brand", name)
    if p and p.is_file():
        return FileResponse(p)
    raise HTTPException(status_code=404, detail="Brand asset not found")

@app.get("/assets/{name}")
def serve_static_asset(name: str):
    p = _safe_child(STATIC_DIR, name)
    if p and p.is_file():
        return FileResponse(p)
    raise HTTPException(status_code=404, detail="Asset not found")

@app.get("/api/status")
def get_peakcut_status():
    ai_payload = get_ai_config()
    return {
        "user": {"name": "Studio Director", "role": "admin", "is_admin": True},
        "ai": ai_payload,
        "styles": {
            "bounce": "Bounce Word",
            "hype": "MrBeast (Hype)",
            "clean": "Modern Clean",
            "neon_glow": "Neon Glow"
        },
        "layouts": {
            "blur": "Blurred fill",
            "crop": "Fill screen",
            "split": "Split screen (Host/Guest)",
            "gameplay": "Active speaker tracking"
        },
        "speech": {
            "en": {"label": "English", "state": "ready", "size_mb": 480}
        },
        "no_ffmpeg": False
    }

@app.get("/api/sync")
def sync_peakcut_data():
    projects = HistoryManager.get_all_projects(light=True)

    formatted_jobs = []
    # Add active in-memory running or failed jobs first
    for jid, job in JOBS.items():
        if job.get("status") in ("queued", "running"):
            formatted_jobs.append({
                "id": jid,
                "title": job.get("options", {}).get("original_title", "Processing Video"),
                "duration": 0,
                "thumbnail_url": "",
                "status": job.get("status", "running"),
                "stage": job.get("status_message", "Processing..."),
                "progress": (job.get("progress", 0) / 100.0),
                "step_index": job.get("step_index", 1),
                "step_name": job.get("step_name", "Transcribe"),
                "step_detail": job.get("step_detail", job.get("status_message", "")),
                "clips": []
            })
        elif job.get("status") == "failed":
            formatted_jobs.append({
                "id": jid,
                "title": job.get("options", {}).get("original_title", "Video Clipping Failed"),
                "duration": 0,
                "thumbnail_url": "",
                "status": "failed",
                "stage": job.get("status_message") or job.get("error") or "Failed to process video",
                "progress": 0,
                "error": job.get("error", "Error processing video"),
                "clips": []
            })

    # Add finished projects from persistent DB
    for p in projects:
        if any(fj["id"] == p["id"] for fj in formatted_jobs):
            continue

        clips_formatted = []
        for c in p.get("clips", []):
            fn = c.get("filename", "")
            cover_name = c.get("cover") or (Path(fn).with_suffix(".jpg").name if fn else "")
            covers = c.get("covers") or ([cover_name] if cover_name else [])
            folder_name = c.get("folder_name") or ""
            clips_formatted.append({
                "id": c.get("id"),
                "project_id": p.get("id"),
                "filename": fn,
                "cover": cover_name,
                "covers": covers,
                "folder_name": folder_name,
                "title": c.get("title", ""),
                "hook": c.get("hook", ""),
                "virality_score": c.get("virality_score", 90),
                "score": c.get("virality_score", 90),
                "start": c.get("start_sec", 0),
                "end": c.get("end_sec", 30),
                "duration": c.get("duration", 30),
                "status": "done",
                "subtitle_style": c.get("subtitle_style", "hormozi"),
                "layout_mode": c.get("layout_mode", "speaker_focus"),
                "top_padding": float(c.get("top_padding") or 0.0),
                "bottom_padding": float(c.get("bottom_padding") or 0.0),
                "model_provenance": c.get("model_provenance"),
                "social_kit": c.get("social_kit", {}),
                "output_file": str(OUTPUTS_DIR / fn) if fn else ""
            })

        formatted_jobs.append({
            "id": p.get("id"),
            "title": p.get("title", "Podcast Episode"),
            "duration": p.get("duration", 0),
            "thumbnail_url": p.get("thumbnail_url", ""),
            "status": "done",
            "stage": "Finished",
            "progress": 1.0,
            "clips": clips_formatted,
            "podcast_summary": p.get("podcast_summary"),
            "has_transcript": p.get("has_transcript", False)
        })

    ai_payload = get_ai_config()
    return {
        "v": str(int(time.time())),
        "jobs": formatted_jobs,
        "creators": [{"id": "all", "name": "Main Studio", "channel": ""}],
        "accounts": [],
        "ai": ai_payload
    }

@app.get("/api/preview")
def preview_video_link(url: str):
    url = url.strip()
    if not url:
        raise HTTPException(status_code=400, detail="URL is required")
    try:
        info = YouTubeDownloader.get_info(url)
        return {
            "title": info.get("title", "Video"),
            "uploader": info.get("channel", "YouTube"),
            "duration": info.get("duration", 0),
            "thumb": info.get("thumbnail", "")
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

def _resolve_video_source(source: Optional[str]) -> Optional[Path]:
    """Helper to resolve a video source path from ID, filename, or candidate pool."""
    if source and source.strip():
        s = source.strip()
        p = Path(s)
        if p.exists() and p.is_file():
            return p
        # Check project ID
        proj = HistoryManager.get_project_by_id(s)
        if proj and proj.get("source_video"):
            project_source = Path(proj["source_video"])
            if project_source.is_file():
                return project_source
        # Check directory candidates
        for v_dir in [UPLOADS_DIR, TEMP_DIR, OUTPUTS_DIR]:
            candidate = v_dir / s
            if candidate.exists() and candidate.is_file():
                return candidate
            if not s.lower().endswith(".mp4"):
                cand_mp4 = v_dir / f"{s}.mp4"
                if cand_mp4.exists() and cand_mp4.is_file():
                    return cand_mp4
        if len(s) >= 8:
            for v_dir in [UPLOADS_DIR, TEMP_DIR]:
                project_matches = list(v_dir.glob(f"*{glob.escape(s[:8])}*.mp4"))
                for match in project_matches:
                    if match.is_file():
                        return match
        return None

    # Fallback to any available video in uploads or temp
    for v_dir in [UPLOADS_DIR, TEMP_DIR]:
        all_vids = list(v_dir.glob("*.mp4"))
        if all_vids:
            all_vids.sort(key=lambda f: f.stat().st_mtime, reverse=True)
            return all_vids[0]
    return None

@app.post("/api/preview/upload_draft")
def upload_draft_video(file: UploadFile = File(...)):
    """Uploads a draft video file or snippet to generate instant server layout previews."""
    try:
        suffix = Path(file.filename).suffix or ".mp4"
        draft_name = f"draft_{int(time.time())}{suffix}"
        draft_path = TEMP_DIR / draft_name
        draft_path.parent.mkdir(parents=True, exist_ok=True)
        with open(draft_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        cap = cv2.VideoCapture(str(draft_path))
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 1920
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 1080
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
        dur = round(frames / fps, 2) if fps > 0 else 0.0
        cap.release()

        return {
            "status": "success",
            "draft_name": draft_name,
            "width": w,
            "height": h,
            "duration": dur,
            "url": f"/media/temp/{draft_name}"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/custom-sources/fetch", status_code=202)
def fetch_custom_source(
    file: Optional[UploadFile] = File(None),
    youtube_url: Optional[str] = Form(None),
    source_title: Optional[str] = Form(None),
    thumbnail_url: Optional[str] = Form(None),
    studio_settings: Optional[str] = Form(None)
):
    """Fetches a source video without running the AI clipping pipeline."""
    has_file = file is not None and bool(file.filename)
    yt_url = youtube_url.strip() if youtube_url else ""
    if has_file == bool(yt_url):
        raise HTTPException(status_code=400, detail="Provide either a video file or a YouTube link.")
    if yt_url and not YouTubeDownloader.is_valid_url(yt_url):
        raise HTTPException(status_code=400, detail="Please provide a valid YouTube video link.")
    parsed_studio_settings: Dict[str, Any] = {}
    if studio_settings:
        try:
            parsed_settings = json.loads(studio_settings)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail="studio_settings must be valid JSON.") from exc
        if not isinstance(parsed_settings, dict):
            raise HTTPException(status_code=400, detail="studio_settings must be an object.")
        parsed_studio_settings = parsed_settings

    job_id = str(uuid.uuid4())
    uploaded_path = None
    source_identifier = ""
    title = (source_title or "").strip()
    if has_file:
        suffix = Path(file.filename).suffix.lower()
        if suffix not in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".flv", ".wmv"}:
            raise HTTPException(status_code=400, detail=f"Unsupported video format {suffix or '(none)'}")
        source_identifier = Path(file.filename).name
        title = Path(title or source_identifier).stem
        uploaded_path = str(UPLOADS_DIR / f"custom_{job_id}{suffix}")
        try:
            with open(uploaded_path, "wb") as buffer:
                shutil.copyfileobj(file.file, buffer)
        except Exception as exc:
            detail = f"Could not save uploaded video: {exc}"
            if Path(uploaded_path).is_file():
                try:
                    Path(uploaded_path).unlink()
                except OSError as cleanup_exc:
                    detail += f" (could not remove incomplete upload: {cleanup_exc})"
            raise HTTPException(status_code=500, detail=detail)

    with SOURCE_FETCH_JOBS_LOCK:
        SOURCE_FETCH_JOBS[job_id] = {
            "job_id": job_id,
            "status": "queued",
            "progress": 0,
            "stage": "Queued",
            "detail": "Waiting for the fetch worker.",
            "error": None,
            "result": None
        }

    threading.Thread(
        target=_run_source_fetch_job,
        args=(
            job_id, yt_url or None, uploaded_path, source_identifier, title,
            thumbnail_url or "", parsed_studio_settings
        ),
        daemon=True
    ).start()
    return {"job_id": job_id, "status": "queued"}

@app.get("/api/source-fetch-jobs/{job_id}")
def get_source_fetch_job(job_id: str):
    with SOURCE_FETCH_JOBS_LOCK:
        job = SOURCE_FETCH_JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Source fetch job not found")
        return dict(job)

@app.get("/api/preview/layout_frame")
def preview_layout_frame(
    source: Optional[str] = None,
    time_sec: float = 5.0,
    layout: str = "speaker_focus",
    top_padding: float = 0.0,
    bottom_padding: float = 0.0,
    canvas_bg: str = "solid_black",
    banner_text: Optional[str] = None,
    show_banner: bool = True,
    subtitle_style: str = "hormozi",
    caption_text: Optional[str] = None,
    show_caption: bool = True,
    caption_font_size: Optional[int] = None,
    caption_bottom_margin: Optional[int] = None,
    headline_top_margin: Optional[int] = None,
    top_caption_style: str = "editorial_glass",
    caption_overrides: Optional[str] = None
):
    """
    Renders a 1080x1920 frame showing the TikTok-style 9:16 layout,
    safe area top/bottom padding, active video framing, topic headline banner, and kinetic subtitles.
    """
    v_path = _resolve_video_source(source)
    if not v_path or not v_path.exists():
        raise HTTPException(status_code=404, detail="No video source found for preview.")

    top_padding = max(0.0, min(45.0, float(top_padding)))
    bottom_padding = max(0.0, min(45.0, float(bottom_padding)))

    lead = min(0.5, max(0.0, time_sec))
    seek_start = time_sec - lead
    tracker = SmartFaceTracker()
    crop_filter, actual_layout = tracker.build_layout_filter(
        video_path=str(v_path),
        start_sec=seek_start,
        duration=2.0,
        layout_mode=layout,
        top_padding=top_padding,
        bottom_padding=bottom_padding,
        canvas_bg=canvas_bg,
        target_w=1080,
        target_h=1920,
        enable_hook_zoom=False
    )

    filter_args = []
    ass_path = None
    if show_banner or show_caption:
        ass_path = TEMP_DIR / f"prev_{uuid.uuid4().hex[:8]}.ass"
        headline_title = (
            banner_text
            if (banner_text and banner_text.strip())
            else "Deep sleep clears brain waste"
        )
        cap_words = []
        if show_caption:
            sample_phrase = caption_text if (caption_text and caption_text.strip()) else "STOP SCROLLING AND LISTEN"
            tokens = sample_phrase.split()
            # Spread the sample words across the 2s preview window so the frame
            # at time_sec actually lands on a caption batch instead of an empty gap.
            span = 1.6
            step = span / max(1, len(tokens))
            for i, w in enumerate(tokens):
                w_start = time_sec + i * step
                cap_words.append({"word": w, "start": w_start, "end": w_start + step * 0.95})

        SubtitleGenerator.create_ass_file(
            words=cap_words,
            output_path=ass_path,
            style_key=subtitle_style,
            words_per_batch=3,
            clip_start_offset=seek_start,
            clip_duration=2.0,
            topic_headline=headline_title if show_banner else "",
            show_headline_banner=show_banner,
            enable_auto_emojis=True,
            layout_mode=actual_layout,
            top_padding=top_padding,
            bottom_padding=bottom_padding,
            caption_font_size=caption_font_size,
            caption_bottom_margin=caption_bottom_margin,
            headline_top_margin=headline_top_margin,
            top_caption_style=top_caption_style,
            caption_overrides=caption_overrides
        )

        if "[outv]" in crop_filter:
            full_filter = crop_filter.replace("[outv]", f"[base];[base]{SubtitleGenerator.ass_filter(ass_path)}[outv]")
            filter_args = ["-filter_complex", full_filter, "-map", "[outv]"]
        else:
            full_filter = f"{crop_filter},{SubtitleGenerator.ass_filter(ass_path)}"
            filter_args = ["-vf", full_filter]
    else:
        if "[outv]" in crop_filter:
            filter_args = ["-filter_complex", crop_filter, "-map", "[outv]"]
        else:
            filter_args = ["-vf", crop_filter]

    out_jpg = TEMP_DIR / f"frame_{uuid.uuid4().hex[:8]}.jpg"
    cmd = [
        FFMPEG_PATH, "-y",
        "-ss", f"{seek_start:.3f}",
        "-i", str(v_path),
        *filter_args,
        "-ss", f"{lead + 0.3:.3f}",
        "-vframes", "1",
        "-f", "image2",
        "-c:v", "mjpeg",
        "-q:v", "2",
        str(out_jpg)
    ]
    try:
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=8)
        if res.returncode != 0 or not out_jpg.exists():
            print(f"[Preview Frame Error] FFmpeg stderr: {res.stderr[:400]}")
            raise HTTPException(status_code=500, detail="Failed to render preview frame.")

        data = out_jpg.read_bytes()
        try:
            out_jpg.unlink(missing_ok=True)
            if ass_path and ass_path.exists():
                ass_path.unlink(missing_ok=True)
        except Exception:
            pass
        return Response(content=data, media_type="image/jpeg")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/media/{name}")
def serve_flat_media(name: str):
    """Serve a file directly from a flat output/temporary directory."""
    if "/" in name or "\\" in name:
        raise HTTPException(status_code=400, detail="Invalid media filename")

    for directory in [OUTPUTS_DIR, TEMP_DIR, UPLOADS_DIR]:
        candidate = _safe_child(directory, name)
        if candidate and candidate.is_file():
            if candidate.suffix.lower() in (".jpg", ".jpeg", ".png"):
                return FileResponse(candidate, media_type="image/jpeg")
            if candidate.suffix.lower() in (".mp4", ".webm", ".mov"):
                return FileResponse(candidate, media_type="video/mp4")
            return FileResponse(candidate)

    raise HTTPException(status_code=404, detail="Media file not found")


@app.get("/media/{jid}/{name:path}")
def serve_media(jid: str, name: str):
    # Resolve file inside OUTPUTS_DIR or topic subfolder
    clean_name = name.lstrip("/")
    if not all(_safe_child(d, clean_name) for d in (OUTPUTS_DIR, UPLOADS_DIR, TEMP_DIR)):
        raise HTTPException(status_code=404, detail="Media file not found")
    target_path = OUTPUTS_DIR / clean_name
    if not target_path.exists():
        fname_only = Path(clean_name).name
        candidates = list(OUTPUTS_DIR.rglob(fname_only))
        if candidates:
            target_path = candidates[0]

    # Handle image thumbnails (.jpg, .jpeg, .png)
    if clean_name.lower().endswith((".jpg", ".jpeg", ".png")):
        if target_path.exists():
            return FileResponse(target_path, media_type="image/jpeg")
        # On-the-fly TikTok thumbnail cover generation with real speaker body & topic text
        base_video_name = Path(clean_name).stem.split("_thumb_")[0] + ".mp4"
        for v_dir in [OUTPUTS_DIR, UPLOADS_DIR, TEMP_DIR]:
            vid_p = v_dir / base_video_name
            if not vid_p.exists():
                v_cands = list(v_dir.rglob(base_video_name))
                if v_cands:
                    vid_p = v_cands[0]
            if vid_p.exists():
                try:
                    clip_obj = HistoryManager.get_clip_by_filename(base_video_name) or {}
                    topic = clip_obj.get("title") or clip_obj.get("hook") or Path(clean_name).stem.replace("_", " ").title()
                    TikTokThumbnailDesigner.create_tiktok_thumbnail(
                        video_path=str(vid_p),
                        output_jpg_path=str(target_path),
                        topic=topic,
                        title=topic,
                        hook=clip_obj.get("hook", ""),
                        transcript=clip_obj.get("full_transcript", ""),
                        timestamp_sec=1.2
                    )
                    if target_path.exists():
                        return FileResponse(target_path, media_type="image/jpeg")
                except Exception:
                    pass
                try:
                    VideoRenderer().generate_thumbnail(str(vid_p), str(target_path), timestamp_sec=1.0)
                    if target_path.exists():
                        return FileResponse(target_path, media_type="image/jpeg")
                except Exception:
                    pass
        raise HTTPException(status_code=404, detail="Thumbnail not found")

    if target_path.exists():
        return FileResponse(target_path, media_type="video/mp4")
    p_up = UPLOADS_DIR / clean_name
    if p_up.exists():
        return FileResponse(p_up, media_type="video/mp4")
    p_tmp = TEMP_DIR / clean_name
    if p_tmp.exists():
        return FileResponse(p_tmp, media_type="video/mp4")
    raise HTTPException(status_code=404, detail="Media file not found")

@app.post("/api/jobs/{jid}/clips/{cid}/render")
def remake_clip(jid: str, cid: str, payload: Dict[str, Any] = Body(...)):
    start_sec = float(payload.get("start", 0))
    end_sec = float(payload.get("end", start_sec + 30))
    hook_text = payload.get("hook", "")
    style = payload.get("style", "hormozi")
    layout = payload.get("layout", "speaker_focus")
    canvas_top_space = int(payload.get("top_space", payload.get("canvas_top_space", 450)))
    canvas_bg = payload.get("canvas_bg", "solid_black")
    top_padding = float(payload.get("top_padding", payload.get("pad_top", 0.0)))
    bottom_padding = float(payload.get("bottom_padding", payload.get("pad_bottom", 0.0)))
    color_preset = payload.get("color_preset", "none")
    watermark_text = payload.get("watermark", payload.get("watermark_text"))
    watermark_pos = payload.get("watermark_pos", payload.get("watermark_position", "top_right"))
    enable_voice_clarifier = bool(payload.get("voice_clarifier", True))
    pitch_preset = payload.get("pitch_preset", "none")
    custom_pitch = payload.get("custom_pitch")
    custom_tempo = payload.get("custom_tempo")
    top_caption_style = payload.get("top_caption_style", "editorial_glass")
    edited_words = payload.get("words")
    
    proj = HistoryManager.get_project_by_id(jid)
    resolved_source = _resolve_video_source(jid)
    if not resolved_source:
        raise HTTPException(status_code=404, detail="Source video not found")
        
    duration = max(3.0, end_sec - start_sec)
    source_video = str(resolved_source)
    
    # 1. Use user-edited words if provided from the interactive transcript editor
    words = []
    if edited_words and isinstance(edited_words, list) and len(edited_words) > 0:
        words = edited_words
    else:
        # Try to reuse existing precise word timestamps if available
        existing_clip = HistoryManager.get_clip_by_id(cid)
        if existing_clip and existing_clip.get("words"):
            for w in existing_clip["words"]:
                if start_sec <= (float(w.get("start", 0)) + float(w.get("end", 0))) / 2.0 <= end_sec:
                    words.append(w)

    if not words:
        segments = proj.get("transcript_segments", [])
        matching_text = [s.get("text", "") for s in segments if s.get("start", 0) <= end_sec and s.get("end", 0) >= start_sec]
        full_text = " ".join(matching_text) or hook_text or "HIGHLIGHT"
        approx_words = full_text.split()
        w_dur = duration / max(1, len(approx_words))
        for i, w in enumerate(approx_words):
            words.append({"word": w, "start": round(start_sec + i * w_dur, 2), "end": round(start_sec + (i + 0.9) * w_dur, 2)})

    top_pct = max(0.0, min(45.0, float(top_padding))) / 100.0
    bottom_pct = max(0.0, min(45.0, float(bottom_padding))) / 100.0
    if top_pct + bottom_pct > 0.80:
        scale_pad = 0.80 / (top_pct + bottom_pct)
        top_pct *= scale_pad
        bottom_pct *= scale_pad
    has_padding = (top_pct > 0 or bottom_pct > 0)
    top_pad_px = int(round(1920 * top_pct))
    bottom_pad_px = int(round(1920 * bottom_pct))
    available_h = max(100, 1920 - top_pad_px - bottom_pad_px)

    fit_top_space = max(top_pad_px, max(80, min(950, canvas_top_space))) if not has_padding else top_pad_px
    fit_video_h = min(608, available_h)

    tracker = SmartFaceTracker()
    crop_filter, actual_layout = tracker.build_layout_filter(
        video_path=source_video,
        start_sec=start_sec,
        duration=duration,
        layout_mode=layout,
        top_padding=top_padding,
        bottom_padding=bottom_padding,
        canvas_bg=canvas_bg,
        target_w=1080,
        target_h=1920,
        enable_hook_zoom=False,
        canvas_top_space=canvas_top_space
    )

    ass_path = TEMP_DIR / f"reburn_{jid}_{cid}_{int(time.time())}.ass"
    SubtitleGenerator.create_ass_file(
        words=words,
        output_path=ass_path,
        style_key=style,
        words_per_batch=3,
        clip_start_offset=start_sec,
        clip_duration=duration,
        topic_headline=hook_text,
        show_headline_banner=bool(hook_text),
        enable_auto_emojis=True,
        layout_mode=actual_layout,
        top_space=fit_top_space,
        video_h=fit_video_h,
        top_padding=top_padding,
        bottom_padding=bottom_padding,
        top_caption_style=top_caption_style,
        caption_overrides=payload.get("caption_overrides")
    )
    
    renderer = VideoRenderer()
    out_filename = f"reburn_{jid[:8]}_{cid}_{int(time.time())}.mp4"
    rendered_path = renderer.render_clip(
        video_path=source_video,
        start_sec=start_sec,
        duration=duration,
        crop_filter=crop_filter,
        ass_subtitle_path=str(ass_path),
        output_filename=out_filename,
        color_preset=color_preset,
        watermark_text=watermark_text,
        watermark_position=watermark_pos,
        enable_voice_clarifier=enable_voice_clarifier,
        enable_loudnorm=enable_voice_clarifier,
        pitch_preset=pitch_preset,
        custom_pitch=float(custom_pitch) if custom_pitch is not None else None,
        custom_tempo=float(custom_tempo) if custom_tempo is not None else None
    )
    
    # Generate three distinct covers: layout, copy angle, title and frame differ.
    thumb_path = OUTPUTS_DIR / f"{Path(out_filename).stem}.jpg"
    topic_val = hook_text or "HIGHLIGHT"
    cover_copies = TikTokThumbnailDesigner.generate_ai_copy_variations(
        topic=topic_val,
        title=topic_val,
        hook=hook_text,
        transcript=" ".join(w.get("word", "") for w in words),
        archetypes=[v[2] for v in TikTokThumbnailDesigner.COVER_VARIANTS],
    )
    cover_titles = TikTokThumbnailDesigner.cover_titles(topic_val, hook_text)
    for v_idx, (suffix, cover_style, cover_arch, cover_pos) in enumerate(TikTokThumbnailDesigner.COVER_VARIANTS):
        cover_variant = OUTPUTS_DIR / f"{Path(out_filename).stem}_{suffix}.jpg"
        cover_copy = cover_copies.get(cover_arch) or {}
        try:
            TikTokThumbnailDesigner.create_tiktok_thumbnail(
                video_path=str(rendered_path),
                output_jpg_path=str(cover_variant),
                topic=topic_val,
                title=cover_titles[v_idx],
                hook=hook_text,
                transcript=" ".join(w.get("word", "") for w in words),
                crop_filter=crop_filter,
                source_clean_video=source_video,
                timestamp_sec=start_sec + max(0.5, duration * cover_pos),
                frame_window_sec=max(1.5, duration * 0.3),
                copy_data=cover_copy,
                style=cover_style,
                archetype=cover_arch,
            )
        except Exception as te:
            print(f"[Thumbnail Warning] Remake {suffix} cover error: {te}")
    first_cover = OUTPUTS_DIR / f"{Path(out_filename).stem}_thumb_1.jpg"
    if first_cover.is_file():
        shutil.copy2(str(first_cover), str(thumb_path))
    generated_cover_names = [
        f"{Path(out_filename).stem}_{suffix}.jpg"
        for suffix, *_ in TikTokThumbnailDesigner.COVER_VARIANTS
        if (OUTPUTS_DIR / f"{Path(out_filename).stem}_{suffix}.jpg").is_file()
    ]

    # Update persistent database so changes are visible immediately
    HistoryManager.update_clip(cid, {
        "filename": out_filename,
        "cover": f"{Path(out_filename).stem}.jpg",
        "covers": generated_cover_names,
        "duration": round(duration, 2),
        "start_sec": start_sec,
        "end_sec": end_sec,
        "hook": hook_text,
        "top_caption": hook_text,
        "top_caption_style": top_caption_style,
        "subtitle_style": style,
        "layout_mode": layout,
        "top_padding": top_padding,
        "bottom_padding": bottom_padding,
        "words": words,
        "output_file": str(rendered_path)
    })
    
    updated_clip = HistoryManager.get_clip_by_id(cid)
    return {"status": "success", "file": out_filename, "clip": updated_clip, "output_file": str(rendered_path)}

@app.delete("/api/jobs/{jid}")
def delete_job(jid: str):
    HistoryManager.delete_project(jid, delete_source=True)
    return {"status": "deleted"}

@app.delete("/api/jobs/{jid}/clips/{cid}")
async def delete_clip(jid: str, cid: str):
    HistoryManager.delete_single_clip(cid)
    return {"status": "deleted"}

def package_clips_into_zip(zf: zipfile.ZipFile, clips: List[Dict[str, Any]], session_title: str = "Hookline Session"):
    """
    Packages clips into a clean multi-folder structure:
    Every clip gets its own dedicated topic folder containing:
    - 1 topic-named video file (.mp4)
    - 2 distinct TikTok covers (_thumb_1 editorial, _thumb_2 key points)
    - 1 clip-specific documentation file (.docx and .txt)
    Plus overall session documentation.
    """
    for i, clip in enumerate(clips, 1):
        raw_topic = clip.get("topic") or clip.get("title") or f"Clip_{i}"
        safe_name = sanitize_topic_filename(raw_topic)
        if clip.get("part_info") and "part" not in safe_name.lower():
            part_suffix = sanitize_topic_filename(clip["part_info"]).lower()
            safe_name = sanitize_topic_filename(f"{safe_name}_{part_suffix}")

        folder_name = str(clip.get("folder_name") or safe_name)
        zip_folder = sanitize_topic_filename(folder_name)
        if len(clips) > 1:
            zip_folder = f"{i:02d}_{zip_folder}"

        # 1. Resolve video file
        vid_path = None
        fn = clip.get("filename")
        if fn and (OUTPUTS_DIR / fn).exists():
            vid_path = OUTPUTS_DIR / fn
        elif clip.get("output_file") and Path(clip["output_file"]).exists():
            vid_path = Path(clip["output_file"])
        else:
            source_filename = Path(str(fn)).name if fn else f"{safe_name}.mp4"
            folder_vid = OUTPUTS_DIR / folder_name / source_filename
            if folder_vid.exists():
                vid_path = folder_vid

        if vid_path and vid_path.exists():
            source_stem = vid_path.stem
            arc_video_name = f"{zip_folder}/{safe_name}.mp4"
            zf.write(vid_path, arcname=arc_video_name)

            stem = safe_name
            # 2. Add current covers, while retaining labels for older third-cover files.
            explicit_covers = clip.get("covers") or []
            thumb_written = False
            if explicit_covers:
                for c_idx, cov_rel in enumerate(explicit_covers, 1):
                    cov_p = OUTPUTS_DIR / cov_rel
                    if not cov_p.exists():
                        cov_p = OUTPUTS_DIR / Path(cov_rel).name
                    if not cov_p.exists() and folder_name:
                        cov_p = OUTPUTS_DIR / folder_name / Path(cov_rel).name
                    if cov_p.exists():
                        tag = "editorial" if c_idx == 1 else "key_points" if c_idx == 2 else "blueprint"
                        zf.write(cov_p, arcname=f"{zip_folder}/{stem}_thumb_{c_idx}_{tag}.jpg")
                        if c_idx == 1:
                            zf.write(cov_p, arcname=f"{zip_folder}/{stem}.jpg")
                        thumb_written = True

            if not thumb_written:
                t1 = OUTPUTS_DIR / folder_name / f"{source_stem}_thumb_1.jpg"
                if not t1.exists():
                    t1 = OUTPUTS_DIR / f"{source_stem}_thumb_1.jpg"
                if not t1.exists():
                    t1 = OUTPUTS_DIR / f"{source_stem}.jpg"
                if t1.exists():
                    zf.write(t1, arcname=f"{zip_folder}/{stem}_thumb_1_editorial.jpg")
                    zf.write(t1, arcname=f"{zip_folder}/{stem}.jpg")

                t2 = OUTPUTS_DIR / folder_name / f"{source_stem}_thumb_2.jpg"
                if not t2.exists():
                    t2 = OUTPUTS_DIR / f"{source_stem}_thumb_2.jpg"
                if t2.exists():
                    zf.write(t2, arcname=f"{zip_folder}/{stem}_thumb_2_key_points.jpg")

                t3 = OUTPUTS_DIR / folder_name / f"{source_stem}_thumb_3.jpg"
                if not t3.exists():
                    t3 = OUTPUTS_DIR / f"{source_stem}_thumb_3.jpg"
                if t3.exists():
                    zf.write(t3, arcname=f"{zip_folder}/{stem}_thumb_3_blueprint.jpg")

            # Fallback if no thumbnails found on disk
            if not thumb_written and not (OUTPUTS_DIR / f"{source_stem}.jpg").exists() and vid_path.exists():
                try:
                    fallback_thumb = TEMP_DIR / f"{i:02d}_{stem}_temp.jpg"
                    VideoRenderer().generate_thumbnail(str(vid_path), str(fallback_thumb), timestamp_sec=1.0)
                    if fallback_thumb.exists():
                        zf.write(fallback_thumb, arcname=f"{zip_folder}/{stem}_thumb_1_editorial.jpg")
                        zf.write(fallback_thumb, arcname=f"{zip_folder}/{stem}.jpg")
                except Exception:
                    pass

            # 3. Add single clip documentation
            try:
                clip_docx = generate_clip_docx(clip)
                zf.writestr(f"{zip_folder}/{stem}_docs.docx", clip_docx)
            except Exception as d_err:
                print(f"[ZIP Packaging] Single clip doc error: {d_err}")

@app.get("/api/clips/{clip_id}/download-zip")
def download_single_clip_zip(clip_id: str):
    """
    Downloads a single clip's complete production package as a ZIP:
    - 1 Topic-named video file (.mp4)
    - 2 distinct TikTok cover thumbnails (_thumb_1 editorial, _thumb_2 key points)
    - 1 Clip-specific documentation file (.docx and .txt)
    """
    clip = HistoryManager.get_clip_by_id(clip_id)
    if not clip:
        for jid, j in JOBS.items():
            for c in j.get("result", {}).get("clips", []):
                if c.get("id") == clip_id:
                    clip = c
                    break
            if clip:
                break
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")

    raw_topic = clip.get("topic") or clip.get("title") or "clip"
    safe_name = sanitize_topic_filename(raw_topic)
    filename = f"{safe_name}_package.zip"

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        package_clips_into_zip(zf, [clip], session_title=safe_name)

    buf.seek(0)
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@app.get("/api/clips.zip")
def get_clips_zip(ids: Optional[str] = None):
    projects = HistoryManager.get_all_projects()
    target_clips = []
    
    if ids:
        id_set = set(ids.split(","))
        for p in projects:
            for c in p.get("clips", []):
                key = f"{p['id']}.{c['id']}"
                if key in id_set or c.get("id") in id_set or any(x == str(c.get("id")) or x.endswith("." + str(c.get("id"))) for x in id_set):
                    target_clips.append(c)
    else:
        for p in projects:
            for c in p.get("clips", []):
                target_clips.append(c)

    if not target_clips:
        for jid, j in JOBS.items():
            for c in j.get("result", {}).get("clips", []):
                target_clips.append(c)
                    
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        package_clips_into_zip(zf, target_clips, session_title="Hookline Clips")
            
    buf.seek(0)
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=clipforge_clips_by_topic.zip"}
    )

@app.get("/api/overview")
def get_overview():
    projects = HistoryManager.get_all_projects()
    total_clips = sum(len(p.get("clips", [])) for p in projects)
    return {
        "recording": 0,
        "creators": [{"id": "all", "name": "Main Studio", "clips_today": total_clips, "clips_total": total_clips, "posted_today": 0, "posted_total": 0, "queued": 0, "failed": 0, "views": 0, "earnings": 0}],
        "daily": [{"day": time.strftime("%Y-%m-%d"), "clips": total_clips, "posted": 0}],
        "posts": [],
        "paused": False
    }

@app.get("/api/ai")
def get_ai_config():
    st = MultiModelAIEngine.get_instance().get_status()
    ollama_ready = st.get("connected", False) and st.get("configured_primary_available", False)
    decision = st.get("decision") or {}
    free_api_working = bool(decision.get("free_api_working"))
    active_provider = decision.get("provider") or ("ollama" if ollama_ready else "offline")
    active_model = decision.get("model") if free_api_working else st.get("configured_primary")
    return {
        "ready": ollama_ready or free_api_working,
        "ollama_ready": ollama_ready,
        "free_api_working": free_api_working,
        "provider": active_provider,
        "models": st.get("available_models", []),
        "model_details": st.get("models", []),
        "model": active_model,
        "model_assignments": st.get("model_assignments", {}),
        "processing_mode": st.get("processing_mode", "maximum_quality"),
        "routing_mode": st.get("routing_mode", "auto"),
        "model_routing": st.get("model_routing", "per_task"),
        "video_analysis": st.get("video_analysis", True),
        "decision": decision,
        "cloud_providers": st.get("cloud_providers", {}),
        "provider_catalog": st.get("provider_catalog", []),
        "base_url": st.get("url"),
        "connected": st.get("connected", False),
        "error": st.get("error"),
        "hardware": st.get("hardware", {}),
        "running_models": st.get("running_models", []),
        "missing_assignments": st.get("missing_assignments", {}),
    }

@app.post("/api/ai/models")
def get_ai_models():
    try:
        models = MultiModelAIEngine.get_instance().discover_models(force=True)
    except AIEngineError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    return {"models": models, "names": [model["name"] for model in models]}

@app.post("/api/ai/save")
def save_ai_config(payload: Dict[str, Any] = Body(...)):
    engine = MultiModelAIEngine.get_instance()
    try:
        engine.update_settings(payload)
        settings = engine.get_settings(redact_keys=True)
    except AIEngineError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    status = engine.get_status(refresh=True)
    return {
        "status": "ok",
        "connected": status.get("connected", False),
        "free_api_working": status.get("free_api_working", False),
        "decision": status.get("decision", {}),
        "settings": settings,
        "status_detail": status,
    }

@app.post("/api/ai/provider/models")
def list_cloud_provider_models_endpoint(payload: Dict[str, Any] = Body(default={})):
    engine = MultiModelAIEngine.get_instance()
    provider_id = str(payload.get("provider") or "gemini").strip().lower()
    provider = engine.cloud_registry.get(provider_id)
    if not provider:
        raise HTTPException(status_code=404, detail=f"Unknown provider: {provider_id}")
    api_key = payload.get("api_key")
    stored_key = engine.get_settings().get("cloud_providers", {}).get(provider_id, {}).get("api_key", "")
    from core.cloud_providers import mask_api_key
    if api_key is None or not str(api_key).strip() or str(api_key).strip() == mask_api_key(stored_key):
        api_key = stored_key
    models = (
        provider.list_models(str(api_key).strip())
        if hasattr(provider, "list_models")
        else list(provider.spec.recommended_models)
    )
    if not models:
        models = list(provider.spec.recommended_models)
    return {"status": "ok", "provider": provider_id, "models": models}

@app.post("/api/ai/provider/test")
def test_cloud_provider_endpoint(payload: Dict[str, Any] = Body(default={})):
    engine = MultiModelAIEngine.get_instance()
    provider_id = str(payload.get("provider") or "gemini").strip().lower()
    api_key = payload.get("api_key")
    if api_key is not None:
        api_key = str(api_key).strip()
        stored_key = engine.get_settings().get("cloud_providers", {}).get(provider_id, {}).get("api_key", "")
        from core.cloud_providers import mask_api_key
        if not api_key or api_key == mask_api_key(stored_key):
            api_key = None
    model = payload.get("model")
    result = engine.check_cloud_provider(
        provider_id,
        force=True,
        api_key_override=api_key,
        model_override=model,
    )
    if not result.get("ok"):
        raise HTTPException(status_code=503, detail=result.get("error") or "Cloud provider check failed.")
    return {
        "status": "ok",
        **result,
    }

@app.post("/api/ai/test")
def test_ai(payload: Dict[str, Any] = Body(default={})):
    engine = MultiModelAIEngine.get_instance()
    try:
        result = engine.generate_text(
            "Reply with exactly: ClipForge AI connection verified.",
            role=payload.get("role", "primary"),
            model=payload.get("model"),
            provider=payload.get("provider"),
            timeout=90.0,
        )
    except AIEngineError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    return {
        "status": "ok",
        "model": result["model"],
        "source": result.get("source", "ollama"),
        "backend": result.get("backend", "offline"),
        "role": result["role"],
        "elapsed_seconds": result["elapsed_seconds"],
        "warning": result.get("warning"),
        "routing_reason": result.get("routing_reason"),
    }

@app.post("/api/ai/chat")
def ai_chat_endpoint(payload: Dict[str, Any] = Body(...)):
    """
    In-app AI Chat powered by the Free-API Decision Engine.
    Uses Gemini (or other enabled Free API) when working, and automatically
    redirects to offline Ollama models if the Free API is unavailable.
    Optionally attaches YouTube video metadata + captions when youtube_url is provided.
    """
    engine = MultiModelAIEngine.get_instance()
    messages = payload.get("messages")
    prompt = str(payload.get("prompt", "") or "").strip()
    if not messages and prompt:
        messages = [{"role": "user", "content": prompt}]
    if not isinstance(messages, list) or not messages:
        raise HTTPException(status_code=400, detail="Please provide a message to send.")

    youtube_url = str(payload.get("youtube_url", "") or "").strip()
    system_prompt = str(payload.get("system_prompt", "") or "").strip() or (
        "You are Hookline AI, an expert short-form video strategist, viral hook writer, "
        "and podcast clip researcher. Give concrete, actionable, timestamped advice."
    )

    yt_context = None
    if youtube_url:
        try:
            yt_context = YouTubeDownloader.get_research_context(youtube_url)
            transcript_preview = "\n".join(
                f"[{seg['start']:.1f}s-{seg['end']:.1f}s] {seg['text']}"
                for seg in yt_context.get("transcript_segments", [])[:120]
            )
            chapters_text = "\n".join(
                f"- {ch['start']:.1f}s-{ch['end']:.1f}s: {ch['title']}"
                for ch in yt_context.get("chapters", [])[:30]
            )
            system_prompt += (
                f"\n\nAttached YouTube Video Context:\n"
                f"Title: {yt_context.get('title')}\n"
                f"Channel: {yt_context.get('channel')}\n"
                f"Duration: {yt_context.get('duration_formatted')}\n"
                f"URL: {yt_context.get('url')}\n"
                + (f"Chapters:\n{chapters_text}\n" if chapters_text else "")
                + (f"Description:\n{yt_context.get('description', '')[:1200]}\n" if yt_context.get("description") else "")
                + (f"Captions/Transcript Excerpt:\n{transcript_preview[:8000]}\n" if transcript_preview else "")
            )
        except Exception as yt_err:
            system_prompt += f"\n\nNote: User referenced YouTube URL ({youtube_url}), metadata fetch failed: {yt_err}"

    provider = payload.get("provider")
    try:
        result = engine.chat_messages(
            messages=messages,
            system_prompt=system_prompt,
            role="primary",
            provider=provider,
            task="chat",
            timeout=90.0,
        )
    except AIEngineError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    return {
        "status": "ok",
        "reply": result["text"],
        "model": result["model"],
        "source": result.get("source", "ollama"),
        "provider": result.get("provider", "ollama"),
        "backend": result.get("backend", "offline"),
        "used_fallback": result.get("used_fallback", False),
        "warning": result.get("warning"),
        "routing_reason": result.get("routing_reason"),
        "elapsed_seconds": result["elapsed_seconds"],
        "youtube_context": (
            {
                "title": yt_context.get("title"),
                "channel": yt_context.get("channel"),
                "duration_formatted": yt_context.get("duration_formatted"),
                "captions_count": len(yt_context.get("transcript_segments", [])),
            }
            if yt_context
            else None
        ),
    }

@app.post("/api/ai/youtube-research")
def ai_youtube_research_endpoint(payload: Dict[str, Any] = Body(...)):
    """
    Deep YouTube Viral Clip Research using Gemini Free API (or automatic offline Ollama fallback).
    Extracts YouTube metadata, chapters, and captions without downloading the full video,
    then researches viral hooks, angles, and recommended clip timestamps.
    """
    url = str(payload.get("youtube_url", "") or payload.get("url", "")).strip()
    if not url:
        raise HTTPException(status_code=400, detail="YouTube URL is required.")
    query = str(payload.get("query", "") or "").strip()
    archetype = str(payload.get("archetype", "all") or "all").strip().lower()
    min_dur = float(payload.get("min_duration", 30.0))
    max_dur = float(payload.get("max_duration", 90.0))
    top_k = int(payload.get("top_k", 5))

    try:
        yt_ctx = YouTubeDownloader.get_research_context(url)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    segments = yt_ctx.get("transcript_segments") or []
    engine = MultiModelAIEngine.get_instance()

    # If captions/transcript segments are available, run ViralDetector research + AI summary
    if segments:
        detector = ViralDetector()
        clips = detector.research_viral_clips(
            segments=segments,
            query=query,
            archetype=archetype,
            min_seconds=min_dur,
            max_seconds=max_dur,
            top_k=top_k,
        )
        sources = sorted({
            (c.get("model_provenance") or {}).get("source", "heuristic")
            for c in clips
        })
        decision = engine.decide_backend()
        return {
            "status": "ok",
            "video": {
                "id": yt_ctx.get("id"),
                "title": yt_ctx.get("title"),
                "channel": yt_ctx.get("channel"),
                "duration": yt_ctx.get("duration"),
                "duration_formatted": yt_ctx.get("duration_formatted"),
                "url": yt_ctx.get("url"),
                "captions_available": True,
                "captions_count": len(segments),
            },
            "clips": clips,
            "sources": sources,
            "decision": decision,
        }

    # No captions available: still use Gemini / Ollama to research viral angles from title, chapters & description
    chapters_text = "\n".join(
        f"[{ch['start']:.0f}s - {ch['end']:.0f}s] {ch['title']}"
        for ch in yt_ctx.get("chapters", [])
    )
    prompt = (
        f"Research this YouTube video and propose up to {top_k} high-retention viral short-form clip ideas "
        f"({min_dur:.0f}-{max_dur:.0f}s each). "
        + (f"Creator focus: {query}. " if query else "")
        + (f"Target angle: {archetype}. " if archetype != "all" else "")
        + "Return JSON only in this exact format:\n"
        '{"clips":[{"start":0,"end":45,"title":"HOOK TITLE","hook":"Opening hook line","virality_score":88,"reason":"Why this moment will go viral","archetype":"Mindset"}]}\n\n'
        f"Title: {yt_ctx.get('title')}\n"
        f"Channel: {yt_ctx.get('channel')}\n"
        f"Duration: {yt_ctx.get('duration_formatted')} ({yt_ctx.get('duration')}s)\n"
        + (f"Chapters:\n{chapters_text}\n" if chapters_text else "")
        + f"Description:\n{yt_ctx.get('description', '')[:2500]}"
    )
    try:
        parsed, ai_res = engine.generate_json(
            prompt,
            system_prompt="You are a viral short-form video researcher. Return valid JSON only.",
            role="primary",
            task="analysis",
            timeout=90.0,
        )
        raw_clips = parsed.get("clips", []) if isinstance(parsed, dict) else []
        clips = []
        for item in raw_clips[:top_k]:
            if not isinstance(item, dict):
                continue
            start = float(item.get("start", 0) or 0)
            end = float(item.get("end", max(start + min_dur, 45)) or 45)
            clips.append({
                "start": round(start, 2),
                "end": round(end, 2),
                "duration": round(max(1.0, end - start), 2),
                "title": str(item.get("title", "VIRAL CLIP IDEA")).upper(),
                "hook": str(item.get("hook", "")),
                "virality_score": int(float(item.get("virality_score", 82) or 82)),
                "reason": str(item.get("reason", "")),
                "archetype": str(item.get("archetype", archetype)),
                "model_provenance": {
                    "source": ai_res.get("source", "ollama"),
                    "models": [ai_res.get("model")],
                    "warning": ai_res.get("warning"),
                },
            })
        sources = sorted({(c.get("model_provenance") or {}).get("source", "ollama") for c in clips})
    except AIEngineError as exc:
        clips = []
        sources = []
        return {
            "status": "ok",
            "video": {
                "id": yt_ctx.get("id"),
                "title": yt_ctx.get("title"),
                "channel": yt_ctx.get("channel"),
                "duration": yt_ctx.get("duration"),
                "duration_formatted": yt_ctx.get("duration_formatted"),
                "url": yt_ctx.get("url"),
                "captions_available": False,
                "captions_count": 0,
            },
            "clips": [],
            "sources": [],
            "warning": f"No YouTube captions found and AI engine unavailable: {exc}",
            "decision": engine.decide_backend(),
        }

    return {
        "status": "ok",
        "video": {
            "id": yt_ctx.get("id"),
            "title": yt_ctx.get("title"),
            "channel": yt_ctx.get("channel"),
            "duration": yt_ctx.get("duration"),
            "duration_formatted": yt_ctx.get("duration_formatted"),
            "url": yt_ctx.get("url"),
            "captions_available": False,
            "captions_count": 0,
        },
        "clips": clips,
        "sources": sources,
        "decision": engine.decide_backend(),
    }

@app.post("/api/ai/generate-hooks")
def generate_viral_hooks_endpoint(payload: Dict[str, Any] = Body(...)):
    """Generates 95+ scored, humanized top-of-video caption ideas grounded in clip + full-video context."""
    transcript = payload.get("transcript", "")
    topic = payload.get("topic", "")
    hook = payload.get("hook", "")
    clip_id = payload.get("clip_id")
    project_id = payload.get("project_id")
    video_context = str(payload.get("video_context", "") or "").strip()

    if clip_id:
        c = HistoryManager.get_clip_by_id(clip_id)
        if c:
            topic = topic or c.get("topic") or c.get("title", "")
            hook = hook or c.get("hook", "")
            project_id = project_id or c.get("project_id")
            if not transcript:
                words = c.get("words", [])
                words_text = " ".join(w.get("word", "") for w in words).strip()
                full_tx = str(c.get("full_transcript") or "").strip()
                transcript = full_tx if len(full_tx) >= len(words_text) else words_text
                transcript = transcript or c.get("hook", "")

    if not video_context and project_id:
        proj = HistoryManager.get_project_by_id(project_id)
        if proj:
            ps = proj.get("podcast_summary") or {}
            main_t = ps.get("main_topic") or proj.get("title") or ""
            overview = ps.get("overview") or ""
            takeaways = "; ".join(str(t) for t in (ps.get("key_takeaways") or [])[:4] if t)
            chapters = "; ".join(
                f"{str(ch.get('title', '')).strip()}: {str(ch.get('summary', '')).strip()}"
                for ch in (ps.get("chapters") or [])[:4]
                if isinstance(ch, dict) and (ch.get("title") or ch.get("summary"))
            )
            video_context = " | ".join(
                part for part in (
                    f"Main topic: {main_t}" if main_t else "",
                    f"Overview: {overview}" if overview else "",
                    f"Key themes: {takeaways}" if takeaways else "",
                    f"Chapters: {chapters}" if chapters else "",
                ) if part
            )

    detector = ViralDetector()
    res = detector.select_best_top_caption(
        transcript=transcript,
        topic_title=topic,
        hook=hook,
        video_context=video_context,
        min_score=95,
    )
    generation = OllamaManager.get_instance().last_generation
    return {
        "status": "success",
        "hooks": res.get("candidates", []),
        "best_hook": res.get("selected_title"),
        "best_score": res.get("score"),
        "topic_label": res.get("topic_label"),
        "analysis_summary": res.get("analysis_summary", ""),
        "key_details": res.get("key_details", []),
        "source": res.get("source") or generation.get("source", "heuristic"),
        "model": res.get("model") or generation.get("model"),
        "warning": generation.get("error"),
    }

@app.post("/api/ai/translate")
def translate_transcript_endpoint(payload: Dict[str, Any] = Body(...)):
    """Translates clip transcript into foreign languages for global reach shorts."""
    transcript = payload.get("transcript", "")
    target_lang = payload.get("target_lang", "es")
    clip_id = payload.get("clip_id")

    if not transcript and clip_id:
        c = HistoryManager.get_clip_by_id(clip_id)
        if c:
            words = c.get("words", [])
            transcript = " ".join(w.get("word", "") for w in words) or c.get("hook", "")

    detector = ViralDetector()
    res = detector.translate_clip(transcript, target_lang)
    generation = OllamaManager.get_instance().last_generation
    return {
        "status": "success",
        **res,
        "source": generation.get("source", "heuristic"),
        "model": generation.get("model"),
        "warning": generation.get("error"),
    }

@app.post("/api/ai/b-roll")
def suggest_b_roll_endpoint(payload: Dict[str, Any] = Body(...)):
    """Analyzes transcript and returns B-roll suggestions & sound effect cues."""
    transcript = payload.get("transcript", "")
    detector = ViralDetector()
    suggestions = detector.suggest_b_roll(transcript)
    return {"status": "success", "suggestions": suggestions, "source": "heuristic"}

@app.post("/api/ai/research-clips")
def research_viral_clips_endpoint(payload: Dict[str, Any] = Body(...)):
    """
    AI Viral Clip Research Engine.
    Searches an episode/video transcript using semantic natural language query
    and viral angle archetypes (controversial, mindset, story, blueprint, reveal).
    """
    project_id = payload.get("project_id")
    source = payload.get("source")
    query = payload.get("query", "").strip()
    archetype = payload.get("archetype", "all").strip().lower()
    min_dur = float(payload.get("min_duration", 60.0))
    max_dur = float(payload.get("max_duration", 90.0))
    top_k = int(payload.get("top_k", 5))

    segments = []
    # 1. Check Project History
    if project_id:
        proj = HistoryManager.get_project_by_id(project_id)
        if proj:
            if proj.get("transcript_segments"):
                segments = proj["transcript_segments"]
            elif proj.get("clips"):
                for c in proj["clips"]:
                    if c.get("words"):
                        segments.append({"words": c["words"], "text": c.get("full_transcript", c.get("hook", ""))})

    # 2. Check active JOBS or cached transcription if source is provided
    if not segments and source:
        if source in JOBS and "result" in JOBS[source]:
            res = JOBS[source]["result"]
            segments = res.get("transcript_segments", [])
        if not segments:
            v_path = _resolve_video_source(source)
            if v_path and v_path.exists():
                cache_file = TEMP_DIR / f"{v_path.stem}_transcript.json"
                if cache_file.exists():
                    try:
                        segments = json.loads(cache_file.read_text(encoding="utf-8"))
                    except Exception:
                        pass

    # 3. If still empty, search all recent clips or projects
    if not segments:
        all_projs = HistoryManager.get_all_projects()
        if all_projs:
            latest = HistoryManager.get_project_by_id(all_projs[0]["id"])
            if latest and latest.get("transcript_segments"):
                segments = latest["transcript_segments"]

    detector = ViralDetector()
    results = detector.research_viral_clips(
        segments=segments,
        query=query,
        archetype=archetype,
        min_seconds=min_dur,
        max_seconds=max_dur,
        top_k=top_k
    )
    return {
        "status": "success",
        "query": query,
        "archetype": archetype,
        "clips": results,
        "sources": sorted({
            (clip.get("model_provenance") or {}).get("source", "heuristic")
            for clip in results
        }),
    }

@app.post("/api/ai/edit-copilot")
def ai_edit_copilot_endpoint(payload: Dict[str, Any] = Body(...)):
    """
    AI Natural Language Video Edit Copilot.
    Takes clip state and creator instruction to suggest optimal hooks, titles, styles, and pacing.
    """
    clip_id = payload.get("clip_id")
    instruction = payload.get("instruction", "").strip()
    current_state = payload.get("current_state", {})

    clip_data = dict(current_state)
    if clip_id:
        c = HistoryManager.get_clip_by_id(clip_id)
        if c:
            clip_data.update(c)

    from core.ollama_manager import OllamaManager
    ollama = OllamaManager.get_instance()
    edits = ollama.ai_edit_copilot(clip_data, instruction)
    return {
        "status": "success",
        "edits": edits,
        "source": ollama.last_generation.get("source", "heuristic"),
        "model": ollama.last_generation.get("model"),
        "warning": ollama.last_generation.get("error"),
    }

@app.post("/api/ai/social-kit")
def generate_social_kit_endpoint(payload: Dict[str, Any] = Body(...)):
    """
    Generates multi-platform publishing copy for TikTok, Instagram Reels, and YouTube Shorts.
    """
    clip_id = payload.get("clip_id")
    transcript = payload.get("transcript", "")
    title = payload.get("title", "")
    hook = payload.get("hook", "")

    if clip_id and (not transcript or not title):
        c = HistoryManager.get_clip_by_id(clip_id)
        if c:
            title = title or c.get("title", "")
            hook = hook or c.get("hook", "")
            if not transcript and c.get("words"):
                transcript = " ".join(w.get("word", "") for w in c["words"])

    from core.ollama_manager import OllamaManager
    ollama = OllamaManager.get_instance()
    kit = ollama.generate_social_distribution_kit(transcript=transcript, title=title, hook=hook)
    return {
        "status": "success",
        "social_kit": kit,
        "source": ollama.last_generation.get("source", "heuristic"),
        "model": ollama.last_generation.get("model"),
        "warning": ollama.last_generation.get("error"),
    }

@app.get("/api/system/status")
def get_system_status():
    """Detect local GPU, FFmpeg, and Ollama status."""
    import ctranslate2

    has_cuda = False
    try:
        has_cuda = (ctranslate2.get_cuda_device_count() > 0)
    except Exception:
        pass

    gpu_name = "NVIDIA RTX 3050 (NVENC Hardware Active)"

    ai_status = MultiModelAIEngine.get_instance().get_status()
    ollama_alive = ai_status.get("connected", False)

    return {
        "status": "online",
        "ffmpeg_path": FFMPEG_PATH,
        "cuda_available": has_cuda,
        "gpu_name": gpu_name,
        "ollama_alive": ollama_alive,
        "ai_processing_mode": ai_status.get("processing_mode"),
        "ai_model_assignments": ai_status.get("model_assignments", {}),
        "ai_hardware": ai_status.get("hardware", {}),
        "whisper_model": DEFAULT_CONFIG["whisper_model"]
    }

def clear_temp_files(min_age_sec: int = storage_cleanup.MIN_AGE_SEC):
    return storage_cleanup.remove_entries(storage_cleanup.temp_entries(), min_age_sec)

def get_temp_usage():
    return {"bytes": sum(storage_cleanup.entry_stats(p)[0] for p in storage_cleanup.temp_entries())}

def _any_job_active() -> bool:
    finished = {"completed", "failed", "cancelled", "done", "error"}
    return any(
        j.get("status") not in finished
        for jobs in (JOBS, EDITOR_RENDER_JOBS, SOURCE_FETCH_JOBS, SCAN_JOBS, QUIZ_JOBS)
        for j in list(jobs.values())
    )

@app.get("/api/storage/usage")
def get_storage_usage():
    return storage_cleanup.usage()

@app.post("/api/storage/temp/clear")
def clear_temp():
    return clear_temp_files()

@app.post("/api/storage/unused/clear")
def clear_unused_files():
    if _any_job_active():
        raise HTTPException(status_code=409, detail="Wait for running jobs to finish before cleaning up.")
    return storage_cleanup.remove_entries(storage_cleanup.find_orphans())

# ============================================================
# Google Drive Cloud Integration Endpoints
# ============================================================

@app.get("/api/gdrive/status")
def gdrive_status():
    """Returns current Google Drive connection telemetry and folder name."""
    gdm = GoogleDriveManager.get_instance()
    return gdm.get_status()

@app.post("/api/gdrive/configure")
def gdrive_configure(payload: Dict[str, Any] = Body(...)):
    """Saves Google OAuth Client ID, Secret, and target folder."""
    gdm = GoogleDriveManager.get_instance()
    status = gdm.configure(
        client_id=payload.get("client_id"),
        client_secret=payload.get("client_secret"),
        redirect_uri=payload.get("redirect_uri"),
        folder_name=payload.get("folder_name")
    )
    auth_url = ""
    try:
        if status["has_credentials"]:
            auth_url = gdm.get_auth_url(payload.get("redirect_uri"))
    except Exception:
        pass
    return {"status": "success", "config": status, "auth_url": auth_url}

@app.get("/api/gdrive/auth-url")
def gdrive_auth_url(redirect_uri: Optional[str] = None):
    """Generates the Google OAuth 2.0 consent URL."""
    gdm = GoogleDriveManager.get_instance()
    try:
        url = gdm.get_auth_url(redirect_uri=redirect_uri)
        return {"status": "success", "auth_url": url}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/api/gdrive/callback")
def gdrive_callback(code: Optional[str] = None, error: Optional[str] = None):
    """Handles Google OAuth redirect, exchanges code for access & refresh tokens."""
    if error:
        help_note = (
            "Your Google OAuth app is in <b>Testing</b> mode. Open Google Cloud Console → "
            "<b>Google Auth Platform → Audience (OAuth consent screen) → Test users</b>, click <b>+ Add users</b>, "
            "add your Gmail address, Save, and click Connect again."
            if error == "access_denied"
            else "Check your OAuth Client ID, Client Secret, and Authorized Redirect URI in Google Cloud Console."
        )
        return HTMLResponse(
            f"<html><body style='background:#0E0C0A;color:#E0DACB;font-family:sans-serif;padding:40px;line-height:1.6'>"
            f"<h2 style='color:#FF6B6B'>Google Drive Authentication Failed ({html.escape(error)})</h2>"
            f"<p>{help_note}</p></body></html>",
            status_code=400,
        )
    if not code:
        raise HTTPException(status_code=400, detail="Missing authorization code.")

    gdm = GoogleDriveManager.get_instance()
    try:
        gdm.exchange_code(code)
        return HTMLResponse("""<!doctype html>
<html>
<head><title>Google Drive Connected</title>
<style>
body { background:#0E0C0A; color:#E0DACB; font-family:-apple-system,BlinkMacSystemFont,sans-serif; display:flex; flex-direction:column; align-items:center; justify-content:center; height:100vh; margin:0; text-align:center; }
.card { background:#1E1612; border:1px solid #FF8B33; border-radius:16px; padding:32px 40px; box-shadow:0 12px 36px rgba(0,0,0,0.7); max-width:440px; }
h2 { color:#00E5FF; margin-top:0; }
p { color:#A89F91; line-height:1.5; }
.btn { background:linear-gradient(135deg,#FF8B33,#FFB800); color:#1E1612; border:none; padding:10px 24px; border-radius:8px; font-weight:700; cursor:pointer; text-decoration:none; display:inline-block; margin-top:16px; }
</style>
</head>
<body>
<div class="card">
  <h2>⚡ Google Drive Connected!</h2>
  <p>Your Hookline Studio is now connected to Google Drive. You can close this window and start uploading your clips directly to Drive for mobile TikTok posting!</p>
  <a href="/app" class="btn" onclick="if(window.opener){window.opener.postMessage('gdrive_connected','*');window.close();return false;}">Return to Studio</a>
</div>
<script>
if(window.opener) {
  try { window.opener.postMessage('gdrive_connected', '*'); } catch(e){}
  setTimeout(() => window.close(), 1800);
}
</script>
</body>
</html>""")
    except Exception as e:
        return HTMLResponse(f"<html><body style='background:#0E0C0A;color:#FF5555;padding:40px'><h2>Google Drive Connection Error</h2><p>{html.escape(str(e))}</p></body></html>", status_code=500)

@app.post("/api/gdrive/upload")
def gdrive_upload(payload: Dict[str, Any] = Body(...)):
    """Uploads one or multiple clips to Google Drive."""
    gdm = GoogleDriveManager.get_instance()
    if not gdm.is_connected():
        raise HTTPException(status_code=401, detail="Google Drive is not connected. Please connect in Settings -> Google Drive.")

    clip_ids = payload.get("clip_ids", [])
    if not clip_ids and payload.get("clip_id"):
        clip_ids = [payload.get("clip_id")]
    if not clip_ids and payload.get("cid"):
        clip_ids = [payload.get("cid")]

    # If project_id provided, gather all clips of that project
    project_id = payload.get("project_id") or payload.get("jid")
    if not clip_ids and project_id:
        proj = HistoryManager.get_project_by_id(project_id)
        if proj and proj.get("clips"):
            clip_ids = [c["id"] for c in proj["clips"]]

    if not clip_ids:
        raise HTTPException(status_code=400, detail="No clips specified for upload.")

    uploaded_results = []
    all_projects = HistoryManager.get_all_projects()

    for cid in clip_ids:
        clip = HistoryManager.get_clip_by_id(cid)
        filename = clip.get("filename") if clip else None
        title = (clip.get("title") or clip.get("hook") or "TikTok Clip") if clip else "Clip"

        if not filename:
            for p in all_projects:
                for c in p.get("clips", []):
                    if c.get("id") == cid:
                        filename = c.get("filename")
                        title = c.get("title") or c.get("hook") or title
                        break
                if filename:
                    break

        if not filename:
            continue

        file_path = OUTPUTS_DIR / filename
        if not file_path.exists():
            for cand in [TEMP_DIR, UPLOADS_DIR]:
                if (cand / filename).exists():
                    file_path = cand / filename
                    break

        if not file_path.exists():
            continue

        try:
            res = gdm.upload_file(str(file_path), title=title)
            uploaded_results.append({
                "clip_id": cid,
                "filename": filename,
                **res
            })
        except Exception as ue:
            uploaded_results.append({
                "clip_id": cid,
                "filename": filename,
                "status": "error",
                "error": str(ue)
            })

    if not uploaded_results:
        raise HTTPException(status_code=404, detail="Could not find rendered video files on disk for the specified clips.")

    successful = [r for r in uploaded_results if r.get("status") == "success"]
    return {
        "status": "success" if successful else "error",
        "total": len(clip_ids),
        "uploaded_count": len(successful),
        "folder_name": gdm.config.get("folder_name", "ClipForge Clips"),
        "results": uploaded_results
    }

@app.post("/api/gdrive/disconnect")
def gdrive_disconnect():
    """Disconnects Google Drive and purges stored OAuth tokens."""
    gdm = GoogleDriveManager.get_instance()
    gdm.disconnect()
    return {"status": "success", "message": "Google Drive disconnected."}

def run_pipeline_task(job_id: str, video_path: Optional[str], youtube_url: Optional[str], options: Dict[str, Any]):
    """Background worker for video processing (handles both local uploads & YouTube downloads)."""
    try:
        def on_progress(message: str, percent: float, step: int = 1, step_name: str = "", detail: str = ""):
            if job_id in JOBS:
                JOBS[job_id]["progress"] = percent
                JOBS[job_id]["status_message"] = message
                JOBS[job_id]["step_index"] = step
                JOBS[job_id]["step_name"] = step_name or "Processing"
                JOBS[job_id]["step_detail"] = detail or message

        # Step 0: Download from YouTube if URL provided
        yt_info: Dict[str, Any] = {}
        if youtube_url:
            try:
                yt_info = YouTubeDownloader.get_info(youtube_url)
            except Exception as exc:
                print(f"[YouTube] Metadata lookup failed: {exc}")
            on_progress("Connecting to YouTube and downloading video stream...", 5, step=1, step_name="Download", detail="Fetching video stream from YouTube")
            def yt_progress(msg: str, pct: float):
                scaled_pct = 5 + (pct * 0.15)  # 5% to 20%
                on_progress(msg, scaled_pct, step=1, step_name="Download", detail=msg)

            downloaded_video = YouTubeDownloader.download(
                url=youtube_url,
                output_dir=UPLOADS_DIR,
                progress_cb=yt_progress
            )
            video_path = str(downloaded_video)

        if not video_path or not Path(video_path).exists():
            raise FileNotFoundError(f"Source video file not found: {video_path}")

        # Run ClipForge Pipeline
        pipeline = ClipForgePipeline(config={
            "device": "auto",
            "whisper_model": DEFAULT_CONFIG["whisper_model"]
        })

        result = pipeline.process_video(
            video_path=video_path,
            subtitle_style=options.get("subtitle_style", "hormozi"),
            max_clips=int(options.get("max_clips", 5)),
            min_clip_seconds=float(options.get("min_clip_seconds", 25.0)),
            max_clip_seconds=float(options.get("max_clip_seconds", 65.0)),
            show_headline_banner=options.get("show_headline_banner", True),
            enable_face_tracking=options.get("face_tracking", True),
            clip_mode=options.get("clip_mode", "highlights"),
            layout_mode=options.get("layout_mode", "speaker_focus"),
            canvas_top_space=int(options.get("canvas_top_space", 450)),
            canvas_bg=options.get("canvas_bg", "solid_black"),
            enable_tightcut=options.get("enable_tightcut", False),
            enable_auto_emojis=options.get("enable_auto_emojis", True),
            progress_bar_color=options.get("progress_bar_color", "#00E5FF"),
            bgm_track=options.get("bgm_track", "none"),
            bgm_volume=float(options.get("bgm_volume", 0.12)),
            color_preset=options.get("color_preset", "none"),
            watermark_text=options.get("watermark_text"),
            watermark_position=options.get("watermark_position", "top_right"),
            enable_voice_clarifier=bool(options.get("enable_voice_clarifier", True)),
            pitch_preset=options.get("pitch_preset", "none"),
            custom_pitch=float(options["custom_pitch"]) if options.get("custom_pitch") is not None else None,
            custom_tempo=float(options["custom_tempo"]) if options.get("custom_tempo") is not None else None,
            enable_hook_zoom=options.get("enable_hook_zoom", True),
            custom_headline=options.get("custom_headline"),
            top_padding=float(options.get("top_padding", options.get("pad_top", 0.0))),
            bottom_padding=float(options.get("bottom_padding", options.get("pad_bottom", 0.0))),
            caption_font_size=options.get("caption_font_size"),
            caption_overrides=options.get("caption_overrides"),
            caption_bottom_margin=options.get("caption_bottom_margin"),
            headline_top_margin=options.get("headline_top_margin"),
            top_caption_style=options.get("top_caption_style", "editorial_glass"),
            language=options.get("language", "en"),
            ai_processing_mode=options.get("ai_processing_mode"),
            selected_clips=options.get("selected_clips"),
            replay_heatmap=yt_info.get("heatmap"),
            progress_cb=on_progress
        )

        JOBS[job_id]["status"] = "completed"
        JOBS[job_id]["progress"] = 100
        JOBS[job_id]["status_message"] = "Processing completed!"
        JOBS[job_id]["result"] = result

        # Determine Project Title & Metadata for History
        project_title = options.get("original_title") or "Podcast Session"
        thumbnail_url = options.get("thumbnail_url", "")
        source_url = youtube_url or options.get("source_url")
        source_type = "youtube" if source_url else "upload"
        source_identifier = source_url or project_title

        if yt_info:
            project_title = yt_info.get("title") or project_title
            thumbnail_url = yt_info.get("thumbnail") or thumbnail_url
        elif not source_url:
            clean_name = Path(project_title).stem.replace("_", " ").replace("-", " ").title()
            project_title = clean_name

        # Save to persistent history database
        try:
            HistoryManager.save_project_with_clips(
                project_id=job_id,
                title=project_title,
                source_type=source_type,
                source_identifier=source_identifier,
                thumbnail_url=thumbnail_url,
                duration=float(result.get("duration", 0)),
                clips=result.get("clips", []),
                source_video=video_path,
                virality_timeline=result.get("virality_timeline", []),
                podcast_summary=result.get("podcast_summary"),
                transcript_segments=result.get("transcript_segments", [])
            )
        except Exception as db_err:
            print(f"[HistoryManager Error] Failed to persist project: {db_err}")

    except Exception as e:
        import traceback
        traceback.print_exc()
        JOBS[job_id]["status"] = "failed"
        JOBS[job_id]["error"] = str(e)
        JOBS[job_id]["status_message"] = f"Error: {e}"

def _set_scan_job(job_id: str, **updates):
    with SCAN_JOBS_LOCK:
        job = SCAN_JOBS.get(job_id)
        if job:
            job.update(updates)


def _run_viral_scan(job_id: str, youtube_url: Optional[str], video_path: Optional[str], options: Dict[str, Any]):
    try:
        title = options.get("title") or ""
        thumbnail = ""
        heatmap: List[Dict[str, Any]] = []
        if youtube_url:
            _set_scan_job(job_id, status="running", progress=2, stage="Download", detail="Reading the video details.")
            try:
                info = YouTubeDownloader.get_info(youtube_url)
                title = info.get("title") or title
                thumbnail = info.get("thumbnail") or ""
                heatmap = info.get("heatmap") or []
            except Exception as exc:
                print(f"[ViralScan] Metadata lookup failed: {exc}")

            def on_download(detail: str, pct: float):
                _set_scan_job(job_id, progress=round(2 + max(0, min(100, pct)) * 0.28, 1), stage="Download", detail=detail)

            video_path = str(YouTubeDownloader.download(url=youtube_url, output_dir=UPLOADS_DIR, progress_cb=on_download))
        if not video_path or not Path(video_path).is_file():
            raise FileNotFoundError("The downloaded video could not be found.")

        _set_scan_job(job_id, status="running", progress=32, stage="Transcribe",
                      detail="Transcribing speech. This is saved, so clipping later skips this step.")
        language = options.get("language")
        transcriber = AudioTranscriber(model_size=DEFAULT_CONFIG["whisper_model"], device="auto")

        def on_transcribe(done: float, total: float):
            if total > 0:
                _set_scan_job(job_id, progress=round(32 + 23 * min(1.0, done / total), 1),
                              detail=f"Transcribing speech... {int(done) // 60}:{int(done) % 60:02d} of {int(total) // 60}:{int(total) % 60:02d}")

        transcript = cached_transcribe(transcriber, video_path, None if not language or language == "auto" else language, on_transcribe)
        segments = transcript.get("segments") or []
        duration = float(transcript.get("duration") or 0.0)
        if not segments:
            raise ValueError("No speech was found in this video, so there is nothing to clip.")

        min_s = float(options["min_clip_seconds"])
        max_s = float(options["max_clip_seconds"])
        detector = ViralDetector()
        note_clips: List[Dict[str, Any]] = []
        notes = parse_clip_notes(options.get("hints"))
        hints = snap_hints_to_cues(notes["hints"], segments)
        if hints:
            _set_scan_job(job_id, progress=62, stage="Your notes", detail=f"Matching {len(hints)} pasted timestamps to complete sentences.")
            sentences = SemanticSentenceAligner.reconstruct_sentences(segments)
            requests = hint_requests(hints, duration, min_s, max_s)
            notes["warnings"] += [f"{h.get('title') or h['start']}: starts after the video ends, skipped."
                                  for h in hints if duration and h["start"] >= duration]
            if sentences and requests:
                longest = max(r["end"] - r["start"] for r in requests)
                snapped = detector._snap_llm_clips(sentences, requests, min_s * 0.5, max(max_s, longest))
                note_clips = detector._finalize_clip_edges(sentences, snapped, max_overlap_ratio=0.6)

        def on_ai(msg: str, pct: float):
            _set_scan_job(job_id, progress=round(65 + max(0.0, pct - 30.0) * 2.0, 1), stage="AI analysis", detail=msg)

        ai_clips: List[Dict[str, Any]] = []
        brief = notes.get("brief", "")
        if options.get("include_ai", True) or brief:
            detail = ("AI is reading your notes and the whole transcript to find the moments you described."
                      if brief else "AI is reading the whole transcript for complete, standalone moments.")
            _set_scan_job(job_id, progress=65, stage="AI analysis", detail=detail)
            ai_clips = detector.find_viral_clips(
                segments=segments, min_seconds=min_s, max_seconds=max_s, top_k=20,
                clip_mode="highlights", progress_cb=on_ai, processing_mode=options.get("ai_processing_mode"),
                replay_heatmap=heatmap,
                video_path=video_path,
                brief=brief,
            )
        elif not note_clips:
            raise ValueError("Nothing in your notes could be used. Paste timestamps inside the video's length, or describe the topics you want.")
        for clip in ai_clips:
            if (clip.get("model_provenance") or {}).get("source") == "heuristic":
                clip["origin"] = "auto"
            elif brief:
                clip["origin"] = "brief"
        clips = merge_scan_clips(note_clips, ai_clips)

        _set_scan_job(job_id, progress=92, stage="Overview", detail="Writing a short overview of the video.")
        try:
            summary = detector.generate_podcast_summary(segments=segments, total_duration=duration) or {}
        except Exception as exc:
            print(f"[ViralScan] Summary failed: {exc}")
            summary = {}

        keep = ("start", "end", "duration", "title", "hook", "virality_score", "reason", "origin", "full_transcript",
                "narrative_breakdown", "part_info", "series_id", "type", "question", "top_caption", "cue", "row")
        result = {
            "title": title or Path(video_path).stem,
            "thumbnail": thumbnail,
            "source_url": youtube_url or "",
            "source_video": video_path,
            "duration": duration,
            "language": transcript.get("language"),
            "main_topic": summary.get("main_topic") or "",
            "overview": summary.get("overview") or "",
            "hint_count": len(hints),
            "hint_sections": notes["sections"],
            "hint_warnings": notes["warnings"],
            "clips": [{k: c[k] for k in keep if k in c} for c in clips],
        }
        _set_scan_job(job_id, status="completed", progress=100, stage="Done",
                      detail=f"Found {len(clips)} clip-worthy moments.", result=result)
    except Exception as exc:
        import traceback
        traceback.print_exc()
        _set_scan_job(job_id, status="failed", error=str(exc), detail=str(exc))


@app.post("/api/viral-scan/start", status_code=202)
def start_viral_scan(
    file: Optional[UploadFile] = File(None),
    youtube_url: Optional[str] = Form(None),
    hints: Optional[str] = Form(None),
    language: Optional[str] = Form("en"),
    min_clip_seconds: float = Form(25.0),
    max_clip_seconds: float = Form(65.0),
    ai_processing_mode: Optional[str] = Form(None),
    include_ai: bool = Form(True)
):
    """Downloads the source, transcribes it once, and lists every clip-worthy moment for the user to pick."""
    has_file = file is not None and bool(file.filename)
    yt_url = youtube_url.strip() if youtube_url else ""
    if has_file == bool(yt_url):
        raise HTTPException(status_code=400, detail="Provide either a video file or a YouTube link.")
    if yt_url and not YouTubeDownloader.is_valid_url(yt_url):
        raise HTTPException(status_code=400, detail="Please provide a valid YouTube video link.")
    if ai_processing_mode and ai_processing_mode not in PROCESSING_MODES:
        raise HTTPException(status_code=422, detail="AI processing mode must be fast, balanced, or maximum_quality.")
    if hints and len(hints) > 50000:
        raise HTTPException(status_code=400, detail="Pasted notes are too long (50,000 characters max).")
    parsed_notes = parse_clip_notes(hints) if not include_ai else None
    if parsed_notes is not None and not parsed_notes["hints"] and not parsed_notes["brief"]:
        raise HTTPException(status_code=400, detail="Nothing in your notes could be used. Add timestamps like 'Topic 2:30', or describe the topics you want in a few words.")
    min_s = min(180.0, max(5.0, float(min_clip_seconds)))
    max_s = min(240.0, max(min_s + 5.0, float(max_clip_seconds)))

    job_id = str(uuid.uuid4())
    upload_dest = None
    title = ""
    if has_file:
        suffix = Path(file.filename).suffix.lower()
        if suffix not in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".mp3", ".wav", ".m4a"}:
            raise HTTPException(status_code=400, detail=f"Unsupported format {suffix or '(none)'}. Use MP4, MOV, or MKV.")
        title = Path(file.filename).stem
        upload_dest = str(UPLOADS_DIR / f"{job_id}_{Path(file.filename).name}")
        with open(upload_dest, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

    with SCAN_JOBS_LOCK:
        SCAN_JOBS[job_id] = {
            "job_id": job_id, "status": "queued", "progress": 0, "stage": "Queued",
            "detail": "Waiting for the scan worker.", "error": None, "result": None,
        }
    options = {
        "title": title, "hints": hints or "", "language": language,
        "min_clip_seconds": min_s, "max_clip_seconds": max_s, "ai_processing_mode": ai_processing_mode,
        "include_ai": include_ai,
    }
    threading.Thread(target=_run_viral_scan, args=(job_id, yt_url or None, upload_dest, options), daemon=True).start()
    return {"job_id": job_id, "status": "queued"}


@app.get("/api/viral-scan/{job_id}")
def get_viral_scan(job_id: str):
    with SCAN_JOBS_LOCK:
        job = SCAN_JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Scan not found. It may have expired after a restart.")
        job = dict(job)
    if job.get("result"):
        job["result"] = {k: v for k, v in job["result"].items() if k != "source_video"}
    return job


@app.post("/api/clips/create")
def create_clips(
    background_tasks: BackgroundTasks,
    file: Optional[UploadFile] = File(None),
    youtube_url: Optional[str] = Form(None),
    custom_headline: Optional[str] = Form(None),
    language: Optional[str] = Form("en"),
    subtitle_style: str = Form("hormozi"),
    clip_mode: str = Form("highlights"),
    layout_mode: str = Form("speaker_focus"),
    canvas_top_space: int = Form(450),
    canvas_bg: str = Form("solid_black"),
    max_clips: int = Form(5),
    min_clip_seconds: float = Form(25.0),
    max_clip_seconds: float = Form(65.0),
    face_tracking: bool = Form(True),
    show_headline_banner: bool = Form(True),
    enable_tightcut: bool = Form(False),
    enable_auto_emojis: bool = Form(True),
    progress_bar_color: str = Form("#00E5FF"),
    bgm_track: str = Form("none"),
    bgm_volume: float = Form(0.12),
    color_preset: str = Form("none"),
    watermark_text: Optional[str] = Form(None),
    watermark_position: str = Form("top_right"),
    enable_voice_clarifier: bool = Form(True),
    pitch_preset: str = Form("none"),
    custom_pitch: Optional[float] = Form(None),
    custom_tempo: Optional[float] = Form(None),
    enable_hook_zoom: bool = Form(True),
    top_padding: float = Form(0.0),
    bottom_padding: float = Form(0.0),
    pad_top: Optional[float] = Form(None),
    pad_bottom: Optional[float] = Form(None),
    caption_font_size: Optional[int] = Form(None),
    caption_overrides: Optional[str] = Form(None),
    caption_bottom_margin: Optional[int] = Form(None),
    headline_top_margin: Optional[int] = Form(None),
    top_caption_style: str = Form("editorial_glass"),
    ai_processing_mode: Optional[str] = Form(None),
    scan_id: Optional[str] = Form(None),
    selected_clips: Optional[str] = Form(None)
):
    """
    Accepts either a local video file OR a direct YouTube video link
    and starts the viral clipping pipeline.
    Supports layout_mode ('speaker_focus', 'split_screen', 'blur', 'center_crop'),
    TightCut dead-air removal, Submagic auto-emojis,
    retention progress bar, and smart auto-ducked background music.
    """
    # Validation: Must provide either file or youtube_url
    scan_result = None
    picked_clips = None
    if scan_id:
        with SCAN_JOBS_LOCK:
            scan_job = SCAN_JOBS.get(scan_id)
            scan_result = dict(scan_job["result"]) if scan_job and scan_job.get("result") else None
        if not scan_result or not Path(scan_result["source_video"]).is_file():
            raise HTTPException(status_code=404, detail="That scan is no longer available. Scan the video again.")
        if selected_clips:
            try:
                indexes = json.loads(selected_clips)
            except json.JSONDecodeError as exc:
                raise HTTPException(status_code=400, detail="selected_clips must be a JSON list of clip numbers.") from exc
            pool = scan_result.get("clips") or []
            if not isinstance(indexes, list) or not indexes or not all(isinstance(i, int) and 0 <= i < len(pool) for i in indexes):
                raise HTTPException(status_code=400, detail="Pick at least one clip from the scan.")
            picked_clips = [pool[i] for i in dict.fromkeys(indexes)][:20]
            max_clips = len(picked_clips)
        file = None
        youtube_url = None

    has_file = file is not None and file.filename
    has_yt = bool(youtube_url and youtube_url.strip())

    if not has_file and not has_yt and not scan_result:
        raise HTTPException(status_code=400, detail="Please upload a video file or provide a YouTube link.")
    if ai_processing_mode and ai_processing_mode not in PROCESSING_MODES:
        raise HTTPException(
            status_code=422,
            detail="AI processing mode must be fast, balanced, or maximum_quality.",
        )

    job_id = str(uuid.uuid4())
    upload_dest = None

    if has_file:
        file_ext = Path(file.filename).suffix.lower()
        allowed_exts = [".mp4", ".mov", ".mkv", ".webm", ".avi", ".mp3", ".wav", ".m4a"]
        if file_ext not in allowed_exts:
            raise HTTPException(status_code=400, detail=f"Unsupported format {file_ext}. Use MP4, MOV, or MKV.")

        upload_filename = f"{job_id}_{Path(file.filename).name}"
        upload_dest = str(UPLOADS_DIR / upload_filename)

        with open(upload_dest, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

    yt_link = youtube_url.strip() if has_yt else None

    final_top_pad = float(pad_top) if pad_top is not None else float(top_padding)
    final_bot_pad = float(pad_bottom) if pad_bottom is not None else float(bottom_padding)

    if scan_result:
        upload_dest = scan_result["source_video"]

    options = {
        "original_title": scan_result["title"] if scan_result else file.filename if has_file else "YouTube Podcast",
        "thumbnail_url": scan_result.get("thumbnail", "") if scan_result else "",
        "source_url": scan_result.get("source_url", "") if scan_result else "",
        "selected_clips": picked_clips,
        "custom_headline": custom_headline,
        "language": language,
        "subtitle_style": subtitle_style,
        "clip_mode": clip_mode,
        "layout_mode": layout_mode,
        "canvas_top_space": canvas_top_space,
        "canvas_bg": canvas_bg,
        "top_padding": final_top_pad,
        "bottom_padding": final_bot_pad,
        "pad_top": final_top_pad,
        "pad_bottom": final_bot_pad,
        "caption_font_size": caption_font_size,
        "caption_overrides": caption_overrides,
        "caption_bottom_margin": caption_bottom_margin,
        "headline_top_margin": headline_top_margin,
        "top_caption_style": top_caption_style,
        "max_clips": min(20, max(1, max_clips)),
        "min_clip_seconds": min_clip_seconds,
        "max_clip_seconds": max_clip_seconds,
        "face_tracking": face_tracking,
        "show_headline_banner": show_headline_banner,
        "enable_tightcut": enable_tightcut,
        "enable_auto_emojis": enable_auto_emojis,
        "progress_bar_color": progress_bar_color,
        "bgm_track": bgm_track,
        "bgm_volume": bgm_volume,
        "color_preset": color_preset,
        "watermark_text": watermark_text,
        "watermark_position": watermark_position,
        "enable_voice_clarifier": enable_voice_clarifier,
        "pitch_preset": pitch_preset,
        "custom_pitch": custom_pitch,
        "custom_tempo": custom_tempo,
        "enable_hook_zoom": enable_hook_zoom,
        "ai_processing_mode": ai_processing_mode
    }

    JOBS[job_id] = {
        "id": job_id,
        "status": "queued",
        "progress": 0,
        "status_message": "Task queued. Initializing pipeline...",
        "step_index": 1,
        "step_name": "Transcribe",
        "step_detail": "Queue initialized. Waiting for pipeline start...",
        "result": None,
        "error": None,
        "options": options
    }


    # Start task in background thread
    threading.Thread(
        target=run_pipeline_task,
        args=(job_id, upload_dest, yt_link, options),
        daemon=True
    ).start()

    return {"job_id": job_id, "status": "started"}

@app.get("/api/jobs/{job_id}")
def get_job_status(job_id: str):
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    return JOBS[job_id]

@app.get("/api/projects")
def list_projects():
    """Returns all projects with their clips grouped, newest first."""
    projects = HistoryManager.get_all_projects()
    return {"projects": projects}

@app.delete("/api/projects/{project_id}")
async def delete_project(project_id: str):
    """Deletes an entire project, its database entries, its clip files and its source upload."""
    HistoryManager.delete_project(project_id, delete_source=True)
    return {"status": "success", "deleted_project_id": project_id}

@app.get("/api/projects/{project_id}")
def get_project_details(project_id: str):
    """Retrieves full project details including clips, source video path, and transcript segments for the timeline editor."""
    proj = HistoryManager.get_project_by_id(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    return proj

@app.get("/api/projects/{project_id}/source-video")
def stream_project_source_video(project_id: str):
    """Streams the full source video with byte-range support for smooth timeline seeking and playback."""
    proj = HistoryManager.get_project_by_id(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")

    resolved_source = _resolve_video_source(project_id)
    if not resolved_source:
        raise HTTPException(status_code=404, detail="Source video file not found on disk")

    return FileResponse(
        path=str(resolved_source),
        media_type="video/mp4",
        filename=resolved_source.name
    )

@app.post("/api/projects/{project_id}/editor-state")
def save_editor_state(project_id: str, payload: Dict[str, Any] = Body(...)):
    """Saves the complete editable studio project document for reopening."""
    proj = HistoryManager.get_project_by_id(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")

    editor_project = payload.get("editor_project") or payload.get("project") or payload
    if not isinstance(editor_project, dict):
        raise HTTPException(status_code=400, detail="editor_project must be an object")

    try:
        editor_project = normalize_editor_project(editor_project, proj.get("duration", 0))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    title = payload.get("title") or editor_project.get("title")
    if not HistoryManager.save_editor_project(project_id, editor_project, title):
        raise HTTPException(status_code=500, detail="Failed to persist editor state")
    return {"status": "success", "saved_at": time.time(), "project": HistoryManager.get_project_by_id(project_id)}


@app.post("/api/projects/{project_id}/apply-timeline-edits/start", status_code=202)
def start_timeline_edit_job(project_id: str, payload: Dict[str, Any] = Body(...)):
    if not HistoryManager.get_project_by_id(project_id):
        raise HTTPException(status_code=404, detail="Project not found")

    with EDITOR_RENDER_JOBS_LOCK:
        if any(
            job["project_id"] == project_id and job["status"] in ("queued", "running")
            for job in EDITOR_RENDER_JOBS.values()
        ):
            raise HTTPException(status_code=409, detail="A render is already running for this project")

        job_id = str(uuid.uuid4())
        job = {
            "job_id": job_id,
            "project_id": project_id,
            "kind": "timeline_render",
            "status": "queued",
            "progress": 0,
            "stage": "Queued",
            "detail": "Waiting for the render worker",
            "created_at": time.time()
        }
        EDITOR_RENDER_JOBS[job_id] = job

    job_payload = dict(payload)
    job_payload["_progress_job_id"] = job_id
    threading.Thread(
        target=_run_editor_render_job,
        args=(job_id, project_id, job_payload),
        daemon=True
    ).start()
    return {"job_id": job_id, "status": "queued"}


@app.get("/api/render-jobs/{job_id}")
@app.get("/api/editor-render-jobs/{job_id}")
def get_editor_render_job(job_id: str):
    with EDITOR_RENDER_JOBS_LOCK:
        job = EDITOR_RENDER_JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Render job not found")
        return _public_editor_render_job(job)


@app.post("/api/projects/{project_id}/apply-timeline-edits")
def apply_timeline_edits(project_id: str, payload: Dict[str, Any] = Body(...)):
    """
    Applies timeline edits: re-renders vertical clips from the source video
    based on user-adjusted start/end points, updated titles, and hook captions.
    Re-generates 2 distinct covers & docs per clip, updates DB, and returns updated project.
    """
    proj = HistoryManager.get_project_by_id(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    progress_job_id = payload.get("_progress_job_id")
    _set_editor_render_progress(progress_job_id, 5, "Preparing source", "Validating the original video and edited clips")

    source_video = proj.get("source_video")
    if not source_video or not Path(source_video).is_file():
        for d in [UPLOADS_DIR, TEMP_DIR]:
            matches = list(d.glob(f"*{project_id[:8]}*.mp4"))
            for match in matches:
                if match.is_file():
                    source_video = str(match)
                    break
            if source_video and Path(source_video).is_file():
                break
    if not source_video or not Path(source_video).is_file():
        raise HTTPException(status_code=404, detail="Source video file not found on disk")

    editor_project = payload.get("editor_project") or payload.get("project")
    if editor_project is not None and not isinstance(editor_project, dict):
        raise HTTPException(status_code=400, detail="editor_project must be an object")

    source_duration = proj.get("duration", 0)
    normalized_editor_project = None
    try:
        if isinstance(editor_project, dict):
            normalized_editor_project = normalize_editor_project(editor_project, source_duration)
        export_mode = payload.get(
            "export_mode",
            normalized_editor_project.get("mode", "individual") if normalized_editor_project else "individual"
        )
        if export_mode not in ("individual", "sequence"):
            raise ValueError("export_mode must be 'individual' or 'sequence'")
        submitted_clips = payload.get("clips")
        if submitted_clips is None and normalized_editor_project:
            submitted_clips = normalized_editor_project.get("clips", [])
        if not isinstance(submitted_clips, list) or not submitted_clips:
            raise ValueError("No clips provided to render")
        render_project = normalize_editor_project({
            "fps": normalized_editor_project.get("fps", 30) if normalized_editor_project else 30,
            "mode": export_mode,
            "clips": submitted_clips
        }, source_duration)
        raw_clips = render_project["clips"]
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    for index, clip in enumerate(raw_clips):
        if clip["end"] - clip["start"] < 3.0:
            raise HTTPException(status_code=400, detail=f"Clip {index + 1} must be at least 3 seconds long")

    if export_mode == "sequence":
        raw_clips.sort(key=lambda clip: clip["timelineStartSec"])
        timeline_cursor = 0.0
        frame_tolerance = 1.0 / render_project["fps"]
        for index, clip in enumerate(raw_clips):
            if abs(clip["timelineStartSec"] - timeline_cursor) > frame_tolerance:
                raise HTTPException(
                    status_code=400,
                    detail="Sequence clips must be arranged contiguously on the timeline."
                )
            timeline_cursor += clip["timelineDurationSec"]

    studio_settings = (
        normalized_editor_project.get("settings", {})
        if normalized_editor_project else {}
    )
    if not isinstance(studio_settings, dict):
        studio_settings = {}

    if not raw_clips:
        raise HTTPException(status_code=400, detail="No clips provided to render")

    segments = proj.get("transcript_segments", [])
    if not segments:
        _set_editor_render_progress(
            progress_job_id, 7, "Transcribing audio",
            "Creating word-level captions for your selected clips."
        )
        transcript_result = AudioTranscriber(model_size=DEFAULT_CONFIG["whisper_model"], device="auto").transcribe(source_video)
        segments = transcript_result.get("segments", [])
        if not HistoryManager.save_project_transcript(project_id, segments):
            raise HTTPException(status_code=500, detail="Could not save the generated transcript.")

    detector = ViralDetector()
    tracker = SmartFaceTracker()
    renderer = VideoRenderer()

    rendered_clips = []
    total_clips = len(raw_clips)

    for idx, c_in in enumerate(raw_clips):
        progress_base = 8 + (idx / total_clips) * 82
        progress_span = 82 / total_clips
        clip_label = f"Clip {idx + 1} of {total_clips}"
        _set_editor_render_progress(
            progress_job_id, progress_base, "Analyzing framing",
            f"{clip_label}: preparing safe framing and crop settings"
        )
        start_sec = max(0.0, float(c_in.get("start", c_in.get("start_sec", 0.0))))
        end_sec = float(c_in.get("end", c_in.get("end_sec", start_sec + 30.0)))
        if end_sec <= start_sec:
            end_sec = start_sec + 30.0
        duration = max(3.0, end_sec - start_sec)

        raw_topic = c_in.get("title") or c_in.get("topic") or f"Viral Clip {idx + 1}"
        safe_topic_name = sanitize_topic_filename(raw_topic)
        hook_text = c_in.get("hook", "") or raw_topic
        show_headline_banner = bool(c_in.get(
            "show_headline_banner", studio_settings.get("show_headline_banner", True)
        ))
        subtitle_style = c_in.get("subtitle_style", studio_settings.get("subtitle_style", "hormozi"))
        layout_mode = c_in.get("layout_mode", studio_settings.get("layout_mode", "speaker_focus"))
        top_padding = float(c_in.get("top_padding", studio_settings.get("top_padding", 0.0)))
        bottom_padding = float(c_in.get("bottom_padding", studio_settings.get("bottom_padding", 0.0)))
        canvas_top_space = int(c_in.get("canvas_top_space", studio_settings.get("canvas_top_space", 450)))
        canvas_bg = c_in.get("canvas_bg", studio_settings.get("canvas_bg", "solid_black"))
        color_preset = c_in.get("color_preset", studio_settings.get("color_preset", "none"))
        watermark_text = c_in.get("watermark", c_in.get(
            "watermark_text", studio_settings.get("watermark", "")
        ))
        watermark_position = c_in.get(
            "watermark_position", studio_settings.get("watermark_position", "top_right")
        )
        progress_bar_color = c_in.get(
            "progress_bar_color", studio_settings.get("progress_bar_color")
        )
        enable_hook_zoom = bool(c_in.get(
            "enable_hook_zoom", studio_settings.get("enable_hook_zoom", False)
        ))
        caption_font_size = c_in.get("caption_font_size", studio_settings.get("caption_font_size"))
        caption_bottom_margin = c_in.get(
            "caption_bottom_margin", studio_settings.get("caption_bottom_margin")
        )
        headline_top_margin = c_in.get(
            "headline_top_margin", studio_settings.get("headline_top_margin")
        )
        voice_clarifier = bool(c_in.get("voice_clarifier", True))
        pitch_preset = c_in.get("pitch_preset", "none")
        custom_pitch = c_in.get("custom_pitch")
        custom_tempo = c_in.get("custom_tempo")
        if isinstance(studio_settings, dict):
            voice_clarifier = bool(studio_settings.get("voice_clarifier", voice_clarifier))
            pitch_preset = studio_settings.get("pitch_preset", pitch_preset)
            bgm_track = studio_settings.get("bgm_track", "none")
            bgm_volume = float(studio_settings.get("bgm_volume", 0.12))
        else:
            bgm_track = "none"
            bgm_volume = 0.12

        # Word alignment for subtitles
        words = []
        if c_in.get("words") and isinstance(c_in["words"], list) and len(c_in["words"]) > 0:
            words = c_in["words"]
        else:
            matching_texts = []
            matching_words = []
            for s in segments:
                s_st = float(s.get("start", 0))
                s_en = float(s.get("end", 0))
                s_tx = s.get("text", "").strip()
                if s_st <= end_sec and s_en >= start_sec and s_tx:
                    matching_texts.append(s_tx)
                    for word in s.get("words", []):
                        word_start = float(word.get("start", 0))
                        word_end = float(word.get("end", word_start))
                        if word_end >= start_sec and word_start <= end_sec:
                            matching_words.append(dict(word))
            if matching_words:
                words = matching_words
            else:
                full_text = " ".join(matching_texts)
                approx_words = full_text.split()
                w_dur = duration / max(1, len(approx_words))
                for i, w in enumerate(approx_words):
                    words.append({
                        "word": w,
                        "start": round(start_sec + i * w_dur, 2),
                        "end": round(start_sec + (i + 0.9) * w_dur, 2)
                    })

        word_case = str(c_in.get("word_case", "upper")).lower()
        for word in words:
            text = str(word.get("word", ""))
            if word_case == "upper":
                word["word"] = text.upper()
            elif word_case == "lower":
                word["word"] = text.lower()
            elif word_case == "title":
                word["word"] = text.title()

        # Calculate padding and spaces
        top_pct = max(0.0, min(45.0, float(top_padding))) / 100.0
        bottom_pct = max(0.0, min(45.0, float(bottom_padding))) / 100.0
        if top_pct + bottom_pct > 0.80:
            scale_pad = 0.80 / (top_pct + bottom_pct)
            top_pct *= scale_pad
            bottom_pct *= scale_pad
        has_padding = (top_pct > 0 or bottom_pct > 0)
        top_pad_px = int(round(1920 * top_pct))
        bottom_pad_px = int(round(1920 * bottom_pct))
        available_h = max(100, 1920 - top_pad_px - bottom_pad_px)
        fit_top_space = max(top_pad_px, max(80, min(950, canvas_top_space))) if not has_padding else top_pad_px
        fit_video_h = min(608, available_h)

        crop_filter, actual_layout = tracker.build_layout_filter(
            video_path=source_video,
            start_sec=start_sec,
            duration=duration,
            layout_mode=layout_mode,
            top_padding=top_padding,
            bottom_padding=bottom_padding,
            canvas_bg=canvas_bg,
            target_w=1080,
            target_h=1920,
            enable_hook_zoom=False,
            canvas_top_space=canvas_top_space
        )

        _set_editor_render_progress(
            progress_job_id, progress_base + progress_span * 0.12, "Preparing subtitles",
            f"{clip_label}: aligning caption timing and visual style"
        )
        ass_path = TEMP_DIR / f"timeline_{project_id[:8]}_{idx}_{int(time.time())}.ass"
        SubtitleGenerator.create_ass_file(
            words=words,
            output_path=ass_path,
            style_key=subtitle_style,
            words_per_batch=3,
            clip_start_offset=start_sec,
            clip_duration=duration,
            topic_headline=hook_text,
            show_headline_banner=show_headline_banner and bool(hook_text),
            enable_auto_emojis=bool(c_in.get(
                "inject_emojis", studio_settings.get("inject_emojis", True)
            )),
            layout_mode=actual_layout,
            top_space=fit_top_space,
            video_h=fit_video_h,
            top_padding=top_padding,
            bottom_padding=bottom_padding,
            caption_font_size=int(caption_font_size) if caption_font_size is not None else None,
            caption_bottom_margin=int(caption_bottom_margin) if caption_bottom_margin is not None else None,
            headline_top_margin=int(headline_top_margin) if headline_top_margin is not None else None,
            top_caption_style=str(c_in.get("top_caption_style", studio_settings.get("top_caption_style", "editorial_glass"))),
            caption_overrides=c_in.get("caption_overrides", studio_settings.get("caption_overrides"))
        )

        # Output folder organization
        clip_folder_name = f"Clip_{idx+1}_{safe_topic_name}"
        clip_dir = OUTPUTS_DIR / clip_folder_name
        clip_dir.mkdir(parents=True, exist_ok=True)
        out_filename = f"{safe_topic_name}.mp4"
        folder_video_path = clip_dir / out_filename

        _set_editor_render_progress(
            progress_job_id, progress_base + progress_span * 0.24, "Rendering video",
            f"{clip_label}: FFmpeg is encoding video and audio; this stage may take a few minutes"
        )
        def on_render_progress(percent: float):
            overall_progress = progress_base + progress_span * (0.24 + 0.46 * percent / 100.0)
            _set_editor_render_progress(
                progress_job_id,
                overall_progress,
                "Rendering video",
                f"{clip_label}: video and audio encoding is {round(percent)}% complete"
            )

        rendered_path = renderer.render_clip(
            video_path=source_video,
            start_sec=start_sec,
            duration=duration,
            crop_filter=crop_filter,
            ass_subtitle_path=str(ass_path),
            output_filename=out_filename,
            color_preset=color_preset,
            watermark_text=watermark_text,
            watermark_position=watermark_position,
            enable_punch_in_zoom=enable_hook_zoom,
            progress_bar_color=progress_bar_color,
            enable_voice_clarifier=voice_clarifier,
            enable_loudnorm=voice_clarifier,
            pitch_preset=pitch_preset,
            custom_pitch=float(custom_pitch) if custom_pitch is not None else None,
            custom_tempo=float(custom_tempo) if custom_tempo is not None else None,
            audio_volume=float(c_in.get("audioVolume", 1.0)),
            bgm_track=bgm_track,
            bgm_volume=bgm_volume,
            progress_cb=on_render_progress if progress_job_id else None
        )
        if rendered_path.exists() and folder_video_path.resolve() != rendered_path.resolve():
            try:
                shutil.copy2(str(rendered_path), str(folder_video_path))
            except Exception as cpy_err:
                print(f"[Folder Video Warning] {cpy_err}")

        _set_editor_render_progress(
            progress_job_id, progress_base + progress_span * 0.70, "Generating thumbnails",
            f"{clip_label}: creating cover images"
        )
        cover_copies = TikTokThumbnailDesigner.generate_ai_copy_variations(
            topic=raw_topic,
            title=raw_topic,
            hook=hook_text,
            transcript=" ".join(w.get("word", "") for w in words),
            archetypes=[v[2] for v in TikTokThumbnailDesigner.COVER_VARIANTS],
        )
        cover_titles = TikTokThumbnailDesigner.cover_titles(raw_topic, hook_text)
        generated_covers = []
        for v_idx, (t_suffix, t_style, t_arch, t_pos) in enumerate(TikTokThumbnailDesigner.COVER_VARIANTS):
            t_label = t_style.replace("_", " ")
            cover_copy = cover_copies.get(t_arch) or {}
            t_filename = f"{safe_topic_name}_{t_suffix}.jpg"
            t_folder_path = clip_dir / t_filename
            t_flat_path = OUTPUTS_DIR / t_filename
            try:
                TikTokThumbnailDesigner.create_tiktok_thumbnail(
                    video_path=str(rendered_path),
                    output_jpg_path=str(t_folder_path),
                    topic=raw_topic,
                    title=cover_titles[v_idx],
                    hook=hook_text,
                    transcript=" ".join(w.get("word", "") for w in words),
                    crop_filter=crop_filter,
                    source_clean_video=source_video,
                    timestamp_sec=start_sec + max(0.8, duration * t_pos),
                    frame_window_sec=max(1.5, duration * 0.3),
                    copy_data=cover_copy,
                    style=t_style,
                    archetype=t_arch,
                )
                if t_folder_path.exists():
                    shutil.copy2(str(t_folder_path), str(t_flat_path))
                    generated_covers.append(f"{clip_folder_name}/{t_filename}")
            except Exception as t_err:
                print(f"[Thumbnail Error] {t_label}: {t_err}")
                try:
                    renderer.generate_thumbnail(str(rendered_path), str(t_folder_path), timestamp_sec=1.0)
                    if t_folder_path.exists():
                        shutil.copy2(str(t_folder_path), str(t_flat_path))
                        generated_covers.append(f"{clip_folder_name}/{t_filename}")
                except Exception:
                    pass

        default_cover = generated_covers[0] if generated_covers else f"{safe_topic_name}.jpg"

        _set_editor_render_progress(
            progress_job_id, progress_base + progress_span * 0.90, "Preparing clip details",
            f"{clip_label}: generating social copy and project documents"
        )
        # Generate Social Media Kit & Docs
        part_info = f"Part {idx + 1}"
        proj_summary = (proj or {}).get("podcast_summary") or {}
        proj_ctx = " | ".join(
            part for part in (
                f"Main topic: {proj_summary.get('main_topic') or proj.get('title', '')}" if (proj_summary.get("main_topic") or proj.get("title")) else "",
                f"Overview: {proj_summary.get('overview', '')}" if proj_summary.get("overview") else "",
            ) if part
        )
        clip_transcript = " ".join(w.get("word", "") for w in words)
        social_kit = detector.generate_social_kit(
            title=raw_topic,
            hook=hook_text,
            transcript=clip_transcript,
            series_part=part_info,
            video_context=proj_ctx,
        )
        social_kit["top_caption"] = hook_text
        social_kit["video_overview"] = proj_summary.get("overview") or proj_summary.get("main_topic", "")
        clip_brief = ClipBriefAgent().create_brief(
            transcript=clip_transcript,
            topic=raw_topic,
            title=raw_topic,
            hook=hook_text,
            video_context=proj_ctx,
        )
        social_kit["clip_brief"] = clip_brief
        clip_data_for_docs = {
            "topic": raw_topic,
            "title": raw_topic,
            "filename": out_filename,
            "part_info": part_info,
            "start_sec": start_sec,
            "end_sec": end_sec,
            "duration": round(duration, 2),
            "hook": hook_text,
            "top_caption": hook_text,
            "video_overview": social_kit["video_overview"],
            "clip_brief": clip_brief,
            "social_kit": social_kit
        }
        try:
            clip_docs_paths = create_clip_docs_files(clip_data_for_docs, output_dir=clip_dir, base_name=safe_topic_name)
        except Exception as doc_err:
            print(f"[Timeline Docs Warning] {doc_err}")
            clip_docs_paths = {}

        clip_id = c_in.get("id") or str(uuid.uuid4())
        rendered_clips.append({
            "id": clip_id,
            "project_id": project_id,
            "topic": raw_topic,
            "title": raw_topic,
            "hook": hook_text,
            "virality_score": int(c_in.get("virality_score", 92)),
            "narrative_breakdown": {
                "hook_score": 92,
                "story_score": 90,
                "conclusion_score": 91
            },
            "start": start_sec,
            "end": end_sec,
            "start_sec": start_sec,
            "end_sec": end_sec,
            "duration": round(duration, 2),
            "output_file": str(folder_video_path if folder_video_path.exists() else rendered_path),
            "filename": out_filename,
            "folder_name": clip_folder_name,
            "folder_video": f"{clip_folder_name}/{safe_topic_name}.mp4",
            "cover": default_cover,
            "covers": generated_covers,
            "docs_file": f"{clip_folder_name}/{safe_topic_name}_docs.docx",
            "docs_paths": clip_docs_paths,
            "clip_brief": clip_brief,
            "part_info": part_info,
            "series_id": project_id[:8],
            "subtitle_style": subtitle_style,
            "layout_mode": actual_layout,
            "top_padding": float(top_padding),
            "bottom_padding": float(bottom_padding),
            "social_kit": social_kit,
            "words": words
        })
        _set_editor_render_progress(
            progress_job_id, progress_base + progress_span * 0.98, "Finishing clip",
            f"{clip_label}: saving generated files"
        )

    if normalized_editor_project:
        if not HistoryManager.save_editor_project(
            project_id, normalized_editor_project, normalized_editor_project.get("title")
        ):
            raise HTTPException(status_code=500, detail="Failed to persist editor state")
    if payload.get("persist_clips") is not False:
        HistoryManager.replace_project_clips(project_id, rendered_clips)

    sequence_filename = None
    if export_mode == "sequence":
        sequence_filename = _concat_editor_sequence(rendered_clips, progress_job_id)

    updated_project = HistoryManager.get_project_by_id(project_id)
    _set_editor_render_progress(progress_job_id, 98, "Saving project", "Updating the project library")
    return {
        "status": "success",
        "project": updated_project,
        "clips": rendered_clips,
        "sequence_url": f"/media/{sequence_filename}" if sequence_filename else None
    }

@app.delete("/api/clips/{clip_id}")
async def delete_clip_by_id(clip_id: str):
    """Deletes a single clip and its video file."""
    HistoryManager.delete_single_clip(clip_id)
    return {"status": "success", "deleted_clip_id": clip_id}

@app.get("/api/outputs")
def list_outputs():
    """List all previously generated clips."""
    # First check HistoryManager
    all_projects = HistoryManager.get_all_projects()
    if all_projects:
        flat_clips = []
        for p in all_projects:
            for c in p.get("clips", []):
                flat_clips.append({
                    **c,
                    "project_title": p.get("title", "Podcast Session"),
                    "project_id": p.get("id")
                })
        return {"clips": flat_clips}

    # Fallback to direct output directory scanning
    clips = []
    for f in OUTPUTS_DIR.glob("*.mp4"):
        stat = f.stat()
        clips.append({
            "filename": f.name,
            "title": f.stem.replace("_", " ").title(),
            "duration": 30.0,
            "virality_score": 92,
            "subtitle_style": "Hormozi",
            "created_at": stat.st_mtime
        })
    clips.sort(key=lambda x: x["created_at"], reverse=True)
    return {"clips": clips}

@app.get("/api/video/{filename}")
def stream_video(filename: str):
    """Stream vertical video file with byte-range support."""
    video_path = _safe_child(OUTPUTS_DIR, filename)
    if not video_path or not video_path.is_file():
        raise HTTPException(status_code=404, detail="Video file not found")
    return FileResponse(
        path=str(video_path),
        media_type="video/mp4",
        filename=filename
    )

@app.get("/api/projects/{project_id}/download-zip")
def download_project_zip(project_id: str):
    """Downloads generated clips with two distinct covers and documentation per clip."""
    all_projects = HistoryManager.get_all_projects()
    project = next((p for p in all_projects if p["id"] == project_id), None)
    if not project or not project.get("clips"):
        raise HTTPException(status_code=404, detail="Project or clips not found")

    raw_title = project.get("title", "project")
    safe_title = sanitize_topic_filename(raw_title or "project")
    filename = f"{safe_title}_all_clips.zip"
    zip_path = TEMP_DIR / f"{project_id}_{filename}"

    with zipfile.ZipFile(zip_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        package_clips_into_zip(zf, project["clips"], session_title=raw_title)

    return FileResponse(
        path=str(zip_path),
        filename=filename,
        media_type="application/zip"
    )

@app.get("/api/jobs/{job_id}/download-zip")
def download_job_zip(job_id: str):
    """Downloads generated clips with two distinct covers and documentation per clip."""
    if job_id not in JOBS or not JOBS[job_id].get("result"):
        raise HTTPException(status_code=404, detail="Job or clips not found")

    clips = JOBS[job_id]["result"].get("clips", [])
    if not clips:
        raise HTTPException(status_code=404, detail="No clips available in this session")

    session_name = f"ClipForge_Session_{job_id[:8]}"
    filename = f"{session_name}_all_clips.zip"
    zip_path = TEMP_DIR / f"{job_id}_{filename}"

    with zipfile.ZipFile(zip_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        package_clips_into_zip(zf, clips, session_title=session_name)

    return FileResponse(
        path=str(zip_path),
        filename=filename,
        media_type="application/zip"
    )

@app.get("/api/projects/{project_id}/download-docs")
def download_project_docs(project_id: str, format: str = "docx"):
    """Downloads a docs file containing topic, title, and hashtags for all clips in the project."""
    all_projects = HistoryManager.get_all_projects()
    project = next((p for p in all_projects if p["id"] == project_id), None)
    if not project or not project.get("clips"):
        raise HTTPException(status_code=404, detail="Project or clips not found")

    raw_title = project.get("title", "Project")
    safe_title = sanitize_topic_filename(raw_title or "session")
    if format.lower() == "txt":
        content = generate_session_text(project["clips"], session_title=raw_title)
        return Response(
            content=content,
            media_type="text/plain; charset=utf-8",
            headers={"Content-Disposition": f"attachment; filename={safe_title}_clips_info.txt"}
        )
    docx_bytes = generate_session_docx(project["clips"], session_title=raw_title)
    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename={safe_title}_clips_info.docx"}
    )

@app.get("/api/jobs/{job_id}/download-docs")
def download_job_docs(job_id: str, format: str = "docx"):
    """Downloads a docs file containing topic, title, and hashtags for all clips in the active job session."""
    if job_id not in JOBS or not JOBS[job_id].get("result"):
        raise HTTPException(status_code=404, detail="Job or clips not found")

    clips = JOBS[job_id]["result"].get("clips", [])
    if not clips:
        raise HTTPException(status_code=404, detail="No clips available in this session")

    session_name = f"ClipForge_Session_{job_id[:8]}"
    if format.lower() == "txt":
        content = generate_session_text(clips, session_title=session_name)
        return Response(
            content=content,
            media_type="text/plain; charset=utf-8",
            headers={"Content-Disposition": f"attachment; filename={session_name}_clips_info.txt"}
        )
    docx_bytes = generate_session_docx(clips, session_title=session_name)
    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename={session_name}_clips_info.docx"}
    )

# ==== Quiz Studio
QUIZ_JOBS: Dict[str, Dict[str, Any]] = {}
QUIZ_JOBS_LOCK = threading.Lock()
QUIZ_JOBS_MAX = 50
QUIZ_RENDER_SEMAPHORE = threading.Semaphore(1)
QUIZ_ID_RE = re.compile(r"^[a-f0-9]{32}$")
QUIZ_ASSET_RE = re.compile(r"^[a-f0-9]{32}\.(png|jpg|jpeg|webp)$")
QUIZ_COMPOSERS: Dict[str, Any] = {}
QUIZ_COMPOSERS_LOCK = threading.Lock()
QUIZ_SAMPLE = {"title": "Sample", "questions": [{
    "question": "Which planet is known as the Red Planet?",
    "options": [{"id": "A", "text": "Earth"}, {"id": "B", "text": "Mars"}, {"id": "C", "text": "Venus"}, {"id": "D", "text": "Jupiter"}],
    "correctAnswer": "B", "explanation": "Iron oxide on its surface makes Mars look red."}]}


def _quiz_project_or_404(quiz_id: str) -> Dict[str, Any]:
    if not QUIZ_ID_RE.match(quiz_id or ""):
        raise HTTPException(status_code=404, detail="Quiz project not found")
    project = HistoryManager.get_quiz_project(quiz_id)
    if not project:
        raise HTTPException(status_code=404, detail="Quiz project not found")
    return project


def _prune_quiz_jobs():
    # Caller must hold QUIZ_JOBS_LOCK. Keep the newest jobs; never evict active ones.
    if len(QUIZ_JOBS) <= QUIZ_JOBS_MAX:
        return
    for job_id, job in sorted(QUIZ_JOBS.items(), key=lambda kv: kv[1].get("created_at") or 0):
        if len(QUIZ_JOBS) <= QUIZ_JOBS_MAX:
            break
        if job.get("status") not in ("queued", "running"):
            QUIZ_JOBS.pop(job_id, None)


def _set_quiz_job(job_id: str, **fields):
    with QUIZ_JOBS_LOCK:
        job = QUIZ_JOBS.get(job_id)
        if job and job["status"] in ("queued", "running"):
            if "progress" in fields:
                fields["progress"] = max(job.get("progress", 0), round(min(100.0, float(fields["progress"])), 1))
            job.update(fields)
            _prune_quiz_jobs()


def _public_quiz_job(job: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in job.items() if not k.startswith("_")}


def _run_quiz_parse(job_id: str, text: str):
    _set_quiz_job(job_id, status="running", stage="Reading quiz", progress=5)
    try:
        quiz = parse_quiz_text(
            text, progress=lambda done, total: _set_quiz_job(
                job_id, progress=10 + 85 * done / max(1, total), stage="Local AI reading unclear questions", detail=f"Block {done} of {total}"
            )
        )
        _set_quiz_job(job_id, status="completed", stage="Done", progress=100, result=quiz_used.mark(quiz))
    except Exception as exc:
        _set_quiz_job(job_id, status="failed", stage="Parse failed", error=str(exc)[:500])


@app.post("/api/quiz/parse", status_code=202)
def start_quiz_parse(payload: Dict[str, Any] = Body(...)):
    text = payload.get("text")
    if not isinstance(text, str) or not text.strip():
        raise HTTPException(status_code=400, detail="Paste a quiz first")
    if len(text) > 2_000_000:
        raise HTTPException(status_code=413, detail="Quiz text is too large (2 MB max)")
    job_id = uuid.uuid4().hex
    with QUIZ_JOBS_LOCK:
        QUIZ_JOBS[job_id] = {"job_id": job_id, "kind": "parse", "status": "queued", "progress": 0, "stage": "Queued", "created_at": time.time()}
    threading.Thread(target=_run_quiz_parse, args=(job_id, text), daemon=True).start()
    return {"job_id": job_id, "status": "queued"}


def _start_quiz_job(kind: str, target, *args) -> Dict[str, Any]:
    job_id = uuid.uuid4().hex
    with QUIZ_JOBS_LOCK:
        QUIZ_JOBS[job_id] = {"job_id": job_id, "kind": kind, "status": "queued", "progress": 0, "stage": "Queued", "created_at": time.time()}
    threading.Thread(target=target, args=(job_id, *args), daemon=True).start()
    return {"job_id": job_id, "status": "queued"}


def _run_quiz_generate(job_id: str, spec: Dict[str, Any]):
    _set_quiz_job(job_id, status="running", stage="AI is writing questions", progress=5)
    try:
        quiz = generate_quiz(**spec, progress=lambda done, total: _set_quiz_job(
            job_id, progress=5 + 90 * done / max(1, total), stage="AI is writing questions", detail=f"{done} of {total}"))
        _set_quiz_job(job_id, status="completed", stage="Done", progress=100, result=quiz_used.mark(quiz))
    except Exception as exc:
        _set_quiz_job(job_id, status="failed", stage="Generation failed", error=str(exc)[:500])


def _run_quiz_fact_check(job_id: str, quiz: Dict[str, Any]):
    _set_quiz_job(job_id, status="running", stage="AI is checking answers", progress=5)
    try:
        checks = quiz_fact_check(quiz, progress=lambda done, total: _set_quiz_job(
            job_id, progress=5 + 90 * done / max(1, total), stage="AI is checking answers", detail=f"{done} of {total}"))
        _set_quiz_job(job_id, status="completed", stage="Done", progress=100, result={"checks": checks})
    except Exception as exc:
        _set_quiz_job(job_id, status="failed", stage="Fact-check failed", error=str(exc)[:500])


@app.post("/api/quiz/generate", status_code=202)
def start_quiz_generate(payload: Dict[str, Any] = Body(...)):
    topic = payload.get("topic")
    if not isinstance(topic, str) or not topic.strip():
        raise HTTPException(status_code=400, detail="Give a topic")
    if len(topic) > 200:
        raise HTTPException(status_code=400, detail="Topic is too long (200 characters max)")
    try:
        count, options = int(payload.get("count") or 10), int(payload.get("options") or 4)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="count and options must be numbers")
    if not 1 <= count <= QUIZ_GEN_MAX:
        raise HTTPException(status_code=400, detail=f"count must be 1 to {QUIZ_GEN_MAX}")
    if not 2 <= options <= 6:
        raise HTTPException(status_code=400, detail="options must be 2 to 6")
    difficulty = payload.get("difficulty") or "mixed"
    if difficulty not in QUIZ_GEN_LEVELS:
        raise HTTPException(status_code=400, detail="Unknown difficulty")
    language = payload.get("language") or "English"
    if not isinstance(language, str) or len(language) > 30:
        raise HTTPException(status_code=400, detail="language must be a short name like English")
    kind = payload.get("kind") or "mcq"
    if kind not in ("mcq", "tf"):
        raise HTTPException(status_code=400, detail="kind must be mcq or tf")
    spec = {"topic": topic, "count": count, "difficulty": difficulty, "options": options, "language": language, "kind": kind}
    return _start_quiz_job("generate", _run_quiz_generate, spec)


def _run_quiz_replace_used(job_id: str, quiz: Dict[str, Any], only):
    _set_quiz_job(job_id, status="running", stage="AI is writing new questions", progress=5)
    try:
        quiz["category"] = quiz.get("category") or quiz_detect_category(quiz)
        swaps = quiz_replace_used(quiz, quiz_used.questions(limit=100000), only=only, progress=lambda done, total: _set_quiz_job(
            job_id, progress=5 + 90 * done / max(1, total), stage="AI is writing new questions", detail=f"{done} of {total}"))
        _set_quiz_job(job_id, status="completed", stage="Done", progress=100, result={"swaps": swaps, "category": quiz["category"]})
    except Exception as exc:
        _set_quiz_job(job_id, status="failed", stage="Replace failed", error=str(exc)[:500])


@app.post("/api/quiz/replace-used", status_code=202)
def start_quiz_replace_used(payload: Dict[str, Any] = Body(...)):
    quiz = payload.get("quiz")
    if not isinstance(quiz, dict) or not isinstance(quiz.get("questions"), list) or not quiz["questions"]:
        raise HTTPException(status_code=400, detail="Add questions first")
    if len(quiz["questions"]) > 500:
        raise HTTPException(status_code=413, detail="Too many questions (500 max)")
    only = payload.get("indexes")
    if only is not None and (not isinstance(only, list) or not all(isinstance(i, int) for i in only) or len(only) > 500):
        raise HTTPException(status_code=400, detail="indexes must be a list of question numbers")
    quiz = quiz_used.mark(validate_quiz(quiz))
    if only is None and not any(q.get("usedBefore") for q in quiz["questions"]):
        raise HTTPException(status_code=400, detail="No questions were used in earlier videos")
    if only is not None and not any(0 <= i < len(quiz["questions"]) for i in only):
        raise HTTPException(status_code=400, detail="Pick at least one question")
    return _start_quiz_job("replace_used", _run_quiz_replace_used, quiz, None if only is None else set(only))


def _quiz_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    quiz = payload.get("quiz")
    if not isinstance(quiz, dict) or not isinstance(quiz.get("questions"), list) or not quiz["questions"]:
        raise HTTPException(status_code=400, detail="Add questions first")
    if len(quiz["questions"]) > 500:
        raise HTTPException(status_code=413, detail="Too many questions (500 max)")
    if quiz.get("category") is not None and not isinstance(quiz["category"], str):
        raise HTTPException(status_code=400, detail="category must be text")
    return validate_quiz(quiz)


def _run_quiz_add_more(job_id: str, quiz: Dict[str, Any], count: int):
    _set_quiz_job(job_id, status="running", stage="AI is writing more questions", progress=5)
    try:
        made = quiz_add_more(quiz, count, quiz_used.questions(limit=100000), progress=lambda done, total: _set_quiz_job(
            job_id, progress=5 + 90 * done / max(1, total), stage="AI is writing more questions", detail=f"{done} of {total}"))
        _set_quiz_job(job_id, status="completed", stage="Done", progress=100, result=made)
    except Exception as exc:
        _set_quiz_job(job_id, status="failed", stage="Add more failed", error=str(exc)[:500])


@app.post("/api/quiz/add-more", status_code=202)
def start_quiz_add_more(payload: Dict[str, Any] = Body(...)):
    quiz = _quiz_payload(payload)
    count = payload.get("count", 5)
    if not isinstance(count, int) or not 1 <= count <= QUIZ_GEN_MAX:
        raise HTTPException(status_code=400, detail=f"count must be 1 to {QUIZ_GEN_MAX}")
    return _start_quiz_job("add_more", _run_quiz_add_more, quiz, count)


def _run_quiz_fix(job_id: str, quiz: Dict[str, Any], only):
    _set_quiz_job(job_id, status="running", stage="AI is completing questions", progress=5)
    try:
        swaps = quiz_fix_questions(quiz, only=only, progress=lambda done, total: _set_quiz_job(
            job_id, progress=5 + 90 * done / max(1, total), stage="AI is completing questions", detail=f"{done} of {total}"))
        _set_quiz_job(job_id, status="completed", stage="Done", progress=100, result={"swaps": swaps})
    except Exception as exc:
        _set_quiz_job(job_id, status="failed", stage="Fix failed", error=str(exc)[:500])


@app.post("/api/quiz/fix", status_code=202)
def start_quiz_fix(payload: Dict[str, Any] = Body(...)):
    quiz = _quiz_payload(payload)
    only = payload.get("indexes")
    if only is not None and (not isinstance(only, list) or not all(isinstance(i, int) for i in only) or len(only) > 500):
        raise HTTPException(status_code=400, detail="indexes must be a list of question numbers")
    return _start_quiz_job("fix", _run_quiz_fix, quiz, None if only is None else set(only))


@app.post("/api/quiz/factcheck", status_code=202)
def start_quiz_fact_check(payload: Dict[str, Any] = Body(...)):
    quiz = payload.get("quiz")
    if not isinstance(quiz, dict) or not isinstance(quiz.get("questions"), list) or not quiz["questions"]:
        raise HTTPException(status_code=400, detail="Add questions first")
    if len(quiz["questions"]) > 500:
        raise HTTPException(status_code=413, detail="Too many questions (500 max)")
    return _start_quiz_job("factcheck", _run_quiz_fact_check, quiz)


@app.post("/api/quiz/oddone")
def generate_odd_one_out_route(payload: Dict[str, Any] = Body(...)):
    try:
        count = int(payload.get("count") or 20)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="count must be a number")
    if not 1 <= count <= ODD_ONE_MAX:
        raise HTTPException(status_code=400, detail=f"count must be 1 to {ODD_ONE_MAX}")
    difficulty = payload.get("difficulty") or "ramp"
    charset = payload.get("charset") or "mixed"
    if difficulty != "ramp" and difficulty not in ODD_ONE_SIZES:
        raise HTTPException(status_code=400, detail="Unknown difficulty")
    if charset not in ODD_ONE_SETS:
        raise HTTPException(status_code=400, detail="Unknown character set")
    return validate_quiz(generate_odd_one_out(count, difficulty, charset))


@app.post("/api/quiz/wordguess")
def generate_word_guess_route(payload: Dict[str, Any] = Body(...)):
    try:
        count = int(payload.get("count") or 20)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="count must be a number")
    if not 1 <= count <= WORD_MAX:
        raise HTTPException(status_code=400, detail=f"count must be 1 to {WORD_MAX}")
    difficulty = payload.get("difficulty") or "ramp"
    category = payload.get("category") or "mixed"
    words = str(payload.get("words") or "")
    if difficulty != "ramp" and difficulty not in WORD_LEVELS:
        raise HTTPException(status_code=400, detail="Unknown difficulty")
    if category not in WORD_CATEGORIES:
        raise HTTPException(status_code=400, detail="Unknown category")
    if len(words) > 20000:
        raise HTTPException(status_code=413, detail="Word list is too long")
    quiz = generate_word_guess(count, difficulty, category, words)
    if words.strip() and not quiz["questions"]:
        raise HTTPException(status_code=400, detail="No usable words. Use letters only, one word per line.")
    return validate_quiz(quiz)


def _run_quiz_topic_words(job_id: str, topic: str, count: int, difficulty: str, language: str):
    _set_quiz_job(job_id, status="running", stage="AI is picking words", progress=10)
    try:
        picked = quiz_topic_words(topic, count, language)
        quiz = generate_word_guess(len(picked["words"]), difficulty, "mixed", "\n".join(picked["words"]))
        quiz["title"] = picked["title"]
        _set_quiz_job(job_id, status="completed", stage="Done", progress=100, result=quiz_used.mark(validate_quiz(quiz)))
    except Exception as exc:
        _set_quiz_job(job_id, status="failed", stage="Could not pick words", error=str(exc)[:500])


@app.post("/api/quiz/wordlist-ai", status_code=202)
def start_quiz_topic_words(payload: Dict[str, Any] = Body(...)):
    topic = payload.get("topic")
    if not isinstance(topic, str) or not topic.strip() or len(topic) > 80:
        raise HTTPException(status_code=400, detail="Give a topic of up to 80 characters")
    count = payload.get("count", 10)
    if not isinstance(count, int) or not 1 <= count <= WORD_MAX:
        raise HTTPException(status_code=400, detail=f"count must be 1 to {WORD_MAX}")
    difficulty = payload.get("difficulty") or "easy"
    if difficulty != "ramp" and difficulty not in WORD_LEVELS:
        raise HTTPException(status_code=400, detail="Unknown difficulty")
    language = payload.get("language") or "English"
    if not isinstance(language, str) or len(language) > 30:
        raise HTTPException(status_code=400, detail="language must be short text")
    return _start_quiz_job("wordlist_ai", _run_quiz_topic_words, topic, count, difficulty, language)


@app.post("/api/quiz/math")
def generate_math_quiz_route(payload: Dict[str, Any] = Body(...)):
    try:
        count = int(payload.get("count") or 40)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="count must be a number")
    if not 1 <= count <= MATH_MAX:
        raise HTTPException(status_code=400, detail=f"count must be 1 to {MATH_MAX}")
    difficulty = payload.get("difficulty") or "ramp"
    if difficulty != "ramp" and difficulty not in MATH_LEVELS:
        raise HTTPException(status_code=400, detail="Unknown difficulty")
    text = str(payload.get("text") or "")
    if len(text) > 20000:
        raise HTTPException(status_code=413, detail="Question list is too long")
    quiz = generate_math_quiz(count, difficulty, text=text)
    if text.strip() and not quiz["questions"]:
        raise HTTPException(status_code=400, detail="No usable sums. Use one sum per line, like 12 x 6, or add the answer after |.")
    return validate_quiz(quiz)


@app.post("/api/quiz/clean")
def clean_quiz_route(payload: Dict[str, Any] = Body(...)):
    text = payload.get("text")
    if not isinstance(text, str) or len(text) > 2_000_000:
        raise HTTPException(status_code=400, detail="text must be under 2 MB")
    cleaned, changes = clean_quiz_text(text)
    return {"text": cleaned, "changes": changes, "changed": cleaned.strip() != text.strip()}


@app.post("/api/quiz/validate")
def validate_quiz_route(payload: Dict[str, Any] = Body(...)):
    quiz = payload.get("quiz")
    if not isinstance(quiz, dict) or not isinstance(quiz.get("questions"), list):
        raise HTTPException(status_code=400, detail="quiz.questions must be a list")
    return quiz_used.mark(validate_quiz(quiz))


@app.get("/api/quiz/options")
def quiz_options():
    return {
        "templates": list_templates(),
        "word_templates": word_templates(),
        "list_templates": quiz_list_templates(),
        "math_templates": math_templates(),
        "template_choices": quiz_creators.CHOICES,
        "countdown_styles": list(COUNTDOWN_STYLES),
        "reveal_styles": list(REVEAL_STYLES),
        "transition_styles": list(TRANSITION_STYLES),
        "timer_positions": list(TIMER_POSITIONS),
        "explanation": {"fonts": list(quiz_explain.FONTS), "aligns": list(quiz_explain.ALIGNS), "positions": list(quiz_explain.POSITIONS),
                        "entrances": list(quiz_explain.ENTRANCES)},
        "stickman": {"gestures": list(quiz_stickman.GESTURES), "celebrations": list(quiz_stickman.CELEBRATIONS), "thinks": list(quiz_stickman.THINKS),
                     "phrases": list(quiz_stickman.PHRASES), "duration": list(quiz_stickman.DURATION), "explain": list(quiz_stickman.EXPLAIN),
                     "explain_modes": [{"id": k, "label": v["label"], "about": v["about"]} for k, v in quiz_stickman.EXPLAIN_MODES.items()],
                     "explain_sides": list(quiz_stickman.EXPLAIN_SIDES), "explain_bubbles": list(quiz_stickman.EXPLAIN_BUBBLES),
                     "characters": [{"id": k, "label": v["label"], "about": v["about"]} for k, v in quiz_stickman.CHARACTERS.items()]},
        "thumbnail_styles": [{"id": k, "label": v["label"], "ink": rgb_to_hex(v["headline"]), "accent": rgb_to_hex(v["accent"]), "badge": rgb_to_hex(v["badge"][0])}
                             for k, v in QUIZ_THUMB_STYLES.items()],
        "thumbnail_fonts": list(QUIZ_THUMB_FONTS),
        "thumbnail_outlines": list(QUIZ_THUMB_OUTLINES),
        "thumbnail_effects": [{"id": k, "label": v} for k, v in QUIZ_THUMB_EFFECTS.items()],
        "thumbnail_layouts": [{"id": k, "label": v} for k, v in QUIZ_THUMB_LAYOUTS.items()],
        "formats": list(QUIZ_FORMATS),
        "resolutions": list(QUIZ_RESOLUTIONS),
        "fps": list(QUIZ_FPS),
        "defaults": quiz_defaults.load(),
        "custom_defaults": quiz_defaults.is_custom(),
        "split_copy": QUIZ_SPLIT_COPY,
        "thumb_rev": QUIZ_THUMB_REV,
        "music": [{"id": t["id"], "name": t["name"]} for t in BGMManager.get_tracks()],
    }


@app.put("/api/quiz/defaults")
def quiz_save_defaults(payload: Dict[str, Any] = Body(...)):
    settings = payload.get("settings")
    if not isinstance(settings, dict):
        raise HTTPException(status_code=400, detail="settings must be an object")
    return {"defaults": quiz_defaults.save(settings), "custom": True}


@app.delete("/api/quiz/defaults")
def quiz_reset_defaults():
    return {"defaults": quiz_defaults.reset(), "custom": False}


@app.get("/api/quiz/voices")
async def quiz_voices():
    threading.Thread(target=warm_quiz_voice, daemon=True).start()
    voices = await run_in_threadpool(list_quiz_voices)
    out: Dict[str, Any] = {"voices": voices}
    if not voices:
        out["warning"] = quiz_voice_warning() or "No narration voices are available on this machine."
    return out


QUIZ_VOICE_LOCK = threading.Lock()
QUIZ_VOICE_SAMPLE = "Question one. Which planet is known as the Red Planet? The answer is B. Mars."


@app.post("/api/quiz/voices/preview")
def quiz_voice_preview(payload: Dict[str, Any] = Body(...)):
    voice = str(payload.get("voice") or "")
    if len(voice) > 300:
        raise HTTPException(status_code=400, detail="Invalid voice")
    try:
        rate = min(2.0, max(0.5, float(payload.get("rate") or 1.0)))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid rate")
    key = hashlib.sha1(json.dumps([voice, rate, QUIZ_VOICE_SAMPLE]).encode("utf-8")).hexdigest()[:20]
    path = QUIZ_DIR / "_voices" / f"{key}.wav"
    with QUIZ_VOICE_LOCK:
        if not path.is_file():
            part = path.with_suffix(".part.wav")
            try:
                preview_quiz_voice(voice, rate, str(part), QUIZ_VOICE_SAMPLE)
                os.replace(part, path)
            except Exception as e:
                part.unlink(missing_ok=True)
                raise HTTPException(status_code=500, detail=f"Voice preview failed: {e}")
    return FileResponse(path, media_type="audio/wav", headers={"Cache-Control": "max-age=3600"})


PITCH_SAMPLE_TEXT = "Hey everyone, welcome back. Today I want to show you something that changed the way I work."


@app.get("/api/voice/preview")
def voice_pitch_preview(preset: str = "none", source: str = "", start: float = 0.0, clarifier: bool = False):
    if preset not in MediaEnhancer.PITCH_PRESETS:
        raise HTTPException(status_code=400, detail="Unknown pitch preset")
    src = None
    if source:
        if not HistoryManager.get_project_by_id(source):
            raise HTTPException(status_code=404, detail="Project not found")
        src = _resolve_video_source(source)
        if not src:
            raise HTTPException(status_code=404, detail="Source video not found")
    else:
        src = QUIZ_DIR / "_voices" / "pitch_sample.wav"
        with QUIZ_VOICE_LOCK:
            if not src.is_file():
                src.parent.mkdir(parents=True, exist_ok=True)
                part = src.with_suffix(".part.wav")
                try:
                    preview_quiz_voice("", 1.0, str(part), PITCH_SAMPLE_TEXT)
                    os.replace(part, src)
                except Exception as e:
                    part.unlink(missing_ok=True)
                    raise HTTPException(status_code=500, detail=f"Sample voice unavailable: {e}")
        start = 0.0
    chain = MediaEnhancer.get_audio_filter_chain(
        enable_clarifier=clarifier, enable_loudnorm=True, pitch_preset=preset
    )
    out = TEMP_DIR / f"pitchprev_{uuid.uuid4().hex[:8]}.mp3"
    cmd = [
        FFMPEG_PATH, "-y", "-ss", f"{max(0.0, start):.2f}", "-t", "10", "-i", str(src),
        "-vn", "-af", chain, "-c:a", "libmp3lame", "-b:a", "160k", str(out),
    ]
    try:
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=30)
        if res.returncode != 0 or not out.exists():
            print(f"[Pitch Preview Error] {res.stderr[-400:]}")
            raise HTTPException(status_code=500, detail="Failed to render voice preview.")
        return Response(out.read_bytes(), media_type="audio/mpeg")
    finally:
        out.unlink(missing_ok=True)


QUIZ_PREVIEW_SIZES = {"9:16": (270, 480), "16:9": (480, 270), "1:1": (360, 360)}
QUIZ_PREVIEW_MOMENTS = ("intro", "read", "countdown", "reveal", "explanation", "outro")


def _quiz_preview_time(timeline: Dict[str, Any], moment: str) -> float:
    segs = timeline["segments"]
    if moment in ("intro", "outro"):
        seg = next((s for s in segs if s["kind"] == moment), None)
        if seg:
            return seg["start"] + min(1.2, (seg["end"] - seg["start"]) / 2)
        moment = "reveal"
    phases = next(s for s in segs if s["kind"] == "question")["phases"]
    span = phases.get(moment) or phases["reveal"]
    return span[0] + min(0.8 if moment != "countdown" else 1.2, (span[1] - span[0]) * 0.6)


def _quiz_spec_thumb(tpl, moment: str = "reveal", fmt: str = "9:16", timing: Optional[Dict[str, Any]] = None) -> Response:
    fmt = fmt if fmt in QUIZ_PREVIEW_SIZES else "9:16"
    moment = moment if moment in QUIZ_PREVIEW_MOMENTS else "reveal"
    c = QuizComposer(QUIZ_SAMPLE, {"format": fmt, "show_explanation": True, "timing": {"intro": 3.0, "outro": 3.0, **(timing or {})}},
                     size=QUIZ_PREVIEW_SIZES[fmt])
    c.tpl = tpl
    buf = io.BytesIO()
    c.render_frame(_quiz_preview_time(c.timeline, moment)).save(buf, format="JPEG", quality=88)
    return Response(content=buf.getvalue(), media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})


def _creator_call(fn, *args):
    try:
        return fn(*args)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc.args[0]) if exc.args else "Not found")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


def _creator_changed():
    with QUIZ_COMPOSERS_LOCK:
        QUIZ_COMPOSERS.clear()


@app.get("/api/quiz/creators")
def list_quiz_creators():
    return {"creators": quiz_creators.list_creators()}


@app.post("/api/quiz/creators")
def create_quiz_creator(payload: Dict[str, Any] = Body(...)):
    return _creator_call(quiz_creators.create_creator, payload.get("name"))


@app.delete("/api/quiz/creators/{creator_id}")
def delete_quiz_creator(creator_id: str):
    _creator_call(quiz_creators.delete_creator, creator_id)
    _creator_changed()
    return {"ok": True}


@app.post("/api/quiz/creators/{creator_id}/templates")
def save_quiz_creator_template(creator_id: str, payload: Dict[str, Any] = Body(...)):
    if not isinstance(payload.get("spec"), dict):
        raise HTTPException(status_code=400, detail="spec must be an object")
    tid = payload.get("id") or None
    if tid is not None and not isinstance(tid, str):
        raise HTTPException(status_code=400, detail="id must be a string")
    out = _creator_call(quiz_creators.save_template, creator_id, payload["spec"], tid)
    _creator_changed()
    return out


@app.delete("/api/quiz/creators/{creator_id}/templates/{template_id}")
def delete_quiz_creator_template(creator_id: str, template_id: str):
    _creator_call(quiz_creators.delete_template, creator_id, template_id)
    _creator_changed()
    return {"ok": True}


@app.delete("/api/quiz/creators/{creator_id}/templates")
def delete_all_quiz_creator_templates(creator_id: str):
    n = _creator_call(quiz_creators.delete_all_templates, creator_id)
    _creator_changed()
    return {"ok": True, "deleted": n}


@app.post("/api/quiz/creators/{creator_id}/ai/generate")
def generate_quiz_creator_template(creator_id: str, payload: Dict[str, Any] = Body(default={})):
    name = _creator_call(quiz_creators.creator_name, creator_id)
    brief = str(payload.get("brief") or "")[:500]
    spec, source = quiz_creators.ai_generate(name, quiz_creators.taken_accents(creator_id), brief)
    return {"spec": spec, "source": source}


@app.post("/api/quiz/creators/{creator_id}/ai/edit")
def edit_quiz_creator_template(creator_id: str, payload: Dict[str, Any] = Body(...)):
    _creator_call(quiz_creators.creator_name, creator_id)
    message = payload.get("message")
    if not isinstance(message, str) or not message.strip():
        raise HTTPException(status_code=400, detail="Type what to change")
    history = payload.get("history") if isinstance(payload.get("history"), list) else []
    spec, reply, source = quiz_creators.ai_edit(payload.get("spec"), message, history, quiz_creators.taken_accents(creator_id))
    return {"spec": spec, "reply": reply, "source": source}


@app.post("/api/quiz/creators/preview")
def preview_quiz_creator_template(payload: Dict[str, Any] = Body(...)):
    base = str(payload.get("builtin") or "")
    moment, fmt = str(payload.get("moment") or "reveal"), str(payload.get("format") or "9:16")
    timing = quiz_creators.validate_spec(payload.get("spec"))["timing"]
    if base:
        tpl = _creator_call(quiz_creators._builtin_or_404, base)
        return _quiz_spec_thumb(quiz_creators.apply_spec(tpl, payload.get("spec")), moment, fmt, timing)
    return _quiz_spec_thumb(quiz_creators.SpecTemplate(payload.get("spec")), moment, fmt, timing)


@app.get("/api/quiz/templates/{template_id}/spec")
def get_quiz_builtin_spec(template_id: str):
    spec, o = _creator_call(quiz_creators.builtin_spec, template_id)
    return {"id": template_id, "spec": spec, "default": quiz_creators.default_spec(template_id), "edited": o is not None,
            "updated_at": (o or {}).get("updated_at", 0)}


@app.put("/api/quiz/templates/{template_id}/override")
def save_quiz_builtin_override(template_id: str, payload: Dict[str, Any] = Body(...)):
    if not isinstance(payload.get("spec"), dict):
        raise HTTPException(status_code=400, detail="spec must be an object")
    out = _creator_call(quiz_creators.save_override, template_id, payload["spec"])
    _creator_changed()
    return out


@app.delete("/api/quiz/templates/{template_id}/override")
def reset_quiz_builtin_override(template_id: str):
    out = _creator_call(quiz_creators.reset_override, template_id)
    _creator_changed()
    return out


def _quiz_explain_tpl(template_id: str):
    tpl = get_quiz_template(template_id) if quiz_explain.TID.fullmatch(template_id or "") else None
    if tpl is None or tpl.id != template_id:
        raise HTTPException(status_code=404, detail="Template not found")
    return tpl


@app.get("/api/quiz/templates/{template_id}/explanation")
def get_quiz_explanation_style(template_id: str):
    tpl = _quiz_explain_tpl(template_id)
    return {"id": template_id, "default": quiz_explain.default_style(tpl), "saved": quiz_explain.saved(template_id)}


@app.put("/api/quiz/templates/{template_id}/explanation")
def save_quiz_explanation_style(template_id: str, payload: Dict[str, Any] = Body(...)):
    tpl = _quiz_explain_tpl(template_id)
    if not isinstance(payload.get("style"), dict) or not payload["style"]:
        raise HTTPException(status_code=400, detail="style must be a non-empty object")
    style = quiz_explain.normalize(payload["style"], quiz_explain.default_style(tpl))
    return {"id": template_id, "saved": quiz_explain.save(template_id, style, payload.get("blur", True), payload.get("duration", 4.0))}


@app.delete("/api/quiz/templates/{template_id}/explanation")
def reset_quiz_explanation_style(template_id: str):
    tpl = _quiz_explain_tpl(template_id)
    quiz_explain.reset(template_id)
    return {"id": template_id, "default": quiz_explain.default_style(tpl), "saved": None}


@app.post("/api/quiz/templates/{template_id}/ai/edit")
def edit_quiz_builtin_template(template_id: str, payload: Dict[str, Any] = Body(...)):
    _creator_call(quiz_creators._builtin_or_404, template_id)
    message = payload.get("message")
    if not isinstance(message, str) or not message.strip():
        raise HTTPException(status_code=400, detail="Type what to change")
    history = payload.get("history") if isinstance(payload.get("history"), list) else []
    note = {"role": "system", "text": "This is a built-in template: only fonts, colors, timer style, header style, card entrance and timing apply."}
    spec, reply, source = quiz_creators.ai_edit(payload.get("spec"), message, history[-5:] + [note])
    return {"spec": spec, "reply": reply, "source": source}


QUIZ_TPL_ID_RE = re.compile(r"^cx_[a-f0-9]{10}$")
QUIZ_SAMPLE_VIDEO = {"title": "Sample", "questions": QUIZ_SAMPLE["questions"] + [{
    "question": "How many legs does a spider have?",
    "options": [{"id": "A", "text": "6"}, {"id": "B", "text": "8"}, {"id": "C", "text": "10"}],
    "correctAnswer": "B", "explanation": "Spiders are arachnids, not insects."}]}


def _creator_template_or_404(creator_id: str, template_id: str) -> Dict[str, Any]:
    c = next((c for c in quiz_creators.list_creators() if c["id"] == creator_id), None)
    t = next((t for t in (c or {}).get("templates", []) if t["id"] == template_id), None) if QUIZ_TPL_ID_RE.match(template_id or "") else None
    if t is None:
        raise HTTPException(status_code=404, detail="Template not found")
    return t


def _quiz_busy(key: str, kind: str) -> bool:
    return any(j.get("quiz_id") == key and j["kind"] == kind and j["status"] in ("queued", "running") for j in QUIZ_JOBS.values())


@app.post("/api/quiz/creators/{creator_id}/templates/{template_id}/art", status_code=202)
def start_quiz_template_art(creator_id: str, template_id: str, payload: Dict[str, Any] = Body(default={})):
    t = _creator_template_or_404(creator_id, template_id)
    if not ImageStudio.get().models():
        raise HTTPException(status_code=503, detail="No local image model is installed")
    brief = str(payload.get("brief") or "")[:1000]
    with QUIZ_JOBS_LOCK:
        if _quiz_busy(template_id, "art"):
            raise HTTPException(status_code=409, detail="AI is already painting this template")
        job_id = uuid.uuid4().hex
        QUIZ_JOBS[job_id] = {"job_id": job_id, "kind": "art", "quiz_id": template_id, "status": "queued", "progress": 0,
                             "stage": "Queued", "created_at": time.time()}

    def work():
        try:
            art = quiz_creators.generate_art(
                t["spec"], brief,
                release_llm=lambda: MultiModelAIEngine.get_instance().release_gpu(),
                cancelled=lambda: _quiz_job_cancelled(job_id),
                progress=lambda stage: _set_quiz_job(job_id, status="running", stage=stage),
            )
            if _quiz_job_cancelled(job_id):
                return
            spec = quiz_creators.get_spec(template_id) or t["spec"]
            spec["art"] = {**spec["art"], "background": art["background"], "prompt": art["prompt"]}
            out = quiz_creators.save_template(creator_id, spec, template_id)
            _creator_changed()
            _set_quiz_job(job_id, status="completed", stage="Done", progress=100, result={"template": out, "model": art["model"]})
        except Exception as exc:
            _set_quiz_job(job_id, status="failed", stage="AI art failed", error=str(exc)[:500])
    threading.Thread(target=work, daemon=True).start()
    return {"job_id": job_id, "status": "running"}


@app.post("/api/quiz/creators/{creator_id}/templates/{template_id}/sample", status_code=202)
def start_quiz_template_sample(creator_id: str, template_id: str, payload: Dict[str, Any] = Body(default={})):
    t = _creator_template_or_404(creator_id, template_id)
    fmt = payload.get("format") if payload.get("format") in ("9:16", "16:9", "1:1") else "9:16"
    key = f"_sample_{template_id}"
    with QUIZ_JOBS_LOCK:
        if _quiz_busy(key, "render"):
            raise HTTPException(status_code=409, detail="A sample video is already rendering for this template")
        job_id = uuid.uuid4().hex
        QUIZ_JOBS[job_id] = {"job_id": job_id, "kind": "render", "quiz_id": key, "preview": True, "status": "queued",
                             "progress": 0, "stage": "Starting renderer", "question": 0,
                             "total": len(QUIZ_SAMPLE_VIDEO["questions"]), "created_at": time.time()}
    project = {"id": key, "title": "Sample", "quiz": QUIZ_SAMPLE_VIDEO,
               "settings": {"template": template_id, "format": fmt, "timing": t["spec"].get("timing") or {}}}
    try:
        _launch_quiz_render(job_id, project, True)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Could not start renderer: {exc}")
    return {"job_id": job_id, "status": "running"}


@app.get("/api/quiz/creators/templates/{template_id}/sample")
def quiz_template_sample_video(template_id: str):
    if not QUIZ_TPL_ID_RE.match(template_id or ""):
        raise HTTPException(status_code=404, detail="Sample not found")
    path = QUIZ_DIR / f"_sample_{template_id}" / "preview.mp4"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Sample not found")
    return FileResponse(path, media_type="video/mp4", headers={"Cache-Control": "no-store"})


QUIZ_THUMB_REV = 3


@app.get("/api/quiz/templates/{template_id}/thumb")
def quiz_template_thumb(template_id: str):
    if template_id.startswith("cx_"):
        tpl = quiz_creators.load_template(template_id)
        if tpl is None:
            raise HTTPException(status_code=404, detail="Template not found")
        return _quiz_spec_thumb(tpl)
    if template_id in LIST_TEMPLATES:
        path = QUIZ_DIR / "_thumbs" / f"{template_id}_l{LIST_PACK_VERSION}r{QUIZ_THUMB_REV}.jpg"
        if not path.is_file():
            path.parent.mkdir(parents=True, exist_ok=True)
            c = QuizComposer(LIST_SAMPLE, {"template": template_id, "format": "9:16", "hook": False}, size=(270, 480))
            seg = [x for x in c.timeline["segments"] if x["kind"] == "question"][-1]
            c.render_frame(seg["phases"]["countdown"][0] + 1).save(path, quality=88)
        return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})
    if template_id in WORD_TEMPLATES or template_id in MATH_TEMPLATES:
        word = template_id in WORD_TEMPLATES
        path = QUIZ_DIR / "_thumbs" / f"{template_id}_{'w' if word else 'm'}{WORD_PACK_VERSION if word else MATH_PACK_VERSION}r{QUIZ_THUMB_REV}.jpg"
        if not path.is_file():
            path.parent.mkdir(parents=True, exist_ok=True)
            c = QuizComposer(WORD_SAMPLE if word else MATH_SAMPLE, {"template": template_id, "format": "9:16", "hook": False}, size=(270, 480))
            seg = next(x for x in c.timeline["segments"] if x["kind"] == "question")
            c.render_frame(seg["phases"]["countdown"][0] + 1).save(path, quality=88)
        return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})
    if template_id not in {t["id"] for t in list_templates()} and template_id not in RIDDLES:
        raise HTTPException(status_code=404, detail="Template not found")
    edited = quiz_creators.load_builtin(template_id)
    if edited is not None:
        return _quiz_spec_thumb(edited)
    path = QUIZ_DIR / "_thumbs" / f"{template_id}_v{RIDDLE_PACK_VERSION if template_id in RIDDLES else 1}r{QUIZ_THUMB_REV}.jpg"
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        c = QuizComposer(QUIZ_SAMPLE, {"template": template_id, "format": "9:16", "hook": False}, size=(270, 480))
        seg = next(x for x in c.timeline["segments"] if x["kind"] == "question")
        c.render_frame(seg["phases"]["reveal"][0] + 0.8).save(path, quality=88)
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})


@app.get("/api/quiz/projects")
async def list_quiz_projects():
    return {"projects": HistoryManager.list_quiz_projects()}


@app.post("/api/quiz/projects")
async def save_quiz_project(payload: Dict[str, Any] = Body(...)):
    quiz_id = payload.get("id")
    if quiz_id:
        _quiz_project_or_404(quiz_id)
    quiz = payload.get("quiz")
    if quiz is not None:
        if not isinstance(quiz, dict) or not isinstance(quiz.get("questions"), list):
            raise HTTPException(status_code=400, detail="quiz.questions must be a list")
        quiz = validate_quiz(quiz)
    raw = payload.get("raw_input") or ""
    if not isinstance(raw, str) or len(raw) > 2_000_000:
        raise HTTPException(status_code=400, detail="raw_input must be text under 2 MB")
    incoming = payload.get("settings") if isinstance(payload.get("settings"), dict) else {}
    quiz, incoming = quiz_visuals.merge_ai_visuals(HistoryManager.get_quiz_project(quiz_id) if quiz_id else None, quiz, incoming)
    return HistoryManager.save_quiz_project({
        "id": quiz_id,
        "title": payload.get("title") or (quiz or {}).get("title") or "Untitled quiz",
        "raw_input": raw,
        "quiz": quiz,
        "settings": normalize_quiz_settings(incoming),
    })


@app.get("/api/quiz/projects/{quiz_id}")
async def get_quiz_project(quiz_id: str):
    return _quiz_project_or_404(quiz_id)


@app.post("/api/quiz/projects/{quiz_id}/duplicate")
async def duplicate_quiz_project(quiz_id: str):
    project = _quiz_project_or_404(quiz_id)
    copy = HistoryManager.save_quiz_project({
        "title": f"{project['title']} (copy)"[:200],
        "raw_input": project.get("raw_input") or "",
        "quiz": project.get("quiz"),
        "settings": project.get("settings") or {},
        "exports": [],
    })
    if (QUIZ_DIR / quiz_id).is_dir():
        shutil.copytree(QUIZ_DIR / quiz_id, QUIZ_DIR / copy["id"])
    return copy


@app.delete("/api/quiz/projects/{quiz_id}")
async def delete_quiz_project(quiz_id: str):
    project = _quiz_project_or_404(quiz_id)
    HistoryManager.delete_quiz_project(quiz_id)
    shutil.rmtree(QUIZ_DIR / quiz_id, ignore_errors=True)
    exports_root = (OUTPUTS_DIR / "Quiz").resolve()
    for export in project.get("exports") or []:
        for key in ("path", "thumbnail"):
            p = Path(str(export.get(key) or "")).resolve() if isinstance(export, dict) and export.get(key) else None
            if p and p.parent == exports_root and p.exists():
                shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
    return {"status": "deleted"}


@app.post("/api/quiz/projects/{quiz_id}/assets")
async def upload_quiz_asset(quiz_id: str, file: UploadFile = File(...)):
    _quiz_project_or_404(quiz_id)
    ext = Path(file.filename or "").suffix.lower()
    if ext not in (".png", ".jpg", ".jpeg", ".webp"):
        raise HTTPException(status_code=400, detail="Use a PNG, JPG or WEBP image")
    data = await file.read(15 * 1024 * 1024 + 1)
    if len(data) > 15 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Image is larger than 15 MB")
    try:
        from PIL import Image as PILImage
        with PILImage.open(io.BytesIO(data)) as img:
            img.verify()
    except Exception:
        raise HTTPException(status_code=400, detail="File is not a readable image")
    name = f"{uuid.uuid4().hex}{ext}"
    folder = QUIZ_DIR / quiz_id
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(data)
    return {"name": name, "url": f"/api/quiz/projects/{quiz_id}/assets/{name}"}


@app.get("/api/quiz/projects/{quiz_id}/assets/{name}")
def get_quiz_asset(quiz_id: str, name: str):
    if not QUIZ_ID_RE.match(quiz_id) or not QUIZ_ASSET_RE.match(name):
        raise HTTPException(status_code=404, detail="Asset not found")
    path = QUIZ_DIR / quiz_id / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Asset not found")
    return FileResponse(path)


def _quiz_composer(quiz_id: str, quiz: Dict[str, Any], settings: Dict[str, Any], width: int):
    norm = normalize_quiz_settings(settings)
    fw, fh = quiz_frame_size(norm)
    k = min(1.0, max(160, min(width, 1080)) / fw)
    size = (max(2, int(fw * k)), max(2, int(fh * k)))
    key = json.dumps([quiz_id, quiz, norm, size], sort_keys=True, default=str)
    with QUIZ_COMPOSERS_LOCK:
        composer = QUIZ_COMPOSERS.get(key)
        if composer is None:
            composer = QuizComposer(quiz, norm, QUIZ_DIR / quiz_id, None, size)
            if len(QUIZ_COMPOSERS) >= 3:
                QUIZ_COMPOSERS.pop(next(iter(QUIZ_COMPOSERS)))
            QUIZ_COMPOSERS[key] = composer
    return composer


def _quiz_preview_input(quiz_id: str, payload: Dict[str, Any]):
    project = _quiz_project_or_404(quiz_id)
    quiz = payload.get("quiz") if isinstance(payload.get("quiz"), dict) else project["quiz"]
    if not quiz or not isinstance(quiz.get("questions"), list) or not quiz["questions"]:
        raise HTTPException(status_code=400, detail="Parse or add questions first")
    settings = payload.get("settings") if isinstance(payload.get("settings"), dict) else project["settings"]
    return quiz, settings


@app.post("/api/quiz/projects/{quiz_id}/timeline")
def quiz_timeline(quiz_id: str, payload: Dict[str, Any] = Body(...)):
    quiz, settings = _quiz_preview_input(quiz_id, payload)
    norm = normalize_quiz_settings(settings)
    w, h = quiz_frame_size(norm)
    return {"timeline": build_quiz_timeline(quiz, norm), "width": w, "height": h}


@app.get("/api/quiz/stickman/preview")
def quiz_stickman_preview(character: str = "classic", gesture: str = "", celebration: str = "", phrase1: str = "", phrase2: str = "",
                          still: bool = False, think_pose: str = ""):
    if character not in quiz_stickman.CHARACTERS:
        raise HTTPException(status_code=400, detail="Unknown stickman character")
    st = quiz_stickman.normalize({"character": character, "gesture": gesture[:40], "celebration": celebration[:40],
                                  "phrase1": phrase1[:60], "phrase2": phrase2[:60], "think_pose": think_pose[:20]})
    data = quiz_stickman.preview(st["character"], st["gesture"], st["celebration"], st["phrase1"], st["phrase2"], still, st["think_pose"])
    return Response(content=data, media_type="image/webp", headers={"Cache-Control": "max-age=3600"})


@app.get("/api/quiz/stickman/explain-preview")
def quiz_stickman_explain_preview(character: str = "classic", mode: str = "teacher", side: str = "left", bubble: str = "none"):
    if (character not in quiz_stickman.CHARACTERS and character != "mix") or mode not in quiz_stickman.EXPLAIN_MODES:
        raise HTTPException(status_code=400, detail="Unknown stickman character or pose")
    st = quiz_stickman.pick(quiz_stickman.normalize({"character": character, "explain": mode, "explain_side": side[:10], "explain_bubble": bubble[:40]}), 0)
    data = quiz_stickman.explain_preview(st["character"], st["explain"], st["explain_side"], st["explain_bubble"])
    return Response(content=data, media_type="image/webp", headers={"Cache-Control": "max-age=3600"})


@app.post("/api/quiz/projects/{quiz_id}/frame")
def quiz_frame(quiz_id: str, payload: Dict[str, Any] = Body(...)):
    quiz, settings = _quiz_preview_input(quiz_id, payload)
    try:
        t = float(payload.get("t") or 0)
        width = int(payload.get("width") or 540)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="t and width must be numbers")
    composer = _quiz_composer(quiz_id, quiz, settings, width)
    at = payload.get("at")
    if isinstance(at, dict) and at.get("segment") in ("hook", "intro", "outro"):
        seg = next((s for s in composer.timeline["segments"] if s["kind"] == at["segment"]), None)
        if seg:
            t = min(seg["end"] - 0.05, seg["start"] + float(at.get("offset") or 0))
    elif isinstance(at, dict):
        seg = next((s for s in composer.timeline["segments"] if s.get("index") == at.get("question")), None)
        span = (seg or {}).get("phases", {}).get(at["phase"]) if at.get("phase") else seg and [seg["start"], seg["end"]]
        if span:
            try:
                frac = None if at.get("frac") is None else min(0.999, max(0.0, float(at["frac"])))
                t = span[0] + (frac * (span[1] - span[0]) if frac is not None else float(at.get("offset") or 0))
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail="frac and offset must be numbers")
    with QUIZ_COMPOSERS_LOCK:
        frame = composer.render_frame(t)
    buf = io.BytesIO()
    frame.save(buf, format="JPEG", quality=85)
    return Response(content=buf.getvalue(), media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.post("/api/quiz/projects/{quiz_id}/overflow")
def quiz_text_overflow(quiz_id: str, payload: Dict[str, Any] = Body(...)):
    quiz, settings = _quiz_preview_input(quiz_id, payload)
    norm = normalize_quiz_settings(settings)
    fw, fh = quiz_frame_size(norm)
    composer = QuizComposer(quiz, norm, QUIZ_DIR / quiz_id, None, (540, max(2, int(fh * 540 / fw))))
    return {"issues": composer.text_overflow()}


def _quiz_export_thumbnail(job_spec: Dict[str, Any]):
    thumb = dict(job_spec["settings"]["thumbnail"])
    settings = {**job_spec["settings"], "thumbnail": thumb}
    if not thumb["headline"]:
        thumb.update({k: v for k, v in quiz_thumbnail_copy(quiz_batch(job_spec["quiz"], job_spec["settings"])).items() if not thumb[k]})
    return render_quiz_thumbnail(job_spec["quiz"], settings, Path(job_spec["assets_dir"]))


@app.post("/api/quiz/projects/{quiz_id}/thumbnail")
def quiz_thumbnail_preview(quiz_id: str, payload: Dict[str, Any] = Body(...)):
    quiz, settings = _quiz_preview_input(quiz_id, payload)
    try:
        width = int(payload.get("width") or 540)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="width must be a number")
    img = render_quiz_thumbnail(quiz, settings, QUIZ_DIR / quiz_id, min(width, 1080))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return Response(content=buf.getvalue(), media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.post("/api/quiz/projects/{quiz_id}/thumbnail/ai")
def quiz_thumbnail_ai(quiz_id: str, payload: Dict[str, Any] = Body(default={})):
    quiz, settings = _quiz_preview_input(quiz_id, payload)
    return quiz_thumbnail_copy(quiz_batch(quiz, normalize_quiz_settings(settings)))


@app.post("/api/quiz/copy")
def quiz_copy_align(payload: Dict[str, Any] = Body(...)):
    text = payload.get("text") or ""
    if not isinstance(text, str):
        raise HTTPException(status_code=400, detail="text must be a string")
    if len(text) > 20000:
        raise HTTPException(status_code=413, detail="Text is too long (20,000 characters max)")
    if text.strip():
        out = quiz_copydeck.align_copy(text)
        return {**out, "source": "ai" if out["ai"] else "paste"}
    quiz, settings = payload.get("quiz"), payload.get("settings")
    if not isinstance(quiz, dict) or not isinstance(settings, dict):
        raise HTTPException(status_code=400, detail="quiz and settings are required")
    out = quiz_copydeck.ai_fresh_copy(quiz, normalize_quiz_settings(settings))
    return {**out, "unmatched": [], "source": "ai" if out["ai"] else "auto"}


@app.get("/api/quiz/copy/example")
def quiz_copy_example():
    return {"text": quiz_copydeck.EXAMPLE}


@app.post("/api/quiz/projects/{quiz_id}/hook/ai")
def quiz_hook_ai(quiz_id: str, payload: Dict[str, Any] = Body(default={})):
    quiz, settings = _quiz_preview_input(quiz_id, payload)
    return quiz_ai_hook(quiz, normalize_quiz_settings(settings))


@app.get("/api/quiz/projects/{quiz_id}/thumbnail")
def get_quiz_export_thumbnail(quiz_id: str, i: int = -1):
    exports = _quiz_project_or_404(quiz_id)["exports"]
    if not exports or not -len(exports) <= i < len(exports) or not exports[i].get("thumbnail"):
        raise HTTPException(status_code=404, detail="Thumbnail not found")
    path = Path(exports[i]["thumbnail"])
    if OUTPUTS_DIR.resolve() not in path.resolve().parents or not path.is_file():
        raise HTTPException(status_code=404, detail="Thumbnail not found")
    return FileResponse(path, media_type="image/jpeg", filename=path.name)


@app.get("/api/quiz/projects/{quiz_id}/captions")
def get_quiz_export_captions(quiz_id: str, i: int = -1):
    exports = _quiz_project_or_404(quiz_id)["exports"]
    if not exports or not -len(exports) <= i < len(exports) or not isinstance(exports[i].get("captions"), str):
        raise HTTPException(status_code=404, detail="Captions not found")
    path = Path(exports[i]["captions"])
    if OUTPUTS_DIR.resolve() not in path.resolve().parents or not path.is_file():
        raise HTTPException(status_code=404, detail="Captions not found")
    return FileResponse(path, media_type="application/x-subrip", filename=path.name)


def _quiz_export_doc(project: Dict[str, Any], i: int):
    exports = project["exports"]
    if not exports or not -len(exports) <= i < len(exports):
        raise HTTPException(status_code=404, detail="Export not found")
    export = exports[i]
    settings = normalize_quiz_settings(export.get("settings") or project.get("settings"))
    text = quiz_publish.quiz_doc(project.get("quiz") or {}, settings, export, get_quiz_template(settings["template"]).label)
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(export.get("path") or "quiz").stem).strip("_") or "quiz"
    return name, text


@app.get("/api/quiz/projects/{quiz_id}/doc")
def get_quiz_export_doc(quiz_id: str, i: int = -1):
    name, text = _quiz_export_doc(_quiz_project_or_404(quiz_id), i)
    return Response(content=text.encode("utf-8-sig"), media_type="text/plain; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}_youtube_brief.txt"'})


def _watch_quiz_render(job_id: str, proc: subprocess.Popen, job_spec: Dict[str, Any], job_file: Path):
    result = None
    error = None
    for line in proc.stdout:
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.pop("event", "")
        if kind == "progress":
            _set_quiz_job(job_id, status="running", **{k: v for k, v in event.items() if k in ("stage", "progress", "question", "total", "frame", "frames", "eta", "detail")})
        elif kind == "done":
            result = event
        elif kind == "error":
            error = event.get("message") or "Render failed"
    proc.wait()
    stderr_tail = (proc.stderr.read() or "")[-400:] if proc.stderr else ""
    job_file.unlink(missing_ok=True)
    with QUIZ_JOBS_LOCK:
        job = QUIZ_JOBS.get(job_id) or {}
        cancelled = job.get("status") == "cancelled"
    if cancelled:
        quiz_render_cleanup(job_spec)
        return
    if result:
        export = {
            "path": result["output"], "kind": "preview" if job_spec["preview"] else "export",
            "created_at": time.time(), "duration": result["duration"], "width": result["width"], "height": result["height"],
            "fps": result["fps"], "settings": job_spec["settings"], "warnings": result.get("warnings", []),
        }
        if result.get("files"):
            export["files"] = result["files"]
        for key in ("metadata", "captions"):
            if result.get(key):
                export[key] = result[key]
        if not job_spec["preview"] and job_spec["settings"]["thumbnail"]["enabled"]:
            _set_quiz_job(job_id, status="running", stage="Designing thumbnail", progress=99)
            try:
                thumb_path = Path(result["output"]) / "thumbnail.jpg" if result.get("files") else Path(result["output"]).with_suffix(".jpg")
                _quiz_export_thumbnail(job_spec).save(thumb_path, format="JPEG", quality=92)
                export["thumbnail"] = str(thumb_path)
            except Exception as exc:
                export["warnings"] = export["warnings"] + [f"Thumbnail failed: {exc}"[:200]]
        if not job_spec["preview"]:
            HistoryManager.add_quiz_export(job_spec["quiz_id"], export)
            try:
                quiz_used.record(job_spec["quiz"].get("questions") or [])
            except OSError as exc:
                export["warnings"] = export["warnings"] + [f"Question history not saved: {exc}"[:200]]
        _set_quiz_job(job_id, status="completed", stage="Done", progress=100, result=export)
    else:
        quiz_render_cleanup(job_spec)
        _set_quiz_job(job_id, status="failed", stage="Render failed", error=error or stderr_tail.strip() or "Render process stopped")


@app.post("/api/quiz/projects/{quiz_id}/render", status_code=202)
def start_quiz_render(quiz_id: str, payload: Dict[str, Any] = Body(default={})):
    project = _quiz_project_or_404(quiz_id)
    quiz = project["quiz"]
    if not quiz or not quiz.get("questions"):
        raise HTTPException(status_code=400, detail="Save a quiz with questions first")
    bad = quiz_missing_answers(quiz)
    if bad:
        raise HTTPException(status_code=400, detail=f"Fix questions {', '.join(map(str, bad[:10]))}: each needs text, 2+ options and a correct answer")
    preview = bool(payload.get("preview"))
    with QUIZ_JOBS_LOCK:
        if any(j.get("quiz_id") == quiz_id and j["kind"] == "render" and j["status"] in ("queued", "running") for j in QUIZ_JOBS.values()):
            raise HTTPException(status_code=409, detail="A render is already running for this quiz")
        job_id = uuid.uuid4().hex
        QUIZ_JOBS[job_id] = {"job_id": job_id, "kind": "render", "quiz_id": quiz_id, "preview": preview, "status": "queued",
                             "progress": 0, "stage": "Starting renderer", "question": 0, "total": len(quiz["questions"]), "created_at": time.time()}
    if quiz_visuals.any_needed(quiz_visuals.needs(quiz, project["settings"])) and ImageStudio.get().models():
        threading.Thread(target=_quiz_visuals_then_render, args=(job_id, quiz_id, preview), daemon=True).start()
        return {"job_id": job_id, "status": "running"}
    try:
        _launch_quiz_render(job_id, project, preview)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Could not start renderer: {exc}")
    return {"job_id": job_id, "status": "running"}


def _quiz_job_cancelled(job_id: str) -> bool:
    with QUIZ_JOBS_LOCK:
        return (QUIZ_JOBS.get(job_id) or {}).get("status") == "cancelled"


def _run_quiz_visuals(job_id: str, quiz_id: str, only: Optional[str] = None, redo: bool = False) -> Dict[str, Any]:
    project = HistoryManager.get_quiz_project(quiz_id)
    if not project or not project.get("quiz"):
        return {"errors": ["Quiz project not found"], "generated": []}
    if redo and only in ("background", "thumbnail"):
        key = f"{only}_image"
        settings = normalize_quiz_settings(project["settings"])
        gen = settings["ai_visuals"]["generated"]
        if gen.get(key) and settings.get(key) == gen[key]:
            settings[key] = ""
        gen.pop(key, None)
        project = HistoryManager.save_quiz_project({**project, "settings": settings})
    _set_quiz_job(job_id, status="running", stage="Starting AI image studio", detail="")
    out = quiz_visuals.fill(
        project["quiz"], project["settings"], QUIZ_DIR / quiz_id,
        progress=lambda stage, done, total: _set_quiz_job(job_id, status="running", stage=stage, detail=f"{done} of {total}" if total > 1 else ""),
        cancelled=lambda: _quiz_job_cancelled(job_id),
        release_llm=lambda: MultiModelAIEngine.get_instance().release_gpu(),
        only=only,
    )
    report = out["report"]
    if report["changed"]:
        latest = HistoryManager.get_quiz_project(quiz_id) or project
        merged_quiz, merged_settings = quiz_visuals.merge_ai_visuals(
            {"quiz": out["quiz"], "settings": out["settings"]}, latest.get("quiz"), latest.get("settings") or {})
        HistoryManager.save_quiz_project({**latest, "quiz": merged_quiz, "settings": normalize_quiz_settings(merged_settings)})
    with QUIZ_JOBS_LOCK:
        if job_id in QUIZ_JOBS:
            QUIZ_JOBS[job_id]["visuals"] = {k: report.get(k) for k in ("generated", "skipped", "errors", "models", "planner")}
    return report


def _quiz_visuals_then_render(job_id: str, quiz_id: str, preview: bool):
    try:
        report = _run_quiz_visuals(job_id, quiz_id)
    except Exception as exc:
        report = {"errors": [f"AI images failed: {exc}"[:240]]}
    if _quiz_job_cancelled(job_id):
        return
    project = HistoryManager.get_quiz_project(quiz_id)
    if not project:
        _set_quiz_job(job_id, status="failed", stage="Render failed", error="Quiz project not found")
        return
    _set_quiz_job(job_id, stage="Starting renderer", detail="; ".join(report.get("errors") or [])[:300])
    try:
        _launch_quiz_render(job_id, project, preview)
    except OSError as exc:
        _set_quiz_job(job_id, status="failed", stage="Render failed", error=f"Could not start renderer: {exc}")


@app.post("/api/quiz/projects/{quiz_id}/visuals", status_code=202)
def start_quiz_visuals(quiz_id: str, payload: Dict[str, Any] = Body(default={})):
    project = _quiz_project_or_404(quiz_id)
    if not project.get("quiz") or not project["quiz"].get("questions"):
        raise HTTPException(status_code=400, detail="Save a quiz with questions first")
    if not ImageStudio.get().models():
        raise HTTPException(status_code=503, detail="No local image model is installed")
    only = payload.get("only")
    if only not in (None, "background", "thumbnail", "questions"):
        raise HTTPException(status_code=400, detail="only must be background, thumbnail or questions")
    with QUIZ_JOBS_LOCK:
        if any(j.get("quiz_id") == quiz_id and j["status"] in ("queued", "running") for j in QUIZ_JOBS.values()):
            raise HTTPException(status_code=409, detail="This quiz is already busy")
        job_id = uuid.uuid4().hex
        QUIZ_JOBS[job_id] = {"job_id": job_id, "kind": "visuals", "quiz_id": quiz_id, "status": "queued", "progress": 0,
                             "stage": "Queued", "created_at": time.time()}

    def work():
        try:
            report = _run_quiz_visuals(job_id, quiz_id, only, bool(payload.get("redo")))
            _set_quiz_job(job_id, status="completed", stage="Done", progress=100,
                          result={k: report.get(k) for k in ("generated", "skipped", "errors", "models", "planner")})
        except Exception as exc:
            _set_quiz_job(job_id, status="failed", stage="AI images failed", error=str(exc)[:500])
    threading.Thread(target=work, daemon=True).start()
    return {"job_id": job_id, "status": "running"}


@app.post("/api/quiz/projects/{quiz_id}/background-prompt")
def write_quiz_background_prompt(quiz_id: str, payload: Dict[str, Any] = Body(default={})):
    project = _quiz_project_or_404(quiz_id)
    quiz = payload.get("quiz") if isinstance(payload.get("quiz"), dict) else project.get("quiz") or {}
    settings = payload.get("settings") if isinstance(payload.get("settings"), dict) else project.get("settings")
    return quiz_visuals.background_prompt(quiz, settings, str(payload.get("avoid") or "")[:600])


def _launch_quiz_render(job_id: str, project: Dict[str, Any], preview: bool):
    # One quiz render at a time globally; extra renders wait in line instead of
    # each spawning their own frame workers + FFmpeg and exhausting the machine.
    threading.Thread(target=_queued_quiz_render, args=(job_id, project, preview), daemon=True).start()


def _queued_quiz_render(job_id: str, project: Dict[str, Any], preview: bool):
    if not QUIZ_RENDER_SEMAPHORE.acquire(blocking=False):
        _set_quiz_job(job_id, stage="Waiting for another render to finish")
        while not QUIZ_RENDER_SEMAPHORE.acquire(timeout=0.5):
            if _quiz_job_cancelled(job_id):
                return
    try:
        if _quiz_job_cancelled(job_id):
            return
        _set_quiz_job(job_id, stage="Starting renderer")
        watcher = _start_quiz_render(job_id, project, preview)
        if watcher is not None:
            watcher.join()
    except OSError as exc:
        _set_quiz_job(job_id, status="failed", stage="Render failed", error=f"Could not start renderer: {exc}")
    finally:
        QUIZ_RENDER_SEMAPHORE.release()


def _start_quiz_render(job_id: str, project: Dict[str, Any], preview: bool):
    quiz_id, quiz = project["id"], project["quiz"]
    settings = normalize_quiz_settings(project["settings"])
    n = len(quiz.get("questions") or [])
    group = settings["shorts_size"] if settings["split"] == "multiple" else settings["series_size"] if settings["split"] == "series" and settings["series_size"] < n else 0
    split = not preview and group > 0
    if settings["split"] == "multiple":
        for part in ("intro", "outro"):
            if not settings[f"split_{part}"]:
                settings["timing"][part] = 0.0
    if preview:
        out_path = QUIZ_DIR / quiz_id / "preview.mp4"
    else:
        stamp = time.strftime("%Y%m%d_%H%M%S")
        out_path = OUTPUTS_DIR / "Quiz" / f"{sanitize_topic_filename(project['title']) or 'Quiz'}_{settings['format'].replace(':', 'x')}_{stamp}_{uuid.uuid4().hex[:6]}{'' if split else '.mp4'}"
    job_spec = {"quiz_id": quiz_id, "quiz": quiz, "settings": settings, "assets_dir": str(QUIZ_DIR / quiz_id),
                "temp_dir": str(TEMP_DIR / f"quiz_{job_id}"), "out_path": str(out_path), "preview": preview, "split": split, "group": group}
    job_file = TEMP_DIR / f"quiz_{job_id}.json"
    job_file.write_text(json.dumps(job_spec, ensure_ascii=False), encoding="utf-8")
    try:
        proc = start_quiz_render_process(job_file)
    except OSError as exc:
        job_file.unlink(missing_ok=True)
        _set_quiz_job(job_id, status="failed", error=str(exc))
        raise
    with QUIZ_JOBS_LOCK:
        cancelled = QUIZ_JOBS[job_id]["status"] == "cancelled"
        if not cancelled:
            QUIZ_JOBS[job_id].update({"status": "running", "_proc": proc, "_spec": job_spec})
    if cancelled:
        kill_quiz_render(proc)
    watcher = threading.Thread(target=_watch_quiz_render, args=(job_id, proc, job_spec, job_file), daemon=True)
    watcher.start()
    return watcher


@app.get("/api/quiz/jobs/{job_id}")
def get_quiz_job(job_id: str):
    with QUIZ_JOBS_LOCK:
        job = QUIZ_JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Quiz job not found")
        return _public_quiz_job(job)


@app.post("/api/quiz/jobs/{job_id}/cancel")
async def cancel_quiz_job(job_id: str):
    with QUIZ_JOBS_LOCK:
        job = QUIZ_JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Quiz job not found")
        if job["status"] not in ("queued", "running"):
            return _public_quiz_job(job)
        job.update({"status": "cancelled", "stage": "Cancelled"})
        proc = job.get("_proc")
    if proc is not None:
        await run_in_threadpool(kill_quiz_render, proc)
    return {"job_id": job_id, "status": "cancelled"}


# ==== Quiz batch production
# Topics in, finished videos + metadata packs out, one at a time. The worker
# lives in core/quiz/batch.py; these are the real generate/check/save/render
# steps it calls. Rendering goes through _launch_quiz_render, so the global
# one-render-at-a-time cap still holds.

def _batch_generate(item: Dict[str, Any], spec: Dict[str, Any]) -> Dict[str, Any]:
    kind, topic, count, difficulty = spec["type"], item["topic"], spec["count"], spec["difficulty"]
    if kind == "ai":
        quiz = generate_quiz(topic, count=count, difficulty=difficulty, options=spec["options"],
                             language=spec["language"], avoid=quiz_used.questions(limit=100000))
    elif kind == "math":
        quiz = generate_math_quiz(count, difficulty)
        quiz["title"] = topic
    elif kind == "wordguess":
        category = topic.strip().lower().replace(" ", "_")
        if category not in WORD_CATEGORIES:
            raise ValueError(f"Unknown word category '{topic}'. Use one of: {', '.join(WORD_CATEGORIES)}")
        quiz = generate_word_guess(count, difficulty, category)
    else:
        quiz = generate_odd_one_out(count, difficulty, "mixed")
        quiz["title"] = topic
    quiz = validate_quiz(quiz)
    quiz["confirmed"] = True
    return quiz


def _batch_check(quiz: Dict[str, Any], item: Dict[str, Any], spec: Dict[str, Any]):
    notes = []
    checks = quiz_fact_check(quiz)
    tally: Dict[str, int] = {}
    for c in checks:
        q = quiz["questions"][c["index"]] if c["index"] < len(quiz["questions"]) else None
        if q and q.get("question") == c.get("question"):
            q["factCheck"] = c["factCheck"]
            tally[c["factCheck"]["status"]] = tally.get(c["factCheck"]["status"], 0) + 1
    if tally:
        notes.append("Fact-check: " + ", ".join(f"{tally[k]} {k}" for k in ("agree", "disagree", "unsure") if tally.get(k)))
    marked = quiz_used.mark(quiz)
    used_idx = [i for i, q in enumerate(marked["questions"]) if q.get("usedBefore")]
    if used_idx:
        swaps = quiz_replace_used(marked, quiz_used.questions(limit=100000), only=set(used_idx))
        for swap in swaps:
            marked["questions"][swap["index"]] = swap["replacement"]
        notes.append(f"Replaced {len(swaps)} of {len(used_idx)} previously used questions")
        quiz = validate_quiz(marked)
        quiz["confirmed"] = True
    return quiz, notes


def _batch_save(quiz: Dict[str, Any], item: Dict[str, Any], spec: Dict[str, Any]) -> Dict[str, Any]:
    settings = {**quiz_defaults.load(), **(spec.get("settings") or {})}
    template = str(settings.get("template") or "")
    if item["type"] == "math" and not template.startswith("mt_") and MATH_TEMPLATES:
        settings["template"] = next(iter(MATH_TEMPLATES))
    elif item["type"] == "wordguess" and not template.startswith("wg_") and WORD_TEMPLATES:
        settings["template"] = next(iter(WORD_TEMPLATES))
    settings["intro_title"] = settings.get("intro_title") or quiz.get("title") or item["topic"]
    return HistoryManager.save_quiz_project({
        "title": quiz.get("title") or item["topic"],
        "raw_input": f"Batch production: {item['topic']}",
        "quiz": quiz,
        "settings": normalize_quiz_settings(settings),
    })


def _batch_render(project: Dict[str, Any], item: Dict[str, Any], is_cancelled, on_stage) -> Dict[str, Any]:
    quiz_id, quiz = project["id"], project["quiz"]
    bad = quiz_missing_answers(quiz)
    if bad:
        raise RuntimeError(f"Questions {', '.join(map(str, bad[:10]))} need text, 2+ options and a correct answer")
    with QUIZ_JOBS_LOCK:
        if any(j.get("quiz_id") == quiz_id and j["kind"] == "render" and j["status"] in ("queued", "running") for j in QUIZ_JOBS.values()):
            raise RuntimeError("A render is already running for this quiz")
        job_id = uuid.uuid4().hex
        QUIZ_JOBS[job_id] = {"job_id": job_id, "kind": "render", "quiz_id": quiz_id, "preview": False, "status": "queued",
                             "progress": 0, "stage": "Starting renderer", "question": 0,
                             "total": len(quiz["questions"]), "created_at": time.time()}
    _launch_quiz_render(job_id, project, False)
    deadline = time.time() + 4 * 3600
    while time.time() < deadline:
        with QUIZ_JOBS_LOCK:
            job = dict(QUIZ_JOBS.get(job_id) or {})
        if not job:
            raise RuntimeError("Render job was lost")
        on_stage(job.get("stage") or "Rendering")
        if job["status"] == "completed":
            return job.get("result") or {}
        if job["status"] == "failed":
            raise RuntimeError(job.get("error") or "Render failed")
        if job["status"] == "cancelled":
            raise BatchCancelled()
        if is_cancelled():
            with QUIZ_JOBS_LOCK:
                current = QUIZ_JOBS.get(job_id)
                proc = current.get("_proc") if current else None
                if current and current["status"] in ("queued", "running"):
                    current.update({"status": "cancelled", "stage": "Cancelled"})
            if proc is not None:
                kill_quiz_render(proc)
            raise BatchCancelled()
        time.sleep(0.5)
    raise RuntimeError("Render timed out after 4 hours")


def _batch_metadata(quiz: Dict[str, Any], settings: Dict[str, Any], export: Dict[str, Any], item: Dict[str, Any]) -> Dict[str, Any]:
    meta = export.get("metadata")
    if isinstance(meta, list):
        meta = meta[0] if meta else None
    if isinstance(meta, dict) and meta.get("title"):
        return meta
    norm = normalize_quiz_settings(settings)
    return quiz_publish.metadata(quiz, norm, build_quiz_timeline(quiz, norm))


QUIZ_BATCHES = BatchManager(
    {"generate": _batch_generate, "check": _batch_check, "save": _batch_save,
     "render": _batch_render, "metadata": _batch_metadata},
    OUTPUTS_DIR / "Quiz" / "quiz-batches",
)


@app.post("/api/quiz/batch", status_code=202)
def start_quiz_batch(payload: Dict[str, Any] = Body(...)):
    try:
        return QUIZ_BATCHES.create(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/quiz/batches")
def list_quiz_batches():
    return {"batches": QUIZ_BATCHES.list()}


@app.get("/api/quiz/batch/{batch_id}")
def get_quiz_batch(batch_id: str):
    batch = QUIZ_BATCHES.get(batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    return batch


@app.post("/api/quiz/batch/{batch_id}/cancel")
def cancel_quiz_batch(batch_id: str):
    batch = QUIZ_BATCHES.cancel(batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    return batch


# ==== Metaphor Shorts

METAPHOR_ID_RE = re.compile(r"^[a-f0-9]{32}$")


def _metaphor_entry(path: Path) -> Dict[str, Any]:
    try:
        spec = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    except Exception:
        spec = {}
    return {**normalize_metaphor_spec(spec), "id": path.stem, "url": f"/api/metaphor/videos/{path.stem}", "created_at": path.stat().st_mtime}


def _metaphor_cancelled(job_id: str) -> bool:
    with QUIZ_JOBS_LOCK:
        return QUIZ_JOBS.get(job_id, {}).get("status") == "cancelled"


def _run_metaphor_script(job_id: str, theme: str):
    _set_quiz_job(job_id, status="running", stage="AI is writing the scene", progress=10)
    try:
        _set_quiz_job(job_id, status="completed", stage="Done", progress=100, result=write_metaphor_script(theme))
    except Exception as exc:
        _set_quiz_job(job_id, status="failed", stage="Script failed", error=str(exc)[:500])


def _run_metaphor_render(job_id: str, spec: Dict[str, Any]):
    _set_quiz_job(job_id, status="running", stage="Building the scene", progress=2)
    try:
        out = MetaphorRenderer(spec).render(
            METAPHOR_DIR / f"{uuid.uuid4().hex}.mp4",
            progress=lambda f: _set_quiz_job(job_id, progress=2 + 96 * f, stage="Rendering frames"),
            stop=lambda: _metaphor_cancelled(job_id),
        )
        _set_quiz_job(job_id, status="completed", stage="Done", progress=100, result=_metaphor_entry(out))
    except InterruptedError:
        pass
    except Exception as exc:
        _set_quiz_job(job_id, status="failed", stage="Render failed", error=str(exc)[:500])


@app.get("/api/metaphor/options")
def get_metaphor_options():
    return {
        "scenes": [{"id": k, **v} for k, v in METAPHOR_SCENES.items()],
        "bgm": [{"id": t["id"], "name": t["name"]} for t in BGMManager.get_tracks()],
        "defaults": METAPHOR_DEFAULTS,
        "duration": list(METAPHOR_DURATION),
        "palettes": [{"id": k, "label": v["label"], "swatch": v.get("swatch") or (["#%02X%02X%02X" % c for c in v["tones"]] if v["tones"] else None)} for k, v in METAPHOR_PALETTES.items()],
        "particles": [{"id": k, "label": v} for k, v in METAPHOR_PARTICLES.items()],
        "cameras": [{"id": k, "label": v} for k, v in METAPHOR_CAMERAS.items()],
        "fps": list(METAPHOR_FPS),
    }


@app.post("/api/metaphor/preview")
def metaphor_preview(payload: Dict[str, Any] = Body(...)):
    if not isinstance(payload.get("spec"), dict):
        raise HTTPException(status_code=400, detail="Missing scene settings")
    try:
        t = float(payload.get("t", 1.0))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid preview time")
    if not math.isfinite(t):
        raise HTTPException(status_code=400, detail="Invalid preview time")
    return Response(metaphor_preview_jpeg(payload["spec"], t), media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.get("/api/metaphor/thumbs/{scene}")
def metaphor_thumb(scene: str, palette: str = "midnight"):
    if scene not in METAPHOR_SCENES or palette not in METAPHOR_PALETTES or palette == "custom":
        raise HTTPException(status_code=404, detail="Scene not found")
    return Response(metaphor_scene_thumb(scene, palette), media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})


@app.post("/api/metaphor/script", status_code=202)
def start_metaphor_script(payload: Dict[str, Any] = Body(...)):
    theme = payload.get("theme")
    if not isinstance(theme, str) or not theme.strip():
        raise HTTPException(status_code=400, detail="Type a theme first")
    if len(theme) > 300:
        raise HTTPException(status_code=413, detail="Theme is too long (300 characters max)")
    return _start_quiz_job("metaphor_script", _run_metaphor_script, theme.strip())


@app.post("/api/metaphor/render", status_code=202)
def start_metaphor_render(payload: Dict[str, Any] = Body(...)):
    if not isinstance(payload.get("spec"), dict):
        raise HTTPException(status_code=400, detail="Missing scene settings")
    return _start_quiz_job("metaphor_render", _run_metaphor_render, normalize_metaphor_spec(payload["spec"]))


@app.get("/api/metaphor/videos")
def list_metaphor_videos():
    files = sorted(METAPHOR_DIR.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    return {"videos": [_metaphor_entry(p) for p in files[:60] if METAPHOR_ID_RE.match(p.stem)]}


def _metaphor_path(video_id: str) -> Path:
    path = METAPHOR_DIR / f"{video_id}.mp4"
    if not METAPHOR_ID_RE.match(video_id or "") or not path.is_file():
        raise HTTPException(status_code=404, detail="Video not found")
    return path


@app.get("/api/metaphor/videos/{video_id}")
def get_metaphor_video(video_id: str, download: bool = False):
    path = _metaphor_path(video_id)
    name = re.sub(r"[^A-Za-z0-9 _-]", "", _metaphor_entry(path)["title"]).strip() or "metaphor"
    return FileResponse(path, media_type="video/mp4", filename=f"{name}.mp4" if download else None)


@app.delete("/api/metaphor/videos/{video_id}")
def delete_metaphor_video(video_id: str):
    path = _metaphor_path(video_id)
    path.unlink(missing_ok=True)
    path.with_suffix(".json").unlink(missing_ok=True)
    return {"deleted": video_id}

def _quiz_video_path(project: Dict[str, Any], kind: str, index: int, f: Optional[int] = None) -> Path:
    if kind == "preview":
        path = QUIZ_DIR / project["id"] / "preview.mp4"
    else:
        exports = project["exports"]
        if not exports or not -len(exports) <= index < len(exports):
            raise HTTPException(status_code=404, detail="Export not found")
        files = exports[index].get("files") or []
        if f is not None and not 0 <= f < len(files):
            raise HTTPException(status_code=404, detail="Export not found")
        path = Path(files[f] if f is not None else exports[index]["path"])
        if OUTPUTS_DIR.resolve() not in path.resolve().parents:
            raise HTTPException(status_code=404, detail="Export not found")
        if f is None and files:
            if not path.is_dir():
                raise HTTPException(status_code=404, detail="Video folder is missing")
            return path
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Video file is missing")
    return path


@app.get("/api/quiz/projects/{quiz_id}/video")
def get_quiz_video(quiz_id: str, kind: str = "export", i: int = -1, f: Optional[int] = None):
    path = _quiz_video_path(_quiz_project_or_404(quiz_id), kind, i, f)
    if path.is_dir():
        raise HTTPException(status_code=400, detail="This export is a folder of videos: download the ZIP")
    return FileResponse(path, media_type="video/mp4", filename=path.name if kind == "export" else None)


@app.get("/api/quiz/projects/{quiz_id}/zip")
def get_quiz_export_zip(quiz_id: str, i: int = -1):
    folder = _quiz_video_path(_quiz_project_or_404(quiz_id), "export", i)
    if not folder.is_dir():
        raise HTTPException(status_code=400, detail="This export is a single video")
    zip_path = folder.with_suffix(".zip")
    if not zip_path.is_file():
        part = zip_path.with_suffix(".part.zip")
        with zipfile.ZipFile(part, "w", zipfile.ZIP_STORED) as zf:
            for item in sorted(folder.iterdir()):
                if item.is_file() and not item.name.endswith(".part.mp4"):
                    zf.write(item, f"{folder.name}/{item.name}")
        os.replace(part, zip_path)
    return FileResponse(zip_path, media_type="application/zip", filename=zip_path.name)


@app.get("/api/quiz/projects/{quiz_id}/bundle")
def get_quiz_export_bundle(quiz_id: str, i: int = -1):
    project = _quiz_project_or_404(quiz_id)
    name, text = _quiz_export_doc(project, i)
    path = _quiz_video_path(project, "export", i)
    export = project["exports"][i]
    if path.is_dir():
        items = [item for item in sorted(path.iterdir()) if item.is_file() and not item.name.endswith(".part.mp4")]
    else:
        items = [path] + [Path(export[k]) for k in ("thumbnail", "captions") if isinstance(export.get(k), str)]
    zip_path = TEMP_DIR / f"quiz_bundle_{uuid.uuid4().hex[:8]}.zip"
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_STORED) as zf:
        for item in items:
            if item.is_file() and OUTPUTS_DIR.resolve() in item.resolve().parents:
                zf.write(item, f"{name}/{item.name}")
        zf.writestr(f"{name}/{name}_youtube_brief.txt", text.encode("utf-8-sig"))
    return FileResponse(zip_path, media_type="application/zip", filename=f"{name}.zip",
                        background=BackgroundTask(zip_path.unlink, missing_ok=True))


@app.post("/api/quiz/projects/{quiz_id}/open-folder")
def open_quiz_export_folder(quiz_id: str, i: int = -1):
    path = _quiz_video_path(_quiz_project_or_404(quiz_id), "export", i)
    if os.name != "nt":
        raise HTTPException(status_code=501, detail="Open folder is only available on Windows")
    subprocess.Popen(["explorer", "/select,", str(path.resolve())])
    return {"status": "opened", "path": str(path)}


@app.post("/api/clips/reburn")
def reburn_clip_subtitles(payload: Dict[str, Any] = Body(...)):
    """
    In-Browser Subtitle Editor Re-Burn Endpoint:
    Re-generates ASS subtitles with custom user-edited words & power colors,
    and rapidly re-renders the 9:16 clip via NVIDIA NVENC in ~2 seconds!
    """
    clip_id = payload.get("clip_id")
    words = payload.get("words", [])
    subtitle_style = payload.get("subtitle_style", "hormozi")
    progress_bar_color = payload.get("progress_bar_color", "#00E5FF")
    bgm_track = payload.get("bgm_track", "none")
    bgm_volume = float(payload.get("bgm_volume", 0.12))
    top_caption_style = payload.get("top_caption_style", "editorial_glass")

    clip = HistoryManager.get_clip_by_id(clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found in history.")

    source_video = clip.get("source_video")
    if not source_video or not Path(source_video).is_file():
        raise HTTPException(status_code=400, detail="Original source video not found on disk for re-burn.")

    start_sec = float(clip.get("start_sec", 0.0))
    duration = float(clip.get("duration", 30.0))
    layout_mode = payload.get("layout_mode", clip.get("layout_mode", "speaker_focus"))
    topic_title = payload.get("title", clip.get("title", ""))
    part_info = clip.get("part_info", "")
    top_padding = float(payload.get("top_padding", payload.get("pad_top", clip.get("top_padding", 0.0))))
    bottom_padding = float(payload.get("bottom_padding", payload.get("pad_bottom", clip.get("bottom_padding", 0.0))))
    canvas_bg = payload.get("canvas_bg", clip.get("canvas_bg", "solid_black"))
    top_space = int(payload.get("top_space", clip.get("canvas_top_space", 450)))
    top_caption_style = payload.get("top_caption_style", clip.get("top_caption_style", "editorial_glass"))

    # Step 1: Compute framing filter via unified layout engine
    tracker = SmartFaceTracker()
    crop_filter, actual_layout = tracker.build_layout_filter(
        video_path=source_video,
        start_sec=start_sec,
        duration=duration,
        layout_mode=layout_mode,
        top_padding=top_padding,
        bottom_padding=bottom_padding,
        canvas_bg=canvas_bg,
        target_w=1080,
        target_h=1920,
        enable_hook_zoom=False,
        canvas_top_space=top_space
    )

    # Step 2: Generate updated .ass subtitle file with safe area spacing
    ass_path = TEMP_DIR / f"reburn_{clip_id}_{int(time.time())}.ass"
    SubtitleGenerator.create_ass_file(
        words=words,
        output_path=ass_path,
        style_key=subtitle_style,
        words_per_batch=3,
        clip_start_offset=start_sec,
        clip_duration=duration,
        topic_headline=topic_title,
        part_info=part_info,
        show_headline_banner=True,
        enable_auto_emojis=True,
        layout_mode=actual_layout,
        top_padding=top_padding,
        bottom_padding=bottom_padding,
        top_caption_style=top_caption_style,
        caption_overrides=payload.get("caption_overrides")
    )

    # Step 3: Fast GPU re-render
    renderer = VideoRenderer()
    out_filename = f"edited_{clip['project_id']}_{int(start_sec)}_{int(time.time())}.mp4"
    rendered_path = renderer.render_clip(
        video_path=source_video,
        start_sec=start_sec,
        duration=duration,
        crop_filter=crop_filter,
        ass_subtitle_path=str(ass_path),
        output_filename=out_filename,
        progress_bar_color=progress_bar_color,
        bgm_track=bgm_track,
        bgm_volume=bgm_volume
    )

    # Step 4: Update full transcript and history DB
    full_text = " ".join(w.get("word", "") for w in words)
    HistoryManager.update_clip(clip_id, {
        "filename": out_filename,
        "subtitle_style": subtitle_style,
        "full_transcript": full_text,
        "words_json": json.dumps(words),
        "top_padding": top_padding,
        "bottom_padding": bottom_padding,
        "layout_mode": actual_layout,
        "output_file": str(rendered_path)
    })

    updated = HistoryManager.get_clip_by_id(clip_id)
    return {
        "status": "success",
        "clip": updated,
        "filename": out_filename,
        "output_file": str(rendered_path)
    }


@app.post("/api/clips/custom-extract/start", status_code=202)
def start_custom_extract_job(payload: Dict[str, Any] = Body(...)):
    project_id = payload.get("project_id")
    if not isinstance(project_id, str) or not project_id:
        raise HTTPException(status_code=400, detail="project_id is required")

    project = HistoryManager.get_project_by_id(project_id)
    if not project or not _resolve_video_source(project_id):
        raise HTTPException(status_code=404, detail="Source video not found for this project.")

    try:
        start_sec = float(payload.get("start_sec", 0.0))
        end_sec = float(payload.get("end_sec", start_sec + 30.0))
        project_duration = float(project.get("duration") or 0.0)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Chapter start and end must be valid numbers")
    if not math.isfinite(start_sec) or not math.isfinite(end_sec):
        raise HTTPException(status_code=400, detail="Chapter start and end must be finite numbers")
    if start_sec < 0 or end_sec <= start_sec or (project_duration and start_sec >= project_duration):
        raise HTTPException(status_code=400, detail="Chapter time range is outside the source video")
    if project_duration:
        end_sec = min(end_sec, project_duration)
    if end_sec <= start_sec:
        raise HTTPException(status_code=400, detail="Chapter time range is outside the source video")

    with EDITOR_RENDER_JOBS_LOCK:
        if any(
            job["project_id"] == project_id and job["status"] in ("queued", "running")
            for job in EDITOR_RENDER_JOBS.values()
        ):
            raise HTTPException(status_code=409, detail="Another render is already running for this project")

        job_id = str(uuid.uuid4())
        EDITOR_RENDER_JOBS[job_id] = {
            "job_id": job_id,
            "project_id": project_id,
            "kind": "chapter_extraction",
            "status": "queued",
            "progress": 0,
            "stage": "Queued",
            "detail": "Waiting to extract this topic chapter",
            "created_at": time.time()
        }

    job_payload = dict(payload)
    job_payload["start_sec"] = start_sec
    job_payload["end_sec"] = end_sec
    job_payload["_progress_job_id"] = job_id
    threading.Thread(
        target=_run_custom_extract_job,
        args=(job_id, job_payload),
        daemon=True
    ).start()
    return {"job_id": job_id, "status": "queued"}


@app.post("/api/clips/custom-extract")
def extract_custom_clip(payload: Dict[str, Any] = Body(...)):
    """
    Extracts a custom 9:16 vertical short from specified timestamps.
    Automatically formats subtitles, facial tracking, and BGM ducking!
    """
    project_id = payload.get("project_id")
    progress_job_id = payload.get("_progress_job_id")
    start_sec = float(payload.get("start_sec", 0.0))
    end_sec = float(payload.get("end_sec", start_sec + 30.0))
    custom_title = payload.get("title", "CUSTOM HIGHLIGHT")
    subtitle_style = payload.get("subtitle_style", "hormozi")
    layout_mode = payload.get("layout_mode", "speaker_focus")
    canvas_top_space = int(payload.get("top_space", payload.get("canvas_top_space", 450)))
    canvas_bg = payload.get("canvas_bg", "solid_black")
    progress_bar_color = payload.get("progress_bar_color", "#00E5FF")
    bgm_track = payload.get("bgm_track", "none")
    bgm_volume = float(payload.get("bgm_volume", 0.12))
    top_caption_style = payload.get("top_caption_style", "editorial_glass")

    duration = max(3.0, end_sec - start_sec)

    proj = HistoryManager.get_project_by_id(project_id)
    resolved_source = _resolve_video_source(project_id)
    if not proj or not resolved_source:
        raise HTTPException(status_code=404, detail="Source video not found for this project.")
    _set_editor_render_progress(
        progress_job_id, 5, "Preparing chapter",
        "Finding transcript text and checking the selected chapter range"
    )

    source_video = str(resolved_source)
    clip_id = f"{project_id}_custom_{uuid.uuid4().hex[:12]}"

    segments = proj.get("transcript_segments", [])
    matching_text = []
    start_idx = None
    end_idx = None
    for s in segments:
        if s.get("start", 0) <= end_sec and s.get("end", 0) >= start_sec:
            if start_idx is None:
                start_idx = s
            end_idx = s
            matching_text.append(s.get("text", ""))

    # Snapping custom selections to Whisper sentence boundaries prevents
    # manually selected clips from starting or ending on half of a thought.
    if start_idx is not None:
        start_sec = max(0.0, float(start_idx.get("start", start_sec)) - 0.15)
        end_sec = float(end_idx.get("end", end_sec)) + 0.25
        duration = max(3.0, end_sec - start_sec)

    full_text = " ".join(matching_text) or custom_title
    _set_editor_render_progress(
        progress_job_id, 12, "Transcribing chapter captions",
        "Extracting word-level caption timings from the selected audio"
    )
    pipeline = ClipForgePipeline()
    custom_words = pipeline.transcriber.transcribe_segment(source_video, start_sec, duration)
    if not custom_words:
        approx_words = full_text.split()
        w_dur = duration / max(1, len(approx_words))
        custom_words = [
            {
                "word": word,
                "start": round(start_sec + i * w_dur, 2),
                "end": round(start_sec + (i + 0.9) * w_dur, 2)
            }
            for i, word in enumerate(approx_words)
        ]
    chapter_hook = (
        str(custom_words[0].get("word") or "").strip()
        if custom_words else custom_title
    ) or custom_title

    _set_editor_render_progress(
        progress_job_id, 30, "Analyzing framing",
        "Preparing vertical framing for the chapter clip"
    )
    top_padding = float(payload.get("top_padding", payload.get("pad_top", 0.0)))
    bottom_padding = float(payload.get("bottom_padding", payload.get("pad_bottom", 0.0)))
    top_pct = max(0.0, min(45.0, float(top_padding))) / 100.0
    bottom_pct = max(0.0, min(45.0, float(bottom_padding))) / 100.0
    if top_pct + bottom_pct > 0.80:
        scale_pad = 0.80 / (top_pct + bottom_pct)
        top_pct *= scale_pad
        bottom_pct *= scale_pad
    has_padding = (top_pct > 0 or bottom_pct > 0)
    top_pad_px = int(round(1920 * top_pct))
    bottom_pad_px = int(round(1920 * bottom_pct))
    available_h = max(100, 1920 - top_pad_px - bottom_pad_px)

    fit_top_space = max(top_pad_px, max(80, min(950, canvas_top_space))) if not has_padding else top_pad_px
    fit_video_h = min(608, available_h)

    # Compute framing crop via unified layout engine
    tracker = SmartFaceTracker()
    crop_filter, actual_layout = tracker.build_layout_filter(
        video_path=source_video,
        start_sec=start_sec,
        duration=duration,
        layout_mode=layout_mode,
        top_padding=top_padding,
        bottom_padding=bottom_padding,
        canvas_bg=canvas_bg,
        target_w=1080,
        target_h=1920,
        enable_hook_zoom=False,
        canvas_top_space=canvas_top_space
    )

    # Generate .ass subtitles
    _set_editor_render_progress(
        progress_job_id, 38, "Preparing subtitles",
        "Applying the selected caption style and topic headline"
    )
    ass_path = TEMP_DIR / f"custom_{clip_id}.ass"
    SubtitleGenerator.create_ass_file(
        words=custom_words,
        output_path=ass_path,
        style_key=subtitle_style,
        words_per_batch=3,
        clip_start_offset=start_sec,
        clip_duration=duration,
        topic_headline=custom_title,
        show_headline_banner=True,
        enable_auto_emojis=True,
        layout_mode=actual_layout,
        top_space=fit_top_space,
        video_h=fit_video_h,
        top_padding=top_padding,
        bottom_padding=bottom_padding,
        top_caption_style=top_caption_style,
        caption_overrides=payload.get("caption_overrides")
    )

    # Fast GPU Render
    renderer = VideoRenderer()
    out_filename = f"custom_{project_id[:8]}_{int(start_sec)}_{clip_id[-8:]}.mp4"
    _set_editor_render_progress(
        progress_job_id, 48, "Rendering chapter",
        "FFmpeg is encoding the vertical video and audio"
    )

    def on_render_progress(percent: float):
        _set_editor_render_progress(
            progress_job_id,
            48 + 0.40 * percent,
            "Rendering chapter",
            f"Video and audio encoding is {round(percent)}% complete"
        )

    rendered_path = renderer.render_clip(
        video_path=source_video,
        start_sec=start_sec,
        duration=duration,
        crop_filter=crop_filter,
        ass_subtitle_path=str(ass_path),
        output_filename=out_filename,
        progress_bar_color=progress_bar_color,
        bgm_track=bgm_track,
        bgm_volume=bgm_volume,
        progress_cb=on_render_progress if progress_job_id else None
    )

    # Generate three distinct covers: layout, copy angle, title and frame differ.
    _set_editor_render_progress(
        progress_job_id, 90, "Creating chapter cover",
        "Designing three distinct covers and a social caption"
    )
    thumb_path = OUTPUTS_DIR / f"{Path(out_filename).stem}.jpg"
    cover_copies = TikTokThumbnailDesigner.generate_ai_copy_variations(
        topic=custom_title,
        title=custom_title,
        hook=chapter_hook,
        transcript=full_text,
        archetypes=[v[2] for v in TikTokThumbnailDesigner.COVER_VARIANTS],
    )
    cover_titles = TikTokThumbnailDesigner.cover_titles(custom_title, chapter_hook)
    for v_idx, (suffix, cover_style, cover_arch, cover_pos) in enumerate(TikTokThumbnailDesigner.COVER_VARIANTS):
        cover_variant = OUTPUTS_DIR / f"{Path(out_filename).stem}_{suffix}.jpg"
        cover_copy = cover_copies.get(cover_arch) or {}
        try:
            TikTokThumbnailDesigner.create_tiktok_thumbnail(
                video_path=str(rendered_path),
                output_jpg_path=str(cover_variant),
                topic=custom_title,
                title=cover_titles[v_idx],
                hook=chapter_hook,
                transcript=full_text,
                crop_filter=crop_filter,
                source_clean_video=source_video,
                timestamp_sec=start_sec + max(0.5, duration * cover_pos),
                frame_window_sec=max(1.5, duration * 0.3),
                copy_data=cover_copy,
                style=cover_style,
                archetype=cover_arch,
            )
        except Exception as te:
            print(f"[Thumbnail Warning] Custom clip {suffix} cover error: {te}")
    first_cover = OUTPUTS_DIR / f"{Path(out_filename).stem}_thumb_1.jpg"
    if first_cover.is_file():
        shutil.copy2(str(first_cover), str(thumb_path))
    generated_cover_names = [
        f"{Path(out_filename).stem}_{suffix}.jpg"
        for suffix, *_ in TikTokThumbnailDesigner.COVER_VARIANTS
        if (OUTPUTS_DIR / f"{Path(out_filename).stem}_{suffix}.jpg").is_file()
    ]

    # Generate social media kit
    detector = ViralDetector()
    social_kit = detector.generate_social_kit(
        title=custom_title,
        hook=chapter_hook,
        transcript=full_text
    )
    social_kit["clip_brief"] = ClipBriefAgent().create_brief(
        transcript=full_text,
        topic=custom_title,
        title=custom_title,
        hook=chapter_hook,
    )

    new_clip = {
        "id": clip_id,
        "project_id": project_id,
        "filename": out_filename,
        "cover": f"{Path(out_filename).stem}.jpg",
        "covers": generated_cover_names,
        "title": custom_title,
        "hook": chapter_hook,
        "virality_score": 93,
        "narrative_breakdown": {"hook_score": 93, "story_score": 92, "conclusion_score": 94},
        "duration": round(duration, 2),
        "start": start_sec,
        "end": end_sec,
        "subtitle_style": subtitle_style,
        "layout_mode": layout_mode,
        "top_padding": top_padding,
        "bottom_padding": bottom_padding,
        "social_kit": social_kit,
        "clip_brief": social_kit["clip_brief"],
        "full_transcript": full_text,
        "words": custom_words,
        "output_file": str(rendered_path)
    }

    # Save into DB
    _set_editor_render_progress(
        progress_job_id, 97, "Adding clip to project",
        "Saving the rendered clip to this project's library"
    )
    HistoryManager.add_single_clip(new_clip)
    _set_editor_render_progress(progress_job_id, 99, "Refreshing project", "Chapter clip saved")

    return {"status": "success", "clip": new_clip}

@app.post("/api/clips/{clip_id}/thumbnail/generate-hooks")
async def generate_clip_thumbnail_hooks(clip_id: str, payload: Dict[str, Any] = Body(default={})):
    """Generates four transcript-grounded TikTok thumbnail copy options."""
    clip = HistoryManager.get_clip_by_id(clip_id)
    topic = payload.get("topic") or (clip.get("title") if clip else "") or "PODCAST TOPIC"
    transcript = payload.get("transcript") or (clip.get("full_transcript") if clip else "") or ""
    hook = payload.get("hook") or (clip.get("hook") if clip else "") or ""

    archetypes = [
        ("curiosity", "🤯 Cognitive Dissonance (Curiosity)"),
        ("warning", "⚠️ Loss Aversion (Red Alert)"),
        ("formula", "⚡ Paradigm Shift (Blueprint)"),
        ("callout", "🎯 Identity Question (Callout)")
    ]

    copies = await run_in_threadpool(
        TikTokThumbnailDesigner.generate_ai_copy_variations,
        topic=topic,
        title=topic,
        hook=hook,
        transcript=transcript,
        archetypes=[key for key, _label in archetypes],
    )
    results = []
    for arch_key, arch_label in archetypes:
        copy = copies[arch_key]
        copy["archetype"] = arch_key
        copy["label"] = arch_label
        copy["full_headline"] = f"{copy.get('headline_1', '')} {copy.get('headline_2', '')}".strip()
        results.append(copy)

    return {
        "status": "success",
        "topic": topic,
        "hooks": results,
        "source": results[0].get("generation_source", "heuristic_fallback") if results else "none",
        "model": results[0].get("model", "") if results else "",
        "warning": results[0].get("generation_warning") if results else None,
    }

@app.post("/api/clips/{clip_id}/thumbnail/regenerate")
async def regenerate_clip_thumbnail(clip_id: str, payload: Dict[str, Any] = Body(default={})):
    """Regenerates the AI TikTok cover thumbnail for a specific clip with custom styles, colors, and hooks."""
    clip = HistoryManager.get_clip_by_id(clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")

    fn = clip.get("filename")
    if not fn:
        raise HTTPException(status_code=400, detail="Clip has no video filename")

    vid_path = OUTPUTS_DIR / fn
    if not vid_path.exists():
        raise HTTPException(status_code=404, detail="Rendered video not found on disk")

    thumb_path = OUTPUTS_DIR / f"{Path(fn).stem}.jpg"
    topic = payload.get("topic") or clip.get("title") or "HIGHLIGHT"
    hook = payload.get("hook") or clip.get("hook") or ""
    transcript = payload.get("transcript") or clip.get("full_transcript") or ""

    style = payload.get("style", "hormozi")
    accent_color = payload.get("accent_color", "#FFE600")
    archetype = payload.get("archetype", "curiosity")
    timestamp_sec = float(payload.get("timestamp_sec", 1.2))

    # Preserve the user's edits while filling any unfinished fields from a grounded draft.
    headline_1 = str(payload.get("headline_1") or "").strip()
    headline_2 = str(payload.get("headline_2") or "").strip()
    contra_val = str(payload.get("contradiction_banner") or "").strip().upper()[:34]
    urgency_val = str(payload.get("urgency_badge") or "").strip().upper()[:38]
    visual_concept = str(payload.get("visual_concept") or "").strip().lower()
    copy_data = None
    if not headline_1 or not headline_2:
        copy_data = await run_in_threadpool(
            TikTokThumbnailDesigner.generate_ai_copy,
            topic=topic,
            title=clip.get("title") or topic,
            hook=hook,
            transcript=transcript,
            archetype=archetype,
        )
    if copy_data is None:
        copy_data = {
            "archetype": archetype,
            "exact_topic": TikTokThumbnailDesigner.extract_clean_topic(
                topic=topic, title=clip.get("title") or topic, hook=hook, transcript=transcript
            ),
            "category": str(payload.get("category") or "INSIGHT").strip()[:20].upper(),
            "pill_badge": str(payload.get("category") or "INSIGHT").strip()[:20].upper(),
            "headline_white": headline_1[:38].upper(),
            "headline_yellow_1": headline_2[:38].upper(),
            "headline_yellow_2": str(payload.get("subheadline") or "").strip()[:40].upper(),
            "headline_1": headline_1[:38].upper(),
            "headline_2": headline_2[:38].upper(),
            "subheadline": str(payload.get("subheadline") or "").strip()[:40].upper(),
            "contradiction_banner": contra_val or "NORMAL ≠ HEALTHY",
            "urgency_badge": urgency_val or "WATCH BEFORE YOUR NEXT APPT",
            "visual_concept": visual_concept or "general_studio",
            "speaker_name": "PODCAST GUEST",
            "speaker_tag": "PODCAST CLIP",
            "generation_source": payload.get("copy_source") or "custom",
            "model": payload.get("copy_model") or "",
            "generation_warning": payload.get("copy_warning") or None,
        }
    else:
        copy_data.update({
            "archetype": archetype,
            "category": str(payload.get("category") or copy_data.get("category", "INSIGHT")).strip()[:20].upper(),
            "pill_badge": str(payload.get("category") or copy_data.get("pill_badge", "INSIGHT")).strip()[:20].upper(),
            "headline_white": headline_1[:38].upper() or copy_data.get("headline_white", ""),
            "headline_yellow_1": headline_2[:38].upper() or copy_data.get("headline_yellow_1", ""),
            "headline_yellow_2": str(payload.get("subheadline") or "").strip()[:40].upper(),
            "headline_1": headline_1[:38].upper() or copy_data.get("headline_white", ""),
            "headline_2": headline_2[:38].upper() or copy_data.get("headline_yellow_1", ""),
            "subheadline": str(payload.get("subheadline") or "").strip()[:40].upper(),
            "contradiction_banner": contra_val or copy_data.get("contradiction_banner", "NORMAL ≠ HEALTHY"),
            "urgency_badge": urgency_val or copy_data.get("urgency_badge", "WATCH BEFORE YOUR NEXT APPT"),
            "visual_concept": visual_concept or copy_data.get("visual_concept", "general_studio"),
            "generation_source": (
                payload.get("copy_source")
                or ("custom" if headline_1 or headline_2 else copy_data.get("generation_source", "ollama"))
            ),
            "model": payload.get("copy_model") or copy_data.get("model", ""),
            "generation_warning": payload.get("copy_warning") or copy_data.get("generation_warning"),
        })

    await run_in_threadpool(
        TikTokThumbnailDesigner.create_tiktok_thumbnail,
        video_path=str(vid_path),
        output_jpg_path=str(thumb_path),
        topic=topic,
        title=clip.get("title") or topic,
        hook=hook,
        transcript=transcript,
        timestamp_sec=timestamp_sec,
        copy_data=copy_data,
        style=style,
        accent_color=accent_color,
        archetype=archetype,
    )

    return {
        "status": "success",
        "thumbnail_url": f"/media/{clip['project_id']}/{thumb_path.name}?t={int(time.time())}",
        "filename": thumb_path.name,
        "style": style,
        "accent_color": accent_color,
        "timestamp_sec": timestamp_sec,
        "copy_data": copy_data
    }


@app.post("/api/clips/{clip_id}/set-cover")
def set_active_clip_cover(clip_id: str, payload: Dict[str, Any] = Body(...)):
    """Sets the chosen cover thumbnail as the default primary cover for the clip."""
    cover_file = payload.get("cover")
    if not cover_file:
        raise HTTPException(status_code=400, detail="Cover filename is required")

    clip = HistoryManager.get_clip_by_id(clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")

    HistoryManager.update_clip(clip_id, {"cover": cover_file})

    # Also update in active JOBS cache if present
    for jid, job in JOBS.items():
        if job.get("result") and job["result"].get("clips"):
            for c in job["result"]["clips"]:
                if c.get("id") == clip_id:
                    c["cover"] = cover_file

    project_id = clip.get("project_id", "")
    return {
        "status": "success",
        "clip_id": clip_id,
        "cover": cover_file,
        "thumbnail_url": f"/media/{project_id}/{cover_file}?t={int(time.time())}"
    }


if __name__ == "__main__":
    import socket
    import sys
    import uvicorn

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server_check:
        server_check.settimeout(0.25)
        if server_check.connect_ex(("127.0.0.1", 8000)) == 0:
            print("Hookline is already running at http://127.0.0.1:8000; not starting a duplicate server.")
            sys.exit(0)

    print("\n" + "=" * 60)
    print("  Hookline Studio is starting up!")
    print("  Open your browser at: http://localhost:8000")
    print("=" * 60 + "\n")
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=False)
