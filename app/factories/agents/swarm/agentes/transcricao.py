"""Riscos determinísticos de transcrição por momento. Código puro, 0 requisição.

Lê o roteiro tocado (`UnitIndex`), as palavras alinhadas e a saúde do episódio
(`transcript_health/1`) para anotar: fala perdida, legenda corrompida, crédito/rodapé do
programa e gancho fora da janela. Cada risco é apenas anotação (`source: "codigo"`);
nada é removido ou bloqueado.

O sinal de `legenda_corrompida` depende do alinhamento do Whisper: o rótulo inserido pelo
ASR aparece como nomes próprios no começo da unidade, mas as palavras não ocupam tempo
(duração <= 0,10 s). Com transcrição alinhada, em que as palavras têm duração real, esse
sinal desaparece e a regra não dispara.

A fala perdida tem **três estados** (F11.6 / A1): medida e <= 20 % (ok), medida e > 20 %
(ruim) e **não medida** — saúde da transcrição ausente ou sem lacunas classificadas (sem o
wav do episódio as lacunas são `indefinido`: não dá para separar fala perdida de silêncio).
"Não medida" não é 0 %: vira `None` e nunca conta como aprovado.
"""
from __future__ import annotations

import re
from decimal import Decimal, ROUND_HALF_UP

from core.contracts import UnitIndex, norm, part_indices


DETAIL_MAX_CHARS = 300
FALA_PERDIDA_MIN_S = 0.5       # abaixo disso, a interseção é ruído de fronteira e não vira risco
ROTULO_DUR_MAX_S = 0.10        # assinatura do rótulo do ASR: palavra própria que não ocupa tempo
CREDITO_MIN_CAMPOS = 2         # crédito: sequência com pelo menos 2 campos separados por vírgula
CREDITO_MAX_PALAVRAS = 3      # cada campo de crédito tem no máximo 3 palavras

_NOME_RE = re.compile(r"[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ'’-]*")
_PONTOS = ".,;:!?\"“”«»()[]{}`"

# Palavras comuns que às vezes chegam capitalizadas no início de uma frase. Não são nomes
# próprios e não podem formar o prefixo de um rótulo do ASR.
_COMUNS_CAPITALIZADOS = frozenset("""
a about actually after again against all almost already also although always am among an and another any anybody anyone anything are around as at away back be because been before being below best better between both but by came can cannot could did didn't do does doesn't doing don't down during each either else enough even ever every everybody everyone everything except far few for from further get gets getting give given go goes going got great had hadn't has hasn't have haven't having he her here here's hers herself him himself his how how's i i'd i'll i'm i've if in into is isn't it it's its itself just keep last least less let let's like likely little long made make makes making many may maybe me might mine more most much must my myself near need neither never new next no nobody none nor not nothing now of off often on once one only or other others ought our ours ourselves out over own perhaps please put rather really right said same say says see seen she should shouldn't since so some somebody someone something soon sorry still such sure take taken than that that's the their theirs them themselves then there there's these they they'd they'll they're they've this those though through to too under until up upon us use used very was wasn't we we'd we'll we're we've were weren't what what's when when's where where's whether which while who who's whom why why's will with won't would wouldn't yes yet you you'd you'll you're you've your yours yourself yourselves
also alright another anyways basic best better big bigger biggest blind blood broke business came come could crazy deal different dollars done down dream dreamer dreamers dreams every everything feel feels fighting fire first free friend friends full game gonna gonna good got gotta great guys happen hard hello hey hi high honestly hope hundred idea ideas incredible job keep kind know large last later life little live long look love luck made make making million mind minute miracle moment money more most move much name names near need never new news nice night none now number old once only other outside over paid part perfect person place play please point pressure problem put question questions real really right room run said second see sense serious set ship show simple single small smile someone something sometimes state story stuff success take talk talking team tell thing things think thought thousand three today told tonight took top totally trouble true try turn two unbridled understand unfaithful uninvited unproven up upside us use used victory want ways week weekend welcome what whatever when where which while white whole who why win wins wisdom work world yeah year years yes yesterday you young your
oh god hey hi hello wow please thanks thank sorry sure alright yep nope kinda gonna wanna gotta dunno
monday tuesday wednesday thursday friday saturday sunday
january february march april may june july august september october november december
i'm it's what's that's here's there's let's don't doesn't didn't can't won't wouldn't couldn't shouldn't aren't wasn't weren't haven't hasn't hadn't you'll you've you'd we'll we're they've they're i've i'd i'll you're he's she's ain't
""".split())


def _risco(code: str, detail: str) -> dict:
    """Risco no formato do swarm, com detalhe limitado pelo pipeline."""
    return {"code": code, "detail": detail[:DETAIL_MAX_CHARS], "source": "codigo"}


def _s(value: float) -> str:
    """Segundos com vírgula decimal, como nos documentos do projeto."""
    q = Decimal(str(float(value))).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return f"{q:.1f}".replace(".", ",")


def _indices(idx: UnitIndex, m: dict) -> list[int]:
    """Unidades realmente tocadas, na ordem de reprodução (partes) ou contíguas."""
    try:
        parts = m.get("parts")
        if parts:
            return [k for p in parts for k in part_indices(idx, p)]
        i, j = idx.span(m["u_start"], m["u_end"])
        return list(range(i, j + 1))
    except (KeyError, ValueError, TypeError, IndexError):
        return []


def _grupos(indices: list[int]) -> list[list[int]]:
    """Separa os índices tocados em grupos consecutivos (uma parte com `drop` vira grupos)."""
    out: list[list[int]] = []
    for k in indices:
        if out and k == out[-1][-1] + 1:
            out[-1].append(k)
        else:
            out.append([k])
    return out


def _faixas(idx: UnitIndex, indices: list[int]) -> list[tuple[float, float]]:
    """Faixas de tempo realmente tocadas, sem contear unidades removidas por `drop`."""
    return [(idx.units[g[0]].start, idx.units[g[-1]].end) for g in _grupos(indices)]


def _juntar(faixas: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Une faixas sobrepostas/encostadas e ordena."""
    out: list[tuple[float, float]] = []
    for a, b in sorted(faixas):
        if out and a <= out[-1][1] + 1e-6:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def _texto_faixas(faixas: list[tuple[float, float]], limite: int = 3) -> str:
    """Faixa legível para o detalhe: `0,0–5,0 s; 10,0–15,0 s`."""
    shown = "; ".join(f"{_s(a)}–{_s(b)} s" for a, b in faixas[:limite])
    return shown + (f"; +{len(faixas) - limite} faixa(s)" if len(faixas) > limite else "")


def _limpar_token(token: str) -> str:
    """Remove pontuação externa; mantém apóstrofo e hífen internos."""
    return str(token or "").strip().strip(_PONTOS)


def _chave_palavra(token: str) -> str:
    """Chave de comparação de palavra, sem diferenciar apóstrofos curvas."""
    return _limpar_token(token).replace("’", "'").casefold()


def _forma_nome(token: str) -> bool:
    """Token alfabético com primeira letra maiúscula (aceita apóstrofo e hífen)."""
    return bool(_NOME_RE.fullmatch(_limpar_token(token)))


def _prefixo_nome(text: str) -> list[str]:
    """Prefixo de tokens com forma de nome próprio, fora da lista de comuns."""
    out: list[str] = []
    for bruto in str(text or "").split():
        token = _limpar_token(bruto)
        if not _forma_nome(token) or _chave_palavra(token) in _COMUNS_CAPITALIZADOS:
            break
        out.append(token)
    return out


def _duracoes_rotulo(unit, prefixo: list[str], words: list[dict] | None) -> list[float] | None:
    """Durações das palavras do prefixo; None se lista/índice não bater ou não houver lista."""
    if words is None or len(prefixo) < 2:
        return None
    duracoes: list[float] = []
    for i, token in enumerate(prefixo):
        k = unit.w0 + i
        if k < 0 or k >= len(words):
            return None
        word = words[k]
        if _chave_palavra(str(word.get("w") or "")) != _chave_palavra(token):
            return None
        try:
            dur = float(word["e"]) - float(word["s"])
        except (KeyError, TypeError, ValueError):
            return None
        if dur > ROTULO_DUR_MAX_S + 1e-9:
            return None
        duracoes.append(dur)
    return duracoes


def _prefixo_campo_credito(campo: str) -> list[str]:
    """Prefixo de nome de um campo separado por vírgula (ignora fala depois do crédito)."""
    out: list[str] = []
    for bruto in str(campo or "").split():
        token = _limpar_token(bruto)
        if not _forma_nome(token):
            break
        out.append(token)
        if len(out) >= CREDITO_MAX_PALAVRAS:
            break
    if not out or all(_chave_palavra(p) in _COMUNS_CAPITALIZADOS for p in out):
        return []                            # "I", "But", "And I"... não são campos de nome
    return out


def _sequencia_credito(text: str) -> list[tuple[str, ...]]:
    """Campos de crédito normalizados, na ordem; campo vazio inicial é ignorado.

    A sequência começa na própria unidade: fala comum antes dela não é crédito.
    """
    run: list[tuple[str, ...]] = []
    for campo in str(text or "").split(","):
        if not str(campo).strip():
            if not run:                 # a unidade pode começar no meio do crédito
                continue
            break
        prefixo = _prefixo_campo_credito(campo)
        if not prefixo:
            break
        run.append(tuple(_chave_palavra(p) for p in prefixo))
    return run


def _sequencias_credito(text: str) -> set[tuple[tuple[str, ...], ...]]:
    """Todas as sequências contíguas com >= 2 campos (inclui subconjuntos da maior)."""
    campos = _sequencia_credito(text)
    return {tuple(campos[i:j]) for i in range(len(campos) - 1) for j in range(i + 2, len(campos) + 1)}


def _campos_credito(text: str) -> list[str]:
    """Campos de crédito visíveis na unidade (sem o campo vazio inicial)."""
    out: list[str] = []
    for campo in str(text or "").split(","):
        if not str(campo).strip():
            if not out:
                continue
            break
        prefixo = _prefixo_campo_credito(campo)
        if not prefixo:
            break
        out.append(" ".join(prefixo))
    return out


def _creditos_repetidos(idx: UnitIndex) -> set[str]:
    """Uids de crédito: uma sequência de campos aparece em pelo menos 2 unidades do episódio."""
    ocorrencias: dict[tuple[tuple[str, ...], ...], set[str]] = {}
    for u in idx.units:
        for seq in _sequencias_credito(u.text):
            ocorrencias.setdefault(seq, set()).add(u.uid)
    return {uid for uids in ocorrencias.values() if len(uids) >= 2 for uid in uids}


def _janelas_gate(health: dict) -> list[dict]:
    """Janelas do gate (documento mínimo): já filtradas como fala perdida."""
    return [g for g in ((health.get("gate") or {}).get("janelas") or []) if isinstance(g, dict)]


def _lacunas_perdidas(health: dict) -> list[dict]:
    """Lacunas de fala perdida a medir: as classificadas no `gaps` (ou as janelas do gate)."""
    lacunas = [g for g in (health.get("gaps") or []) if isinstance(g, dict) and g.get("tipo") == "fala_perdida"]
    if not lacunas:                         # documento mínimo: usa as janelas já filtradas pelo gate
        lacunas = _janelas_gate(health)
    return lacunas


def _saude_medivel(health: dict | None) -> bool:
    """A saúde da transcrição permite **medir** a fala perdida?

    Só quando o wav do episódio foi lido: aí as lacunas saem classificadas
    (fala_perdida/silêncio) e "sem lacuna de fala perdida" significa 0 % medido.
    Sem wav, as lacunas são `indefinido` — não dá para separar fala de silêncio, e
    0 % seria mentira. O documento mínimo (resumo do run) só vale se trouxer as
    janelas já filtradas pelo gate.
    """
    if not isinstance(health, dict):
        return False
    if _janelas_gate(health):
        return True
    gaps = [g for g in (health.get("gaps") or []) if isinstance(g, dict)]
    if not gaps:                            # transcrição contínua: 0 % só é afirmação com o wav
        src = health.get("source")
        return bool(src.get("wav")) if isinstance(src, dict) else False
    return not any(g.get("tipo") == "indefinido" for g in gaps)


def _fala_perdida_detalhes(m: dict, idx: UnitIndex, health: dict | None) -> tuple[float, float, list[tuple[float, float]]] | None:
    """Fala perdida na janela tocada -> (segundos, percentual do clipe, faixas perdidas).

    `None` = **não medida** (saúde da transcrição ausente ou sem lacunas classificadas):
    não é 0 % e nunca conta como aprovado (F11.6 / A1).
    """
    if not _saude_medivel(health):
        return None
    lacunas = _lacunas_perdidas(health)
    indices = _indices(idx, m)
    if not indices:
        return 0.0, 0.0, []
    janelas = _juntar(_faixas(idx, indices))
    dur_clipe = sum(b - a for a, b in janelas)
    if dur_clipe <= 0:
        return 0.0, 0.0, []

    perdidas: list[tuple[float, float]] = []
    for g in lacunas:
        try:
            gs, ge = float(g["start"]), float(g["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if ge <= gs:
            continue
        for a, b in janelas:
            x, y = max(gs, a), min(ge, b)
            if y > x:
                perdidas.append((x, y))
    perdidos = _juntar(perdidas)
    segundos = sum(b - a for a, b in perdidos)
    pct = 100.0 * segundos / dur_clipe
    return segundos, pct, perdidos


def fala_perdida_medido(health: dict | None) -> bool:
    """A fala perdida está disponível para medição? (saúde com lacunas classificadas)."""
    return _saude_medivel(health)


def motivo_fala_perdida_nao_medida(health: dict | None) -> str:
    """Motivo curto (PT-BR) do AVISO de 'fala perdida não medida' (vazio quando é medida)."""
    if health is None:
        return "saúde da transcrição ausente"
    if not isinstance(health, dict):
        return "saúde da transcrição inválida"
    if not _saude_medivel(health):
        return "saúde da transcrição sem lacunas classificadas (fala perdida não separada do silêncio)"
    return ""


def fala_perdida_na_janela(m: dict, idx: UnitIndex, health: dict | None) -> tuple[float, float] | None:
    """Fala perdida dentro da janela tocada -> (segundos, percentual) ou None (não medida)."""
    detalhes = _fala_perdida_detalhes(m, idx, health)
    if detalhes is None:
        return None
    segundos, pct, _faixas_perdidas = detalhes
    return segundos, pct


def riscos_fala_perdida(m: dict, idx: UnitIndex, health: dict | None) -> list[dict]:
    """Fala perdida dentro da janela tocada, com segundos e percentual do clipe.

    Não medida (saúde ausente ou sem lacunas classificadas) = nenhum risco: quem avisa que
    a fala perdida não foi medida é o AVISO do G11, não um risco inventado.
    """
    detalhes = _fala_perdida_detalhes(m, idx, health)
    if detalhes is None:
        return []
    segundos, pct, perdidos = detalhes
    if segundos + 1e-6 < FALA_PERDIDA_MIN_S:
        return []
    detail = (f"Fala perdida na janela tocada: {_s(segundos)} s ({_s(pct)}% do clipe), "
              f"faixa {_texto_faixas(perdidos)}.")
    return [_risco("fala_perdida", detail)]


def riscos_legenda_corrompida(m: dict, idx: UnitIndex, words: list[dict] | None = None) -> list[dict]:
    """Rótulo de apresentador inserido pelo ASR: nomes próprios iniciais sem tempo."""
    out: list[dict] = []
    creditos = _creditos_repetidos(idx)
    for k in _indices(idx, m):
        u = idx.units[k]
        if u.uid in creditos:              # crédito é o defeito maior; não duplicar como rótulo
            continue
        prefixo = _prefixo_nome(u.text)
        if len(prefixo) < 2:
            continue
        duracoes = _duracoes_rotulo(u, prefixo, words)
        if duracoes is None:
            continue
        detalhe_dur = "/".join(f"{d:.2f}".replace(".", ",") for d in duracoes)
        detail = (f"Rótulo de apresentador inserido pelo ASR em {_s(u.start)}–{_s(u.end)} s: "
                  f"«{' '.join(prefixo)}» (duração {detalhe_dur} s).")
        out.append(_risco("legenda_corrompida", detail))
    return out


def riscos_credito_bumper(m: dict, idx: UnitIndex) -> list[dict]:
    """Crédito/rodapé do programa: lista de nomes que se repete em unidades do episódio."""
    out: list[dict] = []
    creditos = _creditos_repetidos(idx)
    for k in _indices(idx, m):
        u = idx.units[k]
        if u.uid not in creditos:
            continue
        campos = _campos_credito(u.text)
        trecho = ", ".join(campos)
        detail = (f"Crédito/rodapé do programa em {_s(u.start)}–{_s(u.end)} s: "
                  f"«{trecho}».")
        out.append(_risco("credito_bumper", detail))
    return out


def riscos_gancho_fora_da_janela(m: dict, idx: UnitIndex) -> list[dict]:
    """Gancho que não aparece literalmente em nenhuma unidade tocada (contígua ou montada)."""
    indices = _indices(idx, m)
    if not indices:
        return []
    hook = norm(str(m.get("hook") or ""))
    if not hook:
        return []
    texto = norm(" ".join(idx.units[k].text for k in indices))
    if hook in texto:
        return []
    faixas = _juntar(_faixas(idx, indices))
    trecho = str(m.get("hook") or "").replace("\n", " ").strip()
    detail = (f"Gancho «{trecho[:120]}» não é trecho literal das unidades tocadas "
              f"(faixa {_texto_faixas(faixas)}).")
    return [_risco("gancho_fora_da_janela", detail)]


def riscos(m: dict, idx: UnitIndex, health: dict | None = None, words: list[dict] | None = None) -> list[dict]:
    """Todos os riscos de transcrição do momento, em código, sem rede."""
    return (riscos_fala_perdida(m, idx, health)
            + riscos_credito_bumper(m, idx)
            + riscos_legenda_corrompida(m, idx, words)
            + riscos_gancho_fora_da_janela(m, idx))
