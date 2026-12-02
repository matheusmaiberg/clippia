"""Recorta o fundo de imagens (rembg, local, CPU) e salva PNG com transparência, cortado na caixa do objeto.

Modelos rembg úteis: u2net (padrão, ~170 MB), isnet-general-use (mais fino), u2net_human_seg (pessoas).
Nunca altera a imagem original; o PNG sai em --out com o mesmo nome. Também grava <out>/_preview/ com o recorte sobre verde
para conferência visual. rembg é importado só dentro de `cut_one`/`run` (a suíte não exige o modelo).
"""
from __future__ import annotations

import time
from pathlib import Path

ALPHA_MIN = 16               # alfa acima disso conta como objeto na caixa de recorte
PREVIEW_BG = (0, 200, 60, 255)


def crop_box(alpha) -> tuple[int, int, int, int] | None:
    """Caixa (l, t, r, b) do objeto: pixels com alfa > ALPHA_MIN. None se a imagem ficou toda transparente."""
    return alpha.point(lambda v: 255 if v > ALPHA_MIN else 0).getbbox()


def output_paths(src: Path, out: Path) -> tuple[Path, Path]:
    """(png recortado, preview jpg): mesmo nome-base da imagem de origem."""
    return Path(out) / (Path(src).stem + ".png"), Path(out) / "_preview" / (Path(src).stem + ".jpg")


def cut_one(im, session, soft: bool = False):
    """Imagem RGB -> RGBA recortada na caixa do objeto (a própria imagem, se nada foi detectado)."""
    from rembg import remove
    cut = remove(im, session=session, alpha_matting=soft)
    box = crop_box(cut.getchannel("A"))
    return cut.crop(box) if box else cut


def run(imgs: list[str], out: str, model: str = "u2net", soft: bool = False) -> list[Path]:
    from PIL import Image
    from rembg import new_session
    out_p = Path(out)
    (out_p / "_preview").mkdir(parents=True, exist_ok=True)
    sess = new_session(model)
    done = []
    for p in map(Path, imgs):
        t0 = time.perf_counter()
        im = Image.open(p).convert("RGB")
        cut = cut_one(im, sess, soft)
        dest, prev = output_paths(p, out_p)
        cut.save(dest)
        bg = Image.new("RGBA", cut.size, PREVIEW_BG)
        bg.alpha_composite(cut)
        bg.convert("RGB").save(prev, quality=88)
        print(f"{p.name}: {im.size} -> {cut.size} em {time.perf_counter() - t0:.1f}s ({model})", flush=True)
        done.append(dest)
    return done
