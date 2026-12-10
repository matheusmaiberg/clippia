"""Fim a fim com o RUNNER REAL de fases (replay congelado, 0 rede): o que cada agente grava e o que `moments.md` e `make --ids` leem têm de bater.
Pega a colisão `moments.json` (doc moments/1 do agente) x wrapper da fase `moments` (bug da G10 real: moments.md com 0 linhas)."""
from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.atomicio import read_json  # noqa: E402
from factories.agents.models import router  # noqa: E402
from factories.agents.swarm import make, replay, runner  # noqa: E402
from factories.agents.swarm.agentes import moments_md  # noqa: E402


def _grafo() -> dict:
    g = runner.load_graph()
    g["params"]["check_speakers"] = False                      # sem vídeo na campanha de teste
    return g


def rodar_grafo(root: Path, graph: dict | None = None, set_: dict | None = None):
    """-> (campanha, run, resultado do run_graph). O ReplayClient serve mapa, fichas, lacunas e nota."""
    fx = replay.load()
    c = replay._campaign(root, fx)
    client = replay.ReplayClient(fx["llm"], replay._catalog(fx))
    run = c.runs / "20261210-000000_swarm"
    run.mkdir(parents=True)
    graph = graph or _grafo()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        res = runner.run_graph(c, replay.EPISODE, run, graph, client, client.catalog, router.load_routing(), set_=set_)
    return c, run, res


class RunnerRealTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._t = tempfile.TemporaryDirectory(prefix="e2e-")
        cls.c, cls.rd, cls.res = rodar_grafo(Path(cls._t.name))

    @classmethod
    def tearDownClass(cls):
        cls._t.cleanup()

    def test_grafo_termina_sem_parar(self):
        self.assertIsNone(self.res["stopped"], self.res)

    def test_moments_json_e_o_doc_moments1_nao_o_wrapper_da_fase(self):
        doc = read_json(self.rd / "moments.json")
        self.assertEqual(doc["schema"], "moments/1")
        self.assertTrue(doc["moments"])
        self.assertFalse((self.rd / "moments_fase.json").exists())
        wrapper = read_json(self.rd / "moments.phase.json")
        self.assertEqual(wrapper["schema"], "swarm_phase/2")
        self.assertEqual(wrapper["phase"], "moments")
        self.assertEqual(wrapper["data"]["ids"], [m["id"] for m in doc["moments"]])

    def test_moments_md_tem_uma_linha_por_momento_da_nota(self):
        n = len(runner.read_phase(self.rd, "nota")["data"]["candidates"])
        self.assertGreater(n, 0)
        md = moments_md.caminho(self.c).read_text(encoding="utf-8")
        self.assertIn(f"Total: {n} momentos", md)
        self.assertEqual(sum(1 for l in md.splitlines() if l.startswith("| ") and l[2].isdigit()), n)

    def test_make_ids_acha_o_id(self):
        mid = read_json(self.rd / "moments.json")["moments"][0]["id"]
        achados = make.localizar_momentos(self.c, [mid], episode=replay.EPISODE)
        self.assertEqual(achados[0]["moment"]["id"], mid)

    def test_retomada_pula_as_fases_feitas(self):
        fx = replay.load()
        client = replay.ReplayClient(fx["llm"], replay._catalog(fx))
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            res = runner.run_graph(self.c, replay.EPISODE, self.rd, _grafo(), client, client.catalog, router.load_routing())
        self.assertEqual(res["skipped"], len(_grafo()["phases"]))
        self.assertEqual(res["net_requests"], 0)
        self.assertEqual(read_json(self.rd / "moments.json")["schema"], "moments/1")

    def test_run_antigo_com_nomes_legados_continua_legivel(self):
        with tempfile.TemporaryDirectory() as d:
            rd = Path(d)
            from core.atomicio import write_json
            write_json(rd / "moments_fase.json", {"schema": "swarm_phase/2", "phase": "moments", "data": {"ids": ["m1"]}})
            write_json(rd / "moments.json", {"schema": "moments/1", "moments": []})
            write_json(rd / "nota.json", {"schema": "swarm_phase/1", "phase": "nota", "data": {"x": 1}})
            self.assertEqual(runner.read_phase(rd, "moments")["data"]["ids"], ["m1"])
            self.assertEqual(runner.read_phase(rd, "nota")["data"], {"x": 1})
            self.assertIsNone(runner.read_phase(rd, "pool"))
            write_json(rd / "pool.json", {"schema": "moments/1"})       # doc de domínio não é wrapper
            self.assertIsNone(runner.read_phase(rd, "pool"))

    def test_extra_com_sufixo_phase_json_falha_antes_de_gravar(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            real = moments_md.run
            def ruim(ctx):
                out = real(ctx)
                out["_files"] = {"x.phase.json": {"a": 1}, **out["_files"]}
                return out
            with mock.patch.object(moments_md, "run", ruim):
                with self.assertRaisesRegex(RuntimeError, r"\.phase\.json"):
                    rodar_grafo(Path(d))
            run = next(Path(d).rglob("*_swarm"))
            self.assertFalse(list(run.glob("x.phase.json")))
            self.assertFalse((run / "moments.phase.json").exists())

if __name__ == "__main__":
    unittest.main()
