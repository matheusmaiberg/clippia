"""Scorecard do clipe (`clip-score`): mede o clipe PRONTO com as mesmas réguas que `ref-analyze` usa nas referências e compara com `docs/planejamento/03_estilo/metas.json`.

Fala (palavras/min, pausas, 1ª palavra) vem das palavras alinhadas mapeadas pela Timeline (o que o espectador ouve, sem transcrever de novo).
Volume (LUFS integrado e true peak) vem do MP4 final. Ritmo visual vem do PLANO de render (troca de câmera, de foto/vídeo/cartão, texto de tela),
nunca da detecção de cena do ffmpeg (que conta o movimento da luta como 'mudança'). Funções puras no topo; I/O só em `measure_audio` e `compute`.
Meta derivada de referência de outro gênero nunca passa de `aviso` (ver metas.json).
"""
from __future__ import annotations

import re
import statistics as st
import subprocess
from pathlib import Path

from . import people
from .timeline import Timeline, word_in_segment

PAUSE_S = 0.35
SETUP_OPENERS = re.compile(r"^(?:so|and|then|well|like|i was|we kind of|yeah|um|uh)\b", re.I)
EXTREME = {"never", "always", "every", "worst", "best", "hardest", "biggest", "greatest", "nobody", "everybody", "only", "first", "last", "most", "ever", "insane", "crazy"}
CONFLICT = {"not", "no", "never", "nobody", "nothing", "without", "refused", "fought", "fight", "lost", "won", "beat", "knocked", "cussed", "yelled", "told", "said"}
def guest_names(policy=None) -> tuple[str, ...]:
    """Nomes do convidado/apresentadores da campanha atual (sem hardcode global)."""
    if policy is not None and getattr(policy, "falantes", ()):
        out = []
        for f in policy.falantes:
            name = str(f).lower().strip()
            if name:
                out.append(name)
                parts = name.split()
                if len(parts) > 1:
                    out.extend(parts)
        return tuple(dict.fromkeys(out))
    return ()
QUOTE = re.compile(r"\b(?:she|he|they|i)\s+(?:was like|said|told me)\b", re.I)


def played_words(words: list[dict], tl: Timeline) -> list[dict]:
    """Palavras tocadas, em tempo FINAL: [{w, s, e}] (palavra que começa depois do corte não toca)."""
    out = []
    for (a, b), off in zip(tl.segments, tl.offsets):
        for w in words:
            if word_in_segment(w, a, b):
                s = max(w["s"], a)                    # jitter antes do corte: conta a partir do início do trecho
                out.append({"w": w["w"].strip(), "s": (s - a + off) / tl.speed, "e": (min(w["e"], b) - a + off) / tl.speed})
    return sorted(out, key=lambda x: x["s"])


def wpm(ws: list[dict]) -> int | None:
    span = (ws[-1]["e"] - ws[0]["s"]) if len(ws) > 1 else 0
    return round(len(ws) / span * 60) if span > 0 else None


def pauses(ws: list[dict], thr: float = PAUSE_S) -> list[float]:
    return [round(b["s"] - a["e"], 2) for a, b in zip(ws, ws[1:]) if b["s"] - a["e"] >= thr]


def hook_text(ws: list[dict], until: float = 3.0) -> str:
    return " ".join(w["w"] for w in ws if w["s"] < until)


def hook_features(text: str, overlay: list[str] | None = None, registry: dict | None = None, policy=None) -> list[str]:
    """Traços de gancho nos 3 s iniciais (fala + texto de tela). Determinístico; 'sujeito' = nome de pessoa conhecida na fala ou na tela."""
    toks = people.tok(text)
    feats = []
    if any(ch.isdigit() for ch in text) or any(t in {"one", "two", "three", "four", "five", "ten", "hundred", "thousand", "million"} for t in toks):
        feats.append("numero")
    if EXTREME & set(toks):
        feats.append("extremo")
    if CONFLICT & set(toks) or any(t.endswith("n't") for t in toks):
        feats.append("conflito")
    if QUOTE.search(text) or '"' in text:
        feats.append("citacao")
    if text.strip().endswith("?"):
        feats.append("pergunta")
    reg = registry or {}
    spoken = " ".join(toks)
    if any(people.tok(n) and " ".join(people.tok(n)) in spoken for p in reg.values() for n in p["nomes"]):
        feats.append("sujeito_falado")
    screen = " ".join(people.tok(" ".join(overlay or [])))
    gnames = guest_names(policy)
    if any(g in spoken for g in gnames) and "sujeito_falado" not in feats:
        feats.append("sujeito_falado")
    if overlay and (people.overlay_mentions(overlay, reg) or any(g in screen for g in gnames)):
        feats.append("sujeito_tela")
    return feats


def visual_events(spec: dict, tl: Timeline, extra: list[tuple[float, str]] | None = None) -> list[dict]:
    """Eventos que mudam o que se VÊ, em tempo final: troca de câmera (plano), + `extra` (foto/vídeo/cartão/texto de tela entrando)."""
    ev = [{"t": 0.0, "tipo": "abertura"}]
    for a, b, *_ in spec.get("cameras", []):
        t = tl.to_final(a)
        if t is not None and t > 0.05:
            ev.append({"t": round(t, 2), "tipo": "camera"})
    for t, kind in extra or []:
        if t > 0.05:
            ev.append({"t": round(t, 2), "tipo": kind})
    ev.sort(key=lambda e: e["t"])
    out: list[dict] = []
    for e in ev:                                         # eventos a < 0,4 s um do outro são o mesmo movimento
        if not out or e["t"] - out[-1]["t"] >= 0.4:
            out.append(e)
    return out


def gaps(events: list[dict], dur: float) -> tuple[float, float]:
    ts = [e["t"] for e in events] + [dur]
    g = [b - a for a, b in zip(ts, ts[1:]) if b - a > 0]
    return (round(max(g), 2), round(st.median(g), 2)) if g else (round(dur, 2), round(dur, 2))


def measure_audio(mp4: Path) -> dict:
    """LUFS integrado e true peak (dBTP) do MP4 final (ffmpeg ebur128)."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4), "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    tail = r.stderr.split("Summary:")[-1]
    i = re.search(r"I:\s+(-?[\d.]+) LUFS", tail)
    p = re.search(r"Peak:\s+(-?[\d.]+) dBFS", tail)
    return {"lufs_i": float(i.group(1)) if i else None, "true_peak_db": float(p.group(1)) if p else None}


def grade(m: dict, metas: dict) -> list[dict]:
    """Compara métricas com metas -> [{metrica, valor, meta, status: ok|aviso|erro}]. Meta: min/max ou alvo±tol; sev 'erro'|'aviso'."""
    out = []
    for k, rule in metas.items():
        if k == "hook_features_min":
            v, ok = len(m.get("hook_features", [])), len(m.get("hook_features", [])) >= rule["min"]
            meta = f">= {rule['min']}"
        else:
            v = m.get(k)
            if v is None:
                continue
            if "alvo" in rule:
                ok, meta = abs(v - rule["alvo"]) <= rule.get("tol", 1.0), f"{rule['alvo']} ±{rule.get('tol', 1.0)}"
            else:
                lo, hi = rule.get("min"), rule.get("max")
                ok = (lo is None or v >= lo) and (hi is None or v <= hi)
                meta = f"{lo} .. {hi}" if lo is not None and hi is not None else (f">= {lo}" if lo is not None else f"<= {hi}")
        out.append({"metrica": k, "valor": v, "meta": meta, "status": "ok" if ok else rule.get("sev", "aviso")})
    return out


def to_table(res: dict) -> str:
    rows = "\n".join(f"| {r['metrica']} | {r['valor']} | {r['meta']} | {r['status']} |" for r in res["resultado"])
    return f"| métrica | valor | meta | status |\n|---|---|---|---|\n{rows}"
