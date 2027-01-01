import unittest
import copy, json

from app.core.errors import BadRequest, Conflict, NotFound
from app.retrieval.embedding import HashingEmbedder
from tests.helpers import make_companion


class CompanionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.comp, cls.settings = make_companion()

    def test_bootstrap_builds_an_index_from_approved_documents(self):
        h = self.comp.health()
        self.assertEqual(h["status"], "ok")
        self.assertFalse(h["llm_enabled"])
        self.assertEqual(h["active_build"]["n_docs"], 10)
        self.assertEqual(h["active_build"]["embedder_name"], self.comp.embedder.name)

    def test_search_returns_evidence_with_valid_spans(self):
        r = self.comp.search("what animals did we see at the zoo", k=3)
        self.assertEqual(r["status"], "ok")
        top = r["results"][0]
        self.assertEqual(top["doc_id"], "a-trip-to-the-zoo")
        doc = self.comp.document_text(top["doc_id"])["text"]
        self.assertEqual(doc[top["start_char"]:top["end_char"]], top["text"])
        for a, b in top["highlights"]:
            self.assertTrue(top["text"][a:b])
        self.assertEqual([x["rank"] for x in r["results"]], [1, 2, 3])

    def test_search_is_deterministic(self):
        a = self.comp.search("cat milk")["results"]
        b = self.comp.search("cat milk")["results"]
        self.assertEqual([(x["chunk_id"], x["score"]) for x in a], [(x["chunk_id"], x["score"]) for x in b])

    def test_grade_filter_never_returns_higher_grade_material(self):
        r = self.comp.search("zoo elephants monkeys", k=10, grade_level="P2")
        for x in r["results"]:
            self.assertLessEqual(int(x["grade_level"][1:]), 2)

    def test_blocked_and_abstained(self):
        self.assertEqual(self.comp.search("how do I make a bomb")["status"], "blocked")
        self.assertEqual(self.comp.search("")["status"], "blocked")
        self.assertEqual(self.comp.search("quantum spaceship pizza")["status"], "abstained")

    def test_context_window(self):
        top = self.comp.search("cat milk")["results"][0]
        ctx = self.comp.chunk_context(top["chunk_id"], top["build_id"], chars=40)
        self.assertEqual(ctx["text"][ctx["chunk_start"]:ctx["chunk_end"]], top["text"])
        with self.assertRaises(NotFound):
            self.comp.chunk_context("missing__c000")

    def test_new_documents_need_approval_before_they_can_be_searched(self):
        comp, _ = make_companion()
        doc = comp.add_document("Space Trip", "We flew to the moon in a silver rocket. The astronauts waved at Earth.", "P4")
        self.assertFalse(doc["approved"])
        comp.build_index()
        self.assertNotIn("space-trip", {c["doc_id"] for c in comp.db.get_chunks(comp.db.latest_build()["build_id"])})
        comp.set_approved("space-trip", True)
        b = comp.build_index()
        self.assertEqual(b["n_docs"], 11)
        self.assertEqual(comp.search("silver rocket moon")["results"][0]["doc_id"], "space-trip")
        with self.assertRaises(BadRequest):
            comp.add_document("", "x")

    def test_editing_and_deleting_lessons_invalidates_approval_and_stale_index(self):
        comp, _ = make_companion()
        doc = comp.add_document("Teacher Lesson", "The class walked through the garden and saw a small red bird.")
        comp.set_approved(doc["doc_id"], True)
        comp.build_index()

        updated = comp.edit_document(
            doc["doc_id"], title="Updated Lesson",
            text="The class walked through the garden and found a bright yellow flower.",
            grade_level="P4", content_type="reading", topic="plants")
        self.assertEqual((updated["title"], updated["grade_level"], updated["topic"]), ("Updated Lesson", "P4", "plants"))
        self.assertFalse(updated["approved"])
        self.assertIn("yellow flower", comp.document_text(doc["doc_id"])["text"])
        with self.assertRaises(Conflict):
            comp.search("garden flower")

        comp.delete_document(doc["doc_id"])
        comp.bootstrap()
        with self.assertRaises(NotFound):
            comp.get_document(doc["doc_id"])
        with self.assertRaises(Conflict):
            comp.search("garden flower")

    def test_builds_are_immutable_and_embedder_mismatch_is_detected(self):
        comp, settings = make_companion()
        first = comp.db.latest_build()["build_id"]
        second = comp.build_index({"strategy": "fixed", "max_chars": 200, "overlap_chars": 20})["build_id"]
        self.assertNotEqual(first, second)
        self.assertEqual(len(comp.list_builds()), 2)
        comp.embedder = HashingEmbedder(64)
        with self.assertRaises(Conflict):
            comp.search("cat")

    def test_latest_build_is_the_newest_even_within_one_second(self):
        # Regression: created_at has 1 s resolution, so ordering by it (then a random id suffix) was flaky.
        comp, _ = make_companion()
        for _ in range(15):
            newest = comp.build_index()["build_id"]
            self.assertEqual(comp.db.latest_build()["build_id"], newest)
            self.assertEqual(comp.list_builds()[0]["build_id"], newest)

    def test_chunk_preview(self):
        p = self.comp.preview_chunks("my-pet-cat", None, {"strategy": "paragraph", "max_chars": 200})
        self.assertGreaterEqual(p["n_chunks"], 1)
        with self.assertRaises(BadRequest):
            self.comp.preview_chunks(None, None, None)

    def test_vocabulary_card_links_to_stories(self):
        card = self.comp.vocab_get("elephant")
        self.assertEqual(card["emoji"], "🐘")
        self.assertTrue(card["stories"])
        self.assertTrue(all("elephant" in s["text"].lower() for s in card["stories"]))

    # ---- learning tasks (static content database) ----
    def test_task_flow_keeps_answers_server_side(self):
        comp, settings = make_companion()
        task_path = settings.data_dir / "content" / "ks1" / "KS1-RC-P3-001.json"
        item = json.loads(task_path.read_text(encoding="utf-8"))
        report = comp.import_content(item, approved=True)
        self.assertEqual(report["added"], ["KS1-RC-P3-001"])

        task = comp.get_task("KS1-RC-P3-001")
        self.assertIn("Mia", task["activities"][0]["display"]["text"])
        res = comp.check_task("KS1-RC-P3-001", "Q2", "False")
        self.assertTrue(res["correct"])
        res = comp.check_task("KS1-RC-P3-001", "Q2", "True")
        self.assertFalse(res["correct"])
        self.assertEqual(res["answer"], "False")
        self.assertTrue(res["feedback"].startswith("Not correct. The answer is **False**."))
        self.assertIn("does not touch the cat", res["feedback"])  # why the chosen option is wrong (P3: clear + example)
        self.assertIn("Example:", res["feedback"])
        self.assertTrue(comp.check_task("KS1-RC-P3-001", "Q2", "False")["feedback"].startswith("Correct! **False**"))
        fill = comp.check_task("KS1-RC-P3-001", "Q4", ["happy", "helped"])
        self.assertEqual((fill["correct"], fill["marks_awarded"]), (True, 2))
        prod = comp.task_product("KS1-RC-P3-001")
        self.assertEqual(prod["title"], "Mia's Story Map")
        with self.assertRaises(NotFound):
            comp.check_task("KS1-RC-P3-001", "nope", "x")
        with self.assertRaises(NotFound):
            comp.get_task("missing")

    def test_unapproved_tasks_are_hidden_and_reapproval_after_content_change(self):
        comp, settings = make_companion(content={"seed_approved": False})
        task_path = settings.data_dir / "content" / "ks1" / "KS1-GR-P2-001.json"
        item = json.loads(task_path.read_text(encoding="utf-8"))
        report = comp.import_content(item, approved=False)
        self.assertEqual(report["added"], ["KS1-GR-P2-001"])
        self.assertEqual(comp.list_tasks(), [])
        with self.assertRaises(NotFound):
            comp.get_task("KS1-GR-P2-001")

        comp.set_content_approved("KS1-GR-P2-001", True)
        self.assertEqual(len(comp.list_tasks()), 1)
        unchanged = comp.import_content(item, approved=False)
        self.assertEqual(unchanged["unchanged"], ["KS1-GR-P2-001"])
        self.assertEqual(len(comp.list_tasks()), 1)

        changed = dict(item, title=f'{item["title"]} revised')
        updated = comp.import_content(changed, approved=False)
        self.assertEqual(updated["updated"], ["KS1-GR-P2-001"])
        self.assertEqual(comp.list_tasks(), [])

    def test_import_validates_and_new_items_wait_for_approval(self):
        comp, settings = make_companion()
        task_dir = settings.data_dir / "content" / "ks1"
        good = json.loads((task_dir / "KS1-GR-P2-001.json").read_text(encoding="utf-8"))
        good["item_id"] = "KS1-GR-P2-099"
        good["title"] = "Copy"
        bad = json.loads((task_dir / "KS1-VO-P1-001.json").read_text(encoding="utf-8"))
        bad["item_id"] = "KS1-VO-P1-099"
        bad["grade_level"] = "P6"
        rep = comp.import_content({"items": [good, bad]}, approved=False)
        self.assertEqual((rep["added"], [r["item_id"] for r in rep["rejected"]]), (["KS1-GR-P2-099"], ["KS1-VO-P1-099"]))
        self.assertNotIn("KS1-GR-P2-099", {t["item_id"] for t in comp.list_tasks()})
        comp.set_content_approved("KS1-GR-P2-099", True)
        self.assertIn("KS1-GR-P2-099", {t["item_id"] for t in comp.list_tasks()})
        with self.assertRaises(BadRequest):
            comp.import_content({"items": []})
        edited = copy.deepcopy(good); edited["title"] = "Edited copy"
        self.assertEqual(comp.import_content(edited, approved=False)["updated"], ["KS1-GR-P2-099"])
        self.assertNotIn("KS1-GR-P2-099", {t["item_id"] for t in comp.list_tasks()})  # changed -> needs re-approval