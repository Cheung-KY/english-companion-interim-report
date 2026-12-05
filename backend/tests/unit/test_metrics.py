import unittest

from app.evaluation.metrics import chunk_grade, hits, ndcg_at_k, recall_at_k, reciprocal_rank


def c(doc, s, e):
    return {"doc_id": doc, "start_char": s, "end_char": e}


class MetricTests(unittest.TestCase):
    """Worked example from the design: gold = g1 (grade 2) and g2 (grade 1); top-3 chunks have grades [0, 2, 1]."""

    def setUp(self):
        self.gold = [{**c("d", 100, 140), "grade": 2}, {**c("d", 300, 340), "grade": 1}]
        self.ranked = [c("d", 0, 50), c("d", 90, 150), c("d", 290, 350)]
        self.all = self.ranked + [c("d", 500, 550)]

    def test_hits_rule(self):
        self.assertTrue(hits(c("d", 90, 150), self.gold[0]))
        self.assertFalse(hits(c("x", 90, 150), self.gold[0]))           # different document
        self.assertFalse(hits(c("d", 130, 400), self.gold[0]))          # overlaps < 50% of the shorter span
        self.assertEqual([chunk_grade(x, self.gold) for x in self.ranked], [0, 2, 1])

    def test_recall(self):
        self.assertEqual(recall_at_k(self.ranked, self.gold, 1), 0.0)
        self.assertEqual(recall_at_k(self.ranked, self.gold, 2), 0.5)
        self.assertEqual(recall_at_k(self.ranked, self.gold, 3), 1.0)

    def test_recall_counts_a_span_once(self):
        dup = [c("d", 95, 145), c("d", 100, 140)]
        self.assertEqual(recall_at_k(dup, self.gold, 2), 0.5)

    def test_mrr(self):
        self.assertEqual(reciprocal_rank(self.ranked, self.gold, 3), 0.5)
        self.assertEqual(reciprocal_rank(self.ranked[:1], self.gold, 3), 0.0)

    def test_ndcg_worked_example(self):
        self.assertAlmostEqual(ndcg_at_k(self.ranked, self.gold, self.all, 3), 0.659, places=3)

    def test_unreachable_query_scores_zero(self):
        self.assertEqual(ndcg_at_k(self.ranked, [{**c("zzz", 0, 10), "grade": 2}], self.all, 3), 0.0)
