"""Porta única da factory transcribe para quem está fora dela (hoje: reference). Só re-exports: nada de lógica aqui (guarda em `tests/test_arquitetura.py`)."""
from .transcribe import transcribe_words

__all__ = ["transcribe_words"]
