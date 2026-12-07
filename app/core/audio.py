"""Features de áudio por janela, compartilhadas por `moments/signals` e `core/transcript_health`.

Fica no core (e não em factories) porque a saúde da transcrição também mede energia do wav; mover a
função para cá evita `core -> factories` (proibido por `test_arquitetura`).
"""
from __future__ import annotations

import numpy as np

SR = 16000


def frame_features(x: np.ndarray, sr: int, frame_ms: float, hop_ms: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """-> (db por janela, zcr por janela, tempo do centro da janela em s). Vetorizado por soma cumulativa
    (não materializa a matriz n×frame: roda em streams de horas sem estourar a RAM). Arrays vazios se o áudio for curto."""
    frame = max(int(sr * frame_ms / 1000.0), 1)
    hop = max(int(sr * hop_ms / 1000.0), 1)
    n = len(x)
    num = (n - frame) // hop + 1
    if num <= 0:
        z = np.zeros(0, dtype=np.float32)
        return z, z, z
    idx = np.arange(num) * hop
    x2 = np.asarray(x, dtype=np.float64) ** 2
    cs = np.concatenate([[0.0], np.cumsum(x2)])
    sums = cs[idx + frame] - cs[idx]
    rms = np.sqrt(sums / frame + 1e-12)
    db = 20.0 * np.log10(rms + 1e-9)
    changes = (np.abs(np.diff(np.sign(x))) > 0).astype(np.float64)          # 1 por cruzamento por zero
    cz = np.concatenate([[0.0], np.cumsum(changes)])
    cross = cz[idx + frame - 1] - cz[idx]
    zcr = cross / (frame - 1)
    times = (idx + frame / 2.0) / sr
    return db.astype(np.float32), zcr.astype(np.float32), times.astype(np.float32)
