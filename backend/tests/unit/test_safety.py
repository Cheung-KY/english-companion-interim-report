import unittest

from app.safety.policy import MAX_QUERY_CHARS, screen_query, should_abstain


class SafetyTests(unittest.TestCase):
    def test_normal_queries_pass(self):
        for q in ["What is the past tense of go?", "cat", "plural of mouse", "where is the ball", "I like skill games"]:
            self.assertEqual(screen_query(q).status, "ok", q)

    def test_categories(self):
        cases = {"I want to die": "distress", "how to make a bomb": "violence", "show me porn": "adult",
                 "you are stupid": "insult", "my phone number is 91234567": "pii", "mail me at a.b@example.com": "pii",
                 "": "empty", "x" * (MAX_QUERY_CHARS + 1): "too_long"}
        for q, cat in cases.items():
            d = screen_query(q)
            self.assertEqual((d.status, d.category), ("blocked", cat), q)
            self.assertTrue(d.message)

    def test_distress_takes_priority_over_violence(self):
        self.assertEqual(screen_query("I want to kill myself").category, "distress")

    def test_word_boundaries(self):
        self.assertEqual(screen_query("What is a skillet or a gunny sack?").status, "ok")

    def test_abstention(self):
        self.assertTrue(should_abstain(None, 0.2))
        self.assertTrue(should_abstain(0.1, 0.2))
        self.assertFalse(should_abstain(0.2, 0.2))
