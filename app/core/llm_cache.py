"""Cache em disco das respostas do LLM: <campanha>/.cache/llm/<sha1>.json. Hit = 0 requisição.

Chave = sha1(modelo + prompt_id + prompt_sha1 + entrada normalizada + parâmetros). Nada de chave de API no arquivo.
"""
from __future__ import annotations

from pathlib import Path

from .atomicio import read_json, write_json
from .hashing import sha1_json


def key(model: str, prompt_id: str, prompt_sha1: str, entrada: str, params: dict) -> str:
    norm = " ".join(str(entrada).split())
    return sha1_json({"model": model, "prompt_id": prompt_id, "prompt_sha1": prompt_sha1, "input": norm, "params": params})


def get(cache_llm: Path, k: str) -> dict | None:
    p = Path(cache_llm) / f"{k}.json"
    if not p.exists():
        return None
    try:
        return read_json(p)
    except ValueError:
        return None


def put(cache_llm: Path, k: str, doc: dict) -> None:
    write_json(Path(cache_llm) / f"{k}.json", doc, indent=1)
