"""Embedders. `get_embedder` prefers sentence-transformers and falls back to a deterministic hashing
embedder when the model is unavailable (e.g. offline). The build record stores which one was used."""
from __future__ import annotations

import logging
import math
import zlib
from collections import Counter
from typing import Protocol

import numpy as np

from app.core.text import STOPWORDS, stem, tokenize

log = logging.getLogger(__name__)


class Embedder(Protocol):
    name: str
    dim: int
    semantic: bool

    def encode(self, texts: list[str]) -> np.ndarray: ...


class HashingEmbedder:
    """Offline fallback: signed feature hashing of word stems, bigrams and character trigrams.
    Deterministic and tolerant of small spelling mistakes, but NOT semantic (no synonyms)."""

    semantic = False

    def __init__(self, dim: int = 512):
        self.dim = dim
        self.name = f"hashing-v1-{dim}"

    def _features(self, text: str) -> Counter:
        feats: Counter = Counter()
        toks = tokenize(text)
        content = [t for t in toks if t not in STOPWORDS]
        for w in content:
            feats["w:" + stem(w)] += 1.0
            padded = f"<{w}>"
            for i in range(len(padded) - 2):
                feats["c:" + padded[i:i + 3]] += 0.3
        for a, b in zip(content, content[1:]):
            feats[f"b:{stem(a)}_{stem(b)}"] += 0.5
        return feats

    def encode(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for r, text in enumerate(texts):
            for feat, val in self._features(text).items():
                h = zlib.crc32(feat.encode("utf-8"))
                out[r, h % self.dim] += (1.0 if (h >> 16) & 1 else -1.0) * (1.0 + math.log(val + 1e-9) if val >= 1 else val)
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return (out / norms).astype(np.float32)

class SentenceTransformerEmbedder:
    semantic = True

    def __init__(self, model_name: str):
        from sentence_transformers import SentenceTransformer  # lazy: heavy import

        self.model = SentenceTransformer(model_name)
        self.name = model_name
        get_dimension = getattr(self.model, "get_embedding_dimension", None)
        if get_dimension is None:
            get_dimension = self.model.get_sentence_embedding_dimension
        self.dim = int(get_dimension())

    def encode(self, texts: list[str]) -> np.ndarray:
        vecs = self.model.encode(texts, normalize_embeddings=True, convert_to_numpy=True,
                                 batch_size=32, show_progress_bar=False)
        return np.asarray(vecs, dtype=np.float32)


def get_embedder(cfg: dict) -> Embedder:
    backend = cfg.get("backend", "auto")
    if backend == "hashing":
        return HashingEmbedder(int(cfg.get("hashing_dim", 512)))
    try:
        return SentenceTransformerEmbedder(cfg.get("model", "sentence-transformers/all-MiniLM-L6-v2"))
    except Exception as exc:  # missing package, no network, model not cached ...
        if backend == "sentence-transformers":
            raise
        log.warning("sentence-transformers unavailable (%s); using the hashing fallback embedder.", exc)
        return HashingEmbedder(int(cfg.get("hashing_dim", 512)))
