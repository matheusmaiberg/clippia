"""Fase 1 (signals-swarm): pool consome sinais acústicos de forma desacoplada (no-op por default)."""
from __future__ import annotations

import sys
import tempfile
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
from factories.moments import heuristic  # noqa: E402


class _SemRede:
    only_free = True
    budget = None

    def __init__(self):
        self.n = 0

    def complete_chain(self, *a, **k):
        self.n += 1
        raise AssertionError("o pool não pode chamar LLM")


MODELO = "nvidia/nemotron-3.5-super-vl:free"


def _rodar(*, signals_doc=None, signals_cfg=None, signals_err=None, capture=None):
    fx = replay.load()
    with tempfile.TemporaryDirectory(prefix="pool-signals-") as td:
        c = replay._campaign(Path(td), fx)
        idx = UnitIndex.from_doc(fx["units"])
        graph = runner.load_graph()
        # capítulo único cobre o episódio inteiro: sem lacunas, sem chamadas LLM.
        params = {**replay._params(graph, "pool", c), "_chapters": [{"title": "tudo", "start": 0.0, "end": 1484.0}]}
        mp = fx["episode_map"]
        client = _SemRede()
        catalog = replay._catalog({"llm": {("x", MODELO): 1}})
        ctx = Ctx(c, idx, "replay", replay.EPISODE, client, catalog, router.load_routing(), params, inputs={"episode_map": mp}, run_dir=None)

        real_find = heuristic.find_moments

        def spy(*a, **k):
            if capture is not None:
                capture["kwargs"] = dict(k)
            return real_find(*a, **k)

        cfg = {"ativado": False, **(signals_cfg or {})}
        marks = (signals_doc or {}).get("unidades") or {}

        def fake_load(_c, _episode, _idx, **_kw):
            if signals_err is not None:
                raise signals_err
            if not cfg.get("ativado"):
                return None
            return signals_doc

        patches = [
            mock.patch.object(heuristic, "find_moments", side_effect=spy),
            mock.patch("factories.moments.signals.load", side_effect=fake_load),
            mock.patch("factories.moments.signals.config", return_value=cfg),
            mock.patch("factories.moments.signals.marks", side_effect=lambda doc: (doc or {}).get("unidades") or {}),
            mock.patch("factories.moments.signals.describe", side_effect=lambda doc: (
                {"ativado": False} if not doc else {
                    "ativado": True, "wav": "audio/episodio.wav",
                    "gritos": (doc.get("resumo") or {}).get("n_grito", 0),
                    "reacoes": (doc.get("resumo") or {}).get("n_reacao", 0),
                    "unidades": (doc.get("resumo") or {}).get("n_unidades", 0),
                    "base_db": (doc.get("baseline") or {}).get("base_db"),
                }
            )),
        ]
        with patches[0], patches[1], patches[2], patches[3], patches[4]:
            doc = pool.run(ctx)
        return doc, capture


class PoolSignalsTests(unittest.TestCase):
    def test_default_desativado_nao_muda_pool(self):
        cap = {}
        doc, _ = _rodar(capture=cap)
        # no-op: heurística recebe signals=None e reacao_weight=None
        self.assertIsNone(cap["kwargs"].get("signals"))
        self.assertIsNone(cap["kwargs"].get("reacao_weight"))
        self.assertFalse(doc["metrics"]["sinais"]["ativado"])
        self.assertNotIn("config_ativado", doc["metrics"]["sinais"])
        # contrato do pool preservado
        self.assertEqual(doc["metrics"]["removidos"], 0)
        self.assertGreater(doc["metrics"]["listados"], 0)

    def test_sinais_ativados_plugam_heuristica_e_metricas(self):
        cap = {}
        signals_doc = {
            "schema": "signals/1",
            "baseline": {"base_db": -20.0},
            "unidades": {"u0000": {"excitacao": 1.0, "reacao": True, "grito": True}},
            "resumo": {"n_grito": 1, "n_reacao": 1, "n_unidades": 1},
        }
        doc, _ = _rodar(signals_doc=signals_doc, signals_cfg={"ativado": True, "peso_reacao": 2.5}, capture=cap)
        self.assertEqual(cap["kwargs"].get("reacao_weight"), 2.5)
        self.assertEqual(cap["kwargs"].get("signals"), signals_doc["unidades"])
        self.assertTrue(doc["metrics"]["sinais"]["ativado"])
        self.assertEqual(doc["metrics"]["sinais"]["gritos"], 1)
        self.assertEqual(doc["metrics"]["sinais"]["reacoes"], 1)
        self.assertEqual(doc["metrics"]["sinais"]["marks"], 1)
        self.assertEqual(doc["metrics"]["sinais"]["reacao_weight"], 2.5)

    def test_erro_de_sinal_nao_bloqueia_pool(self):
        cap = {}
        doc, _ = _rodar(signals_cfg={"ativado": True}, signals_err=ValueError("wav ruim"), capture=cap)
        # segue sem sinal
        self.assertIsNone(cap["kwargs"].get("signals"))
        self.assertIsNone(cap["kwargs"].get("reacao_weight"))
        self.assertFalse(doc["metrics"]["sinais"]["ativado"])
        self.assertEqual(doc["metrics"]["sinais"]["motivo"], "erro")
        self.assertEqual(doc["metrics"]["sinais"]["erro"], "ValueError")
        # config ligada != efeito aplicado: evidência explícita
        self.assertTrue(doc["metrics"]["sinais"]["config_ativado"])
        # pool continua válido
        self.assertEqual(doc["metrics"]["removidos"], 0)
        self.assertGreater(doc["metrics"]["listados"], 0)
        self.assertEqual(doc["metrics"]["janelas_falhas"], 0)

    def test_sinais_ativados_sem_doc_ficam_noop(self):
        cap = {}
        # ativado mas load devolve None (sem wav / sem cache gerável)
        doc, _ = _rodar(signals_doc=None, signals_cfg={"ativado": True}, capture=cap)
        self.assertIsNone(cap["kwargs"].get("signals"))
        self.assertFalse(doc["metrics"]["sinais"]["ativado"])
        # config ligada != efeito aplicado: não mascarar como "desativado"
        self.assertTrue(doc["metrics"]["sinais"]["config_ativado"])
        self.assertIn(doc["metrics"]["sinais"]["motivo"], ("wav_ausente", "sem_sinal"))
        self.assertEqual(doc["metrics"]["removidos"], 0)

    def test_reacao_weight_invalido_nao_bloqueia_pool(self):
        cap = {}
        signals_doc = {
            "schema": "signals/1",
            "baseline": {"base_db": -20.0},
            "unidades": {"u0000": {"excitacao": 1.0, "reacao": True, "grito": True}},
            "resumo": {"n_grito": 1, "n_reacao": 1, "n_unidades": 1},
        }
        doc, _ = _rodar(signals_doc=signals_doc, signals_cfg={"ativado": True, "peso_reacao": "alto"}, capture=cap)
        # peso inv?lido ? ignorado (fallback no-op) em vez de quebrar o pool
        self.assertIsNone(cap["kwargs"].get("reacao_weight"))
        self.assertEqual(cap["kwargs"].get("signals"), signals_doc["unidades"])
        self.assertTrue(doc["metrics"]["sinais"]["ativado"])
        self.assertNotIn("reacao_weight", doc["metrics"]["sinais"])
        self.assertEqual(doc["metrics"]["removidos"], 0)

    def test_describe_levanta_nao_bloqueia_pool(self):
        cap = {}
        signals_doc = {
            "schema": "signals/1",
            "baseline": {"base_db": -20.0},
            "unidades": {"u0000": {"excitacao": 1.0, "reacao": True, "grito": True}},
            "resumo": {"n_grito": 1, "n_reacao": 1, "n_unidades": 1},
        }
        # monta manualmente para injetar describe quebrado (o helper _rodar patcha describe fixo)
        fx = replay.load()
        with tempfile.TemporaryDirectory(prefix="pool-signals-") as td:
            c = replay._campaign(Path(td), fx)
            idx = UnitIndex.from_doc(fx["units"])
            graph = runner.load_graph()
            params = {**replay._params(graph, "pool", c), "_chapters": [{"title": "tudo", "start": 0.0, "end": 1484.0}]}
            ctx = Ctx(c, idx, "replay", replay.EPISODE, _SemRede(), replay._catalog({"llm": {("x", MODELO): 1}}), router.load_routing(), params, inputs={"episode_map": fx["episode_map"]}, run_dir=None)
            real_find = heuristic.find_moments

            def spy(*a, **k):
                cap["kwargs"] = dict(k)
                return real_find(*a, **k)

            with mock.patch.object(heuristic, "find_moments", side_effect=spy), \
                 mock.patch("factories.moments.signals.load", return_value=signals_doc), \
                 mock.patch("factories.moments.signals.config", return_value={"ativado": True, "peso_reacao": 2.0}), \
                 mock.patch("factories.moments.signals.marks", return_value=signals_doc["unidades"]), \
                 mock.patch("factories.moments.signals.describe", side_effect=RuntimeError("boom")):
                doc = pool.run(ctx)
        self.assertIsNone(cap["kwargs"].get("signals"))
        self.assertFalse(doc["metrics"]["sinais"]["ativado"])
        self.assertEqual(doc["metrics"]["sinais"]["motivo"], "erro")
        self.assertEqual(doc["metrics"]["sinais"]["erro"], "RuntimeError")
        self.assertTrue(doc["metrics"]["sinais"]["config_ativado"])
        self.assertEqual(doc["metrics"]["removidos"], 0)


if __name__ == "__main__":
    unittest.main()
