"""`clippia post-job` (fases de postagem): discover casa o que já existe
(nunca reenvia), upload não bloqueia >5MiB (ponte real sem esse teto nesta
máquina), submit exige verify e respeita a janela de 30min, resume
idempotente, dry-run sem escrita. Sem ponte real."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.campaign import postjob as PJ  # noqa: E402


class TestPostJob(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.job = PJ.load_job(self.tmp, "C003")

    def test_discover_match_por_titulo_e_janela(self):
        videos = [
            {"id": "a", "title": "outro titulo", "uploaded_at": "2026-12-29T10:00:00+00:00"},
            {"id": "b", "title": "My Title #Kazlic", "uploaded_at": "2026-12-29T11:00:00+00:00"},
            {"id": "c", "title": "my title #kazlic ", "uploaded_at": "2026-12-29T12:00:00+00:00"},
        ]
        now = PJ._parse_iso("2026-12-29T12:30:00+00:00")
        m = PJ.discover_match(videos, "My Title #Kazlic", now_ts=now)
        self.assertIsNotNone(m)
        self.assertEqual(m["id"], "c")  # mais recente entre os matches

    def test_discover_sem_match_retorna_none(self):
        self.assertIsNone(PJ.discover_match([{"title": "nada"}], "titulo alvo"))

    def test_discover_casa_por_video_id_do_indice(self):
        # Dup duplo: ID já publicado (índice posts.yaml) casa mesmo com título
        # divergente da listagem viva (ex.: grade do IG mostra texto de tela).
        videos = [{"id": "outro", "title": "titulo qualquer"}]
        indice = [{"id": "DhjNP5ONWDZ", "platform": "instagram",
                   "title": "Kazlic humbled them in 10 seconds. #Kazlic",
                   "url": "https://www.instagram.com/kazliccmindset/reel/DhjNP5ONWDZ/"}]
        m = PJ.discover_match(videos, "titulo esperado", video_id="DhjNP5ONWDZ",
                              indice=indice)
        self.assertIsNotNone(m)
        self.assertEqual(m["id"], "DhjNP5ONWDZ")
        self.assertIsNone(PJ.discover_match(videos, "titulo esperado",
                                            video_id="IDQUEVAIAPUBLICAR",
                                            indice=indice))

    def test_indice_posts_agrega_job_e_post_state(self):
        # documentos/posts.yaml é GERADO de .clippia/post/<CLIP>/job.json +
        # post-state/<CLIP>.json: uma linha por plataforma com URL/ID.
        raizes = self.tmp
        job = PJ.load_job(raizes, "C001")
        PJ.mark_phase(job, "youtube", "submit")
        PJ.set_platform_field(job, "youtube", "video_id", "yN6vo448Flk")
        PJ.set_platform_field(job, "youtube", "url", "https://youtube.com/shorts/yN6vo448Flk")
        PJ.set_platform_field(job, "youtube", "status", "submitted")
        PJ.save_job(raizes, job)
        posts = PJ.coletar_posts_publicados(raizes, {})
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0]["platform"], "youtube")
        self.assertEqual(posts[0]["id"], "yN6vo448Flk")
        self.assertTrue(posts[0]["url"].endswith("/shorts/yN6vo448Flk"))

    def test_upload_nao_bloqueia_acima_de_5mib(self):
        # Regressão C03/IG: arquivo de 6,48MiB foi aceito pela ponte browse
        # nesta máquina — o gate de 5MiB era falso; acima de 50MB o driver
        # reencoda a cópia (browserpost), nunca bloqueia.
        big = self.tmp / "big.mp4"
        big.write_bytes(b"\0" * (6 * 1024 * 1024))
        self.assertIsNone(PJ.upload_blocker(big))
        small = self.tmp / "s.mp4"
        small.write_bytes(b"\0" * 1024)
        self.assertIsNone(PJ.upload_blocker(small))
        self.assertTrue(PJ.upload_blocker(self.tmp / "ausente.mp4"))

    def test_submit_gate_exige_verify(self):
        self.assertTrue(PJ.submit_gate(self.job, "youtube"))  # sem verify: bloqueado
        PJ.mark_phase(self.job, "youtube", "verify")
        self.assertTrue(PJ.submit_gate(self.job, "youtube"))  # sem url: bloqueado
        PJ.set_platform_field(self.job, "youtube", "url", "https://youtube.com/shorts/x")
        PJ.set_platform_field(self.job, "youtube", "published_at", "2026-12-29T10:00:00+00:00")
        self.assertIsNone(PJ.submit_gate(
            self.job, "youtube", now_ts=PJ._parse_iso("2026-12-29T10:05:00+00:00")))

    def test_submit_gate_janela_30min(self):
        PJ.mark_phase(self.job, "youtube", "verify")
        PJ.set_platform_field(self.job, "youtube", "url", "https://youtube.com/shorts/x")
        PJ.set_platform_field(self.job, "youtube", "published_at", "2026-12-29T10:00:00+00:00")
        dentro = PJ._parse_iso("2026-12-29T10:29:00+00:00")
        fora = PJ._parse_iso("2026-12-29T10:31:00+00:00")
        self.assertIsNone(PJ.submit_gate(self.job, "youtube", now_ts=dentro))
        self.assertTrue(PJ.submit_gate(self.job, "youtube", now_ts=fora))

    def test_resume_idempotente_e_next_phase(self):
        self.assertEqual(PJ.next_phase(self.job, "youtube"), "discover")
        for ph in PJ.PHASES:
            PJ.mark_phase(self.job, "youtube", ph)
        self.assertIsNone(PJ.next_phase(self.job, "youtube"))

    def test_estado_atomico_roundtrip(self):
        PJ.mark_phase(self.job, "youtube", "discover", note="match")
        p = PJ.save_job(self.tmp, self.job)
        self.assertTrue(p.exists())
        self.assertFalse(p.with_suffix(".json.tmp").exists())
        again = PJ.load_job(self.tmp, "C003")
        self.assertTrue(PJ.phase_done(again, "youtube", "discover"))
        json.loads(p.read_text(encoding="utf-8"))  # JSON válido

    def test_dry_run_nao_escreve_estado(self):
        # Sem --campaign o standalone (mesmas flags da CLI) falharia no parse;
        # com ele, um job inexistente + dry-run = nenhum arquivo criado.
        # (O cmd_post_job real exige a campanha: aqui isolamos só a escrita.)
        import argparse
        ap = argparse.ArgumentParser(prog="clippia post-job")
        PJ._add_args(ap)
        args = ap.parse_args([
            "--campaign", "kazlic", "--state-dir", str(self.tmp), "--clip", "C003",
            "--phase", "details", "--dry-run",
        ])
        # dry-run não chama o cmd (que lê campanha real): prova só a regra
        # de escrita via run_phase com job isolado.
        job = PJ.load_job(self.tmp, "C003")
        ctx = PJ.JobContext(job=job, platform="youtube", perfil={},
                            mp4=None, dry_run=True)
        r = PJ.run_phase(ctx, "details")
        self.assertEqual(r.state, "blocked")  # sem upload/match: bloqueado, sem prova
        self.assertFalse(PJ.job_path(self.tmp, "C003").exists())
        self.assertEqual(args.phase, "details")
        self.assertTrue(args.dry_run)
        self.assertFalse(PJ.job_path(self.tmp, "C003").exists())

    # --- submit atrasado (submit_delay_min): só estado em disco, nunca espera em guia/sessão
    def _ctx(self, job, *, perfil=None, at="", evidencia="", url="", submit_delay_min=None, force=False):
        kw = {}
        if submit_delay_min is not None:
            kw["submit_delay_min"] = submit_delay_min
        if force:
            kw["submit_force_expired"] = True
        return PJ.JobContext(job=job, platform="youtube", perfil=perfil or {},
                             mp4=None, at=at, evidencia=evidencia, url=url, **kw)

    def _job_pronto_p_verify(self, published_at="2026-12-29T10:00:00+00:00"):
        job = PJ.load_job(self.tmp, "C003")
        for ph in ("discover", "upload", "details", "checks", "publish"):
            PJ.mark_phase(job, "youtube", ph)
        PJ.set_platform_field(job, "youtube", "url", "https://youtube.com/shorts/abc123XYZ-_")
        PJ.set_platform_field(job, "youtube", "published_at", published_at)
        return job

    def test_submit_at_gravado_no_verify_a_partir_do_perfil(self):
        job = self._job_pronto_p_verify()
        ctx = self._ctx(job, perfil={"submit_delay_min": 20},
                        at="2026-12-29T10:00:00+00:00",
                        url="https://youtube.com/shorts/abc123XYZ-_")
        r = PJ.run_phase(ctx, "verify")
        self.assertEqual(r.state, "done")
        plat = job["platforms"]["youtube"]
        self.assertEqual(plat["submit_at"], "2026-12-29T10:20:00+00:00")
        self.assertEqual(plat.get("submit_delay_min"), 20)

    def _job_facebook_pronto_p_verify(self, url):
        job = PJ.load_job(self.tmp, "C003")
        for ph in ("discover", "upload", "details", "checks", "publish"):
            PJ.mark_phase(job, "facebook", ph)
        PJ.set_platform_field(job, "facebook", "url", url)
        PJ.set_platform_field(job, "facebook", "published_at",
                              "2026-12-29T10:00:00+00:00")
        return job

    def _ctx_facebook(self, job, url):
        return PJ.JobContext(job=job, platform="facebook", perfil={},
                             mp4=None, at="2026-12-29T10:01:00+00:00", url=url)

    def test_verify_facebook_reel_e_watch_validos(self):
        for url, vid in (("https://www.facebook.com/reel/123456789012345/",
                          "123456789012345"),
                         ("https://facebook.com/reel/1783176099447233",
                          "1783176099447233"),
                         ("https://www.facebook.com/watch?v=123456789012345",
                          "123456789012345")):
            job = self._job_facebook_pronto_p_verify(url)
            r = PJ.run_phase(self._ctx_facebook(job, url), "verify")
            self.assertEqual(r.state, "done", (url, r.note))
            self.assertTrue(PJ.phase_done(job, "facebook", "verify"))
            self.assertEqual(PJ._video_id_da_url(url, "facebook"), vid)

    def test_verify_facebook_lixo_rejeitado_nomeado(self):
        for url in ("https://www.facebook.com/home",
                    "https://www.facebook.com/profile.php?id=123",
                    "https://www.youtube.com/shorts/abc123XYZ9"):
            job = self._job_facebook_pronto_p_verify(url)
            r = PJ.run_phase(self._ctx_facebook(job, url), "verify")
            self.assertEqual(r.state, "blocked", (url, r.note))
            self.assertIn("url_publica_invalida:facebook", r.note)
            self.assertFalse(PJ.phase_done(job, "facebook", "verify"))

    def test_submit_at_gravado_no_publish_e_override_ctx_vence_perfil(self):
        job = PJ.load_job(self.tmp, "C003")
        for ph in ("discover", "upload", "details", "checks"):
            PJ.mark_phase(job, "youtube", ph)
        ctx = self._ctx(job, perfil={"submit_delay_min": 20}, submit_delay_min=5,
                        at="2026-12-29T10:00:00+00:00",
                        url="https://youtube.com/shorts/abc123XYZ-_")
        r = PJ.run_phase(ctx, "publish")
        self.assertEqual(r.state, "done")
        self.assertEqual(job["platforms"]["youtube"]["submit_at"],
                         "2026-12-29T10:05:00+00:00")

    def test_submit_delay_zero_imediato(self):
        # override explícito 0 = legado imediato: submit_at == published_at, gate libera já.
        job = PJ.load_job(self.tmp, "C003")
        for ph in ("discover", "upload", "details", "checks"):
            PJ.mark_phase(job, "youtube", ph)
        ctx = self._ctx(job, perfil={"submit_delay_min": 20}, submit_delay_min=0,
                        at="2026-12-29T10:00:00+00:00",
                        url="https://youtube.com/shorts/abc123XYZ-_")
        self.assertEqual(PJ.run_phase(ctx, "publish").state, "done")
        plat = job["platforms"]["youtube"]
        self.assertEqual(plat["submit_at"], plat["published_at"])
        PJ.mark_phase(job, "youtube", "verify")
        self.assertIsNone(PJ.submit_gate(
            job, "youtube", now_ts=PJ._parse_iso("2026-12-29T10:00:00+00:00")))

    def test_sem_delay_legado_submit_at_vazio_e_gate_passa(self):
        # Perfil sem submit_delay_min (legado) => submit_at vazio, comporta como hoje.
        job = self._job_pronto_p_verify()
        ctx = self._ctx(job, perfil={},
                        at="2026-12-29T10:00:00+00:00",
                        url="https://youtube.com/shorts/abc123XYZ-_")
        self.assertEqual(PJ.run_phase(ctx, "verify").state, "done")
        self.assertFalse(job["platforms"]["youtube"].get("submit_at"))
        self.assertIsNone(PJ.submit_gate(
            job, "youtube", now_ts=PJ._parse_iso("2026-12-29T10:05:00+00:00")))

    def test_gate_cedo_demais_bloqueia_nomeado(self):
        job = self._job_pronto_p_verify()
        PJ.mark_phase(job, "youtube", "verify")
        PJ.set_platform_field(job, "youtube", "submit_at", "2026-12-29T10:20:00+00:00")
        cedo = PJ.submit_gate(job, "youtube",
                              now_ts=PJ._parse_iso("2026-12-29T10:10:00+00:00"))
        self.assertIsNotNone(cedo)
        self.assertIn("submit_agendado_para 2026-12-29T10:20:00+00:00", cedo)
        self.assertIn("faltam 10min", cedo)
        self.assertIn("nada enviado", cedo)
        # na hora exata do submit_at: liberado (ainda dentro da janela de 30min)
        self.assertIsNone(PJ.submit_gate(
            job, "youtube", now_ts=PJ._parse_iso("2026-12-29T10:20:00+00:00")))

    def test_run_submit_cedo_bloqueado_e_due_ok_com_nota(self):
        job = self._job_pronto_p_verify()
        PJ.mark_phase(job, "youtube", "verify")
        PJ.set_platform_field(job, "youtube", "submit_at", "2026-12-29T10:20:00+00:00")
        ctx_cedo = self._ctx(job, at="2026-12-29T10:10:00+00:00", evidencia="Clipe enviado")
        r = PJ.run_phase(ctx_cedo, "submit")
        self.assertEqual(r.state, "blocked")
        self.assertIn("submit_agendado", r.note)
        self.assertFalse(PJ.phase_done(job, "youtube", "submit"))
        ctx_due = self._ctx(job, at="2026-12-29T10:21:00+00:00", evidencia="Clipe enviado")
        r2 = PJ.run_phase(ctx_due, "submit")
        self.assertEqual(r2.state, "done")
        self.assertIn("submit_at=2026-12-29T10:20:00+00:00", r2.note)
        self.assertTrue(PJ.phase_done(job, "youtube", "submit"))

    def test_flag_submit_delay_min_default_menos_1_e_zero(self):
        import argparse
        ap = argparse.ArgumentParser(prog="clippia post-job")
        PJ._add_args(ap)
        padrao = ap.parse_args(["--campaign", "kazlic", "--clip", "C003"])
        self.assertEqual(padrao.submit_delay_min, -1)  # -1 = usa o perfil
        zero = ap.parse_args(["--campaign", "kazlic", "--clip", "C003",
                              "--submit-delay-min", "0"])
        self.assertEqual(zero.submit_delay_min, 0)

    def test_gate_submit_at_invalido_bloqueia_nomeado(self):
        # M4: submit_at ilegível = bloqueio nomeado, nunca libera calado.
        job = self._job_pronto_p_verify()
        PJ.mark_phase(job, "youtube", "verify")
        PJ.set_platform_field(job, "youtube", "submit_at", "nao-e-iso")
        gate = PJ.submit_gate(job, "youtube",
                              now_ts=PJ._parse_iso("2026-12-29T10:25:00+00:00"))
        self.assertIsNotNone(gate)
        self.assertIn("submit_at_invalido", gate)

    def test_gate_published_at_invalido_lixo_bloqueia_nomeado(self):
        # Fail-closed: relógio publicado ilegível bloqueia ANTES de expirado/submit_at.
        job = self._job_pronto_p_verify(published_at="lixo-nao-e-iso")
        PJ.mark_phase(job, "youtube", "verify")
        gate = PJ.submit_gate(job, "youtube",
                              now_ts=PJ._parse_iso("2026-12-29T10:25:00+00:00"))
        self.assertIsNotNone(gate)
        self.assertIn("published_at_invalido", gate)
        self.assertNotIn("expirada", gate)

    def test_gate_published_at_vazio_sem_uploaded_bloqueia_nomeado(self):
        job = self._job_pronto_p_verify(published_at="")
        PJ.mark_phase(job, "youtube", "verify")
        PJ.set_platform_field(job, "youtube", "uploaded_at", "")
        gate = PJ.submit_gate(job, "youtube",
                              now_ts=PJ._parse_iso("2026-12-29T10:25:00+00:00"))
        self.assertIsNotNone(gate)
        self.assertIn("published_at_invalido", gate)

    def test_gate_uploaded_at_valido_supre_published_vazio(self):
        # raw = published_at or uploaded_at: fallback legado válido libera.
        job = self._job_pronto_p_verify(published_at="")
        PJ.mark_phase(job, "youtube", "verify")
        PJ.set_platform_field(job, "youtube", "uploaded_at", "2026-12-29T10:00:00+00:00")
        self.assertIsNone(PJ.submit_gate(
            job, "youtube", now_ts=PJ._parse_iso("2026-12-29T10:25:00+00:00")))

    def test_run_submit_published_invalido_nao_liberado_por_force(self):
        # --force-expired só levanta o gate "expirada": published_at_invalido bloqueia.
        job = self._job_pronto_p_verify(published_at="lixo-nao-e-iso")
        PJ.mark_phase(job, "youtube", "verify")
        ctx = self._ctx(job, at="2026-12-29T10:25:00+00:00",
                        evidencia="Clipe enviado", force=True)
        r = PJ.run_phase(ctx, "submit")
        self.assertEqual(r.state, "blocked")
        self.assertIn("published_at_invalido", r.note)
        self.assertFalse(PJ.phase_done(job, "youtube", "submit"))

    def test_run_submit_submit_at_invalido_nao_liberado_por_force(self):
        # Dentro da janela (gate = submit_at_invalido): force NÃO levanta.
        job = self._job_pronto_p_verify()
        PJ.mark_phase(job, "youtube", "verify")
        PJ.set_platform_field(job, "youtube", "submit_at", "nao-e-iso")
        ctx = self._ctx(job, at="2026-12-29T10:25:00+00:00",
                        evidencia="Clipe enviado", force=True)
        r = PJ.run_phase(ctx, "submit")
        self.assertEqual(r.state, "blocked")
        self.assertIn("submit_at_invalido", r.note)
        self.assertFalse(PJ.phase_done(job, "youtube", "submit"))

    def test_m1_job_legado_verificado_sem_backfill_so_transicao_fresca_grava(self):
        # M1: tocar job legado verificado NÃO inventa submit_at retroativo.
        job = PJ.load_job(self.tmp, "C003")
        for ph in ("discover", "upload", "details", "checks", "publish", "verify"):
            PJ.mark_phase(job, "youtube", ph)
        PJ.set_platform_field(job, "youtube", "url", "https://youtube.com/shorts/abc123XYZ-_")
        PJ.set_platform_field(job, "youtube", "published_at", "2026-12-29T10:00:00+00:00")
        ctx = self._ctx(job, perfil={"submit_delay_min": 20},
                        at="2026-12-29T10:05:00+00:00")
        PJ.run_phase(ctx, "details")  # já done (skipped): mero toque
        self.assertFalse(job["platforms"]["youtube"].get("submit_at"))
        PJ.run_phase(ctx, "upload")   # skipped também não backfilla
        self.assertFalse(job["platforms"]["youtube"].get("submit_at"))
        # transição fresca de verify grava (published_at pré-existente, verify novo)
        job2 = self._job_pronto_p_verify()
        job2["clip"] = "C004"
        ctx2 = self._ctx(job2, perfil={"submit_delay_min": 20},
                         at="2026-12-29T10:00:00+00:00",
                         url="https://youtube.com/shorts/abc123XYZ-_")
        self.assertEqual(PJ.run_phase(ctx2, "verify").state, "done")
        self.assertEqual(job2["platforms"]["youtube"]["submit_at"],
                         "2026-12-29T10:20:00+00:00")

    def test_flag_bounds_25_ok_e_26_menos2_systemexit_via_cmd(self):
        # M4: limites do --submit-delay-min pelo caminho de cmd usado nos testes.
        import argparse
        ap = argparse.ArgumentParser(prog="clippia post-job")
        PJ._add_args(ap)
        a25 = ap.parse_args(["--campaign", "kazlic", "--clip", "C003",
                             "--submit-delay-min", "25"])
        self.assertEqual(a25.submit_delay_min, 25)
        self.assertEqual(PJ._resolver_delay_cli(25), 25)
        self.assertEqual(PJ._resolver_delay_cli(0), 0)
        self.assertIsNone(PJ._resolver_delay_cli(-1))
        for ruim in (26, -2):
            with self.assertRaises(SystemExit) as cm:
                PJ.cmd_post_job(argparse.Namespace(
                    campaign="kazlic", clip="C001", submit_delay_min=ruim))
            self.assertIn("--submit-delay-min", str(cm.exception))

    def test_postflow_helpers_submit_at(self):
        from factories.campaign import postflow as PF
        self.assertEqual(PF.submit_at_de("2026-12-29T10:00:00+00:00", 20),
                         "2026-12-29T10:20:00+00:00")
        self.assertEqual(PF.submit_at_de("", 20), "")
        self.assertEqual(PF.submit_at_de("lixo", 20), "")
        self.assertEqual(PF.submit_at_de("2026-12-29T10:00:00+00:00", None), "")
        self.assertEqual(PF.faltam_s("2026-12-29T10:20:00+00:00",
                                     "2026-12-29T10:10:00+00:00"), 600)
        self.assertLess(PF.faltam_s("2026-12-29T10:20:00+00:00",
                                    "2026-12-29T10:25:00+00:00"), 0)  # negativo = vencido
        self.assertIsNone(PF.faltam_s("", "2026-12-29T10:25:00+00:00"))
        self.assertTrue(PF.vencido("2026-12-29T10:20:00+00:00",
                                   "2026-12-29T10:20:00+00:00"))
        self.assertFalse(PF.vencido("2026-12-29T10:20:00+00:00",
                                    "2026-12-29T10:19:00+00:00"))
        self.assertEqual(PF.JANELA_SUBMIT_MIN, 30)  # janela inalterada


# --- Task 2 (nextstep nas bordas): última linha `proximo passo:` + erros nomeados
class TestCmdUltimaLinha(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.state_dir = self.tmp / "state"
        self.state_dir.mkdir(parents=True)
        root = self.tmp / "entertainment" / "kazlic" / "kazlic"
        pasta = root / "cortes" / "003 Teste"
        pasta.mkdir(parents=True)
        (pasta / "C3.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42")
        (root / ".clippia").mkdir(parents=True)
        (root / ".clippia" / "campanha.json").write_text(json.dumps({"nome": "kazlic"}), encoding="utf-8")
        from core.paths import Campaign
        from factories.campaign import postflow as PF
        self.camp = Campaign(root)
        self._res_orig, self._browse_orig = PF.resolver_perfil, PF.BROWSE_STATUS_FN
        PF.resolver_perfil = lambda a, c: {"platforms": ["youtube", "instagram", "x"],
                                           "tiktok_exists": False, "handles": {}}
        PF.BROWSE_STATUS_FN = lambda: {}
        self.addCleanup(self._restaura_pf)

    def _restaura_pf(self):
        from factories.campaign import postflow as PF
        PF.resolver_perfil, PF.BROWSE_STATUS_FN = self._res_orig, self._browse_orig

    def _args(self, **kw):
        base = dict(campaign="kazlic", clip="C003", phase="status", platform="youtube",
                    state_dir=str(self.state_dir), dry_run=False, ignore_preflight=False,
                    mp4="", caption="", title="", url="", video_id="", evidence="",
                    videos_json="", submission_id="", submit_delay_min=-1, at="2026-12-29T10:05:00+00:00")
        return Namespace(**{**base, **kw})

    def _seed_discover(self):
        job = PJ.load_job(self.state_dir, "C003")
        PJ.mark_phase(job, "youtube", "discover")
        PJ.save_job(self.state_dir, job)

    def test_status_termina_com_proximo_passo_e_dados(self):
        self._seed_discover()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            dados = PJ.cmd_post_job(self._args(), campanha=self.camp)
        linhas = [l for l in out.getvalue().splitlines() if l.strip()]
        self.assertTrue(linhas[-1].startswith("proximo passo: "), linhas)
        self.assertIn("clippia post-job --campaign kazlic --clip C003 "
                      "--platform youtube --phase upload", linhas[-1])
        self.assertNotIn("  próximo:", out.getvalue())  # linha antiga saiu (dono único)
        self.assertIn("--phase upload", dados["proximo_passo"])

    def test_plataforma_invalida_imprime_erro_nomeado_com_rode(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit):
                PJ.cmd_post_job(self._args(platform="orkut"), campanha=self.camp)
        txt = out.getvalue()
        self.assertIn("ERRO plataforma_invalida:", txt)
        self.assertIn("rode:", txt)
        self.assertIn("--platform youtube", txt)
        self.assertIn("facebook", txt)  # facebook aceito na borda (msg o lista)

    def test_facebook_aceito_no_post_job_sem_systemexit_de_plataforma(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            dados = PJ.cmd_post_job(self._args(platform="facebook"),
                                    campanha=self.camp)
        self.assertEqual(dados["platform"], "facebook")
        linhas = [l for l in out.getvalue().splitlines() if l.strip()]
        self.assertTrue(linhas[-1].startswith("proximo passo: "), linhas)
        self.assertNotIn("ERRO plataforma_invalida", out.getvalue())


if __name__ == "__main__":
    unittest.main()
