from core.clip_hints import hint_requests, merge_scan_clips, parse_clip_hints, parse_clip_notes, snap_hints_to_cues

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


SECTIONS = [
    "Arthritis facts and diagnosis",
    "Medical breakthroughs and rheumatoid arthritis treatments",
    "Osteoarthritis, cartilage and the real source of pain",
    "Hand arthritis and emerging treatments",
]
KNOWN = {
    1: (51, 101, "Question", "What fraction of the adult US population suffers from some arthritis?", "How Common Is Arthritis After Age 65?"),
    2: (123, 185, "Question", "Is rheumatoid arthritis more common in women than men?", "Why Are Women More Likely to Get Rheumatoid Arthritis?"),
    8: (836, 895, "Opening", "There are other fairly common forms of inflammatory arthritis...", "Could Your Joint Pain Be a Different Autoimmune Disease?"),
    21: (2508, 2612, "Opening", "Most people, I think, assume that osteoarthritis is a wear and tear disease...", "Osteoarthritis Is NOT Simply a Wear-and-Tear Disease."),
    35: (4964, 5118, "Question", "Tell me what you know about the role of GLP-1 agonists and osteoarthritis.", "Can Weight-Loss Medications Dramatically Reduce Knee Pain?"),
}


def _stamp(s):
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def _row(n):
    return KNOWN.get(n) or (n * 140, n * 140 + 70, "Opening" if n % 2 else "Question", f"Cue words for row {n}...", f"Hook Title Number {n}")


def _sample():
    out = ["Revised 35 clips — proper opening points",
           "Important: The hook titles below are suggested on-screen TikTok headlines, not words to insert into the original audio.", ""]
    for sec, rows in zip(SECTIONS, (range(1, 9), range(9, 21), range(21, 31), range(31, 36))):
        out += [f"{SECTIONS.index(sec) + 1}. {sec}", "This section is strong for TikTok.", "", "#", "", "Exact start", "", "Exact end", "",
                "Opening point and TikTok hook", ""]
        for n in rows:
            start, end, kind, cue, title = _row(n)
            out += [str(n), "", _stamp(start), "", _stamp(end), "", f'{kind}: "{cue}" — {title}', ""]
    return "\n".join(out)


def test_table_paste_reads_35_rows_with_sections_cues_and_titles():
    notes = parse_clip_notes(_sample())
    hints = notes["hints"]
    assert len(hints) == 35 and notes["warnings"] == []
    assert notes["sections"] == SECTIONS
    assert [h["row"] for h in hints] == list(range(1, 36))
    for h in hints:
        start, end, _, cue, title = _row(h["row"])
        assert (h["start"], h["end"], h["cue"], h["title"]) == (start, end, cue.strip(" .…"), title.rstrip("."))
    assert hints[7]["section"] == SECTIONS[0] and hints[20]["section"] == SECTIONS[2] and hints[34]["section"] == SECTIONS[3]


def test_single_line_variants():
    cases = {
        "00:51 - 01:41 Title here": (51, 101, "Title here"),
        '1. 0:51–1:41 Question: "Is it common?" — Big Title': (51, 101, "Big Title"),
        "[00:00:51 → 00:01:41] Arrow form": (51, 101, "Arrow form"),
        "0:51 to 1:41.250 Words form": (51, 101.25, "Words form"),
        "1:00:51 — 1:01:41 Hour form": (3651, 3701, "Hour form"),
    }
    for text, (start, end, title) in cases.items():
        h = parse_clip_hints(text)[0]
        assert (h["start"], h["end"], h["title"]) == (start, end, title), text


def test_youtube_chapters_start_only():
    hints = parse_clip_hints("0:00 Intro\n2:15 Part two\n1:02:03 Late")
    assert [(h["start"], h["end"]) for h in hints] == [(0, None), (135, None), (3723, None)]
    reqs = hint_requests(hints, 3800, 25, 65)
    assert reqs[0]["end"] <= 135 and reqs[-1]["end"] <= 3800


def test_bad_lines_warn_instead_of_vanishing():
    notes = parse_clip_notes("5:00 to 4:00 backwards\nClip at 1:2 typo\n0:10-0:40 ok\n0:10-0:40 again\n7\n")
    assert [(h["start"], h["end"]) for h in notes["hints"]] == [(10, 40)]
    assert len(notes["warnings"]) == 4


def test_explicit_ranges_keep_their_end_and_notes_fields():
    hint = parse_clip_hints(_sample())[34]
    req = hint_requests([hint], 7200, 25, 65)[0]
    assert (req["start"], req["end"]) == (4964, 5118)
    assert req["top_caption"] == "Can Weight-Loss Medications Dramatically Reduce Knee Pain?"
    assert req["series_id"] == SECTIONS[3] and req["row"] == 35 and req["cue"].startswith("Tell me")
    assert hint_requests([hint], 5000, 25, 65)[0]["end"] == 5000


def test_cue_snaps_start_to_spoken_words():
    words = [{"start": 45.0 + i * 0.4, "word": w} for i, w in enumerate("so anyway what fraction of the adult us population suffers".split())]
    hints = [{"start": 51.0, "end": 101.0, "title": "t", "cue": "What fraction of the adult US population suffers from some arthritis?"}]
    snapped = snap_hints_to_cues(hints, [{"start": 45.0, "end": 50.0, "text": "", "words": words}])
    assert snapped[0]["start"] == 45.8
    far = snap_hints_to_cues([{**hints[0], "start": 500.0, "end": 560.0}], [{"start": 45.0, "words": words}])
    assert far[0]["start"] == 500.0
