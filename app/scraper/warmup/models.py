"""Contrato ``clippia/scraper/warmup-plan/1`` (§7.3): JSON canônico + sha1."""
from __future__ import annotations

import hashlib
from typing import Any

from ..models import canonical_json

PLAN_SCHEMA = "clippia/scraper/warmup-plan/1"


def canonical_plan_json(plano: Any) -> str:
    """JSON canônico do plano (molde ``campaign/1``): sem espaços, sem float."""
    return canonical_json(plano)


def plan_sha1(plano: Any) -> str:
    """sha1 hex dos bytes canônicos UTF-8 do plano."""
    return hashlib.sha1(canonical_plan_json(plano).encode("utf-8")).hexdigest()
