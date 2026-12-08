"""Prova de um template `interlude-template/1`: lint + sonda do JS + stills (HyperFrames `snapshot`) + `hyperframes check` + medidas de pixel + quadros compostos para o crítico de visão.

  prove()      tudo acima para UM template em memória (o catálogo só enxerga o arquivo depois que o agente o aceita). Resultado serializável.
  composite()  still (RGBA/RGB) por cima de um quadro de podcast real + logo da marca d'água + guias das zonas (magenta = marca d'água, ciano = faixa da legenda) -> JPEG.
Medidas objetivas (numpy sobre os stills em cinza): contraste (desvio-padrão da luminância), preenchimento (pixels que fogem do tom dominante), movimento (diferença entre stills),
luminância da zona da marca d'água (placa de tom médio: o logo preto e branco não pode sumir). Nada aqui importa a `edit`: marcas/compliance entram por injeção (ou pela lista global).
"""
from __future__ import annotations

import json
import re
import subprocess
import threading
from pathlib import Path

import numpy as np

from core.paths import PROJECT_ROOT

from . import ai_templates as AT
from . import interludes as MI

BLOCK = {"schema", "nome", "version", "dur_s", "area", "bg", "transicao", "params", "params_default", "tamanho", "placeholder", "token_proibido", "tag", "id", "css_escopo",
         "proof", "proof_params", "js_quebra", "js_gsap", "html", "js", "textos_de_tela"}
_LOCK = threading.Lock()
GW, GH = 108, 192                    # stills em cinza 108x192 (escala 1/10)


def basic_brands(c=None) -> list[str]:
    """Marcas proibidas na tela: lista global do projeto + `marcas_bloqueadas` da campanha (core apenas; a edit não é importada)."""
    f = PROJECT_ROOT / "docs" / "planejamento" / "03_estilo" / "marcas_bloqueadas.json"
    out = list(json.loads(f.read_text(encoding="utf-8"))["marcas"]) if f.exists() else []
    if c is not None:
        from core import campaign_cfg
        out += [b for b in campaign_cfg.load(c)["marcas_bloqueadas"] if b not in out]
    return out


def basic_text_findings(fields: dict, screen: set, brands: list | None = None) -> list[dict]:
    """Versão mínima do compliance.text_findings (marca, IA, japonês) para o comando avulso; o agente injeta a oficial."""
    rx = re.compile(r"\b(?:" + "|".join(re.escape(b) for b in brands) + r")\b", re.I) if brands else None
    jp = re.compile(r"[぀-ヿ㐀-䶿一-鿿＀-￯]")
    out = []
    for n, t in fields.items():
        if not t:
            continue
        if re.search(r"\b(?:AI|IA)\b", t) or re.search(r"\b(?:generated|artificial|chatgpt|claude|gpt)\b", t, re.I):
            out.append({"nivel": "ERRO", "codigo": "menciona_ia", "msg": f"{n}: «{t[:60]}» cita IA"})
        if jp.search(t):
            out.append({"nivel": "ERRO", "codigo": "japones", "msg": f"{n}: «{t[:60]}» tem japonês"})
        if n in screen and rx and rx.search(t):
            out.append({"nivel": "ERRO", "codigo": "marca_no_texto", "msg": f"{n}: marca «{rx.search(t).group(0)}» escrita na tela"})
    return out


def _gray(png: Path) -> np.ndarray:
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(png), "-vf", f"scale={GW}:{GH},format=gray", "-f", "rawvideo", "-"], capture_output=True, timeout=60)
    return np.frombuffer(r.stdout, dtype=np.uint8).reshape(GH, GW).astype(np.float32)


def metrics(stills: list[Path], area: str) -> tuple[dict, list[dict]]:
    """-> (medidas, achados). Para `overlay` o PNG tem alfa: a medida usa o still sobre cinza médio, então só preenchimento/movimento valem."""
    gs = [_gray(p) for p in stills]
    F = []
    last = gs[-1]
    mode = float(np.bincount(last.astype(np.uint8).ravel()).argmax())
    fill = float((np.abs(last - mode) > 14).mean())
    contrast = float(min(last.std() / 70.0, 1.0))
    move = float(max(np.abs(a - b).mean() for a, b in zip(gs, gs[1:]))) if len(gs) > 1 else 0.0
    x0, y0, x1, y1 = (v // 10 for v in AT.WATERMARK)
    zone = last[y0:y1, x0:x1]
    zm = float(zone.mean())
    m = {"contraste": round(contrast, 3), "preenchimento": round(fill, 3), "movimento": round(move, 2), "lum_zona_marca": round(zm, 1), "lum_media": round(float(last.mean()), 1)}
    if move < 1.0:
        F.append({"nivel": "ERRO", "codigo": "sem_animacao", "msg": f"os stills em instantes diferentes são praticamente iguais (diferença média {move:.2f}/255): nada se move entre os instantes de proof.at"})
    if fill < 0.03:
        F.append({"nivel": "ERRO", "codigo": "vazio", "msg": f"o último still está quase vazio (só {100 * fill:.1f}% dos pixels fogem do tom dominante)"})
    if area == "full":
        if zm < 35 or zm > 225:
            F.append({"nivel": "ERRO", "codigo": "zona_marca_contraste", "msg": f"a luminância na zona da marca d'água é {zm:.0f}/255: o logo preto e branco some; use fundo de tom médio (kraft, azul, alerta)"})
        elif zm < 60 or zm > 200:
            F.append({"nivel": "AVISO", "codigo": "zona_marca_contraste", "msg": f"a luminância na zona da marca d'água é {zm:.0f}/255 (ideal 60-200)"})
        if contrast < 0.18:
            F.append({"nivel": "AVISO", "codigo": "baixo_contraste", "msg": f"contraste global baixo ({contrast:.2f}): texto e fundo podem se confundir"})
    return m, F


def watermark_for(c) -> Path | None:
    """Logo da marca d'água da campanha (<campanha>/identidade ou <marca>/identidade)."""
    for d in (c.identidade, c.root.parents[1] / "identidade"):
        f = d / "logo_topo-esquerdo_1080x1920.png"
        if f.exists():
            return f
    return None


def make_base(c, dest: Path) -> Path | None:
    """Quadro de podcast real (de um MP4 standard já renderizado do projeto) 1080x1920 como pano de fundo do crítico. Falha = None (o crítico usa cinza)."""
    from core.cliplayout import scan_clips
    if dest.exists():
        return dest
    for cr in scan_clips(c.root):
        cands = sorted(cr.folder.glob("standard-*.mp4"))
        for mp4 in cands[::-1]:
            r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "6", "-i", str(mp4), "-frames:v", "1", "-vf", "scale=1080:1920", str(dest)], capture_output=True, timeout=60)
            if r.returncode == 0 and dest.exists():
                return dest
    return None


def composite(still: Path, out: Path, base: Path | None, watermark: Path | None, width: int = 540) -> Path:
    """still por cima do podcast + logo + guias (magenta: zona da marca d'água; ciano: faixa da legenda). JPEG para o modelo de visão."""
    x0, y0, x1, y1 = AT.WATERMARK
    gx0, gy0, gx1, gy1 = AT.CAPTION_BAND
    guides = f"drawbox=x={x0}:y={y0}:w={x1 - x0}:h={y1 - y0}:color=magenta@0.9:t=6,drawbox=x={gx0 + 3}:y={gy0}:w={gx1 - gx0 - 6}:h={gy1 - gy0}:color=cyan@0.9:t=6"
    cmd = ["ffmpeg", "-v", "error", "-y"]
    chain = []
    if base:
        cmd += ["-i", str(base)]
        chain.append("[0:v]scale=1080:1920[b]")
    else:
        cmd += ["-f", "lavfi", "-i", "color=c=0x404040:s=1080x1920"]
        chain.append("[0:v]null[b]")
    cmd += ["-i", str(still)]
    chain.append("[b][1:v]overlay=0:0[o]")
    last = "o"
    if watermark and watermark.exists():
        cmd += ["-i", str(watermark)]
        chain.append("[o][2:v]overlay=0:0[w]")
        last = "w"
    chain.append(f"[{last}]{guides},scale={width}:-2[v]")
    r = subprocess.run([*cmd, "-filter_complex", ";".join(chain), "-map", "[v]", "-frames:v", "1", "-q:v", "4", str(out)], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError("composite falhou: " + r.stderr[-200:])
    return out


def sheet(images: list[Path], out: Path, width: int = 360) -> Path:
    """Contact sheet horizontal (lado a lado) de JPEGs/PNGs."""
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for p in images:
        cmd += ["-i", str(p)]
    n = len(images)
    fc = ";".join(f"[{i}:v]scale={width}:-2[s{i}]" for i in range(n)) + ";" + "".join(f"[s{i}]" for i in range(n)) + f"hstack=inputs={n}[v]"
    r = subprocess.run([*cmd, "-filter_complex", fc, "-map", "[v]", "-frames:v", "1", "-q:v", "4", str(out)], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError("sheet falhou: " + r.stderr[-200:])
    return out


def check_findings(out: str, rc: int) -> list[dict]:
    """Achados do `hyperframes check --json` (lint/runtime/layout/motion/contrast/craft/audio): severity error -> ERRO `hf_<codigo>`, warning de layout/contraste -> AVISO."""
    try:
        d = json.loads(out[out.index("{" + chr(10) + '  "ok"'):])
    except Exception:
        return [] if rc == 0 else [{"nivel": "ERRO", "codigo": "hf_check", "msg": "hyperframes check reprovou e a saída não é legível: " + out[-200:].replace(chr(10), " ")}]
    F = []
    for sec, v in d.items():
        if not isinstance(v, dict):
            continue
        for f in v.get("findings", []):
            sev = f.get("severity")
            if sev == "error" or (sev == "warning" and sec in ("layout", "contrast")):
                F.append({"nivel": "ERRO" if sev == "error" else "AVISO", "codigo": f"hf_{f.get('code', sec)}",
                          "msg": f"[{sec}] {f.get('message', '')[:160]} (seletor {f.get('selector', '?')}, t={f.get('time', 0)}s)" + (f" dica: {f['fixHint'][:120]}" if f.get("fixHint") and sev == "error" else "")})
    return F


def prove(tpl: dict, work: Path, *, brands: list[str] | None = None, norm=None, text_findings=None, base: Path | None = None, watermark: Path | None = None,
          do_check: bool = True, timeout: int = 300) -> dict:
    """Prova um template. -> {erros:[...], avisos:[...], stills:[...], composites:[...], sheet, metricas, check_rc, sonda, bloqueado}. Nunca lança por defeito do template."""
    work.mkdir(parents=True, exist_ok=True)
    F = AT.lint(tpl, brands, norm, text_findings)
    res = {"name": tpl.get("name"), "stills": [], "composites": [], "sheet": None, "metricas": {}, "check_rc": None, "sonda": {}, "bloqueado": False}
    pr = tpl.get("proof") if isinstance(tpl.get("proof"), dict) else {}
    if not any(f["codigo"] in BLOCK and f["nivel"] == "ERRO" for f in F):
        sondas = AT.probe_js(tpl, pr["params"])
        F += [f for f in sondas if f["nivel"] != "INFO"]
        res["sonda"] = next((f for f in sondas if f["nivel"] == "INFO"), {})
    blocked = any(f["codigo"] in BLOCK and f["nivel"] == "ERRO" for f in F)
    res["bloqueado"] = blocked
    if not blocked:
        try:
            win = {"id": "p", "type": f"{tpl['name']}@{tpl['version']}", "t0": 0.0, "t1": pr["dur"], "dur": pr["dur"], "params": pr["params"]}
            with _LOCK:                                    # o CATALOG é global: o template em memória só existe durante a montagem do HTML
                saved = MI.CATALOG.get(tpl["name"])
                MI.CATALOG[tpl["name"]] = AT.catalog_entry(tpl)
                try:
                    html, _ = MI.build_html([win], pr["dur"])
                finally:
                    if saved is None:
                        MI.CATALOG.pop(tpl["name"], None)
                    else:
                        MI.CATALOG[tpl["name"]] = saved
            proj = work / "proj"
            MI.write_project(proj, html)
            try:
                shots = MI.snapshot(proj, pr["at"], work / "stills", timeout)
                res["stills"] = [str(p) for p in shots if p.name.startswith("frame-")]
            except Exception as e:
                F.append({"nivel": "ERRO", "codigo": "render_stills", "msg": f"snapshot falhou: {str(e)[-200:]}"})
            if do_check and res["stills"]:
                r = MI.hf(proj, ["check", "--json"], 600)
                res["check_rc"] = r.returncode
                F += check_findings(r.stdout or "", r.returncode)
        except Exception as e:
            F.append({"nivel": "ERRO", "codigo": "build", "msg": f"montagem falhou: {type(e).__name__}: {str(e)[:200]}"})
    if res["stills"]:
        stills = [Path(s) for s in res["stills"]]
        m, mf = metrics(stills, tpl.get("area", "full"))
        res["metricas"] = m
        F += mf
        try:
            for i, s in enumerate(stills):
                res["composites"].append(str(composite(s, work / f"critic-{i}.jpg", base, watermark)))
            res["sheet"] = str(sheet([Path(p) for p in res["composites"]], work / "sheet.jpg"))
        except Exception as e:
            F.append({"nivel": "AVISO", "codigo": "composite", "msg": f"quadros compostos indisponíveis: {str(e)[:150]}"})
    res["erros"] = [f for f in F if f["nivel"] == "ERRO"]
    res["avisos"] = [f for f in F if f["nivel"] == "AVISO"]
    return res
