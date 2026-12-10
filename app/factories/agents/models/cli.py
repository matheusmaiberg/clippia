"""Comandos da factory models (infra de IA, OpenRouter + NVIDIA direto): llm-models-refresh, llm-ping, prompts-check, llm-budget, llm-task-smoke.

  clippia llm-models-refresh [--provider openrouter|nvidia]  # baixa catálogo, grava cache
  clippia llm-ping [--model ID] [--provider openrouter|nvidia]  # UMA chamada mínima ao vivo
  clippia llm-task-smoke [--provider openrouter|nvidia]      # trecho real de 60 s -> JSON, com cache
A chave (OPENROUTER_API_KEY ou NVIDIA_API_KEY) vem do ambiente ou do .env; NUNCA é impressa (toda saída passa por mask).
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

from core import cliargs
from core.paths import PROJECT_ROOT, Campaign

ENV_PATH = PROJECT_ROOT / ".env"
DOC_PATH = PROJECT_ROOT / "docs" / "planejamento" / "06_swarm" / "openrouter-modelos-free.md"


def _setup(a, need_catalog: bool = True):
    from core import llm_catalog, llm_client
    from core.llm_budget import Budget
    c = Campaign.find(a.campaign)
    cache = c.cache_dir / "llm"
    provider = getattr(a, "provider", "nvidia")
    
    if provider == "nvidia":
        catalog = llm_catalog.load_nvidia(cache)
        if need_catalog and not catalog:
            raise SystemExit("catálogo NVIDIA em cache ausente: rode `clippia llm-models-refresh --provider nvidia` primeiro")
        key = llm_client.get_setting("NVIDIA_API_KEY", env_path=ENV_PATH)
        base_url = llm_client.get_setting("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1", ENV_PATH)
        app_title = llm_client.get_setting("NVIDIA_APP_TITLE", "clipping-pipeline", ENV_PATH)
        data_collection = "allow"
    else:
        catalog = llm_catalog.load(cache)
        if need_catalog and not catalog:
            raise SystemExit("catálogo em cache ausente: rode `clippia llm-models-refresh` primeiro")
        key = llm_client.get_setting("OPENROUTER_API_KEY", env_path=ENV_PATH)
        base_url = llm_client.get_setting("OPENROUTER_BASE_URL", llm_client.DEFAULT_BASE, ENV_PATH)
        app_title = llm_client.get_setting("OPENROUTER_APP_TITLE", "clipping-pipeline", ENV_PATH)
        data_collection = llm_client.get_setting("OPENROUTER_DATA_COLLECTION", "deny", ENV_PATH)
    
    budget = Budget(cache, session_limit=getattr(a, "session_limit", 150))
    client = llm_client.LLMClient(
        cache, catalog, api_key=key, base_url=base_url,
        app_title=app_title, budget=budget, data_collection=data_collection, only_free=(provider == "openrouter"), provider=provider)
    return c, cache, catalog, client, key


def _fail(e: Exception, key: str) -> None:
    from core.llm_client import mask
    print(f"ERRO: {type(e).__name__}: {mask(e, key)}", file=sys.stderr)
    raise SystemExit(1)


def _caps(e: dict) -> str:
    sp = set(e.get("supported_parameters") or [])
    return ", ".join(x for x in ("tools", "structured_outputs", "response_format", "reasoning") if x in sp) or "-"


def render_models_doc(catalog: dict, fetched_at: str) -> str:
    from core.llm_catalog import free_models, is_free
    ok = free_models(catalog)
    ban = [e for e in catalog.values() if is_free(e) and e not in ok]
    L = [f"# Modelos gratuitos do OpenRouter (gerado por `llm-models-refresh` em {fetched_at})", "",
         "Fonte: GET https://openrouter.ai/api/v1/models (público). Gratuito = id `:free` e pricing prompt/completion = 0; só saída de texto é usável (sem mídia gerada).",
         f"Catálogo: {len(catalog)} modelos; {len(ok)} gratuitos usáveis; {len(ban)} gratuitos banidos (saída não é texto).", "",
         "| id | contexto | entrada -> saída | capacidades | máx. saída |", "|---|---|---|---|---|"]
    for e in ok:
        L.append(f"| `{e['id']}` | {e.get('context_length') or '?'} | {'+'.join(e['input_modalities'])} -> {'+'.join(e['output_modalities'])} | {_caps(e)} | {e.get('max_completion_tokens') or '?'} |")
    if ban:
        L += ["", "## Banidos (gratuitos, mas a saída não é só texto)"] + [f"- `{e['id']}`: saída {'+'.join(e['output_modalities'])}" for e in ban]
    return "\n".join(L) + "\n"


def cmd_refresh(a) -> None:
    from core import llm_catalog, llm_client
    from core.atomicio import write_text
    from core.llm_client import default_transport
    c = Campaign.find(a.campaign)
    provider = getattr(a, "provider", "nvidia")
    key = llm_client.get_setting("NVIDIA_API_KEY", env_path=ENV_PATH) if provider == "nvidia" else ""
    
    try:
        if provider == "nvidia":
            catalog = llm_catalog.fetch_nvidia(default_transport, api_key=key)
            doc_path = PROJECT_ROOT / "docs" / "planejamento" / "06_swarm" / "nvidia-modelos.md"
            save_func = llm_catalog.nvidia_save
        else:
            catalog = llm_catalog.fetch(default_transport)
            doc_path = DOC_PATH
            save_func = llm_catalog.save
    except Exception as e:
        _fail(e, "")
    
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    save_func(c.cache_dir / "llm", catalog, now)
    
    if provider == "openrouter":
        write_text(doc_path, render_models_doc(catalog, now))
        free = llm_catalog.free_models(catalog)
        print(f"catálogo: {len(catalog)} modelos; gratuitos usáveis: {len(free)}")
        for e in free:
            print(f"  {e['id']}  ctx={e.get('context_length')}  [{_caps(e)}]")
    else:
        # NVIDIA: mostra todos os modelos do catálogo embutido
        print(f"catálogo NVIDIA: {len(catalog)} modelos")
        for e in catalog.values():
            ctx = e.get('context_length', '?')
            caps = _caps(e)
            pricing = e.get('pricing', {})
            print(f"  {e['id']}  ctx={ctx}  [{caps}]  pricing={pricing}")
    
    print(f"gravado: {llm_catalog.path_for(c.cache_dir / 'llm') if provider == 'openrouter' else llm_catalog.nvidia_path_for(c.cache_dir / 'llm')}\n         {doc_path}")


def cmd_ping(a) -> None:
    from core import prompt_store
    from . import router
    c, cache, catalog, client, key = _setup(a)
    model = a.model or router.pick("ping", catalog, provider=getattr(a, "provider", "nvidia"))
    if not model:
        raise SystemExit("nenhum modelo gratuito utilizável no catálogo para ping")
    p = prompt_store.load("ping")
    try:
        r = client.complete(model=model, prompt_id="ping", prompt_sha1=p.sha1, system="You are a terse assistant.", user=p.text,
                            params={"temperature": 0.0}, expect_json=False, use_cache=False)
    except Exception as e:
        _fail(e, key)
    print(f"ok  modelo={model}  servido_por={r.served_by or '?'}  latência={r.latency_s:.1f}s  requisições={r.requests_rede}  tokens={r.usage}")
    print(f"resposta: {r.text.strip()[:120]!r}")


def cmd_budget(a) -> None:
    from core.llm_budget import Budget
    c = Campaign.find(a.campaign)
    s = Budget(c.cache_dir / "llm", session_limit=a.session_limit).snapshot()
    print(f"dia {s['dia']}: {s['hoje']}/{s['limite_dia']} requisições | sessão: {s['sessao']}/{s['limite_sessao']} | limite {s['rpm']} req/min")
    for d, n in s["dias"].items():
        print(f"  {d}: {n}")


def cmd_prompts_check(_a) -> None:
    from core import prompt_store as ps
    erros = []
    for p in ps.all_files():
        e = ps.problems(p)
        erros += e
        print(f"{'ERRO' if e else 'ok  '} {p.name}" + ("" if e else f"  sha1={ps.load(*_split(p)).sha1}"))
    sus = ps.inline_prompt_suspects()
    for s in sus:
        print(f"AVISO prompt embutido? {s}")
    print(f"{len(ps.all_files())} prompts, {len(erros)} erros, {len(sus)} suspeitas de prompt inline")
    if erros:
        for e in erros:
            print("  -", e)
        raise SystemExit(1)


def _split(p: Path) -> tuple[str, int]:
    from core.prompt_store import FILE_RE
    m = FILE_RE.match(p.name)
    return m.group(1), int(m.group(2))


def excerpt(doc: dict, start: float, dur: float) -> str:
    """Texto dos segmentos que tocam [start, start+dur] (função pura)."""
    return " ".join(s["text"].strip() for s in doc["segments"] if s["end"] > start and s["start"] < start + dur)


def check_smoke(d) -> str | None:
    if not isinstance(d, dict) or not isinstance(d.get("topic"), str) or not d["topic"].strip():
        return "campo 'topic' ausente"
    k = d.get("keywords")
    if not (isinstance(k, list) and len(k) == 3 and all(isinstance(x, str) and x.strip() for x in k)):
        return "'keywords' deve ser lista com exatamente 3 strings"
    return None


def cmd_smoke(a) -> None:
    from core import prompt_store
    from core.atomicio import read_json
    from . import router
    c, cache, catalog, client, key = _setup(a)
    models = [a.model] if a.model else router.ranked("smoke", catalog, provider=getattr(a, "provider", "nvidia"))[:4]          # cadeia: falhou num modelo, tenta o próximo free
    if not models:
        raise SystemExit("nenhum modelo gratuito utilizável para a tarefa")
    doc = read_json(c.transcricao / f"{a.episode}.aligned.json")
    trecho = excerpt(doc, a.start, a.dur)
    p = prompt_store.load("smoke")
    try:
        r, trail = client.complete_chain(models, prompt_id=f"smoke_v{p.version}", prompt_sha1=p.sha1, system="You are a precise JSON generator.",
                                         user=p.render(TRECHO=trecho), params={"temperature": 0.2}, validate=check_smoke)
    except Exception as e:
        _fail(e, key)
    model = r.model
    for t in trail[:-1]:
        print(f"  fallback: {t['model']} falhou ({t.get('erro', '')[:100]})")
    print(f"trecho: {a.start:.0f}-{a.start + a.dur:.0f} s ({len(trecho.split())} palavras) | modelo={model} | cache={'HIT' if r.cached else 'miss'} | "
          f"requisições gastas={r.requests_rede} | tokens={r.usage} | gastas hoje={client.budget.used_today()}")
    print(f"tópico: {r.data['topic']}\npalavras-chave: {', '.join(r.data['keywords'])}")


def register(sub) -> None:
    sp = sub.add_parser("llm-models-refresh", help="baixa o catálogo público (OpenRouter ou NVIDIA direto) e lista os modelos")
    sp.add_argument("--campaign", default=cliargs.DEFAULT_CAMPAIGN)
    sp.add_argument("--provider", choices=["openrouter", "nvidia"], default="nvidia", help="provedor: nvidia (padrão, direto, pago) ou openrouter (gratuito)")
    sp.set_defaults(fn=cmd_refresh)
    
    sp = sub.add_parser("llm-ping", help="UMA chamada mínima ao vivo a um modelo (mostra ok/latência/tokens; nunca a chave)")
    sp.add_argument("--campaign", default=cliargs.DEFAULT_CAMPAIGN)
    sp.add_argument("--model", default="")
    sp.add_argument("--provider", choices=["openrouter", "nvidia"], default="nvidia")
    sp.add_argument("--session-limit", type=int, default=150)
    sp.set_defaults(fn=cmd_ping)
    
    sp = sub.add_parser("prompts-check", help="valida frontmatter/índice dos prompts e procura prompt embutido em código")
    sp.set_defaults(fn=cmd_prompts_check)
    
    sp = sub.add_parser("llm-budget", help="requisições gastas hoje e na sessão")
    sp.add_argument("--campaign", default=cliargs.DEFAULT_CAMPAIGN)
    sp.add_argument("--session-limit", type=int, default=150)
    sp.set_defaults(fn=cmd_budget)
    
    sp = sub.add_parser("llm-task-smoke", help="trecho real de 60 s -> JSON (tópico + 3 palavras-chave) via modelo, com cache")
    cliargs.add_campaign_args(sp)
    sp.add_argument("--start", type=float, default=600.0)
    sp.add_argument("--dur", type=float, default=60.0)
    sp.add_argument("--model", default="")
    sp.add_argument("--provider", choices=["openrouter", "nvidia"], default="nvidia")
    sp.add_argument("--session-limit", type=int, default=150)
    sp.set_defaults(fn=cmd_smoke)
