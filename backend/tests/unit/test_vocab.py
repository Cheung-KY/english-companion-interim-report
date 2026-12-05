import random
import re
import unittest

from app.core.config import load_settings
from app.core.errors import NotFound
from app.vocabulary.store import VocabStore

VOCAB = VocabStore(load_settings().vocab_path)


class VocabTests(unittest.TestCase):
    def test_lookup_and_filters(self):
        self.assertEqual(VOCAB.get("Cat")["emoji"], "🐱")
        with self.assertRaises(NotFound):
            VOCAB.get("zebra")
        self.assertTrue(all(w["topic"] == "animals" for w in VOCAB.list(topic="animals")))
        self.assertTrue(all(w["grade_level"] in ("P1", "P2") for w in VOCAB.list(max_grade=2)))
        self.assertEqual(sum(t["count"] for t in VOCAB.topics()), len(VOCAB.words))

    def test_distractors(self):
        d = VOCAB.distractors(VOCAB.get("cat"), 3, random.Random(0))
        self.assertEqual(len(set(d)), 3)
        self.assertNotIn("cat", d)

    def test_data_quality(self):
        for w in VOCAB.words:
            self.assertFalse(re.search(rf"\b{w['word']}\b", w["definition"], re.I), w["word"])
            self.assertTrue(any(re.search(rf"\b{w['word']}\b", e, re.I) for e in w["examples"]), w["word"])
