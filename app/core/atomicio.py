"""E/S atômica: grava em .tmp e renomeia (processo que morre nunca deixa JSON truncado)."""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Iterator

_APPEND_JSONL_LOCK = threading.RLock()


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def write_json(path: Path, obj: Any, indent: int | None = None) -> None:
    seps = None if indent else (",", ":")
    write_text(path, json.dumps(obj, ensure_ascii=False, indent=indent, separators=seps) + "\n")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def append_jsonl(path: Path, obj: Any) -> None:
    """Append JSONL atomically: write `.tmp` beside `path`, fsync, then `os.replace`.

    Output remains one JSON object per line; callers need not open append mode.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=str) + "\n"
    with _APPEND_JSONL_LOCK:
        existing = path.read_bytes() if path.exists() else b""
        tmp = path.with_name(path.name + ".tmp")
        with tmp.open("w", encoding="utf-8", newline="\n") as f:
            if existing:
                f.write(existing.decode("utf-8"))
            f.write(line)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)


def read_jsonl(path: Path) -> Iterator[Any]:
    if not path.exists():
        return
    with path.open(encoding="utf-8-sig") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)
