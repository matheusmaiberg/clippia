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

CANAIS = [{"id": "ig1", "identifier": "instagram", "disabled": False, "customer": {"name": "Double Coverage"}},
          {"id": "yt1", "identifier": "youtube", "disabled": False, "customer": {"name": "Double Coverage"}},
          {"id": "yt2", "identifier": "youtube", "disabled": True, "customer": {"name": "Double Coverage"}},
          {"id": "ig9", "identifier": "instagram", "disabled": False, "customer": {"name": "Outra"}}]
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
            return ok("", 1) if self.uploads == 1 else ok('📤 ok\n{"path": "https://m/x.mp4", "status": "ready"}')
        if cmd[1] == "integrations:list":
            return ok("🔌 canais\n" + json.dumps(self.canais))
        return ok('{"id": "post1"}')

    def args(self, **kw):
        base = dict(campaign="x", clip="C20", episode="", platforms="instagram,youtube", integration="", when="+12m", public=False, private=False, confirm=False, again=False)
        return Namespace(**{**base, **kw})

    def roda(self, **kw):
        with contextlib.redirect_stdout(io.StringIO()) as o:
            PS.cmd_post_send(self.args(**kw), self.c)
        return o.getvalue()

    def test_dry_run_nao_chama_upload_nem_create(self):
        self.roda()
        self.assertEqual([c[0] for c in self.chamadas], ["integrations:list"])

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
        self.canais = CANAIS + [{"id": "ig2", "identifier": "instagram", "disabled": False, "customer": {"name": "Double Coverage"}}]
        with self.assertRaises(SystemExit) as e:
            self.roda()
        self.assertIn("--integration", str(e.exception))
        self.canais = []
        with self.assertRaises(SystemExit):
            self.roda()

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
