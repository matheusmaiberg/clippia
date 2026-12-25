"""Agente moments_md (sem LLM, F5): momentos da nota -> `runs/<run>/moments.json` (moments/1, para `clip --run`) e
`<campanha>/documentos/moments.md` (PRD §7.3) juntando o último run de cada episódio. Todos os momentos, na ordem da nota (`rank`; run legado sem `rank`: nota desc, nulos no fim).
Risco só anotado. Escrita atômica; arquivo sem o cabeçalho `Gerado: ... swarm` nunca é sobrescrito."""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from core.contracts import HOOK_MAX_S, HOOK_TOL_S, make_moments_doc, validate_moments_doc

from . import medidas, topo
from .common import Ctx

VERSION = "1"
PROMPTS: list[str] = []
SEM = "—"
BASE_COLUNAS = ("#", "id", "nota", "episódio", "início", "fim", "dur", "título/gancho", "motivo", "riscos (anotação)", "origem")
PROMESSA_COLUNAS = ("efeito", "promessa_1s", "prova_payoff", "contexto", "gate", "lore_dep", "contexto_ficha")
COLUNAS = BASE_COLUNAS + PROMESSA_COLUNAS


def caminho(c) -> Path:
    from core import settings
    return c.documento(settings.load().naming.documentos["moments"])


def mmss(s: float) -> str:
    t = int(round(float(s)))
    h, r = divmod(t, 3600)
    m, s2 = divmod(r, 60)
    return f"{h}:{m:02d}:{s2:02d}" if h else f"{m:02d}:{s2:02d}"


def _cel(v) -> str:
    t = " ".join(str(v if v is not None else "").replace("|", "/").split())
    return t or SEM


def _contexto_label(vp: dict | None) -> str:
    if not isinstance(vp, dict):
        return SEM
    ok = vp.get("context_ok")
    note = str(vp.get("context_note") or "").strip()
    if ok is True:
        return "ok"
    if ok is False:
        return f"falta: {note}" if note else "falta"
    return SEM


def _gate_label(vp: dict | None) -> str:
    gate = ((vp or {}).get("gate") or {}) if isinstance(vp, dict) else {}
    status = gate.get("status")
    if status == "pass":
        return "lote"
    if status == "reserva":
        codes = gate.get("reason_codes") or []
        sufixo = ",".join(str(c) for c in codes[:2])
        return f"reserva: {sufixo}" if sufixo else "reserva"
    return SEM


def _gate_reserva(m: dict) -> bool:
    """Reserva quando o gate reprova ou não foi avaliado (sem gate = não promovido)."""
    gate = (((m.get("flags") or {}).get("viewer_promise") or {}).get("gate") or {})
    if not gate:
        return True
    return gate.get("status") != "pass"


def _chave(m: dict):
    nota = m["flags"].get("nota")
    ret = m["flags"].get("retencao")
    return (_gate_reserva(m), nota is None, -(nota if nota is not None else 0.0), -(ret if ret is not None else 0.0))


def _rank_valor(m: dict) -> float:
    """`rank` carimbado pela nota; ausente/inválido (run legado) = infinito, para cair no fallback `_chave`."""
    r = m.get("rank")
    return float(r) if isinstance(r, (int, float)) and not isinstance(r, bool) else float("inf")


def _contexto_ficha(m: dict, f: dict) -> str:
    """Item 1: `context_missing` da ficha (topo do momento; tolera `flags`), truncado a ~120 chars; ausente = `—` (nunca inventar). Eixo separado de `contexto` (`context_ok`)."""
    cm = m.get("context_missing") or (f or {}).get("context_missing") or ""
    return _cel(str(cm)[:120])


def _cel_medida(por_medida: dict | None, n: str, resumo: str | None) -> str:
    """Célula de medida no moments.md. Item 2: `loop.score` ganha sufixo `· score X` SÓ aqui (nunca em
    `loop.resumo()`, que vazaria para o prompt da nota); ausente (run legado) = sem sufixo."""
    txt = resumo or ""
    if n == "loop":
        sc = ((por_medida or {}).get("loop") or {}).get("score") if isinstance((por_medida or {}).get("loop"), dict) else None
        if isinstance(sc, (int, float)) and not isinstance(sc, bool):
            sufixo = f"score {float(sc):g}"
            txt = f"{txt} · {sufixo}" if txt else sufixo
    return _cel(txt)


def _ordem(m: dict):
    """Ordem da tela = ordem da nota: gate separa lote/reserva e, dentro do grupo, manda o `rank` (já embute banda `duracao_fora`, nota desc e desempates loop/reação/heat). Sem `rank`, vale o `_chave` histórico.
    Multi-episódio é decisão explícita: a chave é rank-major global, então o topo (`rank` 1) de cada episódio vem antes do `rank` 2 de qualquer um — intercalar é desejável p/ escolha, não bug."""
    gate, sem_nota, nota_desc, ret_desc = _chave(m)
    return (gate, _rank_valor(m), sem_nota, nota_desc, ret_desc)


def _linha_g11(ep: str, g11: dict) -> str:
    """Linha informativa do G11 por episódio; `AVISO` quando o gate não passa."""
    passaram = int(g11.get("passaram") or 0)
    avaliados = int(g11.get("avaliados") or 0)
    top_n = int(g11.get("top_n") or topo.TOP_N)
    prefixo = "" if g11.get("passa") else "AVISO "
    linha = f"{prefixo}G11 {ep}: {passaram}/{top_n} passaram nos 4 checks de sanidade"
    partes = []
    banda = g11.get("banda") or []
    if len(banda) == 2:
        partes.append(f"banda {float(banda[0]):g}–{float(banda[1]):g} s")
    if avaliados != top_n:                       # B3: diz qual dos dois é (não havia 10 vs topo ruim)
        partes.append(f"avaliados: {avaliados} — havia menos de {top_n} momentos para avaliar")
    if not g11.get("fala_perdida_medido", True):  # A1: o check de fala perdida não foi medido
        partes.append("fala_perdida n/a — não medida")
    if partes:
        linha += " (" + "; ".join(partes) + ")"
    falhas = g11.get("falhas") or []
    if falhas:
        detalhe = "; ".join(f"{f.get('id') or SEM} ({', '.join(f.get('checks') or [])})" for f in falhas)
        linha += f"; falharam: {detalhe}"
    return linha


def _aviso_fala_perdida(ep: str, g11: dict, motivo: str = "") -> str:
    """AVISO de 'fala perdida não medida' (A1): o motivo entra sempre no cabeçalho."""
    if g11.get("fala_perdida_medido", True):
        return ""
    why = str(motivo or g11.get("fala_perdida_motivo") or "").strip() or "saúde da transcrição indisponível"
    return (f"AVISO fala perdida {ep}: não medida ({why}) — o check fala_perdida do G11 fica n/a "
            f"(não conta como aprovado).")


def _linha_sinais(ep: str, pool: dict | None) -> str:
    """Resumo comparável de sinais acústicos (telemetria; não altera ranking)."""
    s = ((pool or {}).get("metrics") or {}).get("sinais") or {}
    if not s.get("ativado") and not s.get("config_ativado"):
        return ""
    if not s.get("ativado"):
        motivo = s.get("motivo") or "desativado"
        return f"Sinais {ep}: desativado ({motivo})"
    top_n = int(s.get("top_n") or 10)
    return (f"Sinais {ep}: ativado | top{top_n} com reação {s.get('n_reacao_topN') or 0}"
            f" | excitação média top{top_n} {_cel(s.get('excitacao_media_topN'))}"
            f" | heurísticos com reação {s.get('candidatos_heuristicos_com_reacao') or 0}/{s.get('candidatos_heuristicos_total') or 0}"
            f" | influenciou candidatos {bool(s.get('sinal_influenciou_candidatos'))}")


def render(docs: dict[str, dict], campanha: str, runs: dict[str, str], falhas: dict[str, str] | None = None,
           banda=None) -> str:
    """docs: episodio -> {moments: moments/1, pool: dict|None, nota_metrics: dict, model, health, idx}.
    `banda` = (min, max) da campanha para o check (d) do G11; sem ela, o contrato global."""
    ms = []
    for ep, d in docs.items():
        ms += [{**m, "_ep": ep, "_idx": d.get("idx"), "flags": m.get("flags") or {}}
               for m in d["moments"].get("moments") or []]
    ms.sort(key=_ordem)                                          # sort estavel (lote antes de reserva)
    med = [n for n in medidas.REGISTRO if any((m["flags"].get("medidas") or {}).get(n) for m in ms)]   # uma coluna por medida presente; sem medidas = colunas de sempre
    colunas = BASE_COLUNAS[:-1] + tuple(med) + BASE_COLUNAS[-1:] + PROMESSA_COLUNAS
    sem_nota = sum(1 for m in ms if m["flags"].get("nota") is None)
    removidos = sum(int((d.get("nota_metrics") or {}).get("removidos") or 0) for d in docs.values())
    lacunas = [(ep, x) for ep, d in docs.items() for x in ((d.get("pool") or {}).get("lacunas_sem_ia") or [])]
    modelos = sorted({str(d.get("model")) for d in docs.values() if d.get("model")})
    avaliados_gate = [m for m in ms if (((m.get("flags") or {}).get("viewer_promise") or {}).get("gate") or {})]
    agora = datetime.now().strftime("%Y-%m-%d %H:%M")
    eps = ", ".join(f"{ep} (run {runs.get(ep, SEM)})" for ep in docs) or SEM
    L = [f"# Momentos \u2014 {campanha}",
         f"Gerado: {agora} \u00b7 swarm v4 \u00b7 epis\u00f3dios: {eps}",
         f"Nota = média dos eixos da IA quando houver (hook+emoção+payoff)/3, senão nota_viral legada (0-10; {', '.join(modelos) or 'modelo n\u00e3o registrado'}) \u00b7 ordem: gate (lote antes de reserva), dentro da banda antes de `duracao_fora`, nota desc; desempate: retenção, loop, reação, heat. Risco não altera a nota.",
         "In\u00edcio\u2013fim = janela da hist\u00f3ria; dur = dura\u00e7\u00e3o tocada pelo clipe.",
         f"Total: {len(ms)} momentos \u00b7 {removidos} removidos \u00b7 {sem_nota} sem nota da IA \u00b7 {len(lacunas)} lacuna sem IA"]
    _trilhas = [str((m.get("flags") or {}).get("trilha") or "") for m in ms]
    if any(_trilhas):
        from collections import Counter as _Counter
        _cnt = _Counter(t for t in _trilhas if t)
        L.append("Trilhas (RF9, pela duração tocada vs banda): " + " · ".join(f"{k} {v}" for k, v in sorted(_cnt.items())) + "; trilha não altera a ordem.")
    if avaliados_gate:
        lote_n = sum(1 for m in ms if not _gate_reserva(m))
        reserva_n = len(ms) - lote_n
        sem_gate = len(ms) - len(avaliados_gate)
        detalhe = f"Gate promessa viewer: {lote_n} lote (passou) | {reserva_n} reserva."
        if sem_gate:
            detalhe += f" ({sem_gate} sem avalia??o; tratado como reserva.)"
        else:
            detalhe += " Sem contrato = reserva."
        L.append(detalhe)
    for ep, msg in (falhas or {}).items():
        L.append(f"ERRO epis\u00f3dio {ep}: {msg}")
    for ep, d in docs.items():
        idx = d.get("idx")
        if idx is None:
            continue
        g11 = topo.avaliar(d["moments"].get("moments") or [], idx, d.get("health"), banda=banda)
        L.append(_linha_g11(ep, g11))
        aviso = _aviso_fala_perdida(ep, g11, str(d.get("health_motivo") or ""))
        if aviso:
            L.append(aviso)
    for ep, d in docs.items():
        linha = _linha_sinais(ep, d.get("pool"))
        if linha:
            L.append(linha)
    for ep, d in docs.items():
        h = d.get("health") or {}
        if h.get("fala_perdida_s"):
            L.append(f"AVISO transcri\u00e7\u00e3o {ep}: {float(h['fala_perdida_s']):.1f} s de fala perdida. "
                     f"Corrigir: `clippia transcribe --campaign {campanha} --episode {ep} --repair-gaps`")
    ids = ",".join(dict.fromkeys(m["id"] for m in ms[:2])) or "mXXX"
    L.append(f"Renderizar: `clippia swarm make --campaign {campanha} --ids {ids} --render` (receita simple-plus; o plano de B-roll sai em _fontes/<v>/broll.md)")
    if med:
        if "loop" in med:
            L.append(f"Medidas do código ({', '.join(med)}): o score do loop entra no desempate quando aplicável e nenhuma medida altera a nota; limites são hipóteses (ver dimensionamento).")
        else:
            L.append(f"Medidas do código ({', '.join(med)}): só informação, não alteram a nota nem a ordem; limites são hipóteses (ver dimensionamento).")
    def _row(i: int, m: dict) -> str:
        f = m["flags"]
        nota = f.get("nota")
        dur = topo.duracao_tocada(m, m.get("_idx"))
        vp = f.get("viewer_promise") or {}
        return "| " + " | ".join([str(i), _cel(m["id"]), SEM if nota is None else f"{nota:g}", _cel(m["_ep"]), mmss(m["start"]), mmss(m["end"]),
                                  f"{float(dur):.0f} s", _cel(m.get("title") or m.get("hook")), _cel(f.get("motivo")),
                                  _cel("; ".join(f.get("riscos") or []) + (f" [{f['split_resgate']}]" if f.get("split_resgate") else ""))]
                                 + [_cel_medida(f.get("medidas"), n, medidas.resumos(f.get("medidas")).get(n)) for n in med]
                                 + [_cel(f.get("origem")),
                                    _cel(vp.get("viewer_effect")), _cel(vp.get("promise_1s")),
                                    _cel(vp.get("payoff_proof")), _cel(_contexto_label(vp)),
                                    _cel(_gate_label(vp)), _cel(f.get("lore_dep")), _contexto_ficha(m, f)]) + " |"

    header = ["| " + " | ".join(colunas) + " |", "|" + "---|" * len(colunas)]
    if avaliados_gate:
        lote_ms = [m for m in ms if not _gate_reserva(m)]
        reserva_ms = [m for m in ms if _gate_reserva(m)]
        L += ["", f"## Lote (passou gate) \u2014 {len(lote_ms)}"]
        L += header
        for i, m in enumerate(lote_ms, 1):
            L.append(_row(i, m))
        L += ["", f"## Reserva (n\u00e3o passou gate) \u2014 {len(reserva_ms)}"]
        L += header
        for i, m in enumerate(reserva_ms, 1):
            L.append(_row(i, m))
    else:
        L += ["", *header]
        for i, m in enumerate(ms, 1):
            L.append(_row(i, m))
    if lacunas:
        L += ["", "## Lacunas"]
        for ep, x in lacunas:
            a, b = (x.get("faixa") or [0, 0])[:2]
            L.append(f"- {ep} {x.get('ch_id', SEM)} \"{x.get('capitulo') or SEM}\" ({mmss(a)}-{mmss(b)}): sem momento; {x.get('motivo') or 'chamada falhou'}. "
                     f"Rodar de novo: `clippia swarm run --campaign {campanha} --episode {ep}`.")
    return "\n".join(L) + "\n"


def _do_swarm(p: Path) -> bool:
    try:
        topo = p.read_text(encoding="utf-8").splitlines()[:6]
    except OSError:
        return False
    return any(l.startswith("Gerado:") and "swarm" in l for l in topo)


def _gravar(p: Path, texto: str) -> None:
    """Escrita atômica (.tmp + rename); falha no meio não toca o arquivo anterior e não deixa .tmp."""
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    try:
        tmp.write_text(texto, encoding="utf-8", newline="\n")
        os.replace(tmp, p)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _indice_unidades(c, episode: str):
    """Índice de unidades do episódio; None quando a transcrição/unidades não existem."""
    try:
        from core.units_index import platform_transcript_path
        if not platform_transcript_path(c, episode).exists():
            return None
        from factories import stages  # noqa: F401  (registra o estágio units)
        from core.units_index import units_for
        _ures, idx = units_for(c, episode)
        return idx
    except (Exception, SystemExit):
        return None


def _saude_episodio(c, episode: str, resumo: dict | None = None) -> tuple[dict | None, str]:
    """Saúde completa da transcrição; usa o resumo do run apenas como reserva.

    Devolve (saúde, motivo): o motivo diz por que a fala perdida **não foi medida**
    (saúde ausente / indisponível) — é o que vira o AVISO do G11 (F11.6 / A1).
    """
    try:
        from core import transcript_health
        full = transcript_health.load(c, episode)
        if isinstance(full, dict):
            return full, ""
    except (Exception, SystemExit) as e:
        motivo = f"saúde da transcrição indisponível ({type(e).__name__})"
    else:
        motivo = "saúde da transcrição ausente"
    if isinstance(resumo, dict):
        janelas = resumo.get("janelas") or []
        return {"gate": {"janelas": janelas}, "janelas": janelas}, ("" if janelas else motivo)
    return None, motivo


def _carregar_run(c, run: Path) -> dict:
    from core.atomicio import read_json
    from factories.agents.swarm import runner
    nota = (runner.read_phase(run, "nota") or {}).get("data") or {}
    pool = (runner.read_phase(run, "pool") or {}).get("data")
    rj = read_json(run / "run.json") if (run / "run.json").is_file() else {}
    moments = read_json(run / "moments.json")
    episode = str(moments.get("episode") or rj.get("episode") or "")
    health, health_motivo = _saude_episodio(c, episode, rj.get("health"))
    return {"moments": moments, "pool": pool, "nota_metrics": nota.get("metrics"),
            "model": nota.get("model"), "health": health, "health_motivo": health_motivo,
            "idx": _indice_unidades(c, episode)}


def regerar(c, atual: tuple[str, Path, dict] | None = None, falhas: dict[str, str] | None = None) -> Path:
    """Regera o moments.md inteiro: último run de cada episódio (o `atual`, ainda em memória, se dado) + falhas no cabeçalho."""
    from core import campaign_cfg
    from core.moments_doc import ultimo_run_por_episodio
    p = caminho(c)
    if p.exists() and not _do_swarm(p):
        raise SystemExit(f"ERRO: {p} existe e não tem o cabeçalho 'Gerado: ... swarm'; não vou sobrescrever. Renomeie ou mova esse arquivo.")
    runs = ultimo_run_por_episodio(c)
    docs: dict[str, dict] = {ep: _carregar_run(c, d) for ep, d in runs.items() if not (atual and ep == atual[0])}
    nomes = {ep: d.name for ep, d in runs.items()}
    if atual:
        docs[atual[0]] = atual[2]
        nomes[atual[0]] = atual[1].name
    lo, hi, _alvo = campaign_cfg.banda_dur(c)              # banda da campanha no check (d) do G11
    _gravar(p, render(dict(sorted(docs.items())), c.name, nomes, falhas, banda=(lo, hi)))
    return p


def run(ctx: Ctx) -> dict:
    import time
    from core import log as clog
    clog.step("iniciando moments_md")
    t0 = time.perf_counter()
    nota = ctx.inputs["nota"]
    moments = []
    por_medida = {cd["id"]: cd["medidas"] for cd in nota["candidates"] if cd.get("medidas")}   # medidas viajam no item da nota (sem fase/input próprios)
    for rank, cd in enumerate(nota["candidates"], 1):               # todos, na ordem da nota (nulos no fim); o usuário escolhe os ids depois
        m = dict(cd["moment"])
        score = m.get("score")
        if score is None:
            score = (cd.get("retention") or {}).get("score")
        if score is not None:
            m["score"] = round(float(score), 4)
        m.update(id=cd["id"], rank=rank)
        m["flags"] = {"nota": cd.get("nota"), "motivo": cd.get("motivo"), "sem_nota_ia": bool(cd.get("sem_nota_ia")), "origem": cd.get("origem"),
                      "riscos": [r["code"] for r in cd["risks"]], "retencao": (cd.get("retention") or {}).get("score"), "gancho": (m.get("flags") or {}).get("gancho"),
                      "trilha": cd.get("trilha") or (m.get("flags") or {}).get("trilha"),   # RF9: ausente em run legado (não inventar)
                      "split_resgate": (m.get("flags") or {}).get("split_resgate"),         # RF9: beat do bloco contíguo do resgate
                      "split_fronteira": (m.get("flags") or {}).get("split_fronteira"),     # RF9.1: "frase" | "chunk"
                      "parent_span": (m.get("flags") or {}).get("parent_span")}             # RF9.1: span do arco pai (pai fora da fusão)
        if por_medida.get(cd["id"]):
            m["flags"]["medidas"] = por_medida[cd["id"]]
        if cd.get("sinais") is not None:
            m["flags"]["sinais"] = cd["sinais"]
        if cd.get("lore_dep") is not None:
            m["flags"]["lore_dep"] = cd["lore_dep"]  # RF3: exposto no moments.md (ausente = não avaliado, nunca presumir 0)
        if cd.get("nota_eixos") is not None:
            m["flags"]["nota_eixos"] = cd["nota_eixos"]  # RF10a: eixos que derivaram a nota (ausente = nota legada/sem nota)
        if cd.get("viewer_promise") is not None:
            m["flags"]["viewer_promise"] = cd["viewer_promise"]
            for k in ("viewer_effect", "promise_1s", "payoff_proof", "context_ok"):
                if k not in m and cd["viewer_promise"].get(k) is not None:
                    m[k] = cd["viewer_promise"][k]
            if "context_note" not in m and cd["viewer_promise"].get("context_note"):
                m["context_note"] = cd["viewer_promise"]["context_note"]
        moments.append(m)
    method = {"name": "swarm", "version": "4", "executor": "swarm", "prompt_sha1": None,
              "params": {"t_min": ctx.params["t_min"], "nota_model": nota.get("model")}}
    doc = make_moments_doc(ctx.c.transcript(ctx.episode).stem, ctx.units_key, method, moments)
    errs = validate_moments_doc(doc, ctx.idx, min_dur=0.0, max_dur=1e9, hook_max=HOOK_MAX_S + HOOK_TOL_S)
    if errs:
        clog.warn(f"moments_md: {len(errs)} aviso(s) de validação (momentos mantidos na lista)", primeiros=errs[:3])
    md = None
    if ctx.run_dir is not None:
        from core.atomicio import read_json
        rj = ctx.run_dir / "run.json"
        run_health = read_json(rj).get("health") if rj.is_file() else None
        health, health_motivo = _saude_episodio(ctx.c, ctx.episode, run_health)
        extra = {"moments": doc, "pool": ctx.inputs.get("pool"), "nota_metrics": nota.get("metrics"), "model": nota.get("model"),
                 "health": health, "health_motivo": health_motivo, "idx": ctx.idx}
        md = str(regerar(ctx.c, (ctx.episode, ctx.run_dir, extra)))
    dt = time.perf_counter() - t0
    clog.step(f"moments_md concluído: {len(moments)} momentos" + (f" -> {md}" if md else ""))
    clog.metric("phase_duration_s", round(dt, 3), phase="moments", moments=len(moments))
    return {"schema": "moments_md/1", "n_moments": len(moments), "ids": [m["id"] for m in moments], "md": md, "_files": {"moments.json": doc}}
