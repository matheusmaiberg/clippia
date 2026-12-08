import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import broll_slots as B  # noqa: E402
from factories.edit.timeline import Timeline  # noqa: E402

REG = {"jose": {"nomes": ["Jose Benavidez", "Jose Benavidez Sr"]}}


def words(spec):
    return [{"w": " " + t, "s": s, "e": s + 0.2, "p": 1.0} for t, s in spec]


def fala(n=50, termos=None):
    """n segundos de fala 'blah' (1 palavra/0,5 s) com `termos` {t: palavra} no lugar."""
    termos = termos or {}
    return words([(termos.get(t, "blah"), float(t)) for t in range(0, n)])


class Slots(unittest.TestCase):
    def test_evento_e_pessoa_viram_slot_com_lead_e_teto(self):
        ws = fala(40, {10: "hyperbaric", 11: "chamber", 25: "Jose", 26: "Benavidez"})
        r = B.plan(ws, Timeline([(0, 40)]), REG, sufixo="boxing", convidado="David Benavidez")
        por_termo = {c["termo"]: c for c in r["slots"]}
        h = por_termo["hyperbaric chamber"]
        self.assertAlmostEqual(h["janela"][0], 9.8, places=1)          # 0,2 s antes da palavra
        self.assertLessEqual(h["janela"][1] - h["janela"][0], 2.0 + 1e-6)
        self.assertEqual(h["tipo"], "evento")
        self.assertIn("David Benavidez hyperbaric chamber", h["consulta"])

    def test_gancho_e_emenda_ficam_livres(self):
        ws = fala(40, {1: "belt", 20: "belt"})
        tl = Timeline([(0, 20), (20, 40)])
        zs = B.zones(tl, tl.final_dur, B.params(None), 3.0)
        self.assertIn((19.65, 20.35), [(round(a, 2), round(b, 2)) for a, b in zs])
        r = B.plan(ws, tl, REG, {"hook": {"enabled": True, "start_s": 0.1, "duration_s": 2.9}})
        for c in r["slots"]:
            if c["janela"]:
                self.assertGreaterEqual(c["janela"][0], 3.0 - 1e-6)
                self.assertFalse(c["janela"][0] < 20.35 and c["janela"][1] > 19.65 and c["janela"][0] != 20.35)

    def test_cobertura_nenhuma_lacuna_acima_de_15s(self):
        ws = fala(50, {5: "belt", 18: "fight", 30: "knockout", 44: "gym"})
        r = B.plan(ws, Timeline([(0, 50)]), REG)
        from factories.edit import preflight
        spec = {"broll": [{"start": c["janela"][0], "end": c["janela"][1]} for c in r["slots"] if c["janela"]]}
        self.assertEqual(preflight.broll_gaps(spec["broll"], 50), [])

    def test_sem_candidato_marca_lacuna(self):
        r = B.plan(fala(50), Timeline([(0, 50)]), REG)
        self.assertTrue(all(c["tipo"] == "lacuna" for c in r["slots"]))
        self.assertIn("sem candidato", B.format_slots(r))

    def test_broll_ja_no_spec_conta_na_cobertura(self):
        ws = fala(40, {20: "belt"})
        r = B.plan(ws, Timeline([(0, 40)]), REG, spec={"broll": [{"start": 5, "end": 7}, {"start": 30, "end": 32}]})
        self.assertEqual([c for c in r["slots"] if c["tipo"] == "lacuna"], [])


if __name__ == "__main__":
    unittest.main()


class ApelidoEResolucao(unittest.TestCase):
    def test_apelido_de_uma_palavra_so_capitalizado(self):
        reg = {"fury": {"nomes": ["Tyson Fury", "fury"]}}
        minus = B.plan(fala(40, {20: "fury"}), Timeline([(0, 40)]), reg)
        self.assertEqual([c for c in minus["slots"] if c["tipo"] == "pessoa"], [])
        maiusc = B.plan(fala(40, {20: "Fury"}), Timeline([(0, 40)]), reg)
        self.assertTrue([c for c in maiusc["slots"] if c["tipo"] == "pessoa"])

    def test_resolve_extras_teto_e_grid(self):
        import tempfile
        from factories.edit import render
        d = Path(tempfile.mkdtemp())
        (d / "assets").mkdir()
        (d / "assets" / "b.mp4").write_bytes(b"v")
        rec = {"name": "x", "canvas": {"fps": 30}, "broll": {"enabled": True}}
        tl = Timeline([(0, 40)])
        ok, _, _ = render.resolve_extras({"broll": [{"file": "b.mp4", "start": 4.4, "end": 6.4}]}, rec, tl, None, d)
        self.assertAlmostEqual(ok[0]["start"], round(4.4 * 30) / 30)
        self.assertAlmostEqual(ok[0]["start"] * 30, round(ok[0]["start"] * 30), places=6)
        with self.assertRaises(SystemExit):
            render.resolve_extras({"broll": [{"file": "b.mp4", "start": 4.0, "end": 7.0}]}, rec, tl, None, d)
