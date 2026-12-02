"""photo-collage: recorte em MEIO-TOM de um quadro do PRÓPRIO episódio numa moldura de papel com fita, sobre folha amarela rasgada, com etiqueta opcional.
A pessoa real só DESLIZA e ASSENTA (rotação <= 6°): nada de carimbo, quique, zoom, giro ou tremor na foto. O sprite é assado por motion/sprite.py
(interludes.prepare_assets) a partir de `t_src` (segundos de origem) ou de `photo_say` (frase literal; o quadro sai de quando ela é dita)."""
from __future__ import annotations

from .. import elements as E
from . import _papel as K

META = {"version": 1, "dur_s": [1.4, 2.5], "params": ["t_src", "photo_say", "crop", "ref", "label", "sub", "side", "rot"], "textos_de_tela": ["label", "sub"], "pessoa_real": True,
        "descricao": ("Foto em meio-tom (pontos de tinta) de um quadro do PRÓPRIO episódio, numa moldura de papel com duas fitas, sobre folha amarela rasgada; etiqueta com nome e cargo "
                      "embaixo da legenda. A foto só desliza e assenta. Use QUANDO o vídeo precisa dizer QUEM é a pessoa (apresentação do convidado, 'former champ') ou "
                      "dar um respiro visual de colagem num momento de emoção/orgulho dele; não use para ridicularizar ninguém."),
        "params_doc": {"photo_say": "frase LITERAL do roteiro dita pela pessoa da foto (o quadro sai desse instante) | ou t_src (segundos de origem, só à mão)",
                       "ref": "câmera/pessoa da campanha (ex.: briggs) para o recorte automático do rosto | ou crop [x0,y0,x1,y1] normalizado",
                       "label": "texto <= 24, opcional (nome)", "sub": "texto <= 30, opcional (cargo/fato)", "side": "esq|dir (de onde a foto desliza)", "rot": "graus, -6 a 6"}}

# fixture: DIFERENTE do C24 (lá: quadro aberto 1396,5 s); aqui um close sorrindo do convidado
PROOF = {"dur": 2.2, "params": {"t_src": 1200.0, "ref": "briggs", "crop": [0.36, 0.03, 0.82, 0.86], "label": "Former champ", "sub": "Heavyweight title holder", "side": "dir", "rot": 2},
         "at": [0.3, 0.75, 1.3, 2.0]}
FRAME = (170, 345, 910, 1105)                   # moldura (com a borda de papel)
BORDER = 22
PHOTO_ASPECT = (FRAME[2] - FRAME[0] - 2 * BORDER) / (FRAME[3] - FRAME[1] - 2 * BORDER)
DEFAULT_LOGO_BOXES = [[0.86, 0.80, 1.0, 1.0], [0.0, 0.80, 0.12, 1.0]]     # cantos de baixo do quadro, onde ficam os selos de canal/patrocinador
ANIM_KEYS = ("enter", "zoom", "scale", "spin", "shake", "bounce", "stamp", "flip", "morph", "face")


def build(pid: str, p: dict, t0: float, dur: float) -> dict:
    t1 = t0 + dur
    side = "dir" if p.get("side") == "dir" else "esq"
    rot = max(-6.0, min(6.0, float(p.get("rot", -2))))
    html, js = "", ""
    h, j = K.piece(pid, E.folha_rasgada, K.item(pid, "back", t0 + 0.04, t1, (110, 430, 975, 1150), params={"cor": "acento", "rot": 3 if side == "esq" else -3}))
    html, js = html + h, js + j
    x0, y0, x1, y1 = FRAME
    src = p.get("sprite_file", "")
    img = (f'<img src="{E.esc(src)}" style="position:absolute;left:{BORDER}px;top:{BORDER}px;width:{x1 - x0 - 2 * BORDER}px;height:{y1 - y0 - 2 * BORDER}px;object-fit:cover"/>' if src else
           f'<div style="position:absolute;left:{BORDER}px;top:{BORDER}px;right:{BORDER}px;bottom:{BORDER}px;background:{K.PAPER};'
           f'background-image:radial-gradient({K.INK} 30%,transparent 33%);background-size:14px 14px;opacity:.5"></div>')
    sid = f"{pid}_photo"
    html += (f'<div class="pe" style="left:{x0}px;top:{y0}px;width:{x1 - x0}px;height:{y1 - y0}px"><div id="{sid}_in" style="position:absolute;inset:0;background:{K.WHITE};'
             f'box-shadow:inset 0 0 0 2px rgba(0,0,0,.12);filter:drop-shadow(8px 10px 0 rgba(0,0,0,.34));transform:rotate({rot}deg)">{img}</div></div>')
    t_land = t0 + 0.12 + 0.34
    js += E.enter({"params": {"rot": rot}}, f"#{sid}_in", "slide_overshoot_" + side, t0 + 0.12)
    for k, (bx, rr) in enumerate((((x0 - 40, y0 - 34, x0 + 210, y0 + 34), -26), ((x1 - 210, y0 - 30, x1 + 40, y0 + 38), 22))):
        h, j = K.piece(pid, E.fita_adesiva, K.item(pid, f"tape{k}", t_land + 0.05 + 0.08 * k, t1, bx, params={"cor": "acento" if k else "kraft", "rot": rr}))
        html, js = html + h, js + j
    cues = [{"t": t0 + 0.04, "som": "tape_rip", "ganho_db": -3}, {"t": t0 + 0.12, "som": "paper_slide", "ganho_db": 2}, {"t": t_land + 0.05, "som": "tape_rip", "ganho_db": -4}]
    label, sub = str(p.get("label", "")).upper(), str(p.get("sub", "")).upper()
    if label or sub:
        txt = "|".join(s for s in (label, sub) if s)
        lw = int(min(900, max(len(label) * 27.5, len(sub) * 19.5) + 84))
        hh = 128 if label and sub else 84
        h, j = K.piece(pid, E.etiqueta_texto, K.item(pid, "lab", t_land + 0.1, t1, (100, 1500, 100 + lw, 1500 + hh), txt, {"cor": "papel", "rot": -1.5, "fita": True},
                                                      {"enter": "slide_overshoot_esq"}))
        html, js = html + h, js + j
        cues.append({"t": t_land + 0.1, "som": "whoosh_curto", "ganho_db": -4})
    cues.append({"t": t1 - 0.22, "som": "whoosh_curto"})
    html_s, js_s = K.scene(pid, html, js, t0, dur, "dir" if side == "esq" else "esq", "esq" if side == "esq" else "cima")
    return {"html": html_s, "css": "", "js": js_s, "cues": cues, "papel": True}


def check(wid: str, p: dict, t: float, ctx: dict) -> tuple[dict, list[dict]]:
    from .. import sprite
    fs: list[dict] = []
    if p.get("t_src") is None and not p.get("photo_say"):
        fs.append({"nivel": "ERRO", "codigo": "interludio_param", "t": t, "msg": f"{wid}: photo-collage exige `photo_say` (frase literal) ou `t_src` (segundos de origem)"})
    elif p.get("t_src") is not None and (isinstance(p["t_src"], bool) or not isinstance(p["t_src"], (int, float)) or p["t_src"] < 0):
        fs.append({"nivel": "ERRO", "codigo": "interludio_param", "t": t, "msg": f"{wid}: t_src deve ser segundos de origem >= 0"})
    if p.get("crop") is not None:
        for e in sprite.crop_findings(p["crop"], ctx.get("limits", {}).get("logo_boxes", DEFAULT_LOGO_BOXES)):
            fs.append({"nivel": "ERRO", "codigo": "foto_logo_no_crop" if "logo" in e else "interludio_param", "t": t, "msg": f"{wid}: {e}"})
    elif not p.get("ref"):
        fs.append({"nivel": "AVISO", "codigo": "foto_sem_crop", "t": t, "msg": f"{wid}: sem crop nem ref: recorte central padrão"})
    bad = [k for k in p if k in ANIM_KEYS and not (k == "enter" and p[k] in ("slide_esq", "slide_dir"))]
    try:
        rot_bad = abs(float(p.get("rot", 0))) > 6
    except (TypeError, ValueError):
        rot_bad = True
    if bad or rot_bad or p.get("side", "esq") not in ("esq", "dir"):
        fs.append({"nivel": "ERRO", "codigo": "pessoa_real_animada", "t": t, "msg": f"{wid}: pessoa real só desliza e assenta (side esq|dir, |rot| <= 6°); pedido: {bad or p.get('rot') or p.get('side')}"})
    K.label_ok_len(fs, "label", p.get("label"), 24, wid, t)
    K.label_ok_len(fs, "sub", p.get("sub"), 30, wid, t)
    K.label_ok_len(fs, "ref", p.get("ref"), 24, wid, t)
    return {}, fs
