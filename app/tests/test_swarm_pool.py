"""Testes da F2 (swarm-simplificacao): pool por código, 0 requisição, nada removido (fixture Benavidez)."""
from __future__ import annotations

import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.contracts import UnitIndex  # noqa: E402
from factories.agents.models import router  # noqa: E402
from factories.agents.swarm import replay, runner  # noqa: E402
from factories.agents.swarm.agentes import pool  # noqa: E402
from factories.agents.swarm.agentes.common import Ctx  # noqa: E402


class _SemRede:
    """Cliente que acusa qualquer chamada: o pool não pode tocar em modelo."""
    only_free = True
    budget = None

    def __init__(self):
        self.n = 0

    def complete_chain(self, *a, **k):
        self.n += 1
        raise AssertionError("o pool não pode chamar LLM")


MODELO = "nvidia/nemotron-3.5-super-vl:free"


def _rodar(run_dir=None, mutate=None, client=None, params=None):
    fx = replay.load()
    with tempfile.TemporaryDirectory(prefix="pool-test-") as td:
        c = replay._campaign(Path(td), fx)
        idx = UnitIndex.from_doc(fx["units"])
        graph = runner.load_graph()
        params = {**replay._params(graph, "pool", c), **(params or {})}
        mp = fx["episode_map"]
        if mutate:
            mutate(mp)
        client = client or _SemRede()
        catalog = replay._catalog({"llm": {("x", MODELO): 1}})
        ctx = Ctx(c, idx, "replay", replay.EPISODE, client, catalog, router.load_routing(), params, inputs={"episode_map": mp}, run_dir=run_dir)
        return pool.run(ctx), client, idx


def _cobertura(cands, a, b):
    """Maior fração da janela [a,b] coberta por um único momento."""
    best = 0.0
    for c in cands:
        m = c["moment"]
        best = max(best, max(0.0, min(m["end"], b) - max(m["start"], a)) / (b - a))
    return best


class PoolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.client, cls.idx = _rodar()

    def test_pool_fichas_viram_momentos(self):
        cands = self.doc["candidates"]
        fichas = [c for c in cands if c["origem"] == "ficha"]
        self.assertGreaterEqual(len(fichas), 12)      # 18 fichas; as que cruzam outra ficha viram variante
        self.assertGreaterEqual(len(cands), 20)
        for c in cands:                               # válido ou anotado: nunca sumido
            self.assertTrue(c["moment"]["id"].startswith("m"))
            self.assertIn("code_risks", c)

    def test_pool_heuristico_recupera_C01_C02(self):
        cands = self.doc["candidates"]
        self.assertGreaterEqual(_cobertura(cands, 169, 204), 0.5)
        self.assertGreaterEqual(_cobertura(cands, 115, 164), 0.5)

    def test_pool_funde_e_guarda_variantes(self):
        m = self.doc["metrics"]
        self.assertGreater(m["fundidos"], 0)
        self.assertEqual(sum(len(c["variantes"]) for c in self.doc["candidates"]), m["fundidos"])

    def test_pool_nao_remove(self):
        m = self.doc["metrics"]
        self.assertEqual(m["removidos"], 0)
        self.assertEqual(m["listados"] + m["fundidos"], m["gerados"])
        self.assertEqual(len(self.doc["candidates"]), m["listados"])

    def test_pool_trilha_rf9(self):
        # RF9: todo candidate carrega trilha (shorts/arco/curto) coerente com a duração tocada
        # vs a banda da campanha, e metrics.por_trilha soma os listados — sem reordenar nada.
        cands = self.doc["candidates"]
        for c in cands:
            self.assertIn(c.get("trilha"), ("shorts", "arco", "curto"))
        soma = sum(self.doc["metrics"]["por_trilha"].values())
        self.assertEqual(soma, len(cands))
        self.assertGreaterEqual(self.doc["metrics"]["por_trilha"].get("shorts", 0), 1)

    def test_pool_ids_estaveis(self):
        d2, _, _ = _rodar()
        self.assertEqual([c["id"] for c in self.doc["candidates"]], [c["id"] for c in d2["candidates"]])
        ids = [c["id"] for c in self.doc["candidates"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_pool_ids_persistidos_no_run(self):
        with tempfile.TemporaryDirectory() as td:
            d1, _, _ = _rodar(run_dir=Path(td))
            self.assertTrue((Path(td) / "moment_ids.json").exists())
            self.assertFalse(list(Path(td).glob("*.tmp")))
            d2, _, _ = _rodar(run_dir=Path(td))
            self.assertEqual([c["id"] for c in d1["candidates"]], [c["id"] for c in d2["candidates"]])

    def test_pool_zero_requisicao(self):
        # sem lacuna (um capítulo único cobre o episódio) o pool não toca em modelo; as lacunas são da F3 (test_swarm_lacunas)
        doc, client, _ = _rodar(params={"_chapters": [{"title": "tudo", "start": 0.0, "end": 1484.0}]})
        self.assertEqual(client.n, 0)
        self.assertEqual(doc["metrics"]["requisicoes"], 0)

    def test_pool_cobertura_de_capitulos(self):
        m = self.doc["metrics"]
        self.assertEqual(m["capitulos_total"], 20)
        self.assertGreaterEqual(m["capitulos_cobertos"], 15)

    def test_falha_objetiva_vira_risco_e_nao_remove(self):
        def estraga(mp):                      # ficha de 2 unidades: dura bem menos de 25 s
            mp["stories"] = [dict(mp["stories"][0], u_end="u0001", payoff_uid="u0001", hook_options=["u0000"])]
        doc, _, _ = _rodar(mutate=estraga)
        fichas = [c for c in doc["candidates"] if c["origem"] == "ficha"]
        self.assertEqual(len(fichas), 1)
        self.assertEqual(doc["metrics"]["removidos"], 0)


class _GateLimpo:
    policy = None

    def process(self, m, words):
        return m, {"estado": "limpo", "acoes": [], "anotacoes": []}


class RetencaoNaoMedidaTests(unittest.TestCase):
    """L3: retenção que levanta exceção é `score=None` + marcador (ausente ≠ 0); fusão/ordenação toleram None."""

    def test_excecao_na_retencao_vira_none_e_marcador(self):
        fx = replay.load()
        idx = UnitIndex.from_doc(fx["units"])
        m = {"u_start": "u0000", "u_end": "u0005", "start": idx.units[0].start, "end": idx.units[5].end,
             "dur": idx.units[5].end - idx.units[0].start, "hook": "x", "overlay": []}
        ctx = types.SimpleNamespace(idx=idx)
        with mock.patch.object(pool.retention, "retention", side_effect=KeyError("kaboom")), \
                mock.patch.object(pool.nota, "code_risks", return_value=[]), \
                mock.patch.object(pool.nota, "pregate_risks", return_value=[]), \
                mock.patch.object(pool, "objective_risks", return_value=[]):
            item = pool._item(ctx, _GateLimpo(), "heuristico", m, [], {}, [], 1.0, None)
        self.assertIsNone(item["retention"]["score"])
        self.assertIn("kaboom", str(item["retention"]["detail"]))
        codigos = [r["code"] for r in item["code_risks"]]
        self.assertIn("retencao_nao_medida", codigos)
        ok = {"origem": "heuristico", "moment": dict(m, u_start="u0010", u_end="u0015"),
              "retention": {"score": 0.5}, "variantes": [], "_set": set()}
        kept, fundidos = pool.fuse(idx, [item, ok])
        self.assertEqual(fundidos, 0)
        self.assertIs(kept[0], ok)                                # None ordena como 0 na fusão, sem quebrar
        self.assertIs(kept[1], item)

    def test_attributeerror_na_retencao_tambem_vira_nao_medida(self):
        """Correção da verificação: AttributeError/ZeroDivisionError (ex.: shape inesperado de índice) também é não-medição."""
        fx = replay.load()
        idx = UnitIndex.from_doc(fx["units"])
        m = {"u_start": "u0000", "u_end": "u0005", "start": idx.units[0].start, "end": idx.units[5].end,
             "dur": idx.units[5].end - idx.units[0].start, "hook": "x", "overlay": []}
        ctx = types.SimpleNamespace(idx=idx)
        for exc in (AttributeError("sem shape"), ZeroDivisionError("div0")):
            with mock.patch.object(pool.retention, "retention", side_effect=exc), \
                    mock.patch.object(pool.nota, "code_risks", return_value=[]), \
                    mock.patch.object(pool.nota, "pregate_risks", return_value=[]), \
                    mock.patch.object(pool, "objective_risks", return_value=[]):
                item = pool._item(ctx, _GateLimpo(), "heuristico", m, [], {}, [], 1.0, None)
            self.assertIsNone(item["retention"]["score"], exc)
            self.assertIn("retencao_nao_medida", [r["code"] for r in item["code_risks"]], exc)


if __name__ == "__main__":
    unittest.main()
