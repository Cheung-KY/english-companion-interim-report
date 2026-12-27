"""Application facade. The API layer is a thin wrapper around this class, and tests exercise it directly
(no web framework needed)."""
from __future__ import annotations

import json
import logging
import re
import time

from app.core.config import Settings
from app.core.errors import BadRequest, Conflict, NotFound
from app.content.feedback import compose_feedback
from app.content.grading import check_unit
from app.content.schema import validate_item
from app.content.views import find_unit, product_view, public_task, summary, total_marks
from app.core.hashing import stable_hash
from app.core.text import grade_rank
from app.ingestion.chunking import make_chunker
from app.ingestion.documents import build_document, load_manifest
from app.ingestion.duplicates import (
    duplicate_message,
    duplicate_title_message,
    find_duplicate,
    find_duplicate_title,
)
from app.ingestion.normalize import normalize_text
from app.retrieval.embedding import get_embedder
from app.retrieval.evidence import build_evidence, context_window
from app.retrieval.index import load_index
from app.retrieval.retriever import Retriever
from app.safety.policy import POLICY_VERSION, should_abstain, screen_query
from app.services.index_service import build_index
from app.storage.db import Storage
from app.vocabulary.store import VocabStore

log = logging.getLogger(__name__)
VERSION = "0.3.0-stage2"
GRADES = ["P1", "P2", "P3", "P4", "P5", "P6"]
CONTENT_TYPES = ["reading", "grammar", "vocabulary"]
ABSTAIN_MESSAGE = "I couldn't find that in your lessons. Try different words, or ask your teacher."


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48] or "document"


class Companion:
    def __init__(self, settings: Settings, embedder=None):
        self.settings = settings
        self.db = Storage(settings.db_path)
        self.embedder = embedder or get_embedder(settings.embedder)
        self.vocab = VocabStore(settings.vocab_path)
        self._retrievers: dict[str, Retriever] = {}

    # ---- lifecycle -------------------------------------------------------------------------
    def bootstrap(self) -> None:
        """Make a fresh checkout usable: import the curated corpus and build a first index."""
        existing = {d["doc_id"] for d in self.db.list_documents()}
        for doc in load_manifest(self.settings.corpus_dir):
            if doc["doc_id"] not in existing and not self.db.is_document_deleted(doc["doc_id"]):
                self.db.upsert_document(doc)
        if self.db.latest_build() is None and self.db.list_documents(approved=True):
            build_index(self.db, self.settings, self.embedder)
        self.import_seed_content()

    def health(self) -> dict:
        b = self.db.latest_build()
        return {"status": "ok", "version": VERSION, "llm_enabled": self.settings.llm_enabled,
                "embedder": {"name": self.embedder.name, "semantic": self.embedder.semantic},
                "documents": len(self.db.list_documents()), "safety_policy_version": POLICY_VERSION,
                "tasks": {"approved": len(self.db.list_content_items(approved=True)), "total": len(self.db.list_content_items())},
                "active_build": b}

    # ---- documents -------------------------------------------------------------------------
    def list_documents(self, grade_level=None, content_type=None) -> list[dict]:
        return self.db.list_documents(grade_level, content_type)

    def get_document(self, doc_id: str) -> dict:
        d = self.db.get_document(doc_id)
        if not d:
            raise NotFound(f"Document “{doc_id}” was not found.")
        return d

    def document_text(self, doc_id: str, start: int | None = None, end: int | None = None) -> dict:
        d = self.db.get_document(doc_id, with_text=True)
        if not d:
            raise NotFound(f"Document “{doc_id}” was not found.")
        text = d["text"]
        s, e = max(0, start or 0), min(len(text), end if end is not None else len(text))
        return {"doc_id": doc_id, "title": d["title"], "start": s, "end": e, "text": text[s:e]}

    def add_document(self, title: str, text: str, grade_level="P3", content_type="reading", topic=None,
                     licence="user-supplied") -> dict:
        if grade_level not in GRADES:
            raise BadRequest("grade_level must be one of P1 to P6.")
        if content_type not in CONTENT_TYPES:
            raise BadRequest(f"content_type must be one of {CONTENT_TYPES}.")
        if not title.strip() or len(normalize_text(text)) < 20:
            raise BadRequest("A document needs a title and at least a sentence of text.")
        documents = self.db.list_documents(with_text=True)
        duplicate_title = find_duplicate_title(documents, title)
        if duplicate_title:
            raise Conflict(duplicate_title_message(duplicate_title))
        duplicate = find_duplicate(documents, text, grade_level, content_type, topic)
        if duplicate:
            raise Conflict(duplicate_message(duplicate))
        base, doc_id, n = slugify(title), slugify(title), 2
        while self.db.get_document(doc_id):
            doc_id, n = f"{base}-{n}", n + 1
        # New uploads are NOT approved: a curator must review the text before it can be indexed.
        self.db.upsert_document(build_document(doc_id, text, title=title.strip(), grade_level=grade_level,
                                               content_type=content_type, topic=topic, licence=licence, approved=False))
        return self.get_document(doc_id)

    def set_approved(self, doc_id: str, approved: bool) -> dict:
        if not self.db.set_approved(doc_id, approved):
            raise NotFound(f"Document “{doc_id}” was not found.")
        return self.get_document(doc_id)

    def edit_document(self, doc_id: str, **changes) -> dict:
        current = self.db.get_document(doc_id, with_text=True)
        if not current:
            raise NotFound(f"Document “{doc_id}” was not found.")
        values = {key: changes.get(key, current[key]) for key in
                  ("title", "text", "grade_level", "content_type", "topic")}
        if any(values[key] is None for key in ("title", "text", "grade_level", "content_type")):
            raise BadRequest("Title, text, level, and type are required.")
        if values["grade_level"] not in GRADES:
            raise BadRequest("grade_level must be one of P1 to P6.")
        if values["content_type"] not in CONTENT_TYPES:
            raise BadRequest(f"content_type must be one of {CONTENT_TYPES}.")
        if not values["title"].strip() or len(normalize_text(values["text"])) < 20:
            raise BadRequest("A document needs a title and at least a sentence of text.")
        documents = self.db.list_documents(with_text=True)
        duplicate_title = find_duplicate_title(documents, values["title"], exclude_doc_id=doc_id)
        if duplicate_title:
            raise Conflict(duplicate_title_message(duplicate_title))
        duplicate = find_duplicate(
            documents, values["text"], values["grade_level"],
            values["content_type"], values["topic"], exclude_doc_id=doc_id)
        if duplicate:
            raise Conflict(duplicate_message(duplicate))
        edited = build_document(
            doc_id, values["text"], title=values["title"].strip(), grade_level=values["grade_level"],
            content_type=values["content_type"], topic=values["topic"], licence=current["licence"],
            approved=False, source_path=current["source_path"] or "")
        self.db.upsert_document(edited)
        self._retrievers.clear()
        return self.get_document(doc_id)

    def delete_document(self, doc_id: str) -> None:
        if not self.db.delete_document(doc_id):
            raise NotFound(f"Document “{doc_id}” was not found.")
        self._retrievers.clear()

    # ---- chunking & index builds -------------------------------------------------------------
    def preview_chunks(self, doc_id: str | None, text: str | None, chunker_cfg: dict | None) -> dict:
        if doc_id:
            d = self.db.get_document(doc_id, with_text=True)
            if not d:
                raise NotFound(f"Document “{doc_id}” was not found.")
            text = d["text"]
        elif text:
            text = normalize_text(text)
        else:
            raise BadRequest("Provide doc_id or text.")
        cfg = {**self.settings.chunker, **(chunker_cfg or {})}
        spans = make_chunker(cfg).chunk(text)
        return {"chunker": cfg, "char_count": len(text), "n_chunks": len(spans),
                "chunks": [{"ordinal": s.ordinal, "start_char": s.start, "end_char": s.end, "text": s.text} for s in spans]}

    def build_index(self, chunker_cfg=None, doc_ids=None) -> dict:
        build = build_index(self.db, self.settings, self.embedder, chunker_cfg, doc_ids)
        self._retrievers.pop(build["build_id"], None)
        return build

    def list_builds(self) -> list[dict]:
        return self.db.list_builds()

    def get_build(self, build_id: str) -> dict:
        b = self.db.get_build(build_id)
        if not b:
            raise NotFound(f"Index build “{build_id}” was not found.")
        return b

    def _resolve_build(self, build_id: str | None) -> dict:
        b = self.get_build(build_id) if build_id else self.db.latest_build()
        if not b:
            raise NotFound("There is no search index yet. Build one in the Library first.")
        return b

    def _retriever(self, build: dict) -> Retriever:
        if build["embedder_name"] != self.embedder.name:
            raise Conflict(f"This index was built with “{build['embedder_name']}” but the app is using "
                           f"“{self.embedder.name}”. Rebuild the index.")
        chunks = self.db.get_chunks(build["build_id"])
        indexed_doc_ids = {chunk["doc_id"] for chunk in chunks}
        current_docs = {d["doc_id"]: d for d in self.db.list_documents(approved=True, with_text=True)}
        if any(doc_id not in current_docs for doc_id in indexed_doc_ids):
            raise Conflict("This index is out of date because a lesson was changed or removed. Rebuild the index before searching.")
        indexed_hash = stable_hash([[doc_id, current_docs[doc_id]["text_sha256"]]
                                    for doc_id in sorted(indexed_doc_ids)])
        if indexed_hash != build["corpus_hash"]:
            raise Conflict("This index is out of date because a lesson was changed or removed. Rebuild the index before searching.")
        r = self._retrievers.get(build["build_id"])
        if r is None:
            index = load_index(self.settings.index_dir / build["build_id"])
            docs = {d["doc_id"]: d for d in self.db.list_documents()}
            r = Retriever(self.embedder, index, chunks, docs)
            self._retrievers[build["build_id"]] = r
        return r

    # ---- search & evidence -------------------------------------------------------------------
    def search(self, query: str, k: int | None = None, grade_level: str | None = None, build_id: str | None = None) -> dict:
        q = (query or "").strip()
        decision = screen_query(q)
        if decision.status == "blocked":  # blocked queries never reach retrieval and are never stored
            return {"status": "blocked", "reason": decision.category, "message": decision.message, "results": []}
        build = self._resolve_build(build_id)
        k = k or int(self.settings.retrieval.get("k", 5))
        t0 = time.perf_counter()
        hits = self._retriever(build).search(q, k, grade_level)
        key = "min_score" if build["embedder_semantic"] else "min_score_hashing"
        min_score = float(self.settings.retrieval.get(key, 0.2))
        top = hits[0].score if hits else None
        latency = round((time.perf_counter() - t0) * 1000, 1)
        base = {"query": q, "build_id": build["build_id"], "k": k, "latency_ms": latency,
                "top_score": None if top is None else round(top, 4), "min_score": min_score}
        if should_abstain(top, min_score):
            return {**base, "status": "abstained", "reason": "low_confidence", "message": ABSTAIN_MESSAGE, "results": []}
        docs = self._retrievers[build["build_id"]].docs
        results = [build_evidence(i, h.score, h.chunk, docs[h.chunk["doc_id"]], q, build["build_id"])
                   for i, h in enumerate(hits, start=1)]
        return {**base, "status": "ok", "message": None, "results": results}

    def chunk_context(self, chunk_id: str, build_id: str | None = None, chars: int = 300) -> dict:
        build = self._resolve_build(build_id)
        chunk = self.db.get_chunk(build["build_id"], chunk_id)
        if not chunk:
            raise NotFound(f"Chunk “{chunk_id}” was not found in build {build['build_id']}.")
        doc = self.db.get_document(chunk["doc_id"], with_text=True)
        if not doc:
            raise NotFound(f"Lesson “{chunk['doc_id']}” was deleted.")
        win = context_window(doc["text"], chunk["start_char"], chunk["end_char"], max(0, min(chars, 20000)))
        return {"chunk_id": chunk_id, "build_id": build["build_id"], "doc_id": doc["doc_id"], "title": doc["title"],
                "grade_level": doc["grade_level"], **win}

    # ---- vocabulary --------------------------------------------------------------------------
    def vocab_topics(self) -> list[dict]:
        return self.vocab.topics()

    def vocab_list(self, topic=None, grade_level=None, q=None) -> list[dict]:
        return self.vocab.list(topic, grade_rank(grade_level) if grade_level else None, q)

    def vocab_get(self, word: str) -> dict:
        w = self.vocab.get(word)
        stories = []
        build = self.db.latest_build()
        if build:  # "seen in stories": retrieved passages that really contain the word
            pat = re.compile(rf"\b{re.escape(w['word'])}", re.I)
            r = self._retriever(build)
            for h in r.search(w["word"], k=10):
                doc = r.docs[h.chunk["doc_id"]]
                if doc["content_type"] == "reading" and pat.search(h.chunk["text"]):
                    stories.append(build_evidence(len(stories) + 1, h.score, h.chunk, doc, w["word"], build["build_id"]))
                if len(stories) == 3:
                    break
        return {**w, "related": self.vocab.related(w), "stories": stories}

    # ---- learning tasks: the static content database ------------------------------------------
    def import_content(self, payload: dict, approved: bool = False) -> dict:
        """Validate and store items (a single item, or a collection with an 'items' list)."""
        items = payload.get("items") if isinstance(payload, dict) and "items" in payload else [payload]
        if not isinstance(items, list) or not items:
            raise BadRequest("Provide an item, or a collection with a non-empty 'items' list.")
        report = {"added": [], "updated": [], "unchanged": [], "rejected": []}
        for it in items:
            errors = validate_item(it)
            if errors:
                report["rejected"].append({"item_id": it.get("item_id") if isinstance(it, dict) else None, "errors": errors})
                continue
            report[self.db.upsert_content_item(it, stable_hash(it), approved)].append(it["item_id"])
        return report

    def import_seed_content(self) -> dict | None:
        path = self.settings.content_path
        if not path.exists():
            return None
        report = self.import_content(json.loads(path.read_text(encoding="utf-8")),
                                     approved=bool(self.settings.content.get("seed_approved", False)))
        for bad in report["rejected"]:
            log.warning("Seed content item %s rejected: %s", bad["item_id"], bad["errors"])
        return report

    def list_tasks(self, grade_level: str | None = None, item_type: str | None = None) -> list[dict]:
        rows = self.db.list_content_items(approved=True, grade_level=grade_level, item_type=item_type, with_payload=True)
        return [summary(r["item"]) for r in rows]

    def _task_row(self, item_id: str) -> dict:
        row = self.db.get_content_item(item_id)
        if not row or not row["approved"]:  # unapproved content is invisible to learners
            raise NotFound(f"Task “{item_id}” was not found.")
        return row

    def get_task(self, item_id: str) -> dict:
        return public_task(self._task_row(item_id)["item"])

    def task_product(self, item_id: str) -> dict:
        """The finished product (it contains the answers, so it is only shown at the end of a task)."""
        return product_view(self._task_row(item_id)["item"])

    def check_task(self, item_id: str, unit_id: str, response) -> dict:
        if len(json.dumps(response)) > 600:
            raise BadRequest("That answer is too long.")
        item = self._task_row(item_id)["item"]
        unit = find_unit(item, unit_id)
        if unit is None:
            raise NotFound(f"Question “{unit_id}” was not found in task “{item_id}”.")
        res = check_unit(unit, response)
        message = compose_feedback(item["grade_level"], unit, res)
        self.db.add_task_attempt(item_id, unit_id, response, res["correct"], res["marks_awarded"])
        return {"item_id": item_id, "unit_id": unit_id, **res, "feedback": message}

    # ---- content administration (Library) ----------------------------------------------------
    def content_items(self) -> list[dict]:
        out = []
        for r in self.db.list_content_items(with_payload=True):
            it = r.pop("item")
            out.append({**r, "n_activities": len(it["activities"]), "total_marks": total_marks(it),
                        "errors": validate_item(it)})
        return out

    def set_content_approved(self, item_id: str, approved: bool) -> dict:
        if not self.db.set_content_approved(item_id, approved):
            raise NotFound(f"Task “{item_id}” was not found.")
        return next(i for i in self.content_items() if i["item_id"] == item_id)
