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

import re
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


def _overlay_duplo(receita: dict, clip: dict | None, ativos: list[dict] | None = None) -> list[dict]:
    """D14: overlay.engine + interludes juntos = ERRO, sem junção.

    Interlúdio = bloco `interludes` (receita/clipe) ou macro `macro.interlude.ducked` em effects[].
    Dois interlúdios entre si, ou interlúdio + `motion.*` avulso, NÃO são overlay duplo: todos caem no
    mesmo slot V30 (agregador `hyperframes_page`, um único webm; PRD §7.2). D14 trata só de OUTRA fonte de
    overlay (`overlay.engine`: advanced/título) competindo com os interlúdios."""
    achados: list[dict] = []
    overlay = receita.get("overlay") or {}
    engine = overlay.get("engine") if isinstance(overlay, dict) else None
    interludes_receita = receita.get("interludes")
    interludes_clip = (clip or {}).get("interludes")
    tem_macro = any(_norm(a.get("id")) == "macro.interlude.ducked" and a.get("origin") for a in (ativos or []))
    tem_interludes = bool(interludes_receita) or bool(interludes_clip) or tem_macro
    if engine and tem_interludes:
        achados.append({
            "nivel": "ERRO", "codigo": COD_OVERLAY_DUPLO, "campo": "overlay.engine",
            "msg": "receita tem overlay.engine e interludes juntos: sobreposicao de fontes de overlay (D14). "
                   "Escolha so uma fonte de overlay por clipe.",
        })
    return achados


def _norm(i: Any) -> str:
    """Id sem a versão (`video.broll.fullscreen@1` -> `video.broll.fullscreen`): conflitos declaram o id base."""
    return re.sub(r"@\d+$", "", i) if isinstance(i, str) else ""


def _instancia(a: dict, i: int) -> str:
    """Identidade da instância: macro e seus atômicos expandidos compartilham `origin.instance`."""
    return str(a.get("instance") or (a.get("origin") or {}).get("instance") or f"{a.get('id', '?')}#{i}")


def _casa(b: dict, c: dict) -> bool:
    """O ativo `b` é o alvo da regra de conflito `c` (por id sem versão ou por slot)?
    
    Slot casa EXATO (ex.: V30 == V30). Prefixos como V30.overlay NÃO casam com V30.
    """
    if c.get("id"):
        return _norm(b.get("id")) == _norm(c["id"])
    slot, bs = c.get("slot"), b.get("slot")
    if slot and bs:
        return slot == bs
    return False


def _intervalo(a: dict) -> tuple[float, float] | None:
    t0, t1 = a.get("t0"), a.get("t1")
    if not isinstance(t0, (int, float)):
        return None
    return float(t0), float(t1 if isinstance(t1, (int, float)) else t0)


def _viola(regra: str, c: dict, a: dict, b: dict) -> tuple[bool, float | None]:
    """Decide se o par (a, b) viola a regra. Devolve (viola, instante t do achado)."""
    ia, ib = _intervalo(a), _intervalo(b)
    if regra == "sobreposicao_temporal":
        if ia is None or ib is None:
            return True, (ia or ib or (None, None))[0]        # sem tempos: coexistência já é o risco
        ini, fim = max(ia[0], ib[0]), min(ia[1], ib[1])
        return fim > ini, ini
    if regra == "min_gap_s":
        if ia is None or ib is None:
            return False, None                                 # sem tempos não há distância a medir
        (p, q) = (ia, ib) if ia[0] <= ib[0] else (ib, ia)
        gap = q[0] - p[1]
        return gap < float(c.get("valor", 0.0)), q[0]
    return True, (ia or ib or (None, None))[0]                 # fonte_unica e demais: presença do alvo


def _conflitos_filho_macro(ativos: list[dict]) -> list[dict]:
    """Conflitos declarados nos efeitos ativos (filho vs macro e entre efeitos).

    `ativos`: lista de {"id", "slot"?, "conflicts"?: [...], "origin"?, "instance"?, "t0"?, "t1"?}.
    Cada entrada de conflicts: {id | slot, regra, nivel, codigo?, msg?, valor?}.
    Só dispara quando o ALVO está ativo (outra instância) e a regra é violada pelo par:
    `sobreposicao_temporal` exige sobreposição de [t0, t1]; `min_gap_s` mede a distância entre o fim
    de uma e o início da outra e só compara pares de instâncias distintas. Ids casam sem a versão (@N).
    O mais severo vence por par de instâncias e regra (macro e atômicos da mesma instância colapsam).
    """
    por_par: dict[tuple, dict] = {}
    for i, a in enumerate(ativos):
        inst_a = _instancia(a, i)
        for c in (a.get("conflicts") or []):
            regra = c.get("regra", "desconhecida")
            for j, b in enumerate(ativos):
                inst_b = _instancia(b, j)
                if i == j or inst_a == inst_b or not _casa(b, c):
                    continue
                viola, t = _viola(regra, c, a, b)
                if not viola:
                    continue
                alvo = c.get("id") or c.get("slot")
                msg = c.get("msg") or f"{a['id']} conflita com {b.get('id')} ({regra})"
                if t is not None:
                    msg += f" em t={t:.1f}s"
                entry = {
                    "nivel": c.get("nivel", "AVISO"),
                    "codigo": c.get("codigo") or f"fx_conflito_{regra}",
                    "campo": "conflicts",
                    "msg": msg,
                    "valor": f"{inst_a}|{inst_b}" if inst_a <= inst_b else f"{inst_b}|{inst_a}",
                }
                if t is not None:
                    entry["t"] = round(t, 2)
                origem = a.get("origin")
                if origem:
                    entry["origin"] = origem
                chave = (frozenset((inst_a, inst_b)), regra)   # ida e volta do par = um achado
                por_par[chave] = _mais_severo(por_par[chave], entry) if chave in por_par else entry
    return list(por_par.values())


def ativos_do_clip(spec: dict, registry: Any = None, recipe: dict | None = None) -> list[dict]:
    """Efeitos ATIVOS de um clip para `validar_conflitos`.

    Fontes: `spec["broll"]` (B-rolls do clip, tempos finais `start`/`end`) e `spec["effects"]`
    (clip/1: `{id, use, t0, t1?, params}`; `t0`/`t1` no domínio final, quando resolvidos).
    Macros viram um registro da instância (com os `conflicts` do macro) mais os atômicos expandidos
    (`origin.macro`/`origin.instance`, tempos = t0 + offset). Sem registry, só os B-rolls.
    
    Se `recipe.broll.enabled == false` (ou `spec.broll.enabled == false`), ignora B-rolls do clip.
    """
    from .compose import expand_effect

    # Verificar se B-roll está desabilitado na receita (spec.broll é lista, não tem 'enabled')
    broll_enabled = True
    if recipe is not None:
        broll_enabled = bool((recipe.get("broll") or {}).get("enabled", True))
    # clip (spec) não tem broll.enabled; a config vem da receita
    
    ativos: list[dict] = []
    reg_broll = registry.get("video.broll.fullscreen@1") if registry is not None else None
    if broll_enabled:
        for k, b in enumerate(spec.get("broll") or []):
            if not isinstance(b, dict):
                continue
            ativos.append({
                "id": "video.broll.fullscreen@1", "slot": getattr(reg_broll, "slot", None) or "V20",
                "conflicts": list(getattr(reg_broll, "conflicts", []) or []),
                "instance": f"broll#{k}", "t0": b.get("start"), "t1": b.get("end"),
            })
    if registry is None:
        return ativos
    for n, fx in enumerate(spec.get("effects") or []):
        if not isinstance(fx, dict) or not fx.get("use"):
            continue
        eff = registry.get(fx["use"])
        if eff is None:
            continue
        fid = str(fx.get("id") or f"fx{n:02d}")
        t0 = fx.get("t0") if isinstance(fx.get("t0"), (int, float)) else None
        params = fx.get("params") or {}
        if eff.kind != "macro":
            # Inferir duração para efeitos pontuais (só t0): typical_dur_s[0] ou 0.5s
            t1_raw = fx.get("t1")
            if isinstance(t1_raw, (int, float)):
                t1 = float(t1_raw)
            elif t0 is not None:
                typ = (eff.semantics or {}).get("typical_dur_s")
                dur = typ[0] if isinstance(typ, list) and typ and isinstance(typ[0], (int, float)) else 0.5
                t1 = t0 + dur
            else:
                t1 = t0
            ativos.append({"id": eff.id, "slot": eff.slot, "conflicts": list(eff.conflicts), "instance": fid,
                           "t0": t0, "t1": t1})
            continue
        typ = (eff.semantics or {}).get("typical_dur_s")
        dur = params.get("dur_s")
        if not isinstance(dur, (int, float)):
            dur = typ[0] if isinstance(typ, list) and typ and isinstance(typ[0], (int, float)) else 0.0
        t1 = fx.get("t1") if isinstance(fx.get("t1"), (int, float)) else (None if t0 is None else t0 + dur)
        ativos.append({"id": eff.id, "slot": eff.slot, "conflicts": list(eff.conflicts), "instance": fid,
                       "origin": {"macro": eff.id, "instance": fid}, "t0": t0, "t1": t1})
        atomicos, findings = expand_effect(eff, params, registry=registry)
        # Propagar findings da expansão (ex.: param obrigatório ausente) com origin.macro
        for f in findings:
            f = dict(f)
            f["origin"] = {"macro": eff.id, "instance": fid}
            ativos.append({"id": "fx_param", "slot": None, "conflicts": [], "instance": fid,
                           "origin": {"macro": eff.id, "instance": fid}, "finding": f, "t0": t0, "t1": t1})
        for at in atomicos:
            sub = registry.get(at.use)
            off = ((at.anchor or {}).get("offset_s") or 0.0)
            d = (at.anchor or {}).get("dur")
            ini = None if t0 is None or not isinstance(off, (int, float)) else t0 + off
            ativos.append({"id": at.use, "slot": getattr(sub, "slot", None), "conflicts": list(getattr(sub, "conflicts", []) or []),
                           "origin": at.origin, "instance": fid, "t0": ini,
                           "t1": None if ini is None else ini + (d if isinstance(d, (int, float)) else 0.0)})
    return ativos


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
    achados.extend(_overlay_duplo(receita, clip, ativos))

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

    # --- Findings de expansão de macro (params obrigatórios ausentes, etc.) ---
    for a in ativos:
        finding = a.get("finding")
        if finding:
            achados.append(finding)

    # --- Conflitos filho vs macro / entre efeitos (mais severo vence) ---
    achados.extend(_conflitos_filho_macro(ativos))

    return achados


def _chave(a: dict) -> tuple:
    """Identidade de um achado: (codigo, campo, origem, assunto). `assunto` = `valor` (par de instâncias, som...) ou,
    para fx_som_desconhecido, a mensagem (cada som desconhecido é um achado). Sem assunto, mesmo código+campo+origem = o mesmo achado."""
    o = a.get("origin")
    origem = (o.get("macro"), o.get("instance")) if isinstance(o, dict) else o
    assunto = a.get("valor")
    if assunto is None and a.get("codigo") == COD_SOM_DESCONHECIDO:
        assunto = a.get("msg")
    return (a.get("codigo", "?"), a.get("campo"), origem, assunto)


def mesclar_achados(existentes: list[dict], novos: list[dict]) -> list[dict]:
    """Mescla dois conjuntos de achados; para o mesmo achado (ver `_chave`), mantém o mais severo.
    Achados distintos do mesmo código (dois sons desconhecidos, origens diferentes) coexistem."""
    por_chave: dict[tuple, dict] = {}
    for a in list(existentes) + list(novos):
        k = _chave(a)
        por_chave[k] = _mais_severo(por_chave[k], a) if k in por_chave else a
    return list(por_chave.values())
