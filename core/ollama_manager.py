import os
import json
import logging
import re
import threading
from typing import Dict, Any, List, Optional

from .ai_engine import AIEngineError, MultiModelAIEngine

logger = logging.getLogger("ClipForge.Ollama")

class OllamaManager:
    """Compatibility facade for older ClipForge features; inference is centralized in MultiModelAIEngine."""
    _instance: Optional["OllamaManager"] = None

    def __init__(self):
        self.engine = MultiModelAIEngine.get_instance()
        self._request_state = threading.local()

    @classmethod
    def get_instance(cls) -> "OllamaManager":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @property
    def base_url(self) -> str:
        return self.engine.get_settings()["base_url"]

    @base_url.setter
    def base_url(self, value: str) -> None:
        self.engine.update_settings({"base_url": value})

    @property
    def _active_model(self) -> str:
        return self.engine.get_settings()["model_assignments"]["primary"]

    @_active_model.setter
    def _active_model(self, value: str) -> None:
        settings = self.engine.get_settings()
        assignments = settings["model_assignments"]
        assignments["primary"] = value
        self.engine.update_settings({"model_assignments": assignments})

    @property
    def last_generation(self) -> Dict[str, Any]:
        return getattr(self._request_state, "last_generation", {})

    def get_status(self) -> Dict[str, Any]:
        """Returns live installed/running model and hardware status."""
        return self.engine.get_status()

    def check_connection(self) -> Dict[str, Any]:
        return self.get_status()

    def ensure_running(self) -> Dict[str, Any]:
        """Compatibility method: report service health without spawning a hidden Ollama process."""
        status = self.get_status()
        if not status.get("connected"):
            status["message"] = status.get("error") or "Ollama is offline. Start Ollama and retry."
        return status

    def generate(
        self,
        prompt: str,
        system_prompt: str = "",
        model: Optional[str] = None,
        timeout: float = 30.0,
        json_mode: bool = False,
        task: str = "copywriting",
    ) -> Optional[str]:
        try:
            result = self.engine.generate_text(
                prompt,
                system_prompt=system_prompt,
                model=model,
                timeout=timeout,
                json_mode=json_mode,
                task=task,
            )
            self._request_state.last_generation = result
            return result["text"]
        except AIEngineError as exc:
            self._request_state.last_generation = {
                "source": "heuristic",
                "model": None,
                "error": str(exc),
            }
            logger.warning("AI inference unavailable; caller may use its explicit offline fallback: %s", exc)
            return None

    @staticmethod
    def _parse_json_payload(raw_text: str) -> Any:
        clean = str(raw_text or "").strip()
        if "```" in clean:
            clean = re.sub(r"^```(?:json)?\s*", "", clean, flags=re.IGNORECASE)
            clean = re.sub(r"\s*```$", "", clean).strip()
        try:
            return json.loads(clean)
        except json.JSONDecodeError:
            # Extract first JSON object or array if model added framing text
            obj_start = clean.find("{")
            arr_start = clean.find("[")
            candidates = [i for i in (obj_start, arr_start) if i != -1]
            if candidates:
                start = min(candidates)
                end_char = "}" if clean[start] == "{" else "]"
                end = clean.rfind(end_char)
                if end > start:
                    return json.loads(clean[start:end + 1])
            raise

    @staticmethod
    def _sample_full_transcript(full_transcript: str, max_chars: int = 14000) -> str:
        """Sample across beginning, middle, and end so the AI sees the entire video."""
        cleaned = " ".join(str(full_transcript or "").split())
        if len(cleaned) <= max_chars:
            return cleaned
        part_len = max(1000, max_chars // 3)
        start_part = cleaned[:part_len]
        mid_pos = max(part_len, (len(cleaned) // 2) - (part_len // 2))
        mid_part = cleaned[mid_pos:mid_pos + part_len]
        end_part = cleaned[-part_len:]
        return f"[OPENING]\n{start_part}\n\n[MIDDLE]\n{mid_part}\n\n[ENDING]\n{end_part}"

    def _mark_heuristic_fallback(self, reason: str) -> None:
        self._request_state.last_generation = {
            **self.last_generation,
            "source": "heuristic",
            "model": None,
            "error": reason,
        }

    def summarize_podcast(self, full_transcript: str, duration: float) -> Dict[str, Any]:
        """
        Generates an executive podcast summary, main topic, key takeaways, and topic map.
        Uses active AI routing (Gemini Free API or local Ollama) with built-in NLP fallback.
        """
        sampled_transcript = self._sample_full_transcript(full_transcript, max_chars=24000)
        prompt = (
            f"You are an elite podcast producer and short-form video strategist.\n"
            f"Analyze this full video transcript (duration: {duration/60.0:.1f} minutes) and explain clearly what the video is about.\n\n"
            f"Full transcript sample:\n{sampled_transcript}\n\n"
            f"Respond with ONLY a valid JSON object matching this exact schema:\n"
            f"{{\n"
            f'  "main_topic": "A clear 4-10 word plain-English title describing what the entire video is about",\n'
            f'  "overview": "A concise 2-3 sentence executive synopsis of the central discussion and key subject.",\n'
            f'  "key_takeaways": ["Takeaway 1", "Takeaway 2", "Takeaway 3", "Takeaway 4"],\n'
            f'  "chapters": [\n'
            f'    {{"title": "Punchy Topic Name", "start_pct": 0.05, "summary": "What is covered in this section", "energy": 94}},\n'
            f'    {{"title": "Second Topic Name", "start_pct": 0.35, "summary": "What is covered in this section", "energy": 97}}\n'
            f'  ],\n'
            f'  "notable_quotes": ["Quote 1", "Quote 2"]\n'
            f"}}"
        )

        llm_resp = self.generate(
            prompt=prompt,
            system_prompt="You are a JSON-only API that summarizes full videos into clear topic briefs.",
            timeout=45.0,
            json_mode=True,
            task="analysis",
        )

        if llm_resp:
            try:
                parsed = self._parse_json_payload(llm_resp)
                if isinstance(parsed, dict) and "overview" in parsed and "key_takeaways" in parsed:
                    takeaways = parsed.get("key_takeaways")
                    if not isinstance(takeaways, list):
                        takeaways = []
                    fallback_takeaways = [
                        "Prioritize the primary constraint before trying to scale.",
                        "Use clear examples and personal stakes to keep the audience engaged.",
                        "Turn the key lesson into one concrete action.",
                        "Remember the conclusion while applying the discussion to real decisions."
                    ]
                    parsed["key_takeaways"] = [
                        str(t).strip()
                        for t in takeaways
                        if isinstance(t, (str, dict)) and str(t).strip()
                    ]
                    while len(parsed["key_takeaways"]) < 3:
                        parsed["key_takeaways"].append(
                            fallback_takeaways[len(parsed["key_takeaways"])]
                        )
                    if len(parsed["key_takeaways"]) > 4:
                        parsed["key_takeaways"] = parsed["key_takeaways"][:4]
                    if not str(parsed.get("main_topic", "")).strip():
                        parsed["main_topic"] = str(parsed["overview"]).split(".")[0].strip()[:80]
                    # Map start_pct to absolute timestamps
                    chapters = parsed.get("chapters", [])
                    for ch in chapters:
                        pct = float(ch.get("start_pct", 0.0) or 0.0)
                        ch["start"] = round(pct * duration, 1)
                        ch["end"] = round(min(duration, (pct + 0.25) * duration), 1)
                        ch["duration"] = round(ch["end"] - ch["start"], 1)
                    parsed["source"] = self.last_generation.get("source", "ollama")
                    parsed["model"] = self.last_generation.get("model")
                    return parsed
            except Exception:
                pass

        self._mark_heuristic_fallback("Model response did not contain a valid podcast summary.")
        # Built-in Heuristic Fallback
        return self._heuristic_podcast_summary(full_transcript, duration)

    @staticmethod
    def _clean_hook_candidate(raw_hook: Any) -> str:
        hook = " ".join(str(raw_hook or "").split()).strip(" \t\r\n\"'""''")
        # Strip accidental hashtags or leading bullet markers
        hook = re.sub(r"^(?:[-*•\d.)]+\s+)+", "", hook).strip()
        hook = re.sub(r"#\w+", "", hook).strip()
        return " ".join(hook.split())

    def _parse_hook_candidates(
        self,
        raw_resp: str,
        *,
        min_words: int = 6,
        max_words: int = 28,
        max_chars: int = 220,
        min_score: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        parsed = self._parse_json_payload(raw_resp)
        if isinstance(parsed, dict):
            for key in ("hooks", "titles", "captions", "options", "candidates"):
                if isinstance(parsed.get(key), list):
                    parsed = parsed[key]
                    break
        if not isinstance(parsed, list):
            return []

        normalized: List[Dict[str, Any]] = []
        seen = set()
        for item in parsed[:12]:
            if not isinstance(item, dict):
                continue
            hook = self._clean_hook_candidate(item.get("hook") or item.get("title") or item.get("caption"))
            word_count = len(hook.split())
            normalized_hook = hook.casefold()
            if not (min_words <= word_count <= max_words and len(hook) <= max_chars and normalized_hook not in seen):
                continue
            raw_score = item.get("score")
            has_explicit_score = raw_score is not None
            try:
                score = max(0, min(100, int(float(raw_score)))) if has_explicit_score else 96
            except (TypeError, ValueError):
                score = 96
                has_explicit_score = False
            seen.add(normalized_hook)
            entry: Dict[str, Any] = {
                "type": str(item.get("type", "Humanized Hook")).strip()[:32],
                "hook": hook,
                "style": str(item.get("style", "curiosity")).strip()[:24],
                "score": score,
                "_explicit_score": has_explicit_score,
            }
            if item.get("topic_clarity"):
                entry["topic_clarity"] = str(item["topic_clarity"]).strip()[:160]
            if item.get("reason"):
                entry["reason"] = str(item["reason"]).strip()[:220]
            normalized.append(entry)

        if min_score is not None:
            above = [item for item in normalized if item["score"] >= min_score]
            if above:
                normalized = above

        normalized.sort(key=lambda item: item["score"], reverse=True)
        return normalized

    @staticmethod
    def _extract_transcript_sentences(transcript: str, max_items: int = 8) -> List[str]:
        cleaned = " ".join(str(transcript or "").split())
        if not cleaned:
            return []
        sentences = [
            s.strip()
            for s in re.split(r"(?<=[.!?])\s+", cleaned)
            if len(s.strip().split()) >= 5
        ]
        return sentences[:max_items]

    @staticmethod
    def _is_explanatory_top_caption(candidate: Dict[str, Any]) -> bool:
        caption = str(candidate.get("hook") or "").strip()
        word_count = len(caption.split())
        return 3 <= word_count <= 10 and len(caption) <= 64

    @classmethod
    def _build_explanatory_top_caption(cls, transcript: str, topic: str = "") -> str:
        """Offline fallback: condense the topic into a short, readable on-screen title."""
        topic_label = " ".join(str(topic or "").split()).strip(" .:-")
        if topic_label:
            # Prefer the clause before a colon: it is already the headline.
            head = re.split(r"\s*[:\u2014]\s*|\s+-\s+", topic_label, maxsplit=1)[0].strip(" .:,-")
            if 2 <= len(head.split()) <= 10 and len(head) <= 64:
                return head
            # Too long: drop a trailing explanatory clause, then trim to a title.
            head = re.split(r"(?<=[a-z])[,;]\s", head, maxsplit=1)[0].strip(" .:,-")
            if 2 <= len(head.split()) <= 10 and len(head) <= 64:
                return head
            words = head.split()[:8]
            condensed = " ".join(words).rstrip(" ,;:-")
            if len(condensed.split()) >= 2:
                return condensed

        sentences = cls._extract_transcript_sentences(transcript, max_items=1)
        if sentences:
            first = sentences[0].split()[:8]
            condensed = " ".join(first).rstrip(" ,;:-")
            if len(condensed.split()) >= 2:
                return condensed
        return topic_label or "Key insight"

    def generate_viral_hooks(
        self,
        transcript: str,
        topic_title: str = "",
        video_context: str = "",
        min_score: int = 95,
    ) -> List[Dict[str, Any]]:
        """
        Generates up to 10 humanized, explanatory, transcript-grounded top-of-video captions
        after analyzing the full clip transcript and every minor detail (target score 95+/100).
        Uses the active AI model (Gemini Free API or local Ollama), with explicit offline fallback.
        """
        clean_transcript = " ".join(str(transcript or "").split())
        clean_topic = " ".join(str(topic_title or "").split())[:300]
        clean_context = " ".join(str(video_context or "").split())[:4000]
        context_block = f"Full video context (what the whole video is about): {clean_context}\n" if clean_context else ""
        prompt = (
            "You are an expert human short-form video editor and editorial title strategist.\n"
            "This is a video clip extracted from a longer video. First, carefully read and analyze the ENTIRE "
            "clip transcript below, catching every minor detail, mechanism, example, number, and contrast.\n"
            "Then write humanized, natural, engaging top-of-video captions. Each caption is a TITLE that sits above "
            "a 9:16 short. A viewer must be able to read it in about one second, so it must be short and unmistakable.\n"
            "Hard limits: 3-8 words, at most 50 characters. Name the concrete subject and imply a payoff. "
            "Prefer a specific claim over a vague topic label. No colon-and-explanation paragraphs, no commas, "
            "no ending period. Use the full clip transcript as the source of truth and the full video context to keep "
            "the subject crystal clear. Make every option specific to the clip's actual idea, mechanism, contrast, or "
            "story detail. Correct an obvious speech-to-text spelling error only when the intended term is unambiguous.\n"
            f"Create 10 genuinely different options that each score {min_score}-99 out of 100 on clarity, specificity, "
            "human tone, and viewer retention. Write naturally in mixed case, not like a template.\n"
            "Do not invent statistics, outcomes, risks, diagnoses, or advice. Avoid generic clickbait "
            "such as '99%', 'nobody talks about this', 'changes everything', and unsupported urgency. "
            "Use a warning only when the clip itself supports one. No emojis, quotation marks, or hashtags.\n\n"
            f"{context_block}"
            f"Clip topic: {clean_topic or 'Podcast highlight'}\n"
            f"Full clip transcript:\n{clean_transcript}\n\n"
            "Return exactly 10 objects with distinct angles. Respond with ONLY a valid JSON array matching this schema:\n"
            "[\n"
            '  {"type": "Explainer", "hook": "3-8 word title naming the subject and payoff", "style": "explainer", "score": 98, "reason": "Why a viewer instantly grasps the subject"},\n'
            '  {"type": "Curiosity", "hook": "3-8 word title that opens a specific loop", "style": "curiosity", "score": 97, "reason": "Open loop + subject clarity"},\n'
            '  {"type": "Contrast", "hook": "3-8 word supported contrast", "style": "contrast", "score": 96, "reason": "Clear contrast hook"},\n'
            '  {"type": "Question", "hook": "3-8 word question the clip answers", "style": "question", "score": 96, "reason": "Direct subject question"},\n'
            '  {"type": "Key Detail", "hook": "3-8 word concrete detail", "style": "detail", "score": 96, "reason": "Concrete specificity"},\n'
            '  {"type": "Mechanism", "hook": "3-8 word how-it-works title", "style": "mechanism", "score": 97, "reason": "Mechanism clarity"},\n'
            '  {"type": "Misconception", "hook": "3-8 word misconception title", "style": "misconception", "score": 98, "reason": "Challenges assumption"},\n'
            '  {"type": "Specific Example", "hook": "3-8 word concrete example", "style": "example", "score": 95, "reason": "Relatable example"},\n'
            '  {"type": "Perspective", "hook": "3-8 word reframe of the topic", "style": "perspective", "score": 96, "reason": "Fresh framing"},\n'
            '  {"type": "Takeaway", "hook": "3-8 word clear payoff", "style": "takeaway", "score": 95, "reason": "Clear payoff"}\n'
            "]"
        )

        resp = self.generate(
            prompt=prompt,
            system_prompt="You are a JSON-only API that analyzes full clip transcripts and writes engaging, explanatory top captions scoring 95+.",
            timeout=50.0,
            json_mode=True,
        )
        if resp:
            try:
                normalized = self._parse_hook_candidates(
                    resp, min_words=3, max_words=10, max_chars=64, min_score=None
                )
                normalized = [item for item in normalized if self._is_explanatory_top_caption(item)]
                if normalized:
                    for item in normalized:
                        item.pop("_explicit_score", None)
                    return normalized
            except Exception:
                pass

        self._mark_heuristic_fallback("Model response did not contain valid explanatory hook JSON.")
        fallback_caption = self._build_explanatory_top_caption(clean_transcript, topic=clean_topic)
        if not fallback_caption:
            return []
        return [{
            "type": "Explainer",
            "hook": fallback_caption,
            "style": "explainer",
            "score": 90,
            "reason": "Built from the clip transcript because AI caption generation was unavailable.",
        }]

    def select_best_humanized_top_title(
        self,
        clip_transcript: str,
        topic_title: str = "",
        hook: str = "",
        video_context: str = "",
        min_score: int = 95,
    ) -> Dict[str, Any]:
        """
        Analyzes the entire clip transcript and full-video context, then selects a clear,
        engaging top caption that explains the clip rather than reducing it to a short hook.
        """
        clean_transcript = " ".join(str(clip_transcript or "").split())
        clean_topic = " ".join(str(topic_title or "").split())[:300]
        clean_hook = " ".join(str(hook or "").split())[:400]
        clean_context = " ".join(str(video_context or "").split())[:4000]

        prompt = (
            "You are an elite short-form video editor writing the single top-of-video caption that sits above a 9:16 short.\n"
            "Read the COMPLETE clip transcript below before writing. Track the speaker's actual point, "
            "specific examples, mechanisms, numbers, cause-and-effect, and contrasts.\n"
            "Write 6 distinct top-of-video captions in the style of top TikTok creators. Each caption is a scroll-stopping "
            "TITLE, not a summary: it must be short enough to read in about one second. Hard limits: 4-9 words, at most 56 characters. "
            "Use one proven pattern per caption: a curiosity gap (the answer is in the clip), a bold specific claim, "
            "a number or stake from the transcript, a direct 'you' question, or a surprising contrast. "
            "It must name the concrete subject so a viewer instantly knows what the clip is about. "
            "No colon-and-explanation paragraphs, no commas, no periods at the end. Natural mixed-case, no emojis, quotes, or hashtags. "
            "Do not invent facts, numbers, outcomes, advice, or claims absent from the transcript.\n\n"
            f"Full video context: {clean_context or clean_topic or 'Podcast episode'}\n"
            f"Clip draft topic: {clean_topic or 'Highlight'}\n"
            f"Editor draft hook: {clean_hook or 'N/A'}\n"
            f"Full clip transcript:\n{clean_transcript}\n\n"
            "Return ONLY a JSON object with this exact schema:\n"
            "{\n"
            '  "topic_label": "Clear 2-5 word subject name",\n'
            '  "transcript_details_found": ["Specific detail 1 from transcript", "Specific detail 2", "Specific detail 3"],\n'
            '  "analysis_summary": "1-2 clear sentences summarizing what the speaker explains in this clip.",\n'
            '  "best_index": 0,\n'
            '  "candidates": [\n'
            '    {"type": "Explainer", "hook": "3-8 word title naming the subject and the payoff", "style": "explainer", "score": 98, "reason": "Specific detail and clear topic"},\n'
            '    {"type": "Curiosity", "hook": "3-8 word title that opens a specific loop", "style": "curiosity", "score": 97, "reason": "Specific open loop and clear topic"}\n'
            "  ]\n"
            "}"
        )

        candidates: List[Dict[str, Any]] = []
        draft_candidates: List[Dict[str, Any]] = []
        topic_label = ""
        analysis_summary = ""
        key_details: List[str] = []
        source = "heuristic"
        model_name: Optional[str] = None

        resp = self.generate(
            prompt=prompt,
            system_prompt="You are a JSON-only API that deeply analyzes full clip transcripts and writes engaging, explanatory 95+ video top captions.",
            timeout=50.0,
            json_mode=True,
        )
        if resp:
            source = self.last_generation.get("source", "ollama")
            model_name = self.last_generation.get("model")
            try:
                parsed_obj = self._parse_json_payload(resp)
                if isinstance(parsed_obj, dict):
                    topic_label = " ".join(str(parsed_obj.get("topic_label", "")).split())[:80]
                    analysis_summary = " ".join(str(parsed_obj.get("analysis_summary", "")).split())[:500]
                    raw_details = parsed_obj.get("transcript_details_found")
                    if isinstance(raw_details, list):
                        key_details = [
                            " ".join(str(d).split())[:220]
                            for d in raw_details
                            if isinstance(d, str) and d.strip()
                        ][:6]
                draft_candidates = self._parse_hook_candidates(
                    resp, min_words=3, max_words=10, max_chars=64, min_score=None
                )
                candidates = [item for item in draft_candidates if self._is_explanatory_top_caption(item)]
            except Exception:
                candidates = []

        needs_refinement = not candidates or max(c["score"] for c in candidates) < min_score
        if resp and source != "heuristic" and needs_refinement:
            weak_examples = "; ".join(
                f'"{c["hook"]}" ({c["score"]})' for c in draft_candidates[:4]
            ) or "The response did not contain a usable explanatory caption."
            refine_prompt = (
                f"These draft captions are too long, unclear, or scored below {min_score}/100: {weak_examples}\n"
                "Rewrite them as top-of-video TITLES a viewer can read in about one second. "
                "Hard limits: 3-8 words, at most 50 characters. Name the concrete subject and imply a payoff. "
                "No colon-and-explanation paragraphs, no commas, no ending period. "
                f"Natural mixed-case, grounded in transcript details, and worthy of {min_score}-99/100.\n"
                f"Full video context: {clean_context or clean_topic}\n"
                f"Full clip transcript:\n{clean_transcript}\n"
                'Return JSON only: {"topic_label":"2-5 word topic","analysis_summary":"...","transcript_details_found":["..."],"candidates":[{"type":"Explainer","hook":"3-8 word title","style":"explainer","score":97,"reason":"..."}]}'
            )
            refined_resp = self.generate(
                prompt=refine_prompt,
                system_prompt="You are a JSON-only API that elevates short-form video top captions to 95+ clarity, explanatory depth, and engagement.",
                timeout=50.0,
                json_mode=True,
            )
            if refined_resp:
                try:
                    refined_obj = self._parse_json_payload(refined_resp)
                    if isinstance(refined_obj, dict):
                        if not topic_label:
                            topic_label = " ".join(str(refined_obj.get("topic_label", "")).split())[:80]
                        if not analysis_summary and refined_obj.get("analysis_summary"):
                            analysis_summary = " ".join(str(refined_obj.get("analysis_summary", "")).split())[:500]
                        if not key_details and isinstance(refined_obj.get("transcript_details_found"), list):
                            key_details = [
                                " ".join(str(d).split())[:220]
                                for d in refined_obj["transcript_details_found"]
                                if isinstance(d, str) and d.strip()
                            ][:6]
                    refined_candidates = self._parse_hook_candidates(
                        refined_resp, min_words=3, max_words=10, max_chars=64, min_score=None
                    )
                    if refined_candidates:
                        valid_refined = [
                            item for item in refined_candidates if self._is_explanatory_top_caption(item)
                        ]
                        if valid_refined:
                            candidates = valid_refined
                            source = self.last_generation.get("source", source)
                            model_name = self.last_generation.get("model") or model_name
                except Exception:
                    pass

        if candidates:
            above_threshold = [c for c in candidates if c["score"] >= min_score]
            ranked = above_threshold if above_threshold else candidates
            ranked.sort(key=lambda item: item["score"], reverse=True)
            for item in ranked:
                item.pop("_explicit_score", None)
            best = ranked[0]
            return {
                "selected_title": best["hook"],
                "score": best["score"],
                "topic_label": topic_label or clean_topic,
                "analysis_summary": analysis_summary,
                "key_details": key_details,
                "candidates": ranked,
                "source": source,
                "model": model_name,
                "reason": best.get("reason", "Selected highest-scoring humanized AI title."),
            }

        # Keep offline captions grounded in the clip instead of substituting a generic short hook.
        fallback_caption = self._build_explanatory_top_caption(
            clean_transcript,
            topic=topic_label or clean_topic or clean_hook,
        )
        best_fb = {
            "type": "Explainer",
            "hook": fallback_caption or clean_topic or clean_hook or "Key Insight From This Discussion",
            "style": "explainer",
            "score": 90,
            "reason": "Built from the clip transcript because AI caption generation was unavailable.",
        }
        fallback_hooks = [best_fb]
        return {
            "selected_title": best_fb["hook"],
            "score": int(best_fb.get("score", 90)),
            "topic_label": clean_topic,
            "analysis_summary": analysis_summary,
            "key_details": key_details,
            "candidates": fallback_hooks,
            "source": self.last_generation.get("source", "heuristic"),
            "model": self.last_generation.get("model"),
            "reason": self.last_generation.get("error") or "Used offline topic fallback.",
        }

    def translate_transcript(self, transcript: str, target_lang: str = "es") -> Dict[str, Any]:
        """
        Translates transcript text into target language (es, fr, de, hi, pt, it, ja)
        using local Ollama LLM, with fallback.
        """
        lang_names = {
            "es": "Spanish",
            "fr": "French",
            "de": "German",
            "hi": "Hindi",
            "pt": "Portuguese",
            "it": "Italian",
            "ja": "Japanese",
            "ar": "Arabic"
        }
        target_name = lang_names.get(target_lang.lower(), target_lang)

        prompt = (
            f"Translate this podcast clip transcript into fluent, natural {target_name} suitable for video captions.\n"
            f"Preserve conversational tone and punchiness.\n\n"
            f"Transcript:\n{transcript[:1500]}\n\n"
            f"Respond with ONLY a valid JSON object matching:\n"
            f'{{"translated_text": "Translated transcript here", "language": "{target_name}", "suggested_title": "Translated hook title"}}\n'
        )

        resp = self.generate(prompt=prompt, system_prompt="You are an expert multilingual video translator.", timeout=20.0)
        if resp:
            try:
                clean = resp.replace("```json", "").replace("```", "").strip()
                parsed = json.loads(clean)
                if "translated_text" in parsed:
                    parsed["language"] = target_name
                    if not str(parsed.get("suggested_title", "")).strip():
                        parsed["suggested_title"] = f"[{target_lang.upper()}] {parsed['translated_text'][:30]}..."
                    return parsed
            except Exception:
                pass

        self._mark_heuristic_fallback("Model response did not contain a valid translation object.")
        return {
            "translated_text": transcript,
            "language": target_name,
            "suggested_title": f"[{target_name[:2].upper()}] {transcript[:30]}..."
        }

    def suggest_b_roll_moments(self, transcript: str) -> List[Dict[str, Any]]:
        """
        Scans clip speech to suggest visual B-roll clips, stickers, and sound effects
        to maximize viewer retention.
        """
        suggestions = []
        lower = transcript.lower()

        cues = [
            ({"money", "wealth", "cash", "million", "dollar", "profit", "income"}, "B-ROLL: Cash Stacks & Stock Chart", "SFX: Cash Register Ding 💰", "money stock market chart 4k"),
            ({"secret", "mistake", "wrong", "danger", "warning", "fail", "costly"}, "B-ROLL: Dramatic Warning Flash", "SFX: Deep Bass Drop / Record Scratch ⚠️", "caution warning sign dark cinematic"),
            ({"growth", "scale", "launch", "fast", "huge", "win", "10x"}, "B-ROLL: Rocket Launch / High Speed City", "SFX: Whoosh / Sonic Boom 🚀", "rocket launch cinematic timelapse"),
            ({"think", "brain", "idea", "realize", "smart", "psychology", "mind"}, "B-ROLL: 3D Neural Synapses Firing", "SFX: Lightbulb Ping 💡", "brain neural network glowing"),
            ({"stop", "never", "ruin", "crisis", "worst", "quit"}, "B-ROLL: Stop Sign / Red Screen Flash", "SFX: Error Buzzer 🛑", "red stop alert cinematic overlay"),
            ({"body", "workout", "muscle", "health", "diet", "gym"}, "B-ROLL: High-Intensity Workout", "SFX: Heartbeat Thump 🫀", "gym athlete heavy training cinematic")
        ]

        for word_set, b_roll, sfx, search_query in cues:
            matched = [w for w in word_set if w in lower]
            if matched:
                suggestions.append({
                    "trigger_words": matched,
                    "b_roll_suggestion": b_roll,
                    "sfx_cue": sfx,
                    "stock_search_query": search_query,
                    "overlay_motion": "zoom_in" if "Launch" in b_roll or "Cash" in b_roll else "slow_pan"
                })

        return suggestions[:4]

    def ai_edit_copilot(self, clip_data: Dict[str, Any], instruction: str) -> Dict[str, Any]:
        """
        AI Natural Language Video Edit Copilot.
        Allows creators to command the AI editor in plain English:
        - "Make the hook punchier and focus on money"
        - "Change subtitle style to MrBeast and boost virality"
        - "Add high-converting controversy"
        Returns structured edits ready to be applied instantly.
        """
        curr_title = str(clip_data.get("title", "")).strip()
        curr_hook = str(clip_data.get("hook", "")).strip()
        transcript = self._sample_full_transcript(clip_data.get("full_transcript", curr_hook), max_chars=12000)

        # 1. Try local Ollama if connected
        prompt = f"""You are an elite AI Video Editor and Short-Form Director.
Creator Instruction: "{instruction}"

Current Clip State:
- Title / Headline: {curr_title}
- Opening Hook: {curr_hook}
- Transcript snippet: {transcript}

Based on the creator's instruction, optimize this clip for maximum TikTok/Reels retention and viral CTR.
Respond with ONLY a raw JSON object matching this schema:
{{
  "updated_title": "PUNCHY 6 TO 12 WORD TOPIC HEADLINE IN ALL CAPS",
  "updated_hook": "Refined opening spoken hook sentence...",
  "suggested_subtitle_style": "hormozi",
  "suggested_layout": "fit_canvas",
  "headline_white": "LINE 1 WHITE WORDS",
  "headline_yellow": "LINE 2 YELLOW PUNCH WORDS",
  "hashtags": ["#podcast", "#viral", "#growth", "#motivation", "#mindset"],
  "explanation": "Why this edit boosts retention and viral distribution."
}}
"""
        resp = self.generate(
            prompt=prompt,
            system_prompt="You are an expert short-form video editor that outputs raw JSON.",
            timeout=35.0,
            json_mode=True,
        )
        if resp:
            try:
                data = self._parse_json_payload(resp)
                if isinstance(data, dict) and data.get("updated_title"):
                    suggested_style = str(data.get("suggested_subtitle_style", "hormozi"))
                    ins_l = instruction.lower()
                    if any(w in ins_l for w in ["mrbeast", "hype", "energy", "fast"]):
                        suggested_style = "hype"
                    elif any(w in ins_l for w in ["cyber", "neon", "glow", "tech"]):
                        suggested_style = "neon_glow"
                    elif any(w in ins_l for w in ["clean", "amber", "editorial", "minimal"]):
                        suggested_style = "clean"

                    updated_title = str(data.get("updated_title")).upper().strip()
                    if any(w in ins_l for w in ["money", "wealth", "income"]):
                        if not any(w in updated_title for w in ["WEALTH", "MONEY", "INCOME"]):
                            updated_title = f"HOW TO BUILD WEALTH AND STOP {updated_title}"

                    return {
                        "updated_title": updated_title,
                        "updated_hook": str(data.get("updated_hook", curr_hook)).strip(),
                        "suggested_subtitle_style": suggested_style,
                        "suggested_layout": str(data.get("suggested_layout", "fit_canvas")),
                        "headline_white": str(data.get("headline_white", "THE REAL REASON")).upper(),
                        "headline_yellow": str(data.get("headline_yellow", "99% FAIL")).upper(),
                        "hashtags": data.get("hashtags", ["#viral", "#podcast", "#shorts"]),
                        "explanation": str(data.get("explanation", "AI optimized hook and pacing for high retention."))
                    }
            except Exception:
                pass

        self._mark_heuristic_fallback("Model response did not contain valid edit suggestions.")
        # 2. Robust NLP Heuristic Fallback
        ins_lower = instruction.lower()
        new_title = curr_title
        new_hook = curr_hook
        suggested_style = "hormozi"
        suggested_layout = clip_data.get("layout_mode", "fit_canvas")

        if any(w in ins_lower for w in ["mrbeast", "hype", "energy", "fast"]):
            suggested_style = "hype"
        elif any(w in ins_lower for w in ["cyber", "neon", "glow", "tech"]):
            suggested_style = "neon_glow"
        elif any(w in ins_lower for w in ["clean", "amber", "editorial", "minimal"]):
            suggested_style = "clean"

        if "controversy" in ins_lower or "warning" in ins_lower:
            new_title = f"WHY 99% OF PEOPLE ARE COMPLETELY WRONG ABOUT {curr_title.split(':')[-1].strip()}"
        elif "money" in ins_lower or "wealth" in ins_lower:
            new_title = f"HOW TO BUILD WEALTH AND 10X YOUR INCOME IN 2024"
        elif "punchy" in ins_lower or "hook" in ins_lower:
            new_title = f"THE REAL REASON NOBODY TALKS ABOUT {curr_title.split(':')[-1].strip()}"
        else:
            new_title = f"THE UNTOLD TRUTH ABOUT {curr_title.split(':')[-1].strip()}"

        words = new_title.split()
        half = max(1, len(words) // 2)
        hw = " ".join(words[:half])
        hy = " ".join(words[half:])

        return {
            "updated_title": new_title.upper(),
            "updated_hook": new_hook,
            "suggested_subtitle_style": suggested_style,
            "suggested_layout": suggested_layout,
            "headline_white": hw,
            "headline_yellow": hy,
            "hashtags": ["#podcast", "#mindset", "#success", "#viral", "#tiktoktips"],
            "explanation": f"Applied '{instruction}' optimization: updated headline, two-tone color highlights, and tuned subtitle pacing."
        }

    def generate_social_distribution_kit(
        self,
        transcript: str,
        title: str = "",
        hook: str = "",
        video_context: str = "",
    ) -> Dict[str, Any]:
        """
        Generates platform-tailored social copy for TikTok, Instagram Reels, and YouTube Shorts,
        grounded in the clip transcript and full-video topic context.
        """
        clean_title = (title or "Viral Podcast Insight").strip()
        clean_hook = (hook or transcript[:120]).strip()
        clean_context = " ".join(str(video_context or "").split())[:3000]
        clean_transcript = self._sample_full_transcript(transcript, max_chars=12000)
        context_line = f"Full video context: {clean_context}\n" if clean_context else ""

        prompt = f"""You are a master social media manager distributing viral short-form clips.
{context_line}Title: {clean_title}
Hook: {clean_hook}
Full Clip Transcript: {clean_transcript}

Generate a complete, humanized, high-converting social publishing kit for TikTok, Instagram Reels, and YouTube Shorts.
Make sure every caption, title, and keyword clearly reflects what this clip is actually about. Avoid generic clickbait.
Respond ONLY with a JSON object matching this schema:
{{
  "topic_keyword": "Concise 2-4 word topic",
  "titles": [
    {{"type": "Curiosity Hook", "text": "Humanized curiosity title"}},
    {{"type": "Clear Explainer", "text": "Topic-clear humanized title"}},
    {{"type": "Key Takeaway", "text": "Actionable takeaway title"}}
  ],
  "description": "Concise 2-sentence humanized summary + question for comments",
  "tiktok": {{
    "caption": "Catchy first 2 lines with curiosity gap...",
    "seo_keywords": ["keyword 1", "keyword 2", "keyword 3"],
    "hashtags": ["#podcast", "#viral", "#foryou"],
    "pinned_comment": "Question to spark comment debates..."
  }},
  "instagram": {{
    "caption": "Punchy hook + bullet points + Call to Action...",
    "carousel_points": ["1. Key insight", "2. What to avoid", "3. Action step"],
    "call_to_action": "Save this reel for later 📌",
    "hashtags": ["#reels", "#growth", "#explorepage"]
  }},
  "youtube_shorts": {{
    "title": "Humanized title with #Shorts",
    "description": "Engaging description grounded in the clip...",
    "tags": ["Shorts", "podcast", "topic"]
  }},
  "best_posting_times": ["12:30 PM EST", "6:45 PM EST", "9:15 PM EST"]
}}
"""
        resp = self.generate(
            prompt=prompt,
            system_prompt="You are a JSON-only API that outputs humanized social media distribution kits.",
            timeout=40.0,
            json_mode=True,
        )
        if resp:
            try:
                data = self._parse_json_payload(resp)
                if isinstance(data, dict) and data.get("tiktok") and data.get("instagram"):
                    data["source"] = self.last_generation.get("source", "ollama")
                    data["model"] = self.last_generation.get("model")
                    return data
            except Exception:
                pass

        self._mark_heuristic_fallback("Model response did not contain a valid social-kit object.")
        # 2. Heuristic fallback
        return {
            "source": "heuristic",
            "tiktok": {
                "caption": f"{clean_title}\n\n{clean_hook}",
                "seo_keywords": [clean_title.lower(), "podcast clips", "key insight", "discussion"],
                "hashtags": ["#podcast", "#viral", "#foryou", "#shorts", "#insights"],
                "pinned_comment": "What stood out to you most in this clip?"
            },
            "instagram": {
                "caption": f"\"{clean_hook}\"\n\n{clean_title}\n\nSave this for when you need a reminder 📌",
                "carousel_points": [
                    f"1. Key context on {clean_title.lower()}",
                    "2. What most people overlook",
                    "3. Main takeaway from the discussion"
                ],
                "call_to_action": "Share this with someone who needs to hear it today ↗️",
                "hashtags": ["#reels", "#podcast", "#insights", "#shorts", "#explorepage"]
            },
            "youtube_shorts": {
                "title": f"{clean_title} #Shorts",
                "description": f"\"{clean_hook}\"\n\n#Shorts #Podcast",
                "tags": ["Shorts", "podcast clips", "interview", clean_title.lower()]
            },
            "best_posting_times": ["12:00 PM EST", "5:30 PM EST", "8:15 PM EST"]
        }

    def _heuristic_podcast_summary(self, transcript: str, duration: float) -> Dict[str, Any]:
        """Deterministic offline fallback summary generator."""
        words = transcript.split()
        sample_len = min(len(words), 40)
        intro_sample = " ".join(words[:sample_len]) if words else "Podcast discussion"

        return {
            "source": "built-in",
            "model": "heuristic",
            "main_topic": "Podcast Discussion & Key Highlights",
            "overview": (
                f"This conversation explores high-impact insights and actionable strategies. "
                f"The discussion opens with \"{intro_sample}...\" and covers key mental models, "
                f"common misconceptions, and tactical principles for execution."
            ),
            "key_takeaways": [
                "Focus on core leverage points before attempting to scale widely.",
                "Attention and clear communication are the most valuable distribution assets.",
                "Consistency in execution beats sporadic intensity every single time.",
                "Understanding the narrative arc keeps audience engagement at peak retention."
            ],
            "chapters": [
                {
                    "title": "Opening Insight & Core Premise",
                    "start": 0.0,
                    "end": round(min(duration, 45.0), 1),
                    "duration": round(min(duration, 45.0), 1),
                    "summary": "Establishes the problem statement and foundational premise.",
                    "energy": 94
                },
                {
                    "title": "Deep Dive & Strategic Breakdown",
                    "start": round(duration * 0.3, 1),
                    "end": round(min(duration, duration * 0.3 + 50.0), 1),
                    "duration": 50.0,
                    "summary": "Analyzes the primary bottlenecks and structural lessons learned.",
                    "energy": 97
                },
                {
                    "title": "Actionable Takeaways & Conclusion",
                    "start": round(max(0.0, duration - 60.0), 1),
                    "end": round(duration, 1),
                    "duration": 60.0,
                    "summary": "Synthesizes the key actionable takeaways for immediate execution.",
                    "energy": 95
                }
            ],
            "notable_quotes": [
                "Consistency beats intensity every single time.",
                "Focus on the bottleneck before scaling the system."
            ]
        }
