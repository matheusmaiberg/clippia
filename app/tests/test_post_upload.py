"""post-upload (Fase 1 cola): check + dry-run completo, nada enviado."""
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
from factories.edit import post_io  # noqa: E402
from core.policy import FilePolicy  # noqa: E402

CANAIS = [
    {"id": "ig1", "identifier": "instagram", "name": "IG DC", "profile": "dc_ig", "username": "dc_ig", "disabled": False, "customer": {"id": "cust-1", "name": "Double Coverage"}},
    {"id": "yt1", "identifier": "youtube", "name": "YT DC", "profile": "dc_yt", "username": "dc_yt", "disabled": False, "customer": {"id": "cust-1", "name": "Double Coverage"}},
]
GRUPOS = [{"id": "cust-1", "name": "Double Coverage"}]


class TPostUpload(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / "double-coverage" / "camp"
        self.pasta = root / "cortes" / "020 Teste"
        self.vdir = self.pasta / "_fontes" / "a"
        self.vdir.mkdir(parents=True)
        (self.pasta / "x-a.mp4").write_bytes(b"0")
        (root / ".clippia").mkdir()
        (root / ".clippia" / "campanha.json").write_text(json.dumps({"hashtags_base": ["DoubleCoverage"]}), encoding="utf-8")
        self.c = Campaign(root)
        self.chamadas = []
        self._run, self._sleep = PS.RUN, PS.SLEEP
        self._cmd, PS._comando = PS._comando, lambda exe: [exe]
        self._api_ligada, PS.API_LIGADA = PS.API_LIGADA, False
        PS.RUN, PS.SLEEP = self.fake, lambda s: None

    def tearDown(self):
        PS.RUN, PS.SLEEP, PS._comando, PS.API_LIGADA = self._run, self._sleep, self._cmd, self._api_ligada
        self.tmp.cleanup()

    def fake(self, cmd, **kw):
        self.chamadas.append(cmd[1:])
        ok = lambda out, rc=0: SimpleNamespace(returncode=rc, stdout=out, stderr="")  # noqa: E731
        if cmd[1] == "upload":
            return ok('{"path": "https://m/x.mp4", "status": "ready"}')
        if cmd[1] == "integrations:groups":
            return ok(json.dumps(GRUPOS))
        if cmd[1] == "integrations:list":
            return ok(json.dumps(CANAIS))
        return ok('{"id": "post1"}')

    def args(self, **kw):
        base = dict(campaign="x", clip="C20", episode="", platforms="instagram,youtube", integration="",
                    when="+12m", public=False, private=False, again=False, ignore_preflight=False,
                    via="auto", versions="", draft=False)
        return Namespace(**{**base, **kw})

    def seed_post_yaml(self):
        spec = {
            "schema": "clip/1", "id": "C020", "campaign": "double-coverage", "episode": "ep",
            "title": "Why this matters", "hook_text": "Hook line", "cta": "Watch now",
            "segments": [[0.0, 10.0]], "recipe": "podcasts/cheio/limpa",
        }
        (self.vdir / "clip.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
        policy = FilePolicy().load(self.c)
        post, _criado, achados = post_io.ensure(self.c, self.pasta, spec, "a", self.vdir / "clip.json", policy, [], [])
        assert post is not None, achados
        post_io.write_md(self.pasta, post)
        return spec

    def test_sem_post_yaml_bloqueia_com_proximo_passo(self):
        (self.vdir / "clip.json").write_text(json.dumps({"schema": "clip/1", "id": "C020", "segments": [[0.0, 10.0]]}), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()) as o:
            with self.assertRaises(SystemExit) as e:
                PS.cmd_post_upload(self.args(), self.c)
        out = o.getvalue()
        self.assertIn("post_ausente", out)
        self.assertIn("post-build", out)
        self.assertIn("nada enviado", out.lower())
        self.assertNotIn("PENDENTE", out)
        self.assertFalse(any(x[0] in ("upload", "posts:create") for x in self.chamadas))

    def test_happy_dry_run_mostra_plano_e_para(self):
        self.seed_post_yaml()
        with contextlib.redirect_stdout(io.StringIO()) as o:
            result = PS.cmd_post_upload(self.args(), self.c)
        out = o.getvalue()
        self.assertEqual(result["status"], "PENDENTE")
        self.assertIn("PENDENTE confirmacao humana", out)
        self.assertIn("nada enviado", out.lower())
        self.assertIn("proximo passo: clippia post-send --campaign x --clip C020", out)
        self.assertIn("--confirm", out)
        self.assertIn("instagram", out.lower())
        self.assertIn("youtube", out.lower())
        self.assertIn("visibilidade", out.lower())
        self.assertIn("[check]", out)
        # sem envio real
        self.assertFalse(any(x[0] in ("upload", "posts:create") for x in self.chamadas))

    def test_preserva_overrides_no_proximo_passo(self):
        self.seed_post_yaml()
        with contextlib.redirect_stdout(io.StringIO()) as o:
            result = PS.cmd_post_upload(self.args(platforms="youtube", when="+2h", private=True), self.c)
        out = o.getvalue()
        self.assertIn("--platforms youtube", result["proximo_passo"])
        self.assertIn("--when +2h", result["proximo_passo"])
        self.assertIn("--private", result["proximo_passo"])
        self.assertIn("--confirm", result["proximo_passo"])
        self.assertFalse(any(x[0] in ("upload", "posts:create") for x in self.chamadas))
