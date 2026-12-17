"""Primitivos de `broll_slots` + comportamento que era do `slots.plan` (removido na F2 do PRD-2),
agora exercitado pelo planejador único (`broll_planner.planejar`)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import broll_planner as PL  # noqa: E402
from factories.edit import broll_slots as B  # noqa: E402
from factories.edit.timeline import Timeline  # noqa: E402

REG = {"jose": {"nomes": ["Jose Benavidez", "Jose Benavidez Sr"]}}


def words(spec):
    return [{"w": " " + t, "s": s, "e": s + 0.2, "p": 1.0} for t, s in spec]


def fala(n=50, termos=None):
    """n segundos de fala 'blah' (1 palavra/0,5 s) com `termos` {t: palavra} no lugar."""
    termos = termos or {}
    return words([(termos.get(t, "blah"), float(t)) for t in range(n)])


def _planejar(ws, tl, reg=None, recipe=None, spec=None, **kw):
    return PL.planejar(ws, tl, recipe, spec or {}, reg or {}, **kw)


class Slots(unittest.TestCase):
    def test_evento_e_pessoa_viram_ponto_com_lead_e_teto(self):
        ws = fala(40, {10: "hyperbaric", 11: "chamber", 25: "Jose", 26: "Benavidez"})
        r = _planejar(ws, Timeline([(0, 40)]), REG, sufixo="boxing", convidado="David Benavidez")
        por_palavra = {p["palavra"]: p for p in r["pontos"]}
        h = por_palavra["hyperbaric"]
        self.assertAlmostEqual(h["inicio"], 9.8, places=1)          # 0,2 s antes da palavra
        self.assertLessEqual(h["fim"] - h["inicio"], 2.0 + 1e-6)
        self.assertEqual(h["tipo"], "evento")
        self.assertIn("David Benavidez hyperbaric chamber", h["consulta"])
        self.assertEqual(por_palavra["Jose"]["tipo"], "pessoa")
        self.assertEqual(por_palavra["Jose"]["t_palavra"], 25.0)

    def test_gancho_e_emenda_ficam_livres(self):
        ws = fala(40, {1: "belt", 20: "belt"})
        tl = Timeline([(0, 20), (20, 40)])
        zs = B.zones(tl, tl.final_dur, B.params(None), 3.0)
        self.assertIn((19.65, 20.35), [(round(a, 2), round(b, 2)) for a, b in zs])
        r = _planejar(ws, tl, REG, {"hook": {"enabled": True, "start_s": 0.1, "duration_s": 2.9}})
        for p in r["pontos"]:
            self.assertGreaterEqual(p["inicio"], 3.0 - 1e-6)
            self.assertFalse(p["inicio"] < 20.35 and p["fim"] > 19.65)   # nunca cruza a zona da emenda

    def test_hook_persistente_nao_vira_zona_de_gancho(self):
        # duration_s 9999 = headline persistente: n?o deve empurrar B-roll para depois de 15.7s
        ws = fala(40, {8: "belt", 20: "fight"})
        r = _planejar(ws, Timeline([(0, 40)]), REG, {"hook": {"enabled": True, "start_s": 0.1, "duration_s": 9999, "fade_out_ms": 0}})
        self.assertEqual(r["gancho_s"], 0.0)
        # h? candidato antes de 10s (a palavra belt em 8s deve ser eleg?vel)
        self.assertTrue(any(p["inicio"] < 10.0 for p in r["pontos"]), r["pontos"])

    def test_cobertura_nenhuma_lacuna_acima_de_15s(self):
        ws = fala(50, {5: "belt", 18: "fight", 30: "knockout", 44: "gym"})
        r = _planejar(ws, Timeline([(0, 50)]), REG)
        from factories.edit import preflight
        spec = {"broll": [{"start": p["inicio"], "end": p["fim"]} for p in r["pontos"]]}
        self.assertEqual(preflight.broll_gaps(spec["broll"], 50), [])

    def test_sem_candidato_nao_para_mais_na_sentinela(self):
        r = _planejar(fala(50), Timeline([(0, 50)]), REG)
        self.assertTrue(r["pontos"])                                # âncora fraca vira ponto (matriz: vence A)
        self.assertNotIn("lacuna", {p["tipo"] for p in r["pontos"]})
        self.assertIn("blah", PL.formatar_sugestoes(r))

    def test_broll_ja_no_spec_conta_na_cobertura(self):
        ws = fala(40, {20: "belt"})
        r = _planejar(ws, Timeline([(0, 40)]), REG, spec={"broll": [{"start": 5, "end": 7}, {"start": 30, "end": 32}]})
        for p in r["pontos"]:                                       # nada por cima do B-roll já posto (matriz: vence B)
            for s0, e0 in ((5.0, 7.0), (30.0, 32.0)):
                self.assertFalse(p["inicio"] < e0 and s0 < p["fim"], p)


class ApelidoEResolucao(unittest.TestCase):
    def test_apelido_de_uma_palavra_so_capitalizado(self):
        reg = {"fury": {"nomes": ["Tyson Fury", "fury"]}}
        minus = _planejar(fala(40, {20: "fury"}), Timeline([(0, 40)]), reg)
        self.assertEqual([p for p in minus["pontos"] if p["tipo"] == "pessoa"], [])
        maiusc = _planejar(fala(40, {20: "Fury"}), Timeline([(0, 40)]), reg)
        self.assertTrue([p for p in maiusc["pontos"] if p["tipo"] == "pessoa"])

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


if __name__ == "__main__":
    unittest.main()
