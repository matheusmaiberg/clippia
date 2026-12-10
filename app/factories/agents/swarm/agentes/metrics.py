"""Métricas do funil do swarm (`swarm_metrics/1`) — 0 requisição. Lê as fases gravadas em `runs/<run>/` (episode_map, pool, nota) e as unidades/capítulos do episódio.
Cobertura = união dos intervalos dos momentos ÷ duração do episódio. Diversidade D = 0,4·H_cap + 0,2·pessoas + 0,2·tipos_gancho + 0,2·faixas_dur; `exec` lê `swarm_phase/2` e marca "desconhecido" nos runs antigos.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path

from core.atomicio import read_json
from core.schemas import SCHEMA_SWARM_METRICS

PHASES = ("episode_map", "pool", "nota")
HOOK_TYPES = ("numero", "confissao", "conflito", "pergunta", "humor", "reviravolta")


def _phase(run: Path, pid: str) -> dict | None:
    p = Path(run) / f"{pid}.json"
    return read_json(p)["data"] if p.exists() else None


def _phase_doc(run: Path, pid: str) -> dict | None:
    p = Path(run) / f"{pid}.json"
    return read_json(p) if p.exists() else None


def load_chapters(c, total_s: float = 0.0, episode: str = "") -> list[dict]:
    """Capítulos normalizados (`core.chapters`: YouTube/yt_meta -> episode_map -> janelas fixas)."""
    from core.chapters import load
    return load(c, episode)


def _merge(iv: list[tuple[float, float]]) -> list[list[float]]:
    out: list[list[float]] = []
    for a, b in sorted(iv):
        if out and a <= out[-1][1] + 1e-9:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def _entropy(counts: list[int]) -> float:
    n = sum(counts)
    if n <= 0 or len(counts) <= 1:
        return 0.0
    h = -sum((c / n) * math.log(c / n) for c in counts if c)
    return h / math.log(len(counts))


def _hook_type(m: dict) -> str:
    """Classificador determinístico e grosseiro do tipo de gancho (§6.3). 'outro' não conta."""
    t = str(m.get("hook") or "").lower()
    if re.search(r"\d", t):
        return "numero"
    if "?" in t:
        return "pergunta"
    if re.search(r"\b(?:i|my|me|myself)\b", t):
        return "confissao"
    if re.search(r"\b(?:fight|beef|hate|scared|nobody|kill|beat|war|enemy|challenge)\b", t):
        return "conflito"
    if re.search(r"\b(?:funny|laugh|joke|haha|shit|damn|crazy)\b", t):
        return "humor"
    if re.search(r"\b(?:but|actually|however|turn|surprise|never|only)\b", t):
        return "reviravolta"
    return "outro"


def _people_named(mp: dict, texts: list[str]) -> int:
    """Pessoas do mapa cujo nome (ou sobrenome) aparece em algum gancho/overlay."""
    blob = " ".join(texts).lower()
    n = 0
    for p in mp.get("people") or []:
        name = str(p.get("name") or "").strip()
        if not name:
            continue
        toks = [t for t in re.split(r"[^\w]+", name.lower()) if len(t) >= 4]
        if name.lower() in blob or any(re.search(r"\b" + re.escape(t) + r"\b", blob) for t in toks):
            n += 1
    return n


def _exec(ph: dict | None, run_name: str) -> dict:
    """Semântica de execução da fase (swarm_phase/2); run antigo = 'desconhecido', cache deduzido dos calls."""
    if not ph:
        return {"exec": "ausente", "net_requests": 0, "cache_hits": 0, "wall_s_real": 0.0, "wall_s_origin": 0.0}
    ex = ph.get("exec") or {}
    calls = ph.get("calls") or []
    cache_hits = ex.get("cache_hits")
    if cache_hits is None:
        cache_hits = sum(1 for c in calls if c.get("cache"))
    net = ex.get("net_requests")
    if net is None:
        net = ph.get("requests", 0)
    return {"exec": ex.get("exec") or "desconhecido", "net_requests": net, "cache_hits": cache_hits,
            "wall_s_real": ex.get("wall_s_real", ph.get("wall_s", 0.0)),
            "wall_s_origin": ex.get("wall_s_origin", 0.0), "origin": ex.get("origin", run_name)}


def compute(run_dir: Path, idx, chapters: list[dict], gold: dict | None = None) -> dict:
    """-> swarm_metrics/1. `idx` = UnitIndex; `chapters` = [{title,start,end}]; `gold` = gold/1 opcional."""
    run = Path(run_dir)
    ph = {pid: _phase(run, pid) for pid in PHASES}
    docs = {pid: _phase_doc(run, pid) for pid in PHASES}
    mf, nt = ph["pool"], ph["nota"]
    clusters = (mf or {}).get("candidates") or []
    intervals = [(float(c["moment"]["start"]), float(c["moment"]["end"])) for c in clusters]
    merged = _merge(intervals)
    total_s = max([float(idx.units[-1].end) if len(idx) else 0.0] + [float(ch["end"]) for ch in chapters])
    union_s = sum(b - a for a, b in merged)
    mp = (ph["episode_map"] or {})
    units_sha1 = next((d.get("units_sha1") for d in docs.values() if d and d.get("units_sha1")), None)

    # capítulos: quantos candidatos começam em cada um e quanta fala o capítulo tem
    chs = [{"title": ch["title"], "start": float(ch["start"]), "end": float(ch["end"]), "candidates": 0, "speech_s": 0.0} for ch in chapters]
    for a, _b in intervals:
        for ch in chs:
            if ch["start"] <= a < ch["end"]:
                ch["candidates"] += 1
                break
    for u in idx.units:
        for ch in chs:
            if ch["start"] <= u.start < ch["end"]:
                ch["speech_s"] += u.dur
                break
    useful = [ch for ch in chs if ch["speech_s"] >= 25.0]
    with_c = [ch for ch in chs if ch["candidates"] > 0]
    with_c_useful = [ch for ch in useful if ch["candidates"] > 0]

    # diversidade
    counts = [ch["candidates"] for ch in chs] or [0]
    h_cap = _entropy(counts)
    texts = [(str(c["moment"].get("hook") or "") + " " + " ".join(c["moment"].get("overlay") or [])) for c in clusters]
    people = _people_named(mp, texts)
    types = {_hook_type(c["moment"]) for c in clusters} & set(HOOK_TYPES)
    durs = [float(c.get("dur") or (c["moment"]["end"] - c["moment"]["start"])) for c in clusters]
    bands = [sum(1 for d in durs if lo <= d < hi) for lo, hi in ((25, 35), (35, 50), (50, 60))]
    bands_ok = sum(1 for n in bands if durs and n / len(durs) >= 0.2)
    D = 0.4 * h_cap + 0.2 * min(1.0, people / 5) + 0.2 * min(1.0, len(types) / 4) + 0.2 * (bands_ok / 3)

    recall = None
    if gold:
        wins = gold.get("windows") or []
        pos = [w for w in wins if w.get("label") == "postaria"]
        maybe = [w for w in wins if w.get("label") == "talvez"]

        def hit(w) -> bool:
            a, b = float(w["start"]), float(w["end"])
            need = 0.5 * (b - a)
            return any(min(b, y) - max(a, x) >= need for x, y in intervals)

        achados = sum(1 for w in pos if hit(w))
        achados_m = sum(1 for w in maybe if hit(w))
        recall = {"postaria": len(pos), "postaria_achados": achados, "recall": round(achados / len(pos), 3) if pos else None,
                  "talvez": len(maybe), "talvez_achados": achados_m, "recall_ponderado": round((achados + 0.5 * achados_m) / (len(pos) + 0.5 * len(maybe)), 3) if pos or maybe else None}

    mmetrics = (mf or {}).get("metrics") or {}
    nmetrics = (nt or {}).get("metrics") or {}
    speech_s = sum(float(u.dur) for u in idx.units)
    code_risks = Counter(str(r if isinstance(r, str) else r.get("code")) for x in clusters for r in x.get("code_risks") or [])

    return {
        "schema": SCHEMA_SWARM_METRICS, "run": run.name, "episode_units_sha1": units_sha1,
        "funnel": {
            "episode_map": {"candidates": len(mp.get("candidates") or []), "stories": len(mp.get("stories") or [])},
            "pool": {"gerados": mmetrics.get("gerados"), "listados": mmetrics.get("listados", len(clusters)), "fundidos": mmetrics.get("fundidos"), "removidos": mmetrics.get("removidos"),
                     "por_origem": mmetrics.get("por_origem") or {}, "lacunas": mmetrics.get("lacunas"), "janelas_falhas": mmetrics.get("janelas_falhas"),
                     "capitulos_cobertos": mmetrics.get("capitulos_cobertos"), "capitulos_total": mmetrics.get("capitulos_total"), "code_risks": dict(code_risks),
                     "speech_s": round(speech_s, 1), "per_10min": round(len(clusters) / (speech_s / 600.0), 2) if speech_s else 0.0, "durs": sorted(round(d, 1) for d in durs)},
            "nota": {"listados": nmetrics.get("listados"), "com_nota": nmetrics.get("com_nota"), "sem_nota_ia": nmetrics.get("sem_nota_ia"), "lotes": nmetrics.get("lotes"),
                     "removidos": nmetrics.get("removidos")},
        },
        "coverage": {"total_s": round(total_s, 1), "union_s": round(union_s, 1), "pct_union": round(union_s / total_s, 3) if total_s else 0.0,
                     "sum_durations_s": sum(round(d) for d in durs), "merged": [[round(a, 1), round(b, 1)] for a, b in merged],
                     "chapters_total": len(chs), "chapters_with_candidate": len(with_c), "pct_chapters": round(len(with_c) / len(chs), 3) if chs else 0.0,
                     "chapters_useful": len(useful), "chapters_useful_with_candidate": len(with_c_useful),
                     "pct_chapters_useful": round(len(with_c_useful) / len(useful), 3) if useful else 0.0, "chapters": chs},
        "diversity": {"D": round(D, 3), "H_cap": round(h_cap, 3), "people": people, "hook_types": sorted(types),
                      "hook_types_n": len(types), "dur_bands": {"25-35": bands[0], "35-50": bands[1], "50-60": bands[2]}, "dur_bands_ok": bands_ok},
        "exec": {pid: _exec(docs[pid], run.name) for pid in PHASES},
        "recall": recall,
    }


def report_md(doc: dict) -> str:
    f, cov, div = doc["funnel"], doc["coverage"], doc["diversity"]
    m, n = f["pool"], f["nota"]
    L = [f"# Métricas do swarm ({doc['run']})", "",
         f"- momentos listados: {m['listados']} de {m['gerados']} gerados ({m['fundidos']} fundidos, {m['removidos']} removidos) | {m['per_10min']}/10 min de fala",
         f"- origem: {', '.join(f'{k} {v}' for k, v in sorted(m['por_origem'].items())) or '-'} | lacunas {m['lacunas']} (sem resposta {m['janelas_falhas']}) | riscos de código: {', '.join(f'{k}={v}' for k, v in sorted(m['code_risks'].items())) or '-'}",
         f"- nota: {n['com_nota']} com nota, {n['sem_nota_ia']} sem nota, {n['lotes']} lote(s), {n['removidos']} removidos",
         "", f"## Cobertura",
         f"- união dos momentos {cov['union_s']:.0f} s = **{cov['pct_union']:.1%}** do episódio ({cov['total_s']:.0f} s); soma das durações {cov['sum_durations_s']:.0f} s",
         f"- capítulos com momento: **{cov['chapters_with_candidate']}/{cov['chapters_total']}**; com ≥25 s de fala: {cov['chapters_useful_with_candidate']}/{cov['chapters_useful']}",
         "", f"## Diversidade D = **{div['D']:.2f}** (H_cap {div['H_cap']:.2f}, pessoas {div['people']}, tipos {div['hook_types_n']}, faixas de duração ok {div['dur_bands_ok']}/3)", ""]
    if doc.get("recall"):
        r = doc["recall"]
        L.append(f"- recall@gold: {r['postaria_achados']}/{r['postaria']} postaria ({r['recall']}); ponderado {r['recall_ponderado']}")
    L += ["## Execução", "| fase | exec | req rede | cache hits | parede |", "|---|---|---|---|---|"]
    for pid, e in doc["exec"].items():
        L.append(f"| {pid} | {e['exec']} | {e['net_requests']} | {e['cache_hits']} | {e['wall_s_real']} s |")
    return "\n".join(L) + "\n"
