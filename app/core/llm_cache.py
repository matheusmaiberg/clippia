"""Cache em disco das respostas do LLM: <campanha>/.cache/llm/<sha1>.json. Hit = 0 requisição.

Chave = sha1(modelo + prompt_id + prompt_sha1 + entrada normalizada + parâmetros [+ sha1 de cada imagem]).
O campo "image_sha1s" só entra no hash quando há imagens: chamadas só-texto produzem a MESMA chave de antes
(nenhuma invalidação de cache em disco). Nada de chave de API no arquivo.
"""
from __future__ import annotations

from pathlib import Path

from .atomicio import read_json, write_json
from .hashing import sha1_json


def key(model: str, prompt_id: str, prompt_sha1: str, entrada: str, params: dict, image_sha1s: list[str] | None = None) -> str:
    norm = " ".join(str(entrada).split())
    d = {"model": model, "prompt_id": prompt_id, "prompt_sha1": prompt_sha1, "input": norm, "params": params}
    if image_sha1s:
        d["image_sha1s"] = list(image_sha1s)
    return sha1_json(d)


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
