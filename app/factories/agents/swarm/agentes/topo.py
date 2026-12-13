"""Gate G11: sanidade dos 10 primeiros momentos do episódio. Código puro, 0 requisição.

O gate mede quatro checks determinísticos no top-10 da nota: gancho literal, fala
perdida <= 20 %, ausência de crédito/rodapé e duração tocada dentro da BANDA da
campanha (padrão 25–60 s; `campaign_cfg.banda_dur`).
O check de fala perdida tem **três estados** (F11.6 / A1): medido e ok, medido e ruim e
**não medido** (`n/a`, quando a saúde da transcrição está ausente ou sem lacunas
classificadas). "Não medido" nunca conta como aprovado nem como 0 %.
Ele só informa: nunca remove, reordena ou reprova o run (D3/D5/D17).
"""
from __future__ import annotations

from core.contracts import DUR_MAX, DUR_MIN, UnitIndex, parts_duration

from . import transcricao

TOP_N = 10
PASSARAM_MIN = 8
FALA_PERDIDA_MAX_PCT = 20.0
CHECKS = ("gancho_literal", "fala_perdida", "sem_credito", "duracao")


def banda_duracao(banda=None) -> tuple[float, float]:
    """(min, max) da banda do check (d). Sem banda = contrato global (25–60 s)."""
    if not banda:
        return (DUR_MIN, DUR_MAX)
    try:
        lo, hi = float(banda[0]), float(banda[1])
    except (TypeError, ValueError, IndexError):
        return (DUR_MIN, DUR_MAX)
    return (lo, hi)


def _s(value: float) -> str:
    """Segundos/percentual com uma casa decimal e vírgula decimal."""
    return f"{float(value):.1f}".replace(".", ",")


def _nota(m: dict) -> float | None:
    """Nota da IA em `flags.nota`; None quando não há nota."""
    v = (m.get("flags") or {}).get("nota")
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v)


def _ordem_nota(moments: list[dict]) -> list[dict]:
    """Mantém a ordem da nota: `rank` quando existe; senão nota, retenção e id."""
    ms = [m for m in (moments or []) if isinstance(m, dict)]
    if ms and all(isinstance(m.get("rank"), int) for m in ms):
        return sorted(ms, key=lambda m: (int(m["rank"]), str(m.get("id") or "")))
    return sorted(ms, key=lambda m: (_nota(m) is None, -(_nota(m) or 0.0),
                                     -float((m.get("flags") or {}).get("retencao") or 0.0),
                                     str(m.get("id") or "")))


def duracao_tocada(m: dict, idx: UnitIndex | None = None) -> float:
    """Duração realmente tocada: `parts` somadas; sem `parts`, `dur` ou `end - start`.

    Com o índice disponível, as partes são sempre somadas de novo; sem ele, o
    `dur` gravado é a reserva. Momentos antigos sem `dur` usam `end - start`.
    """
    parts = m.get("parts")
    if parts and idx is not None:
        try:
            return float(parts_duration(idx, parts))
        except (KeyError, ValueError, TypeError, IndexError):
            pass
    dur = m.get("dur")
    if dur is not None:
        try:
            return float(dur)
        except (TypeError, ValueError):
            pass
    try:
        return float(m["end"]) - float(m["start"])
    except (KeyError, TypeError, ValueError):
        return 0.0


def _check_gancho(m: dict, idx: UnitIndex) -> tuple[bool, str]:
    """Gancho literal nas unidades tocadas; reutiliza o risco determinístico da F11.1."""
    if not str(m.get("hook") or "").strip():
        return False, "gancho vazio"
    riscos = transcricao.riscos_gancho_fora_da_janela(m, idx)
    if riscos:
        return False, str(riscos[0].get("detail") or "gancho não é trecho literal das unidades tocadas")
    return True, ""


def _check_fala(m: dict, idx: UnitIndex, health: dict | None) -> tuple[bool | None, str, float | None]:
    """Fala perdida na janela tocada <= 20 %; o helper é a fonte única do cálculo.

    Três estados: True (medido e ok), False (medido e ruim) e None (**não medido**:
    saúde da transcrição ausente ou sem lacunas classificadas). None nunca conta como
    aprovado — nem como 0 % (F11.6 / A1).
    """
    if not transcricao.fala_perdida_medido(health):
        return None, transcricao.motivo_fala_perdida_nao_medida(health) or "fala perdida não medida", None
    medido = transcricao.fala_perdida_na_janela(m, idx, health)
    if medido is None:                                    # defensivo: helper e gate não divergem
        return None, "fala perdida não medida", None
    segundos, pct = medido
    if pct > FALA_PERDIDA_MAX_PCT + 1e-9:
        return False, f"fala perdida {_s(pct)}% ({_s(segundos)} s) > {_s(FALA_PERDIDA_MAX_PCT)}%", pct
    return True, "", pct


def _check_credito(m: dict, idx: UnitIndex) -> tuple[bool, str]:
    """Nenhum crédito/rodapé do programa na janela tocada; reutiliza o risco da F11.1."""
    riscos = transcricao.riscos_credito_bumper(m, idx)
    if riscos:
        return False, str(riscos[0].get("detail") or "crédito/rodapé do programa na janela tocada")
    return True, ""


def _check_duracao(m: dict, idx: UnitIndex | None, lo: float = DUR_MIN, hi: float = DUR_MAX) -> tuple[bool, str, float]:
    """Duração tocada dentro da banda `[lo, hi]` (a da campanha; sem banda = 25–60 s)."""
    dur = duracao_tocada(m, idx)
    if not (lo - 1e-9 <= dur <= hi + 1e-9):
        return False, f"duração tocada {_s(dur)} s fora de {_s(lo)}–{_s(hi)} s", dur
    return True, "", dur


def avaliar(moments: list[dict], idx: UnitIndex, health: dict | None = None, top_n: int = TOP_N,
            banda=None) -> dict:
    """Avalia o top-10 da nota e devolve o bloco G11 (informativo, nunca veto).
    `banda` = (min, max) da campanha; sem ela, o contrato global."""
    topo = _ordem_nota(moments)[:max(0, int(top_n))]
    lo, hi = banda_duracao(banda)
    por_check: dict[str, int | None] = {codigo: 0 for codigo in CHECKS}
    na_cont: dict[str, int] = {codigo: 0 for codigo in CHECKS}
    falhas: list[dict] = []
    na: list[dict] = []
    detalhes: list[dict] = []
    passaram = 0

    for m in topo:
        ok_hook, motivo_hook = _check_gancho(m, idx)
        ok_fala, motivo_fala, pct_fala = _check_fala(m, idx, health)
        ok_credito, motivo_credito = _check_credito(m, idx)
        ok_dur, motivo_dur, dur = _check_duracao(m, idx, lo, hi)
        checks = {"gancho_literal": ok_hook, "fala_perdida": ok_fala,
                  "sem_credito": ok_credito, "duracao": ok_dur}
        motivos = {}
        if not ok_hook:
            motivos["gancho_literal"] = motivo_hook
        if ok_fala is False:
            motivos["fala_perdida"] = motivo_fala
        if not ok_credito:
            motivos["sem_credito"] = motivo_credito
        if not ok_dur:
            motivos["duracao"] = motivo_dur
        na_checks = [codigo for codigo, ok in checks.items() if ok is None]
        for codigo, ok in checks.items():
            if ok is None:                       # n/a: não medido — não é aprovação nem reprovação
                na_cont[codigo] += 1
                continue
            por_check[codigo] += int(ok)
        passou = not motivos and not na_checks
        if passou:
            passaram += 1
        elif motivos:                              # n/a não é "falha": vai para a lista `na`
            falhas.append({"id": str(m.get("id") or ""), "checks": list(motivos), "motivos": motivos})
        if na_checks:
            na.append({"id": str(m.get("id") or ""), "checks": na_checks,
                       "motivos": {"fala_perdida": motivo_fala} if ok_fala is None else {}})
        detalhes.append({"id": str(m.get("id") or ""), "passa": passou, "checks": checks,
                         "motivos": motivos, "dur_tocada_s": round(dur, 3),
                         "fala_perdida_pct": round(pct_fala, 3) if pct_fala is not None else None})

    avaliados = len(topo)
    medido_fala = transcricao.fala_perdida_medido(health)
    for codigo, n_na in na_cont.items():
        if n_na and n_na == avaliados:            # check nunca medido: n/a (não é 0 aprovado)
            por_check[codigo] = None
    bloco = {
        "top_n": int(top_n),
        "avaliados": avaliados,
        "passaram": passaram,
        "passa": avaliados >= int(top_n) and passaram >= PASSARAM_MIN and medido_fala,
        "por_check": por_check,
        "fala_perdida_medido": medido_fala,
        "banda": [lo, hi],
        "falhas": falhas,
        "momentos": detalhes,
    }
    if na:
        bloco["na"] = na
    motivo_fala = transcricao.motivo_fala_perdida_nao_medida(health)
    if motivo_fala:
        bloco["fala_perdida_motivo"] = motivo_fala
    return bloco
