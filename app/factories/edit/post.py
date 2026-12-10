"""Texto do post (título/descrição/hashtags por plataforma) e checklist da campanha, gerado a partir do clip.json.

Duas camadas no mesmo módulo, por enquanto:
- legado: `make_md` e auxiliares (ainda com chamador no render e no swarm; saem na F8 do PRD post-json);
- contrato `post/1` (docs/prds/post-json): `seed`, `validate`, `render_md`, `efetivo`, `stale` e hashes. Funções PURAS (sem I/O,
  sem relógio: `agora` entra por parâmetro) e, na F1, sem chamador de produção. O I/O mora em `post_io.py` (F3).
"""
from __future__ import annotations

import copy
import re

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


# ======================================================================= contrato post/1 (PRD post-json §7)

# Tabela única dos limites (§7.2/§7.7). Plataforma = [H] até conferir a fonte externa (R8); `casa_*` espelha swarm/agentes/seo.py:12-14.
LIMITES = {
    "yt_titulo": 100, "yt_descricao": 5000, "yt_tags": 500,
    "ig_legenda": 2200, "ig_hashtags": 30,
    "tiktok_legenda": 2200,                    # Q9: conservador
    "x_texto": 280,                            # contagem simples; peso de URL do X é [H]
    "cta": 90,
    "casa_legenda": 150, "casa_descricao": (300, 2000), "casa_hashtags": (3, 5),
}

# Projeção de texto do clip.json: o que decide stale (§7.2/§7.5). `segments` entra arredondado a 1 s (ruído de snap não acusa).
TEXTO_KEYS = ("title", "titles_alt", "hook", "cta_question", "caption_short", "description_yt", "keywords", "hashtags", "tags", "broll", "triggers")
_HASHTAG = re.compile(r"[A-Za-z0-9]{2,30}")
_HEADER = re.compile(r"<!-- GERADO de _fontes/post\.json \(post/1\) · json_sha1=([0-9a-f]{40}) · corpo_sha1=([0-9a-f]{40}) · ")


def _trechos(spec: dict) -> list[list[int]]:
    return [[round(a), round(b)] for a, b in (spec.get("segments") or [])]


def texto_sha1(spec: dict) -> str:
    """sha1 da projeção de texto do clip.json (TEXTO_KEYS presentes + trechos arredondados a 1 s)."""
    proj = {k: spec[k] for k in TEXTO_KEYS if k in spec}
    proj["segments"] = _trechos(spec)
    return sha1_json(proj)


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
    if plataforma in ("instagram", "tiktok"):
        return {"legenda": (pl.get(plataforma) or {}).get("legenda") or post["legenda_curta"]}
    if plataforma == "x":
        return {"texto": (pl.get("x") or {}).get("texto") or post["legenda_curta"]}
    raise ValueError(f"plataforma desconhecida: {plataforma!r}")


# ------------------------------------------------------------------ semente determinística (§7.6)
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
    while len(", ".join(out)) > LIMITES["yt_tags"] and out:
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
    if spec.get("description_yt"):
        desc = spec["description_yt"]
    else:
        desc = comp()["description"] + ("\n\n" + linha_tags if linha_tags else "")
    creditos = copy.deepcopy(list(creditos))
    desc = _com_creditos(desc, creditos)
    out: dict = {"schema": "post/1", "clip": spec.get("id", ""), "campanha": getattr(policy, "name", "") or spec.get("campaign", ""),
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
        "plataformas": {"youtube": {"visibilidade": "private"}},        # Q8
        "checklist": list(getattr(policy, "checklist", ()) or ()),
    })
    out["origem"] = {"gerado_por": gerado_por, "em": agora, "conteudo_sha1": conteudo_sha1(out)}
    out["base"] = {"versao": base["versao"], "clip_json": base["clip_json"], "clip_json_sha1": base["clip_json_sha1"], "texto_sha1": texto_sha1(spec)}
    return out


# ------------------------------------------------------------------ post.md derivado (§7.4)
def _cerca(txt: str) -> str:
    run = max((len(m) for m in re.findall(r"`+", txt)), default=0)
    f = "`" * max(3, run + 1)
    return f"{f}\n{txt}\n{f}"


def _corpo(post: dict) -> str:
    yt, ig, tt, x = (efetivo(post, p) for p in ("youtube", "instagram", "tiktok", "x"))
    o, b = post["origem"], post["base"]
    detalhe = ", ".join(v for v in (o.get("modelo"), o.get("prompt")) if v)
    caminho = f"_fontes/{b['versao']}/{b['clip_json']}" if b["versao"] else f"_fontes/{b['clip_json']}"
    csv = ", ".join(yt["tags"])
    L = [f"# {post['clip']} · {post['titulo']}", "",
         f"Origem: {o['gerado_por']}{f' ({detalhe})' if detalhe else ''} em {o['em']} · escrito para `{caminho}` (texto_sha1 {b['texto_sha1'][:8]})", "",
         "## YouTube Shorts",
         f"Título ({len(yt['titulo'])}/{LIMITES['yt_titulo']}):", _cerca(yt["titulo"]),
         f"Descrição ({len(yt['descricao'])}/{LIMITES['yt_descricao']}):", _cerca(yt["descricao"])]
    if yt["tags"]:
        L += [f"Tags ({len(csv)}/{LIMITES['yt_tags']}):", _cerca(csv)]
    L += [f"Visibilidade: {yt['visibilidade']}", "",
          f"## Instagram Reels ({len(ig['legenda'])}/{LIMITES['ig_legenda']})", _cerca(ig["legenda"]), "",
          f"## TikTok ({len(tt['legenda'])}/{LIMITES['tiktok_legenda']})", _cerca(tt["legenda"]), "",
          f"## X ({len(x['texto'])}/{LIMITES['x_texto']})", _cerca(x["texto"]), ""]
    if post["cta"]["pergunta"]:
        L += ["## Comentário fixado", _cerca(post["cta"]["pergunta"]), f"Fixar: {'sim' if post['cta']['fixar'] else 'não'}", ""]
    if post["creditos"]:
        L += ["## Créditos (já incluídos na descrição do YouTube)"]
        L += [f"- {c['texto']} ({c['tipo']}{', ' + c['licenca'] if c.get('licenca') else ''})" for c in post["creditos"]] + [""]
    if post.get("titulos_alt"):
        L += ["## Títulos alternativos"] + [f"- {t}" for t in post["titulos_alt"]] + [""]
    if post.get("capa"):
        L += ["## Capa", f"- versão {post['capa']['versao']}, t = {post['capa']['t_s']:g} s", ""]
    if post["checklist"]:
        L += ["## Antes de postar"] + list(post["checklist"]) + [""]
    return "\n".join(L).rstrip("\n") + "\n"


def render_md(post: dict) -> str:
    """`post.md` = função pura do `post.json`: mesmo JSON => mesmos bytes (UTF-8 sem BOM, LF). Linha 1 = cabeçalho de origem com `corpo_sha1`."""
    corpo = _corpo(post)
    cab = (f"<!-- GERADO de _fontes/post.json (post/1) · json_sha1={sha1_json(post)} · corpo_sha1={sha1_text(corpo)} · "
           f"NÃO EDITE: edite _fontes/post.json e rode `clippia post-build --campaign {post['campanha']} --clip {post['clip']}` -->")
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
    """(caminho, texto) de tudo que vai ao ar ou pode ser lido por quem posta; sem `checklist` (é nota interna)."""
    pl = post.get("plataformas") or {}
    yt = pl.get("youtube") or {}
    out = [("$.titulo", post["titulo"]), ("$.legenda_curta", post["legenda_curta"]), ("$.descricao_yt", post["descricao_yt"]),
           ("$.cta.pergunta", post["cta"]["pergunta"])]
    out += [(f"$.titulos_alt[{i}]", t) for i, t in enumerate(post.get("titulos_alt") or [])]
    out += [(f"$.tags_yt[{i}]", t) for i, t in enumerate(post["tags_yt"])]
    out += [(f"$.creditos[{i}].texto", c["texto"]) for i, c in enumerate(post["creditos"])]
    for caminho, v in (("$.plataformas.youtube.titulo", yt.get("titulo")), ("$.plataformas.youtube.descricao", yt.get("descricao")),
                       ("$.plataformas.instagram.legenda", (pl.get("instagram") or {}).get("legenda")),
                       ("$.plataformas.tiktok.legenda", (pl.get("tiktok") or {}).get("legenda")),
                       ("$.plataformas.x.texto", (pl.get("x") or {}).get("texto"))):
        if v:
            out.append((caminho, v))
    out += [(f"$.plataformas.youtube.tags[{i}]", t) for i, t in enumerate(yt.get("tags") or [])]
    return [(c, t) for c, t in out if isinstance(t, str) and t]


def validate(post: dict, policy) -> list[dict]:
    """Schema `post/1` + regras de campanha e de plataforma (§7.7). Sem stale e sem comparar com o `post.md` (isso é `stale`/`post-check`)."""
    out = list(validar.validate_post(post))
    if any(f["codigo"] in ("schema_tipo", "schema_obrigatorio") for f in out):
        return out                                                  # estrutura quebrada: as regras abaixo assumiriam campos que não existem
    base = [str(t).lstrip("#") for t in (getattr(policy, "hashtags_base", ()) or ())]
    marcas = [b for b in (getattr(policy, "marcas_bloqueadas", ()) or ()) if b]
    rx_marca = re.compile(r"\b(?:" + "|".join(re.escape(b) for b in marcas) + r")\b", re.I) if marcas else None
    yt, ig, tt, x = (efetivo(post, p) for p in ("youtube", "instagram", "tiktok", "x"))
    pl = post.get("plataformas") or {}
    postados = [("$.plataformas.youtube.descricao" if (pl.get("youtube") or {}).get("descricao") else "$.descricao_yt", yt["descricao"]),
                ("$.plataformas.instagram.legenda" if (pl.get("instagram") or {}).get("legenda") else "$.legenda_curta", ig["legenda"]),
                ("$.plataformas.tiktok.legenda" if (pl.get("tiktok") or {}).get("legenda") else "$.legenda_curta", tt["legenda"]),
                ("$.plataformas.x.texto" if (pl.get("x") or {}).get("texto") else "$.legenda_curta", x["texto"])]
    for tag in base:
        if tag.lower() not in {h.lower() for h in post["hashtags"]}:
            out.append(_f("ERRO", "hashtag_obrigatoria", "$.hashtags", f"#{tag} (hashtag da campanha) ausente de hashtags"))
        rx = re.compile(r"(?<![A-Za-z0-9])#" + re.escape(tag) + r"(?![A-Za-z0-9])", re.I)
        for caminho, txt in postados:
            if not rx.search(txt):
                out.append(_f("ERRO", "hashtag_obrigatoria", caminho, f"{caminho}: falta #{tag} (hashtag da campanha) no texto postado"))
    for caminho, txt in _textos(post):
        if compliance.has_ai_term(txt):
            out.append(_f("ERRO", "menciona_ia", caminho, f"{caminho}: «{txt[:60]}» cita IA/'generated' (regra 11)"))
        out += compliance.english_findings(caminho, txt)
        if rx_marca and rx_marca.search(txt):
            out.append(_f("ERRO", "marca_bloqueada", caminho, f"{caminho}: marca «{rx_marca.search(txt).group(0)}» bloqueada pela campanha"))
    for e in compliance.cta_errors(post["cta"]["pergunta"]):
        out.append(_f("ERRO", "cta", "$.cta.pergunta", e))
    for i, c in enumerate(post["creditos"]):
        if c["texto"] not in yt["descricao"]:
            out.append(_f("ERRO", "credito_ausente", f"$.creditos[{i}].texto", f"crédito «{c['texto'][:60]}» não aparece na descrição do YouTube"))
    n = len(", ".join(yt["tags"]))
    if n > LIMITES["yt_tags"]:
        out.append(_f("ERRO", "tags_yt_500", "$.tags_yt", f"tags do YouTube somam {n} > {LIMITES['yt_tags']} caracteres"))
    if len(x["texto"]) > LIMITES["x_texto"]:
        out.append(_f("ERRO", "x_280", "$.plataformas.x.texto", f"texto do X com {len(x['texto'])} > {LIMITES['x_texto']} caracteres"))
    n = ig["legenda"].count("#")
    if n > LIMITES["ig_hashtags"]:
        out.append(_f("ERRO", "hashtags_ig_30", "$.plataformas.instagram.legenda", f"legenda do Instagram com {n} > {LIMITES['ig_hashtags']} hashtags"))
    sem_tags = re.sub(r"#\w+", "", post["legenda_curta"]).strip()
    if len(sem_tags) > LIMITES["casa_legenda"]:
        out.append(_f("AVISO", "casa_legenda", "$.legenda_curta", f"legenda curta com {len(sem_tags)} > {LIMITES['casa_legenda']} caracteres (sem hashtags)"))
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
_ESPELHO = {"title": "titulo", "caption_short": "legenda_curta", "description_yt": "descricao_yt"}


def stale(post: dict, spec_vigente: dict, spec_base: dict | None = None) -> list[dict]:
    """Compara a projeção de texto do clip.json vigente com `base.texto_sha1`.

    - igual: [] (mudar receita/câmeras não acusa);
    - mudou texto: ERRO `post_stale` citando os campos; mudou só `segments` (arredondados a 1 s): AVISO `post_stale_trechos`.
    O JSON guarda UM sha da projeção, então dizer QUAIS campos mudaram exige o clip.json do qual o texto nasceu (`spec_base`, ex.:
    `_fontes/<base.versao>/clip.json`, se ainda for o original). Sem ele, cita só o que dá para ver contra o próprio post (title,
    caption_short, description_yt, cta_question) e, não achando nada, acusa ERRO `post_stale` "indeterminado" (conservador).
    """
    esperado = post["base"]["texto_sha1"]
    if texto_sha1(spec_vigente) == esperado:
        return []
    caminho = "$.base.texto_sha1"
    if spec_base is not None and texto_sha1(spec_base) == esperado:
        mudou = [k for k in TEXTO_KEYS if spec_base.get(k) != spec_vigente.get(k)]
        if mudou:
            return [_f("ERRO", "post_stale", caminho, f"clip.json vigente mudou desde que o post foi escrito; campos: {', '.join(mudou)}")]
        return [_f("AVISO", "post_stale_trechos", caminho, "só os trechos (segments) mudaram desde que o post foi escrito")]
    mudou = [k for k, v in _ESPELHO.items() if spec_vigente.get(k) and spec_vigente[k] != post.get(v)]
    if (spec_vigente.get("cta_question") or "") not in ("", post["cta"]["pergunta"]):
        mudou.append("cta_question")
    if mudou:
        return [_f("ERRO", "post_stale", caminho, f"clip.json vigente diverge do post; campos: {', '.join(mudou)}")]
    return [_f("ERRO", "post_stale", caminho, "projeção de texto do clip.json mudou desde que o post foi escrito (campos: indeterminado; "
                                                "pode ser só trechos; passe spec_base para detalhar)")]
