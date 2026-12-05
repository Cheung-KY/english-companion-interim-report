"""Retrieval metrics (pure functions). Gold evidence is annotated as document spans; a chunk "hits" a
span when they share a document and overlap >= tau * min(len(chunk), len(span)).
Chunks/spans are dicts with doc_id, start_char, end_char (+ grade for gold spans)."""
from __future__ import annotations

import math


def overlap(a_start: int, a_end: int, b_start: int, b_end: int) -> int:
    return max(0, min(a_end, b_end) - max(a_start, b_start))


def hits(chunk: dict, span: dict, tau: float = 0.5) -> bool:
    if chunk["doc_id"] != span["doc_id"]:
        return False
    shorter = min(chunk["end_char"] - chunk["start_char"], span["end_char"] - span["start_char"])
    return shorter > 0 and overlap(chunk["start_char"], chunk["end_char"], span["start_char"], span["end_char"]) >= tau * shorter


def chunk_grade(chunk: dict, gold: list[dict], tau: float = 0.5) -> int:
    return max((g.get("grade", 1) for g in gold if hits(chunk, g, tau)), default=0)


def recall_at_k(ranked: list[dict], gold: list[dict], k: int, tau: float = 0.5) -> float:
    """Fraction of gold spans hit by at least one of the top-k chunks."""
    covered = {j for c in ranked[:k] for j, g in enumerate(gold) if hits(c, g, tau)}
    return len(covered) / len(gold) if gold else 0.0


def reciprocal_rank(ranked: list[dict], gold: list[dict], k: int = 10, tau: float = 0.5) -> float:
    for i, c in enumerate(ranked[:k], start=1):
        if chunk_grade(c, gold, tau) > 0:
            return 1.0 / i
    return 0.0


def dcg(grades: list[int]) -> float:
    return sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(grades))


def ndcg_at_k(ranked: list[dict], gold: list[dict], all_chunks: list[dict], k: int, tau: float = 0.5) -> float:
    """IDCG uses every chunk in the build with grade > 0; 0.0 when no chunk can hit the gold (unreachable)."""
    got = dcg([chunk_grade(c, gold, tau) for c in ranked[:k]])
    ideal = dcg(sorted((chunk_grade(c, gold, tau) for c in all_chunks), reverse=True)[:k])
    return got / ideal if ideal > 0 else 0.0


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0
