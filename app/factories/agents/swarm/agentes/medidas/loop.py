"""Medida `loop` (só código, 0 requisição): o clipe MONTADO abre uma tensão cedo e a fecha dentro dele?
Percorre as unidades na ORDEM DE REPRODUÇÃO (partes hook/setup/tension/payoff; contíguo = uma parte só) com o tempo acumulado do clipe e mede:
`abre_s` (1º marcador de tensão — `?`, curiosity gap "you won't believe"/"the thing is"/"so what happened", mistério, número absurdo — com tempo SUB-UNIDADE interpolado por token: unidade de caption de plataforma tem ~12s e o início dela mentia o `abre_s`; sem nenhum desses, contraste "but/except"),
`fecha_s`: com parte payoff, só marcador de fecho DENTRO dela conta como fecho semântico (`fecha_tipo="marcador"`); sem marcador, o início do payoff fecha estruturalmente (`fecha_tipo="payoff"`, rotulado no resumo — não é verificado semanticamente). Sem payoff, o 1º fecho após a abertura. `vao_s = fecha_s - abre_s`,
`aninhado` (outro marcador forte entre abre e fecha, ou depois dela sem fecho), `spoiler` (gancho dentro da faixa do payoff ou com texto contido no payoff; sem payoff = None/não medido), `final_aberto` (informativo: última unidade truncada ou com marcador forte depois do fecho) e `tipo`. O fallback `conflito` só vale no hook/primeiras unidades e sem os idiomas "but also"/"nothing but"; ano solto e filler ("you know what I mean") não são marcadores.
Os limites (`loop_abre_max_s`, `loop_vao_min_s`, `loop_vao_max_s`) vêm de `dimensionamento` e são HIPÓTESES, não verdades medidas: calibrar com retenção real. Marcadores só em inglês.
Mede e anota; nunca filtra nem remove — mas o `score` entra como desempate na ordenação (nunca altera a nota do modelo)."""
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
    ("promessa", re.compile(r"you won'?t believe|not (?:gonna|going to) believe|wait (?:until|till|for it)|guess what|so what happened|what happened (?:next|was|when)|"
                            r"here'?s the thing|here'?s what happened|the thing is|let me tell you|you know what happened|watch (?:what|this|him|her|them)|listen to (?:this|what)|"
                            r"(?:what|why|how|when|where|who) (?:did|didn'?t|do|does|was|were|is|are|happened)\b|"
                            r"the (?:crazy|wild|funny|craziest|wildest|funniest) (?:thing|story|part)|(?:crazy|wild|funny|craziest|wildest|funniest) (?:thing|story|part)", _I)),
    ("misterio", re.compile(r"nobody knew|no ?one knew|nobody knows|the real reason|the reason (?:is|was|why)\b|secret|never told anyone|what nobody", _I)),
    ("numero", re.compile(r"\b\d{1,3}(?:,\d{3})+\b|\b\d+(?:\.\d+)?\s*(?:thousand|million|billion|trillion)\b|\b\d+(?:\.\d+)?\s*(?:%|percent)\b|\b\d{4,}\b|"
                         r"\b(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)\s+(?:hundred|thousand|million|billion|trillion)\b|"
                         r"\b(?:a|one)\s+(?:hundred|thousand|million|billion)\b", _I)),
)
_ANO = re.compile(r"(?:19|20)\d\d")                                                     # ano solto 1900-2099 não é número de tensão
_TAG_FINAL = re.compile(r",?\s*(?:right|you know)\?\s*$", _I)                            # tag question no fim não é pergunta aberta
_TERMINAL = ".!?\"'”’)]}…"
CONFLITO = re.compile(r"\b(?:but|except|however|although|yet)\b|\bthe problem (?:is|was)\b", _I)
FECHO = re.compile(r"turns? out|turned out|the answer (?:is|was)|that'?s (?:why|how)\b|the reason (?:is|was)|\b(?:ha(?:ha)+|lol|lmao)\b|\[?(?:laughter|laughs|laughing)\]?|"
                   r"\b(?:he|she|they) (?:won|lost|quit|died|knocked)\b", _I)


def _frac(texto: str, pos: int) -> float:
    """Fração da unidade (por token) onde o marcador começa: tempo sub-unidade aproximado."""
    toks = list(re.finditer(r"\S+", texto))
    if not toks:
        return 0.0
    for i, tk in enumerate(toks):
        if tk.start() <= pos < tk.end() or (i == len(toks) - 1 and pos >= tk.start()):
            return i / len(toks)
    return 0.0


def _tempo(t0: float, t1: float, texto: str, pos: int) -> float:
    return t0 + _frac(texto, pos) * (t1 - t0)


def _fortes(texto: str, t0: float, t1: float) -> list[tuple[str, float]]:
    """Todos os marcadores fortes de UMA unidade: [(tipo, tempo_de_reprodução)]. Ano solto 1900–2099 não é número."""
    out = []
    for nome, rx in FORTES:
        for m in rx.finditer(texto):
            if nome == "numero" and _ANO.fullmatch(m.group(0).strip()):
                continue
            out.append((nome, _tempo(t0, t1, texto, m.start())))
    return out


def _escolhido(fortes: list[tuple[str, float]]) -> tuple[str, float] | None:
    """Tipo por prioridade de FORTES; tempo = 1º marcador desse tipo."""
    for nome, _ in FORTES:
        ts = [t for n, t in fortes if n == nome]
        if ts:
            return nome, min(ts)
    return None


def _tipo(texto: str) -> str | None:
    esc = _escolhido(_fortes(texto, 0.0, 1.0))
    return esc[0] if esc else None


def _tempos(rx: re.Pattern, texto: str, t0: float, t1: float) -> list[float]:
    return [_tempo(t0, t1, texto, m.start()) for m in rx.finditer(texto)]


def _conflitos(texto: str, t0: float, t1: float) -> list[float]:
    """Contraste fraco, sem os idiomas: "but also" e "nothing but" não abrem tensão."""
    out = []
    for m in CONFLITO.finditer(texto):
        if m.group(0).lower() == "but":
            if texto[m.end():].lstrip().lower().startswith("also"):
                continue
            prev = texto[:m.start()].rstrip().split()
            if prev and prev[-1].lower() == "nothing":
                continue
        out.append(_tempo(t0, t1, texto, m.start()))
    return out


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
             "tipo": "nenhum", "abre_ok": False, "vao_ok": False, "vao_lado": None, "score": 0.0, "vao_min_efetivo_s": None}
    if not seq:
        return vazio
    infos = []
    for e in seq:
        infos.append({"e": e, "fortes": _fortes(e["texto"], e["t0"], e["t1"]),
                      "fechos": _tempos(FECHO, e["texto"], e["t0"], e["t1"]),
                      "conflitos": _conflitos(e["texto"], e["t0"], e["t1"])})
    for inf in infos:
        inf["esc"] = _escolhido(inf["fortes"])
    spoiler = _spoiler(seq, payoff, faixa, gancho)
    pay_i = next((i for i, x in enumerate(seq) if x["k"] in payoff), None)
    payoff_start_t = seq[pay_i]["t0"] if pay_i is not None else None

    abre_i = next((i for i, inf in enumerate(infos) if inf["esc"]), None)       # tensão forte mais cedo ...
    if abre_i is not None:
        tipo, abre_t = infos[abre_i]["esc"]
    else:                                                                      # ... senão o contraste (fraco: "but" é comum) — só no hook/começo vale como abertura
        elegiveis = [i for i, inf in enumerate(infos) if inf["e"]["role"] == "hook"] or list(range(min(3, len(infos))))
        abre_i = next((i for i in elegiveis if infos[i]["conflitos"]), None)
        if abre_i is None:
            return dict(vazio, spoiler=spoiler, final_aberto=_final_aberto(infos, None))
        tipo, abre_t = "conflito", infos[abre_i]["conflitos"][0]

    fecha_t, fecha_tipo = None, None
    if payoff_start_t is not None:
        fechos_payoff = [t for inf in infos[pay_i:] for t in inf["fechos"] if t > abre_t]
        if fechos_payoff:
            fecha_t, fecha_tipo = min(fechos_payoff), "marcador"
        elif payoff_start_t > abre_t:
            fecha_t, fecha_tipo = payoff_start_t, "payoff"
    else:
        fechos = [t for inf in infos for t in inf["fechos"] if t > abre_t]
        if fechos:
            fecha_t, fecha_tipo = min(fechos), "marcador"

    abre_s = round(abre_t, 1)
    fecha_s = round(fecha_t, 1) if fecha_t is not None else None
    vao = round(fecha_s - abre_s, 1) if fecha_s is not None else None
    # outro marcador forte DEPOIS da abertura e ANTES do fecho (tempo, não índice de unidade)
    aninhado = any(t > abre_t and (fecha_t is None or t < fecha_t) and not (t == abre_t and tp == tipo)
                   for inf in infos for tp, t in inf["fortes"])
    # RF6 (PRD banda curta): score honesto (marcador=1, payoff estrutural=0,5, sem fecho/spoiler=0) p/ desempate;
    # vão mínimo efetivo proporcional min(loop_vao_min_s, 0,35×dur) — clipe de 12s não nasce zerado por 8s.
    dur = seq[-1]["t1"] if seq else 0.0
    vao_min_ef = round(min(lim["loop_vao_min_s"], 0.35 * dur), 1)
    lado = None if vao is None else "curto" if vao < vao_min_ef else "longo" if vao > lim["loop_vao_max_s"] else "ok"
    score = 0.0 if spoiler else 1.0 if fecha_tipo == "marcador" else 0.5 if fecha_tipo == "payoff" else 0.0
    return {"abre_s": abre_s, "fecha_s": fecha_s, "vao_s": vao, "fecha_dentro": fecha_t is not None, "fecha_tipo": fecha_tipo,
            "aninhado": bool(aninhado), "spoiler": spoiler, "final_aberto": _final_aberto(infos, fecha_t),
            "tipo": tipo, "abre_ok": None if tipo == "conflito" else abre_s <= lim["loop_abre_max_s"],
            "vao_ok": lado == "ok", "vao_lado": lado, "score": score, "vao_min_efetivo_s": vao_min_ef}


def _final_aberto(infos, fecha_t: float | None) -> bool:
    """Última unidade truncada (sem pontuação terminal) ou com marcador forte depois do fecho (tag question não conta)."""
    if not infos:
        return False
    ultimo = infos[-1]
    txt = ultimo["e"]["texto"].rstrip()
    if txt and txt[-1] not in _TERMINAL:
        return True
    tag = _TAG_FINAL.search(txt)
    for tp, t in ultimo["fortes"]:
        if tp not in ("pergunta", "promessa", "misterio"):
            continue
        if fecha_t is not None and t <= fecha_t:
            continue
        if tp == "pergunta" and tag is not None:
            # só a interrogação da tag ("…right?") na última unidade não é pergunta aberta
            if not any(n == "pergunta" and tt < tag.start() + ultimo["e"]["t0"] for n, tt in ultimo["fortes"]):
                continue
        return True
    return False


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
