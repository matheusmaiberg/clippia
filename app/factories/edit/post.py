"""Texto do post (título/descrição/hashtags por plataforma) e checklist da campanha, gerado a partir do clip.json."""
from __future__ import annotations


def title_from(spec: dict) -> str:
    if spec.get("title"):
        return spec["title"]
    hook = " ".join(spec.get("hook", [])).strip()
    return hook[:1] + hook[1:].lower() if hook else spec.get("name", "clip")


def hashtags(spec: dict, recipe: dict, *, policy=None) -> str:
    """Precedência: hashtags validadas do SEO > `CampaignPolicy.hashtags_base` > `recipe.post.base_tags` da receita.

    Sem `policy`/`hashtags_base`, não herda outra campanha nem `spec.tags`; `base_tags` só vem da receita
    atual (ex.: `gaming/split-uefn` `fortnitecreative`,`uefn`) e nunca é `DoubleCoverage`.
    """
    post_cfg = recipe.get("post") or {}
    if spec.get("hashtags"):
        tags = list(spec["hashtags"])
    elif policy is not None and getattr(policy, "hashtags_base", ()):
        tags = list(policy.hashtags_base)
    else:
        tags = list(post_cfg.get("base_tags") or [])
    seen, out = set(), []
    for t in tags:
        t = str(t).strip().lstrip("#")
        if t and t.lower() not in seen and t.lower() != "doublecoverage":
            seen.add(t.lower()); out.append("#" + t)
    return " ".join(out)


def _fence(txt: str) -> str:
    return "```" + chr(10) + txt + chr(10) + "```"


def seo_block(spec: dict, *, policy=None) -> str:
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
        tag_list = list(policy.hashtags_base) if (policy is not None and getattr(policy, "hashtags_base", None)) else list(spec.get("hashtags") or [])
        L += ["Hashtags:", _fence(" ".join("#" + t.lstrip("#") for t in tag_list))]
    return chr(10).join(L) + chr(10) * 2


# Checklist vem de `CampaignPolicy.checklist` + `REGRAS.md` + hard rules da campanha;
# não há `LEGACY_CHECKLIST` global nem `#DoubleCoverage` injetado.
def make_md(spec: dict, recipe: dict, rname: str, final_dur: float, segments: list[tuple[float, float]], credits: list[str] | None = None,
            *, policy=None) -> str:
    title, tags = title_from(spec), hashtags(spec, recipe, policy=policy)
    first_tag = tags.split()[0] if tags.split() else ""
    srcs = ", ".join(f"{a:.1f}–{b:.1f} s" for a, b in segments)
    spd = recipe["speed"]
    cred = ("\n## Créditos de imagem (obrigatório pela licença: colar na descrição do post)\n" + "\n".join(f"- {x}" for x in credits) + "\n") if credits else ""
    cta = (f"\n## Comentário fixado (pergunta de opinião)\n```\n{spec['cta_question']}\n```\n" if spec.get("cta_question") else "")
    seo = seo_block(spec, policy=policy)
    checklist = "\n".join(policy.checklist) if policy is not None and getattr(policy, "checklist", ()) else ""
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
{checklist}
"""
