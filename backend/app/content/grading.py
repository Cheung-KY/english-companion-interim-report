"""Server-side checking of one question. Pure functions (no database, no web framework).

Every question has exactly ONE best answer. Unit `input` kinds:
  choice       options + answer; `option_feedback` says why each other option is not correct
  order        tiles -> one sentence
  order_items  items with labels -> one correct order (partial marks per position)
  fill_blanks  one slot per blank ('____'), filled by tapping words from the word box (no typing); one best word per blank"""
from __future__ import annotations

from app.core.errors import BadRequest

BLANK = "____"


def normalize(s) -> str:
    return " ".join(str(s).casefold().split())


def unit_marks(unit: dict) -> int:
    if "marks" in unit:
        return int(unit["marks"])
    return {"choice": 1, "order": 1, "order_items": len(unit.get("items", [])),
            "fill_blanks": len(unit.get("answer", [])), "text": 1}.get(unit["input"], 1)


def fill_in(prompt: str, words: list[str]) -> str:
    out = prompt
    for w in words:
        out = out.replace(BLANK, w, 1)
    return out


def _result(correct, awarded, possible, answer, explanation=None, option_feedback=None, hint=None) -> dict:
    return {"correct": correct, "marks_awarded": awarded, "marks_possible": possible, "answer": answer,
            "explanation": explanation, "option_feedback": option_feedback, "hint": hint}


def check_unit(unit: dict, response) -> dict:
    kind, marks, expl = unit["input"], unit_marks(unit), unit.get("explanation")

    if kind == "text":
        if not isinstance(response, str) or not response.strip():
            raise BadRequest("Please type an answer.")
        accepted = unit.get("accept") or [unit["answer"]]
        ok = normalize(response) in {normalize(option) for option in accepted}
        mistakes = {normalize(word): text for word, text in (unit.get("mistakes") or {}).items()}
        return _result(ok, marks if ok else 0, marks, unit["answer"], expl,
                       hint=mistakes.get(normalize(response)) or unit.get("hint"))

    if kind == "choice":
        by_norm = {normalize(o): o for o in unit["options"]}
        chosen = by_norm.get(normalize(response))
        if chosen is None:
            raise BadRequest("Please choose one of the options.")
        ok = chosen == unit["answer"]
        return _result(ok, marks if ok else 0, marks, unit["answer"], expl,
                       None if ok else unit.get("option_feedback", {}).get(chosen))

    if kind == "order":
        ok = normalize(response) == normalize(unit["answer"])
        return _result(ok, marks if ok else 0, marks, unit["answer"], expl)

    if kind == "order_items":
        labels = [str(x).strip().upper() for x in (response if isinstance(response, list) else str(response).split(",")) if str(x).strip()]
        expected = unit["answer_order"]
        right = sum(1 for a, b in zip(labels, expected) if a == b)
        ok = labels == expected
        return _result(ok, right if not ok else marks, marks, ", ".join(expected), expl,
                       hint=None if ok else f"{right} of {len(expected)} are in the right place.")

    if kind == "fill_blanks":
        answer = unit["answer"]
        words = [str(w).strip() for w in (response if isinstance(response, list) else [response])]
        if len(words) != len(answer) or any(not w for w in words):
            raise BadRequest("Please fill in every box.")
        accepted = unit.get("accept") or [[a] for a in answer]
        right = [
            normalize(word) in {normalize(option) for option in accepted[i]}
            for i, word in enumerate(words)
        ]
        fb = {normalize(k): v for k, v in unit.get("blank_feedback", {}).items()}
        fb.update({normalize(k): v for k, v in (unit.get("mistakes") or {}).items()})
        answers = {normalize(a) for a in answer}
        hints = []
        for w, good in zip(words, right):
            if good:
                continue
            nw = normalize(w)
            if nw in fb:
                hints.append(fb[nw])
            elif nw in answers:
                hints.append("That word belongs in the other box.")
        ok = all(right)
        return _result(ok, sum(right), marks, fill_in(unit["prompt"], answer), expl,
                       hint=" ".join(dict.fromkeys(hints)) or None)

    raise BadRequest(f"Unknown question type: {kind}")
