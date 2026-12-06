"""Overlay de título via HyperFrames — pacote `uefn-title` (desacoplado da receita).

O HTML é transparente (1080x1920, 30 fps) e só desenha as duas linhas do título na junção do
split, com a cor/posição medidas do clipe exemplo (`content/referencias/extraemily-split-titulo`).
Nenhuma imagem/voz/vídeo é gerado: o overlay é um WebM com alfa composto pelo `graph.build`.

Contrato:
    build_html(lines, dur) -> str                    (puro; diffs de prompt/estilo são versionados)
    make(proj: Path, lines, dur) -> dict             (grava projeto, check, render webm, cache por sha1)
"""
from __future__ import annotations

import html
import json
import shutil
from pathlib import Path

from core import log as logevt
from core.atomicio import write_text

from . import advanced

HF_VERSION = advanced.HF_VERSION
FONT_FILE = "ariblk.ttf"      # Arial Black: o Montserrat Alt1 tem E/R/A alternativos que leem mal em título (testado e descartado)
VENDOR = advanced.VENDOR_GSAP
TITLE_COLOR = "#FFFFFF"     # branco sobre a faixa preta: a legibilidade vem do contraste, não de contorno
TITLE_SIZE = 62
BAR_TOP = 650             # faixa preta atrás do texto
BAR_HEIGHT = 170
BAR_LEFT = 40
BAR_WIDTH = 1000
BAR_OPACITY = 0.85


def _clean(line: str) -> str:
    return html.escape(str(line).strip().upper())[:80]


def build_html(lines: list[str], dur: float) -> str:
    """Projeto HyperFrames mínimo: duas linhas persistentes, fundo transparente, faixa preta atrás do texto."""
    a, b = (_clean(lines[0]) if lines else ""), (_clean(lines[1]) if len(lines) > 1 else "")
    d = f"{max(dur, 0.1):.4f}"
    return f'''<!doctype html>
<html lang="en" data-composition-variables='[{{"id":"titulo-linha-1","type":"string","label":"Title line 1","default":"{a}"}},{{"id":"titulo-linha-2","type":"string","label":"Title line 2","default":"{b}"}}]'><head><meta charset="UTF-8"/><meta name="viewport" content="width=1080, height=1920"/>
<script src="assets/vendor/gsap.min.js"></script>
<style>*{{margin:0;padding:0;box-sizing:border-box}}html,body{{width:1080px;height:1920px;overflow:hidden;background:transparent}}
#root{{position:relative;width:1080px;height:1920px;background:transparent;overflow:hidden}}
@font-face{{font-family:"TitleFont";src:url("assets/fonts/{FONT_FILE}")}}
.bar{{position:absolute;left:{BAR_LEFT}px;top:{BAR_TOP}px;width:{BAR_WIDTH}px;height:{BAR_HEIGHT}px;background:black;opacity:{BAR_OPACITY};z-index:1;border-radius:8px}}
.title{{position:absolute;left:{BAR_LEFT}px;top:{BAR_TOP}px;width:{BAR_WIDTH}px;height:{BAR_HEIGHT}px;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;z-index:2}}
#title-in{{display:flex;flex-direction:column;align-items:center;justify-content:center;width:100%;height:100%}}
.ln{{width:100%;font-family:TitleFont;font-size:{TITLE_SIZE}px;line-height:1.06;color:{TITLE_COLOR};white-space:nowrap;letter-spacing:.01em}}
</style></head><body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{d}" data-width="1080" data-height="1920"><div class="bar"></div><div class="clip title" id="title" data-start="0" data-duration="{d}" data-track-index="0" data-track-kind="graphics"><div id="title-in"><div class="ln" id="line1" data-var-text="titulo-linha-1">{a}</div><div class="ln" id="line2" data-var-text="titulo-linha-2">{b}</div></div></div></div>
<script>
window.__timelines=window.__timelines||{{}};
const tl=gsap.timeline({{paused:true}});
tl.fromTo("#title-in",{{y:-6}},{{y:0,duration:0.25,ease:"power2.out"}},0);
window.__timelines["main"]=tl;tl.seek(0);
</script></body></html>
'''


def write_project(proj: Path, doc: str) -> None:
    (proj / "assets" / "fonts").mkdir(parents=True, exist_ok=True)
    (proj / "assets" / "vendor").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(Path(r"C:\Windows\Fonts") / FONT_FILE, proj / "assets" / "fonts" / FONT_FILE)
    shutil.copyfile(VENDOR, proj / "assets" / "vendor" / "gsap.min.js")
    write_text(proj / "index.html", doc)
    (proj / "hyperframes.json").write_text(json.dumps({"$schema": "https://hyperframes.heygen.com/schema/hyperframes.json",
        "paths": {"blocks": "compositions", "components": "compositions/components", "assets": "assets"}}, indent=2), encoding="utf-8")
    (proj / "package.json").write_text(json.dumps({"name": proj.name, "private": True, "type": "module"}, indent=2), encoding="utf-8")


def make(proj: Path, lines: list[str], dur: float, do_check: bool = True, timeout: int = 900) -> dict:
    """Renderiza o título. Cache: mesmo HTML + mesma versão do HF = overlay reaproveitado."""
    doc = build_html(lines, dur)
    import hashlib
    key = hashlib.sha1((doc + f"hyperframes@{HF_VERSION}").encode("utf-8")).hexdigest()[:16]
    out = proj / "renders" / f"title-{key}.webm"
    info: dict = {"schema": "overlay/1", "engine": f"hyperframes@{HF_VERSION}", "pack": "uefn-title",
                  "sha1": key, "linhas": [_clean(x) for x in lines], "dur": round(dur, 3), "cache": "miss"}
    if out.exists() and out.stat().st_size > 0:
        info.update({"overlay": str(out), "cache": "hit", "wall_s": 0.0, "check_ok": True, "errors": []})
        logevt.info("overlay de título: cache hit", sha1=key)
        return info
    write_project(proj, doc)
    if do_check:
        r = advanced.hf(proj, ["check", "--json"], 600)
        reports = sorted((proj / ".hyperframes" / "artifacts" / "checks").glob("*.json"), key=lambda p: p.stat().st_mtime)
        if reports:
            rep = json.loads(reports[-1].read_text(encoding="utf-8"))
            errs = []
            for sec in ("lint", "runtime"):
                v = rep.get(sec, {})
                for f in (v.get("findings", []) if isinstance(v, dict) else []):
                    if isinstance(f, dict) and f.get("severity") == "error":
                        errs.append(str(f)[:200])
            info["check_ok"] = not errs
            info["errors"] = errs[:8]
        else:
            info["check_ok"] = r.returncode == 0
            info["errors"] = [r.stderr[-200:]] if r.returncode else []
    out.parent.mkdir(parents=True, exist_ok=True)
    r = advanced.hf(proj, ["render", "--format", "webm", "--fps", "30", "--quiet", "-o", str(out)], timeout)
    if r.returncode != 0 or not out.exists():
        raise RuntimeError("render do overlay de título falhou: " + (r.stderr or r.stdout)[-400:])
    info.update({"overlay": str(out), "wall_s": 0.0, "bytes": out.stat().st_size})
    return info
