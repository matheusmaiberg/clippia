"""headline-stack: 2 a 4 frases curtas empilhadas como etiquetas RASGADAS (amarela/branca alternadas, tortas), entrando uma a uma no ritmo da fala
(`lines[].say` ancora cada linha na palavra dita; sem `say`, ritmo fixo). A última linha bate com baque e tremor. Kicker opcional em cima."""
from __future__ import annotations

from .. import elements as E
from . import _papel as K

META = {"version": 1, "dur_s": [1.6, 2.5], "params": ["lines", "kicker"], "textos_de_tela": ["lines[].text", "kicker"],
        "descricao": ("Manchete em 2-4 tiras de papel rasgado (amarelo/branco) que caem empilhadas, uma por batida da fala, a última com baque. "
                      "Use QUANDO a fala enumera passos ou fatos em sequência (\"back in the gym\" -> \"sparring young lions\" -> \"fight in January\") ou para "
                      "resumir uma virada em frases de manchete. Cada linha pode ancorar no instante em que é dita (`say`)."),
        "params_doc": {"lines": "lista de 2-4 objetos {text <= 28, say?: frase LITERAL do roteiro onde a linha entra (dentro da janela)}",
                       "kicker": "texto <= 20, opcional (etiqueta pequena em cima, ex.: THE COMEBACK)"}}

# fixture: DIFERENTE do C24
PROOF = {"dur": 2.4, "params": {"kicker": "Fight week", "lines": [{"text": "Two weeks of camp"}, {"text": "Sparring every day"}, {"text": "Ring rust? None"}]},
         "at": [0.35, 0.9, 1.5, 2.1]}
ROT = (-2.5, 1.8, -1.4, 2.4)
COL = (K.YEL, K.WHITE, K.YEL, K.WHITE)


def line_text(x) -> str:
    return str(x.get("text", "") if isinstance(x, dict) else x).upper()


def build(pid: str, p: dict, t0: float, dur: float) -> dict:
    t1 = t0 + dur
    lines = [x for x in p.get("lines", [])][:4]
    n = max(len(lines), 1)
    kicker = str(p.get("kicker", "")).upper()
    lh, gap = 172, 26
    total = n * lh + (n - 1) * gap
    top = 340 + (810 - total) // 2 + (44 if kicker else 0)
    html, js, cues = "", "", []
    step = min(0.42, (dur * 0.62) / n)
    if kicker:
        kw = int(len(kicker) * 24 + 56)
        html += (f'<div class="pe" style="left:{540 - kw // 2}px;top:{top - 96}px;width:{kw}px;height:62px"><div id="{pid}_k" style="position:absolute;inset:0;background:{K.INK};'
                 f'color:{K.YEL};font-family:CourierB;font-weight:700;font-size:40px;letter-spacing:3px;display:flex;align-items:center;justify-content:center;transform:rotate(-1deg)">'
                 f'{E.esc(kicker)}</div></div>')
        js += E.on2(f"#{pid}_k", "opacity:0,scaleX:0,transformOrigin:'0% 50%'", "opacity:1,scaleX:1", 0.16, t0 + 0.08, "power2.out")
        cues.append({"t": t0 + 0.08, "som": "type_key", "ganho_db": 4})
    for i, x in enumerate(lines):
        txt = line_text(x)
        fs = K.fit_fs(txt, 860, 108, 52)
        w = int(min(980, K.text_w(txt, fs) + 90))
        xl = 70 if i % 2 == 0 else 1010 - w
        if n == 2 or w > 860:
            xl = (1080 - w) // 2 + (-26 if i % 2 == 0 else 26)
        y = top + i * (lh + gap)
        rel = x.get("_t") if isinstance(x, dict) and x.get("_t") is not None else 0.14 + i * step
        rel = max(0.1, min(rel, dur - 0.45))
        sid = f"{pid}_l{i}"
        html += (f'<div class="pe" style="left:{xl}px;top:{y}px;width:{w}px;height:{lh}px"><div id="{sid}" style="position:absolute;inset:0;filter:{E.SHADOW};transform:rotate({ROT[i]}deg)">'
                 f'<div style="position:absolute;inset:0;background:{COL[i]};clip-path:{E.torn(sid, w, lh, 10, 34)};background-image:radial-gradient(rgba(0,0,0,.14) 22%,transparent 24%);'
                 f'background-size:12px 12px"></div><div class="pp-txt" style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center;font-size:{fs}px">'
                 f'{E.esc(txt)}</div></div></div>')
        last = i == len(lines) - 1
        if last and len(lines) > 1:
            js += E.on2(f"#{sid}", f"opacity:0,scale:1.5,rotation:{ROT[i] - 8}", f"opacity:1,scale:1,rotation:{ROT[i]}", 0.12, t0 + rel, "power4.in")
            js += E.shake(t0 + rel + 0.12).replace('"#stage"', f'"#{pid}-shk"')
            cues.append({"t": t0 + rel + 0.1, "som": "thud", "ganho_db": -5})
        else:
            js += E.on2(f"#{sid}", f"opacity:0,scale:1.22,y:-34,rotation:{ROT[i] + 4}", f"opacity:1,scale:1,y:0,rotation:{ROT[i]}", 0.18, t0 + rel)
            cues.append({"t": t0 + rel, "som": "tape_rip" if i == 0 else "pop", "ganho_db": -3})
    cues.append({"t": t1 - 0.22, "som": "whoosh_curto"})
    html_s, js_s = K.scene(pid, html, js, t0, dur, "dir", "esq")
    return {"html": html_s, "css": "", "js": js_s, "cues": cues, "papel": True}


def check(wid: str, p: dict, t: float, ctx: dict) -> tuple[dict, list[dict]]:
    fs: list[dict] = []
    lines = p.get("lines")
    texts = {}
    if not isinstance(lines, list) or not 2 <= len(lines) <= 4:
        fs.append({"nivel": "ERRO", "codigo": "interludio_param", "t": t, "msg": f"{wid}: headline-stack exige `lines` com 2 a 4 frases"})
        return texts, fs
    for k, x in enumerate(lines):
        txt = x.get("text") if isinstance(x, dict) else x
        K.label_ok_len(fs, f"lines[{k}]", txt, 28, wid, t, required=True)
        texts[f"{wid}.lines[{k}]"] = str(txt or "")
    K.label_ok_len(fs, "kicker", p.get("kicker"), 20, wid, t)
    return texts, fs
