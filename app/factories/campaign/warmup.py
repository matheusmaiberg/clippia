"""Executor do aquecimento (F2, RF6-RF9/RF11): plano confirmado -> abas browse.

Núcleo genérico por plataforma atrás de adaptador (``ADAPTERS`` por
``plataforma``; só TikTok implementado — outra plataforma recusa nomeado
``plataforma_nao_suportada_executor`` antes de qualquer sessão). Roda
1-4 abas em paralelo no MESMO browser declarado (uma sessão
``BrowseBridgeSessao`` por aba, grupo ``warmup-<conta>-<run>-<idx>``,
nunca fallback p/ browser padrão — o pai fail-closed já mora em
``crsubmit.BrowseSessao``).

Travas duras (fail-closed, sem retry cego):
- sonda pré-ação em TODAS as abas (browser declarado OBRIGATÓRIO e
  visível na sessão, login, bloqueio/bot-check — falha de avaliação
  recusa — e identidade lida na superfície da plataforma ==
  ``username_esperado`` normalizado) — qualquer aba falhando aborta o
  run inteiro antes da primeira ação; identidade é RECHECADA antes de
  cada ação ativa (mesmo as puladas) e ``stop`` é rechecado ali;
- allowlist só aceita handle ou URL TikTok válida (host tiktok.com e
  path ``/@handle`` ou ``/@handle/video/<id>``) — URL de outro host
  nunca normaliza p/ handle permitido;
- ``comment``, ``like`` e ``follow`` em run são sempre pulados
  (``comentario_f2b`` / ``like_pulado_live`` / ``follow_pulado_live``)
  — nada digitado/clicado: seletores de like e targeting de follow
  (página de perfil validada + botão escopado) NÃO estão provados em
  live (revisão de segurança 2026-12-30);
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
import unicodedata
from urllib.parse import urlparse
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
_JS_DADOS_EMBUTIDOS = """/*clippia-warmup-tiktok:dados-embutidos*/ (() => {
  const out = {videos: [], usuario: '', seguindo: null, curtiu: null};
  const coletar = (no) => {
    if (!no || typeof no !== 'object') return;
    if (Array.isArray(no)) { no.forEach(coletar); return; }
    if (no.id && (no.desc !== undefined || no.video !== undefined)) {
      const autor = (no.author && (no.author.uniqueId || no.author.id))
        || (no.authorUniqueId) || '';
      if (autor) out.videos.push({id: String(no.id), autor: String(autor).replace(/^@/, '')});
    }
    if (no.uniqueId) out.usuario = String(no.uniqueId).replace(/^@/, '');
    for (const v of Object.values(no)) coletar(v);
  };
  for (const s of document.querySelectorAll('script')) {
    const t = s.textContent || '';
    if (!t.includes('__')) continue;
    // JSON aninhado no payload da página: tenta só o texto inteiro de
    // cada script; se falhar, cai p/ o href via JS no Python.
    try { coletar(JSON.parse(t)); } catch (e) {}
  }
  const vistos = new Set();
  out.videos = out.videos.filter(v => {
    const k = v.autor + '/' + v.id;
    if (vistos.has(k)) return false;
    vistos.add(k);
    return true;
  }).slice(0, 20);
  return out;
})()"""
_JS_PRIMEIRO_VIDEO = """/*clippia-warmup-tiktok:primeiro-video*/ (() => {
  const a = [...document.querySelectorAll('a[href]')]
    .find(x => /@[^/]+\\/video\\/\\d+/.test(x.href || ''));
  return a ? a.href : '';
})()"""
# Sem fonte JS provada p/ "viewer segue o alvo?" (followingCount do PERFIL
# é contagem do alvo, não relação viewer->alvo) nem p/ clique de follow
# escopado ao perfil: follow fica pulado em run (ver _executar_ativa).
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
# _JS_LIKE_STATE é só LEITURA (diagnóstico); clique de like removido de
# propósito — like pula em run até o seletor ser provado em live.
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


_HANDLE_RE = re.compile(r"[\w.]+")
_TIKTOK_PATH_RE = re.compile(r"/@([\w.]+)(?:/(?:video/\d+/?)?)?")


def _handle_de_url_tiktok(texto: str) -> str:
    """Handle de uma URL TikTok válida (host ``*.tiktok.com`` + path
    ``/@handle`` ou ``/@handle/video/<id>``); "" p/ qualquer outra forma
    — host de terceiros NUNCA vira handle permitido."""
    try:
        parsed = urlparse(texto)
    except Exception:
        return ""
    host = (parsed.hostname or "").lower()
    if host != "tiktok.com" and not host.endswith(".tiktok.com"):
        return ""
    m = _TIKTOK_PATH_RE.fullmatch(parsed.path or "")
    if not m:
        return ""
    return unicodedata.normalize("NFKC", m.group(1)).lower()


def _norm_handle(valor: Any) -> str:
    """Normaliza handle (“@User”, “user”, URL TikTok válida) p/ minúsculo
    sem @; "" = forma inválida/não-TikTok (fail-closed nos chamadores)."""
    texto = str(valor or "").strip()
    if texto.lower().startswith(("http://", "https://")):
        return _handle_de_url_tiktok(texto)
    if "://" in texto or "/" in texto or "\\" in texto:
        return ""
    handle = unicodedata.normalize("NFKC", texto).lstrip("@").lower()
    if not handle or not _HANDLE_RE.fullmatch(handle):
        return ""
    return handle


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



class TikTokAdapter:
    """TikTok via browse: identidade no Studio content (mesma trava do
    ``browserpost._checar_conta``), feed em /foryou.

    Like/follow são CONSERVADORES e sem clique: ``estado_*`` só lê
    (JS de estado p/ like, rótulos p/ follow — diagnósticos não provados
    em live) e ``clicar_*`` sempre devolve ``False``. O executor pula
    like/follow em run antes de chamar qualquer um dos quatro.
    """

    plataforma = "tiktok"

    def __init__(self, *, dormir=None, tentativas: int = 12, espera_s: float = 0.5):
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
        except Exception as exc:  # fail-closed: avaliação quebrada != logado
            raise WarmupExecError(
                "sessao_bloqueada", "falha ao avaliar login na aba de aquecimento") from exc
        if isinstance(res, dict) and res.get("login"):
            raise WarmupExecError(
                "sessao_bloqueada", "sessão não logada no TikTok (login necessário)")

    def ler_identidade(self, sessao) -> str | None:
        """Identidade do dono via ``_JS_CONTA``: /foryou primeiro (header
        expõe o link do perfil logado — provado live 2026-12-30; o handle
        só apareceu na 8ª leitura, ~7,4s após navegar, por isso o default
        é 12 tentativas); Studio só como fallback (aí o link/@ aparece
        quando há vídeos). Normalizado (sem @, minúsculo); "" = identidade
        não exposta em nenhuma superfície (executor recusa fail-closed;
        divergente vira ``conta_errada`` lá)."""
        for url in (TIKTOK_FEED_URL, TIKTOK_CONTENT_URL):
            sessao.navegar(url)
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
            if lida:
                return lida
        return ""

    def sinal_bloqueio(self, sessao) -> bool:
        # Fail-closed: avaliação quebrada levanta sessao_bloqueada em vez
        # de fingir "sem bloqueio" (sonda e lane tratam como fatal).
        try:
            return bool(sessao.avaliar(_JS_BLOQUEIO, timeout=15))
        except Exception as exc:
            raise WarmupExecError(
                "sessao_bloqueada", "falha ao avaliar bloqueio/bot-check") from exc

    # -- navegação/feed -----------------------------------------------------
    def abrir_feed(self, sessao) -> None:
        sessao.navegar(TIKTOK_FEED_URL)

    def abrir_perfil(self, sessao, alvo) -> None:
        handle = _norm_handle(alvo)
        if not handle:
            raise WarmupExecError(
                "alvo_fora_da_allowlist",
                "alvo não é handle nem URL TikTok válida")
        sessao.navegar(f"https://www.tiktok.com/@{handle}")

    def proximo_conteudo(self, sessao, alvo) -> None:
        if _eh_feed(alvo):
            try:
                sessao.avaliar(_JS_SCROLL, timeout=15)
            except Exception:
                pass
            return
        self.abrir_perfil(sessao, alvo)
        # 1º JS/dados embutidos (rápido, sem snapshot DOM).
        url_video = ""
        try:
            dados = sessao.avaliar(_JS_DADOS_EMBUTIDOS, timeout=15)
            if isinstance(dados, dict):
                handle = _norm_handle(alvo)
                for video in dados.get("videos") or []:
                    if isinstance(video, dict) and _norm_handle(video.get("autor")) == handle:
                        vid = str(video.get("id") or "")
                        if vid:
                            url_video = f"https://www.tiktok.com/@{handle}/video/{vid}"
                            break
        except Exception:
            url_video = ""
        # 2º hrefs da página via JS (ainda sem snapshot).
        if not url_video:
            try:
                achado = sessao.avaliar(_JS_PRIMEIRO_VIDEO, timeout=15)
                if isinstance(achado, str):
                    url_video = achado.strip()
            except Exception:
                url_video = ""
        # Fallback DOM/snapshot só se o JS não achou nada.
        if not url_video:
            try:
                snap = sessao.snapshot()
                texto = snap if isinstance(snap, str) else json.dumps(snap, ensure_ascii=False)
                m = _VIDEO_URL_RE.search(str(texto or ""))
                url_video = m.group(0) if m else ""
            except Exception:
                url_video = ""
        # Autor validado p/ TODAS as fontes (dados/href/snapshot): vídeo de
        # outro autor é descartado — fica no perfil, nunca navega errado.
        if url_video and _norm_handle(url_video) != _norm_handle(alvo):
            url_video = ""
        if url_video:
            try:
                sessao.navegar(url_video)
            except Exception as exc:
                raise WarmupExecError(
                    "erro_execucao", "falha ao navegar p/ vídeo do alvo") from exc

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
        # Sem fonte JS provada de relação viewer->alvo: só rótulos
        # visíveis — diagnóstico; o executor NÃO chama isto em run
        # (follow pula antes, como like).
        rotulos = [r for r, _ in _rotulos_snapshot(sessao)]
        if any(r == "seguindo" or r.startswith("seguindo ") or r == "following"
               or r.startswith("following ") for r in rotulos):
            return True
        if any(r == "seguir" or r.startswith("seguir ") or r == "follow"
               or r.startswith("follow ") for r in rotulos):
            return False
        return None

    def clicar_follow(self, sessao) -> bool:
        # PROIBIDO até provar em live: página é o perfil do ALVO validado
        # (handle atual == alvo) + botão Seguir escopado ao header do
        # perfil. Clique no 1º "Seguir" da página pode seguir conta de
        # sugestão/vídeo alheio — irreversível, sem desfazer.
        return False

    def estado_like(self, sessao) -> bool | None:
        # Primário: JS de estado (data-e2e/aria). Fallback DOM por rótulo.
        # (O executor pula like em run antes de chamar isto — decisão do operador.)
        try:
            valor_js = sessao.avaliar(_JS_LIKE_STATE, timeout=15)
            if isinstance(valor_js, bool):
                return valor_js
        except Exception:
            pass
        rotulos = [r for r, _ in _rotulos_snapshot(sessao)]
        if any(r in {"curtido", "descurtir", "liked", "unlike"}
               or r.startswith("curtido ") for r in rotulos):
            return True
        if any(r == "curtir" or r.startswith("curtir ") or r == "like"
               or r.startswith("like ") for r in rotulos):
            return False
        return None

    def clicar_like(self, sessao) -> bool:
        # PROIBIDO até o seletor ser provado em live (decisão do operador):
        # like pula em run antes de qualquer leitura/clique.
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
        # Conservação: passiva reservada mas não consumida pelo
        # espaçamento volta como trailing — nunca some em silêncio.
        seq.extend(list(reservas))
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

    resultados: list[dict[str, Any]] = []

    def _fechar_log(status: str, erro: str | None) -> dict:
        # Centraliza: TODO caminho de saída carrega as ações já registradas.
        log["acoes"] = list(resultados)
        log["status"] = status
        log["erro"] = erro
        log["finished_at"] = _agora(clock).isoformat()
        _escrever_log(caminho_log, log)
        return log

    if plano.get("dia_de_descanso"):
        return _fechar_log("dia_de_descanso", None)

    # Tetos por sessão já foram aplicados pelo planner; no executor toda
    # ativa pula (like/follow/comment) — nenhum slot é consumido aqui.
    allow_handles = set()
    allow_urls = set()
    for alvo_cfg in getattr(conta_cfg, "allowlist", ()) or ():
        if isinstance(alvo_cfg, dict):
            handle, url = alvo_cfg.get("handle", ""), alvo_cfg.get("url", "")
        else:
            handle = getattr(alvo_cfg, "handle", "")
            url = getattr(alvo_cfg, "url", "")
        if str(handle or "").strip():
            h = _norm_handle(handle)
            if h:
                allow_handles.add(h)
        if str(url or "").strip():
            # URL de host/path não-TikTok nunca entra (nem como handle
            # extraído, nem como match exato).
            h_url = _handle_de_url_tiktok(str(url).strip())
            if h_url:
                allow_urls.add(str(url).strip().lower())
                allow_handles.add(h_url)

    # Gate de allowlist (host/path validados acima): o caminho de clique
    # futuro TEM de consultar isto antes de reservar — hoje as ativas
    # pulam antes de qualquer clique, então ele só documenta a trava.
    def _alvo_permitido(alvo: Any) -> bool:
        texto = str(alvo or "").strip()
        norm = _norm_handle(texto)
        if norm and norm in allow_handles:
            return True
        return texto.lower() in allow_urls

    lanes, puladas_espacamento = _dividir_lanes(list(plano.get("acoes") or []), abas)

    lock = threading.Lock()
    stop = threading.Event()
    fatal: dict[str, str | None] = {"codigo": None}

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

    def _rechecar_identidade(sessao) -> None:
        """Identidade revalidada na superfície da plataforma; divergente/
        não exposta levanta o código nomeado (lane vira fatal)."""
        identidade = _norm_handle(adapter.ler_identidade(sessao) or "")
        if not identidade:
            raise WarmupExecError(
                f"identidade_nao_exposta:{plataforma}",
                "identidade não exposta na rechecagem pré-ativa")
        if identidade != esperado_norm:
            raise WarmupExecError(
                "conta_errada",
                f"conta lida @{identidade} != esperado @{esperado_norm}")

    def _executar_ativa(aba: int, sessao, acao: dict) -> None:
        # Guardas rechecadas MESMO p/ ativas puladas: stop (fatal em outra
        # aba pode ter ligado durante gap/dwell alheio) e identidade
        # (troca de conta no meio do run vira fatal, não clique).
        # Qualquer clique futuro TEM de passar por estas duas guardas
        # imediatamente antes — hoje não há clique nenhum em run.
        tipo = str(acao.get("tipo") or "")
        if stop.is_set():
            _registrar(aba, acao, "pulado", "parada_fatal")
            return
        _rechecar_identidade(sessao)
        if stop.is_set():
            _registrar(aba, acao, "pulado", "parada_fatal")
            return
        if tipo == "comment":
            _registrar(aba, acao, "pulado", "comentario_f2b")
            return
        if tipo == "like":
            # Decisão do operador (2026-12-30): em run, like pula sempre sem
            # tentar clicar — seletor de like do TikTok não está provado
            # em uso real. Nada de estado_like/clicar_like aqui.
            _registrar(aba, acao, "pulado", "like_pulado_live")
            return
        if tipo == "follow":
            # Revisão de segurança (2026-12-30): targeting de follow NÃO
            # está provado (perfil validado + botão escopado) e a leitura
            # via API era semanticamente errada — pula como like até
            # provar em fixture/live supervisionado. Nada de navegar ao
            # alvo, ler estado ou clicar por aqui.
            _registrar(aba, acao, "pulado", "follow_pulado_live")
            return
        _registrar(aba, acao, "pulado", "tipo_ativo_nao_suportado")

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
        # Browser visível OBRIGATÓRIO e igual ao declarado: atributo
        # ausente/vazio recusa (nunca fail-open em sessão customizada).
        try:
            visivel = getattr(sessao, "browser_id", None)
        except Exception:
            visivel = None
        if not visivel or not str(visivel).strip() \
                or str(visivel).strip().lower() != declarado.lower():
            raise WarmupExecError(
                "browser_errado",
                f"aba sem browser declarado visível {visivel!r}, esperado {declarado!r}")
        adapter.verificar_login(sessao)
        if adapter.sinal_bloqueio(sessao):
            raise WarmupExecError(
                "sessao_bloqueada", "sinal de login/bot-check na sonda pré-ação")
        _rechecar_identidade(sessao)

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
