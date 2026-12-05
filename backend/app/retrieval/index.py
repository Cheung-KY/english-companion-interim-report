"""Vector indexes over L2-normalised vectors (inner product == cosine). Exact search, so results are
deterministic. FAISS is used when installed; a NumPy implementation keeps the code runnable and testable."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from app.core.errors import AppError


class NumpyIndex:
    backend = "numpy"

    def __init__(self, dim: int, vectors: np.ndarray | None = None):
        self.dim = dim
        self.vectors = vectors if vectors is not None else np.zeros((0, dim), dtype=np.float32)

    @property
    def ntotal(self) -> int:
        return int(self.vectors.shape[0])

    def add(self, vectors: np.ndarray) -> None:
        self.vectors = np.vstack([self.vectors, np.asarray(vectors, dtype=np.float32)])

    def search(self, queries: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
        q = np.asarray(queries, dtype=np.float32)
        scores = q @ self.vectors.T
        order = np.argsort(-scores, axis=1, kind="stable")[:, :k]
        top = np.take_along_axis(scores, order, axis=1)
        if order.shape[1] < k:  # pad like FAISS does
            pad = k - order.shape[1]
            order = np.pad(order, ((0, 0), (0, pad)), constant_values=-1)
            top = np.pad(top, ((0, 0), (0, pad)), constant_values=-1.0)
        return top.astype(np.float32), order.astype(np.int64)

    def save(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        np.save(directory / "vectors.npy", self.vectors)

    @classmethod
    def load(cls, directory: Path) -> "NumpyIndex":
        vecs = np.load(directory / "vectors.npy")
        return cls(vecs.shape[1], vecs)


class FaissIndex:
    backend = "faiss"

    def __init__(self, dim: int, index=None):
        import faiss

        self._faiss = faiss
        self.dim = dim
        self.index = index if index is not None else faiss.IndexFlatIP(dim)

    @property
    def ntotal(self) -> int:
        return int(self.index.ntotal)

    def add(self, vectors: np.ndarray) -> None:
        self.index.add(np.ascontiguousarray(vectors, dtype=np.float32))

    def search(self, queries: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
        return self.index.search(np.ascontiguousarray(queries, dtype=np.float32), k)

    def save(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        self._faiss.write_index(self.index, str(directory / "index.faiss"))

    @classmethod
    def load(cls, directory: Path) -> "FaissIndex":
        import faiss

        idx = faiss.read_index(str(directory / "index.faiss"))
        return cls(idx.d, idx)


def new_index(dim: int, prefer: str = "faiss"):
    if prefer == "faiss":
        try:
            return FaissIndex(dim)
        except ImportError:
            pass
    return NumpyIndex(dim)


def load_index(directory: Path):
    if (directory / "index.faiss").exists():
        try:
            return FaissIndex.load(directory)
        except ImportError as exc:
            raise AppError("This index was built with FAISS, but faiss is not installed.") from exc
    if (directory / "vectors.npy").exists():
        return NumpyIndex.load(directory)
    raise AppError(f"No index files found in {directory}")
