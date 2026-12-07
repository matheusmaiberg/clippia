"""Golden do replay offline (Fase 0.2): respostas LLM congeladas reproduzem o funil medido em 2026-12-07.

O replay não usa rede nem orçamento: qualquer fixture faltante levanta ReplayMiss. Se este teste
quebrar, o CÓDIGO mudou o funil — atualize o golden só de propósito (PRD §8).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.agents.swarm import replay  # noqa: E402


class ReplayGoldenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = replay.run()

    def test_fixture_existe_e_cabe_no_orcamento_de_400_kb(self):
        total = sum(p.stat().st_size for p in replay.GOLDEN_DIR.rglob("*.json"))
        self.assertTrue(replay.GOLDEN_DIR.is_dir())
        self.assertLess(total, 400 * 1024, f"fixtures do replay com {total / 1024:.0f} KB")

    def test_replay_funnel_golden(self):
        d = self.doc
        self.assertEqual(d["schema"], replay.SCHEMA)
        self.assertEqual(d["requests"], 0)
        self.assertEqual(d["units"], 399)
        # EVIDENCIAS §E4 (03/12/2026): 3 + 3 + 9 = 15 votos válidos
        self.assertEqual(d["votos_validos"], 15)
        self.assertEqual(d["votos_por_modelo"], {
            "nvidia/nemotron-3.5-super-vl:free": 9,
            "nvidia/nemotron-3-ultra-550b-a55b:free": 3,
            "nvidia/nemotron-3.5-lightning:free": 3,
        })
        self.assertEqual([v["validos"] for v in d["voters"]], [9, 3, 3])
        self.assertEqual(d["clusters"], 18)
        self.assertEqual(d["clusters_ids"], [f"k{i:03d}" for i in range(1, 19)])
        # E0: 18 candidatos, 2 aprovados, 16 ajustar, 0 rejeitado
        self.assertEqual(d["critic"], {"candidates": 18, "aprovado": 2, "ajustar": 16, "rejeitado": 0})

    def test_replay_miss_e_erro_alto_nunca_rede(self):
        from core.llm_client import LLMResult  # noqa: F401
        client = replay.ReplayClient({}, {})
        with self.assertRaises(replay.ReplayMiss):
            client.complete_chain(["modelo/x:free"], prompt_id="moment_finder_v3")

    def test_report_mostra_os_numeros(self):
        md = replay.report_md(self.doc)
        self.assertIn("votos válidos: 15", md)
        self.assertIn("18 candidatos", md)


if __name__ == "__main__":
    unittest.main()
