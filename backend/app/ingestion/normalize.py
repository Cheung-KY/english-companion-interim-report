import re
import unicodedata


def normalize_text(text: str) -> str:
    """Canonical text. ALL character offsets in this project refer to this normalised form."""
    t = unicodedata.normalize("NFC", text)
    t = t.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    t = re.sub(r"[ \t]+\n", "\n", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()
