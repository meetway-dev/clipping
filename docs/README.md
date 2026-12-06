# ClipForge AI Studio — Complete Documentation

> **ClipForge AI Studio** is a 100% free, local, open-source podcast and video clipping suite that transforms lengthy podcasts and videos into viral, high-retention 9:16 Shorts, Reels, and TikToks with smart face tracking, motion re-framing, animated karaoke subtitles, AI viral moment detection, and full social publishing kits — all running locally on your laptop.

## Documentation Index

| Document | Description |
|----------|-------------|
| [App Architecture](app-architecture.md) | System architecture, pipeline workflow, and how everything works end-to-end |
| [API Routes (A-Z)](api-routes.md) | Every FastAPI endpoint, request/response schemas, parameters, and examples |
| [LLM Models & AI Engine](llm-ai-models.md) | Local Ollama models, Gemini free API, model assignments, routing, processing modes, cloud providers |
| [UI, Settings & Options A-Z](ui-settings.md) | Web UI components, all settings panels, caption styles, layouts, composer options, and toggles |
| [Pipeline Workflow](pipeline-workflow.md) | Step-by-step pipeline: transcription → viral detection → face tracking → subtitles → rendering → social kits |
| [Storage & Configuration](storage-config.md) | Directory structure, config files, environment variables, database schema |
| [CLI Reference](cli-reference.md) | Command-line usage, run.bat, environment setup |

## Quick Start

```bash
# Launch the Studio (Windows)
run.bat

# Or directly
python app.py

# Open browser at
http://localhost:8000
```

## Core Features (A-Z)

- **AI Viral Moment Detection** — LLM-powered or heuristic viral clip discovery with complete narrative arcs
- **Local LLM Integration** — Ollama (Llama 3.2, Mistral, Qwen) + Gemini Free API cloud routing
- **Smart 9:16 Auto-Reframe** — OpenCV YuNet face detection with EMA-smooth tracking
- **Dynamic Animated Subtitles** — ASS karaoke word-by-word highlighting with 16+ styles
- **Top Topic Headline Banner** — Opus Clip style explanatory topic cards
- **TightCut Dead-Air Removal** — Removes silences >0.65s, compresses to 0.2s breathing gaps
- **Background Music** — Royalty-free AI-synthesized loops with speech auto-ducking
- **Voice Clarifier** — FFT denoising, EQ, compression, EBU R128 loudness normalization
- **Color Grading** — 5 cinematic presets + custom pitch/tempo anti-copyright shielding
- **Social Media Kit** — TikTok/Instagram/YouTube titles, descriptions, hashtags, posting times
- **Clip Documentation** — Auto-generated .docx, .txt, .md per clip
- **Google Drive Sync** — Upload clips directly to mobile for TikTok posting
- **History & Projects** — SQLite database with full project/clip persistence
- **Timeline Editor** — Custom clip sequencing and multi-track editing

---

**Version:** 1.1.0 | **Server:** FastAPI | **Frontend:** Vanilla JS + HTML5/CSS3 | **Processing:** Local-first, 100% free