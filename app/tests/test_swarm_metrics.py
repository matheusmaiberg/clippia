"""Golden de `swarm metrics` (Fase 0.3): o run 20261206-012102 reproduz EVIDENCIAS §E2–E3 com tolerância 0.

A fixture `golden/swarm_benavidez/metrics_run/` é uma cópia REDUZIDA (27 KB) das fases daquele
run: só os campos que `metrics.compute` lê. Unidades, capítulos e pessoas vêm das fixtures do
replay (mesmo episódio). Se este teste quebrar, o cálculo das métricas mudou — atualize o golden
só de propósito (PRD §8).
"""
from __future__ import annotations

import json
import sys
import types
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.contracts import UnitIndex  # noqa: E402
from core.schemas import SCHEMA_SWARM_METRICS  # noqa: E402
from factories.agents.swarm.agentes import metrics  # noqa: E402

GOLDEN = Path(__file__).resolve().parent / "golden" / "swarm_benavidez"
RUN = GOLDEN / "metrics_run"


class MetricsGoldenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        units = json.loads((GOLDEN / "units.json").read_text(encoding="utf-8"))
        cls.idx = UnitIndex.from_doc(units)
        fake_campaign = types.SimpleNamespace(transcricao=GOLDEN, interno=GOLDEN)
        cls.chapters = metrics.load_chapters(fake_campaign, 1484.0)
        cls.doc = metrics.compute(RUN, cls.idx, cls.chapters, None)

    def test_schema(self):
        self.assertEqual(self.doc["schema"], SCHEMA_SWARM_METRICS)
        self.assertEqual(self.doc["episode_units_sha1"], "46dd2d43b3c70d85b6ac9445936e81f6c2c5ac83")

    def test_capitulos_do_youtube(self):
        self.assertEqual(len(self.chapters), 20)
        self.assertEqual(self.chapters[0], {"title": "Intro", "start": 0.0, "end": 53.0})
        self.assertEqual(self.chapters[-1]["end"], 1484.0)

    def test_e2_funil_do_finder(self):
        m = self.doc["funnel"]["moment_finder"]
        self.assertEqual(m["recebidos"], 30)
        self.assertEqual(m["validos"], 14)
        self.assertEqual(m["pct_validos"], 0.467)
        self.assertEqual(m["descartes"], {"overlay_invalido": 2, "montados": 15, "faixa_excluida": 1,
                                          "hook_longo": 5, "invalidos": 10, "duracao": 6})
        self.assertEqual(m["clusters"], 18)
        self.assertEqual(m["votes"], {"0": 7, "1": 8, "2": 3})
        self.assertEqual(m["pregate"], {"limpos": 11, "consertados": 2, "anotados": 5})
        self.assertEqual((m["speech_s"], m["per_10min"]), (1220.3, 8.85))
        self.assertEqual((m["only_heuristic"], m["pct_only_heuristic"]), (7, 0.389))
        self.assertEqual([round(d) for d in m["durs"]], [25, 26, 26, 26, 26, 26, 27, 32, 32, 32, 32, 34, 35, 37, 38, 50, 54, 55])

    def test_metrics_removidos(self):
        m = self.doc["funnel"]["moment_finder"]
        self.assertIn("removidos", m)
        self.assertIn("janelas_falhas", m)

    def test_e3_critic_e_riscos(self):
        c = self.doc["funnel"]["critic"]
        self.assertEqual(c["candidates"], 18)
        self.assertEqual(c["verdicts"], {"aprovado": 2, "ajustar": 16, "rejeitado": 0})
        self.assertEqual(c["adjust_struct"], 14)
        self.assertEqual(c["code_risks"], {"pronome_sem_referente": 8, "referente_ambiguo": 3, "abertura_host_cta": 1})
        self.assertEqual(c["regra_dura"]["veredito_rebaixado_pelo_codigo"], 1)

    def test_e3_cobertura(self):
        cov = self.doc["coverage"]
        self.assertEqual(cov["total_s"], 1484.0)
        self.assertEqual(cov["union_s"], 765.6)
        self.assertEqual(cov["pct_union"], 0.516)
        self.assertEqual(cov["sum_durations_s"], 613)
        self.assertEqual(cov["chapters_total"], 20)
        self.assertEqual(cov["chapters_with_candidate"], 11)
        self.assertEqual(cov["chapters_useful"], 16)
        self.assertEqual(cov["chapters_useful_with_candidate"], 11)
        self.assertEqual(cov["pct_chapters"], 0.55)
        self.assertEqual(cov["pct_chapters_useful"], 0.688)

    def test_fases_a_jusante(self):
        f = self.doc["funnel"]
        self.assertEqual(f["fit"], {"n_entrada": 16, "n_saida": 16})
        self.assertEqual(f["creator"], {"n_candidatos": 16, "n_pacotes_completos": 13, "n_rascunhos_ok": 3})
        self.assertEqual(f["compliance_check"], {"n_candidatos": 16})
        self.assertEqual(f["rules_reviewer"]["n"], 13)

    def test_diversidade(self):
        d = self.doc["diversity"]
        self.assertEqual(d["D"], 0.773)
        self.assertEqual(d["H_cap"], 0.765)
        self.assertEqual(d["people"], 15)
        self.assertEqual(d["hook_types_n"], 4)
        self.assertEqual(d["dur_bands_ok"], 1)

    def test_exec_de_run_antigo_e_desconhecido_mas_cache_deduzido(self):
        e = self.doc["exec"]
        self.assertEqual(e["moment_finder"], {"exec": "desconhecido", "net_requests": 0, "cache_hits": 3,
                                              "wall_s_real": 0.9, "wall_s_origin": 0.0, "origin": "metrics_run"})
        self.assertEqual(e["episode_map"]["exec"], "desconhecido")

    def test_report_mostra_os_numeros(self):
        md = metrics.report_md(self.doc)
        self.assertIn("14/30 (46.7%)", md)
        self.assertIn("11/20", md)
        self.assertIn("D = **0.77**", md)


class MetricsHelpersTests(unittest.TestCase):
    def test_merge_une_intervalos_encostados(self):
        self.assertEqual(metrics._merge([(10, 20), (20, 30), (31, 40)]), [[10, 30], [31, 40]])

    def test_entropy(self):
        self.assertEqual(metrics._entropy([1, 1, 1, 1]), 1.0)
        self.assertEqual(metrics._entropy([4]), 0.0)

    def test_hook_type(self):
        self.assertEqual(metrics._hook_type({"hook": "50 million dollars"}), "numero")
        self.assertEqual(metrics._hook_type({"hook": "Why not?"}), "pergunta")
        self.assertEqual(metrics._hook_type({"hook": "I was scared of nobody"}), "confissao")
        self.assertEqual(metrics._hook_type({"hook": "blah blah"}), "outro")


if __name__ == "__main__":
    unittest.main()
