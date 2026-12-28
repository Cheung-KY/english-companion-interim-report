import { api } from "/js/api.js";
import { $, add, el, clear, nav, note, fourLine, marked, evidenceLink } from "/js/ui.js";

nav("vocab");
const app = $("#app");
let topics = [], filter = { topic: "", grade_level: "", q: "" };

async function showList() {
  clear(app);
  try { topics = topics.length ? topics : (await api.topics()).topics; } catch (e) { app.append(note("care", e.message)); return; }
  const grid = el("div", { class: "wordgrid", "aria-live": "polite" });
  let latestRequest = 0;
  const load = async () => {
    const requestId = ++latestRequest;
    const query = { ...filter };
    const grades = {
      KS1: ["P1", "P2", "P3"],
      KS2: ["P4", "P5", "P6"]
    }[query.grade_level] || (query.grade_level ? [query.grade_level] : []);

    try {
      const results = await Promise.all(
        grades.length
          ? grades.map(grade_level => api.vocab({ ...query, grade_level }))
          : [api.vocab(query)]
      );
      if (requestId !== latestRequest) return;

      let words = results.flatMap(r => r.words);
      if (grades.length) {
        words = words.filter(w => grades.includes(w.grade_level));
      }

      // remove duplicates
      const seen = new Set();
      words = words.filter(w => !seen.has(w.word) && seen.add(w.word));

      grid.replaceChildren(...(words.length ? words.map((w) => el("button", { class: "wordcard", onclick: () => showWord(w.word) },
        el("span", { class: "emoji", "aria-hidden": "true" }, w.emoji),
        el("b", {}, w.word),
        el("div", { class: "small muted" }, `${w.pos} · ${w.grade_level}`)
      )) : [el("p", { class: "muted" }, "No words match. Try a different topic or level.")]));
    } catch (e) {
      if (requestId !== latestRequest) return;
      grid.replaceChildren(note("care", e.message));
    }
  };
  const chips = el("div", { class: "chips", role: "group", "aria-label": "Topic" });
  [{ topic: "", label: "All" }, ...topics.map((t) => ({ topic: t.topic, label: t.topic }))].forEach((t) => {
    const b = el("button", { class: "chip", "aria-pressed": String(filter.topic === t.topic), onclick: () => {
      filter.topic = t.topic; chips.querySelectorAll(".chip").forEach((c) => c.setAttribute("aria-pressed", "false"));
      b.setAttribute("aria-pressed", "true"); load(); } }, t.label);
    chips.append(b);
  });
  const grade = el("select", { id: "g", onchange: (e) => { filter.grade_level = e.target.value; load(); } },
    [
    ["", "All levels"],
    ["KS1", "All of Key Stage 1"],
    ["KS2", "All of Key Stage 2"],
    ["P1", "P1"],
    ["P2", "P2"],
    ["P3", "P3"],
    ["P4", "P4"],
    ["P5", "P5"],
    ["P6", "P6"]
  ].map(([v,t]) => el("option", { value: v, selected: v === filter.grade_level }, t)));
  const q = el("input", { type: "search", id: "q", value: filter.q, placeholder: "Find a word", oninput: (e) => { filter.q = e.target.value; load(); } });
  app.append(el("h1", {}, "Words"), chips,
    el("div", { class: "row", style: "margin-top:1rem" },
      el("div", { class: "grow" }, el("label", { for: "q" }, "Search"), q), el("div", {}, el("label", { for: "g" }, "Level"), grade)), grid);
  load();
}

async function showWord(word) {
  clear(app);
  let w;
  try { w = await api.word(word); } catch (e) { app.append(note("care", e.message), el("button", { onclick: showList }, "Back to words")); return; }
  add(app,
    el("button", { class: "quiet", onclick: showList }, "← All words"),
    el("div", { class: "card detail", style: "margin-top:1rem" },
      el("div", { class: "emoji", role: "img", "aria-label": `Picture of ${w.word}` }, w.emoji),
      el("div", {}, fourLine(w.word, true),
        el("p", {}, el("span", { class: "badge" }, w.pos), el("span", { class: "badge" }, w.grade_level), el("span", { class: "badge" }, w.topic)),
        el("p", { class: "prompt" }, w.definition))),
    el("h2", {}, "In a sentence"), el("ul", { class: "examples" }, w.examples.map((e) => el("li", {}, e))),
    w.related.length ? el("div", {}, el("h2", {}, "More words about " + w.topic),
      el("div", { class: "chips" }, w.related.map((r) => el("button", { class: "chip", onclick: () => showWord(r) }, r)))) : null,
    el("h2", { style: "margin-top:1.5rem" }, "Find it in a lesson"),
    w.stories.length ? w.stories.map((s) => el("div", { class: "card result" },
      el("h3", {}, s.doc_title, el("span", { class: "badge" }, s.grade_level)),
      el("p", { class: "text" }, marked(s.text, s.highlights)),
      el("a", { href: evidenceLink(s.chunk_id, s.build_id, w.word) }, "Read it in the lesson")))
      : el("p", { class: "muted" }, "This word is not in any lesson yet."));
}

showList();
