import { api } from "/js/api.js";
import { $, el, clear, nav, note, marked, evidenceLink } from "/js/ui.js";

nav("search");
const app = $("#app");
const EXAMPLES = ["past tense of go", "what animals are at the zoo", "plural of mouse", "where is the ball"];

const input = el("input", { type: "search", id: "q", maxlength: "200", placeholder: "Ask about a word, a story or a grammar rule", autocomplete: "off" });
const grade = el("select", { id: "g" }, el("option", { value: "" }, "All lessons"),
  ["P1", "P2", "P3", "P4", "P5", "P6"].map((g) => el("option", { value: g }, `Lessons up to ${g}`)));
const out = el("div", { "aria-live": "polite" });
const form = el("form", { onsubmit: (e) => { e.preventDefault(); run(input.value); } },
  el("div", { class: "row" }, el("div", { class: "grow" }, el("label", { for: "q" }, "Your question"), input),
    el("div", {}, el("label", { for: "g" }, "Level"), grade), el("button", { type: "submit" }, "Search")));
app.append(el("h1", {}, "Ask your lessons"),
  el("p", { class: "muted" }, "Answers come from your lessons. You will see the exact words they came from."), form,
  el("div", { class: "chips", style: "margin-top:.8rem" }, EXAMPLES.map((x) => el("button", { class: "chip", type: "button", onclick: () => { input.value = x; run(x); } }, x))), out);

async function run(query) {
  query = query.trim();
  if (!query) { out.replaceChildren(note("info", "Please type a question or a word.")); return; }
  out.replaceChildren(el("p", { class: "muted" }, "Searching…"));
  let r;
  try { r = await api.search({ query, k: 5, grade_level: grade.value || null }); }
  catch (e) { out.replaceChildren(note("care", e.message)); return; }
  clear(out);
  if (r.status === "blocked") { out.append(note("care", r.message)); return; }
  if (r.status === "abstained") { out.append(note("info", r.message)); return; }
  out.append(el("p", { class: "muted small" }, `${r.results.length} passages found in ${r.latency_ms} ms`));
  r.results.forEach((x) => out.append(el("article", { class: "card result" },
    el("h3", {}, x.doc_title, el("span", { class: "badge" }, x.grade_level), el("span", { class: "badge" }, x.content_type)),
    el("p", { class: "text" }, marked(x.text, x.highlights)),
    el("div", { class: "row" }, el("a", { href: evidenceLink(x.chunk_id, x.build_id, query) }, "Read it in the lesson"),
      el("span", { class: "muted small" }, `match ${x.score.toFixed(2)}`)))));
}
