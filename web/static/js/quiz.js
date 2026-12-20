/* ============================================================ Quiz Studio */
const QZ = {
  list: [], project: null, step: "input", options: null, voices: [], parse: null, job: null,
  filter: "all", overflow: [], dirty: false, saving: false, timers: {}, upload: null, studio: null, visuals: null,
  pv: { t: 0, timeline: null, playing: false, busy: false, pending: null, url: "", mode: "frames", stamp: 0, last: 0 },
  design: { url: "", thumb: "", busy: false, pending: false, ai: false, aiFor: null }
};
const QZ_STEPS = [["input", "Create"], ["review", "Review"], ["design", "Design"], ["preview", "Preview"], ["export", "Export"]];
const QZ_SAMPLE = `QUIZ TITLE: General Knowledge Challenge

INTRO TITLE: General Knowledge Challenge
INTRO SUBTITLE: Can you answer all 3?
OUTRO TITLE: How many did you get right?
OUTRO MESSAGE: Comment your score below!
OUTRO CTA: Subscribe for a new quiz every day
THUMBNAIL HEADLINE: Only 1% get 3/3
THUMBNAIL SUBTEXT: General knowledge
THUMBNAIL BADGE: Quiz time

QUESTION 1:
Which planet is known as the Red Planet?
A. Earth
B. Mars
C. Venus
D. Jupiter
CORRECT ANSWER: B
EXPLANATION: Mars appears reddish because of iron oxide on its surface.

QUESTION 2:
Which is the largest ocean on Earth?
A. Atlantic Ocean
B. Indian Ocean
C. Pacific Ocean
D. Arctic Ocean
CORRECT ANSWER: C
EXPLANATION: The Pacific Ocean is the largest and deepest ocean.

QUESTION 3:
How many continents are there?
A. 5
B. 6
C. 7
CORRECT ANSWER: C`;
const QZ_TIMING = [
  ["intro", "Intro", 0, 15], ["entrance", "Question entrance", 0.3, 3], ["read", "Reading time", 0, 15],
  ["reveal", "Answer reveal", 1, 10], ["explanation", "Explanation", 2, 15], ["transition", "Transition", 0.3, 2], ["outro", "Outro", 0, 20]
];
const QZ_LABELS = {
  template: "Template default", ring: "Circular ring", number: "Big number", bar: "Progress bar",
  digital: "Digital clock", segments: "Segment ring", bubble: "Bubble", sketch: "Hand-drawn", terminal: "Terminal bar",
  bomb: "Funny · Ticking bomb", face: "Funny · Worried face", jelly: "Funny · Jelly bounce",
  bulb: "Thinking · Light bulb", thought: "Thinking · Thought bubble", hourglass: "Thinking · Hourglass", gears: "Thinking · Gears", thinkfast: "Thinking · Think Fast ring", kidtimer: "Kid · Think Fast ring", kidring: "Kid · Face ring", kidbubble: "Kid · Talking bubble",
  rocket: "Funny · Rocket launch", stopwatch: "Thinking · Stopwatch", race: "Funny · Race to finish",
  pointing: "Points at the answer", presenting: "Open-palm present", celebrating: "Jump & dance", happy: "Arms up, thumbs up",
  encouraging: "Thumbs-up to viewer", mix: "Mix it up (changes each question)",
  glow: "Glow", pulse: "Pulse", stamp: "Check stamp", confetti: "Confetti burst", flip: "Card flip", bounce: "Bounce", wiggle: "Wiggle", spotlight: "Spotlight (hides wrong answers)", celebrate: "Celebrate (glow, confetti & stamp)", slide: "Slide", fade: "Fade", zoom: "Zoom",
  middle: "Between question & answers", top: "Above the question", bottom: "Below the answers"
};
const QZ_THUMB_FONTS = { "": "The look's own font", anton: "Anton · tall & bold", bangers: "Bangers · comic", luckiest: "Luckiest Guy · playful", lilita: "Lilita One · round", poppins_black: "Poppins Black · clean", archivo: "Archivo Black · wide" };
const QZ_KINDS = { quiz: "Quiz", odd: "Odd one out", word: "Word", math: "Math" };
const QZ_THUMB_OUTLINES = { thin: "Thin", bold: "Bold", heavy: "Extra heavy" };
const QZ_GROUPS = [["all", "All"], ["bold", "Bold"], ["clean", "Clean"], ["playful", "Playful"]];
const qzSleep = ms => new Promise(r => setTimeout(r, ms));
const qzClone = v => JSON.parse(JSON.stringify(v));
const qzLetters = "ABCDEF";

function qzBlank() {
  return { id: null, title: "Untitled quiz", raw_input: "", quiz: null, settings: qzClone(QZ.options?.defaults || {}), exports: [] };
}

async function openQuizStudio() {
  const box = $("#quizview");
  if (!box) return;
  if (!QZ.options) {
    put(box, `<div class="qz-loading">${ic("quiz")}<span>Loading Quiz Studio…</span></div>`);
    try { [QZ.options] = await Promise.all([api("/api/quiz/options"), qzLoadCreators()]); }
    catch (err) { put(box, `<div class="qz-empty bad">Could not load Quiz Studio: ${esc(err.message)} <button class="btn sm" data-act="go" data-v="quiz">Retry</button></div>`); return; }
  } else await qzLoadCreators();
  if (!QZ.project) QZ.project = qzBlank();
  qzLoadList();
  await qzApplyRoute();
  drawQuiz();
  if (!QZ.voices.length) api("/api/quiz/voices").then(r => { QZ.voices = r.voices || []; if (QZ.step === "design") drawQuiz(); }).catch(() => {});
  qzLoadStudio();
}

function qzLoadStudio() {
  api("/api/image-studio/status").then(r => {
    QZ.studio = r;
    if (QZ.step === "design") drawQuiz();
    if (r.installed && !r.running) setTimeout(qzLoadStudio, 5000);
  }).catch(() => {});
}

async function qzLoadList() {
  try { QZ.list = (await api("/api/quiz/projects")).projects || []; } catch { QZ.list = []; }
  const side = $("#qzSide");
  if (side) put(side, qzSideHtml());
  const lab = $(".qz-lib-btn span");
  if (lab && !side) lab.textContent = `Library${QZ.list.length ? ` (${QZ.list.length})` : ""}`;
}

function qzGet(obj, path) { return path.split(".").reduce((o, k) => (o == null ? o : o[k]), obj); }
const qzVal = path => path.startsWith("dflt.") ? qzGet(QZ, path) : qzGet(QZ.project, path);
function qzSetPath(obj, path, value) {
  const keys = path.split(".");
  let o = obj;
  keys.slice(0, -1).forEach(k => { if (o[k] == null || typeof o[k] !== "object") o[k] = {}; o = o[k]; });
  o[keys[keys.length - 1]] = value;
}

const QZ_PAGES = ["input", "review", "design", "preview", "export", "settings"];

function qzPath() {
  const P = QZ.project, E = QZ.cedit;
  const page = QZ.cfgOpen ? "settings" : QZ.step !== "input" ? QZ.step : "";
  return ["/app/quiz", P?.id, page, ...(E?.tid ? ["template", encodeURIComponent(E.tid)] : [])].filter(Boolean).join("/");
}

function qzParseRoute(path) {
  const seg = String(path).replace(/^\/app\/quiz\/?/, "").split("/").filter(Boolean);
  const r = { id: null, page: null, tpl: null };
  if (seg[0] && !QZ_PAGES.includes(seg[0]) && seg[0] !== "template") r.id = seg.shift();
  if (QZ_PAGES.includes(seg[0])) r.page = seg.shift();
  if (seg[0] === "template" && seg[1]) r.tpl = decodeURIComponent(seg[1]);
  return r;
}

function qzSyncUrl() {
  const p = qzPath();
  if (!location.pathname.startsWith("/app/quiz") || location.pathname === p) { QZ.routeReplace = false; return; }
  history[QZ.routeReplace ? "replaceState" : "pushState"]({ v: "quiz", tab: p.slice(10) }, "", p);
  QZ.routeReplace = false;
}

async function qzApplyRoute() {
  const r = qzParseRoute(location.pathname);
  QZ.routeReplace = true;
  if (!r.id && !r.page && !r.tpl) return;
  if (r.id && r.id !== QZ.project?.id) await qzOpen(r.id);
  if (r.page === "settings") QZ.cfgOpen = true;
  else if (r.page) { QZ.cfgOpen = false; QZ.step = r.page; }
  else QZ.cfgOpen = false;
  if (!r.tpl) { if (QZ.cedit) qzEditClose(false); }
  else if (QZ.cedit?.tid !== r.tpl) {
    if (QZ.options.templates.some(t => t.id === r.tpl)) await qzBuiltinEdit(r.tpl, false);
    else qzCreatorEdit(r.tpl, false);
  }
  QZ.routeReplace = true;
}

function qzStepAllowed(step) {
  const q = QZ.project?.quiz;
  if (step === "input") return true;
  if (step === "review") return Boolean(q);
  return Boolean(q && q.confirmed && (q.questions || []).length);
}

function drawQuiz() {
  const box = $("#quizview");
  if (!box || !QZ.project) return;
  if (!qzStepAllowed(QZ.step)) QZ.step = QZ.project.quiz ? "review" : "input";
  const P = QZ.project;
  const cur = QZ_STEPS.findIndex(([id]) => id === QZ.step);
  const steps = QZ_STEPS.map(([id, label], i) => {
    const allowed = qzStepAllowed(id);
    const done = i < cur && allowed;
    return `<button class="qz-step ${QZ.step === id ? "on" : ""} ${done ? "done" : ""}" data-act="qz-step" data-step="${id}" ${allowed ? "" : "disabled"} aria-current="${QZ.step === id ? "step" : "false"}">
      <span>${done ? ic("check") : i + 1}</span>${label}</button>`;
  }).join("");
  const body = QZ.cfgOpen ? qzSettingsHtml() : { input: qzInputHtml, review: qzReviewHtml, design: qzDesignHtml, preview: qzPreviewHtml, export: qzExportHtml }[QZ.step]();
  const lib = qzLibOpen();
  put(box, `
    <div class="qz ${lib ? "" : "qz-lib-off"}">
      ${lib ? `<aside class="qz-side" id="qzSide">${qzSideHtml()}</aside>` : ""}
      <section class="qz-main">
        <div class="qz-top">
          <header class="qz-head">
            <button class="btn sm ghost qz-lib-btn" data-act="qz-lib" aria-expanded="${lib}" title="${lib ? "Hide" : "Show"} saved quizzes">${ic("folder")}<span>${lib ? "Hide library" : `Library${QZ.list.length ? ` (${QZ.list.length})` : ""}`}</span></button>
            <input class="qz-title" data-qf="title" value="${esc(P.title)}" aria-label="Quiz title" maxlength="200">
            <span class="qz-save" id="qzSaveState">${qzSaveLabel()}</span>
            <button class="btn sm" data-act="qz-save" ${QZ.saving ? "disabled" : ""}>Save</button>
            ${P.id ? `<details class="qz-more">
              <summary class="btn sm ghost" title="More actions" aria-label="More actions">${ic("dots")}</summary>
              <div class="qz-more-menu end">
                <button class="btn ghost" data-act="qz-duplicate">${ic("copy")}Duplicate quiz</button>
                <button class="btn ghost qz-danger" data-act="qz-delete">${ic("trash")}Delete quiz</button>
              </div>
            </details>` : ""}
            <button class="btn sm ghost qz-cfg-btn" data-act="qz-cfg" aria-pressed="${!!QZ.cfgOpen}" title="Defaults & templates" aria-label="Defaults and templates">${ic("cog")}</button>
          </header>
          <nav class="qz-steps" aria-label="Quiz steps">${steps}</nav>
        </div>
        <div class="qz-body qz-body-${QZ.cfgOpen ? "settings" : QZ.step}">${body}</div>
      </section>
      <input type="file" id="qzAsset" accept="image/png,image/jpeg,image/webp" hidden>
    </div>`);
  qzDrawEditor();
  qzSyncUrl();
  if (QZ.cfgOpen) return;
  if (QZ.step === "design") { qzRefreshDesignFrame(); qzThumbAi(false); }
  if (QZ.step === "preview") qzEnterPreview();
}

function qzLibOpen() {
  if (QZ.libOpen == null) { try { const v = localStorage.getItem("qzLib"); QZ.libOpen = v == null ? innerWidth >= 1400 : v === "1"; } catch { QZ.libOpen = false; } }
  return QZ.libOpen;
}

function qzSaveLabel() {
  if (QZ.saving) return "Saving…";
  if (!QZ.project?.id) return "Not saved yet";
  return QZ.dirty ? "Unsaved changes" : "All changes saved";
}

function qzSideHtml() {
  const term = (QZ.search || "").toLowerCase();
  const sort = QZ.sort || "recent";
  const items = QZ.list.filter(p => (!term || (p.title || "").toLowerCase().includes(term)) && (sort !== "draft" || !p.export_count) && (sort !== "exported" || p.export_count))
    .sort((a, b) => sort === "name" ? (a.title || "").localeCompare(b.title || "") : 0).map(p => {
    const tpl = qzTplInfo(p.template);
    return `
    <button class="qz-proj ${QZ.project?.id === p.id ? "on" : ""}" data-act="qz-open" data-id="${esc(p.id)}" title="${esc(p.title)}">
      ${tpl ? `<img class="qz-proj-thumb" src="${qzThumbSrc(tpl)}" alt="" loading="lazy">` : `<span class="qz-proj-thumb"></span>`}
      <span class="qz-proj-text"><b>${esc(p.title)}</b>
      <small><span class="qz-proj-badge qz-proj-kind">${esc(QZ_KINDS[p.kind] || "Quiz")}</span><span class="qz-proj-badge ${p.export_count ? "done" : ""}">${p.export_count ? "Exported" : "Draft"}</span>${p.question_count} Q · ${new Date(p.updated_at * 1000).toLocaleDateString()}</small></span>
    </button>`;
  }).join("");
  return `
    <h4>Saved quizzes${QZ.list.length ? ` <button class="btn sm ghost" data-act="qz-clear-all" title="Delete every saved quiz">${ic("trash")}Clear all</button>` : ""}</h4>
    ${QZ.list.length > 5 ? `<input class="qz-search" id="qzSearch" type="search" placeholder="Search quizzes" aria-label="Search saved quizzes" value="${esc(QZ.search || "")}">` : ""}
    ${QZ.list.length > 1 ? `<select class="qz-search" id="qzSort" aria-label="Sort and filter saved quizzes">${[["recent", "Recently edited"], ["name", "Name A–Z"], ["draft", "Drafts only"], ["exported", "Exported only"]].map(([v, l]) => `<option value="${v}" ${sort === v ? "selected" : ""}>${l}</option>`).join("")}</select>` : ""}
    <div id="qzProjList">${items || `<p class="qz-side-empty">${term || sort !== "recent" ? "No quiz matches that search." : "Saved quizzes appear here so you can reopen and edit them."}</p>`}</div>`;
}

function qzInputKind() {
  const qs = QZ.project.quiz?.questions || [];
  return QZ.inputMode || (qs.some(q => q.grid) ? "odd" : qs.some(q => q.kind === "math") ? "math" : qs.some(q => q.type === "open" && q.question?.includes("_")) ? (String(QZ.project.settings?.template).startsWith("wl_") ? "wordlist" : "word") : "paste");
}

const QZ_WORD_CATS = [["mixed", "Mixed categories"], ["math", "Math terms"], ["science", "Science"], ["fruits", "Fruits"], ["animals", "Animals"], ["countries", "Countries"], ["food", "Food"], ["home", "Things at home"], ["jobs", "Jobs"], ["sports", "Sports"]];
const QZ_TYPES = [
  ["paste", "Multiple choice", "Paste your own questions and answers. Any common layout works.", "copy", () => qzTplInfo(QZ.options?.defaults?.template) || QZ.options?.templates?.[0]],
  ["ai", "Generate with AI", "Type a topic and get a full quiz with answers and explanations.", "chat", null],
  ["wordlist", "Word list board", "Guess each word from missing letters, like TRI_NGLE. Answers fill a numbered list.", "quiz", () => QZ.options?.list_templates?.[0]],
  ["word", "Guess the word", "One word per screen on letter tiles, like A _ _ L E.", "chat", () => QZ.options?.word_templates?.[0]],
  ["odd", "Find the odd one out", "Grids of lookalike numbers or letters with one hidden odd one.", "sparkles", null],
  ["math", "Math challenge", "Sums from easy to impossible, made for you.", "sparkles", () => QZ.options?.math_templates?.[0]],
  ["batch", "Batch production", "A list of topics in, a week of finished videos out. Each one generates, renders and gets its title, tags and thumbnail automatically.", "sparkles", null],
];

function qzPickerHtml() {
  return `
    <div class="qz-picker">
      <header class="qz-picker-head"><h2>What do you want to make?</h2><p>Pick a quiz type. You can change the look later in Design.</p></header>
      <div class="qz-typegrid">${QZ_TYPES.map(([v, label, desc, icon, tpl]) => {
        const t = tpl && tpl();
        return `
        <button class="qz-typecard" data-act="qz-mode" data-v="${v}">
          <span class="qz-typeart">${t ? `<img src="${qzThumbSrc(t)}" alt="" loading="lazy">` : ic(icon)}</span>
          <span class="qz-typetext"><b>${label}${v === "wordlist" ? `<i class="qz-new-tag">New</i>` : ""}</b><small>${desc}</small></span>
        </button>`;
      }).join("")}</div>
    </div>`;
}

function qzTypeBar(kind) {
  const [, label, , icon] = QZ_TYPES.find(([v]) => v === kind) || QZ_TYPES[0];
  return `<div class="qz-typebar"><button class="btn sm ghost" data-act="qz-pick"><span class="qz-chev left">${ic("caret")}</span>All quiz types</button><span class="qz-typebar-cur">${ic(icon)}<b>${label}</b></span></div>`;
}

function qzOddMode() { return qzInputKind() === "odd"; }

/* ---------- Step 1: Paste */
function qzInputHtml() {
  const P = QZ.project;
  const lines = P.raw_input ? P.raw_input.split("\n").length : 0;
  const parsing = QZ.parse && ["queued", "running"].includes(QZ.parse.status);
  if (QZ.picking || (!QZ.inputMode && !P.quiz && !P.raw_input && !P.id)) return qzPickerHtml();
  const mode = qzTypeBar(qzInputKind());
  if (qzInputKind() === "wordlist") return `${mode}
    <div class="qz-card qz-input">
      <div class="qz-input-foot qz-odd">
        <p><b>Word list board.</b> One board for the whole video. Each word shows with missing letters and a timer bar, then drops into a numbered list.</p>
        <input id="qzWlTopic" class="qz-gen-topic" type="text" maxlength="80" placeholder="Topic, e.g. math terms, kitchen items, planets" aria-label="Word list topic">
        <label>Words <input id="qzWlCount" type="number" min="1" max="60" value="10" aria-label="Number of words"></label>
        <select id="qzWlDiff" aria-label="How many letters are missing">
          <option value="easy">1 to 2 missing letters</option><option value="medium">A few missing</option><option value="hard">Many missing</option><option value="ramp">Easy to hard</option>
        </select>
        <input id="qzWlLang" class="qz-gen-lang" type="text" maxlength="30" value="English" aria-label="Language">
        <button class="btn primary" data-act="qz-wordlist-ai">${ic("sparkles")}<span id="qzWlStage">Write words with AI</span></button>
      </div>
      <div class="qz-input-foot qz-odd">
        <p><b>Or use a ready list</b>, or type your own words below. Your own words replace the list.</p>
        <select id="qzWlCat" aria-label="Ready word list">${QZ_WORD_CATS.map(([v, l]) => `<option value="${v}" ${v === "math" ? "selected" : ""}>${l}</option>`).join("")}</select>
        <button class="btn" data-act="qz-wordlist">Make the list</button>
        <button class="btn sm ghost" data-act="qz-wl-sample">Load example</button>
        <textarea id="qzWlWords" class="qz-raw qz-words" spellcheck="false" aria-label="Your own words" placeholder="Optional: your own words, one per line, e.g.&#10;ANGLE&#10;DIVIDE&#10;PERCENT"></textarea>
      </div>
    </div>`;
  if (qzInputKind() === "ai") return `${mode}
    <div class="qz-card qz-input">
      <div class="qz-input-foot qz-odd">
        <p><b>Generate with AI.</b> Your AI engine writes the questions, answers and explanations. AI can be wrong: run the fact-check in Review and read every answer before you publish.</p>
        <input id="qzGenTopic" class="qz-gen-topic" type="text" maxlength="200" placeholder="Topic, e.g. Ancient Egypt, 90s movies, human body" aria-label="Quiz topic">
        <label>Questions <input id="qzGenCount" type="number" min="1" max="50" value="10" aria-label="Number of questions"></label>
        <select id="qzGenDiff" aria-label="Difficulty">
          <option value="mixed">Easy to hard</option><option value="easy">Easy</option><option value="medium">Medium</option><option value="hard">Hard</option>
        </select>
        <select id="qzGenOpts" aria-label="Question type"><option value="4">4 options</option><option value="3">3 options</option><option value="2">2 options</option><option value="tf">True / False</option></select>
        <input id="qzGenLang" class="qz-gen-lang" type="text" maxlength="30" value="English" aria-label="Language">
        <button class="btn primary" data-act="qz-generate" ${parsing ? "disabled" : ""}>${ic("sparkles")}${parsing ? "Generating…" : "Generate quiz"}</button>
      </div>
      <div id="qzParse">${qzParseHtml()}</div>
    </div>`;
  if (qzInputKind() === "batch") return `${mode}
    <div class="qz-card qz-input">
      <div class="qz-input-foot qz-odd">
        <p><b>Batch production.</b> One topic per line, up to 20 videos. Each video is generated, fact-checked (AI topics), rendered with your saved defaults, and saved with its title, description, tags and thumbnail in the batch folder. One topic failing never stops the rest. For word guess, each line is a category: ${QZ_WORD_CATS.map(([v]) => v).join(", ")}.</p>
        <select id="qzBatchType" aria-label="Batch type">
          <option value="ai">AI topics</option><option value="math">Math challenge</option>
          <option value="wordguess">Guess the word</option><option value="oddone">Find the odd one out</option>
        </select>
        <label>Questions each <input id="qzBatchCount" type="number" min="1" max="100" value="10" aria-label="Questions per quiz"></label>
        <button class="btn primary" data-act="qz-batch-start" ${QZ.batch && ["queued", "running"].includes(QZ.batch.status) ? "disabled" : ""}>${ic("sparkles")}Start batch</button>
        ${QZ.batch && ["queued", "running"].includes(QZ.batch.status) ? `<button class="btn" data-act="qz-batch-cancel">Cancel batch</button>` : ""}
        <textarea id="qzBatchTopics" class="qz-raw qz-words" spellcheck="false" aria-label="Topics, one per line" placeholder="One topic per line, e.g.&#10;World capitals&#10;Human body facts&#10;Cricket trivia&#10;Space facts">${esc(QZ.batchTopics || "")}</textarea>
      </div>
      <div id="qzBatchBox">${qzBatchHtml()}</div>
    </div>`;
  if (qzInputKind() === "math") return `${mode}
    <div class="qz-card qz-input">
      <div class="qz-input-foot qz-odd">
        <p><b>Math challenge.</b> Auto-made sums with three answers each, from quick addition up to order of operations, roots and algebra. "Easy to impossible" splits the video into four levels with their own colors. Or paste your own sums below: answers and wrong options are worked out for you.</p>
        <label>Questions <input id="qzMathCount" type="number" min="1" max="100" value="40" aria-label="Number of questions"></label>
        <select id="qzMathDiff" aria-label="Difficulty">
          <option value="ramp">Easy to impossible</option><option value="easy">Easy</option><option value="medium">Medium</option><option value="hard">Hard</option><option value="expert">Impossible</option>
        </select>
        <button class="btn primary" data-act="qz-math">${ic("sparkles")}Make questions</button>
        <button class="btn sm ghost" data-act="qz-math-sample">Load example</button>
        <textarea id="qzMathText" class="qz-raw qz-words" spellcheck="false" aria-label="Your own sums" placeholder="Optional: paste your own sums, one per line, e.g.&#10;12 x 6&#10;144 / 12&#10;25% of 80&#10;3x + 5 = 20, x = ? | 5   (add the answer after | for anything else)&#10;Your list replaces the question count, in the order you type it."></textarea>
      </div>
    </div>`;
  if (qzInputKind() === "word") return `${mode}
    <div class="qz-card qz-input">
      <div class="qz-input-foot qz-odd">
        <p><b>Guess the Word.</b> Each puzzle shows a word with missing letters, like A _ _ L E, and reveals it after the countdown. Use the built-in word lists, or type your own words.</p>
        <label>Words <input id="qzWordCount" type="number" min="1" max="60" value="20" aria-label="Number of words"></label>
        <select id="qzWordCat" aria-label="Category">
          ${QZ_WORD_CATS.map(([v, l]) => `<option value="${v}">${l}</option>`).join("")}
        </select>
        <select id="qzWordDiff" aria-label="Difficulty">
          <option value="ramp">Easy to expert</option><option value="easy">Easy</option><option value="medium">Medium</option><option value="hard">Hard</option><option value="expert">Expert</option>
        </select>
        <button class="btn primary" data-act="qz-wordguess">${ic("sparkles")}Make puzzles</button>
        <button class="btn sm ghost" data-act="qz-word-sample">Load example</button>
        <textarea id="qzWords" class="qz-raw qz-words" spellcheck="false" aria-label="Your own words" placeholder="Optional: your own words, one per line. Add a hint after |, e.g.&#10;APPLE | fruit&#10;GUITAR | instrument&#10;Your list replaces the category and word count."></textarea>
      </div>
    </div>`;
  if (qzOddMode()) return `${mode}
    <div class="qz-card qz-input">
      <div class="qz-input-foot qz-odd">
        <p><b>Find the Odd One Out.</b> No text needed: makes grid puzzles of lookalike numbers or letters with one hidden odd character.</p>
        <label>Levels <input id="qzOddCount" type="number" min="1" max="60" value="20" aria-label="Number of puzzles"></label>
        <select id="qzOddSet" aria-label="Characters">
          <option value="mixed">Numbers &amp; letters</option><option value="numbers">Numbers</option><option value="letters">Letters</option><option value="colors">Colour shades</option>
        </select>
        <select id="qzOddDiff" aria-label="Difficulty">
          <option value="ramp">Easy to expert</option><option value="easy">Easy</option><option value="medium">Medium</option><option value="hard">Hard</option><option value="expert">Expert</option>
        </select>
        <button class="btn primary" data-act="qz-oddone">${ic("sparkles")}Generate puzzles</button>
      </div>
    </div>`;
  return `${mode}
    <div class="qz-card qz-input">
      <div class="qz-toolbar">
        <button class="btn sm" data-act="qz-clean" title="Remove Markdown, emoji, ### and *** clutter">${ic("sparkles")}Clean up text</button>
        <button class="btn sm ghost" data-act="qz-sample">Load example</button>
        <button class="btn sm ghost" data-act="qz-clear" ${P.raw_input ? "" : "disabled"}>${ic("x")}Clear</button>
        <span class="qz-count" id="qzCount">${P.raw_input.length.toLocaleString()} characters · ${lines} lines</span>
      </div>
      <textarea id="qzRaw" class="qz-raw" data-qf="raw_input" spellcheck="false" placeholder="Paste your whole quiz here. Numbered questions, A/B/C/D options, &quot;Answer: B&quot;, explanations — any common layout works.">${esc(P.raw_input)}</textarea>
      <div class="qz-input-foot">
        <p>Most quizzes are read by fixed rules, instantly. Only blocks the rules can't read go to your local Ollama model, one at a time. Nothing is sent to the cloud. Answers are never guessed.</p>
        <button class="btn primary" data-act="qz-parse" ${parsing ? "disabled" : ""}>${ic("sparkles")}${parsing ? "Parsing…" : "Parse quiz"}</button>
      </div>
      <div id="qzCleanNote">${qzCleanHtml()}</div>
      <div id="qzParse">${qzParseHtml()}</div>
    </div>`;
}

function qzCleanSummary(changes) {
  return Object.entries(changes || {}).sort((a, b) => b[1] - a[1]).map(([k, n]) => `${n} ${k.replace(/\s*\(.*\)/, "").toLowerCase()}`).join(" · ");
}

function qzCleanHtml() {
  const c = QZ.cleaned;
  if (!c || c.after !== QZ.project.raw_input) return "";
  return `<div class="qz-alert good">${ic("check")}<span><b>Text cleaned.</b> Removed ${esc(qzCleanSummary(c.changes))}.</span>
    <button class="btn sm ghost" data-act="qz-clean-undo">Undo</button></div>`;
}

function qzVoiceCurrent() {
  const id = QZ.project.settings.voice.voice || "";
  return id || (QZ.voices.some(v => v.id === "kokoro:af_bella") ? "kokoro:af_bella" : "");
}

function qzVoiceInner() {
  const cur = qzVoiceCurrent();
  const idx = QZ.voices.findIndex(v => v.id === cur);
  const curV = QZ.voices[idx];
  const playIcon = id => QZ.voiceLoading === id ? `<i class="qz-vspin"></i>` : ic(QZ.voicePlaying === id ? "pause" : "play");
  const playLabel = (id, name) => `${QZ.voicePlaying === id ? "Stop" : "Play"} ${esc(name)} sample`;
  let list = "";
  if (QZ.voiceOpen) {
    let group = "";
    list = `<div class="qz-vlist" id="qzVoiceList">${QZ.voices.map(v => {
      const head = v.group !== group ? `<h5>${esc(group = v.group || "Other")}</h5>` : "";
      const on = v.id === cur;
      return `${head}<div class="qz-vrow ${on ? "on" : ""} ${QZ.voicePlaying === v.id ? "playing" : ""}">
        <button class="qz-vplay" data-act="qz-voice-play" data-v="${esc(v.id)}" aria-label="${playLabel(v.id, v.label || v.name)}">${playIcon(v.id)}</button>
        <button class="qz-vname" data-act="qz-voice-pick" data-v="${esc(v.id)}" aria-pressed="${on}">${esc(v.label || v.name)}${v.gender ? `<small>${esc(v.gender)}</small>` : ""}</button>
        ${on ? `<span class="qz-vcheck">${ic("check")}</span>` : ""}
      </div>`;
    }).join("")}</div>`;
  }
  return `
    <div class="qz-voice-bar">
      <button class="icon-btn" data-act="qz-voice-step" data-v="-1" title="Previous voice" aria-label="Previous voice"><span class="qz-chev left">${ic("caret")}</span></button>
      <button class="qz-voice-pick" data-act="qz-voice-toggle" aria-expanded="${Boolean(QZ.voiceOpen)}">
        <b>${esc(curV ? curV.label || curV.name : "System default voice")}</b><small>${esc(curV ? [curV.group, curV.gender].filter(Boolean).join(" · ") : "")}</small>
        <span class="qz-chev">${ic("caret")}</span>
      </button>
      <button class="icon-btn" data-act="qz-voice-step" data-v="1" title="Next voice" aria-label="Next voice"><span class="qz-chev right">${ic("caret")}</span></button>
      <button class="btn sm" data-act="qz-voice-play" data-v="${esc(cur)}">${playIcon(cur)}${QZ.voicePlaying === cur ? "Stop" : "Play"}</button>
    </div>
    ${list}
    <small class="qz-voice-note">${idx >= 0 ? `Voice ${idx + 1} of ${QZ.voices.length} · ` : ""}Every voice reads the same short test question.</small>`;
}

function qzVoiceRedraw() {
  const el = $("#qzVoiceField");
  if (!el) return;
  const top = $("#qzVoiceList")?.scrollTop;
  put(el, qzVoiceInner());
  const list = $("#qzVoiceList");
  if (list && top != null) list.scrollTop = top;
}

function qzVoiceStop() {
  QZ.voiceAudio?.pause();
  QZ.voicePlaying = null;
}

async function qzVoicePlay(id) {
  if (QZ.voicePlaying === id) { qzVoiceStop(); qzVoiceRedraw(); return; }
  qzVoiceStop();
  const v = QZ.project.settings.voice;
  const key = `${id}|${v.rate}`;
  QZ.voiceCache = QZ.voiceCache || {};
  QZ.voiceReq = id;
  QZ.voiceLoading = QZ.voiceCache[key] ? null : id;
  qzVoiceRedraw();
  try {
    if (!QZ.voiceCache[key]) {
      const r = await fetch("/api/quiz/voices/preview", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ voice: id, rate: v.rate }) });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `Error ${r.status}`);
      QZ.voiceCache[key] = URL.createObjectURL(await r.blob());
    }
    if (QZ.voiceReq !== id) return;
    const audio = QZ.voiceAudio || (QZ.voiceAudio = new Audio());
    audio.onended = () => { if (QZ.voicePlaying === id) { QZ.voicePlaying = null; qzVoiceRedraw(); } };
    audio.src = QZ.voiceCache[key];
    audio.volume = Math.max(0, Math.min(1, v.volume ?? 1));
    QZ.voicePlaying = id;
    await audio.play().catch(err => {
      if (err.name === "AbortError" || QZ.voiceReq !== id) return;
      QZ.voicePlaying = null;
      toast("Your browser blocked the sound. Press play again.", "warn");
    });
  } catch (err) {
    if (QZ.voiceReq === id) toast(err.message, "bad", "Could not play sample");
  } finally {
    if (QZ.voiceReq === id) { QZ.voiceLoading = null; qzVoiceRedraw(); }
  }
}

function qzVoicePick(id, play) {
  QZ.project.settings.voice.voice = id;
  qzDirty();
  if (play) qzVoicePlay(id); else qzVoiceRedraw();
}

function qzVoiceStep(dir) {
  const n = QZ.voices.length;
  if (!n) return;
  const i = QZ.voices.findIndex(v => v.id === qzVoiceCurrent());
  qzVoicePick(QZ.voices[((i < 0 ? 0 : i + dir) + n) % n].id, true);
  $("#qzVoiceList .qz-vrow.on")?.scrollIntoView({ block: "nearest" });
}

async function qzClean() {
  const P = QZ.project;
  if (!P.raw_input.trim()) { toast("Paste a quiz first.", "warn"); return; }
  try {
    const r = await send("/api/quiz/clean", { text: P.raw_input });
    if (!r.changed) { toast("The text is already clean.", "ok"); return; }
    QZ.cleaned = { before: P.raw_input, after: r.text, changes: r.changes };
    P.raw_input = r.text;
    qzDirty();
    drawQuiz();
  } catch (err) { toast(err.message, "bad", "Could not clean text"); }
}

function qzParseHtml() {
  const j = QZ.parse;
  if (!j) return "";
  if (j.status === "failed") return `<div class="qz-alert bad">${ic("warn")}<span>${esc(j.error || "Parsing failed")}</span></div>`;
  return `<div class="qz-progress"><div class="qz-bar"><i style="width:${Math.max(4, j.progress || 0)}%"></i></div><small>${esc(j.stage || "Working")}${j.detail ? ` · ${esc(j.detail)}` : ""}</small></div>`;
}

async function qzParse() {
  const P = QZ.project;
  if (!P.raw_input.trim()) { toast("Paste a quiz first.", "warn"); return; }
  if (P.quiz?.questions?.length && !(await ask("Replace questions?", "Replace the current questions with a fresh parse of the text?", "Replace"))) return;
  QZ.parse = { status: "running", progress: 2, stage: "Reading quiz" };
  drawQuiz();
  try {
    const { job_id } = await send("/api/quiz/parse", { text: P.raw_input });
    let j;
    for (;;) {
      await qzSleep(400);
      j = await api(`/api/quiz/jobs/${job_id}`);
      QZ.parse = j;
      const el = $("#qzParse");
      if (el) put(el, qzParseHtml());
      if (j.status === "completed") break;
      if (j.status === "failed") throw new Error(j.error || "Parsing failed");
    }
    const copy = j.result.copy || {};
    delete j.result.copy;
    P.quiz = j.result;
    if (!P.title || P.title === "Untitled quiz") P.title = j.result.title || P.title;
    for (const [k, v] of Object.entries(copy)) qzSetPath(P, `settings.${k}`, v);
    QZ.parse = null;
    QZ.step = "review";
    QZ.filter = j.result.stats.needs_attention ? "attention" : "all";
    await qzSave();
    drawQuiz();
    const st = j.result.stats;
    const reused = j.result.questions.filter(x => x.usedBefore).length;
    toast(`${st.total} questions found, ${st.needs_attention} need attention${reused ? `, ${reused} used in earlier videos` : ""}.`, st.needs_attention || reused ? "warn" : "ok", "Quiz parsed");
  } catch (err) {
    QZ.parse = { status: "failed", error: err.message };
    drawQuiz();
  }
}

async function qzPollInto(jobId) {
  for (;;) {
    await qzSleep(600);
    const j = await api(`/api/quiz/jobs/${jobId}`);
    QZ.parse = j;
    const el = $("#qzParse");
    if (el) put(el, qzParseHtml());
    if (j.status === "completed") return j;
    if (j.status === "failed") throw new Error(j.error || "Failed");
  }
}

async function qzGenerate() {
  const P = QZ.project;
  const topic = $("#qzGenTopic").value.trim();
  if (!topic) { toast("Type a topic first.", "warn"); $("#qzGenTopic").focus(); return; }
  if (P.quiz?.questions?.length && !(await ask("Replace questions?", "Replace the current questions with AI-generated ones?", "Replace"))) return;
  const body = { topic, count: +$("#qzGenCount").value || 10, difficulty: $("#qzGenDiff").value, options: $("#qzGenOpts").value === "tf" ? 2 : +$("#qzGenOpts").value, kind: $("#qzGenOpts").value === "tf" ? "tf" : "mcq", language: $("#qzGenLang").value.trim() || "English" };
  QZ.parse = { status: "running", progress: 2, stage: "AI is writing questions" };
  drawQuiz();
  try {
    const { job_id } = await send("/api/quiz/generate", body);
    const j = await qzPollInto(job_id);
    P.quiz = j.result;
    if (!P.title || P.title === "Untitled quiz") P.title = j.result.title || topic;
    QZ.parse = null;
    QZ.step = "review";
    QZ.filter = "all";
    await qzSave();
    drawQuiz();
    toast(`${j.result.stats.total} questions written. Run the AI fact-check before publishing.`, "ok", "Quiz generated");
  } catch (err) {
    QZ.parse = { status: "failed", error: err.message };
    drawQuiz();
  }
}

async function qzFactCheck() {
  const P = QZ.project;
  if (QZ.factBusy || !P.quiz?.questions?.length) return;
  QZ.factBusy = true;
  drawQuiz();
  try {
    const { job_id } = await send("/api/quiz/factcheck", { quiz: P.quiz });
    const j = await qzWaitJob(job_id, jj => { const el = $("#qzFactStage"); if (el) el.textContent = `${jj.stage || "Checking"}${jj.detail ? ` · ${jj.detail}` : ""}`; });
    if (j.status !== "completed") throw new Error(j.error || "Fact-check failed");
    const qs = P.quiz.questions;
    const n = { agree: 0, disagree: 0, unsure: 0 };
    for (const c of j.result.checks) {
      const q = qs[c.index];
      if (!q || q.question !== c.question) continue;
      q.factCheck = c.factCheck;
      n[c.factCheck.status]++;
    }
    qzDirty();
    QZ.factBusy = false;
    if (n.disagree || n.unsure) QZ.filter = "attention";
    await qzRevalidate();
    toast(`${n.agree} agree, ${n.disagree} disagree, ${n.unsure} unsure.`, n.disagree ? "warn" : "ok", "AI fact-check");
  } catch (err) {
    QZ.factBusy = false;
    drawQuiz();
    toast(err.message, "bad", "Fact-check failed");
  }
}

function qzQuizText(list) {
  return list.map((q, k) => [`QUESTION ${k + 1}:`, q.question || "",
    ...(q.type === "open" || q.grid ? [] : (q.options || []).map(o => `${o.id}. ${o.text}`)),
    q.type === "open" ? `ANSWER: ${q.answer || ""}` : `CORRECT ANSWER: ${q.correctAnswer || ""}`,
    ...(q.explanation ? [`EXPLANATION: ${q.explanation}`] : [])].join("\n")).join("\n\n");
}

async function qzReplaceUsed(indexes, picked = false) {
  const P = QZ.project;
  if (QZ.usedBusy || !P.quiz?.questions?.length) return;
  QZ.usedBusy = true;
  drawQuiz();
  try {
    const { job_id } = await send("/api/quiz/replace-used", { quiz: P.quiz, ...(indexes ? { indexes } : {}) });
    const j = await qzWaitJob(job_id, jj => { const el = $("#qzUsedStage"); if (el) el.textContent = `${jj.stage || "Writing"}${jj.detail ? ` · ${jj.detail}` : ""}`; });
    if (j.status !== "completed") throw new Error(j.error || "Replace failed");
    const qs = P.quiz.questions, want = indexes ? indexes.length : qs.filter(q => q.usedBefore).length;
    if (j.result.category && !P.quiz.category) { P.quiz.category = j.result.category; qzDirty(); }
    let done = 0;
    for (const s of j.result.swaps) {
      if (qs[s.index]?.question !== s.question) continue;
      qs[s.index] = s.replacement;
      done++;
    }
    if (picked) qzSelClear();
    QZ.usedBusy = false;
    if (done) { qzEdited(); await qzRevalidate(); } else drawQuiz();
    const left = want - done;
    toast(done ? `Replaced ${done} ${picked ? "" : "used "}question${done === 1 ? "" : "s"}${left > 0 ? `, ${left} could not be replaced. Try again or edit them` : ""}. Run AI fact-check before you export. Ctrl+Z undoes it.`
      : "The AI did not return usable new questions. Check the AI engine in Settings and try again.", left > 0 ? "warn" : "ok", picked ? "Replace with AI" : "Replace used questions");
  } catch (err) {
    QZ.usedBusy = false;
    drawQuiz();
    toast(err.message, "bad", "Replace failed");
  }
}

function qzFixable(q) {
  const o = q.options || [];
  return !q.grid && q.type !== "open" && !!(q.question || "").trim() && (!q.correctAnswer || o.length < 2 || o.some(x => !(x.text || "").trim()));
}

async function qzAiJob(kind, url, body) {
  QZ.aiBusy = kind;
  drawQuiz();
  try {
    const { job_id } = await send(url, body);
    const j = await qzWaitJob(job_id, jj => { const el = $("#qzAiStage"); if (el) el.textContent = `${jj.stage || "Writing"}${jj.detail ? ` · ${jj.detail}` : ""}`; });
    if (j.status !== "completed") throw new Error(j.error || "The AI job failed");
    return j.result;
  } finally { QZ.aiBusy = null; }
}

async function qzAddMore(n) {
  const P = QZ.project;
  if (QZ.aiBusy || !P.quiz?.questions?.length) return;
  try {
    const r = await qzAiJob("more", "/api/quiz/add-more", { quiz: P.quiz, count: n });
    if (r.category && !P.quiz.category) P.quiz.category = r.category;
    const qs = P.quiz.questions, first = qs.length;
    qs.push(...r.questions);
    QZ.filter = "all"; QZ.qsearch = ""; QZ.openQ = first;
    qzEdited(); await qzRevalidate();
    $(`[data-qcard="${first}"]`)?.scrollIntoView({ block: "center" });
    toast(`Added ${r.questions.length} question${r.questions.length === 1 ? "" : "s"} on “${P.quiz.category}”${r.questions.length < n ? `. The AI made only ${r.questions.length} new ones` : ""}. Run AI fact-check before you export. Ctrl+Z undoes it.`,
      r.questions.length < n ? "warn" : "ok", "Added with AI");
  } catch (err) { drawQuiz(); toast(err.message, "bad", "Could not add questions"); }
}

async function qzFixAi() {
  const P = QZ.project;
  const want = (P.quiz?.questions || []).filter(qzFixable).length;
  if (QZ.aiBusy || !want) return;
  try {
    const r = await qzAiJob("fix", "/api/quiz/fix", { quiz: P.quiz });
    const qs = P.quiz.questions;
    let done = 0;
    for (const s of r.swaps) { if (qs[s.index]?.question === s.question) { qs[s.index] = s.replacement; done++; } }
    if (done) { qzEdited(); await qzRevalidate(); } else drawQuiz();
    const left = want - done;
    toast(done ? `Completed ${done} question${done === 1 ? "" : "s"}${left ? `. ${left} could not be fixed: they may be headings or need your own text` : ""}. Check the answers it picked, or run AI fact-check. Ctrl+Z undoes it.`
      : "The AI could not complete these questions. They may be headings: delete them or type the options yourself.", left ? "warn" : "ok", "Fix with AI");
  } catch (err) { drawQuiz(); toast(err.message, "bad", "Fix failed"); }
}

async function qzOddOne() {
  const P = QZ.project;
  if (P.quiz?.questions?.length && !(await ask("Replace questions?", "Replace the current questions with new odd-one-out puzzles?", "Replace"))) return;
  try {
    const quiz = await send("/api/quiz/oddone", { count: +$("#qzOddCount").value, charset: $("#qzOddSet").value, difficulty: $("#qzOddDiff").value });
    P.quiz = quiz;
    if (!P.title || P.title === "Untitled quiz") P.title = quiz.title;
    QZ.step = "review";
    QZ.filter = "all";
    await qzSave();
    drawQuiz();
    toast(`${quiz.stats.total} puzzles ready.`, "ok", "Odd one out");
  } catch (err) { toast(err.message, "bad", "Could not make puzzles"); }
}

async function qzWordGuess() {
  const P = QZ.project;
  if (P.quiz?.questions?.length && !(await ask("Replace questions?", "Replace the current questions with new guess-the-word puzzles?", "Replace"))) return;
  try {
    const quiz = await send("/api/quiz/wordguess", { count: +$("#qzWordCount").value, category: $("#qzWordCat").value, difficulty: $("#qzWordDiff").value, words: $("#qzWords").value });
    P.quiz = quiz;
    if (!P.title || P.title === "Untitled quiz") P.title = quiz.title;
    if (!String(P.settings.template).startsWith("wg_")) P.settings.template = QZ.options.word_templates?.[0]?.id || P.settings.template;
    QZ.step = "review";
    QZ.filter = "all";
    await qzSave();
    drawQuiz();
    toast(`${quiz.stats.total} puzzles ready.`, "ok", "Guess the word");
  } catch (err) { toast(err.message, "bad", "Could not make puzzles"); }
}

async function qzWordList(ai, btn) {
  const P = QZ.project;
  if (QZ.wlBusy) return;
  const topic = ai ? $("#qzWlTopic").value.trim() : "";
  if (ai && !topic) { toast("Type a topic first, e.g. math terms.", "warn"); $("#qzWlTopic").focus(); return; }
  if (P.quiz?.questions?.length && !(await ask("Replace questions?", "Replace the current questions with a new word list?", "Replace"))) return;
  const count = +$("#qzWlCount").value, difficulty = $("#qzWlDiff").value;
  QZ.wlBusy = true;
  if (btn) btn.disabled = true;
  try {
    let quiz;
    if (ai) {
      const stage = $("#qzWlStage");
      if (stage) stage.textContent = "Picking words…";
      const { job_id } = await send("/api/quiz/wordlist-ai", { topic, count, difficulty, language: $("#qzWlLang").value.trim() || "English" });
      const j = await qzWaitJob(job_id, jj => { const el = $("#qzWlStage"); if (el) el.textContent = jj.stage || "Working…"; });
      if (j.status !== "completed") throw new Error(j.error || "Could not pick words");
      quiz = j.result;
    } else quiz = await send("/api/quiz/wordguess", { count, category: $("#qzWlCat").value, difficulty, words: $("#qzWlWords").value });
    P.quiz = quiz;
    if (!P.title || P.title === "Untitled quiz") P.title = quiz.title;
    if (!String(P.settings.template).startsWith("wl_")) { P.settings.template = QZ.options.list_templates?.[0]?.id || P.settings.template; (P.settings.timing ||= {}).reveal = 1; }
    QZ.inputMode = "wordlist"; QZ.step = "review"; QZ.filter = "all";
    await qzSave();
    drawQuiz();
    toast(`${quiz.stats.total} words ready.`, "ok", "Word list");
  } catch (err) {
    toast(err.message, "bad", "Could not make the list");
    if (btn?.isConnected) btn.disabled = false;
    const el = $("#qzWlStage"); if (el) el.textContent = "Write words with AI";
  } finally { QZ.wlBusy = false; }
}

async function qzMathQuiz() {
  const P = QZ.project;
  if (P.quiz?.questions?.length && !(await ask("Replace questions?", "Replace the current questions with a new math challenge?", "Replace"))) return;
  try {
    const quiz = await send("/api/quiz/math", { count: +$("#qzMathCount").value, difficulty: $("#qzMathDiff").value, text: $("#qzMathText").value });
    P.quiz = quiz;
    if (!P.title || P.title === "Untitled quiz") P.title = quiz.title;
    if (!String(P.settings.template).startsWith("mt_")) P.settings.template = QZ.options.math_templates?.[0]?.id || P.settings.template;
    QZ.step = "review";
    QZ.filter = "all";
    await qzSave();
    drawQuiz();
    toast(`${quiz.stats.total} questions ready.`, "ok", "Math challenge");
  } catch (err) { toast(err.message, "bad", "Could not make questions"); }
}

/* ---------- Batch production ---------- */
function qzBatchHtml() {
  const b = QZ.batch;
  if (!b) return "";
  const rows = (b.items || []).map(item => {
    const detail = item.status === "done" ? esc(item.export?.path || item.folder || "")
      : item.status === "failed" ? esc(item.error || "Failed")
      : esc(item.stage || item.status);
    return `<div class="qz-alert ${item.status === "done" ? "good" : item.status === "failed" ? "bad" : ""}">
      <span><b>${item.index + 1}. ${esc(item.topic)}</b> — ${esc(item.status)}<br><small>${detail}</small></span></div>`;
  }).join("");
  const counts = Object.entries(b.counts || {}).map(([k, v]) => `${v} ${k}`).join(" · ");
  return `<p><b>Batch ${esc(b.id)}</b> — ${esc(b.status)}${counts ? ` (${esc(counts)})` : ""}<br>
    <small>Output folder: ${esc(b.output_dir || "")}</small></p>${rows}`;
}

async function qzBatchStart() {
  const topics = $("#qzBatchTopics").value.split("\n").map(s => s.trim()).filter(Boolean);
  QZ.batchTopics = $("#qzBatchTopics").value;
  if (!topics.length) { toast("Add at least one topic, one per line.", "warn"); $("#qzBatchTopics").focus(); return; }
  try {
    QZ.batch = await send("/api/quiz/batch", {
      type: $("#qzBatchType").value, topics, count: +$("#qzBatchCount").value || 10,
    });
    drawQuiz();
    toast(`${topics.length} videos queued. They will be made one at a time.`, "ok", "Batch started");
    qzBatchPoll();
  } catch (err) { toast(err.message, "bad", "Could not start batch"); }
}

async function qzBatchPoll() {
  if (QZ.batchPolling || !QZ.batch) return;
  QZ.batchPolling = true;
  try {
    while (QZ.batch && ["queued", "running"].includes(QZ.batch.status)) {
      await qzSleep(2000);
      try { QZ.batch = await api(`/api/quiz/batch/${QZ.batch.id}`); } catch { break; }
      const box = $("#qzBatchBox");
      if (box) put(box, qzBatchHtml());
    }
    if (QZ.batch?.status === "completed") {
      const done = QZ.batch.counts?.done || 0, failed = QZ.batch.counts?.failed || 0;
      toast(`${done} done${failed ? `, ${failed} failed (see list)` : ""}. Files are in the batch folder.`,
        failed ? "warn" : "ok", "Batch finished");
      qzLoadList();
    }
    if (qzInputKind() === "batch") drawQuiz();
  } finally { QZ.batchPolling = false; }
}

async function qzBatchCancel() {
  if (!QZ.batch) return;
  try { QZ.batch = await send(`/api/quiz/batch/${QZ.batch.id}/cancel`, {}); drawQuiz(); qzBatchPoll(); }
  catch (err) { toast(err.message, "bad", "Could not cancel batch"); }
}

/* ---------- Step 2: Review */
function qzReviewHtml() {
  const quiz = QZ.project.quiz;
  const qs = quiz.questions || [];
  const st = quiz.stats || {};
  const cleanNote = Object.keys(quiz.cleanup || {}).length ? [`Cleaned before reading: ${qzCleanSummary(quiz.cleanup)}.`] : [];
  const skew = st.answer_skew ? [`Most correct answers are ${st.answer_skew}. Viewers may spot the pattern.`] : [];
  const notes = [...cleanNote, ...skew, ...(quiz.notes || [])].map(n => `<li>${esc(n)}</li>`).join("");
  const used = qs.filter(q => q.usedBefore);
  if (QZ.filter === "used" && !used.length) QZ.filter = "all";
  const compact = qzCompact(qs.length);
  const nIssues = qs.filter(qzIsIssue).length;
  const nFix = qs.filter(qzFixable).length;
  const busy = QZ.aiBusy;
  const h = qzHist();
  h.cur ??= qzSnap();
  return `
    <div class="qz-stats">
      <p class="qz-rsum"><b>${st.total ?? 0}</b> question${st.total === 1 ? "" : "s"} · <span class="good">${st.valid ?? 0} ready</span>${st.needs_attention ? ` · <span class="bad">${st.needs_attention} need attention</span>` : ""}${st.three_option && st.four_option ? ` · ${st.four_option} with 4 options, ${st.three_option} with 3` : ""}</p>
      ${qzSpreadHtml(qs)}
      <span class="qz-undo">
        <button class="icon-btn" data-act="qz-undo" title="Undo (Ctrl+Z)" ${h.undo.length ? "" : "disabled"}>${ic("undo")}</button>
        <button class="icon-btn qz-redo" data-act="qz-redo" title="Redo (Ctrl+Shift+Z)" ${h.redo.length ? "" : "disabled"}>${ic("undo")}</button>
      </span>
      <div class="qz-filter seg" role="group" aria-label="Filter questions">
        <button data-act="qz-filter" data-v="all" aria-pressed="${QZ.filter === "all"}">All</button>
        <button data-act="qz-filter" data-v="attention" aria-pressed="${QZ.filter === "attention"}">Needs attention</button>
        ${used.length ? `<button data-act="qz-filter" data-v="used" aria-pressed="${QZ.filter === "used"}">Used before (${used.length})</button>` : ""}
      </div>
    </div>
    ${notes ? `<ul class="qz-notes">${notes}</ul>` : ""}
    ${used.length ? `<ul class="qz-notes"><li>${used.length} question${used.length === 1 ? " was" : "s were"} already used in earlier videos. Copy them, or let AI write new ones in their place.</li></ul>
    <div class="qz-export-actions">
      <button class="btn sm" data-act="qz-copy-used">${ic("copy")}Copy used questions</button>
      <button class="btn sm" data-act="qz-replace-used" ${QZ.usedBusy ? "disabled" : ""} title="Your AI engine writes a new question on the same subject and difficulty for each used one">${ic("sparkles")}${QZ.usedBusy ? `<span id="qzUsedStage">Writing…</span>` : `Replace all ${used.length} with AI`}</button>
    </div>` : ""}
    ${st.answer_skew ? `<button class="btn sm" data-act="qz-shuffle-all">${ic("shuffle")}Shuffle options in every question</button>` : ""}
    <div class="qz-listbar">
      ${qs.length > 1 ? `<span id="qzSelAll">${qzSelAllHtml()}</span>` : ""}
      <label class="qz-cat" title="The AI uses this to write, replace and fix questions that fit your quiz">${ic("bookmark")}<span>Category</span>
        <input data-qf="quiz.category" value="${esc(quiz.category || "")}" maxlength="60" placeholder="Found by AI on first use" aria-label="Quiz category"></label>
      ${qs.length > 1 ? `<label class="qz-qsearch">${ic("search")}<input id="qzQSearch" type="search" placeholder="Search questions and answers" aria-label="Search questions" value="${esc(QZ.qsearch || "")}"></label>
      ${nIssues ? `<button class="btn sm" data-act="qz-next-issue" title="Jump to the next question that needs attention or was used before">${ic("warn")}Next issue (${nIssues})</button>` : ""}
      ${nFix ? `<button class="btn sm" data-act="qz-fix-ai" ${busy ? "disabled" : ""} title="AI fills empty options and picks the correct answer. Your own text is kept">${ic("sparkles")}${busy === "fix" ? `<span id="qzAiStage">Fixing…</span>` : `Fix ${nFix} with AI`}</button>` : ""}
      <div class="seg" role="group" aria-label="Question view">
        <button data-act="qz-view" data-v="list" aria-pressed="${compact}">List</button>
        <button data-act="qz-view" data-v="cards" aria-pressed="${!compact}">Cards</button>
      </div>` : ""}
    </div>
    <div id="qzSelBar">${qzSelBarHtml()}</div>
    <div class="qz-qlist" id="qzList">${qzListHtml()}</div>
    <section class="qz-card qz-copybox">${qzCardHead("Intro, outro, hook &amp; thumbnail text <small>(optional)</small>", "Paste your own lines in any layout and each one goes to the right place. Rough notes are sorted by AI. Leave it empty and fresh text is written for this quiz.",
      `<span class="qz-head-btns"><button class="btn sm ghost" data-act="qz-copy-example">Load example</button><button class="btn sm ghost" data-act="qz-copy-clear">Clear</button></span>`)}
      <textarea id="qzCopyText" class="qz-raw qz-copy-raw" spellcheck="false" placeholder="INTRO&#10;Title: World Capitals Challenge&#10;&#10;HOOK&#10;Line 1: Only 2% get all 10 right&#10;&#10;THUMBNAIL&#10;Headline: Only 1% get 10/10">${esc(QZ.copyText || "")}</textarea>
    </section>
    <div class="qz-review-foot">
      <details class="qz-more qz-add">
        <summary class="btn">${ic("plus")}${busy === "more" ? `<span id="qzAiStage">Writing…</span>` : "Add question"} ${ic("caret")}</summary>
        <div class="qz-more-menu up">
          <button class="btn ghost" data-act="qz-qadd">Multiple choice</button>
          <button class="btn ghost" data-act="qz-qadd" data-kind="tf">True / False</button>
          <button class="btn ghost" data-act="qz-qadd" data-kind="open">Open answer</button>
          ${qs.length ? `<hr><small class="qz-menu-label">With AI${quiz.category ? `, on “${esc(quiz.category)}”` : ", same category"}</small>
          ${[5, 10].map(n => `<button class="btn ghost" data-act="qz-add-ai" data-n="${n}" ${busy ? "disabled" : ""}>${ic("sparkles")}${n} more questions</button>`).join("")}` : ""}
        </div>
      </details>
      ${qs.some(q => q.options?.length) ? `<button class="btn" data-act="qz-factcheck" ${QZ.factBusy ? "disabled" : ""} title="Your AI engine answers each question blind and flags any it disagrees with">${ic("check")}${QZ.factBusy ? `<span id="qzFactStage">Checking…</span>` : "AI fact-check"}</button>` : ""}
      <span class="qz-spacer"></span>
      ${quiz.confirmed ? `<span class="qz-ok">${ic("check")}Confirmed</span>` : ""}
      <button class="btn primary" data-act="qz-confirm">${ic("check")}Confirm quiz &amp; design video</button>
    </div>`;
}

function qzCompact(n) {
  if (QZ.compact === undefined) { try { const v = localStorage.getItem("qzCompact"); QZ.compact = v == null ? null : v === "1"; } catch { QZ.compact = null; } }
  return QZ.compact ?? n > 12;
}

function qzIsIssue(q) {
  return q.validationStatus !== "valid" || !!q.usedBefore || (q.factCheck && q.factCheck.status === "disagree");
}

function qzShownIdx() {
  const qs = QZ.project.quiz?.questions || [];
  const term = (QZ.qsearch || "").trim().toLowerCase();
  const hit = q => !term || [q.question, q.answer, q.explanation, ...(q.options || []).map(o => o.text)].some(t => String(t || "").toLowerCase().includes(term));
  return qs.map((q, i) => i).filter(i => hit(qs[i]) && (QZ.filter === "all" || (QZ.filter === "used" ? qs[i].usedBefore
    : qs[i].validationStatus !== "valid" || (qs[i].factCheck && qs[i].factCheck.status !== "agree"))));
}

const qzPicked = () => (QZ.sel ||= new Set());

function qzSelClear() { QZ.sel = new Set(); QZ.selLast = null; }

function qzSelBarHtml() {
  const qs = QZ.project.quiz?.questions || [], sel = [...qzPicked()].filter(i => i < qs.length);
  if (!sel.length) return "";
  const canAi = sel.some(i => (qs[i].options || []).length >= 2 && !qs[i].grid);
  return `
    <div class="qz-selbar" role="toolbar" aria-label="Selected questions">
      <b>${sel.length} selected</b>
      <button class="btn sm ghost" data-act="qz-sel-none">Clear</button>
      <span class="qz-spacer"></span>
      <select id="qzSelDiff" aria-label="Set difficulty for selected questions">
        <option value="" selected disabled>Set difficulty…</option>
        ${["easy", "medium", "hard", "expert", "none"].map(d => `<option value="${d}">${d === "none" ? "No difficulty" : d[0].toUpperCase() + d.slice(1)}</option>`).join("")}
      </select>
      ${canAi ? `<button class="btn sm" data-act="qz-sel-ai" ${QZ.usedBusy ? "disabled" : ""} title="AI writes a new question in the same category for each selected one">${ic("sparkles")}${QZ.usedBusy ? `<span id="qzUsedStage">Writing…</span>` : "Replace with AI"}</button>` : ""}
      <button class="btn sm qz-danger" data-act="qz-sel-del">${ic("trash")}Delete</button>
    </div>`;
}

function qzSelAllHtml() {
  const shown = qzShownIdx(), sel = qzPicked();
  const n = shown.filter(i => sel.has(i)).length;
  return `<label class="qz-selall" title="Select every question in this list"><input type="checkbox" data-act="qz-sel-all" ${n && n === shown.length ? "checked" : ""} ${shown.length ? "" : "disabled"} aria-label="Select all shown questions">All</label>`;
}

function qzSelRedraw() {
  const list = $("#qzList"), bar = $("#qzSelBar"), all = $("#qzSelAll");
  if (list) put(list, qzListHtml());
  if (bar) put(bar, qzSelBarHtml());
  if (all) put(all, qzSelAllHtml());
}

function qzListHtml() {
  const qs = QZ.project.quiz.questions || [];
  const shown = qzShownIdx();
  const compact = qzCompact(qs.length);
  return shown.map(i => compact && QZ.openQ !== i ? qzRowHtml(qs[i], i) : qzQuestionHtml(qs[i], i)).join("")
    || `<div class="qz-empty">${(QZ.qsearch || "").trim() ? "No question matches that search." : QZ.filter === "all" ? "No questions yet. Add one below." : "Every question looks good."}</div>`;
}

function qzCheckHtml(i) {
  return `<input type="checkbox" class="qz-qcheck" data-act="qz-sel" data-qi="${i}" ${qzPicked().has(i) ? "checked" : ""} aria-label="Select question ${i + 1}">`;
}

function qzRowHtml(q, i) {
  const status = q.validationStatus || "valid";
  const pill = { valid: "Ready", needs_review: "Check this", invalid: "Incomplete" }[status] || status;
  const ans = q.grid ? "Grid puzzle" : q.type === "open" ? q.answer : (q.options || []).find(o => o.id === q.correctAnswer)?.text;
  return `
    <div class="qz-qrow-wrap ${qzPicked().has(i) ? "sel" : ""}" data-qcard="${i}">${qzCheckHtml(i)}
    <button class="qz-qrow ${status}" data-act="qz-qopen" data-qi="${i}" aria-expanded="false">
      <b>Q${i + 1}</b><span class="qz-qrow-pills"><span class="qz-pill ${status}">${pill}</span>${q.usedBefore ? `<span class="qz-pill needs_review">Used before</span>` : ""}</span>
      <span class="qz-qrow-text">${esc(q.question || "No question text")}</span>
      <small class="qz-qrow-ans">${ans ? `${q.correctAnswer && !q.grid && q.type !== "open" ? `${esc(q.correctAnswer)} · ` : ""}${esc(ans)}` : "No answer"}</small>
      <span class="qz-chev">${ic("caret")}</span>
    </button></div>`;
}

function qzQuestionHtml(q, i) {
  const status = q.validationStatus || "valid";
  const pill = { valid: "Ready", needs_review: "Check this", invalid: "Incomplete" }[status] || status;
  const n = (QZ.project.quiz.questions || []).length;
  const compact = qzCompact(n);
  const pid = QZ.project.id;
  const opts = (q.options || []).map((o, j) => `
    <div class="qz-opt ${q.correctAnswer === o.id ? "correct" : ""}">
      <input type="radio" name="qzc${i}" value="${o.id}" data-qi="${i}" data-qk="correct" ${q.correctAnswer === o.id ? "checked" : ""} aria-label="Mark ${o.id} as the correct answer">
      <span class="qz-letter">${o.id}</span>
      <input class="qz-opt-text" data-qi="${i}" data-qo="${j}" data-qk="opt" value="${esc(o.text)}" aria-label="Option ${o.id}" maxlength="300">
      ${o.image ? `<img class="qz-thumb sm" src="/api/quiz/projects/${pid}/assets/${esc(o.image)}" alt=""><button class="icon-btn" data-act="qz-unset" data-target="o:${i}:${j}" title="Remove image">${ic("x")}</button>` : ""}
      <button class="icon-btn" data-act="qz-optdel" data-qi="${i}" data-qo="${j}" title="Remove option" ${(q.options || []).length <= 2 ? "disabled" : ""}>${ic("trash")}</button>
    </div>`).join("");
  const issues = (q.issues || []).map(s => `<li>${esc(s)}</li>`).join("")
    + (q.usedBefore ? `<li>This question was already used in an earlier video: “${esc(q.usedBefore)}”. You can still keep it.</li>` : "");
  return `
    <article class="qz-q ${status}" data-qcard="${i}">
      <div class="qz-q-top">
        ${qzCheckHtml(i)}
        <span class="qz-grip" draggable="true" data-qgrip="${i}" title="Drag to reorder" aria-hidden="true">⋮⋮</span>
        <b>Q${i + 1}</b>
        <span class="qz-pill ${status}">${pill}</span>
        ${q.parsedBy === "llm" ? `<span class="qz-pill ai">Read by local AI</span>` : ""}
        ${q.generatedBy === "ai" ? `<span class="qz-pill ai">AI-written</span>` : ""}
        ${q.aiFixed ? `<span class="qz-pill ai" title="AI filled the missing options or answer">AI-completed</span>` : ""}
        ${q.factCheck ? `<span class="qz-pill ${{ agree: "valid", disagree: "needs_review", unsure: "ai" }[q.factCheck.status]}">${{ agree: "AI agrees", disagree: "AI disagrees", unsure: "AI unsure" }[q.factCheck.status]}</span>` : ""}
        ${q.usedBefore ? `<span class="qz-pill needs_review" title="Already used in an earlier exported video">Used before</span>
        <button class="btn sm ghost" data-act="qz-replace-used" data-qi="${i}" ${QZ.usedBusy ? "disabled" : ""} title="Let AI write a new question on the same subject">${ic("sparkles")}New question</button>` : ""}
        <span data-ovf="${i}">${qzOverflowPill(i)}</span>
        <span class="qz-spacer"></span>
        <button class="icon-btn" data-act="qz-qmove" data-qi="${i}" data-dir="-1" title="Move up" ${i === 0 ? "disabled" : ""}><span class="qz-chev up">${ic("caret")}</span></button>
        <button class="icon-btn" data-act="qz-qmove" data-qi="${i}" data-dir="1" title="Move down" ${i === n - 1 ? "disabled" : ""}><span class="qz-chev">${ic("caret")}</span></button>
        <button class="icon-btn" data-act="qz-upload" data-target="q:${i}" title="Add a question image">${ic("image")}</button>
        ${q.grid || q.type === "open" ? "" : `<button class="icon-btn" data-act="qz-qshuffle" data-qi="${i}" title="Shuffle options" aria-label="Shuffle options">${ic("shuffle")}</button>`}
        <button class="icon-btn" data-act="qz-qdup" data-qi="${i}" title="Duplicate">${ic("copy")}</button>
        <button class="icon-btn" data-act="qz-qdel" data-qi="${i}" title="Delete question">${ic("trash")}</button>
        ${compact ? `<button class="icon-btn" data-act="qz-qopen" data-qi="-1" title="Collapse" aria-expanded="true"><span class="qz-chev up">${ic("caret")}</span></button>` : ""}
      </div>
      <textarea class="qz-qtext" data-qi="${i}" data-qk="question" rows="2" placeholder="Question text" aria-label="Question ${i + 1}">${esc(q.question)}</textarea>
      ${q.image ? `<div class="qz-qimg"><img class="qz-thumb" src="/api/quiz/projects/${pid}/assets/${esc(q.image)}" alt=""><button class="btn sm ghost" data-act="qz-unset" data-target="q:${i}">Remove image</button>
        <select data-qi="${i}" data-qk="imageReveal" aria-label="How the image appears">${[["", "Show image normally"], ["zoom", "Zoomed in, pulls back by the reveal"], ["blur", "Blurred, clears by the reveal"]].map(([v, l]) => `<option value="${v}" ${(q.imageReveal || "") === v ? "selected" : ""}>${l}</option>`).join("")}</select></div>` : ""}
      ${q.grid ? `<p class="qz-grid-note">${q.grid.rows} × ${q.grid.cols} grid ${String(q.grid.base).startsWith("#") ? `of one colour · odd shade` : `of “${esc(q.grid.base)}” · odd one “${esc(q.grid.odd)}”`} at row ${q.grid.row + 1}, column ${q.grid.col + 1}</p>`
        : q.type === "open" ? `<label class="qz-field"><span>Answer (revealed after the countdown)</span><input class="qz-opt-text" data-qi="${i}" data-qk="answer" value="${esc(q.answer || "")}" maxlength="120" placeholder="e.g. A piano"></label>`
        : `<div class="qz-opts">${opts}</div>`}
      ${!q.grid && q.type !== "open" && (q.options || []).length < 6 ? `<button class="btn sm ghost" data-act="qz-optadd" data-qi="${i}">${ic("plus")}Add option</button>` : ""}
      <div class="qz-q-meta">
        <textarea data-qi="${i}" data-qk="explanation" rows="2" placeholder="Explanation (optional, shown after the reveal)" aria-label="Explanation">${esc(q.explanation || "")}</textarea>
        <select data-qi="${i}" data-qk="difficulty" aria-label="Difficulty">
          ${["", "easy", "medium", "hard", "expert"].map(d => `<option value="${d}" ${q.difficulty === d ? "selected" : ""}>${d ? d[0].toUpperCase() + d.slice(1) : "No difficulty"}</option>`).join("")}
        </select>
      </div>
      ${issues ? `<ul class="qz-issues">${issues}</ul>` : ""}
    </article>`;
}

async function qzRevalidate(redraw = true) {
  const P = QZ.project;
  if (!P.quiz) return;
  const confirmed = P.quiz.confirmed;
  const seq = QZ.vseq = (QZ.vseq || 0) + 1;
  try {
    const fresh = await send("/api/quiz/validate", { quiz: P.quiz });
    if (seq !== QZ.vseq) return;
    P.quiz = fresh;
    P.quiz.confirmed = confirmed;
  } catch (err) { toast(err.message, "bad"); return; }
  qzCheckOverflow();
  if (redraw && QZ.step === "review") {
    const y = $("#main").scrollTop;
    drawQuiz();
    $("#main").scrollTop = y;
  }
}

function qzEdited() {
  QZ.project.quiz.confirmed = false;
  qzHistPush();
  qzDirty();
}

function qzHist() {
  if (QZ.hist?.p !== QZ.project) QZ.hist = { p: QZ.project, undo: [], redo: [], cur: null, at: 0 };
  return QZ.hist;
}

function qzSnap() {
  return JSON.stringify(QZ.project.quiz?.questions || [], (k, v) => k === "issues" || k === "validationStatus" ? undefined : v);
}

function qzHistPush() {
  const h = qzHist(), snap = qzSnap(), now = Date.now();
  if (h.cur == null || snap === h.cur) { h.cur = snap; return; }
  if (now - h.at > 800) h.undo.push(h.cur);
  if (h.undo.length > 50) h.undo.shift();
  h.at = now; h.cur = snap; h.redo = [];
}

function qzUndo(redo) {
  const h = qzHist(), from = redo ? h.redo : h.undo;
  if (!from.length || !QZ.project.quiz) return;
  (redo ? h.undo : h.redo).push(h.cur);
  h.cur = from.pop(); h.at = 0;
  QZ.project.quiz.questions = JSON.parse(h.cur);
  qzSelClear();
  QZ.project.quiz.confirmed = false;
  qzDirty(); qzRevalidate();
}

function qzSpreadHtml(qs) {
  const ans = qs.filter(q => q.options?.length > 2 && q.correctAnswer).map(q => q.correctAnswer);
  if (ans.length < 3) return "";
  const letters = [...new Set(qs.flatMap(q => q.options?.length > 2 ? q.options.map(o => o.id) : []))].sort();
  const max = Math.max(...letters.map(l => ans.filter(a => a === l).length), 1);
  return `<div class="qz-spread" title="How often each letter is the correct answer">${letters.map(l => {
    const n = ans.filter(a => a === l).length;
    return `<span><i style="height:${Math.max(2, Math.round(n / max * 22))}px"></i><b>${l}</b><small>${n}</small></span>`;
  }).join("")}</div>`;
}

function qzNewQuestion() {
  return { question: "", options: [{ id: "A", text: "" }, { id: "B", text: "" }, { id: "C", text: "" }, { id: "D", text: "" }], correctAnswer: null, explanation: "", difficulty: "" };
}

function qzShuffle(q) {
  if (q.grid || !(q.options || []).length) return;
  for (let j = q.options.length - 1; j > 0; j--) { const k = Math.floor(Math.random() * (j + 1)); [q.options[j], q.options[k]] = [q.options[k], q.options[j]]; }
  qzRelabel(q);
}

function qzRelabel(q) { q.options.forEach((o, j) => { if (q.correctAnswer === o.id) o._c = 1; o.id = qzLetters[j]; }); q.correctAnswer = (q.options.find(o => o._c) || {}).id || null; q.options.forEach(o => delete o._c); }

async function qzConfirm() {
  await qzRevalidate(false);
  const q = QZ.project.quiz;
  if (!q.questions.length) { toast("Add at least one question.", "warn"); drawQuiz(); return; }
  if (q.stats.needs_attention) {
    QZ.filter = "attention";
    drawQuiz();
    toast(`${q.stats.needs_attention} question${q.stats.needs_attention === 1 ? "" : "s"} still need a correct answer or text.`, "warn", "Not ready yet");
    return;
  }
  const btn = $('[data-act="qz-confirm"]');
  if (btn) { btn.disabled = true; btn.textContent = (QZ.copyText || "").trim() ? "Placing your text…" : "Writing fresh text…"; }
  await qzApplyCopy();
  q.confirmed = true;
  await qzSave();
  QZ.step = "design";
  drawQuiz();
}

async function qzApplyCopy() {
  const P = QZ.project, text = (QZ.copyText || "").trim();
  try {
    const r = await send("/api/quiz/copy", { text, quiz: P.quiz, settings: P.settings });
    const names = { intro_title: "intro title", intro_subtitle: "intro subtitle", outro_title: "outro title", outro_subtitle: "outro message", outro_cta: "call to action",
      hook_text: "hook", hook_sub: "hook line 2", "thumbnail.headline": "thumbnail headline", "thumbnail.subline": "thumbnail line 2", "thumbnail.badge": "thumbnail badge" };
    for (const [k, v] of Object.entries(r.copy || {})) qzSetPath(P, `settings.${k}`, v);
    if (r.copy?.hook_text) P.settings.hook = true;
    if (!text) return;
    const placed = Object.keys(r.copy || {}).map(k => names[k] || k);
    if (placed.length) toast(`${r.ai ? "AI sorted your text. " : ""}Placed: ${placed.join(", ")}.`, "ok", "Text placed");
    if (r.unmatched?.length) toast(`${r.unmatched.length} line${r.unmatched.length === 1 ? "" : "s"} could not be placed: “${r.unmatched.slice(0, 2).join("”, “")}”. Label them like the example or turn on an AI engine.`, "warn", "Some text skipped");
  } catch (err) { toast(err.message, "bad", "Text not placed"); }
}

/* ---------- Step 3: Design */
function qzSel(path, values, labeler = v => QZ_LABELS[v] || v) {
  const cur = String(qzVal(path));
  return `<select data-qf="${path}" ${typeof qzVal(path) === "number" ? "data-num=\"1\"" : ""}>${values.map(v => `<option value="${esc(v)}" ${String(v) === cur ? "selected" : ""}>${esc(labeler(v))}</option>`).join("")}</select>`;
}
const QZ_STICK_WORDS = { pointing: "Points at it", presenting: "Presents it with an open hand", celebrating: "Jumps and cheers", happy: "Gives two thumbs up", encouraging: "Winks with a thumbs up",
  dancing: "Does a silly dance", laughing: "Laughs, holding his belly", clapping: "Claps for you",
  thinking: "Hand on chin (his own style)", scratching: "Scratches his head, confused", tapping: "Taps his head, working it out", shrugging: "Shrugs: no idea!" };
const qzWord = v => QZ_STICK_WORDS[v] || v;
const qzMixSel = (path, values, labeler = v => v) => qzSel(path, ["mix", ...values], v => v === "mix" ? "Mix (changes every question)" : labeler(v));
function qzStickSrc(id, play) {
  const st = QZ.project.settings.stickman || {};
  const q = new URLSearchParams({ character: id, gesture: st.gesture || "", celebration: st.celebration || "", phrase1: st.phrase1 || "", phrase2: st.phrase2 || "", think_pose: st.think_pose || "" });
  if (!play) q.set("still", "1");
  return `/api/quiz/stickman/preview?${q}`;
}

function qzStickCharsHtml() {
  const chars = QZ.options.stickman.characters || [], cur = QZ.project.settings.stickman.character || "mix";
  const mix = `<div class="qz-char" ${cur === "mix" ? `aria-current="true"` : ""}>
      <button class="qz-char-pick" role="radio" aria-checked="${cur === "mix"}" data-act="qz-stickchar" data-v="mix" title="A different stickman every question">
        <span class="qz-host-none">${ic("sparkles")}</span><b>Mix</b><small>A different stickman every question.</small></button>
    </div>`;
  return `<div class="qz-chars" role="radiogroup" aria-label="Stickman character">${mix}${chars.map(c => {
    const play = QZ.stickPlay === c.id;
    return `<div class="qz-char" ${cur === c.id ? `aria-current="true"` : ""}>
      <button class="qz-char-pick" role="radio" aria-checked="${cur === c.id}" data-act="qz-stickchar" data-v="${c.id}" title="${esc(c.about)}">
        <img src="${qzStickSrc(c.id, play)}" alt="" loading="lazy" data-char="${c.id}"><b>${esc(c.label)}</b><small>${esc(c.about)}</small></button>
      <button class="icon-btn qz-char-play" data-act="qz-stickplay" data-v="${c.id}" title="${play ? "Stop" : "Play"} ${esc(c.label)}" aria-label="${play ? "Stop" : "Play"} ${esc(c.label)} preview">${ic(play ? "pause" : "play")}</button>
    </div>`;
  }).join("")}</div>`;
}

function qzHostSrc(mode) {
  const st = QZ.project.settings.stickman || {};
  return `/api/quiz/stickman/explain-preview?${new URLSearchParams({ character: st.character || "classic", mode, side: st.explain_side || "left", bubble: st.explain_bubble || "none" })}`;
}

function qzHostHtml(s) {
  const O = QZ.options.stickman, cur = s.stickman?.explain || "mix";
  const modes = [{ id: "mix", label: "Mix", about: "A different pose every question." }, { id: "off", label: "No host", about: "Only the answer and explanation, no stickman." }, ...O.explain_modes];
  const sides = { left: "Left of the explanation", right: "Right of the explanation" };
  const bubble = v => v === "none" ? "No speech bubble" : v.charAt(0) + v.slice(1).toLowerCase();
  return `<span class="qz-sublabel">Pose</span>
    <div class="qz-chars qz-hosts" role="radiogroup" aria-label="Explanation host pose">${modes.map(m => `<div class="qz-char" ${cur === m.id ? `aria-current="true"` : ""}>
      <button class="qz-char-pick" role="radio" aria-checked="${cur === m.id}" data-act="qz-hostmode" data-v="${m.id}" title="${esc(m.about)}">
        ${m.id === "off" || m.id === "mix" ? `<span class="qz-host-none">${ic(m.id === "mix" ? "sparkles" : "x")}</span>` : `<img src="${qzHostSrc(m.id)}" alt="" loading="lazy">`}<b>${esc(m.label)}</b><small>${esc(m.about)}</small></button>
    </div>`).join("")}</div>
    ${cur !== "off" ? `<span class="qz-sublabel">Position and speech</span>
    <div class="qz-grid">
      ${cur !== "hold" ? `<label class="qz-field"><span>Stands</span>${qzMixSel("settings.stickman.explain_side", O.explain_sides, v => sides[v] || v)}</label>` : ""}
      <label class="qz-field"><span>Speech bubble</span>${qzMixSel("settings.stickman.explain_bubble", O.explain_bubbles, bubble)}</label>
    </div>
    <p class="qz-hint">Vertical videos: stands under the explanation. Wide videos: stands beside it. The sign holder always stands under it.</p>` : ""}`;
}

const QZ_FORMAT_LABELS = { "9:16": "Vertical 9:16 (Shorts, TikTok, Reels)", "16:9": "Landscape 16:9 (YouTube)", "1:1": "Square 1:1 (feeds)" };

function qzDefaultsHtml() {
  const O = QZ.options;
  QZ.dflt ||= qzClone(O.defaults);
  const d = QZ.dflt, f = (label, html) => `<label class="qz-field"><span>${label}</span>${html}</label>`;
  const tpl = id => (O.templates.find(t => t.id === id) || {}).label || id;
  const chars = Object.fromEntries((O.stickman?.characters || []).map(c => [c.id, c.label]));
  const hosts = { off: "No host", ...Object.fromEntries((O.stickman?.explain_modes || []).map(m => [m.id, m.label])) };
  const voices = QZ.voices.length ? f("Voice", qzSel("dflt.voice.voice", ["", ...QZ.voices.map(v => v.id)], v => v ? (QZ.voices.find(x => x.id === v)?.label || QZ.voices.find(x => x.id === v)?.name || v) : "Automatic")) : "";
  return `<section class="qz-card qz-dflt">${qzCardHead("Defaults for new quizzes", "Every new quiz starts with these. Quizzes you already made keep their own settings.",
      `<span class="qz-head-btns"><span class="qz-pill ${O.custom_defaults ? "on" : ""}" id="qzDfltState">${O.custom_defaults ? "Custom" : "Built-in"}</span>
      <button class="btn sm" data-act="qz-dflt-take" title="Copy the design of the quiz you have open">${ic("copy")}Use this quiz's design</button>
      <button class="btn sm ghost" data-act="qz-dflt-reset" ${O.custom_defaults ? "" : "disabled"}>Reset</button></span>`)}
    <span class="qz-sublabel">Brand</span>
    <div class="qz-grid">${f("Channel name", `<input data-qf="dflt.channel_name" value="${esc(d.channel_name || "")}" maxlength="60" placeholder="Shown on every video and thumbnail">`)}
      ${f("Template", qzSel("dflt.template", O.templates.map(t => t.id), tpl))}</div>
    <span class="qz-sublabel">Video</span>
    <div class="qz-grid">${f("Video size", qzSel("dflt.format", O.formats, v => QZ_FORMAT_LABELS[v] || v))}
      ${f("Resolution", qzSel("dflt.resolution", O.resolutions, v => ({ 720: "720p", 1080: "1080p", 1440: "1440p", 2160: "4K (slow to render)" }[v] || v)))}
      ${f("Frame rate", qzSel("dflt.fps", O.fps, v => `${v} fps`))}</div>
    <div class="qz-grid">${qzRange("dflt.timing.countdown", "Time to answer", 3, 30, 1, "s")}</div>
    <div class="qz-checks">${qzCheck("dflt.show_explanation", "Show explanations")}${qzCheck("dflt.thumbnail.enabled", "Export a thumbnail")}${qzCheck("dflt.safe_area", "Safe area")}</div>
    <span class="qz-sublabel">Voice &amp; music</span>
    <div class="qz-grid">${voices}${f("Background music", qzSel("dflt.audio.music", O.music.map(m => m.id), v => (O.music.find(m => m.id === v) || {}).name || v))}</div>
    <div class="qz-checks">${qzCheck("dflt.voice.enabled", "Narration on")}${qzCheck("dflt.audio.sfx", "Sound effects")}${qzCheck("dflt.audio.tick", "Countdown ticks")}</div>
    <span class="qz-sublabel">Stickman</span>
    <div class="qz-grid">${f("Stickman look", qzMixSel("dflt.stickman.character", Object.keys(chars), v => chars[v] || v))}
      ${f("Explanation pose", qzMixSel("dflt.stickman.explain", Object.keys(hosts), v => hosts[v] || v))}</div>
    <div class="qz-checks">${qzCheck("dflt.stickman.enabled", "Show him at the answer reveal")}</div>
    <span class="qz-sublabel">Screen text</span>
    <div class="qz-grid">${qzText("dflt.intro_subtitle", "Intro subtitle")}${qzText("dflt.outro_title", "Final screen title")}
      ${qzText("dflt.outro_subtitle", "Final screen message")}${qzText("dflt.outro_cta", "Call to action")}</div>
    <p class="qz-hint" id="qzDfltSaved">Changes save on their own.</p>
  </section>`;
}

function qzDfltSave(now) {
  clearTimeout(QZ.timers.dflt);
  const run = async () => {
    const el = $("#qzDfltSaved");
    if (el) el.textContent = "Saving…";
    try {
      const r = await send("/api/quiz/defaults", { settings: QZ.dflt }, "PUT");
      QZ.options.defaults = r.defaults; QZ.options.custom_defaults = true;
      const st = $("#qzDfltState");
      if (st) { st.textContent = "Custom"; st.classList.add("on"); }
      $('[data-act="qz-dflt-reset"]')?.removeAttribute("disabled");
      const e2 = $("#qzDfltSaved");
      if (e2) e2.textContent = "Saved. New quizzes will start with these.";
    } catch (err) { toast(err.message, "bad", "Defaults"); }
  };
  if (now) return run();
  QZ.timers.dflt = setTimeout(run, 600);
}

function qzCardHead(title, sub, extra = "") {
  return `<div class="qz-card-head"><div class="qz-card-title"><h3>${title}</h3>${sub ? `<p>${sub}</p>` : ""}</div>${extra}</div>`;
}

function qzStickPlay(id) {
  const prev = QZ.stickPlay;
  QZ.stickPlay = prev === id ? null : id;
  document.querySelectorAll(".qz-char").forEach(card => {
    const img = card.querySelector("img"), btn = card.querySelector(".qz-char-play"), cid = img?.dataset.char;
    if (!img || (cid !== prev && cid !== id)) return;
    const play = QZ.stickPlay === cid;
    img.src = qzStickSrc(cid, play);
    btn.innerHTML = ic(play ? "pause" : "play");
    btn.title = `${play ? "Stop" : "Play"} ${card.querySelector("b").textContent}`;
    btn.setAttribute("aria-label", `${btn.title} preview`);
  });
}

function qzCheck(path, label) {
  return `<label class="qz-check"><input type="checkbox" data-qf="${path}" ${qzVal(path) ? "checked" : ""}><span>${label}</span></label>`;
}
const qzUnit = (v, unit) => unit === "px" ? `${v}px` : unit === "pct" ? `${v}%` : unit === "%" ? `${Math.round(v * 100)}%` : unit === "x" ? `${Number(v).toFixed(2)}×` : `${v}s`;
function qzRange(path, label, min, max, step, unit) {
  const v = qzVal(path);
  return `<label class="qz-field"><span>${label}</span><span class="qz-range"><input type="range" data-qf="${path}" data-unit="${unit}" min="${min}" max="${max}" step="${step}" value="${v}"><output>${qzUnit(v, unit)}</output></span></label>`;
}
function qzSplitCopy(s) {
  const one = s.format === "9:16" && s.split === "multiple" && (s.shorts_size || 1) === 1 ? 1 : 0;
  for (const [k, pair] of Object.entries(QZ.options.split_copy || {})) if (s[k] === pair[1 - one]) s[k] = pair[one];
}
function qzColor(path, label, fallback) {
  const v = qzVal(path);
  return `<div class="qz-field"><span>${label}</span><span class="qz-asset"><input type="color" data-qf="${path}" value="${esc(v || fallback)}" aria-label="${label}">
    ${v ? `<button class="btn sm ghost" data-act="qz-set" data-k="${path}" data-v="">Reset</button>` : ""}</span></div>`;
}
function qzText(path, label, placeholder = "") {
  return `<label class="qz-field"><span>${label}</span><input data-qf="${path}" value="${esc(qzVal(path) || "")}" placeholder="${esc(placeholder)}" maxlength="300"></label>`;
}
function qzAssetField(key, label) {
  const name = QZ.project.settings[key];
  return `<div class="qz-field"><span>${label}</span><div class="qz-asset">
    ${name ? `<img class="qz-thumb sm" src="/api/quiz/projects/${QZ.project.id}/assets/${esc(name)}" alt=""><button class="btn sm ghost" data-act="qz-unset" data-target="${key}">Remove</button>`
      : `<button class="btn sm" data-act="qz-upload" data-target="${key}">${ic("image")}Upload</button>`}</div></div>`;
}

const QZ_MODEL_NAMES = { zimage: "Z-Image Turbo", realvis: "Realistic Vision", upscaler: "RealESRGAN" };
function qzVisualsHtml() {
  const st = QZ.studio, v = QZ.visuals;
  const busy = !!v || qzJobRunning();
  const status = v ? `${esc(v.stage || "Working")}${v.detail ? ` · ${esc(v.detail)}` : ""}`
    : !st ? "Checking the local image studio…"
    : !st.installed ? "Local image studio not found, so AI images are skipped. See C:\\LocalAI\\Studio\\README.md."
    : !st.models?.length ? "No image model installed yet."
    : `${st.running ? "Ready" : "Starting"} · ${st.models.map(m => QZ_MODEL_NAMES[m] || m).join(", ")}`;
  return `<section class="qz-card">${qzCardHead("Background &amp; AI pictures", "Upload your own background, or let AI paint pictures on your PC.",
      `<span class="qz-head-btns"><button class="btn sm" data-act="qz-visuals" ${busy || !st?.models?.length ? "disabled" : ""}>${ic("sparkles")}${v ? "Painting…" : "Generate now"}</button>
      <button class="btn sm ghost" data-act="qz-visuals-redo" ${busy || !st?.models?.length ? "disabled" : ""}>Redo all</button></span>`)}
    <div class="qz-grid">${qzAssetField("background_image", "Your background image")}</div>
    <span class="qz-sublabel">AI pictures to make</span>
    ${qzCheck("settings.ai_visuals.background", "Background that matches the quiz topic")}
    ${QZ.project.settings.ai_visuals?.background ? `<div class="qz-bgprompt">
      <textarea data-qf="settings.ai_visuals.background_prompt" rows="3" maxlength="600" aria-label="Background prompt" placeholder="Describe the background, or let AI write it from your quiz topic." ${QZ.bgWriting ? "disabled" : ""}>${esc(QZ.project.settings.ai_visuals.background_prompt || "")}</textarea>
      <div class="qz-head-btns">
        <button class="btn sm" data-act="qz-bgprompt" ${QZ.bgWriting || busy ? "disabled" : ""}>${ic("sparkles")}${QZ.bgWriting ? "Writing…" : QZ.project.settings.ai_visuals.background_prompt ? "Try another idea" : "Write with AI"}</button>
        <button class="btn sm primary" data-act="qz-bgpaint" ${QZ.bgWriting || busy || !st?.models?.length ? "disabled" : ""}>${ic("image")}${QZ.project.settings.ai_visuals.generated?.background_image ? "Repaint background" : "Paint background"}</button>
      </div>
    </div>` : ""}
    ${qzCheck("settings.ai_visuals.questions", "A picture for each question (shown with the explanation, never before the answer)")}
    ${qzCheck("settings.ai_visuals.thumbnail", "Thumbnail picture")}
    <p class="qz-hint" id="qzVisualsState">${status}</p>
    <p class="qz-hint">Made on your PC before the preview and export, then reused. Remove an image to keep it off. Flags, maps, logos, famous people and number questions are skipped because local models draw them wrong.</p>
  </section>`;
}

async function qzReloadVisuals() {
  if (QZ.dirty) await qzSave();
  const P = QZ.project;
  const p = await api(`/api/quiz/projects/${P.id}`);
  if (QZ.project !== P) return;
  const c = P.quiz?.confirmed;
  if (p.quiz) { P.quiz = p.quiz; if (c !== undefined) P.quiz.confirmed = c; }
  P.settings = { ...P.settings, ...p.settings };
  if (QZ.step === "design") qzRefreshDesignFrame();
}

async function qzBgPrompt() {
  const P = QZ.project, av = P.settings.ai_visuals;
  if (QZ.bgWriting || !P?.id) return;
  QZ.bgWriting = true;
  drawQuiz();
  try {
    const r = await send(`/api/quiz/projects/${P.id}/background-prompt`, { quiz: P.quiz, settings: P.settings, avoid: av.background_prompt || "" });
    av.background_prompt = r.prompt;
    qzDirty(true);
    if (r.source !== "ai") toast("AI was not reachable, so a simple prompt was filled in.", "warn", "Background prompt");
    else if (r.theme) toast(`Your questions are about: ${r.theme}.`, "ok", "Background idea");
  } catch (err) { toast(err.message, "bad", "Background prompt"); }
  finally { QZ.bgWriting = false; if (QZ.project === P) drawQuiz(); }
}

async function qzRunVisuals(redo, only) {
  if (QZ.visuals || qzJobRunning() || !QZ.project?.id) return;
  const P = QZ.project;
  if (only === "background") {
    const gen = P.settings.ai_visuals.generated || {};
    if (gen.background_image && P.settings.background_image === gen.background_image) P.settings.background_image = "";
    delete gen.background_image;
  }
  if (redo) {
    const gen = P.settings.ai_visuals?.generated || {};
    for (const k of Object.keys(gen)) if (P.settings[k] === gen[k]) P.settings[k] = "";
    if (P.settings.ai_visuals) P.settings.ai_visuals.generated = {};
    for (const q of P.quiz?.questions || []) { if (q.visual === "ai") delete q.image; delete q.visual; }
  }
  if (!(await qzSave())) return;
  QZ.visuals = { stage: "Starting" };
  drawQuiz();
  try {
    const { job_id } = await send(`/api/quiz/projects/${P.id}/visuals`, only ? { only, redo: true } : {});
    let j;
    for (;;) {
      await qzSleep(1000);
      j = await api(`/api/quiz/jobs/${job_id}`);
      QZ.visuals = j;
      const el = $("#qzVisualsState");
      if (el) el.textContent = `${j.stage || ""}${j.detail ? ` · ${j.detail}` : ""}`;
      if (!["queued", "running"].includes(j.status)) break;
    }
    await qzReloadVisuals();
    const r = j.result || {};
    if (j.status === "failed") toast(j.error || "Failed", "bad", "AI images");
    else if (r.errors?.length) toast(r.errors.join(" · "), "bad", "Some AI images failed");
    else toast(r.generated?.length ? `Made ${r.generated.length} image${r.generated.length > 1 ? "s" : ""}.` : "Nothing new to make.", "ok", "AI images");
  } catch (err) { toast(err.message, "bad", "AI images"); }
  finally { QZ.visuals = null; if (QZ.project === P) drawQuiz(); }
}

function qzDesignHtml() {
  const s = QZ.project.settings;
  const t = Object.assign(s.thumbnail ||= {}, { ...QZ.options.defaults.thumbnail, ...s.thumbnail });
  const look = (QZ.options.thumbnail_styles || []).find(l => l.id === t.style) || { ink: "#FFFFFF", accent: "#FFD400", badge: "#EB1C24" };
  Object.assign(s.stickman ||= {}, { ...QZ.options.defaults.stickman, ...s.stickman });
  const ar = `ar-${s.format.replace(":", "x")}`;
  const O = QZ.options;
  const group = QZ.tplGroup || "all";
  const cur = qzTplInfo(s.template);
  const tab = (QZ.creators || []).some(c => c.id === QZ.tplTab) ? QZ.tplTab : "default";
  const ctabs = [["default", "Default"], ...(QZ.creators || []).map(c => [c.id, c.name])].map(([v, l]) => `
    <button role="tab" data-act="qz-ctab" data-v="${esc(v)}" aria-selected="${tab === v}" aria-pressed="${tab === v}">${esc(l)}</button>`).join("");
  const favs = qzFavs();
  const chips = [...QZ_GROUPS, ...(favs.length ? [["fav", "★ Favourites"]] : [])].map(([v, l]) => `<button data-act="qz-tgroup" data-v="${v}" aria-pressed="${group === v}">${l}</button>`).join("");
  const tpls = O.templates.filter(t => group === "all" || t.group === group || t.id === s.template || (group === "fav" && favs.includes(t.id)))
    .sort((a, b) => favs.includes(b.id) - favs.includes(a.id)).map(t => `
    <div class="qz-tpl-wrap" data-tplq="${esc(`${t.label} ${t.description} ${t.group}`.toLowerCase())}" ${qzTplHidden(t) ? "hidden" : ""}>
      <button class="qz-tpl ${s.template === t.id ? "on" : ""}" data-act="qz-set" data-k="settings.template" data-v="${t.id}" aria-pressed="${s.template === t.id}">
        <img src="${qzThumbSrc(t)}" alt="" loading="lazy">
        <b>${esc(t.label)}${t.edited ? ` <em class="qz-tpl-badge">Edited</em>` : ""}</b><small>${esc(t.description)}</small>
      </button>
      <span class="qz-tpl-tools"><button class="icon-btn" data-act="qz-btpl-edit" data-v="${t.id}" title="Edit template" aria-label="Edit ${esc(t.label)}">${ic("sliders")}</button><button class="icon-btn qz-fav" data-act="qz-fav" data-v="${t.id}" aria-pressed="${favs.includes(t.id)}" title="${favs.includes(t.id) ? "Remove from favourites" : "Add to favourites"}">${favs.includes(t.id) ? "★" : "☆"}</button></span>
    </div>`).join("");
  const formats = [["9:16", "Vertical", "Shorts · TikTok · Reels"], ["16:9", "Landscape", "YouTube"], ["1:1", "Square", "Feeds"]].map(([v, a, b]) => `
    <button data-act="qz-set" data-k="settings.format" data-v="${v}" aria-pressed="${s.format === v}">${a} ${v}<small>${b}</small></button>`).join("");
  const nq = QZ.project.quiz?.questions?.length || 0;
  const parts = Math.ceil(nq / (s.series_size || 10));
  const per = s.shorts_size || 1, nshorts = Math.ceil(nq / per);
  const splits = [["single", "Single video", `All ${nq} questions in one video`],
    ...(s.format === "9:16" ? [["multiple", "Batch of Shorts", `${nshorts} Shorts · ${per} question${per === 1 ? "" : "s"} each`]] : []),
    ["series", "Series", `${parts} part${parts === 1 ? "" : "s"} of up to ${s.series_size || 10} questions`]].map(([v, a, b]) => `
    <button data-act="qz-set" data-k="settings.split" data-v="${v}" aria-pressed="${(s.split || "single") === v}">${a}<small>${b}</small></button>`).join("");
  const voices = QZ.voices.length
    ? `<div class="qz-voice" id="qzVoiceField">${qzVoiceInner()}</div>`
    : `<p class="qz-hint">No local voices found. Videos render without narration.</p>`;
  const lang = QZ.project.quiz?.language;
  const dtabs = [["style", "Style", "sparkles"], ["flow", "Question flow", "quiz"], ["explain", "Explanation", "chat"], ["stickman", "Stickman", "user"], ["audio", "Voice & music", "play"], ["brand", "Intro & outro", "image"], ["thumb", "Thumbnail", "image"], ["video", "Video quality & timing", "cog"]].filter(([v]) => qzInputKind() !== "wordlist" || !["stickman", "explain"].includes(v));
  const dtab = dtabs.some(([v]) => v === QZ.designTab) ? QZ.designTab : "style";
  const show = v => dtab === v ? "" : "hidden";
  const field = (label, html) => `<label class="qz-field"><span>${label}</span>${html}</label>`;
  return `
    <div class="qz-design">
      <div class="qz-design-controls">
        <nav class="qz-dtabs" role="tablist" aria-label="Design settings">${dtabs.map(([v, l, i], n) => `
          <button role="tab" data-act="qz-dtab" data-v="${v}" aria-selected="${dtab === v}">${ic(i)}<span>${l}</span></button>`).join("")}</nav>

        ${qzInputKind() === "math" ? `<section class="qz-card" ${show("style")}>${qzCardHead("Math challenge template", "Level-colored boards with a hook line, level badge and difficulty ladder. Any regular template below works too.")}
          <div class="qz-tpls">${(O.math_templates || []).map(t => `
            <div class="qz-tpl-wrap">
              <button class="qz-tpl ${s.template === t.id ? "on" : ""}" data-act="qz-set" data-k="settings.template" data-v="${t.id}" aria-pressed="${s.template === t.id}">
                <img src="${qzThumbSrc(t)}" alt="" loading="lazy"><b>${esc(t.label)}</b><small>${esc(t.description)}</small>
              </button>
            </div>`).join("")}</div></section>` : ""}
        ${qzInputKind() === "wordlist" ? `<section class="qz-card" ${show("style")}>${qzCardHead("Word list template", "One board for the whole video. Edit the banner text under Board banner.")}
          <div class="qz-tpls">${(O.list_templates || []).map(t => `
            <div class="qz-tpl-wrap">
              <button class="qz-tpl ${s.template === t.id ? "on" : ""}" data-act="qz-set" data-k="settings.template" data-v="${t.id}" aria-pressed="${s.template === t.id}">
                <img src="${qzThumbSrc(t)}" alt="" loading="lazy"><b>${esc(t.label)}</b><small>${esc(t.description)}</small>
              </button>
            </div>`).join("")}</div></section>` : ""}
        ${qzInputKind() === "word" ? `<section class="qz-card" ${show("style")}>${qzCardHead("Word puzzle template", "Letter tiles made for guess-the-word videos. Missing letters flip in when time runs out.")}
          <div class="qz-tpls">${(O.word_templates || []).map(t => `
            <div class="qz-tpl-wrap">
              <button class="qz-tpl ${s.template === t.id ? "on" : ""}" data-act="qz-set" data-k="settings.template" data-v="${t.id}" aria-pressed="${s.template === t.id}">
                <img src="${qzThumbSrc(t)}" alt="" loading="lazy"><b>${esc(t.label)}</b><small>${esc(t.description)}</small>
              </button>
            </div>`).join("")}</div></section>` : ""}
        <section class="qz-card" ${show("style")} ${["word", "wordlist"].includes(qzInputKind()) ? "hidden" : ""}>${qzCardHead("Template", "Colors, fonts and card shapes for the whole video.",
          `<span class="qz-head-btns">${QZ.tplOpen && tab === "default" ? `<div class="seg qz-groups" role="group" aria-label="Template style">${chips}</div>` : ""}<button class="btn sm ghost" data-act="qz-tpl-toggle" aria-expanded="${!!QZ.tplOpen}">${QZ.tplOpen ? "Hide templates" : `Browse all ${O.templates.length}`}</button></span>`)}
          ${QZ.tplOpen ? `<div class="seg qz-ctabs" role="tablist" aria-label="Creators">${ctabs}</div>
          ${tab === "default" ? `<input type="search" id="qzTplSearch" class="qz-tpl-search" placeholder="Search templates" aria-label="Search templates" value="${esc(QZ.tplQuery || "")}">
          <div class="qz-tpls">${tpls}</div>` : qzCreatorHtml(QZ.creators.find(c => c.id === tab), false)}` : `
          <button class="qz-tpl-current" data-act="qz-tpl-toggle" aria-expanded="false">
            <img src="${cur ? qzThumbSrc(cur) : ""}" alt="">
            <span><b>${esc(cur?.label || s.template)}</b><small>${esc(cur?.creator ? `${cur.creator} · ${cur.description || ""}` : cur?.description || "")}</small></span>
            <em>Change</em>
          </button>`}</section>
        <section class="qz-card" ${show("style")}>${qzCardHead("Size &amp; videos", "Where you will post it, and how many videos to make.")}
          <span class="qz-sublabel">Video size</span>
          <div class="seg qz-seg">${formats}</div>
          <span class="qz-sublabel">Number of videos</span>
          <div class="seg qz-seg" role="group" aria-label="Videos">${splits}</div>
          ${s.split === "series" ? `<label class="qz-field qz-narrow"><span>Questions per part</span><input type="number" min="2" max="100" data-num="1" data-qf="settings.series_size" value="${s.series_size || 10}"></label>` : ""}
          ${s.split === "multiple" ? `<span class="qz-sublabel">Questions per Short</span>
          <div class="seg qz-seg" role="group" aria-label="Questions per Short">${[1, 2, 3, 4, 5].map(k => `<button data-act="qz-set" data-k="settings.shorts_size" data-v="${k}" aria-pressed="${per === k}">${k}<small>${Math.ceil(nq / k)} Short${Math.ceil(nq / k) === 1 ? "" : "s"}</small></button>`).join("")}</div>
          <p class="qz-hint">${nq} questions → <b>${nshorts} Shorts</b>${nq % per ? `, the last one has ${nq % per}` : ""}.</p>
          <div class="qz-checks">${qzCheck("settings.split_intro", "Intro on each video")}${qzCheck("settings.split_outro", "Outro on each video")}</div>` : ""}
        </section>
        <div ${show("style")}>${qzVisualsHtml()}</div>

        <section class="qz-card" ${show("flow")}>${qzCardHead("Countdown", "How long viewers get to answer, and how the timer looks.")}
          ${qzRange("settings.timing.countdown", "Time to answer", 3, 30, 1, "s")}
          <div class="qz-grid">
            ${field("Timer style", qzSel("settings.countdown_style", O.countdown_styles))}
            ${field("Timer position", qzSel("settings.timer_position", O.timer_positions || ["middle"]))}
          </div>
        </section>
        ${qzInputKind() === "wordlist" ? `<section class="qz-card" ${show("flow")}>${qzCardHead("Word reveal", "When time runs out, the missing letters animate in, then the word drops into the list.")}
          <div class="qz-grid">
            ${field("Letter animation", qzSel("settings.list_reveal", ["flip", "pop", "drop", "fade", "type", "instant"], v => QZ_LIST_REVEALS[v]))}
            ${s.list_reveal === "instant" ? "" : field("Speed", qzSel("settings.list_reveal_speed", ["fast", "normal", "slow"], v => QZ_LIST_SPEEDS[v]))}
          </div>
          ${qzRange("settings.timing.reveal", "Hold before the next word", 1, 10, 0.5, "s")}
          <div class="qz-checks">${qzCheck("settings.list_dashes", "Keep the dash under revealed letters")}</div>
        </section>` : ""}
        <section class="qz-card" ${show("flow")} ${qzInputKind() === "wordlist" ? "hidden" : ""}>${qzCardHead("Answer reveal", "What happens when the correct answer is shown.")}
          <div class="qz-grid">
            ${field("Correct answer effect", qzSel("settings.reveal_style", O.reveal_styles))}
            ${field("Move to next question", qzSel("settings.transition_style", O.transition_styles))}
          </div>
          ${qzCheck("settings.dim_incorrect", "Fade out the wrong answers")}
        </section>
        <section class="qz-card" ${show("explain")}>${qzCardHead("Explanation", "A short \"why\" screen after each answer.")}
          ${qzCheck("settings.show_explanation", "Show the explanation after the answer")}
          ${s.show_explanation ? `${qzCheck("settings.blur_explanation", "Blur the quiz behind it so the text stands out")}
          ${qzRange("settings.timing.explanation", "Stays on screen for", 2, 15, 0.5, "s")}
          ${qzCheck("settings.voice.read_explanation", "Read it aloud")}
          <p class="qz-hint">Add a stickman host in the Stickman tab. AI question pictures (Style tab) appear here too.</p>` : ""}
        </section>
        ${dtab === "explain" && s.show_explanation ? qzExplainHtml(s, field) : ""}

        <p class="qz-hint" ${show("stickman")}>A stickman can appear at two moments in each question: when the answer is revealed and on the explanation screen. Pick his look first, then turn on the moments you want below.</p>
        <section class="qz-card qz-stick-step" ${show("stickman")}>${qzCardHead("Choose your stickman", "This look is used at every moment he appears. Press play to see him move.")}
          ${O.stickman ? qzStickCharsHtml() : ""}
        </section>
        <section class="qz-card qz-stick-step" ${show("stickman")}>${qzCardHead("Answer reveal", "He points at the correct answer, then celebrates.",
          `<label class="qz-switch">${`<input type="checkbox" data-qf="settings.stickman.enabled" ${s.stickman?.enabled ? "checked" : ""}>`}<span>${s.stickman?.enabled ? "On" : "Off"}</span></label>`)}
          ${s.stickman?.enabled && O.stickman ? `
            <span class="qz-sublabel">While the timer runs</span>
            ${qzCheck("settings.stickman.think", "Show him thinking during the countdown")}
            ${s.stickman.think && O.stickman.thinks ? field("While thinking, he", qzMixSel("settings.stickman.think_pose", O.stickman.thinks, qzWord)) : ""}
            <span class="qz-sublabel">When the answer appears</span>
            <div class="qz-grid">
              ${field("First, he", qzMixSel("settings.stickman.gesture", O.stickman.gestures, qzWord))}
              ${field("Then he", qzMixSel("settings.stickman.celebration", O.stickman.celebrations, qzWord))}
            </div>
            <span class="qz-sublabel">What he says</span>
            <div class="qz-grid">
              ${field("Bubble while pointing", qzMixSel("settings.stickman.phrase1", O.stickman.phrases))}
              ${field("Bubble while celebrating", qzMixSel("settings.stickman.phrase2", O.stickman.phrases))}
            </div>
            <span class="qz-sublabel">Time and sound</span>
            ${qzRange("settings.stickman.duration", "Stays on screen for", O.stickman.duration[0], O.stickman.duration[1], 0.5, "s")}
            ${qzCheck("settings.stickman.sfx", "Play sound effects")}
            <p class="qz-hint">He stands where the timer was, so he never covers the question or answers. Skipped on odd-one-out grids.</p>`
          : `<p class="qz-hint">Off: no stickman at the reveal. Turn it on to set his moves and speech bubbles.</p>`}
        </section>
        <section class="qz-card qz-stick-step" ${show("stickman")}>${qzCardHead("Explanation", "He presents the \"why\" screen after each answer. Pick a pose, or No host to leave him out.")}
          ${!s.show_explanation ? `<p class="qz-hint warn">Explanations are off, so this step won't show. Turn on "Show the explanation" in the Explanation tab.</p>` : ""}
          ${O.stickman?.explain_modes ? qzHostHtml(s) : ""}
        </section>

        <section class="qz-card" ${show("audio")}>${qzCardHead("Narration", "A voice on your PC reads the quiz aloud.",
          `<label class="qz-switch"><input type="checkbox" data-qf="settings.voice.enabled" ${s.voice.enabled ? "checked" : ""}><span>${s.voice.enabled ? "On" : "Off"}</span></label>`)}
          ${s.voice.enabled ? `
            ${lang && lang !== "en" ? `<p class="qz-hint warn">Your quiz looks non-English (${esc(lang)}). Pick a voice for that language if one is listed.</p>` : ""}
            <div class="qz-field"><span>Voice</span>${voices}</div>
            <div class="qz-grid">${qzRange("settings.voice.rate", "Speed", 0.5, 2, 0.05, "x")}${qzRange("settings.voice.volume", "Volume", 0, 1, 0.05, "%")}</div>
            <span class="qz-sublabel">Read aloud</span>
            <div class="qz-checks">${qzCheck("settings.voice.read_question", "Question")}${qzCheck("settings.voice.read_answer", "Answer")}${qzCheck("settings.voice.read_explanation", "Explanation")}</div>
            <div class="qz-checks">${qzCheck("settings.voice.engage", "Host lines (like, last one, real test)")}${qzCheck("settings.voice.spell_masked", "Spell hidden letters (C blank M…)")}${qzCheck("settings.voice.captions", "Captions + like pop (word board)")}</div>
            <p class="qz-hint">Scenes stretch to fit the narration.</p>` : ""}
        </section>
        <section class="qz-card" ${show("audio")}>${qzCardHead("Music &amp; sound effects", "Background track and the little sounds on each step.")}
          ${field("Background music", qzSel("settings.audio.music", O.music.map(m => m.id), v => (O.music.find(m => m.id === v) || {}).name || v))}
          ${s.audio.music !== "none" ? qzRange("settings.audio.music_volume", "Music volume", 0, 1, 0.05, "%") : ""}
          <div class="qz-checks">${qzCheck("settings.audio.sfx", "Sound effects")}${qzCheck("settings.audio.tick", "Countdown ticks")}</div>
          ${s.audio.sfx ? qzRange("settings.audio.sfx_volume", "Effects volume", 0, 1, 0.05, "%") : ""}
        </section>

        <section class="qz-card" ${show("brand")}>${qzCardHead("Logo &amp; channel", "Your logo sits in the corner of each question. Your channel name is stamped faintly at the bottom and on the thumbnail.")}
          <div class="qz-grid">${qzAssetField("logo", "Logo image")}${qzText("settings.channel_name", "Channel name", "Your channel")}</div>
        </section>
        ${qzHookCardHtml(show)}
        ${s.split !== "multiple" || s.split_intro || qzInputKind() === "wordlist" ? `<section class="qz-card" ${show("brand")}>${qzInputKind() === "wordlist" ? qzCardHead("Board banner", "The title and subtitle at the top of the board, on every video. Leave the subtitle empty to show the word count.") : qzCardHead("Intro screen", "The first screen, before question 1.")}
          <div class="qz-grid">${qzText("settings.intro_title", "Title", QZ.project.quiz?.title || "")}${qzText("settings.intro_subtitle", "Subtitle")}</div>
        </section>` : ""}
        ${s.split !== "multiple" || s.split_outro ? `<section class="qz-card" ${show("brand")}>${qzCardHead("Final screen", "The last screen, after the final question.")}
          <div class="qz-grid">${qzText("settings.outro_title", "Title")}${qzText("settings.outro_subtitle", "Message")}</div>
          ${qzText("settings.outro_cta", "Call to action")}
        </section>` : ""}
        <section class="qz-card" ${show("thumb")}>${qzCardHead("Thumbnail text", "Big, short and bold reads best on a phone. The preview on the right updates as you type.",
          `<span class="qz-head-btns"><button class="btn sm" data-act="qz-thumb-ai" ${QZ.design.ai || !t.enabled ? "disabled" : ""}>${ic("sparkles")}${QZ.design.ai ? "Writing…" : "Write with AI"}</button>
          <label class="qz-switch"><input type="checkbox" data-qf="settings.thumbnail.enabled" ${t.enabled ? "checked" : ""}><span>${t.enabled ? "On" : "Off"}</span></label></span>`)}
          ${t.enabled ? `<div class="qz-grid">${qzText("settings.thumbnail.headline", "Headline", "ONLY 1% GET 10/10")}${qzText("settings.thumbnail.subline", "Second line", "WORLD CAPITALS")}${qzText("settings.thumbnail.badge", "Badge", "QUIZ TIME")}</div>
          <p class="qz-hint">Leave the headline empty and AI writes one at export. The accent color paints the second half of the headline.</p>` : `<p class="qz-hint">Turn the thumbnail on to export a JPG cover next to the video.</p>`}
        </section>
        ${t.enabled ? `<section class="qz-card" ${show("thumb")}>${qzCardHead("Layout", `${(O.thumbnail_layouts || []).length} layouts used by popular quiz channels.`,
          `<button class="btn sm" data-act="qz-thumb-all" ${QZ.thumbsBusy ? "disabled" : ""}>${ic("sparkles")}${QZ.thumbsBusy ? "Making previews…" : "Refresh previews"}</button>`)}
          <div class="qz-tpls qz-tgal ${s.format === "9:16" ? "" : "qz-tpls-wide"}">${(O.thumbnail_layouts || []).map(l => `
            <button class="qz-tpl ${(t.layout || "classic") === l.id ? "on" : ""}" data-act="qz-set" data-k="settings.thumbnail.layout" data-v="${l.id}" aria-pressed="${(t.layout || "classic") === l.id}">
              <img id="qzTL-${l.id}" alt="" ${QZ.thumbs?.[l.id] ? `src="${QZ.thumbs[l.id]}"` : ""}><b>${esc(l.label)}</b>
            </button>`).join("")}</div>
        </section>
        <section class="qz-card" ${show("thumb")}>${qzCardHead("Color look", `${(O.thumbnail_styles || []).length} color looks. Each one sets the background, text colors and font.`)}
          <div class="qz-tpls qz-tgal qz-tlooks ${s.format === "9:16" ? "" : "qz-tpls-wide"}">${(O.thumbnail_styles || []).map(l => `
            <button class="qz-tpl ${t.style === l.id ? "on" : ""}" data-act="qz-set" data-k="settings.thumbnail.style" data-v="${l.id}" aria-pressed="${t.style === l.id}">
              <img id="qzTS-${l.id}" alt="" ${QZ.thumbs?.["s:" + l.id] ? `src="${QZ.thumbs["s:" + l.id]}"` : ""}><b>${esc(l.label)}</b>
            </button>`).join("")}</div>
        </section>
        <section class="qz-card" ${show("thumb")}>${qzCardHead("Text style", "")}
          <div class="qz-grid">
            ${field("Font", qzSel("settings.thumbnail.font", O.thumbnail_fonts || [""], v => QZ_THUMB_FONTS[v] || v))}
            ${field("Text effect", qzSel("settings.thumbnail.effect", (O.thumbnail_effects || []).map(e => e.id), v => (O.thumbnail_effects || []).find(e => e.id === v)?.label || v))}
            ${field("Outline", qzSel("settings.thumbnail.outline", O.thumbnail_outlines || ["bold"], v => QZ_THUMB_OUTLINES[v] || v))}
            ${qzRange("settings.thumbnail.text_size", "Headline size", 0.85, 1.25, 0.05, "x")}
          </div>
          <div class="qz-checks">${qzCheck("settings.thumbnail.uppercase", "ALL CAPS")}</div>
          <div class="qz-grid">
            ${qzColor("settings.thumbnail.headline_color", "Headline color", look.ink)}${qzColor("settings.thumbnail.accent_color", "Accent color", look.accent)}
            ${qzColor("settings.thumbnail.subline_color", "Second line color", "#FFFFFF")}${qzColor("settings.thumbnail.badge_color", "Badge color", look.badge)}
          </div>
          <div class="qz-grid">${qzAssetField("thumbnail_image", "Background picture")}</div>
          <p class="qz-hint">Text colors too dark to read are swapped for the look's own color.</p>
        </section>
        <section class="qz-card" ${show("thumb")}>${qzCardHead("Variations", "Random mixes of layout, look and font. Click one to use it.",
          `<button class="btn sm" data-act="qz-tvars" ${QZ.tvarsBusy ? "disabled" : ""}>${ic("sparkles")}${QZ.tvarsBusy ? "Making variations…" : QZ.tvars?.for === QZ.project.id ? "Shuffle" : "Make 6 variations"}</button>`)}
          ${QZ.tvars?.for === QZ.project.id ? `<div class="qz-tpls qz-tgal ${s.format === "9:16" ? "" : "qz-tpls-wide"}">${QZ.tvars.list.map((v, i) => `
            <button class="qz-tpl" data-act="qz-tvar" data-i="${i}" title="Use this design">
              <img id="qzTV-${i}" alt="Thumbnail variation ${i + 1}" ${v.url ? `src="${v.url}"` : ""}><b>${esc(qzTvarLabel(v))}</b>
            </button>`).join("")}</div>` : ""}
        </section>` : ""}
        <section class="qz-card" ${show("video")}>${qzCardHead("Video quality", "Higher resolution and frame rate look sharper and smoother but export slower and make bigger files.")}
          <div class="qz-grid">
            ${field("Resolution", qzSel("settings.resolution", O.resolutions, v => ({ 720: "720p", 1080: "1080p", 1440: "1440p", 2160: "4K (slow to render)" }[v] || v)))}
            ${field("Frame rate", qzSel("settings.fps", O.fps, v => `${v} fps`))}
          </div>
        </section>
        <section class="qz-card" ${show("video")}>${qzCardHead("Scene timing", "Seconds for each part. Scenes stretch longer when narration needs it.")}
          <div class="qz-grid">${QZ_TIMING.map(([k, label, min, max]) => `
            <label class="qz-field"><span>${label} (s)</span><input type="number" data-qf="settings.timing.${k}" min="${min}" max="${max}" step="0.1" value="${s.timing[k]}"></label>`).join("")}</div>
        </section>
        <section class="qz-card" ${show("video")}>${qzCardHead("Safe area", "")}
          ${qzCheck("settings.safe_area", "Keep content clear of app buttons and captions")}
        </section>
        <div class="qz-review-foot">
          <button class="btn ghost" data-act="qz-step" data-step="review">Back to questions</button>
          <button class="btn ghost" data-act="qz-dflt-take" title="New quizzes will start with this design">${ic("bookmark")}Save as my default</button>
          <span class="qz-spacer"></span>
          ${dtab === dtabs[dtabs.length - 1][0] ? `<button class="btn primary" data-act="qz-step" data-step="preview">${ic("play")}Preview the video</button>`
            : `<button class="btn" data-act="qz-dtab" data-v="${dtabs[dtabs.findIndex(([v]) => v === dtab) + 1][0]}">Next: ${dtabs[dtabs.findIndex(([v]) => v === dtab) + 1][1]} ${ic("arrowr")}</button>`}
        </div>
      </div>
      <aside class="qz-design-preview">
        ${dtab === "thumb" ? `${t.enabled ? `<span class="qz-sublabel">Live thumbnail preview</span><div class="qz-stage qz-tstage qz-tbig ${ar}"><img id="qzThumbFrame" alt="Thumbnail preview" ${QZ.design.thumb ? `src="${QZ.design.thumb}"` : ""}></div>
        <small>Updates as you edit. Exported as a JPG next to the MP4.</small>` : ""}` : `<div class="qz-stage ${ar}"><img id="qzDesignFrame" alt="Preview of question 1" ${QZ.design.url ? `src="${QZ.design.url}"` : ""}>
          <button class="qz-dplay" data-act="qz-dplay" aria-pressed="${!!QZ.design.playing}" title="${QZ.design.playing ? "Pause" : "Play"} question ${qzQi() + 1}" aria-label="${QZ.design.playing ? "Pause" : "Play"} question ${qzQi() + 1}">${ic(QZ.design.playing ? "pause" : "play")}</button></div>
        <div class="qz-dscrub">
          <button class="icon-btn qz-flip" data-act="qz-dq" data-v="-1" aria-label="Previous question" ${qzQi() <= 0 ? "disabled" : ""}>${ic("arrowr")}</button>
          <b>Q${qzQi() + 1} <small>of ${(QZ.project.quiz?.questions || []).length}</small></b>
          <button class="icon-btn" data-act="qz-dq" data-v="1" aria-label="Next question" ${qzQi() >= (QZ.project.quiz?.questions || []).length - 1 ? "disabled" : ""}>${ic("arrowr")}</button>
          <input type="range" id="qzScrub" min="0" max="1000" step="1" value="${Math.round((QZ.design.scrub || 0) * 1000)}" aria-label="Scrub through question ${qzQi() + 1}">
        </div>
        <div class="qz-dmoments"><span class="qz-sublabel">Preview moment</span>
          <div class="qz-dphase" role="group" aria-label="Moment to preview">${qzPhases().map(([v, l]) => `
            <button data-act="qz-dphase" data-v="${v}" aria-pressed="${QZ.design.phase !== "scrub" && (qzPhases().some(([x]) => x === QZ.design.phase) ? QZ.design.phase : "reveal") === v}">${l}</button>`).join("")}</div>
          <small>Live: jumps to the part you are editing. Drag the slider to scrub, or pick a question with the arrows. Same renderer as the final video.</small></div>
        <div id="qzOverflow">${qzOverflowHtml()}</div>`}
        <button class="btn primary" data-act="qz-step" data-step="preview">${ic("play")}Preview the video</button>
      </aside>
    </div>`;
}

function qzSettingsHtml() {
  const cs = QZ.creators || [];
  const c = cs.find(c => c.id === QZ.tplTab);
  const ctabs = [["default", "Built-in"], ...cs.map(x => [x.id, x.name])].map(([v, l]) => `<button role="tab" data-act="qz-ctab" data-v="${esc(v)}" aria-selected="${(c?.id || "default") === v}" aria-pressed="${(c?.id || "default") === v}">${esc(l)}</button>`).join("");
  return `
    <div class="qz-settings">
      <div class="qz-card-head"><div class="qz-card-title"><h2>Defaults &amp; templates</h2><p>How every new quiz starts, and the templates you can pick from. Quality and timing for this quiz are in Design → Video quality &amp; timing.</p></div><button class="btn sm ghost" data-act="qz-cfg">Done</button></div>
      ${qzDefaultsHtml()}
      <h4 class="qz-settings-sep">Templates</h4>
      <section class="qz-card">${qzCardHead("Templates", "Change any template by hand or with AI. Built-in templates keep their original, so you can always reset. Creators hold their own AI-made templates.",
        `<button class="btn sm" data-act="qz-creator-new" title="Add a creator with their own templates">${ic("plus")}Creator</button>`)}
        <div class="seg qz-ctabs" role="tablist" aria-label="Template sets">${ctabs}</div>
        ${c ? qzCreatorHtml(c) : qzBuiltinHtml()}
      </section>
    </div>`;
}

/* ---------------------------------------------------------- Creator templates */
async function qzLoadCreators() {
  try { QZ.creators = (await api("/api/quiz/creators")).creators || []; } catch { QZ.creators ||= []; }
}

function qzTplInfo(id) {
  const d = QZ.options?.templates.find(t => t.id === id) || QZ.options?.word_templates?.find(t => t.id === id) || QZ.options?.list_templates?.find(t => t.id === id) || QZ.options?.math_templates?.find(t => t.id === id);
  if (d) return d;
  for (const c of QZ.creators || []) { const t = c.templates.find(t => t.id === id); if (t) return { ...t, creator: c.name }; }
  return null;
}

const qzThumbSrc = t => `/api/quiz/templates/${t.id}/thumb?r=${QZ.options?.thumb_rev || 1}${t.updated_at ? `&v=${Math.round(t.updated_at)}` : ""}`;

function qzCreatorHtml(c, manage = true) {
  const E = QZ.cedit?.cid === c.id ? QZ.cedit : null;
  const sel = QZ.project.settings.template;
  const items = c.templates.map(t => `
    <div class="qz-tpl-wrap">
      <button class="qz-tpl ${sel === t.id ? "on" : ""}" data-act="qz-ctpl-pick" data-v="${esc(t.id)}" aria-pressed="${sel === t.id}">
        <img src="${qzThumbSrc(t)}" alt="" loading="lazy"><b>${esc(t.label)}</b><small>${esc(t.description)}</small></button>
      ${t.builtin || !manage ? "" : `<span class="qz-tpl-tools">
        <button class="icon-btn" data-act="qz-ctpl-edit" data-v="${esc(t.id)}" title="Edit template" aria-label="Edit ${esc(t.label)}">${ic("sliders")}</button>
        <button class="icon-btn" data-act="qz-ctpl-del" data-v="${esc(t.id)}" title="Delete template" aria-label="Delete ${esc(t.label)}">${ic("trash")}</button></span>`}
    </div>`).join("");
  if (!manage) return c.templates.length ? `<div class="qz-tpls">${items}</div>` : `<p class="qz-hint">No templates for ${esc(c.name)} yet. Add them in Settings.</p>`;
  return `<div class="qz-creator">
    <div class="qz-creator-bar">
      <button class="btn sm primary" data-act="qz-cgen" ${E?.busy ? "disabled" : ""}>${ic("sparkles")}Generate new template</button>
      <span class="qz-creator-danger">
        <button class="btn sm ghost" data-act="qz-cdel-all" ${c.templates.length ? "" : "disabled"}>${ic("trash")}Delete all templates</button>
        <button class="btn sm ghost" data-act="qz-cdel">${ic("trash")}Delete creator</button></span>
    </div>
    ${c.templates.length ? `<div class="qz-tpls">${items}</div>` : `<p class="qz-hint">No templates for ${esc(c.name)} yet. Generate one with AI, then refine it in the chat.</p>`}
  </div>`;
}

const QZ_ESECS = [
  ["look", "Colors & background", "Text colors, highlight colors, the four answer card colors, and what sits behind the quiz."],
  ["text", "Fonts", "Which fonts the headlines and the questions use, and how the question number looks."],
  ["layout", "Cards & question box", "How the answer cards and the box around the question look and appear."],
  ["timing", "Timer & timing", "The countdown style, and how many seconds each part lasts when this template is picked. Empty boxes keep the quiz's own timing."],
  ["ai", "AI assistant", "Describe a change in plain words. AI changes the same settings you can change by hand, and you can check it in the preview before saving."]];

const QZ_TPL_LABELS = {
  "colors.text": ["Main text color", "Questions and answers."],
  "colors.muted": ["Secondary text color", "Question counter, subtitles and small labels."],
  "colors.accent": ["Highlight color", "Question number badge, buttons and timer details."],
  "colors.accent2": ["Second highlight color", "Progress bar, explanation frame and timer ring."],
  "background.style": ["Background type", "One solid color or a two-color gradient."],
  "background.color1": ["Background color 1", "Main color, or where the gradient starts."],
  "background.color2": ["Background color 2", "Where the gradient ends."],
  "background.pattern": ["Background pattern", "Subtle shapes drawn over the background."],
  "background.pattern_color": ["Pattern color", ""],
  "background.pattern_opacity": ["Pattern strength (%)", "0 hides the pattern, 60 is the strongest."],
  "motion.particles": ["Floating shapes", "Small shapes that drift behind the quiz."],
  "motion.count": ["Number of floating shapes", "0 turns them off."],
  "motion.speed": ["Floating speed", "1 is normal. Lower is calmer, higher is busier."],
  "display_font": ["Headline font", "Titles, question number and timer digits."],
  "text_font": ["Body font", "Question and answer text."],
  "header_style": ["Question number style", "\"Question 01\" as a colored badge or as plain text."],
  "panel.text_size": ["Question text size", "Biggest size. Long questions shrink to fit."],
  "card_entrance": ["Answer card animation", "How the answer cards come on screen."],
  "card.shape": ["Answer card shape", ""],
  "card.label_style": ["Answer letter style", "The shape around the A, B, C, D letters."],
  "card.fill_opacity": ["Answer card fill (%)", "Lower lets the background show through."],
  "card.outline_width": ["Answer card border width", "0 means no border."],
  "card.shadow": ["Shadow under answer cards", ""],
  "panel.shape": ["Question box shape", "\"No box\" shows the question on its own."],
  "panel.fill": ["Question box color", ""],
  "panel.opacity": ["Question box fill (%)", "0 makes the box see-through."],
  "panel.outline": ["Question box border color", ""],
  "panel.outline_width": ["Question box border width", "0 means no border."],
  "countdown": ["Timer style", "The countdown animation while viewers think."],
  "timing.countdown": ["Thinking time (s)", "Seconds viewers get to answer."],
  "timing.intro": ["Intro screen (s)", "Title screen before question 1. 0 skips it."],
  "timing.entrance": ["Question fly-in (s)", "How long the question and cards take to appear."],
  "timing.read": ["Reading time (s)", "Time to read the question before the timer starts."],
  "timing.reveal": ["Answer shown for (s)", "How long the correct answer stays highlighted."],
  "timing.explanation": ["Explanation shown for (s)", "How long the \"why\" screen stays."],
  "timing.transition": ["Next-question transition (s)", "Time between one question and the next."],
  "timing.outro": ["Final screen (s)", "Last screen after the final question. 0 skips it."],
};
const QZ_TPL_BUILTIN = /^(colors\.|display_font|text_font|header_style|card_entrance|countdown|timing\.)/;
const QZ_TPL_VALUES = { solid: "Solid color", vertical: "Gradient, top to bottom", radial: "Glow from the center", diagonal: "Diagonal gradient",
  none: "None", dots: "Dots", grid: "Grid", stripes: "Stripes", rings: "Rings", waves: "Waves", bubbles: "Bubbles", stars: "Stars", confetti: "Confetti", lines: "Lines",
  pill: "Pill (fully round)", rounded: "Rounded corners", square: "Square corners", slant: "Slanted", ticket: "Ticket", circle: "Circle", plain: "Letter only",
  slide: "Slide in", pop: "Pop in", fade: "Fade in", wipe: "Wipe in" };
const QZ_PV_MOMENTS = [["intro", "Intro"], ["read", "Question"], ["countdown", "Timer"], ["reveal", "Answer"], ["explanation", "Explanation"], ["outro", "Final screen"]];
const qzFontName = v => v.split("_").map((w, i) => i ? ({ b: "Bold", xb: "Extra Bold", sb: "Semibold", bi: "Bold Italic", i: "Italic", r: "Regular", m: "Medium", bl: "Black" }[w] || w) : w[0].toUpperCase() + w.slice(1)).join(" ");

function qzTplLabel(p) {
  const m = p.match(/^colors\.options\.(\d+)$/);
  return m ? [`Answer ${qzLetters[m[1]] || +m[1] + 1} card color`, ""] : QZ_TPL_LABELS[p] || [p, ""];
}

function qzTplValue(p, v) {
  if (v === undefined || v === null || v === "") return "Quiz's own timing";
  if (typeof v === "boolean") return v ? "On" : "Off";
  if (p.endsWith("font")) return qzFontName(String(v));
  if (p === "header_style") return { pill: "Colored badge", text: "Plain text" }[v] || v;
  if (p === "panel.shape" && v === "none") return "No box";
  if (p.startsWith("timing.")) return `${v} s`;
  return QZ_TPL_VALUES[v] || QZ_LABELS[v] || String(v).replace(/_/g, " ");
}

const qzBeforeSpec = E => E.pv?.cmp === "original" && E.orig ? E.orig : E.base;

function qzTplDiff(E, before = qzBeforeSpec(E)) {
  if (!before || !E.spec) return [];
  const n = Math.max(before.colors?.options?.length || 0, E.spec.colors?.options?.length || 0);
  const paths = [...Object.keys(QZ_TPL_LABELS).slice(0, 4), ...Array.from({ length: n }, (_, i) => `colors.options.${i}`), ...Object.keys(QZ_TPL_LABELS).slice(4)]
    .filter(p => E.kind !== "builtin" || QZ_TPL_BUILTIN.test(p));
  return paths.filter(p => JSON.stringify(qzGet(before, p)) !== JSON.stringify(qzGet(E.spec, p)));
}

const QZ_ESEC_ICONS = { look: "image", text: "chat", layout: "copy", timing: "clock", ai: "sparkles" };

function qzTplNav(E) {
  const sec = QZ_ESECS.some(([v]) => v === E.sec) ? E.sec : "look", diff = qzTplDiff(E);
  return `<nav class="qz-tnav" role="tablist" aria-label="Template settings">${QZ_ESECS.map(([v, l]) => {
    const n = diff.filter(p => (QZ_ESECS_PATHS[v] || (() => false))(p)).length;
    return `<button role="tab" data-act="qz-esec" data-v="${v}" aria-selected="${sec === v}" aria-pressed="${sec === v}">${ic(QZ_ESEC_ICONS[v])}<span>${l}</span>${n ? `<em class="qz-tcount" title="${n} changed">${n}</em>` : ""}</button>`;
  }).join("")}</nav>`;
}

function qzTplFields(E) {
  const sp = E.spec, C = QZ.options.template_choices || {}, built = E.kind === "builtin", dis = E.busy ? "disabled" : "";
  const changed = new Set(qzTplDiff(E));
  const get = p => qzGet(sp, p);
  const tag = p => changed.has(p) ? `<em class="qz-tpl-badge qz-tag-changed">Changed</em>` : "";
  const f = (p, html) => { const [l, h] = qzTplLabel(p); return `<label class="qz-tfield ${changed.has(p) ? "qz-changed" : ""}"><span class="qz-tfield-label">${esc(l)}${tag(p)}</span>${html}${h ? `<small class="qz-field-hint">${esc(h)}</small>` : ""}</label>`; };
  const sel = (p, vals) => f(p, `<select data-tsf="${p}" ${dis}>${(vals || []).map(v => `<option value="${esc(v)}" ${String(get(p)) === String(v) ? "selected" : ""}>${esc(qzTplValue(p, v))}</option>`).join("")}</select>`);
  const col = p => { const v = String(get(p) || "#000000"); return f(p, `<span class="qz-color"><input type="color" data-tsf="${p}" value="${esc(v.toLowerCase())}" aria-label="${esc(qzTplLabel(p)[0])}" ${dis}><code>${esc(v.toUpperCase())}</code></span>`); };
  const unit = p => /\(%\)$/.test(qzTplLabel(p)[0]) ? "%" : p.startsWith("timing.") ? "sec" : "";
  const num = (p, min, max, step = 1) => f(p, `<span class="qz-num"><input type="number" data-tsf="${p}" data-num="1" min="${min}" max="${max}" step="${step}" value="${get(p) ?? ""}" ${p.startsWith("timing.") ? `placeholder="Quiz's own"` : ""} ${dis}>${unit(p) ? `<i>${unit(p)}</i>` : ""}</span>`);
  const chk = p => `<label class="qz-tswitch ${changed.has(p) ? "qz-changed" : ""}"><input type="checkbox" data-tsf="${p}" ${get(p) ? "checked" : ""} ${dis}><span>${esc(qzTplLabel(p)[0])}${tag(p)}</span></label>`;
  const group = (title, desc, inner) => `<section class="qz-tgroup"><header><h4>${title}</h4>${desc ? `<p>${desc}</p>` : ""}</header>${inner}</section>`;
  const grid = html => `<div class="qz-tgrid">${html}</div>`;
  const note = t => `<div class="qz-tnote">${ic("alert")}<p>${t}</p></div>`;
  const sec = QZ_ESECS.some(([v]) => v === E.sec) ? E.sec : "look";
  const swatches = `<div class="qz-swatches">${sp.colors.options.map((c, i) => { const p = `colors.options.${i}`;
    return `<label class="qz-swatch ${changed.has(p) ? "qz-changed" : ""}"><input type="color" data-tsf="${p}" value="${esc(c.toLowerCase())}" aria-label="${esc(qzTplLabel(p)[0])}" ${dis}><b>${qzLetters[i] || i + 1}</b><code>${esc(c.toUpperCase())}</code></label>`; }).join("")}</div>`;
  const body = {
    look: () => group("Text &amp; highlights", "Colors for words and accents on every screen.", grid(col("colors.text") + col("colors.muted") + col("colors.accent") + col("colors.accent2")))
      + group("Answer cards", "One color per answer, in order A, B, C, D. Extra colors are used when a question has more answers.", swatches)
      + (built ? note("Built-in templates keep their own background artwork. The colors above are used wherever the design draws text, badges, cards and the timer.")
        : group("Background", "What sits behind the question and answers.", grid(sel("background.style", C.bg_styles) + col("background.color1") + col("background.color2") + sel("background.pattern", C.patterns) + col("background.pattern_color") + num("background.pattern_opacity", 0, 60)))
          + group("Floating shapes", "Small decorations that drift slowly behind the quiz.", grid(sel("motion.particles", C.particles) + num("motion.count", 0, 60) + num("motion.speed", 0.1, 3, 0.1)))),
    text: () => group("Fonts", "Pick one font for headlines and one for reading text.", grid(sel("display_font", C.fonts) + sel("text_font", C.fonts)))
      + group("Question header", "The \"Question 01\" line above each question.", grid(sel("header_style", C.headers) + (built ? "" : num("panel.text_size", 50, 110)))),
    layout: () => group("Answer cards", "How the answer options look and come on screen.", grid(sel("card_entrance", C.entrances)
        + (built ? "" : sel("card.shape", C.card_shapes) + sel("card.label_style", C.label_styles) + num("card.fill_opacity", 30, 100) + num("card.outline_width", 0, 12))) + (built ? "" : chk("card.shadow")))
      + (built ? note("Card and question box shapes are part of this built-in design. Make a creator template if you want to change them.")
        : group("Question box", "The panel the question text sits in.", grid(sel("panel.shape", C.panel_shapes) + col("panel.fill") + num("panel.opacity", 0, 100) + col("panel.outline") + num("panel.outline_width", 0, 12)))),
    timing: () => group("Countdown timer", "What viewers see while they think, and for how long.", grid(sel("countdown", C.countdowns) + num("timing.countdown", 3, 30, 0.5)))
      + group("Scene lengths", "Seconds for each part of a question. Leave a box empty to keep the quiz's own timing.", grid(QZ_TIMING.map(([k, , a, b]) => num(`timing.${k}`, a, b, 0.5)).join(""))),
    ai: () => qzChatHtml(E),
  }[sec]();
  const [, title, desc] = QZ_ESECS.find(([v]) => v === sec);
  return `<div class="qz-tsec-head"><h3>${title}</h3><p>${desc}</p></div>${body}`;
}

const QZ_ESECS_PATHS = {
  look: p => /^(colors\.|background\.|motion\.)/.test(p),
  text: p => /^(display_font|text_font|header_style|panel\.text_size)$/.test(p),
  layout: p => /^(card_entrance|card\.|panel\.(shape|fill|opacity|outline|outline_width)$)/.test(p),
  timing: p => /^(countdown|timing\.)/.test(p),
};

function qzChangesHtml(E) {
  const before = qzBeforeSpec(E);
  if (!before) return `<p class="qz-hint">New template: everything you see is new. Save it to keep it.</p>`;
  const diff = qzTplDiff(E, before);
  const val = (p, v) => /^#[0-9a-f]{6}$/i.test(String(v)) ? `<span class="qz-chip-color" style="background:${esc(v)}"></span>${esc(String(v).toUpperCase())}` : esc(qzTplValue(p, v));
  const what = E.pv?.cmp === "original" ? "the original design" : "the saved version";
  return `<div class="qz-changes">
    <div class="qz-changes-head"><b>What changed${diff.length ? ` (${diff.length})` : ""}</b>
      ${diff.length ? `<button class="btn sm ghost" data-act="qz-tpl-undo-all" ${E.busy ? "disabled" : ""}>Undo all</button>` : ""}</div>
    ${diff.length ? `<ul>${diff.map(p => `<li><span class="qz-changes-name">${esc(qzTplLabel(p)[0])}</span>
      <span class="qz-changes-vals"><s>${val(p, qzGet(before, p))}</s>${ic("arrowr")}<b>${val(p, qzGet(E.spec, p))}</b></span>
      <button class="btn sm ghost" data-act="qz-tpl-undo" data-v="${esc(p)}" title="Put back the value from ${what}" ${E.busy ? "disabled" : ""}>Undo</button></li>`).join("")}</ul>`
      : `<p class="qz-hint">No differences from ${what}.</p>`}
  </div>`;
}

function qzChatHtml(E) {
  const tips = E.kind === "builtin" ? ["Warmer accent colors", "Serif headline font", "Use a bar timer", "Give 8 seconds to answer", "Cards fade in"]
    : ["Dark green background", "Serif headline font", "Pill-shaped answer cards", "Use a bar timer", "Give 8 seconds to answer", "Confetti floating shapes"];
  const log = E.chat.map(m => `<p class="qz-msg ${m.role}">${esc(m.text)}</p>`).join("")
    || `<div class="qz-chat-empty">${ic("sparkles")}<p>Tell AI what to change in plain words. It edits the same settings as the other sections, and nothing is saved until you press Save.</p></div>`;
  const A = E.art || {}, art = E.spec?.art || {}, studioOk = QZ.studio?.installed && QZ.studio?.models?.length;
  const off = E.busy || !E.spec ? "disabled" : "";
  return `<section class="qz-tgroup qz-tchat"><header><h4>Ask AI</h4><p>One change at a time works best. Check the result in the preview.</p></header>
      <div class="qz-chatlog" id="qzChatLog" aria-live="polite">${log}</div>
      <div class="qz-chat-tips" aria-label="Suggestions">${tips.map(t => `<button class="qz-chip" data-act="qz-chat-tip" data-v="${esc(t)}" ${off}>${esc(t)}</button>`).join("")}</div>
      <div class="qz-chatin"><input id="qzChatIn" maxlength="1000" data-count="qzChatCount" placeholder="e.g. make the background deep navy" aria-label="Describe a change, up to 1000 characters" ${off}>
        <button class="btn primary" data-act="qz-chat-send" ${off}>${ic("send")}${E.busy ? "Working…" : "Send"}</button></div>
      <small class="qz-charcount" id="qzChatCount" aria-live="polite">0 / 1000</small>
    </section>
    ${E.kind !== "builtin" && E.tid ? `<section class="qz-tgroup"><header><h4>AI background art</h4><p>Paint a picture for the background once. It is saved in the template right away and used in every video made with it.</p></header>
      <div class="qz-tgrid">
        <label class="qz-tfield qz-span2"><span class="qz-tfield-label">Describe the picture (optional)</span><textarea id="qzArtBrief" rows="3" maxlength="1000" data-count="qzArtCount" placeholder="e.g. misty mountains at sunrise, soft gold light" ${A.busy || E.busy ? "disabled" : ""}>${esc(E.artBrief || "")}</textarea><span class="qz-prompt-foot"><small class="qz-field-hint">Leave empty and AI picks a picture that fits the template.</small><small class="qz-charcount" id="qzArtCount" aria-live="polite">${(E.artBrief || "").length} / 1000</small></span></label>
        ${art.background ? `<label class="qz-tfield qz-span2"><span class="qz-tfield-label">Picture strength</span><span class="qz-range"><input type="range" id="qzArtStrength" min="15" max="90" step="5" value="${art.strength}" ${E.busy || A.busy ? "disabled" : ""}><output>${art.strength}%</output></span><small class="qz-field-hint">How strongly the picture shows through the background colors.</small></label>` : ""}
      </div>
      <div class="qz-tactions">
        <button class="btn sm ${art.background ? "" : "primary"}" data-act="qz-cart" data-v="prompt" ${A.busy || E.busy || !studioOk ? "disabled" : ""}>${ic("sparkles")}${A.busy ? "Painting…" : "Paint my description"}</button>
        <button class="btn sm" data-act="qz-cart" data-v="auto" ${A.busy || E.busy || !studioOk ? "disabled" : ""}>${ic("sparkles")}Let AI choose</button>
        ${art.background ? `<button class="btn sm ghost" data-act="qz-cart-del" ${A.busy || E.busy ? "disabled" : ""}>${ic("trash")}Remove picture</button>` : ""}</div>
      <p class="qz-field-hint" aria-live="polite">${esc(A.busy ? (A.stage || "Working…") : A.error || (studioOk ? "" : "The local image studio is not ready yet, so painting is unavailable."))}</p>
    </section>` : ""}`;
}

function qzTplPreviewHtml(E) {
  const S = E.sample || {}, built = E.kind === "builtin", pv = E.pv || {}, before = qzBeforeSpec(E);
  const bUrl = E.beforeUrls?.[`${pv.cmp}|${pv.moment}|${QZ.project?.settings?.format || "9:16"}`];
  const video = S.url && E.view === "video";
  const view = before ? pv.view : "after";
  const img = (url, alt) => url ? `<img src="${url}" alt="${alt}">` : `<div class="qz-loading">${ic("sparkles")}<span>${E.spec ? "Rendering…" : "Designing a new template…"}</span></div>`;
  const fig = (url, cap, alt) => `<figure>${img(url, alt)}${cap ? `<figcaption>${cap}</figcaption>` : ""}</figure>`;
  const stage = video ? `<video src="${S.url}" controls autoplay loop playsinline aria-label="Sample video"></video>`
    : view === "side" ? `${fig(bUrl, "Before", "Preview before your changes")}${fig(E.url, "After", "Preview with your changes")}`
    : view === "before" ? fig(bUrl, "Before", "Preview before your changes") : fig(E.url, "", "Preview with your changes");
  const segBtn = (act, v, l, on, extra = "") => `<button data-act="${act}" data-v="${v}" aria-pressed="${on}" ${E.busy ? "disabled" : ""} ${extra}>${l}</button>`;
  const fmt = QZ.project?.settings?.format || "9:16";
  return `<div class="qz-tpv-head"><h4>Live preview</h4><span class="qz-sub">${esc(fmt)} · same renderer as the final video</span></div>
    <div class="seg sm qz-tpv-views" role="group" aria-label="What to show">${segBtn("qz-pvv", "after", "After", view === "after" && !video)}${segBtn("qz-pvv", "before", "Before", view === "before" && !video, before ? "" : "disabled")}${segBtn("qz-pvv", "side", "Compare", view === "side" && !video, before ? "" : "disabled")}</div>
    ${built && E.edited && E.orig ? `<label class="qz-tfield qz-pv-cmp"><span class="qz-tfield-label">Compare with</span><select data-pv-cmp="1"><option value="saved" ${pv.cmp !== "original" ? "selected" : ""}>Your saved version</option><option value="original" ${pv.cmp === "original" ? "selected" : ""}>Original built-in design</option></select></label>` : ""}
    <div class="qz-ceditor-pv ar-${fmt.replace(":", "x")} ${view === "side" && !video ? "two" : ""}">${stage}</div>
    <div class="qz-tpv-moments" role="group" aria-label="Moment to preview">${QZ_PV_MOMENTS.map(([v, l]) => segBtn("qz-pvm", v, l, pv.moment === v && !video)).join("")}</div>
    ${E.tid && !built ? `<div class="qz-tpv-video">
      <div class="seg sm" role="group" aria-label="Preview type">
        <button data-act="qz-cview" data-v="still" aria-pressed="${!video}">Still frame</button>
        <button data-act="qz-cview" data-v="video" aria-pressed="${!!video}" ${S.url ? "" : "disabled"}>Sample video</button></div>
      <button class="btn sm" data-act="qz-csample" ${S.busy || E.busy || E.dirty ? "disabled" : ""} ${E.dirty ? `title="Save first: the sample video uses the saved template"` : ""}>${ic("play")}${S.busy ? "Rendering…" : S.url ? (S.stale ? "Update video" : "Re-render video") : "Render video"}</button>
      ${S.busy || S.error || E.dirty ? `<small class="qz-field-hint" aria-live="polite">${esc(S.error || S.stage || (E.dirty ? "Save first: the sample video uses the saved template." : ""))}</small>` : ""}
    </div>` : ""}
    ${qzChangesHtml(E)}`;
}

function qzEditorHtml(E) {
  const built = E.kind === "builtin", side = E.pv?.view === "side" && qzBeforeSpec(E) && E.view !== "video";
  const n = E.base ? qzTplDiff(E, E.base).length : 0;
  const kind = built ? "Built-in template" : `${esc(QZ.creators?.find(c => c.id === E.cid)?.name || "Creator")} · creator template`;
  const status = E.dirty ? `<span class="qz-tstatus warn">${n ? `${n} unsaved change${n === 1 ? "" : "s"}` : "Unsaved changes"}</span>`
    : built && E.edited ? `<span class="qz-tstatus">Edited · original kept</span>` : E.tid ? `<span class="qz-tstatus ok">${ic("check")}All changes saved</span>` : `<span class="qz-tstatus warn">Not saved yet</span>`;
  return `<header class="qz-edit-head">
    <div class="qz-edit-title"><small>${kind}</small><h2>${esc(E.spec?.label || "New template")}</h2></div>
    ${status}
    <button class="icon-btn" data-act="qz-cedit-close" title="Close" aria-label="Close the template editor" ${E.busy ? "disabled" : ""}>${ic("x")}</button></header>
  <div class="qz-tedit ${side ? "cmp" : ""}">
    ${E.spec ? qzTplNav(E) : ""}
    <div class="qz-tmain">${E.spec ? qzTplFields(E) : qzChatHtml(E)}</div>
    <aside class="qz-tpv" aria-label="Preview">${qzTplPreviewHtml(E)}</aside>
  </div>
  <footer class="qz-edit-foot">
    <span class="qz-sub">${E.dirty ? "Check your changes in the preview, then save." : built ? "Saving keeps the original built-in design, so you can reset any time." : ""}</span>
    <span class="qz-spacer"></span>
    ${built ? `<button class="btn ghost" data-act="qz-btpl-reset" data-v="${esc(E.tid)}" ${E.busy || !E.edited ? "disabled" : ""}>${ic("undo")}Reset to default</button>`
      : E.tid ? `<button class="btn ghost" data-act="qz-ctpl-save" ${E.busy || !E.spec ? "disabled" : ""}>${ic("copy")}Save as copy</button>` : ""}
    <button class="btn" data-act="qz-cedit-close" ${E.busy ? "disabled" : ""}>Cancel</button>
    <button class="btn primary" data-act="qz-edit-save" ${E.busy || !E.spec || (E.tid && !E.dirty) ? "disabled" : ""}>${E.busy && E.saving ? "Saving…" : "Save changes"}</button>
  </footer>`;
}

function qzBuiltinHtml() {
  const sel = QZ.project.settings.template;
  const items = QZ.options.templates.map(t => `
    <div class="qz-tpl-wrap">
      <button class="qz-tpl ${sel === t.id ? "on" : ""}" data-act="qz-ctpl-pick" data-v="${esc(t.id)}" aria-pressed="${sel === t.id}">
        <img src="${qzThumbSrc(t)}" alt="" loading="lazy"><b>${esc(t.label)}${t.edited ? ` <em class="qz-tpl-badge">Edited</em>` : ""}</b><small>${esc(t.description)}</small></button>
      <span class="qz-tpl-tools"><button class="icon-btn" data-act="qz-btpl-edit" data-v="${esc(t.id)}" title="Edit template" aria-label="Edit ${esc(t.label)}">${ic("sliders")}</button></span>
    </div>`).join("");
  return `<div class="qz-creator">
    <p class="qz-hint">Use a template's ${ic("sliders")} button to change it by hand or with AI. Saved edits become your own version, and Reset to default brings the original back.</p>
    <div class="qz-tpls">${items}</div></div>`;
}

async function qzTplPersist(E, asNew = false) {
  if (E.kind !== "builtin") return qzCtplPersist(E, asNew);
  qzSyncBuiltin(await send(`/api/quiz/templates/${E.tid}/override`, { spec: E.spec }, "PUT"));
}

function qzSyncBuiltin(r) {
  const t = QZ.options.templates.find(t => t.id === r.id);
  if (t) Object.assign(t, { edited: r.edited, updated_at: r.updated_at, spec: r.edited ? r.spec : undefined });
  if (QZ.cedit?.kind === "builtin" && QZ.cedit.tid === r.id) {
    Object.values(QZ.cedit.beforeUrls || {}).forEach(u => URL.revokeObjectURL(u));
    Object.assign(QZ.cedit, { spec: r.spec, base: qzClone(r.spec), edited: r.edited, dirty: false, beforeUrls: {}, pv: { ...QZ.cedit.pv, cmp: "saved" } });
  }
  if (QZ.project.settings.template === r.id) qzDirty(true);
}

function qzTplField(el) {
  const E = QZ.cedit, keys = el.dataset.tsf.split("."), last = keys.pop();
  const obj = keys.reduce((o, k) => (o[k] ||= {}), E.spec);
  if (el.type === "checkbox") obj[last] = el.checked;
  else if (el.dataset.num && el.value === "") delete obj[last];
  else obj[last] = el.dataset.num ? Number(el.value) : el.value;
  E.dirty = E.base ? qzTplDiff(E, E.base).length > 0 : true;
  qzCreatorRun(E, () => {});
}

function qzTplUndo(path) {
  const E = QZ.cedit, before = qzBeforeSpec(E);
  if (!E?.spec || !before || E.busy) return;
  if (path) { const v = qzGet(before, path); if (v === undefined) { const keys = path.split("."), last = keys.pop(); delete qzGet(E.spec, keys.join("."))?.[last]; } else qzSetPath(E.spec, path, qzClone(v)); }
  else E.spec = { ...qzClone(before), label: E.spec.label, description: E.spec.description, art: E.spec.art };
  E.dirty = E.base ? qzTplDiff(E, E.base).length > 0 : true;
  qzCreatorRun(E, () => {});
}

function qzPvKey(E) { return `${E.pv.cmp}|${E.pv.moment}|${QZ.project?.settings?.format || "9:16"}`; }

async function qzPvFetch(E, spec) {
  const r = await fetch("/api/quiz/creators/preview", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ spec, builtin: E.kind === "builtin" ? E.tid : "", moment: E.pv.moment, format: QZ.project?.settings?.format || "9:16" }) });
  if (!r.ok) throw new Error(r.statusText);
  return URL.createObjectURL(await r.blob());
}

async function qzBuiltinEdit(id, draw = true) {
  try {
    const r = await api(`/api/quiz/templates/${id}/spec`);
    if (QZ.cedit?.url) URL.revokeObjectURL(QZ.cedit.url);
    QZ.cedit = { kind: "builtin", cid: "default", tid: id, spec: r.spec, base: qzClone(r.spec), orig: r.default, edited: r.edited, chat: [], busy: false, url: "", sec: "look" };
  } catch (err) { toast(err.message, "bad"); return; }
  if (draw) drawQuiz();
  await qzCreatorPreview(); qzDrawEditor();
}

function qzCreatorEdit(tid, draw = true) {
  const c = (QZ.creators || []).find(c => c.templates.some(t => t.id === tid && !t.builtin));
  if (!c) return;
  if (QZ.cedit?.url) URL.revokeObjectURL(QZ.cedit.url);
  const spec = c.templates.find(t => t.id === tid).spec;
  QZ.cedit = { kind: "creator", cid: c.id, tid, spec: qzClone(spec), base: qzClone(spec), chat: [], busy: false, url: "", sec: "look" };
  if (draw) drawQuiz();
  qzCreatorPreview().then(qzDrawEditor);
}

function qzDrawEditor() {
  let d = $("#qzEditDlg");
  const E = QZ.cedit;
  if (!E) { if (d?.open) d.close(); return; }
  if (!d) {
    d = document.createElement("dialog");
    d.id = "qzEditDlg"; d.className = "qz-edit-dlg"; d.setAttribute("aria-label", "Edit template");
    d.addEventListener("cancel", ev => { ev.preventDefault(); qzEditCancel(); });
    document.body.append(d);
  }
  const sc = [".qz-tmain", ".qz-tpv"].map(q => d.querySelector(q)?.scrollTop || 0);
  put(d, qzEditorHtml(E));
  [".qz-tmain", ".qz-tpv"].forEach((q, i) => { const el = d.querySelector(q); if (el) el.scrollTop = sc[i]; });
  if (!d.open) d.showModal();
}

function qzEditClose(draw = true) {
  if (QZ.cedit?.url) URL.revokeObjectURL(QZ.cedit.url);
  Object.values(QZ.cedit?.beforeUrls || {}).forEach(u => URL.revokeObjectURL(u));
  QZ.cedit = null;
  if (draw) drawQuiz(); else qzDrawEditor();
}

async function qzEditCancel() {
  const E = QZ.cedit;
  if (!E || E.busy) return;
  if (E.dirty && !(await ask("Discard changes?", "Your changes to this template are not saved.", "Discard", true))) return;
  qzEditClose();
}

async function qzEditSave(asNew = false) {
  const E = QZ.cedit;
  if (!E?.spec || E.busy) return;
  E.busy = E.saving = true; qzDrawEditor();
  try {
    await qzTplPersist(E, asNew);
    toast(asNew ? `Saved a copy as "${E.spec.label}".` : "Template saved.", "ok");
    E.busy = false;
    qzEditClose();
  } catch (err) { toast(err.message, "bad", "Save failed"); E.busy = E.saving = false; qzDrawEditor(); }
}

async function qzBuiltinReset(id) {
  const t = QZ.options.templates.find(t => t.id === id);
  if (!(await ask(`Reset "${t?.label || id}"?`, "Your changes to this built-in template are removed and the original design comes back.", "Reset"))) return;
  try { qzSyncBuiltin(await api(`/api/quiz/templates/${id}/override`, { method: "DELETE" })); toast("Template reset to default.", "ok"); }
  catch (err) { toast(err.message, "bad"); return; }
  if (QZ.cedit?.tid === id) await qzCreatorPreview();
  drawQuiz();
}

function qzAskName() {
  return new Promise(res => {
    const d = $("#formdlg");
    d.innerHTML = `<form method="dialog" class="dlg">
      <h2>New creator</h2>
      <p class="help">Each creator gets a tab of their own original templates, kept visually distinct from other creators.</p>
      <label class="qz-field"><span>Creator name</span><input id="qzCreatorName" maxlength="40" required autocomplete="off" placeholder="e.g. Brainy Bites"></label>
      <div class="dlg-foot">
        <button class="btn" type="button" data-act="qz-dlg-cancel">Cancel</button>
        <button class="btn primary" value="yes">Save creator</button>
      </div>
    </form>`;
    d.onclose = () => res(d.returnValue === "yes" ? $("#qzCreatorName").value.trim() : "");
    d.returnValue = "no";
    d.showModal();
    $("#qzCreatorName").focus();
  });
}

async function qzCreatorPreview() {
  const E = QZ.cedit;
  if (!E?.spec) return;
  E.pv ||= { moment: "reveal", view: "after", cmp: "saved" };
  try {
    const url = await qzPvFetch(E, E.spec);
    if (E.url) URL.revokeObjectURL(E.url);
    E.url = url;
    const before = qzBeforeSpec(E), key = qzPvKey(E);
    if (before && E.pv.view !== "after" && !E.beforeUrls?.[key]) (E.beforeUrls ||= {})[key] = await qzPvFetch(E, before);
  } catch (err) { toast(err.message, "bad", "Preview failed"); }
}

async function qzCreatorRun(E, fn) {
  E.busy = true; drawQuiz();
  try { await fn(); } catch (err) { toast(err.message, "bad"); }
  E.busy = false;
  if (E.sample?.url) E.sample.stale = true;
  if (QZ.cedit === E) { await qzCreatorPreview(); drawQuiz(); const log = $("#qzChatLog"); if (log) log.scrollTop = log.scrollHeight; $("#qzChatIn")?.focus(); }
}

function qzCreatorGen(cid) {
  const E = QZ.cedit = { kind: "creator", cid, tid: null, spec: null, base: null, chat: [], busy: false, url: "", sec: "ai" };
  qzCreatorRun(E, async () => {
    const r = await send(`/api/quiz/creators/${cid}/ai/generate`, {});
    E.spec = r.spec;
    E.dirty = true;
    E.chat.push({ role: "assistant", text: r.source === "ai" ? `Here's a new original look: "${r.spec.label}". Tell me what to change.` : `AI is offline, so I made a random original look: "${r.spec.label}". Simple edits still work.` });
  });
}

function qzChatSend() {
  const E = QZ.cedit, inp = $("#qzChatIn");
  const msg = inp?.value.trim();
  if (!E?.spec || E.busy || !msg) return;
  E.chat.push({ role: "user", text: msg });
  qzCreatorRun(E, async () => {
    const r = await send(E.kind === "builtin" ? `/api/quiz/templates/${E.tid}/ai/edit` : `/api/quiz/creators/${E.cid}/ai/edit`, { spec: E.spec, message: msg, history: E.chat.slice(-7, -1) });
    E.spec = r.spec;
    E.dirty = true;
    E.chat.push({ role: "assistant", text: r.reply });
  });
}

async function qzCtplPersist(E, asNew = false) {
  const r = await send(`/api/quiz/creators/${E.cid}/templates`, { spec: E.spec, id: asNew ? null : E.tid });
  E.tid = r.id;
  await qzLoadCreators();
  if (QZ.project.settings.template === r.id) qzDirty(true);
  return r;
}

async function qzWaitJob(id, tick) {
  for (;;) {
    const j = await api(`/api/quiz/jobs/${id}`);
    tick(j);
    if (!["queued", "running"].includes(j.status)) return j;
    await new Promise(r => setTimeout(r, 1500));
  }
}

async function qzCreatorArt(usePrompt) {
  const E = QZ.cedit;
  if (!E?.tid) return;
  E.artBrief = $("#qzArtBrief")?.value.trim() || "";
  if (usePrompt && !E.artBrief) { toast("Type a prompt first, or let AI pick from the template.", "bad"); $("#qzArtBrief")?.focus(); return; }
  const A = E.art = { busy: true, stage: "Starting AI image studio" };
  drawQuiz();
  try {
    const r = await send(`/api/quiz/creators/${E.cid}/templates/${E.tid}/art`, { brief: usePrompt ? E.artBrief : "" });
    const j = await qzWaitJob(r.job_id, j => { A.stage = j.stage; if (QZ.cedit === E) { const h = $(".qz-ceditor-tools .qz-hint:last-child"); if (h) h.textContent = j.stage || ""; } });
    if (j.status !== "completed") throw new Error(j.error || "AI art failed");
    E.spec = { ...E.spec, art: j.result.template.spec.art };
    await qzLoadCreators();
    E.chat.push({ role: "assistant", text: "Painted a new AI background. It is saved in the template and every video made with it uses this art." });
    if (E.sample?.url) E.sample.stale = true;
  } catch (err) { A.error = err.message; toast(err.message, "bad", "AI art"); }
  A.busy = false;
  if (QZ.cedit === E) { await qzCreatorPreview(); E.view = "still"; drawQuiz(); }
}

async function qzCreatorSample() {
  const E = QZ.cedit;
  if (!E?.tid) return;
  const S = E.sample = { ...(E.sample || {}), busy: true, stage: "Starting renderer", error: "" };
  drawQuiz();
  try {
    const r = await send(`/api/quiz/creators/${E.cid}/templates/${E.tid}/sample`, { format: QZ.project?.settings?.format || "9:16" });
    const j = await qzWaitJob(r.job_id, j => { S.stage = `${j.stage || ""}${j.progress ? ` · ${Math.round(j.progress)}%` : ""}`; const h = $(".qz-ceditor-tools > .qz-hint"); if (QZ.cedit === E && h) h.textContent = S.stage; });
    if (j.status !== "completed") throw new Error(j.error || "Sample render failed");
    S.url = `/api/quiz/creators/templates/${E.tid}/sample?v=${Date.now()}`;
    S.stale = false;
    E.view = "video";
  } catch (err) { S.error = err.message; toast(err.message, "bad", "Sample video"); }
  S.busy = false;
  if (QZ.cedit === E) drawQuiz();
}

function qzUseTemplate(id) {
  const s = QZ.project.settings;
  s.template = id;
  Object.assign(s.timing ||= {}, { countdown: QZ.options.defaults.timing.countdown }, qzTplInfo(id)?.spec?.timing || {});
  qzDirty(true); drawQuiz();
}

async function qzCreatorDelete(kind, d) {
  const c = QZ.creators.find(c => c.id === QZ.tplTab);
  if (!c) return;
  const t = kind === "one" ? c.templates.find(t => t.id === d.v) : null;
  const [title, text, url] = kind === "creator" ? [`Delete ${c.name}?`, `This removes the creator and all ${c.templates.length} of their templates. Default templates are not affected.`, `/api/quiz/creators/${c.id}`]
    : kind === "all" ? [`Delete all of ${c.name}'s templates?`, `All ${c.templates.length} templates will be removed. The creator stays.`, `/api/quiz/creators/${c.id}/templates`]
    : [`Delete "${t?.label}"?`, "This template will be removed from the creator.", `/api/quiz/creators/${c.id}/templates/${d.v}`];
  if (!(await ask(title, text, "Delete", true))) return;
  const gone = kind === "one" ? [d.v] : c.templates.map(t => t.id);
  try { await api(url, { method: "DELETE" }); } catch (err) { toast(err.message, "bad"); return; }
  if (QZ.cedit && (kind !== "one" ? QZ.cedit.cid === c.id : QZ.cedit.tid === d.v)) QZ.cedit = null;
  if (kind === "creator") QZ.tplTab = "default";
  if (gone.includes(QZ.project.settings.template)) { QZ.project.settings.template = QZ.options.defaults.template; qzDirty(true); }
  await qzLoadCreators(); drawQuiz(); toast("Deleted.", "ok");
}

async function qzFrameBlob(body, kind = "frame") {
  const r = await fetch(`/api/quiz/projects/${QZ.project.id}/${kind}`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ quiz: QZ.project.quiz, settings: QZ.project.settings, ...body })
  });
  if (!r.ok) { let d = r.statusText; try { d = (await r.json()).detail || d; } catch {} throw new Error(d); }
  return URL.createObjectURL(await r.blob());
}

function qzOverflowPill(i) {
  const hit = QZ.overflow.find(o => o.index === i);
  return hit ? `<span class="qz-pill needs_review" title="Shrunk to the smallest size and still cut off in this template">Too long: ${esc(hit.parts.join(", "))}</span>` : "";
}

function qzOverflowHtml() {
  if (!QZ.overflow.length) return "";
  const rows = QZ.overflow.slice(0, 8).map(o => `<li>Q${o.index + 1}: ${esc(o.parts.join(", "))}</li>`).join("");
  const more = QZ.overflow.length > 8 ? `<li>…and ${QZ.overflow.length - 8} more</li>` : "";
  return `<ul class="qz-notes"><li><b>Text gets cut off in this template.</b> Shorten it or pick a roomier template.</li>${rows}${more}</ul>
    <button class="btn sm" data-act="qz-step" data-step="review">Fix in Review</button>`;
}

async function qzCheckOverflow() {
  const P = QZ.project;
  if (!P.id || !(P.quiz?.questions || []).length) return;
  try { QZ.overflow = (await send(`/api/quiz/projects/${P.id}/overflow`, { quiz: P.quiz, settings: P.settings })).issues || []; }
  catch { return; }
  const box = $("#qzOverflow");
  if (box) box.innerHTML = qzOverflowHtml();
  document.querySelectorAll("[data-ovf]").forEach(el => { el.innerHTML = qzOverflowPill(+el.dataset.ovf); });
}

function qzPhases() {
  const s = QZ.project.settings, q0 = QZ.project.quiz?.questions?.[0], one = s.split === "multiple";
  return [...(qzHookLong() && s.hook !== false ? [["hook", "Hook"]] : []),
    ...(s.timing?.intro > 0 && (!one || s.split_intro) ? [["intro", "Intro"]] : []),
    ["read", "Question"], ["countdown", s.stickman?.enabled && s.stickman?.think && qzInputKind() !== "wordlist" ? "Thinking" : "Countdown"], ["reveal", "Answer"],
    ...(s.stickman?.enabled && qzInputKind() !== "wordlist" ? [["cheer", "Celebrate"]] : []),
    ...(s.show_explanation && (q0?.explanation || "").trim() ? [["explanation", "Explanation"]] : []),
    ...(s.timing?.outro > 0 && (!one || s.split_outro) ? [["outro", "Final screen"]] : [])];
}

const QZ_LIST_REVEALS = { flip: "Flip in", pop: "Pop in", drop: "Drop in", fade: "Fade in", type: "Type one by one", instant: "Off: show the word at once" };
const QZ_LIST_SPEEDS = { fast: "Fast (0.5s)", normal: "Normal (0.8s)", slow: "Slow (1.2s)" };
const QZ_MOMENTS = [
  [/^settings\.intro_/, "intro"], [/^settings\.outro_/, "outro"],
  [/^settings\.(timing\.countdown|countdown_style|timer_position|stickman\.think\w*)$/, "countdown"],
  [/^settings\.stickman\.(celebration|phrase2)$/, "cheer"],
  [/^settings\.(list_reveal\w*|list_dashes|timing\.reveal|reveal_style|dim_incorrect|transition_style|stickman\.(enabled|gesture|phrase1|duration))$/, "reveal"],
  [/^settings\.(show_explanation|blur_explanation|timing\.explanation|explanation_style\.\w+|ai_visuals\.questions|stickman\.explain\w*)$/, "explanation"],
];

function qzFollow(path) {
  const st = QZ.project.settings.stickman || {};
  const want = path === "settings.stickman.character" ? (st.enabled ? "reveal" : st.explain && st.explain !== "off" ? "explanation" : "")
    : (QZ_MOMENTS.find(([re]) => re.test(path)) || [])[1];
  if (!want || QZ.design.phase === want || !qzPhases().some(([v]) => v === want)) return;
  QZ.design.playing = false;
  QZ.design.phase = want;
  document.querySelectorAll('[data-act="qz-dphase"]').forEach(b => b.setAttribute("aria-pressed", b.dataset.v === want));
}

/* ---------- Explanation style (saved per template) */
const QZ_FONT_NAMES = { anton: "Anton", archivo: "Archivo Black", poppins_black: "Poppins Black", poppins_xb: "Poppins Extra Bold", luckiest: "Luckiest Guy",
  bangers: "Bangers", lilita: "Lilita One", segoe_b: "Segoe UI Bold", segoe_sb: "Segoe UI Semibold", georgia_b: "Georgia Bold", segoe_print: "Segoe Print",
  inkfree: "Ink Free", comic_b: "Comic Sans Bold", consolas_b: "Consolas Bold", georgia_bi: "Georgia Bold Italic", constan_b: "Constantia Bold", candara_b: "Candara Bold" };
const QZ_EXPL_WORDS = { center: "Center", left: "Left", top: "Top", bottom: "Bottom", slide: "Slide up", fade: "Fade in", pop: "Pop", none: "No animation" };

async function qzExplainLoad(tid, apply = false) {
  if (!tid) return;
  QZ.explain = { tid, loading: true };
  try {
    const r = await api(`/api/quiz/templates/${encodeURIComponent(tid)}/explanation`);
    if (QZ.project.settings.template !== tid) return;
    QZ.explain = { tid, default: r.default, saved: r.saved };
  } catch {
    QZ.explain = { tid, failed: true };
    return;
  }
  const s = QZ.project.settings, sv = QZ.explain.saved;
  if (apply) {
    s.explanation_style = sv ? { ...sv.style } : {};
    if (sv) { s.blur_explanation = sv.blur; (s.timing ||= {}).explanation = sv.duration; }
    qzDirty(true);
  } else if (sv && !Object.keys(s.explanation_style || {}).length) {
    s.explanation_style = { ...sv.style };
  }
  if (QZ.step === "design") drawQuiz();
}

function qzExplainHtml(s, field) {
  const ex = QZ.explain;
  if (ex?.tid !== s.template) { qzExplainLoad(s.template); return ""; }
  if (ex.loading) return `<section class="qz-card"><p class="qz-hint">Loading the explanation style…</p></section>`;
  if (ex.failed) return `<section class="qz-card"><p class="qz-hint warn">Explanation styles can't be customized for this template.</p></section>`;
  const st = s.explanation_style || {}, custom = Object.keys(st).length > 0, O = QZ.options.explanation || {};
  const label = (QZ.options.templates || []).find(t => t.id === s.template)?.label || s.template;
  const p = k => `settings.explanation_style.${k}`;
  const fonts = O.fonts || [];
  const unsaved = custom && JSON.stringify(st) !== JSON.stringify(ex.saved?.style || null);
  const status = !custom ? `Using <b>${esc(label)}</b>'s default explanation design.`
    : ex.saved ? (unsaved ? `<b>Unsaved changes.</b> Save to keep them for ${esc(label)}.` : `Saved for <b>${esc(label)}</b>. Applied every time you pick this template.`)
    : `Custom style, not saved yet. Save it to reuse it with ${esc(label)}.`;
  return `
        <section class="qz-card">${qzCardHead("Explanation style", `Design the "why" screen. Your style can be saved for ${esc(label)} and comes back whenever you use it.`,
          custom ? "" : `<button class="btn sm" data-act="qz-expl-custom">${ic("sliders")}Customize</button>`)}
          ${custom ? `
          <span class="qz-sublabel">Title</span>
          <div class="qz-checks">${qzCheck(p("show_title"), "Show a title")}${qzCheck(p("show_answer"), "Show the correct answer above it")}</div>
          <div class="qz-grid">${qzText(p("title"), "Title text", "DID YOU KNOW?")}${field("Title font", qzSel(p("title_font"), fonts, v => QZ_FONT_NAMES[v] || v))}</div>
          <div class="qz-grid">${qzRange(p("title_size"), "Title size", 24, 80, 1, "px")}${qzColor(p("title_color"), "Title color", ex.default.title_color)}</div>
          <span class="qz-sublabel">Text</span>
          <div class="qz-grid">${field("Text font", qzSel(p("font"), fonts, v => QZ_FONT_NAMES[v] || v))}${field("Alignment", qzSel(p("align"), O.aligns || ["center"], v => QZ_EXPL_WORDS[v] || v))}</div>
          <div class="qz-grid">${qzRange(p("text_size"), "Text size", 30, 90, 1, "px")}${qzColor(p("text_color"), "Text color", ex.default.text_color)}</div>
          <span class="qz-sublabel">Box</span>
          <div class="qz-grid">${qzColor(p("bg_color"), "Background", ex.default.bg_color)}${qzRange(p("bg_opacity"), "Background opacity", 0, 100, 1, "pct")}</div>
          <div class="qz-grid">${qzColor(p("border_color"), "Border color", ex.default.border_color)}${qzRange(p("border_width"), "Border width", 0, 12, 1, "px")}</div>
          <div class="qz-grid">${qzRange(p("radius"), "Corner roundness", 0, 60, 1, "px")}${qzRange(p("width"), "Width", 50, 100, 1, "pct")}</div>
          <span class="qz-sublabel">Placement &amp; motion</span>
          <div class="qz-grid">${field("Position", qzSel(p("position"), O.positions || ["center"], v => QZ_EXPL_WORDS[v] || v))}${field("Entrance", qzSel(p("entrance"), O.entrances || ["slide"], v => QZ_EXPL_WORDS[v] || v))}</div>` : ""}
          <p class="qz-hint">${status}</p>
          <div class="qz-head-btns">
            ${custom ? `<button class="btn sm" data-act="qz-expl-save">${ic("check")}Save for ${esc(label)}</button>` : ""}
            ${custom || ex.saved ? `<button class="btn sm ghost" data-act="qz-expl-reset">${ic("undo")}Reset to default</button>` : ""}
          </div>
        </section>`;
}

async function qzExplainSave() {
  const s = QZ.project.settings, tid = s.template;
  try {
    const r = await send(`/api/quiz/templates/${encodeURIComponent(tid)}/explanation`,
      { style: s.explanation_style, blur: s.blur_explanation, duration: s.timing?.explanation }, "PUT");
    QZ.explain = { ...QZ.explain, saved: r.saved };
    s.explanation_style = { ...r.saved.style };
    qzDirty(true);
    toast("Explanation style saved for this template.", "ok");
  } catch (err) { toast(err.message, "bad", "Save failed"); }
  drawQuiz();
}

async function qzExplainReset() {
  const s = QZ.project.settings, tid = s.template;
  if (!(await ask("Reset explanation style?", "Remove the saved explanation style for this template and go back to its default design?", "Reset", true))) return;
  try {
    const r = await api(`/api/quiz/templates/${encodeURIComponent(tid)}/explanation`, { method: "DELETE" });
    QZ.explain = { tid, default: r.default, saved: null };
    s.explanation_style = {};
    const d = QZ.options.defaults || {};
    s.blur_explanation = d.blur_explanation ?? true;
    (s.timing ||= {}).explanation = d.timing?.explanation ?? 4;
    qzDirty(true);
    toast("Explanation style reset to the template default.", "ok");
  } catch (err) { toast(err.message, "bad", "Reset failed"); }
  drawQuiz();
}

function qzFavs() {
  try { return JSON.parse(localStorage.getItem("qzFavTemplates") || "[]"); } catch { return []; }
}

function qzTplHidden(t) {
  const q = (QZ.tplQuery || "").trim().toLowerCase();
  return !!q && !`${t.label} ${t.description} ${t.group}`.toLowerCase().includes(q);
}

async function qzRefreshDesignFrame() {
  if (!QZ.project.id) return;
  if (QZ.design.busy) { QZ.design.pending = true; return; }
  QZ.design.busy = true;
  try {
    qzCheckOverflow();
    const qi = qzQi(), phase = QZ.design.phase === "scrub" ? "scrub" : qzPhases().some(([v]) => v === QZ.design.phase) ? QZ.design.phase : "reveal";
    const at = phase === "scrub" ? { question: qi, frac: QZ.design.scrub || 0 }
      : phase === "cheer" ? { question: qi, phase: "reveal", frac: 0.72 }
      : ["hook", "intro", "outro"].includes(phase) ? { segment: phase, offset: 1.6 }
      : { question: qi, phase, offset: { read: 0.4, countdown: 1, reveal: 0.8, explanation: 1.4 }[phase] };
    if (QZ.designTab !== "thumb") {
      const url = await qzFrameBlob({ at, width: 420 });
      if (QZ.design.url) URL.revokeObjectURL(QZ.design.url);
      QZ.design.url = url;
      const img = $("#qzDesignFrame");
      if (img) img.src = url;
    } else if (QZ.project.settings.thumbnail?.enabled) {
      const turl = await qzFrameBlob({ width: QZ.project.settings.format === "9:16" ? 480 : 720 }, "thumbnail");
      if (QZ.design.thumb) URL.revokeObjectURL(QZ.design.thumb);
      QZ.design.thumb = turl;
      const timg = $("#qzThumbFrame");
      if (timg) timg.src = turl;
      if ($(".qz-tlooks img") && QZ.thumbsFor !== QZ.project.id && !QZ.thumbsBusy) qzThumbAll(true);
    }
  } catch (err) { toast(err.message, "bad", "Preview failed"); }
  QZ.design.busy = false;
  if (QZ.design.pending) { QZ.design.pending = false; qzRefreshDesignFrame(); }
}

function qzQi() {
  return Math.max(0, Math.min((QZ.project.quiz?.questions || []).length - 1, QZ.design.qi || 0));
}

function qzDesignPlayBtn() {
  const b = $('[data-act="qz-dplay"]'), on = !!QZ.design.playing;
  if (b) { b.innerHTML = ic(on ? "pause" : "play"); b.setAttribute("aria-pressed", on); b.title = `${on ? "Pause" : "Play"} question ${qzQi() + 1}`; b.setAttribute("aria-label", b.title); }
}

async function qzDesignPlay() {
  const D = QZ.design;
  if (D.playing) { D.playing = false; qzDesignPlayBtn(); return; }
  D.playing = true;
  qzDesignPlayBtn();
  try {
    const { timeline } = await send(`/api/quiz/projects/${QZ.project.id}/timeline`, { quiz: QZ.project.quiz, settings: QZ.project.settings });
    const seg = timeline.segments.find(s => s.kind === "question" && s.index === qzQi());
    const t0 = performance.now();
    while (seg && D.playing && QZ.step === "design" && !QZ.cfgOpen) {
      const t = seg.start + (performance.now() - t0) / 1000;
      if (t >= seg.end) break;
      const url = await qzFrameBlob({ t, width: 420 });
      const img = $("#qzDesignFrame");
      if (!D.playing || !img) { URL.revokeObjectURL(url); break; }
      if (D.url) URL.revokeObjectURL(D.url);
      D.url = img.src = url;
      D.scrub = (t - seg.start) / (seg.end - seg.start);
      const sc = $("#qzScrub");
      if (sc) sc.value = Math.round(D.scrub * 1000);
    }
  } catch (err) { toast(err.message, "bad", "Preview failed"); }
  D.playing = false;
  qzDesignPlayBtn();
  if (QZ.step === "design") qzRefreshDesignFrame();
}

function qzHookLong() {
  return QZ.project.settings.split !== "multiple" && (QZ.project.quiz?.questions?.length || 0) > 1;
}

function qzHookCardHtml(show) {
  const s = QZ.project.settings, on = s.hook !== false, long = qzHookLong();
  const batch = s.split === "multiple" ? Math.min(s.shorts_size || 1, QZ.project.quiz?.questions?.length || 0) : 0;
  return `<section class="qz-card" ${show("brand")}>${qzCardHead("Hook", long ? "The first 3 seconds: a bold challenge plus a peek at the hardest question, read out loud." : "A sticker on the question that is read out loud, so viewers stop scrolling.",
    `<span class="qz-head-btns"><button class="btn sm" data-act="qz-hook-ai" ${QZ.design.hookAi || !on ? "disabled" : ""}>${ic("sparkles")}${QZ.design.hookAi ? "Writing…" : "Write with AI"}</button>
    <label class="qz-switch"><input type="checkbox" data-qf="settings.hook" ${on ? "checked" : ""}><span>${on ? "On" : "Off"}</span></label></span>`)}
    ${on ? `<div class="qz-grid">${qzText("settings.hook_text", "Hook line", long ? "Automatic, e.g. ONLY 2% GET ALL 20 RIGHT" : batch > 1 ? `Automatic, e.g. CAN YOU GET ALL ${batch} RIGHT?` : "Automatic, e.g. 99% GET THIS WRONG!")}
    ${long ? qzText("settings.hook_sub", "Second line", "Automatic, e.g. The last one is almost impossible.") : ""}</div>
    <p class="qz-hint">Leave empty for an automatic viral hook. Your own text is read out as written.${batch > 1 ? ` Write <b>{q}</b> for the number of questions in each Short, e.g. CAN YOU GET ALL {q}? The last Short may have fewer.` : ""}</p>` : ""}
  </section>`;
}

async function qzHookAi() {
  const P = QZ.project;
  if (!P.id || QZ.design.hookAi) return;
  QZ.design.hookAi = true;
  drawQuiz();
  try {
    Object.assign(P.settings, await send(`/api/quiz/projects/${P.id}/hook/ai`, { quiz: P.quiz, settings: P.settings }));
    qzDirty(true);
  } catch (err) { toast(err.message, "bad", "AI hook failed"); }
  QZ.design.hookAi = false;
  if (QZ.step === "design" && QZ.project === P) drawQuiz();
}

async function qzThumbAll(auto) {
  const P = QZ.project, t = P.settings.thumbnail;
  if (!P.id || QZ.thumbsBusy) return;
  QZ.thumbsBusy = true;
  QZ.thumbsFor = P.id;
  drawQuiz();
  try {
    if (!t.headline && !auto) await qzThumbAi(true);
    QZ.thumbsBusy = true;
    const jobs = [...(QZ.options.thumbnail_layouts || []).map(({ id }) => [id, `#qzTL-${id}`, { layout: id }]),
      ...(QZ.options.thumbnail_styles || []).map(({ id }) => ["s:" + id, `#qzTS-${id}`, { style: id }])];
    for (const [key, sel, over] of jobs) {
      if (QZ.project !== P) break;
      const url = await qzFrameBlob({ width: 300, settings: { ...P.settings, thumbnail: { ...P.settings.thumbnail, ...over } } }, "thumbnail");
      if (QZ.thumbs?.[key]) URL.revokeObjectURL(QZ.thumbs[key]);
      (QZ.thumbs ||= {})[key] = url;
      const img = $(sel);
      if (img) img.src = url;
    }
  } catch (err) { toast(err.message, "bad", "Thumbnails failed"); }
  QZ.thumbsBusy = false;
  if (QZ.step === "design" && QZ.project === P) drawQuiz();
}

function qzTvarLabel(v) {
  const O = QZ.options;
  return [(O.thumbnail_styles || []).find(l => l.id === v.style)?.label, (O.thumbnail_layouts || []).find(l => l.id === v.layout)?.label].filter(Boolean).join(" · ");
}

async function qzThumbVariations() {
  const P = QZ.project, t = P.settings.thumbnail, O = QZ.options;
  if (!P.id || QZ.tvarsBusy) return;
  const pick = a => a[Math.floor(Math.random() * a.length)];
  const styles = (O.thumbnail_styles || []).map(l => l.id), layouts = (O.thumbnail_layouts || []).map(l => l.id), fonts = O.thumbnail_fonts || [""];
  if (!styles.length || !layouts.length) return;
  const seen = new Set([`${t.style}|${t.layout || "classic"}`]), list = [];
  for (let n = 0; list.length < 6 && n < 200; n++) {
    const v = { style: pick(styles), layout: list.length < layouts.length ? layouts[(list.length + layouts.indexOf(t.layout || "classic") + 1) % layouts.length] : pick(layouts), font: pick(fonts) };
    if (seen.has(`${v.style}|${v.layout}`) || (n < 150 && list.some(x => x.style === v.style))) continue;
    seen.add(`${v.style}|${v.layout}`); list.push(v);
  }
  QZ.tvars?.list.forEach(v => v.url && URL.revokeObjectURL(v.url));
  QZ.tvars = { for: P.id, list };
  QZ.tvarsBusy = true;
  drawQuiz();
  try {
    if (!t.headline) await qzThumbAi(true);
    QZ.tvarsBusy = true;
    for (const [i, v] of list.entries()) {
      if (QZ.project !== P || QZ.tvars.list !== list) break;
      v.url = await qzFrameBlob({ width: 360, settings: { ...P.settings, thumbnail: { ...P.settings.thumbnail, style: v.style, layout: v.layout, font: v.font, headline_color: "", accent_color: "", subline_color: "", badge_color: "" } } }, "thumbnail");
      const img = $(`#qzTV-${i}`);
      if (img) img.src = v.url;
    }
  } catch (err) { toast(err.message, "bad", "Variations failed"); }
  QZ.tvarsBusy = false;
  if (QZ.step === "design" && QZ.project === P) drawQuiz();
}

async function qzThumbAi(force) {
  const P = QZ.project, t = P.settings.thumbnail;
  if (!P.id || !t || QZ.design.ai || !t.enabled || (!force && (t.headline || QZ.design.aiFor === P.id))) return;
  QZ.design.ai = true;
  QZ.design.aiFor = P.id;
  if (QZ.step === "design") drawQuiz();
  try {
    Object.assign(P.settings.thumbnail, await send(`/api/quiz/projects/${P.id}/thumbnail/ai`, { quiz: P.quiz }));
    qzDirty(true);
  } catch (err) { toast(err.message, "bad", "AI thumbnail failed"); }
  QZ.design.ai = false;
  if (QZ.step === "design" && QZ.project === P) drawQuiz();
}

/* ---------- Step 4: Preview */
function qzPreviewHtml() {
  const s = QZ.project.settings;
  const pv = QZ.pv;
  const tl = pv.timeline;
  const dur = tl ? tl.duration : 0;
  const marks = tl ? tl.segments.map(seg => `<i class="qz-mark ${seg.kind}" style="left:${(seg.start / dur) * 100}%;width:${((seg.end - seg.start) / dur) * 100}%" title="${seg.kind === "question" ? `Question ${seg.index + 1}` : seg.kind}"></i>`).join("") : "";
  const video = pv.mode === "video";
  return `
    <div class="qz-preview">
      <div class="seg qz-seg qz-pv-mode" role="group" aria-label="Preview mode">
        <button data-act="qz-pv-mode" data-v="frames" aria-pressed="${!video}">Live frames<small>Instant, no sound</small></button>
        <button data-act="qz-pv-mode" data-v="video" aria-pressed="${video}">Preview video<small>480p render with sound</small></button>
      </div>
      <div class="qz-stage big ar-${s.format.replace(":", "x")}">
        ${video
          ? (pv.stamp ? `<video id="qzPvVideo" controls src="/api/quiz/projects/${QZ.project.id}/video?kind=preview&v=${pv.stamp}#t=1"></video>` : `<div class="qz-stage-empty">Render a quick 480p preview to watch it with voice, music and sound effects.</div>`)
          : `<img id="qzFrame" alt="Quiz preview frame" ${pv.url ? `src="${pv.url}"` : ""}>`}
      </div>
      ${video ? `
        <div class="qz-pv-video-actions">
          <button class="btn ${pv.stamp ? "" : "primary"}" data-act="qz-render" data-preview="1" ${qzJobRunning() ? "disabled" : ""}>${ic("play")}${pv.stamp ? "Re-render preview" : "Render preview video"}</button>
          <div id="qzJob">${qzJob("preview")}</div>
        </div>` : `
        <div class="qz-controls">
          <button class="icon-btn" data-act="qz-pv-restart" title="Restart">${ic("arrowr")}</button>
          <button class="icon-btn" data-act="qz-pv-prev" title="Previous question"><span class="qz-chev left">${ic("caret")}</span></button>
          <button class="icon-btn play" data-act="qz-pv-play" title="${pv.playing ? "Pause" : "Play"}">${ic(pv.playing ? "pause" : "play")}</button>
          <button class="icon-btn" data-act="qz-pv-next" title="Next question"><span class="qz-chev right">${ic("caret")}</span></button>
          <button class="btn sm" data-act="qz-pv-reveal">Jump to answer reveal</button>
          <span class="qz-time" id="qzTime">${qzTimeLabel()}</span>
        </div>
        <div class="qz-scrub"><div class="qz-marks">${marks}</div>
          <input type="range" id="qzScrub" data-qf="pv.t" min="0" max="${dur}" step="${tl ? 1 / tl.fps : 0.05}" value="${pv.t}" aria-label="Timeline">
        </div>
        ${qzStripHtml()}
        <p class="qz-hint">Live frames come from the same renderer as the export. Playback here skips frames to keep up; narration stretches scenes in the final render.</p>
        <p class="qz-hint qz-keys"><kbd>Space</kbd> play · <kbd>←</kbd><kbd>→</kbd> 1 s (<kbd>Shift</kbd> 5 s) · <kbd>,</kbd><kbd>.</kbd> one frame · <kbd>↑</kbd><kbd>↓</kbd> question · <kbd>R</kbd> answer reveal</p>`}
      <div class="qz-pv-foot"><button class="btn primary" data-act="qz-step" data-step="export">Continue to export ${ic("arrowr")}</button></div>
    </div>`;
}

function qzStripHtml() {
  const qs = QZ.project.quiz?.questions || [];
  const segs = (QZ.pv.timeline?.segments || []).filter(s => s.kind === "question");
  if (segs.length < 2) return "";
  const cur = qzSegAt(QZ.pv.t);
  return `<div class="qz-strip" id="qzStrip" role="group" aria-label="Jump to question">${segs.map(s => `
    <button data-act="qz-pv-q" data-v="${s.index}" title="${esc(qs[s.index]?.question || "")}" ${cur === s ? `aria-current="true"` : ""}>${s.index + 1}</button>`).join("")}</div>`;
}

function qzStripSync() {
  const cur = qzSegAt(QZ.pv.t);
  document.querySelectorAll("#qzStrip button").forEach(b => b.toggleAttribute("aria-current", cur?.kind === "question" && +b.dataset.v === cur.index));
}

function qzSegAt(t) {
  const segs = QZ.pv.timeline?.segments || [];
  return segs.find(s => s.start <= t && t < s.end) || segs[segs.length - 1];
}

function qzTimeLabel() {
  const tl = QZ.pv.timeline;
  if (!tl) return "Loading timeline…";
  const t = QZ.pv.t;
  const seg = qzSegAt(t);
  let where = seg?.kind === "intro" ? "Intro" : seg?.kind === "outro" ? "Final screen" : "";
  if (seg?.kind === "question") {
    const ph = Object.entries(seg.phases).find(([, span]) => span && span[0] <= t && t < span[1]);
    where = `Question ${seg.index + 1} of ${tl.segments.filter(s => s.kind === "question").length} · ${ph ? ph[0] : ""}`;
  }
  const f = v => `${Math.floor(v / 60)}:${(v % 60).toFixed(1).padStart(4, "0")}`;
  return `${f(t)} / ${f(tl.duration)} · ${where}`;
}

async function qzEnterPreview() {
  try {
    const r = await send(`/api/quiz/projects/${QZ.project.id}/timeline`, { quiz: QZ.project.quiz, settings: QZ.project.settings });
    const first = !QZ.pv.timeline;
    QZ.pv.timeline = r.timeline;
    QZ.pv.t = Math.min(QZ.pv.t, r.timeline.duration);
    const q1 = r.timeline.segments.find(s => s.kind === "question");
    if (first && !QZ.pv.t && q1) QZ.pv.t = q1.phases?.read?.[0] ?? q1.start + 0.6;
    if (first || !$("#qzScrub") || Number($("#qzScrub").max) !== r.timeline.duration) {
      if (QZ.step === "preview") { const keep = QZ.pv.url; put($(".qz-body"), qzPreviewHtml()); QZ.pv.url = keep; }
    }
    if (QZ.pv.mode === "frames") qzSeek(QZ.pv.t);
  } catch (err) { toast(err.message, "bad", "Preview failed"); }
}

function qzSeek(t) {
  const pv = QZ.pv;
  if (!pv.timeline) return;
  pv.t = Math.max(0, Math.min(pv.timeline.duration, t));
  const scrub = $("#qzScrub");
  if (scrub && Number(scrub.value) !== pv.t) scrub.value = pv.t;
  const lbl = $("#qzTime");
  if (lbl) lbl.textContent = qzTimeLabel();
  qzStripSync();
  qzFetchFrame();
}

async function qzFetchFrame() {
  const pv = QZ.pv;
  if (pv.busy) { pv.pending = pv.t; return; }
  pv.busy = true;
  const t = pv.t;
  try {
    const box = $("#qzFrame")?.parentElement;
    const width = Math.min(1080, Math.round((box?.clientWidth || 540) * (window.devicePixelRatio || 1)));
    const url = await qzFrameBlob({ t, width });
    if (pv.url) URL.revokeObjectURL(pv.url);
    pv.url = url;
    const img = $("#qzFrame");
    if (img) img.src = url;
  } catch (err) { pv.playing = false; toast(err.message, "bad", "Frame failed"); }
  pv.busy = false;
  if (pv.pending != null && !pv.playing) { const next = pv.pending; pv.pending = null; if (next !== t) qzFetchFrame(); }
  else pv.pending = null;
}

function qzPlayTick(now) {
  const pv = QZ.pv;
  if (!pv.playing || QZ.step !== "preview" || pv.mode !== "frames") { pv.playing = false; return; }
  const dt = (now - pv.last) / 1000;
  pv.last = now;
  const next = pv.t + dt;
  if (next >= pv.timeline.duration) { pv.playing = false; qzSeek(pv.timeline.duration); put($(".qz-body"), qzPreviewHtml()); return; }
  pv.t = next;
  const scrub = $("#qzScrub");
  if (scrub) scrub.value = pv.t;
  const lbl = $("#qzTime");
  if (lbl) lbl.textContent = qzTimeLabel();
  qzStripSync();
  if (!pv.busy) qzFetchFrame();
  requestAnimationFrame(qzPlayTick);
}

function qzJumpQuestion(dir) {
  const segs = (QZ.pv.timeline?.segments || []).filter(s => s.kind === "question");
  if (!segs.length) return;
  const cur = qzSegAt(QZ.pv.t);
  let idx = cur?.kind === "question" ? cur.index + dir : (cur?.kind === "outro" ? segs.length - 1 : 0);
  if (cur?.kind === "question" && dir < 0 && QZ.pv.t - cur.start > 1) idx = cur.index;
  idx = Math.max(0, Math.min(segs.length - 1, idx));
  qzSeek(segs[idx].start + 0.6);
}

/* ---------- Step 5: Export */
function qzJobRunning() { return QZ.job && ["queued", "running"].includes(QZ.job.status); }

function qzJob(kind) {
  const j = QZ.job;
  if (!j || (kind === "preview") !== Boolean(j.preview) || j.quiz_id !== QZ.project.id) return "";
  if (j.status === "failed") return `<div class="qz-alert bad">${ic("warn")}<span>${esc(j.error || "Render failed")}</span></div>`;
  if (j.status === "cancelled") return `<div class="qz-alert">${ic("x")}<span>Render cancelled. Your quiz is unchanged.</span></div>`;
  if (j.status === "completed") {
    const warn = (j.result?.warnings || []).map(w => `<li>${esc(w)}</li>`).join("");
    return warn ? `<ul class="qz-notes">${warn}</ul>` : "";
  }
  const eta = j.eta != null && j.frame ? ` · about ${fmt(j.eta)} left` : "";
  const q = j.question ? `Question ${j.question} of ${j.total}` : `${j.total} questions`;
  return `
    <div class="qz-render">
      <div class="qz-render-top"><b>${esc(j.stage || "Working")}</b><span>${Math.round(j.progress || 0)}%</span></div>
      <div class="qz-bar"><i style="width:${Math.max(2, j.progress || 0)}%"></i></div>
      <div class="qz-render-top"><small>${q}${j.frames ? ` · frame ${j.frame.toLocaleString()} of ${j.frames.toLocaleString()}` : ""}${eta}</small>
        <button class="btn sm" data-act="qz-cancel">${ic("x")}Cancel</button></div>
    </div>`;
}


function qzMetaHtml(exp) {
  const metas = [].concat(exp.metadata || []);
  if (!metas.length) return "";
  const copy = (label, text) => `<button class="btn sm ghost" data-act="qz-copy" data-text="${esc(text)}" data-label="${label}">${ic("copy")}Copy ${label.toLowerCase()}</button>`;
  const block = m => `
    <div class="qz-meta">
      <div class="qz-meta-row"><b>${esc(m.title)}</b>${copy("Title", m.title)}</div>
      <pre class="qz-path">${esc(m.description)}</pre>
      <div class="qz-meta-row">${copy("Description", m.description)}${copy("Tags", m.tags.join(", "))}</div>
    </div>`;
  return `<h3>YouTube details</h3><p class="qz-hint">Chapters and these details are also saved as a .txt file next to each video${QZ.project?.settings?.format === "9:16" ? "" : ", with captions as .srt"}.</p>
    ${metas.length === 1 ? block(metas[0]) : metas.map((m, k) => `<details ${k ? "" : "open"}><summary>Part ${k + 1}</summary>${block(m)}</details>`).join("")}`;
}

function qzExportHtml() {
  const P = QZ.project;
  const s = P.settings;
  const tpl = qzTplInfo(s.template);
  const exports = (P.exports || []).map((e, i) => ({ ...e, i })).reverse();
  const latest = exports[0];
  const [w, h] = qzSize(s);
  const dur = QZ.pv.timeline?.duration || latest?.duration;
  const row = (k, v) => `<div><small>${k}</small><b>${esc(v)}</b></div>`;
  const music = (QZ.options.music.find(m => m.id === s.audio.music) || {}).name || "None";
  const nq = P.quiz.questions.length;
  const split = s.format === "9:16" && s.split === "multiple";
  const per = s.series_size || 10, spq = s.shorts_size || 1, nshorts = Math.ceil(nq / spq);
  const series = s.split === "series" && per < nq;
  const nparts = series ? Math.ceil(nq / per) : 0;
  return `
    <div class="qz-export">
      <section class="qz-card">
        <h3>Render settings</h3>
        <div class="qz-summary">
          ${row("Template", tpl?.label || s.template)}${row("Format", `${s.format} · ${w}×${h}`)}${row("Frame rate", `${s.fps} fps`)}
          ${row("Questions", String(nq))}${row("Videos", split ? `${nshorts} Shorts · ${spq} question${spq === 1 ? "" : "s"} each` : series ? `${nparts} · up to ${per} questions each` : "1")}${row("Countdown", `${s.timing.countdown}s`)}
          ${row("Length", dur ? `about ${fmt(dur)}${s.voice.enabled && QZ.pv.timeline ? " + narration" : ""}` : "—")}
          ${row("Voice", s.voice.enabled ? "On" : "Off")}${row("Music", music)}${row("Output", "MP4 · H.264 · AAC")}${row("Thumbnail", s.thumbnail?.enabled ? "JPG" : "Off")}
        </div>
        <div class="qz-export-actions">
          <button class="btn primary" data-act="qz-render" data-preview="0" ${qzJobRunning() ? "disabled" : ""}>${ic("film")}${latest ? "Export again" : split ? `Render ${nshorts} Shorts` : series ? `Render ${nparts} MP4s` : "Render MP4"}</button>
          <button class="btn ghost" data-act="qz-step" data-step="design">Change design</button>
        </div>
        <div id="qzJob">${qzJob("export")}</div>
      </section>
      ${latest ? `
      <section class="qz-card qz-result">
        <h3>Latest export</h3>
        ${latest.files ? "" : `<div class="qz-stage ar-${String(latest.settings?.format || s.format).replace(":", "x")}"><video controls src="/api/quiz/projects/${P.id}/video?kind=export&i=${latest.i}#t=1"></video></div>`}
        <div class="qz-export-actions">
          <a class="btn primary" data-act="qz-dlbundle" href="/api/quiz/projects/${P.id}/bundle?i=${latest.i}" download>${ic("down")}Export video, thumbnail &amp; doc</a>
          <button class="btn" data-act="qz-openfolder" data-i="${latest.i}" title="${esc(latest.path)}">${ic("folder")}Open folder</button>
          <details class="qz-more">
            <summary class="btn">More downloads ${ic("caret")}</summary>
            <div class="qz-more-menu">
              ${latest.files
                ? `<a class="btn ghost" href="/api/quiz/projects/${P.id}/zip?i=${latest.i}" download>${ic("down")}All ${latest.files.length} videos (ZIP)</a>`
                : `<a class="btn ghost" href="/api/quiz/projects/${P.id}/video?kind=export&i=${latest.i}" download>${ic("down")}MP4 video</a>`}
              <a class="btn ghost" href="/api/quiz/projects/${P.id}/doc?i=${latest.i}" download>${ic("down")}YouTube doc (TXT)</a>
              ${latest.thumbnail ? `<a class="btn ghost" href="/api/quiz/projects/${P.id}/thumbnail?i=${latest.i}" download>${ic("down")}Thumbnail</a>` : ""}
              ${typeof latest.captions === "string" ? `<a class="btn ghost" href="/api/quiz/projects/${P.id}/captions?i=${latest.i}" download>${ic("down")}Captions (SRT)</a>` : ""}
            </div>
          </details>
        </div>
        ${qzMetaHtml(latest)}
        ${latest.files ? `<div class="qz-clips">${latest.files.map((f, k) => `
          <figure>
            <div class="qz-stage ar-9x16"><video controls preload="metadata" src="/api/quiz/projects/${P.id}/video?kind=export&i=${latest.i}&f=${k}#t=1"></video></div>
            <figcaption><span>${latest.settings?.split === "series" ? "Part" : (latest.settings?.shorts_size || 1) > 1 ? "Short" : "Question"} ${k + 1}</span>
              <a class="btn sm ghost" href="/api/quiz/projects/${P.id}/video?kind=export&i=${latest.i}&f=${k}" download>${ic("down")}MP4</a></figcaption>
          </figure>`).join("")}</div>` : ""}
        ${latest.thumbnail ? `<div class="qz-stage qz-tstage ar-${String(latest.settings?.format || s.format).replace(":", "x")}"><img src="/api/quiz/projects/${P.id}/thumbnail?i=${latest.i}" alt="Exported thumbnail"></div>` : ""}
      </section>` : ""}
      ${exports.length > 1 ? `
      <section class="qz-card"><h3>Export history</h3>
        <ul class="qz-history">${exports.slice(1).map(e => `
          <li><span>${new Date(e.created_at * 1000).toLocaleString()} · ${e.width}×${e.height} · ${fmt(e.duration)}</span>
            <a class="btn sm ghost" href="/api/quiz/projects/${P.id}/video?kind=export&i=${e.i}${e.files ? "&f=0" : ""}" target="_blank">${ic("play")}Play</a>
            <button class="btn sm ghost" data-act="qz-openfolder" data-i="${e.i}">${ic("folder")}Folder</button></li>`).join("")}</ul>
      </section>` : ""}
    </div>`;
}

function qzSize(s) {
  const [a, b] = s.format.split(":").map(Number);
  const short = Number(s.resolution);
  let w = a <= b ? short : Math.round(short * a / b);
  let h = a <= b ? Math.round(short * b / a) : short;
  return [w - (w % 2), h - (h % 2)];
}

async function qzRender(preview) {
  if (qzJobRunning()) return;
  if (!(await qzSave())) return;
  try {
    const { job_id } = await send(`/api/quiz/projects/${QZ.project.id}/render`, { preview });
    QZ.job = { job_id, quiz_id: QZ.project.id, preview, status: "running", progress: 0, stage: "Starting renderer", total: QZ.project.quiz.questions.length };
    drawQuiz();
    qzPollJob(job_id);
  } catch (err) { toast(err.message, "bad", "Render not started"); }
}

async function qzPollJob(jobId) {
  for (;;) {
    await qzSleep(700);
    let j;
    try { j = await api(`/api/quiz/jobs/${jobId}`); } catch (err) { QZ.job = { ...QZ.job, status: "failed", error: err.message }; break; }
    if (!QZ.job || QZ.job.job_id !== jobId) return;
    QZ.job = j;
    const el = $("#qzJob");
    if (el) put(el, qzJob(j.preview ? "preview" : "export"));
    if (!["queued", "running"].includes(j.status)) break;
  }
  const j = QZ.job;
  if (j.visuals && QZ.project?.id === j.quiz_id) { try { await qzReloadVisuals(); } catch {} }
  if (j.status === "completed") {
    if (j.preview) { QZ.pv.stamp = Date.now(); QZ.pv.mode = "video"; }
    else {
      try { const ex = (await api(`/api/quiz/projects/${j.quiz_id}`)).exports; if (QZ.project?.id === j.quiz_id) QZ.project.exports = ex; } catch {}
      qzLoadList();
      toast("Your quiz video is ready.", "ok", "Export complete");
    }
  }
  if (QZ.project?.id === j.quiz_id && ["preview", "export"].includes(QZ.step)) drawQuiz();
}

/* ---------- Saving, assets, actions */
function qzDirty(designChange = false) {
  QZ.dirty = true;
  const el = $("#qzSaveState");
  if (el) el.textContent = qzSaveLabel();
  clearTimeout(QZ.timers.save);
  if (QZ.project.id) QZ.timers.save = setTimeout(() => qzSave(), 1500);
  if (designChange && QZ.step === "design") { clearTimeout(QZ.timers.frame); QZ.timers.frame = setTimeout(qzRefreshDesignFrame, 350); }
}

async function qzSave() {
  const P = QZ.project;
  clearTimeout(QZ.timers.save);
  QZ.saving = true;
  const el = $("#qzSaveState");
  if (el) el.textContent = qzSaveLabel();
  try {
    const saved = await send("/api/quiz/projects", { id: P.id, title: P.title, raw_input: P.raw_input, quiz: P.quiz, settings: P.settings });
    const firstSave = !P.id;
    P.id = saved.id;
    P.exports = saved.exports;
    if (P.quiz && saved.quiz) { const c = P.quiz.confirmed; P.quiz.stats = saved.quiz.stats; P.quiz.confirmed = c; }
    QZ.dirty = false;
    if (firstSave) { QZ.routeReplace = true; qzSyncUrl(); }
    qzLoadList();
    return true;
  } catch (err) {
    toast(err.message, "bad", "Save failed");
    return false;
  } finally {
    QZ.saving = false;
    const s2 = $("#qzSaveState");
    if (s2) s2.textContent = qzSaveLabel();
  }
}

async function qzUpload(file) {
  const target = QZ.upload;
  QZ.upload = null;
  if (!file || !target) return;
  const fd = new FormData();
  fd.append("file", file);
  try {
    const r = await api(`/api/quiz/projects/${QZ.project.id}/assets`, { method: "POST", body: fd });
    qzApplyAsset(target, r.name);
    await qzSave();
    drawQuiz();
  } catch (err) { toast(err.message, "bad", "Upload failed"); }
}

function qzApplyAsset(target, name) {
  const P = QZ.project;
  const [kind, i, j] = target.split(":");
  if (kind === "q") P.quiz.questions[+i].image = name;
  else if (kind === "o") P.quiz.questions[+i].options[+j].image = name;
  else P.settings[kind] = name;
  if (kind === "q" || kind === "o") P.quiz.confirmed = false;
  QZ.dirty = true;
}

async function qzOpen(id) {
  QZ.inputMode = null;
  if (QZ.dirty && QZ.project?.id && !(await qzSave())) return;
  try {
    const p = await api(`/api/quiz/projects/${id}`);
    p.settings = { ...qzClone(QZ.options.defaults), ...p.settings };
    QZ.project = p; QZ.overflow = []; qzSelClear();
    QZ.dirty = false;
    QZ.parse = null;
    QZ.pv = { ...QZ.pv, t: 0, timeline: null, playing: false, url: "", mode: "frames", stamp: 0 };
    QZ.copyText = "";
    QZ.step = p.quiz?.confirmed ? (p.exports?.length ? "export" : "design") : (p.quiz ? "review" : "input");
    drawQuiz();
  } catch (err) { toast(err.message, "bad"); }
}

async function quizAction(a, d, b, e) {
  const P = QZ.project;
  if (!P) return;
  const qs = P.quiz?.questions;
  switch (a) {
    case "qz-new":
      if (QZ.dirty && P.id) await qzSave();
      QZ.project = qzBlank(); QZ.overflow = []; qzSelClear(); QZ.step = "input"; QZ.parse = null; QZ.dirty = false; QZ.inputMode = null; QZ.picking = false;
      QZ.pv = { ...QZ.pv, t: 0, timeline: null, playing: false, url: "", mode: "frames", stamp: 0 };
      drawQuiz(); $("#qzRaw")?.focus(); return;
    case "qz-open": qzOpen(d.id); return;
    case "qz-clear-all": {
      if (!(await ask("Delete all saved quizzes?", `This permanently deletes ${QZ.list.length} saved quiz${QZ.list.length === 1 ? "" : "zes"} and clears the editor. Exported MP4 files stay on disk.`, "Delete all", true))) return;
      const res = await Promise.allSettled(QZ.list.map(p => api(`/api/quiz/projects/${p.id}`, { method: "DELETE" })));
      const failed = res.filter(r => r.status === "rejected").length;
      QZ.project = qzBlank(); QZ.overflow = []; qzSelClear(); QZ.step = "input"; QZ.parse = null; QZ.dirty = false; QZ.cfgOpen = false;
      QZ.pv = { ...QZ.pv, t: 0, timeline: null, playing: false, url: "", mode: "frames", stamp: 0 };
      await qzLoadList(); drawQuiz();
      toast(failed ? `${failed} quiz${failed === 1 ? "" : "zes"} could not be deleted.` : "All quizzes deleted.", failed ? "bad" : "ok"); return;
    }
    case "qz-delete":
      if (!(await ask(`Delete "${P.title}"?`, "Exported MP4 files stay on disk.", "Delete", true))) return;
      try { await api(`/api/quiz/projects/${P.id}`, { method: "DELETE" }); } catch (err) { toast(err.message, "bad"); return; }
      QZ.project = qzBlank(); QZ.overflow = []; qzSelClear(); QZ.step = "input"; QZ.dirty = false; qzLoadList(); drawQuiz(); toast("Quiz deleted.", "ok"); return;
    case "qz-save": if (await qzSave()) toast("Quiz saved.", "ok"); return;
    case "qz-duplicate": {
      if (QZ.dirty && !(await qzSave())) return;
      try { const copy = await api(`/api/quiz/projects/${P.id}/duplicate`, { method: "POST" }); await qzLoadList(); await qzOpen(copy.id); toast(`Opened "${copy.title}".`, "ok"); }
      catch (err) { toast(err.message, "bad", "Duplicate failed"); }
      return;
    }
    case "qz-step":
      if (!qzStepAllowed(d.step)) return;
      if (QZ.dirty) await qzSave();
      QZ.pv.playing = false; QZ.step = d.step; QZ.cfgOpen = false; drawQuiz(); $("#main").scrollTo(0, 0); return;
    case "qz-sample": if (P.raw_input && !(await ask("Load example?", "Replace the text with the example quiz?", "Replace"))) return; P.raw_input = QZ_SAMPLE; qzDirty(); drawQuiz(); return;
    case "qz-clear": if (!(await ask("Clear text?", "Clear the pasted text? Parsed questions are kept.", "Clear", true))) return; P.raw_input = ""; QZ.cleaned = null; qzDirty(); drawQuiz(); return;
    case "qz-clean": qzClean(); return;
    case "qz-voice-play": qzVoicePlay(d.v); return;
    case "qz-voice-pick": qzVoicePick(d.v, false); return;
    case "qz-voice-step": qzVoiceStep(+d.v); return;
    case "qz-voice-toggle":
      QZ.voiceOpen = !QZ.voiceOpen; qzVoiceRedraw();
      $("#qzVoiceList .qz-vrow.on")?.scrollIntoView({ block: "nearest" }); return;
    case "qz-clean-undo": if (QZ.cleaned) { P.raw_input = QZ.cleaned.before; QZ.cleaned = null; qzDirty(); drawQuiz(); } return;
    case "qz-tgroup": QZ.tplGroup = d.v; drawQuiz(); return;
    case "qz-fav": {
      const favs = qzFavs(), on = !favs.includes(d.v);
      localStorage.setItem("qzFavTemplates", JSON.stringify(on ? [...favs, d.v] : favs.filter(v => v !== d.v)));
      if (!on && QZ.tplGroup === "fav" && favs.length === 1) QZ.tplGroup = "all";
      drawQuiz(); return;
    }
    case "qz-dphase": QZ.design.playing = false; QZ.design.phase = d.v; drawQuiz(); qzRefreshDesignFrame(); return;
    case "qz-dplay": qzDesignPlay(); return;
    case "qz-dq": QZ.design.playing = false; QZ.design.qi = qzQi() + +d.v; drawQuiz(); qzRefreshDesignFrame(); return;
    case "qz-stickplay": qzStickPlay(d.v); return;
    case "qz-hostmode": QZ.project.settings.stickman.explain = d.v; qzFollow("settings.stickman.explain"); qzDirty(true); drawQuiz(); return;
    case "qz-stickchar": QZ.project.settings.stickman.character = d.v; QZ.stickPlay = d.v; qzFollow("settings.stickman.character"); qzDirty(true); drawQuiz(); return;
    case "qz-ctab": QZ.tplTab = d.v; drawQuiz(); return;
    case "qz-dlg-cancel": $("#formdlg").close(); return;
    case "qz-creator-new": {
      const name = await qzAskName();
      if (!name) return;
      try { const c = await send("/api/quiz/creators", { name }); await qzLoadCreators(); QZ.tplTab = c.id; drawQuiz(); toast(`Creator "${c.name}" added.`, "ok"); }
      catch (err) { toast(err.message, "bad"); }
      return;
    }
    case "qz-cgen": qzCreatorGen(QZ.tplTab); return;
    case "qz-chat-send": qzChatSend(); return;
    case "qz-ctpl-save": qzEditSave(true); return;
    case "qz-cart": qzCreatorArt(d.v === "prompt"); return;
    case "qz-cart-del": { const E = QZ.cedit; if (!E?.spec) return; E.spec.art = { ...E.spec.art, background: "" }; E.dirty = true; qzCreatorRun(E, () => {}); return; }
    case "qz-edit-save": qzEditSave(); return;
    case "qz-tpl-undo": qzTplUndo(d.v); return;
    case "qz-chat-tip": { const i = $("#qzChatIn"); if (i) { i.value = d.v; i.focus(); } return; }
    case "qz-tpl-undo-all": qzTplUndo(""); return;
    case "qz-pvm": case "qz-pvv": { const E = QZ.cedit; if (!E?.spec) return; E.pv[a === "qz-pvm" ? "moment" : "view"] = d.v; E.view = "still"; qzCreatorRun(E, () => {}); return; }
    case "qz-csample": qzCreatorSample(); return;
    case "qz-cview": if (QZ.cedit) { QZ.cedit.view = d.v; drawQuiz(); } return;
    case "qz-cedit-close": qzEditCancel(); return;
    case "qz-ctpl-pick": qzUseTemplate(d.v); return;
    case "qz-ctpl-edit": qzCreatorEdit(d.v); return;
    case "qz-ctpl-del": qzCreatorDelete("one", d); return;
    case "qz-btpl-edit": qzBuiltinEdit(d.v); return;
    case "qz-btpl-reset": qzBuiltinReset(d.v); return;
    case "qz-esec": if (QZ.cedit) { QZ.cedit.sec = d.v; drawQuiz(); $("#qzEditDlg .qz-tmain")?.scrollTo(0, 0); } return;
    case "qz-cdel-all": qzCreatorDelete("all", d); return;
    case "qz-cdel": qzCreatorDelete("creator", d); return;
    case "qz-tpl-toggle": QZ.tplOpen = !QZ.tplOpen; drawQuiz(); return;
    case "qz-parse": qzParse(); return;
    case "qz-batch-start": qzBatchStart(); return;
    case "qz-batch-cancel": qzBatchCancel(); return;
    case "qz-oddone": qzOddOne(); return;
    case "qz-wordguess": qzWordGuess(); return;
    case "qz-math": qzMathQuiz(); return;
    case "qz-math-sample": {
      const box = $("#qzMathText");
      if (box.value.trim() && !(await ask("Load example?", "Replace your sums with the example list?", "Replace"))) return;
      box.value = "5 + 7\n9 - 4\n6 x 7\n56 / 8\n38 + 47\n12 x 12\n25% of 80\n3 + 4 x 5\n15²\n(8 + 2) x 7 - 15\nsqrt 144 + 9\n3x + 5 = 20, x = ? | 5";
      box.focus();
      return;
    }
    case "qz-word-sample": {
      const box = $("#qzWords");
      if (box.value.trim() && !(await ask("Load example?", "Replace your word list with the example words?", "Replace"))) return;
      box.value = "APPLE | fruit\nELEPHANT | animal\nGUITAR | instrument\nPIZZA | food\nJAPAN | country\nBUTTERFLY | insect\nTEACHER | job\nFOOTBALL | sport\nRAINBOW | thing in the sky\nCHOCOLATE | sweet treat";
      box.focus();
      return;
    }
    case "qz-generate": qzGenerate(); return;
    case "qz-replace-used": qzReplaceUsed(d.qi === undefined ? null : [+d.qi]); return;
    case "qz-copy-used":
      d.text = qzQuizText(QZ.project.quiz.questions.filter(q => q.usedBefore));
      d.label = "Used questions";
    case "qz-copy":
      try { await navigator.clipboard.writeText(d.text); }
      catch {
        const ta = Object.assign(document.createElement("textarea"), { value: d.text });
        document.body.append(ta); ta.select();
        const ok = document.execCommand("copy");
        ta.remove();
        if (!ok) { toast("Could not copy. Select the text and copy it yourself.", "warn"); return; }
      }
      toast(`${d.label} copied.`, "ok");
      return;
    case "qz-factcheck": qzFactCheck(); return;
    case "qz-filter": QZ.filter = d.v; drawQuiz(); return;
    case "qz-sel": {
      const i = +d.qi, sel = qzPicked(), on = b.checked;
      const shown = qzShownIdx();
      const range = e.shiftKey && QZ.selLast != null && shown.includes(QZ.selLast)
        ? shown.slice(Math.min(shown.indexOf(QZ.selLast), shown.indexOf(i)), Math.max(shown.indexOf(QZ.selLast), shown.indexOf(i)) + 1) : [i];
      range.forEach(k => on ? sel.add(k) : sel.delete(k));
      QZ.selLast = i;
      qzSelRedraw(); return;
    }
    case "qz-sel-all": {
      const shown = qzShownIdx(), sel = qzPicked();
      shown.forEach(k => b.checked ? sel.add(k) : sel.delete(k));
      qzSelRedraw(); return;
    }
    case "qz-sel-none": qzSelClear(); qzSelRedraw(); return;
    case "qz-sel-ai": qzReplaceUsed([...qzPicked()].filter(i => i < qs.length).sort((x, y) => x - y), true); return;
    case "qz-sel-del": {
      const idx = [...qzPicked()].filter(i => i < qs.length).sort((x, y) => y - x);
      if (!idx.length || !(await ask(`Delete ${idx.length} question${idx.length === 1 ? "" : "s"}?`, "They will be removed from the quiz. Ctrl+Z undoes it.", "Delete", true))) return;
      idx.forEach(i => qs.splice(i, 1));
      qzSelClear(); QZ.openQ = null; qzEdited(); qzRevalidate();
      toast(`Deleted ${idx.length} question${idx.length === 1 ? "" : "s"}.`, "ok"); return;
    }
    case "qz-add-ai": qzAddMore(+d.n); return;
    case "qz-fix-ai": qzFixAi(); return;
    case "qz-view":
      QZ.compact = d.v === "list";
      try { localStorage.setItem("qzCompact", QZ.compact ? "1" : "0"); } catch {}
      drawQuiz(); return;
    case "qz-qopen": {
      const i = +d.qi;
      QZ.openQ = i < 0 ? null : i;
      put($("#qzList"), qzListHtml());
      const card = $(`[data-qcard="${i < 0 ? b.closest("[data-qcard]")?.dataset.qcard : i}"]`);
      card?.scrollIntoView({ block: "nearest" });
      if (i >= 0) card?.querySelector("textarea")?.focus({ preventScroll: true });
      return;
    }
    case "qz-next-issue": {
      const idx = qs.map((q, i) => qzIsIssue(q) ? i : -1).filter(i => i >= 0);
      if (!idx.length) return;
      const i = idx.find(k => k > (QZ.issueAt ?? -1)) ?? idx[0];
      QZ.issueAt = i;
      QZ.qsearch = ""; QZ.filter = "all"; QZ.openQ = i;
      drawQuiz();
      $(`[data-qcard="${i}"]`)?.scrollIntoView({ block: "center" });
      return;
    }
    case "qz-mode": QZ.inputMode = d.v; QZ.picking = false; QZ.step = "input"; drawQuiz(); $("#main")?.scrollTo(0, 0); return;
    case "qz-pick": QZ.picking = true; QZ.step = "input"; drawQuiz(); return;
    case "qz-wordlist": qzWordList(false, b); return;
    case "qz-wordlist-ai": qzWordList(true, b); return;
    case "qz-wl-sample": {
      const box = $("#qzWlWords");
      if (box.value.trim() && !(await ask("Load example?", "Replace your word list with the example words?", "Replace"))) return;
      box.value = "ANGLE\nDIVIDE\nPERCENT\nTRIANGLE\nFRACTION\nDECIMAL\nRADIUS\nVOLUME\nPRIME\nGRAPH"; return;
    }
    case "qz-cfg": QZ.cfgOpen = !QZ.cfgOpen; QZ.dflt = null; drawQuiz(); $("#main").scrollTo(0, 0); return;
    case "qz-dflt-take": {
      const keep = QZ.dflt || QZ.options.defaults;
      QZ.dflt = { ...qzClone(P.settings), channel_name: P.settings.channel_name || keep.channel_name };
      await qzDfltSave(true);
      QZ.dflt = qzClone(QZ.options.defaults);
      if (QZ.cfgOpen) drawQuiz();
      toast("New quizzes will start with this quiz's design.", "ok", "Defaults saved"); return;
    }
    case "qz-dflt-reset": {
      if (!(await ask("Reset defaults?", "New quizzes will start with the built-in settings again. Quizzes you already made don't change.", "Reset"))) return;
      try {
        const r = await api("/api/quiz/defaults", { method: "DELETE" });
        QZ.options.defaults = r.defaults; QZ.options.custom_defaults = false; QZ.dflt = qzClone(r.defaults); drawQuiz();
        toast("Back to the built-in defaults.", "ok", "Defaults");
      } catch (err) { toast(err.message, "bad", "Defaults"); }
      return;
    }
    case "qz-lib":
      QZ.libOpen = !qzLibOpen();
      try { localStorage.setItem("qzLib", QZ.libOpen ? "1" : "0"); } catch {}
      drawQuiz(); return;
    case "qz-dtab": { const was = QZ.designTab === "thumb"; QZ.designTab = d.v; drawQuiz(); if (was !== (d.v === "thumb")) qzRefreshDesignFrame(); return; }
    case "qz-expl-custom": {
      const ex = QZ.explain || {};
      P.settings.explanation_style = { ...(ex.saved?.style || ex.default || {}) };
      qzFollow("settings.explanation_style.title"); qzDirty(true); drawQuiz(); return;
    }
    case "qz-expl-save": qzExplainSave(); return;
    case "qz-expl-reset": qzExplainReset(); return;
    case "qz-qadd":
      if (!P.quiz) P.quiz = { title: P.title, questions: [], stats: {} };
      P.quiz.questions.push(d.kind === "tf" ? { ...qzNewQuestion(), options: [{ id: "A", text: "True" }, { id: "B", text: "False" }] }
        : d.kind === "open" ? { ...qzNewQuestion(), type: "open", answer: "", options: [] } : qzNewQuestion()); QZ.filter = "all"; QZ.qsearch = ""; QZ.openQ = P.quiz.questions.length - 1; qzEdited(); await qzRevalidate();
      $(`[data-qcard="${P.quiz.questions.length - 1}"] textarea`)?.focus(); return;
    case "qz-undo": qzUndo(false); return;
    case "qz-redo": qzUndo(true); return;
    case "qz-qdel":
      if (!(await ask(`Delete question ${+d.qi + 1}?`, "This question will be removed from the quiz.", "Delete", true))) return;
      qs.splice(+d.qi, 1); qzSelClear(); qzEdited(); qzRevalidate(); return;
    case "qz-qshuffle": qzShuffle(qs[+d.qi]); qzEdited(); qzRevalidate(); return;
    case "qz-shuffle-all": qs.forEach(qzShuffle); qzEdited(); qzRevalidate(); toast("Options shuffled. Correct answers moved with them.", "ok"); return;
    case "qz-qdup": qs.splice(+d.qi + 1, 0, qzClone(qs[+d.qi])); qzSelClear(); qzEdited(); qzRevalidate(); return;
    case "qz-qmove": {
      const i = +d.qi, j = i + Number(d.dir);
      if (j < 0 || j >= qs.length) return;
      [qs[i], qs[j]] = [qs[j], qs[i]]; qzSelClear(); qzEdited(); qzRevalidate(); return;
    }
    case "qz-optadd": { const q = qs[+d.qi]; if (q.options.length >= 6) return; q.options.push({ id: qzLetters[q.options.length], text: "" }); qzEdited(); qzRevalidate(); return; }
    case "qz-optdel": { const q = qs[+d.qi]; if (q.options.length <= 2) return; q.options.splice(+d.qo, 1); qzRelabel(q); qzEdited(); qzRevalidate(); return; }
    case "qz-upload":
      if (!P.id && !(await qzSave())) return;
      QZ.upload = d.target; $("#qzAsset").value = ""; $("#qzAsset").click(); return;
    case "qz-unset": qzApplyAsset(d.target, ""); await qzSave(); if (d.target.includes(":")) qzRevalidate(); else drawQuiz(); return;
    case "qz-confirm": qzConfirm(); return;
    case "qz-copy-example": try { QZ.copyText = (await api("/api/quiz/copy/example")).text; const ta = $("#qzCopyText"); if (ta) ta.value = QZ.copyText; } catch (err) { toast(err.message, "bad"); } return;
    case "qz-copy-clear": { QZ.copyText = ""; const ta = $("#qzCopyText"); if (ta) { ta.value = ""; ta.focus(); } return; }
    case "qz-set":
      qzSetPath(P, d.k, d.k === "settings.shorts_size" ? Number(d.v) : d.v);
      if (d.k === "settings.format" && d.v !== "9:16" && P.settings.split === "multiple") P.settings.split = "single";
      if (d.k === "settings.split" && d.v === "multiple") (P.settings.timing ||= {}).countdown = 6;
      if (["settings.split", "settings.format", "settings.shorts_size"].includes(d.k)) qzSplitCopy(P.settings);
      if (d.k === "settings.template") qzExplainLoad(d.v, true);
      qzDirty(true); drawQuiz(); return;
    case "qz-pv-mode": QZ.pv.playing = false; QZ.pv.mode = d.v; drawQuiz(); return;
    case "qz-pv-play":
      if (!QZ.pv.timeline) return;
      QZ.pv.playing = !QZ.pv.playing;
      if (QZ.pv.playing) { if (QZ.pv.t >= QZ.pv.timeline.duration - 0.05) QZ.pv.t = 0; QZ.pv.last = performance.now(); requestAnimationFrame(qzPlayTick); }
      b.innerHTML = ic(QZ.pv.playing ? "pause" : "play"); b.title = QZ.pv.playing ? "Pause" : "Play"; return;
    case "qz-pv-restart": qzSeek(0); return;
    case "qz-pv-prev": qzJumpQuestion(-1); return;
    case "qz-pv-q": {
      const seg = (QZ.pv.timeline?.segments || []).find(s => s.kind === "question" && s.index === +d.v);
      if (seg) qzSeek(seg.start + 0.6);
      return;
    }
    case "qz-pv-next": qzJumpQuestion(1); return;
    case "qz-pv-reveal": {
      const seg = qzSegAt(QZ.pv.t);
      const target = seg?.kind === "question" ? seg : (QZ.pv.timeline?.segments || []).find(s => s.kind === "question");
      if (target) qzSeek(target.phases.reveal[0] + 0.5);
      return;
    }
    case "qz-render": qzRender(d.preview === "1"); return;
    case "qz-thumb-ai": qzThumbAi(true); return;
    case "qz-hook-ai": qzHookAi(); return;
    case "qz-thumb-all": qzThumbAll(); return;
    case "qz-tvars": qzThumbVariations(); return;
    case "qz-tvar": {
      const v = QZ.tvars?.list[+d.i];
      if (!v) return;
      Object.assign(P.settings.thumbnail, { style: v.style, layout: v.layout, font: v.font, headline_color: "", accent_color: "", subline_color: "", badge_color: "" });
      qzDirty(true); drawQuiz(); toast(`Applied ${qzTvarLabel(v)}.`, "ok"); return;
    }
    case "qz-visuals": qzRunVisuals(false); return;
    case "qz-visuals-redo": qzRunVisuals(true); return;
    case "qz-bgprompt": qzBgPrompt(); return;
    case "qz-bgpaint": qzRunVisuals(false, "background"); return;
    case "qz-cancel":
      if (!QZ.job) return;
      try { await send(`/api/quiz/jobs/${QZ.job.job_id}/cancel`, {}); } catch (err) { toast(err.message, "bad"); }
      return;
    case "qz-dlbundle":
      toast("Preparing one ZIP with the video, thumbnail, captions and doc. It starts downloading in a moment.", "ok");
      return;
    case "qz-openfolder":
      try { await send(`/api/quiz/projects/${P.id}/open-folder?i=${d.i}`, {}); } catch (err) { toast(err.message, "bad"); }
      return;
  }
}

document.addEventListener("click", e => {
  document.querySelectorAll("#quizview details.qz-more[open]").forEach(m => { if (!m.contains(e.target) || e.target.closest(".qz-more-menu")) m.open = false; });
});

document.addEventListener("input", e => {
  const el = e.target;
  if (!el.closest?.("#quizview, #qzEditDlg") || !QZ.project) return;
  if (el.dataset.count) { const c = document.getElementById(el.dataset.count); if (c) c.textContent = `${el.value.length} / ${el.maxLength}`; }
  const P = QZ.project;
  if (el.id === "qzTplSearch") {
    QZ.tplQuery = el.value;
    const q = el.value.trim().toLowerCase();
    document.querySelectorAll("[data-tplq]").forEach(w => { w.hidden = !!q && !w.dataset.tplq.includes(q); });
    return;
  }
  if (el.id === "qzCopyText") { QZ.copyText = el.value; return; }
  if (el.id === "qzScrub") {
    Object.assign(QZ.design, { playing: false, phase: "scrub", scrub: +el.value / 1000 });
    document.querySelectorAll('[data-act="qz-dphase"]').forEach(b => b.setAttribute("aria-pressed", "false"));
    qzRefreshDesignFrame();
    return;
  }
  if (el.id === "qzQSearch") { QZ.qsearch = el.value; qzSelRedraw(); return; }
  if (el.id === "qzSelDiff") {
    const qs = P.quiz?.questions || [], idx = [...qzPicked()].filter(i => i < qs.length);
    idx.forEach(i => { qs[i].difficulty = el.value === "none" ? "" : el.value; });
    qzEdited(); qzRevalidate();
    toast(`Set ${idx.length} question${idx.length === 1 ? "" : "s"} to ${el.value === "none" ? "no difficulty" : el.value}.`, "ok"); return;
  }
  if (el.id === "qzSort") { QZ.sort = el.value; put($("#qzSide"), qzSideHtml()); $("#qzSort")?.focus(); return; }
  if (el.id === "qzSearch") {
    QZ.search = el.value;
    const side = $("#qzSide"), pos = el.selectionStart;
    put(side, qzSideHtml());
    const ns = $("#qzSearch"); ns.focus(); ns.setSelectionRange(pos, pos);
    return;
  }
  if (el.dataset.qf) {
    const path = el.dataset.qf;
    const numeric = el.type === "range" || el.type === "number" || el.dataset.num;
    const v = el.type === "checkbox" ? el.checked : numeric ? Number(el.value) : el.value;
    if (path === "pv.t") { QZ.pv.playing = false; qzSeek(v); return; }
    if (numeric && !Number.isFinite(v)) return;
    if (path.startsWith("dflt.")) {
      qzSetPath(QZ, path, v);
      if (el.nextElementSibling?.tagName === "OUTPUT") el.nextElementSibling.textContent = qzUnit(v, el.dataset.unit);
      qzDfltSave();
      return;
    }
    qzSetPath(P, path, v);
    if (QZ.step === "design") qzFollow(path);
    if (el.nextElementSibling?.tagName === "OUTPUT") el.nextElementSibling.textContent = qzUnit(v, el.dataset.unit);
    if (path === "raw_input") { const c = $("#qzCount"); if (c) c.textContent = `${v.length.toLocaleString()} characters · ${v ? v.split("\n").length : 0} lines`; }
    qzDirty(path.startsWith("settings"));
    if (el.type === "checkbox" || el.tagName === "SELECT") {
      if (["settings.voice.enabled", "settings.audio.music", "settings.audio.sfx", "settings.thumbnail.enabled", "settings.thumbnail.style", "settings.hook", "settings.split_intro", "settings.split_outro", "settings.ai_visuals.background", "settings.stickman.enabled", "settings.stickman.think", "settings.stickman.explain_side", "settings.stickman.explain_bubble", "settings.show_explanation", "settings.voice.enabled", "settings.list_reveal"].includes(path)) drawQuiz();
    }
    return;
  }
  if (el.dataset.qk && el.dataset.qi != null && P.quiz) {
    const q = P.quiz.questions[+el.dataset.qi];
    if (!q) return;
    const k = el.dataset.qk;
    if (k === "opt") q.options[+el.dataset.qo].text = el.value;
    else if (k === "correct") q.correctAnswer = el.value;
    else q[k] = el.value;
    qzEdited();
  }
});

document.addEventListener("change", e => {
  const el = e.target;
  if (!el.closest?.("#quizview, #qzEditDlg") || !QZ.project) return;
  if (el.id === "qzAsset") { qzUpload(el.files?.[0]); return; }
  if (el.dataset.tsf && QZ.cedit?.spec && !QZ.cedit.busy) { qzTplField(el); return; }
  if (el.dataset.pvCmp && QZ.cedit?.spec) { QZ.cedit.pv.cmp = el.value; if (QZ.cedit.pv.view === "after") QZ.cedit.pv.view = "side"; qzCreatorRun(QZ.cedit, () => {}); return; }
  if (el.id === "qzArtStrength" && QZ.cedit?.spec) { const E = QZ.cedit; E.spec.art = { ...E.spec.art, strength: Number(el.value) }; E.dirty = true; qzCreatorRun(E, () => {}); return; }
  if (el.dataset.qk && el.dataset.qi != null) qzRevalidate();
});

let QZ_DRAG = null;
document.addEventListener("dragstart", e => {
  const grip = e.target.closest?.("[data-qgrip]");
  if (!grip) return;
  QZ_DRAG = +grip.dataset.qgrip;
  e.dataTransfer.effectAllowed = "move";
  e.dataTransfer.setData("text/plain", String(QZ_DRAG));
  grip.closest(".qz-q")?.classList.add("dragging");
});
document.addEventListener("dragover", e => {
  const card = QZ_DRAG != null && e.target.closest?.("[data-qcard]");
  if (!card) return;
  e.preventDefault();
  $$(".qz-q.drop").forEach(c => c !== card && c.classList.remove("drop"));
  card.classList.add("drop");
});
document.addEventListener("dragend", () => { QZ_DRAG = null; $$(".qz-q.drop, .qz-q.dragging").forEach(c => c.classList.remove("drop", "dragging")); });
document.addEventListener("drop", e => {
  const card = QZ_DRAG != null && e.target.closest?.("[data-qcard]");
  if (!card) return;
  e.preventDefault();
  const from = QZ_DRAG, to = +card.dataset.qcard;
  QZ_DRAG = null;
  if (from === to) { drawQuiz(); return; }
  const qs = QZ.project.quiz.questions;
  const [moved] = qs.splice(from, 1);
  qs.splice(to, 0, moved);
  qzSelClear();
  qzEdited();
  qzRevalidate();
});

document.addEventListener("click", e => {
  if (QZ.voiceOpen && !e.target.closest?.("#qzVoiceField")) { QZ.voiceOpen = false; qzVoiceRedraw(); }
});
document.addEventListener("keydown", e => {
  if (e.key === "Enter" && e.target.id === "qzChatIn") { e.preventDefault(); qzChatSend(); return; }
  if (e.key === "Escape" && QZ.voiceOpen) { QZ.voiceOpen = false; qzVoiceRedraw(); $('[data-act="qz-voice-toggle"]')?.focus(); }
  if (e.defaultPrevented || e.altKey || e.target.closest?.("input, textarea, select, [contenteditable], dialog") || !QZ.project || !$("#quizview")?.offsetParent) return;
  const mod = e.ctrlKey || e.metaKey, key = e.key.length === 1 ? e.key.toLowerCase() : e.key;
  if (QZ.step === "review" && mod && (key === "z" || key === "y")) { e.preventDefault(); qzUndo(key === "y" || e.shiftKey); return; }
  if (QZ.step !== "preview" || QZ.pv.mode !== "frames" || !QZ.pv.timeline || mod) return;
  const click = { " ": "qz-pv-play", k: "qz-pv-play", r: "qz-pv-reveal", Home: "qz-pv-restart", ArrowUp: "qz-pv-prev", ArrowDown: "qz-pv-next" }[key];
  const step = { ArrowLeft: -1, ArrowRight: 1, ",": -1 / QZ.pv.timeline.fps, ".": 1 / QZ.pv.timeline.fps }[key];
  if (!click && step == null) return;
  e.preventDefault();
  if (click) $(`[data-act="${click}"]`)?.click();
  else { QZ.pv.playing = false; qzSeek(QZ.pv.t + step * (e.shiftKey && Math.abs(step) === 1 ? 5 : 1)); }
});
