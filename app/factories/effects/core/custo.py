"""Custo de uma pilha de efeitos (PRD G7.7): soma de `cost.extra_overlays` e pico de overlays SIMULTÂNEOS.

`pilha(efeitos, registry)` recebe a lista `effects` de uma receita/clip (`{use, params?, t0?, t1?}`):
- macros entram pelos atômicos expandidos (`compose.expand_effect`): o custo vem dos filhos, sem somar de novo o que o macro
  declara (o macro `broll.smooth` declara 1 overlay e o filho `video.broll.fullscreen` também é o MESMO overlay);
- sem `t0`/`t1` (estilo fixo da receita) o efeito vale o clipe inteiro, então conta como simultâneo com todos os outros;
- com janela, o pico é a maior sobreposição (varredura de eventos).
AVISO quando o pico passa de `LIMITE_OVERLAYS` (3).
"""
from __future__ import annotations

from typing import Any

LIMITE_OVERLAYS = 3
_INF = float("inf")


def _overlays(eff: Any) -> int:
    return int((getattr(eff, "cost", None) or {}).get("extra_overlays") or 0)


def _janela(fx: dict, eff: Any = None) -> tuple[float, float]:
    t0, t1 = fx.get("t0"), fx.get("t1")
    if not isinstance(t0, (int, float)):
        return -_INF, _INF                                  # estilo fixo: vale o clipe todo
    if isinstance(t1, (int, float)):
        return float(t0), float(t1)
    # Efeito pontual (só t0): inferir duração de typical_dur_s[0] ou 0.5s
    if eff is not None:
        typ = (getattr(eff, "semantics", None) or {}).get("typical_dur_s")
        dur = typ[0] if isinstance(typ, list) and typ and isinstance(typ[0], (int, float)) else 0.5
        return float(t0), float(t0 + dur)
    return float(t0), float(t0)


def pilha(efeitos: list[dict], registry: Any) -> dict:
    from .compose import expand_effect

    linhas: list[dict] = []
    for fx in efeitos or []:
        use = fx.get("use") if isinstance(fx, dict) else None
        if not use:
            continue
        eff = registry.get(use)
        if eff is None:
            linhas.append({"use": use, "ausente": True, "overlays": 0, "janela": _janela(fx)})
            continue
        janela = _janela(fx, eff)
        if eff.kind != "macro":
            linhas.append({"use": eff.id, "slot": eff.slot, "domain": eff.domain, "kind": eff.kind,
                           "overlays": _overlays(eff), "janela": janela})
            continue
        atomicos, achados = expand_effect(eff, fx.get("params") or {}, registry=registry)
        filhos = []
        for at in atomicos:
            sub = registry.get(at.use)
            # Para atômicos expandidos, a janela vem do anchor (offset_s, dur)
            # Usar a janela base do macro + offset/dur do atômico
            at_t0 = fx.get("t0")
            at_t1 = fx.get("t1")
            if isinstance(at_t0, (int, float)) and at.anchor:
                off = float(at.anchor.get("offset_s") or 0.0)
                d = at.anchor.get("dur")
                if isinstance(d, (int, float)):
                    at_janela = (float(at_t0) + off, float(at_t0) + off + d)
                else:
                    at_janela = janela
            else:
                at_janela = janela
            filhos.append({"use": at.use, "slot": getattr(sub, "slot", None), "domain": getattr(sub, "domain", None),
                           "kind": getattr(sub, "kind", None), "overlays": _overlays(sub) if sub else 0,
                           "janela": at_janela, "macro": eff.id})
        # sem filhos resolvidos (erro de expansão) cai no custo declarado do macro; com filhos o custo é o deles
        linhas.append({"use": eff.id, "slot": None, "domain": None, "kind": "macro",
                       "overlays": 0 if filhos else _overlays(eff), "janela": janela, "filhos": len(filhos),
                       "achados": achados})
        linhas.extend(filhos)

    total = sum(l["overlays"] for l in linhas)
    eventos: list[tuple[float, int]] = []
    for l in linhas:
        if l["overlays"] > 0:
            a, b = l["janela"]
            eventos += [(a, l["overlays"]), (b, -l["overlays"])]
    pico = atual = 0
    # em empate de instante, a saída (-) vem antes da entrada (+): janelas que só se tocam não são simultâneas
    for _, d in sorted(eventos, key=lambda e: (e[0], e[1])):
        atual += d
        pico = max(pico, atual)
    return {"linhas": linhas, "total_overlays": total, "pico_overlays": pico, "aviso": pico > LIMITE_OVERLAYS}
