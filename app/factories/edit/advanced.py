"""Nível AVANÇADO (receita `advanced-papel`): plano visual -> tempos reais -> projeto HyperFrames -> overlay WebM com alfa -> (compõe no graph.build).

Camadas deste módulo (de baixo para cima):
  resolve()      visual_plan/1 + palavras alinhadas + Timeline -> itens com t_in/t_out/t_land em segundos do vídeo FINAL (quadro de 30 fps), cenas, eventos de som. PURO.
  build_html()   itens resolvidos -> index.html (um HyperFrames de 1080x1920, fundo transparente; mesa de papel só na metade de baixo). PURO.
  bake_sprite()  recorte em meio-tom de um quadro do próprio episódio (Pillow/numpy; o raw só é lido).
  run()          grava o projeto em .cache/hf/<clip>-<receita>/, roda `check` e `render --format webm` (sem telemetria, sem rede além do npx) e devolve o overlay.
Pessoa real nunca é animada: o recorte só desliza e assenta. Nenhuma imagem/voz/vídeo de modelo. Base de tempo de tudo aqui: segundos do vídeo FINAL.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from factories.motion.api import elements as E
from . import compliance, resolve as RS
from .timeline import Timeline

FPS = 30
HF_VERSION = "0.10.2"
STYLE_DIR = Path(__file__).resolve().parents[1] / "motion" / "styles" / "papel-meio-tom"
VENDOR_GSAP = Path(__file__).resolve().parents[1] / "motion" / "styles" / "_vendor" / "gsap.min.js"
FONTS = {"ariblk.ttf": "ArialBlack", "impact.ttf": "ImpactF", "georgiab.ttf": "GeorgiaB", "courbd.ttf": "CourierB"}
ENTER_D = {"stamp_slam": 0.12, "slap": 0.18, "slide_overshoot_esq": 0.34, "slide_overshoot_dir": 0.34, "slide_overshoot_baixo": 0.34, "drop_bounce": 0.5}
SOUND_DB = {"tape_rip": -14, "pop": -16, "type_key": -22, "marker": -18, "thud": -6, "whoosh_curto": -14, "whoosh_longo": -12, "paper_slide": -16, "slot_tick": -20, "flutter": -18}
SCENE_TAIL = 0.25            # a cena anterior fica visível um pouco mais, para a transição (whip/furo) cobrir a troca


def q(t: float) -> float:
    return round(t * FPS) / FPS


# ------------------------------------------------------------------ resolve (puro)
def anchor(words, tl, say=None, occ=1, at_src=None, t_ref=0.0):
    if say:
        s = RS.find_phrase_played(words, say, tl.segments, occ)
        t = None if s is None else tl.to_final(s)
        return (t if t is not None else t_ref), t is not None
    if at_src is not None:
        t = tl.to_final(at_src)
        return (t if t is not None else t_ref), t is not None
    return t_ref, True


def resolve(plan: dict, words: list[dict], tl: Timeline) -> dict:
    """-> {items, scenes, moves, sfx, warnings, dur}. Âncoras `say` mandam; `t_ref` só entra se a frase não for achada (aviso)."""
    warns: list[str] = []
    dur = tl.final_dur
    scenes = []
    for s in plan["scenes"]:
        t, ok = anchor(words, tl, s.get("from_say"), 1, s.get("from_src"), s.get("t_ref", 0.0))
        if not ok:
            warns.append(f"cena {s['id']}: âncora '{s.get('from_say')}' não achada; usei t_ref")
        scenes.append({"id": s["id"], "nome": s.get("nome", ""), "t0": 0.0 if s.get("from") == "start" else q(t)})
    scenes.sort(key=lambda s: s["t0"])
    for a, b in zip(scenes, scenes[1:]):
        a["t1"] = b["t0"]
    scenes[-1]["t1"] = dur
    sc_end = {s["id"]: s["t1"] for s in scenes}
    sc_start = {s["id"]: s["t0"] for s in scenes}
    items, moves, sfx = [], [], []
    for it in plan["items"]:
        say, occ = it.get("say"), it.get("occurrence", 1)
        t0, ok = anchor(words, tl, say, occ, it.get("at_src"), it.get("t_ref", 0.0))
        if say and not ok:
            warns.append(f"{it['id']}: âncora '{say}' não achada; usei t_ref {it.get('t_ref')}")
        p = it.get("params", {})
        mo = it.get("motion", {})
        if it["el"] in ("camera_mesa", "zoom_furo"):
            moves.append({**it, "t": q(t0 - it.get("lead_s", 0.1))})
            for s_ in it.get("sfx", []):
                sfx.append({"t": q(t0 - it.get("lead_s", 0.1)), "som": s_["som"], "ganho_db": s_.get("ganho_db", 0)})
            continue
        t_land = None
        if it.get("align") == "land":
            t_land = t0
            d = 0.5 if it["el"] == "marcador_regua" else ENTER_D.get(mo.get("enter", ""), 0.18)
            t_in = t0 - d
        else:
            t_in = t0 - it.get("lead_s", 0.1)
        if p.get("pouso_em_say"):
            tl_, ok2 = anchor(words, tl, p["pouso_em_say"], 1, None, t_in + 0.6)
            t_land = tl_
        until = it.get("until", "scene")
        if it.get("until_say"):
            t_out = anchor(words, tl, it["until_say"], 1, None, dur)[0]
        elif until == "end":
            t_out = dur
        elif until in sc_start:
            t_out = sc_start[until] + SCENE_TAIL
        else:
            t_out = sc_end.get(it.get("scene"), dur) + SCENE_TAIL
        t_in, t_out = q(max(t_in, 0.0)), q(min(max(t_out, t_in + 1 / FPS), dur + 0.2))
        r = {**it, "t_in": t_in, "t_out": t_out, "t_land": q(t_land) if t_land else None}
        items.append(r)
        for s_ in it.get("sfx", []):
            on, som, gdb = s_.get("on", "enter"), s_["som"], s_.get("ganho_db", 0)
            if on == "enter":
                sfx.append({"t": (r["t_land"] or t_in) if it["el"] in ("carimbo",) else t_in, "som": som, "ganho_db": gdb})
            elif on == "land":
                sfx.append({"t": r["t_land"] or t_in, "som": som, "ganho_db": gdb})
            elif on == "cada_letra":
                sfx += [{"t": q(t_in + k * p.get("step_s", 0.2)), "som": som, "ganho_db": gdb} for k in range(len(it.get("text", "")))]
            elif on == "cada_passo" and p.get("de") is not None:
                n = abs(p["ate"] - p["de"])
                sfx += [{"t": q((r["t_land"] or t_in + n * p.get("passo_s", 0.07)) - (n - k) * p.get("passo_s", 0.07)), "som": som, "ganho_db": gdb} for k in range(1, n + 1)]
            elif on == "cada_peca":
                sfx += [{"t": q(t_in + k * p.get("stagger_s", 0.06)), "som": som, "ganho_db": gdb} for k in range(p.get("n", 8))]
    # sons ligados ao contador (slot_tick por passo) quando o plano os cita em `on: enter`
    for it in items:
        if it["el"] == "contador_rolo" and it.get("params", {}).get("de") != it.get("params", {}).get("ate"):
            sfx = [x for x in sfx if not (x["som"] == "slot_tick" and abs(x["t"] - it["t_in"]) < 1e-6)]
            n = abs(it["params"]["ate"] - it["params"]["de"])
            st = it["params"].get("passo_s", 0.07)
            end = it["t_land"] or it["t_in"] + n * st
            sfx += [{"t": q(end - (n - k) * st), "som": "slot_tick", "ganho_db": 0} for k in range(1, n + 1)]
    # letras que "pulam": referenciam a folha que as criou
    folha = next((i for i in items if i["id"] == "b17-volta"), None)
    for it in items:
        if it["el"] == "letras_resgate" and it.get("params", {}).get("acao") == "lift_em_onda" and folha:
            it["scene_ref"] = folha["id"]
    return {"items": items, "scenes": scenes, "moves": moves, "sfx": sorted(sfx, key=lambda x: x["t"]), "warnings": warns, "dur": dur, "frames": round(dur * FPS)}


def apply_caption_fixes(words: list[dict], fixes: dict[str, str]) -> list[dict]:
    """Corrige só o TEXTO da legenda (o áudio não muda): troca a palavra inteira, preservando pontuação. Ex.: {'plays': 'planes'}."""
    if not fixes:
        return words
    out = []
    for w in words:
        raw = w["w"]
        core = raw.strip().strip(".,?!")
        if core.lower() in fixes:
            lead = raw[:len(raw) - len(raw.lstrip())]
            tail = raw.strip()[len(core):]
            out.append({**w, "w": lead + fixes[core.lower()] + tail})
        else:
            out.append(w)
    return out


def validate(plan: dict, resolved: dict) -> list[dict]:
    """Achados do plano: ERRO bloqueia. Texto de tela passa pelo compliance (marca, IA, japonês); pessoa real só desliza; limite de itens; elemento sem gerador = AVISO."""
    out = []
    if len(plan["items"]) > 60:
        out.append({"nivel": "ERRO", "codigo": "plano_grande", "t": 0.0, "msg": f"{len(plan['items'])} itens (máx. 60)"})
    texts = {f"item {i['id']}": i.get("text", "").replace("|", " / ") for i in plan["items"] if i.get("text")}
    texts.update({f"fallback_card {k}": f"{c.get('eyebrow', '')} {c.get('title', '')}" for k, c in enumerate(plan.get("fallback_cards", []))})
    out += compliance.text_findings(texts, screen=set(texts))
    for i in plan["items"]:
        if i.get("pessoa_real") and (i.get("motion", {}).get("enter") in ("stamp_slam", "drop_bounce") or abs(i.get("params", {}).get("rot", 0)) > 6):
            out.append({"nivel": "ERRO", "codigo": "pessoa_real_animada", "t": 0.0, "msg": f"{i['id']}: pessoa real só pode deslizar e assentar (rot <= 6°)"})
        if i["el"] not in E.REGISTRY and i["el"] not in ("camera_mesa", "zoom_furo", "moldura_card"):
            out.append({"nivel": "AVISO", "codigo": "elemento_sem_gerador", "t": 0.0, "msg": f"{i['id']}: elemento '{i['el']}' sem gerador; pulado"})
        if i["el"] == "moldura_card":
            out.append({"nivel": "AVISO", "codigo": "modo_card_nao_implementado", "t": 0.0, "msg": f"{i['id']}: moldura_card pulada (o modo 'card' do podcast não foi implementado)"})
    for w in (resolved.get("warnings") or []):
        out.append({"nivel": "AVISO", "codigo": "ancora_nao_achada", "t": 0.0, "msg": w})
    return out


# ------------------------------------------------------------------ html (puro)
def build_html(resolved: dict, sprites: dict[str, str]) -> str:
    dur, items = resolved["dur"], resolved["items"]
    scenes = resolved["scenes"]
    scene_html, persist_html, over_html, js = {s["id"]: [] for s in scenes}, [], [], []
    for it in items:
        gen = E.REGISTRY.get(it["el"])
        if gen is None or it["el"] == "mesa_papel":          # a mesa é desenhada uma vez no #stage (metade de baixo)
            continue
        if it["el"] == "recorte_meio_tom":
            it = {**it, "params": {**it.get("params", {}), "sprite_file": sprites.get(it["params"].get("sprite", ""), "")}}
        html, j = gen(it)
        js.append(j)
        if it["layer"] == "over":
            over_html.append(html)
        elif it["el"] in ("regua_vida", "marcador_regua") or it.get("until") not in (None, "scene"):
            persist_html.append(html)
        else:
            scene_html[it.get("scene", scenes[0]["id"])].append(html)
    sc_divs = []
    for k, s in enumerate(scenes):
        d = q(s["t1"] - s["t0"] + SCENE_TAIL)
        sc_divs.append(f'<div class="clip scene" id="sc_{s["id"]}" data-start="{s["t0"]:.4f}" data-duration="{d:.4f}" data-track-index="0">' + "".join(scene_html[s["id"]]) + "</div>")
    # transições de cena e movimentos de câmera
    tr = []
    by_scene = {s["id"]: s for s in scenes}
    for m in resolved["moves"]:
        mv, t = m.get("params", {}).get("move"), m["t"]
        sid = m.get("scene")
        s = by_scene.get(sid)
        if m["el"] == "zoom_furo" and s:
            cx, cy = m["params"]["centro"]
            tr.append(f'tl.fromTo("#sc_{sid}",{{clipPath:"circle({m["params"]["de_pct"]}% at {cx}px {cy}px)"}},{{clipPath:"circle({m["params"]["ate_pct"]}% at {cx}px {cy}px)",duration:{m["params"]["dur_s"]},ease:"{m["params"].get("ease", "power3.in")}"}},{q(t):.4f});\n')
        elif mv in ("whip_esq", "whip_dir_para_regua") and s:
            sgn = -1 if mv == "whip_esq" else 1
            prev = scenes[scenes.index(s) - 1] if scenes.index(s) > 0 else None
            tr.append(f'tl.fromTo("#sc_{sid}",{{x:{-sgn * 1200}}},{{x:0,duration:0.22,ease:"power3.out"}},{q(s["t0"] - 0.1):.4f});\n')
            if prev:
                tr.append(f'tl.to("#sc_{prev["id"]}",{{x:{sgn * 1200},duration:0.22,ease:"power3.in"}},{q(s["t0"] - 0.1):.4f});\n')
        elif mv == "fichas_saem_baixo" and s:
            prev = scenes[scenes.index(s) - 1]
            tr.append(f'tl.to("#sc_{prev["id"]}",{{y:900,duration:0.25,ease:"power2.in"}},{q(s["t0"] - 0.05):.4f});\n')
        elif mv == "pan_regua":
            tr.append(f'tl.to("#persist",{{x:-150,duration:{m["params"].get("dur_s", 0.6)},ease:"power2.inOut"}},{q(t):.4f});\n')
        elif mv == "pull_back":
            tr.append(f'tl.to("#stage",{{scale:{m["params"].get("escala", 0.94)},transformOrigin:"50% 100%",duration:{m["params"].get("dur_s", 0.9)},ease:"power2.inOut"}},{q(t):.4f});\n')
    fonts = "".join(f'@font-face{{font-family:"{fam}";src:url("assets/fonts/{fn}")}}' for fn, fam in FONTS.items())
    return f"""<!doctype html>
<html lang="en"><head><meta charset="UTF-8"/><meta name="viewport" content="width=1080, height=1920"/>
<script src="assets/vendor/gsap.min.js"></script>
<style>{fonts}
*{{margin:0;padding:0;box-sizing:border-box}}
html,body{{width:1080px;height:1920px;overflow:hidden;background:transparent}}
#root{{position:relative;width:1080px;height:1920px;background:transparent;overflow:hidden}}
#stage,#persist,#over{{position:absolute;left:0;top:0;width:1080px;height:1920px}}
.scene,.clip{{position:absolute}}
.scene{{left:0;top:0;width:1080px;height:1920px}}
{E.PAPER_CSS}
#flash{{position:absolute;left:0;top:0;width:1080px;height:1920px;background:#fff;opacity:0}}
.ln{{white-space:nowrap}}
</style></head><body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{dur + 0.05:.4f}" data-width="1080" data-height="1920">
<div id="stage">{E.mesa_papel({"id": "mesa", "t_in": 0, "t_out": dur + 0.05, "box": [0, 960, 1080, 1920]})[0]}
{"".join(sc_divs)}<div id="persist">{"".join(persist_html)}</div></div>
<div id="over">{"".join(over_html)}<div id="flash"></div></div>
</div>
<script>
const on2=(base,d)=>{{const e=gsap.parseEase(base),n=Math.max(1,Math.round(d*15));return p=>e(Math.floor(p*n)/n)}};
const tl=gsap.timeline({{paused:true}});
{"".join(js)}
{"".join(tr)}
window.__timelines["main"]=tl;tl.seek(0);
</script></body></html>
"""


# ------------------------------------------------------------------ sprite (meio-tom do próprio episódio)
def bake_sprite(video: Path, t_src: float, crop: tuple[int, int, int, int], out: Path, step: int = 6) -> Path:
    """Quadro do episódio (raw só lido) -> recorte em meio-tom (pontos de tinta sobre papel). Determinístico."""
    import numpy as np
    from PIL import Image, ImageDraw
    tmp = out.with_suffix(".frame.png")
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{t_src:.3f}", "-i", str(video), "-frames:v", "1", str(tmp)], check=True)
    im = Image.open(tmp).convert("L").crop(crop)
    g = np.asarray(im, dtype=np.float32) / 255.0
    lo, hi = np.percentile(g, 3), np.percentile(g, 97)          # estica o contraste: o rosto escuro sob luz de estúdio fica legível em meio-tom
    g = np.clip((g - lo) / max(hi - lo, 1e-3), 0, 1) ** 0.75
    h, w = g.shape
    scale = 3
    canvas = Image.new("RGB", (w * scale // 1, h * scale // 1), (233, 224, 201))
    dr = ImageDraw.Draw(canvas)
    for yy in range(0, h - step, step):
        for xx in range(0, w - step, step):
            v = 1.0 - float(g[yy:yy + step, xx:xx + step].mean())
            rad = (step * scale / 2) * (v ** 0.8) * 1.15
            if rad > 0.6:
                cx, cy = (xx + step / 2) * scale, (yy + step / 2) * scale
                dr.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=(22, 19, 15))
    canvas.save(out)
    tmp.unlink(missing_ok=True)
    return out


# ------------------------------------------------------------------ projeto HyperFrames e render
def write_project(proj: Path, html: str, sprites_src: dict[str, Path]) -> None:
    (proj / "assets" / "fonts").mkdir(parents=True, exist_ok=True)
    (proj / "assets" / "vendor").mkdir(parents=True, exist_ok=True)
    (proj / "assets" / "sprites").mkdir(parents=True, exist_ok=True)
    for fn in FONTS:
        shutil.copyfile(Path(r"C:\Windows\Fonts") / fn, proj / "assets" / "fonts" / fn)
    shutil.copyfile(VENDOR_GSAP, proj / "assets" / "vendor" / "gsap.min.js")
    for name, p in sprites_src.items():
        shutil.copyfile(p, proj / "assets" / "sprites" / f"{name}.png")
    (proj / "index.html").write_text(html, encoding="utf-8")
    (proj / "hyperframes.json").write_text(json.dumps({"$schema": "https://hyperframes.heygen.com/schema/hyperframes.json", "paths": {"blocks": "compositions", "components": "compositions/components", "assets": "assets"}}, indent=2), encoding="utf-8")
    (proj / "package.json").write_text(json.dumps({"name": proj.name, "private": True, "type": "module"}, indent=2), encoding="utf-8")


def hf(proj: Path, args: list[str], timeout: int) -> subprocess.CompletedProcess:
    env = {**os.environ, "HYPERFRAMES_NO_TELEMETRY": "1", "DO_NOT_TRACK": "1"}
    return subprocess.run(["npx", "--yes", f"hyperframes@{HF_VERSION}", *args], cwd=proj, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, shell=(os.name == "nt"))


def run(proj: Path, do_check: bool = True, workers: int = 2, timeout: int = 1500) -> dict:
    """check (lint do HyperFrames) + render WebM com alfa. Devolve {overlay, check_ok, wall_s, bytes, errors}."""
    info: dict = {"check_ok": None, "errors": []}
    if do_check:
        r = hf(proj, ["check", "--json"], 600)
        reports = sorted((proj / ".hyperframes" / "artifacts" / "checks").glob("*.json"), key=lambda p: p.stat().st_mtime)
        if reports:
            rep = json.loads(reports[-1].read_text(encoding="utf-8"))
            info["check_ok"] = not any(f.get("severity") == "error" for sec in ("lint", "runtime") for f in (rep.get(sec, {}).get("findings", []) if isinstance(rep.get(sec), dict) else []) if isinstance(f, dict))
            info["layout_avisos"] = sum(1 for f in (rep.get("layout", {}).get("findings", []) if isinstance(rep.get("layout"), dict) else []) if isinstance(f, dict) and f.get("severity") == "error")
            info["errors"] = [str(f)[:200] for sec in ("lint", "runtime") for f in (rep.get(sec, {}).get("findings", []) if isinstance(rep.get(sec), dict) else []) if isinstance(f, dict) and f.get("severity") == "error"][:8]
    out = proj / "renders" / "overlay.webm"
    out.parent.mkdir(exist_ok=True)
    t0 = time.perf_counter()
    r = hf(proj, ["render", "--format", "webm", "--fps", str(FPS), "--workers", str(workers), "--quiet", "-o", str(out)], timeout)
    info["wall_s"] = round(time.perf_counter() - t0, 1)
    if r.returncode != 0 or not out.exists():
        raise RuntimeError("render do HyperFrames falhou: " + (r.stderr or r.stdout)[-400:])
    info.update({"overlay": str(out), "bytes": out.stat().st_size})
    return info
