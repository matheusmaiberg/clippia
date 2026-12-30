"""Aquecimento de contas (PRD aquecimento-contas): F1 = plano puro + estado.

Config/estado/planner puros em ``app/scraper/warmup/`` (sem importar
``factories/*``); o executor via browse é a F2.
"""
from __future__ import annotations

from .models import PLAN_SCHEMA, canonical_plan_json, plan_sha1
from .planner import ATIVAS, PASSIVAS, WarmupPlanError, planejar
from .state import (
    STATE_SCHEMA,
    WarmupState,
    WarmupStateError,
    caminho_estado,
    carregar_estado,
    estado_vazio,
    salvar_estado,
)

__all__ = [
    "ATIVAS",
    "PASSIVAS",
    "PLAN_SCHEMA",
    "STATE_SCHEMA",
    "WarmupPlanError",
    "WarmupState",
    "WarmupStateError",
    "caminho_estado",
    "canonical_plan_json",
    "carregar_estado",
    "estado_vazio",
    "planejar",
    "plan_sha1",
    "salvar_estado",
]
