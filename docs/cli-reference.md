# CLI Reference — Command-Line Usage

---

## Launching the Studio

### Windows (One-Click)

```bash
run.bat
```

Launches `app.py` and opens the browser at `http://localhost:8000`.

### Direct Python

```bash
python app.py
```

Server: FastAPI on `http://localhost:8000`  
UI: Single-page application served from `web/templates/index.html`

---

## Running Tests

```bash
# Run the end-to-end pipeline integration test
python test_pipeline.py

# Run AI engine tests
pytest tests/test_ai_engine.py

# Run cloud AI routing tests
pytest tests/test_cloud_ai_routing.py
```

---

## Ollama Commands (External)

```bash
# Check if Ollama is running
ollama list

# Pull a model
ollama run llama3.2
ollama run qwen3.5:4b
ollama run mistral
ollama run nomic-embed-text:latest

# Start Ollama service
ollama serve

# Remove a model
ollama rm model_name
```

---

## FFmpeg Commands (Manual)

ClipForge uses FFmpeg internally for all video/audio processing. You can verify FFmpeg is available:

```bash
ffmpeg -version
```

### Key FFmpeg Filters Used by ClipForge

| Purpose | Filter |
|---------|--------|
| Audio extraction | `-vn -acodec pcm_s16le -ar 16000 -ac 1` |
| Video crop to 9:16 | `crop='min(iw,ih*9/16)':'min(ih,iw*16/9)':(iw-ow)/2:(ih-oh)/2` |
| Scale to 1080x1920 | `scale=1080:1920:flags=bicubic` |
| Burn ASS subtitles | `ass='path/to/subtitles.ass'` |
| Progress bar | `drawbox=x=0:y=1912:w=1080*(t/dur):h=8:color=#00E5FF@0.95:t=fill` |
| Watermark | `drawtext=text='@handle':fontcolor=white@0.85:x=w-tw-50:y=60` |
| Color grading | `eq=contrast=1.08:brightness=0.02:saturation=1.18` |
| Loudness normalization | `loudnorm=I=-14:LRA=7:tp=-1.5` |
| Voice clarifier | `highpass=f=80,lowpass=f=12000,afftdn=nr=10:nf=-30,equalizer=f=3000:width_type=o:width=1.5:g=2.5,acompressor=threshold=-18dB:ratio=3:attack=20:release=250` |
| Pitch/tempo shift | `rubberband=pitch=1.03:tempo=1.0:formant=preserved` |
| NVENC encode | `-c:v h264_nvenc -preset p2 -tune ll -rc vbr -cq 22` |
| CPU encode | `-c:v libx264 -preset veryfast -crf 21 -pix_fmt yuv420p` |

---

## Python API (Programmatic Usage)

You can also use ClipForge programmatically in Python:

```python
from core.pipeline import ClipForgePipeline
from core.config import DEFAULT_CONFIG

# Initialize pipeline with custom config
config = {**DEFAULT_CONFIG, "whisper_model": "base", "device": "auto"}
pipeline = ClipForgePipeline(config=config)

# Process a video
result = pipeline.process_video(
    video_path="storage/uploads/podcast.mp4",
    subtitle_style="hormozi",
    max_clips=5,
    min_clip_seconds=60.0,
    max_clip_seconds=90.0,
    layout_mode="speaker_focus",
    enable_tightcut=False,
    bgm_track="viral_energy",
    bgm_volume=0.12,
    enable_voice_clarifier=True,
)

# result contains: total_clips, clips[], virality_timeline, podcast_summary, etc.
print(f"Generated {result['total_clips']} clips")
for clip in result['clips']:
    print(f"  - {clip['title']}: {clip['output_file']}")
```

---

## Key Python Classes & Modules

| Module | Class | Purpose |
|--------|-------|---------|
| `core.pipeline` | `ClipForgePipeline` | End-to-end orchestration |
| `core.transcriber` | `AudioTranscriber` | Whisper transcription |
| `core.viral_detector` | `ViralDetector` | AI viral moment detection |
| `core.face_tracker` | `SmartFaceTracker` | YuNet face tracking + 9:16 reframe |
| `core.subtitles` | `SubtitleGenerator` | ASS karaoke subtitles |
| `core.renderer` | `VideoRenderer` | FFmpeg video rendering |
| `core.ai_engine` | `MultiModelAIEngine` | LLM model routing (Ollama + Gemini) |
| `core.ollama_manager` | `OllamaManager` | Ollama facade + social kits |
| `core.clip_brief_agent` | `ClipBriefAgent` | Clip explanation briefs |
| `core.docs_generator` | (functions) | .docx/.txt/.md documentation |
| `core.tight_cut` | `TightCutEngine` | Dead-air removal |
| `core.thumbnail_designer` | `TikTokThumbnailDesigner` | TikTok thumbnail generation |
| `core.bgm_manager` | `BGMManager` | Background music loops |
| `core.audio_enhancer` | `MediaEnhancer` | Voice clarifier + color grading |
| `core.history_manager` | `HistoryManager` | SQLite history database |
| `core.editor_project` | (functions) | Timeline editor schema validation |
| `core.gdrive_manager` | `GoogleDriveManager` | Google Drive sync |
| `core.cloud_providers` | `CloudProviderRegistry` | Cloud AI provider registry |
| `core.config` | (constants) | Paths, FFmpeg, default config |

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Ollama not connected | Install Ollama, run `ollama serve`, pull a model |
| No CUDA detected | Pipeline falls back to CPU `int8` automatically |
| FFmpeg not found | Install FFmpeg and add to PATH, or use imageio_ffmpeg |
| Clips too short/long | Adjust `min_clip_seconds` / `max_clip_seconds` in composer |
| Face tracking not working | Ensure `storage/models/face_detection_yunet.onnx` exists |
| AI captions low quality | Set processing mode to `maximum_quality`, ensure Ollama model is loaded |
| BGM not playing | BGM tracks auto-synthesize on first use; check `storage/assets/bgm/` |

---

## Port & Network

- Default port: **8000**
- CORS: Enabled for all origins (`*`)
- Static files: `/static/` → `web/static/`
- Media files: `/media/` → `storage/outputs/` + `storage/temp/` + `storage/uploads/`
- Brand assets: `/brand/` → `web/static/brand/`