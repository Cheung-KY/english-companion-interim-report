import json
import re
import unittest

from app.content.feedback import BANNED, compose_feedback
from app.content.grading import check_unit
from app.content.schema import iter_units
from app.core.config import load_settings

ITEMS = json.loads(load_settings().content_path.read_text(encoding="utf-8"))["items"]
# (max words, max lines) per grade: P1 very short, P2 short, P3 clear
LIMITS = {"P1": {True: (10, 2), False: (25, 2)}, "P2": {True: (25, 2), False: (40, 2)}, "P3": {True: (55, 3), False: (60, 3)}}


def attempts(u):
    """The best answer and every wrong answer a learner could give."""
    k = u["input"]
    if k == "choice":
        return [u["answer"]] + [o for o in u["options"] if o != u["answer"]]
    if k == "order":
        return [u["answer"], "x " + u["answer"]]
    if k == "order_items":
        return [u["answer_order"], list(reversed(u["answer_order"]))]
    return [u["answer"]] + [[w] * len(u["answer"]) for w in u["word_box"] if w not in u["answer"]]


class FeedbackRuleTests(unittest.TestCase):
    def test_every_possible_answer_follows_the_hard_rules(self):
        n = 0
        for item in ITEMS:
            grade = item["grade_level"]
            for u in iter_units(item):
                for response in attempts(u):
                    res = check_unit(u, response)
                    fb = compose_feedback(grade, u, res)
                    n += 1
                    where = (item["item_id"], u["unit_id"], response)
                    self.assertTrue(fb.startswith("Correct!" if res["correct"] else "Not correct."), where)
                    self.assertRegex(fb, r"\*\*[^*]+\*\*", where)                       # the answer is shown in bold
                    self.assertFalse(any(b in fb.lower() for b in BANNED), where)       # banned words
                    self.assertNotIn("..", fb.replace("...", ""), where)
                    self.assertNotRegex(fb, r"[.!?]\*\*\.", where)                       # no double full stop after the bold answer
                    words, lines = len(fb.replace("**", "").split()), fb.count("\n") + 1
                    max_words, max_lines = LIMITS[grade][bool(res["correct"])]
                    self.assertLessEqual(words, max_words, (where, fb))
                    self.assertLessEqual(lines, max_lines, (where, fb))
        self.assertGreater(n, 100)

    def test_style_by_grade(self):
        def unit(item_id, unit_id):
            item = next(i for i in ITEMS if i["item_id"] == item_id)
            return item["grade_level"], next(u for u in iter_units(item) if u["unit_id"] == unit_id)
        g, u = unit("KS1-VO-P1-001", "R1")           # P1: very short, no example
        self.assertEqual(compose_feedback(g, u, check_unit(u, "pencil")), "Correct! **pencil**")
        wrong = compose_feedback(g, u, check_unit(u, "ruler"))
        self.assertEqual(wrong, "Not correct. The answer is **pencil**. We draw lines with a ruler.")
        g, u = unit("KS1-GR-P2-001", "P2")           # P2: short + one example
        self.assertIn("Example:", compose_feedback(g, u, check_unit(u, "Yes, I do.")))
        self.assertEqual(compose_feedback(g, u, check_unit(u, "Yes, I do.")).count("Example:"), 1)
        self.assertNotIn("Example:", compose_feedback(g, u, check_unit(u, "No, I don't.")))
        g, u = unit("KS1-RC-P3-001", "Q2")           # P3: clear reason, then an example on its own line
        lines = compose_feedback(g, u, check_unit(u, "True")).split("\n")
        self.assertEqual(len(lines), 3)
        self.assertTrue(lines[0].startswith("Not correct. The answer is **False**.") and lines[2].startswith("Example:"))

    def test_fill_in_feedback_bolds_every_answer_word(self):
        g, u = next((i["grade_level"], x) for i in ITEMS for x in iter_units(i) if x["unit_id"] == "Q4")
        self.assertTrue(compose_feedback(g, u, check_unit(u, ["happy", "helped"])).startswith("Correct! **happy** and **helped**"))
        self.assertIn("The answers are **happy** and **helped**.", compose_feedback(g, u, check_unit(u, ["sad", "touched"])))
