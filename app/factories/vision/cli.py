"""Comando `faces`: rastreia a webcam com MediaPipe e grava janelas no contrato `faceboxes/1`.

Sem LLM, sem rede, sem gerar mídia — o modelo só devolve coordenadas. O `clip.json` só é tocado com `--write`.
"""
from __future__ import annotations

import re

from core import log as logevt
from core.atomicio import read_json, write_json
from core.cliargs import add_campaign_args
from core.paths import Campaign
from core.settings import load as settings


def cmd_faces(a) -> None:
    from factories.edit import recipe as R, render as RD
    from . import face

    c = Campaign.find(a.campaign)
    if not re.fullmatch(r"C\d+", str(a.clip)):
        raise SystemExit(f"--clip deve ser um id C## (ex.: C24); veio {a.clip!r}")
    out_dir = c.cortes / a.clip
    metadados = out_dir / settings().naming.clipes["metadados"]
    spec_path = metadados / "clip.json"
    if not spec_path.exists():
        raise SystemExit(f"clip {a.clip} não encontrado em {metadados}")
    spec = read_json(spec_path)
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
        write_json(spec_path, spec, indent=1)
    print(f"{a.clip}: {len(samples)} amostras, {len(windows)} janelas, {len(warns)} avisos -> {out}")
    for w in warns[:5]:
        print("  aviso:", w)
    if a.write:
        print(f"  cameras gravadas em {spec_path}")
    logevt.step("faceboxes", clip=a.clip, amostras=len(samples), janelas=len(windows), avisos=len(warns), detector=face.DETECTOR)
    return {"clip": a.clip, "janelas": windows, "avisos": warns, "faceboxes": str(out)}


def register(sub) -> None:
    sp = sub.add_parser("faces", help="rastreia a webcam por detecção de rosto local (sem LLM)")
    add_campaign_args(sp)
    sp.set_defaults(fn=cmd_faces)
    sp.add_argument("--clip", required=True, help="id do clipe (C##)")
    sp.add_argument("--recipe", default="", help="padrão: recipe do clip.json")
    sp.add_argument("--roi", default="", help="x0,y0,x1,y1 normalizados; padrão: framing.webcam_roi da receita")
    sp.add_argument("--step", type=float, default=0.5, help="passo de amostragem em segundos (padrão: 0.5)")
    sp.add_argument("--threshold", type=float, default=24.0, help="deslocamento em px para abrir janela (padrão: 24)")
    sp.add_argument("--write", action="store_true", help="grava as janelas em clip.json.cameras")
