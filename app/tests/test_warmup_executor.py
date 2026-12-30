"""F2 warmup executor: fake sessions, zero browser real, zero ação real.

Cobre: confirm divergente (0 sessões), identidade em 4 abas, paralelismo
4 abas + caps, já-curtido/seguindo e estado desconhecido (nunca clique cego),
fatal mid-run com log parcial, comment F2b pulado sem digitar, dia de
descanso, fechamento de sessões, plataforma sem adaptador, reparo de lanes
e unidade do TikTokAdapter com fake despachado por marcadores JS.
"""
from __future__ import annotations

import io
import json
import re
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.campaign.warmup import (  # noqa: E402
    TikTokAdapter,
    WarmupExecError,
    avancar_todas,
    executar_warmup,
)
from scraper.config import (  # noqa: E402
    ScraperConfig,
    WarmupAlvo,
    WarmupConfig,
    WarmupConta,
    WarmupTetos,
)
from scraper.warmup.models import PLAN_SCHEMA  # noqa: E402
from scraper.warmup.state import WarmupState  # noqa: E402

CONTA = "kazlic-tiktok"
BROWSER_DECLARADO = "browser-kazlic"
ESPERADO = "@kazliccmindset"
DATA = "2026-12-31"
AGORA = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)
PASSIVAS = {"open_feed", "watch", "scroll", "view_profile", "pause"}
ATIVAS = {"like", "follow", "comment"}


def relogio_fixo():
    return AGORA


class GravadorSleep:
    """Dormir injetável: registra durações, nunca dorme de verdade."""

    def __init__(self):
        self.chamadas: list[float] = []
        self._lock = threading.Lock()

    def __call__(self, segundos):
        with self._lock:
            self.chamadas.append(float(segundos))


class FakeSession:
    """Sessão fake do broadcast bridge: grava tudo, despacha avaliar por marcador."""

    def __init__(self, *, grupo="", browser_id="", identidade="kazliccmindset",
                 login=False, bloqueado=False, like_state=False, follow_state=False,
                 video_url="", barrier=None, bloquear_apos_like=False,
                 browser_id_visivel=None, barreira_no_scroll=False):
        self.grupo = grupo
        self.browser_id = browser_id_visivel if browser_id_visivel is not None else browser_id
        self.identidade = identidade
        self.login = login
        self.bloqueado = bloqueado
        self.bloquear_apos_like = bloquear_apos_like
        self.like_state = like_state
        self.follow_state = follow_state
        self.video_url = video_url
        self.barrier = barrier
        self.barreira_no_scroll = barreira_no_scroll
        self.url_atual = ""
        self.fechada = False
        self.navegadas: list[str] = []
        self.avaliadas: list[str] = []
        self.clicks: list[str] = []
        self.types: list[str] = []
        self.fills: list[str] = []
        self.presses: list[str] = []
        self.threads: set[int] = set()
        self._lock = threading.Lock()

    def _notar_thread(self):
        with self._lock:
            self.threads.add(threading.get_ident())

    def _barreira_navegar(self, url):
        if self.barrier is None:
            return
        if "/tiktokstudio/content" in url:
            try:
                self.barrier.wait(timeout=5)
            except threading.BrokenBarrierError:
                pass

    def navegar(self, url, timeout_s=30.0):
        self._notar_thread()
        self.url_atual = str(url)
        self.navegadas.append(str(url))
        self._barreira_navegar(str(url))

    def href(self):
        return self.url_atual

    def avaliar(self, expr, timeout=60.0):
        self._notar_thread()
        e = str(expr or "")
        self.avaliadas.append(e)
        if ":conta" in e:
            return self.identidade
        if "warmup-tiktok:bloqueio" in e:
            return self.bloqueado
        if ":login" in e:
            return {"login": self.login, "href": self.url_atual}
        if "warmup-tiktok:scroll" in e:
            if self.barrier is not None and self.barreira_no_scroll:
                try:
                    self.barrier.wait(timeout=5)
                except threading.BrokenBarrierError:
                    pass
            return True
        if "warmup-tiktok:pause" in e:
            return True
        if "primeiro-video" in e:
            return self.video_url
        if "like-state" in e:
            return self.like_state
        if "like-click" in e:
            if self.like_state is False:
                self.like_state = True
                return True
            return self.like_state is True
        return None

    def snapshot(self, find="", timeout=30.0, **kw):
        self._notar_thread()
        linhas = []
        if self.like_state is True:
            linhas.append('- button "Curtido" [ref=e-like]')
        elif self.like_state is False:
            linhas.append('- button "Curtir" [ref=e-like]')
        if self.follow_state is True:
            linhas.append('- button "Seguindo" [ref=e-follow]')
        elif self.follow_state is False:
            linhas.append('- button "Seguir" [ref=e-follow]')
        if not linhas:
            linhas.append('- generic "feed"')
        return "\n".join(linhas)

    def click(self, ref=None, selector=None, **kw):
        self._notar_thread()
        alvo = str(ref or selector or "")
        self.clicks.append(alvo)
        if ref == "e-like":
            self.like_state = True
            if self.bloquear_apos_like:
                self.bloqueado = True
        elif ref == "e-follow":
            self.follow_state = True
        return {"clicked": True}

    def fill(self, ref=None, selector=None, value="", **kw):
        self.fills.append(str(value))
        return {"filled": 1}

    def type(self, ref=None, selector=None, text="", **kw):
        self.types.append(str(text))
        return {"typed": len(str(text))}

    def press(self, key="Escape", **kw):
        self.presses.append(str(key))

    def fechar(self):
        self.fechada = True


class FabricaFake:
    """sessao_factory registrador: captura grupo/browser_id de cada chamada."""

    def __init__(self, configurador=None, **kw_padrao):
        self.configurador = configurador
        self.kw_padrao = kw_padrao
        self.chamadas: list[dict] = []
        self.sessoes: list[FakeSession] = []
        self._lock = threading.Lock()

    def __call__(self, *, grupo="", browser_id=""):
        with self._lock:
            idx = len(self.chamadas)
            self.chamadas.append({"grupo": grupo, "browser_id": browser_id})
        kw = dict(self.kw_padrao)
        if self.configurador is not None:
            extra = self.configurador(idx)
            if extra:
                kw.update(extra)
        sessao = FakeSession(grupo=grupo, browser_id=browser_id, **kw)
        with self._lock:
            self.sessoes.append(sessao)
        return sessao

    @property
    def total_clicks(self):
        return sum(len(s.clicks) for s in self.sessoes)

    @property
    def total_types(self):
        return sum(len(s.types) for s in self.sessoes)


def config_warmup(*, plataforma="tiktok", max_like=1, max_follow=1,
                  browser=BROWSER_DECLARADO, esperado=ESPERADO,
                  allowlist=("@A", "@B", "@C", "@D", "@E")) -> ScraperConfig:
    conta = WarmupConta(
        plataforma=plataforma,
        browser=browser,
        username_esperado=esperado,
        enabled=True,
        allowlist=tuple(
            WarmupAlvo(handle=h, url=f"https://www.tiktok.com/{h}") for h in allowlist
        ),
    )
    return ScraperConfig(warmup=WarmupConfig(
        enabled=True,
        tetos_globais=WarmupTetos(max_like_sessao=max_like, max_follow_sessao=max_follow),
        contas={CONTA: conta},
    ))


def acao(tipo, alvo="feed", dwell=5, gap=0):
    return {"tipo": tipo, "alvo": alvo, "dwell_s": dwell, "gap_s": gap}


def plano_manual(acoes, *, dia_de_descanso=False, plataforma="tiktok", conta=CONTA):
    return {
        "schema": PLAN_SCHEMA,
        "conta": conta,
        "plataforma": plataforma,
        "data": DATA,
        "seed": f"{DATA}:{conta}",
        "passivo_pct": 80,
        "dia_de_descanso": dia_de_descanso,
        "acoes": list(acoes),
        "contadores": {
            "passivas": sum(1 for a in acoes if a["tipo"] in PASSIVAS),
            "ativas": sum(1 for a in acoes if a["tipo"] in ATIVAS),
        },
    }


def plano_padrao():
    return plano_manual([
        acao("open_feed", dwell=3, gap=0),
        acao("watch", dwell=10, gap=2),
        acao("scroll", dwell=4, gap=1),
        acao("like", "@A", dwell=15, gap=3),
        acao("watch", dwell=9, gap=2),
        acao("scroll", dwell=4, gap=1),
        acao("follow", "@B", dwell=15, gap=3),
        acao("scroll", dwell=4, gap=1),
    ])


def records_por(resultado, tipo):
    return [r for r in resultado["acoes"] if r["tipo"] == tipo]


class ExecutorBase(unittest.TestCase):
    def rodar(self, plano, *, abas=1, fabrica=None, config=None, estado=None):
        fabrica = fabrica or FabricaFake()
        estado = estado if estado is not None else WarmupState(conta=CONTA)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        raiz = Path(tmp.name) / "warmup"
        dormir = GravadorSleep()
        resultado = executar_warmup(
            conta_id=CONTA,
            config=config or config_warmup(),
            estado=estado,
            plano=plano,
            warmup_root=raiz,
            abas=abas,
            sessao_factory=fabrica,
            dormir=dormir,
            clock=relogio_fixo,
            run_id="run-teste",
        )
        return resultado, fabrica, estado, raiz, dormir


class ConfirmacaoCliTests(unittest.TestCase):
    def _cfg_yaml(self, tmp: Path) -> Path:
        dados = {"warmup": {
            "enabled": True,
            "passivo_pct": 80,
            "tetos_globais": {"dias_descanso_prob": 0.0},
            "contas": {CONTA: {
                "plataforma": "tiktok",
                "browser": BROWSER_DECLARADO,
                "username_esperado": ESPERADO,
                "enabled": True,
                "allowlist": [{"handle": "@A", "url": "https://www.tiktok.com/@A"}],
            }},
        }}
        caminho = tmp / "scraper.yaml"
        caminho.write_text(yaml.safe_dump(dados), encoding="utf-8")
        return caminho

    def test_sem_confirm_ou_confirm_errado_zero_sessoes(self):
        from factories.scraper.cli import cmd_warmup_plan, cmd_warmup_run

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg = self._cfg_yaml(tmp_path)
            raiz = tmp_path / "warmup"
            # sha válido do plano (só leitura)
            saida = io.StringIO()
            with redirect_stdout(saida):
                cmd_warmup_plan(
                    SimpleNamespace(account=CONTA, date=DATA),
                    config_path=cfg, warmup_root=raiz)
            sha_valido = json.loads(saida.getvalue())["plan_sha1"]
            for confirm, erro_esperado in ((None, "confirmacao_ausente"),
                                            ("0" * 40, "confirmacao_divergente")):
                with self.subTest(confirm=confirm):
                    fabrica = FabricaFake()
                    saida2 = io.StringIO()
                    with redirect_stdout(saida2):
                        with self.assertRaises(SystemExit) as ctx:
                            cmd_warmup_run(
                                SimpleNamespace(account=CONTA, date=DATA,
                                                confirm=confirm, tabs=1),
                                config_path=cfg, warmup_root=raiz,
                                sessao_factory=fabrica,
                                dormir=GravadorSleep(), clock=relogio_fixo)
                    self.assertEqual(ctx.exception.code, 1)
                    self.assertEqual(json.loads(saida2.getvalue())["erro"], erro_esperado)
                    self.assertEqual(fabrica.chamadas, [])
            # confirm certo executa e devolve o dict do run
            fabrica = FabricaFake()
            saida3 = io.StringIO()
            with redirect_stdout(saida3):
                resultado = cmd_warmup_run(
                    SimpleNamespace(account=CONTA, date=DATA,
                                    confirm=sha_valido, tabs=1),
                    config_path=cfg, warmup_root=raiz,
                    sessao_factory=fabrica,
                    dormir=GravadorSleep(), clock=relogio_fixo)
            self.assertEqual(resultado["plan_sha1"], sha_valido)
            self.assertIn(resultado["status"], {"ok", "parcial"})
            self.assertEqual(len(fabrica.chamadas), 1)
            self.assertTrue(all(s.fechada for s in fabrica.sessoes))


class SondaIdentidadeTests(ExecutorBase):
    def test_identidade_divergente_ou_vazia_aborta_antes_de_qualquer_clique(self):
        for identidade, erro in (("outraconta", "conta_errada"),
                                 ("", "identidade_nao_exposta:tiktok")):
            with self.subTest(identidade=identidade):
                fabrica = FabricaFake(
                    lambda idx: {"identidade": identidade} if idx == 2 else {})
                resultado, fab, estado, raiz, _ = self.rodar(
                    plano_padrao(), abas=4, fabrica=fabrica)
                self.assertEqual(resultado["status"], "recusado")
                self.assertEqual(resultado["erro"], erro)
                self.assertEqual(fab.total_clicks, 0)
                self.assertEqual(fab.total_types, 0)
                self.assertEqual(len(fab.chamadas), 4)
                self.assertTrue(all(s.fechada for s in fab.sessoes))
                self.assertEqual(estado.sessoes_por_dia, {})
                log = json.loads(
                    (raiz / CONTA / "runs" / "run-teste.json").read_text(encoding="utf-8"))
                self.assertEqual((log["status"], log["erro"]), ("recusado", erro))

    def test_browser_visivel_divergente_aborta(self):
        fabrica = FabricaFake(browser_id_visivel="browser-de-outra-conta")
        resultado, fab, estado, _, _ = self.rodar(plano_padrao(), abas=1, fabrica=fabrica)
        self.assertEqual((resultado["status"], resultado["erro"]),
                         ("recusado", "browser_errado"))
        self.assertEqual(fab.total_clicks, 0)
        self.assertTrue(all(s.fechada for s in fab.sessoes))


class ParalelismoTests(ExecutorBase):
    def test_quatro_abas_paralelas_caps_e_alvo_unico(self):
        barreira = threading.Barrier(4)
        fabrica = FabricaFake(barrier=barreira)
        resultado, fab, estado, raiz, dormir = self.rodar(
            plano_padrao(), abas=4, fabrica=fabrica)
        self.assertFalse(barreira.broken)
        self.assertEqual(len(fab.chamadas), 4)
        self.assertEqual({c["browser_id"] for c in fab.chamadas}, {BROWSER_DECLARADO})
        grupos = [c["grupo"] for c in fab.chamadas]
        self.assertEqual(len(set(grupos)), 4)
        self.assertTrue(all(g.startswith(f"warmup-{CONTA}-run-teste-") for g in grupos))
        threads = set()
        for s in fab.sessoes:
            threads |= s.threads
        self.assertGreater(len(threads), 1)
        likes_ok = [r for r in records_por(resultado, "like") if r["status"] == "ok"]
        follows_ok = [r for r in records_por(resultado, "follow") if r["status"] == "ok"]
        self.assertEqual(len(likes_ok), 1)
        self.assertEqual(len(follows_ok), 1)
        # Unicidade global vale p/ ativas (passiva "feed" abre por aba, por design).
        chaves_ok = [(r["tipo"], r["alvo"]) for r in resultado["acoes"]
                     if r["status"] == "ok" and r["tipo"] in ATIVAS]
        self.assertEqual(len(chaves_ok), len(set(chaves_ok)))
        self.assertLessEqual(len(likes_ok), 1)
        self.assertTrue(dormir.chamadas)
        self.assertTrue(all(s.fechada for s in fab.sessoes))
        self.assertEqual(estado.sessoes_por_dia.get(DATA), 1)

    def test_avancar_todas_faz_broadcast_paralelo(self):
        barreira = threading.Barrier(4)
        sessoes = [FakeSession(barrier=barreira, barreira_no_scroll=True) for _ in range(4)]
        resultados = avancar_todas(sessoes, TikTokAdapter(dormir=lambda s: None), "feed")
        self.assertEqual(len(resultados), 4)
        self.assertFalse(barreira.broken)
        for s in sessoes:
            self.assertTrue(any("scroll" in e for e in s.avaliadas))


class AcoesAtivasTests(ExecutorBase):
    def test_ja_curtido_e_ja_seguindo_nao_clicam(self):
        fabrica = FabricaFake(like_state=True, follow_state=True)
        resultado, fab, estado, _, _ = self.rodar(plano_padrao(), fabrica=fabrica)
        self.assertEqual(fab.total_clicks, 0)
        like = records_por(resultado, "like")[0]
        follow = records_por(resultado, "follow")[0]
        self.assertEqual((like["status"], like["motivo"]), ("pulado", "ja_curtido"))
        self.assertEqual((follow["status"], follow["motivo"]), ("pulado", "ja_seguindo"))
        self.assertEqual(estado.acoes, {})
        self.assertEqual(estado.sessoes_por_dia.get(DATA), 1)
        self.assertTrue(all(s.fechada for s in fab.sessoes))

    def test_estado_desconhecido_nao_clica(self):
        fabrica = FabricaFake(like_state=None, follow_state=None)
        resultado, fab, estado, _, _ = self.rodar(plano_padrao(), fabrica=fabrica)
        self.assertEqual(fab.total_clicks, 0)
        for tipo in ("like", "follow"):
            rec = records_por(resultado, tipo)[0]
            self.assertEqual((rec["status"], rec["motivo"]),
                             ("pulado", "estado_desconhecido"))
        self.assertEqual(estado.acoes, {})

    def test_like_e_follow_confirmados_atualizam_estado(self):
        fabrica = FabricaFake(like_state=False, follow_state=False)
        resultado, fab, estado, raiz, _ = self.rodar(plano_padrao(), fabrica=fabrica)
        self.assertEqual(resultado["status"], "ok")
        self.assertEqual(estado.acoes["@A|like"]["ultima_vez"], AGORA.isoformat())
        self.assertEqual(estado.acoes["@B|follow"]["ultima_vez"], AGORA.isoformat())
        self.assertIn("@B", estado.seguindo)
        salvo = json.loads((raiz / CONTA / "estado.json").read_text(encoding="utf-8"))
        self.assertEqual(salvo["sessoes_por_dia"][DATA], 1)
        self.assertEqual(salvo["ultima_sessao_at"], AGORA.isoformat())

    def test_alvo_fora_da_allowlist_e_pulado_sem_clique(self):
        plano = plano_manual([
            acao("open_feed"), acao("watch"), acao("scroll"),
            acao("like", "@ForaDaAllowlist"), acao("scroll"),
        ])
        fabrica = FabricaFake(like_state=False)
        resultado, fab, _, _, _ = self.rodar(plano, fabrica=fabrica)
        rec = records_por(resultado, "like")[0]
        self.assertEqual((rec["status"], rec["motivo"]),
                         ("pulado", "alvo_fora_da_allowlist"))
        self.assertEqual(fab.total_clicks, 0)


class FatalMidRunTests(ExecutorBase):
    def test_bloqueio_no_meio_para_e_persiste_so_confirmados(self):
        fabrica = FabricaFake(like_state=False, follow_state=False,
                              bloquear_apos_like=True)
        resultado, fab, estado, raiz, _ = self.rodar(plano_padrao(), fabrica=fabrica)
        self.assertEqual(resultado["status"], "parcial")
        self.assertEqual(resultado["erro"], "sessao_bloqueada")
        self.assertEqual(set(estado.acoes), {"@A|like"})
        self.assertEqual(estado.seguindo, [])
        self.assertEqual(fab.sessoes[0].clicks, ["e-like"])
        self.assertTrue(all(s.fechada for s in fab.sessoes))
        log = json.loads((raiz / CONTA / "runs" / "run-teste.json").read_text(encoding="utf-8"))
        self.assertEqual((log["status"], log["erro"]), ("parcial", "sessao_bloqueada"))
        follow = records_por(resultado, "follow")[0]
        self.assertEqual((follow["status"], follow["motivo"]), ("pulado", "parada_fatal"))

    def test_login_falha_no_probe_e_recusado(self):
        fabrica = FabricaFake(login=True)
        resultado, fab, estado, _, _ = self.rodar(plano_padrao(), fabrica=fabrica)
        self.assertEqual((resultado["status"], resultado["erro"]),
                         ("recusado", "sessao_bloqueada"))
        self.assertEqual(fab.total_clicks, 0)
        self.assertEqual(estado.sessoes_por_dia, {})


class CommentF2bTests(ExecutorBase):
    def test_comment_e_pulado_sem_digitar_nada(self):
        plano = plano_manual([
            acao("open_feed"), acao("watch"), acao("scroll"),
            {"tipo": "comment", "alvo": "@A", "dwell_s": 20, "gap_s": 2,
             "draft_id": "d1", "texto_sha1": "x" * 40},
            acao("scroll"),
        ])
        fabrica = FabricaFake()
        resultado, fab, estado, _, _ = self.rodar(plano, fabrica=fabrica)
        rec = records_por(resultado, "comment")[0]
        self.assertEqual((rec["status"], rec["motivo"]), ("pulado", "comentario_f2b"))
        self.assertEqual(fab.total_types, 0)
        self.assertEqual(fab.sessoes[0].fills, [])
        self.assertNotIn("@A|comment", estado.acoes)


class DescansoESuporteTests(ExecutorBase):
    def test_dia_de_descanso_zero_sessoes(self):
        plano = plano_manual([], dia_de_descanso=True)
        fabrica = FabricaFake()
        resultado, fab, estado, raiz, _ = self.rodar(plano, fabrica=fabrica)
        self.assertEqual(resultado["status"], "dia_de_descanso")
        self.assertEqual(fab.chamadas, [])
        self.assertEqual(estado.sessoes_por_dia, {})
        log = json.loads((raiz / CONTA / "runs" / "run-teste.json").read_text(encoding="utf-8"))
        self.assertEqual(log["status"], "dia_de_descanso")

    def test_plataforma_sem_adaptador_e_erro_nomeado_zero_sessoes(self):
        fabrica = FabricaFake()
        config = config_warmup(plataforma="instagram")
        plano = plano_padrao()
        plano["plataforma"] = "instagram"
        with self.assertRaises(WarmupExecError) as ctx:
            executar_warmup(
                conta_id=CONTA, config=config, estado=WarmupState(conta=CONTA),
                plano=plano, warmup_root=Path(tempfile.mkdtemp()),
                abas=1, sessao_factory=fabrica, dormir=lambda s: None,
                clock=relogio_fixo)
        self.assertEqual(ctx.exception.code, "plataforma_nao_suportada_executor")
        self.assertEqual(fabrica.chamadas, [])

    def test_espacamento_impossivel_pula_ativa_nomeado(self):
        plano = plano_manual([acao("open_feed"), acao("like", "@A")])
        fabrica = FabricaFake(like_state=False)
        resultado, fab, _, _, _ = self.rodar(plano, abas=2, fabrica=fabrica)
        rec = records_por(resultado, "like")[0]
        self.assertEqual((rec["status"], rec["motivo"]),
                         ("pulado", "espacamento_impossivel"))
        self.assertEqual(fab.total_clicks, 0)
        self.assertTrue(all(s.fechada for s in fab.sessoes))


class TikTokAdapterTests(unittest.TestCase):
    def test_identidade_normaliza_e_navega_para_studio_content(self):
        sessao = FakeSession(identidade="@KazlicCMindset")
        adapter = TikTokAdapter(dormir=lambda s: None)
        self.assertEqual(adapter.ler_identidade(sessao), "kazliccmindset")
        self.assertEqual(sessao.navegadas[-1],
                         "https://www.tiktok.com/tiktokstudio/content")
        self.assertTrue(any(":conta" in e for e in sessao.avaliadas))

    def test_identidade_vazia_devolve_vazio(self):
        sessao = FakeSession(identidade="")
        adapter = TikTokAdapter(dormir=lambda s: None)
        self.assertEqual(adapter.ler_identidade(sessao), "")

    def test_login_levanta_sessao_bloqueada(self):
        adapter = TikTokAdapter(dormir=lambda s: None)
        with self.assertRaises(WarmupExecError) as ctx:
            adapter.verificar_login(FakeSession(login=True))
        self.assertEqual(ctx.exception.code, "sessao_bloqueada")

    def test_follow_por_rotulo_clica_seguir_e_le_seguindo(self):
        sessao = FakeSession(follow_state=False)
        adapter = TikTokAdapter(dormir=lambda s: None)
        self.assertIs(adapter.estado_follow(sessao), False)
        self.assertTrue(adapter.clicar_follow(sessao))
        self.assertEqual(sessao.clicks, ["e-follow"])
        self.assertIs(adapter.estado_follow(sessao), True)

    def test_proximo_conteudo_perfil_abre_video_quando_existe(self):
        url_video = "https://www.tiktok.com/@A/video/123"
        sessao = FakeSession(video_url=url_video)
        adapter = TikTokAdapter(dormir=lambda s: None)
        adapter.proximo_conteudo(sessao, "@A")
        self.assertEqual(sessao.navegadas[-1], url_video)
        sessao2 = FakeSession(video_url="")
        adapter.proximo_conteudo(sessao2, "@A")
        self.assertIn("@a", sessao2.navegadas[-1].lower())
        self.assertNotIn("/video/", sessao2.navegadas[-1])

    def test_snapshot_sem_rotulos_de_like_e_follow_e_desconhecido(self):
        sessao = FakeSession(like_state=None, follow_state=None)
        adapter = TikTokAdapter(dormir=lambda s: None)
        self.assertIsNone(adapter.estado_follow(sessao))
        self.assertIsNone(adapter.estado_like(sessao))


if __name__ == "__main__":
    unittest.main()
