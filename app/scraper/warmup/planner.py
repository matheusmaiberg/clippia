"""Planejador puro do aquecimento (RF2-RF4, RF13): estado+config+seed -> plano.

Sem I/O, sem navegador, sem importar ``factories/*`` (molde do pacote
``app/scraper/``). Tempos são inteiros sorteados em faixas da config por um
único ``random.Random(seed)``; o dia de descanso usa um ``Random`` derivado
por (seed, data, conta) para não consumir o sorteio principal.
"""
from __future__ import annotations

import hashlib
import math
import random
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from ..config import WarmupConfig
from .models import PLAN_SCHEMA

PASSIVAS = frozenset({"open_feed", "watch", "scroll", "view_profile", "pause"})
ATIVAS = frozenset({"like", "follow", "comment"})


class WarmupPlanError(ValueError):
    """Recusa nomeada do planejador; ``code`` é o código do PRD §7.6."""

    def __init__(self, code: str, detalhe: str = ""):
        super().__init__(f"{code}: {detalhe}" if detalhe else code)
        self.code = code


def _desembrulhar(config: Any) -> WarmupConfig:
    if isinstance(config, WarmupConfig):
        return config
    warmup = getattr(config, "warmup", None)
    if isinstance(warmup, WarmupConfig):
        return warmup
    if isinstance(config, dict) and isinstance(config.get("warmup"), WarmupConfig):
        return config["warmup"]
    raise WarmupPlanError("config_invalida", "esperado ScraperConfig ou WarmupConfig")


def _campo(estado: Any, nome: str, padrao: Any) -> Any:
    if isinstance(estado, dict):
        return estado.get(nome, padrao)
    return getattr(estado, nome, padrao)


def _normalizar(handle: Any) -> str:
    return str(handle or "").strip().lstrip("@").lower()


def _parse_dt(valor: Any) -> datetime | None:
    if isinstance(valor, datetime):
        dt = valor
    elif isinstance(valor, date):
        dt = datetime.combine(valor, time.min)
    elif isinstance(valor, str) and valor.strip():
        texto = valor.strip()
        if texto.endswith(("Z", "z")):
            texto = texto[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(texto)
        except ValueError:
            try:
                dt = datetime.combine(date.fromisoformat(texto), time.min)
            except ValueError:
                return None
    else:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _ultima_vez(estado: Any, alvo: str, tipo: str) -> str | None:
    acoes = _campo(estado, "acoes", {}) or {}
    if not isinstance(acoes, dict):
        return None
    chave = f"{alvo}|{tipo}"
    entrada = acoes.get(chave)
    if entrada is None:
        for k, v in acoes.items():
            if "|" in str(k):
                a_k, t_k = str(k).rsplit("|", 1)
                if _normalizar(a_k) == _normalizar(alvo) and t_k == tipo:
                    entrada = v
                    break
    if isinstance(entrada, dict):
        valor = entrada.get("ultima_vez")
        return valor if isinstance(valor, str) else None
    return entrada if isinstance(entrada, str) else None


def _em_cooldown(estado: Any, alvo: str, tipo: str, cooldown_h: float,
                 referencia: datetime) -> bool:
    ultima = _ultima_vez(estado, alvo, tipo)
    if ultima is None:
        return False
    dt = _parse_dt(ultima)
    if dt is None:
        return True  # data ilegível = fail-closed: trata como em cooldown
    return referencia < dt + timedelta(hours=float(cooldown_h))


def _get(obj: Any, chave: str) -> Any:
    if isinstance(obj, dict):
        return obj.get(chave)
    return getattr(obj, chave, None)


def _draft_aprovado(draft: Any, *, conta_id: str, alvo: str,
                    referencia: datetime) -> dict[str, str] | None:
    """Confere um rascunho p/ ``alvo``; volta só {draft_id, texto_sha1} ou None.

    Contrato estrito (RF17): status/conta/texto/draft_id/expira_em presentes
    e ``texto_sha1`` conferido contra o texto — campo ausente nunca aprova.
    """
    if str(_get(draft, "status") or "").strip().lower() != "aprovado":
        return None
    if str(_get(draft, "conta") or "") != conta_id:
        return None
    if _normalizar(_get(draft, "alvo")) != _normalizar(alvo):
        return None
    expira = _parse_dt(_get(draft, "expira_em"))
    if expira is None or expira <= referencia:
        return None
    texto = _get(draft, "texto")
    if not isinstance(texto, str) or not texto.strip():
        return None
    texto_sha1 = str(_get(draft, "texto_sha1") or "")
    if hashlib.sha1(texto.encode("utf-8")).hexdigest() != texto_sha1:
        return None
    draft_id = str(_get(draft, "draft_id") or "")
    if not draft_id:
        return None
    return {"draft_id": draft_id, "texto_sha1": texto_sha1}


def _plano_base(conta_id: str, plataforma: str, data: date, seed: str,
                passivo_pct: int, *, dia_de_descanso: bool,
                acoes: list[dict[str, Any]]) -> dict[str, Any]:
    passivas = sum(1 for a in acoes if a["tipo"] in PASSIVAS)
    ativas = sum(1 for a in acoes if a["tipo"] in ATIVAS)
    return {
        "schema": PLAN_SCHEMA,
        "conta": conta_id,
        "plataforma": plataforma,
        "data": data.isoformat(),
        "seed": seed,
        "passivo_pct": passivo_pct,
        "dia_de_descanso": dia_de_descanso,
        "acoes": acoes,
        "contadores": {"passivas": passivas, "ativas": ativas},
    }


def planejar(conta_id: str, config: Any, estado: Any, *, data: date | datetime,
             seed: str, rascunhos_aprovados: Any = None) -> dict[str, Any]:
    """Monta o ``warmup-plan/1`` da conta em ``data``; recusa nomeada nos kill switches."""
    w = _desembrulhar(config)
    if not w.enabled:
        raise WarmupPlanError("warmup_desativado", "warmup.enabled=false")
    contas = w.contas if isinstance(w.contas, dict) else {}
    conta = contas.get(conta_id)
    if conta is None:
        raise WarmupPlanError("conta_nao_encontrada", f"conta {conta_id!r} fora de warmup.contas")
    if not conta.enabled:
        raise WarmupPlanError("conta_desativada", f"conta {conta_id!r} com enabled=false")

    if isinstance(data, datetime):
        data = data.date()
    elif isinstance(data, str):
        try:
            data = date.fromisoformat(data)
        except ValueError as exc:
            raise WarmupPlanError("data_invalida", f"data inválida: {data!r}") from exc

    tetos = w.tetos_globais
    faixas = w.faixas
    comentarios_cfg = w.comentarios
    seed_str = str(seed)
    referencia = datetime.combine(data, time.min, tzinfo=timezone.utc)

    # Dia de descanso sorteado por (data, conta) — §7.4, Random derivado.
    prob = float(tetos.dias_descanso_prob or 0.0)
    sorteio = random.Random(f"{seed_str}:{data.isoformat()}:{conta_id}:descanso").random()
    if sorteio < prob:
        return _plano_base(conta_id, conta.plataforma, data, seed_str, w.passivo_pct,
                           dia_de_descanso=True, acoes=[])

    sessoes = _campo(estado, "sessoes_por_dia", {}) or {}
    hoje = sessoes.get(data.isoformat(), 0) if isinstance(sessoes, dict) else 0
    if isinstance(hoje, bool) or not isinstance(hoje, int):
        hoje = 0
    if hoje >= tetos.max_sessoes_dia:
        raise WarmupPlanError(
            "teto_diario",
            f"conta {conta_id!r} já tem {hoje} sessão(ões) em {data.isoformat()} "
            f"(teto {tetos.max_sessoes_dia})")

    rng = random.Random(seed_str)
    duracao_alvo = rng.randint(faixas.duracao_sessao_min_s[0], faixas.duracao_sessao_min_s[1])

    # --- ativas candidatas (alvo nunca repetido; caps por tipo) ---
    seguindo_norm = {_normalizar(h) for h in (_campo(estado, "seguindo", []) or [])}
    comentarios_por_dia = _campo(estado, "comentarios_por_dia", {}) or {}
    comentarios_hoje = (
        comentarios_por_dia.get(data.isoformat(), 0)
        if isinstance(comentarios_por_dia, dict) else 0)
    caps = {
        "like": int(tetos.max_like_sessao),
        "follow": int(tetos.max_follow_sessao),
        "comment": min(int(comentarios_cfg.max_por_sessao), 1) if comentarios_cfg.enabled else 0,
    }
    if caps["comment"] > 0 and (
            not isinstance(comentarios_hoje, int) or isinstance(comentarios_hoje, bool)
            or comentarios_hoje >= comentarios_cfg.max_por_dia):
        caps["comment"] = 0
    if w.passivo_pct >= 100:
        caps = {tipo: 0 for tipo in caps}

    handles = [a.handle for a in conta.allowlist]
    ordem = list(handles)
    rng.shuffle(ordem)
    candidatas: list[dict[str, Any]] = []
    for alvo in ordem:
        if not any(caps.values()):
            break
        elegiveis: list[str] = []
        if caps["like"] > 0 and not _em_cooldown(
                estado, alvo, "like", tetos.cooldown_like_h, referencia):
            elegiveis.append("like")
        if caps["follow"] > 0 and _normalizar(alvo) not in seguindo_norm and not _em_cooldown(
                estado, alvo, "follow", tetos.cooldown_follow_h, referencia):
            elegiveis.append("follow")
        draft_info: dict[str, str] | None = None
        if caps["comment"] > 0 and not _em_cooldown(
                estado, alvo, "comment", comentarios_cfg.cooldown_alvo_h, referencia):
            for draft in (rascunhos_aprovados or []):
                draft_info = _draft_aprovado(
                    draft, conta_id=conta_id, alvo=alvo, referencia=referencia)
                if draft_info:
                    break
            if draft_info:
                elegiveis.append("comment")
        if not elegiveis:
            continue
        rng.shuffle(elegiveis)
        tipo = elegiveis[0]
        caps[tipo] -= 1
        candidata: dict[str, Any] = {"tipo": tipo, "alvo": alvo}
        if tipo == "comment" and draft_info:
            candidata.update(draft_info)
        candidatas.append(candidata)

    reservados = {c["alvo"] for c in candidatas}
    pool_view = [h for h in handles if h not in reservados]
    usados_view: set[str] = set()

    def faixa_dwell(tipo: str) -> tuple[int, int]:
        if tipo == "comment":
            return comentarios_cfg.dwell_ler_comentarios_s
        if tipo in ("watch", "view_profile", "like", "follow"):
            return faixas.dwell_watch_s
        return faixas.dwell_scroll_s

    def nova_passiva(primeira: bool = False) -> dict[str, Any]:
        if primeira:
            tipo, alvo = "open_feed", "feed"
        else:
            disponiveis = [h for h in pool_view if h not in usados_view]
            pool = ["watch", "scroll", "pause"] + (["view_profile"] if disponiveis else [])
            tipo = rng.choice(pool)
            if tipo == "view_profile":
                alvo = rng.choice(disponiveis)
                usados_view.add(alvo)
            else:
                alvo = "feed"
        lo, hi = faixa_dwell(tipo)
        return {
            "tipo": tipo,
            "alvo": alvo,
            "dwell_s": rng.randint(lo, hi),
            "gap_s": 0 if primeira else rng.randint(
                faixas.gap_entre_acoes_s[0], faixas.gap_entre_acoes_s[1]),
        }

    # --- sequência passiva até a duração-alvo sorteada ---
    passivas: list[dict[str, Any]] = [nova_passiva(primeira=True)]
    total = passivas[0]["dwell_s"] + passivas[0]["gap_s"]
    while total < duracao_alvo:
        acao = nova_passiva()
        passivas.append(acao)
        total += acao["dwell_s"] + acao["gap_s"]
        if len(passivas) > 10_000:
            raise WarmupPlanError("plano_invalido", "sequência passiva não convergiu")

    # RF3/RF4 estrutural: passivas bastantes p/ a proporção e o espaçamento.
    k = len(candidatas)
    if k:
        if w.passivo_pct <= 0:
            rf3 = 0
        elif w.passivo_pct < 100:
            rf3 = math.ceil(k * w.passivo_pct / (100 - w.passivo_pct))
        else:
            rf3 = len(passivas)  # inalcançável: caps zerados acima
        necessario = max(rf3, 4 * k - 2)
        while len(passivas) < necessario:
            passivas.append(nova_passiva())

    # --- posições sorteadas das ativas (nunca 1ª, >=2 passivas entre) ---
    posicoes: list[int] = []
    minimo = 2
    for idx in range(k):
        restantes = k - idx - 1
        maximo = len(passivas) - 2 * restantes
        if maximo < minimo:
            raise WarmupPlanError("plano_invalido", "sem posição válida para as ativas (RF4)")
        pos = rng.randint(minimo, maximo)
        posicoes.append(pos)
        minimo = pos + 2

    acoes: list[dict[str, Any]] = []
    ativas_por_pos: dict[int, dict[str, Any]] = {}
    for pos, candidata in zip(posicoes, candidatas):
        lo, hi = faixa_dwell(candidata["tipo"])
        acao_ativa: dict[str, Any] = {
            "tipo": candidata["tipo"],
            "alvo": candidata["alvo"],
            "dwell_s": rng.randint(lo, hi),
            "gap_s": rng.randint(faixas.gap_entre_acoes_s[0], faixas.gap_entre_acoes_s[1]),
        }
        if candidata["tipo"] == "comment":
            acao_ativa["draft_id"] = candidata["draft_id"]
            acao_ativa["texto_sha1"] = candidata["texto_sha1"]
        ativas_por_pos[pos] = acao_ativa
    for pos in range(len(passivas) + 1):
        if pos in ativas_por_pos:
            acoes.append(ativas_por_pos[pos])
        if pos < len(passivas):
            acoes.append(passivas[pos])

    # --- validação interna RF3/RF4 (plano que viola não sai) ---
    plano = _plano_base(conta_id, conta.plataforma, data, seed_str, w.passivo_pct,
                        dia_de_descanso=False, acoes=acoes)
    cont = plano["contadores"]
    if cont["ativas"]:
        if w.passivo_pct >= 100:
            raise WarmupPlanError("plano_invalido", "passivo_pct=100 não admite ativas (RF3)")
        if w.passivo_pct > 0:
            preciso = math.ceil(cont["ativas"] * w.passivo_pct / (100 - w.passivo_pct))
            if cont["passivas"] < preciso:
                raise WarmupPlanError(
                    "plano_invalido",
                    f"passivas {cont['passivas']} < {preciso} exigidas (RF3)")
        idx_ativas = [j for j, a in enumerate(acoes) if a["tipo"] in ATIVAS]
        if idx_ativas[0] < 2:
            raise WarmupPlanError("plano_invalido", "ativa antes de 2 passivas (RF4)")
        for ant, prox in zip(idx_ativas, idx_ativas[1:]):
            if prox - ant < 3:
                raise WarmupPlanError("plano_invalido", "ativas coladas (RF4)")
        alvos_ativas = [acoes[j]["alvo"] for j in idx_ativas]
        if len(alvos_ativas) != len(set(alvos_ativas)):
            raise WarmupPlanError("plano_invalido", "alvo repetido na sessão (RF4)")
    return plano
