import random
import unittest

from app.ingestion.chunking import FixedChunker, ParagraphChunker, SentenceChunker, make_chunker
from app.ingestion.normalize import normalize_text
from app.core.errors import BadRequest

TEXT = normalize_text("I have a cat. Her name is Mimi. Mimi is small and white.\n\nEvery morning, Mimi drinks milk. "
                      "Then she sleeps on my bed. After school, I play with her! Do you like cats? Yes, I do.")


class ChunkingTests(unittest.TestCase):
    def chunkers(self):
        return [SentenceChunker(60, 1), SentenceChunker(60, 0), ParagraphChunker(70), FixedChunker(50, 10)]

    def test_offsets_reproduce_text(self):
        for ch in self.chunkers():
            for s in ch.chunk(TEXT):
                self.assertEqual(s.text, TEXT[s.start:s.end])
                self.assertTrue(s.text.strip())

    def test_ordinals_sequential_and_deterministic(self):
        for ch in self.chunkers():
            a, b = ch.chunk(TEXT), ch.chunk(TEXT)
            self.assertEqual(a, b)
            self.assertEqual([s.ordinal for s in a], list(range(len(a))))

    def test_every_character_of_content_is_covered(self):
        for ch in self.chunkers():
            covered = set()
            for s in ch.chunk(TEXT):
                covered.update(range(s.start, s.end))
            missing = [i for i, c in enumerate(TEXT) if not c.isspace() and i not in covered]
            self.assertEqual(missing, [], type(ch).__name__)

    def test_size_limit_respected_for_short_sentences(self):
        for s in SentenceChunker(60, 1).chunk(TEXT):
            self.assertLessEqual(len(s.text), 60)

    def test_sentence_overlap(self):
        spans = SentenceChunker(60, 1).chunk(TEXT)
        self.assertTrue(any(a.end > b.start for a, b in zip(spans, spans[1:])))

    def test_edge_cases(self):
        for ch in self.chunkers():
            self.assertEqual(ch.chunk(""), [])
        self.assertEqual(len(SentenceChunker(10, 1).chunk("A very long single sentence without a stop")), 1)

    def test_random_text_invariants(self):
        rng = random.Random(0)
        words = "cat dog run jump big small the a and happy school book".split()
        for _ in range(30):
            text = normalize_text(" ".join(rng.choice(words) + rng.choice(["", ".", ",", "!"]) for _ in range(rng.randint(1, 80))))
            for ch in self.chunkers():
                for s in ch.chunk(text):
                    self.assertEqual(s.text, text[s.start:s.end])

    def test_factory(self):
        self.assertIsInstance(make_chunker({"strategy": "fixed", "max_chars": 100, "overlap_chars": 10}), FixedChunker)
        with self.assertRaises(BadRequest):
            make_chunker({"strategy": "nope"})
        with self.assertRaises(BadRequest):
            FixedChunker(10, 10)
