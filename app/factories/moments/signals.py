"""Motor de eventos de áudio: gritos e reações por unidade (detecção ACÚSTICA, não a risada escrita no texto).

Lê o wav 16 kHz mono do episódio e mede, por janela de ~25 ms, a energia (RMS em dBFS) e a taxa de
cruzamentos por zero (ZCR, proxy barato de timbre agudo). Compara com a mediana robusta da FALA do
PRÓPRIO episódio — não há limiar absoluto global — então serve tanto para podcast quanto para stream
(onde grito/hype é muito mais frequente e é o sinal que decide o corte).

Por unidade marca:
  pico_db    quanto o pico da unidade se ergue acima da base de fala (dB)
  zcr        ZCR médio da unidade
  grito      pico muito acima da base + timbre acima do normal (voz exaltada/berro), curto
  reacao     reação real: excesso forte no pico OU energia alta sustentada (risada/torcida/celebração)
  excitacao  0..1 = pico normalizado, para o ranking da heurística

Puro e determinístico: numpy sobre o wav; nenhum modelo, rede ou ffmpeg. Cache versionado em
`<campanha>/.cache/audio_signals/<chave>.json` (chave = versão + sha1 do wav + parâmetros + fronteiras
das unidades), então mexer no wav ou nas unidades invalida sozinho.
"""
from __future__ import annotations

import wave
from pathlib import Path
from typing import Any, Iterable

import numpy as np

from core.atomicio import read_json, write_json
from core.hashing import sha1_file, sha1_json

SR = 16000
VERSION = "1"
SCHEMA = "signals/1"

DEFAULTS: dict[str, float] = {
    "frame_ms": 25.0,      # janela de análise
    "hop_ms": 10.0,        # passo entre janelas
    "floor_pct": 5.0,      # percentil do piso de ruído
    "base_pct": 75.0,      # percentil da base de fala
    "gs_db": 9.0,          # piso ABSOLUTO de excesso (dB) para grito
    "rc_db": 5.0,          # piso ABSOLUTO de excesso (dB) para reação
    "gs_pct": 99.0,        # percentil do pico entre as unidades que configura grito (top ~1%)
    "rc_pct": 95.0,        # percentil do pico entre as unidades que configura reação (top ~5%)
    "gz_pct": 80.0,        # percentil mínimo de ZCR para grito (timbre agudo)
    "gz": 1.0,             # ZCR mínimo do grito, em múltiplos da base de fala
    "rc_min_s": 0.25,      # duração mínima de energia alta sustentada (reação)
    "exc_pct": 99.0,       # pico que normaliza a excitação para 1,0
}


def _pct(a: np.ndarray, p: float) -> float:
    return float(np.percentile(a, p)) if a.size else -120.0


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


def baseline(db: np.ndarray, zcr: np.ndarray, floor_pct: float, base_pct: float) -> dict[str, float]:
    """Piso de ruído, base de fala e ZCR típico da fala do episódio.

    A base de fala é o percentil `base_pct` sobre TODAS as janelas (não só as "ativas"): assim funciona
    tanto com silêncio quanto num stream contínuo sem pausa. O ZCR base sai de uma faixa estreita em
    volta da base (±6 dB), que pega fala típica e descarta gritos e silêncio."""
    floor_db = _pct(db, floor_pct)
    base_db = _pct(db, base_pct)
    band = (db >= base_db - 6.0) & (db <= base_db + 6.0)
    base_zcr = float(np.median(zcr[band])) if band.any() else float(np.median(zcr) if zcr.size else 0.0)
    return {"floor_db": round(floor_db, 2), "base_db": round(base_db, 2), "base_zcr": round(base_zcr, 4)}


def unit_stats(db: np.ndarray, zcr: np.ndarray, times: np.ndarray, start: float, end: float,
               base: dict[str, float]) -> dict[str, Any]:
    """Estatística crua de UMA unidade (sem decidir ainda grito/reacao — isso é relativo ao episódio)."""
    m = (times >= start) & (times < end)
    if not m.any():
        return {"rms_db": None, "pico_db": 0.0, "zcr": 0.0, "n_picos": 0, "_d": None}
    d, z = db[m], zcr[m]
    rms_db = round(float(np.sqrt(np.mean(10.0 ** (d / 10.0)))), 2)
    return {"rms_db": rms_db, "pico_db": round(float(np.max(d) - base["base_db"]), 2),
            "zcr": round(float(np.mean(z)), 4), "n_picos": 0, "_d": d}


def analyze(x: np.ndarray, sr: int, units: Iterable[tuple[str, float, float]], params: dict | None = None) -> dict:
    """Núcleo puro: amostras floats (-1..1) + unidades -> documento `signals/1` (sem tocar disco).

    grito/reacao saem de um RANQUE entre as unidades do episódio (top ~1% e ~5% do pico), com piso absoluto
    em dB — assim funciona em stream barulhento (onde 40% das unidades passariam de +9 dB) e em episódio quieto."""
    p = {**DEFAULTS, **(params or {})}
    db, zcr, times = frame_features(np.asarray(x, dtype=np.float32), sr, p["frame_ms"], p["hop_ms"])
    base = baseline(db, zcr, p["floor_pct"], p["base_pct"])
    raw: dict[str, dict] = {}
    for uid, a, b in units:
        raw[uid] = unit_stats(db, zcr, times, a, b, base)

    def _arr(key: str) -> np.ndarray:
        return np.array([v[key] for v in raw.values() if v.get("rms_db") is not None], dtype=np.float64)

    picos = _arr("pico_db")
    zcs = _arr("zcr")
    thr_rc = max(float(p["rc_db"]), _pct(picos, p["rc_pct"]))
    thr_gr = max(float(p["gs_db"]), _pct(picos, p["gs_pct"]))
    thr_z = max(float(base["base_zcr"]) * float(p["gz"]), _pct(zcs, p["gz_pct"]))
    med = _pct(picos, 50.0)
    top = max(_pct(picos, p["exc_pct"]), med + 1.0)
    hop_s = p["hop_ms"] / 1000.0
    out: dict[str, dict] = {}
    for uid, v in raw.items():
        d = v.pop("_d")
        n_picos = int(np.count_nonzero(d - base["base_db"] >= thr_rc)) if d is not None else 0
        v["n_picos"] = n_picos
        dur_alto = n_picos * hop_s
        v["grito"] = bool(v["pico_db"] >= thr_gr and v["zcr"] >= thr_z and n_picos)
        v["reacao"] = bool(v["pico_db"] >= thr_rc or dur_alto >= p["rc_min_s"])
        v["excitacao"] = round(min(max((v["pico_db"] - med) / (top - med), 0.0), 1.0), 4)
        out[uid] = v
    g = sum(1 for v in out.values() if v["grito"])
    r = sum(1 for v in out.values() if v["reacao"])
    return {"schema": SCHEMA, "params": p, "sr": sr, "duracao_s": round(len(x) / sr, 3),
            "baseline": base, "limiares": {"grito_db": round(thr_gr, 2), "reacao_db": round(thr_rc, 2),
                                           "grito_zcr": round(thr_z, 4)},
            "unidades": out, "resumo": {"n_grito": g, "n_reacao": r, "n_unidades": len(out)}}


def analyze_wav(wav: Path, units: Iterable[tuple[str, float, float]], params: dict | None = None) -> dict:
    """Lê um wav 16 kHz mono e analisa. Erro claro se o formato não é o esperado (não recodifica nada)."""
    with wave.open(str(wav)) as w:
        if w.getframerate() != SR or w.getnchannels() != 1:
            raise ValueError(f"{wav.name}: esperado wav {SR} Hz mono")
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    return analyze(x, SR, units, params)


def _units_fp(idx) -> list:
    return [[u.uid, round(u.start, 3), round(u.end, 3)] for u in idx.units]


def wav_for(c, episode: str) -> Path:
    return c.transcricao / "audio" / f"{episode}.wav"


def config(c) -> dict:
    """Bloco `sinais` da campanha (campanha.json) fundido nos defaults. `ativado` é FALSO por padrão:
    só a campanha que opta em usar o motor de áudio muda de comportamento."""
    from core import campaign_cfg

    return {"ativado": False, **DEFAULTS, **(campaign_cfg.load(c).get("sinais") or {})}


def load(c, episode: str, idx, params: dict | None = None, force: bool = False) -> dict | None:
    """Sinais cacheados do episódio, ou None se a campanha não ativou / não há wav. Nunca quebra o `find`."""
    cfg = {**config(c), **(params or {})}
    if not cfg.get("ativado"):
        return None
    wav = wav_for(c, episode)
    if not wav.exists():
        return None
    key = sha1_json({"engine": "signals", "version": VERSION, "wav": sha1_file(wav),
                     "params": {k: cfg[k] for k in DEFAULTS}, "units": _units_fp(idx)})
    out = c.cache_dir / "audio_signals" / f"{key[:16]}.json"
    if out.exists() and not force:
        return read_json(out)
    doc = analyze_wav(wav, [(u.uid, u.start, u.end) for u in idx.units], cfg)
    doc["source"] = {"episode": episode, "wav": str(wav.relative_to(c.root)), "key": key,
                     "wav_sha1": sha1_file(wav)}
    write_json(out, doc)
    return doc


def marks(doc: dict | None) -> dict[str, dict]:
    """{uid: marca}; {} quando não há sinais (o chamador segue só com texto)."""
    return (doc or {}).get("unidades") or {}


def describe(doc: dict | None) -> dict:
    """Metadados curtos para o `registro.jsonl`/params do experimento."""
    if not doc:
        return {"ativado": False}
    r = doc.get("resumo") or {}
    return {"ativado": True, "wav": (doc.get("source") or {}).get("wav", ""),
            "gritos": r.get("n_grito", 0), "reacoes": r.get("n_reacao", 0),
            "unidades": r.get("n_unidades", 0), "base_db": (doc.get("baseline") or {}).get("base_db")}
