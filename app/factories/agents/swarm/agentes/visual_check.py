"""Agente visual_check v1 (VISÃO, atrás de flag): confere um clipe JÁ RENDERIZADO olhando quadros.
Extrai N miniaturas (ffmpeg, JPEG pequeno, ~540 px de largura) em instantes uniformes e envia SÓ essas imagens (nunca vídeo nem áudio) a um modelo free com
entrada `image` (capacidade `vision_check`: o roteador exige `input_modalities: [image]`). Uma requisição por clipe; cache por sha1 dos quadros.
Pergunta: marca d'água do podcast visível? texto legível e em inglês? algo cobrindo rosto ou marca d'água? logo de terceiros? A saída é validada por código
(todos os quadros, booleanos). A conferência visual NÃO substitui o pré-voo nem o olho do usuário: só acrescenta um achado.
Fase opcional do grafo (`swarm-run --with visual_check`): confere o MP4 mais novo `interlude-*.mp4` de cada rascunho; comando avulso: `swarm-visual`.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from .common import Ctx
from core import log as clog
from core.cliplayout import clip_dir, parse_clip_ref

VERSION = "1"
PROMPTS = ["visual_check"]
FRAME_KEYS = ("watermark_visible", "text_legible", "text_english", "covers_face_or_watermark", "third_party_logo")
OVERALL_KEYS = ("watermark_in_all_frames", "all_text_english", "text_covers_face_or_watermark", "third_party_logo")


def duration(mp4: Path) -> float:
    p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(mp4)], capture_output=True, text=True, timeout=60)
    return float(p.stdout.strip())


def extract_frames(mp4: Path, n: int = 10, width: int = 540) -> list[tuple[float, bytes]]:
    """n quadros JPEG pequenos em instantes uniformes (centro de cada fatia). Só imagem; nada de áudio/vídeo sai daqui.
    REQ-LOG-05: em falha de extração, loga erro com codigo="ffmpeg_extract_failed" e continua (pula o quadro)."""
    d = duration(mp4)
    out = []
    for k in range(n):
        t = round((k + 0.5) / n * d, 2)
        p = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t}", "-i", str(mp4), "-frames:v", "1", "-vf", f"scale={width}:-2", "-q:v", "5", "-f", "image2pipe", "-vcodec", "mjpeg", "-"],
                           capture_output=True, timeout=120)
        if p.returncode != 0 or not p.stdout:
            clog.error(f"ffmpeg não extraiu o quadro de {t}s: {p.stderr[-200:]!r}", codigo="ffmpeg_extract_failed", video=str(mp4), frame_index=k, timestamp=t)
            continue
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
    import time
    from core import log as clog
    from core.cliplayout import clip_dir, parse_clip_ref
    clog.step("iniciando visual_check")
    t0 = time.perf_counter()
    crt = ctx.inputs["creator"]
    
    # Carregar resultados do compliance_check para correlação
    compliance_data = ctx.inputs.get("compliance_check", {})
    compliance_by_id = {c["id"]: c for c in compliance_data.get("candidates", [])}
    
    vids = []
    for d in crt.get("drafts", []):
        try:
            cr = parse_clip_ref(ctx.c.root, d["segment_id"])
        except SystemExit:
            continue
        folder = clip_dir(ctx.c, cr.folder.name)
        mp4s = sorted(folder.glob("interlude-*.mp4"), key=lambda p: p.stat().st_mtime)
        if mp4s:
            vids.append((d["id"], mp4s[-1]))
    if ctx.params.get("videos"):
        vids = [(f"v{k}", Path(p)) for k, p in enumerate(ctx.params["videos"], 1)]
    
    checks = []
    for i, (cand_id, mp4) in enumerate(vids):
        vc = check_video(ctx, mp4, int(ctx.params.get("frames", 10)))
        vc["id"] = i
        # Adicionar referência ao compliance_check do momento correspondente
        comp = compliance_by_id.get(cand_id, {})
        if comp:
            vc["compliance_moment"] = {
                "erros": comp.get("erros", []),
                "avisos": comp.get("avisos", []),
                "tem_erro": comp.get("tem_erro", False),
            }
            # Correlacionar achados de visão com compliance_check
            vc["correlacao"] = _correlate_findings(vc.get("achados", []), comp)
        checks.append(vc)
    
    dt = time.perf_counter() - t0
    clog.step(f"visual_check concluído: {len(checks)} vídeos conferidos")
    clog.metric("phase_duration_s", round(dt, 3), phase="visual_check", videos=len(checks))
    return {"schema": "visual_check_phase/1", "n_videos": len(checks), "checks": checks,
            "pulado": [] if checks else ["nenhum MP4 renderizado interlude-*.mp4 nas pastas dos rascunhos"]}


def _correlate_findings(vc_achados: list[dict], comp: dict) -> list[dict]:
    """Correlaciona achados de visão com compliance_check de texto."""
    out = []
    comp_codes = {f["code"] for f in comp.get("erros", []) + comp.get("avisos", [])}
    
    # Mapear códigos de visão para códigos de compliance
    mapping = {
        "texto_nao_ingles": ["japones", "menciona_ia"],  # compliance_check pega japonês/IA no texto
        "logo_de_terceiros": ["marca_no_texto", "logo_no_quadro"],  # compliance_check pega marca no texto/logo no quadro
        "marca_dagua_ausente": [],  # só visual
        "cobre_rosto_ou_marca": [],  # só visual
    }
    
    for vc in vc_achados:
        vc_code = vc.get("code", "")
        related = mapping.get(vc_code, [])
        found_in_comp = [c for c in related if c in comp_codes]
        if found_in_comp:
            out.append({"visual_code": vc_code, "compliance_codes": found_in_comp, "detail": f"Visão confirmou: {vc['detail']}; compliance_check já tinha: {', '.join(found_in_comp)}"})
        elif vc_code in ("texto_nao_ingles", "logo_de_terceiros"):
            # Achado de visão sem correspondência no compliance_check = novo achado
            out.append({"visual_code": vc_code, "compliance_codes": [], "detail": f"Novo achado visual (não estava no compliance_check): {vc['detail']}"})
    return out
