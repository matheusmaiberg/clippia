"""`nextstep.proximo_passo`: dono único do próximo comando exato da família
post — decide dos estados vivos (job.json + índice via
`coletar_posts_publicados`) + relógio do postflow, sem escrever nada.

Fake-first: jobs falsos em temp via donos únicos (PJ helpers), relógio
injetado por `agora_iso`. Zero rede/conta/CR.
"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.campaign import nextstep as NS  # noqa: E402
from factories.campaign import postjob as PJ  # noqa: E402

CAMP = "teste-nextstep"
URL_YT = "https://youtube.com/shorts/abc123XYZ-_"
URL_IG = "https://www.instagram.com/alguem/reel/xyz123/"


def _job(state_dir, clip, platform="youtube", done=("discover",), *,
         published_at="", submit_at="", url="", legado=False):
    """Job fake salvo via donos únicos. done = fases já com prova.
    legado=True remove submit_at/tentativas/submit_intent do payload
    (job antigo: helper nunca pode dar KeyError nisso)."""
    job = PJ.load_job(state_dir, clip)
    for ph in done:
        PJ.mark_phase(job, platform, ph)
    if url:
        PJ.set_platform_field(job, platform, "url", url)
    if published_at:
        PJ.set_platform_field(job, platform, "published_at", published_at)
    if submit_at:
        PJ.set_platform_field(job, platform, "submit_at", submit_at)
    if legado:
        plat = job["platforms"][platform]
        for k in ("submit_at", "tentativas", "submit_intent"):
            plat.pop(k, None)
    PJ.save_job(state_dir, job)
    return job


def _verificado(state_dir, clip, platform="youtube", **kw):
    """Todas as fases até verify done; submit pendente."""
    kw.setdefault("done", ("discover", "upload", "details", "checks", "publish", "verify"))
    return _job(state_dir, clip, platform, **kw)


class TestProximoPasso(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.state_dir = self.tmp / ".clippia" / "post"
        self.state_dir.mkdir(parents=True)

    def _bytes(self):
        return {str(p.relative_to(self.tmp)): p.read_bytes()
                for p in sorted(self.state_dir.rglob("*")) if p.is_file()}

    # ---------------------------------------------------------- sem_post
    def test_sem_job_sem_post(self):
        r = NS.proximo_passo(CAMP, self.state_dir, agora_iso="2026-12-29T10:05:00+00:00")
        self.assertEqual(r["estado"], "sem_post")
        self.assertEqual(r["comando"], f"clippia post-job --campaign {CAMP} --clip <C##>")

    def test_sem_job_com_clip_dado_normaliza(self):
        r = NS.proximo_passo(CAMP, self.state_dir, clip="c2",
                             agora_iso="2026-12-29T10:05:00+00:00")
        self.assertEqual(r["estado"], "sem_post")
        self.assertEqual(r["comando"], f"clippia post-job --campaign {CAMP} --clip C002")

    # ---------------------------------------------------------- fase_pendente
    def test_fase_pendente_upload(self):
        _job(self.state_dir, "C001", done=("discover",))
        r = NS.proximo_passo(CAMP, self.state_dir, clip="C001", platform="youtube",
                             agora_iso="2026-12-29T10:05:00+00:00")
        self.assertEqual(r["estado"], "fase_pendente")
        self.assertEqual(r["comando"],
                         f"clippia post-job --campaign {CAMP} --clip C001 "
                         "--platform youtube --phase upload")

    def test_fase_pendente_primeira_plataforma_da_fila(self):
        # youtube tudo done (submitted) -> próxima da fila paga é instagram.
        _verificado(self.state_dir, "C001", published_at="2026-12-29T10:00:00+00:00",
                    submit_at="2026-12-29T10:20:00+00:00", url=URL_YT)
        job = PJ.load_job(self.state_dir, "C001")
        PJ.mark_phase(job, "youtube", "submit")
        PJ.save_job(self.state_dir, job)
        _job(self.state_dir, "C001", platform="instagram", done=("discover",), url=URL_IG)
        r = NS.proximo_passo(CAMP, self.state_dir, clip="C001",
                             agora_iso="2026-12-29T10:05:00+00:00")
        self.assertEqual(r["estado"], "fase_pendente")
        self.assertIn("--platform instagram --phase upload", r["comando"])
        self.assertIn("--clip C001", r["comando"])

    # ---------------------------------------------------------- submit: scheduled/due/expired
    def test_scheduled_nomeia_o_instante(self):
        _verificado(self.state_dir, "C001", published_at="2026-12-29T10:00:00+00:00",
                    submit_at="2026-12-29T10:20:00+00:00", url=URL_YT)
        r = NS.proximo_passo(CAMP, self.state_dir, clip="C001", platform="youtube",
                             agora_iso="2026-12-29T10:05:00+00:00")
        self.assertEqual(r["estado"], "scheduled")
        self.assertIn("aguarde até 2026-12-29T10:20:00+00:00", r["texto"])
        self.assertEqual(r["comando"],
                         f"clippia submit-queue --campaign {CAMP} --clip C001 "
                         "--platform youtube --submit")

    def test_due_sem_texto_de_espera(self):
        _verificado(self.state_dir, "C001", published_at="2026-12-29T10:00:00+00:00",
                    submit_at="2026-12-29T10:20:00+00:00", url=URL_YT)
        r = NS.proximo_passo(CAMP, self.state_dir, clip="C001", platform="youtube",
                             agora_iso="2026-12-29T10:25:00+00:00")
        self.assertEqual(r["estado"], "due")
        self.assertNotIn("aguarde", r["texto"])
        self.assertNotIn("--force-expired", r["comando"])
        self.assertEqual(r["comando"],
                         f"clippia submit-queue --campaign {CAMP} --clip C001 "
                         "--platform youtube --submit")

    def test_expired_traz_force_expired_como_aceite_explicito(self):
        _verificado(self.state_dir, "C001", published_at="2026-12-29T09:00:00+00:00",
                    submit_at="2026-12-29T09:20:00+00:00", url=URL_YT)
        r = NS.proximo_passo(CAMP, self.state_dir, clip="C001", platform="youtube",
                             agora_iso="2026-12-29T10:25:00+00:00")
        self.assertEqual(r["estado"], "expired")
        self.assertIn("--force-expired", r["comando"])
        self.assertTrue(r["comando"].endswith("--submit --force-expired"))
        self.assertIn("aceite explícito", r["texto"])

    def test_legado_sem_submit_at_due_imediato(self):
        _verificado(self.state_dir, "C001", published_at="2026-12-29T10:00:00+00:00",
                    url=URL_YT, legado=True)
        # payload salvo realmente não tem as chaves novas
        payload = json.loads((self.state_dir / "C001" / "job.json").read_text(encoding="utf-8"))
        plat = payload["platforms"]["youtube"]
        self.assertNotIn("submit_at", plat)
        r = NS.proximo_passo(CAMP, self.state_dir, clip="C001", platform="youtube",
                             agora_iso="2026-12-29T10:10:00+00:00")
        self.assertEqual(r["estado"], "due")
        self.assertIn("submit-queue", r["comando"])

    # ---------------------------------------------------------- concluido / facebook / filtros
    def test_tudo_submitted_concluido_sem_comando(self):
        _job(self.state_dir, "C001",
             done=("discover", "upload", "details", "checks", "publish", "verify", "submit"),
             published_at="2026-12-29T10:00:00+00:00", url=URL_YT)
        job = PJ.load_job(self.state_dir, "C001")
        PJ.set_platform_field(job, "youtube", "status", "submitted")
        PJ.save_job(self.state_dir, job)
        r = NS.proximo_passo(CAMP, self.state_dir, clip="C001", platform="youtube",
                             agora_iso="2026-12-29T10:05:00+00:00")
        self.assertEqual(r["estado"], "concluido")
        self.assertEqual(r["comando"], "")

    def test_facebook_nunca_sugerido_como_etapa(self):
        _job(self.state_dir, "C001", platform="facebook", done=("discover",),
             url="https://www.facebook.com/reel/123")
        r = NS.proximo_passo(CAMP, self.state_dir, agora_iso="2026-12-29T10:05:00+00:00")
        self.assertNotEqual(r["estado"], "fase_pendente")
        self.assertNotIn("facebook", r["comando"])
        self.assertNotIn("--platform facebook", r["comando"])
        # nem com filtro explícito facebook o comando o sugere como etapa
        r2 = NS.proximo_passo(CAMP, self.state_dir, clip="C001", platform="facebook",
                              agora_iso="2026-12-29T10:05:00+00:00")
        self.assertNotIn("facebook", r2["comando"])
        self.assertNotIn("--platform facebook", r2["comando"])

    def test_filtros_clip_e_platform(self):
        _job(self.state_dir, "C001", done=("discover",), url=URL_YT)
        _job(self.state_dir, "C002", platform="instagram", done=("discover",), url=URL_IG)
        r = NS.proximo_passo(CAMP, self.state_dir, clip="C002",
                             agora_iso="2026-12-29T10:05:00+00:00")
        self.assertIn("--clip C002", r["comando"])
        self.assertIn("--platform instagram", r["comando"])
        r = NS.proximo_passo(CAMP, self.state_dir, platform="instagram",
                             agora_iso="2026-12-29T10:05:00+00:00")
        self.assertIn("--clip C002", r["comando"])
        r = NS.proximo_passo(CAMP, self.state_dir, clip="C001", platform="youtube",
                             agora_iso="2026-12-29T10:05:00+00:00")
        self.assertIn("--clip C001", r["comando"])
        self.assertIn("--platform youtube", r["comando"])

    # ---------------------------------------------------------- pureza / campanha objeto / impressão
    def test_proximo_passo_nao_escreve_estado(self):
        _verificado(self.state_dir, "C001", published_at="2026-12-29T10:00:00+00:00",
                    submit_at="2026-12-29T10:20:00+00:00", url=URL_YT)
        antes = self._bytes()
        NS.proximo_passo(CAMP, self.state_dir, agora_iso="2026-12-29T10:25:00+00:00")
        self.assertEqual(self._bytes(), antes)

    def test_campanha_objeto_deriva_nome(self):
        class _Camp:
            root = self.tmp
            name = "objeto-teste"

        r = NS.proximo_passo(_Camp(), self.state_dir,
                             agora_iso="2026-12-29T10:05:00+00:00")
        self.assertEqual(r["comando"],
                         "clippia post-job --campaign objeto-teste --clip <C##>")

    def test_imprimir_ultima_linha_e_dados(self):
        _verificado(self.state_dir, "C001", published_at="2026-12-29T10:00:00+00:00",
                    submit_at="2026-12-29T10:20:00+00:00", url=URL_YT)
        dados = {}
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            r = NS.imprimir_proximo_passo(CAMP, self.state_dir, clip="C001",
                                          platform="youtube",
                                          agora_iso="2026-12-29T10:25:00+00:00",
                                          dados=dados)
        linhas = [l for l in buf.getvalue().splitlines() if l.strip()]
        self.assertTrue(linhas[-1].startswith("proximo passo: "))
        self.assertIn(r["comando"], linhas[-1])
        self.assertIn(r["comando"], dados["proximo_passo"])

    def test_imprimir_scheduled_texto_com_instante_e_rode(self):
        _verificado(self.state_dir, "C001", published_at="2026-12-29T10:00:00+00:00",
                    submit_at="2026-12-29T10:20:00+00:00", url=URL_YT)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            NS.imprimir_proximo_passo(CAMP, self.state_dir, clip="C001",
                                      platform="youtube",
                                      agora_iso="2026-12-29T10:05:00+00:00")
        ultima = [l for l in buf.getvalue().splitlines() if l.strip()][-1]
        self.assertIn("aguarde até 2026-12-29T10:20:00+00:00", ultima)
        self.assertIn("(rode: clippia submit-queue", ultima)
        self.assertIn("--submit)", ultima)


if __name__ == "__main__":
    unittest.main()
