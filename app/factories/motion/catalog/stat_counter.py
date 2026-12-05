"""stat-counter: número grande que ROLA de `from` até `to` (ex.: 47 -> 54) num bloco amarelo sobre folha branca rasgada, com etiqueta, unidade e carimbo opcional.
Cada passo do rolo tem um "tique" (slot_tick); o pouso tem pop e o carimbo cai com baque, tremor e flash de 2 quadros. Peças do elements.py."""
from __future__ import annotations

from .. import elements as E
from . import _papel as K

META = {"version": 1, "dur_s": [1.4, 2.5], "params": ["from", "to", "label", "unit", "stamp"], "textos_de_tela": ["label", "unit", "stamp"],
        "descricao": ("Contador grande que rola de um número a outro (idade, anos, vitórias, nocautes, dinheiro) num bloco amarelo sobre papel rasgado, com etiqueta em cima, "
                      "unidade embaixo e carimbo opcional no fim. Use QUANDO a fala cita um NÚMERO que importa (\"at this age\", \"54 years old\", \"most knockouts ever\") "
                      "e o salto do número conta a história (ex.: 47 -> 54 = 'ainda luta aos 54')."),
        "params_doc": {"from": "int 0-9999 (valor inicial do rolo)", "to": "int 0-9999 (valor final, o fato dito na fala; diferente de from)",
                       "label": "texto <= 24 (etiqueta em cima, ex.: AGE IN THE RING)", "unit": "texto <= 14, opcional (embaixo do número, ex.: YEARS OLD)",
                       "stamp": "texto <= 14, opcional (carimbo no fim, ex.: STILL HERE)"}}

# fixture do `interlude-proof`: DIFERENTE do C24 (lá: 47 -> 54 de idade)
PROOF = {"dur": 2.3, "params": {"from": 12, "to": 31, "label": "First round knockouts", "unit": "KOs", "stamp": "Record"}, "at": [0.3, 0.8, 1.45, 2.0]}
NUM_BOX = (150, 505, 930, 895)


def timing(p: dict, dur: float) -> tuple[float, float]:
    vals = K.roll_values(int(p["from"]), int(p["to"]))
    r0 = 0.34
    r1 = min(max(r0 + 0.07 * len(vals), r0 + 0.45), dur * 0.62)
    return r0, r1


def build(pid: str, p: dict, t0: float, dur: float) -> dict:
    a, b = int(p["from"]), int(p["to"])
    label, unit, stamp = str(p.get("label", "")).upper(), str(p.get("unit", "")).upper(), str(p.get("stamp", "")).upper()
    t1 = t0 + dur
    html, js = "", ""
    h, j = K.piece(pid, E.folha_rasgada, K.item(pid, "sheet", t0 + 0.06, t1, (100, 380, 980, 1130), params={"cor": "papel", "rot": -1.5}))
    html, js = html + h, js + j
    lw = int(min(820, len(label) * 26.5 + 70))
    h, j = K.piece(pid, E.etiqueta_texto, K.item(pid, "lab", t0 + 0.14, t1, (140, 322, 140 + lw, 322 + 84), label, {"cor": "acento", "rot": -2, "fita": True}))
    html, js = html + h, js + j
    # número: bloco amarelo com borda dupla de tinta (mesma família do contador_rolo, maior e centrado)
    x0, y0, x1, y1 = NUM_BOX
    digits = max(len(str(a)), len(str(b)))
    fs = int(min(330, (x1 - x0 - 120) / (0.74 * digits)))
    sid = f"{pid}_num"
    html += (f'<div class="pe" style="left:{x0}px;top:{y0}px;width:{x1 - x0}px;height:{y1 - y0}px;display:flex;align-items:center;justify-content:center">'
             f'<div id="{sid}_in" style="position:relative;background:{E.V_YEL};border:10px solid {E.V_INK};box-shadow:0 0 0 6px {E.V_YEL},0 0 0 12px {E.V_INK};filter:{E.SHADOW};'
             f'padding:0 40px;transform:rotate(1.5deg)"><span id="{sid}_n" class="pp-txt" style="display:block;font-size:{fs}px;line-height:{int(fs * 1.12)}px;text-align:center;'
             f'min-width:{int(fs * 0.74 * digits)}px">{a}</span></div></div>')
    r0, r1 = timing(p, dur)
    js += E.on2(f"#{sid}_in", "opacity:0,scale:1.35,y:-30,rotation:6", "opacity:1,scale:1,y:0,rotation:1.5", 0.18, t0 + 0.16)
    vals = K.roll_values(a, b)
    cues = [{"t": t0, "som": "tape_rip", "ganho_db": -2}]
    for k, v in enumerate(vals):
        tt = t0 + r0 + (r1 - r0) * (k + 1) / len(vals)
        js += (f'tl.set("#{sid}_n",{{textContent:"{v}"}},{K.q(tt):.4f});'
               f'tl.fromTo("#{sid}_n",{{y:-22}},{{y:0,duration:0.066,ease:"none",immediateRender:false}},{K.q(tt):.4f});\n')
        cues.append({"t": tt, "som": "slot_tick", "ganho_db": 2})
    js += f'tl.fromTo("#{sid}_in",{{scale:1.18}},{{scale:1,duration:0.2,ease:"back.out(3)",immediateRender:false}},{K.q(t0 + r1 + 1 / 30):.4f});\n'
    cues.append({"t": t0 + r1, "som": "pop", "ganho_db": 0})
    # zona de baixo (abaixo da legenda): o valor de partida num papelzinho, riscado à caneta quando o rolo começa
    cw = int(max(220, len(str(a)) * 70 + 90))
    cx0 = 540 - cw // 2
    h, j = K.piece(pid, E.folha_rasgada, K.item(pid, "fromchip", t0 + 0.2, t1, (cx0, 1490, cx0 + cw, 1630), params={"cor": "papel", "rot": -3}))
    html, js = html + h, js + j
    html += (f'<div class="pe" style="left:{cx0}px;top:1490px;width:{cw}px;height:140px;display:flex;align-items:center;justify-content:center">'
             f'<span id="{pid}_from" class="pp-txt" style="font-size:96px;color:#5a5040;transform:rotate(-3deg)">{a}</span></div>')
    js += E.on2(f"#{pid}_from", "opacity:0,scale:1.22,y:-34", "opacity:1,scale:1,y:0", 0.18, t0 + 0.2)
    h, j = K.piece(pid, E.risco_marcador, K.item(pid, "strike", t0 + r0, t1, (cx0 + 10, 1530, cx0 + cw - 10, 1590), params={"cor": "tinta", "esp_px": 14, "dur_s": 0.18}))
    html, js = html + h, js + j + f'tl.fromTo("#{E.vid(pid + "_strike")}",{{opacity:0}},{{opacity:1,duration:0.01,ease:"none"}},{K.q(t0 + r0):.4f});\n'   # esconde o ponto da ponta redonda antes do risco
    cues.append({"t": t0 + r0, "som": "marker", "ganho_db": -2})
    if unit:
        ufs = K.fit_fs(unit, 700, 74, 44)
        html += (f'<div class="pe" style="left:140px;top:{y1 + 8}px;width:800px;text-align:center"><span id="{pid}_unit" class="pp-txt" style="display:inline-block;font-size:{ufs}px;'
                 f'letter-spacing:4px">{E.esc(unit)}</span></div>')
        js += E.on2(f"#{pid}_unit", "opacity:0,y:30", "opacity:1,y:0", 0.16, t0 + r1 - 0.06, "power2.out")
    if stamp:
        sw = int(min(560, max(300, len(stamp) * 50 + 90)))
        t_land = t0 + r1 + 0.16
        h, j = K.piece(pid, E.carimbo, {**K.item(pid, "stamp", t_land - 0.12, t1, (940 - sw, 1015, 940, 1125), stamp, {"rot": -7}), "t_land": t_land})
        html, js = html + h, js + j
        cues.append({"t": t_land, "som": "thud", "ganho_db": -3})
    cues.append({"t": t1 - 0.22, "som": "whoosh_curto"})
    html_s, js_s = K.scene(pid, html, js, t0, dur, "baixo", "esq")
    return {"html": html_s, "css": "", "js": js_s, "cues": cues, "papel": True}


def check(wid: str, p: dict, t: float, ctx: dict) -> tuple[dict, list[dict]]:
    fs: list[dict] = []
    ok = K.int_ok(fs, "from", p.get("from"), 0, 9999, wid, t) & K.int_ok(fs, "to", p.get("to"), 0, 9999, wid, t)
    if ok and p["from"] == p["to"]:
        fs.append({"nivel": "ERRO", "codigo": "interludio_param", "t": t, "msg": f"{wid}: stat-counter com from == to ({p['from']}): nada para rolar"})
    K.label_ok_len(fs, "label", p.get("label"), 24, wid, t, required=True)
    K.label_ok_len(fs, "unit", p.get("unit"), 14, wid, t)
    K.label_ok_len(fs, "stamp", p.get("stamp"), 14, wid, t)
    return {}, fs
