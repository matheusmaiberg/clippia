"""Método C: LLM sobre as unidades. O LLM devolve IDs; este módulo monta a entrada e valida a saída.

Quem executa o LLM é externo a este módulo (subagente, API...). O contrato é: entrada = llm_input.md + prompt,
saída = JSON bruto. `ingest` descarta o que viola o contrato e conta os descartes.
Momento MONTADO (clipper): o LLM devolve `parts` (hook, setup, tension, payoff, na ordem de reprodução) com IDs de unidade;
o código valida (nenhuma unidade repetida, gancho <= 3,5 s e literal, mesma história, duração) e calcula os segundos.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from core.contracts import DUR_MAX, DUR_MIN, HOOK_MAX_S, UnitIndex, make_moment, part_indices, validate_moment
from core.viewer_promise import extract_contract_fields
from . import features

VERSION = "2"
PROMPT = Path(__file__).resolve().parents[2] / "prompts" / "moments_v3.md"      # app/prompts/ (centralizado; v1/v2 congelados por sha1)
CJK = re.compile("[" + chr(0x3000) + "-" + chr(0x30ff) + chr(0x3400) + "-" + chr(0x9fff) + chr(0xac00) + "-" + chr(0xd7af) + chr(0xff00) + "-" + chr(0xffef) + "]")      # CJK, pontuação CJK e formas full/halfwidth
OVERLAY_OK = re.compile(r"[A-Z0-9 .,'!?&:$%-]+")      # inglês simples; sem chaves nem barra invertida (tags de override do ASS)


def render_prompt(t_min: float, c=None) -> str:
    """Prompt do método LLM manual. `c` = campanha: a banda de duração dela entra em DUR_MIN/DUR_MAX/DUR_RULE
    (sem campanha, vale o contrato global 25-60 s)."""
    from core import prompt_store                       # carregador único de app/prompts/ (moments_v3.md; v1/v2 congelados por sha1)
    return prompt_store.load("moments", 3).render(c=c, T_MIN=f"{t_min:g}")


def build_input(idx: UnitIndex, cuts: list[tuple[float, float]], t_min: float, duration: float | None,
                examples: list[str] | None = None) -> str:
    mk = features.marks(idx, t_min)
    lines = [f"# Entrada: {len(idx)} unidades, episódio de {duration or 0:.0f} s", "",
             "Marcas nas linhas: `Q` = início provável de história (pergunta do apresentador), `H` = bom candidato a GANCHO (frase curta e forte), "
             "`P` = bom candidato a PAYOFF (frase que fecha). Marcas são sugestões do código, não obrigação.", "",
             f"## Cortes do usuário no início (exemplos de gosto; não escolha nada abaixo de {t_min:g} s)"]
    for a, b in cuts:
        i, j = idx.first_starting_at_or_after(a), idx.last_ending_at_or_before(b)
        first = idx.units[i].text[:110] if j >= i else ""
        lines.append(f"- {a:.0f}–{b:.0f} s ({b - a:.0f} s): «{first}»")
    if examples:
        lines += ["", "## Clipes MONTADOS aprovados pelo usuário (estrutura a imitar)"] + examples
    lines += ["", "## Unidades"]
    lines += [f"[{u.uid} | {u.start:.0f}]{(' ' + mk[u.uid]) if u.uid in mk else ''} {u.text}" for u in idx.units]
    return "\n".join(lines) + "\n"


def parse_raw(raw: str) -> list[dict]:
    """Aceita JSON puro ou dentro de cerca ```json."""
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", raw, re.S)
    data = json.loads(m.group(1) if m else raw)
    if not isinstance(data, dict) or not isinstance(data.get("moments"), list):
        raise ValueError("JSON do LLM sem a lista 'moments'")
    return data["moments"]


def _clean_overlay(ov, stats: dict) -> list[str] | None:
    if not ov:
        return None
    if not isinstance(ov, list) or not all(isinstance(x, str) for x in ov):    # string solta viraria letras
        stats["overlay_invalido"] += 1
        return None
    lines = [x.strip().upper() for x in ov if x.strip()][:2]
    if not lines or any(len(x) > 24 or not OVERLAY_OK.fullmatch(x) for x in lines):
        stats["overlay_invalido"] += 1
        return None
    return lines


def ingest(idx: UnitIndex, raw_moments: list[dict], *, t_min: float, min_dur: float = DUR_MIN,
           max_dur: float = DUR_MAX, top: int = 10, hook_max: float = HOOK_MAX_S) -> tuple[list[dict], dict]:
    """Valida cada momento (contíguo ou montado); devolve (válidos com rank 1..n, estatísticas de descarte)."""
    stats = {"recebidos": len(raw_moments), "invalidos": 0, "hook_nao_literal": 0, "antes_de_t_min": 0,
             "sobrepostos": 0, "overlay_invalido": 0, "montados": 0, "erros": []}
    taken: list[tuple[int, int]] = []
    kept: list[tuple[dict, int, int]] = []
    for r in raw_moments:
        if not isinstance(r, dict) or not isinstance(r.get("hook", ""), str) or not isinstance(r.get("title", ""), str):
            stats["invalidos"] += 1
            stats["erros"].append("momento malformado (não é objeto, ou hook/title não são texto)")
            continue
        cand = {"id": "?", **r}
        try:
            if r.get("parts"):
                ks = [k for p in r["parts"] for k in part_indices(idx, p)]
                cand["u_start"], cand["u_end"] = idx.units[min(ks)].uid, idx.units[max(ks)].uid
        except (KeyError, ValueError, TypeError, AttributeError) as e:
            stats["invalidos"] += 1
            stats["erros"].append(f"parts inválidas: {e}")
            continue
        errs = validate_moment(cand, idx, min_dur, max_dur, hook_max)
        if errs:
            stats["invalidos"] += 1
            stats["hook_nao_literal"] += any("literal" in e for e in errs)
            stats["hook_longo"] = stats.get("hook_longo", 0) + any("hook falado" in e for e in errs)
            stats["duracao"] = stats.get("duracao", 0) + any("duração" in e for e in errs)
            stats["erros"].append(f"{cand.get('u_start')}-{cand.get('u_end')}: {'; '.join(errs)}")
            continue
        i, j = idx.span(cand["u_start"], cand["u_end"])
        played = [k for p in r["parts"] for k in part_indices(idx, p)] if r.get("parts") else list(range(i, j + 1))
        if any(features.RE_SPONSOR.search(idx.units[k].text) for k in played):
            stats["patrocinio"] = stats.get("patrocinio", 0) + 1
            continue
        if idx.units[i].start < t_min:
            stats["antes_de_t_min"] += 1
            continue
        if any(not (j < a or i > b) for a, b in taken):
            stats["sobrepostos"] += 1
            continue
        taken.append((i, j))
        kept.append((cand, i, j))
    out = []
    for rank, (r, _, _) in enumerate(kept[:top], start=1):
        stats["montados"] += bool(r.get("parts"))
        m = make_moment(idx, f"m{rank:03d}", rank, r["u_start"], r["u_end"], 1 - (rank - 1) / max(len(kept), 1),
                        r["hook"], r.get("reason", ""), r.get("category", "outro"), flags=r.get("_flags") or None, parts=r.get("parts"),
                        overlay=_clean_overlay(r.get("overlay"), stats),
                        title="" if CJK.search(r.get("title", "")) else str(r.get("title", ""))[:90],
                        sense_check=r.get("sense_check", ""))
        contract = extract_contract_fields(r)
        if contract:
            m.update(contract)
        out.append(m)
    return out, stats
