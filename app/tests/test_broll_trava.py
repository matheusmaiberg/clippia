import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import preflight  # noqa: E402

ON = {"broll": {"enabled": True}}


class BrollTrava(unittest.TestCase):
    def test_sem_broll_e_erro_com_instrucao_para_a_ia(self):
        f = preflight.broll_findings({"id": "C02"}, ON, 49.7)
        self.assertEqual([(x["nivel"], x["codigo"]) for x in f], [("ERRO", "broll_obrigatorio")])
        for trecho in ("INSTRUÇÃO PARA A IA", "broll-moments", "download-asset", "--clip C02", "frames.jpg", "--preflight-only"):
            self.assertIn(trecho, f[0]["msg"])

    def test_minimo_um_a_cada_15s_bloqueia(self):
        self.assertEqual([preflight.broll_min(d) for d in (10, 15, 29.9, 30, 49.7)], [1, 1, 1, 2, 3])
        b = [{"start": 5, "end": 7}]
        self.assertEqual(preflight.broll_findings({"broll": b}, ON, 29.9), [])
        f = preflight.broll_findings({"broll": b}, ON, 49.7)
        self.assertEqual([(x["nivel"], x["codigo"]) for x in f], [("ERRO", "broll_densidade")])
        self.assertEqual(preflight.broll_findings({"broll": b * 3}, ON, 49.7), [])

    def test_teto_de_2s(self):
        ok = [{"start": 5, "end": 7.0}]
        longo = [{"start": 5, "end": 7.5}]
        self.assertEqual(preflight.broll_findings({"broll": ok}, ON, 20), [])
        self.assertEqual([x["codigo"] for x in preflight.broll_findings({"broll": longo}, ON, 20)], ["broll_longo"])

    def test_receita_sem_broll_nao_checa(self):
        self.assertEqual(preflight.broll_findings({}, {"broll": {"enabled": False}}, 50.0), [])
        self.assertEqual(preflight.broll_findings({}, {}, 50.0), [])


class BrollFonte(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.f = self.d / "x.mp4"
        self.f.write_bytes(b"v")
        self.res = lambda n: self.d / n

    def sidecar(self, **kw):
        m = {"visual": {"logos": [], "lido_por": "ia", "sensivel": ""}, "defaults": {"ia_gerado": False}}
        m["visual"].update(kw.get("visual", {}))
        m["defaults"].update(kw.get("defaults", {}))
        Path(str(self.f) + ".meta.json").write_text(json.dumps(m), encoding="utf-8")

    def codes(self):
        return [(x["nivel"], x["codigo"]) for x in preflight.broll_source_findings({"broll": [{"file": "x.mp4", "start": 3}]}, self.res)]

    def test_ausente_e_sem_sidecar(self):
        self.assertEqual([c for c in preflight.broll_source_findings({"broll": [{"file": "n.mp4"}]}, self.res)], [
            {"nivel": "ERRO", "codigo": "broll_ausente", "t": 0.0, "msg": f"arquivo de B-roll não existe: {self.d / 'n.mp4'}"}])
        self.assertEqual(self.codes(), [("AVISO", "broll_sem_manifesto")])

    def test_revisado_limpo_passa(self):
        self.sidecar()
        self.assertEqual(self.codes(), [])

    def test_logo_e_ia_sao_erro(self):
        self.sidecar(visual={"logos": ["Under Armour"]}, defaults={"ia_gerado": True})
        self.assertEqual(self.codes(), [("ERRO", "broll_logo"), ("ERRO", "broll_ia")])

    def test_nao_revisado_e_aviso(self):
        self.sidecar(visual={"logos": None, "lido_por": ""}, defaults={"ia_gerado": None})
        self.assertEqual(self.codes(), [("AVISO", "broll_nao_revisado")])


if __name__ == "__main__":
    unittest.main()
