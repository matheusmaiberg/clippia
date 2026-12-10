"""Comandos da factory swarm: swarm-run, swarm-status, swarm-approve (orquestrador de fases do swarm de IA, OpenRouter free + NVIDIA direto).

  clippia swarm-run [--provider openrouter|nvidia] [--until FASE] [--new] [--session-limit N]   # roda o grafo
  clippia swarm-status
  clippia swarm-approve   # DEPRECADO: o portão saiu; escolha ids em documentos/moments.md e rode `swarm make --ids`
  clippia swarm-visual --video <mp4> [--frames 10]     # conferência VISUAL (quadros JPEG, modelo com visão); 1 requisição
  clippia swarm-benchmark                                # mede o swarm contra prata/rótulos (0 requisição) -> benchmark.json + docs
  clippia swarm-visual-plan --campaign C --clip C24 [--candidates 3]   # plano visual do nível avançado (visual_planner) -> <campanha>/cortes/C24/<metadados>/clip-adv-swarm.json + .md
  clippia swarm-interludes --campaign C --clip C24 [--candidates 3] [--new-types 3] [--render]   # interlúdios com tipos NOVOS criados por IA (interlude-template/1) -> clip-i-swarm.json + interludes_swarm.json
  clippia swarm-make --campaign C --ids m101,m203 [--episode E] [--render]   # simple-plus: clip.json + _fontes/<v>/broll.md (1 req/clipe) -> pré-voo -> [render -> score]; resumo em runs/<run>/RESULTADO.md
  clippia swarm-make --campaign C --clips C24,C25 [--recipe R] [--render] [--visual]   # clipes existentes: visual_planner -> pré-voo -> render -> score -> visão
  clippia swarm-doctor --campaign C                    # valida chaves, campanha, episódios, budget, modelos (0 requisição)
Sem portão humano: `swarm run` termina na nota (pool -> nota -> moments.json). Os ids escolhidos (`swarm make --ids`) viram clip.json simple-plus + plano de B-roll por código (sem creator); `swarm-run --with visual_check` inclui a visão (opcional).
Saída final: <campanha>/runs/<data>_swarm/moments.json (moments/1), consumível por `clip --run <data>_swarm --moment m001`.
"""
from __future__ import annotations

import os
import sys

from core import cliargs
from core.paths import Campaign
from core.policy import FilePolicy, resolve_t_min
from core import sources
from core.cliplayout import clip_dir, parse_clip_ref

# Exit codes granulares (REQ-EXT-01, REQ-EXT-02)
EXIT_OK = 0
EXIT_ERROR = 1
EXIT_HUMAN_GATE = 2
EXIT_BUDGET = 3
EXIT_VALIDATION = 4
EXIT_AUTH = 5


def _fail(e: Exception, key: str) -> int:
    """Retorna o código de saída apropriado baseado no tipo de exceção."""
    from core.llm_client import mask
    from core.llm_budget import BudgetExceeded
    from core.llm_client import NotFreeModel, LLMHTTPError, LLMError

    msg = f"ERRO: {type(e).__name__}: {mask(e, key)}"
    print(msg, file=sys.stderr)

    if isinstance(e, BudgetExceeded):
        return EXIT_BUDGET
    if isinstance(e, LLMHTTPError):
        if e.status in (401, 403):
            return EXIT_AUTH
        return EXIT_ERROR
    if isinstance(e, (NotFreeModel, LLMError)):
        return EXIT_ERROR
    if isinstance(e, SystemExit):
        raise
    # Validação (SystemExit com mensagem de validação) -> EXIT_VALIDATION
    return EXIT_VALIDATION


def _validate_early(c: Campaign, episode: str, session_limit: int) -> int | None:
    """Validações antes de qualquer rede (REQ-VAL-01, REQ-VAL-04).
    Retorna código de saída se houver erro, None se OK."""
    # 1. Se campanha tem 2+ lives em fontes.yaml -> --episode obrigatório
    fontes_ids = sources.ids(c)
    if len(fontes_ids) > 1 and episode == cliargs.DEFAULT_EPISODE:
        print(f"ERRO: {len(fontes_ids)} lives nesta campanha; --episode é obrigatório. Opções: {', '.join(fontes_ids)}", file=sys.stderr)
        return EXIT_VALIDATION

    # 2. Verificar API key (OPENROUTER_API_KEY ou NVIDIA_API_KEY)
    # Usa PROJECT_ROOT (raiz do projeto clippia) onde fica o .env, não a raiz da campanha
    from core.paths import PROJECT_ROOT
    env_path = PROJECT_ROOT / ".env" if (PROJECT_ROOT / ".env").exists() else None
    from core.llm_client import get_setting
    openrouter_key = get_setting("OPENROUTER_API_KEY", env_path=env_path)
    nvidia_key = get_setting("NVIDIA_API_KEY", env_path=env_path)
    if not openrouter_key and not nvidia_key:
        print("ERRO: OPENROUTER_API_KEY ou NVIDIA_API_KEY ausente (variável de ambiente ou .env na raiz do projeto)", file=sys.stderr)
        return EXIT_AUTH

    # 3. Campaign.find já falha se matching retorna >1 campanha (validado no find)
    # 4. --campaign e --run: já validados em Campaign.find e runner.validate_run

    return None


def _codigo_saida(res: dict) -> int:
    """Falha total de uma fase = erro (≠ 0); fim normal mantém o código do runner."""
    if res.get("falha_total"):
        return EXIT_ERROR
    return int(res.get("exit_code") or 0)


def _make_client(c, a, cache_ns: str | None = None):
    from core.llm_setup import make_client
    return make_client(c, a.session_limit, provider=getattr(a, "provider", "") or "nvidia", cache_ns=cache_ns)


def _episodio_efetivo(c, a) -> str:
    """Resolve o episódio de verdade: com uma live só, o default 'episodio' vira o id dela."""
    return c.episode_id(getattr(a, "episode", "") or "")


def cmd_run_all(a, c) -> None:
    """`--episode all`: um run por live de fontes.yaml; a falha de um vai para o cabeçalho do moments.md e os outros seguem."""
    import copy
    from .agentes import moments_md
    if getattr(a, "run", None):
        raise SystemExit("--run não combina com --episode all (cada episódio tem o seu run)")
    ids = list(sources.ids(c))
    if not ids:
        raise SystemExit("--episode all: nenhuma live declarada em documentos/fontes.yaml")
    falhas: dict[str, str] = {}
    for ep in ids:
        b = copy.copy(a)
        b.episode = ep
        print(f"\n=== episódio {ep} ({ids.index(ep) + 1}/{len(ids)}) ===")
        try:
            cmd_run(b)
        except SystemExit as e:
            falhas[ep] = f"saiu com {e.code}" if not isinstance(e.code, str) else e.code[:200]
            print(f"FALHA no episódio {ep}: {falhas[ep]}", file=sys.stderr)
        except Exception as e:                                        # um episódio não derruba os outros
            falhas[ep] = f"{type(e).__name__}: {str(e)[:200]}"
            print(f"FALHA no episódio {ep}: {falhas[ep]}", file=sys.stderr)
    try:
        print(f"moments.md: {moments_md.regerar(c, falhas=falhas)}")
    except SystemExit as e:
        print(str(e.code), file=sys.stderr)
        raise
    if falhas:
        print(f"PARCIAL: {len(falhas)}/{len(ids)} episódios falharam: {', '.join(falhas)}", file=sys.stderr)
        raise SystemExit(EXIT_ERROR)


def cmd_run(a) -> None:
    from factories.agents.models import router
    from . import runner
    from core import log as clog
    c = Campaign.find(a.campaign)
    if str(getattr(a, "episode", "")).strip().lower() == "all":
        return cmd_run_all(a, c)
    
    # Early validation (REQ-VAL-01, REQ-VAL-04)
    exit_code = _validate_early(c, c.episode_id(a.episode), a.session_limit)
    if exit_code is not None:
        raise SystemExit(exit_code)
    
    episode = _episodio_efetivo(c, a)
    graph = runner.load_graph()
    fresh = bool(getattr(a, "fresh", False))
    if fresh and not a.new:
        raise SystemExit("--fresh só faz sentido com --new (namespace novo de cache para um run novo)")
    novo = bool(a.new)
    ult = runner.latest_run(c)
    if not novo and not a.run and ult is not None and (ult / "run.json").is_file():
        from core.atomicio import read_json
        ep_ult = str(read_json(ult / "run.json").get("episode") or "")
        if ep_ult and ep_ult != episode:                              # o último run é de outro episódio: não reaproveitar
            novo = True
    parent = ult if novo else None
    run = runner.find_run(c, a.run, novo)
    client, catalog, key = _make_client(c, a, cache_ns=run.name if fresh else None)
    client.run_id = run.name
    prov = getattr(a, "provider", "") or "nvidia"
    cache_desc = f"namespace ns-{run.name} (fresh)" if fresh else "cache compartilhado"
    print(f"run: {run.name} | provedor: {prov} | {cache_desc} | sessão: limite {a.session_limit} requisições | hoje: {client.budget.used_today()}/{client.budget.daily_limit}")

    # Log inicial estruturado
    clog.step("swarm-run iniciado", campanha=c.name, run=run.name, episode=episode,
              session_limit=a.session_limit, budget_today=f"{client.budget.used_today()}/{client.budget.daily_limit}",
              provider=prov)
    clog.metric("swarm_session_limit", a.session_limit, campaign=c.name, run=run.name)
    clog.metric("swarm_budget_used_today", client.budget.used_today(), campaign=c.name, run=run.name)
    clog.metric("swarm_budget_daily_limit", client.budget.daily_limit, campaign=c.name, run=run.name)

    t_min = resolve_t_min(getattr(a, "t_min", None), FilePolicy().load(c))
    with_stories = getattr(a, "with_stories", False)
    with_optional = tuple(x for x in a.with_.split(',') if x)
    until = a.until
    
    # Log config
    phase_names = [p["id"] for p in graph["phases"]]
    clog.info("configuração swarm", phases=len(phase_names), until=until or "fim", 
              with_optional=with_optional or "nenhuma", with_stories=with_stories, t_min=t_min)
    
    try:
        res = runner.run_graph(c, episode, run, graph, client, catalog, router.load_routing(), until, 
                               with_optional=with_optional, 
                               t_min=t_min, with_stories=with_stories,
                               fresh=fresh, parent_run=parent.name if parent else "",
                               ignore_health=bool(getattr(a, "ignore_transcript_health", False)))
    except SystemExit:
        raise
    except Exception as e:
        exit_code = _fail(e, key)
        raise SystemExit(exit_code)
    
    # Log final estruturado
    clog.step("swarm-run finalizado", run=run.name, requests=res['requests'], 
              stopped=res['stopped'] or "fim do grafo", exit_code=res.get('exit_code', 0))
    clog.metric("swarm_total_requests", res['requests'], campaign=c.name, run=run.name)
    if res.get('exit_code'):
        clog.metric("swarm_exit_code", res['exit_code'], campaign=c.name, run=run.name)
    
    # Summary table
    print(f"\n{'─'*60}")
    print(f"SWARM-RUN SUMMARY")
    print(f"{'─'*60}")
    print(f"Run:           {run.name}")
    print(f"Campanha:      {c.name}")
    print(f"Episódio:      {episode}")
    print(f"Requisições:   {res['requests']}")
    custo = f"≈ {res['wall_s_origin']:.0f} s originais" if res["wall_s_origin"] else "custo original não registrado"
    reap = f"{res['cache_hits']} chamadas ({custo})" if res["cache_hits"] else "0 chamadas"
    print(f"Execução:      {res['net_requests']} req / {res['wall_s_real']:.1f} s · reaproveitado: {reap} · fases puladas: {res['skipped']}")
    if not res["net_requests"] and not res["cache_hits"] and res["skipped"]:
        print("AVISO: nenhuma fase rodou nesta invocação (todas já concluídas). Use --new para refazer ou --new --fresh para medir o custo real.")
    print(f"Parou em:      {res['stopped'] or 'fim do grafo'}")
    if res.get("falha_total"):
        print(f"ERRO: falha total em {res['falha_total']}")
    elif res.get("janelas_falhas"):
        print(f"PARCIAL: {res['janelas_falhas']} janelas sem resposta (ver metrics.janelas_falhas)")
    print(f"Exit code:     {_codigo_saida(res)}")
    print(f"{'─'*60}")
    if (run / "moments.json").is_file():
        from .agentes import moments_md
        print(f"moments.md:    {moments_md.regerar(c)}")
    if res.get("falha_total"):
        raise SystemExit(EXIT_ERROR)


def cmd_status(a) -> None:
    from . import runner
    c = Campaign.find(a.campaign)
    
    # Early validation for status (no network, but campaign validation)
    exit_code = _validate_early(c, c.episode_id(a.episode), a.session_limit if hasattr(a, 'session_limit') else 150)
    if exit_code is not None:
        raise SystemExit(exit_code)
    
    episode = _episodio_efetivo(c, a)
    graph = runner.load_graph()
    run = runner.find_run(c, a.run)
    print(f"run: {run.name}")
    fases = []
    for r in runner.status(c, episode, run, graph):
        extra = f" | {r['requisicoes']} req | {', '.join(r['modelos'] or [])}" if r.get("modelos") is not None else ""
        ex = r.get("exec") or {}
        if ex.get("exec") == "cache_hit":
            extra += f" | cache_hit: 0 req, origem {ex.get('origin') or 'desconhecida'}, custo {ex.get('wall_s_origin', 0):.0f}s"
        elif ex.get("exec") == "fresh":
            extra += f" | fresh: {ex.get('net_requests', 0)} req / {ex.get('wall_s_real', 0):.0f}s"
        elif ex.get("exec") == "mixed":
            extra += f" | mixed: {ex.get('net_requests', 0)} req + {ex.get('cache_hits', 0)} cache / {ex.get('wall_s_real', 0):.0f}s"
        elif ex.get("exec"):
            extra += f" | exec: {ex['exec']}" + (f" (cache deduzido: {ex['cache_hits']})" if ex.get("cache_hits") else "")
        print(f"  {r['id']:14} {r['estado']:14}{extra}{' | ' + r['motivo'] if r.get('motivo') else ''}")
        fases.append({"id": r["id"], "estado": r["estado"],
                      "requisicoes": r.get("requisicoes"), "exec": ex.get("exec"), "cache_origin": ex.get("origin"),
                      "wall_s_real": ex.get("wall_s_real"), "wall_s_origin": ex.get("wall_s_origin"), "motivo": r.get("motivo")})
    return {"run": run.name, "fases": fases}


def cmd_approve(a) -> None:
    """DEPRECADO: o portão do critic saiu (swarm v4). Responde com o caminho novo e sai com 0 (scripts antigos não quebram)."""
    print("portão removido: escolha ids em documentos/moments.md e rode `clippia swarm make --ids`")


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
    
    # Early validation
    exit_code = _validate_early(c, c.episode_id(a.episode), a.session_limit)
    if exit_code is not None:
        raise SystemExit(exit_code)
    
    episode = _episodio_efetivo(c, a)
    if a.video:
        mp4 = Path(a.video)
    else:
        # Fallback para teste: tenta encontrar um MP4 via cliplayout
        try:
            cr = parse_clip_ref(c.root, "C14")
            clip_folder = clip_dir(c, cr.folder.name)
            mp4 = clip_folder / "standard-interludes-b.mp4"
        except SystemExit:
            mp4 = Path("C14") / "standard-interludes-b.mp4"  # mantém erro original se não existir
    if not mp4.exists():
        raise SystemExit(f"MP4 não existe: {mp4} (a conferência visual só roda sobre um clipe JÁ renderizado)")
    run = runner.find_run(c, a.run)
    client, catalog, key = _make_client(c, a)
    ures, idx = units_for(c, episode)
    ctx = Ctx(c, idx, ures.key, episode, client, catalog, router.load_routing(), {}, run_dir=run)
    try:
        doc = visual_check.check_video(ctx, mp4, a.frames)
    except SystemExit:
        raise
    except Exception as e:
        exit_code = _fail(e, key)
        raise SystemExit(exit_code)
    out = run / f"visual_check_{mp4.parent.name}_{mp4.stem}.json"
    write_json(out, doc, indent=1)
    o = doc["overall"]
    print(f"{mp4.name}: modelo {doc['model']} | {doc['n_quadros']} quadros | cache: {doc['cache']} | veredito {o['verdict']} | marca d'água em todos: {o['watermark_in_all_frames']} | "
          f"texto em inglês: {o['all_text_english']} | cobre rosto/marca: {o['text_covers_face_or_watermark']} | logo de terceiros: {o['third_party_logo']}"
          + "\n" + o.get("summary", "") + f"\n-> {out}")


def cmd_replay(a) -> None:
    """Replay OFFLINE do funil: respostas LLM congeladas, 0 requisição. Mostra o funil por fase."""
    import json as _json
    from . import replay
    doc = replay.run()
    if getattr(a, "json", False):
        print(_json.dumps(doc, ensure_ascii=False))
        return
    print(replay.report_md(doc))


def cmd_metrics(a) -> None:
    """Métricas do PRD §6 sobre um run já gravado (`runs/<run>/metrics.json`), 0 requisição."""
    import json as _json
    from core.atomicio import read_json, write_json
    from core.units_index import units_for
    from . import runner
    from .agentes import metrics
    c = Campaign.find(a.campaign)
    episode = c.episode_id(a.episode)
    run = runner.find_run(c, a.run)
    ures, idx = units_for(c, episode)
    total = float(idx.units[-1].end) if len(idx) else 0.0
    chapters = metrics.load_chapters(c, total)
    gold_p = c.avaliacao / "gold.json"
    gold = read_json(gold_p) if gold_p.exists() else None
    doc = metrics.compute(run, idx, chapters, gold)
    ph = runner.read_phase(run, "pool") or runner.read_phase(run, "candidate_pool") or runner.read_phase(run, "moment_finder") or {}
    if ph.get("units_sha1") and ph["units_sha1"] != ures.key:
        print(f"AVISO: run {run.name} usou units {ph['units_sha1'][:12]}, hoje {ures.key[:12]}; "
              f"cobertura calculada com as unidades atuais", file=sys.stderr)
    write_json(run / "metrics.json", doc, indent=1)
    if getattr(a, "json", False):
        print(_json.dumps(doc, ensure_ascii=False))
        return
    print(metrics.report_md(doc))


def cmd_migrate_paths(a) -> None:
    """Reescreve caminhos absolutos de runs antigos para relativos. Dry-run por padrão; escreve só com --apply."""
    from . import runner
    c = Campaign.find(a.campaign)
    run = runner.find_run(c, a.run)
    changes = runner.migrate_paths(c, run, apply=bool(a.apply))
    for ch in changes[:20]:
        print(f"  {ch['file']} [{ch['campo']}]: {ch['antes']} -> {ch['depois']}")
    if len(changes) > 20:
        print(f"  … {len(changes) - 20} outro(s)")
    print(f"{'APLICADO' if a.apply else 'DRY-RUN'}: {len(changes)} caminho(s) absoluto(s) em {run.name}")
    if changes and not a.apply:
        print("nada foi escrito; confira a lista e rode de novo com --apply")
    return {"run": run.name, "changes": len(changes), "apply": bool(a.apply), "samples": changes[:20]}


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
    
    # Early validation
    exit_code = _validate_early(c, c.episode_id(a.episode), a.session_limit)
    if exit_code is not None:
        raise SystemExit(exit_code)
    
    run = runner.find_run(c, a.run)
    client, catalog, key = _make_client(c, a)
    ctx = make.make_ctx(c, client, catalog, run, _episodio_efetivo(c, a))
    print(f"{a.clip}: visual_planner | run {run.name} | provedor: {(getattr(a, 'provider', '') or 'nvidia')} | sessão: limite {a.session_limit} | hoje: {client.budget.used_today()}/{client.budget.daily_limit}")
    try:
        r = make.write_plan(c, ctx, a.clip, a.candidates, run=run)
    except SystemExit:
        raise
    except Exception as e:
        exit_code = _fail(e, key)
        raise SystemExit(exit_code)
    st = r["stats"]
    print(f"escolhido: {r['chosen']['model']} | {st['n_itens']} itens, {len(st['elementos'])} elementos, buraco máx. {st['max_gap_s']} s, {r['erros']} erro(s) | requisições: {r['requests']}\n-> {r['spec']}\n-> {r['md']}")


def cmd_interludes(a) -> None:
    from core.atomicio import read_json, write_json
    from . import make, runner
    from .agentes import interlude_designer as ID
    c = Campaign.find(a.campaign)
    
    # Early validation
    exit_code = _validate_early(c, c.episode_id(a.episode), a.session_limit)
    if exit_code is not None:
        raise SystemExit(exit_code)
    
    run = runner.find_run(c, a.run)
    client, catalog, key = _make_client(c, a)
    ctx = make.make_ctx(c, client, catalog, run, _episodio_efetivo(c, a))
    print(f"swarm-interludes {a.clip} | run {run.name} | provedor: {(getattr(a, 'provider', '') or 'nvidia')} | sessão: limite {a.session_limit} | hoje: {client.budget.used_today()}/{client.budget.daily_limit}", flush=True)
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
        exit_code = _fail(e, key)
        raise SystemExit(exit_code)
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
    
    # Early validation
    exit_code = _validate_early(c, c.episode_id(a.episode), a.session_limit)
    if exit_code is not None:
        raise SystemExit(exit_code)
    
    runner.validate_run(a.run)
    run = (c.runs / a.run) if a.run else c.runs / f"{datetime.now():%Y%m%d}_make"
    run.mkdir(parents=True, exist_ok=True)
    client, catalog, key = _make_client(c, a)
    print(f"swarm-make (massa) | run {run.name} | provedor: {(getattr(a, 'provider', '') or 'nvidia')} | sessão: limite {a.session_limit} | hoje: {client.budget.used_today()}/{client.budget.daily_limit}", flush=True)
    ctx = make.make_ctx(c, client, catalog, run, _episodio_efetivo(c, a))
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


def cmd_make_ids(a, c, ids: list[str]) -> None:
    """`swarm make --ids m003,m007`: clip.json `simple-plus` por código + `_fontes/<v>/broll.md` (1 chamada de LLM por clipe) + pré-voo; com `--render`, render + clip-score
    só se o pré-voo não tiver ERRO. `--episode X` resolve ids repetidos entre episódios (`all` + `ep:m003` também)."""
    from core.llm_client import mask
    from . import make
    make.exigir_simple_plus(a.recipe)                                  # falha antes de qualquer rede
    resolvidos = make.localizar_momentos(c, ids, a.episode, a.run)
    exit_code = _validate_early(c, resolvidos[0]["ep"], getattr(a, "session_limit", 300))
    if exit_code is not None:
        raise SystemExit(exit_code)
    client, catalog, key = _make_client(c, a)
    print(f"swarm-make --ids | {len(resolvidos)} momento(s) | receita {make.SIMPLE_PLUS} | provedor: {(getattr(a, 'provider', '') or 'nvidia')} | sessão: limite {a.session_limit} | hoje: {client.budget.used_today()}/{client.budget.daily_limit}", flush=True)
    ctxs: dict = {}

    def ctx_for(ep, run):
        if (ep, str(run)) not in ctxs:
            ctxs[(ep, str(run))] = make.make_ctx(c, client, catalog, run, ep)
        return ctxs[(ep, str(run))]
    try:
        results = make.make_ids(c, a, resolvidos, client, ctx_for, log=lambda *x: print(*x, flush=True))
    except Exception as e:
        raise SystemExit(f"{type(e).__name__}: {mask(e, key)}"[:400])
    por_run: dict[str, list] = {}
    for r in results:
        por_run.setdefault(r["run"], []).append(r)
    for run_dir, rs in por_run.items():
        p = make.write_result(Path(run_dir), rs)
        print(f"resumo: {p}", flush=True)
    for r in results:
        bp = r["passos"].get("broll_plan") or {}
        print(f"{r['label']}: {r['status']} | plano {bp.get('arquivo', '-')} ({bp.get('pontos', '?')} pontos, {bp.get('pendentes', '?')} pendentes)", flush=True)
    print(f"requisições nesta sessão: {client.budget.session}", flush=True)


def cmd_make(a) -> None:
    if a.recipes:
        return cmd_make_mass(a)
    from . import make, runner
    c = Campaign.find(a.campaign)
    ids = [x.strip() for x in (a.ids or "").split(",") if x.strip()]
    if ids:
        cmd_make_ids(a, c, ids)
        if not (a.clips or "").strip():
            return
    elif not (a.clips or "").strip():
        raise SystemExit("informe --ids m003,m007 (momentos de documentos/moments.md; receita simple-plus) ou --clips C24,C25 (clipes que já existem)")
    
    # Early validation
    exit_code = _validate_early(c, c.episode_id(a.episode), a.session_limit)
    if exit_code is not None:
        raise SystemExit(exit_code)
    
    run = runner.find_run(c, a.run, a.new)
    client, catalog, key = _make_client(c, a)
    print(f"swarm-make | run {run.name} | provedor: {(getattr(a, 'provider', '') or 'nvidia')} | sessão: limite {a.session_limit} | hoje: {client.budget.used_today()}/{client.budget.daily_limit}")
    try:
        items, skipped = make.work_items(c, a, run, client, catalog)
    except SystemExit:
        raise
    except Exception as e:
        exit_code = _fail(e, key)
        raise SystemExit(exit_code)
    ctx = make.make_ctx(c, client, catalog, run, _episodio_efetivo(c, a))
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
    
    # Early validation
    exit_code = _validate_early(c, c.episode_id(a.episode), a.session_limit)
    if exit_code is not None:
        raise SystemExit(exit_code)
    
    run = runner.find_run(c, a.run)
    client, catalog, key = _make_client(c, a)
    try:
        r = postpack.run(c, a.clip, a.spec, a.regen, client, catalog, run, _episodio_efetivo(c, a))
    except SystemExit:
        raise
    except Exception as e:
        exit_code = _fail(e, key)
        raise SystemExit(exit_code)
    print(f"{a.clip}: título {r['titles'][:1]} | keywords aceitas {len(r['keywords'])} | descartes {len(r['descartes'])} | requisições: {r['requisicoes_nesta_execucao']}\n-> {r['md']}")


def cmd_doctor(a) -> None:
    """swarm-doctor: valida chaves, campanha, episódios, budget, modelos (0 requisição) - REQ-VAL-03."""
    from core.llm_setup import make_client
    from core.llm_catalog import load as load_catalog, load_nvidia
    from core.llm_budget import Budget
    from core.paths import PROJECT_ROOT
    c = Campaign.find(a.campaign)
    
    print(f"=== swarm-doctor para campanha: {c.name} ===")
    all_ok = True
    
    # 1. Verificar API key do provedor escolhido (nvidia por padrão)
    prov = getattr(a, "provider", "") or "nvidia"
    env_path = PROJECT_ROOT / ".env" if (PROJECT_ROOT / ".env").exists() else None
    from core.llm_client import get_setting
    key_name = "NVIDIA_API_KEY" if prov == "nvidia" else "OPENROUTER_API_KEY"
    has_key = bool(get_setting(key_name, env_path=env_path))
    print(f"  Provedor: {prov}")
    if has_key:
        print(f"✓ {key_name} presente")
    else:
        print(f"✗ ERRO: {key_name} ausente (provedor {prov})")
        all_ok = False

    # 2. Verificar campanha (episódios/fontes)
    fontes_ids = sources.ids(c)
    print(f"  Fontes declaradas: {', '.join(fontes_ids) if fontes_ids else 'nenhuma'}")
    if len(fontes_ids) > 1:
        print(f"  ⚠ {len(fontes_ids)} lives - --episode obrigatório (opções: {', '.join(fontes_ids)})")
    elif len(fontes_ids) == 1:
        print(f"  ✓ 1 live - --episode opcional (padrão: {fontes_ids[0]})")
    else:
        print("  ✗ ERRO: nenhuma live declarada em fontes.yaml")
        all_ok = False
    
    # 3. Verificar budget (cache) - REQ-BGT-03: budget isolado por campanha
    cache = c.cache_dir / "llm"
    budget = Budget(cache, campaign=c.name, session_limit=a.session_limit)
    used_today = budget.used_today()
    daily_limit = budget.daily_limit
    print(f"  Budget: {used_today}/{daily_limit} requisições hoje")
    if used_today >= daily_limit:
        print(f"  ✗ ERRO: budget diário esgotado ({used_today}/{daily_limit})")
        all_ok = False
    else:
        print(f"  ✓ Budget OK ({daily_limit - used_today} requisições disponíveis)")
    
    # 4. Verificar catálogo de modelos
    catalog = (load_nvidia if prov == "nvidia" else load_catalog)(cache)
    if not catalog:
        print(f"  ✗ ERRO: catálogo em cache ausente (rode `clippia llm-models-refresh --provider {prov}`)")
        all_ok = False
    elif prov == "nvidia":
        print(f"  ✓ Catálogo NVIDIA carregado: {len(catalog)} modelos")
    else:
        free_models = [m for m, e in catalog.items() if e.get("pricing", {}).get("prompt", 1) == 0 and e.get("pricing", {}).get("completion", 1) == 0 and m.endswith(":free")]
        print(f"  ✓ Catálogo carregado: {len(catalog)} modelos ({len(free_models)} gratuitos)")
        if not free_models:
            print("  ⚠ Nenhum modelo gratuito disponível")
            all_ok = False

    # 5. Verificar se consegue criar cliente (sem gastar budget)
    if has_key:
        try:
            client, _, _ = make_client(c, a.session_limit, provider=prov)
            print("  ✓ Cliente LLM criado com sucesso")
        except SystemExit as e:
            print(f"  ✗ ERRO ao criar cliente: {e}")
            all_ok = False
        except Exception as e:
            print(f"  ✗ ERRO ao criar cliente: {type(e).__name__}: {e}")
            all_ok = False

    # 5.5 Saúde da transcrição (T1.1) — fala perdida bloqueia `swarm run`.
    from core import transcript_health
    from factories import stages  # noqa: F401  (registra units para mapear repetições por uid)
    try:
        ep = _episodio_efetivo(c, a)
        h = transcript_health.load(c, ep)
        if h is None:
            print("  ⚠ Transcrição: ainda não existe (rode `clippia transcribe`)")
        else:
            print(f"  Transcrição: {transcript_health.resumo(h)}")
            if h.get("status") == "erro":
                print("  AVISO: transcrição com fala perdida (o swarm run segue e só anota em run.json.health; corrija com `clippia transcribe --repair-gaps`)")
                for m in (h.get("gate") or {}).get("motivos") or []:
                    print(f"      - {m}")
                all_ok = False
            else:
                print(f"  ✓ Transcrição sem fala perdida crítica ({h.get('status')})")
    except (SystemExit, ValueError, OSError) as e:
        print(f"  ⚠ Transcrição: não foi possível avaliar ({e})")

    # 6. Verificar run directory
    from . import runner
    try:
        run = runner.find_run(c, a.run, a.new)
        print(f"  ✓ Run directory: {run}")
    except SystemExit as e:
        print(f"  ✗ ERRO no run: {e}")
        all_ok = False
    
    print(f"\n=== Resultado: {'OK' if all_ok else 'FALHOU'} ===")
    raise SystemExit(EXIT_OK if all_ok else EXIT_VALIDATION)


def register(sub) -> None:
    # ========================================================================
    # REQ-CLI-01: CLI Unificada `clippia swarm <subcomando>`
    # Parser pai com flags globais compartilhadas por todos os subcomandos
    # Nota: argparse exige que flags do parser pai venham ANTES do subcomando.
    # Para permitir também depois do subcomando, duplicamos as flags em cada subparser.
    # O parser pai NÃO tem --campaign required (senão falha quando subcommand vem antes).
    # A validação de required é feita nos subparsers individuais.
    # Evita duplicar --session-limit onde subcomando já define o seu.
    # ========================================================================
    def _add_global_args(parser, required_campaign=True, add_session_limit=True):
        """Adiciona flags globais do swarm a um subparser."""
        parser.add_argument("--campaign", required=required_campaign, help="apelido da campanha (ex.: shannon-briggs, financial-audit, puffco)")
        parser.add_argument("--run", default="", help="pasta runs/<...>_swarm (padrão: a mais recente)")
        parser.add_argument("--new", action="store_true", help="começa um run novo (onde aplicável)")
        parser.add_argument("--provider", default="nvidia", choices=["openrouter", "nvidia"], help="provedor LLM (padrão: nvidia; openrouter = só modelos :free)")
        if add_session_limit:
            parser.add_argument("--session-limit", type=int, default=150, help="limite de requisições nesta sessão")
        parser.add_argument("--episode", default=cliargs.DEFAULT_EPISODE, help="id do episódio (obrigatório se campanha tem 2+ lives em fontes.yaml); `all` em `swarm run` (roda todos) e em `swarm make --ids` (procura o id em todos; repetido = `ep:m003`); sempre explícito")
        parser.add_argument("--t-min", type=float, default=None, help="padrão: t_min da campanha (FilePolicy; 0 = episódio inteiro)")
    
    swarm_parser = sub.add_parser("swarm", help="swarm de IA (OpenRouter free): orquestra fases, portões, visual planner, interlúdios, make, post, doctor")
    # Parser pai: flags OPCIONAIS (required=False) para não bloquear quando subcommand vem antes
    _add_global_args(swarm_parser, required_campaign=False)
    
    swarm_sub = swarm_parser.add_subparsers(dest="swarm_cmd", required=True, help="subcomando do swarm")
    
    # swarm run
    sp_run = swarm_sub.add_parser("run", help="roda o grafo do swarm (retomável): pool -> nota -> moments.json (sem portão)")
    _add_global_args(sp_run, required_campaign=True)
    sp_run.add_argument("--until", default="", help="para depois desta fase")
    sp_run.add_argument("--with", dest="with_", default="", help="fases opcionais a incluir (ex.: visual_check)")
    sp_run.add_argument("--with-stories", action="store_true", help="inclui stories completas no episode_map (padrão: minimalista, só chapters/people/brands/tone/candidates)")
    sp_run.add_argument("--fresh", action="store_true", help="com --new: namespace novo de cache (ns-<run>) para medir custo real; nada é apagado")
    sp_run.add_argument("--ignore-transcript-health", action="store_true",
                        help="[DEPRECADA, sem efeito] a saúde da transcrição só avisa; nada bloqueia o run")
    sp_run.set_defaults(fn=cmd_run)
    
    # swarm status
    sp_status = swarm_sub.add_parser("status", help="estado de cada fase do run do swarm")
    _add_global_args(sp_status, required_campaign=True)
    sp_status.set_defaults(fn=cmd_status)
    
    # swarm approve
    sp_approve = swarm_sub.add_parser("approve", help="[DEPRECADO] o portão saiu: escolha ids em documentos/moments.md e rode `swarm make --ids`")
    _add_global_args(sp_approve, required_campaign=False)
    sp_approve.add_argument("phase", nargs="?", default=""); sp_approve.add_argument("--ids", default="")
    sp_approve.set_defaults(fn=cmd_approve)
    
    # swarm visual
    sp_visual = swarm_sub.add_parser("visual", help="conferência visual de um MP4 renderizado (quadros JPEG a um modelo free com visão; 1 requisição)")
    _add_global_args(sp_visual, required_campaign=True, add_session_limit=False)
    sp_visual.add_argument("--video", default="", help="MP4 (padrão: cuts/C14/standard-interludes-b.mp4)")
    sp_visual.add_argument("--frames", type=int, default=10)
    sp_visual.add_argument("--session-limit", type=int, default=20)
    sp_visual.set_defaults(fn=cmd_visual)
    
    # swarm replay
    sp_replay = swarm_sub.add_parser("replay", help="replay OFFLINE do funil sobre respostas LLM congeladas (app/tests/golden/swarm_benavidez; 0 requisição)")
    _add_global_args(sp_replay, required_campaign=False, add_session_limit=False)
    sp_replay.add_argument("--json", action="store_true", help="saída JSON (para scripts)")
    sp_replay.set_defaults(fn=cmd_replay)

    # swarm metrics
    sp_metrics = swarm_sub.add_parser("metrics", help="métricas do PRD §6 sobre um run já gravado (0 requisição) -> runs/<run>/metrics.json")
    _add_global_args(sp_metrics, required_campaign=True, add_session_limit=False)
    sp_metrics.add_argument("--json", action="store_true", help="saída JSON (para scripts)")
    sp_metrics.set_defaults(fn=cmd_metrics)

    # swarm migrate-paths
    sp_migrate = swarm_sub.add_parser("migrate-paths", help="reescreve caminhos absolutos de runs antigos para relativos (dry-run por padrão)")
    _add_global_args(sp_migrate, required_campaign=True, add_session_limit=False)
    sp_migrate.add_argument("--apply", action="store_true", help="escreve as mudanças (sem isso é só dry-run)")
    sp_migrate.set_defaults(fn=cmd_migrate_paths)

    # swarm benchmark
    sp_benchmark = swarm_sub.add_parser("benchmark", help="mede o swarm contra prata/rótulos (0 requisição) -> benchmark.json + docs/planejamento/benchmark-swarm.md")
    _add_global_args(sp_benchmark, required_campaign=True)
    sp_benchmark.set_defaults(fn=cmd_benchmark)
    
    # swarm visual-plan
    sp_visual_plan = swarm_sub.add_parser("visual-plan", help="plano visual (visual_plan/1) do nível avançado escrito por modelos free e validado pelo código -> cortes/C##/<metadados>/clip-adv-swarm.json")
    _add_global_args(sp_visual_plan, required_campaign=True, add_session_limit=False)
    sp_visual_plan.add_argument("--clip", required=True, help="id do clipe (ex.: C24); lê <metadados>/clip-ai-draft.json ou clip.json")
    sp_visual_plan.add_argument("--candidates", type=int, default=1, help="N planos com N modelos diferentes; escolhe pela pontuação do código")
    sp_visual_plan.add_argument("--session-limit", type=int, default=300)
    sp_visual_plan.set_defaults(fn=cmd_visual_plan)
    
    # swarm interludes
    sp_interludes = swarm_sub.add_parser("interludes", help="interlúdios de motion de um clipe com TIPOS NOVOS de animação criados por modelos free (planejador + designer best-of-3 + crítica de visão) -> clip-i-swarm.json + runs/<run>/interludes_swarm.json")
    _add_global_args(sp_interludes, required_campaign=True, add_session_limit=False)
    sp_interludes.add_argument("--clip", required=True)
    sp_interludes.add_argument("--candidates", type=int, default=3, help="planos candidatos (modelos diferentes)")
    sp_interludes.add_argument("--new-types", type=int, default=0, help="tipos novos de animação a pedir/criar")
    sp_interludes.add_argument("--render", action="store_true", help="se o pré-voo passar sem ERRO, renderiza cuts/C##/standard-interludes-<version>.mp4 + clip-score + miniaturas/visão")
    sp_interludes.add_argument("--version", default="c")
    sp_interludes.add_argument("--session-limit", type=int, default=300)
    sp_interludes.set_defaults(fn=cmd_interludes)
    
    # swarm make
    sp_make = swarm_sub.add_parser("make", help="por clipe: fit -> creator -> visual_planner -> pré-voo -> (--render) render -> clip-score -> (--visual) visão; resumo em runs/<run>/RESULTADO.md")
    _add_global_args(sp_make, required_campaign=True, add_session_limit=False)
    sp_make.add_argument("--ids", default="", help="ids de documentos/moments.md (m101,m203 ou ep:m101): monta o clip.json simple-plus + _fontes/<v>/broll.md + pré-voo (--render renderiza sem ERRO); com --episode resolve ids repetidos")
    sp_make.add_argument("--clips", default="", help="clipes já existentes em cuts/ (C24,C25)")
    sp_make.add_argument("--recipe", default="", help="com --ids só podcasts/simple/plus (simple-plus); com --clips: a do rascunho (podcasts/advanced-papel aciona o visual_planner)")
    sp_make.add_argument("--render", action="store_true", help="renderiza se o pré-voo não tiver ERRO (local, sem tokens)")
    sp_make.add_argument("--visual", action="store_true", help="conferência por quadros (modelo free com visão; 1 requisição por clipe renderizado)")
    sp_make.add_argument("--version", default="", help="letra da versão do MP4 (padrão: a com --ids; s com --clips)")
    sp_make.add_argument("--candidates", type=int, default=1)
    sp_make.add_argument("--session-limit", type=int, default=300)
    sp_make.add_argument("--recipes", default="", help="rodada em massa (use com --clips e --render): standard,standard-interludes -> MP4s novos + post.md + sheet")
    sp_make.add_argument("--post", action="store_true", default=True, help="gera post.md se não existir")
    sp_make.set_defaults(fn=cmd_make)
    
    # swarm post
    sp_post = swarm_sub.add_parser("post", help="gera/regera SÓ o pacote de postagem (SEO: títulos, legenda, descrição do YouTube, keywords) de um clipe -> cuts/C##/<receita>.post.md")
    _add_global_args(sp_post, required_campaign=True, add_session_limit=False)
    sp_post.add_argument("--clip", required=True, help="id do clipe (ex.: C24)")
    sp_post.add_argument("--spec", default="", help="clip json em _fontes/ sem .json (padrão: clip-ai-draft, senão clip)")
    sp_post.add_argument("--regen", action="store_true", help="refaz mesmo com pacote existente")
    sp_post.add_argument("--session-limit", type=int, default=30)
    sp_post.set_defaults(fn=cmd_post)
    
    # swarm doctor
    sp_doctor = swarm_sub.add_parser("doctor", help="valida chaves, campanha, episódios, budget, modelos (0 requisição)")
    _add_global_args(sp_doctor, required_campaign=True, add_session_limit=False)
    sp_doctor.add_argument("--session-limit", type=int, default=150)
    sp_doctor.set_defaults(fn=cmd_doctor)
    
    # ========================================================================
    # COMPATIBILIDADE: mantém os comandos antigos swarm-* como aliases
    # (para não quebrar scripts existentes)
    # ========================================================================
    def _wrap_old(cmd_name, new_fn):
        """Wrapper que traduz args antigos para a nova estrutura."""
        def wrapper(a):
            # Converte args do formato antigo para o novo
            a.campaign = getattr(a, 'campaign', None) or getattr(a, 'campaign', '')
            return new_fn(a)
        return wrapper
    
    # swarm-run (alias)
    sp = sub.add_parser("swarm-run", help="[DEPRECADO] Use 'clippia swarm run' — roda o grafo do swarm (retomável): pool -> nota -> moments.json")
    sp.add_argument("--provider", choices=["openrouter", "nvidia"], default="nvidia")
    cliargs.add_campaign_args(sp)
    sp.add_argument("--run", default="", help="pasta runs/<...>_swarm (padrão: a mais recente)"); sp.add_argument("--new", action="store_true", help="começa um run novo")
    sp.add_argument("--t-min", type=float, default=None, help="padrão: t_min da campanha (FilePolicy; 0 = episódio inteiro)")
    sp.add_argument("--until", default="", help="para depois desta fase"); sp.add_argument("--session-limit", type=int, default=150)
    sp.add_argument("--with", dest="with_", default="", help="fases opcionais a incluir (ex.: visual_check)")
    sp.add_argument("--with-stories", action="store_true", help="inclui stories completas no episode_map (padrão: minimalista, só chapters/people/brands/tone/candidates)")
    sp.add_argument("--fresh", action="store_true", help="com --new: namespace novo de cache (ns-<run>) para medir custo real")
    sp.add_argument("--ignore-transcript-health", action="store_true",
                    help="[DEPRECADA, sem efeito] a saúde da transcrição só avisa; nada bloqueia o run")
    sp.set_defaults(fn=cmd_run)
    
    # swarm-status (alias)
    sp = sub.add_parser("swarm-status", help="[DEPRECADO] Use 'clippia swarm status' — estado de cada fase do run do swarm")
    cliargs.add_campaign_args(sp); sp.add_argument("--run", default=""); sp.set_defaults(fn=cmd_status)
    
    # swarm-approve (alias)
    sp = sub.add_parser("swarm-approve", help="[DEPRECADO] o portão saiu: escolha ids em documentos/moments.md e rode `clippia swarm make --ids`")
    cliargs.add_campaign_args(sp); sp.add_argument("phase", nargs="?", default=""); sp.add_argument("--ids", default=""); sp.add_argument("--run", default="")
    sp.set_defaults(fn=cmd_approve)
    
    # swarm-visual (alias)
    sp = sub.add_parser("swarm-visual", help="[DEPRECADO] Use 'clippia swarm visual' — conferência visual de um MP4 renderizado")
    sp.add_argument("--provider", choices=["openrouter", "nvidia"], default="nvidia")
    cliargs.add_campaign_args(sp); sp.add_argument("--video", default="", help="MP4 (padrão: cuts/C14/standard-interludes-b.mp4)"); sp.add_argument("--frames", type=int, default=10)
    sp.add_argument("--run", default=""); sp.add_argument("--session-limit", type=int, default=20); sp.set_defaults(fn=cmd_visual)
    
    # swarm-benchmark (alias)
    sp = sub.add_parser("swarm-benchmark", help="[DEPRECADO] Use 'clippia swarm benchmark' — mede o swarm contra prata/rótulos (0 requisição)")
    cliargs.add_campaign_args(sp); sp.add_argument("--run", default=""); sp.add_argument("--t-min", type=float, default=None); sp.set_defaults(fn=cmd_benchmark)
    
    # swarm-visual-plan (alias)
    sp = sub.add_parser("swarm-visual-plan", help="[DEPRECADO] Use 'clippia swarm visual-plan' — plano visual do nível avançado")
    sp.add_argument("--provider", choices=["openrouter", "nvidia"], default="nvidia")
    cliargs.add_campaign_args(sp); sp.add_argument("--clip", required=True); sp.add_argument("--candidates", type=int, default=1)
    sp.add_argument("--run", default=""); sp.add_argument("--session-limit", type=int, default=300); sp.set_defaults(fn=cmd_visual_plan)
    
    # swarm-interludes (alias)
    sp = sub.add_parser("swarm-interludes", help="[DEPRECADO] Use 'clippia swarm interludes' — interlúdios com tipos novos")
    sp.add_argument("--provider", choices=["openrouter", "nvidia"], default="nvidia")
    cliargs.add_campaign_args(sp); sp.add_argument("--clip", required=True); sp.add_argument("--run", default="")
    sp.add_argument("--candidates", type=int, default=3); sp.add_argument("--new-types", type=int, default=0)
    sp.add_argument("--render", action="store_true"); sp.add_argument("--version", default="c")
    sp.add_argument("--session-limit", type=int, default=300); sp.set_defaults(fn=cmd_interludes)
    
    # swarm-make (alias)
    sp = sub.add_parser("swarm-make", help="[DEPRECADO] Use 'clippia swarm make' — pipeline completo por clipe")
    sp.add_argument("--provider", choices=["openrouter", "nvidia"], default="nvidia")
    cliargs.add_campaign_args(sp); sp.add_argument("--run", default=""); sp.add_argument("--new", action="store_true")
    sp.add_argument("--ids", default=""); sp.add_argument("--clips", default="")
    sp.add_argument("--recipe", default=""); sp.add_argument("--render", action="store_true"); sp.add_argument("--visual", action="store_true")
    sp.add_argument("--version", default=""); sp.add_argument("--candidates", type=int, default=1)
    sp.add_argument("--session-limit", type=int, default=300)
    sp.add_argument("--recipes", default=""); sp.add_argument("--post", action="store_true", default=True)
    sp.set_defaults(fn=cmd_make)
    
    # swarm-post (alias)
    sp = sub.add_parser("swarm-post", help="[DEPRECADO] Use 'clippia swarm post' — pacote de postagem (SEO) de um clipe")
    sp.add_argument("--provider", choices=["openrouter", "nvidia"], default="nvidia")
    cliargs.add_campaign_args(sp); sp.add_argument("--clip", required=True)
    sp.add_argument("--spec", default=""); sp.add_argument("--regen", action="store_true")
    sp.add_argument("--run", default=""); sp.add_argument("--session-limit", type=int, default=30); sp.set_defaults(fn=cmd_post)
    
    # swarm-doctor (alias)
    sp = sub.add_parser("swarm-doctor", help="[DEPRECADO] Use 'clippia swarm doctor' — valida chaves, campanha, budget, modelos")
    sp.add_argument("--provider", choices=["openrouter", "nvidia"], default="nvidia")
    cliargs.add_campaign_args(sp)
    sp.add_argument("--run", default=""); sp.add_argument("--new", action="store_true")
    sp.add_argument("--session-limit", type=int, default=150); sp.set_defaults(fn=cmd_doctor)
