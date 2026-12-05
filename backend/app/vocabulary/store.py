"""Vocabulary word cards loaded from data/vocab/vocabulary.json."""
from __future__ import annotations

import json
import random
from pathlib import Path

from app.core.errors import NotFound
from app.core.text import grade_rank


class VocabStore:
    def __init__(self, path: Path):
        self.words: list[dict] = json.loads(Path(path).read_text(encoding="utf-8"))["words"]
        self._by_word = {w["word"].lower(): w for w in self.words}

    def topics(self) -> list[dict]:
        counts: dict[str, int] = {}
        for w in self.words:
            counts[w["topic"]] = counts.get(w["topic"], 0) + 1
        return [{"topic": t, "count": n} for t, n in sorted(counts.items())]

    def list(self, topic: str | None = None, max_grade: int | None = None, q: str | None = None) -> list[dict]:
        out = []
        for w in self.words:
            if topic and w["topic"] != topic:
                continue
            if max_grade and grade_rank(w["grade_level"]) > max_grade:
                continue
            if q and q.lower() not in w["word"].lower():
                continue
            out.append(w)
        return out

    def get(self, word: str) -> dict:
        w = self._by_word.get(word.strip().lower())
        if not w:
            raise NotFound(f"The word “{word}” is not in the word list yet.")
        return w

    def related(self, word: dict, n: int = 5) -> list[str]:
        return [w["word"] for w in self.words if w["topic"] == word["topic"] and w["word"] != word["word"]][:n]

    def distractors(self, word: dict, n: int, rng: random.Random, same_topic: bool = True) -> list[str]:
        """Wrong answers: same part of speech first, then anything else. `same_topic=True` suits
        definition questions; fill-the-gap sentences use `same_topic=False` so that a distractor from the
        same topic does not also fit the sentence."""
        others = [w for w in self.words if w["word"] != word["word"]]
        same_pos = [w for w in others if w["pos"] == word["pos"]]
        first = [w for w in same_pos if (w["topic"] == word["topic"]) == same_topic]
        tiers = [[w["word"] for w in first], [w["word"] for w in same_pos], [w["word"] for w in others]]
        chosen: list[str] = []
        for tier in tiers:
            pool = [x for x in tier if x not in chosen]
            rng.shuffle(pool)
            chosen += pool[: n - len(chosen)]
            if len(chosen) == n:
                break
        return chosen
