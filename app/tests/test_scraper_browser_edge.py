"""F1: adaptador live do Edge pareado (somente fakes — nada de rede/browser real).

Transporte CDP roteado por método/expressão: cobre os 7 métodos de
``BrowserProvider``, ``fetch_json`` GET/POST com payload conferido,
``wait_for_text`` bilíngue + timeout, sessão fora/bloqueada nomeada, launch do
Edge pareado via launcher/http falsos, tick ``--dry-run`` com o adaptador fake
(hash da árvore idêntico) e degradação do ``cmd_tick`` sem sessão.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from collections import deque
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scraper.browser_edge import (  # noqa: E402
    BrowserSessionError,
    EdgeBrowserProvider,
    StdlibWebSocketTransport,
    _encode_ws_frame,
    _read_ws_frame,
    construir_provider_edge,
)
from scraper.config import ScraperConfig, ScraperConfigError, load_scraper_config  # noqa: E402
from scraper.tick import run_tick  # noqa: E402

BASE = "https://contentrewards.com"
FUSO = timezone(timedelta(hours=-3))
AGORA = datetime(2026, 12, 14, 2, 0, 0, tzinfo=FUSO)
RYAN = "0c325871-d6b5-48e5-a19b-1f8f75a4839c"
DISCOVER_URL = f"{BASE}/c/discover?q=podcast"
API_URL = f"{BASE}/api/campaign/campaigns/discover/search"
API_DETALHE_URL = f"{BASE}/api/campaign/campaigns/{RYAN}"
DETALHE_URL = f"{BASE}/c/campaigns/{RYAN}"


def _relógio():
    return AGORA


def _literal(expr: str, abre: str, inicio: int = 0):
    idx = expr.index(abre, inicio)
    valor, fim = json.JSONDecoder().raw_decode(expr[idx:])
    return valor, idx + fim


class TransporteFakeCDP:
    """Transporte roteado: envia -> roteador(method, params) -> resposta por id."""

    def __init__(self, roteador):
        self.roteador = roteador
        self.enviadas: list[dict] = []
        self._respostas: deque[str] = deque()
        self.fechado = False

    def send(self, message: str) -> None:
        dados = json.loads(message)
        self.enviadas.append(dados)
        if "id" not in dados:
            return
        resposta = self.roteador(dados.get("method", ""), dados.get("params") or {})
        if isinstance(resposta, dict) and "__erro__" in resposta:
            corpo = {"id": dados["id"], "error": resposta["__erro__"]}
        else:
            corpo = {"id": dados["id"], "result": resposta}
        self._respostas.append(json.dumps(corpo, ensure_ascii=False))

    def recv(self, timeout_s: float) -> str:
        if not self._respostas:
            raise TimeoutError("transporte fake sem resposta scriptada")
        return self._respostas.popleft()

    def close(self) -> None:
        self.fechado = True


class RoteadorCDP:
    """Serve páginas/fetchs por URL corrente; registra chamadas CDP e fetches."""

    def __init__(self, paginas=None, fetches=None):
        self.paginas = dict(paginas or {})          # url -> {html, text, links}
        self.fetches = dict(fetches or {})          # (method, url) -> (status, corpo)
        self.url_atual = "about:blank"
        self.sonda_url = ""                          # vazio = url_atual
        self.sonda_texto: str | None = None
        self.erros_navegacao: dict[str, str] = {}
        self.chamadas: list[tuple[str, dict]] = []
        self.fetch_chamadas: list[tuple[str, str, dict]] = []

    def _pagina(self):
        return self.paginas.get(self.url_atual, {"html": "", "text": "", "links": []})

    def __call__(self, method, params):
        self.chamadas.append((method, dict(params)))
        if method in ("Page.enable", "Runtime.enable", "Target.closeTarget"):
            return {}
        if method == "Target.createTarget":
            return {"targetId": "ALVO1"}
        if method == "Target.attachToTarget":
            return {"sessionId": "SESSAO1"}
        if method == "Page.navigate":
            self.url_atual = params["url"]
            if self.url_atual in self.erros_navegacao:
                return {"errorText": self.erros_navegacao[self.url_atual]}
            return {}
        if method == "Runtime.evaluate":
            return {"result": {"type": "object", "value": self._avaliar(params["expression"])}}
        raise AssertionError(f"método CDP inesperado: {method}")

    def _avaliar(self, expr):
        pagina = self._pagina()
        if "location.href" in expr:  # sonda de sessão bloqueada do navigate
            texto = self.sonda_texto if self.sonda_texto is not None else pagina["text"]
            return f"{self.sonda_url or self.url_atual}\n{texto[:4000]}"
        if "await fetch(" in expr:
            url, fim = _literal(expr, '"', expr.index("await fetch("))
            opcoes, _ = _literal(expr, "{", fim)
            self.fetch_chamadas.append((opcoes.get("method", "GET"), url, opcoes))
            status, corpo = self.fetches[(opcoes.get("method", "GET"), url)]
            if not isinstance(corpo, str):
                corpo = json.dumps(corpo, ensure_ascii=False)
            return {"status": status, "body": corpo}
        if ".some(" in expr and "includes(" in expr:  # wait_for_text
            agulhas, _ = _literal(expr, "[")
            return any(a in pagina["text"] for a in agulhas)
        if "querySelectorAll(" in expr:  # links
            _literal(expr, '"', expr.index("querySelectorAll("))
            return [dict(link) for link in pagina["links"]]
        if "outerHTML" in expr:  # html
            return pagina["html"]
        if "Boolean(document.querySelector(" in expr:  # wait_for
            return bool(pagina["html"] or pagina["text"])
        if "innerText" in expr:  # inner_text
            return pagina["text"]
        raise AssertionError(f"expressão inesperada: {expr}")


class HttpFake:
    """``/json/version`` + ``/json/list`` falsos; desligado = OSError (CDP fora)."""

    def __init__(self, *, ligado=True):
        self.ligado = ligado
        self.chamadas: list[str] = []

    def __call__(self, url, timeout_s):
        self.chamadas.append(url)
        if not self.ligado:
            raise OSError("connection refused (fake)")
        if url.endswith("/json/version"):
            return {"webSocketDebuggerUrl": "ws://127.0.0.1:9222/devtools/browser/fake"}
        if url.endswith("/json/list"):
            return [{"type": "page",
                     "webSocketDebuggerUrl": "ws://127.0.0.1:9222/devtools/page/fake"}]
        raise AssertionError(url)


def _frame_ws(payload: bytes, opcode: int, fin: bool = True) -> bytes:
    """Frame WS cru p/ probes (FIN/opcode sobre controle do teste)."""
    primeiro = (0x80 if fin else 0) | opcode
    tamanho = len(payload)
    if tamanho < 126:
        cabecalho = bytes([primeiro, tamanho])
    elif tamanho <= 0xFFFF:
        cabecalho = bytes([primeiro, 126]) + tamanho.to_bytes(2, "big")
    else:
        cabecalho = bytes([primeiro, 127]) + tamanho.to_bytes(8, "big")
    return cabecalho + payload


def _transporte_socket(sock) -> StdlibWebSocketTransport:
    """Transporte sobre socket já ligado (pula o handshake do ``__init__``)."""
    transporte = StdlibWebSocketTransport.__new__(StdlibWebSocketTransport)
    transporte._sock = sock
    return transporte


class ProcFake:
    def __init__(self):
        self.terminou = False

    def poll(self):
        return None

    def terminate(self):
        self.terminou = True

    def wait(self, timeout=None):
        return 0

    def kill(self):
        pass


def provider_com(roteador, **kw) -> EdgeBrowserProvider:
    return EdgeBrowserProvider(
        transport=TransporteFakeCDP(roteador), poll_interval_s=0.001, **kw)


def payload_detalhe(titulo="Ryan Like"):
    return {
        "id": RYAN,
        "name": titulo,
        "status": "active",
        "banner": "",
        "description": "Descrição pública",
        "organization": {"name": "Agência Teste"},
        "contentCategories": [{"name": "Podcast"}],
        "metrics": {"creatorCount": 42, "budgetSpentCents": 100_000},
        "configuration": {
            "budget": 500_000,
            "content": {"category": "Podcast", "description": "Descrição pública"},
            "rules": {"caption": {"hashtags": ["PodcastClip"]}, "source": {"links": []}},
            "payoutModel": [
                {"platform": "instagram", "rateCents": 125,
                 "minPayoutCents": 750, "maxPayoutCents": 50_000}
            ],
        },
    }


def html_queries(pares) -> str:
    scripts = []
    for chave, data in pares:
        consulta = {"queryKey": [chave, {"campaignId": data.get("id", "")}],
                    "state": {"data": data, "status": "success"}}
        corpo = json.dumps(consulta, ensure_ascii=False, separators=(",", ":"))
        scripts.append(f'<script type="application/json">{corpo}</script>')
    return "<html><body>" + "".join(scripts) + "</body></html>"


def arvore_hash(root: Path):
    itens = []
    for caminho in sorted(root.rglob("*")):
        if caminho.is_file():
            itens.append((str(caminho.relative_to(root)),
                          hashlib.sha1(caminho.read_bytes()).hexdigest()))
    return itens


class MetodosProviderTests(unittest.TestCase):
    def setUp(self):
        self.pagina = {
            DETALHE_URL: {
                "html": "<html><body><h1>Ryan Like</h1>Budget</body></html>",
                "text": "Ryan Like\nBudget\n$1,000 / $5,000\nOrçamento",
                "links": [{"href": DETALHE_URL, "text": "Ryan Like"}],
            }
        }
        self.roteador = RoteadorCDP(self.pagina)
        self.provider = provider_com(self.roteador)

    def test_navigate_inner_text_html_links_wait_for(self):
        self.provider.navigate(DETALHE_URL, timeout_ms=5_000)
        self.assertEqual(self.provider.inner_text(), self.pagina[DETALHE_URL]["text"])
        self.assertEqual(self.provider.html(), self.pagina[DETALHE_URL]["html"])
        self.assertEqual(self.provider.links(), self.pagina[DETALHE_URL]["links"])
        self.provider.wait_for("body", timeout_ms=1_000)
        metodos = [m for m, _ in self.roteador.chamadas]
        self.assertIn("Page.navigate", metodos)
        self.assertIn("Runtime.evaluate", metodos)

    def test_navigate_erro_nomeado(self):
        self.roteador.erros_navegacao[DETALHE_URL] = "net::ERR_NAME_NOT_RESOLVED"
        with self.assertRaises(BrowserSessionError) as ctx:
            self.provider.navigate(DETALHE_URL, timeout_ms=5_000)
        self.assertEqual(ctx.exception.code, "browser_navegacao_falhou")

    def test_sessao_bloqueada_login_e_botcheck(self):
        self.roteador.sonda_url = f"{BASE}/login?next=/c/discover"
        with self.assertRaises(BrowserSessionError) as ctx:
            self.provider.navigate(DETALHE_URL, timeout_ms=5_000)
        self.assertEqual(ctx.exception.code, "sessao_bloqueada")
        self.roteador.sonda_url = ""
        self.roteador.sonda_texto = "Verify you are human to continue"
        with self.assertRaises(BrowserSessionError) as ctx:
            self.provider.navigate(DETALHE_URL, timeout_ms=5_000)
        self.assertEqual(ctx.exception.code, "sessao_bloqueada")

    def test_wait_for_text_sequencia_bilingue_e_str(self):
        self.provider.navigate(DETALHE_URL, timeout_ms=5_000)
        # página tem "Budget" e "Orçamento": qualquer um da sequência satisfaz
        self.provider.wait_for_text(("Inexistente", "Budget"), timeout_ms=1_000)
        self.provider.wait_for_text("Orçamento", timeout_ms=1_000)

    def test_wait_for_text_timeout(self):
        self.provider.navigate(DETALHE_URL, timeout_ms=5_000)
        with self.assertRaises(TimeoutError):
            self.provider.wait_for_text(("Nada", "Nunca"), timeout_ms=30)

    def test_fetch_json_get(self):
        url = f"{BASE}/api/ping"
        self.roteador.fetches[("GET", url)] = (200, {"ok": True, "n": 1})
        self.assertEqual(self.provider.fetch_json(url), {"ok": True, "n": 1})
        metodo, chamada_url, opcoes = self.roteador.fetch_chamadas[-1]
        self.assertEqual((metodo, chamada_url), ("GET", url))
        self.assertNotIn("body", opcoes)

    def test_fetch_json_post_com_payload_conferido(self):
        payload = {"presets": {"categories": []}, "query": "podcast"}
        self.roteador.fetches[("POST", API_URL)] = (200, {"data": {"results": []}})
        retorno = self.provider.fetch_json(API_URL, payload)
        self.assertEqual(retorno, {"data": {"results": []}})
        metodo, chamada_url, opcoes = self.roteador.fetch_chamadas[-1]
        self.assertEqual((metodo, chamada_url), ("POST", API_URL))
        self.assertEqual(json.loads(opcoes["body"]), payload)
        self.assertEqual(opcoes["headers"]["Content-Type"], "application/json")

    def test_fetch_json_http_e_json_invalido_nomeados(self):
        self.roteador.fetches[("GET", f"{BASE}/api/x")] = (500, "boom")
        with self.assertRaises(BrowserSessionError) as ctx:
            self.provider.fetch_json(f"{BASE}/api/x")
        self.assertEqual(ctx.exception.code, "browser_http_500")
        self.roteador.fetches[("GET", f"{BASE}/api/y")] = (200, "não é json")
        with self.assertRaises(BrowserSessionError) as ctx:
            self.provider.fetch_json(f"{BASE}/api/y")
        self.assertEqual(ctx.exception.code, "browser_json_invalido")


class SessaoTests(unittest.TestCase):
    def test_connect_alvo_novo_via_version(self):
        roteador = RoteadorCDP({DISCOVER_URL: {"html": "<html/>", "text": "Campaigns", "links": []}})
        urls: list[str] = []

        def fabrica(url):
            urls.append(url)
            return TransporteFakeCDP(roteador)

        prov = EdgeBrowserProvider(port=9222, transport_factory=fabrica,
                                   http_json=HttpFake(), poll_interval_s=0.001)
        prov.connect()
        self.assertEqual(urls, ["ws://127.0.0.1:9222/devtools/browser/fake"])
        metodos = [m for m, _ in roteador.chamadas]
        self.assertEqual(metodos[:2], ["Target.createTarget", "Target.attachToTarget"])
        prov.navigate(DISCOVER_URL, timeout_ms=5_000)
        navegacao = [c for c in roteador.chamadas if c[0] == "Page.navigate"]
        self.assertEqual(navegacao[0][1]["url"], DISCOVER_URL)
        prov.close()
        self.assertIn("Target.closeTarget", [m for m, _ in roteador.chamadas])

    def test_sessao_fora_sem_launch_codigo_nomeado(self):
        prov = EdgeBrowserProvider(port=9222, launch=False, http_json=HttpFake(ligado=False),
                                   transport_factory=lambda url: TransporteFakeCDP(RoteadorCDP()))
        with self.assertRaises(BrowserSessionError) as ctx:
            prov.connect()
        self.assertEqual(ctx.exception.code, "browser_indisponivel")

    def test_sessao_fora_launch_sem_user_data_dir(self):
        prov = EdgeBrowserProvider(port=9222, launch=True, user_data_dir=None,
                                   http_json=HttpFake(ligado=False),
                                   transport_factory=lambda url: TransporteFakeCDP(RoteadorCDP()))
        with self.assertRaises(BrowserSessionError) as ctx:
            prov.connect()
        self.assertEqual(ctx.exception.code, "browser_indisponivel")

    def test_launch_sobe_edge_pareado_com_porta_e_perfil(self):
        with tempfile.TemporaryDirectory() as tmp:
            http = HttpFake(ligado=False)
            comandos: list[list[str]] = []
            proc = ProcFake()

            def launcher(cmd):
                comandos.append(list(cmd))
                http.ligado = True
                return proc

            exe = Path(tmp) / "msedge.exe"
            exe.write_bytes(b"fake")
            perfil = Path(tmp) / "perfil-pareado"
            roteador = RoteadorCDP()
            prov = EdgeBrowserProvider(
                port=9333, user_data_dir=perfil, edge_exe=exe, launch=True,
                startup_timeout_s=5.0, http_json=http, launcher=launcher,
                transport_factory=lambda url: TransporteFakeCDP(roteador),
                poll_interval_s=0.001)
            prov.connect()
            self.assertEqual(len(comandos), 1)
            cmd = comandos[0]
            self.assertEqual(cmd[0], str(exe))
            self.assertIn("--remote-debugging-port=9333", cmd)
            self.assertIn(f"--user-data-dir={perfil}", cmd)
            self.assertEqual(cmd[-1], "about:blank")
            prov.close()
            self.assertTrue(proc.terminou)  # só encerra o Edge que nós subimos

    def test_launch_recusa_perfil_principal_do_usuario(self):
        local = os.environ.get("LOCALAPPDATA")
        if not local:
            self.skipTest("LOCALAPPDATA ausente")
        principal = Path(local) / "Microsoft" / "Edge" / "User Data"
        prov = EdgeBrowserProvider(port=9222, user_data_dir=principal, launch=True,
                                   http_json=HttpFake(ligado=False),
                                   transport_factory=lambda url: TransporteFakeCDP(RoteadorCDP()))
        with self.assertRaises(BrowserSessionError) as ctx:
            prov.connect()
        self.assertEqual(ctx.exception.code, "browser_perfil_invalido")

    def _assert_perfil_recusado_sem_launcher(self, caminho):
        comandos: list[list[str]] = []

        def launcher(cmd):
            comandos.append(list(cmd))
            return ProcFake()

        prov = EdgeBrowserProvider(
            port=9222, user_data_dir=caminho, launch=True,
            http_json=HttpFake(ligado=False), launcher=launcher,
            transport_factory=lambda url: TransporteFakeCDP(RoteadorCDP()),
            poll_interval_s=0.001)
        with self.assertRaises(BrowserSessionError) as ctx:
            prov.connect()
        self.assertEqual(ctx.exception.code, "browser_perfil_invalido")
        self.assertEqual(comandos, [])  # recusado ANTES de chamar o launcher

    def test_perfil_principal_e_descendentes_recusados(self):
        local = os.environ.get("LOCALAPPDATA")
        if not local:
            self.skipTest("LOCALAPPDATA ausente")
        principal = Path(local) / "Microsoft" / "Edge" / "User Data"
        casos: dict[str, object] = {
            "exato": principal,
            "default": principal / "Default",
            "profile_1": principal / "Profile 1",
            "var_literal": r"%LOCALAPPDATA%\Microsoft\Edge\User Data\Default",
        }
        try:
            rel_cwd = os.path.relpath(principal / "Default", start=Path.cwd())
        except ValueError:
            rel_cwd = None  # cwd em outro drive: relativo não alcança o principal
        if rel_cwd and not os.path.isabs(rel_cwd):
            casos["relativo_com_dotdot"] = "subdir-fake\\..\\" + rel_cwd
        try:
            rel_home = principal.relative_to(Path.home())
        except ValueError:
            rel_home = None
        if rel_home is not None:
            casos["tilde"] = "~\\" + "\\".join([*rel_home.parts, "Default"])
        for nome, caminho in casos.items():
            with self.subTest(caso=nome, caminho=str(caminho)):
                self._assert_perfil_recusado_sem_launcher(caminho)

    def test_perfil_junction_para_principal_recusado(self):
        local = os.environ.get("LOCALAPPDATA")
        if not local:
            self.skipTest("LOCALAPPDATA ausente")
        principal = Path(local) / "Microsoft" / "Edge" / "User Data"
        with tempfile.TemporaryDirectory() as tmp:
            link = Path(tmp) / "link-pareado"
            resultado = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(link), str(principal)],
                capture_output=True, text=True)
            if resultado.returncode != 0:
                self.skipTest(f"mklink /J indisponível: {resultado.stdout} {resultado.stderr}")
            self._assert_perfil_recusado_sem_launcher(link / "Default")

    def test_launch_expande_var_e_aceita_fora_do_principal(self):
        local = os.environ.get("LOCALAPPDATA")
        if not local:
            self.skipTest("LOCALAPPDATA ausente")
        with tempfile.TemporaryDirectory() as tmp:
            http = HttpFake(ligado=False)
            comandos: list[list[str]] = []
            proc = ProcFake()

            def launcher(cmd):
                comandos.append(list(cmd))
                http.ligado = True
                return proc

            exe = Path(tmp) / "msedge.exe"
            exe.write_bytes(b"fake")
            esperado = Path(local) / "Microsoft" / "Edge" / "PerfilPareadoClippiaFix1"
            prov = EdgeBrowserProvider(
                port=9333, user_data_dir=r"%LOCALAPPDATA%\Microsoft\Edge\PerfilPareadoClippiaFix1",
                edge_exe=exe, launch=True, startup_timeout_s=5.0, http_json=http,
                launcher=launcher,
                transport_factory=lambda url: TransporteFakeCDP(RoteadorCDP()),
                poll_interval_s=0.001)
            prov.connect()
            self.assertEqual(len(comandos), 1)
            self.assertIn(f"--user-data-dir={esperado}", comandos[0])
            self.assertFalse(any("%LOCALAPPDATA%" in item for item in comandos[0]))
            prov.close()

    def test_create_target_falha_nunca_navega_em_aba_alheia(self):
        # Fix 2: /json/list cheio de abas do usuário, createTarget falhando ->
        # erro nomeado, navigate NUNCA chamado (sem fallback p/ 1ª página).
        roteador = RoteadorCDP()
        original = roteador.__call__
        chamadas_wrapper: list[tuple[str, dict]] = []

        def roteador_falha(method, params):
            chamadas_wrapper.append((method, dict(params)))
            if method == "Target.createTarget":
                return {"__erro__": {"message": "createTarget negado (fake)"}}
            return original(method, params)

        http = HttpFake(ligado=True)
        transportes: list[TransporteFakeCDP] = []

        def fabrica(url):
            transporte = TransporteFakeCDP(roteador_falha)
            transportes.append(transporte)
            return transporte

        prov = EdgeBrowserProvider(port=9222, launch=False, http_json=http,
                                   transport_factory=fabrica, poll_interval_s=0.001)
        with self.assertRaises(BrowserSessionError) as ctx:
            prov.navigate(DISCOVER_URL, timeout_ms=5_000)
        self.assertEqual(ctx.exception.code, "browser_indisponivel")
        self.assertNotIn("Page.navigate", [m for m, _ in chamadas_wrapper])
        self.assertEqual([m for m, _ in chamadas_wrapper], ["Target.createTarget"])
        self.assertNotIn(f"http://127.0.0.1:9222/json/list", http.chamadas)
        self.assertFalse(hasattr(EdgeBrowserProvider, "_conectar_pagina_existente"))

    def _provider_para_falha_pos_create(self, etapa):
        roteador = RoteadorCDP()
        original = roteador.__call__

        def wrapper(method, params):
            if method == etapa:
                return {"__erro__": {"message": f"{etapa} falhou (fake)"}}
            return original(method, params)

        transportes: list[TransporteFakeCDP] = []

        def fabrica(url):
            transporte = TransporteFakeCDP(wrapper)
            transportes.append(transporte)
            return transporte

        prov = EdgeBrowserProvider(port=9222, launch=False, http_json=HttpFake(ligado=True),
                                   transport_factory=fabrica, poll_interval_s=0.001)
        return prov, roteador, transportes

    def test_falha_pos_create_target_fecha_alvo_orfao(self):
        # Fix 4: createTarget ok + Page.enable falha -> closeTarget 1x c/ o id.
        prov, roteador, transportes = self._provider_para_falha_pos_create("Page.enable")
        with self.assertRaises(BrowserSessionError) as ctx:
            prov.connect()
        self.assertEqual(ctx.exception.code, "browser_indisponivel")
        fechamentos = [c for c in roteador.chamadas if c[0] == "Target.closeTarget"]
        self.assertEqual(len(fechamentos), 1)
        self.assertEqual(fechamentos[0][1].get("targetId"), "ALVO1")
        self.assertTrue(transportes[0].fechado)
        self.assertIsNone(prov._target_id)

    def test_sucesso_no_connect_nao_emite_close_target(self):
        roteador = RoteadorCDP()
        prov = EdgeBrowserProvider(
            port=9222, launch=False, http_json=HttpFake(ligado=True),
            transport_factory=lambda url: TransporteFakeCDP(roteador),
            poll_interval_s=0.001)
        prov.connect()
        self.assertNotIn("Target.closeTarget", [m for m, _ in roteador.chamadas])
        prov.close()
        fechamentos = [c for c in roteador.chamadas if c[0] == "Target.closeTarget"]
        self.assertEqual(len(fechamentos), 1)
        self.assertEqual(fechamentos[0][1].get("targetId"), "ALVO1")

    def test_erro_cdp_vira_codigo_nomeado(self):
        roteador = RoteadorCDP()
        original = roteador.__call__

        def roteador_erro(method, params):
            if method == "Page.navigate":
                return {"__erro__": {"message": "navegação negada"}}
            return original(method, params)

        prov = provider_com(roteador_erro)
        with self.assertRaises(BrowserSessionError) as ctx:
            prov.navigate(DETALHE_URL, timeout_ms=5_000)
        self.assertEqual(ctx.exception.code, "browser_cdp_erro")


class WsStdlibTests(unittest.TestCase):
    def test_frame_roundtrip_mascarado_e_extendido(self):
        if not hasattr(socket, "socketpair"):
            self.skipTest("socketpair indisponível")
        a, b = socket.socketpair()
        with a, b:
            a.sendall(_encode_ws_frame("olá CDP".encode("utf-8"), opcode=1))
            fin, opcode, payload = _read_ws_frame(b)
            self.assertTrue(fin)
            self.assertEqual(opcode, 1)
            self.assertEqual(payload.decode("utf-8"), "olá CDP")
            b.sendall(_encode_ws_frame(b"x" * 200, opcode=1, mask_key=b"\x01\x02\x03\x04"))
            _, _, payload = _read_ws_frame(a)
            self.assertEqual(payload, b"x" * 200)

    def test_recv_fragmentada_maior_64kb_com_ping_intercalado(self):
        if not hasattr(socket, "socketpair"):
            self.skipTest("socketpair indisponível")
        a, b = socket.socketpair()
        with a, b:
            transporte = _transporte_socket(a)
            payload = (b"abcdefghij" * 8000)[:70_000]
            b.sendall(_frame_ws(payload[:30_000], opcode=1, fin=False))
            b.sendall(_frame_ws(b"ping?", opcode=9))
            b.sendall(_frame_ws(payload[30_000:60_000], opcode=0, fin=False))
            b.sendall(_frame_ws(payload[60_000:], opcode=0, fin=True))
            self.assertEqual(transporte.recv(5.0), payload.decode("utf-8"))
            b.settimeout(2.0)
            fin, opcode, pong = _read_ws_frame(b)
            self.assertTrue(fin)
            self.assertEqual(opcode, 10)  # pong do ping intercalado
            self.assertEqual(pong, b"ping?")

    def test_envio_mascarado_maior_64kb(self):
        if not hasattr(socket, "socketpair"):
            self.skipTest("socketpair indisponível")
        frame = _encode_ws_frame(b"x" * 70_000, opcode=1, mask_key=b"\x01\x02\x03\x04")
        self.assertTrue(frame[1] & 0x80)  # bit de máscara ligado no frame grande
        a, b = socket.socketpair()
        with a, b:
            transporte = _transporte_socket(a)
            texto = "y" * 70_000 + "fim"
            transporte.send(texto)
            b.settimeout(2.0)
            fin, opcode, payload = _read_ws_frame(b)
            self.assertTrue(fin)
            self.assertEqual(opcode, 1)
            self.assertEqual(payload.decode("utf-8"), texto)

    def test_recv_binario_vira_erro_nomeado(self):
        if not hasattr(socket, "socketpair"):
            self.skipTest("socketpair indisponível")
        a, b = socket.socketpair()
        with a, b:
            transporte = _transporte_socket(a)
            b.sendall(_frame_ws(b"\x00\x01\x02", opcode=2))
            with self.assertRaises(BrowserSessionError) as ctx:
                transporte.recv(2.0)
            self.assertEqual(ctx.exception.code, "browser_protocolo_invalido")

    def test_recv_utf8_invalido_vira_erro_nomeado(self):
        if not hasattr(socket, "socketpair"):
            self.skipTest("socketpair indisponível")
        a, b = socket.socketpair()
        with a, b:
            transporte = _transporte_socket(a)
            b.sendall(_frame_ws(b"\xff\xfe\xc3\x28", opcode=1))
            with self.assertRaises(BrowserSessionError) as ctx:
                transporte.recv(2.0)
            self.assertEqual(ctx.exception.code, "browser_protocolo_invalido")

    def test_recv_deadline_total_contra_trickle(self):
        if not hasattr(socket, "socketpair"):
            self.skipTest("socketpair indisponível")
        a, b = socket.socketpair()
        try:
            transporte = _transporte_socket(a)
            dados = _frame_ws(b"x" * 400, opcode=1)

            def pinga():
                try:
                    for i in range(len(dados)):
                        b.sendall(dados[i:i + 1])
                        time.sleep(0.02)  # trickle: byte a byte, sempre "a tempo"
                except OSError:
                    pass

            thread = threading.Thread(target=pinga, daemon=True)
            thread.start()
            inicio = time.monotonic()
            with self.assertRaises(TimeoutError):
                transporte.recv(0.3)
            decorrido = time.monotonic() - inicio
            # Orçamento total: estoura ~0,3s, não se renova a cada byte (~8s).
            self.assertLess(decorrido, 1.0)
        finally:
            a.close()
            b.close()

    def test_transporte_sem_ws_recusa_nomeado(self):
        with self.assertRaises(BrowserSessionError) as ctx:
            StdlibWebSocketTransport("https://127.0.0.1:9222/devtools")
        self.assertEqual(ctx.exception.code, "browser_transporte_invalido")


class ConstruirProviderEdgeTests(unittest.TestCase):
    """Factory F1: attach primeiro; sem CDP, launch dedicado com o profile_dir."""

    def _exe_fake(self, tmp):
        exe = Path(tmp) / "msedge.exe"
        exe.write_bytes(b"fake")
        return exe

    def _cfg(self, exe, **kw):
        base = {
            "browser_edge_exe": str(exe),
            "browser_launch": True,
            "browser_startup_timeout_ms": 5_000,
            "browser_profile_dir": "data/browser-profile",
            "browser_user_data_dir": "",
        }
        return ScraperConfig(**{**base, **kw})

    def _launcher(self, http, comandos, proc, *, sobe_http=True):
        def launcher(cmd):
            comandos.append(list(cmd))
            if sobe_http:
                http.ligado = True
            return proc

        return launcher

    def _fabrica(self, url):
        return TransporteFakeCDP(RoteadorCDP())

    def test_attach_recusado_e_perfil_ausente_sobe_com_profile_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            perfil = Path(tmp) / "browser-profile"  # ausente: Edge cria no launch
            http = HttpFake(ligado=False)
            comandos: list[list[str]] = []
            proc = ProcFake()
            prov = construir_provider_edge(
                self._cfg(self._exe_fake(tmp), browser_profile_dir=str(perfil)),
                http_json=http,
                launcher=self._launcher(http, comandos, proc),
                transport_factory=self._fabrica, poll_interval_s=0.001)
            self.assertEqual(len(comandos), 1)
            self.assertIn("--remote-debugging-port=9222", comandos[0])
            self.assertIn(f"--user-data-dir={perfil.resolve()}", comandos[0])
            self.assertIsNotNone(prov._client)  # anexou após subir
            prov.close()
            self.assertTrue(proc.terminou)  # só a instância que subimos encerra

    def test_cdp_ja_no_ar_anexa_sem_lancar(self):
        with tempfile.TemporaryDirectory() as tmp:
            http = HttpFake(ligado=True)
            comandos: list[list[str]] = []
            prov = construir_provider_edge(
                self._cfg(self._exe_fake(tmp),
                          browser_profile_dir=str(Path(tmp) / "p")),
                http_json=http,
                launcher=self._launcher(http, comandos, ProcFake()),
                transport_factory=self._fabrica, poll_interval_s=0.001)
            self.assertEqual(comandos, [])  # idempotente: nenhuma instância nova
            self.assertIsNotNone(prov._client)
            prov.close()

    def test_launch_timeout_degrada_nomeado_e_encerra_a_instancia(self):
        with tempfile.TemporaryDirectory() as tmp:
            http = HttpFake(ligado=False)
            comandos: list[list[str]] = []
            proc = ProcFake()
            with self.assertRaises(BrowserSessionError) as ctx:
                construir_provider_edge(
                    self._cfg(self._exe_fake(tmp),
                              browser_profile_dir=str(Path(tmp) / "p"),
                              browser_startup_timeout_ms=150),
                    http_json=http,
                    launcher=self._launcher(http, comandos, proc, sobe_http=False),
                    transport_factory=self._fabrica, poll_interval_s=0.001)
            self.assertEqual(ctx.exception.code, "browser_indisponivel")
            self.assertEqual(len(comandos), 1)
            self.assertTrue(proc.terminou)  # sem órfão a cada tick

    def test_launch_explodindo_degrada_nomeado_sem_excecao_crua(self):
        with tempfile.TemporaryDirectory() as tmp:
            def launcher_ruim(cmd):
                raise OSError("spawn falhou (fake)")

            with self.assertRaises(BrowserSessionError) as ctx:
                construir_provider_edge(
                    self._cfg(self._exe_fake(tmp),
                              browser_profile_dir=str(Path(tmp) / "p")),
                    http_json=HttpFake(ligado=False), launcher=launcher_ruim,
                    transport_factory=self._fabrica, poll_interval_s=0.001)
            self.assertEqual(ctx.exception.code, "browser_indisponivel")

    def test_user_data_dir_explicito_vence_o_profile_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            explicito = Path(tmp) / "pareado-explicito"
            http = HttpFake(ligado=False)
            comandos: list[list[str]] = []
            prov = construir_provider_edge(
                self._cfg(self._exe_fake(tmp),
                          browser_user_data_dir=str(explicito),
                          browser_profile_dir=str(Path(tmp) / "outro-perfil")),
                http_json=http,
                launcher=self._launcher(http, comandos, ProcFake()),
                transport_factory=self._fabrica, poll_interval_s=0.001)
            self.assertIn(f"--user-data-dir={explicito}", comandos[0])
            self.assertFalse(any("outro-perfil" in item for item in comandos[0]))
            prov.close()

    def test_sem_user_data_dir_nem_profile_dir_segue_so_attach(self):
        with tempfile.TemporaryDirectory() as tmp:
            comandos: list[list[str]] = []
            with self.assertRaises(BrowserSessionError) as ctx:
                construir_provider_edge(
                    self._cfg(self._exe_fake(tmp), browser_profile_dir=""),
                    http_json=HttpFake(ligado=False),
                    launcher=self._launcher(HttpFake(ligado=False), comandos, ProcFake()),
                    transport_factory=self._fabrica, poll_interval_s=0.001)
            self.assertEqual(ctx.exception.code, "browser_indisponivel")
            self.assertEqual(comandos, [])

    def test_provider_live_perfil_ausente_cai_no_launch_dedicado(self):
        # Cadeia real do tick/collect: factory Playwright recusa (perfil
        # ausente, sem mock) -> fallback Edge recebe profile_dir como diretorio.
        from factories.scraper import cli

        with tempfile.TemporaryDirectory() as tmp:
            perfil = Path(tmp) / "browser-profile"  # ausente de proposito
            cfg = self._cfg(self._exe_fake(tmp), browser_profile_dir=str(perfil))
            inst: list = []

            class EdgeFake:
                def __init__(self, **kw):
                    self.kw = kw
                    self.conectado = False
                    inst.append(self)

                def connect(self):
                    self.conectado = True

            with mock.patch("scraper.browser_edge.EdgeBrowserProvider", EdgeFake):
                escolhido = cli._construir_provider_live(cfg)
            self.assertIs(escolhido, inst[0])
            self.assertEqual(inst[0].kw["user_data_dir"], perfil.resolve())
            self.assertTrue(inst[0].kw["launch"])
            self.assertTrue(inst[0].conectado)

    def test_profile_dir_principal_recusado_sem_lancar(self):
        local = os.environ.get("LOCALAPPDATA")
        if not local:
            self.skipTest("LOCALAPPDATA ausente")
        principal = Path(local) / "Microsoft" / "Edge" / "User Data"
        with tempfile.TemporaryDirectory() as tmp:
            comandos: list[list[str]] = []
            with self.assertRaises(BrowserSessionError) as ctx:
                construir_provider_edge(
                    self._cfg(self._exe_fake(tmp),
                              browser_profile_dir=str(principal)),
                    http_json=HttpFake(ligado=False),
                    launcher=self._launcher(HttpFake(ligado=False), comandos, ProcFake()),
                    transport_factory=self._fabrica, poll_interval_s=0.001)
            self.assertEqual(ctx.exception.code, "browser_indisponivel")
            self.assertEqual(comandos, [])  # nunca o perfil do usuário


class ConfigBrowserTests(unittest.TestCase):
    def test_defaults_sem_secao(self):
        cfg = load_scraper_config(None)
        self.assertEqual(cfg.browser_port, 9222)
        self.assertEqual(cfg.browser_user_data_dir, "")
        self.assertTrue(cfg.browser_launch)
        self.assertEqual(cfg.browser_startup_timeout_ms, 15_000)

    def test_secao_browser_valida_e_invalida(self):
        with tempfile.TemporaryDirectory() as tmp:
            caminho = Path(tmp) / "scraper.yaml"
            caminho.write_text(yaml.safe_dump({
                "schema": "clippia/scraper-config/1",
                "browser": {"port": 9333, "user_data_dir": "C:/perfil-pareado",
                            "launch": False, "startup_timeout_ms": 5000}}), encoding="utf-8")
            cfg = load_scraper_config(caminho)
            self.assertEqual((cfg.browser_port, cfg.browser_launch), (9333, False))
            self.assertEqual(cfg.browser_user_data_dir, "C:/perfil-pareado")
            caminho.write_text(yaml.safe_dump(
                {"browser": {"port": 0}}), encoding="utf-8")
            with self.assertRaises(ScraperConfigError) as ctx:
                load_scraper_config(caminho)
            self.assertIn("browser.port", str(ctx.exception))
            caminho.write_text(yaml.safe_dump(
                {"browser": {"launch": "sim"}}), encoding="utf-8")
            with self.assertRaises(ScraperConfigError) as ctx:
                load_scraper_config(caminho)
            self.assertIn("browser.launch", str(ctx.exception))


def roteador_tick():
    dados = payload_detalhe()
    paginas = {
        DISCOVER_URL: {"html": "<html><body>Campaigns</body></html>",
                       "text": "Discover\nCampaigns\nPodcast", "links": []},
        DETALHE_URL: {"html": html_queries([("campaigns/detail", dados)]),
                      "text": "Ryan Like\nBudget\n$1,000 / $5,000", "links": []},
    }
    fetches = {
        ("POST", API_URL): (200, {"data": {"results": [{"campaign": dados}]}}),
        # Fonte real do detalhe (recon 2026-12-15): GET …/campaigns/{id}
        # devolve {success, data:{…}} no shape de campaigns/detail.
        ("GET", API_DETALHE_URL): (200, {"success": True, "data": dados}),
    }
    return RoteadorCDP(paginas, fetches)


class TickComAdapterFakeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "campaigns"
        self.root.mkdir(parents=True)

    def test_tick_dry_run_adapter_fake_zero_escrita(self):
        roteador = roteador_tick()
        prov = provider_com(roteador)
        antes = arvore_hash(self.root)
        resultado = run_tick(self.root, ScraperConfig(), provider=prov,
                             clock=_relógio, dry_run=True)
        self.assertEqual(resultado.counters["discovered"], 1)
        self.assertEqual(resultado.counters["created"], 1)
        self.assertEqual(resultado.created, [RYAN])
        self.assertEqual(arvore_hash(self.root), antes)
        metodo, url, opcoes = roteador.fetch_chamadas[0]
        self.assertEqual((metodo, url), ("POST", API_URL))
        self.assertEqual(json.loads(opcoes["body"])["query"], "podcast")
        # Depois da descoberta, o detalhe vem da API (GET por id) — a página
        # embutida segue só como fallback (rota registrada acima).
        self.assertEqual(
            [(m, u) for m, u, _ in roteador.fetch_chamadas],
            [("POST", API_URL), ("GET", API_DETALHE_URL)],
        )

    def test_cmd_tick_factory_falha_degrada_sem_traceback(self):
        from factories.scraper import cli

        def fabrica(config):
            raise BrowserSessionError("browser_indisponivel", "CDP fora (fake)")

        saida = io.StringIO()
        with redirect_stdout(saida):
            retorno = cli.cmd_tick(SimpleNamespace(dry_run=False), shelf_root=self.root,
                                   clock=_relógio, provider_factory=fabrica)
        self.assertEqual(retorno["status"], "skipped_browser_unavailable")
        self.assertIn("browser_indisponivel", saida.getvalue())
        self.assertTrue((self.root / "index.yaml").is_file())

    def test_cmd_tick_factory_adapter_fake_cria_pasta(self):
        from factories.scraper import cli

        prov = provider_com(roteador_tick())

        def fabrica(config):
            return prov

        saida = io.StringIO()
        with redirect_stdout(saida):
            retorno = cli.cmd_tick(SimpleNamespace(dry_run=False), shelf_root=self.root,
                                   clock=_relógio, provider_factory=fabrica)
        self.assertEqual(retorno["status"], "ok")
        self.assertEqual(retorno["created"], [RYAN])
        self.assertTrue((self.root / RYAN / "campanha.yaml").is_file())


if __name__ == "__main__":
    unittest.main()
