"""Porta única da factory vision para quem está fora dela (hoje: o edit). Só re-exports: nada de lógica aqui (guarda em `tests/test_arquitetura.py`)."""
from . import autocam, face, track, trackdoc
from .trackdoc import TrackDocument, TrackSemChavesError

__all__ = ["TrackDocument", "TrackSemChavesError", "autocam", "face", "track", "trackdoc"]
