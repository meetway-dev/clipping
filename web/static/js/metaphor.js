/* ============================================================ Metaphor Shorts */
const MT = {
  opts: null, spec: null, videos: [], job: null, ai: false, theme: "", t: 4, playing: false,
  seq: 0, url: "", timer: 0, loading: false, open: new Set(["story", "scene", "look"])
};
const MT_STORE = "hl_mt_styles";
const MT_LOOK = ["palette", "custom_tones", "hero_color", "rival_color", "glow", "labels", "label_size", "particles", "particle_amount",
  "camera", "zoom", "vignette", "message_pos", "message_size", "intro_title", "watermark", "fps", "bgm", "music_volume"];
const MT_QUICK = [
  { name: "Moonlit", look: { palette: "midnight", particles: "dust", particle_amount: 0.5, vignette: 0.7, glow: 0.35, camera: "follow" } },
  { name: "Blood moon", look: { palette: "crimson", particles: "rain", particle_amount: 0.6, vignette: 0.8, glow: 0.5, camera: "handheld" } },
  { name: "Golden hour", look: { palette: "golden", particles: "embers", particle_amount: 0.5, vignette: 0.6, glow: 0.45, camera: "push" } },
  { name: "Winter", look: { palette: "ocean", particles: "snow", particle_amount: 0.7, vignette: 0.65, glow: 0.4, camera: "follow" } },
  { name: "Noir", look: { palette: "noir", particles: "none", vignette: 0.95, glow: 0.25, camera: "push" } },
  { name: "Neon", look: { palette: "violet", particles: "dust", particle_amount: 0.8, vignette: 0.75, glow: 0.8, camera: "handheld" } }
];
const mtPct = v => `${Math.round(v * 100)}%`;

function mtStyles() {
  try { return JSON.parse(localStorage.getItem(MT_STORE) || "[]").filter(s => s && s.name && s.look); } catch { return []; }
}

async function openMetaphorStudio() {
  drawMetaphor();
  try {
    const [opts, list] = await Promise.all([api("/api/metaphor/options"), api("/api/metaphor/videos")]);
    MT.opts = opts;
    MT.spec = MT.spec || structuredClone(opts.defaults);
    MT.videos = list.videos || [];
  } catch (err) { toast(err.message, "bad"); }
  drawMetaphor();
  mtPreview();
}

function drawMetaphor() {
  const el = $("#metaphorview");
  if (!el) return;
  if (!MT.opts || !MT.spec) { put(el, `<div class="qz-card"><p class="qz-field-hint">Loading…</p></div>`); return; }
  if (!$("#mtPanel")) {
    el.innerHTML = `
      <div class="mt-layout">
        <div id="mtPanel" class="mt-panel"></div>
        <aside class="mt-stage" aria-label="Live preview">
          <div class="mt-screen"><img id="mtShot" alt="Preview frame of your short"><span id="mtBusy" class="mt-busy" hidden>Updating…</span></div>
          <div id="mtTime"></div>
          <div id="mtRender"></div>
        </aside>
      </div>
      <section class="qz-card mt-library"><h3>Your videos</h3><div id="mtVideos"></div></section>`;
    if (MT.url) $("#mtShot").src = MT.url;
  }
  mtDrawPanel();
  mtDrawTime();
  mtDrawRender();
  mtDrawVideos();
}

function mtSection(id, title, body, hint = "") {
  return `<details class="mt-sec" data-sec="${id}" ${MT.open.has(id) ? "open" : ""}>
    <summary><b>${title}</b>${hint ? `<span>${hint}</span>` : ""}</summary>
    <div class="mt-sec-body">${body}</div>
  </details>`;
}

function mtSlider(k, label, min, max, step, fmt) {
  const v = MT.spec[k];
  return `<label class="mt-ctl"><span>${label}<output data-out="${k}">${esc(fmt(v))}</output></span>
    <input type="range" data-k="${k}" data-num min="${min}" max="${max}" step="${step}" value="${v}"></label>`;
}

function mtSeg(k, label, options) {
  return `<div class="mt-ctl"><span>${label}</span><div class="mt-seg" role="group" aria-label="${esc(label)}">
    ${options.map(([v, l]) => `<button type="button" data-act="mt-set" data-k="${k}" data-v="${esc(v)}" aria-pressed="${String(MT.spec[k]) === String(v)}" class="${String(MT.spec[k]) === String(v) ? "on" : ""}">${esc(l)}</button>`).join("")}
  </div></div>`;
}

function mtToggle(k, label, hint) {
  return `<label class="mt-switch"><input type="checkbox" data-k="${k}" ${MT.spec[k] ? "checked" : ""}><span><b>${label}</b>${hint ? `<small>${hint}</small>` : ""}</span></label>`;
}

function mtColor(k, label) {
  return `<label class="mt-color"><input type="color" data-k="${k}" value="${esc(MT.spec[k])}"><span>${label}</span></label>`;
}

function mtText(k, label, max, hint = "", ph = "") {
  return `<label class="qz-field">${label}<input type="text" data-k="${k}" maxlength="${max}" value="${esc(MT.spec[k])}" placeholder="${esc(ph)}">${hint ? `<span class="qz-field-hint">${hint}</span>` : ""}</label>`;
}

function mtDrawPanel() {
  const O = MT.opts, P = MT.spec;
  const pal = O.palettes.find(p => p.id === P.palette);
  const saved = mtStyles();
  const story = `
    <div class="mt-row">
      <input id="mtTheme" type="text" maxlength="300" value="${esc(MT.theme)}" placeholder="e.g. discipline vs comfort, hard work beats talent" aria-label="Theme for AI">
      <button class="btn" data-act="mt-ai" ${MT.ai ? "disabled" : ""}>${ic("sparkles")}${MT.ai ? "Writing…" : "Write with AI"}</button>
    </div>
    <p class="qz-field-hint">AI picks a scene and writes the labels, title and closing line. Your look settings stay as they are.</p>
    <div class="mt-grid">
      ${mtText("hero", "Hero label", 18, "The one who wins")}
      ${mtText("rival", "Rival label", 18, "The one left behind")}
      ${mtText("title", "Video title", 80)}
      ${mtText("message", "Closing line", 90, "Shown in the last 3 seconds. Leave empty for none.")}
    </div>`;
  const thumbPal = P.palette === "custom" ? "midnight" : P.palette;
  const scene = `<div class="mt-scenes" role="radiogroup" aria-label="Scene">
    ${O.scenes.map(s => `<button type="button" class="mt-scene ${s.id === P.scene ? "on" : ""}" role="radio" aria-checked="${s.id === P.scene}" data-act="mt-set" data-k="scene" data-v="${s.id}" title="${esc(s.about)}">
      <img src="/api/metaphor/thumbs/${s.id}?palette=${thumbPal}&v=2" alt="" loading="lazy"><b>${esc(s.label)}</b></button>`).join("")}
  </div><p class="qz-field-hint">${esc(O.scenes.find(s => s.id === P.scene)?.about || "")}</p>`;
  const look = `
    <div class="mt-ctl"><span>Quick styles</span><div class="mt-chips">
      ${MT_QUICK.map((q, i) => `<button type="button" class="mt-chip" data-act="mt-quick" data-i="${i}">${esc(q.name)}</button>`).join("")}
    </div></div>
    <div class="mt-ctl"><span>Color theme</span><div class="mt-palettes" role="radiogroup" aria-label="Color theme">
      ${O.palettes.map(p => `<button type="button" class="mt-pal ${p.id === P.palette ? "on" : ""}" role="radio" aria-checked="${p.id === P.palette}" data-act="mt-set" data-k="palette" data-v="${p.id}">
        <i style="background:linear-gradient(135deg, ${(p.id === "custom" ? P.custom_tones : p.swatch).map(esc).join(", ")})"></i>${esc(p.label)}</button>`).join("")}
    </div></div>
    ${P.palette === "custom" ? `<div class="mt-colors">${["Shadows", "Mid tones", "Highlights"].map((l, i) => `<label class="mt-color"><input type="color" data-tone="${i}" value="${esc(P.custom_tones[i])}"><span>${l}</span></label>`).join("")}</div>` : ""}
    ${mtSeg("particles", "Atmosphere", O.particles.map(p => [p.id, p.label]))}
    ${P.particles !== "none" ? mtSlider("particle_amount", "Atmosphere amount", 0.1, 1, 0.05, mtPct) : ""}
    ${mtSlider("vignette", "Dark edges (vignette)", 0, 1, 0.05, mtPct)}`;
  const chars = `
    <div class="mt-colors">${mtColor("hero_color", "Hero color")}${mtColor("rival_color", "Rival color")}</div>
    ${mtSlider("glow", "Hero glow", 0, 1, 0.05, mtPct)}
    ${mtToggle("labels", "Show labels", "Words above each character's head")}
    ${P.labels ? mtSlider("label_size", "Label size", 0.6, 1.8, 0.05, v => `${Number(v).toFixed(2)}×`) : ""}`;
  const camera = `
    ${mtSeg("camera", "Camera move", O.cameras.map(c => [c.id, c.label]))}
    ${mtSlider("zoom", "Zoom", 1, 1.5, 0.01, v => `${Number(v).toFixed(2)}×`)}
    <div class="mt-row"><button type="button" class="btn sm" data-act="mt-shuffle">${ic("sparkles")}Shuffle background</button><span class="qz-field-hint">Variation #${P.seed}</span></div>`;
  const text = `
    ${mtSeg("message_pos", "Closing line position", [["top", "Top"], ["middle", "Middle"], ["bottom", "Bottom"]])}
    ${mtSlider("message_size", "Closing line size", 32, 84, 1, v => `${v}px`)}
    ${mtToggle("intro_title", "Show title at the start", "The video title appears for the first 3 seconds")}
    ${mtText("watermark", "Watermark", 40, "Small text at the bottom, like your channel handle.", "@yourchannel")}`;
  const sound = `
    <label class="qz-field">Music<select data-k="bgm">${O.bgm.map(t => `<option value="${t.id}" ${t.id === P.bgm ? "selected" : ""}>${esc(t.name)}</option>`).join("")}</select></label>
    ${P.bgm !== "none" ? mtSlider("music_volume", "Music volume", 0, 1, 0.05, mtPct) : ""}
    ${mtSlider("duration", "Length", O.duration[0], O.duration[1], 1, v => `${v}s`)}
    ${mtSeg("fps", "Frame rate", O.fps.map(f => [f, `${f} fps`]))}
    <p class="qz-field-hint">60 fps is smoother but takes twice as long to render.</p>`;
  const mine = `
    <div class="mt-row"><input id="mtStyleName" type="text" maxlength="30" placeholder="Name this look, e.g. My red style" aria-label="Style name">
      <button type="button" class="btn sm" data-act="mt-save-style">Save look</button></div>
    ${saved.length ? `<div class="mt-chips">${saved.map((s, i) => `<span class="mt-chip mine"><button type="button" data-act="mt-style" data-i="${i}">${esc(s.name)}</button><button type="button" data-act="mt-del-style" data-i="${i}" aria-label="Delete style ${esc(s.name)}">×</button></span>`).join("")}</div>` : `<p class="qz-field-hint">Saved looks keep colors, atmosphere, camera, text and sound settings. They are stored in this browser.</p>`}
    <div class="mt-row"><button type="button" class="btn sm ghost" data-act="mt-reset">Reset everything to defaults</button></div>`;
  put($("#mtPanel"),
    mtSection("story", "1. Story", story, `${esc(P.hero)} vs ${esc(P.rival)}`) +
    mtSection("scene", "2. Scene", scene, esc(O.scenes.find(s => s.id === P.scene)?.label || "")) +
    mtSection("look", "3. Theme & mood", look, esc(pal?.label || "")) +
    mtSection("chars", "4. Characters", chars) +
    mtSection("camera", "5. Camera", camera, esc(O.cameras.find(c => c.id === P.camera)?.label || "")) +
    mtSection("text", "6. Text on screen", text) +
    mtSection("sound", "7. Sound & export", sound, `${P.duration}s · ${P.fps} fps`) +
    mtSection("mine", "My styles", mine, saved.length ? `${saved.length} saved` : ""));
}

function mtDrawTime() {
  const T = MT.spec.duration;
  MT.t = Math.min(MT.t, T - 0.1);
  put($("#mtTime"), `
    <div class="mt-time">
      <button type="button" class="btn sm" data-act="mt-play" aria-label="${MT.playing ? "Pause preview" : "Play preview"}">${MT.playing ? "❚❚" : ic("play")}</button>
      <input type="range" id="mtScrub" min="0" max="${T}" step="0.1" value="${MT.t}" aria-label="Preview time">
      <output id="mtClock">${MT.t.toFixed(1)}s / ${T}s</output>
    </div>`);
}

function mtDrawRender() {
  const busy = MT.job && ["queued", "running"].includes(MT.job.status);
  const pct = Math.round(MT.job?.progress || 0);
  put($("#mtRender"), busy ? `
    <div class="mt-progress" role="status" aria-label="Render progress"><span style="width:${pct}%"></span></div>
    <div class="mt-row"><span class="qz-field-hint">${esc(MT.job.stage || "Working")} · ${pct}%</span><button class="btn sm ghost" data-act="mt-cancel">Cancel</button></div>` : `
    <button class="btn primary mt-go" data-act="mt-render">${ic("play")}Render video</button>
    <p class="qz-field-hint">The preview is a quick frame. The final video renders at 1080×1920.</p>`);
}

function mtDrawVideos() {
  put($("#mtVideos"), MT.videos.length ? `<div class="mt-videos">${MT.videos.map(v => `
    <figure class="mt-video">
      <video src="${v.url}#t=1" controls preload="metadata" playsinline></video>
      <figcaption><b>${esc(v.title)}</b><span>${esc(v.hero)} vs ${esc(v.rival)}</span></figcaption>
      <div class="mt-row">
        <a class="btn sm" href="${v.url}?download=true" download>Download</a>
        <button class="btn sm ghost" data-act="mt-reuse" data-id="${v.id}">Use settings</button>
        <button class="btn sm ghost" data-act="mt-delete" data-id="${v.id}" aria-label="Delete ${esc(v.title)}">${ic("trash")}</button>
      </div>
    </figure>`).join("")}</div>` : `<p class="qz-field-hint">Rendered videos show up here.</p>`);
}

function mtPreview(delay = 220) {
  clearTimeout(MT.timer);
  MT.timer = setTimeout(mtFetchFrame, delay);
}

async function mtFetchFrame() {
  if (!MT.spec || !$("#mtShot")) return;
  const seq = ++MT.seq;
  MT.loading = true;
  const busy = $("#mtBusy");
  if (busy && !MT.playing) busy.hidden = false;
  try {
    const r = await fetch("/api/metaphor/preview", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ spec: MT.spec, t: MT.t }) });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || "Preview failed");
    const url = URL.createObjectURL(await r.blob());
    if (seq !== MT.seq || !$("#mtShot")) { URL.revokeObjectURL(url); return; }
    if (MT.url) URL.revokeObjectURL(MT.url);
    MT.url = url;
    $("#mtShot").src = url;
  } catch (err) {
    if (seq === MT.seq) { MT.playing = false; mtDrawTime(); toast(err.message, "bad"); }
  } finally {
    if (seq === MT.seq) {
      MT.loading = false;
      if ($("#mtBusy")) $("#mtBusy").hidden = true;
      if (MT.playing) mtStep();
    }
  }
}

function mtStep() {
  const now = performance.now();
  MT.t += Math.max(0.1, (now - (MT.last || now)) / 1000);
  MT.last = now;
  if (MT.t >= MT.spec.duration - 0.05) MT.t = 0;
  const s = $("#mtScrub"), c = $("#mtClock");
  if (!s) { MT.playing = false; return; }
  s.value = MT.t;
  c.textContent = `${MT.t.toFixed(1)}s / ${MT.spec.duration}s`;
  mtFetchFrame();
}

function mtApply(look) {
  for (const k of MT_LOOK) if (look[k] !== undefined) MT.spec[k] = structuredClone(look[k]);
  drawMetaphor();
  mtPreview(0);
}

document.addEventListener("toggle", e => {
  const sec = e.target?.dataset?.sec;
  if (!sec || !e.target.closest("#metaphorview")) return;
  e.target.open ? MT.open.add(sec) : MT.open.delete(sec);
}, true);

document.addEventListener("input", e => {
  const el = e.target;
  if (!el?.closest?.("#metaphorview") || !MT.spec) return;
  if (el.id === "mtTheme") { MT.theme = el.value; return; }
  if (el.id === "mtScrub") {
    MT.t = Number(el.value);
    $("#mtClock").textContent = `${MT.t.toFixed(1)}s / ${MT.spec.duration}s`;
    mtPreview(60);
    return;
  }
  if (el.dataset.tone) { MT.spec.custom_tones[Number(el.dataset.tone)] = el.value.toUpperCase(); mtPreview(); return; }
  const k = el.dataset.k;
  if (!k) return;
  const v = el.type === "checkbox" ? el.checked : el.dataset.num !== undefined ? Number(el.value) : el.type === "color" ? el.value.toUpperCase() : el.value;
  MT.spec[k] = v;
  const out = $(`#metaphorview [data-out="${k}"]`);
  if (out) {
    const fmt = { label_size: x => `${x.toFixed(2)}×`, zoom: x => `${x.toFixed(2)}×`, duration: x => `${x}s`, message_size: x => `${x}px` }[k] || mtPct;
    out.textContent = fmt(v);
  }
  if (k === "duration") mtDrawTime();
  if (el.type === "checkbox" || el.tagName === "SELECT") mtDrawPanel();
  mtPreview();
});

async function metaphorAction(a, d) {
  const P = MT.spec;
  if (!P) return;
  if (a === "mt-set") {
    const k = d.k;
    P[k] = k === "fps" ? Number(d.v) : d.v;
    mtDrawPanel();
    mtPreview(0);
    return;
  }
  if (a === "mt-play") {
    MT.playing = !MT.playing;
    MT.last = performance.now();
    mtDrawTime();
    if (MT.playing && !MT.loading) mtStep();
    return;
  }
  if (a === "mt-quick") { mtApply(MT_QUICK[Number(d.i)].look); return; }
  if (a === "mt-style") { const s = mtStyles()[Number(d.i)]; if (s) mtApply(s.look); return; }
  if (a === "mt-save-style") {
    const name = $("#mtStyleName")?.value.trim();
    if (!name) { toast("Give your look a name first.", "bad"); $("#mtStyleName")?.focus(); return; }
    const look = Object.fromEntries(MT_LOOK.map(k => [k, structuredClone(P[k])]));
    const list = mtStyles().filter(s => s.name !== name);
    list.unshift({ name, look });
    localStorage.setItem(MT_STORE, JSON.stringify(list.slice(0, 20)));
    toast(`Saved "${name}".`);
    mtDrawPanel();
    return;
  }
  if (a === "mt-del-style") {
    const list = mtStyles();
    list.splice(Number(d.i), 1);
    localStorage.setItem(MT_STORE, JSON.stringify(list));
    mtDrawPanel();
    return;
  }
  if (a === "mt-reset") {
    if (!confirm("Reset all settings to the defaults? Your saved looks are kept.")) return;
    MT.spec = structuredClone(MT.opts.defaults);
    drawMetaphor();
    mtPreview(0);
    return;
  }
  if (a === "mt-shuffle") { P.seed = Math.floor(Math.random() * 99999); mtDrawPanel(); mtPreview(0); return; }
  if (a === "mt-reuse") {
    const v = MT.videos.find(x => x.id === d.id);
    if (!v) return;
    const { id, url, created_at, ...spec } = v;
    MT.spec = { ...structuredClone(MT.opts.defaults), ...spec };
    drawMetaphor();
    mtPreview(0);
    $("#metaphorview")?.scrollIntoView({ behavior: "smooth" });
    return;
  }
  if (a === "mt-ai") {
    MT.theme = $("#mtTheme")?.value || MT.theme;
    if (!MT.theme.trim()) { toast("Type a theme first.", "bad"); $("#mtTheme")?.focus(); return; }
    MT.ai = true; mtDrawPanel();
    try {
      const r = await send("/api/metaphor/script", { theme: MT.theme });
      const j = await qzWaitJob(r.job_id, () => {});
      if (j.status !== "completed") throw new Error(j.error || "AI could not write a scene");
      const { source, ...story } = j.result;
      Object.assign(MT.spec, story);
      if (source === "fallback") toast("AI was unavailable, so the labels come from your theme. Edit them if needed.", "bad");
    } catch (err) { toast(err.message, "bad"); }
    MT.ai = false; mtDrawPanel(); mtPreview(0); return;
  }
  if (a === "mt-render") {
    try {
      const r = await send("/api/metaphor/render", { spec: P });
      MT.job = { job_id: r.job_id, status: "queued", progress: 0 };
      mtDrawRender();
      const j = await qzWaitJob(r.job_id, j => { MT.job = j; mtDrawRender(); });
      if (j.status === "completed") { MT.videos.unshift(j.result); mtDrawVideos(); toast("Video ready."); }
      else if (j.status === "failed") toast(j.error || "Render failed", "bad");
    } catch (err) { toast(err.message, "bad"); }
    MT.job = null; mtDrawRender(); return;
  }
  if (a === "mt-cancel" && MT.job) { try { await send(`/api/quiz/jobs/${MT.job.job_id}/cancel`); } catch (err) { toast(err.message, "bad"); } return; }
  if (a === "mt-delete") {
    if (!confirm("Delete this video? This can't be undone.")) return;
    try { await api(`/api/metaphor/videos/${d.id}`, { method: "DELETE" }); MT.videos = MT.videos.filter(v => v.id !== d.id); mtDrawVideos(); }
    catch (err) { toast(err.message, "bad"); }
  }
}
