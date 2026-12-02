"""quote-torn: citação LITERAL do clipe em folha branca rasgada (slap), presa por duas fitas, aspas amarelas grandes, palavras que aparecem no ritmo,
destaque de marca-texto opcional (`accent`) e a ficha de quem falou entrando pela direita; a placa sai deslizando. `quote_say` = a fala literal (o pré-voo confere)."""
from __future__ import annotations

from .. import elements as E
from . import _papel as K

META = {"version": 1, "dur_s": [1.4, 2.5], "params": ["quote", "quote_say", "who", "about", "accent"], "textos_de_tela": ["quote", "who", "about", "accent"],
        "descricao": ("Citação LITERAL em papel rasgado com fita, aspas grandes e a ficha de quem falou; as palavras aparecem no ritmo e um trecho pode ganhar marca-texto amarelo. "
                      "Use QUANDO alguém diz (ou repete o que ouviu) uma frase curta e forte que é o coração do momento (ex.: \"yo champ, it's not fair\"), "
                      "para o espectador LER e guardar a frase. Ancore no início da própria frase. `about` opcional rotula de quem/o quê se fala (ex.: ABOUT LENNOX LEWIS)."),
        "params_doc": {"quote": "texto <= 60 (a fala, igual a quote_say)", "quote_say": "fala LITERAL do roteiro (o código confere)",
                       "who": "texto <= 24 (QUEM DISSE, ex.: SHANNON BRIGGS)", "about": "opcional: texto <= 28 (SOBRE QUEM/O QUÊ, ex.: ABOUT LENNOX LEWIS) — rótulo no topo da folha, não é fala literal",
                       "accent": "opcional: palavra(s) da própria citação para o marca-texto"},
        "aliases": {"speaker": "who", "context": "about"}}   # compat: planos antigos usavam speaker/context

# fixture: DIFERENTE do C24 (lá: "yo champ, it's not fair")
PROOF = {"dur": 2.3, "params": {"quote": "Power is the last thing to go", "quote_say": "power is the last thing to go", "speaker": "The host", "accent": "last thing"},
         "at": [0.3, 0.8, 1.4, 2.05]}
TEXT_BOX = (150, 470, 935, 1010)
KW = 0.70                    # largura média de uma letra GeorgiaB maiúscula, em em


def layout(quote: str) -> tuple[int, list[str]]:
    x0, y0, x1, y1 = TEXT_BOX
    for fs in (124, 114, 104, 96, 88, 80, 72, 64, 58):
        lines = K.wrap_balanced(quote, fs, x1 - x0, KW)
        mx, mn = max(len(l) for l in lines), min(len(l) for l in lines)
        orphan = len(lines) > 1 and mn < 0.45 * mx                # palavra sozinha na última linha: desce a fonte
        if len(lines) * fs * 1.14 <= (y1 - y0) and mx * fs * KW <= (x1 - x0) + 4 and not orphan:
            return fs, lines
    return 54, K.wrap_balanced(quote, 54, x1 - x0, KW)


def build(pid: str, p: dict, t0: float, dur: float) -> dict:
    t1 = t0 + dur
    quote = str(p.get("quote", "")).upper().strip().strip('"“”')
    # aliases legados: speaker -> who, context -> about
    who = str(p.get("who") or p.get("speaker") or "").upper()
    about = str(p.get("about") or p.get("context") or "").upper()
    accent = str(p.get("accent", "")).upper().split()
    html, js = "", ""
    h, j = K.piece(pid, E.folha_rasgada, K.item(pid, "sheet", t0 + 0.05, t1, (70, 360, 1010, 1135), params={"cor": "papel", "rot": 1.2}))
    html, js = html + h, js + j
    for k, (bx, rr) in enumerate((((60, 330, 320, 400), -20), ((770, 335, 1030, 405), 16))):
        h, j = K.piece(pid, E.fita_adesiva, K.item(pid, f"tape{k}", t0 + 0.16 + 0.06 * k, t1, bx, params={"cor": "kraft" if k else "acento", "rot": rr}))
        html, js = html + h, js + j
    # aspas grandes
    html += (f'<div class="pe" style="left:95px;top:350px;width:220px;height:220px"><div id="{pid}_qm" style="font-family:GeorgiaB;font-size:300px;line-height:300px;color:{K.YEL};'
             f'-webkit-text-stroke:8px {K.INK};paint-order:stroke fill">&#8220;</div></div>')
    js += E.on2(f"#{pid}_qm", "opacity:0,scale:1.6,rotation:-12", "opacity:1,scale:1,rotation:-4", 0.14, t0 + 0.12, "power4.in")
    fs, lines = layout(quote)
    x0, y0, x1, y1 = TEXT_BOX
    words = [w for ln in lines for w in ln.split()]
    acc_idx = set()
    if accent:
        for i in range(len(words) - len(accent) + 1):
            if [w.strip(".,!?'\"") for w in words[i:i + len(accent)]] == [a.strip(".,!?'\"") for a in accent]:
                acc_idx = set(range(i, i + len(accent)))
                break
    body, wi = "", 0
    for ln in lines:
        spans = []
        for w in ln.split():
            if wi in acc_idx:
                spans.append(f'<span class="qw" style="position:relative;display:inline-block"><i id="{pid}_ab{wi}" style="position:absolute;left:-8px;right:-8px;top:18%;bottom:6%;'
                             f'background:{K.YEL};transform-origin:0% 50%"></i><span style="position:relative">{E.esc(w)}</span></span>')
            else:
                spans.append(f'<span class="qw" style="display:inline-block">{E.esc(w)}</span>')
            wi += 1
        body += f'<div style="white-space:nowrap">{" ".join(spans)}</div>'
    th = len(lines) * fs * 1.14
    bw = min(x1 - x0, max(len(l) for l in lines) * fs * KW + 10)
    html += (f'<div class="pe" id="{pid}_q" style="left:{x0 + ((x1 - x0) - bw) / 2 + 20:.0f}px;top:{y0 + ((y1 - y0) - th) / 2:.0f}px;width:{bw + 40:.0f}px;font-family:GeorgiaB;font-size:{fs}px;line-height:{fs * 1.14:.0f}px;'
             f'color:{K.INK};text-align:left">{body}</div>')
    w0, wspan = t0 + 0.26, min(0.85, 0.09 * len(words))
    js += f'tl.fromTo("#{pid}_q .qw",{{opacity:0,y:14}},{{opacity:1,y:0,duration:0.08,ease:"none",stagger:{wspan / max(len(words), 1):.3f}}},{K.q(w0):.4f});\n'
    cues = [{"t": t0, "som": "tape_rip", "ganho_db": -2}, {"t": t0 + 0.16, "som": "tape_rip", "ganho_db": -8}]
    if acc_idx:
        ta = w0 + wspan + 0.05
        js += "".join(f'tl.fromTo("#{pid}_ab{i}",{{scaleX:0}},{{scaleX:1,duration:0.16,ease:"power2.out"}},{K.q(ta + 0.05 * n):.4f});' for n, i in enumerate(sorted(acc_idx))) + "\n"
        cues.append({"t": ta, "som": "marker", "ganho_db": 0})
    if about:
        aw = int(min(760, len(about) * 23 + 110))
        ax = 960 - aw
        html += (f'<div class="pe" style="left:{ax}px;top:392px;width:{aw}px;height:62px"><div id="{pid}_ab" style="position:absolute;inset:0;background:{K.YEL};color:{K.INK};'
                 f'font-family:ArialBlack;font-size:30px;letter-spacing:2px;display:flex;align-items:center;justify-content:center;filter:{E.SHADOW};'
                 f'clip-path:{E.torn(pid + "ab", aw, 62, 5, 22)};transform:rotate(1.5deg)">{E.esc(about)}</div></div>')
        ta = t0 + 0.20
        js += E.on2(f"#{pid}_ab", "opacity:0,y:-26,rotation:-4", "opacity:1,y:0,rotation:1.5", 0.28, ta, "back.out(1.5)")
        cues.append({"t": ta, "som": "paper_slide", "ganho_db": -2})
    if who:
        sw = int(min(700, len(who) * 31 + 120))
        sx = 960 - sw
        html += (f'<div class="pe" style="left:{sx}px;top:1035px;width:{sw}px;height:82px"><div id="{pid}_sp" style="position:absolute;inset:0;background:{K.INK};color:{K.YEL};'
                 f'font-family:ArialBlack;font-size:40px;letter-spacing:2px;display:flex;align-items:center;justify-content:center;filter:{E.SHADOW};'
                 f'clip-path:{E.torn(pid + "sp", sw, 82, 5, 30)};transform:rotate(-1.5deg)">&#8212; {E.esc(who)}</div></div>')
        ts = min(w0 + wspan + 0.12, t1 - 0.6)
        js += E.on2(f"#{pid}_sp", "opacity:1,x:760,rotation:2", "x:0,rotation:-1.5", 0.3, ts, "back.out(1.6)")
        cues.append({"t": ts, "som": "whoosh_curto", "ganho_db": -4})
    cues.append({"t": t1 - 0.22, "som": "paper_slide", "ganho_db": 0})
    html_s, js_s = K.scene(pid, html, js, t0, dur, "baixo", "esq")
    return {"html": html_s, "css": "", "js": js_s, "cues": cues, "papel": True}


def check(wid: str, p: dict, t: float, ctx: dict) -> tuple[dict, list[dict]]:
    fs: list[dict] = []
    norm = ctx["norm"]
    K.label_ok_len(fs, "quote", p.get("quote"), 60, wid, t, required=True)
    K.label_ok_len(fs, "who", p.get("who") or p.get("speaker"), 24, wid, t)
    K.label_ok_len(fs, "about", p.get("about") or p.get("context"), 28, wid, t)
    qs = p.get("quote_say")
    if not qs:
        fs.append({"nivel": "ERRO", "codigo": "quote_sem_fala", "t": t, "msg": f"{wid}: quote-torn exige `quote_say` (a fala literal do clipe)"})
    elif norm(qs) not in norm(ctx["played"]) or norm(str(p.get("quote", ""))) != norm(qs):
        fs.append({"nivel": "ERRO", "codigo": "quote_nao_literal", "t": t, "msg": f"{wid}: citação «{p.get('quote', '')}» não é fala literal do clipe (quote_say «{qs}»)"})
    acc = str(p.get("accent", "")).strip()
    if acc and norm(acc) not in norm(str(p.get("quote", ""))):
        fs.append({"nivel": "ERRO", "codigo": "interludio_param", "t": t, "msg": f"{wid}: accent «{acc}» não está dentro da citação"})
    return {}, fs
