"""lower-card: cartão de papel (etiqueta + título, citação ou contador) no terço de baixo, no MESMO idioma visual dos interlúdios (papel, fita, carimbo, entrada com 'slap').
É um overlay pequeno (sem placa de fundo): não conta como interlúdio na regra de podcast visível. Substitui o cartão ASS quando a receita liga `cards_motion`."""
from __future__ import annotations

from ._common import PACK, js_str

META = {"version": 1, "dur_s": [1.0, 8.0], "params": ["kind", "eyebrow", "title", "from", "to"], "textos_de_tela": ["eyebrow", "title"], "overlay": True,
        "descricao": "Cartão de papel com fita no terço de baixo: etiqueta amarela + título (card), citação entre aspas (quote) ou contador que sobe (counter)"}

PROOF = {"dur": 3.0, "params": {"kind": "counter", "eyebrow": "ROUNDS WON", "from": 1, "to": 4}, "at": [0.6, 2.0]}
TOP, LEFT, W = 1470, 90, 900


def build(pid: str, p: dict, t0: float, dur: float) -> dict:
    kind = p.get("kind", "card")
    eb = str(p.get("eyebrow", "")).upper()
    ti = str(p.get("title", "")).upper()
    if kind == "quote":
        ti = f"“{ti}”"
    if kind == "counter":
        body = f'<div class="lc-num"><b id="{pid}-num">{int(p.get("from", 0))}</b></div>'
    else:
        body = f'<div class="lc-title" style="font-size:{58 if len(ti) <= 18 else 46}px">{ti}</div>'
    html = (f'<div class="clip scene" id="{pid}" data-start="{t0:.4f}" data-duration="{dur:.4f}" data-track-index="2">'
            f'<div class="abs lc" id="{pid}-c" style="left:{LEFT}px;top:{TOP}px;width:{W}px"><div class="lc-tape"></div>'
            f'<div class="lc-eb"><span>{eb}</span></div>{body}</div></div>')
    css = (f".lc{{background:{PACK['papel']};border:6px solid {PACK['tinta']};box-shadow:10px 12px 0 rgba(20,20,20,.85);padding:26px 34px 22px;text-align:center}}"
           f".lc-tape{{position:absolute;left:34px;top:-26px;width:190px;height:44px;background:{PACK['acento']};transform:rotate(-5deg)}}"
           f".lc-eb span{{display:inline-block;background:{PACK['tinta']};color:{PACK['acento']};font:900 32px '{PACK['rotulo']}';letter-spacing:.14em;padding:7px 18px}}"
           f".lc-title{{margin-top:14px;font-family:'{PACK['titulo']}';color:{PACK['tinta']};line-height:1.08}}"
           f".lc-num{{font-family:'{PACK['titulo']}';color:{PACK['alerta']};font-size:120px;line-height:1.05;margin-top:4px}}")
    out = max(dur - 0.3, 0.4)
    js = (f'tl.fromTo("#{pid}-c",{{scale:1.35,opacity:0,rotation:3,transformOrigin:"50% 50%"}},{{scale:1,opacity:1,rotation:-1.5,duration:.16,ease:"power4.in"}},{t0:.4f});'
          f'tl.to("#{pid}-c",{{y:60,opacity:0,duration:.22,ease:"power2.in"}},{t0 + out:.4f});')
    cues = [{"t": t0, "som": "pop", "ganho_db": -4}]
    if kind == "counter":
        a, b = int(p.get("from", 0)), int(p.get("to", 0))
        steps = abs(b - a)
        span = min(max(dur - 0.9, 0.3), 0.25 * max(steps, 1))
        for i in range(1, steps + 1):
            tt = t0 + 0.35 + span * i / max(steps, 1)
            val = a + (i if b >= a else -i)
            js += f'tl.call(function(){{document.getElementById("{pid}-num").textContent={val}}},null,{tt:.4f});'
            cues.append({"t": tt, "som": "marker", "ganho_db": -6})
    return {"html": html, "css": css, "js": js, "cues": cues}
