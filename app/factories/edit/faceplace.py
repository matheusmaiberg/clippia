"""Geometria única do rosto no frame final — wrapper fino sobre `camera_plan` (fonte única).

Esta folha mantém as assinaturas públicas históricas (`mask_shift_px`, `grid_lines`,
`face_lines`, `window_rect`, `face_centers`, `adjust_crop_keys`, `anchor`): a geometria
propriamente dita (cortes, gesto de gaze, zoom, smoothing) mora em `camera_plan.CameraPlan`,
construído aqui sem timeline — os cortes vêm dos trechos/blocos do track_doc.
"""
from __future__ import annotations

from factories.vision.trackdoc import TrackDocument

from .camera_plan import CameraPlan, _gaze_line, face_lines, grid_lines, mask_shift_px, window_rect  # noqa: F401  (re-export compat)

__all__ = ["mask_shift_px", "grid_lines", "face_lines", "window_rect",
           "face_centers", "adjust_crop_keys", "anchor"]


def face_centers(doc: dict | TrackDocument | None, recipe: dict) -> list[tuple[float, float, float]] | None:
    """Centros do rosto por chave do track, já no frame final (delegado ao plano)."""
    return CameraPlan.build(recipe, None, doc).face_points()


def adjust_crop_keys(doc: dict | TrackDocument | None, recipe: dict) -> list[list[float]] | None:
    """Chaves `[t, cx]` ajustadas para o crop do grafo (modo gaze), delegadas ao plano."""
    return CameraPlan.build(recipe, None, doc).crop_keys()


def anchor(doc: dict | TrackDocument | None, recipe: dict) -> dict | None:
    """Dict pronto para `captions.events(face_anchor=...)`; None sem track utilizável (delegado ao plano)."""
    return CameraPlan.build(recipe, None, doc).anchor()
