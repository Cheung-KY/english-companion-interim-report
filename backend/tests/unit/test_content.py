import copy
import json
import unittest

from app.content.grading import BLANK, check_unit, unit_marks
from app.content.schema import iter_units, validate_item
from app.content.views import product_view, public_task, total_marks
from app.core.config import load_settings
from app.core.errors import BadRequest

SEED = json.loads(load_settings().content_path.read_text(encoding="utf-8"))
ITEMS = {i["item_id"]: i for i in SEED["items"]}
SECRET_KEYS = {"answer", "accept", "option_feedback", "blank_feedback", "explanation", "answer_order", "product_display"}


def unit(item_id, unit_id):
    return next(u for u in iter_units(ITEMS[item_id]) if u["unit_id"] == unit_id)


def keys_in(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from keys_in(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from keys_in(v)


def good_response(u):
    return {"order_items": u.get("answer_order"), "fill_blanks": u.get("answer")}.get(u["input"], u.get("answer"))


class SeedContentTests(unittest.TestCase):
    def test_every_item_has_a_title_and_a_theme(self):
        for item in ITEMS.values():
            self.assertTrue(item["title"])
            self.assertTrue(item.get("theme") or item.get("module") or item.get("unit")) 

    def test_ks1_and_ks2_grade_mapping(self):
        ks1_grades = {"P1", "P2", "P3"}
        ks2_grades = {"P4", "P5", "P6"}

        for item in ITEMS.values():
            if item["key_stage"] == "KS1":
                self.assertIn(item["grade_level"], ks1_grades)
            elif item["key_stage"] == "KS2":
                self.assertIn(item["grade_level"], ks2_grades)        

    def test_every_item_has_the_five_task_features_and_a_product(self):
        for item in ITEMS.values():
            tf = item["task_features"]
            for f in ("purpose", "context", "mode_of_thinking_and_doing", "process", "product"):
                self.assertTrue(tf[f], (item["item_id"], f))
            self.assertTrue(any(a["stage"] == "task" for a in item["activities"]))
            self.assertTrue(item["product_display"]["lines"])

    def test_no_estimated_minutes(self):
        for item in ITEMS.values():
            self.assertNotIn("estimated_minutes", item)
            self.assertNotIn("estimated_minutes", public_task(item))

    def test_pictures_are_used_instead_of_text_descriptions(self):
        text = json.dumps(list(ITEMS.values()))
        self.assertNotIn("image_description", text)
        self.assertNotIn("suggested_image_description", text)

    def test_individual_work_only(self):
        """No pair/group work and no 'show and tell' / 'helper card' sections."""
        banned = ("partner", "classmate", "show and tell", "show-and-tell", "helper card", "in pairs", "groups of",
                  "ask five friends", "tell your friends", "friends like", "swap roles")
        for item in ITEMS.values():
            text = json.dumps({k: item[k] for k in ("task_features", "activities", "product_display", "feedback")}).lower()
            for b in banned:
                self.assertNotIn(b, text, (item["item_id"], b))

    def test_exactly_one_best_answer_and_every_other_option_is_explained(self):
        for item in ITEMS.values():
            for u in iter_units(item):
                if u["input"] != "choice":
                    continue
                self.assertNotIn("accept", u)
                wrong = [o for o in u["options"] if o != u["answer"]]
                self.assertEqual(sorted(u["option_feedback"]), sorted(wrong), (item["item_id"], u["unit_id"]))
                self.assertTrue(all(u["option_feedback"][o].strip() for o in wrong))
                results = [check_unit(u, o) for o in u["options"]]
                self.assertEqual(sum(r["correct"] for r in results), 1, (item["item_id"], u["unit_id"]))
                for o, r in zip(u["options"], results):
                    if o != u["answer"]:
                        self.assertTrue(r["option_feedback"], (u["unit_id"], o))  # the chosen wrong option is explained

    def test_no_free_typing_anywhere(self):
        """P1-P3: every answer is chosen or tapped. Fill-in questions carry a word box with extra words."""
        for item in ITEMS.values():
            for u in iter_units(item):
                self.assertIn(u["input"], ("choice", "order", "order_items", "fill_blanks"))
                if u["input"] == "fill_blanks":
                    self.assertGreater(len(u["word_box"]), len(u["answer"]), u["unit_id"])
                    self.assertTrue(set(u["answer"]) <= set(u["word_box"]))

    def test_reference_material_is_linked_where_questions_need_it(self):
        refs = {(i["item_id"], a["activity_id"]): a.get("reference") for i in ITEMS.values() for a in i["activities"]}
        for key in (("KS1-GR-P2-001", "A2"), ("KS1-RC-P3-001", "C2"), ("KS1-RC-P3-001", "C3"), ("KS1-RP-P2-001", "D2"), ("KS1-RP-P2-001", "D3")):
            self.assertIsNotNone(refs[key], key)
        for (item_id, aid), ref in refs.items():
            if ref:
                kinds = {a["activity_id"]: a["kind"] for a in ITEMS[item_id]["activities"]}
                self.assertEqual(kinds[ref], "read")

    def test_fill_in_boxes_match_blanks(self):
        found = 0
        for item in ITEMS.values():
            for u in iter_units(item):
                if u["input"] == "fill_blanks":
                    found += 1
                    self.assertEqual(u["prompt"].count(BLANK), len(u["answer"]), u["unit_id"])
                    self.assertEqual(unit_marks(u), len(u["answer"]))
                elif u["input"] == "choice":
                    self.assertLessEqual(u["prompt"].count(BLANK), 1)
        self.assertGreaterEqual(found, 3)

    def test_public_view_leaks_no_answer_keys(self):
        for item in ITEMS.values():
            pub = public_task(item)
            self.assertFalse(SECRET_KEYS & set(keys_in(pub)), item["item_id"])
            self.assertEqual(pub["total_marks"], total_marks(item))
            self.assertEqual(product_view(item)["lines"], item["product_display"]["lines"])

    def test_public_text_question_exposes_input_mode_without_answers(self):
        item = copy.deepcopy(ITEMS["KS1-GR-P2-001"])
        question = unit_of(item, "P1")
        question["input"], question["answer"], question["allow_typing"] = "text", "cub", True
        question["accept"] = ["cub", "a cub"]
        question.pop("options")
        question.pop("option_feedback")

        published = next(
            unit for activity in public_task(item)["activities"]
            for unit in activity.get("units", []) if unit["unit_id"] == question["unit_id"]
        )
        self.assertEqual(published["input"], "text")
        self.assertTrue(published["allow_typing"])
        self.assertFalse({"answer", "accept"} & set(keys_in(published)))

    def test_correct_answers_score_full_marks(self):
        for item in ITEMS.values():
            for u in iter_units(item):
                res = check_unit(u, good_response(u))
                self.assertTrue(res["correct"], (item["item_id"], u["unit_id"]))
                self.assertEqual(res["marks_awarded"], res["marks_possible"])

    def test_roleplay_mistakes_get_specific_feedback(self):
        t2 = unit("KS1-RP-P2-001", "T2")
        self.assertIn("short", check_unit(t2, "An apple, please.")["option_feedback"])
        self.assertIn("polite", check_unit(t2, "I want apple.")["option_feedback"])
        self.assertFalse(check_unit(t2, "An apple, please.")["correct"])  # only one best answer

    def test_product_lines_match_the_graded_answers(self):
        """The finished product is built from the best answers: check a few against the activities."""
        a = [unit("KS1-GR-P2-001", f"B{i}")["answer"] for i in range(1, 5)]
        self.assertEqual(a, ITEMS["KS1-GR-P2-001"]["product_display"]["lines"])
        self.assertEqual(unit("KS1-RC-P3-001", "Q4")["answer"], ["happy", "helped"])


class GradingTests(unittest.TestCase):
    def test_text_answers_accept_valid_variants(self):
        question = {
            "input": "text",
            "answer": "cub",
            "accept": ["cub", "a cub"],
            "explanation": "A baby panda is a cub.",
            "mistakes": {"kitten": "A kitten is a baby cat."},
        }
        self.assertTrue(check_unit(question, "A CUB")["correct"])
        wrong = check_unit(question, "kitten")
        self.assertFalse(wrong["correct"])
        self.assertIn("baby cat", wrong["hint"])
        with self.assertRaises(BadRequest):
            check_unit(question, "")

    def test_typed_blanks_accept_valid_variants(self):
        question = {
            "input": "fill_blanks",
            "prompt": "We ____ home.",
            "answer": ["went"],
            "accept": [["went", "travelled"]],
            "explanation": "Use the past tense.",
            "mistakes": {"go": "Use the past tense of go."},
        }
        self.assertTrue(check_unit(question, ["travelled"])["correct"])
        wrong = check_unit(question, ["go"])
        self.assertFalse(wrong["correct"])
        self.assertIn("past tense", wrong["hint"])

    def test_partial_credit_for_ordering(self):
        q3 = unit("KS1-RC-P3-001", "Q3")
        res = check_unit(q3, "B,A,C")
        self.assertEqual((res["correct"], res["marks_awarded"], res["marks_possible"]), (False, 1, 3))
        self.assertTrue(check_unit(q3, ["b", "c", "a"])["correct"])
        self.assertEqual(res["answer"], "B, C, A")

    def test_fill_blanks_marks_per_box_and_hints(self):
        q4 = unit("KS1-RC-P3-001", "Q4")
        ok = check_unit(q4, ["happy", "helped"])
        self.assertEqual((ok["correct"], ok["marks_awarded"], ok["marks_possible"]), (True, 2, 2))
        self.assertEqual(ok["answer"], "Finish the sentence: Mia feels happy because she helped the cat.")
        half = check_unit(q4, ["sad", "helped"])
        self.assertEqual((half["correct"], half["marks_awarded"]), (False, 1))
        self.assertIn("not sad", half["hint"])
        swapped = check_unit(q4, ["helped", "happy"])
        self.assertEqual(swapped["marks_awarded"], 0)
        self.assertIn("other box", swapped["hint"])
        self.assertIn("does not touch", check_unit(q4, ["happy", "touched"])["hint"])

    def test_fill_blanks_requires_every_box(self):
        q4 = unit("KS1-RC-P3-001", "Q4")
        for bad in (["happy"], ["happy", ""], ["happy", "helped", "x"]):
            with self.assertRaises(BadRequest):
                check_unit(q4, bad)

    def test_single_blank_and_normalisation(self):
        h1 = unit("KS1-GR-P2-001", "H1")
        result = check_unit(h1, "Yes, I do.")
        self.assertTrue(result["correct"])
        result_wrong = check_unit(h1, "No, I don't.")
        self.assertFalse(result_wrong["correct"])
        self.assertIn("tick", result_wrong.get("explanation") or "") or (result_wrong.get("option_feedback") or "")
        p5 = unit("KS1-GR-P2-001", "P5")
        self.assertTrue(check_unit(p5, "do  you like   apples?")["correct"])
        self.assertFalse(check_unit(p5, "you do like apples?")["correct"])

    def test_invalid_choice_is_rejected(self):
        with self.assertRaises(BadRequest):
            check_unit(unit("KS1-VO-P1-001", "M1"), "a picture that is not an option")


class SchemaTests(unittest.TestCase):
    def mutate(self, fn, item_id="KS1-GR-P2-001"):
        item = copy.deepcopy(ITEMS[item_id])
        fn(item)
        return validate_item(item)

    def test_rejects_missing_task_feature_and_product(self):
        self.assertTrue(any("purpose" in e for e in self.mutate(lambda i: i["task_features"].pop("purpose"))))
        self.assertTrue(any("product_display" in e for e in self.mutate(lambda i: i.pop("product_display"))))

    def test_rejects_non_ks1(self):
        self.assertTrue(self.mutate(lambda i: i.update(grade_level="P5")))

    def test_rejects_second_correct_answer_and_unexplained_options(self):
        def accept(i): unit_of(i, "P1")["accept"] = ["Yes, I do.", "I like."]
        def unexplained(i): unit_of(i, "P1")["option_feedback"].pop("I like.")
        def wrong_answer(i): unit_of(i, "P1")["answer"] = "Maybe"
        self.assertTrue(any("one best answer" in e for e in self.mutate(accept)))
        self.assertTrue(any("not correct" in e for e in self.mutate(unexplained)))
        self.assertTrue(any("must be one of the options" in e for e in self.mutate(wrong_answer)))

    def test_rejects_wrong_number_of_blanks_or_unexplained_word_box_words(self):
        def one_answer(i): unit_of(i, "H3")["answer"] = ["Yes"]
        def no_feedback(i): unit_of(i, "H3")["blank_feedback"].pop("No")
        def two_blanks_in_choice(i): unit_of(i, "P3")["prompt"] = "I ____ ____ bananas."
        self.assertTrue(any("one answer per blank" in e for e in self.mutate(one_answer)))
        self.assertTrue(any("word-box" in e for e in self.mutate(no_feedback)))
        self.assertTrue(any("at most one blank" in e for e in self.mutate(two_blanks_in_choice)))

    def test_rejects_duplicate_unit_ids_and_bad_tiles(self):
        def f(i):
            us = list(iter_units(i))
            us[3]["unit_id"] = us[2]["unit_id"]
            unit_of(i, "P5")["tiles"] = ["Do", "you"]
        errs = self.mutate(f)
        self.assertTrue(any("duplicate" in e for e in errs) and any("tiles" in e for e in errs))

    def test_fill_in_must_be_tapped_not_typed(self):
        def no_box(i): unit_of(i, "H3").pop("word_box")
        def no_extra_word(i): unit_of(i, "H3")["word_box"] = ["Yes", "do"]
        self.assertTrue(any("word_box" in e for e in self.mutate(no_box)))
        self.assertTrue(any("word_box" in e for e in self.mutate(no_extra_word)))

    def test_ks2_allows_typed_answers_and_self_check_activity(self):
        item = copy.deepcopy(ITEMS["KS1-GR-P2-001"])
        item["key_stage"], item["grade_level"] = "KS2", "P4"
        item.pop("feedback")
        item["activities"].append({
            "activity_id": "SELF-CHECK",
            "stage": "after",
            "kind": "self_check",
            "items": ["I can check my work."],
        })
        question = unit_of(item, "P1")
        question["input"], question["prompt"], question["answer"] = "text", "Type an answer.", "cub"
        question["accept"] = ["cub", "a cub"]
        question.pop("options")
        question.pop("option_feedback")
        self.assertEqual(validate_item(item), [])

    def test_ks2_fill_blanks_can_be_typed_without_a_word_box(self):
        item = copy.deepcopy(ITEMS["KS1-GR-P2-001"])
        item["key_stage"], item["grade_level"] = "KS2", "P4"
        item.pop("feedback")
        item["activities"].append({
            "activity_id": "SELF-CHECK",
            "stage": "after",
            "kind": "self_check",
            "items": ["I can check my work."],
        })
        question = unit_of(item, "H3")
        question.pop("word_box")
        question["allow_typing"] = True
        self.assertEqual(validate_item(item), [])

    def test_p2_p3_need_examples_and_banned_words_are_rejected(self):
        def no_example(i): unit_of(i, "P1").pop("example")
        def banned(i): unit_of(i, "P1")["option_feedback"]["I like."] = "Nearly! Try again."
        self.assertTrue(any("example" in e for e in self.mutate(no_example)))
        errs = self.mutate(banned)
        self.assertTrue(any("must not use the words" in e for e in errs))

    def test_reference_must_point_to_an_earlier_read_activity(self):
        def bad(i): next(a for a in i["activities"] if a["activity_id"] == "A2")["reference"] = "A5"
        def later(i): next(a for a in i["activities"] if a["activity_id"] == "A1")["reference"] = "A1"
        self.assertTrue(any("reference" in e for e in self.mutate(bad)))
        self.assertTrue(any("reference" in e for e in self.mutate(later)))

    def test_rejects_old_question_types(self):
        for old in ("reveal",):
            def f(i, old=old): unit_of(i, "P5")["input"] = old
            self.assertTrue(any("unknown question type" in e for e in self.mutate(f)))
        self.assertTrue(any(
            "typed answers are only allowed in KS2" in e
            for e in self.mutate(lambda i: unit_of(i, "P5").update(input="text"))
        ))

    def test_rejects_missing_required_keys(self):
        self.assertTrue(validate_item({"item_id": "x"}))
        self.assertEqual(validate_item("nope"), ["item must be an object"])


def unit_of(item, unit_id):
    return next(u for u in iter_units(item) if u["unit_id"] == unit_id)


class FrontendContractTests(unittest.TestCase):
    """web/pages/practice/main.js reads these fields; keep both sides in step."""

    def test_public_activities_have_the_fields_the_runner_renders(self):
        for item in ITEMS.values():
            pub = public_task(item)
            for k in ("title", "task_features", "process", "activities", "item_type", "grade_level", "item_id"):
                self.assertIn(k, pub)
            ids = {a["activity_id"]: a["kind"] for a in pub["activities"]}
            for a in pub["activities"]:
                if a.get("reference"):
                    self.assertEqual(ids[a["reference"]], "read")
                for u in a.get("units", []):
                    self.assertNotIn("example", u)
            for a in pub["activities"]:
                self.assertIn(a["stage"], ("before", "during", "task", "after"))
                if "card" in a:
                    self.assertTrue(a["card"]["title"] and all({"label", "value"} <= set(r) for r in a["card"]["rows"]))
                if a["kind"] == "read":
                    d = a["display"]
                    need = {"dialogue": ["turns"], "passage": ["title", "text", "pictures", "vocabulary_support"],
                            "word_cards": ["words"], "menu_and_language": ["menu", "key_language_points"]}[d["type"]]
                    for k in need:
                        self.assertIn(k, d)
                elif a["kind"] == "questions":
                    self.assertTrue(a["units"])
                    for u in a["units"]:
                        self.assertIn(u["input"], ("choice", "order", "order_items", "fill_blanks"))
                        if u["input"] == "fill_blanks":
                            self.assertGreaterEqual(u["prompt"].count(BLANK), 1)
                elif a["kind"] == "role_play":
                    unit_ids = {u["unit_id"] for u in a["units"]}
                    self.assertTrue(all(t["unit_id"] in unit_ids for t in a["script"] if "unit_id" in t))
                    self.assertTrue(any(r["learner_role"] for r in a["roles"]))
                elif a["kind"] == "self_check":
                    self.assertTrue(a["items"])
