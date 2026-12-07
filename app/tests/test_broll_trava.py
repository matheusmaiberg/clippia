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
        f = preflight.broll_findings({"id": "C02"}, ON, 49.7, slots_text="5.11-7.11s «Jose» (pessoa)")
        self.assertEqual([(x["nivel"], x["codigo"]) for x in f], [("ERRO", "broll_obrigatorio")])
        for trecho in ("INSTRUÇÃO PARA A IA", "download-asset", "--clip C02", "frames.jpg", "--preflight-only", "5.11-7.11s"):
            self.assertIn(trecho, f[0]["msg"])
        self.assertNotIn("broll-moments", f[0]["msg"])

    def test_lacuna_maxima_de_15s(self):
        mk = lambda *p: [{"start": a, "end": a + 2} for a in p]
        cod = lambda b, d: [x["codigo"] for x in preflight.broll_findings({"broll": b}, ON, d)]
        self.assertEqual(cod(mk(5), 20), [])                       # 0-5 e 7-20 (13 s)
        self.assertEqual(cod(mk(5), 49.7), ["broll_lacuna"])       # 7-49,7 sem nada
        self.assertEqual(cod(mk(5, 20, 35), 49.7), [])
        self.assertEqual(cod(mk(20), 30), ["broll_lacuna"])        # começo: 0-20 sem B-roll (20 s)
        self.assertEqual(preflight.broll_gaps(mk(5), 49.7), [(7.0, 49.7)])

    def test_teto_de_2s_gancho_e_emenda(self):
        longo = [{"start": 5, "end": 7.5}]
        self.assertEqual([x["codigo"] for x in preflight.broll_findings({"broll": longo}, ON, 20)], ["broll_longo"])
        gancho = [{"start": 1.0, "end": 3.0}]
        self.assertIn("broll_no_gancho", [x["codigo"] for x in preflight.broll_findings({"broll": gancho}, ON, 20, hook_end=3.0)])
        emenda = [{"start": 9.0, "end": 11.0}]
        f = preflight.broll_findings({"broll": emenda}, ON, 20, seams=[10.0])
        self.assertEqual([(x["nivel"], x["codigo"]) for x in f], [("AVISO", "broll_na_emenda")])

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
