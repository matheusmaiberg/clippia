"""Conversão de tempo entre domínios: origem -> pre -> final -> asset.
- origem: tempo no arquivo fonte bruto (segmentos individuais)
- pre: tempo na linha concatenada PRÉ-speed (layout, ASS, progress_bar)
- final: tempo no vídeo FINAL pós-speed (B-roll, watermark, pops, overlay, SFX, music)
- asset: tempo no arquivo do asset (B-roll src_start, overlay, etc.) — domínio separado (x-tempo: asset)
Regra: efeitos NÃO veem speed. Tempos já vêm convertidos para o domínio do slot (ctx.domain).
V90.speed owner=engine: timebase.to_final(t_pre) = t_pre * speed."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class Timeline:
    """Linha do tempo com segmentos e conversões.
    segments: lista de (start, end) no arquivo fonte (domínio origem)
    offsets: offset de cada segmento na linha concatenada (domínio pre)
    speed: fator de velocidade (ex.: 1.15). Aplicado DEPOIS do pre.
    pre_dur: duração total no domínio pre (soma dos segmentos)
    final_dur: duração total no domínio final (pre_dur * speed)
    """
    segments: list[tuple[float, float]]
    offsets: list[float]
    speed: float
    pre_dur: float
    final_dur: float

    @classmethod
    def from_segments(cls, segments: list[tuple[float, float]], speed: float = 1.0) -> "Timeline":
        offsets = []
        acc = 0.0
        for s0, s1 in segments:
            offsets.append(acc)
            acc += s1 - s0
        pre_dur = acc
        return cls(segments=segments, offsets=offsets, speed=speed, pre_dur=pre_dur, final_dur=pre_dur * speed)

    def segment_index(self, t_pre: float) -> int:
        """Índice do segmento que contém t_pre (domínio pre)."""
        for i, off in enumerate(self.offsets):
            next_off = self.offsets[i + 1] if i + 1 < len(self.offsets) else self.pre_dur
            if off <= t_pre < next_off:
                return i
        return max(0, len(self.segments) - 1)

    def to_origem(self, t_pre: float) -> tuple[int, float]:
        """Converte tempo pre -> (segment_index, t_origem_no_segmento)."""
        i = self.segment_index(t_pre)
        s0, s1 = self.segments[i]
        off = self.offsets[i]
        return i, (t_pre - off) + s0

    def to_pre(self, segment_idx: int, t_origem: float) -> float:
        """Converte (segment_idx, t_origem) -> t_pre."""
        s0, _ = self.segments[segment_idx]
        off = self.offsets[segment_idx]
        return (t_origem - s0) + off

    def to_final(self, t_pre: float) -> float:
        """Converte pre -> final (aplica speed). V90.speed owner=engine."""
        return t_pre * self.speed

    def to_pre_from_final(self, t_final: float) -> float:
        """Converte final -> pre (remove speed)."""
        return t_final / self.speed

    def to_asset(self, t_final: float, asset_src_start: float, asset_speed: float = 1.0) -> float:
        """Converte final -> tempo no arquivo do asset.
        asset_src_start: ponto de entrada no arquivo do asset (segundos)
        asset_speed: velocidade do asset (geralmente 1.0, mas pode diferir se asset tem speed próprio)"""
        return asset_src_start + (t_final / asset_speed)


# Funções puras de conversão (para uso direto sem Timeline)

def origem_to_pre(t_origem: float, segment_idx: int, segments: list[tuple[float, float]], offsets: list[float]) -> float:
    """Converte tempo no segmento de origem -> tempo pre."""
    s0, _ = segments[segment_idx]
    off = offsets[segment_idx]
    return (t_origem - s0) + off


def pre_to_origem(t_pre: float, segments: list[tuple[float, float]], offsets: list[float]) -> tuple[int, float]:
    """Converte tempo pre -> (segment_idx, t_origem)."""
    for i, off in enumerate(offsets):
        next_off = offsets[i + 1] if i + 1 < len(offsets) else sum(e - s for s, e in segments)
        if off <= t_pre < next_off:
            s0, _ = segments[i]
            return i, (t_pre - off) + s0
    return len(segments) - 1, segments[-1][1]


def pre_to_final(t_pre: float, speed: float) -> float:
    """Pre -> final (aplica speed)."""
    return t_pre * speed


def final_to_pre(t_final: float, speed: float) -> float:
    """Final -> pre (remove speed)."""
    return t_final / speed


def final_to_asset(t_final: float, asset_src_start: float, asset_speed: float = 1.0) -> float:
    """Final -> tempo no arquivo do asset."""
    return asset_src_start + (t_final / asset_speed)


def asset_to_final(t_asset: float, asset_src_start: float, asset_speed: float = 1.0) -> float:
    """Tempo no arquivo do asset -> final."""
    return (t_asset - asset_src_start) * asset_speed


# Domínios válidos
DOMAINS = ("origem", "pre", "final", "asset")

def validate_domain(domain: str) -> None:
    if domain not in DOMAINS:
        raise ValueError(f"domínio inválido: {domain!r}. Válidos: {DOMAINS}")


def convert_time(t: float, from_domain: str, to_domain: str, tl: Timeline, **kwargs) -> float:
    """Conversão genérica entre domínios usando Timeline.
    kwargs extras: asset_src_start, asset_speed (para domínio asset)."""
    validate_domain(from_domain)
    validate_domain(to_domain)

    if from_domain == to_domain:
        return t

    # origem -> pre
    if from_domain == "origem" and to_domain == "pre":
        segment_idx = kwargs.get("segment_idx")
        if segment_idx is None:
            raise ValueError("origem->pre requer segment_idx")
        return origem_to_pre(t, segment_idx, tl.segments, tl.offsets)

    # pre -> origem
    if from_domain == "pre" and to_domain == "origem":
        seg_idx, t_origem = pre_to_origem(t, tl.segments, tl.offsets)
        return t_origem  # caller pode querer tupla; usar tl.to_origem() direto

    # pre -> final
    if from_domain == "pre" and to_domain == "final":
        return pre_to_final(t, tl.speed)

    # final -> pre
    if from_domain == "final" and to_domain == "pre":
        return final_to_pre(t, tl.speed)

    # final -> asset
    if from_domain == "final" and to_domain == "asset":
        asset_src_start = kwargs.get("asset_src_start", 0.0)
        asset_speed = kwargs.get("asset_speed", 1.0)
        return final_to_asset(t, asset_src_start, asset_speed)

    # asset -> final
    if from_domain == "asset" and to_domain == "final":
        asset_src_start = kwargs.get("asset_src_start", 0.0)
        asset_speed = kwargs.get("asset_speed", 1.0)
        return asset_to_final(t, asset_src_start, asset_speed)

    # origem -> final (via pre)
    if from_domain == "origem" and to_domain == "final":
        segment_idx = kwargs.get("segment_idx")
        if segment_idx is None:
            raise ValueError("origem->final requer segment_idx")
        t_pre = origem_to_pre(t, segment_idx, tl.segments, tl.offsets)
        return pre_to_final(t_pre, tl.speed)

    # final -> origem (via pre)
    if from_domain == "final" and to_domain == "origem":
        t_pre = final_to_pre(t, tl.speed)
        seg_idx, t_origem = pre_to_origem(t_pre, tl.segments, tl.offsets)
        return t_origem

    # origem -> asset (via pre -> final)
    if from_domain == "origem" and to_domain == "asset":
        segment_idx = kwargs.get("segment_idx")
        asset_src_start = kwargs.get("asset_src_start", 0.0)
        asset_speed = kwargs.get("asset_speed", 1.0)
        if segment_idx is None:
            raise ValueError("origem->asset requer segment_idx")
        t_pre = origem_to_pre(t, segment_idx, tl.segments, tl.offsets)
        t_final = pre_to_final(t_pre, tl.speed)
        return final_to_asset(t_final, asset_src_start, asset_speed)

    # asset -> origem (via final -> pre)
    if from_domain == "asset" and to_domain == "origem":
        asset_src_start = kwargs.get("asset_src_start", 0.0)
        asset_speed = kwargs.get("asset_speed", 1.0)
        t_final = asset_to_final(t, asset_src_start, asset_speed)
        t_pre = final_to_pre(t_final, tl.speed)
        seg_idx, t_origem = pre_to_origem(t_pre, tl.segments, tl.offsets)
        return t_origem

    raise ValueError(f"conversão {from_domain} -> {to_domain} não implementada diretamente")