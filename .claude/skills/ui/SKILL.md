---
name: ui
description: UI workflow for the ClipForge vanilla JS/CSS frontend. Use when changing views, dialogs, styles or layout in web/.
---
- Reuse existing components and classes: Grep `app.js` for a similar `draw*` template and `style.css` for its `/* ==== */` section first.
- Colors, spacing and radii come from `:root` tokens (`.commandcode/design/design-system.md`). No raw hex.
- Actions go through the delegated `[data-act]` listener. No per-element listeners.
- Keep screens clean and uncluttered with short copy (see `.commandcode/taste/`). Don't restyle unrelated views.
- Bump both `?v=` query strings in `web/templates/index.html`.
- Verify with `tests/test_tiktok_thumbnail_ui.py` or `tests/test_color_contrast_wcag.py` when relevant.
