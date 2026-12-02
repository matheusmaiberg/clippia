"""Registro de experimentos: 1 linha JSON por execução em runs/registro.jsonl.

Guarda o sha1 do script que rodou (sem git, é a única forma de saber qual versão gerou o quê).
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from .atomicio import append_jsonl
from .hashing import sha1_file


def log_run(registro: Path, *, run_id: str, method: str, script: Path, out_path: Path,
            params: dict[str, Any], inputs_sha1: dict[str, str], metrics: dict[str, Any] | None = None,
            executor: str = "codigo", wall_s: float | None = None, notas: str = "") -> None:
    append_jsonl(registro, {
        "run_id": run_id, "date": datetime.now().isoformat(timespec="seconds"),
        "method": method, "executor": executor, "script": script.name,
        "script_sha1": sha1_file(script), "inputs_sha1": inputs_sha1, "params": params,
        "out_path": out_path.as_posix(), "metrics": metrics or {}, "wall_s": wall_s, "notas": notas,
    })
