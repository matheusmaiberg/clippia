"""`clippia post-job` (fases de postagem): discover casa o que já existe
(nunca reenvia), upload não bloqueia >5MiB (ponte real sem esse teto nesta
máquina), submit exige verify e respeita a janela de 30min, resume
idempotente, dry-run sem escrita. Sem ponte real."""
import json
import sys
import tempfile
import unittest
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
        self.assertIsNone(PJ.submit_gate(self.job, "youtube"))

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


if __name__ == "__main__":
    unittest.main()
