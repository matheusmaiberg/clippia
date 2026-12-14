"""Detectores determinísticos de intenção (camada de intenção, PRD §9).

Nenhum dado de campanha está embutido aqui: tudo vem de
<campanha>/documentos/gatilhos.yaml (schema gatilhos/1).

detect(transcricao, gatilhos) -> list[candidato]
candidato = {detector, unit, word, termo, forca}

Se não há gatilhos.yaml aprovado (gatilhos is None) -> []  (G9.1: fx_sem_gatilhos, nenhum candidato semântico).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Código de achado emitido pelo pré-voo quando a campanha não tem gatilhos.yaml.
COD_SEM_GATILHOS = "fx_sem_gatilhos"

# Tipos de detector determinísticos (PRD §9.3 / G6.3). "lexicon:<chave>" lê a
# lista <chave> de gatilhos.yaml (ex.: lexicon:broll_eventos -> broll_eventos).
DETECTORES = (
    "person_first_mention",
    "proper_noun_sequence",
    "visual_event",
    "emphasis_word",
    "audio_peak",
    "number_shock",
    "number_with_unit",
    "place_name",
    "quote_literal",
    "topic_shift",
)

UNIDADES_COMUM = {"kg", "lbs", "lb", "cm", "m", "s", "rounds", "round", "anos", "ano", "milhas", "mph", "kmh", "km/h"}


def detectores_disponiveis() -> list[str]:
    """Tipos de detector determinísticos (vocabulário fechado de triggers.py)."""
    return list(DETECTORES)


def _tok(s: str) -> list[str]:
    """Tokens minúsculos sem pontuação (mesma regra de people.tok, sem importar edit)."""
    out: list[str] = []
    for p in str(s).split():
        t = re.sub(r"'s$", "", re.sub(r"[^\w']", "", p.lower()))
        if t:
            out.append(t)
    return out


@dataclass(frozen=True)
class Gatilhos:
    """Leitura normalizada de documentos/gatilhos.yaml (schema gatilhos/1)."""

    campanha: str
    versao: int
    busca_sufixo: str
    busca_aliases: list[str]
    pessoas: list[dict[str, Any]]          # [{nome, alias[]}]
    broll_eventos: list[str]               # frases do lexicon:broll_eventos
    stoplist: set[str]
    limiar_choque: int | None
    desligados: set[str]                   # tipos de detector desligados nesta campanha


def carregar_gatilhos(caminho: str | Path) -> Gatilhos | None:
    """Lê documentos/gatilhos.yaml.

    Retorna None se o arquivo não existe (G9.1: sem gatilhos, nada dispara).
    Aceita o formato compacto (deliverable F9) e o formato PRD §10.2.
    """
    import yaml

    p = Path(caminho)
    if not p.exists():
        return None
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema") != "gatilhos/1":
        return None

    campanha = str(data.get("campanha", "") or "")
    versao = int(data.get("versao", data.get("version", 1)) or 1)

    # --- busca ---
    busca = data.get("busca") or {}
    if not isinstance(busca, dict):
        busca = {}
    sufixo = str(busca.get("sufixo", busca.get("sufixo_pessoa", "")) or "")
    aliases: list[str] = []
    v_aliases = busca.get("aliases")
    if isinstance(v_aliases, list):
        aliases = [str(x) for x in v_aliases]
    sujeito = busca.get("sujeito_padrao")
    if isinstance(sujeito, str) and sujeito and not aliases:
        aliases = [sujeito]

    # --- pessoas ---
    pessoas_raw = data.get("pessoas") or []
    pessoas: list[dict[str, Any]] = []
    if isinstance(pessoas_raw, dict):
        # Formato PRD §10.2: pessoas.convidado lista
        convidado = pessoas_raw.get("convidado") or []
        if isinstance(convidado, list):
            for nome in convidado:
                pessoas.append({"nome": str(nome), "alias": [str(nome)]})
    else:
        for pe in pessoas_raw:
            if isinstance(pe, dict):
                # aceita `alias` (schema) e `aliases` (plural usado por campanhas reais, ex.: sean-omalley)
                _al = list(pe.get("alias") or []) + list(pe.get("aliases") or [])
                pessoas.append({"nome": str(pe.get("nome", "") or ""), "alias": [str(x) for x in _al]})
            elif isinstance(pe, str):
                pessoas.append({"nome": pe, "alias": [pe]})

    # --- broll_eventos / lexicos.broll_eventos (lexicon:broll_eventos) ---
    broll_eventos: list[str] = []
    be = data.get("broll_eventos")
    if be is None:
        lex = data.get("lexicos") or {}
        if isinstance(lex, dict):
            be = lex.get("broll_eventos") or []
    if isinstance(be, dict):
        # frase -> [tier, termo] (PRD §10.2)
        broll_eventos = [str(k) for k in be.keys()]
    elif isinstance(be, list):
        broll_eventos = [str(x) for x in be]

    # --- stoplist ---
    stoplist: set[str] = set()
    for k in ("stoplist", "stop_capitalizadas"):
        v = data.get(k)
        if isinstance(v, list):
            stoplist.update(str(x).lower() for x in v)

    # --- numeros.limiar_choque ---
    limiar_choque: int | None = None
    num = data.get("numeros") or {}
    if isinstance(num, dict) and num.get("limiar_choque") is not None:
        try:
            limiar_choque = int(num["limiar_choque"])
        except (TypeError, ValueError):
            limiar_choque = None

    desligados: set[str] = set()
    v = data.get("desligados") or []
    if isinstance(v, list):
        desligados = set(str(x) for x in v)

    return Gatilhos(
        campanha=campanha,
        versao=versao,
        busca_sufixo=sufixo,
        busca_aliases=aliases,
        pessoas=pessoas,
        broll_eventos=broll_eventos,
        stoplist=stoplist,
        limiar_choque=limiar_choque,
        desligados=desligados,
    )


def _unidade(palavra: dict, idx: int) -> str:
    w = palavra or {}
    return str(w.get("u") or w.get("uid") or f"u{idx:04d}")


def _extrair_numero(texto: str) -> float | None:
    t = re.sub(r"[^0-9.,]", "", texto)
    if not t:
        return None
    t = t.replace(".", "").replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def detect(
    transcricao: list[dict],
    gatilhos: Gatilhos | None,
    *,
    eventos: list[dict] | None = None,
    sinais_audio: list[dict] | None = None,
) -> list[dict]:
    """Detetores determinísticos -> candidatos {detector, unit, word, termo, forca}.

    `transcricao`: lista de palavras {s, e, w, u?} (u = id da unidade, opcional).
    `gatilhos`: None => []  (G9.1: sem gatilhos.yaml aprovado, nenhum candidato).
    """
    if gatilhos is None:
        return []

    palavras = list(transcricao or [])
    toks: list[str] = []
    for w in palavras:
        t = _tok(w.get("w", ""))
        toks.append(t[0] if t else "")
    n = len(palavras)
    out: list[dict] = []

    def add(detector: str, i: int, termo: str, forca: float) -> None:
        if detector in gatilhos.desligados:
            return
        out.append(
            {
                "detector": detector,
                "unit": _unidade(palavras[i], i),
                "word": str(palavras[i].get("w", "") or ""),
                "termo": termo,
                "forca": round(float(forca), 2),
            }
        )

    # --- 1. lexicon:broll_eventos (frases da campanha, não embutidas no código) ---
    if "lexicon:broll_eventos" not in gatilhos.desligados and gatilhos.broll_eventos:
        frases = sorted(gatilhos.broll_eventos, key=len, reverse=True)
        for frase in frases:
            ft = _tok(frase)
            if not ft:
                continue
            flen = len(ft)
            i = 0
            while i <= n - flen:
                if toks[i : i + flen] == ft:
                    add("lexicon:broll_eventos", i, frase, 3.0 + 0.5 * flen)
                    i += flen
                else:
                    i += 1

    # --- 2. person_first_mention (1ª menção de cada pessoa da campanha) ---
    if "person_first_mention" not in gatilhos.desligados and gatilhos.pessoas:
        visto: set[str] = set()
        for pe in gatilhos.pessoas:
            nomes = [pe.get("nome", "")] + list(pe.get("alias") or [])
            frases = sorted([_tok(nm) for nm in nomes if nm], key=len, reverse=True)
            achou: int | None = None
            for ft in frases:
                flen = len(ft)
                if not flen:
                    continue
                i = 0
                while i <= n - flen:
                    if toks[i : i + flen] == ft:
                        achou = i
                        break
                    i += 1
                if achou is not None:
                    break
            if achou is None:
                continue
            key = pe.get("nome") or (nomes[0] if nomes else "")
            if key in visto:
                continue
            visto.add(key)
            add("person_first_mention", achou, key, 5.0)

    # --- 3. proper_noun_sequence (2+ palavras Capitalizadas, fora stoplist/convidado) ---
    if "proper_noun_sequence" not in gatilhos.desligados:
        convidado_toks: set[str] = set()
        for pe in gatilhos.pessoas:
            convidado_toks.update(_tok(pe.get("nome", "")))
            for al in pe.get("alias") or []:
                convidado_toks.update(_tok(al))
        i = 0
        while i < n:
            w = str(palavras[i].get("w", ""))
            if w.strip()[:1].isupper() and toks[i] and toks[i][0] not in gatilhos.stoplist:
                j = i
                while j < n and str(palavras[j].get("w", "")).strip()[:1].isupper() and toks[j] and toks[j][0] not in gatilhos.stoplist:
                    j += 1
                if j - i >= 2:
                    nome = " ".join(str(palavras[k].get("w", "")) for k in range(i, j))
                    if not set(toks[i:j]) <= convidado_toks:
                        add("proper_noun_sequence", i, nome, 4.0)
                i = j
            else:
                i += 1

    # --- 4. number_shock (número >= limiar_choque) ---
    if "number_shock" not in gatilhos.desligados and gatilhos.limiar_choque is not None:
        limiar = gatilhos.limiar_choque
        for i, w in enumerate(palavras):
            num = _extrair_numero(str(w.get("w", "")))
            if num is not None and num >= limiar:
                add("number_shock", i, str(w.get("w", "")), 4.5)

    # --- 5. number_with_unit (número seguido de unidade, ex.: "110 kg") ---
    if "number_with_unit" not in gatilhos.desligados:
        for i in range(n - 1):
            num = _extrair_numero(str(palavras[i].get("w", "")))
            if num is not None and toks[i + 1] in UNIDADES_COMUM:
                add("number_with_unit", i, f"{palavras[i].get('w', '')} {palavras[i + 1].get('w', '')}", 4.0)

    # --- 6. emphasis_word (palavra em CAIXA ALTA) ---
    if "emphasis_word" not in gatilhos.desligados:
        for i, w in enumerate(palavras):
            t = str(w.get("w", ""))
            if len(t) >= 3 and t.isupper() and t.isalpha() and t.lower() not in gatilhos.stoplist:
                add("emphasis_word", i, t, 3.5)

    # --- 7. quote_literal (texto entre aspas) ---
    if "quote_literal" not in gatilhos.desligados:
        for i, w in enumerate(palavras):
            t = str(w.get("w", ""))
            if t.startswith(('"', "'")) or t.endswith(('"', "'")):
                add("quote_literal", i, t.strip('"\''), 3.0)

    # --- 8. visual_event (eventos internos já escolhidos; exige dado extra) ---
    if "visual_event" not in gatilhos.desligados and eventos:
        for ev in eventos:
            i = int(ev.get("palavra_idx", 0))
            if 0 <= i < n:
                add("visual_event", i, str(ev.get("termo", "")), float(ev.get("forca", 3.0)))

    # --- 9. audio_peak (pico de áudio; exige dado extra) ---
    if "audio_peak" not in gatilhos.desligados and sinais_audio:
        for sg in sinais_audio:
            i = int(sg.get("palavra_idx", 0))
            if 0 <= i < n:
                add("audio_peak", i, str(sg.get("palavra", palavras[i].get("w", ""))), float(sg.get("forca", 3.0)))

    # place_name e topic_shift precisam de gazetteer/contexto de episódio;
    # sem dado extra não geram candidato (não há fallback genérico).
    return out


def validar_gatilhos(data: dict, campanha_esperada: str = "") -> list[dict]:
    """Valida um documento gatilhos/1 lido (dict). Retorna achados {nivel, codigo, campo, msg}.

    Checa schema, campanha, campos obrigatórios e compliance (sem marca bloqueada nos termos de busca).
    """
    from core import compliance
    findings: list[dict] = []
    if not isinstance(data, dict):
        return [{"nivel": "ERRO", "codigo": "fx_gatilhos_invalido", "campo": "raiz",
                 "msg": "gatilhos.yaml deve ser um mapeamento YAML"}]
    if data.get("schema") != "gatilhos/1":
        findings.append({"nivel": "ERRO", "codigo": "fx_schema", "campo": "schema",
                         "msg": f"esperado gatilhos/1, veio {data.get('schema')!r}"})
    campanha = str(data.get("campanha", "") or "")
    if campanha_esperada and campanha != campanha_esperada:
        findings.append({"nivel": "ERRO", "codigo": "fx_campanha", "campo": "campanha",
                         "msg": f"campanha {campanha!r} difere da esperada {campanha_esperada!r}"})
    busca = data.get("busca") or {}
    if isinstance(busca, dict):
        termos = []
        sufixo = busca.get("sufixo") or busca.get("sufixo_pessoa") or ""
        if sufixo:
            termos.append(str(sufixo))
        for al in busca.get("aliases") or []:
            termos.append(str(al))
        sujeito = busca.get("sujeito_padrao")
        if isinstance(sujeito, str):
            termos.append(sujeito)
        if termos:
            marcas = compliance.load_brands()
            texto = " ".join(termos)
            rx = re.compile(r"\b(?:" + "|".join(re.escape(b) for b in marcas) + r")\b", re.I) if marcas else None
            if rx and rx.search(texto):
                findings.append({"nivel": "ERRO", "codigo": "marca_no_texto", "campo": "busca",
                                 "msg": f"termo de busca contém marca bloqueada: {rx.search(texto).group(0)}"})
    return findings
