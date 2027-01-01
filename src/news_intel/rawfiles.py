"""Raw landing files: one JSON object per line, written once and never edited."""

import json
from collections.abc import Iterable
from pathlib import Path

FIELDS = ("source", "title", "url", "published", "section", "fetched_at")


def write(path: Path, records: Iterable[dict[str, str | None]]) -> int:
    """Write records atomically. Only the listed fields are ever stored."""
    lines = [json.dumps({k: r.get(k) for k in FIELDS}, ensure_ascii=False) for r in records]
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
    temporary.replace(path)
    return len(lines)
