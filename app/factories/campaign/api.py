"""Porta única da factory campaign para quem está fora dela (hoje: edit/review). Só re-exports: nada de lógica aqui (guarda em `tests/test_arquitetura.py`)."""
from .tracking import TrackingFile

__all__ = ["TrackingFile"]
