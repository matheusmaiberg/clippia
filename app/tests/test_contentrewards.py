"""contentrewards: coleta SOMENTE LEITURA de links pós-post-send (RUN/SLEEP falsos, sem rede/Postiz real).
Fixtures no formato real observado: registro `.clippia/postiz/C##.json` + `posts:list`
{posts:[{id, publishDate, releaseURL, releaseId, state, error, integration:{id, providerIdentifier}}]}.
"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from argparse import Namespace
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.paths import Campaign  # noqa: E402
from factories.campaign import postsend as PS  # noqa: E402
from factories.campaign import contentrewards as CRN  # noqa: E402

DATA = "2026-12-14T17:56:13.000Z"
YT_ID = "fRUKgpnpzoU"


def _item(pid, pl, state="PUBLISHED", release_url=None, release_id=None, error=None):
    return {"id": pid, "publishDate": DATA, "releaseURL": release_url, "releaseId": release_id,
            "state": state, "error": error,
            "integration": {"id": f"int-{pl}", "providerIdentifier": pl, "name": pl}}


ITENS = [
    _item("post-yt", "youtube", release_url=f"https://www.youtube.com/watch?v={YT_ID}", release_id=YT_ID),
    _item("post-tt", "tiktok", state="ERROR", error="App not approved for public posting, contact support"),
    _item("post-ig", "instagram", release_url="https://www.instagram.com/reel/Dg8C9I7ytra/", release_id="18045351746839619"),
    _item("post-fb", "facebook", release_url="https://www.facebook.com/reel/1783176099447233", release_id="1783176099447233"),
]

REG = {"clip": "C005", "posts": [
    {"integracao": "int-youtube", "plataforma": "youtube", "data": DATA, "resposta": [{"postId": "post-yt", "integration": "int-youtube"}]},
    {"integracao": "int-tiktok", "plataforma": "tiktok", "data": DATA, "resposta": [{"postId": "post-tt", "integration": "int-tiktok"}]},
    {"integracao": "int-instagram", "plataforma": "instagram", "data": DATA, "resposta": [{"postId": "post-ig", "integration": "int-instagram"}]},
    {"integracao": "int-facebook", "plataforma": "facebook", "data": DATA, "resposta": [{"postId": "post-fb", "integration": "int-facebook"}]},
]}


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / "podcast" / "double-coverage" / "sean-omalley"
        (root / "cortes" / "005 Teste").mkdir(parents=True)
        (root / ".clippia" / "postiz").mkdir(parents=True)
        (root / ".clippia" / "postiz" / "C005.json").write_text(json.dumps(REG), encoding="utf-8")
        self.c = Campaign(root)
        self.chamadas, self.esperas = [], []
        self.itens_lists = None      # lista de respostas posts:list (pop por chamada; repete a última)
        self._run, self._sleep = PS.RUN, PS.SLEEP
        PS.RUN, PS.SLEEP = self.fake, self.esperas.append
        self._cmd, PS._comando = PS._comando, lambda exe: [exe]

    def tearDown(self):
        PS.RUN, PS.SLEEP, PS._comando = self._run, self._sleep, self._cmd
        self.tmp.cleanup()

    def fake(self, cmd, **kw):
        self.chamadas.append(cmd[1:])
        ok = lambda out, rc=0: SimpleNamespace(returncode=rc, stdout=out, stderr="")  # noqa: E731
        if cmd[1] == "posts:list":
            listas = self.itens_lists or [ITENS]
            itens = listas.pop(0) if len(listas) > 1 else listas[0]
            return ok("📋 posts\n" + json.dumps({"posts": itens}))
        if cmd[1] == "posts:missing":
            return ok("[]")
        return ok("", 1)

    def args(self, **kw):
        base = dict(campaign="sean-omalley", clip="C005", wait=0, interval=15, tiktok_url="")
        return Namespace(**{**base, **kw})

    def roda(self, **kw):
        with contextlib.redirect_stdout(io.StringIO()) as o:
            PS.cmd_contentrewards(self.args(**kw), self.c)
        return o.getvalue()

    def test_links_por_plataforma_e_tiktok_error_pendente_exit1_com_dados(self):
        with contextlib.redirect_stdout(io.StringIO()) as o, self.assertRaises(SystemExit) as cm:
            PS.cmd_contentrewards(self.args(), self.c)
        self.assertEqual(cm.exception.code, 1)
        dados = cm.exception.dados                       # cli/output.py preserva em `dados` no --json
        self.assertEqual(dados["links"]["youtube"], f"https://www.youtube.com/shorts/{YT_ID}")
        self.assertEqual(dados["links"]["instagram"], "https://www.instagram.com/reel/Dg8C9I7ytra/")
        self.assertEqual(dados["links"]["facebook"], "https://www.facebook.com/reel/1783176099447233")
        self.assertNotIn("tiktok", dados["links"])
        self.assertIn("App not approved", dados["pendentes"]["tiktok"])
        self.assertIn("ERROR", dados["pendentes"]["tiktok"])
        self.assertEqual(dados["plataformas"]["youtube"]["published_at"], DATA)
        self.assertEqual(dados["plataformas"]["youtube"]["release_url"], f"https://www.youtube.com/watch?v={YT_ID}")
        self.assertEqual(dados["deadline_utc"], "2026-12-14T18:26:13Z")   # envio 17:56:13Z + 30min
        self.assertEqual(dados["deadline"], dados["deadline_utc"])
        self.assertEqual(dados["estado"]["youtube"], "publicado")
        self.assertEqual(dados["estado"]["tiktok"], "pendente")
        self.assertIn("tiktok", o.getvalue())                                # links parciais ainda impressos

    def test_tiktok_url_override_resolve_e_sai_zero(self):
        with contextlib.redirect_stdout(io.StringIO()):
            dados = PS.cmd_contentrewards(self.args(tiktok_url="https://www.tiktok.com/@casts/video/123"), self.c)
        self.assertEqual(dados["pendentes"], {})
        self.assertEqual(dados["links"]["tiktok"], "https://www.tiktok.com/@casts/video/123")
        self.assertEqual(dados["plataformas"]["tiktok"]["fonte"], "manual (--tiktok-url)")
        self.assertEqual(dados["plataformas"]["tiktok"]["state"], "ERROR")   # estado real do Postiz preservado

    def test_polling_espera_publicar_sem_loop_infinito(self):
        self.itens_lists = [[_item("post-yt", "youtube", state="QUEUE")],
                            [_item("post-yt", "youtube", release_url=f"https://www.youtube.com/watch?v={YT_ID}", release_id=YT_ID)]]
        (self.c.interno / "postiz" / "C005.json").write_text(json.dumps(
            {"clip": "C005", "posts": [REG["posts"][0]]}), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            dados = PS.cmd_contentrewards(self.args(wait=60, interval=15), self.c)
        self.assertEqual(dados["links"]["youtube"], f"https://www.youtube.com/shorts/{YT_ID}")
        self.assertEqual(self.esperas, [15])
        self.assertEqual([c[0] for c in self.chamadas].count("posts:list"), 2)

    def test_consulta_falha_vira_pendente_narrado(self):
        PS.RUN = lambda cmd, **kw: SimpleNamespace(returncode=1, stdout="", stderr="boom")
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as cm:
            PS.cmd_contentrewards(self.args(), self.c)
        self.assertIn("consulta ao Postiz falhou", cm.exception.dados["pendentes"]["youtube"])

    def test_sem_registro_erro_claro(self):
        with self.assertRaises(SystemExit) as e:
            PS.cmd_contentrewards(self.args(clip="C999"), self.c)
        self.assertIn("post-send", str(e.exception))
        self.assertEqual(self.chamadas, [])               # nada de rede/Postiz


class Submit(unittest.TestCase):
    """--dry-run/--submit/--login com CR_SUBMIT/CR_LOGIN falsos (sem navegador/rede reais)."""
    CID = "4ea59b0e-dce1-4e30-bec6-f80164410c89"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / "podcast" / "double-coverage" / "sean-omalley"
        (root / "cortes" / "005 Teste").mkdir(parents=True)
        (root / ".clippia" / "postiz").mkdir(parents=True)
        (root / ".clippia" / "postiz" / "C005.json").write_text(json.dumps(REG), encoding="utf-8")
        self.reg_p = root / ".clippia" / "postiz" / "C005.json"
        self.root = root
        self.c = Campaign(root)
        self._run, self._sleep = PS.RUN, PS.SLEEP
        self.def_run()
        PS.SLEEP = lambda s: None
        self._cmd = PS._comando
        PS._comando = lambda exe: [exe]
        self._sub, self._login = PS.CR_SUBMIT, PS.CR_LOGIN
        PS.CR_SUBMIT = self._proibido

    def tearDown(self):
        PS.RUN, PS.SLEEP, PS._comando, PS.CR_SUBMIT, PS.CR_LOGIN = self._run, self._sleep, self._cmd, self._sub, self._login
        self.tmp.cleanup()

    def def_run(self):
        def fake(cmd, **kw):
            ok = lambda out, rc=0: SimpleNamespace(returncode=rc, stdout=out, stderr="")  # noqa: E731
            if cmd[1] == "posts:list":
                return ok("📋 posts\n" + json.dumps({"posts": ITENS}))
            if cmd[1] == "posts:missing":
                return ok("[]")
            return ok("", 1)
        PS.RUN = fake

    def _proibido(self, *a, **kw):
        raise AssertionError("CR_SUBMIT não deveria ser chamado neste modo")

    def args(self, **kw):
        base = dict(campaign="sean-omalley", clip="C005", wait=0, interval=15, tiktok_url="",
                    submit=False, dry_run=False, campaign_id=self.CID, login=False,
                    login_timeout=5, headless=False, cr_profile="")
        return Namespace(**{**base, **kw})

    def test_dry_run_monta_posts_sem_chamar_submit(self):
        with contextlib.redirect_stdout(io.StringIO()) as o, self.assertRaises(SystemExit) as cm:
            PS.cmd_contentrewards(self.args(dry_run=True), self.c)   # tiktok pendente -> exit 1
        saida = o.getvalue()
        self.assertEqual(cm.exception.code, 1)
        self.assertIn("[DRY-RUN submit] POST https://contentrewards.com/api/submission/submissions", saida)
        self.assertIn('"campaignId": "%s"' % self.CID, saida)
        self.assertIn("shorts/fRUKgpnpzoU", saida)
        dados = cm.exception.dados
        self.assertEqual(dados["modo_submissao"], "dry-run")
        self.assertEqual({s["plataforma"] for s in dados["submissoes"]}, {"youtube", "instagram", "facebook"})

    YAML_ID = "0c325871-d6b5-48e5-a19b-1f8f75a4839c"
    JSON_ID = "11111111-2222-4333-8444-555555555555"
    FLAG_ID = "22222222-3333-4444-8555-666666666666"

    def _yaml(self, texto):
        p = self.root / "documentos" / "campanha.yaml"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(texto, encoding="utf-8")
        return p

    def _camp_json(self, cfg):
        p = self.root / ".clippia" / "campanha.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(cfg), encoding="utf-8")
        return p

    def test_dry_run_resolve_id_pelo_yaml_url_sem_flag(self):
        self._yaml(f"url: https://contentrewards.com/c/campaigns/{self.YAML_ID}\n")
        with contextlib.redirect_stdout(io.StringIO()) as o, self.assertRaises(SystemExit) as cm:
            PS.cmd_contentrewards(self.args(dry_run=True, campaign_id=""), self.c)   # tiktok pendente -> exit 1
        self.assertEqual(cm.exception.code, 1)
        self.assertEqual(cm.exception.dados["campaign_id"], self.YAML_ID)
        self.assertIn(f'"campaignId": "{self.YAML_ID}"', o.getvalue())

    def test_precedencia_flag_yaml_campanha_json(self):
        self._camp_json({"contentrewards": {"campaign_id": self.JSON_ID}})
        # YAML com external_id (direto) + url divergente: direto vence, e YAML vence o JSON.
        self._yaml(f"external_id: {self.YAML_ID}\n"
                   f"url: https://contentrewards.com/c/campaigns/{self.JSON_ID}\n")
        self.assertEqual(PS._cr_campaign_id(self.args(campaign_id=""), self.c), self.YAML_ID)
        # Sem external_id: vale o UUID da url do YAML.
        self._yaml(f"url: https://contentrewards.com/c/campaigns/{self.YAML_ID}\n")
        self.assertEqual(PS._cr_campaign_id(self.args(campaign_id=""), self.c), self.YAML_ID)
        # Flag divergente do YAML: recusa nomeada (nunca submete pra campanha errada).
        with self.assertRaises(SystemExit) as cm:
            PS._cr_campaign_id(self.args(campaign_id=self.FLAG_ID), self.c)
        self.assertIn("campaign_id_conflitante", str(cm.exception))
        # Flag igual ao YAML: ok.
        self.assertEqual(PS._cr_campaign_id(self.args(campaign_id=self.YAML_ID), self.c), self.YAML_ID)
        # Sem YAML: fallback campanha.json.
        (self.root / "documentos" / "campanha.yaml").unlink()
        self.assertEqual(PS._cr_campaign_id(self.args(campaign_id=""), self.c), self.JSON_ID)

    def test_yaml_ilegivel_ou_sem_url_cai_para_campanha_json(self):
        self._camp_json({"contentrewards": {"campaign_id": self.JSON_ID}})
        self._yaml("url: [não fecha\n")
        self.assertEqual(PS._cr_campaign_id(self.args(campaign_id=""), self.c), self.JSON_ID)
        self._yaml("title: sem url e sem external_id\n")
        self.assertEqual(PS._cr_campaign_id(self.args(campaign_id=""), self.c), self.JSON_ID)

    def test_sem_nada_erro_nomeado_cita_yaml_e_campanha_json(self):
        with self.assertRaises(SystemExit) as cm:
            PS._cr_campaign_id(self.args(campaign_id=""), self.c)
        msg = str(cm.exception)
        self.assertIn("--campaign-id <uuid>", msg)
        self.assertIn("documentos/campanha.yaml", msg)
        self.assertIn("campanha.json", msg)

    def test_submit_ok_imprime_comprovante_e_grava_ledger(self):
        chamadas = []

        def fake_submit(cid, itens, **kw):
            chamadas.append((cid, itens))
            plano = [{"plataforma": p, "url": u, "acao": "submeter", "motivo": "", "corpo": {"campaignId": cid, "url": u}} for p, u in itens]
            return {"plano": plano, "resultados": [
                {"plataforma": p, "url": u, "acao": "submeter", "ok": True, "http": 201,
                 "submission_id": f"sub-{p}", "erro": ""} for p, u in itens]}

        PS.CR_SUBMIT = fake_submit
        with contextlib.redirect_stdout(io.StringIO()) as o:
            dados = PS.cmd_contentrewards(self.args(submit=True, tiktok_url="https://www.tiktok.com/@casts/video/123"), self.c)
        self.assertEqual(chamadas[0][0], self.CID)
        self.assertEqual({p for p, _u in chamadas[0][1]}, {"youtube", "instagram", "facebook", "tiktok"})
        self.assertIn("submit OK youtube: id=sub-youtube", o.getvalue())
        reg = json.loads(self.reg_p.read_text(encoding="utf-8"))
        self.assertEqual({x["plataforma"] for x in reg["contentrewards_submissoes"]},
                         {"youtube", "instagram", "facebook", "tiktok"})

    def test_submit_ledger_pula_na_segunda_vez_dry_run(self):
        reg = json.loads(self.reg_p.read_text(encoding="utf-8"))
        reg["contentrewards_submissoes"] = [{"plataforma": "youtube", "url": f"https://www.youtube.com/shorts/{YT_ID}",
                                             "ok": True, "submission_id": "sub-youtube", "http": 201}]
        self.reg_p.write_text(json.dumps(reg), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()) as o, self.assertRaises(SystemExit) as cm:
            PS.cmd_contentrewards(self.args(dry_run=True), self.c)
        self.assertIn("PULAR ja_cadastrado youtube", o.getvalue())
        corpo_yt = [s for s in cm.exception.dados["submissoes"] if s["plataforma"] == "youtube"][0]
        self.assertEqual(corpo_yt["acao"], "pular")

    def test_ledger_de_outra_campanha_nao_pula_no_dry_run(self):
        reg = json.loads(self.reg_p.read_text(encoding="utf-8"))
        reg["contentrewards_submissoes"] = [{"plataforma": "youtube", "url": f"https://www.youtube.com/shorts/{YT_ID}",
                                             "ok": True, "submission_id": "sub-youtube", "http": 201,
                                             "campaign_id": self.FLAG_ID}]
        self.reg_p.write_text(json.dumps(reg), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()) as o, self.assertRaises(SystemExit) as cm:
            PS.cmd_contentrewards(self.args(dry_run=True), self.c)
        self.assertIn("[DRY-RUN submit] POST https://contentrewards.com/api/submission/submissions", o.getvalue())
        corpo_yt = [s for s in cm.exception.dados["submissoes"] if s["plataforma"] == "youtube"][0]
        self.assertEqual(corpo_yt["acao"], "submeter")

    def test_flag_divergente_do_yaml_recusa_submit_sem_enviar(self):
        self._yaml(f"external_id: {self.YAML_ID}\n")
        with contextlib.redirect_stdout(io.StringIO()) as o, self.assertRaises(SystemExit) as cm:
            PS.cmd_contentrewards(self.args(submit=True, campaign_id=self.FLAG_ID), self.c)
        self.assertEqual(cm.exception.code, 1)
        self.assertEqual(cm.exception.dados["erro_submissao_codigo"], "campaign_id_conflitante")
        self.assertIn("campaign_id_conflitante", o.getvalue())

    def test_submit_candidate_422_loga_proxima_acao_sem_secretos(self):
        from factories.campaign import crsubmit

        class Erro422(crsubmit.CRSubmitError):
            pass

        def fake_422(cid, itens, **kw):
            exc = Erro422("candidate-videos respondeu HTTP 422 | corpo: validation_failed campaignId invalido; proxima acao: compare com o fluxo manual do OP/Reach",
                          status=422, corpo="validation_failed campaignId invalido")
            exc.codigo = "candidate_videos_falhou"
            raise exc

        PS.CR_SUBMIT = fake_422
        with contextlib.redirect_stdout(io.StringIO()) as o, self.assertRaises(SystemExit) as cm:
            PS.cmd_contentrewards(self.args(submit=True), self.c)
        self.assertEqual(cm.exception.code, 1)
        self.assertEqual(cm.exception.dados["erro_submissao_codigo"], "candidate_videos_falhou")
        self.assertEqual(cm.exception.dados["erro_submissao_status"], 422)
        self.assertIn("validation_failed", cm.exception.dados["erro_submissao_corpo"])
        self.assertIn("proxima acao", str(cm.exception.dados["erro_submissao"]))
        self.assertIn("proxima acao", o.getvalue())

    def test_postsend_sintetiza_tiktok_do_tiktok_url_no_plano(self):
        def fake_submit(cid, itens, **kw):
            plano = [{"plataforma": p, "url": u, "acao": "submeter", "motivo": "", "corpo": {"campaignId": cid, "url": u}} for p, u in itens]
            return {"plano": plano, "resultados": [
                {"plataforma": p, "url": u, "acao": "submeter", "ok": True, "http": 201,
                 "submission_id": f"sub-{p}", "erro": ""} for p, u in itens]}

        capturado = {}
        real_fake = fake_submit

        def fake_submit_cap(cid, itens, **kw):
            capturado["itens"] = list(itens)
            return real_fake(cid, itens, **kw)

        PS.CR_SUBMIT = fake_submit_cap
        reg = json.loads(self.reg_p.read_text(encoding="utf-8"))
        reg["posts"] = [p for p in reg["posts"] if p["plataforma"] != "tiktok"]
        self.reg_p.write_text(json.dumps(reg), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            PS.cmd_contentrewards(self.args(submit=True, tiktok_url="https://www.tiktok.com/@casts/video/123"), self.c)
        self.assertIn(("tiktok", "https://www.tiktok.com/@casts/video/123"), capturado["itens"])

    def test_submit_login_expirado_exit1_nomeado(self):
        from factories.campaign import crsubmit
        def fake_login(cid, itens, **kw):
            raise crsubmit.LoginNecessario("sessão não logada")
        PS.CR_SUBMIT = fake_login
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as cm:
            PS.cmd_contentrewards(self.args(submit=True), self.c)
        self.assertEqual(cm.exception.code, 1)
        self.assertEqual(cm.exception.dados["erro_submissao"], "login_necessario")

    def test_plano_cr_automatico_apos_coleta_sem_submit_nomeia_pendencia(self):
        # Fase 3 (PRD postagem §5): após a coleta, o plano CR é montado automaticamente
        # (somente leitura); sem confirmação explícita (--submit) NADA é submetido
        # (CR_SUBMIT=_proibido no setUp) e fica pendência nomeada + próximo passo único.
        with contextlib.redirect_stdout(io.StringIO()) as o:
            dados = PS.cmd_contentrewards(
                self.args(tiktok_url="https://www.tiktok.com/@casts/video/123"), self.c)
        self.assertEqual({i["plataforma"] for i in dados["plano_cr"]},
                         {"youtube", "instagram", "facebook", "tiktok"})
        self.assertTrue(all(i["acao"] == "submeter" for i in dados["plano_cr"]))
        self.assertEqual(dados["cr_status"], "PENDENTE")
        self.assertEqual(dados["cr_motivo"], "cr_nao_submetido")
        self.assertIn("contentrewards-links", dados["cr_proximo_passo"])
        self.assertIn("--submit", dados["cr_proximo_passo"])
        self.assertIn("cr_nao_submetido", o.getvalue())
        reg = json.loads(self.reg_p.read_text(encoding="utf-8"))
        self.assertNotIn("contentrewards_submissoes", reg)          # nenhum comprovante sem confirmar

    def test_submit_parcial_preserva_evidencia_e_nomeia_proximo_passo(self):
        # Falha parcial: ok vira comprovante no registro; a falha também fica gravada
        # (plataforma/url/http/erro) — nunca só em stdout/dados em memória.
        def fake_submit(cid, itens, **kw):
            plano = [{"plataforma": p, "url": u, "acao": "submeter", "motivo": "", "corpo": {}} for p, u in itens]
            resultados = []
            for p, u in itens:
                if p == "instagram":
                    resultados.append({"plataforma": p, "url": u, "acao": "submeter", "ok": False,
                                       "http": 500, "submission_id": "", "erro": "HTTP 500 boom"})
                else:
                    resultados.append({"plataforma": p, "url": u, "acao": "submeter", "ok": True,
                                       "http": 201, "submission_id": f"sub-{p}", "erro": ""})
            return {"plano": plano, "resultados": resultados}

        PS.CR_SUBMIT = fake_submit
        with contextlib.redirect_stdout(io.StringIO()) as o, self.assertRaises(SystemExit) as cm:
            PS.cmd_contentrewards(self.args(submit=True, tiktok_url="https://www.tiktok.com/@casts/video/123"), self.c)
        self.assertEqual(cm.exception.code, 1)
        out = o.getvalue()
        self.assertIn("proximo passo:", out)                        # próximo passo único nomeado
        self.assertIn("--submit", out)
        self.assertEqual(cm.exception.dados["cr_status"], "ERRO")
        reg = json.loads(self.reg_p.read_text(encoding="utf-8"))
        self.assertEqual({x["plataforma"] for x in reg["contentrewards_submissoes"]},
                         {"youtube", "facebook", "tiktok"})         # comprovantes ok preservados
        self.assertEqual(len(reg["contentrewards_falhas"]), 1)      # evidência da falha gravada
        falha = reg["contentrewards_falhas"][0]
        self.assertEqual(falha["plataforma"], "instagram")
        self.assertFalse(falha["ok"])
        self.assertIn("500", falha["erro"])
        # Re-rodada NÃO reenvia cego: ok pula pelo ledger; o que falhou volta a "submeter".
        with contextlib.redirect_stdout(io.StringIO()) as o2:
            dados2 = PS.cmd_contentrewards(
                self.args(dry_run=True, tiktok_url="https://www.tiktok.com/@casts/video/123"), self.c)
        self.assertIn("PULAR ja_cadastrado youtube", o2.getvalue())
        acao = {s["plataforma"]: s["acao"] for s in dados2["submissoes"]}
        self.assertEqual(acao["youtube"], "pular")
        self.assertEqual(acao["instagram"], "submeter")

    def test_dry_run_nao_grava_comprovante_nem_falha(self):
        antes = self.reg_p.read_bytes()
        with contextlib.redirect_stdout(io.StringIO()):
            dados = PS.cmd_contentrewards(
                self.args(dry_run=True, tiktok_url="https://www.tiktok.com/@casts/video/123"), self.c)
        self.assertEqual(self.reg_p.read_bytes(), antes)            # dry-run é read-only no registro
        self.assertEqual(dados["cr_status"], "PENDENTE")
        self.assertEqual(dados["cr_motivo"], "cr_dry_run")
        self.assertIn("--submit", dados["cr_proximo_passo"])
        self.assertEqual({i["plataforma"] for i in dados["plano_cr"]},
                         {"youtube", "instagram", "facebook", "tiktok"})

    def test_login_ok_e_falha(self):
        PS.CR_LOGIN = lambda cid, **kw: True
        with contextlib.redirect_stdout(io.StringIO()):
            dados = PS.cmd_contentrewards(self.args(login=True), self.c)
        self.assertTrue(dados["login"])
        PS.CR_LOGIN = lambda cid, **kw: False
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as cm:
            PS.cmd_contentrewards(self.args(login=True), self.c)
        self.assertFalse(cm.exception.dados["login"])

    # --- Task 2: caminho OK termina com a linha final; destino nomeado no erro
    def test_submit_ok_termina_com_proximo_passo_e_dados(self):
        def fake_submit(cid, itens, **kw):
            return {"plano": [], "resultados": [
                {"plataforma": p, "url": u, "acao": "submeter", "ok": True, "http": 201,
                 "submission_id": f"sub-{p}", "erro": ""} for p, u in itens]}
        PS.CR_SUBMIT = fake_submit
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            dados = PS.cmd_contentrewards(
                self.args(submit=True, tiktok_url="https://www.tiktok.com/@casts/video/123"), self.c)
        ultima = [l for l in out.getvalue().splitlines() if l.strip()][-1]
        self.assertTrue(ultima.startswith("proximo passo: "), ultima)
        self.assertIn("proximo_passo", dados)
        self.assertEqual(dados["proximo_passo"], ultima[len("proximo passo: "):])

    def test_destino_nao_resolvido_imprime_erro_nomeado_com_rode(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit) as cm:
                PS.cmd_contentrewards(self.args(submit=True, campaign_id=""), self.c)
        self.assertEqual(cm.exception.code, 1)
        txt = out.getvalue()
        self.assertIn("ERRO destino_nao_resolvido:", txt)
        self.assertIn("rode:", txt)
        self.assertIn("contentrewards-links", txt)


class Helpers(unittest.TestCase):
    def test_deadline_30min_utc_e_local(self):
        d = PS._cr_deadline(DATA)
        self.assertEqual(d["deadline_utc"], "2026-12-14T18:26:13Z")
        envio = datetime.fromisoformat(d["envio_local"])
        prazo = datetime.fromisoformat(d["deadline_local"])
        self.assertEqual(prazo - envio, timedelta(minutes=30))
        self.assertIsNotNone(prazo.utcoffset())

    def test_url_canonicas_e_nao_inventadas(self):
        # YouTube: releaseId de vídeo -> Shorts (mesmo id do releaseURL watch?v=)
        self.assertEqual(PS._cr_url("youtube", {"releaseId": YT_ID})[0], f"https://www.youtube.com/shorts/{YT_ID}")
        # Instagram: releaseId numérico NÃO é shortcode -> None (usa releaseURL quando vem)
        self.assertEqual(PS._cr_url("instagram", {"releaseId": "18045351746839619"})[0], None)
        url, fonte = PS._cr_url("instagram", {"releaseId": "18045351746839619", "releaseURL": "https://www.instagram.com/reel/ABC/"})
        self.assertEqual((url, fonte), ("https://www.instagram.com/reel/ABC/", "releaseURL do Postiz (posts:list)"))
        # TikTok sem releaseURL: username desconhecido -> None, nunca chute
        self.assertEqual(PS._cr_url("tiktok", {"releaseId": "7321456789012345678"})[0], None)

    def test_post_id_formatos_do_registro(self):
        self.assertEqual(PS._cr_post_id({"integracao": "i1", "resposta": [{"postId": "p1", "integration": "i1"}]}), "p1")
        self.assertEqual(PS._cr_post_id({"integracao": "i1", "resposta": {"id": "p2"}}), "p2")
        self.assertEqual(PS._cr_post_id({"integracao": "i1", "resposta": []}), "")

    def test_state_queue_pendente_nao_terminal(self):
        st = PS._cr_plataforma({"integracao": "i", "plataforma": "youtube", "data": DATA, "resposta": [{"postId": "p"}]},
                               _item("p", "youtube", state="QUEUE"))
        self.assertEqual(st["status"], "pendente")
        self.assertFalse(st["terminal"])
        self.assertIn("QUEUE", st["motivo"])


class NucleoDesacoplado(unittest.TestCase):
    """factories/campaign/contentrewards.py usado só com Path/dicts/callables (sem Campaign, sem subprocesso)."""

    YAML_ID = "0c325871-d6b5-48e5-a19b-1f8f75a4839c"
    JSON_ID = "11111111-2222-4333-8444-555555555555"
    FLAG_ID = "22222222-3333-4444-8555-666666666666"

    def test_resolver_id_so_com_path_e_dict(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "campanha"
            (root / "documentos").mkdir(parents=True)
            yaml_p = root / "documentos" / "campanha.yaml"
            yaml_p.write_text(f"external_id: {self.YAML_ID}\nurl: https://contentrewards.com/c/campaigns/{self.JSON_ID}\n", encoding="utf-8")
            self.assertEqual(CRN.resolver_campaign_id(root), self.YAML_ID)                    # external_id direto vence a url
            with self.assertRaises(SystemExit) as cm:                                        # flag divergente do YAML recusa
                CRN.resolver_campaign_id(root, self.FLAG_ID)
            self.assertEqual(getattr(cm.exception, "codigo", ""), "campaign_id_conflitante")
            self.assertEqual(CRN.resolver_campaign_id(root, self.YAML_ID), self.YAML_ID)     # flag igual ao YAML ok
            yaml_p.write_text(f"url: https://contentrewards.com/c/campaigns/{self.YAML_ID}\n", encoding="utf-8")
            self.assertEqual(CRN.resolver_campaign_id(root), self.YAML_ID)                    # UUID da url
            yaml_p.unlink()
            cfg = {"contentrewards": {"campaign_id": self.JSON_ID}}
            self.assertEqual(CRN.resolver_campaign_id(root, "", campanha_json=cfg), self.JSON_ID)  # dict do chamador
            with self.assertRaises(SystemExit) as cm:
                CRN.resolver_campaign_id(root, "", campanha_json={})
            for trecho in ("--campaign-id <uuid>", "documentos/campanha.yaml", "campanha.json"):
                self.assertIn(trecho, str(cm.exception))

    def test_destino_flag_divergente_do_yaml_recusa(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "camp"
            (root / "documentos").mkdir(parents=True)
            (root / "documentos" / "campanha.yaml").write_text(
                "source: reach-whop\n"
                "external_id: prod_ABC123\n"
                "url: https://reachclipping.whop.site/campaigns/prod_ABC123\n", encoding="utf-8")
            with self.assertRaises(SystemExit) as cm:
                CRN.destino_submissao(root, "prod_ERRADO")
            self.assertEqual(getattr(cm.exception, "codigo", ""), "campaign_id_conflitante")
            self.assertEqual(CRN.destino_submissao(root, "prod_ABC123")["campaign_id"], "prod_ABC123")

    def test_destino_com_campanha_yaml_invalido_usa_topo(self):
        # patrick-bet-david 2026-12-27: campanha.yaml do scraper é YAML inválido
        # (dois-pontos sem aspas) e o parser tolerante descartava source/url/id
        # válidos do topo -> destino_desconhecido no --submit. Fallback lê o topo.
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "camp"
            (root / "documentos").mkdir(parents=True)
            (root / "documentos" / "campanha.yaml").write_text(
                "source: reach-whop\n"
                "external_id: prod_ABC123\n"
                "url: https://reachclipping.whop.site/campaigns/prod_ABC123\n"
                'status_text: ativa (re-puxada em 2026-12-27: "Launched"; Budget $0\n',
                encoding="utf-8")
            destino = CRN.destino_submissao(root)
        self.assertEqual(destino["tipo"], "whop")
        self.assertEqual(destino["campaign_id"], "prod_ABC123")

    def test_coletar_browser_manual_sem_consultar_postiz(self):
        # Registro manual do C16 (via=browser-manual, url_post preenchido): o
        # coletor reconhece como publicado SEM consultar o posts:list (nem
        # queimar o wait) — antes saía "post ? ausente no posts:list".
        tt_url = "https://www.tiktok.com/@clutchythereal/video/7724076351401004295"
        entrada = {"plataforma": "tiktok", "via": "browser-manual", "metodo": "browse Edge pessoal",
                   "url_post": tt_url, "data": DATA,
                   "estado_publicacao": "em_analise_somente_eu", "privacidade": "Somente eu",
                   "comentario_fixo": {"status": "pendente", "codigo": "comentario_fixo_pendente_privacidade"}}
        chamadas = []

        def consultar(_reg):
            chamadas.append(1)
            raise AssertionError("posts:list não devia ser consultado")
        with contextlib.redirect_stdout(io.StringIO()):
            coletado = CRN.coletar([entrada], consultar=consultar, wait_s=60, intervalo_s=15,
                                   dormir=lambda s: None)
        self.assertEqual(chamadas, [])
        self.assertEqual(coletado["links"], {"tiktok": tt_url})
        self.assertEqual(coletado["pendentes"], {})
        st = coletado["plataformas"]["tiktok"]
        self.assertEqual(st["estado_publicacao"], "em_analise_somente_eu")
        self.assertEqual(st["privacidade"], "Somente eu")
        self.assertEqual(st["comentario_fixo"]["status"], "pendente")

    def test_coletar_com_consultar_fake_e_montar_plano_submeter(self):
        esperas = []
        with contextlib.redirect_stdout(io.StringIO()):
            coletado = CRN.coletar(REG["posts"], consultar=lambda _reg: ITENS, wait_s=0, intervalo_s=15,
                                    dormir=esperas.append)
        self.assertEqual(coletado["links"]["youtube"], f"https://www.youtube.com/shorts/{YT_ID}")
        self.assertEqual(coletado["estado"]["tiktok"], "pendente")
        self.assertIn("App not approved", coletado["pendentes"]["tiktok"])
        self.assertEqual(coletado["deadline_utc"], "2026-12-14T18:26:13Z")
        self.assertEqual(coletado["deadline"], coletado["deadline_utc"])
        plano = CRN.montar_plano(coletado, self.YAML_ID)
        self.assertEqual({i["platform"] for i in plano}, {"youtube", "instagram", "facebook"})  # sem pendente
        capturado = {}

        def fake(cid, itens, **kw):
            capturado.update(cid=cid, itens=itens, kw=kw)
            return {"plano": [], "resultados": []}

        CRN.submeter(self.YAML_ID, plano, transporte=fake, perfil=Path("perfil-x"))
        self.assertEqual(capturado["itens"], [(i["platform"], i["url"]) for i in plano])        # dict -> tuplas p/ o transporte
        self.assertEqual(capturado["kw"]["perfil"], Path("perfil-x"))


if __name__ == "__main__":
    unittest.main()
