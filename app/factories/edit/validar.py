"""Validação estrutural de `recipe/1`, `clip/1` e `post/1` contra os JSON Schemas em `schemas/` (validador próprio: core/jsonschema_lite.py).
Campo desconhecido começa como AVISO (transição; em `post/1` já é ERRO); tipo, obrigatório e valor inválidos são ERRO. Chamado por render, pré-voo e `clippia validate`."""
from __future__ import annotations

import copy
import json
from functools import lru_cache
from pathlib import Path

from core import jsonschema_lite as JL

SCHEMA_DIR = Path(__file__).parent / "schemas"


@lru_cache(maxsize=None)
def _schema(name: str) -> dict:
    return json.loads((SCHEMA_DIR / f"{name}.schema.json").read_text(encoding="utf-8"))


def _without_required(node):
    if isinstance(node, dict):
        return {k: _without_required(v) for k, v in node.items() if k != "required"}
    if isinstance(node, list):
        return [_without_required(x) for x in node]
    return node


def validate_recipe(recipe: dict, overrides: dict | None = None) -> list[dict]:
    """Receita já mesclada + os `overrides` do clipe sozinhos (caminho `$.overrides...`, sem exigir obrigatórios)."""
    out = JL.validate(recipe, _schema("recipe-1"), path="$")
    if overrides:
        sub = JL.validate(overrides, _without_required(_schema("recipe-1")), path="$.overrides")
        out += sub
    return out


def validate_clip(spec: dict) -> list[dict]:
    out = JL.validate(spec, _schema("clip-1"), path="$")
    if isinstance(spec.get("overrides"), dict):
        out += JL.validate(spec["overrides"], _without_required(_schema("recipe-1")), path="$.overrides")
    return out


def validate_post(post: dict) -> list[dict]:
    """`post/1` (contrato de saída da IA e do Postiz): campo desconhecido já é ERRO (D5 do PRD post-json)."""
    return JL.validate(post, _schema("post-1"), path="$", unknown_level="ERRO")


def split(findings: list[dict]) -> tuple[list[dict], list[dict]]:
    return [f for f in findings if f["nivel"] == "ERRO"], [f for f in findings if f["nivel"] != "ERRO"]


def fmt(f: dict) -> str:
    return f"[{f['codigo']}] {f['msg']}"
