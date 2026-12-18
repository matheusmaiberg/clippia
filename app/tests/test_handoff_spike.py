"""Spike de handoff (docs/superpowers/plans/2026-12-18-handoff-spike-kdenlive.md):
núcleo do pacote — segmentos origem→final (cold open), legenda SRT com jitter de
borda, repasse de b-roll, degradação de spec legado e guardas da v1."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit.handoff import montar_pacote, render_srt, roteiro_md, validar_v1  # noqa: E402


def W(spec):
    return [{"w": " " + t, "s": s, "e": e, "p": 1.0} for t, s, e in spec]


SPEC = {"id": "C009", "title": "Big claim", "episode": "ep1", "source": "C:/ep.mp4",
        "segments": [[30.0, 40.0], [10.0, 20.0]],
        "parts_map": {"segments": [{"ordem": 0, "unidades": ["u200", "u201"]},
                                   {"ordem": 1, "unidades": ["u050"]}]},
        "broll": [{"file": "b1.mp4", "start": 2.0, "end": 4.0, "src_start": 1.5}]}
WORDS = W([("Cold", 30.2, 30.6), ("open.", 30.7, 31.2),
           ("Edge", 9.99, 10.4), ("Later", 10.5, 11.0), ("bit.", 11.1, 11.6)])
RECIPE = {"speed": 1.0, "canvas": {"fps": 30}}


class PacoteTests(unittest.TestCase):
    def test_cold_open_final_monotonico_e_nome_com_unidades(self):
        p = montar_pacote(SPEC, WORDS, RECIPE)
        self.assertEqual([s["final_s"] for s in p["segments"]], [[0.0, 10.0], [10.0, 20.0]])
        self.assertEqual([s["origem_s"] for s in p["segments"]], [[30.0, 40.0], [10.0, 20.0]])
        self.assertIn("u200", p["segments"][0]["nome"])

    def test_legenda_jitter_preso_ao_inicio_final_do_trecho(self):
        p = montar_pacote(SPEC, WORDS, RECIPE)
        cap = next(c for c in p["captions"] if "Edge" in c["texto"])
        self.assertEqual(cap["t0"], 10.0)
        self.assertEqual(p["captions"][0]["texto"], "Cold open.")
        self.assertIn("00:00:10,000 --> 00:00:11,600", render_srt(p["captions"]))

    def test_broll_tempos_finais_e_src_start_preservados(self):
        p = montar_pacote(SPEC, WORDS, RECIPE)
        self.assertEqual(p["broll"], [{"file": "b1.mp4", "start": 2.0, "end": 4.0, "src_start": 1.5}])

    def test_spec_legado_minimo_degrada(self):
        p = montar_pacote({"segments": [[0.0, 5.0]]}, [], {})
        self.assertEqual((p["title"], p["captions"], p["broll"], p["music_file"]), ("", [], [], None))
        self.assertIn("00:00", p["segments"][0]["nome"])

    def test_roteiro_md_lista_titulo_trechos_e_checklist(self):
        p = montar_pacote({**SPEC, "hook": ["Big claim"]}, WORDS, RECIPE)
        md = roteiro_md(p, ["C009.otio", "C009.fcpxml"])
        self.assertIn("Big claim", md)
        self.assertIn("u200", md)
        self.assertIn("- [ ] C009.otio", md)
        self.assertIn("## Resultado", md)

    def test_guardas_v1(self):
        with self.assertRaisesRegex(SystemExit, "velocidade"):
            validar_v1(SPEC, {"speed": 1.12})
        with self.assertRaisesRegex(SystemExit, "preroll"):
            validar_v1({**SPEC, "preroll": {"video": "x.mp4"}}, RECIPE)
        with self.assertRaisesRegex(SystemExit, "interlúdio"):
            validar_v1({**SPEC, "interludes": [{"tipo": "stat-counter"}]}, RECIPE)


if __name__ == "__main__":
    unittest.main()
