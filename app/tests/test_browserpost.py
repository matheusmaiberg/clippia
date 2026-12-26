"""browserpost (método 2): fake de sessão/página — nenhum navegador real, nada postado."""
import contextlib
import hashlib
import io
import json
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


class FakeSessao:
    """Página fake do TikTok Studio: despacha `avaliar` pelos marcadores do driver."""

    def __init__(self, *, login=False, duplicado=False, caption_errada=False, nunca_enviado=False,
                 config_pendente=False, sem_evidencia=False, conta=""):
        self.conta = conta
        self.login = login
        self.duplicado = duplicado
        self.caption_errada = caption_errada
        self.nunca_enviado = nunca_enviado
        self.config_pendente = config_pendente
        self.sem_evidencia = sem_evidencia
        self.url_atual = ""
        self.caption = ""
        self.enviado = False
        self.capa = False
        self.dialog = False
        self.publicada = False
        self.publicar_clicks = 0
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
        if self.dialog:
            return ('- button "Salvar" [ref=e50]\n'
                    '- button "Upload cover image" [ref=e40]\n'
                    '- button "Frame preview" [ref=e41]')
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
        self.caption = (str(value) + " ERRADO") if self.caption_errada else str(value)
        return {"filled": 1}

    def press(self, key="Escape"):
        self.presses.append(str(key))

    def click(self, ref=None, selector=None, **kw):
        alvo = str(ref or selector or "")
        self.clicks.append(alvo)
        if ref == "e30" or "Editar capa" in alvo or "Edit cover" in alvo:
            self.dialog = True
        elif ref == "e50" or "Salvar" in alvo:
            self.dialog = False
        elif ref == "e90" or "Publicar" in alvo:
            self.publicar_clicks += 1
            self.publicada = True
            self.url_atual = BP.TIKTOK_CONTENT_URL
        return {"clicked": True}

    def avaliar(self, expr, timeout=60.0):
        e = str(expr or "")
        if ":login" in e:
            return {"login": self.login, "href": self.url_atual}
        if ":dup" in e:
            return [{"href": PUB, "text": LEGENDA}] if self.duplicado else []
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
            return self.conta
        if ":config" in e:
            return {"agora": True, "todos": True, "som_original": True,
                    "verificacao_pendente": self.config_pendente,
                    "verificacoes_ok": not self.config_pendente}
        if ":url-publica" in e:
            return PUB if (self.publicada and not self.sem_evidencia) else ""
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

    def test_conta_errada_bloqueia_antes_do_upload(self):
        s = FakeSessao(conta="outraconta")
        with self.assertRaises(BP.BrowserPostError) as cm:
            self.publica(s, conta_esperada="minhaconta")
        self.assertEqual(cm.exception.codigo, "conta_errada")
        self.assertEqual(s.uploads, [])
        self.assertEqual(s.publicar_clicks, 0)

    def test_conta_certa_publica_e_registra_origem_do_perfil(self):
        s = FakeSessao(conta="minhaconta")
        r = self.publica(s, conta_esperada="@MinhaConta",
                         origem="perfil clippia-business@gmail.com via browse")
        self.assertEqual(r["url"], PUB)
        self.assertEqual(r["origem"], "perfil clippia-business@gmail.com via browse")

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

    def test_verificacao_pendente_nao_publica(self):
        s = FakeSessao(config_pendente=True)
        with self.assertRaises(BP.BrowserPostError) as cm:
            self.publica(s)
        self.assertEqual(cm.exception.codigo, "verificacao_pendente")
        self.assertEqual(s.publicar_clicks, 0)

    def test_publicacao_sem_evidencia(self):
        s = FakeSessao(sem_evidencia=True)
        with self.assertRaises(BP.BrowserPostError) as cm:
            self.publica(s)
        self.assertEqual(cm.exception.codigo, "publicacao_sem_evidencia")
        self.assertEqual(s.publicar_clicks, 1)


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
        self.chamadas = []
        self.canais = [dict(c) for c in CANAIS]
        self.falha_create = False
        self.falha_ids = set()       # ids de integração cujo posts:create falha (falha clara)
        self.cria_erro = ""          # texto devolvido no create falho (ex.: ambíguo)
        self.eventos_par = None      # {"ordem": list, "browser": Event, "postiz": Event} p/ provar paralelismo
        self._salvos = (PS.RUN, PS.SLEEP, PS._comando, PS.API_LIGADA, PS.BROWSERPOST_TIKTOK, PS.BROWSER_FALLBACK)
        PS.RUN, PS.SLEEP = self.fake, lambda s: None
        PS._comando = lambda exe: [exe]
        PS.API_LIGADA = False
        PS.BROWSERPOST_TIKTOK = None
        PS.BROWSER_FALLBACK = None

    def tearDown(self):
        PS.RUN, PS.SLEEP, PS._comando, PS.API_LIGADA, PS.BROWSERPOST_TIKTOK, PS.BROWSER_FALLBACK = self._salvos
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
                    no_tiktok_browser=False, no_browser_fallback=False,
                    no_parallel=False, parallel_timeout=0.0)
        return Namespace(**{**base, **kw})

    def roda(self, **kw):
        with contextlib.redirect_stdout(io.StringIO()) as o:
            PS.cmd_post_send(self.args(**kw), self.c)
        return o.getvalue()

    def test_dry_run_imprime_rota_sem_chamar_browser(self):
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
