# Hookline Design System

Product name is **Hookline** (rebranded from ClipForge on 2026-12-07). Internal code names
(`ClipForgePipeline`, loggers, env vars, the "ClipForge Clips" Drive folder default) were kept on purpose.
Tokens live in the last `:root` of `web/static/css/style.css` ("Hookline brand" section), which wins over
the older `:root` blocks above it. Do not introduce raw hex values in new components.

## Palette: ink frame, clean canvas, electric lime

| Token | Value | Role |
|---|---|---|
| `--brand` | `#C5F23A` | Primary button fill, active state, accents **on dark** |
| `--brand-press` | `#AEDB1F` | Primary hover |
| `--brand-ink` | `#101311` | Text on lime (always) |
| `--brand-soft` | `#F3FADF` | Selected/active tint on light |
| `--brand-line` | `#CDE88A` | Selection border on light |
| `--brand-deep` | `#3D5A00` | Accent **text/icons on light** (lime text on white is unreadable) |
| `--focus` | `#5C8A00` | Focus ring |
| `--frame` / `--frame-2` | `#101311` / `#1B1F1C` | Sidebar, dark panels |
| `--frame-text` / `--frame-dim` | `#F2F5F1` / `#A3ABA5` | Text on dark |
| `--bg` / `--surface` / `--muted` | `#F6F7F5` / `#FFFFFF` / `#F4F6F3` | Canvas, cards, inputs |
| `--line` / `--line-2` | `#E3E7E2` / `#8C948E` | Dividers / input borders |
| `--text` / `--dim` / `--faint` | `#101311` / `#48514B` / `#5F6862` | Ink ramp |
| `--good` / `--bad` | `#0C7748` / `#C22530` | Status |

Tint rgba for lime on either surface: `rgba(132, 184, 18, a)`.

## Context text tokens (use in JS inline styles)

`--brand-text`, `--soft-text`, `--strong-text` resolve to dark-on-light values by default and to
lime / `--frame-dim` / `--frame-text` inside dark containers (`.side`, `.timeline-studio-dialog`,
`.cc-studio-root`, `.clip-preview-dialog`, `.stage`, `.toast`, dark editor cards). Use them instead of
`var(--brand)` or literal light greys for text in templates, so the same markup reads on either surface.

## Contrast rule (hard)

Lime is a very light hue. On lime use `--brand-ink`. For accent text on light surfaces use `--brand-deep`.
`tests/test_color_contrast_wcag.py` checks the token pairs.

## Radii

`--r-lg: 16px` (dialogs, large containers) · `--r: 12px` (cards, inputs) · `--r-sm: 8px` (chips, tabs).
Pills (`999px`) are reserved for chips/toggle buttons — due for consolidation (58 selectors
currently use full rounding).

## Spacing

4 / 8 / 12 / 16 / 24 / 32. The composer uses 14px horizontal padding; cards use 20px;
the job grid gap is 12–16px depending on breakpoint.

## Type

`Geist` primary (body, UI), `Inter` secondary, `Anton`/`Archivo Black`/`Poppins` reserved for
caption-style previews only (they simulate burned-in captions, not product UI). Body 13–14.5px,
secondary 11–12.5px, headings 15–16px, section titles 16px/700.

## Motion

`.15–.2s ease` for hover/color, `.32s ease` for the composer drawer's `grid-template-rows`.
Reduced-motion is handled globally in the Hookline section.

## Component rules learned in this pass

1. **Collapsing panels**: use `grid-template-rows: 0fr → 1fr` **and** put `min-height: 0;
   overflow: hidden` on the *direct grid child*. A nested wrapper without it silently holds the
   full intrinsic height (this bug cost 1406px of dead space in the composer).
2. **Job/project header**: title block is `flex: 1 1 320px`, actions wrap right. Never let the
   action row squeeze the title.
3. **Clip card**: one hook line (`--text`, 700, 3-line clamp) + one detail line (`--dim`,
   2-line clamp) + folder badge. Folder labels strip the numeric prefix and 8-char hash suffix.
4. **Chat**: `.chat-shell` max-width 860px centred; bubbles max-width 78%; thread
   `max-height: min(52vh, 520px)`.
5. **No emoji in product chrome** — use the `ic()` SVG icon set in `app.js`.
6. **Top bar at ≤650px** wraps: title row, then actions full-width, subtitle hidden, `utabs` hidden.

## Known remaining defects (not fixed in the polish pass)

- ~~Timeline editor dark theme uses blue-violet gradient buttons~~ **Fixed.** The editor was
  migrated onto the brand palette: cool blue-grey surfaces → warm espresso ramp, cyan
  `#00F2FE`/`#00E5FF` → brand orange, violet clip lane (`#a55ef4`/`#d09aff`/`#efdaff`) →
  brand ramp, Inter → Geist. Do not reintroduce cool hues in `.cc-*` rules.
- ~~Thumbnail studio contrast FAILs~~ **Fixed.** `.preview-render-btn`, `.tt-verified` now use
  `--brand-ink` on brand; `.tt-avatar span` uses `#C81E2B`.
- ~~`.cap-look-gradient b` gradient text~~ **Still present.** Needs a named decision.
- ~~No `prefers-reduced-motion`~~ **Fixed** (Hookline section).
- No OKLCH: the palette is ~860 hex values, so lightness steps are not perceptually even.

## Editor (`cc-*`) token contract

The timeline studio uses the ink ramp:
- Surfaces: `#101311` root, `#1B1F1C` panels, `#262B27` raised, `#202421` wells.
- Text: `#F2F5F1` primary, `#A3ABA5` secondary, `#B9C0BA` tertiary.
- Accent: `--brand` lime with `--brand-ink` text.
- Generated clip blocks: ink gradient, `#D7F77E` when active.
- Hit targets: transport >=38px, speed buttons >=32px.
- Primary buttons are solid `--brand`; no gradients, no glow shadows. No warm (orange/brown) hues anywhere.
