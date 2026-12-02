"""Texto do post (título/descrição/hashtags por plataforma) e checklist da campanha, gerado a partir do clip.json."""
from __future__ import annotations


def title_from(spec: dict) -> str:
    if spec.get("title"):
        return spec["title"]
    hook = " ".join(spec.get("hook", [])).strip()
    return hook[:1] + hook[1:].lower() if hook else spec.get("name", "clip")


def hashtags(spec: dict, recipe: dict) -> str:
    tags = (list(spec["hashtags"]) if spec.get("hashtags") else list(recipe["post"]["base_tags"]) + [t for t in spec.get("tags", []) if t])   # SEO v2: hashtags já vêm validadas POR campanha
    seen, out = set(), []
    for t in tags:
        t = t.strip().lstrip("#")
        if t and t.lower() not in seen:
            seen.add(t.lower()); out.append("#" + t)
    return " ".join(out)


def _fence(txt: str) -> str:
    return "```" + chr(10) + txt + chr(10) + "```"


def seo_block(spec: dict) -> str:
    """Pacote SEO (creator v2) em BLOCOS DE CÓDIGO: título, legenda curta, descrição do YouTube, tags (<= 500 caracteres) e hashtags. '' se o clipe é antigo (sem os campos)."""
    if not (spec.get("description_yt") or spec.get("caption_short") or spec.get("keywords")):
        return ""
    L = ["## Pacote de postagem (SEO)", "Título:", _fence(title_from(spec))]
    if spec.get("titles_alt"):
        L += ["Opções de título (palavra-chave no começo):", _fence(chr(10).join(spec["titles_alt"]))]
    if spec.get("caption_short"):
        L += ["Legenda curta (TikTok / Reels / Shorts):", _fence(spec["caption_short"])]
    if spec.get("description_yt"):
        L += [f"Descrição do YouTube ({len(spec['description_yt'])} caracteres; os primeiros ~150 aparecem na busca):", _fence(spec["description_yt"])]
    if spec.get("keywords"):
        csv = ", ".join(spec["keywords"])
        while len(csv) > 500 and ", " in csv:                      # campo de tags do YouTube: 500 caracteres
            csv = csv.rsplit(", ", 1)[0]
        L += [f"Tags do YouTube ({len(csv)}/500 caracteres):", _fence(csv)]
    if spec.get("hashtags"):
        L += ["Hashtags:", _fence(" ".join("#" + t.lstrip("#") for t in spec["hashtags"]))]
    return chr(10).join(L) + chr(10) * 2


def make_md(spec: dict, recipe: dict, rname: str, final_dur: float, segments: list[tuple[float, float]], credits: list[str] | None = None) -> str:
    title, tags = title_from(spec), hashtags(spec, recipe)
    first_tag = tags.split()[0]
    srcs = ", ".join(f"{a:.1f}–{b:.1f} s" for a, b in segments)
    spd = recipe["speed"]
    cred = ("\n## Créditos de imagem (obrigatório pela licença: colar na descrição do post)\n" + "\n".join(f"- {x}" for x in credits) + "\n") if credits else ""
    cta = (f"\n## Comentário fixado (pergunta de opinião)\n```\n{spec['cta_question']}\n```\n" if spec.get("cta_question") else "")
    seo = seo_block(spec)
    yt_desc = spec.get("description_yt") or f"{title}{chr(10)}{chr(10)}{tags}"
    short = spec.get("caption_short") or f"{title} {tags}"
    reels = spec.get("caption_short") or f"{title}{chr(10)}{chr(10)}{tags}"
    return f"""# {spec.get('id', '')} {spec.get('nome', spec.get('slug', ''))} · receita `{rname}`

Clipe: `{rname}.mp4` · {final_dur:.1f} s{f" (x{spd:g} de velocidade)" if spd != 1 else ""} · 1080x1920 · trechos da origem: {srcs}

{seo}## YouTube Shorts
Título ({len(title) + 1 + len(first_tag)}/{recipe['post']['title_max']}):
```
{title} {first_tag}
```
Descrição:
```
{yt_desc}
```

## TikTok
```
{short}
```

## Instagram Reels
```
{reels}
```

## X
```
{title} {tags}
```

{cta}{cred}
## Antes de postar (REGRAS.md)
- [ ] Marca d'água do podcast visível (TikTok, Shorts, Reels); só o logo do Double Coverage
- [ ] Texto e legendas em inglês, nada em japonês
- [ ] Sem imagem negativa do convidado ou do podcast; sem IA gerando vídeo, imagem ou voz
- [ ] `#DoubleCoverage` na legenda do post
- [ ] Postado em: ____ · link enviado ao Content Rewards até 30 min depois: ____
"""
