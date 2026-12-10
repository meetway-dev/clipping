from core.clip_hints import hint_requests, merge_scan_clips, parse_clip_hints

RANGES = """Here are 15 high-impact segments:

1. Autoimmune overlap: The link between RA and Hashimoto's ([0:15:12](https://www.youtube.com/watch?t=912s)-[0:15:48](https://www.youtube.com/watch?t=948s)).
12. GLP-1s for OA: Beyond weight loss ([1:15:07](https://www.youtube.com/watch?t=4507s)-[1:15:17](https://www.youtube.com/watch?t=4517s)).
"""

CHAPTERS = """* Who gets osteoarthritis and rheumatoid arthritis: prevalence [A: 2:30, V: 0:11];
* Metformin as a potential treatment [A: 1:23:00, V: 1:31:47];
Who gets osteoarthritis and rheumatoid arthritis: prevalence [A: 2:30, V: 0:11];
⇒ The prevalence of osteoarthritis is about 1 in 7
"""


def test_parses_ranges_from_markdown_links():
    hints = parse_clip_hints(RANGES)
    assert [(h["start"], h["end"]) for h in hints] == [(912.0, 948.0), (4507.0, 4517.0)]
    assert hints[0]["title"].startswith("Autoimmune overlap")


def test_chapters_use_video_time_and_dedupe():
    hints = parse_clip_hints(CHAPTERS)
    assert [(h["start"], h["end"]) for h in hints] == [(11.0, None), (5507.0, None)]
    assert "Metformin" in hints[1]["title"]
    assert "A:" not in hints[0]["title"] and "[" not in hints[0]["title"]


def test_short_ranges_grow_to_a_full_thought():
    reqs = hint_requests(parse_clip_hints(RANGES), 7200, 25, 65)
    glp = reqs[1]
    assert glp["end"] - glp["start"] == 25
    chapter = hint_requests([{"start": 0.0, "end": None, "title": "a"}, {"start": 30.0, "end": None, "title": "b"}], 600, 25, 65)
    assert chapter[0]["end"] == 30.0


def test_merge_boosts_overlap_and_ranks_heuristic_last():
    notes = [{"start": 10, "end": 40, "virality_score": 90, "origin": "notes_range"}]
    ai = [
        {"start": 12, "end": 42, "virality_score": 93, "hook": "AI hook"},
        {"start": 100, "end": 130, "virality_score": 99, "origin": "auto"},
        {"start": 200, "end": 230, "virality_score": 80},
    ]
    merged = merge_scan_clips(notes, ai)
    assert [c["origin"] for c in merged] == ["both", "ai", "auto"]
    assert merged[0]["virality_score"] == 96 and merged[0]["hook"] == "AI hook"
