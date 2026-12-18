"""Testes do contexto pós-transcrição (documentos/contexto-<ep>.md)."""
import argparse
import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.paths import Campaign  # noqa: E402
from factories.context import context as C  # noqa: E402
from factories.context import cli as context_cli  # noqa: E402


def _mk_campaign(tmp: Path) -> Campaign:
    root = tmp / "campanha-teste"
    (root / "bruto").mkdir(parents=True)
    (root / "cortes").mkdir()
    (root / "transcricao").mkdir()
    (root / "documentos").mkdir()
    return Campaign(root)


def _write_transcript(c: Campaign, episode: str = "episodio", *, txt: bool = True, js: bool = True):
    segs = [
        {"id": 0, "start": 0.0, "end": 12.0, "text": "Welcome to the show. Today we talk with Mike Tyson about boxing."},
        {"id": 1, "start": 12.0, "end": 35.0, "text": "Mike Tyson says the best punch is the one you never see coming."},
        {"id": 2, "start": 35.0, "end": 70.0, "text": "How did you train for that fight? It was insane."},
        {"id": 3, "start": 310.0, "end": 340.0, "text": "He made 10 million dollars in one night. Nobody expected that."},
        {"id": 4, "start": 340.0, "end": 380.0, "text": "The secret was discipline and timing."},
    ]
    obj = {"duration": 400.0, "segments": segs}
    if js:
        (c.transcricao / f"{episode}.json").write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    if txt:
        txt_lines = "\n".join(f"[{s['id']}|{s['start']:.1f}] {s['text']}" for s in segs) + "\n"
        (c.transcricao / f"{episode}.txt").write_text(txt_lines, encoding="utf-8")
    return obj


class ContextDeterministicTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ctx_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.c = _mk_campaign(self.tmp)

    def test_load_source_prefers_txt_fallback_json(self):
        obj = _write_transcript(self.c, "ep1", txt=True, js=True)
        src = C.load_source(self.c, "ep1")
        self.assertEqual(src["episode"], "ep1")
        self.assertIn("transcricao/ep1.txt", src["source"].replace("\\", "/"))
        self.assertIn("Mike Tyson", src["text"])
        self.assertEqual(len(src["segments"]), len(obj["segments"]))

        # remove txt => fallback json
        (self.c.transcricao / "ep1.txt").unlink()
        src2 = C.load_source(self.c, "ep1")
        self.assertIn("ep1.json", src2["source"])
        self.assertIn("Mike Tyson", src2["text"])

    def test_build_deterministic_has_minimum_sections(self):
        _write_transcript(self.c, "ep1")
        src = C.load_source(self.c, "ep1")
        data = C.build_deterministic(src, self.c.name, episode_map=None)
        self.assertEqual(data["schema"], "context/1")
        self.assertEqual(data["origem"], "deterministico")
        self.assertTrue(data["resumo"])
        self.assertGreaterEqual(len(data["topicos"]), 1)
        self.assertGreaterEqual(len(data["claims_fortes"]), 1)
        self.assertGreaterEqual(len(data["termos_pesquisa"]), 1)
        # nomes citados devem aparecer (Mike Tyson aparece repetido)
        nomes = [p["nome"] for p in data["pessoas"]]
        self.assertTrue(any("Mike Tyson" in n for n in nomes))
        self.assertTrue(data["limitacoes"])

    def test_render_md_is_structured(self):
        _write_transcript(self.c, "ep1")
        src = C.load_source(self.c, "ep1")
        data = C.build_deterministic(src, self.c.name, None)
        md = C.render_md(data)
        for heading in ["# Contexto do episódio", "## Resumo", "## Tópicos comentados",
                        "## Pessoas / entidades citadas", "## Claims / frases fortes",
                        "## Termos de pesquisa sugeridos", "## Oportunidades de engajamento",
                        "## Limitações / confiança"]:
            self.assertIn(heading, md)
        self.assertIn("Origem: deterministico", md)
        self.assertIn("Mike Tyson", md)

    def test_run_best_effort_falls_back_when_ai_unavailable(self):
        _write_transcript(self.c, "ep1")
        # make_client raises (no catalog/key) => fallback deterministico
        with mock.patch("core.llm_setup.make_client", side_effect=SystemExit("sem catalogo")):
            res = C.run_best_effort(self.c, "ep1", reason="teste", log=lambda *a: None)
        self.assertIsNotNone(res)
        self.assertEqual(res["origem"], "deterministico")
        p = Path(res["path"])
        self.assertTrue(p.exists())
        md = p.read_text(encoding="utf-8")
        self.assertIn("Origem: deterministico", md)
        self.assertIn("fallback determinístico", md.lower())

    def test_run_best_effort_never_raises_on_missing_transcript(self):
        # no transcript file at all
        res = C.run_best_effort(self.c, "ep_inexistente", reason="teste", log=lambda *a: None)
        self.assertIsNone(res)

class ContextHookTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ctx_hook_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.c = _mk_campaign(self.tmp)

    def _args(self, **kw):
        base = dict(campaign="campanha-teste", episode="ep1", wav="", name="", model="medium.en",
                    threads=4, batched=False, limit=0, hotwords="", block=300, tag="",
                    repair_gaps=False, apply=False)
        base.update(kw)
        return argparse.Namespace(**base)

    def test_transcribe_hook_calls_context_best_effort(self):
        from factories.transcribe import cli as tcli
        _write_transcript(self.c, "ep1", txt=False, js=False)  # not needed, run is mocked
        fake_run = mock.Mock(return_value={"segments": 10, "duration": 100.0, "blocks": 1, "blocks_dir": "x"})
        # create a fake wav so resolve_paths doesn't fail
        wav = self.c.transcricao / "audio" / "ep1.wav"
        wav.parent.mkdir(parents=True, exist_ok=True)
        wav.write_bytes(b"RIFF")

        with mock.patch.object(Campaign, "find", classmethod(lambda cls, name: self.c)), \
             mock.patch("factories.transcribe.transcribe.run", fake_run), \
             mock.patch("core.hashing.sha1_file", return_value="deadbeef"), \
             mock.patch("factories.context.context.run_best_effort", return_value={"path": "x"}) as hook:
            r = tcli.cmd_transcribe(self._args(wav=str(wav)))
        self.assertEqual(r["segmentos"], 10)
        hook.assert_called_once()
        self.assertEqual(hook.call_args.kwargs.get("reason"), "pos-transcricao")

    def test_transcribe_hook_does_not_run_for_tag_or_limit(self):
        from factories.transcribe import cli as tcli
        fake_run = mock.Mock(return_value={"segments": 0, "duration": 10.0, "blocks": 1, "blocks_dir": "x"})
        wav = self.c.transcricao / "audio" / "ep1.wav"
        wav.parent.mkdir(parents=True, exist_ok=True)
        wav.write_bytes(b"RIFF")
        with mock.patch.object(Campaign, "find", classmethod(lambda cls, name: self.c)), \
             mock.patch("factories.transcribe.transcribe.run", fake_run), \
             mock.patch("core.hashing.sha1_file", return_value="deadbeef"), \
             mock.patch("factories.context.context.run_best_effort") as hook:
            tcli.cmd_transcribe(self._args(wav=str(wav), tag="exp1"))
            tcli.cmd_transcribe(self._args(wav=str(wav), limit=30.0))
        hook.assert_not_called()

    def test_transcribe_hook_failure_does_not_break_transcribe(self):
        from factories.transcribe import cli as tcli
        fake_run = mock.Mock(return_value={"segments": 5, "duration": 50.0, "blocks": 1, "blocks_dir": "x"})
        wav = self.c.transcricao / "audio" / "ep1.wav"
        wav.parent.mkdir(parents=True, exist_ok=True)
        wav.write_bytes(b"RIFF")

        def boom(*a, **k):
            raise RuntimeError("boom")

        with mock.patch.object(Campaign, "find", classmethod(lambda cls, name: self.c)), \
             mock.patch("factories.transcribe.transcribe.run", fake_run), \
             mock.patch("core.hashing.sha1_file", return_value="deadbeef"), \
             mock.patch("factories.context.context.run_best_effort", side_effect=boom):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                r = tcli.cmd_transcribe(self._args(wav=str(wav)))
        self.assertEqual(r["segmentos"], 5)  # transcribe result preserved
        self.assertIn("aviso", buf.getvalue().lower())


class ContextCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ctx_cli_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.c = _mk_campaign(self.tmp)
        _write_transcript(self.c, "ep1")
        patcher = mock.patch.object(Campaign, "find", classmethod(lambda cls, name: self.c))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_cmd_context_no_ai_creates_file(self):
        a = argparse.Namespace(campaign="campanha-teste", episode="ep1", provider="nvidia",
                               model="", session_limit=2, timeout=120.0, no_ai=True)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            r = context_cli.cmd_context(a)
        self.assertTrue(Path(r["path"]).exists())
        self.assertEqual(r["origem"], "deterministico")
        md = Path(r["path"]).read_text(encoding="utf-8")
        self.assertIn("## Tópicos comentados", md)
        self.assertIn("contexto:", buf.getvalue())
