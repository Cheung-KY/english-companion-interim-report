import tempfile
import unittest
from pathlib import Path

import numpy as np

from app.retrieval.embedding import HashingEmbedder
from app.retrieval.evidence import highlight_ranges
from app.retrieval.index import NumpyIndex, load_index, new_index


class EmbeddingTests(unittest.TestCase):
    def test_shape_norm_determinism(self):
        e = HashingEmbedder(128)
        a = e.encode(["The cat drinks milk.", "I play football."])
        self.assertEqual(a.shape, (2, 128))
        np.testing.assert_allclose(np.linalg.norm(a, axis=1), 1.0, atol=1e-5)
        np.testing.assert_array_equal(a, HashingEmbedder(128).encode(["The cat drinks milk.", "I play football."]))

    def test_similar_beats_dissimilar_and_tolerates_typos(self):
        e = HashingEmbedder(512)
        q, near, far, typo = e.encode(["cat milk", "My cat drinks a bowl of milk.", "The bus goes to the zoo.", "my kat milk"])
        self.assertGreater(float(q @ near), float(q @ far))
        self.assertGreater(float(q @ typo), 0.3)


class IndexTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(0)
        v = rng.normal(size=(20, 16)).astype("float32")
        self.v = v / np.linalg.norm(v, axis=1, keepdims=True)

    def test_self_retrieval_and_padding(self):
        idx = new_index(16)
        idx.add(self.v)
        scores, ids = idx.search(self.v[:3], 5)
        self.assertEqual(list(ids[:, 0]), [0, 1, 2])
        self.assertTrue(np.all(np.diff(scores, axis=1) <= 1e-6))
        _, ids = idx.search(self.v[:1], 50)  # k > ntotal pads with -1 (FAISS convention)
        self.assertEqual(ids.shape, (1, 50))
        self.assertEqual(int((ids[0] >= 0).sum()), 20)

    def test_save_load_roundtrip(self):
        idx = new_index(16)
        idx.add(self.v)
        with tempfile.TemporaryDirectory() as d:
            idx.save(Path(d))
            back = load_index(Path(d))
            self.assertEqual(back.ntotal, 20)
            np.testing.assert_array_equal(back.search(self.v[:2], 3)[1], idx.search(self.v[:2], 3)[1])

    def test_numpy_index_works_without_faiss(self):
        idx = NumpyIndex(16)
        idx.add(self.v)
        self.assertEqual(idx.search(self.v[5:6], 1)[1][0][0], 5)


class EvidenceTests(unittest.TestCase):
    def test_highlight_matches_inflections_not_stopwords(self):
        text = "The cats play. A cat is on the box."
        marks = [text[a:b] for a, b in highlight_ranges(text, "what does the cat do")]
        self.assertEqual(marks, ["cats", "cat"])
        self.assertEqual(highlight_ranges(text, "what is the"), [])
