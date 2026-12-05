"""Settings loaded from backend/configs/app.toml (stdlib tomllib, no extra dependency)."""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # repository root


@dataclass(frozen=True)
class Settings:
    root: Path
    data_dir: Path
    db_path: Path
    index_dir: Path
    web_dir: Path
    chunker: dict
    embedder: dict
    retrieval: dict
    content: dict
    llm_enabled: bool = False  # phase 1: no online LLM is ever called

    @property
    def corpus_dir(self) -> Path:
        return self.data_dir / "corpus"

    @property
    def vocab_path(self) -> Path:
        return self.data_dir / "vocab" / "vocabulary.json"

    @property
    def content_path(self) -> Path:
        """Seed file for the static task database (data/content/ks1_static_content.json)."""
        return self.data_dir / "content" / "ks1_static_content.json"


def load_settings(config_path: str | Path | None = None, **overrides) -> Settings:
    path = Path(config_path or os.environ.get("COMPANION_CONFIG") or ROOT / "backend" / "configs" / "app.toml")
    cfg = tomllib.loads(path.read_text(encoding="utf-8"))
    paths = cfg.get("paths", {})

    def p(key: str, default: str) -> Path:
        v = Path(overrides.get(key) or paths.get(key, default))
        return v if v.is_absolute() else ROOT / v

    return Settings(
        root=ROOT,
        data_dir=p("data_dir", "data"),
        db_path=p("db_path", "data/app.sqlite"),
        index_dir=p("index_dir", "data/indexes"),
        web_dir=p("web_dir", "web"),
        chunker={**cfg.get("chunker", {}), **overrides.get("chunker", {})},
        embedder={**cfg.get("embedder", {}), **overrides.get("embedder", {})},
        retrieval={**cfg.get("retrieval", {}), **overrides.get("retrieval", {})},
        content={**cfg.get("content", {}), **overrides.get("content", {})},
    )
