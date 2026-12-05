import { api } from "/js/api.js";
import { $, add, set, el, clear, nav, note } from "/js/ui.js";

nav("library");
const app = $("#app");
const status = el("div"), tasksBox = el("div"), docsBox = el("div"), previewBox = el("div"), msg = el("div", { "aria-live": "polite" });
const strategy = el("select", { id: "st" }, ["sentence", "paragraph", "fixed"].map((s) => el("option", { value: s }, s)));
const maxChars = el("input", { type: "number", id: "mc", value: "240", min: "40", max: "4000" });
const chunkerCfg = () => ({ strategy: strategy.value, max_chars: +maxChars.value });
const say = (kind, text) => msg.replaceChildren(note(kind, text));

async function refresh() {
  try {
    const [h, { documents }, { items }] = await Promise.all([api.health(), api.documents(), api.contentItems()]);
    renderStatus(h); renderTasks(items); renderDocs(documents);
  } catch (e) { say("care", e.message); }
}

function renderStatus(h) {
  const b = h.active_build;
  add(clear(status),
    el("h2", {}, "Search index"),
    b ? el("p", {}, `Build ${b.build_id}: ${b.n_docs} lessons, ${b.n_chunks} passages · ${b.embedder_name} · ${b.index_backend} · chunking ${b.chunker_cfg.strategy}/${b.chunker_cfg.max_chars}`)
      : note("care", "There is no index yet. Approve some lessons and build one."),
    !h.embedder.semantic && note("info", "Using the offline fallback embedder (word-level matching only). Install sentence-transformers for semantic search, then rebuild the index."),
    el("p", { class: "muted small" }, `Online AI model: ${h.llm_enabled ? "on" : "off"} · safety policy v${h.safety_policy_version}`),
    el("button", { onclick: rebuild }, "Rebuild index"));
}

const TYPE = { grammar_task: "Grammar", vocabulary_exploration_task: "Words", reading_comprehension_task: "Reading", role_play_scenario: "Role-play" };
function renderTasks(items) {
  const file = el("input", { type: "file", id: "cf", accept: ".json,application/json" });
  const report = el("div", { "aria-live": "polite" });
  const importer = el("button", { class: "quiet", onclick: async () => {
    const f = file.files[0]; if (!f) { say("info", "Choose a JSON file first."); return; }
    try {
      const r = await api.importContent(JSON.parse(await f.text()));
      set(report, note(r.rejected.length ? "care" : "good", `Added ${r.added.length}, updated ${r.updated.length}, unchanged ${r.unchanged.length}, rejected ${r.rejected.length}. New or changed tasks stay hidden until approved.`),
        ...r.rejected.map((x) => el("div", { class: "note care" }, el("b", {}, x.item_id || "(no id)"), el("ul", {}, x.errors.map((e) => el("li", {}, e))))));
      refresh();
    } catch (e) { set(report, note("care", e.message)); }
  } }, "Import tasks");
  set(tasksBox, el("h2", {}, "Learning tasks"), el("div", { class: "card", style: "overflow-x:auto" }, el("table", {},
    el("thead", {}, el("tr", {}, ["Task", "Type", "Level", "Version", "Review status", "Marks", "Approved for learners"].map((t) => el("th", {}, t)))),
    el("tbody", {}, items.map((i) => el("tr", {},
      el("td", {}, i.title, i.errors.length ? el("div", { class: "small", style: "color:var(--try)" }, `${i.errors.length} problem(s)`) : null),
      el("td", {}, TYPE[i.item_type] || i.item_type), el("td", {}, i.grade_level), el("td", {}, i.content_version || "–"), el("td", {}, i.review_status || "–"), el("td", {}, String(i.total_marks)),
      el("td", {}, el("label", { class: "small" }, el("input", { type: "checkbox", checked: i.approved, onchange: async (e) => {
        try { await api.setContentApproved(i.item_id, e.target.checked); say("info", "Saved."); }
        catch (err) { e.target.checked = !e.target.checked; say("care", err.message); } } }), " approved")))))),
    el("div", { class: "card" }, el("h3", {}, "Import tasks"), el("p", { class: "muted small" }, "Upload a JSON file (one item, or a collection with an “items” list). Each item is checked against the task rules: Key Stage 1 only, all five task features, valid answers."),
      el("div", { class: "row" }, file, importer), report)));
}

function renderDocs(docs) {
  clear(docsBox).append(el("h2", {}, "Lessons"), el("div", { class: "card", style: "overflow-x:auto" }, el("table", {},
    el("thead", {}, el("tr", {}, ["Title", "Level", "Type", "Topic", "Approved for learners", ""].map((t) => el("th", {}, t)))),
    el("tbody", {}, docs.map((d) => el("tr", {},
      el("td", {}, d.title), el("td", {}, d.grade_level), el("td", {}, d.content_type), el("td", {}, d.topic || "–"),
      el("td", {}, el("label", { class: "small" }, el("input", { type: "checkbox", checked: d.approved, onchange: async (e) => {
        try { await api.setApproved(d.doc_id, e.target.checked); say("info", "Saved. Rebuild the index to apply the change."); }
        catch (err) { e.target.checked = !e.target.checked; say("care", err.message); } } }), " approved")),
      el("td", {}, el("button", { class: "quiet", onclick: () => preview(d.doc_id) }, "Preview chunks"))))))));
}

async function preview(docId) {
  try {
    const r = await api.preview({ doc_id: docId, chunker: chunkerCfg() });
    clear(previewBox).append(el("h3", {}, `${r.n_chunks} chunks for “${docId}” (${r.char_count} characters)`),
      r.chunks.map((c) => el("div", { class: "chunk" }, el("div", { class: "muted small" }, `#${c.ordinal} · characters ${c.start_char}–${c.end_char}`), c.text)));
    previewBox.scrollIntoView({ behavior: "smooth" });
  } catch (e) { say("care", e.message); }
}

async function rebuild() {
  say("info", "Building the index…");
  try { const b = await api.build({ chunker: chunkerCfg() }); say("good", `Index ${b.build_id} is ready: ${b.n_chunks} passages from ${b.n_docs} lessons.`); refresh(); }
  catch (e) { say("care", e.message); }
}

const title = el("input", { type: "text", id: "t", maxlength: "120" }), text = el("textarea", { id: "tx" });
const gradeSel = el("select", { id: "gr" }, ["P1", "P2", "P3", "P4", "P5", "P6"].map((g) => el("option", { value: g, selected: g === "P3" }, g)));
const typeSel = el("select", { id: "ty" }, ["reading", "grammar", "vocabulary"].map((g) => el("option", { value: g }, g)));
const topic = el("input", { type: "text", id: "tp", placeholder: "e.g. animals" });
const file = el("input", { type: "file", id: "f", accept: ".txt,.md,text/plain", onchange: async (e) => {
  const f = e.target.files[0]; if (f) { text.value = await f.text(); if (!title.value) title.value = f.name.replace(/\.[^.]+$/, ""); } } });
const addForm = el("form", { class: "card", onsubmit: async (e) => {
  e.preventDefault();
  try {
    await api.addDocument({ title: title.value, text: text.value, grade_level: gradeSel.value, content_type: typeSel.value, topic: topic.value || null });
    title.value = text.value = topic.value = ""; say("good", "Added. It stays hidden from learners until you tick “approved”."); refresh();
  } catch (err) { say("care", err.message); } } },
  el("h2", {}, "Add a lesson"),
  el("div", { class: "row" }, el("div", { class: "grow" }, el("label", { for: "t" }, "Title"), title),
    el("div", {}, el("label", { for: "gr" }, "Level"), gradeSel), el("div", {}, el("label", { for: "ty" }, "Type"), typeSel),
    el("div", {}, el("label", { for: "tp" }, "Topic"), topic)),
  el("label", { for: "f", style: "margin-top:.8rem" }, "Text file (optional)"), file,
  el("label", { for: "tx", style: "margin-top:.8rem" }, "Lesson text"), text,
  el("p", { class: "muted small" }, "Only add text you have the right to use. A teacher should read it before approving."),
  el("button", { type: "submit" }, "Add lesson"));

app.append(el("h1", {}, "Library"), el("p", { class: "muted" }, "For teachers and researchers: choose which lessons learners can search, and check how they are split into passages."),
  msg, el("div", { class: "card" }, status), tasksBox, docsBox,
  el("div", { class: "card" }, el("h2", {}, "Chunking"), el("div", { class: "row" },
    el("div", {}, el("label", { for: "st" }, "Strategy"), strategy), el("div", {}, el("label", { for: "mc" }, "Max characters"), maxChars)),
    el("p", { class: "muted small" }, "Use “Preview chunks” on a lesson to see the effect. “Rebuild index” uses the same settings."), previewBox),
  addForm);
refresh();
