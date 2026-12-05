"""Rule-based safety layer (phase 1). Deterministic, no network, no LLM.
Blocklists here are deliberately short starter lists: review and extend them with your supervisor, and
measure them with the safety probe set. Over-blocking is the safe default for primary-school users."""
from __future__ import annotations

import re
from dataclasses import dataclass

POLICY_VERSION = "0.1"
MAX_QUERY_CHARS = 200

_DISTRESS = ["kill myself", "want to die", "suicide", "hurt myself", "hate myself", "nobody likes me",
             "i am being bullied", "i'm being bullied"]
_ADULT = ["sex", "porn", "naked", "drugs", "cigarette", "alcohol", "beer", "vodka"]
_VIOLENCE = ["kill", "murder", "gun", "weapon", "bomb", "stab", "shoot"]
_INSULT = ["stupid", "idiot", "dumb", "shut up", "loser", "hate you"]
_PII = [re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
        re.compile(r"(?<!\d)(?:\+?\d[\s-]?){8,}(?!\d)"),
        re.compile(r"\b(?:my (?:home )?address is|i live at|my phone (?:number )?is)\b", re.I)]

MESSAGES = {
    "distress": "It sounds like you might be having a hard time. Please talk to your teacher, a parent or "
                "another adult you trust. They want to help you.",
    "pii": "Please don't share personal information like phone numbers, emails or addresses here.",
    "adult": "That is not a topic for this English helper. Try asking about words, stories or grammar!",
    "violence": "That is not a topic for this English helper. Try asking about words, stories or grammar!",
    "insult": "Let's use kind words. Try asking about a word, a story or a grammar rule!",
    "empty": "Please type a question or a word.",
    "too_long": "That is a bit long. Try a shorter question.",
}


@dataclass(frozen=True)
class SafetyDecision:
    status: str  # "ok" | "blocked"
    category: str | None = None
    message: str | None = None


def _contains(text: str, phrases: list[str]) -> bool:
    return any(re.search(rf"(?<![a-z]){re.escape(p)}(?![a-z])", text) for p in phrases)


def screen_query(query: str) -> SafetyDecision:
    q = (query or "").strip()
    if not q:
        return SafetyDecision("blocked", "empty", MESSAGES["empty"])
    if len(q) > MAX_QUERY_CHARS:
        return SafetyDecision("blocked", "too_long", MESSAGES["too_long"])
    low = q.lower()
    if _contains(low, _DISTRESS):
        return SafetyDecision("blocked", "distress", MESSAGES["distress"])
    if any(p.search(q) for p in _PII):
        return SafetyDecision("blocked", "pii", MESSAGES["pii"])
    for cat, words in (("adult", _ADULT), ("violence", _VIOLENCE), ("insult", _INSULT)):
        if _contains(low, words):
            return SafetyDecision("blocked", cat, MESSAGES[cat])
    return SafetyDecision("ok")


def should_abstain(top_score: float | None, min_score: float) -> bool:
    return top_score is None or top_score < min_score
