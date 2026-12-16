"""Face tracking: trajetória do nariz por frame -> chaves lineares `[t, cx]` que o `graph.py` compila em `crop x`.

Contrato `track/1` (ver docs/prds/face-tracking-prd.md). Local, sem LLM, sem rede, sem mídia gerada: o MediaPipe só devolve coordenadas.

Camadas: funções PURAS (suavização, blocos, RDP, métricas: testáveis sem vídeo nem MediaPipe) -> detecção com cache em disco
-> `track_for_clip`, que o render e o comando `clippia track` chamam. O render é offline: o filtro é de fase zero (sem atraso).
"""
from __future__ import annotations

import hashlib
import json
import math
import subprocess
from pathlib import Path

import numpy as np

from core.atomicio import read_json, write_json

from .ports import FaceDetector

SCHEMA = "track/1"
ALGO = 8    # muda quando a conta das chaves muda (degrau no meio do frame, filtro de falso positivo, multirosto por bloco, nose_dx, nose_dy, anchor_dx/dy, anchor_y): invalida track.json antigo
RAW_FMT = 2  # formato do cache bruto de detecção (linhas com ex/ey): separado do ALGO para não re-detectar quando só a conta das chaves muda
SAMPLE_W, SAMPLE_H = 640, 360
DEFAULTS = {
    "enabled": False, "detector": "mediapipe-blaze-full", "alvo": "nariz", "amostra_fps": 0,
    "min_score": 0.5, "max_buraco_s": 0.5, "outlier": {"janela": 3, "n": 3.0},
    "suavizacao": {"tipo": "gauss", "sigma_s": 0.33}, "vmax_px_s": 96.0, "zona_morta_px": 0.0,
    "rdp_eps_px": 2.0, "corte_scene": 0.08, "multirosto": "camera", "salto_frac": 0.25, "min_bloco_s": 0.5,
}


def params_of(recipe: dict) -> dict:
    from factories.edit.recipe import deep_merge
    return deep_merge(DEFAULTS, recipe.get("tracking") or {})


# ---------------------------------------------------------------- funções puras

def hampel(x: np.ndarray, janela: int = 3, n: float = 3.0) -> np.ndarray:
    """Troca outliers (|x - mediana local| > n * 1,4826 * MAD) pela mediana local. NaN passa intacto."""
    y = x.copy()
    for i in range(len(x)):
        if np.isnan(x[i]):
            continue
        w = x[max(0, i - janela): i + janela + 1]
        w = w[~np.isnan(w)]
        med = np.median(w)
        mad = 1.4826 * np.median(np.abs(w - med))
        if abs(x[i] - med) > n * max(mad, 1.0):
            y[i] = med
    return y


def fill_gaps(x: np.ndarray, max_gap: int) -> tuple[np.ndarray, int]:
    """Interpola linear os buracos (NaN) de até `max_gap` frames; os maiores ficam NaN. -> (x, nº de frames ainda sem valor)."""
    y = x.copy()
    n = len(y)
    i = 0
    while i < n:
        if not np.isnan(y[i]):
            i += 1
            continue
        j = i
        while j < n and np.isnan(y[j]):
            j += 1
        if i > 0 and j < n and (j - i) <= max_gap:
            y[i:j] = np.interp(np.arange(i, j), [i - 1, j], [y[i - 1], y[j]])
        i = j
    return y, int(np.isnan(y).sum())


def gauss_zero_phase(x: np.ndarray, sigma_frames: float) -> np.ndarray:
    """Média gaussiana simétrica (sem atraso), borda replicada."""
    if sigma_frames <= 0 or len(x) < 2:
        return x.copy()
    r = max(1, int(round(3 * sigma_frames)))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma_frames) ** 2)
    k /= k.sum()
    return np.convolve(np.pad(x, r, mode="edge"), k, mode="valid")


def limit_velocity(x: np.ndarray, vmax: float) -> np.ndarray:
    """Limita |Δx| por frame (ida e volta, para não criar atraso). Rede de segurança contra saltos residuais."""
    if vmax <= 0 or len(x) < 2:
        return x.copy()
    y = x.copy()
    for i in range(1, len(y)):
        y[i] = y[i - 1] + np.clip(y[i] - y[i - 1], -vmax, vmax)
    for i in range(len(y) - 2, -1, -1):
        y[i] = y[i + 1] + np.clip(y[i] - y[i + 1], -vmax, vmax)
    return y


def deadzone(x: np.ndarray, dz: float) -> np.ndarray:
    """Histerese: o quadro só se mexe quando o alvo sai de ±dz do ponto atual ("câmera calma"). 0 = desligada."""
    if dz <= 0:
        return x.copy()
    y = x.copy()
    for i in range(1, len(y)):
        d = x[i] - y[i - 1]
        y[i] = y[i - 1] if abs(d) <= dz else x[i] - np.sign(d) * dz
    return y


def rdp(t: np.ndarray, x: np.ndarray, eps: float) -> list[int]:
    """Ramer–Douglas–Peucker em x(t): índices a manter; o erro vertical máximo da interpolação linear é ≤ eps."""
    keep = {0, len(t) - 1}
    stack = [(0, len(t) - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        interp = np.interp(t[a + 1:b], [t[a], t[b]], [x[a], x[b]])
        err = np.abs(x[a + 1:b] - interp)
        k = int(np.argmax(err))
        if err[k] > eps:
            m = a + 1 + k
            keep.add(m)
            stack += [(a, m), (m, b)]
    return sorted(keep)


def choose_face(rows: list[list[dict]], min_score: float, salto_px: float) -> tuple[list[dict | None], float]:
    """Segue UMA identidade: começa no rosto de maior (score·largura) e depois o mais próximo do anterior.
    -> (rosto por frame, fração de frames com 2+ rostos comparáveis)."""
    out: list[dict | None] = []
    prev = None
    multi = 0
    for faces in rows:
        fs = [f for f in faces if f["score"] >= min_score]
        if len(fs) >= 2:
            big = max(f["w"] for f in fs)
            if sum(1 for f in fs if f["w"] >= 0.6 * big) >= 2:
                multi += 1
        if not fs:
            out.append(None)
            continue
        if prev is None:
            best = max(fs, key=lambda f: f["score"] * f["w"])
        else:
            best = min(fs, key=lambda f: abs(f["nx"] - prev["nx"]) - 20 * f["score"])
            if abs(best["nx"] - prev["nx"]) > salto_px:
                best = max(fs, key=lambda f: f["score"] * f["w"])
        out.append(best)
        prev = best
    return out, (multi / len(rows) if rows else 0.0)


def multi_flags(rows: list[list[dict]], min_score: float) -> np.ndarray:
    """Por frame: há 2+ rostos comparáveis (a mesma regra de `choose_face`)? A decisão de multirosto é por BLOCO (plano), não por trecho:
    um trecho com plano aberto (2 rostos) e plano fechado (1 rosto) não pode mandar o fechado para a câmera/`default_cx`."""
    out = np.zeros(len(rows), dtype=bool)
    for i, faces in enumerate(rows):
        fs = [f for f in faces if f["score"] >= min_score]
        if len(fs) >= 2:
            big = max(f["w"] for f in fs)
            out[i] = sum(1 for f in fs if f["w"] >= 0.6 * big) >= 2
    return out


def filter_false_positives(ts: np.ndarray, rows: list[list[dict]], cuts: list[float], min_score: float,
                           janela_px: float, min_run: int = 3) -> tuple[list[list[dict]], int]:
    """Tira caixas que não são rosto: largura fora de 0,5-2x a mediana do plano (trecho entre cortes) ou que não persistem
    `min_run`+ frames quase na mesma posição (±0,15·janela). Rostos abaixo de `min_score` passam intactos (o `choose_face` já os ignora).
    -> (rows filtradas, nº de caixas removidas). Trechos com menos de `min_run` frames não são filtrados."""
    n = len(rows)
    if n < min_run:
        return rows, 0
    tol = 0.15 * janela_px
    bounds = sorted({0, n} | {int(np.searchsorted(ts, c)) for c in cuts if ts[0] < c < ts[-1]})
    keep = [[True] * len(r) for r in rows]
    for a, b in zip(bounds, bounds[1:]):
        ws = [f["w"] for r in rows[a:b] for f in r if f["score"] >= min_score]
        med = float(np.median(ws)) if ws else 0.0

        def chain(i: int, j: int, step: int) -> int:
            cur, k, run = rows[i][j]["nx"], i + step, 0
            while a <= k < b:
                near = [f for f in rows[k] if f["score"] >= min_score and abs(f["nx"] - cur) <= tol]
                if not near:
                    break
                cur = min(near, key=lambda f: abs(f["nx"] - cur))["nx"]
                run += 1
                k += step
            return run

        for i in range(a, b):
            for j, f in enumerate(rows[i]):
                if f["score"] < min_score:
                    continue
                if med and not (0.5 * med <= f["w"] <= 2.0 * med):
                    keep[i][j] = False
                elif b - a >= min_run and 1 + chain(i, j, -1) + chain(i, j, 1) < min_run:
                    keep[i][j] = False
    removed = sum(1 for r in keep for k in r if not k)
    return [[f for f, k in zip(r, kk) if k] for r, kk in zip(rows, keep)], removed


def split_blocks(ts: list[float], cuts: list[float], jumps: list[int]) -> list[tuple[int, int]]:
    """Índices [a, b) de cada bloco: cortem em cada tempo de `cuts` e em cada índice de `jumps` (salto grande do rosto)."""
    idx = {0, len(ts)}
    tol = 0.25 * float(np.median(np.diff(ts))) if len(ts) > 1 else 0.0   # `cuts` vêm do pts do ffmpeg (6 casas), `ts` tem 4: sem folga o corte cai 1 frame tarde
    for c in cuts:
        idx.add(int(np.searchsorted(ts, c - tol)))
    idx |= {j for j in jumps if 0 < j < len(ts)}
    b = sorted(i for i in idx if 0 <= i <= len(ts))
    return [(b[k], b[k + 1]) for k in range(len(b) - 1) if b[k + 1] > b[k]]


def smooth_block(x: np.ndarray, fps: float, p: dict, lo: float, hi: float) -> tuple[np.ndarray, int]:
    """Pipeline de um bloco (x em px da fonte, NaN = sem rosto): Hampel -> buracos -> Gauss -> vmax -> zona morta -> clamp.
    -> (trajetória, frames sem valor preenchidos pelo vizinho mais próximo)."""
    y = hampel(x, int(p["outlier"]["janela"]), float(p["outlier"]["n"]))
    y, faltam = fill_gaps(y, int(round(float(p["max_buraco_s"]) * fps)))
    if faltam:                                              # buraco longo: segura o último/primeiro valor válido (o chamador avisa)
        ok = ~np.isnan(y)
        y = np.interp(np.arange(len(y)), np.flatnonzero(ok), y[ok])
    y = gauss_zero_phase(y, float(p["suavizacao"]["sigma_s"]) * fps)
    y = limit_velocity(y, float(p["vmax_px_s"]) / fps)
    y = deadzone(y, float(p["zona_morta_px"]))
    return np.clip(y, lo, hi), faltam


def cameras_to_pre(cameras: list, segments: list[tuple[float, float]], offsets: list[float]) -> list[tuple[float, float, float]]:
    """Janelas de câmera `[de, ate, cx(, cy)]` (tempo da ORIGEM) -> `(t0, t1, cx)` na linha concatenada pré-speed (o referencial das chaves)."""
    out: list[tuple[float, float, float]] = []
    for row in cameras:
        for (s0, s1), off in zip(segments, offsets):
            lo, hi = max(row[0], s0), min(row[1], s1)
            if lo < hi:
                out.append((lo - s0 + off, hi - s0 + off, float(row[2])))
    return sorted(out)


def _camera_cx(t_pre: float, cams: list[tuple[float, float, float]], default: float) -> tuple[float, bool]:
    for t0, t1, cx in cams:
        if t0 <= t_pre < t1:
            return cx, True
    return default, False


def compute_keys(detect_rows: list[dict], segments: list[tuple[float, float]], offsets: list[float], fps: float,
                 src_w: float, janela_px: float, default_cx: float, p: dict,
                 cuts_by_seg: list[list[float]], cameras_pre: list[tuple[float, float, float]] | None = None,
                 src_h: float = 1080.0) -> dict:
    """detect_rows[i] = {"t": [...], "faces": [[{score,nx,w}...], ...]} do segmento i (tempos da ORIGEM). Pura: sem I/O.
    `cameras_pre` (janelas de câmera na linha concatenada) valem nos blocos sem rosto/multirosto; sem janela, `default_cx`.
    -> {chaves [[t_concat, cx, nose_dx, nose_dy]] (desvios do nariz vs centro do rosto escolhido, normalizados; 0 sem rosto), blocos, metricas, avisos}."""
    cams = cameras_pre or []
    lo, hi = janela_px / 2, src_w - janela_px / 2
    keys: list[list[float]] = []
    blocos: list[dict] = []
    avisos: list[str] = []
    nose_all: list[float] = []
    traj_all: list[float] = []
    box_cx: list[float] = []
    box_w: list[float] = []
    starts: list[int] = []
    cnt = {"fallback_frames": 0, "sem_rosto_preenchido": 0, "falso_positivo": 0}
    meio = 0.5 / fps                                         # degrau no meio do intervalo entre frames: o frame do corte nunca cai no lado errado
    nseg = len(segments)
    off_real = 0.0                                           # o concat do render soma a duração REAL de cada trecho (nº de frames / fps), não (s1 - s0)
    for si, ((s0, s1), off_nom, seg, cuts) in enumerate(zip(segments, offsets, detect_rows, cuts_by_seg)):
        off, off_real = off_real, off_real + len(seg["t"]) / fps
        ts = np.asarray(seg["t"], dtype=float)
        if not len(ts):
            continue
        ts0 = float(ts[0])                                   # 1º frame real do trecho (não s0): é o instante 0 do trecho no concat
        faces_seg, fp = filter_false_positives(ts, seg["faces"], cuts, float(p["min_score"]), janela_px)
        cnt["falso_positivo"] += fp
        if fp:
            avisos.append(f"tracking_falso_positivo: {fp} caixa(s) descartada(s) em {ts[0]:.2f}-{ts[-1]:.2f}s (largura fora do plano ou sem persistência)")
        chosen, _ = choose_face(faces_seg, float(p["min_score"]), float(p["salto_frac"]) * src_w)
        mflags = multi_flags(faces_seg, float(p["min_score"]))
        nx = np.array([f["nx"] if f else np.nan for f in chosen], dtype=float)
        jumps = [i for i in range(1, len(nx)) if not np.isnan(nx[i]) and not np.isnan(nx[i - 1])
                 and abs(nx[i] - nx[i - 1]) > float(p["salto_frac"]) * src_w]
        blocks_seg = split_blocks(list(ts), cuts, jumps)
        for a, b in blocks_seg:
            bt, bx = ts[a:b], nx[a:b]
            det = float(np.mean(~np.isnan(bx)))
            multi = float(np.mean(mflags[a:b])) if b > a else 0.0
            t_end = float(bt[-1]) + 1.0 / fps
            if det < 0.5 or (multi > 0.3 and p["multirosto"] == "camera"):
                origem = "camera" if multi > 0.3 else "padrao"
                pairs = [_camera_cx(off_nom + float(t) - s0, cams, default_cx) for t in bt]
                traj = np.clip(np.array([c for c, _ in pairs]), lo, hi)
                fonte = "da câmera" if any(h for _, h in pairs) else "padrão"
                avisos.append(f"tracking_{'multirosto' if multi > 0.3 else 'sem_rosto'}: bloco {bt[0]:.2f}-{t_end:.2f}s fica em cx={float(traj[0]):g} ({fonte})")
            else:
                origem = "rosto"
                traj, faltam = smooth_block(bx, fps, p, lo, hi)
                if faltam:
                    avisos.append(f"tracking_buraco: {faltam} frame(s) sem rosto em {bt[0]:.2f}-{t_end:.2f}s seguraram o vizinho")
                if np.any((bx < lo) | (bx > hi)):
                    avisos.append(f"tracking_borda: nariz fora da janela de recorte em {bt[0]:.2f}-{t_end:.2f}s (quadro encosta na borda)")
            borda = a == 0 or b == len(ts)
            if borda and len(blocks_seg) > 1 and t_end - bt[0] < float(p["min_bloco_s"]):
                avisos.append(f"tracking_plano_relampago: {bt[0]:.2f}-{t_end:.2f}s ({t_end - bt[0]:.2f}s) na borda do trecho: sobra de outro plano? recue o {'início' if a == 0 else 'fim'} do trecho")
            elif t_end - bt[0] < 0.2:
                avisos.append(f"tracking_bloco_curto: {bt[0]:.2f}-{t_end:.2f}s ({t_end - bt[0]:.2f}s): flash de plano?")
            kept = rdp(bt, traj, float(p["rdp_eps_px"]))
            ini = meio if (si > 0 or a > 0) else 0.0         # só o início/fim do CLIPE ficam no tempo exato
            fim = meio if (si < nseg - 1 or b < len(ts)) else 0.0
            def _nd(j, chave_nariz, chave_centro, chave_dim):
                f = chosen[a + j] if a + j < len(chosen) else None
                if origem == "rosto" and f and f.get(chave_dim) and chave_nariz in f and chave_centro in f:
                    return float((f[chave_nariz] - f[chave_centro]) / f[chave_dim])
                return 0.0
            ndx = [_nd(j, "nx", "cx", "w") for j in range(len(bt))]   # nariz − centro do rosto (x), pela largura
            ndy = [_nd(j, "ny", "cy", "h") for j in range(len(bt))]   # idem em y, pela altura
            # ponto médio olhos<->nariz − centro do rosto (âncora de legenda): sem olhos na detecção, cai no nariz
            adx, ady = [], []
            for j in range(len(bt)):
                f = chosen[a + j] if a + j < len(chosen) else None
                if origem == "rosto" and f and f.get("w") and f.get("h") and "ex" in f and "ey" in f:
                    adx.append(float(((f["ex"] + f["nx"]) / 2 - f["cx"]) / f["w"]))
                    ady.append(float(((f["ey"] + f["ny"]) / 2 - f["cy"]) / f["h"]))
                else:
                    adx.append(ndx[j]); ady.append(ndy[j])
            ay = []
            for j in range(len(bt)):
                f = chosen[a + j] if a + j < len(chosen) else None
                if origem == "rosto" and f and "ny" in f:
                    ay.append(float((f["ey"] + f["ny"]) / 2) if "ey" in f else float(f["ny"]))  # olhos<->nariz; sem olhos, linha do nariz
                else:
                    ay.append(float(src_h) / 2)
            for i in kept:
                keys.append([round(off + float(bt[i]) - ts0 - (ini if i == 0 else 0.0), 4), round(float(traj[i]), 2),
                             round(ndx[i], 3), round(ndy[i], 3), round(adx[i], 3), round(ady[i], 3), round(ay[i], 1)])
            keys.append([round(off + t_end - ts0 - fim, 4), round(float(traj[-1]), 2), round(ndx[-1], 3), round(ndy[-1], 3),
                         round(adx[-1], 3), round(ady[-1], 3), round(ay[-1], 1)])
            blocos.append({"de": round(float(bt[0]), 3), "ate": round(t_end, 3), "origem": origem, "deteccao": round(det, 3)})
            starts.append(len(traj_all))
            nose_all += [v for v in bx]
            traj_all += list(traj)
            for f in chosen[a:b]:
                box_cx.append(float(f.get("cx", f["nx"])) if f and origem == "rosto" else np.nan)
                box_w.append(float(f["w"]) if f and origem == "rosto" else np.nan)
            if origem == "rosto":
                cnt["sem_rosto_preenchido"] += int(np.isnan(bx).sum())
            else:
                cnt["fallback_frames"] += len(bx)
    res = metrics(np.array(nose_all), np.array(traj_all), fps, janela_px, blocos, starts)
    res.update(ec_metrics(np.array(box_cx), np.array(box_w), np.array(traj_all), janela_px, starts, cnt))
    return {"chaves": _monotonic(_dedupe(keys)), "blocos": blocos, "avisos": avisos, "metricas": res}


def _dedupe(keys: list[list[float]]) -> list[list[float]]:
    """Mantém o degrau seco do corte (mesmo t, x diferente) mas remove pontos repetidos idênticos."""
    out: list[list[float]] = []
    for k in keys:
        if not out or k != out[-1]:
            out.append(k)
    return out


def _monotonic(keys: list[list[float]]) -> list[list[float]]:
    """Garante t não decrescente (o `track_expr` descarta pares invertidos). Inversões vêm de arredondamento (1e-4) nas costuras."""
    out: list[list[float]] = []
    for k in keys:
        out.append([max(k[0], out[-1][0]) if out else k[0], k[1], *k[2:]])
    return out


def ec_metrics(box_cx: np.ndarray, box_w: np.ndarray, traj: np.ndarray, janela_px: float, starts: list[int], cnt: dict) -> dict:
    """Enquadramento correto (EC) automático, só nos frames com rosto em bloco `rosto`: ≥ 90 % da caixa dentro da janela 9:16 e
    centro da caixa a ≤ janela/4 do centro do quadro. Referência = a própria detecção (circular nos erros do detector).
    A identidade (o rosto certo) não é medida aqui. `erro_corte` = falhas nos 2 primeiros frames de um bloco."""
    ok = ~np.isnan(box_cx)
    if not ok.any():
        return {"ec": None, "ec_frames": 0, "ec_por_causa": {"erro_corte": 0, "erro_borda": 0, "erro_descentrado": 0, **cnt}}
    l, r = box_cx - box_w / 2, box_cx + box_w / 2
    dentro = (np.minimum(r, traj + janela_px / 2) - np.maximum(l, traj - janela_px / 2)) / np.where(ok, box_w, 1)
    f_borda = ok & (dentro < 0.9)
    f_centro = ok & (np.abs(box_cx - traj) > janela_px / 4)
    ruim = f_borda | f_centro
    perto = np.zeros(len(traj), bool)
    for s in starts:
        perto[s:s + 2] = True
    n = int(ok.sum())
    return {"ec": round(float(1 - ruim.sum() / n), 4), "ec_frames": n,
            "ec_por_causa": {"erro_corte": int((ruim & perto).sum()), "erro_borda": int((f_borda & ~perto).sum()),
                             "erro_descentrado": int((f_centro & ~f_borda & ~perto).sum()), **cnt}}


def metrics(nose: np.ndarray, traj: np.ndarray, fps: float, janela_px: float, blocos: list[dict], starts: list[int] | None = None) -> dict:
    if not len(traj):
        return {}
    v = np.abs(np.diff(traj))                                # px da FONTE por frame (≈ 1,8x isso em px de saída)
    if starts is not None:                                   # degraus entre blocos (corte/costura) saem pelo ÍNDICE, não por limiar de px
        v = np.delete(v, [s - 1 for s in starts if 0 < s <= len(v)])
    else:
        v = v[v < janela_px / 2]
    acc = np.abs(np.diff(v)) if len(v) > 1 else np.array([0.0])
    ok = ~np.isnan(nose)
    terco = float(np.mean(np.abs(nose[ok] - traj[ok]) <= janela_px / 6)) if ok.any() else 0.0
    return {"deteccao": round(float(np.mean(ok)), 3), "vel_p95_px_fonte": round(float(np.percentile(v, 95)), 2) if len(v) else 0.0,
            "vel_max_px_fonte": round(float(v.max()), 2) if len(v) else 0.0, "acel_p95": round(float(np.percentile(acc, 95)), 2),
            "terco_central": round(terco, 3), "blocos": len(blocos), "fps": round(fps, 3)}


# ---------------------------------------------------------------- I/O: probe, detecção com cache, cortes

def probe(src: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate,start_time",
                          "-of", "json", str(src)], capture_output=True, text=True, check=True).stdout
    s = json.loads(out)["streams"][0]
    a, b = s["r_frame_rate"].split("/")
    return {"w": int(s["width"]), "h": int(s["height"]), "fps": float(a) / float(b), "start": float(s.get("start_time") or 0.0)}


def detect_segment(src: Path, s0: float, s1: float, fps: float) -> dict:
    """Todos os frames do trecho a 640x360 -> {"t": [...], "faces": [[{score, nx, ny, w, cx, cy}]]} em px da FONTE."""
    from . import face
    from core import log as logevt  # noqa: F401
    pr = probe(src)
    sx, sy = pr["w"] / SAMPLE_W, pr["h"] / SAMPLE_H
    fps = pr["fps"]                                          # grade exata (24000/1001...), não o arredondado do chamador
    t_first = pr["start"] + math.ceil((s0 - pr["start"]) * fps - 1e-4) / fps   # `-ss` preciso descarta frames com pts < s0: o 1º real fica até 1 frame depois
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{s0:.3f}", "-t", f"{s1 - s0:.3f}", "-i", str(src),
           "-vf", f"scale={SAMPLE_W}:{SAMPLE_H}", "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    ts, rows, k = [], [], 0
    n = SAMPLE_W * SAMPLE_H * 3
    while True:
        buf = proc.stdout.read(n)
        if len(buf) < n:
            break
        rgb = np.frombuffer(buf, np.uint8).reshape(SAMPLE_H, SAMPLE_W, 3)
        fs = []
        for f in face.faces(rgb, face.MIN_SCORE):
            fs.append({"score": round(f["score"], 3), "nx": round(f["nx"] * sx, 1), "ny": round(f["ny"] * sy, 1),
                       "ex": round(f["ex"] * sx, 1), "ey": round(f["ey"] * sy, 1),
                       "w": round(f["w"] * sx, 1), "cx": round(f["cx"] * sx, 1), "cy": round(f["cy"] * sy, 1)})
        ts.append(round(t_first + k / fps, 4))
        rows.append(fs)
        k += 1
    proc.wait()
    return {"t": ts, "faces": rows}


DETECTORS: dict[str, "FaceDetector"] = {"mediapipe-blaze-full": detect_segment}   # adaptadores registrados (porta: ports.FaceDetector)


def _cache_key(src: Path, segments, detector: str) -> str:
    st = Path(src).stat()
    raw = json.dumps(["passthrough", str(src), st.st_size, int(st.st_mtime), [list(s) for s in segments], detector, SAMPLE_W, SAMPLE_H, RAW_FMT])
    return hashlib.sha1(raw.encode()).hexdigest()


def scene_cuts_for(src: Path, segments, thr: float) -> list[list[float]]:
    from factories.edit import camera
    return [[c for c in camera.scene_cuts(src, s0, s1, thr) if s0 + 0.05 < c < s1 - 0.05] for s0, s1 in segments]


def track_for_clip(c, spec: dict, recipe: dict, src: Path, tl, out_json: Path, force: bool = False,
                   detector: FaceDetector | None = None) -> dict:
    """Calcula (ou reaproveita) a trajetória do clipe e grava `out_json` (track/1). Cache bruto em <campanha>/.clippia/cache/track;
    mudar só a suavização não re-detecta. `chave` invalida o track.json quando fonte/trechos/parâmetros mudam."""
    p = params_of(recipe)
    segs = [tuple(s) for s in tl.segments]
    pr = probe(src)
    if pr["w"] < pr["h"]:
        raise SystemExit("tracking exige fonte horizontal (a fonte é vertical: não há o que seguir)")
    cv = recipe["canvas"]
    janela = pr["h"] * cv["w"] / cv["h"]
    default_cx = float(recipe.get("framing", {}).get("default_cx", pr["w"] / 2))
    cams = spec.get("cameras", [])
    chave = hashlib.sha1(json.dumps([_cache_key(src, segs, p["detector"]), p, [round(float(x), 3) for s in segs for x in s],
                                     cams, default_cx, SCHEMA, ALGO], sort_keys=True).encode()).hexdigest()
    if not force and out_json.exists():
        try:
            old = read_json(out_json)
            if old.get("chave") == chave:
                return old
        except Exception:
            pass
    cache = Path(c.cache_dir) / "track"
    raw_f = cache / f"{_cache_key(src, segs, p['detector'])}.json"
    if raw_f.exists():
        det = read_json(raw_f)
    else:
        if detector is None and p["detector"] not in DETECTORS:
            raise SystemExit(f"detector '{p['detector']}' desconhecido; disponíveis: {', '.join(DETECTORS)}")
        detect = detector or DETECTORS[p["detector"]]
        det = [detect(src, a, b, pr["fps"]) for a, b in segs]
        cache.mkdir(parents=True, exist_ok=True)
        write_json(raw_f, det)
    cuts = scene_cuts_for(src, segs, float(p["corte_scene"]))
    res = compute_keys(det, segs, tl.offsets, pr["fps"], float(pr["w"]), janela, default_cx, p, cuts,
                       cameras_pre=cameras_to_pre(cams, segs, tl.offsets), src_h=float(pr["h"]))
    doc = {"schema": SCHEMA, "clip": spec.get("id", ""), "receita": recipe.get("name", ""), "fonte": str(src),
           "fonte_w": pr["w"], "fonte_h": pr["h"], "fps_fonte": round(pr["fps"], 3), "janela_px": round(janela, 2), "detector": p["detector"],
           "modelo": "blaze_face_full_range.tflite", "params": p, "chave": chave, "trechos": [list(s) for s in segs], **res}
    write_json(out_json, doc, indent=1)
    return doc


# ---------------------------------------------------------------- depuração visual

def plot(doc: dict, det: list[dict], png: Path) -> None:
    """x(t): nariz bruto (pontos), trajetória (linha) e faixa da janela de recorte. Eixo t = linha concatenada."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    segs, janela = doc["trechos"], doc["janela_px"]
    offs, o = [], 0.0
    for a, b in segs:
        offs.append(o)
        o += b - a
    fig, ax = plt.subplots(figsize=(12, 4))
    for (s0, _), off, d in zip(segs, offs, det):
        for t, fs in zip(d["t"], d["faces"]):
            if fs:
                f = max(fs, key=lambda f: f["score"] * f["w"])
                ax.plot(off + t - s0, f["nx"], ".", color="#bbb", ms=2)
    k = np.array(doc["chaves"])
    ax.fill_between(k[:, 0], k[:, 1] - janela / 2, k[:, 1] + janela / 2, step=None, color="#4c8", alpha=0.2, label="janela 9:16")
    ax.plot(k[:, 0], k[:, 1], "-", color="#e33", lw=1.5, label="trajetória")
    for off in offs[1:]:
        ax.axvline(off, color="k", lw=0.5, ls=":")
    ax.set_xlabel("t no clipe (s)")
    ax.set_ylabel("x na fonte (px)")
    ax.legend(loc="upper right")
    fig.tight_layout()
    fig.savefig(png, dpi=110)
    plt.close(fig)


def sheet(doc: dict, src: Path, jpg: Path, every_s: float = 1.0) -> None:
    """Contact sheet 1 frame/s da FONTE 16:9 com o recorte (retângulo) e o nariz detectado."""
    import cv2
    from factories.edit import camera
    k = np.array(doc["chaves"])
    segs, janela = doc["trechos"], doc["janela_px"]
    tiles, o = [], 0.0
    for a, b in segs:
        t = 0.0
        while t < b - a:
            fr = camera.frame_rgb(src, a + t, 480, 270).astype(np.uint8)
            fr = np.ascontiguousarray(fr[:, :, ::-1])
            sc = 480 / doc.get("fonte_w", 1920)
            cx = float(np.interp(o + t, k[:, 0], k[:, 1]))
            cv2.rectangle(fr, (int((cx - janela / 2) * sc), 0), (int((cx + janela / 2) * sc), 269), (0, 255, 0), 2)
            cv2.putText(fr, f"{o + t:.1f}s", (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
            tiles.append(fr)
            t += every_s
        o += b - a
    cols = 4
    while len(tiles) % cols:
        tiles.append(np.zeros_like(tiles[0]))
    rows = [np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)]
    cv2.imwrite(str(jpg), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 80])
