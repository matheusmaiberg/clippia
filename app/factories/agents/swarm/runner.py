"""Runner de FASES do swarm: executa o grafo declarado em swarm.json (swarm/1), fase a fase, em <campanha>/runs/<data>_swarm/.

- Cada fase grava <fase>.json (`swarm_phase/1`, escrita atômica): modelo usado, trilha de fallback, requisições gastas, sha1 dos prompts, sha1 da entrada.
- RETOMÁVEL: fase com `input_sha1` igual ao de agora é pulada (0 requisição, nem cache é consultado). Entrada mudou = a fase e as seguintes rodam de novo
  (o cache por sha1 do cliente LLM ainda evita requisição repetida).
- Portão humano (`gate: true`): ao terminar a fase grava <fase>.gate.md e PARA; as fases que dependem dela só rodam depois de `swarm-approve <fase>`
  (<fase>.approved.json, preso ao sha1 da saída: refazer a fase invalida a aprovação).
- `soft_gate: ["critic"]` numa fase: roda MESMO sem aprovação, em modo PROVISÓRIO (lista de trabalho = vereditos aprovado/ajustar do portão aberto; a saída
  leva `provisional: true`); aprovado o portão, a fase refaz (as chamadas LLM iguais saem do cache). Fase sem soft_gate continua bloqueada até a aprovação.
- `optional: true`: a fase só roda com `--with` (ex.: visual_check precisa de MP4 renderizado e usa um modelo com visão).
Agente = módulo em agentes/ com VERSION, PROMPTS (ids em app/prompts/), run(ctx) -> dict e, se tiver portão, gate_md/gate_ids.
"""
from __future__ import annotations

import contextlib
import importlib
import json
import os
import random
import time
from datetime import datetime
from pathlib import Path

from core.atomicio import read_json, write_json, write_text
from core.hashing import sha1_json
from core.paths import Campaign
from core import log as clog


@contextlib.contextmanager
def _campaign_lock(c: Campaign):
    """Lock por campanha (arquivo .clippia/<campanha>.lock) para evitar race conditions na criação de runs.
    Windows: usa msvcrt.locking se disponível; fallback para rename atômico.
    """
    lock_dir = c.interno
    lock_dir.mkdir(parents=True, exist_ok=True)
    lock_path = lock_dir / f"{c.name}.lock"
    lock_path.touch(exist_ok=True)

    fh = None
    acquired = False
    try:
        fh = lock_path.open("r+")
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        acquired = True
        yield
    except (OSError, ImportError):
        # Fallback: rename atômico (cria arquivo temporário e renomeia)
        tmp = lock_dir / f".{c.name}.lock.tmp"
        try:
            tmp.write_text(str(os.getpid()), encoding="utf-8")
            tmp.rename(lock_path)  # atômico no Windows e POSIX
            acquired = True
            yield
        except OSError:
            raise SystemExit(f"não foi possível obter lock da campanha {c.name!r}; outro swarm-run está rodando?")
        finally:
            if acquired:
                try:
                    lock_path.unlink(missing_ok=True)
                except OSError:
                    pass
    finally:
        if acquired and fh is not None:
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
            fh.close()

GRAPH_PATH = Path(__file__).with_name("swarm.json")
SCHEMA = "swarm/1"
RUN_SCHEMA = "swarm_run/1"
PHASE_SCHEMA = "swarm_phase/2"
PHASE_SCHEMA_LEGACY = "swarm_phase/1"


def load_graph(path: Path = GRAPH_PATH) -> dict:
    g = json.loads(Path(path).read_text(encoding="utf-8"))
    if g.get("schema") != SCHEMA:
        raise ValueError(f"{path}: schema deve ser {SCHEMA}")
    seen: set[str] = set()
    for p in g["phases"]:
        bad = [i for i in p.get("inputs", []) if i not in seen]
        if bad:
            raise ValueError(f"fase {p['id']}: entradas {bad} não vêm antes dela no grafo")
        seen.add(p["id"])
    return g


def agent_module(name: str):
    return importlib.import_module(f"factories.agents.swarm.agentes.{name}")


def validate_run(name: str | None) -> None:
    """--run é só o nome de uma pasta dentro de <campanha>/runs: nunca um caminho."""
    if not name:
        return
    raw = str(name)
    p = Path(raw)
    if p.is_absolute() or p.drive or ".." in p.parts or "/" in raw or "\\" in raw:
        raise SystemExit(f"--run não aceita caminho ({raw!r}); use só o nome da pasta em <campanha>/runs (sem '/' ou '..')")


def _tem_fase(d: Path) -> bool:
    """Run "usável": já gravou ao menos uma fase (um --new vazio não esconde o run bom)."""
    return any(x.is_file() for x in d.glob("*.json"))


def latest_run(c: Campaign) -> Path | None:
    """Run mais recente COM conteúdo (nunca cria pasta)."""
    ex = [d for d in sorted(c.runs.glob("*_swarm")) if _tem_fase(d)] if c.runs.exists() else []
    return ex[-1] if ex else None


def find_run(c: Campaign, name: str | None = None, new: bool = False) -> Path:
    if name:
        validate_run(name)
        if new:
            raise SystemExit("--run e --new são exclusivos: escolha um run existente ou crie um novo")
        d = c.runs / name
        if not d.is_dir():
            raise SystemExit(f"run {name!r} não existe em {c.runs}")
        return d
    # Lock só quando vamos criar um novo run (new=True ou nenhum existente)
    if new:
        with _campaign_lock(c):
            return c.new_run_dir("swarm")
    existing = latest_run(c)
    if existing is None:
        with _campaign_lock(c):
            existing = latest_run(c)
            if existing is None:
                return c.new_run_dir("swarm")
            return existing
    return existing


def _out(run: Path, pid: str) -> Path:
    return run / f"{pid}.json"


def _gate_md(run: Path, pid: str) -> Path:
    return run / f"{pid}.gate.md"


def _appr(run: Path, pid: str) -> Path:
    return run / f"{pid}.approved.json"


def read_phase(run: Path, pid: str) -> dict | None:
    p = _out(run, pid)
    return read_json(p) if p.exists() else None


def phase_exec(ph: dict | None) -> dict:
    """Semântica de execução de uma fase (`swarm_phase/2`). Run antigo (`/1`) = 'desconhecido',
    mas `cache_hits` ainda é deduzido dos calls gravados. Nunca confunde 'pulada' com 'cache hit'."""
    if not ph:
        return {"exec": "ausente", "net_requests": 0, "cache_hits": 0, "wall_s_real": 0.0,
                "wall_s_origin": 0.0, "origin": ""}
    ex = ph.get("exec") or {}
    calls = ph.get("calls") or []
    hits = ex.get("cache_hits")
    if hits is None:
        hits = sum(1 for c in calls if c.get("cache"))
    net = ex.get("net_requests")
    if net is None:
        net = ph.get("requests", 0)
    origins = [c.get("cache_origin") for c in calls if c.get("cache") and c.get("cache_origin")]
    uniq = sorted(set(origins))
    origin = ex.get("origin") or (uniq[0] if len(uniq) == 1 else (f"{uniq[0]} +{len(uniq) - 1}" if uniq else ""))
    origin_s = ex.get("wall_s_origin")
    if origin_s is None:
        origin_s = sum(float(c.get("cache_latency_s") or 0) for c in calls if c.get("cache"))
    return {"exec": ex.get("exec") or "desconhecido", "net_requests": int(net), "cache_hits": int(hits),
            "wall_s_real": float(ex.get("wall_s_real", ph.get("wall_s", 0.0) or 0.0)),
            "wall_s_origin": round(float(origin_s), 1), "origin": origin}


def classificar_fase(data: dict) -> tuple[str, int]:
    """-> (status, janelas_falhas) do `data` devolvido por uma fase: 'ok' | 'parcial' | 'erro'.
    'erro' = falha total: a fase não é gravada, para o grafo não pular depois um resultado vazio."""
    st = str((data or {}).get("status") or "ok")
    if st not in ("ok", "parcial", "erro"):
        st = "ok"
    falhas = int(((data or {}).get("metrics") or {}).get("janelas_falhas") or 0)
    return st, falhas


def exec_summary(calls: list[dict], spent: int, wall_s: float) -> dict:
    """`exec` de uma fase a partir dos calls do Ctx (o que foi rede, o que veio do L1 e quanto custou)."""
    hits = [c for c in calls if c.get("cache")]
    origins = sorted({c.get("cache_origin") for c in hits if c.get("cache_origin")})
    kind = ("mixed" if spent and hits else "fresh" if spent else "cache_hit" if hits else "vazio")
    return {"exec": kind, "net_requests": int(spent), "cache_hits": len(hits),
            "wall_s_real": round(wall_s, 1),
            "wall_s_origin": round(sum(float(c.get("cache_latency_s") or 0) for c in hits), 1),
            "origin": origins[0] if len(origins) == 1 else (f"{origins[0]} +{len(origins) - 1}" if origins else "")}


def write_run_meta(run: Path, c: Campaign, episode: str, graph: dict, units_key: str, client, *,
                   fresh: bool = False, parent_run: str = "", t_min: float = 0.0) -> dict:
    """Grava/atualiza `run.json` (`swarm_run/1`): identidade do run, units, grafo, provider e parentesco."""
    p = run / "run.json"
    old = read_json(p) if p.exists() else {}
    now = datetime.now().isoformat(timespec="seconds")
    doc = {**old, "schema": RUN_SCHEMA, "run": run.name, "campaign": c.name, "episode": episode,
           "created": old.get("created") or now, "updated": now,
           "parent_run": parent_run or old.get("parent_run") or "", "fresh": bool(fresh or old.get("fresh")),
           "cache_ns": getattr(client, "cache_ns", "") or old.get("cache_ns", ""),
           "provider": getattr(client, "provider", ""), "units_sha1": units_key,
           "graph_sha1": sha1_json(graph), "t_min": float(t_min or 0.0), "params": graph.get("params", {})}
    write_json(p, doc, indent=1)
    return doc


def record_health(run: Path, health: dict, *, override: bool = False, blocked: bool = False) -> dict:
    """Grava no `run.json` o veredito de `transcript_health` (e o override, se houve)."""
    p = run / "run.json"
    doc = read_json(p) if p.exists() else {}
    g = health.get("gate") or {}
    doc["health"] = {"status": health.get("status", ""), "speech_ratio": health.get("speech_ratio"),
                     "fala_perdida_s": health.get("fala_perdida_s"),
                     "fala_perdida_ratio": health.get("fala_perdida_ratio"),
                     "janelas": g.get("janelas") or [], "motivos": g.get("motivos") or [],
                     "override": bool(override), "blocked": bool(blocked),
                     "source": (health.get("source") or {}).get("key", "")}
    doc["updated"] = datetime.now().isoformat(timespec="seconds")
    write_json(p, doc, indent=1)
    return doc


def _rel_path(raw: str, root: Path) -> str | None:
    """Caminho absoluto -> relativo à campanha (`/`), ou None se não for caminho absoluto."""
    if not raw or raw.startswith(("http://", "https://")):
        return None
    p = Path(raw)
    if not p.is_absolute():
        return None
    try:
        return p.resolve().relative_to(root.resolve()).as_posix()  # type: ignore[arg-type]
    except ValueError:
        pass
    low, norm = raw.replace("\\", "/").lower(), raw.replace("\\", "/")
    for marker in ("/cortes/", "/documentos/", "/runs/", "/transcricao/", "/bruto/", "/avaliacao/",
                   "/cameras/", "/identidade/", "/.clippia/"):
        k = low.rfind(marker)
        if k >= 0:
            return norm[k + 1:]
    return None


def _rewrite_paths(node, root: Path, changes: list[dict], where: str):
    if isinstance(node, dict):
        for k, v in node.items():
            if isinstance(v, str):
                rel = _rel_path(v, root)
                if rel is not None:
                    changes.append({"file": where, "campo": k, "antes": v, "depois": rel})
                    node[k] = rel
            else:
                _rewrite_paths(v, root, changes, where)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            if isinstance(v, str):
                rel = _rel_path(v, root)
                if rel is not None:
                    changes.append({"file": where, "campo": f"[{i}]", "antes": v, "depois": rel})
                    node[i] = rel
            else:
                _rewrite_paths(v, root, changes, where)


def migrate_paths(c: Campaign, run: Path, apply: bool = False) -> list[dict]:
    """Reescreve caminhos ABSOLUTOS de um run antigo para relativos à campanha. Dry-run por padrão."""
    changes: list[dict] = []
    for p in sorted(Path(run).rglob("*.json")):
        try:
            doc = read_json(p)
        except ValueError:
            continue
        rel = p.relative_to(run).as_posix()
        before = len(changes)
        _rewrite_paths(doc, c.root, changes, rel)
        if apply and len(changes) > before:
            write_json(p, doc, indent=1)
    return changes


def approval(run: Path, pid: str) -> dict | None:
    """Aprovação válida (presa ao sha1 da saída atual da fase) ou None."""
    p, ph = _appr(run, pid), read_phase(run, pid)
    if not p.exists() or ph is None:
        return None
    a = read_json(p)
    return a if a.get("data_sha1") == ph["data_sha1"] else None


def write_approval(run: Path, pid: str, ids: list[str] | None) -> dict:
    ph = read_phase(run, pid)
    if ph is None:
        raise SystemExit(f"fase {pid!r} ainda não rodou em {run.name}")
    a = {"schema": "swarm_approval/1", "phase": pid, "data_sha1": ph["data_sha1"], "ids": ids or None, "at": datetime.now().isoformat(timespec="seconds")}
    write_json(_appr(run, pid), a, indent=1)
    return a


def invalidate_soft_gate_dependents(c: Campaign, run: Path, phase_id: str) -> list[str]:
    """Invalida as fases com soft_gate que dependem (direta ou indiretamente) da fase aprovada.
    
    Apaga os arquivos .json das fases dependentes para forçar re-execução na próxima swarm-run.
    Retorna a lista de fases invalidadas.
    """
    graph = load_graph()
    gated = {p["id"] for p in graph["phases"] if p.get("gate")}
    
    # Encontrar todas as fases que têm soft_gate apontando para phase_id
    # (direta ou indiretamente via cadeia de dependências)
    soft_gate_deps = set()
    
    def find_soft_gate_dependents(target_id: str) -> set[str]:
        """Encontra fases que têm soft_gate para target_id (direta ou transitivamente)."""
        deps = set()
        for p in graph["phases"]:
            if target_id in p.get("soft_gate", []):
                deps.add(p["id"])
                # Buscar recursivamente fases que dependem desta
                deps.update(find_soft_gate_dependents(p["id"]))
        return deps
    
    soft_gate_deps = find_soft_gate_dependents(phase_id)
    
    invalidated = []
    for pid in soft_gate_deps:
        phase_file = _out(run, pid)
        if phase_file.exists():
            phase_file.unlink()
            invalidated.append(pid)
            clog.info(f"fase {pid} invalidada (soft_gate depende de {phase_id})")
    
    return invalidated


def fingerprint(phase: dict, mod, params: dict, units_key: str, ups: dict, apps: dict) -> tuple[str, dict]:
    from core import prompt_store
    prompts = {pid: prompt_store.load(pid).sha1 for pid in mod.PROMPTS}
    fp = sha1_json({"phase": phase["id"], "agent": phase["agent"], "version": mod.VERSION, "prompts": prompts, "prompt_globals": prompt_store.globals_fingerprint(), "params": params, "units": units_key,
                    "ups": {k: v["data_sha1"] for k, v in ups.items()}, "approvals": {k: [(v or {}).get("ids"), bool((v or {}).get("provisional"))] for k, v in apps.items()}})
    return fp, prompts


def _params(graph: dict, phase: dict, c: Campaign | None = None, t_min: float | None = None) -> dict:
    """params globais do swarm.json (+ sobrescritas da CAMPANHA: t_min, aliases, peso_60s, bloco `swarm`) + os da fase."""
    base = graph.get("params", {})
    if c is not None:
        from core import campaign_cfg
        base = campaign_cfg.swarm_params(c, base, t_min=t_min)
    return {**base, **phase.get("params", {})}


def _deps(run: Path, graph: dict, phase: dict):
    """-> (ups, apps, bloqueio): saídas das entradas, aprovações dos portões, e motivo de bloqueio (None = pode rodar)."""
    gated = {p["id"] for p in graph["phases"] if p.get("gate")}
    ups, apps = {}, {}
    for dep in phase.get("inputs", []):
        ph = read_phase(run, dep)
        if ph is None:
            return ups, apps, f"falta a fase {dep!r}"
        ups[dep] = ph
        if dep in gated:
            a = approval(run, dep)
            if a is None and dep in phase.get("soft_gate", []):
                a = {"ids": None, "provisional": True}
            if a is None:
                return ups, apps, f"portão {dep!r} sem aprovação (leia {_gate_md(run, dep).name} e rode `swarm-approve {dep}`)"
            apps[dep] = a
    return ups, apps, None


def status(c: Campaign, episode: str, run: Path, graph: dict, t_min: float | None = None) -> list[dict]:
    from core.units_index import units_for
    ures, _ = units_for(c, episode)
    rows = []
    for p in graph["phases"]:
        mod = agent_module(p["agent"])
        ups, apps, block = _deps(run, graph, p)
        ph = read_phase(run, p["id"])
        row = {"id": p["id"], "agent": p["agent"], "gate": bool(p.get("gate")), "capability": p.get("capability")}
        row["opcional"] = bool(p.get("optional"))
        if ph is None:
            row["estado"] = "bloqueada" if block else ("opcional (--with)" if p.get("optional") else "pendente")
            row["motivo"] = block
        else:
            fp = fingerprint(p, mod, _params(graph, p, c, t_min), ures.key, ups, apps)[0] if block is None else None
            row["estado"] = "feita" if fp == ph["input_sha1"] else ("desatualizada" if block is None else "feita (entrada bloqueada)")
            row["requisicoes"], row["modelos"] = ph.get("requests"), ph.get("models")
            row["exec"] = phase_exec(ph)
            if p.get("gate"):
                row["portao"] = "aprovado" if approval(run, p["id"]) else "aguardando aprovação"
        rows.append(row)
    return rows


def run_graph(c: Campaign, episode: str, run: Path, graph: dict, client, catalog: dict, routing: dict, until: str | None = None, log=print, with_optional: tuple = (), t_min: float | None = None, with_stories: bool = False, fresh: bool = False, parent_run: str = "", ignore_health: bool = False) -> dict:
    from core.units_index import units_for
    from factories import stages  # noqa: F401  (registra o estágio units)
    from .agentes.common import Ctx
    from .cli import EXIT_OK, EXIT_HUMAN_GATE, EXIT_ERROR
    from core import log as clog
    ures, idx = units_for(c, episode)
    names = [p["id"] for p in graph["phases"]]
    if until and until not in names:
        raise SystemExit(f"--until {until!r} desconhecida; fases: {names}")
    write_run_meta(run, c, episode, graph, ures.key, client, fresh=fresh, parent_run=parent_run, t_min=t_min or 0.0)

    # T1.1: pré-voo da transcrição — fala perdida não pode gastar requisição sem decisão explícita.
    from core import transcript_health
    try:
        health = transcript_health.load(c, episode)
    except (ValueError, OSError) as e:
        health = None
        clog.warn("transcript_health indisponível", erro=str(e)[:200])
    if health is not None:
        ruim = health.get("status") == "erro"
        record_health(run, health, override=bool(ignore_health and ruim), blocked=bool(ruim and not ignore_health))
        if ruim and not ignore_health:
            g = health.get("gate") or {}
            jan = ", ".join(f"{w['start']:.0f}–{w['end']:.0f} s" for w in g.get("janelas") or [])
            detalhe = "; ".join(g.get("motivos") or [])
            raise SystemExit(
                f"transcrição reprovada no gate: {detalhe}" + (f" | janelas: {jan}" if jan else "") +
                ". Re-transcreva com `clippia transcribe --repair-gaps` ou rode com --ignore-transcript-health "
                "(a decisão fica registrada no run.json).")
        if ignore_health and ruim:
            clog.warn("gate de transcrição IGNORADO por decisão explícita", fala_perdida_s=health.get("fala_perdida_s"))

    spent_total, stopped = 0, None
    skipped = hits_total = 0
    wall_real_total = wall_origin_total = 0.0
    exit_code = EXIT_OK
    janelas_falhas_total, falha_total = 0, ""

    clog.step("grafo iniciado", run=run.name, fases=len(names))
    for p in graph["phases"]:
        pid, mod, params = p["id"], agent_module(p["agent"]), _params(graph, p, c, t_min)
        # REQ-EPM-01: Override with_stories for episode_map phase from CLI flag
        if pid == "episode_map" and with_stories:
            params = {**params, "with_stories": True}
        # Nome exibido: maiúscula, EPISODE MAP especial
        display_name = "EPISODE MAP" if pid == "episode_map" else pid.upper().replace("_", " ")
        
        if p.get("optional") and pid not in with_optional:
            clog.info(f"[{display_name}] opcional: pulada", reason=f"use --with {pid}")
            continue
        ups, apps, block = _deps(run, graph, p)
        if block:
            stopped = stopped or f"{pid}: {block}"
            clog.warn(f"[{display_name}] BLOQUEADA", reason=block)
            continue
        fp, prompts = fingerprint(p, mod, params, ures.key, ups, apps)
        ph = read_phase(run, pid)
        if ph is not None and ph["input_sha1"] == fp:
            skipped += 1
            ex = phase_exec(ph)
            clog.info(f"[{display_name}] pulada (fase já concluída)", input_sha1=fp[:12], exec_anterior=ex["exec"])
        else:
            clog.step(f"[{display_name}] rodando", agent=p['agent'], capability=p.get('capability') or '-')
            ctx = Ctx(c, idx, ures.key, episode, client, catalog, routing, dict(params),
                      inputs={k: v["data"] for k, v in ups.items()}, approvals=apps, run_dir=run)
            s0, t0 = client.budget.session, time.perf_counter()
            data = mod.run(ctx)
            spent = client.budget.session - s0
            phase_duration = time.perf_counter() - t0
            ex = exec_summary(ctx.calls, spent, phase_duration)
            status_fase, falhas = classificar_fase(data)
            if status_fase == "erro":
                spent_total += spent
                falha_total = f"{pid}: {falhas} janelas sem resposta, nenhuma aproveitável (fase não gravada)"
                clog.error(f"[{display_name}] FALHA TOTAL: {falha_total}", janelas_falhas=falhas)
                stopped = stopped or falha_total
                exit_code = EXIT_ERROR
                break
            if status_fase == "parcial":
                ex["status"] = "parcial"
                janelas_falhas_total += falhas
            hits_total += ex["cache_hits"]
            wall_real_total += phase_duration
            wall_origin_total += ex["wall_s_origin"]
            files = data.pop("_files", {})
            ph = {"schema": PHASE_SCHEMA, "phase": pid, "agent": p["agent"], "agent_version": mod.VERSION, "input_sha1": fp,
                  "data_sha1": sha1_json(data), "created": datetime.now().isoformat(timespec="seconds"), "units_sha1": ures.key,
                  "models": ctx.models, "calls": ctx.calls, "requests": spent, "wall_s": round(phase_duration, 1),
                  "exec": ex, "prompt_sha1": prompts, "gate": bool(p.get("gate")), "data": data}
            for fn, doc in files.items():
                write_json(run / fn, doc, indent=1)
            write_json(_out(run, pid), ph, indent=1)
            spent_total += spent
            clog.metric("phase_duration_s", round(phase_duration, 3), phase=pid, agent=p["agent"])
            clog.metric("phase_requests", spent, phase=pid, agent=p["agent"])
            clog.metric("phase_exec", ex["exec"], phase=pid, agent=p["agent"])
            if ex["exec"] == "cache_hit":
                clog.info(f"[{display_name}] cache_hit", requests=0, origem=ex["origin"] or "desconhecida",
                          custo_original_s=ex["wall_s_origin"])
            clog.info(f"[{display_name}] concluída", requests=spent, duration_s=round(phase_duration, 1),
                      exec=ex["exec"], cache_hits=ex["cache_hits"], models=ctx.models)
            if p.get("gate"):
                write_text(_gate_md(run, pid), mod.gate_md(ctx, data))
        if p.get("gate") and approval(run, pid) is None:
            if not _gate_md(run, pid).exists():
                ctx = Ctx(c, idx, ures.key, episode, client, catalog, routing, dict(params), inputs={k: v["data"] for k, v in ups.items()}, run_dir=run)
                write_text(_gate_md(run, pid), mod.gate_md(ctx, ph["data"]))
            stopped = stopped or f"portão {pid!r}"
            clog.warn(f"PORTÃO {display_name}", message=f"leia {_gate_md(run, pid)} e rode `clippia swarm-approve {pid}`", next_steps="swarm-run novamente para continuar")
            exit_code = EXIT_HUMAN_GATE
            if until == pid:
                break
            continue
        if until == pid:
            stopped = f"--until {pid}"
            break
    clog.step("grafo finalizado", run=run.name, total_requests=spent_total, stopped=stopped or "fim do grafo", exit_code=exit_code)
    return {"requests": spent_total, "stopped": stopped, "run": run.name, "exit_code": exit_code,
            "net_requests": spent_total, "cache_hits": hits_total, "skipped": skipped,
            "janelas_falhas": janelas_falhas_total, "falha_total": falha_total,
            "wall_s_real": round(wall_real_total, 1), "wall_s_origin": round(wall_origin_total, 1)}
