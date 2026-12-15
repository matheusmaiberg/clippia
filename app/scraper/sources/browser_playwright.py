"""Adaptador standalone ``BrowserProvider`` via Playwright (F12, D13).

Perfil dedicado Chromium/Edge (``launch_persistent_context``): distinto do
Edge pareado do usuário (``browser_edge.py``, F1/CDP) e do perfil principal —
a sessão do CR vive só neste diretório, feito pelo login manual e headed de
``clippia scraper login`` (nenhuma credencial é digitada por código).

O pacote ``playwright`` é importado **só dentro** do launcher default (lazy):
módulo importável sem o pacote instalado; a ausência vira
``PlaywrightProviderError`` nomeado (``provider_indisponivel:<detalhe>``) na
primeira uso, nunca no import. Nenhuma tentativa é repetida em loop: uma
chamada de launcher por abertura, um ``goto`` por ``navigate`` e um ``fetch``
por ``fetch_json`` — sessão expirada/perfil travado viram erro nomeado que o
tick já traduz (``coleta_falhou:<id>:<code>`` / ``skipped_browser_unavailable``).
"""
from __future__ import annotations

import importlib.util
import json
import os
import time
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import urlparse

ORIGEM_PADRAO = "https://contentrewards.com"
LOGIN_URL = f"{ORIGEM_PADRAO}/login"
_POLL_PADRAO_S = 0.1


class PlaywrightProviderError(RuntimeError):
    """Falha nomeada do adaptador Playwright; ``code`` é estável p/ log/testes.

    Para pacote ausente/perfil indisponível o ``code`` é
    ``provider_indisponivel`` e a mensagem começa com
    ``provider_indisponivel:<detalhe sem segredo>``. Corpos de resposta HTTP
    nunca entram na mensagem (só o status).
    """

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


def _provider_indisponivel(detalhe: str) -> PlaywrightProviderError:
    return PlaywrightProviderError(
        "provider_indisponivel", f"provider_indisponivel: {detalhe}")


def _raiz_repo() -> Path:
    """Raiz do repo derivada deste arquivo (``app/scraper/sources/`` → raiz)."""
    return Path(__file__).resolve().parents[3]


def _perfil_principal_edge() -> Path | None:
    """Espelho da guarda de ``browser_edge.py`` (``%LOCALAPPDATA%\\...\\User Data``)."""
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        return None
    return Path(local) / "Microsoft" / "Edge" / "User Data"


def resolver_profile_dir(profile_dir: object) -> Path:
    """Resolve+valida o ``profile_dir`` dedicado (helper único F12 fix round 1).

    Relativo resolve contra a RAIZ DO REPO (nunca o CWD — schtasks/tick fora
    da raiz não acham o perfil do login); ``%VAR%``/``~`` expandidos antes.
    Recusa nomeada (``provider_indisponivel``) antes de lançar: vazio, raiz
    do repo, diretório corrente equivalente e perfil principal do Edge (ou
    descendente dele). Usado por este provider, pela factory do tick
    (``construir_provider_playwright``) e pelo login (factory padrão).
    """
    bruto = str(profile_dir or "").strip()
    if not bruto:
        raise _provider_indisponivel(
            "browser.profile_dir vazio — rode clippia scraper login")
    expandido = Path(os.path.expandvars(os.path.expanduser(bruto)))
    resolvido = (expandido if expandido.is_absolute()
                 else _raiz_repo() / expandido).resolve()
    raiz = _raiz_repo().resolve()
    if resolvido == raiz:
        raise _provider_indisponivel(
            "browser.profile_dir é a raiz do repo; recusado")
    if resolvido == Path.cwd().resolve():
        raise _provider_indisponivel(
            "browser.profile_dir é o diretório corrente; recusado")
    principal = _perfil_principal_edge()
    if principal is not None and resolvido.is_relative_to(principal.resolve()):
        raise _provider_indisponivel(
            "browser.profile_dir é o perfil principal do Edge do usuário "
            "(ou descendente dele); recusado")
    return resolvido


def playwright_importavel() -> bool:
    """True se o pacote ``playwright`` está importável (sem importá-lo aqui)."""
    try:
        return importlib.util.find_spec("playwright") is not None
    except (ImportError, ValueError):
        return False


def _launcher_padrao(profile_dir, *, headless: bool, channel: str):
    """Abre o contexto persistente; devolve ``(contexto, página, handle_pw)``.

    Único lugar do módulo que importa ``playwright`` (lazy de propósito):
    pacote ausente = ``provider_indisponivel`` nomeado, sem segredo.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise _provider_indisponivel(
            "pacote playwright ausente — instale com: "
            f"py -3.12 -m pip install playwright ({type(exc).__name__})") from exc
    pw = sync_playwright().start()
    try:
        context = pw.chromium.launch_persistent_context(
            user_data_dir=str(profile_dir), channel=channel, headless=headless)
    except BaseException:
        try:
            pw.stop()
        except Exception:
            pass
        raise
    page = context.pages[0] if context.pages else context.new_page()
    return context, page, pw


class PlaywrightBrowserProvider:
    """``BrowserProvider`` concreto sobre Playwright (contrato em ``ports.py:12``).

    ``launcher(profile_dir, *, headless, channel)`` injetável devolve
    ``(contexto, página)``, ``(contexto, página, handle)`` (handle com
    ``stop()`` opcional, p/ encerrar o driver do launcher default) ou só o
    contexto (a página única vem de ``context.pages[0]``/``new_page()``).
    A abertura é lazy (primeiro uso) e a página é reutilizada até o ``close``.
    """

    def __init__(self, profile_dir: Path | str, *, headless: bool = True,
                 channel: str = "msedge",
                 launcher: Callable[..., Any] | None = None,
                 poll_interval_s: float = _POLL_PADRAO_S):
        self._profile_dir = Path(profile_dir) if str(profile_dir or "").strip() else None
        self._headless = bool(headless)
        self._channel = str(channel or "msedge")
        self._launcher = launcher
        self._poll_s = max(float(poll_interval_s), 0.001)
        self._context: Any = None
        self._page: Any = None
        self._handle: Any = None

    # -- sessão ---------------------------------------------------------------
    def _garantir_pagina(self):
        if self._page is not None:
            return self._page
        if self._profile_dir is None:
            raise _provider_indisponivel(
                "profile_dir vazio — rode clippia scraper login")
        # Resolução única (relativo → raiz do repo; "."/raiz/perfil principal
        # do Edge recusados) ANTES de lançar — nunca contexto no lugar errado.
        profile_dir = resolver_profile_dir(self._profile_dir)
        launcher = self._launcher or _launcher_padrao
        try:
            resultado = launcher(
                profile_dir, headless=self._headless, channel=self._channel)
        except PlaywrightProviderError:
            raise
        except ImportError as exc:
            raise _provider_indisponivel(
                f"pacote playwright ausente ({type(exc).__name__})") from exc
        except Exception as exc:
            # Perfil travado por instância anterior, canal/binário ausente etc.:
            # um único erro nomeado, sem retry — reabrir é do próximo tick/login.
            raise _provider_indisponivel(
                f"launcher falhou ({type(exc).__name__}): {str(exc)[:200]}") from exc
        context, page, handle = self._normalizar(resultado)
        self._context, self._page, self._handle = context, page, handle
        return self._page

    def garantir_contexto(self) -> None:
        """Probe de abertura: garante o contexto aberto e o MANTÉM aberto p/ reuso.

        A factory do tick sonda com isto na construção (F12 fix round 1):
        sucesso = provider selecionado com o contexto já quente (um launch só
        entre probe e primeiro uso); falha nomeada = descartar e cair p/ o
        Edge pareado, nunca selecionar provider quebrado em silêncio.
        """
        self._garantir_pagina()

    @staticmethod
    def _normalizar(resultado: Any):
        if isinstance(resultado, tuple):
            if len(resultado) == 3:
                context, page, handle = resultado
            elif len(resultado) == 2:
                context, page = resultado
                handle = None
            else:
                raise PlaywrightProviderError(
                    "browser_resposta_invalida",
                    f"launcher devolveu tupla de {len(resultado)} itens")
        else:
            context, handle = resultado, None
            page = context.pages[0] if getattr(context, "pages", None) else None
        if page is None:
            page = context.new_page()
        return context, page, handle

    def close(self) -> None:
        """Fecha contexto/handle uma única vez; idempotente e seguro sem abrir."""
        context, handle = self._context, self._handle
        self._context = self._page = self._handle = None
        if context is not None:
            try:
                context.close()
            except Exception:
                pass
        if handle is not None:
            try:
                parar = getattr(handle, "stop", None)
                if callable(parar):
                    parar()
                elif callable(handle):
                    handle()
            except Exception:
                pass

    def __enter__(self) -> "PlaywrightBrowserProvider":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # -- porta BrowserProvider --------------------------------------------------
    def navigate(self, url: str, *, timeout_ms: int = 30_000) -> None:
        """Navega uma vez (``wait_until="commit"``); falha vira erro nomeado."""
        page = self._garantir_pagina()
        try:
            page.goto(url, wait_until="commit", timeout=timeout_ms)
        except Exception as exc:
            raise PlaywrightProviderError(
                "browser_navegacao_falhou",
                f"navigate falhou ({type(exc).__name__}): {url}") from exc

    def _avaliar(self, expression: str) -> Any:
        return self._garantir_pagina().evaluate(expression)

    def inner_text(self, selector: str = "body") -> str:
        valor = self._avaliar(
            f"(document.querySelector({json.dumps(selector)})?.innerText ?? \"\")")
        return valor if isinstance(valor, str) else ""

    def links(self, selector: str = "a") -> list[dict[str, str]]:
        valor = self._avaliar(
            "Array.from(document.querySelectorAll("
            f"{json.dumps(selector)})).map(a => ({{"
            'href: a.href || a.getAttribute("href") || "", '
            'text: a.innerText || a.textContent || ""}))')
        if not isinstance(valor, list):
            return []
        return [
            {"href": str(item.get("href", "")), "text": str(item.get("text", ""))}
            for item in valor if isinstance(item, Mapping)
        ]

    def wait_for(self, selector: str, *, timeout_ms: int = 30_000) -> None:
        """Espera o seletor presente, com poll limitado ao ``timeout_ms``."""
        expressao = f"Boolean(document.querySelector({json.dumps(selector)}))"
        deadline = time.monotonic() + max(timeout_ms, 0) / 1000.0
        while True:
            if self._avaliar(expressao):
                return
            if time.monotonic() >= deadline:
                raise TimeoutError(f"seletor não apareceu em {timeout_ms}ms: {selector}")
            time.sleep(min(self._poll_s, max(deadline - time.monotonic(), 0.001)))

    def html(self, selector: str = "body") -> str:
        """``body`` = ``page.content()``; outro seletor = ``outerHTML`` via evaluate."""
        page = self._garantir_pagina()
        if selector == "body":
            valor = page.content()
            return valor if isinstance(valor, str) else ""
        valor = self._avaliar(
            f"(document.querySelector({json.dumps(selector)})?.outerHTML ?? \"\")")
        return valor if isinstance(valor, str) else ""

    def _garantir_origem_cr(self) -> None:
        """Fetch precisa rodar na origem do CR (cookies da sessão dedicada).

        Página fora de ``contentrewards.com`` (inclusive ``about:blank`` de
        abertura preguiçosa) navega uma vez p/ a home do site antes do fetch.
        """
        page = self._garantir_pagina()
        host = (urlparse(getattr(page, "url", "") or "").hostname or "").lower()
        if host == "contentrewards.com" or host.endswith(".contentrewards.com"):
            return
        self.navigate(ORIGEM_PADRAO)

    def fetch_json(self, url: str, payload: Mapping[str, Any] | None = None) -> Any:
        """GET (``payload=None``) ou POST JSON na sessão logada; devolve parseado.

        Não-2xx e JSON inválido viram erro nomeado com o código — o corpo da
        resposta nunca entra na mensagem.
        """
        self._garantir_origem_cr()
        opcoes: dict[str, Any] = {
            "method": "GET" if payload is None else "POST",
            "credentials": "include",
            "headers": {"Accept": "application/json"},
        }
        if payload is not None:
            opcoes["headers"]["Content-Type"] = "application/json"
            opcoes["body"] = json.dumps(payload, ensure_ascii=False)
        expressao = (
            "(async()=>{"
            f"const r=await fetch({json.dumps(url)},{json.dumps(opcoes, ensure_ascii=False)});"
            "return {status:r.status,body:await r.text()};"
            "})()")
        try:
            resposta = self._avaliar(expressao)
        except Exception as exc:
            raise PlaywrightProviderError(
                "browser_falha_fetch",
                f"fetch_json falhou ({type(exc).__name__}): {url}") from exc
        if not isinstance(resposta, Mapping) or "body" not in resposta:
            raise PlaywrightProviderError(
                "browser_resposta_invalida", f"fetch_json sem status/body: {url}")
        status = resposta.get("status")
        if isinstance(status, bool) or not isinstance(status, int):
            raise PlaywrightProviderError(
                "browser_resposta_invalida", f"fetch_json sem status inteiro: {url}")
        if not 200 <= status < 300:
            raise PlaywrightProviderError(
                f"browser_http_{status}", f"fetch_json {url} respondeu HTTP {status}")
        try:
            return json.loads(str(resposta["body"]))
        except ValueError as exc:
            raise PlaywrightProviderError(
                "browser_json_invalido", f"fetch_json {url}: corpo não é JSON") from exc

    def wait_for_text(self, text: str | Sequence[str], *, timeout_ms: int = 30_000) -> None:
        """Espera qualquer texto (str ou sequência) ficar visível; timeout nomeado."""
        itens = [text] if isinstance(text, str) else [str(t) for t in text]
        if not itens:
            raise TimeoutError("wait_for_text sem nenhum texto candidato")
        expressao = (
            f"({json.dumps(itens, ensure_ascii=False)}).some("
            't => (document.body?.innerText || "").includes(t))')
        deadline = time.monotonic() + max(timeout_ms, 0) / 1000.0
        while True:
            if self._avaliar(expressao):
                return
            if time.monotonic() >= deadline:
                raise TimeoutError(f"texto não apareceu em {timeout_ms}ms: {itens}")
            time.sleep(min(self._poll_s, max(deadline - time.monotonic(), 0.001)))


def construir_provider_playwright(
    config: Any, *, launcher: Callable[..., Any] | None = None,
    importavel: Callable[[], bool] | None = None) -> PlaywrightBrowserProvider:
    """Monta o provider standalone a partir de ``ScraperConfig`` (lazy, sem abrir).

    Recusa nomeada (``provider_indisponivel``) **antes** de construir qualquer
    coisa quando: ``browser.profile_dir`` vazio, perfil dedicado inexistente
    em disco (primeiro acesso é o ``scraper login``, headed) ou pacote
    ``playwright`` não importável. Com ``launcher`` injetado (testes/smoke) a
    sonda do pacote é dispensada — o fake não precisa do pacote real.
    """
    profile_dir = str(getattr(config, "browser_profile_dir", "") or "").strip()
    if not profile_dir:
        raise _provider_indisponivel(
            "browser.profile_dir vazio — rode clippia scraper login")
    resolvido = resolver_profile_dir(profile_dir)
    if not resolvido.is_dir():
        raise _provider_indisponivel(
            f"perfil dedicado ausente em {resolvido} — rode clippia scraper login")
    # Sonda explícita vence; sem sonda, só sonda o pacote real quando não há
    # launcher injetado (o fake de teste dispensa o pacote de verdade).
    if importavel is not None:
        disponivel = bool(importavel())
    elif launcher is None:
        disponivel = playwright_importavel()
    else:
        disponivel = True
    if not disponivel:
        raise _provider_indisponivel(
            "pacote playwright ausente — instale com: "
            "py -3.12 -m pip install playwright")
    return PlaywrightBrowserProvider(
        resolvido,
        headless=bool(getattr(config, "browser_headless", True)),
        channel=str(getattr(config, "browser_channel", "msedge") or "msedge"),
        launcher=launcher)
