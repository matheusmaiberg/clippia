"""``HttpFetcher`` concreto da porta ``Fetcher`` via urllib (F12).

GET simples p/ briefs/materiais públicos (sem cookies/sessão do browser —
isso é a porta ``BrowserProvider``): UA browser-like, headers do chamador por
cima dos defaults, status HTTP devolvido como ``FetchResponse`` (quem chama
decide o que é erro, como nos fakes F4). Host privado/loopback **literal** é
recusado nomeado antes de qualquer rede.

O bloqueio de host privado espelha deliberadamente a seleção lexical da F4
(``_host_privado`` em ``sources/contentrewards.py``): duplicação mínima
documentada em vez de importar um helper privado de outro módulo de fonte —
se um dia houver helper público compartilhado, os dois passam a delegar.
Só o literal é checado (sem resolver DNS); cada redirect do opener default é
revalidado pelo ``_RedirectGuardHandler`` (privado/link-local/metadata ou
forma numérica alternativa = recusa nomeada sem seguir — F12 fix round 1).
"""
from __future__ import annotations

import ipaddress
import re
import socket
import urllib.error
import urllib.request
from typing import Mapping
from urllib.parse import urlparse

from ..ports import FetchResponse

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

# Espelho da lista F4 (contentrewards._PRIVATE_NETS/_host_privado) — ver docstring.
_PRIVATE_NETS = tuple(
    ipaddress.ip_network(cidr)
    for cidr in (
        "127.0.0.0/8",
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "169.254.0.0/16",  # link-local (inclui metadata 169.254.169.254)
        "::1/128",
        "fe80::/10",  # link-local IPv6
        "fc00::/7",  # unique-local IPv6
        "0.0.0.0/32",
    )
)

# Host "parece numérico" (decimal inteiro, dotted curto, hex): inet_aton
# normaliza as formas alternativas antes da checagem das redes.
_HOST_NUMERICO_RE = re.compile(r"^[0-9][0-9a-fA-FxX.]*$")


class HttpFetcherError(RuntimeError):
    """Falha nomeada do fetch HTTP; ``code`` é estável para log/testes."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


def _ip_do_host(host: str):
    """IP do literal, normalizando formas numéricas via ``inet_aton``.

    ``2130706433`` (127.0.0.1 decimal), ``127.1`` (dotted curto) e
    ``0x7f000001`` (hex) são o mesmo loopback p/ o resolvedor — checar só o
    dotted completo deixaria bypass. Nome DNS comum não casa o regex e
    segue ``None`` (sem resolver DNS, por desenho).
    """
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        pass
    if _HOST_NUMERICO_RE.fullmatch(host):
        try:
            return ipaddress.ip_address(socket.inet_aton(host))
        except (OSError, ValueError):
            return None
    return None


def _host_privado(hostname: str) -> bool:
    """True p/ localhost e IPs literais loopback/privados/não-especificados."""
    host = (hostname or "").strip().lower().strip("[]")
    if host in {"localhost", "::1", "0.0.0.0"} or host.endswith(".localhost"):
        return True
    ip = _ip_do_host(host)
    if ip is None:
        return False
    return any(ip.version == net.version and ip in net for net in _PRIVATE_NETS)


class _RedirectGuardHandler(urllib.request.HTTPRedirectHandler):
    """Revalida CADA salto de redirect com o mesmo ``_host_privado`` endurecido.

    Destino privado/link-local/metadata (ou forma numérica dele) ou esquema
    não-http(s) = ``HttpFetcherError`` nomeado sem seguir o redirect.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urlparse(newurl or "")
        host = (parsed.hostname or "").lower()
        if parsed.scheme not in ("http", "https") or not host:
            raise HttpFetcherError(
                "http_url_invalida",
                f"redirect p/ URL não-http(s) recusado: {newurl!r}")
        if _host_privado(host):
            raise HttpFetcherError(
                "http_host_privado",
                f"redirect p/ host privado/loopback recusado: {host}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class HttpFetcher:
    """GET via opener injetável (default: ``OpenerDirector`` do urllib).

    O opener concreto do urllib (``build_opener()``) NÃO é chamável: usa-se
    a API dele, ``opener.open(request, timeout=_)``. Um opener injetado
    chamável no estilo ``urlopen`` (``opener(request, timeout=_)``, sem
    ``open``) segue aceito p/ compatibilidade dos fakes existentes. O
    opener precisa devolver um context manager com ``status``/``read()``/
    ``headers`` como o de ``urllib.request.urlopen``; testes injetam um fake
    com a mesma forma. HTTP não-2xx do urllib vira ``FetchResponse`` com o
    status real (o ``HTTPError`` default do opener carrega corpo/headers);
    falha de rede vira ``http_falha_fetch`` nomeado, sem corpo ecoado.
    """

    def __init__(self, *, opener=None, user_agent: str = DEFAULT_USER_AGENT):
        self._opener = (
            opener if opener is not None
            else urllib.request.build_opener(_RedirectGuardHandler()))
        self._user_agent = user_agent

    def get(
        self,
        url: str,
        *,
        headers: Mapping[str, str] | None = None,
        timeout_s: int = 30,
    ) -> FetchResponse:
        parsed = urlparse(url or "")
        host = (parsed.hostname or "").lower()
        if parsed.scheme not in ("http", "https") or not host:
            raise HttpFetcherError(
                "http_url_invalida", f"URL sem http(s)://host: {url!r}")
        if _host_privado(host):
            raise HttpFetcherError(
                "http_host_privado", f"host privado/loopback recusado: {host}")
        cabecalhos = {"User-Agent": self._user_agent, "Accept": "*/*"}
        if headers:
            cabecalhos.update(headers)
        request = urllib.request.Request(url, headers=cabecalhos)
        try:
            with self._abrir(request, timeout_s=timeout_s) as resposta:
                return self._resposta(resposta)
        except urllib.error.HTTPError as exc:
            return FetchResponse(
                status=self._status_int(exc.code),
                body=self._ler_corpo(exc),
                headers=self._headers_de(exc.headers),
            )
        except (urllib.error.URLError, OSError) as exc:
            raise HttpFetcherError(
                "http_falha_fetch",
                f"GET falhou ({type(exc).__name__}): {url}") from exc

    def _abrir(self, request, *, timeout_s):
        """Abre pelo opener: ``OpenerDirector.open`` concreto; callable
        estilo ``urlopen`` injetado (fakes) como fallback."""
        abrir = getattr(self._opener, "open", None)
        if callable(abrir):
            return abrir(request, timeout=timeout_s)
        return self._opener(request, timeout=timeout_s)

    @staticmethod
    def _status_int(valor) -> int:
        """``int(status)`` blindado: valor ausente/não-numérico vira
        ``http_falha_fetch`` nomeado, nunca ``TypeError``/``ValueError`` cru."""
        try:
            return int(valor)
        except (TypeError, ValueError) as exc:
            raise HttpFetcherError(
                "http_falha_fetch",
                f"status HTTP inválido ({type(valor).__name__}): {valor!r}") from exc

    @staticmethod
    def _headers_de(headers) -> dict[str, str]:
        if headers is None:
            return {}
        try:
            return {str(k): str(v) for k, v in headers.items()}
        except AttributeError:
            return {}

    @classmethod
    def _resposta(cls, resposta) -> FetchResponse:
        status = getattr(resposta, "status", None)
        if status is None:
            getcode = getattr(resposta, "getcode", None)
            status = getcode() if callable(getcode) else 0
        return FetchResponse(
            status=cls._status_int(status),
            body=cls._ler_corpo(resposta),
            headers=cls._headers_de(getattr(resposta, "headers", None)),
        )

    @staticmethod
    def _ler_corpo(resposta) -> bytes:
        try:
            corpo = resposta.read()
        except Exception:
            return b""
        if isinstance(corpo, bytes):
            return corpo
        return str(corpo or "").encode("utf-8")
