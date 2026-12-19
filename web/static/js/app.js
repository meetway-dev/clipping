/* ============================================================
   ClipForge AI Studio — PeakCut Unified Frontend Engine
   A to Z Implementation of PeakCut Design, Navigation & Workflow
   ============================================================ */

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const CAPTION_STYLE_OPTIONS = [
  { id: "classic_viral", label: "Classic Viral", lead: "STOP", accent: "SCROLLING", font: "Impact, 'Arial Black', sans-serif", fontSize: 80, color: "#FFFFFF", accentColor: "#FFD400", outline: 6, shadow: 3 },
  { id: "yellow_impact", label: "Yellow Impact", lead: "BIG", accent: "IDEA", font: "Anton, Impact, sans-serif", fontSize: 84, color: "#FFD400", accentColor: "#FFFFFF", outline: 7, shadow: 3.5 },
  { id: "word_highlight", label: "Word Highlight", lead: "EVERY", accent: "WORD", font: "Poppins, sans-serif", fontSize: 74, color: "#FFFFFF", accentColor: "#FFD400", outline: 5, shadow: 2.5, animated: true },
  { id: "bold_creator", label: "Bold Creator", lead: "GO", accent: "BIG", font: "Anton, 'Arial Black', sans-serif", fontSize: 98, color: "#FFFFFF", accentColor: "#FFD400", outline: 7.5, shadow: 4, batch: 2, animated: true },
  { id: "clean_modern", label: "Clean Modern", lead: "Clean", accent: "modern", font: "Poppins, sans-serif", fontSize: 66, color: "#FFFFFF", accentColor: "#FFD400", outline: 2.5, shadow: 3, batch: 4, animated: true },
  { id: "cinematic", label: "Cinematic", lead: "Quiet", accent: "drama", font: "'Segoe UI', sans-serif", fontSize: 60, color: "#FFFFFF", accentColor: "#FFFFFF", outline: 0, shadow: 0, box: 75, batch: 5 },
  { id: "minimal_pro", label: "Minimal Pro", lead: "Simply", accent: "clear", font: "'Segoe UI', sans-serif", fontSize: 56, color: "#FFFFFF", accentColor: "#FFFFFF", outline: 2.5, shadow: 1.5, batch: 6 },
  { id: "hormozi", label: "Hormozi Impact", lead: "ALEX", accent: "HORMOZI", font: "Impact, 'Arial Black', sans-serif", fontSize: 76, color: "#FFFFFF", accentColor: "#FFE500" },
  { id: "bounce", label: "Bounce Word", lead: "EVERY", accent: "WORD", font: "'Arial Black', Impact, sans-serif", fontSize: 74, color: "#FFFFFF", accentColor: "#FFE500", animated: true },
  { id: "one_word", label: "One Word Punch", lead: "ONE", accent: "WORD", font: "Anton, 'Arial Black', sans-serif", fontSize: 104, color: "#FFFFFF", accentColor: "#FFE500", batch: 1, animated: true },
  { id: "typewriter", label: "Word Reveal", lead: "WORD", accent: "REVEAL", font: "Poppins, sans-serif", fontSize: 70, color: "#FFFFFF", accentColor: "#FFE500", batch: 4, reveal: true, animated: true },
  { id: "neon_glow", label: "Neon Glow", lead: "NEON", accent: "GLOW", font: "'Arial Black', Impact, sans-serif", fontSize: 72, color: "#FFFFFF", accentColor: "#FF4DFF", animated: true },
  { id: "hype", label: "MrBeast Glow", lead: "MRBEAST", accent: "NEON", font: "Anton, 'Arial Black', sans-serif", fontSize: 72, color: "#FFFFFF", accentColor: "#00FF66" },
  { id: "pop", label: "Pop Animated", lead: "MAKE", accent: "NOISE", font: "Anton, 'Arial Black', sans-serif", fontSize: 72, color: "#FFFFFF", accentColor: "#FF4DCE", animated: true },
  { id: "slide_up", label: "Slide Up", lead: "WORDS", accent: "RISE", font: "Anton, 'Arial Black', sans-serif", fontSize: 68, color: "#FFFFFF", accentColor: "#FFE500", animated: true },
  { id: "viral_3d", label: "Viral 3D", lead: "GO", accent: "BIG", font: "Impact, 'Arial Black', sans-serif", fontSize: 78, color: "#FFFFFF", accentColor: "#FFE500" },
  { id: "premium_stack", label: "Premium Stack", lead: "STAY", accent: "CURIOUS", font: "Impact, 'Arial Black', sans-serif", fontSize: 74, color: "#FFFFFF", accentColor: "#FFE500", animated: true },
  { id: "clean", label: "Clean Modern", lead: "CLEAN", accent: "MODERN", font: "Poppins, sans-serif", fontSize: 68, color: "#FFFFFF", accentColor: "#FFB800" }
];
const LEGACY_CAPTION_STYLES = { beast: "hype", mrbeast: "hype", cyber: "neon_glow", flicker: "neon_glow", shine: "neon_glow", real_estate: "clean", apple: "clean", gradient: "pop", highlighter: "bounce" };
const normalizeCaptionStyleId = styleId => LEGACY_CAPTION_STYLES[styleId] || styleId;
function captionOverrides() {
  const o = {};
  $$("[data-cap-ov]").forEach(el => { if (el.dataset.set === "1") o[el.dataset.capOv] = el.type === "range" ? Number(el.value) : el.value; });
  return Object.keys(o).length ? o : null;
}
function captionLegible(hex, fallback) {
  const m = String(hex || "").match(/^#?([0-9a-f]{6})$/i);
  if (!m) return fallback;
  const [r, g, b] = [0, 2, 4].map(i => parseInt(m[1].slice(i, i + 2), 16) / 255).map(c => c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
  return (0.2126 * r + 0.7152 * g + 0.0722 * b + 0.05) / 0.0556 >= 4.5 ? `#${m[1]}` : fallback;
}
function applyCaptionLook(chip, style, scale) {
  const o = captionOverrides() || {};
  chip.style.fontFamily = style.font;
  chip.style.color = o.text_color ? captionLegible(o.text_color, "#FFFFFF") : style.color;
  const accent = $("b", chip);
  if (accent) accent.style.color = o.highlight_color ? captionLegible(o.highlight_color, "#FFD400") : style.accentColor;
  if (style.outline === undefined && !Object.keys(o).length) {
    chip.style.background = chip.style.webkitTextStroke = chip.style.textShadow = "";
    return;
  }
  const box = o.box_opacity ?? style.box ?? 0;
  const shadow = box > 0 ? 0 : (o.shadow ?? style.shadow ?? 2);
  const outline = box > 0 ? 0 : Math.max(o.outline ?? style.outline ?? 4, shadow >= 3 ? 1.5 : 2.5);
  chip.style.background = box > 0 ? `rgba(0, 0, 0, ${box / 100})` : "transparent";
  chip.style.webkitTextStroke = outline ? `${Math.max(1, outline * 2 * scale).toFixed(1)}px #000` : "0";
  chip.style.textShadow = shadow ? `0 ${(shadow * 1.4 * scale).toFixed(1)}px ${(shadow * 1.6 * scale).toFixed(1)}px rgba(0, 0, 0, .75)` : "none";
}
const CAPTION_PREVIEW_SCRIPT = "Start with one small change. Take a short walk after meals, drink water, and protect your sleep. Simple habits, repeated daily, can improve how you feel and help you build lasting health.";
const CAPTION_PREVIEW_MAX_SECONDS = 15;
const CAPTION_PREVIEW_WORDS = CAPTION_PREVIEW_SCRIPT.match(/\S+/g) || [];
const CAPTION_PREVIEW_WORD_OFFSETS = [...CAPTION_PREVIEW_SCRIPT.matchAll(/\S+/g)].map(match => match.index);
const CAPTION_PREVIEW_PLAYBACK = {
  active: false,
  startedAt: 0,
  utterance: null,
  interval: 0,
  timeout: 0,
  wordIndex: 0,
  gotBoundary: false
};

const I = {
  "github": `<path fill-rule="evenodd" transform="scale(16)" d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"/>`,
  "instagram": `<rect x="32" y="32" width="192" height="192" rx="56" fill="none" stroke="currentColor" stroke-width="18"/><circle cx="128" cy="128" r="42" fill="none" stroke="currentColor" stroke-width="18"/><circle cx="184" cy="72" r="13"/>`,
  "chat": `<path d="M128,24A104,104,0,0,0,36.18,176.88L24.83,210.93a16,16,0,0,0,20.24,20.24l34.05-11.35A104,104,0,1,0,128,24Zm0,192a87.87,87.87,0,0,1-44.06-11.81,8,8,0,0,0-6.54-.67L40,216,52.47,178.6a8,8,0,0,0-.66-6.54A88,88,0,1,1,128,216Z"/>`,
  "home": `<path d="M219.31,108.68l-80-80a16,16,0,0,0-22.62,0l-80,80A15.87,15.87,0,0,0,32,120v96a8,8,0,0,0,8,8h64a8,8,0,0,0,8-8V160h32v56a8,8,0,0,0,8,8h64a8,8,0,0,0,8-8V120A15.87,15.87,0,0,0,219.31,108.68Z"/>`,
  "home_f": `<path d="M224,120v96a8,8,0,0,1-8,8H160a8,8,0,0,1-8-8V164a4,4,0,0,0-4-4H108a4,4,0,0,0-4,4v52a8,8,0,0,1-8,8H40a8,8,0,0,1-8-8V120a16,16,0,0,1,4.69-11.31l80-80a16,16,0,0,1,22.62,0l80,80A16,16,0,0,1,224,120Z"/>`,
  "menu": `<path d="M32 56h192v20H32zm0 62h192v20H32zm0 62h192v20H32z"/>`,
  "film": `<path d="M216,40H40A16,16,0,0,0,24,56V200a16,16,0,0,0,16,16H216a16,16,0,0,0,16-16V56A16,16,0,0,0,216,40ZM40,88h80v80H40Zm96-16V56h32V72Zm-16,0H88V56h32Zm0,112v16H88V184Zm16,0h32v16H136Zm0-16V88h80v80Zm80-96H184V56h32ZM72,56V72H40V56ZM40,184H72v16H40Zm176,16H184V184h32v16Z"/>`,
  "film_f": `<path d="M216,40H40A16,16,0,0,0,24,56V200a16,16,0,0,0,16,16H216a16,16,0,0,0,16-16V56A16,16,0,0,0,216,40ZM184,56h32V72H184ZM72,200H40V184H72ZM72,72H40V56H72Zm48,128H88V184h32Zm0-128H88V56h32Zm48,128H136V184h32Zm0-128H136V56h32Zm48,128H184V184h32v16Z"/>`,
  "cog": `<path d="M128,80a48,48,0,1,0,48,48A48.05,48.05,0,0,0,128,80Zm0,80a32,32,0,1,1,32-32A32,32,0,0,1,128,160Zm88-29.84q.06-2.16,0-4.32l14.92-18.64a8,8,0,0,0,1.48-7.06,107.21,107.21,0,0,0-10.88-26.25,8,8,0,0,0-6-3.93l-23.72-2.64q-1.48-1.56-3-3L186,40.54a8,8,0,0,0-3.94-6,107.71,107.71,0,0,0-26.25-10.87,8,8,0,0,0-7.06,1.49L130.16,40Q128,40,125.84,40L107.2,25.11a8,8,0,0,0-7.06-1.48A107.6,107.6,0,0,0,73.89,34.51a8,8,0,0,0-3.93,6L67.32,64.27q-1.56,1.49-3,3L40.54,70a8,8,0,0,0-6,3.94,107.71,107.71,0,0,0-10.87,26.25,8,8,0,0,0,1.49,7.06L40,125.84Q40,128,40,130.16L25.11,148.8a8,8,0,0,0-1.48,7.06,107.21,107.21,0,0,0,10.88,26.25,8,8,0,0,0,6,3.93l23.72,2.64q1.49,1.56,3,3L70,215.46a8,8,0,0,0,3.94,6,107.71,107.71,0,0,0,26.25,10.87,8,8,0,0,0,7.06-1.49L125.84,216q2.16.06,4.32,0l18.64,14.92a8,8,0,0,0,7.06,1.48,107.21,107.21,0,0,0,26.25-10.88,8,8,0,0,0,3.93-6l2.64-23.72q1.56-1.48,3-3L215.46,186a8,8,0,0,0,6-3.94,107.71,107.71,0,0,0,10.87-26.25,8,8,0,0,0-1.49-7.06Zm-16.1-6.5a73.93,73.93,0,0,1,0,8.68,8,8,0,0,0,1.74,5.48l14.19,17.73a91.57,91.57,0,0,1-6.23,15L187,173.11a8,8,0,0,0-5.1,2.64,74.11,74.11,0,0,1-6.14,6.14,8,8,0,0,0-2.64,5.1l-2.51,22.58a91.32,91.32,0,0,1-15,6.23l-17.74-14.19a8,8,0,0,0-5-1.75h-.48a73.93,73.93,0,0,1-8.68,0,8,8,0,0,0-5.48,1.74L100.45,215.8a91.57,91.57,0,0,1-15-6.23L82.89,187a8,8,0,0,0-2.64-5.1,74.11,74.11,0,0,1-6.14-6.14,8,8,0,0,0-5.1-2.64L46.43,170.6a91.32,91.32,0,0,1-6.23-15l14.19-17.74a8,8,0,0,0,1.74-5.48,73.93,73.93,0,0,1,0-8.68,8,8,0,0,0-1.74-5.48L40.2,100.45a91.57,91.57,0,0,1,6.23-15L69,82.89a8,8,0,0,0,5.1-2.64,74.11,74.11,0,0,1,6.14-6.14A8,8,0,0,0,82.89,69L85.4,46.43a91.32,91.32,0,0,1,15-6.23l17.74,14.19a8,8,0,0,0,5.48,1.74,73.93,73.93,0,0,1,8.68,0,8,8,0,0,0,5.48-1.74L155.55,40.2a91.57,91.57,0,0,1,15,6.23L173.11,69a8,8,0,0,0,2.64,5.1,74.11,74.11,0,0,1,6.14,6.14,8,8,0,0,0,5.1,2.64l22.58,2.51a91.32,91.32,0,0,1,6.23,15l-14.19,17.74A8,8,0,0,0,199.87,123.66Z"/>`,
  "plus": `<path d="M224,128a8,8,0,0,1-8,8H136v80a8,8,0,0,1-16,0V136H40a8,8,0,0,1,0-16h80V40a8,8,0,0,1,16,0v80h80A8,8,0,0,1,224,128Z"/>`,
  "plusc": `<path d="M128,24A104,104,0,1,0,232,128,104.11,104.11,0,0,0,128,24Zm48,112H136v40a8,8,0,0,1-16,0V136H80a8,8,0,0,1,0-16h40V80a8,8,0,0,1,16,0v40h40a8,8,0,0,1,0,16Z"/>`,
  "scissors": `<path d="M157.73,113.13A8,8,0,0,1,159.82,102L227.48,55.7a8,8,0,0,1,9,13.21l-67.67,46.3a7.92,7.92,0,0,1-4.51,1.4A8,8,0,0,1,157.73,113.13Zm80.87,85.09a8,8,0,0,1-11.12,2.08L136,137.7,93.49,166.78a36,36,0,1,1-9-13.19L121.83,128,84.44,102.41a35.86,35.86,0,1,1,9-13.19l143,97.87A8,8,0,0,1,238.6,198.22ZM80,180a20,20,0,1,0-5.86,14.14A19.85,19.85,0,0,0,80,180ZM74.14,90.13a20,20,0,1,0-28.28,0A19.85,19.85,0,0,0,74.14,90.13Z"/>`,
  "sliders": `<path d="M40,88H73a32,32,0,0,0,62,0h81a8,8,0,0,0,0-16H135a32,32,0,0,0-62,0H40a8,8,0,0,0,0,16Zm64-24A16,16,0,1,1,88,80,16,16,0,0,1,104,64ZM216,168H199a32,32,0,0,0-62,0H40a8,8,0,0,0,0,16h97a32,32,0,0,0,62,0h17a8,8,0,0,0,0-16Zm-48,24a16,16,0,1,1,16-16A16,16,0,0,1,168,192Z"/>`,
  "bolt": `<path d="M215.79,118.17a8,8,0,0,0-5-5.66L153.18,90.9l14.66-73.33a8,8,0,0,0-13.69-7l-112,120a8,8,0,0,0,3,13l57.63,21.61L88.16,238.43a8,8,0,0,0,13.69,7l112-120A8,8,0,0,0,215.79,118.17Z"/>`,
  "bell": `<path d="M221.8,175.94C216.25,166.38,208,139.33,208,104a80,80,0,1,0-160,0c0,35.34-8.26,62.38-13.81,71.94A16,16,0,0,0,48,200H88.81a40,40,0,0,0,78.38,0H208a16,16,0,0,0,13.8-24.06ZM128,216a24,24,0,0,1-22.62-16h45.24A24,24,0,0,1,128,216Z"/>`,
  "up": `<path d="M224,144v64a8,8,0,0,1-8,8H40a8,8,0,0,1-8-8V144a8,8,0,0,1,16,0v56H208V144a8,8,0,0,1,16,0ZM93.66,77.66,120,51.31V144a8,8,0,0,0,16,0V51.31l26.34,26.35a8,8,0,0,0,11.32-11.32l-40-40a8,8,0,0,0-11.32,0l-40,40A8,8,0,0,0,93.66,77.66Z"/>`,
  "down": `<path d="M224,144v64a8,8,0,0,1-8,8H40a8,8,0,0,1-8-8V144a8,8,0,0,1,16,0v56H208V144a8,8,0,0,1,16,0Zm-101.66,5.66a8,8,0,0,0,11.32,0l40-40a8,8,0,0,0-11.32-11.32L136,124.69V32a8,8,0,0,0-16,0v92.69L93.66,98.34a8,8,0,0,0-11.32,11.32Z"/>`,
  "copy": `<path d="M216,32H88a8,8,0,0,0-8,8V80H40a8,8,0,0,0-8,8V216a8,8,0,0,0,8,8H168a8,8,0,0,0,8-8V176h40a8,8,0,0,0,8-8V40A8,8,0,0,0,216,32ZM160,208H48V96H160Zm48-48H176V88a8,8,0,0,0-8-8H96V48H208Z"/>`,
  "trash": `<path d="M216,48H176V40a24,24,0,0,0-24-24H104A24,24,0,0,0,80,40v8H40a8,8,0,0,0,0,16h8V208a16,16,0,0,0,16,16H192a16,16,0,0,0,16-16V64h8a8,8,0,0,0,0-16ZM96,40a8,8,0,0,1,8-8h48a8,8,0,0,1,8,8v8H96Zm96,168H64V64H192Z"/>`,
  "link": `<path d="M165.66,90.34a8,8,0,0,1,0,11.32l-64,64a8,8,0,0,1-11.32-11.32l64-64A8,8,0,0,1,165.66,90.34ZM215.6,40.4a56,56,0,0,0-79.2,0L106.34,70.45a8,8,0,0,0,11.32,11.32l30.06-30a40,40,0,0,1,56.57,56.56l-30.07,30.06a8,8,0,0,0,11.31,11.32L215.6,119.6a56,56,0,0,0,0-79.2Z"/>`,
  "play": `<path d="M232.4,114.49,88.32,26.35a16,16,0,0,0-16.2-.3A15.86,15.86,0,0,0,64,39.87V216.13A15.94,15.94,0,0,0,80,232a16.07,16.07,0,0,0,8.36-2.35L232.4,141.51a15.81,15.81,0,0,0,0-27ZM80,215.94V40l143.83,88Z"/>`,
  "pause": `<path d="M200,32H160a16,16,0,0,0-16,16V208a16,16,0,0,0,16,16h40a16,16,0,0,0,16-16V48A16,16,0,0,0,200,32Zm0,176H160V48h40ZM96,32H56A16,16,0,0,0,40,48V208a16,16,0,0,0,16,16H96a16,16,0,0,0,16-16V48A16,16,0,0,0,96,32Zm0,176H56V48H96Z"/>`,
  "check": `<path d="M173.66,98.34a8,8,0,0,1,0,11.32l-56,56a8,8,0,0,1-11.32,0l-24-24a8,8,0,0,1,11.32-11.32L112,148.69l50.34-50.35A8,8,0,0,1,173.66,98.34ZM232,128A104,104,0,1,1,128,24,104.11,104.11,0,0,1,232,128Z"/>`,
  "caret": `<path d="M213.66,101.66l-80,80a8,8,0,0,1-11.32,0l-80-80A8,8,0,0,1,53.66,90.34L128,164.69l74.34-74.35a8,8,0,0,1,11.32,11.32Z"/>`,
  "minus": `<path d="M224,128a8,8,0,0,1-8,8H40a8,8,0,0,1,0-16H216A8,8,0,0,1,224,128Z"/>`,
  "arrowr": `<path d="M221.66,133.66l-72,72a8,8,0,0,1-11.32-11.32L196.69,136H40a8,8,0,0,1,0-16H196.69L138.34,61.66a8,8,0,0,1,11.32-11.32l72,72A8,8,0,0,1,221.66,133.66Z"/>`,
  "x": `<path d="M205.66,194.34a8,8,0,0,1-11.32,11.32L128,139.31,61.66,205.66a8,8,0,0,1-11.32-11.32L116.69,128,50.34,61.66A8,8,0,0,1,61.66,50.34L128,116.69l66.34-66.35a8,8,0,0,1,11.32,11.32L139.31,128Z"/>`,
  "user": `<path d="M128,24A104,104,0,1,0,232,128,104.11,104.11,0,0,0,128,24ZM74.08,197.5a64,64,0,0,1,107.84,0,87.83,87.83,0,0,1-107.84,0ZM96,120a32,32,0,1,1,32,32A32,32,0,0,1,96,120Z"/>`,
  "send": `<path d="M227.32,28.68a16,16,0,0,0-15.66-4.08l-.15,0L19.57,82.84a16,16,0,0,0-2.49,29.8L102,154l41.3,84.87A15.86,15.86,0,0,0,157.74,248q.69,0,1.38-.06a15.88,15.88,0,0,0,14-11.51l58.2-191.94c0-.05,0-.1,0-.15A16,16,0,0,0,227.32,28.68Z"/>`,
  "radio": `<path d="M128,88a40,40,0,1,0,40,40A40,40,0,0,0,128,88Zm0,64a24,24,0,1,1,24-24A24,24,0,0,1,128,152Z"/>`,
  "clock": `<path d="M128,24A104,104,0,1,0,232,128,104.11,104.11,0,0,0,128,24Zm0,192a88,88,0,1,1,88-88A88.1,88.1,0,0,1,128,216Zm64-88a8,8,0,0,1-8,8H128a8,8,0,0,1-8-8V72a8,8,0,0,1,16,0v48h48A8,8,0,0,1,192,128Z"/>`,
  "chart": `<path d="M224,200h-8V40a8,8,0,0,0-8-8H152a8,8,0,0,0-8,8V80H96a8,8,0,0,0-8,8v40H48a8,8,0,0,0-8,8v64H32a8,8,0,0,0,0,16H224a8,8,0,0,0,0-16Z"/>`,
  "folder": `<path d="M245,110.64A16,16,0,0,0,232,104H216V88a16,16,0,0,0-16-16H130.67L102.94,51.2a16.14,16.14,0,0,0-9.6-3.2H40A16,16,0,0,0,24,64V208h0a8,8,0,0,0,8,8H211.1a8,8,0,0,0,7.59-5.47l28.49-85.47A16.05,16.05,0,0,0,245,110.64Z"/>`,
  "plug": `<path d="M237.66,18.34a8,8,0,0,0-11.32,0l-52.4,52.41-5.37-5.38a32.05,32.05,0,0,0-45.26,0L100,88.69l-6.34-6.35A8,8,0,0,0,82.34,93.66L88.69,100,65.37,123.31a32,32,0,0,0,0,45.26l5.38,5.37-52.41,52.4a8,8,0,0,0,11.32,11.32l52.4-52.41,5.37,5.38a32,32,0,0,0,45.26,0L156,167.31l6.34,6.35a8,8,0,0,0,11.32-11.32L167.31,156l23.32-23.31a32,32,0,0,0,0-45.26l-5.38-5.37,52.41-52.4A8,8,0,0,0,237.66,18.34Z"/>`,
  "warn": `<path d="M128,24A104,104,0,1,0,232,128,104.11,104.11,0,0,0,128,24Zm-8-80V80a8,8,0,0,1,16,0v56a8,8,0,0,1-16,0Zm20,36a12,12,0,1,1-12-12A12,12,0,0,1,140,172Z"/>`,
  "cloud": `<path d="M192,96a64.07,64.07,0,0,0-58.67,38.67A48,48,0,0,0,88,128a48,48,0,0,0,0,96h104a64,64,0,0,0,0-128Z"/>`,
  "globe": `<path d="M128,24A104,104,0,1,0,232,128,104.11,104.11,0,0,0,128,24Zm87.67,96H175.87c-1.89-28.79-11.83-54.89-26.65-72.93A88.19,88.19,0,0,1,215.67,120ZM128,40.16c14.28,18.06,23.59,44,24.18,79.84H103.82C104.41,84.15,113.72,58.22,128,40.16ZM40.33,120A88.19,88.19,0,0,1,106.78,47.07C92,65.11,82,91.21,80.13,120ZM40.33,136H80.13c1.89,28.79,11.83,54.89,26.65,72.93A88.19,88.19,0,0,1,40.33,136Zm87.67,79.84c-14.28-18.06-23.59-44-24.18-79.84h48.36C151.59,171.85,142.28,197.78,128,215.84Zm21.22-7.07C164,190.89,174,164.79,175.87,136h39.8A88.19,88.19,0,0,1,149.22,208.77Z"/>`,
  "heart": `<path d="M128 224 34 134C-5 95 22 32 73 32c22 0 42 13 55 31 13-18 33-31 55-31 51 0 78 63 39 102z"/>`,
  "bookmark": `<path d="M64 24h128a8 8 0 0 1 8 8v200l-72-45-72 45V32a8 8 0 0 1 8-8z"/>`,
  "search": `<path d="M112 24a88 88 0 1 0 53 158l50 50a12 12 0 0 0 17-17l-50-50a88 88 0 0 0-70-141zm0 24a64 64 0 1 1 0 128 64 64 0 0 1 0-128z"/>`,
  "archive": `<path d="M32 40a16 16 0 0 1 16-16h160a16 16 0 0 1 16 16v32H32zm8 48h176v120a24 24 0 0 1-24 24H64a24 24 0 0 1-24-24zm56 32v16h64v-16z"/>`,
  "image": `<path d="M216 32H40a16 16 0 0 0-16 16v160a16 16 0 0 0 16 16h176a16 16 0 0 0 16-16V48a16 16 0 0 0-16-16zm0 176H40v-24l48-48 40 40 24-24 64 64zm-40-112a16 16 0 1 1 32 0 16 16 0 0 1-32 0z"/>`,
  "target": `<path d="M128 24a104 104 0 1 0 0 208 104 104 0 0 0 0-208zm0 24a80 80 0 1 1 0 160 80 80 0 0 1 0-160zm0 32a48 48 0 1 0 0 96 48 48 0 0 0 0-96zm0 24a24 24 0 1 1 0 48 24 24 0 0 1 0-48z"/>`,
  "alert": `<path d="M128 24 8 232h240L128 24zm0 48 78 136H50l78-136zm-8 40v52h16v-52zm8 64a10 10 0 1 0 0 20 10 10 0 0 0 0-20z"/>`,
  "stick": `<circle cx="128" cy="44" r="24"/><path d="M128 76v76M128 152l-40 72M128 152l40 72M72 108h112" stroke="currentColor" stroke-width="18" stroke-linecap="round" fill="none"/>`,
  "sparkles": `<path d="M128 16 151 89l73 23-73 23-23 73-23-73-73-23 73-23zm80 144 10 32 32 10-32 10-10 32-10-32-32-10 32-10zm-144 8 8 24 24 8-24 8-8 24-8-24-24-8 24-8z"/>`,
  "quiz": `<path d="M208 32H48a16 16 0 0 0-16 16v160a16 16 0 0 0 16 16h160a16 16 0 0 0 16-16V48a16 16 0 0 0-16-16zm-80 160a12 12 0 1 1 0-24 12 12 0 0 1 0 24zm8-46v2a8 8 0 0 1-16 0v-8a8 8 0 0 1 8-8 20 20 0 1 0-20-20 8 8 0 0 1-16 0 36 36 0 1 1 44 34z"/>`,
  "undo": `<path d="M232,144a64.07,64.07,0,0,1-64,64H80a8,8,0,0,1,0-16h88a48,48,0,0,0,0-96H51.31l34.35,34.34a8,8,0,0,1-11.32,11.32l-48-48a8,8,0,0,1,0-11.32l48-48A8,8,0,0,1,85.66,45.66L51.31,80H168A64.07,64.07,0,0,1,232,144Z"/>`,
  "shuffle": `<path d="M237.66,178.34a8,8,0,0,1,0,11.32l-24,24a8,8,0,0,1-11.32-11.32L212.69,192H200.94a72.12,72.12,0,0,1-58.59-30.15l-41.72-58.4A56.1,56.1,0,0,0,55.06,80H32a8,8,0,0,1,0-16H55.06a72.12,72.12,0,0,1,58.59,30.15l41.72,58.4A56.1,56.1,0,0,0,200.94,176h11.75l-10.35-10.34a8,8,0,0,1,11.32-11.32ZM143,107a8,8,0,0,0,11.16-1.86l1.2-1.67A56.1,56.1,0,0,1,200.94,80h11.75L202.34,90.34a8,8,0,0,0,11.32,11.32l24-24a8,8,0,0,0,0-11.32l-24-24a8,8,0,0,0-11.32,11.32L212.69,64H200.94a72.12,72.12,0,0,0-58.59,30.15l-1.2,1.67A8,8,0,0,0,143,107Zm-30,42a8,8,0,0,0-11.16,1.86l-1.2,1.67A56.1,56.1,0,0,1,55.06,176H32a8,8,0,0,0,0,16H55.06a72.12,72.12,0,0,0,58.59-30.15l1.2-1.67A8,8,0,0,0,113,149Z"/>`,
  "dots": `<circle cx="60" cy="128" r="18"/><circle cx="128" cy="128" r="18"/><circle cx="196" cy="128" r="18"/>`,
  "share": `<path d="M208 32a32 32 0 1 0 31 40l-94 50a32 32 0 1 0 0 12l94 50a32 32 0 1 0 8-17l-94-50a32 32 0 0 0 0-8l94-50a32 32 0 0 0-39-27z"/>`
};

const ic = n => `<svg viewBox="0 0 256 256" aria-hidden="true">${I[n] || ""}</svg>`;
const navIc = (n, v) => ic(S.view === v && I[n + "_f"] ? n + "_f" : n);

const fmt = s => {
  s = Math.max(0, Math.round(s || 0));
  const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60);
  return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(s % 60).padStart(2, "0");
};
const fmtLen = s => fmt(s);
const fmtK = n => n >= 1e6 ? (n / 1e6).toFixed(1) + "M" : n >= 1e3 ? (n / 1e3).toFixed(1) + "K" : n;

/* ============================================================ Global App State */
const S = {
  view: "library",
  stab: "ai",         // settings tab: ai, apps, speech, storage
  jobs: [],
  accounts: [],
  status: {
    user: { name: "Studio Director", role: "admin" },
    ai: { ready: false, provider: "Ollama (on this machine)", model: "qwen3.5:9b", processing_mode: "maximum_quality" },
    styles: { bounce: "Bounce Word", hype: "MrBeast (Hype)", clean: "Modern Clean", neon_glow: "Neon Glow" },
    layouts: { fit_canvas: "Fit Full Video (Hook + Captions)", face_center: "Smart Face Center", gameplay: "Active speaker tracking", split: "Split screen (Host/Guest)", blur: "Blurred fill", crop: "Fill screen" }
  },
  gdrive: { connected: false, email: "", folder_name: "ClipForge Clips", has_credentials: false },
  sel: new Set(),
  expandedBriefs: new Set(),
  jobOpen: new Map()
};

const D = { jid: null, cid: null, sig: "" };

const PITCH_OPTIONS = [
  ["none", "Original voice"],
  ["pace_up", "Original voice, 3% faster (most natural)"],
  ["pace_calm", "Original voice, calmer pace"],
  ["micro_up", "Barely higher (+1.5%)"],
  ["micro_down", "Barely warmer (−1.5%)"],
  ["shield_subtle_up", "Slightly higher (+3%)"],
  ["shield_subtle_down", "Slightly deeper (−3%)"],
  ["stealth_cloak", "Higher and faster (+4%)"],
  ["deep_radio", "Radio deep (−6%)"],
];
const pitchOptionsHtml = (sel = "none") =>
  PITCH_OPTIONS.map(([v, l]) => `<option value="${v}" ${v === sel ? "selected" : ""}>${l}</option>`).join("");
const pitchPreviewBtns = (forId, src = "") =>
  `<span class="pitch-preview-row" style="display:flex;gap:6px;margin-top:6px">
    <button type="button" class="btn sm" data-act="pitchpreview" data-for="${forId}" data-src="${src}">▶ Preview</button>
    <button type="button" class="btn sm ghost" data-act="pitchpreview" data-for="${forId}" data-src="${src}" data-orig="1">Original</button>
  </span>`;
let pitchAudio = null;

/* ============================================================ API Helper */
async function api(path, opt = {}) {
  let r;
  try {
    r = await fetch(path, opt);
  } catch (e) {
    if (e?.name === "AbortError") throw e;
    throw new Error("Can't reach the Hookline server. Check that it is still running.");
  }
  if (!r.ok) {
    let d = r.statusText;
    try {
      const body = await r.json();
      d = body.detail || body.message || d;
      if (Array.isArray(d)) {
        d = d.map(item => {
          const loc = Array.isArray(item.loc) ? item.loc.slice(1).join(".") : "";
          return `${loc ? `${loc}: ` : ""}${item.msg || "Invalid request"}`;
        }).join("; ");
      } else if (typeof d !== "string") {
        d = JSON.stringify(d);
      }
    } catch {}
    throw new Error(d || `Request failed (${r.status})`);
  }
  return r.json();
}
const send = (path, body, method = "POST") => api(path, {
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body ?? {})
});

function toast(msg, kind = "ok", title = "") {
  if (!msg) return;
  const container = $("#toasts");
  if (!container) return;

  const icons = {
    ok: "✓",
    bad: "✕",
    warn: "⚠️",
    info: "ℹ️",
    loading: "⏳"
  };

  const defaultTitles = {
    ok: "Success",
    bad: "Error",
    warn: "Attention",
    info: "Notice",
    loading: "Processing"
  };

  const t = document.createElement("div");
  t.className = `toast toast-${kind}`;
  t.setAttribute("role", "status");

  const toastTitle = title || defaultTitles[kind] || "Notification";
  const iconSymbol = icons[kind] || icons.ok;

  t.innerHTML = `
    <div class="toast-indicator">
      <span class="toast-indicator-icon">${iconSymbol}</span>
    </div>
    <div class="toast-content">
      <div class="toast-header">
        <span class="toast-title">${esc(toastTitle)}</span>
        <button type="button" class="toast-dismiss-btn" aria-label="Dismiss">&times;</button>
      </div>
      <div class="toast-msg">${esc(msg)}</div>
    </div>
    <div class="toast-progress"></div>
  `;

  // Dismiss button click
  t.querySelector(".toast-dismiss-btn")?.addEventListener("click", () => {
    t.classList.add("toast-leaving");
    setTimeout(() => t.remove(), 200);
  });

  container.append(t);

  // Auto-dismiss duration
  const dur = kind === "bad" ? 6500 : (kind === "loading" ? 12000 : 3600);
  const timer = setTimeout(() => {
    t.classList.add("toast-leaving");
    setTimeout(() => t.remove(), 250);
  }, dur);

  // Pause on hover
  t.addEventListener("mouseenter", () => {
    t.style.animationPlayState = "paused";
    clearTimeout(timer);
  });
}

function setStageLoading(active, msg = "Rendering with GPU NVENC...", sub = "Hardware Acceleration Active") {
  const frame = $("#stageCanvasFrame");
  if (!frame) return;
  let overlay = $("#stageLoadingOverlay");
  if (active) {
    if (!overlay) {
      overlay = document.createElement("div");
      overlay.id = "stageLoadingOverlay";
      overlay.className = "stage-loading-overlay";
      overlay.innerHTML = `
        <div class="stage-spinner-ring"></div>
        <div class="stage-loading-msg">${esc(msg)}</div>
        <div class="stage-loading-sub">${esc(sub)}</div>
      `;
      frame.appendChild(overlay);
    } else {
      const msgEl = overlay.querySelector(".stage-loading-msg");
      const subEl = overlay.querySelector(".stage-loading-sub");
      if (msgEl) msgEl.textContent = msg;
      if (subEl) subEl.textContent = sub;
      overlay.style.display = "flex";
    }
  } else if (overlay) {
    overlay.style.display = "none";
  }
}

const cache = new WeakMap();
function put(el, html) {
  if (el && cache.get(el) !== html) {
    cache.set(el, html);
    el.innerHTML = html;
  }
}

function ask(title, text, okLabel = "Confirm", danger = false) {
  return new Promise(res => {
    const d = $("#formdlg");
    d.innerHTML = `<form method="dialog" class="dlg">
      <h2>${esc(title)}</h2>
      <p class="help">${esc(text)}</p>
      <div class="dlg-foot">
        <button class="btn" value="no">Cancel</button>
        <button class="btn ${danger ? "danger" : "primary"}" value="yes" autofocus>${esc(okLabel)}</button>
      </div>
    </form>`;
    d.onclose = () => res(d.returnValue === "yes");
    d.returnValue = "no";
    d.showModal();
  });
}

/* ============================================================ Shell & Navigation */
function drawShell() {
  const navItem = (v, icon, label, extra = "") => `
    <button class="nav-item ${S.view === v ? "on" : ""}" data-act="go" data-v="${esc(v)}" title="${esc(label)}">
      ${icon}
      <span class="label">${esc(label)}</span>
      ${extra}
    </button>`;

  const w = S.jobs.filter(j => ["queued", "running"].includes(j.status)).length;
  const workingBadge = w ? `<span class="working" title="${w} working now"><i></i>${w} working</span>` : S.jobs.length ? `<span class="count">${S.jobs.length}</span>` : "";

  put($("#nav"),
    `<h4><span>Clipping</span></h4>` +
    navItem("overview", navIc("home", "overview"), "New project") +
    navItem("library", navIc("film", "library"), "Projects", workingBadge) +
    navItem("chat", ic("bolt"), "AI Assistant") +
    `<h4><span>Quiz</span></h4>` +
    navItem("quiz", ic("quiz"), "Quiz Studio") +
    `<h4><span>Animation</span></h4>` +
    navItem("metaphor", ic("stick"), "Metaphor Shorts")
  );
  put($("#menuBtn"), ic("menu"));
  put($("#collapseBtn"), ic("arrowr"));

  const k = S.status.ai;
  const aiDecision = k?.decision || {};
  const isCloudActive = Boolean(k?.free_api_working);
  const aiBadgeLabel = isCloudActive
    ? "Online"
    : (k?.ollama_ready || k?.ready ? "Local Ollama" : (k?.connected ? "Model missing" : "AI offline"));
  const aiModelLabel = isCloudActive
    ? (aiDecision.model || k?.model || "Gemini")
    : (k?.ready ? (k.model || "No model loaded") : (k?.connected ? "Primary model missing" : "Connect an AI engine"));
  put($("#foot"),
    (k ? `<button class="ai-card ${S.view === "settings" ? "on" : ""}" data-act="go" data-v="settings" data-tab="ai" title="${esc(aiDecision.reason || k.provider || "AI engine")}">
      <span class="ai-ic">${ic("bolt")}</span>
      <span class="ai-tx">
        <small><span class="led ${k.ready ? "" : "no"}"></span>${aiBadgeLabel}</small>
        <b>${esc(aiModelLabel)}</b>
      </span>
    </button>` : "") +
    `<div class="me">
      <button class="me-btn" data-act="go" data-v="settings">
        <span class="avatar" style="background:#C5F23A;color:#101311;font-weight:800">HL</span>
        <span class="who">
          <b>Settings</b>
          <span>AI Engine, Pipeline, Apps</span>
        </span>
      </button>
    </div>`
  );

  let title = { overview: "Clip Studio", library: "Projects", chat: "AI Assistant", settings: "Settings", quiz: "Quiz Studio", metaphor: "Metaphor Shorts" }[S.view] || "Clip Studio";
  let sub = S.view === "overview" ? "Import a video, let AI find the best moments, then edit and export." : "Every clipping project: in progress, finished and failed.";
  if (S.view === "chat") sub = "Brainstorm hooks, scripts, and clip ideas.";
  if (S.view === "quiz") sub = "Turn a pasted quiz into an animated countdown video.";
  if (S.view === "metaphor") sub = "Animated stick-figure shorts: two labeled characters act out a life lesson.";
  if (S.view === "settings") sub = "AI models, Google Drive, publishing, and storage.";
  put($("#title"), `<span>${esc(title)}</span>`);
  put($("#subtitle"), esc(sub));

  let act = "";
  if (S.view === "library" || S.view === "overview") {
    const gdPill = S.gdrive?.connected
      ? `<button type="button" class="gdrive-top-btn on" data-act="opengdrivetab" title="Google Drive: ${esc(S.gdrive.email || "")} (${esc(S.gdrive.folder_name || "ClipForge Clips")})">
          <span style="color:#007588;font-weight:900">▲</span> <span>${esc(S.gdrive.email ? S.gdrive.email.split("@")[0] : "Drive Connected")}</span>
         </button>`
      : `<button type="button" class="gdrive-top-btn" data-act="opengdrivetab" title="Connect Google Drive to sync clips to your mobile phone for TikTok">
          <span style="color:#007588;font-weight:900">▲</span> <span>Connect Drive</span>
         </button>`;
    const recentOpen = localStorage.getItem("hl_recent_open") === "1";
    const recentBtn = `<button type="button" class="btn sm ghost recent-top-btn ${recentOpen ? "on" : ""}" data-act="togglerecent" aria-expanded="${recentOpen}" title="${recentOpen ? "Hide" : "Show"} recent projects">${ic("film")}<span>Recent projects</span>${S.jobs.length ? `<span class="count">${S.jobs.length}</span>` : ""}</button>`;
    act = S.view === "overview" ? `${recentBtn}${gdPill}` : `${gdPill}
           <button class="btn primary" data-act="focusurl">${ic("plusc")}Create clips</button>`;
  }
  if (S.view === "quiz") act = `<button class="btn primary" data-act="qz-new">${ic("plusc")}New quiz</button>`;
  put($("#actions"), act);
}

const ROUTES = { overview: "", library: "videos", chat: "chat", settings: "settings", quiz: "quiz", metaphor: "metaphor" };
function pathFor(v, tab) {
  if (v === "settings") return "/app/settings" + (tab ? "/" + tab : "");
  if (v === "quiz") return "/app/quiz" + (tab ? "/" + tab : "");
  if (v === "library") return "/app/videos" + (tab ? "/" + tab : "");
  return "/app" + (ROUTES[v] ? "/" + ROUTES[v] : "");
}

function routeFromPath(pathname) {
  const path = String(pathname || "/").replace(/\/+$/, "") || "/";
  if (path === "/" || path === "/app") return { view: "overview" };
  const videosMatch = path.match(/^\/app\/videos(?:\/([^/]+(?:\/clip\/[^/]+|\/timeline)?))?$/);
  if (videosMatch) return { view: "library", tab: videosMatch[1] || "" };
  if (path === "/app/chat") return { view: "chat" };
  const quizMatch = path.match(/^\/app\/quiz(?:\/(.+))?$/);
  if (quizMatch) return { view: "quiz", tab: quizMatch[1] || "" };
  if (path === "/app/metaphor") return { view: "metaphor" };

  const settingsMatch = path.match(/^\/app\/settings(?:\/([^/]+))?$/);
  if (settingsMatch) {
    const tabs = new Set(["ai", "gdrive", "apps", "speech", "storage"]);
    const tab = settingsMatch[1] || "ai";
    return { view: "settings", tab: tabs.has(tab) ? tab : "ai" };
  }

  return null;
}

function go(v, tab, { historyMode = "push" } = {}) {
  S.view = v;
  if (v === "settings") S.stab = tab || "ai";
  if (historyMode !== "none") {
    history[historyMode === "replace" ? "replaceState" : "pushState"]({ v, tab }, "", pathFor(v, tab));
  }
  $("#app").classList.remove("open");
  $("#menuBtn")?.setAttribute("aria-expanded", "false");

  const view = $("#view");
  if (window._gaStop) { window._gaStop(); window._gaStop = null; }

  $("#heroSlot").innerHTML = v === "overview" ? `
    <section class="hero home-layout">
      <div id="add"></div>
      <aside id="ov" class="home-side" aria-label="Recent projects"></aside>
    </section>` : "";

  if (v === "overview") view.innerHTML = "";
  else if (v === "library") view.innerHTML = `
    <div class="job-filter">
      <div id="jobtabs" class="job-tabs" role="tablist"></div>
      <input id="jobq" type="search" placeholder="Search projects" aria-label="Search projects" value="${esc(S.jq || "")}">
    </div>
    <div id="jobs"></div>`;
  else if (v === "chat") view.innerHTML = `<div id="chatview"></div>`;
  else if (v === "settings") view.innerHTML = `<div id="sform"></div>`;
  else if (v === "quiz") view.innerHTML = `<div id="quizview"></div>`;
  else if (v === "metaphor") view.innerHTML = `<div id="metaphorview"></div>`;
  else view.innerHTML = `<div id="add"></div><div id="jobs"></div>`;

  if ($("#add")) drawAdd(v === "overview" ? "hero" : "compact");

  if (v === "settings") { SETTINGS_SIG = ""; drawSettings(); }
  else if (v === "chat") { CHAT_SIG = ""; drawChat(); }
  else if (v === "quiz") openQuizStudio();
  else if (v === "metaphor") openMetaphorStudio();
  render();
  $("#main").scrollTo(0, 0);
}

let ROUTED_DLG = null;
function routeDialog(dlg, path) {
  if (!dlg || (ROUTED_DLG?.dlg === dlg && ROUTED_DLG.path === path)) return;
  const base = location.pathname === path ? path.replace(/\/(clip\/[^/]+|timeline)$/, "") : location.pathname;
  if (location.pathname !== path) history.pushState({ v: S.view, dlg: true }, "", path);
  const entry = ROUTED_DLG = { dlg, path };
  dlg.addEventListener("close", () => {
    if (ROUTED_DLG === entry) ROUTED_DLG = null;
    if (location.pathname !== path) return;
    if (history.state?.dlg) history.back();
    else history.replaceState({ v: S.view }, "", base);
  }, { once: true });
}

async function applyVideosRoute(tab) {
  const [jid, kind, cid] = String(tab || "").split("/");
  if (!jid) return;
  if (!S.jobs.length) await tick();
  S.jobOpen.set(jid, true);
  if (S.view === "library") drawJobs();
  if (kind === "clip" && cid) openClip(jid, decodeURIComponent(cid));
  else if (kind === "timeline") openTimelineEditor(jid);
  else requestAnimationFrame(() => $(`.job[data-job="${CSS.escape(jid)}"]`)?.scrollIntoView({ block: "start", behavior: "smooth" }));
}

function navigateToCurrentLocation() {
  const route = routeFromPath(location.pathname);
  if (ROUTED_DLG && ROUTED_DLG.path !== location.pathname && ROUTED_DLG.dlg.open) ROUTED_DLG.dlg.close();
  if (!route) {
    go("library", undefined, { historyMode: "replace" });
    return;
  }
  if (route.view === "library" && S.view === "library" && $("#jobs")) { applyVideosRoute(route.tab); return; }
  go(route.view, route.tab, { historyMode: "none" });
  if (route.view === "library") applyVideosRoute(route.tab);
}

window.addEventListener("popstate", navigateToCurrentLocation);

/* ============================================================ TikTok Screen Overlay */
const TIKTOK_UI_SVG = `<svg class="tk-ui" viewBox="0 0 1080 1920" preserveAspectRatio="none" aria-hidden="true">
  <defs>
    <linearGradient id="tkTop" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#000" stop-opacity=".35"/><stop offset="1" stop-color="#000" stop-opacity="0"/></linearGradient>
    <linearGradient id="tkBot" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".45"/></linearGradient>
  </defs>
  <rect width="1080" height="240" fill="url(#tkTop)"/>
  <rect y="1480" width="1080" height="440" fill="url(#tkBot)"/>
  <g font-family="-apple-system, Segoe UI, Roboto, sans-serif" font-weight="700" fill="#fff" text-anchor="middle">
    <text x="440" y="132" font-size="38" fill-opacity=".65">Following</text>
    <text x="650" y="132" font-size="38">For You</text>
    <rect x="618" y="152" width="64" height="6" rx="3"/>
    <circle cx="1002" cy="118" r="24" fill="none" stroke="#fff" stroke-width="6"/><path d="M1019 135 l20 20" stroke="#fff" stroke-width="7" stroke-linecap="round"/>
    <circle cx="1002" cy="900" r="50" fill="#d9d9d9" stroke="#fff" stroke-width="4"/>
    <circle cx="1002" cy="952" r="20" fill="#FE2C55"/><path d="M1002 942 v20 M992 952 h20" stroke="#fff" stroke-width="5"/>
    <path d="M1002 1105 l-44 -44 a26 26 0 0 1 44 -36 a26 26 0 0 1 44 36 z"/><text x="1002" y="1158" font-size="30">248K</text>
    <path d="M960 1258 a42 38 0 1 1 22 33 l-26 12 z"/><text x="1002" y="1338" font-size="30">1,842</text>
    <path d="M976 1390 h52 v76 l-26 -20 l-26 20 z"/><text x="1002" y="1510" font-size="30">42K</text>
    <path d="M1048 1580 l-40 -38 v22 c-40 0 -62 18 -70 52 c16 -20 36 -26 70 -26 v22 z"/><text x="1002" y="1660" font-size="30">14K</text>
    <circle cx="1002" cy="1760" r="44" fill="#222" stroke="#555" stroke-width="14"/>
  </g>
  <g font-family="-apple-system, Segoe UI, Roboto, sans-serif" fill="#fff">
    <text x="40" y="1700" font-size="40" font-weight="700">@yourhandle</text>
    <text x="40" y="1760" font-size="34">Your post caption #fyp</text>
    <text x="40" y="1830" font-size="32">♫ original sound</text>
  </g>
</svg>`;
const TIKTOK_SAFE_SVG = `<svg class="tk-safe" viewBox="0 0 1080 1920" preserveAspectRatio="none" aria-hidden="true">
  <path fill-rule="evenodd" fill="#FE2C55" fill-opacity=".22" d="M0 0H1080V1920H0Z M60 108V1600H960V108Z"/>
  <rect x="60" y="108" width="900" height="1492" fill="none" stroke="#FE2C55" stroke-width="4" stroke-dasharray="18 12"/>
</svg>`;

/* ============================================================ Composer Add Bar */
const PICK_HELP = {
  ai: "The AI finds the best moments and renders them straight away. You set how many and how long.",
  review: "The AI lists every strong moment with a score and a quote. You tick the ones you want, then render. No count needed.",
  notes: "Paste anything: timestamps, chapter lists, topics, or a whole doc. Each timestamp line becomes one clip (a range keeps your start and end; a single time uses the lengths below). Topic and doc text is read by the AI, which finds the moments that match it. You review everything before it renders."
};

const PICK_TIPS = {
  ai: "Fully automatic. The AI scores every part of the video (Gemini also watches it when connected), a panel of AI editors checks the best ones, and your chosen number of clips render straight away. Use it when you want results fast.",
  review: "Same AI search, but nothing renders yet. You get a list of every strong moment with its score, hook and quote, tick the ones you want, then render. Use it when you want control without hunting yourself.",
  notes: "Bring your own plan. Paste timestamps, chapters, topics, or a doc (or all of them mixed). Timestamps become clips exactly where you said; topics and doc text tell the AI what to look for. You review the list before anything renders."
};

const DRAFT = {
  link: null, file: null, busy: false, activeTab: "youtube", workflowMode: "auto",
  sourceProject: null, fetchingSource: false, fetchProgress: 0,
  fetchMessage: "", fetchError: "",
  scan: null, scanKey: "", scanSel: [], scanning: false, scanProgress: 0, scanMessage: "", scanError: "", hints: "", pickMode: "ai", scanMode: ""
};

function drawAdd(variant) {
  const box = $("#add");
  if (!box) return;
  const isYt = DRAFT.activeTab === "youtube";
  const aiMode = (S.status && S.status.ai && S.status.ai.processing_mode) || "maximum_quality";
  const captionStyleTiles = CAPTION_STYLE_OPTIONS.map(style => `
    <button type="button" class="tile-o" data-seg="o_style" data-v="${style.id}" aria-pressed="${style.id === "classic_viral"}">
      <span class="cap-prev cap-look-${style.id}">${esc(style.lead)} <b>${esc(style.accent)}</b></span>
      ${esc(style.label)}
    </button>`).join("");

  box.innerHTML = `
    <form class="composer ${variant === "hero" ? "big" : "compact"}" id="addform">
      <section class="workflow-picker" aria-labelledby="workflowPickerTitle">
        <div class="composer-section-label workflow-step">
          <span>1</span>
          <div><strong id="workflowPickerTitle">Choose how to clip</strong></div>
        </div>
        <div class="workflow-options" role="group" aria-label="Clipping workflow">
          <button type="button" class="workflow-option ${DRAFT.workflowMode === "auto" ? "active" : ""}"
                  data-act="selectworkflow" data-workflow="auto" aria-pressed="${DRAFT.workflowMode === "auto"}">
            <span class="workflow-option-icon ai">${ic("sparkles")}</span>
            <span class="workflow-option-copy">
              <strong>AI auto-clipping</strong>
              <small>Find standout moments and build clips for me.</small>
            </span>
            <span class="workflow-option-radio" aria-hidden="true"></span>
          </button>
          <button type="button" class="workflow-option ${DRAFT.workflowMode === "custom" ? "active" : ""}"
                  data-act="selectworkflow" data-workflow="custom" aria-pressed="${DRAFT.workflowMode === "custom"}">
            <span class="workflow-option-icon custom">${ic("scissors")}</span>
            <span class="workflow-option-copy">
              <strong>Custom clipping</strong>
              <small>Choose exact moments yourself on a timeline.</small>
            </span>
            <span class="workflow-option-radio" aria-hidden="true"></span>
          </button>
        </div>
      </section>

      <div class="composer-section-label">
        <span>2</span>
        <div><strong>Add your video</strong></div>
        <div class="composer-source-tabs" role="tablist" aria-label="Video source">
          <button type="button" class="source-tab ${isYt ? "active" : ""}" data-tab="youtube" role="tab" aria-selected="${isYt}">
            <span class="source-tab-icon">${ic("link")}</span>
            <span class="source-tab-label">Paste link</span>
          </button>
          <button type="button" class="source-tab ${!isYt ? "active" : ""}" data-tab="upload" role="tab" aria-selected="${!isYt}">
            <span class="source-tab-icon">${ic("up")}</span>
            <span class="source-tab-label">Upload file</span>
          </button>
        </div>
      </div>

      <!-- Tab Content 1: YouTube / Web URL Stream Input -->
      <div class="composer-pane" id="pane_youtube" style="display: ${isYt ? "block" : "none"}">
        <div class="composer-input-wrap">
          <div class="composer-input-field">
            <span class="input-lens-icon">${ic("link")}</span>
            <input id="url" type="url" placeholder="https://youtube.com/watch?v=..." autocomplete="off" aria-label="Video link" value="${DRAFT.link?.url || ""}">
            ${DRAFT.link ? `<button type="button" class="input-clear-btn" data-act="clearlink" title="Clear link">${ic("x")}</button>` : ""}
          </div>
        </div>
      </div>

      <!-- Tab Content 2: Minimalist Drag & Drop Zone -->
      <div class="composer-pane" id="pane_upload" style="display: ${!isYt ? "block" : "none"}">
        <div class="minimal-dropzone" id="composerDropzone" data-act="pickfile">
          <div class="dropzone-glow-ring"></div>
          <div class="dropzone-body">
            <div class="dropzone-icon-bubble">${ic("up")}</div>
            <div class="dropzone-text-group">
              <span class="dropzone-main-text">Drag & drop your podcast or video file here</span>
              <span class="dropzone-sub-text">or <strong class="dropzone-highlight">click to browse</strong> from your computer</span>
            </div>
            <div class="dropzone-format-tags">
              <span>MP4</span><span>MOV</span><span>MKV</span><span>WEBM</span><span>Up to 4K</span>
            </div>
          </div>
        </div>
      </div>

      <!-- Interactive File / Link Preview Card (Attachment) -->
      <div class="att" id="att"><div><div class="att-in" id="attIn"></div></div></div>

      <section class="pick-step workflow-auto-setting" ${DRAFT.workflowMode === "custom" ? "hidden" : ""}>
        <div class="composer-section-label">
          <span>3</span>
          <div><strong>Pick the moments</strong></div>
        </div>
        <div class="pick-body">
          <div class="seg pick-modes" role="group" aria-label="How to pick moments">
            ${[["ai", "AI picks", "Renders right away"], ["review", "Review first", "AI lists, you choose"], ["notes", "My timestamps", "Times, topics or docs"]].map(([v, label, sub]) =>
              `<button type="button" data-act="pickmode" data-v="${v}" data-tip="${esc(PICK_TIPS[v])}" aria-describedby="pickTip_${v}" aria-pressed="${DRAFT.pickMode === v}"><span class="tip-i" aria-hidden="true">i</span>${label}<small>${sub}</small></button>`).join("")}
          </div>
          ${Object.entries(PICK_TIPS).map(([v, tip]) => `<span id="pickTip_${v}" hidden>${esc(tip)}</span>`).join("")}
          <p class="setting-help pick-help" id="pickHelp"></p>
          <div class="pick-notes" data-pick="notes">
            <textarea id="clipHints" rows="6" aria-label="Pasted timestamps, topics or notes" aria-describedby="pickHelp"
                      placeholder="Paste timestamps, topics or a doc, mixed is fine. For example:&#10;Why sleep matters 0:15:12-0:15:48&#10;The morning routine 1:02:30&#10;Find the part where he talks about his first failed business&#10;Topics: money mistakes, discipline, AI tools">${esc(DRAFT.hints)}</textarea>
            <label class="sw"><input type="checkbox" id="o_hint_ai"><span>Also suggest extra AI moments (unticked in the list)</span></label>
          </div>
          <div class="pick-grid">
            <div class="nstep" data-pick="ai">
              <span>Number of clips</span>
              <div class="ctl">
                <button type="button" data-step="o_max" data-d="-1" aria-label="Fewer clips">${ic("minus")}</button>
                <input id="o_max" type="number" min="1" max="20" step="1" value="5" aria-label="Number of clips">
                <button type="button" data-step="o_max" data-d="1" aria-label="More clips">${ic("plus")}</button>
              </div>
            </div>
            <div class="nstep">
              <span>Shortest clip (sec)</span>
              <div class="ctl">
                <button type="button" data-step="o_min" data-d="-5" aria-label="Shorter minimum">${ic("minus")}</button>
                <input id="o_min" type="number" min="10" max="300" step="5" value="60" aria-label="Shortest clip in seconds">
                <button type="button" data-step="o_min" data-d="5" aria-label="Longer minimum">${ic("plus")}</button>
              </div>
            </div>
            <div class="nstep">
              <span>Longest clip (sec)</span>
              <div class="ctl">
                <button type="button" data-step="o_maxlen" data-d="-5" aria-label="Shorter maximum">${ic("minus")}</button>
                <input id="o_maxlen" type="number" min="15" max="600" step="5" value="90" aria-label="Longest clip in seconds">
                <button type="button" data-step="o_maxlen" data-d="5" aria-label="Longer maximum">${ic("plus")}</button>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- Enhanced Composer Bottom Action Bar -->
      <div class="composer-bar">
        <div class="composer-quick-actions">
          <button type="button" class="chip opts-toggle-chip" data-act="toggleopts" aria-expanded="false" id="btn_toggle_options">
            ${ic("sliders")}
            <span id="workflowSettingsLabel">Customize</span>
          </button>
          <span class="quick-summary-pill" id="composerQuickSummary"></span>
        </div>

        <div class="composer-source-actions">
          <button class="btn source-fetch-btn workflow-auto-setting" id="scanBtn" type="button" data-act="viral_scan"
                  ${DRAFT.workflowMode === "custom" ? "hidden" : ""}>
            ${ic("search")} <span>Scan for viral clips</span>
          </button>
          <button class="btn primary make-clips-btn" id="goBtn" type="submit" ${DRAFT.workflowMode === "custom" ? "hidden" : ""}>
            <span class="btn-shine"></span>
            ${ic("sparkles")}
            <span>Find clips with AI</span>
          </button>
          <button class="btn primary source-fetch-btn" id="fetchSourceBtn" type="button" data-act="fetch_source"
                  ${DRAFT.workflowMode !== "custom" || DRAFT.sourceProject ? "hidden" : ""}>
            ${ic("down")} <span>Fetch video</span>
          </button>
          <button class="btn primary source-fetch-btn" id="customClipBtn" type="button" data-act="custom_clip"
                  ${DRAFT.workflowMode !== "custom" || !DRAFT.sourceProject ? "hidden" : ""}>
            ${ic("scissors")} <span>Open timeline editor</span>
          </button>
        </div>
      </div>
      <div class="source-fetch-progress" id="sourceFetchProgress" role="status" aria-live="polite" hidden>
        <div class="source-fetch-progress-copy">
          <span id="sourceFetchMessage"></span>
          <span id="sourceFetchPercent"></span>
        </div>
        <div class="source-fetch-progress-track" role="progressbar" aria-label="Video fetch progress" aria-valuemin="0" aria-valuemax="100">
          <span id="sourceFetchProgressFill"></span>
        </div>
      </div>
      <div class="scan-panel workflow-auto-setting" id="scanPanel" ${DRAFT.workflowMode === "custom" ? "hidden" : ""}></div>

      <!-- Settings, one job at a time -->
      <div class="composer-opts" inert data-panel="${DRAFT.workflowMode === "custom" ? "style" : "ai"}">
        <div class="composer-opts-inner">
        <div class="opt-head">
          <div class="opt-tabs" role="tablist" aria-label="Clip settings">
            <button type="button" class="opt-tab workflow-auto-tab" role="tab" data-act="optpanel" data-panel="ai" aria-selected="false">Language &amp; AI</button>
            <button type="button" class="opt-tab" role="tab" data-act="optpanel" data-panel="style" aria-selected="false">Captions</button>
            <button type="button" class="opt-tab" role="tab" data-act="optpanel" data-panel="frame" aria-selected="false">Frame</button>
            <button type="button" class="opt-tab" role="tab" data-act="optpanel" data-panel="sound" aria-selected="false">Look &amp; sound</button>
          </div>
          <p class="opt-desc"><strong id="composerSettingsTitle" hidden></strong><span id="composerSettingsDescription"></span></p>
        </div>
        <div class="opt-body">
        <div class="og">
          <section class="ob opt-panel workflow-auto-setting" data-panel="ai">
            <div class="ot">Spoken language</div>
            <input type="hidden" id="o_lang" value="en">
            <div class="seg" role="group" aria-label="Spoken language" aria-describedby="languageHelp">
              <button type="button" data-seg="o_lang" data-v="en" aria-pressed="true">English</button>
              <button type="button" data-seg="o_lang" data-v="auto" aria-pressed="false">Auto-detect</button>
            </div>
            <small class="setting-help" id="languageHelp">Pick Auto-detect if the video is not in English.</small>
          </section>

          <section class="ob opt-panel workflow-auto-setting" data-panel="ai">
            <label class="f">AI review
              <select id="o_ai_mode">
                <option value="fast" ${aiMode === "fast" ? "selected" : ""}>Fast</option>
                <option value="balanced" ${aiMode === "balanced" ? "selected" : ""}>Balanced</option>
                <option value="maximum_quality" ${aiMode === "maximum_quality" ? "selected" : ""}>Best quality</option>
              </select>
            </label>
            <small class="setting-help">Best quality double-checks picks and removes near-duplicates. Slower.</small>
          </section>

          <section class="ob wide opt-panel" data-panel="style">
            <div class="ot cap-head">
              <label><input type="checkbox" id="o_captions" checked>Animated captions</label>
            </div>
            <input type="hidden" id="o_style" value="classic_viral">
            <div class="tiles3 caption-style-tiles" role="group" aria-label="Caption styles">
              ${captionStyleTiles}
            </div>
          </section>

          <section class="ob opt-panel" data-panel="style">
            <label class="f">Headline style
              <select id="o_top_caption_style" onchange="if(typeof updateComposerCaptionPreview==='function') updateComposerCaptionPreview();">
                <option value="tiktok_box" selected>White box</option>
                <option value="tiktok_dark">Dark box</option>
                <option value="tiktok_bold">Bold outline</option>
                <option value="editorial_glass">Glass card</option>
                <option value="neon_cinema">Neon card</option>
                <option value="clean_light">Clean light</option>
                <option value="bold_impact">Floating text</option>
              </select>
            </label>
            <small class="setting-help">The AI-written headline at the top of each clip.</small>
          </section>

          <section class="ob opt-panel" data-panel="style">
            <label class="sw"><input type="checkbox" id="o_emojis" checked aria-describedby="o_emojis_help"><span>Emojis &amp; keyword colors</span></label>
            <small class="setting-help" id="o_emojis_help">Colors key words and adds matching emojis in captions.</small>
          </section>

          <details class="ob wide opt-panel opt-more cap-custom" data-panel="style">
            <summary>Custom caption style</summary>
            <div class="opt-fields">
              <div class="cap-custom-group" role="group" aria-label="Caption colors">
                <label class="opt-field">Text color <input type="color" data-cap-ov="text_color" value="#FFFFFF"></label>
                <label class="opt-field">Highlight color <input type="color" data-cap-ov="highlight_color" value="#FFD400"></label>
              </div>
              <div class="cap-custom-group" role="group" aria-label="Caption readability">
                <label class="opt-field">Outline <input type="range" data-cap-ov="outline" min="0" max="12" step="0.5" value="5"></label>
                <label class="opt-field">Shadow <input type="range" data-cap-ov="shadow" min="0" max="8" step="0.5" value="3"></label>
                <label class="opt-field">Background box <input type="range" data-cap-ov="box_opacity" min="0" max="100" step="5" value="0"></label>
              </div>
              <button type="button" class="btn sm ghost" data-act="capreset">Reset to preset</button>
            </div>
            <small class="setting-help">Colors that would be hard to read are swapped for white or yellow, and every caption keeps an outline or box.</small>
          </details>

          <details class="ob wide opt-panel opt-more" data-panel="style">
            <summary>Caption size &amp; position</summary>
            <div class="opt-fields">
              <label class="opt-field">Font size
                <span class="opt-num"><input type="number" id="o_caption_size_num" min="56" max="96" step="2" value="76"><i>px</i></span>
              </label>
              <label class="opt-field">Distance from bottom
                <input type="range" id="o_caption_lift" min="80" max="1000" step="10" value="460">
                <span class="opt-num"><input type="number" id="o_caption_lift_num" min="80" max="1000" step="10" value="460"><i>px</i></span>
              </label>
              <label class="opt-field">Headline from top
                <input type="range" id="o_headline_top" min="80" max="320" step="2" value="180">
                <span class="opt-num"><input type="number" id="o_headline_top_num" min="80" max="320" step="2" value="180"><i>px</i></span>
              </label>
            </div>
            <input type="hidden" id="o_caption_size" value="76">
            <input type="hidden" id="o_caption_size_customized" value="0">
            <input type="hidden" id="o_caption_lift_customized" value="1">
            <input type="hidden" id="o_headline_top_customized" value="1">
          </details>

          <section class="ob wide opt-panel" data-panel="frame">
            <div class="ot">Layout</div>
            <input type="hidden" id="o_layout" value="gameplay">
            <div class="tiles-layout" role="group" aria-label="Layout">
              <button type="button" class="tile-o" data-seg="o_layout" data-v="gameplay" aria-pressed="true">
                <span class="lay-prev"><span class="ph"><i style="left:2px;right:2px;height:18px"></i></span></span>
                <b>Follow speaker</b><small>Tracks whoever talks</small>
              </button>
              <button type="button" class="tile-o" data-seg="o_layout" data-v="face_center" aria-pressed="false">
                <span class="lay-prev face"><span class="ph"><i></i></span></span>
                <b>Center face</b><small>Locks on one face</small>
              </button>
              <button type="button" class="tile-o" data-seg="o_layout" data-v="split" aria-pressed="false">
                <span class="lay-prev split"><span class="ph"><i></i></span></span>
                <b>Split screen</b><small>Two speakers stacked</small>
              </button>
              <button type="button" class="tile-o" data-seg="o_layout" data-v="fit_canvas" aria-pressed="false">
                <span class="lay-prev fit"><span class="ph"><i></i></span></span>
                <b>Fit whole video</b><small>No cropping</small>
              </button>
              <button type="button" class="tile-o" data-seg="o_layout" data-v="blur" aria-pressed="false">
                <span class="lay-prev"><span class="ph"><i></i></span></span>
                <b>Blurred fill</b><small>Full video, blurred edges</small>
              </button>
              <button type="button" class="tile-o" data-seg="o_layout" data-v="crop" aria-pressed="false">
                <span class="lay-prev crop"><span class="ph"><i style="top:0;height:100%;transform:none"></i></span></span>
                <b>Center crop</b><small>Simple 9:16 cut</small>
              </button>
            </div>
          </section>

          <section id="fit_canvas_options" class="ob wide opt-panel" data-panel="frame" style="display:none">
            <div class="ot">Fit whole video: space above video <span id="o_top_space_val">450px Top Spacing</span></div>
            <input type="range" id="o_top_space" min="150" max="800" step="10" value="450" aria-label="Space above video"
              oninput="document.getElementById('o_top_space_val').textContent = this.value + 'px Top Spacing'">
            <div class="preset-row">
              <button type="button" class="preset-btn" data-act="settopspace" data-val="320">Compact</button>
              <button type="button" class="preset-btn" data-act="settopspace" data-val="450">Balanced</button>
              <button type="button" class="preset-btn" data-act="settopspace" data-val="550">Spacious</button>
              <button type="button" class="preset-btn" data-act="settopspace" data-val="656">Centered</button>
            </div>
            <label class="f">Background
              <select id="o_canvas_bg">
                <option value="solid_black" selected>Solid black</option>
                <option value="heavy_blur">Blurred video</option>
              </select>
            </label>
          </section>

          <section class="ob wide opt-panel" data-panel="frame" id="composer_preview_section">
              <div class="ot">Safe area <button type="button" class="btn-pad-reset" data-act="resetcomposerpad">Reset</button></div>
              <small class="setting-help">Space kept free above and below the video for the headline, captions and app buttons.</small>
              <div class="preset-pills-row">
                <button type="button" class="preset-pill" data-act="setcomposerpad" data-top="10" data-bottom="10">10%</button>
                <button type="button" class="preset-pill" data-act="setcomposerpad" data-top="15" data-bottom="15">15%</button>
                <button type="button" class="preset-pill star" data-act="setcomposerpad" data-top="20" data-bottom="20">20% · recommended</button>
                <button type="button" class="preset-pill" data-act="setcomposerpad" data-top="25" data-bottom="25">25%</button>
              </div>
              <label class="opt-field">Top
                <input type="range" id="o_pad_top" min="0" max="45" step="1" value="15">
                <span class="opt-num"><input type="number" id="o_pad_top_num" min="0" max="45" step="1" value="15"><i>%</i></span>
              </label>
              <label class="opt-field">Bottom
                <input type="range" id="o_pad_bottom" min="0" max="45" step="1" value="15">
                <span class="opt-num"><input type="number" id="o_pad_bottom_num" min="0" max="45" step="1" value="15"><i>%</i></span>
              </label>
              <dl class="frame-stats">
                <div><dt>Video area</dt><dd id="o_active_area_val"></dd></div>
                <div><dt>Source width kept</dt><dd id="o_fov_val"></dd></div>
              </dl>
          </section>

          <section class="ob opt-panel" data-panel="sound">
            <label class="f">Color
              <select id="o_color">
                <option value="none" selected>Original</option>
                <option value="cinematic_pop">Cinematic pop</option>
                <option value="moody_studio">Moody studio</option>
                <option value="clean_crisp">Clean and crisp</option>
                <option value="warm_golden">Warm golden</option>
              </select>
            </label>
          </section>

          <section class="ob opt-panel" data-panel="sound">
            <label class="f">Progress bar
              <select id="o_bar">
                <option value="#00E5FF" selected>Cyan</option>
                <option value="#FFB800">Gold</option>
                <option value="#00FF55">Green</option>
                <option value="#FF007F">Pink</option>
                <option value="none">Off</option>
              </select>
            </label>
          </section>

          <section class="ob wide opt-panel" data-panel="sound">
            <div class="ot">Watermark</div>
            <div class="opt-inline">
              <input id="o_watermark" placeholder="@yourhandle (optional)" maxlength="30" aria-label="Watermark text">
              <select id="o_watermark_pos" aria-label="Watermark position">
                <option value="top_right" selected>Top right</option>
                <option value="top_left">Top left</option>
                <option value="bottom_right">Bottom right</option>
                <option value="bottom_left">Bottom left</option>
              </select>
            </div>
          </section>

          <section class="ob opt-panel" data-panel="sound">
            <label class="f">Background music
              <select id="o_bgm">
                <option value="none" selected>None</option>
                <option value="chill_lofi">Chill lo-fi</option>
                <option value="podcast_ambient">Ambient pad</option>
                <option value="deep_mystery">Mystery</option>
                <option value="viral_energy">Upbeat</option>
              </select>
            </label>
            <small class="setting-help">Ducks automatically under speech.</small>
          </section>

          <section class="ob opt-panel" data-panel="sound">
            <label class="f">Voice pitch
              <select id="o_pitch">${pitchOptionsHtml()}</select>
            </label>
            ${pitchPreviewBtns("o_pitch")}
            <small class="setting-help">Preview uses a sample voice. "Original voice" options keep your tone exactly.</small>
          </section>

          <section class="ob wide option-toggle-grid opt-panel" data-panel="sound">
            <div class="option-toggle-item">
              <label class="sw"><input type="checkbox" id="o_clarifier" checked aria-describedby="o_clarifier_help"><span>Voice clarifier</span></label>
              <small class="setting-help" id="o_clarifier_help">Removes rumble and evens out loudness.</small>
            </div>
            <div class="option-toggle-item">
              <label class="sw"><input type="checkbox" id="o_tightcut" checked aria-describedby="o_tightcut_help"><span>Cut long pauses</span></label>
              <small class="setting-help" id="o_tightcut_help">Trims silences longer than 0.65s.</small>
            </div>
            <div class="option-toggle-item">
              <label class="sw"><input type="checkbox" id="o_hookzoom" checked aria-describedby="o_hookzoom_help"><span>Opening zoom</span></label>
              <small class="setting-help" id="o_hookzoom_help">Zooms in 5% for the first 3 seconds.</small>
            </div>
          </section>
        </div>
        <aside class="opt-preview" aria-label="TikTok preview">
          <div class="tk-screen show-ui" id="composerScreen">
            <img id="composerImage" class="tk-frame" alt="Exported frame preview" hidden>
            <div class="tk-status" id="composerPreviewStatus">Open Captions or Frame to render a preview.</div>
            ${TIKTOK_UI_SVG}${TIKTOK_SAFE_SVG}
          </div>
          <div class="tk-tools">
            <button type="button" class="btn sm" data-act="tktoggle" data-t="#composerScreen" data-c="show-ui" aria-pressed="true">App UI</button>
            <button type="button" class="btn sm" data-act="tktoggle" data-t="#composerScreen" data-c="show-safe" aria-pressed="false">Safe zone</button>
            <button type="button" class="btn sm" data-act="rendercomposerframe">Refresh</button>
          </div>
          <small class="setting-help" id="composerPreviewNote">Real 1080×1920 frame from the exporter: same captions, headline and spacing as your clip.</small>
        </aside>
        </div>
      </div>
    </form>`;

  updateComposerPaddingPreview(
    Number($("#o_pad_top")?.value || 15),
    Number($("#o_pad_bottom")?.value || 15)
  );
  updateComposerCaptionPreview();
  drawAtt();
  updateSourceActions();
}

const COMPOSER_PANELS = {
  ai: ["Language & AI", "The spoken language and how carefully the AI checks its picks."],
  style: ["Captions", "Caption look, the headline at the top, and where text sits."],
  frame: ["Frame", "How the video fills the 9:16 screen and how much space is kept for text."],
  sound: ["Look & sound", "Color, branding, music and voice."]
};

function setComposerPanel(panel) {
  const root = $(".composer-opts");
  if (!root) return;
  const isCustom = DRAFT.workflowMode === "custom";
  if (!COMPOSER_PANELS[panel] || (panel === "ai" && isCustom)) panel = isCustom ? "style" : "ai";
  root.dataset.panel = panel;
  $$(".opt-tab").forEach(tab => {
    const on = tab.dataset.panel === panel;
    tab.classList.toggle("on", on);
    tab.setAttribute("aria-selected", String(on));
    if (tab.classList.contains("workflow-auto-tab")) tab.hidden = isCustom;
  });
  const copy = COMPOSER_PANELS[panel];
  const title = $("#composerSettingsTitle");
  const description = $("#composerSettingsDescription");
  if (title) title.textContent = copy[0];
  if (description) description.textContent = copy[1];
  refreshComposerPreview(0);
}

let COMPOSER_PREVIEW_TIMER = 0;
function composerPreviewUrl() {
  const layoutMap = { fit_canvas: "fit_canvas", face_center: "face_center", split: "split_screen", crop: "center_crop", blur: "blur" };
  const params = new URLSearchParams({
    source: DRAFT.draft_name || "",
    layout: layoutMap[$("#o_layout")?.value] || "speaker_focus",
    top_padding: $("#o_pad_top")?.value || "15",
    bottom_padding: $("#o_pad_bottom")?.value || "15",
    canvas_bg: $("#o_canvas_bg")?.value || "solid_black",
    subtitle_style: $("#o_style")?.value || "clean",
    top_caption_style: $("#o_top_caption_style")?.value || "tiktok_box",
    show_caption: String($("#o_captions")?.checked !== false)
  });
  if ($("#o_caption_size_customized")?.value === "1") params.set("caption_font_size", $("#o_caption_size")?.value || "76");
  if (captionOverrides()) params.set("caption_overrides", JSON.stringify(captionOverrides()));
  if ($("#o_caption_lift_customized")?.value === "1") params.set("caption_bottom_margin", $("#o_caption_lift")?.value || "460");
  if ($("#o_headline_top_customized")?.value === "1") params.set("headline_top_margin", $("#o_headline_top")?.value || "180");
  return `/api/preview/layout_frame?${params.toString()}`;
}

function refreshComposerPreview(delay = 450, force = false) {
  clearTimeout(COMPOSER_PREVIEW_TIMER);
  const root = $(".composer-opts");
  if (!root?.classList.contains("open") || !["style", "frame"].includes(root.dataset.panel)) return;
  COMPOSER_PREVIEW_TIMER = setTimeout(() => {
    const img = $("#composerImage");
    const screen = $("#composerScreen");
    const status = $("#composerPreviewStatus");
    const url = composerPreviewUrl();
    if (!img || !screen || (!force && img.dataset.key === url)) return;
    img.dataset.key = url;
    screen.classList.add("loading");
    img.onload = () => {
      if (img.dataset.key !== url) return;
      screen.classList.remove("loading");
      img.hidden = false;
      if (status) status.hidden = true;
    };
    img.onerror = () => {
      if (img.dataset.key !== url) return;
      screen.classList.remove("loading");
      img.hidden = true;
      img.dataset.key = "";
      if (status) { status.hidden = false; status.textContent = "Upload a video to see how your clip will look."; }
    };
    const note = $("#composerPreviewNote");
    if (note) note.textContent = DRAFT.draft_name
      ? "Real 1080×1920 frame from the exporter: same captions, headline and spacing as your clip."
      : "Sample frame from your latest upload. Upload a file to preview your own video.";
    img.src = `${url}&t=${Date.now()}`;
  }, delay);
}

function updateSourceActions() {
  const fetchButton = $("#fetchSourceBtn");
  const customButton = $("#customClipBtn");
  const makeButton = $("#goBtn");
  const isCustom = DRAFT.workflowMode === "custom";
  const progress = $("#sourceFetchProgress");
  const message = $("#sourceFetchMessage");
  const percent = $("#sourceFetchPercent");
  const fill = $("#sourceFetchProgressFill");
  const track = progress?.querySelector('[role="progressbar"]');
  $$(".workflow-option").forEach(option => {
    const active = option.dataset.workflow === DRAFT.workflowMode;
    option.classList.toggle("active", active);
    option.setAttribute("aria-pressed", String(active));
  });
  $$(".workflow-auto-setting").forEach(setting => {
    setting.hidden = isCustom;
  });
  const summary = $("#composerQuickSummary");
  const settingsLabel = $("#workflowSettingsLabel");
  if (summary) {
    summary.textContent = isCustom
      ? DRAFT.sourceProject
        ? "Video ready. Open the timeline and pick the moments."
        : "Fetch the video, then pick the moments yourself."
      : "Optional: change captions, frame, and sound before you start.";
  }
  const mode = DRAFT.pickMode;
  $$(".pick-modes [data-v]").forEach(btn => btn.setAttribute("aria-pressed", String(btn.dataset.v === mode)));
  $$("[data-pick]").forEach(el => { el.hidden = el.dataset.pick !== mode; });
  const pickHelp = $("#pickHelp");
  if (pickHelp) pickHelp.textContent = PICK_HELP[mode];
  if (settingsLabel) settingsLabel.textContent = "Customize";
  setComposerPanel($(".composer-opts")?.dataset.panel || "ai");
  if (fetchButton) {
    fetchButton.hidden = !isCustom || Boolean(DRAFT.sourceProject);
    fetchButton.disabled = DRAFT.fetchingSource;
    fetchButton.innerHTML = DRAFT.fetchingSource
      ? `<span class="source-fetch-spinner" aria-hidden="true"></span><span>Fetching…</span>`
      : `${ic("down")} <span>Fetch video</span>`;
  }
  if (makeButton) {
    makeButton.hidden = isCustom || mode !== "ai";
    if (!DRAFT.busy) makeButton.disabled = DRAFT.fetchingSource || DRAFT.scanning;
  }
  const scanButton = $("#scanBtn");
  if (scanButton) {
    scanButton.hidden = isCustom || mode === "ai";
    scanButton.classList.toggle("primary", mode !== "ai");
    scanButton.disabled = DRAFT.scanning;
    const label = mode === "notes" ? "Read my notes" : "Find moments to review";
    scanButton.innerHTML = DRAFT.scanning
      ? `<span class="source-fetch-spinner" aria-hidden="true"></span><span>Scanning…</span>`
      : `${ic("search")} <span>${scanShown() ? "Scan again" : label}</span>`;
  }
  drawScanPanel();
  if (customButton) customButton.hidden = !isCustom || !DRAFT.sourceProject;
  const showProgress = DRAFT.fetchingSource || DRAFT.fetchError || (isCustom && DRAFT.sourceProject);
  if (progress) progress.hidden = !showProgress;
  if (message) {
    message.textContent = DRAFT.fetchError
      ? `Fetch failed: ${DRAFT.fetchError}`
      : DRAFT.sourceProject
        ? `Ready to edit · ${DRAFT.sourceProject.title}`
        : DRAFT.fetchMessage;
  }
  if (percent) percent.textContent = DRAFT.fetchingSource ? `${Math.round(DRAFT.fetchProgress)}%` : "";
  if (fill) fill.style.width = `${DRAFT.fetchProgress}%`;
  if (track) track.setAttribute("aria-valuenow", String(Math.round(DRAFT.fetchProgress)));
  progress?.classList.toggle("is-error", Boolean(DRAFT.fetchError));
  progress?.classList.toggle("is-ready", Boolean(DRAFT.sourceProject));
}

function scanSourceKey() {
  if (DRAFT.file) return `f:${DRAFT.file.name}:${DRAFT.file.size}`;
  return `u:${DRAFT.link?.url || $("#url")?.value.trim() || ""}`;
}

function scanReady() {
  return Boolean(DRAFT.scan) && DRAFT.scanKey === scanSourceKey();
}

function scanShown() {
  return scanReady() && DRAFT.scanMode === DRAFT.pickMode;
}

function scanDefaultPick(clips) {
  const mine = DRAFT.scanMode === "notes";
  return clips.map((c, i) => c.origin !== "auto" && (!mine || c.origin !== "ai") ? i : -1).filter(i => i >= 0);
}

function fmtClock(sec) {
  const t = Math.max(0, Math.round(Number(sec) || 0));
  const h = Math.floor(t / 3600), m = Math.floor((t % 3600) / 60), s = t % 60;
  const ss = String(s).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${ss}` : `${m}:${ss}`;
}

const SCAN_ORIGIN = {
  both: ["Your notes + AI", "both"],
  notes_range: ["Your timestamps", "notes"],
  notes_chapter: ["Your chapter", "notes"],
  brief: ["Matches your notes", "notes"],
  ai: ["AI pick", "ai"],
  auto: ["Backup", "auto"]
};

function drawScanPanel() {
  const box = $("#scanPanel");
  if (!box) return;
  if (DRAFT.scanning || DRAFT.scanError) {
    box.innerHTML = `
      <div class="source-fetch-progress ${DRAFT.scanError ? "is-error" : ""}" role="status" aria-live="polite">
        <div class="source-fetch-progress-copy">
          <span>${esc(DRAFT.scanError ? `Scan failed: ${DRAFT.scanError}` : DRAFT.scanMessage)}</span>
          <span>${DRAFT.scanning ? `${Math.round(DRAFT.scanProgress)}%` : ""}</span>
        </div>
        <div class="source-fetch-progress-track" role="progressbar" aria-label="Viral scan progress" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round(DRAFT.scanProgress)}">
          <span style="width:${DRAFT.scanProgress}%"></span>
        </div>
      </div>`;
    return;
  }
  if (!scanShown()) { box.innerHTML = ""; return; }
  const r = DRAFT.scan;
  const strong = r.clips.filter(c => c.origin !== "auto").length;
  const backup = r.clips.length - strong;
  const sel = new Set(DRAFT.scanSel);
  box.innerHTML = `
    <section class="scan-overview" aria-label="Viral clip overview">
      <header class="scan-head">
        <div>
          <strong>${strong} strong clip${strong === 1 ? "" : "s"} found${backup ? ` <small>+ ${backup} backup</small>` : ""}</strong>
          <span>${esc(r.title)} · ${fmtClock(r.duration)}${r.hint_count ? ` · ${r.hint_count} timestamps from your notes` : ""} · transcript saved</span>
        </div>
        <div class="scan-head-actions">
          <button type="button" class="chip" data-act="scan_pick" data-v="strong">${DRAFT.scanMode === "notes" ? "Select my timestamps" : "Select strong"}</button>
          <button type="button" class="chip" data-act="scan_pick" data-v="none">Clear</button>
        </div>
      </header>
      ${r.hint_warnings?.length ? `<details class="scan-warnings"><summary>${r.hint_warnings.length} pasted line${r.hint_warnings.length === 1 ? "" : "s"} skipped</summary><ul>${r.hint_warnings.map(w => `<li>${esc(w)}</li>`).join("")}</ul></details>` : ""}
      ${r.overview ? `<p class="scan-summary">${esc(r.overview)}</p>` : ""}
      <ol class="scan-list">
        ${r.clips.map((c, i) => {
          const [label, tone] = SCAN_ORIGIN[c.origin] || SCAN_ORIGIN.ai;
          return `
          <li>
            <label class="scan-item ${sel.has(i) ? "on" : ""}">
              <input type="checkbox" data-act="scan_toggle" data-i="${i}" ${sel.has(i) ? "checked" : ""}>
              <span class="scan-item-body">
                <span class="scan-item-meta">
                  <span class="scan-badge ${tone}">${label}</span>
                  <span>${fmtClock(c.start)}–${fmtClock(c.end)} · ${Math.round(c.duration || (c.end - c.start))}s</span>
                  <span class="scan-score">${Math.round(c.virality_score || 0)}</span>
                </span>
                <strong>${esc(c.title || c.hook || "Untitled moment")}</strong>
                ${c.hook && c.hook !== c.title ? `<span class="scan-hook">“${esc(c.hook)}”</span>` : ""}
                ${c.full_transcript ? `<span class="scan-quote">${esc(String(c.full_transcript).slice(0, 220))}${String(c.full_transcript).length > 220 ? "…" : ""}</span>` : ""}
              </span>
            </label>
          </li>`;
        }).join("")}
      </ol>
      <footer class="scan-foot">
        <span>Your Customize settings (captions, frame, sound) apply to every clip.</span>
        <button type="button" class="btn primary" data-act="scan_create" ${sel.size ? "" : "disabled"}>
          ${ic("sparkles")} <span>Create ${sel.size} selected clip${sel.size === 1 ? "" : "s"}</span>
        </button>
      </footer>
    </section>`;
}

async function runViralScan() {
  if (DRAFT.scanning) return;
  const url = DRAFT.link?.url || $("#url")?.value.trim();
  if (!DRAFT.file && !url) { toast("Paste a YouTube link or upload a file first", "bad"); return; }
  const fd = new FormData();
  if (DRAFT.file) fd.append("file", DRAFT.file);
  else fd.append("youtube_url", url);
  DRAFT.hints = $("#clipHints")?.value.trim() || "";
  const notesMode = DRAFT.pickMode === "notes";
  if (notesMode && !DRAFT.hints) {
    toast("Paste timestamps, topics or notes first", "bad");
    $("#clipHints")?.focus();
    return;
  }
  fd.append("hints", notesMode ? DRAFT.hints : "");
  fd.append("include_ai", String(!notesMode || Boolean($("#o_hint_ai")?.checked)));
  fd.append("language", $("#o_lang")?.value || "en");
  fd.append("min_clip_seconds", $("#o_min")?.value || "25");
  fd.append("max_clip_seconds", $("#o_maxlen")?.value || "65");
  fd.append("ai_processing_mode", $("#o_ai_mode")?.value || S.status.ai.processing_mode || "maximum_quality");
  const key = scanSourceKey();
  Object.assign(DRAFT, { scanning: true, scanProgress: 0, scanError: "", scan: null, scanSel: [],
    scanMessage: DRAFT.file ? "Uploading video…" : "Downloading video…" });
  updateSourceActions();
  try {
    const resp = await fetch("/api/viral-scan/start", { method: "POST", body: fd });
    const accepted = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error(accepted.detail || resp.statusText);
    let job;
    do {
      await new Promise(resolve => setTimeout(resolve, 1000));
      job = await api(`/api/viral-scan/${accepted.job_id}`);
      DRAFT.scanProgress = Math.max(DRAFT.scanProgress, Number(job.progress) || 0);
      DRAFT.scanMessage = `${job.stage || "Scanning"} · ${job.detail || ""}`;
      drawScanPanel();
      if (job.status === "failed") throw new Error(job.error || "Scan failed.");
    } while (job.status !== "completed");
    DRAFT.scan = { ...job.result, id: accepted.job_id };
    DRAFT.scanKey = key;
    DRAFT.scanMode = DRAFT.pickMode;
    DRAFT.scanSel = scanDefaultPick(DRAFT.scan.clips);
    toast(`Scan done: ${DRAFT.scanSel.length} clips selected. Untick any you don't want.`, "ok");
  } catch (err) {
    DRAFT.scanError = err.message || String(err);
    toast(DRAFT.scanError, "bad");
  } finally {
    DRAFT.scanning = false;
    updateSourceActions();
  }
}

function drawAtt() {
  const box = $("#attIn");
  if (!box) return;
  if (!DRAFT.link && !DRAFT.file) {
    $("#att")?.classList.remove("has");
    box.innerHTML = "";
    return;
  }
  $("#att")?.classList.add("has");
  if (DRAFT.link) {
    const l = DRAFT.link;
    box.innerHTML = `
      <div class="lp">
        <div class="th">
          ${l.thumb ? `<img src="${l.thumb}" alt="">` : ""}
          ${l.duration ? `<span class="du">${fmtLen(l.duration)}</span>` : ""}
        </div>
        <div class="tx">
          <b>${esc(l.title || "YouTube Podcast")}</b>
          <span>${esc(l.uploader || "YouTube video")}${l.duration ? ` · ${fmtLen(l.duration)}` : ""}</span>
        </div>
        <button type="button" class="btn sm ghost" data-act="openytchat" title="Ask the AI Assistant about this video">${ic("bolt")} Ask AI</button>
        <span class="ok">${ic("check")}Ready</span>
        <button type="button" class="rm" data-act="clearlink" aria-label="Remove video">${ic("x")}</button>
      </div>`;
  } else if (DRAFT.file) {
    const f = DRAFT.file;
    box.innerHTML = `
      <div class="lp">
        <div class="th" style="background:#222523;display:grid;place-items:center;color:#D2F466">${ic("film")}</div>
        <div class="tx">
          <b>${esc(f.name)}</b>
          <span>${(f.size / (1024 * 1024)).toFixed(1)} MB</span>
        </div>
        <span class="ok">${ic("check")}Ready</span>
        <button type="button" class="rm" data-act="clearfile" aria-label="Remove video">${ic("x")}</button>
      </div>`;
  }
}

/* ============================================================ Videos & Clips Rendering */
function scoreCls(s) { return s >= 85 ? "s-hi" : s >= 65 ? "s-mid" : ""; }

function clipHtml(j, c) {
  const a = `data-j="${j.id}" data-c="${esc(c.id)}"`;
  const key = `c:${j.id}:${c.id}`;
  const filename = c.filename || c.output_file;
  const videoSrc = filename ? `/media/${j.id}/${encodeURIComponent(filename)}` : "";
  const coversList = (c.covers && c.covers.length) ? c.covers : (c.cover ? [c.cover] : []);
  const activeCover = c.cover || (coversList.length ? coversList[0] : "");
  const thumbSrc = activeCover ? `/media/${j.id}/${encodeURIComponent(activeCover)}` : (c.filename ? `/media/${j.id}/${encodeURIComponent(c.filename.replace(/\.[^.]+$/, '.jpg'))}` : "");
  const folderName = c.folder_name || (c.topic ? c.topic.replace(/[^\w\s-]/g, '').trim().replace(/\s+/g, '_') : "");
  const folderLabel = folderName
    ? folderName
        .replace(/^\d{2}_/, "")
        .replace(/^Clip_\d+_/i, "")
        .replace(/_[0-9a-f]{8}$/i, "")
        .replace(/_[0-9A-F]{8}$/, "")
        .replace(/_/g, " ")
        .trim()
    : "";
  const hookText = c.top_caption || c.title || c.hook || "Viral highlight";
  const detailText = (c.hook && c.hook !== (c.top_caption || c.title))
    ? c.hook
    : (c.full_transcript || (c.title && c.title !== hookText ? c.title : ""));

  return `
    <article class="clip ${S.sel.has(key) ? "picked" : ""}">
      <button type="button" class="shot" data-act="previewclip" ${a} aria-label="Play preview: ${esc(hookText)}">
        ${thumbSrc ? `<img src="${thumbSrc}" alt="" loading="lazy">` : videoSrc ? `<video src="${videoSrc}#t=1" muted playsinline></video>` : `<span class="making">${c.status === "rendering" ? "Rendering vertical clip…" : "Ready"}</span>`}
        <span class="veil"><span>${ic("play")}</span></span>
        <span class="badge l ${scoreCls(c.virality_score || c.score || 90)}" title="AI virality score">${c.virality_score || c.score || 90}</span>
        <span class="badge r">${fmt(c.duration || (c.end - c.start) || 30)}</span>
        ${coversList.length > 1 ? `
          <div class="clip-thumb-bar" role="group" aria-label="Choose thumbnail variation" onclick="event.stopPropagation()">
            ${coversList.map((cov, idx) => {
              const cSrc = `/media/${j.id}/${encodeURIComponent(cov)}`;
              const isSel = (cov === activeCover) || (!activeCover && idx === 0);
              const archetypes = [
                { icon: ic("sparkles"), label: "Curiosity" },
                { icon: ic("alert"), label: "Warning" },
                { icon: ic("target"), label: "Authority" }
              ];
              const aMeta = archetypes[idx] || { icon: ic("image"), label: `Cover ${idx + 1}` };
              return `<button type="button" class="thumb-pill-btn ${isSel ? "active" : ""}" data-act="switchcardthumb" ${a} data-cov="${esc(cov)}" data-src="${cSrc}" title="${aMeta.label} cover (${idx + 1} of ${coversList.length})">${aMeta.icon} <span class="pill-lbl">${aMeta.label}</span></button>`;
            }).join("")}
          </div>
        ` : ""}
      </button>
      <div class="clip-body">
        <div class="hook" title="${esc(folderLabel ? `${hookText} · folder: ${folderLabel}` : hookText)}">${esc(hookText)}</div>
        ${detailText ? `<div class="ttl">${esc(detailText)}</div>` : ""}
        <div class="clip-foot">
          <label class="selck" title="Select clip"><input type="checkbox" data-sel="${key}" ${S.sel.has(key) ? "checked" : ""} aria-label="Select clip"></label>
          ${videoSrc ? `<a class="btn sm icon ghost" href="${videoSrc}" download title="Download MP4" aria-label="Download MP4">${ic("down")}</a>` : ""}
          <details class="more-menu">
            <summary class="btn sm icon ghost" title="More actions" aria-label="More clip actions">${ic("dots")}</summary>
            <div class="more-pop">
              ${thumbSrc ? `<a href="${thumbSrc}" download="${esc(activeCover ? activeCover.split('/').pop() : (c.filename ? c.filename.replace(/\.[^.]+$/, '.jpg') : 'thumbnail.jpg'))}">${ic("image")}Download cover</a>` : ""}
              <a href="/api/clips/${c.id}/download-zip" download>${ic("archive")}Download package (ZIP)</a>
              <button type="button" class="danger" data-act="delclip" ${a}>${ic("trash")}Delete clip</button>
            </div>
          </details>
          <button type="button" class="btn sm clip-edit-btn" data-act="openclip" ${a} aria-label="Edit clip">Edit</button>
        </div>
      </div>
    </article>`;
}

function jobTitle(j) {
  const raw = String(j.title || "").trim();
  const firstClip = (j.clips || []).find(c => String(c.title || "").trim());
  const fallback = firstClip ? String(firstClip.title).trim() : "";
  if (!raw) return fallback || "Untitled video";
  const idMatch = raw.match(/^yt[\s_-]*([A-Za-z0-9_-]{11})$/i);
  const ytSuffix = raw.match(/_yt_([A-Za-z0-9_-]{11})(?:\.\w+)?$/i);
  const humanizedId = /^yt\s/i.test(raw) && raw.slice(3).replace(/[\s_-]/g, "").length <= 11 && raw.split(/\s+/).length <= 6;
  if (idMatch || ytSuffix || humanizedId) return fallback || "YouTube video";
  const compact = raw.replace(/\s+/g, "");
  if (/^({?[0-9a-f-]{36}}?[_-]?){2,}/i.test(raw) && !/\s/.test(raw)) return fallback || "Uploaded video";
  if (/^[0-9a-f]{8}([\s_-]?[0-9a-f]{4}){3}/i.test(compact)) return fallback || "Uploaded video";
  return raw;
}

function latestDoneJobId() {
  const done = S.jobs.filter(j => !["queued", "running", "failed"].includes(j.status));
  return done.reduce((best, j) => !best || Number(j.created_at || 0) > Number(best.created_at || 0) ? j : best, null)?.id;
}

function jobHtml(j, latestId) {
  const isFailed = j.status === "failed";
  const busy = j.status === "queued" || j.status === "running";
  const open = busy || (S.jobOpen.has(j.id) ? S.jobOpen.get(j.id) : S.jobs.length === 1 && j.id === latestId);
  const progressPct = j.progress <= 1.0 ? Math.round((j.progress || 0) * 100) : Math.round(j.progress || 0);
  const clips = j.clips || [];
  const hasBrief = (j.podcast_summary && j.podcast_summary.overview) || j.has_transcript || (j.transcript_segments && j.transcript_segments.length);
  const briefExpanded = S.expandedBriefs.has(j.id);

  if (isFailed) {
    return `
    <section class="job failed collapsed" data-job="${j.id}">
      <div class="job-head">
        <div class="jt">
          <span class="jthumb">${ic("warn")}</span>
          <div>
            <h3>${esc(jobTitle(j) || "Video processing error")}</h3>
            <p class="sub">Failed · ${esc(j.error || j.stage || "An error occurred during clipping")}</p>
          </div>
        </div>
        <div class="job-actions">
          <button class="btn sm danger" data-act="deljob" data-j="${j.id}">Dismiss</button>
        </div>
      </div>
    </section>`;
  }

  return `
    <section class="job${open ? "" : " collapsed"}" data-job="${j.id}">
      <div class="job-head">
        <label class="selck" title="Select project"><input type="checkbox" data-sel="j:${j.id}" ${S.sel.has("j:" + j.id) ? "checked" : ""} aria-label="Select project"></label>
        <button type="button" class="jt" ${busy ? "disabled" : `data-act="togglejob" data-j="${j.id}"`} aria-expanded="${open}" title="${busy ? "" : open ? "Hide clips" : "Show clips"}">
          ${busy ? "" : `<span class="jchev">${ic("caret")}</span>`}
          <span class="jthumb">
            ${j.thumbnail_url ? `<img src="${j.thumbnail_url}" alt="">` : ic("film")}
            ${j.duration ? `<span class="du">${fmt(j.duration)}</span>` : ""}
          </span>
          <span class="jt-text">
            <span class="jt-title">${esc(jobTitle(j))}</span>
            <span class="sub">${busy ? esc(j.stage || "Processing…") : `${clips.length} clip${clips.length === 1 ? "" : "s"}${j.duration ? ` · ${fmt(j.duration)} source` : ""}`}</span>
          </span>
        </button>
        <div class="job-actions">
          ${hasBrief && !busy ? `<button class="btn sm ghost" data-act="togglebrief" data-j="${j.id}" aria-pressed="${briefExpanded}" title="Episode summary, takeaways and chapters">${briefExpanded ? "Hide brief" : "Brief"}</button>` : ""}
          ${clips.length ? `<a class="btn sm ghost" href="/api/projects/${j.id}/download-zip" download title="Download every clip as a ZIP">${ic("down")}Download all</a>` : ""}
          ${!busy ? `<button class="btn sm highlight-editor-btn" data-act="openeditor" data-j="${j.id}" title="Open the timeline editor">${ic("scissors")}Open editor</button>` : ""}
          <details class="more-menu">
            <summary class="btn sm icon ghost" title="More actions" aria-label="More project actions">${ic("dots")}</summary>
            <div class="more-pop">
              ${clips.length ? `<a href="/api/projects/${j.id}/download-docs" download>${ic("folder")}Download docs (.docx)</a>` : ""}
              <button type="button" class="danger" data-act="deljob" data-j="${j.id}">${ic("trash")}Delete project</button>
            </div>
          </details>
        </div>
      </div>

      ${busy ? pipelineTrackerHtml(j, progressPct) : ""}

      <!-- Expandable Executive Podcast Brief & Heatmap -->
      ${hasBrief && briefExpanded ? briefHtml(j) : ""}

      <!-- 9:16 Vertical Clip Cards -->
      ${open && clips.length ? `<div class="grid">${clips.map(c => clipHtml(j, c)).join("")}</div>` : ""}
    </section>`;
}

function pipelineTrackerHtml(j, pct) {
  // Determine current active pipeline stage (1 to 5)
  let activeStep = j.step_index || 1;
  if (!j.step_index) {
    if (pct < 30) activeStep = 1;
    else if (pct < 45) activeStep = 2;
    else if (pct < 65) activeStep = 3;
    else if (pct < 85) activeStep = 4;
    else activeStep = 5;
  }

  const stages = [
    { num: 1, name: "Transcribe", label: "Whisper AI" },
    { num: 2, name: "AI Research", label: "Verify Viral Clips" },
    { num: 3, name: "Framing", label: "Safe Layout" },
    { num: 4, name: "Subtitles", label: "Kinetic ASS" },
    { num: 5, name: "Render & Covers", label: "NVENC / CPU" }
  ];

  const currentMsg = j.stage || j.status_message || "Processing video pipeline...";
  const detailMsg = j.step_detail || currentMsg;

  return `
    <div class="pipeline-tracker-card">
      <div class="pipeline-tracker-head">
        <div class="pipeline-tracker-title">
          <span class="pipeline-tracker-badge">
            <span class="pipeline-pulse-dot"></span>
            Processing
          </span>
          <span style="font-size:12px;color:var(--dim);font-weight:600">Step ${activeStep} of 5: ${esc(stages[activeStep - 1]?.name || "Processing")}</span>
        </div>
        <div class="pipeline-tracker-pct">${pct}<span>%</span></div>
      </div>

      <!-- 5-Step Visual Stepper -->
      <div class="pipeline-stepper-grid">
        ${stages.map(s => {
          let state = "pending";
          let stateLabel = "Pending";
          if (s.num < activeStep || pct >= 100) {
            state = "done";
            stateLabel = "Done ✓";
          } else if (s.num === activeStep) {
            state = "active";
            stateLabel = "In Progress";
          }
          return `
            <div class="pipeline-step-node ${state}">
              <div class="step-node-header">
                <span class="step-node-num">${state === "done" ? "✓" : s.num}</span>
                <span class="step-node-state">${stateLabel}</span>
              </div>
              <span class="step-node-name">${s.name}</span>
            </div>
          `;
        }).join("")}
      </div>

      <!-- Master Glowing Rail Progress Bar -->
      <div class="pipeline-progress-rail">
        <div class="pipeline-progress-fill" style="width:${Math.max(3, Math.min(100, pct))}%"></div>
      </div>

      <!-- Live Activity & Sub-step Telemetry -->
      <div class="pipeline-activity-box">
        <div class="pipeline-activity-info">
          ${ic("bolt")}
          <span class="pipeline-activity-text">${esc(currentMsg)}</span>
        </div>
        <span class="pipeline-activity-detail">${esc(detailMsg !== currentMsg ? detailMsg : "")}</span>
      </div>
    </div>
  `;
}

function updateChapterExtractProgress(card, job) {
  if (!card) return;
  const progress = Math.max(0, Math.min(100, Number(job.progress) || 0));
  const status = card.querySelector(".chapter-extract-status");
  const stage = card.querySelector(".chapter-extract-stage");
  const percent = card.querySelector(".chapter-extract-percent");
  const detail = card.querySelector(".chapter-extract-detail");
  const fill = card.querySelector(".chapter-extract-fill");
  const track = card.querySelector(".chapter-extract-track");
  if (status) status.hidden = false;
  if (stage) stage.textContent = job.stage || "Extracting chapter";
  if (percent) percent.textContent = `${Math.round(progress)}%`;
  if (detail) detail.textContent = job.detail || "Working on your chapter clip";
  if (fill) fill.style.width = `${progress}%`;
  if (track) track.setAttribute("aria-valuenow", String(Math.round(progress)));
}

function briefHtml(j) {
  const s = j.podcast_summary || {};
  const chapters = s.chapters || [];
  const takeaways = s.takeaways || [];
  const overview = s.overview || "High impact discussion.";

  return `
    <div class="podcast-brief-card">
      <div class="brief-header">
        <span class="brief-badge">Episode brief</span>
      </div>
      <div class="brief-section">
        <div class="brief-section-title">Overview</div>
        <p class="brief-overview-text">${esc(overview)}</p>
      </div>
      ${takeaways.length ? `
        <div class="brief-section">
          <div class="brief-section-title">Key takeaways</div>
          <ul class="brief-takeaways-list">${takeaways.map(t => `<li>${esc(t)}</li>`).join("")}</ul>
        </div>` : ""}
      ${chapters.length ? `
        <div class="brief-section">
          <div class="brief-section-title">Chapters · clip any one</div>
          <div class="chapters-grid">
            ${chapters.map(ch => `
              <div class="chapter-card">
                <div class="chapter-info">
                  <b>${esc(ch.title)}</b>
                  <span>${fmt(ch.start)} - ${fmt(ch.end)}</span>
                </div>
                <button class="btn sm primary" data-act="cliptopic" data-j="${j.id}" data-start="${ch.start}" data-end="${ch.end}" data-title="${esc(ch.title)}">${ic("scissors")}Clip</button>
                <div class="chapter-extract-status" hidden aria-live="polite">
                  <div class="chapter-extract-heading">
                    <span class="chapter-extract-stage">Queued</span>
                    <strong class="chapter-extract-percent">0%</strong>
                  </div>
                  <div class="chapter-extract-track" role="progressbar" aria-label="Chapter extraction progress" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0">
                    <div class="chapter-extract-fill"></div>
                  </div>
                  <small class="chapter-extract-detail">Waiting to extract this topic chapter</small>
                </div>
              </div>`).join("")}
          </div>
        </div>` : ""}
    </div>`;
}

function drawJobs() {
  const root = $("#jobs");
  if (!root) return;
  if (!S.jobs.length) {
    root.innerHTML = `
      <div class="empty">
        <img src="/brand/favicon.svg?v=5" alt="">
        <b>No videos yet</b>
        Start a project in Clip Studio. Hookline will find the best moments and render 9:16 shorts.
        <button type="button" class="btn primary" data-act="go" data-v="overview">${ic("plusc")}New project</button>
      </div>`;
    return;
  }
  const groups = {
    all: () => true,
    processing: j => j.status === "queued" || j.status === "running",
    completed: j => !["queued", "running", "failed"].includes(j.status),
    failed: j => j.status === "failed"
  };
  const f = groups[S.jf] ? S.jf : "all";
  const tabs = $("#jobtabs");
  if (tabs) put(tabs, [["all", "All"], ["processing", "Processing"], ["completed", "Completed"], ["failed", "Failed"]].map(([k, label]) =>
    `<button type="button" role="tab" class="job-tab ${f === k ? "on" : ""}" aria-selected="${f === k}" data-act="jobfilter" data-f="${k}">${label} <span>${S.jobs.filter(groups[k]).length}</span></button>`).join(""));
  const q = (S.jq || "").trim().toLowerCase();
  const list = S.jobs.filter(groups[f]).filter(j => !q || jobTitle(j).toLowerCase().includes(q));
  const latestId = latestDoneJobId();
  root.innerHTML = list.length ? list.map(j => jobHtml(j, latestId)).join("") : `<div class="empty"><b>No matching projects</b>Try another filter or search.</div>`;
}

function drawSelBar() {
  const bar = $("#selbar");
  if (!bar) return;
  const n = S.sel.size;
  bar.classList.toggle("on", n > 0 && S.view === "library");
  if (!n) return;
  bar.innerHTML = `
    <b>${n} selected</b>
    <button class="btn sm" data-act="selall">Select all</button>
    <button class="btn sm primary" data-act="seldl">${ic("down")}Download ZIP</button>
    <button class="btn sm" data-act="selgdrive">${ic("cloud")}Send to Drive</button>
    <button class="btn sm danger" data-act="seldel">${ic("trash")}Delete</button>
    <button class="btn sm" data-act="selclear">Cancel</button>`;
}

/* ============================================================ Safe Area & Padding Live Synchronizers */
function syncSafeAreaPaddingInputs(prefix, topVal, bottomVal) {
  const topSlider = $(`#${prefix}_pad_top`);
  const topInput = $(`#${prefix}_pad_top_num`);
  const bottomSlider = $(`#${prefix}_pad_bottom`);
  const bottomInput = $(`#${prefix}_pad_bottom_num`);
  if (topSlider) topSlider.value = topVal;
  if (topInput) topInput.value = topVal;
  if (bottomSlider) bottomSlider.value = bottomVal;
  if (bottomInput) bottomInput.value = bottomVal;
}

function updateEditorPaddingPreview(topVal, bottomVal) {
  topVal = Math.max(0, Math.min(45, Number(topVal) || 0));
  bottomVal = Math.max(0, Math.min(45, Number(bottomVal) || 0));
  if (topVal + bottomVal > 80) {
    const scale = 80 / (topVal + bottomVal);
    topVal = Math.round(topVal * scale);
    bottomVal = Math.round(bottomVal * scale);
  }
  syncSafeAreaPaddingInputs("ed", topVal, bottomVal);
  const activeVal = Math.max(20, 100 - topVal - bottomVal);

  const centerEl = $("#stageActiveCenter");
  const topOverlay = $("#previewPadTop");
  const bottomOverlay = $("#previewPadBottom");
  const tagTop = $("#tagPadTop");
  const tagBottom = $("#tagPadBottom");
  const activeAreaVal = $("#ed_active_area_val");
  const padSummary = $("#ed_pad_summary");
  const fovVal = $("#ed_fov_val");

  if (centerEl) {
    centerEl.style.top = `${topVal}%`;
    centerEl.style.height = `${activeVal}%`;
  }

  const topPx = Math.round(1920 * (topVal / 100));
  const botPx = Math.round(1920 * (bottomVal / 100));
  const activeHPx = Math.round(1920 * (activeVal / 100));
  const centerAR = 1080 / activeHPx;
  const fovPct = Math.min(100, Math.round((centerAR / (16/9)) * 1000) / 10);
  const zoomGain = Math.max(0, Math.round(((fovPct - 31.6) / 31.6) * 100));

  if (topOverlay) {
    topOverlay.style.height = `${topVal}%`;
    topOverlay.style.display = topVal > 0 ? "flex" : "none";
    if (tagTop) tagTop.innerHTML = `<span class="tag-dot"></span>Top Safe Area: ${topVal}% (${topPx}px)`;
  }

  if (bottomOverlay) {
    bottomOverlay.style.height = `${bottomVal}%`;
    bottomOverlay.style.display = bottomVal > 0 ? "flex" : "none";
    if (tagBottom) tagBottom.innerHTML = `<span class="tag-dot"></span>Bottom Safe Area: ${bottomVal}% (${botPx}px)`;
  }

  if (activeAreaVal) activeAreaVal.textContent = `${activeVal}% (${activeHPx}px)`;
  if (padSummary) padSummary.textContent = `Top: ${topPx}px • Bottom: ${botPx}px`;
  if (fovVal) fovVal.textContent = `${fovPct}% preserved (+${zoomGain}% wider view)`;

  document.querySelectorAll("[data-act='seteditorpad']").forEach(pill => {
    const t = Number(pill.getAttribute("data-top"));
    const b = Number(pill.getAttribute("data-bottom"));
    pill.classList.toggle("on", t === topVal && b === bottomVal);
  });
}

function updateComposerPaddingPreview(topVal, bottomVal) {
  topVal = Math.max(0, Math.min(45, Number(topVal) || 0));
  bottomVal = Math.max(0, Math.min(45, Number(bottomVal) || 0));
  if (topVal + bottomVal > 80) {
    const scale = 80 / (topVal + bottomVal);
    topVal = Math.round(topVal * scale);
    bottomVal = Math.round(bottomVal * scale);
  }
  syncSafeAreaPaddingInputs("o", topVal, bottomVal);
  const activeVal = Math.max(20, 100 - topVal - bottomVal);

  const topPx = Math.round(1920 * (topVal / 100));
  const botPx = Math.round(1920 * (bottomVal / 100));
  const activeHPx = Math.round(1920 * (activeVal / 100));
  const centerAR = 1080 / activeHPx;
  const layoutMode = $("#o_layout")?.value || "gameplay";
  const preservesFullWidth = layoutMode === "fit_canvas" || layoutMode === "blur";
  const splitScreen = layoutMode === "split";
  const fovPct = splitScreen
    ? null
    : preservesFullWidth
      ? 100
      : Math.min(100, Math.round((centerAR / (16/9)) * 1000) / 10);
  const zoomGain = fovPct === null ? null : Math.max(0, Math.round(((fovPct - 31.6) / 31.6) * 100));

  const centerEl = $("#composerActiveCenter");
  const topOverlay = $("#composerPadTop");
  const bottomOverlay = $("#composerPadBottom");
  const tagTop = $("#composerTagTop");
  const tagBottom = $("#composerTagBottom");
  const activeAreaVal = $("#o_active_area_val");
  const padSummary = $("#o_pad_summary");
  const fovVal = $("#o_fov_val");
  const zoomVal = $("#o_zoom_gain_val");

  if (centerEl) {
    centerEl.style.top = `${topVal}%`;
    centerEl.style.height = `${activeVal}%`;
  }

  if (topOverlay) {
    topOverlay.style.height = `${topVal}%`;
    topOverlay.style.display = topVal > 0 ? "flex" : "none";
    if (tagTop) tagTop.innerHTML = `<span class="tag-dot"></span>Top Safe Area: ${topVal}% (${topPx}px)`;
  }

  if (bottomOverlay) {
    bottomOverlay.style.height = `${bottomVal}%`;
    bottomOverlay.style.display = bottomVal > 0 ? "flex" : "none";
    if (tagBottom) tagBottom.innerHTML = `<span class="tag-dot"></span>Bottom Safe Area: ${bottomVal}% (${botPx}px)`;
  }

  if (activeAreaVal) activeAreaVal.innerHTML = `<strong style="color:var(--brand-text)">${activeVal}%</strong> (${activeHPx}px)`;
  if (padSummary) padSummary.textContent = `Top: ${topPx}px • Bottom: ${botPx}px`;
  if (fovVal) {
    fovVal.innerHTML = fovPct === null
      ? "Varies by detected speaker crops"
      : `<strong style="color:var(--brand-deep)">${fovPct}%</strong> of original width`;
  }
  if (zoomVal) {
    if (splitScreen) {
      zoomVal.textContent = "Depends on host/guest crops";
    } else if (preservesFullWidth) {
      zoomVal.innerHTML = `<strong style="color:var(--good)">+${zoomGain}% vs standard 9:16</strong>`;
    } else if (topVal === 0 && bottomVal === 0) {
      zoomVal.innerHTML = `<span style="color:var(--dim)">Standard 9:16 Cropping</span>`;
    } else {
      zoomVal.innerHTML = `<strong style="color:var(--good)">+${zoomGain}% Wider Field</strong>`;
    }
  }

  const gaugeBar = $("#o_gauge_active_bar");
  if (gaugeBar) gaugeBar.style.width = `${activeVal}%`;

  const statusBadge = $("#o_fov_status_badge");
  if (statusBadge) {
    if (preservesFullWidth) {
      statusBadge.textContent = "Full source width preserved";
      statusBadge.className = "telem-badge-opt balanced";
    } else if (splitScreen) {
      statusBadge.textContent = "Split crop varies";
      statusBadge.className = "telem-badge-opt balanced";
    } else if (topVal === 20 && bottomVal === 20) {
      statusBadge.textContent = `Recommended preset (+${zoomGain}% FOV)`;
      statusBadge.className = "telem-badge-opt optimal";
    } else if (topVal >= 15 && bottomVal >= 15) {
      statusBadge.textContent = `Expanded safe area (+${zoomGain}% FOV)`;
      statusBadge.className = "telem-badge-opt optimal";
    } else if (topVal > 0 || bottomVal > 0) {
      statusBadge.textContent = "Balanced Framing";
      statusBadge.className = "telem-badge-opt balanced";
    } else {
      statusBadge.textContent = "Standard 9:16 Crop";
      statusBadge.className = "telem-badge-opt standard";
    }
  }

  const explanation = $("#composerPaddingExplanation");
  if (explanation) {
    if (preservesFullWidth) {
      explanation.textContent =
        `Fit and Blur layouts preserve the full source width. Current padding reserves ` +
        `${topVal}% above and ${bottomVal}% below for hooks and captions; it changes the ` +
        `available canvas height, not the horizontal view.`;
    } else if (splitScreen) {
      explanation.textContent =
        `Split-screen frames the host and guest separately, so one source-width percentage ` +
        `is not meaningful. Current padding reserves ${topVal}% above and ${bottomVal}% ` +
        `below the stacked views for hooks and captions.`;
    } else {
      explanation.textContent =
        `Standard 9:16 cropping keeps 31.6% of the original 16:9 width. Current padding ` +
        `reserves ${topVal}% above and ${bottomVal}% below; ${activeVal}% of the canvas ` +
        `remains for video, retaining ${fovPct}% of its width (+${zoomGain}% vs standard).`;
    }
  }

  document.querySelectorAll("[data-act='setcomposerpad']").forEach(pill => {
    const t = Number(pill.getAttribute("data-top"));
    const b = Number(pill.getAttribute("data-bottom"));
    pill.classList.toggle("on", t === topVal && b === bottomVal);
  });
  updateComposerCaptionPreview();
  restoreComposerLivePreview();
}
/* ============================================================ Caption Appearance Live Preview */
function restoreComposerLivePreview() {
  const phone = $("#composerPhoneMockup");
  if (!phone?.classList.contains("has-exact-frame")) return;
  phone.classList.remove("has-exact-frame");

  const img = $("#composerImage");
  if (img?.dataset.previewSrc) {
    img.src = img.dataset.previewSrc;
    img.style.display = img.dataset.previewDisplay || "";
    delete img.dataset.previewSrc;
    delete img.dataset.previewDisplay;
  }
  const video = $("#composerVideo");
  if (video?.dataset.previewDisplay !== undefined) {
    video.style.display = video.dataset.previewDisplay;
    delete video.dataset.previewDisplay;
  }
  updateComposerCaptionPreview();
}

function updateComposerCaptionPreview() {
  const styleKey = normalizeCaptionStyleId($("#o_style")?.value || "clean");
  const selectedStyle = CAPTION_STYLE_OPTIONS.find(style => style.id === styleKey) || CAPTION_STYLE_OPTIONS[0];
  const sizeCustomized = $("#o_caption_size_customized")?.value === "1";
  const sizeInput = $("#o_caption_size");
  const fontSize = sizeCustomized
    ? Number(sizeInput?.value) || selectedStyle.fontSize
    : selectedStyle.fontSize;
  const lift        = Number($("#o_caption_lift")?.value)  || 460;
  const headlineTop = Number($("#o_headline_top")?.value)  || 180;

  const phone = $("#composerPhoneMockup");
  const scale = phone ? phone.clientWidth / 1080 : 0.25;
  const bottomPad = Number($("#o_pad_bottom")?.value || 15);
  const effectiveCaptionBottom = Math.max(lift, Math.round(1920 * bottomPad / 100) + 10);

  // ── Caption chip font-size ──────────────────────────────────
  const capChip = document.querySelector("#composerPreviewCaptions .preview-caption-chip");
  if (capChip) {
    capChip.className = `preview-caption-chip caption-look-${selectedStyle.id}`;
    capChip.style.fontSize = Math.round(fontSize * scale) + "px";
    applyCaptionLook(capChip, selectedStyle, scale);
  }

  // ── Caption wrap bottom offset ──────────────────────────────
  const capWrap = $("#composerPreviewCaptions");
  if (capWrap) {
    const activeBottomOffset = effectiveCaptionBottom - Math.round(1920 * bottomPad / 100);
    capWrap.style.bottom = Math.round(activeBottomOffset * scale) + "px";
    capWrap.style.display = phone?.classList.contains("has-exact-frame") || $("#o_captions")?.checked === false ? "none" : "";
  }

  // ── Headline banner top position & style ────────────────────
  // .preview-banner-wrap is absolute inside .tiktok-phone-mockup
  // headlineTop is in render-pixels; scale to preview-pixels
  const bannerWrap = $("#composerPreviewBanner");
  if (bannerWrap) {
    const tcStyle = $("#o_top_caption_style")?.value || "editorial_glass";
    const pill = $(".preview-banner-viral-pill", bannerWrap);
    if (pill) {
      pill.className = `preview-banner-viral-pill style-${tcStyle}`;
    }
    bannerWrap.style.top = Math.round(headlineTop * scale) + "px";
    bannerWrap.style.display = phone?.classList.contains("has-exact-frame") || $("#o_captions")?.checked === false ? "none" : "";
  }

  // ── Sync number inputs ──────────────────────────────────────
  const sizeNum = $("#o_caption_size_num");
  if (!sizeCustomized && sizeInput) sizeInput.value = selectedStyle.fontSize;
  if (sizeNum && document.activeElement !== sizeNum) sizeNum.value = fontSize;
  const liftNum = $("#o_caption_lift_num");
  if (liftNum && document.activeElement !== liftNum) liftNum.value = lift;
  const topNum  = $("#o_headline_top_num");
  if (topNum  && document.activeElement !== topNum)  topNum.value  = headlineTop;
  restoreComposerLivePreview();
}

function updateCaptionPreviewWords(wordIndex = 0, styleId = null) {
  const phone = $("#captionPreviewPhone");
  const chip = phone?.querySelector(".preview-caption-chip");
  if (!chip) return;

  const styleKey = normalizeCaptionStyleId(styleId || $("#captionPreviewDlg")?.dataset.style || $("#o_style")?.value || "clean");
  const style = CAPTION_STYLE_OPTIONS.find(option => option.id === styleKey) || CAPTION_STYLE_OPTIONS[0];
  const safeIndex = Math.max(0, Math.min(CAPTION_PREVIEW_WORDS.length - 1, wordIndex));
  const batch = style.batch || 3;
  const firstWord = Math.floor(safeIndex / batch) * batch;
  const phrase = CAPTION_PREVIEW_WORDS.slice(firstWord, firstWord + batch);
  chip.innerHTML = phrase.map((word, index) => {
    const safeWord = esc(word);
    if (firstWord + index === safeIndex) return `<b>${safeWord}</b>`;
    return style.reveal && firstWord + index > safeIndex ? `<span class="caption-word-hidden">${safeWord}</span>` : safeWord;
  }).join(" ");
  chip.className = `preview-caption-chip caption-look-${style.id}`;
  const scale = phone.clientWidth / 1080;
  const customizedSize = $("#o_caption_size_customized")?.value === "1";
  const fontSize = customizedSize ? Number($("#o_caption_size")?.value) || style.fontSize : style.fontSize;
  chip.style.fontSize = `${Math.max(9, Math.round(fontSize * scale))}px`;
  const bottomPad = Number($("#o_pad_bottom")?.value || 15);
  const captionLift = Number($("#o_caption_lift")?.value) || 460;
  const headlineTop = Number($("#o_headline_top")?.value) || 180;
  const effectiveCaptionBottom = Math.max(captionLift, Math.round(1920 * bottomPad / 100) + 10);
  const captionWrap = phone.querySelector(".preview-caption-wrap");
  if (captionWrap) {
    captionWrap.style.bottom = `${Math.round((effectiveCaptionBottom - Math.round(1920 * bottomPad / 100)) * scale)}px`;
    captionWrap.style.display = $("#o_captions")?.checked === false ? "none" : "flex";
  }
  const bannerWrap = phone.querySelector(".preview-banner-wrap");
  if (bannerWrap) bannerWrap.style.top = `${Math.round(headlineTop * scale)}px`;
  applyCaptionLook(chip, style, scale);
  CAPTION_PREVIEW_PLAYBACK.wordIndex = safeIndex;
}

function stopCaptionPreview() {
  clearInterval(CAPTION_PREVIEW_PLAYBACK.interval);
  clearTimeout(CAPTION_PREVIEW_PLAYBACK.timeout);
  CAPTION_PREVIEW_PLAYBACK.interval = 0;
  CAPTION_PREVIEW_PLAYBACK.timeout = 0;
  CAPTION_PREVIEW_PLAYBACK.active = false;
  CAPTION_PREVIEW_PLAYBACK.utterance = null;
  CAPTION_PREVIEW_PLAYBACK.startedAt = 0;
  CAPTION_PREVIEW_PLAYBACK.gotBoundary = false;
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();

  const playButton = $("#captionPreviewPlay");
  const stopButton = $("#captionPreviewStop");
  const progress = $("#captionPreviewProgress");
  const time = $("#captionPreviewTime");
  if (playButton) playButton.disabled = false;
  if (stopButton) stopButton.disabled = true;
  if (progress) progress.style.width = "0%";
  if (time) time.textContent = `0:00 / 0:${String(CAPTION_PREVIEW_MAX_SECONDS).padStart(2, "0")}`;
  $("#captionPreviewPhone video")?.pause();
  updateCaptionPreviewWords(0);
}

function finishCaptionPreview() {
  const elapsed = Math.min(CAPTION_PREVIEW_MAX_SECONDS, (performance.now() - CAPTION_PREVIEW_PLAYBACK.startedAt) / 1000);
  clearInterval(CAPTION_PREVIEW_PLAYBACK.interval);
  clearTimeout(CAPTION_PREVIEW_PLAYBACK.timeout);
  CAPTION_PREVIEW_PLAYBACK.interval = 0;
  CAPTION_PREVIEW_PLAYBACK.timeout = 0;
  CAPTION_PREVIEW_PLAYBACK.active = false;
  CAPTION_PREVIEW_PLAYBACK.utterance = null;

  const playButton = $("#captionPreviewPlay");
  const stopButton = $("#captionPreviewStop");
  const progress = $("#captionPreviewProgress");
  const time = $("#captionPreviewTime");
  if (playButton) playButton.disabled = false;
  if (stopButton) stopButton.disabled = true;
  if (progress) progress.style.width = `${elapsed / CAPTION_PREVIEW_MAX_SECONDS * 100}%`;
  if (time) time.textContent = `0:${String(Math.floor(elapsed)).padStart(2, "0")} / 0:${String(CAPTION_PREVIEW_MAX_SECONDS).padStart(2, "0")}`;
}

function syncCaptionPreviewControl(target) {
  const sourceId = target.dataset.captionSource;
  const source = sourceId ? $(`#${sourceId}`) : null;
  if (!source) return;

  if (source.type === "checkbox") source.checked = target.checked;
  else source.value = target.value;
  source.dispatchEvent(new Event("input", { bubbles: true }));
  target.value = source.value;

  const pairedSourceId = {
    o_caption_lift: "o_caption_lift_num",
    o_caption_lift_num: "o_caption_lift",
    o_headline_top: "o_headline_top_num",
    o_headline_top_num: "o_headline_top"
  }[sourceId];
  if (pairedSourceId) {
    const pairedTarget = $(`#captionPreviewDlg [data-caption-source="${pairedSourceId}"]`);
    const pairedSource = $(`#${pairedSourceId}`);
    if (pairedTarget && pairedSource) pairedTarget.value = pairedSource.value;
  }

  if (sourceId === "o_captions") {
    const wrap = $("#captionPreviewPhone .preview-caption-wrap");
    if (wrap) wrap.style.display = source.checked ? "flex" : "none";
  } else {
    updateCaptionPreviewWords(CAPTION_PREVIEW_PLAYBACK.wordIndex);
  }
}

function playCaptionPreview() {
  if (!("speechSynthesis" in window) || !("SpeechSynthesisUtterance" in window)) {
    toast("Voice preview is not supported by this browser.", "bad");
    return;
  }

  stopCaptionPreview();
  $("#captionPreviewPhone video")?.play().catch(() => {});
  const utterance = new SpeechSynthesisUtterance(CAPTION_PREVIEW_SCRIPT);
  const englishVoice = window.speechSynthesis.getVoices().find(voice => /^en([-_]|$)/i.test(voice.lang));
  utterance.lang = englishVoice?.lang || "en-US";
  if (englishVoice) utterance.voice = englishVoice;
  utterance.rate = 1.05;
  utterance.pitch = 1;
  utterance.volume = 1;
  utterance.onboundary = event => {
    if (event.name && event.name !== "word") return;
    const charIndex = Number(event.charIndex);
    if (!Number.isFinite(charIndex)) return;
    CAPTION_PREVIEW_PLAYBACK.gotBoundary = true;
    let wordIndex = CAPTION_PREVIEW_WORD_OFFSETS.findIndex(offset => offset > charIndex) - 1;
    if (wordIndex < 0) wordIndex = CAPTION_PREVIEW_WORDS.length - 1;
    updateCaptionPreviewWords(wordIndex);
  };
  utterance.onend = finishCaptionPreview;
  utterance.onerror = event => {
    if (event.error === "canceled" || event.error === "interrupted") return;
    finishCaptionPreview();
    toast(`Voice preview failed: ${event.error || "speech synthesis error"}`, "bad");
  };

  CAPTION_PREVIEW_PLAYBACK.active = true;
  CAPTION_PREVIEW_PLAYBACK.startedAt = performance.now();
  CAPTION_PREVIEW_PLAYBACK.utterance = utterance;
  CAPTION_PREVIEW_PLAYBACK.gotBoundary = false;
  $("#captionPreviewPlay").disabled = true;
  $("#captionPreviewStop").disabled = false;
  window.speechSynthesis.speak(utterance);

  CAPTION_PREVIEW_PLAYBACK.interval = window.setInterval(() => {
    const elapsed = Math.min(CAPTION_PREVIEW_MAX_SECONDS, (performance.now() - CAPTION_PREVIEW_PLAYBACK.startedAt) / 1000);
    if (!CAPTION_PREVIEW_PLAYBACK.gotBoundary && CAPTION_PREVIEW_WORDS.length) {
      updateCaptionPreviewWords(Math.min(CAPTION_PREVIEW_WORDS.length - 1, Math.floor(elapsed / CAPTION_PREVIEW_MAX_SECONDS * CAPTION_PREVIEW_WORDS.length)));
    }
    const progress = $("#captionPreviewProgress");
    const time = $("#captionPreviewTime");
    if (progress) progress.style.width = `${elapsed / CAPTION_PREVIEW_MAX_SECONDS * 100}%`;
    if (time) time.textContent = `0:${String(Math.floor(elapsed)).padStart(2, "0")} / 0:${String(CAPTION_PREVIEW_MAX_SECONDS).padStart(2, "0")}`;
  }, 100);
  CAPTION_PREVIEW_PLAYBACK.timeout = window.setTimeout(() => {
    window.speechSynthesis.cancel();
    finishCaptionPreview();
  }, CAPTION_PREVIEW_MAX_SECONDS * 1000);
}

function openCaptionPreview() {
  const dialog = $("#captionPreviewDlg");
  const sourcePhone = $("#composerPhoneMockup");
  if (!dialog || !sourcePhone) {
    toast("Caption preview is unavailable on this screen.", "bad");
    return;
  }

  stopCaptionPreview();
  const phone = sourcePhone.cloneNode(true);
  const previewImage = phone.querySelector("#composerImage");
  const previewVideo = phone.querySelector("#composerVideo");
  phone.querySelectorAll("[id]").forEach(element => element.removeAttribute("id"));
  phone.id = "captionPreviewPhone";
  phone.classList.remove("has-exact-frame");

  const sourceImage = sourcePhone.querySelector("#composerImage");
  if (sourceImage?.dataset.previewSrc && previewImage) {
    previewImage.src = sourceImage.dataset.previewSrc;
    previewImage.style.display = sourceImage.dataset.previewDisplay || "";
  }
  const sourceVideo = sourcePhone.querySelector("#composerVideo");
  if (sourceVideo && previewVideo) {
    if (sourceVideo.dataset.previewDisplay !== undefined) previewVideo.style.display = sourceVideo.dataset.previewDisplay;
    if (sourceVideo.currentSrc) previewVideo.src = sourceVideo.currentSrc;
    previewVideo.muted = true;
    previewVideo.loop = true;
    if (Number.isFinite(sourceVideo.currentTime)) previewVideo.currentTime = sourceVideo.currentTime;
  }
  const captionWrap = phone.querySelector(".preview-caption-wrap");
  if (captionWrap) captionWrap.style.display = "flex";

  const selectedStyle = normalizeCaptionStyleId($("#o_style")?.value || "clean");
  const captionStyleTiles = CAPTION_STYLE_OPTIONS.map(style => `
    <button type="button" class="tile-o" data-seg="o_style" data-v="${style.id}" aria-pressed="${style.id === selectedStyle}">
      <span class="cap-prev cap-look-${style.id}">${esc(style.lead)} <b>${esc(style.accent)}</b></span>
      ${esc(style.label)}
    </button>
  `).join("");
  const captionControlsSource = $("#addform .caption-control-grid");
  const captionControls = captionControlsSource?.cloneNode(true);
  captionControls?.querySelectorAll("[id]").forEach(element => {
    element.dataset.captionSource = element.id;
    element.id = `captionPreview_${element.id}`;
  });
  dialog.innerHTML = `
    <div class="caption-preview-shell">
      <header class="caption-preview-header">
        <div><span class="caption-preview-eyebrow">Caption styles</span><h2>Preview your captions</h2></div>
        <button type="button" class="btn icon ghost caption-preview-close" data-act="closecaptionpreview" aria-label="Close caption preview">${ic("x")}</button>
      </header>
      <div class="caption-preview-content">
        <section class="caption-preview-stage-column" aria-label="TikTok 9 by 16 caption preview">
          <div class="caption-preview-stage">${phone.outerHTML}</div>
          <span class="caption-preview-stage-label">TikTok frame · 9:16</span>
        </section>
        <section class="caption-preview-controls">
          <div class="caption-preview-script">
            <div class="caption-preview-script-heading"><strong>Up to 15-second voice-over sample</strong><span>English · local browser voice</span></div>
            <p>${esc(CAPTION_PREVIEW_SCRIPT)}</p>
            <div class="caption-preview-audio-controls">
              <button type="button" class="btn primary" id="captionPreviewPlay" data-act="captionpreviewplay">${ic("play")}Play voice-over</button>
              <button type="button" class="btn ghost" id="captionPreviewStop" data-act="captionpreviewstop" disabled>Stop</button>
              <span id="captionPreviewTime" role="timer">0:00 / 0:15</span>
            </div>
            <div class="caption-preview-progress" aria-hidden="true"><span id="captionPreviewProgress"></span></div>
            <small>Spoken audio uses a voice installed in your browser. This preview does not change exported clips.</small>
          </div>
          <section class="ob wide options-compact caption-preview-style-settings" aria-label="Caption settings">
            <div class="ot cap-head">
              <div class="caption-style-heading"><span>Caption style</span></div>
              <label><input type="checkbox" id="captionPreviewCaptions" data-caption-source="o_captions" ${$("#o_captions")?.checked === false ? "" : "checked"}>Generate animated captions</label>
            </div>
            <input type="hidden" id="captionPreviewStyle" value="${esc(selectedStyle)}">
            <div class="tiles3 caption-style-tiles" role="group" aria-label="Caption styles">${captionStyleTiles}</div>
          </section>
          ${captionControls?.outerHTML || ""}
        </section>
      </div>
    </div>
  `;
  dialog.dataset.style = selectedStyle;

  if (!dialog.dataset.eventsBound) {
    dialog.addEventListener("close", stopCaptionPreview);
    dialog.addEventListener("click", event => {
      if (event.target === dialog) dialog.close();
    });
    dialog.addEventListener("input", event => {
      if (event.target?.dataset.captionSource) syncCaptionPreviewControl(event.target);
    });
    dialog.dataset.eventsBound = "true";
  }
  dialog.showModal();
  updateCaptionPreviewWords(0, selectedStyle);
  const video = $("#captionPreviewPhone video");
  if (video) video.play().catch(() => {});
}

/* ============================================================ Clip Editor Dialog */
function closeClipPreview() {
  const dlg = $("#clipPreviewDlg");
  const video = $("#clipPreviewVideo");
  if (video) video.pause();
  if (dlg?.open) dlg.close();
}

function syncClipPreviewPlayback(video) {
  const stage = $("#clipPreviewStage");
  const button = $("#clipPreviewToggle");
  const isPlaying = !video.paused && !video.ended;
  if (stage) stage.classList.toggle("is-playing", isPlaying);
  if (button) {
    button.innerHTML = ic(isPlaying ? "pause" : "play");
    button.setAttribute("aria-label", isPlaying ? "Pause clip preview" : "Play clip preview");
  }
}

function startClipPreviewPlayback(video) {
  try {
    const attempt = video.play();
    if (attempt) {
      attempt.catch(error => {
        const status = $("#clipPreviewStatus");
        if (status) {
          status.textContent = video.error
            ? "This clip could not be loaded. Check that its video file is available."
            : error?.name === "NotAllowedError"
              ? "Playback was blocked. Press play to try again."
              : error?.name === "AbortError"
                ? "Playback was interrupted by the browser. Tap play to resume."
                : "Playback could not start. Press play to try again.";
          status.hidden = false;
        }
        syncClipPreviewPlayback(video);
      });
    }
  } catch (error) {
    const status = $("#clipPreviewStatus");
    if (status) {
      status.textContent = `Playback could not start: ${error.message || "media error"}`;
      status.hidden = false;
    }
  }
}

function openClipPreview(jid, cid) {
  const job = S.jobs.find(item => item.id === jid);
  const clip = job?.clips?.find(item => item.id === cid);
  if (!job || !clip) {
    toast("The selected clip could not be found.", "bad");
    return;
  }

  const dlg = $("#clipPreviewDlg");
  if (!dlg) {
    toast("Clip preview is unavailable.", "bad");
    return;
  }
  if (dlg.open) closeClipPreview();

  const filename = clip.filename || clip.output_file;
  const videoSrc = filename ? `/media/${job.id}/${encodeURIComponent(filename)}` : "";
  const cover = clip.cover || (clip.filename ? clip.filename.replace(/\.[^.]+$/, ".jpg") : "");
  const posterSrc = cover ? `/media/${job.id}/${encodeURIComponent(cover)}` : "";
  const caption = clip.social_kit?.tiktok?.caption || clip.description || clip.title || clip.hook || "Clip preview";

  dlg.innerHTML = `
    <div class="clip-preview-shell">
      <header class="clip-preview-toolbar">
        <div><span class="clip-preview-eyebrow">Preview</span><strong>TikTok-style feed</strong></div>
        <button type="button" class="btn icon ghost clip-preview-close" data-act="closeclippreview" aria-label="Close preview" title="Close preview">${ic("x")}</button>
      </header>
      <div class="clip-preview-content">
        <div class="clip-preview-stage-column">
          <div class="tiktok-preview-device">
            <div class="tiktok-preview-stage is-paused" id="clipPreviewStage">
              <video id="clipPreviewVideo" ${videoSrc ? `src="${esc(videoSrc)}"` : ""} ${posterSrc ? `poster="${esc(posterSrc)}"` : ""} preload="metadata" playsinline aria-label="Clip playback preview"></video>
              <div class="tiktok-feed-overlay" aria-hidden="true">
                <div class="tiktok-feed-topbar">
                  <span>Following</span><strong>For You</strong><span class="tiktok-feed-search">${ic("search")}</span>
                </div>
                <div class="tiktok-feed-actions">
                  <span class="tiktok-feed-avatar">${ic("user")}<i>+</i></span>
                  <span>${ic("heart")}</span>
                  <span>${ic("chat")}</span>
                  <span>${ic("bookmark")}</span>
                  <span>${ic("share")}</span>
                </div>
                <div class="tiktok-feed-caption">
                  <strong>@yourhandle</strong>
                  <span>${esc(caption)}</span>
                  <small>${ic("film")} Original sound</small>
                </div>
                <nav class="tiktok-feed-bottom-nav">
                  <span>${ic("home")}<small>Home</small></span>
                  <span>${ic("user")}<small>Friends</small></span>
                  <b>+</b>
                  <span>${ic("chat")}<small>Inbox</small></span>
                  <span>${ic("user")}<small>Profile</small></span>
                </nav>
              </div>
              <button type="button" class="tiktok-preview-toggle" id="clipPreviewToggle" data-act="clippreviewtoggle" aria-label="${videoSrc ? "Pause clip preview" : "No video file available"}" ${videoSrc ? "" : "disabled"}>${ic("play")}</button>
              <p class="clip-preview-status" id="clipPreviewStatus" role="status" ${videoSrc ? "hidden" : ""}>${videoSrc ? "" : "No video file is available for this clip."}</p>
            </div>
          </div>
        </div>
        <aside class="clip-preview-info">
          <span class="clip-preview-eyebrow">Ready to post</span>
          <h2>${esc(clip.title || clip.hook || "Viral clip")}</h2>
          <p>Preview the clip in a TikTok-style feed. Profile details and engagement controls are illustrative; no real account or metrics are connected.</p>
          <div class="clip-preview-info-actions">
            <button type="button" class="btn primary" data-act="openclip" data-j="${esc(jid)}" data-c="${esc(cid)}">${ic("sliders")}<span>Edit this clip</span></button>
            <button type="button" class="btn ghost" data-act="closeclippreview">${ic("x")}<span>Close preview</span></button>
          </div>
        </aside>
      </div>
    </div>`;

  const video = $("#clipPreviewVideo");
  if (!video) {
    toast("Clip preview video could not be initialized.", "bad");
    return;
  }
  video.addEventListener("play", () => {
    const status = $("#clipPreviewStatus");
    if (status) status.hidden = true;
    syncClipPreviewPlayback(video);
  });
  video.addEventListener("pause", () => syncClipPreviewPlayback(video));
  video.addEventListener("ended", () => syncClipPreviewPlayback(video));
  video.addEventListener("error", () => {
    const status = $("#clipPreviewStatus");
    if (status) {
      status.textContent = "This clip could not be loaded. Check that its video file is available.";
      status.hidden = false;
    }
    syncClipPreviewPlayback(video);
  });
  video.addEventListener("click", () => {
    if (video.paused) startClipPreviewPlayback(video);
    else video.pause();
  });
  dlg.addEventListener("close", () => video.pause(), { once: true });
  dlg.showModal();
  if (videoSrc) startClipPreviewPlayback(video);
}

async function openClip(jid, cid) {
  const listed = S.jobs.find(x => x.id === jid)?.clips?.find(x => x.id === cid);
  if (listed && !Array.isArray(listed.words)) {
    try {
      const proj = await api(`/api/projects/${jid}`);
      const full = (proj.clips || []).find(x => x.id === cid);
      listed.words = Array.isArray(full?.words) ? full.words : [];
    } catch (e) {
      listed.words = [];
    }
  }
  D.jid = jid;
  D.cid = cid;
  const j = S.jobs.find(x => x.id === jid);
  const c = j?.clips.find(x => x.id === cid);
  if (!c) return;
  const topCaption = c.top_caption || c.hook || c.title || "";
  const clipCaptionStyle = normalizeCaptionStyleId(c.subtitle_style || "hormozi");

  closeClipPreview();
  const dlg = $("#clipdlg");
  const filename = c.filename || c.output_file;
  const videoSrc = filename ? `/media/${j.id}/${encodeURIComponent(filename)}` : "";
  const thumbSrc = c.cover ? `/media/${j.id}/${encodeURIComponent(c.cover)}` : (c.filename ? `/media/${j.id}/${encodeURIComponent(c.filename.replace(/\.[^.]+$/, '.jpg'))}` : "");
  const words = c.words || listed?.words || [];
  D.activeWords = JSON.parse(JSON.stringify(words));
  D.selectedWordIdx = null;

  const topPad = Math.max(0, Math.min(45, Number(c.top_padding || 0)));
  const bottomPad = Math.max(0, Math.min(45, Number(c.bottom_padding || 0)));
  const activeArea = Math.max(20, 100 - topPad - bottomPad);

  // Initialize Thumbnail Designer State for this clip
  D.thumbStyle = "hormozi";
  D.thumbColor = "#FFE600";
  D.thumbArch = "curiosity";
  D.thumbCopySource = "";
  D.thumbCopyModel = "";
  D.thumbSec = Math.min((c.end || 30), (c.start || 0) + 1.2);

  const defaultHl1 = "";
  const defaultHl2 = "";
  const defaultCat = "";

  dlg.innerHTML = `
    <div class="editor">
      <!-- Left Stage: 9:16 Vertical Player & TikTok Cover Studio Switcher -->
      <div class="stage" id="stage">
        <div class="stage-mode-bar">
          <button type="button" class="stage-tab-btn active" id="btn_stage_video" data-act="switchstagemode" data-mode="video">
            ${ic("film")} Video Player
          </button>
          <button type="button" class="stage-tab-btn" id="btn_stage_thumb" data-act="switchstagemode" data-mode="thumb">
            🖼️ TikTok Cover Studio
          </button>
        </div>

        <div class="stage-canvas-frame" id="stageCanvasFrame">
          <!-- Video Player Mode -->
          <video id="editorVideo" src="${videoSrc}" controls autoplay playsinline style="position:absolute;inset:0;width:100%;height:100%;object-fit:contain;z-index:1;background:#0B0D0C"></video>

          <!-- Top Safe Area Shaded Overlay -->
          <div class="safe-pad-zone top" id="previewPadTop" style="height:${topPad}%;display:${topPad > 0 ? "flex" : "none"};z-index:4">
            <span class="pad-zone-tag" id="tagPadTop">Top Safe Area: ${topPad}%</span>
          </div>

          <!-- Bottom Safe Area Shaded Overlay -->
          <div class="safe-pad-zone bottom" id="previewPadBottom" style="height:${bottomPad}%;display:${bottomPad > 0 ? "flex" : "none"};z-index:4">
            <span class="pad-zone-tag" id="tagPadBottom">Bottom Safe Area: ${bottomPad}%</span>
          </div>

          <!-- Social UI Safe Zone Mock Overlay (TikTok / Reels / Shorts) -->
          <div class="safe-zone-overlay" id="editorSafeZone">
            <div class="safe-zone-top">Top Header Safe Zone (TikTok / Reels)</div>
            <div class="safe-zone-right">
              <div class="mock-btn-profile">👤</div>
              <div class="mock-btn-action">❤️</div>
              <div class="mock-btn-action">💬</div>
              <div class="mock-btn-action">↗️</div>
            </div>
            <div class="safe-zone-bottom">@creator • Caption & Sound Area</div>
          </div>

          <!-- TikTok Thumbnail Cover Studio Stage Overlay -->
          <div class="thumb-studio-stage" id="thumbStudioStage" style="display:none">
            <div class="thumb-preview-wrap">
              <img id="editorThumbImg" class="thumb-preview-img" src="${thumbSrc || ''}" alt="TikTok Cover Thumbnail">

              <!-- TikTok 3:4 Profile Grid Overlay Guide -->
              <div class="tiktok-grid-guide" id="ttGridGuide" style="display:flex">
                <span class="grid-guide-tag">📐 3:4 Profile Grid Safe Zone</span>
                <span class="grid-guide-tag">Centered on Profile</span>
              </div>

              <!-- TikTok-style action rail and creator caption -->
              <div class="tiktok-mock-overlay" id="ttMockOverlay" style="display:flex">
                <div class="tt-mock-actions">
                  <div class="tt-mock-btn" aria-label="Like"><div class="tt-mock-icon">${ic("heart")}</div></div>
                  <div class="tt-mock-btn" aria-label="Comment"><div class="tt-mock-icon">${ic("chat")}</div></div>
                  <div class="tt-mock-btn" aria-label="Save"><div class="tt-mock-icon">${ic("bookmark")}</div></div>
                  <div class="tt-mock-btn" aria-label="Share"><div class="tt-mock-icon">${ic("share")}</div></div>
                  <div class="tt-mock-disc"></div>
                </div>
                <div class="tt-mock-caption-zone">
                  <div class="tt-mock-user">@yourhandle</div>
                  <div class="tt-mock-desc">${esc(c.title || "Podcast highlight")}</div>
                  <div class="tt-mock-sound">${ic("film")} Original sound</div>
                </div>
              </div>
            </div>

            <!-- Frame Timestamp Scrubber -->
            <div class="thumb-scrubber-bar">
              <span style="font-size:11px;font-weight:700;color:var(--dim);white-space:nowrap">📸 Frame:</span>
              <input type="range" id="ed_thumb_sec" min="${c.start || 0}" max="${c.end || 30}" step="0.5" value="${D.thumbSec}" oninput="document.getElementById('ed_thumb_sec_val').textContent = Number(this.value).toFixed(1) + 's'; D.thumbSec = Number(this.value);">
              <span id="ed_thumb_sec_val" style="font-size:11px;font-weight:800;color:var(--brand-text);min-width:32px">${D.thumbSec.toFixed(1)}s</span>
              <button type="button" class="btn sm" data-act="grabthumbframe" data-c="${c.id}" style="padding:2px 8px;font-size:11px" title="Scrub & re-render cover with this speaker frame">Sample</button>
            </div>
          </div>
        </div>
      </div>

      <!-- Right Panel: Streamlined Tabbed Inspector -->
      <div class="panel">
        <!-- Top Dialog Header -->
        <div class="modal-dialog-header">
          <div class="modal-header-meta">
            <span class="badge ${scoreCls(c.virality_score || 90)}" style="position:static">Score ${c.virality_score || 90} · High engagement hook</span>
            <h3 class="modal-clip-title">${esc(c.title || "Viral Clip")}</h3>
          </div>
          <button class="btn icon ghost modal-close-btn" data-act="closedlg" title="Close editor">${ic("x")}</button>
        </div>

        <!-- AI Video Edit Copilot -->
        <div class="ai-copilot-container">
          <div class="ai-copilot-header">
            <span class="ai-copilot-title">${ic("bolt")} AI Video Edit Copilot</span>
            <span class="ai-copilot-badge">Natural Language Re-Editor</span>
          </div>
          <div class="ai-copilot-input-row">
            <input id="ai_copilot_prompt" placeholder="Command AI: e.g. 'Make hook more aggressive', 'Focus on wealth', 'Hype style'..." />
            <button type="button" class="btn sm primary" data-act="runcopilot">${ic("bolt")} Apply Edit</button>
          </div>
          <div class="ai-copilot-quick-chips">
            <button type="button" class="copilot-chip" data-act="copilotpreset" data-preset="sharpen_hook">⚡ Sharpen Hook</button>
            <button type="button" class="copilot-chip" data-act="copilotpreset" data-preset="add_controversy">🔥 Add Controversy</button>
            <button type="button" class="copilot-chip" data-act="copilotpreset" data-preset="focus_wealth">💰 Focus on Wealth</button>
            <button type="button" class="copilot-chip" data-act="copilotpreset" data-preset="mrbeast_hype">⚡ MrBeast Subtitles</button>
            <button type="button" class="copilot-chip" data-act="copilotpreset" data-preset="clean_editorial">🎯 Clean Minimal</button>
          </div>
        </div>

        <!-- Clean Navigation Tabs for Edit Modal -->
        <div class="modal-subnav-tabs" role="tablist">
          <button type="button" class="modal-tab-btn active" data-modaltab="video" role="tab">
            ${ic("sliders")} Video & Framing
          </button>
          <button type="button" class="modal-tab-btn" data-modaltab="captions" role="tab">
            ${ic("chat")} Captions & Words
          </button>
          <button type="button" class="modal-tab-btn" data-modaltab="cover" role="tab">
            🖼️ Cover Studio
          </button>
          <button type="button" class="modal-tab-btn" data-modaltab="social" role="tab">
            ${ic("send")} Social Copy
          </button>
        </div>

        <!-- TAB 1: VIDEO & FRAMING -->
        <div class="modal-tab-pane active" id="pane_modaltab_video">
          <!-- Hook Text & Caption Style -->
          <div class="modal-field-group clip-hook-editor">
            <div class="clip-hook-editor-head">
              <div>
                <label class="clip-hook-label" for="ed_hook">On-video top caption (AI explanatory hook)</label>
                <p class="clip-hook-help">AI analyzes the full clip transcript with every minor detail to craft an engaging explanation. Lengthy captions smoothly overlap onto the video.</p>
              </div>
              <button type="button" class="btn sm clip-hook-generate" data-act="aihooks">
                ✨ AI Analyze &amp; Generate
              </button>
            </div>
            <textarea id="ed_hook" class="clip-hook-input" rows="3" maxlength="240"
              aria-describedby="ed_hook_help ed_hook_count"
              placeholder="Write an engaging, explanatory caption telling viewers what this clip reveals...">${esc(topCaption)}</textarea>
            <div class="clip-hook-meta">
              <span id="ed_hook_help">Shown at the top of the video; overflows smoothly onto the video frame if lengthy.</span>
              <span id="ed_hook_count">${topCaption.length}/240</span>
            </div>
            <div id="ai_hooks_panel" class="clip-hook-suggestions" style="display:none"></div>
          </div>

          <div class="two">
            <label class="f">Spoken Caption Style
              <select id="ed_style">
                ${CAPTION_STYLE_OPTIONS.map(style => `<option value="${style.id}" ${clipCaptionStyle === style.id ? "selected" : ""}>${esc(style.label)}</option>`).join("")}
              </select>
            </label>
            <label class="f">Top Caption Style
              <select id="ed_top_caption_style">
                <option value="tiktok_box" ${c.top_caption_style === "tiktok_box" ? "selected" : ""}>TikTok white box</option>
                <option value="tiktok_dark" ${c.top_caption_style === "tiktok_dark" ? "selected" : ""}>TikTok dark box</option>
                <option value="tiktok_bold" ${c.top_caption_style === "tiktok_bold" ? "selected" : ""}>Bold outline (all caps)</option>
                <option value="editorial_glass" ${(c.top_caption_style || "editorial_glass") === "editorial_glass" ? "selected" : ""}>Editorial Glass Card (Gold)</option>
                <option value="neon_cinema" ${c.top_caption_style === "neon_cinema" ? "selected" : ""}>Neon Cinema Card (Cyan)</option>
                <option value="clean_light" ${c.top_caption_style === "clean_light" ? "selected" : ""}>Clean Editorial Light</option>
                <option value="bold_impact" ${c.top_caption_style === "bold_impact" ? "selected" : ""}>Bold Floating Text</option>
              </select>
            </label>
          </div>
          <div class="two" style="grid-template-columns:1fr">
            <label class="f">Camera Layout & Framing
              <select id="ed_layout" onchange="const fb=document.getElementById('ed_fit_options'); if(fb) fb.style.display=(this.value==='fit_canvas'?'block':'none'); const v=document.getElementById('editorVideo'); if(v) v.style.objectFit=(this.value==='fit_canvas'?'contain':'cover');">
                <option value="fit_canvas" ${c.layout_mode === "fit_canvas" ? "selected" : ""}>Fit Full Video (Zero Crop)</option>
                <option value="face_center" ${c.layout_mode === "face_center" ? "selected" : ""}>Smart Face Center</option>
                <option value="speaker_focus" ${c.layout_mode === "speaker_focus" ? "selected" : ""}>Active Speaker Tracking</option>
                <option value="split_screen" ${c.layout_mode === "split_screen" ? "selected" : ""}>Split-Screen (Host + Guest)</option>
                <option value="blur" ${c.layout_mode === "blur" ? "selected" : ""}>Blurred Ambient Fill</option>
                <option value="center_crop" ${c.layout_mode === "center_crop" ? "selected" : ""}>Center Crop (9:16)</option>
              </select>
            </label>
          </div>

          <!-- Safe Area & Spacing Controls in Clip Editor -->
          <div class="safe-area-panel" id="ed_safe_area_panel">
            <div class="safe-area-header">
              <div class="safe-area-title">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M3 15h18"/></svg>
                <span>Safe Area & Padding</span>
              </div>
              <button type="button" class="btn-pad-reset" id="btn_pad_reset" data-act="reseteditorpad">
                <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/></svg>
                Reset to 0%
              </button>
            </div>

            <div class="preset-section" style="margin-bottom:10px">
              <span class="preset-label">Quick Presets:</span>
              <div class="preset-pills-row">
                <button type="button" class="preset-pill ${topPad===10&&bottomPad===10?'on':''}" data-act="seteditorpad" data-top="10" data-bottom="10">
                  <span class="preset-title">10% + 10%</span><small>80% Area</small>
                </button>
                <button type="button" class="preset-pill ${topPad===15&&bottomPad===15?'on':''}" data-act="seteditorpad" data-top="15" data-bottom="15">
                  <span class="preset-title">15% + 15%</span><small>70% Area</small>
                </button>
                <button type="button" class="preset-pill star ${topPad===20&&bottomPad===20?'on':''}" data-act="seteditorpad" data-top="20" data-bottom="20">
                  <span class="preset-title">20% + 20% <span class="badge-rec">RECOMMENDED</span></span><small>60% Area</small>
                </button>
                <button type="button" class="preset-pill ${topPad===25&&bottomPad===25?'on':''}" data-act="seteditorpad" data-top="25" data-bottom="25">
                  <span class="preset-title">25% + 25%</span><small>50% Area</small>
                </button>
              </div>
            </div>
            
            <div class="pad-control-grid">
              <div class="pad-control-row">
                <div class="pad-label-row">
                  <div class="pad-label-left">
                    <span class="pad-icon-dot top"></span>
                    <span class="pad-label">Top Padding (Hook Safe Area)</span>
                  </div>
                  <div class="pad-val-box">
                    <input type="number" id="ed_pad_top_num" class="pad-num-input" min="0" max="45" step="1" value="${topPad}">
                    <span class="pad-unit">%</span>
                  </div>
                </div>
                <input type="range" id="ed_pad_top" class="pad-slider" min="0" max="45" step="1" value="${topPad}">
              </div>

              <div class="pad-control-row">
                <div class="pad-label-row">
                  <div class="pad-label-left">
                    <span class="pad-icon-dot bottom"></span>
                    <span class="pad-label">Bottom Padding (Captions Safe Area)</span>
                  </div>
                  <div class="pad-val-box">
                    <input type="number" id="ed_pad_bottom_num" class="pad-num-input" min="0" max="45" step="1" value="${bottomPad}">
                    <span class="pad-unit">%</span>
                  </div>
                </div>
                <input type="range" id="ed_pad_bottom" class="pad-slider" min="0" max="45" step="1" value="${bottomPad}">
              </div>
            </div>

            <div class="pad-active-bar">
              <span>Active Framing: <strong id="ed_active_area_val" style="color:var(--brand-text)">${activeArea}%</strong> (<span id="ed_fov_val">${Math.min(100, Math.round(((1080 / Math.round(1920 * (activeArea / 100))) / (16/9)) * 1000) / 10)}% kept</span>)</span>
              <span id="ed_pad_summary" style="font-size:10px;color:var(--soft-text)">Top: ${Math.round(1920*topPad/100)}px • Bottom: ${Math.round(1920*bottomPad/100)}px</span>
            </div>

            <button type="button" class="btn sm" data-act="rendereditorframe" style="width:100%;margin-top:8px;background:rgba(132, 184, 18,0.12);border:1px solid rgba(132, 184, 18,0.4);color:var(--brand-text);font-weight:700">
              ${ic("film")}📸 Snapshot Exact FFmpeg Rendered Frame
            </button>
          </div>

          <div id="ed_fit_options" style="display:${(c.layout_mode === 'fit_canvas' || !c.layout_mode) ? 'block' : 'none'};background:#171A18;border:1px solid rgba(255,255,255,0.1);border-radius:8px;padding:10px;margin-bottom:8px;color:var(--strong-text)">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px">
              <span style="font-size:11.5px;font-weight:700">Top Space (Hook Placement)</span>
              <span id="ed_top_space_val" style="font-size:12px;font-weight:800;color:var(--brand-text)">450px</span>
            </div>
            <input type="range" id="ed_top_space" min="150" max="800" step="10" value="450" style="width:100%"
              oninput="document.getElementById('ed_top_space_val').textContent = this.value + 'px'">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-top:6px">
              <span style="font-size:11.5px;font-weight:700">Canvas Background</span>
              <select id="ed_canvas_bg" style="font-size:11.5px;padding:3px 6px">
                <option value="solid_black" selected>Studio Black (#0B0D0C) — 100% Solid Clean</option>
                <option value="heavy_blur">Ultra-Heavy Ambient Blur</option>
              </select>
            </div>
          </div>

          <div class="two">
            <label class="f">Color Grading Preset
              <select id="ed_color">
                <option value="none">Natural (Original Colors)</option>
                <option value="cinematic_pop" selected>Cinematic Pop (Vibrant Social Feed)</option>
                <option value="moody_studio">Moody Studio (Dramatic Deep Shadows)</option>
                <option value="clean_crisp">Clean Crisp (Sharpened Daylight)</option>
                <option value="warm_golden">Warm Golden (Studio Amber Glow)</option>
              </select>
            </label>
            <label class="f">Watermark / Creator Handle
              <input id="ed_watermark" placeholder="@yourhandle (optional)" value="" maxlength="30">
            </label>
          </div>

          <div style="margin-bottom:8px">
            <label class="sw"><input type="checkbox" id="ed_clarifier" checked><span style="color:var(--strong-text)">Studio Voice Clarifier (FFT Denoising & Broadcast Normalizer)</span></label>
          </div>

          <div style="margin-bottom:12px">
            <label class="f">Voice Pitch (Anti-Copyright Shield)
              <select id="ed_pitch">${pitchOptionsHtml()}</select>
            </label>
            ${pitchPreviewBtns("ed_pitch", jid)}
          </div>

          <div class="two">
            <label class="f">Start (seconds)<input id="ed_start" type="number" step="0.5" value="${c.start || 0}"></label>
            <label class="f">End (seconds)<input id="ed_end" type="number" step="0.5" value="${c.end || 30}"></label>
          </div>
        </div>

        <!-- TAB 2: CAPTIONS & WORD KARAOKE -->
        <div class="modal-tab-pane" id="pane_modaltab_captions">
          <div class="row" style="justify-content:space-between;align-items:center;margin-bottom:8px">
            <span style="font-size:12px;font-weight:700;color:var(--strong-text)">Interactive Word Karaoke</span>
            <span style="font-size:11px;color:var(--soft-text)">Click any word to seek, correct, or color-tag</span>
          </div>

          <div class="karaoke-chips-flow" id="karaokeChips">
            ${words.length ? words.map((w, idx) => `
              <span class="word-chip ${w.color ? "hl-" + w.color : ""}" data-idx="${idx}" data-word="${esc(w.word)}" data-start="${w.start}" data-end="${w.end}">${esc(w.word)}</span>
            `).join("") : `<span class="sub" style="color:var(--soft-text)">Click words in video to seek</span>`}
          </div>

          <!-- Word Inspector Card -->
          <div id="word_inspector" style="display:none;background:#171A18;border:1px solid rgba(132, 184, 18,0.3);border-radius:8px;padding:12px;margin:10px 0;color:var(--strong-text)">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
              <span style="font-size:12px;font-weight:700">Selected Word: <b id="inspect_word_label" style="color:var(--brand-text)"></b></span>
              <button type="button" class="btn sm ghost" onclick="document.getElementById('word_inspector').style.display='none'">✕</button>
            </div>
            <div style="display:flex;gap:6px;margin-bottom:8px">
              <input id="inspect_word_input" placeholder="Edit word text..." style="flex:1">
              <button type="button" class="btn sm primary" data-act="applywordedit">Save Word Text</button>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
              <span style="font-size:11px;color:var(--soft-text)">Color Tag:</span>
              <button type="button" class="btn sm ghost" data-act="tagwordcolor" data-color="gold" style="color:#FFB800">● Gold</button>
              <button type="button" class="btn sm ghost" data-act="tagwordcolor" data-color="green" style="color:#00FF55">● Green</button>
              <button type="button" class="btn sm ghost" data-act="tagwordcolor" data-color="coral" style="color:#FF3333">● Red</button>
              <button type="button" class="btn sm ghost" data-act="tagwordcolor" data-color="cyan" style="color:#00E5FF">● Cyan</button>
              <button type="button" class="btn sm ghost" data-act="tagwordcolor" data-color="none" style="color:var(--soft-text)">✕ None</button>
              <span style="font-size:11px;color:var(--soft-text);margin-left:6px">Timeline:</span>
              <button type="button" class="btn sm ghost" data-act="setwordstart" style="color:var(--strong-text)">Set Start Cut</button>
              <button type="button" class="btn sm ghost" data-act="setwordend" style="color:var(--strong-text)">Set End Cut</button>
            </div>
          </div>
        </div>

        <!-- TAB 3: TIKTOK COVER STUDIO -->
        <div class="modal-tab-pane" id="pane_modaltab_cover">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">
            <div>
              <h4 style="margin:0;font-size:13px;font-weight:700;color:var(--strong-text)">Universal Editorial Cover Studio</h4>
              <p class="sub" style="font-size:11.5px;color:var(--soft-text)">Short, transcript-aware copy with clear spacing and TikTok-safe placement</p>
            </div>
            <button type="button" class="btn sm" data-act="aithumbhooks" data-c="${c.id}" style="background:linear-gradient(135deg,#C5F23A,#FFB800);color:#101311;font-weight:700;font-size:11px">
              ${ic("bolt")}AI Hook Ideas
            </button>
          </div>

          <!-- Dropdown/Panel for AI Suggested Thumbnail Hooks -->
          <div id="ai_thumb_hooks_panel" style="display:none;background:#151816;border:1px solid rgba(132, 184, 18,0.3);border-radius:8px;padding:10px;margin-bottom:12px"></div>

          <!-- 3 Pre-Generated Viral Variations Gallery -->
          ${(() => {
            const modalCovers = (c.covers && c.covers.length) ? c.covers : (c.cover ? [c.cover] : []);
            if (!modalCovers.length) return "";
            return `
              <div class="covers-variation-gallery">
                <div class="covers-gallery-title-row">
                  <span class="gallery-title">🎯 3 Pre-Generated Viral Cover Variations</span>
                  <span class="gallery-subtitle">Choose the highest-CTR angle for TikTok. Click "Set Active" to select as primary cover.</span>
                </div>
                <div class="covers-cards-grid">
                  ${modalCovers.map((cov, idx) => {
                    const cSrc = `/media/${j.id}/${encodeURIComponent(cov)}`;
                    const isCurrent = (cov === (c.cover || modalCovers[0]));
                    const archetypes = [
                      { name: "Cognitive Dissonance", icon: "🤯", desc: "Flagship diagonal split with evidence prop & belief-shattering hook", accent: "#FFE600" },
                      { name: "Loss Aversion Alert", icon: "⚠️", desc: "Alarming red contrast warning & doctor/mistake callout", accent: "#EF4444" },
                      { name: "Authority Blueprint", icon: "🎯", desc: "Cyan system blueprint & credible framework", accent: "#00E5FF" }
                    ];
                    const aInfo = archetypes[idx] || { name: `Cover ${idx + 1}`, icon: "🖼️", desc: "Viral generated thumbnail", accent: "#FFE600" };
                    return `
                      <div class="cover-card-box ${isCurrent ? 'is-active-cover' : ''}">
                        <div class="cover-card-preview">
                          <img src="${cSrc}" alt="${aInfo.name}" loading="lazy">
                          ${isCurrent ? `<span class="active-cover-pill">✓ ACTIVE</span>` : ""}
                        </div>
                        <div class="cover-card-meta">
                          <div class="cover-card-name" style="color:${aInfo.accent}">${aInfo.icon} ${aInfo.name}</div>
                          <div class="cover-card-desc">${aInfo.desc}</div>
                          <div class="cover-card-actions">
                            <button type="button" class="btn sm ${isCurrent ? 'ghost disabled' : 'primary-soft'}" data-act="setdefaultcover" data-c="${c.id}" data-cov="${esc(cov)}" data-src="${cSrc}">
                              ${isCurrent ? '✓ Active' : 'Set Active'}
                            </button>
                            <a class="btn sm icon ghost" href="${cSrc}" download="${esc(cov.split('/').pop())}" title="Download 1080x1920 JPG">🖼️</a>
                          </div>
                        </div>
                      </div>
                    `;
                  }).join("")}
                </div>
              </div>
            `;
          })()}

          <div style="font-size:12px;font-weight:700;color:var(--dim);margin:14px 0 8px 0;border-top:1px dashed var(--line);padding-top:10px">
            🎨 Cover Studio Designer & Psychological Customizer:
          </div>

          <!-- Designer Layout Style Row -->
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
            <span style="font-size:11.5px;font-weight:700">Designer Layout System</span>
            <span style="font-size:10.5px;color:var(--brand-text)">TikTok 9:16 Safe Zone Verified</span>
          </div>
          <div class="hook-archetypes-row" style="margin-bottom:10px">
            <button type="button" class="thumb-style-pill ${D.thumbStyle === 'top_hook_infographic' || !D.thumbStyle ? 'on' : ''}" data-act="setthumbstyle" data-style="top_hook_infographic">👑 Top Hook + Infographic</button>
            <button type="button" class="thumb-style-pill ${D.thumbStyle === 'viral_split' ? 'on' : ''}" data-act="setthumbstyle" data-style="viral_split">⚡ Viral Diagonal Split</button>
            <button type="button" class="thumb-style-pill ${D.thumbStyle === 'question_pill' ? 'on' : ''}" data-act="setthumbstyle" data-style="question_pill">🔲 Translucent Focus Card</button>
            <button type="button" class="thumb-style-pill ${D.thumbStyle === 'editorial_premium' ? 'on' : ''}" data-act="setthumbstyle" data-style="editorial_premium">⬛ Editorial Dark Studio</button>
          </div>

          <!-- Content-Aware Infographic Visual Selector -->
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
            <span style="font-size:11.5px;font-weight:700">Content-Aware Infographic Visual</span>
            <span style="font-size:10.5px;color:var(--brand-text)">Auto-Detected from Clip Transcript</span>
          </div>
          <div class="hook-archetypes-row" style="margin-bottom:12px;flex-wrap:wrap;gap:6px">
            <button type="button" class="thumb-concept-pill ${!D.thumbConcept || D.thumbConcept === 'auto' ? 'on' : ''}" data-act="setthumbconcept" data-concept="auto">✨ Auto-Detect</button>
            <button type="button" class="thumb-concept-pill ${D.thumbConcept === 'glucose_spike' ? 'on' : ''}" data-act="setthumbconcept" data-concept="glucose_spike">📱 CGM Glucose Spike</button>
            <button type="button" class="thumb-concept-pill ${D.thumbConcept === 'artery_plaque' ? 'on' : ''}" data-act="setthumbconcept" data-concept="artery_plaque">🩸 Artery Plaque</button>
            <button type="button" class="thumb-concept-pill ${D.thumbConcept === 'zone2_cardio' ? 'on' : ''}" data-act="setthumbconcept" data-concept="zone2_cardio">⏱️ Zone 2 Speedometer</button>
            <button type="button" class="thumb-concept-pill ${D.thumbConcept === 'fasting_plate' ? 'on' : ''}" data-act="setthumbconcept" data-concept="fasting_plate">🍽️ Fasting Plate (Red X)</button>
            <button type="button" class="thumb-concept-pill ${D.thumbConcept === 'muscle_loss' ? 'on' : ''}" data-act="setthumbconcept" data-concept="muscle_loss">⚠️ Muscle MRI Scan</button>
            <button type="button" class="thumb-concept-pill ${D.thumbConcept === 'brain_sleep' ? 'on' : ''}" data-act="setthumbconcept" data-concept="brain_sleep">🌙 Sleep EEG Wave</button>
            <button type="button" class="thumb-concept-pill ${D.thumbConcept === 'longevity_strength' ? 'on' : ''}" data-act="setthumbconcept" data-concept="longevity_strength">💪 80+ Strength</button>
            <button type="button" class="thumb-concept-pill ${D.thumbConcept === 'finance_wealth' ? 'on' : ''}" data-act="setthumbconcept" data-concept="finance_wealth">🚀 Profit Breakout</button>
          </div>

          <!-- Psychological Angle / Hook Archetypes -->
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
            <span style="font-size:11.5px;font-weight:700">Psychological Hook Angle</span>
            <span style="font-size:10.5px;color:var(--dim)">Cognitive Dissonance · Loss Aversion · Paradigm Shift</span>
          </div>
          <div class="hook-archetypes-row" style="margin-bottom:12px">
            <button type="button" class="hook-arch-pill ${D.thumbArch === 'curiosity' || !D.thumbArch ? 'on' : ''}" data-act="setthumbarch" data-arch="curiosity">🤯 Cognitive Dissonance</button>
            <button type="button" class="hook-arch-pill ${D.thumbArch === 'warning' ? 'on' : ''}" data-act="setthumbarch" data-arch="warning">⚠️ Loss Aversion (Red)</button>
            <button type="button" class="hook-arch-pill ${D.thumbArch === 'formula' ? 'on' : ''}" data-act="setthumbarch" data-arch="formula">⚡ Paradigm Shift</button>
            <button type="button" class="hook-arch-pill ${D.thumbArch === 'callout' ? 'on' : ''}" data-act="setthumbarch" data-arch="callout">🎯 Audience Question</button>
          </div>

          <!-- Accent Color Swatches -->
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
            <span style="font-size:11.5px;font-weight:700">Keyword Highlight Accent Color</span>
            <span id="thumb_color_label" style="font-size:11px;font-weight:800;color:#FFE600">Neon Yellow</span>
          </div>
          <div class="color-swatches-row" style="margin-bottom:12px">
            <button type="button" class="color-swatch-btn ${D.thumbColor === '#FFE600' || !D.thumbColor ? 'on' : ''}" data-act="setthumbcolor" data-color="#FFE600" data-name="Neon Yellow" style="background:#FFE600" title="Neon Yellow"></button>
            <button type="button" class="color-swatch-btn ${D.thumbColor === '#FF2A3A' || D.thumbColor === '#FF3B30' ? 'on' : ''}" data-act="setthumbcolor" data-color="#FF2A3A" data-name="Crimson Red" style="background:#FF2A3A" title="Crimson Red"></button>
            <button type="button" class="color-swatch-btn ${D.thumbColor === '#22C55E' ? 'on' : ''}" data-act="setthumbcolor" data-color="#22C55E" data-name="Electric Green" style="background:#22C55E" title="Electric Green"></button>
            <button type="button" class="color-swatch-btn ${D.thumbColor === '#00E5FF' ? 'on' : ''}" data-act="setthumbcolor" data-color="#00E5FF" data-name="Electric Cyan" style="background:#00E5FF" title="Electric Cyan"></button>
            <button type="button" class="color-swatch-btn ${D.thumbColor === '#FFFFFF' ? 'on' : ''}" data-act="setthumbcolor" data-color="#FFFFFF" data-name="Pure White" style="background:#FFFFFF" title="Pure White"></button>
          </div>

          <!-- Editable Headline & Text Fields -->
          <div class="two">
            <label class="f">Headline Line 1 (Subject / Context)<input id="ed_thumb_hl1" value="${esc(defaultHl1)}" maxlength="38" placeholder="e.g. YOUR LABS or IS YOUR DOCTOR"></label>
            <label class="f">Headline Line 2 (Power Punchline / Hook)<input id="ed_thumb_hl2" value="${esc(defaultHl2)}" maxlength="38" placeholder="e.g. ARE LYING. or WRONG TESTS?"></label>
          </div>
          <div class="two">
            <label class="f">Contradiction Banner (Lower Pill)<input id="ed_thumb_contra" value="${esc(D.thumbContra || '')}" maxlength="34" placeholder="e.g. NORMAL ≠ HEALTHY"></label>
            <label class="f">Urgency Action Badge (Top-Right)<input id="ed_thumb_urgency" value="${esc(D.thumbUrgency || '')}" maxlength="38" placeholder="e.g. WATCH BEFORE YOUR NEXT APPT"></label>
          </div>
          <div class="two">
            <label class="f">Category / Scientific Topic Badge<input id="ed_thumb_cat" value="${esc(defaultCat)}" maxlength="20" placeholder="Optional topic badge"></label>
            <label class="f">Supporting Line (Editorial mode only)<input id="ed_thumb_sub" value="" maxlength="40" placeholder="Optional extra context"></label>
          </div>

          <div style="margin-top:12px">
            <button type="button" class="btn primary" style="width:100%" data-act="regen_thumb" data-c="${c.id}">
              ${ic("bolt")}⚡ Render High-Res Viral Cover (1080x1920)
            </button>
          </div>
        </div>

        <!-- TAB 4: SOCIAL MEDIA POST COPY -->
        <div class="modal-tab-pane" id="pane_modaltab_social">
          <div class="row" style="justify-content:space-between;align-items:center;margin-bottom:12px">
            <div>
              <span style="font-size:12.5px;font-weight:800;color:var(--strong-text)">Multi-Platform Publishing Kit</span>
              <div style="font-size:11px;color:var(--soft-text)">TikTok · Instagram Reels · YouTube Shorts</div>
            </div>
            <button class="btn sm primary" data-act="gensocialkit">${ic("bolt")} Auto-Generate Social Kit</button>
          </div>

          <div id="social_kit_rendered_box" style="margin-bottom:12px"></div>

          <label class="f">Title<input id="ed_title" value="${esc(c.title || "")}"></label>
          <label class="f">Description<textarea id="ed_desc" rows="3">${esc(c.description || (c.social_kit?.youtube_shorts?.description) || "")}</textarea></label>
          <label class="f">Hashtags<input id="ed_tags" value="${esc((c.social_kit?.viral_hashtags || []).join(" "))}"></label>
        </div>

        <!-- Persistent Primary Action Footer -->
        <div class="modal-persistent-footer">
          <button class="btn primary reburn-clip-btn" data-act="remake">
            <span class="btn-shine"></span>
            ${ic("scissors")}
            <span>Save & Re-Burn Clip</span>
          </button>
          ${videoSrc ? `<a class="btn" id="ed_download_btn" href="${videoSrc}" download>${ic("down")}Download MP4</a>` : `<a class="btn" id="ed_download_btn" href="#" download style="display:none">${ic("down")}Download MP4</a>`}
          ${thumbSrc ? `<a class="btn" id="ed_thumb_btn" href="${thumbSrc}" download="${esc(c.filename ? c.filename.replace(/\.[^.]+$/, '.jpg') : 'thumbnail.jpg')}" title="Download TikTok Cover Thumbnail (1080x1920 JPG)">🖼️ Cover</a>` : ""}
          <a class="btn clip-zip-btn" href="/api/clips/${c.id}/download-zip" download title="Download Complete Clip Package (Folder with MP4, 3 Thumbnails, Clip Docs as ZIP)">📦 Clip ZIP</a>
        </div>
      </div>
    </div>`;

  dlg.showModal();
  routeDialog(dlg, `/app/videos/${jid}/clip/${encodeURIComponent(cid)}`);
}

/* ============================================================ Settings Views */
function drawSettings() {
  const box = $("#sform");
  if (!box) return;
  SETTINGS_DIRTY = false;
  const openKeys = new Set([...box.querySelectorAll("details[data-keep][open]")].map(d => d.dataset.keep));
  const tab = S.stab || "ai";
  const tabs = [
    ["ai", "AI", "bolt", "Online key or local models"],
    ["gdrive", "Google Drive", "cloud", "Send clips to your phone"],
    ["apps", "Publishing", "plug", "Where finished clips go"],
    ["speech", "Speech", "chat", "Transcription model"],
    ["storage", "Storage", "folder", "Where files are saved"]
  ];

  box.innerHTML = `
    <div class="set-layout">
      <nav class="set-nav" aria-label="Settings navigation">
        ${tabs.map(([k, l, i, h]) => `
          <a href="#" class="set-link ${k === tab ? "on" : ""}" data-act="settab" data-k="${k}">
            ${ic(i)}
            <span><b>${l}</b><small>${h}</small></span>
          </a>`).join("")}
      </nav>
      <div class="set-body" id="setbody">
        ${tab === "ai" ? aiSettingsHtml() : tab === "gdrive" ? gdriveSettingsHtml() : tab === "apps" ? appsSettingsHtml() : tab === "speech" ? speechSettingsHtml() : storageSettingsHtml()}
      </div>
    </div>`;
  box.querySelectorAll("details[data-keep]").forEach(d => { if (openKeys.has(d.dataset.keep)) d.open = true; });
  if (tab === "storage") refreshTempSize();
}

const fmtBytes = n => n >= 1073741824 ? `${(n / 1073741824).toFixed(2)} GB` : `${(n / 1048576).toFixed(1)} MB`;

async function refreshTempSize() {
  if (!$("#temp_size")) return;
  const set = (id, v) => { const el = $(id); if (el) el.textContent = v; };
  try {
    const u = await api("/api/storage/usage");
    set("#st_uploads", fmtBytes(u.uploads));
    set("#st_outputs", fmtBytes(u.outputs));
    set("#temp_size", fmtBytes(u.temp));
    set("#st_unused", `${fmtBytes(u.unused)} in ${u.unused_count} item${u.unused_count === 1 ? "" : "s"}`);
  } catch {
    ["#st_uploads", "#st_outputs", "#temp_size", "#st_unused"].forEach(id => set(id, "unknown"));
  }
}

const GEMINI_MODEL_LABELS = {
  "gemini-3.5-flash-lite": "Gemini 3.5 Flash-Lite — Fastest replies & lowest cost",
  "gemini-4-hydrogen": "Gemini 4 Hydrogen — Balanced general chat & coding",
  "gemini-4-carbon": "Gemini 4 Carbon — Deep reasoning & heavy analysis",
  "gemini-3.8-live": "Gemini 3.8 Live — Real-time voice & low-latency"
};

function modelOptions(list, current) {
  const names = [...new Set(list.filter(Boolean))];
  return names.map(m => `<option value="${esc(m)}" ${m === current ? "selected" : ""}>${esc(GEMINI_MODEL_LABELS[m] || m)}</option>`).join("")
    + `<option value="__custom__">Other model ID (type it)…</option>`;
}

function providerModel(pid) {
  const sel = $(`#cp_model_${pid}`);
  if (!sel) return "";
  return sel.value === "__custom__" ? ($(`#cp_custom_${pid}`)?.value || "").trim() : sel.value;
}

const AI_TASK_LABELS = { analysis: "Clip finding & research", review: "Clip review", quiz: "Quiz parsing", copywriting: "Titles, hooks & thumbnails", chat: "Chat" };

function taskPlanHtml(plan) {
  const rows = Object.entries(plan || {}).filter(([, m]) => m);
  if (!rows.length) return "";
  return `<div class="cp-chips"><span>Auto per feature:</span>${rows.map(([t, m]) => `<span class="chip" title="${esc(m)}">${esc(AI_TASK_LABELS[t] || t)}: ${esc(m)}</span>`).join("")}</div>`;
}

function aiSettingsHtml() {
  const ai = S.status.ai || {};
  const decision = ai.decision || {};
  const routingMode = ai.routing_mode || "auto";
  const cloudProviders = ai.cloud_providers || {};
  const gemini = cloudProviders.gemini || {
    provider_id: "gemini",
    display_name: "Google Gemini (Free Plan)",
    enabled: true,
    has_api_key: false,
    api_key_masked: "",
    model: "gemini-3.5-flash-lite",
    recommended_models: ["gemini-3.5-flash-lite", "gemini-4-hydrogen", "gemini-4-carbon", "gemini-3.8-live"],
    priority: 1,
    docs_url: "https://aistudio.google.com/apikey",
    health: { ok: false, error: "No API key configured." }
  };
  const onlineProviders = [{ ...gemini, recommended_models: Object.keys(GEMINI_MODEL_LABELS) }, ...Object.values(cloudProviders).filter(p => p.provider_id !== "gemini")]
    .sort((a, b) => Number(Boolean(b.health?.ok)) - Number(Boolean(a.health?.ok)) || Number(b.has_api_key) - Number(a.has_api_key));

  const assignments = ai.model_assignments || {
    primary: "qwen3.5:9b",
    reviewer: "qwen3.5:9b",
    fallback: "qwen3.5:9b",
    embedding: "nomic-embed-text:latest"
  };
  const models = Array.isArray(ai.models) ? ai.models : [];
  const modelSelect = (role, label) => {
    const assigned = assignments[role] || "";
    const choices = [...new Set([assigned, ...models].filter(Boolean))];
    return `<label class="f">${label}
      <select id="set_ai_${role}">
        ${choices.map(name => `<option value="${esc(name)}" ${name === assigned ? "selected" : ""}>${esc(name)}${models.includes(name) ? "" : " (not installed)"}</option>`).join("")}
      </select>
    </label>`;
  };

  const hardware = ai.hardware || {};
  const gpuText = hardware.gpu_name
    ? `${hardware.gpu_name} · ${hardware.gpu_vram_free_mb || "?"}/${hardware.gpu_vram_total_mb || "?"} MB VRAM free`
    : "No NVIDIA GPU detected";
  const ramText = hardware.ram_total_gb
    ? `${hardware.ram_available_gb} / ${hardware.ram_total_gb} GB RAM`
    : "RAM info unavailable";

  const isCloudActive = Boolean(decision.free_api_working);
  const isOllamaReady = Boolean(ai.ollama_ready || (ai.connected && !ai.missing_assignments?.primary));

  let activeTitle = "No AI Engine Connected";
  let activeSub = "Paste a free Gemini API key (Online) or start local Ollama (Offline).";
  let activeColor = "#ff6b6b";
  let activeBg = "rgba(255, 107, 107, 0.10)";
  let activeIcon = "⚠️";

  if (isCloudActive) {
    activeTitle = `Using ${decision.model || gemini.model}`;
    activeSub = `Online via ${cloudProviders[decision.provider]?.display_name || decision.provider || "Gemini"}. Used for research, clip picks, and chat.`;
    activeColor = "#00E5FF";
    activeBg = "rgba(0, 229, 255, 0.10)";
    activeIcon = "🌐";
  } else if (isOllamaReady) {
    activeTitle = `Using ${assignments.primary} (offline)`;
    activeSub = routingMode === "offline_only"
      ? "Running 100% locally on your PC (Offline Only mode)."
      : (decision.reason || "Online Free API is not active — automatically using your local Ollama models.");
    activeColor = "#C5F23A";
    activeBg = "rgba(132, 184, 18, 0.10)";
    activeIcon = "🖥️";
  }

  const providerState = p => {
    const h = p.health || {};
    if (!p.has_api_key) return ["idle", "Not set up"];
    if (!p.enabled) return ["idle", "Turned off"];
    if (h.ok) return ["ok", `Connected · ${Math.round(Number(h.latency_ms) || 0)} ms`];
    if (h.quota_exhausted) return ["warn", "Free quota used up"];
    if (h.auth_error) return ["bad", "Key rejected"];
    if (!h.error || /not yet verified/i.test(h.error)) return ["warn", "Saved · not checked yet"];
    return ["bad", "Not working"];
  };

  const renderProviderCard = p => {
    const pid = esc(p.provider_id);
    const recModels = Array.isArray(p.recommended_models) ? p.recommended_models : [];
    const health = p.health || {};
    const [state, stateText] = providerState(p);
    const hint = state === "ok"
      ? `Working with ${esc(p.model)}. Your key${p.api_key_masked ? ` (${esc(p.api_key_masked)})` : ""} is saved.`
      : state === "idle" && !p.has_api_key
        ? `1. Get a free key${p.docs_url ? ` <a href="${esc(p.docs_url)}" target="_blank" rel="noopener">here ↗</a>` : ""} · 2. Paste it below · 3. Click <b>Connect</b>.`
        : esc(health.error || "Click Connect to check this key.");

    return `
      <details class="cloud-provider-card cp-${state}" data-provider="${pid}" data-keep="cp_${pid}" ${p.has_api_key ? "open" : ""}>
        <summary class="cp-head">
          <span class="cp-dot" aria-hidden="true"></span>
          <b>${esc(p.display_name || pid)}</b>
          <span class="cp-state">${esc(stateText)}</span>
          <span class="cp-note">${esc(p.free_tier_notes || p.description || "")}</span>
        </summary>
        <div class="cp-body">
          <p class="cp-hint">${hint}</p>
          <div class="cp-grid">
            <label class="f">API key
              <span class="row cp-keyrow">
                <input id="cp_key_${pid}" type="password" autocomplete="off" value="" placeholder="${p.has_api_key ? `Saved ${esc(p.api_key_masked)} · paste to replace` : esc(p.key_placeholder || "Paste API key...")}">
                <button type="button" class="btn sm" data-act="togglekey" data-target="cp_key_${pid}">Show</button>
              </span>
            </label>
            <label class="f">Model
              <span class="row cp-keyrow">
                <select id="cp_model_${pid}" data-modelsel="${pid}">${modelOptions([p.model, ...recModels], p.model)}</select>
                <button type="button" class="btn sm" data-act="fetchprovidermodels" data-provider="${pid}" title="Load every model this key can use">Load models</button>
              </span>
              <input id="cp_custom_${pid}" class="cp-custom" placeholder="Type a model ID, e.g. qwen/qwen3-32b:free" autocomplete="off" spellcheck="false" hidden>
            </label>
          </div>
          ${taskPlanHtml(p.task_models)}
          ${recModels.length ? `<div class="cp-chips"><span>Quick pick:</span>${recModels.map(m => `<button type="button" class="chip${m === p.model ? " on" : ""}" data-act="pickmodel" data-provider="${pid}" data-model="${esc(m)}">${esc(m)}</button>`).join("")}</div>` : ""}
          <div class="cp-foot">
            <label class="cp-toggle"><input type="checkbox" id="cp_en_${pid}" ${p.enabled ? "checked" : ""}> Use this provider</label>
            <span class="row" style="gap:8px">
              ${p.has_api_key ? `<button type="button" class="btn sm danger" data-act="clearproviderkey" data-provider="${pid}">Remove key</button>` : ""}
              <button type="button" class="btn sm primary" data-act="testprovider" data-provider="${pid}">${p.has_api_key ? "Test &amp; save" : "Connect"}</button>
            </span>
          </div>
        </div>
      </details>`;
  };

  return `
    <section class="set-sec">
      <!-- Currently Active AI Banner -->
      <div class="active-ai-banner ${isCloudActive ? "cloud" : isOllamaReady ? "local" : "off"}">
        <div style="display:flex;align-items:center;gap:12px">
          <span class="ai-dot ${isCloudActive || isOllamaReady ? "on" : "off"}" aria-hidden="true"></span>
          <div>
            <div style="font-size:15px;font-weight:700;color:var(--text)">${esc(activeTitle)}</div>
            <div style="font-size:12.5px;color:var(--dim);margin-top:2px">${esc(activeSub)}</div>
          </div>
        </div>
        <button type="button" class="btn primary" data-act="saveai">Save &amp; test</button>
      </div>

      <!-- Online vs Offline Routing Rule -->
      <div class="ai-form" style="margin-bottom:20px">
        <label class="f">Which AI to use
          <select id="set_ai_routing">
            <option value="auto" ${routingMode === "auto" ? "selected" : ""}>Auto (recommended): online first, offline if it fails</option>
            <option value="cloud_only" ${routingMode === "cloud_only" ? "selected" : ""}>Online only</option>
            <option value="offline_only" ${routingMode === "offline_only" ? "selected" : ""}>Offline only (Ollama on this PC)</option>
          </select>
        </label>
        <label class="f">Online model choice
          <select id="set_ai_model_routing">
            <option value="per_task" ${ai.model_routing !== "single" ? "selected" : ""}>Best model per feature (recommended)</option>
            <option value="single" ${ai.model_routing === "single" ? "selected" : ""}>Use the selected model for everything</option>
          </select>
        </label>
        <label class="f">Gemini video analysis
          <select id="set_ai_video_analysis">
            <option value="on" ${ai.video_analysis !== false ? "selected" : ""}>On: Gemini watches and listens to find on-camera moments (uses more tokens)</option>
            <option value="off" ${ai.video_analysis === false ? "selected" : ""}>Off: pick clips from the transcript only</option>
          </select>
        </label>
      </div>

      <!-- SECTION 1: ONLINE MODELS -->
      <div class="ai-provider-section">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
          <h2 style="margin:0">Online AI</h2>
          <span class="pill set-tag">Fastest · best for research and chat</span>
        </div>
        <p class="help" style="margin:4px 0 8px">Add one or more free keys. In Auto mode the app tries each connected provider in order, then falls back to offline Ollama. Keys are saved on this PC.</p>
        <div class="cp-summary">
          ${onlineProviders.map(p => { const [st, txt] = providerState(p); return `<span class="cp-mini cp-${st}"><span class="cp-dot" aria-hidden="true"></span>${esc((p.display_name || p.provider_id).replace(/\s*\(.*\)$/, ""))} · ${esc(txt)}</span>`; }).join("")}
        </div>
        ${onlineProviders.map(p => renderProviderCard(p)).join("")}
      </div>

      <!-- SECTION 2: OFFLINE MODELS -->
      <div class="ai-offline-section">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:8px">
          <div>
            <h2 style="margin:0">Offline AI</h2>
            <p class="help" style="margin:4px 0 0">${isOllamaReady ? `Ollama is running · ${models.length} model${models.length === 1 ? "" : "s"} installed` : "Ollama is not running or the main model is missing. Used when online AI is unavailable."}</p>
          </div>
          <div class="row" style="gap:8px">
            <span class="pill set-tag">Private · works without internet</span>
            <button class="btn sm" type="button" data-act="findmodels">Scan models</button>
          </div>
        </div>

        <div class="ai-form" style="margin-top:10px">
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px">
            ${modelSelect("primary", "Main model")}
            <label class="f">Quality
              <select id="set_ai_mode">
                <option value="fast" ${ai.processing_mode === "fast" ? "selected" : ""}>Fast — primary model only</option>
                <option value="balanced" ${ai.processing_mode === "balanced" ? "selected" : ""}>Balanced — review candidates</option>
                <option value="maximum_quality" ${!ai.processing_mode || ai.processing_mode === "maximum_quality" ? "selected" : ""}>Maximum Quality — review + semantic check</option>
              </select>
            </label>
          </div>

          <details style="margin-top:10px">
            <summary style="cursor:pointer;font-size:12.5px;font-weight:600;color:var(--dim)">Advanced (reviewer, fallback, embeddings, host)</summary>
            <div style="margin-top:10px;display:grid;gap:10px">
              ${modelSelect("reviewer", "Candidate review model")}
              ${modelSelect("fallback", "Explicit fallback model")}
              ${modelSelect("embedding", "Semantic deduplication model")}
              <label class="f">Ollama Host Address
                <input id="set_ai_host" value="${esc(ai.base_url || "http://127.0.0.1:11434")}">
              </label>
              <div class="hint">Hardware: ${esc(gpuText)} · ${esc(ramText)}</div>
            </div>
          </details>

        </div>
      </div>
    </section>`;
}

function gdriveSettingsHtml() {
  const g = S.gdrive || { connected: false, folder_name: "ClipForge Clips" };
  if (g.connected) {
    return `
    <section class="set-sec">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:12px">
        <div>
          <h2>Google Drive Cloud Sync</h2>
          <p class="help">Sync your viral clips directly to Google Drive. Download instantly on your mobile phone to post to TikTok!</p>
        </div>
        <span class="pill ok" style="font-size:12px;padding:4px 10px"><span style="color:#00E5FF;font-weight:900">▲</span> Connected</span>
      </div>

      <div class="gdrive-status-card">
        <div style="display:flex;align-items:center;gap:14px;margin-bottom:16px">
          <div style="width:48px;height:48px;border-radius:50%;background:rgba(0,229,255,0.15);display:flex;align-items:center;justify-content:center;font-size:24px;color:#00E5FF;font-weight:900">▲</div>
          <div>
            <div style="font-size:15px;font-weight:700;color:var(--strong-text)">${esc(g.name || "Google Drive Account")}</div>
            <div style="font-size:12.5px;color:var(--soft-text)">${esc(g.email || "")}</div>
          </div>
        </div>

        <div style="background:#0D100E;border-radius:8px;padding:12px 16px;margin-bottom:16px;display:flex;justify-content:space-between;align-items:center">
          <div>
            <span style="font-size:11px;text-transform:uppercase;color:var(--soft-text);font-weight:700;letter-spacing:0.04em">Destination Folder:</span>
            <div style="font-size:14px;font-weight:600;color:#00E5FF;margin-top:2px">📁 ${esc(g.folder_name || "ClipForge Clips")}</div>
          </div>
          <a href="https://drive.google.com" target="_blank" rel="noopener" class="btn sm" style="background:rgba(132, 184, 18,0.15);color:var(--brand-text);border:1px solid rgba(132, 184, 18,0.3)">Open Google Drive ↗</a>
        </div>

        <div class="row" style="gap:10px">
          <button type="button" class="btn sm danger" data-act="disconnectgdrive">Disconnect Account</button>
        </div>
      </div>

      <div class="pad-explanation-box" style="margin-top:16px">
        <div style="font-size:12px;font-weight:700;color:var(--text);display:flex;align-items:center;gap:6px">
          <span>📱</span> Mobile TikTok Upload Workflow:
        </div>
        <div style="font-size:11.5px;color:var(--dim);line-height:1.55;margin-top:4px">
          1. In Hookline, click <b>▲ Upload to Google Drive</b> on any clip (or select multiple clips).<br>
          2. Open the <b>Google Drive</b> app on your phone.<br>
          3. Tap the video in your <b>ClipForge Clips</b> folder & select <b>"Save Video"</b> or <b>"Share to TikTok"</b>!
        </div>
      </div>
    </section>`;
  }

  return `
    <section class="set-sec">
      <h2>Connect Google Drive</h2>
      <p class="help">Connect Google Drive to upload clips with 1 click so you can download them directly on your phone and publish to TikTok!</p>

      <div class="gdrive-setup-card">
        <div style="display:flex;align-items:center;gap:12px;margin-bottom:16px">
          <span style="font-size:28px;color:#00E5FF">▲</span>
          <div>
            <div style="font-size:15px;font-weight:700;color:var(--strong-text)">Google Cloud OAuth Setup</div>
            <div style="font-size:12px;color:var(--soft-text)">Free personal Google Drive API access (takes ~2 minutes)</div>
          </div>
        </div>

        <div style="display:flex;flex-direction:column;gap:12px">
          <label class="f" style="color:var(--strong-text)">Destination Drive Folder Name
            <input id="gd_folder" value="${esc(g.folder_name || "ClipForge Clips")}" placeholder="ClipForge Clips" class="set-field">
          </label>

          <label class="f" style="color:var(--strong-text)">Google OAuth Client ID
            <input id="gd_client_id" placeholder="${g.has_credentials ? `Saved (${esc(g.client_id || "")}) — paste new ID to replace` : "e.g. 123456789-xxxx.apps.googleusercontent.com"}" value="" class="set-field">
          </label>

          <label class="f" style="color:var(--strong-text)">Google OAuth Client Secret
            <input id="gd_client_secret" type="password" placeholder="${g.has_credentials ? "Saved — leave blank to keep existing secret" : "e.g. GOCSPX-xxxx"}" class="set-field">
          </label>

          <div class="row" style="margin-top:8px;gap:10px">
            <button type="button" class="btn primary" data-act="connectgdrive" style="background:linear-gradient(135deg,#00E5FF,#00B0FF);color:#0B0D0C;font-weight:700">
              <span style="font-weight:900">▲</span> Connect with Google Drive
            </button>
          </div>
        </div>
      </div>

      <div class="pad-explanation-box">
        <div style="font-size:12px;font-weight:700;color:var(--text);display:flex;align-items:center;gap:6px">
          <span>💡</span> Quick 4-Step Setup Instructions (Fixes Error 403: access_denied):
        </div>
        <div style="font-size:11.5px;color:var(--dim);line-height:1.55;margin-top:6px">
          1. Open <a href="https://console.cloud.google.com/apis/credentials" target="_blank" rel="noopener" style="color:#00E5FF;text-decoration:underline">Google Cloud Console</a> & enable the <b>Google Drive API</b>.<br>
          2. Under <b>Google Auth Platform → Audience</b> (OAuth consent screen), scroll to <b>Test users</b> → click <b>+ Add users</b> → add your Gmail (e.g. <code>meetway.tech@gmail.com</code>) & Save. <i>(Required while app is in Testing mode, otherwise Google blocks login with 403 access_denied!)</i><br>
          3. Click <b>Clients / Credentials → Create OAuth client ID → Web application</b> and under <b>Authorized redirect URIs</b>, enter:<br>
             <code style="background:#0D100E;padding:3px 8px;border-radius:4px;color:#FFB800;display:inline-block;margin:4px 0">http://localhost:8000/api/gdrive/callback</code><br>
          4. Copy your <b>Client ID</b> and <b>Client Secret</b> into the boxes above and click Connect!
        </div>
      </div>
    </section>`;
}

function appsSettingsHtml() {
  return `
    <section class="set-sec">
      <h2>Connected Social Apps</h2>
      <p class="help">Direct publishing for TikTok, Instagram Reels, and YouTube Shorts.</p>
      <div class="apps">
        <div class="appcard">
          <span class="applogo" style="background:#FF0000">${ic("film")}</span>
          <div class="apptx"><b>YouTube Shorts</b><span>Post directly as YouTube Shorts.</span></div>
          <button class="btn sm primary">Connect</button>
        </div>
        <div class="appcard">
          <span class="applogo" style="background:linear-gradient(45deg,#F58529,#DD2A7B,#8134AF)">${ic("instagram")}</span>
          <div class="apptx"><b>Instagram Reels</b><span>Post clips straight to Reels.</span></div>
          <button class="btn sm primary">Connect</button>
        </div>
      </div>
    </section>`;
}

function speechSettingsHtml() {
  return `
    <section class="set-sec">
      <h2>Speech Transcription Models</h2>
      <p class="help">Offline GPU-accelerated faster-whisper model runs locally on your RTX 3050.</p>
      <div class="apps">
        <div class="appcard">
          <span class="applogo" style="background:#0F8A57">${ic("chat")}</span>
          <div class="apptx"><b>faster-whisper (Systran Base)</b><span>English & Multilingual · Status: Ready on GPU (CUDA)</span></div>
          <span class="pill ok">Active</span>
        </div>
      </div>
    </section>`;
}

function storageSettingsHtml() {
  return `
    <section class="set-sec">
      <h2>Storage & Cache</h2>
      <p class="help">Disk space used by each folder. Deleting a project from the library also deletes its clips and uploaded source video from disk.</p>
      <div class="ai-form">
        <label class="f">Uploaded source videos · <b id="st_uploads">…</b>
          <input value="storage/uploads" disabled>
        </label>
        <label class="f">Rendered clips & covers · <b id="st_outputs">…</b>
          <input value="storage/outputs" disabled>
        </label>
        <label class="f">Temporary cache · <b id="temp_size">…</b>
          <input value="storage/temp" disabled>
        </label>
      </div>
    </section>
    <section class="set-sec">
      <h2>Clear temporary files</h2>
      <p class="help">Removes leftover audio, subtitles, frames, drafts and zips from storage/temp. Your clips, uploads and the speech model are kept. Files used in the last hour are skipped.</p>
      <button type="button" class="btn sm danger" data-act="cleartemp">${ic("x")}Clear temp files</button>
    </section>
    <section class="set-sec">
      <h2>Delete unused files</h2>
      <p class="help">Removes uploads, clips, covers, sequence exports and quiz renders that no project in your library uses anymore, for example leftovers from deleted or failed projects. Everything shown in your library is kept. Files used in the last hour are skipped.</p>
      <p class="help">Unused: <b id="st_unused">…</b></p>
      <button type="button" class="btn sm danger" data-act="clearunused">${ic("x")}Delete unused files</button>
    </section>`;
}

/* ============================================================ Overview (Home) Dashboard */
function drawOverview() {
  const box = $("#ov");
  if (!box) return;
  const clipsTotal = S.jobs.reduce((a, j) => a + (j.clips || []).length, 0);
  const projectCount = S.jobs.filter(j => j.status !== "failed").length;
  const ai = S.status.ai || {};
  const isCloud = Boolean(ai.free_api_working);
  const aiOnline = isCloud || Boolean(ai.ready);
  const aiSource = isCloud ? "Online · Gemini" : (ai.ready ? "Offline · Ollama on this PC" : "Not connected");
  const processing = S.jobs.filter(j => j.status === "queued" || j.status === "running").length;
  const failed = S.jobs.filter(j => j.status === "failed").length;
  const recent = S.jobs
    .filter(j => j.status !== "failed")
    .sort((a, b) => Number(b.created_at || 0) - Number(a.created_at || 0))
    .slice(0, 6);
  const stat = (f, n, label, tone = "") => `<button type="button" class="home-stat ${tone}" data-act="jobfilter" data-f="${f}"><b>${n}</b>${label}</button>`;

  const open = localStorage.getItem("hl_recent_open") === "1";
  box.closest(".home-layout")?.classList.toggle("side-open", open);
  box.classList.toggle("collapsed", !open);
  const alert = aiOnline ? "" : `
    <button type="button" class="home-alert" data-act="go" data-v="settings" data-tab="ai">
      <span class="ai-dot" aria-hidden="true"></span>
      <span><b>${esc(aiSource === "Not connected" ? "No AI model connected" : aiSource)}</b>Add a Gemini key or start Ollama in Settings.</span>
    </button>`;
  const head = `
    <div class="home-side-head">
      <button type="button" class="home-side-toggle" data-act="togglerecent" aria-expanded="${open}" title="${open ? "Hide" : "Show"} recent projects">
        <span class="jchev">${ic("caret")}</span>
        <h2>Recent projects</h2>
      </button>
      ${S.jobs.length ? `<button type="button" class="btn sm ghost" data-act="go" data-v="library">View all</button>` : ""}
    </div>`;
  if (!open) { box.innerHTML = alert; return; }

  box.innerHTML = `${head}
    <div class="home-stats">
      ${stat("all", clipsTotal, "clips ready")}
      ${stat("completed", projectCount - processing, "projects")}
      ${processing ? stat("processing", processing, "processing", "busy") : ""}
      ${failed ? stat("failed", failed, "failed", "bad") : ""}
    </div>
    ${alert}
    ${recent.length ? `<div class="recent-list">${recent.map(j => {
      const n = (j.clips || []).length;
      const busy = j.status === "queued" || j.status === "running";
      return `
      <div class="recent-row">
        <span class="recent-thumb">${j.thumbnail_url ? `<img src="${j.thumbnail_url}" alt="">` : ic("film")}</span>
        <span class="recent-meta"><b title="${esc(jobTitle(j))}">${esc(jobTitle(j))}</b><span>${busy ? `Processing${j.progress ? ` · ${Math.round(j.progress <= 1 ? j.progress * 100 : j.progress)}%` : ""}` : `${n} clip${n === 1 ? "" : "s"}${j.duration ? ` · ${fmt(j.duration)}` : ""}`}</span></span>
        ${n && !busy ? `<button type="button" class="btn sm ghost" data-act="openeditor" data-j="${j.id}" aria-label="Edit ${esc(jobTitle(j))}">Edit</button>` : ""}
      </div>`;
    }).join("")}</div>` : `
    <div class="activity-empty">
      <b>No clips yet</b>
      <span>Your projects show up here.</span>
    </div>`}`;
}

/* ============================================================ Synchronization & Polling */
let SYNC_SIG = "";
async function tick(fromPoll = false) {
  try {
    const data = await api("/api/sync");
    const sig = JSON.stringify([data.jobs, S.view === "settings" ? data.ai : { ...data.ai, hardware: null }]);
    const unchanged = sig === SYNC_SIG && !S.offline;
    SYNC_SIG = sig;
    if (fromPoll && unchanged) return;
    if (data.jobs) S.jobs = data.jobs;
    if (data.ai) S.status.ai = data.ai;
    if (S.offline) {
      S.offline = false;
      toast("Connection to the server is back.", "ok", "Reconnected");
    }
    render();
  } catch (e) {
    if (!S.offline) {
      S.offline = true;
      toast(e.message, "bad", "Server unreachable");
    }
  }
}

function render() {
  drawShell();
  if (S.view === "library") drawJobs();
  if (S.view === "overview") drawOverview();
  if (S.view === "settings") drawSettingsIfSafe();
  if (S.view === "chat") drawChatIfSafe();
  drawSelBar();
}

let SETTINGS_SIG = "";
let SETTINGS_DIRTY = false;
document.addEventListener("input", e => {
  if (!e.target.closest?.("#sform")) return;
  SETTINGS_DIRTY = true;
  const pid = e.target.dataset.modelsel;
  if (!pid) return;
  const custom = $(`#cp_custom_${pid}`);
  if (custom) {
    custom.hidden = e.target.value !== "__custom__";
    if (!custom.hidden) custom.focus();
  }
  e.target.closest(".cp-body")?.querySelectorAll(".chip").forEach(c => c.classList.toggle("on", c.dataset.model === e.target.value));
});
function drawSettingsIfSafe() {
  const sig = JSON.stringify([S.stab, S.status.ai, S.gdrive]);
  const focused = document.activeElement;
  const typing = focused && $("#sform") && $("#sform").contains(focused);
  const busy = $("#sform button:disabled");
  if (sig === SETTINGS_SIG || typing || busy || SETTINGS_DIRTY) return;
  SETTINGS_SIG = sig;
  drawSettings();
}

let CHAT_SIG = "";
function drawChatIfSafe() {
  const sig = JSON.stringify([CHAT_STATE.messages.length, CHAT_STATE.busy, S.status.ai]);
  const focused = document.activeElement;
  const typing = focused && $("#chatview") && $("#chatview").contains(focused);
  if (sig === CHAT_SIG || typing) return;
  CHAT_SIG = sig;
  drawChat();
}

function loop() {
  const hasBusyJobs = (S.jobs || []).some(j => j.status === "queued" || j.status === "running");
  const pollInterval = document.hidden ? 10000 : (hasBusyJobs ? 1000 : 3000);
  setTimeout(async () => {
    await tick(true);
    loop();
  }, pollInterval);
}

/* ============================================================
   CapCut-Style Professional NLE Timeline Studio
   Replaces lines 1991–2626 in app.js
   ============================================================ */

const TL_STATE = {
  projectId: null,
  project: null,
  duration: 600,
  timelineDuration: 1,
  fps: 30,
  width: 1080,
  height: 1920,
  mode: "individual",
  saveStatus: "Saved",
  isDirty: false,
  tracks: [],
  clips: [],
  activeClipIdx: 0,
  selectedClipIds: [],
  activeTab: "cuts",
  zoom: 1.0,
  isPlaying: false,
  isLooping: false,
  showTikTokGuides: false,
  volume: 1.0,
  isMuted: false,
  outputPreviewUrl: null,
  outputPreviewRequestId: 0,
  previewResizeObserver: null,
  isCustomProject: false,
  defaultClipSettings: {
    subtitle_style: "clean",
    layout_mode: "speaker_focus",
    top_padding: 15,
    bottom_padding: 15,
    canvas_top_space: 450,
    caption_bottom_margin: 460,
    headline_top_margin: 180,
    show_headline_banner: true,
    canvas_bg: "solid_black",
    color_preset: "none",
    watermark: "",
    watermark_position: "top_right",
    inject_emojis: true
  },
  selectionStart: 0,
  selectionEnd: 10,
  selectionActive: false,
  playheadSourceTime: 0,
  studioSettings: {
    voice_clarifier: true,
    pitch_preset: "none",
    bgm_track: "none",
    bgm_volume: 0.12
  },
  dragTarget: null,
  suppressClickClipId: null,
  _animFrame: null,
  _undoStack: [],
  _redoStack: []
};

function fmtTimecode(sec) {
  const s = Math.max(0, Number(sec) || 0);
  const m = Math.floor(s / 60);
  const remSec = (s % 60).toFixed(1);
  const padSec = Number(remSec) < 10 ? "0" + remSec : remSec;
  return `${m}:${padSec}`;
}

function fmtPreciseTime(sec) {
  const totalMs = Math.max(0, Math.round((Number(sec) || 0) * 1000));
  const hours = Math.floor(totalMs / 3600000);
  const minutes = Math.floor((totalMs % 3600000) / 60000);
  const seconds = Math.floor((totalMs % 60000) / 1000);
  const millis = totalMs % 1000;
  const pad = (value, width = 2) => String(value).padStart(width, "0");
  return `${pad(hours)}:${pad(minutes)}:${pad(seconds)}.${pad(millis, 3)}`;
}

function parsePreciseTime(value) {
  const match = String(value || "").trim().match(/^(\d{1,3}):([0-5]\d):([0-5]\d)(?:\.(\d{1,3}))?$/);
  if (!match) return null;
  const millis = Number((match[4] || "").padEnd(3, "0"));
  return Number(match[1]) * 3600 + Number(match[2]) * 60 + Number(match[3]) + millis / 1000;
}

function ccSourceStart(clip) {
  return Math.max(0, Number(clip?.sourceInSec ?? clip?.sourceStartSec ?? clip?.start ?? 0) || 0);
}

function ccSourceEnd(clip) {
  return Math.max(ccSourceStart(clip), Number(clip?.sourceOutSec ?? clip?.sourceEndSec ?? clip?.end ?? 0) || 0);
}

function ccClipDuration(clip) {
  return Math.max(0, ccSourceEnd(clip) - ccSourceStart(clip));
}

function ccTimelineStart(clip) {
  return Math.max(0, Number(clip?.timelineStartSec ?? clip?.timelineStart ?? 0) || 0);
}

function ccSetSourceRange(clip, start, end) {
  clip.start = start;
  clip.end = end;
  clip.sourceInSec = start;
  clip.sourceOutSec = end;
  clip.timelineDurationSec = Math.max(0, end - start);
}

function ccStatusSummary() {
  const count = TL_STATE.clips.length;
  const total = TL_STATE.clips.reduce((sum, clip) => sum + ccClipDuration(clip), 0);
  return `${count} clip${count === 1 ? "" : "s"} · ${fmtTimecode(total)} of clips · ${fmtTimecode(TL_STATE.duration)} source`;
}

function ccReflowTimeline() {
  const activeClipId = TL_STATE.clips[TL_STATE.activeClipIdx]?.id;
  const selectedIds = new Set(TL_STATE.selectedClipIds || []);
  let timelineEnd = 0;
  TL_STATE.clips.forEach(clip => {
    const start = Math.min(TL_STATE.duration, ccSourceStart(clip));
    const end = Math.min(TL_STATE.duration, Math.max(start, ccSourceEnd(clip)));
    const timelineStart = Math.max(0, Number(clip.timelineStartSec ?? clip.timelineStart ?? 0) || 0);
    ccSetSourceRange(clip, start, end);
    clip.timelineStartSec = framesToSec(secToFrames(timelineStart));
  });
  TL_STATE.clips.sort((a, b) => ccTimelineStart(a) - ccTimelineStart(b));
  TL_STATE.activeClipIdx = activeClipId
    ? Math.max(0, TL_STATE.clips.findIndex(clip => clip.id === activeClipId))
    : Math.min(TL_STATE.activeClipIdx, Math.max(0, TL_STATE.clips.length - 1));
  TL_STATE.selectedClipIds = TL_STATE.clips
    .filter(clip => selectedIds.has(clip.id))
    .map(clip => clip.id);
  TL_STATE.clips.forEach(clip => {
    clip.timelineStartSec = framesToSec(secToFrames(ccSourceStart(clip)));
  });
  TL_STATE.timelineDuration = Math.max(
    TL_STATE.duration + ccTimelineTail(),
    ...TL_STATE.clips.map(clip => ccTimelineStart(clip) + ccClipDuration(clip))
  );
}

function ccCompactTimeline(clips) {
  let cursor = 0;
  return [...clips]
    .sort((a, b) => ccTimelineStart(a) - ccTimelineStart(b))
    .map(clip => {
      const copy = { ...clip };
      copy.timelineStartSec = framesToSec(secToFrames(cursor));
      cursor += ccClipDuration(copy);
      return copy;
    });
}

function ccSeekTimeline(time, updateSelection = true) {
  if (TL_STATE.outputPreviewUrl || document.getElementById("ccExactPreviewBtn")?.disabled) {
    ccClearOutputPreview();
  }
  const sourceTime = Math.max(0, Math.min(TL_STATE.duration, Number(time) || 0));
  TL_STATE.playheadSourceTime = sourceTime;
  const video = document.getElementById("ccVideo");
  if (video) video.currentTime = sourceTime;
  ccUpdatePreviewOverlays();
  ccRefreshTracks();
  if (updateSelection) ccRefreshInspector();
}

function ccSetSelectionAround(time) {
  const center = framesToSec(secToFrames(Math.max(0, Math.min(TL_STATE.duration, time))));
  const range = Math.min(10, TL_STATE.duration);
  let start = center - range / 2;
  let end = center + range / 2;
  if (start < 0) { end -= start; start = 0; }
  if (end > TL_STATE.duration) { start -= end - TL_STATE.duration; end = TL_STATE.duration; }
  TL_STATE.selectionStart = Math.max(0, framesToSec(secToFrames(start)));
  TL_STATE.selectionEnd = Math.max(TL_STATE.selectionStart + 3, framesToSec(secToFrames(end)));
  if (TL_STATE.selectionEnd > TL_STATE.duration) {
    TL_STATE.selectionEnd = TL_STATE.duration;
    TL_STATE.selectionStart = Math.max(0, TL_STATE.selectionEnd - range);
  }
  TL_STATE.selectionActive = true;
  ccSeekTimeline(center);
  ccRefreshTracks();
}

function ccMakeClipFromSelection() {
  if (!TL_STATE.selectionActive) {
    toast("Select a range on the source timeline first", "bad");
    return;
  }
  const start = framesToSec(secToFrames(TL_STATE.selectionStart));
  const end = framesToSec(secToFrames(TL_STATE.selectionEnd));
  if (end - start < 3) {
    toast("Clip duration must be at least 3 seconds", "bad");
    return;
  }
  ccSaveUndo();
  const clip = {
    ...TL_STATE.defaultClipSettings,
    id: ccCreateClipId(),
    title: `Clip ${TL_STATE.clips.length + 1}`,
    hook: "",
    virality_score: 85,
    audioVolume: 1
  };
  ccSetSourceRange(clip, start, end);
  clip.timelineStartSec = start;
  TL_STATE.clips.push(clip);
  TL_STATE.clips.sort((a, b) => ccSourceStart(a) - ccSourceStart(b));
  TL_STATE.activeClipIdx = TL_STATE.clips.findIndex(item => item.id === clip.id);
  TL_STATE.selectedClipIds = [clip.id];
  ccReflowTimeline();
  ccMarkDirty();
  toast(`Clip created · ${fmtTimecode(end - start)}`, "ok");
  ccRefreshTracks();
  ccRefreshInspector();
}

function ccCreateClipId() {
  return globalThis.crypto?.randomUUID
    ? `clip_${globalThis.crypto.randomUUID()}`
    : `clip_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
}

function ccCurrentTimelineTime() {
  const video = document.getElementById("ccVideo");
  return video ? Math.max(0, Math.min(TL_STATE.duration, video.currentTime || 0)) : TL_STATE.playheadSourceTime;
}

function fmtFrameTimecode(frames) {
  const frameCount = Math.max(0, Math.round(Number(frames) || 0));
  const nominalFps = Math.max(1, Math.round(TL_STATE.fps));
  const totalSeconds = Math.floor(frameCount / TL_STATE.fps);
  const frame = frameCount - Math.round(totalSeconds * TL_STATE.fps);
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  const pad = (value) => String(value).padStart(2, "0");
  return `${pad(hours)}:${pad(minutes)}:${pad(seconds)}:${pad(frame % nominalFps)}`;
}

function secToFrames(sec, fps = TL_STATE.fps) {
  return Math.max(0, Math.round((Number(sec) || 0) * fps));
}

function framesToSec(frames, fps = TL_STATE.fps) {
  return Math.max(0, Number(frames) || 0) / fps;
}

function buildEditorProject() {
  ccReflowTimeline();
  return {
    schemaVersion: 2,
    mode: TL_STATE.mode,
    projectId: TL_STATE.projectId,
    title: document.getElementById("ccProjectTitle")?.value || TL_STATE.project?.title || "Untitled Project",
    fps: TL_STATE.fps,
    width: TL_STATE.width,
    height: TL_STATE.height,
    durationFrames: secToFrames(TL_STATE.timelineDuration),
    sourceDurationSec: TL_STATE.duration,
    timelineDurationSec: TL_STATE.timelineDuration,
    tracks: TL_STATE.tracks,
    clips: TL_STATE.clips,
    settings: {
      aspectRatio: `${TL_STATE.width}:${TL_STATE.height}`,
      resolution: `${TL_STATE.width}x${TL_STATE.height}`,
      previewVolume: TL_STATE.volume,
      previewMuted: TL_STATE.isMuted,
      ...TL_STATE.defaultClipSettings,
      ...TL_STATE.studioSettings
    }
  };
}

function ccMarkDirty() {
  TL_STATE._changeSeq = (TL_STATE._changeSeq || 0) + 1;
  TL_STATE.isDirty = true;
  TL_STATE.saveStatus = "Unsaved changes";
  const status = document.getElementById("ccSaveStatus");
  if (status) status.textContent = TL_STATE.saveStatus;
  clearTimeout(TL_STATE._autosaveTimer);
  TL_STATE._autosaveTimer = setTimeout(ccSaveEditorProject, 1200);
}

async function ccFlushPendingSave() {
  clearTimeout(TL_STATE._autosaveTimer);
  TL_STATE._autosaveTimer = null;
  if (TL_STATE.projectId && (TL_STATE.isDirty || TL_STATE._savePromise)) {
    await ccSaveEditorProject();
  }
}

async function ccSaveEditorProject(manual = false, force = false) {
  if (!TL_STATE.projectId) return false;
  if (!TL_STATE.isDirty && !manual && !force) return true;
  if (TL_STATE._savePromise) {
    const previousSaveSucceeded = await TL_STATE._savePromise;
    if (previousSaveSucceeded && TL_STATE.isDirty) return ccSaveEditorProject(manual, true);
    return previousSaveSucceeded;
  }

  TL_STATE.saveStatus = "Saving...";
  const status = document.getElementById("ccSaveStatus");
  if (status) status.textContent = TL_STATE.saveStatus;
  const savedRevision = TL_STATE._changeSeq || 0;
  const savePromise = (async () => {
    try {
      const project = buildEditorProject();
      const res = await send(`/api/projects/${TL_STATE.projectId}/editor-state`, {
        editor_project: project,
        title: project.title
      });
      if (!res || res.status !== "success") throw new Error("Save failed");
      if ((TL_STATE._changeSeq || 0) === savedRevision) {
        TL_STATE.isDirty = false;
        TL_STATE.saveStatus = "Saved";
      } else {
        TL_STATE.saveStatus = "Saving latest changes...";
      }
      if (status) status.textContent = TL_STATE.saveStatus;
      return true;
    } catch (err) {
      TL_STATE.saveStatus = "Save failed";
      if (status) status.textContent = TL_STATE.saveStatus;
      toast(`Couldn't save your edits: ${err.message || err}`, "bad");
      return false;
    }
  })();
  TL_STATE._savePromise = savePromise;
  const saved = await savePromise;
  TL_STATE._savePromise = null;
  if (saved && TL_STATE.isDirty) return ccSaveEditorProject(manual, true);
  if (saved && manual) toast("Project saved", "ok");
  return saved;
}

function ccSaveUndo() {
  TL_STATE._undoStack.push(JSON.stringify({
    clips: TL_STATE.clips,
    tracks: TL_STATE.tracks,
    mode: TL_STATE.mode,
    activeClipId: TL_STATE.clips[TL_STATE.activeClipIdx]?.id
  }));
  if (TL_STATE._undoStack.length > 100) TL_STATE._undoStack.shift();
  TL_STATE._redoStack = [];
}

function ccSetZoom(zoom, anchorTime) {
  const viewport = document.getElementById("ccTracksViewport");
  const previousZoom = TL_STATE.zoom;
  TL_STATE.zoom = Math.max(0.001, Math.min(50, Number(zoom) || previousZoom));

  const slider = document.getElementById("ccZoomSlider");
  if (slider) slider.value = String(ccZoomToSlider(TL_STATE.zoom));
  const readout = document.getElementById("ccZoomReadout");
  if (readout) readout.textContent = `${TL_STATE.zoom.toFixed(2)}×`;
  ccRefreshTracks();

  if (viewport && Number.isFinite(anchorTime)) {
    const anchorX = anchorTime * 60 * previousZoom;
    const newAnchorX = anchorTime * 60 * TL_STATE.zoom;
    viewport.scrollLeft = Math.max(0, newAnchorX - (anchorX - viewport.scrollLeft));
  }
}

function ccZoomToSlider(zoom) {
  const min = 0.001;
  const max = 50;
  return Math.round(Math.log(Math.max(min, Math.min(max, zoom)) / min) / Math.log(max / min) * 1000);
}

function ccSliderToZoom(value) {
  const min = 0.001;
  const max = 50;
  return min * Math.pow(max / min, Math.max(0, Math.min(1000, Number(value))) / 1000);
}

function ccZoomToFit() {
  const viewport = document.getElementById("ccTracksViewport");
  if (!viewport) return;
  const availableWidth = Math.max(160, viewport.clientWidth - 48);
  ccSetZoom(availableWidth / Math.max(1, TL_STATE.timelineDuration) / 60);
  viewport.scrollLeft = 0;
}

function ccTimelineTail() {
  return Math.min(180, Math.max(10, TL_STATE.duration * 0.05));
}

function ccZoomToClips() {
  const viewport = document.getElementById("ccTracksViewport");
  if (!viewport || !TL_STATE.clips.length) return ccZoomToFit();
  const start = Math.min(...TL_STATE.clips.map(ccTimelineStart));
  const end = Math.max(...TL_STATE.clips.map(clip => ccTimelineStart(clip) + ccClipDuration(clip)));
  const pad = Math.max(5, (end - start) * 0.15);
  const from = Math.max(0, start - pad);
  ccSetZoom(Math.max(160, viewport.clientWidth - 48) / Math.max(1, end + pad - from) / 60);
  viewport.scrollLeft = from * 60 * TL_STATE.zoom;
}

function ccZoomToSelection() {
  const viewport = document.getElementById("ccTracksViewport");
  const clip = TL_STATE.clips[TL_STATE.activeClipIdx];
  if (!viewport || !clip) return;
  const availableWidth = Math.max(160, viewport.clientWidth - 48);
  const selectedDuration = Math.max(1 / TL_STATE.fps, ccClipDuration(clip));
  ccSetZoom(availableWidth / selectedDuration / 60, ccTimelineStart(clip));
}

function ccFormatPreviewHeadline(text, maxChars = 36) {
  const clean = String(text || "").replace(/[\[\]]/g, "").replace(/\s+/g, " ").trim();
  if (!clean) return [];
  if (clean.length <= maxChars) return [clean];

  const wrapWords = (str, limit) => {
    const lines = [];
    let line = "";
    for (const word of String(str || "").split(/\s+/)) {
      if (line && line.length + word.length + 1 > limit) {
        lines.push(line);
        line = word;
      } else {
        line += `${line ? " " : ""}${word}`;
      }
    }
    if (line) lines.push(line);
    return lines;
  };

  for (const separator of [": ", " — ", " - ", "? ", "! "]) {
    const splitAt = clean.indexOf(separator);
    if (splitAt < 0) continue;
    const first = clean.slice(0, splitAt).trim();
    const rest = clean.slice(splitAt + separator.length).trim();
    if (!first || !rest || first.split(/\s+/).length < 2) continue;
    const sepChar = separator.trim();
    const lead = [":", "?", "!"].includes(sepChar) ? `${first}${sepChar}` : `${first} ${sepChar}`;
    return [...wrapWords(lead, maxChars), ...wrapWords(rest, maxChars)];
  }

  return wrapWords(clean, maxChars);
}

function ccPreviewRenderGeometry(clip) {
  const defaults = TL_STATE.defaultClipSettings;
  const topPadding = Math.max(0, Math.min(45, Number(clip.top_padding ?? defaults.top_padding) || 0));
  const bottomPadding = Math.max(0, Math.min(45, Number(clip.bottom_padding ?? defaults.bottom_padding) || 0));
  let topRatio = topPadding / 100;
  let bottomRatio = bottomPadding / 100;
  if (topRatio + bottomRatio > 0.8) {
    const scale = 0.8 / (topRatio + bottomRatio);
    topRatio *= scale;
    bottomRatio *= scale;
  }

  const topPadPx = Math.round(1920 * topRatio);
  const bottomPadPx = Math.round(1920 * bottomRatio);
  const availableHeight = Math.max(100, 1920 - topPadPx - bottomPadPx);
  const hasPadding = topPadPx > 0 || bottomPadPx > 0;
  const layout = clip.layout_mode || defaults.layout_mode || "speaker_focus";
  const headline = String(clip.top_caption || clip.hook || clip.title || "").trim();
  const headlineLines = ccFormatPreviewHeadline(headline, 36);
  const lineCount = Math.max(1, headlineLines.length);
  const headlineFontSize = lineCount >= 6 ? 36 : lineCount === 5 ? 40 : lineCount === 4 ? 43 : lineCount === 3 ? 46 : lineCount === 2 ? 50 : 54;
  const estimatedHeadlineHeight = lineCount * Math.round(headlineFontSize * 1.05) + 44;
  const fitVideoHeight = Math.min(608, availableHeight);
  let captionMargin = 0;
  let headlineMargin = 104;

  if (["fit_canvas", "fit_center", "fit_hook", "fit_video"].includes(layout)) {
    const topSpace = hasPadding
      ? topPadPx
      : Math.max(80, Math.min(950, Number(clip.canvas_top_space ?? defaults.canvas_top_space) || 450));
    const bottomSpace = Math.max(160, 1920 - (topSpace + fitVideoHeight));
    captionMargin = Math.max(120, Math.floor(bottomSpace / 2));
    if (bottomPadPx > 0) {
      const videoBottom = topPadPx + (availableHeight + fitVideoHeight) / 2;
      captionMargin = Math.max(0, Math.round(1920 - videoBottom));
    }
    if (estimatedHeadlineHeight <= Math.max(0, topSpace - 60)) {
      headlineMargin = Math.max(35, Math.floor((topSpace - estimatedHeadlineHeight) / 2)) + (topPadPx > 0 ? 20 : 0);
    } else {
      headlineMargin = 104;
    }
  } else if (layout === "split_screen") {
    captionMargin = bottomPadPx > 0
      ? bottomPadPx
      : Math.max(240, bottomPadPx + Math.floor(availableHeight / 2) - 70);
    if (topPadPx > 0 && estimatedHeadlineHeight <= Math.max(0, topPadPx - 60)) {
      headlineMargin = Math.max(35, Math.floor((topPadPx - estimatedHeadlineHeight) / 2)) + 20;
    } else {
      headlineMargin = topPadPx > 0 ? 104 : 124;
    }
  } else {
    const styleMargin = clip.subtitle_style === "clean" ? 330 : 340;
    captionMargin = bottomPadPx > 0 ? bottomPadPx : styleMargin;
    if (topPadPx >= 180 && estimatedHeadlineHeight <= Math.max(0, topPadPx - 60)) {
      headlineMargin = Math.max(35, Math.floor((topPadPx - estimatedHeadlineHeight) / 2)) + 20;
    } else {
      headlineMargin = topPadPx > 0 ? 104 : 124;
    }
  }

  if (bottomPadPx > 0) captionMargin += 10;
  captionMargin += 120;

  const captionOverride = clip.caption_bottom_margin ?? defaults.caption_bottom_margin;
  if (captionOverride != null && Number.isFinite(Number(captionOverride))) {
    captionMargin = Math.max(0, Math.min(1000, Math.trunc(Number(captionOverride))), bottomPadPx + 10);
  }
  const headlineOverride = clip.headline_top_margin ?? defaults.headline_top_margin;
  if (headlineOverride != null && Number.isFinite(Number(headlineOverride))) {
    headlineMargin = Math.max(0, Math.min(800, Math.trunc(Number(headlineOverride))));
  }

  return {
    layout,
    topPadPx,
    bottomPadPx,
    captionMargin,
    headlineMargin,
    headlineLines,
    headlineFontSize,
    showHeadline: clip.show_headline_banner !== false && defaults.show_headline_banner !== false
  };
}

function ccCurrentCaptionWords(clip, currentTime) {
  const words = Array.isArray(clip.words) ? clip.words : [];
  const batches = [];
  let batch = [];
  words.forEach(word => {
    batch.push(word);
    const text = String(word.word || "");
    if (batch.length >= 3 || (/[.?!,]/.test(text) && batch.length >= 2)) {
      batches.push(batch);
      batch = [];
    }
  });
  if (batch.length) batches.push(batch);
  const activeBatch = batches.find(group =>
    Number(group[0].start) <= currentTime && Number(group[group.length - 1].end) >= currentTime
  );
  if (activeBatch) {
    const activeIndex = activeBatch.findIndex(word =>
      Number(word.start) <= currentTime && Number(word.end) >= currentTime
    );
    return { words: activeBatch.map(word => String(word.word || "")), activeIndex };
  }

  const segment = (TL_STATE.project?.transcript_segments || []).find(item =>
    Number(item.start) <= currentTime && Number(item.end) >= currentTime
  );
  return {
    words: String(segment?.text || clip.full_transcript || "CAPTION PREVIEW").split(/\s+/).filter(Boolean),
    activeIndex: -1
  };
}

function ccClearOutputPreview() {
  TL_STATE.outputPreviewRequestId += 1;
  if (TL_STATE.outputPreviewUrl) URL.revokeObjectURL(TL_STATE.outputPreviewUrl);
  TL_STATE.outputPreviewUrl = null;
  const image = document.getElementById("ccExactPreview");
  if (image) {
    image.hidden = true;
    image.removeAttribute("src");
  }
  const button = document.getElementById("ccExactPreviewBtn");
  if (button) {
    button.disabled = false;
    button.textContent = "Render exact frame";
    button.setAttribute("aria-pressed", "false");
  }
}

async function ccRenderOutputPreview() {
  const button = document.getElementById("ccExactPreviewBtn");
  const image = document.getElementById("ccExactPreview");
  const video = document.getElementById("ccVideo");
  if (!button || !image || !video) return;
  if (TL_STATE.outputPreviewUrl) {
    ccClearOutputPreview();
    return;
  }

  const clip = TL_STATE.clips[TL_STATE.activeClipIdx];
  if (!clip || !TL_STATE.projectId) {
    toast("Select a clip before rendering the output preview.", "bad");
    return;
  }

  video.pause();
  const frameTime = Number(video.currentTime || ccSourceStart(clip));
  const requestId = ++TL_STATE.outputPreviewRequestId;
  const defaults = TL_STATE.defaultClipSettings;
  const params = new URLSearchParams({
    source: String(TL_STATE.projectId),
    time_sec: String(frameTime),
    layout: clip.layout_mode || defaults.layout_mode || "speaker_focus",
    top_padding: String(clip.top_padding ?? defaults.top_padding),
    bottom_padding: String(clip.bottom_padding ?? defaults.bottom_padding),
    canvas_bg: clip.canvas_bg || defaults.canvas_bg || "solid_black",
    banner_text: clip.top_caption || clip.hook || clip.title || "",
    show_banner: String(clip.show_headline_banner !== false && defaults.show_headline_banner !== false),
    subtitle_style: clip.subtitle_style || defaults.subtitle_style || "hormozi",
    top_caption_style: clip.top_caption_style || defaults.top_caption_style || "editorial_glass",
    caption_text: ccCurrentCaptionWords(clip, frameTime).words.join(" "),
    show_caption: "true",
    caption_bottom_margin: String(clip.caption_bottom_margin ?? defaults.caption_bottom_margin),
    headline_top_margin: String(clip.headline_top_margin ?? defaults.headline_top_margin)
  });

  button.disabled = true;
  button.textContent = "Rendering…";
  try {
    const response = await fetch(`/api/preview/layout_frame?${params.toString()}`);
    if (!response.ok) {
      let message = `Request failed (${response.status})`;
      try {
        const body = await response.json();
        message = body.detail || message;
      } catch {}
      throw new Error(message);
    }

    const objectUrl = URL.createObjectURL(await response.blob());
    if (requestId !== TL_STATE.outputPreviewRequestId) {
      URL.revokeObjectURL(objectUrl);
      return;
    }
    TL_STATE.outputPreviewUrl = objectUrl;
    image.src = objectUrl;
    image.hidden = false;
    button.textContent = "Live video";
    button.setAttribute("aria-pressed", "true");
  } catch (error) {
    if (requestId === TL_STATE.outputPreviewRequestId) {
      toast(`Exact output preview failed: ${error.message}`, "bad");
    }
  } finally {
    if (requestId === TL_STATE.outputPreviewRequestId) {
      button.disabled = false;
      if (!TL_STATE.outputPreviewUrl) button.textContent = "Render exact frame";
    }
  }
}

function ccUpdatePreviewOverlays() {
  const clip = TL_STATE.clips[TL_STATE.activeClipIdx];
  const video = document.getElementById("ccVideo");
  const banner = document.getElementById("ccBannerOverlay");
  const subtitle = document.getElementById("ccSubtitleOverlay");
  const feedCaption = document.getElementById("ccFeedCaption");
  if (!video || !banner || !subtitle) return;
  const frame = video.closest(".cc-preview-phone-frame");
  if (!clip) {
    banner.style.display = "none";
    subtitle.innerHTML = "";
    if (feedCaption) feedCaption.textContent = "";
    video.style.top = "0";
    video.style.bottom = "0";
    video.style.height = "100%";
    video.style.objectFit = "contain";
    return;
  }

  const geometry = ccPreviewRenderGeometry(clip);
  const availableHeight = Math.max(100, 1920 - geometry.topPadPx - geometry.bottomPadPx);
  video.style.top = `${geometry.topPadPx / 1920 * 100}%`;
  video.style.bottom = `${geometry.bottomPadPx / 1920 * 100}%`;
  video.style.height = `${availableHeight / 1920 * 100}%`;
  video.style.objectFit = ["fit_canvas", "fit_center", "fit_hook", "fit_video", "blur"].includes(geometry.layout)
    ? "contain"
    : "cover";
  video.style.objectPosition = "center";
  if (frame) frame.style.background = clip.canvas_bg === "heavy_blur" ? "#0B0D0C" : "#07080a";

  const showHeadline = geometry.showHeadline && geometry.headlineLines.length > 0;
  const tcStyle = clip.top_caption_style || TL_STATE.defaultClipSettings.top_caption_style || "editorial_glass";
  banner.className = `cc-overlay-banner cc-render-headline tc-${tcStyle}`;
  banner.style.display = showHeadline ? "" : "none";
  banner.style.top = `${geometry.headlineMargin / 1920 * 100}%`;
  if (frame) banner.style.fontSize = `${geometry.headlineFontSize * frame.clientHeight / 1920}px`;
  let hookSplitIdx = 1;
  for (let i = 0; i < Math.min(2, geometry.headlineLines.length - 1); i += 1) {
    if (/[:?!—\-]$/.test(geometry.headlineLines[i].trim())) {
      hookSplitIdx = i + 1;
      break;
    }
  }
  banner.innerHTML = geometry.headlineLines.map((line, index) => {
    const accent = geometry.headlineLines.length === 1 || index < hookSplitIdx;
    return `<span class="${accent ? "cc-headline-accent" : "cc-headline-base"}">${esc(line)}</span>`;
  }).join("");
  if (feedCaption) feedCaption.textContent = clip.title || TL_STATE.project?.title || "Your video caption";

  const currentTime = video.currentTime || ccSourceStart(clip);
  const caption = ccCurrentCaptionWords(clip, currentTime);
  const formattedWords = caption.words.map(word => {
    if (clip.word_case === "upper") return word.toUpperCase();
    if (clip.word_case === "lower") return word.toLowerCase();
    if (clip.word_case === "title") return word.replace(/\b\w/g, char => char.toUpperCase());
    return word;
  });
  const style = clip.subtitle_style || TL_STATE.defaultClipSettings.subtitle_style || "hormozi";
  if (style !== "clean") {
    for (let index = 0; index < formattedWords.length; index += 1) {
      formattedWords[index] = formattedWords[index].toUpperCase();
    }
  }
  subtitle.style.bottom = `${geometry.captionMargin / 1920 * 100}%`;
  const badge = document.createElement("span");
  badge.className = `cc-sub-badge ${esc(style)}`;
  const styleOption = CAPTION_STYLE_OPTIONS.find(option => option.id === normalizeCaptionStyleId(style));
  badge.innerHTML = formattedWords.map((word, index) => {
    const highlighted = caption.activeIndex === index;
    const color = highlighted ? styleOption?.accentColor || "#FFE600" : "#FFFFFF";
    return `<span style="color:${color}">${esc(word)}</span>`;
  }).join(" ");
  if (frame) {
    badge.style.fontSize = `${(styleOption?.fontSize || 76) * frame.clientHeight / 1920}px`;
  }
  subtitle.replaceChildren(badge);
}

function ccSyncPreviewToClip(resetToStart = false) {
  const clip = TL_STATE.clips[TL_STATE.activeClipIdx];
  const video = document.getElementById("ccVideo");
  if (!clip || !video) return;
  const lastValidFrame = Math.max(clip.start, clip.end - 1 / TL_STATE.fps);
  video.currentTime = resetToStart
    ? clip.start
    : Math.max(clip.start, Math.min(lastValidFrame, video.currentTime || clip.start));
  ccUpdatePreviewOverlays();
}

async function openTimelineEditor(projectId) {
  try {
    toast("Loading CapCut Studio...", "loading", "Timeline Studio");
    await ccFlushPendingSave();
    const proj = await api(`/api/projects/${projectId}`);
    if (!proj) { toast("Project could not be loaded", "bad"); return; }

    TL_STATE.clips = [];
    TL_STATE.selectedClipIds = [];
    TL_STATE.activeClipIdx = 0;
    TL_STATE.dragTarget = null;
    TL_STATE.isDirty = false;
    TL_STATE.saveStatus = "Saved";
    TL_STATE.projectId = projectId;
    TL_STATE.project = proj;
    TL_STATE.isCustomProject = !Array.isArray(proj.clips) || proj.clips.length === 0;
    TL_STATE.duration = Math.max(1.0, Number(proj.duration || 600));
    const saved = proj.editor_project;
    TL_STATE.defaultClipSettings = {
      subtitle_style: saved?.settings?.subtitle_style || "clean",
      layout_mode: saved?.settings?.layout_mode || "speaker_focus",
      top_padding: Number(saved?.settings?.top_padding ?? 15),
      bottom_padding: Number(saved?.settings?.bottom_padding ?? 15),
      canvas_top_space: Number(saved?.settings?.canvas_top_space ?? 450),
      caption_bottom_margin: Number(saved?.settings?.caption_bottom_margin ?? 460),
      headline_top_margin: Number(saved?.settings?.headline_top_margin ?? 180),
      show_headline_banner: saved?.settings?.show_headline_banner !== false,
      canvas_bg: saved?.settings?.canvas_bg || "solid_black",
      color_preset: saved?.settings?.color_preset || "none",
      watermark: saved?.settings?.watermark || "",
      watermark_position: saved?.settings?.watermark_position || "top_right",
      inject_emojis: saved?.settings?.inject_emojis !== false
    };
    TL_STATE.studioSettings = {
      voice_clarifier: saved?.settings?.voice_clarifier !== false,
      pitch_preset: saved?.settings?.pitch_preset || "none",
      bgm_track: saved?.settings?.bgm_track || "none",
      bgm_volume: Number(saved?.settings?.bgm_volume ?? 0.12)
    };
    TL_STATE.mode = saved?.mode === "sequence" ? "sequence" : "individual";
    TL_STATE.volume = Math.max(0, Math.min(1, Number(saved?.settings?.previewVolume ?? 1)));
    TL_STATE.isMuted = saved?.settings?.previewMuted === true;
    TL_STATE.fps = Number(saved?.fps || 30);
    TL_STATE.width = Number(saved?.width || 1080);
    TL_STATE.height = Number(saved?.height || 1920);
    TL_STATE.activeTab = "cuts";
    TL_STATE.zoom = 1.0;
    TL_STATE.isPlaying = false;
    TL_STATE.isLooping = false;
    TL_STATE.showTikTokGuides = false;
    TL_STATE.selectionActive = false;
    TL_STATE.selectionStart = 0;
    TL_STATE.selectionEnd = Math.min(10, TL_STATE.duration);
    TL_STATE.playheadSourceTime = 0;
    TL_STATE._undoStack = [];
    TL_STATE._redoStack = [];

    if (saved?.tracks) {
      TL_STATE.tracks = saved.tracks.map((track, i) => ({
        ...track,
        id: track.id || `track-${i + 1}`,
        visible: track.visible !== false,
        muted: track.muted === true,
        locked: track.locked === true
      }));
      const savedClips = saved.clips || [];
      let timelineCursor = 0;
      TL_STATE.clips = savedClips.length ? savedClips.map((c, i) => {
        const sourceStart = Math.max(0, Number(c.sourceInSec ?? c.sourceStartSec ?? c.start ?? 0));
        const sourceEnd = Math.min(
          TL_STATE.duration,
          Number(c.sourceOutSec ?? c.sourceEndSec ?? c.end ?? sourceStart + (c.durationSec || 30))
        );
        const duration = Math.max(0, sourceEnd - sourceStart);
        const timelineStart = Number(c.timelineStartSec ?? c.timelineStart ?? timelineCursor);
        timelineCursor = timelineStart + duration;
        const clip = {
          ...c,
          id: c.id || `clip_${i + 1}`,
          title: c.title || c.topic || c.name || `Clip ${i + 1}`,
          hook: c.hook || c.title || ""
        };
        ccSetSourceRange(clip, sourceStart, sourceEnd);
        clip.timelineStartSec = timelineStart;
        return clip;
      }) : [];
    } else {
      TL_STATE.tracks = [
        { id: "video-main", type: "video", name: "Main Video", order: 0, visible: true, muted: false, locked: false, clips: [] },
        { id: "captions", type: "caption", name: "Captions", order: 1, visible: true, muted: false, locked: false, clips: [] },
        { id: "hooks", type: "text", name: "Hooks", order: 2, visible: true, muted: false, locked: false, clips: [] },
        { id: "audio", type: "audio", name: "Voice", order: 3, visible: true, muted: false, locked: false, clips: [] }
      ];
    }

    if (!TL_STATE.clips.length && proj.clips && proj.clips.length > 0) {
      let timelineCursor = 0;
      TL_STATE.clips = proj.clips.map((c, i) => {
        const sourceStart = Math.max(0, Number(c.start ?? c.start_sec ?? 0));
        const sourceEnd = Math.min(
          TL_STATE.duration,
          Number(c.end ?? c.end_sec ?? sourceStart + 45)
        );
        const duration = Math.max(0, sourceEnd - sourceStart);
        const clip = {
          id: c.id || `clip_${i + 1}`,
          title: c.title || c.topic || `Clip ${i + 1}`,
          hook: c.hook || c.title || "",
          subtitle_style: c.subtitle_style || TL_STATE.defaultClipSettings.subtitle_style,
          layout_mode: c.layout_mode || TL_STATE.defaultClipSettings.layout_mode,
          top_padding: Number(c.top_padding ?? TL_STATE.defaultClipSettings.top_padding),
          bottom_padding: Number(c.bottom_padding ?? TL_STATE.defaultClipSettings.bottom_padding),
          canvas_top_space: Number(c.canvas_top_space ?? TL_STATE.defaultClipSettings.canvas_top_space),
          word_case: c.word_case || "upper",
          inject_emojis: c.inject_emojis !== false,
          words: Array.isArray(c.words) ? c.words : [],
          full_transcript: c.full_transcript || "",
          virality_score: Number(c.virality_score || 92),
          audioVolume: Number(c.audioVolume ?? 1)
        };
        ccSetSourceRange(clip, sourceStart, sourceEnd);
        clip.timelineStartSec = timelineCursor;
        timelineCursor += duration;
        return clip;
      });
    }

    TL_STATE.clips.sort((a, b) => ccTimelineStart(a) - ccTimelineStart(b));
    ccReflowTimeline();
    TL_STATE.activeClipIdx = 0;
    TL_STATE.selectedClipIds = [];
    renderCapCutStudio();

    const dlg = $("#timelinedlg");
    if (dlg) { dlg.showModal(); routeDialog(dlg, `/app/videos/${projectId}/timeline`); }
    requestAnimationFrame(ccZoomToClips);
  } catch (err) {
    console.error("Timeline Editor Error:", err);
    toast("Error loading timeline editor: " + (err.message || err), "bad");
  }
}

/* ---- Sub-inspector panels ---- */
function renderSubInspector(tab) {
  const clip = TL_STATE.clips[TL_STATE.activeClipIdx];
  if (!clip) {
    return `<div class="cc-insp-empty">
      <strong>No clip selected</strong>
      <span>Select a source range on the timeline and choose Make clip.</span>
    </div>`;
  }

  if (tab === "cuts") {
    const dur = ccClipDuration(clip);
    return `
    <div class="cc-insp-section cc-property-heading">
      <div class="cc-insp-label">Clip ${TL_STATE.activeClipIdx + 1} of ${TL_STATE.clips.length}</div>
      <input class="cc-insp-title-input" data-field="title" value="${esc(clip.title)}" placeholder="Clip name" aria-label="Clip name" />
    </div>
    <div class="cc-insp-section cc-timing-fields">
      <div class="cc-insp-label">Source range <span>hh:mm:ss.ms</span></div>
      <label>In
        <input class="cc-time-input" data-time-field="sourceStart" value="${fmtPreciseTime(ccSourceStart(clip))}" inputmode="numeric" aria-label="Source in time">
      </label>
      <label>Out
        <input class="cc-time-input" data-time-field="sourceEnd" value="${fmtPreciseTime(ccSourceEnd(clip))}" inputmode="numeric" aria-label="Source out time">
      </label>
      <label>Duration
        <input class="cc-time-input" data-time-field="duration" type="number" min="3" max="${Math.max(3, TL_STATE.duration - ccSourceStart(clip))}" step="${(1 / TL_STATE.fps).toFixed(4)}" value="${dur.toFixed(3)}" aria-label="Clip duration in seconds">
      </label>
      <label>Position
        <input class="cc-time-input" data-time-field="timelineStart" value="${fmtPreciseTime(ccTimelineStart(clip))}" readonly tabindex="-1" title="Clips sit at their place in the original video" aria-label="Timeline position">
      </label>
    </div>
    ${TL_STATE.selectedClipIds.includes(clip.id)
      ? '<div class="cc-insp-section cc-clip-actions"><button class="cc-insp-del-btn" data-act="cc_del_clip">Delete</button></div>'
      : ""}
    ${Number.isFinite(Number(clip.virality_score)) ? `<div class="cc-insp-section cc-clip-meta"><span class="cc-viral-badge">${Number(clip.virality_score)}% virality</span></div>` : ""}`;
  }

  if (tab === "captions") {
    const hook = clip.hook || "";
    const ss = normalizeCaptionStyleId(clip.subtitle_style || TL_STATE.defaultClipSettings.subtitle_style);
    const wordCase = clip.word_case || "upper";
    const injectEmojis = clip.inject_emojis !== false;
    return `
    <div class="cc-insp-section">
      <div class="cc-insp-label">Hook banner</div>
      <textarea class="cc-textarea" data-field="hook" rows="3" placeholder="Short headline shown at the top of the clip">${esc(hook)}</textarea>
    </div>
    <div class="cc-insp-section">
      <div class="cc-insp-label">Caption style</div>
      <div class="cc-caption-style-grid">
        ${CAPTION_STYLE_OPTIONS.map(({ id, label }) => `
          <label class="cc-style-chip ${ss===id?'active':''}">
            <input type="radio" name="subtitle_style" value="${id}" ${ss===id?'checked':''} data-field="subtitle_style" style="display:none">
            ${esc(label)}
          </label>`).join('')}
      </div>
    </div>
    <div class="cc-insp-section cc-insp-row">
      <label class="cc-insp-label">Word case
        <select class="cc-select" data-field="word_case">
          <option value="upper" ${wordCase==="upper"?"selected":""}>UPPER CASE</option>
          <option value="title" ${wordCase==="title"?"selected":""}>Title Case</option>
          <option value="lower" ${wordCase==="lower"?"selected":""}>lower case</option>
        </select>
      </label>
      <label class="cc-toggle"><input type="checkbox" data-field="inject_emojis" ${injectEmojis ? "checked" : ""}> <span>Auto-add emojis</span></label>
    </div>
    <p class="cc-property-note">Tip: Render exact frame shows captions exactly as exported.</p>`;
  }

  if (tab === "framing") {
    const defaults = TL_STATE.defaultClipSettings;
    const lm = clip?.layout_mode || defaults.layout_mode;
    const tp = Number(clip?.top_padding ?? defaults.top_padding);
    const bp = Number(clip?.bottom_padding ?? defaults.bottom_padding);
    const cts = Number(clip?.canvas_top_space ?? defaults.canvas_top_space);
    const captionBottom = Number(clip?.caption_bottom_margin ?? defaults.caption_bottom_margin);
    const headlineTop = Number(clip?.headline_top_margin ?? defaults.headline_top_margin);
    return `
    <div class="cc-insp-section">
      <div class="cc-insp-label">Layout</div>
      <select class="cc-select" data-field="layout_mode">
        ${[["speaker_focus","Follow speaker"],["face_center","Center on face"],["fit_canvas","Fit whole frame"],["blur","Fit with blurred fill"],["split_screen","Split screen"],["center_crop","Center crop"]].map(([m, label]) =>
          `<option value="${m}" ${lm===m?'selected':''}>${label}</option>`).join('')}
      </select>
    </div>
    <div class="cc-insp-section">
      <div class="cc-insp-label">Top padding: <span id="ccTopPadNum">${tp}</span>%</div>
      <input type="range" class="cc-slider" data-field="top_padding" min="0" max="40" step="1" value="${tp}">
    </div>
    <div class="cc-insp-section">
      <div class="cc-insp-label">Bottom padding: <span id="ccBotPadNum">${bp}</span>%</div>
      <input type="range" class="cc-slider" data-field="bottom_padding" min="0" max="40" step="1" value="${bp}">
    </div>
    <details class="cc-insp-advanced">
    <summary>Advanced spacing</summary>
    <div class="cc-insp-section">
      <div class="cc-insp-label">Canvas top space: <span id="ccCtsNum">${cts}</span>px</div>
      <input type="range" class="cc-slider" data-field="canvas_top_space" min="200" max="700" step="10" value="${cts}">
    </div>
    <div class="cc-insp-section">
      <div class="cc-insp-label">Headline margin: <span id="ccHeadlineTopNum">${headlineTop}</span>px</div>
      <input type="range" class="cc-slider" data-field="headline_top_margin" min="80" max="800" step="2" value="${headlineTop}">
    </div>
    <div class="cc-insp-section">
      <div class="cc-insp-label">Caption offset: <span id="ccCaptionBottomNum">${captionBottom}</span>px</div>
      <input type="range" class="cc-slider" data-field="caption_bottom_margin" min="80" max="1000" step="10" value="${captionBottom}">
    </div>
    </details>
    <p class="cc-property-note">Preview and export use the same 1080 × 1920 safe-area margins. New clips inherit these settings.</p>`;
  }

  if (tab === "audio") {
    return `
    <div class="cc-insp-section">
      <div class="cc-insp-label">Clip volume</div>
      <input type="range" class="cc-slider" data-field="audioVolume" min="0" max="2" step="0.05" value="${Number(clip.audioVolume ?? 1)}">
      <div class="cc-insp-value">${Math.round(Number(clip.audioVolume ?? 1) * 100)}%</div>
    </div>
    <div class="cc-insp-section">
      <div class="cc-insp-label">Voice clarifier</div>
      <label class="cc-toggle"><input type="checkbox" id="ccVoiceClarify" ${TL_STATE.studioSettings.voice_clarifier ? "checked" : ""}> <span>Enhance speech clarity</span></label>
    </div>
    <div class="cc-insp-section">
      <div class="cc-insp-label">Voice pitch</div>
      <select class="cc-select" id="ccVoicePitch">${pitchOptionsHtml(TL_STATE.studioSettings.pitch_preset)}</select>
      ${pitchPreviewBtns("ccVoicePitch", TL_STATE.projectId || "")}
    </div>
    <div class="cc-insp-section">
      <div class="cc-insp-label">Background music</div>
      <label class="cc-toggle"><input type="checkbox" id="ccBgMusic" ${TL_STATE.studioSettings.bgm_track !== "none" ? "checked" : ""}> <span>Add lo-fi background</span></label>
    </div>
    <div class="cc-insp-section">
      <div class="cc-insp-label">Preview sound</div>
      <label class="cc-toggle"><input type="checkbox" id="ccMuteToggle" ${TL_STATE.isMuted?'checked':''}> <span>Mute video preview</span></label>
    </div>`;
  }

  return "";
}

/* ---- Tracks HTML ---- */
function buildTracksHtml() {
  const dur = Math.max(TL_STATE.duration + ccTimelineTail(), TL_STATE.timelineDuration);
  const zoom = TL_STATE.zoom;
  const pxPerSec = 60 * zoom;
  const totalW = Math.max(800, dur * pxPerSec + 60);

  // Choose a readable major tick interval as the user zooms the timeline.
  const tickChoices = [0.1, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1800, 3600];
  const tickStep = tickChoices.find(step => step * pxPerSec >= 76 && dur / step <= 2500) || 3600;
  const tickFrames = Math.max(1, secToFrames(tickStep));
  const durationFrames = secToFrames(dur);
  const pixelsPerFrame = pxPerSec / TL_STATE.fps;
  const minorFrames = Math.max(
    tickFrames >= 5 ? Math.floor(tickFrames / 5) : 1,
    Math.ceil(8 / Math.max(0.001, pixelsPerFrame)),
    Math.ceil(durationFrames / 4000)
  );
  let rulerHtml = "";
  for (let frame = 0, count = 0; frame <= durationFrames && count < 5000; frame += minorFrames, count++) {
    const isMajor = frame % tickFrames === 0;
    const x = framesToSec(frame) * pxPerSec;
    rulerHtml += `<div class="cc-ruler-tick ${isMajor ? "major" : "minor"}" style="left:${x}px">${isMajor ? `<span>${fmtFrameTimecode(frame)}</span>` : ""}</div>`;
  }

  // Full-source timeline
  const sourceW = Math.min(TL_STATE.duration, dur) * pxPerSec;
  const extraW = Math.max(0, dur - TL_STATE.duration) * pxPerSec;
  const sourceTrackHtml = `
    <div class="cc-source-video-item" style="width:${sourceW}px">
      <div class="cc-source-waveform" aria-hidden="true">
        ${Array.from({length: 96}, (_, i) => `<i style="height:${18 + ((i * 37) % 48)}%"></i>`).join("")}
      </div>
      <span class="cc-source-track-label">${esc(TL_STATE.project?.title || "Original video")}</span>
    </div>
    ${TL_STATE.selectionActive ? `
      <div class="cc-range-selection" style="left:${TL_STATE.selectionStart * pxPerSec}px;width:${Math.max(12, (TL_STATE.selectionEnd - TL_STATE.selectionStart) * pxPerSec)}px">
        <div class="cc-range-handle left" data-act="cc_selection_handle" data-side="start"></div>
        <button class="cc-range-make-btn" data-act="cc_make_selection_clip">Make clip</button>
        <div class="cc-range-handle right" data-act="cc_selection_handle" data-side="end"></div>
      </div>` : ""}
    <div class="cc-extra-timeline" style="left:${sourceW}px;width:${extraW}px"><span>Extra timeline space</span></div>`;

  // Generated clip track
  let videoTrackHtml = "";
  TL_STATE.clips.forEach((c, i) => {
    const x = ccTimelineStart(c) * pxPerSec;
    const w = Math.max(12, ccClipDuration(c) * pxPerSec);
    const isActive = (TL_STATE.selectedClipIds || []).includes(c.id);
    const sourceClip = (TL_STATE.project?.clips || []).find(item => item.id === c.id);
    const posterPath = sourceClip?.cover || sourceClip?.covers?.[0] || "";
    const posterUrl = posterPath ? `/media/${posterPath}` : "";
    videoTrackHtml += `
      <div class="cc-video-clip ${isActive ? 'active' : ''}" data-act="cc_select_clip" data-idx="${i}"
           style="left:${x}px;width:${w}px" title="${esc(c.title)}" role="button" tabindex="0">
        <div class="cc-clip-trim-handle left" data-act="cc_trim" data-idx="${i}" data-side="start"></div>
        ${posterUrl ? `<img class="cc-clip-thumbnail" src="${esc(posterUrl)}" alt="">` : ""}
        <span class="cc-clip-label">${esc(c.title)}</span>
        <span class="cc-clip-dur">${ccClipDuration(c).toFixed(1)}s</span>
        <div class="cc-clip-trim-handle right" data-act="cc_trim" data-idx="${i}" data-side="end"></div>
      </div>`;
  });

  // Caption track items
  let captionTrackHtml = "";
  TL_STATE.clips.forEach((c, i) => {
    const x = ccTimelineStart(c) * pxPerSec;
    const w = Math.max(2, ccClipDuration(c) * pxPerSec);
    captionTrackHtml += `
      <div class="cc-caption-item" style="left:${x}px;width:${w}px" data-act="cc_select_clip" data-idx="${i}">
        <span class="cc-caption-label">${esc(c.subtitle_style || "hormozi")}</span>
      </div>`;
  });

  // Hook track items
  let hookTrackHtml = "";
  TL_STATE.clips.forEach((c, i) => {
    if (!c.hook) return;
    const x = ccTimelineStart(c) * pxPerSec;
    const w = Math.max(2, Math.min(ccClipDuration(c) * pxPerSec, 240));
    hookTrackHtml += `
      <div class="cc-hook-item" style="left:${x}px;width:${w}px" data-act="cc_select_clip" data-idx="${i}">
        <span>${esc(c.hook.substring(0, 20))}</span>
      </div>`;
  });

  return { rulerHtml, sourceTrackHtml, videoTrackHtml, captionTrackHtml, hookTrackHtml, totalW, pxPerSec };
}

function renderEditorMediaLibrary() {
  const project = TL_STATE.project || {};
  const sourceName = String(project.source_video || project.source_identifier || project.title || "Original source")
    .split(/[\\/]/).pop();
  const sourcePoster = project.thumbnail_url || "";
  const clipsHtml = TL_STATE.clips.map((clip, index) => {
    const stored = (project.clips || []).find(item => item.id === clip.id);
    const cover = stored?.cover || stored?.covers?.[0] || "";
    const poster = cover ? `/media/${cover}` : sourcePoster;
    return `
      <button class="cc-media-item ${index === TL_STATE.activeClipIdx ? "active" : ""}" data-act="cc_select_clip" data-idx="${index}">
        <span class="cc-media-thumb">${poster ? `<img src="${esc(poster)}" alt="">` : `<span class="cc-media-placeholder">▶</span>`}</span>
        <span class="cc-media-copy">
          <strong>${esc(clip.title || `Clip ${index + 1}`)}</strong>
          <small>${fmtTimecode(ccSourceStart(clip))} – ${fmtTimecode(ccSourceEnd(clip))}</small>
        </span>
        <span class="cc-media-duration">${fmtTimecode(ccClipDuration(clip))}</span>
      </button>`;
  }).join("");

  return `
    <aside class="cc-media-library" aria-label="Project media">
      <div class="cc-panel-heading">
        <div><strong>Clips</strong></div>
        <span class="cc-media-count">${TL_STATE.clips.length}</span>
      </div>
      <label class="cc-media-search">
        <span aria-hidden="true">⌕</span>
        <input id="ccMediaSearch" type="search" placeholder="Find a clip" aria-label="Find a clip">
      </label>
      <div class="cc-source-card">
        <div class="cc-source-thumb">${sourcePoster ? `<img src="${esc(sourcePoster)}" alt="">` : `<span>▶</span>`}</div>
        <div class="cc-source-meta">
          <strong title="${esc(sourceName)}">Original video</strong>
          <small>${fmtTimecode(TL_STATE.duration)} long</small>
        </div>
        <button class="cc-add-source-btn" data-act="cc_add_clip" title="Add a clip at the playhead">＋</button>
      </div>
      <div class="cc-media-list" id="ccMediaList">
        ${clipsHtml || `<div class="cc-media-empty">No clips yet. Select a range on the source track and choose Make clip.</div>`}
      </div>
    </aside>`;
}

/* ---- Main render ---- */
function renderCapCutStudio() {
  const dlg = $("#timelinedlg");
  if (!dlg) return;
  if (TL_STATE.previewResizeObserver) {
    TL_STATE.previewResizeObserver.disconnect();
    TL_STATE.previewResizeObserver = null;
  }
  if (TL_STATE.outputPreviewUrl || document.getElementById("ccExactPreviewBtn")?.disabled) {
    ccClearOutputPreview();
  }

  const proj = TL_STATE.project || {};
  const clip = TL_STATE.clips[TL_STATE.activeClipIdx];
  const hasSelectedClips = TL_STATE.clips.some(item => TL_STATE.selectedClipIds.includes(item.id));
  const { rulerHtml, sourceTrackHtml, videoTrackHtml, totalW } = buildTracksHtml();
  const inspHtml = renderSubInspector(TL_STATE.activeTab);

  const tabs = [
    { id: "cuts", label: "Trim" },
    { id: "captions", label: "Text" },
    { id: "framing", label: "Framing" },
    { id: "audio", label: "Audio" }
  ];

  dlg.innerHTML = `
  <div class="cc-studio-root">
    <div class="cc-topbar">
      <div class="cc-topbar-left">
        <button class="cc-back-btn" data-act="closetimeline" title="Back to projects">‹</button>
        <span class="cc-logo-badge">Hookline <i>STUDIO</i></span>
        <input class="cc-project-title-input" id="ccProjectTitle" value="${esc(proj.title || 'Untitled Project')}" placeholder="Project title…">
        <span class="cc-save-status" id="ccSaveStatus">${TL_STATE.saveStatus}</span>
      </div>
      <div class="cc-mode-switch" role="group" aria-label="Export mode">
        <button class="${TL_STATE.mode === "individual" ? "active" : ""}" data-act="cc_mode" data-mode="individual">Individual clips</button>
        <button class="${TL_STATE.mode === "sequence" ? "active" : ""}" data-act="cc_mode" data-mode="sequence">Sequence</button>
      </div>
      <div class="cc-topbar-right">
        <button class="cc-tool-btn cc-icon-btn" data-act="cc_undo" title="Undo (Ctrl+Z)" aria-label="Undo" ${TL_STATE._undoStack.length ? "" : "disabled"}>${ic("undo")}</button>
        <button class="cc-tool-btn cc-icon-btn cc-redo" data-act="cc_redo" title="Redo (Ctrl+Shift+Z)" aria-label="Redo" ${TL_STATE._redoStack.length ? "" : "disabled"}>${ic("undo")}</button>
        <button class="cc-tool-btn" data-act="cc_save" title="Save project (Ctrl+S)">Save</button>
        <button class="cc-export-selected-btn" data-act="cc_export_selected" ${hasSelectedClips ? "" : "disabled"} ${TL_STATE.mode === "sequence" ? "hidden" : ""}>Export selected</button>
        <button class="cc-apply-btn" data-act="cc_apply">${TL_STATE.mode === "sequence" ? "Export sequence" : "Export all clips"}</button>
      </div>
    </div>

    <div class="cc-main-workspace">
      ${renderEditorMediaLibrary()}

      <div class="cc-center-canvas">
        <div class="cc-preview-heading">
          <span>9:16 · ${TL_STATE.width} × ${TL_STATE.height} · ${TL_STATE.fps} fps</span>
          <button id="ccExactPreviewBtn" class="cc-exact-preview-btn" data-act="cc_exact_preview" aria-pressed="false" title="Render an exact frame using the export layout and subtitles">Render exact frame</button>
          <button class="cc-exact-preview-btn ${TL_STATE.showTikTokGuides ? "active" : ""}" data-act="cc_tiktok_guides" aria-pressed="${TL_STATE.showTikTokGuides}" title="Show TikTok buttons and safe zone over the preview">TikTok UI</button>
        </div>
        <div class="cc-preview-workspace">
        <div class="cc-preview-stage">
          <div class="cc-preview-phone-frame" aria-label="Video preview">
          <video id="ccVideo"
            src="/api/projects/${TL_STATE.projectId}/source-video"
            preload="metadata"
            class="cc-preview-video"
            aria-label="Clip video preview"
            playsinline></video>
          <img id="ccExactPreview" class="cc-exact-preview" alt="Exact rendered output preview" hidden>
          <div class="cc-overlay-banner" id="ccBannerOverlay" style="${clip && clip.hook ? '' : 'display:none'}">
            ${clip ? esc(clip.hook) : ''}
          </div>
          <div class="cc-overlay-subtitle" id="ccSubtitleOverlay">
            <span class="cc-sub-word">SUBTITLE PREVIEW</span>
          </div>
          <div class="cc-tiktok-guides ${TL_STATE.showTikTokGuides ? 'active' : ''}" id="ccTikTokGuides">${TIKTOK_UI_SVG}${TIKTOK_SAFE_SVG}</div>
        </div>
        </div>
        <div class="cc-transport-bar" role="group" aria-label="Preview playback controls">
        <div class="cc-transport-row">
          <button class="cc-transport-btn" data-act="cc_step" data-sec="${(-1 / TL_STATE.fps).toFixed(6)}" title="Previous frame">|‹</button>
          <button class="cc-transport-btn" data-act="cc_step" data-sec="-1" title="Back 1 second">−1s</button>
        </div>
          <button class="cc-transport-btn cc-play-btn" id="ccPlayBtn" data-act="cc_playpause" title="Play/Pause">▶</button>
        <div class="cc-transport-row">
          <button class="cc-transport-btn" data-act="cc_step" data-sec="1" title="Forward 1 second">+1s</button>
          <button class="cc-transport-btn" data-act="cc_step" data-sec="${(1 / TL_STATE.fps).toFixed(6)}" title="Next frame">›|</button>
        </div>
          <span class="cc-timecode-display" id="ccTimecodeDisplay">00:00:00.000</span>
          <button class="cc-transport-btn cc-speed-cycle" data-act="cc_speed" data-rate="1" title="Playback speed (click to change)" aria-label="Playback speed 1x">1x</button>
          <button class="cc-transport-btn ${TL_STATE.isMuted ? 'active' : ''}" data-act="cc_mute" title="Mute preview">${TL_STATE.isMuted ? "Unmute" : "Mute"}</button>
        </div>
        </div>
      </div>

      <aside class="cc-inspector-panel">
        <div class="cc-inspector-tabs">
          ${tabs.map(t => `
            <button class="cc-dock-btn ${TL_STATE.activeTab === t.id ? "active" : ""}"
                    data-act="cc_dock" data-tab="${t.id}">${t.label}</button>`).join("")}
        </div>
        <div class="cc-sub-inspector" id="ccInspector">${inspHtml}</div>
      </aside>
    </div>

    <div class="cc-timeline-section">
      <div class="cc-tl-toolbar">
        <span class="cc-timeline-title">Timeline</span>
        <button class="cc-tl-tool-btn" data-act="cc_zoom" data-delta="-0.25" title="Zoom out">−</button>
        <input type="range" id="ccZoomSlider" min="0" max="1000" step="1" value="${ccZoomToSlider(TL_STATE.zoom)}" aria-label="Timeline zoom" title="Timeline zoom" style="width:104px;accent-color:var(--brand-text)">
        <button class="cc-tl-tool-btn" data-act="cc_zoom" data-delta="0.25" title="Zoom in">＋</button>
        <span class="cc-zoom-readout" id="ccZoomReadout">${TL_STATE.zoom.toFixed(2)}×</span>
        <button class="cc-tl-tool-btn" data-act="cc_zoom_fit" title="Fit entire timeline">Fit</button>
        <button class="cc-tl-tool-btn" data-act="cc_zoom_selection" title="Zoom to selected clip">Selected</button>
        <span class="cc-toolbar-spacer"></span>
      </div>

      <div class="cc-tracks-layout">
        <div class="cc-track-headers">
          <div class="cc-track-header-cell cc-ruler-header"></div>
          <div class="cc-track-header-cell">Source</div>
          <div class="cc-track-header-cell">Clips</div>
        </div>

        <div class="cc-tracks-viewport" id="ccTracksViewport">
          <div class="cc-track-scroll-inner" style="width:${totalW}px">
            <div class="cc-ruler-track" style="width:${totalW}px">
              ${rulerHtml}
            </div>
            <div class="cc-track-lane cc-source-lane" id="ccSourceTrack" style="width:${totalW}px">
              ${sourceTrackHtml}
            </div>
            <div class="cc-track-lane cc-video-generated-lane" id="ccVideoTrack" style="width:${totalW}px">
              ${videoTrackHtml}
            </div>
            <div class="cc-playhead-line" id="ccPlayhead" style="left:0px">
              <div class="cc-playhead-head" id="ccPlayheadHead">▼</div>
            </div>
          </div>
        </div>
      </div>

      <div class="cc-status-bar">
        <span>Click the timeline to seek · Drag a clip edge to trim</span>
        <span class="cc-status-summary">${ccStatusSummary()}</span>
        <span class="cc-export-result" id="ccExportResult" aria-live="polite"></span>
      </div>
    </div>

    <div class="cc-loading-overlay" id="ccLoadingOverlay" style="display:none">
      <div class="cc-spinner"></div>
      <h3 class="cc-render-stage" id="ccRenderStage">Starting render…</h3>
      <p class="cc-render-detail" id="ccRenderDetail">Saving your edits and preparing the render job.</p>
      <div class="cc-render-progress-row">
        <div class="cc-render-progress-track" role="progressbar" aria-label="Render progress" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0">
          <div class="cc-render-progress-fill" id="ccRenderProgressFill"></div>
        </div>
        <strong id="ccRenderProgressValue">0%</strong>
      </div>
      <div class="cc-render-footnote" id="ccRenderFootnote">Rendering runs locally through Hookline’s local FFmpeg pipeline.</div>
    </div>
  </div>`;

  attachCapCutEvents();
}

/* ---- Event attachment ---- */
function attachCapCutEvents() {
  /* Video timeupdate → playhead + timecode */
  const vid = document.getElementById("ccVideo");
  if (vid) {
    vid.volume = Math.max(0, Math.min(1, Number(TL_STATE.clips[TL_STATE.activeClipIdx]?.audioVolume ?? TL_STATE.volume)));
    vid.muted = TL_STATE.isMuted;
    vid.loop = TL_STATE.isLooping;

    vid.addEventListener("loadedmetadata", () => {
      if (Number.isFinite(vid.duration)) vid.currentTime = TL_STATE.playheadSourceTime || 0;
      ccUpdatePreviewOverlays();
    }, { once: true });
    vid.addEventListener("timeupdate", () => {
      TL_STATE.playheadSourceTime = Math.max(0, Math.min(TL_STATE.duration, vid.currentTime || 0));
      const t = ccCurrentTimelineTime();
      const pxPerSec = 60 * TL_STATE.zoom;
      const ph = document.getElementById("ccPlayhead");
      if (ph) ph.style.left = (t * pxPerSec) + "px";
      const tc = document.getElementById("ccTimecodeDisplay");
      if (tc) tc.textContent = fmtPreciseTime(t);
      ccUpdatePreviewOverlays();
    });

    vid.addEventListener("play", () => {
      TL_STATE.isPlaying = true;
      const btn = document.getElementById("ccPlayBtn");
      if (btn) btn.textContent = "⏸";
    });
    vid.addEventListener("pause", () => {
      TL_STATE.isPlaying = false;
      const btn = document.getElementById("ccPlayBtn");
      if (btn) btn.textContent = "▶";
    });
    vid.addEventListener("ended", () => {
      if (TL_STATE.isLooping) vid.currentTime = 0;
      TL_STATE.playheadSourceTime = TL_STATE.isLooping ? 0 : TL_STATE.duration;
      ccRefreshTracks();
    });
    ccUpdatePreviewOverlays();
  }
  const previewFrame = document.querySelector(".cc-preview-phone-frame");
  if (previewFrame && typeof ResizeObserver !== "undefined") {
    TL_STATE.previewResizeObserver = new ResizeObserver(() => {
      if (document.getElementById("ccVideo")) ccUpdatePreviewOverlays();
    });
    TL_STATE.previewResizeObserver.observe(previewFrame);
  }

  /* Zoom slider */
  const zoomSlider = document.getElementById("ccZoomSlider");
  if (zoomSlider) {
    zoomSlider.addEventListener("input", () => {
      ccSetZoom(ccSliderToZoom(zoomSlider.value));
    });
  }

  const mediaSearch = document.getElementById("ccMediaSearch");
  if (mediaSearch) {
    mediaSearch.addEventListener("input", () => {
      const query = mediaSearch.value.trim().toLowerCase();
      document.querySelectorAll(".cc-media-item").forEach(item => {
        item.hidden = !item.textContent.toLowerCase().includes(query);
      });
    });
  }

  /* Tracks viewport click → seek */
  const viewport = document.getElementById("ccTracksViewport");
  if (viewport) {
    viewport.addEventListener("click", (e) => {
      if (e.target.closest("[data-act]")) return;
      const rect = viewport.getBoundingClientRect();
      const scrollLeft = viewport.scrollLeft;
      const relX = e.clientX - rect.left + scrollLeft;
      const pxPerSec = 60 * TL_STATE.zoom;
      const seekTime = Math.max(0, relX / pxPerSec);
      const sourceLane = e.target.closest(".cc-source-lane");
      if (sourceLane) ccSetSelectionAround(seekTime);
      else ccSeekTimeline(seekTime);
    });
    viewport.addEventListener("wheel", (e) => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      const rect = viewport.getBoundingClientRect();
      const mouseX = e.clientX - rect.left + viewport.scrollLeft;
      const anchorTime = mouseX / (60 * TL_STATE.zoom);
      ccSetZoom(TL_STATE.zoom * (e.deltaY < 0 ? 1.12 : 1 / 1.12), anchorTime);
    }, { passive: false });

    /* Trim handle drag */
    viewport.addEventListener("pointerdown", (e) => {
      const selectionHandle = e.target.closest(".cc-range-handle");
      if (selectionHandle) {
        e.preventDefault();
        TL_STATE.dragTarget = {
          type: "selection",
          side: selectionHandle.dataset.side,
          undoSaved: false,
          originX: e.clientX,
          start: TL_STATE.selectionStart,
          end: TL_STATE.selectionEnd
        };
        viewport.setPointerCapture(e.pointerId);
        return;
      }
      const handle = e.target.closest(".cc-clip-trim-handle");
      if (handle) {
        e.preventDefault();
        const idx = parseInt(handle.closest("[data-idx]").dataset.idx);
        const side = handle.dataset.side;
        const clip = TL_STATE.clips[idx];
        if (!clip) return;
        TL_STATE.dragTarget = {
          type: "trim",
          idx,
          clipId: clip.id,
          side,
          undoSaved: false,
          originX: e.clientX,
          sourceStart: ccSourceStart(clip),
          sourceEnd: ccSourceEnd(clip)
        };
      } else {
        const clipEl = e.target.closest(".cc-video-clip");
        if (!clipEl) return;
        e.preventDefault();
        const idx = parseInt(clipEl.dataset.idx);
        const clip = TL_STATE.clips[idx];
        if (!clip) return;
        if (e.ctrlKey || e.metaKey) {
          TL_STATE.suppressClickClipId = clip.id;
          ccSelectClip(idx, true);
          return;
        }
        ccSelectClip(idx);
        return;
      }
      viewport.setPointerCapture(e.pointerId);
    });

    viewport.addEventListener("pointermove", (e) => {
      if (!TL_STATE.dragTarget) return;
      const rect = viewport.getBoundingClientRect();
      const scrollLeft = viewport.scrollLeft;
      const relX = e.clientX - rect.left + scrollLeft;
      const pxPerSec = 60 * TL_STATE.zoom;
      const { type, side } = TL_STATE.dragTarget;
      const idx = TL_STATE.clips.findIndex(clip => clip.id === TL_STATE.dragTarget.clipId);
      if (type === "selection") {
        const deltaSec = (e.clientX - TL_STATE.dragTarget.originX) / pxPerSec;
        if (side === "start") {
          TL_STATE.selectionStart = Math.max(
            0,
            Math.min(TL_STATE.dragTarget.end - 3, TL_STATE.dragTarget.start + deltaSec)
          );
        } else {
          TL_STATE.selectionEnd = Math.max(
            TL_STATE.dragTarget.start + 3,
            Math.min(TL_STATE.duration, TL_STATE.dragTarget.end + deltaSec)
          );
        }
        TL_STATE.selectionStart = framesToSec(secToFrames(TL_STATE.selectionStart));
        TL_STATE.selectionEnd = framesToSec(secToFrames(TL_STATE.selectionEnd));
        TL_STATE.selectionActive = true;
        ccRefreshTracks();
        return;
      }
      if (type === "trim") {
        if (Math.abs(e.clientX - TL_STATE.dragTarget.originX) < 2) return;
        if (!TL_STATE.dragTarget.undoSaved) {
          ccSaveUndo();
          TL_STATE.dragTarget.undoSaved = true;
        }
      }
      if (type === "trim") {
        const c = TL_STATE.clips[idx];
        if (!c) return;
        const deltaSec = (e.clientX - TL_STATE.dragTarget.originX) / pxPerSec;
        const minDuration = 3;
        if (side === "start") {
          const nextStart = Math.max(
            0,
            Math.min(
              TL_STATE.dragTarget.sourceEnd - minDuration,
              TL_STATE.dragTarget.sourceStart + deltaSec
            )
          );
          ccSetSourceRange(c, framesToSec(secToFrames(nextStart)), TL_STATE.dragTarget.sourceEnd);
        } else {
          const nextEnd = Math.min(
            TL_STATE.duration,
            Math.max(
              TL_STATE.dragTarget.sourceStart + minDuration,
              TL_STATE.dragTarget.sourceEnd + deltaSec
            )
          );
          ccSetSourceRange(c, TL_STATE.dragTarget.sourceStart, framesToSec(secToFrames(nextEnd)));
        }
        ccReflowTimeline();
        ccSyncPreviewToClip();
        ccRefreshTracks();
      } else if (type === "playhead") {
        ccSeekTimeline(Math.max(0, relX / pxPerSec));
      }
    });

    const finishDrag = () => {
      if (TL_STATE.dragTarget) {
        const changed = TL_STATE.dragTarget.undoSaved === true;
        TL_STATE.dragTarget = null;
        ccReflowTimeline();
        if (changed) ccMarkDirty();
        ccSyncPreviewToClip();
        ccRefreshTracks();
        ccRefreshInspector();
      }
    };
    viewport.addEventListener("pointerup", finishDrag);
    viewport.addEventListener("pointercancel", finishDrag);
  }

  /* Inspector live inputs */
  const inspector = document.getElementById("ccInspector");
  if (inspector) {
    inspector.addEventListener("input", (e) => {
      const field = e.target.dataset.field;
      if (!field) return;
      const clip = TL_STATE.clips[TL_STATE.activeClipIdx];
      if (!clip) return;
      if (TL_STATE.outputPreviewUrl || document.getElementById("ccExactPreviewBtn")?.disabled) {
        ccClearOutputPreview();
      }
      const val = e.target.type === "checkbox" ? e.target.checked : (e.target.type === "range" ? parseFloat(e.target.value) : e.target.value);
      clip[field] = val;
      ccMarkDirty();

      /* Live number display for sliders */
      if (field === "top_padding") {
        const el = document.getElementById("ccTopPadNum");
        if (el) el.textContent = val;
      }
      if (field === "bottom_padding") {
        const el = document.getElementById("ccBotPadNum");
        if (el) el.textContent = val;
      }
      if (field === "canvas_top_space") {
        const el = document.getElementById("ccCtsNum");
        if (el) el.textContent = val;
      }
      if (field === "headline_top_margin") {
        const el = document.getElementById("ccHeadlineTopNum");
        if (el) el.textContent = val;
      }
      if (field === "caption_bottom_margin") {
        const el = document.getElementById("ccCaptionBottomNum");
        if (el) el.textContent = val;
      }
      if (field === "audioVolume") {
        const el = inspector.querySelector(".cc-insp-value");
        if (el) el.textContent = `${Math.round(Number(val) * 100)}%`;
        const video = document.getElementById("ccVideo");
        if (video) video.volume = Math.max(0, Math.min(1, Number(val)));
      }

      if ([
        "hook", "title", "subtitle_style", "word_case", "layout_mode",
        "top_padding", "bottom_padding", "canvas_top_space",
        "headline_top_margin", "caption_bottom_margin"
      ].includes(field)) {
        ccUpdatePreviewOverlays();
      }
      if (field === "hook" || field === "title") {
        ccRefreshTracks();
      }
    });

    inspector.addEventListener("change", (e) => {
      if (e.target.dataset.timeField) {
        ccApplyTimeField(e.target);
        return;
      }
      if (e.target.id === "ccVoiceClarify") {
        TL_STATE.studioSettings.voice_clarifier = e.target.checked;
        ccMarkDirty();
        return;
      }
      if (e.target.id === "ccVoicePitch") {
        TL_STATE.studioSettings.pitch_preset = e.target.value;
        ccMarkDirty();
        return;
      }
      if (e.target.id === "ccBgMusic") {
        TL_STATE.studioSettings.bgm_track = e.target.checked ? "podcast_ambient" : "none";
        ccMarkDirty();
        return;
      }
      const field = e.target.dataset.field;
      if (!field) return;
      const clip = TL_STATE.clips[TL_STATE.activeClipIdx];
      if (!clip) return;
      if (TL_STATE.outputPreviewUrl || document.getElementById("ccExactPreviewBtn")?.disabled) {
        ccClearOutputPreview();
      }
      const val = e.target.type === "checkbox" ? e.target.checked : e.target.value;
      clip[field] = val;
      ccMarkDirty();
      if (field === "audioVolume") {
        const value = inspector.querySelector(".cc-insp-value");
        if (value) value.textContent = `${Math.round(Number(val) * 100)}%`;
        const video = document.getElementById("ccVideo");
        if (video) video.volume = Math.max(0, Math.min(1, Number(val)));
      }
      ccUpdatePreviewOverlays();
      if (field === "subtitle_style" || field === "title" || field === "hook") {
        ccRefreshTracks();
      }
      /* Refresh style chips */
      if (field === "subtitle_style" || field === "hook_style") {
        ccRefreshInspector();
      }
    });

    /* Volume slider live */
    inspector.addEventListener("input", (e) => {
      if (e.target.id === "ccVolSlider") {
        TL_STATE.volume = parseFloat(e.target.value);
        const v = document.getElementById("ccVideo");
        if (v) v.volume = TL_STATE.volume;
      }
      if (e.target.id === "ccMuteToggle") {
        TL_STATE.isMuted = e.target.checked;
        const v = document.getElementById("ccVideo");
        if (v) v.muted = TL_STATE.isMuted;
        ccMarkDirty();
      }
    });
  }

  /* Playhead drag */
  const phHead = document.getElementById("ccPlayheadHead");
  if (phHead && viewport) {
    phHead.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      TL_STATE.dragTarget = { type: "playhead" };
      viewport.setPointerCapture(e.pointerId);
    });
  }
}

/* ---- Partial refresh helpers ---- */
function ccRefreshTracks() {
  const { rulerHtml, sourceTrackHtml, videoTrackHtml, totalW } = buildTracksHtml();
  const ruler = document.querySelector(".cc-ruler-track");
  const sourceTrack = document.getElementById("ccSourceTrack");
  const videoTrack = document.getElementById("ccVideoTrack");
  const scrollInner = document.querySelector(".cc-track-scroll-inner");

  if (scrollInner) scrollInner.style.width = totalW + "px";
  if (ruler) { ruler.innerHTML = rulerHtml; ruler.style.width = totalW + "px"; }
  if (sourceTrack) { sourceTrack.innerHTML = sourceTrackHtml; sourceTrack.style.width = totalW + "px"; }
  if (videoTrack) { videoTrack.innerHTML = videoTrackHtml; videoTrack.style.width = totalW + "px"; }

  /* Update playhead position */
  const v = document.getElementById("ccVideo");
  if (v) {
    const pxPerSec = 60 * TL_STATE.zoom;
    const ph = document.getElementById("ccPlayhead");
    if (ph) ph.style.left = (ccCurrentTimelineTime() * pxPerSec) + "px";
  }
  const summary = document.querySelector(".cc-status-summary");
  if (summary) {
    summary.textContent = ccStatusSummary();
  }
  document.querySelectorAll(".cc-media-item").forEach(item => {
    const clip = TL_STATE.clips[Number(item.dataset.idx)];
    item.classList.toggle("active", Number(item.dataset.idx) === TL_STATE.activeClipIdx);
    item.classList.toggle("selected", Boolean(clip && TL_STATE.selectedClipIds.includes(clip.id)));
    if (clip) {
      const title = item.querySelector(".cc-media-copy strong");
      const range = item.querySelector(".cc-media-copy small");
      const duration = item.querySelector(".cc-media-duration");
      if (title) title.textContent = clip.title || "Untitled clip";
      if (range) range.textContent = `${fmtTimecode(ccSourceStart(clip))} – ${fmtTimecode(ccSourceEnd(clip))}`;
      if (duration) duration.textContent = fmtTimecode(ccClipDuration(clip));
    }
  });
  const undoButton = document.querySelector("[data-act='cc_undo']");
  const redoButton = document.querySelector("[data-act='cc_redo']");
  const exportSelectedButton = document.querySelector("[data-act='cc_export_selected']");
  if (undoButton) undoButton.disabled = TL_STATE._undoStack.length === 0;
  if (redoButton) redoButton.disabled = TL_STATE._redoStack.length === 0;
  if (exportSelectedButton) {
    exportSelectedButton.disabled = !TL_STATE.clips.some(item => TL_STATE.selectedClipIds.includes(item.id));
  }
}

function ccRefreshInspector() {
  const insp = document.getElementById("ccInspector");
  if (insp) insp.innerHTML = renderSubInspector(TL_STATE.activeTab);
  document.querySelectorAll(".cc-dock-btn").forEach(btn =>
    btn.classList.toggle("active", btn.dataset.tab === TL_STATE.activeTab)
  );
  ccUpdatePreviewOverlays();
  ccRefreshTracks();
}

function ccSelectClip(idx, additive = false) {
  if (idx < 0 || idx >= TL_STATE.clips.length) return;
  if (TL_STATE.outputPreviewUrl || document.getElementById("ccExactPreviewBtn")?.disabled) {
    ccClearOutputPreview();
  }
  const clipId = TL_STATE.clips[idx].id;
  if (additive) {
    const selection = new Set(TL_STATE.selectedClipIds || []);
    if (selection.has(clipId)) selection.delete(clipId);
    else selection.add(clipId);
    TL_STATE.selectedClipIds = [...selection];
    if (!selection.has(TL_STATE.clips[TL_STATE.activeClipIdx]?.id)) {
      TL_STATE.activeClipIdx = selection.size
        ? TL_STATE.clips.findIndex(clip => clip.id === [...selection].slice(-1)[0])
        : idx;
    } else if (selection.has(clipId)) {
      TL_STATE.activeClipIdx = idx;
    }
    if (!TL_STATE.selectedClipIds.length) TL_STATE.selectedClipIds = [clipId];
  } else {
    TL_STATE.activeClipIdx = idx;
    TL_STATE.selectedClipIds = [clipId];
  }
  const clip = TL_STATE.clips[idx];
  const v = document.getElementById("ccVideo");
  if (v && clip) {
    v.currentTime = ccSourceStart(clip);
    v.volume = Math.max(0, Math.min(1, Number(clip.audioVolume ?? TL_STATE.volume)));
  }
  /* Update banner */
  const banner = document.getElementById("ccBannerOverlay");
  if (banner && clip) {
    banner.style.display = clip.hook ? "" : "none";
    banner.textContent = clip.hook || "";
  }
  ccUpdatePreviewOverlays();
  ccRefreshInspector();
}

function ccApplyTimeField(input) {
  const field = input.dataset.timeField;
  const clip = TL_STATE.clips[TL_STATE.activeClipIdx];
  if (!clip || !field) return;

  const sourceStart = ccSourceStart(clip);
  const sourceEnd = ccSourceEnd(clip);
  let nextStart = sourceStart;
  let nextEnd = sourceEnd;
  let nextTimelineStart = ccTimelineStart(clip);
  if (field === "timelineStart") {
    const parsed = parsePreciseTime(input.value);
    if (parsed === null) {
      toast("Enter time as HH:MM:SS.mmm", "bad");
      ccRefreshInspector();
      return;
    }
    nextTimelineStart = parsed;
  } else {
    const parsed = field === "duration" ? Number(input.value) : parsePreciseTime(input.value);
    if (parsed === null || !Number.isFinite(parsed)) {
      toast("Enter a valid source time", "bad");
      ccRefreshInspector();
      return;
    }
    if (field === "sourceStart") {
      nextStart = Math.max(0, Math.min(TL_STATE.duration - 3, parsed));
      nextEnd = Math.max(sourceEnd, nextStart + 3);
      nextEnd = Math.min(TL_STATE.duration, nextEnd);
    } else if (field === "sourceEnd") {
      nextEnd = Math.max(sourceStart + 3, Math.min(TL_STATE.duration, parsed));
    } else if (field === "duration") {
      nextEnd = Math.min(TL_STATE.duration, sourceStart + Math.max(3, parsed));
    }
    nextStart = framesToSec(secToFrames(nextStart));
    nextEnd = framesToSec(secToFrames(nextEnd));
    if (nextEnd - nextStart < 3) {
      toast("Clip duration must be at least 3 seconds", "bad");
      ccRefreshInspector();
      return;
    }
  }

  ccSaveUndo();
  ccSetSourceRange(clip, nextStart, nextEnd);
  clip.timelineStartSec = framesToSec(secToFrames(Math.max(0, nextTimelineStart)));
  ccReflowTimeline();
  ccMarkDirty();
  ccSyncPreviewToClip();
  ccRefreshTracks();
  ccRefreshInspector();
}

function ccDeleteActiveClip() {
  if (!TL_STATE.clips.length || !TL_STATE.selectedClipIds.length) return;
  if (TL_STATE.outputPreviewUrl || document.getElementById("ccExactPreviewBtn")?.disabled) {
    ccClearOutputPreview();
  }
  const firstRemovedIndex = TL_STATE.activeClipIdx;
  const selectedIds = new Set(TL_STATE.selectedClipIds || []);
  if (!TL_STATE.clips.some(clip => selectedIds.has(clip.id))) return;
  ccSaveUndo();
  TL_STATE.clips = TL_STATE.clips.filter(clip => !selectedIds.has(clip.id));
  TL_STATE.activeClipIdx = Math.min(firstRemovedIndex, TL_STATE.clips.length - 1);
  TL_STATE.selectedClipIds = [];
  ccReflowTimeline();
  const video = document.getElementById("ccVideo");
  if (video && TL_STATE.clips[TL_STATE.activeClipIdx]) {
    video.volume = Math.max(0, Math.min(1, Number(TL_STATE.clips[TL_STATE.activeClipIdx].audioVolume ?? TL_STATE.volume)));
  }
  ccSyncPreviewToClip(true);
  ccMarkDirty();
  toast("Clip removed", "ok");
  ccRefreshTracks();
  ccRefreshInspector();
}

function ccAddClipAtPlayhead() {
  const v = document.getElementById("ccVideo");
  const sourceStart = Math.max(0, Math.min(TL_STATE.duration - 3, v ? v.currentTime : 0));
  const sourceEnd = Math.min(TL_STATE.duration, sourceStart + 45);
  if (sourceEnd - sourceStart < 3) {
    toast("The source video is too short to add a 3-second clip", "bad");
    return;
  }
  const timelineStart = sourceStart;
  ccSaveUndo();
  const clip = {
    ...TL_STATE.defaultClipSettings,
    id: ccCreateClipId(),
    title: `Clip ${TL_STATE.clips.length + 1}`,
    hook: "",
    virality_score: 85
  };
  ccSetSourceRange(clip, sourceStart, sourceEnd);
  clip.timelineStartSec = timelineStart;
  TL_STATE.clips.push(clip);
  ccReflowTimeline();
  TL_STATE.activeClipIdx = TL_STATE.clips.findIndex(item => item.id === clip.id);
  TL_STATE.selectedClipIds = [clip.id];
  ccMarkDirty();
  toast("New clip added", "ok");
  ccRefreshTracks();
  ccRefreshInspector();
}

function ccAdjBound(type, delta) {
  const clip = TL_STATE.clips[TL_STATE.activeClipIdx];
  if (!clip) return;
  ccSaveUndo();
  const d = Number(delta);
  if (type === "start") {
    ccSetSourceRange(
      clip,
      Math.max(0, Math.min(ccSourceEnd(clip) - 3, ccSourceStart(clip) + d)),
      ccSourceEnd(clip)
    );
  } else {
    ccSetSourceRange(
      clip,
      ccSourceStart(clip),
      Math.max(ccSourceStart(clip) + 3, Math.min(TL_STATE.duration, ccSourceEnd(clip) + d))
    );
  }
  ccReflowTimeline();
  ccMarkDirty();
  ccSyncPreviewToClip();
  ccRefreshTracks();
  ccRefreshInspector();
}

function ccSetBoundToPlayhead(type) {
  const clip = TL_STATE.clips[TL_STATE.activeClipIdx];
  const v = document.getElementById("ccVideo");
  if (!clip || !v) return;
  ccSaveUndo();
  const t = v.currentTime;
  if (type === "start") {
    ccSetSourceRange(clip, Math.max(0, Math.min(ccSourceEnd(clip) - 3, t)), ccSourceEnd(clip));
  } else {
    ccSetSourceRange(clip, ccSourceStart(clip), Math.max(ccSourceStart(clip) + 3, Math.min(TL_STATE.duration, t)));
  }
  ccReflowTimeline();
  ccMarkDirty();
  ccSyncPreviewToClip();
  toast(`Clip ${type} set to ${fmtTimecode(t)}`, "ok");
  ccRefreshTracks();
  ccRefreshInspector();
}

function ccUpdateRenderProgress(job) {
  const progress = Math.max(0, Math.min(100, Number(job.progress) || 0));
  const fill = document.getElementById("ccRenderProgressFill");
  const value = document.getElementById("ccRenderProgressValue");
  const track = fill?.parentElement;
  const stage = document.getElementById("ccRenderStage");
  const detail = document.getElementById("ccRenderDetail");
  if (fill) fill.style.width = `${progress}%`;
  if (value) value.textContent = `${Math.round(progress)}%`;
  if (track) track.setAttribute("aria-valuenow", String(Math.round(progress)));
  if (stage) stage.textContent = job.stage || "Rendering";
  if (detail) detail.textContent = job.detail || "Working on your edited clips";
}

async function applyCapCutEdits(exportMode = TL_STATE.mode, selectedOnly = false) {
  const clipsToRender = selectedOnly
    ? TL_STATE.clips.filter(clip => TL_STATE.selectedClipIds.includes(clip.id))
    : TL_STATE.clips;
  if (!clipsToRender.length) {
    toast(selectedOnly ? "Select a clip to export" : "Please add at least 1 clip before rendering", "bad");
    return;
  }
  for (const clip of clipsToRender) {
    if (ccClipDuration(clip) < 3) {
      toast(`"${clip.title}" must be at least 3 seconds long`, "bad");
      ccSelectClip(TL_STATE.clips.indexOf(clip));
      return;
    }
  }
  if (exportMode === "sequence" && selectedOnly) {
    toast("Export the selected clip individually, or export the full sequence", "bad");
    return;
  }

  const overlay = document.getElementById("ccLoadingOverlay");
  if (overlay) overlay.style.display = "flex";
  const resultBox = document.getElementById("ccExportResult");
  if (resultBox) {
    resultBox.textContent = "";
    resultBox.classList.remove("visible");
  }

  try {
    ccUpdateRenderProgress({
      progress: 0,
      stage: "Saving edits",
      detail: "Saving the latest project changes before rendering."
    });
    if (!await ccSaveEditorProject(false, true)) {
      throw new Error("Your edits could not be saved, so rendering was not started. Please try Save again.");
    }

    const editorProject = buildEditorProject();
    const renderClips = exportMode === "sequence"
      ? ccCompactTimeline(clipsToRender)
      : clipsToRender.map(clip => ({ ...clip }));
    const accepted = await send(`/api/projects/${TL_STATE.projectId}/apply-timeline-edits/start`, {
      clips: renderClips,
      editor_project: editorProject,
      export_mode: exportMode,
      persist_clips: !selectedOnly
    });
    if (!accepted?.job_id) throw new Error("The server did not start a render job.");

    let job = await api(`/api/editor-render-jobs/${accepted.job_id}`);
    while (job.status !== "completed" && job.status !== "failed") {
      ccUpdateRenderProgress(job);
      await new Promise(resolve => setTimeout(resolve, 800));
      job = await api(`/api/editor-render-jobs/${accepted.job_id}`);
    }
    ccUpdateRenderProgress(job);

    if (job.status === "completed" && job.result?.status === "success") {
      const resultLinks = [];
      if (typeof job.result.sequence_url === "string" && job.result.sequence_url.startsWith("/media/")) {
        resultLinks.push(`<a href="${esc(job.result.sequence_url)}" download>Download sequence</a>`);
      }
      (job.result.clip_files || []).forEach((file, index) => {
        if (typeof file.url !== "string" || !file.url.startsWith("/media/")) return;
        resultLinks.push(`<a href="${esc(file.url)}" download>Clip ${index + 1}</a>`);
      });
      if (resultBox && resultLinks.length) {
        resultBox.innerHTML = `Ready: ${resultLinks.join(" · ")}`;
        resultBox.classList.add("visible");
      }
      if (!resultLinks.length) throw new Error("The render completed without returning downloadable files.");
      if (!selectedOnly && exportMode === "individual") {
        toast("All clips rendered successfully", "ok", "Studio Complete");
        await tick();
        const dlg = $("#timelinedlg");
        if (dlg) dlg.close();
        const v = document.getElementById("ccVideo");
        if (v) v.pause();
        render();
      } else {
        ccUpdateRenderProgress({
          progress: 100,
          stage: "Export complete",
          detail: exportMode === "sequence"
            ? "Your sequence and individual clips are ready to download."
            : "Your selected clip is ready to download."
        });
        toast(exportMode === "sequence" ? "Sequence export is ready" : "Selected clip is ready", "ok");
        if (!selectedOnly) await tick();
      }
    } else {
      throw new Error(job.error || "Failed to apply timeline edits");
    }
  } catch (err) {
    console.error("Apply CapCut Edits Error:", err);
    toast("Rendering error: " + (err.message || err), "bad");
  } finally {
    if (overlay) overlay.style.display = "none";
  }
}

/* ---- Undo/Redo ---- */
function ccRestoreHistory(serialized) {
  const snapshot = JSON.parse(serialized);
  TL_STATE.clips = Array.isArray(snapshot) ? snapshot : (snapshot.clips || []);
  if (!Array.isArray(snapshot)) {
    TL_STATE.tracks = snapshot.tracks || TL_STATE.tracks;
    TL_STATE.mode = snapshot.mode || TL_STATE.mode;
  }
  TL_STATE.activeClipIdx = Array.isArray(snapshot)
    ? Math.min(TL_STATE.activeClipIdx, Math.max(0, TL_STATE.clips.length - 1))
    : Math.max(0, TL_STATE.clips.findIndex(clip => clip.id === snapshot.activeClipId));
  TL_STATE.selectedClipIds = TL_STATE.clips[TL_STATE.activeClipIdx]
    ? [TL_STATE.clips[TL_STATE.activeClipIdx].id]
    : [];
  ccReflowTimeline();
  ccMarkDirty();
}

function ccUndo() {
  if (!TL_STATE._undoStack.length) { toast("Nothing to undo", "bad"); return; }
  if (TL_STATE.outputPreviewUrl || document.getElementById("ccExactPreviewBtn")?.disabled) {
    ccClearOutputPreview();
  }
  TL_STATE._redoStack.push(JSON.stringify({
    clips: TL_STATE.clips,
    tracks: TL_STATE.tracks,
    mode: TL_STATE.mode,
    activeClipId: TL_STATE.clips[TL_STATE.activeClipIdx]?.id
  }));
  ccRestoreHistory(TL_STATE._undoStack.pop());
  ccRefreshTracks();
  ccRefreshInspector();
  toast("Undo", "ok");
}

function ccRedo() {
  if (!TL_STATE._redoStack.length) { toast("Nothing to redo", "bad"); return; }
  if (TL_STATE.outputPreviewUrl || document.getElementById("ccExactPreviewBtn")?.disabled) {
    ccClearOutputPreview();
  }
  TL_STATE._undoStack.push(JSON.stringify({
    clips: TL_STATE.clips,
    tracks: TL_STATE.tracks,
    mode: TL_STATE.mode,
    activeClipId: TL_STATE.clips[TL_STATE.activeClipIdx]?.id
  }));
  ccRestoreHistory(TL_STATE._redoStack.pop());
  ccRefreshTracks();
  ccRefreshInspector();
  toast("Redo", "ok");
}

document.addEventListener("input", (e) => {
  if (e.target?.id === "jobq") { S.jq = e.target.value; drawJobs(); }
  if (e.target?.id === "ccProjectTitle") ccMarkDirty();
});

document.addEventListener("keydown", (e) => {
  const dlg = document.getElementById("timelinedlg");
  if (!dlg || !dlg.open) return;
  const tag = e.target?.tagName?.toLowerCase();
  const isTyping = tag === "input" || tag === "textarea" || e.target?.isContentEditable;
  if (isTyping) {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
      e.preventDefault();
      ccSaveEditorProject(true);
    }
    return;
  }

  if (e.code === "Space") {
    e.preventDefault();
    document.querySelector("[data-act='cc_playpause']")?.click();
  } else if (e.key === "Delete" || e.key === "Backspace") {
    e.preventDefault();
    ccDeleteActiveClip();
  } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
    e.preventDefault();
    e.shiftKey ? ccRedo() : ccUndo();
  } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "y") {
    e.preventDefault();
    ccRedo();
  } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
    e.preventDefault();
    ccSaveEditorProject(true);
  } else if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
    const v = document.getElementById("ccVideo");
    if (!v) return;
    e.preventDefault();
    const delta = e.shiftKey ? 5 : 1 / TL_STATE.fps;
    v.currentTime = Math.max(0, Math.min(TL_STATE.duration, v.currentTime + (e.key === "ArrowRight" ? delta : -delta)));
  } else if (e.key === "+" || e.key === "=") {
    e.preventDefault();
    ccSetZoom(TL_STATE.zoom * 1.25);
  } else if (e.key === "-") {
    e.preventDefault();
    ccSetZoom(TL_STATE.zoom / 1.25);
  }
});

/* ============================================================ Event Handlers */
document.addEventListener("click", async e => {
  $$("details.more-menu[open]").forEach(m => { if (!m.contains(e.target) || e.target.closest(".more-pop [data-act], .more-pop a")) m.open = false; });
  const b = e.target.closest("[data-act]");
  if (!b) return;
  const a = b.dataset.act, d = b.dataset;

  if (a === "go") { go(d.v, d.tab); return; }
  if (a.startsWith("qz-")) { quizAction(a, d, b, e); return; }
  if (a.startsWith("mt-")) { metaphorAction(a, d); return; }
  if (a === "jobfilter") { S.jf = d.f; if (S.view !== "library") go("library"); else drawJobs(); return; }
  if (a === "collapse") { $("#app").classList.toggle("mini"); return; }
  if (a === "menu") {
    const isOpen = $("#app").classList.toggle("open");
    $("#menuBtn")?.setAttribute("aria-expanded", String(isOpen));
    return;
  }
  if (a === "toggleopts") {
    const p = $(".composer-opts"), open = !p.classList.contains("open");
    p.classList.toggle("open", open);
    p.inert = !open;
    b.classList.toggle("on", open);
    b.setAttribute("aria-expanded", String(open));
    if (open) refreshComposerPreview(0);
    return;
  }
  if (a === "optpanel") {
    setComposerPanel(d.panel || "style");
    return;
  }
  if (a === "pickfile") { $("#file").click(); return; }
  if (a === "focusurl") {
    if (!$("#url")) go("overview");
    setTimeout(() => $("#url")?.focus(), 0);
    return;
  }
  if (a === "clearlink") {
    DRAFT.link = null; DRAFT.sourceProject = null; DRAFT.fetchError = "";
    drawAtt(); updateSourceActions(); return;
  }
  if (a === "clearfile") {
    DRAFT.file = null; DRAFT.sourceProject = null; DRAFT.fetchError = "";
    drawAtt(); updateSourceActions(); return;
  }
  if (a === "fetch_source") { fetchSourceForCustomEditing(); return; }
  if (a === "viral_scan") { runViralScan(); return; }
  if (a === "scan_toggle") {
    const i = Number(d.i);
    DRAFT.scanSel = b.checked ? [...new Set([...DRAFT.scanSel, i])] : DRAFT.scanSel.filter(x => x !== i);
    drawScanPanel();
    return;
  }
  if (a === "scan_pick") {
    DRAFT.scanSel = d.v === "none" ? [] : scanDefaultPick(DRAFT.scan.clips);
    drawScanPanel();
    return;
  }
  if (a === "pickmode") {
    DRAFT.pickMode = ["review", "notes"].includes(d.v) ? d.v : "ai";
    updateSourceActions();
    if (DRAFT.pickMode === "notes") $("#clipHints")?.focus();
    return;
  }
  if (a === "scan_create") { submitClipJob(b, true); return; }
  if (a === "selectworkflow") {
    DRAFT.workflowMode = d.workflow === "custom" ? "custom" : "auto";
    updateSourceActions();
    return;
  }
  if (a === "custom_clip") {
    if (DRAFT.sourceProject?.project_id) openTimelineEditor(DRAFT.sourceProject.project_id);
    return;
  }
  if (a === "previewclip") { openClipPreview(d.j, d.c); return; }
  if (a === "closeclippreview") { closeClipPreview(); return; }
  if (a === "clippreviewtoggle") {
    const video = $("#clipPreviewVideo");
    if (video) {
      if (video.paused) startClipPreviewPlayback(video);
      else video.pause();
    }
    return;
  }
  if (a === "openclip") { openClip(d.j, d.c); return; }
  if (a === "closedlg") { $("#clipdlg").close(); return; }
  if (a === "openeditor") { openTimelineEditor(d.j); return; }
  if (a === "closetimeline") {
    const dlg = $("#timelinedlg");
    if (dlg) dlg.close();
    const v = document.getElementById("ccVideo");
    if (v) v.pause();
    if (TL_STATE.outputPreviewUrl || document.getElementById("ccExactPreviewBtn")?.disabled) {
      ccClearOutputPreview();
    }
    if (TL_STATE.previewResizeObserver) {
      TL_STATE.previewResizeObserver.disconnect();
      TL_STATE.previewResizeObserver = null;
    }
    ccFlushPendingSave();
    return;
  }
  if (a === "cc_playpause") {
    if (TL_STATE.outputPreviewUrl || document.getElementById("ccExactPreviewBtn")?.disabled) {
      ccClearOutputPreview();
    }
    const v = document.getElementById("ccVideo");
    if (v) { if (v.paused) v.play(); else v.pause(); }
    return;
  }
  if (a === "cc_step") {
    if (TL_STATE.outputPreviewUrl || document.getElementById("ccExactPreviewBtn")?.disabled) {
      ccClearOutputPreview();
    }
    const v = document.getElementById("ccVideo");
    if (v) {
      v.currentTime = Math.max(0, Math.min(TL_STATE.duration, (v.currentTime || 0) + Number(d.sec || 0)));
    }
    return;
  }
  if (a === "cc_exact_preview") {
    ccRenderOutputPreview();
    return;
  }
  if (a === "cc_speed") {
    const rates = [0.5, 1, 1.5, 2];
    const rate = rates[(rates.indexOf(Number(d.rate || 1)) + 1) % rates.length];
    const v = document.getElementById("ccVideo");
    if (v) v.playbackRate = rate;
    b.dataset.rate = String(rate);
    b.textContent = `${rate}x`;
    b.setAttribute("aria-label", `Playback speed ${rate}x`);
    b.classList.toggle("active", rate !== 1);
    return;
  }
  if (a === "cc_loop") {
    TL_STATE.isLooping = !TL_STATE.isLooping;
    const v = document.getElementById("ccVideo");
    if (v) v.loop = TL_STATE.isLooping;
    b.classList.toggle("active", TL_STATE.isLooping);
    return;
  }
  if (a === "cc_mute") {
    TL_STATE.isMuted = !TL_STATE.isMuted;
    const v = document.getElementById("ccVideo");
    if (v) v.muted = TL_STATE.isMuted;
    b.classList.toggle("active", TL_STATE.isMuted);
    b.textContent = TL_STATE.isMuted ? "Unmute" : "Mute";
    ccMarkDirty();
    return;
  }
  if (a === "cc_tiktok_guides") {
    TL_STATE.showTikTokGuides = !TL_STATE.showTikTokGuides;
    const guides = document.getElementById("ccTikTokGuides");
    if (guides) guides.classList.toggle("active", TL_STATE.showTikTokGuides);
    b.classList.toggle("active", TL_STATE.showTikTokGuides);
    return;
  }
  if (a === "cc_zoom") {
    const direction = Math.sign(Number(d.delta || 0));
    ccSetZoom(TL_STATE.zoom * Math.pow(1.25, direction));
    return;
  }
  if (a === "cc_zoom_fit") {
    ccZoomToFit();
    return;
  }
  if (a === "cc_zoom_selection") {
    ccZoomToSelection();
    return;
  }
  if (a === "cc_dock") {
    TL_STATE.activeTab = d.tab;
    document.querySelectorAll(".cc-dock-btn").forEach(btn => btn.classList.toggle("active", btn.dataset.tab === d.tab));
    ccRefreshInspector();
    return;
  }
  if (a === "cc_mode") {
    if (TL_STATE.mode === d.mode) return;
    ccSaveUndo();
    TL_STATE.mode = d.mode === "sequence" ? "sequence" : "individual";
    ccMarkDirty();
    document.querySelectorAll(".cc-mode-switch [data-act='cc_mode']").forEach(button =>
      button.classList.toggle("active", button.dataset.mode === TL_STATE.mode)
    );
    const applyButton = document.querySelector(".cc-apply-btn");
    if (applyButton) applyButton.textContent = TL_STATE.mode === "sequence" ? "Export sequence" : "Export all clips";
    const selectedButton = document.querySelector(".cc-export-selected-btn");
    if (selectedButton) selectedButton.hidden = TL_STATE.mode === "sequence";
    ccRefreshTracks();
    return;
  }
  if (a === "cc_select_clip") {
    const idx = Number(d.idx);
    if (TL_STATE.suppressClickClipId && TL_STATE.clips[idx]?.id === TL_STATE.suppressClickClipId) {
      TL_STATE.suppressClickClipId = null;
      return;
    }
    ccSelectClip(idx, e.ctrlKey || e.metaKey);
    return;
  }
  if (a === "cc_del_clip") {
    e.stopPropagation();
    ccDeleteActiveClip();
    return;
  }
  if (a === "cc_add_clip") {
    ccAddClipAtPlayhead();
    return;
  }
  if (a === "cc_make_selection_clip") {
    ccMakeClipFromSelection();
    return;
  }
  if (a === "cc_set_bound_playhead") {
    ccSetBoundToPlayhead(d.type);
    return;
  }
  if (a === "cc_adj_bound") {
    ccAdjBound(d.type, d.delta);
    return;
  }
  if (a === "cc_apply") {
    applyCapCutEdits(TL_STATE.mode);
    return;
  }
  if (a === "cc_export_selected") {
    applyCapCutEdits("individual", true);
    return;
  }
  if (a === "cc_save") {
    ccSaveEditorProject(true);
    return;
  }
  if (a === "cc_undo") {
    ccUndo();
    return;
  }
  if (a === "cc_redo") {
    ccRedo();
    return;
  }
  if (a === "togglerecent") {
    const opening = b.getAttribute("aria-expanded") !== "true";
    localStorage.setItem("hl_recent_open", opening ? "1" : "0");
    render();
    if (opening) $("#ov")?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    return;
  }
  if (a === "togglejob") {
    S.jobOpen.set(d.j, b.getAttribute("aria-expanded") !== "true");
    drawJobs();
    return;
  }
  if (a === "togglebrief") {
    if (S.expandedBriefs.has(d.j)) S.expandedBriefs.delete(d.j);
    else S.expandedBriefs.add(d.j);
    drawJobs();
    return;
  }
  if (a === "settab") { e.preventDefault(); go("settings", d.k); return; }
  if (a === "togglesafezone") { $("#editorSafeZone")?.classList.toggle("on"); return; }
  if (a === "reseteditorpad") {
    const topS = $("#ed_pad_top"), topN = $("#ed_pad_top_num");
    const botS = $("#ed_pad_bottom"), botN = $("#ed_pad_bottom_num");
    if (topS) topS.value = 0;
    if (topN) topN.value = 0;
    if (botS) botS.value = 0;
    if (botN) botN.value = 0;
    updateEditorPaddingPreview(0, 0);
    toast("Safe area padding reset to 0%", "ok");
    return;
  }
  if (a === "resetcomposerpad") {
    const topS = $("#o_pad_top"), topN = $("#o_pad_top_num");
    const botS = $("#o_pad_bottom"), botN = $("#o_pad_bottom_num");
    if (topS) topS.value = 0;
    if (topN) topN.value = 0;
    if (botS) botS.value = 0;
    if (botN) botN.value = 0;
    updateComposerPaddingPreview(0, 0);
    toast("Safe area padding reset to 0%", "ok");
    return;
  }
  if (a === "setcomposerpad") {
    const top = Number(d.top || 0);
    const bot = Number(d.bottom || 0);
    const topS = $("#o_pad_top"), topN = $("#o_pad_top_num");
    const botS = $("#o_pad_bottom"), botN = $("#o_pad_bottom_num");
    if (topS) topS.value = top;
    if (topN) topN.value = top;
    if (botS) botS.value = bot;
    if (botN) botN.value = bot;
    updateComposerPaddingPreview(top, bot);
    return;
  }
  if (a === "seteditorpad") {
    const top = Number(d.top || 0);
    const bot = Number(d.bottom || 0);
    const topS = $("#ed_pad_top"), topN = $("#ed_pad_top_num");
    const botS = $("#ed_pad_bottom"), botN = $("#ed_pad_bottom_num");
    if (topS) topS.value = top;
    if (topN) topN.value = top;
    if (botS) botS.value = bot;
    if (botN) botN.value = bot;
    updateEditorPaddingPreview(top, bot);
    return;
  }
  if (a === "togglecomposertiktok") {
    const overlayOn = $("#composerTikTokOverlay")?.classList.toggle("on");
    b.setAttribute("aria-pressed", String(Boolean(overlayOn)));
    return;
  }
  if (a === "opencaptionpreview") {
    openCaptionPreview();
    return;
  }
  if (a === "closecaptionpreview") {
    $("#captionPreviewDlg")?.close();
    return;
  }
  if (a === "captionpreviewplay") {
    playCaptionPreview();
    return;
  }
  if (a === "captionpreviewstop") {
    stopCaptionPreview();
    return;
  }
  if (a === "pitchpreview") {
    if (pitchAudio) { pitchAudio.pause(); pitchAudio = null; }
    const preset = d.orig ? "none" : ($("#" + d.for)?.value || "none");
    const start = d.for === "ed_pitch" ? Number($("#ed_start")?.value || 0)
      : d.for === "ccVoicePitch" ? Number(TL_STATE.clips[TL_STATE.activeClipIdx]?.start || 0) : 0;
    const q = new URLSearchParams({ preset, start, source: d.src || "" });
    const label = b.textContent;
    b.disabled = true;
    b.textContent = "Loading…";
    pitchAudio = new Audio(`/api/voice/preview?${q}`);
    const reset = () => { b.disabled = false; b.textContent = label; };
    pitchAudio.addEventListener("playing", reset, { once: true });
    pitchAudio.addEventListener("error", () => { reset(); toast("Voice preview failed.", "bad"); }, { once: true });
    pitchAudio.play().catch(reset);
    return;
  }
  if (a === "rendercomposerframe") { refreshComposerPreview(0, true); return; }
  if (a === "capreset") {
    $$("[data-cap-ov]").forEach(el => { el.value = el.defaultValue; delete el.dataset.set; });
    updateComposerCaptionPreview();
    refreshComposerPreview(0);
    return;
  }
  if (a === "tktoggle") {
    const on = $(d.t)?.classList.toggle(d.c);
    b.setAttribute("aria-pressed", String(Boolean(on)));
    return;
  }
  if (a === "rendereditorframe") {
    b.disabled = true;
    setStageLoading(true, "Sampling FFmpeg Layout Frame...", "Exact 1080x1920 Snapshot");
    try {
      toast("Rendering exact 1080x1920 layout preview frame for this clip...", "loading", "Rendering Preview");
      const topPad = Number($("#ed_pad_top")?.value || 0);
      const botPad = Number($("#ed_pad_bottom")?.value || 0);
      const layout = $("#ed_layout")?.value || "speaker_focus";
      const hook = $("#ed_hook")?.value?.trim() || "";
      const bg = $("#ed_canvas_bg")?.value || "solid_black";
      const style = $("#ed_style")?.value || "hormozi";
      const topCaptionStyle = $("#ed_top_caption_style")?.value || "editorial_glass";
      const start = Number($("#ed_start")?.value || 0);

      const url = `/api/preview/layout_frame?source=${encodeURIComponent(D.jid)}&time_sec=${start}&layout=${encodeURIComponent(layout)}&top_padding=${topPad}&bottom_padding=${botPad}&canvas_bg=${encodeURIComponent(bg)}&banner_text=${encodeURIComponent(hook)}&subtitle_style=${encodeURIComponent(style)}&top_caption_style=${encodeURIComponent(topCaptionStyle)}&t=${Date.now()}`;

      let prevImg = $("#editorPreviewImg");
      if (!prevImg) {
        prevImg = document.createElement("img");
        prevImg.id = "editorPreviewImg";
        prevImg.style.cssText = "position:absolute;inset:0;width:100%;height:100%;object-fit:cover;z-index:3";
        $("#stageCanvasFrame")?.appendChild(prevImg);
      }
      prevImg.src = url;
      prevImg.style.display = "block";
      toast("Exact layout snapshot rendered!", "ok", "Snapshot Ready");
    } catch (err) {
      toast("Could not render frame: " + err.message, "bad", "Preview Error");
    } finally {
      b.disabled = false;
      setStageLoading(false);
    }
    return;
  }
  if (a === "delclip") {
    if (!await ask("Delete this clip?", "The clip file and subtitles will be removed.", "Delete clip", true)) return;
    await api(`/api/jobs/${d.j}/clips/${encodeURIComponent(d.c)}`, { method: "DELETE" });
    toast("Clip deleted", "ok");
    tick();
    return;
  }
  if (a === "deljob") {
    if (!await ask("Delete this project?", "All clips from this video will be removed.", "Delete project", true)) return;
    await api(`/api/jobs/${d.j}`, { method: "DELETE" });
    toast("Project deleted", "ok");
    tick();
    return;
  }
  if (a === "switchcardthumb") {
    const card = b.closest(".clip");
    if (card) {
      const img = card.querySelector(".shot img");
      if (img && d.src) {
        img.src = d.src;
      }
      card.querySelectorAll(".thumb-pill-btn").forEach(btn => {
        btn.classList.toggle("active", btn === b);
      });
      const dlLink = card.querySelector(".card-thumb-dl");
      if (dlLink && d.src) {
        dlLink.href = d.src;
        if (d.cov) dlLink.download = d.cov.split('/').pop();
      }
    }
    return;
  }
  if (a === "setdefaultcover") {
    const cid = d.c || D.cid;
    const cov = d.cov;
    const src = d.src;
    if (!cid || !cov) return;
    b.disabled = true;
    try {
      toast("Updating active TikTok cover...", "loading", "Cover Studio");
      const res = await send(`/api/clips/${cid}/set-cover`, { cover: cov });
      if (res && res.status === "success") {
        toast("✨ Active cover thumbnail set!", "ok", "Cover Updated");
        for (const job of S.jobs) {
          const cl = (job.clips || []).find(x => x.id === cid);
          if (cl) {
            cl.cover = cov;
          }
        }
        const stageImg = $("#editorThumbImg");
        if (stageImg && src) stageImg.src = src;
        const thumbBtn = $("#ed_thumb_btn");
        if (thumbBtn && src) {
          thumbBtn.href = src;
          thumbBtn.download = cov.split('/').pop();
        }
        const cardImg = document.querySelector(`button[data-c="${cid}"] img`);
        if (cardImg && src) cardImg.src = src;
        const card = cardImg?.closest(".clip");
        if (card) {
          card.querySelectorAll(".thumb-pill-btn").forEach(btn => {
            btn.classList.toggle("active", btn.dataset.cov === cov);
          });
          const dlLink = card.querySelector(".card-thumb-dl");
          if (dlLink && src) {
            dlLink.href = src;
            dlLink.download = cov.split('/').pop();
          }
        }
        const pane = $("#pane_modaltab_cover");
        if (pane) {
          pane.querySelectorAll(".cover-card-box").forEach(box => {
            const btn = box.querySelector('[data-act="setdefaultcover"]');
            const isActive = btn && btn.dataset.cov === cov;
            box.classList.toggle("is-active-cover", isActive);
            let pill = box.querySelector(".active-cover-pill");
            if (isActive) {
              if (!pill) {
                pill = document.createElement("span");
                pill.className = "active-cover-pill";
                pill.textContent = "✓ ACTIVE";
                box.querySelector(".cover-card-preview")?.appendChild(pill);
              }
            } else if (pill) {
              pill.remove();
            }
            if (btn) {
              btn.className = `btn sm ${isActive ? 'ghost disabled' : 'primary-soft'}`;
              btn.textContent = isActive ? '✓ Active' : 'Set Active';
            }
          });
        }
      }
    } catch (err) {
      toast("Error setting cover: " + (err.message || err), "bad", "Cover Studio");
    } finally {
      b.disabled = false;
    }
    return;
  }
  if (a === "dlall") {
    const ids = (S.jobs.find(x => x.id === d.j)?.clips || []).map(c => d.j + "." + c.id);
    window.location.href = "/api/clips.zip?ids=" + encodeURIComponent(ids.join(","));
    toast("Preparing ZIP archive with clips & docs file...", "ok");
    return;
  }
  if (a === "selclear") { S.sel.clear(); render(); return; }
  if (a === "selall") {
    S.jobs.forEach(j => {
      S.sel.add("j:" + j.id);
      (j.clips || []).forEach(c => S.sel.add(`c:${j.id}:${c.id}`));
    });
    render();
    return;
  }
  if (a === "seldl") {
    const clipIds = [];
    for (const key of S.sel) {
      const p = key.split(":");
      if (p[0] === "c") {
        clipIds.push(`${p[1]}.${p[2]}`);
      } else if (p[0] === "j") {
        const job = S.jobs.find(x => x.id === p[1]);
        if (job && job.clips) {
          job.clips.forEach(c => clipIds.push(`${job.id}.${c.id}`));
        }
      }
    }
    if (!clipIds.length) { toast("No clips selected", "bad"); return; }
    window.location.href = "/api/clips.zip?ids=" + encodeURIComponent(clipIds.join(","));
    toast(`Downloading ${clipIds.length} clips ZIP...`, "ok");
    return;
  }
  if (a === "seldel") {
    if (!await ask("Delete selected items?", "This action cannot be undone.", "Delete", true)) return;
    for (const key of [...S.sel]) {
      const p = key.split(":");
      if (p[0] === "j") await api(`/api/jobs/${p[1]}`, { method: "DELETE" });
      else if (p[0] === "c") await api(`/api/jobs/${p[1]}/clips/${p[2]}`, { method: "DELETE" });
    }
    S.sel.clear();
    toast("Selected items deleted", "ok");
    tick();
    return;
  }
  if (a === "opengdrivetab") {
    go("settings", "gdrive");
    drawSettings();
    return;
  }
  if (a === "connectgdrive") {
    const cid = $("#gd_client_id")?.value?.trim() || "";
    const sec = $("#gd_client_secret")?.value?.trim() || "";
    const folder = $("#gd_folder")?.value?.trim() || "ClipForge Clips";
    b.disabled = true;
    try {
      toast("Saving Google Drive settings...", "ok");
      const cfgRes = await send("/api/gdrive/configure", {
        client_id: cid,
        client_secret: sec,
        folder_name: folder
      });
      if (cfgRes?.auth_url) {
        toast("Opening Google authentication...", "ok");
        window.open(cfgRes.auth_url, "gdrive_auth", "width=560,height=680");
        const pollTimer = setInterval(async () => {
          try {
            const st = await api("/api/gdrive/status");
            if (st && st.connected) {
              clearInterval(pollTimer);
              S.gdrive = st;
              toast("⚡ Google Drive connected successfully! Ready to sync clips to your phone.", "ok");
              drawSettings();
              rTopBar();
            }
          } catch {}
        }, 1800);
        setTimeout(() => clearInterval(pollTimer), 120000);
      } else {
        toast("Please provide both Google OAuth Client ID and Secret to connect.", "bad");
      }
    } catch (err) {
      toast(err.message, "bad");
    } finally {
      b.disabled = false;
    }
    return;
  }
  if (a === "disconnectgdrive") {
    if (!await ask("Disconnect Google Drive?", "Cloud syncing will be paused until you reconnect.", "Disconnect", true)) return;
    b.disabled = true;
    try {
      await api("/api/gdrive/disconnect", { method: "POST" });
      S.gdrive = { connected: false, email: "", folder_name: "ClipForge Clips", has_credentials: false };
      toast("Google Drive disconnected.", "ok");
      drawSettings();
      rTopBar();
    } catch (err) {
      toast(err.message, "bad");
    } finally {
      b.disabled = false;
    }
    return;
  }
  if (a === "uploadgdrive") {
    b.disabled = true;
    try {
      const st = await api("/api/gdrive/status");
      S.gdrive = st || S.gdrive;
      if (!st || !st.connected) {
        if (await ask("Connect Google Drive", "Google Drive is not connected yet. Connect it now to upload clips directly to your phone for TikTok?", "Connect Drive")) {
          go("settings", "gdrive");
          drawSettings();
        }
        return;
      }
      toast(`Uploading clip to Google Drive (${st.folder_name || "ClipForge Clips"})...`, "ok");
      const res = await send("/api/gdrive/upload", { cid: d.c, jid: d.j, clip_id: d.c });
      if (res && res.status === "success" && res.results?.[0]) {
        const item = res.results[0];
        toast(`✅ Uploaded "${item.title}" to Google Drive (${res.folder_name})! Ready on your phone for TikTok.`, "ok");
      } else {
        throw new Error(res?.results?.[0]?.error || "Upload failed. Check server logs.");
      }
    } catch (err) {
      toast("Drive upload: " + err.message, "bad");
    } finally {
      b.disabled = false;
    }
    return;
  }
  if (a === "selgdrive") {
    b.disabled = true;
    try {
      const st = await api("/api/gdrive/status");
      S.gdrive = st || S.gdrive;
      if (!st || !st.connected) {
        if (await ask("Connect Google Drive", "Connect Google Drive to upload your selected clips to your mobile phone for TikTok.", "Connect Drive")) {
          go("settings", "gdrive");
          drawSettings();
        }
        return;
      }
      const clipIds = [];
      for (const key of S.sel) {
        const p = key.split(":");
        if (p[0] === "c") clipIds.push(p[2]);
        else if (p[0] === "j") {
          const j = S.jobs.find(x => x.id === p[1]);
          if (j && j.clips) clipIds.push(...j.clips.map(c => c.id));
        }
      }
      if (!clipIds.length) {
        toast("No clips selected to upload.", "bad");
        return;
      }
      toast(`Uploading ${clipIds.length} clips to Google Drive (${st.folder_name})...`, "ok");
      const res = await send("/api/gdrive/upload", { clip_ids: clipIds });
      if (res && res.uploaded_count > 0) {
        toast(`✅ Uploaded ${res.uploaded_count} clips to Google Drive (${res.folder_name})! Ready on your phone for TikTok.`, "ok");
      } else {
        throw new Error(res?.results?.[0]?.error || "Upload failed for selected clips.");
      }
    } catch (err) {
      toast("Drive batch upload: " + err.message, "bad");
    } finally {
      b.disabled = false;
    }
    return;
  }
  if (a === "cliptopic") {
    const card = b.closest(".chapter-card");
    const originalHtml = b.innerHTML;
    b.disabled = true;
    b.textContent = "Queueing…";
    let latestProgress = 0;
    updateChapterExtractProgress(card, {
      progress: 0,
      stage: "Saving chapter job",
      detail: "Preparing this topic chapter for extraction"
    });
    try {
      toast("Extracting the topic chapter into a vertical clip…", "loading", "Chapter Clip");
      const accepted = await send("/api/clips/custom-extract/start", {
        project_id: d.j,
        start_sec: Number(d.start),
        end_sec: Number(d.end),
        title: d.title,
        subtitle_style: "hormozi",
        layout_mode: "speaker_focus"
      });
      if (!accepted?.job_id) throw new Error("The server did not start chapter extraction.");

      let job = await api(`/api/render-jobs/${accepted.job_id}`);
      while (job.status !== "completed" && job.status !== "failed") {
        latestProgress = Number(job.progress) || latestProgress;
        updateChapterExtractProgress(card, job);
        await new Promise(resolve => setTimeout(resolve, 800));
        job = await api(`/api/render-jobs/${accepted.job_id}`);
      }
      latestProgress = Number(job.progress) || latestProgress;
      updateChapterExtractProgress(card, job);
      if (job.status !== "completed" || job.result?.status !== "success") {
        throw new Error(job.error || "Chapter extraction failed");
      }

      toast("Chapter clip extracted successfully!", "ok");
      await tick();
    } catch (err) {
      updateChapterExtractProgress(card, {
        progress: latestProgress,
        stage: "Extraction failed",
        detail: err.message || "Unable to create the chapter clip"
      });
      toast(`Chapter clip failed: ${err.message || err}`, "bad");
    } finally {
      b.innerHTML = originalHtml;
      b.disabled = false;
    }
    return;
  }
  if (a === "settopspace") {
    const val = Number(d.val || 450);
    const inp = $("#o_top_space");
    if (inp) inp.value = val;
    const lbl = $("#o_top_space_val");
    if (lbl) lbl.textContent = `${val}px Top Spacing`;
    return;
  }
  if (a === "aihooks") {
    b.disabled = true;
    try {
      toast("Generating 95+ humanized clip titles with AI...", "ok");
      const transcript = (D.activeWords || []).map(w => w.word).join(" ") || c?.full_transcript || "";
      const res = await send("/api/ai/generate-hooks", {
        transcript: transcript,
        topic: $("#ed_title")?.value || c?.topic || $("#ed_hook")?.value || "",
        hook: $("#ed_hook")?.value || c?.hook || "",
        clip_id: D.cid,
        project_id: D.jid
      });
      const panel = $("#ai_hooks_panel");
      if (panel && Array.isArray(res.hooks) && res.hooks.length) {
        const srcBadge = res.source === "gemini"
          ? `Gemini (${res.model || "Online"})`
          : (res.source === "ollama" ? `Ollama (${res.model || "Local AI"})` : "Topic Fallback");
        const sourceNote = res.source === "heuristic"
          ? "Topic-based suggestions; AI generation is currently unavailable."
          : `Analyzed full clip & video transcript via ${srcBadge}.`;
        const detailsHtml = Array.isArray(res.key_details) && res.key_details.length
          ? `<div style="margin:6px 0 8px;padding:7px 10px;border-radius:8px;background:rgba(255,255,255,0.04);font-size:11px;color:var(--strong-text)"><b>AI Transcript Analysis:</b> ${esc(res.analysis_summary || res.key_details.slice(0, 2).join(" • "))}</div>`
          : (res.analysis_summary ? `<div style="margin:6px 0 8px;padding:7px 10px;border-radius:8px;background:rgba(255,255,255,0.04);font-size:11px;color:var(--strong-text)"><b>AI Summary:</b> ${esc(res.analysis_summary)}</div>` : "");
        panel.style.display = "block";
        panel.innerHTML = `
          <div class="clip-hook-suggestions-head">
            <div>
              <strong>Choose an AI explanatory top caption (95+)</strong>
              <small>${esc(sourceNote)}</small>
            </div>
            <button type="button" class="btn sm ghost" data-act="closehookideas" aria-label="Close caption ideas">✕</button>
          </div>
          ${detailsHtml}
          <div class="clip-hook-suggestions-list">
            ${res.hooks.map((h, idx) => `
              <button type="button" class="clip-hook-suggestion" data-act="pickhook" data-hook="${esc(h.hook)}">
                <span class="clip-hook-suggestion-type">${esc(h.type || "Hook")}${h.score ? ` · ${esc(String(h.score))}/100` : ""}${idx === 0 ? " ★ Best" : ""}</span>
                <span class="clip-hook-suggestion-text">${esc(h.hook)}</span>
              </button>
            `).join("")}
          </div>
          ${res.warning ? `<p class="clip-hook-warning">${esc(res.warning)}</p>` : ""}
        `;
        toast(`${res.hooks.length} humanized caption ideas ready.`, "ok");
      } else {
        throw new Error("No caption ideas were returned.");
      }
    } catch (err) {
      toast(err.message, "bad");
    } finally {
      b.disabled = false;
    }
    return;
  }
  if (a === "pickhook") {
    const hk = d.hook;
    if (hk) {
      $("#ed_hook").value = hk;
      updateClipHookCount();
      $("#ai_hooks_panel").style.display = "none";
      toast("Caption applied to this clip. Render to preview it.", "ok");
    }
    return;
  }
  if (a === "closehookideas") {
    const panel = $("#ai_hooks_panel");
    if (panel) panel.style.display = "none";
    return;
  }
  if (a === "aitranslate") {
    b.disabled = true;
    try {
      toast("Translating subtitles with local AI...", "ok");
      const transcript = (D.activeWords || []).map(w => w.word).join(" ");
      const res = await send("/api/ai/translate", {
        transcript: transcript,
        target_lang: "es",
        clip_id: D.cid
      });
      const panel = $("#ai_hooks_panel");
      if (panel && res.translated_text) {
        panel.style.display = "block";
        panel.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
            <span style="font-size:12px;font-weight:700">🌐 AI Multilingual Translation (${esc(res.language)})</span>
            <button type="button" class="btn sm ghost" onclick="document.getElementById('ai_hooks_panel').style.display='none'">✕</button>
          </div>
          <p style="font-size:12px;color:var(--text);margin-bottom:8px">${esc(res.translated_text)}</p>
          <div style="display:flex;gap:6px">
            <button type="button" class="btn sm primary" data-act="applytranshook" data-thook="${esc(res.suggested_title || res.translated_text.slice(0,35))}">Use As Hook</button>
          </div>
        `;
        toast(`Translated to ${res.language}!`, "ok");
      }
    } catch (err) {
      toast(err.message, "bad");
    } finally {
      b.disabled = false;
    }
    return;
  }
  if (a === "applytranshook") {
    $("#ed_hook").value = d.thook;
    updateClipHookCount();
    $("#ai_hooks_panel").style.display = "none";
    toast("Applied multilingual hook!", "ok");
    return;
  }
  if (a === "aibroll") {
    b.disabled = true;
    try {
      toast("Scanning transcript for visual & SFX cues...", "ok");
      const transcript = (D.activeWords || []).map(w => w.word).join(" ");
      const res = await send("/api/ai/b-roll", { transcript: transcript });
      const panel = $("#ai_hooks_panel");
      if (panel && res.suggestions) {
        panel.style.display = "block";
        panel.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
            <span style="font-size:12px;font-weight:700">🎬 Recommended Visual B-Roll & SFX</span>
            <button type="button" class="btn sm ghost" onclick="document.getElementById('ai_hooks_panel').style.display='none'">✕</button>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px">
            ${res.suggestions.map(s => `
              <div style="font-size:11.5px;background:#fff;padding:6px 8px;border-radius:6px;border:1px solid var(--line-2)">
                <b>${esc(s.b_roll_suggestion)}</b> · <span style="color:var(--brand-text)">${esc(s.sfx_cue)}</span>
              </div>
            `).join("")}
          </div>
        `;
        toast("Found B-Roll retention cues!", "ok");
      }
    } catch (err) {
      toast(err.message, "bad");
    } finally {
      b.disabled = false;
    }
    return;
  }
  if (a === "applywordedit") {
    const idx = D.selectedWordIdx;
    const inp = $("#inspect_word_input");
    if (idx !== null && inp && D.activeWords && D.activeWords[idx]) {
      const newText = inp.value.trim();
      if (newText) {
        D.activeWords[idx].word = newText;
        const chip = $(`#karaokeChips .word-chip[data-idx="${idx}"]`);
        if (chip) chip.textContent = newText;
        $("#inspect_word_label").textContent = newText;
        toast("Word text updated in subtitles", "ok");
      }
    }
    return;
  }
  if (a === "tagwordcolor") {
    const idx = D.selectedWordIdx;
    const color = d.color;
    if (idx !== null && D.activeWords && D.activeWords[idx]) {
      D.activeWords[idx].color = (color === "none") ? null : color;
      const chip = $(`#karaokeChips .word-chip[data-idx="${idx}"]`);
      if (chip) {
        chip.className = `word-chip active ${color !== "none" ? "hl-" + color : ""}`;
      }
      toast(`Word tagged with ${color} highlight`, "ok");
    }
    return;
  }
  if (a === "setwordstart") {
    const idx = D.selectedWordIdx;
    if (idx !== null && D.activeWords && D.activeWords[idx]) {
      const st = D.activeWords[idx].start;
      $("#ed_start").value = st;
      toast(`Clip start trimmed to ${st.toFixed(1)}s`, "ok");
    }
    return;
  }
  if (a === "setwordend") {
    const idx = D.selectedWordIdx;
    if (idx !== null && D.activeWords && D.activeWords[idx]) {
      const en = D.activeWords[idx].end;
      $("#ed_end").value = en;
      toast(`Clip end trimmed to ${en.toFixed(1)}s`, "ok");
    }
    return;
  }
  if (a === "switchstagemode") {
    const mode = d.mode;
    const v = $("#editorVideo");
    const ts = $("#thumbStudioStage");
    const tc = $("#thumbStudioControls");
    const vc = $("#videoControlsSection");
    const bV = $("#btn_stage_video");
    const bT = $("#btn_stage_thumb");
    const safeZone = $("#editorSafeZone");
    const padTop = $("#previewPadTop");
    const padBot = $("#previewPadBottom");

    if (mode === "thumb") {
      if (v) { v.pause(); v.style.display = "none"; }
      if (safeZone) safeZone.style.display = "none";
      if (padTop) padTop.style.display = "none";
      if (padBot) padBot.style.display = "none";
      if (ts) ts.style.display = "flex";
      if (tc) tc.style.display = "block";
      if (vc) vc.style.display = "none";
      if (bV) bV.classList.remove("active");
      if (bT) bT.classList.add("active");
    } else {
      if (v) v.style.display = "block";
      if (ts) ts.style.display = "none";
      if (tc) tc.style.display = "none";
      if (vc) vc.style.display = "block";
      if (bV) bV.classList.add("active");
      if (bT) bT.classList.remove("active");
    }
    return;
  }
  if (a === "togglettguide") {
    const gg = $("#ttGridGuide");
    const mo = $("#ttMockOverlay");
    if (gg && mo) {
      const isVisible = gg.style.display !== "none";
      gg.style.display = isVisible ? "none" : "flex";
      mo.style.display = isVisible ? "none" : "flex";
      toast(isVisible ? "TikTok 3:4 profile grid & UI hidden" : "TikTok 3:4 profile grid & UI visible", "ok");
    }
    return;
  }
  if (a === "setthumbstyle") {
    D.thumbStyle = d.style;
    document.querySelectorAll(".thumb-style-pill, .thumb-style-card").forEach(p => {
      p.classList.toggle("on", p.getAttribute("data-style") === d.style);
    });
    toast(`Layout style set to ${d.style.replace(/_/g, ' ').toUpperCase()}`, "ok");
    return;
  }
  if (a === "setthumbconcept") {
    D.thumbConcept = d.concept;
    document.querySelectorAll(".thumb-concept-pill").forEach(p => {
      p.classList.toggle("on", p.getAttribute("data-concept") === d.concept);
    });
    toast(`Infographic visual set to ${d.concept.replace(/_/g, ' ').toUpperCase()}`, "ok");
    return;
  }
  if (a === "setthumbcolor") {
    D.thumbColor = d.color;
    document.querySelectorAll(".color-swatch-btn").forEach(s => {
      s.classList.toggle("on", s.getAttribute("data-color") === d.color);
    });
    const lbl = $("#thumb_color_label");
    if (lbl) {
      lbl.textContent = d.name || d.color;
      lbl.style.color = d.color;
    }
    toast(`Accent color set to ${d.name || d.color}`, "ok");
    return;
  }
  if (a === "setthumbarch") {
    D.thumbArch = d.arch;
    D.thumbCopySource = "";
    D.thumbCopyModel = "";
    D.thumbCopyWarning = "";
    document.querySelectorAll(".hook-arch-pill").forEach(p => {
      p.classList.toggle("on", p.getAttribute("data-arch") === d.arch);
    });
    toast(`Selected ${d.arch}. Use AI Hook Ideas for a transcript-grounded suggestion, or write your own.`, "ok");
    return;
  }
  if (a === "aithumbhooks") {
    b.disabled = true;
    try {
      toast("Querying AI for 4 viral TikTok thumbnail hook archetypes...", "ok");
      const cid = d.c || D.cid;
      const res = await send(`/api/clips/${cid}/thumbnail/generate-hooks`, {
        topic: $("#ed_title")?.value || $("#ed_hook")?.value || "",
        hook: $("#ed_desc")?.value || $("#ed_hook")?.value || "",
        transcript: c?.full_transcript || c?.transcript || ""
      });
      const panel = $("#ai_thumb_hooks_panel");
      if (panel && res.hooks && res.hooks.length) {
        panel.style.display = "block";
        panel.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
            <span style="font-size:12px;font-weight:700;color:var(--brand-text)">⚡ Transcript-Aware Psychological Hooks</span>
            <button type="button" class="btn sm ghost" onclick="document.getElementById('ai_thumb_hooks_panel').style.display='none'">✕</button>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px">
            ${res.hooks.map(h => {
              const srcLabel = h.generation_source === "gemini" ? "Gemini Online 🌐" : (h.generation_source === "ollama" ? (h.model || "Local Ollama 🖥️") : "Safe fallback");
              return `
                <button type="button" class="btn sm ghost" data-act="applythumbhook"
                  data-arch="${esc(h.archetype || 'curiosity')}"
                  data-cat="${esc(h.category || '')}"
                  data-hl1="${esc(h.headline_1 || '')}"
                  data-hl2="${esc(h.headline_2 || '')}"
                  data-sub="${esc(h.subheadline || '')}"
                  data-contra="${esc(h.contradiction_banner || 'NORMAL ≠ HEALTHY')}"
                  data-urgency="${esc(h.urgency_badge || 'WATCH BEFORE YOUR NEXT APPT')}"
                  data-color="${esc(h.accent_color || '#FFE600')}"
                  data-source="${esc(h.generation_source || res.source || '')}"
                  data-model="${esc(h.model || res.model || '')}"
                  data-warning="${esc(h.generation_warning || '')}"
                  style="justify-content:flex-start;text-align:left;font-size:11.5px;padding:8px 10px;background:#1A1D1B;border:1px solid rgba(255,255,255,0.12);border-radius:6px;flex-direction:column;align-items:flex-start;gap:3px">
                  <div style="display:flex;justify-content:space-between;width:100%">
                    <span style="font-size:10px;font-weight:800;color:var(--brand-text)">${esc(h.label || h.archetype)}</span>
                    <span style="font-size:9.5px;color:var(--soft-text)">[Click to apply · ${esc(srcLabel)}]</span>
                  </div>
                  <div style="font-size:13px;font-weight:900;color:var(--strong-text)">${esc(h.headline_1)} <span style="color:${esc(h.accent_color || '#FFE600')}">${esc(h.headline_2)}</span></div>
                  <div style="display:flex;gap:8px;font-size:10.5px;flex-wrap:wrap">
                    <span style="color:#FFE600;background:rgba(255,230,0,0.12);padding:1px 6px;border-radius:4px">⚡ ${esc(h.contradiction_banner || 'NORMAL ≠ HEALTHY')}</span>
                    ${h.urgency_badge ? `<span style="color:#FF6B6B;background:rgba(255,59,48,0.12);padding:1px 6px;border-radius:4px">⏱️ ${esc(h.urgency_badge)}</span>` : ''}
                  </div>
                </button>
              `;
            }).join("")}
          </div>
        `;
        toast(
          res.source === "gemini"
            ? `Viral copy generated by Google Gemini Online 🌐.${res.warning ? ` ${res.warning}` : ""} Review and click to apply.`
            : res.source === "ollama"
              ? `Copy generated by ${res.model || "local Ollama 🖥️"}.${res.warning ? ` ${res.warning}` : ""} Review and click to apply.`
              : `Showing safe fallback copy. ${res.warning || ""}`,
          "ok"
        );
      }
    } catch(err) {
      toast("Error generating thumbnail hooks: " + (err.message || err), "bad");
    } finally {
      b.disabled = false;
    }
    return;
  }
  if (a === "applythumbhook") {
    D.thumbArch = d.arch || D.thumbArch || "curiosity";
    document.querySelectorAll(".hook-arch-pill").forEach(p => {
      p.classList.toggle("on", p.getAttribute("data-arch") === D.thumbArch);
    });
    if (d.color) {
      D.thumbColor = d.color;
      document.querySelectorAll(".color-swatch-btn").forEach(s => {
        s.classList.toggle("on", s.getAttribute("data-color") === d.color);
      });
      const colorLabel = $("#thumb_color_label");
      if (colorLabel) colorLabel.style.color = d.color;
    }
    if ($("#ed_thumb_cat")) $("#ed_thumb_cat").value = d.cat || "";
    if ($("#ed_thumb_hl1")) $("#ed_thumb_hl1").value = d.hl1 || "";
    if ($("#ed_thumb_hl2")) $("#ed_thumb_hl2").value = d.hl2 || "";
    if ($("#ed_thumb_sub")) $("#ed_thumb_sub").value = d.sub || "";
    if ($("#ed_thumb_contra")) $("#ed_thumb_contra").value = d.contra || "";
    if ($("#ed_thumb_urgency")) $("#ed_thumb_urgency").value = d.urgency || "";
    D.thumbContra = d.contra || "";
    D.thumbUrgency = d.urgency || "";
    D.thumbCopySource = d.source || "";
    D.thumbCopyModel = d.model || "";
    D.thumbCopyWarning = d.warning || "";
    const p = $("#ai_thumb_hooks_panel");
    if (p) p.style.display = "none";
    toast("Psychological hook loaded! Click 'Render Cover' to apply.", "ok");
    return;
  }
  if (a === "grabthumbframe") {
    D.thumbSec = Number($("#ed_thumb_sec")?.value || 1.2);
    toast(`Sampling video frame at ${D.thumbSec.toFixed(1)}s...`, "ok");
    a = "regen_thumb";
  }
  if (a === "regen_thumb") {
    b.disabled = true;
    b.classList.add("loading");
    setStageLoading(true, "Designing Viral TikTok Cover (1080x1920)...", "Real Face Extraction & Diagonal Typography");
    try {
      toast("Designing high-res AI viral cover (1080x1920)...", "loading", "Cover Studio");
      const cid = d.c || D.cid;
      const res = await send(`/api/clips/${cid}/thumbnail/regenerate`, {
        topic: $("#ed_title")?.value || "",
        hook: $("#ed_desc")?.value || $("#ed_hook")?.value || "",
        category: $("#ed_thumb_cat")?.value || "",
        headline_1: $("#ed_thumb_hl1")?.value || "",
        headline_2: $("#ed_thumb_hl2")?.value || "",
        subheadline: $("#ed_thumb_sub")?.value || "",
        contradiction_banner: $("#ed_thumb_contra")?.value || "",
        urgency_badge: $("#ed_thumb_urgency")?.value || "",
        copy_source: D.thumbCopySource || "",
        copy_model: D.thumbCopyModel || "",
        copy_warning: D.thumbCopyWarning || "",
        style: D.thumbStyle || "top_hook_infographic",
        visual_concept: D.thumbConcept || "auto",
        accent_color: D.thumbColor || "#FFE600",
        archetype: D.thumbArch || "curiosity",
        timestamp_sec: D.thumbSec || Number($("#ed_thumb_sec")?.value || 1.2)
      });
      if (res && res.thumbnail_url) {
        const copy = res.copy_data || {};
        const copyStatus = copy.generation_source === "gemini"
          ? `Cover ready · viral copy by Google Gemini Online 🌐${copy.generation_warning ? ` · ${copy.generation_warning}` : ""}`
          : copy.generation_source === "ollama"
            ? `Cover ready · copy by ${copy.model || "local Ollama"}${copy.generation_warning ? ` · ${copy.generation_warning}` : ""}`
            : copy.generation_source === "heuristic_fallback"
              ? `Cover ready · AI unavailable; used safe fallback copy${copy.generation_warning ? ` (${copy.generation_warning})` : ""}`
              : "Cover ready · custom text applied";
        toast(copyStatus, "ok", "Cover Ready");
        const img = $("#editorThumbImg");
        if (img) {
          img.src = res.thumbnail_url;
        }
        const thumbBtn = $("#ed_thumb_btn");
        if (thumbBtn) {
          thumbBtn.href = res.thumbnail_url;
          thumbBtn.style.display = "inline-flex";
        }
        const ts = $("#thumbStudioStage");
        const tc = $("#thumbStudioControls");
        const v = $("#editorVideo");
        const vc = $("#videoControlsSection");
        const bV = $("#btn_stage_video");
        const bT = $("#btn_stage_thumb");
        if (ts && ts.style.display === "none") {
          if (v) { v.pause(); v.style.display = "none"; }
          ts.style.display = "flex";
          if (tc) tc.style.display = "block";
          if (vc) vc.style.display = "none";
          if (bV) bV.classList.remove("active");
          if (bT) bT.classList.add("active");
        }
        const cardImg = document.querySelector(`button[data-c="${cid}"] img`);
        if (cardImg) {
          cardImg.src = res.thumbnail_url;
        }
      }
    } catch(err) {
      toast("Error generating thumbnail: " + (err.message || err), "bad", "Studio Error");
    } finally {
      b.disabled = false;
      b.classList.remove("loading");
      setStageLoading(false);
    }
    return;
  }
  if (a === "remake") {
    b.disabled = true;
    b.classList.add("loading");
    setStageLoading(true, "Re-burning Vertical Clip...", "GPU NVENC Hardware Acceleration");
    try {
      toast("Re-burning vertical clip with GPU NVENC hardware acceleration...", "loading", "Rendering Clip");
      const topPadVal = Number($("#ed_pad_top")?.value || 0);
      const botPadVal = Number($("#ed_pad_bottom")?.value || 0);
      const res = await send(`/api/jobs/${D.jid}/clips/${D.cid}/render`, {
        start: Number($("#ed_start").value),
        end: Number($("#ed_end").value),
        hook: $("#ed_hook").value,
        style: $("#ed_style").value,
        top_caption_style: $("#ed_top_caption_style")?.value || "editorial_glass",
        layout: $("#ed_layout").value,
        top_space: Number($("#ed_top_space")?.value || 450),
        top_padding: topPadVal,
        bottom_padding: botPadVal,
        canvas_bg: $("#ed_canvas_bg")?.value || "solid_black",
        color_preset: $("#ed_color")?.value || "none",
        watermark: $("#ed_watermark")?.value?.trim() || "",
        voice_clarifier: $("#ed_clarifier") ? $("#ed_clarifier").checked : true,
        pitch_preset: $("#ed_pitch")?.value || "none",
        words: D.activeWords || []
      });
      toast("✨ Clip re-burn complete and ready to export!", "ok", "Render Ready");
      if (res && res.file) {
        const newSrc = `/media/${D.jid}/${encodeURIComponent(res.file)}?t=${Date.now()}`;
        const videoEl = $("#editorVideo");
        if (videoEl) {
          videoEl.src = newSrc;
          videoEl.play().catch(() => {});
        }
        const dlBtn = $("#ed_download_btn");
        if (dlBtn) {
          dlBtn.href = `/media/${D.jid}/${encodeURIComponent(res.file)}`;
          dlBtn.style.display = "inline-flex";
        }
        const j = S.jobs.find(x => x.id === D.jid);
        if (j) {
          const c = j.clips.find(x => x.id === D.cid);
          if (c) {
            c.filename = res.file;
            c.output_file = res.output_file || res.file;
            c.top_padding = topPadVal;
            c.bottom_padding = botPadVal;
            c.layout_mode = $("#ed_layout")?.value || c.layout_mode;
            c.subtitle_style = $("#ed_style")?.value || c.subtitle_style;
            c.top_caption_style = $("#ed_top_caption_style")?.value || c.top_caption_style || "editorial_glass";
            c.top_caption = $("#ed_hook")?.value || c.top_caption || c.hook;
          }
        }
      }
      tick();
    } catch (err) {
      toast("Render failed: " + (err.message || err), "bad", "Render Error");
    } finally {
      b.disabled = false;
      b.classList.remove("loading");
      setStageLoading(false);
    }
    return;
  }
  if (a === "rewritetext") {
    const t = $("#ed_title"), dsc = $("#ed_desc");
    if (t) t.value = "THE UNTOLD TRUTH ABOUT " + (t.value || "SUCCESS").toUpperCase();
    if (dsc) dsc.value = "Watch this before it gets taken down. Key breakdown from the full podcast.";
    toast("Rewritten with viral high-retention copy", "ok");
    return;
  }
  if (a === "runcopilot" || a === "copilotpreset") {
    let instruction = "";
    if (a === "copilotpreset") {
      const p = d.preset;
      const presets = {
        sharpen_hook: "Sharpen the hook for peak curiosity and scroll-stopping retention",
        add_controversy: "Make headline and hook controversial to spark comment debates",
        focus_wealth: "Re-angle headline and hook towards wealth, business, and financial success",
        mrbeast_hype: "Use high energy MrBeast neon subtitles and fast paced headline",
        clean_editorial: "Use clean minimal editorial caption style with balanced contrast"
      };
      instruction = presets[p] || p;
      if ($("#ai_copilot_prompt")) $("#ai_copilot_prompt").value = instruction;
    } else {
      instruction = $("#ai_copilot_prompt")?.value?.trim() || "";
    }
    if (!instruction) {
      toast("Please enter an edit instruction or choose a preset chip.", "info");
      return;
    }

    b.disabled = true;
    toast("AI Video Copilot analyzing clip and applying edits...", "loading", "AI Copilot");
    try {
      const res = await send("/api/ai/edit-copilot", {
        clip_id: D.cid,
        instruction,
        current_state: {
          title: $("#ed_title")?.value || "",
          hook: $("#ed_hook")?.value || "",
          subtitle_style: $("#ed_style")?.value || "hormozi",
          layout_mode: $("#ed_layout")?.value || "fit_canvas"
        }
      });
      if (res && res.edits) {
        const ed = res.edits;
        if (ed.updated_title && $("#ed_title")) $("#ed_title").value = ed.updated_title;
        if (ed.updated_hook && $("#ed_hook")) $("#ed_hook").value = ed.updated_hook;
        if (ed.suggested_subtitle_style && $("#ed_style")) $("#ed_style").value = ed.suggested_subtitle_style;
        if (ed.suggested_layout && $("#ed_layout")) $("#ed_layout").value = ed.suggested_layout;
        if (ed.hashtags && $("#ed_tags")) $("#ed_tags").value = ed.hashtags.join(" ");

        toast(`✨ AI Copilot: ${ed.explanation || 'Applied optimizations'}`, "ok", "Edit Applied");
      }
    } catch (err) {
      toast("Copilot error: " + (err.message || err), "bad", "AI Copilot");
    } finally {
      b.disabled = false;
    }
    return;
  }
  if (a === "gensocialkit") {
    b.disabled = true;
    toast("Generating multi-platform publishing kit (TikTok, Reels, Shorts)...", "loading", "Social Kit");
    try {
      const res = await send("/api/ai/social-kit", {
        clip_id: D.cid,
        title: $("#ed_title")?.value || "",
        hook: $("#ed_hook")?.value || "",
        transcript: D.activeWords ? D.activeWords.map(w => w.word).join(" ") : ""
      });
      const box = $("#social_kit_rendered_box");
      if (box && res.social_kit) {
        const sk = res.social_kit;
        box.innerHTML = `
          <div class="social-platform-card">
            <div class="social-card-head">
              <h4>📱 TikTok Post</h4>
              <button type="button" class="btn sm" data-act="copysocialtext" data-text="${esc(sk.tiktok?.caption + '\n\n' + (sk.tiktok?.hashtags || []).join(' '))}">${ic("copy")} Copy</button>
            </div>
            <div class="social-text-block">${esc(sk.tiktok?.caption || "")}\n\n${esc((sk.tiktok?.hashtags || []).join(" "))}</div>
            <div style="font-size:11px;color:var(--soft-text)"><b>SEO Keywords:</b> ${esc((sk.tiktok?.seo_keywords || []).join(", "))}</div>
          </div>

          <div class="social-platform-card">
            <div class="social-card-head">
              <h4>📸 Instagram Reels</h4>
              <button type="button" class="btn sm" data-act="copysocialtext" data-text="${esc(sk.instagram?.caption)}">${ic("copy")} Copy</button>
            </div>
            <div class="social-text-block">${esc(sk.instagram?.caption || "")}</div>
          </div>

          <div class="social-platform-card">
            <div class="social-card-head">
              <h4>🔴 YouTube Shorts</h4>
              <button type="button" class="btn sm" data-act="copysocialtext" data-text="${esc(sk.youtube_shorts?.title + '\n\n' + sk.youtube_shorts?.description)}">${ic("copy")} Copy</button>
            </div>
            <div class="social-text-block"><b>${esc(sk.youtube_shorts?.title || "")}</b>\n\n${esc(sk.youtube_shorts?.description || "")}</div>
          </div>
        `;
        toast("Generated publishing copy for all 3 platforms!", "ok", "Social Kit Ready");
      }
    } catch (err) {
      toast("Error generating social kit: " + (err.message || err), "bad");
    } finally {
      b.disabled = false;
    }
    return;
  }
  if (a === "copysocialtext") {
    await navigator.clipboard.writeText(d.text);
    toast("Copied post text to clipboard!", "ok");
    return;
  }
  if (a === "findmodels") {
    b.disabled = true;
    try {
      toast("Scanning local Ollama models...", "ok");
      const res = await send("/api/ai/models", {});
      const names = res.names || (res.models || []).map(model => model.name).filter(Boolean);
      if (names.length) {
        ["primary", "reviewer", "fallback", "embedding"].forEach(role => {
          const select = $(`#set_ai_${role}`);
          if (!select) return;
          const current = select.value;
          select.innerHTML = names.map(name => `<option value="${esc(name)}">${esc(name)}</option>`).join("");
          select.value = names.includes(current) ? current : names[0];
        });
        toast(`Found ${names.length} installed models: ${names.join(", ")}`, "ok");
      } else {
        toast("Ollama returned no installed models.", "info");
      }
    } catch (err) {
      toast("Could not reach Ollama: " + err.message, "bad");
    } finally {
      b.disabled = false;
    }
    return;
  }
  if (a === "togglekey") {
    const targetId = b.dataset.target;
    const inp = targetId ? $(`#${targetId}`) : null;
    if (inp) {
      const show = inp.type === "password";
      inp.type = show ? "text" : "password";
      b.textContent = show ? "Hide" : "Show";
    }
    return;
  }
  if (a === "fetchprovidermodels") {
    const pid = b.dataset.provider || "gemini";
    b.disabled = true;
    try {
      const api_key = $(`#cp_key_${pid}`)?.value?.trim() || "";
      SETTINGS_DIRTY = true;
      b.textContent = "Loading…";
      const res = await send("/api/ai/provider/models", { provider: pid, api_key });
      const sel = $(`#cp_model_${pid}`);
      const list = Array.isArray(res.models) ? res.models : [];
      if (sel && list.length) {
        const cur = providerModel(pid);
        sel.innerHTML = modelOptions([cur, ...list], cur);
        $(`#cp_custom_${pid}`).hidden = true;
        sel.focus();
        toast(`${list.length} models loaded. Pick one in the Model list.`, "ok", "Models loaded");
      } else {
        toast(`No models returned for ${pid}; check your API key.`, "info");
      }
    } catch (err) {
      toast(`Could not fetch ${pid} models: ${err.message}`, "bad");
    } finally {
      b.disabled = false;
      b.textContent = "Load models";
    }
    return;
  }
  if (a === "pickmodel") {
    const pid = b.dataset.provider;
    const sel = $(`#cp_model_${pid}`);
    const m = b.dataset.model || "";
    if (sel) {
      if (![...sel.options].some(o => o.value === m)) sel.insertAdjacentHTML("afterbegin", `<option value="${esc(m)}">${esc(m)}</option>`);
      sel.value = m;
      $(`#cp_custom_${pid}`).hidden = true;
    }
    b.parentElement.querySelectorAll(".chip").forEach(c => c.classList.toggle("on", c === b));
    SETTINGS_DIRTY = true;
    return;
  }
  if (a === "cleartemp") {
    if (!await ask("Clear temporary files?", "Leftover render files in storage/temp will be permanently deleted. Clips, uploads and the speech model are kept.", "Clear", true)) return;
    b.disabled = true;
    try {
      const r = await send("/api/storage/temp/clear");
      toast(`Freed ${fmtBytes(r.freed_bytes)} (${r.removed} removed${r.skipped ? `, ${r.skipped} in use skipped` : ""}).`, "info");
    } catch (err) {
      toast(`Could not clear temp: ${err.message}`, "bad");
    } finally {
      b.disabled = false;
      refreshTempSize();
    }
    return;
  }
  if (a === "clearunused") {
    if (!await ask("Delete unused files?", "Uploads, clips and exports that no project in your library uses will be permanently deleted from disk. Everything in your library is kept.", "Delete", true)) return;
    b.disabled = true;
    try {
      const r = await send("/api/storage/unused/clear");
      toast(`Freed ${fmtBytes(r.freed_bytes)} (${r.removed} removed${r.skipped ? `, ${r.skipped} recent skipped` : ""}).`, "info");
    } catch (err) {
      toast(`Could not delete unused files: ${err.message}`, "bad");
    } finally {
      b.disabled = false;
      refreshTempSize();
    }
    return;
  }
  if (a === "clearproviderkey") {
    const pid = b.dataset.provider || "gemini";
    b.disabled = true;
    try {
      await send("/api/ai/save", {
        cloud_providers: { [pid]: { clear_api_key: true } }
      });
      await tick();
      if (S.view === "settings" && S.stab === "ai") drawSettings();
      toast(`Removed saved ${pid} API key.`, "info");
    } catch (err) {
      toast(`Could not remove key: ${err.message}`, "bad");
    } finally {
      b.disabled = false;
    }
    return;
  }
  if (a === "testprovider") {
    const pid = b.dataset.provider || "gemini";
    b.disabled = true;
    try {
      const api_key = $(`#cp_key_${pid}`)?.value?.trim() || "";
      const model = providerModel(pid);
      if ($(`#cp_model_${pid}`)?.value === "__custom__" && !model) {
        toast("Type a model ID first, or pick one from the list.", "info");
        $(`#cp_custom_${pid}`)?.focus();
        return;
      }
      b.textContent = "Checking…";
      toast(`Checking ${pid} key with ${model || "default model"}...`, "loading", "Connecting");
      const res = await send("/api/ai/provider/test", { provider: pid, api_key, model });
      await send("/api/ai/save", {
        cloud_providers: {
          [pid]: { enabled: true, api_key, model: res.model || model }
        }
      });
      await tick();
      if (S.view === "settings" && S.stab === "ai") drawSettings();
      toast(
        res.auto_selected_model && model && model !== res.model
          ? `${model} is not available anymore, so ${pid} was connected with ${res.model} instead. Saved.`
          : `${pid} connected with ${res.model} (${res.latency_ms || "?"} ms). Saved.`,
        "ok",
        "Connected"
      );
    } catch (err) {
      toast(`${pid} did not connect: ${err.message}`, "bad", "Not connected");
    } finally {
      b.disabled = false;
      b.textContent = "Test & save";
    }
    return;
  }
  if (a === "saveai") {
    b.disabled = true;
    let settingsSaved = false;
    try {
      const model_assignments = {
        primary: $("#set_ai_primary")?.value || "",
        reviewer: $("#set_ai_reviewer")?.value || "",
        fallback: $("#set_ai_fallback")?.value || "",
        embedding: $("#set_ai_embedding")?.value || ""
      };
      const base_url = $("#set_ai_host")?.value?.trim() || "http://127.0.0.1:11434";
      const processing_mode = $("#set_ai_mode")?.value || "maximum_quality";
      const routing_mode = $("#set_ai_routing")?.value || "auto";
      const model_routing = $("#set_ai_model_routing")?.value || "per_task";
      const video_analysis = ($("#set_ai_video_analysis")?.value || "on") === "on";
      const cloud_providers = {};
      document.querySelectorAll(".cloud-provider-card[data-provider]").forEach(card => {
        const pid = card.dataset.provider;
        if (!pid) return;
        cloud_providers[pid] = {
          enabled: Boolean($(`#cp_en_${pid}`)?.checked),
          api_key: $(`#cp_key_${pid}`)?.value?.trim() || "",
          model: providerModel(pid)
        };
      });
      toast("Saving AI & Free API settings and verifying active engine...", "loading", "AI Engine");
      const saved = await send("/api/ai/save", { model_assignments, base_url, processing_mode, routing_mode, model_routing, video_analysis, cloud_providers });
      settingsSaved = true;
      await tick();
      if (S.view === "settings" && S.stab === "ai") drawSettings();
      const tested = await send("/api/ai/test", { role: "primary" });
      toast(
        `Saved! Active: ${tested.source || "ollama"} (${tested.model}) in ${tested.elapsed_seconds}s${tested.warning ? ` · ${tested.warning}` : ""}`,
        "ok",
        "AI Engine Ready"
      );
    } catch (err) {
      toast(
        settingsSaved
          ? "Settings saved, but active AI test failed: " + err.message
          : "Could not save AI settings: " + err.message,
        "bad",
        "AI Engine"
      );
    } finally {
      b.disabled = false;
    }
    return;
  }
  if (a === "openytchat") {
    const url = DRAFT.link?.url || $("#url")?.value?.trim() || "";
    if (url) CHAT_STATE.youtubeUrl = url;
    go("chat");
    return;
  }
  if (a === "chatclear") {
    CHAT_STATE.messages = [];
    CHAT_STATE.lastMeta = null;
    drawChat();
    return;
  }
  if (a === "chatquick") {
    const inp = $("#chatPromptInput");
    if (inp && b.dataset.prompt) {
      inp.value = b.dataset.prompt;
      sendChatMessage();
    }
    return;
  }
  if (a === "chatsend") {
    sendChatMessage();
    return;
  }
});

const CHAT_STATE = {
  messages: [],
  youtubeUrl: "",
  busy: false,
  lastMeta: null
};

function drawChat() {
  const box = $("#chatview");
  if (!box) return;
  const ai = S.status.ai || {};
  const dec = ai.decision || {};
  const isCloud = Boolean(ai.free_api_working);
  const engineLabel = isCloud
    ? `${dec.model || "Gemini"}`
    : `${ai.model || "Local model"}`;
  const engineSource = isCloud ? "Online · Gemini" : (ai.ready ? "Offline · Ollama on this PC" : "Not connected");

  box.innerHTML = `
    <div class="chat-shell">
      <div class="chat-bar">
        <div>
          <div class="chat-engine"><span class="ai-dot ${isCloud || ai.ready ? "on" : ""}" aria-hidden="true"></span>${esc(engineLabel)}</div>
          <div class="chat-reason">${esc(engineSource)}</div>
        </div>
        <div class="row">
          <button type="button" class="btn sm" data-act="go" data-v="settings" data-tab="ai">AI settings</button>
          <button type="button" class="btn sm" data-act="chatclear">Clear</button>
        </div>
      </div>

      <label class="chat-context">
        <span>YouTube link</span>
        <input id="chatYtUrl" type="url" value="${esc(CHAT_STATE.youtubeUrl)}" placeholder="Optional. Paste a video so answers can use its captions.">
      </label>

      <div class="chat-prompts">
        <button type="button" class="chip" data-act="chatquick" data-prompt="Research this YouTube video and give me the top 5 viral short-form clip ideas with timestamps and hooks.">5 clip ideas</button>
        <button type="button" class="chip" data-act="chatquick" data-prompt="Write 5 scroll-stopping 3-second opening hooks for this topic.">5 hooks</button>
        <button type="button" class="chip" data-act="chatquick" data-prompt="What are the most controversial or high-retention angles in this video?">Retention angles</button>
      </div>

      <div id="chatMessages" class="chat-thread">
        ${CHAT_STATE.messages.length ? CHAT_STATE.messages.map(m => `
          <div class="chat-bubble ${m.role === "user" ? "me" : "ai"}">
            <div>${esc(m.content)}</div>
            ${m.meta ? `<div class="chat-meta">${esc(m.meta.source)} · ${esc(m.meta.model)} · ${m.meta.elapsed_seconds}s${m.meta.warning ? ` · ${esc(m.meta.warning)}` : ""}</div>` : ""}
          </div>`).join("") : `<div class="chat-empty"><b>Start a conversation</b><span>Paste a YouTube link above for answers based on that video, or pick a prompt.</span></div>`}
      </div>

      <div class="chat-compose">
        <textarea id="chatPromptInput" rows="2" placeholder="Ask about a clip, a hook, or a script..."></textarea>
        <button type="button" class="btn primary" id="chatSendBtn" data-act="chatsend" ${CHAT_STATE.busy ? "disabled" : ""}>${CHAT_STATE.busy ? "Thinking..." : "Send"}</button>
      </div>
    </div>`;

  const msgBox = $("#chatMessages");
  if (msgBox) msgBox.scrollTop = msgBox.scrollHeight;
  const ytInp = $("#chatYtUrl");
  if (ytInp) ytInp.oninput = () => { CHAT_STATE.youtubeUrl = ytInp.value.trim(); };
  const promptInp = $("#chatPromptInput");
  if (promptInp) {
    promptInp.onkeydown = e => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        sendChatMessage();
      }
    };
  }
}

async function sendChatMessage() {
  if (CHAT_STATE.busy) return;
  const inp = $("#chatPromptInput");
  const ytInp = $("#chatYtUrl");
  const text = inp?.value?.trim() || "";
  if (!text) return;
  CHAT_STATE.youtubeUrl = ytInp?.value?.trim() || CHAT_STATE.youtubeUrl || "";
  CHAT_STATE.messages.push({ role: "user", content: text });
  CHAT_STATE.busy = true;
  if (inp) inp.value = "";
  drawChat();
  try {
    const res = await send("/api/ai/chat", {
      messages: CHAT_STATE.messages.map(m => ({ role: m.role, content: m.content })),
      youtube_url: CHAT_STATE.youtubeUrl || undefined
    });
    CHAT_STATE.messages.push({
      role: "assistant",
      content: res.reply,
      meta: {
        source: res.source,
        model: res.model,
        elapsed_seconds: res.elapsed_seconds,
        warning: res.warning
      }
    });
    if (res.used_fallback && res.warning) {
      toast(res.warning, "info", "Redirected to Offline Ollama");
    }
  } catch (err) {
    CHAT_STATE.messages.push({
      role: "assistant",
      content: `Error: ${err.message}`
    });
    toast("Chat request failed: " + err.message, "bad");
  } finally {
    CHAT_STATE.busy = false;
    drawChat();
  }
}

function requestSourceFetch(formData, hasFile) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/custom-sources/fetch");
    xhr.upload.addEventListener("progress", e => {
      if (!hasFile || !e.lengthComputable) return;
      DRAFT.fetchProgress = Math.min(20, e.loaded / e.total * 20);
      DRAFT.fetchMessage = `Uploading source video · ${Math.round(e.loaded / e.total * 100)}%`;
      updateSourceActions();
    });
    xhr.addEventListener("load", () => {
      let payload = {};
      try { payload = JSON.parse(xhr.responseText); } catch {}
      if (xhr.status < 200 || xhr.status >= 300) {
        reject(new Error(payload.detail || `Fetch request failed (${xhr.status})`));
      } else {
        resolve(payload);
      }
    });
    xhr.addEventListener("error", () => reject(new Error("Could not reach the video fetch service.")));
    xhr.addEventListener("abort", () => reject(new Error("Video fetch was cancelled.")));
    xhr.send(formData);
  });
}

function ccReadComposerStudioSettings() {
  const rawLayout = $("#o_layout")?.value || "gameplay";
  const layoutMode = rawLayout === "fit_canvas" ? "fit_canvas"
    : rawLayout === "face_center" ? "face_center"
    : rawLayout === "split" ? "split_screen"
    : rawLayout === "crop" ? "center_crop"
    : rawLayout === "blur" ? "blur"
    : "speaker_focus";
  return {
    subtitle_style: $("#o_style")?.value || "clean",
    top_caption_style: $("#o_top_caption_style")?.value || "editorial_glass",
    layout_mode: layoutMode,
    canvas_top_space: Number($("#o_top_space")?.value || 450),
    top_padding: Number($("#o_pad_top")?.value || 15),
    bottom_padding: Number($("#o_pad_bottom")?.value || 15),
    canvas_bg: $("#o_canvas_bg")?.value || "solid_black",
    color_preset: $("#o_color")?.value || "none",
    watermark: $("#o_watermark")?.value?.trim() || "",
    watermark_position: $("#o_watermark_pos")?.value || "top_right",
    voice_clarifier: $("#o_clarifier") ? $("#o_clarifier").checked : true,
    pitch_preset: $("#o_pitch")?.value || "none",
    bgm_track: $("#o_bgm")?.value || "none",
    bgm_volume: 0.12,
    inject_emojis: $("#o_emojis") ? $("#o_emojis").checked : true,
    progress_bar_color: $("#o_bar")?.value || "#00E5FF",
    enable_hook_zoom: $("#o_hookzoom") ? $("#o_hookzoom").checked : true,
    show_headline_banner: $("#o_captions") ? $("#o_captions").checked : true,
    caption_font_size: $("#o_caption_size_customized")?.value === "1"
      ? Number($("#o_caption_size")?.value || 76) : null,
    caption_overrides: captionOverrides(),
    caption_bottom_margin: $("#o_caption_lift_customized")?.value === "1"
      ? Number($("#o_caption_lift")?.value || 460) : null,
    headline_top_margin: $("#o_headline_top_customized")?.value === "1"
      ? Number($("#o_headline_top")?.value || 180) : null
  };
}

async function fetchSourceForCustomEditing() {
  if (DRAFT.fetchingSource) return;
  const url = DRAFT.link?.url || $("#url")?.value.trim();
  if (!DRAFT.file && !url) {
    toast("Add a YouTube link or upload a video before fetching", "bad");
    return;
  }

  const formData = new FormData();
  if (DRAFT.file) {
    formData.append("file", DRAFT.file);
    formData.append("source_title", DRAFT.file.name);
  } else {
    formData.append("youtube_url", url);
    if (DRAFT.link?.title) formData.append("source_title", DRAFT.link.title);
    if (DRAFT.link?.thumb) formData.append("thumbnail_url", DRAFT.link.thumb);
  }
  formData.append("studio_settings", JSON.stringify(ccReadComposerStudioSettings()));

  DRAFT.fetchingSource = true;
  DRAFT.fetchProgress = 0;
  DRAFT.fetchError = "";
  DRAFT.fetchMessage = DRAFT.file ? "Uploading source video…" : "Connecting to YouTube…";
  updateSourceActions();
  try {
    const accepted = await requestSourceFetch(formData, Boolean(DRAFT.file));
    if (!accepted.job_id) throw new Error("The video fetch service did not return a job ID.");
    let job;
    do {
      job = await api(`/api/source-fetch-jobs/${accepted.job_id}`);
      DRAFT.fetchProgress = Math.max(DRAFT.fetchProgress, Number(job.progress) || 0);
      DRAFT.fetchMessage = job.detail || job.stage || "Fetching source video…";
      updateSourceActions();
      if (job.status === "failed") throw new Error(job.error || "Video fetch failed.");
      if (job.status !== "completed") await new Promise(resolve => setTimeout(resolve, 800));
    } while (job.status !== "completed");
    DRAFT.sourceProject = job.result;
    DRAFT.fetchProgress = 100;
    DRAFT.fetchMessage = "Video ready to edit.";
    toast("Video fetched. Your source is ready for timeline editing.", "ok");
  } catch (err) {
    DRAFT.fetchError = err.message || String(err);
    DRAFT.fetchMessage = "";
    toast(DRAFT.fetchError, "bad");
  } finally {
    DRAFT.fetchingSource = false;
    updateSourceActions();
  }
}

// Ingestion Form Submit Handler
document.addEventListener("submit", async e => {
  if (e.target.id === "addform") {
    e.preventDefault();
    if (DRAFT.workflowMode === "custom") {
      fetchSourceForCustomEditing();
      return;
    }
    if (DRAFT.pickMode !== "ai") { runViralScan(); return; }
    submitClipJob($("#goBtn"), false);
  }
});

async function submitClipJob(btn, onlySelected) {
    btn.disabled = true;
    try {
      const fd = new FormData();
      if (scanReady()) {
        fd.append("scan_id", DRAFT.scan.id);
        if (onlySelected) fd.append("selected_clips", JSON.stringify(DRAFT.scanSel));
      } else if (DRAFT.file) {
        fd.append("file", DRAFT.file);
      } else if (DRAFT.link) {
        fd.append("youtube_url", DRAFT.link.url);
      } else {
        const u = $("#url")?.value.trim();
        if (!u) { toast("Paste a YouTube link or upload a file first", "bad"); return; }
        fd.append("youtube_url", u);
      }

      const rawLayout = $("#o_layout")?.value || "gameplay";
      const layoutMode = (rawLayout === "fit_canvas") ? "fit_canvas"
                       : (rawLayout === "face_center") ? "face_center"
                       : (rawLayout === "split") ? "split_screen"
                       : (rawLayout === "crop") ? "center_crop"
                       : (rawLayout === "blur") ? "blur"
                       : "speaker_focus";

      fd.append("subtitle_style", $("#o_style")?.value || "clean");
      fd.append("top_caption_style", $("#o_top_caption_style")?.value || "editorial_glass");
      fd.append("layout_mode", layoutMode);
      fd.append("canvas_top_space", $("#o_top_space")?.value || "450");
      fd.append("top_padding", $("#o_pad_top")?.value || "15");
      fd.append("bottom_padding", $("#o_pad_bottom")?.value || "15");
      fd.append("pad_top", $("#o_pad_top")?.value || "15");
      fd.append("pad_bottom", $("#o_pad_bottom")?.value || "15");
      if ($("#o_caption_size_customized")?.value === "1") {
        fd.append("caption_font_size", $("#o_caption_size")?.value || "76");
      }
      if (captionOverrides()) fd.append("caption_overrides", JSON.stringify(captionOverrides()));
      if ($("#o_caption_lift_customized")?.value === "1") {
        fd.append("caption_bottom_margin", $("#o_caption_lift")?.value || "460");
      }
      if ($("#o_headline_top_customized")?.value === "1") {
        fd.append("headline_top_margin", $("#o_headline_top")?.value || "180");
      }
      fd.append("canvas_bg", $("#o_canvas_bg")?.value || "solid_black");
      fd.append("max_clips", $("#o_max")?.value || "5");
      fd.append("min_clip_seconds", $("#o_min")?.value || "25");
      fd.append("max_clip_seconds", $("#o_maxlen")?.value || "65");
      fd.append("ai_processing_mode", $("#o_ai_mode")?.value || S.status.ai.processing_mode || "maximum_quality");
      fd.append("face_tracking", layoutMode === "speaker_focus" ? "true" : "false");
      fd.append("show_headline_banner", $("#o_captions")?.checked ? "true" : "false");
      fd.append("language", $("#o_lang")?.value || "en");
      fd.append("enable_tightcut", $("#o_tightcut")?.checked ? "true" : "false");
      fd.append("enable_auto_emojis", $("#o_emojis")?.checked ? "true" : "false");
      fd.append("progress_bar_color", $("#o_bar")?.value || "#00E5FF");
      fd.append("bgm_track", $("#o_bgm")?.value || "none");
      fd.append("bgm_volume", "0.12");
      fd.append("color_preset", $("#o_color")?.value || "none");
      fd.append("watermark_text", $("#o_watermark")?.value?.trim() || "");
      fd.append("watermark_position", $("#o_watermark_pos")?.value || "top_right");
      fd.append("enable_voice_clarifier", $("#o_clarifier")?.checked ? "true" : "false");
      fd.append("pitch_preset", $("#o_pitch")?.value || "none");
      fd.append("enable_hook_zoom", $("#o_hookzoom")?.checked ? "true" : "false");

      toast("Starting Hookline pipeline...", "ok");
      const resp = await fetch("/api/clips/create", { method: "POST", body: fd });
      if (!resp.ok) {
        let errMsg = resp.statusText;
        try { errMsg = (await resp.json()).detail || errMsg; } catch {}
        throw new Error(errMsg);
      }
      toast("Video queued for clipping!", "ok");

      DRAFT.link = null;
      DRAFT.file = null;
      DRAFT.sourceProject = null;
      DRAFT.fetchError = "";
      DRAFT.scan = null;
      DRAFT.scanSel = [];
      DRAFT.hints = "";
      if ($("#url")) $("#url").value = "";
      if ($("#clipHints")) $("#clipHints").value = "";
      drawAtt();
      updateSourceActions();
      go("library");
      tick();
    } catch (err) {
      toast(err.message, "bad");
    } finally {
      btn.disabled = false;
    }
}

// Handle source tabs (YouTube vs Upload)
document.addEventListener("click", e => {
  const tabBtn = e.target.closest(".source-tab");
  if (tabBtn) {
    const targetTab = tabBtn.dataset.tab;
    DRAFT.activeTab = targetTab;
    document.querySelectorAll(".source-tab").forEach(b => {
      const active = b.dataset.tab === targetTab;
      b.classList.toggle("active", active);
      b.setAttribute("aria-selected", active);
    });
    const paneYt = $("#pane_youtube");
    const paneUp = $("#pane_upload");
    if (paneYt) paneYt.style.display = targetTab === "youtube" ? "block" : "none";
    if (paneUp) paneUp.style.display = targetTab === "upload" ? "block" : "none";
    if (targetTab === "youtube") {
      setTimeout(() => $("#url")?.focus(), 50);
    }
  }

  // Handle clip editor modal subnav tabs (Video & Framing, Captions & Words, Cover Studio, Social Copy)
  const modalTabBtn = e.target.closest(".modal-tab-btn");
  if (modalTabBtn) {
    const target = modalTabBtn.dataset.modaltab;
    document.querySelectorAll(".modal-tab-btn").forEach(b => {
      const active = b.dataset.modaltab === target;
      b.classList.toggle("active", active);
      b.setAttribute("aria-selected", active);
    });
    document.querySelectorAll(".modal-tab-pane").forEach(p => {
      p.classList.toggle("active", p.id === `pane_modaltab_${target}`);
    });
    // Auto switch stage mode based on tab
    if (target === "cover") {
      const btnThumb = $("#btn_stage_thumb");
      if (btnThumb && !btnThumb.classList.contains("active")) {
        btnThumb.click();
      }
    } else if (target === "video" || target === "captions") {
      const btnVid = $("#btn_stage_video");
      if (btnVid && !btnVid.classList.contains("active")) {
        btnVid.click();
      }
    }
  }
});

// Drag and drop video files directly onto composer or dropzone
document.addEventListener("dragover", e => {
  e.preventDefault();
  const c = $("#addform");
  if (c && e.dataTransfer?.types?.includes("Files")) {
    c.classList.add("over");
  }
});

document.addEventListener("dragleave", e => {
  const c = $("#addform");
  if (c && !c.contains(e.relatedTarget)) {
    c.classList.remove("over");
  }
});

document.addEventListener("drop", e => {
  const c = $("#addform");
  if (c) c.classList.remove("over");
  if (e.dataTransfer?.files?.length) {
    e.preventDefault();
    const f = e.dataTransfer.files[0];
    if (f.type.startsWith("video/") || f.name.match(/\.(mp4|mov|mkv|avi|webm|flv|wmv)$/i)) {
      DRAFT.file = f;
      DRAFT.link = null;
      DRAFT.sourceProject = null;
      DRAFT.fetchError = "";
      DRAFT.activeTab = "upload";
      drawAdd();
      drawAtt();
      updateSourceActions();
      toast(`Loaded video file: ${f.name} (${(f.size / (1024 * 1024)).toFixed(1)} MB)`, "ok");
    } else {
      toast("Please drop a valid video file (MP4, MOV, MKV, etc.)", "bad");
    }
  }
});

// File upload picker
$("#file")?.addEventListener("change", e => {
  if (e.target.files?.length) {
    DRAFT.file = e.target.files[0];
    DRAFT.link = null;
    DRAFT.sourceProject = null;
    DRAFT.fetchError = "";
    drawAtt();
    updateSourceActions();
    const f = DRAFT.file;
    const previewVid = $("#composerVideo");
    const previewImg = $("#composerImage");
    if (previewVid && f) {
      previewVid.src = URL.createObjectURL(f);
      previewVid.style.display = "block";
      previewVid.play().catch(() => {});
      if (previewImg) previewImg.style.display = "none";
    }
    const fd = new FormData();
    fd.append("file", f);
    fetch("/api/preview/upload_draft", { method: "POST", body: fd })
      .then(r => r.json())
      .then(res => { if (res && res.draft_name) { DRAFT.draft_name = res.draft_name; refreshComposerPreview(0); } })
      .catch(() => {});
  }
  e.target.value = "";
});

document.addEventListener("input", e => {
  if (e.target?.id === "clipHints") DRAFT.hints = e.target.value;
  if (e.target?.id !== "url") return;
  DRAFT.sourceProject = null;
  DRAFT.fetchError = "";
  if (e.target.value.trim()) {
    DRAFT.file = null;
    DRAFT.link = null;
  }
  updateSourceActions();
});

// YouTube URL live preview
let ytTimer = 0;
$("#url")?.addEventListener("input", e => {
  clearTimeout(ytTimer);
  const u = e.target.value.trim();
  if (/youtu\.?be/i.test(u)) {
    ytTimer = setTimeout(async () => {
      try {
        const info = await api("/api/preview?url=" + encodeURIComponent(u));
        DRAFT.link = { url: u, title: info.title, duration: info.duration, thumb: info.thumb || info.thumbnail, uploader: info.uploader || info.channel };
        DRAFT.file = null;
        drawAtt();
      } catch {}
    }, 600);
  }
});

// Segmented options & Word Chip click handlers
document.addEventListener("click", e => {
  const chip = e.target.closest("#karaokeChips .word-chip");
  if (chip) {
    const idx = Number(chip.dataset.idx);
    D.selectedWordIdx = idx;
    const startSec = Number(chip.dataset.start);
    const wordText = chip.dataset.word || chip.textContent.trim();

    // 1. Seek video to word timestamp
    const v = $("#editorVideo");
    if (v && !isNaN(startSec)) {
      v.currentTime = Math.max(0, startSec);
      v.play().catch(() => {});
    }

    // 2. Highlight selected chip
    $("#karaokeChips").querySelectorAll(".word-chip").forEach(c => c.classList.remove("active"));
    chip.classList.add("active");

    // 3. Open Word Inspector
    const insp = $("#word_inspector");
    if (insp) {
      insp.style.display = "block";
      const lbl = $("#inspect_word_label");
      if (lbl) lbl.textContent = wordText;
      const inp = $("#inspect_word_input");
      if (inp) {
        inp.value = wordText;
        inp.focus();
      }
    }
    return;
  }

  const sg = e.target.closest("[data-seg]");
  if (sg) {
    const id = sg.dataset.seg;
    const inp = $("#" + id);
    if (inp) inp.value = sg.dataset.v;
    sg.parentElement.querySelectorAll("[data-seg]").forEach(b => b.setAttribute("aria-pressed", String(b === sg)));
    if (id === "o_layout") {
      const isFit = (sg.dataset.v === "fit_canvas");
      const fitBox = $("#fit_canvas_options");
      if (fitBox) fitBox.style.display = isFit ? "block" : "none";
      const vid = $("#composerVideo");
      const img = $("#composerImage");
      if (vid) vid.style.objectFit = isFit ? "contain" : "cover";
      if (img) img.style.objectFit = isFit ? "contain" : "cover";
      const topPad = Number($("#o_pad_top")?.value || 15);
      const botPad = Number($("#o_pad_bottom")?.value || 15);
      updateComposerPaddingPreview(topPad, botPad);
    } else if (id === "o_style") {
      updateComposerCaptionPreview();
      const dialog = $("#captionPreviewDlg");
      if (dialog?.open) {
        const styleId = normalizeCaptionStyleId(sg.dataset.v);
        dialog.dataset.style = styleId;
        const modalStyle = $("#captionPreviewStyle");
        if (modalStyle) modalStyle.value = styleId;
        updateCaptionPreviewWords(CAPTION_PREVIEW_PLAYBACK.wordIndex, styleId);
      }
    }
    return;
  }
  const st = e.target.closest("[data-step]");
  if (st) {
    const inp = $("#" + st.dataset.step);
    const d = Number(st.dataset.d);
    if (inp) inp.value = Math.max(Number(inp.min || 1), Math.min(Number(inp.max || 180), Number(inp.value) + d));
    return;
  }
  const selck = e.target.closest("[data-sel]");
  if (selck && e.target.tagName === "INPUT") {
    const key = selck.dataset.sel;
    if (selck.checked) S.sel.add(key);
    else S.sel.delete(key);
    render();
    return;
  }
});

// Safe Area & Padding Sliders and Inputs Synchronization
function updateClipHookCount() {
  const hookInput = $("#ed_hook");
  const counter = $("#ed_hook_count");
  if (hookInput && counter) counter.textContent = `${hookInput.value.length}/${hookInput.maxLength}`;
}

document.addEventListener("input", e => {
  const tid = e.target.id;
  if (e.target.dataset?.capOv) {
    e.target.dataset.set = "1";
    updateComposerCaptionPreview();
    if ($("#captionPreviewDlg")?.open) updateCaptionPreviewWords(CAPTION_PREVIEW_PLAYBACK.wordIndex);
    return;
  }
  if (tid === "ed_hook") {
    updateClipHookCount();
    return;
  }
  if (tid === "ed_pad_top") {
    const val = Number(e.target.value) || 0;
    const numInput = $("#ed_pad_top_num");
    if (numInput) numInput.value = val;
    const botVal = Number($("#ed_pad_bottom")?.value || 0);
    updateEditorPaddingPreview(val, botVal);
  } else if (tid === "ed_pad_top_num") {
    const val = Math.max(0, Math.min(45, Number(e.target.value) || 0));
    const slider = $("#ed_pad_top");
    if (slider) slider.value = val;
    const botVal = Number($("#ed_pad_bottom")?.value || 0);
    updateEditorPaddingPreview(val, botVal);
  } else if (tid === "ed_pad_bottom") {
    const val = Number(e.target.value) || 0;
    const numInput = $("#ed_pad_bottom_num");
    if (numInput) numInput.value = val;
    const topVal = Number($("#ed_pad_top")?.value || 0);
    updateEditorPaddingPreview(topVal, val);
  } else if (tid === "ed_pad_bottom_num") {
    const val = Math.max(0, Math.min(45, Number(e.target.value) || 0));
    const slider = $("#ed_pad_bottom");
    if (slider) slider.value = val;
    const topVal = Number($("#ed_pad_top")?.value || 0);
    updateEditorPaddingPreview(topVal, val);
  } else if (tid === "o_pad_top") {
    const val = Number(e.target.value) || 0;
    const numInput = $("#o_pad_top_num");
    if (numInput) numInput.value = val;
    const botVal = Number($("#o_pad_bottom")?.value || 0);
    updateComposerPaddingPreview(val, botVal);
  } else if (tid === "o_pad_top_num") {
    const val = Math.max(0, Math.min(45, Number(e.target.value) || 0));
    const slider = $("#o_pad_top");
    if (slider) slider.value = val;
    const botVal = Number($("#o_pad_bottom")?.value || 0);
    updateComposerPaddingPreview(val, botVal);
  } else if (tid === "o_pad_bottom") {
    const val = Number(e.target.value) || 0;
    const numInput = $("#o_pad_bottom_num");
    if (numInput) numInput.value = val;
    const topVal = Number($("#o_pad_top")?.value || 0);
    updateComposerPaddingPreview(topVal, val);
  } else if (tid === "o_pad_bottom_num") {
    const val = Math.max(0, Math.min(45, Number(e.target.value) || 0));
    const slider = $("#o_pad_bottom");
    if (slider) slider.value = val;
    const topVal = Number($("#o_pad_top")?.value || 0);
    updateComposerPaddingPreview(topVal, val);
  } else if (tid === "o_caption_size_num") {
    $("#o_caption_size_customized").value = "1";
    const val = Math.max(56, Math.min(96, Number(e.target.value) || 76));
    const sizeInput = $("#o_caption_size");
    if (sizeInput) sizeInput.value = val;
    updateComposerCaptionPreview();
  } else if (tid === "o_caption_lift") {
    $("#o_caption_lift_customized").value = "1";
    const val = Number(e.target.value) || 460;
    const num = $("#o_caption_lift_num");
    if (num) num.value = val;
    updateComposerCaptionPreview();
  } else if (tid === "o_captions") {
    updateComposerCaptionPreview();
  } else if (tid === "o_caption_lift_num") {
    $("#o_caption_lift_customized").value = "1";
    const val = Math.max(80, Math.min(1000, Number(e.target.value) || 460));
    const slider = $("#o_caption_lift");
    if (slider) slider.value = val;
    updateComposerCaptionPreview();
  } else if (tid === "o_headline_top") {
    $("#o_headline_top_customized").value = "1";
    const val = Number(e.target.value) || 138;
    const num = $("#o_headline_top_num");
    if (num) num.value = val;
    updateComposerCaptionPreview();
  } else if (tid === "o_headline_top_num") {
    $("#o_headline_top_customized").value = "1";
    const val = Math.max(80, Math.min(240, Number(e.target.value) || 138));
    const slider = $("#o_headline_top");
    if (slider) slider.value = val;
    updateComposerCaptionPreview();
  }
});

document.addEventListener("change", e => {
  const tid = e.target.id;
  if (tid === "ed_pad_top_num") {
    let val = Math.max(0, Math.min(45, Number(e.target.value) || 0));
    e.target.value = val;
    const slider = $("#ed_pad_top");
    if (slider) slider.value = val;
    const botVal = Number($("#ed_pad_bottom")?.value || 0);
    updateEditorPaddingPreview(val, botVal);
  } else if (tid === "ed_pad_bottom_num") {
    let val = Math.max(0, Math.min(45, Number(e.target.value) || 0));
    e.target.value = val;
    const slider = $("#ed_pad_bottom");
    if (slider) slider.value = val;
    const topVal = Number($("#ed_pad_top")?.value || 0);
    updateEditorPaddingPreview(topVal, val);
  } else if (tid === "o_pad_top_num") {
    let val = Math.max(0, Math.min(45, Number(e.target.value) || 0));
    e.target.value = val;
    const slider = $("#o_pad_top");
    if (slider) slider.value = val;
    const botVal = Number($("#o_pad_bottom")?.value || 0);
    updateComposerPaddingPreview(val, botVal);
  } else if (tid === "o_pad_bottom_num") {
    let val = Math.max(0, Math.min(45, Number(e.target.value) || 0));
    e.target.value = val;
    const slider = $("#o_pad_bottom");
    if (slider) slider.value = val;
    const topVal = Number($("#o_pad_top")?.value || 0);
    updateComposerPaddingPreview(topVal, val);
  } else if (tid === "o_caption_size_num") {
    let val = Math.max(56, Math.min(96, Number(e.target.value) || 76));
    e.target.value = val;
    const sizeInput = $("#o_caption_size");
    if (sizeInput) sizeInput.value = val;
    updateComposerCaptionPreview();
  } else if (tid === "o_caption_lift_num") {
    let val = Math.max(80, Math.min(1000, Number(e.target.value) || 460));
    e.target.value = val;
    const slider = $("#o_caption_lift");
    if (slider) slider.value = val;
    updateComposerCaptionPreview();
  } else if (tid === "o_headline_top_num") {
    let val = Math.max(80, Math.min(240, Number(e.target.value) || 138));
    e.target.value = val;
    const slider = $("#o_headline_top");
    if (slider) slider.value = val;
    updateComposerCaptionPreview();
  }
});

// Google Drive OAuth Popup Listener
window.addEventListener("message", e => {
  if (e.data === "gdrive_connected") {
    api("/api/gdrive/status").then(st => {
      if (st) {
        S.gdrive = st;
        toast("⚡ Google Drive connected successfully!", "ok");
        drawSettings();
        rTopBar();
      }
    });
  }
});

// Initial boot
document.addEventListener("DOMContentLoaded", () => {
  navigateToCurrentLocation();
  tick();
  loop();
  api("/api/gdrive/status").then(st => {
    if (st) {
      S.gdrive = st;
      rTopBar();
    }
  }).catch(() => {});
});

document.addEventListener("input", e => { if (e.target.closest?.(".composer-opts")) refreshComposerPreview(); });
document.addEventListener("change", e => { if (e.target.closest?.(".composer-opts")) refreshComposerPreview(); });
document.addEventListener("click", e => { if (e.target.closest?.(".composer-opts [data-seg], .composer-opts [data-act^='set'], .composer-opts [data-act='resetcomposerpad']")) refreshComposerPreview(); });
