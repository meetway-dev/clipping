---
name: fix
description: Minimal bug-fix workflow for ClipForge. Use when fixing a reported bug or failing test.
---
1. Locate with Grep on the symptom (error text, route, function). Read only the hit ranges.
2. State the root cause in one line. Don't patch symptoms.
3. Apply the smallest fix. If the code is in `process_video`, check `apply_timeline_edits` / `extract_custom_clip` in `app.py` too.
4. Add or adjust one test in the matching `tests/test_<area>.py`, then run only that file.
5. Report: cause, fix (file:line), test result.
