"""Trechos de origem concatenados: offsets, duração e conversão de tempo de origem para tempo do vídeo final."""
from __future__ import annotations

# Jitter de borda do Whisper (10-20 ms): palavra que começa/termina aqui ainda toca no trecho.
WORD_EDGE_EPS = 0.02


def word_in_segment(w: dict, a: float, b: float, eps: float = WORD_EDGE_EPS) -> bool:
    """Regra única de "palavra pertence ao trecho": começa em [a-eps, b) e termina até b+eps."""
    return a - eps <= w["s"] < b and w["e"] <= b + eps


def clamp_src_to_segment(src_t: float, a: float) -> float:
    """Tempo de origem preso ao início do trecho (o Whisper pode começar alguns ms antes do corte)."""
    return max(src_t, a)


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
            if a - WORD_EDGE_EPS <= src_t <= b + WORD_EDGE_EPS:
                return off + (src_t - a)
        return None

    def to_final(self, src_t: float) -> float | None:
        t = self.to_pre(src_t)
        return None if t is None else t / self.speed
