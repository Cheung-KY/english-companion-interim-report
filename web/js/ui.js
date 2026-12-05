// Tiny DOM helpers. Document text is only ever inserted with textContent / text nodes (never innerHTML),
// so text from uploaded documents cannot inject markup.
export const $ = (sel, root = document) => root.querySelector(sel);

export function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v == null) continue;
    if (k === "class") n.className = v;
    else if (k.startsWith("on") && typeof v === "function") n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) {
    if (kid == null || kid === false) continue;
    n.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return n;
}

export const clear = (n) => { n.replaceChildren(); return n; };

/** Text with **bold** parts, built with DOM nodes (never innerHTML). Used for feedback. */
export function richText(text) {
  const frag = document.createDocumentFragment();
  for (const part of String(text).split(/(\*\*[^*]+\*\*)/)) {
    if (!part) continue;
    if (part.startsWith("**") && part.endsWith("**")) frag.append(el("strong", {}, part.slice(2, -2)));
    else frag.append(part);
  }
  return frag;
}

/** Append children, skipping null/undefined/false. (Node.append(undefined) would print the text "undefined".) */
export function add(parent, ...kids) {
  for (const kid of kids.flat()) {
    if (kid == null || kid === false) continue;
    parent.append(kid.nodeType ? kid : String(kid));
  }
  return parent;
}

/** Replace all children of `parent` with `kids`, skipping null/undefined/false. */
export function set(parent, ...kids) {
  parent.replaceChildren();
  return add(parent, ...kids);
}

/** Text with <mark> around the given [start, end) ranges (clamped to [from, to)). */
export function marked(text, ranges = [], cls = "") {
  const frag = document.createDocumentFragment();
  let pos = 0;
  for (const [a, b] of [...ranges].sort((x, y) => x[0] - y[0])) {
    if (a < pos || b > text.length || a >= b) continue;
    if (a > pos) frag.append(text.slice(pos, a));
    frag.append(el("mark", { class: cls }, text.slice(a, b)));
    pos = b;
  }
  if (pos < text.length) frag.append(text.slice(pos));
  return frag;
}

export const fourLine = (word, big = false) =>
  el("div", { class: "fourline" + (big ? " big" : ""), role: "img", "aria-label": word }, el("span", { "aria-hidden": "true" }, word));

export const note = (kind, message) => el("div", { class: `note ${kind}`, role: kind === "care" ? "alert" : "status" }, message);

export function nav(active) {
  const links = [["practice", "Practice", "/pages/practice/"], ["vocab", "Words", "/pages/vocab/"],
                 ["search", "Ask", "/pages/search/"], ["library", "Library", "/pages/library/"]];
  const header = document.getElementById("nav");
  header.append(
    el("a", { class: "brand", href: "/" }, "My English Notebook"),
    el("nav", { class: "tabs", "aria-label": "Main" },
      links.map(([id, label, href]) => el("a", { href, "aria-current": id === active ? "page" : null }, label))));
}

export const evidenceLink = (chunkId, buildId, q = "") =>
  `/pages/evidence/?${new URLSearchParams({ chunk: chunkId, build: buildId, q })}`;
