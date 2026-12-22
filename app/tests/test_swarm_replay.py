"""Golden do replay offline (Fase 0.2): respostas LLM congeladas reproduzem o funil medido em 2026-12-07.

O replay não usa rede nem orçamento: qualquer fixture faltante levanta ReplayMiss. Se este teste
quebrar, o CÓDIGO mudou o funil — atualize o golden só de propósito (PRD §8).
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.paths import ASSETS_ROOT  # noqa: E402
from core import campaign_cfg, prompt_store  # noqa: E402
from factories.agents.swarm import replay  # noqa: E402
from tests.test_swarm_nota import _pool_doc  # noqa: E402
from tests.test_swarm_pool import _rodar, _SemRede  # noqa: E402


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


class BandaCurtaBaselineTests(unittest.TestCase):
    """Passo 0 do PRD swarm-banda-curta-double-coverage: baseline ANTES de qualquer banda curta.

    Com a config atual (default global 25–60s/alvo 60, nenhuma banda declarada), o pool do replay
    (mesmas unidades/mapa congelados, via `_pool_doc`) não gera candidato em 12–25s — nem no pool
    inteiro, nem no top-10. Se isto mudar, a banda default mudou sem declaração (RF1b: default
    byte-idêntico; o funil completo continua guardado por `test_replay_funnel_golden`)."""

    @classmethod
    def setUpClass(cls):
        doc = _pool_doc()
        cls.cands = doc["candidates"]
        cls.listados = doc["metrics"]["listados"]

    def _dur(self, c) -> float:
        return float(c.get("dur", c["moment"].get("dur", c["moment"]["end"] - c["moment"]["start"])))

    def test_baseline_default_sem_candidatos_12_25s(self):
        self.assertEqual(len(self.cands), self.listados)
        self.assertGreater(self.listados, 0)
        faixa = [c for c in self.cands if 12.0 <= self._dur(c) <= 25.0]
        self.assertEqual(len(faixa), 0)                       # baseline: zero curtos em 12–25s
        topo = [c for c in self.cands[:10] if 12.0 <= self._dur(c) <= 25.0]
        self.assertEqual(len(topo), 0)                        # ... e zero no top-10 do pool

    def test_banda_sintetica_12_25_25_gera_candidatos_sem_duracao_fora(self):
        """RF1a (aceite §5.3): campanha sintética com banda (12,25,25) — o pool gera ≥1 candidato 12–25s e
        nenhum candidato DENTRO de [12,25] carrega risco `duracao_fora`. (DUR_RULE da banda é coberto por
        test_swarm_dur_band.)"""
        doc, _c, _i = _rodar(client=_SemRede(), params={"dur_band": [12.0, 25.0, 25.0]})
        cands = doc["candidates"]
        faixa = [c for c in cands if 12.0 <= self._dur(c) <= 25.0]
        self.assertGreaterEqual(len(faixa), 1)
        for c in faixa:
            codes = [r.get("code") if isinstance(r, dict) else r for r in (c.get("code_risks") or [])]
            self.assertNotIn("duracao_fora", codes, c["id"])

    def test_dur_rule_cita_a_banda_declarada(self):
        with tempfile.TemporaryDirectory() as td:
            from core.paths import Campaign
            root = Path(td) / "camp"
            root.mkdir(parents=True)
            (root / "campanha.json").write_text('{"dur_min": 12, "dur_max": 25, "dur_alvo": 25}', encoding="utf-8")
            c = Campaign(root=root)
            self.assertEqual(campaign_cfg.banda_dur(c), (12.0, 25.0, 25.0))
            txt = prompt_store.load("nota").render(c=c)
            self.assertIn("12 a 25 s", txt)
            self.assertNotIn("25 a 60 s", txt)


if __name__ == "__main__":
    unittest.main()
