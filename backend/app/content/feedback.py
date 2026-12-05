"""Feedback text for one checked answer. Written once here so that every question type (choice, order,
order_items, fill_blanks, role-play) gets the same style.

Hard rules: always start with 'Correct!' or 'Not correct.'; always show the correct answer in **bold**;
never use the banned words. Length and style by grade:
  P1  very short          correct: 'Correct! **answer**'     wrong: 'Not correct. The answer is **answer**.' + one very short reason
  P2  short + simple      correct: + one short reason         wrong: + one short reason and ONE example (2 lines)
  P3  clear explanation   correct: + a clear explanation      wrong: + clear reason, then an example (2-3 lines)
The pieces come from the content: `explanation`, `option_feedback` / `blank_feedback` / hint, and `example`."""
from __future__ import annotations

import re

from app.core.text import grade_rank

BANNED = ("nearly", "almost", "not the best", "try again", "not quite right")


def _answer_text(unit: dict, res: dict) -> tuple[str, bool]:
    if unit["input"] == "fill_blanks":
        words = [f"**{w}**" for w in unit["answer"]]
        return (words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]), len(words) > 1
    return f"**{res['answer']}**", False


def compose_feedback(grade_level: str, unit: dict, res: dict) -> str:
    grade = grade_rank(grade_level, 3)
    answer, plural = _answer_text(unit, res)
    why = (unit.get("explanation") or "").strip()
    reason = (res.get("option_feedback") or res.get("hint") or "").strip()
    example = (unit.get("example") or "").strip()

    if res["correct"]:
        return f"Correct! {answer}" if grade <= 1 or not why else f"Correct! {answer}\n{why}"

    stop = "" if re.search(r"[.!?]\*\*$", answer) else "."  # no double full stop after an answer like **No, I don't.**
    head = f"Not correct. {'The answers are' if plural else 'The answer is'} {answer}{stop}"
    if grade <= 1:
        return " ".join(x for x in (head, reason or why) if x)
    if grade == 2:
        second = " ".join(x for x in (reason or why, f"Example: {example}" if example else "") if x)
        return head + ("\n" + second if second else "")
    lines = [head]
    clear = " ".join(x for x in (reason, why) if x)
    if clear:
        lines.append(clear)
    if example:
        lines.append(f"Example: {example}")
    return "\n".join(lines)
