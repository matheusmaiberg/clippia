"""Validação de conflitos de composição (etapa 6 de effects.core.validate, PRD §8.5).

Códigos:
  fx_overlay_duplo   receita/clip tem overlay.engine e interludes juntos (D14) -> ERRO
  fx_som_desconhecido som não encontrado (nível = ERRO se varredura G4.4 = 0, D13)
  fx_punch_sob_broll  punch-in sob B-roll (conflito filho vs macro, mais severo vence)
  fx_macro_ciclo     ciclo de macro (de compose.expand)
  fx_macro_profundidade profundidade > 2 (de compose.expand)
  fx_when_invalido   when invalido (de compose.expand)

Regra de severidade: o mais severo vence (ERRO > AVISO > INFO).
"""
from __future__ import annotations

from typing import Any

COD_OVERLAY_DUPLO = "fx_overlay_duplo"
COD_SOM_DESCONHECIDO = "fx_som_desconhecido"
COD_PUNCH_SOB_BROLL = "fx_punch_sob_broll"

SEVERIDADE = {"ERRO": 3, "AVISO": 2, "INFO": 1}


def _mais_severo(a: dict, b: dict) -> dict:
    """Devolve o achado mais severo (mesmo codigo) entre a e b."""
    if SEVERIDADE.get(a.get("nivel", "AVISO"), 0) >= SEVERIDADE.get(b.get("nivel", "AVISO"), 0):
        return a
    return b


def _overlay_duplo(receita: dict, clip: dict | None) -> list[dict]:
    """D14: overlay.engine + interludes juntos = ERRO, sem junção."""
    achados: list[dict] = []
    overlay = receita.get("overlay") or {}
    engine = overlay.get("engine") if isinstance(overlay, dict) else None
    interludes_receita = receita.get("interludes")
    interludes_clip = (clip or {}).get("interludes")
    tem_interludes = bool(interludes_receita) or bool(interludes_clip)
    if engine and tem_interludes:
        achados.append({
            "nivel": "ERRO", "codigo": COD_OVERLAY_DUPLO, "campo": "overlay.engine",
            "msg": "receita tem overlay.engine e interludes juntos: sobreposicao de fontes de overlay (D14). "
                   "Escolha so uma fonte de overlay por clipe.",
        })
    return achados


def _conflitos_filho_macro(ativos: list[dict]) -> list[dict]:
    """Conflitos declarados nos efeitos atômicos (filho vs macro e entre efeitos).

    `ativos`: lista de {"id", "slot", "conflicts": [...], "origin": {...} | None}.
    Cada entry de conflicts tem {id, regra, nivel, codigo?, msg?}.
    O mais severo vence para o mesmo par de efeitos.
    """
    achados: list[dict] = []
    ids = [a["id"] for a in ativos]
    for a in ativos:
        for c in (a.get("conflicts") or []):
            alvo = c.get("id") or c.get("slot")
            nivel = c.get("nivel", "AVISO")
            codigo = c.get("codigo") or f"fx_conflito_{c.get('regra', 'desconhecida')}"
            msg = c.get("msg") or f"{a['id']} conflita com {alvo} ({c.get('regra', 'desconhecida')})"
            # Conflito filho vs macro: reporta com origin do filho se houver
            entry = {
                "nivel": nivel, "codigo": codigo, "campo": "conflicts",
                "msg": msg,
            }
            if a.get("origin"):
                entry["origin"] = a["origin"]
            # só reporta se o alvo estiver presente (conflito real entre efeitos ativos)
            if alvo in ids or (alvo and alvo.startswith("macro.")):
                achados.append(entry)
    return achados


def validar_conflitos(
    ativos: list[dict],
    receita: dict,
    clip: dict | None = None,
    *,
    som_desconhecido_nivel: str = "ERRO",
    som_desconhecidos: list[dict] | None = None,
) -> list[dict]:
    """Valida conflitos (etapa 6). Devolve lista de achados {nivel, codigo, campo, msg, origin?}.

    Parâmetros:
      ativos          efeitos atômicos já expandidos (com conflicts resolvidos do registry)
      receita         receita/1 mesclada (para checar overlay.engine)
      clip            clip/1 (para checar interludes do clipe)
      som_desconhecido_nivel "ERRO" (D13 ativa) ou "AVISO" (antes da F7)
      som_desconhecidos findings de fx_som_desconhecido vindos do build (opcional)
    """
    achados: list[dict] = []

    # --- D14: overlay duplo (ERRO imediato) ---
    achados.extend(_overlay_duplo(receita, clip))

    # --- D13: som desconhecido (nível definido pelo gate desta fase) ---
    sons = som_desconhecidos or []
    for s in sons:
        achados.append({
            "nivel": som_desconhecido_nivel,
            "codigo": COD_SOM_DESCONHECIDO,
            "campo": s.get("campo", "sound"),
            "msg": s.get("msg", "som desconhecido"),
            "origin": s.get("origin"),
        })

    # --- Conflitos filho vs macro / entre efeitos (mais severo vence) ---
    achados.extend(_conflitos_filho_macro(ativos))

    return achados


def mesclar_achados(existentes: list[dict], novos: list[dict]) -> list[dict]:
    """Mescla dois conjuntos de achados; para mesmo código, mantém o mais severo."""
    por_codigo: dict[str, dict] = {}
    for a in list(existentes) + list(novos):
        cod = a.get("codigo", "?")
        if cod in por_codigo:
            por_codigo[cod] = _mais_severo(por_codigo[cod], a)
        else:
            por_codigo[cod] = a
    return list(por_codigo.values())
