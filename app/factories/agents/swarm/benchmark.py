"""Benchmark do swarm contra o gabarito (0 requisição): `swarm-benchmark`.

Fontes: avaliacao/prata.json (itens escolhidos fora do nosso método), avaliacao/rotulos.jsonl (notas 0-2 do usuário no julgamento cego) e os artefatos
dos runs (`*_swarm`: fases + moments; `*_heuristic`/`*_llm`/`*_legacy`: moments.json). Métricas simples e HONESTAS (poucos itens: é alarme, não ciência):
  cobertura_prata        itens da prata (início >= t_min) tocados por algum candidato (mesmo `matches` do eval: IoU >= 0,3 ou cobertura >= 50% do menor)
  por conjunto           clusters do finder | candidatos do critic | aprovados+ajustar | heurístico top-10 | COMBINAÇÃO (swarm aprovados+ajustar ∪ heurístico top-10)
  rotulos                dos candidatos que coincidem com um trecho rotulado: nota média, nº de nota 2 achados / nº de nota 2 existentes
  duração                mediana, % dentro de 25-60 s, nº entre 50 e 60 s, nº fora da janela
  votos válidos          métricas do finder (votos recebidos x válidos), descartes por duração
  tempo e requisições    soma de `wall_s` e `requests` das fases do run
INCONSISTÊNCIA conhecida (reportada, sem escolher lado): trecho rotulado com nota 0 que a prata marca como melhor corte.
"""
from __future__ import annotations

import json
import statistics
from pathlib import Path

from core.atomicio import read_json, write_json, write_text
from core.contracts import DUR_MAX, DUR_MIN
from factories.eval import metrics, silver

PHASES_COUNTED = ("episode_map", "pool", "candidate_pool", "moment_finder", "critic", "fit", "creator", "rules_reviewer", "visual_check")


def load_labels(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _iv(m: dict) -> tuple[float, float]:
    return (m["start"], m["end"])


def hits(sil: list[dict], moments: list[dict]) -> dict:
    per = {s["id"]: next((m.get("id") or m.get("rank") for m in moments if metrics.matches((s["start"], s["end"]), _iv(m))), None) for s in sil}
    return {"acertos": sum(v is not None for v in per.values()), "total": len(sil), "por_item": per}


def durstats(moments: list[dict]) -> dict:
    d = [m.get("dur") or (m["end"] - m["start"]) for m in moments]
    if not d:
        return {"n": 0}
    return {"n": len(d), "mediana_s": round(statistics.median(d), 1), "dentro_25_60": sum(DUR_MIN <= x <= DUR_MAX for x in d), "entre_50_60": sum(50 <= x <= DUR_MAX for x in d),
            "fora_da_janela": sum(not (DUR_MIN <= x <= DUR_MAX) for x in d)}


def label_stats(moments: list[dict], labels: list[dict]) -> dict:
    got = []
    for lb in labels:
        if any(metrics.matches((lb["start"], lb["end"]), _iv(m)) for m in moments):
            got.append(lb)
    best = [lb for lb in labels if lb["nota"] == 2]
    return {"rotulos_cobertos": len(got), "rotulos_total": len(labels), "nota_media_dos_cobertos": round(statistics.mean(x["nota"] for x in got), 2) if got else None,
            "nota2_achados": sum(1 for lb in best if lb in got), "nota2_total": len(best), "nota0_cobertos": sum(1 for x in got if x["nota"] == 0)}


def inconsistencies(sil_all: list[dict], labels: list[dict]) -> list[dict]:
    out = []
    for s in sil_all:
        for lb in labels:
            if metrics.matches((s["start"], s["end"]), (lb["start"], lb["end"])) and lb["nota"] == 0:
                out.append({"prata": {"id": s["id"], "start": s["start"], "end": s["end"], "origem": s.get("origem", "")[:90]},
                            "rotulo": {"start": lb["start"], "end": lb["end"], "nota": lb["nota"]},
                            "leitura": "a prata inclui este trecho como bom corte e o rótulo do usuário deu nota 0 ao mesmo trecho; NENHUM lado foi escolhido: o usuário precisa dizer qual vale (possível causa: o rótulo foi dado a um RECORTE específico no julgamento cego, não ao tema)"})
    return out


def swarm_run_stats(run: Path) -> dict | None:
    ph = {}
    for pid in PHASES_COUNTED:
        p = run / f"{pid}.json"
        if p.exists():
            ph[pid] = read_json(p)
    if "pool" in ph:
        fin = ph["pool"]["data"]
        finder_id = "pool"
    elif "candidate_pool" in ph:
        fin = ph["candidate_pool"]["data"]
        finder_id = "candidate_pool"
    elif "moment_finder" in ph:
        fin = ph["moment_finder"]["data"]
        finder_id = "moment_finder"
    else:
        return None
    crit = ph.get("critic", {}).get("data")
    clusters = [c["moment"] | {"id": c["id"]} for c in fin.get("candidates", [])]
    sel = [c["moment"] | {"id": c["id"]} for c in (crit or {}).get("candidates", []) if c["verdict"] in ("aprovado", "ajustar")]
    allc = [c["moment"] | {"id": c["id"]} for c in (crit or {}).get("candidates", [])]
    fitd = ph.get("fit", {}).get("data")
    fitted = [c["moment"] | {"id": c["id"]} for c in (fitd or {}).get("candidates", [])]
    met = fin.get("metrics") or {}
    return {"run": run.name, "finder_schema": fin.get("schema"), "finder_id": finder_id, "clusters": clusters, "criticados": allc, "aprovados_ajustar": sel, "pos_fit": fitted,
            "metricas_finder": met, "n_votantes_ok": fin.get("n_voters_ok"),
            "modelos": sorted({m for p in ph.values() for m in (p.get("models") or [])}),
            "fases": {k: {"requisicoes": v.get("requests"), "wall_s": v.get("wall_s"), "modelos": v.get("models"), "agent_version": v.get("agent_version")} for k, v in ph.items()},
            "requisicoes_total": sum(v.get("requests") or 0 for v in ph.values()), "wall_s_total": round(sum(v.get("wall_s") or 0 for v in ph.values()), 0),
            "fit": {"entrada": fitd["n_entrada"], "saida": fitd["n_saida"], "ajustados": sum(r["estado"] == "ajustado" for r in fitd["relatorio"]),
                    "falhou": sum(r["estado"] == "falhou" for r in fitd["relatorio"])} if fitd else None,
            "creator": {"pacotes_completos": ph["creator"]["data"].get("n_pacotes_completos"), "rascunhos_ok": ph["creator"]["data"].get("n_rascunhos_ok")} if "creator" in ph else None}


def measure(sets: dict[str, list[dict]], sil: list[dict], labels: list[dict]) -> dict:
    return {k: {"prata": hits(sil, v), "duracao": durstats(v), "rotulos": label_stats(v, labels)} for k, v in sets.items() if v}


def heuristic_top(c, k: int = 10) -> list[dict]:
    runs = sorted(c.runs.glob("*_heuristic"))
    if not runs:
        return []
    return sorted(read_json(runs[-1] / "moments.json")["moments"], key=lambda m: m["rank"])[:k]


def build(c, t_min: float | None = None) -> dict:
    from core.policy import FilePolicy, resolve_t_min
    t_min = resolve_t_min(t_min, FilePolicy().load(c))

    sil_all = silver.load(c.avaliacao / "prata.json", 0.0)
    sil = silver.load(c.avaliacao / "prata.json", t_min)
    labels = load_labels(c.rotulos)
    heur = heuristic_top(c)
    others = {}
    for kind in ("heuristic", "llm", "legacy"):
        for r in sorted(c.runs.glob(f"*_{kind}")):
            mp = r / "moments.json"
            if mp.exists():
                others[r.name] = sorted(read_json(mp)["moments"], key=lambda m: m["rank"])[:10]
    runs = {}
    for r in sorted(c.runs.glob("*_swarm")):
        st = swarm_run_stats(r)
        if st is None:
            continue
        sets = {"clusters_do_finder": st["clusters"], "candidatos_do_critic": st["criticados"], "aprovados_ajustar": st["aprovados_ajustar"],
                "pos_fit": st["pos_fit"] or None, "heuristico_top10": heur, "COMBINACAO_aprovados+heuristico": st["aprovados_ajustar"] + heur}
        runs[r.name] = {**{k: v for k, v in st.items() if k not in ("clusters", "criticados", "aprovados_ajustar", "pos_fit")}, "medidas": measure(sets, sil, labels)}
    return {"schema": "swarm_benchmark/1", "t_min": t_min, "gabarito": {"prata_avaliavel": [s["id"] for s in sil], "prata_fora_da_regiao": [s["id"] for s in sil_all if s not in sil],
                                                                        "rotulos": len(labels), "rotulos_nota2": sum(x["nota"] == 2 for x in labels)},
            "inconsistencias": inconsistencies(sil_all, labels), "runs": runs, "outros_metodos": {k: measure({"top10": v}, sil, labels)["top10"] for k, v in others.items()}}


def router_evidence(c) -> dict:
    """Evidência por modelo (de TODAS as fases de todos os runs do swarm): tentativas, sucessos e requisições; base para calibrar routing.json."""
    ev: dict[str, dict] = {}
    for r in sorted(c.runs.glob("*_swarm")):
        for p in r.glob("*.json"):
            try:
                d = read_json(p)
            except Exception:
                continue
            calls = d.get("calls", []) if isinstance(d, dict) else []
            if isinstance(d, dict) and d.get("schema") == "visual_check/1":          # conferência visual avulsa: a trilha de fallback fica no próprio arquivo
                calls = [{"task": "visual_check", "trail": d.get("trilha", [])}]
            for call in calls:
                for t in call.get("trail", []):
                    e = ev.setdefault(t["model"], {"tentativas": 0, "ok": 0, "requisicoes": 0, "por_tarefa": {}})
                    e["tentativas"] += 1
                    e["ok"] += bool(t.get("ok"))
                    e["requisicoes"] += t.get("requisicoes") or 0
                    tk = e["por_tarefa"].setdefault(call["task"].split("_")[0] if call["task"].startswith("voto") else call["task"], [0, 0])
                    tk[0] += 1
                    tk[1] += bool(t.get("ok"))
    return ev


def _pct(a, b) -> str:
    return f"{a}/{b}"


def markdown(doc: dict, ev: dict) -> str:
    L = ["# Benchmark do swarm (gerado por `swarm-benchmark`; 0 requisição)", "",
         "Gabarito honesto e pequeno: prata = escolhas de fora do nosso método (poucos itens, tempos aproximados), rótulos = notas 0-2 do usuário no julgamento cego. "
         "Serve de alarme, não de ciência. Cobertura = o candidato toca o item (IoU >= 0,3 ou cobre >= 50% do menor).", "",
         f"Prata avaliável (início >= {doc['t_min']:g} s): {', '.join(doc['gabarito']['prata_avaliavel'])}; fora da região de exemplos (não avaliável): {', '.join(doc['gabarito']['prata_fora_da_regiao']) or '-'}. "
         f"Rótulos: {doc['gabarito']['rotulos']} (nota 2: {doc['gabarito']['rotulos_nota2']}).", "", "## INCONSISTÊNCIA no gabarito (reportada, nenhum lado escolhido)"]
    L += [f"- prata `{i['prata']['id']}` ({i['prata']['start']:.0f}-{i['prata']['end']:.0f} s: {i['prata']['origem']}) x rótulo {i['rotulo']['start']:.0f}-{i['rotulo']['end']:.0f} s com nota {i['rotulo']['nota']}. {i['leitura']}."
          for i in doc["inconsistencias"]] or ["- nenhuma"]
    L += ["", "## Runs do swarm", "", "| run | finder | votos válidos | req. total | tempo | fases (req) | modelos |", "|---|---|---|---|---|---|---|"]
    for rn, r in doc["runs"].items():
        m = r["metricas_finder"]
        L.append(f"| {rn} | {r['finder_schema']} | {m.get('votos_validos', '?')}/{m.get('votos_recebidos', '?')} ({round(100 * m.get('pct_validos', 0))}%) | {r['requisicoes_total']} | {r['wall_s_total'] / 60:.0f} min | "
                 + ", ".join(f"{k} {v['requisicoes']}" for k, v in r["fases"].items()) + f" | {len(r['modelos'])} |")
    for rn, r in doc["runs"].items():
        L += ["", f"### {rn}", "", "| conjunto | prata | rótulos cobertos (nota média) | nota 2 achados | nota 0 cobertos | n | dentro 25-60 s | 50-60 s | mediana |", "|---|---|---|---|---|---|---|---|---|"]
        for k, v in r["medidas"].items():
            d, lb, p = v["duracao"], v["rotulos"], v["prata"]
            L.append(f"| {k} | {_pct(p['acertos'], p['total'])} {p['por_item']} | {_pct(lb['rotulos_cobertos'], lb['rotulos_total'])} ({lb['nota_media_dos_cobertos']}) | {_pct(lb['nota2_achados'], lb['nota2_total'])} | {lb['nota0_cobertos']} | "
                     f"{d.get('n', 0)} | {d.get('dentro_25_60', '-')} | {d.get('entre_50_60', '-')} | {d.get('mediana_s', '-')} |")
        if r.get("fit"):
            L.append(f"\nFit: {r['fit']}. Creator: {r.get('creator')}.")
        if r["metricas_finder"].get("descartes"):
            L.append(f"\nDescartes do finder: {r['metricas_finder']['descartes']}.")
    if doc["outros_metodos"]:
        L += ["", "## Outros métodos (top 10 de cada run)", "", "| run | prata | rótulos cobertos (nota média) | nota 2 achados | n | dentro 25-60 s |", "|---|---|---|---|---|---|"]
        for rn, v in doc["outros_metodos"].items():
            d, lb, p = v["duracao"], v["rotulos"], v["prata"]
            L.append(f"| {rn} | {_pct(p['acertos'], p['total'])} | {_pct(lb['rotulos_cobertos'], lb['rotulos_total'])} ({lb['nota_media_dos_cobertos']}) | {_pct(lb['nota2_achados'], lb['nota2_total'])} | {d.get('n', 0)} | {d.get('dentro_25_60', '-')} |")
    L += ["", "## Evidência para o roteador (routing.json)", "", "| modelo | tentativas | ok | requisições | por tarefa (ok/tentativas) |", "|---|---|---|---|---|"]
    for m, e in sorted(ev.items(), key=lambda x: -x[1]["tentativas"]):
        L.append(f"| `{m}` | {e['tentativas']} | {e['ok']} | {e['requisicoes']} | " + ", ".join(f"{t} {b}/{a}" for t, (a, b) in e["por_tarefa"].items()) + " |")
    L += ["", "Leitura: a amostra é de poucas chamadas por modelo e por tarefa (1 run = 3 votantes + crítico + árbitro). Não há base estatística para reordenar o roteador; a ordem só muda quando o MESMO modelo falha repetidamente na MESMA tarefa em runs diferentes."]
    return "\n".join(L) + "\n"


def run(c, t_min: float | None, out_md: Path, out_run: Path | None) -> dict:
    doc = build(c, t_min)
    ev = router_evidence(c)
    doc["roteador"] = ev
    write_text(out_md, markdown(doc, ev))
    if out_run is not None:
        write_json(out_run / "benchmark.json", doc, indent=1)
    return doc
