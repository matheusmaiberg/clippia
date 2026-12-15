"""Comando `faces`: rastreia a webcam com MediaPipe e grava janelas no contrato `faceboxes/1`.

Sem LLM, sem rede, sem gerar mídia — o modelo só devolve coordenadas. O `clip.json` só é tocado com `--write`.
"""
from __future__ import annotations

import re
from pathlib import Path

from core import log as logevt
from core.atomicio import read_json, write_json
from core.cliargs import add_campaign_args
from core.paths import Campaign
from core.settings import load as settings
from core.cliplayout import clip_dir, parse_clip_ref


def cmd_faces(a) -> None:
    from factories.edit import recipe as R, render as RD
    from . import face

    c = Campaign.find(a.campaign)
    try:
        cr = parse_clip_ref(c.root, str(a.clip))
    except SystemExit as e:
        raise SystemExit(f"--clip deve ser um id C## (ex.: C24), número (ex.: 1), ou 'NNN Título'; veio {a.clip!r}: {e}")
    out_dir = clip_dir(c, cr.folder.name)
    metadados = out_dir / settings().naming.clipes["metadados"]
    from core.cliplayout import spec_path as _sp_vis, read_spec as _rs_vis, promoted_clip as _pc_vis
    spec_path = _sp_vis(metadados)
    if not spec_path.exists():
        _prom = _pc_vis(out_dir)
        spec_path = _prom[0] if _prom else spec_path
    if not spec_path.exists():
        raise SystemExit(f"clip {a.clip} não encontrado em {metadados}")
    spec = _rs_vis(spec_path)
    recipe = R.load(a.recipe or spec.get("recipe", "gaming/split-uefn"))
    fr = recipe.get("framing", {})
    roi = tuple(float(x) for x in a.roi.split(",")) if a.roi else tuple(fr.get("webcam_roi") or ())
    if len(roi) != 4:
        raise SystemExit("ROI ausente: use --roi x0,y0,x1,y1 ou framing.webcam_roi na receita")
    sw = float(recipe.get("canvas", {}).get("source_w") or 1280)
    sh = float(fr.get("src_h") or recipe.get("layout", {}).get("src_h") or 720)
    segs = [tuple(map(float, s)) for s in spec.get("segments", [])]
    if not segs:
        raise SystemExit("clip.json sem segments")
    src = RD.find_source(c, {"source": spec.get("source") or ""})
    windows, samples, warns = face.track(
        src, segs, roi, sw, sh,
        float(fr.get("default_cx", sw / 2)),
        float(recipe.get("layout", {}).get("anchor_y_src", 0.0)),
        step=float(a.step), threshold=float(a.threshold),
    )
    doc = {
        "schema": "faceboxes/1",
        "clip": a.clip,
        "episodio": spec.get("episode", ""),
        "receita": recipe["name"],
        "detector": face.DETECTOR,
        "modelo": face.MODEL.name,
        "roi": list(roi),
        "passo_s": float(a.step),
        "limiar_px": float(a.threshold),
        "fonte": str(spec.get("source") or ""),
        "janelas": windows,
        "amostras": samples,
        "avisos": warns,
    }
    out = metadados / "faceboxes.json"
    write_json(out, doc, indent=1)
    if a.write:
        spec["cameras"] = windows
        if spec_path.suffix == ".yaml":
            from core.yamlstrict import write_canonical as _wc_vis
            _wc_vis(spec_path, spec)
        else:
            write_json(spec_path, spec, indent=1)
    print(f"{a.clip}: {len(samples)} amostras, {len(windows)} janelas, {len(warns)} avisos -> {out}")
    for w in warns[:5]:
        print("  aviso:", w)
    if a.write:
        print(f"  cameras gravadas em {spec_path}")
    logevt.step("faceboxes", clip=a.clip, amostras=len(samples), janelas=len(windows), avisos=len(warns), detector=face.DETECTOR)
    return {"clip": a.clip, "janelas": windows, "avisos": warns, "faceboxes": str(out)}


def cmd_track(a) -> None:
    """Trajetória do rosto (track/1) + gráfico e contact sheet. Não renderiza: o render recalcula/reaproveita o mesmo track.json."""
    from factories.edit import recipe as R, render as RD
    from factories.edit.timeline import Timeline
    from core.naming import output_stem
    from . import track as T
    from core.cliplayout import clip_dir, parse_clip_ref

    c = Campaign.find(a.campaign)
    try:
        cr = parse_clip_ref(c.root, str(a.clip))
    except SystemExit as e:
        raise SystemExit(f"--clip deve ser um id C## (ex.: C01), número (ex.: 1), ou 'NNN Título'; veio {a.clip!r}: {e}")
    out_dir = clip_dir(c, cr.folder.name)
    metadados = out_dir / settings().naming.clipes["metadados"]
    from core.cliplayout import spec_path as _sp_vis2, read_spec as _rs_vis2, promoted_clip as _pc_vis2
    spec_f = _sp_vis2(metadados)
    if not spec_f.exists():                                  # layout novo: spec da versão promovida; legado: `<receita>.clip.json`
        _prom2 = _pc_vis2(out_dir)
        if _prom2:
            spec_f = _prom2[0]
    if not spec_f.exists():
        found = sorted(metadados.glob("*.clip.json"))
        if a.recipe:
            found = [f for f in found if f.name == f"{output_stem(a.recipe, '')}.clip.json"] or found
        if len(found) != 1:
            raise SystemExit(f"{a.clip}: esperava 1 spec (clip.yaml/clip.json) em {metadados}, achei {[f.name for f in found] or 'nenhum'}; use --recipe")
        spec_f = found[0]
    spec = _rs_vis2(spec_f)
    rname = a.recipe or spec["recipe"]
    recipe = R.load(rname, spec.get("overrides"))
    if not recipe.get("tracking", {}).get("enabled"):
        raise SystemExit(f"receita {rname} não liga tracking (tracking.enabled)")
    tl = Timeline([tuple(s) for s in spec["segments"]], recipe["speed"])
    src = RD.find_source(c, spec)
    rn = output_stem(rname, "")
    out = metadados / f"{rn}.track.json"
    doc = T.track_for_clip(c, spec, recipe, src, tl, out, force=a.force)
    segs = [tuple(s) for s in tl.segments]
    cache = Path(c.cache_dir) / "track" / f"{T._cache_key(src, segs, doc['detector'])}.json"
    T.plot(doc, read_json(cache), metadados / f"{rn}.track.png")
    T.sheet(doc, src, metadados / f"{rn}.track-sheet.jpg")
    m = doc["metricas"]
    print(f"{a.clip}: {m['blocos']} blocos, {len(doc['chaves'])} chaves, detecção {m['deteccao']:.0%}, nariz no terço central {m['terco_central']:.0%}, EC {m.get('ec') if m.get('ec') is None else format(m['ec'], '.2%')}, "
          f"vel p95 {m['vel_p95_px_fonte']} px/frame -> {out}")
    for w in doc["avisos"]:
        print("  aviso:", w)
    logevt.step("track", clip=a.clip, blocos=m["blocos"], chaves=len(doc["chaves"]), avisos=len(doc["avisos"]))
    return {"clip": a.clip, "metricas": m, "avisos": doc["avisos"], "track": str(out)}


def register(sub) -> None:
    sp = sub.add_parser("track", help="trajetória do rosto: o quadro segue a cabeça")
    add_campaign_args(sp)
    sp.set_defaults(fn=cmd_track)
    sp.add_argument("--clip", required=True, help="id do clipe (C##)")
    sp.add_argument("--recipe", default="", help="padrão: recipe do clip.json (precisa de tracking.enabled)")
    sp.add_argument("--force", action="store_true", help="recalcula o track.json mesmo com chave igual (o cache bruto de detecção é mantido)")
    _register_faces(sub)


def _register_faces(sub) -> None:
    sp = sub.add_parser("faces", help="rastreia a webcam por detecção de rosto local (sem LLM)")
    add_campaign_args(sp)
    sp.set_defaults(fn=cmd_faces)
    sp.add_argument("--clip", required=True, help="id do clipe (C##)")
    sp.add_argument("--recipe", default="", help="padrão: recipe do clip.json")
    sp.add_argument("--roi", default="", help="x0,y0,x1,y1 normalizados; padrão: framing.webcam_roi da receita")
    sp.add_argument("--step", type=float, default=0.5, help="passo de amostragem em segundos (padrão: 0.5)")
    sp.add_argument("--threshold", type=float, default=24.0, help="deslocamento em px para abrir janela (padrão: 24)")
    sp.add_argument("--write", action="store_true", help="grava as janelas em clip.json.cameras")
