"""Preflight: sinal de promessa/viewer (AVISO por padrao, nao bloqueia)."""
import argparse
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import helpers, preflight  # noqa: E402
from factories.edit.timeline import Timeline  # noqa: E402


class ViewerPromisePreflight(unittest.TestCase):
    def test_abertura_vaga_vira_aviso(self):
        spec = {"hook": ["This is something crazy"]}
        script = [
            {"t": 0.0, "speaker": "?", "text": "This is something they could do.", "words": []},
            {"t": 2.0, "speaker": "?", "text": "He said it was wild.", "words": []},
        ]
        fs = preflight.viewer_promise_findings(spec, script, hook_text="This is something they could do.")
        self.assertTrue(fs)
        self.assertTrue(all(f["nivel"] == "AVISO" for f in fs))
        codigos = {f["codigo"] for f in fs}
        self.assertTrue(codigos & {"promessa_sem_ancora_concreta", "promessa_deictico_sem_referente", "promessa_pronome_orfao"})

    def test_abertura_concreta_nao_gera_aviso(self):
        spec = {"hook": ["Mike Tyson bit Evander Holyfield's ear"]}
        script = [
            {"t": 0.0, "speaker": "A", "text": "Mike Tyson bit Evander Holyfield's ear in the third round.", "words": []},
            {"t": 4.0, "speaker": "A", "text": "The fight stopped right there.", "words": []},
        ]
        fs = preflight.viewer_promise_findings(spec, script, hook_text="Mike Tyson bit Evander Holyfield's ear in the third round.")
        codigos = {f["codigo"] for f in fs}
        self.assertFalse(codigos & {"promessa_sem_ancora_concreta", "promessa_pronome_orfao", "promessa_deictico_sem_referente", "promessa_abertura_host", "promessa_cta", "promessa_abertura_vazia"})

    def test_host_abertura_vira_aviso_nao_erro(self):
        spec = {"hook": ["Welcome back to the show"]}
        script = [{"t": 0.0, "speaker": "HOST", "text": "Welcome back to the show today.", "words": []}]
        fs = preflight.viewer_promise_findings(spec, script, hook_text="Welcome back to the show today.")
        self.assertTrue(any(f["codigo"] == "promessa_abertura_host" for f in fs))
        self.assertTrue(all(f["nivel"] == "AVISO" for f in fs))

    def test_sem_abertura_nem_overlay_nao_quebra(self):
        self.assertEqual(preflight.viewer_promise_findings({"hook": []}, [], hook_text=""), [])

    def test_overlay_usado_como_fallback(self):
        # Sem hook_text e sem script: a avaliacao deve cair no overlay do spec.
        spec = {"hook": ["This is something crazy"]}
        fs = preflight.viewer_promise_findings(spec, [], hook_text="")
        codigos = {f["codigo"] for f in fs}
        self.assertTrue(codigos & {"promessa_sem_ancora_concreta", "promessa_deictico_sem_referente"})
        self.assertTrue(all(f["nivel"] == "AVISO" for f in fs))


class PreflightWiringViewerPromise(unittest.TestCase):
    def _run(self, tmp: Path, *, initial_findings, script_lines, hook_text, spec_hook):
        """Roda helpers._preflight() com IO pesado mockado e devolve (fs, markdown)."""
        spec = {
            "schema": "clip/1",
            "episode": "ep1",
            "segments": [[0.0, 4.0]],
            "speed": 1.0,
            "hook": spec_hook,
            "phases": [],
        }
        recipe = {"speed": 1.0, "layout": {"type": "default"}, "framing": {}, "tracking": {}, "overlay": {}}
        words = [{"start": 0.0, "end": 1.0, "word": "This"}, {"start": 1.0, "end": 2.0, "word": "is"}]
        out_dir = tmp / "out"
        out_dir.mkdir(parents=True, exist_ok=True)
        a = argparse.Namespace(preflight_only=True, strict=False, ignore_preflight=False, ignore_broll=False)
        policy = SimpleNamespace(falantes=[], exclusoes=[], regras_text="")

        cams = tmp / "cameras"
        cams.mkdir(exist_ok=True)
        c = SimpleNamespace(
            cameras=cams,
            transcricao=tmp / "transcricao",
            runs=tmp / "runs",
            documento=lambda name: tmp / "documentos" / name,
            episode_id=lambda ep="": ep or "ep1",
            audio=lambda ep: tmp / f"{ep}.wav",
        )

        captured = {}

        real_to_markdown = preflight.to_markdown

        def capture_to_markdown(*args, **kwargs):
            md = real_to_markdown(*args, **kwargs)
            captured["md"] = md
            captured["fs"] = list(args[2])
            return md

        script = [{"t": i * 2.0, "speaker": "A", "text": t, "words": []} for i, t in enumerate(script_lines)]
        # idx fake: iteravel de units (sentence_changes itera); vazio = sem mudanca.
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
            mock.patch("factories.edit.scorecard.hook_text", return_value=hook_text),
            mock.patch("factories.edit.seams.dead_air_gaps", return_value=[]),
            mock.patch.object(preflight, "findings", return_value=list(initial_findings)),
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
        for p in patches:
            p.start()
        try:
            with self.assertRaises(SystemExit) as cm:
                helpers._preflight(c, spec, recipe, words, out_dir, a, policy=policy)
            # preflight_only sem erro deve sair com 0
            self.assertEqual(cm.exception.code, 0)
        finally:
            for p in reversed(patches):
                p.stop()
        return captured["fs"], captured["md"]

    def test_wiring_anexa_aviso_promessa_e_checklist_no_markdown(self):
        with tempfile.TemporaryDirectory() as td:
            fs, md = self._run(
                Path(td),
                initial_findings=[],
                script_lines=["This is something they could do.", "He said it was wild."],
                hook_text="This is something they could do.",
                spec_hook=["This is something crazy"],
            )
        codigos = [f["codigo"] for f in fs]
        self.assertTrue(any(c.startswith("promessa_") for c in codigos))
        promessa = [f for f in fs if str(f.get("codigo", "")).startswith("promessa_")]
        self.assertTrue(promessa)
        self.assertTrue(all(f["nivel"] == "AVISO" for f in promessa))
        self.assertIn("Checklist promessa/1s", md)

    def test_wiring_deduplica_overlap_com_pronome_sem_referente(self):
        with tempfile.TemporaryDirectory() as td:
            fs, _md = self._run(
                Path(td),
                initial_findings=[{"nivel": "ERRO", "codigo": "pronome_sem_referente", "t": 0.0, "msg": "pronome sem referente"}],
                script_lines=["This is something they could do.", "He said it was wild."],
                hook_text="This is something they could do.",
                spec_hook=["This is something crazy"],
            )
        codigos = [f["codigo"] for f in fs]
        # o ERRO original permanece
        self.assertIn("pronome_sem_referente", codigos)
        # o AVISO do viewer-promise que sobrepoe pronome_sem_referente nao deve duplicar
        self.assertNotIn("promessa_pronome_orfao", codigos)

    def test_wiring_deduplica_overlap_com_referente_ambiguo(self):
        with tempfile.TemporaryDirectory() as td:
            fs, _md = self._run(
                Path(td),
                initial_findings=[{"nivel": "ERRO", "codigo": "referente_ambiguo", "t": 0.0, "msg": "referente ambiguo"}],
                script_lines=["This is something they could do.", "He said it was wild."],
                hook_text="This is something they could do.",
                spec_hook=["This is something crazy"],
            )
        codigos = [f["codigo"] for f in fs]
        self.assertIn("referente_ambiguo", codigos)
        # promessa_deictico_sem_referente sobrepoe com referente_ambiguo -> dedup
        self.assertNotIn("promessa_deictico_sem_referente", codigos)


if __name__ == "__main__":
    unittest.main()
