"""Submissão determinística no Content Rewards via API dentro da página logada (sem IA no loop).

Fatos observados na tela/rede (2026-12-14, campanha Double Coverage x Sean O'Malley):
- Abrir "Enviar clipe" chama GET /api/submission/submissions/candidate-videos?campaignId=<uuid>
  (200, cookie de sessão; sem header Authorization). Cada vídeo: {platform,url,postId,state,...};
  state=submitted_here = já cadastrado nesta campanha.
- O envio manual (colar link) é POST /api/submission/submissions com JSON
  {campaignId, url, submissionDraftId?} — mesmo corpo do fluxo de candidatos da UI
  (`createSubmission({campaignId, submissionDraftId, url})` no bundle da página).

Por que executar o fetch DENTRO da página: a sessão é cookie (provavelmente HttpOnly); extrair o
cookie do perfil para HTTP em Python exigiria copiar segredo e descriptografar o cofre do Edge.
Com CDP (porta de depuração do próprio Edge, perfil persistente dedicado) o navegador usa a
sessão sozinho: nenhum cookie/token é lido, impresso ou gravado por este código.

Login: uma única vez pelo usuário no perfil dedicado (`--login`); depois este módulo roda sozinho.
Se o login expirar, LoginNecessario nomeia o problema e nenhum POST é tentado.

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
ORIGEM = "https://contentrewards.com"
CR_CAMPANHA_PATH = "/c/campaigns/{cid}"
API_CANDIDATOS = "/api/submission/submissions/candidate-videos?campaignId={cid}"
API_SUBMISSOES = "/api/submission/submissions"


class LoginNecessario(RuntimeError):
    """Sessão do perfil não está logada (ou expirou): o usuário roda --login uma vez."""

    codigo = "login_necessario"


class CRSubmitError(RuntimeError):
    codigo = "cr_submit_falhou"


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
    for pl, url in itens:
        chave = normalizar_url(url)
        ja = chave in servidor_norm or chave in ledger_norm
        plano.append({
            "plataforma": pl, "url": url, "acao": "pular" if ja else "submeter",
            "motivo": "ja_cadastrado" if ja else "",
            "corpo": {} if ja else montar_payload(campaign_id, url),
        })
    return plano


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
    Vazio = modo lançamento (Edge próprio com perfil dedicado)."""
    u = str(raw or "").strip()
    if not u:
        return ""
    if u.isdigit():
        return f"http://127.0.0.1:{u}"
    if "://" not in u:
        u = "http://" + u
    return u.rstrip("/")


class _Sessao:
    """Edge com perfil persistente + aba no Content Rewards; fetch same-origin com a sessão.

    Com `cdp_url` (modo attach): NÃO lança processo — anexa no navegador já aberto naquela
    porta de depuração, abre uma aba nova para o trabalho e fecha SÓ essa aba no fim;
    o navegador do usuário continua rodando. Sem `cdp_url`: lança o Edge dedicado (perfil)."""

    def __init__(self, perfil: Path, headless: bool = False, cdp_url: str = ""):
        self.perfil = Path(perfil)
        self.base_url = normalizar_cdp_url(cdp_url)
        self._target_id = ""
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
        raise CRSubmitError(f"navegador não respondeu na depuração {self.base_url} (perfil: {self.perfil}); "
                            "no modo attach, abra o navegador com --remote-debugging-port=<porta>")

    def _abrir_aba(self):
        alvo = _http_json(f"{self.base_url}/json/new?about:blank", metodo="PUT", timeout=15)
        self._target_id = str(alvo.get("id") or "")
        ws = alvo.get("webSocketDebuggerUrl") or ""
        if not ws:
            raise CRSubmitError("CDP não devolveu webSocketDebuggerUrl da aba")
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

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.fechar()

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

    def href(self) -> str:
        v = self.avaliar("location.href", timeout=15)
        return str(v or "")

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


def _eh_login(href: str, status: int) -> bool:
    return status in (401, 403) or "/login" in href or "signin" in href


def submeter(campaign_id: str, itens, *, perfil: Path, headless: bool = False,
             ledger_norm=frozenset(), timeout_s: float = 60.0, cdp_url: str = "") -> dict:
    """Fluxo real: candidatos (dedupe no servidor) -> plano -> POST por plataforma.
    Levanta LoginNecessario sem tentar POST se a sessão não estiver logada.
    Com `cdp_url`, anexa no navegador já aberto (aba nova temporária, fechada no fim)."""
    url_camp = ORIGEM + CR_CAMPANHA_PATH.format(cid=campaign_id)
    with _Sessao(perfil, headless=headless, cdp_url=cdp_url) as s:
        s.navegar(url_camp)
        status, body, _ = s.fetch_api("GET", API_CANDIDATOS.format(cid=campaign_id), timeout=timeout_s)
        if _eh_login(s.href(), status):
            if normalizar_cdp_url(cdp_url):
                raise LoginNecessario(
                    "sessão não logada no Content Rewards (navegador anexado via CDP); "
                    "faça login no navegador aberto e rode o --submit de novo")
            raise LoginNecessario(
                "sessão não logada no Content Rewards (perfil dedicado); rode uma vez "
                "`clippia contentrewards-links --campaign <c> --clip <C##> --login` e faça login no navegador")
        if status != 200 or not isinstance(body, dict):
            raise CRSubmitError(f"candidate-videos respondeu HTTP {status} (esperado 200 com a sessão logada)")
        dados = body.get("data") if isinstance(body.get("data"), dict) else body
        servidor = {normalizar_url(v.get("url", "")) for v in (dados.get("videos") or [])
                    if isinstance(v, dict) and v.get("state") == "submitted_here" and v.get("url")}
        plano = planejar(itens, campaign_id, servidor_norm=servidor, ledger_norm=ledger_norm)

        def fetch_fn(metodo, path, corpo=None):
            st, bd, _tx = s.fetch_api(metodo, path, corpo, timeout=timeout_s)
            return st, bd

        resultados = executar(fetch_fn, campaign_id, plano)
    return {"plano": plano, "resultados": resultados, "servidor_ja_cadastrados": len(servidor)}


def garantir_login(campaign_id: str, *, perfil: Path, timeout_s: float = 180.0, cdp_url: str = "") -> bool:
    """Login ÚNICO manual: abre o perfil dedicado (visível) na campanha e espera o usuário logar.
    Com `cdp_url`, espera o login numa aba nova do navegador já aberto (fechada ao concluir).
    Retorna True quando candidate-videos responder 200 fora de página de login."""
    url_camp = ORIGEM + CR_CAMPANHA_PATH.format(cid=campaign_id)
    with _Sessao(perfil, headless=False, cdp_url=cdp_url) as s:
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
