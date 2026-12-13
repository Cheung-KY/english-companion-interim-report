"""Validation of content items before they enter the database. Returns a list of human-readable errors.

Task rules enforced here: Key Stage 1 and Key Stage 2; all five essential task features; a product; every question has
exactly one best answer and every other option is explained; fill-in questions have one slot per blank and are
answered by tapping words from a word box in KS1; KS2 may use typed answers; P2/P3 questions have an example for the feedback; feedback
text never uses the banned words; questions that refer back to a dialogue/story/menu point to it with `reference`; vocabulary tasks follow the
grade rules in VOCAB_RULES (set size, words shown at a time, sentence length, allowed activity types, pictures)."""
from __future__ import annotations

from app.content.feedback import BANNED
from app.content.grading import BLANK, normalize
from app.core.text import grade_rank

REQUIRED = ["item_id", "item_type", "key_stage", "grade_level", "title", "learning_targets", "task_features",
            "language_focus", "activities", "product_display"]
ITEM_TYPES = {"grammar_task", "vocabulary_exploration_task", "reading_comprehension_task", "role_play_scenario"}
FEATURES = ["purpose", "context", "mode_of_thinking_and_doing", "process", "product"]
STAGES = {"before", "during", "task", "after"}
KINDS = {"read", "questions", "role_play", "self_check"}
INPUTS = {"choice", "order", "order_items", "fill_blanks", "text"}

# Grade rules for vocabulary tasks (one set = one task). Sentence lengths are counted in words.
VOCAB_RULES = {
    1: {"words": (4, 6), "per_page": (1, 1), "sentences": (1, 1), "sentence_words": (4, 6), "definition": False, "max_units": 6,
        "styles": {"picture_matching", "riddle", "click_to_choose"}},
    2: {"words": (6, 8), "per_page": (2, 3), "sentences": (1, 2), "sentence_words": (6, 8), "definition": False, "max_units": 6,
        "styles": {"picture_matching", "riddle", "word_sentence_matching"}},
    3: {"words": (8, 10), "per_page": (2, 5), "sentences": (2, 2), "sentence_words": (3, 12), "definition": True, "max_units": 5,
        "styles": {"matching", "riddle", "correct_sentence", "word_box"}},
}
CHOICE_STYLES = {"picture_matching", "riddle", "click_to_choose", "word_sentence_matching", "matching", "correct_sentence"}


def _media_ok(m) -> bool:
    return isinstance(m, dict) and bool(m.get("alt")) and bool(m.get("image") or m.get("emoji"))


def _check_vocabulary(item: dict, errs: list[str]) -> None:
    rule = VOCAB_RULES.get(grade_rank(item["grade_level"], 0))
    if rule is None:
        return
    reads = [a for a in item["activities"] if a.get("kind") == "read" and a.get("display", {}).get("type") == "word_cards"]
    if len(reads) != 1:
        errs.append("a vocabulary task needs exactly one word_cards 'read' activity")
        return
    d = reads[0]["display"]
    words = d.get("words", [])
    lo, hi = rule["words"]
    if not lo <= len(words) <= hi:
        errs.append(f"{item['grade_level']} vocabulary sets have {lo} to {hi} words (this one has {len(words)})")
    plo, phi = rule["per_page"]
    if not plo <= d.get("per_page", 0) <= phi:
        errs.append(f"{item['grade_level']} shows {plo} to {phi} word(s) at a time (per_page is {d.get('per_page')})")
    for w in words:
        name = w.get("word", "?")
        if not (isinstance(w.get("picture"), dict) and w["picture"].get("image") and w["picture"].get("alt")):
            errs.append(f"word '{name}': needs a picture with an image path and alt text (a real photo)")
        ss = w.get("example_sentences", [])
        if not rule["sentences"][0] <= len(ss) <= rule["sentences"][1]:
            errs.append(f"word '{name}': needs {rule['sentences'][0]} to {rule['sentences'][1]} sentence(s)")
        for sent in ss:
            n = len(str(sent).split())
            if not rule["sentence_words"][0] <= n <= rule["sentence_words"][1]:
                errs.append(f"word '{name}': sentence '{sent}' has {n} words (allowed {rule['sentence_words'][0]} to {rule['sentence_words'][1]})")
        has_def = bool(str(w.get("definition", "")).strip())
        if rule["definition"] and not has_def:
            errs.append(f"word '{name}': {item['grade_level']} words need a simple definition")
        if not rule["definition"] and has_def:
            errs.append(f"word '{name}': {item['grade_level']} words show only the word, sentence(s) and picture (no definition)")
        if rule["definition"] and has_def and str(name).lower() in str(w["definition"]).lower():
            errs.append(f"word '{name}': the definition must not contain the word itself")
    for a in item["activities"]:
        if a.get("kind") != "questions":
            continue
        style = a.get("style")
        if style not in rule["styles"]:
            errs.append(f"activity {a.get('activity_id')}: style '{style}' is not allowed for {item['grade_level']} (allowed: {sorted(rule['styles'])})")
            continue
        units = a.get("units", [])
        if len(units) > rule["max_units"]:
            errs.append(f"activity {a.get('activity_id')}: keep activities short (at most {rule['max_units']} questions)")
        for u in units:
            want = "fill_blanks" if style == "word_box" else "choice"
            if u.get("input") != want:
                errs.append(f"unit {u.get('unit_id')}: a '{style}' activity uses {want} questions")
            if style == "picture_matching" and not u.get("picture_options"):
                errs.append(f"unit {u.get('unit_id')}: picture matching needs picture options")
            if style == "click_to_choose" and not u.get("picture"):
                errs.append(f"unit {u.get('unit_id')}: click-to-choose needs a picture")


def iter_units(item: dict):
    for a in item.get("activities", []):
        yield from a.get("units", [])


def _check_unit(u: dict, where: str, errs: list[str], key_stage: str) -> None:
    kind = u.get("input")
    if kind not in INPUTS:
        errs.append(f"{where}: unknown question type '{kind}'")
        return
    if kind == "text" and key_stage != "KS2":
        errs.append(f"{where}: typed answers are only allowed in KS2")
        return
    typing_allowed = key_stage == "KS2" and u.get("allow_typing") is True
    if u.get("allow_typing") and not typing_allowed:
        errs.append(f"{where}: allow_typing is only allowed in KS2")
    prompt = str(u.get("prompt", ""))
    if not prompt.strip():
        errs.append(f"{where}: missing prompt")
    if "picture" in u and not _media_ok(u["picture"]):
        errs.append(f"{where}: picture needs alt text and an image or emoji")
    if "marks" in u and not (isinstance(u["marks"], int) and u["marks"] > 0):
        errs.append(f"{where}: marks must be a positive integer")
    if not str(u.get("explanation", "")).strip():
        errs.append(f"{where}: missing explanation of the best answer")
    texts = [u.get("explanation", ""), u.get("example", ""), *(u.get("option_feedback") or {}).values(),
             *(u.get("blank_feedback") or {}).values(), *(u.get("mistakes") or {}).values()]
    for tx in texts:
        low = str(tx).lower()
        bad = [b for b in BANNED if b in low]
        if bad:
            errs.append(f"{where}: feedback must not use the words {bad}")

    if kind == "choice":
        opts = u.get("options") or []
        if len(opts) < 2 or len({normalize(o) for o in opts}) != len(opts):
            errs.append(f"{where}: needs at least 2 distinct options")
            return
        if "accept" in u:
            errs.append(f"{where}: exactly one best answer is allowed (remove 'accept')")
        if u.get("answer") not in opts:
            errs.append(f"{where}: the answer must be one of the options")
            return
        if prompt.count(BLANK) > 1:
            errs.append(f"{where}: a choice question can have at most one blank")
        wrong = {o for o in opts if o != u["answer"]}
        fb = u.get("option_feedback") or {}
        missing = [o for o in wrong if not str(fb.get(o, "")).strip()]
        extra = [k for k in fb if k not in wrong]
        if missing:
            errs.append(f"{where}: explain why these options are not correct: {missing}")
        if extra:
            errs.append(f"{where}: option_feedback has entries that are not wrong options: {extra}")
        if u.get("picture_options"):
            media = u.get("option_media") or {}
            if set(media) != set(opts) or not all(_media_ok(m) for m in media.values()):
                errs.append(f"{where}: every picture option needs a picture (image or emoji) and alt text")
    elif kind == "order":
        tiles = u.get("tiles", [])
        if len(tiles) < 2 or sorted(str(u.get("answer", "")).split()) != sorted(tiles):
            errs.append(f"{where}: tiles must be exactly the words of the answer")
    elif kind == "order_items":
        labels = [i.get("label") for i in u.get("items", [])]
        if len(labels) < 2 or len(set(labels)) != len(labels) or sorted(u.get("answer_order", [])) != sorted(labels):
            errs.append(f"{where}: answer_order must be a permutation of the item labels")
    elif kind == "fill_blanks":
        ans = u.get("answer")
        n = prompt.count(BLANK)
        if not isinstance(ans, list) or n < 1 or len(ans) != n or not all(str(a).strip() for a in ans):
            errs.append(f"{where}: needs one answer per blank ('{BLANK}'); the prompt has {n}")
            return
        box = u.get("word_box")
        if (not isinstance(box, list) or not box or len(box) <= len(ans)) and not typing_allowed:
            errs.append(f"{where}: fill-in questions need a word_box with at least one extra word (learners tap words; no typing)")
        if isinstance(box, list) and box:
            nb = {normalize(w) for w in box}
            if not {normalize(a) for a in ans} <= nb:
                errs.append(f"{where}: every answer must be in the word box")
            wrong = nb - {normalize(a) for a in ans}
            fb = {normalize(k) for k in (u.get("blank_feedback") or {})}
            fb.update(normalize(k) for k in (u.get("mistakes") or {}))
            legacy_wrong = ((u.get("feedback") or {}).get("wrong") or {})
            fb.update(normalize(k) for k in legacy_wrong if k != "_any")
            if wrong - fb and not legacy_wrong.get("_any"):
                errs.append(f"{where}: explain why these word-box words are not correct: {sorted(wrong - fb)}")
        accepts = u.get("accept")
        if accepts is not None and (
            not isinstance(accepts, list)
            or len(accepts) != len(ans)
            or any(
                not isinstance(options, list)
                or not options
                or not all(isinstance(option, str) and option.strip() for option in options)
                or normalize(ans[i]) not in {normalize(option) for option in options}
                for i, options in enumerate(accepts)
            )
        ):
            errs.append(f"{where}: accept must list valid answers for each blank")
    elif kind == "text":
        answer = u.get("answer")
        if not isinstance(answer, str) or not answer.strip():
            errs.append(f"{where}: text questions need a non-empty answer")
            return
        accepts = u.get("accept", [answer])
        if (
            not isinstance(accepts, list)
            or not accepts
            or not all(isinstance(option, str) and option.strip() for option in accepts)
            or normalize(answer) not in {normalize(option) for option in accepts}
        ):
            errs.append(f"{where}: accept must include the answer and any accepted alternatives")


def validate_item(item: dict) -> list[str]:
    errs: list[str] = []
    if not isinstance(item, dict):
        return ["item must be an object"]
    errs += [f"missing '{k}'" for k in REQUIRED if k not in item]
    if errs:
        return errs
    if item["item_type"] not in ITEM_TYPES:
        errs.append(f"item_type must be one of {sorted(ITEM_TYPES)}")
    # if item["key_stage"] != "KS1" or not (1 <= grade_rank(item["grade_level"], 0) <= 3):
    #     errs.append("only Key Stage 1 (P1 to P3) content is allowed")
    ks = item["key_stage"]
    rank = grade_rank(item["grade_level"], 0)
    if ks == "KS1":
        if not (1 <= rank <= 3):
            errs.append(f"grade_level {item['grade_level']} is not allowed for {ks}. Key Stage 1 content must be P1, P2 or P3.")
    elif ks == "KS2":
        if not (4 <= rank <= 6):
            errs.append(f"grade_level {item['grade_level']} is not allowed for {ks}. Key Stage 2 content must be P4, P5 or P6.")
    else:
        errs.append(f"key_stage {ks} is not allowed. Only Key Stage 1 and Key Stage 2 content is allowed.")        

    tf = item["task_features"]
    for f in FEATURES:
        if not tf.get(f):
            errs.append(f"task_features.{f} is missing: every task needs all five essential features")
    for s in tf.get("process", []):
        if not (s.get("student_action") and s.get("knowledge_and_skills_used")):
            errs.append("each process step needs student_action and knowledge_and_skills_used")
            break
    feedback = item.get("feedback")
    has_self_check = any(a.get("kind") == "self_check" for a in item["activities"])
    if not (isinstance(feedback, dict) and feedback.get("self_check_smileys")) and (
        item["key_stage"] != "KS2" or not has_self_check
    ):
        errs.append("feedback.self_check_smileys is missing")
    pd = item["product_display"]
    if not (isinstance(pd, dict) and pd.get("title") and pd.get("lines")):
        errs.append("product_display needs a title and a list of lines (what the learner has made)")
    acts = item["activities"]
    if not acts:
        errs.append("activities is empty")
    if item["item_type"] == "vocabulary_exploration_task":
        _check_vocabulary(item, errs)
    if not any(a.get("stage") == "task" for a in acts):
        errs.append("a task needs an activity in the 'task' stage")
    seen_a, seen_u = set(), set()
    for a in acts:
        aid = a.get("activity_id", "?")
        if aid in seen_a:
            errs.append(f"duplicate activity_id {aid}")
        seen_a.add(aid)
        if a.get("stage") not in STAGES or a.get("kind") not in KINDS:
            errs.append(f"activity {aid}: bad stage or kind")
        if a.get("kind") == "read" and not a.get("display"):
            errs.append(f"activity {aid}: read activities need display content")
        if a.get("kind") in ("questions", "role_play") and not a.get("units"):
            errs.append(f"activity {aid}: needs units")
        if a.get("kind") == "role_play" and not any(r.get("learner_role") for r in a.get("roles", [])):
            errs.append(f"activity {aid}: role play needs at least one learner role")
    read_before: set[str] = set()
    for a in acts:  # `reference` must name an earlier read activity
        if a.get("reference") and a["reference"] not in read_before:
            errs.append(f"activity {a.get('activity_id')}: reference must be an earlier 'read' activity")
        if a.get("kind") == "read":
            read_before.add(a.get("activity_id"))
    for u in iter_units(item):
        uid = u.get("unit_id", "?")
        if uid in seen_u:
            errs.append(f"duplicate unit_id {uid}")
        seen_u.add(uid)
        _check_unit(u, f"unit {uid}", errs, item["key_stage"])
        if item["key_stage"] == "KS1" and grade_rank(item["grade_level"], 3) >= 2 and not str(u.get("example", "")).strip():
            errs.append(f"unit {uid}: P2 and P3 questions need an 'example' for the feedback")
    for a in acts:  # role-play scripts must point at real units
        for t in a.get("script", []):
            if t.get("unit_id") and t["unit_id"] not in seen_u:
                errs.append(f"script turn {t.get('turn')} points to unknown unit {t['unit_id']}")
    return errs
