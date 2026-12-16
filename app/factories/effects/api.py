"""Porta única do effects para quem está fora dele (hoje: o edit). Só re-exports: nada de lógica aqui (guarda em `tests/test_arquitetura.py`)."""
from .core.conflicts import ativos_do_clip, mesclar_achados, validar_conflitos
from .core.contract import AssetView, EffectContext, Fmt, FxOut
from .core.registry import Registry, get_registry, reset_registry
from .core.triggers import carregar_gatilhos

__all__ = ["AssetView", "EffectContext", "Fmt", "FxOut", "Registry", "ativos_do_clip", "carregar_gatilhos", "get_registry", "mesclar_achados", "reset_registry", "validar_conflitos"]
