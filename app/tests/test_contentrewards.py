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


if __name__ == "__main__":
    unittest.main()
