"""speech-bubbles: balões desenhados à mão (nuvem com rabinho, contorno que se desenha, texto que digita, tremido 'boil'), adaptados do bloco `hw-text-cloud` do registry.
Sem figuras humanas: o primeiro balão repete a fala LITERAL do clipe; os demais são só pontuação."""
from __future__ import annotations

from ._common import PACK, js_str, plate, transitions

META = {"version": 1, "dur_s": [1.5, 2.6], "params": ["bubbles", "tag"], "textos_de_tela": ["bubbles[].text", "tag"],
        "descricao": "Três balões de fala escritos à mão entram em sequência (citação literal + '!!' + '?!') e uma etiqueta; sem rostos nem figuras",
        "params_doc": {"bubbles": 'lista [{"text":"FALA LITERAL","quote_say":"fala literal"},{"text":"!!"},{"text":"?!"}] (primeiro balão = fala literal do clipe)', "tag": "texto <= 14"}}

# posição/tamanho de cada balão na tela 1080x1920 (x, y, w, h, fonte, lado do rabinho); longe da marca d'água (topo-esquerdo) e da legenda (y 1180-1460)
SLOTS = [(110, 330, 860, 470, 104, "bottom-left"), (590, 800, 330, 200, 120, "bottom-right"), (110, 820, 330, 200, 120, "bottom-left")]
CLOUD_JS = """
function hash(n,s){var x=Math.sin(n*127.1+(s||1)*311.7)*43758.5453;return (x-Math.floor(x))*2-1}
function cloud(W,H,tip,seed){var cx=W/2,cy=H/2-14,rx=W/2-12,ry=H/2-34,N=16,pts=[];
for(var i=0;i<N;i++){var a=i/N*Math.PI*2,wr=1+hash(i*11+3,seed)*.06;pts.push([cx+Math.cos(a)*rx*wr,cy+Math.sin(a)*ry*wr])}
var mx=(pts[0][0]+pts[N-1][0])/2,my=(pts[0][1]+pts[N-1][1])/2,d="M"+mx.toFixed(1)+" "+my.toFixed(1);
for(var j=0;j<N;j++){var p=pts[j],q=pts[(j+1)%N];d+=" Q"+p[0].toFixed(1)+" "+p[1].toFixed(1)+" "+((p[0]+q[0])/2).toFixed(1)+" "+((p[1]+q[1])/2).toFixed(1)}
d+="Z";var left=tip!=="bottom-right",bx=cx+(left?-rx*.45:rx*.45),by=cy+ry*.92,len=90,tx=bx+(left?-len*.5:len*.5),ty=by+len;
d+=" M "+(bx-26).toFixed(1)+" "+(by-6).toFixed(1)+" Q "+(bx-8+hash(31,seed)*6).toFixed(1)+" "+((by+ty)/2).toFixed(1)+" "+tx.toFixed(1)+" "+ty.toFixed(1)+" Q "+(bx+18).toFixed(1)+" "+((by+ty)/2).toFixed(1)+" "+(bx+30).toFixed(1)+" "+(by-2).toFixed(1);return d}
"""


# fixture do `interlude-proof`: parâmetros DIFERENTES dos do C14 (prova que o tipo não ficou preso ao clipe)
PROOF = {"dur": 1.85, "params": {"bubbles": [{"text": "NO WAY"}, {"text": "!!"}, {"text": "?!"}], "tag": "Two voices"}, "at": [0.9, 1.6]}


def build(pid: str, p: dict, t0: float, dur: float) -> dict:
    bubbles, tag = p["bubbles"][:3], p.get("tag", "")
    html, js = "", ""
    for i, b in enumerate(bubbles):
        x, y, w, h, fs, tip = SLOTS[i]
        html += (f'<div class="abs bub" id="{pid}-b{i}" style="left:{x}px;top:{y}px;width:{w}px;height:{h + 100}px"><svg id="{pid}-s{i}" viewBox="0 0 {w} {h + 100}" style="position:absolute;inset:0;width:100%;height:100%;overflow:visible">'
                 f'<path id="{pid}-f{i}" fill="{PACK["papel"]}" opacity="0"/><path id="{pid}-k{i}" fill="none" stroke="{PACK["tinta"]}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/></svg>'
                 f'<div class="btxt" id="{pid}-t{i}" style="left:{w * .12:.0f}px;top:{h * .1:.0f}px;width:{w * .76:.0f}px;height:{h * .62:.0f}px;font-size:{fs}px"></div></div>')
        js += f'bubble({i},{w},{h},{js_str(tip)},{js_str(b["text"].upper())},{t0 + 0.30 + i * 0.4:.4f},{i + 6});'
    if tag:
        html += f'<div class="abs" id="{pid}-tag" style="left:0;top:1085px;width:1080px;text-align:center"><span class="tag">{tag.upper()}</span></div>'
        js += f'tl.fromTo("#{pid}-tag",{{scale:1.6,opacity:0,rotation:6,transformOrigin:"50% 50%"}},{{scale:1,opacity:1,rotation:-3,duration:.16,ease:"power4.in"}},{t0 + 1.3:.4f});'
    inner = f'<div class="grain"></div>{html}'
    css = (f"@font-face{{font-family:'Caveat';src:url('assets/fonts/Caveat-700-latin.woff2') format('woff2');font-weight:700}}"
           f".btxt{{position:absolute;display:flex;align-items:center;justify-content:center;text-align:center;font-family:'Caveat',cursive;font-weight:700;color:{PACK['tinta']};line-height:1.0}}"
           ".btxt .ch{opacity:0}"
           f".tag{{display:inline-block;background:{PACK['tinta']};color:{PACK['acento']};font:900 52px '{PACK['rotulo']}';letter-spacing:.14em;padding:14px 30px}}")
    fn = (CLOUD_JS + f'''
function bubble(i,W,H,tip,text,at,seed){{
 var d=cloud(W,H,tip,seed),f=document.getElementById("{pid}-f"+i),k=document.getElementById("{pid}-k"+i),len=0;
 f.setAttribute("d",d);k.setAttribute("d",d);len=k.getTotalLength();gsap.set(k,{{strokeDasharray:len,strokeDashoffset:len}});
 var box=document.getElementById("{pid}-t"+i),inner=document.createElement("div");
 Array.from(text).forEach(function(c){{var s=document.createElement("span");s.className="ch";s.textContent=c;inner.appendChild(s)}});box.appendChild(inner);
 tl.to(k,{{strokeDashoffset:0,duration:.34,ease:"power2.inOut"}},at);tl.to(f,{{opacity:.96,duration:.2,ease:"power2.out"}},at+.18);
 tl.to(box.querySelectorAll(".ch"),{{opacity:1,duration:.01,stagger:Math.min(.04,.5/text.length)}},at+.22);
 tl.fromTo("#{pid}-b"+i,{{scale:.8,transformOrigin:"50% 80%"}},{{scale:1,duration:.3,ease:"back.out(2)"}},at);
}}
''')
    return {"html": plate(pid, PACK["acento"].replace("#ffd400", "#c9a23a"), inner, t0, dur), "css": css, "fn": fn,
            "js": transitions(pid, t0, dur, "esq", "cima") + js,
            "cues": [{"t": t0, "som": "tape_rip", "ganho_db": -4}] + [{"t": t0 + 0.30 + i * 0.4, "som": "pop"} for i in range(len(bubbles))] + ([{"t": t0 + 1.3, "som": "thud", "ganho_db": -6}] if tag else [])}
