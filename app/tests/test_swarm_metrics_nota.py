"""F11.3 — calibração mensurável da nota (RF20/RF21/RF22): distribuição das notas em `swarm metrics`,
comparação com os rótulos humanos do usuário (`rotulos.jsonl`) e o prompt `nota_v2`.
Teste próprio, ZERO rede, ZERO escrita na campanha.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.contracts import UnitIndex  # noqa: E402
from core import prompt_store  # noqa: E402
from factories.agents.swarm.agentes import metrics  # noqa: E402
from factories.agents.swarm import cli as swarm_cli  # noqa: E402

GOLDEN = Path(__file__).resolve().parent / "golden" / "swarm_benavidez" / "units.json"

# 12 momentos: a nota da IA (m001…m012) e o rótulo humano (RF21) — discordam em m002, m011 e m012.
IA = {"m001": 9.0, "m002": 8.0, "m003": 7.0, "m004": 6.0, "m005": 5.0, "m006": 4.0,
      "m007": 3.0, "m008": 2.0, "m009": 1.0, "m010": 0.5, "m011": 7.5, "m012": 6.5}
HUM = {"m001": 9.0, "m002": 1.0, "m003": 7.0, "m004": 6.0, "m005": 5.0, "m006": 4.0,
       "m007": 3.0, "m008": 2.0, "m009": 1.5, "m010": 0.5, "m011": 2.5, "m012": 9.5}


def _candidates(notas: dict, extra_sem_nota: tuple = ()) -> list[dict]:
    out = [{"id": i, "nota": n, "sem_nota_ia": False, "rank": k + 1} for k, (i, n) in enumerate(notas.items())]
    for i in extra_sem_nota:
        out.append({"id": i, "nota": None, "sem_nota_ia": True})
    return out


def _run(tmp: Path, cands: list[dict]) -> Path:
    """Grava a fase `nota` e a lista final de momentos (a mesma ordem avaliada pelo G11)."""
    run = tmp / "run"
    run.mkdir(exist_ok=True)
    (run / "nota.phase.json").write_text(json.dumps({"data": {"candidates": cands}}), encoding="utf-8")
    momentos = [{"id": c["id"], "rank": i + 1, "u_start": "u0000", "u_end": "u0002",
                  "start": i * 100.0, "end": i * 100.0 + 30.0, "dur": 30.0,
                  "hook": "A clean hook", "flags": {"nota": c.get("nota"), "retencao": 0.5}}
                 for i, c in enumerate(cands)]
    (run / "moments.json").write_text(json.dumps({
        "schema": "moments/1", "episode": "ep1", "moments": momentos,
    }), encoding="utf-8")
    return run


def _spearman_esperado(ia: list[float], hum: list[float]) -> float:
    """Spearman clássico (ranks descendentes, sem empate) — cálculo independente do do código."""
    n = len(ia)
    r_ia = {i: r for r, i in enumerate(sorted(range(n), key=lambda k: -ia[k]), start=1)}
    r_hu = {i: r for r, i in enumerate(sorted(range(n), key=lambda k: -hum[k]), start=1)}
    d2 = sum((r_ia[i] - r_hu[i]) ** 2 for i in range(n))
    return 1 - 6 * d2 / (n * (n * n - 1))


class DistribuicaoNotaTests(unittest.TestCase):
    """RF20 — a distribuição da nota é reportada (é a medição do R3)."""

    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.tmp = Path(self._t.name)
        self.idx = UnitIndex.from_doc(json.loads(GOLDEN.read_text(encoding="utf-8")))
        self.chapters = [{"title": "tudo", "start": 0.0, "end": 1484.0}]

    def tearDown(self):
        self._t.cleanup()

    def test_histograma_media_desvio_mediana_banda_distintas_empates(self):
        notas = {"a": 9.0, "b": 8.0, "c": 7.0, "d": 7.0, "e": 6.0, "f": 5.0, "g": 3.0, "h": 2.0, "i": 1.0, "j": 0.5}
        d = metrics._dist_nota(_candidates(notas))
        self.assertEqual(d["n"], 10)
        self.assertEqual(d["com_nota"], 10)
        self.assertEqual(d["sem_nota"], 0)
        self.assertEqual(d["histograma"], {"0-1": 1, "1-2": 1, "2-3": 1, "3-4": 1, "4-5": 0,
                                           "5-6": 1, "6-7": 1, "7-8": 2, "8-9": 1, "9-10": 1})
        self.assertAlmostEqual(d["media"], 4.85, places=3)
        self.assertAlmostEqual(d["desvio"], 2.881, places=3)      # desvio populacional
        self.assertAlmostEqual(d["mediana"], 5.5, places=3)
        self.assertAlmostEqual(d["pct_banda_6_8_5"], 40.0, places=3)  # 6.0, 7.0, 7.0 e 8.0
        self.assertEqual(d["distintas"], 9)
        self.assertEqual(d["empates"], 1)                         # o 7.0 aparece duas vezes

    def test_nota_10_cai_em_9_10_e_sem_nota_conta(self):
        d = metrics._dist_nota(_candidates({"a": 10.0, "b": 0.0}, extra_sem_nota=("c",)))
        self.assertEqual(d["n"], 3)
        self.assertEqual(d["com_nota"], 2)
        self.assertEqual(d["sem_nota"], 1)
        self.assertEqual(d["histograma"]["9-10"], 1)
        self.assertEqual(d["histograma"]["0-1"], 1)
        self.assertEqual(d["empates"], 0)

    def test_compute_reporta_a_distribuicao(self):
        run = _run(self.tmp, _candidates(IA))
        doc = metrics.compute(run, self.idx, self.chapters, None)
        self.assertIn("nota_dist", doc)
        self.assertEqual(doc["nota_dist"]["n"], 12)
        self.assertEqual(doc["nota_dist"]["com_nota"], 12)
        self.assertEqual(doc["nota_dist"]["histograma"]["9-10"], 1)
        md = metrics.report_md(doc)
        self.assertIn("## Nota", md)
        self.assertIn("média", md)
        self.assertIn("notas distintas", md)
        self.assertIn("empates", md)


class RotulosHumanosTests(unittest.TestCase):
    """RF21 — a nota da IA comparada com os rótulos humanos do usuário."""

    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.tmp = Path(self._t.name)
        self.idx = UnitIndex.from_doc(json.loads(GOLDEN.read_text(encoding="utf-8")))
        self.chapters = [{"title": "tudo", "start": 0.0, "end": 1484.0}]
        self.run = _run(self.tmp, _candidates(IA))
        self.rotulos = [{"id": i, "nota": v, "motivo": "x"} for i, v in HUM.items()]

    def tearDown(self):
        self._t.cleanup()

    def test_mae_top10_e_spearman(self):
        doc = metrics.compute(self.run, self.idx, self.chapters, None, rotulos=self.rotulos)
        r = doc["nota_rotulos"]
        self.assertEqual(r["n_rotulos"], 12)
        self.assertEqual(r["n_comparados"], 12)
        self.assertAlmostEqual(r["mae"], round(sum(abs(IA[i] - HUM[i]) for i in IA) / len(IA), 3), places=3)
        self.assertEqual(r["top10_ia"], list(IA)[:10])              # a ordem final que o G11 avaliou
        self.assertEqual(len(r["top10_rotulo"]), 10)
        self.assertEqual(len(r["top10_comum"]), 8)                 # m009/m010 (IA) e m002/m010 (humano) ficam de fora
        self.assertAlmostEqual(r["top10_acordo"], 0.8, places=3)
        esperado = _spearman_esperado([IA[i] for i in IA], [HUM[i] for i in IA])
        self.assertAlmostEqual(r["spearman"], round(esperado, 3), places=3)

    def test_sem_rotulos_diz_sem_rotulos(self):
        doc = metrics.compute(self.run, self.idx, self.chapters, None)
        r = doc["nota_rotulos"]
        self.assertEqual(r["n_rotulos"], 0)
        self.assertIsNone(r["mae"])
        self.assertIsNone(r["spearman"])
        md = metrics.report_md(doc)
        self.assertIn("calibração: sem rótulos", md)

    def test_id_inexistente_no_run_e_ignorado(self):
        rot = [{"id": "m999", "nota": 5.0}, {"id": "m001", "nota": 9.0}]
        doc = metrics.compute(self.run, self.idx, self.chapters, None, rotulos=rot)
        r = doc["nota_rotulos"]
        self.assertEqual(r["n_rotulos"], 2)
        self.assertEqual(r["n_comparados"], 1)
        self.assertEqual(r["ignorado"], 1)
        self.assertNotIn("m999", r["top10_rotulo"])
        md = metrics.report_md(doc)
        self.assertIn("1 rótulo(s) ignorado(s)", md)

    def test_spearman_precisa_de_3_pares(self):
        rot = [{"id": i, "nota": HUM[i]} for i in ("m001", "m002")]
        doc = metrics.compute(self.run, self.idx, self.chapters, None, rotulos=rot)
        self.assertIsNone(doc["nota_rotulos"]["spearman"])

    def test_linha_malformada_e_ignorada_com_aviso(self):
        p = self.tmp / "rotulos.jsonl"
        p.write_text('{"id": "m001", "nota": 9.0}\n{"id": "m002", "nota": "oito"}\nquebrado\n{"id": "m003", "nota": 7.5}\n',
                     encoding="utf-8")
        rows, avisos = swarm_cli._ler_rotulos(p)
        self.assertEqual([r["id"] for r in rows], ["m001", "m003"])
        self.assertEqual(len(avisos), 2)
        self.assertTrue(any("linha 2" in a for a in avisos))
        self.assertTrue(any("linha 3" in a for a in avisos))

    def test_arquivo_de_rotulos_ausente_nao_quebra(self):
        rows, avisos = swarm_cli._ler_rotulos(self.tmp / "nao_existe.jsonl")
        self.assertEqual(rows, [])
        self.assertEqual(avisos, [])


class PromptNotaV2Tests(unittest.TestCase):
    """RF22 — `nota_v2.md` (nova versão: sha1 novo, cache da nota invalidado).
    Rodada guillaume: `nota_v3.md` é a versão corrente (teto p/ fora-da-banda); v2/v1 intactos."""

    def test_prompt_carrega_a_versao_2_e_e_valido(self):
        p = prompt_store.load("nota")
        self.assertEqual(p.version, 5)                                  # RF10a: nota_v5 (eixos absolutos); v4 intacto no arquivo
        self.assertEqual(p.path.name, "nota_v5.md")
        self.assertEqual(prompt_store.problems(p.path), [])
        self.assertEqual(p.id, "nota")
        self.assertEqual(p.task, "critic_cold_viewer")
        self.assertEqual(p.inputs, ["PERFIL", "CRITERIO_IMAGEM_NEGATIVA", "MEDIDAS"])

    def test_texto_mantem_medidas_e_dur_rule(self):
        p = prompt_store.load("nota")
        self.assertIn("{MEDIDAS}", p.text)
        self.assertIn("{DUR_RULE}", p.text)
        self.assertIn("escala inteira", p.text.lower())

    def test_o_v1_continua_intacto(self):
        import hashlib
        v1 = prompt_store.load("nota", 1)
        # O hash cru depende das quebras de linha do checkout (CRLF no Windows, LF no
        # CI), então normalizamos antes de comparar: o contrato é o TEXTO do v1.
        norm = v1.text.replace("\r\n", "\n")
        self.assertEqual(hashlib.sha1(norm.encode("utf-8")).hexdigest(),
                         "bc162f6fc8238cc7690f6f53eb34ef36c71eb2da")


if __name__ == "__main__":
    unittest.main()
