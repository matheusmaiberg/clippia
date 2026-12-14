"""Validação estrutural de `recipe/1`, `clip/1` e `post/1` contra os JSON Schemas em `schemas/` (validador próprio: core/jsonschema_lite.py).
Campo desconhecido começa como AVISO (transição; em `post/1` já é ERRO); tipo, obrigatório e valor inválidos são ERRO. Chamado por render, pré-voo e `clippia validate`."""
from __future__ import annotations

import copy
import json
import math
from functools import lru_cache
from pathlib import Path

from core import jsonschema_lite as JL

SCHEMA_DIR = Path(__file__).parent / "schemas"


@lru_cache(maxsize=None)
def _schema(name: str) -> dict:
    return json.loads((SCHEMA_DIR / f"{name}.schema.json").read_text(encoding="utf-8"))


# `post/1` é lido na importação: `validate_post` fica livre de I/O (G1.4), seja qual for a ordem em que os testes/chamadores rodam.
_POST_SCHEMA = _schema("post-1")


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


def validate_recipe_strict(recipe: dict, partial: bool = False, path: str = "$") -> list[dict]:
    """Validação estrita da carga (PRD receitas-yaml-camadas §7.2.4): campo desconhecido é ERRO.
    `partial=True` (variante/overrides): sem exigir obrigatórios, mas desconhecido/tipo errado seguem ERRO."""
    schema = _without_required(_schema("recipe-1")) if partial else _schema("recipe-1")
    return JL.validate(recipe, schema, path=path, unknown_level="ERRO")


def validate_clip_strict(spec: dict) -> list[dict]:
    """Clip/1 estrito para a montagem de spec novo: desconhecido = ERRO (mesma régua da receita)."""
    out = JL.validate(spec, _schema("clip-1"), path="$", unknown_level="ERRO")
    if isinstance(spec.get("overrides"), dict):
        ov = {k: v for k, v in spec["overrides"].items() if k != "tracking_sem_rosto_ok"}
        out += JL.validate(ov, _without_required(_schema("recipe-1")), path="$.overrides", unknown_level="ERRO")
    return out


def validate_clip(spec: dict) -> list[dict]:
    out = JL.validate(spec, _schema("clip-1"), path="$")
    if isinstance(spec.get("overrides"), dict):
        out += JL.validate(spec["overrides"], _without_required(_schema("recipe-1")), path="$.overrides")
    return out


def validate_post(post: dict) -> list[dict]:
    """`post/1` (contrato de saída da IA e do Postiz): campo desconhecido já é ERRO (D5 do PRD post-json)."""
    out = JL.validate(post, _POST_SCHEMA, path="$", unknown_level="ERRO")
    capa = post.get("capa") if isinstance(post, dict) else None
    t = capa.get("t_s") if isinstance(capa, dict) else None
    if isinstance(t, float) and not math.isfinite(t):                  # NaN/Infinity passam em `minimum` (toda comparação com NaN é falsa)
        out.append({"nivel": "ERRO", "codigo": "schema_valor", "caminho": "$.capa.t_s", "msg": f"$.capa.t_s: {t} não é número finito"})
    return out


def split(findings: list[dict]) -> tuple[list[dict], list[dict]]:
    return [f for f in findings if f["nivel"] == "ERRO"], [f for f in findings if f["nivel"] != "ERRO"]


def fmt(f: dict) -> str:
    return f"[{f['codigo']}] {f['msg']}"
