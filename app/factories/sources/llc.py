"""Leitura do .llc do LosslessCut (JSON5, sem dependência). Somente leitura; nunca grava de volta."""
from __future__ import annotations

import re
from pathlib import Path

_SEG = re.compile(r"start:\s*([\d.]+)\s*,\s*end:\s*([\d.]+)")


def read_cuts(llc: Path) -> list[tuple[float, float]]:
    return [(float(a), float(b)) for a, b in _SEG.findall(llc.read_text(encoding="utf-8"))]


def find_llc(raw_dir: Path) -> Path | None:
    hits = sorted(raw_dir.glob("*.llc"))
    return hits[0] if hits else None
