"""Janelas candidatas: sequências contíguas de unidades com duração em [min_dur, max_dur]."""
from __future__ import annotations

from typing import Iterator, Sequence

from core.contracts import UnitIndex

Range = tuple[float, float]


def overlaps(a0: float, a1: float, ranges: Sequence[Range]) -> bool:
    return any(a0 < r1 and r0 < a1 for r0, r1 in ranges)


def iter_windows(idx: UnitIndex, min_dur: float, max_dur: float, t_min: float = 0.0,
                 exclude: Sequence[Range] = ()) -> Iterator[tuple[int, int]]:
    us = idx.units
    for i, u in enumerate(us):
        if u.start < t_min:
            continue
        for j in range(i, len(us)):
            d = us[j].end - u.start
            if d > max_dur:
                break
            if d >= min_dur and not overlaps(u.start, us[j].end, exclude):
                yield i, j


def pick_non_overlapping(scored: list[tuple[float, int, int]], top: int) -> list[tuple[float, int, int]]:
    """Guloso por score decrescente, sem sobreposição de unidades."""
    taken: list[tuple[float, int, int]] = []
    for sc, i, j in sorted(scored, key=lambda x: -x[0]):
        if all(j < a or i > b for _, a, b in taken):
            taken.append((sc, i, j))
            if len(taken) == top:
                break
    return taken
