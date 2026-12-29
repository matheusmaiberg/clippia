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
    from factories.effects.api import ativos_do_clip, get_registry, mesclar_achados, validar_conflitos

    registry = registry or get_registry()
    novos = validar_conflitos(ativos_do_clip(spec, registry, recipe), recipe, spec)
    return [{**f, "t": float(f.get("t", 0.0) or 0.0)} for f in mesclar_achados([], novos)]


def _plano_broll(c: Campaign, spec: dict, recipe: dict, out_dir: Path, broll_md: Path | None) -> tuple[dict, list[dict]]:
    """Spec efetivo (com o `broll[]` do `_fontes/<v>/broll.md`, só em memória) + achados do plano.
    Precedência e resolução na função única `broll_resolve` (PRD-3 RF2/RF4, modo pré-voo = achados,
    nunca SystemExit): o `broll` do clip.json manual manda (AVISO `broll_plano_ignorado`)."""
    if broll_md is None or not recipe.get("broll", {}).get("enabled"):
        return spec, []
    from . import broll_plan, broll_resolve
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
    spec_b, achados = broll_resolve.spec_efetivo(spec, plano["items"], plano_detalhe=f" ({broll_md})")
    if spec_b is spec:
        return spec_b, achados                                   # manual venceu (spec_efetivo devolve o próprio spec): achados do plano não contam
    itens, achados = broll_resolve.resolver(spec_b.get("broll"), achados=plano["achados"])
    return {**spec_b, "broll": itens}, achados


def _ids_referentes(refs: list[str], registro: dict[str, dict], policy=None) -> list[str] | None:
    """Nomes da ficha do momento (`spec.referents[].refers_to`) -> ids de pessoa do registro (o próprio id vale; `convidado` se for o nome do convidado).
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
        if any(g in " ".join(people.tok(r)) for g in gnames):
            out.add("convidado")
    return sorted(out) or None


def validar_spec_estrito(spec: dict) -> None:
    """Validação estrita na MONTAGEM do spec novo (clip/1, desconhecido = ERRO nomeado).
    Primitivas de gravação (`_persistir_spec`) não validam: quem monta valida antes."""
    from . import validar as _VLD
    erros = [f for f in _VLD.validate_clip_strict(spec) if f["nivel"] == "ERRO"]
    if erros:
        raise SystemExit("spec inválido na montagem (clip/1 estrito): " + "; ".join(f["msg"] for f in erros))


def _persistir_spec(c: Campaign, spec: dict, out_dir: Path, version: str = "", recipe_name: str = "", recipe_version: object = "", recipe_encode: dict | None = None) -> Path:
    """Grava o spec em `_fontes/<v>/clip.yaml` canônico (layout novo; legado `clip.json`) ANTES do
    pré-voo — inclusive com `--preflight-only`, que continua sem renderizar. Versão -a/-b...:
    nunca sobrescreve versão já ENTREGUE (mp4 `*-<v>.mp4` na raiz ou `saida.json`). Versão
    explícita (`--version a`) NÃO entregue é respeitada: re-rodar o pré-voo regrava a MESMA
    pasta `_fontes/<v>/` em vez de proliferar a próxima letra (que quebrava `post-check` com
    `sem_versao_vigente`). Sem versão explícita, spec idêntico a versão não-entregue existente
    reutiliza a pasta dela. Guarda de identidade (B-lite): spec idêntico a versão ENTREGUE
    (mesmo content_hash) para nomeando a versão já feita e o mp4 dela."""
    from core.cliplayout import version_dir, next_version, layout_of, spec_path as _spec_path_persist
    novo = layout_of(out_dir) == "novo"
    v = str(version or "")
    if novo:
        def entregue(vv: str) -> bool:
            vd = version_dir(out_dir, vv)
            return bool(any(out_dir.glob(f"*-{vv}.mp4"))) or (vd / "saida.json").is_file() or bool(list(vd.glob("*.mp4"))) if vd.is_dir() else bool(any(out_dir.glob(f"*-{vv}.mp4")))
        def _spec_igual(vv: str) -> bool:
            sp = _spec_path_persist(version_dir(out_dir, vv))
            if not sp.is_file():
                return False
            try:
                from core.cliplayout import read_spec as _rs_persist
                from core.yamlstrict import canonical_dumps as _cd_persist
                return _cd_persist(_rs_persist(sp)) == _cd_persist(spec)
            except Exception:
                return False
        if bool(v):
            # --version explícita respeitada quando a versão não foi entregue (pré-voo iterado
            # regrava a mesma pasta; spec igual ou ajustado não ganha letra nova).
            if version_dir(out_dir, v).exists() and not entregue(v):
                destino = version_dir(out_dir, v) / "clip.yaml"
                from core.yamlstrict import write_canonical as _wc_persist
                _wc_persist(destino, spec)
                return destino
        else:
            # Sem --version: spec idêntico ao de uma versão não-entregue reutiliza a pasta dela.
            _fontes_persist = out_dir / settings().naming.clipes["metadados"]
            if _fontes_persist.is_dir():
                for _vd in sorted(p for p in _fontes_persist.iterdir() if p.is_dir()):
                    if not entregue(_vd.name) and _spec_igual(_vd.name):
                        destino = _vd / "clip.yaml"
                        from core.yamlstrict import write_canonical as _wc_persist2
                        _wc_persist2(destino, spec)
                        return destino
            v = next_version(out_dir, "clip")
        letras = "abcdefghijklmnopqrstuvwxyz"
        guard = 0
        while entregue(v) and guard < 30:
            if len(v) == 1 and v in letras:
                nxt = letras.index(v) + 1
                v = letras[nxt] if nxt < len(letras) else f"v{guard + 2}"
            elif len(v) > 1 and v[-1] in letras:
                nxt = letras.index(v[-1]) + 1
                v = (v[:-1] + letras[nxt]) if nxt < len(letras) else f"v{guard + 2}"
            else:
                v = f"v{guard + 2}"
            guard += 1
        # Guarda de identidade (B-lite): não aloca letra nova para conteúdo já feito.
        # Nota honesta: aqui o spec ainda é o da montagem; o render re-checa com o spec
        # efetivo (pós-congelamentos) antes de encodar — as duas guardas são complementares.
        from core.cliplayout import asset_digests, content_hash, find_identical_version
        from factories.edit import render as _RDg
        def _resolve(ref: str):
            return _RDg.resolve_broll_file(ref, c, _RDg.output_root(out_dir), spec.get("episode", ""))
        novo_hash = content_hash(spec, recipe_name or str(spec.get("recipe") or ""), recipe_version,
                                 asset_digests(spec, _resolve), recipe_encode)
        hit = find_identical_version(out_dir, novo_hash, _resolve)
        if hit:
            hv, hmp4 = hit
            raise SystemExit(f"versão idêntica já existe: {out_dir.name} {hv} ({hmp4}) — mesmo spec+receita+assets "
                             f"(content_hash). Reaproveite essa versão; nenhuma letra nova foi criada.")
        destino = version_dir(out_dir, v) / "clip.yaml"
    else:
        destino = out_dir / settings().naming.clipes["metadados"]
        destino = destino / (f"clip-{v}.json" if v else "clip.json")
    if destino.suffix == ".yaml":
        from core.yamlstrict import write_canonical
        write_canonical(destino, spec)
    else:
        write_json(destino, spec, indent=1)
    return destino


def _pronoun_referents(entries: list[dict], registro: dict[str, dict], policy=None) -> dict[str, list[str]]:
    """`spec.referents` -> {pronome exato (minúsculo, 1º de 'he/him'): [ids de pessoa]}."""
    out: dict[str, list[str]] = {}
    for r in entries or []:
        if not isinstance(r, dict) or not r.get("refers_to"):
            continue
        pr = re.sub(r"[^a-z]", "", str(r.get("pronoun", "") or "").lower().split("/")[0])
        if not pr:
            continue
        ids = _ids_referentes([str(r["refers_to"])], registro, policy) or []
        out.setdefault(pr, [])
        for i in ids:
            if i not in out[pr]:
                out[pr].append(i)
    return out


def _preflight(c: Campaign, spec: dict, recipe: dict, words: list[dict], out_dir: Path, a, *, policy=None, broll_md: Path | None = None, spec_dir: Path | None = None) -> None:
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
    from factories.effects.api import carregar_gatilhos
    gatilhos = carregar_gatilhos(c.documento("gatilhos.yaml"))
    pessoas_campanha = gatilhos.pessoas if gatilhos else None
    sufixo = gatilhos.busca_sufixo if gatilhos else ""
    convidado = gatilhos.pessoas[0]["nome"] if (gatilhos and gatilhos.pessoas) else ""
    reg_efetiva, _ = people.registro_efetivo(c)             # a MESMA fonte que o render usa para fotos/pops

    pron_refs = _pronoun_referents(spec.get("referents") or [], reg_efetiva, policy)
    fs = preflight.findings(script, (early if cs else screen_txt)[:4], reg_efetiva, policy=policy, moment_referents=_ids_referentes(refs, reg_efetiva, policy),
                            pronoun_referents=pron_refs or None)
    # Câmera: refs ausentes = AVISO estrutural `camera_refs_faltantes`; o RENDER segue
    # bloqueado sem refs e sem decisão --no-camera gravada no spec (gate abaixo).
    from factories.edit import camera as _camera
    precisa_refs = not recipe.get("framing", {}).get("webcam_roi") and not recipe.get("tracking", {}).get("enabled")
    falt_cam = list(spec.get("camera_refs_faltantes") or [])
    if precisa_refs and not falt_cam and not spec.get("cameras"):
        falt_cam = _camera.refs_faltantes(c.cameras)
    camera_bloqueada = bool(falt_cam) and precisa_refs and not spec.get("cameras") \
        and not spec.get("no_camera") and spec.get("camera_decision") != "no_camera"
    if falt_cam:
        fs.append({"nivel": "AVISO", "codigo": "camera_refs_faltantes", "t": 0.0,
                   "msg": f"referências de câmera ausentes/ilegíveis ({', '.join(falt_cam)}): forneça os arquivos em {c.cameras} ou monte com --no-camera (decisão gravada no spec); sem isso o render fica bloqueado"})
    fs += [{"nivel": "AVISO", "codigo": "card_duracao", "t": 0.0, "msg": w} for w in cw]
    from . import validar
    fs += [{"nivel": f["nivel"], "codigo": f["codigo"], "t": 0.0, "msg": f["msg"]}
           for f in validar.validate_clip(spec) + validar.validate_recipe(recipe)]            # contrato (schema) primeiro: erro de digitação aparece antes de qualquer render

    # --- etapa 6 (PRD §8.5): conflitos entre efeitos ativos + D14 (overlay duplo = ERRO, sem junção) ---
    from factories.effects.api import mesclar_achados
    fx_novos = _fx_conflitos(spec_b, recipe)
    fx_cod = {f["codigo"] for f in fx_novos}
    fs = [f for f in fs if f["codigo"] not in fx_cod] + mesclar_achados([f for f in fs if f["codigo"] in fx_cod], fx_novos)
    fs += [{**f, "t": 0.0} for f in RD1.audio_findings(recipe, tl, c)]      # cue/bed: a mesma fonte do render (G-FONTE)
    fs += preflight.logo_findings(spec, tl, recipe, read_json(cams) if cams.exists() else {})
    _, idx = units_for(c, c.episode_id(spec.get("episode", "")))
    if getattr(idx, "transcript_source", None) == "plataforma":      # RF2: wi-fi do drift — tempos de plataforma podem derivar; align fino é follow-up (PRD Q2)
        fs.append({"nivel": "AVISO", "codigo": "transcript_source_plataforma", "t": 0.0,
                   "msg": "a transcrição de plataforma venceu (units/1.transcript_source=plataforma): os tempos podem ter drift em relação ao áudio; confira as emendas de ouvido"})
    segs_t = [tuple(s) for s in spec["segments"]]
    for (s0, e0) in segs_t:
        for (s1, e1) in policy.exclusoes:
            if s0 < e1 and s1 < e0:
                fs.append({"nivel": "ERRO", "codigo": "faixa_excluida", "t": round(s0, 1),
                           "msg": f"trecho {s0:.1f}-{e0:.1f}s cai em faixa proibida da campanha (exclusoes.json)"})
    chg_f, changes = preflight.sentence_changes(words, idx, segs_t)
    fs += chg_f + preflight.structural_findings(script, segs_t, words, tl.final_dur)
    fs += preflight.camera_findings(segs_t, spec.get("cameras", []), cams.exists())
    fs += preflight.narrative_findings(spec, script, segs_t, words, tl.final_dur, recipe)
    _escopo = getattr(a, "escopo", "completo") if getattr(a, "preflight_only", False) else "completo"          # RF1: roteiro só no gate --preflight-only; no render direto vale completo (senão afrouxa a trava de B-roll como --ignore-broll)
    if _escopo != "roteiro":                            # achados do plano são de material (broll_pendente etc.): fora do escopo roteiro (Review Focus nº 3)
        fs += achados_plano
    if not recipe.get("broll", {}).get("enabled"):
        fs += preflight.broll_findings(spec, recipe, tl.final_dur)         # só `broll_receita_sem_suporte` (B-roll no spec de uma receita sem suporte)
    elif _escopo != "roteiro":
        from . import broll_planner, broll_slots
        pl = broll_planner.planejar(words, tl, recipe, spec_b, reg_efetiva, gatilhos=gatilhos, sufixo=sufixo, convidado=convidado)
        seams = [pl_z[0] + broll_slots.params(recipe)["seam_guard_s"] for pl_z in pl["zonas"][2:]]
        fs += preflight.broll_findings(spec_b, recipe, tl.final_dur, broll_planner.formatar_sugestoes(pl), seams, pl["gancho_s"])
    if _escopo != "roteiro" and recipe.get("broll", {}).get("enabled") and spec_b.get("broll"):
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
    # Fase 2 dead-air: filler candidato = AVISO deterministico (regex da receita); so leitura, nao muta segments.
    _cr_filler = recipe.get("cut_rules") or {}
    if _cr_filler.get("filler_regex"):
        from factories.edit import seams as _seams_filler
        fs += preflight.filler_findings(
            _seams_filler.filler_candidates(words, segs_t, _cr_filler.get("filler_regex"), _cr_filler.get("filler_max_words", 5)), tl)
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
    # Sinal novo (AVISO por padrão): clareza/promessa da abertura no 1s (viewer_promise).
    _vp = preflight.viewer_promise_findings(spec, script, hook_text=scorecard.hook_text(ws_final), nivel="AVISO")
    _ja = {f.get("codigo") for f in fs}
    _overlap = {"promessa_pronome_orfao": {"pronome_sem_referente"}, "promessa_deictico_sem_referente": {"pronome_sem_referente", "referente_ambiguo"}}
    for _f in _vp:
        if _f.get("codigo") in _ja:
            continue
        if _ja & _overlap.get(_f.get("codigo", ""), set()):
            continue
        fs.append(_f)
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
    for f in fs:                                    # categoria = metadado do relatório (não rebaixa nem libera nada)
        f.setdefault("categoria", preflight.categoria(f["codigo"]))
    from factories.edit import seams as _seams
    _da = recipe.get("dead_air") or {}
    da_enabled = bool(_da.get("enabled"))
    min_gap_s = float(_da.get("min_gap_s", 0.45))
    keep_s = float(_da.get("keep_s", 0.25))
    dead_air_report = spec.get("dead_air_report") or []

    def _final(a: float, b: float):
        f0, f1 = tl.to_final(a), tl.to_final(b)
        if f0 is None or f1 is None:
            return None
        return [round(f0, 3), round(f1, 3)]

    # gap_palavra (word timestamps, diagnostico): fonte fiel ao que foi detectado.
    # Com corte ja aplicado, os segmentos atuais estao aparados; usar gap_de/gap_ate do report
    # (enriquecido) ou recalcular sobre segmentos_origem.
    gap_palavra: list[dict] = []
    gap_palavra_indisponivel = False
    if dead_air_report and any("gap_de" in r for r in dead_air_report):
        for r in dead_air_report:
            g = {"de": float(r.get("gap_de", r["de"])), "ate": float(r.get("gap_ate", r["ate"])),
                 "dur_s": float(r.get("gap_dur_s", float(r.get("gap_ate", r["ate"])) - float(r.get("gap_de", r["de"]))))}
            if "trecho" in r:
                g["trecho"] = int(r["trecho"])
            fins = _final(g["de"], g["ate"])
            item = {**g}
            if fins:
                item["final_s"] = fins
            gap_palavra.append(item)
    else:
        segs_gap = segs_t
        if dead_air_report and spec.get("segments_origem"):
            segs_gap = [tuple(s) for s in spec["segments_origem"]]
        elif dead_air_report:
            # Report legado (sem gap_*) e sem segments_origem: nao da para reconstruir
            # o gap por palavra com fidelidade; evita fingir "nenhum gap".
            gap_palavra_indisponivel = True
        if not gap_palavra_indisponivel:
            for g in _seams.dead_air_gaps(words, segs_gap, min_gap_s):
                item = {**g}
                fins = _final(g["de"], g["ate"])
                if fins:
                    item["final_s"] = fins
                gap_palavra.append(item)

    corte_aplicado: list[dict] = []
    for r in dead_air_report:
        item = dict(r)
        fins = _final(float(r["de"]), float(r["ate"]))
        if fins:
            item["final_s"] = fins
        gfs = _final(float(r["gap_de"]), float(r["gap_ate"])) if "gap_de" in r and "gap_ate" in r else None
        if gfs:
            item["gap_final_s"] = gfs
        corte_aplicado.append(item)

    # compat: `silences` mantem o nome usado pelo to_markdown/parts_map_markdown
    silences = gap_palavra
    dead_air_info = {
        "enabled": da_enabled,
        "min_gap_s": min_gap_s,
        "keep_s": keep_s,
        "gap_palavra": gap_palavra,
        "gap_palavra_indisponivel": gap_palavra_indisponivel,
        "corte_aplicado": corte_aplicado,
    }
    meta = settings().naming.clipes["metadados"]
    # Durável por versão: `_fontes/<v>/preflight.md` (ao lado do clip.json persistido);
    # sem spec_dir (fluxos antigos) ou layout legado, fica o flat legado em `_fontes/`.
    from core.cliplayout import layout_of as _layout_of
    if spec_dir is not None and _layout_of(out_dir) == "novo":
        pf_path = Path(spec_dir) / "preflight.md"
    else:
        pf_path = out_dir / meta / "preflight.md"
    pf_path.parent.mkdir(parents=True, exist_ok=True)
    fs = fs or []
    write_text(pf_path, preflight.to_markdown(spec, script, fs, spec.get("people_pops", []), tl.final_dur, photos, changes, vclips, cs, regras=policy.regras_text,
                                                                          nao_verificado=None if cams.exists() else preflight.NAO_VERIFICADO_SEM_CAMERAS,
                                                                          silences=silences, dead_air=dead_air_info))
    fs = fs or []
    for f in fs:
        print(f"  pré-voo {f['nivel']} [{f['codigo']}] {f['t']:.1f}s: {f['msg']}")
    print(f"  roteiro e perguntas para a revisão: {pf_path}")
    # Política de bloqueio central (Fase 2, no-op): decide() é a fonte da decisão; mensagens/exit codes preservados.
    from core.findings import decide as _decide
    _overrides: set[str] = set()
    if getattr(a, "ignore_preflight", False):
        _overrides.add("ignore_preflight")
    if getattr(a, "ignore_broll", False):
        _overrides.add("ignore_broll")
    _mode = "preflight_only" if getattr(a, "preflight_only", False) else "render"
    _dec = _decide(fs, mode=_mode, overrides=_overrides, camera_bloqueada=camera_bloqueada,
                   camera_refs_faltantes=falt_cam, strict=bool(getattr(a, "strict", False)), domain="preflight")
    _pf_json = pf_path.with_suffix(".json")
    try:
        write_json(_pf_json, _dec.to_preflight_dict(), indent=1)
    except Exception:
        pass  # espelho estruturado é best-effort; preflight.md já foi gravado (não pode impedir a decisão)
    if getattr(a, "preflight_only", False):
        if _dec.blocked:
            raise SystemExit(1)
        raise SystemExit(0)
    if _dec.camera_bloqueada:                            # AVISO estrutural não libera render: sem refs, só --no-camera no spec
        raise SystemExit("render bloqueado: camera_refs_faltantes [" + ", ".join(falt_cam) + "] — forneça as referências de câmera "
                         f"em {c.cameras} ou remonte o spec com --no-camera (decisão gravada no spec); o pré-voo acima continua valendo")
    # `--ignore-preflight` NÃO libera a trava de B-roll (só `--ignore-broll`, decisão explícita do usuário); `--ignore-broll` só libera a trava
    bloqueia = _dec.blocking_findings
    if bloqueia:
        trava = any(f.code in preflight.BROLL_TRAVA for f in bloqueia)
        raise SystemExit("pré-voo reprovou (ERRO acima): corrija o corte ou rode com --ignore-preflight se aceitar o risco"
                         + ("; a trava de B-roll só cai com --ignore-broll (decisão do usuário)" if trava else ""))


def achar_recipe(fonts: Path, rn: str) -> Path:
    """Receita congelada: delega a `core.cliplayout.recipe_snapshot_path` (mesma ordem de candidatos)."""
    from core.cliplayout import recipe_snapshot_path
    return recipe_snapshot_path(fonts, rn)


def _ephem_json(c: Campaign, clip_dir: Path, ver: str, name: str, fonts: Path) -> Path:
    """Intermediário efêmero da versão (cache de render) com fallback para o flat legado em `_fontes/`."""
    from core.cliplayout import layout_of as _lo_e, render_cache_dir as _rcd_e
    if ver and _lo_e(clip_dir) == "novo":
        cand = _rcd_e(c.root, clip_dir, ver) / name
        if cand.exists():
            return cand
    return fonts / name


def _score_clip(c: Campaign, clip_dir: Path, rn: str, metas: dict) -> dict:
    """Mede um clipe pronto (rn = nome do arquivo sem .mp4, ex.: split-video-a) e grava <metadados>/<rn>.score.json."""
    from factories.edit import people, render as RD, resolve as RS, scorecard
    from factories.edit.timeline import Timeline
    fonts = clip_dir / settings().naming.clipes["metadados"]
    ver = rn.rsplit("-", 1)[-1] if re.search(r"-[a-z]$", rn) else ""
    from core.cliplayout import spec_path as _sp_cli, read_spec as _read_spec_cli
    cands = [fonts / f"{rn}.clip.json"] + ([_sp_cli(fonts / ver), fonts / f"clip-{ver}.json"] if ver else []) + [_sp_cli(fonts)]
    spec_p = next((x for x in cands if x.exists()), cands[-1])
    spec, recipe = _read_spec_cli(spec_p), _read_spec_cli(achar_recipe(fonts, rn))
    words = RS.load_words(c, spec.get("episode", "episodio"))
    tl = Timeline([tuple(s) for s in spec["segments"]], recipe["speed"])
    ws = scorecard.played_words(words, tl)
    ctype = recipe.get("layout", {}).get("type")
    extra: list[tuple[float, str]] = []
    if ctype == "split-video":
        extra += [(v["start"], "video") for v in RD.resolve_video_clips(spec, recipe, words, tl, c)[0]]
    elif _ephem_json(c, clip_dir, ver, f"{rn}.motion.json", fonts).exists():  # nível avançado: ritmo visual do plano (efêmero novo ou flat legado)
        mo = read_json(_ephem_json(c, clip_dir, ver, f"{rn}.motion.json", fonts))
        extra += [(i["t_in"], "elemento") for i in mo["items"] if i["el"] != "mesa_papel"] + [(m["t"], "cena") for m in mo.get("moves", [])]
    elif RD.cards_cfg(recipe)[0] and spec.get("split_cards"):
        extra += [(x["start"], "cartao") for x in RD.resolve_cards(spec, recipe, words, tl)[0]]
    elif ctype == "split":
        extra += [(x["start"], "foto") for x in RD.resolve_photos(spec, recipe, words, tl, c)[0]]
    _int_p = _ephem_json(c, clip_dir, ver, f"{rn}.interludes.json", fonts)
    if _int_p.exists():                    # interlúdios de motion contam como evento visual (entrada de cada janela); efêmero novo ou flat legado
        extra += [(w["t0"], "interludio") for w in read_json(_int_p).get("janelas", [])]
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
    # Efêmero de trabalho: `score.json` mora no cache de render da versão (com TTL);
    # leitores aceitam o flat legado em `_fontes/` como fallback. Sem versão no stem, legado flat.
    from core.cliplayout import layout_of as _lo_score, render_cache_dir as _rcd_score
    if ver and _lo_score(clip_dir) == "novo":
        score_path = _rcd_score(c.root, clip_dir, ver) / f"{rn}.score.json"
    else:
        score_path = fonts / f"{rn}.score.json"
    write_json(score_path, res, indent=1)
    res["_score_path"] = str(score_path)
    return res