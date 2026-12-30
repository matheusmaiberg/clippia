"""`clippia submit-queue`: fila DESACOPLADA de submit CR/Whop — atraso é só
estado em disco (submit_at no job), sem guia/sessão aberta esperando.

Crash-safety provada com fakes: seam que levanta no item 2 de 3 não derruba
os outros nem marca o item falho; rerun completa sem reenviar quem já foi;
submission_id preexistente no ledger é adotado com zero chamadas ao seam;
listing sem --submit é zero-escrita repetível (matar/relançar = retomar).
"""
import argparse
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.campaign import postjob as PJ  # noqa: E402
from factories.campaign import submitqueue as SQ  # noqa: E402

URL = "https://youtube.com/shorts/abc123XYZ-_"


def _job(state_dir, clip, platform="youtube", published_at="2026-12-29T10:00:00+00:00",
         submit_at="2026-12-29T10:20:00+00:00", url=URL, verify=True):
    job = PJ.load_job(state_dir, clip)
    for ph in ("discover", "upload", "details", "checks", "publish"):
        PJ.mark_phase(job, platform, ph)
    if verify:
        PJ.mark_phase(job, platform, "verify")
    PJ.set_platform_field(job, platform, "url", url)
    PJ.set_platform_field(job, platform, "published_at", published_at)
    if submit_at:
        PJ.set_platform_field(job, platform, "submit_at", submit_at)
    PJ.set_platform_field(job, platform, "status", "uploaded")
    PJ.save_job(state_dir, job)
    return job


class _Campanha:
    def __init__(self, root):
        self.root = Path(root)
        self.name = "kazlic"
        self.interno = self.root / ".clippia"
        self.documentos = self.root / "documentos"


class TestSubmitQueue(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.state_dir = self.tmp / ".clippia" / "post"
        self.state_dir.mkdir(parents=True)
        self.camp = _Campanha(self.tmp)
        self.posts_path = self.tmp / "documentos" / "posts.yaml"
        SQ.SUBMIT_FN = None
        self.addCleanup(setattr, SQ, "SUBMIT_FN", None)

    def _args(self, at, submit=False, clip="", platform="", force_expired=False):
        return argparse.Namespace(
            campaign="kazlic", clip=clip, platform=platform, submit=submit,
            force_expired=force_expired, at=at, state_dir=str(self.state_dir),
            browser="auto", browser_id="", headless=False, cr_cdp_url="")

    def _cmd(self, a, **kw):
        kw.setdefault("campanha", self.camp)
        kw.setdefault("perfil", {})
        kw.setdefault("posts_path", self.posts_path)
        kw.setdefault("state_dir", self.state_dir)
        return SQ.cmd_submit_queue(a, **kw)

    def _bytes(self):
        return {str(p): p.read_bytes()
                for p in sorted(self.state_dir.rglob("*.json")) if p.is_file()}

    def _tres_itens(self):
        _job(self.state_dir, "C001", published_at="2026-12-29T10:00:00+00:00",
             submit_at="2026-12-29T10:20:00+00:00")   # due às 10:25
        _job(self.state_dir, "C002", published_at="2026-12-29T10:10:00+00:00",
             submit_at="2026-12-29T10:30:00+00:00")   # scheduled (faltam 5min)
        _job(self.state_dir, "C003", published_at="2026-12-29T09:00:00+00:00",
             submit_at="2026-12-29T09:20:00+00:00")   # expired (janela 30min)

    def _por_clip(self, dados):
        return {e["clip"]: e for e in dados["fila"]}

    def _gravar_ledger(self, clip, sub):
        postiz = self.tmp / ".clippia" / "postiz"
        postiz.mkdir(parents=True, exist_ok=True)
        (postiz / f"{clip}.json").write_text(json.dumps({
            "clip": clip, "contentrewards_submissoes": [sub]}), encoding="utf-8")

    # -------------------------------------------------------------- listagem
    def test_lista_due_scheduled_expired_sem_submit_zero_escrita(self):
        self._tres_itens()
        antes = self._bytes()
        chamadas = []
        fake = lambda *a: chamadas.append(a) or {"ok": True, "evidencia": "Clipe enviado"}  # noqa: E731
        dados = self._cmd(self._args("2026-12-29T10:25:00+00:00"), submit_fn=fake)
        por = self._por_clip(dados)
        self.assertEqual(por["C001"]["estado"], "due")
        self.assertEqual(por["C001"]["submit_at"], "2026-12-29T10:20:00+00:00")
        self.assertEqual(por["C001"]["restantes_s"], 300)
        self.assertEqual(por["C002"]["estado"], "scheduled")
        self.assertEqual(por["C002"]["faltam_s"], 300)
        self.assertEqual(por["C003"]["estado"], "expired")
        self.assertLess(por["C003"]["restantes_s"], 0)
        # zero escrita, zero seam, nenhum índice criado
        self.assertEqual(self._bytes(), antes)
        self.assertEqual(chamadas, [])
        self.assertFalse(self.posts_path.exists())
        # rerun (simula matar/relançar entre runs): mesma fila, ainda zero escrita
        dados2 = self._cmd(self._args("2026-12-29T10:25:00+00:00"), submit_fn=fake)
        self.assertEqual(self._por_clip(dados2)["C002"]["estado"], "scheduled")
        self.assertEqual(self._bytes(), antes)

    def test_filtros_clip_e_platform(self):
        self._tres_itens()
        _job(self.state_dir, "C001", platform="instagram",
             published_at="2026-12-29T10:00:00+00:00",
             submit_at="2026-12-29T10:20:00+00:00",
             url="https://www.instagram.com/kazliccmindset/reel/xyz/")
        dados = self._cmd(self._args("2026-12-29T10:25:00+00:00", clip="C002"))
        self.assertEqual([e["clip"] for e in dados["fila"]], ["C002"])
        dados = self._cmd(self._args("2026-12-29T10:25:00+00:00", platform="instagram"))
        self.assertEqual([(e["clip"], e["platform"]) for e in dados["fila"]],
                         [("C001", "instagram")])

    def test_sem_verify_ou_submitted_deletado_fora_da_fila(self):
        _job(self.state_dir, "C001", verify=False)
        job = _job(self.state_dir, "C002")
        PJ.mark_phase(job, "youtube", "submit")
        PJ.set_platform_field(job, "youtube", "status", "submitted")
        PJ.save_job(self.state_dir, job)
        job = _job(self.state_dir, "C003")
        PJ.set_platform_field(job, "youtube", "status", "deleted")
        PJ.save_job(self.state_dir, job)
        dados = self._cmd(self._args("2026-12-29T10:25:00+00:00"))
        self.assertEqual(dados["fila"], [])

    # ---------------------------------------------------------------- submit
    def test_submit_so_due_scheduled_intocado_expired_nomeado(self):
        self._tres_itens()
        chamadas = []

        def fake(clip, platform, url, evidencia):
            chamadas.append((clip, platform, url))
            return {"ok": True, "evidencia": "Clipe enviado",
                    "submission_id": f"sid-{clip}"}

        dados = self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                          submit_fn=fake)
        por = self._por_clip(dados)
        self.assertEqual(chamadas, [("C001", "youtube", URL)])  # só o due, 1x
        job1 = PJ.load_job(self.state_dir, "C001")
        self.assertTrue(PJ.phase_done(job1, "youtube", "submit"))
        self.assertEqual(job1["platforms"]["youtube"]["status"], "submitted")
        self.assertEqual(job1["platforms"]["youtube"]["submitted_at"],
                         "2026-12-29T10:25:00+00:00")
        self.assertEqual(job1["platforms"]["youtube"]["submission_id"], "sid-C001")
        self.assertEqual(por["C002"]["resultado"], "pulado_agendado")
        self.assertFalse(PJ.phase_done(PJ.load_job(self.state_dir, "C002"),
                                       "youtube", "submit"))
        self.assertEqual(por["C003"]["resultado"], "bloqueado_expirado")
        self.assertIn("expirada", por["C003"]["nota"])
        self.assertFalse(PJ.phase_done(PJ.load_job(self.state_dir, "C003"),
                                       "youtube", "submit"))
        # índice regenerado com o submitted
        self.assertTrue(self.posts_path.exists())
        idx = json.loads(self.posts_path.read_text(encoding="utf-8"))
        linha = next(p for p in idx["posts"] if p["clip"] == "C001")
        self.assertEqual(linha["status"], "submitted")
        self.assertEqual(linha["submission_id"], "sid-C001")

    def test_idempotencia_segunda_rodada_nada_reenvia(self):
        self._tres_itens()
        chamadas = []

        def fake(clip, platform, url, evidencia):
            chamadas.append(clip)
            return {"ok": True, "evidencia": "Clipe enviado", "submission_id": "sid-1"}

        a = self._args("2026-12-29T10:25:00+00:00", submit=True)
        self._cmd(a, submit_fn=fake)
        self.assertEqual(chamadas, ["C001"])
        self._cmd(a, submit_fn=fake)
        self.assertEqual(chamadas, ["C001"])  # nada novo

    def test_evidencia_vazia_bloqueia_sem_marcar(self):
        _job(self.state_dir, "C001")
        chamadas = []

        def fake(clip, platform, url, evidencia):
            chamadas.append(clip)
            return {"ok": True, "evidencia": ""}

        dados = self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                          submit_fn=fake)
        self.assertEqual(chamadas, ["C001"])  # exatamente 1 tentativa na run
        e = dados["fila"][0]
        self.assertEqual(e["resultado"], "bloqueado")
        self.assertIn("sem_evidencia", e["nota"])
        job = PJ.load_job(self.state_dir, "C001")
        self.assertFalse(PJ.phase_done(job, "youtube", "submit"))
        self.assertNotEqual(job["platforms"]["youtube"].get("status"), "submitted")

    def test_crash_no_item2_isola_e_rerun_completa_sem_reenviar(self):
        # (a) addendum: seam levantando no item 2 de 3 — guia fechou no meio.
        for clip in ("C001", "C002", "C003"):
            _job(self.state_dir, clip)
        chamadas = []

        def fake_quebra(clip, platform, url, evidencia):
            chamadas.append(clip)
            if clip == "C002":
                raise RuntimeError("sessao morreu: guia fechou no meio do submit")
            return {"ok": True, "evidencia": "Clipe enviado",
                    "submission_id": f"sid-{clip}"}

        dados = self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                          submit_fn=fake_quebra)
        por = self._por_clip(dados)
        self.assertEqual(chamadas, ["C001", "C002", "C003"])  # 1x cada, sem retry na run
        self.assertEqual(por["C001"]["resultado"], "done")
        self.assertEqual(por["C003"]["resultado"], "done")  # item3 processou apesar do crash
        self.assertIn(por["C002"]["resultado"], ("falhou", "bloqueado"))
        self.assertIn("guia fechou", por["C002"]["nota"])
        # persistido em disco: 1 e 3 done, 2 segue due (nunca half-marked)
        self.assertTrue(PJ.phase_done(PJ.load_job(self.state_dir, "C001"), "youtube", "submit"))
        self.assertFalse(PJ.phase_done(PJ.load_job(self.state_dir, "C002"), "youtube", "submit"))
        self.assertTrue(PJ.phase_done(PJ.load_job(self.state_dir, "C003"), "youtube", "submit"))
        # rerun: completa o 2 sem reenviar 1 e 3 (contagem de chamadas prova)
        chamadas.clear()

        def fake_ok(clip, platform, url, evidencia):
            chamadas.append(clip)
            return {"ok": True, "evidencia": "Clipe enviado",
                    "submission_id": f"sid-{clip}"}

        self._cmd(self._args("2026-12-29T10:26:00+00:00", submit=True),
                  submit_fn=fake_ok)
        self.assertEqual(chamadas, ["C002"])
        self.assertTrue(PJ.phase_done(PJ.load_job(self.state_dir, "C002"), "youtube", "submit"))

    def test_adota_submission_id_do_ledger_sem_chamar_seam(self):
        # (b) addendum: envio já existe no ledger CR — adotar, nunca reenviar.
        _job(self.state_dir, "C001", published_at="2026-12-29T10:00:00+00:00",
             submit_at="2026-12-29T10:20:00+00:00")
        postiz = self.tmp / ".clippia" / "postiz"
        postiz.mkdir(parents=True)
        (postiz / "C001.json").write_text(json.dumps({
            "clip": "C001",
            "contentrewards_submissoes": [{
                "plataforma": "youtube", "url": URL, "ok": True,
                "submission_id": "sub-ja-enviado-9", "http": 201,
                "campaign_id": "uuid-x",
                "em": "2026-12-29T10:21:00+00:00"}]}), encoding="utf-8")
        chamadas = []

        def fake(clip, platform, url, evidencia):
            chamadas.append(clip)
            return {"ok": True, "evidencia": "Clipe enviado"}

        dados = self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                          submit_fn=fake)
        self.assertEqual(chamadas, [])  # zero seam: adotou
        e = dados["fila"][0]
        self.assertEqual(e["resultado"], "adotado")
        job = PJ.load_job(self.state_dir, "C001")
        self.assertTrue(PJ.phase_done(job, "youtube", "submit"))
        self.assertEqual(job["platforms"]["youtube"]["submission_id"],
                         "sub-ja-enviado-9")

    def test_adota_ledger_mesmo_com_item_hoje_expirado(self):
        # Fato já evidenciado no passado adota SEM --force-expired e sem
        # seam: force só governa envio NOVO tardio, nunca o registro do fato.
        _job(self.state_dir, "C001", published_at="2026-12-29T09:00:00+00:00",
             submit_at="2026-12-29T09:20:00+00:00")
        postiz = self.tmp / ".clippia" / "postiz"
        postiz.mkdir(parents=True)
        (postiz / "C001.json").write_text(json.dumps({
            "clip": "C001",
            "contentrewards_submissoes": [{
                "plataforma": "youtube", "url": URL, "ok": True,
                "submission_id": "sub-tardio-7", "http": 201,
                "em": "2026-12-29T09:25:00+00:00"}]}), encoding="utf-8")
        chamadas = []
        dados = self._cmd(
            self._args("2026-12-29T10:25:00+00:00", submit=True),
            submit_fn=lambda *a: chamadas.append(a) or {"ok": True, "evidencia": "x"})
        self.assertEqual(chamadas, [])
        self.assertEqual(dados["fila"][0]["resultado"], "adotado")
        plat = PJ.load_job(self.state_dir, "C001")["platforms"]["youtube"]
        self.assertEqual(plat["submission_id"], "sub-tardio-7")
        self.assertEqual(plat["submitted_at"], "2026-12-29T09:25:00+00:00")

    def test_force_expired_exige_flag_e_registra_no_job(self):
        _job(self.state_dir, "C001", published_at="2026-12-29T09:00:00+00:00",
             submit_at="2026-12-29T09:20:00+00:00")
        chamadas = []

        def fake(clip, platform, url, evidencia):
            chamadas.append(clip)
            return {"ok": True, "evidencia": "Clipe enviado (manual tardio)"}

        self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                  submit_fn=fake)
        self.assertEqual(chamadas, [])  # sem flag: expired nunca submete
        dados = self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True,
                                     force_expired=True),
                          submit_fn=fake)
        self.assertEqual(chamadas, ["C001"])
        self.assertEqual(dados["fila"][0]["resultado"], "done")
        plat = PJ.load_job(self.state_dir, "C001")["platforms"]["youtube"]
        self.assertTrue(PJ.phase_done(PJ.load_job(self.state_dir, "C001"),
                                      "youtube", "submit"))
        self.assertTrue(plat.get("submit_force_expired"))  # registro explícito no job
        self.assertTrue(plat.get("submit_atrasado"))

    # --------------------------------------------------- FIX LOOP round 1
    def test_ledger_url_vazia_nao_adota_e_seam_submete_quando_due(self):
        # I1: evidência sem URL nunca adota — item due segue p/ o seam real.
        _job(self.state_dir, "C001")
        self._gravar_ledger("C001", {"plataforma": "youtube", "url": "", "ok": True,
                                     "submission_id": "sid-sem-url",
                                     "em": "2026-12-29T10:21:00+00:00"})
        chamadas = []

        def fake(clip, platform, url, evidencia):
            chamadas.append(clip)
            return {"ok": True, "evidencia": "Clipe enviado", "submission_id": "sid-novo"}

        dados = self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                          submit_fn=fake)
        self.assertEqual(chamadas, ["C001"])
        self.assertEqual(dados["fila"][0]["resultado"], "done")
        plat = PJ.load_job(self.state_dir, "C001")["platforms"]["youtube"]
        self.assertEqual(plat["submission_id"], "sid-novo")  # não adotou o sem-url

    def test_ledger_url_diferente_nao_adota(self):
        # I1: URL de evidência divergente nunca adota.
        _job(self.state_dir, "C001")
        self._gravar_ledger("C001", {
            "plataforma": "youtube", "url": "https://youtube.com/shorts/OUTROVID123",
            "ok": True, "submission_id": "sid-de-outro-post",
            "em": "2026-12-29T10:21:00+00:00"})
        chamadas = []

        def fake(clip, platform, url, evidencia):
            chamadas.append(clip)
            return {"ok": True, "evidencia": "Clipe enviado", "submission_id": "sid-deste"}

        dados = self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                          submit_fn=fake)
        self.assertEqual(chamadas, ["C001"])
        self.assertEqual(dados["fila"][0]["resultado"], "done")
        self.assertEqual(PJ.load_job(self.state_dir, "C001")
                         ["platforms"]["youtube"]["submission_id"], "sid-deste")

    def test_job_sid_exige_url_igual_e_casando_adota_sem_seam(self):
        # I1 job: sid no job só adota com a URL do job igual à do item.
        plat = {"submission_id": "sid-no-job", "url": URL}
        self.assertEqual(SQ._fonte_adocao("C001", "youtube", URL, plat, {}),
                         ("sid-no-job", "submission_id ja registrado no job/indice", ""))
        self.assertEqual(
            SQ._fonte_adocao("C001", "youtube", "https://youtube.com/shorts/OUTRA1234",
                             plat, {}), ("", "", ""))
        # via cmd (due, URL casando do próprio job): adota, zero seam
        job = _job(self.state_dir, "C001")
        PJ.set_platform_field(job, "youtube", "submission_id", "sid-no-job")
        PJ.save_job(self.state_dir, job)
        chamadas = []
        dados = self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                          submit_fn=lambda *a: chamadas.append(a) or {"ok": True, "evidencia": "x"})
        self.assertEqual(chamadas, [])
        self.assertEqual(dados["fila"][0]["resultado"], "adotado")

    def test_scheduled_com_ledger_nao_adota_e_so_depois_do_submit_at_adota(self):
        # I2: scheduled nunca é marcado done por adoção; após submit_at, adota.
        _job(self.state_dir, "C001", published_at="2026-12-29T10:10:00+00:00",
             submit_at="2026-12-29T10:30:00+00:00")
        self._gravar_ledger("C001", {"plataforma": "youtube", "url": URL, "ok": True,
                                     "submission_id": "sid-agendado",
                                     "em": "2026-12-29T10:32:00+00:00"})
        chamadas = []
        fake = lambda *a: chamadas.append(a) or {"ok": True, "evidencia": "x"}  # noqa: E731
        dados = self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                          submit_fn=fake)
        e = dados["fila"][0]
        self.assertEqual(e["estado"], "scheduled")
        self.assertEqual(e["resultado"], "pulado_agendado")
        self.assertEqual(chamadas, [])
        self.assertFalse(PJ.phase_done(PJ.load_job(self.state_dir, "C001"),
                                       "youtube", "submit"))
        dados2 = self._cmd(self._args("2026-12-29T10:31:00+00:00", submit=True),
                           submit_fn=fake)
        self.assertEqual(chamadas, [])  # adotou sem seam, depois do submit_at
        self.assertEqual(dados2["fila"][0]["resultado"], "adotado")
        self.assertTrue(PJ.phase_done(PJ.load_job(self.state_dir, "C001"),
                                      "youtube", "submit"))

    def test_destino_systemexit_item1_isola_regenera_indice_e_agrega(self):
        # M3: destino falhando num item não derruba os outros nem o índice.
        for clip in ("C001", "C002", "C003"):
            _job(self.state_dir, clip)
        chamadas = []

        def fake(clip, platform, url, evidencia):
            chamadas.append(clip)
            if clip == "C001":
                raise SystemExit("destino_desconhecido: sem id de campanha")
            return {"ok": True, "evidencia": "Clipe enviado",
                    "submission_id": f"sid-{clip}"}

        with self.assertRaises(SystemExit) as cm:
            self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                      submit_fn=fake)
        self.assertIn("destino_desconhecido", str(cm.exception))
        self.assertIn("C001/youtube", str(cm.exception))
        self.assertEqual(chamadas, ["C001", "C002", "C003"])
        por = {e["clip"]: e for e in cm.exception.dados["fila"]}
        self.assertEqual(por["C001"]["resultado"], "bloqueado")
        self.assertIn("destino_falhou", por["C001"]["nota"])
        self.assertEqual(por["C002"]["resultado"], "done")
        self.assertEqual(por["C003"]["resultado"], "done")
        self.assertFalse(PJ.phase_done(PJ.load_job(self.state_dir, "C001"),
                                       "youtube", "submit"))
        self.assertTrue(PJ.phase_done(PJ.load_job(self.state_dir, "C002"),
                                      "youtube", "submit"))
        self.assertTrue(PJ.phase_done(PJ.load_job(self.state_dir, "C003"),
                                      "youtube", "submit"))
        idx = json.loads(self.posts_path.read_text(encoding="utf-8"))
        subs = {p["clip"]: p["status"] for p in idx["posts"]}
        self.assertEqual(subs["C002"], "submitted")  # índice regenerado apesar da falha
        self.assertEqual(subs["C003"], "submitted")

    def test_http_sozinho_sem_evidencia_bloqueia(self):
        # M5: http 200 sem sid/texto de confirmação não é prova.
        _job(self.state_dir, "C001")
        dados = self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                          submit_fn=lambda *a: {"ok": True, "http": 200})
        e = dados["fila"][0]
        self.assertEqual(e["resultado"], "bloqueado")
        self.assertIn("sem_evidencia", e["nota"])
        self.assertFalse(PJ.phase_done(PJ.load_job(self.state_dir, "C001"),
                                       "youtube", "submit"))

    def test_sid_sozinho_do_resultado_marca_done(self):
        # M5: submission_id lido do resultado é prova real suficiente.
        _job(self.state_dir, "C001")
        dados = self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                          submit_fn=lambda *a: {"ok": True, "submission_id": "sid-lido-1"})
        self.assertEqual(dados["fila"][0]["resultado"], "done")
        plat = PJ.load_job(self.state_dir, "C001")["platforms"]["youtube"]
        self.assertEqual(plat["submission_id"], "sid-lido-1")
        self.assertIn("sid-lido-1", plat["evidencia"])

    def test_submit_at_invalido_lista_invalido_e_gate_bloqueia(self):
        # M4: listing rotula invalido (nunca due) e o submit bloqueia nomeado.
        _job(self.state_dir, "C001", submit_at="nao-e-iso")
        dados = self._cmd(self._args("2026-12-29T10:25:00+00:00"))
        e = dados["fila"][0]
        self.assertEqual(e["estado"], "invalido")
        self.assertIn("submit_at_invalido", e["nota"])
        chamadas = []
        dados2 = self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                           submit_fn=lambda *a: chamadas.append(a) or {"ok": True, "evidencia": "x"})
        e2 = dados2["fila"][0]
        self.assertEqual(e2["resultado"], "bloqueado")
        self.assertIn("submit_at_invalido", e2["nota"])
        self.assertEqual(chamadas, [])  # gate barrou antes do seam
        self.assertFalse(PJ.phase_done(PJ.load_job(self.state_dir, "C001"),
                                       "youtube", "submit"))

    # ------------------------------------------------- gates fail-closed (hardening)
    def test_classificar_invalido_primeiro_sobre_expirado(self):
        # Expirado + submit_at lixo = invalido (nunca promete enviável como expired).
        c = SQ.classificar_item("2026-12-29T09:00:00+00:00", "nao-e-iso",
                                "2026-12-29T10:25:00+00:00")
        self.assertEqual(c["estado"], "invalido")

    def test_classificar_publicado_lixo_ou_vazio_e_invalido(self):
        self.assertEqual(
            SQ.classificar_item("lixo-nao-e-iso", "", "2026-12-29T10:25:00+00:00")["estado"],
            "invalido")
        self.assertEqual(
            SQ.classificar_item("", "", "2026-12-29T10:25:00+00:00")["estado"],
            "invalido")
        self.assertEqual(
            SQ.classificar_item("", "2026-12-29T10:20:00+00:00",
                                "2026-12-29T10:25:00+00:00")["estado"],
            "invalido")

    def test_classificar_fronteiras_atuais_intactas(self):
        pub = "2026-12-29T10:00:00+00:00"
        sub = "2026-12-29T10:20:00+00:00"
        # submit_at == agora: due
        self.assertEqual(SQ.classificar_item(pub, sub, sub)["estado"], "due")
        # exatamente 30:00 desde publicado: due (janela inclusiva)
        self.assertEqual(SQ.classificar_item(pub, sub, "2026-12-29T10:30:00+00:00")["estado"],
                         "due")
        # +1s além de 30min: expired
        self.assertEqual(SQ.classificar_item(pub, sub, "2026-12-29T10:30:01+00:00")["estado"],
                         "expired")
        # submit_at futuro dentro da janela: scheduled (intacto)
        self.assertEqual(SQ.classificar_item(pub, "2026-12-29T10:29:00+00:00",
                                             "2026-12-29T10:25:00+00:00")["estado"],
                         "scheduled")

    def test_fila_published_invalido_nao_liberado_por_force(self):
        # Gate invalido bloqueia mesmo com --force-expired: zero seam, nada marcado.
        _job(self.state_dir, "C001", published_at="lixo-nao-e-iso", submit_at="")
        chamadas = []
        dados = self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True,
                                     force_expired=True),
                          submit_fn=lambda *a: chamadas.append(a) or {"ok": True, "evidencia": "x"})
        e = dados["fila"][0]
        self.assertEqual(e["estado"], "invalido")
        self.assertEqual(e["resultado"], "bloqueado")
        self.assertIn("published_at_invalido", e["nota"])
        self.assertEqual(chamadas, [])
        self.assertFalse(PJ.phase_done(PJ.load_job(self.state_dir, "C001"),
                                       "youtube", "submit"))

    def test_fila_submit_at_invalido_nao_liberado_por_force(self):
        _job(self.state_dir, "C001", submit_at="nao-e-iso")
        chamadas = []
        dados = self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True,
                                     force_expired=True),
                          submit_fn=lambda *a: chamadas.append(a) or {"ok": True, "evidencia": "x"})
        e = dados["fila"][0]
        self.assertEqual(e["estado"], "invalido")
        self.assertEqual(e["resultado"], "bloqueado")
        self.assertIn("submit_at_invalido", e["nota"])
        self.assertEqual(chamadas, [])
        self.assertFalse(PJ.phase_done(PJ.load_job(self.state_dir, "C001"),
                                       "youtube", "submit"))

    # ------------------------------------------------- lock cross-processo (Task 2)
    def _segurar_lock_externo(self):
        """Outro handle segurando <state_dir>/submit-queue.lock via lock de SO
        direto (msvcrt no Windows, flock no POSIX) — independente do helper
        do módulo sob teste."""
        path = self.state_dir / "submit-queue.lock"
        fh = open(path, "a+b")
        fh.seek(0)
        if not fh.read(1):
            fh.write(b"\0")
            fh.flush()
        fh.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.addCleanup(self._liberar_lock_externo, fh)
        return fh

    @staticmethod
    def _liberar_lock_externo(fh):
        if fh.closed:
            return
        try:
            fh.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        finally:
            fh.close()

    def test_lock_externo_bloqueia_submit_e_apos_liberar_submete(self):
        # Instância única: trava externa segurada -> SystemExit nomeado com
        # ZERO chamadas ao seam; após liberar, submete normal; a run
        # sequencial seguinte (lock liberado pela anterior) também funciona.
        _job(self.state_dir, "C001")
        chamadas = []

        def fake(clip, platform, url, evidencia):
            chamadas.append(clip)
            return {"ok": True, "evidencia": "Clipe enviado",
                    "submission_id": "sid-lock-1"}

        fh_ext = self._segurar_lock_externo()
        with self.assertRaises(SystemExit) as cm:
            self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                      submit_fn=fake)
        msg = str(cm.exception)
        self.assertIn("submit_queue_lock", msg)
        self.assertIn("nada enviado", msg)
        self.assertEqual(chamadas, [])  # zero seam com a trava segurada
        self.assertFalse(PJ.phase_done(PJ.load_job(self.state_dir, "C001"),
                                       "youtube", "submit"))
        # após liberar: submete normal (perfil {} = submit_lock default True)
        self._liberar_lock_externo(fh_ext)
        dados = self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                          submit_fn=fake)
        self.assertEqual(chamadas, ["C001"])
        self.assertEqual(dados["fila"][0]["resultado"], "done")
        self.assertTrue((self.state_dir / "submit-queue.lock").exists())
        # segunda run sequencial liberada funciona (nada reenviado)
        dados2 = self._cmd(self._args("2026-12-29T10:26:00+00:00", submit=True),
                           submit_fn=fake)
        self.assertEqual(chamadas, ["C001"])
        self.assertEqual(dados2["fila"], [])

    def test_list_only_com_lock_externo_passa_e_nao_cria_lock(self):
        # Sem --submit: nunca trava nem escreve o arquivo de lock.
        _job(self.state_dir, "C001")
        lock_path = self.state_dir / "submit-queue.lock"
        self.assertFalse(lock_path.exists())
        chamadas = []
        fake = lambda *a: chamadas.append(a) or {"ok": True, "evidencia": "x"}  # noqa: E731
        dados = self._cmd(self._args("2026-12-29T10:25:00+00:00"), submit_fn=fake)
        self.assertEqual(dados["fila"][0]["resultado"], "listado")
        self.assertFalse(lock_path.exists())  # list-only não criou o lock
        self.assertEqual(chamadas, [])
        # mesmo com a trava segurada externamente, listar passa
        self._segurar_lock_externo()
        dados2 = self._cmd(self._args("2026-12-29T10:25:00+00:00"), submit_fn=fake)
        self.assertEqual(dados2["fila"][0]["resultado"], "listado")
        self.assertEqual(chamadas, [])

    def test_submit_lock_true_explicito_bloqueia_com_lock_externo(self):
        _job(self.state_dir, "C001")
        self._segurar_lock_externo()
        chamadas = []
        with self.assertRaises(SystemExit) as cm:
            self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                      submit_fn=lambda *a: chamadas.append(a) or {"ok": True, "evidencia": "x"},
                      perfil={"submit_lock": True})
        self.assertIn("submit_queue_lock", str(cm.exception))
        self.assertIn("nada enviado", str(cm.exception))
        self.assertEqual(chamadas, [])

    def test_submit_lock_false_nao_trava_mesmo_com_lock_externo(self):
        # knob False no perfil: submit NÃO adquire a trava e submete normal.
        _job(self.state_dir, "C001")
        self._segurar_lock_externo()
        chamadas = []

        def fake(clip, platform, url, evidencia):
            chamadas.append(clip)
            return {"ok": True, "evidencia": "Clipe enviado",
                    "submission_id": "sid-sem-lock"}

        dados = self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                          submit_fn=fake, perfil={"submit_lock": False})
        self.assertEqual(chamadas, ["C001"])
        self.assertEqual(dados["fila"][0]["resultado"], "done")

    # ------------------------------------------- intent/outbox + stuck (Task 3)
    def test_intent_gravado_antes_do_seam_visivel_no_disco_durante_chamada(self):
        # Intent/outbox: DURANTE a única chamada externa o disco já tem
        # intent (clip/platform/url/at/attempt=1) + tentativas=1 + historico.
        _job(self.state_dir, "C001")
        visto = {}

        def fake(clip, platform, url, evidencia):
            plat = PJ.load_job(self.state_dir, clip)["platforms"][platform]
            visto["intent"] = dict(plat.get("submit_intent") or {})
            visto["tentativas"] = plat.get("tentativas")
            visto["historico"] = list(plat.get("historico") or [])
            return {"ok": True, "evidencia": "Clipe enviado",
                    "submission_id": "sid-intent-1"}

        dados = self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                          submit_fn=fake)
        self.assertEqual(dados["fila"][0]["resultado"], "done")
        self.assertEqual(visto["intent"], {
            "clip": "C001", "platform": "youtube", "url": URL,
            "at": "2026-12-29T10:25:00+00:00", "attempt": 1})
        self.assertEqual(visto["tentativas"], 1)
        self.assertEqual(visto["historico"][-1]["evento"], "submit_intent")
        self.assertEqual(visto["historico"][-1]["em"], "2026-12-29T10:25:00+00:00")

    def test_sucesso_limpa_intent_preservando_tentativas(self):
        _job(self.state_dir, "C001")
        dados = self._cmd(
            self._args("2026-12-29T10:25:00+00:00", submit=True),
            submit_fn=lambda *a: {"ok": True, "evidencia": "Clipe enviado",
                                  "submission_id": "sid-ok-1"})
        self.assertEqual(dados["fila"][0]["resultado"], "done")
        plat = PJ.load_job(self.state_dir, "C001")["platforms"]["youtube"]
        self.assertIsNone(plat.get("submit_intent"))
        self.assertEqual(plat.get("tentativas"), 1)

    def test_seam_excecao_intent_persiste_no_disco(self):
        # Falha: o intent PERMANECE (prova da janela de tentativa).
        _job(self.state_dir, "C001")

        def fake(clip, platform, url, evidencia):
            raise RuntimeError("guia fechou no meio do submit")

        dados = self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                          submit_fn=fake)
        self.assertEqual(dados["fila"][0]["resultado"], "falhou")
        plat = PJ.load_job(self.state_dir, "C001")["platforms"]["youtube"]
        self.assertEqual((plat.get("submit_intent") or {}).get("attempt"), 1)
        self.assertEqual(plat.get("tentativas"), 1)
        eventos = [h.get("evento") for h in (plat.get("historico") or [])]
        self.assertIn("submit_intent", eventos)
        self.assertFalse(PJ.phase_done(PJ.load_job(self.state_dir, "C001"),
                                       "youtube", "submit"))

    def test_rerun_com_evidencia_ledger_adota_zero_seam_e_limpa_intent(self):
        # Intent existente NÃO trava o retry: rerun adota por URL (ledger)
        # com zero seam e limpa o intent ao marcar done.
        _job(self.state_dir, "C001")

        def fake_falha(*a):
            raise RuntimeError("destino fora do ar")

        self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                  submit_fn=fake_falha)
        plat1 = PJ.load_job(self.state_dir, "C001")["platforms"]["youtube"]
        self.assertIsNotNone(plat1.get("submit_intent"))
        self._gravar_ledger("C001", {"plataforma": "youtube", "url": URL,
                                     "ok": True, "submission_id": "sid-ledger-9",
                                     "em": "2026-12-29T10:26:00+00:00"})
        chamadas = []
        dados = self._cmd(
            self._args("2026-12-29T10:27:00+00:00", submit=True),
            submit_fn=lambda *a: chamadas.append(a) or {"ok": True, "evidencia": "x"})
        self.assertEqual(chamadas, [])
        self.assertEqual(dados["fila"][0]["resultado"], "adotado")
        plat = PJ.load_job(self.state_dir, "C001")["platforms"]["youtube"]
        self.assertIsNone(plat.get("submit_intent"))
        self.assertEqual(plat.get("tentativas"), 1)
        self.assertEqual(plat.get("submission_id"), "sid-ledger-9")

    def test_tres_falhas_quarta_bloqueado_stuck_seam_total_3(self):
        _job(self.state_dir, "C001")
        chamadas = []

        def fake_falha(clip, platform, url, evidencia):
            chamadas.append(clip)
            raise RuntimeError("destino fora do ar")

        for _ in range(3):
            dados = self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                              submit_fn=fake_falha)
            self.assertEqual(dados["fila"][0]["resultado"], "falhou")
        self.assertEqual(len(chamadas), 3)
        dados4 = self._cmd(
            self._args("2026-12-29T10:25:00+00:00", submit=True),
            submit_fn=lambda *a: chamadas.append(a) or {"ok": True, "evidencia": "x"})
        e = dados4["fila"][0]
        self.assertEqual(e["resultado"], "bloqueado_stuck")
        self.assertIn("bloqueado_stuck", e["nota"])
        self.assertEqual(len(chamadas), 3)  # zero chamada externa na 4ª run
        plat = PJ.load_job(self.state_dir, "C001")["platforms"]["youtube"]
        self.assertEqual(plat.get("tentativas"), 3)
        self.assertEqual((plat.get("submit_intent") or {}).get("attempt"), 3)

    def test_submit_max_attempts_do_perfil_define_teto_stuck(self):
        # Knob consumido: teto 2 -> 3ª run bloqueado_stuck com 2 chamadas.
        _job(self.state_dir, "C001")
        chamadas = []

        def fake_falha(clip, platform, url, evidencia):
            chamadas.append(clip)
            raise RuntimeError("destino fora do ar")

        perfil = {"submit_max_attempts": 2}
        for _ in range(2):
            self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                      submit_fn=fake_falha, perfil=perfil)
        dados3 = self._cmd(
            self._args("2026-12-29T10:25:00+00:00", submit=True),
            submit_fn=lambda *a: chamadas.append(a) or {"ok": True, "evidencia": "x"},
            perfil=perfil)
        self.assertEqual(dados3["fila"][0]["resultado"], "bloqueado_stuck")
        self.assertEqual(len(chamadas), 2)

    # ------------------------------------------- carry-over Task 1 (Minor)
    def test_adocao_bloqueada_com_published_invalido_mesmo_com_force(self):
        # Evidência prévia (ledger URL+sid) NÃO pode furar o gate invalido:
        # bloqueado nomeado, sid NÃO registrado, zero seam — nem com force.
        _job(self.state_dir, "C001", published_at="lixo-nao-e-iso", submit_at="")
        self._gravar_ledger("C001", {"plataforma": "youtube", "url": URL,
                                     "ok": True, "submission_id": "sid-nao-adotar",
                                     "em": "2026-12-29T10:21:00+00:00"})
        chamadas = []
        fake = lambda *a: chamadas.append(a) or {"ok": True, "evidencia": "x"}  # noqa: E731
        for force in (False, True):
            dados = self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True,
                                         force_expired=force), submit_fn=fake)
            e = dados["fila"][0]
            self.assertEqual(e["estado"], "invalido")
            self.assertEqual(e["resultado"], "bloqueado")
            self.assertIn("published_at_invalido", e["nota"])
            plat = PJ.load_job(self.state_dir, "C001")["platforms"]["youtube"]
            self.assertFalse(plat.get("submission_id"))
            self.assertNotEqual(plat.get("submission_id"), "sid-nao-adotar")
            self.assertFalse(PJ.phase_done(PJ.load_job(self.state_dir, "C001"),
                                           "youtube", "submit"))
        self.assertEqual(chamadas, [])

    # ------------------------------------------- fix-loop Task 2 (Minors)
    def test_lock_state_dir_inacessivel_falha_nomeado_nao_oserror_cru(self):
        # M-T2a: mkdir/open do lock dentro do try -> OSError vira o
        # SystemExit nomeado submit_queue_lock (fail-closed, nada enviado).
        arquivo_state = self.tmp / "estado-bloqueado"
        arquivo_state.write_text("nao sou diretorio", encoding="utf-8")
        chamadas = []
        with self.assertRaises(SystemExit) as cm:
            self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                      submit_fn=lambda *a: chamadas.append(a) or {"ok": True, "evidencia": "x"},
                      state_dir=arquivo_state)
        self.assertIn("submit_queue_lock", str(cm.exception))
        self.assertIn("nada enviado", str(cm.exception))
        self.assertEqual(chamadas, [])

    def test_submit_lock_none_zero_ou_vazio_ainda_trava(self):
        # M-T2b: semântica do brief = trava a menos que o knob seja
        # literalmente False; None/0/"" (caller direto) continuam travando.
        _job(self.state_dir, "C001")
        chamadas = []
        fake = lambda *a: chamadas.append(a) or {"ok": True, "evidencia": "x"}  # noqa: E731
        for valor in (None, 0, ""):
            fh = self._segurar_lock_externo()
            with self.assertRaises(SystemExit) as cm:
                self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                          submit_fn=fake, perfil={"submit_lock": valor})
            self.assertIn("submit_queue_lock", str(cm.exception), repr(valor))
            self._liberar_lock_externo(fh)
        self.assertEqual(chamadas, [])

    def test_close_do_handle_do_lock_que_falha_nao_mascara_nada(self):
        # M-T2c: fh.close() com OSError é suprimido nos dois pontos —
        # não mascara o SystemExit nomeado nem o resultado da liberação.
        class _FhQuebraClose:
            def seek(self, *a):
                pass

            def read(self, n=-1):
                return b"x"

            def write(self, b):
                return 1

            def flush(self):
                pass

            def fileno(self):
                raise OSError("fileno fake")

            def close(self):
                raise OSError("close fake")

        # _liberar_lock_fila: close falhando não propaga
        SQ._liberar_lock_fila(_FhQuebraClose())
        # _adquirir_lock_fila (except): close falhando não mascara o nomeado
        from unittest.mock import patch
        with patch("builtins.open", return_value=_FhQuebraClose()):
            with self.assertRaises(SystemExit) as cm:
                SQ._adquirir_lock_fila(self.state_dir)
        self.assertIn("submit_queue_lock", str(cm.exception))

    def test_run_systemexit_do_corpo_libera_lock_e_rerun_prossegue(self):
        # M-T2d: SystemExit do corpo (destino agregado) libera a trava;
        # rerun na MESMA state_dir prossegue e submete normal.
        _job(self.state_dir, "C001")
        chamadas = []

        def fake_destino(clip, platform, url, evidencia):
            chamadas.append(clip)
            raise SystemExit("destino_desconhecido: sem id de campanha")

        with self.assertRaises(SystemExit) as cm:
            self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                      submit_fn=fake_destino)
        self.assertIn("destino_desconhecido", str(cm.exception))
        dados = self._cmd(
            self._args("2026-12-29T10:26:00+00:00", submit=True),
            submit_fn=lambda *a: chamadas.append(a) or {
                "ok": True, "evidencia": "Clipe enviado",
                "submission_id": "sid-rerun-1"})
        self.assertEqual(dados["fila"][0]["resultado"], "done")
        self.assertTrue(PJ.phase_done(PJ.load_job(self.state_dir, "C001"),
                                      "youtube", "submit"))

    def test_seam_none_sem_destino_falha_nomeado_sem_marcar(self):
        _job(self.state_dir, "C001")
        SQ.SUBMIT_FN = None
        with self.assertRaises(SystemExit) as cm:
            self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                      submit_fn=None)
        msg = str(cm.exception)
        self.assertTrue("destino_desconhecido" in msg or "campaign_id" in msg
                        or "external_id" in msg, msg)
        self.assertFalse(PJ.phase_done(PJ.load_job(self.state_dir, "C001"),
                                       "youtube", "submit"))


# --- Task 2 (nextstep nas bordas): última linha + dados + erros nomeados
class TestUltimaLinhaEErrosNomeados(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.state_dir = self.tmp / ".clippia" / "post"
        self.state_dir.mkdir(parents=True)
        self.camp = _Campanha(self.tmp)
        self.posts_path = self.tmp / "documentos" / "posts.yaml"
        SQ.SUBMIT_FN = None
        self.addCleanup(setattr, SQ, "SUBMIT_FN", None)

    def _args(self, at, submit=False, clip="", platform="", force_expired=False):
        return argparse.Namespace(
            campaign="kazlic", clip=clip, platform=platform, submit=submit,
            force_expired=force_expired, at=at, state_dir=str(self.state_dir),
            browser="auto", browser_id="", headless=False, cr_cdp_url="")

    def _cmd(self, a, **kw):
        kw.setdefault("campanha", self.camp)
        kw.setdefault("perfil", {})
        kw.setdefault("posts_path", self.posts_path)
        kw.setdefault("state_dir", self.state_dir)
        return SQ.cmd_submit_queue(a, **kw)

    @staticmethod
    def _ultima(txt):
        return [l for l in txt.splitlines() if l.strip()][-1]

    def test_list_only_due_ultima_linha_e_dados(self):
        _job(self.state_dir, "C001")  # due às 10:25
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            dados = self._cmd(self._args("2026-12-29T10:25:00+00:00"))
        ultima = self._ultima(out.getvalue())
        self.assertTrue(ultima.startswith("proximo passo: "), ultima)
        self.assertIn("clippia submit-queue --campaign kazlic --clip C001 "
                      "--platform youtube --submit", ultima)
        self.assertIn("--submit", dados["proximo_passo"])

    def test_list_only_scheduled_ultima_linha_nomeia_instante(self):
        _job(self.state_dir, "C002", published_at="2026-12-29T10:10:00+00:00",
             submit_at="2026-12-29T10:30:00+00:00")  # scheduled às 10:25
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            dados = self._cmd(self._args("2026-12-29T10:25:00+00:00"))
        ultima = self._ultima(out.getvalue())
        self.assertTrue(ultima.startswith("proximo passo: "), ultima)
        self.assertIn("aguarde até 2026-12-29T10:30:00+00:00", ultima)
        self.assertIn("2026-12-29T10:30:00+00:00", dados["proximo_passo"])

    def test_destino_agregado_erro_nomeado_antes_da_ultima_linha(self):
        _job(self.state_dir, "C001")
        _job(self.state_dir, "C002", published_at="2026-12-29T10:10:00+00:00",
             submit_at="2026-12-29T10:30:00+00:00")

        def fake(clip, platform, url, evidencia):
            if clip == "C001":
                raise SystemExit("destino_desconhecido: sem id de campanha")
            return {"ok": True, "evidencia": "Clipe enviado", "submission_id": "sid-x"}

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit) as cm:
                self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                          submit_fn=fake)
        txt = out.getvalue()
        self.assertIn("ERRO destino", txt)
        self.assertIn("rode:", txt)
        self.assertTrue(self._ultima(txt).startswith("proximo passo: "), txt)
        self.assertIn("proximo_passo", cm.exception.dados)

    def test_lock_ocupado_imprime_erro_nomeado_com_rode(self):
        _job(self.state_dir, "C001")
        path = self.state_dir / "submit-queue.lock"
        fh = open(path, "a+b")
        fh.seek(0)
        if not fh.read(1):
            fh.write(b"\0")
            fh.flush()
        fh.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.addCleanup(fh.close)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit):
                self._cmd(self._args("2026-12-29T10:25:00+00:00", submit=True),
                          submit_fn=lambda *a: {"ok": True, "evidencia": "x"})
        txt = out.getvalue()
        self.assertIn("ERRO submit_queue_lock:", txt)
        self.assertIn("rode:", txt)
        self.assertIn("submit-queue", txt)

    def test_plataforma_invalida_imprime_erro_nomeado_com_rode(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit):
                self._cmd(self._args("2026-12-29T10:25:00+00:00", platform="orkut"))
        txt = out.getvalue()
        self.assertIn("ERRO plataforma_invalida:", txt)
        self.assertIn("rode:", txt)


# --- fila única todas as campanhas (--all-campaigns) + cr_browser do perfil
class TestTodasCampanhas(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        SQ.SUBMIT_FN = None
        self.addCleanup(setattr, SQ, "SUBMIT_FN", None)

    def _args(self, at, submit=False, campaign="", all_campaigns=True):
        return argparse.Namespace(
            campaign=campaign, all_campaigns=all_campaigns, clip="", platform="",
            submit=submit, force_expired=False, at=at, state_dir="",
            browser="auto", browser_id="", headless=False, cr_cdp_url="")

    def _camp(self, nome, sub):
        root = self.tmp / sub
        camp = _Campanha(root)
        camp.name = nome
        state = root / ".clippia" / "post"
        state.mkdir(parents=True)
        return camp, state

    def _duas(self):
        camp_a, state_a = self._camp("camp-a", "a")
        camp_b, state_b = self._camp("camp-b", "b")
        _job(state_a, "C001", published_at="2026-12-29T10:04:00+00:00",
             submit_at="2026-12-29T10:24:00+00:00")   # due às 10:25, deadline 10:34 (540s)
        _job(state_b, "C001", published_at="2026-12-29T10:00:00+00:00",
             submit_at="2026-12-29T10:20:00+00:00",
             url="https://youtube.com/shorts/BB1234567-_")  # due, deadline 10:30 (300s)
        resolvidas = [("camp-a", camp_a, state_a, {}), ("camp-b", camp_b, state_b, {})]
        return camp_a, state_a, camp_b, state_b, (lambda: (list(resolvidas), []))

    def _json_bytes(self):
        return {str(p): p.read_bytes() for p in sorted(self.tmp.rglob("*.json"))
                if p.is_file() and ".clippia" in str(p)}

    def test_all_list_only_agrega_duas_zero_escrita_uma_ultima_linha(self):
        _ca, _sa, _cb, _sb, resolver = self._duas()
        antes = self._json_bytes()
        chamadas = []
        fake = lambda *a: chamadas.append(a) or {"ok": True, "evidencia": "x"}  # noqa: E731
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            dados = SQ.cmd_submit_queue(
                self._args("2026-12-29T10:25:00+00:00"), submit_fn=fake,
                resolver_todas=resolver)
        self.assertEqual(len(dados["fila"]), 2)
        self.assertEqual({c["campanha"] for c in dados["campanhas"]},
                         {"camp-a", "camp-b"})
        self.assertEqual(chamadas, [])
        self.assertEqual(self._json_bytes(), antes)
        self.assertIn("TODAS", out.getvalue())
        self.assertEqual(out.getvalue().count("proximo passo:"), 1)

    def test_all_submit_ordena_por_deadline_e_submete_as_duas(self):
        camp_a, state_a, camp_b, state_b, resolver = self._duas()
        chamadas = []

        def fake(clip, platform, url, evidencia):
            chamadas.append(url)
            return {"ok": True, "evidencia": "Clipe enviado",
                    "submission_id": f"sid-{len(chamadas)}"}

        dados = SQ.cmd_submit_queue(
            self._args("2026-12-29T10:25:00+00:00", submit=True),
            submit_fn=fake, resolver_todas=resolver)
        # deadline menor primeiro: B (restam 300s) antes de A (540s)
        self.assertEqual(chamadas[0], "https://youtube.com/shorts/BB1234567-_")
        self.assertEqual(chamadas[1], URL)
        self.assertTrue(PJ.phase_done(PJ.load_job(state_a, "C001"), "youtube", "submit"))
        self.assertTrue(PJ.phase_done(PJ.load_job(state_b, "C001"), "youtube", "submit"))
        self.assertEqual([e["resultado"] for e in dados["fila"]].count("done"), 2)

    def test_all_submit_idle_so_scheduled_zero_chamadas_zero_escrita(self):
        camp_a, state_a = self._camp("camp-a", "a2")
        camp_b, state_b = self._camp("camp-b", "b2")
        for state in (state_a, state_b):
            _job(state, "C001", published_at="2026-12-29T10:10:00+00:00",
                 submit_at="2026-12-29T10:30:00+00:00")  # scheduled às 10:25
        resolver = lambda: ([("camp-a", camp_a, state_a, {}),  # noqa: E731
                             ("camp-b", camp_b, state_b, {})], [])
        antes = self._json_bytes()
        chamadas = []
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            dados = SQ.cmd_submit_queue(
                self._args("2026-12-29T10:25:00+00:00", submit=True),
                submit_fn=lambda *a: chamadas.append(a) or {"ok": True, "evidencia": "x"},
                resolver_todas=resolver)
        self.assertEqual(chamadas, [])
        self.assertEqual(self._json_bytes(), antes)  # idle nem abre lock/loop
        self.assertNotIn("done", [e["resultado"] for e in dados["fila"]])
        self.assertIn("aguarde até 2026-12-29T10:30:00+00:00", out.getvalue())

    def test_all_isolamento_destino_uma_campanha_outra_submete(self):
        camp_a, state_a, camp_b, state_b, resolver = self._duas()

        def fake(clip, platform, url, evidencia):
            if url == URL:
                raise SystemExit("destino_desconhecido: boom camp-a")
            return {"ok": True, "evidencia": "Clipe enviado", "submission_id": "sid-b"}

        with contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as cm:
                SQ.cmd_submit_queue(
                    self._args("2026-12-29T10:25:00+00:00", submit=True),
                    submit_fn=fake, resolver_todas=resolver)
        self.assertIn("camp-a", str(cm.exception))
        self.assertFalse(PJ.phase_done(PJ.load_job(state_a, "C001"), "youtube", "submit"))
        self.assertTrue(PJ.phase_done(PJ.load_job(state_b, "C001"), "youtube", "submit"))
        por_camp = {e["campanha"]: e for e in cm.exception.dados["fila"]}
        self.assertEqual(por_camp["camp-b"]["resultado"], "done")

    def test_all_conflito_e_sem_alvo_nomeados(self):
        with self.assertRaises(SystemExit) as cm:
            SQ.cmd_submit_queue(self._args("2026-12-29T10:25:00+00:00",
                                           campaign="kazlic", all_campaigns=True))
        self.assertIn("mutuamente exclusivos", str(cm.exception))
        with self.assertRaises(SystemExit) as cm:
            SQ.cmd_submit_queue(self._args("2026-12-29T10:25:00+00:00",
                                           campaign="", all_campaigns=False))
        self.assertIn("--campaign obrigatório", str(cm.exception))

    def test_all_dedup_alias_mesma_raiz_uma_vez(self):
        camp_a, state_a = self._camp("camp-a", "a3")
        _job(state_a, "C001")
        resolver = lambda: ([("alias-1", camp_a, state_a, {}),  # noqa: E731
                             ("alias-2", camp_a, state_a, {})], [])
        chamadas = []
        dados = SQ.cmd_submit_queue(
            self._args("2026-12-29T10:25:00+00:00", submit=True),
            submit_fn=lambda *a: chamadas.append(a) or {"ok": True, "evidencia": "x"},
            resolver_todas=resolver)
        self.assertEqual(len(chamadas), 1)
        self.assertEqual(len(dados["campanhas"]), 1)


class TestCrBrowserPerfil(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.state_dir = self.tmp / "post"
        self.state_dir.mkdir(parents=True)
        self.camp = _Campanha(self.tmp)

    def _args_real(self, browser_id=""):
        return argparse.Namespace(browser="auto", cr_profile="", headless=False,
                                  cr_cdp_url="", browser_id=browser_id)

    def _patches(self, capturado):
        from unittest.mock import patch

        def fake_factory(**kw):
            capturado.append(kw)
            return (lambda: None, "extension")

        def fake_submeter(cid, itens, **kw):
            return {"resultados": [{"plataforma": "youtube", "url": URL, "ok": True,
                                     "evidencia": "Clipe enviado",
                                     "submission_id": "sid-1"}]}

        return [
            patch("factories.campaign.contentrewards.destino_submissao",
                  return_value={"campaign_id": "cid-1", "tipo": "cr"}),
            patch("factories.campaign.contentrewards.perfil_padrao",
                  return_value=self.tmp),
            patch("factories.campaign.contentrewards.submeter",
                  side_effect=fake_submeter),
            patch("factories.campaign.crsubmit.criar_sessao_factory",
                  side_effect=fake_factory),
        ]

    def test_perfil_cr_browser_vira_browser_id_da_sessao(self):
        capturado = []
        patches = self._patches(capturado)
        for p in patches:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in patches])
        res = SQ._submeter_real(self._args_real(), self.camp, self.state_dir,
                                "C001", "youtube", URL,
                                perfil={"cr_browser": "perfil-b"})
        self.assertTrue(res["ok"])
        self.assertEqual(capturado[0]["browser_id"], "perfil-b")

    def test_browser_id_cli_divergente_do_perfil_bloqueia_nomeado(self):
        capturado = []
        patches = self._patches(capturado)
        for p in patches:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in patches])
        with self.assertRaises(SystemExit) as cm:
            SQ._submeter_real(self._args_real(browser_id="perfil-outro"), self.camp,
                              self.state_dir, "C001", "youtube", URL,
                              perfil={"cr_browser": "perfil-b"})
        self.assertIn("browser_divergente", str(cm.exception))
        self.assertEqual(capturado, [])  # nenhuma sessão criada


if __name__ == "__main__":
    unittest.main()
