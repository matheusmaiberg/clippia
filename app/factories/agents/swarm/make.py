"""Orquestração de ponta a ponta do swarm por clipe: `swarm-visual-plan` (plano visual do nível avançado) e `swarm-make` (fit -> creator -> visual_planner -> pré-voo -> render -> score -> visão).
Reaproveita as fases e os agentes existentes (runner.run_graph, creator, visual_planner, visual_check) e os comandos do app (`render`, `clip-score`) por subprocesso;
nenhuma lógica nova de corte/edição. Falha de um passo ou de um clipe NUNCA derruba os outros. Retomável: o estado de cada clipe fica em runs/<run>/make/<C##>.json
(preso ao sha1 do clip.json + receita + flags); chamadas LLM repetidas saem do cache (0 requisição); MP4 já renderizado para a mesma entrada é reaproveitado.
Não há portão (swarm v4). `swarm make --ids m003,m007` (F7) monta por código o clip.json `podcasts/simple/plus` + o plano `_fontes/<v>/broll.md` (1 chamada de LLM por clipe), sem `creator`.
Resultado: runs/<run>/RESULTADO.md + resultado.json.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from core.atomicio import read_json, write_json, write_text
from core.hashing import sha1_json
from core.paths import PROJECT_ROOT, Campaign
from core.settings import load as settings
from core.cliplayout import clip_dir, parse_clip_ref, version_dir

ADV = "podcasts/split/papel"


# ---------------------------------------------------------------- utilitários
def fontes(c: Campaign, cid: str) -> Path:
    """Única pasta de metadados do clipe: <campanha>/cortes/<id>/<metadados> (settings/naming.yaml)."""
    try:
        cr = parse_clip_ref(c.root, cid)
    except SystemExit as e:
        raise SystemExit(f"{cid}: {e}")
    clip_folder = clip_dir(c, cr.folder.name)
    return version_dir(clip_folder, "")  # _fontes/ para legado, _fontes/<v>/ para novo


def find_draft(c: Campaign, cid: str) -> Path:
    for n in ("clip-ai-draft.json", "clip.json"):
        if (fontes(c, cid) / n).exists():
            return fontes(c, cid) / n
    raise SystemExit(f"{cid}: nem clip-ai-draft.json nem clip.json em {fontes(c, cid)}")


def resolve_path(c: Campaign, raw) -> Path:
    """Aceita caminho relativo à campanha (novo), absoluto atual ou absoluto de pasta movida."""
    return c.resolve_rel(raw)


def load_episode_map(c: Campaign, run: Path | None) -> dict | None:
    """Mapa do episódio (com fichas) do run pedido ou do mais recente que o tenha."""
    from . import runner
    runs = ([run] if run else []) + sorted(c.runs.glob("*_swarm"), reverse=True)
    for r in runs:
        ph = runner.read_phase(r, "episode_map") if r and r.exists() else None
        if ph:
            return ph["data"]
    return None


def make_ctx(c: Campaign, client, catalog, run: Path, episode: str = ""):
    from core.units_index import units_for
    from factories import stages  # noqa: F401
    from factories.agents.models import router
    from .agentes.common import Ctx
    episode = c.episode_id(episode)
    ures, idx = units_for(c, episode)
    return Ctx(c, idx, ures.key, episode, client, catalog, router.load_routing(), {}, run_dir=run)


def plan_report_md(cid: str, res: dict, spec_path: Path) -> str:
    ch, st = res["chosen"], res["stats"]
    L = [f"# Plano visual do swarm: {cid}", "",
         f"- gerado em {datetime.now().isoformat(timespec='seconds')} | escolhido: **{ch['model']}** (vaga {ch['slot']}) | requisições do plano: {res['requests']}",
         f"- itens {st['n_itens']} | cenas {st['n_cenas']} | elementos distintos {len(st['elementos'])} ({', '.join(st['elementos'])}) | maior buraco visual {st['max_gap_s']} s | duração {st.get('dur_s')} s",
         f"- spec pronto para render: `{spec_path}` (recipe {ADV}; **ninguém assistiu ao clipe**: rode /clip-preflight antes de entregar)", "", "## Candidatos (pontuação do código: erros, -elementos, buraco, -itens)"]
    for r in res["candidatos"]:
        L.append(f"- vaga {r['slot']} {r['model']} (tentou {', '.join(m.split('/')[-1] for m in r['modelos_tentados'])}): {r['erros']} erro(s), {r['avisos']} aviso(s), {r['voltas']} volta(s), "
                 f"{r['requests']} req, chave {r['key']}{' <- ESCOLHIDO' if r['model'] == ch['model'] and r['slot'] == ch['slot'] else ''}")
        for e in r["erros_restantes"][:5]:
            L.append(f"    - {e}")
    L += ["", "## Textos de tela do plano escolhido"]
    L += [f"- {i['id']} ({i['el']}): {i['text'].replace('|', ' / ')}" for i in res["plan"]["items"] if i.get("text")]
    av = [f for f in res["findings"] if f["nivel"] == "AVISO"]
    if av:
        L += ["", "## Avisos do código"] + [f"- [{f['codigo']}] {f['msg']}" for f in av[:12]]
    return "\n".join(L) + "\n"


def write_plan(c: Campaign, ctx, cid: str, n: int, draft_path: Path | None = None, run: Path | None = None, log=print) -> dict:
    """Nome do plano é derivado do spec de entrada; a CLI nunca escolhe nome nem diretório."""
    from .agentes import visual_planner as VP
    draft_path = draft_path or find_draft(c, cid)
    draft = read_json(draft_path)
    emap = load_episode_map(c, run)
    story = VP.story_text_for(ctx, draft, emap)
    res = VP.plan_clip(ctx, draft, cid, n, story, log)
    spec = VP.build_spec(draft, res["plan"])
    plan_name = f"{draft_path.stem.split('-')[0]}-adv-swarm"
    out = fontes(c, cid) / f"{plan_name}.json"
    md = out.with_suffix(".md")
    write_json(out, spec, indent=1)
    write_text(md, plan_report_md(cid, res, out))
    return {"spec": str(out), "md": str(md), **{k: res[k] for k in ("chosen", "candidatos", "stats", "requests", "findings")}, "erros": sum(1 for f in res["findings"] if f["nivel"] == "ERRO")}


# ---------------------------------------------------------------- subprocessos do app
def app_cmd(*args: str, timeout: int = 3600) -> subprocess.CompletedProcess:
    """Chama o mesmo CLI público (`clippia`), nunca `app/run.py`; `app/run.py` é wrapper interno."""
    cmd = ["clippia", *args]
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, cwd=str(PROJECT_ROOT))


def preflight(c: Campaign, spec: Path, recipe: str) -> dict:
    """O render grava o pré-voo ao lado do spec, em cortes/<id>/<metadados>/; nenhuma flag de saída."""
    p = app_cmd("render", "--campaign", c.name, "--spec", str(spec), "--recipe", recipe, "--preflight-only", timeout=900)
    lines = [x.strip() for x in (p.stdout or "").splitlines() if "pré-voo" in x]
    errs = [x for x in lines if "pré-voo ERRO" in x]
    pasta = spec.parent.parent if spec.parent.parent.name == settings().naming.clipes["metadados"] else spec.parent        # `_fontes/<v>/clip.json` -> o pré-voo grava em `_fontes/`
    return {"rc": p.returncode, "erros": errs, "avisos": [x for x in lines if "pré-voo AVISO" in x], "md": str(pasta / "preflight.md"),
            "falha": (p.stderr or p.stdout or "")[-500:] if p.returncode not in (0,) else ""}


def render(c: Campaign, spec: Path, recipe: str, version: str, cid: str) -> dict:
    t0 = time.perf_counter()
    p = app_cmd("render", "--campaign", c.name, "--spec", str(spec), "--recipe", recipe, "--version", version, timeout=5400)
    from core.naming import output_stem
    from core.cliplayout import clip_dir, artifact
    try:
        cr = parse_clip_ref(c.root, cid)
    except SystemExit as e:
        return {"ok": False, "falha": str(e)}
    clip_folder = clip_dir(c, cr.folder.name)
    rn = output_stem(recipe, version)
    mp4 = artifact(clip_folder, cid, version, f"{rn}.mp4")
    ok = p.returncode == 0 and mp4.exists()
    return {"ok": ok, "rn": rn, "mp4": str(mp4) if ok else None, "md": str(artifact(clip_folder, cid, version, f"{rn}.md")) if ok and artifact(clip_folder, cid, version, f"{rn}.md").exists() else None,
            "wall_s": round(time.perf_counter() - t0, 1), "falha": "" if ok else ((p.stderr or "") + (p.stdout or ""))[-600:]}


def score(c: Campaign, cid: str, rn: str) -> dict:
    p = app_cmd("clip-score", "--campaign", c.name, "--clip", cid, "--recipe", rn, timeout=900)
    from core.cliplayout import parse_clip_ref, artifact
    try:
        cr = parse_clip_ref(c.root, cid)
    except SystemExit as e:
        return {"ok": False, "falha": str(e)}
    clip_folder = clip_dir(c, cr.folder.name)
    f = artifact(clip_folder, cid, "", f"{rn}.score.json")
    if p.returncode != 0 or not f.exists():
        return {"ok": False, "falha": ((p.stderr or "") + (p.stdout or ""))[-400:]}
    d = read_json(f)
    bad = [f"{x['status']} {x['metrica']}={x['valor']} (meta {x['meta']})" for x in d["resultado"] if x["status"] != "ok"]
    return {"ok": True, "arquivo": str(f), "dur_s": d["dur_s"], "wpm": d["wpm"], "lufs": d["lufs_i"], "gap_visual_max_s": d["visual_gap_max_s"], "fora_da_meta": bad}


# ---------------------------------------------------------------- um clipe
def make_one(c: Campaign, ctx, client, item: dict, a, run: Path, log=print) -> dict:
    cid, draft = item["cid"], resolve_path(c, item["draft"])
    recipe = a.recipe or (ADV if item.get("advanced") else item.get("recipe") or read_json(draft).get("recipe"))
    adv = recipe == ADV
    mdir = run / "make"
    mdir.mkdir(exist_ok=True)
    stf = mdir / f"{cid}.json"
    version = a.version or ("s" if not adv else "s")
    key = sha1_json({"draft": read_json(draft), "recipe": recipe, "render": bool(a.render), "version": version, "visual": bool(a.visual), "candidates": a.candidates})
    old = read_json(stf) if stf.exists() else {}
    st = old if old.get("key") == key else {"key": key, "steps": {}}
    r0 = client.budget.session
    res = {"clip": cid, "label": item["label"], "recipe": recipe, "draft": str(draft), "passos": {}, "status": "?", "motivos": []}
    spec = draft

    def step(name, fn):
        if name in st["steps"] and st["steps"][name].get("ok", True):
            res["passos"][name] = {**st["steps"][name], "cache": True}
            return st["steps"][name]
        try:
            r = fn()
        except SystemExit as e:
            r = {"ok": False, "falha": f"SystemExit: {e}"}
        except Exception as e:
            r = {"ok": False, "falha": f"{type(e).__name__}: {str(e)[:300]}"}
        st["steps"][name] = r
        res["passos"][name] = r
        write_json(stf, st, indent=1)
        return r
    if adv:
        pl = step("visual_plan", lambda: {"ok": True, **write_plan(c, ctx, cid, a.candidates, draft, run, log)})
        if not pl.get("ok") or not pl.get("spec"):
            res["status"], res["motivos"] = "falhou", [f"visual_planner: {pl.get('falha', 'sem plano')}"]
            return _finish(res, st, stf, client, r0)
        spec = Path(pl["spec"])
        if pl.get("erros"):
            res["motivos"].append(f"plano visual com {pl['erros']} erro(s) restante(s) após reparo e troca de modelo: {[e for r in pl['candidatos'] for e in r['erros_restantes']][:3]}")
    pf = step("preflight", lambda: {"ok": True, **preflight(c, spec, recipe)})
    if not pf.get("ok") or pf.get("rc") not in (0, None):
        res["status"], res["motivos"] = "falhou", res["motivos"] + [f"pré-voo não rodou: {pf.get('falha', '')[:300]}"]
        return _finish(res, st, stf, client, r0)
    if pf["erros"]:
        res["status"], res["motivos"] = "reprovado_no_preflight", res["motivos"] + pf["erros"][:6]
        return _finish(res, st, stf, client, r0)
    res["status"] = "aprovado_no_preflight"
    if not a.render:
        return _finish(res, st, stf, client, r0)
    from core.naming import output_stem
    from core.cliplayout import clip_dir, artifact, parse_clip_ref
    rn_ = output_stem(recipe, version)
    try:
        cr = parse_clip_ref(c.root, cid)
    except SystemExit as e:
        return _finish({"...": res, "falha": str(e)}, st, stf, client, r0)
    clip_folder = clip_dir(c, cr.folder.name)
    mp4 = artifact(clip_folder, cid, version, f"{rn_}.mp4")
    if "render" in st["steps"] and st["steps"]["render"].get("ok") and mp4.exists():
        rd = {**st["steps"]["render"], "cache": True}
    else:
        busy = _render_busy()
        if busy:
            log(f"  [{cid}] aguardando outro render terminar ({busy}) ...")
            for _ in range(90):                                   # espera até 30 min; depois segue (não trava para sempre)
                time.sleep(20)
                if not _render_busy():
                    break
        rd = step("render", lambda: render(c, spec, recipe, version, cid))
        st["steps"].pop("render", None) if not rd.get("ok") else None
    res["passos"]["render"] = rd
    if not rd.get("ok"):
        res["status"], res["motivos"] = "falhou_no_render", res["motivos"] + [rd.get("falha", "")[-300:]]
        return _finish(res, st, stf, client, r0)
    res["status"], res["mp4"], res["md"] = "renderizado", rd["mp4"], rd.get("md")
    sc = step("score", lambda: score(c, cid, rd["rn"]))
    if sc.get("ok") and sc.get("fora_da_meta"):
        res["motivos"] += [f"score: {x}" for x in sc["fora_da_meta"]]
    if a.visual:
        def vis():
            from .agentes import visual_check
            d = visual_check.check_video(ctx, Path(rd["mp4"]), 10)
            write_json(run / f"visual_check_{cid}_{rd['rn']}.json", d, indent=1)
            return {"ok": True, "modelo": d["model"], "veredito": d["overall"]["verdict"], "achados": [f"{x['code']}: {x['detail']}" for x in d["achados"]], "resumo": d["overall"].get("summary", "")}
        v = step("visual_check", vis)
        if v.get("ok") and v.get("achados"):
            res["motivos"] += [f"visão: {x}" for x in v["achados"]]
    return _finish(res, st, stf, client, r0)


def _render_busy() -> str:
    """Outro render do app/HyperFrames em andamento (não disputar CPU)? -> descrição ou ''."""
    ps = (r"Get-CimInstance Win32_Process | Where-Object { $_.Name -in 'python.exe','node.exe' -and $_.CommandLine -match 'hyperframes.*render|run\.py\s+(render|clip)\s' } "
          r"| Select-Object -First 1 -ExpandProperty ProcessId")
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=60)
        return (p.stdout or "").strip()
    except Exception:
        return ""


def _finish(res: dict, st: dict, stf: Path, client, r0: int) -> dict:
    res["requisicoes"] = client.budget.session - r0 + st.get("requisicoes_anteriores", 0)
    st["requisicoes_anteriores"] = res["requisicoes"]
    write_json(stf, st, indent=1)
    return res


# ---------------------------------------------------------------- resultado
def write_result(run: Path, new: list[dict]) -> Path:
    f = run / "resultado.json"
    doc = read_json(f) if f.exists() else {"schema": "swarm_make/1", "clips": {}}
    for r in new:
        doc["clips"][r["clip"]] = {**r, "atualizado": datetime.now().isoformat(timespec="seconds")}
    write_json(f, doc, indent=1)
    L = [f"# RESULTADO do swarm-make ({run.name})", "", f"atualizado em {datetime.now().isoformat(timespec='seconds')}. Nada aqui foi assistido por humano: leia o roteiro/pré-voo e assista antes de postar.", "",
         "| clipe | status | receita | requisições | arquivo |", "|---|---|---|---|---|"]
    for cid, r in sorted(doc["clips"].items()):
        L.append(f"| {cid} ({r['label']}) | {r['status']} | {r['recipe'].split('/')[-1]} | {r.get('requisicoes', '-')} | {r.get('mp4') or '-'} |")
    for cid, r in sorted(doc["clips"].items()):
        L += ["", f"## {cid} ({r['label']}): {r['status']}"]
        if r.get("motivos"):
            L += [f"- {m}" for m in r["motivos"]]
        ps = r.get("passos", {})
        if ps.get("visual_plan"):
            vp = ps["visual_plan"]
            if vp.get("stats"):
                L.append(f"- plano visual: {vp['chosen']['model']} | {vp['stats']['n_itens']} itens, {len(vp['stats']['elementos'])} elementos, buraco máx. {vp['stats']['max_gap_s']} s, {vp.get('erros', '?')} erro(s) | spec `{vp['spec']}` | relatório `{vp['md']}`")
        if ps.get("broll_plan"):
            bp = ps["broll_plan"]
            L.append(f"- plano de B-roll: {bp.get('pontos', '?')} pontos ({bp.get('ok', 0)} ok, {bp.get('pendentes', 0)} pendentes, {bp.get('sem_material', 0)} sem material; {bp.get('reuso', 0)} reaproveitados da biblioteca)"
                     f"{' | sem_ia' if bp.get('sem_ia') else ''} | `{bp.get('arquivo')}`")
        if ps.get("preflight"):
            pf = ps["preflight"]
            L.append(f"- pré-voo: {len(pf.get('erros', []))} ERRO, {len(pf.get('avisos', []))} AVISO | roteiro: `{pf.get('md')}`")
            L += [f"    - {x}" for x in pf.get("avisos", [])[:6]]
        if ps.get("render"):
            L.append(f"- render: {'ok' if ps['render'].get('ok') else 'FALHOU'} em {ps['render'].get('wall_s')} s | mp4 `{r.get('mp4')}` | post `{r.get('md')}`")
        if ps.get("score", {}).get("ok"):
            s = ps["score"]
            L.append(f"- clip-score: {s['dur_s']} s, {s['wpm']} wpm, {s['lufs']} LUFS, buraco visual máx. {s['gap_visual_max_s']} s | fora da meta: {s['fora_da_meta'] or 'nada'}")
        if ps.get("visual_check", {}).get("ok"):
            v = ps["visual_check"]
            L.append(f"- visão ({v['modelo']}): {v['veredito']} | {v['achados'] or 'sem achados'}")
    p = run / "RESULTADO.md"
    write_text(p, "\n".join(L) + "\n")
    return p


# ---------------------------------------------------------------- lista de trabalho (--clips)
def work_items(c: Campaign, a, run: Path, client, catalog, log=print) -> tuple[list[dict], list[dict]]:
    """-> (itens, pulados). `--clips`: clipes que já existem em cortes/ (rascunho `clip-ai-draft.json` ou `clip.json`). `--ids` NÃO passa por aqui: vai para `make_ids` (simple-plus)."""
    items, skipped = [], []
    for cid in [x.strip() for x in (a.clips or "").split(",") if x.strip()]:
        try:
            items.append({"cid": cid, "label": cid, "draft": str(find_draft(c, cid))})
        except SystemExit as e:
            skipped.append({"clip": cid, "label": cid, "status": "falhou", "recipe": a.recipe or "-", "motivos": [str(e)], "passos": {}})
    if not items and not skipped:
        raise SystemExit("informe --ids m003,m007 (momentos de documentos/moments.md, receita simple-plus) ou --clips C24,C25 (clipes que já existem)")
    return items, skipped


# ---------------------------------------------------------------- swarm make --ids: simple-plus + broll.md (F7)
SIMPLE_PLUS = "podcasts/simple/plus"
VERSAO_IDS = "a"


def exigir_simple_plus(recipe: str | None) -> str:
    """`--ids` só renderiza em simple-plus (O7). Aceita o apelido (`simple-plus`) e o nome atual; outra receita = erro."""
    from core.naming import canonical
    r = canonical(recipe) if recipe else SIMPLE_PLUS
    r = r if r.startswith("podcasts/") else "podcasts/" + r
    if r != SIMPLE_PLUS:
        raise SystemExit(f"swarm make --ids só aceita a receita {SIMPLE_PLUS} (simple-plus); recebi {recipe!r}")
    return r


def localizar_momentos(c: Campaign, ids: list[str], episode: str = "", run: str = "") -> list[dict]:
    """Resolve cada id de `documentos/moments.md` no `moments.json` do ÚLTIMO run do episódio. -> [{ep, run, moment}].
    `--episode X` restringe a X (resolve ids repetidos entre episódios); `--episode all` olha todos e exige `ep:m003` se o id repetir;
    `ep:m003` fixa o episódio no próprio id. Id ausente ou ambíguo = erro (nada é escolhido em silêncio)."""
    from core.cliargs import DEFAULT_EPISODE
    from . import runner
    if run:
        runner.validate_run(run)
        d = c.runs / run
        if not (d / "moments.json").is_file():
            raise SystemExit(f"run {run!r} sem moments.json: rode `clippia swarm run` antes")
        runs = {str(read_json(d / "run.json").get("episode") or "") if (d / "run.json").is_file() else "": d}
    else:
        runs = runner.latest_run_por_episodio(c)
    ep_arg = (episode or "").strip()
    if ep_arg and ep_arg != "all":
        ep_ok = c.episode_id(ep_arg)
        runs = {k: v for k, v in runs.items() if k == ep_ok or not k}
        if not runs:
            raise SystemExit(f"episódio {ep_ok!r} sem run com moments.json: rode `clippia swarm run --campaign {c.name} --episode {ep_ok}` antes")
    elif not ep_arg or ep_arg == DEFAULT_EPISODE:
        ep_ok = c.episode_id(DEFAULT_EPISODE)                        # 2+ lives sem --episode: erro da regra dura
        runs = {k: v for k, v in runs.items() if k == ep_ok or not k}
    if not runs:
        raise SystemExit(f"nenhum run com moments.json em {c.runs}: rode `clippia swarm run --campaign {c.name}` antes")
    docs = {ep: read_json(d / "moments.json").get("moments", []) for ep, d in runs.items()}
    out, vistos = [], set()
    for tok in ids:
        ep_t, _, mid = tok.rpartition(":")
        alvo = [(ep, m) for ep, ms in docs.items() for m in ms if m.get("id") == mid and (not ep_t or ep.lower() == ep_t.lower())]
        if not alvo:
            raise SystemExit(f"momento {tok!r} não existe em {', '.join(sorted(docs)) or 'nenhum run'} (ids em documentos/moments.md)")
        if len(alvo) > 1:
            raise SystemExit(f"id {mid} repete nos episódios {', '.join(sorted(e for e, _ in alvo))}: use --episode <id> ou {alvo[0][0]}:{mid}")
        ep, m = alvo[0]
        if (ep, mid) in vistos:
            continue
        vistos.add((ep, mid))
        out.append({"ep": ep, "run": runs[ep], "moment": m})
    return out


def _estado_ids(run: Path, ep: str, mid: str) -> Path:
    d = run / "make_ids"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{ep}__{mid}.json"


def cabecalho_broll(*, titulo: str, cid: str, mid: str, versao: str, dur: float, gancho: float, cada: float, max_s: float, modelo: str, sha_tl: str,
                    avisos: list[str], sem_ia: bool, pontos: int, camp: str, numero: int) -> str:
    L = [f"# Plano de B-roll — {titulo} (versão {versao})",
         f"Clipe: {mid} ({cid}) · receita {SIMPLE_PLUS} · duração final {dur:.1f} s · gancho até {gancho:.1f} s · cadência: até {cada:g} s de fala entre B-rolls (máx. {max_s:g} s cada) · {pontos} pontos",
         f"Gerado: {datetime.now():%Y-%m-%d %H:%M} por swarm make ({modelo or 'sem IA'}) · linha do tempo: {sha_tl} · não editar `início`/`fim` sem rodar o pré-voo de novo"]
    if sem_ia:
        L.append("AVISO sem_ia: a chamada do plano falhou; `o que mostrar` vem das palavras-âncora e `busca` do código. Edite à vontade.")
    L += [f"AVISO plano: {x}" for x in avisos]
    L += [f"Preencher: `clippia download-asset --campaign {camp} --clip {numero:03d} --url <link> --start <s> --dur <s> --note \"<o que aparece>\"`, "
          "depois escrever `asset:<sha12>` (ou o nome do arquivo em assets/) em `arquivo`, o `src_start` e mudar `status` para `ok`. Sem material: `sem_material`."]
    return "\n".join(L)


def _check_plano(pontos_n: int):
    def check(d) -> str | None:
        if not isinstance(d, dict) or not isinstance(d.get("pontos"), list):
            return "campo 'pontos' (lista) ausente"
        ids = [str(x.get("id")) for x in d["pontos"] if isinstance(x, dict)]
        falta = [f"p{k + 1}" for k in range(pontos_n) if f"p{k + 1}" not in ids]
        if falta:
            return f"ids sem resposta: {', '.join(falta[:5])}"
        for x in d["pontos"]:
            if not isinstance(x, dict) or not str(x.get("mostrar", "")).strip() or not str(x.get("busca", "")).strip():
                return f"ponto {x.get('id') if isinstance(x, dict) else x!r}: `mostrar` e `busca` são obrigatórios"
        return None
    return check


def textos_do_plano(ctx, pts: list[dict]) -> tuple[dict[int, dict], str, str | None]:
    """1 chamada `broll_plan` por clipe: o que mostrar + busca de cada ponto (a IA nunca vê nem escreve segundos). -> (textos por índice, modelo, erro)."""
    from core.llm_budget import BudgetExceeded
    linhas = [f"- p{k + 1}: palavra «{p['palavra']}» · em volta: {p['contexto']}" + (f" · busca_do_codigo: {p['busca_codigo']}" if p.get("busca_codigo") else "")
              for k, p in enumerate(pts)]
    user = "# Pontos de B-roll do clipe\n" + "\n".join(linhas) + "\n"
    try:
        res = ctx.ask("broll_plan", "broll_plan", user, _check_plano(len(pts)), task="broll_plan")
    except BudgetExceeded:
        raise
    except Exception as e:
        return {}, "", f"{type(e).__name__}: {str(e)[:200]}"
    out: dict[int, dict] = {}
    for x in res.data.get("pontos", []):
        m = re.fullmatch(r"p(\d+)", str(x.get("id", "")))
        if m and 1 <= int(m.group(1)) <= len(pts):
            out[int(m.group(1)) - 1] = {"mostrar": " ".join(str(x["mostrar"]).split())[:110], "busca": " ".join(str(x["busca"]).split())[:80]}
    return out, res.model, None


def montar_plano_broll(c: Campaign, ctx, spec: dict, recipe: dict, words: list[dict], md: Path, *, cid: str, mid: str, titulo: str, versao: str, numero: int,
                       indice: list[dict] | None = None) -> dict:
    """Gera/atualiza `_fontes/<v>/broll.md`. Pontos e tempos pelo código (`broll_plan.pontos`); 1 chamada de LLM (`ctx.ask`) só para `mostrar`/`busca`;
    biblioteca reaproveitada por palavra-chave (`broll_reuse`, só leitura). Re-execução: linha `ok`/`sem_material` fica; a linha do tempo igual não chama a IA de novo."""
    from factories.edit import broll_plan as BP, broll_reuse as RU, broll_slots as BS, people
    from factories.edit.timeline import Timeline
    from factories.effects.core.triggers import carregar_gatilhos
    tl = Timeline([tuple(s) for s in spec["segments"]], recipe["speed"])
    sha_tl = BP.sha_linha_do_tempo(spec, recipe["speed"])
    antigo_header, antigas = "", []
    if md.is_file():
        try:
            antigo_header, antigas = BP.parse_doc(md.read_text(encoding="utf-8"))
        except BP.PlanoInvalido as e:
            raise SystemExit(f"{e}; corrija ou apague {md} (o swarm make não sobrescreve plano que não consegue ler)")
    igual = bool(antigas) and f"linha do tempo: {sha_tl}" in antigo_header
    gatilhos = carregar_gatilhos(c.documento("gatilhos.yaml"))
    reg, _ = people.registro_efetivo(c)
    sufixo = gatilhos.busca_sufixo if gatilhos else ""
    convidado = gatilhos.pessoas[0]["nome"] if (gatilhos and gatilhos.pessoas) else ""
    pl = BP.pontos(words, tl, recipe, spec, reg, gatilhos=gatilhos, sufixo=sufixo, convidado=convidado)
    res = {"requisicoes_llm": 0, "modelo": "", "sem_ia": False, "avisos": pl["avisos"], "regerado": not igual}
    if igual:                                                       # mesma linha do tempo: o plano do usuário manda; só completa o que a biblioteca já tem
        rows = antigas
        res["sem_ia"] = "sem_ia" in antigo_header
    else:
        textos, modelo, erro = textos_do_plano(ctx() if callable(ctx) else ctx, pl["pontos"]) if pl["pontos"] else ({}, "", None)
        res["requisicoes_llm"] = 1 if pl["pontos"] else 0
        res["sem_ia"] = erro is not None or len(textos) < len(pl["pontos"])
        res["modelo"], res["erro_llm"] = modelo, erro
        rows = BP.mesclar(BP.linhas(pl["pontos"], textos, sem_ia=res["sem_ia"], sufixo=sufixo), antigas)
    antes = sum(1 for r in rows if r["status"] == "ok")
    indice = RU.build_index(c.root) if indice is None else indice
    RU.preencher(rows, indice)
    res["reuso"] = sum(1 for r in rows if r["status"] == "ok") - antes
    header = antigo_header if igual else cabecalho_broll(titulo=titulo, cid=cid, mid=mid, versao=versao, dur=tl.final_dur, gancho=pl["gancho_s"], cada=BS.params(recipe)["gap_max_s"],
                                                          max_s=BS.params(recipe)["max_s"], modelo=res["modelo"], sha_tl=sha_tl, avisos=pl["avisos"], sem_ia=res["sem_ia"],
                                                          pontos=len(rows), camp=c.name, numero=numero)
    write_text(md, BP.render(rows, header))
    res.update(arquivo=str(md), pontos=len(rows), ok=sum(1 for r in rows if r["status"] == "ok"), pendentes=sum(1 for r in rows if r["status"] == "pendente"),
               sem_material=sum(1 for r in rows if r["status"] == "sem_material"))
    return res


def make_ids(c: Campaign, a, resolvidos: list[dict], client, ctx_for, *, preflight_fn=None, render_fn=None, score_fn=None, spec_fn=None, indice=None, log=print) -> list[dict]:
    """`swarm make --ids`: por momento, clip.json `simple-plus` por código + `broll.md` + pré-voo (+ render e clip-score só sem ERRO). Um clipe nunca derruba os outros.
    `ctx_for(ep, run)` devolve o Ctx do episódio (só é chamado quando o plano precisa da IA). Injetáveis (testes sem subprocesso/rede): `preflight_fn(c, spec, recipe)`, `render_fn(c, spec, recipe, versao, cid)`, `score_fn(c, cid, rn)`, `spec_fn(c, ns, momento)`, `indice` (biblioteca)."""
    from argparse import Namespace
    from core.cliplayout import artifact, clip_dir, parse_clip_ref, safe_title
    from factories.edit import montar as ecli, recipe as R, render as RD
    recipe_nome = exigir_simple_plus(getattr(a, "recipe", ""))
    preflight_fn, render_fn, score_fn = preflight_fn or preflight, render_fn or render, score_fn or score
    spec_fn = spec_fn or ecli.montar_spec
    versao = getattr(a, "version", "") or VERSAO_IDS
    out: list[dict] = []
    for it in resolvidos:
        ep, run, m = it["ep"], it["run"], it["moment"]
        mid = m["id"]
        res = {"clip": f"{ep}:{mid}", "label": mid, "recipe": recipe_nome, "passos": {}, "status": "?", "motivos": [], "run": str(run)}
        r0 = client.budget.session if getattr(client, "budget", None) is not None else 0
        try:
            stf = _estado_ids(run, ep, mid)
            st = read_json(stf) if stf.is_file() else {}
            titulo = safe_title(m.get("title") or " ".join(m.get("overlay") or []) or mid) or mid
            ns = Namespace(campaign=c.name, episode=ep, id=st.get("cid", ""), name=titulo, recipe=recipe_nome, segs=None, units=None, moment=mid, run=None, hook="", title="",
                           say=[], cards="", cta="", no_camera=False, no_snap=False, version=versao)
            folder = Path(st["folder"]) if st.get("folder") and Path(st["folder"]).is_dir() else None
            if folder is None:
                ns.id = RD.next_clip_id(c)
                num = int(ns.id[1:])
                folder = clip_dir(c, f"{num:03d} {titulo}")          # layout novo: cortes/<NNN Título>/ (cria a pasta)
            else:
                num = int(st["cid"][1:])
            cid = ns.id
            spec_p = artifact(folder, cid, versao, "clip.json")
            if spec_p.is_file():
                spec = read_json(spec_p)                              # re-execução: o clip.json da versão fica como está (pode ter edição do usuário)
                recipe = R.load(spec.get("recipe") or recipe_nome, spec.get("overrides"))
                from factories.edit import resolve as RS
                words = RS.load_words(c, spec.get("episode", ep))
            else:
                spec, recipe, words, warns = spec_fn(c, ns, momento=m)
                spec_p.parent.mkdir(parents=True, exist_ok=True)
                write_json(spec_p, spec, indent=1)
                res["motivos"] += [f"aviso: {w}" for w in warns[:4]]
            write_json(stf, {"cid": cid, "folder": str(folder), "version": versao, "episode": ep}, indent=1)
            md = artifact(folder, cid, versao, "broll.md")
            pb = montar_plano_broll(c, lambda: ctx_for(ep, run), spec, recipe, words, md, cid=cid, mid=mid, titulo=titulo, versao=versao, numero=num, indice=indice)
            res["passos"]["broll_plan"] = {"ok": True, **pb}
            res["clip_dir"], res["spec"], res["broll_md"] = str(folder), str(spec_p), str(md)
            res["label"] = f"{mid} {titulo}"
            pf = preflight_fn(c, spec_p, recipe_nome)
            res["passos"]["preflight"] = {"ok": True, **pf}
            if pf.get("rc") not in (0, None):
                res["status"], res["motivos"] = "falhou", res["motivos"] + [f"pré-voo não rodou: {pf.get('falha', '')[:300]}"]
            elif pf.get("erros"):
                res["status"], res["motivos"] = "reprovado_no_preflight", res["motivos"] + pf["erros"][:6]
            else:
                res["status"] = "aprovado_no_preflight"
                if getattr(a, "render", False):
                    rd = render_fn(c, spec_p, recipe_nome, versao, cid)
                    res["passos"]["render"] = rd
                    if not rd.get("ok"):
                        res["status"], res["motivos"] = "falhou_no_render", res["motivos"] + [rd.get("falha", "")[-300:]]
                    else:
                        res["status"], res["mp4"], res["md"] = "renderizado", rd["mp4"], rd.get("md")
                        sc = score_fn(c, cid, rd["rn"])
                        res["passos"]["score"] = sc
                        if sc.get("ok") and sc.get("fora_da_meta"):
                            res["motivos"] += [f"score: {x}" for x in sc["fora_da_meta"]]
        except SystemExit as e:
            res["status"], res["motivos"] = "falhou", res["motivos"] + [f"SystemExit: {str(e)[:300]}"]
        except Exception as e:
            res["status"], res["motivos"] = "falhou", res["motivos"] + [f"{type(e).__name__}: {str(e)[:300]}"]
        res["requisicoes"] = (client.budget.session - r0) if getattr(client, "budget", None) is not None else res["passos"].get("broll_plan", {}).get("requisicoes_llm", 0)
        log(f"   -> {res['status']}{(' | ' + '; '.join(res['motivos'][:2])) if res['motivos'] else ''}")
        out.append(res)
    return out


# ---------------------------------------------------------------- rodada em massa: standard + standard-interludes + post por clipe
MASS_RECIPES = {"standard": "podcasts/interlude/plain", "standard-interludes": "podcasts/interlude"}
MASS_INTERLUDES = (3, 4)                      # interlúdios por clipe exigidos pelo código (lower_cards à parte)
MASS_PEDIDO = ("Total: EXATAMENTE 3 a 4 INTERLÚDIOS (obrigatório; lower_cards são à parte). NÃO peça tipos novos (`novos_tipos`: []): use SÓ o catálogo acima, incluindo "
               "stat-counter (idade/valor), quote-torn (citação literal), photo-collage (foto em meio-tom), headline-stack (lista de frases) e timeline-ruler (régua de tempo) onde fizerem sentido. "
               "Texto de tela em inglês, só fala literal/fatos do roteiro.")


def pick_spec(c: Campaign, cid: str) -> Path:
    """Spec mais recente do clipe (clip.json / clip-<v>.json); C24-C27: clip-ai-draft.json. Ignora planos de interlúdio, advanced e post."""
    fd = fontes(c, cid)
    if cid in ("C24", "C25", "C26", "C27"):
        return fd / "clip-ai-draft.json"
    cand = [p for p in fd.glob("clip*.json") if not re.match(r"clip-(i|adv)", p.name) and ".post" not in p.name]
    if not cand:
        raise SystemExit(f"{cid}: sem clip*.json em {fd}")
    return max(cand, key=lambda p: p.stat().st_mtime)


def next_letter(c: Campaign, cid: str, rn: str) -> str:
    """Próxima versão livre no stem real de output (`output_stem`), não no nome cravado da receita."""
    from core.naming import output_stem
    from core.cliplayout import clip_dir, parse_clip_ref, next_version
    try:
        cr = parse_clip_ref(c.root, cid)
    except SystemExit as e:
        raise SystemExit(f"{cid}: {e}")
    clip_folder = clip_dir(c, cr.folder.name)
    return next_version(clip_folder, rn)


def contact_sheet(mp4: Path, out: Path) -> bool:
    pr = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(mp4)], capture_output=True, text=True)
    dur = float(json.loads(pr.stdout)["format"]["duration"])
    out.parent.mkdir(parents=True, exist_ok=True)
    p = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(mp4), "-vf", f"fps=10/{dur:.3f},scale=270:-2,tile=5x2", "-frames:v", "1", "-q:v", "3", str(out)], capture_output=True, text=True)
    return p.returncode == 0 and out.exists()


def _wait_render(cid: str, log) -> None:
    if _render_busy():
        log(f"  [{cid}] aguardando outro render terminar ...")
        for _ in range(90):
            time.sleep(20)
            if not _render_busy():
                break


def mass_one(c: Campaign, ctx, client, catalog, cid: str, a, run: Path, log=print) -> dict:
    """standard (nova versão) -> interlúdios (plano swarm só com catálogo) -> standard-interludes (nova versão) -> post.md (uma vez) -> clip-score + sheet. Retomável: estado em run/mass/<cid>.json."""
    import shutil
    from .agentes import interlude_designer as ID
    from . import postpack
    mdir = run / "mass"
    mdir.mkdir(exist_ok=True)
    stf = mdir / f"{cid}.json"
    st = read_json(stf) if stf.exists() else {}
    r0, prev = client.budget.session, st.get("requisicoes", 0)
    spec = pick_spec(c, cid)
    res = {"clip": cid, "label": cid, "spec": spec.name, "recipe": a.recipes, "status": "?", "motivos": [], "saidas": {k: st.get("saidas", {}).get(k, {}) for k in ("standard", "standard-interludes")}}
    sd = res["saidas"]

    def save():
        res["requisicoes"] = prev + client.budget.session - r0
        write_json(stf, {k: res[k] for k in ("spec", "saidas", "motivos", "status", "requisicoes")}, indent=1)
    want = [x.strip() for x in a.recipes.split(",") if x.strip()]
    # ---- 1) standard
    if "standard" in want:
        o = sd["standard"]
        if o.get("mp4") and Path(o["mp4"]).exists():
            log(f"  [{cid}] standard já feito: {Path(o['mp4']).name}")
        else:
            v = o.get("versao") or next_letter(c, cid, "standard")
            o["versao"] = v
            pf = preflight(c, spec, MASS_RECIPES["standard"])
            o.update(erros=pf["erros"], avisos=pf["avisos"], preflight_md=pf["md"])
            if pf["rc"] != 0:
                o["status"] = "preflight_nao_rodou"
                res["motivos"].append(f"standard: pré-voo não rodou: {pf['falha'][:200]}")
            elif pf["erros"]:
                o["status"] = "reprovado_no_preflight"
                res["motivos"] += [f"standard: {e}" for e in pf["erros"][:4]]
            else:
                _wait_render(cid, log)
                rd = render(c, spec, MASS_RECIPES["standard"], v, cid)
                o["status"] = "renderizado" if rd["ok"] else "falhou_no_render"
                if rd["ok"]:
                    o["mp4"], o["wall_s"] = rd["mp4"], rd["wall_s"]
                    o["score"] = score(c, cid, rd["rn"])
                else:
                    res["motivos"].append(f"standard: render falhou: {rd['falha'][-250:]}")
            save()
    # ---- 2) interlúdios
    if "standard-interludes" in want:
        o = sd["standard-interludes"]
        if o.get("mp4") and Path(o["mp4"]).exists():
            log(f"  [{cid}] standard-interludes já feito: {Path(o['mp4']).name}")
        else:
            v = o.get("versao") or next_letter(c, cid, "standard-interludes")
            o["versao"] = v
            name = f"clip-i-{v}"
            try:
                if sd["standard"].get("erros"):               # mesmo roteiro/vídeo-base: os ERROS do pré-voo valem para os interlúdios (poupa requisições)
                    o["status"] = "reprovado_no_preflight"
                    o["erros"] = sd["standard"]["erros"]
                    res["motivos"].append("interlúdios: não planejados (mesmo roteiro reprovado no pré-voo do standard)")
                elif not o.get("plano_ok"):
                    ID.PEDIDO_EXTRA, ID.MAX_INTERLUDES = MASS_PEDIDO, MASS_INTERLUDES
                    doc = ID.run_clip(ctx, cid, candidates=a.candidates, new_types=0, run_dir=run, log=log, draft_path=spec, out_name=name)
                    shutil.copyfile(run / "interludes_swarm.json", mdir / f"{cid}_interludes.json")
                    m = doc["montagem"]
                    itens = m["itens"]
                    o.update(spec=m["spec"], plano_ok=bool(m["ok"]), tipos=[i["tipo"].split("@")[0] for i in itens], n_interludios=len(itens), cards=len(m.get("cards") or []),
                             erros=(m["preflight"] or {}).get("erros", []), avisos=(m["preflight"] or {}).get("avisos", []), removidos=m.get("removidos", []), requisicoes_plano=doc["requisicoes_total"])
                if o.get("status") == "reprovado_no_preflight" and not o.get("plano_ok") and sd["standard"].get("erros"):
                    pass
                elif not o.get("plano_ok"):
                    o["status"] = "reprovado_no_preflight"
                    res["motivos"] += [f"interlúdios: {e}" for e in (o.get("erros") or ["plano não passou na validação"])[:4]]
                elif not MASS_INTERLUDES[0] <= o["n_interludios"] <= MASS_INTERLUDES[1]:
                    o["status"] = "fora_da_faixa"
                    res["motivos"].append(f"interlúdios: {o['n_interludios']} interlúdio(s) (exijo {MASS_INTERLUDES[0]}-{MASS_INTERLUDES[1]})")
                else:
                    _wait_render(cid, log)
                    rd = render(c, Path(o["spec"]), MASS_RECIPES["standard-interludes"], v, cid)
                    o["status"] = "renderizado" if rd["ok"] else "falhou_no_render"
                    if rd["ok"]:
                        o["mp4"], o["wall_s"] = rd["mp4"], rd["wall_s"]
                        o["score"] = score(c, cid, rd["rn"])
                    else:
                        res["motivos"].append(f"interlúdios: render falhou: {rd['falha'][-250:]}")
            except SystemExit as e:
                o["status"] = "falhou"
                res["motivos"].append(f"interlúdios: SystemExit {str(e)[:250]}")
            except Exception as e:
                o["status"] = "falhou"
                res["motivos"].append(f"interlúdios: {type(e).__name__}: {str(e)[:250]}")
            save()
    # ---- 3) post.md (uma vez por clipe)
    from core.cliplayout import clip_dir, artifact, parse_clip_ref
    try:
        cr = parse_clip_ref(c.root, cid)
    except SystemExit as e:
        res["post"] = {"falhou": str(e)}
    else:
        clip_folder = clip_dir(c, cr.folder.name)
        pm = artifact(clip_folder, cid, "", "post.md")
        if list(fontes(c, cid).glob("*.post.json")) and pm.exists() and pm.stat().st_size > 0:      # o render grava um post.md básico; o do swarm-post tem o .post.json ao lado
            res["post"] = {"md": str(pm), "ja_existia": True}
        elif a.post and any(x.get("mp4") for x in sd.values()):
            try:
                io = sd["standard-interludes"]
                sname = Path(io["spec"]).stem if io.get("mp4") and io.get("spec") else spec.stem
                pk = postpack.run(c, cid, sname, False, client, catalog, run, "episodio", log)
                res["post"] = {"md": pk["md"], "requisicoes": pk["requisicoes_nesta_execucao"]}
            except BaseException as e:
                res["post"] = {"falhou": f"{type(e).__name__}: {str(e)[:250]}"}
                res["motivos"].append(f"post: {res['post']['falhou']}")
    # ---- 4) sheet 5x2
    mp4 = sd["standard-interludes"].get("mp4") or sd["standard"].get("mp4")
    if mp4 and Path(mp4).exists():
        sh = run / "sheets" / f"{cid}.jpg"
        res["sheet"] = str(sh) if contact_sheet(Path(mp4), sh) else None
    ok = [k for k in want if sd.get(k, {}).get("mp4")]
    res["status"] = "ok" if len(ok) == len(want) else ("parcial" if ok else "sem_saida")
    res["mp4"] = "; ".join(sd[k]["mp4"] for k in ok) or None
    save()
    return res


def write_mass_result(run: Path, results: list[dict]) -> Path:
    f = run / "resultado.json"
    doc = read_json(f) if f.exists() else {"schema": "swarm_make_mass/1", "clips": {}}
    for r in results:
        doc["clips"][r["clip"]] = {**r, "atualizado": datetime.now().isoformat(timespec="seconds")}
    write_json(f, doc, indent=1)
    L = [f"# RESULTADO da rodada em massa ({run.name})", "", f"atualizado em {datetime.now().isoformat(timespec='seconds')}. Nada aqui foi assistido por humano: assista (sheets em `{run / 'sheets'}`) antes de postar.", "",
         "| clipe | spec | standard | interlúdios | n | tipos | dur s | LUFS | buraco visual s | req |", "|---|---|---|---|---|---|---|---|---|---|"]
    nm = lambda x: (Path(x["mp4"]).name if x.get("mp4") else f"- ({x.get('status', 'não feito')})")      # noqa: E731
    for cid, r in sorted(doc["clips"].items()):
        s, i = r.get("saidas", {}).get("standard", {}), r.get("saidas", {}).get("standard-interludes", {})
        sc = (i.get("score") or s.get("score") or {})
        L.append(f"| {cid} | {r.get('spec', '-')} | {nm(s)} | {nm(i)} | {i.get('n_interludios', '-')} | {', '.join(i.get('tipos', [])) or '-'} | {sc.get('dur_s', '-')} | {sc.get('lufs', '-')} | {sc.get('gap_visual_max_s', '-')} | {r.get('requisicoes', '-')} |")
    tot = sum(r.get("requisicoes", 0) for r in doc["clips"].values())
    L += ["", f"Requisições (soma dos clipes desta rodada): {tot}", ""]
    for cid, r in sorted(doc["clips"].items()):
        L += [f"## {cid}: {r['status']}"]
        for k, x in r.get("saidas", {}).items():
            if not x:
                continue
            L.append(f"- **{k}** `{Path(x['mp4']).name if x.get('mp4') else '-'}` status {x.get('status', '-')} | pré-voo: {len(x.get('erros', []))} ERRO, {len(x.get('avisos', []))} AVISO")
            L += [f"    - ERRO {e}" for e in x.get("erros", [])[:4]] + [f"    - {e}" for e in x.get("avisos", [])[:4]]
            sc = x.get("score") or {}
            if sc.get("ok"):
                L.append(f"    - clip-score: {sc['dur_s']} s, {sc['wpm']} wpm, {sc['lufs']} LUFS, buraco visual máx. {sc['gap_visual_max_s']} s | fora da meta: {sc['fora_da_meta'] or 'nada'}")
            if x.get("tipos"):
                L.append(f"    - interlúdios ({x['n_interludios']}): {', '.join(x['tipos'])} + {x.get('cards', 0)} lower-card(s) | requisições do plano {x.get('requisicoes_plano', '-')}")
        for m in r.get("motivos", []):
            L.append(f"- motivo: {m}")
        if r.get("post"):
            L.append(f"- post: {r['post']}")
        if r.get("sheet"):
            L.append(f"- sheet: `{r['sheet']}`")
    p = run / "RESULTADO.md"
    write_text(p, "\n".join(L) + "\n")
    return p
