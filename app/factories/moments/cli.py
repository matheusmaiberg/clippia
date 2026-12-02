"""Comandos da factory moments: find, llm-prepare, llm-ingest (descoberta de momentos -> runs/<id>/moments.json)."""
from __future__ import annotations

import re
import time
from pathlib import Path

from core.atomicio import read_json, write_json, write_text
from core.cliargs import add_campaign_args
from core.contracts import UnitIndex, make_moments_doc, validate_moments_doc
from core.experiment import log_run
from core.hashing import sha1_text
from core.paths import Campaign
from core.units_index import units_for
from factories import stages  # noqa: F401  (registra o estágio units, usado por units_for)
from ..sources import llc
from . import heuristic, legacy, llm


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
              script: Path, wall_s: float, extra_metrics: dict | None = None) -> None:
    idx = UnitIndex.from_doc(units_res.load())
    doc = make_moments_doc(c.transcript().stem, units_res.key, method, moments)
    errs = validate_moments_doc(doc, idx)
    if errs:
        raise SystemExit("moments.json inválido:\n  " + "\n  ".join(errs))
    write_json(run_dir / "moments.json", doc, indent=1)
    log_run(c.registro, run_id=run_dir.name, method=method["name"], script=script, out_path=(run_dir / "moments.json").relative_to(c.root),
            params=method["params"], inputs_sha1={"units_key": units_res.key}, executor=executor, wall_s=wall_s,
            metrics={"n_moments": len(moments), **(extra_metrics or {})})


def resolve_t_min(explicit: float | None, policy) -> float:
    """`--t-min` explícito é soberano; sem ele vale o da campanha (0 = episódio inteiro). Nunca 434 legado."""
    return float(explicit) if explicit is not None else float(policy.t_min)


def cmd_find(a) -> None:
    from core.policy import FilePolicy

    c = Campaign.find(a.campaign)
    t0 = time.perf_counter()
    t_min = resolve_t_min(a.t_min, FilePolicy().load(c))
    ures, idx = units_for(c, a.episode)
    exclude = _chapter_ranges(c, a.exclude_chapter)
    params = {"t_min": t_min, "top": a.top, "exclude_ranges": exclude}
    if a.method == "heuristic":
        params |= {"min_dur": 25.0, "max_dur": 60.0, "weights": heuristic.WEIGHTS}
        moments = heuristic.find_moments(idx, min_dur=25.0, max_dur=60.0, t_min=t_min, exclude=exclude, top=a.top)
        ver, script = heuristic.VERSION, Path(heuristic.__file__)
    else:
        cands = read_json(c.runs / "candidatos_pre.json")
        moments = [m for m in legacy.find_moments(idx, cands, t_min=t_min, top=a.top)
                   if not any(m["start"] < r1 and r0 < m["end"] for r0, r1 in exclude)]
        ver, script = legacy.VERSION, Path(legacy.__file__)
    method = {"name": a.method, "version": ver, "executor": "codigo", "prompt_sha1": None, "params": params}
    run_dir = c.new_run_dir(a.method)
    _save_run(c, run_dir, ures, method, moments, "codigo", script, time.perf_counter() - t0)
    print(f"{run_dir.name}: {len(moments)} momentos -> {run_dir / 'moments.json'}")
    for m in moments:
        print(f"  #{m['rank']:>2} {m['start']:7.1f}–{m['end']:7.1f} ({m['end']-m['start']:4.1f}s) {m['hook'][:70]}")
    return {"run": run_dir.name, "momentos": len(moments), "arquivo": str(run_dir / "moments.json"),
            "top": [{"id": m.get("id", ""), "inicio": round(m["start"], 2), "fim": round(m["end"], 2),
                     "hook": m["hook"][:80]} for m in moments[:a.top]]}


def _approved_examples(c: Campaign, idx: UnitIndex) -> list[str]:
    """Clipes já montados e aprovados (cuts/C##/_fontes/clip.json) como exemplos de estrutura, em IDs de unidade."""
    out = []
    for p in sorted((c.root / "cuts").glob("C*/_fontes/clip.json")):
        s = read_json(p)
        if not s.get("aprovado"):          # só clipes que o usuário aprovou viram exemplo
            continue
        spans = []
        for a0, a1 in s.get("segments", []):
            ks = [k for k, u in enumerate(idx.units) if u.start >= a0 - 0.2 and u.end <= a1 + 0.2]
            if ks:
                spans.append(f"{idx.units[ks[0]].uid}–{idx.units[ks[-1]].uid}")
        out.append(f"- {s.get('id', p.parent.parent.name)} «{s.get('nome', '')}»: trechos na ordem {' + '.join(spans)}; texto na tela: {' / '.join(s.get('hook', []))}")
    return out


def _taste_examples(c: Campaign, idx: UnitIndex, per_grade: int = 4) -> list[str]:
    """Notas do usuário nos trechos CRUS (avaliacao/rotulos.jsonl): o que ele aprovou e o que recusou, para calibrar o gosto."""
    from core.atomicio import read_jsonl
    rows = list(read_jsonl(c.rotulos))
    out = ["", "## Notas do usuário em trechos CRUS (contíguos, sem montagem): 2 = cortaria, 0 = não. Muito trecho forte levou 0 por faltar gancho/desfecho."]
    # recortes que DEPOIS viraram clipe (cuts/C##) não podem aparecer como 'recusou': a publicação contradisse a nota (C01 e C03: nota 0 e as maiores views)
    made = []
    for cj in (c.root / "cuts").glob("C*/_fontes/clip.json"):
        segs = read_json(cj).get("segments", [])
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
    """Valida que o episódio existe e tem transcrição pronta antes de gerar lotes.

    Devolve o caminho de <campanha>/transcricao/<episode>.json ou encerra com
    mensagem clara dizendo para rodar `transcribe` primeiro.
    """
    ep = c.transcript(episode)
    if not ep.exists():
        raise SystemExit(
            f"episódio {episode!r} sem transcrição pronta em {c.transcricao}:\n"
            f"  falta {ep.name}\n"
            f"  rode primeiro: clippia transcribe --campaign {c.name} --episode {episode}"
        )
    return ep


def cmd_llm_prepare(a) -> None:
    c = Campaign.find(a.campaign)
    if a.check:
        _verifica_episodio(c, a.episode)
        print(f"check OK: {c.name}/{a.episode} tem transcrição pronta ({c.transcript(a.episode)})")
    _, idx = units_for(c, a.episode)
    cuts = llc.read_cuts(llc.find_llc(c.raw)) if llc.find_llc(c.raw) else []
    run_dir = c.new_run_dir("llm")
    prompt = llm.render_prompt(a.t_min)
    write_text(run_dir / "prompt.md", prompt)

    duration = read_json(c.transcript(a.episode)).get("duration")
    batch_s = a.batch_min * 60.0
    batches = _split_batches(idx, batch_s)

    examples = _approved_examples(c, idx) + _taste_examples(c, idx)
    batch_meta: list[dict] = []
    for bidx, batch_units, b_start, b_end in batches:
        batch_idx = UnitIndex(batch_units)
        batch_input = llm.build_input(batch_idx, cuts, a.t_min, duration, examples)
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
        "t_min": a.t_min,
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
    c = Campaign.find(a.campaign)
    t0 = time.perf_counter()
    ures, idx = units_for(c, a.episode)
    run_dir = c.runs / a.run
    meta = read_json(run_dir / "llm_meta.json")

    # Se existe llm_raw.json (modo legado, um lote), processa normalmente.
    raw_legacy = run_dir / "llm_raw.json"
    if raw_legacy.exists():
        raw = llm.parse_raw(raw_legacy.read_text(encoding="utf-8-sig"))
        moments, stats = llm.ingest(idx, raw, t_min=meta["t_min"], top=meta["top"])
        method = {"name": "llm", "version": llm.VERSION, "executor": a.executor, "prompt_sha1": meta["prompt_sha1"],
                  "params": {"t_min": meta["t_min"], "top": meta["top"], "descartes": {k: v for k, v in stats.items() if k != "erros"}}}
        _save_run(c, run_dir, ures, method, moments, a.executor, Path(llm.__file__), time.perf_counter() - t0,
                  {"descartes": {k: v for k, v in stats.items() if k not in ("erros", "recebidos")}})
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
        moments, stats = llm.ingest(idx, raw, t_min=t_min, top=top_global)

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
    errs = validate_moments_doc(doc, idx)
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


def register(sub) -> None:
    sp = sub.add_parser("find"); add_campaign_args(sp); sp.set_defaults(fn=cmd_find)
    sp.add_argument("--method", choices=["heuristic", "legacy"], required=True)
    sp.add_argument("--t-min", type=float, default=None, help="padrão: t_min da campanha (0 = episódio inteiro)")
    sp.add_argument("--top", type=int, default=10)
    sp.add_argument("--exclude-chapter", default="", help="regex de capítulo do yt_meta a excluir (faixas fixas da campanha ficam em <campanha>/exclusoes.json)")
    sp = sub.add_parser("llm-prepare"); add_campaign_args(sp); sp.set_defaults(fn=cmd_llm_prepare)
    sp.add_argument("--check", action="store_true", help="valida episódio e transcrição antes de gerar os lotes e resume ao final")
    sp.add_argument("--t-min", type=float, default=434.0); sp.add_argument("--top", type=int, default=10)
    sp.add_argument("--batch-min", type=int, default=20, help="tamanho do lote em minutos (padrão: 20)")
    sp = sub.add_parser("llm-ingest"); add_campaign_args(sp); sp.set_defaults(fn=cmd_llm_ingest)
    sp.add_argument("--run", required=True); sp.add_argument("--executor", default="subagente")
