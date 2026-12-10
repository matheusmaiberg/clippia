"""Testes de T2.2: candidate_pool (LLM por janela de capítulo, paralelo)."""
from __future__ import annotations

import json
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.contracts import UnitIndex, Unit, make_moment
from factories.agents.swarm.agentes import candidate_pool  # noqa: E402


def _make_units(words_text):
    units = []
    t = 0.0
    for k, w in enumerate(words_text):
        dur = 2.0
        units.append(Unit(uid=f"u{k:04d}", w0=k, w1=k, start=t, end=t + dur, text=w))
        t += dur
    return units


def _fake_moment(idx, u_start, u_end, score=1.0, parts=None):
    m = {"parts": parts or [{"role": "clip", "u_start": u_start, "u_end": u_end}],
         "hook": "gancho forte", "title": "Titulo honesto", "reason": "por que funciona",
         "category": "historia", "sense_check": "sentido mantido", "overlay": ["LINHA 1", "LINHA 2"]}
    if not parts:
        i, j = idx.span(u_start, u_end)
        m["u_start"], m["u_end"] = u_start, u_end
        m["start"], m["end"] = idx.units[i].start, idx.units[j].end
        m["dur"] = round(idx.units[j].end - idx.units[i].start, 3)
        m["score"] = score
    return m


class CandidatePoolUnitTests(unittest.TestCase):
    def test_gera_candidatos_por_janela(self):
        units = _make_units([f"palavra {k}" for k in range(60)])
        idx = UnitIndex(units)
        caps = [{"u_start": "u0000", "u_end": "u0029", "title": "Cap 1"},
                {"u_start": "u0030", "u_end": "u0059", "title": "Cap 2"}]
        mp = {"chapters": caps, "stories": [], "people": [], "brands": [], "tone": ""}

        def fake_ask(capability, prompt_id, user, validate, models=None, T_MIN="0", task=""):
            n = len(models) if models else 1
            # devolve 1 momento por janela
            res = types.SimpleNamespace(data={"moments": [
                _fake_moment(idx, "u0000", "u0003"),
            ]})
            return res

        ctx = types.SimpleNamespace(
            c=None, idx=idx, params={}, inputs={"episode_map": mp},
            episode="ep", ranked=lambda cap, exclude=(): ["modelo1", "modelo2", "modelo3"],
            ask=fake_ask,
        )
        with mock.patch.object(candidate_pool.mllm, "ingest", return_value=(
            [_fake_moment(idx, "u0000", "u0003"), _fake_moment(idx, "u0030", "u0033")],
            {"recebidos": 2, "montados": 0})):
            res = candidate_pool.run(ctx)
        self.assertEqual(res["schema"], "candidate_pool/1")
        self.assertGreaterEqual(len(res["candidates"]), 1)
        for c in res["candidates"]:
            self.assertIn("ch_id", c)
            self.assertIn("janela", c)
            self.assertIn("id", c)
        self.assertGreaterEqual(res["metrics"]["janelas"], 2)  # pelo menos 2 capitulos

    def test_janela_vazia_nao_gera_requisicao(self):
        units = _make_units(["x"] * 10)
        idx = UnitIndex(units)
        caps = [{"u_start": "u0000", "u_end": "u0009", "title": "Cap 1"}]
        mp = {"chapters": caps, "stories": [], "people": [], "brands": [], "tone": ""}
        chamadas = []

        def fake_ask(capability, prompt_id, user, validate, models=None, T_MIN="0", task=""):
            chamadas.append(True)
            return types.SimpleNamespace(data={"moments": [_fake_moment(idx, "u0000", "u0003")]})

        ctx = types.SimpleNamespace(
            c=None, idx=idx, params={}, inputs={"episode_map": mp},
            episode="ep", ranked=lambda cap, exclude=(): ["modelo1"], ask=fake_ask,
        )
        # window_dur muito grande -> 1 janela so
        ctx.params = {"window_dur": 100.0, "window_overlap": 15.0, "top_per_chapter": 5, "second_pass_n": 1}
        res = candidate_pool.run(ctx)
        self.assertEqual(len(chamadas), 1)


GOLDEN = Path(__file__).resolve().parent / "golden" / "swarm_benavidez"


def _boom(*a, **k):
    raise RuntimeError("sem rede")


class _Budget:
    def __init__(self, restam):
        self._r = restam

    def restantes(self):
        return self._r


class CapituloPorUidTests(unittest.TestCase):
    """F0: a faixa do capitulo vem de u_start/u_end (o episode_map real nao tem start/end em segundos)."""

    def test_capitulos_por_uid_nao_viram_episodio_inteiro(self):
        import re
        units = _make_units([f"palavra {k}" for k in range(120)])  # 240 s
        idx = UnitIndex(units)
        caps = [{"u_start": "u0000", "u_end": "u0049", "title": "Cap 1"},    # 0-100 s
                {"u_start": "u0050", "u_end": "u0119", "title": "Cap 2"}]   # 100-240 s
        mp = {"chapters": caps, "stories": [], "people": [], "brands": [], "tone": ""}
        faixas = {0: (0.0, 100.0), 1: (100.0, 240.0)}
        vistos = []

        def ask(capability, prompt_id, user, validate, models=None, T_MIN="0", task=""):
            vistos.append(task)
            raise RuntimeError("sem rede")

        ctx = types.SimpleNamespace(c=None, idx=idx, params={"second_pass_n": 1}, inputs={"episode_map": mp}, episode="ep",
                                    ranked=lambda cap, exclude=(): ["m"], ask=ask)
        res = candidate_pool.run(ctx)
        por_cap = {0: 0, 1: 0}
        for t in vistos:
            m = re.match(r"janela (\d+) \[(\d+)-(\d+)\]", t)
            k, a, b = int(m.group(1)) - 1, float(m.group(2)), float(m.group(3))
            self.assertGreaterEqual(a, faixas[k][0] - 1e-6)
            self.assertLessEqual(b, faixas[k][1] + 1e-6)
            por_cap[k] += 1
        for k, (a, b) in faixas.items():
            self.assertLessEqual(por_cap[k], -(-int(b - a) // 45))
        self.assertEqual(res["metrics"]["capitulos_sem_faixa"], [])

    def test_capitulo_sem_faixa_e_pulado_e_registrado(self):
        idx = UnitIndex(_make_units([f"p {k}" for k in range(40)]))
        mp = {"chapters": [{"title": "Sem faixa"}, {"u_start": "u0000", "u_end": "u0039", "title": "Ok"}]}
        ctx = types.SimpleNamespace(c=None, idx=idx, params={"second_pass_n": 1}, inputs={"episode_map": mp}, episode="ep",
                                    ranked=lambda cap, exclude=(): ["m"], ask=_boom)
        res = candidate_pool.run(ctx)
        self.assertEqual(res["metrics"]["capitulos_sem_faixa"], ["Sem faixa"])

    def test_sem_janela_duplicada(self):
        idx = UnitIndex(_make_units([f"p {k}" for k in range(300)]))
        caps = [{"u_start": "u0000", "u_end": "u0149", "title": f"Cap {k}"} for k in range(10)]
        faixas = []

        def ask(capability, prompt_id, user, validate, models=None, T_MIN="0", task=""):
            faixas.append(task.split(" ", 2)[2])
            raise RuntimeError("x")

        ctx = types.SimpleNamespace(c=None, idx=idx, params={"second_pass_n": 1, "max_first_pass": 100},
                                    inputs={"episode_map": {"chapters": caps}}, episode="ep",
                                    ranked=lambda cap, exclude=(): ["m"], ask=ask)
        res = candidate_pool.run(ctx)
        self.assertEqual(len(faixas), len(set(faixas)))
        self.assertEqual(res["metrics"]["janelas"], len(set(faixas)))

    def test_benavidez_janelas_cobrem_o_episodio(self):
        units = json.loads((GOLDEN / "units.json").read_text(encoding="utf-8"))
        idx = UnitIndex.from_doc(units)
        mp = json.loads((GOLDEN / "episode_map.json").read_text(encoding="utf-8"))
        tasks = []

        def ask(capability, prompt_id, user, validate, models=None, T_MIN="0", task=""):
            tasks.append(task)
            raise RuntimeError("x")

        ctx = types.SimpleNamespace(c=None, idx=idx, params={"second_pass_n": 1, "max_first_pass": 1000},
                                    inputs={"episode_map": mp}, episode="benavidez",
                                    ranked=lambda cap, exclude=(): ["m"], ask=ask)
        res = candidate_pool.run(ctx)
        self.assertLessEqual(res["metrics"]["janelas"], 40)   # antes do conserto: 330
        capitulos = {t.split(" ")[1] for t in tasks}
        self.assertGreaterEqual(len(capitulos), 8)            # antes: 2 faixas


class FalhaNaoDescartaTests(unittest.TestCase):
    def _ctx(self, ask, restam=None, params=None):
        idx = UnitIndex(_make_units([f"p {k}" for k in range(120)]))
        mp = {"chapters": [{"u_start": "u0000", "u_end": "u0119", "title": "Cap"}]}
        client = types.SimpleNamespace(budget=_Budget(restam)) if restam is not None else None
        return types.SimpleNamespace(c=None, idx=idx, params=params or {"second_pass_n": 1}, inputs={"episode_map": mp},
                                     episode="ep", client=client, ranked=lambda cap, exclude=(): ["m"], ask=ask)

    def test_orcamento_insuficiente_para_antes_da_rede(self):
        chamadas = []
        ctx = self._ctx(lambda *a, **k: chamadas.append(1), restam=1)
        with self.assertRaises(SystemExit) as cm:
            candidate_pool.run(ctx)
        self.assertEqual(chamadas, [])
        self.assertIn("previstas", str(cm.exception))
        self.assertIn("restam", str(cm.exception))

    def test_budget_exceeded_nao_vira_lista_vazia(self):
        from core.llm_budget import BudgetExceeded

        def ask(*a, **k):
            raise BudgetExceeded("estourou")

        with self.assertRaises(BudgetExceeded):
            candidate_pool.run(self._ctx(ask))

    def test_falha_total_marca_erro_e_parcial_marca_parcial(self):
        res = candidate_pool.run(self._ctx(_boom))
        self.assertEqual(res["status"], "erro")
        self.assertEqual(res["metrics"]["janelas_falhas"], res["metrics"]["janelas"])

        n = {"i": 0}

        def meio(capability, prompt_id, user, validate, models=None, T_MIN="0", task=""):
            n["i"] += 1
            if n["i"] % 2:
                raise RuntimeError("x")
            return types.SimpleNamespace(data={"moments": []})

        with mock.patch.object(candidate_pool.mllm, "ingest", return_value=([], {})):
            res = candidate_pool.run(self._ctx(meio, params={"second_pass_n": 1}))
        self.assertEqual(res["status"], "parcial")
        self.assertGreaterEqual(res["metrics"]["janelas_falhas"], 1)

    def test_falha_total_sai_com_erro(self):
        from factories.agents.swarm import cli, runner
        self.assertEqual(runner.classificar_fase({"status": "erro", "metrics": {"janelas_falhas": 3}}), ("erro", 3))
        self.assertEqual(runner.classificar_fase({"status": "parcial", "metrics": {"janelas_falhas": 2}}), ("parcial", 2))
        self.assertEqual(runner.classificar_fase({"candidates": []}), ("ok", 0))
        self.assertEqual(cli._codigo_saida({"falha_total": "candidate_pool: 3 janelas", "exit_code": 0}), cli.EXIT_ERROR)
        self.assertEqual(cli._codigo_saida({"falha_total": "", "exit_code": 0}), 0)
        self.assertEqual(cli._codigo_saida({"exit_code": cli.EXIT_HUMAN_GATE}), cli.EXIT_HUMAN_GATE)

    def test_budget_restantes(self):
        import tempfile
        from core.llm_budget import Budget
        with tempfile.TemporaryDirectory() as d:
            b = Budget(Path(d), "c", daily_limit=100, session_limit=10)
            self.assertEqual(b.restantes(), 10)
            b.charge()
            self.assertEqual(b.restantes(), 9)


if __name__ == "__main__":
    unittest.main()
