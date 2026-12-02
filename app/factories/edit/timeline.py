"""Trechos de origem concatenados: offsets, duração e conversão de tempo de origem para tempo do vídeo final."""
from __future__ import annotations


class Timeline:
    def __init__(self, segments: list[tuple[float, float]], speed: float = 1.0):
        self.segments = [(float(a), float(b)) for a, b in segments]
        self.speed = speed
        self.offsets: list[float] = []
        o = 0.0
        for a, b in self.segments:
            self.offsets.append(o)
            o += b - a
        self.pre_dur = o                       # duração antes da aceleração
        self.final_dur = o / speed

    def to_pre(self, src_t: float) -> float | None:
        """Tempo de origem -> tempo na linha concatenada (antes do --speed); None se cai num trecho cortado."""
        for (a, b), off in zip(self.segments, self.offsets):
            if a - 1e-6 <= src_t <= b + 1e-6:
                return off + (src_t - a)
        return None

    def to_final(self, src_t: float) -> float | None:
        t = self.to_pre(src_t)
        return None if t is None else t / self.speed
