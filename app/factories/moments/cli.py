"""Comandos da factory moments: find, llm-prepare, llm-ingest (descoberta de momentos -> runs/<id>/moments.json)."""
from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from core import log as logevt
from core.atomicio import read_json, read_jsonl, write_json, write_text
from core.cliargs import add_campaign_args
from core.contracts import UnitIndex, make_moments_doc, validate_moments_doc
from core.experiment import log_run
from core.hashing import sha1_json, sha1_text
from core.paths import Campaign
from core.policy import FilePolicy, resolve_t_min
from core.settings import load as settings
from core.units_index import units_for
from factories import stages  # noqa: F401  (registra o estágio units, usado por units_for)
from ..sources import llc
from . import heuristic, legacy, llm


def _validar_nome(valor: str, flag: str) -> str:
    """--run/--feedback são NOMES dentro de runs/, não caminhos: barram '..' e separadores."""
    v = str(valor or "").strip()
    if not v or v in (".", "..") or ".." in Path(v).parts or Path(v).name != v or "\\" in v or "/" in v:
        raise SystemExit(f"{flag} {valor!r} inválido: use só o nome (sem separadores de pasta e sem '..')")
    return v


def _chapter_ranges(c: Campaign, pattern: str | None) -> list[tuple[float, float]]:
    meta = c.transcricao / "yt_meta.json"
    if not pattern or not meta.exists():
        return []
    chs = read_json(meta).get("chapters") or []
    out = []
    for k, ch in enumerate(chs):
        if re.search(pattern, ch["title"], re.I):
            end = chs[k + 1]["start_time"] if k + 1 < len(chs) else 1e9
            out.append((float(ch["start_time"]), float(end)))
    return out


def _save_run(c: Campaign, run_dir: Path, units_res, method: dict, moments: list[dict], executor: str,
              script: Path, wall_s: float, extra_metrics: dict | None = None,
              min_dur: float = 25.0, max_dur: float = 60.0, episode: str = "") -> None:
    idx = UnitIndex.from_doc(units_res.load())
    doc = make_moments_doc(c.transcript(episode).stem, units_res.key, method, moments)
    errs = validate_moments_doc(doc, idx, min_dur=min_dur, max_dur=max_dur)
    if errs:
        raise SystemExit("moments.json inválido:\n  " + "\n  ".join(errs))
    write_json(run_dir / "moments.json", doc, indent=1)
    log_run(c.registro, run_id=run_dir.name, method=method["name"], script=script, out_path=(run_dir / "moments.json").relative_to(c.root),
            params=method["params"], inputs_sha1={"units_key": units_res.key}, executor=executor, wall_s=wall_s,
            metrics={"n_moments": len(moments), **(extra_metrics or {})})


# `resolve_t_min` é reexportado de core.policy para não quebrar callers de moments.cli.
def _subjects(c: Campaign) -> list[str]:
    """Nomes da campanha para o gancho (falantes + aliases). Nenhum modelo envolvido."""
    from core import campaign_cfg
    cfg = campaign_cfg.load(c)
    vals = list(cfg.get("falantes") or [])
    aliases = cfg.get("speaker_aliases") or {}
    vals += list(aliases.values()) if isinstance(aliases, dict) else []
    return list(dict.fromkeys(str(v).strip() for v in vals if str(v).strip()))


def _load_feedback(c: Campaign, a, episode: str) -> tuple[dict | None, dict]:
    """Lê `runs/erros.jsonl` (padrão) ou `--feedback` e devolve (feedback, metadados para o experimento).

    `--no-feedback` desliga. A auditoria nunca escolhe o momento: só bloqueia o que já falhou por ERRO
    objetivo e desconta pontos do que gerou AVISO. O portão humano continua soberano.
    """
    if getattr(a, "no_feedback", False):
        return None, {"ligado": False, "motivo": "--no-feedback"}
    raw_path = c.runs / (_validar_nome(a.feedback, "--feedback") if getattr(a, "feedback", "") else "erros.jsonl")
    lidos = [read_json(raw_path)] if raw_path.suffix == ".json" and raw_path.exists() else list(read_jsonl(raw_path))
    rows = [r for r in lidos if isinstance(r, dict) and (not r.get("episode") or r["episode"] == episode)]
    fb = heuristic.normalize_feedback(rows)
    meta = {"ligado": True, "arquivo": str(raw_path), "registros": fb["n"],
            "bloqueio": fb["bloqueio"], "uids_bloqueados": len(fb["bloquear_uids"]),
            "trechos_bloqueados": len(fb["bloquear_trechos"]),
            "codigos_penalizados": sorted(fb["penalizar_codigos"]), "sha1": sha1_json(rows)}
    if rows:
        print(f"  feedback de erros: {len(rows)} registro(s) de {raw_path.name} · "
              f"{len(fb['bloquear_uids'])} uid(s) e {len(fb['bloquear_trechos'])} trecho(s) bloqueados; "
              f"{len(fb['penalizar_codigos'])} código(s) penalizados")
    return fb, meta


def _load_signals(c, a, idx) -> dict | None:
    """Motor de áudio (gritos/reações) do episódio, se a campanha ativou. `--no-signals` desliga; `--signals` força mesmo sem opt-in."""
    if getattr(a, "no_signals", False):
        return None
    from . import signals as S

    doc = S.load(c, a.episode, idx)
    if doc is None and getattr(a, "signals", False):
        if not S.wav_for(c, a.episode).exists():
            print(f"  motor de áudio: wav ausente ({S.wav_for(c, a.episode)}); seguindo só com texto")
            return None
        doc = S.load(c, a.episode, idx, params={"ativado": True})
    if doc:
        d = S.describe(doc)
        print(f"  motor de áudio: {d['gritos']} grito(s), {d['reacoes']} reação(ões) em {d['unidades']} unidades (base {d['base_db']} dB)")
    return doc


def _parse_top(valor: Any) -> int | None:
    """`--top all` (ou 0/negativo) = sem teto; inteiro positivo = teto."""
    if isinstance(valor, int):
        return valor if valor > 0 else None
    s = str(valor or "").strip().lower()
    if s in ("all", "tudo", "*", "0", ""):
        return None
    try:
        n = int(s)
    except ValueError:
        raise SystemExit(f"--top {valor!r} inválido: use um inteiro ou 'all'")
    return n if n > 0 else None


def _clip_used_ranges(c: Campaign) -> list[tuple[float, float]]:
    """Trechos já viraram clipe (cortes/<id>/<metadados>/clip.json), para novidade entre runs."""
    from core.cliplayout import scan_clips
    meta = settings().naming.clipes["metadados"]
    out: list[tuple[float, float]] = []
    for cr in scan_clips(c.root):
        spec_path = cr.folder / meta / "clip.json"
        if spec_path.exists():
            spec = read_json(spec_path)
            for seg in spec.get("segments") or []:
                if isinstance(seg, (list, tuple)) and len(seg) == 2:
                    out.append((float(seg[0]), float(seg[1])))
    return out


def _run_used_ranges(c: Campaign) -> list[tuple[float, float]]:
    """Momentos propostos por runs anteriores (histórico), para não repetir entre duas execuções."""
    out: list[tuple[float, float]] = []
    for p in sorted(c.runs.glob("*/moments.json")):
        try:
            for m in read_json(p).get("moments") or []:
                out.append((float(m["start"]), float(m["end"])))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def cmd_find(a) -> None:
    from core.policy import FilePolicy
    from core import campaign_cfg

    c = Campaign.find(a.campaign)
    t0 = time.perf_counter()
    t_min = resolve_t_min(a.t_min, FilePolicy().load(c))
    lo, hi, alvo = campaign_cfg.banda_dur(c)              # banda da campanha (fonte única); sem config = 25–60/alvo 60
    tem_banda = campaign_cfg.banda_configurada(c)
    ures, idx = units_for(c, a.episode)
    exclude = _chapter_ranges(c, a.exclude_chapter)
    subjects = _subjects(c)
    feedback, fb_meta = _load_feedback(c, a, a.episode)
    from . import signals as _S
    sig_doc = _load_signals(c, a, idx)
    sig_marks = _S.marks(sig_doc)
    top = _parse_top(a.top)
    params = {"t_min": t_min, "top": top if top is not None else "all", "exclude_ranges": exclude,
              "subjects": subjects, "quality": a.method in ("heuristic", "phrases"), "feedback": fb_meta,
              "signals": _S.describe(sig_doc)}
    if a.method == "phrases":
        from . import mining
        # A mineração por frase tem janela própria (22–60 s); com a banda da campanha, usa a dela.
        p_lo, p_hi, p_alvo = (lo, hi, alvo) if tem_banda else (mining.DUR_MIN, mining.DUR_MAX, None)
        used = []
        if getattr(a, "exclude_used", False) or getattr(a, "novelty", False):
            used = _clip_used_ranges(c) + _run_used_ranges(c)
        re_w = _S.config(c).get("peso_reacao")
        params |= {"min_score": a.min_score, "max_per_beat": a.max_per_beat,
                   "max_per_beat_frac": a.max_per_beat_frac, "max_outro_frac": a.max_outro_frac,
                   "block_s": a.coverage, "exclude_used": a.exclude_used, "novelty": a.novelty,
                   "cold_open": a.cold_open, "min_dur": p_lo, "max_dur": p_hi,
                   "used_ranges": len(used), "weights": mining.WEIGHTS, "reacao_weight": re_w}
        if tem_banda:
            params["dur_alvo"] = p_alvo
        moments, met = mining.find_phrases(
            idx, min_dur=p_lo, max_dur=p_hi, dur_alvo=p_alvo, t_min=t_min, exclude=exclude,
            top=top, min_score=a.min_score, subjects=subjects, signals=sig_marks,
            used_ranges=used, novelty=a.novelty, exclude_used=a.exclude_used,
            max_per_beat=a.max_per_beat, max_per_beat_frac=a.max_per_beat_frac,
            max_outro_frac=a.max_outro_frac, block_s=a.coverage, cold_open=a.cold_open,
            wav=_S.wav_for(c, a.episode) if hasattr(_S, "wav_for") else None,
            reacao_weight=re_w)
        ver, script = mining.VERSION if hasattr(mining, "VERSION") else "1", Path(mining.__file__)
        method = {"name": "phrases", "version": ver, "executor": "codigo", "prompt_sha1": None,
                  "params": params}
        logevt.step("mineração por frase executada", unidades=len(idx.units), t_min=t_min,
                    candidatos=met["candidatos"], selecionados=met["selecionados"])
        run_dir = c.new_run_dir("phrases")
        _save_run(c, run_dir, ures, method, moments, "codigo", script, time.perf_counter() - t0,
                  {k: v for k, v in met.items() if k not in ("beats",)}, min_dur=p_lo,
                  max_dur=p_hi, episode=a.episode)
        logevt.step("run salvo", run=run_dir.name, momentos=len(moments))
        print(f"{run_dir.name}: {len(moments)} momentos (de {met['candidatos']} frases candidatas) -> {run_dir / 'moments.json'}")
        print(f"  beats: {met['beats']} | duração mediana {met['duracao_mediana']}s | VAD {'on' if met['vad'] else 'off'}")
        for m in moments:
            print(f"  #{m['rank']:>3} {m['start']:7.1f}-{m['end']:7.1f} ({m['end']-m['start']:4.1f}s) [{m['category']}] {m['id']} {m['hook'][:56]}")
        return {"run": run_dir.name, "momentos": len(moments), "candidatos": met["candidatos"],
                "arquivo": str(run_dir / "moments.json"), "beats": met["beats"],
                "duracao_mediana": met["duracao_mediana"], "vad": met["vad"],
                "top": [{"id": m["id"], "inicio": round(m["start"], 2), "fim": round(m["end"], 2),
                         "category": m["category"], "overlay": m.get("overlay", [])} for m in moments[:10]]}
    if a.method == "heuristic":
        re_w = _S.config(c).get("peso_reacao")
        params |= {"min_dur": lo, "max_dur": hi, "weights": heuristic.WEIGHTS, "reacao_weight": re_w}
        if tem_banda:
            params["dur_alvo"] = alvo
        top_int = top if top is not None else 10
        moments = heuristic.find_moments(idx, min_dur=lo, max_dur=hi, dur_alvo=alvo, t_min=t_min, exclude=exclude,
                                         top=top_int, subjects=subjects, feedback=feedback, signals=sig_marks,
                                         reacao_weight=re_w)
        ver, script = heuristic.VERSION, Path(heuristic.__file__)
    else:
        cands = read_json(c.runs / "candidatos_pre.json")
        top_int = top if top is not None else 10
        moments = [m for m in legacy.find_moments(idx, cands, t_min=t_min, top=top_int)
                   if not any(m["start"] < r1 and r0 < m["end"] for r0, r1 in exclude)]
        ver, script = legacy.VERSION, Path(legacy.__file__)
    method = {"name": a.method, "version": ver, "executor": "codigo", "prompt_sha1": None, "params": params}
    logevt.step("heurística executada", metodo=a.method, versao=ver, unidades=len(idx.units),
                t_min=t_min, feedback=fb_meta.get("arquivo") or fb_meta.get("motivo") or None,
                registros=fb_meta.get("registros"), bloqueio=fb_meta.get("bloqueio"))
    run_dir = c.new_run_dir(a.method)
    _save_run(c, run_dir, ures, method, moments, "codigo", script, time.perf_counter() - t0,
              min_dur=lo, max_dur=hi, episode=a.episode)
    logevt.step("run salvo", run=run_dir.name, momentos=len(moments))
    for m in moments:
        logevt.info("momento", id=m.get("id", ""), inicio=round(m["start"], 2), fim=round(m["end"], 2),
                    gancho=m["hook"][:80])
    print(f"{run_dir.name}: {len(moments)} momentos -> {run_dir / 'moments.json'}")
    for m in moments:
        print(f"  #{m['rank']:>2} {m['start']:7.1f}–{m['end']:7.1f} ({m['end']-m['start']:4.1f}s) {m['hook'][:70]}")
    return {"run": run_dir.name, "momentos": len(moments), "arquivo": str(run_dir / "moments.json"),
            "top": [{"id": m.get("id", ""), "inicio": round(m["start"], 2), "fim": round(m["end"], 2),
                     "hook": m["hook"][:80]} for m in moments[:(top or 10)]]}


def _approved_examples(c: Campaign, idx: UnitIndex) -> list[str]:
    """Clipes já montados e aprovados (cortes/<id>/<metadados>/clip.json) como exemplos de estrutura, em IDs de unidade."""
    from core.cliplayout import scan_clips
    out = []
    meta = settings().naming.clipes["metadados"]
    for cr in scan_clips(c.root):
        spec_path = cr.folder / meta / "clip.json"
        if not spec_path.exists():
            continue
        s = read_json(spec_path)
        if not s.get("aprovado"):          # só clipes que o usuário aprovou viram exemplo
            continue
        spans = []
        for a0, a1 in s.get("segments", []):
            ks = [k for k, u in enumerate(idx.units) if u.start >= a0 - 0.2 and u.end <= a1 + 0.2]
            if ks:
                spans.append(f"{idx.units[ks[0]].uid}–{idx.units[ks[-1]].uid}")
        out.append(f"- {s.get('id', cr.folder.name)} «{s.get('nome', '')}»: trechos na ordem {' + '.join(spans)}; texto na tela: {' / '.join(s.get('hook', []))}")
    return out


def _taste_examples(c: Campaign, idx: UnitIndex, per_grade: int = 4) -> list[str]:
    """Notas do usuário nos trechos CRUS (avaliacao/rotulos.jsonl): o que ele aprovou e o que recusou, para calibrar o gosto."""
    from core.atomicio import read_jsonl
    from core.cliplayout import scan_clips
    rows = list(read_jsonl(c.rotulos))
    out = ["", "## Notas do usuário em trechos CRUS (contíguos, sem montagem): 2 = cortaria, 0 = não. Muito trecho forte levou 0 por faltar gancho/desfecho."]
    # recortes que DEPOIS viraram clipe (cortes/<id>) não podem aparecer como 'recusou': a publicação contradisse a nota (C01 e C03: nota 0 e as maiores views)
    made = []
    meta = settings().naming.clipes["metadados"]
    for cr in scan_clips(c.root):
        spec_path = cr.folder / meta / "clip.json"
        if not spec_path.exists():
            continue
        segs = read_json(spec_path).get("segments", [])
        if segs:
            made.append((min(a for a, _ in segs), max(b for _, b in segs)))
    became_clip = lambda r: any(r["start"] < b and a < r["end"] for a, b in made)
    for nota, label in ((2, "cortaria"), (0, "recusou")):
        picked = [r for r in rows if r["nota"] == nota and not (nota == 0 and became_clip(r))][:per_grade]
        for r in picked:
            i, j = idx.first_starting_at_or_after(r["start"]), idx.last_ending_at_or_before(r["end"])
            first = idx.units[i].text[:90] if j >= i else ""
            last = idx.units[j].text[-70:] if j >= i else ""
            out.append(f"- [{label}] {idx.units[i].uid}–{idx.units[j].uid} ({r['end'] - r['start']:.0f} s): «{first} … {last}»")
    out.append("- (trechos crus com nota 0 que depois viraram clipes publicados foram omitidos: a nota do recorte cru não prevê o clipe montado)")
    return out


def _split_batches(idx: UnitIndex, batch_s: float) -> list[tuple[int, list, float, float]]:
    """Divide unidades em lotes por janela de tempo (batch_s segundos), mantendo IDs globais."""
    units = idx.units
    batches: list[tuple[int, list, float, float]] = []
    current: list = []
    current_start: float | None = None
    bidx = 1
    for u in units:
        if not current:
            current_start = u.start
            current = [u]
        elif u.start - current_start >= batch_s:
            batches.append((bidx, current, current_start, current[-1].end))
            bidx += 1
            current = [u]
            current_start = u.start
        else:
            current.append(u)
    if current:
        batches.append((bidx, current, current_start, current[-1].end))
    return batches


def _verifica_episodio(c: Campaign, episode: str) -> Path:
    """Valida que o episódio tem transcrição pronta (plataforma OU Whisper) antes de gerar lotes."""
    from core.units_index import platform_transcript_path

    ep = platform_transcript_path(c, episode)
    if not ep.exists():
        raise SystemExit(
            f"episódio {episode!r} sem transcrição pronta em {c.transcricao}:\n"
            f"  falta {ep.name} (plataforma) ou {c.transcript(episode).name}\n"
            f"  rode primeiro: clippia captions --campaign {c.name} --episode {episode} "
            f"(ou clippia transcribe, se a plataforma não tiver legenda)"
        )
    return ep


def cmd_llm_prepare(a) -> None:
    c = Campaign.find(a.campaign)
    if a.check:
        _verifica_episodio(c, a.episode)
        print(f"check OK: {c.name}/{a.episode} tem transcrição pronta ({_verifica_episodio(c, a.episode)})")
    _, idx = units_for(c, a.episode)
    cuts = llc.read_cuts(llc.find_llc(c.bruto)) if llc.find_llc(c.bruto) else []
    run_dir = c.new_run_dir("llm")
    t_min = resolve_t_min(a.t_min, FilePolicy().load(c))
    prompt = llm.render_prompt(t_min, c)          # com a campanha: a banda de duração entra no prompt
    write_text(run_dir / "prompt.md", prompt)

    from core.units_index import platform_transcript_path

    duration = read_json(platform_transcript_path(c, a.episode)).get("duration")
    batch_s = a.batch_min * 60.0
    batches = _split_batches(idx, batch_s)

    examples = _approved_examples(c, idx) + _taste_examples(c, idx)
    batch_meta: list[dict] = []
    for bidx, batch_units, b_start, b_end in batches:
        batch_idx = UnitIndex(batch_units)
        batch_input = llm.build_input(batch_idx, cuts, t_min, duration, examples)
        batch_file = run_dir / f"llm_input_{bidx:02d}.md"
        write_text(batch_file, batch_input)
        batch_meta.append({
            "batch": bidx,
            "file": batch_file.name,
            "start_s": round(b_start, 3),
            "end_s": round(b_end, 3),
            "n_units": len(batch_units),
            "first_uid": batch_units[0].uid,
            "last_uid": batch_units[-1].uid,
        })

    write_json(run_dir / "llm_meta.json", {
        "t_min": t_min,
        "top": a.top,
        "batch_min": a.batch_min,
        "num_batches": len(batches),
        "batches": batch_meta,
        "prompt_sha1": sha1_text(prompt),
    }, indent=1)

    print(f"{run_dir.name}\n  prompt:  {run_dir / 'prompt.md'}")
    for bm in batch_meta:
        print(f"  entrada: {run_dir / bm['file']}  ({bm['n_units']} unidades, {bm['start_s']:.0f}s–{bm['end_s']:.0f}s)")
    print(f"  saída esperada: {run_dir / 'llm_raw_NN.json'}  (depois: llm-ingest --run {run_dir.name})")

    if a.check:
        print(f"\n  lotes criados: {len(batches)}  ({run_dir / 'llm_input_01.md'} … {run_dir / f'llm_input_{len(batches):02d}.md'})")
        print(f"  preencha cada {run_dir / 'llm_raw_NN.json'} com IDs de unidade (u0001, u0007…), NÃO segundos.")
        print(f"  depois: clippia llm-ingest --campaign {c.name} --episode {a.episode} --run {run_dir.name}")


def cmd_llm_ingest(a) -> None:
    from core import campaign_cfg
    c = Campaign.find(a.campaign)
    t0 = time.perf_counter()
    lo, hi, _alvo = campaign_cfg.banda_dur(c)              # banda da campanha (fonte única); sem config = 25–60
    ures, idx = units_for(c, a.episode)
    run_dir = c.runs / _validar_nome(a.run, "--run")
    meta = read_json(run_dir / "llm_meta.json")

    # Se existe llm_raw.json (modo legado, um lote), processa normalmente.
    raw_legacy = run_dir / "llm_raw.json"
    if raw_legacy.exists():
        raw = llm.parse_raw(raw_legacy.read_text(encoding="utf-8-sig"))
        moments, stats = llm.ingest(idx, raw, t_min=meta["t_min"], top=meta["top"], min_dur=lo, max_dur=hi)
        method = {"name": "llm", "version": llm.VERSION, "executor": a.executor, "prompt_sha1": meta["prompt_sha1"],
                  "params": {"t_min": meta["t_min"], "top": meta["top"], "descartes": {k: v for k, v in stats.items() if k != "erros"}}}
        _save_run(c, run_dir, ures, method, moments, a.executor, Path(llm.__file__), time.perf_counter() - t0,
                  {"descartes": {k: v for k, v in stats.items() if k not in ("erros", "recebidos")}},
                  min_dur=lo, max_dur=hi, episode=a.episode)
        print(f"{a.run}: {len(moments)} válidos de {stats['recebidos']} | descartes: "
              f"{ {k: v for k, v in stats.items() if k not in ('erros', 'recebidos')} }")
        for e in stats["erros"][:8]:
            print("  descartado:", e)
        return {"run": a.run, "validos": len(moments), "recebidos": stats["recebidos"],
                "descartes": {k: v for k, v in stats.items() if k not in ("erros", "recebidos")}}

    # Modo múltiplo lote (--batch-min): consolida todos os llm_raw_NN.json.
    if "batches" not in meta:
        raise SystemExit(f"run {a.run} não é um lote de llm-prepare com --batch-min (sem 'batches' em llm_meta.json) "
                         f"e não tem llm_raw.json. Rode llm-prepare com --batch-min ou crie llm_raw.json.")
    batches = meta["batches"]
    t_min = meta["t_min"]
    top_global = meta["top"]
    all_moments: list[dict] = []
    all_stats = {"recebidos": 0, "invalidos": 0, "hook_nao_literal": 0, "antes_de_t_min": 0,
                 "sobrepostos": 0, "overlay_invalido": 0, "montados": 0, "patrocinio": 0,
                 "hook_longo": 0, "duracao": 0, "erros": []}
    taken: list[tuple[int, int]] = []

    for bm in batches:
        raw_file = run_dir / f"llm_raw_{bm['batch']:02d}.json"
        if not raw_file.exists():
            print(f"  aviso: {raw_file.name} não encontrado, pulando lote {bm['batch']}")
            continue
        raw = llm.parse_raw(raw_file.read_text(encoding="utf-8-sig"))
        moments, stats = llm.ingest(idx, raw, t_min=t_min, top=top_global, min_dur=lo, max_dur=hi)

        # Estatísticas acumuladas
        for k, v in stats.items():
            if k == "erros":
                all_stats["erros"].extend(v)
            elif k != "recebidos":
                all_stats[k] = all_stats.get(k, 0) + v
        all_stats["recebidos"] += stats["recebidos"]

        # Valida sobreposição entre lotes (fora do llm.ingest, que só vê um lote)
        for m in moments:
            i, j = idx.span(m["u_start"], m["u_end"])
            if any(not (j < a or i > b) for a, b in taken):
                all_stats["sobrepostos"] += 1
                all_stats["erros"].append(f"{m['u_start']}-{m['u_end']}: sobrepõe lote anterior")
                continue
            taken.append((i, j))
            all_moments.append(m)

    # Re-rankear globalmente por score (já vem ordenado dentro de cada lote)
    all_moments.sort(key=lambda m: m.get("score", 0), reverse=True)
    kept = all_moments[:top_global]
    for rank, m in enumerate(kept, start=1):
        m["rank"] = rank
        m["id"] = f"m{rank:03d}"

    from core.contracts import make_moments_doc, validate_moments_doc
    doc = make_moments_doc(c.transcript().stem, ures.key,
                           {"name": "llm", "version": llm.VERSION, "executor": a.executor,
                            "prompt_sha1": meta["prompt_sha1"],
                            "params": {"t_min": t_min, "top": top_global, "batch_min": meta["batch_min"],
                                       "num_batches": meta["num_batches"]}},
                           kept)
    errs = validate_moments_doc(doc, idx, min_dur=lo, max_dur=hi)
    if errs:
        raise SystemExit("moments.json inválido:\n  " + "\n  ".join(errs))

    wall_s = time.perf_counter() - t0
    write_json(run_dir / "moments.json", doc, indent=1)
    from core.experiment import log_run
    log_run(c.registro, run_id=run_dir.name, method="llm", script=Path(llm.__file__),
            out_path=(run_dir / "moments.json").relative_to(c.root),
            params={"t_min": t_min, "top": top_global, "batch_min": meta["batch_min"],
                    "num_batches": meta["num_batches"]},
            inputs_sha1={"units_key": ures.key}, executor=a.executor, wall_s=wall_s,
            metrics={"n_moments": len(kept), **{k: v for k, v in all_stats.items() if k != "erros"}})

    print(f"{a.run}: {len(kept)} válidos de {all_stats['recebidos']} | descartes: "
          f"{ {k: v for k, v in all_stats.items() if k not in ('erros', 'recebidos')} }")
    for e in all_stats["erros"][:8]:
        print("  descartado:", e)
    return {"run": a.run, "validos": len(kept), "recebidos": all_stats["recebidos"],
            "descartes": {k: v for k, v in all_stats.items() if k not in ("erros", "recebidos")}}


def cmd_signals(a) -> None:
    """Gera/inspeciona o motor de ÁUDIO (gritos e reações) de um episódio. Não mexe no `find` nem no render."""
    from . import signals as S

    c = Campaign.find(a.campaign)
    _, idx = units_for(c, a.episode)
    params: dict = {"ativado": True}
    if a.gs_db is not None:
        params["gs_db"] = a.gs_db
    if a.rc_db is not None:
        params["rc_db"] = a.rc_db
    doc = S.load(c, a.episode, idx, params=params, force=a.force)
    if doc is None:
        raise SystemExit(f"sem sinais: wav ausente em {S.wav_for(c, a.episode)} (rode `clippia transcribe` ou extraia o wav 16 kHz mono)")
    marks = S.marks(doc)
    base = doc.get("baseline") or {}
    print(f"{c.name}/{a.episode}: base de fala {base.get('base_db')} dB, piso {base.get('floor_db')} dB, zcr {base.get('base_zcr')}")
    print(f"  {doc['resumo']['n_grito']} grito(s) e {doc['resumo']['n_reacao']} reação(ões) em {doc['resumo']['n_unidades']} unidades")
    top = sorted(marks.items(), key=lambda kv: -(kv[1].get("excitacao") or 0))[:a.top]
    for uid, m in top:
        u = idx.units[idx.pos[uid]]
        tag = "GRITO" if m["grito"] else ("reacao" if m["reacao"] else "")
        print(f"  {uid} {u.start:7.1f}–{u.end:7.1f} {m['pico_db']:+5.1f} dB  zcr {m['zcr']:.3f}  {tag:6s} {u.text[:60]}")
    return {"episode": a.episode, "gritos": doc["resumo"]["n_grito"], "reacoes": doc["resumo"]["n_reacao"],
            "unidades": doc["resumo"]["n_unidades"],
            "top": [{"uid": uid, "inicio": round(idx.units[idx.pos[uid]].start, 2), "pico_db": m["pico_db"],
                     "grito": m["grito"], "reacao": m["reacao"], "texto": idx.units[idx.pos[uid]].text[:80]}
                    for uid, m in top]}


def register(sub) -> None:
    sp = sub.add_parser("find"); add_campaign_args(sp); sp.set_defaults(fn=cmd_find)
    sp.add_argument("--method", choices=["phrases", "heuristic", "legacy"], required=True,
                    help="phrases = mineração por frase com beat/cobertura/novidade; heuristic = piso do benchmark; legacy = candidatos_pre")
    sp.add_argument("--t-min", type=float, default=None, help="padrão: t_min da campanha (0 = episódio inteiro)")
    sp.add_argument("--top", default="10", help="inteiro ou 'all' (sem teto; ver --min-score)")
    sp.add_argument("--min-score", type=float, default=0.0, help="[phrases] piso de score (padrão 0)")
    sp.add_argument("--max-per-beat", type=int, default=3, help="[phrases] teto absoluto por categoria (padrão 3)")
    sp.add_argument("--max-per-beat-frac", type=float, default=0.25, help="[phrases] fração máxima por categoria (padrão 0.25)")
    sp.add_argument("--max-outro-frac", type=float, default=0.15, help="[phrases] fração máxima de 'outro' (padrão 0.15)")
    sp.add_argument("--coverage", type=float, default=300.0, help="[phrases] bloco de cobertura em segundos (padrão 300; 0 desliga)")
    sp.add_argument("--exclude-used", action="store_true", help="[phrases] bloqueia trechos já em cortes/C## e em runs anteriores")
    sp.add_argument("--novelty", action="store_true", help="[phrases] desconta score de trechos já usados (sem bloquear)")
    sp.add_argument("--cold-open", action="store_true", help="[phrases] monta o payoff nos primeiros ~2 s (parts)")
    sp.add_argument("--exclude-chapter", default="", help="regex de capítulo do yt_meta a excluir (faixas fixas da campanha ficam em <campanha>/exclusoes.json)")
    gfb = sp.add_mutually_exclusive_group()
    gfb.add_argument("--feedback", default="", help="arquivo errors/1 (.jsonl ou .json); padrão: <campanha>/runs/erros.jsonl")
    gfb.add_argument("--no-feedback", action="store_true", help="ignora a auditoria de erros (ranking só por texto)")
    gsg = sp.add_mutually_exclusive_group()
    gsg.add_argument("--signals", action="store_true", help="força o motor de áudio (gritos/reações) mesmo se a campanha não ativou")
    gsg.add_argument("--no-signals", action="store_true", help="desliga o motor de áudio (ranking só por texto)")
    sp = sub.add_parser("llm-prepare"); add_campaign_args(sp); sp.set_defaults(fn=cmd_llm_prepare)
    sp.add_argument("--check", action="store_true", help="valida episódio e transcrição antes de gerar os lotes e resume ao final")
    sp.add_argument("--t-min", type=float, default=None, help="padrão: t_min da campanha (FilePolicy; 0 = episódio inteiro)"); sp.add_argument("--top", type=int, default=10)
    sp.add_argument("--batch-min", type=int, default=20, help="tamanho do lote em minutos (padrão: 20)")
    sp = sub.add_parser("llm-ingest"); add_campaign_args(sp); sp.set_defaults(fn=cmd_llm_ingest)
    sp.add_argument("--run", required=True); sp.add_argument("--executor", default="subagente")
    sp = sub.add_parser("signals", help="gera/inspeciona o motor de áudio (gritos e reações) do episódio")
    add_campaign_args(sp); sp.set_defaults(fn=cmd_signals)
    sp.add_argument("--force", action="store_true", help="recalcula mesmo com cache")
    sp.add_argument("--top", type=int, default=20)
    sp.add_argument("--gs-db", type=float, default=None, help="excesso de pico (dB) que configura grito")
    sp.add_argument("--rc-db", type=float, default=None, help="excesso de pico (dB) que configura reação")
