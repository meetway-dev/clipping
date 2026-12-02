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

    def generate(self, prompt: str, system_prompt: str = "", model: Optional[str] = None, timeout: float = 30.0) -> Optional[str]:
        try:
            result = self.engine.generate_text(
                prompt,
                system_prompt=system_prompt,
                model=model,
                timeout=timeout,
            )
            self._request_state.last_generation = result
            return result["text"]
        except AIEngineError as exc:
            self._request_state.last_generation = {
                "source": "heuristic",
                "model": None,
                "error": str(exc),
            }
            logger.warning("Ollama inference unavailable; caller may use its explicit offline fallback: %s", exc)
            return None

    def _mark_heuristic_fallback(self, reason: str) -> None:
        self._request_state.last_generation = {
            **self.last_generation,
            "source": "heuristic",
            "model": None,
            "error": reason,
        }

    def summarize_podcast(self, full_transcript: str, duration: float) -> Dict[str, Any]:
        """
        Generates an executive podcast summary, key takeaways, and topic map.
        Uses local Ollama LLM if available; gracefully falls back to built-in NLP.
        """
        prompt = (
            f"You are an elite podcast producer and video editor.\n"
            f"Analyze this podcast transcript (duration: {duration/60.0:.1f} minutes) and return a structured JSON summary.\n\n"
            f"Transcript snippet:\n{full_transcript[:3500]}\n\n"
            f"Respond with ONLY a valid JSON object matching this exact schema:\n"
            f"{{\n"
            f'  "overview": "A concise 2-3 sentence executive synopsis of the central discussion.",\n'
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
            system_prompt="You are a JSON-only API that summarizes podcasts into viral topic briefs.",
            timeout=45.0
        )

        if llm_resp:
            try:
                # Clean any markdown code fences if present
                clean = llm_resp.replace("```json", "").replace("```", "").strip()
                parsed = json.loads(clean)
                if "overview" in parsed and "key_takeaways" in parsed:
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
                    # Map start_pct to absolute timestamps
                    chapters = parsed.get("chapters", [])
                    for ch in chapters:
                        pct = ch.get("start_pct", 0.0)
                        ch["start"] = round(pct * duration, 1)
                        ch["end"] = round(min(duration, (pct + 0.25) * duration), 1)
                        ch["duration"] = round(ch["end"] - ch["start"], 1)
                    parsed["source"] = "ollama"
                    parsed["model"] = self.last_generation.get("model")
                    return parsed
            except Exception:
                pass

        self._mark_heuristic_fallback("Model response did not contain a valid podcast summary.")
        # Built-in Heuristic Fallback
        return self._heuristic_podcast_summary(full_transcript, duration)

    def generate_viral_hooks(self, transcript: str, topic_title: str = "") -> List[Dict[str, str]]:
        """
        Generates up to 10 transcript-grounded hooks for a vertical video top caption.
        Uses the assigned local Ollama model, with an explicit built-in heuristic fallback.
        """
        clean_transcript = " ".join(str(transcript or "").split())[:5000]
        clean_topic = " ".join(str(topic_title or "").split())[:300]
        prompt = (
            "You write concise, compelling top-of-video captions for short-form clips.\n"
            "Use the transcript as the source of truth and the title as topic context. Make every option "
            "specific to the clip's actual idea, mechanism, contrast, or question. Correct an obvious "
            "speech-to-text spelling error only when the intended term is unambiguous from context.\n"
            "Create 10 genuinely different options. Keep each to 5-10 words and under 75 characters, "
            "so it fits in a 2-3 line safe-area banner. Use plain, natural language; the renderer applies "
            "capitalization and styling.\n"
            "Do not invent statistics, outcomes, risks, diagnoses, or advice. Avoid generic clickbait "
            "such as '99%', 'nobody talks about this', 'changes everything', and unsupported urgency. "
            "Use a warning only when the clip itself supports one. No emojis, quotation marks, or hashtags.\n\n"
            f"Clip topic: {clean_topic or 'Podcast highlight'}\n"
            f"Clip transcript:\n{clean_transcript}\n\n"
            "Return exactly 10 objects with distinct angles. Respond with ONLY a valid JSON array matching this schema:\n"
            f"[\n"
            f'  {{"type": "Curiosity", "hook": "A specific open-loop question", "style": "curiosity"}},\n'
            f'  {{"type": "Contrast", "hook": "A supported contrast from the clip", "style": "contrast"}},\n'
            f'  {{"type": "Question", "hook": "A clear question the clip answers", "style": "question"}},\n'
            f'  {{"type": "Key Detail", "hook": "A concrete detail worth noticing", "style": "detail"}},\n'
            f'  {{"type": "Explainer", "hook": "A concise explanation of the core idea", "style": "explainer"}},\n'
            f'  {{"type": "Mechanism", "hook": "A supported how-it-works angle", "style": "mechanism"}},\n'
            f'  {{"type": "Misconception", "hook": "A misconception directly addressed in the clip", "style": "misconception"}},\n'
            f'  {{"type": "Specific Example", "hook": "A concrete example mentioned in the clip", "style": "example"}},\n'
            f'  {{"type": "Perspective", "hook": "A useful way to reframe the topic", "style": "perspective"}},\n'
            f'  {{"type": "Takeaway", "hook": "The clearest takeaway supported by the clip", "style": "takeaway"}}\n'
            f"]"
        )

        resp = self.generate(prompt=prompt, system_prompt="You are a JSON-only API that writes viral short-form hooks.", timeout=30.0)
        if resp:
            try:
                clean = resp.replace("```json", "").replace("```", "").strip()
                parsed = json.loads(clean)
                if isinstance(parsed, list):
                    normalized = []
                    seen = set()
                    for item in parsed[:10]:
                        if not isinstance(item, dict):
                            continue
                        hook = " ".join(str(item.get("hook", "")).split()).strip(" \t\r\n\"'")
                        word_count = len(hook.split())
                        normalized_hook = hook.casefold()
                        if 5 <= word_count <= 10 and len(hook) <= 75 and normalized_hook not in seen:
                            seen.add(normalized_hook)
                            normalized.append({
                                "type": str(item.get("type", "Hook")).strip()[:32],
                                "hook": hook,
                                "style": str(item.get("style", "curiosity")).strip()[:24]
                            })
                    if len(normalized) >= 5:
                        return normalized
            except Exception:
                pass

        self._mark_heuristic_fallback("Model response did not contain valid hook JSON.")
        context = f"{clean_topic} {clean_transcript}".casefold()
        if any(term in context for term in ("heart rate variability", "hrv", "heartbeat", "heart rate", "r wave", "milliseconds")):
            fallback_hooks = [
                ("Curiosity", "Your heart rate doesn't tell the whole story", "curiosity"),
                ("Key Detail", "Why every millisecond between beats matters", "detail"),
                ("Question", "What happens between each heartbeat?", "question"),
                ("Contrast", "60 BPM, but what happens between beats?", "contrast"),
                ("Explainer", "What heart rate variability actually measures", "explainer"),
                ("Key Detail", "Your heartbeats aren't perfectly evenly spaced", "detail"),
                ("Curiosity", "The signal hidden between heartbeats", "curiosity"),
                ("Explainer", "How HRV measures beat-to-beat changes", "explainer"),
                ("Question", "Can two 60 BPM readings differ?", "question"),
                ("Key Detail", "What those tiny changes between beats mean", "detail"),
            ]
        elif any(term in context for term in ("berberine", "burberine", "burberry")) and any(
            term in context for term in ("pcsk9", "ldl", "cholesterol")
        ):
            fallback_hooks = [
                ("Question", "Can berberine affect LDL for some people?", "question"),
                ("Curiosity", "The possible link between berberine and PCSK9", "curiosity"),
                ("Question", "Why might berberine work differently for some people?", "question"),
                ("Explainer", "What PCSK9 has to do with LDL", "explainer"),
                ("Key Detail", "Could PCSK9 help explain an LDL response?", "detail"),
                ("Curiosity", "Berberine and LDL: what could explain the difference?", "curiosity"),
                ("Question", "Why do some people respond to berberine?", "question"),
                ("Explainer", "How PCSK9 relates to LDL receptors", "explainer"),
                ("Question", "Is berberine's effect tied to PCSK9?", "question"),
                ("Key Detail", "One possible link between berberine and LDL", "detail"),
            ]
        else:
            title_words = [
                word for word in re.sub(r"[^\w\s'-]", "", clean_topic).split()
                if word.casefold() not in {"explained", "overview", "podcast", "clip"}
            ][:3]
            topic_phrase = " ".join(title_words) or "this topic"
            fallback_hooks = [
                ("Curiosity", f"What {topic_phrase} actually means", "curiosity"),
                ("Question", f"What can {topic_phrase} tell us?", "question"),
                ("Key Detail", f"The detail about {topic_phrase} people often miss", "detail"),
                ("Explainer", f"A closer look at {topic_phrase}", "explainer"),
                ("Contrast", f"The key question behind {topic_phrase}", "contrast"),
                ("Curiosity", f"What matters most about {topic_phrase}?", "curiosity"),
                ("Explainer", f"How to think about {topic_phrase}", "explainer"),
                ("Key Detail", f"One point about {topic_phrase} worth knowing", "detail"),
                ("Question", f"Why does {topic_phrase} matter here?", "question"),
                ("Explainer", f"Let's break down {topic_phrase}", "explainer"),
            ]
        return [
            {"type": hook_type, "hook": hook, "style": style}
            for hook_type, hook, style in fallback_hooks
        ]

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
        transcript = str(clip_data.get("full_transcript", curr_hook))[:1000]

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
        resp = self.generate(prompt=prompt, system_prompt="You are an expert short-form video editor that outputs raw JSON.", timeout=6.0)
        if resp:
            try:
                clean = resp.replace("```json", "").replace("```", "").strip()
                data = json.loads(clean)
                if data.get("updated_title"):
                    suggested_style = str(data.get("suggested_subtitle_style", "hormozi"))
                    ins_l = instruction.lower()
                    if any(w in ins_l for w in ["mrbeast", "hype", "energy", "fast"]):
                        suggested_style = "hype"
                    elif any(w in ins_l for w in ["cyber", "neon", "glow", "tech"]):
                        suggested_style = "cyber"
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
            suggested_style = "cyber"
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

    def generate_social_distribution_kit(self, transcript: str, title: str = "", hook: str = "") -> Dict[str, Any]:
        """
        Generates platform-tailored social copy for TikTok, Instagram Reels, and YouTube Shorts.
        Includes high-CTR captions, search keywords, hashtags, and posting schedule.
        """
        clean_title = (title or "Viral Podcast Insight").strip().title()
        clean_hook = (hook or transcript[:80]).strip()

        # 1. Try Ollama if connected
        prompt = f"""You are a master social media manager distributing viral short-form clips.
Title: {clean_title}
Hook: {clean_hook}
Transcript: {transcript[:800]}

Generate a complete, high-converting social publishing kit for TikTok, Instagram Reels, and YouTube Shorts.
Respond ONLY with a JSON object matching this schema:
{{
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
    "title": "Title with emoji and #Shorts",
    "description": "Engaging description with timestamps...",
    "tags": ["Shorts", "podcast", "advice"]
  }},
  "best_posting_times": ["12:30 PM EST", "6:45 PM EST", "9:15 PM EST"]
}}
"""
        resp = self.generate(prompt=prompt, system_prompt="You are a JSON-only API that outputs social media distribution kits.", timeout=6.0)
        if resp:
            try:
                clean = resp.replace("```json", "").replace("```", "").strip()
                data = json.loads(clean)
                if data.get("tiktok") and data.get("instagram"):
                    return data
            except Exception:
                pass

        self._mark_heuristic_fallback("Model response did not contain a valid social-kit object.")
        # 2. Heuristic fallback
        return {
            "tiktok": {
                "caption": f"Wait until the end... The brutal truth about {clean_title.lower()} nobody wants to admit. 👇",
                "seo_keywords": [clean_title.lower(), "podcast clips", "life advice", "success habits"],
                "hashtags": ["#podcast", "#viral", "#foryou", "#mindset", "#lifelessons"],
                "pinned_comment": "Do you agree with this? Let me know in the comments below! 👇"
            },
            "instagram": {
                "caption": f"\"{clean_hook}\"\n\nMost people get {clean_title.lower()} completely backwards. Here is the shift you need to make:\n\n• Stop relying on motivation alone\n• Build systems that remove friction\n• Protect your focus at all costs\n\nSave this for when you need a reminder 📌",
                "carousel_points": [
                    f"1. The misconception around {clean_title.lower()}",
                    "2. The psychological bottleneck",
                    "3. The proven execution framework"
                ],
                "call_to_action": "Share this with someone who needs to hear it today ↗️",
                "hashtags": ["#reels", "#podcast", "#personaldevelopment", "#discipline", "#explorepage"]
            },
            "youtube_shorts": {
                "title": f"The Untold Truth About {clean_title} 🤯 #Shorts",
                "description": f"\"{clean_hook}\"\n\nSubscribe for daily podcast highlights and transformative insights.\n\n#Shorts #Podcast #SelfImprovement",
                "tags": ["Shorts", "podcast clips", "interview", clean_title.lower(), "motivation"]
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
