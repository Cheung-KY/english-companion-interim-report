import { api } from "/js/api.js";
import { $, el, nav, note } from "/js/ui.js";

nav("search");
const app = $("#app");
const p = new URLSearchParams(location.search);

try {
  if (!p.get("chunk")) throw new Error("No passage was chosen. Go back and pick a result.");
  const c = await api.context(p.get("chunk"), p.get("build"), 20000);  // whole document, with the chunk marked
  const text = c.text, a = c.chunk_start, b = c.chunk_end;
  app.append(
    el("button", { class: "quiet", onclick: () => history.back() }, "← Back"),
    el("h1", { style: "margin-top:1rem" }, c.title), el("p", {}, el("span", { class: "badge" }, c.grade_level)),
    el("p", { class: "muted" }, "The highlighted words are the passage that matched."),
    el("div", { class: "card doctext" }, text.slice(0, a), el("mark", { class: "span" }, text.slice(a, b)), text.slice(b)),
    el("p", { class: "muted small" }, `Source: ${c.doc_id}, characters ${c.offset + a}–${c.offset + b} · passage ${c.chunk_id}`));
} catch (e) {
  app.append(note("care", e.message), el("button", { class: "quiet", onclick: () => history.back() }, "← Back"));
}
