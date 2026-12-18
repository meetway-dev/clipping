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
        {"type": "Curiosity", "hook": "HRV: the gaps between heartbeats"},
        {"type": "Question", "hook": "What do heartbeat gaps reveal?"},
        {"type": "Explainer", "hook": "Heart rate variability explained"},
        {"type": "Detail", "hook": "Your heartbeats are never even"},
        {"type": "Mechanism", "hook": "How HRV tracks beat timing"},
        {"type": "Duplicate", "hook": "HRV: the gaps between heartbeats"},
        {"type": "Too long", "hook": "This caption is intentionally written to be far longer than sixty four characters so that the validator rejects rambling multi sentence paragraphs that would cover half of the entire vertical video frame during playback and distract viewers"},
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
    assert all(3 <= len(item["hook"].split()) <= 10 for item in hooks)
    assert all(len(item["hook"]) <= 64 for item in hooks)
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
    assert hooks[0]["hook"] == "HRV Explained"
    assert all("99%" not in item["hook"] for item in hooks)
    assert all(2 <= len(item["hook"].split()) <= 10 for item in hooks)
    assert all(len(item["hook"]) <= 64 for item in hooks)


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
                    "hook": "Deep sleep clears brain waste",
                    "style": "explainer",
                    "score": 98,
                    "reason": "Immediately clarifies the sleep mechanism and hooks curiosity."
                },
                {
                    "type": "Curiosity",
                    "hook": "What deep sleep does to your brain",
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

    assert res["selected_title"] == "Deep sleep clears brain waste"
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
                {"type": "Curiosity", "hook": "Why morning glucose spikes", "style": "curiosity", "score": 97, "reason": "Explains the timing and mechanism."}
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
    assert res["selected_title"] == "Why morning glucose spikes"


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
                    "hook": "Zone 2 cardio rebuilds mitochondria",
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
    assert body["best_hook"] == "Zone 2 cardio rebuilds mitochondria"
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
                    "hook": "Zone 2 rebuilds mitochondria",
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
    assert 3 <= len(res["selected_title"].split()) <= 10
    assert len(res["selected_title"]) <= 64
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
                    {"type": "Rambling", "hook": "Zone 2 changes how you burn fat in ways that many endurance athletes completely misunderstand over long training blocks", "score": 98}
                ]
            })
        return json.dumps({
            "candidates": [
                {
                    "type": "Explainer",
                    "hook": "Why Zone 2 feels easy",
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
    assert "top-of-video TITLES" in prompts[1]
    assert result["selected_title"].startswith("Why Zone 2 feels easy")
    assert 3 <= len(result["selected_title"].split()) <= 10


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

    assert result["selected_title"] == "Deep sleep"
    assert 2 <= len(result["selected_title"].split()) <= 10
    assert len(result["selected_title"]) <= 64


def test_lengthy_top_caption_is_condensed_to_a_readable_title_on_video(tmp_path):
    from core.subtitles import SubtitleGenerator

    long_caption = (
        "Why Deep Sleep Clears Brain Waste: During slow-wave sleep, cerebrospinal fluid "
        "moves through the brain, helping clear metabolic waste and beta-amyloid proteins "
        "that build up while you are awake and may affect how the brain functions."
    )

    # The on-screen title is the lead clause, not the whole paragraph.
    condensed = SubtitleGenerator._condense_headline(long_caption)
    assert condensed == "Why Deep Sleep Clears Brain Waste"
    assert len(condensed.split()) <= 11 and len(condensed) <= 64

    # A caption with no natural clause break is trimmed at a word boundary.
    no_break = "a b c d e f g h i j k l m n o p q r s t u v w x y z"
    trimmed = SubtitleGenerator._condense_headline(no_break, max_words=8)
    assert len(trimmed.split()) == 8
    assert not trimmed.endswith(" ")

    # At 64 chars/line the 30-char title fits on one line without wrapping.
    formatted = SubtitleGenerator.format_multiline_headline("Why Deep Sleep Clears Brain Waste", max_chars_per_line=64)
    lines = formatted.split("\\N")
    assert len(lines) == 1
    assert lines[0] == "Why Deep Sleep Clears Brain Waste"

    # Longer text wraps into balanced lines within the width budget.
    wrapped = SubtitleGenerator.format_multiline_headline("Why Ultra-processed Food Ruins Sleep Quality", max_chars_per_line=22)
    wlines = wrapped.split("\\N")
    assert len(wlines) <= 3
    assert all(len(line) <= 22 for line in wlines)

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
        fields = header_style.split(",")
        # Placement lives in the style so callers can read it back; text is left-anchored.
        assert int(fields[19]) > 0, "TopicHeader must have a left margin for the card rail"
        assert int(fields[21]) > 0, "TopicHeader must carry a vertical margin"
        text_event = next(ln for ln in content.splitlines() if "TopicHeader,," in ln)
        assert "\\fs" in text_event and "\\b1" in text_event
        # The paragraph is condensed, so the trailing sentence is never burned in.
        assert "beta-amyloid" not in content
        assert "Why Deep Sleep" in content
        assert "Brain Waste" in content
        if style_name != "bold_impact":
            assert "TopicHeaderBg,," in content
            assert "TopicHeaderAccent,," in content
        else:
            assert "TopicHeaderBg,," not in content



def test_pipeline_renders_clips_concurrently_in_order_with_monotonic_progress(monkeypatch, tmp_path):
    import threading
    import time
    from pathlib import Path
    from core.pipeline import ClipForgePipeline
    from core.thumbnail_designer import TikTokThumbnailDesigner
    from core.ollama_manager import OllamaManager
    from core.viral_detector import ViralDetector
    import core.pipeline as pipeline_mod

    fake_video = tmp_path / "talk.mp4"
    fake_video.write_bytes(b"FAKE")
    monkeypatch.setattr(pipeline_mod, "OUTPUTS_DIR", tmp_path / "outputs")
    monkeypatch.setattr(pipeline_mod, "TEMP_DIR", tmp_path / "temp")
    (tmp_path / "outputs").mkdir()
    (tmp_path / "temp").mkdir()

    pipe = object.__new__(ClipForgePipeline)
    pipe.config = {"target_width": 1080, "target_height": 1920}

    class FakeTranscriber:
        def transcribe(self, *_args, **_kwargs):
            return {"duration": 400.0, "language": "en",
                    "segments": [{"start": 0.0, "end": 400.0, "text": "Talk about many topics."}],
                    "words": [{"word": "Talk", "start": 1.0, "end": 1.5}]}

    class FakeFaceTracker:
        def build_layout_filter(self, **_kwargs):
            return "scale=1080:1920", "fit_canvas"

    active, peak, lock = [0], [0], threading.Lock()

    class FakeRenderer:
        def render_clip(self, output_filename, **_kwargs):
            with lock:
                active[0] += 1
                peak[0] = max(peak[0], active[0])
            time.sleep(0.2)
            with lock:
                active[0] -= 1
            out = tmp_path / "outputs" / output_filename
            out.write_bytes(b"MP4")
            return out

        def generate_thumbnail(self, _src, dst, **_kwargs):
            Path(dst).write_bytes(b"JPG")

    class FakeBrief:
        def create_brief(self, **_kwargs):
            return {"summary": "s", "key_points": [], "source": "test"}

    pipe.transcriber = FakeTranscriber()
    pipe.face_tracker = FakeFaceTracker()
    pipe.renderer = FakeRenderer()
    pipe.clip_brief_agent = FakeBrief()
    pipe.viral_detector = ViralDetector()
    topics = ["Alpha Topic", "Beta Topic", "Gamma Topic", "Delta Topic"]
    monkeypatch.setattr(pipe.viral_detector, "find_viral_clips", lambda **_kw: [
        {"start": i * 60.0, "end": i * 60.0 + 40.0, "duration": 40.0, "title": t, "hook": t,
         "virality_score": 90, "full_transcript": t, "part_info": "", "series_id": ""}
        for i, t in enumerate(topics)
    ])
    ollama = OllamaManager.get_instance()
    monkeypatch.setattr(ollama, "summarize_podcast", lambda *_a, **_k: {"main_topic": "Talk"})
    monkeypatch.setattr(ollama, "select_best_humanized_top_title",
                        lambda **kw: {"selected_title": kw["topic_title"], "score": 96, "candidates": [], "source": "test"})
    monkeypatch.setattr(ollama, "generate_social_distribution_kit", lambda **_kw: {})
    monkeypatch.setattr(TikTokThumbnailDesigner, "generate_ai_copy_variations", classmethod(lambda cls, **_kw: {"curiosity": {}}))
    monkeypatch.setattr(TikTokThumbnailDesigner, "create_tiktok_thumbnail",
                        classmethod(lambda cls, output_jpg_path, **_kw: Path(output_jpg_path).write_bytes(b"JPG")))

    percents = []
    result = pipe.process_video(str(fake_video), max_clips=4, progress_cb=lambda msg, pct: percents.append(pct))

    assert [c["title"] for c in result["clips"]] == topics
    assert peak[0] > 1
    assert percents == sorted(percents)


def test_pipeline_skips_a_failing_clip_and_keeps_the_rest(monkeypatch, tmp_path):
    import threading
    import time
    from pathlib import Path
    from core.pipeline import ClipForgePipeline
    from core.thumbnail_designer import TikTokThumbnailDesigner
    from core.ollama_manager import OllamaManager
    from core.viral_detector import ViralDetector
    import core.pipeline as pipeline_mod

    active, peak, lock = [0], [0], threading.Lock()
    fake_video = tmp_path / "talk.mp4"
    fake_video.write_bytes(b"FAKE")
    monkeypatch.setattr(pipeline_mod, "OUTPUTS_DIR", tmp_path / "outputs")
    monkeypatch.setattr(pipeline_mod, "TEMP_DIR", tmp_path / "temp")
    (tmp_path / "outputs").mkdir()
    (tmp_path / "temp").mkdir()

    pipe = object.__new__(ClipForgePipeline)
    pipe.config = {"target_width": 1080, "target_height": 1920}

    class FakeTranscriber:
        def transcribe(self, *_args, **_kwargs):
            return {"duration": 400.0, "language": "en",
                    "segments": [{"start": 0.0, "end": 400.0, "text": "Talk about many topics."}],
                    "words": [{"word": "Talk", "start": 1.0, "end": 1.5}]}

    calls = [0]

    class FakeFaceTracker:
        def build_layout_filter(self, **_kwargs):
            with lock:
                calls[0] += 1
                if calls[0] == 1:
                    raise TypeError("slice indices must be integers")
            return "scale=1080:1920", "fit_canvas"


    class FakeRenderer:
        def render_clip(self, output_filename, **_kwargs):
            with lock:
                active[0] += 1
                peak[0] = max(peak[0], active[0])
            time.sleep(0.2)
            with lock:
                active[0] -= 1
            out = tmp_path / "outputs" / output_filename
            out.write_bytes(b"MP4")
            return out

        def generate_thumbnail(self, _src, dst, **_kwargs):
            Path(dst).write_bytes(b"JPG")

    class FakeBrief:
        def create_brief(self, **_kwargs):
            return {"summary": "s", "key_points": [], "source": "test"}

    pipe.transcriber = FakeTranscriber()
    pipe.face_tracker = FakeFaceTracker()
    pipe.renderer = FakeRenderer()
    pipe.clip_brief_agent = FakeBrief()
    pipe.viral_detector = ViralDetector()
    topics = ["Alpha Topic", "Beta Topic", "Gamma Topic", "Delta Topic"]
    monkeypatch.setattr(pipe.viral_detector, "find_viral_clips", lambda **_kw: [
        {"start": i * 60.0, "end": i * 60.0 + 40.0, "duration": 40.0, "title": t, "hook": t,
         "virality_score": 90, "full_transcript": t, "part_info": "", "series_id": ""}
        for i, t in enumerate(topics)
    ])
    ollama = OllamaManager.get_instance()
    monkeypatch.setattr(ollama, "summarize_podcast", lambda *_a, **_k: {"main_topic": "Talk"})
    monkeypatch.setattr(ollama, "select_best_humanized_top_title",
                        lambda **kw: {"selected_title": kw["topic_title"], "score": 96, "candidates": [], "source": "test"})
    monkeypatch.setattr(ollama, "generate_social_distribution_kit", lambda **_kw: {})
    monkeypatch.setattr(TikTokThumbnailDesigner, "generate_ai_copy_variations", classmethod(lambda cls, **_kw: {"curiosity": {}}))
    monkeypatch.setattr(TikTokThumbnailDesigner, "create_tiktok_thumbnail",
                        classmethod(lambda cls, output_jpg_path, **_kw: Path(output_jpg_path).write_bytes(b"JPG")))

    percents = []
    result = pipe.process_video(str(fake_video), max_clips=4, progress_cb=lambda msg, pct: percents.append(pct))

    assert len(result["clips"]) == 3
    assert set(c["title"] for c in result["clips"]) < set(topics)
