"""Monta o clip.json de um momento/unidades/trechos (sem gravar, sem pré-voo, sem render). Compartilhado por `clip` (edit/cli.py) e `swarm make --ids`."""
from __future__ import annotations

from pathlib import Path

from core import log as logevt, sources
from core.atomicio import read_json
from core.units_index import units_for
from factories import stages  # noqa: F401  (registra o estágio units, usado por units_for)


def montar_spec(c, a, momento: dict | None = None):
    """Monta o clip.json (sem gravar, sem pré-voo, sem render): -> (spec, recipe, words, warns).
    `momento` (moments/1) dispensa `--run`/`--moment`: o `swarm make --ids` já tem o momento carregado."""
    from factories.edit import camera, recipe as R, render as RD, resolve as RS
    src = sources.caminho(c, a.episode)          # fonte única: --episode é obrigatório com 2+ lives
    _, idx = units_for(c, a.episode)
    recipe = R.load(a.recipe)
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
            if a.run:
                m = next((m for m in read_json(c.runs / a.run / "moments.json")["moments"] if m["id"] == a.moment), None)
                if m is None:
                    raise SystemExit(f"momento {a.moment} não existe em {a.run}")
            else:
                # R9: id estável permite resolver o momento sem passar --run (run mais recente que o tem)
                for rp in sorted(c.runs.glob("*/moments.json"), reverse=True):
                    m = next((x for x in read_json(rp)["moments"] if x.get("id") == a.moment), None)
                    if m is not None:
                        break
                if m is None:
                    raise SystemExit(f"momento {a.moment} não existe em nenhum run; informe --run <nome>")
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
            from factories.vision import face as VF
            detect = VF.detect_center
        cams, warns, segs = camera.plan(RD.find_source(c, {"source": str(src)}), segs, c.cameras, recipe["framing"]["default_cx"], words,
                                        roi=fr.get("webcam_roi"), source_w=recipe.get("canvas", {}).get("source_w"),
                                        face_offset_x=fr.get("face_offset_x", 0.0), track_y=bool(fr.get("track_y")),
                                        source_h=fr.get("src_h"), default_y=recipe.get("layout", {}).get("anchor_y_src"),
                                        face_offset_y=fr.get("face_offset_y", 0.0), face_detect=detect,
                                        tracking=bool(recipe.get("tracking", {}).get("enabled")))
    snap_report = []
    wav = c.transcricao / "audio" / f"{a.episode}.wav"
    if wav.exists() and not a.no_snap:
        from factories.edit import seams
        segs_orig = [list(s) for s in segs]
        segs, snap_report = seams.snap_segments(seams.Audio(wav), words, [tuple(s) for s in segs], units=idx.units)
        warns += [f"emenda {r['emenda'] + 1}: fala dos dois lados ({r['depois_db'][0]:.0f}/{r['depois_db'][1]:.0f} dB), sem ponto melhor" for r in snap_report if r["ruim_depois"]]
    triggers = []
    for t in a.say:
        phrase, _, fpath = t.partition("=")
        triggers.append({"say": phrase.strip(), "file": fpath.strip()})
    spec = {"schema": "clip/1", "recipe": a.recipe, "campaign": c.name, "episode": a.episode,
            "source": str(src), "offset_s": sources.offset(c, a.episode),
            "segments": [list(s) for s in segs], "cameras": cams, "hook": [h for h in a.hook.split("|") if h] or (m or {}).get("overlay", []),
            "title": a.title or (m or {}).get("title", ""), "tags": [], "triggers": triggers}
    if m and m.get("parts"):
        from factories.edit.timeline import Timeline
        spec["phases"] = RS.phases_for_parts(idx, words, m["parts"], recipe["cut_rules"], Timeline([tuple(s) for s in segs], recipe["speed"]).final_dur)
    if getattr(a, "cards", ""):
        spec["split_cards"] = {"schema": "split_cards/1", "items": read_json(Path(a.cards))}
    cta = getattr(a, "cta", "") or (m or {}).get("cta_question", "")
    if cta:
        spec["cta_question"] = cta
    cid = a.id or RD.next_clip_id(c)
    spec["id"], spec["nome"] = cid, a.name
    logevt.step("spec montado", episodio=a.episode, clip=cid, receita=a.recipe, trechos=len(segs),
                source=spec.get("source", "") or None)
    if snap_report:
        spec["segments_origem"], spec["snap_report"] = segs_orig, snap_report
    return spec, recipe, words, warns
