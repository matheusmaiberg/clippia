"""Medida `loop` (só código, 0 requisição): o clipe MONTADO abre uma tensão cedo e a fecha dentro dele?
Percorre as unidades na ORDEM DE REPRODUÇÃO (partes hook/setup/tension/payoff; contíguo = uma parte só) com o tempo acumulado do clipe e mede:
`abre_s` (1ª unidade com marcador de tensão: `?`, curiosity gap "you won't believe"/"the thing is"/"so what happened", mistério, número absurdo; sem nenhum desses, contraste "but/except"),
`fecha_s` (marcador de fecho "turns out"/"that's why"/risada, ou o início da parte payoff, o que vier primeiro depois da abertura), `vao_s = fecha_s - abre_s`,
`aninhado` (outra abertura forte dentro do vão), `spoiler` (gancho = 1ª unidade do payoff, a <= 3 unidades dela, ou dentro da parte payoff), `final_aberto` (informativo) e `tipo`.
Os limites (`loop_abre_max_s`, `loop_vao_min_s`, `loop_vao_max_s`) vêm de `dimensionamento` e são HIPÓTESES, não verdades medidas: calibrar com retenção real. Marcadores só em inglês.
Mede e anota; nunca filtra nem reordena (a nota continua só do modelo)."""
from __future__ import annotations

import re

LIMITES = {"loop_abre_max_s": 5.0, "loop_vao_min_s": 8.0, "loop_vao_max_s": 40.0}     # HIPÓTESES (defaults; a fonte efetiva é `dimensionamento`)
SPOILER_UNIDADES = 3                                                                    # gancho a <= 3 unidades do início do payoff = já entregou a resposta
FRASE_NOTA = (" Quando houver a medida `loop`: o gancho deve abrir uma pergunta/tensão que o payoff fecha dentro do clipe; "
              "gancho que já entrega a resposta (spoiler) = nota menor.")

_I = re.I
FORTES = (                                                                              # ordem = prioridade do `tipo` quando a mesma unidade tem mais de um
    ("pergunta", re.compile(r"\?")),
    ("promessa", re.compile(r"you won'?t believe|not (?:gonna|going to) believe|wait (?:until|till|for it)|guess what|so what happened|what happened (?:next|was)|"
                            r"here'?s the thing|the thing is|let me tell you|you know what|the (?:crazy|wild|funny) (?:thing|part)", _I)),
    ("misterio", re.compile(r"nobody knew|no ?one knew|nobody knows|the (?:real )?reason|secret|never told anyone|what nobody", _I)),
    ("numero", re.compile(r"\b\d{1,3}(?:,\d{3})+\b|\b\d{4,}\b|\b\d+(?:\.\d+)?\s*(?:thousand|million|billion|trillion)\b|\b(?:a|one)\s+(?:hundred|thousand|million|billion)\b", _I)),
)
CONFLITO = re.compile(r"\b(?:but|except|however|although|yet)\b|\bthe problem (?:is|was)\b", _I)
FECHO = re.compile(r"turns? out|turned out|the answer (?:is|was)|that'?s (?:why|how)\b|the reason (?:is|was)|\b(?:ha(?:ha)+|lol|lmao)\b|\[?(?:laughter|laughs|laughing)\]?|"
                   r"\b(?:he|she|they) (?:won|lost|quit|died|knocked)\b", _I)


def _tipo(texto: str) -> str | None:
    for nome, rx in FORTES:
        if rx.search(texto):
            return nome
    return None


def _linha_do_tempo(idx, m: dict) -> tuple[list[dict], set[int], set[int], list[int]]:
    """-> (unidades tocadas [{k, uid, role, t0, t1, texto}], tocadas do payoff, FAIXA do payoff (inclui o que `drop` tirou), índices do gancho).
    Sem partes: tudo é uma parte `clip` e o gancho é a 1ª unidade."""
    from core.contracts import part_indices
    partes = m.get("parts") or [{"role": "clip", "u_start": m["u_start"], "u_end": m["u_end"]}]
    out, t, pay, faixa, hook = [], 0.0, set(), set(), []
    for p in partes:
        if p.get("role") == "payoff":
            i, j = idx.span(p["u_start"], p["u_end"])
            faixa |= set(range(i, j + 1))
        for k in part_indices(idx, p):
            u = idx.units[k]
            out.append({"k": k, "uid": u.uid, "role": p.get("role"), "t0": t, "t1": t + u.dur, "texto": u.text})
            t += u.dur
            if p.get("role") == "payoff":
                pay.add(k)
            if p.get("role") == "hook":
                hook.append(k)
    if not m.get("parts") and out:
        hook = [out[0]["k"]]
    return out, pay, faixa, hook


def medir(idx, momento: dict, lim: dict | None = None) -> dict:
    """Medida do loop de UM momento. `lim`: dict com `loop_abre_max_s`, `loop_vao_min_s`, `loop_vao_max_s` (ex.: o `dimensionamento` resolvido); ausente = LIMITES."""
    lim = {**LIMITES, **{k: v for k, v in (lim or {}).items() if k in LIMITES}}
    seq, payoff, faixa, gancho = _linha_do_tempo(idx, momento)
    vazio = {"abre_s": None, "fecha_s": None, "vao_s": None, "fecha_dentro": False, "aninhado": False, "spoiler": False, "final_aberto": False,
             "tipo": "nenhum", "abre_ok": False, "vao_ok": False, "vao_lado": None}
    if not seq:
        return vazio
    p0 = min(faixa) if faixa else None                                          # 1ª unidade da parte payoff (= payoff_uid da ficha)
    spoiler = bool(p0 is not None and any(h in faixa or abs(h - p0) <= SPOILER_UNIDADES for h in gancho))
    tipos = [_tipo(x["texto"]) for x in seq]
    abre = next((i for i, tp in enumerate(tipos) if tp), None)                  # tensão forte mais cedo ...
    if abre is None:                                                            # ... senão o contraste (fraco: "but" é comum)
        abre = next((i for i, x in enumerate(seq) if CONFLITO.search(x["texto"])), None)
    d = dict(vazio, spoiler=spoiler, final_aberto=bool(tipos[-1] in ("pergunta", "promessa", "misterio")))
    if abre is None:
        return d
    tipo = tipos[abre] or "conflito"
    fecho = next((i for i in range(abre + 1, len(seq)) if FECHO.search(seq[i]["texto"])), None)
    pay_i = next((i for i in range(abre + 1, len(seq)) if seq[i]["k"] in payoff), None)
    cand = [i for i in (fecho, pay_i) if i is not None]
    fecha = min(cand) if cand else None
    abre_s = round(seq[abre]["t0"], 1)
    fecha_s = round(seq[fecha]["t0"], 1) if fecha is not None else None
    vao = round(fecha_s - abre_s, 1) if fecha_s is not None else None
    aninhado = bool(fecha is not None and any(tipos[i] in ("pergunta", "promessa", "misterio") for i in range(abre + 1, fecha)))
    lado = None if vao is None else "curto" if vao < lim["loop_vao_min_s"] else "longo" if vao > lim["loop_vao_max_s"] else "ok"
    d.update(abre_s=abre_s, fecha_s=fecha_s, vao_s=vao, fecha_dentro=fecha is not None, aninhado=aninhado, tipo=tipo, abre_ok=abre_s <= lim["loop_abre_max_s"],
             vao_ok=lado == "ok", vao_lado=lado,
             final_aberto=bool(tipos[-1] in ("pergunta", "promessa", "misterio") and (fecha is None or len(seq) - 1 > fecha)))
    return d


def resumo(d: dict) -> str:
    """`2s→31s pergunta` + marcas: SPOILER, abre tarde, vão curto/longo, sem fecho, aninhado, final aberto."""
    if d.get("tipo") == "nenhum":
        base = "sem abertura"
    else:
        fim = f"{d['fecha_s']:.0f}s" if d.get("fecha_s") is not None else "?"
        base = f"{d['abre_s']:.0f}s→{fim} {d['tipo']}"
    marcas = []
    if d.get("spoiler"):
        marcas.append("SPOILER")
    if d.get("tipo") != "nenhum":
        if not d.get("abre_ok"):
            marcas.append("abre tarde")
        if not d.get("fecha_dentro"):
            marcas.append("sem fecho")
        elif not d.get("vao_ok"):
            marcas.append(f"vão {d['vao_lado']}")
        if d.get("aninhado"):
            marcas.append("aninhado")
    if d.get("final_aberto"):
        marcas.append("final aberto")
    return " · ".join([base] + marcas)
