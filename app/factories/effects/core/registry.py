"""Registry imutável de efeitos (effect/1). Descobre lib/**/effect.json, valida contra schema, expõe id@major -> Effect."""
from __future__ import annotations

import importlib.util
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.atomicio import read_json
from core.schemas import check_schema
from .contract import AssetView, EffectContext, Fmt, FxOut
from .slots import SlotMap, Slot


@dataclass(frozen=True, slots=True)
class EffectParam:
    name: str
    type: str
    default: Any
    min: float | None
    max: float | None
    enum: list[Any] | None
    x_fmt: str
    x_tempo: str | None
    description: str
    x_enum_from: str | None = None


@dataclass(frozen=True, slots=True)
class EffectInput:
    label: str
    type: str
    source: str
    description: str


@dataclass(frozen=True, slots=True)
class EffectAsset:
    id: str
    kind: str
    required: bool
    description: str


@dataclass(frozen=True, slots=True)
class EffectHost:
    family: str | None
    inject: str | None
    requires: list[str]


@dataclass(frozen=True, slots=True)
class EffectValidation:
    requires_layout: list[str]
    conflicts_with: list[str]
    min_chain_rank: int | None


@dataclass(frozen=True, slots=True)
class Effect:
    """Efeito carregado e validado."""
    id: str                 # ex.: "V10.scale@1" ou "macro.broll.smooth@1"
    version: str            # ex.: "1.0.0"
    slot: str | None        # ex.: "V10" (ausente em macros)
    domain: str | None      # ex.: "pre" (ausente em macros)
    title: str
    description: str
    kind: str               # filter | layer | modifier | event | macro
    ai_selectable: bool     # se a IA pode escolher este efeito
    status: str             # stable | lab | deprecated
    params: dict[str, EffectParam]
    inputs: dict[str, EffectInput]
    assets: list[EffectAsset]
    host: EffectHost
    validation: EffectValidation
    build_module: str | None  # ex.: "effects.lib.V10.scale.build" (ausente em macros)
    semantics: dict | None  # bloco de intenção (obrigatório se ai_selectable)
    temporal: dict | None   # regras temporais (ex.: max_dur_s) para cruzamento G6.4
    children: list[dict] = field(default_factory=list)   # só preenchido para kind == "macro"
    anchor: dict | None = None                              # âncora do macro (só para macros)
    conflicts: list[dict] = field(default_factory=list)     # regras de conflito/composição declaradas no effect.json (PRD §8.5)
    cost: dict = field(default_factory=dict)                # custo declarado ({render, extra_overlays, ...}) para explain-order (G7.7)
    _build_fn: Any = field(default=None, repr=False, compare=False)
    validation_findings: list[dict] = field(default_factory=list, repr=False, compare=False)

    @property
    def major(self) -> int:
        return int(self.id.split("@")[-1])

    @property
    def base_id(self) -> str:
        return self.id.rsplit("@", 1)[0]

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "version": self.version,
            "slot": self.slot,
            "domain": self.domain,
            "kind": self.kind,
            "ai_selectable": self.ai_selectable,
            "status": self.status,
            "title": self.title,
            "description": self.description,
            "params": {k: {
                "type": v.type,
                "default": v.default,
                "min": v.min,
                "max": v.max,
                "enum": v.enum,
                "x-fmt": v.x_fmt,
                "x-tempo": v.x_tempo,
                "description": v.description,
            } for k, v in self.params.items()},
            "inputs": {k: {
                "type": v.type,
                "label": v.label,
                "source": v.source,
                "description": v.description,
            } for k, v in self.inputs.items()},
            "assets": [{
                "id": a.id, "kind": a.kind, "required": a.required, "description": a.description
            } for a in self.assets],
            "host": {
                "family": self.host.family,
                "inject": self.host.inject,
                "requires": self.host.requires,
            },
            "validation": {
                "requires_layout": self.validation.requires_layout,
                "conflicts_with": self.validation.conflicts_with,
                "min_chain_rank": self.validation.min_chain_rank,
            },
            "semantics": self.semantics,
            "temporal": self.temporal,
            "conflicts": [dict(c) for c in self.conflicts],
            "cost": dict(self.cost),
            "build": self.build_module,
        }

    def get_build_fn(self):
        """Carrega a função build do módulo (lazy, cached)."""
        if self._build_fn is not None:
            return self._build_fn
        mod_path, fn_name = self.build_module.rsplit(".", 1)
        mod = importlib.import_module(mod_path)
        fn = getattr(mod, fn_name)
        object.__setattr__(self, "_build_fn", fn)
        return fn

    def build(self, params: dict, ctx: EffectContext) -> FxOut:
        """Executa o build do efeito (valida params, chama build_fn)."""
        # Validar params contra schema do efeito
        validated = {}
        findings = []
        for pname, pdef in self.params.items():
            if pname in params:
                value = params[pname]
            elif pdef.default is not None:
                value = pdef.default
            else:
                findings.append({"nivel": "ERRO", "msg": f"parâmetro obrigatório ausente: {pname}", "campo": pname})
                continue
            # Type coercion/validation básica
            if pdef.type == "float" and not isinstance(value, (int, float)):
                findings.append({"nivel": "ERRO", "msg": f"{pname}: esperado float, recebeu {type(value).__name__}", "campo": pname})
                continue
            if pdef.type == "int" and not isinstance(value, int):
                findings.append({"nivel": "ERRO", "msg": f"{pname}: esperado int, recebeu {type(value).__name__}", "campo": pname})
                continue
            if pdef.type == "bool" and not isinstance(value, bool):
                findings.append({"nivel": "ERRO", "msg": f"{pname}: esperado bool, recebeu {type(value).__name__}", "campo": pname})
                continue
            if pdef.min is not None and value < pdef.min:
                findings.append({"nivel": "ERRO", "msg": f"{pname}: {value} < min {pdef.min}", "campo": pname})
                continue
            if pdef.max is not None and value > pdef.max:
                findings.append({"nivel": "ERRO", "msg": f"{pname}: {value} > max {pdef.max}", "campo": pname})
                continue
            if pdef.enum is not None and value not in pdef.enum:
                findings.append({"nivel": "ERRO", "msg": f"{pname}: {value} não está em {pdef.enum}", "campo": pname})
                continue
            validated[pname] = value

        if findings:
            return FxOut(findings=findings)

        # Chamar build_fn
        build_fn = self.get_build_fn()
        try:
            return build_fn(validated, ctx)
        except Exception as e:
            return FxOut(findings=[{"nivel": "ERRO", "msg": f"build falhou: {e}", "campo": "build"}])


@dataclass(frozen=True, slots=True)
class Registry:
    """Registry imutável de efeitos. overlay() retorna NOVA instância (G1.2)."""
    effects: dict[str, Effect] = field(default_factory=dict)
    slots: SlotMap = field(default_factory=SlotMap.load)
    schema: dict = field(default_factory=dict)

    def get(self, effect_id: str) -> Effect | None:
        """Busca por id@major exato ou pelo maior major se só base_id."""
        if "@" in effect_id:
            return self.effects.get(effect_id)
        # Buscar maior major para base_id
        candidates = [e for eid, e in self.effects.items() if e.base_id == effect_id]
        if not candidates:
            return None
        return max(candidates, key=lambda e: e.major)

    def for_slot(self, slot_id: str) -> list[Effect]:
        return [e for e in self.effects.values() if e.slot == slot_id]

    def for_domain(self, domain: str) -> list[Effect]:
        return [e for e in self.effects.values() if e.domain == domain]

    def all_ids(self) -> list[str]:
        return sorted(self.effects.keys())

    def overlay(self, session_overlay: dict[str, dict]) -> "Registry":
        """Retorna NOVA instância com efeitos de sessão sobrepostos (G1.2).
        session_overlay: {effect_id: {params_overrides, ...}} ou effect.json completo.
        Não vaza estado — a instância original permanece inalterada."""
        new_effects = dict(self.effects)
        for eid, overlay_data in session_overlay.items():
            base = self.get(eid)
            if not base:
                continue
            # Merge: criar novo Effect com overrides
            merged_params = {**{k: v for k, v in base.params.items()}, **overlay_data.get("params", {})}
            merged_inputs = {**base.inputs, **overlay_data.get("inputs", {})}
            merged_assets = list(base.assets) + [EffectAsset(**a) for a in overlay_data.get("assets", [])]
            new_effect = Effect(
                id=base.id,
                version=overlay_data.get("version", base.version),
                slot=overlay_data.get("slot", base.slot),
                domain=overlay_data.get("domain", base.domain),
                title=overlay_data.get("title", base.title),
                description=overlay_data.get("description", base.description),
                kind=overlay_data.get("kind", base.kind),
                ai_selectable=overlay_data.get("ai_selectable", base.ai_selectable),
                status=overlay_data.get("status", base.status),
                params=merged_params,
                inputs=merged_inputs,
                assets=merged_assets,
                host=EffectHost(
                    family=overlay_data.get("host", {}).get("family", base.host.family),
                    inject=overlay_data.get("host", {}).get("inject", base.host.inject),
                    requires=overlay_data.get("host", {}).get("requires", base.host.requires),
                ),
                validation=EffectValidation(
                    requires_layout=overlay_data.get("validation", {}).get("requires_layout", base.validation.requires_layout),
                    conflicts_with=overlay_data.get("validation", {}).get("conflicts_with", base.validation.conflicts_with),
                    min_chain_rank=overlay_data.get("validation", {}).get("min_chain_rank", base.validation.min_chain_rank),
                ),
                build_module=overlay_data.get("build", base.build_module),
                semantics=overlay_data.get("semantics", base.semantics),
                temporal=overlay_data.get("temporal", base.temporal),
                children=overlay_data.get("children", base.children),
                anchor=overlay_data.get("anchor", base.anchor),
                conflicts=overlay_data.get("conflicts", base.conflicts),
                cost=overlay_data.get("cost", base.cost),
            )
            new_effects[base.id] = new_effect
        return Registry(effects=new_effects, slots=self.slots, schema=self.schema)

    @classmethod
    def discover(cls, lib_root: Path | None = None, schema_path: Path | None = None) -> "Registry":
        """Descobre todos os effect.json em lib/**/effect.json, valida contra schema."""
        core_dir = Path(__file__).resolve().parent
        effects_dir = core_dir.parent  # app/factories/effects/
        if lib_root is None:
            lib_root = effects_dir / "lib"
        if schema_path is None:
            schema_path = core_dir / "effect-1.schema.json"

        schema = read_json(schema_path)
        effects: dict[str, Effect] = {}
        findings_all: list[dict] = []

        if not lib_root.exists():
            return cls(effects=effects, slots=SlotMap.load(), schema=schema)

        for effect_json in lib_root.rglob("effect.json"):
            try:
                data = read_json(effect_json)
                check_schema(data, "effect/1", f"effect.json em {effect_json.relative_to(lib_root)}")

                # Parse params (aceita formato "chato" {nome: {type, ...}} e
                # formato JSON Schema aninhado {type: "object", properties: {nome: {...}}})
                params_raw = data.get("params", {}) or {}
                if params_raw.get("type") == "object" and isinstance(params_raw.get("properties"), dict):
                    params_raw = params_raw["properties"]
                params = {}
                for pname, pdef in params_raw.items():
                    if not isinstance(pdef, dict):
                        continue
                    params[pname] = EffectParam(
                        name=pname,
                        type=pdef.get("type", "string"),
                        default=pdef.get("default"),
                        min=pdef.get("min", pdef.get("minimum")),
                        max=pdef.get("max", pdef.get("maximum")),
                        enum=pdef.get("enum"),
                        x_fmt=pdef.get("x-fmt", "g"),
                        x_tempo=pdef.get("x-tempo"),
                        description=pdef.get("description", ""),
                        x_enum_from=pdef.get("x-enum-from"),
                    )

                inputs = {}
                for iname, idef in data.get("inputs", {}).items():
                    inputs[iname] = EffectInput(
                        label=idef.get("label", ""),
                        type=idef["type"],
                        source=idef["source"],
                        description=idef.get("description", ""),
                    )

                assets = [EffectAsset(**a) for a in data.get("assets", [])]

                host_data = data.get("host", {})
                host = EffectHost(
                    family=host_data.get("family"),
                    inject=host_data.get("inject"),
                    requires=host_data.get("requires", []),
                )

                val_data = data.get("validation", {})
                validation = EffectValidation(
                    requires_layout=val_data.get("requires_layout", []),
                    conflicts_with=val_data.get("conflicts_with", []),
                    min_chain_rank=val_data.get("min_chain_rank"),
                )

                kind = data.get("kind", "")
                kind_is_macro = kind == "macro"

                effect = Effect(
                    id=data["id"],
                    version=data["version"],
                    slot=data.get("slot"),          # None para macros
                    domain=data.get("domain"),      # None para macros
                    title=data.get("title", ""),
                    description=data.get("description", ""),
                    kind=data.get("kind", ""),
                    ai_selectable=bool(data.get("ai_selectable", False)),
                    status=data.get("status", "stable"),
                    params=params,
                    inputs=inputs,
                    assets=assets,
                    host=host,
                    validation=validation,
                    build_module=data.get("build"),  # None para macros
                    semantics=data.get("semantics"),
                    temporal=data.get("temporal"),
                    children=data.get("children", []) if kind_is_macro else [],  # só macros têm children
                    anchor=data.get("anchor") if kind_is_macro else None,        # âncora só de macros
                    conflicts=[c for c in (data.get("conflicts") or []) if isinstance(c, dict)],
                    cost=dict(data.get("cost") or {}) if isinstance(data.get("cost"), dict) else {},
                )
                effects[effect.id] = effect
            except Exception as e:
                findings_all.append({"nivel": "ERRO", "msg": f"{effect_json}: {e}", "campo": "discovery"})

        return cls(effects=effects, slots=SlotMap.load(), schema=schema)


_CACHE: Registry | None = None


def get_registry() -> Registry:
    """Registry do processo: `Registry.discover()` (rglob + validação de schema de todos os effect.json) roda UMA vez.
    O Registry é imutável (overlay() devolve nova instância), então compartilhar é seguro. Testes que mexem em
    lib/ ou monkeypatcham `discover` chamam `reset_registry()`."""
    global _CACHE
    if _CACHE is None:
        _CACHE = Registry.discover()
    return _CACHE


def reset_registry() -> None:
    """Invalida o cache de `get_registry()` (próxima chamada redescobre)."""
    global _CACHE
    _CACHE = None
