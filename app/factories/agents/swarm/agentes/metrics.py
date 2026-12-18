"""Métricas do funil do swarm (`swarm_metrics/1`) — 0 requisição. Lê as fases gravadas em `runs/<run>/` (episode_map, pool, nota) e as unidades/capítulos do episódio.
Cobertura = união dos intervalos dos momentos ÷ duração do episódio. Diversidade D = 0,4·H_cap + 0,2·pessoas + 0,2·tipos_gancho + 0,2·faixas_dur; `exec` lê `swarm_phase/2` e marca "desconhecido" nos runs antigos.
Calibração da nota (RF20/RF21): `nota_dist` = distribuição das notas da fase `nota` (faixas de 1, média, desvio, mediana, banda 6–8,5, notas distintas, empates);
`nota_rotulos` = comparação com os rótulos humanos do usuário (`rotulos.jsonl`): MAE, acordo do top-10 e Spearman (nada é criado aqui: o arquivo é do usuário).
G12 também publica `g11` (qualidade do top-10, só aviso) e as contagens de `dur`/`score` independente no `moments.json`.
BANDA: a janela de duração da CAMPANHA (`campaign_cfg.banda_dur`, fonte única) entra no check (d) do G11 e é mostrada no relatório.
"""
from __future__ import annotations

import math
import re
import statistics
from collections import Counter
from pathlib import Path

from core.atomicio import read_json, read_phase
from core.contracts import DUR_ALVO_PADRAO, DUR_MAX, DUR_MIN
from core.schemas import SCHEMA_SWARM_METRICS

from . import topo

PHASES = ("episode_map", "pool", "nota")
HOOK_TYPES = ("numero", "confissao", "conflito", "pergunta", "humor", "reviravolta")
DUR_BANDS_GLOBAIS = ((25.0, 35.0), (35.0, 50.0), (50.0, 60.0))


def _campanha_do_run(run: Path):
    """Campanha dona do run, nos layouts novo e legado; None quando não dá para inferir.

    Novo: `<campanha>/<interno>/runs/<id>`. Legado: `<campanha>/runs/<id>`.
    """
    from core.paths import Campaign
    from core.settings import load as load_settings

    try:
        run = Path(run).resolve()
        if run.parent.name != "runs":
            return None
        container = run.parent.parent
        interno = load_settings().paths.interno
        raiz = container.parent if container.name == interno else container
        return Campaign(root=raiz) if raiz.is_dir() else None
    except (OSError, ValueError, TypeError, IndexError):
        return None


def banda_duracao(run: Path, c=None) -> tuple[float, float, float]:
    """BANDA DE DURAÇÃO da campanha do run (min, max, alvo).

    A campanha vem do próprio `Campaign` quando ele é informado; sem ele, o run é resolvido nos
    layouts novo (`<campanha>/<interno>/runs/<id>`) e legado (`<campanha>/runs/<id>`). A banda é
    sempre resolvida por `campaign_cfg.banda_dur` (fonte única, RF23). Run sem campanha legível =
    contrato global (25-60 s, alvo 60). Config inválida = erro da fonte única (`SystemExit`).
    """
    from core import campaign_cfg

    campanha = c if c is not None else _campanha_do_run(run)
    if campanha is None:
        return (DUR_MIN, DUR_MAX, DUR_ALVO_PADRAO)
    return campaign_cfg.banda_dur(campanha)


def _phase(run: Path, pid: str) -> dict | None:
    d = read_phase(run, pid)
    return d["data"] if d else None


def _phase_doc(run: Path, pid: str) -> dict | None:
    return read_phase(run, pid)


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


def _nota_de(c: dict) -> float | None:
    """Nota da IA de um candidato (`nota`); None quando a fase não conseguiu nota."""
    v = (c or {}).get("nota")
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    f = float(v)
    return f if 0.0 <= f <= 10.0 else None


def _histograma(notas: list[float]) -> dict:
    """Histograma 0–10 em faixas de 1 (`0-1`…`9-10`); o 10 cai em `9-10`."""
    h = {f"{lo}-{lo + 1}": 0 for lo in range(10)}
    for v in notas:
        lo = min(int(v), 9)
        h[f"{lo}-{lo + 1}"] += 1
    return h


def _dist_nota(candidates: list[dict]) -> dict:
    """Distribuição das notas da fase `nota` (RF20): faixas de 1, média, desvio, mediana,
    % na banda 6–8,5, nº de notas distintas e nº de empates. Desvio populacional (é a run inteira)."""
    cands = [c for c in (candidates or []) if isinstance(c, dict)]
    notas = [n for n in (_nota_de(c) for c in cands) if n is not None]
    distintas = len(set(notas))
    banda = sum(1 for v in notas if 6.0 <= v <= 8.5)
    return {
        "n": len(cands),
        "com_nota": len(notas),
        "sem_nota": len(cands) - len(notas),
        "histograma": _histograma(notas),
        "media": round(statistics.fmean(notas), 3) if notas else None,
        "desvio": round(statistics.pstdev(notas), 3) if len(notas) > 1 else (0.0 if notas else None),
        "mediana": round(statistics.median(notas), 3) if notas else None,
        "pct_banda_6_8_5": round(100.0 * banda / len(notas), 1) if notas else None,
        "distintas": distintas,
        "empates": len(notas) - distintas,
    }


def _ranks(xs: list[float]) -> list[float]:
    """Ranks (1 = menor) com MÉDIA nos empates."""
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    ranks = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        r = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = r
        i = j + 1
    return ranks


def _spearman(a: list[float], b: list[float]) -> float | None:
    """Correlação de Spearman (Pearson sobre os ranks com média). Menos de 3 pares ou
    série sem variação = None (não é erro)."""
    if len(a) < 3 or len(a) != len(b):
        return None
    try:
        rho = statistics.correlation(_ranks(a), _ranks(b))
    except statistics.StatisticsError:
        return None
    return round(float(rho), 3)


def _norm_rotulos(rotulos) -> list[dict]:
    """Normaliza os rótulos humanos: lista de `{id, nota}` (ou mapa id→nota). Só o que é válido."""
    out: list[dict] = []
    if not rotulos:
        return out
    itens = rotulos.items() if isinstance(rotulos, dict) else rotulos
    for r in itens:
        if isinstance(r, tuple):
            rid, v = r
        elif isinstance(r, dict):
            rid, v = r.get("id"), r.get("nota")
        else:
            continue
        if not isinstance(rid, str) or not rid.strip():
            continue
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            continue
        f = float(v)
        if not 0.0 <= f <= 10.0:
            continue
        out.append({"id": rid.strip(), "nota": f})
    return out


def _calib_nota(candidates: list[dict], rotulos, momentos: list[dict] | None = None) -> dict:
    """Calibração da nota contra os rótulos humanos (RF21): MAE, acordo do top-10 e Spearman.
    Rótulo de id que não existe no run (ou sem nota da IA) é ignorado; sem rótulos, tudo é None."""
    cands = [c for c in (candidates or []) if isinstance(c, dict)]
    por_id = {str(c.get("id")): c for c in cands if c.get("id")}
    rows = _norm_rotulos(rotulos)
    pares: list[tuple[str, float, float]] = []
    for r in rows:
        c = por_id.get(r["id"])
        if c is None:
            continue
        ia = _nota_de(c)
        if ia is None:
            continue
        pares.append((r["id"], ia, r["nota"]))
    # top-10 da IA: a MESMA ordem que o G11 avaliou (rank; sem rank, nota → retenção → id).
    top_ia = [str(m.get("id") or "") for m in topo._ordem_nota(momentos or [])[:topo.TOP_N]]
    # top-10 humano: maior rótulo entre os ids rotulados
    top_hum = [rid for rid, _ia, _h in sorted(pares, key=lambda p: (-p[2], p[0]))[:10]]
    comum = [i for i in top_ia if i in set(top_hum)]
    den = min(len(top_ia), len(top_hum))
    mae = round(sum(abs(ia - h) for _i, ia, h in pares) / len(pares), 3) if pares else None
    return {
        "n_rotulos": len(rows),
        "n_comparados": len(pares),
        "ignorado": len(rows) - len(pares),
        "mae": mae,
        "top10_ia": top_ia,
        "top10_rotulo": top_hum,
        "top10_comum": comum,
        "top10_acordo": round(len(comum) / den, 3) if den else None,
        "spearman": _spearman([ia for _i, ia, _h in pares], [h for _i, _ia, h in pares]),
    }


def _score_independente(m: dict) -> bool:
    """`score` presente e independente da nota (score do código, não `nota / 10`)."""
    if not isinstance(m, dict) or m.get("score") is None:
        return False
    try:
        score = float(m["score"])
    except (TypeError, ValueError):
        return False
    flags = m.get("flags") or {}
    ret = flags.get("retencao")
    if ret is not None:
        try:
            if abs(score - float(ret)) <= 1e-6:
                return True
        except (TypeError, ValueError):
            pass
    nota = flags.get("nota")
    if nota is not None:
        try:
            if abs(score - float(nota) / 10.0) <= 1e-6:
                return False
        except (TypeError, ValueError):
            pass
    return True


def _faixas_duracao(lo: float, hi: float, configurada: bool) -> list[tuple[float, float]]:
    """Faixas de duração da diversidade.

    Sem banda configurada, as três faixas globais são preservadas exatamente (RF26). Com banda
    configurada, a faixa `[lo, hi]` da campanha é dividida em três faixas iguais.
    """
    if not configurada:
        return list(DUR_BANDS_GLOBAIS)
    largura = (float(hi) - float(lo)) / 3.0
    return [(float(lo), float(lo) + largura),
            (float(lo) + largura, float(lo) + 2.0 * largura),
            (float(lo) + 2.0 * largura, float(hi))]


def _num_faixa(valor: float) -> str:
    """Número de uma faixa sem zeros à direita (25 → '25'; 29,333 → '29.333')."""
    return f"{float(valor):.3f}".rstrip("0").rstrip(".")


def compute(run_dir: Path, idx, chapters: list[dict], gold: dict | None = None, rotulos=None,
            health: dict | None = None, c=None) -> dict:
    """-> swarm_metrics/1. `idx` = UnitIndex; `chapters` = [{title,start,end}]; `gold` = gold/1 opcional;
    `rotulos` = rótulos humanos da nota (`[{id, nota}]`); `health` = saúde completa da transcrição;
    `c` = campanha (fonte da banda de duração e das faixas configuradas)."""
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

    from core import campaign_cfg
    campanha = c if c is not None else _campanha_do_run(run)
    lo, hi, alvo = banda_duracao(run, c=campanha)          # a banda da CAMPANHA (fonte única)
    banda_configurada = bool(campanha is not None and campaign_cfg.banda_configurada(campanha))
    momentos_doc = read_json(run / "moments.json") if (run / "moments.json").is_file() else {}
    momentos = momentos_doc.get("moments") or []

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
    faixas = _faixas_duracao(lo, hi, banda_configurada)
    if banda_configurada:
        # A banda da campanha é inclusiva no fim, como no check (d) do G11.
        bands = [sum(1 for d in durs if f_lo <= d < f_hi) for f_lo, f_hi in faixas[:2]]
        bands.append(sum(1 for d in durs if faixas[2][0] <= d <= faixas[2][1]))
    else:
        bands = [sum(1 for d in durs if f_lo <= d < f_hi) for f_lo, f_hi in faixas]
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
    nota_cands = (nt or {}).get("candidates") or []
    g11 = topo.avaliar(momentos, idx, health, banda=(lo, hi))
    speech_s = sum(float(u.dur) for u in idx.units)
    code_risks = Counter(str(r if isinstance(r, str) else r.get("code")) for x in clusters for r in x.get("code_risks") or [])

    return {
        "schema": SCHEMA_SWARM_METRICS, "run": run.name, "episode_units_sha1": units_sha1,
        "funnel": {
            "episode_map": {"candidates": len(mp.get("candidates") or []), "stories": len(mp.get("stories") or [])},
            "pool": {"gerados": mmetrics.get("gerados"), "listados": mmetrics.get("listados", len(clusters)), "fundidos": mmetrics.get("fundidos"), "removidos": mmetrics.get("removidos"),
                     "por_origem": mmetrics.get("por_origem") or {}, "lacunas": mmetrics.get("lacunas"), "janelas_falhas": mmetrics.get("janelas_falhas"),
                     "capitulos_cobertos": mmetrics.get("capitulos_cobertos"), "capitulos_total": mmetrics.get("capitulos_total"), "code_risks": dict(code_risks),
                     "speech_s": round(speech_s, 1), "per_10min": round(len(clusters) / (speech_s / 600.0), 2) if speech_s else 0.0, "durs": sorted(round(d, 1) for d in durs),
                     "sinais": mmetrics.get("sinais") or {}},
            "nota": {"listados": nmetrics.get("listados"), "com_nota": nmetrics.get("com_nota"), "sem_nota_ia": nmetrics.get("sem_nota_ia"), "lotes": nmetrics.get("lotes"),
                     "removidos": nmetrics.get("removidos")},
        },
        "coverage": {"total_s": round(total_s, 1), "union_s": round(union_s, 1), "pct_union": round(union_s / total_s, 3) if total_s else 0.0,
                     "sum_durations_s": sum(round(d) for d in durs), "merged": [[round(a, 1), round(b, 1)] for a, b in merged],
                     "chapters_total": len(chs), "chapters_with_candidate": len(with_c), "pct_chapters": round(len(with_c) / len(chs), 3) if chs else 0.0,
                     "chapters_useful": len(useful), "chapters_useful_with_candidate": len(with_c_useful),
                     "pct_chapters_useful": round(len(with_c_useful) / len(useful), 3) if useful else 0.0, "chapters": chs},
        "diversity": {"D": round(D, 3), "H_cap": round(h_cap, 3), "people": people, "hook_types": sorted(types),
                      "hook_types_n": len(types),
                      "dur_bands": {f"{_num_faixa(f_lo)}-{_num_faixa(f_hi)}": n
                                    for (f_lo, f_hi), n in zip(faixas, bands)},
                      "dur_bands_ok": bands_ok},
        "exec": {pid: _exec(docs[pid], run.name) for pid in PHASES},
        "recall": recall,
        "nota_dist": _dist_nota(nota_cands),
        "nota_rotulos": _calib_nota(nota_cands, rotulos, momentos),
        "g11": g11,
        "banda": {"min": lo, "max": hi, "alvo": alvo},
        "momentos_total": len(momentos),
        "momentos_com_dur": sum(1 for m in momentos if isinstance(m, dict) and m.get("dur") is not None),
        "momentos_com_score_independente": sum(1 for m in momentos if _score_independente(m)),
    }


def _num(v, fmt="{:.2f}", vazio="—") -> str:
    """Número para o relatório (None = '—')."""
    return vazio if v is None else fmt.format(v)


def _nota_md(doc: dict) -> list[str]:
    """Seção '## Nota' do relatório: distribuição (RF20) e calibração (RF21)."""
    d = doc.get("nota_dist") or {}
    r = doc.get("nota_rotulos") or {}
    L = ["## Nota"]
    if not d.get("com_nota"):
        L.append("- nenhum momento com nota (a fase `nota` não devolveu nota)")
        return L
    L.append(f"- {d['com_nota']} com nota ({d['sem_nota']} sem nota): média {_num(d.get('media'))}, desvio {_num(d.get('desvio'))}, "
             f"mediana {_num(d.get('mediana'), '{:.1f}')} | banda 6–8,5: {_num(d.get('pct_banda_6_8_5'), '{:.1f}')}%")
    L.append("- histograma: " + " | ".join(f"{k}: {v}" for k, v in (d.get("histograma") or {}).items()))
    L.append(f"- {d.get('distintas', 0)} notas distintas | {d.get('empates', 0)} empates")
    if not r.get("n_rotulos"):
        L.append("- calibração: sem rótulos")
        return L
    acordo = r.get("top10_acordo")
    L.append(f"- calibração ({r['n_rotulos']} rótulo(s), {r['n_comparados']} comparado(s)): MAE {_num(r.get('mae'))} | "
             f"top-10: {len(r.get('top10_comum') or [])} id(s) em comum ({_num(acordo * 100 if acordo is not None else None, '{:.1f}')}%) | "
             f"Spearman {_num(r.get('spearman'))}")
    if r.get("ignorado"):
        L.append(f"- {r['ignorado']} rótulo(s) ignorado(s): id fora do run ou sem nota da IA")
    return L


def _check_txt(valor, avaliados: int) -> str:
    """Contagem de um check: `n/a` quando o check não foi medido (F11.6 / A1)."""
    if valor is None:
        return "n/a"
    return f"{valor}/{avaliados}"


def _g11_md(doc: dict) -> list[str]:
    """Seção do gate G11 e das contagens de sanidade do `moments.json`."""
    g = doc.get("g11") or {}
    total = int(doc.get("momentos_total") or 0)
    L = ["## Qualidade do top-10 (G11)"]
    b = doc.get("banda") or {}
    if b:
        lo = float(b.get("min") or DUR_MIN)
        hi = float(b.get("max") or DUR_MAX)
        alvo = float(b.get("alvo") or lo)
        L.append(f"- banda de duração: {lo:g}–{hi:g} s (alvo {alvo:g} s)")
    if not g.get("avaliados"):
        L.append("- não avaliado: o run não tem momentos suficientes para o top-10")
    else:
        passou = int(g.get("passaram") or 0)
        avaliados = int(g.get("avaliados") or 0)
        top_n = int(g.get("top_n") or topo.TOP_N)
        veredito = "PASSA" if g.get("passa") else "AVISO"
        L.append(f"- {veredito}: {passou}/{top_n} passaram nos 4 checks de sanidade"
                 + (f" (avaliados: {avaliados} — havia menos de {top_n} momentos para avaliar)" if avaliados != top_n else ""))
        checks = g.get("por_check") or {}
        L.append("- checks que passaram: " + " | ".join(f"{k}: {_check_txt(v, avaliados)}" for k, v in checks.items()))
        if not g.get("fala_perdida_medido", True):
            motivo = str(g.get("fala_perdida_motivo") or "").strip() or "saúde da transcrição indisponível"
            L.append(f"- AVISO: fala perdida não medida ({motivo}); o check `fala_perdida` fica n/a "
                     f"e não conta como aprovado")
        falhas = g.get("falhas") or []
        if falhas:
            L.append("- falhas: " + "; ".join(f"{f.get('id') or '—'} ({', '.join(f.get('checks') or [])})" for f in falhas))
    L.append(f"- sanidade do `moments.json`: {doc.get('momentos_com_dur', 0)}/{total} com `dur`; "
             f"{doc.get('momentos_com_score_independente', 0)}/{total} com `score` independente da nota")
    return L


def report_md(doc: dict) -> str:
    f, cov, div = doc["funnel"], doc["coverage"], doc["diversity"]
    m, n = f["pool"], f["nota"]
    L = [f"# Métricas do swarm ({doc['run']})", "",
         f"- momentos listados: {m['listados']} de {m['gerados']} gerados ({m['fundidos']} fundidos, {m['removidos']} removidos) | {m['per_10min']}/10 min de fala",
         f"- origem: {', '.join(f'{k} {v}' for k, v in sorted(m['por_origem'].items())) or '-'} | lacunas {m['lacunas']} (sem resposta {m['janelas_falhas']}) | riscos de código: {', '.join(f'{k}={v}' for k, v in sorted(m['code_risks'].items())) or '-'}",
         f"- nota: {n['com_nota']} com nota, {n['sem_nota_ia']} sem nota, {n['lotes']} lote(s), {n['removidos']} removidos"]
    s = m.get("sinais") or {}
    if s.get("ativado") or s.get("config_ativado"):
        if s.get("ativado"):
            top_n = int(s.get("top_n") or 10)
            L.append(f"- sinais (telemetria): ativado | units_com_reacao {s.get('units_com_reacao') or 0} | top{top_n} com reação {s.get('n_reacao_topN') or 0} | excitação média top{top_n} {_num(s.get('excitacao_media_topN'))} | heurísticos com reação {s.get('candidatos_heuristicos_com_reacao') or 0}/{s.get('candidatos_heuristicos_total') or 0} | influenciou candidatos {bool(s.get('sinal_influenciou_candidatos'))}")
        else:
            L.append(f"- sinais (telemetria): desativado ({s.get('motivo') or 'desativado'})")
    L += ["", f"## Cobertura",
         f"- união dos momentos {cov['union_s']:.0f} s = **{cov['pct_union']:.1%}** do episódio ({cov['total_s']:.0f} s); soma das durações {cov['sum_durations_s']:.0f} s",
         f"- capítulos com momento: **{cov['chapters_with_candidate']}/{cov['chapters_total']}**; com ≥25 s de fala: {cov['chapters_useful_with_candidate']}/{cov['chapters_useful']}",
         "", f"## Diversidade D = **{div['D']:.2f}** (H_cap {div['H_cap']:.2f}, pessoas {div['people']}, tipos {div['hook_types_n']}, faixas de duração ok {div['dur_bands_ok']}/3)", ""]
    L += _g11_md(doc)
    L.append("")
    L += _nota_md(doc)
    L.append("")
    if doc.get("recall"):
        r = doc["recall"]
        L.append(f"- recall@gold: {r['postaria_achados']}/{r['postaria']} postaria ({r['recall']}); ponderado {r['recall_ponderado']}")
    L += ["## Execução", "| fase | exec | req rede | cache hits | parede |", "|---|---|---|---|---|"]
    for pid, e in doc["exec"].items():
        L.append(f"| {pid} | {e['exec']} | {e['net_requests']} | {e['cache_hits']} | {e['wall_s_real']} s |")
    return "\n".join(L) + "\n"
