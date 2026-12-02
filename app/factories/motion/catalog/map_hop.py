"""map-hop: mapa-múndi vetorial (Natural Earth 110m, domínio público, offline) com arco tracejado e avião de A para B, pouso com anel e contador de viagens.
Inspirado no bloco `nyc-paris-flight` do registry, mas com geometria própria (o bloco do registry é um PNG fixo de NYC-Paris em 1920x1080). Rótulos só A-Z.
A janela do mapa sai da rota (`view`): qualquer par de PLACES serve, inclusive rotas que cruzam o Pacífico (meridiano 180)."""
from __future__ import annotations

import json
import math
from pathlib import Path

from ._common import PACK, plate, transitions

META = {"version": 1, "dur_s": [1.6, 2.6], "params": ["from", "to", "counter"], "textos_de_tela": ["from", "to", "counter.label"],
        "descricao": "Mapa em papel azul: avião voa de A para B (arco tracejado), pousa com anel e conta as viagens. Só para viagem/deslocamento.",
        "params_doc": {"from": "lugar (lista abaixo)", "to": "lugar (lista abaixo)", "counter": "opcional {label, from, to}"}}

GEO = Path(__file__).resolve().parents[1] / "assets" / "geo" / "ne_110m_land.geojson"
PLACES = {"USA": (-98.0, 39.0), "JAPAN": (138.0, 36.0), "BRAZIL": (-52.0, -10.0), "MEXICO": (-102.0, 23.0), "CANADA": (-106.0, 56.0), "CHINA": (104.0, 35.0), "KOREA": (127.8, 36.5), "AUSTRALIA": (134.0, -25.0),
          "UK": (-2.0, 54.0), "FRANCE": (2.0, 46.5), "ENGLAND": (-1.5, 52.5), "RUSSIA": (100.0, 60.0), "THAILAND": (101.0, 15.0)}
K = 12.0                      # px por grau
MAP_H = 810                   # altura da faixa do mapa na tela


def _merc(lat: float) -> float:
    return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * 180 / math.pi * K


def _ring(ring: list, wrap: bool) -> list[tuple[float, float]]:
    """Desembrulha o meridiano 180 por ANEL. wrap (rota cruza o Pacífico): anel das Américas inteiro +360. Sempre: pontos da Tchukotka (lon < -150) de anéis eurasianos (média de lon >= -11) +360."""
    mean = sum(x for x, _ in ring) / len(ring)
    return [(x + 360 if ((wrap and mean < -11) or (mean >= -11 and x < -150)) else x, y) for x, y in ring]


def view(a: str, b: str) -> dict:
    """Janela do mapa a partir da rota: qualquer par de lugares de PLACES (não só EUA-Japão)."""
    (lo_a, la_a), (lo_b, la_b) = PLACES[a], PLACES[b]
    wrap = abs(lo_a - lo_b) > 180
    f = (lambda x: x + 360 if x < -11 else x) if wrap else (lambda x: x)
    xs = [f(lo_a), f(lo_b)]
    return {"wrap": wrap, "lon0": min(xs) - 33, "lon1": max(xs) + 28, "lat_top": min(75.0, round(max(la_a, la_b) + 23)), "f": f}


def land_path(v: dict) -> str:
    ytop, parts, lon0, lon1 = _merc(v["lat_top"]), [], v["lon0"], v["lon1"]
    for f in json.loads(GEO.read_text(encoding="utf-8"))["features"]:
        g = f["geometry"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        for poly in polys:
            pts = _ring(poly[0], v["wrap"])
            if all(x < lon0 - 10 or x > lon1 + 10 for x, _ in pts):
                continue
            lo, hi = lon0 - 20, lon1 + 20                                    # pontos muito fora da janela ficam presos na borda (sem arestas gigantes cruzando a tela)
            parts.append('<path d="M' + " L".join(f"{(min(max(x, lo), hi) - lon0) * K:.0f} {ytop - _merc(max(min(y, 80), -80)):.0f}" for x, y in pts) + 'Z"/>')
    return "".join(parts)


def xy(place: str, v: dict) -> tuple[float, float]:
    lon, lat = PLACES[place]
    return (v["f"](lon) - v["lon0"]) * K, _merc(v["lat_top"]) - _merc(lat)


# fixture do `interlude-proof`: parâmetros DIFERENTES dos do C14 (prova que o tipo não ficou preso ao clipe)
PROOF = {"dur": 2.0, "params": {"from": "BRAZIL", "to": "UK", "counter": {"label": "TRIPS", "to": 3}}, "at": [0.7, 1.5]}


def build(pid: str, p: dict, t0: float, dur: float) -> dict:
    a, b = p["from"].upper(), p["to"].upper()
    v = view(a, b)
    (ax, ay), (bx, by) = xy(a, v), xy(b, v)
    cx_, cy_ = (ax + bx) / 2, min(ay, by) - 190                      # ponto de controle: o arco sobe (rota de grande círculo no hemisfério norte)
    W, H = round((v["lon1"] - v["lon0"]) * K), MAP_H
    top = 560
    pan0, pan1 = 540 - ax, 540 - bx
    ct = p.get("counter") or {}
    n = int(ct.get("to", 0))
    fl0, fl1 = t0 + 0.3, t0 + 1.12
    svg = (f'<svg class="abs" id="{pid}-svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" style="left:0;top:0;overflow:visible">'
           f'<g fill="#f1e8d2" stroke="#2c3e4a" stroke-width="3" stroke-linejoin="round">{land_path(v)}</g>'
           f'<path id="{pid}-arc" d="M{ax:.0f} {ay:.0f} Q{cx_:.0f} {cy_:.0f} {bx:.0f} {by:.0f}" fill="none" stroke="{PACK["alerta"]}" stroke-width="9" stroke-linecap="round" stroke-dasharray="26 18"/>'
           f'<circle id="{pid}-pa" cx="{ax:.0f}" cy="{ay:.0f}" r="20" fill="#fff" stroke="{PACK["tinta"]}" stroke-width="7"/>'
           f'<circle id="{pid}-pb" cx="{bx:.0f}" cy="{by:.0f}" r="20" fill="#fff" stroke="{PACK["tinta"]}" stroke-width="7"/>'
           f'<circle id="{pid}-ring" cx="{bx:.0f}" cy="{by:.0f}" r="20" fill="none" stroke="{PACK["alerta"]}" stroke-width="8" opacity="0"/>'
           f'<g id="{pid}-plane"><path d="M-46 0 L-18 -12 L8 -52 L26 -52 L12 -10 L44 -4 L50 0 L44 4 L12 10 L26 52 L8 52 L-18 12 Z" fill="#fff" stroke="{PACK["tinta"]}" stroke-width="5" stroke-linejoin="round"/></g></svg>')
    lab = lambda pl, x, y: (f'<div class="abs lab" id="{pid}-l{pl}" style="left:{x - 150:.0f}px;top:{y + 36:.0f}px;width:300px;text-align:center"><span>{a if pl == "a" else b}</span></div>')   # noqa: E731
    inner = (f'<div class="grain"></div><div class="abs" id="{pid}-map" style="left:0;top:{top}px;width:{W}px;height:{H}px">{svg}{lab("a", ax, ay)}{lab("b", bx, by)}</div>'
             + (f'<div class="abs" id="{pid}-cnt" style="left:0;top:380px;width:1080px;text-align:center"><span class="cnt"><b id="{pid}-num">0</b> {str(ct.get("label", "TRIPS")).upper()}</span></div>' if ct else ""))
    css = (f".lab span{{display:inline-block;background:{PACK['tinta']};color:#fff;font:900 40px '{PACK['rotulo']}';letter-spacing:.12em;padding:8px 20px}}"
           f".cnt{{display:inline-block;background:{PACK['acento']};color:{PACK['tinta']};font:400 64px '{PACK['titulo']}';padding:10px 30px;border:6px solid {PACK['tinta']}}}")
    js = (transitions(pid, t0, dur, "dir", "cima") +
          f'gsap.set("#{pid}-la,#{pid}-lb,#{pid}-pb,#{pid}-plane",{{opacity:0}});'
          f'tl.fromTo("#{pid}-map",{{x:{pan0:.0f}}},{{x:{pan1:.0f},duration:{fl1 - fl0:.3f},ease:"power2.inOut"}},{fl0:.4f});'
          f'tl.fromTo("#{pid}-la",{{scale:.6,opacity:0,transformOrigin:"50% 50%"}},{{scale:1,opacity:1,duration:.2,ease:"back.out(2)"}},{t0 + 0.2:.4f});'
          f'var prog={{v:0}};var plane=document.getElementById("{pid}-plane");'
          f'function place(){{var v=prog.v,m=1-v,x=m*m*{ax:.2f}+2*m*v*{cx_:.2f}+v*v*{bx:.2f},y=m*m*{ay:.2f}+2*m*v*{cy_:.2f}+v*v*{by:.2f},dx=2*m*({cx_:.2f}-{ax:.2f})+2*v*({bx:.2f}-{cx_:.2f}),dy=2*m*({cy_:.2f}-{ay:.2f})+2*v*({by:.2f}-{cy_:.2f}),ang=Math.atan2(dy,dx)*180/Math.PI;'
          f'plane.setAttribute("transform","translate("+x.toFixed(1)+" "+y.toFixed(1)+") rotate("+ang.toFixed(1)+") scale(1,"+(dx<0?-1:1)+")");plane.style.opacity=v>0?1:0}}'
          f'tl.to(prog,{{v:1,duration:{fl1 - fl0:.3f},ease:"power2.inOut",onUpdate:place}},{fl0:.4f});'
          f'tl.fromTo("#{pid}-arc",{{opacity:.0}},{{opacity:1,duration:.2}},{fl0:.4f});'
          f'tl.fromTo("#{pid}-pb",{{opacity:0,scale:.4,transformOrigin:"50% 50%"}},{{opacity:1,scale:1,duration:.2,ease:"back.out(2.4)"}},{fl1 - 0.1:.4f});'
          f'tl.fromTo("#{pid}-ring",{{opacity:.9,attr:{{r:20}}}},{{opacity:0,attr:{{r:110}},duration:.5,ease:"power2.out"}},{fl1:.4f});'
          f'tl.fromTo("#{pid}-lb",{{scale:.6,opacity:0,transformOrigin:"50% 50%"}},{{scale:1,opacity:1,duration:.2,ease:"back.out(2)"}},{fl1:.4f});'
          + (f'tl.fromTo("#{pid}-cnt",{{scale:1.5,opacity:0,transformOrigin:"50% 50%"}},{{scale:1,opacity:1,duration:.16,ease:"power4.in"}},{fl1 + 0.12:.4f});'
             f'for(var ci=1;ci<={n};ci++)(function(k){{tl.call(function(){{document.getElementById("{pid}-num").textContent=k}},null,{fl1 + 0.14:.4f}+k*{0.3 / max(n, 1):.4f})}})(ci);' if ct else ""))
    return {"html": plate(pid, "#5f93ab", inner, t0, dur), "css": css, "js": js,
            "cues": [{"t": t0, "som": "paper_slide", "ganho_db": -2}, {"t": fl0, "som": "whoosh_longo", "ganho_db": -4}, {"t": fl1, "som": "pop"}] + ([{"t": fl1 + 0.14, "som": "marker"}] if ct else [])}
