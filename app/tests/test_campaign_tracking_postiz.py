"""tracking + postiz_id: coluna Postiz ID retrocompatível, status draft,
escrita automática do post-send (--confirm) no tracking.md da campanha."""
import argparse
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
from factories.campaign.models import PlatformPost  # noqa: E402
from factories.campaign.tracking import TrackingFile  # noqa: E402

OLD_TRACKING = """---
campanha: camp-x
influenciador: alguem
criado_em: '2026-12-05'
atualizado_em: '2026-12-05T23:57:13'
versao: 1
pasta_base: C:\\\\tmp\\\\camp-x
cortes_pasta: cortes
fontes_pasta: documentos/_fontes
rpm_defaults:
  tiktok: 2.0
  instagram: 2.0
  youtube: 2.0
  x: 2.0
  facebook: 2.0
earnings_min: 20.0
earnings_max: 500.0
timezone_default: America/Sao_Paulo
---

## C14 — C14

**Publicações:**

| Plataforma | Status | URL Post | Data/Hora Post (ISO 8601) | Views | Earnings (USD) | Seq | Cloud URL | Obs |
|---|---|---|---|---|---|---|---|---|
| tiktok | posted | https://tiktok.com/clip1 | 2026-12-12T20:00:00-03:00 | 8900 | 17.80 | 3 |  |  |
| youtube | planned |  |  | 0 | 0.00 | 0 |  | observacao |
"""


class FakeCampaign:
    def __init__(self, path):
        self.tracking_path = path


class TOldFile(unittest.TestCase):
    """T1: arquivo antigo (sem coluna Postiz ID) faz load/save/validate sem perder dados."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "tracking.md"
        self.path.write_text(OLD_TRACKING, encoding="utf-8")
        self.tf = TrackingFile(FakeCampaign(self.path))

    def test_load_antigo_postiz_id_default_vazio_e_validate_ok(self):
        data = self.tf.load()
        pubs = data.clips[0].publicacoes
        self.assertEqual([p.plataforma for p in pubs], ["tiktok", "youtube"])
        self.assertTrue(all(p.postiz_id == "" for p in pubs))
        self.assertEqual(pubs[0].views, 8900)
        self.assertEqual(pubs[1].obs, "observacao")
        self.assertEqual(self.tf.validate(), [])

    def test_save_renderiza_coluna_e_preserva_dados(self):
        self.tf.load()
        self.tf.data.clips[0].publicacoes[0].postiz_id = "abc123"
        self.tf.save()
        txt = self.path.read_text(encoding="utf-8")
        self.assertIn("Postiz ID", txt)
        tf2 = TrackingFile(FakeCampaign(self.path))
        pubs = tf2.load().clips[0].publicacoes
        self.assertEqual(pubs[0].postiz_id, "abc123")
        self.assertEqual(pubs[0].views, 8900)
        self.assertEqual(pubs[1].obs, "observacao")
        self.assertEqual(tf2.validate(), [])

    def test_draft_valido_sem_url_nem_datetime_obrigatorios(self):
        self.tf.load()
        self.tf.add_publicacao("C14", PlatformPost(
            plataforma="instagram", status="draft", postiz_id="cmxDraft1"))
        pub = [p for p in self.tf.data.clips[0].publicacoes if p.plataforma == "instagram"][0]
        self.assertEqual(pub.postiz_id, "cmxDraft1")
        self.assertEqual(pub.seq, 1)
        self.assertEqual(self.tf.validate(), [])

    def test_mesma_postiz_id_nao_duplica_mas_id_novo_gera_seq_seguinte(self):
        self.tf.load()
        p1 = PlatformPost(plataforma="tiktok", status="draft", postiz_id="idA",
                          datetime_post="2026-12-14T18:17:20.000Z")
        self.tf.add_publicacao("C14", p1)
        # re-run com a MESMA postiz_id: idempotente (sem linha nova, sem perder a existente)
        self.tf.add_publicacao("C14", PlatformPost(
            plataforma="tiktok", status="draft", postiz_id="idA",
            datetime_post="2026-12-14T18:17:20.000Z"))
        tt = [p for p in self.tf.data.clips[0].publicacoes if p.plataforma == "tiktok"]
        self.assertEqual(len(tt), 2)  # posted antigo (seq 3) + draft idA
        self.assertEqual([p.postiz_id for p in tt].count("idA"), 1)
        self.assertEqual(tt[-1].seq, 4)  # max(3)+1
        # --again no servidor = id novo: entrada nova seq+1, preserva a anterior
        self.tf.add_publicacao("C14", PlatformPost(
            plataforma="tiktok", status="scheduled", postiz_id="idB",
            datetime_post="2026-12-15T18:17:20.000Z"))
        tt = [p for p in self.tf.data.clips[0].publicacoes if p.plataforma == "tiktok"]
        self.assertEqual([p.postiz_id for p in tt], ["", "idA", "idB"])
        self.assertEqual(tt[-1].seq, 5)

    def test_update_aceita_postiz_id_url_e_status(self):
        """Ponto de integração CR futuro: releaseURL entra via url_post no update."""
        self.tf.load()
        self.tf.add_publicacao("C14", PlatformPost(
            plataforma="facebook", status="draft", postiz_id="idFB",
            datetime_post="2026-12-14T18:17:20.000Z"))
        self.tf.update_metricas("C14", "facebook", url_post="https://facebook.com/watch/9",
                                status="posted", postiz_id="idFB")
        pub = [p for p in self.tf.data.clips[0].publicacoes if p.plataforma == "facebook"][0]
        self.assertEqual((pub.status, pub.url_post, pub.postiz_id),
                         ("posted", "https://facebook.com/watch/9", "idFB"))
        self.assertEqual(self.tf.validate(), [])


class TCliParser(unittest.TestCase):
    def _parse(self, *argv):
        from factories.campaign.cli import register
        p = argparse.ArgumentParser()
        sub = p.add_subparsers(dest="cmd")
        register(sub)
        return p.parse_args(list(argv))

    def test_add_aceita_draft_e_postiz_id(self):
        a = self._parse("campaign-tracking", "add", "--campaign", "x", "--clip", "C002",
                        "--platform", "youtube", "--status", "draft", "--postiz-id", "cmxYt")
        self.assertEqual(a.postiz_id, "cmxYt")
        self.assertEqual(a.status, "draft")

    def test_update_aceita_postiz_id_url_status(self):
        a = self._parse("campaign-tracking", "update", "--campaign", "x", "--clip", "C002",
                        "--platform", "youtube", "--postiz-id", "cmxYt",
                        "--url", "https://youtu.be/x", "--status", "posted")
        self.assertEqual((a.postiz_id, a.url, a.status), ("cmxYt", "https://youtu.be/x", "posted"))


class TPostSendTracking(unittest.TestCase):
    """T2/T3: post-send --confirm grava tracking; dry-run não toca; draft não conta como postado."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name) / "double-coverage" / "camp"
        self.pasta = root / "cortes" / "020 Teste"
        (self.pasta / "_fontes" / "a").mkdir(parents=True)
        (self.pasta / "x-a.mp4").write_bytes(b"0")
        (root / ".clippia").mkdir()
        (root / ".clippia" / "campanha.json").write_text(
            json.dumps({"hashtags_base": ["DoubleCoverage"]}), encoding="utf-8")
        (self.pasta / "_fontes" / "a" / "clip.post.json").write_text(json.dumps(
            {"caption_short": "Legenda #DoubleCoverage", "youtube_description": "Desc #DoubleCoverage",
             "titles": ["T" * 120], "cta_question": "Opinião?"}), encoding="utf-8")
        self.c = Campaign(root)
        self.chamadas = []
        self.n_posts = 0
        self.canais = [
            {"id": "yt1", "identifier": "youtube", "disabled": False, "customer": {"id": "cust-1"}},
            {"id": "tt1", "identifier": "tiktok", "disabled": False, "customer": {"id": "cust-1"}},
        ]
        self._run, self._sleep = PS.RUN, PS.SLEEP
        PS.RUN, PS.SLEEP = self.fake, lambda s: None
        self._cmd, PS._comando = PS._comando, lambda exe: [exe]
        self._api_ligada = PS.API_LIGADA
        PS.API_LIGADA = False        # fixture exercita o caminho CLI; sem isto a API real do ambiente é chamada
        self.addCleanup(lambda: setattr(PS, "API_LIGADA", self._api_ligada))
        self.addCleanup(lambda: setattr(PS, "RUN", self._run))
        self.addCleanup(lambda: setattr(PS, "SLEEP", self._sleep))
        self.addCleanup(lambda: setattr(PS, "_comando", self._cmd))

    def fake(self, cmd, **kw):
        self.chamadas.append(cmd[1:])
        ok = lambda out, rc=0: SimpleNamespace(returncode=rc, stdout=out, stderr="")  # noqa: E731
        if cmd[1] == "upload":
            return ok('{"path": "https://m/x.mp4", "status": "ready"}')
        if cmd[1] == "integrations:groups":
            return ok(json.dumps([{"id": "cust-1", "name": "Double Coverage"}]))
        if cmd[1] == "integrations:list":
            if len(cmd) >= 4 and cmd[2] == "--group":
                return ok(json.dumps([i for i in self.canais if i["customer"]["id"] == cmd[3]]))
            return ok(json.dumps(self.canais))
        if cmd[1] == "posts:create":
            self.n_posts += 1
            iid = cmd[cmd.index("-i") + 1]
            # formato real do servidor: lista [{postId, integration}] (releaseURL null em draft)
            return ok(json.dumps([{"postId": f"post-{iid}-{self.n_posts}", "integration": iid}]))
        return ok("{}")

    def args(self, **kw):
        # Tracking do Postiz p/ as duas: TikTok só via Postiz com --no-tiktok-browser
        # (padrão é o método 2 browser; sem fake aqui, nada de navegador real no teste).
        base = dict(campaign="x", clip="C20", episode="", platforms="youtube,tiktok", integration="",
                    when="2026-12-20T12:00:00Z", public=False, private=False, confirm=True,
                    again=False, ignore_preflight=False, draft=True, no_tiktok_browser=True)
        return Namespace(**{**base, **kw})

    def roda(self, **kw):
        with contextlib.redirect_stdout(io.StringIO()) as o:
            PS.cmd_post_send(self.args(**kw), self.c)
        return o.getvalue()

    def tracking(self):
        tf = TrackingFile(self.c)
        tf.load()
        return tf

    def test_confirm_draft_cria_tracking_com_postiz_id(self):
        self.roda()
        reg = json.loads((self.c.interno / "postiz" / "C20.json").read_text(encoding="utf-8"))
        self.assertEqual(len(reg["posts"]), 2)
        tf = self.tracking()
        self.assertTrue(self.c.tracking_path.exists())
        self.assertEqual(len(tf.data.clips), 1)
        pubs = {p.plataforma: p for p in tf.data.clips[0].publicacoes}
        self.assertEqual(set(pubs), {"youtube", "tiktok"})
        for pl in pubs:
            self.assertEqual(pubs[pl].status, "draft")
            self.assertTrue(pubs[pl].postiz_id.startswith("post-"), pubs[pl])
            self.assertEqual(pubs[pl].url_post, "")
            self.assertEqual(pubs[pl].datetime_post, "2026-12-20T12:00:00.000Z")
            self.assertEqual(pubs[pl].seq, 1)
        # created_em defaults do cmd_init reusados (sem duplicar): front-matter preenchido
        self.assertEqual(tf.data.global_config.campanha, self.c.name)
        self.assertEqual(tf.validate(), [])

    def test_again_id_novo_seq_nova_sem_duplicar_postiz_id(self):
        self.roda()
        antes = {p.postiz_id for p in self.tracking().data.clips[0].publicacoes}
        self.roda(again=True)
        pubs = self.tracking().data.clips[0].publicacoes
        self.assertEqual(len(pubs), 4)  # 2 plataformas x 2 envios
        ids = [p.postiz_id for p in pubs]
        self.assertEqual(len(ids), len(set(ids)))  # nenhuma postiz_id duplicada
        self.assertTrue(antes < set(ids))  # ids antigos preservados, novos distintos
        yt = [p for p in pubs if p.plataforma == "youtube"]
        self.assertEqual([p.seq for p in yt], [1, 2])

    def test_confirm_sem_draft_status_scheduled(self):
        self.roda(draft=False, platforms="youtube")
        pub = self.tracking().data.clips[0].publicacoes[0]
        self.assertEqual(pub.status, "scheduled")
        self.assertTrue(pub.postiz_id)
        # scheduled recém-agendado ainda não tem URL pública: validate não pode exigir url
        self.assertEqual(self.tracking().validate(), [])

    def test_dry_run_nao_cria_nem_altera_tracking(self):
        self.roda(confirm=False)
        self.assertFalse(self.c.tracking_path.exists())
        # com tracking existente: dry-run não altera o conteúdo
        self.roda()
        conteudo = self.c.tracking_path.read_text(encoding="utf-8")
        self.roda(confirm=False, again=True)  # again só p/ passar a guarda do registro; sem --confirm nada grava
        self.assertEqual(self.c.tracking_path.read_text(encoding="utf-8"), conteudo)

    def test_draft_nao_conta_como_postado_summary_e_missing(self):
        """T3 via TrackingFile/clip_registry: draft fora de posted/scheduled."""
        self.roda()
        tf = self.tracking()
        # summary (cli.cmd_summary) conta só posted/scheduled: draft não entra
        with contextlib.redirect_stdout(io.StringIO()) as o:
            from factories.campaign.cli import cmd_summary, cmd_missing
            a = Namespace(campaign="x")
            # cmd_summary resolve campanha por Campaign.find: injeta via _get_campaign trocado
            import factories.campaign.cli as CLI
            orig = CLI._get_campaign
            CLI._get_campaign = lambda name: self.c
            try:
                cmd_summary(a)
                out_summary = o.getvalue()
                o.truncate(0); o.seek(0)
                cmd_missing(Namespace(campaign="x", platform="youtube"))
                out_missing = o.getvalue()
            finally:
                CLI._get_campaign = orig
        self.assertIn("Clipe(s) com postagem: 0", out_summary)
        self.assertIn("C20", out_missing)  # scan_cortes: C{numero:02d} da pasta 020
        self.assertEqual(tf.validate(), [])

    def test_missing_normaliza_numero_e_limpa_apos_posted(self):
        # tracking C020 vs scan_cortes C20: mesmo clipe (draft ainda falta; posted limpa)
        self.roda()
        tf = self.tracking()
        tf.data.clips[0].clip_id = "C020"
        tf.save()
        import factories.campaign.cli as CLI
        orig = CLI._get_campaign
        CLI._get_campaign = lambda name: self.c
        try:
            with contextlib.redirect_stdout(io.StringIO()) as o:
                CLI.cmd_missing(Namespace(campaign="x", platform="youtube"))
            self.assertIn("C20", o.getvalue())  # draft não conta
            tf.update_metricas("C020", "youtube", url_post="https://youtu.be/x", status="posted")
            with contextlib.redirect_stdout(io.StringIO()) as o:
                CLI.cmd_missing(Namespace(campaign="x", platform="youtube"))
            out = o.getvalue()
            self.assertIn("já postados: 1", out)
            self.assertNotIn("\n  C20\n", out)
        finally:
            CLI._get_campaign = orig

    def test_falha_no_tracking_vira_aviso_e_registro_permanece(self):
        self.c.tracking_path.parent.mkdir(parents=True, exist_ok=True)
        self.c.tracking_path.write_text("lixo sem front-matter\n", encoding="utf-8")
        out = self.roda()
        self.assertIn("AVISO", out)
        reg = json.loads((self.c.interno / "postiz" / "C20.json").read_text(encoding="utf-8"))
        self.assertEqual(len(reg["posts"]), 2)  # registro interno gravado antes, intacto


if __name__ == "__main__":
    unittest.main()
