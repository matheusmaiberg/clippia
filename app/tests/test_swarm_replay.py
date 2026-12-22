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

from core.paths import ASSETS_ROOT  # noqa: E402
from factories.agents.swarm import replay  # noqa: E402


class ReplayGoldenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = replay.run()

    def test_fixture_existe_e_cabe_no_orcamento_de_400_kb(self):
        total = sum(p.stat().st_size for p in replay.GOLDEN_DIR.rglob("*.json"))
        self.assertTrue(replay.GOLDEN_DIR.is_dir())
        self.assertLess(total, 400 * 1024, f"fixtures do replay com {total / 1024:.0f} KB")

    # O funil lê a biblioteca legada de assets (content/assets), que é dado local não versionado:
    # sem ela, um lote da nota não casa e o golden diverge. Em checkout limpo (CI) o teste é pulado.
    @unittest.skipUnless(ASSETS_ROOT.is_dir(), "assets locais ausentes (content/assets)")
    def test_replay_funnel_golden(self):
        d = self.doc
        self.assertEqual(d["schema"], replay.SCHEMA)
        self.assertEqual(d["requests"], 0)
        self.assertEqual(d["units"], 399)
        p = d["pool"]
        # F2/F3: pool por código (15 fichas + 8 do heurístico) + 1 chamada de fixture por lacuna (c06, c12).
        # Era 23 listados/18 fundidos: a guarda de spoiler (RF7) põe 1 ficha contígua (sem fit) e o funil lista +1.
        self.assertEqual(p["por_origem"], {"ficha": 15, "heuristico": 7, "lacuna_llm": 1})   # era heuristico 8: guarda de spoiler textual (elicitação passo 1) funde 1 a mais
        self.assertEqual((p["gerados"], p["listados"], p["fundidos"], p["removidos"]), (41, 23, 18, 0))
        self.assertEqual(d["lacunas"], ["c06", "c12"])
        self.assertEqual(d["chamadas_fixture"], 12)           # 1 mapa + 6 janelas de fichas + 2 lacunas + 3 lotes de nota
        self.assertEqual((d["episode_map"]["mapa"], d["episode_map"]["chamadas_fichas"], d["episode_map"]["janelas_falhas"]), (1, 6, 0))
        self.assertEqual(d["nota"]["chamadas"], 3)
        self.assertEqual((d["nota"]["com_nota"], d["nota"]["sem_nota_ia"]), (21, 2))   # era (15, 9): com o funil em 23, batching/ids casam quase todas as reviews congeladas
        # ordem final NÃO é nota desc global: camadas gate > duracao_fora (RF6) > nota/nulos; o resumo do replay só traz (id, nota)
        self.assertEqual(len(d["nota"]["ordem"]), 23)
        self.assertEqual({i for i, _ in d["nota"]["ordem"]}, set(d["ids"]))
        self.assertEqual(d["lacunas_sem_ia"], [])
        self.assertGreaterEqual(p["capitulos_cobertos"], 17)
        self.assertEqual(len(d["ids"]), len(set(d["ids"])))

    def test_replay_miss_e_erro_alto_nunca_rede(self):
        from core.llm_client import LLMResult  # noqa: F401
        client = replay.ReplayClient({}, {})
        with self.assertRaises(replay.ReplayMiss):
            client.complete_chain(["modelo/x:free"], prompt_id="moment_finder_v4")

    def test_report_mostra_os_numeros(self):
        md = replay.report_md(self.doc)
        self.assertIn("momentos listados: 23", md)
        self.assertIn("lacunas: 2", md)
        self.assertIn("nota: 3 chamadas", md)


if __name__ == "__main__":
    unittest.main()
