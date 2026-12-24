"""Adaptador standalone ``BrowserProvider`` via extensão browse (CLI ``browse``).

Sessão do navegador REAL do usuário, já logada no Content Rewards (mesma
sessão dos ``fetch`` same-origin de ``factories/campaign/crsubmit.py``):
abre uma aba nova em grupo, navega 1x para aquecer origem/sessão e faz
``fetch`` dentro da página (``credentials: include`` — cookie nunca lido,
nunca sai da página). Nenhum HTML/DOM como fonte de dados: o transporte é
``fetch_json`` (GET, ou POST com ``payload``).

O CLI ``browse`` trunca o resultado de ``eval`` em ~100k caracteres, então
o corpo da resposta fica guardado em variável da página e é remontado em
fatias de 60k code points (``_fetch_em_fatias``); o unwrap de string JSON
vem em ``_extrair_json_saida``. Erros HTTP/JSON viram erro nomeado
(``browser_http_<status>`` / ``browser_json_invalido``) e o corpo da
resposta nunca entra na mensagem. Desconexão da extensão vira recusa
nomeada ``provider_indisponivel`` em ``construir_provider_browse`` (probe
``browse status --json``, sem abrir aba).

Especificação: ``docs/prds/scraper-campanhas/requisicoes-api.md``.
"""
from __future__ import annotations

import json
import subprocess
import time
from typing import Any, Callable, Mapping, Sequence

BROWSE_CMD = "browse"
GRUPO_PADRAO = "clippia-scraper"
_FATIA = 60_000  # code points por fatia remontada (CLI trunca eval em ~100k)


class BrowseProviderError(RuntimeError):
    """Falha nomeada do adaptador browse; ``code`` é estável p/ log/testes.

    Para extensão desconectada o ``code`` é ``provider_indisponivel`` e a
    mensagem começa com ``provider_indisponivel:<detalhe sem segredo>``.
    Corpos de resposta HTTP nunca entram na mensagem (só o status).
    """

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


def _provider_indisponivel(detalhe: str) -> BrowseProviderError:
    return BrowseProviderError(
        "provider_indisponivel", f"provider_indisponivel: {detalhe}")


def _extrair_json_saida(texto: Any):
    """Parseia a saída do CLI browse: JSON inteiro, senão última linha JSON.

    Espelho de ``factories/campaign/crsubmit._extrair_json_saida`` (o
    scraper não importa factories): o ``eval`` devolve o valor já
    parseado (número, string, dict...); texto que não é JSON volta cru.
    """
    t = str(texto or "").strip()
    if not t:
        return None
    try:
        return json.loads(t)
    except ValueError:
        for linha in reversed(t.splitlines()):
            linha = linha.strip()
            if not linha:
                continue
            try:
                return json.loads(linha)
            except ValueError:
                continue
    return t


def browse_conectado(browse_cmd: str = BROWSE_CMD, run=None, timeout: float = 10.0) -> bool:
    """True se o relay browse está conectado a um browser real (extensão)."""
    run = run or subprocess.run
    cmd = [browse_cmd or BROWSE_CMD, "status", "--json"]
    try:
        p = run(cmd, capture_output=True, text=True, timeout=timeout)
    except Exception:
        return False
    if getattr(p, "returncode", 1) != 0:
        return False
    data = _extrair_json_saida(getattr(p, "stdout", ""))
    return bool(isinstance(data, dict) and data.get("connected"))


class BrowseExtensionProvider:
    """``BrowserProvider`` sobre a extensão browse: aba própria, fecha no fim.

    Nenhum perfil dedicado nem porta debug: usa a sessão já logada do
    navegador real. ``run`` é a costura de teste (default ``subprocess.run``).
    """

    def __init__(self, grupo: str = GRUPO_PADRAO, browse_cmd: str = BROWSE_CMD,
                 timeout_s: float = 60.0, run: Callable | None = None):
        self.grupo = str(grupo or GRUPO_PADRAO)
        self.browse_cmd = browse_cmd or BROWSE_CMD
        self.timeout_s = float(timeout_s)
        self._run = run or subprocess.run
        self._tab = None
        self._abrir_tab()

    # -- transporte CLI ---------------------------------------------------
    def _chamar(self, *args: str, timeout: float | None = None):
        timeout = self.timeout_s if timeout is None else float(timeout)
        cmd = [self.browse_cmd, *args]
        try:
            p = self._run(cmd, capture_output=True, text=True,
                          timeout=max(10.0, timeout + 10.0))
        except FileNotFoundError as e:
            raise _provider_indisponivel(
                f"comando {self.browse_cmd!r} não encontrado no PATH") from e
        except subprocess.TimeoutExpired as e:
            raise BrowseProviderError(
                "browser_timeout",
                f"browse demorou demais: {' '.join(str(a) for a in args[:2])}") from e
        out = (getattr(p, "stdout", "") or "").strip()
        err = (getattr(p, "stderr", "") or "").strip()
        if getattr(p, "returncode", 1) != 0:
            msg = err or out or f"exit {getattr(p, 'returncode', '?')}"
            raise BrowseProviderError(
                "browser_falhou",
                f"browse ({' '.join(str(a) for a in args[:2])}) falhou: {msg[:300]}")
        if not out:
            return None
        return _extrair_json_saida(out)

    def _abrir_tab(self) -> None:
        res = self._chamar("tabs", "new", "--url", "about:blank",
                           "--group", self.grupo, "--keepOpen", timeout=30)
        tab = res.get("tab") if isinstance(res, dict) else None
        if tab is None:
            raise BrowseProviderError(
                "browser_sem_aba",
                f"browse não devolveu id da aba nova: {str(res)[:200]}")
        self._tab = tab

    def _avaliar(self, expressao: str, timeout_s: float = 60.0):
        if self._tab is None:
            raise BrowseProviderError(
                "browser_sem_aba", "browse (extensão): aba não está aberta")
        return self._chamar("eval", "--tab", str(self._tab),
                            "--expression", str(expressao),
                            "--timeout", str(int(timeout_s * 1000)),
                            timeout=timeout_s)

    # -- BrowserProvider ----------------------------------------------------
    def navigate(self, url: str, *, timeout_ms: int = 30_000) -> None:
        if self._tab is None:
            raise BrowseProviderError(
                "browser_sem_aba", "browse (extensão): aba não está aberta")
        self._chamar("navigate", "--tab", str(self._tab), "--url", str(url),
                     "--waitUntil", "load",
                     "--timeout", str(int(timeout_ms)),
                     timeout=max(timeout_ms, 1) / 1000.0)

    def inner_text(self, selector: str = "body") -> str:
        valor = self._avaliar(
            f"(document.querySelector({json.dumps(selector)})?.innerText ?? \"\")",
            timeout_s=15.0)
        return valor if isinstance(valor, str) else ""

    def html(self, selector: str = "body") -> str:
        valor = self._avaliar(
            f"(document.querySelector({json.dumps(selector)})?.outerHTML ?? \"\")",
            timeout_s=15.0)
        return valor if isinstance(valor, str) else ""

    def links(self, selector: str = "a") -> list[dict[str, str]]:
        valor = self._avaliar(
            f"[...document.querySelectorAll({json.dumps(selector)})]"
            ".map(a => ({href: a.href, text: (a.innerText || \"\").trim()}))",
            timeout_s=15.0)
        if not isinstance(valor, list):
            return []
        return [{"href": str(i.get("href") or ""), "text": str(i.get("text") or "")}
                for i in valor if isinstance(i, Mapping)]

    def wait_for(self, selector: str, *, timeout_ms: int = 30_000) -> None:
        deadline = time.monotonic() + max(timeout_ms, 0) / 1000.0
        expr = f"Boolean(document.querySelector({json.dumps(selector)}))"
        while True:
            if self._avaliar(expr, timeout_s=5.0):
                return
            if time.monotonic() >= deadline:
                raise TimeoutError(f"seletor não apareceu em {timeout_ms}ms: {selector}")
            time.sleep(0.1)

    def wait_for_text(self, text: str | Sequence[str], *, timeout_ms: int = 30_000) -> None:
        itens = [text] if isinstance(text, str) else [str(t) for t in text]
        if not itens:
            raise TimeoutError("wait_for_text sem nenhum texto candidato")
        deadline = time.monotonic() + max(timeout_ms, 0) / 1000.0
        expr = (f"({json.dumps(itens, ensure_ascii=False)}).some("
                't => (document.body?.innerText || "").includes(t))')
        while True:
            if self._avaliar(expr, timeout_s=5.0):
                return
            if time.monotonic() >= deadline:
                raise TimeoutError(f"texto não apareceu em {timeout_ms}ms: {itens}")
            time.sleep(0.1)

    def _fetch_em_fatias(self, url: str, opcoes: Mapping[str, Any],
                         timeout_s: float = 30.0) -> tuple[int, str]:
        """Fetch na página guardando o corpo; remonta em fatias de 60k.

        O ``eval`` do CLI trunca em ~100k caracteres: a 1ª chamada só
        guarda status+corpo em variáveis da página e devolve o tamanho;
        as fatias vêm de ``slice`` subsequentes (mesma unidade JS).
        """
        expressao = (
            "(async()=>{"
            f"const r=await fetch({json.dumps(url)},"
            f"{json.dumps(opcoes, ensure_ascii=False)});"
            "window.__clippia_status=r.status;"
            "window.__clippia_corpo=await r.text();"
            "return {status:r.status,len:window.__clippia_corpo.length};"
            "})()")
        try:
            res = self._avaliar(expressao, timeout_s=timeout_s)
            if isinstance(res, str):  # unwrap de string JSON, se vier crua
                try:
                    res = json.loads(res)
                except ValueError:
                    res = None
            if not isinstance(res, Mapping) or "status" not in res or "len" not in res:
                raise BrowseProviderError(
                    "browser_resposta_invalida",
                    f"fetch_json sem status/len: {url}")
            status, total = int(res["status"]), int(res["len"])
            partes: list[str] = []
            for inicio in range(0, total, _FATIA):
                fim = min(inicio + _FATIA, total)
                pedaco = self._avaliar(
                    f"window.__clippia_corpo.slice({inicio},{fim})",
                    timeout_s=timeout_s)
                if not isinstance(pedaco, str):
                    raise BrowseProviderError(
                        "browser_resposta_invalida",
                        f"fetch_json: fatia {inicio}:{fim} não voltou como string: {url}")
                partes.append(pedaco)
            return status, "".join(partes)
        finally:
            try:
                self._avaliar(
                    "delete window.__clippia_corpo; delete window.__clippia_status",
                    timeout_s=5.0)
            except Exception:
                pass

    def fetch_json(self, url: str, payload: Mapping[str, Any] | None = None) -> Any:
        """GET (``payload=None``) ou POST JSON na sessão logada; devolve parseado."""
        opcoes: dict[str, Any] = {
            "method": "GET" if payload is None else "POST",
            "credentials": "include",
            "headers": {"Accept": "application/json"},
        }
        if payload is not None:
            opcoes["headers"]["Content-Type"] = "application/json"
            opcoes["body"] = json.dumps(payload, ensure_ascii=False)
        status, corpo = self._fetch_em_fatias(url, opcoes, timeout_s=30.0)
        if status >= 400:
            raise BrowseProviderError(
                f"browser_http_{status}", f"fetch_json {url} respondeu HTTP {status}")
        try:
            return json.loads(corpo)
        except ValueError as exc:
            raise BrowseProviderError(
                "browser_json_invalido", f"fetch_json {url}: corpo não é JSON") from exc

    def close(self) -> None:
        tab = self._tab
        self._tab = None
        if tab is None:
            return
        try:
            self._chamar("tabs", "close", "--tab", str(tab), timeout=15)
        except Exception:
            pass

    def __enter__(self) -> "BrowseExtensionProvider":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


def construir_provider_browse(grupo: str = GRUPO_PADRAO, browse_cmd: str = BROWSE_CMD,
                              timeout_s: float = 60.0, run: Callable | None = None,
                              **_kw: Any) -> BrowseExtensionProvider:
    """Provider browse já conectado (aba aberta na sessão logada).

    Sem extensão conectada, recusa nomeada ``provider_indisponivel`` —
    e nenhuma aba é aberta (probe primeiro, efeito depois).
    """
    if not browse_conectado(browse_cmd, run=run):
        raise _provider_indisponivel("extensão browse não conectada")
    return BrowseExtensionProvider(
        grupo=grupo, browse_cmd=browse_cmd, timeout_s=timeout_s, run=run)
