"""SQLite storage (stdlib sqlite3, one short-lived connection per operation: safe across threads)."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents(
  doc_id TEXT PRIMARY KEY, title TEXT NOT NULL, grade_level TEXT NOT NULL, content_type TEXT NOT NULL,
  topic TEXT, licence TEXT, approved INTEGER NOT NULL DEFAULT 0, text TEXT NOT NULL,
  text_sha256 TEXT NOT NULL, source_path TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS deleted_documents(doc_id TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS index_builds(
  build_id TEXT PRIMARY KEY, status TEXT NOT NULL, created_at TEXT NOT NULL, chunker_cfg TEXT NOT NULL,
  embedder_name TEXT NOT NULL, embedder_semantic INTEGER NOT NULL, index_backend TEXT NOT NULL,
  dim INTEGER NOT NULL, n_docs INTEGER NOT NULL, n_chunks INTEGER NOT NULL, corpus_hash TEXT NOT NULL,
  safety_policy_version TEXT);
CREATE TABLE IF NOT EXISTS chunks(
  build_id TEXT NOT NULL, chunk_id TEXT NOT NULL, doc_id TEXT NOT NULL, ordinal INTEGER NOT NULL,
  start_char INTEGER NOT NULL, end_char INTEGER NOT NULL, text TEXT NOT NULL, faiss_row INTEGER NOT NULL,
  PRIMARY KEY(build_id, chunk_id));
CREATE TABLE IF NOT EXISTS content_items(
  item_id TEXT PRIMARY KEY, item_type TEXT NOT NULL, key_stage TEXT NOT NULL, grade_level TEXT NOT NULL,
  title TEXT NOT NULL, content_version TEXT, review_status TEXT, approved INTEGER NOT NULL DEFAULT 0,
  content_sha256 TEXT NOT NULL, payload TEXT NOT NULL, imported_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS task_attempts(
  id INTEGER PRIMARY KEY AUTOINCREMENT, item_id TEXT NOT NULL, unit_id TEXT NOT NULL, response TEXT NOT NULL,
  correct INTEGER, marks_awarded INTEGER NOT NULL, created_at TEXT NOT NULL);
"""
DOC_COLS = "doc_id,title,grade_level,content_type,topic,licence,approved,text_sha256,source_path,created_at"


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Storage:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.conn() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def conn(self):
        c = sqlite3.connect(self.path, timeout=30)
        c.row_factory = sqlite3.Row
        try:
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise
        finally:
            c.close()

    # ---- documents -------------------------------------------------------------------------
    def upsert_document(self, d: dict) -> None:
        with self.conn() as c:
            c.execute("DELETE FROM deleted_documents WHERE doc_id=?", (d["doc_id"],))
            c.execute(
                "INSERT OR REPLACE INTO documents(doc_id,title,grade_level,content_type,topic,licence,approved,"
                "text,text_sha256,source_path,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (d["doc_id"], d["title"], d["grade_level"], d["content_type"], d.get("topic"), d.get("licence"),
                 int(d["approved"]), d["text"], d["text_sha256"], d.get("source_path", ""), now()))

    def get_document(self, doc_id: str, with_text: bool = False) -> dict | None:
        cols = DOC_COLS + (",text" if with_text else "")
        with self.conn() as c:
            row = c.execute(f"SELECT {cols} FROM documents WHERE doc_id=?", (doc_id,)).fetchone()
        return self._doc(row)

    def list_documents(self, grade_level=None, content_type=None, approved=None, with_text=False) -> list[dict]:
        cols = DOC_COLS + (",text" if with_text else "")
        where, args = [], []
        for col, val in (("grade_level", grade_level), ("content_type", content_type)):
            if val:
                where.append(f"{col}=?")
                args.append(val)
        if approved is not None:
            where.append("approved=?")
            args.append(int(approved))
        sql = f"SELECT {cols} FROM documents" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY doc_id"
        with self.conn() as c:
            return [self._doc(r) for r in c.execute(sql, args).fetchall()]

    def set_approved(self, doc_id: str, approved: bool) -> bool:
        with self.conn() as c:
            cur = c.execute("UPDATE documents SET approved=? WHERE doc_id=?", (int(approved), doc_id))
            return cur.rowcount > 0

    def delete_document(self, doc_id: str) -> bool:
        with self.conn() as c:
            cur = c.execute("DELETE FROM documents WHERE doc_id=?", (doc_id,))
            if cur.rowcount:
                c.execute("INSERT OR IGNORE INTO deleted_documents(doc_id) VALUES(?)", (doc_id,))
            return cur.rowcount > 0

    def is_document_deleted(self, doc_id: str) -> bool:
        with self.conn() as c:
            return c.execute("SELECT 1 FROM deleted_documents WHERE doc_id=?", (doc_id,)).fetchone() is not None

    @staticmethod
    def _doc(row) -> dict | None:
        if row is None:
            return None
        d = dict(row)
        d["approved"] = bool(d["approved"])
        return d

    # ---- builds & chunks -------------------------------------------------------------------
    def add_build(self, b: dict, chunks: list[dict]) -> None:
        with self.conn() as c:
            c.execute(
                "INSERT INTO index_builds(build_id,status,created_at,chunker_cfg,embedder_name,embedder_semantic,"
                "index_backend,dim,n_docs,n_chunks,corpus_hash,safety_policy_version) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (b["build_id"], b["status"], b["created_at"], json.dumps(b["chunker_cfg"], sort_keys=True),
                 b["embedder_name"], int(b["embedder_semantic"]), b["index_backend"], b["dim"], b["n_docs"],
                 b["n_chunks"], b["corpus_hash"], b.get("safety_policy_version")))
            c.executemany(
                "INSERT INTO chunks(build_id,chunk_id,doc_id,ordinal,start_char,end_char,text,faiss_row) "
                "VALUES(?,?,?,?,?,?,?,?)",
                [(b["build_id"], k["chunk_id"], k["doc_id"], k["ordinal"], k["start_char"], k["end_char"],
                  k["text"], k["faiss_row"]) for k in chunks])

    @staticmethod
    def _build(row) -> dict | None:
        if row is None:
            return None
        d = dict(row)
        d["chunker_cfg"] = json.loads(d["chunker_cfg"])
        d["embedder_semantic"] = bool(d["embedder_semantic"])
        return d

    def get_build(self, build_id: str) -> dict | None:
        with self.conn() as c:
            return self._build(c.execute("SELECT * FROM index_builds WHERE build_id=?", (build_id,)).fetchone())

    def latest_build(self) -> dict | None:
        # Newest = last inserted (rowid). created_at only has 1 s resolution, so it cannot order quick rebuilds.
        with self.conn() as c:
            return self._build(c.execute(
                "SELECT * FROM index_builds WHERE status='ready' ORDER BY rowid DESC LIMIT 1").fetchone())

    def list_builds(self) -> list[dict]:
        with self.conn() as c:
            return [self._build(r) for r in c.execute("SELECT * FROM index_builds ORDER BY rowid DESC")]

    def get_chunks(self, build_id: str, doc_id: str | None = None) -> list[dict]:
        sql, args = "SELECT * FROM chunks WHERE build_id=?", [build_id]
        if doc_id:
            sql += " AND doc_id=?"
            args.append(doc_id)
        with self.conn() as c:
            return [dict(r) for r in c.execute(sql + " ORDER BY faiss_row", args)]

    def get_chunk(self, build_id: str, chunk_id: str) -> dict | None:
        with self.conn() as c:
            row = c.execute("SELECT * FROM chunks WHERE build_id=? AND chunk_id=?", (build_id, chunk_id)).fetchone()
        return dict(row) if row else None

    # ---- content items (the static task database) --------------------------------------------
    def upsert_content_item(self, item: dict, sha: str, approved: bool) -> str:
        """Insert or update one item. Returns 'added', 'updated' or 'unchanged'. An unchanged item keeps its
        approval flag; changed content takes the flag passed in (so edited content must be re-approved)."""
        with self.conn() as c:
            row = c.execute("SELECT content_sha256 FROM content_items WHERE item_id=?", (item["item_id"],)).fetchone()
            if row and row["content_sha256"] == sha:
                return "unchanged"
            c.execute(
                "INSERT OR REPLACE INTO content_items(item_id,item_type,key_stage,grade_level,title,content_version,"
                "review_status,approved,content_sha256,payload,imported_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (item["item_id"], item["item_type"], item["key_stage"], item["grade_level"], item["title"],
                 item.get("content_version"), item.get("review_status"), int(approved), sha,
                 json.dumps(item, ensure_ascii=False), now()))
            return "updated" if row else "added"

    @staticmethod
    def _content_row(row, with_payload: bool) -> dict:
        d = dict(row)
        d["approved"] = bool(d["approved"])
        payload = d.pop("payload", None)
        if with_payload:
            d["item"] = json.loads(payload)
        return d

    def get_content_item(self, item_id: str) -> dict | None:
        with self.conn() as c:
            row = c.execute("SELECT * FROM content_items WHERE item_id=?", (item_id,)).fetchone()
        return self._content_row(row, True) if row else None

    def list_content_items(self, approved: bool | None = None, grade_level=None, item_type=None,
                           with_payload: bool = False) -> list[dict]:
        where, args = [], []
        if approved is not None:
            where.append("approved=?")
            args.append(int(approved))
        for col, val in (("grade_level", grade_level), ("item_type", item_type)):
            if val:
                where.append(f"{col}=?")
                args.append(val)
        sql = "SELECT * FROM content_items" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY grade_level, item_id"
        with self.conn() as c:
            return [self._content_row(r, with_payload) for r in c.execute(sql, args)]

    def set_content_approved(self, item_id: str, approved: bool) -> bool:
        with self.conn() as c:
            return c.execute("UPDATE content_items SET approved=? WHERE item_id=?", (int(approved), item_id)).rowcount > 0

    def add_task_attempt(self, item_id: str, unit_id: str, response, correct, marks: int) -> None:
        with self.conn() as c:
            c.execute("INSERT INTO task_attempts(item_id,unit_id,response,correct,marks_awarded,created_at) VALUES(?,?,?,?,?,?)",
                      (item_id, unit_id, json.dumps(response, ensure_ascii=False),
                       None if correct is None else int(correct), marks, now()))
