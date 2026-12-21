"""Saúde da transcrição: fala por minuto, lacunas (silêncio × fala perdida) e repetições.

Código puro, 0 requisição. Lê a transcrição (`segments[].words`), os capítulos (`core.chapters`) e,
quando existe, o wav do episódio para medir a energia das lacunas com o mesmo motor de
`moments/signals.py` (`core.audio.frame_features`).

Gate (PRD §5, T1.1):
  ERRO  — `fala_perdida` ≥ 5 % da duração OU ≥ 1 capítulo (≥ 20 s) com < 40 % de fala;
  AVISO — acima de 2 % (ou lacunas não classificadas sem wav).
O erro bloqueia `swarm run`; `--ignore-transcript-health` registra a decisão no `run.json`.

Cache: `.clippia/transcript_health/<episodio>.json`, invalidado por sha1 da transcrição, do wav, das
unidades e dos capítulos (nunca por tempo).
"""
from __future__ import annotations

import math
import re
import wave
from pathlib import Path
from typing import Any, Iterable

from .atomicio import read_json, write_json
from .hashing import sha1_file, sha1_json

SCHEMA = "transcript_health/1"
VERSION = "4"

GAP_MIN_S = 6.0            # lacuna relevante entre palavras
SILENCE_DB = 8.0           # RMS ≥ 8 dB abaixo da fala = silêncio
REP_MAX_RATIO = 0.45       # razão de tokens únicos abaixo disso = repetição/alucinação
REP_MIN_TOKENS = 8         # ≥ 8 tokens: não pune repetição curta legítima ("got it got it")
ERRO_RATIO = 0.05
AVISO_RATIO = 0.02
CHAPTER_MIN_S = 20.0       # capítulo curto demais não pune o gate
CHAPTER_MIN_SPEECH = 0.40
JANELA_GRANDE_S = 14.0     # janelas listadas no gate (as 4 grandes do Benavidez)

_WORD_RE = re.compile(r"[a-z0-9']+")


def _r(x: float, n: int = 1) -> float:
    return round(float(x), n)


def word_spans(doc: dict) -> list[list[float]]:
    """Intervalos de fala cobertos por palavras, ordenados e sem sobreposição."""
    ws = []
    for seg in doc.get("segments") or []:
        for w in seg.get("words") or []:
            try:
                s, e = float(w["s"]), float(w["e"])
            except (KeyError, TypeError, ValueError):
                continue
            if e > s:
                ws.append([s, e])
    ws.sort()
    out: list[list[float]] = []
    for s, e in ws:
        if out and s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


def duration_of(doc: dict, spans: list[list[float]] | None = None) -> float:
    try:
        d = float(doc.get("duration") or 0.0)
    except (TypeError, ValueError):
        d = 0.0
    if d > 0:
        return d
    sp = spans if spans is not None else word_spans(doc)
    return sp[-1][1] if sp else 0.0


def gaps(spans: list[list[float]], total_s: float, min_s: float = GAP_MIN_S) -> list[dict]:
    """Lacunas entre palavras (inclui o começo e o fim do episódio)."""
    out: list[dict] = []
    prev = 0.0
    for s, e in spans:
        if s - prev >= min_s:
            out.append({"start": _r(prev), "end": _r(s), "dur": _r(s - prev), "rms_db": None, "tipo": "indefinido"})
        prev = max(prev, e)
    if total_s - prev >= min_s:
        out.append({"start": _r(prev), "end": _r(total_s), "dur": _r(total_s - prev), "rms_db": None, "tipo": "indefinido"})
    return out


def _item(it: Any) -> tuple[str, float, float, str]:
    if isinstance(it, dict):
        return (str(it.get("uid") or it.get("id") or ""), float(it.get("start") or 0.0),
                float(it.get("end") or 0.0), str(it.get("text") or ""))
    return (str(getattr(it, "uid", "")), float(getattr(it, "start", 0.0)),
            float(getattr(it, "end", 0.0)), str(getattr(it, "text", "")))


def repetitions(items: Iterable[Any], min_tokens: int = REP_MIN_TOKENS,
                max_ratio: float = REP_MAX_RATIO) -> list[dict]:
    """Unidades com razão de tokens únicos < limite (alucinação/loop do Whisper)."""
    out = []
    for it in items:
        uid, start, end, text = _item(it)
        toks = _WORD_RE.findall(text.lower())
        if len(toks) < min_tokens:
            continue
        ratio = len(set(toks)) / len(toks)
        if ratio < max_ratio:
            out.append({"id": uid, "start": _r(start), "end": _r(end), "ratio": round(ratio, 3),
                        "text": text[:160]})
    return out


def _overlap(spans: list[list[float]], a: float, b: float) -> float:
    return sum(max(0.0, min(e, b) - max(s, a)) for s, e in spans)


def _db_of(times, db, a: float, b: float) -> float | None:
    """RMS em dBFS da janela [a,b) (média de energia, não média de dB)."""
    import numpy as np
    m = (times >= a) & (times < b)
    if not m.any():
        return None
    return round(float(10.0 * np.log10(float(np.mean(10.0 ** (db[m] / 10.0))) + 1e-12)), 2)


def _wav_db(wav: Path) -> tuple[Any, Any, float]:
    """-> (db, times, duração) do wav 16 kHz mono. Formato inesperado é erro claro (nada é recodificado)."""
    from .audio import SR, frame_features
    import numpy as np
    with wave.open(str(wav)) as w:
        if w.getframerate() != SR or w.getnchannels() != 1:
            raise ValueError(f"{wav.name}: esperado wav {SR} Hz mono")
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    db, _zcr, times = frame_features(x, SR, 25.0, 10.0)
    return db, times, len(x) / SR


def _classify_gap(g: dict, times, db, speech_db: float, min_run_s: float = 1.0) -> list[dict]:
    """Divide uma lacuna em trechos de fala-perdida/silêncio pela energia (frames de 25 ms).

    Uma lacuna pode conter fala não transcrita E silêncio (ex.: 15 s de fala + 25 s de silêncio sem
    nenhuma palavra no meio); classificar a lacuna inteira por média esconderia um dos dois. Pausas
    curtas (< 1 s) dentro da fala são fechadas, e ilhas curtas de ruído dentro do silêncio somem
    (tosse não vira "fala perdida"); as bordas herdam o vizinho."""
    import numpy as np
    m = (times >= g["start"]) & (times < g["end"])
    if not m.any():
        return [g]
    tg = times[m]
    labels = np.asarray(db[m] >= (speech_db - SILENCE_DB), dtype=bool)
    hop_s = float(tg[1] - tg[0]) if len(tg) > 1 else 0.01
    min_frames = max(int(round(min_run_s / hop_s)), 1)

    def runs() -> list[list[int]]:
        out, i = [], 0
        while i < len(labels):
            j = i
            while j + 1 < len(labels) and bool(labels[j + 1]) == bool(labels[i]):
                j += 1
            out.append([i, j])
            i = j + 1
        return out

    def preencher(de: bool, para: bool) -> bool:
        """Fecha UM trecho curto interior de rótulo `de` com o rótulo `para`; True se mudou algo."""
        rs = runs()
        for k, (i0, i1) in enumerate(rs):
            if bool(labels[i0]) == de and (i1 - i0 + 1) < min_frames and 0 < k < len(rs) - 1:
                labels[i0:i1 + 1] = para
                return True
        return False

    while preencher(False, True):      # pausas curtas na fala
        pass
    while preencher(True, False):      # ruído curto no silêncio
        pass
    rs = runs()
    if len(rs) > 1 and (rs[0][1] - rs[0][0] + 1) < min_frames:      # borda inicial curta
        labels[rs[0][0]:rs[0][1] + 1] = labels[rs[1][0]]
    rs = runs()
    if len(rs) > 1 and (rs[-1][1] - rs[-1][0] + 1) < min_frames:    # borda final curta
        labels[rs[-1][0]:rs[-1][1] + 1] = labels[rs[-2][0]]
    rs = runs()

    bounds = [g["start"]] + [round(float(tg[rs[k][1]] + tg[rs[k + 1][0]]) / 2.0, 3)
                             for k in range(len(rs) - 1)] + [g["end"]]
    out: list[dict] = []
    for k, (i0, _i1) in enumerate(rs):
        tipo = "fala_perdida" if labels[i0] else "silencio"
        sub = {"start": _r(bounds[k]), "end": _r(bounds[k + 1]), "dur": _r(bounds[k + 1] - bounds[k]),
               "rms_db": _db_of(times, db, bounds[k], bounds[k + 1]), "tipo": tipo}
        if out and out[-1]["tipo"] == tipo:      # funde vizinhos do mesmo tipo
            out[-1]["end"], out[-1]["dur"] = sub["end"], _r(out[-1]["dur"] + sub["dur"])
        else:
            out.append(sub)
    return out


def compute(doc: dict, wav: Path | None = None, chapters: list[dict] | None = None,
            units: Iterable[Any] | None = None) -> dict:
    """Documento `transcript_health/1` a partir da transcrição (e do wav, se existir)."""
    spans = word_spans(doc)
    total = duration_of(doc, spans)
    gl = gaps(spans, total)
    speech_s = sum(e - s for s, e in spans)
    reps = repetitions(units if units is not None else (doc.get("segments") or []))

    # Energia: referência = fala transcrita; cada lacuna é comparada a ela.
    speech_db = None
    if wav is not None and Path(wav).exists() and spans:
        db, times, wav_dur = _wav_db(Path(wav))
        if not total:
            total = wav_dur
        import numpy as np
        mask = np.zeros(len(times), dtype=bool)
        for s, e in spans:
            mask |= (times >= s) & (times < e)
        if mask.any():
            speech_db = round(float(10.0 * np.log10(float(np.mean(10.0 ** (db[mask] / 10.0))) + 1e-12)), 2)
        if speech_db is not None:
            classificadas: list[dict] = []
            for g in gl:
                classificadas.extend(_classify_gap(g, times, db, speech_db))
            gl = classificadas

    por_minuto = []
    for m in range(int(math.ceil(total / 60.0))):
        a, b = m * 60.0, min((m + 1) * 60.0, total)
        por_minuto.append({
            "minuto": m,
            "fala_s": _r(_overlap(spans, a, b)),
            "lacunas_s": _r(sum(max(0.0, min(g["end"], b) - max(g["start"], a))
                                for g in gl if g["end"] > a and g["start"] < b)),
            "reps": sum(1 for r in reps if a <= r["start"] < b),
        })

    caps = []
    for ch in chapters or []:
        d = max(0.0, float(ch["end"]) - float(ch["start"]))
        caps.append({"title": ch.get("title") or "", "start": _r(ch["start"]), "end": _r(ch["end"]),
                     "dur": _r(d), "speech_s": _r(_overlap(spans, ch["start"], ch["end"])),
                     "speech_ratio": round(_overlap(spans, ch["start"], ch["end"]) / d, 3) if d else 0.0})

    fp_s = sum(g["dur"] for g in gl if g["tipo"] == "fala_perdida")
    indef_s = sum(g["dur"] for g in gl if g["tipo"] == "indefinido")
    fp_ratio = (fp_s / total) if total else 0.0
    motivos: list[str] = []
    cap_ruins = [c for c in caps if c["dur"] >= CHAPTER_MIN_S and c["speech_ratio"] < CHAPTER_MIN_SPEECH]
    if fp_ratio >= ERRO_RATIO:
        motivos.append(f"fala_perdida {fp_s:.1f} s ({fp_ratio:.1%} da duração) — limite {ERRO_RATIO:.0%}")
    for c in cap_ruins:
        motivos.append(f"capítulo {c['title']!r} com {c['speech_ratio']:.0%} de fala ({c['dur']:.0f} s)")
    if fp_ratio >= ERRO_RATIO or cap_ruins:
        status = "erro"
    elif fp_ratio >= AVISO_RATIO or (indef_s / total if total else 0.0) >= AVISO_RATIO:
        status = "aviso"
        if indef_s:
            motivos.append(f"{indef_s:.1f} s de lacunas não classificadas (sem wav legível)")
    else:
        status = "ok"

    janelas = [{"start": g["start"], "end": g["end"], "dur": g["dur"]} for g in gl
               if g["tipo"] == "fala_perdida" and g["dur"] >= JANELA_GRANDE_S]
    return {"schema": SCHEMA, "version": VERSION, "duration": _r(total),
            # PRD §6: "fala transcrita" = 1 - lacuna fala_perdida / duração (o que o gate mede);
            # `palavras_ratio` é a cobertura literal de palavras (inclui pausas curtas < 6 s).
            "speech_s": _r(total - fp_s), "speech_ratio": round(1.0 - fp_ratio, 3) if total else 0.0,
            "palavras_s": _r(speech_s), "palavras_ratio": round(speech_s / total, 3) if total else 0.0,
            "fala_perdida_s": _r(fp_s), "fala_perdida_ratio": round(fp_ratio, 3),
            "speech_db": speech_db, "gaps": gl, "repeticoes": reps, "capitulos": caps,
            "por_minuto": por_minuto, "status": status,
            "gate": {"status": status, "motivos": motivos, "janelas": janelas}}


def _units_fp(units: Iterable[Any] | None) -> list:
    if not units:
        return []
    out = []
    for it in units:
        uid, start, end, text = _item(it)
        out.append([uid, round(start, 3), round(end, 3), text])
    return out


def cache_path(c, episode: str = "") -> Path:
    return Path(c.interno) / "transcript_health" / f"{c.episode_id(episode)}.json"


def load(c, episode: str = "", units: Iterable[Any] | None = None, force: bool = False) -> dict | None:
    """Saúde do episódio (cacheada). `None` quando ainda não existe transcrição."""
    from . import chapters as chapters_mod
    from .stage import registered

    from .units_index import platform_transcript_path

    tr = platform_transcript_path(c, episode)   # plataforma primeiro; Whisper é reserva
    if not tr.exists():
        return None
    doc = read_json(tr)
    if units is None and registered("units"):
        try:
            from .units_index import units_for
            _ures, idx = units_for(c, episode)
            units = idx.units
        except (SystemExit, FileNotFoundError, RuntimeError):
            units = None
    wav = c.audio(episode)
    caps = chapters_mod.load(c, episode)
    key = sha1_json({"version": VERSION, "transcript": sha1_file(tr),
                     "wav": sha1_file(wav) if wav.exists() else "",
                     "units": _units_fp(units),
                     "chapters": [[ch["title"], ch["start"], ch["end"]] for ch in caps]})
    out = cache_path(c, episode)
    if out.exists() and not force:
        try:
            old = read_json(out)
            if (old.get("source") or {}).get("key") == key:
                return old
        except ValueError:
            pass
    result = compute(doc, wav if wav.exists() else None, caps, units)
    result["source"] = {"episode": c.episode_id(episode), "key": key,
                        "transcript": str(tr.relative_to(c.root)), "wav": str(wav.relative_to(c.root)) if wav.exists() else ""}
    write_json(out, result)
    return result


def resumo(doc: dict | None) -> str:
    """Linha curta para `status`/`doctor`: status + fala + maior lacuna."""
    if not doc:
        return "sem transcrição"
    g = doc.get("gate") or {}
    linha = f"{doc.get('status', '?').upper()} · fala {doc.get('speech_ratio', 0):.0%} · fala_perdida {doc.get('fala_perdida_s', 0):.1f} s"
    if g.get("janelas"):
        linha += " · janelas " + ", ".join(f"{w['start']:.0f}–{w['end']:.0f}" for w in g["janelas"])
    if doc.get("repeticoes"):
        linha += f" · {len(doc['repeticoes'])} repetição(ões)"
    return linha
