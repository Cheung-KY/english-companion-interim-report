const BASE = "/api/v1";

async function request(path, { method = "GET", body } = {}) {
  const res = await fetch(BASE + path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  let data = null;
  try { data = await res.json(); } catch { /* empty body */ }
  if (!res.ok) throw new Error(data?.error?.message || `Something went wrong (${res.status}).`);
  return data;
}

const qs = (o) => new URLSearchParams(Object.entries(o).filter(([, v]) => v)).toString();
const enc = encodeURIComponent;

export const api = {
  health: () => request("/health"),
  documents: () => request("/documents"),
  addDocument: (b) => request("/documents", { method: "POST", body: b }),
  documentText: (id) => request(`/documents/${enc(id)}/text`),
  editDocument: (id, body) => request(`/documents/${enc(id)}`, { method: "PUT", body }),
  deleteDocument: (id) => request(`/documents/${enc(id)}`, { method: "DELETE" }),
  setApproved: (id, approved) => request(`/documents/${enc(id)}`, { method: "PATCH", body: { approved } }),
  preview: (b) => request("/chunking/preview", { method: "POST", body: b }),
  build: (b) => request("/index-builds", { method: "POST", body: b }),
  search: (b) => request("/search", { method: "POST", body: b }),
  context: (chunk, build, chars = 20000) => request(`/chunks/${enc(chunk)}/context?${qs({ build_id: build, chars })}`),
  topics: () => request("/vocab/topics"),
  vocab: (params = {}) => request(`/vocab?${qs(params)}`),
  word: (w) => request(`/vocab/${enc(w)}`),
  tasks: (params = {}) => request(`/tasks?${qs(params)}`),
  task: (id) => request(`/tasks/${enc(id)}`),
  taskProduct: (id) => request(`/tasks/${enc(id)}/product`),
  checkTask: (id, body) => request(`/tasks/${enc(id)}/check`, { method: "POST", body }),
  contentItems: () => request("/content/items"),
  setContentApproved: (id, approved) => request(`/content/items/${enc(id)}`, { method: "PATCH", body: { approved } }),
  importContent: (body) => request("/content/import", { method: "POST", body }),
};
