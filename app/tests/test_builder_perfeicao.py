"""Rodada 5 (guillaume-dulude): atritos do builder — pasta vazia que envenena o id,
agrupamento do builder por momento, snap que comia palavra, phases default e
faces/track com --spec explícito."""
import sys
import tempfile
import unittest
import wave
from argparse import Namespace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402

from core.cliplayout import layout_of, parse_clip_ref, remove_empty_clip_folder  # noqa: E402
from core.contracts import Unit, UnitIndex  # noqa: E402
from core.paths import Campaign  # noqa: E402
from factories.edit import preflight, recipe as R, resolve, seams  # noqa: E402


def _words(spec):
    return [{"w": " " + t, "s": s, "e": e, "p": 1.0} for t, s, e in spec]


def _audio(spec):
    rng = np.random.default_rng(1)
    x = np.concatenate([(rng.standard_normal(int(d * 16000)) * amp * 8000).astype(np.int16) for d, amp in spec])
    f = Path(tempfile.mkdtemp()) / "t.wav"
    with wave.open(str(f), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(x.tobytes())
    return seams.Audio(f)


class PastaVaziaTests(unittest.TestCase):
    """Item 1: pasta vazia `002` de tentativa falida não pode envenenar o id."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.c = Campaign(self.tmp)
        self.c.cortes.mkdir(parents=True, exist_ok=True)

    def test_pasta_nnn_puro_eh_layout_novo_e_resolve(self):
        self.assertEqual(layout_of(Path("002")), "novo")   # folder_name sem título gera "002"
        (self.c.cortes / "002").mkdir()                    # resíduo de tentativa falida
        cr = parse_clip_ref(self.c.root, "C002")           # antes: "pasta 002 não é um clipe válido"
        self.assertEqual(cr.number, 2)
        self.assertEqual(cr.folder.name, "002")

    def test_rollback_remove_so_pasta_vazia_de_clipe(self):
        vazia = self.c.cortes / "003"
        (vazia / "_fontes" / "a").mkdir(parents=True)
        self.assertTrue(remove_empty_clip_folder(vazia))
        self.assertFalse(vazia.exists())
        com_arquivo = self.c.cortes / "004 Título"
        com_arquivo.mkdir(parents=True)
        (com_arquivo / "clip.yaml").write_text("id: C004\n", encoding="utf-8")
        self.assertFalse(remove_empty_clip_folder(com_arquivo))   # com conteúdo: nunca toca
        self.assertTrue(com_arquivo.exists())
        outra = self.c.cortes / "outra-coisa"
        outra.mkdir()
        self.assertFalse(remove_empty_clip_folder(outra))         # nome fora do padrão: nunca toca
        self.assertTrue(outra.exists())


class AgrupamentoBuilderTests(unittest.TestCase):
    """Item 2: builder por momento não pode fatiar história contínua em emendas demais."""

    def test_muitos_spans_junta_os_de_menor_vao_ate_o_teto(self):
        cr = R.load("podcasts/standard")["cut_rules"]
        spec, units = [], []
        t = 0.0
        wi = 0
        for k in range(9):                                   # 9 falas separadas por filler "you know"
            for j, tok in enumerate(("alpha", "bravo.", "charlie")):
                spec.append((tok, t, t + 0.2)); t += 0.25
            units.append(Unit(uid=f"u{k * 2:04d}", w0=wi, w1=wi + 2, start=spec[wi][1], end=spec[wi + 2][2],
                              text="alpha bravo. charlie"))
            wi += 3
            if k < 8:
                for tok in ("you", "know"):
                    spec.append((tok, t, t + 0.2)); t += 0.25
                units.append(Unit(uid=f"u{k * 2 + 1:04d}", w0=wi, w1=wi + 1, start=spec[wi][1], end=spec[wi + 1][2],
                                  text="you know"))
                wi += 2
        words = _words(spec)
        idx = UnitIndex(units)
        segs = resolve.segments_from_units(idx, words, 0, len(units) - 1, cr)
        self.assertLessEqual(len(segs), resolve.MAX_SPANS)   # <= 6 emendas por intervalo contínuo
        self.assertGreaterEqual(len(segs), 2)                # filler segue cortado onde cabe


class SnapPalavraTests(unittest.TestCase):
    """Item 3: snap nunca pousa dentro de palavra; expande ao silêncio seguinte."""

    def test_fim_dentro_da_palavra_expande_ate_o_silencio_seguinte(self):
        au = _audio([(1.0, 1.0), (0.6, 0.0005), (1.0, 1.0)])     # fala | silêncio 1,0-1,6 | fala
        words = [{"w": " for", "s": 0.6, "e": 0.35 + 0.55, "p": 1},
                 {"w": " swimming.", "s": 0.4, "e": 1.0, "p": 1}]
        words[0] = {"w": " for", "s": 0.05, "e": 0.35, "p": 1}
        t, found, _ = seams.snap(au, words, 0.7, "end")          # borda manual NO MEIO de "swimming."
        self.assertTrue(found)
        self.assertGreaterEqual(t, 0.98)                          # palavra inteira mantida
        self.assertFalse(seams._inside_word(words, t))

    def test_inicio_dentro_da_palavra_nao_corta_fonema(self):
        au = _audio([(0.6, 0.0005), (1.0, 1.0), (0.6, 0.0005)])  # silêncio | fala 0,6-1,6 | silêncio
        words = [{"w": " swimming.", "s": 0.6, "e": 1.6, "p": 1}]
        t, found, _ = seams.snap(au, words, 1.1, "start")        # borda manual no meio da palavra
        self.assertTrue(found)
        self.assertFalse(seams._inside_word(words, t))
        self.assertTrue(t <= 0.62 or t >= 1.58, t)                # recuou ao silêncio anterior ou expandiu ao seguinte

    def test_final_em_pausa_real_nao_eh_final_incompleto(self):
        ws = [{"w": " started", "s": 10.0, "e": 10.4, "p": 1},
              {"w": " then", "s": 12.0, "e": 12.3, "p": 1}]        # origem: pausa de 1,6 s depois
        script = [{"t": 9.0, "text": " it all started", "words": [ws[0]]}]
        ok = preflight.narrative_findings({}, script, [(0.0, 11.2)], ws, 11.2)   # cauda de silêncio no trecho
        self.assertNotIn("final_incompleto", [f["codigo"] for f in ok])
        truncado = preflight.narrative_findings({}, script, [(0.0, 10.45)],
                                                [ws[0], {"w": " swimming.", "s": 10.45, "e": 10.9, "p": 1}], 10.45)
        self.assertIn("final_incompleto", [f["codigo"] for f in truncado])        # cortado no meio: continua ERRO


class PhasesDefaultTests(unittest.TestCase):
    """Item 4: phases default plausível a partir dos trechos (1º=hook, último=payoff)."""

    def test_roles_e_validade(self):
        from core.phases import validate_phases
        ph = resolve.phases_default([(0, 3), (10, 20), (30, 40), (50, 60), (70, 80)], 1.0)
        self.assertEqual([p["role"] for p in ph], ["hook", "setup", "tension", "payoff"])
        self.assertEqual(ph[0], {"role": "hook", "start": 0.0, "end": 3.0})
        self.assertEqual(validate_phases(ph, 43.0), [])
        ph2 = resolve.phases_default([(0, 10), (20, 30), (40, 50), (60, 70)], 1.0)
        self.assertEqual(ph2[0]["role"], "hook")
        self.assertLessEqual(ph2[0]["end"], 3.5)                   # 1º trecho longo: hook cortado no teto
        self.assertEqual(ph2[-1]["role"], "payoff")
        self.assertEqual(validate_phases(ph2, 40.0), [])
        self.assertEqual(resolve.phases_default([(0, 50)], 1.0), [])   # 1 trecho: ambíguo, não inventa


class VisionSpecTests(unittest.TestCase):
    """Item 5: faces/track aceitam --spec explícito contornando a resolução por pasta."""

    def test_spec_explicito(self):
        from factories.vision.cli import spec_explicito
        self.assertIsNone(spec_explicito(Namespace(spec="")))
        self.assertIsNone(spec_explicito(Namespace()))             # args antigos sem o atributo
        with self.assertRaises(SystemExit):
            spec_explicito(Namespace(spec=str(Path(tempfile.mkdtemp()) / "nao-existe.yaml")))
        p = Path(tempfile.mkdtemp()) / "clip.json"
        p.write_text("{}", encoding="utf-8")
        self.assertEqual(spec_explicito(Namespace(spec=str(p))), p.resolve())

    def test_faces_com_spec_bypassa_pasta_ambigua(self):
        import json
        import factories.vision.cli as VC
        import factories.vision.face as VF
        from factories.edit import render as RD
        orig_find, orig_track = RD.find_source, VF.track
        orig_cfind = Campaign.find
        try:
            root = Path(tempfile.mkdtemp())
            c = Campaign(root)
            (c.cortes / "001 Um").mkdir(parents=True)               # 2 pastas nº 1 = resolução ambígua
            (c.cortes / "001 Dois").mkdir(parents=True)
            vdir = Path(tempfile.mkdtemp()) / "_fontes" / "a"       # spec explícito FORA da resolução
            vdir.mkdir(parents=True)
            spec_p = vdir / "clip.json"
            spec_p.write_text(json.dumps({"id": "C001", "recipe": "podcasts/standard",
                                          "episode": "ep1", "source": "x.mp4",
                                          "segments": [[0, 2]]}), encoding="utf-8")
            RD.find_source = lambda *a, **k: Path("src.mp4")
            VF.track = lambda *a, **k: ([[0, 2, 960]], [{"t": 0}], [])
            Campaign.find = classmethod(lambda cls, name: c)
            a = Namespace(campaign="x", clip="", spec=str(spec_p), recipe="", roi="0,0,1,1",
                          step=0.5, threshold=24.0, write=True)
            r = VC.cmd_faces(a)
            self.assertEqual(r["janelas"], [[0, 2, 960]])
            gravado = json.loads(spec_p.read_text(encoding="utf-8"))
            self.assertEqual(gravado["cameras"], [[0, 2, 960]])     # --write no spec explícito
        finally:
            RD.find_source, VF.track, Campaign.find = orig_find, orig_track, orig_cfind


if __name__ == "__main__":
    unittest.main()
