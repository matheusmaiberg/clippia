"""Porta única da factory assets para quem está fora dela (hoje: o swarm). Só re-exports: nada de lógica aqui
(espelho do guarda de factories/edit/api.py — testado em tests/test_assets_catalog.py).

``load``/``save`` existem em manifest e meta: aqui saem como ``load``/``save`` (de manifest) e
``meta_load``/``meta_save`` (de meta); os dois módulos também saem inteiros (``manifest.load``, ``meta.load``).
``schema`` é o ``core.asset_schema`` (o schema mora no core — ver assets/schema.py) e sai inteiro pela porta.
"""
from core import asset_schema as schema

from . import backfill, catalog, commons, describe, manifest, meta
from .backfill import adotar_orfaos_episodio, backfill_episode
from .catalog import (build, check, episode_item_for_file, episode_manifest, export, migrate_apply,
                      migrate_plan, migrate_rollback, plan_sha1, projection, refresh_projection)
from .commons import fetch
from .describe import run
from .manifest import assets_index, load, save, scan, usable
from .meta import REQUIRED, find, pending, score, terms, validate_visual
from .meta import load as meta_load, save as meta_save

__all__ = [
    "REQUIRED", "adotar_orfaos_episodio", "assets_index", "backfill", "backfill_episode", "build", "catalog", "check", "commons", "describe", "episode_item_for_file",
    "episode_manifest", "export", "fetch", "find", "load", "manifest", "meta", "meta_load", "meta_save",
    "migrate_apply", "migrate_plan", "migrate_rollback", "pending", "plan_sha1", "projection",
    "refresh_projection", "run", "save", "scan", "schema", "score", "terms", "usable", "validate_visual",
]
