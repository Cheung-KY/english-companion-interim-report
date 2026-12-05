from __future__ import annotations

from dataclasses import dataclass

from app.core.text import grade_rank


@dataclass
class Hit:
    chunk: dict
    score: float


class Retriever:
    """Embeds the query, searches the index and joins chunk rows. `chunks` must be ordered by faiss_row."""

    def __init__(self, embedder, index, chunks: list[dict], docs: dict[str, dict]):
        self.embedder, self.index, self.chunks, self.docs = embedder, index, chunks, docs

    def search(self, query: str, k: int = 5, grade_level: str | None = None) -> list[Hit]:
        n = self.index.ntotal
        if n == 0:
            return []
        limit = n if grade_level else min(n, k)  # grade filter is a post-filter, so look at everything
        scores, ids = self.index.search(self.embedder.encode([query]), limit)
        hits: list[Hit] = []
        for score, i in zip(scores[0], ids[0]):
            if i < 0:
                continue
            chunk = self.chunks[int(i)]
            doc = self.docs[chunk["doc_id"]]
            if grade_level and grade_rank(doc["grade_level"]) > grade_rank(grade_level):
                continue  # never show material above the learner's grade
            hits.append(Hit(chunk, float(score)))
            if len(hits) == k:
                break
        return hits
