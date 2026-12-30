"""`clippia delete-post`: exclusão desacoplada por (clipe, plataforma) — fake-only.

Regra dura (caso C1 errado x C01 correto): alvo só por URL+ID EXATOS do
índice; caption/título NUNCA casa; --confirm-url divergente ou dry-run =
zero cliques; conta errada bloqueia antes do menu; verify falho nunca
re-clica o delete.
"""
import argparse
import contextlib
import inspect
import io
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.campaign import postdelete as PD  # noqa: E402
from factories.campaign import postjob as PJ  # noqa: E402
from factories.campaign import postsend as PS  # noqa: E402

URL_IG_ERRADO = "https://www.instagram.com/kazliccmindset/reel/C1ERRADO10s/"
URL_IG_CORRETO = "https://www.instagram.com/kazliccmindset/reel/DhjNP5ONWDZ/"
ID_IG_CORRETO = "DhjNP5ONWDZ"
URL_FB = "https://www.facebook.com/reel/111222333444555/"
ID_FB = "111222333444555"
URL_YT = "https://youtube.com/shorts/k8glHnO5-Fs"
ID_YT = "k8glHnO5-Fs"
URL_X = "https://x.com/maildoublecov/status/1950000000000000001"
ID_X = "1950000000000000001"
URL_TT = "https://www.tiktok.com/@conta/video/1234567890"
ID_TT = "1234567890"
CANAL_YT = "UCLijIMWUmdfxCEMORxZpv_g"

CONFIG = {
    "instagram": {"menu": "Mais opções", "item": "Excluir", "confirm": "Excluir",
                  "conta": "kazliccmindset"},
    "facebook": {"menu": "...", "item": "Move to trash", "confirm": "Move",
                 "conta": "Kazlic Mindset"},
    "youtube": {"menu": "Mais opções", "item": "Excluir para sempre",
                "confirm": "Excluir para sempre", "conta": CANAL_YT},
    "x": {"menu": "...", "item": "Delete", "confirm": "Delete",
          "conta": "maildoublecov"},
    "tiktok": {"menu": "...", "item": "Delete", "confirm": "Delete",
               "conta": "conta"},
}


class FakeSessaoDeleteBase:
    """Fake genérico do contrato del: navegar/avaliar/snapshot/click."""

    PL = ""
    def __init__(self, *, conta=None, login=False, existe=True, some_ao_confirmar=True,
                 browser_id=""):
        cfg = CONFIG[self.PL]
        self.browser_id = browser_id
        self.conta = conta if conta is not None else cfg["conta"]
        self.login = login
        self.existe = existe
        self.some_ao_confirmar = some_ao_confirmar
        self.url_atual = ""
        self.menu_aberto = False
        self.confirm_aberto = False
        self.menu_clicks = 0
        self.item_clicks = 0
        self.confirm_clicks = 0
        self.repost_clicks = 0
        self.clicks = []
        self.navegacoes = []
        self.fechada = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.fechar()
        return False

    def fechar(self):
        self.fechada = True

    def navegar(self, url, timeout_s=30.0):
        self.url_atual = str(url)
        self.navegacoes.append(str(url))
        self.menu_aberto = False
        self.confirm_aberto = False

    def href(self):
        return self.url_atual

    def snapshot(self, find="", timeout=30.0, **kw):
        cfg = CONFIG[self.PL]
        if self.confirm_aberto:
            return (f'- heading "Confirmar" [ref=del-head]\n'
                    f'- button "Cancelar" [ref=del-cancel]\n'
                    f'- button "{cfg["confirm"]}" [ref=del-confirm]\n'
                    f'- button "Repostar" [ref=del-repost]')
        if self.menu_aberto:
            return (f'- menuitem "Repostar" [ref=del-repost]\n'
                    f'- menuitem "{cfg["item"]}" [ref=del-item]\n'
                    f'- menuitem "Compartilhar" [ref=del-share]')
        return (f'- button "Repostar" [ref=del-repost-outro]\n'
                f'- button "{cfg["menu"]}" [ref=del-menu]\n'
                f'- generic "post"')

    def click(self, ref=None, selector=None, **kw):
        alvo = str(ref or selector or "")
        self.clicks.append(alvo)
        if ref == "del-menu":
            self.menu_clicks += 1
            self.menu_aberto = True
        elif ref == "del-item":
            self.item_clicks += 1
            self.menu_aberto = False
            self.confirm_aberto = True
        elif ref == "del-confirm":
            self.confirm_clicks += 1
            self.confirm_aberto = False
            if self.some_ao_confirmar:
                self.existe = False
        elif ref == "del-cancel":
            self.confirm_aberto = False
        elif "repost" in alvo:
            self.repost_clicks += 1
        return {"clicked": True}

    def avaliar(self, expr, timeout=60.0):
        e = str(expr or "")
        if "clippia-del-" not in e:
            return None
        if "-login:" in e:
            return {"login": self.login, "href": self.url_atual}
        if "-conta:" in e:
            return self.conta
        if "-sumiu:" in e:
            return not self.existe
        if "-confirmar:" in e:
            return self.confirm_aberto
        if "-menu:" in e:
            return self.menu_aberto
        return None

    def press(self, key="Escape"):
        pass

    def fill(self, ref=None, selector=None, value="", **kw):
        return {"filled": 1}

    def upload(self, ref=None, selector=None, path="", **kw):
        return {"files": []}


class FakeSessaoDelInstagram(FakeSessaoDeleteBase):
    PL = "instagram"


class FakeSessaoDelFacebook(FakeSessaoDeleteBase):
    PL = "facebook"


class FakeSessaoDelYouTube(FakeSessaoDeleteBase):
    """Studio multi-linhas: alvo NÃO é a última linha; cada linha tem seu
    próprio botão de menu (`yt-menu-<video_id>`). Clicar menu de outra
    linha increments `wrong_row_clicks` (prova de targeting estrutural)."""

    PL = "youtube"

    def __init__(self, *, rows=None, target_id=ID_YT, **kw):
        super().__init__(**kw)
        self.rows = list(rows if rows is not None else ["AAA111AAA11", ID_YT, "ZZZ999ZZZ99"])
        self.target_id = target_id
        self.menu_row = None
        self.wrong_row_clicks = 0
        self.menu_refs_clicados = []

    def snapshot(self, find="", timeout=30.0, **kw):
        if self.confirm_aberto or self.menu_aberto:
            return super().snapshot(find=find, timeout=timeout)
        linhas = []
        for vid in self.rows:
            linhas.append(f'- generic "row video_id={vid} titulo"')
            linhas.append(f'- button "Mais opções" [ref=yt-menu-{vid}]')
        return "\n".join(linhas)

    def click(self, ref=None, selector=None, **kw):
        alvo = str(ref or "")
        if alvo.startswith("yt-menu-"):
            vid = alvo[len("yt-menu-"):]
            self.clicks.append(alvo)
            self.menu_refs_clicados.append(alvo)
            self.menu_clicks += 1
            self.menu_aberto = True
            self.menu_row = vid
            if vid != self.target_id:
                self.wrong_row_clicks += 1
            return {"clicked": True}
        if ref == "del-item" and self.menu_row is not None and self.menu_row != self.target_id:
            self.wrong_row_clicks += 1
        return super().click(ref=ref, selector=selector, **kw)

    def avaliar(self, expr, timeout=60.0):
        e = str(expr or "")
        if "clippia-del-youtube-linha:" in e:
            return list(self.rows)
        return super().avaliar(expr, timeout=timeout)


class FakeSessaoDelX(FakeSessaoDeleteBase):
    PL = "x"


class FakeSessaoDelTikTok(FakeSessaoDeleteBase):
    PL = "tiktok"


FAKES = {"instagram": FakeSessaoDelInstagram, "facebook": FakeSessaoDelFacebook,
         "youtube": FakeSessaoDelYouTube, "x": FakeSessaoDelX, "tiktok": FakeSessaoDelTikTok}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.state_dir = self.tmp / "interno" / "post"
        self.interno = self.tmp / "interno"
        self.doc_dir = self.tmp / "documentos"
        self.doc_dir.mkdir(parents=True, exist_ok=True)
        self.posts_path = self.doc_dir / "posts.yaml"
        self.campanha = SimpleNamespace(
            root=self.tmp, interno=self.interno, documentos=self.doc_dir)
        self.factory_calls = []

    def semear_post(self, clip, platform, url, video_id, status="submitted",
                    submission_id=""):
        job = PJ.load_job(self.state_dir, clip)
        PJ.set_platform_field(job, platform, "url", url)
        PJ.set_platform_field(job, platform, "video_id", video_id)
        PJ.set_platform_field(job, platform, "status", status)
        if submission_id:
            PJ.set_platform_field(job, platform, "submission_id", submission_id)
        PJ.save_job(self.state_dir, job)
        PJ.atualizar_indice_posts(self.state_dir, {}, self.posts_path)

    def args(self, clip="C001", platform="instagram", url="", phase="",
             confirm=False, confirm_url="", dry_run=False):
        return Namespace(campaign="teste", clip=clip, platform=platform, url=url,
                         phase=phase, confirm=confirm, confirm_url=confirm_url,
                         dry_run=dry_run, state_dir="", browser_id="")

    def cmd(self, fake, a, **kw):
        def factory():
            self.factory_calls.append(1)
            return fake
        kw.setdefault("perfil", {})
        kw.setdefault("dormir", lambda s: None)
        return PD.cmd_delete_post(a, self.campanha, sessao_factory=factory, **kw)

    def ledger(self, clip="C001", platform="instagram"):
        return PD.load_ledger(self.interno / "post-delete", clip, platform)

    def fase(self, led, phase):
        return (led.get("phases") or {}).get(phase, {})


class TestFluxoCompleto(Base):
    def test_instagram_fluxo_completo_e_indice_marcado_deleted(self):
        self.semear_post("C001", "instagram", URL_IG_CORRETO, ID_IG_CORRETO)
        fake = FakeSessaoDelInstagram()
        r = self.cmd(fake, self.args(confirm=True, confirm_url=URL_IG_CORRETO),
                     conta_esperada="kazliccmindset")
        led = r["ledger"]
        self.assertEqual(self.fase(led, "discover")["state"], "done")
        self.assertEqual(self.fase(led, "confirm")["state"], "done")
        self.assertEqual(self.fase(led, "delete")["state"], "done")
        self.assertEqual(self.fase(led, "verify")["state"], "done")
        self.assertEqual(self.fase(led, "cr_remove")["state"], "skipped")
        self.assertEqual(fake.item_clicks, 1)
        self.assertEqual(fake.confirm_clicks, 1)
        self.assertEqual(fake.repost_clicks, 0)
        self.assertEqual(fake.navegacoes[0], URL_IG_CORRETO)
        # indice: linha mantida, status deleted + deleted_at (não some, não fica live)
        import json
        posts = json.loads(self.posts_path.read_text(encoding="utf-8"))["posts"]
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0]["status"], "deleted")
        self.assertTrue(posts[0].get("deleted_at"))
        self.assertEqual(posts[0]["id"], ID_IG_CORRETO)

    def test_facebook_fluxo_completo(self):
        self.semear_post("C001", "facebook", URL_FB, ID_FB)
        fake = FakeSessaoDelFacebook()
        r = self.cmd(fake, self.args(platform="facebook", confirm=True,
                                     confirm_url=URL_FB),
                     conta_esperada="Kazlic Mindset")
        led = r["ledger"]
        self.assertEqual(self.fase(led, "verify")["state"], "done")
        self.assertEqual(fake.item_clicks, 1)
        self.assertEqual(fake.confirm_clicks, 1)
        self.assertEqual(fake.repost_clicks, 0)

    def test_nao_toca_post_correto_de_outro_clipe(self):
        # C01 correto publicado NUNCA é tocado ao excluir o post errado de outro clipe.
        self.semear_post("C001", "instagram", URL_IG_CORRETO, ID_IG_CORRETO)
        self.semear_post("C009", "instagram", URL_IG_ERRADO, "C1ERRADO10s")
        antes = (self.state_dir / "C001" / "job.json").read_bytes()
        fake = FakeSessaoDelInstagram()
        r = self.cmd(fake, self.args(clip="C009", confirm=True,
                                     confirm_url=URL_IG_ERRADO),
                     conta_esperada="kazliccmindset")
        self.assertEqual(self.fase(r["ledger"], "verify")["state"], "done")
        self.assertEqual((self.state_dir / "C001" / "job.json").read_bytes(), antes)
        import json
        posts = json.loads(self.posts_path.read_text(encoding="utf-8"))["posts"]
        por_clip = {p["clip"]: p for p in posts}
        self.assertEqual(por_clip["C001"]["status"], "submitted")
        self.assertEqual(por_clip["C009"]["status"], "deleted")


class TestSegurancaAlvo(Base):
    def test_caption_nunca_casa_d526(self):
        # O post errado tem caption parecida ("Kazlic humbled them in 10 seconds")
        # mas URL/ID diferentes do índice do clipe pedido: nada é excluído.
        self.semear_post("C001", "instagram", URL_IG_CORRETO, ID_IG_CORRETO)
        fake = FakeSessaoDelInstagram()
        r = self.cmd(fake, self.args(url=URL_IG_ERRADO, confirm=True,
                                     confirm_url=URL_IG_ERRADO),
                     conta_esperada="kazliccmindset")
        led = r["ledger"]
        self.assertIn("alvo_nao_encontrado", self.fase(led, "discover").get("note", ""))
        self.assertEqual(fake.clicks, [])
        self.assertEqual(fake.item_clicks, 0)
        self.assertEqual(self.factory_calls, [])

    def test_descobrir_ignora_titulo_e_caption_das_linhas(self):
        params = inspect.signature(PD.descobrir_alvo).parameters
        self.assertNotIn("titulo", params)
        self.assertNotIn("caption", params)
        self.assertNotIn("legenda", params)
        rows = [{"clip": "C001", "platform": "instagram", "id": ID_IG_CORRETO,
                 "url": URL_IG_CORRETO, "title": "Kazlic humbled them in 10 seconds. #Kazlic",
                 "caption": "Kazlic humbled them in 10 seconds. #Kazlic"}]
        with self.assertRaises(PD.BrowserPostError) as cm:
            PD.descobrir_alvo(rows, "instagram", clip="C001", url=URL_IG_ERRADO)
        self.assertEqual(cm.exception.codigo, "alvo_nao_encontrado")

    def test_confirm_url_mismatch_zero_cliques(self):
        self.semear_post("C001", "instagram", URL_IG_CORRETO, ID_IG_CORRETO)
        fake = FakeSessaoDelInstagram()
        r = self.cmd(fake, self.args(confirm=True, confirm_url=URL_IG_ERRADO),
                     conta_esperada="kazliccmindset")
        led = r["ledger"]
        self.assertIn("confirmacao_divergente", self.fase(led, "confirm").get("note", ""))
        self.assertEqual(fake.clicks, [])
        self.assertEqual(self.factory_calls, [])

    def test_dry_run_zero_cliques_e_sem_ledger(self):
        self.semear_post("C001", "instagram", URL_IG_CORRETO, ID_IG_CORRETO)
        fake = FakeSessaoDelInstagram()
        r = self.cmd(fake, self.args(dry_run=True), conta_esperada="kazliccmindset")
        self.assertEqual(fake.clicks, [])
        self.assertEqual(self.factory_calls, [])
        self.assertEqual(r["plan"]["url"], URL_IG_CORRETO)
        self.assertEqual(r["plan"]["video_id"], ID_IG_CORRETO)
        self.assertFalse((self.interno / "post-delete" / "C001-instagram.json").exists())

    def test_sem_confirm_so_plano_zero_cliques(self):
        self.semear_post("C001", "instagram", URL_IG_CORRETO, ID_IG_CORRETO)
        fake = FakeSessaoDelInstagram()
        r = self.cmd(fake, self.args(), conta_esperada="kazliccmindset")
        led = r["ledger"]
        self.assertEqual(self.fase(led, "discover")["state"], "done")
        self.assertEqual(self.fase(led, "confirm")["state"], "planned")
        self.assertEqual(fake.item_clicks, 0)
        self.assertEqual(self.factory_calls, [])

    def test_conta_errada_bloqueia_antes_do_menu(self):
        self.semear_post("C001", "instagram", URL_IG_CORRETO, ID_IG_CORRETO)
        fake = FakeSessaoDelInstagram(conta="outraconta")
        r = self.cmd(fake, self.args(confirm=True, confirm_url=URL_IG_CORRETO),
                     conta_esperada="kazliccmindset")
        led = r["ledger"]
        self.assertIn("conta_errada", self.fase(led, "delete").get("note", ""))
        self.assertEqual(fake.menu_clicks, 0)
        self.assertEqual(fake.item_clicks, 0)


class TestVerifyEResume(Base):
    def test_verify_falho_nao_reclica_delete_no_resume(self):
        self.semear_post("C001", "instagram", URL_IG_CORRETO, ID_IG_CORRETO)
        fake = FakeSessaoDelInstagram(some_ao_confirmar=False)
        r = self.cmd(fake, self.args(confirm=True, confirm_url=URL_IG_CORRETO),
                     conta_esperada="kazliccmindset")
        led = r["ledger"]
        self.assertEqual(self.fase(led, "delete")["state"], "done")
        self.assertIn("exclusao_sem_evidencia", self.fase(led, "verify").get("note", ""))
        self.assertEqual(fake.item_clicks, 1)
        # resume só verify: delete NÃO re-clica
        r2 = self.cmd(fake, self.args(phase="verify"), conta_esperada="kazliccmindset")
        self.assertEqual(fake.item_clicks, 1)
        self.assertEqual(fake.confirm_clicks, 1)
        self.assertIn("exclusao_sem_evidencia", self.fase(r2["ledger"], "verify").get("note", ""))
        # post some de fato: verify-only conclui, ainda sem re-click
        fake.existe = False
        r3 = self.cmd(fake, self.args(phase="verify"), conta_esperada="kazliccmindset")
        self.assertEqual(self.fase(r3["ledger"], "verify")["state"], "done")
        self.assertEqual(fake.item_clicks, 1)

    def test_resume_idempotente_tudo_pulado(self):
        self.semear_post("C001", "instagram", URL_IG_CORRETO, ID_IG_CORRETO)
        fake = FakeSessaoDelInstagram()
        self.cmd(fake, self.args(confirm=True, confirm_url=URL_IG_CORRETO),
                 conta_esperada="kazliccmindset")
        clicks = list(fake.clicks)
        calls = len(self.factory_calls)
        r = self.cmd(fake, self.args(), conta_esperada="kazliccmindset")
        self.assertIsNone(r["next_phase"])
        self.assertEqual(list(fake.clicks), clicks)
        self.assertEqual(len(self.factory_calls), calls)
        r2 = self.cmd(fake, self.args(phase="status"), conta_esperada="kazliccmindset")
        self.assertEqual(list(fake.clicks), clicks)


class TestCrRemove(Base):
    def test_cr_remove_sem_submission_nao_inventa(self):
        self.semear_post("C001", "instagram", URL_IG_CORRETO, ID_IG_CORRETO)
        fake = FakeSessaoDelInstagram()
        r = self.cmd(fake, self.args(confirm=True, confirm_url=URL_IG_CORRETO),
                     conta_esperada="kazliccmindset")
        led = r["ledger"]
        nota = self.fase(led, "cr_remove").get("note", "")
        self.assertEqual(self.fase(led, "cr_remove")["state"], "skipped")
        self.assertIn("sem submission_id", nota)
        self.assertEqual(led.get("submission_id", ""), "")

    def test_cr_remove_com_submission_sem_caminho_registra_pendente(self):
        self.semear_post("C001", "instagram", URL_IG_CORRETO, ID_IG_CORRETO,
                         submission_id="sub-real-123")
        fake = FakeSessaoDelInstagram()
        r = self.cmd(fake, self.args(confirm=True, confirm_url=URL_IG_CORRETO),
                     conta_esperada="kazliccmindset")
        led = r["ledger"]
        self.assertEqual(led.get("submission_id"), "sub-real-123")
        nota = self.fase(led, "cr_remove").get("note", "")
        self.assertEqual(self.fase(led, "cr_remove")["state"], "skipped")
        self.assertIn("sem caminho de remoção", nota)
        self.assertTrue(led.get("submission_unlink_pending"))


class TestDrivers(Base):
    def test_drivers_youtube_x_tiktok_nivel_driver(self):
        casos = [
            ("youtube", URL_YT, ID_YT, CANAL_YT),
            ("x", URL_X, ID_X, "maildoublecov"),
            ("tiktok", URL_TT, ID_TT, "conta"),
        ]
        for pl, url, vid, conta in casos:
            with self.subTest(plataforma=pl):
                fake = FAKES[pl]()
                fn = getattr(PD, f"excluir_{pl}")
                r = fn(fake, url, vid, conta_esperada=conta, dormir=lambda s: None)
                self.assertEqual(r["plataforma"], pl)
                self.assertEqual(fake.item_clicks, 1)
                self.assertEqual(fake.confirm_clicks, 1)
                self.assertEqual(fake.repost_clicks, 0)
                v = PD.verificar_por_browser(pl, url, vid, sessao=fake,
                                             conta_esperada=conta, dormir=lambda s: None)
                self.assertTrue(v["excluido"])

    def test_plataforma_nao_suportada_nomeada(self):
        with self.assertRaises(PD.BrowserPostError) as cm:
            PD.excluir_por_browser("myspace", "https://myspace.example/x/1", "1",
                                   sessao=FakeSessaoDelInstagram())
        self.assertEqual(cm.exception.codigo, "exclusao_nao_implementada")
        self.assertIn("exclusao_nao_implementada:myspace", str(cm.exception))

    def test_login_necessario_driver(self):
        fake = FakeSessaoDelInstagram(login=True)
        with self.assertRaises(PD.BrowserPostError) as cm:
            PD.excluir_instagram(fake, URL_IG_CORRETO, ID_IG_CORRETO,
                                 conta_esperada="kazliccmindset", dormir=lambda s: None)
        self.assertEqual(cm.exception.codigo, "login_necessario")
        self.assertEqual(fake.item_clicks, 0)

    def test_browser_errado_driver(self):
        fake = FakeSessaoDelInstagram(browser_id="personal")
        with self.assertRaises(PD.BrowserPostError) as cm:
            PD.excluir_instagram(fake, URL_IG_CORRETO, ID_IG_CORRETO,
                                 conta_esperada="kazliccmindset",
                                 browser_id="double-coverage", dormir=lambda s: None)
        self.assertEqual(cm.exception.codigo, "browser_errado")
        self.assertEqual(fake.clicks, [])


class TestYouTubeLinha(Base):
    def test_yt_alvo_na_linha_certa_nao_ultima(self):
        fake = FakeSessaoDelYouTube()
        self.assertEqual(fake.rows[-1], "ZZZ999ZZZ99")  # alvo NÃO é o último
        r = PD.excluir_youtube(fake, URL_YT, ID_YT, conta_esperada=CANAL_YT,
                               dormir=lambda s: None)
        self.assertEqual(r["item_clicks"], 1)
        self.assertEqual(fake.menu_refs_clicados, [f"yt-menu-{ID_YT}"])
        self.assertEqual(fake.wrong_row_clicks, 0)
        self.assertEqual(fake.item_clicks, 1)
        self.assertEqual(fake.confirm_clicks, 1)

    def test_yt_id_ausente_bloqueia_linha_nao_encontrada(self):
        fake = FakeSessaoDelYouTube()
        with self.assertRaises(PD.BrowserPostError) as cm:
            PD.excluir_youtube(fake, "https://youtube.com/shorts/NAOEXISTE1",
                               "NAOEXISTE1", conta_esperada=CANAL_YT,
                               dormir=lambda s: None)
        self.assertEqual(cm.exception.codigo, "linha_nao_encontrada")
        self.assertEqual(fake.menu_clicks, 0)
        self.assertEqual(fake.item_clicks, 0)

    def test_yt_id_duplicado_bloqueia(self):
        fake = FakeSessaoDelYouTube(rows=[ID_YT, "AAA111AAA11", ID_YT])
        with self.assertRaises(PD.BrowserPostError) as cm:
            PD.excluir_youtube(fake, URL_YT, ID_YT, conta_esperada=CANAL_YT,
                               dormir=lambda s: None)
        self.assertEqual(cm.exception.codigo, "linha_nao_encontrada")
        self.assertEqual(fake.menu_clicks, 0)
        self.assertEqual(fake.item_clicks, 0)


class TestPhaseDeleteDireto(Base):
    def test_phase_delete_direto_marca_confirm_e_resume_verify(self):
        self.semear_post("C001", "instagram", URL_IG_CORRETO, ID_IG_CORRETO)
        fake = FakeSessaoDelInstagram()
        self.cmd(fake, self.args(), conta_esperada="kazliccmindset")  # plano
        r = self.cmd(fake, self.args(phase="delete", confirm=True,
                                     confirm_url=URL_IG_CORRETO),
                     conta_esperada="kazliccmindset")
        led = r["ledger"]
        self.assertEqual(self.fase(led, "confirm")["state"], "done")
        self.assertEqual(self.fase(led, "delete")["state"], "done")
        self.assertEqual(PD.next_phase(led), "verify")
        self.assertEqual(fake.item_clicks, 1)
        r2 = self.cmd(fake, self.args(), conta_esperada="kazliccmindset")
        self.assertEqual(self.fase(r2["ledger"], "verify")["state"], "done")
        self.assertEqual(fake.item_clicks, 1)  # delete NÃO re-clicado


class TestContaFailClosed(Base):
    def test_sem_conta_resolvel_cmd_conta_errada_factory_nao_chamada(self):
        self.semear_post("C001", "instagram", URL_IG_CORRETO, ID_IG_CORRETO)
        fake = FakeSessaoDelInstagram()
        r = self.cmd(fake, self.args(confirm=True, confirm_url=URL_IG_CORRETO))
        led = r["ledger"]
        self.assertIn("conta_errada", self.fase(led, "delete").get("note", ""))
        self.assertEqual(self.factory_calls, [])
        self.assertEqual(fake.clicks, [])

    def test_erro_na_resolucao_conta_errada_nao_engole(self):
        from unittest import mock
        self.semear_post("C001", "instagram", URL_IG_CORRETO, ID_IG_CORRETO)
        fake = FakeSessaoDelInstagram()
        with mock.patch("core.settings.posting_profile",
                        side_effect=RuntimeError("settings quebrado")):
            r = self.cmd(fake, self.args(confirm=True, confirm_url=URL_IG_CORRETO))
        led = r["ledger"]
        self.assertIn("conta_errada", self.fase(led, "delete").get("note", ""))
        self.assertEqual(self.factory_calls, [])
        self.assertEqual(fake.clicks, [])

    def test_driver_sem_conta_esperada_tolerancia_legada_pinned(self):
        # Driver isolado mantém tolerância legada a esperado vazio (pin);
        # o fail-closed vale no orquestrador (cmd_delete_post/_run_delete).
        fake = FakeSessaoDelInstagram(conta="qualquerlogada")
        r = PD.excluir_instagram(fake, URL_IG_CORRETO, ID_IG_CORRETO,
                                 conta_esperada="", dormir=lambda s: None)
        self.assertEqual(r["item_clicks"], 1)

    def test_conta_js_sem_fallback_dono_do_post(self):
        ig = PD._JS_CONTA_BASE["instagram"]
        x = PD._JS_CONTA_BASE["x"]
        tt = PD._JS_CONTA_BASE["tiktok"]
        self.assertNotIn("/reel/", ig)      # sem dono-via-link-do-post
        self.assertNotIn("/status/", x)     # sem dono-via-URL-do-post
        self.assertNotIn("/video/", tt)     # sem dono-via-link-de-video
        self.assertNotIn("location.href", tt)
        self.assertIn("Foto do perfil", ig)  # sinal de conta LOGADA mantido

    def test_conta_nao_lida_driver_conta_errada(self):
        fake = FakeSessaoDelInstagram(conta="")
        with self.assertRaises(PD.BrowserPostError) as cm:
            PD.excluir_instagram(fake, URL_IG_CORRETO, ID_IG_CORRETO,
                                 conta_esperada="kazliccmindset",
                                 dormir=lambda s: None)
        self.assertEqual(cm.exception.codigo, "conta_errada")
        self.assertEqual(fake.menu_clicks, 0)
        self.assertEqual(fake.item_clicks, 0)


class TestBrowserFactory(Base):
    def test_browser_errado_via_factory(self):
        fake = FakeSessaoDelInstagram(browser_id="personal")
        with self.assertRaises(PD.BrowserPostError) as cm:
            PD.excluir_instagram(
                sessao_factory=lambda: fake, url=URL_IG_CORRETO,
                video_id=ID_IG_CORRETO, conta_esperada="kazliccmindset",
                browser_id="double-coverage", dormir=lambda s: None)
        self.assertEqual(cm.exception.codigo, "browser_errado")
        self.assertEqual(fake.clicks, [])

    def test_browser_ausente_via_factory_browser_errado(self):
        fake = FakeSessaoDelInstagram()
        del fake.browser_id  # sessão sem atributo legível
        with self.assertRaises(PD.BrowserPostError) as cm:
            PD.excluir_instagram(
                sessao_factory=lambda: fake, url=URL_IG_CORRETO,
                video_id=ID_IG_CORRETO, conta_esperada="kazliccmindset",
                browser_id="double-coverage", dormir=lambda s: None)
        self.assertEqual(cm.exception.codigo, "browser_errado")
        self.assertEqual(fake.clicks, [])


class TestMinorFixes(Base):
    def test_item_click_excecao_marca_delete_clicado(self):
        class FakeExplode(FakeSessaoDelInstagram):
            def click(self, ref=None, selector=None, **kw):
                if ref == "del-item":
                    raise RuntimeError("click morreu")
                return super().click(ref=ref, selector=selector, **kw)
        fake = FakeExplode()
        with self.assertRaises(PD.BrowserPostError) as cm:
            PD.excluir_instagram(fake, URL_IG_CORRETO, ID_IG_CORRETO,
                                 conta_esperada="kazliccmindset",
                                 dormir=lambda s: None)
        self.assertTrue(getattr(cm.exception, "delete_clicado", False))

    def test_descobrir_sem_clip_com_url(self):
        rows = [{"clip": "C001", "platform": "instagram", "id": ID_IG_CORRETO,
                 "url": URL_IG_CORRETO}]
        with self.assertRaises(PD.BrowserPostError) as cm:
            PD.descobrir_alvo(rows, "instagram", clip="", url=URL_IG_CORRETO)
        self.assertEqual(cm.exception.codigo, "alvo_nao_encontrado")

    def test_url_exata_via_cmd_happy(self):
        self.semear_post("C001", "instagram", URL_IG_CORRETO, ID_IG_CORRETO)
        fake = FakeSessaoDelInstagram()
        r = self.cmd(fake, self.args(url=URL_IG_CORRETO, confirm=True,
                                     confirm_url=URL_IG_CORRETO),
                     conta_esperada="kazliccmindset")
        self.assertEqual(self.fase(r["ledger"], "verify")["state"], "done")
        self.assertEqual(fake.item_clicks, 1)

    def test_cr_remove_fn_sucesso_seam(self):
        self.semear_post("C001", "instagram", URL_IG_CORRETO, ID_IG_CORRETO,
                         submission_id="sub-real-123")
        fake = FakeSessaoDelInstagram()
        chamadas = []
        r = self.cmd(fake, self.args(confirm=True, confirm_url=URL_IG_CORRETO),
                     conta_esperada="kazliccmindset",
                     cr_remove_fn=lambda submission_id=None: chamadas.append(submission_id))
        led = r["ledger"]
        self.assertEqual(self.fase(led, "cr_remove")["state"], "done")
        self.assertEqual(chamadas, ["sub-real-123"])
        self.assertFalse(led.get("submission_unlink_pending"))

    def test_cr_remove_fn_typeerror_uma_chamada_so(self):
        self.semear_post("C001", "instagram", URL_IG_CORRETO, ID_IG_CORRETO,
                         submission_id="sub-real-123")
        fake = FakeSessaoDelInstagram()
        chamadas = []
        def fn_ruim(submission_id=None):
            chamadas.append(submission_id)
            raise TypeError("assinatura errada")
        r = self.cmd(fake, self.args(confirm=True, confirm_url=URL_IG_CORRETO),
                     conta_esperada="kazliccmindset", cr_remove_fn=fn_ruim)
        led = r["ledger"]
        self.assertEqual(len(chamadas), 1)  # sem retry cego
        self.assertEqual(self.fase(led, "cr_remove")["state"], "blocked")
        self.assertIn("não repetida", self.fase(led, "cr_remove").get("note", ""))


class TestStatusUltimaLinha(Base):
    """Task 2: `--phase status` termina com `proximo passo:` (bônus 1 linha)."""

    def test_status_termina_com_proximo_passo_e_dados(self):
        self.semear_post("C001", "instagram", URL_IG_CORRETO, ID_IG_CORRETO)
        fake = FakeSessaoDelInstagram()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            r = self.cmd(fake, self.args(phase="status"), conta_esperada="kazliccmindset")
        ultima = [l for l in out.getvalue().splitlines() if l.strip()][-1]
        self.assertTrue(ultima.startswith("proximo passo: "), ultima)
        self.assertIn("delete-post", ultima)
        self.assertIn("--phase discover", ultima)  # ledger novo: próxima fase é discover
        self.assertEqual(r["proximo_passo"], ultima[len("proximo passo: "):])


class TestAjuda(Base):
    def test_help_menciona_delete_post(self):
        p = argparse.ArgumentParser(prog="clippia")
        sub = p.add_subparsers()
        PS.add_parser(sub)
        self.assertIn("delete-post", sub.choices)
        texto = sub.choices["delete-post"].format_help()
        self.assertIn("--confirm-url", texto)
        self.assertIn("--platform", texto)
        self.assertIn("--dry-run", texto)


if __name__ == "__main__":
    unittest.main()
