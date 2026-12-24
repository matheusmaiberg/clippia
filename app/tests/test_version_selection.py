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

from core.cliplayout import promoted_clip, sole_version_spec  # noqa: E402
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
                "schema": "clip/1", "recipe": "podcasts/cheio/limpa", "campaign": "tmp",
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
        # Fluxo novo (F4): o alias delega ao post-build, que semeia `_fontes/post.yaml` do spec
        # promovido. O spec da fixture não tem caption/description/keywords/cta, então o `seed`
        # chama `compose` preguiçoso (descrição/tags/comentário) — `seen` ainda pina a versão.
        seen = []

        def compose(spec, words, policy=None, brands=None):
            seen.append(spec["title"])
            return {"findings": [], "title": spec["title"],
                    "description": f"{spec['title']} story from the stream today.",
                    "tags": ["promoted"], "hashtags": ["DoubleCoverage"],
                    "pinned_comment": "Question?"}

        # O spec mínimo da fixture não tinha `id`; o contrato post/1 exige clip ^C\d+$
        # (spec real clip/1 sempre tem id) — completa só o promovido, sem tocar o rascunho.
        spec_e = self.folder / "_fontes" / "e" / "clip.json"
        dados_e = json.loads(spec_e.read_text(encoding="utf-8"))
        dados_e["id"] = "C02"
        spec_e.write_text(json.dumps(dados_e), encoding="utf-8")
        args = Namespace(campaign="tmp", clip="C02", all=False)
        with mock.patch.object(edit_cli.Campaign, "find", return_value=self.c), \
             mock.patch("factories.edit.resolve.load_words", return_value=[]), \
             mock.patch("factories.edit.seo.compose", side_effect=compose), \
             contextlib.redirect_stdout(io.StringIO()):
            edit_cli.cmd_post_seo(args)
        self.assertEqual(seen, ["PROMOTED"])
        from factories.edit import post_io
        post_yaml = self.folder / "_fontes" / "post.yaml"
        self.assertTrue(post_yaml.is_file())
        self.assertFalse((self.folder / "seo.md").exists())
        post = post_io.load_post(self.folder)
        self.assertEqual(post["titulo"], "PROMOTED")
        self.assertEqual(post["base"]["versao"], "e")

    def test_post_send_dry_run_nao_mistura_mp4_e_texto_de_versoes(self):
        self.pack("e", "TEXTO PROMOVIDO #DoubleCoverage")
        self.pack("g", "TEXTO RASCUNHO #DoubleCoverage")
        args = Namespace(campaign="tmp", clip="C02", episode="", platforms="instagram", integration="",
                         when="+12m", public=False, private=False, confirm=False, again=False, ignore_preflight=False)
        with mock.patch.object(PS, "_canais", return_value={"ig1": "instagram"}), \
             mock.patch.object(PS, "_canais_detalhados", return_value={
                 "canais": {"ig1": "instagram"},
                 "detalhes": [{"id": "ig1", "plataforma": "instagram", "nome": "", "perfil": "", "username": ""}],
                 "grupo": {"id": "g1", "name": "Temp"}, "avisos": []}), \
             contextlib.redirect_stdout(io.StringIO()) as out:
            PS.cmd_post_send(args, self.c)
        text = out.getvalue()
        self.assertIn("simple-e.mp4", text)
        self.assertIn("TEXTO PROMOVIDO #DoubleCoverage", text)
        self.assertNotIn("TEXTO RASCUNHO", text)
        self.assertIn("DRY-RUN: nada enviado", text)


class SoleVersionSpecTests(unittest.TestCase):
    """Rodada guillaume: spec sem render (sem saida.json) era invisível a faces/track."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name) / "cortes" / "001 Teste"
        vdir = self.folder / "_fontes" / "b"
        vdir.mkdir(parents=True)
        (vdir / "clip.yaml").write_text("schema: clip/1\n", encoding="utf-8")

    def test_unica_versao_sem_saida_e_resolvida(self):
        self.assertIsNone(promoted_clip(self.folder))
        achado = sole_version_spec(self.folder)
        self.assertIsNotNone(achado)
        self.assertEqual(achado.name, "clip.yaml")
        self.assertEqual(achado.parent.name, "b")

    def test_duas_versoes_sem_promocao_nao_adivinha(self):
        vdir2 = self.folder / "_fontes" / "c"
        vdir2.mkdir(parents=True)
        (vdir2 / "clip.json").write_text("{}", encoding="utf-8")
        self.assertIsNone(sole_version_spec(self.folder))


if __name__ == "__main__":
    unittest.main()
