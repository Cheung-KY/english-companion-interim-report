class Text { constructor(t) { this.nodeType = 3; this.data = String(t); this.parentNode = null; } get textContent() { return this.data; } }
export class El {
  constructor(tag, type = 1) { this.nodeType = type; this.tagName = tag.toUpperCase(); this.children = []; this.attributes = {}; this.listeners = {}; this._cls = new Set(); this.dataset = {}; this.disabled = false; this.value = ""; this.style = {}; this.parentNode = null; }
  setAttribute(k, v) { this.attributes[k] = String(v); if (k === "class") this.className = String(v); else if (k.startsWith("data-")) this.dataset[k.slice(5)] = String(v); else if (k === "value") this.value = String(v); }
  getAttribute(k) { return this.attributes[k]; }
  set className(v) { this._cls = new Set(String(v).split(/\s+/).filter(Boolean)); }
  get className() { return [...this._cls].join(" "); }
  get classList() { const s = this._cls; return { add: (...c) => c.forEach((x) => s.add(x)), remove: (...c) => c.forEach((x) => s.delete(x)), contains: (x) => s.has(x) }; }
  _adopt(n) { if (n.parentNode) n.parentNode.children = n.parentNode.children.filter((c) => c !== n); n.parentNode = this; this.children.push(n); }
  append(...nodes) { for (const n of nodes) { const node = n && typeof n === "object" && n.nodeType ? n : new Text(n); if (node.nodeType === 11) { const kids = node.children; node.children = []; kids.forEach((c) => this._adopt(c)); } else this._adopt(node); } }
  replaceChildren(...nodes) { this.children.forEach((c) => (c.parentNode = null)); this.children = []; this.append(...nodes); }
  removeChild(n) { this.children = this.children.filter((c) => c !== n); n.parentNode = null; return n; }
  addEventListener(t, f) { (this.listeners[t] ||= []).push(f); }
  insertBefore(n, ref) { if (n.parentNode) n.parentNode.children = n.parentNode.children.filter((c) => c !== n); n.parentNode = this; const i = this.children.indexOf(ref); this.children.splice(i < 0 ? this.children.length : i, 0, n); }
  fire(type, ev = {}) { const e = { target: this, currentTarget: this, preventDefault() {}, stopPropagation() {}, dataTransfer: { setData() {} }, ...ev }; (this.listeners[type] || []).forEach((f) => f(e)); }
  click() { if (this.disabled) return; const ev = { currentTarget: this, target: this, preventDefault() {} }; (this.listeners.click || []).forEach((f) => f(ev)); }
  get textContent() { return this.children.map((c) => c.textContent).join(""); }
  set textContent(v) { this.children.forEach((c) => (c.parentNode = null)); this.children = []; this.append(String(v)); }
  scrollIntoView() {}
  querySelector(sel) { return all(this, (e) => (sel[0] === "#" ? e.attributes.id === sel.slice(1) : sel[0] === "." ? e._cls.has(sel.slice(1)) : e.tagName === sel.toUpperCase()))[0] || null; }
}
export const all = (root, pred) => { const out = []; const walk = (n) => { for (const c of n.children || []) { if (c.nodeType === 1) { if (pred(c)) out.push(c); walk(c); } } }; walk(root); return out; };
export function install() {
  const body = new El("body"), nav = new El("header"), app = new El("main");
  nav.setAttribute("id", "nav"); app.setAttribute("id", "app"); body.append(nav, app);
  globalThis.document = { body, createElement: (t) => new El(t), createTextNode: (t) => new Text(t), createDocumentFragment: () => new El("#frag", 11),
    getElementById: (id) => all(body, (e) => e.attributes.id === id)[0] || null, querySelector: (s) => body.querySelector(s) };
  globalThis.location = { search: "" }; globalThis.history = { back() {} };
  let inflight = 0; const real = globalThis.fetch;
  const base = process.env.API_BASE || "http://127.0.0.1:8000";
  globalThis.fetch = (p, o) => { inflight++; return real(base + p, o).finally(() => inflight--); };
  globalThis.settle = async () => { for (let i = 0; i < 50; i++) { await new Promise((r) => setTimeout(r, 15)); if (!inflight) { await new Promise((r) => setTimeout(r, 15)); if (!inflight) return; } } };
  return { app };
}
