# App Architecture — How ClipForge AI Studio Works

## Overview

ClipForge AI Studio is a local-first, end-to-end video clipping pipeline built with **FastAPI** (backend) and **Vanilla JavaScript/HTML5** (frontend). Everything runs locally on your machine — no cloud subscriptions, no credits, no watermarks.

## Directory Structure

```
cliping/
├── app.py                          # FastAPI Application Server & All REST Endpoints
├── run.bat                         # One-click Windows desktop launcher
├── test_pipeline.py                # End-to-end integration test suite
├── requirements.txt                # Python package dependencies
├── core/
│   ├── config.py                   # Paths, hardware detection, default configs
│   ├── pipeline.py                 # Unified end-to-end orchestrator
│   ├── transcriber.py              # faster-whisper audio extraction & timestamps
│   ├── viral_detector.py           # Ollama LLM + heuristic viral moment finder
│   ├── face_tracker.py             # OpenCV YuNet face tracking & 9:16 auto-reframe
│   ├── subtitles.py                # ASS karaoke kinetic subtitle generator
│   ├── renderer.py                 # FFmpeg rendering engine (NVENC + CPU)
│   ├── ai_engine.py                # MultiModelAIEngine: Ollama + Gemini cloud routing
│   ├── ollama_manager.py           # Ollama facade + social kit generation
│   ├── clip_brief_agent.py         # AI-generated clip explanations & key points
│   ├── sentence_aligner.py         # Semantic sentence reconstruction with narrative roles
│   ├── docs_generator.py           # .docx, .txt, .md clip & session documentation
│   ├── tight_cut.py                # Dead-air removal engine
│   ├── thumbnail_designer.py       # TikTok thumbnail generator with AI copy
│   ├── bgm_manager.py              # Royalty-free background music loops (synthesized)
│   ├── audio_enhancer.py           # Voice clarifier, color grading, watermark filters
│   ├── editor_project.py           # Timeline editor project schema validation (v2)
│   ├── history_manager.py          # SQLite project/clip history manager
│   ├── gdrive_manager.py           # Google Drive sync for mobile clip uploads
│   ├── cloud_providers.py          # Gemini + future-ready cloud AI provider registry
│   └── youtube_downloader.py       # YouTube video metadata & download
├── web/
│   ├── static/css/style.css        # Glassmorphism dark UI styles
│   ├── static/js/app.js            # PeakCut unified frontend engine (~7,800 lines)
│   ├── static/gradient-ascii.js    # Gradient ASCII background engine
│   ├── static/brand/               # Logos, favicon, demo media
│   └── templates/index.html        # Single-page application shell
└── storage/
    ├── models/                     # Local ONNX models (YuNet face detector)
    ├── uploads/                    # Staged source videos
    ├── outputs/                    # Finished 9:16 viral MP4 clips (+ topic folders)
    ├── temp/                       # Working audio slices, ASS subtitle files
    ├── assets/bgm/                 # Synthesized royalty-free BGM loops
    ├── clipforge_v2.db             # SQLite history database
    └── ai_engine_config.json       # AI engine settings
```

## Pipeline Data Flow

```
INPUT → TRANSCRIBE (Whisper) → SENTENCE RECONSTRUCTION → AI VIRAL DETECTION
    → FACE TRACK (YuNet) → TIGHTCUT (dead-air removal) → SUBTITLES (ASS)
    → RENDER (FFmpeg NVENC/CPU) → THUMBNAILS → SOCIAL KIT → DOCS → HISTORY
```

### Step 1 — Transcription (`core/transcriber.py`)
- Extracts 16kHz mono PCM WAV audio via FFmpeg
- Loads `faster-whisper` (tiny/base/small/medium/large-v3-turbo)
- Auto-detects CUDA; falls back to CPU `int8`
- Returns segments + word-level timestamps with VAD filtering

### Step 2 — Sentence Reconstruction (`core/sentence_aligner.py`)
- Reconstructs raw words into complete sentences
- Tags narrative roles: `is_hook`, `is_conclusion`, `is_dependent_start`, `is_hanging_end`
- Guarantees clips never start/end mid-thought

### Step 3 — AI Viral Detection (`core/viral_detector.py`)
- Modes: `highlights` (standalone) or `parting` (episodic Part 1/2/3)
- Tries LLM (Ollama/Gemini) first; falls back to heuristic scoring
- Scores on hook, story, conclusion, pace, duration sweet-spot (60–90s)
- Generates podcast executive summary

### Step 4 — Face Tracking (`core/face_tracker.py`)
- OpenCV YuNet DNN face detector (ONNX)
- Single speaker: active speaker tracking with EMA smoothing
- Multi-speaker: mouth-activity analysis
- Layouts: `speaker_focus`, `face_center`, `fit_canvas`, `split_screen`, `blur`, `center_crop`
- Safe area top/bottom padding (0–45%)

### Step 5 — TightCut (`core/tight_cut.py`)
- Removes pauses > 0.65s, compresses to 0.2s breathing gaps
- Shifts subtitle timestamps to stay in sync

### Step 6 — Subtitles (`core/subtitles.py`)
- ASS format with word-by-word karaoke `\kf` highlighting
- 16+ caption styles, power keyword colors, auto-emojis
- Top explanatory caption card with series part badges

### Step 7 — Rendering (`core/renderer.py`)
- FFmpeg slice + crop + scale to 1080×1920 (9:16)
- NVENC GPU with `libx264` CPU fallback
- Color grading, watermark, progress bar, voice clarifier, loudnorm
- Anti-copyright pitch/tempo shifting

### Step 8–10 — Thumbnails, Social Kits, Docs, History
- AI TikTok thumbnails with real speaker frames
- Social media kit (titles, hashtags, posting times)
- Per-clip .docx/.txt/.md docs in topic folders
- SQLite persistence of projects and clips