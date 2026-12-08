"""Validação e registro central de schemas JSON do Clippia (`core`).

NÃO importa `factories` nem `cli`.
"""
from __future__ import annotations

SCHEMA_FACTORY = "factory/1"
SCHEMA_PATHS = "clippia/paths/1"
SCHEMA_NAMING = "clippia/naming/1"
SCHEMA_CAMPAIGN_ALIASES = "clippia/campaigns/1"
SCHEMA_UNITS = "units/1"
SCHEMA_MOMENTS = "moments/1"
SCHEMA_RECIPE = "recipe/1"
SCHEMA_CLIP = "clip/1"
SCHEMA_SPLIT_CARDS = "split_cards/1"
SCHEMA_INTERLUDES = "interludes/1"
SCHEMA_VISUAL_PLAN = "visual_plan/1"
SCHEMA_CREATOR = "creator/1"
SCHEMA_AUDIT = "audit/1"
SCHEMA_ERRORS = "errors/1"
SCHEMA_CLIPSCORE = "clipscore/1"
SCHEMA_SWARM_METRICS = "swarm_metrics/1"
SCHEMA_SEED = "seed/1"
SCHEMA_GATILHOS = "gatilhos/1"


def check_schema(doc: dict, expected: str, name: str = "documento") -> None:
    """Valida se `doc['schema']` é exatamente `expected`."""
    if not isinstance(doc, dict):
        raise ValueError(f"{name} deve ser um dicionário JSON")
    schema = doc.get("schema")
    if schema != expected:
        raise ValueError(f"{name} com schema inválido: esperado {expected!r}, veio {schema!r}")
