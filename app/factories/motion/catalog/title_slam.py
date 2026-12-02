"""title-slam: nome grande com franja prisma (do bloco `yt-prism-title` do registry), etiqueta de cargo e carimbo que cai. 100% texto em código; nenhuma pessoa desenhada."""
from __future__ import annotations

from ._common import PACK, js_str, plate, transitions

META = {"version": 1, "dur_s": [1.6, 2.6], "params": ["name", "sub", "stamp"], "textos_de_tela": ["name", "sub", "stamp"],
        "descricao": "Nome do convidado em letras grandes com franja vermelho/azul, etiqueta de cargo e carimbo (resolve 'quem é ele' em ~2 s). Só para apresentar uma pessoa/fato-chave.",
        "params_doc": {"name": "texto <= 22 (nome)", "sub": "texto <= 28 (cargo)", "stamp": "texto <= 18 (carimbo)"}}


# fixture do `interlude-proof`: parâmetros DIFERENTES dos do C14 (prova que o tipo não ficou preso ao clipe)
PROOF = {"dur": 2.07, "params": {"name": "Joe Frazier", "sub": "Olympic champion", "stamp": "Fight night"}, "at": [0.6, 1.5]}


def build(pid: str, p: dict, t0: float, dur: float) -> dict:
    name, sub, stamp = p["name"].upper(), p["sub"].upper(), p["stamp"].upper()
    words = name.split()
    lines = "".join(f'<div class="ln tl-line" data-layout-allow-overlap data-layout-allow-safe-zone style="font-size:{min(200, int(900 / (0.8 * len(w))))}px">'
                    f'<span class="pr r">{w}</span><span class="pr b">{w}</span><span class="pm">{w}</span></div>' for w in words)
    inner = (f'<div class="grain"></div><div class="abs" id="{pid}-tape" style="left:70px;top:430px;width:300px;height:56px;background:{PACK["acento"]};transform:rotate(-4deg)"></div>'
             f'<div class="abs tl-block" id="{pid}-name" style="left:0;top:520px;width:1080px;text-align:center">{lines}</div>'
             f'<div class="abs" id="{pid}-sub" style="left:0;top:930px;width:1080px;text-align:center"><span class="chip">{sub}</span></div>'
             f'<div class="abs" id="{pid}-stamp" style="left:0;top:1050px;width:1080px;text-align:center"><span class="stamp">{stamp}</span></div>')
    css = (f".tl-line{{font-family:'{PACK['titulo']}';line-height:1.02;letter-spacing:-.01em;position:relative}}"
           ".tl-line .pm{position:relative;color:#fff}.tl-line .pr{position:absolute;left:0;right:0;top:0;text-align:center}"
           f".tl-line .r{{color:{PACK['alerta']}}}.tl-line .b{{color:{PACK['azul']}}}"
           f".chip{{display:inline-block;background:{PACK['tinta']};color:{PACK['acento']};font:900 46px '{PACK['rotulo']}';letter-spacing:.12em;padding:14px 28px}}"
           f".stamp{{display:inline-block;border:10px solid {PACK['alerta']};color:{PACK['alerta']};font:400 78px '{PACK['titulo']}';padding:8px 26px;background:rgba(244,242,236,.92);letter-spacing:.04em}}")
    k = lambda x: f"{t0 + x:.4f}"            # noqa: E731
    js = (transitions(pid, t0, dur, "baixo", "esq") +
          f'gsap.set("#{pid}-name .pr.r",{{x:-34,opacity:.5}});gsap.set("#{pid}-name .pr.b",{{x:34,opacity:.5}});'
          f'tl.fromTo("#{pid}-name",{{scale:1.5,opacity:0,transformOrigin:"50% 50%"}},{{scale:1,opacity:1,duration:.26,ease:"back.out(1.6)"}},{k(0.18)});'
          f'tl.to("#{pid}-name .pr.r",{{x:-8,opacity:.9,duration:.5,ease:"power2.out"}},{k(0.18)});tl.to("#{pid}-name .pr.b",{{x:8,opacity:.9,duration:.5,ease:"power2.out"}},{k(0.18)});'
          f'tl.fromTo("#{pid}-tape",{{scaleX:0,transformOrigin:"0% 50%"}},{{scaleX:1,duration:.2,ease:"power2.out"}},{k(0.1)});'
          f'tl.fromTo("#{pid}-sub",{{y:40,opacity:0}},{{y:0,opacity:1,duration:.25,ease:"power2.out"}},{k(0.5)});'
          f'tl.fromTo("#{pid}-stamp .stamp",{{scale:2.2,opacity:0,rotation:-14,transformOrigin:"50% 50%"}},{{scale:1,opacity:1,rotation:-6,duration:.14,ease:"power4.in"}},{k(1.0)});'
          f'tl.to("#{pid}-p",{{x:6,duration:.04,yoyo:true,repeat:3,ease:"none"}},{k(1.14)});')
    return {"html": plate(pid, "#9c7a4f", inner, t0, dur), "css": css, "js": js,
            "cues": [{"t": t0 + 0.0, "som": "tape_rip"}, {"t": t0 + 1.12, "som": "thud", "ganho_db": -4}, {"t": t0 + dur - 0.22, "som": "whoosh_curto"}]}

