"""List the picture files the learning tasks expect, and which ones are still missing.
Missing pictures are not an error: the page shows the emoji fallback until a real photo is added.
    python scripts/check_pictures.py"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
data = json.loads((ROOT / "data" / "content" / "ks1_static_content.json").read_text(encoding="utf-8"))


def pictures(node):
    if isinstance(node, dict):
        if "alt" in node and "image" in node:
            yield node["image"], node["alt"]
        for v in node.values():
            yield from pictures(v)
    elif isinstance(node, list):
        for v in node:
            yield from pictures(v)


wanted = {}
for item in data["items"]:
    for image, alt in pictures(item):
        wanted.setdefault(image, (alt, set()))[1].add(item["item_id"])
missing = 0
for image, (alt, items) in sorted(wanted.items()):
    ok = (WEB / image.lstrip("/")).is_file()
    missing += not ok
    print(f"{'ok     ' if ok else 'MISSING'}  {image:38} {alt:28} {', '.join(sorted(items))}")
print(f"\n{len(wanted) - missing} of {len(wanted)} picture files present. Add the missing photos to {WEB / 'assets/img/vocab'}.")
sys.exit(0)
