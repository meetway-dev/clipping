# Quiz Studio Roadmap

Based on a read of `core/quiz/*`, `web/static/js/quiz.js` and the `/api/quiz/*` routes in `app.py` (Dec 2026, branch `New-ai-features`).

## 1. Where we are

| Area | What exists today |
|---|---|
| Input | Paste text (rule parser + local-LLM fallback, cleaner), sample quiz, Odd-One-Out grid generator (numbers/letters/mixed, difficulty ramp) |
| Question types | Multiple choice (2–6 options), odd-one grid. Riddle templates exist, but riddles still use the MCQ shape |
| Review | Per-question validation (missing answer, duplicates, same-text options, LLM-read warning), add/dup/move/delete, option add/delete |
| Design | 20 built-in templates + 10 "Maaz" riddle templates + AI Template Creators (spec generate/edit by chat, AI art, sample render), 9 countdown styles, reveal/transition styles, timer position, safe area |
| Audio | Kokoro TTS (narration for intro/question/answer/explanation/outro), 5 synthesized SFX, BGM with ducking and fades |
| Visuals | AI background, per-question images (with answer-leak guard), AI thumbnail copy, 5 thumbnail styles |
| Preview | Live server frames (no sound) or 480p preview render |
| Export | One MP4, or one MP4 per question (9:16 split), ZIP, open folder |
| Render | PIL per frame in a process pool, piped to libx264 `veryfast` CRF 19 |

## 2. Gaps found in the code (logic issues worth fixing first)

1. **Narration is English-only.** `audio.narration_lines` hardcodes `"Question N."`, `"The answer is X."`, `"There it is!"`. `parser.detect_language` and Kokoro's es/fr/... voices already exist, so a Spanish quiz gets English glue words. Fix: a small phrase table keyed by language, picked from the detected language or the voice's language.
2. **Narration is repetitive.** Every reveal says "The answer is ..." the same way. Rotate 4–6 variants per language (seeded by question index, so renders stay deterministic).
3. **Countdown ticks assume whole seconds.** `audio_events` uses `int(round(ce - cs))`; with an 8.5 s countdown the ticks drift off the on-screen numbers. Derive ticks from `timeline.countdown_value` changes instead.
4. **`difficulty` is parsed but never shown or used.** Stored on every question, unused by composer, timeline and templates.
5. **One global timing for all questions.** A 3-word question and a 40-word one both get the same `read` and `countdown` (narration stretches `read`, but the countdown never does). Add optional per-question `countdown` override and an "auto" mode (scale by word count + option length).
6. **No answer-position check.** Nothing warns when 7 of 10 answers are "B". Add a review warning and a "Shuffle options" action (single and bulk).
7. **Text overflow is silent.** `fit_text` shrinks to `min_size` and then wraps/clips with no feedback. Return an "overflowed" flag so Review can mark the question ("Option C is too long for this template").
8. **Render does redundant work.** *Done, approach changed:* profiling showed 0% identical frames (every template animates), so dedupe would not help. The real cost was the explanation blur (~110 ms/frame at 1080p). It is now darkened at low resolution and reused while fully blurred: 51 → 26 ms/frame (notebook), 44 → 17 ms (minimal).
9. **No hardware encoder.** *Done:* NVENC/QSV/AMF probe with CPU retry on failure. Measured no gain at 1080p (drawing is the bottleneck) and 16% at 4K, so `auto` uses the GPU only at 1440p and above. Live-preview prefetch was dropped: frames already return in ~10 ms.

## 3. New features

### P1 — high value, mostly reuses what exists

| Feature | Why | How (reuse) |
|---|---|---|
| **AI quiz generator from a topic** | Biggest gap: users must bring their own questions | New input mode: topic, count, difficulty mix, option count, language. `MultiModelAIEngine` → JSON → existing `validate_llm_payload` + `validate_quiz`. Job pattern like `/api/quiz/parse` |
| **AI fact-check pass** | LLM-written or pasted quizzes contain wrong answers | Optional review action: LLM re-answers each question blind; mismatch adds an issue ("AI thinks the answer is C"). Never auto-changes the answer |
| **YouTube metadata export** | Free win: the timeline already knows every timestamp | Title, description, tags, and **chapters** (`0:00 Intro`, `0:12 Question 1` ...) from `build_timeline`. Show in Export step with copy buttons; write `metadata.txt` into the ZIP |
| **Captions (SRT)** | Shorts are watched muted | Narration lines + their event times already exist in `audio_events`; write SRT next to the MP4. Optional burned-in captions later |
| **Difficulty chapters** | Odd-one already ramps; MCQ should too | Sort-by-difficulty button + optional "Level 2: MEDIUM" title card between groups (new segment kind in `build_timeline`, drawn with `title_card`) |
| **Series split** | 100 questions → 10 videos of 10 | Export option "Parts of N questions" (generalize `run_split`, which already does 1 per question). Title gets "Part k" |
| **Settings presets** | Users repeat the same design for a channel | Save/load named presets of `settings` (template, timing, voice, audio, thumbnail). Store with the creators JSON or a new table column |

### P2 — new question formats (big for variety)

Each needs: schema in `validate_quiz`, a scene branch in `QuizComposer._question_scene`, narration line, parser support.

| Type | Shape | Notes |
|---|---|---|
| **True / False** | MCQ with 2 fixed options | Mostly UI + parser detection ("True/False", "T/F"). Big two-card layout |
| **Open answer / Riddle** | question + answer text, no options | Fits the riddle templates naturally: countdown then answer card. Removes the fake-options problem for riddles |
| **Image question** | "What is this?" with a question image | Per-question images already exist via `visuals.fill`; add user upload per question and a layout where the image dominates |
| **Zoom / blur reveal** | Image starts zoomed or blurred, resolves over countdown | Pure composer animation on the question image |
| **Emoji puzzle** | Emojis → guess the movie/word | Needs a color emoji font (Segoe UI Emoji on Windows) rendered via PIL `embedded_color` |
| **Estimate the number** | Numeric answer, closest wins | Reveal shows the number counting up |
| **More grid puzzles** | Spot the odd emoji / color shade | Extend `oddone.generate` charsets; color-shade grid is cheap and very popular |

### P3 — engagement and polish

- Hook intro: "Only 2% get all 10 right" style line (AI or template list), shown in the first 2 s.
- Progress bar / question dots across the whole video, and a "score yourself" tally card at the end.
- Mid-roll CTA card (after question N) — a new segment kind.
- SFX packs per template (arcade bleeps, game show, calm) plus heartbeat in the last 3 s; keep synthesized bank as fallback.
- Answer "% of people got this" fake stats: **skip** — misleading.
- Multi-language render of the same quiz (translate via LLM → new project copy).

## 4. UI / UX plan

### Input step
- Three clear mode cards: **Paste**, **Generate with AI**, **Puzzle generator** (odd-one and future grids).
- Import from CSV/JSON (column mapping: question, A–F, answer, explanation, difficulty).
- Show the cleaner's stats inline before parsing (already computed by `/api/quiz/clean`).

### Review step
- Issue filter chips: All / Needs review / Invalid / AI-read (count on each).
- Keyboard: `J`/`K` next/prev question, `1`–`6` set correct answer, `Ctrl+D` duplicate, `Del` delete.
- Bulk bar on multi-select: shuffle options, set difficulty, delete, move.
- Drag to reorder (replace up/down buttons on desktop; keep buttons for keyboard users).
- Undo / redo stack for review edits (snapshot `QZ.project.quiz` per edit, cap 50).
- Per-question badges: difficulty, has image, overflow warning, fact-check result.
- Answer distribution mini-bar (A/B/C/D counts) in the header.

### Design step
- Template gallery: search, favorites, "recently used", larger hover preview using the existing `/templates/{id}/thumb`.
- Live frame next to controls updates on every change (already partly there via `qzRefreshDesignFrame`); add a phase picker (Question / Countdown / Reveal / Explanation / Thumbnail) so users can check every state.
- Timing panel: show total video length live and a "Shorts ≤ 60 s" warning for 9:16.
- Presets dropdown (P1 feature).

### Preview step
- Prefetch the next 10–20 live frames while playing (cache blob URLs) so play does not stutter.
- Filmstrip of question thumbnails under the scrubber for jumping.
- Keyboard: Space play/pause, ←/→ one second, `[`/`]` previous/next question.

### Export step
- Metadata panel (title/description/tags/chapters) with copy buttons.
- Encoder choice (Auto GPU / CPU) and quality (Draft / Standard / High).
- Render queue across projects (one active, others queued) instead of one-render-per-quiz only.

Rules for all UI work: one delegated `[data-act]` listener, `:root` tokens only, bump both `?v=` in `index.html`.

## 5. Phased delivery

| Phase | Scope | Size | Tests |
|---|---|---|---|
| **1. Fix logic** | Localized + varied narration, tick sync, answer-position warning + shuffle, overflow flag | S–M | `test_quiz_timeline.py`, `test_quiz_parser.py`, new cases in `test_quiz_render.py` |
| **2. Speed** | Frame dedupe, GPU encoder probe + fallback, preview frame prefetch | M | `test_quiz_render.py` (dedupe gives identical output) |
| **3. AI generation** | Topic generator, fact-check pass | M | new `test_quiz_generate.py` with a stub LLM |
| **4. Publish kit** | Chapters/metadata, SRT, series split, presets | M | timeline-based unit tests (pure functions) |
| **5. Formats** | True/False, Open answer, Image question, Zoom reveal, color-shade grid | L | per type: validate + composer frame smoke test |
| **6. UI pass** | Review shortcuts/filters/bulk/undo, gallery search/favorites, phase picker, filmstrip | M–L | manual run in the preview browser |
| **7. Engagement** | Hook intro, progress dots, score card, mid-roll CTA, SFX packs, difficulty chapters | M | timeline segment tests |

Data: new per-question fields (`countdown`, `type`, `answerText`, `image`) live inside the quiz JSON already stored per project, so no schema change. Presets and a render queue may need one additive column via `alter_sql` in `init_db()`.

## 6. Deliberately not planned

- Fake "X% got this right" stats (misleading).
- Templates that imitate real TV shows or channels (creators prompt already forbids it).
- Cloud TTS: Kokoro covers it locally.
