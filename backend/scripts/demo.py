"""Try the core without starting a web server:   python scripts/demo.py "past tense of go"
Uses a throw-away database; set EMBEDDER=hashing to force the offline embedder."""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import load_settings  # noqa: E402
from app.services.companion import Companion  # noqa: E402

tmp = Path(tempfile.mkdtemp())
over = {"embedder": {"backend": os.environ["EMBEDDER"]}} if os.environ.get("EMBEDDER") else {}
comp = Companion(load_settings(db_path=tmp / "demo.sqlite", index_dir=tmp / "idx", **over))
comp.bootstrap()
b = comp.db.latest_build()
print(f"index: {b['n_chunks']} chunks, embedder={b['embedder_name']}, backend={b['index_backend']}\n")
r = comp.search(" ".join(sys.argv[1:]) or "what animals did we see at the zoo", k=3)
print("status:", r["status"], r.get("message") or "")
for x in r["results"]:
    print(f"  #{x['rank']} {x['score']:.3f} [{x['doc_title']}] {x['text'][:90]}")
print("\nLearning tasks in the content database:")
for t in comp.list_tasks():
    print(f"  {t['item_id']:16} {t['grade_level']} {t['item_type']:28} {t['title']} ({t['total_marks']} marks)")
res = comp.check_task("KS1-RC-P3-001", "Q1", "yellow")
print("check Q1 'yellow' ->", res["correct"], "|", res["feedback"])
