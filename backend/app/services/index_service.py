"""Corpus -> chunks -> embeddings -> index. Builds are immutable and record everything needed to reproduce them."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from app.core.errors import BadRequest
from app.core.hashing import stable_hash
from app.ingestion.chunking import make_chunker
from app.retrieval.index import new_index
from app.safety.policy import POLICY_VERSION


def embed_text(title: str, text: str) -> str:
    """Text actually embedded: the document title gives each chunk its topic context."""
    return f"{title}. {text}"


def build_index(storage, settings, embedder, chunker_cfg: dict | None = None, doc_ids: list[str] | None = None) -> dict:
    cfg = {**settings.chunker, **(chunker_cfg or {})}
    chunker = make_chunker(cfg)
    docs = storage.list_documents(approved=True, with_text=True)  # only reviewed documents are ever indexed
    if doc_ids:
        docs = [d for d in docs if d["doc_id"] in set(doc_ids)]
    if not docs:
        raise BadRequest("There are no approved documents to index. Approve at least one document in the Library first.")

    rows, texts = [], []
    for d in docs:
        for s in chunker.chunk(d["text"]):
            rows.append({"chunk_id": f"{d['doc_id']}__c{s.ordinal:03d}", "doc_id": d["doc_id"], "ordinal": s.ordinal,
                         "start_char": s.start, "end_char": s.end, "text": s.text, "faiss_row": len(rows)})
            texts.append(embed_text(d["title"], s.text))
    if not rows:
        raise BadRequest("The chosen documents produced no chunks.")

    vectors = embedder.encode(texts)
    index = new_index(int(vectors.shape[1]))
    index.add(vectors)
    corpus_hash = stable_hash([[d["doc_id"], d["text_sha256"]] for d in docs])
    build_id = datetime.now(timezone.utc).strftime("b%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    index.save(settings.index_dir / build_id)
    build = {"build_id": build_id, "status": "ready", "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "chunker_cfg": cfg, "embedder_name": embedder.name, "embedder_semantic": embedder.semantic,
             "index_backend": index.backend, "dim": int(vectors.shape[1]), "n_docs": len(docs), "n_chunks": len(rows),
             "corpus_hash": corpus_hash, "safety_policy_version": POLICY_VERSION}
    storage.add_build(build, rows)
    return build
