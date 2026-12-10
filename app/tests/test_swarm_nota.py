"""Testes da F4 (swarm-simplificacao): só nota, sem veredito/árbitro/portão. Lote que falha não remove momento."""
from __future__ import annotations

import contextlib
import io
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.contracts import UnitIndex  # noqa: E402
from core.llm_client import LLMResult  # noqa: E402
from factories.agents.models import router  # noqa: E402
from factories.agents.swarm import replay, runner  # noqa: E402
from factories.agents.swarm.agentes import nota  # noqa: E402
from factories.agents.swarm.agentes.common import Ctx  # noqa: E402
from tests.test_swarm_pool import MODELO, _SemRede, _rodar  # noqa: E402

RE_ID = re.compile(r"^## (\S+) \|", re.M)
UM_CAPITULO = {"_chapters": [{"title": "tudo", "start": 0.0, "end": 1484.0}]}      # sem lacuna: o pool não chama modelo


class TransporteNota:
    only_free = True
    budget = None

    def __init__(self, falha_lotes=(), omitir=()):
        self.n, self.falha_lotes, self.omitir = 0, set(falha_lotes), set(omitir)
        self.batches: list[list[str]] = []

    def complete_chain(self, models, **kw):
        self.n += 1
        ids = RE_ID.findall(kw["user"])
        self.batches.append(ids)
        if len(self.batches) in self.falha_lotes:
            raise RuntimeError("modelo caiu")
        revs = [{"id": i, "nota_viral": float((sum(map(ord, i)) % 100) / 10), "motivo": "m", "riscos": [{"code": "contexto_faltando", "detail": "x"}]}
                for i in ids if i not in self.omitir]
        return LLMResult("{}", {"reviews": revs}, models[0], "fake"), []


def _pool_doc():
    doc, _, _ = _rodar(client=_SemRede(), params=UM_CAPITULO)
    return doc


def _rodar_nota(pool_doc, client):
    fx = replay.load()
    with tempfile.TemporaryDirectory(prefix="nota-test-") as td:
        c = replay._campaign(Path(td), fx)
        idx = UnitIndex.from_doc(fx["units"])
        params = replay._params(runner.load_graph(), "nota", c)
        ctx = Ctx(c, idx, "replay", replay.EPISODE, client, replay._catalog({"llm": {("x", MODELO): 1}}), router.load_routing(), params,
                  inputs={"episode_map": fx["episode_map"], "pool": pool_doc})
        return nota.run(ctx)


class NotaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pool = _pool_doc()

    def test_nota_sem_veredito(self):
        t = TransporteNota()
        doc = _rodar_nota(self.pool, t)
        self.assertEqual(doc["schema"], "nota/1")
        for c in doc["candidates"]:
            self.assertNotIn("verdict", c)
            self.assertNotIn("adjust_struct", c)
            self.assertIsNotNone(c["nota"])
            self.assertFalse(c["sem_nota_ia"])
        self.assertEqual(doc["metrics"]["removidos"], 0)
        self.assertEqual(len(doc["candidates"]), len(self.pool["candidates"]))

    def test_codigo_sem_arbitro_nem_portao(self):
        proibidos = re.compile(r"aggravate|verdict_do_arbitro|soft_gate|bloqueia_render")
        base = APP / "factories" / "agents" / "swarm"
        achados = []
        for p in base.rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts and p.suffix in (".py", ".json", ".md"):
                if proibidos.search(p.read_text(encoding="utf-8", errors="replace")):
                    achados.append(str(p.relative_to(base)))
        self.assertEqual(achados, [])

    def test_nota_lote_falha_mantem_momentos(self):
        t = TransporteNota(falha_lotes=(2,))
        doc = _rodar_nota(self.pool, t)
        self.assertEqual(len(doc["candidates"]), len(self.pool["candidates"]))
        sem = [c for c in doc["candidates"] if c["nota"] is None]
        self.assertTrue(sem)
        self.assertTrue(all(c["sem_nota_ia"] for c in sem))
        self.assertEqual(doc["status"], "parcial")
        self.assertEqual(doc["metrics"]["janelas_falhas"], 1)
        nulos = [c["nota"] is None for c in doc["candidates"]]
        self.assertEqual(nulos, sorted(nulos))                              # nulos todos no fim

    def test_nota_omitida_pelo_modelo_vira_sem_nota(self):
        alvo = self.pool["candidates"][0]["id"]
        doc = _rodar_nota(self.pool, TransporteNota(omitir=(alvo,)))
        c = next(x for x in doc["candidates"] if x["id"] == alvo)
        self.assertIsNone(c["nota"])
        self.assertTrue(c["sem_nota_ia"])

    def test_nota_ordem_e_desempate(self):
        def mk(i, n, r, h):
            return {"id": i, "nota": n, "retention": {"score": r}, "heat": h}
        xs = [mk("a", 7.0, 0.5, 0.1), mk("b", None, 0.9, 0.9), mk("c", 9.0, 0.2, 0.0), mk("d", 7.0, 0.8, 0.0), mk("e", 7.0, 0.8, 0.5), mk("f", None, 0.1, 0.0)]
        self.assertEqual([c["id"] for c in nota.ordenar(xs)], ["c", "e", "d", "a", "b", "f"])
        self.assertEqual([c["id"] for c in nota.ordenar(xs, ["heat"])], ["c", "e", "a", "d", "b", "f"])

    def test_nota_chamadas_25_momentos(self):                           # G4.6: 25 momentos = 3 chamadas
        cands = list(self.pool["candidates"])
        k = 0
        while len(cands) < 25:
            c = dict(cands[k])
            c["id"] = f"x{k:03d}"
            cands.append(c)
            k += 1
        t = TransporteNota()
        doc = _rodar_nota({**self.pool, "candidates": cands[:25]}, t)
        self.assertEqual(t.n, 3)
        self.assertEqual(len(doc["candidates"]), 25)

    def test_riscos_de_codigo_entram_sempre(self):
        doc = _rodar_nota(self.pool, TransporteNota())
        por_id = {c["id"]: c for c in self.pool["candidates"]}
        for c in doc["candidates"]:
            codigo = [r for r in c["risks"] if r.get("source") == "codigo"]
            self.assertEqual(len(codigo), len(por_id[c["id"]]["code_risks"]))

    def test_plano_de_requisicoes_para_antes_da_rede(self):
        class Orc:
            def restantes(self):
                return 1
        t = TransporteNota()
        t.budget = Orc()
        with self.assertRaises(SystemExit):
            _rodar_nota(self.pool, t)
        self.assertEqual(t.n, 0)


class AprovarTests(unittest.TestCase):
    def test_approve_avisa_portao_removido(self):
        from factories.agents.swarm import cli
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            r = cli.cmd_approve(types.SimpleNamespace(phase="critic", ids="", campaign="x", run="", episode=""))
        self.assertIsNone(r)                                            # sem SystemExit: exit 0
        self.assertIn("swarm make --ids", out.getvalue())
        self.assertIn("moments.md", out.getvalue())

    def test_selected_ids_e_todos(self):
        from factories.agents.swarm.agentes.common import selected
        doc = {"candidates": [{"id": "m1"}, {"id": "m2"}, {"id": "m3"}]}
        self.assertEqual([c["id"] for c in selected(doc, None)[0]], ["m1", "m2", "m3"])
        self.assertEqual([c["id"] for c in selected(doc, ["m3", "m1", "zz"])[0]], ["m3", "m1"])


if __name__ == "__main__":
    unittest.main()
