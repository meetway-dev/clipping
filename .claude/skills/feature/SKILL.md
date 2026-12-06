---
name: feature
description: Feature workflow for ClipForge. Use when adding new functionality or options.
---
1. Read the matching "Where to add things" recipe in `.commandcode/skills/clipforge-arch/SKILL.md`. Don't re-explore what it already maps.
2. Give a plan of 3 to 6 lines listing the files to touch. Wait for approval only if the scope is unclear.
3. Implement exactly what was asked. New clip options touch 5 places (composer, route `Form`, `run_pipeline_task`, `process_video`, editor paths).
4. Run tests for the affected area only. Report files changed and test results.
