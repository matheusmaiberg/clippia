"""E/S atômica: grava em .tmp e renomeia (processo que morre nunca deixa JSON truncado)."""
from __future__ import annotations

import json
import os
import threading
import uuid
from pathlib import Path
from typing import Any, Iterator

_APPEND_JSONL_LOCK = threading.RLock()


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def write_bytes(path: Path, data: bytes, *, replace: bool = True, unique: bool = False, fsync: bool = False) -> None:
    """Bytes ao lado + publicação atômica (semântica do vault do scraper).

    ``unique``: tmp ``<nome>.<pid>.<uuid>.tmp`` aberto ``xb`` (default: tmp
    fixo ``<nome>.tmp`` truncado). ``fsync`` opt-in: flush + fsync antes de
    publicar. ``replace=False``: rename não-sobrescrevente (Windows) ou
    hard-link + unlink (POSIX) — destino existente levanta ``FileExistsError``.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp") if unique else path.with_name(path.name + ".tmp")
    try:
        with tmp.open("xb" if unique else "wb") as handle:
            handle.write(data)
            handle.flush()
            if fsync:
                os.fsync(handle.fileno())
        if replace:
            os.replace(tmp, path)
        elif os.name == "nt":
            os.rename(tmp, path)
        else:
            os.link(tmp, path)
            tmp.unlink()
    finally:
        if tmp.exists():
            tmp.unlink()


def write_json(path: Path, obj: Any, indent: int | None = None) -> None:
    seps = None if indent else (",", ":")
    write_text(path, json.dumps(obj, ensure_ascii=False, indent=indent, separators=seps) + "\n")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_phase(run: Path, pid: str) -> dict | None:
    """Wrapper da fase `pid` de um run do swarm: `<id>.phase.json`; cai nos nomes antigos
    (`<id>_fase.json`, e `<id>.json` só se tiver cara de wrapper (`phase`/`data`), nunca o doc de domínio)."""
    run = Path(run)
    for nome in (f"{pid}.phase.json", f"{pid}_fase.json", f"{pid}.json"):
        p = run / nome
        if not p.is_file():
            continue
        doc = read_json(p)
        if nome.endswith(".phase.json") or nome.endswith("_fase.json") or (isinstance(doc, dict) and ("phase" in doc or "data" in doc)):
            return doc
    return None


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
