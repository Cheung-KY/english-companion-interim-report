"""Evidence presentation: deterministic term highlighting and context windows (no LLM)."""
from __future__ import annotations

import re

from app.core.text import STOPWORDS, stem

_WORD = re.compile(r"[A-Za-z0-9']+")


def highlight_ranges(text: str, query: str) -> list[list[int]]:
    """Character ranges (start, end) of words in `text` that match a content word of `query`."""
    wanted = {stem(m.group()) for m in _WORD.finditer(query) if m.group().lower() not in STOPWORDS}
    if not wanted:
        return []
    return [[m.start(), m.end()] for m in _WORD.finditer(text) if stem(m.group()) in wanted]


def context_window(text: str, start: int, end: int, chars: int) -> dict:
    lo, hi = max(0, start - chars), min(len(text), end + chars)
    return {"text": text[lo:hi], "offset": lo, "chunk_start": start - lo, "chunk_end": end - lo}


def build_evidence(rank: int, score: float, chunk: dict, doc: dict, query: str, build_id: str) -> dict:
    return {
        "rank": rank, "score": round(float(score), 4), "chunk_id": chunk["chunk_id"], "build_id": build_id,
        "doc_id": chunk["doc_id"], "doc_title": doc["title"], "grade_level": doc["grade_level"],
        "content_type": doc["content_type"], "start_char": chunk["start_char"], "end_char": chunk["end_char"],
        "text": chunk["text"], "highlights": highlight_ranges(chunk["text"], query),
    }
