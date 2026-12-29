"""`clippia post-job` (fases de postagem): discover casa o que já existe
(nunca reenvia), upload bloqueia >5MiB, submit exige verify e respeita a
janela de 30min, resume idempotente, dry-run sem escrita. Sem ponte real."""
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

    def test_upload_bloqueia_acima_de_5mib(self):
        big = self.tmp / "big.mp4"
        big.write_bytes(b"\0" * (6 * 1024 * 1024))
        blocker = PJ.upload_blocker(big)
        self.assertTrue(blocker and "excede o limite" in blocker)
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
        rc = PJ.main([
            "--state-dir", str(self.tmp), "--clip", "C003",
            "--phase", "details", "--dry-run",
        ])
        self.assertEqual(rc, 0)
        self.assertFalse(PJ.job_path(self.tmp, "C003").exists())


if __name__ == "__main__":
    unittest.main()
