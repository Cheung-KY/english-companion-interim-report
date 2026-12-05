"""Chunking strategies. Pure functions: text in, spans out. Invariant: span.text == text[start:end]."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

from app.core.errors import BadRequest


@dataclass(frozen=True)
class Span:
    ordinal: int
    start: int
    end: int
    text: str


class Chunker(Protocol):
    def chunk(self, text: str) -> list[Span]: ...


_SENT = re.compile(r'\S[^\n]*?(?:[.!?]+["\')\]]*(?=\s|$)|$)', re.M)


def sentence_spans(text: str) -> list[tuple[int, int]]:
    return [(m.start(), m.end()) for m in _SENT.finditer(text) if text[m.start():m.end()].strip()]


def _paragraph_spans(text: str) -> list[tuple[int, int]]:
    spans, pos = [], 0
    for m in re.finditer(r"\n[ \t]*\n+", text):
        spans.append((pos, m.start()))
        pos = m.end()
    spans.append((pos, len(text)))
    return [(s, e) for s, e in spans if text[s:e].strip()]


def _to_spans(text: str, ranges: list[tuple[int, int]]) -> list[Span]:
    return [Span(i, s, e, text[s:e]) for i, (s, e) in enumerate(ranges)]


class SentenceChunker:
    """Groups whole sentences up to max_chars, repeating `overlap_sentences` between chunks."""

    def __init__(self, max_chars: int = 400, overlap_sentences: int = 1):
        self.max_chars, self.overlap = max_chars, overlap_sentences

    def ranges(self, text: str) -> list[tuple[int, int]]:
        sents, out, i = sentence_spans(text), [], 0
        while i < len(sents):
            j = i
            while j + 1 < len(sents) and sents[j + 1][1] - sents[i][0] <= self.max_chars:
                j += 1
            out.append((sents[i][0], sents[j][1]))
            if j + 1 >= len(sents):
                break
            i = max(i + 1, j + 1 - self.overlap)
        return out

    def chunk(self, text: str) -> list[Span]:
        return _to_spans(text, self.ranges(text))


class ParagraphChunker:
    """Merges short paragraphs up to max_chars; splits over-long paragraphs by sentence."""

    def __init__(self, max_chars: int = 400):
        self.max_chars = max_chars

    def chunk(self, text: str) -> list[Span]:
        out, cur = [], None
        for s, e in _paragraph_spans(text):
            if e - s > self.max_chars:
                if cur:
                    out.append(cur)
                    cur = None
                sub = SentenceChunker(self.max_chars, 0).ranges(text[s:e])
                out.extend((s + a, s + b) for a, b in sub)
            elif cur and e - cur[0] <= self.max_chars:
                cur = (cur[0], e)
            else:
                if cur:
                    out.append(cur)
                cur = (s, e)
        if cur:
            out.append(cur)
        return _to_spans(text, out)


class FixedChunker:
    """Fixed character windows, snapped to word boundaries, with character overlap."""

    def __init__(self, max_chars: int = 400, overlap_chars: int = 50):
        if overlap_chars >= max_chars:
            raise BadRequest("overlap_chars must be smaller than max_chars")
        self.max_chars, self.overlap = max_chars, overlap_chars

    def chunk(self, text: str) -> list[Span]:
        n, start, out = len(text), 0, []
        while start < n:
            end = min(n, start + self.max_chars)
            if end < n:
                k = text.rfind(" ", start, end)
                if k > start + self.max_chars // 2:
                    end = k
            s, e = start, end
            while s < e and text[s].isspace():
                s += 1
            while e > s and text[e - 1].isspace():
                e -= 1
            if e > s:
                out.append((s, e))
            if end >= n:
                break
            nxt = max(end - self.overlap, start + 1)
            while nxt < end and not text[nxt - 1].isspace():
                nxt += 1
            start = max(nxt, start + 1)
        return _to_spans(text, out)


def make_chunker(cfg: dict) -> Chunker:
    strategy = cfg.get("strategy", "sentence")
    max_chars = int(cfg.get("max_chars", 400))
    if strategy == "sentence":
        return SentenceChunker(max_chars, int(cfg.get("overlap_sentences", 1)))
    if strategy == "paragraph":
        return ParagraphChunker(max_chars)
    if strategy == "fixed":
        return FixedChunker(max_chars, int(cfg.get("overlap_chars", 50)))
    raise BadRequest(f"Unknown chunking strategy: {strategy}")
