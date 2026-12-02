"""Carrega receitas, aplica overrides do clip e resolve placeholders de caminho."""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

from core.atomicio import read_json
from core.paths import ASSETS_ROOT, Campaign

RECIPES_ROOT = Path(__file__).parent / "recipes"


def deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def load(name: str, overrides: dict[str, Any] | None = None) -> dict:
    path = RECIPES_ROOT / name / "recipe.json"
    if not path.exists():
        raise SystemExit(f"receita '{name}' não encontrada em {RECIPES_ROOT}")
    return deep_merge(read_json(path), overrides or {})


def identity_dir(c: Campaign) -> Path:
    """Logo e marca d'água da marca. Ordem: <campanha>/identidade, <marca>/identidade (pasta da marca, acima de campanhas/), <campanha>/Images (legado)."""
    for d in (c.root / "identidade", c.root.parents[1] / "identidade"):
        if d.is_dir():
            return d
    return c.root / "Images"


def resolve_path(p: str, c: Campaign) -> Path:
    return Path(p.replace("{assets}", str(ASSETS_ROOT)).replace("{identity}", str(identity_dir(c))))
