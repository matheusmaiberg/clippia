"""Monta o clip.json de um momento/unidades/trechos (sem gravar, sem pré-voo, sem render). Compartilhado por `clip` (edit/cli.py) e `swarm make --ids`."""
from __future__ import annotations

from pathlib import Path

from core import log as logevt, sources
from core.atomicio import read_json
from core.paths import Campaign
from core.units_index import units_for
from factories import stages  # noqa: F401  (registra o estágio units, usado por units_for)


def _brolls_do_clip_existente(c: Campaign, cid: str) -> list[dict] | None:
    """Procura o clip.json mais recente da pasta do clipe e devolve seus `broll`, se houver.

    Usado ao re-renderizar um clipe existente via `cmd_clip` / `swarm make`: o `montar_spec`
    monta o spec do zero e não conhece os brolls que já estavam declarados no clip.json anterior.
    Sem esta preservação, os B-rolls configurados no clip.json são descartados e não entram no
    filtro ffmpeg (não aparecem no MP4 final).
    """
    from core.cliplayout import parse_clip_ref

    # Sem criar a pasta: montar_spec roda ANTES de validar/persistir — criar aqui
    # deixava pasta vazia de tentativa falida envenenando o id (rodada guillaume).
    try:
        out_dir = parse_clip_ref(c.root, cid).folder
    except SystemExit:
        return None
    if not out_dir.is_dir():
        return None

    # Layout novo: _fontes/<v>/clip.yaml|json (pega a versão mais recente por nome de pasta)
    from core.cliplayout import read_spec as _read_spec_broll, spec_path as _spec_path_broll
    for vdir in sorted(out_dir.glob("_fontes/*")):
        cj = _spec_path_broll(vdir)
        if cj.is_file():
            try:
                spec_antigo = _read_spec_broll(cj)
                if spec_antigo.get("broll"):
                    return spec_antigo["broll"]
            except (Exception, SystemExit):
                continue

    # Legado: clip.json na raiz ou <receita>-<v>.clip.json
    candidatos = [out_dir / "clip.json"] + sorted(out_dir.glob("*.clip.json"))
    for cj in candidatos:
        if cj.is_file():
            try:
                spec_antigo = read_json(cj)
                if spec_antigo.get("broll"):
                    return spec_antigo["broll"]
            except Exception:
                continue

    return None


def _preroll_bloco(a, recipe: dict, momento: dict | None) -> dict | None:
    """Pré-roll opcional do clipe: vídeo de fundo + voz (TTS) que toca ANTES do conteúdo do episódio.
    A frase (`says`) é informada direta (`--preroll-says`) ou composta a partir do convidado e do
    assunto do clipe: "This is what {guest} talked about {topic}." O tema (`topic`) cai de volta no
    `title` do momento quando não informado. Sem `video` => sem pré-roll.
    Defaults vêm de recipe["tts_preroll"] (ativado só quando enabled=true); flags --preroll-* sobrem os defaults."""
    tts = recipe.get("tts_preroll") or {}
    enabled = bool(tts.get("enabled", False))
    # Sem defaults de receita nem flags CLI => nada
    if not enabled and not any(getattr(a, f"preroll_{k}", None) for k in ("video", "voice", "dur", "start", "volume", "says", "guest", "topic")):
        return None

    video = getattr(a, "preroll_video", "") or tts.get("video", "") or ""
    if not video:
        return None

    pr = {
        "video": video,
        "start_s": float(getattr(a, "preroll_start", tts.get("start_s", 0)) or 0),
        "dur_s": float(getattr(a, "preroll_dur", tts.get("dur_s", 3.0)) or 3.0),
    }
    voice = getattr(a, "preroll_voice", "") or tts.get("voice", "") or ""
    if voice:
        pr["voice"] = voice
        pr["voice_volume"] = float(getattr(a, "preroll_volume", tts.get("volume", 1.0)) or 1.0)
        pr["voice_ia"] = bool(getattr(a, "preroll_voice_ia", tts.get("voice_ia", True)))
    guest = getattr(a, "preroll_guest", "") or tts.get("guest", "") or ""
    topic = getattr(a, "preroll_topic", "") or tts.get("topic", "") or ""
    if not topic and momento:
        topic = momento.get("title", "") or ""
    says = getattr(a, "preroll_says", "") or tts.get("says", "") or ""
    if not says and guest and topic:
        says = f"This is what {guest} talked about {topic}."
    if says:
        pr["says"] = says
    if guest:
        pr["guest"] = guest
    if topic:
        pr["topic"] = topic
    return pr


def _parts_map(idx, segs: list, speed: float, momento: dict | None) -> dict:
    """`segments`: um item por trecho final {ordem, origem_s, final_s, unidades tocadas};
    `partes`: um item por parte do momento {role, u_start, u_end, origem_s, final_s} na ordem
    de reprodução (cold open primeiro). Tempos finais já divididos pela velocidade da receita."""
    from factories.edit.timeline import Timeline
    tl = Timeline([tuple(s) for s in segs], speed)
    segments = []
    for i, ((a, b), off) in enumerate(zip(tl.segments, tl.offsets)):
        unis = [u.uid for u in idx.units if u.start < b and a < u.end]
        segments.append({"ordem": i, "origem_s": [round(a, 3), round(b, 3)],
                         "final_s": [round(off / speed, 3), round((off + b - a) / speed, 3)],
                         "unidades": unis})
    partes = []
    if momento and momento.get("parts"):
        for p in momento["parts"]:
            i0, j0 = idx.span(p["u_start"], p["u_end"])
            us, ue = float(idx.units[i0].start), float(idx.units[j0].end)
            finals = []
            for (a, b), off in zip(tl.segments, tl.offsets):
                lo, hi = max(a, us), min(b, ue)
                if hi > lo:
                    finals.append(((off + lo - a) / speed, (off + hi - a) / speed))
            if finals:
                partes.append({"role": p.get("role", ""), "u_start": p["u_start"], "u_end": p["u_end"],
                               "origem_s": [round(us, 3), round(ue, 3)],
                               "final_s": [round(min(x for x, _ in finals), 3), round(max(y for _, y in finals), 3)]})
    return {"segments": segments, "partes": partes}


def montar_spec(c, a, momento: dict | None = None):
    """Monta o clip.json (sem gravar, sem pré-voo, sem render): -> (spec, recipe, words, warns).
    `momento` (moments/1) dispensa `--run`/`--moment`: o `swarm make --ids` já tem o momento carregado."""
    from factories.edit import camera, recipe as R, render as RD, resolve as RS
    src = sources.caminho(c, a.episode)          # fonte única: --episode é obrigatório com 2+ lives
    _, idx = units_for(c, a.episode)
    from core.policy import campaign_defaults
    recipe = R.load(a.recipe, campaign_defaults(c))
    words = RS.load_words(c, a.episode)
    m = momento
    if a.segs:
        segs = [tuple(map(float, s.split("-"))) for s in a.segs.split(",")]
    else:
        if m is not None:                                                # momento já carregado pelo chamador (`swarm make --ids`)
            ranges = [[m["u_start"], m["u_end"]]]
        elif a.units:
            ranges = [r.split("-") for r in a.units.split(",")]          # "uA-uB,uC-uD": jump cut entre intervalos
        else:
            from core.moments_doc import resolver
            _, m = resolver(c, a.moment, a.run)
            ranges = [[m["u_start"], m["u_end"]]]
        if m and m.get("parts"):          # momento MONTADO: partes na ordem de reprodução (cold open etc.)
            segs = RS.segments_from_parts(idx, words, m["parts"], recipe["cut_rules"])
        else:
            segs = []
            for ua, ub in ranges:
                i, j = idx.span(ua, ub)
                segs += RS.segments_from_units(idx, words, i, j, recipe["cut_rules"])
            segs = RS.normalize_segments(segs)
    cams, warns = [], []
    if not a.no_camera:
        fr = recipe.get("framing", {})
        detect = None
        if fr.get("face_detect") == "mediapipe":
            from factories.vision.api import face as VF
            detect = VF.detect_center
        cams, warns, segs = camera.plan(RD.find_source(c, {"source": str(src)}), segs, c.cameras, recipe["framing"]["default_cx"], words,
                                        roi=fr.get("webcam_roi"), source_w=recipe.get("canvas", {}).get("source_w"),
                                        face_offset_x=fr.get("face_offset_x", 0.0), track_y=bool(fr.get("track_y")),
                                        source_h=fr.get("src_h"), default_y=recipe.get("layout", {}).get("anchor_y_src"),
                                        face_offset_y=fr.get("face_offset_y", 0.0), face_detect=detect,
                                        tracking=bool(recipe.get("tracking", {}).get("enabled")))
    snap_report = []
    dead_air_report = []
    segs_orig = [list(s) for s in segs]
    wav = c.transcricao / "audio" / f"{a.episode}.wav"
    da_cfg = recipe.get("dead_air") or {}
    if wav.exists() and not a.no_snap:
        from factories.edit import seams
        au = seams.Audio(wav)
        segs, snap_report = seams.snap_segments(au, words, [tuple(s) for s in segs], units=idx.units)
        warns += [f"emenda {r['emenda'] + 1}: fala dos dois lados ({r['depois_db'][0]:.0f}/{r['depois_db'][1]:.0f} dB), sem ponto melhor" for r in snap_report if r["ruim_depois"]]
    else:
        au = None
    if da_cfg.get("enabled"):            # corte seco do tempo morto dentro dos trechos (receita pode desligar)
        from factories.edit import seams
        segs, dead_air_report = seams.trim_dead_air(words, [tuple(s) for s in segs], au=au,
                                                    keep_s=float(da_cfg.get("keep_s", 0.25)),
                                                    min_gap_s=float(da_cfg.get("min_gap_s", 0.45)))
        if dead_air_report:
            warns.append(f"tempo morto cortado: {sum(r['removido_s'] for r in dead_air_report):.1f}s em {len(dead_air_report)} silêncio(s)")
    if not getattr(a, "no_camera", False) and not cams and recipe.get("tracking", {}).get("enabled"):
        # Câmeras automáticas (P0, rodada guillaume): receita com tracking e
        # spec sem janelas roda a MESMA detecção do `faces --write` sobre os
        # trechos finais (pós-snap/dead_air) — zero leitura manual de frames.
        # Falha vira SystemExit nomeado com o comando manual exato (autocam).
        from factories.vision.api import autocam
        cams, _warns_auto = autocam.detectar_janelas(
            src, [tuple(s) for s in segs], recipe,
            comando_manual=autocam.comando_manual_faces(c.name, clip=(a.id or "?")))
        warns += [f"câmeras automáticas: {len(cams)} janela(s) detectada(s)"] + list(_warns_auto)
    triggers = []
    for t in a.say:
        phrase, _, fpath = t.partition("=")
        triggers.append({"say": phrase.strip(), "file": fpath.strip()})
    spec = {"schema": "clip/1", "recipe": a.recipe, "campaign": c.name, "episode": a.episode,
            "source": str(src), "offset_s": sources.offset(c, a.episode),
            "segments": [list(s) for s in segs], "cameras": cams, "hook": [h for h in a.hook.split("|") if h] or (m or {}).get("overlay", []),
            "title": a.title or (m or {}).get("title", ""), "tags": [], "triggers": triggers}
    pr = _preroll_bloco(a, recipe, m)
    if pr:
        tts = recipe.get("tts_preroll") or {}
        if bool(tts.get("enabled", False)) and not pr.get("voice") and pr.get("says"):
            from . import tts_preroll as TP
            voz_gerada = TP.gerar(c, a.episode, pr["says"], tts.get("voice"))
            if voz_gerada:
                pr["voice"] = str(voz_gerada)
                pr["voice_ia"] = True
        spec["preroll"] = pr
    if m and m.get("parts"):
        from factories.edit.timeline import Timeline
        spec["phases"] = RS.phases_for_parts(idx, words, m["parts"], recipe["cut_rules"], Timeline([tuple(s) for s in segs], recipe["speed"]).final_dur)
    elif len(segs) >= 4:
        # Corte estendido sem parts (ex.: --segs/--units): phases default plausível
        # (1º=hook, último=payoff, miolo=setup/tension) em vez de exigir declaração
        # manual (ERRO fases_obrigatorias). O autor ajusta os tempos no clip.yaml.
        from factories.edit.timeline import Timeline
        _finale = Timeline([tuple(s) for s in segs], recipe["speed"]).final_dur
        if _finale >= 40.0:
            _ph = RS.phases_default([tuple(s) for s in segs], recipe["speed"])
            if _ph:
                spec["phases"] = _ph
    # parts_map: unidade/segmento de ORIGEM -> faixa na ORDEM FINAL (inclui cold open), para
    # truncar por unidade/faixa final sem converter segundos brutos na mão (que erram com cold open).
    spec["parts_map"] = _parts_map(idx, segs, recipe["speed"], m)
    if m and m.get("id"):
        spec["moment_id"] = m["id"]
    # Decisão/estado de câmera gravados no spec: refs faltantes degradam (AVISO estrutural
    # camera_refs_faltantes); --no-camera é a decisão explícita que libera o render sem refs.
    falt_cam = camera.refs_faltantes(c.cameras)
    if falt_cam:
        spec["camera_refs_faltantes"] = falt_cam
    else:
        for w in warns:
            if w.startswith("[camera_refs_faltantes]") and "arquivos:" in w:
                spec["camera_refs_faltantes"] = [x.strip() for x in w.split("arquivos:", 1)[1].split(")")[0].split(",") if x.strip()]
    if getattr(a, "no_camera", False):
        spec["camera_decision"], spec["no_camera"] = "no_camera", True
    if getattr(a, "cards", ""):
        spec["split_cards"] = {"schema": "split_cards/1", "items": read_json(Path(a.cards))}
    cta = getattr(a, "cta", "") or (m or {}).get("cta_question", "")
    if cta:
        spec["cta_question"] = cta
    cid = a.id or RD.next_clip_id(c)
    spec["id"], spec["nome"] = cid, a.name

    # Preservar do clip anterior só broll com origem autoral declarada (`origem: manual` no item):
    # broll legado preservado sem origem NÃO conta como manual e não pode trunfar o plano novo do
    # broll.md (PRD-3 RF2/Q2, §7.1a) — sem declaração, o plano regenera os itens na versão nova.
    if a.id:
        from .broll_resolve import itens_preservaveis
        broll_antigos = itens_preservaveis(_brolls_do_clip_existente(c, cid))
        if broll_antigos:
            spec["broll"] = broll_antigos
            logevt.step("brolls preservados do clip anterior", cid=cid, qtd=len(broll_antigos))

    # Template de clipe da campanha (bloco "clip" do campanha.json): eyebrow/
    # watermark/hashtags/keywords/caption que o autor preenchia à mão em cada
    # spec. Só preenche o que falta — explícito do autor vence (ClipTemplate.aplicar).
    from core.policy import FilePolicy
    _tpl_clip = FilePolicy().load(c).clip_template
    if not _tpl_clip.vazio():
        _aplicados_tpl = _tpl_clip.aplicar(spec)
        if _aplicados_tpl:
            logevt.step("template de clipe da campanha aplicado", clip=cid, campos=_aplicados_tpl)
    logevt.step("spec montado", episodio=a.episode, clip=cid, receita=a.recipe, trechos=len(segs),
                source=spec.get("source", "") or None)
    if snap_report:
        spec["segments_origem"], spec["snap_report"] = segs_orig, snap_report
    if dead_air_report:
        spec.setdefault("segments_origem", segs_orig)
        spec["dead_air_report"] = dead_air_report
    return spec, recipe, words, warns
