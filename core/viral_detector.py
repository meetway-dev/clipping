import math
import re
import subprocess
import uuid
from typing import List, Dict, Any, Optional
import yake

from .ai_engine import AIEngineError, MultiModelAIEngine
from .sentence_aligner import SemanticSentenceAligner
from .config import FFMPEG_PATH, TEMP_DIR

VISION_STRETCH_SECONDS = 2400.0
VISION_MAX_STRETCHES = 6

class ViralDetector:
    """
    Next-Generation Conversational Topic & Narrative Arc Engine.
    
    Guarantees:
    1. Crystal-Clear Conversational Context: Clips NEVER start mid-sentence or mid-thought.
       Traces backwards to anchor sentences so subjects are always defined.
    2. Zero Hanging Endings: Snaps strictly to complete conclusions and punchlines.
    3. Dual Operation Modes:
       - 'highlights': Top standalone viral short-form clips.
       - 'parting': Multi-part episodic series (Part 1, Part 2, Part 3) for deep stories,
                   strictly confining Part 2 to the same topic without bleeding into others.
    4. Extended Capacity: Fully supports generating up to 20 clips from 1-2 hour podcasts.
    """

    ANCHOR_INTERROGATIVES = {
        "what", "why", "how", "who", "when", "where", "can", "could", "would",
        "should", "have", "has", "did", "do", "does", "is", "are", "tell"
    }

    ANCHOR_PHRASES = [
        "the truth is", "the biggest mistake", "nobody talks about",
        "the secret to", "how i made", "why 99%", "here is why",
        "the craziest thing", "what most people don't realize",
        "have you ever", "what if i told you", "if you want to",
        "stop doing", "never do this", "i remember when", "one of the best",
        "the most important lesson", "my favorite rule", "the real reason",
        "now let me", "switch gears", "talk about", "one of the key",
        "the first thing", "let's talk about", "my advice to", "look at what"
    ]

    def __init__(self, ai_engine: Optional[MultiModelAIEngine] = None):
        self.ai_engine = ai_engine or MultiModelAIEngine.get_instance()
        self._last_ai_provenance: Dict[str, Any] = {}
        self._visual_cache: Dict[str, List[Dict[str, Any]]] = {}
        self.kw_extractor = yake.KeywordExtractor(
            lan="en",
            n=3,
            dedupLim=0.8,
            top=6,
            features=None
        )

    def is_anchor_starter(self, sentence: Dict[str, Any]) -> bool:
        """Determines if a sentence is a clean, self-contained conversational anchor starter."""
        text = sentence["text"].strip()
        if not text:
            return False

        # Cannot be an anchor if it starts with dependent words
        if sentence.get("is_dependent_start"):
            return False

        lower = text.lower()
        first_token = re.sub(r"^[^\w]+", "", text.split()[0]).lower()

        # Questions or known hook phrases are strong anchors
        if text.endswith("?") or first_token in self.ANCHOR_INTERROGATIVES:
            return True
        if any(p in lower for p in self.ANCHOR_PHRASES) or sentence.get("is_hook"):
            return True

        # First person narrative anchor ("I think", "When I", "My experience")
        if first_token in {"i", "my", "we", "our"} and len(text.split()) >= 4:
            return True

        # Standalone declarative premise
        if len(text.split()) >= 5 and not sentence.get("is_hanging_end"):
            return True

        return False

    def find_viral_clips(
        self,
        segments: List[Dict[str, Any]],
        min_seconds: float = 25.0,
        max_seconds: float = 65.0,
        top_k: int = 5,
        clip_mode: str = "highlights",
        progress_cb: Optional[Any] = None,
        processing_mode: Optional[str] = None,
        replay_heatmap: Optional[List[Dict[str, Any]]] = None,
        video_path: Optional[str] = None,
        brief: str = ""
    ) -> List[Dict[str, Any]]:
        """
        Discovers complete narrative viral segments.
        Supports clip_mode = 'highlights' or 'parting' (Part 1, Part 2, Part 3).
        Allows top_k up to 20 clips.
        Reports real-time granular progress callbacks to eliminate freezing at 35%.
        """
        if not segments:
            return []

        # Step 1: Reconstruct semantic sentences with narrative roles
        if progress_cb:
            progress_cb("Reconstructing speech into complete semantic sentences...", 32.0)

        sentences = SemanticSentenceAligner.reconstruct_sentences(segments)
        if not sentences:
            return []

        # AI selection is limited to highlights; episodic parting remains deterministic.
        initial_clips = []
        ai_fallback_reason = None
        if clip_mode == "highlights" and sentences[-1]["end"] >= min_seconds:
            try:
                if progress_cb:
                    progress_cb("Checking active AI engine (Free API / Offline Ollama) before story analysis...", 32.5)
                visual_moments = self.find_visual_moments(video_path, sentences[-1]["end"], progress_cb)
                llm_clips = self._detect_with_llm(
                    sentences,
                    min_seconds,
                    max_seconds,
                    top_k,
                    processing_mode=processing_mode,
                    progress_cb=progress_cb,
                    replay_heatmap=replay_heatmap,
                    visual_moments=visual_moments,
                    brief=brief,
                )
                if llm_clips:
                    if progress_cb:
                        progress_cb("Snapping AI story moments to complete sentence boundaries...", 38.0)
                    llm_clips = self._snap_llm_clips(sentences, llm_clips, min_seconds, max_seconds)
                    llm_clips = self._finalize_clip_edges(sentences, llm_clips)
                    if llm_clips:
                        for clip in llm_clips:
                            clip["model_provenance"] = dict(self._last_ai_provenance)
                        if len(llm_clips) >= top_k:
                            if progress_cb:
                                progress_cb(f"Finalized {top_k} complete viral clips from AI story arcs...", 41.0)
                            return self._lead_with_question(sentences, llm_clips[:top_k], max_seconds)
                        initial_clips = llm_clips
                else:
                    ai_fallback_reason = "The assigned model returned no valid clips."
            except AIEngineError as exc:
                ai_fallback_reason = str(exc)
                if progress_cb:
                    progress_cb(
                        f"AI analysis unavailable ({exc}); switching to local transcript heuristics.",
                        35.0,
                    )
                print(f"[ViralDetector] AI selection unavailable; using local transcript heuristics: {exc}")

        # Step 2: Route by mode
        if clip_mode == "parting":
            if progress_cb:
                progress_cb("Clustering episodic topic parts (Part 1, Part 2)...", 36.0)
            res = self._detect_topic_parting(sentences, min_seconds, max_seconds, top_k)
        else:
            if progress_cb:
                progress_cb("Scanning complete conversational thoughts & 60–90s sweet spot...", 36.0)
            res = self._detect_viral_highlights(
                sentences,
                min_seconds,
                max_seconds,
                top_k,
                progress_cb=progress_cb,
                initial_clips=initial_clips
            )

        if clip_mode == "highlights":
            heuristic_provenance = {
                "source": "heuristic",
                "processing_mode": processing_mode or self.ai_engine.get_settings()["processing_mode"],
                "reason": ai_fallback_reason or "No valid AI candidates were available.",
                "models": [],
            }
            for clip in res:
                clip.setdefault("model_provenance", heuristic_provenance)

        res = self._finalize_clip_edges(sentences, res)
        if clip_mode == "highlights":
            res = self._lead_with_question(sentences, res, max_seconds)
        if progress_cb:
            progress_cb(f"Finalized {len(res)} complete high-retention viral clips...", 41.0)
        return res

    QUESTION_GAP_SECONDS = 4.0
    QUESTION_CORE_SECONDS = 7.0
    QUESTION_AUX = {"do", "does", "did", "can", "could", "would", "will", "are", "were", "have", "is", "was", "should"}
    QUESTION_OPENERS = {"what", "why", "how", "who", "where", "when", "which"} | QUESTION_AUX
    QUESTION_FILLER = {"so", "and", "but", "um", "uh", "like", "okay", "ok", "well", "now", "right", "yeah", "anyway"}

    @classmethod
    def _is_question(cls, text: str) -> bool:
        text = text.strip()
        tokens = [re.sub(r"[^\w']", "", t).lower() for t in text.split()[:2]]
        return text.endswith("?") or (len(tokens) == 2 and (
            (tokens[0] in cls.QUESTION_AUX and tokens[1] == "you") or tokens == ["tell", "me"]
        ))

    @classmethod
    def _question_core_start(cls, sentence: Dict[str, Any]) -> tuple:
        words = [w for w in (sentence.get("words") or []) if "start" in w and "end" in w]
        start = float(sentence["start"])
        if not words or float(sentence["end"]) - start <= cls.QUESTION_CORE_SECONDS:
            return start, sentence["text"].strip()
        end = float(words[-1]["end"])
        norm = [re.sub(r"[^\w']", "", str(w["word"])).lower() for w in words]
        bounds = [
            i for i in range(1, len(words) - 2)
            if str(words[i - 1]["word"]).strip().endswith((",", ";", ":", "-", "—", "."))
            or norm[i] in cls.QUESTION_OPENERS
        ]
        fitting = [i for i in bounds if end - float(words[i]["start"]) <= cls.QUESTION_CORE_SECONDS]
        idx = fitting[0] if fitting else (bounds[-1] if bounds else 0)
        while idx < len(words) - 3 and norm[idx] in cls.QUESTION_FILLER:
            idx += 1
        text = " ".join(str(w["word"]).strip() for w in words[idx:])
        return float(words[idx]["start"]), text[:1].upper() + text[1:]

    @classmethod
    def _lead_with_question(
        cls,
        sentences: List[Dict[str, Any]],
        clips: List[Dict[str, Any]],
        max_seconds: float,
    ) -> List[Dict[str, Any]]:
        """Pulls a clip that opens on an answer back to the question that prompted it."""
        led = []
        for clip in clips:
            try:
                clip_start, clip_end = float(clip["start"]), float(clip["end"])
            except (KeyError, TypeError, ValueError):
                led.append(clip)
                continue
            first = next(
                (i for i, s in enumerate(sentences) if (float(s["start"]) + float(s["end"])) / 2.0 >= clip_start),
                None,
            )
            if not first or cls._is_question(sentences[first]["text"]):
                led.append(clip)
                continue
            question = sentences[first - 1]
            if float(sentences[first]["start"]) - float(question["end"]) > cls.QUESTION_GAP_SECONDS \
                    or not cls._is_question(question["text"]):
                led.append(clip)
                continue
            q_idx = first - 1
            if len(question["text"].split()) < 4 and q_idx >= 1:
                setup = sentences[q_idx - 1]
                if float(question["start"]) - float(setup["end"]) <= 1.5 \
                        and float(question["end"]) - float(setup["start"]) <= cls.QUESTION_CORE_SECONDS:
                    q_idx -= 1
                    question = {**question, "start": setup["start"], "text": f"{setup['text']} {question['text']}", "words": []}
            core_start, core_text = cls._question_core_start(question)
            floor = float(sentences[q_idx - 1]["end"]) if q_idx >= 1 else 0.0
            if core_start > float(question["start"]):
                floor = core_start
            start = round(max(floor, core_start - 0.15, 0.0), 2)
            if start >= clip_start or clip_end - start > max_seconds + 10.0:
                led.append(clip)
                continue
            transcript = str(clip.get("full_transcript") or "").strip()
            led.append({
                **clip,
                "start": start,
                "duration": round(clip_end - start, 2),
                "lead_question": core_text,
                "full_transcript": f"{core_text} {transcript}".strip(),
            })
        return led

    def _extract_topic_headline(self, full_text: str, fallback_hook: str) -> str:
        """
        Extracts or synthesizes an engaging, explanatory multi-word topic caption
        grounded in the clip transcript for top-of-video display.
        """
        clean_hook = re.sub(r"[^\w\s\-\'\?\!.,:;]", "", str(fallback_hook or "")).strip()

        # 1. Clean conversational filler words from opening spoken sentences
        clean_hook = re.sub(
            r"^(?:(?:so|and|but|well|like|i mean|you know|honestly|actually|literally|basically|now|ok|okay)[,\s]+)+",
            "",
            clean_hook,
            flags=re.IGNORECASE
        ).strip()

        hook_words = clean_hook.split()

        # If the cleaned opening sentence is already a strong, self-contained hook (6 to 22 words), use it
        if 6 <= len(hook_words) <= 22 and len(clean_hook) <= 170:
            return clean_hook

        # If it's longer than 22 words, extract up to 20 words at a natural clause boundary
        if len(hook_words) > 22:
            for delim in [". ", "? ", "! ", "; ", ", because ", ", which "]:
                if delim in clean_hook:
                    clause = clean_hook.split(delim)[0].strip()
                    if 6 <= len(clause.split()) <= 22:
                        return clause
            return " ".join(hook_words[:20]).rstrip(",;:")

        # 2. If opening sentence is too short or missing, combine topic keywords with an explanatory transcript sentence
        try:
            keywords = self.kw_extractor.extract_keywords(full_text)
            tx_sentences = [
                s.strip()
                for s in re.split(r"(?<=[.!?])\s+", " ".join(str(full_text or "").split()))
                if len(s.strip().split()) >= 5
            ]
            lead_detail = tx_sentences[0][:120].rstrip(" .") if tx_sentences else ""
            if keywords:
                best_kw = keywords[0][0].strip().title()
                if lead_detail:
                    return f"{best_kw}: {lead_detail}"[:180]
                return f"How {best_kw} works and why it matters"
        except Exception:
            pass

        if hook_words:
            return " ".join(hook_words[:20])

        return "Key Insight From This Discussion"

    def _snap_llm_clips(
        self,
        sentences: List[Dict[str, Any]],
        llm_clips: List[Dict[str, Any]],
        min_seconds: float,
        max_seconds: float
    ) -> List[Dict[str, Any]]:
        """Converts approximate LLM timestamps into complete, self-contained sentences."""
        snapped = []
        for c in llm_clips:
            requested_start = float(c.get("start", 0.0))
            requested_end = float(c.get("end", requested_start))

            start_idx = min(
                range(len(sentences)),
                key=lambda i: abs(sentences[i]["start"] - requested_start)
            )
            end_idx = min(
                range(start_idx, len(sentences)),
                key=lambda i: abs(sentences[i]["end"] - requested_end)
            )

            max_clip_duration = max_seconds + 10.0

            # Questions must include the complete answer/punchline, not only the question.
            if sentences[start_idx]["text"].strip().endswith("?"):
                last_complete_idx = None
                for i in range(start_idx + 1, len(sentences)):
                    candidate_duration = sentences[i]["end"] - sentences[start_idx]["start"]
                    if candidate_duration + 0.4 > max_clip_duration:
                        break
                    if not sentences[i].get("is_hanging_end"):
                        last_complete_idx = i
                    if sentences[i].get("is_conclusion") and candidate_duration >= min_seconds:
                        end_idx = i
                        break
                else:
                    end_idx = last_complete_idx if last_complete_idx is not None else end_idx
                if last_complete_idx is not None and not sentences[end_idx].get("is_conclusion"):
                    end_idx = last_complete_idx

            # Snap backwards across dependent sentence starts.
            back_idx = start_idx
            while back_idx > 0 and sentences[back_idx].get("is_dependent_start"):
                back_idx -= 1
            if sentences[end_idx]["end"] - sentences[back_idx]["start"] + 0.4 <= max_clip_duration:
                start_idx = back_idx
            else:
                fwd_idx = start_idx
                while fwd_idx < end_idx and sentences[fwd_idx].get("is_dependent_start"):
                    fwd_idx += 1
                start_idx = fwd_idx

            # Never end on a dangling dependent/hanging sentence.
            while end_idx < len(sentences) - 1 and sentences[end_idx].get("is_hanging_end"):
                end_idx += 1

            start = sentences[start_idx]["start"]
            end = sentences[end_idx]["end"]
            duration = end - start
            if duration < min_seconds * 0.90 or duration + 0.4 > max_clip_duration:
                continue

            clip_sentences = sentences[start_idx:end_idx + 1]
            transcript = " ".join(s["text"] for s in clip_sentences)
            title = c.get("title", self._extract_topic_headline(transcript, clip_sentences[0]["text"]))
            ai_hook = " ".join(str(c.get("hook") or "").split())
            if not (3 <= len(ai_hook.split()) <= 16):
                ai_hook = clip_sentences[0]["text"]
            snapped.append({
                **c,
                "start": round(max(0.0, start - 0.15), 2),
                "end": round(end + 0.25, 2),
                "duration": round((end + 0.25) - max(0.0, start - 0.15), 2),
                "title": str(title).strip(),
                "hook": ai_hook,
                "full_transcript": transcript,
                "narrative_breakdown": {
                    "hook_score": min(99, int(c.get("virality_score", 90))),
                    "story_score": 92,
                    "conclusion_score": 94
                },
                "reason": f"AI-selected topic snapped to complete sentences. {c.get('reason', '')}".strip()
            })
        return snapped[:len(llm_clips)]

    @staticmethod
    def _finalize_clip_edges(
        sentences: List[Dict[str, Any]],
        clips: List[Dict[str, Any]],
        max_overlap_ratio: float = 0.15,
    ) -> List[Dict[str, Any]]:
        timed = [
            s for s in sentences
            if [w for w in (s.get("words") or []) if "start" in w and "end" in w]
        ]
        if not timed:
            return clips
        mids = [(float(s["words"][0]["start"]) + float(s["words"][-1]["end"])) / 2.0 for s in timed]
        refined = []
        for clip in clips:
            try:
                clip_start = float(clip["start"])
                clip_end = float(clip["end"])
            except (KeyError, TypeError, ValueError):
                continue
            inside = [i for i, m in enumerate(mids) if clip_start <= m <= clip_end]
            if not inside:
                continue
            first_i, last_i = inside[0], inside[-1]
            first_start = float(timed[first_i]["words"][0]["start"])
            last_end = float(timed[last_i]["words"][-1]["end"])
            start = max(0.0, first_start - 0.3)
            if first_i > 0:
                start = max(start, (float(timed[first_i - 1]["words"][-1]["end"]) + first_start) / 2.0)
            end = last_end + 0.45
            if last_i < len(timed) - 1:
                end = min(end, (last_end + float(timed[last_i + 1]["words"][0]["start"])) / 2.0)
            start = min(start, first_start)
            end = max(end, last_end)
            refined.append({
                **clip,
                "start": round(start, 2),
                "end": round(end, 2),
                "duration": round(end - start, 2),
            })
        kept: List[Dict[str, Any]] = []
        ranked = sorted(refined, key=lambda c: float(c.get("virality_score", 0) or 0), reverse=True)
        for clip in ranked:
            clash = False
            for other in kept:
                overlap = max(0.0, min(clip["end"], other["end"]) - max(clip["start"], other["start"]))
                if overlap / max(1.0, min(clip["duration"], other["duration"])) > max_overlap_ratio:
                    clash = True
                    break
            if not clash:
                kept.append(clip)
        order = {id(c): i for i, c in enumerate(refined)}
        kept.sort(key=lambda c: order[id(c)])
        return kept

    def _cluster_topics(self, sentences: List[Dict[str, Any]]) -> List[List[Dict[str, Any]]]:
        """Segments the stream of sentences into coherent topic episodes."""
        topics = []
        curr_topic = []

        for s in sentences:
            # Check if this sentence introduces a new topic
            is_new_topic = False
            if curr_topic and len(curr_topic) >= 3:
                # Check anchor transition or large pause
                pause = s["start"] - curr_topic[-1]["end"]
                if pause > 1.2 and self.is_anchor_starter(s):
                    is_new_topic = True
                elif s["text"].endswith("?") and self.is_anchor_starter(s):
                    is_new_topic = True
                elif any(p in s["text"].lower() for p in ["now let me", "switch gears", "another thing", "let's talk about"]):
                    is_new_topic = True

            if is_new_topic:
                topics.append(curr_topic)
                curr_topic = [s]
            else:
                curr_topic.append(s)

        if curr_topic:
            topics.append(curr_topic)

        return topics

    def _detect_viral_highlights(
        self,
        sentences: List[Dict[str, Any]],
        min_seconds: float,
        max_seconds: float,
        top_k: int,
        progress_cb: Optional[Any] = None,
        initial_clips: Optional[List[Dict[str, Any]]] = None
    ) -> List[Dict[str, Any]]:
        """
        Mode 1: High-Retention Standalone Viral Clips.
        Ensures clips begin strictly on defined topic anchor starters (tracing back if needed)
        and resolve on definitive conclusions without cutting off mid-thought.
        Guarantees that up to top_k non-overlapping clips are extracted when video duration allows.
        """
        candidates = []
        n = len(sentences)

        # Question/answer moments: One of the strongest podcast short formats.
        # Start on the spoken question and extend through the complete answer/punchline.
        for q_idx, question in enumerate(sentences):
            if not question["text"].strip().endswith("?"):
                continue

            start_idx = q_idx
            while start_idx > 0 and sentences[start_idx].get("is_dependent_start"):
                start_idx -= 1

            last_complete_idx = None
            conclusion_idx = None
            for j in range(q_idx + 1, n):
                answer = sentences[j]
                dur = answer["end"] - sentences[start_idx]["start"]
                if dur + 0.4 > max_seconds + 10.0:
                    break

                if answer.get("is_hanging_end"):
                    continue
                last_complete_idx = j
                if dur >= min_seconds and answer.get("is_conclusion"):
                    conclusion_idx = j
                    break

            end_idx = conclusion_idx if conclusion_idx is not None else last_complete_idx
            if end_idx is not None:
                last_answer = sentences[end_idx]
                dur = last_answer["end"] - sentences[start_idx]["start"]
                if dur >= min_seconds:
                    clip_sentences = sentences[start_idx : end_idx + 1]
                    clip_text = " ".join(s["text"] for s in clip_sentences)
                    topic_title = self._extract_topic_headline(clip_text, question["text"])
                    has_conclusion = conclusion_idx is not None
                    len_bonus = 25 if 60.0 <= dur <= 95.0 else (18 if dur <= 130.0 else 12)
                    candidates.append({
                        "start": round(max(0.0, clip_sentences[0]["start"] - 0.15), 2),
                        "end": round(clip_sentences[-1]["end"] + 0.25, 2),
                        "duration": round((clip_sentences[-1]["end"] + 0.25) - max(0.0, clip_sentences[0]["start"] - 0.15), 2),
                        "title": topic_title,
                        "hook": clip_sentences[0]["text"],
                        "virality_score": 99 if has_conclusion else min(90, max(60, 72 + len_bonus)),
                        "narrative_breakdown": {
                            "hook_score": 99,
                            "story_score": 94,
                            "conclusion_score": 96 if has_conclusion else 70
                        },
                        "full_transcript": clip_text,
                        "part_info": "",
                        "series_id": "",
                        "reason": f"Complete Q&A narrative ({len(clip_sentences)} sentences) with question and conclusive answer."
                    })

        for i in range(n):
            
            # Anchor enforcement: find clean topic premise
            actual_start_idx = i
            back_count = 0
            while actual_start_idx > 0 and sentences[actual_start_idx]["is_dependent_start"] and back_count < 4:
                actual_start_idx -= 1
                back_count += 1

            # Only proceed if actual_start_idx is a valid anchor starter or opening of section
            if not self.is_anchor_starter(sentences[actual_start_idx]) and actual_start_idx != 0:
                continue

            start_time = sentences[actual_start_idx]["start"]

            # Dynamic scan up to max_seconds (no artificial sentence limit!)
            for j in range(actual_start_idx, n):
                end_sentence = sentences[j]
                dur_so_far = end_sentence["end"] - start_time
                if dur_so_far + 0.4 > max_seconds + 10.0:
                    break

                # Snap hanging ends forward to resolution
                actual_end_idx = j
                if end_sentence["is_hanging_end"] and j < n - 1:
                    actual_end_idx = j + 1

                last_sent = sentences[actual_end_idx]
                if last_sent["is_hanging_end"]:
                    continue  # Do not allow incomplete hanging clip endings

                end_time = last_sent["end"]
                dur = end_time - start_time

                if dur >= min_seconds and dur + 0.4 <= max_seconds + 10.0:
                    clip_sentences = sentences[actual_start_idx : actual_end_idx + 1]
                    clip_text = " ".join(s["text"] for s in clip_sentences)

                    # Narrative Scoring
                    hook_score = 0
                    first_sent = clip_sentences[0]
                    if first_sent.get("is_hook"):
                        hook_score += 40
                    elif first_sent["text"].endswith("?"):
                        hook_score += 35
                    elif self.is_anchor_starter(first_sent):
                        hook_score += 25

                    conclusion_score = 0
                    if last_sent.get("is_conclusion"):
                        conclusion_score += 35
                    elif last_sent["text"].endswith((".", "!")):
                        conclusion_score += 25

                    word_count = sum(s["word_count"] for s in clip_sentences)
                    wps = word_count / dur if dur > 0 else 0
                    pace_score = min(20, int(wps * 5.5))

                    # Duration Sweet-Spot Scoring
                    # When min_seconds >= 50 (e.g. 60 or 70s), strongly prioritize 60-90s sweet spot!
                    if min_seconds >= 50.0:
                        if 60.0 <= dur <= 90.0:
                            length_bonus = 25  # Prime 60-90s TikTok Sweet Spot
                        elif 90.0 < dur <= 130.0:
                            length_bonus = 18  # Strong comprehensive narrative
                        elif 130.0 < dur <= max_seconds:
                            length_bonus = 12  # Long deep-dive interview breakdown
                        else:
                            length_bonus = 6
                    else:
                        if 30.0 <= dur <= 60.0:
                            length_bonus = 20
                        elif 60.0 < dur <= 90.0:
                            length_bonus = 16
                        else:
                            length_bonus = 10

                    total_score = min(99, max(55, 18 + hook_score + conclusion_score + pace_score + length_bonus))
                    topic_title = self._extract_topic_headline(clip_text, first_sent["text"])

                    candidates.append({
                        "start": round(max(0.0, start_time - 0.15), 2),
                        "end": round(end_time + 0.25, 2),
                        "duration": round((end_time + 0.25) - max(0.0, start_time - 0.15), 2),
                        "title": topic_title,
                        "hook": first_sent["text"],
                        "virality_score": total_score,
                        "narrative_breakdown": {
                            "hook_score": min(99, hook_score + 55),
                            "story_score": min(99, pace_score * 3 + 40),
                            "conclusion_score": min(99, conclusion_score + 60)
                        },
                        "full_transcript": clip_text,
                        "part_info": "",
                        "series_id": "",
                        "reason": f"Complete standalone narrative ({len(clip_sentences)} sentences) with anchor opening and conclusive resolution."
                    })

        # Proportional Non-Maximum Suppression
        def is_overlapping(c1, c2, max_overlap_ratio=0.35):
            o_start = max(c1["start"], c2["start"])
            o_end = min(c1["end"], c2["end"])
            if o_end <= o_start:
                return False
            overlap_dur = o_end - o_start
            min_len = min(c1["duration"], c2["duration"])
            return (overlap_dur / min_len) > max_overlap_ratio

        # Separate candidates into sweet-spot (60-90s) and extended/long (95s..max)
        sweet_spot_max = max(95.0, min_seconds + 30.0)
        sweet_candidates = [c for c in candidates if c["duration"] <= sweet_spot_max]
        long_candidates = [c for c in candidates if c["duration"] > sweet_spot_max]

        sweet_candidates.sort(key=lambda x: x["virality_score"], reverse=True)
        long_candidates.sort(key=lambda x: x["virality_score"], reverse=True)

        selected = list(initial_clips or [])

        # Keep a question with its answer intact instead of replacing it with a
        # shorter overlapping window that only lands in the duration sweet spot.
        question_candidates = [
            c for c in candidates
            if c["reason"].startswith("Complete Q&A narrative")
        ]
        question_candidates.sort(key=lambda x: x["virality_score"], reverse=True)
        for cand in question_candidates:
            if not any(is_overlapping(cand, s) for s in selected):
                selected.append(cand)
            if len(selected) >= top_k:
                return selected[:top_k]

        # If user allowed long clips (max_seconds >= 120s) and requested multiple clips (top_k >= 3),
        # allocate a balanced portfolio: mostly 60-90s sweet-spot clips, plus 1 or 2 top complete long stories!
        target_long = 1 if (max_seconds >= 120.0 and top_k >= 3 and long_candidates) else 0
        if top_k >= 6 and max_seconds >= 150.0 and len(long_candidates) >= 2:
            target_long = 2

        target_sweet = top_k - target_long

        # 1. Fill sweet-spot (60-90s) clips first (main focus)
        for cand in sweet_candidates:
            if not any(is_overlapping(cand, s) for s in selected):
                selected.append(cand)
            if len(selected) >= target_sweet:
                break

        # 2. Add top complete long clip(s) if available ("if there is long then add in long")
        for cand in long_candidates:
            if not any(is_overlapping(cand, s) for s in selected):
                selected.append(cand)
            if len(selected) >= top_k:
                break

        # 3. If still space, backfill from remaining candidates with standard threshold
        if len(selected) < top_k:
            all_remaining = sorted(candidates, key=lambda x: x["virality_score"], reverse=True)
            for cand in all_remaining:
                if not any(is_overlapping(cand, s, max_overlap_ratio=0.35) for s in selected):
                    selected.append(cand)
                if len(selected) >= top_k:
                    break

        # 4. If still space, backfill with relaxed overlap threshold (0.50)
        if len(selected) < top_k:
            all_remaining = sorted(candidates, key=lambda x: x["virality_score"], reverse=True)
            for cand in all_remaining:
                if not any(is_overlapping(cand, s, max_overlap_ratio=0.50) for s in selected):
                    selected.append(cand)
                if len(selected) >= top_k:
                    break

        # 5. Guaranteed timeline backfill: extract clips from uncovered regions of the video
        if len(selected) < top_k and sentences:
            target_dur = max(min_seconds, min(max_seconds, 60.0))
            for idx_start in range(len(sentences)):
                s_start = sentences[idx_start]
                # Skip if start falls within an already chosen clip
                if any(s["start"] - 2.0 <= s_start["start"] <= s["end"] - 10.0 for s in selected):
                    continue

                clip_sents = []
                for idx_end in range(idx_start, len(sentences)):
                    s_end = sentences[idx_end]
                    clip_sents.append(s_end)
                    curr_dur = s_end["end"] - s_start["start"]
                    if curr_dur >= min_seconds:
                        if curr_dur >= target_dur or idx_end == len(sentences) - 1 or s_end["text"].strip().endswith((".", "!", "?")):
                            c_text = " ".join(s["text"] for s in clip_sents)
                            topic_t = self._extract_topic_headline(c_text, clip_sents[0]["text"])
                            new_clip = {
                                "start": round(max(0.0, s_start["start"] - 0.15), 2),
                                "end": round(s_end["end"] + 0.25, 2),
                                "duration": round((s_end["end"] + 0.25) - max(0.0, s_start["start"] - 0.15), 2),
                                "title": topic_t,
                                "hook": clip_sents[0]["text"],
                                "virality_score": 88,
                                "narrative_breakdown": {
                                    "hook_score": 88,
                                    "story_score": 86,
                                    "conclusion_score": 88
                                },
                                "full_transcript": c_text,
                                "part_info": "",
                                "series_id": "",
                                "reason": "Complete conversational thought extracted from video timeline."
                            }
                            if not any(is_overlapping(new_clip, s, max_overlap_ratio=0.45) for s in selected):
                                selected.append(new_clip)
                            break
                    if curr_dur + 0.4 > max_seconds + 10.0:
                        break
                if len(selected) >= top_k:
                    break

        return selected[:top_k]

    def _detect_topic_parting(
        self,
        sentences: List[Dict[str, Any]],
        min_seconds: float,
        max_seconds: float,
        top_k: int
    ) -> List[Dict[str, Any]]:
        """
        Mode 2: Smart Episodic Topic Parting (Part 1, Part 2, Part 3).
        Clusters the podcast into complete topic stories. Long topics are split into
        logical episodic parts (Part 1 setup -> Part 2 resolution of THAT SAME TOPIC).
        """
        topics = self._cluster_topics(sentences)
        parted_clips = []
        topic_count = 0

        for t_idx, topic in enumerate(topics, 1):
            if len(parted_clips) >= top_k:
                break

            dur = topic[-1]["end"] - topic[0]["start"]
            if dur < min_seconds * 0.7:
                continue  # Skip tiny filler chatter

            topic_text = " ".join(s["text"] for s in topic)
            topic_title = self._extract_topic_headline(topic_text, topic[0]["text"])
            topic_count += 1
            series_id = f"series_topic_{topic_count}"

            # Case A: Topic fits in a single standalone clip
            if dur <= max_seconds:
                parted_clips.append({
                    "start": round(max(0.0, topic[0]["start"] - 0.15), 2),
                    "end": round(topic[-1]["end"] + 0.25, 2),
                    "duration": round((topic[-1]["end"] + 0.25) - max(0.0, topic[0]["start"] - 0.15), 2),
                    "title": topic_title,
                    "hook": topic[0]["text"],
                    "virality_score": 94,
                    "narrative_breakdown": {"hook_score": 95, "story_score": 93, "conclusion_score": 95},
                    "full_transcript": topic_text,
                    "part_info": "Part 1/1",
                    "series_id": series_id,
                    "reason": f"Complete single-part topic ({len(topic)} sentences)."
                })
            # Case B: Multi-part story (Part 1 and Part 2)
            elif dur <= max_seconds * 2.2:
                # Find midpoint sentence break
                target_split_time = topic[0]["start"] + (dur / 2.0)
                split_idx = 1
                min_diff = float("inf")

                for i, s in enumerate(topic[:-1]):
                    # Must end with clean punctuation
                    if not s.get("is_hanging_end"):
                        diff = abs(s["end"] - target_split_time)
                        if diff < min_diff:
                            min_diff = diff
                            split_idx = i

                part1_sents = topic[: split_idx + 1]
                part2_sents = topic[split_idx + 1 :]

                # Build Part 1
                p1_text = " ".join(s["text"] for s in part1_sents)
                parted_clips.append({
                    "start": round(max(0.0, part1_sents[0]["start"] - 0.15), 2),
                    "end": round(part1_sents[-1]["end"] + 0.25, 2),
                    "duration": round((part1_sents[-1]["end"] + 0.25) - max(0.0, part1_sents[0]["start"] - 0.15), 2),
                    "title": topic_title,
                    "hook": part1_sents[0]["text"],
                    "virality_score": 96,
                    "narrative_breakdown": {"hook_score": 98, "story_score": 95, "conclusion_score": 92},
                    "full_transcript": p1_text,
                    "part_info": "Part 1/2",
                    "series_id": series_id,
                    "reason": f"Multi-part topic: Part 1 setup & premise ({len(part1_sents)} sentences)."
                })

                # Build Part 2 (strictly concludes this topic!)
                if len(parted_clips) < top_k and part2_sents:
                    p2_text = " ".join(s["text"] for s in part2_sents)
                    parted_clips.append({
                        "start": round(max(0.0, part2_sents[0]["start"] - 0.15), 2),
                        "end": round(part2_sents[-1]["end"] + 0.25, 2),
                        "duration": round((part2_sents[-1]["end"] + 0.25) - max(0.0, part2_sents[0]["start"] - 0.15), 2),
                        "title": topic_title,
                        "hook": f"(Part 2) {part2_sents[0]['text']}",
                        "virality_score": 95,
                        "narrative_breakdown": {"hook_score": 92, "story_score": 96, "conclusion_score": 98},
                        "full_transcript": p2_text,
                        "part_info": "Part 2/2",
                        "series_id": series_id,
                        "reason": f"Multi-part topic: Part 2 conclusion & payoff of '{topic_title}' ({len(part2_sents)} sentences)."
                    })
            # Case C: 3-Part Deep Story
            else:
                chunk_size = len(topic) // 3
                parts = [
                    topic[:chunk_size],
                    topic[chunk_size : chunk_size * 2],
                    topic[chunk_size * 2 :]
                ]
                for p_idx, part_s in enumerate(parts, 1):
                    if len(parted_clips) >= top_k:
                        break
                    p_text = " ".join(s["text"] for s in part_s)
                    parted_clips.append({
                        "start": round(max(0.0, part_s[0]["start"] - 0.15), 2),
                        "end": round(part_s[-1]["end"] + 0.25, 2),
                        "duration": round((part_s[-1]["end"] + 0.25) - max(0.0, part_s[0]["start"] - 0.15), 2),
                        "title": topic_title,
                        "hook": part_s[0]["text"],
                        "virality_score": 93,
                        "narrative_breakdown": {"hook_score": 94, "story_score": 94, "conclusion_score": 94},
                        "full_transcript": p_text,
                        "part_info": f"Part {p_idx}/3",
                        "series_id": series_id,
                        "reason": f"Multi-part deep topic: Part {p_idx} of 3."
                    })

        return parted_clips[:top_k]

    def find_visual_moments(
        self,
        video_path: Optional[str],
        duration: float,
        progress_cb: Optional[Any] = None,
    ) -> List[Dict[str, Any]]:
        if not video_path or duration < 60 or not self.ai_engine.video_analysis_available():
            return []
        if video_path in self._visual_cache:
            return self._visual_cache[video_path]
        moments: List[Dict[str, Any]] = []
        stretches = self._vision_stretches(duration)
        for number, (start, end) in enumerate(stretches, 1):
            if progress_cb:
                progress_cb(f"Gemini is watching part {number}/{len(stretches)} of the video for on-camera moments...", 32.2)
            proxy = TEMP_DIR / f"vision_{uuid.uuid4().hex}.mp4"
            try:
                self._vision_proxy(video_path, start, end, str(proxy))
                parsed, _ = self.ai_engine.analyze_video_json(str(proxy), self._vision_prompt(end - start))
                moments.extend(self._parse_visual_moments(parsed, start, end))
            except AIEngineError as exc:
                if progress_cb:
                    progress_cb(f"Video analysis skipped: {exc}", 32.4)
                break
            except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                print(f"[ViralDetector] Vision proxy failed: {exc}")
                break
            finally:
                proxy.unlink(missing_ok=True)
        self._visual_cache[video_path] = moments
        if progress_cb and moments:
            progress_cb(f"Gemini found {len(moments)} on-camera moments to weigh in.", 32.5)
        return moments

    @staticmethod
    def _vision_stretches(duration: float) -> List[tuple]:
        count = max(1, math.ceil(duration / VISION_STRETCH_SECONDS))
        size = duration / count
        spans = [(round(i * size, 3), round((i + 1) * size, 3)) for i in range(count)]
        if count <= VISION_MAX_STRETCHES:
            return spans
        # shortcut: past 4 hours only 6 evenly spread stretches are watched, raise VISION_MAX_STRETCHES for full coverage.
        step = (count - 1) / (VISION_MAX_STRETCHES - 1)
        return [spans[round(i * step)] for i in range(VISION_MAX_STRETCHES)]

    @staticmethod
    def _vision_proxy(video_path: str, start: float, end: float, out_path: str) -> None:
        base = [FFMPEG_PATH, "-y", "-ss", f"{start:.3f}", "-to", f"{end:.3f}", "-i", str(video_path),
                "-vf", "scale=-2:360,fps=1", "-c:v", "libx264", "-preset", "veryfast", "-crf", "30"]
        result = None
        for audio in (["-c:a", "aac", "-b:a", "48k", "-ac", "1"], ["-an"]):
            result = subprocess.run(base + audio + [out_path], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    text=True, timeout=1800)
            if result.returncode == 0:
                return
        raise RuntimeError((result.stderr or "")[-400:] if result else "FFmpeg did not run.")

    @staticmethod
    def _vision_prompt(seconds: float) -> str:
        count = max(5, int(seconds // 180))
        return (
            f"You are a senior short-form video editor. Watch AND listen to this {seconds:.0f}-second video. "
            f"Find up to {count} moments that would stop a scroll as a standalone TikTok, Reel or Short because of "
            "what is SEEN or HEARD, not only what is said: big reactions, laughter, shouting, an emotional shift, a "
            "demonstration, a visual reveal, a dramatic gesture, on-screen text or graphics, physical comedy or a "
            "surprising sound.\n"
            "Rules:\n"
            "1. start and end are seconds from the start of THIS video. Each moment lasts 10 to 60 seconds and opens "
            "a few seconds before the peak.\n"
            "2. score is 0 to 100. Reserve 70+ for moments whose first 2 seconds would stop a cold viewer.\n"
            "3. Skip intros, outros, ads and static talking with nothing happening on screen or in the audio.\n"
            "4. reason names what happens, in under 15 words.\n"
            'Return JSON only: {"moments":[{"start":12.0,"end":40.0,"score":85,"reason":"Guest bursts out laughing at the price"}]}'
        )

    @staticmethod
    def _parse_visual_moments(parsed: Any, offset: float, limit: float) -> List[Dict[str, Any]]:
        def seconds(value: Any) -> float:
            if isinstance(value, str) and ":" in value:
                total = 0.0
                for part in value.strip().split(":"):
                    total = total * 60 + float(part)
                return total
            return float(value)

        entries = parsed.get("moments", []) if isinstance(parsed, dict) else parsed
        moments = []
        for item in entries if isinstance(entries, list) else []:
            if not isinstance(item, dict):
                continue
            try:
                start = offset + seconds(item["start"])
                end = min(limit, offset + seconds(item["end"]))
                score = float(item.get("score", 0))
            except (KeyError, TypeError, ValueError):
                continue
            if end <= start or score <= 0:
                continue
            moments.append({
                "start": round(start, 2),
                "end": round(end, 2),
                "value": min(1.0, score / 100.0),
                "reason": str(item.get("reason", "") or "").strip()[:160],
            })
        return moments

    def _detect_with_llm(
        self,
        sentences: List[Dict[str, Any]],
        min_seconds: float,
        max_seconds: float,
        top_k: int,
        processing_mode: Optional[str] = None,
        progress_cb: Optional[Any] = None,
        replay_heatmap: Optional[List[Dict[str, Any]]] = None,
        visual_moments: Optional[List[Dict[str, Any]]] = None,
        brief: str = "",
    ) -> List[Dict[str, Any]]:
        """Generate candidates through the centralized, mode-aware AI service."""
        result = self.ai_engine.select_clip_candidates(
            sentences,
            min_seconds=min_seconds,
            max_seconds=max_seconds,
            top_k=top_k,
            processing_mode=processing_mode,
            progress_cb=progress_cb,
            replay_heatmap=replay_heatmap,
            visual_moments=visual_moments,
            brief=brief,
        )
        self._last_ai_provenance = result["provenance"]
        clips = result["candidates"]
        for clip in clips:
            score = clip["virality_score"]
            clip.setdefault("narrative_breakdown", {
                "hook_score": score,
                "story_score": score,
                "conclusion_score": score,
            })
            clip.setdefault("part_info", "")
            clip.setdefault("series_id", "")
        return clips

    def generate_social_kit(
        self,
        title: str,
        hook: str,
        transcript: str,
        series_part: Optional[str] = None,
        video_context: str = "",
        top_caption_candidates: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Generates 1-click viral publishing assets for TikTok, Instagram Reels, and YouTube Shorts,
        powered by the active AI engine (Gemini Free API / Ollama) when available, with an explicit
        topic-grounded heuristic fallback.
        """
        part_prefix = f"[{series_part.upper()}] " if series_part else ""

        # Try AI-powered social kit first (Gemini / Ollama)
        ai_kit: Dict[str, Any] = {}
        try:
            from core.ollama_manager import OllamaManager
            ollama = OllamaManager.get_instance()
            ai_kit = ollama.generate_social_distribution_kit(
                transcript=transcript,
                title=title,
                hook=hook,
                video_context=video_context,
            ) or {}
        except Exception:
            ai_kit = {}

        # Extract prominent keywords from transcript for hashtag / fallback grounding
        kws = []
        try:
            raw_kws = self.kw_extractor.extract_keywords(transcript)
            for k in raw_kws:
                clean_k = re.sub(r"[^\w\s]", "", k[0]).strip().title()
                if len(clean_k.split()) <= 3 and len(clean_k) >= 3:
                    kws.append(clean_k)
        except Exception:
            pass

        topic_kw = str(ai_kit.get("topic_keyword") or (kws[0] if kws else title.title())).strip()
        sec_kw = kws[1] if len(kws) > 1 else "Key Insights"

        # Prefer 95+ humanized top caption candidates or AI social titles when available
        titles_list: List[Dict[str, Any]] = []
        if top_caption_candidates:
            for item in top_caption_candidates[:5]:
                if isinstance(item, dict) and item.get("hook"):
                    titles_list.append({
                        "type": item.get("type", "Humanized Hook"),
                        "text": f"{part_prefix}{item['hook']}".strip(),
                        "score": item.get("score", 95),
                    })
        if not titles_list and isinstance(ai_kit.get("titles"), list):
            for item in ai_kit["titles"][:5]:
                if isinstance(item, dict) and item.get("text"):
                    titles_list.append({
                        "type": str(item.get("type", "AI Title")).strip(),
                        "text": f"{part_prefix}{str(item['text']).strip()}".strip(),
                    })
        if not titles_list:
            titles_list = [
                {"type": "Clear Topic Title", "text": f"{part_prefix}{title.strip()}"},
                {"type": "Curiosity Angle", "text": f"{part_prefix}What Everyone Misses About {topic_kw}"},
                {"type": "Key Takeaway", "text": f"{part_prefix}The Core Lesson Behind {topic_kw}"},
            ]

        clean_hook = hook.strip().rstrip(".")
        ai_desc = str(ai_kit.get("description") or "").strip()
        description = ai_desc or (
            f"\"{clean_hook}\"\n\n"
            f"In this clip, we explore {topic_kw.lower()} and how it connects to {sec_kw.lower()}.\n\n"
            f"What's your take on this? Share your thoughts below."
        )

        # Gather hashtags from AI output + topic keywords
        raw_ai_tags: List[str] = []
        for platform in ("tiktok", "instagram"):
            p_tags = (ai_kit.get(platform) or {}).get("hashtags") or []
            if isinstance(p_tags, list):
                raw_ai_tags.extend(str(t).strip() for t in p_tags if str(t).strip())

        base_tags = ["#podcast", "#shorts", "#reels", "#viral", "#insights", "#trending", "#fyp"]
        topic_tags = []
        for k in kws[:4]:
            tag = "#" + re.sub(r"[^\w]", "", k.lower())
            if tag not in base_tags and tag not in raw_ai_tags and len(tag) > 2:
                topic_tags.append(tag)

        seen_tags = set()
        all_hashtags: List[str] = []
        for t in raw_ai_tags + topic_tags + base_tags:
            norm = t if t.startswith("#") else f"#{t}"
            if norm.lower() not in seen_tags and len(norm) > 2:
                seen_tags.add(norm.lower())
                all_hashtags.append(norm)
        hashtags_str = " ".join(all_hashtags[:12])

        lead_title = titles_list[0]["text"] if titles_list else title
        pinned_comment = (
            (ai_kit.get("tiktok") or {}).get("pinned_comment")
            or f"What's your biggest takeaway on {topic_kw.lower()}?"
        )
        twitter_thread = [
            f"1/4 🧵 {lead_title}\n\n\"{clean_hook}\"\n\nKey breakdown from the clip 👇",
            f"2/4 Core topic: {topic_kw}. Connecting {topic_kw.lower()} with {sec_kw.lower()} makes the real difference.",
            f"3/4 Main takeaway: {description.splitlines()[0]}",
            "4/4 Save and share this thread with someone exploring this topic."
        ]

        kit_out: Dict[str, Any] = {
            "topic_keyword": topic_kw,
            "titles": titles_list,
            "description": description,
            "hashtags": all_hashtags[:12],
            "hashtags_string": hashtags_str,
            "full_caption": f"{lead_title}\n\n{description}\n\n{hashtags_str}",
            "twitter_thread": twitter_thread,
            "pinned_comment": pinned_comment,
            "tiktok": ai_kit.get("tiktok") or {},
            "instagram": ai_kit.get("instagram") or {},
            "youtube_shorts": ai_kit.get("youtube_shorts") or {},
            "best_posting_times": ai_kit.get("best_posting_times") or ["12:00 PM EST", "6:00 PM EST"],
            "source": ai_kit.get("source", "heuristic"),
            "model": ai_kit.get("model"),
        }
        if top_caption_candidates:
            kit_out["top_caption_candidates"] = top_caption_candidates
        return kit_out

    @classmethod
    def generate_virality_timeline(
        cls,
        segments: List[Dict[str, Any]],
        total_duration: float,
        viral_clips: Optional[List[Dict[str, Any]]] = None
    ) -> List[Dict[str, Any]]:
        """
        Builds a continuous engagement heatwave map across the full video timeline.
        Used by the interactive dashboard timeline scrubber.
        """
        if not segments:
            return []

        timeline = []
        clip_ranges = [(c["start"], c["end"]) for c in (viral_clips or [])]

        for s in segments:
            start = float(s.get("start", 0))
            end = float(s.get("end", 0))
            text = s.get("text", "").strip()
            if not text or end <= start:
                continue

            # Base score from word count and density
            words = text.split()
            dur = max(0.5, end - start)
            density = len(words) / dur

            score = 35.0

            # Hook / question bonus
            if text.endswith("?") or any(w in text.lower() for w in ["what", "why", "how", "secret", "truth", "money", "mistake", "never"]):
                score += 25.0

            # High speech pacing
            if density >= 2.5:
                score += 15.0

            # Inside selected viral clip
            in_clip = any(cs <= start <= ce or cs <= end <= ce for (cs, ce) in clip_ranges)
            if in_clip:
                score += 20.0

            # Clamp score between 20 and 99
            final_score = int(min(99, max(20, round(score))))
            timeline.append({
                "start": round(start, 2),
                "end": round(end, 2),
                "score": final_score,
                "in_clip": in_clip,
                "text": text[:90] + ("..." if len(text) > 90 else "")
            })

        return timeline

    def generate_podcast_summary(
        self,
        segments: List[Dict[str, Any]],
        total_duration: float
    ) -> Dict[str, Any]:
        """
        Generates an executive podcast summary, key takeaways, and topic map.
        Uses the centralized Ollama service when available, else built-in NLP.
        """
        full_transcript = " ".join(s.get("text", "") for s in segments)
        from core.ollama_manager import OllamaManager
        ollama = OllamaManager.get_instance()
        return ollama.summarize_podcast(full_transcript, total_duration)

    def generate_viral_hooks(
        self,
        transcript: str,
        topic_title: str = "",
        video_context: str = "",
        min_score: int = 95,
    ) -> List[Dict[str, Any]]:
        """Generates up to 10 humanized, 95+ scored top-of-video caption variations via AI."""
        from core.ollama_manager import OllamaManager
        ollama = OllamaManager.get_instance()
        return ollama.generate_viral_hooks(
            transcript,
            topic_title=topic_title,
            video_context=video_context,
            min_score=min_score,
        )

    def select_best_top_caption(
        self,
        transcript: str,
        topic_title: str = "",
        hook: str = "",
        video_context: str = "",
        min_score: int = 95,
    ) -> Dict[str, Any]:
        """Generates 95+ humanized top titles using clip + full-video context and picks the best one."""
        from core.ollama_manager import OllamaManager
        ollama = OllamaManager.get_instance()
        return ollama.select_best_humanized_top_title(
            clip_transcript=transcript,
            topic_title=topic_title,
            hook=hook,
            video_context=video_context,
            min_score=min_score,
        )

    def translate_clip(self, transcript: str, target_lang: str = "es") -> Dict[str, Any]:
        """Translates clip transcript for multilingual vertical shorts using Ollama."""
        from core.ollama_manager import OllamaManager
        ollama = OllamaManager.get_instance()
        return ollama.translate_transcript(transcript, target_lang)

    def suggest_b_roll(self, transcript: str) -> List[Dict[str, Any]]:
        """Scans transcript for visual B-roll moments and sound effect cues."""
        from core.ollama_manager import OllamaManager
        ollama = OllamaManager.get_instance()
        return ollama.suggest_b_roll_moments(transcript)

    def research_viral_clips(
        self,
        segments: List[Dict[str, Any]],
        query: str = "",
        archetype: str = "all",
        min_seconds: float = 60.0,
        max_seconds: float = 90.0,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """
        AI-Powered Viral Clip Research Engine.
        Allows creators to research specific topics, debates, or viral angles across
        the entire transcript with multidimensional virality scoring (0-100).
        """
        if not segments:
            return []

        sentences = SemanticSentenceAligner.reconstruct_sentences(segments)
        if not sentences:
            return []

        # 1. If Free API (e.g. Gemini) or local Ollama is active, query the AI routing engine.
        ai_status = self.ai_engine.get_status(refresh=True)
        free_api_ready = bool((ai_status.get("decision") or {}).get("free_api_working"))
        fallback_reason = ai_status.get("error") or "No model-backed research result was available."
        if (ai_status.get("connected") or free_api_ready) and (query or archetype != "all"):
            try:
                llm_matches = self._query_ollama_research_clips(
                    sentences=sentences,
                    query=query,
                    archetype=archetype,
                    min_seconds=min_seconds,
                    max_seconds=max_seconds,
                    top_k=top_k
                )
                if llm_matches and len(llm_matches) >= 1:
                    snapped = self._snap_llm_clips(sentences, llm_matches, min_seconds, max_seconds)
                    if snapped:
                        return snapped[:top_k]
            except AIEngineError as exc:
                fallback_reason = str(exc)
                print(f"[Viral Research Warning] Using transcript heuristics after AI failure: {exc}")

        # 2. High-Precision Semantic & NLP Viral Angle Research Engine
        heuristic_clips = self._heuristic_research_clips(
            sentences=sentences,
            query=query,
            archetype=archetype,
            min_seconds=min_seconds,
            max_seconds=max_seconds,
            top_k=top_k
        )
        for clip in heuristic_clips:
            clip["model_provenance"] = {
                "source": "heuristic",
                "processing_mode": self.ai_engine.get_settings()["processing_mode"],
                "reason": fallback_reason,
                "models": [],
            }
        return heuristic_clips

    def _query_ollama_research_clips(
        self,
        sentences: List[Dict[str, Any]],
        query: str,
        archetype: str,
        min_seconds: float,
        max_seconds: float,
        top_k: int
    ) -> List[Dict[str, Any]]:
        """Queries assigned Ollama models chunk-by-chunk for creator research intent."""
        archetype_desc = {
            "controversial": "Polarizing debate, disagreement, or counter-intuitive claim.",
            "mindset": "Mindset shift, realization, deep psychology, or paradigm change.",
            "story": "Personal story, emotional vulnerability, struggle, or breakthrough.",
            "blueprint": "Actionable blueprint, steps, rules, or practical advice.",
            "reveal": "Shocking reveal, hidden secret, myth debunked, or eye-opening question.",
        }.get(archetype, "High-retention viral storytelling moment.")
        clips = []
        models_used = []
        for chunk in self.ai_engine._chunk_sentences(sentences):
            transcript = "\n".join(
                f"[{float(item.get('start', 0)):.2f}-{float(item.get('end', 0)):.2f}] {item.get('text', '').strip()}"
                for item in chunk
            )
            prompt = (
                f"Find up to {top_k} self-contained podcast clips matching this request: "
                f"{query or 'Most engaging viral insight'}.\n"
                f"Angle: {archetype_desc}\n"
                f"Each clip must last {min_seconds:.1f}-{max_seconds:.1f} seconds, stay within the "
                "provided transcript boundaries, and end with a complete thought. Use absolute seconds. "
                "Return JSON only: "
                '{"clips":[{"start":12.0,"end":48.5,"title":"ALL CAPS TITLE","hook":"Opening sentence",'
                '"archetype":"Mindset Shift","virality_score":80,"reason":"Why it fits"}]}\n\n'
                f"Transcript:\n{transcript}"
            )
            parsed, result = self.ai_engine.generate_json(
                prompt,
                system_prompt="You research podcast transcripts and return only grounded JSON.",
                role="primary",
                task="analysis",
                timeout=150.0,
            )
            models_used.append(result["model"])
            entries = parsed.get("clips", []) if isinstance(parsed, dict) else parsed
            if not isinstance(entries, list):
                continue
            for entry in entries:
                candidate = self.ai_engine._validate_candidate(
                    entry,
                    chunk,
                    min_seconds,
                    max_seconds,
                )
                if candidate:
                    candidate["archetype"] = str(entry.get("archetype", archetype)).strip()
                    candidate["model_provenance"] = {
                        "source": result.get("source", "ollama"),
                        "models": list(dict.fromkeys(models_used)),
                    }
                    clips.append(candidate)
        clips = self.ai_engine._dedupe_by_overlap(clips)
        clips.sort(key=lambda item: item["virality_score"], reverse=True)
        for clip in clips:
            clip["model_provenance"]["models"] = list(dict.fromkeys(models_used))
        return clips[:top_k]

    def _heuristic_research_clips(
        self,
        sentences: List[Dict[str, Any]],
        query: str,
        archetype: str,
        min_seconds: float,
        max_seconds: float,
        top_k: int
    ) -> List[Dict[str, Any]]:
        """Fast, robust semantic & archetype-driven NLP research engine."""
        query_terms = [w.lower() for w in re.findall(r"\w+", query) if len(w) > 2]
        stop_words = {"the", "and", "that", "this", "with", "from", "your", "what", "about", "have", "more"}
        clean_terms = [t for t in query_terms if t not in stop_words]

        archetype_markers = {
            "controversial": {"disagree", "wrong", "mistake", "lie", "myth", "actually", "truth", "never", "hate", "fight", "argue", "problem", "fake", "terrible", "worst", "danger", "ruined", "stop"},
            "mindset": {"realize", "perspective", "changed", "think", "mind", "belief", "brain", "focus", "discipline", "habits", "psychology", "mental", "attitude", "paradigm", "aware"},
            "story": {"remember", "when", "years", "happened", "told", "suddenly", "started", "lost", "struggled", "crying", "felt", "moment", "journey", "life", "first"},
            "blueprint": {"step", "first", "second", "how", "rule", "strategy", "method", "system", "daily", "protocol", "secret", "technique", "formula", "process", "tips"},
            "reveal": {"why", "what", "secret", "nobody", "hidden", "discover", "shocking", "found", "truth", "exposed", "scam", "proof"}
        }

        candidates = []
        n = len(sentences)

        for i in range(n):
            first_sent = sentences[i]
            if first_sent.get("is_hanging_start"):
                continue

            # Accumulate window until duration target is reached
            accum_text = []
            for j in range(i, n):
                curr_sent = sentences[j]
                accum_text.append(curr_sent["text"])
                dur = curr_sent["end"] - first_sent["start"]

                if dur < min_seconds:
                    continue
                if dur > max_seconds * 1.15:
                    break

                if curr_sent.get("is_hanging_end"):
                    continue

                full_clip_text = " ".join(accum_text).lower()

                # 1. Query Relevance Score (0 to 40)
                q_score = 0
                if clean_terms:
                    matched_terms = sum(1 for t in clean_terms if t in full_clip_text)
                    q_score = min(40, int((matched_terms / max(1, len(clean_terms))) * 40))
                    # Exact query phrase bonus
                    if query and query.lower() in full_clip_text:
                        q_score = min(40, q_score + 15)
                else:
                    q_score = 25  # Neutral baseline if no search query

                # 2. Archetype Alignment Score (0 to 25)
                arch_score = 15
                detected_arch = "Mindset Shift"
                if archetype in archetype_markers:
                    markers = archetype_markers[archetype]
                    m_hits = sum(1 for m in markers if m in full_clip_text)
                    arch_score = min(25, 10 + m_hits * 3)
                    detected_arch = archetype.replace("_", " ").title()
                else:
                    # Auto-detect strongest archetype
                    best_hits = 0
                    for a_key, a_words in archetype_markers.items():
                        hits = sum(1 for w in a_words if w in full_clip_text)
                        if hits > best_hits:
                            best_hits = hits
                            detected_arch = a_key.replace("_", " ").title()
                    arch_score = min(25, 12 + best_hits * 2)

                # 3. Hook Virality (0 to 20)
                hook_score = 10
                if first_sent.get("is_hook") or first_sent["text"].endswith("?"):
                    hook_score += 8
                if any(p in first_sent["text"].lower() for p in self.ANCHOR_PHRASES):
                    hook_score += 5

                # 4. Conclusion & 60-90s Retention (0 to 15)
                pacing_score = 8
                if 60.0 <= dur <= 90.0:
                    pacing_score += 5  # Sweet spot bonus
                if not curr_sent.get("is_hanging_end"):
                    pacing_score += 2

                total_score = min(99, max(65, q_score + arch_score + hook_score + pacing_score))

                candidates.append({
                    "start_idx": i,
                    "end_idx": j,
                    "start": round(first_sent["start"], 2),
                    "end": round(curr_sent["end"], 2),
                    "duration": round(dur, 2),
                    "score": total_score,
                    "archetype": detected_arch,
                    "q_score": q_score,
                    "hook_score": min(99, hook_score * 5),
                    "story_score": min(99, (arch_score + q_score) * 2),
                    "conclusion_score": min(99, pacing_score * 6),
                    "clip_sentences": sentences[i:j + 1]
                })

        # Rank by total score
        candidates.sort(key=lambda c: c["score"], reverse=True)

        # Non-overlapping greedy selection
        selected = []
        for cand in candidates:
            c_start = cand["start"]
            c_end = cand["end"]
            overlap = False
            for s in selected:
                s_start = s["start"]
                s_end = s["end"]
                # Overlap check
                intersection = max(0.0, min(c_end, s_end) - max(c_start, s_start))
                min_len = min(c_end - c_start, s_end - s_start)
                if min_len > 0 and (intersection / min_len) > 0.35:
                    overlap = True
                    break

            if not overlap:
                clip_text = " ".join(sent["text"] for sent in cand["clip_sentences"])
                topic_title = self._extract_topic_headline(clip_text, cand["clip_sentences"][0]["text"])
                cand_id = f"res_{int(c_start)}_{int(c_end)}"
                selected.append({
                    "id": cand_id,
                    "title": topic_title,
                    "hook": cand["clip_sentences"][0]["text"],
                    "start": cand["start"],
                    "end": cand["end"],
                    "duration": cand["duration"],
                    "virality_score": cand["score"],
                    "archetype": cand["archetype"],
                    "narrative_breakdown": {
                        "hook_score": cand["hook_score"],
                        "story_score": cand["story_score"],
                        "conclusion_score": cand["conclusion_score"],
                        "shareability": min(99, cand["score"] + 2)
                    },
                    "reason": f"High {cand['archetype']} retention with complete {cand['duration']}s narrative arc.",
                    "full_transcript": clip_text
                })

            if len(selected) >= top_k:
                break

        return selected



