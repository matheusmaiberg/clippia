"""Portas do face tracking (arquitetura hexagonal): o núcleo (`track.py`: suavização, blocos, RDP, chaves) só conhece estes contratos.
Adaptadores concretos (MediaPipe hoje; qualquer outro detector amanhã) entram por `track.DETECTORS`, sem tocar no núcleo.
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol


class FaceDetector(Protocol):
    """Detecção por frame de um trecho [s0, s1) da fonte. Devolve {"t": [tempos da ORIGEM], "faces": [[{score, nx, ny, w, cx, cy}, ...] por frame]}
    com x/y/w em px da FONTE (`nx`,`ny` = ponta do nariz). Sem I/O de projeto: só lê o vídeo."""

    def __call__(self, src: Path, s0: float, s1: float, fps: float) -> dict: ...
