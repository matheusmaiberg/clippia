"""Hashes para chaves de cache e rastreio de versão (o projeto não é repositório git)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def sha1_bytes(b: bytes) -> str:
    return hashlib.sha1(b).hexdigest()


def sha1_text(s: str) -> str:
    return sha1_bytes(s.encode("utf-8"))


def sha1_json(obj: Any) -> str:
    return sha1_text(json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")))


def sha1_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha1()
    with path.open("rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()
