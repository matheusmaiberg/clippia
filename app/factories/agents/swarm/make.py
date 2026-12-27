"""Orquestração por clipe do swarm: `swarm make --ids` (simple-plus + `broll.md`), `--clips` (clipes existentes: visual_planner -> pré-voo -> render -> score -> visão), `--recipes` (massa) e `swarm visual-plan`.
Chama os agentes (visual_planner, visual_check, postpack) e os comandos do app (`render`, `clip-score`) por subprocesso; nenhuma lógica nova de corte/edição. Falha de um passo ou de um clipe NUNCA derruba os outros.
Retomável: estado por clipe em runs/<run>/make/<C##>.json (preso ao sha1 do clip.json + receita + flags); LLM repetido sai do cache; MP4 já renderizado para a mesma entrada é reaproveitado.
Não há portão (swarm v4). `--ids m003,m007` monta por código o clip.json `podcasts/cheio/limpa` + `_fontes/<v>/broll.md` (1 chamada de LLM por clipe). Resultado: runs/<run>/RESULTADO.md + resultado.json.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path

from core.atomicio import read_json, write_json, write_text
from core.hashing import sha1_json
from core.paths import PROJECT_ROOT, Campaign
from core.settings import load as settings
from core.cliplayout import clip_dir, parse_clip_ref, version_dir

ADV = "podcasts/dividido/papel"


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
    fd = fontes(c, cid)
    if (fd / "clip-ai-draft.json").exists():
        return fd / "clip-ai-draft.json"
    from core.cliplayout import spec_path as _sp_cp
    sp = _sp_cp(fd)
    if sp.exists():
        return sp
    raise SystemExit(f"{cid}: nem clip-ai-draft.json nem clip.yaml/clip.json em {fd}")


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
    from core.cliplayout import read_spec as _rs_wp
    draft = _rs_wp(draft_path)
    emap = load_episode_map(c, run)
    story = VP.story_text_for(ctx, draft, emap)
    res = VP.plan_clip(ctx, draft, cid, n, story, log)
    spec = VP.build_spec(draft, res["plan"])
    plan_name = f"{draft_path.stem.split('-')[0]}-adv-swarm"
    out = fontes(c, cid) / f"{plan_name}.yaml"
    md = out.with_suffix(".md")
    from core.yamlstrict import write_canonical as _wc_plan
    _wc_plan(out, spec)
    write_text(md, plan_report_md(cid, res, out))
    return {"spec": str(out), "md": str(md), **{k: res[k] for k in ("chosen", "candidatos", "stats", "requests", "findings")}, "erros": sum(1 for f in res["findings"] if f["nivel"] == "ERRO")}


# ---------------------------------------------------------------- subprocessos do app
def app_cmd(*args: str, timeout: int = 3600) -> subprocess.CompletedProcess:
    """Chama o mesmo CLI público (`clippia`), nunca `app/run.py`; `app/run.py` é wrapper interno."""
    cmd = ["clippia", *args]
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, cwd=str(PROJECT_ROOT))


def preflight(c: Campaign, spec: Path, recipe: str, escopo: str = "completo") -> dict:
    """O render grava o pré-voo ao lado do spec, em cortes/<id>/<metadados>/; nenhuma flag de saída.
    RF1: escopo "roteiro" roda o subprocesso com `--escopo roteiro` (gate antes de gastar B-roll/visual)."""
    p = app_cmd("render", "--campaign", c.name, "--spec", str(spec), "--recipe", recipe, "--preflight-only", "--escopo", escopo, timeout=900)
    lines = [x.strip() for x in (p.stdout or "").splitlines() if "pré-voo" in x]
    errs = [x for x in lines if "pré-voo ERRO" in x]
    pasta = spec.parent.parent if spec.parent.parent.name == settings().naming.clipes["metadados"] else spec.parent        # `_fontes/<v>/clip.json` -> o pré-voo grava em `_fontes/`
    md = spec.parent / "preflight.md" if (spec.parent / "preflight.md").exists() else pasta / "preflight.md"              # durável novo versionado; fallback flat legado
    return {"rc": p.returncode, "erros": errs, "avisos": [x for x in lines if "pré-voo AVISO" in x], "md": str(md),
            "falha": (p.stderr or p.stdout or "")[-500:] if p.returncode not in (0,) else ""}


def achar_mp4(clip_folder: Path, cid: str, version: str, rn: str) -> Path:
    """O render grava `<rn>-<versão>.mp4` (o `rn` já traz a versão: `simple-plus-a-a.mp4`); aceita também `<rn>.mp4`."""
    from core.cliplayout import artifact
    dobrado = artifact(clip_folder, cid, version, f"{rn}-{version}.mp4") if version else None
    return dobrado if dobrado is not None and dobrado.exists() else artifact(clip_folder, cid, version, f"{rn}.mp4")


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
    mp4 = achar_mp4(clip_folder, cid, version, rn)
    ok = p.returncode == 0 and mp4.exists()
    md = mp4.with_suffix(".md")
    return {"ok": ok, "rn": rn, "mp4": str(mp4) if ok else None, "md": str(md) if ok and md.exists() else None,
            "wall_s": round(time.perf_counter() - t0, 1), "falha": "" if ok else ((p.stderr or "") + (p.stdout or ""))[-600:]}


def visual_proof(c: Campaign, spec: Path, recipe: str, version: str, cid: str) -> dict:
    """Prova no mesmo comando público do render; o cache só-música mora no edit.render."""
    p = app_cmd("render", "--campaign", c.name, "--spec", str(spec), "--recipe", recipe,
                "--version", version, "--contact-sheet", timeout=1800)
    contact = spec.parent / "contact.jpg"
    cache = "reutilizada (cache)" in (p.stdout or "")
    ok = p.returncode == 0 and contact.is_file()
    return {"ok": ok, "contact_sheet": str(contact) if ok else None, "cache": cache,
            "motivo": "somente_musica_ou_noop" if cache else "gerada",
            "falha": "" if ok else ((p.stderr or "") + (p.stdout or ""))[-600:]}


def score(c: Campaign, cid: str, rn: str) -> dict:
    p = app_cmd("clip-score", "--campaign", c.name, "--clip", cid, "--recipe", rn, timeout=900)
    from core.cliplayout import parse_clip_ref, artifact
    try:
        cr = parse_clip_ref(c.root, cid)
    except SystemExit as e:
        return {"ok": False, "falha": str(e)}
    clip_folder = clip_dir(c, cr.folder.name)
    f = artifact(clip_folder, cid, "", f"{rn}.score.json")
    if not f.exists():                                   # novo: efêmero da versão; legado: flat em _fontes/
        from core.cliplayout import render_cache_dir as _rcd_make
        _ver = rn.rsplit("-", 1)[-1] if re.fullmatch(r"[a-z]", rn.rsplit("-", 1)[-1]) else ""
        _cand = [(_rcd_make(c.root, clip_folder, _ver) / f"{rn}.score.json") if _ver else None,
                 clip_folder / settings().naming.clipes["metadados"] / f"{rn}.score.json"]
        f = next((x for x in _cand if x is not None and x.exists()), f)
    if p.returncode != 0 or not f.exists():
        return {"ok": False, "falha": ((p.stderr or "") + (p.stdout or ""))[-400:]}
    d = read_json(f)
    bad = [f"{x['status']} {x['metrica']}={x['valor']} (meta {x['meta']})" for x in d["resultado"] if x["status"] != "ok"]
    return {"ok": True, "arquivo": str(f), "dur_s": d["dur_s"], "wpm": d["wpm"], "lufs": d["lufs_i"], "gap_visual_max_s": d["visual_gap_max_s"], "fora_da_meta": bad}


# ---------------------------------------------------------------- um clipe
def make_one(c: Campaign, ctx, client, item: dict, a, run: Path, log=print) -> dict:
    from core.cliplayout import read_spec as _rs_mo
    cid, draft = item["cid"], resolve_path(c, item["draft"])
    recipe = a.recipe or (ADV if item.get("advanced") else item.get("recipe") or _rs_mo(draft).get("recipe"))
    adv = recipe == ADV
    mdir = run / "make"
    mdir.mkdir(exist_ok=True)
    stf = mdir / f"{cid}.json"
    version = a.version or ("s" if not adv else "s")
    key = sha1_json({"draft": _rs_mo(draft), "recipe": recipe, "render": bool(a.render), "version": version, "visual": bool(a.visual), "candidates": a.candidates})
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
    pfr = step("preflight_roteiro", lambda: {"ok": True, **preflight(c, spec, recipe, escopo="roteiro")})      # RF1: roteiro reprovado não gasta visual_plan/B-roll
    if not pfr.get("ok") or pfr.get("rc") not in (0, None):
        res["status"], res["motivos"] = "falhou", res["motivos"] + [f"pré-voo de roteiro não rodou: {pfr.get('falha', '')[:300]}"]
        return _finish(res, st, stf, client, r0)
    if pfr["erros"]:
        res["status"], res["motivos"] = "reprovado_no_preflight", res["motivos"] + pfr["erros"][:6]
        return _finish(res, st, stf, client, r0)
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
    if getattr(a, "contact_sheet", False):
        pv = step("prova_visual", lambda: visual_proof(c, spec, recipe, version, cid))
        if not pv.get("ok"):
            res["status"], res["motivos"] = "falhou_na_prova_visual", res["motivos"] + [pv.get("falha", "")[-300:]]
            return _finish(res, st, stf, client, r0)
        res["status"], res["contact_sheet"] = "aguardando_prova_visual", pv["contact_sheet"]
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
CHEIO_LIMPA = "podcasts/cheio/limpa"
VERSAO_IDS = "a"


def exigir_cheio_limpa(recipe: str | None) -> str:
    """`--ids` só renderiza em cheio/limpa (O7). Aceita o apelido antigo (`simple-plus`, via alias) e o nome atual; outra receita = erro."""
    from core.naming import canonical
    r = canonical(recipe) if recipe else CHEIO_LIMPA
    r = r if r.startswith("podcasts/") else "podcasts/" + r
    if r != CHEIO_LIMPA:
        raise SystemExit(f"swarm make --ids só aceita a receita {CHEIO_LIMPA} (cheio-limpa); recebi {recipe!r}")
    return r


def localizar_momentos(c: Campaign, ids: list[str], episode: str = "", run: str = "") -> list[dict]:
    """Resolve cada id de `documentos/moments.md` no `moments.json` do ÚLTIMO run do episódio. -> [{ep, run, moment}].
    `--episode X` restringe a X (resolve ids repetidos entre episódios); `--episode all` olha todos e exige `ep:m003` se o id repetir;
    `ep:m003` fixa o episódio no próprio id. Id ausente ou ambíguo = erro (nada é escolhido em silêncio)."""
    from core.cliargs import DEFAULT_EPISODE
    from core.moments_doc import ultimo_run_por_episodio
    from . import runner
    if run:
        runner.validate_run(run)
        d = c.runs / run
        if not (d / "moments.json").is_file():
            raise SystemExit(f"run {run!r} sem moments.json: rode `clippia swarm run` antes")
        runs = {str(read_json(d / "run.json").get("episode") or "") if (d / "run.json").is_file() else "": d}
    else:
        runs = ultimo_run_por_episodio(c)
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


def referentes_do_momento(c: Campaign, ep: str, run: Path, spec: dict) -> list[dict]:
    """`referents` das fichas do `episode_map` que cruzam o corte: [{pronoun, refers_to}] (nomes; o pré-voo os mapeia para ids de pessoa). Sem mapa/ficha: []."""
    emap = load_episode_map(c, run)
    if not emap or not emap.get("stories"):
        return []
    from core.units_index import units_for
    _, idx = units_for(c, ep)
    segs = [tuple(s) for s in spec.get("segments_origem") or spec["segments"]]
    out: list[dict] = []
    for s in emap["stories"]:
        a, b = idx.units[idx.pos[s["u_start"]]].start, idx.units[idx.pos[s["u_end"]]].end
        if not any(a < y and x < b for x, y in segs):
            continue
        for r in s.get("referents") or []:
            ref = {"pronoun": r.get("pronoun", ""), "refers_to": r.get("refers_to", "")}
            if ref["refers_to"] not in ("", "?") and ref not in out:
                out.append(ref)
    return out


def _descobrir_folder_existente(c: Campaign, titulo: str, mid: str) -> tuple[str, Path, int] | None:
    """Reusa a pasta de uma montagem anterior DESTE momento quando há pista determinística:
    spec com `moment_id` == mid, ou pasta cujo título == titulo da alocação (legado pré-spec,
    ex.: `005 m315`/`006 MERAB` só com preflight.md). Prefere pasta NÃO vazia (a `009 m315`
    vazia de uma falha antiga nunca vence a `005 m315` com preflight). None = alocar id novo."""
    from core.cliplayout import scan_clips
    por_titulo = []
    from core.cliplayout import read_spec as _rs_cp, spec_files as _sf_cp
    for cr in scan_clips(c.root):
        for cj in _sf_cp(cr.folder):
            try:
                if _rs_cp(cj).get("moment_id") == mid:
                    return f"C{cr.number:02d}", cr.folder, cr.number
            except Exception:
                continue
        if cr.title == titulo:
            por_titulo.append(cr)
    if not por_titulo:
        return None
    def _tem_arquivo(cr) -> bool:
        return any(p.is_file() for p in cr.folder.rglob("*"))
    cand = [cr for cr in por_titulo if _tem_arquivo(cr)] or por_titulo
    cr = min(cand, key=lambda x: x.number)
    return f"C{cr.number:02d}", cr.folder, cr.number


def _material_broll_render(c: Campaign, spec: dict, recipe: dict, folder: Path, md: Path, ep: str) -> dict:
    """Material de B-roll que o render efetivamente usa, para a chave de cache do `make_ids` (F4, PRD-3 RF1):
    SÓ a identidade resolvida de cada item — `{file, start, end, src_start, sha1}`, onde `file` é o caminho
    resolvido (relativo à campanha quando possível; ref crua quando não resolve) e `sha1` é o hash do
    CONTEÚDO do arquivo (mudar o conteúdo mantendo o nome muda a chave; content-addressed não é exigido).
    Campos cosméticos (`termo`/`n`/label/busca/…) NUNCA entram: renumerar ou reetiquetar uma linha não muda
    o que o render desenha, então não pode forçar re-render espúrio. Itens: os de `spec.broll` quando
    presente, senão os `ok` do `broll.md` cujo arquivo existe + as linhas `ok` (mesma identidade, sem `n`):
    trocar `arquivo`/`src_start` de uma linha `ok` — inclusive para arquivo ainda inexistente — muda a
    chave (o item some das resolvidas e/ou a linha ok muda) e força re-render."""
    from core.hashing import sha1_file
    from factories.edit.api import broll_plan as BP, broll_resolve as BR   # porta única do edit (swarm só importa via api)
    resolve_broll_file = BR.resolve_broll_file
    episodio = str(spec.get("episode") or ep)
    cache: dict[str, dict] = {}

    def resolvido(ref) -> tuple[str, str | None]:
        ref = str(ref or "")
        if ref not in cache:
            file, sha1 = ref, None
            try:
                p = resolve_broll_file(ref, c, folder, episodio)
                try:
                    file = str(p.relative_to(Path(c.root)))
                except Exception:
                    file = str(p)
                if p.is_file():
                    sha1 = sha1_file(p)
            except (Exception, SystemExit):
                file, sha1 = ref, None
            cache[ref] = (file, sha1)
        return cache[ref]

    def identidade(file_ref, start, end, src_start) -> dict:
        file, sha1 = resolvido(file_ref)
        return {"file": file, "start": float(start or 0.0), "end": float(end or 0.0),
                "src_start": float(src_start or 0.0), "sha1": sha1}

    def de_item(b: dict) -> dict:
        return identidade(b.get("file"), b.get("start"), b.get("end"), b.get("src_start"))

    if not ((recipe or {}).get("broll") or {}).get("enabled"):
        return {"enabled": False, "items": []}
    def existe(nome: str) -> bool:
        try:
            return resolve_broll_file(nome, c, folder, episodio).exists()
        except (Exception, SystemExit):
            return False

    plano = BP.carregar(md, existe)
    # Precedência única (PRD-3 RF2): o vencedor é o que spec_efetivo escolhe — spec manual ou plano.
    spec_ef, _ = BR.spec_efetivo(spec, plano["items"] if plano["existe"] else None)
    material = {"enabled": True, "items": [de_item(b) for b in (spec_ef.get("broll") or [])]}
    if spec_ef is not spec and plano["existe"]:                 # plano venceu (spec_efetivo devolveu spec novo)
        material["ok_rows"] = [identidade(r["arquivo"], r["inicio"], r["fim"], r["src_start"])
                               for r in plano["rows"] if r["status"] == "ok" and r.get("arquivo")]
    return material


def make_ids(c: Campaign, a, resolvidos: list[dict], client, ctx_for, *, preflight_fn=None, render_fn=None, score_fn=None, spec_fn=None, indice=None, log=print) -> list[dict]:
    """`swarm make --ids`: por momento, clip.json `simple-plus` por código + pré-voo de roteiro (gate RF1) + `broll.md` + pré-voo completo (+ render e clip-score só sem ERRO). Um clipe nunca derruba os outros.
    `ctx_for(ep, run)` devolve o Ctx do episódio (só é chamado quando o plano precisa da IA). Injetáveis (testes sem subprocesso/rede): `preflight_fn(c, spec, recipe, escopo="completo")`, `render_fn(c, spec, recipe, versao, cid)`, `score_fn(c, cid, rn)`, `spec_fn(c, ns, momento)`, `indice` (biblioteca)."""
    from argparse import Namespace
    from core.cliplayout import artifact, clip_dir, parse_clip_ref, safe_title
    from factories.edit.api import broll_plan as BP, montar as ecli, pendencias as PEND, recipe as R, render as RD
    recipe_nome = exigir_cheio_limpa(getattr(a, "recipe", ""))
    try:                                                  # TTL oportunista do cache efêmero de render (nunca em cortes/ nem cache/mp4)
        from core.cliplayout import limpar_cache_render as _limpar_make
        _limpos = _limpar_make(c.root)
        if _limpos:
            log(f"cache render: {_limpos} versão(ões) efêmera(s) expirada(s) removida(s)")
    except Exception:
        pass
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
            no_camera = bool(getattr(a, "no_camera", False))
            # ESTADO (cid+pasta+inputs) gravado ANTES de montar o spec: se spec_fn falhar, o
            # retry reusa o MESMO id/pasta (nunca queima outro id nem deixa pasta vazia "ok").
            if st.get("cid") and st.get("folder"):
                cid = str(st["cid"]); num = int(cid[1:]); folder = Path(st["folder"])
            elif achado := _descobrir_folder_existente(c, titulo, mid):
                cid, folder, num = achado
            else:
                from core.cliplayout import build_new_clip_path
                cid = RD.next_clip_id(c); num = int(cid[1:])
                folder = build_new_clip_path(c.root, num, titulo)  # caminho SEM criar ainda
            inputs = {"moment": mid, "episode": ep, "titulo": titulo, "recipe": recipe_nome, "version": versao, "no_camera": no_camera}
            st.update({"cid": cid, "folder": str(folder), "version": versao, "episode": ep, "moment": mid,
                       "titulo": titulo, "recipe": recipe_nome, "no_camera": no_camera, "inputs": inputs,
                       "inputs_sha1": sha1_json(inputs)})
            write_json(stf, st, indent=1)
            folder.mkdir(parents=True, exist_ok=True)
            res["cid"] = cid
            ns = Namespace(campaign=c.name, episode=ep, id=cid, name=titulo, recipe=recipe_nome, segs=None, units=None, moment=mid, run=None, hook="", title="",
                           say=[], cards="", cta="", no_camera=no_camera, no_snap=False, version=versao)
            from core.cliplayout import spec_path as _sp_cp, read_spec as _rs_cp
            spec_p = _sp_cp(version_dir(folder, versao))
            if spec_p.is_file():
                spec = _rs_cp(spec_p)                              # re-execução: o spec da versão fica como está (pode ter edição do usuário)
                recipe = R.load(spec.get("recipe") or recipe_nome, spec.get("overrides"))
                from factories.edit.api import resolve as RS
                words = RS.load_words(c, spec.get("episode", ep))
                if no_camera and spec.get("camera_decision") != "no_camera" and not list(folder.glob(f"*-{versao}.mp4")):
                    from factories.edit.api import camera as _cam
                    spec = {**spec, "camera_decision": "no_camera", "no_camera": True,
                            "camera_refs_faltantes": spec.get("camera_refs_faltantes") or _cam.refs_faltantes(c.cameras)}
                    if spec_p.suffix == ".yaml":                   # decisão explícita tardia, sem tocar versão entregue
                        from core.yamlstrict import write_canonical as _wc_cp
                        _wc_cp(spec_p, spec)
                    else:
                        write_json(spec_p, spec, indent=1)
                elif no_camera and spec.get("camera_decision") != "no_camera":
                    res["motivos"].append("aviso: spec existente já tem versão entregue; --no-camera não foi gravado nele (não sobrescrever entregue)")
            else:
                spec, recipe, words, warns = spec_fn(c, ns, momento=m)
                spec.setdefault("moment_id", mid)
                if refs := referentes_do_momento(c, ep, run, spec):
                    spec["referents"] = refs                       # ficha do episode_map: o pré-voo desambigua pronomes por ela
                from factories.edit.api import helpers as _Hmk
                _Hmk.validar_spec_estrito(spec)
                spec_p.parent.mkdir(parents=True, exist_ok=True)
                from core.yamlstrict import write_canonical as _wc_cp
                _wc_cp(spec_p, spec)
                res["motivos"] += [f"aviso: {w}" for w in warns[:4]]
            # F4: cache no-op — a chave (spec+receita+versão+plano de B-roll resolvido e seus arquivos)
            # só pode ser calculada DEPOIS de `montar_plano_broll`: editar o `broll.md` ou baixar asset
            # novo entre execuções muda a chave e força re-render; plano idêntico mantém o cache.
            # A chave anterior é capturada antes de qualquer escrita: o `render_key` persistido só
            # avança quando o render correspondente é gravado (junto de `render`/`score`).
            render_key_anterior = st.get("render_key")
            md = artifact(folder, cid, versao, "broll.md")
            pf = preflight_fn(c, spec_p, recipe_nome, escopo="roteiro")      # RF1: gate de roteiro ANTES de montar_plano_broll (reprovado não gasta B-roll; no skip, pf=roteiro alimenta as pendências abaixo)
            res["passos"]["preflight_roteiro"] = {"ok": True, **pf}
            res["clip_dir"], res["spec"], res["broll_md"] = str(folder), str(spec_p), str(md)
            res["label"] = f"{mid} {titulo}"
            if pf.get("rc") not in (0, None):
                res["status"], res["motivos"] = "falhou", res["motivos"] + [f"pré-voo de roteiro não rodou: {pf.get('falha', '')[:300]}"]
            elif pf.get("erros"):
                res["status"], res["motivos"] = "reprovado_no_preflight", res["motivos"] + pf["erros"][:6]
            else:
                pb = BP.montar_plano_broll(c, lambda pts: BP.textos_do_plano(ctx_for(ep, run).ask, pts), spec, recipe, words, md, cid=cid, mid=mid, titulo=titulo, versao=versao, numero=num, receita=recipe_nome, indice=indice)
                render_key = sha1_json({"spec": spec, "recipe": recipe_nome, "version": versao,
                                        "broll": _material_broll_render(c, spec, recipe, folder, md, ep)})
                res["passos"]["broll_plan"] = {"ok": True, **pb}
                pf = preflight_fn(c, spec_p, recipe_nome)
                res["passos"]["preflight"] = {"ok": True, **pf}
                if pf.get("rc") not in (0, None):
                    res["status"], res["motivos"] = "falhou", res["motivos"] + [f"pré-voo não rodou: {pf.get('falha', '')[:300]}"]
                elif pf.get("erros"):
                    res["status"], res["motivos"] = "reprovado_no_preflight", res["motivos"] + pf["erros"][:6]
                else:
                    res["status"] = "aprovado_no_preflight"
                    if getattr(a, "render", False):
                        cached_rd = st.get("render") or {}
                        if (cached_rd.get("ok") and cached_rd.get("mp4") and Path(cached_rd["mp4"]).is_file()
                                and render_key_anterior == render_key):
                            rd = {**cached_rd, "cache": True}
                            res["passos"]["render"] = rd
                            res["status"], res["mp4"], res["md"] = "renderizado", rd["mp4"], rd.get("md")
                            sc = st.get("score") or score_fn(c, cid, rd["rn"])
                            res["passos"]["score"] = {**sc, "cache": bool(st.get("score"))}
                            if sc.get("ok") and sc.get("fora_da_meta"):
                                res["motivos"] += [f"score: {x}" for x in sc["fora_da_meta"]]
                        else:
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
                                st.update({"render": rd, "score": sc, "render_key": render_key})
                                write_json(stf, st, indent=1)
            try:
                pf_md = Path(pf["md"]) if isinstance(pf, dict) and pf.get("md") else None
            except (Exception, SystemExit):
                pf_md = None
            try:
                pend = PEND.gerar_e_gravar(c=c, clip_folder=folder, version=versao, spec_path_in=spec_p,
                                           broll_md=md if md.is_file() else None,
                                           preflight_md=pf_md if pf_md and pf_md.is_file() else None,
                                           recipe_obj=recipe)
                res["pendencias_md"] = pend.get("pendencias_md")
                res["gate"] = pend.get("gate", {}).get("status")
            except (Exception, SystemExit) as e:
                res.setdefault("motivos", []).append(f"pendencias: {type(e).__name__}: {str(e)[:180]}")
        except SystemExit as e:
            res["status"], res["motivos"] = "falhou", res["motivos"] + [f"SystemExit: {str(e)[:300]}"]
        except Exception as e:
            res["status"], res["motivos"] = "falhou", res["motivos"] + [f"{type(e).__name__}: {str(e)[:300]}"]
        res["requisicoes"] = (client.budget.session - r0) if getattr(client, "budget", None) is not None else res["passos"].get("broll_plan", {}).get("requisicoes_llm", 0)
        log(f"   -> {res['status']}{(' | ' + '; '.join(res['motivos'][:2])) if res['motivos'] else ''}")
        out.append(res)
    return out


# ---------------------------------------------------------------- rodada em massa: standard + post por clipe
MASS_RECIPES = {"standard": "podcasts/interludio/simples"}


def pick_spec(c: Campaign, cid: str) -> Path:
    """Spec mais recente do clipe (clip.json / clip-<v>.json); C24-C27: clip-ai-draft.json. Ignora planos de interlúdio, advanced e post."""
    fd = fontes(c, cid)
    if cid in ("C24", "C25", "C26", "C27"):
        return fd / "clip-ai-draft.json"
    cand = [p for p in list(fd.glob("clip*.json")) + list(fd.glob("clip*.yaml"))
            if not re.match(r"clip-(i|adv)", p.name) and ".post" not in p.name]
    if not cand:
        raise SystemExit(f"{cid}: sem clip*.yaml/clip*.json em {fd}")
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
    from core.media_probe import probe_duration
    dur = probe_duration(mp4)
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
    """standard (nova versão) -> post.md (uma vez) -> clip-score + sheet. Retomável: estado em run/mass/<cid>.json."""
    import shutil
    from . import postpack
    mdir = run / "mass"
    mdir.mkdir(exist_ok=True)
    stf = mdir / f"{cid}.json"
    st = read_json(stf) if stf.exists() else {}
    r0, prev = client.budget.session, st.get("requisicoes", 0)
    spec = pick_spec(c, cid)
    res = {"clip": cid, "label": cid, "spec": spec.name, "recipe": a.recipes, "status": "?", "motivos": [], "saidas": {k: st.get("saidas", {}).get(k, {}) for k in ("standard",)}}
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
    # ---- 3) post.md (uma vez por clipe)
    from core.cliplayout import clip_dir, artifact, parse_clip_ref
    try:
        cr = parse_clip_ref(c.root, cid)
    except SystemExit as e:
        res["post"] = {"falhou": str(e)}
    else:
        clip_folder = clip_dir(c, cr.folder.name)
        pm = artifact(clip_folder, cid, "", "post.md")
        from factories.edit.api import post_io
        try:
            _post_existente = post_io.load_post(clip_folder)
        except SystemExit:
            _post_existente = None      # post.yaml quebrado: quem nomeia o erro é o postpack.run, se for chamado
        if _post_existente is not None and (_post_existente.get("origem") or {}).get("gerado_por") in ("ia", "usuario") and pm.exists() and pm.stat().st_size > 0:
            res["post"] = {"md": str(pm), "ja_existia": True}
        elif a.post and any(x.get("mp4") for x in sd.values()):
            try:
                pk = postpack.run(c, cid, spec.stem, False, client, catalog, run, "episodio", log)
                res["post"] = {"md": pk["md"], "requisicoes": pk["requisicoes_nesta_execucao"]}
            except BaseException as e:
                res["post"] = {"falhou": f"{type(e).__name__}: {str(e)[:250]}"}
                res["motivos"].append(f"post: {res['post']['falhou']}")
    # ---- 4) sheet 5x2
    mp4 = sd["standard"].get("mp4")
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
         "| clipe | spec | standard | dur s | LUFS | buraco visual s | req |", "|---|---|---|---|---|---|---|"]
    nm = lambda x: (Path(x["mp4"]).name if x.get("mp4") else f"- ({x.get('status', 'não feito')})")      # noqa: E731
    for cid, r in sorted(doc["clips"].items()):
        s = r.get("saidas", {}).get("standard", {})
        sc = s.get("score") or {}
        L.append(f"| {cid} | {r.get('spec', '-')} | {nm(s)} | {sc.get('dur_s', '-')} | {sc.get('lufs', '-')} | {sc.get('gap_visual_max_s', '-')} | {r.get('requisicoes', '-')} |")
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
        for m in r.get("motivos", []):
            L.append(f"- motivo: {m}")
        if r.get("post"):
            L.append(f"- post: {r['post']}")
        if r.get("sheet"):
            L.append(f"- sheet: `{r['sheet']}`")
    p = run / "RESULTADO.md"
    write_text(p, "\n".join(L) + "\n")
    return p
