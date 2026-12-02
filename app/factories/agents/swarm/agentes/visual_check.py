"""Agente visual_check v1 (VISÃO, atrás de flag): confere um clipe JÁ RENDERIZADO olhando quadros.
Extrai N miniaturas (ffmpeg, JPEG pequeno, ~540 px de largura) em instantes uniformes e envia SÓ essas imagens (nunca vídeo nem áudio) a um modelo free com
entrada `image` (capacidade `vision_check`: o roteador exige `input_modalities: [image]`). Uma requisição por clipe; cache por sha1 dos quadros.
Pergunta: marca d'água do podcast visível? texto legível e em inglês? algo cobrindo rosto ou marca d'água? logo de terceiros? A saída é validada por código
(todos os quadros, booleanos). A conferência visual NÃO substitui o pré-voo nem o olho do usuário: só acrescenta um achado.
Fase opcional do grafo (`swarm-run --with visual_check`): confere o MP4 mais novo `standard-interludes-*.mp4` de cada rascunho; comando avulso: `swarm-visual`.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from .common import Ctx

VERSION = "1"
PROMPTS = ["visual_check"]
FRAME_KEYS = ("watermark_visible", "text_legible", "text_english", "covers_face_or_watermark", "third_party_logo")
OVERALL_KEYS = ("watermark_in_all_frames", "all_text_english", "text_covers_face_or_watermark", "third_party_logo")


def duration(mp4: Path) -> float:
    p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(mp4)], capture_output=True, text=True, timeout=60)
    return float(p.stdout.strip())


def extract_frames(mp4: Path, n: int = 10, width: int = 540) -> list[tuple[float, bytes]]:
    """n quadros JPEG pequenos em instantes uniformes (centro de cada fatia). Só imagem; nada de áudio/vídeo sai daqui."""
    d = duration(mp4)
    out = []
    for k in range(n):
        t = round((k + 0.5) / n * d, 2)
        p = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t}", "-i", str(mp4), "-frames:v", "1", "-vf", f"scale={width}:-2", "-q:v", "5", "-f", "image2pipe", "-vcodec", "mjpeg", "-"],
                           capture_output=True, timeout=120)
        if p.returncode != 0 or not p.stdout:
            raise RuntimeError(f"ffmpeg não extraiu o quadro de {t}s: {p.stderr[-200:]!r}")
        out.append((t, p.stdout))
    return out


def _validate(n: int):
    def v(d) -> str | None:
        if not isinstance(d, dict) or not isinstance(d.get("frames"), list) or not isinstance(d.get("overall"), dict):
            return "faltam 'frames' (lista) e 'overall' (objeto)"
        if len(d["frames"]) != n:
            return f"esperava {n} quadros, vieram {len(d['frames'])}"
        for k, f in enumerate(d["frames"]):
            if not isinstance(f, dict) or any(not isinstance(f.get(x), bool) for x in FRAME_KEYS):
                return f"quadro {k}: precisa dos booleanos {FRAME_KEYS}"
        if any(not isinstance(d["overall"].get(x), bool) for x in OVERALL_KEYS) or d["overall"].get("verdict") not in ("ok", "revisar"):
            return f"overall: precisa dos booleanos {OVERALL_KEYS} e verdict ok|revisar"
        return None
    return v


def check_video(ctx: Ctx, mp4: Path, n: int = 10) -> dict:
    frames = extract_frames(mp4, n)
    user = f"Clipe: {mp4.name}. {n} quadros em ordem (índices 0 a {n - 1}), instantes em segundos: " + ", ".join(f"{i}={t:g}s" for i, (t, _) in enumerate(frames)) + "."
    res = ctx.ask("vision_check", "visual_check", user, _validate(n), task=f"visual_{mp4.stem}", images=[b for _, b in frames])
    d = res.data
    code = []                                                        # medido pelo código sobre as respostas: nunca depende do veredito textual
    if not all(f["watermark_visible"] for f in d["frames"]):
        code.append({"code": "marca_dagua_ausente", "detail": f"{sum(not f['watermark_visible'] for f in d['frames'])}/{n} quadros sem marca d'água (segundo o modelo)"})
    if any(not f["text_english"] for f in d["frames"]):
        code.append({"code": "texto_nao_ingles", "detail": "algum quadro com texto fora do inglês (segundo o modelo)"})
    if any(f["covers_face_or_watermark"] for f in d["frames"]):
        code.append({"code": "cobre_rosto_ou_marca", "detail": "algum quadro com algo cobrindo rosto/marca d'água (segundo o modelo)"})
    if any(f["third_party_logo"] for f in d["frames"]):
        code.append({"code": "logo_de_terceiros", "detail": "algum quadro com logo/marca de terceiros (segundo o modelo)"})
    return {"schema": "visual_check/1", "video": str(mp4), "model": res.model, "n_quadros": n, "tempos_s": [t for t, _ in frames], "bytes_por_quadro": [len(b) for _, b in frames],
            "frames": d["frames"], "overall": d["overall"], "achados": code, "cache": res.cached, "trilha": ctx.calls[-1]["trail"] if ctx.calls else [],
            "aviso": "conferência por modelo de visão: pode errar; o pré-voo e a revisão humana continuam valendo"}


def run(ctx: Ctx) -> dict:
    crt = ctx.inputs["creator"]
    vids = []
    for d in crt.get("drafts", []):
        folder = ctx.c.root / "cuts" / d["segment_id"]
        mp4s = sorted(folder.glob("standard-interludes-*.mp4"), key=lambda p: p.stat().st_mtime)
        if mp4s:
            vids.append((d["id"], mp4s[-1]))
    if ctx.params.get("videos"):
        vids = [(f"v{k}", Path(p)) for k, p in enumerate(ctx.params["videos"], 1)]
    checks = [{"id": i, **check_video(ctx, p, int(ctx.params.get("frames", 10)))} for i, p in vids]
    return {"schema": "visual_check_phase/1", "n_videos": len(checks), "checks": checks,
            "pulado": [] if checks else ["nenhum MP4 renderizado standard-interludes-*.mp4 nas pastas dos rascunhos"]}
