"""Fricções C16 (campanha patrick-bet-david): regressões dos 7 bloqueios de postagem.

1. ajuste autoral --titulo/--visibilidade no post-build (origem ia preservada, sem --regen)
2. _persistir_spec com --version explícita reutiliza a pasta não-entregue (sem proliferar letra)
3. post-check sem spec vigente (MP4 manual do Concat): AVISO, não ERRO
4. tela_cita_quem_ninguem_fala: primeiro nome único falado conta como nomeação
5. scan_clips ignora pastas _*() em silêncio
6. scraper: alvo Whop vira erro nomeado `alvo_whop` com o caminho reach-whop
7. gatilhos-draft: modo determinístico sem IA + teto reasoning=off/max_tokens no caminho IA
"""
import argparse
import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.paths import Campaign  # noqa: E402

FIXTURE_SPEC = Path(__file__).parent / "fixtures" / "post" / "clip_c08.json"


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="c16_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        root = self.tmp / "campanha-teste"
        root.mkdir(parents=True)
        for sub in ("bruto", "cortes", "transcricao", "documentos"):
            (root / sub).mkdir()
        self.campaign = Campaign(root)
        self.folder = root / "cortes" / "016 Teste"
        self.vdir = self.folder / "_fontes" / "a"
        self.vdir.mkdir(parents=True)
        self.spec_path = self.vdir / "clip.json"
        self.spec = json.loads(FIXTURE_SPEC.read_text(encoding="utf-8"))
        self.spec_path.write_text(json.dumps(self.spec, ensure_ascii=False, indent=1), encoding="utf-8")
        patcher = mock.patch.object(Campaign, "find", classmethod(lambda cls, name: self.campaign))
        patcher.start()
        self.addCleanup(patcher.stop)

    def _args(self, **kw):
        base = dict(campaign="campanha-teste", clip="C16", all=False, refresh=False, regen=False,
                    titulo=None, visibilidade=None, legenda_curta=None)
        base.update(kw)
        return argparse.Namespace(**base)

    def _run(self, fn, **kw):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            result = fn(self._args(**kw))
        return result, out.getvalue()


class TestAjusteAutoralECheckManual(_Base):
    def _post_ia(self):
        from factories.edit import cli as edit_cli, post_io
        self._run(edit_cli.cmd_post_build)
        post = post_io.load_post(self.folder)
        post["origem"] = {"gerado_por": "ia", "modelo": "nvidia/teste", "prompt": "creator_v2",
                          "em": post["origem"]["em"],
                          "conteudo_sha1": post_io.post_contract.conteudo_sha1(post)}
        post_io.save_post(self.folder, post)
        return post_io.load_post(self.folder)

    def test_titulo_hashtag_e_visibilidade_sem_regen_origem_preservada(self):
        from factories.edit import cli as edit_cli, post_io
        self._post_ia()
        result, _ = self._run(edit_cli.cmd_post_build,
                              titulo="LeBron SUCKS #DoubleCoverage", visibilidade="public")
        self.assertEqual(result["clipes"][0]["acao"], "ajuste_autoral")
        post = post_io.load_post(self.folder)
        self.assertEqual(post["titulo"], "LeBron SUCKS #DoubleCoverage")  # round-trip: '#' não vira comentário
        self.assertEqual(post["plataformas"]["youtube"]["visibilidade"], "public")
        self.assertEqual(post["origem"]["gerado_por"], "ia")  # origem preservada, sem virar usuario/regen
        self.assertEqual(post["origem"]["conteudo_sha1"], post_io.post_contract.conteudo_sha1(post))
        self.assertIn("LeBron SUCKS #DoubleCoverage", (self.folder / "post.md").read_text(encoding="utf-8"))

    def test_post_check_sem_spec_manual_e_aviso_nao_erro(self):
        from factories.edit import cli as edit_cli, post_io
        from core.policy import FilePolicy
        self._post_ia()
        self._run(edit_cli.cmd_post_build, titulo="LeBron SUCKS #DoubleCoverage", visibilidade="public")
        # MP4 manual do Concat: some o spec da factory, fica só o post autoral.
        shutil.rmtree(self.vdir)
        (self.folder / "timeline.mp4").write_bytes(b"fake")
        achados = post_io.check_post(self.folder, FilePolicy().load(self.campaign))
        self.assertFalse([f for f in achados if f["nivel"] == "ERRO"], achados)
        self.assertTrue(any(f["codigo"] == "sem_versao_vigente" and f["nivel"] == "AVISO" for f in achados))


class TestPersistirSpecVersaoExplicita(unittest.TestCase):
    def test_version_explicita_nao_entregue_reusa_pasta(self):
        from factories.edit import helpers
        with tempfile.TemporaryDirectory() as t:
            out = Path(t) / "016 X"
            out.mkdir(parents=True)
            p1 = helpers._persistir_spec(None, {"schema": "clip/1", "id": "C016", "mark": 1}, out, "a")
            p2 = helpers._persistir_spec(None, {"schema": "clip/1", "id": "C016", "mark": 2}, out, "a")
            self.assertEqual(p1, p2)
            self.assertEqual(p2.parent.name, "a")  # não proliferou para b/

    def test_version_entregue_bump_preservado(self):
        from factories.edit import helpers
        with tempfile.TemporaryDirectory() as t:
            out = Path(t) / "016 X"
            out.mkdir(parents=True)
            p1 = helpers._persistir_spec(None, {"schema": "clip/1", "id": "C016", "mark": 1}, out, "a")
            (out / "simple-a.mp4").write_bytes(b"entregue")
            p2 = helpers._persistir_spec(None, {"schema": "clip/1", "id": "C016", "mark": 2}, out, "a")
            self.assertNotEqual(p1, p2)
            self.assertEqual(p2.parent.name, "b")


class TestPrimeiroNome(unittest.TestCase):
    def test_nomeado_na_fala_primeiro_nome_unico(self):
        from factories.edit import people
        reg = {"lebron-james": {"nomes": ["LeBron James"], "pasta": None}}
        self.assertTrue(people.nomeado_na_fala("lebron-james", "LeBron sucks tonight", reg))
        self.assertFalse(people.nomeado_na_fala("lebron-james", "nobody here", reg))
        reg2 = {"lebron-james": {"nomes": ["LeBron James"], "pasta": None},
                "lebron-x": {"nomes": ["LeBron Cruz"], "pasta": None}}
        self.assertFalse(people.nomeado_na_fala("lebron-james", "LeBron sucks", reg2))  # ambíguo: não conta

    def test_tela_cita_sem_aviso_quando_so_primeiro_nome_e_falado(self):
        from factories.edit import preflight
        from factories.edit.timeline import Timeline
        reg = {"lebron-james": {"nomes": ["LeBron James"], "pasta": None}}
        words, t = [], 0.0
        for w in "LeBron sucks so bad he never wins".split():
            words.append({"w": " " + w, "s": t, "e": t + 0.4, "p": 1})
            t += 0.5
        sc = preflight.build_script({"cameras": [[0.0, t, 960.0]]}, words, Timeline([(0.0, t)], 1.0))
        fs = preflight.findings(sc, ["LEBRON JAMES"], reg)
        self.assertFalse(any(f["codigo"] == "tela_cita_quem_ninguem_fala" for f in fs), fs)


class TestScanSilencioso(unittest.TestCase):
    def test_pasta_underscore_ignorada_sem_warning(self):
        from core.cliplayout import scan_clips
        with tempfile.TemporaryDirectory() as t:
            cortes = Path(t) / "cortes"
            (cortes / "_arquivo").mkdir(parents=True)
            (cortes / "001 Um").mkdir(parents=True)
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                clips = scan_clips(Path(t))
            self.assertEqual([c.number for c in clips], [1])
            self.assertFalse([w for w in caught if "_arquivo" in str(w.message)], [str(w.message) for w in caught])


class TestClipAuditSpecRelativo(unittest.TestCase):
    def test_input_resolve_relativo_a_pasta_do_clipe(self):
        from factories.audit.cli import _input
        with tempfile.TemporaryDirectory() as t:
            root = Path(t) / "camp"
            clip = root / "cortes" / "016 X"
            spec = clip / "_fontes" / "a" / "clip.yaml"
            spec.parent.mkdir(parents=True)
            spec.write_text("schema: clip/1\n", encoding="utf-8")
            camp = argparse.Namespace(root=root)
            achado = _input(camp, "_fontes/a/clip.yaml", "--spec", bases=(clip, root))
            self.assertEqual(achado, spec)


class TestWhopAlvo(unittest.TestCase):
    URL = "https://reachclipping.whop.site/campaigns/prod_xMxN27KXTxNei"

    def test_detecta_url_e_id_whop(self):
        from scraper.sources.contentrewards import whop_campaign_id
        self.assertEqual(whop_campaign_id(self.URL), "prod_xMxN27KXTxNei")
        self.assertEqual(whop_campaign_id("prod_xMxN27KXTxNei"), "prod_xMxN27KXTxNei")
        self.assertIsNone(whop_campaign_id("https://contentrewards.com/c/campaigns/4ea59b0e-dce1-4e30-bec6-f80164410c89"))

    def test_collect_nomeia_caminho_whop(self):
        from scraper.sources.contentrewards import CollectionError, _resolve_target
        with self.assertRaises(CollectionError) as cm:
            _resolve_target(self.URL, "https://contentrewards.com")
        self.assertEqual(cm.exception.code, "alvo_whop")
        self.assertIn("reach-whop", str(cm.exception))
        self.assertIn("documentos/campanha.yaml", str(cm.exception))

    def test_tick_e_campanha_api_nomeiam_whop(self):
        from scraper.tick import external_id_do_target
        from scraper.campanha_api import CampanhaApiError, extrair_campaign_id
        with self.assertRaises(ValueError) as cm:
            external_id_do_target(self.URL)
        self.assertIn("alvo_whop", str(cm.exception))
        with self.assertRaises(CampanhaApiError) as cm2:
            extrair_campaign_id(self.URL)
        self.assertEqual(cm2.exception.code, "alvo_whop")


class TestGatilhosDraftBarato(unittest.TestCase):
    def test_deterministico_deriva_pessoas_e_eventos_da_transcricao(self):
        import yaml
        import factories.effects.cli as CLI
        palavras = []
        t = 0.0
        for frase in (["LeBron", "James", "sucks.", "LeBron", "James", "again."],
                      ["the", "knockout", "was", "huge.", "LeBron", "James", "smiled."]):
            for w in frase:
                palavras.append({"w": w, "s": t, "e": t + 0.3})
                t += 0.4
        fake_c = argparse.Namespace(name="patrick-bet-david")
        with mock.patch.object(CLI, "_carregar_transcricao_palavras", return_value=palavras):
            texto = CLI._rascunho_deterministico(fake_c, "episodio")
        dados = yaml.safe_load(texto)
        self.assertEqual(dados["origem"], "rascunho_deterministico_transcricao")
        self.assertTrue(any(p["nome"] == "LeBron James" and "LeBron" in p.get("alias", []) for p in dados["pessoas"]), dados)
        self.assertIn("knockout", dados["broll_eventos"])

    def test_ia_com_teto_e_sem_raciocinio(self):
        import factories.effects.cli as CLI
        capturado = {}

        class FakeClient:
            run_id = ""
            def complete(self, **kw):
                capturado.update(kw)
                return argparse.Namespace(text="schema: gatilhos/1\n")

        fake_c = argparse.Namespace(
            name="patrick-bet-david",
            documento=lambda nome: Path(self._nao_existe()),
        )
        with tempfile.TemporaryDirectory() as t:
            fake_c.documento = lambda nome: Path(t) / nome
            with mock.patch.object(CLI, "_carregar_transcricao_palavras", return_value=[]), \
                 mock.patch("core.llm_setup.make_client", return_value=(FakeClient(), None, "chave")):
                CLI._rascunho_ia(fake_c, "episodio")
        self.assertEqual(capturado["params"]["max_tokens"], 900)
        self.assertEqual(capturado["params"]["reasoning"], "off")
        self.assertLessEqual(len(capturado["user"]), 8000)

    def _nao_existe(self):
        return "nao-existe.yaml"


if __name__ == "__main__":
    unittest.main()
