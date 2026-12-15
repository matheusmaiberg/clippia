"""Comando `clip-audit`: pré-voo + clip-score + auditoria do spec -> errors/1 (e feedback para `find`)."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

from core import log as logevt
from core.atomicio import append_jsonl, read_json, read_jsonl, write_json, write_text
from core.cliargs import add_campaign_args
from core.naming import canonical
from core.paths import Campaign
from core.policy import FilePolicy
from core.settings import load as settings
from factories.edit import recipe as R
from core.cliplayout import clip_dir, parse_clip_ref, promoted_clip, read_spec, spec_path

from . import audit


def _cfg(c: Campaign) -> dict[str, Any]:
    from core import campaign_cfg
    return campaign_cfg.load(c)


def _input(c: Campaign, value: str, flag: str) -> Path | None:
    """Input opcional: nome relativo dentro da campanha; caminho absoluto ou '..' é ERRO."""
    if not value:
        return None
    p = Path(value)
    if p.is_absolute() or p.drive or ".." in p.parts or "/" in value or "\\" in value:
        raise SystemExit(f"{flag} não aceita caminho ({value!r}); use um nome relativo dentro da campanha")
    return c.root / p


def _subjects(cfg: dict[str, Any], policy) -> list[str]:
    vals = [str(x) for x in policy.falantes] + [str(x) for x in cfg.get("falantes") or []]
    al = cfg.get("speaker_aliases") or {}
    vals += [str(x) for x in al.values()] if isinstance(al, dict) else []
    return list(dict.fromkeys(v.strip() for v in vals if v.strip()))


def _resolve_inputs(c: Campaign, a, fonts: Path, spec: dict[str, Any], spec_hint: Path | None = None) -> tuple[Path, Path, Path, Path, str]:
    """(spec, receita, preflight, score, rn) a partir dos artefatos já gravados pelo clip/render."""
    spec_escolhido = _input(c, a.spec, "--spec")
    recipe_path, rn = None, ""
    recipe_dirs = [spec_hint.parent] if spec_hint and spec_hint.parent != fonts else []
    if spec_escolhido is None:
        cand = []
        for base in recipe_dirs + [fonts]:
            for rp in sorted(base.glob("*.recipe.json")):
                rn = rp.name[:-len(".recipe.json")]
                sp = spec_path(base) if base != fonts else base / f"{rn}.clip.json"
                if sp.exists():
                    cand.append((sp, rp, rn))
            # snapshot novo: recipe.yaml + clip.yaml na mesma _fontes/<v>/
            rp_novo = base / "recipe.yaml"
            if rp_novo.is_file():
                sp_novo = spec_path(base)
                if sp_novo.is_file():
                    from core.naming import short_name as _sn
                    cand.append((sp_novo, rp_novo, _sn(spec.get("recipe", "")) if spec.get("recipe") else ""))
        if a.recipe:
            cand = [x for x in cand if canonical(read_spec(x[1]).get("name", "")) == canonical(a.recipe)] or cand
        use = next((x for x in cand if canonical(read_spec(x[0]).get("recipe", "")) == canonical(spec.get("recipe", ""))), None)
        spec_escolhido, recipe_path, rn = use or (cand[0] if cand else (None, None, ""))
        if spec_escolhido is None:
            from core.cliplayout import clip_dir, parse_clip_ref
            try:
                cr = parse_clip_ref(c.root, a.clip)
            except SystemExit:
                pass
            else:
                clip_folder = clip_dir(c, cr.folder.name)
                spec_escolhido = clip_folder / "clip.json"
            _sp_fonts = spec_path(fonts)
            spec_escolhido = _sp_fonts if _sp_fonts.exists() else spec_escolhido
            recipe_path, rn = None, ""
    if not spec_escolhido or not Path(spec_escolhido).exists():
        raise SystemExit(f"spec não encontrado para {a.clip}: use --spec <clip.yaml|clip.json>")
    spec_escolhido = Path(spec_escolhido)
    if recipe_path is None or not Path(recipe_path).exists():
        try:
            recipe_path = R.recipe_file(str(spec.get("recipe", "")))
        except SystemExit:
            recipe_path = R.RECIPES_ROOT / str(spec.get("recipe", "")) / "recipe.yaml"
    version_preflight = spec_hint.parent / "preflight.md" if spec_hint else None
    # Primário: versionado em `_fontes/<v>/` (durável novo); fallback: flat legado em `_fontes/`.
    default_preflight = version_preflight if (version_preflight and version_preflight.exists()) else fonts / "preflight.md"
    preflight_path = _input(c, a.preflight, "--preflight") or default_preflight
    _score_bases = list(recipe_dirs) + [fonts]
    try:
        from core.cliplayout import render_cache_dir as _rcd_audit
        _clip_fold = spec_hint.parent.parent.parent if spec_hint and spec_hint.parent.parent.name == fonts.name and spec_hint.parent.name != fonts.name else None
        _ver_audit = spec_hint.parent.name if spec_hint and spec_hint.parent.parent.name == fonts.name and spec_hint.parent.name != fonts.name else ""
        if _clip_fold and _ver_audit:
            _score_bases.append(_rcd_audit(c.root, _clip_fold, _ver_audit))
    except Exception:
        pass
    scores = sorted({s for base in _score_bases for s in base.glob("*.score.json")})
    score_path = _input(c, a.score, "--score") or next((s for s in scores if rn and s.name.startswith(rn)), None)
    return spec_escolhido, Path(recipe_path), preflight_path, score_path if score_path else "", rn


def _refresh_preflight(c: Campaign, spec: dict[str, Any], recipe: dict[str, Any], clip_dir: Path, policy, spec_dir: Path | None = None) -> None:
    """Opcional: roda o MESMO pré-voo do `render --preflight-only` (não renderiza nada)."""
    from factories.edit import helpers as EH, resolve as RS

    words = RS.load_words(c, spec.get("episode", "episodio"))
    args = SimpleNamespace(preflight_only=True, strict=False, ignore_preflight=False)
    try:
        EH._preflight(c, spec, recipe, words, clip_dir, args, policy=policy, spec_dir=spec_dir)
    except SystemExit as e:
        if e.code not in (None, 0):
            raise


def cmd_clip_audit(a) -> None:
    """Agrega ERROs/AVISOs do pré-voo, clip-score e spec -> errors/1; alimenta o `find` com feedback determinístico."""
    c = Campaign.find(a.campaign)
    p = Path(a.clip)
    if p.is_absolute() or p.drive or ".." in p.parts or "/" in a.clip or "\\" in a.clip:
        raise SystemExit(f"--clip não aceita caminho ({a.clip!r}); use um id de clipe (ex.: C01)")
    try:
        cr = parse_clip_ref(c.root, a.clip)
    except SystemExit as e:
        raise SystemExit(f"clipe {a.clip!r}: {e}")
    clip_dir = cr.folder
    if not clip_dir.is_dir():
        raise SystemExit(f"clipe {a.clip!r} não encontrado em {c.cortes}")
    fonts = clip_dir / settings().naming.clipes["metadados"]
    promoted = promoted_clip(clip_dir)
    _sp_fonts = spec_path(fonts)
    spec_p = _input(c, a.spec, "--spec") or (promoted[0] if promoted else (_sp_fonts if _sp_fonts.exists() else clip_dir / "clip.json"))
    if not spec_p.exists():
        raise SystemExit(f"spec não encontrado: {spec_p}")
    spec = read_spec(spec_p)
    spec_p, recipe_p, preflight_p, score_p, rn = _resolve_inputs(c, a, fonts, spec, spec_hint=spec_p)
    spec = read_spec(spec_p)
    recipe = read_spec(recipe_p) if recipe_p.exists() else R.load(spec.get("recipe", ""), spec.get("overrides"))
    policy = FilePolicy().load(c)
    cfg = _cfg(c)
    if getattr(a, "refresh_preflight", False):
        _refresh_preflight(c, spec, recipe, clip_dir, policy, spec_dir=spec_p.parent)
        if not preflight_p.exists() and (spec_p.parent / "preflight.md").exists():
            preflight_p = spec_p.parent / "preflight.md"   # refresh gravou versionado; leitura relê da versão
    if not preflight_p.exists():
        raise SystemExit(f"pré-voo ausente: {preflight_p}\nrode primeiro: clippia render --spec {spec_p} --recipe {recipe.get('name')} --preflight-only")
    score = read_json(score_p) if score_p and Path(score_p).exists() else {}
    post_p = clip_dir / "post.md"
    post_text = post_p.read_text(encoding="utf-8-sig") if post_p.exists() else ""
    expected = str(a.recipe or cfg.get("receita_padrao") or "")
    report = audit.build_report(
        campaign=c.name, clip=a.clip, episode=str(spec.get("episode", "")), spec_path=str(spec_p.relative_to(c.root)),
        recipe_path=str(recipe_p.relative_to(c.root) if recipe_p.is_relative_to(c.root) else recipe_p),
        preflight_path=str(preflight_p.relative_to(c.root) if preflight_p.is_relative_to(c.root) else preflight_p),
        score_path=str(score_p.relative_to(c.root) if score_p and Path(score_p).is_relative_to(c.root) else score_p or ""),
        spec=spec, recipe=recipe, preflight_text=preflight_p.read_text(encoding="utf-8-sig"), score=score,
        expected_recipe=expected, subjects=_subjects(cfg, policy), hashtags=cfg.get("hashtags_base") or (),
        fontes=tuple(v for v in (cfg.get("fontes") or {}).values()), post_text=post_text)
    out_p = fonts / "erros.json"
    md_p = fonts / "erros.md"
    write_json(out_p, report, indent=1)
    write_text(md_p, audit.to_markdown(report))
    log = c.runs / "erros.jsonl"
    linha = {"schema": audit.SCHEMA, "versao": audit.VERSION, "clip": a.clip, "episode": report["episode"],
             "feedback": report["feedback"], "resumo": report["resumo"], "sha1": report["sha1"],
             "achados": [f["codigo"] for f in report["achados"]]}
    if not any(r.get("sha1") == report["sha1"] for r in read_jsonl(log)):
        append_jsonl(log, linha)
    logevt.step("auditoria agregada", clip=a.clip, spec=str(spec_p.relative_to(c.root)),
                receita_usada=recipe.get("name"), receita_esperada=expected,
                erros=report["resumo"]["erros"], avisos=report["resumo"]["avisos"])
    for f in report["achados"]:
        if f["nivel"] == "ERRO":
            logevt.error(f["msg"][:160], codigo=f["codigo"], origem=f["origem"])
    print(f"{a.clip}: {report['resumo']['erros']} ERRO(S), {report['resumo']['avisos']} AVISO(S) -> {out_p}")
    for f in report["achados"]:
        print(f"  {f['nivel']} [{f['origem']}] {f['codigo']}: {f['msg'][:120]}")
    print(f"  markdown: {md_p}")
    print(f"  feedback para o find: {log} ({'BLOQUEIA trecho' if report['feedback']['bloqueio'] else 'só penaliza'})")
    logevt.artifact(out_p); logevt.artifact(md_p); logevt.artifact(log, bloqueio=report["feedback"]["bloqueio"])
    return {"relatorio": report, "json": str(out_p), "md": str(md_p), "feedback_log": str(log)}


def register(sub) -> None:
    sp = sub.add_parser("clip-audit", help="Agrega pre-voo + clip-score + spec em errors/1 e grava feedback para o find")
    add_campaign_args(sp)
    sp.set_defaults(fn=cmd_clip_audit)
    sp.add_argument("--clip", required=True, help="id do clipe, ex.: C01_extraemily")
    sp.add_argument("--spec", default="", help="clip.json explícito (nome relativo na campanha; padrão: <metadados>/<receita>.clip.json)")
    sp.add_argument("--recipe", default="", help="receita ESPERADA da campanha (padrão: receita_padrao de campanha.json em .clippia/)")
    sp.add_argument("--preflight", default="", help="preflight.md explícito (nome relativo na campanha; padrão: <metadados>/preflight.md)")
    sp.add_argument("--score", default="", help="score.json explícito (nome relativo na campanha; padrão: <metadados>/<receita>.score.json)")
    sp.add_argument("--refresh-preflight", action="store_true", help="roda o pre-voo antes de agregar (sem renderizar)")
