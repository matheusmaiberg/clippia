"""Submissão determinística no Content Rewards via API dentro da página logada (sem IA no loop).

Fatos observados na tela/rede (2026-12-14, campanha Double Coverage x Sean O'Malley):
- Abrir "Enviar clipe" chama GET /api/submission/submissions/candidate-videos?campaignId=<uuid>
  (200, cookie de sessão; sem header Authorization). Cada vídeo: {platform,url,postId,state,...};
  state=submitted_here = já cadastrado nesta campanha.
- O envio manual (colar link) é POST /api/submission/submissions com JSON
  {campaignId, url, submissionDraftId?} — mesmo corpo do fluxo de candidatos da UI
  (`createSubmission({campaignId, submissionDraftId, url})` no bundle da página).

Por que executar o fetch DENTRO da página: a sessão é cookie (provavelmente HttpOnly); extrair o
cookie para HTTP em Python exigiria copiar segredo e descriptografar o cofre do navegador.
O caminho padrão é a sessão do Edge pessoal via extensão browse (`BrowseSessao`): o navegador
usa a sessão sozinho — nenhum cookie/token é lido, impresso ou gravado por este código.
(CDP attach e o perfil persistente são modos legados opt-in explícitos, nunca o padrão.)

Login: uma única vez pelo usuário no site do destino, no Edge pessoal conectado à extensão
browse; depois este módulo roda sozinho. Se o login expirar, LoginNecessario nomeia o
problema (site certo × modo certo) e nenhum POST é tentado.

Testabilidade: LAUNCH/SLEEP e o socket do WS são trocáveis; `executar`/`planejar` recebem um
`fetch_fn` — os testes rodam sem rede e sem navegador real.
"""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

LAUNCH = subprocess.Popen
SLEEP = time.sleep
BROWSE_RUN = subprocess.run
BROWSE_CMD = "browse"
ORIGEM = "https://contentrewards.com"
CR_CAMPANHA_PATH = "/c/campaigns/{cid}"
API_CANDIDATOS = "/api/submission/submissions/candidate-videos?campaignId={cid}"
API_SUBMISSOES = "/api/submission/submissions"


class LoginNecessario(RuntimeError):
    """Sessão do perfil não está logada (ou expirou): o usuário roda --login uma vez."""

    codigo = "login_necessario"


class CRSubmitError(RuntimeError):
    codigo = "cr_submit_falhou"

    def __init__(self, mensagem: str, *, status: int | None = None, corpo: str = ""):
        super().__init__(mensagem)
        self.status = status
        self.corpo = corpo


# ---------------------------------------------------------------- payload / plano (puro)
def normalizar_url(url: str) -> str:
    """Chave de dedupe: trim + sem '/' final; youtube watch?v=ID vira shorts/ID (mesmo vídeo)."""
    u = str(url or "").strip()
    try:
        p = urllib.parse.urlsplit(u)
    except ValueError:
        return u.rstrip("/")
    host = (p.hostname or "").lower()
    if host in ("youtube.com", "www.youtube.com", "m.youtube.com"):
        vid = (urllib.parse.parse_qs(p.query).get("v") or [""])[0]
        m = re.search(r"/shorts/([\w-]+)", p.path or "")
        vid = vid or (m.group(1) if m else "")
        if vid:
            return f"https://www.youtube.com/shorts/{vid}"
    return u.rstrip("/")


def montar_payload(campaign_id: str, url: str, submission_draft_id: str | None = None) -> dict:
    """Corpo do POST /api/submission/submissions (observado no bundle: {campaignId, submissionDraftId, url})."""
    corpo = {"campaignId": campaign_id, "url": url}
    if submission_draft_id:
        corpo["submissionDraftId"] = submission_draft_id
    return corpo


def planejar(itens, campaign_id, servidor_norm=frozenset(), ledger_norm=frozenset()):
    """itens: [(plataforma, url)]. Decide submeter/pular sem rede. Pular = já cadastrado (servidor ou ledger local)."""
    plano = []
    vistos = set()
    for pl, url in itens:
        chave = normalizar_url(url)
        ja = chave in servidor_norm or chave in ledger_norm or (bool(chave) and chave in vistos)
        if not ja and chave:
            vistos.add(chave)
        plano.append({
            "plataforma": pl, "url": url, "acao": "pular" if ja else "submeter",
            "motivo": "ja_cadastrado" if ja else "",
            "corpo": {} if ja else montar_payload(campaign_id, url),
        })
    return plano


def _trecho_corpo(body, texto: str = "") -> str:
    resumo = _resumo_erro(body, 0) if body is not None else ""
    trecho = (resumo or str(texto or "")).replace("\n", " ").strip()
    return trecho[:300]


def _erro_candidate_videos(status: int, body, texto: str) -> CRSubmitError:
    trecho = _trecho_corpo(body, texto)
    if status == 422:
        acao = "proxima acao: compare o corpo com o fluxo manual do OP/Reach (colar link) e confira campaignId/contrato; nao repita --submit ate nomear a validacao"
    elif status >= 500:
        acao = "proxima acao: servidor instavel; aguarde e rode o dry-run de novo (nenhum POST foi tentado)"
    else:
        acao = "proxima acao: confira sessao/campaignId no navegador e rode o dry-run de novo"
    corpo = f" | corpo: {trecho}" if trecho and trecho != f"HTTP {status}" else ""
    exc = CRSubmitError(
        f"candidate-videos respondeu HTTP {status} (esperado 200 com a sessao logada){corpo}; {acao}",
        status=status, corpo=trecho)
    exc.codigo = "candidate_videos_falhou"
    return exc


def _erro_browser_errado(mensagem: str) -> CRSubmitError:
    exc = CRSubmitError(mensagem)
    exc.codigo = "browser_errado"
    return exc


def _resumo_erro(body, status) -> str:
    if isinstance(body, dict):
        err = body.get("error") or {}
        if isinstance(err, dict):
            cod = str(err.get("code") or err.get("kind") or "")
            msg = str(err.get("message") or "")
            return f"{cod} {msg}".strip()
        msg = str(body.get("message") or "")
        return msg or f"HTTP {status}"
    return f"HTTP {status}"


def executar(fetch_fn, campaign_id, plano):
    """fetch_fn(metodo, path, corpo|None) -> (status:int, body). Um POST por item 'submeter';
    falha de um NÃO impede os outros. Retorna comprovantes por plataforma (sem segredo)."""
    saida = []
    for item in plano:
        r = {"plataforma": item["plataforma"], "url": item["url"], "acao": item["acao"],
             "ok": item["acao"] == "pular", "http": 0, "submission_id": "", "erro": item.get("motivo", "")}
        if item["acao"] == "pular":
            saida.append(r)
            continue
        try:
            status, body = fetch_fn("POST", API_SUBMISSOES, item["corpo"])
        except Exception as e:  # rede/página caiu no meio: registra e segue para a próxima plataforma
            r.update(erro=f"fetch falhou: {e}")
            saida.append(r)
            continue
        data = (body or {}).get("data") if isinstance(body, dict) else None
        data = data if isinstance(data, dict) else {}
        sucesso = (body or {}).get("success") if isinstance(body, dict) else None
        ok = sucesso is True or (sucesso is None and 200 <= status < 300)
        r.update(http=status, ok=bool(ok),
                 submission_id=str(data.get("id") or data.get("submissionId") or ""),
                 erro="" if ok else _resumo_erro(body, status))
        saida.append(r)
    return saida


# ---------------------------------------------------------------- contrato de sessão
class BrowserSession:
    """Contrato mínimo: navegar, avaliar JS, href, fechar (+ context manager).

    `fetch_api` é implementado em termos de `avaliar` (same-origin fetch na página).
    Aliases `navigate`/`evaluate`/`inner_text`/`wait_for_text` permitem reuso pelo scraper.
    """

    modo = "browser"

    def navegar(self, url: str, timeout_s: float = 30.0) -> None:
        raise NotImplementedError

    def avaliar(self, expressao: str, timeout: float = 60.0):
        raise NotImplementedError

    def href(self) -> str:
        v = self.avaliar("location.href", timeout=15)
        return str(v or "")

    def fechar(self) -> None:
        raise NotImplementedError

    def mensagem_login_necessario(self) -> str:
        return "sessão não logada no Content Rewards; faça login no navegador real e rode o --submit de novo"

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.fechar()

    def fetch_api(self, metodo: str, path: str, corpo=None, timeout: float = 60.0):
        """fetch same-origin (credentials include = cookie da sessão, sem lê-lo)."""
        expr = ("(async () => { const r = await fetch(%s, {method: %s, credentials: 'include', "
                "headers: %s, body: %s}); const t = await r.text(); let j = null; "
                "try { j = JSON.parse(t); } catch (e) {} "
                "return {status: r.status, body: j, texto: t.slice(0, 600)}; })()"
                % (json.dumps(path), json.dumps(metodo),
                   json.dumps({"content-type": "application/json"} if corpo is not None else {}),
                   json.dumps(json.dumps(corpo)) if corpo is not None else "undefined"))
        res = self.avaliar(expr, timeout=timeout)
        if not isinstance(res, dict) or "status" not in res:
            raise CRSubmitError(f"fetch na página sem resposta estruturada: {str(res)[:200]}")
        return int(res["status"]), res.get("body"), str(res.get("texto") or "")

    # --- aliases/compat para reuso (scraper submit / BrowserProvider-like) ---
    def navigate(self, url: str, *, timeout_ms: int = 30_000) -> None:
        return self.navegar(url, timeout_s=max(timeout_ms, 1) / 1000.0)

    def evaluate(self, expressao: str, timeout: float = 60.0):
        return self.avaliar(expressao, timeout=timeout)

    def inner_text(self, selector: str = "body") -> str:
        val = self.avaliar(
            f"(document.querySelector({json.dumps(selector)})?.innerText ?? \"\")",
            timeout=15)
        return val if isinstance(val, str) else ""

    def wait_for_text(self, text, *, timeout_ms: int = 30_000) -> None:
        itens = [text] if isinstance(text, str) else [str(t) for t in text]
        if not itens:
            raise TimeoutError("wait_for_text sem nenhum texto candidato")
        deadline = time.monotonic() + max(timeout_ms, 0) / 1000.0
        expr = (f"({json.dumps(itens, ensure_ascii=False)}).some("
                't => (document.body?.innerText || "").includes(t))')
        while True:
            if self.avaliar(expr, timeout=10):
                return
            if time.monotonic() >= deadline:
                raise TimeoutError(f"texto não apareceu em {timeout_ms}ms: {itens}")
            SLEEP(min(0.5, max(deadline - time.monotonic(), 0.1)))


# ---------------------------------------------------------------- WS mínimo p/ CDP (stdlib)
def _montar_frame(payload: bytes, mascara: bytes, opcode: int = 1, fin: bool = True) -> bytes:
    """Frame WS cliente (mascarado, como manda o RFC 6455). Puro/testável."""
    b0 = (0x80 if fin else 0x00) | opcode
    n = len(payload)
    if n < 126:
        cab = bytes([b0, 0x80 | n])
    elif n <= 0xFFFF:
        cab = bytes([b0, 0x80 | 126]) + n.to_bytes(2, "big")
    else:
        cab = bytes([b0, 0x80 | 127]) + n.to_bytes(8, "big")
    mascarado = bytes(b ^ mascara[i % 4] for i, b in enumerate(payload))
    return cab + mascara + mascarado


class _Leitor:
    """Buffer sobre o socket: preserva bytes lidos além do pedido (handshake -> frames)."""

    def __init__(self, sock):
        self.sock = sock
        self.buf = bytearray()

    def _encher(self, n_min: int):
        while len(self.buf) < n_min:
            bloco = self.sock.recv(65536)
            if not bloco:
                raise ConnectionError("socket do CDP fechou no meio da mensagem")
            self.buf.extend(bloco)

    def ler(self, n: int) -> bytes:
        self._encher(n)
        out = bytes(self.buf[:n])
        del self.buf[:n]
        return out

    def ler_ate(self, sep: bytes) -> bytes:
        while sep not in self.buf:
            self._encher(len(self.buf) + 1)
        i = self.buf.index(sep) + len(sep)
        out = bytes(self.buf[:i])
        del self.buf[:i]
        return out


class _CDP:
    """CDP tab-level mínimo: chamar método e esperar evento, ignorando o resto do tráfego."""

    def __init__(self, ws_url: str, timeout: float = 30.0):
        p = urllib.parse.urlsplit(ws_url)
        self.sock = socket.create_connection((p.hostname, p.port or 80), timeout=timeout)
        self.leitor = _Leitor(self.sock)
        chave = base64.b64encode(os.urandom(16)).decode()
        caminho = p.path + (f"?{p.query}" if p.query else "")
        req = (f"GET {caminho} HTTP/1.1\r\nHost: {p.netloc}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
               f"Sec-WebSocket-Key: {chave}\r\nSec-WebSocket-Version: 13\r\n\r\n")
        self.sock.sendall(req.encode())
        cab = self.leitor.ler_ate(b"\r\n\r\n").decode("iso-8859-1", "replace")
        if "101" not in cab.splitlines()[0]:
            raise CRSubmitError(f"handshake WS do CDP recusado: {cab.splitlines()[0][:120]}")
        self._id = 0
        self._resp: dict[int, dict] = {}
        self._eventos: list[dict] = []

    def fechar(self):
        try:
            self.sock.close()
        except OSError:
            pass

    def _enviar(self, obj: dict):
        self.sock.sendall(_montar_frame(json.dumps(obj).encode(), os.urandom(4)))

    def _receber_msg(self) -> dict:
        partes = bytearray()
        while True:
            b0, b1 = self.leitor.ler(2)
            fin = bool(b0 & 0x80)
            opcode = b0 & 0x0F
            masc = bool(b1 & 0x80)
            n = b1 & 0x7F
            if n == 126:
                n = int.from_bytes(self.leitor.ler(2), "big")
            elif n == 127:
                n = int.from_bytes(self.leitor.ler(8), "big")
            chave = self.leitor.ler(4) if masc else b""
            carga = self.leitor.ler(n) if n else b""
            if masc:
                carga = bytes(c ^ chave[i % 4] for i, c in enumerate(carga))
            if opcode == 9:      # ping -> pong (não completa mensagem)
                self.sock.sendall(_montar_frame(carga, os.urandom(4), opcode=10))
                continue
            if opcode == 8:
                raise ConnectionError("CDP fechou a conexão (frame close)")
            if opcode in (1, 2, 0):
                partes.extend(carga)
                if fin:
                    return json.loads(partes.decode("utf-8", "replace"))
            # opcode desconhecido: ignora o payload e segue

    def _bombear(self, segundos: float):
        """Lê mensagens até estourar o prazo; respostas/eventos ficam em caixa."""
        fim = time.monotonic() + segundos
        self.sock.settimeout(max(0.1, min(2.0, segundos)))
        while time.monotonic() < fim:
            try:
                msg = self._receber_msg()
            except socket.timeout:
                continue
            if "id" in msg:
                self._resp[msg["id"]] = msg
            elif msg.get("method"):
                self._eventos.append(msg)

    def chamar(self, metodo: str, params=None, timeout: float = 30.0):
        self._id += 1
        i = self._id
        self._enviar({"id": i, "method": metodo, "params": params or {}})
        fim = time.monotonic() + timeout
        while time.monotonic() < fim:
            if i in self._resp:
                r = self._resp.pop(i)
                if "error" in r:
                    raise CRSubmitError(f"{metodo}: {str(r['error'])[:300]}")
                return r.get("result") or {}
            self._bombear(min(2.0, max(0.1, fim - time.monotonic())))
        raise TimeoutError(f"CDP {metodo} sem resposta em {timeout:.0f}s")

    def esperar_evento(self, metodo: str, timeout: float = 30.0):
        fim = time.monotonic() + timeout
        while time.monotonic() < fim:
            for j, ev in enumerate(self._eventos):
                if ev.get("method") == metodo:
                    return self._eventos.pop(j)
            self._bombear(min(2.0, max(0.1, fim - time.monotonic())))
        raise TimeoutError(f"evento CDP {metodo} não chegou em {timeout:.0f}s")


# ---------------------------------------------------------------- Edge + página
def _exe_navegador() -> str:
    cands = [shutil.which("msedge"), r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
             r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
             shutil.which("chrome"), r"C:\Program Files\Google\Chrome\Application\chrome.exe",
             r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"]
    for c in cands:
        if c and (not c.lower().endswith(".exe") or Path(c).exists()):
            return c
    raise CRSubmitError("Edge/Chrome não encontrado (submissão automática exige o navegador do usuário)")


def _porta_livre() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    porta = s.getsockname()[1]
    s.close()
    return porta


def _http_json(url: str, metodo: str = "GET", timeout: float = 10.0):
    req = urllib.request.Request(url, method=metodo)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def normalizar_cdp_url(raw) -> str:
    """URL base do CDP de um navegador JÁ aberto: '9222' | '127.0.0.1:9222' | 'http://host:porta/'.
    Vazio = modo profile legado opt-in (perfil próprio persistente; padrão = Edge pessoal via browse)."""
    u = str(raw or "").strip()
    if not u:
        return ""
    if u.lower() in ("auto", "default", "browser", "own"):
        return "http://127.0.0.1:9222"
    if u.isdigit():
        return f"http://127.0.0.1:{u}"
    if "://" not in u:
        u = "http://" + u
    return u.rstrip("/")


class CdpSessao(BrowserSession):
    """Edge com perfil persistente + aba no Content Rewards; fetch same-origin com a sessão.

    Com `cdp_url` (modo attach): NÃO lança processo — anexa no navegador já aberto naquela
    porta de depuração, abre uma aba nova para o trabalho e fecha SÓ essa aba no fim;
    o navegador do usuário continua rodando. Sem `cdp_url`: modo profile legado opt-in (perfil próprio)."""

    def __init__(self, perfil: Path, headless: bool = False, cdp_url: str = ""):
        self.perfil = Path(perfil)
        self.cdp_url = cdp_url
        self.base_url = normalizar_cdp_url(cdp_url)
        self._target_id = ""
        self.modo = "cdp" if self.base_url else "profile"
        if self.base_url:
            self.porta = 0
            self.proc = None
        else:
            self.perfil.mkdir(parents=True, exist_ok=True)
            self.porta = _porta_livre()
            self.base_url = f"http://127.0.0.1:{self.porta}"
            args = [_exe_navegador(), f"--remote-debugging-port={self.porta}", f"--user-data-dir={self.perfil}",
                    "--no-first-run", "--no-default-browser-check", "--disable-popup-blocking", "about:blank"]
            if headless:
                args.insert(1, "--headless=new")
            self.proc = LAUNCH(args)
        self.cdp: _CDP | None = None
        try:
            self._esperar_depuracao()
            self._abrir_aba()
        except Exception:
            self.fechar()
            raise

    def _esperar_depuracao(self, timeout_s: float = 60.0):
        fim = time.monotonic() + timeout_s
        while time.monotonic() < fim:
            try:
                _http_json(f"{self.base_url}/json/version", timeout=3)
                return
            except Exception:
                SLEEP(0.5)
        porta = urllib.parse.urlsplit(self.base_url).port or 9222
        if self.proc is None:  # attach: usuário pediu para usar o navegador real dele
            raise CRSubmitError(
                f"não consegui conectar ao navegador em {self.base_url} (modo --cr-cdp-url / navegador próprio). "
                "O browser precisa estar rodando com depuração remota ligada. "
                "Feche TODAS as janelas do navegador e abra de novo com a flag (Windows): "
                f'Edge:  "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe" --remote-debugging-port={porta} ; '
                f'Chrome: "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe" --remote-debugging-port={porta} . '
                "Depois faça login no Content Rewards nesse navegador (sua sessão normal) e rode o comando de novo. "
                "Não uso perfil dedicado/fallback automático nesse modo.")
        raise CRSubmitError(f"navegador não respondeu na depuração {self.base_url} (perfil: {self.perfil})")

    def _abrir_aba(self):
        alvo = _http_json(f"{self.base_url}/json/new?about:blank", metodo="PUT", timeout=15)
        self._target_id = str(alvo.get("id") or "")
        ws = alvo.get("webSocketDebuggerUrl") or ""
        if not ws:
            raise CRSubmitError(
                "CDP não devolveu webSocketDebuggerUrl da aba nova. "
                "Confirme que o navegador foi iniciado com --remote-debugging-port e que a porta está acessível em "
                f"{self.base_url}.")
        self.cdp = _CDP(ws)
        self.cdp.chamar("Runtime.enable", timeout=15)
        self.cdp.chamar("Page.enable", timeout=15)

    def fechar(self):
        if self.cdp:
            self.cdp.fechar()
            self.cdp = None
        if self._target_id and getattr(self, "proc", None) is None:    # attach: fecha só a nossa aba
            try:
                _http_json(f"{self.base_url}/json/close/{self._target_id}", timeout=5)
            except Exception:
                pass
            self._target_id = ""
        proc = getattr(self, "proc", None)
        if proc:
            try:
                proc.terminate()
            except Exception:
                pass

    def navegar(self, url: str, timeout_s: float = 30.0):
        assert self.cdp
        self.cdp.chamar("Page.navigate", {"url": url}, timeout=timeout_s)
        self.cdp.esperar_evento("Page.loadEventFired", timeout=timeout_s)

    def avaliar(self, expressao: str, timeout: float = 60.0):
        assert self.cdp
        r = self.cdp.chamar("Runtime.evaluate",
                            {"expression": expressao, "awaitPromise": True, "returnByValue": True},
                            timeout=timeout)
        if "exceptionDetails" in r:
            exc = r["exceptionDetails"]
            raise CRSubmitError(f"avaliação na página falhou: {str(exc)[:300]}")
        return (r.get("result") or {}).get("value")

    def mensagem_login_necessario(self) -> str:
        if self.modo == "cdp":
            return ("sessão não logada no Content Rewards (navegador anexado via CDP); "
                    "faça login no navegador aberto e rode o --submit de novo")
        return ("sessão não logada no Content Rewards (modo profile legado opt-in); rode uma vez "
                "`clippia contentrewards-links --campaign <c> --clip <C##> --login` e faça login no navegador "
                "(o caminho padrão é o Edge pessoal via extensão browse)")


# Alias compatível com testes/código legado.
_Sessao = CdpSessao


# ---------------------------------------------------------------- sessão via extensão/relay browse
def _extrair_json_saida(texto: str):
    t = str(texto or "").strip()
    if not t:
        return None
    try:
        return json.loads(t)
    except ValueError:
        # browse às vezes pode prefixar linhas; tenta a última linha JSON.
        for linha in reversed(t.splitlines()):
            linha = linha.strip()
            if not linha:
                continue
            try:
                return json.loads(linha)
            except ValueError:
                continue
    return t


def _run_browse_texto(run, cmd, timeout):
    """subprocess.run do browse em UTF-8: a saída traz acentos/emoji da UI e o
    decode padrão do Windows (cp1252) estoura em thread de leitura (diagnose
    C16: UnicodeDecodeError no eval da página de upload). Fake de teste que
    só aceita `text=True` cai p/ o caminho antigo sem quebrar."""
    try:
        return run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except TypeError:
        return run(cmd, capture_output=True, text=True, timeout=timeout)


def browse_conectado(browse_cmd: str = BROWSE_CMD, run=None, timeout: float = 10.0) -> bool:
    """True se o relay browse está conectado a um browser real (extensão)."""
    run = run or BROWSE_RUN
    cmd = [browse_cmd or BROWSE_CMD, "status", "--json"]
    try:
        p = _run_browse_texto(run, cmd, timeout=timeout)
    except Exception:
        return False
    if getattr(p, "returncode", 1) != 0:
        return False
    data = _extrair_json_saida(getattr(p, "stdout", ""))
    return bool(isinstance(data, dict) and data.get("connected"))


class BrowseSessao(BrowserSession):
    """Sessão via extensão/relay browse (navegador real do usuário, já logado).

    Abre uma aba nova em grupo e fecha só essa aba no fim. Sem perfil dedicado, sem porta debug.
    """

    modo = "extension"

    def __init__(self, grupo: str = "agent-contentrewards", browse_cmd: str = BROWSE_CMD,
                 timeout_s: float = 60.0, run=None, browser_id: str = ""):
        self.grupo = str(grupo or "agent-contentrewards")
        self.browse_cmd = browse_cmd or BROWSE_CMD
        self.timeout_s = timeout_s
        self._run = run or BROWSE_RUN
        # Browser browse EXPLÍCITO (id/nome do `browse status`): "" = padrão do browse.
        # Declarado => fail-closed em _abrir_tab (nunca cai silenciosamente p/ o padrão).
        self.browser_id = str(browser_id or "").strip()
        self._tab = None
        self._abrir_tab()

    def _chamar(self, *args, timeout: float | None = None):
        timeout = self.timeout_s if timeout is None else timeout
        cmd = [self.browse_cmd, *args]
        try:
            p = _run_browse_texto(self._run, cmd, timeout=max(10, float(timeout) + 10))
        except FileNotFoundError as e:
            raise CRSubmitError(
                f"browse (extensão) indisponível: comando {self.browse_cmd!r} não encontrado no PATH") from e
        except subprocess.TimeoutExpired as e:
            raise CRSubmitError(f"browse (extensão) demorou demais: {' '.join(str(a) for a in args[:2])}") from e
        out = (getattr(p, "stdout", "") or "").strip()
        err = (getattr(p, "stderr", "") or "").strip()
        if getattr(p, "returncode", 1) != 0:
            msg = err or out or f"exit {getattr(p, 'returncode', '?')}"
            raise CRSubmitError(f"browse (extensão) falhou ({' '.join(str(a) for a in args[:2])}): {msg[:300]}")
        if not out:
            return None
        return _extrair_json_saida(out)

    def _status_browse(self):
        res = self._chamar("status", "--json", timeout=15)
        return res if isinstance(res, dict) else {}

    @staticmethod
    def _browsers_do_status(status: dict) -> list:
        ext = status.get("extension") if isinstance(status, dict) else None
        lista = ext.get("browsers") if isinstance(ext, dict) else None
        return lista if isinstance(lista, list) else []

    def _browser_configurado(self, status: dict):
        """Entrada do `browse status` do browser declarado (por id OU nome), ou None."""
        alvo = self.browser_id.strip().lower()
        for b in self._browsers_do_status(status):
            if not isinstance(b, dict):
                continue
            if alvo in (str(b.get("id") or "").strip().lower(), str(b.get("name") or "").strip().lower()):
                return b
        return None

    def _checar_browser_configurado(self, status: dict) -> dict:
        """Fail-closed: browser declarado ausente/desconectado = `browser_errado` ANTES da aba."""
        entrada = self._browser_configurado(status)
        conectados = [str(b.get("id") or b.get("name") or "?") for b in self._browsers_do_status(status)
                      if isinstance(b, dict) and b.get("connected")]
        if entrada is None or not entrada.get("connected"):
            raise _erro_browser_errado(
                f"browser_errado: browser browse configurado {self.browser_id!r} não está conectado "
                f"(conectados: {', '.join(conectados) or 'nenhum'}); nada enviado — "
                "SEM fallback p/ o browser padrão (conecte o browser do grupo na extensão browse)")
        return entrada

    def _abrir_tab(self):
        entrada = None
        if self.browser_id:
            entrada = self._checar_browser_configurado(self._status_browse())
        args = ["tabs", "new", "--url", "about:blank", "--group", self.grupo, "--keepOpen"]
        if self.browser_id:
            args += ["--browser", self.browser_id]
        res = self._chamar(*args, timeout=30)
        tab = res.get("tab") if isinstance(res, dict) else None
        if tab is None:
            raise CRSubmitError(f"browse (extensão) não devolveu id da aba nova: {str(res)[:200]}")
        self._tab = tab
        if entrada is not None:
            self._checar_tab_no_browser_configurado(entrada)

    def _checar_tab_no_browser_configurado(self, entrada: dict) -> None:
        """Se o status lista a aba aberta, ela tem que estar no browser configurado.

        Aba listada em OUTRO browser = fecha só ela e erro `browser_errado` (nada
        foi feito nela além de abrir). Aba ainda não listada no status: a garantia
        é o `--browser` do `tabs new` + a checagem prévia de conectado."""
        try:
            tabs = self._status_browse().get("tabs") or []
        except Exception:
            return
        for t in tabs if isinstance(tabs, list) else []:
            if isinstance(t, dict) and str(t.get("tab")) == str(self._tab):
                aberto_em = str(t.get("browser") or "")
                esperados = {str(entrada.get("id") or "").strip().lower(),
                             str(entrada.get("name") or "").strip().lower(),
                             self.browser_id.strip().lower()}
                if aberto_em.strip().lower() not in esperados:
                    self.fechar()
                    raise _erro_browser_errado(
                        f"browser_errado: aba nova abriu no browser {aberto_em!r}, não no configurado "
                        f"{self.browser_id!r}; aba fechada, nada enviado — SEM fallback p/ o padrão")
                return

    def navegar(self, url: str, timeout_s: float = 30.0):
        if self._tab is None:
            raise CRSubmitError("browse (extensão): aba não está aberta")
        self._chamar("navigate", "--tab", str(self._tab), "--url", str(url),
                     "--waitUntil", "load", "--timeout", str(int(timeout_s * 1000)),
                     timeout=timeout_s)

    def avaliar(self, expressao: str, timeout: float = 60.0):
        if self._tab is None:
            raise CRSubmitError("browse (extensão): aba não está aberta")
        return self._chamar("eval", "--tab", str(self._tab), "--expression", str(expressao),
                            "--timeout", str(int(timeout * 1000)), timeout=timeout)

    def fechar(self):
        tab = self._tab
        self._tab = None
        if tab is None:
            return
        try:
            self._chamar("tabs", "close", "--tab", str(tab), timeout=15)
        except Exception:
            pass

    def mensagem_login_necessario(self) -> str:
        return ("sessão não logada no Content Rewards (Edge pessoal via extensão browse); "
                "faça login no Content Rewards no Edge pessoal conectado à extensão browse e rode o --submit de novo")


def perfil_padrao(cr_profile: str = "") -> Path:
    """Perfil do modo profile legado opt-in ao Content Rewards (login único do usuário;
    caminho padrão = sessão do Edge pessoal via extensão browse).

    Sem override: `.clippia/edge-cr-profile` na RAIZ do repo (este módulo mora em
    `app/factories/campaign/`, parents[3] = raiz — conferir antes de mexer)."""
    override = str(cr_profile or "")
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[3] / ".clippia" / "edge-cr-profile"


def criar_sessao_factory(*, browser: str = "auto", perfil: Path | None = None, headless: bool = False,
                         cdp_url: str = "", grupo: str = "agent-contentrewards",
                         browse_cmd: str = BROWSE_CMD, browse_run=None, browser_id: str = ""):
    """Resolve modo -> (factory, modo_resolvido). Sem fallback silencioso quando o modo foi pedido explicitamente."""
    browser = str(browser or "auto").strip().lower()
    cdp_url_norm = normalizar_cdp_url(cdp_url)
    perfil = Path(perfil) if perfil is not None else perfil_padrao()

    if browser == "auto":
        if cdp_url_norm:
            browser = "cdp"
        elif browse_conectado(browse_cmd, run=browse_run):
            browser = "extension"
        else:
            browser = "profile"

    if browser in ("extension", "browse"):
        def factory():
            return BrowseSessao(grupo=grupo, browse_cmd=browse_cmd, run=browse_run, browser_id=browser_id)
        return factory, "extension"

    if browser == "cdp":
        alvo = cdp_url_norm or "http://127.0.0.1:9222"
        def factory():
            return CdpSessao(perfil, headless=headless, cdp_url=alvo)
        return factory, "cdp"

    if browser == "profile":
        def factory():
            return CdpSessao(perfil, headless=headless, cdp_url="")
        return factory, "profile"

    raise CRSubmitError(f"modo de browser desconhecido: {browser!r} (use auto|extension|cdp|profile)")


# ---------------------------------------------------------------- orquestração (submissão)
def _eh_login(href: str, status: int) -> bool:
    return status in (401, 403) or "/login" in href or "signin" in href


def _login_necessario(sessao, cdp_url: str = ""):
    msg = getattr(sessao, "mensagem_login_necessario", None)
    if callable(msg):
        raise LoginNecessario(msg())
    if normalizar_cdp_url(cdp_url):
        raise LoginNecessario("sessão não logada no Content Rewards (navegador anexado via CDP); "
                              "faça login no navegador aberto e rode o --submit de novo")
    raise LoginNecessario("sessão não logada no Content Rewards (modo profile legado opt-in); rode uma vez "
                          "`clippia contentrewards-links --campaign <c> --clip <C##> --login` e faça login no navegador "
                          "(o caminho padrão é o Edge pessoal via extensão browse)")


def submeter(campaign_id: str, itens, *, perfil: Path | None = None, headless: bool = False,
             ledger_norm=frozenset(), timeout_s: float = 60.0, cdp_url: str = "",
             sessao_factory=None) -> dict:
    """Fluxo real: candidatos (dedupe no servidor) -> plano -> POST por plataforma.
    Levanta LoginNecessario sem tentar POST se a sessão não estiver logada.
    Com `cdp_url`, anexa no navegador já aberto (aba nova temporária, fechada no fim).
    Com `sessao_factory`, usa o contrato de sessão injetado (extension/cdp/profile)."""
    url_camp = ORIGEM + CR_CAMPANHA_PATH.format(cid=campaign_id)
    if sessao_factory is None:
        if perfil is None:
            perfil = perfil_padrao()
        sessao_factory = lambda: CdpSessao(Path(perfil), headless=headless, cdp_url=cdp_url)
    with sessao_factory() as s:
        s.navegar(url_camp)
        status, body, texto = s.fetch_api("GET", API_CANDIDATOS.format(cid=campaign_id), timeout=timeout_s)
        if _eh_login(s.href(), status):
            _login_necessario(s, cdp_url=cdp_url)
        if status != 200 or not isinstance(body, dict):
            raise _erro_candidate_videos(status, body, texto)
        dados = body.get("data") if isinstance(body.get("data"), dict) else body
        servidor = {normalizar_url(v.get("url", "")) for v in (dados.get("videos") or [])
                    if isinstance(v, dict) and v.get("state") == "submitted_here" and v.get("url")}
        plano = planejar(itens, campaign_id, servidor_norm=servidor, ledger_norm=ledger_norm)

        def fetch_fn(metodo, path, corpo=None):
            st, bd, _tx = s.fetch_api(metodo, path, corpo, timeout=timeout_s)
            return st, bd

        resultados = executar(fetch_fn, campaign_id, plano)
    return {"plano": plano, "resultados": resultados, "servidor_ja_cadastrados": len(servidor)}


def garantir_login(campaign_id: str, *, perfil: Path | None = None, timeout_s: float = 180.0, cdp_url: str = "",
                   sessao_factory=None) -> bool:
    """Login ÚNICO manual: abre o perfil do modo profile legado (visível) na campanha e espera o usuário logar.
    Com `cdp_url`, espera o login numa aba nova do navegador já aberto (fechada ao concluir).
    Com `sessao_factory`, usa o contrato de sessão injetado.
    Retorna True quando candidate-videos responder 200 fora de página de login."""
    url_camp = ORIGEM + CR_CAMPANHA_PATH.format(cid=campaign_id)
    if sessao_factory is None:
        if perfil is None:
            perfil = perfil_padrao()
        sessao_factory = lambda: CdpSessao(Path(perfil), headless=False, cdp_url=cdp_url)
    with sessao_factory() as s:
        s.navegar(url_camp)
        fim = time.monotonic() + timeout_s
        while time.monotonic() < fim:
            try:
                status, _b, _t = s.fetch_api("GET", API_CANDIDATOS.format(cid=campaign_id), timeout=20)
                if status == 200 and not _eh_login(s.href(), status):
                    return True
            except Exception:
                pass
            SLEEP(5)
    return False

