"""Câmeras automáticas antes do pré-voo/render (rodada guillaume, P0).

Mesma detecção do `faces --write` (`vision.face.track`, MediaPipe local):
amostra cada trecho do spec e devolve as janelas `[t0, t1, cx, cy]` no tempo
de ORIGEM. Substitui a medição manual de frames p/ preencher `clip.yaml:cameras`
(e o ERRO `sem_janela_camera` / o beco observado no C01, em que `faces`/`track`
só resolvia spec já renderizado).

Falha é nomeada e sempre traz o comando manual exato equivalente — nunca
câmera inventada: detector quebrado/ausente ou nenhuma amostra com rosto
vira `SystemExit("cameras_automaticas_falhou: ...")`.
"""
from __future__ import annotations

from pathlib import Path


def comando_manual_faces(campaign: str = "", *, spec: str = "", clip: str = "") -> str:
    """Comando manual exato equivalente ao passo automático que falhou."""
    base = "clippia faces"
    if campaign:
        base += f" --campaign {campaign}"
    if spec:
        base += f" --spec {spec}"
    elif clip:
        base += f" --clip {clip}"
    return base + " --write"


def detectar_janelas(src, segs, recipe: dict, *, detect=None, step: float = 0.5,
                     threshold: float = 24.0, comando_manual: str = "") -> tuple[list, list[str]]:
    """Janelas de câmera p/ os trechos `segs` (tempo de origem) via `face.track`.

    `detect` injetável p/ teste (assinatura de `face.detect_center`); sem ele,
    vale `factories.vision.face.detect_center` resolvido na chamada.
    Devolve `(janelas, avisos)`; qualquer falha vira SystemExit nomeado com o
    comando manual (parâmetro, ou o genérico `clippia faces ... --write`)."""
    from . import face

    manual = comando_manual or comando_manual_faces()
    fr = recipe.get("framing", {}) or {}
    sw = float(recipe.get("canvas", {}).get("source_w") or 1280)
    sh = float(fr.get("src_h") or recipe.get("layout", {}).get("src_h") or 720)
    roi = tuple(float(x) for x in (fr.get("webcam_roi") or ())) or None
    if roi is not None and len(roi) != 4:
        roi = None
    default_cx = float(fr.get("default_cx", sw / 2))
    default_cy = float(recipe.get("layout", {}).get("anchor_y_src", 0.0))
    segs = [(float(a), float(b)) for a, b in segs if float(b) > float(a)]
    if not segs:
        raise SystemExit(
            f"cameras_automaticas_falhou: spec sem trechos p/ detectar rostos; "
            f"rode manual: {manual}")
    try:
        windows, samples, warns = face.track(
            Path(src), segs, roi, sw, sh, default_cx, default_cy,
            step=float(step), threshold=float(threshold),
            detect=detect or face.detect_center)
    except SystemExit as e:
        raise SystemExit(
            f"cameras_automaticas_falhou: {e}; rode manual: {manual}") from e
    except Exception as e:  # detector/ffmpeg quebrou no meio — nomeado, nunca traceback cru
        raise SystemExit(
            f"cameras_automaticas_falhou: {type(e).__name__}: {e}; rode manual: {manual}") from e
    if not windows or not any(s.get("detectado") for s in samples):
        raise SystemExit(
            f"cameras_automaticas_falhou: nenhum rosto detectado nos trechos "
            f"({len(samples)} amostras, {len(warns)} avisos); rode manual: {manual}")
    return windows, warns
