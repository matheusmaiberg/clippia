"""Prova visual de um clip.json: 4–6 quadros do grafo real, sem MP4 nem loudnorm.

`contact.jpg` é a imagem; `contact.json` guarda o hash visual que permite reutilizar
a prova quando somente `music` mudou. Toda escrita é atômica (`.tmp` + rename).
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from core.atomicio import read_json, write_json, write_text
from core.hashing import sha1_bytes, sha1_json

WIDTH = 540
COLS = 2
_FONT_ARIAL = r"C:\Windows\Fonts\arial.ttf"
_FONT_CANDIDATES = (_FONT_ARIAL,
                    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf")


def _fonte_drawtext() -> str | None:
    """Fontfile do label: primeiro legível dos candidatos (arial Win → DejaVu/Liberation Linux); senão None."""
    for cand in _FONT_CANDIDATES:
        p = Path(cand)
        try:
            if p.is_file() and os.access(p, os.R_OK):
                return str(p).replace("\\", "/")
        except OSError:
            continue
    return None


def _tile_label() -> str:
    """Fragmento `drawtext` de timestamp por tile (`%{pts\\:hms}`); vazio sem fonte legível."""
    fonte = _fonte_drawtext()
    if not fonte:
        return ""
    fonte_vf = fonte.replace(":", "\\:")
    fontsize = max(12, (WIDTH // COLS) // 16)
    return (f",drawtext=fontfile='{fonte_vf}':text='%{{pts\\:hms}}'"
            f":x=6:y=6:fontsize={fontsize}:fontcolor=yellow:box=1:boxcolor=black@0.6")


def visual_key(spec: dict, recipe: dict, broll_md: Path | None = None) -> str:
    """Hash de tudo o que pode mudar a imagem; a trilha do spec fica de fora."""
    visual_spec = {k: v for k, v in spec.items() if k != "music"}
    visual_recipe = {**recipe, "audio": {**recipe.get("audio", {}), "loudnorm": None}}
    plano = sha1_bytes(broll_md.read_bytes()) if broll_md and broll_md.is_file() else ""
    return sha1_json({"spec": visual_spec, "recipe": visual_recipe, "broll_md": plano})


def frame_numbers(duration: float, broll: list[dict], fps: int) -> list[int]:
    """Gancho, até três B-rolls, meio e fim; preenche até 4 e limita a 6 quadros."""
    fps = max(1, int(fps))
    last = max(0, int(round(duration * fps)) - 1)
    br = sorted((max(0.0, (float(b["start"]) + float(b["end"])) / 2) for b in broll), key=float)
    if len(br) > 3:
        br = [br[0], br[len(br) // 2], br[-1]]
    candidates = [0.0, *br, duration / 2, max(0.0, duration - 1 / fps)]
    candidates += [duration * x for x in (0.25, 0.75, 1 / 6, 5 / 6)]
    out: list[int] = []
    for t in candidates:
        n = min(last, max(0, int(round(t * fps))))
        if n not in out:
            out.append(n)
        if len(out) == 6:
            break
    return sorted(out)


def metadata_path(contact: Path) -> Path:
    return contact.with_suffix(".json")


def cached(contact: Path, spec: dict, recipe: dict, broll_md: Path | None = None) -> dict | None:
    """Só reutiliza imagem + metadado da mesma entrada visual (inclusive só-música)."""
    meta = metadata_path(contact)
    if not contact.is_file() or not meta.is_file():
        return None
    try:
        doc = read_json(meta)
    except (OSError, ValueError):
        return None
    if doc.get("visual_key") != visual_key(spec, recipe, broll_md):
        return None
    if doc.get("tile_labels") is None:  # legado pré-PR sem a chave: invalida o cache uma vez
        return None
    return {"ok": True, "contact_sheet": str(contact), "cache": True,
            "motivo": "somente_musica_ou_noop", "frames": doc.get("frames", [])}


def generate(plan, fonts: Path, contact: Path, duration: float, broll: list[dict], fps: int,
             *, runner=None) -> list[int]:
    """Extrai os quadros pelo MESMO `graph.Plan` do render, sem encode de MP4/áudio."""
    frames = frame_numbers(duration, broll, fps)
    if not frames:
        raise SystemExit("prova visual: clipe sem quadros")
    rows = (len(frames) + COLS - 1) // COLS
    selected = "+".join(f"eq(n,{n})" for n in frames)
    proof_filter = (plan.filter + f";\n[v]fps={int(fps)},select='{selected}',"
                    f"scale={WIDTH // COLS}:-2{_tile_label()},tile={COLS}x{rows}:nb_frames={len(frames)}:padding=0:margin=0[contact]")
    contact.parent.mkdir(parents=True, exist_ok=True)
    filter_path = contact.with_suffix(".filter.txt")
    write_text(filter_path, proof_filter)
    tmp = contact.with_name(contact.name + ".tmp")
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    for args in plan.inputs:
        cmd += args
    cmd += ["-/filter_complex", os.path.relpath(filter_path, fonts), "-map", "[contact]",
            "-frames:v", "1", "-an", "-c:v", "mjpeg", "-q:v", "3", "-f", "image2", str(tmp)]
    run = runner or subprocess.run
    try:
        p = run(cmd, cwd=str(fonts), capture_output=True, text=True, timeout=900)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise SystemExit(f"ffmpeg da prova visual falhou: {e}")
    if p.returncode != 0 or not tmp.is_file():
        detail = (p.stderr or p.stdout or "sem contact.jpg")[-500:]
        raise SystemExit(f"ffmpeg da prova visual saiu com código {p.returncode}: {detail}")
    os.replace(tmp, contact)
    return frames


def save_metadata(contact: Path, spec: dict, recipe: dict, broll_md: Path | None, frames: list[int]) -> None:
    write_json(metadata_path(contact), {"schema": "contact-sheet/1", "visual_key": visual_key(spec, recipe, broll_md),
                                        "contact": contact.name, "width": WIDTH, "frames": frames,
                                        "tile_labels": _fonte_drawtext() is not None}, indent=1)
