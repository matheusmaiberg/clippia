"""Replay OFFLINE do funil do swarm (Fase 0.2 do PRD candidatos v3).

Respostas cruas do LLM congeladas em `app/tests/golden/swarm_benavidez/` + unidades, mapa do
episódio e palavras do MESMO episódio. O cliente de replay serve SÓ fixture: qualquer chamada
sem fixture levanta `ReplayMiss` — a rede nunca é tocada, o orçamento nem é lido.

O que roda é o CÓDIGO de verdade (`moment_finder.prepare/ingest/pregate/cluster` e a parte de
código do `critic`), então mudança de comportamento aparece no funil. Serve para medir sem
gastar requisição e é a base do `test_replay_funnel_golden`.

Números travados (03/12/2026, EVIDENCIAS §E4): 3+3+9 = 15 votos válidos (ultra 3, lightning 3,
super-vl 9).
"""
from __future__ import annotations

import json
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock

from core import settings
from core.contracts import UnitIndex
from core.llm_client import LLMResult
from core.paths import Campaign

from factories.agents.models import router

from .agentes import critic, candidate_pool, moment_finder
from .agentes.common import Ctx

GOLDEN_DIR = Path(__file__).resolve().parents[3] / "tests" / "golden" / "swarm_benavidez"
SCHEMA = "swarm_replay/1"
EPISODE = "benavidez"


class ReplayMiss(Exception):
    """Falta fixture para uma chamada: replay NUNCA cai na rede."""


@dataclass
class _Budget:
    """Orçamento inerte (o replay não gasta requisição)."""
    session: int = 0
    daily_limit: int = 0

    def used_today(self) -> int:
        return 0


@dataclass
class ReplayClient:
    """Cliente com a mesma interface usada pelos agentes (`complete_chain`), servindo só fixture."""
    fixtures: dict[tuple[str, str], list[dict]]
    catalog: dict[str, dict]
    only_free: bool = True
    provider: str = "replay"
    budget: _Budget = field(default_factory=_Budget)
    calls: list = field(default_factory=list)
    _lock: Lock = field(default_factory=Lock)

    def complete_chain(self, models: list[str], **kw) -> tuple[LLMResult, list[dict]]:
        base = str(kw.get("prompt_id", "")).rsplit("_v", 1)[0]
        want = _batch_ids(kw.get("user"))
        with self._lock:
            for m in models:
                q = self.fixtures.get((base, m))
                if not q:
                    continue
                fx = _pick(q, want)                       # lote pedido decide a fixture: os lotes do crítico rodam em paralelo
                res = LLMResult(fx["text"], fx.get("data"), m, "replay", fx.get("usage") or {}, True, 0, 1, 0.0)
                self.calls.append({"prompt": base, "model": m})
                return res, [{"model": m, "ok": True, "cache": True, "requisicoes": 0, "fallback": False}]
        raise ReplayMiss(f"sem fixture para {base!r} nos modelos {models}; o replay nunca vai à rede")

    def complete(self, **kw) -> LLMResult:                       # compat: agente que chamar `complete` direto
        return self.complete_chain([kw["model"]], **kw)[0]


def _first_id(doc: dict) -> str:
    for k in ("reviews", "decisions"):
        for x in doc.get("data", {}).get(k) or []:
            if isinstance(x, dict) and x.get("id"):
                return str(x["id"])
    return ""


_BATCH_ID = re.compile(r"^## (\S+) \|", re.M)


def _batch_ids(user: str | None) -> set[str]:
    """ids dos candidatos citados no prompt do lote (linha `## k001 | ...`)."""
    return set(_BATCH_ID.findall(user or ""))


def _fixture_ids(fx: dict) -> set[str]:
    out: set[str] = set()
    for k in ("reviews", "decisions"):
        for x in (fx.get("data") or {}).get(k) or []:
            if isinstance(x, dict) and x.get("id"):
                out.add(str(x["id"]))
    return out


def _pick(q: list[dict], want: set[str]) -> dict:
    """Serve a fixture cujo lote casa com as ids pedidas (os lotes do crítico rodam em paralelo);
    sem ids no prompt, mantém a ordem do arquivo."""
    if want:
        for i, fx in enumerate(q):
            if _fixture_ids(fx) & want:
                return q.pop(i)
    return q.pop(0)


def load(fixture_dir: Path = GOLDEN_DIR) -> dict:
    """Lê a fixture inteira e ordena as respostas de cada (prompt, modelo) pela 1ª id (ordem dos lotes)."""
    d = Path(fixture_dir)
    read = lambda name: json.loads((d / name).read_text(encoding="utf-8"))   # noqa: E731
    llm: dict[tuple[str, str], list[dict]] = {}
    for p in sorted((d / "llm").glob("*.json")) if (d / "llm").is_dir() else []:
        fx = json.loads(p.read_text(encoding="utf-8"))
        base = str(fx["prompt_id"]).rsplit("_v", 1)[0]
        llm.setdefault((base, fx["model"]), []).append(fx)
    for q in llm.values():
        q.sort(key=_first_id)
    return {"units": read("units.json"), "episode_map": read("episode_map.json"), "words": read("words.json"),
            "yt_meta": read("yt_meta.json"), "llm": llm}


def _campaign(root: Path, fx: dict) -> Campaign:
    """Campanha temporária só com o que os agentes leem: yt_meta (capítulos/heatmap) e as palavras."""
    s = settings.load()
    (root / s.paths.pastas["documentos"]).mkdir(parents=True, exist_ok=True)
    tr = root / s.paths.pastas["transcricao"]
    tr.mkdir(parents=True, exist_ok=True)
    (tr / "yt_meta.json").write_text(json.dumps(fx["yt_meta"], ensure_ascii=False), encoding="utf-8")
    (tr / f"{EPISODE}.json").write_text(json.dumps({"segments": [{"words": fx["words"]}]}, ensure_ascii=False), encoding="utf-8")
    return Campaign(root=root)


def _catalog(fx: dict) -> dict[str, dict]:
    """Catálogo mínimo com os modelos das fixtures (gratuitos por construção: preço 0 e saída só texto)."""
    ids = sorted({m for (_, m) in fx["llm"]})
    return {m: {"id": m, "name": m, "context_length": 128000, "input_modalities": ["text"], "output_modalities": ["text"],
                "supported_parameters": ["temperature", "max_tokens"], "max_completion_tokens": 8192,
                "pricing": {"prompt": 0, "completion": 0}} for m in ids}


def _params(graph: dict, phase_id: str, c: Campaign) -> dict:
    from . import runner
    phase = next(p for p in graph["phases"] if p["id"] == phase_id)
    return runner._params(graph, phase, c, t_min=0.0)


def run(fixture_dir: Path = GOLDEN_DIR) -> dict:
    """Executa o funil congelado (candidate_pool + critic, ou moment_finder legado) e devolve o resumo por fase."""
    from . import runner
    fx = load(fixture_dir)
    with tempfile.TemporaryDirectory(prefix="swarm-replay-") as td:
        c = _campaign(Path(td), fx)
        catalog = _catalog(fx)
        routing = router.load_routing()
        client = ReplayClient(fx["llm"], catalog)
        idx = UnitIndex.from_doc(fx["units"])
        graph = runner.load_graph()
        phase_ids = [p["id"] for p in graph["phases"]]
        finder_id = "moment_finder" if "moment_finder" in phase_ids else ("candidate_pool" if "candidate_pool" in phase_ids else None)
        if finder_id is None:
            raise SystemExit("replay: grafo sem candidate_pool nem moment_finder")
        ctx = Ctx(c, idx, "replay", EPISODE, client, catalog, routing, _params(graph, finder_id, c),
                  inputs={"episode_map": fx["episode_map"]})
        if finder_id == "candidate_pool":
            fin = candidate_pool.run(ctx)
            # clusters com votes/voters por membro -> plana para o formato do replay
            clusters = fin.get("candidates") or []
            voters_flat = []
            for cl in clusters:
                for v in cl.get("voters") or []:
                    voters_flat.append({"voter": cl["id"], "model": v, "recebidos": 1, "validos": 1, "descartes": {}})
            fin_for_report = {"voters": voters_flat,
                              "metrics": {"votos_validos": len(clusters), "votos_por_modelo": {}},
                              "clusters": clusters}
            ctx2 = Ctx(c, idx, "replay", EPISODE, client, catalog, routing, _params(graph, "critic", c),
                       inputs={"episode_map": fx["episode_map"], "candidate_pool": fin_for_report})
        else:
            fin = moment_finder.run(ctx)
            ctx2 = Ctx(c, idx, "replay", EPISODE, client, catalog, routing, _params(graph, "critic", c),
                       inputs={"episode_map": fx["episode_map"], "moment_finder": fin})
        crit = critic.run(ctx2)
    if finder_id == "candidate_pool":
        fin = fin_for_report
    por_modelo = {v["model"]: v["validos"] for v in fin["voters"] if v.get("model")}
    verdicts = {k: sum(1 for x in crit["candidates"] if x["verdict"] == k) for k in ("aprovado", "ajustar", "rejeitado")}
    return {"schema": SCHEMA, "units": len(idx.units), "requests": 0,
            "voters": [{"voter": v["voter"], "model": v.get("model"), "recebidos": v.get("recebidos"), "validos": v["validos"],
                        "descartes": v.get("descartes") or {}} for v in fin["voters"]],
            "votos_validos": fin["metrics"]["votos_validos"], "votos_por_modelo": por_modelo,
            "clusters": len(fin["clusters"]), "clusters_ids": [x["id"] for x in fin["clusters"]],
            "pregate": fin["pregate"]["stats"], "critic": {"candidates": len(crit["candidates"]), **verdicts}}


def report_md(doc: dict) -> str:
    """Resumo legível do funil congelado (o que o `clippia swarm replay` imprime e grava)."""
    L = ["# Replay offline do swarm (Benavidez)", "",
         f"- unidades: {doc['units']} | requisições de rede: {doc['requests']} (fixtures congeladas)", "",
         "| votante | modelo | recebidos | válidos | descartes |", "|---|---|---|---|---|"]
    for v in doc["voters"]:
        desc = ", ".join(f"{k}={n}" for k, n in (v["descartes"] or {}).items()) or "-"
        L.append(f"| {v['voter'] + 1} | {v['model'] or '-'} | {v.get('recebidos', '-')} | {v['validos']} | {desc} |")
    L += ["", f"- **votos válidos: {doc['votos_validos']}** ({', '.join(f'{k.split(chr(47))[-1]} {n}' for k, n in doc['votos_por_modelo'].items())})",
          f"- clusters no finder: {doc['clusters']} | critic: {doc['critic']['candidates']} candidatos "
          f"({doc['critic']['aprovado']} aprovado, {doc['critic']['ajustar']} ajustar, {doc['critic']['rejeitado']} rejeitado)"]
    return "\n".join(L) + "\n"
