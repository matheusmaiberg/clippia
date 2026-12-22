#!/usr/bin/env python3
"""Gera thumb 9:16 (1080x1920) sobre um template limpo, com safe zone fixa.

Uso (a partir da raiz do repo):
  python .claude/skills/clipper/concat/scripts/gerar_thumb.py \
      --modelo <template.jpg> --linhas "JAKE MANIFESTED|HIS BROKEN JAW?!" \
      --subtitle "HE MANIFESTED IT" --out thumb.jpg

Safe zone (spec 9:16):
  - headline: topo em 15% da altura, base ate 35%
  - subtitle: topo em 37%, base ate 43% (nunca abaixo de 45%)
  - horizontal: textos centrados dentro de X 10%..90% (108..972px)
  - sem texto no topo 13% nem abaixo de 45%
"""
import argparse

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
IMPACT = r"C:\Windows\Fonts\impact.ttf"
X_MIN, X_MAX = int(W * 0.10), int(W * 0.90)
HEAD_TOP = int(H * 0.15)
SUB_TOP = int(H * 0.37)

def _bbox(draw, text, font, stroke=0):
    return draw.textbbox((0, 0), text, font=font, stroke_width=stroke)

def _fit(draw, lines, max_w, max_size, stroke):
    size = max_size
    while size > 10:
        f = ImageFont.truetype(IMPACT, size)
        if all(_bbox(draw, t, f, stroke)[2] - _bbox(draw, t, f, stroke)[0] <= max_w for t in lines):
            return f, size
        size -= 2
    return ImageFont.truetype(IMPACT, 10), 10

def _draw_line(d, text, font, stroke, glyph_top):
    bb = _bbox(d, text, font, stroke)
    width = bb[2] - bb[0]
    x = (W - width) / 2 - bb[0]
    y = glyph_top - bb[1]
    d.text((x, y), text, font=font, fill=(255, 255, 255),
           stroke_width=stroke, stroke_fill=(0, 0, 0))
    return glyph_top + (bb[3] - bb[1])

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--modelo", required=True, help="template limpo 9:16 (sem texto)")
    ap.add_argument("--linhas", required=True,
                    help="headline separada por | (ex.: 'JAKE MANIFESTED|HIS BROKEN JAW?!')")
    ap.add_argument("--subtitle", default="", help="frase curta abaixo da headline (opcional)")
    ap.add_argument("--out", required=True, help="arquivo de saida (.jpg)")
    args = ap.parse_args()

    linhas = [s.strip().upper() for s in args.linhas.split("|") if s.strip()]
    if not linhas:
        ap.error("--linhas vazio")

    img = Image.open(args.modelo).convert("RGB").resize((W, H), Image.LANCZOS)
    d = ImageDraw.Draw(img)

    font, size = _fit(d, linhas, X_MAX - X_MIN, 210, stroke=15)
    passo = int(size * 1.18)
    topo = HEAD_TOP
    for linha in linhas:
        _draw_line(d, linha, font, 15, topo)
        topo += passo

    if args.subtitle.strip():
        sub = args.subtitle.strip().upper()
        sub_font, _ = _fit(d, [sub], 560, 95, stroke=8)
        _draw_line(d, sub, sub_font, 8, SUB_TOP)

    img.save(args.out, quality=92)
    print(f"OK {args.out} {img.size} headline_font={size}")

if __name__ == "__main__":
    main()
