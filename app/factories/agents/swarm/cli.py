"""Comandos da factory swarm: swarm-run, swarm-status, swarm-approve (orquestrador de fases do swarm de IA, OpenRouter free + NVIDIA direto).

  clippia swarm-run [--provider openrouter|nvidia] [--until FASE] [--new] [--session-limit N]   # roda o grafo
  clippia swarm-status
  clippia swarm-approve critic [--ids k001,k004]
  clippia swarm-visual [--provider openrouter|nvidia] --video <mp4> [--frames 10]
  clippia swarm-benchmark
  clippia swarm-visual-plan [--provider openrouter|nvidia] --campaign C --clip C24 [--candidates 3]
  clippia swarm-interludes [--provider openrouter|nvidia] --campaign C --clip C24 [--candidates 3] [--new-types 3] [--render]
  clippia swarm-make [--provider openrouter|nvidia] --campaign C [--ids k001,k003 | --clips C24,C25] [--recipe R] [--render] [--visual]
Fases após o portão rodam em modo PROVISÓRIO sem aprovação; `swarm-run --with visual_check` inclui a visão (opcional).
Saída final: <campanha>/runs/<data>_swarm/moments.json (moments/1), consumível por `clip --run <data>_swarm --moment m001`.
"""
from __future__ import annotations

import sys

from core import cliargs
from core.paths import Campaign
from core.policy import FilePolicy, resolve_t_min


def _fail(e: Exception, key: str) -> None:
    from core.llm_client import mask
    print(f"ERRO: {type(e).__name__}: {mask(e, key)}", file=sys.stderr)
    raise SystemExit(1)


def _make_client(c, a):
    from core.llm_setup import make_client
    return make_client(c, a.session_limit, provider=getattr(a, "provider", "openrouter"))


def cmd_run(a) -> None:
    from factories.agents.models import router
    from . import runner
    c = Campaign.find(a.campaign)
    graph = runner.load_graph()
    run = runner.find_run(c, a.run, a.new)
    client, catalog, key = _make_client(c, a)
    print(f"run: {run.name} | provedor: {getattr(a, 'provider', 'openrouter')} | sessão: limite {a.session_limit} requisições | hoje: {client.budget.used_today()}/{client.budget.daily_limit}")
    t_min = resolve_t_min(getattr(a, "t_min", None), FilePolicy().load(c))
    try:
        res = runner.run_graph(c, a.episode, run, graph, client, catalog, router.load_routing(), a.until, with_optional=tuple(x for x in a.with_.split(',') if x), t_min=t_min)
    except SystemExit:
        raise
    except Exception as e:
        _fail(e, key)
    print(f"requisições gastas nesta execução: {res['requests']} | parou em: {res['stopped'] or 'fim do grafo'}")


def cmd_status(a) -> None:
    from . import runner
    c = Campaign.find(a.campaign)
    graph = runner.load_graph()
    run = runner.find_run(c, a.run)
    print(f"run: {run.name}")
    fases = []
    for r in runner.status(c, a.episode, run, graph):
        extra = f" | {r['requisicoes']} req | {', '.join(r['modelos'] or [])}" if r.get("modelos") is not None else ""
        print(f"  {r['id']:14} {r['estado']:14} {('portão: ' + r['portao']) if r.get('portao') else ('portão' if r['gate'] else ''):28}{extra}{' | ' + r['motivo'] if r.get('motivo') else ''}")
        fases.append({"id": r["id"], "estado": r["estado"], "portao": r.get("portao") or ("portão" if r["gate"] else None),
                      "requisicoes": r.get("requisicoes"), "motivo": r.get("motivo")})
    return {"run": run.name, "fases": fases}


def cmd_approve(a) -> None:
    from . import runner
    c = Campaign.find(a.campaign)
    graph = runner.load_graph()
    p = next((x for x in graph["phases"] if x["id"] == a.phase), None)
    if p is None or not p.get("gate"):
        raise SystemExit(f"{a.phase!r} não é uma fase com portão; portões: {[x['id'] for x in graph['phases'] if x.get('gate')]}")
    run = runner.find_run(c, a.run)
    ids = [x.strip() for x in a.ids.split(",") if x.strip()] if a.ids else None
    if ids:
        valid = runner.agent_module(p["agent"]).gate_ids(runner.read_phase(run, a.phase)["data"])
        bad = [i for i in ids if i not in valid]
        if bad:
            raise SystemExit(f"ids inexistentes {bad}; válidos: {valid}")
    ap = runner.write_approval(run, a.phase, ids)
    print(f"portão {a.phase} aprovado em {run.name}: {ap['ids'] or 'todos com veredito aprovado/ajustar'}\nagora: clippia swarm-run")


def cmd_visual(a) -> None:
    import json
    from pathlib import Path
    from core.atomicio import write_json
    from core.units_index import units_for
    from factories import stages  # noqa: F401
    from factories.agents.models import router
    from . import runner
    from .agentes import visual_check
    from .agentes.common import Ctx
    c = Campaign.find(a.campaign)
    mp4 = Path(a.video) if a.video else c.cortes / "C14" / "standard-interludes-b.mp4"
    if not mp4.exists():
        raise SystemExit(f"MP4 não existe: {mp4} (a conferência visual só roda sobre um clipe JÁ renderizado)")
    run = runner.find_run(c, a.run)
    client, catalog, key = _make_client(c, a)
    ures, idx = units_for(c, a.episode)
    ctx = Ctx(c, idx, ures.key, a.episode, client, catalog, router.load_routing(), {}, run_dir=run)
    try:
        doc = visual_check.check_video(ctx, mp4, a.frames)
    except SystemExit:
        raise
    except Exception as e:
        _fail(e, key)
    out = run / f"visual_check_{mp4.parent.name}_{mp4.stem}.json"
    write_json(out, doc, indent=1)
    o = doc["overall"]
    print(f"{mp4.name}: modelo {doc['model']} | {doc['n_quadros']} quadros | cache: {doc['cache']} | veredito {o['verdict']} | marca d'água em todos: {o['watermark_in_all_frames']} | "
          f"texto em inglês: {o['all_text_english']} | cobre rosto/marca: {o['text_covers_face_or_watermark']} | logo de terceiros: {o['third_party_logo']}"
          + "\n" + o.get("summary", "") + f"\n-> {out}")


def cmd_benchmark(a) -> None:
    from pathlib import Path
    from core.paths import PROJECT_ROOT
    from . import benchmark, runner
    c = Campaign.find(a.campaign)
    run = runner.find_run(c, a.run)
    t_min = resolve_t_min(a.t_min, FilePolicy().load(c))
    doc = benchmark.run(c, t_min, PROJECT_ROOT / "docs" / "planejamento" / "06_swarm" / "benchmark-swarm.md", run)
    print(f"benchmark -> {run / 'benchmark.json'} e docs/planejamento/06_swarm/benchmark-swarm.md")
    for rn, r in doc["runs"].items():
        for k in ("clusters_do_finder", "aprovados_ajustar", "pos_fit", "COMBINACAO_aprovados+heuristico"):
            v = r["medidas"].get(k)
            if v:
                print(f"  {rn} {k:34} prata {v['prata']['acertos']}/{v['prata']['total']} | rótulos nota2 {v['rotulos']['nota2_achados']}/{v['rotulos']['nota2_total']} | n={v['duracao'].get('n')} 25-60s={v['duracao'].get('dentro_25_60')}")
    print("inconsistências do gabarito:", len(doc["inconsistencias"]))


def cmd_visual_plan(a) -> None:
    from . import make, runner
    c = Campaign.find(a.campaign)
    run = runner.find_run(c, a.run)
    client, catalog, key = _make_client(c, a)
    ctx = make.make_ctx(c, client, catalog, run, a.episode)
    print(f"{a.clip}: visual_planner | run {run.name} | provedor: {getattr(a, 'provider', 'openrouter')} | sessão: limite {a.session_limit} | hoje: {client.budget.used_today()}/{client.budget.daily_limit}")
    try:
        r = make.write_plan(c, ctx, a.clip, a.candidates, run=run)
    except SystemExit:
        raise
    except Exception as e:
        _fail(e, key)
    st = r["stats"]
    print(f"escolhido: {r['chosen']['model']} | {st['n_itens']} itens, {len(st['elementos'])} elementos, buraco máx. {st['max_gap_s']} s, {r['erros']} erro(s) | requisições: {r['requests']}\n-> {r['spec']}\n-> {r['md']}")


def cmd_interludes(a) -> None:
    from core.atomicio import read_json, write_json
    from . import make, runner
    from .agentes import interlude_designer as ID
    c = Campaign.find(a.campaign)
    run = runner.find_run(c, a.run)
    client, catalog, key = _make_client(c, a)
    ctx = make.make_ctx(c, client, catalog, run, a.episode)
    print(f"swarm-interludes {a.clip} | run {run.name} | provedor: {getattr(a, 'provider', 'openrouter')} | sessão: limite {a.session_limit} | hoje: {client.budget.used_today()}/{client.budget.daily_limit}", flush=True)
    try:
        doc = ID.run_clip(ctx, a.clip, candidates=a.candidates, new_types=a.new_types, run_dir=run, log=lambda *x: print(*x, flush=True))
        if a.render and doc["montagem"]["ok"]:
            print("pré-voo sem ERRO: renderizando (local, sem tokens) ...", flush=True)
            doc["render"] = ID.post_render(ctx, a.clip, run, a.version, log=lambda *x: print(*x, flush=True))
            doc["requisicoes_total"] = client.budget.session
            write_json(run / "interludes_swarm.json", doc, indent=1)
    except SystemExit:
        raise
    except Exception as e:
        _fail(e, key)
    m = doc["montagem"]
    print(f"requisições: {doc['requisicoes_total']} | por fase {doc['requisicoes_por_fase']} | tipos aceitos {[n for n, t in doc['tipos_novos'].items() if t['aceito']]} | recusados {[n for n, t in doc['tipos_novos'].items() if not t['aceito']]} | "
          f"pré-voo ok: {m['ok']}", flush=True)
    print(f"-> {m['spec']}")
    print(f"-> {run / 'interludes_swarm.json'}")
    if doc.get("render"):
        print("render:", doc["render"]["render"].get("mp4") or doc["render"]["render"].get("falha"))


def cmd_make_mass(a) -> None:
    """swarm-make --recipes standard,standard-interludes: por clipe, standard + interlúdios (catálogo) + post.md + score + sheet; resumo em runs/<data>_make/RESULTADO.md."""
    from datetime import datetime
    from core.llm_client import mask
    from . import make, runner
    c = Campaign.find(a.campaign)
    runner.validate_run(a.run)
    run = (c.runs / a.run) if a.run else c.runs / f"{datetime.now():%Y%m%d}_make"
    run.mkdir(parents=True, exist_ok=True)
    client, catalog, key = _make_client(c, a)
    print(f"swarm-make (massa) | run {run.name} | provedor: {getattr(a, 'provider', 'openrouter')} | sessão: limite {a.session_limit} | hoje: {client.budget.used_today()}/{client.budget.daily_limit}", flush=True)
    ctx = make.make_ctx(c, client, catalog, run, a.episode)
    results = []
    for cid in [x.strip() for x in a.clips.split(",") if x.strip()]:
        print(f"== {cid} ==", flush=True)
        try:
            r = make.mass_one(c, ctx, client, catalog, cid, a, run, log=lambda *x: print(*x, flush=True))
        except BaseException as e:                       # um clipe nunca derruba os outros
            r = {"clip": cid, "label": cid, "recipe": a.recipes, "status": "falhou", "saidas": {}, "motivos": [f"{type(e).__name__}: {mask(e, key)}"[:400]]}
        print(f"   -> {r['status']} | {'; '.join(r['motivos'][:2])}", flush=True)
        results.append(r)
        make.write_mass_result(run, results)
    p = make.write_mass_result(run, results)
    print(f"requisições nesta sessão: {client.budget.session} | resumo: {p}", flush=True)


def cmd_make(a) -> None:
    if a.recipes:
        return cmd_make_mass(a)
    from . import make, runner
    c = Campaign.find(a.campaign)
    run = runner.find_run(c, a.run, a.new)
    client, catalog, key = _make_client(c, a)
    print(f"swarm-make | run {run.name} | provedor: {getattr(a, 'provider', 'openrouter')} | sessão: limite {a.session_limit} | hoje: {client.budget.used_today()}/{client.budget.daily_limit}")
    try:
        items, skipped = make.work_items(c, a, run, client, catalog)
    except SystemExit:
        raise
    except Exception as e:
        _fail(e, key)
    ctx = make.make_ctx(c, client, catalog, run, a.episode)
    results = list(skipped)
    for it in items:
        print(f"== {it['cid']} ({it['label']}) ==")
        try:
            r = make.make_one(c, ctx, client, it, a, run)
        except Exception as e:                       # um clipe nunca derruba os outros
            from core.llm_client import mask
            r = {"clip": it["cid"], "label": it["label"], "recipe": a.recipe or "-", "status": "falhou", "passos": {}, "motivos": [f"{type(e).__name__}: {mask(e, key)}"[:400]]}
        print(f"   -> {r['status']}{(' | ' + '; '.join(r['motivos'][:2])) if r.get('motivos') else ''}")
        results.append(r)
        make.write_result(run, results)             # grava a cada clipe: retomável e legível durante a execução
    p = make.write_result(run, results)
    print(f"requisições nesta sessão: {client.budget.session} | resumo: {p}")


def cmd_post(a) -> None:
    """swarm-post: só o pacote de postagem (SEO) de um clipe existente (arquivo novo: postpack.py)."""
    from . import postpack, runner
    c = Campaign.find(a.campaign)
    run = runner.find_run(c, a.run)
    client, catalog, key = _make_client(c, a)
    try:
        r = postpack.run(c, a.clip, a.spec, a.regen, client, catalog, run, a.episode)
    except SystemExit:
        raise
    except Exception as e:
        _fail(e, key)
    print(f"{a.clip}: título {r['titles'][:1]} | keywords aceitas {len(r['keywords'])} | descartes {len(r['descartes'])} | requisições: {r['requisicoes_nesta_execucao']}\n-> {r['md']}")


def register(sub) -> None:
    sp = sub.add_parser("swarm-post", help="gera/regera SÓ o pacote de postagem (SEO: títulos, legenda, descrição do YouTube, keywords) de um clipe -> cuts/C##/<receita>.post.md")
    cliargs.add_campaign_args(sp); sp.add_argument("--clip", required=True, help="id do clipe (ex.: C24)")
    sp.add_argument("--spec", default="", help="clip json em _fontes/ sem .json (padrão: clip-ai-draft, senão clip)"); sp.add_argument("--regen", action="store_true", help="refaz mesmo com pacote existente")
    sp.add_argument("--run", default=""); sp.add_argument("--session-limit", type=int, default=30)
    sp.add_argument("--provider", choices=["openrouter", "nvidia"], default="openrouter")
    sp.set_defaults(fn=cmd_post)
    
    sp = sub.add_parser("swarm-run", help="roda o grafo do swarm (retomável) até o portão humano")
    cliargs.add_campaign_args(sp)
    sp.add_argument("--run", default="", help="pasta runs/<...>_swarm (padrão: a mais recente)"); sp.add_argument("--new", action="store_true", help="começa um run novo")
    sp.add_argument("--t-min", type=float, default=None, help="padrão: t_min da campanha (FilePolicy; 0 = episódio inteiro)")
    sp.add_argument("--until", default="", help="para depois desta fase"); sp.add_argument("--session-limit", type=int, default=150)
    sp.add_argument("--with", dest="with_", default="", help="fases opcionais a incluir (ex.: visual_check)")
    sp.add_argument("--provider", choices=["openrouter", "nvidia"], default="openrouter")
    sp.set_defaults(fn=cmd_run)
    
    sp = sub.add_parser("swarm-status", help="estado de cada fase do run do swarm")
    cliargs.add_campaign_args(sp); sp.add_argument("--run", default=""); sp.set_defaults(fn=cmd_status)
    
    sp = sub.add_parser("swarm-approve", help="aprova um portão humano do swarm (--ids para escolher candidatos)")
    cliargs.add_campaign_args(sp); sp.add_argument("phase"); sp.add_argument("--ids", default=""); sp.add_argument("--run", default="")
    sp.set_defaults(fn=cmd_approve)
    
    sp = sub.add_parser("swarm-visual", help="conferência visual de um MP4 renderizado (quadros JPEG a um modelo free com visão; 1 requisição)")
    cliargs.add_campaign_args(sp); sp.add_argument("--video", default="", help="MP4 (padrão: cuts/C14/standard-interludes-b.mp4)"); sp.add_argument("--frames", type=int, default=10)
    sp.add_argument("--run", default=""); sp.add_argument("--session-limit", type=int, default=20)
    sp.add_argument("--provider", choices=["openrouter", "nvidia"], default="openrouter")
    sp.set_defaults(fn=cmd_visual)
    
    sp = sub.add_parser("swarm-benchmark", help="mede o swarm contra prata/rótulos (0 requisição) -> benchmark.json + docs/planejamento/benchmark-swarm.md")
    cliargs.add_campaign_args(sp); sp.add_argument("--run", default=""); sp.add_argument("--t-min", type=float, default=None, help="padrão: t_min da campanha (FilePolicy; 0 = episódio inteiro)"); sp.set_defaults(fn=cmd_benchmark)
    
    sp = sub.add_parser("swarm-visual-plan", help="plano visual (visual_plan/1) do nível avançado escrito por modelos free e validado pelo código -> cortes/C##/<metadados>/clip-adv-swarm.json")
    cliargs.add_campaign_args(sp); sp.add_argument("--clip", required=True, help="id do clipe (ex.: C24); lê <metadados>/clip-ai-draft.json ou clip.json")
    sp.add_argument("--candidates", type=int, default=1, help="N planos com N modelos diferentes; escolhe pela pontuação do código")
    sp.add_argument("--run", default="")
    sp.add_argument("--provider", choices=["openrouter", "nvidia"], default="openrouter")
    sp.add_argument("--session-limit", type=int, default=300); sp.set_defaults(fn=cmd_visual_plan)
    
    sp = sub.add_parser("swarm-interludes", help="interlúdios de motion de um clipe com TIPOS NOVOS de animação criados por modelos free (planejador + designer best-of-3 + crítica de visão) -> clip-i-swarm.json + runs/<run>/interludes_swarm.json")
    cliargs.add_campaign_args(sp); sp.add_argument("--clip", required=True); sp.add_argument("--run", default="")
    sp.add_argument("--candidates", type=int, default=3, help="planos candidatos (modelos diferentes)"); sp.add_argument("--new-types", type=int, default=0, help="tipos novos de animação a pedir/criar")
    sp.add_argument("--render", action="store_true", help="se o pré-voo passar sem ERRO, renderiza cuts/C##/standard-interludes-<version>.mp4 + clip-score + miniaturas/visão"); sp.add_argument("--version", default="c")
    sp.add_argument("--provider", choices=["openrouter", "nvidia"], default="openrouter")
    sp.add_argument("--session-limit", type=int, default=300); sp.set_defaults(fn=cmd_interludes)
    
    sp = sub.add_parser("swarm-make", help="por clipe: fit -> creator -> visual_planner -> pré-voo -> (--render) render -> clip-score -> (--visual) visão; resumo em runs/<run>/RESULTADO.md")
    cliargs.add_campaign_args(sp); sp.add_argument("--run", default=""); sp.add_argument("--new", action="store_true")
    sp.add_argument("--ids", default="", help="candidatos do critic (k001,k003): usa os rascunhos do creator"); sp.add_argument("--clips", default="", help="clipes já existentes em cuts/ (C24,C25)")
    sp.add_argument("--recipe", default="", help="receita (padrão: a do rascunho; podcasts/advanced-papel aciona o visual_planner)")
    sp.add_argument("--render", action="store_true", help="renderiza se o pré-voo não tiver ERRO (local, sem tokens)"); sp.add_argument("--visual", action="store_true", help="conferência por quadros (modelo free com visão; 1 requisição por clipe renderizado)")
    sp.add_argument("--version", default="", help="letra da versão do MP4 (padrão: s)"); sp.add_argument("--candidates", type=int, default=1)
    sp.add_argument("--provider", choices=["openrouter", "nvidia"], default="openrouter")
    sp.add_argument("--session-limit", type=int, default=300); sp.set_defaults(fn=cmd_make)
    sp.add_argument("--recipes", default="", help="rodada em massa (use com --clips e --render): standard,standard-interludes -> MP4s novos + post.md + sheet")
    sp.add_argument("--post", action="store_true", default=True, help="gera post.md se não existir")
