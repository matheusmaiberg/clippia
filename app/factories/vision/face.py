"""Detecção de rosto LOCAL com MediaPipe (BlazeFace short range), no lugar da máscara de pele de `edit/camera.py`.

O modelo é um arquivo versionado nesta pasta (~230 KB) e roda em CPU, sem LLM, sem rede, sem gerar imagem.
Só devolve coordenadas: o contrato `faceboxes/1` é determinístico e reproduzível (mesmo VOD + mesmos tempos ->
mesmas janelas). `detect_center` tem a mesma assinatura de `camera.face_box`, então pode ser injetado em
`camera.plan(..., face_detect=...)` sem mudar os chamadores.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

MODEL = Path(__file__).resolve().parent / "models" / "blaze_face_full_range.tflite"
DETECTOR = "mediapipe-blaze-full"
MIN_SCORE = 0.3
SAMPLE_W, SAMPLE_H = 640, 360          # maior que os 320x180 da pele: rosto pequeno na webcam precisa de pixels

_cache: dict = {}


def _engine():
    """Carrega o modelo uma vez por processo. Import lazy: quem não usa visão não paga o custo do MediaPipe."""
    if "engine" not in _cache:
        try:
            from mediapipe import Image as MPImage
            from mediapipe.tasks.python import BaseOptions, vision
            from mediapipe.tasks.python.vision.core.image import ImageFormat
        except ImportError as e:
            raise SystemExit("detecção de rosto exige `pip install mediapipe` (modelo local, sem rede)") from e
        if not MODEL.exists():
            raise SystemExit(f"modelo de rosto ausente: {MODEL}")
        det = vision.FaceDetector.create_from_options(
            vision.FaceDetectorOptions(
                base_options=BaseOptions(model_asset_path=str(MODEL)),
                min_detection_confidence=MIN_SCORE,
            )
        )
        _cache.update(engine=det, image_cls=MPImage, image_format=ImageFormat.SRGB)
    return _cache["engine"], _cache["image_cls"], _cache["image_format"]


def faces(rgb: np.ndarray, min_score: float = MIN_SCORE) -> list[dict]:
    """Rostos em um frame RGB (h, w, 3). Devolve caixas em pixels do frame + centro + confiança."""
    det, ImageCls, fmt = _engine()
    img = ImageCls(fmt, np.ascontiguousarray(np.asarray(rgb, dtype=np.uint8)))
    result = det.detect(img)
    out = []
    for d in result.detections or ():
        score = float(d.categories[0].score) if d.categories else 0.0
        if score < min_score:
            continue
        b = d.bounding_box
        x, y, w, h = float(b.origin_x), float(b.origin_y), float(b.width), float(b.height)
        kp = d.keypoints                                 # normalizados; índice 2 = ponta do nariz (0/1 olhos, 3 boca, 4/5 orelhas)
        nx = float(kp[2].x) * rgb.shape[1] if kp and len(kp) > 2 else x + w / 2
        ny = float(kp[2].y) * rgb.shape[0] if kp and len(kp) > 2 else y + h / 2
        ex = (float(kp[0].x) + float(kp[1].x)) / 2 * rgb.shape[1] if kp and len(kp) > 1 else nx
        ey = (float(kp[0].y) + float(kp[1].y)) / 2 * rgb.shape[0] if kp and len(kp) > 1 else ny
        out.append({"x": x, "y": y, "w": w, "h": h, "cx": x + w / 2, "cy": y + h / 2, "nx": nx, "ny": ny,
                    "ex": ex, "ey": ey, "score": score})
    return out


def _in_roi(face: dict, roi: tuple[float, float, float, float] | None, w: int, h: int) -> bool:
    """Só aceita rosto cujo CENTRO cai na ROI da webcam — gameplay quente não vira 'rosto'. """
    if not roi:
        return True
    x0, y0, x1, y1 = roi
    return x0 * w <= face["cx"] <= x1 * w and y0 * h <= face["cy"] <= y1 * h


def detect_center(src: Path, t: float, roi: tuple[float, float, float, float] | None,
                  source_w: float, source_h: float | None = None,
                  min_score: float = MIN_SCORE, prefer: tuple[float, float] | None = None,
                  multi: list | None = None) -> tuple[float, float] | None:
    """Centro (cx, cy) em pixels da ORIGEM do rosto dentro da ROI; None se não houver.

    Com `prefer` (centro anterior, em px da origem), escolhe o rosto MAIS PRÓXIMO em vez do mais confiável:
    quando duas pessoas estão no quadro, evita trocar de identidade a cada amostra. Sem `prefer`, vale o
    maior score. Os 5 primeiros argumentos são iguais aos de `edit/camera.face_box`.

    `multi` (lista opcional, saída): recebe True quando o frame tem 2+ rostos
    comparáveis (largura >=60% do maior, mesma régua do track) — o `prefer`
    escolheu um deles sem saber quem fala; `track` vira isso em aviso nomeado.
    """
    from factories.edit import camera                 # import lazy (evita ciclo vision -> edit -> vision)
    rgb = camera.frame_rgb(Path(src), float(t), SAMPLE_W, SAMPLE_H)
    found = [f for f in faces(rgb, min_score) if _in_roi(f, roi, SAMPLE_W, SAMPLE_H)]
    if multi is not None:
        if found:
            maior = max(f["w"] for f in found)
            multi.append(sum(1 for f in found if f["w"] >= 0.6 * maior) >= 2)
        else:
            multi.append(False)
    if not found:
        return None
    h_src = float(source_h) if source_h else float(source_w) * SAMPLE_H / SAMPLE_W
    if prefer is not None:
        px, py = prefer[0] * SAMPLE_W / float(source_w), prefer[1] * SAMPLE_H / h_src
        best = min(found, key=lambda f: ((f["cx"] - px) ** 2 + (f["cy"] - py) ** 2) ** 0.5 - 8 * f["score"])
    else:
        best = max(found, key=lambda f: (f["score"], f["w"] * f["h"]))
    return (best["cx"] * float(source_w) / SAMPLE_W, best["cy"] * h_src / SAMPLE_H)


def track(src: Path, segments: list[tuple[float, float]], roi: tuple[float, float, float, float] | None,
          source_w: float, source_h: float | None, default_cx: float, default_cy: float,
          step: float = 0.5, threshold: float = 24.0, min_samples: int = 2,
          detect=None) -> tuple[list[list[float]], list[dict], list[str]]:
    """Amostra o VOD e gera janelas `[t0, t1, cx, cy]` no formato já aceito por `clip.json.cameras`.

    Os centros passam por mediana móvel de 3 amostras antes de virar janela (o detector salta entre rostos
    no mesmo quadro). Uma mudança só vira janela depois de `min_samples` amostras consecutivas acima de
    `threshold` px. Amostra sem rosto cai no centro padrão com AVISO.
    """
    if step <= 0:
        raise SystemExit("passo de amostragem deve ser > 0")
    detect = detect or detect_center
    windows: list[list[float]] = []
    samples: list[dict] = []
    warns: list[str] = []
    for s0, s1 in segments:
        n = max(1, int(round((s1 - s0) / step)))
        times = [s0 + (s1 - s0) * k / n for k in range(n + 1)]

        seg_multi: list[bool] = []

        def sample(t: float, ref: tuple[float, float]):
            caixa: list[bool] = []
            try:
                pos = detect(Path(src), t, roi, source_w, source_h, prefer=ref, multi=caixa)
            except TypeError:                    # detectores injetados/testes com assinatura curta
                try:
                    pos = detect(Path(src), t, roi, source_w, source_h, prefer=ref)
                except TypeError:
                    pos = detect(Path(src), t, roi, source_w, source_h)
            seg_multi.append(bool(caixa[-1]) if caixa else False)
            return pos

        raw: list[tuple[float, float] | None] = []
        ref = (float(default_cx), float(default_cy))
        for t in times:
            pos = sample(t, ref)
            raw.append(pos)
            if pos is not None:
                ref = pos
        if any(seg_multi):
            _ts = ", ".join(f"{t:.1f}s" for t, m in zip(times, seg_multi) if m)
            warns.append(
                f"{s0:.1f}-{s1:.1f}s bloco multirosto ({_ts}): câmera escolheu rosto "
                f"possivelmente errado — confira (preferência pelo rosto anterior)")
        smoothed: list[tuple[float, float] | None] = []
        for i, pos in enumerate(raw):
            if pos is None:
                smoothed.append(None)
                continue
            near = [raw[j] for j in (i - 1, i, i + 1) if 0 <= j < len(raw) and raw[j] is not None]
            smoothed.append((float(np.median([p[0] for p in near])), float(np.median([p[1] for p in near]))))
        start = s0
        seg_windows: list[list[float]] = []
        cur_cx, cur_cy = float(default_cx), float(default_cy)
        pending = 0
        seen = False
        for i, (t, pos) in enumerate(zip(times, smoothed)):
            if pos is None:
                warns.append(f"{t:.2f}s sem rosto na ROI: centro padrão ({cur_cx:g},{cur_cy:g})")
                cx, cy = cur_cx, cur_cy
            else:
                cx, cy = pos
            samples.append({"t": round(t, 3), "cx": round(cx, 1), "cy": round(cy, 1), "detectado": pos is not None})
            if not seen:                       # 1ª amostra define a janela inicial (não gera mudança)
                cur_cx, cur_cy, seen = cx, cy, True
                continue
            if abs(cx - cur_cx) >= threshold or abs(cy - cur_cy) >= threshold:
                pending += 1
            else:
                pending = 0
            if pending >= min_samples:
                cut = times[max(0, i - min_samples + 1)]
                if cut > start:
                    seg_windows.append([round(start, 3), round(cut, 3), round(cur_cx), round(cur_cy)])
                    start = cut
                cur_cx, cur_cy, pending = cx, cy, 0
        seg = [w for w in seg_windows if w[1] > w[0]] + [[round(start, 3), round(s1, 3), round(cur_cx), round(cur_cy)]]
        # janela < 2 s é transição (a pessoa se move/troca de lugar), não mudança de enquadramento
        merged: list[list[float]] = []
        for w in seg:
            if merged and w[1] - w[0] < 2.0:
                merged[-1][1] = w[1]
            else:
                merged.append(w)
        if len(merged) > 1 and merged[-1][1] - merged[-1][0] < 2.0:
            merged[-2][1] = merged[-1][1]
            merged.pop()
        windows += merged
    return windows, samples, warns
