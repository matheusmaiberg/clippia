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


if __name__ == "__main__":
    unittest.main()
