"""Estágios determinísticos com cache por conteúdo.

Chave = sha1(nome, versão do estágio, sha1 de cada entrada, parâmetros). Mesma chave => reaproveita o
resultado sem recalcular. Mudou o código do estágio? Suba `version`. Saída sempre atômica.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .atomicio import read_json, write_json
from .hashing import sha1_file, sha1_json

StageFn = Callable[[dict[str, Path], dict[str, Any]], dict]
_REGISTRY: dict[str, "StageSpec"] = {}


@dataclass(frozen=True)
class StageSpec:
    name: str
    version: str
    fn: StageFn


@dataclass(frozen=True)
class StageResult:
    path: Path
    key: str
    cached: bool
    wall_s: float

    def load(self) -> dict:
        return read_json(self.path)


def stage(name: str, version: str) -> Callable[[StageFn], StageFn]:
    def deco(fn: StageFn) -> StageFn:
        if name in _REGISTRY:
            raise ValueError(f"estágio duplicado: {name}")
        _REGISTRY[name] = StageSpec(name, version, fn)
        return fn
    return deco


def registered(name: str) -> bool:
    return name in _REGISTRY


def stage_key(spec: StageSpec, inputs: dict[str, Path], params: dict[str, Any]) -> str:
    return sha1_json({"stage": spec.name, "version": spec.version, "params": params,
                      "inputs": {k: sha1_file(p) for k, p in sorted(inputs.items())}})


def run_stage(name: str, inputs: dict[str, Path], params: dict[str, Any], cache_dir: Path,
              force: bool = False) -> StageResult:
    spec = _REGISTRY[name]
    key = stage_key(spec, inputs, params)
    out = cache_dir / name / f"{key[:16]}.json"
    t0 = time.perf_counter()
    if out.exists() and not force:
        return StageResult(out, key, True, time.perf_counter() - t0)
    doc = spec.fn(inputs, params)
    doc["_stage"] = {"name": name, "version": spec.version, "key": key}
    write_json(out, doc)
    return StageResult(out, key, False, time.perf_counter() - t0)
