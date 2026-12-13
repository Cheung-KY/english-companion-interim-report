"""What the learner may see. Answer keys, explanations and option feedback never leave the server until a
question has been checked."""
from __future__ import annotations

from app.content.grading import unit_marks
from app.content.schema import iter_units

_UNIT_KEYS = ("unit_id", "input", "prompt", "options", "tiles", "items", "picture", "picture_options", "option_media", "word_box", "allow_typing")  # never: answer, explanation, example, feedback
_ACT_KEYS = ("activity_id", "stage", "kind", "style", "title", "instruction", "card", "reference")


def public_unit(u: dict) -> dict:
    d = {k: u[k] for k in _UNIT_KEYS if k in u}
    d["marks"] = unit_marks(u)
    return d


def public_activity(a: dict) -> dict:
    d = {k: a[k] for k in _ACT_KEYS if k in a}
    kind = a["kind"]
    if kind == "read":
        d["display"] = a["display"]
    elif kind == "role_play":
        d.update(roles=a["roles"], script=a["script"])
    elif kind == "self_check":
        d["items"] = a["items"]
    if "units" in a:
        d["units"] = [public_unit(u) for u in a["units"]]
    return d


def total_marks(item: dict) -> int:
    return sum(unit_marks(u) for u in iter_units(item))


def summary(item: dict) -> dict:
    lt, tf = item["learning_targets"], item["task_features"]
    return {"item_id": item["item_id"], "item_type": item["item_type"], "title": item["title"],
            "grade_level": item["grade_level"],
            "module": item.get("module"), "unit": item.get("unit"), "theme": item.get("theme"), "purpose": tf["purpose"],
            "strand": lt["strand"], "total_marks": total_marks(item), "n_activities": len(item["activities"])}


def public_task(item: dict) -> dict:
    lt, tf = item["learning_targets"], item["task_features"]
    return {**summary(item), "learning_target": {"strand": lt["strand"], "wording": lt.get("target_wording_from_guide"),
                                                 "objectives": lt.get("objectives_paraphrased", [])},
            "task_features": {k: tf[k] for k in ("purpose", "context", "mode_of_thinking_and_doing", "product")},
            "process": [{"step": s["step"], "stage": s["stage"], "student_action": s["student_action"]} for s in tf["process"]],
            "activities": [public_activity(a) for a in item["activities"]]}


def product_view(item: dict) -> dict:
    """The finished product, shown only at the end of a task (it contains the answers)."""
    return {"title": item["product_display"]["title"], "lines": item["product_display"]["lines"],
            "description": item["task_features"]["product"]}


def find_unit(item: dict, unit_id: str) -> dict | None:
    return next((u for u in iter_units(item) if u.get("unit_id") == unit_id), None)
