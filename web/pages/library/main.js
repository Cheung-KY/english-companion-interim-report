import { api } from "/js/api.js";
import { $, add, set, el, clear, nav, note } from "/js/ui.js";

nav("library");
const app = $("#app");
const status = el("div"), tasksBox = el("div"), docsBox = el("div"), previewBox = el("div"), msg = el("div", { "aria-live": "polite" });
const strategy = el("select", { id: "st" }, ["sentence", "paragraph", "fixed"].map((s) => el("option", { value: s }, s)));
const maxChars = el("input", { type: "number", id: "mc", value: "240", min: "40", max: "4000" });
const chunkerCfg = () => ({ strategy: strategy.value, max_chars: +maxChars.value });
const say = (kind, text) => msg.replaceChildren(note(kind, text));
const formMsg = el("div", { "aria-live": "polite", style: "margin-bottom:0.75rem"});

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
  // const importer = el("button", { onclick: async () => {
  //   const f = file.files[0]; if (!f) { say("info", "Choose a JSON file first."); return; }
  //   try {
  //     const r = await api.importContent(JSON.parse(await f.text()));
  //     set(report, note(r.rejected.length ? "care" : "good", `Added ${r.added.length}, updated ${r.updated.length}, unchanged ${r.unchanged.length}, rejected ${r.rejected.length}. New or changed tasks stay hidden until approved.`),
  //       ...r.rejected.map((x) => el("div", { class: "note care" }, el("b", {}, x.item_id || "(no id)"), el("ul", {}, x.errors.map((e) => el("li", {}, e))))));
  //     refresh();
  //   } catch (e) { set(report, note("care", e.message)); }
  // } }, "Import tasks");

  const importer = el("button", { onclick: async () => {
    const f = file.files[0]; if (!f) { say("info", "Choose a JSON file first."); return; }
    try {
      const r = await api.importContent(JSON.parse(await f.text()));

      // Lasting message at the top of the page
      say(r.rejected.length ? "care" : "good",
        `Added ${r.added.length}, updated ${r.updated.length}, unchanged ${r.unchanged.length}, rejected ${r.rejected.length}. New or changed tasks stay hidden until approved.`);

      // Detailed rejected items stay in the report box
      set(report, ...r.rejected.map((x) => el("div", { class: "note care" }, el("b", {}, x.item_id || "(no id)"), el("ul", {}, x.errors.map((e) => el("li", {}, e))))));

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
    el("div", { class: "card import-box", style: "margin-top: 1.5rem" }, el("h3", {}, "Import tasks"), el("p", { class: "muted small" }, 
      "Upload a JSON file (one item, or a collection with an “items” list). Each item is checked against the task rules: all five task features, valid answers."),
      el("div", { class: "row" }, file, importer), report)));
}

// ---- keyword search over the learning tasks (GET /api/tasks/search) ----
const searchInput = el("input", { type: "search", id: "qs", maxlength: "100", placeholder: "e.g. umbrella, snack, zoo", autocomplete: "off" });
const searchOut = el("div", { "aria-live": "polite" });

async function runSearch(q) {
  q = q.trim();
  if (!q) { set(searchOut, note("info", "Type a word to search for.")); return; }
  set(searchOut, el("p", { class: "muted" }, "Searching…"));
  try {
    // include_unapproved: this is the teacher's page, so tasks that are still hidden from learners can be found too
    const res = await fetch("/api/tasks/search?" + new URLSearchParams({ q, limit: "20", include_unapproved: "true" }));
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new Error(data?.error?.message || `The search did not work (${res.status}).`);
    renderSearch(data);
  } catch (e) { set(searchOut, note("care", e.message)); }
}

function renderSearch(r) {
  if (!r.results.length) { set(searchOut, note("info", r.message || `No tasks match “${r.query}”.`)); return; }
  set(searchOut, el("p", { class: "muted small" }, `${r.count} ${r.count === 1 ? "task" : "tasks"} found for “${r.terms.join(" ")}”`),
    ...r.results.map((x) => el("article", { class: "card result" },
      el("h3", {}, x.title, el("span", { class: "badge" }, TYPE[x.item_type] || x.item_type), el("span", { class: "badge" }, x.grade_level),
        !x.approved && el("span", { class: "badge" }, "not approved yet")),
      el("p", { class: "text" }, marked(x.snippet, x.highlights)),
      el("p", { class: "muted small" }, `Matched “${x.matched_terms.join("”, “")}” in: ${x.matched_fields.join(", ")}`))));
}

const searchCard = el("form", { class: "card", role: "search", onsubmit: (e) => { e.preventDefault(); runSearch(searchInput.value); } },
  el("h2", {}, "Find a task"),
  el("p", { class: "muted small" }, "Keyword search over task titles, purposes, words and text. Answers are never searched."),
  el("div", { class: "row" }, el("div", { class: "grow" }, el("label", { for: "qs" }, "Search"), searchInput), el("button", { type: "submit" }, "Search")),
  searchOut);


function renderDocs(docs) {
  clear(docsBox).append(el("h2", {}, "Lessons"), el("div", { class: "card", style: "overflow-x:auto" }, el("table", {},
    el("thead", {}, el("tr", {}, ["Title", "Level", "Type", "Topic", "Approved for learners", "Actions"].map((t) => el("th", {}, t)))),
    el("tbody", {}, docs.map((d) => el("tr", {},
      el("td", {}, d.title), el("td", {}, d.grade_level), el("td", {}, d.content_type), el("td", {}, d.topic || "–"),
      el("td", {}, el("label", { class: "small" }, el("input", { type: "checkbox", checked: d.approved, onchange: async (e) => {
        try { await api.setApproved(d.doc_id, e.target.checked); say("info", "Saved. Rebuild the index to apply the change."); }
        catch (err) { e.target.checked = !e.target.checked; say("care", err.message); } } }), " approved")),
      el("td", {}, el("div", { class: "row" },
        el("button", { class: "quiet", style: "background:#2563eb; color:#fff; border:none;", onclick: () => preview(d.doc_id) }, "Preview"),
        el("button", { class: "quiet", onclick: () => startEdit(d) }, "Edit"),
        el("button", {class: "quiet danger", onclick: () => removeLesson(d)}, "Delete")
      ))))))));
}

async function preview(docId) {
  try {
    const r = await api.preview({ doc_id: docId, chunker: chunkerCfg() });
    const chunkEls = r.chunks.map((c) =>
      el("div", { class: "chunk" },
        el("div", { class: "muted small" }, `#${c.ordinal} · characters ${c.start_char}–${c.end_char}`),
        el("div", {}, c.text)   // wrap text so it stays a text node
      )
    );
    clear(previewBox).append(el("h3", {}, `${r.n_chunks} chunks for “${docId}” (${r.char_count} characters)`), ...chunkEls);
      // r.chunks.map((c) => el("div", { class: "chunk" }, el("div", { class: "muted small" }, `#${c.ordinal} · characters ${c.start_char}–${c.end_char}`), c.text)));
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
let editingDocId = null;
const submitLessonButton = el("button", { type: "submit" }, "Add lesson");
const cancelEditButton = el("button", { type: "button", class: "quiet", hidden: true, onclick: cancelEdit }, "Cancel");
const file = el("input", { type: "file", id: "f", accept: ".txt,.md,text/plain", onchange: async (e) => {
  const f = e.target.files[0]; if (f) { text.value = await f.text(); if (!title.value) title.value = f.name.replace(/\.[^.]+$/, ""); } } });
const addForm = el("form", { class: "card", onsubmit: async (e) => {
  e.preventDefault();
  formMsg.replaceChildren();
  try {
    const body = { title: title.value, text: text.value, grade_level: gradeSel.value, content_type: typeSel.value, topic: topic.value || null };
    if (editingDocId) {
      await api.editDocument(editingDocId, body);
      resetLessonForm();
      say("good", "Lesson updated. It is hidden from learners until you approve it; rebuild the index to apply the change.");
    } else {
      await api.addDocument(body);
      title.value = text.value = topic.value = "";
      say("good", "Added. It stays hidden from learners until you tick “approved”.");
    }
    refresh();
  } catch (err) { formMsg.append(note("care", err.message)); } } },
  el("h2", { id: "lesson-form-title" }, "Add a lesson"),
  formMsg,
  el("div", { class: "row" }, el("div", { class: "grow" }, el("label", { for: "t" }, "Title"), title),
    el("div", {}, el("label", { for: "gr" }, "Level"), gradeSel), el("div", {}, el("label", { for: "ty" }, "Type"), typeSel),
    el("div", {}, el("label", { for: "tp" }, "Topic"), topic)),
  el("label", { for: "f", style: "margin-top:.8rem" }, "Text file (optional)"), file,
  el("label", { for: "tx", style: "margin-top:.8rem" }, "Lesson text"), text,
  el("p", { class: "muted small" }, "Only add text you have the right to use. A teacher should read it before approving."),
  submitLessonButton, cancelEditButton);

function resetLessonForm() {
  editingDocId = null;
  title.value = text.value = topic.value = "";
  file.value = "";
  submitLessonButton.textContent = "Add lesson";
  cancelEditButton.hidden = true;
  addForm.querySelector("#lesson-form-title").textContent = "Add a lesson";
}

async function startEdit(doc) {
  try {
    const content = await api.documentText(doc.doc_id);
    editingDocId = doc.doc_id;
    title.value = doc.title;
    text.value = content.text;
    gradeSel.value = doc.grade_level;
    typeSel.value = doc.content_type;
    topic.value = doc.topic || "";
    submitLessonButton.textContent = "Save changes";
    cancelEditButton.hidden = false;
    addForm.querySelector("#lesson-form-title").textContent = "Edit a lesson";
    addForm.scrollIntoView({ behavior: "smooth" });
  } catch (err) { say("care", err.message); }
}

function cancelEdit() {
  resetLessonForm();
}

async function removeLesson(doc) {
  if (!window.confirm(`Delete “${doc.title}”? This cannot be undone.`)) return;
  try {
    await api.deleteDocument(doc.doc_id);
    if (editingDocId === doc.doc_id) resetLessonForm();
    say("good", "Lesson deleted. Rebuild the index to apply the change.");
    refresh();
    window.scrollTo({ top: 0, behavior: "smooth" });
  } catch (err) { say("care", err.message); }
}

app.append(el("h1", {}, "Library"), el("p", { class: "muted" }, "For teachers: choose which lessons learners can search, and check how they are split into passages."),
  msg, el("div", { class: "card" }, status), tasksBox, docsBox,
  el("div", { class: "card" }, el("h2", {}, "Chunking"), el("div", { class: "row" },
    el("div", {}, el("label", { for: "st" }, "Strategy"), strategy), el("div", {}, el("label", { for: "mc" }, "Max characters"), maxChars)),
    el("p", { class: "muted small" }, "Use “Preview chunks” on a lesson to see the effect. “Rebuild index” uses the same settings."), previewBox),
  addForm);
refresh();
