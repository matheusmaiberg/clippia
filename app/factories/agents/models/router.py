"""Roteador `routing/1`: capacidade -> lista ordenada de modelos GRATUITOS, sempre conferida contra o catálogo em cache.

`pick` é puro (sem rede, sem disco): pula modelo que sumiu do catálogo, ficou pago, gera mídia, está banido, excluído, sem contexto
ou sem os parâmetros exigidos (ex.: tools). Depois da lista curada, completa com os demais free que servem (Nemotron primeiro).
"""
from __future__ import annotations

import json
from pathlib import Path

from core.llm_catalog import usable

ROUTING_PATH = Path(__file__).resolve().parent / "routing.json"
SCHEMA = "routing/1"


def load_routing(path: Path = ROUTING_PATH) -> dict:
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    if doc.get("schema") != SCHEMA:
        raise ValueError(f"{path}: schema deve ser {SCHEMA}")
    return doc


def _serve(entry: dict, req: dict, banned: set[str]) -> bool:
    if not usable(entry) or entry["id"] in banned:
        return False
    if (entry.get("context_length") or 0) < req.get("min_ctx", 0):
        return False
    if not set(req.get("input_modalities", [])) <= set(entry.get("input_modalities") or []):
        return False                                  # ex.: vision_check exige entrada `image`
    return set(req.get("requires", [])) <= set(entry.get("supported_parameters") or [])


def ranked(capability: str, catalog: dict[str, dict], exclude=(), routing: dict | None = None) -> list[str]:
    routing = routing or load_routing()
    cap = routing["capabilities"].get(capability)
    if cap is None:
        raise KeyError(f"capacidade {capability!r} desconhecida; existentes: {sorted(routing['capabilities'])}")
    banned = set(routing["policy"].get("banned_models", [])) | set(exclude)
    req = cap.get("req", {})
    out = [m for m in cap["models"] if m in catalog and _serve(catalog[m], req, banned)]
    if cap.get("fallback_any_free", True):
        resto = [e for e in catalog.values() if e["id"] not in out and _serve(e, req, banned)]
        pref = tuple(routing["policy"].get("preferred_vendor_prefixes", []))
        resto.sort(key=lambda e: (not e["id"].startswith(pref) if pref else 0, -(e.get("context_length") or 0), e["id"]))
        out += [e["id"] for e in resto]
    return out


def pick(capability: str, catalog: dict[str, dict], exclude=(), routing: dict | None = None) -> str | None:
    r = ranked(capability, catalog, exclude, routing)
    return r[0] if r else None
