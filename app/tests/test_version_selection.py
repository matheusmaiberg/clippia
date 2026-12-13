"""Regressões: spec, MP4 e texto devem vir da mesma versão promovida."""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.cliplayout import promoted_clip  # noqa: E402
from core.paths import Campaign  # noqa: E402
from factories.campaign import postsend as PS  # noqa: E402
from factories.edit import cli as edit_cli  # noqa: E402


class PromotedSelectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.folder = self.root / "cortes" / "002 Teste"
        for version, title in (("e", "PROMOTED"), ("g", "DRAFT")):
            vdir = self.folder / "_fontes" / version
            vdir.mkdir(parents=True)
            (vdir / "clip.json").write_text(json.dumps({
                "schema": "clip/1", "recipe": "podcasts/simple/plus", "campaign": "tmp",
                "episode": "ep001", "segments": [[0, 10]], "title": title,
            }), encoding="utf-8")
        (self.folder / "_fontes" / "e" / "saida.json").write_text(json.dumps({
            "schema": "saida/1", "version": "e", "recipe": "simple-e",
            "promoted_at": "2026-12-11T22:39:00", "layout": "novo",
        }), encoding="utf-8")
        (self.folder / "simple-e.mp4").write_bytes(b"e")
        (self.folder / "simple-g.mp4").write_bytes(b"g")
        os.utime(self.folder / "simple-e.mp4", (1, 1))
        os.utime(self.folder / "simple-g.mp4", (2, 2))  # mtime mais novo NÃO pode vencer a promoção
        (self.root / ".clippia").mkdir()
        (self.root / ".clippia" / "campanha.json").write_text(json.dumps({"hashtags_base": ["DoubleCoverage"]}), encoding="utf-8")
        self.c = Campaign(self.root)

    def pack(self, version: str, text: str):
        (self.folder / "_fontes" / version / "clip.post.json").write_text(json.dumps({
            "caption_short": text, "youtube_description": text, "titles": ["Title"],
            "cta_question": "Question?",
        }), encoding="utf-8")

    def test_saida_e_mp4_promovido_vencem_ordem_alfabetica_e_mtime(self):
        spec, saida, mp4 = promoted_clip(self.folder)
        self.assertEqual(spec.parent.name, "e")
        self.assertEqual(saida["version"], "e")
        self.assertEqual(mp4.name, "simple-e.mp4")

    def test_post_seo_usa_spec_promovido_nao_rascunho_g(self):
        seen = []

        def compose(spec, words, policy=None):
            seen.append(spec["title"])
            return {"findings": [], "title": spec["title"], "tags": []}

        args = Namespace(campaign="tmp", clip="C02", all=False)
        with mock.patch.object(edit_cli.Campaign, "find", return_value=self.c), \
             mock.patch("factories.edit.resolve.load_words", return_value=[]), \
             mock.patch("factories.edit.seo.compose", side_effect=compose), \
             mock.patch("factories.edit.seo.render_md", return_value="seo\n"):
            edit_cli.cmd_post_seo(args)
        self.assertEqual(seen, ["PROMOTED"])

    def test_post_send_dry_run_nao_mistura_mp4_e_texto_de_versoes(self):
        self.pack("e", "TEXTO PROMOVIDO #DoubleCoverage")
        self.pack("g", "TEXTO RASCUNHO #DoubleCoverage")
        args = Namespace(campaign="tmp", clip="C02", episode="", platforms="instagram", integration="",
                         when="+12m", public=False, private=False, confirm=False, again=False, ignore_preflight=False)
        with mock.patch.object(PS, "_canais", return_value={"ig1": "instagram"}), \
             contextlib.redirect_stdout(io.StringIO()) as out:
            PS.cmd_post_send(args, self.c)
        text = out.getvalue()
        self.assertIn("simple-e.mp4", text)
        self.assertIn("TEXTO PROMOVIDO #DoubleCoverage", text)
        self.assertNotIn("TEXTO RASCUNHO", text)
        self.assertIn("DRY-RUN: nada enviado", text)


if __name__ == "__main__":
    unittest.main()
