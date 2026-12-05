"""Small text helpers shared by retrieval, evidence and exercise generation."""
import re

STOPWORDS = frozenset(
    "a an the is are was were am be been to of in on at for from with and or but not no do does did "
    "can could will would what which who whom when where why how this that these those it its i you he "
    "she we they me my your his her our their there here as by about into than then so if".split()
)
_WORD = re.compile(r"[A-Za-z0-9']+")


def tokenize(text: str) -> list[str]:
    return [m.group().lower() for m in _WORD.finditer(text)]


def stem(word: str) -> str:
    """Very crude stemmer: good enough to match cat/cats, box/boxes, play/played for highlighting."""
    w = word.lower().strip("'")
    if len(w) > 4 and w.endswith("ies"):
        w = w[:-3] + "y"
    elif len(w) > 5 and w.endswith("ing"):
        w = w[:-3]
    elif len(w) > 4 and w.endswith("ed"):
        w = w[:-2]
    elif len(w) > 4 and w.endswith("es") and w[-3] in "sxz":
        w = w[:-2]
    elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    if len(w) > 3 and w.endswith("e"):
        w = w[:-1]
    return w


def grade_rank(grade: str | None, default: int = 6) -> int:
    """'P3' -> 3. Unknown values fall back to `default`."""
    try:
        return int(str(grade).strip().upper().lstrip("P"))
    except (ValueError, TypeError):
        return default
