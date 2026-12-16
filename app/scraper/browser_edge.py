"""Adaptador live do Edge pareado (F1) atrás da porta ``BrowserProvider``.

Dirige o Edge via CDP (DevTools protocol) na porta configurada
(default 9222): se já houver endpoint respondendo, anexa criando um alvo novo
``about:blank`` (nunca sequestra a aba aberta); senão, sobe ``msedge.exe`` com
``--remote-debugging-port`` + ``--user-data-dir`` dedicado — o pareado explícito
(``browser.user_data_dir``) ou, na factory, o ``browser.profile_dir`` dedicado
do Playwright quando o pareado está vazio (sessão do CR persiste em disco;
instância lançada por nós é encerrada no ``close()``, attach alheio não).
Nunca importa cookie, nunca pede senha, nunca usa o perfil principal do usuário
(defesa explícita no launch). Quem loga no Content Rewards é o usuário, no
Edge dele; página de login/bot-check vira ``BrowserSessionError`` nomeado, que
o tick já traduz (``coleta_falhou:<id>:<code>`` / ``skipped_browser_unavailable``).

Transporte: cliente WS mínimo stdlib (RFC 6455, só ``ws://`` localhost do CDP)
atrás da interface injetável ``CdpTransport`` — nenhum lib WS existe no ambiente
do projeto e adicionar dependência só para frames localhost síncronos custaria
install/renderização sem ganho; sem transporte = ``BrowserSessionError`` nomeado.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import socket
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol, Sequence

DEFAULT_CDP_PORT = 9222
_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
_POLL_PADRAO_S = 0.1

# Frases fortes de bot-check/login: página batendo nelas não é sessão válida.
_MARCADORES_SESSAO_BLOQUEADA = (
    "verify you are human",
    "checking if the site connection is secure",
    "are you a robot",
    "enter the verification code",
    "two-factor authentication",
    "unusual traffic from your network",
)
_CAMINHOS_SESSAO_BLOQUEADA = ("login", "signin", "sign-in", "/auth/")


class BrowserSessionError(RuntimeError):
    """Falha nomeada de sessão do browser; ``code`` é o que o tick traduz."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


class CdpTransport(Protocol):
    """Transporte de mensagens do CDP (uma mensagem JSON por frame de texto)."""

    def send(self, message: str) -> None: ...

    def recv(self, timeout_s: float) -> str: ...

    def close(self) -> None: ...


# -- cliente WebSocket mínimo (stdlib, só ws:// do CDP local) -----------------

def _encode_ws_frame(payload: bytes, *, opcode: int = 1, mask_key: bytes | None = None) -> bytes:
    """Frame único (FIN) de texto/pong; mascarado quando ``mask_key`` é dado."""
    header = bytes([0x80 | opcode])
    mask_bit = 0x80 if mask_key is not None else 0
    tamanho = len(payload)
    if tamanho < 126:
        header += bytes([mask_bit | tamanho])
    elif tamanho <= 0xFFFF:
        header += bytes([mask_bit | 126]) + tamanho.to_bytes(2, "big")
    else:
        header += bytes([mask_bit | 127]) + tamanho.to_bytes(8, "big")
    if mask_key is None:
        return header + payload
    mascarado = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))
    return header + mask_key + mascarado


def _read_exactly(sock: socket.socket, n: int, *,
                  deadline: float | None = None) -> bytes:
    """Lê ``n`` bytes; com ``deadline``, o timeout de cada ``recv`` é o restante."""
    partes: list[bytes] = []
    restantes = n
    while restantes > 0:
        if deadline is not None:
            restante = deadline - time.monotonic()
            if restante <= 0:
                raise TimeoutError("websocket: prazo total estourado no meio do frame")
            sock.settimeout(restante)
        chunk = sock.recv(restantes)
        if not chunk:
            raise ConnectionError("websocket fechado no meio do frame")
        partes.append(chunk)
        restantes -= len(chunk)
    return b"".join(partes)


def _read_ws_frame(sock: socket.socket, *,
                   deadline: float | None = None) -> tuple[bool, int, bytes]:
    """Lê um frame; devolve ``(fin, opcode, payload)`` já desmascarado."""
    primeiro, segundo = _read_exactly(sock, 2, deadline=deadline)
    fin = bool(primeiro & 0x80)
    opcode = primeiro & 0x0F
    mascarado = bool(segundo & 0x80)
    tamanho = segundo & 0x7F
    if tamanho == 126:
        tamanho = int.from_bytes(_read_exactly(sock, 2, deadline=deadline), "big")
    elif tamanho == 127:
        tamanho = int.from_bytes(_read_exactly(sock, 8, deadline=deadline), "big")
    mask_key = _read_exactly(sock, 4, deadline=deadline) if mascarado else None
    payload = _read_exactly(sock, tamanho, deadline=deadline) if tamanho else b""
    if mask_key is not None:
        payload = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))
    return fin, opcode, payload


class StdlibWebSocketTransport:
    """WS síncrono mínimo p/ CDP: handshake + frames de texto, ping→pong.

    Síncrono de propósito: a porta ``BrowserProvider`` é síncrona e o destino é
    sempre ``127.0.0.1`` — sem dependência nova e sem event loop por trás.
    """

    def __init__(self, url: str, *, connect_timeout_s: float = 5.0):
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "ws" or not parsed.hostname:
            raise BrowserSessionError(
                "browser_transporte_invalido", f"URL CDP sem ws://host: {url!r}")
        self._sock = socket.create_connection(
            (parsed.hostname, parsed.port or 80), timeout=connect_timeout_s)
        try:
            self._handshake(parsed)
        except BaseException:
            self._sock.close()
            raise

    def _handshake(self, parsed: urllib.parse.ParseResult) -> None:
        chave = base64.b64encode(os.urandom(16)).decode("ascii")
        caminho = parsed.path or "/"
        if parsed.query:
            caminho = f"{caminho}?{parsed.query}"
        host = parsed.netloc
        pedido = (
            f"GET {caminho} HTTP/1.1\r\n"
            f"Host: {host}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {chave}\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            "\r\n"
        )
        self._sock.sendall(pedido.encode("ascii"))
        bruto = bytearray()
        while b"\r\n\r\n" not in bruto and len(bruto) <= 65_536:
            chunk = self._sock.recv(1)
            if not chunk:
                break
            bruto.extend(chunk)
        cabecalho = bytes(bruto).decode("iso-8859-1", errors="replace")
        linhas = cabecalho.split("\r\n")
        if not linhas or " 101" not in linhas[0]:
            raise BrowserSessionError(
                "browser_desconectado", f"handshake WS recusado: {linhas[0] if linhas else ''!r}")
        esperado = base64.b64encode(
            hashlib.sha1((chave + _WS_GUID).encode("ascii")).digest()).decode("ascii")
        aceito = ""
        for linha in linhas[1:]:
            if linha.lower().startswith("sec-websocket-accept:"):
                aceito = linha.split(":", 1)[1].strip()
        if aceito != esperado:
            raise BrowserSessionError(
                "browser_desconectado", "handshake WS sem Sec-WebSocket-Accept válido")

    def send(self, message: str) -> None:
        self._sock.settimeout(10.0)
        self._sock.sendall(_encode_ws_frame(
            message.encode("utf-8"), opcode=1, mask_key=os.urandom(4)))

    def recv(self, timeout_s: float) -> str:
        # Deadline total monotônico: timeout_s é o orçamento inteiro desta
        # leitura — trickle de bytes não pode renovar o prazo a cada recv.
        deadline = time.monotonic() + max(timeout_s, 0.001)
        partes: list[bytes] = []
        em_fragmentada = False
        while True:
            fin, opcode, payload = _read_ws_frame(self._sock, deadline=deadline)
            if opcode == 9:  # ping -> pong, nunca termina a mensagem
                restante = deadline - time.monotonic()
                if restante <= 0:
                    raise TimeoutError("websocket: prazo total estourado antes do pong")
                self._sock.settimeout(restante)
                self._sock.sendall(_encode_ws_frame(payload, opcode=10, mask_key=os.urandom(4)))
                continue
            if opcode == 10:
                continue
            if opcode == 8:
                raise ConnectionError("websocket fechado pelo browser (close)")
            if opcode not in (0, 1):
                raise BrowserSessionError(
                    "browser_protocolo_invalido",
                    f"frame WS de opcode {opcode} não suportado (esperado texto/continuação)")
            if opcode == 1 and em_fragmentada:
                raise BrowserSessionError(
                    "browser_protocolo_invalido",
                    "frame de texto novo no meio de mensagem fragmentada")
            if opcode == 0 and not em_fragmentada and not partes:
                raise BrowserSessionError(
                    "browser_protocolo_invalido",
                    "frame de continuação sem mensagem fragmentada iniciada")
            partes.append(payload)
            em_fragmentada = not fin
            if fin:
                try:
                    return b"".join(partes).decode("utf-8")
                except UnicodeDecodeError as exc:
                    raise BrowserSessionError(
                        "browser_protocolo_invalido",
                        f"mensagem WS não é UTF-8 válido: {exc}") from exc

    def close(self) -> None:
        try:
            self._sock.close()
        except OSError:
            pass


# -- cliente CDP sobre um transporte -------------------------------------------

class _CdpClient:
    """Chamadas id↔resposta sobre o transporte; eventos sem id são ignorados."""

    def __init__(self, transport: CdpTransport):
        self.transport = transport
        self.session_id: str | None = None
        self._next_id = 1

    def call(self, method: str, params: Mapping[str, Any] | None = None, *,
             timeout_s: float = 30.0, use_session: bool = True) -> dict[str, Any]:
        ident = self._next_id
        self._next_id += 1
        mensagem: dict[str, Any] = {
            "id": ident, "method": method, "params": dict(params or {})}
        if use_session and self.session_id:
            mensagem["sessionId"] = self.session_id
        try:
            self.transport.send(json.dumps(
                mensagem, ensure_ascii=False, separators=(",", ":")))
        except OSError as exc:
            raise BrowserSessionError(
                "browser_desconectado", f"envio CDP falhou em {method}: {exc}") from exc
        deadline = time.monotonic() + max(timeout_s, 0.001)
        while True:
            restante = deadline - time.monotonic()
            if restante <= 0:
                raise BrowserSessionError(
                    "browser_timeout", f"CDP {method} sem resposta em {timeout_s:.1f}s")
            try:
                bruto = self.transport.recv(restante)
            except TimeoutError:
                raise BrowserSessionError(
                    "browser_timeout", f"CDP {method} sem resposta em {timeout_s:.1f}s") from None
            except (OSError, ConnectionError) as exc:
                raise BrowserSessionError(
                    "browser_desconectado", f"leitura CDP falhou em {method}: {exc}") from exc
            try:
                resposta = json.loads(bruto)
            except ValueError as exc:
                raise BrowserSessionError(
                    "browser_protocolo_invalido", f"CDP {method}: mensagem não-JSON") from exc
            if not isinstance(resposta, dict) or resposta.get("id") != ident:
                continue  # evento assíncrono ou resposta de outro id: ignora
            erro = resposta.get("error")
            if isinstance(erro, Mapping):
                detalhe = str(erro.get("message") or erro.get("code") or "erro CDP")
                raise BrowserSessionError("browser_cdp_erro", f"{method}: {detalhe}")
            resultado = resposta.get("result")
            return resultado if isinstance(resultado, dict) else {}

    def close(self) -> None:
        self.transport.close()


# -- descoberta de endpoint / executável ---------------------------------------

def _http_json_get(url: str, timeout_s: float) -> Any:
    """GET JSON do endpoint HTTP do CDP (``/json/version``)."""
    with urllib.request.urlopen(url, timeout=timeout_s) as resposta:
        return json.loads(resposta.read().decode("utf-8"))


def descobrir_msedge() -> Path | None:
    """``msedge.exe`` nos caminhos padrão do Windows (nada de PATH chutado)."""
    candidatos: list[Path] = []
    for variavel in ("ProgramFiles(x86)", "ProgramFiles"):
        base = os.environ.get(variavel)
        if base:
            candidatos.append(Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe")
    local = os.environ.get("LOCALAPPDATA")
    if local:
        candidatos.append(Path(local) / "Microsoft" / "Edge" / "Application" / "msedge.exe")
    for candidato in candidatos:
        if candidato.is_file():
            return candidato
    return None


def _perfil_principal_edge() -> Path | None:
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        return None
    return Path(local) / "Microsoft" / "Edge" / "User Data"


# -- adaptador -------------------------------------------------------------------

class EdgeBrowserProvider:
    """``BrowserProvider`` concreto sobre CDP (contrato em ``ports.py:12``).

    Costuras injetáveis (testes sem rede/browser real): ``transport`` já ligado
    (pula o connect), ``transport_factory(url)``, ``http_json(url, timeout_s)``,
    ``launcher(cmd) -> proc``. Produção usa os defaults stdlib/``subprocess``.
    """

    def __init__(self, *, port: int = DEFAULT_CDP_PORT, host: str = "127.0.0.1",
                 user_data_dir: Path | str | None = None, edge_exe: Path | str | None = None,
                 launch: bool = True, startup_timeout_s: float = 15.0,
                 transport: CdpTransport | None = None,
                 transport_factory: Callable[[str], CdpTransport] | None = None,
                 http_json: Callable[[str, float], Any] | None = None,
                 launcher: Callable[[list[str]], Any] | None = None,
                 poll_interval_s: float = _POLL_PADRAO_S):
        self._port = int(port)
        self._host = host
        self._user_data_dir = Path(user_data_dir) if user_data_dir else None
        self._edge_exe = Path(edge_exe) if edge_exe else None
        self._launch = bool(launch)
        self._startup_timeout_s = float(startup_timeout_s)
        self._transport_factory = transport_factory or (
            lambda url: StdlibWebSocketTransport(url))
        self._http_json = http_json or _http_json_get
        self._launcher = launcher
        self._poll_s = max(float(poll_interval_s), 0.001)
        self._proc: Any = None
        self._target_id: str | None = None
        self._client: _CdpClient | None = (
            _CdpClient(transport) if transport is not None else None)

    # -- sessão ---------------------------------------------------------------
    def connect(self) -> None:
        """Anexa ao CDP (alvo novo próprio) ou sobe o Edge pareado; idempotente.

        Ordem: endpoint já no ar → alvo novo ``about:blank`` criado por nós;
        por fim launch do Edge pareado (se configurado). **Nunca** anexa a uma
        página preexistente de ``/json/list`` — um ``navigate`` posterior
        sequestraria a aba do usuário. Qualquer falha no caminho do alvo
        próprio vira ``BrowserSessionError`` nomeado
        (``browser_indisponivel``, com a causa encadeada), sem tocar aba
        alheia e sem deixar sessão viva sem ``target_id`` próprio.
        """
        if self._client is not None:
            return
        ultimo_erro: BaseException | None = None
        try:
            self._client = self._conectar_alvo_novo()
            return
        except (BrowserSessionError, OSError) as exc:
            ultimo_erro = exc
        if self._launch:
            try:
                self._subir_edge_pareado()  # liga self._client ao subir
                return
            except (BrowserSessionError, OSError) as exc:
                if getattr(exc, "code", "") == "browser_perfil_invalido":
                    raise  # erro de configuração, não de disponibilidade
                ultimo_erro = exc
        raise BrowserSessionError(
            "browser_indisponivel",
            f"CDP indisponível em {self._host}:{self._port} e sem Edge pareado "
            f"alcançável ({type(ultimo_erro).__name__}: {ultimo_erro})",
        ) from ultimo_erro

    def _base_http(self) -> str:
        return f"http://{self._host}:{self._port}"

    def _conectar_alvo_novo(self) -> _CdpClient:
        versao = self._http_json(f"{self._base_http()}/json/version", 2.0)
        ws_url = versao.get("webSocketDebuggerUrl") if isinstance(versao, Mapping) else None
        if not ws_url:
            raise BrowserSessionError(
                "browser_indisponivel", "/json/version sem webSocketDebuggerUrl")
        cliente = _CdpClient(self._transport_factory(str(ws_url)))
        target_id = ""
        try:
            alvo = cliente.call("Target.createTarget", {"url": "about:blank"},
                                timeout_s=self._startup_timeout_s, use_session=False)
            target_id = str(alvo.get("targetId") or "")
            if not target_id:
                raise BrowserSessionError("browser_cdp_erro", "createTarget sem targetId")
            anexado = cliente.call(
                "Target.attachToTarget", {"targetId": target_id, "flatten": True},
                timeout_s=self._startup_timeout_s, use_session=False)
            session_id = str(anexado.get("sessionId") or "")
            if not session_id:
                raise BrowserSessionError("browser_cdp_erro", "attachToTarget sem sessionId")
            cliente.session_id = session_id
            self._target_id = target_id
            cliente.call("Page.enable", timeout_s=self._startup_timeout_s)
            cliente.call("Runtime.enable", timeout_s=self._startup_timeout_s)
            return cliente
        except BaseException:
            # Falha parcial pós-createTarget: fecha o alvo órfão ANTES do WS,
            # senão cada retry do launch empilha um about:blank no Edge.
            if target_id:
                try:
                    cliente.call(
                        "Target.closeTarget", {"targetId": target_id},
                        timeout_s=2.0, use_session=False)
                except Exception:
                    pass
                if self._target_id == target_id:
                    self._target_id = None
            try:
                cliente.close()
            except Exception:
                pass
            raise

    def _subir_edge_pareado(self) -> None:
        if self._user_data_dir is None:
            raise BrowserSessionError(
                "browser_indisponivel",
                "CDP fora e sem user-data-dir dedicado (browser.user_data_dir "
                "vazio e sem browser.profile_dir de fallback): sem launch")
        # Expande %VAR% / ~/ ANTES de validar: literal não expandido escaparia
        # da comparação. Recusa igual OU descendente da raiz principal
        # (User Data, Default, Profile N, junction p/ qualquer um deles) —
        # resolve() persegue junction/.. antes do is_relative_to.
        expandido = Path(os.path.expandvars(os.path.expanduser(str(self._user_data_dir))))
        self._user_data_dir = expandido
        principal = _perfil_principal_edge()
        if principal is not None and expandido.resolve().is_relative_to(principal.resolve()):
            raise BrowserSessionError(
                "browser_perfil_invalido",
                "user_data_dir é o perfil principal do Edge do usuário "
                "(ou descendente dele); recusado")
        exe = self._edge_exe or descobrir_msedge()
        if exe is None or not Path(exe).is_file():
            raise BrowserSessionError(
                "browser_indisponivel", "msedge.exe não encontrado nos caminhos padrão")
        comando = [
            str(exe),
            f"--remote-debugging-port={self._port}",
            f"--user-data-dir={self._user_data_dir}",
            "--no-first-run",
            "--no-default-browser-check",
            "about:blank",
        ]
        if self._launcher is not None:
            self._proc = self._launcher(comando)
        else:
            self._proc = subprocess.Popen(
                comando, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + self._startup_timeout_s
        try:
            while True:
                if self._proc is not None and hasattr(self._proc, "poll") \
                        and self._proc.poll() is not None:
                    raise BrowserSessionError(
                        "browser_indisponivel",
                        f"Edge pareado saiu antes do CDP responder (exit {self._proc.poll()})")
                try:
                    self._client = self._conectar_alvo_novo()
                    return
                except (BrowserSessionError, OSError):
                    pass
                if time.monotonic() >= deadline:
                    raise BrowserSessionError(
                        "browser_indisponivel",
                        f"CDP não respondeu em {self._startup_timeout_s:.1f}s após subir o Edge")
                time.sleep(min(self._poll_s, max(deadline - time.monotonic(), 0.001)))
        except BaseException:
            # Launch falhou (exit precoce/timeout/porta ocupada): encerra SÓ a
            # instância que subimos — tick horário não pode empilhar órfãos.
            self._encerrar_proc_lancado()
            raise

    def close(self) -> None:
        """Fecha o alvo criado e o WS; encerra o Edge **só se nós o subimos**."""
        if self._client is not None:
            if self._target_id:
                try:
                    self._client.call(
                        "Target.closeTarget", {"targetId": self._target_id},
                        timeout_s=2.0, use_session=False)
                except Exception:
                    pass
            try:
                self._client.close()
            except Exception:
                pass
            self._client = None
            self._target_id = None
        self._encerrar_proc_lancado()

    def _encerrar_proc_lancado(self) -> None:
        """Encerra o ``msedge.exe`` **só se nós o subimos** (``self._proc``)."""
        if self._proc is not None:
            try:
                self._proc.terminate()
                try:
                    self._proc.wait(timeout=3)
                except Exception:
                    self._proc.kill()
            except Exception:
                pass
            self._proc = None

    def _garantir(self) -> _CdpClient:
        self.connect()
        assert self._client is not None
        return self._client

    # -- avaliação JS -----------------------------------------------------------
    def _avaliar(self, expression: str, *, timeout_s: float = 30.0) -> Any:
        resultado = self._garantir().call(
            "Runtime.evaluate",
            {"expression": expression, "returnByValue": True, "awaitPromise": True},
            timeout_s=timeout_s)
        detalhes = resultado.get("exceptionDetails")
        if isinstance(detalhes, Mapping):
            texto = detalhes.get("exception") or detalhes.get("text") or "exceção JS"
            raise BrowserSessionError(
                "browser_avaliacao_falhou", f"Runtime.evaluate: {texto}")
        interno = resultado.get("result")
        return interno.get("value") if isinstance(interno, Mapping) else None

    # -- porta BrowserProvider --------------------------------------------------
    def navigate(self, url: str, *, timeout_ms: int = 30_000) -> None:
        """Navega uma vez e sinaliza login/bot-check como sessão bloqueada."""
        timeout_s = max(timeout_ms, 1) / 1000.0
        resultado = self._garantir().call(
            "Page.navigate", {"url": url}, timeout_s=timeout_s)
        if resultado.get("errorText"):
            raise BrowserSessionError(
                "browser_navegacao_falhou", f"{url}: {resultado['errorText']}")
        self.wait_for("body", timeout_ms=timeout_ms)
        self._checar_sessao_bloqueada(timeout_s)

    def _checar_sessao_bloqueada(self, timeout_s: float) -> None:
        try:
            sonda = self._avaliar(
                '(location.href + "\\n" + (document.body?.innerText || "").slice(0, 4000))',
                timeout_s=min(timeout_s, 5.0))
        except Exception:
            return  # página ainda instável: quem decide é wait_for_text a jusante
        if not isinstance(sonda, str) or not sonda:
            return
        href, _, texto = sonda.partition("\n")
        caminho = urllib.parse.urlparse(href).path.lower()
        corpo = texto.lower()
        if any(m in caminho for m in _CAMINHOS_SESSAO_BLOQUEADA) \
                or any(m in corpo for m in _MARCADORES_SESSAO_BLOQUEADA):
            raise BrowserSessionError(
                "sessao_bloqueada",
                f"página de login/bot-check/2FA em {href[:120]!r} — "
                "o usuário precisa logar no Edge pareado")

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
        """Espera a condição (seletor presente), com poll até o deadline."""
        deadline = time.monotonic() + max(timeout_ms, 0) / 1000.0
        while True:
            if self._avaliar(
                    f"Boolean(document.querySelector({json.dumps(selector)}))",
                    timeout_s=5.0):
                return
            if time.monotonic() >= deadline:
                raise TimeoutError(f"seletor não apareceu em {timeout_ms}ms: {selector}")
            time.sleep(min(self._poll_s, max(deadline - time.monotonic(), 0.001)))

    def html(self, selector: str = "body") -> str:
        valor = self._avaliar(
            f"(document.querySelector({json.dumps(selector)})?.outerHTML ?? \"\")")
        return valor if isinstance(valor, str) else ""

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
        expressao = (
            "(async()=>{"
            f"const r=await fetch({json.dumps(url)},{json.dumps(opcoes, ensure_ascii=False)});"
            "return {status:r.status,body:await r.text()};"
            "})()")
        resposta = self._avaliar(expressao, timeout_s=30.0)
        if not isinstance(resposta, Mapping) or "body" not in resposta:
            raise BrowserSessionError(
                "browser_resposta_invalida", f"fetch_json sem status/body: {url}")
        status = resposta.get("status")
        if isinstance(status, int) and status >= 400:
            raise BrowserSessionError(
                f"browser_http_{status}", f"fetch_json {url} respondeu HTTP {status}")
        try:
            return json.loads(str(resposta["body"]))
        except ValueError as exc:
            raise BrowserSessionError(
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
            if self._avaliar(expressao, timeout_s=5.0):
                return
            if time.monotonic() >= deadline:
                raise TimeoutError(f"texto não apareceu em {timeout_ms}ms: {itens}")
            time.sleep(min(self._poll_s, max(deadline - time.monotonic(), 0.001)))


def construir_provider_edge(config: Any, **overrides: Any) -> EdgeBrowserProvider:
    """Adapter ligado a partir de ``ScraperConfig`` (browser_*), já conectado.

    Levanta ``BrowserSessionError`` quando não há sessão — quem chama (``cmd_tick``)
    degrada para ``provider=None`` (comportamento atual), nunca traceback cru.

    Fallback de launch: com ``browser.user_data_dir`` vazio e ``launch`` ligado,
    o ``--user-data-dir`` do Edge sobe é o ``browser.profile_dir`` dedicado
    (resolvido/validado pela mesma regra do Playwright: relativo → raiz do
    repo; raiz/cwd/perfil principal do usuário recusados). Assim o tick sobe
    sozinho a instância dedicada na porta CDP quando nem o Playwright (perfil
    ausente) nem o attach pegam, e a sessão do CR persiste entre ticks nesse
    diretório. ``user_data_dir`` explícito vence sempre (como antes); sem os
    dois, segue só-attach. ``overrides`` repassa costuras de teste ao provider.
    """
    launch = bool(getattr(config, "browser_launch", True))
    user_data_dir: Any = getattr(config, "browser_user_data_dir", "") or None
    if user_data_dir is None and launch:
        profile_dir = str(getattr(config, "browser_profile_dir", "") or "").strip()
        if profile_dir:
            from scraper.sources.browser_playwright import (
                PlaywrightProviderError,
                resolver_profile_dir,
            )

            try:
                user_data_dir = resolver_profile_dir(profile_dir)
            except PlaywrightProviderError as exc:
                raise BrowserSessionError(
                    "browser_indisponivel",
                    f"browser.profile_dir recusado p/ launch dedicado: {exc}") from exc
    kwargs: dict[str, Any] = {
        "port": int(getattr(config, "browser_port", DEFAULT_CDP_PORT)),
        "user_data_dir": user_data_dir,
        "edge_exe": getattr(config, "browser_edge_exe", "") or None,
        "launch": launch,
        "startup_timeout_s": int(
            getattr(config, "browser_startup_timeout_ms", 15_000)) / 1000.0,
    }
    kwargs.update(overrides)
    provedor = EdgeBrowserProvider(**kwargs)
    provedor.connect()
    return provedor
