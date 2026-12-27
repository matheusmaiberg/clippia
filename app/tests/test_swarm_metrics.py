"""Métricas de `swarm metrics` sobre um run do swarm v4 (episode_map -> pool -> nota) montado em memória a partir do replay congelado (0 requisição).
Se este teste quebrar, o cálculo das métricas mudou.
"""
from __future__ import annotations

import json
import sys
import tempfile
import types
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.contracts import UnitIndex  # noqa: E402
from core.schemas import SCHEMA_SWARM_METRICS  # noqa: E402
from factories.agents.swarm.agentes import metrics  # noqa: E402

GOLDEN = Path(__file__).resolve().parent / "golden" / "swarm_benavidez"


def _run_v4(root: Path) -> Path:
    """Grava as fases `episode_map`, `pool` e `nota` do replay congelado (0 requisição) como um run do swarm v4."""
    from factories.agents.models import router
    from factories.agents.swarm import replay, runner
    from factories.agents.swarm.agentes import nota, pool
    from factories.agents.swarm.agentes.common import Ctx
    fx = replay.load()
    c = replay._campaign(root, fx)
    client = replay.ReplayClient(fx["llm"], replay._catalog(fx))
    idx = UnitIndex.from_doc(fx["units"])
    graph, routing = runner.load_graph(), router.load_routing()
    mk = lambda ph, **inp: Ctx(c, idx, "replay", replay.EPISODE, client, client.catalog, routing, replay._params(graph, ph, c), inputs=inp)  # noqa: E731
    fin = pool.run(mk("pool", episode_map=fx["episode_map"]))
    nt = nota.run(mk("nota", episode_map=fx["episode_map"], pool=fin))
    run = root / "run"
    run.mkdir()
    for pid, data in (("episode_map", fx["episode_map"]), ("pool", fin), ("nota", nt)):
        (run / f"{pid}.json").write_text(json.dumps({"data": data}), encoding="utf-8")
    return run


class MetricsGoldenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._t = tempfile.TemporaryDirectory()
        cls.run_dir = _run_v4(Path(cls._t.name))
        units = json.loads((GOLDEN / "units.json").read_text(encoding="utf-8"))
        cls.idx = UnitIndex.from_doc(units)
        fake_campaign = types.SimpleNamespace(transcricao=GOLDEN, interno=GOLDEN)
        cls.chapters = metrics.load_chapters(fake_campaign, 1484.0)
        cls.doc = metrics.compute(cls.run_dir, cls.idx, cls.chapters, None)

    @classmethod
    def tearDownClass(cls):
        cls._t.cleanup()

    def test_schema(self):
        self.assertEqual(self.doc["schema"], SCHEMA_SWARM_METRICS)
        self.assertEqual(self.doc["episode_units_sha1"], None)

    def test_capitulos_do_youtube(self):
        self.assertEqual(len(self.chapters), 20)
        self.assertEqual(self.chapters[0], {"title": "Intro", "start": 0.0, "end": 53.0})
        self.assertEqual(self.chapters[-1]["end"], 1484.0)

    def test_funil_do_pool(self):
        m = self.doc["funnel"]["pool"]
        self.assertEqual((m["gerados"], m["listados"], m["fundidos"], m["removidos"]), (42, 23, 19, 0))   # RF9.2: +1 gerado/+1 fundido (ficha contígua longa dividida, beat absorvido); era 41/23/18. Antes: 24/17 com a guarda de spoiler por distância (RF7); a textual (elicitação passo 1) reverte
        self.assertEqual(len(m["durs"]), 23)

    def test_metrics_removidos(self):
        n = self.doc["funnel"]["nota"]
        self.assertEqual(n["removidos"], 0)
        self.assertEqual(n["listados"], 23)
        self.assertEqual(n["com_nota"] + n["sem_nota_ia"], 23)
        self.assertIn("janelas_falhas", self.doc["funnel"]["pool"])

    def test_cobertura(self):
        cov = self.doc["coverage"]
        self.assertEqual(cov["total_s"], 1484.0)
        self.assertEqual(cov["chapters_total"], 20)
        self.assertGreaterEqual(cov["chapters_with_candidate"], 17)
        self.assertGreater(cov["pct_union"], 0.5)

    def test_sem_fases_legadas(self):
        self.assertEqual(sorted(self.doc["funnel"]), ["episode_map", "nota", "pool"])
        self.assertEqual(sorted(self.doc["exec"]), ["episode_map", "nota", "pool"])

    def test_diversidade(self):
        d = self.doc["diversity"]
        self.assertGreater(d["D"], 0.3)
        self.assertGreater(d["people"], 0)

    def test_report_mostra_os_numeros(self):
        md = metrics.report_md(self.doc)
        self.assertIn("momentos listados: 23 de 42 gerados", md)   # RF9.2: gerados 41->42 (split de ficha)
        self.assertIn("/20", md)


class MetricsHelpersTests(unittest.TestCase):
    def test_merge_une_intervalos_encostados(self):
        self.assertEqual(metrics._merge([(10, 20), (20, 30), (31, 40)]), [[10, 30], [31, 40]])

    def test_entropy(self):
        self.assertEqual(metrics._entropy([1, 1, 1, 1]), 1.0)
        self.assertEqual(metrics._entropy([4]), 0.0)

    def test_hook_type(self):
        self.assertEqual(metrics._hook_type({"hook": "50 million dollars"}), "numero")
        self.assertEqual(metrics._hook_type({"hook": "Why not?"}), "pergunta")
        self.assertEqual(metrics._hook_type({"hook": "I was scared of nobody"}), "confissao")
        self.assertEqual(metrics._hook_type({"hook": "blah blah"}), "outro")


if __name__ == "__main__":
    unittest.main()
