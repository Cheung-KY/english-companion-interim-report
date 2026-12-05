"""Load the curated corpus from data/corpus/manifest.json."""
from __future__ import annotations

import json
from pathlib import Path

from app.core.hashing import sha256_text
from app.ingestion.normalize import normalize_text


def build_document(doc_id: str, text: str, *, title: str, grade_level: str, content_type: str,
                   topic: str | None, licence: str, approved: bool, source_path: str = "") -> dict:
    norm = normalize_text(text)
    return {
        "doc_id": doc_id, "title": title, "grade_level": grade_level, "content_type": content_type,
        "topic": topic, "licence": licence, "approved": bool(approved), "text": norm,
        "text_sha256": sha256_text(norm), "source_path": source_path,
    }


def load_manifest(corpus_dir: Path) -> list[dict]:
    manifest = json.loads((corpus_dir / "manifest.json").read_text(encoding="utf-8"))
    docs = []
    for m in manifest["documents"]:
        text = (corpus_dir / "raw" / m["file"]).read_text(encoding="utf-8")
        docs.append(build_document(
            m["doc_id"], text, title=m["title"], grade_level=m["grade_level"],
            content_type=m["content_type"], topic=m.get("topic"), licence=m.get("licence", "unknown"),
            approved=m.get("approved", False), source_path=f"raw/{m['file']}"))
    return docs
