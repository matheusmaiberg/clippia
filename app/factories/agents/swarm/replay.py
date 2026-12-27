"""Replay OFFLINE do funil do swarm: respostas cruas do LLM congeladas em `app/tests/golden/swarm_benavidez/` + unidades, mapa do episódio e palavras do MESMO episódio.
O cliente de replay serve SÓ fixture: chamada sem fixture levanta `ReplayMiss` (a rede nunca é tocada). Roda o CÓDIGO de verdade (`episode_map` nos 2 estágios, `pool`, `nota`); as fixtures de LLM são as do mapa, das JANELAS de fichas, das LACUNAS e dos lotes da nota
(`match` casa a janela/o capítulo no texto do prompt, porque as chamadas rodam em paralelo). Sem fixture do mapa (`episode_map__*.json`), o pool usa o `episode_map.json` congelado.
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

from .agentes import episode_map, nota, pool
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
                fx = _pick(q, want, kw.get("user") or "")  # lote/capítulo pedido decide a fixture: as chamadas rodam em paralelo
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


_BATCH_ID = re.compile(r"^## (\S+)\s*$", re.M)   # RF7: cabeçalho cego é só "## {id}"


def _batch_ids(user: str | None) -> set[str]:
    """ids dos candidatos citados no prompt do lote (linha `## k001`)."""
    return set(_BATCH_ID.findall(user or ""))


def _fixture_ids(fx: dict) -> set[str]:
    out: set[str] = set()
    for k in ("reviews", "decisions"):
        for x in (fx.get("data") or {}).get(k) or []:
            if isinstance(x, dict) and x.get("id"):
                out.add(str(x["id"]))
    return out


def _pick(q: list[dict], want: set[str], user: str = "") -> dict:
    """Serve a fixture cujo `match` aparece no prompt (capítulo da lacuna) ou cujo lote casa com as ids pedidas;
    sem nenhum dos dois, mantém a ordem do arquivo."""
    for i, fx in enumerate(q):
        if fx.get("match") and fx["match"] in user:
            return q.pop(i)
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
    """Executa o `pool` (código + lacunas servidas por fixture) e a `nota` (lotes servidos por fixture) congelados e devolve o resumo."""
    from . import runner
    fx = load(fixture_dir)
    with tempfile.TemporaryDirectory(prefix="swarm-replay-") as td:
        c = _campaign(Path(td), fx)
        catalog = _catalog(fx)
        routing = router.load_routing()
        client = ReplayClient(fx["llm"], catalog)
        idx = UnitIndex.from_doc(fx["units"])
        graph = runner.load_graph()
        mp = fx["episode_map"]
        em_calls = {}
        if any(k[0] == "episode_map" for k in fx["llm"]):
            ctx0 = Ctx(c, idx, "replay", EPISODE, client, catalog, routing, {**_params(graph, "episode_map", c), "check_speakers": False})
            mp = episode_map.run(ctx0)
            em_calls = {"mapa": sum(1 for x in client.calls if x["prompt"] == "episode_map"), "chamadas_fichas": sum(1 for x in client.calls if x["prompt"] == "fichas"),
                        "janelas_falhas": mp["metrics"]["janelas_falhas"], "fichas_total": len(mp.get("stories") or [])}
        ctx = Ctx(c, idx, "replay", EPISODE, client, catalog, routing, _params(graph, "pool", c), inputs={"episode_map": mp})
        fin = pool.run(ctx)
        ctx2 = Ctx(c, idx, "replay", EPISODE, client, catalog, routing, _params(graph, "nota", c),
                   inputs={"episode_map": mp, "pool": fin})
        nt = nota.run(ctx2)
    m = fin["metrics"]
    return {"schema": SCHEMA, "units": len(idx.units), "requests": 0, "chamadas_fixture": len(client.calls),
            "episode_map": em_calls,
            "pool": {k: m[k] for k in ("gerados", "listados", "fundidos", "removidos", "por_origem", "capitulos_total", "capitulos_cobertos", "lacunas", "janelas_falhas")},
            "ids": [x["id"] for x in fin["candidates"]], "lacunas": [g["ch_id"] for g in fin["lacunas"]],
            "lacunas_sem_ia": fin["lacunas_sem_ia"],
            "nota": {"chamadas": sum(1 for x in client.calls if x["prompt"] == "nota"), "com_nota": nt["metrics"]["com_nota"], "sem_nota_ia": nt["metrics"]["sem_nota_ia"],
                     "ordem": [(x["id"], x["nota"]) for x in nt["candidates"]]}}


def report_md(doc: dict) -> str:
    """Resumo legível do funil congelado (o que o `clippia swarm replay` imprime e grava)."""
    p = doc["pool"]
    L = ["# Replay offline do swarm (Benavidez)", "",
         f"- unidades: {doc['units']} | requisições de rede: {doc['requests']} (fixtures congeladas; {doc['chamadas_fixture']} servidas de fixture)", "",
         f"- **episode_map: {doc['episode_map'].get('mapa', 0)} chamada de mapa + {doc['episode_map'].get('chamadas_fichas', 0)} de fichas** ({doc['episode_map'].get('fichas_total', 0)} fichas, {doc['episode_map'].get('janelas_falhas', 0)} janelas sem resposta)",
         f"- **momentos listados: {p['listados']}** de {p['gerados']} gerados ({p['fundidos']} fundidos em variantes, {p['removidos']} removidos)",
         f"- por origem: {', '.join(f'{k} {n}' for k, n in sorted(p['por_origem'].items())) or '-'}",
         f"- capítulos cobertos: {p['capitulos_cobertos']}/{p['capitulos_total']} | lacunas: {p['lacunas']} ({', '.join(doc['lacunas']) or '-'}) | sem resposta: {p['janelas_falhas']}",
         f"- **nota: {doc['nota']['chamadas']} chamadas** | com nota {doc['nota']['com_nota']} | sem nota {doc['nota']['sem_nota_ia']} | topo: "
         + ", ".join(f"{i} {n}" for i, n in doc["nota"]["ordem"][:5])]
    return "\n".join(L) + "\n"
