"""Porta única do edit para quem está fora dele (hoje: o swarm e o cli de assets). Só re-exports: nada de lógica aqui (guarda em `tests/test_arquitetura.py`)."""
from . import advanced, broll_plan, camera, montar, people, post, preflight, recipe, render, resolve, scorecard
from .sfx_bus import LIB, synth_library
from .timeline import Timeline

__all__ = ["LIB", "Timeline", "advanced", "broll_plan", "camera", "montar", "people", "post", "preflight", "recipe", "render", "resolve", "scorecard", "synth_library"]
