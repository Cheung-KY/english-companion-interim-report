import copy
import json
import unittest

from app.content.schema import iter_units, validate_item
from app.content.views import public_task
from app.core.config import load_settings

ITEMS = {i["item_id"]: i for i in json.loads(load_settings().content_path.read_text(encoding="utf-8"))["items"]}
P1, P2, P3 = ITEMS["KS1-VO-P1-001"], ITEMS["KS1-VO-P2-001"], ITEMS["KS1-VO-P3-001"]


def words(item):
    return next(a for a in item["activities"] if a["kind"] == "read")["display"]


def activity(item, style):
    return next(a for a in item["activities"] if a.get("style") == style)


class VocabularyGradeRulesTests(unittest.TestCase):
    def test_p1_set(self):
        d = words(P1)
        self.assertTrue(4 <= len(d["words"]) <= 6)
        self.assertEqual(d["per_page"], 1)                      # one word at a time
        for w in d["words"]:
            self.assertEqual(len(w["example_sentences"]), 1)    # word + ONE short sentence + picture
            self.assertTrue(4 <= len(w["example_sentences"][0].split()) <= 6)
            self.assertNotIn("definition", w)
            self.assertTrue(w["picture"]["image"] and w["picture"]["alt"])
        self.assertEqual({a["style"] for a in P1["activities"] if a["kind"] == "questions"}, {"picture_matching", "riddle", "click_to_choose"})

    def test_p2_set(self):
        d = words(P2)
        self.assertTrue(6 <= len(d["words"]) <= 8)
        self.assertIn(d["per_page"], (2, 3))                    # two or three words at a time
        for w in d["words"]:
            self.assertIn(len(w["example_sentences"]), (1, 2))
            self.assertTrue(all(6 <= len(s.split()) <= 8 for s in w["example_sentences"]), w["word"])
            self.assertNotIn("definition", w)
            self.assertTrue(w["picture"]["image"])
        self.assertEqual({a["style"] for a in P2["activities"] if a["kind"] == "questions"}, {"picture_matching", "riddle", "word_sentence_matching"})

    def test_p3_set(self):
        d = words(P3)
        self.assertTrue(8 <= len(d["words"]) <= 10)
        self.assertLessEqual(d["per_page"], 5)                  # a small group at a time
        for w in d["words"]:
            self.assertTrue(w["definition"] and w["word"] not in w["definition"])
            self.assertEqual(len(w["example_sentences"]), 2)    # word + definition + TWO examples + picture
            self.assertTrue(w["picture"]["image"])
        self.assertEqual({a["style"] for a in P3["activities"] if a["kind"] == "questions"}, {"matching", "riddle", "correct_sentence", "word_box"})
        self.assertTrue(all(u["input"] == "fill_blanks" and len(u["word_box"]) > len(u["answer"]) for u in activity(P3, "word_box")["units"]))

    def test_picture_options_and_pictures_in_questions(self):
        for item in (P1, P2):
            for u in activity(item, "picture_matching")["units"]:
                self.assertTrue(u["picture_options"] and set(u["option_media"]) == set(u["options"]))
        self.assertTrue(all(u["picture"]["alt"] for u in activity(P1, "click_to_choose")["units"]))

    def test_activities_are_short(self):
        for item, limit in ((P1, 6), (P2, 6), (P3, 5)):
            for a in item["activities"]:
                if a["kind"] == "questions":
                    self.assertLessEqual(len(a["units"]), limit, (item["item_id"], a["activity_id"]))

    def test_public_view_has_pictures_and_no_answers(self):
        pub = public_task(P1)
        unit = next(u for a in pub["activities"] for u in a.get("units", []) if u["unit_id"] == "M1")
        self.assertIn("option_media", unit)
        self.assertNotIn("answer", unit)


class VocabularyRuleValidationTests(unittest.TestCase):
    def errs(self, item, fn):
        it = copy.deepcopy(item)
        fn(it)
        return validate_item(it)

    def test_set_size_per_grade(self):
        self.assertTrue(any("4 to 6 words" in e for e in self.errs(P1, lambda i: words(i)["words"].extend(copy.deepcopy(words(i)["words"][:1] * 2)))))
        self.assertTrue(any("6 to 8 words" in e for e in self.errs(P2, lambda i: [words(i)["words"].pop() for _ in range(3)])))
        self.assertTrue(any("8 to 10 words" in e for e in self.errs(P3, lambda i: words(i)["words"].pop())))

    def test_words_shown_at_a_time(self):
        self.assertTrue(any("1 to 1 word" in e for e in self.errs(P1, lambda i: words(i).update(per_page=2))))
        self.assertTrue(any("2 to 3 word" in e for e in self.errs(P2, lambda i: words(i).update(per_page=5))))

    def test_sentence_rules(self):
        def long_sentence(i): words(i)["words"][0]["example_sentences"] = ["This sentence has far too many words in it."]
        def two_sentences(i): words(i)["words"][0]["example_sentences"].append("I like it a lot.")
        def one_sentence_p3(i): words(i)["words"][0]["example_sentences"].pop()
        self.assertTrue(any("allowed 4 to 6" in e for e in self.errs(P1, long_sentence)))
        self.assertTrue(any("1 to 1 sentence" in e for e in self.errs(P1, two_sentences)))
        self.assertTrue(any("2 to 2 sentence" in e for e in self.errs(P3, one_sentence_p3)))

    def test_definitions_only_for_p3(self):
        self.assertTrue(any("no definition" in e for e in self.errs(P1, lambda i: words(i)["words"][0].update(definition="a thing"))))
        self.assertTrue(any("need a simple definition" in e for e in self.errs(P3, lambda i: words(i)["words"][0].pop("definition"))))
        self.assertTrue(any("must not contain the word" in e for e in self.errs(P3, lambda i: words(i)["words"][0].update(definition="an elephant is big"))))

    def test_real_picture_slot_required(self):
        self.assertTrue(any("picture" in e for e in self.errs(P1, lambda i: words(i)["words"][0].pop("picture"))))
        self.assertTrue(any("picture" in e for e in self.errs(P2, lambda i: words(i)["words"][0]["picture"].pop("image"))))

    def test_activity_types_by_grade(self):
        def wrong_style(i): activity(i, "riddle").update(style="matching")
        self.assertTrue(any("not allowed for P1" in e for e in self.errs(P1, wrong_style)))
        self.assertTrue(any("not allowed for P2" in e for e in self.errs(P2, lambda i: activity(i, "riddle").update(style="word_box"))))
        self.assertTrue(any("not allowed for P3" in e for e in self.errs(P3, lambda i: activity(i, "riddle").update(style="picture_matching"))))

    def test_short_activities(self):
        def too_long(i):
            a = activity(i, "picture_matching"); a["units"] = a["units"] + [copy.deepcopy(a["units"][0])]
            for n, u in enumerate(a["units"]): u["unit_id"] = f"X{n}"
        self.assertTrue(any("keep activities short" in e for e in self.errs(P1, too_long)))

    def test_picture_matching_needs_picture_options(self):
        def drop(i): activity(i, "picture_matching")["units"][0].pop("picture_options")
        def drop_media(i): activity(i, "picture_matching")["units"][0]["option_media"].popitem()
        self.assertTrue(any("picture options" in e for e in self.errs(P1, drop)))
        self.assertTrue(any("picture option needs a picture" in e for e in self.errs(P1, drop_media)))
        self.assertTrue(any("click-to-choose needs a picture" in e for e in self.errs(P1, lambda i: activity(i, "click_to_choose")["units"][0].pop("picture"))))

    def test_p3_word_box_style_uses_fill_in(self):
        def swap(i): activity(i, "word_box")["units"][0].update(input="choice")
        self.assertTrue(any("fill_blanks" in e for e in self.errs(P3, swap)))
