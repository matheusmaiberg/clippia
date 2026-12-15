"""`clippia post-send`: agenda um clipe no Postiz via CLI `postiz`. Sem --confirm é DRY-RUN (nada de upload nem posts:create).
`clippia postiz-accounts`: inventário SOMENTE LEITURA dos grupos/contas do Postiz (geral ou por campanha).
`clippia contentrewards`: coletor dos links públicos pós-envio (posts:list) para o cadastro
no Content Rewards até envio+30min; com --submit submete via API dentro da página logada
(factories/campaign/crsubmit.py, perfil Edge dedicado; login único manual com --login).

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

from factories.campaign import contentrewards as _CRN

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


# Núcleo CR em factories/campaign/contentrewards.py; daqui só o adapter CLI
# (Postiz via _postiz/RUN, argv/flags, prints) e os seams/aliases _cr_* abaixo.
CR_PRAZO_MIN = _CRN.CR_PRAZO_MIN
CR_ESPERA_PADRAO_S = _CRN.CR_ESPERA_PADRAO_S
CR_INTERVALO_PADRAO_S = _CRN.CR_INTERVALO_PADRAO_S
CR_VIDEO_ID = _CRN.CR_VIDEO_ID
CR_SUBMIT = None   # seam de teste: callable(cid, itens, **kw) -> {plano, resultados}; None = crsubmit real
CR_LOGIN = None    # seam de teste: callable(cid, **kw) -> bool


def _cr_submeter_real(cid, itens, **kw):
    return _CRN.submeter(cid, itens, **kw)


def _cr_login_real(cid, **kw):
    return _CRN.login(cid, **kw)


def _cr_perfil(a) -> Path:
    """Perfil persistente do Edge dedicado ao Content Rewards (login único do usuário)."""
    return _CRN.perfil_padrao(str(getattr(a, "cr_profile", "") or ""))


def _cr_id_yaml(c) -> str:
    """`external_id` (id direto, preferido) ou UUID de `url` em documentos/campanha.yaml; ausente/ilegível/sem url = "" (segue p/ o próximo fallback)."""
    get = getattr(c, "documento", None)
    if callable(get):
        p = Path(get("campanha.yaml"))
    elif getattr(c, "root", None):
        p = Path(c.root) / "documentos" / "campanha.yaml"
    elif getattr(c, "documentos", None):
        p = Path(c.documentos) / "campanha.yaml"
    else:
        return ""
    return _CRN.id_do_campanha_yaml(p)


def _cr_campaign_id(a, c) -> str:
    """Resolução do UUID: --campaign-id > documentos/campanha.yaml (external_id/url) > contentrewards.* em campanha.json."""
    flag = str(getattr(a, "campaign_id", "") or "").strip()
    if flag:      # curto-circuito como antes: flag vence sem ler yaml/json (nem que estejam ilegíveis)
        return flag
    root = getattr(c, "root", None)
    if root is not None:
        return _CRN.resolver_campaign_id(Path(root), flag, campanha_json=_campanha_cfg(c))
    return _CRN._id_final(flag, _cr_id_yaml(c), _campanha_cfg(c))


_cr_dt = _CRN.parse_dt
_cr_deadline = _CRN.prazo_de
_cr_post_id = _CRN.post_id
_cr_url = _CRN.url_publica


def _cr_missing_url(post_id: str):
    """Fallback somente-leitura: `posts:missing` (conteúdo do provedor para post sem
    release ID). Devolve a 1ª URL http encontrada na resposta, ou None."""
    if not post_id:
        return None
    try:
        p = _postiz("posts:missing", post_id)
        if p.returncode != 0:
            return None
        achados = _json(p.stdout or "")
    except (SystemExit, ValueError):
        return None

    def busca(x):
        if isinstance(x, dict):
            for k in ("releaseURL", "url", "link", "permalink", "href"):
                v = x.get(k)
                if isinstance(v, str) and v.startswith("http"):
                    return v
            for v in x.values():
                r = busca(v)
                if r:
                    return r
        elif isinstance(x, list):
            for v in x:
                r = busca(v)
                if r:
                    return r
        return None

    return busca(achados)


_cr_plataforma = _CRN.estado_plataforma


def _cr_listar(reg_posts: list) -> list:
    """posts:list (somente leitura) na janela do envio gravado (+-2 dias); sem data, janela padrão do CLI."""
    datas = [d for d in (_cr_dt(p.get("data")) for p in reg_posts) if d is not None]
    args = ["posts:list"]
    if datas:
        fmt = lambda d: d.strftime("%Y-%m-%dT%H:%M:%S.000Z")  # noqa: E731
        args += ["--startDate", fmt(min(datas) - timedelta(days=2)), "--endDate", fmt(max(datas) + timedelta(days=2))]
    p = _postiz(*args)
    if p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout or "posts:list falhou")[-300:])
    data = _json(p.stdout or "")
    if isinstance(data, dict):
        return [i for i in (data.get("posts") or []) if isinstance(i, dict)]
    return [i for i in (data or []) if isinstance(i, dict)]


_cr_item = _CRN.item_correspondente


def _cr_coletar(reg_posts: list, wait_s: int, intervalo_s: int, tiktok_url: str) -> tuple:
    """Polling curto até publicar ou --wait acabar (nunca infinito); ERROR é terminal e não queima o wait.
    -> (plataformas {pl: dict}, pendentes {pl: motivo}). Adapter fino sobre o núcleo:
    `consultar`/`missing_url` são o Postiz real (`_postiz` via RUN) e `dormir` é o SLEEP do módulo."""
    coletado = _CRN.coletar(reg_posts, consultar=_cr_listar, wait_s=wait_s, intervalo_s=intervalo_s,
                             tiktok_url=tiktok_url, dormir=SLEEP, missing_url=_cr_missing_url)
    return coletado["plataformas"], coletado["pendentes"]


def cmd_contentrewards(a, campanha=None) -> dict:
    """Coletor SOMENTE LEITURA dos links públicos pós-post-send, para cadastrar no Content Rewards
    até envio+30min. Exit !=0 se restar pendente (links parciais impressos e em `dados`)."""
    from core.cliplayout import parse_clip_ref
    if campanha is None:
        from core.paths import Campaign
        campanha = Campaign.find(a.campaign)
    c = campanha
    wait_s = int(getattr(a, "wait", CR_ESPERA_PADRAO_S) or 0)
    intervalo_s = int(getattr(a, "interval", CR_INTERVALO_PADRAO_S) or 1)
    if wait_s < 0 or intervalo_s < 1:
        raise SystemExit("--wait/--interval: use --wait >=0 e --interval >=1 (segundos)")
    try:
        numero = parse_clip_ref(c.root, a.clip).number
        clip_id = f"C{numero:03d}"
    except SystemExit as e:
        if "clipe_ambiguo" in str(e):
            raise
        clip_id = str(a.clip).upper()
    reg_p = c.interno / "postiz" / f"{clip_id}.json"
    legado = c.interno / "postiz" / f"{str(a.clip).upper()}.json"
    if not reg_p.exists() and legado.exists():
        reg_p = legado
    if not reg_p.exists():
        raise SystemExit(f"sem registro post-send em {reg_p} (rode `clippia post-send --confirm` antes)")
    try:
        reg = json.loads(reg_p.read_text(encoding="utf-8"))
    except (ValueError, OSError) as e:
        raise SystemExit(f"registro post-send inválido em {reg_p}: {e}")
    reg_posts = [p for p in (reg.get("posts") or []) if isinstance(p, dict) and p.get("plataforma")]
    if not reg_posts:
        raise SystemExit(f"registro {reg_p} sem posts (nada para coletar)")
    if getattr(a, "login", False):
        cid_login = _cr_campaign_id(a, c)
        ok_login = bool(_CRN.login(cid_login, transporte=CR_LOGIN, perfil=_cr_perfil(a),
                                   timeout_s=float(getattr(a, "login_timeout", 180) or 180)))
        dados_login = {"schema": "contentrewards/1", "clip": str(a.clip).upper(), "login": ok_login,
                       "campaign_id": cid_login, "perfil": str(_cr_perfil(a))}
        if ok_login:
            print(f"OK: sessão do Content Rewards logada no perfil {_cr_perfil(a)} (campanha {cid_login}); "
                  "a submissão automática (--submit) está liberada")
            return dados_login
        print("ERRO: login não concluído dentro do prazo; refaça --login e entre com e-mail/código ou Google no navegador que abriu")
        e = SystemExit(1)
        e.dados = dados_login
        raise e
    tiktok_url = str(getattr(a, "tiktok_url", "") or "")
    coletado = _CRN.coletar(reg_posts, consultar=_cr_listar, wait_s=wait_s, intervalo_s=intervalo_s,
                             tiktok_url=tiktok_url, dormir=SLEEP, missing_url=_cr_missing_url)
    plataformas, pendentes, links = coletado["plataformas"], coletado["pendentes"], coletado["links"]
    prazo = {k: coletado[k] for k in ("envio_utc", "envio_local", "deadline_utc", "deadline_local") if k in coletado}
    dados = {"schema": "contentrewards/1", "clip": clip_id, "campanha": str(getattr(c, "name", "") or ""),
             "registro": str(reg_p), **prazo, "deadline": prazo.get("deadline_utc", ""),
             "plataformas": plataformas, "links": links, "pendentes": pendentes,
             "estado": {p: s.get("status", "") for p, s in plataformas.items()}}
    print(f"contentrewards {clip_id}: envio={prazo.get('envio_local', '?')} deadline(envio+30min)={prazo.get('deadline_local', '?')} ({prazo.get('deadline_utc', '?')})")
    for pl in sorted(plataformas):
        s = plataformas[pl]
        if s.get("url"):
            print(f"  {pl}: {s['url']}")
        else:
            print(f"  {pl}: PENDENTE {pendentes.get(pl, '')}")
    if links:
        print("links para colar no Content Rewards:")
        for pl in sorted(links):
            print(f"  {pl} {links[pl]}")
    submit = bool(getattr(a, "submit", False) or getattr(a, "dry_run", False))
    falhas_submit = []
    if submit:
        from factories.campaign import crsubmit
        cid = _cr_campaign_id(a, c)
        dados["campaign_id"] = cid
        ledger = reg.get("contentrewards_submissoes") or []
        ledger_norm = {crsubmit.normalizar_url(x.get("url", "")) for x in ledger
                       if isinstance(x, dict) and x.get("ok") and x.get("url")}
        itens = _CRN.montar_plano(coletado, cid)
        itens_tuplas = [(i["platform"], i["url"]) for i in itens]   # crsubmit.planejar fala tuplas, como sempre
        if getattr(a, "dry_run", False):
            plano = crsubmit.planejar(itens_tuplas, cid, ledger_norm=ledger_norm)
            dados["modo_submissao"] = "dry-run"
            dados["submissoes"] = [{**{k: i[k] for k in ("plataforma", "url", "acao", "motivo")}, "corpo": i["corpo"]} for i in plano]
            for i in plano:
                if i["acao"] == "submeter":
                    print(f"[DRY-RUN submit] POST {crsubmit.ORIGEM}{crsubmit.API_SUBMISSOES} {json.dumps(i['corpo'], ensure_ascii=False)} ({i['plataforma']})")
                else:
                    print(f"[DRY-RUN submit] PULAR ja_cadastrado {i['plataforma']} {i['url']}")
            print("DRY-RUN: nada enviado (submissão real só sem --dry-run).")
        else:
            dados["modo_submissao"] = "submit"
            try:
                saida = _CRN.submeter(cid, itens, transporte=CR_SUBMIT, perfil=_cr_perfil(a),
                                      headless=bool(getattr(a, "headless", False)), ledger_norm=ledger_norm)
            except Exception as exc:
                eh_login = type(exc).__name__ == "LoginNecessario" or getattr(exc, "codigo", "") == "login_necessario"
                dados["submissoes"] = []
                dados["erro_submissao"] = "login_necessario" if eh_login else str(exc)[:300]
                print(f"ERRO submissão: {exc}" + (" Rode `clippia contentrewards-links --campaign <c> --clip <C##> --login` uma vez e tente de novo." if eh_login else ""))
                e = SystemExit(1)
                e.dados = dados
                raise e
            submissoes = saida.get("resultados") or []
            dados["submissoes"] = submissoes
            for r in submissoes:
                if r.get("acao") == "pular":
                    print(f"  submit PULAR ja_cadastrado {r['plataforma']}: {r['url']}")
                elif r.get("ok"):
                    print(f"  submit OK {r['plataforma']}: id={r.get('submission_id') or '?'} http={r.get('http')} {r['url']}")
                else:
                    print(f"  submit FALHOU {r['plataforma']}: http={r.get('http')} erro={r.get('erro', '')} {r['url']}")
                    falhas_submit.append(r)
            ja_ledger = {(x.get("plataforma"), x.get("url")) for x in ledger if isinstance(x, dict)}
            n_ledger = len(ledger)
            for r in submissoes:
                if r.get("ok") and r.get("acao") == "submeter" and (r["plataforma"], r["url"]) not in ja_ledger:
                    ledger.append({"plataforma": r["plataforma"], "url": r["url"], "ok": True,
                                   "submission_id": r.get("submission_id", ""), "http": r.get("http", 0),
                                   "campaign_id": cid, "em": datetime.now(timezone.utc).isoformat(timespec="seconds")})
            if len(ledger) != n_ledger:
                reg["contentrewards_submissoes"] = ledger
                from core import atomicio
                atomicio.write_json(reg_p, reg, indent=2)
    if falhas_submit:
        print(f"ERRO: submissão falhou em {', '.join(r['plataforma'] for r in falhas_submit)} (comprovantes em dados.submissoes)")
        e = SystemExit(1)
        e.dados = dados
        raise e
    if pendentes:
        print(f"ERRO: pendente(s) ao fim do wait: {', '.join(sorted(pendentes))} — cadastre os links acima até {prazo.get('deadline_local', '?')} e trate o restante (--tiktok-url para TikTok manual)")
        e = SystemExit(1)
        e.dados = dados  # cli/output.py preserva em `dados` mesmo com exit !=0
        raise e
    if submit and not getattr(a, "dry_run", False):
        print(f"OK: links coletados e submetidos ao Content Rewards (comprovantes em dados.submissoes); deadline era {prazo.get('deadline_local', '?')}")
    elif submit:
        print(f"OK: dry-run montou as submissões; rode sem --dry-run até {prazo.get('deadline_local', '?')}")
    else:
        print(f"OK: todos os links coletados; cadastre no Content Rewards até {prazo.get('deadline_local', '?')} (ou rode com --submit)")
    return dados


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
    for nome_cr in ("contentrewards-links", "contentrewards"):
        r = sub.add_parser(nome_cr, help="coleta os links públicos pós-envio (somente leitura) para cadastrar no Content Rewards em até 30min")
        r.add_argument("--campaign", required=True)
        r.add_argument("--clip", required=True, help="ex.: C005, 005 ou 5 (lê .clippia/postiz/C##.json da campanha)")
        r.add_argument("--wait", type=int, default=CR_ESPERA_PADRAO_S, help=f"segundos de polling até publicar (padrão {CR_ESPERA_PADRAO_S}; 0 = uma consulta)")
        r.add_argument("--interval", type=int, default=CR_INTERVALO_PADRAO_S, help=f"intervalo do polling em segundos (padrão {CR_INTERVALO_PADRAO_S})")
        r.add_argument("--tiktok-url", default="", help="link manual do TikTok publicado fora do Postiz (TikTok Studio) — resolve a pendência tiktok")
        r.add_argument("--submit", action="store_true", help="após coletar, submete cada link publicado no Content Rewards pela API dentro da página logada (perfil Edge dedicado; sem IA no loop)")
        r.add_argument("--dry-run", action="store_true", help="com --submit (ou sozinho): só monta e imprime os POSTs que seriam enviados, sem submeter")
        r.add_argument("--campaign-id", default="", help="UUID da campanha no Content Rewards (ou documentos/campanha.yaml: external_id/url, ou contentrewards.campaign_id/.url em campanha.json)")
        r.add_argument("--login", action="store_true", help="login ÚNICO manual: abre o perfil Edge dedicado na campanha e espera você entrar (e-mail/Google) até --login-timeout")
        r.add_argument("--login-timeout", type=int, default=180, help="segundos esperando o login manual (padrão 180)")
        r.add_argument("--headless", action="store_true", help="submissão sem janela visível (exige login já feito no perfil)")
        r.add_argument("--cr-profile", default="", help="perfil do navegador dedicado (padrão: .clippia/edge-cr-profile do repo)")
        r.set_defaults(fn=cmd_contentrewards)
