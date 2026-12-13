"""F11.4 — gate G11: qualidade do top-10 (mede e avisa) e bloco nas métricas.

Fixtures sintéticas, ZERO rede, ZERO escrita na campanha.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core import settings  # noqa: E402
from core.atomicio import write_json  # noqa: E402
from core.contracts import Unit, UnitIndex  # noqa: E402
from core.paths import Campaign  # noqa: E402
from factories.agents.swarm.agentes import metrics, moments_md, topo  # noqa: E402


def _fixture(n: int = 10, textos: list[str] | None = None, duracoes: list[float] | None = None) -> UnitIndex:
    """Uma unidade por momento, bem separada no tempo para a duração ser determinística."""
    units: list[Unit] = []
    for i in range(n):
        texto = (textos[i] if textos else f"Clean hook number {i}")
        dur = (duracoes[i] if duracoes else 30.0)
        start = i * 100.0
        units.append(Unit(f"u{i:04d}", i, i, start, start + dur, texto))
    return UnitIndex(units)


def _health() -> dict:
    """Saúde da transcrição com lacuna classificada (fala perdida MEDIDA), fora das janelas."""
    return {"gaps": [{"tipo": "fala_perdida", "start": 5000.0, "end": 5001.0, "dur": 1.0}],
            "gate": {"janelas": []}}


def _momentos(idx: UnitIndex, n: int = 10) -> list[dict]:
    """Momentos contíguos limpos, em ordem decrescente da nota."""
    out: list[dict] = []
    for i in range(n):
        u = idx.units[i]
        out.append({
            "id": f"m{i + 1:03d}", "rank": i + 1,
            "u_start": u.uid, "u_end": u.uid, "start": u.start, "end": u.end,
            "dur": u.dur, "score": 0.5, "hook": u.text,
            "flags": {"nota": 10.0 - i / 10.0, "retencao": 0.5},
        })
    return out


class TopoTests(unittest.TestCase):
    def test_top10_limpo_passa_10_de_10(self):
        idx = _fixture()
        r = topo.avaliar(_momentos(idx), idx, _health())
        self.assertEqual(r["avaliados"], 10)
        self.assertEqual(r["passaram"], 10)
        self.assertTrue(r["passa"])
        self.assertEqual(r["por_check"], {"gancho_literal": 10, "fala_perdida": 10,
                                          "sem_credito": 10, "duracao": 10})
        self.assertEqual(r["falhas"], [])

    def test_credito_na_janela_falha_sem_credito(self):
        textos = [f"Clean hook number {i}" for i in range(11)]
        textos[0] = "Ryan Serhant ,Sam Schneider"
        textos[10] = "Ryan Serhant ,Sam Schneider"
        idx = _fixture(n=11, textos=textos)
        r = topo.avaliar(_momentos(idx, n=10), idx, _health())
        falha = next(f for f in r["falhas"] if f["id"] == "m001")
        self.assertEqual(falha["checks"], ["sem_credito"])
        self.assertEqual(r["passaram"], 9)

    def test_gancho_fora_da_janela_falha_gancho_literal(self):
        idx = _fixture()
        momentos = _momentos(idx)
        momentos[0]["hook"] = "A hook spoken somewhere else."
        r = topo.avaliar(momentos, idx, _health())
        falha = next(f for f in r["falhas"] if f["id"] == "m001")
        self.assertIn("gancho_literal", falha["checks"])
        self.assertNotIn("duracao", falha["checks"])

    def test_fala_perdida_acima_de_20_por_cento_falha(self):
        idx = _fixture()
        health = {"gaps": [{"tipo": "fala_perdida", "start": 0.0, "end": 10.0, "dur": 10.0}],
                  "gate": {"janelas": [{"start": 0.0, "end": 10.0, "dur": 10.0}]}}
        r = topo.avaliar(_momentos(idx), idx, health)
        falha = next(f for f in r["falhas"] if f["id"] == "m001")
        self.assertIn("fala_perdida", falha["checks"])
        self.assertIn("33,3%", falha["motivos"]["fala_perdida"])
        self.assertTrue(r["fala_perdida_medido"])

    def test_duracao_fora_de_25_a_60_falha(self):
        idx = _fixture(duracoes=[20.0] + [30.0] * 9)
        r = topo.avaliar(_momentos(idx), idx, _health())
        falha = next(f for f in r["falhas"] if f["id"] == "m001")
        self.assertEqual(falha["checks"], ["duracao"])
        self.assertIn("20,0 s", falha["motivos"]["duracao"])

    def test_oito_de_dez_passam_e_sete_de_dez_nao_passam(self):
        idx = _fixture()
        oito = _momentos(idx)
        for m in oito[7:9]:
            m["hook"] = f"Hook fora {m['id']}"
        r8 = topo.avaliar(oito, idx, _health())
        self.assertEqual(r8["passaram"], 8)
        self.assertTrue(r8["passa"])

        sete = _momentos(idx)
        for m in sete[7:10]:
            m["hook"] = f"Hook fora {m['id']}"
        r7 = topo.avaliar(sete, idx, _health())
        self.assertEqual(r7["passaram"], 7)
        self.assertFalse(r7["passa"])


class FalaPerdidaNaoMedidaTests(unittest.TestCase):
    """F11.6 / A1: saúde ausente ou corrompida = check `n/a` (nunca aprovado, nunca 0 %)."""

    def test_saude_ausente_marca_fala_perdida_como_na(self):
        idx = _fixture()
        r = topo.avaliar(_momentos(idx), idx, None)
        self.assertFalse(r["fala_perdida_medido"])
        self.assertIsNone(r["por_check"]["fala_perdida"])
        self.assertEqual(r["passaram"], 0)
        self.assertFalse(r["passa"])
        det = r["momentos"][0]
        self.assertIsNone(det["checks"]["fala_perdida"])
        self.assertIsNone(det["fala_perdida_pct"])
        # os outros checks continuam medidos
        self.assertEqual(r["por_check"]["gancho_literal"], 10)
        self.assertEqual(r["por_check"]["sem_credito"], 10)
        self.assertEqual(r["por_check"]["duracao"], 10)
        # n/a não é "falha": não reprova o check, só não aprova
        self.assertEqual(r["falhas"], [])
        self.assertEqual(len(r["na"]), 10)
        self.assertEqual(r["na"][0]["checks"], ["fala_perdida"])

    def test_saude_corrompida_marca_fala_perdida_como_na(self):
        idx = _fixture()
        for health in ({"gaps": "lixo"}, "saude", {"gaps": [{"tipo": "indefinido", "start": 0.0, "end": 5.0}]}):
            r = topo.avaliar(_momentos(idx), idx, health)
            self.assertFalse(r["fala_perdida_medido"])
            self.assertIsNone(r["por_check"]["fala_perdida"])
            self.assertEqual(r["passaram"], 0)
            self.assertFalse(r["passa"])

    def test_saude_presente_mantem_o_comportamento_de_hoje(self):
        idx = _fixture()
        r = topo.avaliar(_momentos(idx), idx, _health())
        self.assertTrue(r["fala_perdida_medido"])
        self.assertEqual(r["por_check"]["fala_perdida"], 10)
        self.assertEqual(r["passaram"], 10)
        self.assertTrue(r["passa"])
        self.assertNotIn("na", r)
        self.assertEqual(r["momentos"][0]["fala_perdida_pct"], 0.0)

    def test_saude_classificada_sem_fala_perdida_conta_0_por_cento(self):
        """Áudio limpo (wav lido, só silêncio nas lacunas) = 0 % MEDIDO: o gate continua passando."""
        idx = _fixture()
        health = {"gaps": [{"tipo": "silencio", "start": 5000.0, "end": 5001.0, "dur": 1.0}],
                  "source": {"wav": "transcricao/audio/ep1.wav"}}
        r = topo.avaliar(_momentos(idx), idx, health)
        self.assertTrue(r["fala_perdida_medido"])
        self.assertEqual(r["por_check"]["fala_perdida"], 10)
        self.assertEqual(r["passaram"], 10)
        self.assertTrue(r["passa"])


class MomentsMdG11Tests(unittest.TestCase):
    def _docs(self, idx: UnitIndex, momentos: list[dict], health: dict | None = None, motivo: str = "") -> dict:
        return {"ep1": {"moments": {"schema": "moments/1", "episode": "ep1", "moments": momentos},
                        "pool": None, "nota_metrics": {}, "model": "fake",
                        "health": health if health is not None else _health(),
                        "health_motivo": motivo, "idx": idx}}

    def test_linha_g11_informativa_quando_passa(self):
        idx = _fixture()
        md = moments_md.render(self._docs(idx, _momentos(idx)), "camp", {"ep1": "r1"})
        self.assertIn("G11 ep1: 10/10 passaram nos 4 checks de sanidade", md)
        self.assertNotIn("AVISO G11 ep1", md)
        self.assertNotIn("AVISO fala perdida", md)

    def test_linha_g11_tem_aviso_ids_e_checks_quando_falha(self):
        idx = _fixture()
        momentos = _momentos(idx)
        for m in momentos[7:10]:
            m["hook"] = f"Hook fora {m['id']}"
        md = moments_md.render(self._docs(idx, momentos), "camp", {"ep1": "r1"})
        self.assertIn("AVISO G11 ep1: 7/10 passaram nos 4 checks de sanidade", md)
        self.assertIn("m008 (gancho_literal)", md)
        self.assertIn("m009 (gancho_literal)", md)
        self.assertIn("m010 (gancho_literal)", md)

    def test_linha_g11_e_gravada_no_moments_md(self):
        idx = _fixture()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / settings.load().paths.pastas["documentos"]).mkdir(parents=True)
            c = Campaign(root=root)
            run = c.runs / "20261212-000001_swarm"
            run.mkdir(parents=True)
            write_json(run / "moments.json", {"schema": "moments/1", "episode": "ep1", "moments": _momentos(idx)})
            write_json(run / "run.json", {"run": run.name, "episode": "ep1"})
            with mock.patch.object(moments_md, "_indice_unidades", return_value=idx), \
                 mock.patch.object(moments_md, "_saude_episodio", return_value=(_health(), "")):
                moments_md.regerar(c)
            md = (c.documentos / "moments.md").read_text(encoding="utf-8")
        self.assertIn("G11 ep1: 10/10 passaram nos 4 checks de sanidade", md)

    def test_aviso_diz_que_havia_menos_de_10_para_avaliar(self):
        """B3: o AVISO distingue 'não havia 10 para avaliar' de 'o topo é ruim'."""
        idx = _fixture(n=3)
        md = moments_md.render(self._docs(idx, _momentos(idx, n=3)), "camp", {"ep1": "r1"})
        self.assertIn("avaliados: 3 — havia menos de 10 momentos para avaliar", md)
        self.assertIn("AVISO G11 ep1:", md)


class MomentsMdFalaPerdidaNaoMedidaTests(unittest.TestCase):
    """F11.6 / A1: o cabeçalho avisa que a fala perdida não foi medida."""

    def _docs(self, idx: UnitIndex, momentos: list[dict], health=None, motivo: str = "") -> dict:
        return {"ep1": {"moments": {"schema": "moments/1", "episode": "ep1", "moments": momentos},
                        "pool": None, "nota_metrics": {}, "model": "fake",
                        "health": health, "health_motivo": motivo, "idx": idx}}

    def test_aviso_no_cabecalho_quando_a_saude_esta_ausente(self):
        idx = _fixture()
        md = moments_md.render(self._docs(idx, _momentos(idx)), "camp", {"ep1": "r1"})
        self.assertIn("AVISO fala perdida ep1: não medida (saúde da transcrição ausente)", md)
        self.assertIn("AVISO G11 ep1: 0/10 passaram nos 4 checks de sanidade", md)
        self.assertIn("fala_perdida n/a — não medida", md)

    def test_aviso_no_cabecalho_quando_a_saude_esta_indisponivel(self):
        idx = _fixture()
        motivo = "saúde da transcrição indisponível (RuntimeError)"
        md = moments_md.render(self._docs(idx, _momentos(idx), motivo=motivo), "camp", {"ep1": "r1"})
        self.assertIn(f"AVISO fala perdida ep1: não medida ({motivo})", md)

    def test_saude_presente_nao_avisa_fala_perdida(self):
        idx = _fixture()
        md = moments_md.render(self._docs(idx, _momentos(idx), health=_health()), "camp", {"ep1": "r1"})
        self.assertNotIn("AVISO fala perdida", md)
        self.assertIn("G11 ep1: 10/10 passaram nos 4 checks de sanidade", md)

    def test_saude_indisponivel_registra_o_motivo(self):
        with mock.patch("core.transcript_health.load", side_effect=RuntimeError("boom")):
            health, motivo = moments_md._saude_episodio(object(), "ep1", None)
        self.assertIsNone(health)
        self.assertIn("indisponível", motivo)


class MetricsG11Tests(unittest.TestCase):
    def test_compute_devolve_bloco_g11_e_contagens(self):
        idx = _fixture()
        with tempfile.TemporaryDirectory() as td:
            run = Path(td) / "run"
            run.mkdir()
            (run / "moments.json").write_text(json.dumps({
                "schema": "moments/1", "episode": "ep1", "moments": _momentos(idx),
            }), encoding="utf-8")
            (run / "nota.phase.json").write_text(json.dumps({
                "data": {"candidates": [{"id": m["id"], "nota": m["flags"]["nota"]} for m in _momentos(idx)]},
            }), encoding="utf-8")
            doc = metrics.compute(run, idx, [{"title": "tudo", "start": 0.0, "end": 1000.0}], health=_health())
        self.assertIn("g11", doc)
        self.assertEqual(doc["g11"]["avaliados"], 10)
        self.assertEqual(doc["g11"]["passaram"], 10)
        self.assertTrue(doc["g11"]["passa"])
        self.assertTrue(doc["g11"]["fala_perdida_medido"])
        self.assertEqual(doc["momentos_total"], 10)
        self.assertEqual(doc["momentos_com_dur"], 10)
        self.assertEqual(doc["momentos_com_score_independente"], 10)
        self.assertIn("Qualidade do top-10 (G11)", metrics.report_md(doc))

    def test_report_distingue_menos_de_10_momentos_de_topo_ruim(self):
        """F11.6 / B3: o relatório de métricas também explica o AVISO com menos de 10."""
        idx = _fixture(n=3)
        with tempfile.TemporaryDirectory() as td:
            run = Path(td) / "run"
            run.mkdir()
            (run / "moments.json").write_text(json.dumps({
                "schema": "moments/1", "episode": "ep1", "moments": _momentos(idx, n=3),
            }), encoding="utf-8")
            doc = metrics.compute(run, idx, [{"title": "tudo", "start": 0.0, "end": 1000.0}], health=_health())
        md = metrics.report_md(doc)
        self.assertIn("AVISO: 3/10 passaram", md)
        self.assertIn("avaliados: 3 — havia menos de 10 momentos para avaliar", md)


class MetricsG11NaoMedidoTests(unittest.TestCase):
    """F11.6 / A1: `g11.fala_perdida_medido: false` e o relatório não diz 'PASSA' sem medir."""

    def _doc(self, health) -> dict:
        idx = _fixture()
        with tempfile.TemporaryDirectory() as td:
            run = Path(td) / "run"
            run.mkdir()
            (run / "moments.json").write_text(json.dumps({
                "schema": "moments/1", "episode": "ep1", "moments": _momentos(idx),
            }), encoding="utf-8")
            return metrics.compute(run, idx, [{"title": "tudo", "start": 0.0, "end": 1000.0}], health=health)

    def test_saude_ausente_marca_fala_perdida_como_nao_medido(self):
        doc = self._doc(None)
        self.assertFalse(doc["g11"]["fala_perdida_medido"])
        self.assertIsNone(doc["g11"]["por_check"]["fala_perdida"])
        self.assertFalse(doc["g11"]["passa"])
        md = metrics.report_md(doc)
        self.assertIn("fala_perdida: n/a", md)
        self.assertIn("fala perdida não medida", md)
        self.assertNotIn("PASSA:", md)

    def test_saude_presente_mantem_a_medicao(self):
        doc = self._doc(_health())
        self.assertTrue(doc["g11"]["fala_perdida_medido"])
        self.assertEqual(doc["g11"]["por_check"]["fala_perdida"], 10)
        self.assertTrue(doc["g11"]["passa"])


if __name__ == "__main__":
    unittest.main()
