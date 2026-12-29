"""Comandos da factory edit: clip, render, seams, clip-score, clip-rename (montar, renderizar, medir e renomear clipes). Usam os módulos do motor desta mesma pasta."""
from __future__ import annotations

import json
import re
import shutil
import time
from datetime import datetime
from pathlib import Path

from core import log as logevt, sources
from core.atomicio import read_json, write_json, write_text
from core.cliargs import add_campaign_args
from core.paths import PROJECT_ROOT, Campaign
from core.settings import load as settings
from core.units_index import units_for
from core.cliplayout import parse_clip_ref, parse_clip_number, clip_dir, layout_of, scan_clips, iter_clip_folders, safe_title
from factories import stages  # noqa: F401  (registra o estágio units, usado por units_for)
from factories.edit import migrate as MG
from . import review as RV
from .montar import montar_spec
from .helpers import _preflight, _score_clip, achar_recipe


def _validar_id(valor: str) -> str:
    """id do clipe: C seguido de dígitos OU número simples OU 'NNN Título'. Nunca separador de pasta nem '..'."""
    v = str(valor or "").strip()
    # Validação básica: não pode ser caminho, não pode ter separadores perigosos
    if not v or v in (".", "..") or ".." in Path(v).parts or "/" in v or "\\" in v:
        raise SystemExit(f"--id {valor!r} inválido: use C01, 1, 001 ou '001 Título'")
    return v


def _normalizar_id(c: Campaign, valor: str) -> str:
    """Normaliza `--id` na fronteira via `parse_clip_ref`: 005/5/'005 Título' -> 'C005'
    (o schema clip/1 exige ^C\\d+$; antes o erro só aparecia no preflight.md)."""
    _validar_id(valor)
    try:
        numero = parse_clip_ref(c.root, str(valor).strip()).number
    except SystemExit as e:
        raise SystemExit(f"--id {valor!r} inválido: {e} (use C005, 5 ou 005)")
    return f"C{numero:03d}"


def _validar_version(valor: str) -> str:
    """Versão do MP4/spec: só [a-z0-9] ou v\\d+; nunca um caminho."""
    v = str(valor or "").strip()
    if v and not re.fullmatch(r"(?:v\d+|[a-z0-9]+)", v):
        raise SystemExit(f"--version {valor!r} inválido: use letras/dígitos minúsculos (ex.: a, b) ou v1")
    return v


def _ref_pasta_build(c: Campaign, cid: str, nome: str = "") -> str:
    """Referência de pasta do build: `--id C004 --name "Focus on my eyes"` ->
    `004 Focus on my eyes` (antes saía `004` pelada: o `--name` ia só p/ o spec).

    Com pasta já existente do número (layout novo OU legada `C004`), a
    resolução por número devolve a existente intacta — título só nomeia pasta
    NOVA, nunca renomeia nem quebra `clip-rename`/layout legado."""
    numero = parse_clip_ref(c.root, str(cid)).number
    titulo = safe_title(nome or "")
    return f"{numero:03d} {titulo}" if titulo else str(cid)


def _validar_run(valor: str) -> str:
    """run é um nome de pasta dentro de runs/, não um caminho livre."""
    v = str(valor or "").strip()
    if not v or v in (".", "..") or ".." in Path(v).parts or Path(v).name != v:
        raise SystemExit(f"--run {valor!r} inválido: use só o nome do run (sem separadores de pasta e sem '..')")
    return v


def cmd_clip(a) -> None:
    """Momento (ou unidades, ou trechos manuais) -> clip.json -> <receita>.mp4 + .md. Tudo determinístico, sem LLM."""
    from factories.edit import render as RD
    c = Campaign.find(a.campaign)
    if a.id:
        a.id = _normalizar_id(c, a.id)
    if a.run:
        _validar_run(a.run)
    _validar_version(getattr(a, "version", ""))
    if getattr(a, "render", False) and (getattr(a, "preflight_only", False) or getattr(a, "spec_only", False)):
        raise SystemExit("--render conflita com --preflight-only/--spec-only: "
                         "`clip` sem essas flags já encadeia build -> pré-voo -> render")
    spec, recipe, words, warns = montar_spec(c, a)
    cid = spec["id"]
    # Validar ANTES de criar a pasta e rollback se a persistência falhar: tentativa
    # falida não pode deixar pasta vazia envenenando o id (pasta "002" da rodada
    # guillaume bloqueava o --id C002 seguinte). Spec persistido (arquivo) nunca é removido.
    from core.cliplayout import remove_empty_clip_folder
    ref_pasta = _ref_pasta_build(c, cid, getattr(a, "name", "") or "")
    candidata = parse_clip_ref(c.root, ref_pasta).folder
    pre_existed = candidata.exists()
    try:
        from .helpers import _persistir_spec, validar_spec_estrito
        validar_spec_estrito(spec)
        out_dir = clip_dir(c, ref_pasta)
        # Spec SEMPRE persistido antes do pré-voo (_fontes/<v>/clip.json, -a/-b sem sobrescrever
        # entregue) — inclusive com --preflight-only, que continua sem renderizar.
        spec_p = _persistir_spec(c, spec, out_dir, getattr(a, "version", ""),
                                 recipe_name=recipe.get("name", ""), recipe_version=recipe.get("version", ""),
                                 recipe_encode=recipe.get("encode"))
    except BaseException:
        if not pre_existed:
            remove_empty_clip_folder(candidata)
        raise
    print(f"  spec: {spec_p}")
    bmd = _broll_md(out_dir, getattr(a, "version", ""), spec_p.parent)
    _preflight(c, spec, recipe, words, out_dir, a, broll_md=bmd, spec_dir=spec_p.parent)
    from core.cliplayout import layout_of as _lo_cli
    versao_render = spec_p.parent.name if _lo_cli(out_dir) == "novo" else getattr(a, "version", "")  # não realocar: a letra já foi alocada no _persistir_spec
    info = RD.render(c, spec, out_dir, dry=a.spec_only, version=versao_render, broll_md=bmd)
    for w in warns + info["warnings"]:
        print("  aviso:", w)
        logevt.warn(w)
    logevt.metric("dur_s", round(info["final_dur"], 3))
    logevt.artifact(info["mp4"], dry=bool(a.spec_only))
    print(f"{cid} ({a.name}): {info['recipe']} -> {info['mp4']} ({info['final_dur']:.1f}s)" + ("" if a.spec_only else f" em {info.get('wall_s')}s"))
    return {"id": cid, "nome": a.name, "receita": info["recipe"], "mp4": str(info["mp4"]), "spec": str(spec_p),
            "dur_s": round(info["final_dur"], 3), "avisos": len(warns) + len(info["warnings"]), "spec_only": bool(a.spec_only)}


def _broll_md(out_dir: Path, version: str, spec_dir: Path | None = None) -> Path | None:
    """`broll.md` da versão: `--version` manda; senão a pasta do `clip.json` (`_fontes/<v>/`). None se não existe (o clip.json manual segue valendo)."""
    from factories.edit import broll_plan
    cand = [broll_plan.path(out_dir, version)] if version else []
    if spec_dir is not None:
        cand.append(spec_dir / broll_plan.NOME)
    return next((p for p in cand if p.is_file()), None)


def cmd_render(a) -> None:
    """Renderiza um clip.json existente (opcionalmente com OUTRA receita: gera <receita>.mp4 ao lado)."""
    from factories.edit import render as RD, resolve as RS
    from core.cliplayout import clip_dir
    spec_path = Path(a.spec).resolve()
    from core.cliplayout import read_spec as _read_spec_cli
    spec = _read_spec_cli(spec_path)
    c = Campaign.find(a.campaign or spec["campaign"])
    _validar_version(getattr(a, "version", ""))
    cid = str(spec.get("id", ""))
    # Validar via cliplayout (aceita C01, 1, 001, "001 Título", caminho)
    try:
        cr = parse_clip_ref(c.root, cid)
        cid = f"C{cr.number:02d}"  # normaliza para C## para compatibilidade interna
    except SystemExit as e:
        raise SystemExit(f"clip.json sem id válido ({cid!r}): {e}")
    metadados = settings().naming.clipes["metadados"]
    if spec_path.parent.name == metadados:       # spec dentro de cortes/<id>/<metadados>/
        out_dir = RD.output_root(spec_path.parent).resolve()
    else:
        out_dir = clip_dir(c, cid).resolve()
    try:
        out_dir.relative_to(c.cortes.resolve())
    except ValueError:
        raise SystemExit(f"saída {out_dir} fora de {c.cortes}: --spec deve estar em cortes/<id>/{metadados}/")
    from factories.edit import recipe as R
    from core.policy import campaign_defaults, merge_recipe_overrides
    rec = R.load(a.recipe or spec["recipe"], merge_recipe_overrides(campaign_defaults(c), spec.get("overrides")))
    from core.atomicio import read_json as _rj
    words = RS.load_words(c, spec.get("episode", ""))
    wav = c.audio(spec.get("episode", ""))
    if "snap_report" not in spec and wav.exists() and not getattr(a, "no_snap", False):      # clip.json antigo: ajusta as emendas ao re-renderizar
        from factories.edit import seams
        _, idx0 = units_for(c, c.episode_id(spec.get("episode", "")))
        new, rep = seams.snap_segments(seams.Audio(wav), words, [tuple(s) for s in spec["segments"]], units=idx0.units)
        spec["segments_origem"], spec["segments"], spec["snap_report"] = spec["segments"], [list(s) for s in new], rep
        print("  emendas ajustadas ao vale de silêncio:", sum(1 for r in rep if r["acao"] != "-"), "emenda(s) mexida(s);", sum(1 for r in rep if r["ruim_depois"]), "com fala dos dois lados")
    # Antes do pré-voo (P0, rodada guillaume): template da campanha (só o que
    # falta — explícito do autor vence) e câmeras automáticas quando a receita
    # tem tracking e o spec está com cameras vazias. Mudou = spec regravado.
    _mudou_spec = False
    from core.policy import FilePolicy as _FP_render
    _tpl_render = _FP_render().load(c).clip_template
    if not _tpl_render.vazio():
        _aplic_render = _tpl_render.aplicar(spec)
        if _aplic_render:
            _mudou_spec = True
            logevt.step("template de clipe da campanha aplicado", clip=cid, campos=_aplic_render)
    if (rec.get("tracking", {}).get("enabled") and not spec.get("cameras")
            and not spec.get("no_camera") and spec.get("camera_decision") != "no_camera"):
        from factories.vision import autocam as _AC_render
        _janelas_auto, _warns_ac = _AC_render.detectar_janelas(
            RD.find_source(c, spec), [tuple(s) for s in spec["segments"]], rec,
            comando_manual=_AC_render.comando_manual_faces(c.name, spec=str(spec_path)))
        spec["cameras"] = _janelas_auto
        _mudou_spec = True
        print(f"  câmeras automáticas: {len(_janelas_auto)} janela(s) detectada(s) -> {spec_path}")
        for _w in _warns_ac[:5]:
            print("  aviso:", _w)
    if _mudou_spec:
        if spec_path.suffix == ".yaml":
            from core.yamlstrict import write_canonical as _wc_render
            _wc_render(spec_path, spec)
        else:
            write_json(spec_path, spec, indent=1)
    bmd = _broll_md(out_dir, getattr(a, "version", ""), spec_path.parent)
    _preflight(c, spec, rec, words, out_dir, a, broll_md=bmd, spec_dir=spec_path.parent)
    prova = bool(getattr(a, "contact_sheet", False))
    info = None
    if prova:
        from factories.edit import contact_sheet as CS
        info = CS.cached(spec_path.parent / "contact.jpg", spec, rec, bmd)
    if info is None:
        info = RD.render(c, spec, out_dir, recipe_name=a.recipe, version=getattr(a, "version", ""), broll_md=bmd,
                         contact_sheet=prova, contact_out=spec_path.parent / "contact.jpg" if prova else None)
    for w in info.get("warnings", []):
        print("  aviso:", w)
    if prova:
        if spec.get("music") and info.get("cache"):
            print("  aviso: prova visual reutilizada; música e sincronia precisam ser conferidas no clip-review")
        print(f"prova visual {'reutilizada (cache)' if info.get('cache') else 'gerada'} -> {info['contact_sheet']}")
        return {"receita": rec.get("name", a.recipe or spec["recipe"]), "contact_sheet": info["contact_sheet"],
                "cache": bool(info.get("cache")), "avisos": len(info.get("warnings", [])) + int(bool(spec.get("music") and info.get("cache")))}
    print(f"{info['recipe']} -> {info['mp4']} ({info['final_dur']:.1f}s) em {info.get('wall_s')}s")
    return {"receita": info["recipe"], "mp4": str(info["mp4"]), "dur_s": round(info["final_dur"], 3),
            "avisos": len(info["warnings"])}


def cmd_seams(a) -> None:
    """Mede (e grava) o ajuste das emendas ao vale de silêncio: a variante A/B vai sempre para cortes/<id>/<metadados>/clip-<versao>.json."""
    from factories.edit import seams, resolve as RS
    from core.cliplayout import clip_dir
    c = Campaign.find(a.campaign)
    clip = _validar_id(a.clip)
    metadados = settings().naming.clipes["metadados"]
    clip_folder = clip_dir(c, clip)
    meta_dir = clip_folder / metadados
    if not meta_dir.is_dir():
        raise SystemExit(f"{meta_dir} não existe: rode `clippia clip --campaign {c.name} --id {clip}` primeiro")
    from core.cliplayout import spec_path as _sp_cli, read_spec as _rs_cli2
    spec_path = _sp_cli(meta_dir)
    spec = _rs_cli2(spec_path)
    words = RS.load_words(c, spec.get("episode", ""))
    au = seams.Audio(c.audio(spec.get("episode", "")))
    segs = [tuple(s) for s in spec["segments"]]
    _, idx = units_for(c, c.episode_id(spec.get("episode", "")))
    new, rep = seams.snap_segments(au, words, segs, units=idx.units)
    thr = au.threshold()
    print(f"{a.clip}: piso de ruído {au.floor_db:.0f} dB, limite {thr:.0f} dB (emenda ruim = fala DOS DOIS lados do corte)")
    for r in rep:
        print(f"  emenda {r['emenda'] + 1}: fim/início {r['antes_db'][0]:.0f}/{r['antes_db'][1]:.0f} dB -> {r['depois_db'][0]:.0f}/{r['depois_db'][1]:.0f} dB "
              f"{'RUIM' if r['ruim_depois'] else 'ok  '} [{r['acao']}]")
    print(f"  emendas ruins: antes {sum(r['ruim_antes'] for r in rep)} -> depois {sum(r['ruim_depois'] for r in rep)} (de {len(rep)})")
    ver = _validar_version(getattr(a, "version", ""))
    if not ver:                                   # derivação automática: próxima letra livre em a-z
        usadas = {m.group(1) for p in meta_dir.glob("clip-*.json") if (m := re.fullmatch(r"clip-([a-z0-9]+)\.json", p.name))}
        ver = next((ch for ch in "abcdefghijklmnopqrstuvwxyz" if ch not in usadas), "")
        if not ver:
            raise SystemExit(f"sem versão livre a-z em {meta_dir}: use --version v1")
    spec2 = {**spec, "segments": [list(s) for s in new], "segments_origem": spec["segments"], "snap_report": rep}
    out = meta_dir / f"clip-{ver}.json"
    write_json(out, spec2, indent=1)
    print("  clip.json ajustado em", out)


def cmd_clip_score(a) -> None:
    """Scorecard do clipe pronto: fala, volume, gancho e ritmo visual contra docs/planejamento/03_estilo/metas.json -> <metadados>/<receita>.score.json."""
    from factories.edit import scorecard
    from core.cliplayout import scan_clips
    c = Campaign.find(a.campaign)
    metadados = settings().naming.clipes["metadados"]
    mp = PROJECT_ROOT / "docs" / "planejamento" / "03_estilo" / "metas.json"
    metas = {**read_json(mp), "_path": str(mp)}
    targets = []
    from core.cliplayout import parse_clip_ref
    alvo = parse_clip_ref(c.root, a.clip).folder if a.clip and not a.all else None          # aceita C20, 20, "020 m554"
    for cr in scan_clips(c.root):
        if alvo is not None and cr.folder != alvo:
            continue
        d = cr.folder
        for f in sorted(d.glob("*.mp4")):
            if achar_recipe(d / metadados, f.stem).exists() and (not a.recipe or f.stem == a.recipe):
                targets.append((d, f.stem))
    if not targets:
        raise SystemExit("nenhum clipe encontrado (use --clip C## [--recipe split-video-a] ou --all)")
    scores = []
    for d, rn in targets:
        r = _score_clip(c, d, rn, metas)
        print(f"\n{d.name}/{rn}:{r['dur_s']}s · {r['wpm']} palavras/min · {r['lufs_i']} LUFS · pico {r['true_peak_db']} dBTP · gancho {r['hook_features']} · maior intervalo visual {r['visual_gap_max_s']}s")
        for x in r["resultado"]:
            if x["status"] != "ok":
                print(f"   {x['status'].upper():5} {x['metrica']} = {x['valor']} (meta {x['meta']})")
        scores.append({"clip": d.name, "receita": rn, "dur_s": r["dur_s"], "wpm": r["wpm"], "lufs_i": r["lufs_i"],
                       "fora_da_meta": [{"metrica": x["metrica"], "valor": x["valor"], "meta": x["meta"]}
                                        for x in r["resultado"] if x["status"] != "ok"]})
    return {"clipes": scores}


def _post_targets(c: Campaign, a) -> list[Path]:
    """Pastas dos clipes pedidos (`--clip C##` ou `--all`), padrão de `scan_clips`+`parse_clip_number`."""
    if not getattr(a, "clip", "") and not getattr(a, "all", False):
        raise SystemExit("informe --clip C## ou --all")
    clip_number = parse_clip_number(a.clip) if getattr(a, "clip", "") else None
    if a.clip and clip_number is None:
        raise SystemExit(f"--clip {a.clip!r} inválido: use C## (ex.: C08)")
    targets = [cr.folder for cr in scan_clips(c.root)
               if not a.clip or cr.number == clip_number]
    if not targets:
        raise SystemExit("nenhum clipe encontrado (use --clip C## ou --all)")
    return targets


def _post_achado(nivel: str, codigo: str, caminho: str, msg: str) -> dict:
    return {"nivel": nivel, "codigo": codigo, "caminho": caminho, "msg": msg}


def _post_erros_str(achados: list[dict]) -> str:
    from core.findings import decide as _decide
    dec = _decide(achados or [], mode="post_build", domain="post")
    return "\n".join(f"  {f.code or 'post'}: {f.message}" for f in dec.errors)


def _post_recipe(spec: dict) -> dict:
    """Receita resolvida do spec para o fallback `base_tags` da semente; `{}` se não resolver (como em `post_io`)."""
    nome = spec.get("recipe")
    if not isinstance(nome, str) or not nome.strip():
        return {}
    try:
        from . import recipe as _recipe_mod
        return _recipe_mod.load(nome, spec.get("overrides"))
    except Exception:
        return {}


def _post_stale(post_contract, existente: dict, spec: dict, nome: str) -> list[dict]:
    try:
        return list(post_contract.stale(existente, spec))
    except SystemExit:
        raise
    except Exception as e:
        raise SystemExit(f"{nome}: post_invalido: post existente inválido para comparar com o spec vigente: "
                         f"{type(e).__name__}: {e}") from e


def cmd_pendencias(a) -> None:
    """Gera/regenera `_fontes/<v>/PENDENCIAS.md` (deterministico) para um clipe. Fonte: spec efetivo + broll.md + preflight.md + receita/campanha + post.yaml.
    Com --dry-run/--apply: executa a 1 passada mecanica (Fase 2) com relatorio antes/depois (whitelist: broll/camera/hook_payoff)."""
    from factories.edit.api import pendencias as PEND
    from core.cliplayout import promoted_clip, sole_version_spec, spec_path as _spec_path, version_dir as _version_dir
    c = Campaign.find(a.campaign)
    targets = _post_targets(c, a)
    dry_run = bool(getattr(a, "dry_run", False))
    aplicar = bool(getattr(a, "apply", False))
    out = []
    for clip_folder in targets:
        versao = getattr(a, "version", "") or ""
        spec_path_in = None
        # resolve versao/spec: explicita, promovida, versao unica, ou ultima com spec
        if versao:
            spec_path_in = _spec_path(_version_dir(clip_folder, versao))
        else:
            promovido = promoted_clip(clip_folder)
            if promovido is not None:
                spec_path_in = promovido[0]
            else:
                unica = sole_version_spec(clip_folder)
                if unica is not None:
                    spec_path_in = unica
                else:
                    # legado: spec direto em _fontes/
                    fonts = clip_folder / settings().naming.clipes["metadados"]
                    for nome in ("clip.yaml", "clip.json"):
                        legado = fonts / nome
                        if legado.is_file():
                            spec_path_in = legado
                            break
                    if spec_path_in is None:
                        # pega a ultima versao com spec
                        versoes = sorted([p.name for p in fonts.iterdir() if p.is_dir() and ((p / "clip.yaml").is_file() or (p / "clip.json").is_file())]) if fonts.is_dir() else []
                        if not versoes:
                            raise SystemExit(f"{clip_folder.name}: sem spec em _fontes/ para gerar PENDENCIAS.md")
                        versao = versoes[-1]
                        spec_path_in = _spec_path(_version_dir(clip_folder, versao))
        # version label: se spec esta no flat _fontes/ (legado), nao inventar "a"
        fonts = clip_folder / settings().naming.clipes["metadados"]
        if spec_path_in is not None and Path(spec_path_in).parent == fonts:
            versao = ""
        elif spec_path_in is not None and not versao:
            versao = Path(spec_path_in).parent.name

        if dry_run or aplicar:
            antes_estado = PEND.gerar(c=c, clip_folder=clip_folder, version=versao, spec_path_in=spec_path_in)
            print(f"== {clip_folder.name} v{antes_estado.get('version')} ==")
            print(f"antes: {antes_estado.get('status')} | pronto_para_revisao_humana={'sim' if (antes_estado.get('gate') or {}).get('pronto_para_revisao_humana') else 'nao'} | proxima_acao={antes_estado.get('proxima_acao')}")
            res = PEND.aplicar_execucao(c=c, clip_folder=clip_folder, version=versao, spec_path_in=spec_path_in, dry_run=dry_run)
            plano = res.get("plano") or {}
            print(f"plano ({'dry-run' if dry_run else 'apply'}): aplicaveis={plano.get('resumo', {}).get('aplicaveis', 0)} pendentes={plano.get('resumo', {}).get('pendentes', 0)} ignoradas={plano.get('resumo', {}).get('ignoradas', 0)}")
            for ac in (plano.get("acoes") or []):
                ev = ac.get("evidencia") or {}
                alvo = ev.get("n") if ac.get("tipo") == "broll" else ac.get("tipo")
                print(f"  - [{ac.get('status')}] {ac.get('tipo')} {alvo}: {ac.get('motivo')}")
                if ac.get("antes") is not None or ac.get("depois") is not None:
                    print(f"      antes={ac.get('antes')} depois={ac.get('depois')}")
            if dry_run:
                print("execucao: dry-run (nenhuma escrita)")
                estado = antes_estado
            else:
                estado = res.get("estado_depois") or antes_estado
                aplicadas = [x for x in (res.get("aplicadas") or []) if x.get("execucao") == "aplicado"]
                erros = res.get("erros") or []
                print(f"depois: {estado.get('status')} | pronto_para_revisao_humana={'sim' if (estado.get('gate') or {}).get('pronto_para_revisao_humana') else 'nao'} | proxima_acao={estado.get('proxima_acao')}")
                print(f"aplicadas={len(aplicadas)} erros={len(erros)} pendencias_md={res.get('pendencias_md')}")
                for ap in aplicadas:
                    print(f"  * aplicado {ap.get('tipo')}: {ap.get('motivo')} -> {ap.get('arquivo_alvo')}")
                for er in erros:
                    print(f"  ! erro {er.get('tipo')}: {er.get('erro')}")
            out.append({"clip": clip_folder.name, "version": (estado or {}).get("version"), "status": (estado or {}).get("status"),
                        "pronto_para_revisao_humana": bool(((estado or {}).get("gate") or {}).get("pronto_para_revisao_humana")),
                        "proxima_acao": (estado or {}).get("proxima_acao"), "dry_run": dry_run, "apply": aplicar,
                        "pendencias_md": (res.get("pendencias_md") if (dry_run or aplicar) else (estado or {}).get("pendencias_md")),
                        "execucao": res.get("resumo") if (dry_run or aplicar) else None})
            continue

        estado = PEND.gerar_e_gravar(c=c, clip_folder=clip_folder, version=versao, spec_path_in=spec_path_in)
        pmd = estado.get("pendencias_md")
        gate = estado.get("gate", {})
        print(f"{clip_folder.name} v{estado.get('version')}: {estado.get('status')} | pronto_para_revisao_humana={'sim' if gate.get('pronto_para_revisao_humana') else 'nao'} | proxima_acao={estado.get('proxima_acao')} -> {pmd}")
        for ch in gate.get("checks", []):
            if not ch.get("ok"):
                print(f"  - {ch['id']}: {ch.get('motivo')} (fonte: {ch.get('fonte')})")
        out.append({"clip": clip_folder.name, "version": estado.get("version"), "status": estado.get("status"),
                    "pronto_para_revisao_humana": bool(gate.get("pronto_para_revisao_humana")), "proxima_acao": estado.get("proxima_acao"),
                    "pendencias_md": pmd, "gate": gate})
    return {"clipes": out}

def _spec_versao_handoff(clip_folder: Path, versao: str) -> Path:
    """Spec do handoff: mesma cadeia do cmd_pendencias (explícita -> promovida -> única ->
    legado flat -> última com spec), com recusa nomeada se a versão pedida não tem spec."""
    from core.cliplayout import promoted_clip, sole_version_spec, spec_path as _sp, version_dir as _vd
    if versao:
        p = _sp(_vd(clip_folder, versao))
        if not p.is_file():
            raise SystemExit(f"{clip_folder.name}: sem spec na versão {versao!r} (_fontes/{versao}/)")
        return p
    promovido = promoted_clip(clip_folder)
    if promovido is not None:
        return promovido[0]
    unica = sole_version_spec(clip_folder)
    if unica is not None:
        return unica
    fontes = clip_folder / settings().naming.clipes["metadados"]
    for nome in ("clip.yaml", "clip.json"):
        legado = fontes / nome
        if legado.is_file():
            return legado
    versoes = sorted([p.name for p in fontes.iterdir() if p.is_dir()
                      and ((p / "clip.yaml").is_file() or (p / "clip.json").is_file())]) if fontes.is_dir() else []
    if not versoes:
        raise SystemExit(f"{clip_folder.name}: sem spec em _fontes/ para gerar o pacote handoff")
    return _sp(_vd(clip_folder, versoes[-1]))


def cmd_handoff(a) -> dict:
    """Spec já montado -> pacote handoff (OTIO/FCPXML + SRT + roteiro), sem renderizar."""
    from core.cliplayout import read_spec as _read_spec_h
    from factories.edit import handoff as HO
    from factories.edit import handoff_formats as HF
    from factories.edit import handoff_gate as HG
    from factories.edit import handoff_recipe as HR
    from factories.edit import recipe as recipe_mod
    from factories.edit import resolve as RS
    from core.policy import campaign_defaults, merge_recipe_overrides
    c = Campaign.find(a.campaign)
    _validar_version(getattr(a, "version", ""))
    cr = parse_clip_ref(c.root, a.clip)
    spec_path_h = _spec_versao_handoff(cr.folder, getattr(a, "version", "") or "")
    spec = _read_spec_h(spec_path_h)
    if not spec.get("recipe"):
        raise SystemExit(f"{spec_path_h}: spec sem recipe; o handoff precisa da receita (velocidade/canvas/fps)")
    recipe, avisos_receita = HR.receita_vencedora(
        spec, spec_path_h.parent,
        lambda ov: recipe_mod.load(spec["recipe"],
                                   merge_recipe_overrides(campaign_defaults(c), ov)))
    HO.validar_v1(spec, recipe)
    words = RS.load_words(c, spec.get("episode", ""))
    src_spec = Path(str(spec.get("source") or ""))
    source = src_spec if src_spec.is_file() else sources.caminho(c, spec.get("episode", ""))
    if not Path(source).is_file():
        raise SystemExit(f"fonte do episódio não encontrada: {source} (spec episode={spec.get('episode')!r})")
    if getattr(a, "episode", "") not in ("", "episodio") and str(a.episode) != str(spec.get("episode") or ""):
        print(f"  aviso: --episode {a.episode!r} difere do episódio do spec ({spec.get('episode')!r}); usando o do spec")

    avisos = list(avisos_receita)
    avisos.append("Caminho principal no Kdenlive: importar o .otio (suporte nativo >= 25.04)")
    avisos.append("B-roll entra na V2 do .otio; no .fcpxml fica fora (adapter FCPX achata lanes)")

    broll_files: list[Path] = []
    if spec.get("broll"):
        from factories.edit.broll_resolve import resolve_broll_file
        resolvidos = []
        for b in spec["broll"]:
            f = resolve_broll_file(str(b.get("file", "")), c, cr.folder, spec.get("episode", ""))
            if not Path(f).is_file():
                raise SystemExit(f"B-roll ausente: {f}")
            resolvidos.append({**b, "file": str(f)})
            broll_files.append(Path(f))
        spec = {**spec, "broll": resolvidos}

    music_file = None
    _rm = recipe.get("music") or {}
    music_id = str((spec.get("music") or {}).get("file", "")) if isinstance(spec.get("music"), dict) else ""
    if not music_id and _rm.get("enabled") and _rm.get("file"):
        music_id = str(_rm["file"])  # mesma precedência do render (render.py:871)
    if music_id:
        cand = recipe_mod.resolve_path(music_id, c)
        if Path(cand).is_file():
            music_file = str(cand)
            avisos.append("música resolvida, mas fora dos projetos (só referência no roteiro)")
        else:
            avisos.append(f"música do spec não resolvida ({music_id}); entra só como referência, sem trilha")

    pacote = HO.montar_pacote(spec, words, recipe, music_file=music_file, avisos=tuple(avisos))
    clip_id = pacote["clip_id"] or f"C{cr.number:03d}"
    outdir = spec_path_h.parent
    arquivos = [f"{clip_id}.otio", f"{clip_id}.fcpxml", "legendas.srt", "roteiro-kdenlive.md"]
    # Lib/adapter e probes nomeados ANTES de montar conteúdo (erro limpo, nada escrito).
    HF._import_otio()
    dur_fonte = HG.duracao_nomeada(Path(source))
    durs_broll = [HG.duracao_nomeada(p) for p in broll_files]
    avisos_gate = HG.validar_contra_midias(pacote, dur_fonte, durs_broll)
    for _rot, _path in [("fonte", Path(source))] + [("B-roll", p) for p in broll_files]:
        _av = HG.streams_aviso(_path, _rot)
        if _av:
            avisos_gate.append(_av)
    if avisos_gate:
        pacote = {**pacote, "avisos": list(pacote["avisos"]) + avisos_gate}
    # Todos os conteúdos em memória antes do primeiro write — nunca pacote parcial.
    conteudos = {
        f"{clip_id}.otio": HF.conteudo_otio(pacote, source, broll_files=broll_files,
                                            source_duration_s=dur_fonte, broll_durations_s=durs_broll),
        f"{clip_id}.fcpxml": HF.conteudo_fcpxml(pacote, source, source_duration_s=dur_fonte),
        "legendas.srt": HO.render_srt(pacote["captions"]),
        "roteiro-kdenlive.md": HO.roteiro_md(pacote, arquivos),
    }
    HG.publicar_pacote(outdir, conteudos)
    for nome in arquivos:
        print(f"  {outdir / nome}")
    return {"clipe": cr.folder.name, "pasta": str(outdir), "arquivos": arquivos}


def cmd_broll_status(a) -> None:
    """Diagnostico deterministico por slot (PRD broll-integracao-fluxo Fase 1): cruza broll.md x manifesto/arquivo x preflight."""
    from factories.edit.api import broll_diag as BD
    from core.cliplayout import promoted_clip, sole_version_spec, spec_path as _spec_path, version_dir as _version_dir
    c = Campaign.find(a.campaign)
    targets = _post_targets(c, a)
    out = []
    for clip_folder in targets:
        versao = getattr(a, "version", "") or ""
        spec_path_in = None
        if versao:
            spec_path_in = _spec_path(_version_dir(clip_folder, versao))
        else:
            promovido = promoted_clip(clip_folder)
            if promovido is not None:
                spec_path_in = promovido[0]
            else:
                unica = sole_version_spec(clip_folder)
                if unica is not None:
                    spec_path_in = unica
                else:
                    fonts = clip_folder / settings().naming.clipes["metadados"]
                    for nome in ("clip.yaml", "clip.json"):
                        legado = fonts / nome
                        if legado.is_file():
                            spec_path_in = legado
                            break
                    if spec_path_in is None:
                        versoes = sorted([p.name for p in fonts.iterdir() if p.is_dir() and ((p / "clip.yaml").is_file() or (p / "clip.json").is_file())]) if fonts.is_dir() else []
                        if not versoes:
                            raise SystemExit(f"{clip_folder.name}: sem spec em _fontes/ para diagnosticar broll")
                        versao = versoes[-1]
                        spec_path_in = _spec_path(_version_dir(clip_folder, versao))
        fonts = clip_folder / settings().naming.clipes["metadados"]
        if spec_path_in is not None and Path(spec_path_in).parent == fonts:
            versao = ""
        elif spec_path_in is not None and not versao:
            versao = Path(spec_path_in).parent.name
        diag = BD.diagnosticar(c=c, clip_folder=clip_folder, version=versao, spec_path_in=spec_path_in)
        r = diag.get("resumo") or {}
        print(f"{clip_folder.name} v{diag.get('version')}: slots={r.get('total',0)} ok_limpo={r.get('ok_limpo',0)} logo_nao_conferido={r.get('logo_nao_conferido',0)} pendente={r.get('pendente',0)} asset_faltando={r.get('asset_faltando',0)} nao_revisado={r.get('nao_revisado',0)} ia={r.get('ia',0)} sensivel={r.get('sensivel',0)}")
        for s in diag.get("slots") or []:
            evid = s.get("evidencia") or {}
            frames = evid.get("frames_jpg") or "-"
            credit = evid.get("credit") or "-"
            print(f"  - n={s.get('n')} {s.get('inicio')}-{s.get('fim')}s palavra=\"{s.get('palavra','')}\" plano={s.get('status_plano')} => {s.get('classificacao')} | {s.get('motivo')}")
            print(f"    arquivo={s.get('arquivo') or '-'} resolvido={s.get('arquivo_resolvido') or '-'} frames={frames} credit={credit}")
        if diag.get("plano_invalido"):
            inv = diag["plano_invalido"]
            print(f"  - plano_invalido: {inv.get('msg')}")
        if not diag.get("plano_existe"):
            print("  - (sem broll.md)")
        out.append(diag)
    return {"clipes": out}

def _post_ai_context(c, episode: str, provider: str, session_limit: int):
    """(client, catalog, run_dir) para geração IA; levanta se IA indisponível (catálogo/chave ausentes)."""
    from datetime import datetime as _dt
    from core.llm_setup import make_client
    client, catalog, key = make_client(c, session_limit=int(session_limit or 30), provider=provider or "nvidia")
    if not key:
        raise RuntimeError("chave de IA ausente")
    run_dir = c.runs / f"_postbuild_{_dt.now().strftime('%Y%m%d')}"
    run_dir.mkdir(parents=True, exist_ok=True)
    return client, catalog, run_dir


def _post_gerar_conteudo(c, d: Path, nome: str, spec: dict, spec_path: Path, versao: str, words: list,
                         existente: dict | None, episode: str, provider: str, session_limit: int) -> tuple[dict | None, list[dict], str]:
    """Tenta IA primeiro; em indisponibilidade/erro de runtime cai para determinístico.
    Retorna (post, achados, via) onde via='ia'|'deterministico'."""
    from datetime import datetime as _dt
    from core.hashing import sha1_file
    from core.policy import FilePolicy
    from . import post as post_contract, post_io
    policy = FilePolicy().load(c)

    ai_erro = None
    try:
        from factories.agents.swarm import postpack
        client, catalog, run_dir = _post_ai_context(c, episode, provider, session_limit)
        novo, _info = postpack._ai_generate(c, nome, spec, spec_path, d, spec.get("episode") or episode,
                                             client, catalog, run_dir, print, existente)
        return novo, [], "ia"
    except SystemExit as e:
        if "reprovado pelo código" in str(e) and "após 1 reparo" in str(e):
            raise
        ai_erro = e
    except Exception as e:
        ai_erro = e
    if ai_erro is not None:
        print(f"  [{nome}] IA indisponível ({type(ai_erro).__name__}: {ai_erro}); fallback determinístico")

    from factories.edit import recipe as _recipe_mod
    recipe = {}
    rname = spec.get("recipe")
    if isinstance(rname, str) and rname.strip():
        try:
            recipe = _recipe_mod.load(rname, spec.get("overrides"))
        except Exception:
            recipe = {}
    base = {"versao": versao, "clip_json": spec_path.name, "clip_json_sha1": sha1_file(spec_path)}
    semeado = post_contract.seed(spec, policy, words=list(words or []),
                                 creditos=list((existente or {}).get("creditos") or []), base=base,
                                 agora=_dt.now().isoformat(timespec="seconds"), recipe=recipe, gerado_por="render")
    achados = post_contract.validate(semeado, policy)
    return semeado, achados, "deterministico"


def cmd_post_build(a) -> None:
    """Cria/atualiza `_fontes/post.yaml` + `post.md` derivado (contrato post/1) a partir do spec vigente.

    Motor: IA primeiro (creator/postpack, NVIDIA), fallback determinístico (seed/seo.compose) quando a IA
    estiver indisponível/der erro (chave ausente, catálogo ausente, timeout, budget, rede, etc.). Fallback nunca
    trava o fluxo por erro recuperável de IA.

    Sem post: gera conteúdo (IA primeiro, fallback determinístico). Com post existente:
    - `origem=usuario` ou edição manual (conteudo_sha1 diverge): nunca sobrescreve conteúdo sem `--regen`;
      sem `--regen` só atualiza a base (`refresh_base`) preservando o texto.
    - `origem=ia`: preserva sem `--regen` (re-deriva só `.md` quando necessário; para texto novo use `--regen`).
    - `origem=render`: `--refresh` re-semeia stale (IA primeiro, fallback determinístico); sem `--refresh`
      atualiza base se editado/manual ou reporta stale.
    - `--regen` (explícito): regenera conteúdo (IA primeiro, fallback determinístico) para qualquer origem.

    Validate com ERRO recusa listando `codigo: msg` e não grava nada.
    """
    from datetime import datetime as _dt
    from core.hashing import sha1_file
    from core.policy import FilePolicy
    from core.findings import decide as _decide_post
    from core.cliplayout import read_spec as _rs_post
    from . import post as post_contract, post_io, resolve as RS

    c = Campaign.find(a.campaign)
    policy = FilePolicy().load(c)
    refresh = bool(getattr(a, "refresh", False))
    regen = bool(getattr(a, "regen", False))
    provider = str(getattr(a, "provider", "nvidia") or "nvidia")
    session_limit = int(getattr(a, "session_limit", 30) or 30)
    episode = str(getattr(a, "episode", "episodio") or "episodio")
    done = []
    for d in _post_targets(c, a):
        nome = d.name
        # Ajuste autoral explícito (--titulo/--visibilidade/--legenda-curta): caminho oficial
        # sem --regen; funciona também sem spec vigente (MP4 manual do Concat).
        _titulo = getattr(a, "titulo", None) or None
        _vis = getattr(a, "visibilidade", None) or None
        _leg = getattr(a, "legenda_curta", None) or None
        autoral = _titulo is not None or _vis is not None or _leg is not None
        if autoral and regen:
            raise SystemExit(f"{nome}: --titulo/--visibilidade/--legenda-curta conflita com --regen "
                             "(o ajuste autoral nao regenera o texto; use um ou outro)")
        vig = post_io.vigente(d)
        if vig is None:
            if autoral and post_io.post_path(d).is_file():
                existente_m = post_io.load_post(d)
                novo_m = post_io.apply_authoral(existente_m, titulo=_titulo, visibilidade=_vis, legenda_curta=_leg)
                ach_m = post_contract.validate(novo_m, policy)
                dec_m = _decide_post(ach_m, mode="post_build", domain="post")
                if dec_m.errors:
                    raise SystemExit(f"{nome}: post invalido, nada gravado:\n{_post_erros_str(ach_m)}")
                post_io.save_post(d, novo_m)
                r = post_io.write_md(d, novo_m)
                done.append({"clip": nome, "acao": "ajuste_autoral", "post": str(post_io.post_path(d)),
                             "post_md": str(d / "post.md"), "post_md_escrito": bool(r.get("escrito"))})
                print(f"{nome}: ajuste autoral aplicado (sem spec vigente) + post.md derivado")
                continue
            raise SystemExit(f"{nome}: sem versao vigente (nenhum clip.yaml/clip.json promovido ou único em _fontes/)")
        versao, spec_path = vig
        spec = _rs_post(spec_path)
        try:
            words = RS.load_words(c, spec.get("episode", episode))
        except (OSError, KeyError, ValueError, TypeError):
            words = []  # sem transcript utilizável: a semente usa os campos SEO do spec quando presentes
        ppath = post_io.post_path(d)
        if not ppath.is_file():
            post_, achados, via = _post_gerar_conteudo(c, d, nome, spec, spec_path, versao, words, None, episode, provider, session_limit)
            dec_post = _decide_post(achados or [], mode="post_build", domain="post")
            if post_ is None or dec_post.errors:
                detalhe = _post_erros_str(achados or []) or "  post_invalido: semente recusada pela validação"
                raise SystemExit(f"{nome}: post invalido, nada gravado:\n{detalhe}")
            post_io.save_post(d, post_)
            for f in dec_post.warnings:
                print(f"  aviso: [{f.code or 'post'}] {f.path or ''}: {f.message}")
            r = post_io.write_md(d, post_)
            if not r.get("escrito") and r.get("motivo") == "post_md_manual":
                print(f"  aviso: [post_md_manual] post.md manual (sem cabecalho valido) nao foi tocado: {d / 'post.md'}")
            done.append({"clip": nome, "acao": "criado", "post": str(ppath),
                         "post_md": str(d / "post.md"), "post_md_escrito": bool(r.get("escrito")), "via": via})
            print(f"{nome}: {ppath} + post.md derivado ({via})")
            continue
        existente = post_io.load_post(d)
        origem = existente.get("origem") or {}
        gerado = origem.get("gerado_por", "")
        divergente = post_contract.conteudo_sha1(existente) != origem.get("conteudo_sha1")
        if autoral:
            # 1 comando: aplica o campo, recomputa conteudo_sha1/base, re-deriva o .md e
            # PRESERVA a origem (ia continua ia) — sem --regen, sem IA, qualquer origem.
            novo = post_io.apply_authoral(existente, titulo=_titulo, visibilidade=_vis, legenda_curta=_leg,
                                          spec=spec, versao=versao, spec_path=spec_path)
            ach_novo = post_contract.validate(novo, policy)
            dec_novo = _decide_post(ach_novo, mode="post_build", domain="post")
            if dec_novo.errors:
                raise SystemExit(f"{nome}: post invalido, nada gravado:\n{_post_erros_str(ach_novo)}")
            post_io.save_post(d, novo)
            r = post_io.write_md(d, novo)
            if not r.get("escrito") and r.get("motivo") == "post_md_manual":
                print(f"  aviso: [post_md_manual] post.md manual (sem cabecalho valido) nao foi tocado: {d / 'post.md'}")
            done.append({"clip": nome, "acao": "ajuste_autoral", "post": str(ppath),
                         "post_md": str(d / "post.md"), "post_md_escrito": bool(r.get("escrito"))})
            print(f"{nome}: ajuste autoral aplicado (origem {gerado or 'ausente'} preservada) + post.md derivado")
            continue
        if regen:
            # Regen explícito: permitido para qualquer origem (IA primeiro, fallback determinístico).
            post_, achados, via = _post_gerar_conteudo(c, d, nome, spec, spec_path, versao, words, existente, episode, provider, session_limit)
            dec_post = _decide_post(achados or [], mode="post_build", domain="post")
            if post_ is None or dec_post.errors:
                detalhe = _post_erros_str(achados or []) or "  post_invalido: semente recusada pela validação"
                raise SystemExit(f"{nome}: post invalido, nada gravado:\n{detalhe}")
            post_io.save_post(d, post_)
            r = post_io.write_md(d, post_)
            if not r.get("escrito") and r.get("motivo") == "post_md_manual":
                print(f"  aviso: [post_md_manual] post.md manual (sem cabecalho valido) nao foi tocado: {d / 'post.md'}")
            done.append({"clip": nome, "acao": "regen", "post": str(ppath),
                         "post_md": str(d / "post.md"), "post_md_escrito": bool(r.get("escrito")), "via": via})
            print(f"{nome}: {ppath} regenerado ({via}) + post.md derivado")
            continue
        if gerado == "ia":
            raise SystemExit(f"{nome}: post de origem ia nao e tocado pelo post-build; "
                             "se so falta o .md, rode `swarm post` (sem `--regen` re-deriva so o `.md` do cache); "
                             "para ajustar titulo/visibilidade/legenda sem regenerar, use "
                             "`post-build --titulo '<novo>' --visibilidade public`; "
                             "para gerar texto novo, use `swarm post --regen` ou `post-build --regen`")
        if refresh:
            if gerado != "render":
                raise SystemExit(f"{nome}: --refresh so em origem render (atual: {gerado or 'ausente'}); nada alterado")
            if divergente:
                raise SystemExit(f"{nome}: edicao manual detectada (conteudo_sha1 divergente); "
                                 "--refresh nao sobrescreve — rode post-build sem --refresh para atualizar a base")
            ach_stale = _post_stale(post_contract, existente, spec, nome)
            if not ach_stale:
                r = post_io.write_md(d, existente)
                print(f"{nome}: nada a fazer (post vigente)")
                if not r.get("escrito") and r.get("motivo") == "post_md_manual":
                    print(f"  aviso: [post_md_manual] post.md manual (sem cabecalho valido) nao foi tocado: {d / 'post.md'}")
                done.append({"clip": nome, "acao": "nada_a_fazer", "post": str(ppath),
                             "post_md": str(d / "post.md"), "post_md_escrito": bool(r.get("escrito"))})
                continue
            # stale de origem render: re-gera conteúdo (IA primeiro, fallback determinístico)
            post_, achados, via = _post_gerar_conteudo(c, d, nome, spec, spec_path, versao, words, existente, episode, provider, session_limit)
            dec_post = _decide_post(achados or [], mode="post_build", domain="post")
            if post_ is None or dec_post.errors:
                detalhe = _post_erros_str(achados or []) or "  post_invalido: semente recusada pela validação"
                raise SystemExit(f"{nome}: post invalido, nada gravado:\n{detalhe}")
            post_io.save_post(d, post_)
            r = post_io.write_md(d, post_)
            if not r.get("escrito") and r.get("motivo") == "post_md_manual":
                print(f"  aviso: [post_md_manual] post.md manual (sem cabecalho valido) nao foi tocado: {d / 'post.md'}")
            done.append({"clip": nome, "acao": "resemeado", "post": str(ppath),
                         "post_md": str(d / "post.md"), "post_md_escrito": bool(r.get("escrito")), "via": via})
            print(f"{nome}: {ppath} re-semeado do spec vigente + post.md derivado ({via})")
            continue
        # Sem --refresh/--regen: valida o existente; edição manual preserva conteúdo via refresh_base.
        try:
            ach_val = post_contract.validate(existente, policy)
        except Exception as e:
            raise SystemExit(f"{nome}: post invalido, nada gravado:\n  post_invalido: {type(e).__name__}: {e}") from e
        dec_val = _decide_post(ach_val, mode="post_build", domain="post")
        if dec_val.errors:
            raise SystemExit(f"{nome}: post invalido, nada gravado:\n{_post_erros_str(ach_val)}")
        ach_stale = _post_stale(post_contract, existente, spec, nome)
        dec_stale = _decide_post(ach_stale, mode="post_build", domain="post")
        stale_erros = dec_stale.errors
        if divergente or (gerado == "usuario" and stale_erros):
            novo = post_io.refresh_base(existente, spec, versao, spec_path)
            ach_novo = post_contract.validate(novo, policy)
            dec_novo = _decide_post(ach_novo, mode="post_build", domain="post")
            if dec_novo.errors:
                raise SystemExit(f"{nome}: post invalido, nada gravado:\n{_post_erros_str(ach_novo)}")
            post_io.save_post(d, novo)
            r = post_io.write_md(d, novo)
            acao = "base_atualizada"
        else:
            r = post_io.write_md(d, existente)
            acao = "stale" if stale_erros else "ok"
            for f in ach_stale:
                print(f"  aviso: [{f.get('codigo', 'post_stale')}] {f.get('caminho', '')}: {f.get('msg', '')}")
        if not r.get("escrito") and r.get("motivo") == "post_md_manual":
            print(f"  aviso: [post_md_manual] post.md manual (sem cabecalho valido) nao foi tocado: {d / 'post.md'}")
        done.append({"clip": nome, "acao": acao, "post": str(ppath),
                     "post_md": str(d / "post.md"), "post_md_escrito": bool(r.get("escrito"))})
        print(f"{nome}: {ppath} ({acao}) + post.md derivado")
    return {"clipes": done, "total": len(done)}


def cmd_post_check(a) -> None:
    """Só leitura: confere `_fontes/post.yaml` + `post.md` derivado contra a política e o spec vigente.

    Por clipe: sem post ⇒ ERRO `post_ausente`; `validate` + `stale` (sem vigente ⇒ ERRO
    `sem_versao_vigente`) + `post.md` ≠ `render_md(post)` em bytes ⇒ ERRO `post_md_divergente`;
    `conteudo_sha1` divergente ⇒ AVISO `post_json_editado`. Qualquer ERRO ⇒ `SystemExit` com o resumo.
    """
    from core.policy import FilePolicy
    from core.findings import decide as _decide
    from . import post_io

    c = Campaign.find(a.campaign)
    policy = FilePolicy().load(c)
    resultados = []
    for d in _post_targets(c, a):
        nome = d.name
        achados = post_io.check_post(d, policy)
        dec = _decide(achados, mode="post_check", domain="post")
        for f in achados:
            print(f"  {f.get('nivel', ''):5} {nome}: [{f.get('codigo', 'post')}] {f.get('msg', '')}")
        resultados.append({"clip": nome,
                           "achados": achados,
                           "erros": len(dec.errors),
                           "avisos": len(dec.warnings)})
    total_erros = sum(r["erros"] for r in resultados)
    if total_erros:
        linhas = "\n".join(f"  {r['clip']}: {f.get('codigo', 'post')}: {f.get('msg', '')}"
                             for r in resultados for f in r["achados"] if f.get("nivel") == "ERRO")
        raise SystemExit(f"post-check: {total_erros} ERRO(s):\n{linhas}")
    return {"clipes": resultados, "total": len(resultados)}
def cmd_post_seo(a) -> None:
    """DEPRECADO: alias de `post-build` (não gera mais `seo.md`)."""
    print("DEPRECADO: use post-build")
    return cmd_post_build(a)


def cmd_validate(a) -> None:
    """Valida receitas e clip.json contra os schemas (recipe/1, clip/1). Não escreve nada. Campo desconhecido = AVISO; tipo/obrigatório/valor = ERRO."""
    import json
    from . import recipe as R, validar as V
    from core.cliplayout import read_spec as _rs_val
    achados: list[tuple[str, dict]] = []
    alvos = 0
    if a.recipe:
        names = [a.recipe]
    elif a.all or not a.spec:
        names = R.recipe_names()
    else:
        names = []
    for n in names:
        alvos += 1
        achados += [(f"receita {n}", f) for f in V.validate_recipe(R.load(n))]
    specs: list[Path] = []
    if a.spec:
        specs = [Path(a.spec)]
    elif a.all and a.campaign:
        c = Campaign.find(a.campaign)
        meta = settings().naming.clipes["metadados"]
        from core.cliplayout import scan_clips, spec_path as _sp_val
        specs = sorted((_sp_val(cr.folder / meta) for cr in scan_clips(c.root)), key=lambda p: str(p))
    for sp_ in specs:
        alvos += 1
        achados += [(f"clip {sp_.parent.parent.name}", f) for f in V.validate_clip(_rs_val(sp_) if sp_.exists() else json.loads(sp_.read_text(encoding="utf-8-sig")))]
    erros = [x for x in achados if x[1]["nivel"] == "ERRO"]
    print(f"validate: {alvos} alvo(s), {len(erros)} ERRO, {len(achados) - len(erros)} AVISO")
    for onde, f in achados:
        print(f"  {f['nivel']:5} {onde}: {V.fmt(f)}")
    if erros:
        raise SystemExit(1)
    return {"alvos": alvos, "erros": len(erros), "avisos": len(achados) - len(erros)}


def cmd_recipe(a) -> None:
    """Sem nome: lista as receitas (raiz e variantes, com a descrição). Com nome: a receita RESOLVIDA (mãe + variante + presets), o lugar único para ver o que ela faz."""
    import json
    from core.naming import RECIPE_ALIASES, canonical
    from . import recipe as R
    names = R.recipe_names()
    if not a.name:
        for n in names:
            raw = R._read(n)
            print(f"{n:34} {'variante de ' + raw['extends'] if raw.get('extends') else 'raiz':30} {raw.get('descricao', '')[:70]}")
        return {"receitas": names}
    nome = canonical(a.name)
    r = R.load(a.name)
    raw = R._read(nome)
    antigo = [k for k, v in RECIPE_ALIASES.items() if v == nome]
    print(f"# {nome} - " + (f"variante de {raw['extends']} (remove: {raw.get('remove', [])})" if raw.get("extends") else "raiz")
          + (f" - nome antigo: {', '.join(antigo)}" if antigo else ""))
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return {"receita": nome, "extends": raw.get("extends")}


def _validar_clip_ref(valor: str) -> str:
    """Referência de clipe: C01, c1, 1, 001, '001 Título', caminho. Nunca separador perigoso."""
    v = str(valor or "").strip()
    if not v or v in (".", "..") or ".." in Path(v).parts or "/" in v or "\\" in v:
        raise SystemExit(f"--clip {valor!r} inválido: use C01, 1, 001 ou '001 Título'")
    return v


def cmd_clip_rename(a) -> None:
    """Renomeia a pasta do clipe (apenas layout novo: NNN Título).
    - Só usuário roda; diário em .clippia/renames/<ts>.jsonl
    - --from-title: usa clip.json.title como novo título
    - Rename atômico (.tmp + rename), 3 tentativas WinError 5/32
    - Atualiza tracking.md se houver caminho velho (confirmação separada)
    """
    from core.cliplayout import parse_clip_ref, clip_dir, safe_title, folder_name
    c = Campaign.find(a.campaign)
    clip_ref = _validar_clip_ref(a.clip)
    
    # Resolver a pasta atual
    cr = parse_clip_ref(c.root, clip_ref)
    if cr.layout != "novo":
        raise SystemExit("clip-rename só funciona no layout novo (NNN Título). Pasta legada C## não é renomeada.")
    
    old_folder = cr.folder
    if not old_folder.exists():
        raise SystemExit(f"pasta do clipe não existe: {old_folder}")
    
    # Determinar novo título
    if a.from_title:
        # Ler clip.json da versão atual (última versão em _fontes/)
        metadados = settings().naming.clipes["metadados"]
        fontes_dir = old_folder / metadados
        from core.cliplayout import spec_path as _sp_tit, read_spec as _rs_tit
        clip_json_path = None
        # Procurar spec (clip.yaml novo / clip.json legado) na versão mais recente
        for v_dir in sorted(fontes_dir.glob("*"), reverse=True):
            if v_dir.is_dir():
                cand = _sp_tit(v_dir)
                if cand.exists():
                    clip_json_path = cand
                    break
        if not clip_json_path:
            # Fallback: spec na raiz de _fontes (legado)
            cand = _sp_tit(fontes_dir)
            if cand.exists():
                clip_json_path = cand
        if not clip_json_path:
            raise SystemExit("spec (clip.yaml/clip.json) não encontrado para extrair título")
        spec = _rs_tit(clip_json_path)
        new_title = spec.get("title", "").strip()
        if not new_title:
            raise SystemExit("clip.json não tem title preenchido")
    else:
        if not a.new_title:
            raise SystemExit("informe --new-title ou use --from-title")
        new_title = a.new_title.strip()
    
    new_title_safe = safe_title(new_title)
    if not new_title_safe:
        raise SystemExit("título resultante vazio após sanitização")
    
    # Nova pasta: mesmo número, novo título
    new_folder_name = folder_name(cr.number, new_title_safe)
    new_folder = old_folder.parent / new_folder_name
    
    if new_folder.exists():
        raise SystemExit(f"pasta de destino já existe: {new_folder}")
    
    if old_folder == new_folder:
        print("Nada a fazer: título já é o mesmo")
        return
    
    # Diário de renames
    rename_log_dir = c.interno / "renames"
    rename_log_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    log_file = rename_log_dir / f"{ts}.jsonl"
    
    log_entry = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "campaign": c.name,
        "clip_number": cr.number,
        "old_folder": old_folder.name,
        "new_folder": new_folder.name,
        "old_title": cr.title,
        "new_title": new_title_safe,
        "from_title_flag": a.from_title
    }
    
    # Rename atômico com retry (WinError 5/32 = acesso negado / arquivo em uso)
    max_attempts = 3
    for attempt in range(max_attempts):
        try:
            # Usar nome temporário para rename atômico
            tmp_name = f"{new_folder_name}.tmp.{attempt}"
            tmp_folder = old_folder.parent / tmp_name
            old_folder.rename(tmp_folder)
            tmp_folder.rename(new_folder)
            break
        except OSError as e:
            if attempt == max_attempts - 1:
                raise SystemExit(f"falha ao renomear após {max_attempts} tentativas: {e}")
            time.sleep(0.5 * (attempt + 1))
    else:
        raise SystemExit("falha ao renomear")
    
    # Escrever diário
    with log_file.open("a", encoding="utf-8") as f:
        f.write(json.dumps(log_entry, ensure_ascii=False) + "\n")
    
    # Atualizar tracking.md se solicitado
    if a.update_tracking:
        tracking_path = c.tracking_path
        if tracking_path.exists():
            content = tracking_path.read_text(encoding="utf-8")
            # Substituir referências à pasta antiga
            old_ref = f"cortes/{old_folder.name}"
            new_ref = f"cortes/{new_folder.name}"
            if old_ref in content:
                confirm = input(f"Atualizar tracking.md? Substituir '{old_ref}' por '{new_ref}'? [s/N] ").strip().lower()
                if confirm == "s":
                    content = content.replace(old_ref, new_ref)
                    write_text(tracking_path, content)
                    print("tracking.md atualizado")
                else:
                    print("tracking.md não alterado (confirmação negada)")
            else:
                print("tracking.md não contém referência à pasta antiga")
        else:
            print("tracking.md não encontrado")

    print(f"Renomeado: {old_folder.name} -> {new_folder.name}")
    print(f"Diário: {log_file}")


def _load_latest_plan(c: Campaign) -> MG.MigrationPlan:
    """Carrega o plano de migração mais recente salvo."""
    mig_dir = c.interno / "migracoes"
    if not mig_dir.exists():
        raise SystemExit(f"Nenhuma migração anterior encontrada em {mig_dir}. Rode o dry-run primeiro.")
    plans = sorted(mig_dir.glob("*/plano.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not plans:
        raise SystemExit(f"Nenhum plano salvo em {mig_dir}. Rode o dry-run primeiro.")
    from core.atomicio import read_json
    data = read_json(plans[0])
    # Reconstrói o objeto MigrationPlan
    plan = MG.MigrationPlan(campaign=data["campaign"], timestamp=data["timestamp"])
    plan.plan_sha1 = data["plan_sha1"]
    for cp_data in data["clips"]:
        legacy_folder = Path(cp_data["legacy_folder"])
        new_folder = Path(cp_data["new_folder"])
        cp = MG.ClipMigrationPlan(
            legacy_folder=legacy_folder,
            legacy_number=cp_data["legacy_number"],
            new_folder=new_folder,
            new_number=cp_data["new_number"],
            new_title=cp_data["new_title"],
            legacy_title="",
        )
        for f_data in cp_data["files"]:
            lf = MG.LegacyFile(
                src=legacy_folder / f_data["src"],
                rel_legacy=f_data["src"],
                sha1=f_data["sha1"],
                size=f_data["size"],
                is_json=f_data["src"].endswith(".json"),
                recipe_stem=None,
                version_letter=None,
            )
            nf = MG.NewFile(
                dst=new_folder / f_data["dst"],
                rel_new=f_data["dst"],
                sha1=f_data["sha1"],
                size=f_data["size"],
                version_dir="",
                kind="",
            )
            cp.files.append((lf, nf))
        cp.orphans = [MG.LegacyFile(
            src=legacy_folder / o, rel_legacy=o, sha1="", size=0, is_json=False
        ) for o in cp_data["orphans"]]
        cp.warnings = cp_data.get("warnings", [])
        cp.errors = cp_data.get("errors", [])
        plan.clips.append(cp)
        plan.total_legacy_files += len(cp.files)
        plan.total_new_files += len(cp.files)
        plan.total_orphans += len(cp.orphans)
    return plan


def cmd_cortes_migrate(a) -> None:
    """Migra clipes do layout legado (C##) para o novo (NNN Título).

    Dry-run obrigatório (padrão). Aplicação só com --apply --confirm <sha1_do_plano>.
    --rollback <timestamp> para desfazer. --check conta pastas legadas.
    """
    c = Campaign.find(a.campaign)

    # --check: só conta pastas legadas
    if a.check:
        count = MG.count_legacy_clips(c)
        print(f"{c.name}: {count} pasta(s) legada(s) em {c.cortes}")
        return {"campaign": c.name, "legacy_clips": count}

    # --rollback: desfaz migração anterior
    if a.rollback:
        ts = a.rollback.strip()
        if not re.fullmatch(r"\d{8}-\d{6}", ts):
            raise SystemExit(f"--rollback espera timestamp no formato YYYYMMDD-HHMMSS, recebeu {ts!r}")
        result = MG.rollback_migration(c, ts)
        print(f"Rollback de {ts}: {result}")
        return result

    # --apply: carrega o plano mais recente salvo
    if a.apply:
        plan = _load_latest_plan(c)
        print(f"\n=== CARREGANDO PLANO SALVO: {c.name} ===")
        print(f"Timestamp: {plan.timestamp}")
        print(f"Plano SHA1: {plan.plan_sha1}")
        print(f"Clipes a migrar: {len(plan.clips)}")

        if not a.confirm:
            raise SystemExit("--apply requer --confirm <sha1_do_plano> (o SHA1 de 8 chars mostrado acima)")
        if a.confirm != plan.plan_sha1:
            raise SystemExit(f"--confirm {a.confirm!r} não confere com o plano salvo ({plan.plan_sha1}).")

        # Executa migração
        print("\n=== EXECUTANDO MIGRAÇÃO ===")
        result = MG.execute_migration(c, plan, plan.timestamp, apply=True)

        print(f"\nClipes processados: {result['clips_processed']}")
        print(f"Arquivos movidos: {result['files_moved']}")
        print(f"JSONs reescritos: {result['files_rewritten']}")
        print(f"Órfãos movidos: {result['orphans_moved']}")
        if result['errors']:
            print(f"Erros: {len(result['errors'])}")
            for e in result['errors']:
                print(f"  {e}")
        if result['warnings']:
            print(f"Avisos: {len(result['warnings'])}")
            for w in result['warnings']:
                print(f"  {w}")

        print(f"\nDiário: {c.interno / 'migracoes' / plan.timestamp / 'diario.jsonl'}")
        print(f"Originais de JSONs reescritos: {c.interno / 'migracoes' / plan.timestamp / 'originais'}")

        return {"applied": True, "result": result, "diary": str(c.interno / "migracoes" / plan.timestamp / "diario.jsonl")}

    # Dry-run / plano (padrão)
    clip_ref = a.clip.strip() if a.clip else None
    plan = MG.build_migration_plan(c, clip_ref)

    # Mostra o plano
    print(f"\n=== PLANO DE MIGRAÇÃO: {c.name} ===")
    print(f"Timestamp: {plan.timestamp}")
    print(f"Plano SHA1: {plan.plan_sha1}")
    print(f"Clipes a migrar: {len(plan.clips)}")
    print(f"Arquivos legados: {plan.total_legacy_files}")
    print(f"Arquivos novos: {plan.total_new_files}")
    print(f"Órfãos: {plan.total_orphans}")
    print()

    for cp in plan.clips:
        print(f"  C{cp.legacy_number:02d} -> {cp.new_folder.name} ({len(cp.files)} arquivos, {len(cp.orphans)} órfãos)")
        if a.verbose:
            for lf, nf in cp.files:
                print(f"    {lf.rel_legacy} -> {nf.rel_new} [{lf.sha1[:8]}]")
            for lf in cp.orphans:
                print(f"    [ÓRFÃO] {lf.rel_legacy} -> _nao-classificados/")
        if cp.warnings:
            for w in cp.warnings:
                print(f"    AVISO: {w}")
        if cp.errors:
            for e in cp.errors:
                print(f"    ERRO: {e}")

    # Verifica tracking.md
    tracking_refs = MG.check_tracking_md(c, plan)
    if tracking_refs:
        print(f"\n  tracking.md contém referências a pastas legadas que serão migradas:")
        for ref in tracking_refs:
            print(f"    {ref}")
        print("  (Reescrita de tracking.md requer confirmação separada)")

    # Salva plano para referência
    plan_dir = c.interno / "migracoes" / plan.timestamp
    plan_dir.mkdir(parents=True, exist_ok=True)
    plan_file = plan_dir / "plano.json"
    from core.atomicio import write_json
    write_json(plan_file, {
        "campaign": plan.campaign,
        "timestamp": plan.timestamp,
        "plan_sha1": plan.plan_sha1,
        "clips": [
            {
                "legacy_number": cp.legacy_number,
                "new_number": cp.new_number,
                "new_title": cp.new_title,
                "legacy_folder": str(cp.legacy_folder),
                "new_folder": str(cp.new_folder),
                "files": [
                    {"src": lf.rel_legacy, "dst": nf.rel_new, "sha1": lf.sha1, "size": lf.size}
                    for lf, nf in cp.files
                ],
                "orphans": [lf.rel_legacy for lf in cp.orphans],
                "warnings": cp.warnings,
                "errors": cp.errors,
            }
            for cp in plan.clips
        ],
    }, indent=1)
    print(f"\nPlano salvo em: {plan_file}")

    print("\n[DRY-RUN] Nenhuma alteração foi feita. Use --apply --confirm <sha1> para executar.")
    return {"dry_run": True, "plan_sha1": plan.plan_sha1, "plan_file": str(plan_file)}


def cmd_clip_variants(a) -> None:
    """Valida variants.yaml e gera spec+preflight por variante em slot de teste (_fontes/_tests/<id>/).
    --render <id>: render explícito do slot (não promovido). --promote <id>: promove vencedor como versão canônica nova.
    """
    from factories.edit import variants as VAR
    c = Campaign.find(a.campaign)
    clip_id = _normalizar_id(c, a.clip)
    cr = parse_clip_ref(c.root, clip_id)
    clip_folder = cr.folder
    if not clip_folder.is_dir():
        raise SystemExit(f"pasta do clipe não encontrada: {clip_folder} (clip={clip_id})")
    if a.file:
        variants_path = Path(a.file)
        if not variants_path.is_absolute():
            variants_path = (Path.cwd() / variants_path).resolve()
    else:
        meta = settings().naming.clipes["metadados"]
        variants_path = clip_folder / meta / "variants.yaml"

    init = bool(getattr(a, "init", False))
    render_id = str(getattr(a, "render_variant", "") or "").strip()
    promote_id = str(getattr(a, "promote", "") or "").strip()
    if render_id and promote_id:
        raise SystemExit("use --render ou --promote (um por vez; ações explícitas)")
    if init and (render_id or promote_id):
        raise SystemExit("--init não combina com --render/--promote (init só gera o variants.yaml template)")
    if (getattr(a, "ignore_preflight", False) or getattr(a, "ignore_broll", False)) and not promote_id:
        raise SystemExit("--ignore-preflight/--ignore-broll só valem com --promote")

    if init:
        from core.cliplayout import read_spec as _read_spec
        from factories.edit import post_io as _post_io
        vig = _post_io.vigente(clip_folder)
        if vig is None:
            raise SystemExit(f"sem spec vigente para {clip_folder.name}: rode `clippia clip ...` antes (--init precisa de um spec vigente como base)")
        _versao, spec_path = vig
        spec = _read_spec(spec_path)
        post = _post_io.load_post(clip_folder) or {}
        caption = str((post.get("conteudo") or {}).get("caption") or post.get("caption") or "")
        episode = c.episode_id(str(spec.get("episode") or getattr(a, "episode", "") or ""))
        doc = VAR.bootstrap_from_spec(
            spec,
            campaign=c.name,
            episode=episode,
            clip_id=clip_id,
            name=str(spec.get("name") or spec.get("nome") or clip_folder.name),
            moment=str(spec.get("moment_id") or spec.get("moment") or ""),
            post_caption=caption,
            split_first=int(getattr(a, "split_first", 1) or 1),
        )
        if variants_path.exists() and not bool(getattr(a, "force", False)):
            raise SystemExit(f"variants.yaml já existe: {variants_path} (use --force para sobrescrever)")
        variants_path.parent.mkdir(parents=True, exist_ok=True)
        from core.yamlstrict import write_canonical as _write_canonical
        _write_canonical(variants_path, doc)
        print(f"variants template: {variants_path}")
        print("  origem: spec vigente", spec_path)
        print("  payoff (defaults):", ", ".join(doc["defaults"]["payoff_segments"]))
        print("  first_second (A/B inicial):", ", ".join(doc["variants"][0]["first_second"]))
        print("  PREENCHER antes de usar como teste real: promise_1s/payoff_proof/context_ok e diferenciar hook/first_second da variante B.")
        print("  próximo passo: edite o arquivo e rode `clippia clip-variants --campaign {} --clip {}` para gerar specs+preflight.".format(c.name, clip_id))
        return {"clip": clip_folder.name, "variants": str(variants_path), "init": True, "spec_origem": str(spec_path)}

    if not variants_path.is_file():
        raise SystemExit(f"variants.yaml não encontrado: {variants_path}")
    doc = VAR.load(variants_path)

    if render_id:
        info = VAR.render_test_variant(c, doc, variants_path, clip_folder=clip_folder, variant_id=render_id)
        print(f"variant {render_id}: render de teste (não promovido)")
        print(f"  slot: {info.get('slot')}")
        print(f"  mp4: {info.get('mp4')}")
        print(f"  sha1: {info.get('mp4_sha1', '')}")
        for item in (info.get("mp4_cache") or []):
            print(f"  cache anterior: {item.get('sha1')} -> {item.get('cache')}")
        for w in info.get("warnings", []) or []:
            print("  aviso:", w)
        return {"clip": clip_folder.name, "variant": render_id, "slot": info.get("slot"), "mp4": str(info.get("mp4")), "mp4_sha1": info.get("mp4_sha1"), "promoted": False}

    if promote_id:
        info = VAR.promover_vencedor(c, doc, variants_path, clip_folder=clip_folder, variant_id=promote_id,
                                     ignore_preflight=bool(getattr(a, "ignore_preflight", False)),
                                     ignore_broll=bool(getattr(a, "ignore_broll", False)))
        print(f"variant {promote_id}: promovida como versão canônica {info.get('version_canonica')} (nova letra, sem sobrescrever entregue)")
        print(f"  spec: {info.get('spec_path')}")
        print(f"  mp4: {info.get('mp4')}")
        print(f"  sha1: {info.get('mp4_sha1', '')}")
        for w in info.get("warnings", []) or []:
            print("  aviso:", w)
        return {"clip": clip_folder.name, "variant": promote_id, "version_canonica": info.get("version_canonica"), "mp4": str(info.get("mp4")), "mp4_sha1": info.get("mp4_sha1"), "promoted": True}

    trace = VAR.gerar_specs_preflight(c, doc, variants_path, clip_folder=clip_folder)
    print(f"variants: {variants_path}")
    print(f"clip: {clip_folder.name}  receita={trace.get('recipe')}  episodio={trace.get('episode')}")
    print(f"trace: {trace.get('trace_path')}")
    for r in trace.get("resultados", []):
        pf = r.get("preflight", {})
        status = pf.get("status", "?")
        promo = r.get("promocao") or {}
        test = r.get("test_render") or {}
        extra = ""
        if promo.get("version_canonica"):
            extra += f" promovida={promo['version_canonica']}"
        if test.get("mp4_sha1"):
            extra += f" test_sha1={str(test['mp4_sha1'])[:12]}"
        if r.get("viewer_effect") or r.get("promise_1s"):
            extra += f" viewer_effect={r.get('viewer_effect','')} promise_1s={r.get('promise_1s','')!r}"
        print(f"  - {r['id']}: spec={r.get('spec_path','')} preflight={r.get('preflight_path','')} [{status}]{extra}")
        for msg in (r.get("broll_avisos") or []):
            print(f"    AVISO broll: {msg}")
        if r.get("erro"):
            print(f"    ERRO: {r['erro']}")
    return {
        "clip": clip_folder.name,
        "trace": trace.get("trace_path"),
        "variantes": [
            {
                "id": r["id"],
                "spec": r.get("spec_path"),
                "preflight": r.get("preflight_path"),
                "status": r.get("preflight", {}).get("status"),
                "test_render": (r.get("test_render") or {}).get("mp4_sha1", ""),
                "promovida": (r.get("promocao") or {}).get("version_canonica", ""),
                **({"viewer_effect": r.get("viewer_effect", ""), "promise_1s": r.get("promise_1s", "")} if (r.get("viewer_effect") or r.get("promise_1s")) else {}),
            }
            for r in trace.get("resultados", [])
        ],
    }


def register(sub) -> None:
    sp = sub.add_parser("recipe", help="lista receitas ou mostra uma resolvida")
    add_campaign_args(sp); sp.set_defaults(fn=cmd_recipe, campaign=None)
    sp.add_argument("name", nargs="?", default="", help="ex.: podcasts/cheio/titulo (aceita nome antigo)")
    sp = sub.add_parser("validate", help="valida receitas e clip.json (schemas)")
    add_campaign_args(sp); sp.set_defaults(fn=cmd_validate, campaign=None)
    sp.add_argument("--recipe", default="", help="uma receita (ex.: podcasts/cheio/limpa)")
    sp.add_argument("--spec", default="", help="um clip.json")
    sp.add_argument("--all", action="store_true", help="as 12 receitas; com --campaign, também todos os clip.json dela")
    sp = sub.add_parser("post-seo", help="(deprecado) alias de post-build: gera _fontes/post.yaml + post.md dos clipes")
    add_campaign_args(sp); sp.set_defaults(fn=cmd_post_seo)
    sp.add_argument("--clip", default="", help="id do clipe, ex.: C01")
    sp.add_argument("--all", action="store_true", help="todos os clipes com clip.json")
    sp.add_argument("--refresh", action="store_true", help="(alias) só origem render stale; padrão: como post-build")
    sp.add_argument("--regen", action="store_true", help="(alias) regenera conteúdo (IA primeiro, fallback determinístico)")
    sp.add_argument("--provider", default="nvidia", choices=("nvidia", "openrouter"), help="(alias) provedor de IA; indisponível => fallback determinístico")
    sp.add_argument("--session-limit", type=int, default=30, help="(alias) limite de requisições de IA")
    sp.add_argument("--titulo", default=None, help="(alias) ajuste autoral do título (sem --regen; recomputa conteudo_sha1)")
    sp.add_argument("--visibilidade", default=None, choices=("private", "unlisted", "public"), help="(alias) ajuste autoral da visibilidade do YouTube")
    sp.add_argument("--legenda-curta", default=None, help="(alias) ajuste autoral da legenda curta")
    sp = sub.add_parser("post-build", help="gera/atualiza _fontes/post.yaml + post.md derivado dos clipes")
    add_campaign_args(sp); sp.set_defaults(fn=cmd_post_build)
    sp.add_argument("--clip", default="", help="id do clipe, ex.: C08")
    sp.add_argument("--all", action="store_true", help="todos os clipes com versão vigente")
    sp.add_argument("--refresh", action="store_true", help="só origem render stale: re-semeia do spec vigente (ia/usuario recusados)")
    sp.add_argument("--regen", action="store_true", help="regenera conteúdo (IA primeiro, fallback determinístico); com post de origem ia/usuario exige esta flag explícita para sobrescrever")
    sp.add_argument("--provider", default="nvidia", choices=("nvidia", "openrouter"), help="provedor de IA (padrão nvidia); indisponível/erro => fallback determinístico")
    sp.add_argument("--session-limit", type=int, default=30, help="limite de requisições de IA nesta sessão (padrão 30)")
    sp.add_argument("--titulo", default=None, help="ajuste autoral do título: atualiza o campo, recomputa conteudo_sha1/base, preserva a origem e re-deriva o post.md (sem --regen, sem IA; ex.: --titulo 'LeBron SUCKS #DoubleCoverage')")
    sp.add_argument("--visibilidade", default=None, choices=("private", "unlisted", "public"), help="ajuste autoral da visibilidade do YouTube (mesma régua de --titulo)")
    sp.add_argument("--legenda-curta", default=None, help="ajuste autoral da legenda curta (mesma régua de --titulo)")
    sp = sub.add_parser("post-check", help="só leitura: confere _fontes/post.yaml + post.md contra política e spec vigente")
    add_campaign_args(sp); sp.set_defaults(fn=cmd_post_check)
    sp.add_argument("--clip", default="", help="id do clipe, ex.: C08")
    sp.add_argument("--all", action="store_true", help="todos os clipes da campanha")
    sp = sub.add_parser("clip"); add_campaign_args(sp); sp.set_defaults(fn=cmd_clip)
    sp.add_argument("--name", default="", help="nome descritivo (vai no clip.json e nomeia a pasta nova: `004 Focus on my eyes`; pasta existente nunca é renomeada)")
    sp.add_argument("--id", default="", help="id do clipe no formato C## (ex.: C005; aceita 005 ou 5 e normaliza para C005); padrão: próximo livre")
    sp.add_argument("--recipe", default="podcasts/interludio/simples")
    g = sp.add_mutually_exclusive_group(required=True)
    g.add_argument("--moment", help="id do momento (ex.: m003); requer --run")
    g.add_argument("--units", help="uA-uB[,uC-uD] (ex.: u0412-u0420,u0430-u0430)")
    g.add_argument("--segs", help='trechos manuais de origem "a-b,c-d"')
    sp.add_argument("--run"); sp.add_argument("--hook", default=""); sp.add_argument("--title", default="")
    sp.add_argument("--say", action="append", default=[], help='"frase=caminho.png" (pop quando a frase é dita)')
    sp.add_argument("--version", default="", help="letra da versão: gera standard-b.mp4 etc. na raiz do clipe")
    sp.add_argument("--cards", default="", help="JSON com os itens de split_cards/1 (receita split-cards)"); sp.add_argument("--cta", default="", help="pergunta de comentário do post (inglês, termina em ?)")
    sp.add_argument("--preroll-video", default="", help="vídeo de fundo do pré-roll (caminho ou asset:sha12); sem ele não há pré-roll")
    sp.add_argument("--preroll-voice", default="", help="arquivo de voz/TTS do pré-roll (toca antes do episódio)")
    sp.add_argument("--preroll-dur", type=float, default=3.0, help="duração do pré-roll em s (padrão 3.0)")
    sp.add_argument("--preroll-start", type=float, default=0.0, help="início no vídeo de fundo do pré-roll (s, padrão 0)")
    sp.add_argument("--preroll-volume", type=float, default=1.0, help="volume da voz do pré-roll (padrão 1.0)")
    sp.add_argument("--preroll-says", default="", help="frase falada no pré-roll; se omitida e --preroll-guest/--preroll-topic dados, compõe a frase This is what <guest> talked about <topic>.")
    sp.add_argument("--preroll-guest", default="", help="convidado do episódio (para compor a frase do pré-roll)")
    sp.add_argument("--preroll-topic", default="", help="assunto do clipe (para compor a frase do pré-roll)")
    sp.add_argument("--no-camera", action="store_true"); sp.add_argument("--no-snap", action="store_true", help="não leva as emendas ao vale de silêncio")
    sp.add_argument("--preflight-only", action="store_true", help="só monta o roteiro e os achados (preflight.md), sem renderizar")
    sp.add_argument("--escopo", choices=["completo", "roteiro"], default="completo", help="roteiro: pula os findings de material de B-roll (achados do plano, planner e broll_source) — gate antes do broll_plan; conflitos/preroll/photo/seams seguem no gate; completo: pré-voo inteiro. Só vale com --preflight-only (render/clip direto força completo)")
    sp.add_argument("--ignore-preflight", action="store_true", help="renderiza mesmo com ERRO no pré-voo (não libera a trava de B-roll)")
    sp.add_argument("--ignore-broll", action="store_true", help="libera só a trava de B-roll (lacuna, teto, gancho, emenda); decisão explícita do usuário")
    sp.add_argument("--strict", action="store_true", help="em --preflight-only, sai com codigo != 0 quando houver ERRO")
    sp.add_argument("--render", action="store_true", help="explícito: encadeia build -> câmeras automáticas -> pré-voo -> render (é o padrão sem --preflight-only/--spec-only)")
    sp.add_argument("--spec-only", action="store_true", help="monta tudo e valida, sem renderizar")
    sp = sub.add_parser("render"); add_campaign_args(sp); sp.set_defaults(fn=cmd_render)
    sp.add_argument("--spec", required=True); sp.add_argument("--recipe"); sp.set_defaults(campaign=None)
    sp.add_argument("--preflight-only", action="store_true"); sp.add_argument("--ignore-preflight", action="store_true"); sp.add_argument("--ignore-broll", action="store_true"); sp.add_argument("--no-snap", action="store_true")
    sp.add_argument("--escopo", choices=["completo", "roteiro"], default="completo", help="roteiro: pula os findings de material de B-roll (achados do plano, planner e broll_source) — gate antes do broll_plan; conflitos/preroll/photo/seams seguem no gate; completo: pré-voo inteiro. Só vale com --preflight-only (render/clip direto força completo)")
    sp.add_argument("--strict", action="store_true", help="em --preflight-only, sai com codigo != 0 quando houver ERRO")
    sp.add_argument("--version", default="", help="letra da versão: gera <receita>-<letra>.mp4 na raiz do clipe")
    sp.add_argument("--contact-sheet", action="store_true", help="prova visual 540 px em _fontes/<v>/contact.jpg; sem MP4/loudnorm; reutiliza se só music mudou")
    sp = sub.add_parser("seams"); add_campaign_args(sp); sp.set_defaults(fn=cmd_seams)
    sp.add_argument("--clip", required=True, help="id do clipe, ex.: C01"); sp.add_argument("--version", default="", help="versão da variante A/B (padrão: próxima letra livre; use v1, a, b...)")
    sp = sub.add_parser("clip-score"); add_campaign_args(sp); sp.set_defaults(fn=cmd_clip_score)
    sp.add_argument("--clip", default=""); sp.add_argument("--recipe", default="", help="nome do arquivo sem .mp4 (ex.: split-video-a)"); sp.add_argument("--all", action="store_true")
    sp = sub.add_parser("clip-pendencias", help="gera/regenera _fontes/<v>/PENDENCIAS.md (derivado, deterministico) para um clipe")
    add_campaign_args(sp); sp.set_defaults(fn=cmd_pendencias)
    sp.add_argument("--clip", default=""); sp.add_argument("--version", default="", help="versao do spec (padrão: promovida/única/última)"); sp.add_argument("--all", action="store_true")
    g = sp.add_mutually_exclusive_group()
    g.add_argument("--dry-run", action="store_true", help="lista a 1 passada mecanica (Fase 2) sem escrever nada")
    g.add_argument("--apply", action="store_true", help="aplica a 1 passada mecanica (Fase 2, whitelist) e regenera PENDENCIAS.md")
    sp = sub.add_parser("handoff", help="(semi-pronto OTIO/FCPXML+SRT+roteiro a partir do spec, sem renderizar)")
    add_campaign_args(sp); sp.set_defaults(fn=cmd_handoff)
    sp.add_argument("--clip", required=True, help="id do clipe (ex.: C009, 9, '009 Título')")
    sp.add_argument("--version", default="", help="versao do spec (padrão: promovida/única/última)")
    sp = sub.add_parser("clip-broll-status", help="diagnostico deterministico por slot de B-roll (broll.md x manifesto/arquivo x preflight)")
    add_campaign_args(sp); sp.set_defaults(fn=cmd_broll_status)
    sp.add_argument("--clip", default=""); sp.add_argument("--version", default="", help="versao do spec (padrao: promovida/unica/ultima)"); sp.add_argument("--all", action="store_true")
    sp = sub.add_parser("clip-variants", help="gera spec+preflight por variante A/B (slots de teste; render/promoção explícitos)")
    add_campaign_args(sp); sp.set_defaults(fn=cmd_clip_variants)
    sp.add_argument("--clip", required=True, help="id do clipe (ex.: C009, 9, '009 Título')")
    sp.add_argument("--file", default="", help="caminho do variants.yaml (padrão: <clipe>/_fontes/variants.yaml)")
    sp.add_argument("--init", action="store_true", help="gera variants.yaml (template) a partir do spec vigente; não sobrescreve sem --force")
    sp.add_argument("--force", action="store_true", help="com --init: sobrescreve variants.yaml existente")
    sp.add_argument("--split-first", type=int, default=1, metavar="N", help="com --init: quantos segmentos iniciais viram first_second (padrão 1); resto = payoff")
    sp.add_argument("--render", dest="render_variant", default="", metavar="VARIANT_ID", help="render explícito de UMA variante no slot de teste (não promovido)")
    sp.add_argument("--promote", default="", metavar="VARIANT_ID", help="promove vencedor como versão canônica nova (sem sobrescrever entregue)")
    sp.add_argument("--ignore-preflight", action="store_true", help="só com --promote: ignora ERRO de preflight (não libera trava de B-roll)")
    sp.add_argument("--ignore-broll", action="store_true", help="só com --promote: libera só trava de B-roll")
    sp = sub.add_parser("clip-rename", help="renomeia a pasta do clipe (layout novo: NNN Título)")
    add_campaign_args(sp); sp.set_defaults(fn=cmd_clip_rename)
    sp.add_argument("--clip", required=True, help="id do clipe (ex.: C01, 1, 001, '001 Título')")
    g = sp.add_mutually_exclusive_group(required=True)
    g.add_argument("--new-title", default="", help="novo título para a pasta")
    g.add_argument("--from-title", action="store_true", help="usa clip.json.title como novo título")
    sp.add_argument("--update-tracking", action="store_true", help="atualiza tracking.md se houver referência à pasta antiga (pede confirmação)")

    sp = sub.add_parser("cortes-migrate", help="migra clipes do layout legado (C##) para novo (NNN Título)")
    add_campaign_args(sp); sp.set_defaults(fn=cmd_cortes_migrate)
    sp.add_argument("--clip", default="", help="id de um clipe específico (ex.: C01); omitido = todos")
    sp.add_argument("--apply", action="store_true", help="aplica a migração (padrão: dry-run)")
    sp.add_argument("--confirm", default="", help="SHA1 do plano (8 chars) para confirmar --apply")
    sp.add_argument("--rollback", default="", help="timestamp da migração para desfazer (YYYYMMDD-HHMMSS)")
    sp.add_argument("--check", action="store_true", help="só conta pastas legadas na campanha")
    sp.add_argument("--verbose", action="store_true", help="mostra mapeamento arquivo a arquivo no dry-run")

    sp = sub.add_parser("clip-review", help="registra aprovação/rejeição de uma saída (somente usuário)")
    add_campaign_args(sp)
    sp.set_defaults(fn=RV.cmd_clip_review)
    sp.add_argument("--clip", required=True, help="id do clipe (ex.: C01, 1, '001 Título')")
    sp.add_argument("--saida", required=True, help="saída (ex.: simple-plus, simple-plus-a)")
    sp.add_argument("--estado", required=True, choices=["aprovado", "rejeitado"], help="estado da saída")
    sp.add_argument("--motivo", action="append", default=[], help="motivo de rejeição (obrigatório se --estado rejeitado)")
    sp.add_argument("--nota", default="", help="nota livre (obrigatória com motivo 'outro')")
    sp.add_argument(
        "--fx", action="append", default=[], help="rótulo por efeito: fxNN=aceito ou fxNN=rejeitado:motivo"
    )
    sp.add_argument(
        "--faltou", action="append", default=[], help="efeito faltante: unit:palavra:familia"
    )
    sp.add_argument("--reindex", action="store_true", help="regenera .clippia/avaliacao/revisoes.jsonl")
