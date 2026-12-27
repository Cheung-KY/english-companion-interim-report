import { api } from "/js/api.js";
import { $, el, clear, nav, note, marked, evidenceLink } from "/js/ui.js";

nav("search");
const app = $("#app");

const input = el("input", { type: "search", id: "q", maxlength: "200", placeholder: "Ask about a word, a story or a grammar rule", autocomplete: "off" });
const grade = el("select", { id: "g"}, [["", "All levels"], ["KS1", "All of Key Stage 1"], ["KS2", "All of Key Stage 2"], ["P1", "P1"], ["P2", "P2"], ["P3", "P3"], ["P4", "P4"], ["P5", "P5"], ["P6", "P6"]].map(([v, t]) => el("option", { value: v }, t)));
const out = el("div", { "aria-live": "polite" });
const form = el("form", { onsubmit: (e) => { e.preventDefault(); run(input.value); } },
  el("div", { class: "row" }, el("div", { class: "grow" }, el("label", { for: "q" }, "Your question"), input),
    el("div", {}, el("label", { for: "g" }, "Level"), grade), el("button", { type: "submit" }, "Search")));

const chips = el("div", { class: "chips", style: "margin-top:.8rem", "aria-label": "Example searches" });
app.append(el("h1", {}, "Ask your lessons"),
  el("p", { class: "muted" }, "Search your lessons for answers to your questions."), form, chips, out);

async function loadChips() {
  try {
    const { documents } = await api.documents();
    const labels = new Map();   // lower-case key -> label, which removes duplicates
    for (const d of documents) {
      if (!d.approved) continue;
      // topic first; otherwise the first title word that is not "a", "an" or "the"
      const label = d.topic?.trim() ||
        (d.title || "").split(/\s+/).find((w) => w && !/^(a|an|the)$/i.test(w))?.replace(/[^\p{L}\p{N}'-]+$/u, "");
      if (label && !labels.has(label.toLowerCase())) labels.set(label.toLowerCase(), label);
    }
    chips.replaceChildren(...[...labels.values()].slice(0, 6).map((x) =>
      el("button", { class: "chip", type: "button", onclick: () => { input.value = x; run(x); } }, x)));
  } catch {
    chips.replaceChildren();   // chips are optional: searching still works without them
  }
}
loadChips();
async function run(query) {
  query = query.trim();
  if (!query) { 
    out.replaceChildren(note("info", "Please type a question or a word.")); 
    return; 
  }
  out.replaceChildren(el("p", { class: "muted" }, "Searching…"));
  
  const selected = grade.value;
  let gradeFilter = null;

  // Map KS1 / KS2 to individual grades if the backend only accepts P1–P6
  if (selected === "KS1") {
    gradeFilter = "P1,P2,P3";   // or handle as multiple requests
  } else if (selected === "KS2") {
    gradeFilter = "P4,P5,P6";
  } else if (selected) {
    gradeFilter = selected;
  }

  let r;
  try { r = await api.search({ query, k: 5, grade_level: gradeFilter }); }
  catch (e) { out.replaceChildren(note("care", e.message)); return; }
  clear(out);
  if (r.status === "blocked") { out.append(note("care", r.message)); return; }
  if (r.status === "abstained") { out.append(note("info", r.message)); return; }
  
  let results = r.results || [];
  if (selected === "P4") {
    results = results.filter(x => x.grade_level === "P4");
  } else if (selected === "KS1") {
    results = results.filter(x => ["P1","P2","P3"].includes(x.grade_level));
  } else if (selected === "KS2") {
    results = results.filter(x => ["P4","P5","P6"].includes(x.grade_level));
  } else if (selected && selected.startsWith("P")) {
    results = results.filter(x => x.grade_level === selected);
  }

  if (!results.length) {
    out.append(note("info", "No passages found for this level."));
    return;
  }
  
  out.append(el("p", { class: "muted small" }, `${results.length} passages found in ${r.latency_ms} ms`));
  results.forEach((x) => out.append(el("article", { class: "card result" },
    el("h3", {}, x.doc_title, el("span", { class: "badge" }, x.grade_level), el("span", { class: "badge" }, x.content_type)),
    el("p", { class: "text" }, marked(x.text, x.highlights)),
    el("div", { class: "row" }, el("a", { href: evidenceLink(x.chunk_id, x.build_id, query) }, "Read it in the lesson"),
      el("span", { class: "muted small" }, `match ${x.score.toFixed(2)}`)))));
}
