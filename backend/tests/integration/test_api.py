import json
import unittest
from unittest.mock import patch

try:
    from fastapi.testclient import TestClient
    from app.api.main import create_app
    HAVE_FASTAPI = True
except ImportError:  # the core tests above do not need FastAPI
    HAVE_FASTAPI = False

from tests.helpers import make_companion


@unittest.skipUnless(HAVE_FASTAPI, "fastapi/httpx not installed")
class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.comp, cls.settings = make_companion()
        cls.client = TestClient(create_app(cls.settings, cls.comp))

    def test_health_and_static_frontend(self):
        self.assertEqual(self.client.get("/api/v1/health").json()["status"], "ok")
        self.assertIn("text/html", self.client.get("/").headers["content-type"])

    def test_search_vocab_and_task_flow(self):
        r = self.client.post("/api/v1/search", json={"query": "cat milk", "k": 2}).json()
        self.assertEqual(r["status"], "ok")
        self.assertEqual(self.client.get("/api/v1/vocab/cat").json()["word"], "cat")
        task_path = self.settings.data_dir / "content" / "ks1" / "KS1-RC-P3-001.json"
        item = json.loads(task_path.read_text(encoding="utf-8"))
        imported = self.client.post("/api/v1/content/import", json=item)
        self.assertEqual(imported.status_code, 200)
        self.assertEqual(imported.json()["added"], ["KS1-RC-P3-001"])
        approved = self.client.patch("/api/v1/content/items/KS1-RC-P3-001", json={"approved": True})
        self.assertEqual(approved.status_code, 200)
        tasks = self.client.get("/api/v1/tasks", params={"grade_level": "P3"}).json()["tasks"]
        self.assertEqual([t["item_id"] for t in tasks], ["KS1-RC-P3-001"])
        task = self.client.get("/api/v1/tasks/KS1-RC-P3-001").json()
        self.assertNotIn('"answer"', str(task))
        chk = self.client.post("/api/v1/tasks/KS1-RC-P3-001/check", json={"unit_id": "Q1", "response": "yellow"})
        self.assertEqual((chk.status_code, chk.json()["correct"]), (200, True))
        order = self.client.post("/api/v1/tasks/KS1-RC-P3-001/check", json={"unit_id": "Q3", "response": ["B", "C", "A"]})
        self.assertTrue(order.json()["correct"])
        fill = self.client.post("/api/v1/tasks/KS1-RC-P3-001/check", json={"unit_id": "Q4", "response": ["sad", "helped"]}).json()
        self.assertEqual((fill["correct"], fill["marks_awarded"]), (False, 1))
        self.assertEqual(self.client.get("/api/v1/tasks/KS1-RC-P3-001/product").json()["title"], "Mia's Story Map")

    def test_task_keyword_search(self):
        for path in ("/api/tasks/search", "/api/v1/tasks/search"):
            with self.subTest(path=path):
                response = self.client.get(path, params={"q": "cat"})
                self.assertEqual(response.status_code, 200)
                result = response.json()
                self.assertEqual(result["count"], 0)
                self.assertTrue(all("item_id" in item and "snippet" in item for item in result["results"]))

    def test_content_admin(self):
        task_path = self.settings.data_dir / "content" / "ks1" / "KS1-GR-P2-001.json"
        item = json.loads(task_path.read_text(encoding="utf-8"))
        imported = self.client.post("/api/v1/content/import", json=item)
        self.assertEqual(imported.status_code, 200)
        self.assertEqual(imported.json()["added"], ["KS1-GR-P2-001"])

        items = self.client.get("/api/v1/content/items").json()["items"]
        self.assertEqual([item["item_id"] for item in items], ["KS1-GR-P2-001"])
        response = self.client.patch("/api/v1/content/items/KS1-GR-P2-001", json={"approved": False})
        self.assertEqual(response.status_code, 200)
        r = response.json()
        self.assertFalse(r["approved"])
        response = self.client.patch("/api/v1/content/items/KS1-GR-P2-001", json={"approved": True})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["approved"])
        bad = self.client.post("/api/v1/content/import", json={"items": [{"item_id": "x"}]}).json()
        self.assertEqual(len(bad["rejected"]), 1)

    def test_teacher_can_edit_and_delete_a_lesson(self):
        created = self.client.post("/api/v1/documents", json={
            "title": "API Editable Lesson", "text": "The little dog ran across the green field.",
            "grade_level": "P2", "content_type": "reading", "topic": "animals"
        }).json()
        doc_id = created["doc_id"]
        edited = self.client.put(f"/api/v1/documents/{doc_id}", json={
            "title": "Edited API Lesson", "text": "The little dog played beside the blue pond.",
            "grade_level": "P3", "content_type": "reading", "topic": "pets"
        })
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(edited.json()["title"], "Edited API Lesson")
        self.assertFalse(edited.json()["approved"])
        self.assertEqual(self.client.get(f"/api/v1/documents/{doc_id}/text").json()["text"],
                         "The little dog played beside the blue pond.")
        self.assertEqual(self.client.delete(f"/api/v1/documents/{doc_id}").status_code, 204)
        self.assertEqual(self.client.get(f"/api/v1/documents/{doc_id}").status_code, 404)

    def test_lesson_duplicates_allow_only_matching_metadata_at_other_grade(self):
        text = "In the twilight, a silver comet crossed the quiet observatory sky."
        created_ids = []

        def add_lesson(title, grade, content_type="reading", topic="space"):
            response = self.client.post("/api/v1/documents", json={
                "title": title, "text": text, "grade_level": grade,
                "content_type": content_type, "topic": topic,
            })
            if response.status_code == 201:
                created_ids.append(response.json()["doc_id"])
            return response

        try:
            original = add_lesson("Original comet lesson", "P2")
            self.assertEqual(original.status_code, 201)

            same_grade = add_lesson("Renamed duplicate", "P2")
            self.assertEqual(same_grade.status_code, 409)
            self.assertEqual(
                same_grade.json()["error"]["message"],
                'This content already exists in "Original comet lesson". '
                "Please edit or delete the existing lesson first.")

            different_grade = add_lesson("Comet lesson for P3", "P3")
            self.assertEqual(different_grade.status_code, 201)

            different_topic = add_lesson("Comet with another topic", "P4", topic="astronomy")
            self.assertEqual(different_topic.status_code, 409)
            different_type = add_lesson("Comet with another type", "P4", content_type="grammar")
            self.assertEqual(different_type.status_code, 409)

            edited = self.client.put(f"/api/v1/documents/{created_ids[0]}", json={
                "title": "Edited comet lesson", "text": text, "grade_level": "P2",
                "content_type": "reading", "topic": "space",
            })
            self.assertEqual(edited.status_code, 200)

            edit_source = self.client.post("/api/v1/documents", json={
                "title": "Edit collision source", "text": "A separate lesson about the autumn moon.",
                "grade_level": "P2", "content_type": "reading", "topic": "space",
            })
            self.assertEqual(edit_source.status_code, 201)
            created_ids.append(edit_source.json()["doc_id"])
            collision = self.client.put(f"/api/v1/documents/{created_ids[-1]}", json={
                "title": "Edit collision source", "text": text, "grade_level": "P2",
                "content_type": "reading", "topic": "space",
            })
            self.assertEqual(collision.status_code, 409)
        finally:
            for doc_id in created_ids:
                self.client.delete(f"/api/v1/documents/{doc_id}")

    def test_lesson_duplicate_titles_are_rejected_on_create_and_edit(self):
        created_ids = []

        def create(title, text, grade):
            response = self.client.post("/api/v1/documents", json={
                "title": title, "text": text, "grade_level": grade,
                "content_type": "reading", "topic": "title-check",
            })
            if response.status_code == 201:
                created_ids.append(response.json()["doc_id"])
            return response

        try:
            original = create(
                "Unique title for duplicate testing",
                "A child watches silver clouds pass over the quiet garden.", "P2")
            self.assertEqual(original.status_code, 201)

            duplicate = create(
                "  unique TITLE for duplicate testing  ",
                "A different story about a lantern beside the river.", "P4")
            self.assertEqual(duplicate.status_code, 409)
            self.assertEqual(
                duplicate.json()["error"]["message"],
                'The title "Unique title for duplicate testing" already exists.')

            other = create(
                "A separate title for editing",
                "A curious rabbit discovers a bright yellow flower.", "P3")
            self.assertEqual(other.status_code, 201)
            edit_duplicate = self.client.put(f"/api/v1/documents/{created_ids[1]}", json={
                "title": "Unique title for duplicate testing",
                "text": "A curious rabbit discovers a bright yellow flower.",
                "grade_level": "P3", "content_type": "reading", "topic": "title-check",
            })
            self.assertEqual(edit_duplicate.status_code, 409)

            self_edit = self.client.put(f"/api/v1/documents/{created_ids[0]}", json={
                "title": "Unique title for duplicate testing",
                "text": "A child watches silver clouds pass over the quiet garden.",
                "grade_level": "P2", "content_type": "reading", "topic": "title-check",
            })
            self.assertEqual(self_edit.status_code, 200)
        finally:
            for doc_id in created_ids:
                self.client.delete(f"/api/v1/documents/{doc_id}")

    def test_unknown_pages_get_the_styled_404(self):
        r = self.client.get("/abced")
        self.assertEqual(r.status_code, 404)
        self.assertIn("text/html", r.headers["content-type"])
        self.assertIn("not in the notebook", r.text)
        self.assertIn("/css/style.css", r.text)  # still styled
        api = self.client.get("/api/v1/does-not-exist")
        self.assertEqual(api.status_code, 404)
        self.assertIn("application/json", api.headers["content-type"])
        self.assertEqual(api.json()["error"]["code"], "not_found")
        self.assertEqual(self.client.get("/.well-known/appspecific/com.chrome.devtools.json").status_code, 204)

    def test_errors_use_one_format(self):
        r = self.client.get("/api/v1/vocab/zero")
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (404, "not_found"))
        r = self.client.post("/api/v1/search", json={"k": 0})
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (422, "validation_error"))
        r = self.client.get("/api/v1/tasks/does-not-exist")
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (404, "not_found"))
