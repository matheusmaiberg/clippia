"""Porta única do edit para quem está fora dele (hoje: o swarm e o cli de assets). Só re-exports: nada de lógica aqui (guarda em `tests/test_arquitetura.py`)."""
from . import advanced, broll_plan, broll_planner, broll_resolve, broll_slots, broll_texts, camera, helpers, montar, people, post, post_io, preflight, recipe, render, resolve, review, scorecard, validar
from .sfx_bus import LIB, synth_library
from .timeline import Timeline

__all__ = ["LIB", "Timeline", "advanced", "broll_plan", "broll_planner", "broll_resolve", "broll_slots", "broll_texts", "camera", "helpers", "montar", "people", "post", "post_io", "preflight", "recipe", "render", "resolve", "review", "scorecard", "synth_library", "validar"]
