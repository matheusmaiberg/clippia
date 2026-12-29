"""`swarm-post`: gera/regera SÓ o pacote de postagem (SEO) de um clipe já existente, sem renderizar nada.
Lê <campanha>/cortes/C##/<metadados>/<clip>.json (+ ficha da história do mapa do episódio), pede ao creator v2 em MODO SÓ POSTAGEM (1 requisição; 1 de reparo se o pacote
reprovar no código) e grava o arquivo único de postagem:
  cortes/C##/<metadados>/post.yaml   contrato post/1 (origem `ia`); `post.md` na raiz do clipe é derivado dele via `post_io.write_md`
Descartes/avisos da IA vão para `<run_dir>/post-<cid>.json`. Cache: `post.yaml` origem `ia` sem --regen reaproveita com 0 requisição
(só regenera o `post.md`); origem `usuario`/editado à mão sem --regen é recusa nomeada. Nada é escrito no clip.json.
"""
from __future__ import annotations

import copy
import re
from datetime import datetime
from pathlib import Path

from core import campaign_cfg
from core.atomicio import read_json, write_json
from core.paths import Campaign
from core.cliplayout import clip_dir, parse_clip_ref

from . import make
from .agentes import creator, episode_map, seo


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
        L += ["", "## A TENTATIVA ANTERIOR FOI REPROVADA PELO CÓDIGO (corrija e devolva o pacote completo de novo):"] + [f"- {d['campo']}: {d.get('motivo') or d.get('msg', '')}" for d in retry]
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


def _spec_versao(spec_path: Path) -> str:
    pai = spec_path.parent.name
    return pai if re.fullmatch(r"([a-z]|v\d+)", pai) else ""


def _base_de(spec: dict, spec_path: Path) -> dict:
    from factories.edit.api import post
    from core.hashing import sha1_file
    return {"versao": _spec_versao(spec_path), "clip_json": spec_path.name, "clip_json_sha1": sha1_file(spec_path),
            "texto_sha1": post.texto_sha1(spec), "campos_sha1": post.campos_sha1(spec), "trechos": post.trechos(spec)}


def _post_result(post: dict, info: dict, clip_folder: Path, spec_path: Path, cid: str, req0: int, session_reqs: int) -> dict:
    from factories.edit.api import post_io
    md_path = clip_folder / "post.md"
    origem = post.get("origem") or {}
    src = info.get("pk") or {}
    pk = {"titles": src.get("titles") or [post.get("titulo", ""), *(post.get("titulos_alt") or [])],
          "cta_question": src.get("cta_question") or (post.get("cta") or {}).get("pergunta", ""),
          "tags": src.get("tags") or list(post.get("tags_yt") or []),
          "caption_short": src.get("caption_short") or post.get("legenda_curta", ""),
          "youtube_description": src.get("youtube_description") or post.get("descricao_yt", ""),
          "keywords": src.get("keywords") or list(post.get("tags_yt") or []),
          "hashtags": src.get("hashtags") or list(post.get("hashtags") or []),
          "avisos": info.get("avisos", []), "descartes": info.get("descartes", []),
          "clip": cid, "spec": spec_path.name, "model": origem.get("modelo", ""), "generated": origem.get("em", ""),
          "requisicoes": session_reqs - req0, "prompt": origem.get("prompt", "creator_v2")}
    pk["md"], pk["pacote"] = str(md_path), str(post_io.post_path(clip_folder))
    pk["requisicoes_nesta_execucao"] = session_reqs - req0
    return pk


def _fallback_deterministico(c: Campaign, spec: dict, spec_path: Path, clip_folder: Path, existente: dict | None,
                             words: list[dict] | None = None, episode: str = "episodio", log=print) -> dict:
    """Semeia post/1 determinístico (seo.compose + post.seed). Fallback quando a IA falha/indisponível."""
    from factories.edit.api import post, recipe as R
    from core.policy import FilePolicy
    from core.hashing import sha1_file
    policy = FilePolicy().load(c)
    recipe = R.load(spec["recipe"]) if spec.get("recipe") else {}
    base = {"versao": _spec_versao(spec_path), "clip_json": spec_path.name, "clip_json_sha1": sha1_file(spec_path)}
    creditos = copy.deepcopy((existente or {}).get("creditos") or [])
    if words is None:
        try:
            from factories.edit.api import resolve as RS
            words = RS.load_words(c, spec.get("episode") or episode)
        except Exception:
            words = []
    semeado = post.seed(spec, policy, words=list(words or []), creditos=creditos, base=base,
                        agora=datetime.now().isoformat(timespec="seconds"), recipe=recipe, gerado_por="render")
    achados = post.validate(semeado, policy)
    erros = [a for a in achados if a.get("nivel") == "ERRO"]
    if erros:
        raise SystemExit(f"post determinístico reprovado pelo validate: {[e.get('codigo') for e in erros]}")
    log(f"[post-fallback] {spec.get('id', spec_path.stem)}: post semeado deterministicamente (origem=render)")
    return semeado


def _ai_generate(c: Campaign, cid: str, spec: dict, spec_path: Path, clip_folder: Path, episode: str,
                 client, catalog, run_dir: Path, log, existente: dict | None) -> tuple[dict, dict]:
    """Gera post/1 via IA (creator/postpack). Retorna (novo_post, info). Levanta em falha."""
    from factories.edit.api import post, recipe as R
    from core.policy import FilePolicy
    ctx = make.make_ctx(c, client, catalog, run_dir, spec.get("episode") or episode)
    recipe = R.load(spec["recipe"])
    env = PostEnv(ctx, spec, recipe)
    mp = make.load_episode_map(c, run_dir)
    t0, t1 = min(a for a, _ in env.segs), max(b for _, b in env.segs)
    stories = seo.stories_overlapping(env.idx, (mp or {}).get("stories") or [], t0, t1)
    ev = seo.evidence_tokens(env.played, stories, mp, campaign_cfg.load(c), t0, t1, env.idx)
    policy = FilePolicy().load(c)
    creditos = copy.deepcopy((existente or {}).get("creditos") or [])
    base = _base_de(spec, spec_path)
    retry, pk, model, novo = None, {}, "", None
    for tentativa in (1, 2):
        res = ctx.ask("creator", "creator", user_message(env, spec, mp, stories, retry), _validate, task="post")
        model = res.model
        raw = next(x for x in res.data["packages"] if isinstance(x, dict) and x.get("id") == "post")
        pk = clean(raw, env, ev)
        if pk["youtube_description"] and pk["titles"] and pk["caption_short"]:
            origem = {"gerado_por": "ia", "modelo": model, "prompt": "creator_v2",
                      "em": datetime.now().isoformat(timespec="seconds"), "run": run_dir.name}
            cand = post.to_post(pk, spec, policy, creditos=creditos, base=base, origem=origem)
            erros = [a for a in post.validate(cand, policy) if a["nivel"] == "ERRO"]
            if not erros:
                novo = cand
                break
            retry = [{"campo": a["caminho"], "msg": a["msg"]} for a in erros]
            pk["descartes"] += retry
        else:
            bad = [d for d in pk["descartes"] if d["campo"] in ("youtube_description", "caption_short", "title")]
            retry = bad or [{"campo": "pacote", "motivo": "título, legenda curta ou descrição vazios"}]
        log(f"[{cid}] tentativa {tentativa} reprovada no código: {[d['campo'] for d in retry]}")
    if novo is None:
        raise SystemExit(f"{cid}: pacote de postagem reprovado pelo código (validate post/1) após 1 reparo: "
                         f"{[d['campo'] for d in retry or []]}; _fontes/post.yaml NÃO foi gravado")
    info = {"avisos": pk.get("avisos", []), "descartes": pk.get("descartes", []), "model": model,
            "prompt": "creator_v2", "via": "ia", "pk": pk}
    return novo, info


def run(c: Campaign, cid: str, spec_name: str, regen: bool, client, catalog, run_dir: Path, episode: str = "episodio", log=print) -> dict:
    from factories.edit.api import post, post_io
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
    try:
        cr = parse_clip_ref(c.root, cid)
    except SystemExit as e:
        raise SystemExit(f"{cid}: {e}")
    clip_folder = clip_dir(c, cr.folder.name)
    md_path = clip_folder / "post.md"
    req0 = client.budget.session
    existente = post_io.load_post(clip_folder)
    if existente is not None and not regen:
        origem_ex = existente.get("origem") or {}
        if origem_ex.get("gerado_por") == "usuario" or post.conteudo_sha1(existente) != origem_ex.get("conteudo_sha1"):
            raise SystemExit(f"{cid}: _fontes/post.yaml tem origem 'usuario' ou foi editado à mão (conteudo_sha1 diverge); "
                             "para ajuste autoral sem regenerar o texto use "
                             "`clippia post-build --campaign <c> --clip <C##> --titulo '<novo>' --visibilidade public` "
                             "(recomputa conteudo_sha1 e re-deriva o post.md); --regen sobrescreve tudo via IA")
        if origem_ex.get("gerado_por") == "ia":
            post_io.write_md(clip_folder, existente)
            log(f"[{cid}] post.yaml existente (origem ia) em {post_io.post_path(clip_folder)} (use --regen para refazer; 0 requisição)")
            runfile = run_dir / f"post-{cid}.json"
            extra = read_json(runfile) if runfile.exists() else {}
            pk = _post_result(existente, {"avisos": extra.get("avisos", []), "descartes": extra.get("descartes", [])},
                              clip_folder, spec_path, cid, req0, client.budget.session)
            pk["requisicoes_nesta_execucao"] = client.budget.session - req0
            return pk

    ai_erro = None
    try:
        novo, info = _ai_generate(c, cid, spec, spec_path, clip_folder, episode, client, catalog, run_dir, log, existente)
    except SystemExit as e:
        if "reprovado pelo código" in str(e) and "após 1 reparo" in str(e):
            raise  # contrato: falha de validação após reparo
        ai_erro = e
    except Exception as e:
        ai_erro = e

    if ai_erro is not None:
        # IA indisponível/erro de runtime: fallback determinístico (não trava o fluxo).
        log(f"[{cid}] IA indisponível para post ({type(ai_erro).__name__}); fallback determinístico: {ai_erro}")
        novo = _fallback_deterministico(c, spec, spec_path, clip_folder, existente, words=None,
                                        episode=spec.get("episode") or episode, log=log)
        info = {"avisos": [f"fallback_deterministico: {type(ai_erro).__name__}: {ai_erro}"], "descartes": [], "model": "", "prompt": "", "via": "deterministico"}

    from factories.edit.api import post_io
    pacote = post_io.save_post(clip_folder, novo)
    post_io.write_md(clip_folder, novo)
    run_dir.mkdir(parents=True, exist_ok=True)
    write_json(run_dir / f"post-{cid}.json", {"descartes": info.get("descartes", []), "avisos": info.get("avisos", []),
                                               "via": info.get("via", "ia")}, indent=1)
    pk = _post_result(novo, info, clip_folder, spec_path, cid, req0, client.budget.session)
    pk["md"], pk["pacote"] = str(md_path), str(pacote)
    pk["requisicoes_nesta_execucao"] = client.budget.session - req0
    return pk
