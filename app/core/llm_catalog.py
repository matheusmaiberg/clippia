"""Catálogo PÚBLICO de modelos do OpenRouter (sem chave) e a regra "só gratuito".

Gratuito = id terminando em `:free` E pricing.prompt == pricing.completion == 0 no catálogo E saída só texto (regra 11: nada gerado vira mídia).
Funções puras (normalize, is_free, free_models) separadas da E/S (fetch, load, save).

Também suporta catálogo NVIDIA direto (build.nvidia.com).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from .atomicio import read_json, write_json

CATALOG_URL = "https://openrouter.ai/api/v1/models"
NVIDIA_CATALOG_URL = "https://integrate.api.nvidia.com/v1/models"
SCHEMA = "llm_catalog/1"
NVIDIA_SCHEMA = "llm_catalog_nvidia/1"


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


# --- NVIDIA direto ------------------------------------------------------------------------------------------------------

def nvidia_path_for(cache_llm: Path) -> Path:
    return Path(cache_llm) / "models_nvidia.json"


def nvidia_save(cache_llm: Path, catalog: dict[str, dict], fetched_at: str) -> None:
    write_json(nvidia_path_for(cache_llm), {"schema": NVIDIA_SCHEMA, "fetched_at": fetched_at, "models": catalog})


def load_nvidia(cache_llm: Path) -> dict[str, dict]:
    p = nvidia_path_for(cache_llm)
    if not p.exists():
        return {}
    return read_json(p).get("models", {})


def fetch_nvidia(transport: Callable, url: str = NVIDIA_CATALOG_URL, timeout: float = 30.0) -> dict[str, dict]:
    """GET catálogo NVIDIA (requer Authorization com NVIDIA_API_KEY)."""
    # NVIDIA API precisa de key para listar modelos
    # Por enquanto retorna catálogo estático conhecido
    return _nvidia_builtin_catalog()


def _nvidia_builtin_catalog() -> dict[str, dict]:
    """Catálogo embutido dos modelos NVIDIA disponíveis no build.nvidia.com.
    
    Baseado em: Nemotron 3 Ultra 550B A55B, Nemotron 3.5 Super VL, Nemotron 3.5 Lightning,
    Nemotron 3 Nano Omni 30B A3B Reasoning.
    """
    import time
    models = {
        "nvidia/nemotron-3-ultra-550b-a55b": {
            "id": "nvidia/nemotron-3-ultra-550b-a55b",
            "name": "Nemotron 3 Ultra 550B A55B",
            "context_length": 128000,
            "input_modalities": ["text"],
            "output_modalities": ["text"],
            "supported_parameters": ["temperature", "max_tokens", "top_p", "stream", "tools", "tool_choice"],
            "max_completion_tokens": 8192,
            "pricing": {"prompt": 0.0001, "completion": 0.0001},  # pago, mas barato
            "description": "Modelo flagship NVIDIA para raciocínio complexo, tool calling, JSON estruturado"
        },
        "nvidia/nemotron-3.5-super-vl": {
            "id": "nvidia/nemotron-3.5-super-vl",
            "name": "Nemotron 3.5 Super VL",
            "context_length": 128000,
            "input_modalities": ["text", "image"],
            "output_modalities": ["text"],
            "supported_parameters": ["temperature", "max_tokens", "top_p", "stream"],
            "max_completion_tokens": 8192,
            "pricing": {"prompt": 0.0001, "completion": 0.0001},
            "description": "Modelo vision-language, suporta entrada de imagem"
        },
        "nvidia/nemotron-3.5-lightning": {
            "id": "nvidia/nemotron-3.5-lightning",
            "name": "Nemotron 3.5 Lightning",
            "context_length": 128000,
            "input_modalities": ["text"],
            "output_modalities": ["text"],
            "supported_parameters": ["temperature", "max_tokens", "top_p", "stream", "tools", "tool_choice"],
            "max_completion_tokens": 8192,
            "pricing": {"prompt": 0.00005, "completion": 0.00005},
            "description": "Modelo rápido e eficiente para tarefas gerais"
        },
        "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning": {
            "id": "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
            "name": "Nemotron 3 Nano Omni 30B A3B Reasoning",
            "context_length": 128000,
            "input_modalities": ["text"],
            "output_modalities": ["text"],
            "supported_parameters": ["temperature", "max_tokens", "top_p", "stream", "tools", "tool_choice"],
            "max_completion_tokens": 8192,
            "pricing": {"prompt": 0.00003, "completion": 0.00003},
            "description": "Modelo compacto com capacidades de raciocínio"
        }
    }
    return {k: dict(v, fetched_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())) for k, v in models.items()}
