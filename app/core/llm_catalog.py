"""Catálogo PÚBLICO de modelos do OpenRouter (sem chave) e a regra "só gratuito".

Gratuito = id terminando em `:free` E pricing.prompt == pricing.completion == 0 no catálogo E saída só texto (regra 11: nada gerado vira mídia).
Funções puras (normalize, is_free, free_models) separadas da E/S (fetch, load, save).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from .atomicio import read_json, write_json

CATALOG_URL = "https://openrouter.ai/api/v1/models"
SCHEMA = "llm_catalog/1"


def _num(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def normalize(raw: dict) -> dict:
    """Entrada crua do GET /models -> entrada enxuta."""
    arch, top, pr = raw.get("architecture") or {}, raw.get("top_provider") or {}, raw.get("pricing") or {}
    return {"id": raw.get("id", ""), "name": raw.get("name", ""), "context_length": raw.get("context_length"),
            "input_modalities": list(arch.get("input_modalities") or []), "output_modalities": list(arch.get("output_modalities") or []),
            "supported_parameters": list(raw.get("supported_parameters") or []), "max_completion_tokens": top.get("max_completion_tokens"),
            "pricing": {"prompt": _num(pr.get("prompt")), "completion": _num(pr.get("completion"))},
            "description": (raw.get("description") or "")[:400]}


def is_free(entry: dict | None) -> bool:
    if not entry:
        return False
    p = entry.get("pricing") or {}
    return str(entry.get("id", "")).endswith(":free") and p.get("prompt") == 0 and p.get("completion") == 0


def text_only(entry: dict) -> bool:
    return list(entry.get("output_modalities") or []) == ["text"]


def usable(entry: dict | None) -> bool:
    return is_free(entry) and text_only(entry)


def free_models(catalog: dict[str, dict]) -> list[dict]:
    return sorted((e for e in catalog.values() if usable(e)), key=lambda e: -(e.get("context_length") or 0))


def build(raw_doc: dict) -> dict[str, dict]:
    return {e["id"]: e for e in (normalize(r) for r in raw_doc.get("data", [])) if e["id"]}


def path_for(cache_llm: Path) -> Path:
    return Path(cache_llm) / "models.json"


def save(cache_llm: Path, catalog: dict[str, dict], fetched_at: str) -> None:
    write_json(path_for(cache_llm), {"schema": SCHEMA, "fetched_at": fetched_at, "models": catalog})


def load(cache_llm: Path) -> dict[str, dict]:
    p = path_for(cache_llm)
    if not p.exists():
        return {}
    return read_json(p).get("models", {})


def fetch(transport: Callable, url: str = CATALOG_URL, timeout: float = 30.0) -> dict[str, dict]:
    """GET público (sem Authorization). `transport(method, url, headers, body, timeout) -> (status, headers, bytes)`."""
    status, _h, body = transport("GET", url, {"Accept": "application/json"}, None, timeout)
    if status != 200:
        raise RuntimeError(f"catálogo: HTTP {status}")
    return build(json.loads(body.decode("utf-8")))
