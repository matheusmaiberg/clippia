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

    def test_observabilidade_presente_mesmo_desativado(self):
        doc, _ = _rodar()
        s = doc["metrics"]["sinais"]
        self.assertFalse(s["ativado"])
        self.assertFalse(s["sinal_influenciou_candidatos"])
        self.assertIsNone(s["units_com_reacao"])
        self.assertIsNone(s["n_reacao_topN"])
        self.assertIsNone(s["excitacao_media_topN"])
        self.assertEqual(s["top_n"], 10)
        self.assertIn("candidatos_heuristicos_total", s)
        # sem marcar candidatos quando desligado
        self.assertTrue(all("sinais" not in c for c in doc["candidates"]))

    def test_observabilidade_com_sinais_ativos(self):
        fx = replay.load()
        with tempfile.TemporaryDirectory(prefix="pool-signals-") as td:
            c = replay._campaign(Path(td), fx)
            idx = UnitIndex.from_doc(fx["units"])
            # marca reação em TODAS as unidades para garantir overlap
            unidades = {u.uid: {"excitacao": 0.8, "reacao": True, "grito": False, "pico_db": 6.0, "zcr": 0.1, "n_picos": 2, "rms_db": -18.0} for u in idx.units}
            signals_doc = {
                "schema": "signals/1",
                "baseline": {"base_db": -20.0},
                "unidades": unidades,
                "resumo": {"n_grito": 0, "n_reacao": len(unidades), "n_unidades": len(unidades)},
            }
            graph = runner.load_graph()
            params = {**replay._params(graph, "pool", c), "_chapters": [{"title": "tudo", "start": 0.0, "end": 1484.0}]}
            ctx = Ctx(c, idx, "replay", replay.EPISODE, _SemRede(), replay._catalog({"llm": {("x", MODELO): 1}}), router.load_routing(), params, inputs={"episode_map": fx["episode_map"]}, run_dir=None)
            cfg = {"ativado": True, "peso_reacao": 2.5}
            with mock.patch.object(heuristic, "find_moments", wraps=heuristic.find_moments), \
                 mock.patch("factories.moments.signals.load", return_value=signals_doc), \
                 mock.patch("factories.moments.signals.config", return_value=cfg), \
                 mock.patch("factories.moments.signals.marks", return_value=unidades), \
                 mock.patch("factories.moments.signals.describe", return_value={
                     "ativado": True, "wav": "audio/episodio.wav",
                     "gritos": 0, "reacoes": len(unidades), "unidades": len(unidades), "base_db": -20.0,
                 }):
                doc = pool.run(ctx)
        s = doc["metrics"]["sinais"]
        self.assertTrue(s["ativado"])
        self.assertTrue(s["sinal_influenciou_candidatos"])
        self.assertEqual(s["units_com_reacao"], len(unidades))
        self.assertEqual(s["top_n"], 10)
        self.assertIsInstance(s["excitacao_media_topN"], float)
        self.assertGreaterEqual(s["n_reacao_topN"], 1)
        self.assertGreaterEqual(s["candidatos_heuristicos_com_reacao"], 1)
        self.assertGreaterEqual(s["candidatos_heuristicos_total"], 1)
        self.assertGreaterEqual(s["candidatos_com_reacao_total"], 1)
        self.assertEqual(s["categoria_reacao_heuristicos"], s["candidatos_heuristicos_com_reacao"])
        com = [c for c in doc["candidates"] if (c.get("sinais") or {}).get("tem_reacao")]
        self.assertTrue(com)
        sm = com[0]["sinais"]
        self.assertTrue(sm["medido"])
        self.assertGreaterEqual(sm["n_reacao"], 1)
        self.assertAlmostEqual(sm["excitacao_max"], 0.8, places=3)
        self.assertEqual([c["rank"] for c in doc["candidates"]], list(range(1, len(doc["candidates"]) + 1)))

    def test_observabilidade_nao_muda_selecao_quando_sem_overlap(self):
        base, _ = _rodar()  # baseline sem sinais
        fx = replay.load()
        with tempfile.TemporaryDirectory(prefix="pool-signals-") as td:
            c = replay._campaign(Path(td), fx)
            idx = UnitIndex.from_doc(fx["units"])
            unidades = {u.uid: {"excitacao": 0.0, "reacao": False, "grito": False, "pico_db": 0.0, "zcr": 0.0, "n_picos": 0, "rms_db": -30.0} for u in idx.units}
            signals_doc = {"schema": "signals/1", "baseline": {"base_db": -20.0}, "unidades": unidades,
                           "resumo": {"n_grito": 0, "n_reacao": 0, "n_unidades": len(unidades)}}
            graph = runner.load_graph()
            params = {**replay._params(graph, "pool", c), "_chapters": [{"title": "tudo", "start": 0.0, "end": 1484.0}]}
            ctx = Ctx(c, idx, "replay", replay.EPISODE, _SemRede(), replay._catalog({"llm": {("x", MODELO): 1}}), router.load_routing(), params, inputs={"episode_map": fx["episode_map"]}, run_dir=None)
            cfg = {"ativado": True, "peso_reacao": 2.5}
            with mock.patch.object(heuristic, "find_moments", wraps=heuristic.find_moments), \
                 mock.patch("factories.moments.signals.load", return_value=signals_doc), \
                 mock.patch("factories.moments.signals.config", return_value=cfg), \
                 mock.patch("factories.moments.signals.marks", return_value=unidades), \
                 mock.patch("factories.moments.signals.describe", return_value={
                     "ativado": True, "wav": "audio/episodio.wav", "gritos": 0, "reacoes": 0,
                     "unidades": len(unidades), "base_db": -20.0,
                 }):
                doc = pool.run(ctx)
        base_ids = [(c["id"], c["origem"], round(c["score"], 4), c["moment"]["start"], c["moment"]["end"]) for c in base["candidates"]]
        doc_ids = [(c["id"], c["origem"], round(c["score"], 4), c["moment"]["start"], c["moment"]["end"]) for c in doc["candidates"]]
        self.assertEqual(doc_ids, base_ids)
        # telemetria presente e comparável
        s = doc["metrics"]["sinais"]
        self.assertTrue(s["ativado"])
        self.assertFalse(s["sinal_influenciou_candidatos"])
        self.assertEqual(s["units_com_reacao"], 0)
        self.assertEqual(s["n_reacao_topN"], 0)
        self.assertEqual(s["excitacao_media_topN"], 0.0)
        # evidência por momento existe (medido) mas sem reação
        self.assertTrue(all(c.get("sinais", {}).get("medido") is True for c in doc["candidates"]))
        self.assertTrue(all(not c.get("sinais", {}).get("tem_reacao") for c in doc["candidates"]))

    def test_observabilidade_ativa_com_marks_vazios_nao_contradiz(self):
        # ativo mas marks vazio: mantém ativado=True com contadores coerentes (não None),
        # anexa sinais medidos sem reação por candidato e não influencia seleção.
        base, _ = _rodar()
        fx = replay.load()
        with tempfile.TemporaryDirectory(prefix="pool-signals-") as td:
            c = replay._campaign(Path(td), fx)
            idx = UnitIndex.from_doc(fx["units"])
            signals_doc = {"schema": "signals/1", "baseline": {"base_db": -20.0}, "unidades": {},
                           "resumo": {"n_grito": 0, "n_reacao": 0, "n_unidades": 0}}
            graph = runner.load_graph()
            params = {**replay._params(graph, "pool", c), "_chapters": [{"title": "tudo", "start": 0.0, "end": 1484.0}]}
            ctx = Ctx(c, idx, "replay", replay.EPISODE, _SemRede(), replay._catalog({"llm": {("x", MODELO): 1}}), router.load_routing(), params, inputs={"episode_map": fx["episode_map"]}, run_dir=None)
            cfg = {"ativado": True, "peso_reacao": 2.5}
            with mock.patch.object(heuristic, "find_moments", wraps=heuristic.find_moments) as spy, \
                 mock.patch("factories.moments.signals.load", return_value=signals_doc), \
                 mock.patch("factories.moments.signals.config", return_value=cfg), \
                 mock.patch("factories.moments.signals.marks", return_value={}), \
                 mock.patch("factories.moments.signals.describe", return_value={
                     "ativado": True, "wav": "audio/episodio.wav", "gritos": 0, "reacoes": 0,
                     "unidades": 0, "base_db": -20.0,
                 }):
                doc = pool.run(ctx)
        base_ids = [(c["id"], c["origem"], round(c["score"], 4), c["moment"]["start"], c["moment"]["end"]) for c in base["candidates"]]
        doc_ids = [(c["id"], c["origem"], round(c["score"], 4), c["moment"]["start"], c["moment"]["end"]) for c in doc["candidates"]]
        self.assertEqual(doc_ids, base_ids)
        self.assertEqual(spy.call_args.kwargs.get("signals"), {})  # ativo, sem marks: falsy p/ heurística
        s = doc["metrics"]["sinais"]
        self.assertTrue(s["ativado"])
        self.assertFalse(s["sinal_influenciou_candidatos"])
        self.assertEqual(s["units_com_reacao"], 0)
        self.assertEqual(s["n_reacao_topN"], 0)
        self.assertEqual(s["excitacao_media_topN"], 0.0)
        self.assertEqual(s["candidatos_heuristicos_com_reacao"], 0)
        self.assertTrue(all(c.get("sinais", {}).get("medido") is True for c in doc["candidates"]))
        self.assertTrue(all(not c.get("sinais", {}).get("tem_reacao") for c in doc["candidates"]))



class PoolSignalsPhase3Tests(unittest.TestCase):
    def _idx(self):
        return UnitIndex.from_doc(replay.load()["units"])

    def _item(self, idx, ks, *, score=0.8, origem="heuristico", hook="hook limpo", pregate=None, code_risks=None):
        us = idx.units
        m = {
            "u_start": us[ks[0]].uid,
            "u_end": us[ks[-1]].uid,
            "start": us[ks[0]].start,
            "end": us[ks[-1]].end,
            "hook": hook,
            "parts": [{"role": "clip", "u_start": us[ks[0]].uid, "u_end": us[ks[-1]].uid}],
        }
        return {
            "origem": origem,
            "moment": m,
            "retention": {"score": score},
            "code_risks": code_risks or [],
            "pregate": pregate or {"anotacoes": [], "acoes": []},
            "variantes": [],
            "_set": set(ks),
        }

    def test_fuse_default_sem_flag_nao_muda(self):
        idx = self._idx()
        a = self._item(idx, [0, 1, 2], score=0.8)
        b = self._item(idx, [1, 2, 3], score=0.8)
        marks = {idx.units[3].uid: {"excitacao": 0.9, "reacao": True, "grito": False}}
        kept_off, _ = pool.fuse(idx, [a, b], sig_marks=marks, usar_no_pool=False)
        self.assertEqual(kept_off[0]["moment"]["u_start"], a["moment"]["u_start"])

    def test_fuse_tiebreak_por_reacao_quando_flag_ligada(self):
        idx = self._idx()
        # a=[0,1,2], b=[1,2,3] sobrepõem >=50%. Retenção igual (empate técnico).
        a = self._item(idx, [0, 1, 2], score=0.8)
        b = self._item(idx, [1, 2, 3], score=0.8)
        marks = {idx.units[k].uid: {"excitacao": 0.0, "reacao": False, "grito": False} for k in range(10)}
        marks[idx.units[3].uid] = {"excitacao": 0.9, "reacao": True, "grito": False}

        kept_off, _ = pool.fuse(idx, [self._item(idx, [0, 1, 2], score=0.8), self._item(idx, [1, 2, 3], score=0.8)],
                                sig_marks=marks, usar_no_pool=False)
        self.assertEqual(kept_off[0]["moment"]["u_start"], a["moment"]["u_start"])

        kept_on, _ = pool.fuse(idx, [self._item(idx, [0, 1, 2], score=0.8), self._item(idx, [1, 2, 3], score=0.8)],
                               sig_marks=marks, usar_no_pool=True)
        self.assertEqual(kept_on[0]["moment"]["u_start"], b["moment"]["u_start"])
        self.assertEqual(len(kept_on), 1)
        self.assertEqual(kept_on[0]["variantes"][0]["u_start"], a["moment"]["u_start"])

    def test_fuse_reacao_nao_domina_retencao(self):
        idx = self._idx()
        a = self._item(idx, [0, 1, 2], score=0.9)
        b = self._item(idx, [1, 2, 3], score=0.5)
        marks = {idx.units[k].uid: {"excitacao": 0.0, "reacao": False, "grito": False} for k in range(10)}
        marks[idx.units[3].uid] = {"excitacao": 1.0, "reacao": True, "grito": True}
        kept, _ = pool.fuse(idx, [a, b], sig_marks=marks, usar_no_pool=True)
        self.assertEqual(kept[0]["moment"]["u_start"], a["moment"]["u_start"])

    def test_fuse_reacao_sem_contexto_nao_ganha_prioridade(self):
        idx = self._idx()
        a = self._item(idx, [0, 1, 2], score=0.8)
        b = self._item(idx, [1, 2, 3], score=0.8,
                       pregate={"anotacoes": [{"code": "pronome_sem_dono", "detalhe": "he sem dono"}], "acoes": []})
        marks = {idx.units[k].uid: {"excitacao": 0.0, "reacao": False, "grito": False} for k in range(10)}
        marks[idx.units[3].uid] = {"excitacao": 1.0, "reacao": True, "grito": False}
        kept, _ = pool.fuse(idx, [a, b], sig_marks=marks, usar_no_pool=True)
        self.assertEqual(kept[0]["moment"]["u_start"], a["moment"]["u_start"])

    def test_fuse_reacao_com_contexto_ganha_desempate(self):
        idx = self._idx()
        a = self._item(idx, [0, 1, 2], score=0.8)
        b = self._item(idx, [1, 2, 3], score=0.8)
        marks = {idx.units[k].uid: {"excitacao": 0.0, "reacao": False, "grito": False} for k in range(10)}
        marks[idx.units[3].uid] = {"excitacao": 0.9, "reacao": True, "grito": False}
        kept, _ = pool.fuse(idx, [a, b], sig_marks=marks, usar_no_pool=True)
        self.assertEqual(kept[0]["moment"]["u_start"], b["moment"]["u_start"])

    def test_reacao_sem_contexto_bloqueia_por_code_risk(self):
        idx = self._idx()
        a = self._item(idx, [0, 1, 2], score=0.8)
        b = self._item(idx, [1, 2, 3], score=0.8,
                       code_risks=[{"code": "pronome_sem_referente", "detail": "sem dono", "source": "codigo"}])
        marks = {idx.units[k].uid: {"excitacao": 0.0, "reacao": False, "grito": False} for k in range(10)}
        marks[idx.units[3].uid] = {"excitacao": 0.9, "reacao": True, "grito": False}
        kept, _ = pool.fuse(idx, [a, b], sig_marks=marks, usar_no_pool=True)
        self.assertEqual(kept[0]["moment"]["u_start"], a["moment"]["u_start"])


class PoolSignalsPhase4Tests(unittest.TestCase):
    def test_hook_context_ok_detecta_pronome_sem_dono(self):
        it = {"moment": {"hook": "He said it"}, "pregate": {"anotacoes": [{"code": "pronome_sem_dono"}]}, "code_risks": []}
        self.assertFalse(pool._hook_context_ok(it))

    def test_hook_context_ok_detecta_referente_ambiguo_por_risco(self):
        it = {"moment": {"hook": "They said it"}, "pregate": {"anotacoes": []}, "code_risks": [{"code": "referente_ambiguo"}]}
        self.assertFalse(pool._hook_context_ok(it))

    def test_hook_context_ok_passagem_limpa(self):
        it = {"moment": {"hook": "Caleb said it"}, "pregate": {"anotacoes": []}, "code_risks": []}
        self.assertTrue(pool._hook_context_ok(it))

    def test_hook_context_ok_bloqueia_hook_vazio(self):
        it = {"moment": {"hook": ""}, "pregate": {"anotacoes": []}, "code_risks": []}
        self.assertFalse(pool._hook_context_ok(it))

    def test_hook_context_ok_bloqueia_pregate_descartado(self):
        it = {"moment": {"hook": "Hook limpo"}, "pregate": {"estado": "descartado", "motivo": "anuncio_inteiro", "acoes": []}, "code_risks": [{"code": "nao_renderizavel", "detail": "pré-portão: anuncio_inteiro", "source": "codigo"}]}
        self.assertFalse(pool._hook_context_ok(it))

    def test_observabilidade_conta_reacao_sem_contexto(self):
        cands = [
            {"origem": "heuristico", "moment": {"category": "reacao", "hook": "He did it"}, "pregate": {"anotacoes": [{"code": "pronome_sem_dono"}]}, "code_risks": [],
             "sinais": {"medido": True, "tem_reacao": True, "excitacao_max": 0.9, "n_reacao": 2, "n_grito": 0, "contexto_ok": False, "reacao_sem_contexto": True}},
            {"origem": "heuristico", "moment": {"category": "reacao", "hook": "Caleb did it"}, "pregate": {"anotacoes": []}, "code_risks": [],
             "sinais": {"medido": True, "tem_reacao": True, "excitacao_max": 0.8, "n_reacao": 1, "n_grito": 0, "contexto_ok": True, "reacao_sem_contexto": False}},
        ]
        marks = {"u1": {"reacao": True}}
        obs = pool._signal_observability(cands, marks)
        self.assertEqual(obs["reacao_sem_contexto_total"], 1)
        self.assertEqual(obs["reacao_sem_contexto_topN"], 1)
        self.assertEqual(obs["elegiveis_tiebreak"], 1)
        self.assertEqual(obs["falso_positivo_ruido"]["reacao_sem_contexto"], 1)
        self.assertEqual(obs["falso_positivo_ruido"]["total_com_reacao"], 2)
        self.assertAlmostEqual(obs["falso_positivo_ruido"]["taxa"], 0.5)

    def test_falso_positivo_taxa_none_quando_sem_reacao(self):
        cands = [{"origem": "heuristico", "moment": {}, "pregate": {"anotacoes": []}, "code_risks": [],
                  "sinais": {"medido": True, "tem_reacao": False, "excitacao_max": 0.0, "n_reacao": 0, "n_grito": 0, "contexto_ok": True, "reacao_sem_contexto": False}}]
        obs = pool._signal_observability(cands, {"u1": {"reacao": False}})
        self.assertEqual(obs["falso_positivo_ruido"]["total_com_reacao"], 0)
        self.assertEqual(obs["falso_positivo_ruido"]["reacao_sem_contexto"], 0)
        self.assertIsNone(obs["falso_positivo_ruido"]["taxa"])

    def test_run_marca_usar_no_pool_nas_metricas(self):
        signals_doc = {
            "schema": "signals/1", "baseline": {"base_db": -20.0},
            "unidades": {"u0000": {"excitacao": 1.0, "reacao": True, "grito": False}},
            "resumo": {"n_grito": 0, "n_reacao": 1, "n_unidades": 1},
        }
        doc, _ = _rodar(signals_doc=signals_doc, signals_cfg={"ativado": True, "usar_no_pool": True})
        self.assertTrue(doc["metrics"]["sinais"]["usar_no_pool"])
        self.assertTrue(doc["metrics"]["sinais"]["ordenacao_por_reacao"])

    def test_run_default_sem_usar_no_pool(self):
        doc, _ = _rodar()
        self.assertFalse(doc["metrics"]["sinais"]["usar_no_pool"])
        self.assertFalse(doc["metrics"]["sinais"]["ordenacao_por_reacao"])

    def test_run_com_sinais_ativos_anota_contexto_por_candidato(self):
        fx = replay.load()
        with tempfile.TemporaryDirectory(prefix="pool-signals-") as td:
            c = replay._campaign(Path(td), fx)
            idx = UnitIndex.from_doc(fx["units"])
            unidades = {u.uid: {"excitacao": 0.7, "reacao": True, "grito": False, "pico_db": 6.0, "zcr": 0.1, "n_picos": 2, "rms_db": -18.0} for u in idx.units}
            signals_doc = {"schema": "signals/1", "baseline": {"base_db": -20.0}, "unidades": unidades,
                           "resumo": {"n_grito": 0, "n_reacao": len(unidades), "n_unidades": len(unidades)}}
            graph = runner.load_graph()
            params = {**replay._params(graph, "pool", c), "_chapters": [{"title": "tudo", "start": 0.0, "end": 1484.0}]}
            ctx = Ctx(c, idx, "replay", replay.EPISODE, _SemRede(), replay._catalog({"llm": {("x", MODELO): 1}}), router.load_routing(), params, inputs={"episode_map": fx["episode_map"]}, run_dir=None)
            cfg = {"ativado": True, "usar_no_pool": True}
            with mock.patch.object(heuristic, "find_moments", wraps=heuristic.find_moments), \
                 mock.patch("factories.moments.signals.load", return_value=signals_doc), \
                 mock.patch("factories.moments.signals.config", return_value=cfg), \
                 mock.patch("factories.moments.signals.marks", return_value=unidades), \
                 mock.patch("factories.moments.signals.describe", return_value={
                     "ativado": True, "wav": "audio/episodio.wav", "gritos": 0, "reacoes": len(unidades), "unidades": len(unidades), "base_db": -20.0,
                 }):
                doc = pool.run(ctx)
        sinais = [c["sinais"] for c in doc["candidates"] if c.get("sinais")]
        self.assertTrue(sinais)
        self.assertTrue(all("contexto_ok" in s for s in sinais))
        self.assertTrue(all("reacao_sem_contexto" in s for s in sinais))
        m = doc["metrics"]["sinais"]
        self.assertIn("falso_positivo_ruido", m)
        self.assertIn("elegiveis_tiebreak", m)
        self.assertIsInstance(m["falso_positivo_ruido"]["taxa"], float)


class SignalsProfileTests(unittest.TestCase):
    def test_default_sem_perfil_igual_antes(self):
        from factories.moments import signals
        with mock.patch("core.campaign_cfg.load", return_value={}):
            cfg = signals.config(object())
        self.assertFalse(cfg["ativado"])
        self.assertEqual(cfg["gs_db"], 9.0)
        self.assertEqual(cfg["rc_db"], 5.0)
        self.assertNotIn("perfil", cfg)

    def test_perfil_stream_aplica_preset_conservador(self):
        from factories.moments import signals
        with mock.patch("core.campaign_cfg.load", return_value={"sinais": {"ativado": True, "perfil": "stream"}}):
            cfg = signals.config(object())
        self.assertTrue(cfg["ativado"])
        self.assertEqual(cfg["perfil"], "stream")
        self.assertEqual(cfg["gs_db"], 10.0)
        self.assertEqual(cfg["rc_db"], 6.0)
        self.assertEqual(cfg["gz_pct"], 85.0)
        self.assertEqual(cfg["peso_reacao"], 2.0)

    def test_campanha_explicita_vence_perfil(self):
        from factories.moments import signals
        with mock.patch("core.campaign_cfg.load", return_value={"sinais": {"perfil": "stream", "gs_db": 12.0, "peso_reacao": 1.5}}):
            cfg = signals.config(object())
        self.assertEqual(cfg["gs_db"], 12.0)
        self.assertEqual(cfg["rc_db"], 6.0)
        self.assertEqual(cfg["peso_reacao"], 1.5)

    def test_perfil_desconhecido_ignorado(self):
        from factories.moments import signals
        with mock.patch("core.campaign_cfg.load", return_value={"sinais": {"perfil": "inexistente", "ativado": True}}):
            cfg = signals.config(object())
        self.assertTrue(cfg["ativado"])
        self.assertEqual(cfg["gs_db"], 9.0)
        self.assertEqual(cfg["rc_db"], 5.0)

    def test_podcast_preset_nao_muda_defaults(self):
        from factories.moments import signals
        with mock.patch("core.campaign_cfg.load", return_value={"sinais": {"perfil": "podcast"}}):
            cfg = signals.config(object())
        self.assertFalse(cfg["ativado"])
        self.assertEqual(cfg["gs_db"], 9.0)
        self.assertEqual(cfg["rc_db"], 5.0)

    def test_shorts_preset_conservador(self):
        from factories.moments import signals
        with mock.patch("core.campaign_cfg.load", return_value={"sinais": {"perfil": "shorts"}}):
            cfg = signals.config(object())
        self.assertFalse(cfg["ativado"])
        self.assertEqual(cfg["gs_db"], 9.0)
        self.assertEqual(cfg["peso_reacao"], 2.5)

    def test_sinais_nao_dict_fallback(self):
        from factories.moments import signals
        with mock.patch("core.campaign_cfg.load", return_value={"sinais": "ruim"}):
            cfg = signals.config(object())
        self.assertFalse(cfg["ativado"])
        self.assertEqual(cfg["gs_db"], 9.0)


if __name__ == "__main__":
    unittest.main()
