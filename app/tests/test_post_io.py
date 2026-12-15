"""post_io (F3): I/O fino do arquivo único `_fontes/post.yaml` + `post.md` derivado."""
import copy
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import yamlstrict  # noqa: E402
from core.hashing import sha1_file  # noqa: E402
from core.policy import CampaignPolicy  # noqa: E402
from factories.edit import post, post_io  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures" / "post"
POLICY = CampaignPolicy(name="david-benavidez", hashtags_base=("DoubleCoverage",), marcas_bloqueadas=("Nike",),
                        checklist=("- [ ] Legenda com #DoubleCoverage", "- [ ] Texto de tela em inglês", "- [ ] Sem IA, sem botting, sem imagem negativa"))


def spec_c08() -> dict:
    return json.loads((FIXTURES / "clip_c08.json").read_text(encoding="utf-8"))


class PostIo(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.folder = self.tmp / "008 Teste"
        self.folder.mkdir(parents=True)
        self.spec = spec_c08()
        self.spec_path = self._escreve_spec("g", self.spec, saida=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _escreve_spec(self, versao, spec, *, saida=False, promoted_at="2026-12-10T00:00:00"):
        vdir = self.folder / "_fontes" / versao
        vdir.mkdir(parents=True, exist_ok=True)
        sp = vdir / "clip.yaml"
        yamlstrict.write_canonical(sp, spec)
        if saida:
            # `promoted_clip` reconhece a promovida pelo MP4 na raiz (`<receita>.mp4`)
            # e desempata por `promoted_at`; sem o MP4, 2 registros não resolvem.
            (self.folder / f"receita-{versao}.mp4").write_bytes(b"fake")
            (vdir / "saida.json").write_text(json.dumps({"promoted_at": promoted_at, "recipe": f"receita-{versao}"}), encoding="utf-8")
        return sp

    def _ensure(self, spec=None, versao="g", spec_path=None, policy=POLICY):
        return post_io.ensure(None, self.folder, self.spec if spec is None else spec, versao,
                              self.spec_path if spec_path is None else spec_path, policy, [], [])

    def test_ensure_cria_post_yaml_e_md_derivado(self):
        criado_post, criado, avisos = self._ensure()
        self.assertTrue(criado)
        self.assertIsNotNone(criado_post)
        self.assertEqual([f for f in avisos if f["nivel"] == "ERRO"], [])
        caminho = post_io.post_path(self.folder)
        self.assertEqual(caminho, self.folder / "_fontes" / "post.yaml")
        self.assertTrue(caminho.is_file())
        carregado = post_io.load_post(self.folder)
        self.assertEqual(carregado, criado_post)
        self.assertEqual([f for f in post.validate(carregado, POLICY) if f["nivel"] == "ERRO"], [])
        self.assertEqual(carregado["base"]["versao"], "g")
        self.assertEqual(carregado["base"]["clip_json"], "clip.yaml")
        self.assertEqual(carregado["base"]["clip_json_sha1"], sha1_file(self.spec_path))
        r = post_io.write_md(self.folder, carregado)
        self.assertEqual(r, {"escrito": True, "motivo": "ok"})
        self.assertEqual((self.folder / "post.md").read_bytes(), post.render_md(carregado).encode("utf-8"))

    def test_ensure_nao_sobrescreve_existente(self):
        primeiro, criado1, _ = self._ensure()
        self.assertTrue(criado1)
        antes = post_io.post_path(self.folder).read_bytes()
        spec2 = {**self.spec, "title": "Outro titulo qualquer"}
        segundo, criado, avisos = self._ensure(spec=spec2)
        self.assertFalse(criado)
        self.assertEqual(segundo, primeiro)
        self.assertEqual(post_io.post_path(self.folder).read_bytes(), antes)
        self.assertIn("post_stale", [f["codigo"] for f in avisos])

    def test_ensure_existente_invalido_vira_achado(self):
        # YAML válido, post/1 estruturalmente inválido: `stale` levantaria KeyError/AttributeError;
        # `ensure` deve devolver o post como está + achado ERRO, sem levantar.
        for nome, invalido in (("sem_base", {"schema": "post/1", "titulo": "x"}),
                               ("base_tipo_errado", {"schema": "post/1", "titulo": "x", "base": "abc"})):
            with self.subTest(nome=nome):
                yamlstrict.write_canonical(post_io.post_path(self.folder), invalido)
                antes = post_io.post_path(self.folder).read_bytes()
                existente, criado, avisos = self._ensure()
                self.assertFalse(criado)
                self.assertEqual(existente, invalido)
                self.assertEqual(post_io.post_path(self.folder).read_bytes(), antes)
                erros = [f for f in avisos if f["nivel"] == "ERRO"]
                self.assertEqual([(f["codigo"], f["caminho"]) for f in erros], [("post_invalido", "$.base")], avisos)
                self.assertTrue(erros[0]["msg"])

    def test_ensure_semente_invalida_nao_grava(self):
        policy = CampaignPolicy(name="outra-campanha", hashtags_base=("campanha",))
        spec = {**self.spec, "caption_short": "Benavidez knocked out a champion #boxing",
                "description_yt": "Benavidez knocked out a champion #boxing"}
        criado_post, criado, avisos = self._ensure(spec=spec, policy=policy)
        self.assertIsNone(criado_post)
        self.assertFalse(criado)
        self.assertIn("hashtag_obrigatoria", [f["codigo"] for f in avisos])
        self.assertFalse(post_io.post_path(self.folder).exists())

    def test_write_md_respeita_md_manual(self):
        criado_post, _, _ = self._ensure()
        manual = b"post escrito a mao, sem cabecalho\n"
        (self.folder / "post.md").write_bytes(manual)
        r = post_io.write_md(self.folder, criado_post)
        self.assertEqual(r, {"escrito": False, "motivo": "post_md_manual"})
        self.assertEqual((self.folder / "post.md").read_bytes(), manual)
        r2 = post_io.write_md(self.folder, criado_post, force=True)
        self.assertEqual(r2, {"escrito": True, "motivo": "ok"})
        self.assertEqual((self.folder / "post.md").read_bytes(), post.render_md(criado_post).encode("utf-8"))

    def test_write_md_crlf_eh_manual(self):
        criado_post, _, _ = self._ensure()
        crlf = post.render_md(criado_post).replace("\n", "\r\n").encode("utf-8")
        (self.folder / "post.md").write_bytes(crlf)
        r = post_io.write_md(self.folder, criado_post)
        self.assertEqual(r, {"escrito": False, "motivo": "post_md_manual"})
        self.assertEqual((self.folder / "post.md").read_bytes(), crlf)

    def test_vigente_sem_base_determinavel(self):
        self._escreve_spec("h", self.spec)                       # 2ª versão, nenhum saida.json novo
        (self.folder / "_fontes" / "g" / "saida.json").unlink()  # g também sem saida
        self.assertIsNone(post_io.vigente(self.folder))

    def test_vigente_usa_promovida_e_unica_sem_saida(self):
        sp_h = self._escreve_spec("h", self.spec, saida=True, promoted_at="2026-12-11T00:00:00")
        versao, caminho = post_io.vigente(self.folder)
        self.assertEqual((versao, caminho), ("h", sp_h))
        (self.folder / "_fontes" / "h" / "saida.json").unlink()
        (self.folder / "_fontes" / "g" / "saida.json").unlink()
        self.assertIsNone(post_io.vigente(self.folder))          # 2 versões sem saida: não adivinha
        shutil.rmtree(self.folder / "_fontes" / "h")
        self.assertEqual(post_io.vigente(self.folder), ("g", self.spec_path))

    def test_vigente_legado_direto(self):
        legado = self.folder / "_fontes" / "clip.yaml"
        yamlstrict.write_canonical(legado, self.spec)
        shutil.rmtree(self.folder / "_fontes" / "g")
        self.assertEqual(post_io.vigente(self.folder), ("", legado))

    def test_load_post_yaml_quebrado_recusa_nomeado(self):
        caminho = post_io.post_path(self.folder)
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_bytes(b"schema: [post/1\n")
        with self.assertRaises(SystemExit) as cm:
            post_io.load_post(self.folder)
        self.assertIn(str(caminho), str(cm.exception.code))

    def test_refresh_base_recalcula_sem_mutar(self):
        criado_post, _, _ = self._ensure()
        antes = copy.deepcopy(criado_post)
        spec2 = {**self.spec, "title": "Titulo novo do clip vigente"}
        self._escreve_spec("g", spec2)
        novo = post_io.refresh_base(criado_post, spec2, "g", self.spec_path)
        self.assertEqual(criado_post, antes)
        self.assertEqual(novo["base"]["versao"], "g")
        self.assertEqual(novo["base"]["clip_json"], "clip.yaml")
        self.assertEqual(novo["base"]["clip_json_sha1"], sha1_file(self.spec_path))
        self.assertEqual(novo["base"]["texto_sha1"], post.texto_sha1(spec2))
        self.assertEqual(novo["origem"]["gerado_por"], "usuario")
        self.assertEqual(novo["origem"]["conteudo_sha1"], post.conteudo_sha1(novo))
        self.assertEqual(post.stale(novo, spec2), [])


if __name__ == "__main__":
    unittest.main()
