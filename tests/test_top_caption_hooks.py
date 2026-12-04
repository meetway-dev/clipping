import json
import threading

from core.ollama_manager import OllamaManager


def build_manager():
    manager = object.__new__(OllamaManager)
    manager._request_state = threading.local()
    return manager


def test_generated_top_caption_hooks_are_specific_and_validated(monkeypatch):
    manager = build_manager()
    captured = {}
    response_hooks = [
        {"type": "Curiosity", "hook": "Why every millisecond between heartbeats reveals how your nervous system handles stress"},
        {"type": "Question", "hook": "What happens in the tiny gaps between each heartbeat, and why can that timing matter?"},
        {"type": "Explainer", "hook": "Heart rate variability measures millisecond timing changes between beats, adding context beyond your average BPM"},
        {"type": "Detail", "hook": "Your heartbeats are never perfectly evenly spaced, and those small timing differences reveal another part of the story"},
        {"type": "Mechanism", "hook": "How HRV tracks beat-to-beat timing shifts in milliseconds that a single heart-rate number cannot show"},
        {"type": "Duplicate", "hook": "Why every millisecond between heartbeats reveals how your nervous system handles stress"},
        {"type": "Too long", "hook": "This caption is intentionally written to be far longer than two hundred and twenty characters so that the validator rejects rambling multi sentence paragraphs that would cover half of the entire vertical video frame during playback and distract viewers"},
    ]

    def fake_generate(**kwargs):
        captured.update(kwargs)
        return json.dumps(response_hooks)

    monkeypatch.setattr(manager, "generate", fake_generate)

    hooks = manager.generate_viral_hooks(
        "Heart rate variability measures the time between heartbeats in milliseconds.",
        "HRV Explained",
    )

    assert len(hooks) == 5
    assert len({item["hook"].casefold() for item in hooks}) == 5
    assert all(12 <= len(item["hook"].split()) <= 26 for item in hooks)
    assert all(len(item["hook"]) <= 220 for item in hooks)
    assert "Do not invent statistics" in captured["prompt"]
    assert "HRV Explained" in captured["prompt"]


def test_offline_top_caption_hook_uses_the_clip_transcript_without_fake_claims(monkeypatch):
    manager = build_manager()
    monkeypatch.setattr(manager, "generate", lambda **_kwargs: None)

    hooks = manager.generate_viral_hooks(
        "Heart rate variability asks how much variation exists between heartbeats.",
        "HRV Explained",
    )

    assert len(hooks) == 1
    assert "HRV Explained" in hooks[0]["hook"]
    assert "variation exists between heartbeats" in hooks[0]["hook"]
    assert all("99%" not in item["hook"] for item in hooks)
    assert all(len(item["hook"]) <= 210 for item in hooks)


def test_select_best_humanized_top_title_uses_full_video_context_and_95_plus(monkeypatch):
    manager = build_manager()
    captured = {}

    def fake_generate(**kwargs):
        captured.update(kwargs)
        manager._request_state.last_generation = {"source": "gemini", "model": "gemini-4-hydrogen"}
        return json.dumps({
            "topic_label": "Sleep and Memory",
            "best_index": 0,
            "candidates": [
                {
                    "type": "Explainer",
                    "hook": "Why deep sleep clears brain waste: slow-wave activity moves cerebrospinal fluid through the brain overnight",
                    "style": "explainer",
                    "score": 98,
                    "reason": "Immediately clarifies the sleep mechanism and hooks curiosity."
                },
                {
                    "type": "Curiosity",
                    "hook": "What happens during deep sleep: cerebrospinal fluid helps move metabolic waste out of the brain",
                    "style": "curiosity",
                    "score": 96,
                    "reason": "Clear, natural human phrasing."
                },
                {
                    "type": "Weak Draft",
                    "hook": "A quick look at sleep cycles tonight",
                    "style": "detail",
                    "score": 82,
                    "reason": "Too vague."
                },
            ],
        })

    monkeypatch.setattr(manager, "generate", fake_generate)

    res = manager.select_best_humanized_top_title(
        clip_transcript="During slow-wave sleep, cerebrospinal fluid washes metabolic waste out of your brain.",
        topic_title="Deep Sleep",
        hook="So during slow-wave sleep something wild happens.",
        video_context="Main topic: How Sleep Rebuilds Your Brain and Memory | Overview: Neuroscientist explains sleep architecture.",
        min_score=95,
    )

    assert res["selected_title"] == "Why deep sleep clears brain waste: slow-wave activity moves cerebrospinal fluid through the brain overnight"
    assert res["score"] == 98
    assert res["topic_label"] == "Sleep and Memory"
    assert res["source"] == "gemini"
    assert all(item["score"] >= 95 for item in res["candidates"])
    assert "How Sleep Rebuilds Your Brain and Memory" in captured["prompt"]
    assert captured["json_mode"] is True


def test_select_best_humanized_top_title_refines_when_scores_below_95(monkeypatch):
    manager = build_manager()
    calls = []

    def fake_generate(**kwargs):
        calls.append(kwargs)
        manager._request_state.last_generation = {"source": "gemini", "model": "gemini-4-hydrogen"}
        if len(calls) == 1:
            return json.dumps({
                "topic_label": "Insulin Resistance",
                "candidates": [
                    {"type": "Draft", "hook": "A talk about morning blood sugar", "style": "explainer", "score": 84}
                ],
            })
        return json.dumps({
            "topic_label": "Insulin Resistance",
            "candidates": [
                {"type": "Curiosity", "hook": "Why morning glucose can rise before breakfast: cortisol signals the liver to release stored glucose", "style": "curiosity", "score": 97, "reason": "Explains the timing and mechanism."}
            ],
        })

    monkeypatch.setattr(manager, "generate", fake_generate)

    res = manager.select_best_humanized_top_title(
        clip_transcript="Cortisol triggers liver glucose release right before waking up.",
        topic_title="Morning Glucose",
        video_context="Main topic: Metabolic Health & Continuous Glucose Monitors",
        min_score=95,
    )

    assert len(calls) == 2
    assert res["score"] == 97
    assert res["selected_title"] == "Why morning glucose can rise before breakfast: cortisol signals the liver to release stored glucose"


def test_summarize_podcast_preserves_gemini_source_and_samples_full_transcript(monkeypatch):
    manager = build_manager()
    captured = {}

    def fake_generate(**kwargs):
        captured.update(kwargs)
        manager._request_state.last_generation = {"source": "gemini", "model": "gemini-4-hydrogen"}
        return json.dumps({
            "main_topic": "How Sleep and Sunlight Control Energy",
            "overview": "Explains circadian rhythms, sleep architecture, and morning light.",
            "key_takeaways": ["Get morning light", "Protect deep sleep", "Keep consistent wake times"],
            "chapters": [{"title": "Morning Light", "start_pct": 0.1, "summary": "Light cues", "energy": 95}],
            "notable_quotes": ["Light sets the clock."]
        })

    monkeypatch.setattr(manager, "generate", fake_generate)

    long_transcript = ("Start section about morning light. " * 350) + ("Middle section about cortisol. " * 350) + ("Ending section about melatonin and sleep. " * 350)
    summary = manager.summarize_podcast(long_transcript, duration=3600.0)

    assert summary["source"] == "gemini"
    assert summary["model"] == "gemini-4-hydrogen"
    assert summary["main_topic"] == "How Sleep and Sunlight Control Energy"
    assert "[ENDING]" in captured["prompt"]
    assert captured["json_mode"] is True


def test_balanced_multiline_headline_avoids_single_word_orphan():
    from core.subtitles import SubtitleGenerator

    formatted = SubtitleGenerator.format_multiline_headline(
        "WHY HEART RATE VARIABILITY MATTERS",
        max_chars_per_line=28,
    )
    lines = formatted.split("\\N")
    assert len(lines) == 2
    assert len(lines[0]) <= 28 and len(lines[1]) <= 28
    assert len(lines[1].split()) >= 2


def test_generate_hooks_endpoint_uses_project_video_context(monkeypatch):
    from fastapi.testclient import TestClient
    import app as app_module
    from core.history_manager import HistoryManager
    from core.ollama_manager import OllamaManager

    monkeypatch.setattr(
        HistoryManager,
        "get_project_by_id",
        staticmethod(lambda _pid: {
            "id": "proj_1",
            "title": "Metabolic Health Podcast",
            "podcast_summary": {
                "main_topic": "How Insulin Sensitivity Shapes Longevity",
                "overview": "Deep dive into Zone 2 cardio, sleep, and glucose control.",
                "key_takeaways": ["Zone 2 improves mitochondria"],
            },
        }),
    )

    manager = OllamaManager.get_instance()
    captured = {}

    def fake_generate(**kwargs):
        captured.update(kwargs)
        manager._request_state.last_generation = {"source": "gemini", "model": "gemini-4-hydrogen"}
        return json.dumps({
            "topic_label": "Zone 2 Cardio",
            "candidates": [
                {
                    "type": "Explainer",
                    "hook": "How Zone 2 cardio can rebuild mitochondria: conversational pacing helps muscles rely more on fat for energy",
                    "style": "explainer",
                    "score": 97,
                    "reason": "Clear topic and high engagement."
                }
            ],
        })

    monkeypatch.setattr(manager, "generate", fake_generate)

    client = TestClient(app_module.app)
    resp = client.post("/api/ai/generate-hooks", json={
        "project_id": "proj_1",
        "topic": "Zone 2 Cardio",
        "transcript": "Zone 2 training improves mitochondrial efficiency and fat oxidation.",
    })
    assert resp.status_code == 200
    body = resp.json()
    assert body["best_hook"] == "How Zone 2 cardio can rebuild mitochondria: conversational pacing helps muscles rely more on fat for energy"
    assert body["best_score"] == 97
    assert body["source"] == "gemini"
    assert "How Insulin Sensitivity Shapes Longevity" in captured["prompt"]


def test_pipeline_uses_full_video_context_and_sets_95_plus_top_title_on_video(monkeypatch, tmp_path):
    from pathlib import Path
    from core.pipeline import ClipForgePipeline
    from core.subtitles import SubtitleGenerator
    from core.thumbnail_designer import TikTokThumbnailDesigner
    from core.ollama_manager import OllamaManager
    import core.pipeline as pipeline_mod

    fake_video = tmp_path / "sleep_podcast.mp4"
    fake_video.write_bytes(b"FAKE")

    monkeypatch.setattr(pipeline_mod, "OUTPUTS_DIR", tmp_path / "outputs")
    monkeypatch.setattr(pipeline_mod, "TEMP_DIR", tmp_path / "temp")
    (tmp_path / "outputs").mkdir()
    (tmp_path / "temp").mkdir()

    pipe = object.__new__(ClipForgePipeline)
    pipe.config = {"whisper_model": "base", "device": "cpu", "smooth_factor": 0.2, "target_width": 1080, "target_height": 1920}

    class FakeTranscriber:
        def transcribe(self, *_args, **_kwargs):
            return {
                "duration": 120.0,
                "language": "en",
                "segments": [
                    {"start": 0.0, "end": 40.0, "text": "Deep sleep washes metabolic waste from the brain using cerebrospinal fluid."},
                    {"start": 40.0, "end": 80.0, "text": "Morning sunlight sets your circadian clock for better deep sleep later."},
                ],
                "words": [
                    {"word": "Deep", "start": 0.0, "end": 0.5},
                    {"word": "sleep", "start": 0.5, "end": 1.0},
                    {"word": "clears", "start": 1.0, "end": 1.5},
                    {"word": "waste.", "start": 1.5, "end": 2.0},
                ],
            }

    class FakeFaceTracker:
        def build_layout_filter(self, **_kwargs):
            return "scale=1080:1920", "fit_canvas"

    class FakeRenderer:
        def render_clip(self, output_filename, **_kwargs):
            out = (tmp_path / "outputs" / output_filename)
            out.write_bytes(b"MP4")
            return out

        def generate_thumbnail(self, _src, dst, **_kwargs):
            Path(dst).write_bytes(b"JPG")

    pipe.transcriber = FakeTranscriber()
    pipe.face_tracker = FakeFaceTracker()
    pipe.renderer = FakeRenderer()

    class FakeClipBriefAgent:
        def create_brief(self, **_kwargs):
            return {
                "summary": "Deep sleep is discussed as part of brain health.",
                "key_points": ["Deep sleep is the clip's central topic."],
                "source": "test",
                "model": None,
                "warning": None,
            }

    pipe.clip_brief_agent = FakeClipBriefAgent()

    from core.viral_detector import ViralDetector
    pipe.viral_detector = ViralDetector()
    monkeypatch.setattr(
        pipe.viral_detector,
        "find_viral_clips",
        lambda **_kwargs: [{
            "start": 0.0,
            "end": 40.0,
            "duration": 40.0,
            "title": "SO DEEP SLEEP SOMETHING WILD",
            "hook": "Deep sleep washes metabolic waste from the brain.",
            "virality_score": 94,
            "full_transcript": "Deep sleep washes metabolic waste from the brain using cerebrospinal fluid.",
            "part_info": "",
            "series_id": "",
        }],
    )

    ollama = OllamaManager.get_instance()
    monkeypatch.setattr(
        ollama,
        "summarize_podcast",
        lambda *_args, **_kwargs: {
            "source": "gemini",
            "model": "gemini-4-hydrogen",
            "main_topic": "How Sleep Protects Your Brain",
            "overview": "Neuroscientist explains deep sleep brain cleansing and sunlight timing.",
            "key_takeaways": ["Deep sleep clears waste", "Morning sunlight aligns circadian rhythm"],
            "chapters": [],
            "notable_quotes": [],
        },
    )
    captured_top_call = {}

    def fake_select_top(**kwargs):
        captured_top_call.update(kwargs)
        return {
            "selected_title": "Why deep sleep washes waste from your brain",
            "score": 98,
            "topic_label": "Deep Sleep Brain Detox",
            "candidates": [
                {"type": "Explainer", "hook": "Why deep sleep washes waste from your brain", "style": "explainer", "score": 98}
            ],
            "source": "gemini",
            "model": "gemini-4-hydrogen",
            "reason": "Clear topic and engaging human phrasing.",
        }

    monkeypatch.setattr(ollama, "select_best_humanized_top_title", fake_select_top)
    monkeypatch.setattr(
        ollama,
        "generate_social_distribution_kit",
        lambda **_kwargs: {
            "source": "gemini",
            "model": "gemini-4-hydrogen",
            "topic_keyword": "Deep Sleep",
            "titles": [{"type": "Explainer", "text": "Why deep sleep washes waste from your brain"}],
            "description": "How slow-wave sleep clears metabolic waste.",
            "tiktok": {"caption": "Deep sleep detox", "hashtags": ["#sleep", "#brainhealth"], "pinned_comment": "How many hours do you sleep?"},
            "instagram": {"caption": "Deep sleep matters", "hashtags": ["#reels", "#neuroscience"]},
            "youtube_shorts": {"title": "Deep Sleep Brain Wash #Shorts"},
        },
    )

    captured_ass = {}
    orig_create_ass = SubtitleGenerator.create_ass_file

    def spy_create_ass(*args, **kwargs):
        captured_ass["topic_headline"] = kwargs.get("topic_headline")
        return orig_create_ass(*args, **kwargs)

    monkeypatch.setattr(SubtitleGenerator, "create_ass_file", spy_create_ass)
    monkeypatch.setattr(TikTokThumbnailDesigner, "generate_ai_copy_variations", classmethod(lambda cls, **_kw: {"curiosity": {}}))
    monkeypatch.setattr(
        TikTokThumbnailDesigner,
        "create_tiktok_thumbnail",
        classmethod(lambda cls, output_jpg_path, **_kw: Path(output_jpg_path).write_bytes(b"JPG") or Path(output_jpg_path)),
    )

    result = pipe.process_video(str(fake_video), max_clips=1)
    clip = result["clips"][0]

    assert "How Sleep Protects Your Brain" in captured_top_call["video_context"]
    assert captured_ass["topic_headline"] == "Why deep sleep washes waste from your brain"
    assert clip["top_caption"] == "Why deep sleep washes waste from your brain"
    assert clip["title"] == "Why deep sleep washes waste from your brain"
    assert clip["title_score"] == 98
    assert clip["clip_brief"]["source"] == "test"
    assert clip["social_kit"]["clip_brief"]["summary"] == "Deep sleep is discussed as part of brain health."
    assert clip["social_kit"]["top_caption"] == "Why deep sleep washes waste from your brain"
    assert clip["social_kit"]["top_caption_score"] == 98


def test_select_best_humanized_top_title_reads_full_detailed_transcript_and_returns_explanatory_caption(monkeypatch):
    manager = build_manager()
    captured = {}

    def fake_generate(**kwargs):
        captured.update(kwargs)
        manager._request_state.last_generation = {"source": "gemini", "model": "gemini-4-hydrogen"}
        return json.dumps({
            "topic_label": "Mitochondrial Adaptation",
            "transcript_details_found": [
                "Zone 2 keeps lactate under 2 mmol/L",
                "45 minutes at conversational pace stimulates mitochondrial biogenesis",
                "Fat oxidation peaks before switching to glycolytic fibers",
            ],
            "analysis_summary": "Explains how conversational Zone 2 pace stimulates mitochondrial density without excess lactate.",
            "best_index": 0,
            "candidates": [
                {
                    "type": "Explainer",
                    "hook": "How Zone 2 Cardio Rebuilds Mitochondria: Holding a conversational pace under 2 mmol lactate trains cells to burn fat efficiently",
                    "style": "explainer",
                    "score": 98,
                    "reason": "Captures the exact mechanism and minor lactate detail from the transcript.",
                }
            ],
        })

    monkeypatch.setattr(manager, "generate", fake_generate)

    detailed_transcript = (
        ("Opening context on endurance training and metabolic health. " * 140)
        + "The minor detail most athletes miss is keeping blood lactate below 2.0 mmol per liter for 45 minutes so slow-twitch fibers expand mitochondrial density."
    )
    res = manager.select_best_humanized_top_title(
        clip_transcript=detailed_transcript,
        topic_title="Zone 2 Training",
        video_context="Longevity Podcast Episode on Metabolic Health",
        min_score=95,
    )

    assert "2.0 mmol per liter" in captured["prompt"]
    assert len(res["selected_title"].split()) > 12
    assert len(res["key_details"]) == 3
    assert "mitochondrial biogenesis" in res["key_details"][1]
    assert "Zone 2" in res["analysis_summary"]


def test_select_best_caption_reads_clip_end_and_refines_short_ai_draft(monkeypatch):
    manager = build_manager()
    prompts = []
    ending_detail = "At the end, the speaker explains that lactate stays below two millimoles during conversational Zone 2 training."
    transcript = ("The speaker compares endurance training and mitochondrial adaptation in detail. " * 420) + ending_detail

    def fake_generate(**kwargs):
        prompts.append(kwargs["prompt"])
        manager._request_state.last_generation = {"source": "gemini", "model": "gemini-4-hydrogen"}
        if len(prompts) == 1:
            return json.dumps({
                "candidates": [
                    {"type": "Short", "hook": "Zone 2 changes how you burn fat", "score": 98}
                ]
            })
        return json.dumps({
            "candidates": [
                {
                    "type": "Explainer",
                    "hook": "Why Zone 2 feels conversational: this pace keeps lactate low while training muscles to use fat efficiently",
                    "score": 98,
                }
            ]
        })

    monkeypatch.setattr(manager, "generate", fake_generate)

    result = manager.select_best_humanized_top_title(
        clip_transcript=transcript,
        topic_title="Zone 2 training",
    )

    assert ending_detail in prompts[0]
    assert "complete transcript" in prompts[1]
    assert result["selected_title"].startswith("Why Zone 2 feels conversational")
    assert len(result["selected_title"].split()) >= 12


def test_offline_caption_uses_explanation_from_clip_transcript(monkeypatch):
    manager = build_manager()
    transcript = (
        "During slow-wave sleep, cerebrospinal fluid moves through the brain. "
        "This process helps clear metabolic waste that builds up while people are awake."
    )
    monkeypatch.setattr(manager, "generate", lambda **_kwargs: None)

    result = manager.select_best_humanized_top_title(
        clip_transcript=transcript,
        topic_title="Deep sleep",
    )

    assert "cerebrospinal fluid" in result["selected_title"]
    assert "clear metabolic waste" in result["selected_title"]
    assert len(result["selected_title"].split()) >= 12


def test_lengthy_top_caption_never_truncates_and_overlaps_video_with_card_styles(tmp_path):
    from core.subtitles import SubtitleGenerator

    long_caption = (
        "Why Deep Sleep Clears Brain Waste: During slow-wave sleep, cerebrospinal fluid "
        "moves through the brain, helping clear metabolic waste and beta-amyloid proteins "
        "that build up while you are awake and may affect how the brain functions."
    )
    formatted = SubtitleGenerator.format_multiline_headline(long_caption, max_chars_per_line=34)
    lines = formatted.split("\\N")
    assert 4 <= len(lines) <= 8
    assert all(len(line) <= 34 for line in lines)
    assert "functions." in lines[-1]

    for style_name in ("editorial_glass", "neon_cinema", "clean_light", "bold_impact"):
        ass_path = tmp_path / f"overlap_{style_name}.ass"
        SubtitleGenerator.create_ass_file(
            words=[{"word": "Deep", "start": 0.0, "end": 0.6}],
            output_path=ass_path,
            style_key="hormozi",
            topic_headline=long_caption,
            top_padding=10.0,
            bottom_padding=15.0,
            top_caption_style=style_name,
        )
        content = ass_path.read_text(encoding="utf-8")
        header_style = next(ln for ln in content.splitlines() if ln.startswith("Style: TopicHeader,"))
        margin_v = int(header_style.split(",")[21])
        # With only 10% (192px) padding and a 4+ line card, it anchors cleanly at 104px and overlaps onto the video
        assert margin_v == 104
        assert "functions." in content
        assert r"\fad(250,0)" not in next(ln for ln in content.splitlines() if "TopicHeader,," in ln)
        if style_name != "bold_impact":
            assert "TopicHeaderBg,," in content
            assert "TopicHeaderAccent,," in content
        else:
            assert "TopicHeaderBg,," not in content

