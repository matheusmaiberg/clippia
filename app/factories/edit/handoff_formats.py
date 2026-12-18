"""Writers do spike de handoff: pacote normalizado (handoff.py) -> OTIO/FCPXML.
OTIO é JSON montado à mão (sem dependência nova); .kdenlive entra via molde do usuário."""
from __future__ import annotations

import copy
import json
import xml.etree.ElementTree as ET
from pathlib import Path

from core.atomicio import write_text


def _rt(value: float, fps: float) -> dict:
    return {"OTIO_SCHEMA": "RationalTime.1", "value": float(value), "rate": float(fps)}


def _range(start: float, duration: float, fps: float) -> dict:
    return {"OTIO_SCHEMA": "TimeRange.1",
            "start_time": _rt(start, fps), "duration": _rt(duration, fps)}


def montar_otio(pacote: dict, source_url: str) -> dict:
    """Timeline OTIO mínima: uma track V1 com um ExternalReference por segmento."""
    fps = float(pacote["fps"])
    clips = []
    for seg in pacote["segments"]:
        a, b = seg["origem_s"]
        rng = _range(a, b - a, fps)
        clips.append({
            "OTIO_SCHEMA": "Clip.2",
            "name": seg["nome"],
            "source_range": rng,
            "media_reference": {
                "OTIO_SCHEMA": "ExternalReference.1",
                "target_url": source_url,
                "available_range": rng,
            },
        })
    track = {"OTIO_SCHEMA": "Track.1", "name": "V1", "kind": "Video", "children": clips}
    return {"OTIO_SCHEMA": "Timeline.1", "name": pacote["clip_id"],
            "tracks": {"OTIO_SCHEMA": "Stack.1", "children": [track]}}


def _fcpx_time(s: float, fps: float) -> str:
    frames = float(s) * float(fps)
    if abs(frames - round(frames)) < 1e-6:
        f = round(frames)
        if f == 0:
            return "0s"
        rate = int(fps) if float(fps) == int(fps) else f"{fps:g}"
        return f"{f}/{rate}s"
    return f"{float(s):.3f}".rstrip("0").rstrip(".") + "s"


def montar_fcpxml(pacote: dict, source_url: str) -> str:
    """FCPXML mínimo: um asset da fonte e um asset-clip por segmento, offsets acumulados."""
    fps = float(pacote["fps"])
    root = ET.Element("fcpxml", {"version": "1.10"})
    resources = ET.SubElement(root, "resources")
    rate = int(fps) if fps == int(fps) else f"{fps:g}"
    ET.SubElement(resources, "format", {
        "id": "r1", "name": "FFVideo1920x1080p", "frameDuration": f"1/{rate}s",
        "width": "1920", "height": "1080"})
    ET.SubElement(resources, "asset", {
        "id": "a1", "name": "source", "src": source_url, "format": "r1",
        "hasAudio": "1", "hasVideo": "1"})
    library = ET.SubElement(root, "library")
    event = ET.SubElement(library, "event", {"name": pacote["clip_id"]})
    project = ET.SubElement(event, "project", {"name": pacote["clip_id"]})
    total = pacote["segments"][-1]["final_s"][1] if pacote["segments"] else 0.0
    sequence = ET.SubElement(project, "sequence", {
        "format": "r1", "duration": _fcpx_time(total, fps), "tcStart": "0s"})
    spine = ET.SubElement(sequence, "spine")
    for seg in pacote["segments"]:
        a, b = seg["origem_s"]
        ET.SubElement(spine, "asset-clip", {
            "name": seg["nome"], "ref": "a1",
            "offset": _fcpx_time(seg["final_s"][0], fps),
            "duration": _fcpx_time(b - a, fps),
            "start": _fcpx_time(a, fps)})
    body = ET.tostring(root, encoding="unicode")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + body


def escrever_otio(pacote: dict, source_path: Path, out: Path) -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    data = montar_otio(pacote, Path(source_path).resolve().as_uri())
    write_text(out, json.dumps(data, ensure_ascii=False, indent=2))
    return out


def escrever_fcpxml(pacote: dict, source_path: Path, out: Path) -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    write_text(out, montar_fcpxml(pacote, Path(source_path).resolve().as_uri()))
    return out


def escrever_kdenlive(pacote: dict, source_path: Path, molde_path: Path,
                      srt_path: Path, out: Path) -> Path:
    """Molde MLT -> projeto com um producer clonado por segmento na primeira track.

    Limitação do spike (inventário do molde): sem producer de legenda/título replicável
    a partir do esqueleto validado no melt — `srt_path` fica reservado e a legenda vai
    avulsa; o título vai no roteiro.
    """
    try:
        root = ET.parse(Path(molde_path)).getroot()
    except (ET.ParseError, OSError) as e:
        raise SystemExit(f"molde .kdenlive não reconhecido: {molde_path} ilegível ({e})") from e

    def props(el):
        return {p.get("name"): p.text for p in el.findall("property") if p.get("name")}

    template = next((p for p in root.findall("producer")
                     if props(p).get("mlt_service") == "avformat-novalidate"), None)
    tractor = root.find("tractor[@id='main']")
    if tractor is None:
        tractor = root.find("tractor")
    track = tractor.find("track") if tractor is not None else None
    playlist_id = track.get("producer") if track is not None else None
    playlist = (next((pl for pl in root.findall("playlist") if pl.get("id") == playlist_id), None)
                if playlist_id else None)
    if template is None or playlist is None:
        raise SystemExit("molde .kdenlive não reconhecido: produtor avformat-novalidate ou "
                         "playlist da primeira track do tractor main ausentes")

    fps = float(pacote["fps"])
    source_url = Path(source_path).resolve().as_uri()
    try:
        from core.media_probe import probe_duration
        length = round(probe_duration(Path(source_path)) * fps)
    except Exception:  # fonte de teste/ilegível: mantém o length do produtor-modelo
        length = None

    usados = {el.get("id") for el in root.iter() if el.get("id")}
    idx = list(root).index(template)
    root.remove(template)
    clones = []
    for i, seg in enumerate(pacote["segments"]):
        a, b = seg["origem_s"]
        a_f, b_f = round(a * fps), max(round(a * fps), round(b * fps) - 1)
        clone = copy.deepcopy(template)
        novo_id = f"producer{i}"
        while novo_id in usados:
            novo_id += "_h"
        usados.add(novo_id)
        clone.set("id", novo_id)
        clone.set("in", str(a_f))
        clone.set("out", str(b_f))
        for p in clone.findall("property"):
            if p.get("name") == "resource":
                p.text = source_url
            elif p.get("name") == "length" and length is not None:
                p.text = str(length)
        root.insert(idx + i, clone)
        clones.append((novo_id, b_f - a_f))

    for entry in playlist.findall("entry"):
        playlist.remove(entry)
    for prod_id, dur_f in clones:
        ET.SubElement(playlist, "entry", {"producer": prod_id, "in": "0", "out": str(dur_f)})

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    ET.indent(root)
    write_text(out, '<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(root, encoding="unicode"))
    return out
