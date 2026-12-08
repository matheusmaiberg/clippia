"""Contratos base da biblioteca de efeitos (effect/1)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class AssetView:
    """Visão imutável de assets referenciados pelo efeito.
    paths: mapa id -> Path (arquivo já resolvido)
    sha1s: mapa id -> sha1 hex (para cache/invalidação)
    """
    paths: dict[str, Path] = field(default_factory=dict)
    sha1s: dict[str, str] = field(default_factory=dict)

    def get_path(self, asset_id: str) -> Path | None:
        return self.paths.get(asset_id)

    def get_sha1(self, asset_id: str) -> str | None:
        return self.sha1s.get(asset_id)


@dataclass(frozen=True, slots=True)
class Fmt:
    """Formatador por campo usando x-fmt do effect.json.
    fmt_map: {param_name: format_spec} onde format_spec ex.: ".3f", ".2f", "g", ".0f"
    """
    fmt_map: dict[str, str] = field(default_factory=dict)

    def fmt(self, param_name: str, value: float) -> str:
        spec = self.fmt_map.get(param_name, "g")
        return format(value, spec)

    def fmt_or(self, param_name: str, value: Any, default: str = "") -> str:
        if isinstance(value, (int, float)):
            return self.fmt(param_name, float(value))
        return str(value) if value is not None else default


@dataclass(frozen=True, slots=True)
class EffectContext:
    """Contexto imutável passado para Effect.build(params, ctx).
    - canvas: {w, h, fps, source_w} da receita
    - tl: Timeline (segmentos, offsets, speed, pre_dur, final_dur)
    - domain: "origem" | "pre" | "final" | "asset" (domínio de tempo do slot)
    - label: rótulo do slot (ex.: "V10", "A30")
    - inputs: {label: [ffmpeg_input_args]} entradas já declaradas upstream
    - upstream: {label: FxOut} saídas dos slots anteriores na mesma cadeia
    - host_exprs: expressões injetadas pelo host (ex.: scale_factor do V10)
    - fmt: Fmt com x-fmt por parâmetro
    - assets: AssetView com paths/sha1s dos assets declarados no efeito
    """
    canvas: dict[str, Any]
    tl: Any  # Timeline (evita import circular)
    domain: str
    label: str
    inputs: dict[str, list[list[str]]]
    upstream: dict[str, "FxOut"]
    host_exprs: dict[str, str]
    fmt: Fmt
    assets: AssetView


@dataclass(frozen=True, slots=True)
class FxOut:
    """Saída padrão de Effect.build.
    - filters: linhas do filter_complex (sem ';', uma por item)
    - inputs: lista de listas de args -i (na ordem dos índices)
    - out: label de saída (ex.: "[v1]", "[a1]")
    - exprs: expressões nomeadas geradas (para downstream/reuso)
    - events: eventos de timeline (ex.: marcação de beat, mudança de cena)
    - findings: achados de validação (AVISO/ERRO) para pré-voo
    """
    filters: list[str] = field(default_factory=list)
    inputs: list[list[str]] = field(default_factory=list)
    out: str = ""
    exprs: dict[str, str] = field(default_factory=dict)
    events: list[dict] = field(default_factory=list)
    findings: list[dict] = field(default_factory=dict)

    def add_filter(self, line: str) -> "FxOut":
        return FxOut(
            filters=self.filters + [line],
            inputs=self.inputs,
            out=self.out,
            exprs=self.exprs,
            events=self.events,
            findings=self.findings,
        )

    def add_input(self, args: list[str]) -> "FxOut":
        return FxOut(
            filters=self.filters,
            inputs=self.inputs + [args],
            out=self.out,
            exprs=self.exprs,
            events=self.events,
            findings=self.findings,
        )

    def set_out(self, label: str) -> "FxOut":
        return FxOut(
            filters=self.filters,
            inputs=self.inputs,
            out=label,
            exprs=self.exprs,
            events=self.events,
            findings=self.findings,
        )

    def add_expr(self, name: str, expr: str) -> "FxOut":
        new_exprs = {**self.exprs, name: expr}
        return FxOut(
            filters=self.filters,
            inputs=self.inputs,
            out=self.out,
            exprs=new_exprs,
            events=self.events,
            findings=self.findings,
        )

    def add_event(self, event: dict) -> "FxOut":
        return FxOut(
            filters=self.filters,
            inputs=self.inputs,
            out=self.out,
            exprs=self.exprs,
            events=self.events + [event],
            findings=self.findings,
        )

    def add_finding(self, nivel: str, msg: str, campo: str = "") -> "FxOut":
        finding = {"nivel": nivel, "msg": msg}
        if campo:
            finding["campo"] = campo
        return FxOut(
            filters=self.filters,
            inputs=self.inputs,
            out=self.out,
            exprs=self.exprs,
            events=self.events,
            findings={**self.findings, finding: True} if isinstance(self.findings, dict) else self.findings + [finding],
        )

    def merge(self, other: "FxOut") -> "FxOut":
        """Combina dois FxOut (filtros, inputs, exprs, events, findings)."""
        return FxOut(
            filters=self.filters + other.filters,
            inputs=self.inputs + other.inputs,
            out=other.out or self.out,
            exprs={**self.exprs, **other.exprs},
            events=self.events + other.events,
            findings=(list(self.findings) + list(other.findings)) if isinstance(self.findings, list) else [],
        )


# Assinatura base que todo Effect.build deve seguir
# build(params: dict, ctx: EffectContext) -> FxOut
# Regras:
# - Puro: sem I/O, rede, relógio, estado global
# - Tempos já vêm no domínio do slot (ctx.domain) — NÃO usar speed aqui
# - Formatação numérica via ctx.fmt (respeita x-fmt do effect.json)
# - Assets via ctx.assets (paths/sha1s já resolvidos pelo registry)
# - Expressões do host via ctx.host_exprs (ex.: scale_factor do V10)