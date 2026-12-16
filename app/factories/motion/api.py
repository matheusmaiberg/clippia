"""Porta única da factory motion para quem está fora dela (hoje: edit e swarm). Só re-exports: nada de lógica aqui (guarda em `tests/test_arquitetura.py`).
`interludes` fica fora da porta: importá-lo dispara `ai_templates.load_all()`/montagem do catálogo no import (`interludes.py:36-42`); o render o carrega lazy."""
from . import elements

__all__ = ["elements"]
