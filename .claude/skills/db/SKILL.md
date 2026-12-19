---
name: db
description: SQLite schema workflow for ClipForge HistoryManager. Use when adding fields or changing persistence.
---
- Persistence is `core/history_manager.py` (SQLite `storage/clipforge_v2.db`). There is no ORM and no migration tool.
- Additive changes only: append `ALTER TABLE ... ADD COLUMN ...` to `alter_sql` in `init_db()`, then map it in `save_project_with_clips` / `update_clip` and rehydrate it in `get_*`.
- Never DROP, RENAME, DELETE or UPDATE existing data. Never open or modify the `.db` files directly.
- Schema details: `.commandcode/skills/clipforge-arch/references/data-model.md`.
- Verify with `tests/test_editor_project.py` or the feature's test file.
