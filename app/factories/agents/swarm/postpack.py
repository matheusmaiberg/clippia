"""`swarm-post`: gera/regera SÓ o pacote de postagem (SEO) de um clipe já existente, sem renderizar nada.
Lê <campanha>/cortes/C##/<metadados>/<clip>.json (+ ficha da história do mapa do episódio), pede ao creator v2 em MODO SÓ POSTAGEM (1 requisição; 1 de reparo se a descrição
reprovar no código), valida por código (agentes/seo.py + creator.clean_*) e escreve:
  cortes/C##/<metadados>/<clip>.post.json   pacote validado + descartes + avisos (cache: sem --regen reaproveita, 0 requisição)
  cortes/C##/post.md                        .md de postagem (UM por clipe, não por versão de vídeo) com TUDO em blocos de código (nunca sobrescreve MP4 nem o .md do render)
  e, só se o clipe for `clip-ai-draft.json`, acrescenta description_yt/caption_short/keywords/hashtags ao próprio rascunho.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from core import campaign_cfg
from core.atomicio import read_json, write_json, write_text
from core.paths import Campaign
from core.cliplayout import clip_dir, parse_clip_ref, artifact

from . import make
from .agentes import creator, episode_map, seo

SEO_KEYS = (("description_yt", "youtube_description"), ("caption_short", "caption_short"), ("keywords", "keywords"), ("hashtags", "hashtags"))


class PostEnv:
    """Ambiente mínimo de validação para um clipe JÁ montado: trechos finais do clip.json -> linha do tempo -> palavras tocadas (mesma interface do creator.Env usada pelos clean_*)."""

    def __init__(self, ctx, spec: dict, recipe: dict):
        from factories.edit.api import scorecard
        from factories.edit.api import Timeline
        self.c, self.idx, self.words, self.recipe = ctx.c, ctx.idx, ctx.words(), recipe
        self.segs = [tuple(s) for s in spec["segments"]]
        self.tl = Timeline(self.segs, recipe["speed"])
        self.played = " ".join(w["w"] for w in scorecard.played_words(self.words, self.tl))


def script_text(env: PostEnv) -> list[str]:
    out = []
    for a, b in env.segs:
        for u in env.idx.units:
            if u.start >= a - 0.4 and u.end <= b + 0.4:
                out.append(f"  [{u.uid}] {u.text}")
    return out or [f"  {env.played}"]


def user_message(env: PostEnv, spec: dict, mp: dict | None, stories: list[dict], retry: list[dict] | None = None) -> str:
    cfg = campaign_cfg.load(env.c)
    people = [f"- {p['name']} ({p['role']}): {p['notes']}" for p in (mp or {}).get("people", [])]
    L = [creator.campaign_brief(env.c), "MODO SÓ POSTAGEM: devolva cards: [], interludes: [] e hook_text igual ao informado; preencha titles, caption_short, youtube_description, keywords, hashtags e cta_question.", "",
         "## Pessoas do episódio (mapa)"] + (people or ["- (sem mapa)"]) + ["", "## Candidato post",
         f"id: post | título de trabalho: {spec.get('title', '-')} | hook_text informado: {spec.get('hook')} | duração ~{env.tl.final_dur:.0f}s | programa/perfil: {cfg['perfil']}",
         "ficha(s) da história:"] + [f"  {episode_map._story_line(s)}" for s in stories] + ["ROTEIRO (ordem de reprodução):"] + script_text(env)
    if retry:
        L += ["", "## A TENTATIVA ANTERIOR FOI REPROVADA PELO CÓDIGO (corrija e devolva o pacote completo de novo):"] + [f"- {d['campo']}: {d['motivo']}" for d in retry]
    return "\n".join(L) + "\n"


def _validate(d) -> str | None:
    if not isinstance(d, dict) or not isinstance(d.get("packages"), list) or not d["packages"]:
        return "campo 'packages' ausente"
    return None if any(isinstance(x, dict) and x.get("id") == "post" for x in d["packages"]) else "falta o pacote com id 'post'"


def clean(raw: dict, env: PostEnv, ev: set[str]) -> dict:
    creator._CAMPAIGN = env.c
    cfg = campaign_cfg.load(env.c)
    drops = []
    # `postpack` usa `CampaignPolicy` da campanha; nada `DoubleCoverage` hardcoded.
    titles, d = creator.clean_titles(raw.get("titles"), env); drops += d
    raw_tags = raw.get("tags") or raw.get("hashtags")
    sg = seo.clean_seo({**raw, "hashtags": raw_tags}, cfg, ev, creator._base_tags(), set()); drops += sg["descartes"]
    tags, d = creator.clean_tags(raw_tags); drops += d
    cta, d = creator.clean_cta(raw.get("cta_question")); drops += d
    return {"titles": titles, "cta_question": cta, "tags": tags, **{k: sg[k] for k in ("caption_short", "youtube_description", "keywords", "hashtags")},
            "avisos": sg["avisos"], "descartes": drops}


def _mp4_stem(c: Campaign, cid: str, spec: dict) -> str:
    from core.cliplayout import clip_dir, parse_clip_ref
    try:
        cr = parse_clip_ref(c.root, cid)
    except SystemExit:
        return str(spec.get("recipe", "clip")).split("/")[-1]
    clip_folder = clip_dir(c, cr.folder.name)
    rn = str(spec.get("recipe", "clip")).split("/")[-1]
    mp4s = sorted(clip_folder.glob(f"{rn}*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not mp4s:                                                  # sem MP4 da receita do rascunho: o MP4 mais recente do clipe (ex.: advanced-papel-a)
        mp4s = sorted(clip_folder.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    return mp4s[0].stem if mp4s else rn


def run(c: Campaign, cid: str, spec_name: str, regen: bool, client, catalog, run_dir: Path, episode: str = "episodio", log=print) -> dict:
    from factories.edit.api import post, recipe as R
    if spec_name:
        p = Path(spec_name)
        if p.name != spec_name or p.is_absolute() or ".." in p.parts or "/" in spec_name or "\\" in spec_name:
            raise SystemExit(f"--spec deve ser só o nome do JSON em cortes/C##/<metadados>/ ({spec_name!r})")
    if spec_name:
        _fd = make.fontes(c, cid)
        spec_path = next((p for p in (_fd / f"{spec_name}.yaml", _fd / f"{spec_name}.json") if p.exists()), _fd / f"{spec_name}.yaml")
    else:
        spec_path = make.find_draft(c, cid)
    if not spec_path.exists():
        raise SystemExit(f"{spec_path} não existe")
    from core.cliplayout import read_spec as _rs_pp
    spec = _rs_pp(spec_path)
    side = spec_path.with_name(spec_path.stem + ".post.json")
    ctx = make.make_ctx(c, client, catalog, run_dir, spec.get("episode") or episode)
    recipe = R.load(spec["recipe"])
    env = PostEnv(ctx, spec, recipe)
    mp = make.load_episode_map(c, run_dir)
    t0, t1 = min(a for a, _ in env.segs), max(b for _, b in env.segs)
    stories = seo.stories_overlapping(env.idx, (mp or {}).get("stories") or [], t0, t1)
    ev = seo.evidence_tokens(env.played, stories, mp, campaign_cfg.load(c), t0, t1, env.idx)
    req0 = client.budget.session
    if side.exists() and not regen:
        pk = read_json(side)
        log(f"[{cid}] pacote existente em {side.name} (use --regen para refazer; 0 requisição)")
    else:
        retry, pk, model = None, None, ""
        for tentativa in (1, 2):
            res = ctx.ask("creator", "creator", user_message(env, spec, mp, stories, retry), _validate, task="post")
            model = res.model
            raw = next(x for x in res.data["packages"] if isinstance(x, dict) and x.get("id") == "post")
            pk = clean(raw, env, ev)
            bad = [d for d in pk["descartes"] if d["campo"] in ("youtube_description", "caption_short", "title")]
            if pk["youtube_description"] and pk["titles"] and pk["caption_short"]:
                break
            retry = bad or [{"campo": "pacote", "motivo": "título, legenda curta ou descrição vazios"}]
            log(f"[{cid}] tentativa {tentativa} reprovada no código: {[d['campo'] for d in retry]}")
        pk.update({"clip": cid, "spec": spec_path.name, "model": model, "generated": datetime.now().isoformat(timespec="seconds"), "requisicoes": client.budget.session - req0,
                   "prompt": "creator_v2"})
        write_json(side, pk, indent=1)
    if spec_path.name == "clip-ai-draft.json" and pk["youtube_description"]:     # rascunho: o clip.json carrega o pacote (clipes autorais não são tocados)
        spec.update({k: pk[v] for k, v in SEO_KEYS if pk.get(v)})
        write_json(spec_path, spec, indent=1)
    md_spec = {**spec, **{k: pk[v] for k, v in SEO_KEYS if pk.get(v)}, "titles_alt": pk["titles"], "title": pk["titles"][0] if pk["titles"] else spec.get("title", ""),
               "cta_question": pk.get("cta_question") or spec.get("cta_question", "")}
    rname = _mp4_stem(c, cid, spec)
    from core.policy import FilePolicy
    from core.cliplayout import clip_dir, artifact, parse_clip_ref
    md = post.make_md(md_spec, recipe, rname, env.tl.final_dur, env.segs, policy=FilePolicy().load(env.c))
    try:
        cr = parse_clip_ref(c.root, cid)
    except SystemExit as e:
        raise SystemExit(f"{cid}: {e}")
    clip_folder = clip_dir(c, cr.folder.name)
    md_path = artifact(clip_folder, cid, "", "post.md")  # gerado UMA vez por clipe (SEO); o render não sobrescreve
    write_text(md_path, md)
    pk["md"], pk["pacote"] = str(md_path), str(side)
    pk["requisicoes_nesta_execucao"] = client.budget.session - req0
    return pk
