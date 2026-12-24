"""PRD dead-air Fase 2: detector deterministico de filler como AVISO (nunca muta)."""
import argparse
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import helpers, preflight, seams  # noqa: E402
from factories.edit.timeline import Timeline  # noqa: E402

RX = [r"^(you know what i'?m saying)\??$", r"^(you know)\??$", r"^(yeah)\.?$", r"^(uh+|um+|é)\.?$"]


def mkwords(*spec):
    """spec: [(texto, inicio, fim)] -> palavras no shape do alinhamento (w/s/e/p)."""
    return [{"w": " " + t, "s": float(s), "e": float(e), "p": 1} for t, s, e in spec]


class FillerCandidates(unittest.TestCase):
    def test_acha_uh_e_you_know_e_e_configurados(self):
        words = mkwords(("I", 0.0, 0.4), ("uh", 0.5, 0.8), ("you", 0.9, 1.1), ("know", 1.1, 1.4),
                        ("win", 1.5, 2.0), ("é", 2.1, 2.3), ("isso", 2.4, 2.8))
        cands = seams.filler_candidates(words, [(0.0, 10.0)], RX, 5)
        self.assertEqual([c["texto"] for c in cands], ["uh", "you know", "é"])
        self.assertTrue(all(c["trecho"] == 0 for c in cands))
        uh = cands[0]
        self.assertAlmostEqual(uh["de"], 0.5, places=3)
        self.assertAlmostEqual(uh["ate"], 0.8, places=3)
        yk = cands[1]
        self.assertAlmostEqual(yk["de"], 0.9, places=3)
        self.assertAlmostEqual(yk["ate"], 1.4, places=3)

    def test_sem_falso_positivo_em_palavras_normais(self):
        # fronteira de palavra: "umbrella"/"yours"/"knowledge" nao sao "um"/"you know"; "you" sozinho nao casa.
        words = mkwords(("umbrella", 0.0, 1.0), ("yours", 1.0, 1.6), ("you", 1.7, 2.0),
                        ("knowledge", 2.1, 3.0), ("duh", 3.1, 3.5), ("said", 3.6, 4.0))
        self.assertEqual(seams.filler_candidates(words, [(0.0, 10.0)], RX, 5), [])

    def test_respeita_filler_max_words(self):
        words = mkwords(("one", 0.0, 0.3), ("two", 0.3, 0.6), ("three", 0.6, 0.9),
                        ("four", 0.9, 1.2), ("five", 1.2, 1.5), ("six", 1.5, 1.8))
        rx = [r"^(one two three four five six)$"]
        self.assertEqual(seams.filler_candidates(words, [(0.0, 10.0)], rx, 5), [])
        cands = seams.filler_candidates(words, [(0.0, 10.0)], rx, 6)
        self.assertEqual([c["texto"] for c in cands], ["one two three four five six"])

    def test_fora_do_trecho_nao_reporta(self):
        words = mkwords(("uh", 1.0, 1.3), ("uh", 3.0, 3.3), ("you", 5.5, 5.8), ("know", 5.8, 6.1))
        cands = seams.filler_candidates(words, [(0.0, 2.0), (5.0, 7.0)], RX, 5)
        self.assertEqual([(c["trecho"], c["texto"]) for c in cands], [(0, "uh"), (1, "you know")])

    def test_sem_regex_ou_regex_invalida_nao_quebra(self):
        words = mkwords(("uh", 0.0, 0.3))
        self.assertEqual(seams.filler_candidates(words, [(0.0, 10.0)], [], 5), [])
        self.assertEqual(seams.filler_candidates(words, [(0.0, 10.0)], None, 5), [])
        self.assertEqual(seams.filler_candidates(words, [(0.0, 10.0)], ["^([invalid$"], 5), [])
        self.assertEqual(seams.filler_candidates([], [(0.0, 10.0)], RX, 5), [])

    def test_nao_muta_words_nem_segs(self):
        words = mkwords(("I", 0.0, 0.4), ("uh", 0.5, 0.8), ("win", 1.0, 1.5))
        segs = [(0.0, 10.0)]
        words_before = copy.deepcopy(words)
        segs_before = copy.deepcopy(segs)
        cands = seams.filler_candidates(words, segs, RX, 5)
        preflight.filler_findings(cands, Timeline(segs, 1.0))
        self.assertEqual(words, words_before)
        self.assertEqual(segs, segs_before)
        self.assertEqual(json.dumps(words, sort_keys=True), json.dumps(words_before, sort_keys=True))


class FillerFindings(unittest.TestCase):
    def _cands(self):
        words = mkwords(("I", 0.0, 0.4), ("uh", 0.5, 0.8), ("you", 10.9, 11.1), ("know", 11.1, 11.4))
        return seams.filler_candidates(words, [(0.0, 10.0), (10.0, 20.0)], RX, 5)

    def test_vira_aviso_filler_candidato_com_trecho_e_texto(self):
        fs = preflight.filler_findings(self._cands(), Timeline([(0.0, 10.0), (10.0, 20.0)], 1.0))
        self.assertEqual([f["codigo"] for f in fs], ["filler_candidato", "filler_candidato"])
        self.assertTrue(all(f["nivel"] == "AVISO" for f in fs))
        self.assertIn("uh", fs[0]["msg"])
        self.assertIn("trecho 1", fs[0]["msg"])
        self.assertIn("you know", fs[1]["msg"])
        self.assertIn("trecho 2", fs[1]["msg"])
        self.assertAlmostEqual(fs[0]["t"], 0.5, places=3)

    def test_aviso_nunca_bloqueia_no_decide(self):
        from core.findings import decide, rule_meta
        fs = preflight.filler_findings(self._cands(), Timeline([(0.0, 10.0), (10.0, 20.0)], 1.0))
        for mode, strict in (("render", True), ("preflight_only", True), ("preflight_only", False)):
            dec = decide(fs, mode=mode, strict=strict, domain="preflight")
            self.assertFalse(dec.blocked, (mode, strict))
            self.assertEqual(dec.exit_code, 0)
            self.assertEqual(dec.errors, [])
            self.assertTrue(dec.warnings)
        meta = rule_meta("filler_candidato")
        self.assertEqual(meta["severity"], "AVISO")
        self.assertEqual(meta["blocking"], "never")
        self.assertEqual(preflight.categoria("filler_candidato"), "factual")

    def test_t_final_respeita_timeline_e_speed(self):
        fs = preflight.filler_findings(self._cands(), Timeline([(0.0, 10.0), (10.0, 20.0)], 2.0))
        self.assertAlmostEqual(fs[1]["t"], (10.0 + 0.9) / 2.0, places=3)

    def test_sem_candidatos_sem_achados(self):
        self.assertEqual(preflight.filler_findings([], Timeline([(0.0, 10.0)], 1.0)), [])
        self.assertEqual(preflight.filler_findings(None), [])


class FillerWiringPreflight(unittest.TestCase):
    """helpers._preflight anexa o AVISO de filler (recipe.cut_rules) sem tocar no spec."""

    def test_wiring_anexa_aviso_e_nao_muta_spec_nem_words(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            words = mkwords(("I", 0.0, 0.4), ("uh", 0.5, 0.8), ("you", 0.9, 1.1), ("know", 1.1, 1.4), ("win", 1.5, 2.5))
            spec = {"schema": "clip/1", "episode": "ep1", "segments": [[0.0, 10.0]], "speed": 1.0, "hook": [], "phases": []}
            recipe = {"speed": 1.0, "layout": {"type": "default"}, "framing": {}, "tracking": {}, "overlay": {},
                      "cut_rules": {"filler_regex": RX, "filler_max_words": 5}}
            out_dir = tmp / "out"
            out_dir.mkdir(parents=True, exist_ok=True)
            a = argparse.Namespace(preflight_only=True, strict=False, ignore_preflight=False, ignore_broll=False)
            policy = SimpleNamespace(falantes=[], exclusoes=[], regras_text="")
            cams = tmp / "cameras"
            cams.mkdir(exist_ok=True)
            c = SimpleNamespace(cameras=cams, transcricao=tmp / "transcricao", runs=tmp / "runs",
                                documento=lambda name: tmp / "documentos" / name,
                                episode_id=lambda ep="": ep or "ep1", audio=lambda ep: tmp / f"{ep}.wav")
            captured = {}
            real_to_markdown = preflight.to_markdown

            def capture_to_markdown(*args, **kwargs):
                md = real_to_markdown(*args, **kwargs)
                captured["md"] = md
                captured["fs"] = list(args[2])
                return md

            script = [{"t": 0.0, "speaker": "A", "text": "I uh you know win.", "words": []}]
            fake_idx = SimpleNamespace(by_seg=lambda s, e: [], units=[])
            fake_idx.__iter__ = lambda self: iter([])
            patches = [
                mock.patch.object(helpers, "_plano_broll", return_value=(spec, [])),
                mock.patch.object(helpers, "_fx_conflitos", return_value=[]),
                mock.patch.object(helpers, "units_for", return_value=([], fake_idx)),
                mock.patch("factories.edit.people.registro_efetivo", return_value=({}, None)),
                mock.patch("factories.edit.people.famosos_nao_declarados", return_value=[]),
                mock.patch("factories.edit.people.plan_photos_da_campanha", return_value=([], [])),
                mock.patch("factories.effects.api.carregar_gatilhos", return_value=None),
                mock.patch("factories.edit.compliance.load_brands", return_value=[]),
                mock.patch("factories.edit.compliance.text_findings", return_value=[]),
                mock.patch("factories.edit.compliance.cta_errors", return_value=[]),
                mock.patch("factories.edit.validar.validate_clip", return_value=[]),
                mock.patch("factories.edit.validar.validate_recipe", return_value=[]),
                mock.patch("factories.edit.camera.refs_faltantes", return_value=[]),
                mock.patch("factories.edit.render.cards_cfg", return_value=(False, None)),
                mock.patch("factories.edit.render.audio_findings", return_value=[]),
                mock.patch("factories.edit.render.resolve_cards", return_value=(None, [])),
                mock.patch("factories.edit.scorecard.played_words", side_effect=lambda w, tl: w),
                mock.patch("factories.edit.scorecard.hook_text", return_value="I win."),
                mock.patch("factories.edit.seams.dead_air_gaps", return_value=[]),
                mock.patch.object(preflight, "findings", return_value=[]),
                mock.patch.object(preflight, "build_script", return_value=script),
                mock.patch.object(preflight, "sentence_changes", return_value=([], [])),
                mock.patch.object(preflight, "structural_findings", return_value=[]),
                mock.patch.object(preflight, "camera_findings", return_value=[]),
                mock.patch.object(preflight, "narrative_findings", return_value=[]),
                mock.patch.object(preflight, "broll_findings", return_value=[]),
                mock.patch.object(preflight, "logo_findings", return_value=[]),
                mock.patch.object(preflight, "photo_findings", return_value=[]),
                mock.patch.object(preflight, "hook_findings", return_value=[]),
                mock.patch.object(preflight, "to_markdown", side_effect=capture_to_markdown),
            ]
            segs_before = copy.deepcopy(spec["segments"])
            words_before = copy.deepcopy(words)
            for p in patches:
                p.start()
            try:
                with self.assertRaises(SystemExit) as cm:
                    helpers._preflight(c, spec, recipe, words, out_dir, a, policy=policy)
                self.assertEqual(cm.exception.code, 0)  # AVISO nao bloqueia nem em preflight_only
            finally:
                for p in reversed(patches):
                    p.stop()
            filler = [f for f in captured["fs"] if f["codigo"] == "filler_candidato"]
            self.assertEqual([f["nivel"] for f in filler], ["AVISO", "AVISO"])
            self.assertIn("filler_candidato", captured["md"])
            self.assertEqual(spec["segments"], segs_before)   # nada cortado/mutado
            self.assertEqual(words, words_before)


if __name__ == "__main__":
    unittest.main()
