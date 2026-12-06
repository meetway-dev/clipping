# ClipForge Design System

Extracted from `web/static/css/style.css` `:root` (line 6). Every token below is a real CSS
custom property that components actually reference. Do not introduce raw hex values in new
components — use these.

## Palette

Warm dark frame + clean white canvas. Brand is warm orange, not the generic blue-violet.

| Token | Value | Role |
|---|---|---|
| `--brand` | `#FF8B33` | Primary action, active state, focus ring |
| `--brand-press` | `#E66E18` | Primary button hover/active |
| `--brand-ink` | `#21150E` | Text **on** brand orange (7.2:1). Use instead of white — white on brand is only 2.34:1 |
| `--brand-soft` | `#FFF3EB` | Tinted surface for selected/active chips |
| `--brand-line` | `#F0BC96` | Selection border |
| `--brand-deep` | `#8F3A05` | Icons/labels on `--brand-soft` (6.4:1) |
| `--frame` | `#18120E` | Sidebar background |
| `--frame-2` | `#261D18` | Sidebar card / hover |
| `--frame-text` | `#F8F3EF` | Sidebar text (15.2:1) |
| `--frame-dim` | `#C8BCB4` | Sidebar secondary text (8.7:1) |
| `--bg` | `#FFFFFF` | Main canvas |
| `--muted` | `#F6F2EE` | Card/input/panel surface |
| `--line` | `#DDD4CD` | Primary divider |
| `--line-2` | `#8A7D74` | Input boundary (4.0:1) |
| `--text` | `#1E1612` | Primary ink (16.2:1) |
| `--dim` | `#52463E` | Secondary body text (7.6:1) |
| `--faint` | `#66584F` | Placeholders, subdued (5.2:1) |
| `--good` | `#0C7748` | Success |
| `--bad` | `#C22530` | Error |

## Contrast rule (hard)

Orange is a **light-warm** hue. Anything on `--brand` must use `--brand-ink`, never `#fff`.
Checklist for new components:
- Primary button: `background: var(--brand); color: var(--brand-ink)`
- Icon bubble on tint: `background: var(--brand-soft); color: var(--brand-deep)`
- Success/done badges: use `#0B6E45` or darker, not `#0F8A57`, when white text sits on them.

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
Reduced-motion is not yet handled anywhere — gap to close.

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
- ~~No `prefers-reduced-motion`~~ **Still open.**
- No OKLCH: the palette is ~860 hex values, so lightness steps are not perceptually even.

## Editor (`cc-*`) token contract

The timeline studio must use the same ramp as the rest of the product:
- Surfaces: `#18120E` root, `#261D18` panels, `#33261F` raised, `#2B2119` wells.
- Text: `#F8F3EF` primary, `#C8BCB4` secondary, `#D4C5BA` tertiary.
- Accent: `--brand` `#FF8B33` with `--brand-ink` text — never white on orange.
- Generated clip blocks: `#5B4433 → #33261F` gradient, `#FFB978` when active.
- Hit targets: transport ≥38px, speed buttons ≥32px.
- Primary buttons are solid `--brand`; no gradients, no glow shadows.
