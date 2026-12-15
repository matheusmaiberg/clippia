"""Regressão: o nome promovido do render leva a versão UMA vez (`cheio-limpa-a.mp4`, nunca `-a-a`).

O render grava a versão já dentro do stem (`core.naming.output_stem`) e o bloco de
promoção do layout novo concatenava a versão de novo. Também cobria a detecção da
versão anterior: o regex partia de um stem já versionado e nunca encontrava nada,
deixando os MP4 antigos empilhados na raiz.
"""
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.edit import render

RECEITA = "podcasts/cheio/limpa"


class RenderNamingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name) / "001 clipe"        # layout novo: "NNN Título"
        self.out.mkdir()

    def test_versao_a_nao_duplica_no_nome(self):
        mp4, md = render.promoted_paths(self.out, RECEITA, "a")
        self.assertEqual(mp4.name, "cheio-limpa-a.mp4")
        self.assertEqual(md.name, "cheio-limpa-a.md")
        self.assertEqual(mp4.parent, self.out)
        self.assertFalse((self.out / "cheio-limpa-a-a.mp4").exists())

    def test_versao_v1_nao_duplica_no_nome(self):
        mp4, md = render.promoted_paths(self.out, RECEITA, "v1")
        self.assertEqual(mp4.name, "cheio-limpa-v1.mp4")
        self.assertEqual(md.name, "cheio-limpa-v1.md")

    def test_detecta_versao_anterior_sem_versao_no_regex(self):
        (self.out / "cheio-limpa-a.mp4").write_bytes(b"a")
        self.assertEqual(render.previous_version_in(self.out, RECEITA), "a")
        # A versão atual já está na raiz quando a promoção roda: não pode ser rebaixada.
        self.assertEqual(render.previous_version_in(self.out, RECEITA, skip="a"), "")

    def test_detecta_versao_numerica_anterior(self):
        (self.out / "cheio-limpa-v1.mp4").write_bytes(b"v1")
        self.assertEqual(render.previous_version_in(self.out, RECEITA), "v1")

    def test_render_b_rebaixa_a_para_fontes(self):
        (self.out / "cheio-limpa-a.mp4").write_bytes(b"a")
        (self.out / "cheio-limpa-a.md").write_text("# a", encoding="utf-8")
        (self.out / "cheio-limpa-b.mp4").write_bytes(b"b")      # o que o ffmpeg acabou de gravar

        anterior = render.previous_version_in(self.out, RECEITA, skip="b")
        self.assertEqual(anterior, "a")
        info = render.demote_previous(self.out, RECEITA, anterior, campaign_root=Path(self.tmp.name))

        vdir_a = render.version_dir(self.out, "a")
        # E-lite: MP4 rebaixado sai da raiz para o cache por sha1 (não mais _fontes/<v>/); .md segue durável em _fontes/<v>/
        self.assertFalse((vdir_a / "cheio-limpa-a.mp4").exists())
        self.assertTrue((Path(self.tmp.name) / info["previous_mp4_cache"]).exists())
        self.assertEqual(info["previous_mp4_cache"], f".clippia/cache/mp4/{info['previous_mp4_sha1']}.mp4")
        self.assertTrue((vdir_a / "cheio-limpa-a.md").exists())
        self.assertFalse((self.out / "cheio-limpa-a.mp4").exists())
        self.assertFalse((self.out / "cheio-limpa-a.md").exists())

        # Promoção da versão b vai para a raiz.
        promovido, md_b = render.promoted_paths(self.out, RECEITA, "b")
        self.assertEqual(promovido.name, "cheio-limpa-b.mp4")
        self.assertTrue(promovido.exists())
        self.assertFalse((self.out / "cheio-limpa-b-b.mp4").exists())
        self.assertFalse(md_b.exists())                          # .md é gerado pelo render

    def test_versao_numerica_rebaixada_para_cache_mp4(self):
        (self.out / "cheio-limpa-v1.mp4").write_bytes(b"v1")
        anterior = render.previous_version_in(self.out, RECEITA, skip="a")
        self.assertEqual(anterior, "v1")
        info = render.demote_previous(self.out, RECEITA, anterior, campaign_root=Path(self.tmp.name))
        self.assertFalse((render.version_dir(self.out, "v1") / "cheio-limpa-v1.mp4").exists())
        self.assertTrue((Path(self.tmp.name) / info["previous_mp4_cache"]).is_file())
        self.assertFalse((self.out / "cheio-limpa-v1.mp4").exists())


if __name__ == "__main__":
    unittest.main()
