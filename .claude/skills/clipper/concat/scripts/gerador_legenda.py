#!/usr/bin/env python3
"""Gerador de legendas em lote (dry-run): words JSON -> plano JSON validado.

Uso:
    python gerador_legenda.py --words words.json --clips clips.json \
        --keywords "jaw,iron,joshua" --perfil perfil.json [--ignorar-fora] [--out plano.json]

Entradas:
  --words   JSON com segments[].words[] no schema {w, s, e} do Whisper
            (aceita tambem {"words": [...]} ou lista de palavras no topo).
  --clips   plano de clips: {"clips": [{id, sourceStart, speed, start,
            duration|end, sourceEnd?}]} ou lista. `speed` ausente = 1.0;
            `sourceEnd` ausente = sourceStart + duration*speed.
  --keywords lista separada por virgula ("" = nenhuma). Keyword abre bloco novo.
  --perfil  JSON com os valores de estilo (lidos de preferencias.md pelo
            chamador). O script NAO embute valor algum de perfil: chave
            obrigatoria faltando = erro (exit 2).
  --ignorar-fora  baixa palavras fora de todos os clips de ERRO para
            "ignora e declara" no plano. Sem a flag (padrao), palavra fora
            do intervalo de qualquer clip = erro explicito.

Saida (stdout ou --out): plano JSON com `captions_add` (1 chamada com todos
os blocos) e `blocos[]`, cada um com `clip_update_patch` completo
(content + words + wordLooks juntos, pronto p/ tools.concat.clip_update).

Tempos: por palavra, (s - sourceStart)/speed com s/e reais do ASR. Palavra
sem tempo valido (s/e ausentes ou e <= s) cai no fallback por caracteres
dentro do intervalo ancorado pelos vizinhos com tempo no mesmo clip --
sempre declarado (tempo_fallback na palavra + contador no plano).

Validacao (qualquer falha = exit 2, nada e emitido): cobertura exata
(toda palavra atribuida 1x, sem duplicar entre clips), palavra cruzando a
fronteira do clip = erro, blocos de 1-3 palavras, keyword sempre abre o
bloco, sem "\\n", start < end e timeline monotonica sem sobreposicao.
Ultimo bloco do clip sem pontuacao final = frase cortada -> reticencias.
"""

import argparse
import json
import sys
from pathlib import Path

EPS = 1e-6
MAX_PALAVRAS_BLOCO = 3
BORDA_PONTUACAO = ".,;:!?()[]{}\"'“”‘’«»"
PERFIL_OBRIGATORIO = (
    "fontSize", "fontWeight", "color", "textCase", "strokeColor",
    "strokeWidth", "shadow", "offsetY", "spokenColor", "spokenWeight",
    "keywordColor", "keywordWeight", "saidOpacity", "upcomingOpacity",
    "popSeconds",
)
PERFIL_OPCIONAL = ("tracking", "maxWidth", "fontFamily")


class ErroPlano(Exception):
    """Erro de validacao do plano (exit 2, mensagem clara)."""


def r3(valor):
    arredondado = round(float(valor), 3)
    return 0.0 if arredondado == 0 else arredondado


def eh_numero(valor):
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def normalizar(texto):
    return str(texto).strip().casefold().strip(BORDA_PONTUACAO)


# --------------------------------------------------------------------------
# Entradas
# --------------------------------------------------------------------------

def carregar_palavras(caminho):
    doc = json.loads(Path(caminho).read_text(encoding="utf-8"))
    if isinstance(doc, dict) and isinstance(doc.get("segments"), list):
        brutas = [p for seg in doc["segments"] if isinstance(seg, dict)
                  for p in seg.get("words", [])]
    elif isinstance(doc, dict) and isinstance(doc.get("words"), list):
        brutas = doc["words"]
    elif isinstance(doc, list):
        brutas = doc
    else:
        raise ErroPlano("words: JSON sem segments[].words[] (schema esperado: "
                        '{"segments": [{"words": [{"w", "s", "e"}]}]})')
    palavras = []
    vazias = 0
    for i, bruta in enumerate(brutas):
        if not isinstance(bruta, dict) or "w" not in bruta:
            raise ErroPlano(f"words[{i}]: item sem campo 'w': {bruta!r}")
        texto = str(bruta["w"]).strip()
        if "\n" in texto or "\r" in texto:
            raise ErroPlano(f"words[{i}]: palavra com quebra de linha: {bruta['w']!r}")
        if not texto:
            vazias += 1
            continue
        s, e = bruta.get("s"), bruta.get("e")
        com_tempo = eh_numero(s) and eh_numero(e) and float(e) > float(s)
        palavras.append({
            "idx": len(palavras),
            "w": texto,
            "s": float(s) if com_tempo else None,
            "e": float(e) if com_tempo else None,
            "clip": None,
            "fallback": False,
        })
    return palavras, vazias


def carregar_clips(caminho):
    doc = json.loads(Path(caminho).read_text(encoding="utf-8"))
    if isinstance(doc, dict) and isinstance(doc.get("clips"), list):
        brutos = doc["clips"]
    elif isinstance(doc, list):
        brutos = doc
    else:
        raise ErroPlano('clips: JSON esperado {"clips": [...]} ou lista de clips')
    clips = []
    for i, bruto in enumerate(brutos):
        if not isinstance(bruto, dict) or "id" not in bruto:
            raise ErroPlano(f"clips[{i}]: clip sem campo 'id': {bruto!r}")
        cid = str(bruto["id"])
        if not eh_numero(bruto.get("sourceStart")):
            raise ErroPlano(f"clip {cid}: sourceStart ausente ou nao numerico")
        if not eh_numero(bruto.get("start")):
            raise ErroPlano(f"clip {cid}: start (timeline) ausente ou nao numerico")
        speed = bruto.get("speed", 1.0)
        if not eh_numero(speed) or float(speed) <= 0:
            raise ErroPlano(f"clip {cid}: speed invalido: {speed!r} (ausente = 1.0)")
        inicio, dur_tl = float(bruto["start"]), None
        if eh_numero(bruto.get("end")):
            dur_tl = float(bruto["end"]) - inicio
        elif eh_numero(bruto.get("duration")):
            dur_tl = float(bruto["duration"])
        else:
            raise ErroPlano(f"clip {cid}: sem duration/end na timeline "
                            "(preciso derivar o sourceEnd)")
        if dur_tl <= 0:
            raise ErroPlano(f"clip {cid}: duration/end nao positivo na timeline")
        fonte_ini = float(bruto["sourceStart"])
        if eh_numero(bruto.get("sourceEnd")):
            fonte_fim = float(bruto["sourceEnd"])
        else:
            fonte_fim = fonte_ini + dur_tl * float(speed)
        if fonte_fim <= fonte_ini:
            raise ErroPlano(f"clip {cid}: sourceEnd <= sourceStart")
        clips.append({
            "id": cid, "sourceStart": fonte_ini, "sourceEnd": fonte_fim,
            "speed": float(speed), "start": inicio,
        })
    clips_ordenados = sorted(clips, key=lambda c: (c["start"], c["sourceStart"]))
    return clips_ordenados


def carregar_perfil(caminho):
    doc = json.loads(Path(caminho).read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ErroPlano("perfil: JSON esperado um objeto {chave: valor}")
    faltando = [k for k in PERFIL_OBRIGATORIO if k not in doc]
    if faltando:
        raise ErroPlano("perfil: chaves obrigatorias ausentes (valores vem de "
                        f"preferencias.md, nunca embutidos): {faltando}")
    perfil = {k: doc[k] for k in PERFIL_OBRIGATORIO}
    for k in PERFIL_OPCIONAL:
        if k in doc:
            perfil[k] = doc[k]
    extras = sorted(set(doc) - set(PERFIL_OBRIGATORIO) - set(PERFIL_OPCIONAL))
    return perfil, extras


# --------------------------------------------------------------------------
# Atribuicao palavra -> clip
# --------------------------------------------------------------------------

def atribuir(palavras, clips, ignorar_fora):
    """Retorna (por_clip: dict id-> [palavras], fora: [palavras])."""
    por_clip = {c["id"]: [] for c in clips}
    fora = []
    clip_de_idx = {}

    def registrar(palavra, clip):
        palavra["clip"] = clip["id"]
        clip_de_idx[palavra["idx"]] = clip
        por_clip[clip["id"]].append(palavra)

    # 1) Palavras COM tempo: contencao total no intervalo-fonte do clip.
    for p in palavras:
        if p["s"] is None:
            continue
        contidos, parciais = [], []
        for c in clips:
            sobrepoe = p["s"] < c["sourceEnd"] - EPS and p["e"] > c["sourceStart"] + EPS
            contido = p["s"] >= c["sourceStart"] - EPS and p["e"] <= c["sourceEnd"] + EPS
            if contido:
                contidos.append(c)
            elif sobrepoe:
                parciais.append(c)
        if len(contidos) > 1:
            ids = [c["id"] for c in contidos]
            raise ErroPlano(f"palavra {p['w']!r} (s={p['s']}, e={p['e']}) contida em "
                            f"{len(ids)} clips {ids}: duplicaria a palavra na legenda")
        if parciais:
            ids = [c["id"] for c in parciais]
            raise ErroPlano(f"palavra {p['w']!r} (s={p['s']}, e={p['e']}) cruza a "
                            f"fronteira do clip {ids}: comeca/termina fora do intervalo")
        if contidos:
            registrar(p, contidos[0])
        else:
            fora.append(p)

    # 2) Palavras SEM tempo: pelo vizinho com tempo no fluxo (mesma ordem do ASR).
    def clip_do_vizinho(pos, passo):
        j = pos + passo
        while 0 <= j < len(palavras):
            if palavras[j]["s"] is not None:
                return clip_de_idx.get(palavras[j]["idx"])  # None = vizinho fora de clips
            j += passo
        return "SEM_VIZINHO"

    for pos, p in enumerate(palavras):
        if p["s"] is not None:
            continue
        ant = clip_do_vizinho(pos, -1)
        prox = clip_do_vizinho(pos, +1)
        destino = None
        if ant == "SEM_VIZINHO" and prox not in (None, "SEM_VIZINHO"):
            destino = prox
        elif prox == "SEM_VIZINHO" and ant not in (None, "SEM_VIZINHO"):
            destino = ant
        elif ant is not None and ant == prox and ant != "SEM_VIZINHO":
            destino = ant
        elif ant == "SEM_VIZINHO" and prox == "SEM_VIZINHO" and len(clips) == 1:
            destino = clips[0]
        if destino is None:
            if ignorar_fora:
                fora.append(p)
                continue
            raise ErroPlano(f"palavra sem tempo {p['w']!r} (idx {p['idx']}) na fronteira "
                            "entre clips ou fora de qualquer clip: impossivel atribuir "
                            "sem adivinhar (fallback nao inventa clip)")
        registrar(p, destino)

    if fora and not ignorar_fora:
        amostra = ", ".join(
            f"{p['w']!r}" + (f" [{p['s']:.2f}s-{p['e']:.2f}s]" if p["s"] is not None else " (sem tempo)")
            for p in fora[:5])
        raise ErroPlano(f"{len(fora)} palavra(s) fora do intervalo de todos os clips "
                        f"(modo estrito): {amostra}. Recorte o words JSON para a uniao "
                        "dos intervalos dos clips ou declare --ignorar-fora")
    for lista in por_clip.values():
        lista.sort(key=lambda p: p["idx"])
    return por_clip, fora


# --------------------------------------------------------------------------
# Tempos: reais do ASR; fallback por caracteres declarado
# --------------------------------------------------------------------------

def resolver_tempos(palavras_clip, clip):
    """Preenche s_final/e_final/fallback (tempo-fonte) de cada palavra do clip."""
    for p in palavras_clip:
        p["s_final"] = p["s"]
        p["e_final"] = p["e"]
        p["fallback"] = p["s"] is None
    i = 0
    while i < len(palavras_clip):
        if palavras_clip[i]["s"] is not None:
            i += 1
            continue
        j = i
        while j < len(palavras_clip) and palavras_clip[j]["s"] is None:
            j += 1
        anterior = palavras_clip[i - 1] if i > 0 else None
        seguinte = palavras_clip[j] if j < len(palavras_clip) else None
        lo = anterior["e"] if anterior else clip["sourceStart"]
        hi = seguinte["s"] if seguinte else clip["sourceEnd"]
        if hi <= lo:
            raise ErroPlano(f"clip {clip['id']}: fallback sem intervalo entre ancoras "
                            f"({lo}..{hi}) p/ {[p['w'] for p in palavras_clip[i:j]]}")
        pesos = [max(1, len(p["w"])) for p in palavras_clip[i:j]]
        total = sum(pesos)
        cursor = lo
        for p, peso in zip(palavras_clip[i:j], pesos):
            span = (hi - lo) * peso / total
            p["s_final"], p["e_final"] = cursor, cursor + span
            cursor += span
        i = j


# --------------------------------------------------------------------------
# Blocos
# --------------------------------------------------------------------------

def montar_blocos(palavras_clip, clip, keywords_norm):
    blocos, atual = [], []

    def fechar():
        if atual:
            blocos.append(list(atual))
            atual.clear()

    for p in palavras_clip:
        eh_keyword = normalizar(p["w"]) in keywords_norm
        if atual and (len(atual) >= MAX_PALAVRAS_BLOCO or eh_keyword):
            fechar()
        atual.append({"palavra": p, "keyword": eh_keyword})
    fechar()

    saida = []
    for numero, itens in enumerate(blocos):
        primeira = itens[0]["palavra"]
        ultima = itens[-1]["palavra"]
        ultimo_do_clip = numero == len(blocos) - 1
        cortada = eh_frase_cortada(ultima["w"]) if ultimo_do_clip else False
        texto = " ".join(it["palavra"]["w"] for it in itens) + ("..." if cortada else "")
        palavras_saida, palavras_patch = [], []
        cursor = 0
        for pos, it in enumerate(itens):
            p = it["palavra"]
            rel_s = (p["s_final"] - primeira["s_final"]) / clip["speed"]
            rel_e = (p["e_final"] - primeira["s_final"]) / clip["speed"]
            palavras_saida.append({
                "w": p["w"],
                "start": r3(rel_s), "end": r3(rel_e),
                "keyword": it["keyword"],
                "tempo_fallback": p["fallback"],
            })
            ate = cursor + len(p["w"])
            if cortada and pos == len(itens) - 1:
                ate += 3  # reticencias entram no range da ultima palavra
            palavras_patch.append({
                "from": cursor, "to": ate,
                "start": r3(rel_s), "end": r3(rel_e),
                "keyword": it["keyword"],
            })
            cursor += len(p["w"]) + 1
        saida.append({
            "clip_id": clip["id"],
            "start": r3(clip["start"] + (primeira["s_final"] - clip["sourceStart"]) / clip["speed"]),
            "end": r3(clip["start"] + (ultima["e_final"] - clip["sourceStart"]) / clip["speed"]),
            "text": texto,
            "cortada": cortada,
            "palavras": palavras_saida,
            "_patch_words": palavras_patch,
        })
    return saida


def eh_frase_cortada(texto):
    nucleo = texto.strip().rstrip("\"'”’")
    if not nucleo:
        return False
    fim = nucleo[-1]
    return fim.isalnum() or fim in ",;:)"


# --------------------------------------------------------------------------
# Validacao do plano emitido
# --------------------------------------------------------------------------

def validar_plano(plano, total_atribuidas):
    erros = []
    blocos = plano["blocos"]
    total_palavras = sum(len(b["palavras"]) for b in blocos)
    if total_palavras != total_atribuidas:
        erros.append(f"cobertura: {total_palavras} palavras nos blocos x "
                     f"{total_atribuidas} atribuidas")
    for i, b in enumerate(blocos):
        if not 1 <= len(b["palavras"]) <= MAX_PALAVRAS_BLOCO:
            erros.append(f"bloco {i}: {len(b['palavras'])} palavras (esperado 1-3)")
        if "\n" in b["text"] or "\r" in b["text"]:
            erros.append(f"bloco {i}: texto com quebra de linha")
        if not b["start"] < b["end"]:
            erros.append(f"bloco {i}: start >= end ({b['start']} >= {b['end']})")
        for j, p in enumerate(b["palavras"]):
            if not p["start"] < p["end"]:
                erros.append(f"bloco {i} palavra {p['w']!r}: start >= end")
            if p["keyword"] and j != 0:
                erros.append(f"bloco {i}: keyword {p['w']!r} nao abre o bloco")
        if i > 0 and b["start"] < blocos[i - 1]["end"]:
            erros.append(f"blocos {i - 1} e {i} sobrepostos/fora de ordem na timeline "
                         f"({blocos[i - 1]['end']} > {b['start']})")
    caps = plano["captions_add"]["captions"]
    if [(c["start"], c["end"], c["text"]) for c in caps] != \
            [(b["start"], b["end"], b["text"]) for b in blocos]:
        erros.append("captions_add.captions diverge de blocos[]")
    if erros:
        raise ErroPlano("validacao do plano falhou: " + "; ".join(erros[:10]))


# --------------------------------------------------------------------------
# Montagem
# --------------------------------------------------------------------------

def word_looks(perfil):
    return {
        "spoken": {"color": perfil["spokenColor"], "fontWeight": perfil["spokenWeight"]},
        "said": {"opacity": perfil["saidOpacity"]},
        "upcoming": {"opacity": perfil["upcomingOpacity"]},
        "keyword": {"color": perfil["keywordColor"], "fontWeight": perfil["keywordWeight"]},
        "motion": {"kind": "pop", "seconds": perfil["popSeconds"]},
    }


def gerar(words_path, clips_path, keywords_txt, perfil_path, ignorar_fora):
    palavras, vazias = carregar_palavras(words_path)
    clips = carregar_clips(clips_path)
    perfil, extras = carregar_perfil(perfil_path)
    keywords = [k.strip() for k in keywords_txt.split(",") if k.strip()]
    keywords_norm = {normalizar(k) for k in keywords}

    por_clip, fora = atribuir(palavras, clips, ignorar_fora)

    blocos, resumo_clips, clips_sem_palavras = [], [], []
    fallback_total = 0
    for clip in clips:
        lista = por_clip[clip["id"]]
        if not lista:
            clips_sem_palavras.append(clip["id"])
            resumo_clips.append({"id": clip["id"], "palavras": 0, "blocos": 0})
            continue
        resolver_tempos(lista, clip)
        fallback_total += sum(1 for p in lista if p["fallback"])
        blocos_clip = montar_blocos(lista, clip, keywords_norm)
        blocos.extend(blocos_clip)
        resumo_clips.append({"id": clip["id"], "palavras": len(lista),
                             "blocos": len(blocos_clip)})

    looks = word_looks(perfil)
    for b in blocos:
        texto_patch = {
            "content": b["text"],
            "color": perfil["color"],
            "fontSize": perfil["fontSize"],
            "fontWeight": perfil["fontWeight"],
            "textCase": perfil["textCase"],
            "strokeColor": perfil["strokeColor"],
            "strokeWidth": perfil["strokeWidth"],
            "shadow": perfil["shadow"],
            "align": "center",
        }
        for opcional in PERFIL_OPCIONAL:
            if opcional in perfil:
                texto_patch[opcional] = perfil[opcional]
        texto_patch["wordLooks"] = looks
        texto_patch["words"] = b.pop("_patch_words")
        b["clip_update_patch"] = {"text": texto_patch}

    total_atribuidas = sum(len(v) for v in por_clip.values())
    plano = {
        "versao": 1,
        "fonte": {
            "words": str(words_path),
            "clips": str(clips_path),
            "palavras_entrada": len(palavras) + vazias,
        },
        "keywords": keywords,
        "perfil": perfil,
        "metadados": {
            "modo_fora": "ignorar-declarado" if ignorar_fora else "estrito",
            "palavras_atribuidas": total_atribuidas,
            "palavras_fora_de_todos_clips": len(fora),
            "fora_amostra": [{"w": p["w"], "s": p["s"], "e": p["e"]} for p in fora[:10]],
            "palavras_vazias_ignoradas": vazias,
            "fallback_caracteres": fallback_total,
            "clips": resumo_clips,
            "clips_sem_palavras": clips_sem_palavras,
            "perfil_chaves_extras_ignoradas": extras,
        },
        "captions_add": {
            "captions": [{"start": b["start"], "end": b["end"], "text": b["text"]}
                         for b in blocos],
            "offsetY": perfil["offsetY"],
            "style": {"wordLooks": looks},
        },
        "blocos": blocos,
        "total_blocos": len(blocos),
    }
    validar_plano(plano, total_atribuidas)
    return plano


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Gera plano de legendas em lote (dry-run) a partir de words JSON.")
    parser.add_argument("--words", required=True, help="words JSON (segments[].words[])")
    parser.add_argument("--clips", required=True, help="plano de clips JSON")
    parser.add_argument("--keywords", required=True,
                        help='keywords separadas por virgula ("" = nenhuma); keyword abre bloco')
    parser.add_argument("--perfil", required=True,
                        help="perfil JSON de estilo (valores de preferencias.md)")
    parser.add_argument("--ignorar-fora", action="store_true",
                        help="palavra fora de todos os clips: ignora e declara (padrao: erro)")
    parser.add_argument("--out", help="arquivo do plano (padrao: stdout)")
    args = parser.parse_args(argv)

    try:
        plano = gerar(args.words, args.clips, args.keywords, args.perfil,
                      args.ignorar_fora)
    except ErroPlano as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERRO: entrada invalida: {exc}", file=sys.stderr)
        return 2

    texto = json.dumps(plano, ensure_ascii=False, indent=2)
    if args.out:
        destino = Path(args.out)
        temporario = destino.with_name(destino.name + ".tmp")
        temporario.write_text(texto + "\n", encoding="utf-8")
        temporario.replace(destino)
    else:
        print(texto)
    return 0


if __name__ == "__main__":
    sys.exit(main())
