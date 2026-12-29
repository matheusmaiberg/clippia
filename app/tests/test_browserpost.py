"""browserpost (método 2): fake de sessão/página — nenhum navegador real, nada postado."""
import contextlib
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.paths import Campaign  # noqa: E402
from factories.campaign import browserpost as BP  # noqa: E402
from factories.campaign import contentrewards as CRN  # noqa: E402
from factories.campaign import postsend as PS  # noqa: E402

LEGENDA = "Dana walked out LIVE #DoubleCoverage #JakePaul"
PUB = "https://www.tiktok.com/@conta/video/1234567890"
LEGENDA_X = "Frank Sanchez Hits Harder Than Anthony Joshua, Jake Paul Says #joshua #frank #hurt #him #terms"
LEG_X = "Frank Sanchez Hits Harder Than Anthony Joshua, Jake Paul Says"
import urllib.parse as _up
PUB_X = "https://x.com/maildoublecov/status/1950000000000000001"


class FakeSessao:
    """Página fake do TikTok Studio: despacha `avaliar` pelos marcadores do driver."""

    def __init__(self, *, login=False, duplicado=False, caption_errada=False, nunca_enviado=False,
                 config_pendente=False, sem_evidencia=False, conta="", direitos_pendente=False,
                 conteudo_pendente=None, modal_publicar=False, sob_analise=False, browser_id="",
                 conta_no_upload=None):
        self.browser_id = browser_id
        # conta lida na página de UPLOAD (None = semântica antiga: mesma conta do content).
        # conta_no_upload="" simula a página real de upload, que não expõe @ nenhum.
        self.conta_no_upload = conta_no_upload
        self.conta = conta
        self.login = login
        self.duplicado = duplicado
        self.caption_errada = caption_errada
        self.nunca_enviado = nunca_enviado
        # legado: config_pendente=True = conteúdo simples pendente (não bloqueante)
        self.direitos_pendente = direitos_pendente
        self.conteudo_pendente = config_pendente if conteudo_pendente is None else conteudo_pendente
        self.sem_evidencia = sem_evidencia
        self.modal_publicar = modal_publicar   # 1º Publicar só abre o modal
        self.sob_analise = sob_analise         # linha pós-post: Somente eu/em análise
        self.url_atual = ""
        self.caption = ""
        self.busca = ""
        self.enviado = False
        self.capa = False
        self.dialog = False
        self.modal = False
        self.publicada = False
        self.publicar_clicks = 0
        self.publicar_agora_clicks = 0
        self.uploads, self.fills, self.presses, self.clicks = [], [], [], []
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
        if "upload" in self.url_atual:
            self.dialog = False

    def href(self):
        return self.url_atual

    def snapshot(self):
        if self.modal:
            return ('- button "Publicar agora" [ref=e91]\n'
                    '- button "Cancelar" [ref=e92]')
        if self.dialog:
            # "Salvar rascunho" (oculto no editor) ANTES do "Salvar" do diálogo:
            # o matcher antigo (substring) clicava nele e estourava "ref is hidden".
            return ('- button "Salvar rascunho" [ref=e71]\n'
                    '- button "Salvar" [ref=e50]\n'
                    '- button "Upload cover image" [ref=e40]\n'
                    '- button "Frame preview" [ref=e41]')
        if not self.enviado and "tiktokstudio/content" in self.url_atual:
            return ('- textbox "Pesquise a descrição da publicação" [ref=e5]\n'
                    '- generic "Publicações"')
        if not self.enviado:
            return '- button "Selecionar vídeo" [ref=e10]'
        return ('- textbox "Descrição" [ref=e24]\n'
                '- text "Editar capa" [ref=e30]\n'
                '- button "Publicar" [ref=e90]')

    def upload(self, ref=None, selector=None, path="", **kw):
        self.uploads.append(str(path))
        if ref == "e40" or (selector and "cover" in str(selector).lower()):
            self.capa = True
            return {"files": [Path(str(path)).name]}
        if not self.nunca_enviado:
            self.enviado = True
        return {"files": [Path(str(path)).name]}

    def fill(self, ref=None, selector=None, value="", **kw):
        self.fills.append(str(value))
        if ref == "e5":      # busca do Studio/content (anti-duplicata §1.3)
            self.busca = str(value)
            return {"filled": 1}
        self.caption = (str(value) + " ERRADO") if self.caption_errada else str(value)
        return {"filled": 1}

    def type(self, ref=None, selector=None, text="", **kw):
        return {"typed": len(str(text))}

    def press(self, key="Escape"):
        self.presses.append(str(key))

    def click(self, ref=None, selector=None, **kw):
        alvo = str(ref or selector or "")
        self.clicks.append(alvo)
        if ref == "e30" or "Editar capa" in alvo or "Edit cover" in alvo:
            self.dialog = True
        elif ref == "e50" or "Salvar" in alvo:
            self.dialog = False
        elif ref == "e91" or "Publicar agora" in alvo:
            self.publicar_agora_clicks += 1
            self.modal = False
            self.publicada = True
            self.url_atual = BP.TIKTOK_CONTENT_URL
        elif ref == "e90" or "Publicar" in alvo:
            self.publicar_clicks += 1
            if self.modal_publicar and not self.publicada:
                self.modal = True          # Publicar sozinho NÃO publica: abre o modal
            else:
                self.publicada = True
                self.url_atual = BP.TIKTOK_CONTENT_URL
        return {"clicked": True}

    def avaliar(self, expr, timeout=60.0):
        e = str(expr or "")
        if ":login" in e:
            return {"login": self.login, "href": self.url_atual}
        if ":dup" in e:      # duplicata só aparece DEPOIS da busca preenchida
            return [{"href": PUB, "text": LEGENDA}] if (self.duplicado and self.busca) else []
        if ":enviado" in e:
            return self.enviado
        if ":ler-descricao" in e:
            return self.caption
        if ":capa-ok" in e:
            return self.capa
        if ":frame" in e:
            self.capa = True
            return 1
        if ":conta" in e:
            if self.conta_no_upload is not None and "tiktokstudio/upload" in self.url_atual:
                return self.conta_no_upload
            return self.conta
        if ":modal-publicar" in e:
            return self.modal
        if ":estado-pos" in e:
            return {"sob_analise": self.sob_analise, "somente_eu": self.sob_analise,
                    "todos": not self.sob_analise, "texto": LEGENDA}
        if ":config" in e:
            return {"agora": True, "todos": True, "som_original": True,
                    "direitos_pendente": self.direitos_pendente,
                    "direitos_ok": not self.direitos_pendente,
                    "conteudo_pendente": self.conteudo_pendente,
                    "conteudo_ok": not self.conteudo_pendente,
                    "verificacao_pendente": self.direitos_pendente or self.conteudo_pendente,
                    "verificacoes_ok": not self.direitos_pendente and not self.conteudo_pendente}
        if ":url-publica" in e:
            return PUB if (self.publicada and not self.sem_evidencia) else ""
        return None


class FakeSessaoX:
    """Página fake do compose do X (modal): despacha `avaliar` pelos marcadores do driver."""

    def __init__(self, *, login=False, duplicado=False, caption_errada=False, nunca_enviado=False,
                 sem_evidencia=False, conta="maildoublecov", browser_id="",
                 rascunho_previo=False, url_publica=None):
        self.browser_id = browser_id
        self.conta = conta
        self.login = login
        self.duplicado = duplicado
        self.caption_errada = caption_errada
        self.nunca_enviado = nunca_enviado
        self.sem_evidencia = sem_evidencia
        self.rascunho_previo = rascunho_previo   # texto/mídia no compose ao abrir
        self.url_publica = url_publica or PUB_X
        self.url_atual = ""
        self.caption = "RASCUNHO VELHO" if rascunho_previo else ""
        self.enviado = False
        self.publicada = False
        self.descarta_clicks = 0
        self.publicar_clicks = 0
        self.close_clicks = 0
        self.save_post = False        # diálogo "Save post?" aberto (só com rascunho)
        self.uploads, self.fills, self.presses, self.clicks = [], [], [], []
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
        # o compose reabre com qualquer rascunho salvo do navegador (sessão)
        if "compose" in self.url_atual and self.rascunho_previo:
            self.caption = "RASCUNHO VELHO"
            self.enviado = True

    def href(self):
        return self.url_atual

    def snapshot(self):
        if self.save_post:
            return ('- heading "Save post?" [ref=e99]\n'
                    '- button "Discard" [ref=e98]\n'
                    '- button "Save" [ref=e97]')
        return ('- button "Close" [ref=e84]\n'
                '- textbox "What\'s happening?" [ref=e86]\n'
                '- button "Add media" [ref=e87]\n'
                '- button "Post" [ref=e96]')

    def upload(self, ref=None, selector=None, path="", **kw):
        self.uploads.append(str(path))
        if not self.nunca_enviado:
            self.enviado = True      # mídia anexada; o texto não é tocado pelo upload
        return {"files": [Path(str(path)).name]}

    def fill(self, ref=None, selector=None, value="", **kw):
        self.fills.append(str(value))
        self.caption = (str(value) + " ERRADO") if self.caption_errada else str(value)
        return {"filled": 1}

    def type(self, ref=None, selector=None, text="", **kw):
        self.caption = (str(text) + " ERRADO") if self.caption_errada else str(text)
        return {"typed": len(str(text))}

    def press(self, key="Escape"):
        self.presses.append(str(key))

    def click(self, ref=None, selector=None, **kw):
        alvo = str(ref or selector or "")
        self.clicks.append(alvo)
        if ref == "e86" or "happening" in alvo:
            return {"clicked": True}
        if ref == "e84" or alvo == "Close":
            self.close_clicks += 1
            if self.caption.strip() or self.enviado:
                self.save_post = True
            return {"clicked": True}
        if ref == "e98" or "Discard" in alvo:
            self.descarta_clicks += 1
            self.save_post = False
            self.caption = ""
            self.enviado = False
            return {"clicked": True}
        if ref == "e96" or alvo == "Post":
            self.publicar_clicks += 1
            self.publicada = True
            self.url_atual = "https://x.com/home"
            return {"clicked": True}
        return {"clicked": True}

    def avaliar(self, expr, timeout=60.0):
        e = str(expr or "")
        if ":x-login" in e:
            return {"login": self.login, "href": self.url_atual}
        if ":x-conta" in e:
            return self.conta
        if ":x-dup" in e:
            import re as _re
            m = _re.search(r'"((?:[^"\\]|\\.)*)"', e)
            frag = m.group(1) if m else ""
            return [{"href": PUB_X, "text": LEGENDA_X}] if (self.duplicado and frag and frag in LEGENDA_X) else []
        if ":x-post-pronto" in e:
            return bool(self.enviado and (self.publicada or self.caption.strip()))
        if ":x-ler-texto" in e:
            return self.caption
        if ":x-media-pronta" in e:
            return self.enviado
        if ":x-compose-fechado" in e:
            return self.publicada
        if ":x-url-publica" in e:
            return (self.url_publica if self.publicada and not self.sem_evidencia else "")
        return None


class DriverTikTok(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.mp4 = self.root / "clip.mp4"
        self.mp4.write_bytes(b"fake-mp4-bytes")

    def tearDown(self):
        self.tmp.cleanup()

    def publica(self, sessao, **kw):
        kw.setdefault("dormir", lambda s: None)
        kw.setdefault("poll_s", 0.01)
        kw.setdefault("config_timeout_s", 0.3)
        kw.setdefault("verify_timeout_s", 0.3)
        kw.setdefault("upload_timeout_s", 0.3)
        kw.setdefault("temp_root", self.root / "temp")
        return BP.publicar_tiktok(self.mp4, LEGENDA, sessao=sessao, **kw)

    def test_fluxo_completo_upload_caption_publicar_url(self):
        s = FakeSessao()
        r = self.publica(s)
        self.assertEqual(r["url"], PUB)
        self.assertEqual(r["metodo"], "browser")
        self.assertEqual(s.caption, LEGENDA)
        self.assertEqual(s.publicar_clicks, 1)
        self.assertTrue(s.fechada)
        enviado = Path(s.uploads[0])
        self.assertTrue(str(enviado).startswith(str(self.root / "temp")))
        self.assertEqual(enviado.read_bytes(), b"fake-mp4-bytes")
        self.assertEqual(r["sha256_copia"], hashlib.sha256(enviado.read_bytes()).hexdigest())
        self.assertEqual(r["thumbnail"]["metodo"], "frame_preview")
        self.assertTrue(r["thumbnail"]["aplicada"])
        self.assertIn("thumb externa não aplicada", r["thumbnail"]["limitacao"])
        self.assertIn("Escape", s.presses)
        self.assertEqual(s.busca, LEGENDA[:40])          # busca §1.3 antes do upload
        self.assertEqual(r["anti_duplicata"]["metodo"], "busca_studio_content")
        self.assertEqual(r["estado_publicacao"], "publicado")
        self.assertEqual(r["privacidade"], "Todos")
        self.assertEqual(r["comentario_fixo"]["status"], "pendente")

    def test_conta_errada_bloqueia_antes_do_upload(self):
        s = FakeSessao(conta="outraconta")
        with self.assertRaises(BP.BrowserPostError) as cm:
            self.publica(s, conta_esperada="minhaconta")
        self.assertEqual(cm.exception.codigo, "conta_errada")
        self.assertEqual(s.uploads, [])
        self.assertEqual(s.publicar_clicks, 0)

    def test_browser_divergente_na_sessao_bloqueia_antes_do_upload(self):
        s = FakeSessao(conta="therealcastclipps", browser_id="personal")
        with self.assertRaises(BP.BrowserPostError) as cm:
            self.publica(s, conta_esperada="therealcastclipps", browser_id="double-coverage")
        self.assertEqual(cm.exception.codigo, "browser_errado")
        self.assertEqual(s.uploads, [])
        self.assertEqual(s.publicar_clicks, 0)

    def test_browser_certo_na_sessao_publica_e_registra_browser(self):
        s = FakeSessao(conta="therealcastclipps", browser_id="double-coverage")
        r = self.publica(s, conta_esperada="therealcastclipps", browser_id="double-coverage")
        self.assertEqual(r["url"], PUB)
        self.assertEqual(r["browser"], "double-coverage")

    def test_conta_certa_publica_e_registra_origem_do_perfil(self):
        s = FakeSessao(conta="minhaconta")
        r = self.publica(s, conta_esperada="@MinhaConta",
                         origem="perfil clippia-business@gmail.com via browse")
        self.assertEqual(r["url"], PUB)
        self.assertEqual(r["origem"], "perfil clippia-business@gmail.com via browse")

    def test_checar_conta_js_le_video_do_proprio_canal(self):
        # Diagnose C16: no Studio/content os únicos @ são /@dono/video/<id> — a
        # trava tem que ler o dono; feed com donos diferentes segue vazio (fail-closed).
        self.assertIn("donos.size === 1", BP._JS_CONTA)
        self.assertIn("/video\\/", BP._JS_CONTA)  # casa links de vídeo /@dono/video/<id>

    def test_ref_por_rotulo_exato_nao_casa_salvar_rascunho(self):
        snap = ('- button "Salvar rascunho" [ref=e71]\n'
                '- button "Salvar" [ref=e50]')
        self.assertEqual(BP._ref_por_rotulo(snap, ("Salvar", "Save")), "e50")
        # sem rótulo exato, o passe substring segue como rede
        self.assertEqual(BP._ref_por_rotulo(snap, ("rascunho",)), "e71")

    def test_ref_por_rotulo_duplicado_fica_com_a_ultima(self):
        # Editor pós-upload traz o rótulo duplicado (oculto + visível): o
        # snapshot lista o oculto antes; a ÚLTIMA linha é a visível.
        snap = ('- button "Publicar" [ref=e123]\n'
                '- button "Publicar" [ref=e130]')
        self.assertEqual(BP._ref_por_rotulo(snap, ("Publicar", "Post")), "e130")

    def test_conta_nao_lida_bloqueia(self):
        s = FakeSessao(conta="")
        with self.assertRaises(BP.BrowserPostError) as cm:
            self.publica(s, conta_esperada="therealcastclipps")
        self.assertEqual(cm.exception.codigo, "conta_errada")
        self.assertEqual(s.uploads, [])

    def test_click_bridge_responde_beforeunload_e_repete_uma_vez(self):
        # Regressão C16 (3ª rodada): o Studio instala beforeunload na página de
        # upload; o 1º clique (Publicar) morria com "dialog is open". A sessão
        # Bridge aceita o diálogo e repete o clique UMA vez.
        chamadas = []
        dialog_respondido = {"ok": False}

        def fake_run(cmd, capture_output=True, text=True, timeout=None):
            chamadas.append([str(c) for c in cmd])
            if cmd[1] == "status":
                return SimpleNamespace(returncode=0, stderr="", stdout=json.dumps({
                    "extension": {"browsers": [
                        {"id": "double-coverage", "name": "double-coverage", "connected": True},
                        {"id": "personal", "name": "Personal", "connected": True}]},
                    "tabs": [{"tab": 999, "browser": "double-coverage"}]}))
            if cmd[1] == "tabs":
                return SimpleNamespace(returncode=0, stdout='{"tab": 999, "browser": "double-coverage"}', stderr="")
            if cmd[1] == "dialog":
                dialog_respondido["ok"] = True
                return SimpleNamespace(returncode=0, stdout='{"handled": true}', stderr="")
            if cmd[1] == "click" and not dialog_respondido["ok"]:
                return SimpleNamespace(
                    returncode=1, stdout="",
                    stderr='A beforeunload dialog is open: "". The page is paused')
            return SimpleNamespace(returncode=0, stdout='{"clicked": true}', stderr="")

        sessao = BP.BrowseBridgeSessao(grupo="tiktok-c16", run=fake_run, browser_id="double-coverage")
        sessao._tab = 999
        r = sessao.click(selector='button:has-text("Publicar")')
        self.assertEqual(r.get("clicked"), True)
        self.assertEqual([c[1] for c in chamadas].count("dialog"), 1)
        self.assertIn("--action", chamadas[[c[1] for c in chamadas].index("dialog")])
        self.assertEqual([c[1] for c in chamadas].count("click"), 2)

    def test_conta_provada_no_content_nao_recheca_no_upload(self):
        # Regressão C16 (2ª rodada): conta certa no Studio/content, mas a página
        # de upload não expõe @ nenhum — a recheca devolvia vazio e bloqueava
        # com conta_errada @? ANTES de subir. A prova do content vale p/ a sessão.
        s = FakeSessao(conta="therealcastclipps", conta_no_upload="", browser_id="double-coverage")
        r = self.publica(s, conta_esperada="therealcastclipps", browser_id="double-coverage")
        self.assertEqual(r["url"], PUB)
        self.assertGreaterEqual(len(s.uploads), 1)

    def test_thumb_externa_existente_e_usada(self):
        thumb = self.root / "thumb.png"
        thumb.write_bytes(b"png")
        s = FakeSessao()
        r = self.publica(s, thumb=thumb)
        self.assertEqual(r["thumbnail"]["metodo"], "upload_externa")
        self.assertTrue(r["thumbnail"]["aplicada"])
        self.assertEqual(len(s.uploads), 2)

    def test_anti_duplicata_aborta_antes_do_upload(self):
        s = FakeSessao(duplicado=True)
        with self.assertRaises(BP.BrowserPostError) as cm:
            self.publica(s)
        self.assertEqual(cm.exception.codigo, "duplicado_encontrado")
        self.assertEqual(s.uploads, [])
        self.assertEqual(s.publicar_clicks, 0)
        # a conferência usou a BUSCA do Studio (tiktok.md §1.3), não só a lista
        self.assertEqual(s.busca, LEGENDA[:40])
        self.assertIn("Enter", s.presses)

    def test_login_necessario_sem_publicar_nem_upload(self):
        s = FakeSessao(login=True)
        with self.assertRaises(BP.LoginNecessarioTikTok) as cm:
            self.publica(s)
        self.assertEqual(cm.exception.codigo, "login_necessario")
        self.assertIn("Edge pessoal", str(cm.exception))
        self.assertIn("TikTok", str(cm.exception))
        self.assertEqual(s.uploads, [])
        self.assertEqual(s.publicar_clicks, 0)

    def test_caption_divergente_nao_publica(self):
        s = FakeSessao(caption_errada=True)
        with self.assertRaises(BP.BrowserPostError) as cm:
            self.publica(s)
        self.assertEqual(cm.exception.codigo, "caption_divergente")
        self.assertEqual(s.publicar_clicks, 0)

    def test_upload_nao_confirmado(self):
        s = FakeSessao(nunca_enviado=True)
        with self.assertRaises(BP.BrowserPostError) as cm:
            self.publica(s)
        self.assertEqual(cm.exception.codigo, "upload_nao_confirmado")
        self.assertEqual(s.publicar_clicks, 0)

    def test_conteudo_simples_pendente_publica_com_aviso(self):
        # Caso C16: "verificação de conteúdo simples" em andamento ~10min NÃO
        # liberou e publicar manualmente funcionou (entrou em análise). O gate
        # espera só a graça (config_timeout_s) e publica registrando o aviso.
        s = FakeSessao(config_pendente=True)   # legado = conteúdo simples pendente
        r = self.publica(s)
        self.assertEqual(r["url"], PUB)
        self.assertEqual(s.publicar_clicks, 1)
        self.assertTrue(r["verificacoes"]["conteudo_pendente"])
        self.assertFalse(r["verificacoes"]["direitos_pendente"])

    def test_direitos_autorais_pendente_bloqueia(self):
        s = FakeSessao(direitos_pendente=True)
        with self.assertRaises(BP.BrowserPostError) as cm:
            self.publica(s)
        self.assertEqual(cm.exception.codigo, "verificacao_pendente")
        self.assertIn("direitos autorais", str(cm.exception))
        self.assertEqual(s.publicar_clicks, 0)

    def test_modal_publicar_agora_e_clicado_e_publica(self):
        s = FakeSessao(modal_publicar=True)
        r = self.publica(s)
        self.assertEqual(r["url"], PUB)
        self.assertEqual(s.publicar_clicks, 1)
        self.assertEqual(s.publicar_agora_clicks, 1)
        self.assertEqual(r["modal_publicar_agora_clicks"], 1)

    def test_em_analise_registra_estado_e_comentario_pendente(self):
        s = FakeSessao(sob_analise=True)
        r = self.publica(s, comentario_fixo="Comentário fixado teste")
        self.assertEqual(r["url"], PUB)
        self.assertEqual(r["estado_publicacao"], "em_analise_somente_eu")
        self.assertEqual(r["privacidade"], "Somente eu")
        self.assertTrue(r["sob_analise"])
        cf = r["comentario_fixo"]
        self.assertEqual(cf["status"], "pendente")
        self.assertEqual(cf["codigo"], "comentario_fixo_pendente_privacidade")
        self.assertIn("Privacidade=Todos", cf["motivo"])
        self.assertEqual(cf["texto"], "Comentário fixado teste")

    def test_publicacao_sem_evidencia(self):
        s = FakeSessao(sem_evidencia=True)
        with self.assertRaises(BP.BrowserPostError) as cm:
            self.publica(s)
        self.assertEqual(cm.exception.codigo, "publicacao_sem_evidencia")
        self.assertEqual(s.publicar_clicks, 1)


class FakeRunBrowse:
    """Fake do subprocesso `browse`: status/tabs/navigate/eval/snapshot sem navegador real."""

    def __init__(self, *, browsers, conta="", tab_browser="double-coverage", tab_id=999):
        self.browsers = browsers
        self.conta = conta
        self.tab_browser = tab_browser
        self.tab_id = tab_id
        self.cmds = []

    def __call__(self, cmd, **kw):
        self.cmds.append(list(cmd))
        ok = lambda out, rc=0: SimpleNamespace(returncode=rc, stdout=out, stderr="")  # noqa: E731
        args = list(cmd[1:])
        if args[:1] == ["status"]:
            return ok(json.dumps({"connected": True, "extension": {"browsers": self.browsers},
                                  "tabs": [{"tab": self.tab_id, "browser": self.tab_browser,
                                            "url": "about:blank"}]}))
        if args[:2] == ["tabs", "new"]:
            return ok(json.dumps({"tab": self.tab_id}))
        if args[:1] == ["eval"]:
            expr = args[args.index("--expression") + 1] if "--expression" in args else ""
            if ":login" in expr:
                return ok(json.dumps({"login": False, "href": "https://www.tiktok.com/tiktokstudio/content"}))
            if ":conta" in expr:
                return ok(json.dumps(self.conta))
            return ok(json.dumps(None))
        if args[:1] == ["snapshot"]:
            return ok('- textbox "Pesquise a descrição da publicação" [ref=e5]')
        return ok(json.dumps({"ok": True}))


BROWSERS_CLI = [
    {"id": "personal", "name": "Personal", "default": True, "connected": True},
    {"id": "double-coverage", "name": "double-coverage", "default": False, "connected": True},
]


class BrowseBridgeCli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.mp4 = self.root / "clip.mp4"
        self.mp4.write_bytes(b"fake-mp4-bytes")

    def tearDown(self):
        self.tmp.cleanup()

    def _publica(self, fake):
        return BP.publicar_tiktok(
            self.mp4, LEGENDA, conta_esperada="therealcastclipps", browser_id="double-coverage",
            sessao_factory=lambda: BP.BrowseBridgeSessao(grupo="tiktok-c16", run=fake,
                                                         browser_id="double-coverage"),
            dormir=lambda s: None, poll_s=0.01, config_timeout_s=0.3, verify_timeout_s=0.3,
            upload_timeout_s=0.3, temp_root=self.root / "temp")

    def test_aba_abre_com_browser_configurado(self):
        fake = FakeRunBrowse(browsers=BROWSERS_CLI)
        sessao = BP.BrowseBridgeSessao(grupo="tiktok-c16", run=fake, browser_id="double-coverage")
        novos = [c for c in fake.cmds if c[1:3] == ["tabs", "new"]]
        self.assertEqual(len(novos), 1)
        self.assertEqual(novos[0][novos[0].index("--browser") + 1], "double-coverage")
        self.assertEqual(str(sessao._tab), "999")
        sessao.fechar()

    def test_browser_configurado_desconectado_erro_antes_da_aba_e_do_upload(self):
        fake = FakeRunBrowse(browsers=[
            {"id": "personal", "name": "Personal", "default": True, "connected": True},
            {"id": "double-coverage", "name": "double-coverage", "default": False, "connected": False}])
        with self.assertRaises(BP.BrowserPostError) as cm:
            self._publica(fake)
        self.assertEqual(cm.exception.codigo, "browser_errado")
        self.assertIn("SEM fallback", str(cm.exception))
        self.assertFalse([c for c in fake.cmds if c[1:3] == ["tabs", "new"]])  # nem abriu aba
        self.assertFalse([c for c in fake.cmds if c[1:2] == ["upload"]])

    def test_aba_em_outro_browser_erro_e_fecha(self):
        fake = FakeRunBrowse(browsers=BROWSERS_CLI, tab_browser="personal")
        with self.assertRaises(BP.BrowserPostError) as cm:
            self._publica(fake)
        self.assertEqual(cm.exception.codigo, "browser_errado")
        self.assertTrue([c for c in fake.cmds if c[1:3] == ["tabs", "close"]])  # fechou a aba errada
        self.assertFalse([c for c in fake.cmds if c[1:2] == ["upload"]])

    def test_conta_errada_via_cli_bloqueia_antes_do_upload(self):
        fake = FakeRunBrowse(browsers=BROWSERS_CLI, conta="outraconta")
        with self.assertRaises(BP.BrowserPostError) as cm:
            self._publica(fake)
        self.assertEqual(cm.exception.codigo, "conta_errada")
        self.assertFalse([c for c in fake.cmds if c[1:2] == ["upload"]])  # nada enviado


class PrepararMp4(unittest.TestCase):
    def test_copia_pequena_em_temp_sha_da_copia(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "orig.mp4"
            src.write_bytes(b"conteudo-original")
            prep = BP.preparar_mp4(src, temp_root=Path(td) / "t")
            self.assertEqual(prep["path"].read_bytes(), b"conteudo-original")
            self.assertEqual(prep["sha256"], hashlib.sha256(b"conteudo-original").hexdigest())
            self.assertFalse(prep["reencodado"])
            self.assertEqual(src.read_bytes(), b"conteudo-original")

    def test_acima_de_50mb_reencoda_copia_e_preserva_original(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "grande.mp4"
            with src.open("wb") as f:
                f.truncate(BP.LIMITE_COPIA_BYTES + 1)
            chamadas = []

            def fake_ffmpeg(cmd, **kw):
                chamadas.append(cmd)
                Path(cmd[-1]).write_bytes(b"pequeno-reencodado")
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            prep = BP.preparar_mp4(src, temp_root=Path(td) / "t", ffmpeg_runner=fake_ffmpeg)
            cmd = chamadas[0]
            self.assertEqual(cmd[cmd.index("-c:v") + 1], "libx264")
            self.assertIn("15M", cmd)
            self.assertTrue(prep["reencodado"])
            self.assertLessEqual(prep["bytes"], BP.LIMITE_COPIA_BYTES)
            self.assertEqual(prep["sha256"], hashlib.sha256(b"pequeno-reencodado").hexdigest())
            self.assertEqual(src.stat().st_size, BP.LIMITE_COPIA_BYTES + 1)


class Rota(unittest.TestCase):
    def test_plano_tiktok_browser_demais_postiz(self):
        self.assertEqual(BP.montar_plano_rota(["tiktok", "youtube", "instagram"]),
                         {"tiktok": "browser", "youtube": "postiz", "instagram": "postiz"})
        self.assertEqual(BP.montar_plano_rota(["tiktok"], tiktok_browser=False), {"tiktok": "postiz"})

    def test_tiktok_browser_nunca_chama_postiz(self):
        postiz, browser = [], []
        r = BP.executar_rota(["tiktok"],
                             postiz_fn=lambda pl: postiz.append(pl) or {"ok": True, "url": "x"},
                             browser_fn=lambda pl: browser.append(pl) or {"ok": True, "url": PUB})
        self.assertEqual(postiz, [])
        self.assertEqual(browser, ["tiktok"])
        self.assertEqual(r["tiktok"]["metodo"], "browser")

    def test_postiz_ok_browser_nao_roda_dedupe(self):
        browser = []
        r = BP.executar_rota(["youtube"],
                             postiz_fn=lambda pl: {"ok": True, "url": "https://youtu.be/x"},
                             browser_fn=lambda pl: browser.append(pl) or {"ok": True, "url": PUB})
        self.assertEqual(browser, [])
        self.assertEqual(r["youtube"]["metodo"], "postiz")

    def test_falha_postiz_cai_no_fallback_1x(self):
        browser = []

        def postiz_falha(pl):
            raise RuntimeError("postiz recusou")

        r = BP.executar_rota(["youtube"], postiz_fn=postiz_falha,
                             browser_fn=lambda pl: browser.append(pl) or {"ok": True, "url": "https://youtu.be/x"})
        self.assertEqual(browser, ["youtube"])
        self.assertEqual(r["youtube"]["metodo"], "browser_fallback")
        self.assertTrue(r["youtube"]["ok"])

    def test_fallback_nao_implementado_nomeado(self):
        def via_publicar(pl):
            return BP.publicar_por_browser(pl, "x.mp4")

        r = BP.executar_rota(["instagram"], postiz_fn=lambda pl: {"ok": False, "erro": "recusou"},
                             browser_fn=via_publicar)
        self.assertFalse(r["instagram"]["ok"])
        self.assertEqual(r["instagram"]["codigo"], "browser_fallback_nao_implementado")
        self.assertIn("browser_fallback_nao_implementado:instagram", r["instagram"]["erro"])

    def test_ambiguo_postiz_nenhum_retry_nem_browser(self):
        browser = []

        def postiz_ambiguo(pl):
            raise RuntimeError("criação via API ambígua: pode ter criado; escrita NÃO repetida")

        r = BP.executar_rota(["youtube"], postiz_fn=postiz_ambiguo,
                             browser_fn=lambda pl: browser.append(pl) or {"ok": True, "url": "x"})
        self.assertEqual(browser, [])
        self.assertFalse(r["youtube"]["ok"])
        self.assertEqual(r["youtube"]["metodo"], "postiz_ambiguo")
        self.assertEqual(r["youtube"]["codigo"], "postiz_ambiguo")
        # dict ambíguo também não cai no fallback
        r2 = BP.executar_rota(["youtube"],
                              postiz_fn=lambda pl: {"ok": False, "ambiguo": True, "erro": "ambíguo"},
                              browser_fn=lambda pl: browser.append(pl) or {"ok": True, "url": "x"})
        self.assertEqual(browser, [])
        self.assertEqual(r2["youtube"]["codigo"], "postiz_ambiguo")

    def test_ambiguo_com_texto_acentuado_sem_a_marca_conhecida(self):
        # "criação ambígua" (com acento) não contém a substring "ambigua" sem acento;
        # a marca é o RADICAL acentuado "ambíg" — sem isso cai no fallback e DUPLICA
        browser = []
        r = BP.executar_rota(["youtube"],
                             postiz_fn=lambda pl: {"ok": False, "erro": "criação ambígua no servidor"},
                             browser_fn=lambda pl: browser.append(pl) or {"ok": True, "url": "x"})
        self.assertEqual(browser, [])
        self.assertFalse(r["youtube"]["ok"])

    def test_trilha_abandonada_falha_sem_travar_o_processo(self):
        # natureza: worker NÃO-daemon segura o processo no exit (trilha abandonada
        # por --parallel-timeout bloquearia o encerramento do CLI até ela acabar).
        # O fix é um executor dedicado com threads daemon (helpers de browserpost).
        self.assertTrue(BP._executor_daemon)
        ex = BP._executor_daemon(1)
        try:
            ex.submit(lambda: None).result(timeout=5)
            threads = [t for t in ex._threads if t.is_alive()]
            self.assertTrue(threads)
            self.assertTrue(all(t.daemon for t in threads))
        finally:
            ex.shutdown(wait=False, cancel_futures=True)

    def test_paralelo_timeout_nomeado_sem_retry(self):
        libera = threading.Event()
        browser = []

        def postiz_lento(pl):
            libera.wait(timeout=5)
            return {"ok": True, "url": "https://youtu.be/x"}

        try:
            r = BP.executar_rota(["tiktok", "youtube"], postiz_fn=postiz_lento,
                                 browser_fn=lambda pl: browser.append(pl) or {"ok": True, "url": PUB},
                                 timeout_s=0.2)
        finally:
            libera.set()
        self.assertTrue(r["tiktok"]["ok"])
        self.assertFalse(r["youtube"]["ok"])
        self.assertEqual(r["youtube"]["codigo"], "paralelo_timeout")
        self.assertEqual(browser, ["tiktok"])  # fallback do youtube NÃO rodou


CANAIS = [
    {"id": "tt1", "identifier": "tiktok", "name": "TT DC", "profile": "dc_tt", "username": "dc_tt", "disabled": False, "customer": {"id": "cust-1", "name": "Double Coverage"}},
    {"id": "yt1", "identifier": "youtube", "name": "YT DC", "profile": "dc_yt", "username": "dc_yt", "disabled": False, "customer": {"id": "cust-1", "name": "Double Coverage"}},
    {"id": "ig1", "identifier": "instagram", "name": "IG DC", "profile": "dc_ig", "username": "dc_ig", "disabled": False, "customer": {"id": "cust-1", "name": "Double Coverage"}},
]
GRUPOS = [{"id": "cust-1", "name": "Double Coverage"}]


class PostSendRota(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / "double-coverage" / "camp"
        self.pasta = root / "cortes" / "020 Teste"
        (self.pasta / "_fontes" / "a").mkdir(parents=True)
        (self.pasta / "x-a.mp4").write_bytes(b"0")
        (root / ".clippia").mkdir()
        (root / ".clippia" / "campanha.json").write_text(json.dumps({"hashtags_base": ["DoubleCoverage"]}), encoding="utf-8")
        (self.pasta / "_fontes" / "a" / "clip.post.json").write_text(json.dumps(
            {"caption_short": f"Legenda #DoubleCoverage", "youtube_description": "Descricao #DoubleCoverage",
             "titles": ["Titulo"], "cta_question": "Opinião?"}), encoding="utf-8")
        self.c = Campaign(root)
        self._salvo_x_ativos = getattr(PS, "X_BROWSERS_ATIVOS", None)
        self.chamadas = []
        self.canais = [dict(c) for c in CANAIS]
        self.falha_create = False
        self.falha_ids = set()       # ids de integração cujo posts:create falha (falha clara)
        self.cria_erro = ""          # texto devolvido no create falho (ex.: ambíguo)
        self.eventos_par = None      # {"ordem": list, "browser": Event, "postiz": Event} p/ provar paralelismo
        self._salvos = (PS.RUN, PS.SLEEP, PS._comando, PS.API_LIGADA, PS.BROWSERPOST_TIKTOK, PS.BROWSER_FALLBACK,
                        PS.BROWSERPOST_X if hasattr(PS, "BROWSERPOST_X") else None)
        PS.RUN, PS.SLEEP = self.fake, lambda s: None
        PS._comando = lambda exe: [exe]
        PS.API_LIGADA = False
        PS.BROWSERPOST_TIKTOK = None
        PS.BROWSER_FALLBACK = None
        if hasattr(PS, "BROWSERPOST_X"):
            PS.BROWSERPOST_X = None

    def tearDown(self):
        (PS.RUN, PS.SLEEP, PS._comando, PS.API_LIGADA, PS.BROWSERPOST_TIKTOK, PS.BROWSER_FALLBACK,
         _bx) = self._salvos
        if hasattr(PS, "BROWSERPOST_X"):
            PS.BROWSERPOST_X = _bx
        if hasattr(PS, "X_BROWSERS_ATIVOS"):
            PS.X_BROWSERS_ATIVOS = self._salvo_x_ativos
        self.tmp.cleanup()

    def fake(self, cmd, **kw):
        self.chamadas.append(list(cmd[1:]))
        ok = lambda out, rc=0: SimpleNamespace(returncode=rc, stdout=out, stderr="")  # noqa: E731
        if cmd[1] == "upload":
            return ok('{"path": "https://m/x.mp4", "status": "ready"}')
        if cmd[1] == "integrations:groups":
            return ok(json.dumps(GRUPOS))
        if cmd[1] == "integrations:list":
            return ok(json.dumps(getattr(self, "canais", CANAIS)))
        if cmd[1] == "posts:create":
            if self.eventos_par is not None:
                self.eventos_par["ordem"].append("postiz_inicio")
                self.eventos_par["postiz"].set()
                self.eventos_par["browser"].wait(timeout=5)
                self.eventos_par["ordem"].append("postiz_fim")
            falha = self.falha_create or any(fid in str(cmd) for fid in self.falha_ids)
            return ok(self.cria_erro, 1) if falha else ok('{"id": "post1"}')
        return ok('{"id": "post1"}')

    def args(self, **kw):
        base = dict(campaign="x", clip="C20", episode="", platforms="tiktok,youtube", integration="",
                    when="+12m", public=False, private=False, confirm=False, again=False,
                    ignore_preflight=False, via="auto", versions="", draft=False,
                    no_tiktok_browser=False, no_x_browser=False, no_browser_fallback=False,
                    no_parallel=False, parallel_timeout=0.0)
        return Namespace(**{**base, **kw})

    def roda(self, **kw):
        with contextlib.redirect_stdout(io.StringIO()) as o:
            PS.cmd_post_send(self.args(**kw), self.c)
        return o.getvalue()

    def test_dry_run_imprime_rota_sem_chamar_browser(self):
        PS.X_BROWSERS_ATIVOS = lambda c: True  # grupo declara x_browsers (determinístico)
        chamadas_browser, fallback = [], []
        PS.BROWSERPOST_TIKTOK = lambda mp4, texto, **k: chamadas_browser.append(1) or {"url": PUB}
        PS.BROWSER_FALLBACK = lambda *a, **k: fallback.append(a) or {"url": "x"}
        out = self.roda()
        self.assertEqual(chamadas_browser, [])
        self.assertEqual(fallback, [])
        self.assertIn("tiktok->browser", out)
        self.assertIn("metodo=browser", out)
        self.assertIn("paralelo:", out)          # dry-run fiel: trilhas previstas
        self.assertIn("browser(tiktok) ∥ postiz(youtube)", out)
        self.assertIn("x: browser", out)
        self.assertIn("fallback previsto:", out)
        self.assertIn("browser_fallback_nao_implementado", out)
        creates = [c for c in self.chamadas if c and c[0] == "posts:create"]
        uploads = [c for c in self.chamadas if c and c[0] == "upload"]
        self.assertEqual(creates, [])
        self.assertEqual(uploads, [])            # zero chamadas externas de envio

    def test_tiktok_sem_canal_postiz_usa_rota_browser(self):
        # Sem tiktok no grupo Postiz: a rota browser (padrão) NÃO pode exigir canal.
        PS.BROWSERPOST_TIKTOK = lambda mp4, texto, **k: {"url": PUB}
        self.canais = [c for c in self.canais if c["identifier"] != "tiktok"]
        self.roda(confirm=True, platforms="tiktok", no_parallel=True)
        reg = json.loads((self.c.interno / "postiz" / "C20.json").read_text(encoding="utf-8"))
        tt = next(p for p in reg["posts"] if p["plataforma"] == "tiktok")
        self.assertEqual(tt["via"], "browser")
        creates = [c for c in self.chamadas if c and c[0] == "posts:create"]
        self.assertEqual(creates, [])

    def test_confirm_tiktok_browser_youtube_postiz(self):
        PS.BROWSERPOST_TIKTOK = lambda mp4, texto, **k: {"url": PUB}
        self.roda(confirm=True)
        creates = [c for c in self.chamadas if c and c[0] == "posts:create"]
        self.assertTrue(creates)
        self.assertTrue(all("tt1" not in c for c in creates))
        self.assertTrue(any("yt1" in c for c in creates))
        reg = json.loads((self.c.interno / "postiz" / "C20.json").read_text(encoding="utf-8"))
        tt = next(p for p in reg["posts"] if p["plataforma"] == "tiktok")
        self.assertEqual(tt["via"], "browser")
        self.assertEqual(tt["metodo"], "browser")
        self.assertEqual(tt["url_post"], PUB)
        self.assertEqual(tt["origem"], "Edge pessoal via extensão browse")
        yt = next(p for p in reg["posts"] if p["plataforma"] == "youtube")
        self.assertEqual(yt["metodo"], "postiz")
        self.assertEqual(yt["via"], "cli")

    def test_registro_browser_preserva_estado_e_comentario_pendente(self):
        cap = {}

        def tt(mp4, texto, **k):
            cap.update(k)
            return {"url": PUB, "estado_publicacao": "em_analise_somente_eu",
                    "privacidade": "Somente eu", "sob_analise": True,
                    "verificacoes": {"conteudo_pendente": True},
                    "comentario_fixo": {"status": "pendente", "codigo": "comentario_fixo_pendente_privacidade",
                                        "motivo": "x", "texto": cap.get("comentario_fixo", "")}}
        PS.BROWSERPOST_TIKTOK = tt
        self.roda(confirm=True, platforms="tiktok", no_parallel=True)
        self.assertEqual(cap.get("comentario_fixo"), "Opinião?")   # cta_question do plano
        reg = json.loads((self.c.interno / "postiz" / "C20.json").read_text(encoding="utf-8"))
        entry = next(p for p in reg["posts"] if p["plataforma"] == "tiktok")
        self.assertEqual(entry["estado_publicacao"], "em_analise_somente_eu")
        self.assertEqual(entry["privacidade"], "Somente eu")
        self.assertEqual(entry["comentario_fixo"]["codigo"], "comentario_fixo_pendente_privacidade")
        self.assertEqual(reg["falhas"] if "falhas" in reg else [], [])   # post NÃO virou falha

    def test_confirm_x_browser_quando_grupo_declara_x_browsers(self):
        # Grupo/grupo do settings declara x_browsers double-coverage: X sai pelo
        # browser (seam BROWSERPOST_X), NUNCA pelo Postiz — mesmo havendo canal
        # X conectado no grupo (x1). Sem declaração, o caminho continua Postiz.
        self.assertTrue(hasattr(PS, "X_BROWSERS_ATIVOS"))
        PS.X_BROWSERS_ATIVOS = lambda c: True
        PS.BROWSERPOST_TIKTOK = lambda mp4, texto, **k: {"url": PUB}
        cap = {}

        def x_seam(mp4, texto, **k):
            cap.update(k)
            return {"url": PUB_X}
        PS.BROWSERPOST_X = x_seam
        self.canais = [dict(c) for c in CANAIS] + [
            {"id": "x1", "identifier": "x", "name": "X DC", "profile": "maildoublecov",
             "username": "maildoublecov", "disabled": False, "customer": {"id": "cust-1"}}]
        self.roda(confirm=True, platforms="tiktok,x")
        creates = [c for c in self.chamadas if c and c[0] == "posts:create"]
        self.assertEqual([c for c in creates if any("x1" in str(part) for part in c)], [])
        reg = json.loads((self.c.interno / "postiz" / "C20.json").read_text(encoding="utf-8"))
        entry = next(p for p in reg["posts"] if p["plataforma"] == "x")
        self.assertEqual(entry["via"], "browser")
        self.assertEqual(entry["metodo"], "browser")
        self.assertEqual(entry["url_post"], PUB_X)

    def test_no_x_browser_volta_x_ao_postiz(self):
        PS.BROWSERPOST_X = lambda mp4, texto, **k: {"url": PUB_X}
        self.canais = [dict(c) for c in CANAIS] + [
            {"id": "x1", "identifier": "x", "name": "X DC", "profile": "maildoublecov",
             "username": "maildoublecov", "disabled": False, "customer": {"id": "cust-1"}}]
        self.roda(confirm=True, platforms="x", no_x_browser=True)
        creates = [c for c in self.chamadas if c and c[0] == "posts:create"]
        self.assertTrue(any("x1" in str(part) for c in creates for part in c))
        reg = json.loads((self.c.interno / "postiz" / "C20.json").read_text(encoding="utf-8"))
        entry = next(p for p in reg["posts"] if p["plataforma"] == "x")
        self.assertEqual(entry["metodo"], "postiz")

    def test_no_tiktok_browser_volta_ao_postiz(self):
        chamadas_browser = []
        PS.BROWSERPOST_TIKTOK = lambda mp4, texto, **k: chamadas_browser.append(1) or {"url": PUB}
        self.roda(confirm=True, no_tiktok_browser=True)
        self.assertEqual(chamadas_browser, [])
        creates = [c for c in self.chamadas if c and c[0] == "posts:create"]
        self.assertTrue(any("tt1" in c for c in creates))

    def test_falha_postiz_cai_no_fallback_browser_1x(self):
        self.falha_create = True
        fallback = []
        PS.BROWSER_FALLBACK = lambda pl, mp4, texto, titulo, **k: fallback.append(pl) or {"url": "https://youtu.be/x"}
        self.roda(confirm=True, platforms="youtube")
        self.assertEqual(fallback, ["youtube"])
        reg = json.loads((self.c.interno / "postiz" / "C20.json").read_text(encoding="utf-8"))
        yt = next(p for p in reg["posts"] if p["plataforma"] == "youtube")
        self.assertEqual(yt["via"], "browser_fallback")
        self.assertEqual(yt["metodo"], "browser_fallback")
        self.assertEqual(yt["url_post"], "https://youtu.be/x")
        self.assertEqual(yt["origem"], "Edge pessoal via extensão browse")
        self.assertIn("posts:create falhou", yt["erro_postiz"])

    def test_paralelo_browser_e_postiz_ao_mesmo_tempo(self):
        ev = {"ordem": [], "browser": threading.Event(), "postiz": threading.Event()}
        self.eventos_par = ev

        def tiktok_browser(mp4, texto, **k):
            ev["ordem"].append("browser_inicio")
            ev["browser"].set()
            ev["postiz"].wait(timeout=5)
            ev["ordem"].append("browser_fim")
            return {"url": PUB}

        PS.BROWSERPOST_TIKTOK = tiktok_browser
        self.roda(confirm=True)  # tiktok,youtube
        ordem = ev["ordem"]
        # ambos os inícios antes de qualquer fim => trilhas realmente paralelas
        self.assertLess(max(ordem.index("browser_inicio"), ordem.index("postiz_inicio")),
                        min(ordem.index("browser_fim"), ordem.index("postiz_fim")))
        reg = json.loads((self.c.interno / "postiz" / "C20.json").read_text(encoding="utf-8"))
        self.assertEqual({p["plataforma"] for p in reg["posts"]}, {"tiktok", "youtube"})

    def test_falha_clara_fallback_so_nas_nao_publicadas(self):
        self.falha_ids = {"ig1"}  # youtube cria ok no Postiz; instagram falha claro
        fallback, tt = [], []
        PS.BROWSERPOST_TIKTOK = lambda mp4, texto, **k: tt.append(1) or {"url": PUB}
        PS.BROWSER_FALLBACK = lambda pl, mp4, texto, titulo, **k: fallback.append(pl) or {"url": f"https://ex/{pl}"}
        self.roda(confirm=True, platforms="tiktok,youtube,instagram")
        self.assertEqual(fallback, ["instagram"])   # 1x, só a não publicada
        self.assertEqual(tt, [1])
        reg = json.loads((self.c.interno / "postiz" / "C20.json").read_text(encoding="utf-8"))
        por_pl = {p["plataforma"]: p for p in reg["posts"]}
        self.assertEqual(por_pl["youtube"]["metodo"], "postiz")       # dedupe: não republica
        self.assertEqual(por_pl["instagram"]["via"], "browser_fallback")
        self.assertEqual(por_pl["instagram"]["url_post"], "https://ex/instagram")

    def test_sucesso_postiz_browser_fallback_nao_roda(self):
        fallback = []
        PS.BROWSER_FALLBACK = lambda pl, mp4, texto, titulo, **k: fallback.append(pl) or {"url": "x"}
        self.roda(confirm=True, platforms="youtube,instagram")
        self.assertEqual(fallback, [])
        reg = json.loads((self.c.interno / "postiz" / "C20.json").read_text(encoding="utf-8"))
        self.assertTrue(all(p["metodo"] == "postiz" for p in reg["posts"]))

    def test_timeout_paralelo_nao_faz_fallback_nem_registra_tarde(self):
        # trilha Postiz estoura --parallel-timeout: resultado AMBÍGUO nomeado, sem
        # fallback browser; e a trilha abandonada, ao terminar depois, NÃO pode
        # gravar publicação por cima do aviso de timeout
        import threading as _th
        ev_lento = _th.Event()
        ev_fim = _th.Event()

        def tiktok_lento(mp4, texto, **k):
            ev_lento.wait(timeout=8)
            ev_fim.set()
            return {"url": PUB}

        def postiz_lento(pl):
            ev_lento.wait(timeout=8)
            return {"ok": True, "url": "https://youtu.be/x"}

        # browserpost (via real) não corre aqui p/ não lapidar timing: o núcleo
        # protegido é _executar_envio — simulo a trilha browser lenta via seam
        PS.BROWSERPOST_TIKTOK = tiktok_lento
        # Postiz rápido e ok: so o browser estoura o timeout
        try:
            self.roda(confirm=True, platforms="tiktok,youtube", parallel_timeout=0.3)
        except SystemExit as e:
            self.assertEqual(getattr(e, "codigo", ""), "paralelo_timeout")
        else:                                   # não deveria chegar aqui
            ev_lento.set()
            self.fail("esperava SystemExit paralelo_timeout")
        ev_lento.set()
        self.assertTrue(ev_fim.wait(timeout=5))
        import time as _t
        _t.sleep(0.6)                            # trilha abandonada phishou: registro não pode mudar
        reg = json.loads((self.c.interno / "postiz" / "C20.json").read_text(encoding="utf-8"))
        plats = [p["plataforma"] for p in reg["posts"]]
        self.assertNotIn("tiktok", plats)        # NÃO gravou tarde por cima do timeout
        self.assertTrue(any(f["codigo"] == "paralelo_timeout" for f in reg["falhas"]))

    def test_ambiguo_postiz_sem_fallback_nem_retry(self):
        self.falha_ids = {"yt1"}
        self.cria_erro = "criação via API ambígua: pode ter criado; escrita NÃO repetida"
        fallback = []
        PS.BROWSER_FALLBACK = lambda pl, mp4, texto, titulo, **k: fallback.append(pl) or {"url": "x"}
        with self.assertRaises(SystemExit) as cm:
            self.roda(confirm=True, platforms="youtube")
        self.assertEqual(fallback, [])
        self.assertEqual(getattr(cm.exception, "codigo", ""), "postiz_ambiguo")
        self.assertIn("postiz_ambiguo", str(cm.exception))
        reg = json.loads((self.c.interno / "postiz" / "C20.json").read_text(encoding="utf-8"))
        self.assertEqual(reg["posts"], [])
        self.assertEqual(reg["falhas"][0]["codigo"], "postiz_ambiguo")
        self.assertEqual(reg["falhas"][0]["plataforma"], "youtube")


class DriverX(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.mp4 = self.root / "clip.mp4"
        self.mp4.write_bytes(b"fake-mp4-bytes")

    def tearDown(self):
        self.tmp.cleanup()

    def publica(self, sessao, **kw):
        kw.setdefault("dormir", lambda s: None)
        kw.setdefault("poll_s", 0.01)
        kw.setdefault("upload_timeout_s", 0.3)
        kw.setdefault("verify_timeout_s", 0.3)
        kw.setdefault("temp_root", self.root / "temp")
        kw.setdefault("busca_url", "https://x.com/search?q=" + _up.quote(LEGENDA_X[:60], safe="") + "&src=typed_query&f=live")
        return BP.publicar_x(self.mp4, LEGENDA_X, sessao=sessao, **kw)

    def test_fluxo_completo_upload_caption_post_url(self):
        s = FakeSessaoX()
        r = self.publica(s)
        self.assertEqual(r["url"], PUB_X)
        self.assertEqual(r["metodo"], "browser")
        self.assertEqual(r["plataforma"], "x")
        self.assertEqual(s.caption, LEGENDA_X)   # composer foi limpo p/ o texto do clipe
        self.assertGreaterEqual(len(s.uploads), 1)
        self.assertEqual(s.publicar_clicks, 1)
        self.assertTrue(s.fechada)
        self.assertTrue(str(Path(s.uploads[0])).startswith(str(self.root / "temp")))

    def test_conta_errada_bloqueia_antes_do_upload(self):
        s = FakeSessaoX(conta="outraconta")
        with self.assertRaises(BP.BrowserPostError) as cm:
            self.publica(s, conta_esperada="maildoublecov")
        self.assertEqual(cm.exception.codigo, "conta_errada")
        self.assertEqual(s.uploads, [])
        self.assertEqual(s.publicar_clicks, 0)

    def test_browser_divergente_na_sessao_bloqueia_antes_do_upload(self):
        s = FakeSessaoX(browser_id="personal")
        with self.assertRaises(BP.BrowserPostError) as cm:
            self.publica(s, conta_esperada="maildoublecov", browser_id="double-coverage")
        self.assertEqual(cm.exception.codigo, "browser_errado")
        self.assertEqual(s.uploads, [])

    def test_anti_duplicata_aborta_antes_do_upload(self):
        s = FakeSessaoX(duplicado=True)
        with self.assertRaises(BP.BrowserPostError) as cm:
            self.publica(s)
        self.assertEqual(cm.exception.codigo, "duplicado_encontrado")
        self.assertEqual(s.uploads, [])
        self.assertEqual(s.publicar_clicks, 0)

    def test_login_necessario_sem_upload_nem_post(self):
        s = FakeSessaoX(login=True)
        with self.assertRaises(BP.BrowserPostError) as cm:
            self.publica(s)
        self.assertEqual(cm.exception.codigo, "login_necessario")
        self.assertIn("X", str(cm.exception))
        self.assertEqual(s.uploads, [])
        self.assertEqual(s.publicar_clicks, 0)

    def test_caption_divergente_nao_publica(self):
        s = FakeSessaoX(caption_errada=True)
        with self.assertRaises(BP.BrowserPostError) as cm:
            self.publica(s)
        self.assertEqual(cm.exception.codigo, "caption_divergente")
        self.assertEqual(s.publicar_clicks, 0)

    def test_upload_nao_confirmado(self):
        s = FakeSessaoX(nunca_enviado=True)
        with self.assertRaises(BP.BrowserPostError) as cm:
            self.publica(s)
        self.assertEqual(cm.exception.codigo, "upload_nao_confirmado")
        self.assertEqual(s.publicar_clicks, 0)

    def test_publicacao_sem_evidencia(self):
        s = FakeSessaoX(sem_evidencia=True)
        with self.assertRaises(BP.BrowserPostError) as cm:
            self.publica(s)
        self.assertEqual(cm.exception.codigo, "publicacao_sem_evidencia")

    def test_url_de_outro_handle_nao_conta_como_evidencia(self):
        # Regressão C016: o feed expôs /NickHarrisFWST/status/... novo e o driver
        # registrou sucesso sem post nosso. Com conta_esperada, só o handle certo vale.
        s = FakeSessaoX(url_publica="https://x.com/NickHarrisFWST/status/2137370992573829148")
        with self.assertRaises(BP.BrowserPostError) as cm:
            self.publica(s, conta_esperada="maildoublecov")
        self.assertEqual(cm.exception.codigo, "publicacao_sem_evidencia")

    def test_rascunho_previo_e_descartado_antes_do_fluxo(self):
        s = FakeSessaoX(rascunho_previo=True)
        r = self.publica(s)
        self.assertEqual(r["url"], PUB_X)
        self.assertGreaterEqual(s.descarta_clicks, 1)
        self.assertEqual(s.caption, LEGENDA_X)

    def test_plano_x_browser_so_com_x_browser_ligado(self):
        # Sem x_browser ligado (default False): X segue no Postiz (legado).
        self.assertEqual(BP.montar_plano_rota(["tiktok", "x"], x_browser=False),
                         {"tiktok": "browser", "x": "postiz"})
        # Com x_browser ligado: X vai ao browser junto do TikTok.
        self.assertEqual(BP.montar_plano_rota(["tiktok", "x"], x_browser=True),
                         {"tiktok": "browser", "x": "browser"})
        # --no-x-browser desliga de novo.
        self.assertEqual(BP.montar_plano_rota(["x"], x_browser=True, no_x_browser=True),
                         {"x": "postiz"})

    def test_x_browser_nunca_chama_postiz(self):
        postiz, browser = [], []
        r = BP.executar_rota(["x"],
                             postiz_fn=lambda pl: postiz.append(pl) or {"ok": True, "url": "x"},
                             browser_fn=lambda pl: browser.append(pl) or {"ok": True, "url": PUB_X},
                             x_browser=True)
        self.assertEqual(postiz, [])
        self.assertEqual(browser, ["x"])
        self.assertEqual(r["x"]["metodo"], "browser")

    def test_publicar_por_browser_x_usa_driver_novo(self):
        # publicar_por_browser("x") despacha p/ publicar_x (não mais o fallback nomeado).
        s = FakeSessaoX()
        r = BP.publicar_por_browser("x", self.mp4, legenda=LEGENDA_X, sessao=s,
                                     dormir=lambda v: None, poll_s=0.01,
                                     busca_url="https://x.com/search?q=" + _up.quote(LEGENDA_X[:60], safe="") + "&src=typed_query&f=live",
                                     temp_root=self.root / "temp")
        self.assertEqual(r["url"], PUB_X)


class AjudaCli(unittest.TestCase):
    """--help coerente com a rota real (sem importar a CLI inteira nem rede)."""

    def _subparsers(self):
        import argparse
        p = argparse.ArgumentParser(prog="clippia")
        sub = p.add_subparsers()
        PS.add_parser(sub)
        return sub.choices

    def test_help_post_send_e_post_upload_mencionam_rota_browser(self):
        choices = self._subparsers()
        for nome in ("post-send", "post-upload"):
            texto = choices[nome].format_help()
            self.assertIn("browser", texto, nome)
            self.assertIn("--no-tiktok-browser", texto, nome)
            self.assertIn("--no-x-browser", texto, nome)
            self.assertIn("--no-browser-fallback", texto, nome)
            self.assertIn("--parallel-timeout", texto, nome)
        self.assertIn("Edge pessoal/browse", choices["post-send"].format_help())
        self.assertIn("fallback browser 1x", choices["post-send"].format_help())
        self.assertIn("default: +12m", choices["post-send"].format_help())

    def test_help_contentrewards_destino_e_dry_run(self):
        texto = self._subparsers()["contentrewards-links"].format_help()
        self.assertIn("--submit", texto)
        self.assertIn("--dry-run", texto)
        self.assertIn("Whop/Reach", texto)
        self.assertIn("Content Rewards", texto)
        self.assertIn("--tiktok-url", texto)


class EstadoPlataformaBrowser(unittest.TestCase):
    def test_entry_browser_publicado_sem_item_postiz(self):
        st = CRN.estado_plataforma(
            {"plataforma": "tiktok", "via": "browser", "url_post": PUB}, None)
        self.assertEqual(st["status"], "publicado")
        self.assertEqual(st["url"], PUB)
        self.assertIn("Edge pessoal", st["fonte"])
        self.assertEqual(st["metodo"], "browser")
        self.assertEqual(st["origem"], "Edge pessoal via extensão browse")

    def test_entry_browser_fallback_publicado(self):
        st = CRN.estado_plataforma(
            {"plataforma": "youtube", "via": "browser_fallback", "metodo": "browser_fallback",
             "url_post": "https://youtu.be/x", "erro_postiz": "recusou"}, None)
        self.assertEqual(st["status"], "publicado")
        self.assertEqual(st["url"], "https://youtu.be/x")
        self.assertEqual(st["metodo"], "browser_fallback")

    def test_coletar_browser_sem_consultar_postiz(self):
        reg_posts = [
            {"plataforma": "tiktok", "via": "browser", "metodo": "browser", "url_post": PUB,
             "data": "2026-12-14T17:56:13.000Z", "resposta": {"releaseURL": PUB}},
            {"plataforma": "youtube", "via": "browser_fallback", "metodo": "browser_fallback",
             "url_post": "https://youtu.be/x", "data": "2026-12-14T17:56:13.000Z",
             "resposta": {"releaseURL": "https://youtu.be/x"}},
        ]
        with contextlib.redirect_stdout(io.StringIO()):
            coletado = CRN.coletar(reg_posts, consultar=lambda _r: [], wait_s=0, intervalo_s=15,
                                   dormir=lambda s: None)
        self.assertEqual(coletado["links"], {"tiktok": PUB, "youtube": "https://youtu.be/x"})
        self.assertEqual(coletado["pendentes"], {})
        plano = CRN.montar_plano(coletado, "cid-x")
        self.assertEqual({i["platform"] for i in plano}, {"tiktok", "youtube"})


if __name__ == "__main__":
    unittest.main()
