"""post-send: sem rede e sem o binário `postiz` (RUN/SLEEP trocados)."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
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

    def tearDown(self):
        PS.RUN, PS.SLEEP, PS._comando = self._run, self._sleep, self._cmd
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


if __name__ == "__main__":
    unittest.main()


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

    def tearDown(self):
        PS.RUN, PS.SLEEP, PS._comando = self._run, self._sleep, self._cmd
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
        self.roda(confirm=True, platforms="tiktok")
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

    def test_postiz_accounts_geral(self):
        with contextlib.redirect_stdout(io.StringIO()) as o:
            PS.cmd_postiz_accounts(Namespace(campaign=""))
        out = o.getvalue()
        self.assertIn("Double Coverage", out)
        self.assertIn("Games", out)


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
