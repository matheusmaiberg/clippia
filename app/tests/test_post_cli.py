"""CLI `post-build`/`post-check` + alias `post-seo` (Task 5 / F4 do plano post-yaml-f3-f5).

Fixture temporária espelhando `test_clip_review`: campanha mínima em tmp,
clipe layout novo `008 Teste/_fontes/a/clip.json` com o spec completo de
`fixtures/post/clip_c08.json` (campos SEO preenchidos: a semente não precisa
de transcript). `Campaign.find` é trocado pela campanha temporária.
"""
import argparse
import contextlib
import hashlib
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
from factories.edit import cli as edit_cli  # noqa: E402
from factories.edit import post_io  # noqa: E402

FIXTURE_SPEC = Path(__file__).parent / "fixtures" / "post" / "clip_c08.json"


def _sha1_bytes(b: bytes) -> str:
    return hashlib.sha1(b).hexdigest()


class PostCliBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="post_cli_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        root = self.tmp / "campanha-teste"
        root.mkdir(parents=True)
        for sub in ("bruto", "cortes", "transcricao", "documentos"):
            (root / sub).mkdir()
        self.campaign = Campaign(root)
        # Clipe layout novo com versão única (vigente via sole_version_spec).
        self.folder = root / "cortes" / "008 Teste"
        self.vdir = self.folder / "_fontes" / "a"
        self.vdir.mkdir(parents=True)
        self.spec_path = self.vdir / "clip.json"
        self.spec = json.loads(FIXTURE_SPEC.read_text(encoding="utf-8"))
        self._gravar_spec()
        patcher = mock.patch.object(
            Campaign, "find", classmethod(lambda cls, name: self.campaign))
        patcher.start()
        self.addCleanup(patcher.stop)

    def _gravar_spec(self):
        self.spec_path.write_text(
            json.dumps(self.spec, ensure_ascii=False, indent=1), encoding="utf-8")

    def _args(self, **kw):
        base = dict(campaign="campanha-teste", clip="C08", all=False, refresh=False)
        base.update(kw)
        return argparse.Namespace(**base)

    def _run(self, fn, **kw):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            result = fn(self._args(**kw))
        return result, out.getvalue()

    @property
    def post_yaml(self) -> Path:
        return self.folder / "_fontes" / "post.yaml"

    @property
    def post_md(self) -> Path:
        return self.folder / "post.md"


class TestPostBuild(PostCliBase):
    def test_cria_post_yaml_e_md_sem_seo_md(self):
        result, out = self._run(edit_cli.cmd_post_build)
        self.assertEqual(result["total"], 1)
        self.assertTrue(self.post_yaml.is_file())
        self.assertTrue(self.post_md.is_file())
        self.assertFalse((self.folder / "seo.md").exists())
        post = post_io.load_post(self.folder)
        self.assertEqual(post["origem"]["gerado_por"], "render")
        self.assertEqual(post["titulo"], self.spec["title"])
        self.assertIn("GERADO de _fontes/post.yaml", self.post_md.read_text(encoding="utf-8"))

    def test_recusa_semente_invalida_sem_gravar(self):
        self.spec = {**self.spec, "title": "x" * 140}
        self._gravar_spec()
        with self.assertRaises(SystemExit) as cm:
            self._run(edit_cli.cmd_post_build)
        self.assertIn("schema_valor", str(cm.exception))
        self.assertFalse(self.post_yaml.exists())
        self.assertFalse(self.post_md.exists())

    def test_post_md_manual_previo_nao_e_tocado(self):
        manual = "# nota manual\n"
        self.post_md.write_text(manual, encoding="utf-8")
        _, out = self._run(edit_cli.cmd_post_build)
        self.assertTrue(self.post_yaml.is_file())
        self.assertEqual(self.post_md.read_text(encoding="utf-8"), manual)
        self.assertIn("[post_md_manual]", out)

    def test_edicao_manual_refresh_base_preserva_conteudo(self):
        self._run(edit_cli.cmd_post_build)
        post = post_io.load_post(self.folder)
        post["titulo"] = "Titulo editado a mao"
        post_io.save_post(self.folder, post)
        self._run(edit_cli.cmd_post_build)
        depois = post_io.load_post(self.folder)
        self.assertEqual(depois["titulo"], "Titulo editado a mao")
        self.assertEqual(depois["origem"]["gerado_por"], "usuario")
        self.assertIn("Titulo editado a mao", self.post_md.read_text(encoding="utf-8"))

    def test_refresh_em_origem_ia_recusa_sem_tocar(self):
        self._run(edit_cli.cmd_post_build)
        post = post_io.load_post(self.folder)
        post["origem"]["gerado_por"] = "ia"
        post_io.save_post(self.folder, post)
        antes_yaml = _sha1_bytes(self.post_yaml.read_bytes())
        antes_md = _sha1_bytes(self.post_md.read_bytes())
        for kw in ({}, {"refresh": True}):
            with self.subTest(kw=kw):
                with self.assertRaises(SystemExit) as cm:
                    self._run(edit_cli.cmd_post_build, **kw)
                self.assertIn("ia", str(cm.exception))
                # Remédio aware de origem: sem --regen re-deriva só o .md do cache;
                # --regen só para texto novo (a recusa em si não muda).
                self.assertIn("sem `--regen`", str(cm.exception))
                self.assertIn("swarm post --regen", str(cm.exception))
                self.assertEqual(_sha1_bytes(self.post_yaml.read_bytes()), antes_yaml)
                self.assertEqual(_sha1_bytes(self.post_md.read_bytes()), antes_md)

    def test_refresh_em_origem_usuario_recusa_sem_tocar(self):
        self._run(edit_cli.cmd_post_build)
        post = post_io.load_post(self.folder)
        post["titulo"] = "Titulo editado a mao"
        post_io.save_post(self.folder, post)
        self._run(edit_cli.cmd_post_build)  # vira origem usuario via refresh_base
        self.assertEqual(post_io.load_post(self.folder)["origem"]["gerado_por"], "usuario")
        antes = _sha1_bytes(self.post_yaml.read_bytes())
        with self.assertRaises(SystemExit):
            self._run(edit_cli.cmd_post_build, refresh=True)
        self.assertEqual(_sha1_bytes(self.post_yaml.read_bytes()), antes)

    def test_post_existente_invalido_recusa_sem_gravar(self):
        self._run(edit_cli.cmd_post_build)
        post = post_io.load_post(self.folder)
        post["titulo"] = "x" * 140
        post_io.save_post(self.folder, post)
        antes = _sha1_bytes(self.post_yaml.read_bytes())
        with self.assertRaises(SystemExit) as cm:
            self._run(edit_cli.cmd_post_build)
        self.assertIn("schema_valor", str(cm.exception))
        self.assertEqual(_sha1_bytes(self.post_yaml.read_bytes()), antes)

    def test_refresh_render_stale_resemeia_e_nao_stale_nada_faz(self):
        self._run(edit_cli.cmd_post_build)
        _, out = self._run(edit_cli.cmd_post_build, refresh=True)
        self.assertIn("nada a fazer", out)
        # Spec vigente muda um campo de texto: --refresh re-semeia (origem segue render).
        self.spec = {**self.spec, "title": "Titulo novo do spec vigente"}
        self._gravar_spec()
        self._run(edit_cli.cmd_post_build, refresh=True)
        post = post_io.load_post(self.folder)
        self.assertEqual(post["titulo"], "Titulo novo do spec vigente")
        self.assertEqual(post["origem"]["gerado_por"], "render")


    def test_regen_com_ia_indisponivel_faz_fallback_deterministico(self):
        """--regen sem IA disponível (ambiente de teste sem chave/catálogo) cai no determinístico."""
        self._run(edit_cli.cmd_post_build)
        post = post_io.load_post(self.folder)
        post["titulo"] = "Titulo manual"
        post_io.save_post(self.folder, post)
        # regen explícito sobrescreve conteúdo manual (IA indisponível => fallback determinístico)
        _, out = self._run(edit_cli.cmd_post_build, regen=True)
        depois = post_io.load_post(self.folder)
        self.assertEqual(depois["origem"]["gerado_por"], "render")
        self.assertEqual(depois["titulo"], self.spec["title"])
        self.assertIn("fallback determin", out.lower())

    def test_regen_sobrescreve_post_ia_quando_explicito(self):
        """Sem --regen IA é preservada (teste existente); com --regen explícito pode regenerar (fallback determinístico aqui)."""
        self._run(edit_cli.cmd_post_build)
        post = post_io.load_post(self.folder)
        post["origem"]["gerado_por"] = "ia"
        post["origem"]["modelo"] = "nvidia/test-model"
        post["origem"]["conteudo_sha1"] = post_io.post_contract.conteudo_sha1(post)
        post_io.save_post(self.folder, post)
        _, out = self._run(edit_cli.cmd_post_build, regen=True)
        depois = post_io.load_post(self.folder)
        self.assertEqual(depois["origem"]["gerado_por"], "render")
        self.assertIn("fallback determin", out.lower())

    def test_ai_erro_runtime_cai_no_fallback_deterministico(self):
        """IA tenta primeiro; erro de runtime (ex.: indisponível) => fallback determinístico, sem travar."""
        from factories.agents.swarm import postpack

        def boom(*a, **k):
            raise RuntimeError("nvidia indisponivel")

        fake_ctx = (object(), object(), Path(self.tmp) / "run")
        with mock.patch.object(edit_cli, "_post_ai_context", return_value=fake_ctx), \
                mock.patch.object(postpack, "_ai_generate", boom):
            result, out = self._run(edit_cli.cmd_post_build)
        self.assertEqual(result["total"], 1)
        post = post_io.load_post(self.folder)
        self.assertEqual(post["origem"]["gerado_por"], "render")
        self.assertEqual(post["titulo"], self.spec["title"])
        self.assertIn("fallback determin", out.lower())

    def test_ai_primeiro_quando_disponivel(self):
        """IA disponível: post-build usa IA primeiro (origem=ia), não o determinístico."""
        from factories.agents.swarm import postpack
        from factories.edit import post as post_contract
        from core.hashing import sha1_file
        from core.policy import FilePolicy

        policy = FilePolicy().load(self.campaign)
        spec = json.loads(self.spec_path.read_text(encoding="utf-8"))
        base = {"versao": "a", "clip_json": "clip.json", "clip_json_sha1": sha1_file(self.spec_path)}
        post_ia = post_contract.seed(spec, policy, words=[], creditos=[], base=base,
                                     agora="2026-01-01T00:00:00", recipe={}, gerado_por="ia")
        post_ia["titulo"] = "Titulo gerado por IA"
        post_ia["origem"] = {"gerado_por": "ia", "modelo": "nvidia/test-model", "prompt": "creator_v2",
                             "em": "2026-01-01T00:00:00", "conteudo_sha1": post_contract.conteudo_sha1(post_ia)}

        def fake_ai(*a, **k):
            return post_ia, {"avisos": [], "descartes": [], "model": "nvidia/test-model", "prompt": "creator_v2", "via": "ia"}

        fake_ctx = (object(), object(), Path(self.tmp) / "run")
        with mock.patch.object(edit_cli, "_post_ai_context", return_value=fake_ctx), \
                mock.patch.object(postpack, "_ai_generate", fake_ai):
            result, out = self._run(edit_cli.cmd_post_build)
        post = post_io.load_post(self.folder)
        self.assertEqual(post["origem"]["gerado_por"], "ia")
        self.assertEqual(post["titulo"], "Titulo gerado por IA")


class TestPostCheck(PostCliBase):
    def test_clipe_consistente_exit_zero_e_somente_leitura(self):
        self._run(edit_cli.cmd_post_build)
        antes = {str(p.relative_to(self.folder)): _sha1_bytes(p.read_bytes())
                 for p in sorted(self.folder.rglob("*")) if p.is_file()}
        result, _ = self._run(edit_cli.cmd_post_check)
        self.assertEqual(result["total"], 1)
        depois = {str(p.relative_to(self.folder)): _sha1_bytes(p.read_bytes())
                  for p in sorted(self.folder.rglob("*")) if p.is_file()}
        self.assertEqual(depois, antes)

    def test_sem_post_yaml_e_erro_post_ausente(self):
        with self.assertRaises(SystemExit) as cm:
            self._run(edit_cli.cmd_post_check)
        self.assertIn("post_ausente", str(cm.exception))

    def test_spec_editado_e_erro_post_stale_citando_campo(self):
        self._run(edit_cli.cmd_post_build)
        self.spec = {**self.spec, "title": "Titulo novo do spec vigente"}
        self._gravar_spec()
        with self.assertRaises(SystemExit) as cm:
            self._run(edit_cli.cmd_post_check)
        msg = str(cm.exception)
        self.assertIn("post_stale", msg)
        self.assertIn("title", msg)

    def test_post_md_editado_e_erro_post_md_divergente(self):
        self._run(edit_cli.cmd_post_build)
        self.post_md.write_text(self.post_md.read_text(encoding="utf-8") + "\nedicao manual\n",
                                encoding="utf-8")
        with self.assertRaises(SystemExit) as cm:
            self._run(edit_cli.cmd_post_check)
        msg = str(cm.exception)
        self.assertIn("post_md_divergente", msg)
        # Origem render (padrão da fixture): remédio segue post-build.
        self.assertIn("regenere com post-build", msg)
        self.assertNotIn("swarm post", msg)

    def test_post_md_ausente_origem_ia_indica_swarm_post_sem_regen(self):
        self._run(edit_cli.cmd_post_build)
        post = post_io.load_post(self.folder)
        post["origem"]["gerado_por"] = "ia"
        post_io.save_post(self.folder, post)
        self.post_md.unlink()
        with self.assertRaises(SystemExit) as cm:
            self._run(edit_cli.cmd_post_check)
        msg = str(cm.exception)
        self.assertIn("post_md_divergente", msg)
        # Origem ia: post-build recusa ia; sem --regen o swarm re-deriva só o .md (0 requisições).
        self.assertIn("origem ia", msg)
        self.assertIn("swarm post", msg)
        self.assertIn("sem `--regen`", msg)
        self.assertNotIn("regenere com post-build", msg)


class TestAliasPostSeo(PostCliBase):
    def test_post_seo_delega_e_nao_gera_seo_md(self):
        result, out = self._run(edit_cli.cmd_post_seo)
        self.assertIn("DEPRECADO: use post-build", out)
        self.assertEqual(result["total"], 1)
        self.assertTrue(self.post_yaml.is_file())
        self.assertTrue(self.post_md.is_file())
        self.assertFalse((self.folder / "seo.md").exists())

    def test_post_seo_sem_refresh_no_namespace(self):
        """Compat: namespace antigo (sem `refresh`) delega sem AttributeError."""
        a = argparse.Namespace(campaign="campanha-teste", clip="C08", all=False)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            edit_cli.cmd_post_seo(a)
        self.assertTrue(self.post_yaml.is_file())


if __name__ == "__main__":
    unittest.main()
