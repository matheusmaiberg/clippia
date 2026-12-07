"""Testes de T2.1: pool_seed (determinístico, 0 requisição)."""
from __future__ import annotations

import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.contracts import UnitIndex, Unit, make_moment
from core.paths import Campaign
from factories.agents.swarm.agentes import pool_seed  # noqa: E402


def _make_units(words_text):
    units = []
    t = 0.0
    for k, w in enumerate(words_text):
        dur = 2.0
        units.append(Unit(uid=f"u{k:04d}", w0=k, w1=k, start=t, end=t + dur, text=w))
        t += dur
    return units


class PoolSeedUnitTests(unittest.TestCase):
    def test_nao_sobrepostas_e_tem_ch_id(self):
        units = _make_units([
            "A", "B", "C", "D", "E", "F", "G", "H", "I", "J",
            "K", "L", "M", "N", "O", "P", "Q", "R", "S", "T",
        ])
        idx = UnitIndex(units)
        mp = {"chapters": [
            {"u_start": "u0000", "u_end": "u0009", "title": "Capítulo 1"},
            {"u_start": "u0010", "u_end": "u0019", "title": "Capítulo 2"},
        ]}
        ctx = types.SimpleNamespace(
            c=None, idx=idx, params={}, inputs={"episode_map": mp},
            episode="ep", words=lambda: [],
        )
        momentos = [
            make_moment(idx, "m1", 1, "u0000", "u0003", 10.0, "hook", "reason"),
            make_moment(idx, "m2", 2, "u0002", "u0005", 9.0, "hook", "reason"),  # sobrepoe a primeira (u0002-u0003)
            make_moment(idx, "m3", 3, "u0010", "u0013", 8.0, "hook", "reason"),
            make_moment(idx, "m4", 4, "u0015", "u0018", 7.0, "hook", "reason"),
        ]
        fake_gate = types.SimpleNamespace(process=lambda m, w: (m, {"estado": "limpo"}))
        with mock.patch.object(pool_seed.evidence, "exclude_ranges", return_value=[]), \
             mock.patch.object(pool_seed.heuristic, "find_moments", return_value=momentos), \
             mock.patch.object(pool_seed.pregate, "Gate", return_value=fake_gate), \
             mock.patch.object(pool_seed.retention, "retention",
                               return_value={"score": 0.8}), \
             mock.patch.object(pool_seed.evidence, "heat_levels", return_value=[]):
            res = pool_seed.run(ctx)
        ids = [s["id"] for s in res["seeds"]]
        self.assertEqual(len(ids), len(set(ids)))  # ids unicos
        # nao sobrepostas: u0000-u0003 e u0010-u0013 e u0015-u0018 (u0002-u0005 sobrepoe u0000-u0003 e fica fora)
        urs = [(s["u_start"], s["u_end"]) for s in res["seeds"]]
        self.assertIn(("u0000", "u0003"), urs)
        self.assertIn(("u0010", "u0013"), urs)
        self.assertIn(("u0015", "u0018"), urs)
        self.assertNotIn(("u0002", "u0005"), urs)  # sobrepoe u0000-u0003 em u0002-u0003
        # ch_id preenchido
        for s in res["seeds"]:
            self.assertIsNotNone(s["ch_id"])
            self.assertTrue(s["ch_id"].startswith("c"))
        self.assertEqual(res["schema"], "seed/1")

    def test_schema_valido(self):
        units = _make_units(["x"] * 30)
        idx = UnitIndex(units)
        mp = {"chapters": [{"u_start": "u0000", "u_end": "u0029", "title": "C"}]}
        ctx = types.SimpleNamespace(
            c=None, idx=idx, params={}, inputs={"episode_map": mp},
            episode="ep", words=lambda: [],
        )
        momentos = [make_moment(idx, "m1", 1, "u0000", "u0005", 10.0, "hook", "reason")]
        fake_gate = types.SimpleNamespace(process=lambda m, w: (m, {"estado": "limpo"}))
        with mock.patch.object(pool_seed.evidence, "exclude_ranges", return_value=[]), \
             mock.patch.object(pool_seed.heuristic, "find_moments", return_value=momentos), \
             mock.patch.object(pool_seed.pregate, "Gate", return_value=fake_gate), \
             mock.patch.object(pool_seed.retention, "retention",
                               return_value={"score": 0.8}), \
             mock.patch.object(pool_seed.evidence, "heat_levels", return_value=[]):
            res = pool_seed.run(ctx)
        self.assertEqual(res["schema"], "seed/1")
        self.assertEqual(res["version"], "1")
        self.assertEqual(len(res["seeds"]), 1)
        s = res["seeds"][0]
        for k in ("id", "ch_id", "u_start", "u_end", "start", "end", "dur", "score", "heat",
                  "retention", "hook", "reason", "category"):
            self.assertIn(k, s)


if __name__ == "__main__":
    unittest.main()
