"""Writers do handoff: pacote normalizado (handoff.py) -> OTIO/FCPXML via
OpenTimelineIO tipada (extra `handoff`). O `.kdenlive` manual segue como
comparativo do spike; o caminho real no Kdenlive é importar o `.otio`."""
from __future__ import annotations

import copy
import xml.etree.ElementTree as ET
from pathlib import Path

from core.atomicio import write_text


def _import_otio():
    """Import lazy: sem o extra, o erro nomeia a dependência em vez de quebrar o import do módulo."""
    try:
        import opentimelineio as otio
    except ImportError as e:
        raise SystemExit("OpenTimelineIO não instalado: instale o extra com "
                         "`pip install OpenTimelineIO==0.18.1 otio-fcpx-xml-adapter==1.0.0` "
                         "(ou `pip install -e .[handoff]`)") from e
    return otio


def _caminho_otio(path: Path) -> str:
    """target_url como caminho simples com barras — o import OTIO do Kdenlive junta
    URI file:/// como se fosse relativa ao diretório do projeto (erro 'Cannot open file')."""
    return Path(path).resolve().as_posix()


def _duracao(path: Path, fallback: float) -> float:
    try:
        from core.media_probe import probe_duration
        dur = float(probe_duration(Path(path)))
        return dur if dur > 0 else fallback
    except Exception:
        return fallback


def _track_v1a1(otio, pacote: dict, source_path: Path, source_duration_s: float | None):
    """V1+A1 do episódio: um ExternalReference único (mídia inteira), um Clip por trecho."""
    opentime = otio.opentime
    fps = float(pacote["fps"])
    dur_src = float(source_duration_s) if source_duration_s else _duracao(
        Path(source_path), max((b for _, b in (s["origem_s"] for s in pacote["segments"])), default=0.0))
    ref = otio.schema.ExternalReference(
        target_url=_caminho_otio(Path(source_path)),
        available_range=opentime.TimeRange(
            opentime.RationalTime.from_seconds(0.0, fps),
            opentime.RationalTime.from_seconds(dur_src, fps)))
    v1 = otio.schema.Track(name="V1", kind=otio.schema.TrackKind.Video)
    a1 = otio.schema.Track(name="A1", kind=otio.schema.TrackKind.Audio)
    for seg in pacote["segments"]:
        a, b = (float(seg["origem_s"][0]), float(seg["origem_s"][1]))
        rng = opentime.TimeRange(opentime.RationalTime.from_seconds(a, fps),
                                 opentime.RationalTime.from_seconds(b - a, fps))
        v1.append(otio.schema.Clip(name=seg["nome"], media_reference=ref, source_range=rng))
        a1.append(otio.schema.Clip(name=seg["nome"], media_reference=ref, source_range=rng))
    return v1, a1


def _track_v2(otio, pacote: dict, broll_files: list[Path], broll_durations_s):
    """V2 contígua (Gap/clip/Gap...) com os b-rolls do pacote nos tempos finais."""
    if not pacote.get("broll"):
        return None
    opentime = otio.opentime
    fps = float(pacote["fps"])
    total = float(pacote["segments"][-1]["final_s"][1]) if pacote["segments"] else 0.0
    arquivos = list(broll_files or [])
    durs = list(broll_durations_s or [])
    v2 = otio.schema.Track(name="V2", kind=otio.schema.TrackKind.Video)
    cursor = 0.0
    for i, b in enumerate(pacote["broll"]):
        start, end = float(b["start"]), float(b["end"])
        if start > cursor:
            v2.append(otio.schema.Gap(source_range=opentime.TimeRange(
                opentime.RationalTime.from_seconds(0.0, fps),
                opentime.RationalTime.from_seconds(start - cursor, fps))))
        path = Path(b["file"]) if i >= len(arquivos) else Path(arquivos[i])
        sondada = float(durs[i]) if i < len(durs) and durs[i] else 0.0
        dur = sondada if sondada > 0 else _duracao(path, float(b.get("src_start", 0)) + (end - start))
        ref = otio.schema.ExternalReference(
            target_url=_caminho_otio(path),
            available_range=opentime.TimeRange(
                opentime.RationalTime.from_seconds(0.0, fps),
                opentime.RationalTime.from_seconds(dur, fps)))
        v2.append(otio.schema.Clip(
            name=path.name,
            media_reference=ref,
            source_range=opentime.TimeRange(
                opentime.RationalTime.from_seconds(float(b.get("src_start", 0)), fps),
                opentime.RationalTime.from_seconds(end - start, fps))))
        cursor = end
    if total > cursor:
        v2.append(otio.schema.Gap(source_range=opentime.TimeRange(
            opentime.RationalTime.from_seconds(0.0, fps),
            opentime.RationalTime.from_seconds(total - cursor, fps))))
    return v2


def montar_timeline_otio(pacote: dict, source_path: Path, broll_files=None,
                         source_duration_s: float | None = None, broll_durations_s=None):
    """Pacote -> `otio.schema.Timeline` (V2/V1/A1; título só no roteiro, legenda em SRT avulso)."""
    otio = _import_otio()
    v1, a1 = _track_v1a1(otio, pacote, Path(source_path), source_duration_s)
    tl = otio.schema.Timeline(name=pacote["clip_id"] or "handoff")
    v2 = _track_v2(otio, pacote, list(broll_files or []), broll_durations_s)
    if v2 is not None:
        tl.tracks.append(v2)
    tl.tracks.append(v1)
    tl.tracks.append(a1)
    return tl


def _timeline_so_v1a1(otio, pacote: dict, source_path: Path, source_duration_s: float | None):
    """Timeline enxuta para o adapter FCPX (o modelo storyline achata V2/lanes)."""
    v1, a1 = _track_v1a1(otio, pacote, Path(source_path), source_duration_s)
    tl = otio.schema.Timeline(name=pacote["clip_id"] or "handoff")
    tl.tracks.append(v1)
    tl.tracks.append(a1)
    return tl


def escrever_otio(pacote: dict, source_path: Path, out: Path, broll_files=None,
                  source_duration_s: float | None = None, broll_durations_s=None) -> Path:
    tl = montar_timeline_otio(pacote, source_path, broll_files=broll_files,
                              source_duration_s=source_duration_s,
                              broll_durations_s=broll_durations_s)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    write_text(out, _import_otio().adapters.write_to_string(tl, adapter_name="otio_json"))
    return out


def escrever_fcpxml(pacote: dict, source_path: Path, out: Path,
                    source_duration_s: float | None = None) -> Path:
    """FCPXML pelo adapter oficial, a partir da timeline enxuta V1/A1 (b-roll fica no .otio)."""
    otio = _import_otio()
    if "fcpx_xml" not in otio.adapters.available_adapter_names():
        raise SystemExit("adapter fcpx_xml não instalado: `pip install otio-fcpx-xml-adapter==1.0.0`")
    tl = _timeline_so_v1a1(otio, pacote, Path(source_path), source_duration_s)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    write_text(out, otio.adapters.write_to_string(tl, adapter_name="fcpx_xml"))
    return out


def conteudo_kdenlive(pacote: dict, source_path: Path, molde_path: Path) -> str:
    """Molde MLT -> conteúdo do projeto com um producer clonado por segmento (sem escrever).

    Recusa molde ilegível/sem estrutura e avisa (via SystemExit nomeado) fps divergente
    entre receita e <profile> do molde — os in/out em frames usam o fps do pacote.
    """
    try:
        root = ET.parse(Path(molde_path)).getroot()
    except (ET.ParseError, OSError) as e:
        raise SystemExit(f"molde .kdenlive não reconhecido: {molde_path} ilegível ({e})") from e
    profile = root.find("profile")
    if profile is not None:
        try:
            fps_molde = float(profile.get("frame_rate_num") or 0) / float(profile.get("frame_rate_den") or 1)
        except (TypeError, ValueError, ZeroDivisionError):
            fps_molde = 0.0
        if fps_molde and abs(fps_molde - float(pacote["fps"])) > 1e-6:
            raise SystemExit(f"molde .kdenlive com fps {fps_molde:g} diverge da receita ({pacote['fps']:g}); "
                             "salve o molde na configuração de fps do clipe")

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

    ET.indent(root)
    return '<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(root, encoding="unicode")


def escrever_kdenlive(pacote: dict, source_path: Path, molde_path: Path,
                      srt_path: Path, out: Path) -> Path:
    """Limitação do spike (inventário do molde): `srt_path` fica reservado — legenda vai
    avulsa no SRT e título no roteiro."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    write_text(out, conteudo_kdenlive(pacote, source_path, molde_path))
    return out
