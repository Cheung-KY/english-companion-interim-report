"""Basic keyword retrieval over the task database (no embeddings, no database access: the caller passes the
stored items).

What is searched: only what a learner could see: the title, the purpose, the theme / module / unit, the target
words, and the text of the task (context, product, steps, dialogue, story, word cards, questions and their options).
Answer keys, explanations, option feedback and examples are never searched, so a search cannot reveal answers.

How it works: the query is split into words, very common words are dropped, and each word is reduced to a crude stem
(umbrellas -> umbrella). A task matches when at least one query word occurs in it. Ranking: tasks that match more of
the query words come first; then a score where a match in the title counts most, then purpose, words, theme, text."""
from __future__ import annotations

from app.content.views import public_task
from app.core.errors import BadRequest
from app.core.text import STOPWORDS, stem, tokenize
from app.retrieval.evidence import highlight_ranges

FIELD_WEIGHTS = {"title": 5, "purpose": 3, "words": 3, "theme": 2, "text": 1}
MAX_QUERY_CHARS = 100
MAX_TERMS = 8
SNIPPET_CHARS = 160
# Keys whose values are identifiers, paths or markers, not text a learner reads.
_SKIP_KEYS = {"image", "emoji", "unit_id", "activity_id", "word_id", "input", "kind", "stage", "style", "type",
              "role", "role_id", "reference", "function", "turn", "step", "picture_options", "marks"}


def _strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for key, value in node.items():
            if key not in _SKIP_KEYS:
                yield from _strings(value)
    elif isinstance(node, list):
        for value in node:
            yield from _strings(value)


def searchable_fields(item: dict) -> dict[str, list[str]]:
    """Field name -> strings. Built from the learner view of the task, which has no answer keys."""
    pub = public_task(item)
    tf = pub["task_features"]
    words: list[str] = []
    for act in pub["activities"]:
        d = act.get("display") or {}
        words += [w["word"] for w in d.get("words", [])] + [m["item"] for m in d.get("menu", [])]
    rest = {k: v for k, v in tf.items() if k != "purpose"}
    return {
        "title": [pub["title"]],
        "purpose": [tf["purpose"]],
        "words": words,
        "theme": [x for x in (pub.get("theme"), pub.get("module"), pub.get("unit")) if x],
        "text": list(_strings([rest, pub["learning_target"], pub["process"], pub["activities"]])),
    }


def query_terms(query: str) -> list[str]:
    terms = [stem(t) for t in tokenize(query) if t not in STOPWORDS]
    return list(dict.fromkeys(terms))[:MAX_TERMS]


def _stems(strings: list[str]) -> list[str]:
    return [stem(t) for s in strings for t in tokenize(s)]


def make_snippet(text: str, query: str, width: int = SNIPPET_CHARS) -> tuple[str, list[list[int]]]:
    """A short piece of `text` around the first match, with the highlight ranges inside the returned snippet."""
    ranges = highlight_ranges(text, query)
    if len(text) <= width:
        return text, ranges
    first = ranges[0][0] if ranges else 0
    start = text.rfind(" ", 0, max(0, first - 40)) + 1 if first > 40 else 0
    end = start + width
    nxt = text.find(" ", end)
    end = len(text) if nxt == -1 else nxt
    body = text[start:end]
    prefix, suffix = ("…" if start > 0 else ""), ("…" if end < len(text) else "")
    return prefix + body + suffix, [[a + len(prefix), b + len(prefix)] for a, b in highlight_ranges(body, query)]


def _best_snippet(fields: dict[str, list[str]], terms: list[str], query: str) -> tuple[str, list[list[int]]]:
    """Prefer a sentence-sized string from the purpose/text that holds the most query words; else the purpose."""
    best, best_n = None, 0
    for s in fields["purpose"] + fields["text"]:
        n = len(set(_stems([s])) & set(terms))
        if n > best_n:
            best, best_n = s, n
    return make_snippet(best if best is not None else fields["purpose"][0], query)


def search_tasks(rows: list[dict], query: str, limit: int = 20) -> dict:
    """`rows`: stored task rows ({"item": {...}, "approved": bool}). The caller decides which rows may be searched."""
    q = (query or "").strip()
    if not q:
        raise BadRequest("Type a word to search for.")
    if len(q) > MAX_QUERY_CHARS:
        raise BadRequest(f"That search is too long (at most {MAX_QUERY_CHARS} characters).")
    terms = query_terms(q)
    if not terms:
        return {"query": q, "terms": [], "count": 0, "results": [],
                "message": "That search only has very common words. Try a more specific word, such as a topic or an animal."}
    results = []
    for row in rows:
        item = row["item"]
        fields = searchable_fields(item)
        stems_by_field = {name: _stems(strings) for name, strings in fields.items()}
        matched, hit_fields, score = [], [], 0.0
        for term in terms:
            for name, stems in stems_by_field.items():
                n = stems.count(term)
                if n:
                    score += FIELD_WEIGHTS[name] * (1 + 0.25 * min(n - 1, 3))   # a few repeats help a little
                    if term not in matched:
                        matched.append(term)
                    if name not in hit_fields:
                        hit_fields.append(name)
        if not matched:
            continue
        snippet, highlights = _best_snippet(fields, terms, q)
        results.append({"item_id": item["item_id"], "title": item["title"], "item_type": item["item_type"],
                        "grade_level": item["grade_level"], "approved": bool(row.get("approved", True)),
                        "score": round(score, 2), "matched_terms": matched,
                        "matched_fields": sorted(hit_fields, key=list(FIELD_WEIGHTS).index),
                        "snippet": snippet, "highlights": highlights})
    results.sort(key=lambda r: (-len(r["matched_terms"]), -r["score"], r["title"]))
    return {"query": q, "terms": terms, "count": len(results), "results": results[:limit]}
