"""Writers do spike de handoff: pacote normalizado (handoff.py) -> OTIO/FCPXML.
OTIO é JSON montado à mão (sem dependência nova); .kdenlive entra via molde do usuário."""
from __future__ import annotations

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
