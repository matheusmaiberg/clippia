"""Porta única da factory moments para quem está fora dela (hoje: o swarm). Só re-exports: nada de lógica aqui (guarda em `tests/test_arquitetura.py`)."""
from . import features, heuristic, llm, signals

__all__ = ["features", "heuristic", "llm", "signals"]
