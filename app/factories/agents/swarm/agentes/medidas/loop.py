"""Medida `loop` (só código, 0 requisição): o clipe MONTADO abre uma tensão cedo e a fecha dentro dele?
Percorre as unidades na ORDEM DE REPRODUÇÃO (partes hook/setup/tension/payoff; contíguo = uma parte só) com o tempo acumulado do clipe e mede:
`abre_s` (1ª unidade com marcador de tensão: `?`, curiosity gap "you won't believe"/"the thing is"/"so what happened", mistério, número absurdo; sem nenhum desses, contraste "but/except"),
`fecha_s`: com parte payoff, só marcador de fecho DENTRO dela conta como fecho semântico (`fecha_tipo="marcador"`); sem marcador, o início do payoff fecha estruturalmente (`fecha_tipo="payoff"`, rotulado no resumo — não é verificado semanticamente). Sem payoff, o 1º fecho após a abertura. `vao_s = fecha_s - abre_s`,
`aninhado` (outra abertura forte dentro do vão), `spoiler` (gancho dentro da faixa do payoff ou com texto contido no payoff; sem payoff = None/não medido), `final_aberto` (informativo) e `tipo`.
Os limites (`loop_abre_max_s`, `loop_vao_min_s`, `loop_vao_max_s`) vêm de `dimensionamento` e são HIPÓTESES, não verdades medidas: calibrar com retenção real. Marcadores só em inglês.
Mede e anota; nunca filtra nem reordena (a nota continua só do modelo)."""
from __future__ import annotations

import re
from collections import Counter

LIMITES = {"loop_abre_max_s": 5.0, "loop_vao_min_s": 8.0, "loop_vao_max_s": 40.0}     # HIPÓTESES (defaults; a fonte efetiva é `dimensionamento`)
FRASE_NOTA = (" Quando houver a medida `loop`: ela é um proxy estrutural por regex (tensão/marcador abre × fecho/payoff fecha), "
              "não mede fechamento semântico — confira no roteiro se a tensão aberta é realmente respondida dentro do clipe; "
              "ausência de marcador não prova clipe aberto.")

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


def _tokens(texto: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", texto.lower())


def _lcs(a: list[str], b: list[str]) -> int:
    if len(a) < len(b):
        a, b = b, a
    linha = [0] * (len(b) + 1)
    for ta in a:
        diag = 0
        for j, tb in enumerate(b, 1):
            anterior = linha[j]
            if ta == tb:
                linha[j] = diag + 1
            elif linha[j - 1] > linha[j]:
                linha[j] = linha[j - 1]
            diag = anterior
    return linha[-1]


def _contido(a: str, b: str) -> bool:
    """Texto `a` contido em `b` (mesma regra do `_gancho_contido` do pool, sem importar o pool): tokens do menor
    como subsequência ordenada cobrindo >= 80%; menos de 4 tokens só vale substring normalizada."""
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return False
    menor, maior = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    if len(menor) < 4:
        return " ".join(menor) in " ".join(maior)
    comuns = sum((Counter(menor) & Counter(maior)).values())
    if comuns / len(menor) < 0.8:
        return False
    return _lcs(menor, maior) / len(menor) >= 0.8


def _spoiler(seq, payoff: set[int], faixa: set[int], gancho: list[int]) -> bool | None:
    """True/False com payoff; None (não medido) sem faixa de payoff. Não é mais distância em unidades."""
    if not faixa:
        return None
    if any(h in faixa for h in gancho):
        return True
    textos_payoff = [x["texto"] for x in seq if x["k"] in payoff]
    textos_gancho = [x["texto"] for x in seq if x["k"] in gancho]
    return any(_contido(g, p) for g in textos_gancho for p in textos_payoff)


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
    vazio = {"abre_s": None, "fecha_s": None, "vao_s": None, "fecha_dentro": False, "fecha_tipo": None, "aninhado": False, "spoiler": None, "final_aberto": False,
             "tipo": "nenhum", "abre_ok": False, "vao_ok": False, "vao_lado": None}
    if not seq:
        return vazio
    spoiler = _spoiler(seq, payoff, faixa, gancho)
    tipos = [_tipo(x["texto"]) for x in seq]
    abre = next((i for i, tp in enumerate(tipos) if tp), None)                  # tensão forte mais cedo ...
    if abre is None:                                                            # ... senão o contraste (fraco: "but" é comum)
        abre = next((i for i, x in enumerate(seq) if CONFLITO.search(x["texto"])), None)
    d = dict(vazio, spoiler=spoiler, final_aberto=bool(tipos[-1] in ("pergunta", "promessa", "misterio")))
    if abre is None:
        return d
    tipo = tipos[abre] or "conflito"
    pay_positions = [i for i, x in enumerate(seq) if x["k"] in payoff]
    fecha, fecha_tipo = None, None
    if pay_positions:
        p0i = pay_positions[0]
        fecho_i = next((i for i in range(max(p0i, abre + 1), len(seq)) if FECHO.search(seq[i]["texto"])), None)
        if fecho_i is not None:
            fecha, fecha_tipo = fecho_i, "marcador"
        elif p0i > abre:
            fecha, fecha_tipo = p0i, "payoff"
    else:
        fecho_i = next((i for i in range(abre + 1, len(seq)) if FECHO.search(seq[i]["texto"])), None)
        if fecho_i is not None:
            fecha, fecha_tipo = fecho_i, "marcador"
    abre_s = round(seq[abre]["t0"], 1)
    fecha_s = round(seq[fecha]["t0"], 1) if fecha is not None else None
    vao = round(fecha_s - abre_s, 1) if fecha_s is not None else None
    aninhado = bool(fecha is not None and any(tipos[i] in ("pergunta", "promessa", "misterio") for i in range(abre + 1, fecha)))
    lado = None if vao is None else "curto" if vao < lim["loop_vao_min_s"] else "longo" if vao > lim["loop_vao_max_s"] else "ok"
    d.update(abre_s=abre_s, fecha_s=fecha_s, vao_s=vao, fecha_dentro=fecha is not None, fecha_tipo=fecha_tipo, aninhado=aninhado, tipo=tipo, abre_ok=abre_s <= lim["loop_abre_max_s"],
             vao_ok=lado == "ok", vao_lado=lado,
             final_aberto=bool(tipos[-1] in ("pergunta", "promessa", "misterio") and (fecha is None or len(seq) - 1 > fecha)))
    return d


def resumo(d: dict) -> str:
    """`2s→31s pergunta` (+ `→payoff` quando o fecho é estrutural) + marcas factuais: SPOILER, sem fecho, aninhado, final aberto.
    Sem vereditos de limiar (abre tarde/vão): os limites são hipóteses não calibradas — os segundos crus vão no resumo."""
    if d.get("tipo") == "nenhum":
        base = "sem abertura"
    else:
        fim = f"{d['fecha_s']:.0f}s" if d.get("fecha_s") is not None else "?"
        base = f"{d['abre_s']:.0f}s→{fim} {d['tipo']}"
        if d.get("fecha_tipo") == "payoff":
            base += " →payoff"
    marcas = []
    if d.get("spoiler"):
        marcas.append("SPOILER")
    if d.get("tipo") != "nenhum":
        if not d.get("fecha_dentro"):
            marcas.append("sem fecho")
        if d.get("aninhado"):
            marcas.append("aninhado")
    if d.get("final_aberto"):
        marcas.append("final aberto")
    return " · ".join([base] + marcas)
