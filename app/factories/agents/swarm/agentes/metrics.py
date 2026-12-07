"""Métricas do funil do swarm (`swarm_metrics/1`, PRD §6) — 0 requisição.

Lê as fases já gravadas em `runs/<run>/` (episode_map, moment_finder, critic, fit,
compliance_check, creator, rules_reviewer) e as unidades/capítulos do episódio. Nada aqui
chama LLM ou renderiza: serve para comparar versões do funil e travar números no golden.

Cobertura temporal = união dos intervalos dos candidatos ÷ duração do episódio (mesma conta de
EVIDENCIAS §E3). Diversidade D = 0,4·H_cap + 0,2·pessoas + 0,2·tipos_gancho + 0,2·faixas_dur
(PRD §6.3); `exec` lê `swarm_phase/2` quando existir e marca "desconhecido" nos runs antigos.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path

from core.atomicio import read_json
from core.schemas import SCHEMA_SWARM_METRICS

PHASES = ("episode_map", "moment_finder", "critic", "fit", "compliance_check", "creator", "rules_reviewer")
HOOK_TYPES = ("numero", "confissao", "conflito", "pergunta", "humor", "reviravolta")


def _phase(run: Path, pid: str) -> dict | None:
    p = Path(run) / f"{pid}.json"
    return read_json(p)["data"] if p.exists() else None


def _phase_doc(run: Path, pid: str) -> dict | None:
    p = Path(run) / f"{pid}.json"
    return read_json(p) if p.exists() else None


def load_chapters(c, total_s: float = 0.0) -> list[dict]:
    """Capítulos do YouTube (`transcricao/yt_meta.json`) já normalizados: [{title,start,end}].

    O `end_time` do próprio capítulo manda; sem ele, o começo do seguinte; o último fecha na
    duração do episódio. Sem `yt_meta.json` devolve [] (o T1.3 traz o fallback episode_map).
    """
    p = Path(c.transcricao) / "yt_meta.json"
    if not p.exists():
        return []
    raw = read_json(p).get("chapters") or []
    out = []
    for k, ch in enumerate(raw):
        start = float(ch.get("start_time") or 0.0)
        end = ch.get("end_time")
        if end is None:
            end = float(raw[k + 1]["start_time"]) if k + 1 < len(raw) else total_s
        out.append({"title": str(ch.get("title") or f"capítulo {k + 1}"), "start": start, "end": float(end)})
    return out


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
    mf, crit = ph["moment_finder"], ph["critic"]
    clusters = (mf or {}).get("clusters") or []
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
    votes = Counter(int(c.get("votes") or 0) for c in clusters)
    speech_s = sum(float(u.dur) for u in idx.units)
    only_heuristic = sum(1 for c in clusters if not c.get("votes") and not (c["moment"].get("title") or c["moment"].get("overlay")))
    cverdicts = Counter(x["verdict"] for x in (crit or {}).get("candidates") or [])
    risks = Counter(r["code"] for x in (crit or {}).get("candidates") or [] for r in x.get("risks") or [])
    code_risks = Counter(str(r if isinstance(r, str) else r.get("code")) for x in (crit or {}).get("candidates") or []
                         for r in (x.get("code_risks") if x.get("code_risks") is not None
                                   else [r for r in x.get("risks") or [] if r.get("source") == "codigo"]))
    creator = ph["creator"] or {}

    return {
        "schema": SCHEMA_SWARM_METRICS, "run": run.name, "episode_units_sha1": units_sha1,
        "funnel": {
            "episode_map": {"candidates": len(mp.get("candidates") or []), "stories": len(mp.get("stories") or [])},
            "moment_finder": {"recebidos": mmetrics.get("votos_recebidos"), "validos": mmetrics.get("votos_validos"),
                              "pct_validos": mmetrics.get("pct_validos"), "descartes": mmetrics.get("descartes") or {},
                              "clusters": len(clusters), "votes": {str(k): v for k, v in sorted(votes.items())},
                              "speech_s": round(speech_s, 1), "per_10min": round(len(clusters) / (speech_s / 600.0), 2) if speech_s else 0.0,
                              "only_heuristic": only_heuristic,
                              "pct_only_heuristic": round(only_heuristic / len(clusters), 3) if clusters else 0.0,
                              "pregate": {k: v for k, v in ((mf or {}).get("pregate") or {}).items() if k in ("limpos", "consertados", "anotados")},
                              "durs": sorted(round(d, 1) for d in durs)},
            "critic": {"candidates": len((crit or {}).get("candidates") or []), "verdicts": {k: cverdicts.get(k, 0) for k in ("aprovado", "ajustar", "rejeitado")},
                       "adjust_struct": sum(1 for x in (crit or {}).get("candidates") or [] if x.get("adjust_struct")),
                       "code_risks": dict(code_risks), "risks": dict(risks), "regra_dura": (crit or {}).get("regra_dura")},
            "fit": {"n_entrada": (ph["fit"] or {}).get("n_entrada"), "n_saida": (ph["fit"] or {}).get("n_saida")},
            "compliance_check": {"n_candidatos": (ph["compliance_check"] or {}).get("n_candidatos")},
            "creator": {"n_candidatos": creator.get("n_candidatos"), "n_pacotes_completos": creator.get("n_pacotes_completos"), "n_rascunhos_ok": creator.get("n_rascunhos_ok")},
            "rules_reviewer": {"n": len((ph["rules_reviewer"] or {}).get("reviews") or []), "regra_dura": (ph["rules_reviewer"] or {}).get("regra_dura")},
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
    m, c = f["moment_finder"], f["critic"]
    pct = f"{m['pct_validos']:.1%}" if m.get("pct_validos") is not None else "-"
    L = [f"# Métricas do swarm ({doc['run']})", "",
         f"- candidatos: {m['clusters']} ({m['per_10min']}/10 min de fala) | votos válidos {m['validos']}/{m['recebidos']} ({pct}) | votos por cluster: {m['votes']}",
         f"- só-heurística sem pacote LLM: {m['only_heuristic']} ({m['pct_only_heuristic']:.1%})",
         f"- descartes do finder: {', '.join(f'{k}={v}' for k, v in sorted(m['descartes'].items())) or '-'}",
         f"- pré-portão: limpo {m['pregate'].get('limpos', 0)} / consertado {m['pregate'].get('consertados', 0)} / anotado {m['pregate'].get('anotados', 0)}",
         f"- critic: {c['candidates']} ({c['verdicts']['aprovado']} aprovado, {c['verdicts']['ajustar']} ajustar, {c['verdicts']['rejeitado']} rejeitado) | adjust_struct {c['adjust_struct']} | riscos de código {c['code_risks']}",
         f"- fit: {f['fit']['n_entrada']} -> {f['fit']['n_saida']} | creator: {f['creator']['n_pacotes_completos']} pacotes, {f['creator']['n_rascunhos_ok']} rascunhos",
         "", f"## Cobertura",
         f"- união dos candidatos {cov['union_s']:.0f} s = **{cov['pct_union']:.1%}** do episódio ({cov['total_s']:.0f} s); soma das durações tocadas {cov['sum_durations_s']:.0f} s",
         f"- capítulos com candidato: **{cov['chapters_with_candidate']}/{cov['chapters_total']}**; com ≥25 s de fala: {cov['chapters_useful_with_candidate']}/{cov['chapters_useful']}",
         "", f"## Diversidade D = **{div['D']:.2f}** (H_cap {div['H_cap']:.2f}, pessoas {div['people']}, tipos {div['hook_types_n']}, faixas de duração ok {div['dur_bands_ok']}/3)", ""]
    if doc.get("recall"):
        r = doc["recall"]
        L.append(f"- recall@gold: {r['postaria_achados']}/{r['postaria']} postaria ({r['recall']}); ponderado {r['recall_ponderado']}")
    L += ["## Execução", "| fase | exec | req rede | cache hits | parede |", "|---|---|---|---|---|"]
    for pid, e in doc["exec"].items():
        L.append(f"| {pid} | {e['exec']} | {e['net_requests']} | {e['cache_hits']} | {e['wall_s_real']} s |")
    return "\n".join(L) + "\n"
