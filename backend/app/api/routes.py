"""Thin REST layer: every route delegates to the Companion facade."""
from fastapi import APIRouter, Body

from app.api.schemas import BuildIn, DocumentEdit, DocumentIn, DocumentPatch, PreviewIn, SearchIn, TaskCheckIn


def build_router(comp) -> APIRouter:
    r = APIRouter()

    @r.get("/health")
    def health():
        return comp.health()

    # documents
    @r.get("/documents")
    def list_documents(grade_level: str | None = None, content_type: str | None = None):
        return {"documents": comp.list_documents(grade_level, content_type)}

    @r.post("/documents", status_code=201)
    def add_document(body: DocumentIn):
        return comp.add_document(**body.model_dump())

    @r.get("/documents/{doc_id}")
    def get_document(doc_id: str):
        return comp.get_document(doc_id)

    @r.patch("/documents/{doc_id}")
    def patch_document(doc_id: str, body: DocumentPatch):
        return comp.set_approved(doc_id, body.approved)

    @r.put("/documents/{doc_id}")
    def edit_document(doc_id: str, body: DocumentEdit):
        return comp.edit_document(doc_id, **body.model_dump(exclude_unset=True))

    @r.delete("/documents/{doc_id}", status_code=204)
    def delete_document(doc_id: str):
        comp.delete_document(doc_id)

    @r.get("/documents/{doc_id}/text")
    def document_text(doc_id: str, start: int | None = None, end: int | None = None):
        return comp.document_text(doc_id, start, end)

    # chunking and index builds
    @r.post("/chunking/preview")
    def preview(body: PreviewIn):
        return comp.preview_chunks(body.doc_id, body.text, body.chunker.model_dump())

    @r.post("/index-builds", status_code=201)
    def create_build(body: BuildIn):
        cfg = body.chunker.model_dump() if body.chunker else None
        return comp.build_index(cfg, body.doc_ids)

    @r.get("/index-builds")
    def list_builds():
        return {"builds": comp.list_builds()}

    @r.get("/index-builds/{build_id}")
    def get_build(build_id: str):
        return comp.get_build(build_id)

    # search and evidence
    @r.post("/search")
    def search(body: SearchIn):
        return comp.search(body.query, body.k, body.grade_level, body.build_id)

    @r.get("/chunks/{chunk_id}/context")
    def chunk_context(chunk_id: str, build_id: str | None = None, chars: int = 300):
        return comp.chunk_context(chunk_id, build_id, chars)

    # vocabulary
    @r.get("/vocab/topics")
    def vocab_topics():
        return {"topics": comp.vocab_topics()}

    @r.get("/vocab")
    def vocab_list(topic: str | None = None, grade_level: str | None = None, q: str | None = None):
        return {"words": comp.vocab_list(topic, grade_level, q)}

    @r.get("/vocab/{word}")
    def vocab_get(word: str):
        return comp.vocab_get(word)

    # learning tasks (static content database)
    @r.get("/tasks")
    def list_tasks(grade_level: str | None = None, item_type: str | None = None):
        return {"tasks": comp.list_tasks(grade_level, item_type)}

    @r.get("/tasks/{item_id}")
    def get_task(item_id: str):
        return comp.get_task(item_id)

    @r.get("/tasks/{item_id}/product")
    def task_product(item_id: str):
        return comp.task_product(item_id)

    @r.post("/tasks/{item_id}/check")
    def check_task(item_id: str, body: TaskCheckIn):
        return comp.check_task(item_id, body.unit_id, body.response)

    # content administration
    @r.get("/content/items")
    def content_items():
        return {"items": comp.content_items()}

    @r.patch("/content/items/{item_id}")
    def patch_content_item(item_id: str, body: DocumentPatch):
        return comp.set_content_approved(item_id, body.approved)

    @r.post("/content/import")
    def import_content(body: dict = Body(...)):
        return comp.import_content(body, approved=False)  # imported items wait for teacher approval

    return r
