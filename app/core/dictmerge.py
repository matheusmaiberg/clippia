"""Mescla profunda de dicts (receita e tracking). Pura: sem I/O, sem factories."""
from __future__ import annotations

import copy


def deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out
