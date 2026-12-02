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


def cmd_llm_prepare(a) -> None:
    c = Campaign.find(a.campaign)
    _, idx = units_for(c, a.episode)
    cuts = llc.read_cuts(llc.find_llc(c.raw)) if llc.find_llc(c.raw) else []
    run_dir = c.new_run_dir("llm")
    prompt = llm.render_prompt(a.t_min)
    write_text(run_dir / "prompt.md", prompt)
    write_text(run_dir / "llm_input.md", llm.build_input(idx, cuts, a.t_min, read_json(c.transcript(a.episode)).get("duration"),
                                                         _approved_examples(c, idx) + _taste_examples(c, idx)))
    write_json(run_dir / "llm_meta.json", {"t_min": a.t_min, "top": a.top, "prompt_sha1": sha1_text(prompt)}, indent=1)
    print(f"{run_dir.name}\n  prompt:  {run_dir / 'prompt.md'}\n  entrada: {run_dir / 'llm_input.md'}\n"
          f"  saída esperada: {run_dir / 'llm_raw.json'}  (depois: llm-ingest --run {run_dir.name})")


def cmd_llm_ingest(a) -> None:
    c = Campaign.find(a.campaign)
    t0 = time.perf_counter()
    ures, idx = units_for(c, a.episode)
    run_dir = c.runs / a.run
    meta = read_json(run_dir / "llm_meta.json")
    raw = llm.parse_raw((run_dir / "llm_raw.json").read_text(encoding="utf-8-sig"))
    moments, stats = llm.ingest(idx, raw, t_min=meta["t_min"], top=meta["top"])
    method = {"name": "llm", "version": llm.VERSION, "executor": a.executor, "prompt_sha1": meta["prompt_sha1"],
              "params": {"t_min": meta["t_min"], "top": meta["top"], "descartes": {k: v for k, v in stats.items() if k != "erros"}}}
    _save_run(c, run_dir, ures, method, moments, a.executor, Path(llm.__file__), time.perf_counter() - t0,
              {"descartes": {k: v for k, v in stats.items() if k != "erros"}})
    print(f"{a.run}: {len(moments)} válidos de {stats['recebidos']} | descartes: "
          f"{ {k: v for k, v in stats.items() if k not in ('erros', 'recebidos')} }")
    for e in stats["erros"][:8]:
        print("  descartado:", e)
    return {"run": a.run, "validos": len(moments), "recebidos": stats["recebidos"],
            "descartes": {k: v for k, v in stats.items() if k not in ("erros", "recebidos")}}


def register(sub) -> None:
    sp = sub.add_parser("find"); add_campaign_args(sp); sp.set_defaults(fn=cmd_find)
    sp.add_argument("--method", choices=["heuristic", "legacy"], required=True)
    sp.add_argument("--t-min", type=float, default=None, help="padrão: t_min da campanha (0 = episódio inteiro)")
    sp.add_argument("--top", type=int, default=10)
    sp.add_argument("--exclude-chapter", default="", help="regex de capítulo do yt_meta a excluir (faixas fixas da campanha ficam em <campanha>/exclusoes.json)")
    sp = sub.add_parser("llm-prepare"); add_campaign_args(sp); sp.set_defaults(fn=cmd_llm_prepare)
    sp.add_argument("--t-min", type=float, default=434.0); sp.add_argument("--top", type=int, default=10)
    sp = sub.add_parser("llm-ingest"); add_campaign_args(sp); sp.set_defaults(fn=cmd_llm_ingest)
    sp.add_argument("--run", required=True); sp.add_argument("--executor", default="subagente")
