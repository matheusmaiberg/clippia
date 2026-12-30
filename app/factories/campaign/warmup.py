"""Executor do aquecimento (F2, RF6-RF9/RF11): plano confirmado -> abas browse.

Núcleo genérico por plataforma atrás de adaptador (``ADAPTERS`` por
``plataforma``; só TikTok implementado — outra plataforma recusa nomeado
``plataforma_nao_suportada_executor`` antes de qualquer sessão). Roda
1-4 abas em paralelo no MESMO browser declarado (uma sessão
``BrowseBridgeSessao`` por aba, grupo ``warmup-<conta>-<run>-<idx>``,
nunca fallback p/ browser padrão — o pai fail-closed já mora em
``crsubmit.BrowseSessao``).

Travas duras (fail-closed, sem retry cego):
- sonda pré-ação em TODAS as abas (browser declarado quando o atributo
  existe, login, bloqueio/bot-check e identidade lida na superfície da
  plataforma == ``username_esperado`` normalizado) — qualquer aba
  falhando aborta o run inteiro antes da primeira ação ativa;
- ativa só com alvo na allowlist da conta e estado visível lido antes:
  já curtido/seguindo pula, desconhecido pula (nunca clique cego);
- ``comment`` na F2 é sempre pulado (``comentario_f2b``) — nada é digitado;
- fatal no meio (login/bot-check/conta trocada/erro de execução) liga o
  evento de parada: nenhuma ação NOVA começa nas outras abas; o parcial
  confirmado já está em ``estado.json`` e no log do run.

Estado e log são escritos atomicamente; sessão fechada sempre (``finally``).
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time as _time, timezone
from pathlib import Path
from typing import Any, Callable, Protocol

from factories.campaign.browserpost import (
    _JS_CONTA,
    _JS_LOGIN,
    TIKTOK_CONTENT_URL,
    _ref_por_rotulo,
    _rotulo_da_linha,
)
from scraper.warmup.models import PLAN_SCHEMA, plan_sha1
from scraper.warmup.planner import ATIVAS, PASSIVAS
from scraper.warmup.state import raiz_warmup, salvar_estado

RUN_SCHEMA = "clippia/scraper/warmup-run/1"

_JS_SCROLL = """/*clippia-warmup-tiktok:scroll*/ (() => {
  window.scrollBy(0, Math.max(600, window.innerHeight || 800));
  return true;
})()"""
_JS_PAUSA = """/*clippia-warmup-tiktok:pause*/ (() => {
  document.querySelectorAll('video').forEach(v => { try { v.pause(); } catch (e) {} });
  return true;
})()"""
_JS_PRIMEIRO_VIDEO = """/*clippia-warmup-tiktok:primeiro-video*/ (() => {
  const a = [...document.querySelectorAll('a[href]')]
    .find(x => /@[^/]+\\/video\\/\\d+/.test(x.href || ''));
  return a ? a.href : '';
})()"""
_JS_LIKE_STATE = """/*clippia-warmup-tiktok:like-state*/ (() => {
  const b = document.querySelector('[data-e2e="like-icon"]')
    || document.querySelector('[data-e2e="like"]');
  if (!b) return null;
  const el = b.closest('button') || b;
  const p = el.getAttribute('aria-pressed');
  if (p === 'true') return true;
  if (p === 'false') return false;
  const s = ((el.getAttribute('data-state') || '') + ' '
    + (el.getAttribute('aria-label') || '')).toLowerCase();
  if (/descurtir|unlike|liked|curtido/.test(s)) return true;
  if (/active|curtido/.test(String(el.className || ''))) return true;
  if (/^curtir\\b|\\blike\\b/.test(s.trim())) return false;
  return null;
})()"""
_JS_LIKE_CLICK = """/*clippia-warmup-tiktok:like-click*/ (() => {
  const b = document.querySelector('[data-e2e="like-icon"]')
    || document.querySelector('[data-e2e="like"]');
  if (!b) return false;
  const el = b.closest('button') || b;
  el.click();
  return true;
})()"""
# Conceito de browser_edge.py: frases fortes de login/bot-check = sessão
# bloqueada (sonda leve por avaliar, sem retry).
_JS_BLOQUEIO = """/*clippia-warmup-tiktok:bloqueio*/ (() => {
  const h = (location.href || '').toLowerCase();
  if (/\\/login|signin|sign-in|\\/auth\\//.test(h)) return true;
  const t = (document.body?.innerText || '').toLowerCase();
  const m = ['verify you are human', 'checking if the site connection is secure',
    'are you a robot', 'enter the verification code', 'two-factor authentication',
    'unusual traffic from your network', 'verifique que você é humano',
    'digite o código de verificação'];
  return m.some(x => t.includes(x));
})()"""

TIKTOK_FEED_URL = "https://www.tiktok.com/foryou"
_VIDEO_URL_RE = re.compile(r"https://www\.tiktok\.com/@[\w.]+\/video/\d+")


class WarmupExecError(RuntimeError):
    """Recusa nomeada do executor; ``code`` é o código estável (fail-closed)."""

    def __init__(self, code: str, detalhe: str = ""):
        super().__init__(f"{code}: {detalhe}" if detalhe else code)
        self.code = code


def _norm_handle(valor: Any) -> str:
    texto = str(valor or "").strip()
    if texto.lower().startswith(("http://", "https://")):
        m = re.search(r"/@([\w.]+)", texto)
        return m.group(1).lower() if m else texto.lower()
    return texto.lstrip("@").lower()


def _eh_feed(alvo: Any) -> bool:
    texto = str(alvo or "").strip().lower()
    return texto in {"", "feed"} or "foryou" in texto


# ---------------------------------------------------------------- adaptador
class PlataformaAdapter(Protocol):
    """Superfície genérica por plataforma (duck-typed; TikTok é a 1ª)."""

    def verificar_login(self, sessao) -> None: ...
    def ler_identidade(self, sessao) -> str | None: ...
    def abrir_feed(self, sessao) -> None: ...
    def proximo_conteudo(self, sessao, alvo) -> None: ...
    def assistir(self, sessao, alvo) -> None: ...
    def rolar(self, sessao) -> None: ...
    def abrir_perfil(self, sessao, alvo) -> None: ...
    def pausar(self, sessao) -> None: ...
    def estado_like(self, sessao) -> bool | None: ...
    def clicar_like(self, sessao) -> bool: ...
    def estado_follow(self, sessao) -> bool | None: ...
    def clicar_follow(self, sessao) -> bool: ...
    def sinal_bloqueio(self, sessao) -> bool: ...


def _rotulos_snapshot(sessao) -> list[tuple[str, str]]:
    """[(rótulo normalizado, ref)] das linhas do snapshot (best-effort)."""
    try:
        snap = sessao.snapshot()
    except Exception:
        return []
    texto = snap if isinstance(snap, str) else json.dumps(snap, ensure_ascii=False)
    saida: list[tuple[str, str]] = []
    for linha in str(texto or "").splitlines():
        rotulo = _rotulo_da_linha(linha)
        if not rotulo:
            continue
        m = re.search(r"\[ref=([^\s\]]+)\]", linha) or re.search(r"ref=(\S+)", linha)
        saida.append((rotulo, m.group(1).strip().strip('"') if m else ""))
    return saida


def _ref_por_prefixo(sessao, prefixos: tuple[str, ...]) -> str:
    for rotulo, ref in _rotulos_snapshot(sessao):
        if ref and any(rotulo == p or rotulo.startswith(p + " ") for p in prefixos):
            return ref
    return ""


class TikTokAdapter:
    """TikTok via browse: identidade no Studio content (mesma trava do
    ``browserpost._checar_conta``), feed em /foryou.

    Like é CONSERVADOR: estado só de rótulo visível do snapshot
    (Curtir/Curtido...) ou ``data-e2e`` like-icon com aria-pressed —
    nenhum padrão de like está provado em uso real no repo, então na
    dúvida é ``None`` e o executor pula (nunca clique cego). Follow é
    por rótulo Seguir/Seguindo (Follow/Following).
    """

    plataforma = "tiktok"

    def __init__(self, *, dormir=None, tentativas: int = 6, espera_s: float = 0.5):
        self._dormir = dormir or time.sleep
        self._tentativas = max(1, int(tentativas))
        self._espera_s = float(espera_s or 0.5)

    # -- sonda ------------------------------------------------------------
    def verificar_login(self, sessao) -> None:
        try:
            href = str(sessao.href() or "")
        except Exception:
            href = ""
        if "/login" in href.lower() or "signin" in href.lower():
            raise WarmupExecError(
                "sessao_bloqueada", "página de login do TikTok na aba de aquecimento")
        try:
            res = sessao.avaliar(_JS_LOGIN, timeout=15)
        except Exception:
            return
        if isinstance(res, dict) and res.get("login"):
            raise WarmupExecError(
                "sessao_bloqueada", "sessão não logada no TikTok (login necessário)")

    def ler_identidade(self, sessao) -> str | None:
        """Navega à superfície do Studio content e lê o dono via ``_JS_CONTA``.

        Normalizado (sem @, minúsculo); "" = identidade não exposta na
        página (o executor distingue de conta divergente)."""
        sessao.navegar(TIKTOK_CONTENT_URL)
        lida = ""
        for i in range(self._tentativas):
            try:
                lida = _norm_handle(sessao.avaliar(_JS_CONTA, timeout=15) or "")
            except Exception:
                lida = ""
            if lida:
                break
            if i + 1 < self._tentativas:
                self._dormir(max(0.01, self._espera_s))
        return lida or ""

    def sinal_bloqueio(self, sessao) -> bool:
        try:
            return bool(sessao.avaliar(_JS_BLOQUEIO, timeout=15))
        except Exception:
            return False

    # -- navegação/feed -----------------------------------------------------
    def abrir_feed(self, sessao) -> None:
        sessao.navegar(TIKTOK_FEED_URL)

    def abrir_perfil(self, sessao, alvo) -> None:
        texto = str(alvo or "").strip()
        if texto.lower().startswith(("http://", "https://")):
            url = texto
        else:
            url = f"https://www.tiktok.com/@{texto.lstrip('@')}"
        sessao.navegar(url)

    def proximo_conteudo(self, sessao, alvo) -> None:
        if _eh_feed(alvo):
            try:
                sessao.avaliar(_JS_SCROLL, timeout=15)
            except Exception:
                pass
            return
        self.abrir_perfil(sessao, alvo)
        url_video = ""
        try:
            achado = sessao.avaliar(_JS_PRIMEIRO_VIDEO, timeout=15)
            if isinstance(achado, str):
                url_video = achado.strip()
        except Exception:
            url_video = ""
        if not url_video:
            try:
                snap = sessao.snapshot()
                texto = snap if isinstance(snap, str) else json.dumps(snap, ensure_ascii=False)
                m = _VIDEO_URL_RE.search(str(texto or ""))
                url_video = m.group(0) if m else ""
            except Exception:
                url_video = ""
        if url_video:
            try:
                sessao.navegar(url_video)
            except Exception:
                pass

    def assistir(self, sessao, alvo) -> None:
        """Garante o alvo aberto (dormir é do executor). Feed: só garante."""
        if _eh_feed(alvo):
            try:
                href = str(sessao.href() or "")
            except Exception:
                href = ""
            if "foryou" not in href.lower():
                sessao.navegar(TIKTOK_FEED_URL)
            return
        self.proximo_conteudo(sessao, alvo)

    def rolar(self, sessao) -> None:
        try:
            sessao.avaliar(_JS_SCROLL, timeout=15)
        except Exception:
            pass

    def pausar(self, sessao) -> None:
        try:
            sessao.avaliar(_JS_PAUSA, timeout=15)
        except Exception:
            pass

    # -- ativas -------------------------------------------------------------
    def estado_follow(self, sessao) -> bool | None:
        rotulos = [r for r, _ in _rotulos_snapshot(sessao)]
        if any(r == "seguindo" or r.startswith("seguindo ") or r == "following"
               or r.startswith("following ") for r in rotulos):
            return True
        if any(r == "seguir" or r.startswith("seguir ") or r == "follow"
               or r.startswith("follow ") for r in rotulos):
            return False
        return None

    def clicar_follow(self, sessao) -> bool:
        ref = _ref_por_prefixo(sessao, ("seguir", "follow"))
        if not ref:
            return False
        sessao.click(ref=ref)
        return True

    def estado_like(self, sessao) -> bool | None:
        rotulos = [r for r, _ in _rotulos_snapshot(sessao)]
        if any(r in {"curtido", "descurtir", "liked", "unlike"}
               or r.startswith("curtido ") for r in rotulos):
            return True
        if any(r == "curtir" or r.startswith("curtir ") or r == "like"
               or r.startswith("like ") for r in rotulos):
            return False
        try:
            valor = sessao.avaliar(_JS_LIKE_STATE, timeout=15)
        except Exception:
            return None
        return valor if isinstance(valor, bool) else None

    def clicar_like(self, sessao) -> bool:
        ref = _ref_por_prefixo(sessao, ("curtir", "like"))
        if ref:
            sessao.click(ref=ref)
            return True
        try:
            return bool(sessao.avaliar(_JS_LIKE_CLICK, timeout=15))
        except Exception:
            return False


ADAPTERS: dict[str, type] = {"tiktok": TikTokAdapter}


def _adaptador_para(plataforma: str, *, dormir, adaptadores=None, adaptador=None):
    if adaptador is not None:
        return adaptador
    registro = adaptadores if adaptadores is not None else ADAPTERS
    classe = registro.get(str(plataforma or "").strip().lower())
    if classe is None:
        raise WarmupExecError(
            "plataforma_nao_suportada_executor",
            f"executor sem adaptador para {plataforma or '?'}")
    if not isinstance(classe, type):
        return classe
    try:
        return classe(dormir=dormir)
    except TypeError:
        return classe()


def avancar_todas(sessoes, adaptador, alvo="feed", *, max_workers=None):
    """Broadcast paralelo: ``proximo_conteudo`` em todas as sessões de uma vez.

    Devolve os resultados na ordem das sessões; a primeira exceção (após
    todas terminarem) sobe — nenhuma sessão é pulada em silêncio.
    """
    lista = list(sessoes or [])
    if not lista:
        return []
    trabalhadores = max(1, min(int(max_workers or len(lista)), len(lista)))

    def _um(sessao):
        return adaptador.proximo_conteudo(sessao, alvo)

    with ThreadPoolExecutor(max_workers=trabalhadores) as pool:
        futuros = [pool.submit(_um, s) for s in lista]
        resultados: list[Any] = []
        primeira_falha: Exception | None = None
        for fut in futuros:
            try:
                resultados.append(fut.result())
            except Exception as exc:  # coleta o resto antes de subir
                resultados.append(None)
                if primeira_falha is None:
                    primeira_falha = exc
        if primeira_falha is not None:
            raise primeira_falha
        return resultados


# ------------------------------------------------------------------ config
def _warmup_cfg(config: Any):
    warmup = getattr(config, "warmup", None)
    if warmup is not None and hasattr(warmup, "contas"):
        return warmup
    if hasattr(config, "contas"):
        return config
    if isinstance(config, dict) and hasattr(config.get("warmup"), "contas"):
        return config["warmup"]
    raise WarmupExecError("plano_invalido", "config de warmup ausente")


def _estado_get(estado: Any, nome: str, padrao: Any) -> Any:
    if isinstance(estado, dict):
        return estado.get(nome, padrao)
    return getattr(estado, nome, padrao)


def _estado_set(estado: Any, nome: str, valor: Any) -> None:
    if isinstance(estado, dict):
        estado[nome] = valor
    else:
        setattr(estado, nome, valor)


def _parse_dt(valor: Any) -> datetime | None:
    if isinstance(valor, datetime):
        dt = valor
    elif isinstance(valor, date):
        dt = datetime.combine(valor, _time.min)
    elif isinstance(valor, str) and valor.strip():
        texto = valor.strip()
        if texto.endswith(("Z", "z")):
            texto = texto[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(texto)
        except ValueError:
            return None
    else:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _agora(clock) -> datetime:
    valor = clock() if callable(clock) else None
    dt = _parse_dt(valor) if valor is not None else None
    return dt or datetime.now(timezone.utc)


def _sessao_padrao(*, grupo: str, browser_id: str):
    """Sessão real: browse bridge DIRETO com o browser declarado (fail-closed
    no pai). NUNCA ``criar_sessao_factory(browser="auto")`` — pode degradar
    p/ perfil e aquecer a conta errada."""
    from factories.campaign.browserpost import BrowseBridgeSessao

    return BrowseBridgeSessao(grupo=grupo, browser_id=browser_id)


# -------------------------------------------------------------------- lanes
def _dividir_lanes(acoes: list[dict], abas: int):
    """Reparte as ações em ``abas`` lanes preservando unicidade/caps globais.

    Cada lane começa com open_feed (clone quando o plano só traz um).
    Ativas em round-robin; passivas vão primeiro p/ a reserva de
    espaçamento de cada lane (>=2 passivas antes da 1ª ativa contando o
    open_feed, >=2 entre ativas), o resto vira trailing round-robin.
    Ativa sem espaçamento possível volta em ``puladas`` com motivo —
    nunca violar RF4 muda. Retorna ``(lanes, puladas)`` onde puladas é
    lista de ``(aba, acao)``.
    """
    acoes = list(acoes or [])
    template_open = next((dict(a) for a in acoes if a.get("tipo") == "open_feed"), None)
    if template_open is None:
        template_open = {"tipo": "open_feed", "alvo": "feed", "dwell_s": 0, "gap_s": 0}
    passivas: list[dict] = []
    primeira_open_id = id(next((a for a in acoes if a.get("tipo") == "open_feed"), None))
    for a in acoes:
        if a.get("tipo") in PASSIVAS and id(a) != primeira_open_id:
            passivas.append(dict(a))
    ativas = [dict(a) for a in acoes if a.get("tipo") in ATIVAS]

    lanes_ativas: list[list[dict]] = [[] for _ in range(abas)]
    for i, ativa in enumerate(ativas):
        lanes_ativas[i % abas].append(ativa)

    pool = list(passivas)
    reservadas: list[list[dict]] = [[] for _ in range(abas)]
    mantidas: list[list[dict]] = [[] for _ in range(abas)]
    puladas: list[tuple[int, dict]] = []
    for lane in range(abas):
        da_lane = lanes_ativas[lane]
        if not da_lane:
            continue
        necessidade = 1 + 2 * (len(da_lane) - 1)
        tomada = pool[:necessidade]
        del pool[:len(tomada)]
        reservadas[lane] = list(tomada)
        if len(tomada) < 1:
            capacidade = 0
        else:
            capacidade = 1 + (len(tomada) - 1) // 2
        mantidas[lane] = da_lane[:capacidade]
        for ativa in da_lane[capacidade:]:
            puladas.append((lane, ativa))

    extras: list[list[dict]] = [[] for _ in range(abas)]
    for i, passiva in enumerate(pool):
        extras[i % abas].append(passiva)

    lanes: list[list[dict]] = []
    for lane in range(abas):
        seq: list[dict] = [dict(template_open)]
        reservas = iter(reservadas[lane])
        for j, ativa in enumerate(mantidas[lane]):
            if j == 0:
                primeira = next(reservas, None)
                if primeira is not None:
                    seq.append(primeira)
            else:
                for _ in range(2):
                    prox = next(reservas, None)
                    if prox is not None:
                        seq.append(prox)
            seq.append(ativa)
        seq.extend(extras[lane])
        lanes.append(seq)
    return lanes, puladas


def _escrever_log(caminho: Path, payload: dict) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    dados = (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    fd, tmp_nome = tempfile.mkstemp(dir=str(caminho.parent), prefix=caminho.name + ".", suffix=".tmp")
    tmp = Path(tmp_nome)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(dados)
            handle.flush()
            try:
                os.fsync(handle.fileno())
            except OSError:
                pass
        os.replace(tmp, caminho)
    finally:
        if tmp.exists():
            tmp.unlink()


def _validar_plano(plano: Any, *, conta_id: str, conta_cfg: Any) -> None:
    if not isinstance(plano, dict):
        raise WarmupExecError("plano_invalido", "plano deve ser um objeto")
    if plano.get("schema") != PLAN_SCHEMA:
        raise WarmupExecError(
            "plano_invalido", f"schema inesperado: {plano.get('schema')!r}")
    if str(plano.get("conta") or "") != str(conta_id or ""):
        raise WarmupExecError(
            "plano_divergente", f"plano é da conta {plano.get('conta')!r}, pedido {conta_id!r}")
    if str(plano.get("plataforma") or "").lower() != str(getattr(conta_cfg, "plataforma", "") or "").lower():
        raise WarmupExecError(
            "plano_divergente",
            f"plano plataforma {plano.get('plataforma')!r} != config {getattr(conta_cfg, 'plataforma', '')!r}")
    acoes = plano.get("acoes")
    if not isinstance(acoes, list):
        raise WarmupExecError("plano_invalido", "acoes deve ser uma lista")
    for i, acao in enumerate(acoes):
        if not isinstance(acao, dict) or acao.get("tipo") not in (PASSIVAS | ATIVAS):
            raise WarmupExecError(
                "plano_invalido", f"acao[{i}] com tipo fora do contrato: {acao!r}")
        for campo in ("dwell_s", "gap_s"):
            valor = acao.get(campo, 0)
            if isinstance(valor, bool) or not isinstance(valor, int) or valor < 0:
                raise WarmupExecError(
                    "plano_invalido", f"acao[{i}].{campo} deve ser inteiro >= 0")


# ---------------------------------------------------------------- executor
def executar_warmup(*, conta_id: str, config: Any, estado: Any, plano: Any,
                    warmup_root: Any = None, abas: int = 1, sessao_factory=None,
                    dormir=None, clock=None, run_id: str | None = None,
                    adaptador=None, adaptadores=None) -> dict:
    """Executa o plano confirmado em 1-4 abas paralelas no browser declarado.

    Devolve o dict do log ``warmup-run/1`` (também gravado em
    ``<warmup_root>/<conta>/runs/<run_id>.json``). Levanta
    ``WarmupExecError`` nomeado apenas nas recusas pré-sessão
    (``plano_invalido``/``plano_divergente``/
    ``plataforma_nao_suportada_executor``/``conta_nao_encontrada``) —
    zero sessões criadas nesses casos. Falhas de sonda viram
    ``status=recusado`` no log; fatais no meio, ``parcial``.
    """
    dormir_fn: Callable[[float], None] = dormir or time.sleep
    if isinstance(abas, bool) or not isinstance(abas, int) or not 1 <= abas <= 4:
        raise WarmupExecError("plano_invalido", f"abas deve ser inteiro 1..4, veio {abas!r}")
    warmup_cfg = _warmup_cfg(config)
    contas = warmup_cfg.contas if isinstance(warmup_cfg.contas, dict) else {}
    conta_cfg = contas.get(conta_id)
    if conta_cfg is None:
        raise WarmupExecError("conta_nao_encontrada", f"conta {conta_id!r} fora do warmup")
    _validar_plano(plano, conta_id=conta_id, conta_cfg=conta_cfg)
    plataforma = str(getattr(conta_cfg, "plataforma", "") or "").strip().lower()
    adapter = _adaptador_para(
        plataforma, dormir=dormir_fn, adaptadores=adaptadores, adaptador=adaptador)
    declarado = str(getattr(conta_cfg, "browser", "") or "").strip()
    esperado_norm = _norm_handle(getattr(conta_cfg, "username_esperado", ""))
    if not declarado or not esperado_norm:
        raise WarmupExecError(
            "plano_invalido", "conta sem browser/username_esperado declarado (fail-closed)")

    agora_inicio = _agora(clock)
    run_id_limpo = re.sub(r"[^A-Za-z0-9_-]", "-", str(run_id or "")).strip("-")
    if not run_id_limpo:
        try:
            from core.ids import new_run_id

            run_id_limpo = new_run_id()
        except Exception:
            run_id_limpo = agora_inicio.strftime("%Y%m%d%H%M%S")
    data_plano = str(plano.get("data") or agora_inicio.date().isoformat())
    sha1 = plan_sha1(plano)
    raiz = Path(warmup_root) if warmup_root is not None else raiz_warmup()
    caminho_log = raiz / str(conta_id) / "runs" / f"{run_id_limpo}.json"
    log: dict[str, Any] = {
        "schema": RUN_SCHEMA,
        "run_id": run_id_limpo,
        "conta": str(conta_id),
        "plataforma": plataforma,
        "plan_sha1": sha1,
        "seed": str(plano.get("seed") or ""),
        "data": data_plano,
        "abas": abas,
        "started_at": agora_inicio.isoformat(),
        "finished_at": None,
        "status": "recusado",
        "acoes": [],
        "erro": None,
    }

    def _fechar_log(status: str, erro: str | None) -> dict:
        log["status"] = status
        log["erro"] = erro
        log["finished_at"] = _agora(clock).isoformat()
        _escrever_log(caminho_log, log)
        return log

    if plano.get("dia_de_descanso"):
        return _fechar_log("dia_de_descanso", None)

    tetos = warmup_cfg.tetos_globais
    caps = {
        "like": int(getattr(tetos, "max_like_sessao", 0) or 0),
        "follow": int(getattr(tetos, "max_follow_sessao", 0) or 0),
        "comment": 0,  # F2: comentário é F2b; teto zero aqui.
    }
    allow_handles = set()
    allow_urls = set()
    for alvo_cfg in getattr(conta_cfg, "allowlist", ()) or ():
        if isinstance(alvo_cfg, dict):
            handle, url = alvo_cfg.get("handle", ""), alvo_cfg.get("url", "")
        else:
            handle = getattr(alvo_cfg, "handle", "")
            url = getattr(alvo_cfg, "url", "")
        if str(handle or "").strip():
            allow_handles.add(_norm_handle(handle))
        if str(url or "").strip():
            allow_urls.add(str(url).strip().lower())
            allow_handles.add(_norm_handle(url))

    def _alvo_permitido(alvo: Any) -> bool:
        texto = str(alvo or "").strip()
        return _norm_handle(texto) in allow_handles or texto.lower() in allow_urls

    lanes, puladas_espacamento = _dividir_lanes(list(plano.get("acoes") or []), abas)

    lock = threading.Lock()
    stop = threading.Event()
    resultados: list[dict[str, Any]] = []
    fatal: dict[str, str | None] = {"codigo": None}
    reservados: set[tuple[str, str]] = set()
    contadores = {"like": 0, "follow": 0}

    def _registrar(aba: int, acao: dict, status: str, motivo: str) -> None:
        registro = {
            "aba": aba,
            "tipo": str(acao.get("tipo") or ""),
            "alvo": str(acao.get("alvo") or ""),
            "status": status,
            "motivo": motivo,
            "dwell_s": int(acao.get("dwell_s") or 0),
            "gap_s": int(acao.get("gap_s") or 0),
        }
        with lock:
            resultados.append(registro)

    for aba_idx, acao_pulada in puladas_espacamento:
        _registrar(aba_idx, acao_pulada, "pulado", "espacamento_impossivel")

    def _marcar_fatal(code: str) -> None:
        with lock:
            if fatal["codigo"] is None:
                fatal["codigo"] = code
        stop.set()

    def _salvar_estado() -> None:
        salvar_estado(str(conta_id), estado, base=raiz)

    def _confirmar(aba: int, acao: dict, tipo: str) -> None:
        """Persiste a ação CONFIRMADA (estado + disco) e registra ok."""
        alvo = str(acao.get("alvo") or "")
        instante = _agora(clock).isoformat()
        with lock:
            acoes_estado = _estado_get(estado, "acoes", None)
            if not isinstance(acoes_estado, dict):
                acoes_estado = {}
                _estado_set(estado, "acoes", acoes_estado)
            acoes_estado[f"{alvo}|{tipo}"] = {"ultima_vez": instante}
            if tipo == "follow":
                seguindo = _estado_get(estado, "seguindo", None)
                if not isinstance(seguindo, list):
                    seguindo = []
                    _estado_set(estado, "seguindo", seguindo)
                if _norm_handle(alvo) not in {_norm_handle(h) for h in seguindo}:
                    seguindo.append(alvo)
            _salvar_estado()
        _registrar(aba, acao, "ok", "")

    def _reservar(tipo: str, alvo: Any) -> str | None:
        """Reserva slot global (tipo+alvo único, teto por sessão); None = ok."""
        chave = (tipo, _norm_handle(alvo))
        with lock:
            if chave in reservados:
                return "alvo_duplicado_no_run"
            if contadores.get(tipo, 0) >= caps.get(tipo, 0):
                return "teto_sessao_excedido"
            reservados.add(chave)
            contadores[tipo] = contadores.get(tipo, 0) + 1
            return None

    def _executar_ativa(aba: int, sessao, acao: dict) -> None:
        tipo = str(acao.get("tipo") or "")
        alvo = acao.get("alvo") or ""
        if tipo == "comment":
            _registrar(aba, acao, "pulado", "comentario_f2b")
            return
        if not _alvo_permitido(alvo):
            _registrar(aba, acao, "pulado", "alvo_fora_da_allowlist")
            return
        motivo_reserva = _reservar(tipo, alvo)
        if motivo_reserva:
            _registrar(aba, acao, "pulado", motivo_reserva)
            return
        gap = int(acao.get("gap_s") or 0)
        dwell = int(acao.get("dwell_s") or 0)
        if gap:
            dormir_fn(gap)
        adapter.proximo_conteudo(sessao, alvo)
        if dwell:
            dormir_fn(dwell)
        if adapter.sinal_bloqueio(sessao):
            raise WarmupExecError(
                "sessao_bloqueada", f"bloqueio detectado antes de {tipo} em {alvo}")
        if tipo == "like":
            antes = adapter.estado_like(sessao)
            if antes is True:
                _registrar(aba, acao, "pulado", "ja_curtido")
                return
            if antes is None:
                _registrar(aba, acao, "pulado", "estado_desconhecido")
                return
            if not adapter.clicar_like(sessao):
                _registrar(aba, acao, "pulado", "like_nao_encontrado")
                return
            if adapter.estado_like(sessao) is not True:
                _registrar(aba, acao, "erro", "estado_nao_confirmado_pos_clique")
                return
            _confirmar(aba, acao, "like")
            return
        # follow
        antes = adapter.estado_follow(sessao)
        if antes is True:
            _registrar(aba, acao, "pulado", "ja_seguindo")
            return
        if antes is None:
            _registrar(aba, acao, "pulado", "estado_desconhecido")
            return
        if not adapter.clicar_follow(sessao):
            _registrar(aba, acao, "pulado", "follow_nao_encontrado")
            return
        if adapter.estado_follow(sessao) is not True:
            _registrar(aba, acao, "erro", "estado_nao_confirmado_pos_clique")
            return
        _confirmar(aba, acao, "follow")

    def _executar_passiva(sessao, acao: dict) -> None:
        tipo = str(acao.get("tipo") or "")
        alvo = acao.get("alvo") or ""
        gap = int(acao.get("gap_s") or 0)
        dwell = int(acao.get("dwell_s") or 0)
        if gap:
            dormir_fn(gap)
        if tipo == "open_feed":
            adapter.abrir_feed(sessao)
        elif tipo == "watch":
            adapter.assistir(sessao, alvo)
        elif tipo == "scroll":
            adapter.rolar(sessao)
        elif tipo == "view_profile":
            adapter.abrir_perfil(sessao, alvo)
        elif tipo == "pause":
            adapter.pausar(sessao)
        if dwell:
            dormir_fn(dwell)

    def _sondar(sessao, _idx: int) -> None:
        """Probe pré-ação: browser declarado, login, bloqueio, identidade."""
        visivel = getattr(sessao, "browser_id", None)
        if visivel is not None and str(visivel).strip() \
                and str(visivel).strip().lower() != declarado.lower():
            raise WarmupExecError(
                "browser_errado",
                f"aba abriu no browser {visivel!r}, declarado é {declarado!r}")
        adapter.verificar_login(sessao)
        if adapter.sinal_bloqueio(sessao):
            raise WarmupExecError(
                "sessao_bloqueada", "sinal de login/bot-check na sonda pré-ação")
        identidade = _norm_handle(adapter.ler_identidade(sessao) or "")
        if not identidade:
            raise WarmupExecError(
                f"identidade_nao_exposta:{plataforma}",
                "identidade não exposta na superfície da plataforma")
        if identidade != esperado_norm:
            raise WarmupExecError(
                "conta_errada",
                f"conta lida @{identidade} != esperado @{esperado_norm}")

    def _codigo_de(exc: BaseException, padrao: str) -> str:
        code = str(getattr(exc, "code", "") or getattr(exc, "codigo", "") or "")
        if code in {"login_necessario", "login"}:
            return "sessao_bloqueada"
        return code or padrao

    sessoes: list[Any] = []
    try:
        factory = sessao_factory or _sessao_padrao
        try:
            for idx in range(abas):
                sessoes.append(factory(
                    grupo=f"warmup-{conta_id}-{run_id_limpo}-{idx}",
                    browser_id=declarado))
        except Exception as exc:
            code = _codigo_de(exc, "browser_errado")
            return _fechar_log("recusado", code)

        # Fase 1 — sonda em TODAS as abas antes de qualquer ação.
        erros_sonda: list[tuple[int, str]] = []

        def _sondar_guard(idx_sessao):
            idx, sessao = idx_sessao
            try:
                _sondar(sessao, idx)
            except WarmupExecError as exc:
                erros_sonda.append((idx, exc.code))
            except Exception as exc:
                erros_sonda.append((idx, _codigo_de(exc, "sessao_bloqueada")))

        with ThreadPoolExecutor(max_workers=abas) as pool:
            list(pool.map(_sondar_guard, list(enumerate(sessoes))))
        if erros_sonda:
            erros_sonda.sort()
            log["acoes"] = list(resultados)
            return _fechar_log("recusado", erros_sonda[0][1])

        # Execução começou: conta a sessão UMA vez (independente das abas).
        try:
            with lock:
                por_dia = _estado_get(estado, "sessoes_por_dia", None)
                if not isinstance(por_dia, dict):
                    por_dia = {}
                    _estado_set(estado, "sessoes_por_dia", por_dia)
                por_dia[data_plano] = int(por_dia.get(data_plano, 0) or 0) + 1
                _estado_set(estado, "ultima_sessao_at", agora_inicio.isoformat())
                _salvar_estado()
        except Exception as exc:
            log["acoes"] = list(resultados)
            return _fechar_log("recusado", _codigo_de(exc, "erro_execucao"))

        # Fase 2 — lanes em paralelo; fatal liga `stop` p/ as demais abas.
        def _trabalhar_lane(aba: int, sessao) -> None:
            for acao in lanes[aba]:
                if stop.is_set():
                    _registrar(aba, acao, "pulado", "parada_fatal")
                    continue
                try:
                    if adapter.sinal_bloqueio(sessao):
                        raise WarmupExecError(
                            "sessao_bloqueada",
                            "sinal de login/bot-check durante o run")
                    if acao.get("tipo") in ATIVAS:
                        _executar_ativa(aba, sessao, acao)
                    else:
                        _executar_passiva(sessao, acao)
                        _registrar(aba, acao, "ok", "")
                except WarmupExecError as exc:
                    _registrar(aba, acao, "erro", exc.code)
                    _marcar_fatal(exc.code)
                except Exception as exc:
                    code = _codigo_de(exc, "erro_execucao")
                    _registrar(aba, acao, "erro", code)
                    _marcar_fatal(code)

        with ThreadPoolExecutor(max_workers=abas) as pool:
            futuros = [
                pool.submit(_trabalhar_lane, idx, sessoes[idx]) for idx in range(abas)
            ]
            for fut in futuros:
                fut.result()

        log["acoes"] = list(resultados)
        if fatal["codigo"]:
            return _fechar_log("parcial", fatal["codigo"])
        if any(r["status"] == "erro" for r in resultados):
            return _fechar_log("parcial", None)
        return _fechar_log("ok", None)
    finally:
        for sessao in sessoes:
            try:
                sessao.fechar()
            except Exception:
                pass
