"""F12: adaptador live standalone de browser (Playwright, perfil dedicado) + HttpFetcher.

Somente fakes — nada de rede, pacote real ou browser real nesta rodada:
launcher/contexto/página falsos gravando chamadas (evaluate roteado por trecho
da expressão JS), opener HTTP fake, CLI tick/login com costuras injetadas e a
fixture mínima de descoberta dos testes F10 (sem rede).
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scraper.browser_edge import BrowserSessionError  # noqa: E402
from scraper.config import ScraperConfig, ScraperConfigError, load_scraper_config  # noqa: E402
from scraper.sources.browser_playwright import (  # noqa: E402
    PlaywrightBrowserProvider,
    PlaywrightProviderError,
    construir_provider_playwright,
    playwright_importavel,
    resolver_profile_dir,
)
from scraper.sources.http import (  # noqa: E402
    HttpFetcher,
    HttpFetcherError,
    _RedirectGuardHandler,
)

BASE = "https://contentrewards.com"
HOME = BASE
FUSO = timezone(timedelta(hours=-3))
AGORA = datetime(2026, 12, 14, 2, 0, 0, tzinfo=FUSO)
RYAN = "0c325871-d6b5-48e5-a19b-1f8f75a4839c"
API_URL = f"{BASE}/api/campaign/campaigns/discover/search"
DETALHE_URL = f"{BASE}/c/campaigns/{RYAN}"
LOGIN_URL = f"{BASE}/login"


def _relogio():
    return AGORA


def _literal(expr: str, abre: str, inicio: int = 0):
    idx = expr.index(abre, inicio)
    valor, fim = json.JSONDecoder().raw_decode(expr[idx:])
    return valor, idx + fim


class PaginaFake:
    """Página Playwright fake: goto/content/evaluate roteados por trecho do JS."""

    def __init__(self, *, texto="Ryan Like\nBudget\n$1,000 / $5,000",
                 html="<html><body><h1>Ryan Like</h1>Budget</body></html>",
                 links=None, fetches=None):
        self.url = "about:blank"
        self.texto = texto
        self.html_texto = html
        self.links = list(links if links is not None else
                          [{"href": DETALHE_URL, "text": "Ryan Like"}])
        self.fetches = dict(fetches or {})  # (method, url) -> (status, corpo)
        self.goto_chamadas: list[tuple[str, str | None, int | None]] = []
        self.evaluate_chamadas: list[str] = []
        self.fetch_chamadas: list[tuple[str, str, dict]] = []
        self.content_chamadas = 0

    def goto(self, url, *, wait_until=None, timeout=None):
        self.goto_chamadas.append((url, wait_until, timeout))
        self.url = url

    def content(self):
        self.content_chamadas += 1
        return self.html_texto

    def evaluate(self, expr):
        self.evaluate_chamadas.append(expr)
        if "await fetch(" in expr:
            url, fim = _literal(expr, '"', expr.index("await fetch("))
            opcoes, _ = _literal(expr, "{", fim)
            self.fetch_chamadas.append((opcoes.get("method", "GET"), url, opcoes))
            status, corpo = self.fetches[(opcoes.get("method", "GET"), url)]
            if not isinstance(corpo, str):
                corpo = json.dumps(corpo, ensure_ascii=False)
            return {"status": status, "body": corpo}
        if ".some(" in expr and "includes(" in expr:  # wait_for_text: qualquer um
            agulhas, _ = _literal(expr, "[")
            return any(a in self.texto for a in agulhas)
        if "querySelectorAll(" in expr:  # links
            _literal(expr, '"', expr.index("querySelectorAll("))
            return [dict(link) for link in self.links]
        if "outerHTML" in expr:  # html de seletor não-body
            return self.html_texto
        if "Boolean(document.querySelector(" in expr:  # wait_for
            return bool(self.html_texto or self.texto)
        if "innerText" in expr:  # inner_text
            return self.texto
        raise AssertionError(f"expressão inesperada: {expr}")


class ContextoFake:
    def __init__(self, pagina, *, com_pagina=True):
        self.pages = [pagina] if com_pagina else []
        self._pagina = pagina
        self.close_calls = 0
        self.new_page_calls = 0

    def new_page(self):
        self.new_page_calls += 1
        return self._pagina

    def close(self):
        self.close_calls += 1


class LauncherFake:
    """Launcher injetável: devolve (contexto, página) e grava a chamada."""

    def __init__(self, contexto, pagina, *, handle=None, erro=None):
        self.contexto = contexto
        self.pagina = pagina
        self.handle = handle
        self.erro = erro
        self.chamadas: list[dict] = []

    def __call__(self, profile_dir, *, headless, channel):
        self.chamadas.append({"profile_dir": profile_dir,
                              "headless": headless, "channel": channel})
        if self.erro is not None:
            raise self.erro
        if self.handle is not None:
            return self.contexto, self.pagina, self.handle
        return self.contexto, self.pagina


class HandleFake:
    def __init__(self):
        self.stop_calls = 0

    def stop(self):
        self.stop_calls += 1


def _montar_provider(*, pagina=None, contexto=None, handle=None, **kw):
    pagina = pagina or PaginaFake()
    contexto = contexto or ContextoFake(pagina)
    launcher = LauncherFake(contexto, pagina, handle=handle)
    provider = PlaywrightBrowserProvider(
        Path("perfil-fake"), launcher=launcher, poll_interval_s=0.001, **kw)
    return provider, launcher, contexto, pagina


class ProviderPlaywrightTests(unittest.TestCase):
    def test_navigate_commit_e_pagina_unica_reutilizada(self):
        provider, launcher, contexto, pagina = _montar_provider()
        provider.navigate(DETALHE_URL, timeout_ms=5_000)
        provider.inner_text()
        provider.html()
        provider.links()
        self.assertEqual(pagina.goto_chamadas, [(DETALHE_URL, "commit", 5_000)])
        self.assertEqual(len(launcher.chamadas), 1)  # abriu uma vez, reusa a página
        self.assertEqual(launcher.chamadas[0]["headless"], True)
        self.assertEqual(launcher.chamadas[0]["channel"], "msedge")

    def test_launcher_so_contexto_cria_e_reusa_pagina(self):
        pagina = PaginaFake()
        contexto = ContextoFake(pagina, com_pagina=False)

        def launcher_so_contexto(profile_dir, *, headless, channel):
            return contexto

        provider = PlaywrightBrowserProvider(
            Path("perfil-fake"), launcher=launcher_so_contexto, poll_interval_s=0.001)
        provider.navigate(DETALHE_URL, timeout_ms=1_000)
        provider.inner_text()
        self.assertEqual(contexto.new_page_calls, 1)
        self.assertEqual(pagina.goto_chamadas[0][0], DETALHE_URL)

    def test_wait_for_text_qualquer_um_e_timeout(self):
        provider, _, _, pagina = _montar_provider()
        provider.navigate(DETALHE_URL, timeout_ms=5_000)
        provider.wait_for_text(("Orçamento", "Budget"), timeout_ms=1_000)
        provider.wait_for_text("Budget", timeout_ms=1_000)
        provider.wait_for("body", timeout_ms=1_000)
        with self.assertRaises(TimeoutError):
            provider.wait_for_text(("Nada", "Nunca"), timeout_ms=30)

    def test_html_content_inner_text_e_links(self):
        pagina = PaginaFake(links=[
            {"href": DETALHE_URL, "text": "Ryan Like"},
            {"href": f"{BASE}/c/discover", "text": "Discover"},
        ])
        provider, _, _, _ = _montar_provider(pagina=pagina)
        provider.navigate(DETALHE_URL, timeout_ms=5_000)
        self.assertEqual(provider.html(), pagina.html_texto)  # page.content()
        self.assertEqual(pagina.content_chamadas, 1)
        self.assertEqual(provider.inner_text(), pagina.texto)
        self.assertEqual(provider.links(), pagina.links)

    def test_fetch_json_get_credentials_e_origem_garantida(self):
        url = f"{BASE}/api/ping"
        pagina = PaginaFake(fetches={("GET", url): (200, {"ok": True, "n": 1})})
        provider, _, _, _ = _montar_provider(pagina=pagina)
        # página em about:blank (fora da origem) -> navega p/ a home antes do fetch
        self.assertEqual(provider.fetch_json(url), {"ok": True, "n": 1})
        self.assertEqual(pagina.goto_chamadas[0], (HOME, "commit", 30_000))
        metodo, chamada_url, opcoes = pagina.fetch_chamadas[-1]
        self.assertEqual((metodo, chamada_url), ("GET", url))
        self.assertEqual(opcoes["credentials"], "include")
        self.assertNotIn("body", opcoes)

    def test_fetch_json_post_payload_e_origem_ja_cr_sem_navegar(self):
        payload = {"presets": {"categories": []}, "query": "podcast"}
        pagina = PaginaFake(fetches={("POST", API_URL): (200, {"data": {"results": []}})})
        provider, _, _, _ = _montar_provider(pagina=pagina)
        provider.navigate(f"{BASE}/c/discover?q=podcast", timeout_ms=5_000)
        retorno = provider.fetch_json(API_URL, payload)
        self.assertEqual(retorno, {"data": {"results": []}})
        metodo, chamada_url, opcoes = pagina.fetch_chamadas[-1]
        self.assertEqual((metodo, chamada_url), ("POST", API_URL))
        self.assertEqual(opcoes["credentials"], "include")
        self.assertEqual(json.loads(opcoes["body"]), payload)
        self.assertEqual(opcoes["headers"]["Content-Type"], "application/json")
        # já estava na origem CR: nenhuma navegação extra p/ home
        self.assertEqual([g[0] for g in pagina.goto_chamadas],
                         [f"{BASE}/c/discover?q=podcast"])

    def test_fetch_json_http_e_json_invalido_nomeados_sem_corpo(self):
        pagina = PaginaFake(fetches={
            ("GET", f"{BASE}/api/x"): (401, "segredo-sensivel-fake"),
            ("GET", f"{BASE}/api/y"): (200, "não é json com segredo-fake"),
        })
        provider, _, _, _ = _montar_provider(pagina=pagina)
        with self.assertRaises(PlaywrightProviderError) as ctx:
            provider.fetch_json(f"{BASE}/api/x")
        self.assertEqual(ctx.exception.code, "browser_http_401")
        self.assertNotIn("segredo", str(ctx.exception))
        with self.assertRaises(PlaywrightProviderError) as ctx:
            provider.fetch_json(f"{BASE}/api/y")
        self.assertEqual(ctx.exception.code, "browser_json_invalido")
        self.assertNotIn("segredo", str(ctx.exception))

    def test_close_idempotente_ctx_manager_e_handle(self):
        handle = HandleFake()
        provider, launcher, contexto, _ = _montar_provider(handle=handle)
        with provider as aberto:
            self.assertIs(aberto, provider)
            aberto.navigate(DETALHE_URL, timeout_ms=1_000)
        self.assertEqual(contexto.close_calls, 1)
        self.assertEqual(handle.stop_calls, 1)
        provider.close()
        provider.close()
        self.assertEqual(contexto.close_calls, 1)  # idempotente: não fecha de novo
        self.assertEqual(handle.stop_calls, 1)

    def test_close_sem_abrir_nao_invoca_launcher(self):
        provider, launcher, contexto, _ = _montar_provider()
        provider.close()
        self.assertEqual(launcher.chamadas, [])
        self.assertEqual(contexto.close_calls, 0)

    def test_perfil_travado_vira_provider_indisponivel_sem_retry(self):
        pagina = PaginaFake()
        contexto = ContextoFake(pagina)
        launcher = LauncherFake(contexto, pagina, erro=RuntimeError(
            "user data directory already in use (fake)"))
        provider = PlaywrightBrowserProvider(
            Path("perfil-fake"), launcher=launcher, poll_interval_s=0.001)
        with self.assertRaises(PlaywrightProviderError) as ctx:
            provider.navigate(DETALHE_URL, timeout_ms=1_000)
        self.assertEqual(ctx.exception.code, "provider_indisponivel")
        self.assertEqual(len(launcher.chamadas), 1)  # uma tentativa, sem loop

    def test_pacote_ausente_provider_indisponivel_na_primeira_uso(self):
        # playwright bloqueado no sys.modules (determinístico c/ ou sem o pacote):
        # importar o módulo não importa o pacote; o erro só surge no primeiro uso.
        provider = PlaywrightBrowserProvider(Path("perfil-fake"))
        with mock.patch.dict(sys.modules, {"playwright": None,
                                           "playwright.sync_api": None}):
            with self.assertRaises(PlaywrightProviderError) as ctx:
                provider.navigate(DETALHE_URL, timeout_ms=1_000)
        self.assertEqual(ctx.exception.code, "provider_indisponivel")
        self.assertTrue(str(ctx.exception).startswith("provider_indisponivel:"))

    def test_import_do_modulo_nao_importa_playwright(self):
        app = Path(__file__).resolve().parents[1]
        script = (
            "import sys\n"
            "sys.modules['playwright'] = None\n"
            "sys.modules['playwright.sync_api'] = None\n"
            f"sys.path.insert(0, {str(app)!r})\n"
            "import scraper.sources.browser_playwright\n"
            "print('ok')\n"
        )
        resultado = subprocess.run([sys.executable, "-c", script],
                                   capture_output=True, text=True, timeout=60)
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertIn("ok", resultado.stdout)

    def test_playwright_importavel_respeita_pacote_ausente(self):
        with mock.patch.dict(sys.modules, {"playwright": None}):
            self.assertFalse(playwright_importavel())


class FactoryPlaywrightTests(unittest.TestCase):
    def _cfg(self, **kw):
        base = {"browser_profile_dir": "", "browser_channel": "msedge",
                "browser_headless": True}
        base.update(kw)
        return SimpleNamespace(**base)

    def test_sem_perfil_configurado_recusa_nomeado(self):
        launcher = LauncherFake(ContextoFake(PaginaFake()), PaginaFake())
        with self.assertRaises(PlaywrightProviderError) as ctx:
            construir_provider_playwright(self._cfg(), launcher=launcher,
                                          importavel=lambda: True)
        self.assertEqual(ctx.exception.code, "provider_indisponivel")
        self.assertEqual(launcher.chamadas, [])

    def test_perfil_inexistente_recusa_sem_invocar_launcher(self):
        with tempfile.TemporaryDirectory() as tmp:
            launcher = LauncherFake(ContextoFake(PaginaFake()), PaginaFake())
            cfg = self._cfg(browser_profile_dir=str(Path(tmp) / "nao-existe"))
            with self.assertRaises(PlaywrightProviderError) as ctx:
                construir_provider_playwright(cfg, launcher=launcher,
                                              importavel=lambda: True)
            self.assertEqual(ctx.exception.code, "provider_indisponivel")
            self.assertEqual(launcher.chamadas, [])  # launcher nunca foi chamado

    def test_pacote_ausente_recusa_sem_invocar_launcher(self):
        with tempfile.TemporaryDirectory() as tmp:
            launcher = LauncherFake(ContextoFake(PaginaFake()), PaginaFake())
            cfg = self._cfg(browser_profile_dir=tmp)
            with self.assertRaises(PlaywrightProviderError) as ctx:
                construir_provider_playwright(cfg, launcher=launcher,
                                              importavel=lambda: False)
            self.assertEqual(ctx.exception.code, "provider_indisponivel")
            self.assertEqual(launcher.chamadas, [])

    def test_profile_relativo_resolve_contra_raiz_independente_do_cwd(self):
        raiz_repo = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path.cwd()
            try:
                os.chdir(tmp)  # CWD fora da raiz: relativo NÃO pode seguir o CWD
                resolvido = resolver_profile_dir("data/browser-profile")
            finally:
                os.chdir(cwd)
        esperado = (raiz_repo / "data" / "browser-profile").resolve()
        self.assertEqual(resolvido, esperado)

    def test_profile_ponto_raiz_e_cwd_equivalente_recusados(self):
        raiz_repo = Path(__file__).resolve().parents[2]
        for bruto in (".", str(raiz_repo)):
            with self.subTest(bruto=bruto):
                with self.assertRaises(PlaywrightProviderError) as ctx:
                    resolver_profile_dir(bruto)
                self.assertEqual(ctx.exception.code, "provider_indisponivel")
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path.cwd()
            try:
                os.chdir(tmp)
                with self.assertRaises(PlaywrightProviderError) as ctx:
                    resolver_profile_dir(str(Path(tmp)))  # == CWD corrente
                self.assertEqual(ctx.exception.code, "provider_indisponivel")
            finally:
                os.chdir(cwd)

    def test_profile_principal_edge_recusado(self):
        with tempfile.TemporaryDirectory() as tmp:
            principal = Path(tmp) / "Microsoft" / "Edge" / "User Data"
            with mock.patch.dict(os.environ, {"LOCALAPPDATA": tmp}):
                for bruto in (str(principal), str(principal / "Default")):
                    with self.subTest(bruto=bruto):
                        with self.assertRaises(PlaywrightProviderError) as ctx:
                            resolver_profile_dir(bruto)
                        self.assertEqual(ctx.exception.code, "provider_indisponivel")

    def test_construir_recusa_profile_ponto_sem_launcher(self):
        launcher = LauncherFake(ContextoFake(PaginaFake()), PaginaFake())
        cfg = self._cfg(browser_profile_dir=".")
        with self.assertRaises(PlaywrightProviderError) as ctx:
            construir_provider_playwright(cfg, launcher=launcher,
                                          importavel=lambda: True)
        self.assertEqual(ctx.exception.code, "provider_indisponivel")
        self.assertEqual(launcher.chamadas, [])

    def test_ok_lazy_propaga_headless_e_channel_da_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            pagina = PaginaFake()
            launcher = LauncherFake(ContextoFake(pagina), pagina)
            cfg = self._cfg(browser_profile_dir=tmp, browser_headless=False,
                            browser_channel="chrome")
            provider = construir_provider_playwright(
                cfg, launcher=launcher, importavel=lambda: True)
            self.assertEqual(launcher.chamadas, [])  # lazy: ainda não abriu
            provider.navigate(DETALHE_URL, timeout_ms=1_000)
            # resolve() dos dois lados: no Windows o runner expõe o tmp em nome curto 8.3
            # (RUNNER~1) e o launcher o recebe resolvido (runneradmin) — mesmo diretório.
            self.assertEqual(Path(launcher.chamadas[0]["profile_dir"]).resolve(), Path(tmp).resolve())
            self.assertEqual(launcher.chamadas[0]["headless"], False)
            self.assertEqual(launcher.chamadas[0]["channel"], "chrome")


class ConfigBrowserPlaywrightTests(unittest.TestCase):
    def test_defaults_sem_secao(self):
        cfg = load_scraper_config(None)
        self.assertEqual(cfg.browser_profile_dir, "data/browser-profile")
        self.assertEqual(cfg.browser_channel, "msedge")
        self.assertTrue(cfg.browser_headless)
        # campos F1 pré-existentes intactos
        self.assertEqual(cfg.browser_port, 9222)

    def test_secao_valida(self):
        with tempfile.TemporaryDirectory() as tmp:
            caminho = Path(tmp) / "scraper.yaml"
            caminho.write_text(yaml.safe_dump({
                "browser": {"profile_dir": "data/perfil-x", "channel": "chrome",
                            "headless": False}}), encoding="utf-8")
            cfg = load_scraper_config(caminho)
            self.assertEqual(cfg.browser_profile_dir, "data/perfil-x")
            self.assertEqual(cfg.browser_channel, "chrome")
            self.assertFalse(cfg.browser_headless)

    def test_secao_invalida_nomeada_por_campo(self):
        casos = [
            ({"profile_dir": 123}, "browser.profile_dir"),
            ({"channel": ""}, "browser.channel"),
            ({"channel": 123}, "browser.channel"),
            ({"headless": "sim"}, "browser.headless"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            caminho = Path(tmp) / "scraper.yaml"
            for browser, campo in casos:
                with self.subTest(campo=campo, browser=browser):
                    caminho.write_text(yaml.safe_dump({"browser": browser}),
                                       encoding="utf-8")
                    with self.assertRaises(ScraperConfigError) as ctx:
                        load_scraper_config(caminho)
                    self.assertIn(campo, str(ctx.exception))


class RespostaHttpFake:
    def __init__(self, status=200, body=b"", headers=None):
        self.status = status
        self._body = body
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self._body


class OpenerFake:
    def __init__(self, resposta=None, erro=None):
        self.resposta = resposta or RespostaHttpFake()
        self.erro = erro
        self.chamadas: list[tuple] = []

    def __call__(self, request, timeout=None):
        self.chamadas.append((request, timeout))
        if self.erro is not None:
            raise self.erro
        return self.resposta


class OpenerDirectorFake:
    """Fake no estilo ``OpenerDirector`` real: NÃO chamável, só ``open``.

    Reproduz o bug live (``build_opener()`` guardado e chamado como função
    -> ``TypeError: ... not callable``): o fetcher tem de usar ``.open``.
    """

    def __init__(self, resposta=None, erro=None):
        self.resposta = resposta or RespostaHttpFake()
        self.erro = erro
        self.chamadas: list[tuple] = []

    def open(self, request, timeout=None):
        self.chamadas.append((request, timeout))
        if self.erro is not None:
            raise self.erro
        return self.resposta


class HttpFetcherTests(unittest.TestCase):
    def test_get_ua_browser_like_headers_timeout_e_text(self):
        opener = OpenerFake(RespostaHttpFake(
            200, "olá brief".encode("utf-8"), {"Content-Type": "text/plain"}))
        fetcher = HttpFetcher(opener=opener)
        resposta = fetcher.get("https://example.com/doc",
                               headers={"X-Test": "1"}, timeout_s=7)
        self.assertEqual(resposta.status, 200)
        self.assertEqual(resposta.text(), "olá brief")
        self.assertEqual(resposta.text("utf-8"), "olá brief")
        request, timeout = opener.chamadas[0]
        self.assertEqual(timeout, 7)
        self.assertTrue(request.get_header("User-agent").startswith("Mozilla/5.0"))
        self.assertEqual(request.get_header("X-test"), "1")

    def test_host_privado_recusado_antes_da_rede(self):
        opener = OpenerFake()
        fetcher = HttpFetcher(opener=opener)
        for url in ("http://127.0.0.1/x", "http://localhost/x",
                    "http://10.0.0.5/x", "http://172.16.1.1/x",
                    "http://192.168.1.1/x", "http://[::1]/x",
                    "http://foo.localhost/x", "http://0.0.0.0/x"):
            with self.subTest(url=url):
                with self.assertRaises(HttpFetcherError) as ctx:
                    fetcher.get(url)
                self.assertEqual(ctx.exception.code, "http_host_privado")
        self.assertEqual(opener.chamadas, [])  # opener nunca foi chamado

    def test_host_privado_formas_alternativas_recusado_pre_rede(self):
        opener = OpenerFake()
        fetcher = HttpFetcher(opener=opener)
        for url in ("http://169.254.169.254/latest/meta-data",
                    "http://2130706433/x", "http://127.1/x",
                    "http://0x7f000001/x", "http://[fe80::1]/x",
                    "http://[fd00::1]/x"):
            with self.subTest(url=url):
                with self.assertRaises(HttpFetcherError) as ctx:
                    fetcher.get(url)
                self.assertEqual(ctx.exception.code, "http_host_privado")
        self.assertEqual(opener.chamadas, [])  # opener nunca foi chamado

    def test_host_publico_numerico_decimal_segue(self):
        # 134744072 == 8.8.8.8 em decimal inteiro: inet_aton normaliza e o
        # host público não é confundido com privado (nem quebra por versão).
        opener = OpenerFake(RespostaHttpFake(200, b"ok"))
        fetcher = HttpFetcher(opener=opener)
        resposta = fetcher.get("http://134744072/x")
        self.assertEqual(resposta.status, 200)
        self.assertEqual(len(opener.chamadas), 1)

    def test_redirect_p_para_privado_recusado_sem_seguir(self):
        handler = _RedirectGuardHandler()
        req = urllib.request.Request("https://example.com/comeco")
        with self.assertRaises(HttpFetcherError) as ctx:
            handler.redirect_request(
                req, None, 302, "Found", {},
                "http://169.254.169.254/latest/meta-data")
        self.assertEqual(ctx.exception.code, "http_host_privado")
        with self.assertRaises(HttpFetcherError) as ctx:
            handler.redirect_request(
                req, None, 302, "Found", {}, "file:///etc/passwd")
        self.assertEqual(ctx.exception.code, "http_url_invalida")
        seguinte = handler.redirect_request(
            req, None, 302, "Found", {}, "https://example.com/fim")
        self.assertEqual(seguinte.full_url, "https://example.com/fim")

    def test_http_erro_vira_fetchresponse_com_status(self):
        erro = urllib.error.HTTPError(
            "https://example.com/x", 404, "Not Found", hdrs=None,
            fp=io.BytesIO(b"nao encontrado"))
        fetcher = HttpFetcher(opener=OpenerFake(erro=erro))
        resposta = fetcher.get("https://example.com/x")
        self.assertEqual((resposta.status, resposta.body), (404, b"nao encontrado"))

    def test_falha_de_rede_nomeada_sem_corpo(self):
        fetcher = HttpFetcher(opener=OpenerFake(
            erro=urllib.error.URLError("fake sem rede")))
        with self.assertRaises(HttpFetcherError) as ctx:
            fetcher.get("https://example.com/x")
        self.assertEqual(ctx.exception.code, "http_falha_fetch")

    def test_opener_diretor_open_devolve_fetchresponse_certo(self):
        # Forma do opener REAL (build_opener): só .open(request, timeout=).
        opener = OpenerDirectorFake(RespostaHttpFake(
            201, b"corpo da capa", {"Content-Type": "image/webp"}))
        fetcher = HttpFetcher(opener=opener)
        resposta = fetcher.get("https://example.com/capa.webp", timeout_s=9)
        self.assertEqual(resposta.status, 201)
        self.assertEqual(resposta.body, b"corpo da capa")
        self.assertEqual(resposta.headers, {"Content-Type": "image/webp"})
        self.assertEqual(len(opener.chamadas), 1)
        request, timeout = opener.chamadas[0]
        self.assertEqual(timeout, 9)
        self.assertEqual(request.full_url, "https://example.com/capa.webp")

    def test_opener_diretor_open_falha_de_rede_nomeada(self):
        for erro in (urllib.error.URLError("sem rede"), OSError("reset")):
            with self.subTest(erro=type(erro).__name__):
                fetcher = HttpFetcher(opener=OpenerDirectorFake(erro=erro))
                with self.assertRaises(HttpFetcherError) as ctx:
                    fetcher.get("https://example.com/x")
                self.assertEqual(ctx.exception.code, "http_falha_fetch")

    def test_opener_padrao_e_diretor_com_open_sem_rede(self):
        # Default concreto: build_opener() -> OpenerDirector com .open
        # (construir não toca a rede; só confere a forma).
        import urllib.request as _ur
        fetcher = HttpFetcher()
        self.assertIsInstance(fetcher._opener, _ur.OpenerDirector)
        self.assertTrue(callable(getattr(fetcher._opener, "open", None)))
        self.assertFalse(callable(fetcher._opener))

    def test_status_invalido_do_opener_vira_erro_nomeado(self):
        # int(status) blindado no mesmo caminho: status não-numérico (e
        # getcode() -> None) = http_falha_fetch nomeado, nunca Type/Value cru.
        fetcher = HttpFetcher(opener=OpenerDirectorFake(
            RespostaHttpFake("abc", b"x")))
        with self.assertRaises(HttpFetcherError) as ctx:
            fetcher.get("https://example.com/x")
        self.assertEqual(ctx.exception.code, "http_falha_fetch")

    def test_scheme_invalido_recusado_antes_da_rede(self):
        opener = OpenerFake()
        fetcher = HttpFetcher(opener=opener)
        with self.assertRaises(HttpFetcherError) as ctx:
            fetcher.get("ftp://example.com/x")
        self.assertEqual(ctx.exception.code, "http_url_invalida")
        self.assertEqual(opener.chamadas, [])


def _helpers_f10():
    try:
        from test_scraper_tick import RYAN, fetcher_padrao, montar_provider, payload
    except ImportError:  # roda como pacote tests.* a partir de app/
        from tests.test_scraper_tick import RYAN, fetcher_padrao, montar_provider, payload
    return RYAN, fetcher_padrao, montar_provider, payload


class CliTickLiveTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "campaigns"
        self.root.mkdir(parents=True)

    def _cfg_path(self, browser):
        caminho = Path(self._tmp.name) / "scraper.yaml"
        caminho.write_text(yaml.safe_dump(
            {"schema": "clippia/scraper-config/1", "browser": browser}),
            encoding="utf-8")
        return caminho

    def test_sem_perfil_ou_pacote_local_only_sem_invocar_launcher(self):
        from factories.scraper import cli

        chamadas: list[str] = []

        def playwright_fake(config):
            chamadas.append("playwright")
            raise PlaywrightProviderError(
                "provider_indisponivel", "provider_indisponivel: perfil ausente (fake)")

        def edge_fake(config):
            chamadas.append("edge")
            raise BrowserSessionError("browser_indisponivel", "CDP fora (fake)")

        cfg = self._cfg_path({"profile_dir": "nao-existe/browser-profile",
                              "channel": "msedge", "headless": True})
        saida = io.StringIO()
        with mock.patch.object(cli, "_construir_provider_edge", edge_fake), \
                mock.patch("scraper.sources.browser_playwright.construir_provider_playwright",
                           playwright_fake), redirect_stdout(saida):
            retorno = cli.cmd_tick(SimpleNamespace(dry_run=False),
                                   shelf_root=self.root, clock=_relogio,
                                   config_path=cfg)
        # a factory Playwright recusou ANTES de construir provider/launcher;
        # o fallback Edge (F1) também recusou -> só a parte local rodou.
        self.assertEqual(chamadas, ["playwright", "edge"])
        self.assertEqual(retorno["status"], "skipped_browser_unavailable")
        self.assertEqual(retorno["counters"]["skipped_browser_unavailable"], 1)
        self.assertIn("skipped_browser_unavailable", saida.getvalue())
        self.assertTrue((self.root / "index.yaml").is_file())

    def test_sem_perfil_factory_real_recusa_e_degrada_local(self):
        # Sem patch da factory Playwright: o perfil inexistente da config faz
        # construir_provider_playwright recusar antes de qualquer launcher.
        from factories.scraper import cli

        def edge_fake(config):
            raise BrowserSessionError("browser_indisponivel", "CDP fora (fake)")

        cfg = self._cfg_path({"profile_dir": str(Path(self._tmp.name) / "nada"),
                              "channel": "msedge", "headless": True})
        saida = io.StringIO()
        with mock.patch.object(cli, "_construir_provider_edge", edge_fake), \
                redirect_stdout(saida):
            retorno = cli.cmd_tick(SimpleNamespace(dry_run=False),
                                   shelf_root=self.root, clock=_relogio,
                                   config_path=cfg)
        self.assertEqual(retorno["status"], "skipped_browser_unavailable")
        self.assertIn("provider_indisponivel", saida.getvalue())

    def test_probe_falha_cai_para_edge_e_tick_roda(self):
        from factories.scraper import cli

        ryan, fetcher_padrao, montar_provider, payload = _helpers_f10()
        dados = payload(ryan, "Ryan Like")
        edge_provider = montar_provider([(ryan, dados, False)], {ryan: dados})
        pagina = PaginaFake()
        launcher_ruim = LauncherFake(
            ContextoFake(pagina), pagina,
            erro=RuntimeError("perfil travado (fake)"))
        prov_pw = PlaywrightBrowserProvider(
            Path("perfil-fake"), launcher=launcher_ruim, poll_interval_s=0.001)
        chamadas: list[str] = []

        def pw_fake(config):
            chamadas.append("playwright")
            return prov_pw

        def edge_fake(config):
            chamadas.append("edge")
            return edge_provider

        cfg = self._cfg_path({"profile_dir": "x"})
        saida = io.StringIO()
        with mock.patch.object(cli, "_construir_provider_edge", edge_fake), \
                mock.patch("scraper.sources.browser_playwright.construir_provider_playwright",
                           pw_fake), redirect_stdout(saida):
            retorno = cli.cmd_tick(
                SimpleNamespace(dry_run=False), shelf_root=self.root,
                clock=_relogio, config_path=cfg, fetcher=fetcher_padrao())
        self.assertEqual(chamadas, ["playwright", "edge"])  # probe falhou -> Edge
        self.assertEqual(retorno["status"], "ok")
        self.assertEqual(retorno["created"], [ryan])  # tick rodou a coleta live
        self.assertIn("Edge pareado", saida.getvalue())  # fallback declarado
        self.assertIn("fallback", saida.getvalue())
        self.assertEqual(len(launcher_ruim.chamadas), 1)  # probe: 1 tentativa

    def test_probe_ok_reusa_contexto_uma_abertura(self):
        from factories.scraper import cli
        from scraper.config import load_scraper_config

        pagina = PaginaFake()
        launcher = LauncherFake(ContextoFake(pagina), pagina)
        prov_pw = PlaywrightBrowserProvider(
            Path("perfil-fake"), launcher=launcher, poll_interval_s=0.001)

        def pw_fake(config):
            return prov_pw

        def edge_fake(config):
            raise AssertionError("Edge não devia ser tentado após probe ok")

        cfg = self._cfg_path({"profile_dir": "x"})
        with mock.patch.object(cli, "_construir_provider_edge", edge_fake), \
                mock.patch("scraper.sources.browser_playwright.construir_provider_playwright",
                           pw_fake):
            escolhido = cli._construir_provider_live(load_scraper_config(cfg))
        self.assertIs(escolhido, prov_pw)
        self.assertEqual(len(launcher.chamadas), 1)  # probe abriu o contexto
        prov_pw.navigate(DETALHE_URL, timeout_ms=1_000)
        self.assertEqual(len(launcher.chamadas), 1)  # reuso: launch 1× só
        prov_pw.close()

    def test_com_provider_fake_injetado_roda_a_coleta_sem_rede(self):
        from factories.scraper import cli

        ryan, fetcher_padrao, montar_provider, payload = _helpers_f10()
        dados = payload(ryan, "Ryan Like")
        provider = montar_provider([(ryan, dados, False)], {ryan: dados})
        saida = io.StringIO()
        with redirect_stdout(saida):
            retorno = cli.cmd_tick(
                SimpleNamespace(dry_run=False), shelf_root=self.root, clock=_relogio,
                config_path=self._cfg_path({"profile_dir": "x"}),
                provider_factory=lambda config: provider,
                fetcher=fetcher_padrao())
        self.assertEqual(retorno["status"], "ok")
        self.assertEqual(retorno["created"], [ryan])
        self.assertTrue((self.root / ryan / "campanha.yaml").is_file())

    def test_tick_live_passa_fetcher_concreto_quando_provider_e_live(self):
        from factories.scraper import cli

        ryan, fetcher_padrao, montar_provider, payload = _helpers_f10()
        dados = payload(ryan, "Ryan Like", com_doc=False, banner="")
        provider = montar_provider([(ryan, dados, False)], {ryan: dados})
        instancias: list = []

        class HttpRecording:
            def __init__(self, *args, **kwargs):
                instancias.append(self)
                self._fake = fetcher_padrao()

            def get(self, url, **kwargs):
                return self._fake.get(url, **kwargs)

        saida = io.StringIO()
        with mock.patch("scraper.sources.http.HttpFetcher", HttpRecording), \
                redirect_stdout(saida):
            retorno = cli.cmd_tick(
                SimpleNamespace(dry_run=False), shelf_root=self.root, clock=_relogio,
                config_path=self._cfg_path({"profile_dir": "x"}),
                provider_factory=lambda config: provider)
        self.assertEqual(len(instancias), 1)  # HttpFetcher concreto montado no tick
        self.assertEqual(retorno["created"], [ryan])


class ProviderLoginFake:
    def __init__(self):
        self.navegadas: list[str] = []
        self.close_calls = 0

    def navigate(self, url, *, timeout_ms=30_000):
        self.navegadas.append(url)

    def close(self):
        self.close_calls += 1


class CliLoginTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.perfil = Path(self._tmp.name) / "perfil"
        self.cfg = Path(self._tmp.name) / "scraper.yaml"
        self.cfg.write_text(yaml.safe_dump({
            "schema": "clippia/scraper-config/1",
            "browser": {"profile_dir": str(self.perfil), "channel": "msedge",
                        "headless": True}}), encoding="utf-8")

    def test_login_abre_headed_espera_enter_e_fecha(self):
        from factories.scraper import cli

        fake = ProviderLoginFake()
        fabrica_chamadas: list[dict] = []
        prompts: list[str] = []

        def fabrica(profile_dir, *, headless, channel):
            fabrica_chamadas.append({"profile_dir": profile_dir,
                                     "headless": headless, "channel": channel})
            return fake

        def entrada(prompt=""):
            prompts.append(prompt)
            return ""

        saida = io.StringIO()
        with redirect_stdout(saida):
            retorno = cli.cmd_login(
                SimpleNamespace(), config_path=self.cfg,
                provider_factory=fabrica, input_fn=entrada)
        self.assertEqual(fabrica_chamadas, [{
            "profile_dir": str(self.perfil), "headless": False, "channel": "msedge"}])
        self.assertEqual(fake.navegadas, [LOGIN_URL])
        self.assertEqual(len(prompts), 1)
        self.assertEqual(fake.close_calls, 1)
        self.assertIn("clippia scraper tick", saida.getvalue())
        self.assertEqual(retorno["perfil"], str(self.perfil))
        self.assertEqual(retorno["url"], LOGIN_URL)

    def test_login_fecha_mesmo_com_eof_no_input(self):
        from factories.scraper import cli

        fake = ProviderLoginFake()

        def entrada(prompt=""):
            raise EOFError

        with redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                cli.cmd_login(SimpleNamespace(), config_path=self.cfg,
                              provider_factory=lambda profile_dir, *, headless, channel: fake,
                              input_fn=entrada)
        self.assertIn("entrada encerrada", str(ctx.exception))
        self.assertEqual(fake.close_calls, 1)

    def test_login_sem_pacote_e_erro_nomeado_sem_prompt(self):
        from factories.scraper import cli

        prompts: list[str] = []
        with mock.patch.dict(sys.modules, {"playwright": None,
                                           "playwright.sync_api": None}):
            with redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit) as ctx:
                    cli.cmd_login(
                        SimpleNamespace(), config_path=self.cfg,
                        input_fn=lambda prompt="": prompts.append(prompt) or "")
        self.assertIn("provider_indisponivel", str(ctx.exception))
        self.assertEqual(prompts, [])  # nunca chegou a pedir o Enter


if __name__ == "__main__":
    unittest.main()
