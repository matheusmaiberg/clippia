"""Helpers da factory edit: pré-voo (roteiro frio + achados) e scorecard do clipe pronto."""
from __future__ import annotations

import re
from pathlib import Path

from core.atomicio import read_json, write_json, write_text
from core.hashing import sha1_file
from core.paths import ASSETS_ROOT, Campaign
from core.settings import load as settings
from core.units_index import units_for
from factories import stages  # noqa: F401  (registra o estágio units, usado por units_for)


def _slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _fx_conflitos(spec: dict, recipe: dict, registry=None) -> list[dict]:
    """Etapa 6 da validação de efeitos (PRD §8.5, G7.3/G7.5): conflitos entre os efeitos ATIVOS do clip + D13/D14.
    Fonte única do `fx_overlay_duplo` no pré-voo. Devolve achados no formato do pré-voo (com `t`), mesclados (o mais severo vence)."""
    from factories.effects.core import conflicts as CF
    from factories.effects.core.registry import get_registry

    registry = registry or get_registry()
    novos = CF.validar_conflitos(CF.ativos_do_clip(spec, registry, recipe), recipe, spec)
    return [{**f, "t": float(f.get("t", 0.0) or 0.0)} for f in CF.mesclar_achados([], novos)]


def _plano_broll(c: Campaign, spec: dict, recipe: dict, out_dir: Path, broll_md: Path | None) -> tuple[dict, list[dict]]:
    """Spec efetivo (com o `broll[]` do `_fontes/<v>/broll.md`, só em memória) + achados do plano. O `broll` do clip.json manual manda (AVISO)."""
    if broll_md is None or not recipe.get("broll", {}).get("enabled"):
        return spec, []
    from . import broll_plan
    from .render import output_root, resolve_broll_file
    raiz, ep = output_root(out_dir), spec.get("episode", "")

    def existe(nome: str) -> bool:
        try:
            return resolve_broll_file(nome, c, raiz, ep).exists()
        except SystemExit:
            return False

    plano = broll_plan.carregar(broll_md, existe)
    if not plano["existe"]:
        return spec, []
    if spec.get("broll"):
        return spec, [{"nivel": "AVISO", "codigo": "broll_plano_ignorado", "t": 0.0,
                       "msg": f"o clip.json tem `broll` próprio: o {broll_plan.NOME} ({broll_md}) foi ignorado"}]
    return {**spec, "broll": plano["items"]}, plano["achados"]


def _ids_referentes(refs: list[str], registro: dict[str, dict], policy=None) -> list[str] | None:
    """Nomes da ficha do momento (`spec.referents[].refers_to`) -> ids de pessoa do registro (o próprio id vale; `convidado` se for o nome do convidado).
    Nomes não encontrados no registro ainda assim viram ids próprios (slug): o pré-voo reconhece o referente declarado no momento.
    Sem `referents` (ou nenhum reconhecido) devolve None: o pré-voo roda como antes."""
    from factories.edit import people
    from factories.edit.scorecard import guest_names
    gnames, out = guest_names(policy), set()
    for r in refs:
        toks = set(people.tok(r))
        exatos = {pid for pid, p in registro.items() if r == pid or any(toks and toks == set(people.tok(n)) for n in p["nomes"])}   # "Tyson Fury" não puxa o "Mike Tyson"
        if exatos:
            out |= exatos
        else:
            for pid, p in registro.items():
                if any(toks and (toks <= set(people.tok(n)) or set(people.tok(n)) <= toks) for n in p["nomes"] if people.tok(n)):
                    out.add(pid)
            # Referente declarado no momento mas ausente do registro: conta como pessoa nomeada em t=0.0
            out.add(_slugify(r))
        if any(g in " ".join(people.tok(r)) for g in gnames):
            out.add("convidado")
    return sorted(out) or None


def _preflight(c: Campaign, spec: dict, recipe: dict, words: list[dict], out_dir: Path, a, *, policy=None, broll_md: Path | None = None) -> None:
    """Pré-voo: roteiro como espectador frio + achados determinísticos. ERRO bloqueia, a menos que --ignore-preflight.
    `broll_md`: plano de B-roll da versão (`_fontes/<v>/broll.md`), lido em memória quando o clip.json não traz `broll`."""
    # `spec` = clip.json; `spec_b` (com o plano de B-roll, só em memória) alimenta conflitos e B-roll
    spec_b, achados_plano = _plano_broll(c, spec, recipe, out_dir, broll_md)
    from factories.edit import people, preflight
    from factories.edit.timeline import Timeline
    from core.policy import FilePolicy

    policy = policy or FilePolicy().load(c)
    cams = c.cameras / "cameras.json"
    refs = [str(r.get("refers_to", "")) for r in spec.get("referents") or [] if isinstance(r, dict) and r.get("refers_to")]    # ficha do momento (episode_map)
    names = {float(v["cx"]): v.get("speaker", k).upper() for k, v in read_json(cams).items() if v.get("kind") != "ad"} if cams.exists() else {float(recipe.get("framing", {}).get("default_cx", 960.0)): (list(policy.falantes)[0] if policy.falantes else (refs[0] if refs else "?"))}
    tl = Timeline([tuple(s) for s in spec["segments"]], recipe["speed"])
    script = preflight.build_script(spec, words, tl, names)
    from factories.edit import compliance, scorecard
    ctype = recipe.get("layout", {}).get("type")
    cs, cw = None, []
    from factories.edit import render as RD1
    if RD1.cards_cfg(recipe)[0] and spec.get("split_cards"):
        cs, cw = RD1.resolve_cards(spec, recipe, words, tl, c)
    screen_txt = [x for c_ in (cs or []) for x in (c_.get("eyebrow", ""), c_.get("title", "")) if x] or list(spec.get("hook", []))
    early = list(spec.get("hook", [])) + [x for c_ in (cs or []) if c_["start"] < 3.0 for x in (c_.get("eyebrow", ""), c_.get("title", "")) if x]     # o que está na tela nos 3 s iniciais

    # Gatilhos da campanha (F9): pessoas, busca.sufixo e broll_eventos vêm de documentos/gatilhos.yaml.
    from factories.effects.core.triggers import carregar_gatilhos
    gatilhos = carregar_gatilhos(c.documento("gatilhos.yaml"))
    pessoas_campanha = gatilhos.pessoas if gatilhos else None
    sufixo = gatilhos.busca_sufixo if gatilhos else ""
    convidado = gatilhos.pessoas[0]["nome"] if (gatilhos and gatilhos.pessoas) else ""
    reg_efetiva, _ = people.registro_efetivo(c)             # a MESMA fonte que o render usa para fotos/pops

    fs = preflight.findings(script, (early if cs else screen_txt)[:4], reg_efetiva, policy=policy, moment_referents=_ids_referentes(refs, reg_efetiva, policy))
    fs += [{"nivel": "AVISO", "codigo": "card_duracao", "t": 0.0, "msg": w} for w in cw]
    from . import validar
    fs += [{"nivel": f["nivel"], "codigo": f["codigo"], "t": 0.0, "msg": f["msg"]}
           for f in validar.validate_clip(spec) + validar.validate_recipe(recipe)]            # contrato (schema) primeiro: erro de digitação aparece antes de qualquer render

    # --- etapa 6 (PRD §8.5): conflitos entre efeitos ativos + D14 (overlay duplo = ERRO, sem junção) ---
    from factories.effects.core.conflicts import mesclar_achados
    fx_novos = _fx_conflitos(spec_b, recipe)
    fx_cod = {f["codigo"] for f in fx_novos}
    fs = [f for f in fs if f["codigo"] not in fx_cod] + mesclar_achados([f for f in fs if f["codigo"] in fx_cod], fx_novos)
    fs += [{**f, "t": 0.0} for f in RD1.audio_findings(recipe, tl, c)]      # cue/bed: a mesma fonte do render (G-FONTE)
    fs += preflight.logo_findings(spec, tl, recipe, read_json(cams) if cams.exists() else {})
    _, idx = units_for(c, c.episode_id(spec.get("episode", "")))
    segs_t = [tuple(s) for s in spec["segments"]]
    for (s0, e0) in segs_t:
        for (s1, e1) in policy.exclusoes:
            if s0 < e1 and s1 < e0:
                fs.append({"nivel": "ERRO", "codigo": "faixa_excluida", "t": round(s0, 1),
                           "msg": f"trecho {s0:.1f}-{e0:.1f}s cai em faixa proibida da campanha (exclusoes.json)"})
    chg_f, changes = preflight.sentence_changes(words, idx, segs_t)
    fs += chg_f + preflight.structural_findings(script, segs_t, words, tl.final_dur)
    fs += preflight.camera_findings(segs_t, spec.get("cameras", []), cams.exists())
    fs += preflight.narrative_findings(spec, script, segs_t, words, tl.final_dur)
    fs += achados_plano
    if not recipe.get("broll", {}).get("enabled"):
        fs += preflight.broll_findings(spec, recipe, tl.final_dur)         # só `broll_receita_sem_suporte` (B-roll no spec de uma receita sem suporte)
    else:
        from . import broll_slots
        pl = broll_slots.plan(words, tl, reg_efetiva, recipe, spec_b, gatilhos=gatilhos, sufixo=sufixo, convidado=convidado)
        seams = [pl_z[0] + broll_slots.params(recipe)["seam_guard_s"] for pl_z in pl["zonas"][2:]]
        fs += preflight.broll_findings(spec_b, recipe, tl.final_dur, broll_slots.format_slots(pl), seams, broll_slots.hook_end(recipe))
    if recipe.get("broll", {}).get("enabled") and spec_b.get("broll"):
        from .render import output_root, resolve_broll_file
        clip_dir = output_root(out_dir)
        fs += preflight.broll_source_findings(spec_b, lambda n: resolve_broll_file(n, c, clip_dir, spec.get("episode", "")))
    if spec.get("preroll"):
        from .render import output_root, resolve_broll_file, probe_dur as _pd
        fs += preflight.preroll_findings(spec, lambda n: resolve_broll_file(n, c, output_root(out_dir), spec.get("episode", "")), _pd,
                                         tts_max_s=getattr(policy, "preroll_tts_max_s", 0.0))
    ep = c.episode_id(spec.get("episode", ""))
    wav = c.audio(ep)
    if wav.exists():
        from factories.edit import seams
        au = seams.Audio(wav)
        fs += preflight.seam_findings(seams.seam_levels(au, segs_t), au.threshold(), segs_t, words, (c.transcricao / f"{ep}.aligned.json").exists())
    photos = None
    if recipe.get("layout", {}).get("type") == "split":
        from ..assets import api
        if spec.get("split_images"):
            photos, pw = [{"file": x.get("file") or "pick:" + "+".join(x["pick"]["q"]), "start": 0, "end": 0, "person": "manual", "why": "split_images"}
                          for x in spec["split_images"]], []
        elif "split_auto" in spec:
            photos, pw = spec["split_auto"], spec.get("split_auto_warnings", [])
        else:
            photos, pw = people.plan_photos_da_campanha(c, words, tl, recipe["layout"], spec.get("hook", []))
        fs += preflight.photo_findings(photos, pw)
    ws_final = scorecard.played_words(words, tl)
    fs += preflight.hook_findings(ws_final, screen_txt, reg_efetiva, policy)
    for pid in people.famosos_nao_declarados(c, words, tl, spec.get("hook", [])):
        fs.append({"nivel": "ERRO", "codigo": "famoso_nao_declarado", "t": 0.0,
                   "msg": f"famoso '{pid}' é nomeado mas não está em documentos/gatilhos.yaml da campanha: sem foto/pop automático (declare-o ou ignore). Regra: famoso nomeado pela 1ª vez ganha foto."})
    fields = {"title": spec.get("title", ""), "overlay": " / ".join(spec.get("hook", [])), "cta": spec.get("cta_question", ""),
              "cards": " / ".join(screen_txt) if cs else ""}
    fs += compliance.text_findings(fields, screen={"overlay", "cards"}, brands=compliance.load_brands(campaign=c))
    if spec.get("cta_question"):
        fs += [{"nivel": "ERRO", "codigo": "cta_invalida", "t": 0.0, "msg": e} for e in compliance.cta_errors(spec["cta_question"])]
    else:
        fs.append({"nivel": "AVISO", "codigo": "sem_cta", "t": 0.0, "msg": "sem cta_question no clip.json: o post sai sem pergunta de comentário"})
    if spec.get("visual_plan") and recipe.get("overlay"):
        from factories.edit import advanced
        res = advanced.resolve(spec["visual_plan"], words, tl)
        fs += advanced.validate(spec["visual_plan"], res)
        fs += preflight.advanced_findings(res, spec, tl, read_json(cams) if cams.exists() else {}, recipe, {"marca_dagua": [20, 100, 350, 275]})
    if spec.get("interludes") and recipe.get("interludes"):
        from factories.edit import render as RD3
        iw, ifs, _ = RD3.validate_interludes(c, spec, recipe=recipe, words=words, tl=tl)
        fs += ifs
        for w in iw:
            print(f"  interlúdio {w['id']} {w['type']}: {w['t0']:.2f}-{w['t1']:.2f}s ({w['dur']:.2f}s)")
        print(f"  podcast visível: {100 * (1 - sum(w['dur'] for w in iw) / tl.final_dur):.0f}% do clipe")
    vclips = None
    if recipe.get("layout", {}).get("type") == "split-video":
        from factories.edit import render as RD0
        vclips, vsrc, _ = RD0.resolve_video_clips(spec, recipe, words, tl, c)
        fs += preflight.video_findings(vclips, vsrc, recipe["layout"])
    meta = settings().naming.clipes["metadados"]
    write_text(out_dir / meta / "preflight.md", preflight.to_markdown(spec, script, fs, spec.get("people_pops", []), tl.final_dur, photos, changes, vclips, cs, regras=policy.regras_text,
                                                                          nao_verificado=None if cams.exists() else preflight.NAO_VERIFICADO_SEM_CAMERAS))
    for f in fs:
        print(f"  pré-voo {f['nivel']} [{f['codigo']}] {f['t']:.1f}s: {f['msg']}")
    print(f"  roteiro e perguntas para a revisão: {out_dir / meta / 'preflight.md'}")
    erros = [f for f in fs if f["nivel"] == "ERRO"]
    if getattr(a, "preflight_only", False):
        if erros and getattr(a, "strict", False):
            raise SystemExit(1)
        raise SystemExit(0)
    # `--ignore-preflight` NÃO libera a trava de B-roll (só `--ignore-broll`, decisão explícita do usuário); `--ignore-broll` só libera a trava
    bloqueia = [f for f in erros if not (getattr(a, "ignore_broll", False) if f["codigo"] in preflight.BROLL_TRAVA else getattr(a, "ignore_preflight", False))]
    if bloqueia:
        trava = any(f["codigo"] in preflight.BROLL_TRAVA for f in bloqueia)
        raise SystemExit("pré-voo reprovou (ERRO acima): corrija o corte ou rode com --ignore-preflight se aceitar o risco"
                         + ("; a trava de B-roll só cai com --ignore-broll (decisão do usuário)" if trava else ""))


def achar_recipe(fonts: Path, rn: str) -> Path:
    """`<rn>.recipe.json` no layout legado (`_fontes/`) ou no novo (`_fontes/<v>/`, onde o `rn` do mp4 `simple-plus-a-a` vira `simple-plus-a`)."""
    ver = rn.rsplit("-", 1)[-1] if re.search(r"-[a-z]$", rn) else ""
    cands = [fonts / f"{rn}.recipe.json"]
    if ver:
        cands += [fonts / ver / f"{rn}.recipe.json"] + ([fonts / ver / f"{rn[:-len(ver) - 1]}.recipe.json"] if rn.endswith(f"-{ver}-{ver}") else [])
    return next((x for x in cands if x.exists()), cands[0])


def _score_clip(c: Campaign, clip_dir: Path, rn: str, metas: dict) -> dict:
    """Mede um clipe pronto (rn = nome do arquivo sem .mp4, ex.: split-video-a) e grava <metadados>/<rn>.score.json."""
    from factories.edit import people, render as RD, resolve as RS, scorecard
    from factories.edit.timeline import Timeline
    fonts = clip_dir / settings().naming.clipes["metadados"]
    ver = rn.rsplit("-", 1)[-1] if re.search(r"-[a-z]$", rn) else ""
    cands = [fonts / f"{rn}.clip.json"] + ([fonts / ver / "clip.json", fonts / f"clip-{ver}.json"] if ver else []) + [fonts / "clip.json"]
    spec_p = next((x for x in cands if x.exists()), cands[-1])
    spec, recipe = read_json(spec_p), read_json(achar_recipe(fonts, rn))
    words = RS.load_words(c, spec.get("episode", "episodio"))
    tl = Timeline([tuple(s) for s in spec["segments"]], recipe["speed"])
    ws = scorecard.played_words(words, tl)
    ctype = recipe.get("layout", {}).get("type")
    extra: list[tuple[float, str]] = []
    if ctype == "split-video":
        extra += [(v["start"], "video") for v in RD.resolve_video_clips(spec, recipe, words, tl, c)[0]]
    elif (fonts / f"{rn}.motion.json").exists():                      # nível avançado: ritmo visual vem do plano de movimento
        mo = read_json(fonts / f"{rn}.motion.json")
        extra += [(i["t_in"], "elemento") for i in mo["items"] if i["el"] != "mesa_papel"] + [(m["t"], "cena") for m in mo.get("moves", [])]
    elif RD.cards_cfg(recipe)[0] and spec.get("split_cards"):
        extra += [(x["start"], "cartao") for x in RD.resolve_cards(spec, recipe, words, tl)[0]]
    elif ctype == "split":
        extra += [(x["start"], "foto") for x in RD.resolve_photos(spec, recipe, words, tl, c)[0]]
    if (fonts / f"{rn}.interludes.json").exists():                    # interlúdios de motion contam como evento visual (entrada de cada janela)
        extra += [(w["t0"], "interludio") for w in read_json(fonts / f"{rn}.interludes.json").get("janelas", [])]
    if recipe.get("broll", {}).get("enabled"):                         # B-roll é evento visual; o plano mora em `_fontes/<v>/broll.md` (clip.json não traz `broll`)
        md = fonts / ver / "broll.md" if ver else None
        brs = RD.resolve_extras(spec, recipe, tl, c, clip_dir, md if md is not None and md.is_file() else None)[0]
        extra += [(b["start"], "broll") for b in brs]
    if recipe.get("hook", {}).get("enabled") and spec.get("hook"):
        extra.append((recipe["hook"]["start_s"], "texto_tela"))
    ev = scorecard.visual_events(spec, tl, extra)
    mp4 = clip_dir / f"{rn}.mp4"
    au = scorecard.measure_audio(mp4)
    screen = [x for x in spec.get("hook", [])]
    m = {"dur_s": round(tl.final_dur, 1), "first_word_s": round(ws[0]["s"], 2) if ws else None, "wpm": scorecard.wpm(ws),
         "pauses_ge_350ms": len(scorecard.pauses(ws)), **au, "hook_text_3s": scorecard.hook_text(ws)}
    from core.policy import FilePolicy
    m["hook_features"] = scorecard.hook_features(m["hook_text_3s"], screen, people.load_registry(), policy=FilePolicy().load(c))
    m["visual_gap_max_s"], m["visual_gap_median_s"] = scorecard.gaps(ev, tl.final_dur)
    m["visual_events"] = ev
    res = {"schema": "clipscore/1", "clip": clip_dir.name, "receita": rn, "mp4_bytes": mp4.stat().st_size, **m,
           "metas_sha1": sha1_file(Path(metas["_path"])), "resultado": scorecard.grade(m, metas["metas"])}
    write_json(fonts / f"{rn}.score.json", res, indent=1)
    return res
