import unittest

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
        comp, settings = make_companion()
        cls.client = TestClient(create_app(settings, comp))

    def test_health_and_static_frontend(self):
        self.assertEqual(self.client.get("/api/v1/health").json()["status"], "ok")
        self.assertIn("text/html", self.client.get("/").headers["content-type"])

    def test_search_vocab_and_task_flow(self):
        r = self.client.post("/api/v1/search", json={"query": "cat milk", "k": 2}).json()
        self.assertEqual(r["status"], "ok")
        self.assertEqual(self.client.get("/api/v1/vocab/cat").json()["word"], "cat")
        tasks = self.client.get("/api/v1/tasks", params={"grade_level": "P3"}).json()["tasks"]
        self.assertEqual([t["item_id"] for t in tasks], ["KS1-RC-P3-001", "KS1-VO-P3-001"])
        self.assertNotIn("estimated_minutes", tasks[0])
        task = self.client.get("/api/v1/tasks/KS1-RC-P3-001").json()
        self.assertNotIn('"answer"', str(task))
        chk = self.client.post("/api/v1/tasks/KS1-RC-P3-001/check", json={"unit_id": "Q1", "response": "yellow"})
        self.assertEqual((chk.status_code, chk.json()["correct"]), (200, True))
        order = self.client.post("/api/v1/tasks/KS1-RC-P3-001/check", json={"unit_id": "Q3", "response": ["B", "C", "A"]})
        self.assertTrue(order.json()["correct"])
        fill = self.client.post("/api/v1/tasks/KS1-RC-P3-001/check", json={"unit_id": "Q4", "response": ["sad", "helped"]}).json()
        self.assertEqual((fill["correct"], fill["marks_awarded"]), (False, 1))
        self.assertEqual(self.client.get("/api/v1/tasks/KS1-RC-P3-001/product").json()["title"], "Mia's Story Map")

    def test_content_admin(self):
        items = self.client.get("/api/v1/content/items").json()["items"]
        self.assertEqual(len(items), 6)
        r = self.client.patch("/api/v1/content/items/KS1-GR-P2-001", json={"approved": False}).json()
        self.assertFalse(r["approved"])
        self.client.patch("/api/v1/content/items/KS1-GR-P2-001", json={"approved": True})
        bad = self.client.post("/api/v1/content/import", json={"items": [{"item_id": "x"}]}).json()
        self.assertEqual(len(bad["rejected"]), 1)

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
        r = self.client.get("/api/v1/vocab/zebra")
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (404, "not_found"))
        r = self.client.post("/api/v1/search", json={"k": 0})
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (422, "validation_error"))
        r = self.client.get("/api/v1/tasks/does-not-exist")
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (404, "not_found"))
