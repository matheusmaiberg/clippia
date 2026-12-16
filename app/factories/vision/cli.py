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


def spec_explicito(a) -> Path | None:
    """`--spec <clip.yaml|json>` explícito: contorna a resolução por pasta do clipe
    (promovido/versão única — beco quando há 2+ versões sem render, rodada
    guillaume). Sem a flag, None e o comportamento atual vale intacto."""
    raw = str(getattr(a, "spec", "") or "").strip()
    if not raw:
        return None
    p = Path(raw).expanduser()
    if not p.is_file():
        raise SystemExit(f"--spec {raw!r} não existe ou não é arquivo; passe o caminho do clip.yaml/clip.json da versão")
    return p.resolve()


def cmd_faces(a) -> None:
    from factories.edit.api import recipe as R, render as RD
    from . import face

    c = Campaign.find(a.campaign)
    spec_exp = spec_explicito(a)
    if spec_exp is not None:
        spec_path = spec_exp
        _meta = settings().naming.clipes["metadados"]
        out_dir = spec_path.parent.parent.parent if spec_path.parent.parent.name == _meta else spec_path.parent.parent
        metadados = spec_path.parent
    else:
        if not getattr(a, "clip", ""):
            raise SystemExit("--clip ou --spec obrigatório (ex.: --clip C24 ou --spec cortes/024 Título/_fontes/a/clip.yaml)")
        try:
            cr = parse_clip_ref(c.root, str(a.clip))
        except SystemExit as e:
            raise SystemExit(f"--clip deve ser um id C## (ex.: C24), número (ex.: 1), ou 'NNN Título'; veio {a.clip!r}: {e}")
        out_dir = clip_dir(c, cr.folder.name)
        metadados = out_dir / settings().naming.clipes["metadados"]
        from core.cliplayout import spec_path as _sp_vis, promoted_clip as _pc_vis, sole_version_spec as _sole_vis
        spec_path = _sp_vis(metadados)
        if not spec_path.exists():
            _prom = _pc_vis(out_dir)
            spec_path = _prom[0] if _prom else (_sole_vis(out_dir) or spec_path)
        if not spec_path.exists():
            raise SystemExit(f"clip {a.clip} não encontrado em {metadados}")
    from core.cliplayout import read_spec as _rs_vis
    spec = _rs_vis(spec_path)
    if not getattr(a, "clip", ""):
        a.clip = str(spec.get("id") or out_dir.name)
    recipe = R.load(a.recipe or spec.get("recipe", "gaming/gameplay"))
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
    from factories.edit.api import recipe as R, render as RD
    from factories.edit.api import Timeline
    from core.naming import output_stem
    from . import track as T
    from core.cliplayout import clip_dir, parse_clip_ref

    c = Campaign.find(a.campaign)
    spec_exp2 = spec_explicito(a)
    if spec_exp2 is not None:
        spec_f = spec_exp2
        _meta2 = settings().naming.clipes["metadados"]
        out_dir = spec_f.parent.parent.parent if spec_f.parent.parent.name == _meta2 else spec_f.parent.parent
        metadados = spec_f.parent
    else:
        if not getattr(a, "clip", ""):
            raise SystemExit("--clip ou --spec obrigatório (ex.: --clip C01 ou --spec cortes/001 Título/_fontes/a/clip.yaml)")
        try:
            cr = parse_clip_ref(c.root, str(a.clip))
        except SystemExit as e:
            raise SystemExit(f"--clip deve ser um id C## (ex.: C01), número (ex.: 1), ou 'NNN Título'; veio {a.clip!r}: {e}")
        out_dir = clip_dir(c, cr.folder.name)
        metadados = out_dir / settings().naming.clipes["metadados"]
        from core.cliplayout import spec_path as _sp_vis2, promoted_clip as _pc_vis2, sole_version_spec as _sole_vis2
        spec_f = _sp_vis2(metadados)
        if not spec_f.exists():                                  # layout novo: spec da versão promovida; legado: `<receita>.clip.json`
            _prom2 = _pc_vis2(out_dir)
            if _prom2:
                spec_f = _prom2[0]
            elif _sole_vis2(out_dir):                            # spec sem render ainda (sem saida.json): única versão vale
                spec_f = _sole_vis2(out_dir)
        if not spec_f.exists():
            found = sorted(metadados.glob("*.clip.json"))
            if a.recipe:
                found = [f for f in found if f.name == f"{output_stem(a.recipe, '')}.clip.json"] or found
            if len(found) != 1:
                raise SystemExit(f"{a.clip}: esperava 1 spec (clip.yaml/clip.json) em {metadados}, achei {[f.name for f in found] or 'nenhum'}; use --recipe ou --spec")
            spec_f = found[0]
    from core.cliplayout import read_spec as _rs_vis2
    spec = _rs_vis2(spec_f)
    if not getattr(a, "clip", ""):
        a.clip = str(spec.get("id") or out_dir.name)
    rname = a.recipe or spec["recipe"]
    recipe = R.load(rname, spec.get("overrides"))
    if not recipe.get("tracking", {}).get("enabled"):
        raise SystemExit(f"receita {rname} não liga tracking (tracking.enabled)")
    tl = Timeline([tuple(s) for s in spec["segments"]], recipe["speed"])
    src = RD.find_source(c, spec)
    rn = output_stem(rname, "")
    out = metadados / f"{rn}.track.json"
    doc = T.track_for_clip(c, spec, recipe, src, tl, out, force=a.force)
    from .trackdoc import TrackDocument
    td = TrackDocument.from_dict(doc)
    segs = [tuple(s) for s in tl.segments]
    cache = Path(c.cache_dir) / "track" / f"{T._cache_key(src, segs, td.detector)}.json"
    T.plot(doc, read_json(cache), metadados / f"{rn}.track.png")
    T.sheet(doc, src, metadados / f"{rn}.track-sheet.jpg")
    m = td.metricas
    print(f"{a.clip}: {m['blocos']} blocos, {len(td.chaves)} chaves, detecção {m['deteccao']:.0%}, nariz no terço central {m['terco_central']:.0%}, EC {m.get('ec') if m.get('ec') is None else format(m['ec'], '.2%')}, "
          f"vel p95 {m['vel_p95_px_fonte']} px/frame -> {out}")
    for w in td.avisos:
        print("  aviso:", w)
    logevt.step("track", clip=a.clip, blocos=m["blocos"], chaves=len(td.chaves), avisos=len(td.avisos))
    return {"clip": a.clip, "metricas": m, "avisos": list(td.avisos), "track": str(out)}


def register(sub) -> None:
    sp = sub.add_parser("track", help="trajetória do rosto: o quadro segue a cabeça")
    add_campaign_args(sp)
    sp.set_defaults(fn=cmd_track)
    sp.add_argument("--clip", default="", help="id do clipe (C##); dispensável com --spec explícito")
    sp.add_argument("--spec", default="", help="clip.yaml/clip.json explícito da versão: contorna a resolução por pasta (promovido/versão única)")
    sp.add_argument("--recipe", default="", help="padrão: recipe do clip.json (precisa de tracking.enabled)")
    sp.add_argument("--force", action="store_true", help="recalcula o track.json mesmo com chave igual (o cache bruto de detecção é mantido)")
    _register_faces(sub)


def _register_faces(sub) -> None:
    sp = sub.add_parser("faces", help="rastreia a webcam por detecção de rosto local (sem LLM)")
    add_campaign_args(sp)
    sp.set_defaults(fn=cmd_faces)
    sp.add_argument("--clip", default="", help="id do clipe (C##); dispensável com --spec explícito")
    sp.add_argument("--spec", default="", help="clip.yaml/clip.json explícito da versão: contorna a resolução por pasta (promovido/versão única)")
    sp.add_argument("--recipe", default="", help="padrão: recipe do clip.json")
    sp.add_argument("--roi", default="", help="x0,y0,x1,y1 normalizados; padrão: framing.webcam_roi da receita")
    sp.add_argument("--step", type=float, default=0.5, help="passo de amostragem em segundos (padrão: 0.5)")
    sp.add_argument("--threshold", type=float, default=24.0, help="deslocamento em px para abrir janela (padrão: 24)")
    sp.add_argument("--write", action="store_true", help="grava as janelas em clip.json.cameras")
