"""`clippia post` (máquina de estados browse da marca): assert de perfil, bloqueio
TikTok, relógio de 30min por plataforma, idempotência e dry-run sem efeitos.
Nenhum teste posta nem abre navegador: o status do browse é fake injetado."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.paths import Campaign  # noqa: E402
from factories.campaign import postflow as PF  # noqa: E402

PERFIL_KAZLIC = {
    "browser": "edge-this-computer",
    "cr_browser": "personal",
    "platforms": ["youtube", "instagram", "x"],
    "tiktok_exists": False,
    "handles": {
        "youtube": "@KazliccMindset",
        "instagram": "@kazliccmindset",
        "x": "@KazliccMindset",
        "tiktok": "@kazliccmindset",
    },
    "caption_requires": ["Kazlic", "#Kazlic"],
    "postiz": {"enabled": False, "api_key_env": "", "url_env": ""},
}

STATUS_SO_PERSONAL = {
    "connected": True,
    "extension": {"browsers": [
        {"id": "personal", "name": "Personal", "default": True, "connected": True},
    ]},
}
STATUS_AMBOS = {
    "connected": True,
    "extension": {"browsers": [
        {"id": "personal", "name": "Personal", "default": True, "connected": True},
        {"id": "edge-this-computer", "name": "Edge on this computer", "connected": True},
    ]},
}

T0 = "2026-12-29T20:00:00+00:00"
URL_YT = "https://www.youtube.com/shorts/abc123XYZ9"
URL_IG = "https://www.instagram.com/reel/Cxyz123/"


def status_fake(dados):
    return lambda: dados


class BasePostflow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name) / "entertainment" / "kazlic" / "kazlic"
        self.pasta = root / "cortes" / "002 Teste"
        self.pasta.mkdir(parents=True)
        (self.pasta / "C2.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42")
        (root / ".clippia").mkdir(parents=True)
        (root / ".clippia" / "campanha.json").write_text(json.dumps({"nome": "kazlic"}), encoding="utf-8")
        self.c = Campaign(root)
        self._status_fn, PF.BROWSE_STATUS_FN = PF.BROWSE_STATUS_FN, status_fake(STATUS_AMBOS)
        self._resolver, PF.resolver_perfil = PF.resolver_perfil, lambda a, c: dict(PERFIL_KAZLIC)
        self.addCleanup(self._restaura)

    def _restaura(self):
        PF.BROWSE_STATUS_FN = self._status_fn
        PF.resolver_perfil = self._resolver

    def args(self, **kw):
        base = dict(campaign="kazlic", clip="C02", episode="", platforms="", mp4="",
                    caption="", title="", dry_run=False, init=False, status=False,
                    next=False, check_profiles=False, mark_uploaded="", mark_submitted="",
                    record_failure="", mark_blocked="", platform="", url="", reason="",
                    evidence="", kind="", at="", ignore_preflight=False, por="")
        return Namespace(**{**base, **kw})

    def estado_path(self):
        return PF.caminho_estado(self.c.interno, "C002")


class TestAssertPerfil(BasePostflow):
    def test_so_personal_conectado_bloqueia_postagem_mesmo_sendo_default(self):
        bloqueios = PF.assert_perfis(STATUS_SO_PERSONAL, PERFIL_KAZLIC)
        self.assertEqual(len(bloqueios), 1)
        b = bloqueios[0]
        self.assertEqual(b["perfil"], "postagem")
        self.assertEqual(b["browser_id"], "edge-this-computer")
        self.assertIn("personal", b["conectados"])  # default NÃO conta como perfil kazlic
        self.assertIn("handoff", b["acao"].lower())

    def test_ambos_conectados_sem_bloqueio(self):
        self.assertEqual(PF.assert_perfis(STATUS_AMBOS, PERFIL_KAZLIC), [])

    def test_cr_desconectado_bloqueia_o_submit(self):
        so_kazlic = {"extension": {"browsers": [
            {"id": "edge-this-computer", "connected": True}]}}
        bloqueios = PF.assert_perfis(so_kazlic, PERFIL_KAZLIC)
        self.assertEqual([b["perfil"] for b in bloqueios], ["cr"])

    def test_check_profiles_exit_nao_zero_quando_perfil_errado(self):
        PF.BROWSE_STATUS_FN = status_fake(STATUS_SO_PERSONAL)
        with contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as cm:
                PF.cmd_post(self.args(check_profiles=True), campanha=self.c)
        self.assertNotEqual(cm.exception.code, 0)
        self.assertIn("edge-this-computer", str(cm.exception))

    def test_check_profiles_ok_nao_escreve_estado(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            dados = PF.cmd_post(self.args(check_profiles=True), campanha=self.c)
        self.assertTrue(dados["perfis_ok"])
        self.assertFalse(self.estado_path().exists())


class TestFilaEIdempotencia(BasePostflow):
    def test_fila_ordem_yt_ig_x_e_tiktok_fora_sem_conta(self):
        fila = PF.montar_fila(PERFIL_KAZLIC)
        self.assertEqual([s["plataforma"] for s in fila], ["youtube", "instagram", "x"])
        for s in fila:
            self.assertEqual(s["browser_postagem"], "edge-this-computer")
            self.assertEqual(s["browser_cr"], "personal")
            self.assertEqual(s["acao"], "postar")

    def test_tiktok_entra_na_fila_so_com_conta_existente(self):
        perfil = {**PERFIL_KAZLIC, "tiktok_exists": True}
        fila = PF.montar_fila(perfil)
        self.assertEqual([s["plataforma"] for s in fila], ["youtube", "instagram", "x", "tiktok"])

    def test_uploaded_vira_submeter_cr_e_segunda_execucao_nao_reposta(self):
        est = PF.estado_novo("C002", ["youtube", "instagram", "x"])
        r = PF.aplicar_uploaded(est, "youtube", URL_YT, T0, handle="@KazliccMindset")
        self.assertEqual(r["acao"], "uploaded")
        fila = PF.montar_fila(PERFIL_KAZLIC, est)
        yt = fila[0]
        self.assertEqual(yt["acao"], "submeter_cr")  # retomada NÃO reposta: próximo é CR
        self.assertEqual(yt["url"], URL_YT)
        # repetir o mesmo upload registrado = no-op idempotente
        r2 = PF.aplicar_uploaded(est, "youtube", URL_YT, T0, handle="@KazliccMindset")
        self.assertEqual(r2["acao"], "ja_registrado")
        self.assertEqual(est["plataformas"]["youtube"]["uploaded_at"], T0)
        # URL nova na mesma plataforma = erro nomeado (nunca reposta em silêncio)
        with self.assertRaises(ValueError) as cm:
            PF.aplicar_uploaded(est, "youtube", "https://www.youtube.com/shorts/outro99", T0)
        self.assertIn("ja_postado", str(cm.exception))

    def test_submitted_sai_da_fila(self):
        est = PF.estado_novo("C002", ["youtube", "instagram", "x"])
        PF.aplicar_uploaded(est, "youtube", URL_YT, T0)
        PF.aplicar_submitted(est, "youtube", "2026-12-29T20:10:00+00:00", evidencia="Clipe enviado")
        fila = PF.montar_fila(PERFIL_KAZLIC, est)
        self.assertEqual(fila[0]["acao"], "pular_ja_submetido")

    def test_url_invalida_rejeitada(self):
        est = PF.estado_novo("C002", ["youtube", "instagram", "x"])
        for pl, url in [("youtube", "https://studio.youtube.com/upload"),
                        ("instagram", "https://www.instagram.com/accounts/edit/"),
                        ("x", "https://x.com/home"),
                        ("youtube", "")]:
            with self.assertRaises(ValueError):
                PF.aplicar_uploaded(est, pl, url, T0)
        self.assertFalse(PF.validar_url_publica("x", "https://x.com/outro/status/123", handle="@KazliccMindset"))
        self.assertTrue(PF.validar_url_publica("x", "https://x.com/KazliccMindset/status/123", handle="@KazliccMindset"))

    def test_url_facebook_reel_e_watch_validas_lixo_rejeitado(self):
        for url in ("https://www.facebook.com/reel/123456789012345/",
                    "https://facebook.com/reel/1783176099447233",
                    "https://www.facebook.com/watch?v=123456789012345",
                    "https://facebook.com/watch?v=987654321&ref=share"):
            self.assertTrue(PF.validar_url_publica("facebook", url), url)
        for url in ("https://www.facebook.com/",
                    "https://www.facebook.com/home",
                    "https://www.facebook.com/reel/",
                    "https://www.facebook.com/profile.php?id=123",
                    "https://www.facebook.com/watch",
                    "https://www.youtube.com/shorts/abc123XYZ9",
                    ""):
            self.assertFalse(PF.validar_url_publica("facebook", url), url)
        # aceita nos comandos, mas FORA da fila paga por padrão.
        self.assertNotIn("facebook", PF.ORDEM_PLATAFORMAS)
        est = PF.estado_novo("C002", ["facebook"])
        PF.aplicar_uploaded(est, "facebook",
                            "https://www.facebook.com/reel/123456789012345/", T0)
        est2 = PF.estado_novo("C002", ["facebook"])
        with self.assertRaises(ValueError) as cm:
            PF.aplicar_uploaded(est2, "facebook",
                                "https://www.facebook.com/home", T0)
        self.assertIn("url_publica_invalida:facebook", str(cm.exception))


class TestRelogio30Min(BasePostflow):
    def test_deadline_e_dentro_da_janela(self):
        self.assertEqual(PF.deadline_de(T0), "2026-12-29T20:30:00+00:00")
        self.assertTrue(PF.dentro_janela(T0, "2026-12-29T20:29:59+00:00"))
        self.assertTrue(PF.dentro_janela(T0, "2026-12-29T20:30:00+00:00"))
        self.assertFalse(PF.dentro_janela(T0, "2026-12-29T20:30:01+00:00"))

    def test_submit_dentro_marca_dentro_e_fora_marca_atrasado(self):
        est = PF.estado_novo("C002", ["youtube", "instagram", "x"])
        PF.aplicar_uploaded(est, "youtube", URL_YT, T0)
        PF.aplicar_uploaded(est, "instagram", URL_IG, T0)
        dentro = PF.aplicar_submitted(est, "youtube", "2026-12-29T20:10:00+00:00", evidencia="Clipe enviado")
        self.assertTrue(dentro["dentro_janela"])
        self.assertFalse(dentro["submit_atrasado"])
        fora = PF.aplicar_submitted(est, "instagram", "2026-12-29T20:45:00+00:00", evidencia="Clipe enviado")
        self.assertFalse(fora["dentro_janela"])
        self.assertTrue(fora["submit_atrasado"])

    def test_submit_exige_url_viva_e_evidencia(self):
        est = PF.estado_novo("C002", ["youtube", "instagram", "x"])
        with self.assertRaises(ValueError):
            PF.aplicar_submitted(est, "youtube", T0, evidencia="Clipe enviado")  # sem URL
        PF.aplicar_uploaded(est, "youtube", URL_YT, T0)
        with self.assertRaises(ValueError):
            PF.aplicar_submitted(est, "youtube", T0, evidencia="")  # nunca assumir sucesso


class TestBloqueioTikTok(BasePostflow):
    def test_verificacao_repetida_bloqueia_na_terceira_e_segue_as_outras(self):
        perfil = {**PERFIL_KAZLIC, "tiktok_exists": True}
        est = PF.estado_novo("C002", ["youtube", "instagram", "x", "tiktok"])
        for i in (1, 2):
            r = PF.aplicar_falha(est, "tiktok", "codigo expirado", kind="verificacao_email", em_iso=T0)
            self.assertEqual(r["status"], "pending")
            self.assertEqual(r["verificacao_falhas"], i)
        r = PF.aplicar_falha(est, "tiktok", "codigo expirado", kind="verificacao_email", em_iso=T0)
        self.assertEqual(r["status"], "blocked")
        self.assertIn("verificacao", est["plataformas"]["tiktok"]["bloqueado_motivo"])
        fila = PF.montar_fila(perfil, est)
        tk = [s for s in fila if s["plataforma"] == "tiktok"][0]
        self.assertEqual(tk["acao"], "bloqueado")
        self.assertEqual(fila[0]["acao"], "postar")  # outras plataformas seguem


class TestDryRunSemEfeitos(BasePostflow):
    def test_dry_run_imprime_plano_e_nao_escreve_nada(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            dados = PF.cmd_post(self.args(dry_run=True, caption="Kazlic humbled them in 10 seconds #Kazlic"), campanha=self.c)
        txt = out.getvalue()
        self.assertLess(txt.index("youtube"), txt.index("instagram"))
        # token discriminante da plataforma x: "x" sozinho casaria o sufixo
        # aleatório do caminho temp do mp4 (flake pré-existente)
        self.assertLess(txt.index("instagram"), txt.index("\n  x:"))
        self.assertIn("@KazliccMindset", txt)
        self.assertIn("@kazliccmindset", txt)
        self.assertIn("#Kazlic", txt)
        self.assertIn(str(self.pasta / "C2.mp4"), txt)
        self.assertIn("edge-this-computer", txt)
        self.assertIn("personal", txt)
        self.assertNotIn("tiktok", [p.lower() for p in dados["fila"]])
        self.assertFalse(self.estado_path().exists())  # dry-run sem efeitos

    def test_init_persiste_e_retomada_preserva_urls(self):
        with contextlib.redirect_stdout(io.StringIO()):
            PF.cmd_post(self.args(init=True, caption="Kazlic humbled them #Kazlic"), campanha=self.c)
        self.assertTrue(self.estado_path().exists())
        # marca via CLI de verdade:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            PF.cmd_post(self.args(mark_uploaded="youtube", platform="youtube", url=URL_YT, at=T0,
                                  caption="Kazlic humbled them #Kazlic"), campanha=self.c)
        self.assertIn("deadline", out.getvalue().lower())
        # init de novo (retomada) NÃO apaga o que já foi postado
        with contextlib.redirect_stdout(io.StringIO()):
            PF.cmd_post(self.args(init=True, caption="Kazlic humbled them #Kazlic"), campanha=self.c)
        est = PF.carregar_estado(self.estado_path())
        self.assertEqual(est["plataformas"]["youtube"]["url"], URL_YT)
        self.assertEqual(est["plataformas"]["youtube"]["status"], "uploaded")
        # e a fila de retomada manda submeter no CR, não repostar
        out2 = io.StringIO()
        with contextlib.redirect_stdout(out2):
            dados = PF.cmd_post(self.args(next=True, caption="Kazlic humbled them #Kazlic"), campanha=self.c)
        self.assertEqual(dados["proximo_passo_plataforma"], "youtube")
        self.assertEqual(dados["proxima_acao"], "submeter_cr")


class TestPortas(BasePostflow):
    def test_legenda_sem_kazlic_ou_hashtag_bloqueia_init(self):
        for caption in ("humbled them in 10 seconds #Kazlic", "Kazlic humbled them"):
            with contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit) as cm:
                    PF.cmd_post(self.args(init=True, caption=caption), campanha=self.c)
            self.assertIn("caption_requires", str(cm.exception))
            self.assertFalse(self.estado_path().exists())

    def test_preflight_com_erro_bloqueia_init_e_aceite_fica_registrado(self):
        vdir = self.pasta / "_fontes" / "a"
        vdir.mkdir(parents=True)
        (vdir / "preflight.md").write_text("# preflight\n\n- **ERRO** pronome_sem_referente: he\n", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as cm:
                PF.cmd_post(self.args(init=True, caption="Kazlic humbled them #Kazlic"), campanha=self.c)
        self.assertIn("preflight", str(cm.exception).lower())
        self.assertFalse(self.estado_path().exists())
        # aceite explícito = flag + registro no estado
        with contextlib.redirect_stdout(io.StringIO()):
            PF.cmd_post(self.args(init=True, caption="Kazlic humbled them #Kazlic",
                                  ignore_preflight=True, por="usuario"), campanha=self.c)
        est = PF.carregar_estado(self.estado_path())
        self.assertEqual(est["preflight_ignorado"]["por"], "usuario")
        self.assertIn("pronome_sem_referente", est["preflight_ignorado"]["erros"][0])

    def test_acoes_mutuamente_exclusivas(self):
        with contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit):
                PF.cmd_post(self.args(dry_run=True, init=True, caption="Kazlic x #Kazlic"), campanha=self.c)


# --- Task 2 (nextstep nas bordas): modos terminam com `proximo passo:` + erros nomeados
class TestUltimaLinhaModos(BasePostflow):
    @staticmethod
    def _ultima(txt):
        return [l for l in txt.splitlines() if l.strip()][-1]

    def _init(self):
        with contextlib.redirect_stdout(io.StringIO()):
            PF.cmd_post(self.args(init=True, caption="Kazlic humbled them #Kazlic"), campanha=self.c)

    def test_status_termina_com_proximo_passo(self):
        self._init()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            dados = PF.cmd_post(self.args(status=True, caption="Kazlic humbled them #Kazlic"), campanha=self.c)
        ultima = self._ultima(out.getvalue())
        self.assertTrue(ultima.startswith("proximo passo: "), ultima)
        self.assertIn("--mark-uploaded youtube" if "--mark-uploaded" in ultima
                      else "proximo passo", ultima)
        self.assertEqual(dados["proximo_passo"], ultima[len("proximo passo: "):])

    def test_mark_uploaded_termina_com_proximo_passo(self):
        self._init()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            PF.cmd_post(self.args(mark_uploaded="youtube", platform="youtube", url=URL_YT, at=T0,
                                  caption="Kazlic humbled them #Kazlic"), campanha=self.c)
        ultima = self._ultima(out.getvalue())
        self.assertTrue(ultima.startswith("proximo passo: "), ultima)
        self.assertIn("--mark-submitted youtube", ultima)

    def test_check_profiles_ok_termina_com_proximo_passo(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            PF.cmd_post(self.args(check_profiles=True), campanha=self.c)
        ultima = self._ultima(out.getvalue())
        self.assertTrue(ultima.startswith("proximo passo: "), ultima)
        self.assertIn("--dry-run", ultima)

    def test_platforms_invalida_imprime_erro_nomeado_com_rode(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit):
                PF.cmd_post(self.args(platforms="facebook"), campanha=self.c)
        txt = out.getvalue()
        self.assertIn("ERRO plataforma_invalida:", txt)
        self.assertIn("rode:", txt)
        self.assertIn("--platforms youtube", txt)

    def test_mark_plataforma_invalida_imprime_erro_nomeado_com_rode(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit):
                PF.cmd_post(self.args(mark_uploaded="facebook", platform="facebook", url=URL_YT, at=T0),
                            campanha=self.c)
        txt = out.getvalue()
        self.assertIn("ERRO plataforma_invalida:", txt)
        self.assertIn("rode:", txt)


class TestSettingsLoader(unittest.TestCase):
    def test_loader_valida_e_normaliza(self):
        from core.settings import _posting_profiles_campanhas
        out = _posting_profiles_campanhas({"posting_profiles": {"kazlic": {
            "browser": "edge-this-computer", "cr_browser": "personal",
            "platforms": ["YouTube", "instagram", "x", "youtube"],
            "tiktok_exists": False,
            "handles": {"youtube": "@KazliccMindset"},
            "caption_requires": ["Kazlic", "#Kazlic"],
            "postiz": {"enabled": False, "api_key_env": "POSTIZ_API_KEY_KAZLIC"},
        }}})
        p = out["kazlic"]
        self.assertEqual(p["browser"], "edge-this-computer")
        self.assertEqual(p["platforms"], ["youtube", "instagram", "x"])
        self.assertFalse(p["postiz"]["enabled"])
        self.assertEqual(p["postiz"]["api_key_env"], "POSTIZ_API_KEY_KAZLIC")

    def test_loader_rejeita_campo_desconhecido_e_browser_ausente(self):
        from core.settings import _posting_profiles_campanhas
        with self.assertRaises(SystemExit):
            _posting_profiles_campanhas({"posting_profiles": {"k": {
                "browser": "b1", "cr_browser": "personal", "surpresa": 1}}})
        with self.assertRaises(SystemExit):
            _posting_profiles_campanhas({"posting_profiles": {"k": {"cr_browser": "personal"}}})

    def test_perfil_kazlic_nos_settings_reais(self):
        from core.settings import posting_profile
        p = posting_profile("kazlic")
        self.assertEqual(p.get("browser"), "clippia-kazlic-gmail-com")
        self.assertEqual(p.get("cr_browser"), "personal")
        self.assertEqual(p.get("handles", {}).get("instagram"), "@kazliccmindset")
        self.assertTrue(p.get("tiktok_exists"))
        self.assertEqual(p.get("handles", {}).get("tiktok"), "@kazliccmindset")
        self.assertFalse(p.get("postiz", {}).get("enabled", True))


if __name__ == "__main__":
    unittest.main()
