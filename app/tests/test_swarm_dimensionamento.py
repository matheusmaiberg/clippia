"""Dimensionamento central do swarm (PRD swarm-simplificacao rev. 6): defaults/validação, efeito no nº de chamadas e no texto dos prompts, `--set`, `--estimar`, run.json. ZERO rede."""
from __future__ import annotations

import math
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.atomicio import read_json  # noqa: E402
from core.contracts import UnitIndex  # noqa: E402
from factories.agents.models import router  # noqa: E402
from factories.agents.swarm import dimensionamento as dm, replay, runner  # noqa: E402
from factories.agents.swarm.agentes import episode_map as em, nota, pool  # noqa: E402
from factories.agents.swarm.agentes.common import Ctx  # noqa: E402


class _Rec(replay.ReplayClient):
    """Replay que anota TODA chamada (system, user, params), inclusive as sem fixture."""
    vistos: list = None

    def complete_chain(self, models, **kw):
        self.vistos.append({"prompt": str(kw.get("prompt_id", "")).rsplit("_v", 1)[0], "system": kw.get("system", ""), "user": kw.get("user", ""), "params": kw.get("params")})
        return super().complete_chain(models, **kw)


class _Conta:
    """Cliente da nota: conta lotes e falha todos (a nota segue com `nota: null`; só interessa nº de chamadas e texto)."""
    only_free, budget = True, None

    def __init__(self):
        self.users = []

    def complete_chain(self, models, **kw):
        self.users.append(kw["user"])
        raise RuntimeError("sem rede no teste")


def _ctx(fase="episode_map", set_=None, cliente=None, **inputs):
    fx = replay.load()
    td = tempfile.TemporaryDirectory(prefix="dim-test-")
    c = replay._campaign(Path(td.name), fx)
    idx = UnitIndex.from_doc(fx["units"])
    catalog = replay._catalog(fx)
    cl = cliente or _Rec(fx["llm"], catalog)
    if isinstance(cl, _Rec):
        cl.vistos = []
    graph = runner.load_graph()
    p = {**runner._params(graph, next(x for x in graph["phases"] if x["id"] == fase), c, 0.0, set_), "check_speakers": False}
    ctx = Ctx(c, idx, "replay", replay.EPISODE, cl, catalog, router.load_routing(), p, inputs=inputs)
    return ctx, cl, td, fx, graph


class Validacao(unittest.TestCase):
    def test_defaults_do_swarm_json_batem_com_o_modulo(self):
        g = runner.load_graph()
        self.assertEqual(dm.resolve(g["params"]["dimensionamento"]), dm.resolve())
        p = runner._params(g, g["phases"][0], None, None)
        self.assertEqual(p["dimensionamento"], dm.resolve())
        self.assertEqual(dm.resolve(p["dimensionamento"]), p["dimensionamento"])           # idempotente

    def test_set_vence_swarm_json(self):
        g = runner.load_graph()
        p = runner._params(g, g["phases"][0], None, None, dm.parse_set(["lote_nota=5", "max_tokens.episode_fichas=1800"]))
        self.assertEqual((p["dimensionamento"]["lote_nota"], p["dimensionamento"]["max_tokens"]), (5, {"episode_fichas": 1800}))

    def test_valores_invalidos_dao_erro_claro(self):
        casos = [({"lote_nota": "0"}, "lote_nota"), ({"lote_nota": "abc"}, "inteiro"), ({"fichas_min": "5", "fichas_max": "3"}, "fichas_min"),
                 ({"concorrencia": "99"}, "concorrencia"), ({"max_tokens.nada": "1000"}, "capacidade desconhecida"),
                 ({"max_tokens.episode_map": "10"}, "fora do intervalo"), ({"inventada": "1"}, "chave desconhecida"), ({"janela_min_s": "500", "janela_max_s": "400"}, "janela_min_s")]
        for set_, trecho in casos:
            with self.subTest(set_=set_), self.assertRaises(SystemExit) as cm:
                dm.resolve(None, set_)
            self.assertIn(trecho, str(cm.exception.code))
        with self.assertRaises(SystemExit):
            dm.resolve({"chave_errada": 1})
        for ruim in ("lote_nota", "=5", "lote_nota="):
            with self.subTest(ruim=ruim), self.assertRaises(SystemExit):
                dm.parse_set([ruim])

    def test_params_invalidos_param_da_fase_ja_aborta_antes_da_rede(self):
        g = runner.load_graph()
        with self.assertRaises(SystemExit):
            runner._params(g, g["phases"][0], None, None, {"lote_nota": "-3"})


class Efeitos(unittest.TestCase):
    def test_fichas_por_janela_muda_o_texto_do_prompt(self):
        ctx, cl, td, _fx, _g = _ctx(set_={"fichas_min": "1", "fichas_max": "3", "sobreposicao_s": "45"})
        with td:
            em.run(ctx)
        sys_f = [v["system"] for v in cl.vistos if v["prompt"] == "fichas"]
        self.assertTrue(sys_f)
        for s in sys_f:
            self.assertIn("**1 a 3 FICHAS**", s)
            self.assertNotIn("2 a 4", s)
            self.assertIn("mais ~45 s", s)
            self.assertNotIn("{N_FICHAS", s)
        ctx, cl, td, _fx, _g = _ctx()
        with td:
            em.run(ctx)
        self.assertTrue(all("**2 a 4 FICHAS**" in v["system"] for v in cl.vistos if v["prompt"] == "fichas"))

    def test_teto_global_limita_fichas_e_capitulos_vem_do_dimensionamento(self):
        ctx, cl, td, _fx, _g = _ctx(set_={"max_momentos_prompt": "3", "capitulos_min": "4", "capitulos_max": "8"})
        with td:
            em.run(ctx)
        self.assertIn("**2 a 3 FICHAS**", next(v["system"] for v in cl.vistos if v["prompt"] == "fichas"))
        self.assertIn("4 a 8 capítulos", next(v["system"] for v in cl.vistos if v["prompt"] == "episode_map"))

    def test_janela_menor_gera_mais_chamadas(self):
        n = {}
        for nome, set_ in (("padrao", None), ("curta", {"janela_min_s": "120", "janela_max_s": "180"})):
            ctx, cl, td, _fx, _g = _ctx(set_=set_)
            with td:
                em.run(ctx)
            n[nome] = sum(1 for v in cl.vistos if v["prompt"] == "fichas")
        self.assertEqual(n["padrao"], 6)
        self.assertGreater(n["curta"], 6)

    def test_max_tokens_por_capacidade_chega_ao_cliente(self):
        ctx, cl, td, _fx, _g = _ctx(set_={"max_tokens.episode_fichas": "1800"})
        with td:
            em.run(ctx)
        mt = {v["prompt"]: v["params"]["max_tokens"] for v in cl.vistos}
        self.assertEqual(mt, {"episode_map": 2000, "fichas": 1800})

    def test_lote_nota_e_teto_global_mudam_chamadas_e_texto(self):
        fx = replay.load()
        ctxp, cl, td, _fx, g = _ctx("pool", episode_map=fx["episode_map"])
        with td:
            fin = pool.run(ctxp)
            n = len(fin["candidates"])
            res = {}
            for nome, set_ in (("10", None), ("5", {"lote_nota": "5"}), ("teto4", {"max_momentos_prompt": "4"})):
                c2 = _Conta()
                pn = {**runner._params(g, next(x for x in g["phases"] if x["id"] == "nota"), ctxp.c, 0.0, set_)}
                ctxn = Ctx(ctxp.c, ctxp.idx, "replay", replay.EPISODE, c2, ctxp.catalog, ctxp.routing, pn, inputs={"episode_map": fx["episode_map"], "pool": fin})
                out = nota.run(ctxn)
                res[nome] = (len(c2.users), c2.users[0].count("\n## ") + c2.users[0].count("## m") if False else max(sum(1 for ln in u.splitlines() if ln.startswith("## m")) for u in c2.users), out["metrics"]["sem_nota_ia"])
        self.assertEqual(n, 23)   # era 24 com a guarda de spoiler por distância (RF7); a textual (elicitação passo 1) reverte: 1 montagem volta a fundir
        # o cliente que sempre falha paga 1 retry-bissect por lote (re-perguntado como 2 sub-lotes, nota v5):
        # total = lotes + 2*lotes falhos ; o teto global só muda o tamanho inicial (ninguém é descartado)
        self.assertEqual(res["10"][0], 3 * math.ceil(n / 10))
        self.assertEqual(res["5"][0], 3 * math.ceil(n / 5))
        self.assertEqual(res["teto4"][0], 3 * math.ceil(n / 4))
        self.assertEqual((res["10"][1], res["5"][1], res["teto4"][1]), (10, 5, 4))
        self.assertTrue(all(r[2] == n for r in res.values()))        # todos os momentos seguem na lista (sem nota, porque o cliente falhou)


class Estimativa(unittest.TestCase):
    def test_estimar_bate_com_o_replay(self):
        fx = replay.load()
        with tempfile.TemporaryDirectory(prefix="dim-est-") as td:
            c = replay._campaign(Path(td), fx)
            idx = UnitIndex.from_doc(fx["units"])
            est = dm.estimate(c, idx, replay.EPISODE, runner.load_graph(), router.load_routing(), 0.0)
        real = replay.run()
        por = {f["fase"]: f for f in est["fases"]}
        self.assertEqual(por["episode_map/mapa"]["chamadas"], real["episode_map"]["mapa"])                       # 1
        self.assertLessEqual(abs(por["episode_map/fichas"]["chamadas"] - real["episode_map"]["chamadas_fichas"]), 1)   # janelas: capítulos do YouTube x do mapa (±1)
        self.assertEqual(por["nota"]["chamadas"], real["nota"]["chamadas"])                                       # 3
        self.assertLessEqual(abs(est["total"]["chamadas"] - real["chamadas_fixture"]), 2)                         # total 12 no replay
        self.assertGreater(est["total"]["session_limit_minimo"], est["total"]["chamadas"])
        self.assertGreater(por["episode_map/mapa"]["entrada_tok_por_chamada"], 5000)
        self.assertEqual(por["episode_map/mapa"]["saida_tok_max"], 2000)
        txt = dm.report(est)
        self.assertIn("TOTAL", txt)
        self.assertIn("session-limit", txt)

    def test_estimar_acompanha_o_dimensionamento(self):
        fx = replay.load()
        with tempfile.TemporaryDirectory(prefix="dim-est-") as td:
            c = replay._campaign(Path(td), fx)
            idx = UnitIndex.from_doc(fx["units"])
            g, r = runner.load_graph(), router.load_routing()
            base = dm.estimate(c, idx, replay.EPISODE, g, r, 0.0)
            peq = dm.estimate(c, idx, replay.EPISODE, g, r, 0.0, {"lote_nota": "3", "max_tokens.episode_map": "1000"})
        nb = next(f for f in base["fases"] if f["fase"] == "nota")
        np_ = next(f for f in peq["fases"] if f["fase"] == "nota")
        self.assertGreater(np_["chamadas"], nb["chamadas"])
        self.assertLess(np_["entrada_tok_por_chamada"], nb["entrada_tok_por_chamada"])
        self.assertEqual(next(f for f in peq["fases"] if f["fase"] == "episode_map/mapa")["saida_tok_max"], 1000)


class RunJson(unittest.TestCase):
    def test_run_json_registra_o_dimensionamento_efetivo(self):
        dim = dm.resolve(None, {"lote_nota": "7"})
        with tempfile.TemporaryDirectory() as td:
            run = Path(td) / "20260101-000000_swarm"
            run.mkdir()
            runner.write_run_meta(run, SimpleNamespace(name="camp"), "ep", {"params": {}}, "ukey", SimpleNamespace(provider="nvidia"), dimensionamento=dim)
            doc = read_json(run / "run.json")
        self.assertEqual(doc["dimensionamento"]["lote_nota"], 7)
        self.assertEqual(doc["dimensionamento"]["fichas_max"], 4)


if __name__ == "__main__":
    unittest.main()
