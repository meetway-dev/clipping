# Quiz Studio improvement plan

Flow today: **Create → Review → Design → Preview → Export** (`web/static/js/quiz.js`, routes in `app.py` under `/api/quiz/*`, engine in `core/quiz/*`).

## What hurts users now (found in the live app)

| # | Problem | Where | Impact |
|---|---------|-------|--------|
| 1 | The main **Confirm quiz & design video** button is pushed off-screen at ~1024px when the library is open | Review footer | Users can't move to the next step |
| 2 | **Delete** sits next to Save/Duplicate. The header moves when a quiz opens, so a click meant for "Hide library" can land on Delete | Header | Risk of deleting a quiz by mistake |
| 3 | Each question card is ~1 screen tall: a 59-question quiz is ~60 screens of scrolling | Review list | Slow to scan and fix |
| 4 | No way to search questions or jump to the next problem | Review | Hard to fix "14 need attention" |
| 5 | Replace-with-AI ignored the quiz category and repeated questions | AI replace | **Fixed** in the previous change |

## Phase 1: Review screen (this change)

1. Header: Duplicate and Delete move into a "More" (⋯) menu, away from Save.
2. Review footer: one **Add ▾** menu (multiple choice / true-false / open answer), and the footer wraps so **Confirm** always stays visible.
3. Compact list: a **List / Cards** toggle. List shows one row per question (number, status, text, correct answer); click a row to edit it. Defaults to List for quizzes with more than 12 questions, and the choice is remembered.
4. Question search box and a **Next issue** button that jumps to the next question that needs attention or was used before.

## Phase 2: AI that understands the quiz

Done: 1, 2, 3, and the parser now skips section headings like "QUIZ 2" or "Round 3: History". 4 (bulk select) done too. Phase 2 complete.

1. **Quiz category**: detect it once (from the title and questions) and save it on the quiz. Show it as an editable chip in Review. Generate, replace and "add more" all use it.
2. **Add N more with AI**: write more questions in the same category, difficulty mix and option count, with no repeats.
3. **Fix with AI** for questions that need attention (missing correct answer, empty options).
4. Bulk select: delete, set difficulty, or replace the selected questions with AI.

## Phase 3: Design and Preview

1. Merge Preview into Design: the Design screen already shows a live frame, so add the scrubber and play button there and drop the separate step (5 steps → 4).
2. The 8 Design tabs become 3 groups: **Look** (style, flow, explanation, stickman), **Sound** (voice, music), **Publish** (intro/outro, thumbnail, quality and timing).
3. Remember the last used template, voice and music as the default for new quizzes (an "Use as my default" button).

## Phase 4: Library and export

1. Library: show the category and a thumbnail, filter by category, and sort by "Recently edited" explicitly.
2. Export: a checklist before rendering (fact-check run, no used-before questions, thumbnail text set).
3. Series planner: split one big quiz into daily Shorts with titles numbered automatically.

## Out of scope for now

New quiz types, cloud publishing changes, and template editor changes.
