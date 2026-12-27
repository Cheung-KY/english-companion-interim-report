"""Duplicate-lesson/ title checks that allow reuse only across grade levels."""
import unicodedata


def normalise(text: str) -> str:
    """Ignore differences in line endings, spacing, letter case and a leading BOM."""
    text = unicodedata.normalize("NFKC", text).replace("\ufeff", "")
    return " ".join(text.split()).casefold()


def find_duplicate_title(documents, title, exclude_doc_id=None):
    """Return the existing title when another lesson already uses it."""
    wanted = normalise(title)
    for document in documents:
        if document["doc_id"] != exclude_doc_id and normalise(document["title"]) == wanted:
            return document["title"]
    return None


def find_duplicate(documents, text, grade_level, content_type, topic, exclude_doc_id=None):
    """Return the title of a clashing lesson, or None.

    Documents with matching text are reusable only when their topic and type match
    and their grade level differs.
    exclude_doc_id: the lesson being edited, so it does not clash with itself.
    """
    wanted = normalise(text)
    wanted_topic = normalise(topic or "")
    wanted_type = normalise(content_type)
    for document in documents:
        if document["doc_id"] == exclude_doc_id or normalise(document["text"]) != wanted:
            continue
        same_topic = normalise(document.get("topic") or "") == wanted_topic
        same_type = normalise(document["content_type"]) == wanted_type
        if not same_topic or not same_type or document["grade_level"] == grade_level:
            return document["title"]
    return None


def duplicate_message(title: str) -> str:
    return f"This content already exists in \"{title}\". Please edit or delete the existing lesson first."


def duplicate_title_message(title: str) -> str:
    return f'The title "{title}" already exists.'
