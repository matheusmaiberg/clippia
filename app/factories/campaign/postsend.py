"""`clippia post-send`: agenda um clipe no Postiz via CLI `postiz`. Sem --confirm é DRY-RUN (nada de upload nem posts:create).
`clippia postiz-accounts`: inventário SOMENTE LEITURA dos grupos/contas do Postiz (geral ou por campanha).

Grupo da campanha: `postiz.group` (id ou nome) em campanha.json; sem ele, casa pelo nome do influenciador.
Plataformas: --platforms, ou `postiz.platforms` em campanha.json, ou vazio = todas as suportadas e conectadas no grupo.

Nunca lê nem imprime env vars do Postiz (o binário as lê sozinho). Subprocesso e espera são trocáveis (RUN/SLEEP) para teste."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

RUN = subprocess.run
SLEEP = time.sleep
PLATAFORMAS = ("youtube", "tiktok", "instagram", "facebook", "x")   # contrato post/1 + fallback de legenda curta
COMENTARIO_FIXADO = ("youtube", "instagram")                        # plataformas que aceitam o 2º -c (comentário)


def _comando(exe: str) -> list[str]:
    """No Windows o `postiz` é um shim `.cmd` (pnpm) que o cmd.exe usa para quebrar aspas e espaços do `--settings` JSON: chama o `node` direto no `index.js` que o shim aponta."""
    if exe.lower().endswith(".cmd") and Path(exe).is_file() and shutil.which("node"):
        m = re.search(r'"%~dp0[\\/]([^"]+index\.js)"', Path(exe).read_text(encoding="utf-8", errors="replace"))
        if m and (Path(exe).parent / m.group(1)).is_file():
            return [shutil.which("node"), str(Path(exe).parent / m.group(1))]
    return [exe]


def _postiz(*args: str):
    exe = shutil.which("postiz") or "postiz"
    return RUN([*_comando(exe), *args], capture_output=True, text=True, encoding="utf-8", timeout=600)


def _json(txt: str):
    """Saída do postiz: cabeçalho emoji + JSON. Pega do primeiro { ou ["""
    i = min([k for k in (txt.find("{"), txt.find("[")) if k >= 0], default=-1)
    if i < 0:
        raise SystemExit("postiz não devolveu JSON")
    return json.loads(txt[i:])


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def _quando(raw: str) -> str:
    m = re.fullmatch(r"\+(\d+)([mh])", raw or "+12m")
    if m:
        d = datetime.now(timezone.utc) + timedelta(**{"minutes" if m[2] == "m" else "hours": int(m[1])})
    else:
        d = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        d = d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _upload(mp4: Path) -> str:
    for n in (1, 2, 3):
        p = _postiz("upload", str(mp4))
        try:
            r = _json(p.stdout or "") if p.returncode == 0 else {}
        except (SystemExit, ValueError):
            r = {}
        if r.get("path") and r.get("status", "ready") == "ready":
            return r["path"]
        if n < 3:
            SLEEP(5 * n)
    raise SystemExit("upload falhou 3x (sem path/status ready)")


def _cfg_postiz(c) -> dict:
    """Bloco `postiz` de campanha.json ({} se não houver)."""
    from core.atomicio import read_json
    get = getattr(c, "config", None)
    if not callable(get):
        return {}
    p = get("campanha.json")
    cfg = read_json(p) if p.exists() else {}
    return cfg.get("postiz") or {}


def _campanha_cfg(c) -> dict:
    """campanha.json inteiro ({} se não houver) — mesma fonte de `_cfg_postiz`/`FilePolicy`."""
    from core.atomicio import read_json
    get = getattr(c, "config", None)
    if not callable(get):
        return {}
    p = get("campanha.json")
    return read_json(p) if p.exists() else {}

def _credito_nome(cfg: dict, policy) -> str:
    """Nome do crédito genérico da campanha (sem prefixo "Credit:"): campo explícito; senão o cabeçalho do `perfil`
    (antes do parêntese/travessão), só quando a campanha tem hashtags_base. "" = nenhum crédito."""
    for k in ("credito_post", "post_credit", "credit", "credito"):
        v = cfg.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip().removeprefix("Credits:").removeprefix("Credit:").strip()
    if not getattr(policy, "hashtags_base", ()):
        return ""
    perfil = str(cfg.get("perfil") or "").split(" (")[0]
    perfil = re.split(r"\s[—–-]\s", perfil, maxsplit=1)[0].strip()
    return perfil if perfil and len(perfil) <= 80 else ""

def _linhas_finais(desc: str, episodio_url: str, credito_nome: str) -> str:
    """Acrescenta CTA do episódio completo e crédito à descrição do YouTube (antes da linha final de hashtags, se houver)."""
    adds = []
    url = (episodio_url or "").strip()
    if url and url not in desc:
        adds.append(f"Watch the full episode: {url}")
    if credito_nome and f"Credit: {credito_nome}" not in desc and f"Credits: {credito_nome}" not in desc:
        adds.append(f"Credit: {credito_nome}")
    if not adds:
        return desc
    linhas = desc.rstrip("\n").split("\n")
    ultima = linhas[-1]
    if ultima.strip() and all(w.startswith("#") for w in ultima.split()):
        corpo = "\n".join(linhas[:-1]).rstrip("\n")
        return (corpo + "\n\n" if corpo else "") + "\n".join(adds) + "\n\n" + ultima
    return desc.rstrip("\n") + "\n\n" + "\n".join(adds)

def _de_post1(d: dict, plats) -> dict:
    """Textos por plataforma a partir de um dict post/1 (efetivo; título base p/ tiktok/facebook)."""
    from factories.edit import post as P
    out = {}
    for pl in plats:
        e = P.efetivo(d, pl)
        if pl == "youtube":
            out[pl] = {"texto": e["descricao"], "titulo": e["titulo"], "tags": list(e.get("tags") or [])}
        elif pl == "x":
            out[pl] = {"texto": e["texto"], "titulo": d["titulo"]}
        else:
            out[pl] = {"texto": e["legenda"], "titulo": d["titulo"]}
    return out


def _textos(c, folder: Path, plats, version_dir: Path | None = None) -> tuple[dict, str, list]:
    """-> (texto por plataforma, pergunta fixada, erros). post/1 (`post.json`) usa efetivo+validate; senão o pacote do swarm (`*.post.json`).
    Com `version_dir`, nunca busca texto em outra versão do clipe."""
    from factories.edit import post as P
    from core.policy import FilePolicy
    pol = FilePolicy().load(c)
    fx = version_dir if version_dir is not None else folder / "_fontes"
    p1 = fx / "post.json" if version_dir is not None else (next(iter(sorted(fx.rglob("post.json"))), None) if fx.is_dir() else None)
    if p1 is not None and not p1.is_file():
        p1 = None
    if p1:
        d = json.loads(p1.read_text(encoding="utf-8"))
        erros = [f["msg"] for f in P.validate(d, pol) if f["nivel"] == "ERRO"]
        return _de_post1(d, plats), d["cta"]["pergunta"], erros
    pk = next(iter(sorted(fx.glob("*.post.json") if version_dir is not None else fx.rglob("*.post.json"),
                          key=lambda f: f.stat().st_mtime, reverse=True)), None) if fx.is_dir() else None
    if not pk:
        # Sem arquivo de texto na versão (render não semeia post.json): deriva com o MESMO gerador
        # determinístico do post.md (seed do módulo post) a partir do spec DESTA versão — funciona p/ versões
        # já renderizadas sem backfill. Valida igual ao branch post/1.
        from core.cliplayout import read_spec as _read_spec_cp, spec_sha1 as _spec_sha1_cp, spec_files as _spec_files_cp
        spec_path = None
        if version_dir is not None:
            _cand = fx / "clip.yaml" if (fx / "clip.yaml").is_file() else fx / "clip.json"
            spec_path = _cand if _cand.is_file() else None
        elif fx.is_dir():
            _achados = _spec_files_cp(fx)
            spec_path = _achados[0] if _achados else None
        if spec_path is None or not spec_path.is_file():
            raise SystemExit(f"sem post.json, *.post.json nem clip.yaml/clip.json p/ derivar em {fx} (rode `clippia swarm post` ou `post-seo`)")
        spec = _read_spec_cp(spec_path)
        cfg = _campanha_cfg(c)
        from core.cliplayout import read_recipe_snapshot as _read_snap_cp
        recipe = _read_snap_cp(spec_path.parent) or {}
        vname = spec_path.parent.name
        d = P.seed(spec, pol, words=[], creditos=[],
                   base={"versao": vname if re.fullmatch(r"[a-z]|v\d+", vname) else "",
                         "clip_json": spec_path.name, "clip_json_sha1": _spec_sha1_cp(spec_path)},
                   agora=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), recipe=recipe)
        credito = _credito_nome(cfg, pol)
        d["descricao_yt"] = _linhas_finais(d["descricao_yt"], str(cfg.get("episodio_url") or ""), credito)
        # Texto curto ganha a MESMA linha Credit: do YouTube (antes da linha final de hashtags, senão ao fim — padrão de `_com_creditos` do seed); sem crédito, idêntico ao atual.
        d["legenda_curta"] = _linhas_finais(d["legenda_curta"], "", credito)
        erros = [f["msg"] for f in P.validate(d, pol) if f["nivel"] == "ERRO"]
        return _de_post1(d, plats), d["cta"]["pergunta"], erros
    d = json.loads(pk.read_text(encoding="utf-8"))
    tags = [k if isinstance(k, str) else k.get("kw", "") for k in d.get("keywords", [])]
    out = {}
    for pl in plats:
        settings = (d.get("platform_settings") or {}).get(pl) or {}
        if pl == "youtube":
            out[pl] = {"texto": d["youtube_description"], "titulo": d["titles"][0], "tags": tags, "settings": settings}
        else:
            out[pl] = {"texto": d["caption_short"], "titulo": d["titles"][0], "settings": settings}
    erros = [f"falta #{h} em {pl}" for h in pol.hashtags_base for pl, v in out.items()
             if not re.search(r"(?<![\w/#])#" + re.escape(h) + r"(?!\w)", v["texto"], re.I)]
    return out, d.get("cta_question", ""), erros


def _grupos():
    """Grupos (customers) do Postiz, normalizados para {id, name}."""
    p = _postiz("integrations:groups")
    grupos = _json(p.stdout or "")
    return [{"id": str(g.get("id", "")), "name": str(g.get("name", ""))} for g in (grupos or []) if isinstance(g, dict)]


def _customer_id(c) -> str:
    """Id do grupo do Postiz: `postiz.group` de campanha.json (id ou nome) ou, sem ele, o nome do influenciador."""
    grupos = _grupos()
    g = str(_cfg_postiz(c).get("group") or "").strip()
    if g:
        matches = [x for x in grupos if x["id"] == g or _norm(x["name"]) == _norm(g)]
        if not matches:
            raise SystemExit(f"postiz.group {g!r} de campanha.json não bate com nenhum grupo do Postiz; use --integration <id>")
    else:
        nome = str(getattr(c, "influenciador", "") or "").strip()
        if not nome:
            raise SystemExit("campanha não tem influenciador (c.influenciador vazio) e campanha.json não tem postiz.group; use --integration <id>")
        marca = _norm(nome)
        matches = [x for x in grupos if _norm(x["name"]) == marca]
        if not matches:
            raise SystemExit(f"nenhum grupo do Postiz bate com o influenciador '{nome}'; configure postiz.group em campanha.json ou use --integration <id>")
    if len(matches) > 1:
        detalhes = ", ".join(f"'{x['name']}' (id={x['id']})" for x in matches)
        raise SystemExit(f"ambiguidade no grupo do Postiz: {len(matches)} grupos batem ({detalhes}); use --integration <id>")
    return matches[0]["id"]


def _canais(a, c) -> dict:
    """-> {integration_id: plataforma} a postar."""
    ids = [i for i in (a.integration or "").split(",") if i]
    if ids:
        lista = _json(_postiz("integrations:list").stdout or "")
        sel = [i for i in lista if i["id"] in ids]
        if len(sel) != len(ids):
            raise SystemExit("--integration: id não encontrado em integrations:list")
        return {i["id"]: i["identifier"] for i in sel}
    customer_id = _customer_id(c)
    lista = _json(_postiz("integrations:list", "--group", customer_id).stdout or "")
    if not lista:
        raise SystemExit(f"nenhuma integração no grupo da campanha '{c.influenciador}' (customer_id={customer_id}); use --integration <id>")
    raw = a.platforms or ",".join(str(p) for p in (_cfg_postiz(c).get("platforms") or []))
    if not raw:    # vazio = todas as suportadas e conectadas (não desabilitadas) no grupo
        raw = ",".join(p for p in PLATAFORMAS if any((not i.get("disabled")) and i.get("identifier") == p for i in lista))
    plats = [p for p in raw.split(",") if p]
    if not set(plats) <= set(PLATAFORMAS):
        raise SystemExit(f"--platforms aceita {PLATAFORMAS}")
    if not plats:
        raise SystemExit(f"nenhuma plataforma suportada conectada no grupo da campanha '{c.influenciador}'; use --platforms ou --integration")
    out = {}
    for pl in plats:
        cand = [i for i in lista if not i.get("disabled") and i["identifier"] == pl]
        if len(cand) != 1:
            raise SystemExit(f"{pl}: {len(cand)} canais no grupo da campanha '{c.influenciador}'; use --integration <id>")
        out[cand[0]["id"]] = pl
    return out


def _settings(pl: str, t: dict, vis: str) -> dict:
    """Settings completos por plataforma; o pacote pode sobrescrever/acrescentar campos aceitos pelo Postiz."""
    custom = t.get("settings") or {}
    if pl == "youtube":
        base = {"title": t["titulo"][:100], "type": vis, "selfDeclaredMadeForKids": "no",
                "tags": [{"value": k, "label": k} for k in t.get("tags", []) if k], "made_with_ai": False}
    elif pl == "instagram":
        base = {"post_type": "post", "is_trial_reel": False, "collaborators": [], "made_with_ai": False}
    elif pl == "tiktok":
        base = {"title": t["titulo"][:90], "privacy_level": "PUBLIC_TO_EVERYONE", "comment": True,
                "duet": True, "stitch": True, "autoAddMusic": "no", "brand_content_toggle": False,
                "brand_organic_toggle": False, "video_made_with_ai": False, "content_posting_method": "DIRECT_POST"}
    elif pl == "facebook":
        base = {"title": t["titulo"], "post_type": "post", "made_with_ai": False}
    else:
        base = {}
    return {**base, **custom}


def cmd_post_send(a, campanha=None) -> None:
    from core import atomicio
    from core.cliplayout import parse_clip_ref, promoted_clip
    if campanha is None:
        from core.paths import Campaign
        campanha = Campaign.find(a.campaign)
    c = campanha
    folder = parse_clip_ref(c.root, a.clip).folder
    mp4s = sorted(folder.glob("*.mp4"), key=lambda m: m.stat().st_mtime)
    if not mp4s:
        raise SystemExit(f"sem mp4 em {folder}")
    promoted = promoted_clip(folder)
    promoted_dir = promoted[0].parent if promoted else None
    pf = promoted_dir / "preflight.md" if promoted_dir and (promoted_dir / "preflight.md").is_file() else None
    if pf is None:
        pf = next(iter(sorted(folder.rglob("preflight.md"), key=lambda f: f.stat().st_mtime, reverse=True)), None)
    pf_erros = re.findall(r"^- \*\*ERRO\*\* (.+)$", pf.read_text(encoding="utf-8"), re.M) if pf else []
    if pf_erros and not a.ignore_preflight:
        raise SystemExit(f"pré-voo com ERRO em {pf}: corrija antes de postar")
    for e in pf_erros:
        print(f"[pré-voo ignorado por decisão do usuário] {e[:160]}")
    canais = _canais(a, c)
    plats = [p for p in PLATAFORMAS if p in canais.values()]
    textos, pergunta, erros = _textos(c, folder, plats, version_dir=promoted_dir)
    if erros:
        raise SystemExit("texto reprovado: " + "; ".join(erros[:5]))
    data = _quando(a.when)
    reg_p = c.interno / "postiz" / f"{a.clip.upper()}.json"
    reg = json.loads(reg_p.read_text(encoding="utf-8")) if reg_p.exists() else {"clip": a.clip.upper(), "posts": []}
    ja = {p["integracao"] for p in reg["posts"]}
    if ja & set(canais) and not a.again:
        raise SystemExit(f"já postado em {sorted(ja & set(canais))}; use --again para repostar")
    vis = "private" if a.private else "public"      # decisão do usuário 2026-12-10: tudo público; `--private` só por pedido
    if promoted:
        if promoted[2] is None:
            raise SystemExit(f"MP4 promovido não encontrado para a versão {promoted_dir.name} em {folder}")
        mp4 = promoted[2]
    else:
        mp4 = mp4s[-1]                         # legado sem saida.json
    for iid, pl in canais.items():
        t = textos[pl]
        extra = f" título={t['titulo'][:100]!r} visibilidade={vis}" if pl == "youtube" else ""
        print(f"[{'POSTAR' if a.confirm else 'DRY-RUN'}] {pl} id={iid} data={data}{extra}\n  arquivo: {mp4}\n  texto: {t['texto']}\n  comentário fixado: {pergunta}")
    if not a.confirm:
        print("DRY-RUN: nada enviado. Use --confirm para postar.")
        return
    url = _upload(mp4)
    for iid, pl in canais.items():
        t = textos[pl]
        st = _settings(pl, t, vis)
        cmd = ["posts:create", "-c", t["texto"], "-m", url] \
            + (["-c", pergunta] if pergunta and pl in COMENTARIO_FIXADO else []) \
            + ["-i", iid, "-s", data, "-t", "schedule"] \
            + (["--settings", json.dumps(st)] if st else [])
        p = _postiz(*cmd)
        if p.returncode != 0:
            raise SystemExit(f"posts:create falhou em {pl}: {(p.stderr or p.stdout or '')[-300:]}")
        try:
            resp = _json(p.stdout or "")
        except (SystemExit, ValueError):
            resp = {}
        reg["posts"].append({"integracao": iid, "plataforma": pl, "data": data, "midia": url, "visibilidade": vis if pl == "youtube" else "", "resposta": resp, **({"preflight_ignorado": pf_erros, "ignorado_em": datetime.now().isoformat(timespec="seconds")} if pf_erros else {})})
        atomicio.write_json(reg_p, reg, indent=2)
        print(f"agendado {pl} -> {reg_p}")


def _linha_integracao(i: dict) -> str:
    estado = "off" if i.get("disabled") else "on "
    return f"    [{estado}] {str(i.get('identifier', '?')):10} {i.get('name', '')} <{i.get('profile', '')}> id={i.get('id')}"


def cmd_postiz_accounts(a, campanha=None) -> None:
    """Inventário SOMENTE LEITURA: grupos do Postiz e, com --campaign, as contas do grupo resolvido da campanha."""
    if a.campaign:
        from core.paths import Campaign
        c = campanha if campanha is not None else Campaign.find(a.campaign)
        gid = _customer_id(c)
        gname = next((g["name"] for g in _grupos() if g["id"] == gid), "?")
        lista = _json(_postiz("integrations:list", "--group", gid).stdout or "")
        print(f"campanha: {c.name} (influenciador: {c.influenciador or '-'})")
        print(f"grupo postiz: {gname} ({gid})")
        for i in lista:
            print(_linha_integracao(i))
        if not lista:
            print("  (nenhuma integração neste grupo)")
        return
    print("grupos do Postiz:")
    for g in _grupos():
        lista = _json(_postiz("integrations:list", "--group", g["id"]).stdout or "")
        print(f"  {g['name']} ({g['id']}): {len(lista)} integração(ões)")
        for i in lista:
            print(_linha_integracao(i))


def add_parser(sub) -> None:
    p = sub.add_parser("post-send", help="agenda o clipe no Postiz (DRY-RUN sem --confirm)")
    p.add_argument("--campaign", required=True)
    p.add_argument("--clip", required=True)
    p.add_argument("--episode", default="")
    p.add_argument("--platforms", default="", help=f"vírgula: {','.join(PLATAFORMAS)}; vazio = postiz.platforms da campanha ou todas as suportadas conectadas no grupo")
    p.add_argument("--integration", default="", help="ids de integração separados por vírgula (pula a resolução de grupo)")
    p.add_argument("--when", default="+12m", help="+Nm/+Nh a partir de agora ou ISO 8601")
    p.add_argument("--public", action="store_true", help="(padrão desde 2026-12-10; mantido por compatibilidade)")
    p.add_argument("--private", action="store_true", help="YouTube privado")
    p.add_argument("--confirm", action="store_true")
    p.add_argument("--again", action="store_true")
    p.add_argument("--ignore-preflight", action="store_true", help="posta mesmo com ERRO no pré-voo (só por decisão explícita do usuário; fica registrado)")
    p.set_defaults(fn=cmd_post_send)
    q = sub.add_parser("postiz-accounts", help="lista grupos e contas conectadas do Postiz (somente leitura)")
    q.add_argument("--campaign", default="", help="com campanha: resolve o grupo dela e lista as contas; sem: lista todos os grupos")
    q.set_defaults(fn=cmd_postiz_accounts)
