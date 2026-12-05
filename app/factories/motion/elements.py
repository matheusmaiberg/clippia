"""Elementos do estilo `papel-meio-tom` (camada de biblioteca): cada elemento é uma função PURA item -> (html, js) para o HyperFrames.

Tudo desenhado em código (CSS/SVG + GSAP). Nada de imagem gerada por IA; a única imagem é o recorte em meio-tom de um quadro do próprio episódio
(bake.py), que só desliza e assenta. Determinístico: semente por id (mulberry32 em Python), sem Math.random/Date.now/rede/repeat infinito.
Tempos em segundos do vídeo FINAL (30 fps). `item` = resolvido por advanced.resolve: {id, el, layer, scene, t_in, t_out, t_land, box, text, params, motion, pessoa_real}.
O wrapper de cada item é um `.clip` (data-start/data-duration) sem transform CSS; a animação mexe nos filhos (contrato do HyperFrames).
"""
from __future__ import annotations

import html as _h
import math
import random

from .styles import palette as _palette, var as _var

_PAL = _palette()                      # stylepack/1 — a paleta vem do JSON versionado
INK, PAPER, YEL, KRAFT, WHITE = (_PAL["tinta"], _PAL["papel"], _PAL["acento"], _PAL["kraft"], _PAL["branco"])
# Mesmas cores como variáveis CSS: editáveis no painel do Studio, com fallback para quem não declara variáveis.
V_INK, V_PAPER, V_YEL, V_KRAFT, V_WHITE = (_var("tinta"), _var("papel"), _var("acento"), _var("kraft"), _var("branco"))
SHADOW = "drop-shadow(5px 7px 0 rgba(0,0,0,.32))"


def q(t: float) -> float:
    """Tempo -> quadro inteiro de 30 fps (em segundos)."""
    return round(t * 30) / 30


def rng(key: str) -> random.Random:
    return random.Random(sum(ord(c) * (i + 7) for i, c in enumerate(key)))


def vid(s: str) -> str:
    return "e_" + "".join(ch if ch.isalnum() else "_" for ch in s)


def esc(s: str) -> str:
    return _h.escape(s, quote=True)


def torn(key: str, w: int, h: int, amp: int = 9, step: int = 38) -> str:
    """clip-path polygon com as 4 bordas rasgadas (determinístico por chave)."""
    r, pts = rng(key), []
    xs = list(range(0, w, step)) + [w]
    ys = list(range(0, h, step)) + [h]
    for x in xs:
        pts.append((x, r.randint(0, amp)))
    for y in ys[1:]:
        pts.append((w - r.randint(0, amp), y))
    for x in reversed(xs[:-1]):
        pts.append((x, h - r.randint(0, amp)))
    for y in reversed(ys[1:-1]):
        pts.append((r.randint(0, amp), y))
    return "polygon(" + ",".join(f"{x}px {y}px" for x, y in pts) + ")"


def box(it: dict) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = it["box"]
    return x0, y0, x1 - x0, y1 - y0


def wrap(it: dict, inner: str, extra_style: str = "") -> str:
    x, y, w, h = box(it) if it.get("box") else (0, 0, 1080, 1920)
    d = max(q(it["t_out"]) - q(it["t_in"]), 1 / 30)
    return (f'<div class="clip" id="{vid(it["id"])}" data-start="{q(it["t_in"]):.4f}" data-duration="{d:.4f}" data-track-index="{it.get("track", 1)}" '
            f'style="left:{x}px;top:{y}px;width:{w}px;height:{h}px;{extra_style}">{inner}</div>')


def on2(sel: str, frm: str, to: str, d: float, t: float, ease: str = "power3.out") -> str:
    """fromTo 'em dois' (15 desenhos/s): ease por degraus, como recorte de papel animado."""
    return f'tl.fromTo("{sel}",{{{frm}}},{{{to},duration:{d:.3f},ease:on2("{ease}",{d:.3f})}},{q(t):.4f});\n'


def enter(it: dict, sel: str, kind: str, t: float) -> str:
    rot = it.get("params", {}).get("rot", 0)
    if kind == "slap":
        return on2(sel, f"opacity:0,scale:1.22,y:-34,rotation:{rot + 4}", f"opacity:1,scale:1,y:0,rotation:{rot}", 0.18, t)
    if kind == "stamp_slam":
        return on2(sel, f"opacity:0,scale:2.2,rotation:{rot - 10}", f"opacity:1,scale:1,rotation:{rot}", 0.12, t, "power4.in")
    if kind == "slide_overshoot_esq":
        return on2(sel, f"opacity:1,x:-720,rotation:{rot - 3}", f"x:0,rotation:{rot}", 0.34, t, "back.out(1.6)")
    if kind == "slide_overshoot_dir":
        return on2(sel, f"opacity:1,x:760,rotation:{rot + 3}", f"x:0,rotation:{rot}", 0.34, t, "back.out(1.6)")
    if kind == "slide_overshoot_baixo":
        return on2(sel, f"opacity:1,y:520,rotation:{rot}", "y:0", 0.34, t, "back.out(1.5)")
    if kind == "drop_bounce":
        return on2(sel, "opacity:1,y:-560", "y:0", 0.5, t, "bounce.out")
    if kind == "whip_da_esq":
        return on2(sel, "opacity:1,x:-1100", "x:0", 0.22, t, "power3.out")
    if kind == "draw_on":
        return on2(sel, "opacity:1,scaleX:0,transformOrigin:'0% 50%'", "scaleX:1", 0.4, t, "power2.out")
    if kind == "sobe_em_dois":
        return on2(sel, "opacity:1,y:240", "y:0", 0.45, t, "power2.out")
    return on2(sel, "opacity:0", "opacity:1", 0.12, t, "none")


# ------------------------------------------------------------------ elementos
def mesa_papel(it):
    """Mesa de papel: textura de ruído (SVG feTurbulence, determinística) definida na classe .paper do <style>, não em atributo inline."""
    return wrap(it, '<div class="paper" style="position:absolute;inset:0"></div>'), ""


PAPER_CSS = (".paper{background-color:#E9E0C9;background-image:url(\"data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='360' height='360'><filter id='n'>"
             "<feTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='2' seed='3'/><feColorMatrix values='0 0 0 0 .32  0 0 0 0 .27  0 0 0 0 .18  0 0 0 .26 0'/>"
             "</filter><rect width='100%' height='100%' filter='url(%23n)'/></svg>\"),radial-gradient(ellipse at 50% 40%,rgba(255,255,255,.22),rgba(80,60,20,.18))}")
PAPER_CSS = PAPER_CSS.replace("#E9E0C9", f"var(--cor-papel,{PAPER})", 1)   # fundo da mesa troca no Studio


def folha_rasgada(it):
    x, y, w, h = box(it)
    p = it.get("params", {})
    col = {"acento": YEL, "kraft": KRAFT, "papel": WHITE}.get(p.get("cor", "acento"), YEL)
    sid = vid(it["id"])
    extra = ""
    if "letras_resgate:BALLING:riscado" in p.get("com", []):
        extra = letras_html(it, "BALLING", w, h, static=True) + f'<div style="position:absolute;left:30px;top:{h * 0.42:.0f}px;width:{w - 60}px;height:22px;background:{INK};transform:rotate(-1.5deg);border-radius:9px"></div>'
    inner = (f'<div id="{sid}_in" style="position:absolute;inset:0;filter:{SHADOW}"><div style="position:absolute;inset:0;background:{col};clip-path:{torn(it["id"], w, h)};'
             f'background-image:radial-gradient(rgba(0,0,0,.16) 22%,transparent 24%);background-size:12px 12px"></div>{extra}</div>')
    return wrap(it, inner), enter(it, f"#{sid}_in", it.get("motion", {}).get("enter", "slap"), it["t_in"])


def letras_html(it, text, w, h, static=False) -> str:
    r = rng(it["id"] + text)
    fonts = ["ArialBlack", "ImpactF", "GeorgiaB", "CourierB"]
    tiles = [WHITE, YEL, KRAFT, "#111", WHITE]
    n = len(text)
    tw = min(116, (w - 60) // n)
    out = []
    for i, ch in enumerate(text):
        bg = tiles[(i * 3 + 1) % len(tiles)]
        fg = WHITE if bg == "#111" else INK
        out.append(f'<span class="lt" id="{vid(it["id"])}_l{i}" style="position:absolute;left:{30 + i * (tw + 6)}px;top:{h * 0.28 + r.randint(-10, 10):.0f}px;width:{tw}px;height:{tw * 1.18:.0f}px;'
                   f'background:{bg};color:{fg};font-family:{fonts[(i + r.randint(0, 3)) % 4]};font-size:{tw * 0.8:.0f}px;line-height:{tw * 1.18:.0f}px;text-align:center;'
                   f'transform:rotate({r.randint(-7, 7)}deg);box-shadow:3px 4px 0 rgba(0,0,0,.35)">{esc(ch)}</span>')
    return "".join(out)


def letras_resgate(it):
    p = it.get("params", {})
    text = it.get("text", "")
    if p.get("acao") == "lift_em_onda":                                   # ação sobre letras já criadas pela folha b17-volta
        js = "".join(f'tl.to("#{vid(it["scene_ref"])}_l{i}",{{y:-26,duration:0.12,ease:"power2.out"}},{q(it["t_in"] + i * p.get("stagger_s", 0.04)):.4f});'
                     f'tl.to("#{vid(it["scene_ref"])}_l{i}",{{y:0,duration:0.14,ease:"power2.in"}},{q(it["t_in"] + i * p.get("stagger_s", 0.04) + 0.12):.4f});' for i in range(len(text or "BALLING")))
        return "", js
    x, y, w, h = box(it)
    inner = letras_html(it, text, w, h)
    step = p.get("step_s", 0.2)
    js = "".join(on2(f"#{vid(it['id'])}_l{i}", "opacity:0,scale:1.5,y:-40", "opacity:1,scale:1,y:0", 0.14, it["t_in"] + i * step) for i in range(len(text)))
    return wrap(it, inner), js


def etiqueta_texto(it):
    x, y, w, h = box(it)
    lines = it.get("text", "").split("|")
    sid = vid(it["id"])
    rot = it.get("params", {}).get("rot", 0)
    cor = YEL if it.get("params", {}).get("cor") == "acento" else WHITE
    ls = "".join(f'<div class="ln" data-layout-allow-occlusion style="font-size:{44 if i == 0 else 30}px;font-weight:700;letter-spacing:{2 if i else 1}px">{esc(l)}</div>' for i, l in enumerate(lines))   # fita sobre o rótulo é colagem intencional
    tape = f'<div style="position:absolute;left:-22px;top:-14px;width:96px;height:34px;background:rgba(255,230,0,.82);transform:rotate(-28deg)"></div>' if it.get("params", {}).get("fita") else ""
    inner = (f'<div id="{sid}_in" style="position:absolute;inset:0;background:{cor};color:{INK};font-family:CourierB;padding:14px 20px;box-sizing:border-box;'
             f'border:3px solid {INK};filter:{SHADOW};transform:rotate({rot}deg)">{ls}{tape}</div>')
    kind = it.get("motion", {}).get("enter", "slap")
    js = enter(it, f"#{sid}_in", "slide_overshoot_esq" if kind == "slide_overshoot_esq" else "slap", it["t_in"])
    if it.get("motion", {}).get("type_on") or kind == "type_on":
        js += f'tl.fromTo("#{sid}_in .ln",{{clipPath:"inset(0 100% 0 0)"}},{{clipPath:"inset(0 0% 0 0)",duration:0.5,stagger:0.18,ease:"steps(14)"}},{q(it["t_in"] + 0.12):.4f});\n'
    ex = it.get("motion", {}).get("exit")
    if ex == "whip_esq":
        js += f'tl.to("#{sid}_in",{{x:-900,duration:0.2,ease:"power3.in"}},{q(it["t_out"] - 0.2):.4f});\n'
    return wrap(it, inner), js


def risco_marcador(it):
    x, y, w, h = box(it)
    p = it.get("params", {})
    cor = INK if p.get("cor", "tinta") == "tinta" else YEL
    sid = vid(it["id"])
    if p.get("forma") == "rabisco":
        path = f"M10,{h * 0.2:.0f} L{w - 10},{h * 0.35:.0f} L12,{h * 0.5:.0f} L{w - 12},{h * 0.65:.0f} L14,{h * 0.8:.0f} L{w - 14},{h * 0.92:.0f}"
    else:
        path = f"M6,{h / 2:.0f} L{w - 6},{h / 2 + 4:.0f}"
    inner = (f'<svg width="{w}" height="{h}" style="position:absolute;inset:0;overflow:visible"><path id="{sid}_p" d="{path}" fill="none" stroke="{cor}" stroke-width="{p.get("esp_px", 16)}" '
             f'stroke-linecap="round" stroke-linejoin="round" pathLength="1" stroke-dasharray="1" stroke-dashoffset="1"/></svg>')
    d = p.get("dur_s", 0.25)
    return wrap(it, inner), f'tl.to("#{sid}_p",{{strokeDashoffset:0,duration:{d},ease:"none"}},{q(it["t_in"]):.4f});\n'


def carimbo(it):
    x, y, w, h = box(it)
    sid = vid(it["id"])
    rot = it.get("params", {}).get("rot", -6)
    esc_ = it.get("params", {}).get("escala", 1.0)
    fs = int(min(h * 0.55, w / max(len(it["text"]) * 0.62, 1)) * esc_)
    inner = (f'<div id="{sid}_in" style="position:absolute;inset:0;border:9px double {INK};color:{INK};font-family:ArialBlack;display:flex;align-items:center;justify-content:center;'
             f'font-size:{fs}px;letter-spacing:3px;background:rgba(255,230,0,.55);filter:{SHADOW};transform:rotate({rot}deg);text-align:center;line-height:1">{esc(it["text"])}</div>')
    t_land = it.get("t_land", it["t_in"] + 0.12)
    js = on2(f"#{sid}_in", f"opacity:0,scale:2.3,rotation:{rot - 9}", f"opacity:1,scale:1,rotation:{rot}", 0.12, t_land - 0.12, "power4.in")
    js += shake(t_land) + flash(t_land)
    return wrap(it, inner), js


def shake(t: float) -> str:
    """Tremor do palco (3 quadros): só `set` com tempo explícito (robusto a seek fora de ordem)."""
    return (f'tl.set("#stage",{{x:7,y:-5}},{q(t):.4f});tl.set("#stage",{{x:-6,y:4}},{q(t) + 1 / 30:.4f});tl.set("#stage",{{x:0,y:0}},{q(t) + 2 / 30:.4f});\n')


def flash(t: float) -> str:
    """Flash branco de 2 quadros no impacto (set/set, sem tween)."""
    return (f'tl.set("#flash",{{opacity:0.85}},{q(t):.4f});tl.set("#flash",{{opacity:0}},{q(t) + 2 / 30:.4f});\n')


def ficha_capitulo(it):
    x, y, w, h = box(it)
    sid = vid(it["id"])
    a, b = (it.get("text", "") + "|").split("|")[:2]
    inner = (f'<div id="{sid}_in" style="position:absolute;inset:0;background:{WHITE};border-left:26px solid {YEL};color:{INK};font-family:ArialBlack;padding:14px 22px;box-sizing:border-box;filter:{SHADOW};'
             f'clip-path:{torn(it["id"], w, h, 6, 46)}"><div style="font-size:30px;letter-spacing:4px;color:#7a6a3a">{esc(a)}</div><div style="font-size:44px;line-height:1.05;white-space:nowrap">{esc(b)}</div></div>')
    return wrap(it, inner), enter(it, f"#{sid}_in", it.get("motion", {}).get("enter", "slide_overshoot_dir"), it["t_in"])


def fita_adesiva(it):
    x, y, w, h = box(it)
    sid = vid(it["id"])
    p = it.get("params", {})
    col = {"acento": "rgba(255,230,0,.88)", "kraft": "rgba(201,166,120,.9)"}.get(p.get("cor", "kraft"), "rgba(201,166,120,.9)")
    txt = f'<div style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center;font-family:CourierB;font-size:{int(h * 0.5)}px;color:{INK}">{esc(it.get("text", ""))}</div>' if it.get("text") else ""
    zig = "polygon(0 8%,4% 0,8% 10%,12% 0,100% 0,100% 100%,12% 100%,8% 90%,4% 100%,0 92%)"
    inner = f'<div id="{sid}_in" style="position:absolute;inset:0;background:{col};clip-path:{zig};transform:rotate({p.get("rot", 0)}deg)">{txt}</div>'
    return wrap(it, inner), enter(it, f"#{sid}_in", "slap", it["t_in"])


def cartao_anuncio(it):
    x, y, w, h = box(it)
    sid = vid(it["id"])
    inner = (f'<div id="{sid}_in" style="position:absolute;inset:0;background:{WHITE};border:8px solid {INK};color:{INK};font-family:GeorgiaB;display:flex;align-items:center;justify-content:center;'
             f'font-size:{int(h * 0.34)}px;letter-spacing:3px;filter:{SHADOW}"><span style="border-top:5px solid {INK};border-bottom:5px solid {INK};padding:8px 26px">{esc(it["text"])}</span></div>')
    return wrap(it, inner), enter(it, f"#{sid}_in", "slide_overshoot_baixo", it["t_in"])


RULER = {"x0": 90, "x1": 990, "y": 1640, "a0": 18, "a1": 45}


def age_x(a: float) -> float:
    return RULER["x0"] + (a - RULER["a0"]) / (RULER["a1"] - RULER["a0"]) * (RULER["x1"] - RULER["x0"])


def regua_vida(it):
    sid = vid(it["id"])
    p = it.get("params", {})
    if p.get("acao") == "pinta_decada":
        a = {"20s": 20, "30s": 30, "40s": 40}[p.get("decada", "30s")]
        x0, x1 = age_x(a), age_x(a + 10)
        inner = f'<div id="{sid}_b" style="position:absolute;left:{x0:.0f}px;top:{RULER["y"] - 40}px;width:{x1 - x0:.0f}px;height:64px;background:{YEL};opacity:.85;mix-blend-mode:multiply"></div>'
        return wrap({**it, "box": [0, 0, 1080, 1920]}, inner), f'tl.fromTo("#{sid}_b",{{scaleX:0,transformOrigin:"0% 50%"}},{{scaleX:1,duration:{p.get("dur_s", 0.3)},ease:"power2.out"}},{q(it["t_in"]):.4f});\n'
    ticks = "".join(f'<div style="position:absolute;left:{age_x(a):.0f}px;top:{RULER["y"] - (26 if a % 10 == 0 else 12)}px;width:4px;height:{(26 if a % 10 == 0 else 12) + 4}px;background:{INK}"></div>' for a in range(18, 46))
    labels = "".join(f'<div style="position:absolute;left:{age_x(a) - 40:.0f}px;top:{RULER["y"] + 14}px;width:80px;text-align:center;font-family:ArialBlack;font-size:34px;color:{INK}">{esc(s)}</div>'
                     for s, a in (("20s", 20), ("30s", 30), ("40s", 40)))
    inner = (f'<div id="{sid}_in" style="position:absolute;inset:0"><div style="position:absolute;left:{RULER["x0"]}px;top:{RULER["y"]}px;width:{RULER["x1"] - RULER["x0"]}px;height:6px;background:{INK}"></div>{ticks}{labels}</div>')
    js = f'tl.fromTo("#{sid}_in",{{opacity:1,clipPath:"inset(0 100% 0 0)"}},{{clipPath:"inset(0 0% 0 0)",duration:0.5,ease:"power2.out"}},{q(it["t_in"]):.4f});\n'
    return wrap({**it, "box": [0, 0, 1080, 1920], "track": 2}, inner), js


def marcador_regua(it):
    sid = vid(it["id"])
    p = it.get("params", {})
    inner = (f'<div id="{sid}_in" style="position:absolute;left:{age_x(p["de"]) - 30:.0f}px;top:{RULER["y"] - 112}px;width:60px;height:112px">'
             f'<div style="width:0;height:0;margin:60px auto 0;border-left:22px solid transparent;border-right:22px solid transparent;border-top:44px solid {INK}"></div>'
             f'<div style="position:absolute;left:-10px;top:0;width:80px;text-align:center;font-family:ArialBlack;font-size:44px;background:{YEL};border:3px solid {INK}">{p["ate"]}</div></div>')
    dx = age_x(p["ate"]) - age_x(p["de"])
    js = on2(f"#{sid}_in", "opacity:1,x:0", f"x:{dx:.0f}", 0.5, it["t_land"] - 0.5 if it.get("t_land") else it["t_in"], "back.out(1.4)")
    return wrap({**it, "box": [0, 0, 1080, 1920], "track": 3}, inner), js


def contador_rolo(it):
    x, y, w, h = box(it)
    sid = vid(it["id"])
    p = it.get("params", {})
    de, ate = p["de"], p["ate"]
    passo = p.get("passo_s", 0.07)
    fs = int(h * 0.62)
    inner = (f'<div id="{sid}_in" style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center;font-family:ArialBlack;font-size:{fs}px;color:{INK}">'
             f'<span id="{sid}_n" style="background:{YEL};padding:0 22px;border:6px solid {INK};filter:{SHADOW}">{de}</span></div>')
    js = ""
    if de == ate:
        js += enter(it, f"#{sid}_in", "slap", it["t_in"])
    else:
        n = ate - de
        t_end = it.get("t_land", it["t_in"] + n * passo)
        for k in range(1, n + 1):
            js += f'tl.set("#{sid}_n",{{textContent:"{de + k}"}},{q(t_end - (n - k) * passo):.4f});'
        js += "\n"
    return wrap(it, inner), js


def aliancas(it):
    x, y, w, h = box(it)
    sid = vid(it["id"])
    ring = lambda cx, cy, r: f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{INK}" stroke-width="26"/><circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{YEL}" stroke-width="12"/>'
    inner = f'<svg id="{sid}_in" width="{w}" height="{h}" style="position:absolute;inset:0;filter:{SHADOW}">{ring(w * 0.38, h * 0.62, 76)}{ring(w * 0.62, h * 0.55, 64)}</svg>'
    return wrap(it, inner), enter(it, f"#{sid}_in", "drop_bounce", it["t_in"])


def sol_meio_tom(it):
    x, y, w, h = box(it)
    sid = vid(it["id"])
    inner = (f'<div id="{sid}_in" style="position:absolute;inset:0;border-radius:50%;background:{YEL};box-shadow:0 0 0 10px {INK} inset"><div style="position:absolute;inset:0;border-radius:50%;'
             f'background:radial-gradient({INK} 32%,transparent 34%) 0 0/16px 16px;-webkit-mask-image:linear-gradient(to bottom,transparent 15%,#000 95%);mask-image:linear-gradient(to bottom,transparent 15%,#000 95%)"></div></div>')
    return wrap(it, inner), enter(it, f"#{sid}_in", "sobe_em_dois", it["t_in"])


def mar_listras(it):
    x, y, w, h = box(it)
    sid = vid(it["id"])
    inner = f'<div id="{sid}_in" style="position:absolute;inset:0;background:repeating-linear-gradient(to bottom,{INK} 0 12px,{PAPER} 12px 34px);clip-path:polygon(0 10%,12% 4%,26% 12%,40% 3%,55% 11%,70% 4%,85% 12%,100% 5%,100% 100%,0 100%)"></div>'
    return wrap(it, inner), enter(it, f"#{sid}_in", "sobe_em_dois", it["t_in"])


def skyline_rasgado(it):
    x, y, w, h = box(it)
    r = rng(it["id"])
    sid = vid(it["id"])
    pts, cx = [f"0px {h}px"], 0
    while cx < w:
        bw, bh = r.randint(50, 110), r.randint(int(h * 0.25), int(h * 0.95))
        pts += [f"{cx}px {h - bh}px", f"{min(cx + bw, w)}px {h - bh}px"]
        cx += bw
    pts.append(f"{w}px {h}px")
    inner = f'<div id="{sid}_in" style="position:absolute;inset:0;background:{INK};opacity:.88;clip-path:polygon({",".join(pts)})"></div>'
    return wrap(it, inner), enter(it, f"#{sid}_in", "sobe_em_dois", it["t_in"])


def palmeira(it):
    x, y, w, h = box(it)
    sid = vid(it["id"])
    mirror = it.get("params", {}).get("espelho")
    leaves = "".join(f'<div style="position:absolute;left:{w * 0.5 - 8}px;top:{h * 0.18}px;width:{w * 0.9:.0f}px;height:22px;background:{INK};border-radius:50% 0 50% 0;transform-origin:0 50%;transform:rotate({a}deg)"></div>'
                     for a in (-35, -10, 15, 40, 190, 165, 215))
    inner = (f'<div id="{sid}_in" style="position:absolute;inset:0;transform-origin:50% 100%;{"scaleX:-1;" if False else ""}">'
             f'<div style="position:absolute;left:{w * 0.5 - 12}px;top:{h * 0.2}px;width:26px;height:{h * 0.8}px;background:{INK};border-radius:12px;transform:rotate({-4 if not mirror else 4}deg)"></div>{leaves}</div>')
    return wrap(it, inner), on2(f"#{sid}_in", "opacity:1,rotation:-30,transformOrigin:'50% 100%'", "rotation:0", 0.4, it["t_in"], "back.out(1.8)")


def notas_voando(it):
    x, y, w, h = box(it)
    p = it.get("params", {})
    r = rng(it["id"])
    sid = vid(it["id"])
    n = p.get("n", 8)
    notas = "".join(f'<div class="nt" id="{sid}_{i}" style="position:absolute;left:{r.randint(20, w - 200)}px;top:{r.randint(int(h * 0.55), h - 110)}px;width:180px;height:96px;background:{WHITE};border:5px solid {INK};'
                    f'transform:rotate({r.randint(-25, 25)}deg);font-family:GeorgiaB;font-size:54px;color:{INK};display:flex;align-items:center;justify-content:center;box-shadow:4px 5px 0 rgba(0,0,0,.3)">$</div>' for i in range(n))
    js = "".join(on2(f"#{sid}_{i}", "opacity:0,y:-900,rotation:-40", "opacity:1,y:0,rotation:0", 0.5, it["t_in"] + i * p.get("stagger_s", 0.06), "power2.in") for i in range(n))
    return wrap(it, notas), js


def aviao_jato(it):
    x, y, w, h = box(it)
    sid = vid(it["id"])
    p = it.get("params", {})
    jet = (f'<div style="position:absolute;left:0;top:{h * 0.3:.0f}px;width:300px;height:64px;background:{INK};clip-path:polygon(0 50%,12% 30%,62% 30%,78% 0,88% 0,80% 30%,100% 40%,100% 60%,80% 70%,88% 100%,78% 100%,62% 70%,12% 70%)"></div>'
           f'<div style="position:absolute;right:300px;top:{h * 0.3 + 30:.0f}px;width:620px;height:0;border-top:8px dashed {INK}"></div>' if p.get("rastro") else "")
    inner = f'<div id="{sid}_in" style="position:absolute;left:{p.get("de_x", -320) - x}px;top:0;width:{w}px;height:{h}px">{jet}</div>'
    dur = p.get("dur_s", 0.8)
    return wrap({**it, "box": [0, y, 1080, y + h]}, inner), f'tl.fromTo("#{sid}_in",{{x:0}},{{x:{p.get("ate_x", 1120) - p.get("de_x", -320)},duration:{dur},ease:"none"}},{q(it["t_in"]):.4f});\n'


def seta_marcador(it):
    x, y, w, h = box(it)
    sid = vid(it["id"])
    tx, ty = it["params"].get("aponta_para", [x + w, y + h])
    path = f"M{x},{y + h} C{x + w * 0.2},{y} {tx - 140},{ty + 150} {tx - 40},{ty + 30}"
    inner = (f'<svg width="1080" height="1920" style="position:absolute;left:{-x}px;top:{-y}px;overflow:visible"><path id="{sid}_p" d="{path}" fill="none" stroke="{YEL}" stroke-width="16" stroke-linecap="round" pathLength="1" stroke-dasharray="1" stroke-dashoffset="1"/>'
             f'<path id="{sid}_h" d="M{tx - 90},{ty + 20} L{tx - 28},{ty + 28} L{tx - 62},{ty + 92}" fill="none" stroke="{YEL}" stroke-width="16" stroke-linecap="round" stroke-linejoin="round" opacity="0"/></svg>')
    js = f'tl.to("#{sid}_p",{{strokeDashoffset:0,duration:0.4,ease:"power1.out"}},{q(it["t_in"]):.4f});tl.set("#{sid}_h",{{opacity:1}},{q(it["t_in"] + 0.38):.4f});\n'
    return wrap(it, inner, "overflow:visible"), js


def recorte_meio_tom(it):
    x, y, w, h = box(it)
    sid = vid(it["id"])
    src = it["params"].get("sprite_file", "")
    inner = f'<img id="{sid}_in" src="{src}" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover;filter:{SHADOW};transform:rotate({it["params"].get("rot", 0)}deg)"/>'
    return wrap(it, inner), enter(it, f"#{sid}_in", "slide_overshoot_esq", it["t_in"])


def rasgo_transicao(it):
    p = it.get("params", {})
    sid = vid(it["id"])
    cor = {"kraft": KRAFT, "acento": YEL}.get(p.get("cor", "kraft"), KRAFT)
    full = p.get("area", "full") == "full"
    top, hh = (0, 1920) if full else (960, 960)
    d = p.get("dur_s", 0.2)
    horiz = p.get("dir") == "esq_dir"
    inner = f'<div id="{sid}_in" style="position:absolute;inset:0;background:{cor};clip-path:{torn(it["id"], 1080, hh, 26, 54)};filter:{SHADOW}"></div>'
    frm, to = ("x:-1200", "x:1200") if horiz else (f"y:{hh}", f"y:{-hh}")
    js = f'tl.fromTo("#{sid}_in",{{{frm}}},{{{to},duration:{d},ease:"none"}},{q(it["t_in"]):.4f});\n'
    return wrap({**it, "box": [0, top, 1080, top + hh], "track": 4}, inner, "overflow:hidden"), js


REGISTRY = {f.__name__: f for f in (mesa_papel, folha_rasgada, letras_resgate, etiqueta_texto, risco_marcador, carimbo, ficha_capitulo, fita_adesiva, cartao_anuncio, regua_vida,
                                    marcador_regua, contador_rolo, aliancas, sol_meio_tom, mar_listras, skyline_rasgado, palmeira, notas_voando, aviao_jato, seta_marcador,
                                    recorte_meio_tom, rasgo_transicao)}
# camera_mesa e zoom_furo são movimentos de CENA: tratados em advanced.py (transições entre cenas), não são elementos.
