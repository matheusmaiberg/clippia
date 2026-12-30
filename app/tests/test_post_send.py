"""post-send: sem rede e sem o binário `postiz` (RUN/SLEEP trocados)."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.paths import Campaign  # noqa: E402
from factories.campaign import postsend as PS  # noqa: E402

CANAIS = [{"id": "ig1", "identifier": "instagram", "disabled": False, "customer": {"id": "cust-1", "name": "Double Coverage"}},
          {"id": "yt1", "identifier": "youtube", "disabled": False, "customer": {"id": "cust-1", "name": "Double Coverage"}},
          {"id": "yt2", "identifier": "youtube", "disabled": True, "customer": {"id": "cust-1", "name": "Double Coverage"}},
          {"id": "ig9", "identifier": "instagram", "disabled": False, "customer": {"id": "cust-2", "name": "Outra"}}]
GRUPOS = [{"id": "cust-1", "name": "Double Coverage"},
          {"id": "cust-2", "name": "Emiru"}]
TAG = "#DoubleCoverage"
WS = {"email": "clippia-business@gmail.com", "api_key_env": "POSTIZ_API_KEY_BUSINESS_X",
      "tiktok_username": "contax"}


class WorkspacePostizCredsTests(unittest.TestCase):
    """Workspace Postiz por grupo: chave vem da env declarada no mapa (settings), nunca da
    credencial global; sem a env = erro nomeado; CLI global fica bloqueado com workspace ativo."""

    def setUp(self):
        self._api_ligada, self._via = PS.API_LIGADA, PS.VIA
        self._postiz = PS._postiz
        PS.API_LIGADA, PS.VIA = True, "auto"
        PS.definir_workspace_postiz(dict(WS))
        self.addCleanup(self._restore)

    def _restore(self):
        PS.definir_workspace_postiz(None)
        PS.API_LIGADA, PS.VIA, PS._postiz = self._api_ligada, self._via, self._postiz

    def test_workspace_atual_devolve_o_definido(self):
        self.assertEqual(PS.workspace_postiz_atual()["email"], "clippia-business@gmail.com")
        self.assertEqual(PS.workspace_postiz_atual()["tiktok_username"], "contax")

    def test_api_creds_usa_a_chave_do_workspace(self):
        with mock.patch.dict(os.environ, {"POSTIZ_API_KEY_BUSINESS_X": "segredo-ws",
                                           "POSTIZ_API_URL": "https://api.test"}):
            base, key = PS._api_creds()
        self.assertEqual(key, "segredo-ws")
        self.assertTrue(str(base).endswith("/public/v1"))

    def test_api_creds_sem_env_do_workspace_e_erro_nomeado(self):
        env = {k: v for k, v in os.environ.items() if k != "POSTIZ_API_KEY_BUSINESS_X"}
        with mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaises(SystemExit) as cm:
                PS._api_creds()
        msg = str(cm.exception)
        self.assertIn("clippia-business@gmail.com", msg)
        self.assertIn("sem chave", msg)
        self.assertNotIn("POSTIZ_API_KEY_BUSINESS_X", msg)  # nome da env não ecoa (anti-vazamento)

    def test_cli_global_bloqueado_com_workspace_ativo(self):
        chamadas = []
        PS._postiz = lambda *a, **kw: chamadas.append(a)
        with self.assertRaises(SystemExit) as cm:
            PS._postiz_json("integrations:groups")
        self.assertIn("workspace", str(cm.exception).lower())
        with self.assertRaises(SystemExit):
            PS._upload_cli(Path("x.mp4"))
        self.assertEqual(chamadas, [])

    def test_precedencia_legada_par_env_quando_arquivo_sem_apiurl(self):
        PS.definir_workspace_postiz(None)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".postiz").mkdir()
            (Path(tmp) / ".postiz" / "credentials.json").write_text(
                json.dumps({"accessToken": "tok-arquivo"}), encoding="utf-8")
            with mock.patch.object(Path, "home", return_value=Path(tmp)), \
                 mock.patch.dict(os.environ, {"POSTIZ_API_KEY": "tok-env",
                                               "POSTIZ_API_URL": "https://env.test"}):
                base, key = PS._api_creds()
        self.assertEqual((base, key), ("https://env.test/public/v1", "tok-env"))

    def _com_seam_tiktok(self, cap):
        original = PS.BROWSERPOST_TIKTOK

        def fake(mp4, texto, clip_label="", **kw):
            cap.update(kw)
            return {"url": "https://www.tiktok.com/@contax/video/1"}
        PS.BROWSERPOST_TIKTOK = fake
        self.addCleanup(lambda: setattr(PS, "BROWSERPOST_TIKTOK", original))

    def test_plumbing_tiktok_sem_username_nao_passa_kwargs(self):
        cap = {}
        self._com_seam_tiktok(cap)
        PS._publicar_via_browser("tiktok", Path("x.mp4"), "leg", "", Namespace(), clip_label="C1",
                                 workspace={"email": "clippia-business@gmail.com",
                                            "api_key_env": "POSTIZ_API_KEY_BUSINESS_X"})
        self.assertEqual(cap, {})  # sem trava = origem legada, nada de "perfil" inventado

    def test_plumbing_tiktok_com_username_passa_trava_e_origem(self):
        cap = {}
        self._com_seam_tiktok(cap)
        PS._publicar_via_browser("tiktok", Path("x.mp4"), "leg", "", Namespace(), clip_label="C1",
                                 workspace=dict(WS))
        self.assertEqual(cap.get("conta_esperada"), "contax")
        self.assertIn("clippia-business@gmail.com", str(cap.get("origem", "")))
        self.assertNotIn("browser_id", cap)  # sem browser declarado = legado

    def test_plumbing_tiktok_com_browser_do_workspace(self):
        cap = {}
        self._com_seam_tiktok(cap)
        ws = {**WS, "tiktok_browser": "double-coverage"}
        PS._publicar_via_browser("tiktok", Path("x.mp4"), "leg", "", Namespace(), clip_label="C1",
                                 workspace=ws)
        self.assertEqual(cap.get("browser_id"), "double-coverage")
        self.assertEqual(cap.get("conta_esperada"), "contax")
        self.assertIn("double-coverage", str(cap.get("origem", "")))

    def test_plumbing_tiktok_com_cfg_sem_workspace(self):
        # Grupo sem workspace Postiz: trava+browser vêm do plano (tiktok_browsers do settings).
        cap = {}
        self._com_seam_tiktok(cap)
        PS._publicar_via_browser("tiktok", Path("x.mp4"), "leg", "", Namespace(), clip_label="C1",
                                 workspace={},
                                 tiktok_browser_cfg={"browser": "double-coverage",
                                                     "tiktok_username": "therealcastclipps"})
        self.assertEqual(cap.get("browser_id"), "double-coverage")
        self.assertEqual(cap.get("conta_esperada"), "therealcastclipps")
        self.assertIn("double-coverage", str(cap.get("origem", "")))

    def test_plumbing_youtube_com_cfg_passa_browser_canal_e_titulo(self):
        cap = {}
        original = PS.BROWSERPOST_YOUTUBE

        def fake(mp4, texto, titulo="", clip_label="", **kw):
            cap.update(kw)
            cap["titulo"] = titulo
            cap["texto"] = texto
            return {"url": "https://youtube.com/shorts/abc123XYZ-_"}
        PS.BROWSERPOST_YOUTUBE = fake
        self.addCleanup(lambda: setattr(PS, "BROWSERPOST_YOUTUBE", original))
        r = PS._publicar_via_browser(
            "youtube", Path("x.mp4"), "legenda completa #Kazlic", "titulo curto",
            Namespace(), clip_label="C03", workspace={},
            youtube_browser_cfg={"browser": "clippia-kazlic-gmail-com",
                                 "youtube_channel": "@KazliccMindset"})
        self.assertEqual(r["url"], "https://youtube.com/shorts/abc123XYZ-_")
        self.assertEqual(cap.get("browser_id"), "clippia-kazlic-gmail-com")
        self.assertEqual(cap.get("conta_esperada"), "@KazliccMindset")
        self.assertEqual(cap.get("titulo"), "titulo curto")
        self.assertEqual(cap.get("texto"), "legenda completa #Kazlic")
        self.assertIn("clippia-kazlic-gmail-com", str(cap.get("origem", "")))

    def test_metodos_rota_youtube_browser_so_com_declaracao_e_sem_flag_off(self):
        original = PS.YOUTUBE_BROWSERS_ATIVOS
        PS.YOUTUBE_BROWSERS_ATIVOS = lambda c: True
        self.addCleanup(lambda: setattr(PS, "YOUTUBE_BROWSERS_ATIVOS", original))
        camp = object()
        self.assertEqual(PS._metodos_rota(["youtube"], Namespace(), camp),
                         {"youtube": "browser"})
        self.assertEqual(PS._metodos_rota(["youtube"], Namespace(no_youtube_browser=True), camp),
                         {"youtube": "postiz"})

    def test_resolver_tiktok_browser_da_campanha(self):
        import core.settings as ST
        salvos = (ST.postiz_workspace, ST.tiktok_browser_do_grupo)
        ST.postiz_workspace = lambda g: {}
        ST.tiktok_browser_do_grupo = lambda g: (
            {"browser": "double-coverage", "tiktok_username": "therealcastclipps"}
            if str(g).lower() == "double-coverage" else {})
        self.addCleanup(lambda: setattr(ST, "postiz_workspace", salvos[0]))
        self.addCleanup(lambda: setattr(ST, "tiktok_browser_do_grupo", salvos[1]))
        c = SimpleNamespace(influenciador="double-coverage", name="camp", root=None,
                            config=lambda nome: Path("Z:/naoexiste/campanha.json"))
        cfg = PS._tiktok_browser_da_campanha(c)
        self.assertEqual(cfg["browser"], "double-coverage")
        self.assertEqual(cfg["tiktok_username"], "therealcastclipps")
        self.assertEqual(cfg["fonte"], "tiktok_browsers")

    def test_trilha_postiz_paralela_enxerga_workspace_do_plano(self):
        cap = {}
        salvos = (PS._executar_postiz_corpo, PS._publicar_via_browser, PS._registra_publicacao_browser)
        PS._executar_postiz_corpo = lambda plano, a: cap.__setitem__("ws", PS.workspace_postiz_atual())
        PS._publicar_via_browser = lambda *a, **kw: {"url": "https://www.tiktok.com/@contax/video/1",
                                                     "origem": kw.get("origem", "")}
        PS._registra_publicacao_browser = lambda *a, **kw: None
        self.addCleanup(lambda: setattr(PS, "_executar_postiz_corpo", salvos[0]))
        self.addCleanup(lambda: setattr(PS, "_publicar_via_browser", salvos[1]))
        self.addCleanup(lambda: setattr(PS, "_registra_publicacao_browser", salvos[2]))
        plano = {
            "plats": ["tiktok", "youtube"],
            "metodo_por_plataforma": {"tiktok": "browser", "youtube": "postiz"},
            "canais": {"browser:tiktok": "tiktok", "yt1": "youtube"},
            "textos": {"tiktok": {"texto": "l", "titulo": "t"}, "youtube": {"texto": "l", "titulo": "t"}},
            "mp4_por_pl": {"tiktok": Path("t.mp4"), "youtube": Path("y.mp4")},
            "registro_path": Path("r.json"), "registro": {"posts": []},
            "postiz_workspace": dict(WS),
        }
        with contextlib.redirect_stdout(io.StringIO()):
            PS._executar_envio(plano, Namespace(clip="C001", parallel_timeout=0, no_parallel=False))
        self.assertEqual(cap.get("ws", {}).get("email"), "clippia-business@gmail.com")

    def test_integration_explicita_tambem_define_workspace(self):
        import core.settings as ST
        cap = {}
        salvos = (PS._lista_integracoes, ST.postiz_workspace)
        PS._lista_integracoes = lambda grupo=None: (
            cap.__setitem__("ws", PS.workspace_postiz_atual())
            or [{"id": "yt1", "identifier": "youtube", "disabled": False, "name": "n",
                 "profile": "", "username": "u"}])
        ST.postiz_workspace = lambda g: dict(WS) if str(g).lower() == "business" else {}
        self.addCleanup(lambda: setattr(PS, "_lista_integracoes", salvos[0]))
        self.addCleanup(lambda: setattr(ST, "postiz_workspace", salvos[1]))
        c = SimpleNamespace(influenciador="Business", name="camp", root=None,
                            config=lambda nome: Path("Z:/naoexiste/campanha.json"))
        a = Namespace(integration="yt1", platforms="", no_tiktok_browser=False)
        PS._canais_detalhados(a, c, emitir_avisos=False)
        self.assertEqual(cap.get("ws", {}).get("email"), "clippia-business@gmail.com")

    def test_cr_listar_com_workspace_usa_api_e_nao_cli(self):
        cap = {}
        salvos = (PS._api, PS._postiz)

        def fake_api(metodo, caminho, **kw):
            cap["caminho"] = caminho
            return 200, {"posts": [{"id": "p1", "integration": {"id": "yt1"},
                                     "state": "PUBLISHED", "releaseURL": "https://x"}]}, ""

        def fake_cli(*a, **kw):
            cap["cli"] = a
            raise AssertionError("CLI global não pode ser chamado com workspace ativo")
        PS._api, PS._postiz = fake_api, fake_cli
        self.addCleanup(lambda: setattr(PS, "_api", salvos[0]))
        self.addCleanup(lambda: setattr(PS, "_postiz", salvos[1]))
        itens = PS._cr_listar([{"data": "2026-12-26T03:03:23.000Z"}])
        self.assertEqual(itens[0]["id"], "p1")
        self.assertTrue(str(cap.get("caminho", "")).startswith("/posts?"))
        self.assertNotIn("cli", cap)

    def test_cr_missing_url_com_workspace_nao_chama_cli(self):
        chamadas = []
        original = PS._postiz
        PS._postiz = lambda *a, **kw: chamadas.append(a) or SimpleNamespace(returncode=0, stdout="{}")
        self.addCleanup(lambda: setattr(PS, "_postiz", original))
        self.assertIsNone(PS._cr_missing_url("p1"))
        self.assertEqual(chamadas, [])


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / "double-coverage" / "camp"
        self.pasta = root / "cortes" / "020 Teste"
        (self.pasta / "_fontes" / "a").mkdir(parents=True)
        (self.pasta / "x-a.mp4").write_bytes(b"0")
        (root / ".clippia").mkdir()
        (root / ".clippia" / "campanha.json").write_text(json.dumps({"hashtags_base": ["DoubleCoverage"]}), encoding="utf-8")
        self.escreve_pack(f"Legenda {TAG}", f"Descricao {TAG}")
        self.c = Campaign(root)
        self.chamadas, self.esperas, self.uploads = [], [], 0
        self.canais = CANAIS
        self.grupos = GRUPOS
        self._run, self._sleep = PS.RUN, PS.SLEEP
        PS.RUN, PS.SLEEP = self.fake, self.esperas.append
        self._cmd, PS._comando = PS._comando, lambda exe: [exe]        # sem o shim real do PATH
        self._api_ligada, PS.API_LIGADA = PS.API_LIGADA, False        # estes testes exercitam o caminho CLI

    def tearDown(self):
        PS.RUN, PS.SLEEP, PS._comando = self._run, self._sleep, self._cmd
        PS.API_LIGADA = self._api_ligada
        self.tmp.cleanup()

    def escreve_pack(self, cap, desc):
        (self.pasta / "_fontes" / "a" / "clip.post.json").write_text(json.dumps(
            {"caption_short": cap, "youtube_description": desc, "titles": ["T" * 120], "cta_question": "Opinião?"}), encoding="utf-8")

    def fake(self, cmd, **kw):
        self.chamadas.append(cmd[1:])
        ok = lambda out, rc=0: SimpleNamespace(returncode=rc, stdout=out, stderr="")  # noqa: E731
        if cmd[1] == "upload":
            self.uploads += 1
            return ok("", 1) if self.uploads == 1 else ok('📦 ok\n{"path": "https://m/x.mp4", "status": "ready"}')
        if cmd[1] == "integrations:groups":
            return ok("-- grupos --\n" + json.dumps(self.grupos))
        if cmd[1] == "integrations:list":
            if len(cmd) >= 4 and cmd[2] == "--group":
                gid = cmd[3]
                filtrados = [i for i in self.canais if (i.get("customer") or {}).get("id") == gid]
                return ok("-- canais --\n" + json.dumps(filtrados))
            return ok("-- canais --\n" + json.dumps(self.canais))
        return ok('{"id": "post1"}')

    def args(self, **kw):
        base = dict(campaign="x", clip="C20", episode="", platforms="instagram,youtube", integration="", when="+12m", public=False, private=False, confirm=False, again=False, ignore_preflight=False)
        return Namespace(**{**base, **kw})

    def roda(self, **kw):
        with contextlib.redirect_stdout(io.StringIO()) as o:
            PS.cmd_post_send(self.args(**kw), self.c)
        return o.getvalue()

    def test_dry_run_nao_chama_upload_nem_create(self):
        self.roda()
        self.assertEqual([c[0] for c in self.chamadas], ["integrations:groups", "integrations:list"])
        self.assertEqual(self.chamadas[1][1:], ["--group", "cust-1"])
        self.assertEqual(self.uploads, 0)

    def test_dry_run_termina_com_proximo_passo_confirm_e_retorna_dict(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            r = PS.cmd_post_send(self.args(), self.c)
        ultima = [l for l in out.getvalue().splitlines() if l.strip()][-1]
        self.assertTrue(ultima.startswith("proximo passo: "), ultima)
        self.assertIn("post-send", ultima)
        self.assertIn("--confirm", ultima)
        self.assertIn("--campaign x", ultima)
        self.assertIn("--clip C20", ultima)
        self.assertEqual(r["proximo_passo"], ultima[len("proximo passo: "):])

    def test_confirm_termina_apontando_coleta_submit_e_retorna_dict(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            r = PS.cmd_post_send(self.args(confirm=True), self.c)
        ultima = [l for l in out.getvalue().splitlines() if l.strip()][-1]
        self.assertTrue(ultima.startswith("proximo passo: "), ultima)
        self.assertIn("contentrewards-links", ultima)
        self.assertIn("--submit", ultima)
        self.assertIn("contentrewards-links", r["proximo_passo"])

    def test_episodio_obrigatorio_imprime_erro_nomeado_com_rode(self):
        orig = PS.resolver_plano

        def explode(a, campanha=None, **kw):
            raise SystemExit("2 lives nesta campanha; --episode é obrigatório. Opções: ep1, ep2")
        PS.resolver_plano = explode
        self.addCleanup(lambda: setattr(PS, "resolver_plano", orig))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit):
                PS.cmd_post_send(self.args(), self.c)
        txt = out.getvalue()
        self.assertIn("ERRO episodio_obrigatorio:", txt)
        self.assertIn("rode:", txt)
        self.assertIn("--episode", txt)

    def test_confirm_retry_upload_youtube_publico_e_registro(self):
        self.roda(confirm=True)
        self.assertEqual(self.uploads, 2)
        self.assertEqual(self.esperas, [5])
        yt = next(c for c in self.chamadas if c[0] == "posts:create" and "yt1" in c)
        self.assertEqual(yt[yt.index("-t") + 1], "schedule")
        st = json.loads(yt[yt.index("--settings") + 1])
        self.assertEqual((st["type"], len(st["title"])), ("public", 100))
        self.assertEqual(yt.count("-c"), 2)
        reg = json.loads((self.c.interno / "postiz" / "C20.json").read_text(encoding="utf-8"))
        self.assertEqual({p["integracao"] for p in reg["posts"]}, {"ig1", "yt1"})

    def test_private_muda_visibilidade(self):
        self.roda(confirm=True, private=True, platforms="youtube")
        yt = next(c for c in self.chamadas if c[0] == "posts:create")
        self.assertEqual(json.loads(yt[yt.index("--settings") + 1])["type"], "private")

    def test_duplicata_recusa_sem_again(self):
        self.roda(confirm=True)
        with self.assertRaises(SystemExit) as e:
            self.roda(confirm=True)
        self.assertIn("--again", str(e.exception))
        self.roda(confirm=True, again=True)

    def test_canal_ambiguo_ou_zero(self):
        self.canais = CANAIS + [{"id": "ig2", "identifier": "instagram", "disabled": False, "customer": {"id": "cust-1", "name": "Double Coverage"}}]
        with self.assertRaises(SystemExit) as e:
            self.roda()
        self.assertIn("--integration", str(e.exception))
        self.canais = []
        with self.assertRaises(SystemExit) as e:
            self.roda()
        self.assertIn("nenhuma integração", str(e.exception))

    def test_override_integration_nao_chama_groups(self):
        out = self.roda(integration="ig1,yt1")
        self.assertEqual([c[0] for c in self.chamadas], ["integrations:list"])
        self.assertEqual(self.chamadas[0], ["integrations:list"])

    def test_override_integration_id_invalido(self):
        with self.assertRaises(SystemExit) as e:
            self.roda(integration="ig1,nope")
        self.assertIn("--integration", str(e.exception))

    def test_nenhum_grupo_bate_com_influenciador(self):
        self.grupos = [{"id": "cust-9", "name": "Outra Marca"}]
        with self.assertRaises(SystemExit) as e:
            self.roda()
        self.assertIn("nenhum grupo", str(e.exception))

    def test_ambiguidade_de_grupo_lista_matches(self):
        self.grupos = [{"id": "cust-1", "name": "Double Coverage"},
                       {"id": "cust-3", "name": "double coverage"}]
        with self.assertRaises(SystemExit) as e:
            self.roda()
        msg = str(e.exception)
        self.assertIn("ambiguidade", msg)
        self.assertIn("cust-1", msg)
        self.assertIn("cust-3", msg)

    def test_grupo_vazio_erro_claro(self):
        self.grupos = [{"id": "cust-1", "name": "Double Coverage"}]
        self.canais = []
        with self.assertRaises(SystemExit) as e:
            self.roda()
        self.assertIn("nenhuma integração", str(e.exception))

    def test_influenciador_vazio_erro_claro(self):
        with self.assertRaises(SystemExit) as e:
            PS._customer_id(SimpleNamespace(influenciador=""))
        self.assertIn("influenciador", str(e.exception))

    def test_dry_run_chama_groups_uma_vez_e_list_com_group(self):
        self.roda()
        self.assertEqual(
            [c[0] for c in self.chamadas],
            ["integrations:groups", "integrations:list"],
        )
        self.assertEqual(self.chamadas.count(["integrations:groups"]), 1)
        self.assertEqual(self.chamadas[1], ["integrations:list", "--group", "cust-1"])

    def test_erro_de_preflight_bloqueia(self):
        (self.pasta / "_fontes" / "preflight.md").write_text("- **ERRO** `x` (0.0s): ruim\n", encoding="utf-8")
        with self.assertRaises(SystemExit) as e:
            self.roda(confirm=True)
        self.assertIn("pré-voo", str(e.exception))
        self.assertEqual(self.chamadas, [])

    def test_hashtag_obrigatoria_ausente(self):
        self.escreve_pack("Legenda sem tag", f"Desc {TAG}")
        with self.assertRaises(SystemExit) as e:
            self.roda()
        self.assertIn("DoubleCoverage", str(e.exception))

    def test_log_sem_env_vars(self):
        out = self.roda(confirm=True)
        self.assertNotIn("POSTIZ", out + json.dumps(self.chamadas))

    def test_tamanho_sem_classes(self):
        import ast
        src = Path(PS.__file__).read_text(encoding="utf-8")
        self.assertFalse([n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.ClassDef)])




class TPostizV2(unittest.TestCase):
    """post-send v2: tiktok/facebook, grupo via campanha.json (postiz.group), plataformas automáticas, postiz-accounts."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / "double-coverage" / "camp"
        self.pasta = root / "cortes" / "020 Teste"
        (self.pasta / "_fontes" / "a").mkdir(parents=True)
        (self.pasta / "x-a.mp4").write_bytes(b"0")
        (root / ".clippia").mkdir()
        (root / ".clippia" / "campanha.json").write_text(json.dumps({"hashtags_base": ["DoubleCoverage"]}), encoding="utf-8")
        (self.pasta / "_fontes" / "a" / "clip.post.json").write_text(json.dumps(
            {"caption_short": "Legenda #DoubleCoverage", "youtube_description": "Desc #DoubleCoverage", "titles": ["T" * 120], "cta_question": "Opinião?"}), encoding="utf-8")
        self.c = Campaign(root)
        self.chamadas = []
        self.canais = [
            {"id": "yt1", "identifier": "youtube", "disabled": False, "customer": {"id": "cust-1", "name": "Double Coverage"}},
            {"id": "tt1", "identifier": "tiktok", "disabled": False, "customer": {"id": "cust-1", "name": "Double Coverage"}},
            {"id": "ig1", "identifier": "instagram", "disabled": False, "customer": {"id": "cust-1", "name": "Double Coverage"}},
            {"id": "fb1", "identifier": "facebook", "disabled": False, "customer": {"id": "cust-1", "name": "Double Coverage"}},
        ]
        self.grupos = [{"id": "cust-1", "name": "Double Coverage"}, {"id": "cust-2", "name": "Games"}]
        self._run, self._sleep = PS.RUN, PS.SLEEP
        PS.RUN, PS.SLEEP = self.fake, lambda s: None
        self._cmd, PS._comando = PS._comando, lambda exe: [exe]
        self._api_ligada, PS.API_LIGADA = PS.API_LIGADA, False

    def tearDown(self):
        PS.RUN, PS.SLEEP, PS._comando = self._run, self._sleep, self._cmd
        PS.API_LIGADA = self._api_ligada
        self.tmp.cleanup()

    def fake(self, cmd, **kw):
        self.chamadas.append(cmd[1:])
        ok = lambda out, rc=0: SimpleNamespace(returncode=rc, stdout=out, stderr="")  # noqa: E731
        if cmd[1] == "upload":
            return ok('{"path": "https://m/x.mp4", "status": "ready"}')
        if cmd[1] == "integrations:groups":
            return ok(json.dumps(self.grupos))
        if cmd[1] == "integrations:list":
            if len(cmd) >= 4 and cmd[2] == "--group":
                gid = cmd[3]
                return ok(json.dumps([i for i in self.canais if (i.get("customer") or {}).get("id") == gid]))
            return ok(json.dumps(self.canais))
        return ok('{"id": "post1"}')

    def args(self, **kw):
        base = dict(campaign="x", clip="C20", episode="", platforms="", integration="", when="+12m", public=False, private=False, confirm=False, again=False, ignore_preflight=False)
        return Namespace(**{**base, **kw})

    def roda(self, **kw):
        with contextlib.redirect_stdout(io.StringIO()) as o:
            PS.cmd_post_send(self.args(**kw), self.c)
        return o.getvalue()

    def test_auto_plataformas_pega_todas_conectadas(self):
        out = self.roda()
        self.assertIn("DRY-RUN", out)
        for pl in ("youtube", "tiktok", "instagram", "facebook"):
            self.assertIn("] " + pl + " id=", out)

    def test_tiktok_settings_e_sem_comentario_fixado(self):
        # Rota TikTok->Postiz só com --no-tiktok-browser (padrão é o método 2 browser).
        self.roda(confirm=True, platforms="tiktok", no_tiktok_browser=True)
        tt = next(c for c in self.chamadas if c[0] == "posts:create")
        st = json.loads(tt[tt.index("--settings") + 1])
        self.assertEqual(st["privacy_level"], "PUBLIC_TO_EVERYONE")
        self.assertEqual(st["content_posting_method"], "DIRECT_POST")
        self.assertEqual(st["autoAddMusic"], "no")
        self.assertFalse(st["video_made_with_ai"])
        self.assertIn("brand_content_toggle", st)
        self.assertIn("brand_organic_toggle", st)
        self.assertEqual(tt.count("-c"), 1)

    def test_facebook_settings_video(self):
        self.roda(confirm=True, platforms="facebook")
        fb = next(c for c in self.chamadas if c[0] == "posts:create")
        st = json.loads(fb[fb.index("--settings") + 1])
        self.assertEqual(st["post_type"], "post")
        self.assertFalse(st["made_with_ai"])
        self.assertIn("title", st)

    def test_platform_settings_do_pacote_sao_repassados(self):
        caminho = self.pasta / "_fontes" / "a" / "clip.post.json"
        pacote = json.loads(caminho.read_text(encoding="utf-8"))
        pacote["platform_settings"] = {"youtube": {"made_with_ai": False, "thumbnail": {"id": "thumb1", "path": "https://m/thumb.png"}}}
        caminho.write_text(json.dumps(pacote), encoding="utf-8")
        self.roda(confirm=True, platforms="youtube")
        yt = next(c for c in self.chamadas if c[0] == "posts:create")
        st = json.loads(yt[yt.index("--settings") + 1])
        self.assertEqual(st["thumbnail"], {"id": "thumb1", "path": "https://m/thumb.png"})
        self.assertFalse(st["made_with_ai"])

    def test_group_override_pela_campanha_json(self):
        (self.c.interno / "campanha.json").write_text(json.dumps({"hashtags_base": ["DoubleCoverage"], "postiz": {"group": "Games"}}), encoding="utf-8")
        self.canais = [{"id": "ig9", "identifier": "instagram", "disabled": False, "customer": {"id": "cust-2", "name": "Games"}}]
        out = self.roda(platforms="")
        self.assertIn("] instagram id=ig9", out)
        self.assertNotIn("youtube id=", out)

    def test_postiz_accounts_por_campanha(self):
        with contextlib.redirect_stdout(io.StringIO()) as o:
            PS.cmd_postiz_accounts(Namespace(campaign="x"), self.c)
        out = o.getvalue()
        self.assertIn("grupo postiz: Double Coverage (cust-1)", out)
        self.assertIn("youtube", out)
        # grupos listados 1x só (cmd reusava _grupo_resolvido via _customer_id e
        # listava de novo p/ recuperar o nome: 2 chamadas integrations:groups)
        grupos_calls = [c for c in self.chamadas if c and c[0] == "integrations:groups"]
        self.assertEqual(len(grupos_calls), 1, self.chamadas)

    def test_postiz_accounts_geral(self):
        with contextlib.redirect_stdout(io.StringIO()) as o:
            PS.cmd_postiz_accounts(Namespace(campaign=""))
        out = o.getvalue()
        self.assertIn("Double Coverage", out)
        self.assertIn("Games", out)


class TVersoesPorPlataforma(unittest.TestCase):
    """Correção F5: --versions mapa plataforma->letra; textos derivados sem post.json; grupo via settings."""

    TIT_N = "Ryan opened six states and profited in three months"
    TIT_O = "Ryan moved fast and stayed too busy to fail"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name) / "double-coverage" / "camp"
        self.pasta = root / "cortes" / "020 Teste"
        for v, tit, prom in (("n", self.TIT_N, "2026-12-14T13:48:35"), ("o", self.TIT_O, "2026-12-14T13:49:22")):
            vd = self.pasta / "_fontes" / v
            vd.mkdir(parents=True)
            (vd / "clip.json").write_text(json.dumps(
                {"schema": "clip/1", "id": "C020", "title": tit, "segments": [[0, 5]],
                 "cta_question": "Would you do this?"}, ), encoding="utf-8")
            (vd / "saida.json").write_text(json.dumps(
                {"schema": "saida/1", "version": v, "recipe": f"elegant-{v}", "promoted_at": prom}), encoding="utf-8")
            (self.pasta / f"elegant-{v}.mp4").write_bytes(b"0")
        (root / ".clippia").mkdir(parents=True)
        self.cfg = {"hashtags_base": ["DoubleCoverage"],
                    "perfil": "Double Coverage — podcast de esportes",
                    "episodio_url": "https://example.test/episodio"}
        (root / ".clippia" / "campanha.json").write_text(json.dumps(self.cfg), encoding="utf-8")
        self.c = Campaign(root)
        self.chamadas = []
        self.canais = [
            {"id": "yt1", "identifier": "youtube", "disabled": False, "customer": {"id": "cust-1", "name": "Double Coverage"}},
            {"id": "tt1", "identifier": "tiktok", "disabled": False, "customer": {"id": "cust-1", "name": "Double Coverage"}},
            {"id": "fb1", "identifier": "facebook", "disabled": False, "customer": {"id": "cust-1", "name": "Double Coverage"}},
        ]
        self.grupos = [{"id": "cust-1", "name": "Double Coverage"}, {"id": "cust-biz", "name": "business"}]
        self._run, self._sleep = PS.RUN, PS.SLEEP
        PS.RUN, PS.SLEEP = self.fake, lambda s: None
        self._cmd, PS._comando = PS._comando, lambda exe: [exe]
        self._api_ligada, PS.API_LIGADA = PS.API_LIGADA, False

    def tearDown(self):
        PS.RUN, PS.SLEEP, PS._comando = self._run, self._sleep, self._cmd
        PS.API_LIGADA = self._api_ligada

    def fake(self, cmd, **kw):
        self.chamadas.append(cmd[1:])
        ok = lambda out, rc=0: SimpleNamespace(returncode=rc, stdout=out, stderr="")  # noqa: E731
        if cmd[1] == "upload":
            return ok('{"path": "https://m/x.mp4", "status": "ready"}')
        if cmd[1] == "integrations:groups":
            return ok(json.dumps(self.grupos))
        if cmd[1] == "integrations:list":
            if len(cmd) >= 4 and cmd[2] == "--group":
                return ok(json.dumps([i for i in self.canais if (i.get("customer") or {}).get("id") == cmd[3]]))
            return ok(json.dumps(self.canais))
        return ok('{"id": "post1"}')

    def args(self, **kw):
        base = dict(campaign="x", clip="C20", episode="", platforms="youtube,tiktok,facebook", integration="",
                    when="+12m", public=False, private=False, confirm=False, again=False, ignore_preflight=False,
                    versions="", draft=False)
        return Namespace(**{**base, **kw})

    def roda(self, **kw):
        with contextlib.redirect_stdout(io.StringIO()) as o:
            PS.cmd_post_send(self.args(**kw), self.c)
        return o.getvalue()

    def bloco(self, out, plat):
        i = out.index("] " + plat + " id=")
        j = out.find("\n[DRY-RUN]", i + 1)
        return out[i:j if j >= 0 else len(out)]

    def test_t1_versions_mapa_arquivo_distinto_por_plataforma(self):
        for v in ("n", "o"):
            (self.pasta / "_fontes" / v / "clip.post.json").write_text(json.dumps(
                {"caption_short": "Legenda #DoubleCoverage", "youtube_description": "Desc #DoubleCoverage",
                 "titles": ["Titulo qualquer"], "cta_question": "Opinião?"}), encoding="utf-8")
        out = self.roda(versions="youtube=n,tiktok=o,facebook=n")
        self.assertIn("elegant-n.mp4", self.bloco(out, "youtube"))
        self.assertIn("elegant-o.mp4", self.bloco(out, "tiktok"))
        self.assertIn("elegant-n.mp4", self.bloco(out, "facebook"))

    def test_t1b_plataforma_fora_do_mapa_cai_no_promovido_e_letra_invalida_erro(self):
        for v in ("n", "o"):
            (self.pasta / "_fontes" / v / "clip.post.json").write_text(json.dumps(
                {"caption_short": "Legenda #DoubleCoverage", "youtube_description": "Desc #DoubleCoverage",
                 "titles": ["Titulo qualquer"], "cta_question": "Opinião?"}), encoding="utf-8")
        out = self.roda(versions="youtube=n")   # tiktok/facebook fora do mapa -> promovido (o, maior promoted_at)
        self.assertIn("elegant-n.mp4", self.bloco(out, "youtube"))
        self.assertIn("elegant-o.mp4", self.bloco(out, "tiktok"))
        with self.assertRaises(SystemExit) as e:
            self.roda(versions="tiktok=z")
        self.assertIn("tiktok", str(e.exception))
        self.assertIn("z", str(e.exception))

    def test_t2_sem_post_json_textos_derivados_do_spec(self):
        out = self.roda(versions="youtube=n,tiktok=o")
        self.assertIn(self.TIT_N[:100], out)                                   # título do spec (<=100)
        self.assertLessEqual(len(self.TIT_N), 100)
        self.assertIn("#DoubleCoverage", out)                                  # hashtags_base da campanha
        self.assertIn("Credit: Double Coverage", out)                          # crédito genérico (perfil+hashtags_base)
        self.assertIn("Watch the full episode: https://example.test/episodio", out)
        self.assertIn("comentário fixado: Would you do this?", out)            # cta_question do spec

    def test_curto_derivado_com_credito_e_youtube_sem_duplicar(self):
        textos, _, erros = PS._textos(self.c, self.pasta, ["youtube", "tiktok", "facebook"],
                                       version_dir=self.pasta / "_fontes" / "n")
        self.assertEqual(erros, [])
        # Mesmo Credit:/linha própria do YouTube no texto curto; sem linha de hashtags isolada, vai ao fim (padrão _com_creditos).
        esperado_curto = f"{self.TIT_N} #DoubleCoverage\n\nCredit: Double Coverage"
        self.assertEqual(textos["tiktok"]["texto"], esperado_curto)
        self.assertEqual(textos["facebook"]["texto"], esperado_curto)
        self.assertEqual(textos["youtube"]["texto"].count("Credit: Double Coverage"), 1)

    def test_curto_derivado_sem_fonte_de_credito_inalterado(self):
        cfg = dict(self.cfg)
        cfg.pop("perfil")
        (self.c.config("campanha.json")).write_text(json.dumps(cfg), encoding="utf-8")
        textos, _, erros = PS._textos(self.c, self.pasta, ["youtube", "tiktok", "facebook"],
                                       version_dir=self.pasta / "_fontes" / "n")
        self.assertEqual(erros, [])
        self.assertEqual(textos["tiktok"]["texto"], f"{self.TIT_N} #DoubleCoverage")
        self.assertEqual(textos["facebook"]["texto"], f"{self.TIT_N} #DoubleCoverage")
        self.assertNotIn("Credit:", textos["youtube"]["texto"])

    def test_draft_posts_create_usa_tipo_draft_e_registro_marca_estado(self):
        self.roda(confirm=True, draft=True, versions="youtube=n,tiktok=o,facebook=n", no_tiktok_browser=True)
        creates = [c for c in self.chamadas if c[0] == "posts:create"]
        self.assertEqual(len(creates), 3)
        for c in creates:
            self.assertEqual(c[c.index("-t") + 1], "draft")
            self.assertIn("-s", c)  # CLI postiz exige -s mesmo p/ draft (data resolvida como hoje)
        reg = json.loads((self.c.interno / "postiz" / "C20.json").read_text(encoding="utf-8"))
        self.assertEqual(len(reg["posts"]), 3)
        for p in reg["posts"]:
            self.assertEqual(p.get("estado"), "draft")

    def test_draft_dry_run_mostra_tipo_e_nao_grava_registro(self):
        out = self.roda(draft=True, versions="youtube=n,tiktok=o,facebook=n")
        self.assertEqual(out.count("tipo=draft"), 3)
        self.assertIn("[DRY-RUN]", out)
        self.assertFalse((self.c.interno / "postiz" / "C20.json").exists())
        self.assertEqual(self.uploads if hasattr(self, "uploads") else 0, 0)
        self.assertNotIn("posts:create", [c[0] for c in self.chamadas])

    def test_draft_e_private_coexistem(self):
        self.roda(confirm=True, draft=True, private=True, platforms="youtube", versions="youtube=n")
        yt = next(c for c in self.chamadas if c[0] == "posts:create")
        self.assertEqual(yt[yt.index("-t") + 1], "draft")
        self.assertEqual(json.loads(yt[yt.index("--settings") + 1])["type"], "private")

    def test_textos_sem_version_dir_le_spec_da_promovida(self):
        # Derivação pós-render (sem --versions): lê a cópia da versão PROMOVIDA em
        # _fontes/<v>/, nunca o primeiro spec sob _fontes/ (n = título editado).
        textos, _, erros = PS._textos(self.c, self.pasta, ["youtube"])
        self.assertEqual(erros, [])
        self.assertIn(self.TIT_O[:100], textos["youtube"]["titulo"])
        self.assertNotIn(self.TIT_N[:100], textos["youtube"]["titulo"])

    def test_t3_grupo_via_settings_sem_postiz_group_na_campanha(self):
        raiz = Path(self.tmp.name) / "inside-deal"
        (raiz / ".clippia").mkdir(parents=True)
        (raiz / ".clippia" / "campanha.json").write_text(json.dumps({"hashtags_base": ["X"]}), encoding="utf-8")
        c = Campaign(raiz)
        self.grupos = [{"id": "cust-biz", "name": "business"}, {"id": "cust-x", "name": "double-coverage"}]
        # pasta-pai da raiz NÃO é o influenciador do grupo business: só o settings resolve
        self.assertEqual(PS._customer_id(c), "cust-biz")


class PostizResilienteTests(T):
    """Rodada guillaume: 502/503 HTML não vira só 'não devolveu JSON'; leitura com retry."""

    def test_json_sem_payload_mostra_trecho_sanitizado(self):
        html = "<html><head><title>502 Bad Gateway</title></head> token=SEGREDO123</html>"
        with self.assertRaises(SystemExit) as e:
            PS._json(html)
        msg = str(e.exception)
        self.assertIn("502 Bad Gateway", msg)
        self.assertNotIn("SEGREDO123", msg)

    def test_leitura_com_retry_apos_502(self):
        sequencia = [
            SimpleNamespace(returncode=1, stdout="<html>503 Service Unavailable</html>", stderr=""),
            SimpleNamespace(returncode=0, stdout="-- grupos --\n" + json.dumps(self.grupos), stderr=""),
        ]
        chamadas = []

        def fake(cmd, **kw):
            chamadas.append(cmd[1:])
            return sequencia.pop(0)

        PS.RUN = fake  # tearDown restaura o RUN original do setUp
        grupos = PS._grupos()
        self.assertEqual([g["name"] for g in grupos], ["Double Coverage", "Emiru"])
        self.assertEqual(len(chamadas), 2)
        self.assertEqual(self.esperas, [1])  # backoff curto entre tentativas

    def test_leitura_falha_permanente_nao_mascara_o_erro(self):
        def fake(cmd, **kw):
            return SimpleNamespace(returncode=1, stdout="", stderr="401 Unauthorized token=SEGREDO123")

        PS.RUN = fake
        with self.assertRaises(SystemExit) as e:
            PS._grupos()
        self.assertIn("401 Unauthorized", str(e.exception))
        self.assertNotIn("SEGREDO123", str(e.exception))


class TApiPostiz(unittest.TestCase):
    """API HTTP 1 post agrupado: HTTP fake injetável + RUN (CLI) só no fallback."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / "double-coverage" / "camp"
        self.pasta = root / "cortes" / "020 Teste"
        (self.pasta / "_fontes" / "a").mkdir(parents=True)
        (self.pasta / "x-a.mp4").write_bytes(b"0")
        (root / ".clippia").mkdir()
        (root / ".clippia" / "campanha.json").write_text(json.dumps({"hashtags_base": ["DoubleCoverage"]}), encoding="utf-8")
        (self.pasta / "_fontes" / "a" / "clip.post.json").write_text(json.dumps(
            {"caption_short": f"Legenda {TAG}", "youtube_description": f"Descricao {TAG}", "titles": ["Titulo"], "cta_question": "Opinião?"}), encoding="utf-8")
        self.c = Campaign(root)
        self.chamadas, self.http, self.payloads, self.esperas = [], [], [], []
        self.modo_posts = "ok"          # ok | recusa400 | erro502_confirmado | erro502_sem_confirmar
        self.grupos_falham_503 = 0
        self.canais = [
            {"id": "yt1", "identifier": "youtube", "disabled": False, "customer": {"id": "cust-1", "name": "Double Coverage"}},
            {"id": "tt1", "identifier": "tiktok", "disabled": False, "customer": {"id": "cust-1", "name": "Double Coverage"}},
            {"id": "ig1", "identifier": "instagram", "disabled": False, "customer": {"id": "cust-1", "name": "Double Coverage"}},
        ]
        self._run, self._sleep = PS.RUN, PS.SLEEP
        self._http, self._creds = PS.HTTP, PS._api_creds
        self._api_ligada = PS.API_LIGADA
        PS.RUN, PS.SLEEP, PS.HTTP = self.fake_cli, self.esperas.append, self.fake_http
        PS._api_creds = lambda: ("https://api.test/public/v1", "chave-teste-123")
        PS.API_LIGADA = True
        self._cmd, PS._comando = PS._comando, lambda exe: [exe]
        # Rota X via browser é opt-in por settings (x_browsers): sem seam, o
        # settings real (double-coverage) vazaria p/ esta suíte. Default = Postiz.
        self._x_ativos = getattr(PS, "X_BROWSERS_ATIVOS", None)
        if hasattr(PS, "X_BROWSERS_ATIVOS"):
            PS.X_BROWSERS_ATIVOS = lambda c: False

    def tearDown(self):
        PS.RUN, PS.SLEEP, PS.HTTP, PS._api_creds = self._run, self._sleep, self._http, self._creds
        PS.API_LIGADA, PS._comando = self._api_ligada, self._cmd
        if hasattr(PS, "X_BROWSERS_ATIVOS"):
            PS.X_BROWSERS_ATIVOS = self._x_ativos
        self.tmp.cleanup()

    def fake_cli(self, cmd, **kw):
        self.chamadas.append(cmd[1:])
        ok = lambda out, rc=0: SimpleNamespace(returncode=rc, stdout=out, stderr="")  # noqa: E731
        if cmd[1] == "upload":
            return ok('{"path": "https://m/x.mp4", "status": "ready"}')
        if cmd[1] == "integrations:groups":
            return ok(json.dumps(GRUPOS))
        if cmd[1] == "integrations:list":
            return ok(json.dumps([i for i in self.canais if len(cmd) < 4 or (i.get("customer") or {}).get("id") == cmd[3]]))
        return ok('{"id": "post-cli"}')

    def fake_http(self, metodo, url, headers, corpo):
        self.assertEqual(headers.get("Authorization"), "chave-teste-123")
        self.http.append((metodo, url))
        if metodo == "GET" and url.endswith("/groups"):
            if self.grupos_falham_503:
                self.grupos_falham_503 -= 1
                return 503, "<html>503 Service Unavailable token=chave-teste-123</html>"
            return 200, json.dumps(GRUPOS)
        if metodo == "GET" and "/integrations" in url:
            return 200, json.dumps(self.canais)
        if metodo == "GET" and "/posts?" in url:
            posts = []
            if self.payloads and self.modo_posts == "erro502_confirmado":
                for item in self.payloads[0]["posts"]:
                    posts.append({"id": "lista-" + item["integration"]["id"], "content": item["value"][0]["content"],
                                  "integration": {"id": item["integration"]["id"]}})
            return 200, json.dumps({"posts": posts})
        if metodo == "POST" and url.endswith("/upload"):
            self.assertIn(b'name="file"', corpo)
            return 200, json.dumps({"id": "mid1", "path": "https://m/x.mp4", "status": "ready"})
        if metodo == "POST" and url.endswith("/posts"):
            payload = json.loads(corpo.decode("utf-8"))
            self.payloads.append(payload)
            if self.modo_posts == "recusa400":
                return 400, "bad settings chave=chave-teste-123"
            if self.modo_posts.startswith("erro502"):
                return 502, "<html>502 Bad Gateway</html>"
            return 200, json.dumps([{"postId": "p-" + i["integration"]["id"], "integration": i["integration"]["id"]} for i in payload["posts"]])
        return 404, "sem rota"

    def args(self, **kw):
        base = dict(campaign="x", clip="C20", episode="", platforms="instagram,youtube", integration="", when="+12m",
                    public=False, private=False, confirm=False, again=False, ignore_preflight=False, via="auto", draft=False)
        return Namespace(**{**base, **kw})

    def roda(self, **kw):
        with contextlib.redirect_stdout(io.StringIO()) as o:
            PS.cmd_post_send(self.args(**kw), self.c)
        return o.getvalue()

    def test_confirm_cria_um_post_agrupado_via_api(self):
        out = self.roda(confirm=True)
        self.assertIn("criado via API (1 chamada", out)
        self.assertEqual(len(self.payloads), 1)
        p = self.payloads[0]
        self.assertEqual((p["type"], p["shortLink"], p["tags"]), ("schedule", False, []))
        self.assertTrue(p["date"].endswith("Z"))
        self.assertEqual({i["integration"]["id"] for i in p["posts"]}, {"ig1", "yt1"})
        yt = next(i for i in p["posts"] if i["integration"]["id"] == "yt1")
        self.assertEqual(yt["settings"]["__type"], "youtube")
        self.assertEqual(yt["settings"]["type"], "public")
        self.assertEqual(len(yt["value"]), 2)                       # descrição + comentário fixado
        self.assertEqual(yt["value"][0]["image"], [{"id": "mid1", "path": "https://m/x.mp4"}])
        self.assertEqual(len(next(i for i in p["posts"] if i["integration"]["id"] == "ig1")["value"]), 2)
        self.assertEqual(self.chamadas, [])                          # CLI nem foi chamado
        reg = json.loads((self.c.interno / "postiz" / "C20.json").read_text(encoding="utf-8"))
        self.assertEqual({x["integracao"] for x in reg["posts"]}, {"ig1", "yt1"})
        self.assertTrue(all(x.get("via") == "api" and x["resposta"].get("postId") for x in reg["posts"]))

    def test_dry_run_api_nao_chama_escrita(self):
        out = self.roda()
        self.assertIn("payload API: POST /public/v1/posts", out)
        self.assertTrue(all(m == "GET" for m, _ in self.http))
        self.assertEqual(self.payloads, [])
        self.assertEqual(self.chamadas, [])

    def test_502_ambiguo_confirma_via_lista_sem_repetir(self):
        self.modo_posts = "erro502_confirmado"
        out = self.roda(confirm=True)
        self.assertIn("a lista confirmou", out)
        self.assertEqual(len(self.payloads), 1)                      # POST tentado 1x só
        reg = json.loads((self.c.interno / "postiz" / "C20.json").read_text(encoding="utf-8"))
        self.assertEqual({x["resposta"]["postId"] for x in reg["posts"]}, {"lista-ig1", "lista-yt1"})

    def test_502_sem_confirmacao_erro_nomeado_e_sem_fallback(self):
        self.modo_posts = "erro502_sem_confirmar"
        with self.assertRaises(SystemExit) as e:
            self.roda(confirm=True)
        self.assertIn("NÃO repetida", str(e.exception))
        self.assertIn("502", str(e.exception))
        self.assertEqual(len(self.payloads), 1)
        self.assertNotIn("posts:create", [c[0] for c in self.chamadas])

    def test_recusa_400_cai_para_cli_nomeado_sem_vazar_chave(self):
        self.modo_posts = "recusa400"
        out = self.roda(confirm=True)
        self.assertIn("fallback CLI", out)
        self.assertNotIn("chave-teste-123", out)
        self.assertEqual(len([c for c in self.chamadas if c[0] == "posts:create"]), 2)
        reg = json.loads((self.c.interno / "postiz" / "C20.json").read_text(encoding="utf-8"))
        self.assertTrue(all(x.get("via") == "cli" for x in reg["posts"]))

    def test_leitura_503_retry_depois_ok(self):
        self.grupos_falham_503 = 1
        out = self.roda()
        self.assertIn("DRY-RUN", out)
        self.assertEqual(self.esperas, [1])
        self.assertEqual(len([1 for m, u in self.http if u.endswith("/groups")]), 2)

    def test_draft_vai_no_payload_e_tiktok_sem_comentario(self):
        self.roda(confirm=True, draft=True, platforms="tiktok", no_tiktok_browser=True)
        p = self.payloads[0]
        self.assertEqual(p["type"], "draft")
        tt = p["posts"][0]
        self.assertEqual(tt["settings"]["__type"], "tiktok")
        self.assertEqual(len(tt["value"]), 1)

    def test_via_cli_forca_caminho_antigo(self):
        self.roda(confirm=True, via="cli")
        self.assertEqual(self.payloads, [])
        self.assertEqual(len([c for c in self.chamadas if c[0] == "posts:create"]), 2)

    def test_sem_platforms_cfg_com_plataforma_sem_canal_pula_nomeando(self):
        # Bug C006 (guillaume): postiz.platforms da campanha pede instagram/x, mas o
        # grupo business não tem esses canais -> antes "instagram: 0 canais" barrando
        # o clipe inteiro. Sem --platforms explícito, pula a plataforma nomeando.
        (self.c.interno / "campanha.json").write_text(json.dumps(
            {"hashtags_base": ["DoubleCoverage"],
             "postiz": {"group": "Double Coverage", "platforms": ["youtube", "instagram", "x"]}}),
            encoding="utf-8")
        self.canais = [i for i in self.canais if i["identifier"] == "youtube"]
        out = self.roda(platforms="")
        self.assertIn("] youtube id=yt1", out)
        self.assertIn("AVISO: plataforma instagram de postiz.platforms sem canal", out)
        self.assertIn("AVISO: plataforma x de postiz.platforms sem canal", out)
        self.assertIn("DRY-RUN", out)
        # Explícito continua barrando: o usuário pediu aquela plataforma.
        with self.assertRaises(SystemExit) as e:
            self.roda(platforms="instagram")
        self.assertIn("instagram: 0 canais", str(e.exception))


@unittest.skipUnless(sys.platform == "win32", "shim .cmd só existe no Windows")
class ComandoWindows(unittest.TestCase):
    def test_shim_cmd_vira_node_direto(self):
        import shutil
        import tempfile
        from pathlib import Path
        if not shutil.which("node"):
            self.skipTest("sem node")
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "x" / "dist").mkdir(parents=True)
            (Path(d) / "x" / "dist" / "index.js").write_text("")
            cmd = Path(d) / "postiz.cmd"
            cmd.write_text('@node  "%~dp0' + chr(92) + 'x' + chr(92) + 'dist' + chr(92) + 'index.js" %*\n')
            r = PS._comando(str(cmd))
            self.assertEqual(len(r), 2)
            self.assertTrue(r[1].endswith("index.js"))


class TPostYaml(unittest.TestCase):
    """post-send lê _fontes/post.yaml (fonte canônica) antes de legados/seed."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / "double-coverage" / "camp"
        self.pasta = root / "cortes" / "020 Teste"
        (self.pasta / "_fontes" / "a").mkdir(parents=True)
        (self.pasta / "x-a.mp4").write_bytes(b"0")
        (root / ".clippia").mkdir()
        (root / ".clippia" / "campanha.json").write_text(json.dumps({"hashtags_base": ["DoubleCoverage"]}), encoding="utf-8")
        # spec mínimo (usado para stale-check e fallback legado)
        (self.pasta / "_fontes" / "a" / "clip.json").write_text(json.dumps({
            "schema": "clip/1", "id": "C020", "title": "Spec title sem hashtag",
            "segments": [[0, 5]], "cta_question": "Would you do this?",
            "description_yt": "Desc do spec #DoubleCoverage", "caption_short": "Cap #DoubleCoverage",
            "keywords": ["spec"], "hashtags": ["DoubleCoverage"],
        }), encoding="utf-8")
        (self.pasta / "_fontes" / "a" / "saida.json").write_text(json.dumps({"schema": "saida/1", "version": "a", "recipe": "x-a", "promoted_at": "2026-01-01T00:00:00"}), encoding="utf-8")
        self.c = Campaign(root)
        self._run, self._sleep = PS.RUN, PS.SLEEP
        self._api_ligada, PS.API_LIGADA = PS.API_LIGADA, False
        PS.RUN, PS.SLEEP = self.fake, lambda s: None
        self._cmd, PS._comando = PS._comando, lambda exe: [exe]
        self.canais = [{"id": "yt1", "identifier": "youtube", "disabled": False, "customer": {"id": "cust-1", "name": "Double Coverage"}}]
        self.grupos = [{"id": "cust-1", "name": "Double Coverage"}]
        self.chamadas = []

    def tearDown(self):
        PS.RUN, PS.SLEEP, PS._comando = self._run, self._sleep, self._cmd
        PS.API_LIGADA = self._api_ligada
        self.tmp.cleanup()

    def fake(self, cmd, **kw):
        self.chamadas.append(cmd[1:])
        ok = lambda out, rc=0: SimpleNamespace(returncode=rc, stdout=out, stderr="")  # noqa: E731
        if cmd[1] == "upload":
            return ok('{"path": "https://m/x.mp4", "status": "ready"}')
        if cmd[1] == "integrations:groups":
            return ok(json.dumps(self.grupos))
        if cmd[1] == "integrations:list":
            return ok(json.dumps(self.canais))
        return ok('{"id": "post1"}')

    def args(self, **kw):
        base = dict(campaign="x", clip="C20", episode="", platforms="youtube", integration="", when="+12m",
                    public=False, private=False, confirm=False, again=False, ignore_preflight=False, via="cli", draft=False)
        return Namespace(**{**base, **kw})

    def roda(self, **kw):
        with contextlib.redirect_stdout(io.StringIO()) as o:
            PS.cmd_post_send(self.args(**kw), self.c)
        return o.getvalue()

    def _escreve_post_yaml(self, titulo):
        from factories.edit import post as P, post_io
        spec = json.loads((self.pasta / "_fontes" / "a" / "clip.json").read_text(encoding="utf-8"))
        from core.policy import FilePolicy
        pol = FilePolicy().load(self.c)
        base = {"versao": "a", "clip_json": "clip.json", "clip_json_sha1": __import__('core.hashing', fromlist=['sha1_file']).sha1_file(self.pasta / "_fontes" / "a" / "clip.json")}
        d = P.seed(spec, pol, words=[], creditos=[], base=base, agora="2026-01-01T00:00:00", recipe={}, gerado_por="usuario")
        d["titulo"] = titulo
        d["origem"]["gerado_por"] = "usuario"
        d["origem"]["conteudo_sha1"] = P.conteudo_sha1(d)
        post_io.save_post(self.pasta, d)
        return d

    def test_textos_preferem_post_yaml_canonico(self):
        self._escreve_post_yaml("The belt never made Mike Tyson a champion #DoubleCoverage")
        textos, pergunta, erros = PS._textos(self.c, self.pasta, ["youtube"], version_dir=self.pasta / "_fontes" / "a")
        self.assertEqual(erros, [])
        self.assertIn("#DoubleCoverage", textos["youtube"]["titulo"])
        self.assertEqual(textos["youtube"]["titulo"], "The belt never made Mike Tyson a champion #DoubleCoverage")

    def test_dry_run_usa_post_yaml_nao_spec(self):
        # Título diferente do spec: post.yaml manda.
        self._escreve_post_yaml("Titulo vindo do post yaml #DoubleCoverage")
        out = self.roda()
        self.assertIn("Titulo vindo do post yaml #DoubleCoverage", out)
        self.assertNotIn("Spec title sem hashtag", out)

    def test_post_yaml_stale_texto_bloqueia(self):
        self._escreve_post_yaml("Titulo vindo do post yaml #DoubleCoverage")
        # muda o spec (texto) para ficar stale
        spec = json.loads((self.pasta / "_fontes" / "a" / "clip.json").read_text(encoding="utf-8"))
        spec["title"] = "Spec mudou depois"
        (self.pasta / "_fontes" / "a" / "clip.json").write_text(json.dumps(spec), encoding="utf-8")
        _, _, erros = PS._textos(self.c, self.pasta, ["youtube"], version_dir=self.pasta / "_fontes" / "a")
        self.assertTrue(any("post_stale" in e for e in erros), erros)
