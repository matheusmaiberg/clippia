"""Pré-voo do clipe: lê o roteiro como um espectador FRIO (sem contexto) antes de renderizar, e acusa o que confunde.

Nasceu do caso C22 (Foreman x Ali): o corte mantinha "I was always an Ali fan" e cortava "he was the bad guy / Ali was the good guy";
o "him" de "by the time I had fought him" passava a apontar para o Ali, e o texto da tela dizia Foreman. Ninguém checou os pronomes.

Parte determinística (aqui, zero tokens): monta o ROTEIRO tocado (tempo final, quem fala, frase) e roda checagens:
  - pronome (he/him/she/they...) sem pessoa nomeada antes;
  - referente AMBÍGUO: duas ou mais pessoas nomeadas antes do pronome (a regra Ali x Foreman);
  - começa no meio da conversa (1ª fala conjunção/resposta sem pergunta do host);
  - o hook de tela cita pessoa que o roteiro nunca confirma;
  - palavrão, patrocínio, referência interna (lista curada em REFERENCIAS_INTERNAS).
A parte que exige leitura (o espectador frio entende SOBRE QUEM/O QUÊ é? falta contexto? o gancho se cumpre?) fica na skill
`clip-preflight`, que consome o preflight.md gerado aqui.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

from core.findings import BROLL_TRAVA  # fonte canônica (Fase 2); reexportado aqui

from . import people
from .timeline import Timeline, WORD_EDGE_EPS, clamp_src_to_segment, word_in_segment

PRONOUNS = {"he", "him", "his", "she", "her", "hers"}      # só singular: "they/them" referem grupos
PROFANITY = re.compile(r"\b(?:fuck\w*|shit\w*|bitch\w*|asshole|dick|pussy|nigg\w+)\b|\bBS\b", re.I)
SPONSOR = re.compile(r"promo code|fathead|doublecoverage\d+|use (?:our |the )?code|\bodds\b|sportsbook", re.I)
REFERENCIAS_INTERNAS = {          # trecho -> o que o espectador precisa saber para entender
    "rumble in the jungle": "luta Ali x Foreman (1974)", "thrilla": "luta Ali x Frazier", "the greatest": "apelido do Muhammad Ali",
}
OPENERS = re.compile(r"^(?:and|but|so|because|which|then|yeah|well|like|or)\b", re.I)
DEFAULT_SPEAKERS = {}


def speaker_at(cameras: list[list[float]], t: float, names: dict[float, str]) -> str:
    for a, b, *rest in cameras:
        if a - 1e-6 <= t <= b + 1e-6:
            return names.get(float(rest[0]), "?") if rest else "?"
    return "?"


def build_script(spec: dict, words: list[dict], tl: Timeline, names: dict[float, str] = DEFAULT_SPEAKERS) -> list[dict]:
    """Frases tocadas, na ordem de reprodução: [{t (s finais), speaker, text, words}]."""
    lines: list[dict] = []
    for a, b in tl.segments:
        ws = [w for w in words if word_in_segment(w, a, b)]
        cur: list[dict] = []
        for w in ws:
            cur.append(w)
            if w["w"].strip()[-1:] in ".?!":
                lines.append(_line(cur, spec, tl, names, a)); cur = []
        if cur:
            lines.append(_line(cur, spec, tl, names, a))
    return lines


def _line(ws: list[dict], spec: dict, tl: Timeline, names: dict[float, str], seg_start: float | None = None) -> dict:
    src = ws[0]["s"] if seg_start is None else clamp_src_to_segment(ws[0]["s"], seg_start)   # jitter antes do corte -> t = início do trecho
    t = tl.to_final(src)
    t = 0.0 if t is None else t
    return {"t": round(t, 1), "speaker": speaker_at(spec.get("cameras", []), src, names),
            "text": " ".join(w["w"].strip() for w in ws), "words": ws}


def findings(script: list[dict], overlay: list[str], registry: dict[str, dict], window_s: float = 12.0, policy=None, moment_referents: list[str] | None = None, pronoun_referents: dict[str, list[str]] | None = None) -> list[dict]:
    """Achados: [{nivel: 'ERRO'|'AVISO', codigo, t, msg}]. ERRO = não renderizar sem decisão humana.

    Args:
        moment_referents: Lista de person_ids que estão no momento (do episode_map referents).
                          Se fornecido, usa para desambiguar pronomes em vez de speaker_track.
        pronoun_referents: {pronome -> [person_ids]} da ficha do momento, por pronome exato.
                          Consultado também quando ninguém foi nomeado antes (distinct==0):
                          candidato ÚNICO resolve; vários = referente_ambiguo (ERRO).
    """
    out: list[dict] = []
    named: list[tuple[float, str]] = [(0.0, pid) for pid, _ in people.overlay_mentions(overlay, registry)]
    from .scorecard import guest_names
    gnames = guest_names(policy)
    if any(g in " ".join(people.tok(" ".join(overlay))) for g in gnames):
        named.append((0.0, "convidado"))
    overlay_pids = {pid for _, pid in named}        # só texto de tela (t=0), ninguém falado ainda
    # Primeiro nome único: token == 1º token de algum nome composto, mapeando para UMA só pessoa
    # (ex.: "Peter"/"George" falados sozinhos contam como nomeação; dois "Paulo" no registro, não).
    # Honorífico NÃO é primeiro nome ("Mr. Rob's" não pode nomear o 'mr. zach' do registro).
    _honorificos = {"mr", "mrs", "ms", "miss", "dr", "doctor", "coach", "the", "st", "sir"}
    first_names: dict[str, set[str]] = {}
    for pid, p in registry.items():
        for n in p.get("nomes", []):
            nt = people.tok(n)
            if len(nt) > 1 and nt[0] not in _honorificos:
                first_names.setdefault(nt[0], set()).add(pid)
    pron_seen = False
    for ln in script:
        toks = people.tok(ln["text"])
        # nomeações dentro da própria frase valem a partir do ponto em que aparecem
        line_named: list[tuple[int, int, str]] = []
        for pid, p in registry.items():
            for n in p["nomes"]:
                nt = people.tok(n)
                for k in range(len(toks) - len(nt) + 1):
                    if nt and toks[k:k + len(nt)] == nt:
                        line_named.append((k, k + len(nt), pid))
                        if pid not in {x for _, x in named}:
                            named.append((ln["t"], pid))
        for k, tk in enumerate(toks):
            pids = first_names.get(tk)
            if pids and len(pids) == 1:
                pid = next(iter(pids))
                if (k, k + 1, pid) not in line_named:
                    line_named.append((k, k + 1, pid))
                if pid not in {x for _, x in named}:
                    named.append((ln["t"], pid))
        if any(g in " ".join(toks) for g in gnames) and "convidado" not in {x for _, x in named}:
            named.append((ln["t"], "convidado"))
        distinct = {pid for t, pid in named if t <= ln["t"] + 0.01}
        # "I haven't spoken to Joshua, but he..." tem o antecedente na própria frase: não é ambíguo.
        pron_idx = next((k for k, t in enumerate(toks) if t in PRONOUNS), None)
        explicit = {pid for _, end, pid in line_named if pron_idx is not None and end <= pron_idx}
        if len({pid for _, _, pid in line_named}) == 1 and explicit:
            distinct = explicit
        has_pron = [t for t in toks if t in PRONOUNS]
        if has_pron and (ln["t"] <= window_s or len(distinct) >= 2):
            pron = has_pron[0]
            if not pron_seen and pronoun_referents is not None and pron in pronoun_referents:
                # Ficha com ESTE pronome manda: único resolve, vários = ambíguo, nenhum+sem nome falado = ERRO.
                uniq = sorted(set(pronoun_referents[pron]))
                if len(uniq) == 1:
                    distinct = set(uniq)
                elif len(uniq) > 1:
                    out.append({"nivel": "ERRO", "codigo": "referente_ambiguo", "t": ln["t"],
                                "msg": f"«{ln['text'][:70]}»: '{pron}' pode ser {' ou '.join(uniq)} (ficha do momento para este pronome)"})
                elif not distinct:
                    out.append({"nivel": "ERRO", "codigo": "pronome_sem_referente", "t": ln["t"],
                                "msg": f"«{ln['text'][:70]}»: '{pron}' sem nenhuma pessoa nomeada antes (fala nem texto de tela)"})
            elif not pron_seen and pronoun_referents is not None and distinct and distinct <= overlay_pids and not explicit:
                # Ficha presente mas SEM este pronome e só o overlay nomeia alguém: o texto de tela
                # sozinho não resolve (modo de falha C22: tela diz um, "he" é outro nome falado ao redor).
                out.append({"nivel": "ERRO", "codigo": "pronome_sem_referente", "t": ln["t"],
                            "msg": f"«{ln['text'][:70]}»: '{pron}' só tem nome no texto de tela ({' ou '.join(sorted(distinct))}) e a ficha do momento não tem este pronome: ouça o trecho"})
            elif not distinct and not pron_seen:
                # distinct==0: consulta a ficha do momento TAMBÉM aqui (antes nunca consultava).
                # Por pronome exato quando há mapa; senão a lista geral. Candidato único resolve;
                # vários = referente_ambiguo; nenhum = pronome_sem_referente (ERRO, sem afrouxar).
                cands = list((pronoun_referents or {}).get(has_pron[0], [])) if pronoun_referents else list(moment_referents or [])
                uniq = sorted(set(cands))
                if len(uniq) == 1:
                    distinct = set(uniq)
                elif len(uniq) > 1:
                    out.append({"nivel": "ERRO", "codigo": "referente_ambiguo", "t": ln["t"],
                                "msg": f"«{ln['text'][:70]}»: '{has_pron[0]}' pode ser {' ou '.join(uniq)} (ficha do momento, ninguém nomeado antes)"})
                else:
                    out.append({"nivel": "ERRO", "codigo": "pronome_sem_referente", "t": ln["t"],
                                "msg": f"«{ln['text'][:70]}»: '{has_pron[0]}' sem nenhuma pessoa nomeada antes (fala nem texto de tela)"})
            elif len(distinct) >= 2:
                # Desambiguação usando moment_referents (do episode_map) se disponível
                # Se não, tenta usar speaker (compatibilidade com campanhas que têm cameras.json)
                speaker = ln.get("speaker", "?")
                if moment_referents:
                    # moment_referents = person_ids mencionados no momento
                    # Se há 1 referente -> pronome se refere a ele
                    # Se múltiplos -> filtra para os referentes do momento
                    referents_set = set(moment_referents)
                    # Intersecta com distinct (pessoas já nomeadas antes do pronome)
                    candidates = distinct & referents_set
                    if not candidates:
                        candidates = referents_set
                    # SEMPRE atualiza distinct para os candidatos filtrados
                    # (antes só atualizava quando len(candidates) == 1)
                    distinct = candidates
                    # Se ainda há múltiplos e o falante está entre eles, remove o falante (não se refere a si mesmo em 3a pessoa)
                    if len(distinct) >= 2 and speaker != "?" and speaker in distinct and has_pron[0] in {"he", "him", "his"}:
                        distinct = distinct - {speaker}
                    if len(distinct) >= 2:
                        out.append({"nivel": "ERRO", "codigo": "referente_ambiguo", "t": ln["t"],
                                    "msg": f"«{ln['text'][:70]}»: '{has_pron[0]}' pode ser {' ou '.join(sorted(distinct))}"})
                else:
                    # Fallback: usa speaker_track (compatibilidade)
                    if speaker != "?" and speaker in distinct and has_pron[0] in {"he", "him", "his"}:
                        distinct_filtered = distinct - {speaker}
                        if len(distinct_filtered) == 1:
                            distinct = distinct_filtered
                    if len(distinct) >= 2:
                        out.append({"nivel": "ERRO", "codigo": "referente_ambiguo", "t": ln["t"],
                                    "msg": f"«{ln['text'][:70]}»: '{has_pron[0]}' pode ser {' ou '.join(sorted(distinct))}"})
        pron_seen = pron_seen or bool(has_pron)
        if PROFANITY.search(ln["text"]):
            out.append({"nivel": "AVISO", "codigo": "palavrao", "t": ln["t"], "msg": f"palavrão na legenda: «{ln['text'][:60]}»"})
        if SPONSOR.search(ln["text"]):
            out.append({"nivel": "ERRO", "codigo": "patrocinio", "t": ln["t"], "msg": f"leitura de patrocinador: «{ln['text'][:60]}»"})
        for k, why in REFERENCIAS_INTERNAS.items():
            if k in ln["text"].lower():
                out.append({"nivel": "AVISO", "codigo": "referencia_interna", "t": ln["t"], "msg": f"exige conhecer: {why}"})
    spoken = [ln for ln in script if ln["speaker"] != "?"]
    first_non_hook = script[1] if len(script) > 1 else None
    if first_non_hook and OPENERS.match(first_non_hook["text"]):
        out.append({"nivel": "AVISO", "codigo": "comeca_no_meio", "t": first_non_hook["t"],
                    "msg": f"a fala depois do gancho começa no meio da conversa: «{first_non_hook['text'][:60]}»"})
    said = {pid for _, pid in named}
    for pid, _ in people.overlay_mentions(overlay, registry):
        txt = " ".join(ln["text"] for ln in script).lower()
        if not any(n in txt for n in registry[pid]["nomes"]):
            out.append({"nivel": "AVISO", "codigo": "tela_cita_quem_ninguem_fala", "t": 0.0,
                        "msg": f"o texto de tela cita {pid}, mas o roteiro falado nunca diz o nome"})
    return out


def crop_window(recipe: dict, cx: float) -> tuple[float, float, float, float]:
    """Janela da ORIGEM que aparece no vídeo, normalizada 0..1 (x0, y0, x1, y1), no maior zoom-out possível (conservador).
    standard: recorte 9:16 de altura cheia. split: janela 900 x 800 da origem acima da cintura (escala 1,2, âncora y)."""
    cv, ly = recipe["canvas"], recipe.get("layout", {"type": "standard"})
    sw, sh = cv["source_w"], ly.get("src_h", 1080)
    if ly["type"] in ("split", "split-video", "split-cards", "split-stage"):
        w, h = cv["w"] / ly["scale"], ly["video_h"] / ly["scale"]
        y0 = min(max(ly["anchor_y_src"] - h / 2, 0), sh - h)
    else:
        w, h, y0 = sh * cv["w"] / cv["h"], sh, 0.0
    x0 = min(max(cx - w / 2, 0), sw - w)
    return x0 / sw, y0 / sh, (x0 + w) / sw, (y0 + h) / sh


def logo_findings(spec: dict, tl: Timeline, recipe: dict, cam_cfg: dict) -> list[dict]:
    """Regra 12 (só o logo da campanha): cruza a janela visível de cada tomada com as caixas de logo da câmera (cameras.json)."""
    out: list[dict] = []
    by_cx = {float(v["cx"]): (k, v) for k, v in cam_cfg.items() if v.get("kind") != "ad"}
    for a, b, *rest in spec.get("cameras", []):
        cx = rest[0] if rest else None
        cid, cfg = by_cx.get(float(cx), (None, None)) if cx is not None else (None, None)
        if not cfg:
            continue
        x0, y0, x1, y1 = crop_window(recipe, float(cx))
        for lg in cfg.get("logo_boxes", []):
            bx0, by0, bx1, by1 = lg["box"]
            if x0 < bx1 and bx0 < x1 and y0 < by1 and by0 < y1:
                ta, tb = tl.to_final(a), tl.to_final(b)
                if ta is None or tb is None:
                    continue
                out.append({"nivel": "ERRO", "codigo": "logo_no_quadro", "t": ta,
                            "msg": f"{lg['nome']} aparece no quadro ({cid}, {ta:.1f}-{tb:.1f}s) com a receita {recipe['name']}: regra 12"})
    return out


def photo_findings(photos: list[dict], plan_warnings: list[str]) -> list[dict]:
    out = [{"nivel": "AVISO", "codigo": "foto_split", "t": 0.0, "msg": w} for w in plan_warnings]
    if not photos:
        out.append({"nivel": "ERRO", "codigo": "split_sem_foto", "t": 0.0, "msg": "o split precisa de foto: nenhuma foto liberada para este clipe"})
    for p in photos:
        if p.get("person") == "generica":
            out.append({"nivel": "AVISO", "codigo": "foto_generica", "t": p["start"], "msg": "foto genérica de boxe, sem relação direta com o trecho"})
        if p.get("end", 0) - p.get("start", 0) > 12:
            out.append({"nivel": "AVISO", "codigo": "foto_parada_demais", "t": p["start"], "msg": f"a mesma foto fica {p['end'] - p['start']:.0f}s na tela"})
    return out


def video_findings(vclips: list[dict], vsrc: dict, ly: dict) -> list[dict]:
    """Metade de baixo em VÍDEO de terceiros (split-video). ERRO: nenhum trecho; começa sem vídeo; recorte encosta numa caixa de logo da fonte
    (regra 12); trecho marcado como imagem negativa (regra 9). AVISO: direitos de terceiros, trecho curto/longo, sem evidência, regra 9 não
    revisada, ampliação grande."""
    out: list[dict] = []
    if not vclips:
        return [{"nivel": "ERRO", "codigo": "split_sem_video", "t": 0.0, "msg": "o split-video precisa de ao menos um trecho de vídeo (split_videos)"}]
    if vsrc.get("rights", "") not in ("own", "licensed"):
        out.append({"nivel": "AVISO", "codigo": "video_terceiros", "t": 0.0,
                    "msg": f"vídeo de terceiros ({vsrc.get('credit') or 'sem crédito'}): sem licença; risco de Content ID/bloqueio. Testar em uma plataforma antes de levar às outras"})
    if vclips[0]["start"] > 0.01:
        out.append({"nivel": "ERRO", "codigo": "split_comeca_sem_video", "t": 0.0, "msg": "a metade de baixo precisa ter vídeo desde 0 s"})
    for v in vclips:
        t0, dur = v["start"], v["end"] - v["start"]
        cw, ch, x0, y0 = v["crop"]
        for lg in vsrc.get("logo_boxes", []):
            bx0, by0, bx1, by1 = lg["box"]
            if x0 < bx1 and bx0 < x0 + cw and y0 < by1 and by0 < y0 + ch:
                out.append({"nivel": "ERRO", "codigo": "video_logo_no_crop", "t": t0,
                            "msg": f"o recorte {v['crop']} (fonte {v['src_start']:.1f}s) inclui {lg['nome']}: regra 12 (só o logo da campanha)"})
        if dur < ly["min_clip_s"]:
            out.append({"nivel": "AVISO", "codigo": "video_curto", "t": t0, "msg": f"trecho de {dur:.1f}s (< {ly['min_clip_s']}s): troca rápida demais"})
        if dur > ly["max_clip_s"]:
            out.append({"nivel": "AVISO", "codigo": "video_longo", "t": t0, "msg": f"trecho de {dur:.1f}s (> {ly['max_clip_s']}s): imagem parada demais"})
        if not v.get("evidence"):
            out.append({"nivel": "AVISO", "codigo": "video_sem_evidencia", "t": t0, "msg": f"trecho {v['src_start']:.1f}s sem 'evidence': por que ele prova a fala?"})
        if v.get("r9") == "negativo":
            out.append({"nivel": "ERRO", "codigo": "imagem_negativa", "t": t0, "msg": f"trecho {v['src_start']:.1f}s marcado como imagem negativa do convidado (regra 9)"})
        elif v.get("r9") != "ok":
            out.append({"nivel": "AVISO", "codigo": "video_r9_nao_revisado", "t": t0, "msg": f"trecho {v['src_start']:.1f}s sem r9='ok': revise os quadros (convidado apanhando/caído?)"})
        if v.get("upscale", 1) > ly["max_upscale"]:
            out.append({"nivel": "AVISO", "codigo": "video_ampliado", "t": t0, "msg": f"recorte ampliado {v['upscale']:.1f}x (> {ly['max_upscale']}x): imagem macia"})
    return out


def hook_findings(ws_final: list[dict], screen_text: list[str], registry: dict[str, dict], policy=None) -> list[dict]:
    """Gancho dos 3 s iniciais (fala + texto de tela/cartão 1). Só AVISO: não há dado de views que justifique bloquear.
    gancho_fraco: nenhum traço (número, extremo, conflito, citação, pergunta, sujeito) ou abre com marcador de setup.
    gancho_sem_sujeito: nem a fala nem a tela nomeiam de quem/do quê é o vídeo.
    `policy` (CampaignPolicy): os nomes de `falantes` contam como sujeito, igual ao scorecard/render."""
    from . import scorecard
    text = scorecard.hook_text(ws_final)
    feats = scorecard.hook_features(text + " " + " ".join(screen_text[:2]), screen_text, registry, policy=policy)
    out = []
    core = [f for f in feats if not f.startswith("sujeito")]
    if not core or scorecard.SETUP_OPENERS.match(text.strip()):
        out.append({"nivel": "AVISO", "codigo": "gancho_fraco", "t": 0.0,
                    "msg": f"os 3 s iniciais «{text[:70]}» têm traços {feats or 'nenhum'}" + (" e abrem com marcador de setup" if scorecard.SETUP_OPENERS.match(text.strip()) else "")})
    if "sujeito_falado" not in feats and "sujeito_tela" not in feats:
        out.append({"nivel": "AVISO", "codigo": "gancho_sem_sujeito", "t": 0.0, "msg": "nem a fala nem o texto de tela dos 3 s iniciais dizem de QUEM é o vídeo"})
    return out


def cards_markdown(cards: list[dict]) -> str:
    rows = "\n".join(f"- {c['start']:.1f}-{c['end']:.1f}s · {c['kind']} · {c.get('eyebrow', '')} | {c.get('title') or (str(c.get('from')) + '→' + str(c.get('to')))}" for c in cards)
    return "\n## Cartões da metade de baixo (split-cards)\n" + (rows or "- nenhum") + "\n"


CATEGORIAS_ESTRUTURAL = ("schema", "camera_refs_faltantes", "sem_janela_camera", "id_invalido", "fases_invalidas")


def categoria(codigo: str) -> str:
    """Categoria do achado para o relatório (metadado; NÃO muda severidade nem trava):
    estrutural (schema/estado/câmera-de-render), material_pendente (broll) ou factual (o resto:
    titulo_sem_lastro, pronomes, emendas, sentido do corte)."""
    if codigo.startswith("broll_") or codigo in ("foto_split",):
        return "material_pendente"
    if codigo.startswith(CATEGORIAS_ESTRUTURAL):
        return "estrutural"
    return "factual"


def parts_map_markdown(spec: dict, silences: list[dict] | None = None) -> str:
    """Resumo do `parts_map` no preflight.md: trecho de origem/unidades -> faixa na ordem final.
    `silences` (opcional): silêncios ainda embutidos nos trechos, por faixa FINAL — cortar pela faixa final, sem adivinhar segundos brutos."""
    pm = spec.get("parts_map") or {}
    segs = pm.get("segments") or []
    if not segs:
        return ""
    rows = []
    for s in segs:
        unis = s.get("unidades") or []
        rotulo_unis = f"{unis[0]}..{unis[-1]} ({len(unis)})" if unis else "(sem unidade)"
        rows.append(f"- trecho {s.get('ordem', '?') + 1}: origem {s['origem_s'][0]:.1f}-{s['origem_s'][1]:.1f}s -> final {s['final_s'][0]:.1f}-{s['final_s'][1]:.1f}s · unidades {rotulo_unis}")
        for g in (silences or []):
            if g.get("trecho") == s.get("ordem"):
                rows.append(
                    f"  - gap_palavra (word timestamps, diagnóstico): final {g['final_s'][0]:.1f}-{g['final_s'][1]:.1f}s "
                    f"(origem {g['de']:.1f}-{g['ate']:.1f}s, ~{g['dur_s']:.1f}s)"
                )
    for p in pm.get("partes") or []:
        rows.append(f"- parte {p.get('role') or '?'} ({p.get('u_start')}..{p.get('u_end')}): final {p['final_s'][0]:.1f}-{p['final_s'][1]:.1f}s")
    return "\n## Mapa de trechos (parts_map: origem -> ordem final; truncar pela FAIXA FINAL/unidade)\n" + "\n".join(rows) + "\n"


def _fmt_origem(r: dict) -> str:
    oi, of = r.get("origem_inicio"), r.get("origem_fim")
    if not oi and not of:
        return "origem=indisponivel (report legado sem origem por borda)"
    if oi == of:
        return f"origem={oi}"
    return f"origem_inicio={oi or '?'} origem_fim={of or '?'}"


def dead_air_markdown(dead_air: dict | None) -> str:
    """Secao dead-air: gap_palavra (diagnostico por palavra) + corte_aplicado (com origem snap/margem)."""
    da = dead_air or {}
    enabled = bool(da.get("enabled"))
    gaps = list(da.get("gap_palavra") or [])
    cuts = list(da.get("corte_aplicado") or [])
    indisponivel = bool(da.get("gap_palavra_indisponivel"))
    if not enabled and not gaps and not cuts and not indisponivel:
        return ""
    min_gap_s = float(da.get("min_gap_s", 0.45))
    keep_s = float(da.get("keep_s", 0.25))
    rows = [f"- config: enabled={str(enabled).lower()} min_gap_s={min_gap_s:g}s keep_s={keep_s:g}s"]
    if gaps:
        rows.append("- gap_palavra (word timestamps, diagnostico; gaps detectados por palavra):")
        for g in gaps:
            fs = g.get("final_s")
            fin = (f"final {fs[0]:.1f}-{fs[1]:.1f}s " if fs and len(fs) == 2 and abs(float(fs[1]) - float(fs[0])) >= 0.05 else "")
            rows.append(
                f"  - {fin}(origem {float(g['de']):.2f}-{float(g['ate']):.2f}s, ~{float(g.get('dur_s', 0.0)):.2f}s)")
    elif indisponivel:
        rows.append("- gap_palavra (word timestamps, diagnostico): indisponivel (report legado sem gap_* e sem segments_origem para reconstruir)")
    else:
        rows.append("- gap_palavra (word timestamps, diagnostico): nenhum gap acima do limiar")
    if cuts:
        rows.append("- corte_aplicado (efetivo; origem por borda: snap | margem_palavra | borda_segmento):")
        for r in cuts:
            fs = r.get("final_s")
            fin = (f"final {fs[0]:.1f}-{fs[1]:.1f}s " if fs and len(fs) == 2 and abs(float(fs[1]) - float(fs[0])) >= 0.05 else "")
            gap = ""
            if "gap_de" in r and "gap_ate" in r:
                gfs = r.get("gap_final_s")
                gfin = (f"final {gfs[0]:.1f}-{gfs[1]:.1f}s " if gfs and len(gfs) == 2 and abs(float(gfs[1]) - float(gfs[0])) >= 0.05 else "")
                gap = f" | gap_palavra {gfin}(origem {float(r['gap_de']):.2f}-{float(r['gap_ate']):.2f}s, ~{float(r.get('gap_dur_s', 0.0)):.2f}s)"
            rows.append(
                f"  - {fin}(origem {float(r['de']):.2f}-{float(r['ate']):.2f}s, removido ~{float(r.get('removido_s', 0.0)):.2f}s, {_fmt_origem(r)}){gap}")
    elif enabled:
        rows.append("- corte_aplicado: nenhum (dead_air habilitado, mas nenhum gap cortado)")
    else:
        rows.append("- corte_aplicado: n/a (dead_air desabilitado; nada cortado)")
    return "\n## Dead-air (silencios/pausas)\n" + "\n".join(rows) + "\n"


def to_markdown(spec: dict, script: list[dict], fs: list[dict], pops: list[dict], final_dur: float, photos: list[dict] | None = None,
                changes: list[dict] | None = None, vclips: list[dict] | None = None, cards: list[dict] | None = None, regras: str = "",
                nao_verificado: list[str] | None = None, silences: list[dict] | None = None, dead_air: dict | None = None) -> str:
    script = script or []
    fs = fs or []
    pops = pops or []
    changes = changes or []
    rows = "\n".join(f"| {l['t']:>5.1f} | {l['speaker']} | {l['text']} |" for l in script)
    fl = "\n".join(f"- **{f['nivel']}** `{f['codigo']}`" + (f" [{f['categoria']}]" if f.get("categoria") else "") + f" ({f['t']:.1f}s): {f['msg']}" for f in fs) or "- nenhum achado determinístico"
    dam = dead_air_markdown(dead_air)
    pmap = parts_map_markdown(spec, None if dam else silences)
    pp = "\n".join(f"- {p.get('said', '?')} -> {Path(p['file']).name} em {p['at']:.1f}s" for p in pops) or "- nenhum"
    ch = ""
    ch = ""
    if changes:
        ch = "\n## Frases alteradas pelo corte (origem -> tocado): ler antes de aprovar\n" + "\n".join(
            f"- `{c['uid']}` «{c['origem'][:110]}» -> «{c['tocado'][:110]}»" + (f"  **perdeu {c['perdeu_protegida']}**" if c["perdeu_protegida"] else "") for c in changes) + "\n"
    ph = ""
    if photos is not None:
        ph = "\n## Fotos da metade de baixo (split)\n" + ("\n".join(
            f"- {p['start']:.1f}-{p['end']:.1f}s · {p.get('person', '?')} ({p.get('why', 'manual')}) · {Path(p['file']).name}" for p in photos) or "- nenhuma") + "\n"
    if vclips is not None:
        ph += "\n## Vídeos da metade de baixo (split-video)\n" + ("\n".join(
            f"- {v['start']:.1f}-{v['end']:.1f}s · fonte {v['src_start']:.1f}-{v['src_end']:.1f}s · {v.get('subject', '?')} · r9={v.get('r9') or '?'} · {v.get('evidence', '')[:100]}"
            for v in vclips) or "- nenhum") + "\n"
    if cards is not None:
        ph += cards_markdown(cards)
    nv = ("\n## Não verificado:\n" + "\n".join(f"- {x}" for x in nao_verificado) + "\n") if nao_verificado else ""
    reg = ("\n## Regras da campanha\n\n" + regras.strip() + "\n") if regras and regras.strip() else ""
    return f"""# Pré-voo · {spec.get('id', '')} {spec.get('nome', '')}

Duração final {final_dur:.1f} s · texto na tela: {' / '.join(spec.get('hook', [])) or '(nenhum)'} · título: {spec.get('title', '')}

{reg}
## Roteiro como o espectador vê (ordem de reprodução)
| t (s) | quem | fala |
|---|---|---|
{rows}

## Fotos que deslizam
{pp}
{ph}{ch}{pmap}{dam}
## Achados determinísticos
{fl}
{nv}
## Para a revisão com a skill `clip-preflight`
Responda, lendo SÓ o roteiro acima (como alguém que nunca viu o podcast): 1) Sobre quem/o quê é o vídeo, em uma frase? 2) Cada
"he/him/they" aponta para quem? 3) O que o espectador precisa saber de fora? 4) O gancho se cumpre no final? 5) Algum trecho faz o
convidado ou o podcast parecer mal? Se qualquer resposta for incerta, o corte precisa mudar (cortar, trazer o contexto ou nomear).

Checklist promessa/1s (operacional): (A) entendi em 3s sobre quem/o quê é? (B) a promessa do 1s é concreta e se cumpre no payoff? (C) falta contexto para espectador frio? Se B/C falhar, não promover ao lote (vai para reserva).
"""


# ---------------------------------------------------------------- guardas de sentido e de emenda (corte dentro da frase)
from collections import Counter  # noqa: E402

PROTECTED = {"not", "never", "no", "nah", "but", "although", "though", "if", "unless", "thought", "think", "guess", "felt",
             "said", "only", "except", "nobody", "nothing", "without", "maybe", "probably"}
ORPHAN = re.compile(r"^(?:excuse me|i mean|sorry|anyway|like i said|as i said)\b", re.I)


def is_protected(tok: str) -> bool:
    return tok in PROTECTED or tok.endswith("n't") or any(ch.isdigit() for ch in tok)


def played_words(words: list[dict], segs: list[tuple[float, float]]) -> set[int]:
    got = set()
    for a, b in segs:
        for k, w in enumerate(words):
            if word_in_segment(w, a, b):
                got.add(k)
    return got


def sentence_changes(words: list[dict], idx, segs: list[tuple[float, float]]) -> tuple[list[dict], list[dict]]:
    """Frases (unidades) tocadas só em parte: -> (achados, tabela origem -> tocado). Ressalva/negação/número/condição que SAI é ERRO."""
    played = played_words(words, segs)
    fs, rows = [], []
    for u in idx.units:
        ids = range(u.w0, u.w1 + 1)
        got = [k for k in ids if k in played]
        if not got or len(got) == len(ids):
            continue
        if sum(words[k]["e"] - words[k]["s"] for k in got) < 0.15:        # sobra de palavra na borda (tempo do Whisper), não é frase tocada
            continue
        orig_p = Counter(t for k in ids for t in people.tok(words[k]["w"]) if is_protected(t))
        play_p = Counter(t for k in got for t in people.tok(words[k]["w"]) if is_protected(t))
        lost = orig_p - play_p
        orig_txt = " ".join(words[k]["w"].strip() for k in ids)
        play_txt = " ".join(words[k]["w"].strip() for k in got)
        rows.append({"uid": u.uid, "origem": orig_txt, "tocado": play_txt, "perdeu_protegida": sorted(lost.elements())})
        if lost:
            fs.append({"nivel": "ERRO", "codigo": "ressalva_cortada", "t": 0.0,
                       "msg": f"{u.uid}: o corte tira {sorted(lost.elements())} de «{orig_txt[:80]}» (fica «{play_txt[:60]}»): pode mudar o sentido"})
    return fs, rows


def seam_findings(levels: list[dict], thr_db: float, segs: list[tuple[float, float]] | None = None, words: list[dict] | None = None,
                  aligned: bool = False) -> list[dict]:
    """Emenda em fala. Com palavras alinhadas (±20 ms), corte EXATAMENTE em fronteira de palavra sem pausa é só AVISO ('emenda_sem_pausa': fala
    contínua emendada; confira de ouvido); corte no meio de palavra continua sendo ERRO."""
    out = []
    seams = [(a[1], b[0]) for a, b in zip(segs or [], (segs or [])[1:]) if abs(a[1] - b[0]) >= 0.03]
    for lv in levels:
        worst = min(lv["fim_db"], lv["inicio_db"])          # emenda ruim = fala DOS DOIS lados; um lado em silêncio já é junção limpa
        if worst <= thr_db:
            continue
        at_boundary = False
        if aligned and words and lv["emenda"] < len(seams):
            end_t, start_t = seams[lv["emenda"]]
            at_boundary = any(abs(w["e"] - end_t) <= 0.03 for w in words) and any(abs(w["s"] - start_t) <= 0.03 for w in words)
        if at_boundary:
            out.append({"nivel": "AVISO", "codigo": "emenda_sem_pausa", "t": 0.0,
                        "msg": f"emenda {lv['emenda'] + 1}: fala contínua emendada em fronteira de palavra ({lv['fim_db']:.0f}/{lv['inicio_db']:.0f} dB): confira de ouvido"})
        else:
            sug = ""
            if aligned and words and lv["emenda"] < len(seams):
                end_t, start_t = seams[lv["emenda"]]
                antes = next((w["w"].strip() for w in reversed(words) if w["e"] <= end_t + 0.03), "")
                depois = next((w["w"].strip() for w in words if w["s"] >= start_t - 0.03), "")
                if antes and depois:
                    sug = (f" — sugestão: junte os trechos dessa emenda ou mova o corte para a pausa "
                           f"entre «{antes}» e «{depois}» (`clippia seams` mostra os vales; "
                           f"juntar = fundir os trechos no spec)")
            out.append({"nivel": "ERRO" if worst > thr_db + 15 else "AVISO", "codigo": "emenda_em_fala", "t": 0.0,
                        "msg": f"emenda {lv['emenda'] + 1}: energia {lv['fim_db']:.0f}/{lv['inicio_db']:.0f} dB (limite {thr_db:.0f}): corte em cima de fala{sug}"})
    return out


def _played_seconds(w: dict, segs: list[tuple[float, float]]) -> float:
    """Tempo da palavra que realmente toca (interseção com os trechos), em segundos de origem."""
    return sum(max(0.0, min(w["e"], b) - max(w["s"], a)) for a, b in segs)


def _cut_at_seam(w: dict, a_end: float, b_start: float) -> bool:
    """A palavra atravessa a borda que ela encosta além da tolerância: fim passa do corte ou começo vem antes dele."""
    near_end = abs(w["e"] - a_end) < 0.25
    near_start = abs(w["s"] - b_start) < 0.25
    return (near_end and w["e"] > a_end + WORD_EDGE_EPS) or (near_start and w["s"] < b_start - WORD_EDGE_EPS)


def structural_findings(script: list[dict], segs: list[tuple[float, float]], words: list[dict], final_dur: float) -> list[dict]:
    out = []
    seg_starts = [a for a, _ in segs[1:]]
    for ln in script:
        if ln["words"] and any(abs(ln["words"][0]["s"] - a) < 0.3 for a in seg_starts) and ORPHAN.match(ln["text"]):
            out.append({"nivel": "AVISO", "codigo": "marcador_orfao", "t": ln["t"], "msg": f"«{ln['text'][:50]}» abre um trecho emendado: o que ele corrige foi cortado"})
    seams = [(a, b) for (_, a), (b, _) in zip(segs, segs[1:]) if abs(a - b) >= 0.03]
    for (a_end, b_start) in seams:
        near = [w for w in words if abs(w["e"] - a_end) < 0.25 or abs(w["s"] - b_start) < 0.25]
        weak = []
        for w in near:
            played = _played_seconds(w, segs)
            if played <= 0:                      # palavra inteiramente no trecho cortado: a emenda não a atravessa
                continue
            if _cut_at_seam(w, a_end, b_start) or played < 0.06:
                weak.append(w["w"].strip())
        if weak:
            out.append({"nivel": "AVISO", "codigo": "corte_em_palavra_incerta", "t": 0.0, "msg": f"emenda perto de palavra duvidosa do Whisper: {weak[:3]}"})
    if len(seams) > 6 or (final_dur > 0 and len(seams) > final_dur / 4):
        out.append({"nivel": "AVISO", "codigo": "emendas_demais", "t": 0.0, "msg": f"{len(seams)} emendas em {final_dur:.0f}s (máx. 6 e 1 a cada 4 s): pode soar picotado"})
    return out


def filler_findings(candidates: list[dict] | None, tl: Timeline | None = None) -> list[dict]:
    """Fase 2 (PRD dead-air): filler candidato vira AVISO deterministico (`filler_candidato`) com
    tempo final, trecho e texto — NUNCA bloqueia e NUNCA muta `segments` (corte de filler e Fase 3 opt-in).
    Fonte: `seams.filler_candidates` (regex/lista da receita `cut_rules`)."""
    out = []
    for cand in candidates or []:
        t = None
        if tl is not None:
            try:
                t = tl.to_final(float(cand.get("de", 0.0)))
            except Exception:
                t = None
        if t is None:
            t = float(cand.get("de", 0.0) or 0.0)
        out.append({"nivel": "AVISO", "codigo": "filler_candidato", "t": round(float(t), 3),
                    "msg": f"filler candidato «{cand.get('texto', '')}» no trecho {int(cand.get('trecho', 0)) + 1} "
                           f"(origem {float(cand.get('de', 0.0)):.1f}-{float(cand.get('ate', 0.0)):.1f}s): "
                           f"AVISO da Fase 2, nada cortado — corte de filler e opt-in (Fase 3)"})
    return out


NAO_VERIFICADO_SEM_CAMERAS = [
    "logo: sem cameras.json, as caixas de logo não foram cruzadas com o quadro (regra 12)",
    "narrador: sem cameras.json, o nome de quem fala vem de policy.falantes/referents, não da câmera",
    "janelas de câmera: sem cameras.json, a cobertura de câmera por trecho não foi checada",
]


def camera_findings(segments: list[tuple[float, float]], cameras: list, tem_referencias: bool) -> list[dict]:
    """Avisa quando um trecho tocado não tem janela de câmera (camera.plan não foi aplicado ao clip.json).
    `cameras` e `segments` estão em segundos da ORIGEM (contrato de camera.plan)."""
    if not tem_referencias:
        return []
    if not cameras:
        return [{"nivel": "AVISO", "codigo": "sem_janela_camera", "t": 0.0,
                 "msg": "cameras.json existe mas o clip.json não tem janelas de câmera: camera.plan não foi aplicado"}]
    out = []
    for i, (s0, s1) in enumerate(segments):
        if s1 <= s0:
            continue
        coberto = sum(max(0.0, min(s1, b) - max(s0, a)) for a, b, *_ in cameras)
        if coberto < (s1 - s0) * 0.9:
            out.append({"nivel": "AVISO", "codigo": "sem_janela_camera", "t": 0.0,
                        "msg": f"trecho {i + 1} ({s0:.1f}-{s1:.1f}s) tem janela de câmera em só {100 * coberto / (s1 - s0):.0f}%: camera.plan não foi aplicado a esse trecho"})
    return out


_TERMINAL = re.compile(r"[.?!…][\"'”’)]*$")
_DANGLING = {"so", "and", "but", "because", "or", "then", "like", "which", "that", "to", "the", "a"}


_STOP_HOOK = frozenset({
    "the", "a", "an", "and", "or", "but", "if", "then", "so", "like", "to", "of", "in", "on", "at", "for",
    "with", "was", "is", "are", "were", "be", "been", "it", "its", "this", "that", "these", "those", "i", "you",
    "he", "she", "we", "they", "my", "your", "his", "her", "our", "their", "me", "him", "them", "us", "do",
    "does", "did", "have", "has", "had", "will", "would", "can", "could", "should", "just", "very", "really",
    "o", "a", "os", "as", "um", "uma", "de", "do", "da", "em", "no", "na", "e", "ou", "mas", "se", "como",
    "que", "com", "por", "para", "sobre", "não", "nao", "é", "são", "foi", "era", "eu", "ele", "ela", "nós",
    "eles", "meu", "seu", "dele", "dela", "nosso", "muito", "só", "so",
})


def _content_tokens(text: str) -> set[str]:
    out: set[str] = set()
    for tok in re.findall(r"[a-zà-ÿ0-9][a-zà-ÿ0-9'’]*", str(text).lower()):
        tok = re.sub(r"['’]s$", "", tok)
        if tok in _STOP_HOOK or (len(tok) < 3 and not tok.isdigit()):
            continue
        out.add(tok)
    return out


def hook_payoff_findings(spec: dict, script: list[dict], recipe: dict | None = None) -> list[dict]:
    """AVISO `hook_sem_payoff`: o hook de tela não compartilha nenhuma palavra de conteúdo com a
    faixa `payoff` (das `phases`; sem phases, a última fala do roteiro). O hook deve prometer o
    final para fechar o ciclo hook→setup→tension→payoff — falar só do setup faz o espectador
    sair quando o payoff chega. AVISO, nunca ERRO: não bloqueia render legado."""
    hook_lines = [str(h).strip() for h in (spec.get("hook") or []) if str(h).strip()]
    if not hook_lines or not script:
        return []
    if recipe is not None and not (recipe.get("hook") or {}).get("enabled", True):
        return []
    ph = spec.get("phases") or []
    payoff_ph = next((p for p in ph if p.get("role") == "payoff"), None)
    if payoff_ph:
        rows = [r for r in script if float(payoff_ph["start"]) - 0.01 <= float(r["t"]) < float(payoff_ph["end"])]
        payoff_text = " ".join(r["text"] for r in rows).strip()
    else:
        payoff_text = script[-1]["text"].strip()
    if not payoff_text:
        return []
    hook_toks = _content_tokens(" ".join(hook_lines))
    payoff_toks = _content_tokens(payoff_text)
    if not hook_toks or not payoff_toks or hook_toks & payoff_toks:
        return []
    return [{"nivel": "AVISO", "codigo": "hook_sem_payoff", "t": 0.0,
             "msg": f"hook de tela («{' / '.join(hook_lines)}») não referencia o payoff («{payoff_text[:80]}»): "
                    "nenhuma palavra de conteúdo em comum — o hook deve prometer o final (ciclo hook→setup→tension→payoff)"}]


def viewer_promise_findings(spec: dict, script: list[dict], hook_text: str = "", *, nivel: str = "AVISO") -> list[dict]:
    """Sinal AVISO (default) de clareza/promessa da abertura (contrato viewer_promise).

    Usa `core.viewer_promise.evaluate_opening` no texto de abertura (hook falado /
    primeiras falas) + overlay do spec e o texto do payoff. Nível forçado para AVISO
    por padrão: sinal novo, não bloqueia render (desacoplamento de regra/gate).
    """
    from core.viewer_promise import evaluate_opening

    overlay = " ".join(str(h).strip() for h in (spec.get("hook") or []) if str(h).strip())
    opening = str(hook_text or "").strip()
    if not opening:
        # fallback: primeiras linhas faladas (até ~3s) ou primeira linha do roteiro
        early = [ln["text"] for ln in script if float(ln.get("t", 0.0)) <= 3.5 and str(ln.get("text", "")).strip()]
        opening = " ".join(early).strip() if early else (str(script[0].get("text", "")).strip() if script else "")
    if not opening and not overlay:
        return []
    # payoff: última fala (mesma heurística do hook_payoff_findings sem phases)
    payoff_text = ""
    if script:
        ph = spec.get("phases") or []
        payoff_ph = next((p for p in ph if p.get("role") == "payoff"), None)
        if payoff_ph:
            rows = [r for r in script if float(payoff_ph["start"]) - 0.01 <= float(r["t"]) < float(payoff_ph["end"])]
            payoff_text = " ".join(r["text"] for r in rows).strip()
        else:
            payoff_text = str(script[-1].get("text", "")).strip()
    raw = evaluate_opening(opening or overlay, payoff_text=payoff_text, overlay_text=overlay)
    out: list[dict] = []
    for f in raw:
        item = dict(f)
        item["nivel"] = nivel
        item["t"] = 0.0
        # Mantém código/msg do módulo (promessa_*) para rastreio; categoria factual por padrão.
        out.append(item)
    return out


def narrative_findings(spec: dict, script: list[dict], segs: list[tuple[float, float]], words: list[dict], final_dur: float, recipe: dict | None = None) -> list[dict]:
    """Estrutura hook/setup/tension/[twist]/payoff (core/phases.py). ERRO só onde o dado é determinístico:
    final_incompleto (pontuação do Whisper + a fala continua na origem) e `phases` declarado inválido.
    Sem `phases` no clip.json: AVISO sem_fases e a heurística sem_cold_open (trechos todos em ordem crescente da origem)."""
    from core import phases as PH
    from core.contracts import HOOK_MAX_S, HOOK_TOL_S
    out: list[dict] = []
    if script and script[-1]["words"]:
        last = script[-1]["words"][-1]
        tok = last["w"].strip()
        nxt = next((w for w in words if w["s"] >= last["e"] - 0.01 and w is not last and w["s"] != last["s"]), None)
        continues = nxt is not None and nxt["s"] - last["e"] < 0.6
        # Pausa real no fim do trecho (cauda de silêncio mantida no corte) encerra a
        # fala mesmo sem pontuação do Whisper: não é frase truncada pelo corte.
        tail_pause = bool(segs) and segs[-1][1] - last["e"] >= 0.6
        if tok.endswith(",") or (not _TERMINAL.search(tok) and not tail_pause
                                  and (continues or tok.lower().strip(".,!?") in _DANGLING)):
            out.append({"nivel": "ERRO", "codigo": "final_incompleto", "t": script[-1]["t"],
                        "msg": f"o clipe termina em frase incompleta: «…{script[-1]['text'][-40:]}»"})
    ph = spec.get("phases")
    if ph:
        errs = PH.validate_phases(ph, final_dur)
        out += [{"nivel": "ERRO", "codigo": "fases_invalidas", "t": 0.0, "msg": e} for e in errs]
        if not errs and ph[0]["end"] > HOOK_MAX_S + HOOK_TOL_S:
            out.append({"nivel": "ERRO", "codigo": "contexto_antes_do_gancho", "t": 0.0,
                        "msg": f"o gancho dura {ph[0]['end']:.1f}s (> {HOOK_MAX_S + HOOK_TOL_S:.1f}s): o espectador sai antes do momento forte"})
    else:
        estendido = len(segs) >= 4 and final_dur >= 40.0
        out.append({"nivel": "ERRO" if estendido else "AVISO",
                    "codigo": "fases_obrigatorias" if estendido else "sem_fases", "t": 0.0,
                    "msg": ("corte estendido sem `phases` no clip.json: declare hook/setup/tension/[twist]/payoff em segundos do clipe final "
                            "(specs montados pelo builder a partir de --moment/--units/--segs ganham phases default — 1º trecho=hook, "
                            "último=payoff, miolo=setup/tension — ajuste os tempos no clip.yaml; o pré-voo não consegue provar que o gancho se cumpre)" if estendido else
                            "clip.json sem `phases` (hook/setup/tension/[twist]/payoff): checagem narrativa só heurística")})
        if len(segs) >= 2 and all(b[0] >= a[0] for a, b in zip(segs, segs[1:])):
            out.append({"nivel": "AVISO", "codigo": "sem_cold_open", "t": 0.0,
                        "msg": "os trechos seguem a ordem do podcast: nada foi puxado para abrir (cold open). A abertura é o setup, não o momento forte?"})
    out += titulo_findings(spec, words, segs)
    out += hook_payoff_findings(spec, script, recipe)
    return out


def titulo_findings(spec: dict, words: list[dict], segs: list[tuple[float, float]]) -> list[dict]:
    """AVISO determinístico `titulo_sem_lastro`: nome próprio (palavra capitalizada fora de título
    todo em maiúsculas) ou número do TÍTULO que nunca aparece nas palavras tocadas. Só sinaliza —
    nenhum LLM reescreve título; quem decide é o usuário (ouvir/ajustar o título)."""
    title = str(spec.get("title", "") or "")
    if not title.strip():
        return []
    played: set[str] = set()
    for w in words:
        if any(word_in_segment(w, a, b) for a, b in segs):
            played.update(people.tok(w["w"]))
    raw_tokens = re.findall(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'’]*|\d+", title)
    mostly_upper = sum(1 for t in raw_tokens if t.isalpha() and t.isupper()) > len(raw_tokens) / 2 if raw_tokens else False
    missing: list[str] = []
    for t in raw_tokens:
        if t.isdigit():
            if t not in played and t not in missing:
                missing.append(t)
            continue
        if mostly_upper or not (t[:1].isupper() and len(t) >= 3):
            continue
        low = re.sub(r"['’]s$", "", t.lower())
        if low and low not in played and t not in missing:
            missing.append(t)
    if not missing:
        return []
    return [{"nivel": "AVISO", "codigo": "titulo_sem_lastro", "t": 0.0,
             "msg": f"título cita {', '.join(missing)} mas essas palavras nunca são faladas no clipe: ouça/ajuste o título (só sinalização, nada é reescrito)"}]


from . import broll_slots as _bs_defaults      # defaults ÚNICOS da cadência (PRD-3 F2): params do planner

BROLL_CADA_S = float(_bs_defaults.DEFAULTS["gap_max_s"])
BROLL_MAX_S = float(_bs_defaults.DEFAULTS["max_s"])           # teto de cada B-roll na tela (compat: download referencia o nome)
BROLL_TOL_S = 0.05
BROLL_ESPACO_S = float(_bs_defaults.DEFAULTS["spacing_s"])    # folga mínima entre o fim de um B-roll e o início do próximo
# BROLL_TRAVA: fonte canônica em core.findings (reexportado no import do topo).


def broll_cadencia(recipe: dict | None) -> tuple[float, float, float]:
    """(cada_s, max_s, spacing_s) da receita — delega ao `params(recipe)` ÚNICO (planner/pré-voo/render,
    PRD-3 F2 via `broll_resolve.cadencia`). `cada_s` = maior trecho de FALA sem B-roll: do fim de um até
    o início do próximo. Defaults 15,0 / 2,0 / 4,0 vêm de `broll_slots.DEFAULTS` (sem segunda cópia)."""
    from . import broll_resolve
    return broll_resolve.cadencia(recipe)


def broll_gaps(items: list[dict], final_dur: float, cada_s: float = BROLL_CADA_S) -> list[tuple[float, float]]:
    """Lacunas (início, fim) sem B-roll maiores que `cada_s`, contando do 0 s e até o fim do clipe."""
    sp = sorted((float(b.get("start", 0)), float(b.get("end", 0))) for b in items)
    starts, ends = [0.0] + [x for x, _ in sp] + [final_dur], [0.0] + [y for _, y in sp]
    return [(ends[i], starts[i + 1]) for i in range(len(starts) - 1) if starts[i + 1] - ends[i] > cada_s + 1e-6]


def _instrucao_ia(c_hint: str, slots: str, max_s: float = BROLL_MAX_S) -> str:
    return (f"INSTRUÇÃO PARA A IA: (1) slots sugeridos (pessoas citadas/eventos, fora do gancho e das emendas): {slots}. "
            f"(2) para cada slot que cobre uma lacuna: `clippia download-asset --campaign <c> --clip {c_hint} --url <link> --start <s> --dur <s do trecho> --note \"o que aparece\"` "
            f"(procure o vídeo pela consulta sugerida; o trecho usado na tela tem no máximo {max_s:g} s); "
            "(3) leia a folha de quadros `_manifest/<arquivo>.frames.jpg` e preencha o item do manifesto do episódio (visual.tags, defaults.ai_generated, visual.read_by; campos em inglês); "
            f"(4) acrescente em `broll` do clip.json {{file, start, end (<= {max_s:g} s), src_start}} com `start`/`end` do slot; (5) rode `--preflight-only` de novo. Não renderize antes.")


def broll_findings(spec: dict, recipe: dict, final_dur: float, slots_text: str = "", seams: list[float] | None = None, hook_end: float = 0.0) -> list[dict]:
    """Trava de B-roll (só receita com `broll.enabled`): ERRO `broll_obrigatorio` (0) e `broll_lacuna` (> 15 s sem B-roll), ambos com instrução à IA e os
    slots sugeridos; ERRO `broll_longo` (> 2 s) e `broll_no_gancho` (só hook de abertura; headline persistente não bloqueia); AVISO `broll_na_emenda`."""
    items = spec.get("broll") or []
    if not recipe.get("broll", {}).get("enabled"):
        if items:                                         # B-roll numa receita que não o desenha: sumiria calado no render
            return [{"nivel": "ERRO", "codigo": "broll_receita_sem_suporte", "t": 0.0,
                     "msg": f"o clip.json tem {len(items)} B-roll(s) mas a receita {recipe.get('name')} não liga `broll` (só simple/plus): use outra receita ou apague `broll`"}]
        return []
    cid = spec.get("id", "C##")
    cada, max_s, espaco = broll_cadencia(recipe)
    out: list[dict] = []
    if not items:
        out.append({"nivel": "ERRO", "codigo": "broll_obrigatorio", "t": 0.0,
                    "msg": f"BLOQUEADO: a receita pede B-roll e o clip.json não tem nenhum (no máximo {cada:g} s de fala entre um B-roll e o próximo). " + _instrucao_ia(cid, slots_text, max_s)})
    else:
        for g0, g1 in broll_gaps(items, final_dur, cada):
            out.append({"nivel": "ERRO", "codigo": "broll_lacuna", "t": round(g0, 2),
                        "msg": f"BLOQUEADO: {g1 - g0:.1f} s sem B-roll entre {g0:.1f}s e {g1:.1f}s (máximo {cada:g} s). " + _instrucao_ia(cid, slots_text, max_s)})
    for b in items:
        s0, e0 = float(b.get("start", 0)), float(b.get("end", 0))
        if e0 - s0 > max_s + BROLL_TOL_S:
            out.append({"nivel": "ERRO", "codigo": "broll_longo", "t": s0, "msg": f"B-roll {s0}-{e0}s dura {e0 - s0:.2f}s; o teto é {max_s:g}s (corte o `end`)"})
        if s0 < hook_end - BROLL_TOL_S:
            out.append({"nivel": "ERRO", "codigo": "broll_no_gancho", "t": s0, "msg": f"B-roll em {s0}s cobre o gancho (até {hook_end:.1f}s): comece depois"})
        for sm in seams or []:
            if s0 - 0.1 < sm < e0 + 0.1:
                out.append({"nivel": "ERRO", "codigo": "broll_na_emenda", "t": s0, "msg": f"B-roll {s0}-{e0}s cobre a emenda em {sm:.2f}s (o corte some atrás dele)"})
    ordered = sorted(items, key=lambda b: float(b.get("start", 0)))
    for a, b in zip(ordered, ordered[1:]):
        if float(b["start"]) - float(a["start"]) < max_s + espaco - 1e-6:
            out.append({"nivel": "AVISO", "codigo": "broll_proximo", "t": float(b["start"]),
                        "msg": f"B-rolls em {a['start']}s e {b['start']}s estão a menos de {max_s + espaco:g} s (início a início): a tela vira só B-roll"})
    for b in items:
        tp = b.get("t_palavra")
        if tp is not None and not (float(tp) - 0.35 <= float(b.get("start", 0)) <= float(tp) - 0.05):
            out.append({"nivel": "AVISO", "codigo": "broll_desalinhado", "t": float(b.get("start", 0)),
                        "msg": f"B-roll começa em {b.get('start')}s e a palavra «{b.get('termo', '')}» está em {tp}s: o certo é entrar 0,05-0,35 s antes dela"})
    return out


def broll_meta(f: Path) -> dict | None:
    """Metadados do B-roll direto do manifesto do episódio (`episode-assets/2`), sem sidecar.

    Delega à leitura única da porta de assets (RF6 do PRD broll-biblioteca):
    `factories.assets.api.episode_item_for_file` procura o `manifesto.json` em
    `<pasta do vídeo>/<manifesto>/` (layout legado) e em `<pasta do vídeo>/../<manifesto>/`
    quando o vídeo está em `broll/` (layout do `download-asset`) e devolve o item normalizado
    cujo `file` bate com o nome do vídeo, ou None."""
    from factories.assets import api
    return api.episode_item_for_file(f)


def preroll_findings(spec: dict, resolve, probe_dur, tts_max_s: float = 0.0) -> list[dict]:
    """Pré-roll (`spec.preroll`): arquivos, duração do vídeo/voz, voz de IA. `resolve(nome) -> Path`; `probe_dur(Path) -> float`.
    `tts_max_s` = exceção explícita da campanha (0 = proibido), sempre limitada a 5 s e somente neste pré-roll."""
    pr = spec.get("preroll")
    if not pr:
        return []
    out: list[dict] = []
    d = float(pr["dur_s"])
    try:
        v = resolve(pr["video"])
    except SystemExit as e:
        return [{"nivel": "ERRO", "codigo": "preroll_ausente", "t": 0.0, "msg": f"pré-roll {pr['video']}: {e}"}]
    if not v.exists():
        return [{"nivel": "ERRO", "codigo": "preroll_ausente", "t": 0.0, "msg": f"vídeo do pré-roll não existe: {v}"}]
    if float(pr.get("start_s", 0)) + d > probe_dur(v) + 0.05:
        out.append({"nivel": "ERRO", "codigo": "preroll_curto", "t": 0.0, "msg": f"pré-roll pede {pr.get('start_s', 0)}+{d}s mas {v.name} tem {probe_dur(v):.1f}s"})
    if pr.get("voice"):
        vf = Path(pr["voice"])
        if not vf.exists():
            out.append({"nivel": "ERRO", "codigo": "preroll_ausente", "t": 0.0, "msg": f"voz do pré-roll não existe: {vf}"})
        elif probe_dur(vf) > d + 0.05:
            out.append({"nivel": "AVISO", "codigo": "preroll_voz_cortada", "t": 0.0, "msg": f"arquivo de voz ({probe_dur(vf):.1f}s) passa de dur_s ({d}s): o fim é cortado (confira se é só silêncio)"})
        if pr.get("voice_ia", True):
            limite = min(max(float(tts_max_s), 0.0), 5.0)
            if limite <= 0:
                out.append({"nivel": "ERRO", "codigo": "preroll_voz_ia", "t": 0.0, "msg": "voz do pré-roll é de IA/TTS (ou não declarada em voice_ia=false): a campanha não declara a exceção de TTS no REGRAS.md; só segue com --ignore-preflight por decisão explícita"})
            elif d > limite:
                out.append({"nivel": "ERRO", "codigo": "preroll_voz_ia", "t": 0.0, "msg": f"TTS do pré-roll tem {d:g}s; a exceção da campanha permite no máximo {limite:g}s (teto absoluto 5s)"})
    if d > 5.0:
        out.append({"nivel": "AVISO", "codigo": "preroll_longo", "t": 0.0, "msg": f"pré-roll de {d}s atrasa o gancho (campanha: hook <= 3,5 s)"})
    return out


def broll_source_findings(spec: dict, resolve) -> list[dict]:
    """Fonte de cada B-roll (metadados embutidos no manifesto do episódio; `resolve(nome) -> Path`). ERRO: arquivo ausente, IA.
    AVISO: sem manifesto/não revisado (ai_generated nulo, read_by vazio), nota de risco em `visual.sensitive`.
    Logo de terceiros no B-roll NÃO é checado (decisão do usuário em 2026-12-11)."""
    from factories.assets import api
    out: list[dict] = []
    for b in spec.get("broll") or []:
        t = float(b.get("start", 0))
        try:
            f = resolve(b["file"])
        except SystemExit as e:                                   # `asset:<sha12>` ausente/ambíguo: vira achado, não aborta o pré-voo
            out.append({"nivel": "ERRO", "codigo": "broll_ausente", "t": t, "msg": f"B-roll {b['file']}: {e}"})
            continue
        if not f.exists():
            out.append({"nivel": "ERRO", "codigo": "broll_ausente", "t": t, "msg": f"arquivo de B-roll não existe: {f}"})
            continue
        m = broll_meta(f)
        if not m:
            out.append({"nivel": "AVISO", "codigo": "broll_sem_manifesto", "t": t, "msg": f"B-roll {f.name} sem metadados no manifesto do episódio (use `clippia download-asset`)"})
            continue
        v, df = m.get("visual") or {}, m.get("defaults") or {}
        if df.get("ai_generated") is True:
            out.append({"nivel": "ERRO", "codigo": "broll_ia", "t": t, "msg": f"B-roll {f.name} marcado como gerado por IA: proibido na campanha"})
        if df.get("ai_generated") is None or not v.get("read_by"):
            out.append({"nivel": "AVISO", "codigo": "broll_nao_revisado", "t": t,
                        "msg": f"B-roll {f.name} não revisado: leia _manifest/{f.name}.frames.jpg e preencha defaults.ai_generated e visual.read_by no manifesto"})
        if v.get("sensitive"):
            out.append({"nivel": "AVISO", "codigo": "broll_sensivel", "t": t, "msg": f"B-roll {f.name}: {v['sensitive']}"})
    return out


# ---------------------------------------------------------------- nível avançado (receita com overlay HyperFrames)
def project_face(fb: list[float], cx: float, recipe: dict) -> list[float]:
    """face_box normalizado (na origem) -> px do canvas no modo split (janela 900x800 da origem, escala 1,2, âncora y)."""
    cv, ly = recipe["canvas"], recipe["layout"]
    sc = ly["scale"]
    x0 = min(max(cx * sc - cv["w"] / 2, 0), cv["source_w"] * sc - cv["w"])
    y0 = min(max(ly["anchor_y_src"] * sc - ly["video_h"] / 2, 0), ly.get("src_h", 1080) * sc - ly["video_h"])
    return [fb[0] * cv["source_w"] * sc - x0, fb[1] * ly.get("src_h", 1080) * sc - y0, fb[2] * cv["source_w"] * sc - x0, fb[3] * ly.get("src_h", 1080) * sc - y0]


def advanced_findings(resolved: dict, spec: dict, tl: Timeline, cam_cfg: dict, recipe: dict, zones: dict) -> list[dict]:
    """Nível avançado: ERRO `elemento_cobre_rosto` (item `over` sobre a caixa de rosto da câmera vigente por > 0,5 s acumulado), `cobre_marca_dagua`,
    `podcast_visivel_min` (< 60% do tempo com podcast visível: rasgos de tela cheia e flashes não contam). Rasgo/flash/seta são transições curtas (contam no tempo, não no rosto)."""
    out: list[dict] = []
    cams = [(tl.to_final(a), tl.to_final(b), (row[2] if len(row) > 2 else None)) for row in spec.get("cameras", []) for a, b in [(row[0], row[1])]]
    by_cx = {float(v["cx"]): v for v in cam_cfg.values() if v.get("face_box")}
    covered = 0.0
    for it in resolved["items"]:
        from factories.motion import elements as hf_elements
        if it["el"] not in hf_elements.REGISTRY:                        # elemento pulado pelo motor não aparece: não conta
            continue
        if it["layer"] != "over" or not it.get("box"):
            if it["el"] == "rasgo_transicao" and it.get("params", {}).get("area", "full") == "full":
                covered += it["t_out"] - it["t_in"] if False else it.get("params", {}).get("dur_s", 0.2)
            continue
        x0, y0, x1, y1 = it["box"]
        zx0, zy0, zx1, zy1 = zones.get("marca_dagua", [0, 0, 0, 0])
        if x0 < zx1 and zx0 < x1 and y0 < zy1 and zy0 < y1:
            out.append({"nivel": "ERRO", "codigo": "cobre_marca_dagua", "t": it["t_in"], "msg": f"{it['id']} cobre a marca d'água do podcast (regra 12)"})
        acc = 0.0
        for a, b, cx in cams:
            if a is None or b is None or cx not in by_cx:
                continue
            ov = min(b, it["t_out"]) - max(a, it["t_in"])
            if ov <= 0:
                continue
            fx0, fy0, fx1, fy1 = project_face(by_cx[cx]["face_box"], cx, recipe)
            if x0 < fx1 and fx0 < x1 and y0 < fy1 and fy0 < y1:
                acc += ov
        if acc > 0.5:
            out.append({"nivel": "ERRO", "codigo": "elemento_cobre_rosto", "t": it["t_in"], "msg": f"{it['id']} cobre o rosto por {acc:.1f}s (> 0,5 s)"})
    visible = 1.0 - covered / max(resolved["dur"], 1e-6)
    out.append({"nivel": "ERRO" if visible < 0.60 else "AVISO", "codigo": "podcast_visivel_min" if visible < 0.60 else "podcast_visivel",
                "t": 0.0, "msg": f"podcast visível em {visible:.0%} do tempo (mín. 60%)"})
    return out
