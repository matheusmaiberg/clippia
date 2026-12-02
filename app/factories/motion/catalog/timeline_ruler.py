"""timeline-ruler: régua/linha do tempo PARAMETRIZADA (qualquer faixa: 18-54 anos, 1997-2026...) que se desenha, com marcas rotuladas, um marcador amarelo
que DESLIZA de `start` até `end` contando o valor, faixa marca-texto no trecho percorrido e carimbo que cai no ponto final. Escala automática (rótulos 'redondos')."""
from __future__ import annotations

from .. import elements as E
from . import _papel as K

META = {"version": 1, "dur_s": [1.5, 2.5], "params": ["from", "to", "start", "end", "marks", "label", "stamp"], "textos_de_tela": ["label", "marks[].label", "stamp"],
        "descricao": ("Linha do tempo em régua de papel (escala automática) com marcas rotuladas; um marcador amarelo desliza de um ponto a outro contando o valor e um carimbo "
                      "cai no ponto final. Use QUANDO a fala compara DOIS MOMENTOS no tempo (idade de antes x agora, ano do título x hoje, 'twenty years later') "
                      "e a DISTÂNCIA entre eles é o espanto."),
        "params_doc": {"from": "int (início da régua)", "to": "int (fim da régua; to - from entre 4 e 400)", "start": "int, opcional (onde o marcador sai; padrão from)",
                       "end": "int, opcional (onde o marcador para; padrão to)", "marks": "lista de até 4 {at: int, label: texto <= 12}",
                       "label": "texto <= 24 (título, ex.: AGE IN THE RING)", "stamp": "texto <= 12, opcional (carimbo no ponto final)"}}

# fixture: DIFERENTE do C23/C24 (que usam idade 18-45/54): aqui anos
PROOF = {"dur": 2.4, "params": {"from": 1995, "to": 2026, "start": 1997, "end": 2026, "label": "Years in boxing", "stamp": "Still here",
                                "marks": [{"at": 1997, "label": "Pro debut"}, {"at": 2007, "label": "Title"}]}, "at": [0.3, 0.9, 1.5, 2.15]}
X0, X1, Y = 135, 945, 900


def nice_step(span: int, max_labels: int = 6) -> int:
    for base in (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000):
        if span / base <= max_labels - 1:
            return base
    return 1000


def xpos(v: float, a: int, b: int) -> float:
    return X0 + (v - a) / max(b - a, 1) * (X1 - X0)


def build(pid: str, p: dict, t0: float, dur: float) -> dict:
    t1 = t0 + dur
    a, b = int(p["from"]), int(p["to"])
    s, e = int(p.get("start", a)), int(p.get("end", b))
    label, stamp = str(p.get("label", "")).upper(), str(p.get("stamp", "")).upper()
    html, js, cues = "", "", [{"t": t0, "som": "tape_rip", "ganho_db": -3}]
    if label:
        lw = int(min(860, len(label) * 26.5 + 70))
        h, j = K.piece(pid, E.etiqueta_texto, K.item(pid, "lab", t0 + 0.06, t1, (110, 340, 110 + lw, 340 + 84), label, {"cor": "acento", "rot": -2, "fita": True}))
        html, js = html + h, js + j
    # papel da régua (tira branca rasgada) + régua
    h, j = K.piece(pid, E.folha_rasgada, K.item(pid, "strip", t0 + 0.1, t1, (60, 820, 1020, 1000), params={"cor": "papel", "rot": -0.8}))
    html, js = html + h, js + j
    major = nice_step(b - a)
    minor = major // 5 if major % 5 == 0 and major >= 5 and (b - a) / (major // 5) <= 60 else (major // 2 if major % 2 == 0 and (b - a) / (major // 2) <= 60 else major)
    minor = max(minor, 1)
    ticks, labels = "", ""
    v = a + (-a) % minor
    while v <= b:
        big = v % major == 0
        hh = 34 if big else 16
        ticks += f'<div style="position:absolute;left:{xpos(v, a, b) - 2.5:.1f}px;top:{Y - hh}px;width:5px;height:{hh + 3}px;background:{K.INK}"></div>'
        if big:
            labels += (f'<div style="position:absolute;left:{xpos(v, a, b) - 80:.0f}px;top:{Y + 16}px;width:160px;text-align:center;font-family:ArialBlack;font-size:{38 if b < 1000 else 34}px;'
                       f'color:{K.INK}">{v}</div>')
        v += minor
    sid = f"{pid}_ruler"
    xs, xe = xpos(s, a, b), xpos(e, a, b)
    html += (f'<div class="pe" style="left:0;top:0;width:1080px;height:1170px"><div id="{sid}" style="position:absolute;inset:0">'
             f'<div id="{pid}_band" style="position:absolute;left:{min(xs, xe):.0f}px;top:{Y - 40}px;width:{abs(xe - xs):.0f}px;height:46px;background:{K.YEL};opacity:.9;'
             f'transform-origin:{"0%" if xe >= xs else "100%"} 50%"></div>'
             f'<div style="position:absolute;left:{X0 - 6}px;top:{Y}px;width:{X1 - X0 + 12}px;height:7px;background:{K.INK}"></div>{ticks}{labels}</div></div>')
    js += f'tl.fromTo("#{sid}",{{clipPath:"inset(0 100% 0 0)"}},{{clipPath:"inset(0 0% 0 0)",duration:0.36,ease:"power2.out"}},{K.q(t0 + 0.16):.4f});\n'
    cues.append({"t": t0 + 0.16, "som": "marker", "ganho_db": 0})
    # marcas (bandeirinhas acima da régua), em 2 alturas quando ficam perto
    marks = [m for m in p.get("marks", []) if isinstance(m, dict)][:4]
    last_x, row = -999.0, 0
    for k, m in enumerate(sorted(marks, key=lambda m: m["at"])):
        mx = xpos(int(m["at"]), a, b)
        txt = str(m.get("label", "")).upper()
        mw = int(len(txt) * 21 + 44)
        row = (1 - row) if mx - last_x < mw + 20 else 0
        last_x = mx
        top = (700 if row == 0 else 610)
        lx = max(70, min(1010 - mw, mx - mw / 2))
        mid = f"{pid}_m{k}"
        html += (f'<div class="pe" style="left:0;top:0;width:1080px;height:1170px"><div id="{mid}" style="position:absolute;inset:0">'
                 f'<div style="position:absolute;left:{mx - 2.5:.0f}px;top:{top + 60}px;width:5px;height:{Y - top - 60}px;background:{K.INK}"></div>'
                 f'<div style="position:absolute;left:{lx:.0f}px;top:{top}px;width:{mw}px;height:60px;background:{K.WHITE};border:4px solid {K.INK};font-family:CourierB;font-weight:700;'
                 f'font-size:34px;line-height:52px;text-align:center;color:{K.INK};filter:{E.SHADOW};transform:rotate({(-1.5 if k % 2 else 1.5)}deg)">{E.esc(txt)}</div></div></div>')
        tm = t0 + 0.42 + 0.1 * k
        js += E.on2(f"#{mid}", "opacity:0,y:-40", "opacity:1,y:0", 0.14, tm)
        cues.append({"t": tm, "som": "pop", "ganho_db": -4})
    # marcador: seta + caixa amarela com o valor contando (abaixo da régua)
    mid = f"{pid}_mk"
    vals = K.roll_values(s, e, 12)
    m0, m1 = t0 + 0.55, min(t0 + 0.55 + 0.75, t1 - 0.6)
    html += (f'<div class="pe" style="left:{xs - 100:.0f}px;top:{Y + 70}px;width:200px;height:170px"><div id="{mid}" style="position:absolute;inset:0">'
             f'<div style="width:0;height:0;margin:0 auto;border-left:26px solid transparent;border-right:26px solid transparent;border-bottom:44px solid {K.INK}"></div>'
             f'<div id="{mid}_n" style="margin:0 auto;width:{190 if max(abs(s), abs(e)) >= 1000 else 150}px;background:{K.YEL};border:5px solid {K.INK};font-family:ArialBlack;font-size:58px;'
             f'line-height:84px;text-align:center;color:{K.INK};filter:{E.SHADOW}">{s}</div></div></div>')
    js += E.on2(f"#{mid}", "opacity:0,y:60", "opacity:1,y:0", 0.14, m0 - 0.16, "back.out(2)")
    js += f'tl.fromTo("#{mid}",{{x:0}},{{x:{xe - xs:.0f},duration:{m1 - m0:.3f},ease:"power2.inOut",immediateRender:false}},{K.q(m0):.4f});\n'
    js += f'tl.fromTo("#{pid}_band",{{scaleX:0}},{{scaleX:1,duration:{m1 - m0:.3f},ease:"power2.inOut"}},{K.q(m0):.4f});\n'
    for k, v in enumerate(vals):
        tt = m0 + (m1 - m0) * (k + 1) / len(vals)
        js += f'tl.set("#{mid}_n",{{textContent:"{v}"}},{K.q(tt):.4f});'
        cues.append({"t": tt, "som": "slot_tick", "ganho_db": 0})
    js += "\n"
    cues.append({"t": m0, "som": "paper_slide", "ganho_db": -2})
    if stamp:
        sw = int(min(620, max(280, len(stamp) * 50 + 90)))
        cx = max(80 + sw / 2, min(1000 - sw / 2, xe))
        t_land = m1 + 0.14
        h, j = K.piece(pid, E.carimbo, {**K.item(pid, "stamp", t_land - 0.12, t1, (cx - sw / 2, 475, cx + sw / 2, 585), stamp, {"rot": -6}), "t_land": t_land})
        html, js = html + h, js + j
        cues.append({"t": t_land, "som": "thud", "ganho_db": -3})
    # zona de baixo (abaixo da legenda): o trecho percorrido num papelzinho, "INÍCIO -> FIM"
    span = f"{s} &#8594; {e}"
    cw = int(len(f"{s} > {e}") * 52 + 110)
    cx0 = 540 - cw // 2
    h, j = K.piece(pid, E.folha_rasgada, K.item(pid, "spanchip", m1 + 0.02, t1, (cx0, 1492, cx0 + cw, 1622), params={"cor": "papel", "rot": 2}))
    html, js = html + h, js + j
    html += (f'<div class="pe" style="left:{cx0}px;top:1492px;width:{cw}px;height:130px;display:flex;align-items:center;justify-content:center">'
             f'<span id="{pid}_span" class="pp-txt" style="font-size:72px;transform:rotate(2deg)">{span}</span></div>')
    js += E.on2(f"#{pid}_span", "opacity:0,scale:1.22,y:-34", "opacity:1,scale:1,y:0", 0.18, m1 + 0.02)
    cues.append({"t": t1 - 0.22, "som": "whoosh_curto"})
    html_s, js_s = K.scene(pid, html, js, t0, dur, "baixo", "esq")
    return {"html": html_s, "css": "", "js": js_s, "cues": cues, "papel": True}


def check(wid: str, p: dict, t: float, ctx: dict) -> tuple[dict, list[dict]]:
    fs: list[dict] = []
    texts = {}
    if not (K.int_ok(fs, "from", p.get("from"), -9999, 9999, wid, t) & K.int_ok(fs, "to", p.get("to"), -9999, 9999, wid, t)):
        return texts, fs
    a, b = p["from"], p["to"]
    if not 4 <= b - a <= 400:
        fs.append({"nivel": "ERRO", "codigo": "interludio_param", "t": t, "msg": f"{wid}: régua {a}-{b}: to - from deve ficar entre 4 e 400"})
    for k in ("start", "end"):
        if k in p:
            K.int_ok(fs, k, p[k], a, b, wid, t)
    if p.get("start", a) == p.get("end", b):
        fs.append({"nivel": "ERRO", "codigo": "interludio_param", "t": t, "msg": f"{wid}: marcador sem deslocamento (start == end)"})
    marks = p.get("marks", [])
    if not isinstance(marks, list) or len(marks) > 4:
        fs.append({"nivel": "ERRO", "codigo": "interludio_param", "t": t, "msg": f"{wid}: marks deve ser lista de até 4 {{at, label}}"})
        marks = []
    for k, m in enumerate(marks):
        if not isinstance(m, dict):
            fs.append({"nivel": "ERRO", "codigo": "interludio_param", "t": t, "msg": f"{wid}: marks[{k}] não é {{at, label}}"})
            continue
        K.int_ok(fs, f"marks[{k}].at", m.get("at"), a, b, wid, t)
        K.label_ok_len(fs, f"marks[{k}].label", m.get("label"), 12, wid, t, required=True)
        texts[f"{wid}.marks[{k}]"] = str(m.get("label", ""))
    K.label_ok_len(fs, "label", p.get("label"), 24, wid, t, required=True)
    K.label_ok_len(fs, "stamp", p.get("stamp"), 12, wid, t)
    return texts, fs
