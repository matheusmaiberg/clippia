"""Texto do post (título/descrição/hashtags por plataforma) e checklist da campanha, gerado a partir do clip.json.

Duas camadas no mesmo módulo, por enquanto:
- legado: `make_md` e auxiliares (ainda com chamador no render e no swarm; saem na F8 do PRD post-json);
- contrato `post/1` (docs/prds/post-json): `seed`, `validate`, `render_md`, `efetivo`, `stale` e hashes. Funções PURAS (sem I/O,
  sem relógio: `agora` entra por parâmetro) e, na F1, sem chamador de produção. O I/O mora em `post_io.py` (F3).
"""
from __future__ import annotations

import copy
import re
import unicodedata

from core import compliance
from core.hashing import sha1_json, sha1_text

from . import seo, validar


def title_from(spec: dict) -> str:
    if spec.get("title"):
        return spec["title"]
    hook = " ".join(spec.get("hook", [])).strip()
    return hook[:1] + hook[1:].lower() if hook else spec.get("name", "clip")


def hashtags(spec: dict, recipe: dict, *, policy=None) -> str:
    """Precedência: hashtags validadas do SEO > `CampaignPolicy.hashtags_base` > `recipe.post.base_tags` da receita.

    Sem `policy`/`hashtags_base`, não herda outra campanha nem `spec.tags`; `base_tags` só vem da receita
    atual (ex.: `gaming/gameplay` `fortnitecreative`,`uefn`) e nunca é `DoubleCoverage`.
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
def make_md(spec: dict, recipe: dict, rname: str = "", final_dur: float = 0.0, segments: list[tuple[float, float]] | None = None, credits: list[str] | None = None,
            *, policy=None) -> str:
    """`post.md` = SÓ o pacote SEO (`seo_block`): título (±alt), legenda curta, descrição do
    YouTube, tags e hashtags — sem as seções repetidas por plataforma (YouTube/TikTok/Reels/X),
    sem o cabeçalho técnico (receita/duração/trechos), sem CTA solto e sem checklist.
    (`rname`/`final_dur`/`segments` seguem na assinatura por compatibilidade com os chamadores.)

    Spec antigo, sem nenhum campo SEO (`seo_block` == ""): fallback título+hashtags, como o
    `make_md` legado montava legenda/descrição — o arquivo nunca nasce vazio.
    Créditos de imagem ficam no fim quando há (obrigatório pela licença).
    """
    seo_txt = seo_block(spec, policy=policy)
    if not seo_txt:
        title, tag_str = title_from(spec), hashtags(spec, recipe, policy=policy)
        tag_list = [t.lstrip("#") for t in tag_str.split()]
        fallback = {**spec,
                    "caption_short": f"{title} {tag_str}".strip(),
                    "description_yt": f"{title}\n\n{tag_str}".strip() if tag_str else title,
                    "keywords": list(spec.get("keywords") or tag_list),
                    "hashtags": tag_list}
        seo_txt = seo_block(fallback, policy=policy)
    cred = ("## Créditos de imagem (obrigatório pela licença: colar na descrição do post)\n"
            + "\n".join(f"- {x}" for x in credits) + "\n") if credits else ""
    return seo_txt + cred


# ======================================================================= contrato post/1 (PRD post-json §7)

# Tabela única dos limites (§7.2/§7.7). Plataforma = [H] até conferir a fonte externa (R8); `casa_*` espelha swarm/agentes/seo.py:12-14.
LIMITES = {
    "yt_titulo": 100, "yt_descricao": 5000, "yt_tags": 500,
    "ig_legenda": 2200, "ig_hashtags": 30,
    "tiktok_legenda": 2200,                    # Q9: conservador
    "x_texto": 280, "x_url": 23, "x_peso2_acima": 0x10FF,    # [H] peso do X: URL = 23; code point > U+10FF = 2 (emoji, CJK); o resto = 1
    "cta": 90,
    "casa_legenda": 150, "casa_descricao": (300, 2000), "casa_hashtags": (3, 5),
    "stale_trecho_s": 0.25,                    # extremo de trecho que se move mais que isso acusa AVISO; menos é ruído de snap
}

# Projeção de texto do clip.json: o que decide stale (§7.2/§7.5). Os trechos (`segments`) ficam FORA do hash: vão em `base.trechos`
# (comparados com tolerância), para ruído de snap não acusar.
TEXTO_KEYS = ("title", "titles_alt", "hook", "cta_question", "caption_short", "description_yt", "keywords", "hashtags", "tags", "broll", "triggers")
_HASHTAG = re.compile(r"[A-Za-z0-9]{2,30}")
_HASH_TOKEN = re.compile(r"(?<![\w/&])#\w+")                 # #tag de verdade: não conta o # de URL (x.com/#a), de "C#" nem de "&#39;"
_URL = re.compile(r"https?://\S+")
_HEADER = re.compile(r"<!-- GERADO de _fontes/post\.yaml \(post/1\) · json_sha1=([0-9a-f]{40}) · corpo_sha1=([0-9a-f]{40}) · ")


def trechos(spec: dict) -> list[list[float]]:
    """Trechos de origem [[ini, fim], ...] arredondados a 0,01 s (vão em `base.trechos`)."""
    return [[round(float(a), 2), round(float(b), 2)] for a, b in (spec.get("segments") or [])]


def texto_sha1(spec: dict) -> str:
    """sha1 da projeção de texto do clip.json (TEXTO_KEYS presentes; sem `segments`)."""
    return sha1_json({k: spec[k] for k in TEXTO_KEYS if k in spec})


def campos_sha1(spec: dict) -> dict[str, str]:
    """{campo: sha1_json(valor)[:12]} por campo de TEXTO_KEYS presente: permite dizer QUAIS campos mudaram sem guardar o texto."""
    return {k: sha1_json(spec[k])[:12] for k in TEXTO_KEYS if k in spec}


def x_peso(txt: str) -> int:
    """Peso do X [H]: cada URL conta 23; code point acima de U+10FF conta 2; o resto 1. `LIMITES` é a fonte dos números."""
    urls = _URL.findall(txt)
    resto = _URL.sub("", txt)
    return LIMITES["x_url"] * len(urls) + sum(2 if ord(c) > LIMITES["x_peso2_acima"] else 1 for c in resto)


def tags_len(tags) -> int:
    """Tamanho do campo de tags do YouTube: tags unidas por ", " e +2 (aspas) por tag com espaço."""
    return len(", ".join(tags)) + 2 * sum(" " in t for t in tags)


def conteudo_sha1(post: dict) -> str:
    """sha1 dos campos de conteúdo (tudo menos `origem` e `base`); detecta edição manual do JSON."""
    return sha1_json({k: v for k, v in post.items() if k not in ("origem", "base")})


def efetivo(post: dict, plataforma: str) -> dict:
    """Valor efetivo por plataforma (override ou texto base). Mesma função para o `post.md`, a validação e o cliente Postiz."""
    pl = post.get("plataformas") or {}
    if plataforma == "youtube":
        yt = pl.get("youtube") or {}
        return {"titulo": yt.get("titulo") or post["titulo"], "descricao": yt.get("descricao") or post["descricao_yt"],
                "tags": yt.get("tags") or post["tags_yt"], "visibilidade": yt.get("visibilidade") or "private"}
    if plataforma in ("instagram", "tiktok", "facebook"):
        return {"legenda": (pl.get(plataforma) or {}).get("legenda") or post["legenda_curta"]}
    if plataforma == "x":
        return {"texto": (pl.get("x") or {}).get("texto") or post["legenda_curta"]}
    raise ValueError(f"plataforma desconhecida: {plataforma!r}")


# ------------------------------------------------------------------ semente determinística (§7.6)
def _slug_campanha(valor) -> str:
    """`campanha` do post/1 casa `^[a-z0-9-]+$`: nome cru de pasta/policy com `_`/espaço vira slug (nunca bloqueia a semente)."""
    slug = re.sub(r"[^a-z0-9-]+", "-", str(valor or "").lower()).strip("-")
    return slug or "sem-campanha"


def _dedup_hashtags(tags) -> list[str]:
    seen, out = set(), []
    for t in tags:
        t = str(t).strip().lstrip("#")
        if _HASHTAG.fullmatch(t) and t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return out[:30]


def _tags_yt(raw) -> list[str]:
    out = [str(k).strip()[:100] for k in raw if str(k).strip()][:30]
    while tags_len(out) > LIMITES["yt_tags"] and out:
        out.pop()
    return out


def _com_creditos(desc: str, creditos: list[dict]) -> str:
    """Garante cada `creditos[].texto` na descrição: linha `Credits:` antes da linha final de hashtags (se houver), senão no fim."""
    faltam = [c["texto"] for c in creditos if c["texto"] not in desc]
    if not faltam:
        return desc
    linha = "Credits: " + "; ".join(faltam)
    linhas = desc.rstrip("\n").split("\n")
    ultima = linhas[-1]
    if ultima.strip() and all(w.startswith("#") for w in ultima.split()):
        corpo = "\n".join(linhas[:-1]).rstrip("\n")
        return (corpo + "\n\n" if corpo else "") + linha + "\n\n" + ultima
    return desc.rstrip("\n") + "\n\n" + linha


def _plataformas_com_caption(spec: dict, policy) -> dict:
    """`plataformas` do post/1 com a legenda POR PLATAFORMA do molde da campanha.

    Precedência: (1) `caption_short` EXPLÍCITA do autor/IA no spec — se existe e
    é diferente da genérica renderizada (`caption_tpl`), é autoral e NENHUM
    override IG/TT é gerado (caem para a `legenda_curta`); (2) template declarado
    em `clip.caption_by_platform` (instagram/tiktok no schema post/1) — vale
    quando a `caption_short` falta ou é igual à genérica (caso do `aplicar()`);
    (3) genérica do `aplicar()`. Plataforma sem chave não ganha override.
    Policy sem `clip_template` (testes/simples) = só YouTube.
    """
    plataformas: dict = {"youtube": {"visibilidade": "private"}}        # Q8
    tpl = getattr(policy, "clip_template", None)
    mapa = tpl.caption_map() if tpl is not None and hasattr(tpl, "caption_map") else {}
    if not mapa:
        return plataformas
    autoral = str(spec.get("caption_short") or "")
    if autoral and autoral != tpl.caption_for(spec, None):
        return plataformas
    for pl in ("instagram", "tiktok"):
        if pl in mapa:
            txt = tpl.caption_for(spec, pl)
            if txt:
                plataformas[pl] = {"legenda": txt}
    return plataformas


def seed(spec: dict, policy, *, words: list[dict], creditos: list[dict], base: dict, agora: str, recipe: dict,
         gerado_por: str = "render") -> dict:
    """`post/1` inicial e determinístico a partir do clip.json (campos SEO do clip primeiro; o que faltar vem de `seo.compose`).

    `base` = {versao, clip_json, clip_json_sha1} do clip.json usado (o `texto_sha1` é calculado aqui). `agora` = 'YYYY-MM-DDTHH:MM:SS'.
    Sem filtro de `doublecoverage` nas hashtags (P4 do PRD). Não valida: quem chama usa `validate`.
    """
    spec = copy.deepcopy(spec)
    base_tags_policy = [str(t).lstrip("#") for t in (getattr(policy, "hashtags_base", ()) or ())]
    brands = list(getattr(policy, "marcas_bloqueadas", ()) or ())
    memo: dict = {}

    def comp() -> dict:
        if not memo:
            memo.update(seo.compose(spec, words, policy=policy, brands=brands))
        return memo

    titulo = (spec.get("title") or "").strip() or comp()["title"]
    if base_tags_policy:
        tags = base_tags_policy + list(spec.get("hashtags") or [])
    else:
        tags = list(spec.get("hashtags") or []) or list(((recipe or {}).get("post") or {}).get("base_tags") or [])
    hashtags = _dedup_hashtags(tags) or _dedup_hashtags(comp()["hashtags"])
    linha_tags = " ".join("#" + h for h in hashtags)
    legenda = spec.get("caption_short") or f"{titulo} {linha_tags}".strip()
    if not spec.get("caption_short"):                      # rodada guillaume: seed sem caption gerava só o título
        _handles = [str(h).strip().lstrip("@") for h in (getattr(policy, "handles", ()) or ()) if str(h).strip()]
        if _handles:
            _follow = "Follow " + " and ".join("@" + h for h in _handles) + " for more"
            if _follow not in legenda:
                legenda = f"{legenda}\n{_follow}".strip()
    if spec.get("description_yt"):
        desc = spec["description_yt"]
    elif getattr(policy, "clip_template", None) is not None and hasattr(policy.clip_template, "description_yt_for") \
            and policy.clip_template.description_yt_for(spec):
        desc = policy.clip_template.description_yt_for(spec)
    else:
        desc = comp()["description"] + ("\n\n" + linha_tags if linha_tags else "")
    creditos = copy.deepcopy(list(creditos))
    desc = _com_creditos(desc, creditos)
    out: dict = {"schema": "post/1", "clip": spec.get("id", ""), "campanha": _slug_campanha(getattr(policy, "name", "") or spec.get("campaign", "")),
                 "titulo": titulo}
    alt = [str(t) for t in (spec.get("titles_alt") or []) if str(t).strip()][:5]
    if alt:
        out["titulos_alt"] = alt
    out.update({
        "legenda_curta": legenda,
        "descricao_yt": desc,
        "tags_yt": _tags_yt(spec.get("keywords") or comp()["tags"]),
        "hashtags": hashtags,
        "cta": {"pergunta": spec.get("cta_question") or comp()["pinned_comment"], "fixar": True},
        "creditos": creditos,
        "plataformas": _plataformas_com_caption(spec, policy),
        "checklist": list(getattr(policy, "checklist", ()) or ()),
    })
    out["origem"] = {"gerado_por": gerado_por, "em": agora, "conteudo_sha1": conteudo_sha1(out)}
    out["base"] = {"versao": base["versao"], "clip_json": base["clip_json"], "clip_json_sha1": base["clip_json_sha1"], "texto_sha1": texto_sha1(spec),
                   "campos_sha1": campos_sha1(spec), "trechos": trechos(spec)}
    return out


def to_post(pk: dict, spec: dict, policy, *, creditos: list[dict], base: dict, origem: dict) -> dict:
    """`post/1` a partir do pacote limpo da IA (`postpack.clean`): título = 1º de `titles`, resto vira `titulos_alt`.

    `base` já montada no formato da semente pelo chamador (`texto_sha1`/`campos_sha1`/`trechos` do spec);
    `origem` entra com `conteudo_sha1` recalculado aqui. Função pura: não valida (quem chama usa `validate`).
    """
    titles = [str(t) for t in (pk.get("titles") or [])]
    creditos = copy.deepcopy(list(creditos or []))
    out: dict = {
        "schema": "post/1",
        "clip": spec.get("id", "") or pk.get("clip", ""),
        "campanha": _slug_campanha(getattr(policy, "name", "") or spec.get("campaign", "")),
        "titulo": titles[0] if titles else "",
        "legenda_curta": pk.get("caption_short") or "",
        "descricao_yt": _com_creditos(pk.get("youtube_description") or "", creditos),
        "tags_yt": _tags_yt(pk.get("keywords") or []),
        "hashtags": _dedup_hashtags(list(getattr(policy, "hashtags_base", ()) or ()) + list(pk.get("hashtags") or [])),
        "cta": {"pergunta": pk.get("cta_question") or "", "fixar": True},
        "creditos": creditos,
        "plataformas": _plataformas_com_caption(spec, policy),
        "checklist": list(getattr(policy, "checklist", ()) or ()),
    }
    alt = titles[1:6]
    if alt:
        out["titulos_alt"] = alt
    out["origem"] = {**origem, "conteudo_sha1": conteudo_sha1(out)}
    out["base"] = copy.deepcopy(base)
    return out


# ------------------------------------------------------------------ post.md derivado (§7.4)
def _cerca(txt: str) -> str:
    run = max((len(m) for m in re.findall(r"`+", txt)), default=0)
    f = "`" * max(3, run + 1)
    return f"{f}\n{txt}\n{f}"


def _linha(txt) -> str:
    """Texto de UMA linha do `post.md` fora das cercas (título do cabeçalho, listas): quebra de linha vira espaço, `<`/`>` viram entidade
    (sem HTML nem fechar o comentário do cabeçalho) e começo de linha que viraria título/cerca de código é escapado."""
    t = re.sub(r"\s*[\r\n]+\s*", " ", str(txt)).replace("<", "&lt;").replace(">", "&gt;")
    return "\\" + t if re.match(r"\s*(#|```|~~~)", t) else t


def _corpo(post: dict) -> str:
    yt, ig, tt, x = (efetivo(post, p) for p in ("youtube", "instagram", "tiktok", "x"))
    o, b = post["origem"], post["base"]
    detalhe = ", ".join(_linha(v) for v in (o.get("modelo"), o.get("prompt")) if v)
    caminho = f"_fontes/{b['versao']}/{b['clip_json']}" if b["versao"] else f"_fontes/{b['clip_json']}"
    csv = ", ".join(yt["tags"])
    L = [f"# {post['clip']} · {_linha(post['titulo'])}", "",
         f"Origem: {o['gerado_por']}{f' ({detalhe})' if detalhe else ''} em {o['em']} · escrito para `{caminho}` (texto_sha1 {b['texto_sha1'][:8]})", "",
         "## YouTube Shorts",
         f"Título ({len(yt['titulo'])}/{LIMITES['yt_titulo']}):", _cerca(yt["titulo"]),
         f"Descrição ({len(yt['descricao'])}/{LIMITES['yt_descricao']}):", _cerca(yt["descricao"])]
    if yt["tags"]:
        L += [f"Tags ({tags_len(yt['tags'])}/{LIMITES['yt_tags']}):", _cerca(csv)]
    L += [f"Visibilidade: {yt['visibilidade']}", "",
          f"## Instagram Reels ({len(ig['legenda'])}/{LIMITES['ig_legenda']})", _cerca(ig["legenda"]), "",
          f"## TikTok ({len(tt['legenda'])}/{LIMITES['tiktok_legenda']})", _cerca(tt["legenda"]), "",
          f"## X ({x_peso(x['texto'])}/{LIMITES['x_texto']})", _cerca(x["texto"]), ""]
    if post["cta"]["pergunta"]:
        L += ["## Comentário fixado", _cerca(post["cta"]["pergunta"]), f"Fixar: {'sim' if post['cta']['fixar'] else 'não'}", ""]
    if post["creditos"]:
        L += ["## Créditos (já incluídos na descrição do YouTube)"]
        L += [f"- {_linha(c['texto'])} ({c['tipo']}{', ' + _linha(c['licenca']) if c.get('licenca') else ''})" for c in post["creditos"]] + [""]
    if post.get("titulos_alt"):
        L += ["## Títulos alternativos"] + [f"- {_linha(t)}" for t in post["titulos_alt"]] + [""]
    if post.get("capa"):
        L += ["## Capa", f"- versão {post['capa']['versao']}, t = {post['capa']['t_s']:g} s", ""]
    if post["checklist"]:
        L += ["## Antes de postar"] + [_linha(t) for t in post["checklist"]] + [""]
    return "\n".join(L).rstrip("\n") + "\n"


def render_md(post: dict) -> str:
    """`post.md` = função pura do `post.yaml`: mesmo post => mesmos bytes (UTF-8 sem BOM, LF). Linha 1 = cabeçalho de origem com `corpo_sha1`."""
    corpo = _corpo(post)
    cab = (f"<!-- GERADO de _fontes/post.yaml (post/1) · json_sha1={sha1_json(post)} · corpo_sha1={sha1_text(corpo)} · "
           f"NÃO EDITE: edite _fontes/post.yaml e rode `clippia post-build --campaign {re.sub('[^a-z0-9-]', '_', str(post['campanha']))} --clip {post['clip']}` -->")
    return cab + "\n" + corpo


def cabecalho_ok(md_text: str) -> bool:
    """True se o `post.md` tem o cabeçalho gerado e o corpo ainda bate com `corpo_sha1` (False = sem cabeçalho/legado ou editado à mão)."""
    primeira, sep, corpo = md_text.partition("\n")
    m = _HEADER.match(primeira)
    return bool(m and sep and sha1_text(corpo) == m.group(2))


# ------------------------------------------------------------------ validação (§7.7)
def _f(nivel: str, codigo: str, caminho: str, msg: str) -> dict:
    return {"nivel": nivel, "codigo": codigo, "caminho": caminho, "msg": msg}


def _textos(post: dict) -> list[tuple[str, str]]:
    """(caminho, texto) de tudo que vai ao ar ou pode ser lido por quem posta; sem `checklist` (é nota interna).
    `hashtags[]` entra com o `#` na frente (é assim que sai no post) e `creditos[].licenca` entra (aparece no post.md)."""
    pl = post.get("plataformas") or {}
    yt = pl.get("youtube") or {}
    out = [("$.titulo", post["titulo"]), ("$.legenda_curta", post["legenda_curta"]), ("$.descricao_yt", post["descricao_yt"]),
           ("$.cta.pergunta", post["cta"]["pergunta"])]
    out += [(f"$.titulos_alt[{i}]", t) for i, t in enumerate(post.get("titulos_alt") or [])]
    out += [(f"$.tags_yt[{i}]", t) for i, t in enumerate(post["tags_yt"])]
    out += [(f"$.hashtags[{i}]", "#" + t) for i, t in enumerate(post["hashtags"])]
    out += [(f"$.creditos[{i}].texto", c["texto"]) for i, c in enumerate(post["creditos"])]
    out += [(f"$.creditos[{i}].licenca", c["licenca"]) for i, c in enumerate(post["creditos"]) if c.get("licenca")]
    for caminho, v in (("$.plataformas.youtube.titulo", yt.get("titulo")), ("$.plataformas.youtube.descricao", yt.get("descricao")),
                       ("$.plataformas.instagram.legenda", (pl.get("instagram") or {}).get("legenda")),
                       ("$.plataformas.tiktok.legenda", (pl.get("tiktok") or {}).get("legenda")),
                       ("$.plataformas.x.texto", (pl.get("x") or {}).get("texto"))):
        if v:
            out.append((caminho, v))
    out += [(f"$.plataformas.youtube.tags[{i}]", t) for i, t in enumerate(yt.get("tags") or [])]
    return [(c, t) for c, t in out if isinstance(t, str) and t]


# Letras de outros alfabetos que se confundem com as latinas (cirílico/grego): dobradas para o latim só na checagem de MARCA.
_HOMOGLIFOS = str.maketrans({
    0x430: "a", 0x435: "e", 0x43A: "k", 0x43C: "m", 0x43D: "h", 0x43E: "o", 0x440: "p", 0x441: "c", 0x442: "t", 0x443: "y", 0x445: "x",
    0x455: "s", 0x456: "i", 0x458: "j", 0x410: "A", 0x412: "B", 0x415: "E", 0x41A: "K", 0x41C: "M", 0x41D: "H", 0x41E: "O", 0x420: "P",
    0x421: "C", 0x422: "T", 0x425: "X", 0x406: "I",
    0x3BF: "o", 0x3BD: "v", 0x3B9: "i", 0x3BA: "k", 0x3C1: "p", 0x3C4: "t", 0x391: "A", 0x392: "B", 0x395: "E", 0x396: "Z", 0x397: "H",
    0x399: "I", 0x39A: "K", 0x39C: "M", 0x39D: "N", 0x39F: "O", 0x3A1: "P", 0x3A4: "T", 0x3A5: "Y", 0x3A7: "X",
})
_MISTURA = re.compile(r"(?=\w*[A-Za-z])(?=\w*[Ͱ-ϿЀ-ӿ])\w+")        # palavra com letra latina E grega/cirílica


def _rx_marca(marcas: list[str]):
    """Marca como palavra (com `s` de plural), ou como começo de hashtag (#NikeAir). Compara em forma normalizada (`_marca_em`)."""
    alt = "|".join(re.escape(compliance.normalizar(b).translate(_HOMOGLIFOS)) for b in marcas)
    return re.compile(r"(?<!\w)(?:#(?:" + alt + r")\w*|(?:" + alt + r")s?(?!\w))", re.I)


def _marca_em(rx, txt: str) -> str | None:
    m = rx.search(compliance.normalizar(txt).translate(_HOMOGLIFOS))
    return m.group(0) if m else None


def _cr(valor, caminho: str) -> list[dict]:
    """`\\r` em qualquer string do JSON: o `post.md` é LF puro e `cabecalho_ok` depende disso."""
    if isinstance(valor, str):
        return [_f("ERRO", "caractere_cr", caminho, f"{caminho}: contém \\r (CR); use só \\n")] if "\r" in valor else []
    achados = []
    if isinstance(valor, dict):
        for k, v in valor.items():
            achados += _cr(v, f"{caminho}.{k}")
    elif isinstance(valor, list):
        for i, v in enumerate(valor):
            achados += _cr(v, f"{caminho}[{i}]")
    return achados


def validate(post: dict, policy) -> list[dict]:
    """Schema `post/1` + regras de campanha e de plataforma (§7.7). Sem stale e sem comparar com o `post.md` (isso é `stale`/`post-check`)."""
    out = list(validar.validate_post(post)) + _cr(post, "$")
    if any(f["codigo"] in ("schema_tipo", "schema_obrigatorio") for f in out):
        return out                                                  # estrutura quebrada: as regras abaixo assumiriam campos que não existem
    base = [str(t).lstrip("#") for t in (getattr(policy, "hashtags_base", ()) or ())]
    marcas = [b for b in (getattr(policy, "marcas_bloqueadas", ()) or ()) if b]
    rx_marca = _rx_marca(marcas) if marcas else None
    yt, ig, tt, x = (efetivo(post, p) for p in ("youtube", "instagram", "tiktok", "x"))
    pl = post.get("plataformas") or {}
    postados = [("$.plataformas.youtube.descricao" if (pl.get("youtube") or {}).get("descricao") else "$.descricao_yt", yt["descricao"]),
                ("$.plataformas.instagram.legenda" if (pl.get("instagram") or {}).get("legenda") else "$.legenda_curta", ig["legenda"]),
                ("$.plataformas.tiktok.legenda" if (pl.get("tiktok") or {}).get("legenda") else "$.legenda_curta", tt["legenda"]),
                ("$.plataformas.x.texto" if (pl.get("x") or {}).get("texto") else "$.legenda_curta", x["texto"])]
    for tag in base:
        if tag.lower() not in {h.lower() for h in post["hashtags"]}:
            out.append(_f("ERRO", "hashtag_obrigatoria", "$.hashtags", f"#{tag} (hashtag da campanha) ausente de hashtags"))
        rx = re.compile(r"(?<![\w/#])#" + re.escape(tag) + r"(?!\w)", re.I)           # não vale #Tag_2024, #TagNow nem URL com #Tag
        for caminho, txt in postados:
            if not rx.search(txt):
                out.append(_f("ERRO", "hashtag_obrigatoria", caminho, f"{caminho}: falta #{tag} (hashtag da campanha) no texto postado"))
    for caminho, txt in _textos(post):
        if compliance.has_ai_term(txt):
            out.append(_f("ERRO", "menciona_ia", caminho, f"{caminho}: «{txt[:60]}» cita IA/'generated' (regra 11)"))
        out += compliance.english_findings(caminho, txt)
        mistura = _MISTURA.search(compliance.normalizar(txt))
        if mistura:
            out.append(_f("ERRO", "homoglifo", caminho, f"{caminho}: palavra «{mistura.group(0)}» mistura letras latinas com cirílico/grego"))
        achou = _marca_em(rx_marca, txt) if rx_marca else None
        if achou:
            out.append(_f("ERRO", "marca_bloqueada", caminho, f"{caminho}: marca «{achou}» bloqueada pela campanha"))
    for e in compliance.cta_errors(post["cta"]["pergunta"]):
        out.append(_f("ERRO", "cta", "$.cta.pergunta", e))
    for i, c in enumerate(post["creditos"]):
        if c["texto"] not in yt["descricao"]:
            out.append(_f("ERRO", "credito_ausente", f"$.creditos[{i}].texto", f"crédito «{c['texto'][:60]}» não aparece na descrição do YouTube"))
    for caminho, txt in (("$.plataformas.youtube.titulo" if (pl.get("youtube") or {}).get("titulo") else "$.titulo", yt["titulo"]), postados[0]):
        if "<" in txt or ">" in txt:
            out.append(_f("ERRO", "yt_caractere_proibido", caminho, f"{caminho}: o YouTube não aceita < ou > em título/descrição"))
    n = tags_len(yt["tags"])
    if n > LIMITES["yt_tags"]:
        out.append(_f("ERRO", "tags_yt_500", "$.tags_yt", f"tags do YouTube somam {n} > {LIMITES['yt_tags']} caracteres (aspas das tags com espaço contam)"))
    n = x_peso(x["texto"])
    if n > LIMITES["x_texto"]:
        out.append(_f("ERRO", "x_280", "$.plataformas.x.texto", f"texto do X com peso {n} > {LIMITES['x_texto']} (URL = {LIMITES['x_url']}; acima de U+10FF = 2) [H]"))
    n = len(_HASH_TOKEN.findall(ig["legenda"]))
    if n > LIMITES["ig_hashtags"]:
        out.append(_f("ERRO", "hashtags_ig_30", "$.plataformas.instagram.legenda", f"legenda do Instagram com {n} > {LIMITES['ig_hashtags']} hashtags"))
    for caminho, txt in (("$.legenda_curta", post["legenda_curta"]), ("$.plataformas.instagram.legenda", (pl.get("instagram") or {}).get("legenda") or "")):
        sem_tags = _HASH_TOKEN.sub("", txt).strip()
        if len(sem_tags) > LIMITES["casa_legenda"]:
            out.append(_f("AVISO", "casa_legenda", caminho, f"legenda com {len(sem_tags)} > {LIMITES['casa_legenda']} caracteres (sem hashtags)"))
    a, b = LIMITES["casa_descricao"]
    if not a <= len(post["descricao_yt"]) <= b:
        out.append(_f("AVISO", "casa_descricao", "$.descricao_yt", f"descrição com {len(post['descricao_yt'])} caracteres (casa: {a}-{b})"))
    a, b = LIMITES["casa_hashtags"]
    if not a <= len(post["hashtags"]) <= b:
        out.append(_f("AVISO", "casa_hashtags", "$.hashtags", f"{len(post['hashtags'])} hashtags (casa: {a}-{b})"))
    if list(post["checklist"]) != list(getattr(policy, "checklist", ()) or ()):
        out.append(_f("AVISO", "checklist_desatualizado", "$.checklist", "checklist difere da política atual da campanha"))
    return out


# ------------------------------------------------------------------ stale (§7.5)
def stale(post: dict, spec_vigente: dict) -> list[dict]:
    """Compara o clip.json vigente com o que o post guardou em `base` (sem precisar do clip.json original).

    - campo de texto (TEXTO_KEYS) com hash diferente de `base.campos_sha1`: ERRO `post_stale` citando os campos;
    - trechos: AVISO `post_stale_trechos` se a contagem mudou ou algum extremo moveu mais que `LIMITES["stale_trecho_s"]` (0,25 s);
      ruído menor não acusa; trocar `recipe`/câmeras também não acusa.
    """
    base = post["base"]
    caminho = "$.base.campos_sha1"
    out = []
    antes, agora = base.get("campos_sha1") or {}, campos_sha1(spec_vigente)
    mudou = [k for k in TEXTO_KEYS if antes.get(k) != agora.get(k)]
    if mudou:
        out.append(_f("ERRO", "post_stale", caminho, f"clip.json vigente mudou desde que o post foi escrito; campos: {', '.join(mudou)}"))
    elif texto_sha1(spec_vigente) != base["texto_sha1"]:
        out.append(_f("ERRO", "post_stale", "$.base.texto_sha1", "texto_sha1 não bate com o clip.json vigente e campos_sha1 não aponta o campo (base inconsistente)"))
    t0, t1 = base.get("trechos") or [], trechos(spec_vigente)
    tol = LIMITES["stale_trecho_s"]
    if len(t0) != len(t1) or any(round(abs(x - y), 2) > tol for p, q in zip(t0, t1) for x, y in zip(p, q)):
        out.append(_f("AVISO", "post_stale_trechos", "$.base.trechos", f"trechos do clip.json mudaram desde que o post foi escrito (tolerância {tol} s)"))
    return out
