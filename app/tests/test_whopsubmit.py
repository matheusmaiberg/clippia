"""whopsubmit + roteamento por destino: Whop/Reach (DOM) x Content Rewards (API).

Tudo sem rede/navegador real: destino a partir de campanha.yaml/campanha.json sintéticos,
plano puro, FakeSessao (contrato navegar/avaliar/href do crsubmit) e dry-run do postsend
com RUN/CR_SUBMIT falsos, no estilo de test_contentrewards/test_crsubmit.
"""
import contextlib
import io
import json
import re
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.paths import Campaign  # noqa: E402
from factories.campaign import contentrewards as CRN  # noqa: E402
from factories.campaign import crsubmit as CR  # noqa: E402
from factories.campaign import postsend as PS  # noqa: E402
from factories.campaign import whopsubmit as WS  # noqa: E402

CID_CR = "4ea59b0e-dce1-4e30-bec6-f80164410c89"
CID_WHOP = "prod_L3yjvp6j0ykxe"
URL_WHOP = f"https://reachclipping.whop.site/campaigns/{CID_WHOP}"
YT = "https://www.youtube.com/shorts/fRUKgpnpzoU"
IG = "https://www.instagram.com/reel/Dg8C9I7ytra/"
DATA = "2026-12-14T17:56:13.000Z"


class Destino(unittest.TestCase):
    def _raiz(self, td, yaml_texto=None, camp_json=None):
        root = Path(td) / "campanha"
        (root / "documentos").mkdir(parents=True)
        if yaml_texto is not None:
            (root / "documentos" / "campanha.yaml").write_text(yaml_texto, encoding="utf-8")
        if camp_json is not None:
            (root / ".clippia").mkdir(parents=True, exist_ok=True)
            (root / ".clippia" / "campanha.json").write_text(json.dumps(camp_json), encoding="utf-8")
        return root

    def test_yaml_whop_jake_paul(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._raiz(td, f"source: reach-whop\nexternal_id: {CID_WHOP}\nurl: {URL_WHOP}\n")
            d = CRN.destino_submissao(root)
            self.assertEqual(d["tipo"], "whop")
            self.assertEqual(d["campaign_id"], CID_WHOP)
            self.assertEqual(d["origem"], "https://reachclipping.whop.site")
            self.assertEqual(d["url_campanha"], URL_WHOP)
            self.assertEqual(CRN.resolver_campaign_id(root), CID_WHOP)  # legado: id continua saindo

    def test_yaml_contentrewards_intacto(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._raiz(td, f"source: contentrewards\nexternal_id: {CID_CR}\n"
                                  f"url: https://contentrewards.com/c/campaigns/{CID_CR}\n")
            d = CRN.destino_submissao(root)
            self.assertEqual(d["tipo"], "contentrewards")
            self.assertEqual(d["campaign_id"], CID_CR)
            self.assertEqual(d["origem"], "https://contentrewards.com")
            self.assertEqual(d["url_campanha"], f"https://contentrewards.com/c/campaigns/{CID_CR}")

    def test_whop_so_pela_url_e_flag_prod(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._raiz(td, f"url: {URL_WHOP}\n")
            d = CRN.destino_submissao(root)
            self.assertEqual((d["tipo"], d["campaign_id"]), ("whop", CID_WHOP))
            vazio = self._raiz(td + "/b")
            self.assertEqual(CRN.destino_submissao(vazio, CID_WHOP)["tipo"], "whop")

    def test_legado_flag_uuid_sem_nenhum_sinal_segue_contentrewards(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._raiz(td)
            d = CRN.destino_submissao(root, CID_CR)
            self.assertEqual(d["tipo"], "contentrewards")
            self.assertEqual(d["url_campanha"], f"https://contentrewards.com/c/campaigns/{CID_CR}")

    def test_campanha_json_whop_e_host_vence_secao(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._raiz(td)
            cfg = {"whop": {"campaign_id": CID_WHOP, "url": URL_WHOP}}
            self.assertEqual(CRN.destino_submissao(root, "", cfg)["tipo"], "whop")
            cfg2 = {"contentrewards": {"url": URL_WHOP}}  # seção CR, host Whop: host manda
            d = CRN.destino_submissao(root, "", cfg2)
            self.assertEqual(d["tipo"], "whop")
            self.assertEqual(d["campaign_id"], CID_WHOP)

    def test_url_campanha_host_desconhecido_erro_nomeado(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._raiz(td, "external_id: abc123\nurl: https://exemplo.com/campaigns/abc123\n")
            with self.assertRaises(SystemExit) as cm:
                CRN.destino_submissao(root)
            self.assertIn("destino_desconhecido", str(cm.exception))
            self.assertEqual(getattr(cm.exception, "codigo", ""), "destino_desconhecido")

    def test_sem_nada_erro_historico_de_id(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._raiz(td)
            with self.assertRaises(SystemExit) as cm:
                CRN.destino_submissao(root, "", {})
            for trecho in ("--campaign-id <uuid>", "documentos/campanha.yaml", "campanha.json"):
                self.assertIn(trecho, str(cm.exception))


class PlanoEvidencia(unittest.TestCase):
    def test_planejar_whop_dedupe_pagina_e_ledger_sem_payload_cr(self):
        plano = WS.planejar_whop([("youtube", YT), ("instagram", IG)], CID_WHOP, URL_WHOP,
                                 servidor_norm={CR.normalizar_url(IG)},
                                 ledger_norm={CR.normalizar_url(YT)})
        self.assertTrue(all(i["acao"] == "pular" and i["motivo"] == "ja_cadastrado" for i in plano))
        self.assertTrue(all(i["pagina"] == URL_WHOP and i["destino"] == "whop" for i in plano))
        plano2 = WS.planejar_whop([("youtube", YT)], CID_WHOP, URL_WHOP)
        item = plano2[0]
        self.assertEqual(item["acao"], "submeter")
        self.assertIn(URL_WHOP, item["acoes"][0])
        self.assertIn(YT, " ".join(item["acoes"]))
        self.assertNotIn("campaignId", json.dumps(item))  # nada do contrato da API do CR

    def test_evidencia_link_listada_ou_marcador_novo(self):
        self.assertEqual(WS.evidencia_pagina(f"viu {YT}", set(), YT), "link_na_pagina")
        self.assertEqual(WS.evidencia_pagina("Clipe enviado", set(), YT, texto_antes=""), "clipe enviado")
        self.assertEqual(WS.evidencia_pagina("In review", set(), YT, texto_antes="In review antigo"), "")

    def test_planejar_whop_duplicado_no_mesmo_plano_so_um_submete(self):
        plano = WS.planejar_whop([("youtube", YT), ("youtube", YT + "/")], CID_WHOP, URL_WHOP)
        self.assertEqual([i["acao"] for i in plano], ["submeter", "pular"])

    def test_js_link_e_requisitos_escopados_no_dialogo(self):
        # _JS_LINK não pode cair no 1º input[type=text] do documento (busca/filtro da página)
        self.assertNotIn("document.querySelector('input[type=\"text\"]')", WS._JS_LINK)
        self.assertIn('[role="dialog"]', WS._JS_LINK)
        # checkbox já marcado (diálogo reaproveitado) é 'ok', não 'sem-checkbox'
        self.assertNotIn(".filter(b => !b.disabled && !b.checked)", WS._JS_REQUISITOS)
        self.assertIn("every", WS._JS_REQUISITOS)


class FakeSessao:
    """Contrato mínimo do crsubmit; avaliar despacha pelos marcadores clippia-whop-submit:*."""

    modo = "extension"

    def __init__(self, *, href_apos_navegar=None, href_seq=(), texto="", hrefs=(),
                 abrir_seq=(True,), confirmar=True, recursos=()):
        self.href_apos_navegar = href_apos_navegar
        self.href_seq = list(href_seq)
        self.texto, self.hrefs = texto, list(hrefs)
        self.abrir_seq = list(abrir_seq)
        self.confirmar, self.recursos = confirmar, list(recursos)
        self.navegou, self.avaliadas, self.fetches = [], [], []
        self.preenchidos, self.enviados = [], []
        self._href, self._pendente = "", ""
        self.submitted_done = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def fechar(self):
        pass

    def navegar(self, url, timeout_s=30):
        self.navegou.append(url)
        self._href = self.href_apos_navegar or url

    def href(self):
        if self.href_seq:
            return self.href_seq.pop(0)
        return self._href

    def inner_text(self, selector="body"):
        return self.texto

    def fetch_api(self, metodo, path, corpo=None, timeout=60):
        self.fetches.append((metodo, path, corpo))
        return 404, None, ""

    def avaliar(self, expr, timeout=60):
        self.avaliadas.append(expr)
        if "location.href" in expr:
            return self.href()
        if "coletar-links" in expr:
            return list(self.hrefs)
        if "descobrir-api" in expr:
            return list(self.recursos)
        if ":abrir" in expr:
            return self.abrir_seq.pop(0) if len(self.abrir_seq) > 1 else self.abrir_seq[0]
        if ":paste" in expr or ":link-ready" in expr:
            return True
        if ":submit-done" in expr:
            return bool(getattr(self, "submitted_done", False))
        if ":link" in expr:
            m = re.search(r"const valor = (\".*?\");", expr, re.S)
            self._pendente = json.loads(m.group(1)) if m else ""
            self.preenchidos.append(self._pendente)
            return bool(self._pendente)
        if ":requisitos" in expr:
            return "ok"
        if ":enviar" in expr:
            self.enviados.append(self._pendente)
            if self.confirmar:
                self.submitted_done = True
                self.hrefs.append(self._pendente)
                self.texto = f"Clipe enviado\n{self._pendente}"
            return True
        if "innerText" in expr:
            return self.texto
        return None


class FakeSessaoInputAtrasado(FakeSessao):
    """Input só existe depois de N avaliações do :link (render assíncrono pós-paste, como no DOM real)."""

    def __init__(self, *args, atraso=2, **kw):
        super().__init__(*args, **kw)
        self._atraso, self._chamadas_link = atraso, 0

    def avaliar(self, expr, timeout=60):
        if ":link" in expr and ":link-ready" not in expr:
            self._chamadas_link += 1
            if self._chamadas_link <= self._atraso:
                return False
        return super().avaliar(expr, timeout)


class SubmeterFake(unittest.TestCase):
    def setUp(self):
        self._sleep = WS.SLEEP
        WS.SLEEP = lambda s: None

    def tearDown(self):
        WS.SLEEP = self._sleep

    def _roda(self, fake, itens=(("youtube", YT), ("instagram", IG)), **kw):
        return WS.submeter_whop(CID_WHOP, list(itens), sessao_factory=lambda: fake,
                                verify_timeout_s=2, **kw)

    def test_ok_com_dedupe_do_link_ja_na_pagina(self):
        fake = FakeSessao(hrefs=[IG], texto=f"submissões:\n{IG}")
        res = self._roda(fake)
        # estado limpo por link submetido: navega 1x para dedupe + 1x antes do youtube (IG é pular)
        self.assertEqual(fake.navegou, [URL_WHOP, URL_WHOP])
        por_pl = {r["plataforma"]: r for r in res["resultados"]}
        self.assertTrue(por_pl["youtube"]["ok"])
        self.assertEqual(por_pl["youtube"]["acao"], "submeter")
        self.assertIn(por_pl["youtube"]["evidencia"], ("link_na_pagina", "clipe enviado", "clip submitted"))
        self.assertEqual(por_pl["instagram"]["acao"], "pular")
        self.assertEqual(fake.preenchidos, [YT])          # IG dedupado: nem preencheu
        self.assertEqual(fake.enviados, [YT])
        self.assertTrue(all(m == "GET" for m, _p, _c in fake.fetches))  # nenhum POST
        self.assertEqual(res["destino"]["tipo"], "whop")

    def test_login_necessario_sem_preencher_nem_post(self):
        fake = FakeSessao(href_apos_navegar="https://whop.com/login?next=/campaigns/" + CID_WHOP)
        with self.assertRaises(CR.LoginNecessario) as cm:
            self._roda(fake)
        self.assertEqual(cm.exception.codigo, "login_necessario")
        self.assertIn("whop", str(cm.exception).lower())
        self.assertEqual(fake.preenchidos, [])
        self.assertEqual(fake.enviados, [])
        self.assertEqual(fake.fetches, [])
        self.assertFalse(any(":link" in e or ":enviar" in e for e in fake.avaliadas))

    def test_falha_de_um_link_nao_impede_o_outro(self):
        fake = FakeSessao(abrir_seq=[False, True])
        res = self._roda(fake)
        por_pl = {r["plataforma"]: r for r in res["resultados"]}
        self.assertFalse(por_pl["youtube"]["ok"])
        self.assertIn("Enviar clipe", por_pl["youtube"]["erro"])
        self.assertTrue(por_pl["instagram"]["ok"])

    def test_marcador_antigo_nao_confirma_link_sem_submissao_nova(self):
        # diálogo reaproveitado: "Clip submitted!" de um envio anterior continua na página;
        # sem evidência NOVA do link atual, o resultado é erro nomeado (nunca falso ok)
        fake = FakeSessao(confirmar=False, texto="Clip submitted!")
        fake.submitted_done = True
        res = WS.submeter_whop(CID_WHOP, [("youtube", YT)], sessao_factory=lambda: fake,
                               verify_timeout_s=0.3)
        self.assertFalse(res["resultados"][0]["ok"])
        self.assertEqual(res["resultados"][0].get("codigo"), "submit_sem_confirmacao")

    def test_navega_de_novo_antes_de_cada_link_submetido(self):
        fake = FakeSessao()
        self._roda(fake)
        self.assertEqual(fake.navegou, [URL_WHOP, URL_WHOP, URL_WHOP])

    def test_sem_evidencia_e_erro_nomeado_sem_falso_ok(self):
        fake = FakeSessao(confirmar=False)
        res = self._roda(fake, itens=(("youtube", YT),))
        self.assertFalse(res["resultados"][0]["ok"])
        self.assertIn("sem evidência", res["resultados"][0]["erro"])
        self.assertEqual(res["resultados"][0].get("codigo"), "submit_sem_confirmacao")

    def test_input_atrasado_pos_paste_ainda_submete(self):
        # regressão da corrida paste->link: clique retorna na hora, input renderiza depois;
        # o poll do _JS_LINK tem de insistir em vez de falhar na 1ª avaliação
        fake = FakeSessaoInputAtrasado(atraso=2)
        res = self._roda(fake, itens=(("youtube", YT),))
        self.assertTrue(res["resultados"][0]["ok"])
        self.assertEqual(fake.enviados, [YT])
        self.assertGreaterEqual(fake._chamadas_link, 3)

    def test_on_result_chamado_por_plataforma_durante_o_loop(self):
        # ledger imediato: callback recebe cada resultado assim que o link fecha,
        # inclusive o pular — morte do processo no meio não perde os anteriores
        vistos = []
        fake = FakeSessao()
        self._roda(fake, on_result=vistos.append)
        self.assertEqual([r["plataforma"] for r in vistos], ["youtube", "instagram"])
        self.assertEqual([r["ok"] for r in vistos], [True, True])

    def test_sem_evidencia_traz_diagnostico_no_erro(self):
        fake = FakeSessao(confirmar=False)
        res = self._roda(fake, itens=(("youtube", YT),))
        erro = res["resultados"][0]["erro"]
        self.assertIn("done_antes=", erro)
        self.assertIn("hrefs=", erro)
        self.assertIn("trecho_final=", erro)

    def test_garantir_login_whop_espera_sair_do_redirect(self):
        fake = FakeSessao(href_seq=["https://whop.com/login", URL_WHOP])
        fake.navegar(URL_WHOP)
        self.assertTrue(WS.garantir_login_whop(CID_WHOP, sessao_factory=lambda: fake, timeout_s=5))


REG_YT = {"clip": "C005", "posts": [
    {"integracao": "int-youtube", "plataforma": "youtube", "data": DATA,
     "resposta": [{"postId": "post-yt", "integration": "int-youtube"}]}]}
ITEM_YT = {"id": "post-yt", "publishDate": DATA, "releaseURL": f"https://www.youtube.com/watch?v=fRUKgpnpzoU",
           "releaseId": "fRUKgpnpzoU", "state": "PUBLISHED", "error": None,
           "integration": {"id": "int-youtube", "providerIdentifier": "youtube", "name": "youtube"}}


class DryRunPostsend(unittest.TestCase):
    """cmd_contentrewards com campanha Whop sintética: dry-run não chama browser nem submit."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / "podcast" / "double-coverage" / "jake-paul"
        (root / "cortes" / "005 Teste").mkdir(parents=True)
        (root / ".clippia" / "postiz").mkdir(parents=True)
        (root / ".clippia" / "postiz" / "C005.json").write_text(json.dumps(REG_YT), encoding="utf-8")
        (root / "documentos").mkdir(parents=True)
        (root / "documentos" / "campanha.yaml").write_text(
            f"source: reach-whop\nexternal_id: {CID_WHOP}\nurl: {URL_WHOP}\n", encoding="utf-8")
        self.root, self.reg_p, self.c = root, root / ".clippia" / "postiz" / "C005.json", Campaign(root)
        self._run, self._sleep, self._cmd = PS.RUN, PS.SLEEP, PS._comando
        PS.RUN, PS.SLEEP, PS._comando = self._fake_run, lambda s: None, lambda exe: [exe]
        self._sub, self._login = PS.CR_SUBMIT, PS.CR_LOGIN
        PS.CR_SUBMIT = self._proibido

    def tearDown(self):
        PS.RUN, PS.SLEEP, PS._comando, PS.CR_SUBMIT, PS.CR_LOGIN = \
            self._run, self._sleep, self._cmd, self._sub, self._login
        self.tmp.cleanup()

    def _fake_run(self, cmd, **kw):
        ok = lambda out, rc=0: SimpleNamespace(returncode=rc, stdout=out, stderr="")  # noqa: E731
        if cmd[1] == "posts:list":
            return ok("📋 posts\n" + json.dumps({"posts": [ITEM_YT]}))
        if cmd[1] == "posts:missing":
            return ok("[]")
        return ok("", 1)

    def _proibido(self, *a, **kw):
        raise AssertionError("submit não deveria ser chamado neste modo")

    def args(self, **kw):
        base = dict(campaign="jake-paul", clip="C005", wait=0, interval=15, tiktok_url="",
                    submit=False, dry_run=False, campaign_id="", login=False, login_timeout=5,
                    headless=False, cr_profile="", browser="auto")
        return Namespace(**{**base, **kw})

    def test_dry_run_whop_imprime_acoes_sem_browser_nem_submit(self):
        def boom(*a, **kw):
            raise AssertionError("browser não deveria ser criado no dry-run")
        salvos = CR.criar_sessao_factory
        CR.criar_sessao_factory = boom
        try:
            with contextlib.redirect_stdout(io.StringIO()) as o:
                dados = PS.cmd_contentrewards(self.args(dry_run=True), self.c)
        finally:
            CR.criar_sessao_factory = salvos
        saida = o.getvalue()
        self.assertIn("[DRY-RUN submit] Whop DOM", saida)
        self.assertIn(f"pagina={URL_WHOP}", saida)
        self.assertIn("plataforma=youtube", saida)
        self.assertIn(YT, saida)
        self.assertEqual(dados["destino"]["tipo"], "whop")
        self.assertEqual(dados["campaign_id"], CID_WHOP)
        self.assertEqual(dados["submissoes"][0]["pagina"], URL_WHOP)
        self.assertTrue(dados["submissoes"][0]["acoes"])

    def test_submit_whop_via_seam_destino_no_json_e_ledger(self):
        def fake_submit(cid, itens, **kw):
            return {"plano": [], "resultados": [
                {"plataforma": p, "url": u, "acao": "submeter", "ok": True, "http": 0,
                 "submission_id": "", "erro": "", "evidencia": "clipe enviado"} for p, u in itens]}
        PS.CR_SUBMIT = fake_submit
        with contextlib.redirect_stdout(io.StringIO()) as o:
            dados = PS.cmd_contentrewards(self.args(submit=True), self.c)
        self.assertEqual(dados["destino"]["tipo"], "whop")
        self.assertIn("submit OK youtube", o.getvalue())
        self.assertIn("evidencia=clipe enviado", o.getvalue())
        reg = json.loads(self.reg_p.read_text(encoding="utf-8"))
        entradas = reg["contentrewards_submissoes"]
        self.assertEqual([(x["plataforma"], x["destino"], x["campaign_id"]) for x in entradas],
                         [("youtube", "whop", CID_WHOP)])

    def test_ledger_nao_duplica_mesmo_item_duas_vezes_no_mesmo_run(self):
        def fake_submit(cid, itens, **kw):
            r = {"plataforma": "youtube", "url": YT, "acao": "submeter", "ok": True, "http": 0,
                 "submission_id": "", "erro": "", "evidencia": "clipe enviado"}
            return {"plano": [], "resultados": [r, dict(r)]}
        PS.CR_SUBMIT = fake_submit
        with contextlib.redirect_stdout(io.StringIO()):
            PS.cmd_contentrewards(self.args(submit=True), self.c)
        reg = json.loads(self.reg_p.read_text(encoding="utf-8"))
        self.assertEqual(len(reg["contentrewards_submissoes"]), 1)

    def test_login_necessario_whop_aponta_o_whop(self):
        def fake_login(cid, itens, **kw):
            raise CR.LoginNecessario(WS.mensagem_login_whop())
        PS.CR_SUBMIT = fake_login
        with contextlib.redirect_stdout(io.StringIO()) as o, self.assertRaises(SystemExit) as cm:
            PS.cmd_contentrewards(self.args(submit=True), self.c)
        self.assertEqual(cm.exception.code, 1)
        self.assertEqual(cm.exception.dados["erro_submissao"], "login_necessario")
        self.assertIn("reachclipping.whop.site", o.getvalue())

    def test_destino_desconhecido_nao_submete_nada(self):
        (self.root / "documentos" / "campanha.yaml").write_text(
            "external_id: abc123\nurl: https://exemplo.com/campaigns/abc123\n", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as cm:
            PS.cmd_contentrewards(self.args(dry_run=True), self.c)
        self.assertEqual(cm.exception.code, 1)
        self.assertEqual(cm.exception.dados["erro_submissao"], "destino_desconhecido")


if __name__ == "__main__":
    unittest.main()
