"""`clippia post-send`: agenda um clipe no Postiz via API HTTP (1 POST /public/v1/posts com todas as integrações do grupo; fallback nomeado p/ CLI `postiz` quando a API recusa) ou cria rascunho com `--draft`. Sem --confirm é DRY-RUN (nada de upload nem criação).
`clippia postiz-accounts`: inventário SOMENTE LEITURA dos grupos/contas do Postiz (geral ou por campanha).
`clippia contentrewards`: coletor dos links públicos pós-envio (posts:list) para o cadastro
no destino da campanha até envio+30min; com --submit roteia por destino (url/source em
campanha.yaml/campanha.json): Content Rewards via API dentro da página logada
(factories/campaign/crsubmit.py), Whop/Reach via DOM na página da campanha
(factories/campaign/whopsubmit.py); origem padrão = Edge pessoal via extensão browse
(modo profile/CDP só opt-in legado), login único manual no site do destino.

Postagem (métodos): TikTok vai ao navegador (método 2, Edge pessoal/browse,
`factories/campaign/browserpost.py`) porque o app do Postiz não está aprovado
(`--no-tiktok-browser` desliga); YouTube/Instagram/Facebook/X vão ao Postiz
primeiro e, só em recusa/falha clara do Postiz, ao fallback browser 1x
(nunca em criação ambígua `postiz_ambiguo`; `--no-browser-fallback` desliga).
Com --confirm, TikTok(browser) ∥ bloco Postiz rodam em trilhas paralelas
(futures, sem sessão compartilhada; `--no-parallel` sequencial,
`--parallel-timeout <s>` timeout nomeado sem retry). Dedupe estrito por
plataforma: quem publicou, o outro método não toca. Sem --confirm é
dry-run nos dois comandos (imprime plataforma->método, trilhas e fallback
previstos; nada abre navegador nem sobe mídia).

Grupo da campanha: `postiz.group` (id ou nome) em campanha.json; sem ele, `postiz_groups` de settings/campaigns.yaml
(apelido -> grupo); sem nenhum dos dois, casa pelo nome do influenciador.
Arquivo por plataforma: `--versions youtube=n,tiktok=o` resolve o MP4 de `_fontes/<letra>/` (saida.json) por
plataforma; plataforma fora do mapa cai na versão promovida (comportamento legado, retrocompatível).
Sem post.json nem *.post.json na versão, os textos são derivados na hora do envio com o gerador determinístico
`seed` (factories/edit/post.py) a partir do clip.json da versão + campanha.json (hashtags_base, episodio_url, crédito).
Plataformas: --platforms, ou `postiz.platforms` em campanha.json, ou vazio = todas as suportadas e conectadas no grupo.

API (docs.postiz.com/public-api): base self-hosted `{POSTIZ_API_URL}/public/v1` (default `https://api.postiz.com/public/v1`), auth `Authorization: <chave>` sem imprimir a chave; precedência igual à do CLI: `~/.postiz/credentials.json` (OAuth, apiUrl+accessToken) senão env `POSTIZ_API_KEY`/`POSTIZ_API_URL`. Um `POST /posts` leva `posts[]` (1 item por integração, texto/settings próprios) e o servidor agrupa os posts (delete por grupo apaga o conjunto). Escrita NUNCA é repetida às cegas: 5xx ambíguo confirma via `GET /posts` antes de qualquer repetição; 4xx da API cai p/ o CLI nomeado. Subprocesso, espera e HTTP são trocáveis (RUN/SLEEP/HTTP) para teste; `--via cli` força o caminho antigo.

Escrita no tracking: a cada post criado com --confirm, DEPOIS do registro interno
`.clippia/postiz/<clip>.json`, grava/atualiza `documentos/tracking.md` da campanha
(`postiz_id` = id do servidor, status draft/scheduled, datetime do envio; url_post =
releaseURL quando o create devolve). Falha nessa escrita vira AVISO e não derruba o
registro interno. Ponto de integração Content Rewards (futuro): com o post publicado,
o submitter lê tracking (clip+plataforma, status posted) -> postiz_id -> releaseURL
gravada em url_post via `campaign-tracking update`."""
from __future__ import annotations

import concurrent.futures
import contextvars
import json
import os
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core.postiz import command_for_shim as _comando
from core.postiz import extract_json, matching_groups, norm as _norm, resolve_group, run_postiz
from core.timeparse import fmt_z, parse_iso
from factories.campaign import contentrewards as _CRN

RUN = subprocess.run
SLEEP = time.sleep
HTTP = None          # None = urllib real; injetável em teste: fn(method, url, headers, corpo_bytes|None) -> (status, texto)
API_LIGADA = True    # False = só CLI (testes antigos); VIA==\"cli\" (--via cli) desliga por chamada em cmd_post_send
VIA = ""             # \"cli\" força o caminho antigo nesta chamada; \"\"/\"api\"/\"auto\" seguem API_LIGADA
PLATAFORMAS = ("youtube", "tiktok", "instagram", "facebook", "x")   # contrato post/1 + fallback de legenda curta
COMENTARIO_FIXADO = ("youtube", "instagram")                        # plataformas que aceitam o 2º -c (comentário)
_REG_LOCK = threading.Lock()   # serializa append+escrita do registro .clippia/postiz entre trilhas paralelas
CODIGO_POSTIZ_AMBIGUO = "postiz_ambiguo"
CODIGO_PARALELO_TIMEOUT = "paralelo_timeout"

# Workspace Postiz da campanha desta chamada (settings `postiz_workspaces:`): definido em
# `_grupo_resolvido` a partir do grupo configurado; None = legado (credencial global).
# ContextVar (não global solto) p/ não vazar entre chamadas; a trilha browser recebe via plano.
_WS_ATUAL: contextvars.ContextVar = contextvars.ContextVar("clippia_postiz_workspace", default=None)


def definir_workspace_postiz(ws) -> None:
    _WS_ATUAL.set(dict(ws) if ws else None)


def workspace_postiz_atual() -> dict:
    return dict(_WS_ATUAL.get() or {})


def _definir_workspace_da_campanha(c) -> dict:
    """Define o contexto do workspace da campanha (grupo configurado, senão influenciador) e devolve o mapa.

    Fonte única da definição — usada por `_grupo_resolvido`, pelo ramo `--integration`,
    pela coleta pós-envio e pelos comandos públicos, p/ nenhum caminho ler credencial global
    com workspace ativo (nem herdar contexto stale de chamada anterior no mesmo processo)."""
    from core.settings import postiz_workspace
    g = str(_cfg_postiz(c).get("group") or "").strip() or _grupo_settings(c)
    nome = str(getattr(c, "influenciador", "") or "").strip()
    ws = {}
    for cand in (g, nome):
        ws = postiz_workspace(cand)
        if ws:
            break
    definir_workspace_postiz(ws or None)
    return ws


def _x_browser_da_campanha(c) -> dict:
    """Browser browse + trava do X da campanha (mesmos candidatos do workspace:
    grupo configurado, grupo do settings, influenciador). `x_browsers.<grupo>`
    do settings. {} = sem declaração: X segue no Postiz (legado)."""
    from core.settings import x_browser_do_grupo
    candidatos = []
    for cand in (str(_cfg_postiz(c).get("group") or "").strip(), _grupo_settings(c),
                 str(getattr(c, "influenciador", "") or "").strip()):
        if cand and cand not in candidatos:
            candidatos.append(cand)
    for cand in candidatos:
        cfg = x_browser_do_grupo(cand)
        if cfg.get("browser"):
            return {**cfg, "fonte": "x_browsers"}
    return {}


def _instagram_browser_da_campanha(c) -> dict:
    """Browser browse + trava do Instagram da campanha (mesmos candidatos do
    workspace). Fontes: `posting_profiles.<campanha>` do settings (browser +
    handles.instagram — a marca kazlic declara ali) ou `instagram_browsers.<grupo>`.
    {} = sem declaração: Instagram segue no Postiz (legado)."""
    from core.settings import instagram_browser_do_grupo, posting_profile
    candidatos = []
    for cand in (str(_cfg_postiz(c).get("group") or "").strip(), _grupo_settings(c),
                 str(getattr(c, "influenciador", "") or "").strip()):
        if cand and cand not in candidatos:
            candidatos.append(cand)
    for cand in candidatos:
        cfg = instagram_browser_do_grupo(cand)
        if cfg.get("browser"):
            return {**cfg, "fonte": "instagram_browsers"}
    if c is not None:
        for nome in (getattr(c, "name", ""), str(getattr(c, "root", "") or "")):
            perfil = posting_profile(nome) if nome else {}
            if perfil.get("browser"):
                handle = (perfil.get("handles") or {}).get("instagram") or ""
                return {"browser": perfil["browser"],
                        **({"instagram_username": handle} if handle else {}),
                        "fonte": "posting_profiles"}
    return {}


def _youtube_browser_da_campanha(c) -> dict:
    """Browser browse + trava de canal do YouTube da campanha (mesmos candidatos
    do workspace). Fontes: `posting_profiles.<campanha>` do settings (browser +
    handles.youtube — a marca kazlic declara ali) ou `youtube_browsers.<grupo>`.
    {} = sem declaração: YouTube segue no Postiz (legado)."""
    from core.settings import posting_profile, youtube_browser_do_grupo
    candidatos = []
    for cand in (str(_cfg_postiz(c).get("group") or "").strip(), _grupo_settings(c),
                 str(getattr(c, "influenciador", "") or "").strip()):
        if cand and cand not in candidatos:
            candidatos.append(cand)
    for cand in candidatos:
        cfg = youtube_browser_do_grupo(cand)
        if cfg.get("browser"):
            return {**cfg, "fonte": "youtube_browsers"}
    if c is not None:
        for nome in (getattr(c, "name", ""), str(getattr(c, "root", "") or "")):
            perfil = posting_profile(nome) if nome else {}
            if perfil.get("browser"):
                handle = (perfil.get("handles") or {}).get("youtube") or ""
                return {"browser": perfil["browser"],
                        **({"youtube_channel": handle} if handle else {}),
                        "fonte": "posting_profiles"}
    return {}


def _facebook_browser_da_campanha(c) -> dict:
    """Browser browse + trava de conta do Facebook da campanha (mesmos candidatos
    do workspace). Fontes: `posting_profiles.<campanha>` do settings (browser +
    handles.facebook — a marca kazlic declara ali) ou `facebook_browsers.<grupo>`.
    {} = sem declaração: Facebook segue no Postiz (legado)."""
    from core.settings import facebook_browser_do_grupo, posting_profile
    candidatos = []
    for cand in (str(_cfg_postiz(c).get("group") or "").strip(), _grupo_settings(c),
                 str(getattr(c, "influenciador", "") or "").strip()):
        if cand and cand not in candidatos:
            candidatos.append(cand)
    for cand in candidatos:
        cfg = facebook_browser_do_grupo(cand)
        if cfg.get("browser"):
            return {**cfg, "fonte": "facebook_browsers"}
    if c is not None:
        for nome in (getattr(c, "name", ""), str(getattr(c, "root", "") or "")):
            perfil = posting_profile(nome) if nome else {}
            if perfil.get("browser"):
                handle = (perfil.get("handles") or {}).get("facebook") or ""
                return {"browser": perfil["browser"],
                        **({"facebook_account": handle} if handle else {}),
                        "fonte": "posting_profiles"}
    return {}


def _tiktok_browser_da_campanha(c) -> dict:
    """Browser browse + trava do TikTok da campanha (fail-closed, sem fallback de perfil).

    Fontes, nesta ordem, pelos mesmos candidatos do workspace (grupo configurado,
    grupo do settings, influenciador): `postiz_workspaces.<grupo>.tiktok_browser`
    (grupo COM workspace) e depois `tiktok_browsers.<grupo>` do settings (grupo
    sem workspace Postiz próprio). {} = sem declaração: browser padrão do browse
    e só a trava de conta quando o workspace declara `tiktok_username` (legado)."""
    from core.settings import postiz_workspace, tiktok_browser_do_grupo
    candidatos = []
    for cand in (str(_cfg_postiz(c).get("group") or "").strip(), _grupo_settings(c),
                 str(getattr(c, "influenciador", "") or "").strip()):
        if cand and cand not in candidatos:
            candidatos.append(cand)
    for cand in candidatos:
        ws = postiz_workspace(cand)
        if ws.get("tiktok_browser"):
            return {"browser": ws["tiktok_browser"],
                    **({"tiktok_username": ws["tiktok_username"]} if ws.get("tiktok_username") else {}),
                    "fonte": "postiz_workspaces"}
        cfg = tiktok_browser_do_grupo(cand)
        if cfg.get("browser"):
            return {**cfg, "fonte": "tiktok_browsers"}
    return {}


def _workspace_bloqueia_cli(acao: str) -> None:
    """Com workspace ativo, o CLI `postiz` (credencial global) falaria com OUTRO workspace: bloqueia nomeado."""
    ws = workspace_postiz_atual()
    if ws:
        raise SystemExit(f"workspace Postiz {ws.get('email', '?')}: {acao} via CLI usaria a credencial global "
                         f"(outro workspace); nada enviado — use a API do workspace (env {ws.get('api_key_env', '?')})")


def _postiz(*args: str):
    return run_postiz(args, runner=RUN, timeout=600, comando=_comando)


def _trecho(txt: str) -> str:
    """Trecho sanitizado da saída p/ diagnóstico (≤200 chars, sem segredo óbvio).

    Colapsa whitespace e corta em 200; pares ``chave=valor`` (query/token em
    URL de erro 502/503) são mascarados — o erro real aparece sem vazar
    credencial embutida na saída.
    """
    limpo = re.sub(r"\S+=\S+", "[mascarado]", " ".join(str(txt or "").split()))
    limpo = limpo[:200].strip()
    return limpo or "(saída vazia)"


def _json(txt: str):
    """Saída do postiz: cabeçalho + JSON (raw_decode tolera texto depois do JSON).

    Sem JSON (502/503 HTML na queda do servidor), o SystemExit carrega o
    trecho sanitizado da saída — o erro real não fica escondido atrás de
    "não devolveu JSON" (rodada guillaume: custou tentativas manuais).
    """
    try:
        return extract_json(txt)
    except ValueError as exc:
        raise SystemExit(f"postiz não devolveu JSON legível: {_trecho(txt)}") from exc


def _api_creds():
    """(base `/public/v1`, chave) da API; (None, None) sem credencial ou com API desligada. Nunca devolve/loga a chave fora dos headers.

    Com workspace ativo (`postiz_workspaces:` de settings), a CHAVE vem só da env declarada
    (`api_key_env`) — nunca do token global — e env ausente é erro nomeado (não cai no legado,
    que postaria no workspace errado). A BASE (host) é o da instância (apiUrl do credentials.json
    ou env `POSTIZ_API_URL`): os workspaces são organizações/logins na MESMA instância, então a
    chave própria do workspace é enviada a esse host. No legado, a precedência histórica é por
    PAR: credentials.json (apiUrl+accessToken) só vale completo; senão o par do env."""
    if not API_LIGADA or VIA == "cli":
        return None, None
    cred = Path.home() / ".postiz" / "credentials.json"     # mesmo arquivo do CLI (OAuth)
    try:
        d = json.loads(cred.read_text(encoding="utf-8")) if cred.is_file() else {}
    except (OSError, ValueError):
        d = {}
    base_arq, key_arq = str(d.get("apiUrl") or "").strip(), str(d.get("accessToken") or "").strip()
    ws = workspace_postiz_atual()
    if ws:
        env_nome = str(ws.get("api_key_env") or "")
        key = (os.environ.get(env_nome) or "").strip()
        if not key:
            raise SystemExit(f"workspace Postiz {ws.get('email', '?')}: sem chave na env declarada do workspace "
                             "(defina a API key do workspace na env de usuário; valor nunca impresso); nada enviado")
        base = (base_arq or (os.environ.get("POSTIZ_API_URL") or "https://api.postiz.com").strip()).rstrip("/")
        return (base if base.endswith("/public/v1") else base + "/public/v1"), key
    if base_arq and key_arq:
        base, key = base_arq, key_arq
    else:
        base, key = (os.environ.get("POSTIZ_API_URL") or "https://api.postiz.com").strip(), (os.environ.get("POSTIZ_API_KEY") or "").strip()
    if not key:
        return None, None
    base = base.rstrip("/")
    return (base if base.endswith("/public/v1") else base + "/public/v1"), key


def _http_real(method, url, headers, corpo):
    req = urllib.request.Request(url, data=corpo, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:  # rede/DNS/timeout: status 0 = ambíguo (nunca repetir escrita às cegas)
        return 0, str(e)


def _api(metodo: str, caminho: str, json_body=None, arquivo: Path | None = None, leitura: bool = False):
    """HTTP na API do Postiz -> (status, dados_parseados|None, erro_sanitizado). Leitura repete 3x em 0/5xx/429; escrita 1x."""
    base, key = _api_creds()
    if not key:
        return 0, None, "sem credencial da API (POSTIZ_API_KEY ausente e ~/.postiz/credentials.json sem accessToken)"
    headers = {"Authorization": key}
    corpo = None
    if arquivo is not None:
        limite = "----clippia" + uuid.uuid4().hex
        tipo = "video/mp4" if arquivo.suffix.lower() == ".mp4" else "application/octet-stream"
        cab = (f"--{limite}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{arquivo.name}\"\r\n"
               f"Content-Type: {tipo}\r\n\r\n").encode()
        corpo = cab + arquivo.read_bytes() + f"\r\n--{limite}--\r\n".encode()
        headers["Content-Type"] = f"multipart/form-data; boundary={limite}"
    elif json_body is not None:
        corpo = json.dumps(json_body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    fn = HTTP or _http_real
    tentativas = 3 if leitura else 1
    status, dados, erro = 0, None, ""
    for n in range(1, tentativas + 1):
        status, txt = fn(metodo, base + caminho, headers, corpo)
        if status in (200, 201) and txt:
            try:
                return status, json.loads(txt), ""
            except ValueError:
                return status, None, f"API {metodo} {caminho} devolveu JSON ilegível: {_trecho(txt)}"
        erro = f"API {metodo} {caminho} HTTP {status}: {_trecho((txt or '').replace(key, '[mascarado]'))}"
        if n < tentativas and (status == 0 or status == 429 or status >= 500):
            SLEEP(n)
        else:
            break
    return status, dados, erro


def _api_lista(caminho: str):
    """GET de lista via API -> (lista|None, erro). None = indisponível/recusada (caller cai p/ CLI nomeado)."""
    status, dados, erro = _api("GET", caminho, leitura=True)
    if status in (200, 201) and isinstance(dados, list):
        return dados, ""
    return None, erro or f"API GET {caminho} sem lista (HTTP {status})"


def _postiz_json(*args: str, tentativas: int = 3):
    """Leitura do Postiz com retry curto (backoff 1s, 2s) em falha transitória.

    Só caminhos de LEITURA (``integrations:groups``/``integrations:list``):
    resposta sem JSON ou ``returncode != 0`` (502/503 de proxy na queda)
    repete até ``tentativas``; erro permanente sai intacto na última
    tentativa — o trecho do erro real vai na mensagem, nunca mascarado.
    ``posts:create``/``upload`` NÃO passam por aqui (escrita: retry cego
    duplicaria post; ``upload`` já tem o retry próprio).
    """
    _workspace_bloqueia_cli("leitura")
    ultimo = None
    for n in range(1, tentativas + 1):
        p = _postiz(*args)
        if p.returncode == 0:
            try:
                return _json(p.stdout or "")
            except SystemExit as exc:
                ultimo = exc
        else:
            ultimo = SystemExit(
                f"postiz {' '.join(args)} falhou (código {p.returncode}): "
                f"{_trecho(p.stderr or p.stdout or '')}")
        if n < tentativas:
            SLEEP(n)
    raise ultimo




def _quando(raw: str) -> str:
    m = re.fullmatch(r"\+(\d+)([mh])", raw or "+12m")
    if m:
        d = datetime.now(timezone.utc) + timedelta(**{"minutes" if m[2] == "m" else "hours": int(m[1])})
    else:
        d = parse_iso(raw, naive="utc")
        if d is None:
            raise ValueError(f"data inválida: {raw!r}")
    return fmt_z(d)[:-1] + ".000Z"


def _upload_cli(mp4: Path) -> str:
    _workspace_bloqueia_cli("upload")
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


def _upload(mp4: Path):
    """-> (media_id, path). API primeiro (POST /upload multipart; mídia duplicada é inofensiva, retry 3x); recusa cai p/ CLI nomeado."""
    if _api_creds()[1]:
        ultimo = ""
        for n in (1, 2, 3):
            status, dados, ultimo = _api("POST", "/upload", arquivo=mp4)
            if status in (200, 201) and isinstance(dados, dict) and dados.get("path") and dados.get("status", "ready") == "ready":
                return str(dados.get("id") or uuid.uuid4().hex[:12]), str(dados["path"])
            if n < 3:
                SLEEP(5 * n)
        print(f"[postiz] upload via API recusado ({ultimo}); subindo via CLI")
    return uuid.uuid4().hex[:12], _upload_cli(mp4)


def _cfg_postiz(c) -> dict:
    """Bloco `postiz` de campanha.json ({} se não houver)."""
    return _campanha_cfg(c).get("postiz") or {}


def _campanha_cfg(c) -> dict:
    """campanha.json inteiro ({} se não houver) — mesma fonte de `_cfg_postiz`/`FilePolicy`."""
    from core.atomicio import read_json
    get = getattr(c, "config", None)
    if not callable(get):
        return {}
    p = get("campanha.json")
    return read_json(p) if p.exists() else {}


def _grupo_settings(c) -> str:
    """Grupo do Postiz de settings/campaigns.yaml (`postiz_groups:`) para esta campanha; "" = sem declaração."""
    from core.settings import postiz_group, postiz_group_da_campanha
    root = getattr(c, "root", None)
    if root is not None:
        return postiz_group_da_campanha(root)
    nome = getattr(c, "name", "")
    return postiz_group(nome) if isinstance(nome, str) else ""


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


def _versions_map(raw) -> dict:
    """`--versions youtube=n,tiktok=o` -> {plataforma: letra da versão}. Plataforma/letra inválida = erro claro."""
    out = {}
    for part in str(raw or "").split(","):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise SystemExit(f"--versions inválido: {part!r} (use plataforma=versão, ex. youtube=n,tiktok=o)")
        pl, v = (s.strip() for s in part.split("=", 1))
        pl = pl.lower()
        if pl not in PLATAFORMAS:
            raise SystemExit(f"--versions: plataforma desconhecida {pl!r} (use {','.join(PLATAFORMAS)})")
        if not v or "/" in v or "\\" in v or ".." in Path(v).parts:
            raise SystemExit(f"--versions: versão inválida para {pl}: {v!r}")
        out[pl] = v
    return out


def _de_post1(d: dict, plats) -> dict:
    """Textos por plataforma a partir de um dict post/1 (efetivo; título base p/ tiktok/facebook)."""
    from factories.edit.api import post as P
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


def _post_spec_vigente(folder: Path, version_dir: Path | None):
    """Spec vigente para validação/stale do post.yaml (respeita version_dir quando informado)."""
    from core.cliplayout import promoted_clip as _promoted_clip, read_spec as _read_spec_cp, spec_files as _spec_files_cp
    if version_dir is not None:
        cand = version_dir / "clip.yaml" if (version_dir / "clip.yaml").is_file() else version_dir / "clip.json"
        if cand.is_file():
            return cand, _read_spec_cp(cand)
    prom = _promoted_clip(folder)
    if prom is not None:
        return prom[0], prom[1]
    fx = version_dir if version_dir is not None else folder / "_fontes"
    if fx.is_dir():
        achados = _spec_files_cp(fx)
        if achados:
            return achados[0], _read_spec_cp(achados[0])
    return None, None


def _textos(c, folder: Path, plats, version_dir: Path | None = None) -> tuple[dict, str, list]:
    """-> (texto por plataforma, pergunta fixada, erros).
    Fonte can?nica: `_fontes/post.yaml` (post/1, via post_io.load_post) ? lido primeiro.
    Legado (fallback): `post.json` / `*.post.json` e, por fim, seed determin?stico do spec.
    Com `version_dir`, o fallback legado/seed respeita a vers?o pedida; o post.yaml ? de n?vel do clipe."""
    from factories.edit.api import post as P, post_io
    from core.policy import FilePolicy
    pol = FilePolicy().load(c)

    # 1) Fonte canônica: post.yaml (nível _fontes/ do clipe).
    p_yaml = post_io.post_path(folder)
    if p_yaml.is_file():
        d = post_io.load_post(folder)
        if not isinstance(d, dict):
            return {}, "", [f"{p_yaml}: post.yaml inválido (não é objeto)"]
        erros = [f["msg"] for f in P.validate(d, pol) if f["nivel"] == "ERRO"]
        # stale: texto mudou no spec vigente => ERRO nomeado (post-check também acusa)
        _, spec_vig = _post_spec_vigente(folder, version_dir)
        if spec_vig is not None:
            try:
                stale_achados = P.stale(d, spec_vig)
            except Exception as e:
                stale_achados = [{"nivel": "ERRO", "codigo": "post_invalido", "msg": f"post.yaml não comparável ao spec vigente: {type(e).__name__}: {e}"}]
            for f in stale_achados:
                if f.get("nivel") == "ERRO":
                    campos = f.get("msg", "post stale")
                    erros.append(f"post_stale: {campos} (rode `clippia post-build --campaign <c> --clip <C##>` ou ajuste o post.yaml)")
        return _de_post1(d, plats), (d.get("cta") or {}).get("pergunta", ""), erros

    # 2) Legado: post.json / *.post.json (compatibilidade com clipes antigos)
    if version_dir is None:
        # Derivação pós-render lê SEMPRE a cópia da versão PROMOVIDA em _fontes/<v>/
        # (spec/post.json daquela versão), nunca o primeiro spec/post.json sob _fontes/
        # — um spec-fonte editado depois do render não pode mudar o texto do MP4 já
        # promovido. Sem promovida, vale o legado rglob abaixo.
        from core.cliplayout import promoted_clip as _promoted_clip
        _prom = _promoted_clip(folder)
        if _prom is not None:
            version_dir = _prom[0].parent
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
            raise SystemExit(f"sem post.yaml, post.json, *.post.json nem clip.yaml/clip.json p/ derivar em {fx} (rode `clippia post-build` ou `swarm post`)")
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
    """Grupos (customers) do Postiz, normalizados para {id, name}. API primeiro; recusa cai p/ CLI nomeado."""
    if _api_creds()[1]:
        dados, erro = _api_lista("/groups")
        if dados is not None:
            return [{"id": str(g.get("id", "")), "name": str(g.get("name", ""))} for g in dados if isinstance(g, dict)]
        print(f"[postiz] API de grupos indisponível ({erro}); lendo via CLI")
    grupos = _postiz_json("integrations:groups")
    return [{"id": str(g.get("id", "")), "name": str(g.get("name", ""))} for g in (grupos or []) if isinstance(g, dict)]


def _lista_integracoes(grupo: str | None = None):
    """Integrações (todas ou do grupo) via API; recusa cai p/ CLI nomeado. Mesma normalização dos dois caminhos."""
    if _api_creds()[1]:
        caminho = "/integrations" + (f"?group={grupo}" if grupo else "")
        dados, erro = _api_lista(caminho)
        if dados is not None:
            return dados
        print(f"[postiz] API de integrações indisponível ({erro}); lendo via CLI")
    args = ("integrations:list", "--group", grupo) if grupo else ("integrations:list",)
    return _postiz_json(*args)


def _grupo_resolvido(c) -> tuple[str, str, str]:
    """(group_id, group_name, fonte) do grupo do Postiz resolvido para a campanha.

    Define antes o workspace (`postiz_workspaces:` pelo grupo configurado, senão pelo
    influenciador) p/ `_grupos()` já listar com a chave do workspace certo; sem mapa,
    contexto limpo = legado global."""
    from core.settings import postiz_workspace
    g = str(_cfg_postiz(c).get("group") or "").strip()
    fonte = "campanha.json"
    if not g:
        g, fonte = _grupo_settings(c), "settings/campaigns.yaml (postiz_groups)"
    nome = str(getattr(c, "influenciador", "") or "").strip()
    ws = _definir_workspace_da_campanha(c)
    grupos = _grupos()
    group_id, erro = resolve_group(grupos, g, nome)
    if erro == "sem_fonte":
        raise SystemExit("campanha não tem influenciador (c.influenciador vazio) e campanha.json não tem postiz.group; use --integration <id>")
    if erro == "nao_encontrado":
        if g:
            raise SystemExit(f"grupo {g!r} ({fonte}) não bate com nenhum grupo do Postiz; use --integration <id>")
        raise SystemExit(f"nenhum grupo do Postiz bate com o influenciador '{nome}'; configure postiz.group em campanha.json, postiz_groups em settings/campaigns.yaml ou use --integration <id>")
    if erro == "ambiguo":
        matches = matching_groups(grupos, g, nome)
        detalhes = ", ".join(f"'{x['name']}' (id={x['id']})" for x in matches)
        raise SystemExit(f"ambiguidade no grupo do Postiz: {len(matches)} grupos batem ({detalhes}); use --integration <id>")
    gname = next((str(x.get("name", "")) for x in grupos if str(x.get("id", "")) == group_id), "")
    return group_id, gname, fonte


def _customer_id(c) -> str:
    """Id do grupo do Postiz: `postiz.group` de campanha.json (id ou nome); sem ele, `postiz_groups:` de
    settings/campaigns.yaml; sem nenhum dos dois, o nome do influenciador."""
    return _grupo_resolvido(c)[0]
def _canais_detalhados(a, c, *, emitir_avisos=True) -> dict:
    """Resolve canais do Postiz para envio. Somente leitura.
    Retorna dict: canais {integration_id: plataforma}, detalhes [dict], grupo {id,name}, avisos [str]."""
    avisos = []
    ids = [i for i in (a.integration or "").split(",") if i]
    if ids:
        _definir_workspace_da_campanha(c)  # --integration também posta no workspace da campanha
        lista = _lista_integracoes()
        sel = [i for i in lista if i["id"] in ids]
        if len(sel) != len(ids):
            raise SystemExit("--integration: id não encontrado em integrations:list")
        canais = {i["id"]: i["identifier"] for i in sel}
        detalhes = [{"id": str(i.get("id", "")), "plataforma": str(i.get("identifier", "")),
                     "nome": str(i.get("name", "")), "perfil": str(i.get("profile", "")),
                     "username": str(i.get("username", ""))} for i in sel]
        return {"canais": canais, "detalhes": detalhes, "grupo": {"id": "", "name": "(integrações explícitas)"}, "avisos": avisos}
    group_id, group_name, _fonte = _grupo_resolvido(c)
    lista = _lista_integracoes(group_id)
    if not lista:
        raise SystemExit(f"nenhuma integração no grupo da campanha '{c.influenciador}' (customer_id={group_id}); use --integration <id>")
    explicita = bool(str(getattr(a, "platforms", "") or "").strip())
    cfg_plats = [str(p) for p in (_cfg_postiz(c).get("platforms") or [])] if not explicita else []
    raw = str(a.platforms or "").strip() or ",".join(cfg_plats)
    da_campanha = not explicita and bool(cfg_plats)
    if not raw:    # vazio = todas as suportadas e conectadas (não desabilitadas) no grupo
        raw = ",".join(p for p in PLATAFORMAS if any((not i.get("disabled")) and i.get("identifier") == p for i in lista))
    plats = [p for p in raw.split(",") if p]
    if not set(plats) <= set(PLATAFORMAS):
        raise SystemExit(f"--platforms aceita {PLATAFORMAS}")
    if not plats:
        raise SystemExit(f"nenhuma plataforma suportada conectada no grupo da campanha '{c.influenciador}'; use --platforms ou --integration")
    out = {}
    detalhes = []
    for pl in plats:
        cand = [i for i in lista if not i.get("disabled") and i["identifier"] == pl]
        if len(cand) == 0 and pl == "tiktok" and not getattr(a, "no_tiktok_browser", False):
            # TikTok padrão = método 2 browser (Edge pessoal/browse): canal Postiz
            # NÃO é exigido. Integração sintética = só roteamento/registro.
            out["browser:tiktok"] = pl
            detalhes.append({"id": "browser:tiktok", "plataforma": pl,
                               "nome": "", "perfil": "", "username": ""})
            continue
        if pl == "x" and _x_browser_ativo(a, c):
            # X browser-first (grupo declara x_browsers): canal Postiz NÃO é
            # exigido; integração sintética = só roteamento/registro (dedupe).
            out["browser:x"] = pl
            detalhes.append({"id": "browser:x", "plataforma": pl,
                               "nome": "", "perfil": "", "username": ""})
            continue
        if len(cand) == 0 and da_campanha:
            # postiz.platforms da campanha é desejo, não exigência: plataforma sem canal
            # no grupo (ex.: instagram fora do grupo business) era o "0 canais" que
            # bloqueava o clipe inteiro sem --platforms (guillaume C006). Pular nomeando;
            # --platforms explícito segue barrando (o usuário pediu aquela plataforma).
            msg = (f"plataforma {pl} de postiz.platforms sem canal no grupo {group_id}; "
                   f"pulando (use --platforms/--integration p/ forçar)")
            avisos.append(msg)
            if emitir_avisos:
                print(f"[postiz] AVISO: {msg}")
            continue
        if len(cand) != 1:
            raise SystemExit(f"{pl}: {len(cand)} canais no grupo da campanha '{c.influenciador}'; use --integration <id>")
        out[cand[0]["id"]] = pl
        i = cand[0]
        detalhes.append({"id": str(i.get("id", "")), "plataforma": pl,
                         "nome": str(i.get("name", "")), "perfil": str(i.get("profile", "")),
                         "username": str(i.get("username", ""))})
    if not out:
        raise SystemExit(f"nenhuma plataforma de postiz.platforms tem canal no grupo da campanha "
                         f"'{c.influenciador}' (customer_id={group_id}); use --platforms ou --integration <id>")
    return {"canais": out, "detalhes": detalhes, "grupo": {"id": group_id, "name": group_name}, "avisos": avisos}


def _canais(a, c) -> dict:
    """-> {integration_id: plataforma} a postar."""
    return _canais_detalhados(a, c)["canais"]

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


def _payload_api(canais: dict, textos: dict, perguntas: dict, mp4_por_pl: dict, midias: dict, vis: str, tipo_post: str, data: str) -> dict:
    """Payload do POST /public/v1/posts: UM post agrupado, 1 item por integração (texto/settings/mídia próprios por plataforma).

    `midias` = {str(mp4): (media_id, path)} já subidos. 2º item de `value` = comentário fixado (mesmo mapeamento do CLI: 2º -c), só nas plataformas de COMENTARIO_FIXADO."""
    itens = []
    for iid, pl in canais.items():
        t = textos[pl]
        mid, path = midias[str(mp4_por_pl[pl])]
        valor = [{"content": t["texto"], "image": [{"id": mid, "path": path}], "delay": 0}]
        if perguntas.get(pl) and pl in COMENTARIO_FIXADO:
            valor.append({"content": perguntas[pl], "image": [], "delay": 0})
        itens.append({"integration": {"id": iid}, "value": valor,
                      "settings": {"__type": pl, **_settings(pl, t, vis)}})
    return {"type": tipo_post, "date": data, "shortLink": False, "tags": [], "posts": itens}


def _confirma_via_lista(data: str, canais: dict, textos: dict):
    """5xx ambíguo na criação: GET /posts na janela da data e casa por integração+conteúdo. Lista completa -> [{postId, integration}]; senão None (NÃO repetir a escrita)."""
    try:
        d = datetime.strptime(data, "%Y-%m-%dT%H:%M:%S.000Z").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    ini = (d - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    fim = (d + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    status, dados, _ = _api("GET", f"/posts?startDate={ini}&endDate={fim}", leitura=True)
    if status not in (200, 201):
        return None
    posts = dados.get("posts") if isinstance(dados, dict) else dados
    if not isinstance(posts, list):
        return None
    achados = {}
    for p in posts:
        if not isinstance(p, dict):
            continue
        iid = str((p.get("integration") or {}).get("id") or "")
        pl = canais.get(iid)
        if pl and (p.get("content") or "") == textos[pl]["texto"] and p.get("id"):
            achados[iid] = {"postId": str(p["id"]), "integration": iid}
    return [achados[i] for i in canais if i in achados] if len(achados) == len(canais) else None


def _cria_via_api(payload: dict, data: str, canais: dict, textos: dict):
    """POST /posts 1x -> (resp_lista|None, erro, ambiguo). 200/201 normaliza; 4xx = recusa (fallback CLI seguro); 5xx/0 confere via lista e, sem confirmar, NÃO repete."""
    status, dados, erro = _api("POST", "/posts", json_body=payload)
    if status in (200, 201) and dados is not None:
        itens = dados if isinstance(dados, list) else [dados]
        resp = [{"postId": str(x.get("postId") or x.get("id") or ""), "integration": str(x.get("integration") or "")}
                for x in itens if isinstance(x, dict)]
        if resp and all(r["postId"] for r in resp):
            return resp, "", False
        return None, f"API POST /posts HTTP {status} sem postId por integração: {_trecho(str(dados)[:200])}", False
    if 400 <= status < 500 and status != 429:
        return None, erro, False
    confirmado = _confirma_via_lista(data, canais, textos)
    if confirmado:
        print(f"[postiz] API devolveu HTTP {status} mas a lista confirmou o post criado; seguindo com os ids da lista (sem repetir a escrita)")
        return confirmado, "", False
    return None, (f"{erro}; escrita NÃO repetida (pode ter criado) — confira GET /posts na janela de {data} "
                  f"antes de re-rodar com --again"), True


def _resp_item(resp):
    """Item do post criado: o servidor devolve lista [{postId, integration, releaseURL?}]; dict também aceito."""
    if isinstance(resp, list):
        return next((x for x in resp if isinstance(x, dict)), {})
    return resp if isinstance(resp, dict) else {}


def _postiz_id_da_resposta(resp) -> str:
    it = _resp_item(resp)
    for k in ("postId", "post_id", "id"):
        if it.get(k):
            return str(it[k])
    return ""


def _release_url(resp) -> str:
    it = _resp_item(resp)
    for k in ("releaseURL", "releaseUrl", "release_url", "url_post"):
        if it.get(k):
            return str(it[k])
    return ""


def _grava_tracking(c, clip_ref, clip_arg: str, plataforma: str, resp, draft: bool, data: str) -> str:
    """Vínculo Postiz -> tracking.md após o registro interno .clippia/postiz ser gravado.
    Cria o tracking.md com os defaults do `campaign-tracking init` (TrackingFile.create)
    quando ausente; mesma postiz_id já presente = idempotente (add_publicacao ignora)."""
    from factories.campaign.models import ClipEntry, PlatformPost
    from factories.campaign.tracking import TrackingFile
    tf = TrackingFile.create(c)

    def _num(ref_id):
        m = re.fullmatch(r"[Cc]?(\d+)", str(ref_id).strip())
        return int(m.group(1)) if m else None

    clip = next((x for x in tf.data.clips if _num(x.clip_id) is not None and _num(x.clip_id) == clip_ref.number), None)
    if clip is None:
        arg = str(clip_arg).strip()
        clip_id = arg.upper() if re.fullmatch(r"[Cc]\d+", arg) else f"C{clip_ref.number:03d}"
        clip = ClipEntry(clip_id=clip_id, titulo=clip_ref.title or arg)
        tf.data.clips.append(clip)
    postiz_id = _postiz_id_da_resposta(resp)
    if not postiz_id:
        raise ValueError("posts:create não devolveu o id do post")
    pub = PlatformPost(
        plataforma=plataforma,
        status="draft" if draft else "scheduled",
        postiz_id=postiz_id,
        url_post=_release_url(resp),
        datetime_post=data,
    )
    tf.add_publicacao(clip.clip_id, pub)
    return postiz_id


def _registro_path(c, clip_arg: str) -> Path:
    return c.interno / "postiz" / f"{str(clip_arg).upper()}.json"


def resolver_plano(a, campanha=None, *, emitir_avisos=True) -> dict:
    """Resolve o plano de envio (somente leitura, sem upload/criação).
    Levanta SystemExit em erro bloqueante (mesmos checks de cmd_post_send).
    Retorna dict estruturado com tudo que seria enviado."""
    global VIA
    from core.cliplayout import parse_clip_ref, promoted_clip
    VIA = str(getattr(a, "via", "auto") or "auto")
    definir_workspace_postiz(None)  # limpo até `_canais_detalhados` definir o da campanha (sem stale em erro precoce)
    if campanha is None:
        from core.paths import Campaign
        campanha = Campaign.find(a.campaign)
    c = campanha
    clip_ref = parse_clip_ref(c.root, a.clip)
    folder = clip_ref.folder
    mp4s = sorted(folder.glob("*.mp4"), key=lambda m: m.stat().st_mtime)
    if not mp4s:
        raise SystemExit(f"sem mp4 em {folder}")
    promoted = promoted_clip(folder)
    promoted_dir = promoted[0].parent if promoted else None
    pf = promoted_dir / "preflight.md" if promoted_dir and (promoted_dir / "preflight.md").is_file() else None
    if pf is None:
        pf = next(iter(sorted(folder.rglob("preflight.md"), key=lambda f: f.stat().st_mtime, reverse=True)), None)
    pf_erros: list[str] = []
    _bloqueia_preflight = False
    if pf:
        _pj = pf.with_suffix(".json")
        _data = None
        if _pj.is_file():
            try:
                _data = json.loads(_pj.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                _data = None
        _decidido = False
        if isinstance(_data, dict) and isinstance(_data.get("findings"), list):
            try:
                from core.findings import decide as _decide_pf, preflight_line_text as _pf_line
                _dec_pf = _decide_pf(_data["findings"], mode="post_send",
                                     overrides={"ignore_preflight"} if getattr(a, "ignore_preflight", False) else set(),
                                     domain="preflight")
                pf_erros = [_pf_line({"codigo": f.code, "t": f.t, "msg": f.message, "categoria": f.categoria}) for f in _dec_pf.errors]
                _bloqueia_preflight = bool(_dec_pf.blocking_findings)
                _decidido = True
            except (TypeError, ValueError, KeyError, AttributeError):
                _decidido = False
        if not _decidido:
            from core.findings import preflight_errors_from_md as _pf_md
            pf_erros = _pf_md(pf.read_text(encoding="utf-8"))
            _bloqueia_preflight = bool(pf_erros) and not getattr(a, "ignore_preflight", False)
    if _bloqueia_preflight:
        raise SystemExit(f"pré-voo com ERRO em {pf}: corrija antes de postar")
    canais_info = _canais_detalhados(a, c, emitir_avisos=emitir_avisos)
    canais = canais_info["canais"]
    plats = [p for p in PLATAFORMAS if p in canais.values()]
    mapa = _versions_map(getattr(a, "versions", ""))
    # Agrupa plataformas pela versão pedida (None = promovida/legado, comportamento atual).
    # Plataforma NO mapa com versão sem clip+saida/MP4 = erro claro; FORA do mapa = promovida (documentado).
    grupos_v = {}
    for pl in plats:
        grupos_v.setdefault(mapa.get(pl), []).append(pl)
    textos, perguntas, mp4_por_pl, erros = {}, {}, {}, []
    versao_por_pl = {}
    for letra, pls in grupos_v.items():
        if letra:
            from core.cliplayout import version_clip
            rec = version_clip(folder, letra)
            fontes_nome = folder / "_fontes" / letra
            if rec is None:
                raise SystemExit(f"--versions: {', '.join(pls)} pede versão {letra!r} sem clip.json/saida.json em {fontes_nome}")
            if rec[2] is None:
                raise SystemExit(f"--versions: {', '.join(pls)} versão {letra!r} sem MP4 em {folder} (saida.json recipe={rec[1].get('recipe')!r})")
            vdir, mp4d = rec[0].parent, rec[2]
            vlabel = letra
        else:
            vdir = promoted_dir
            if promoted:
                if promoted[2] is None:
                    raise SystemExit(f"MP4 promovido não encontrado para a versão {promoted_dir.name} em {folder}")
                mp4d = promoted[2]
                vlabel = promoted_dir.name
            else:
                mp4d = mp4s[-1]                         # legado sem saida.json
                vlabel = "(legado/sem saida.json)"
        t, perg, e = _textos(c, folder, pls, version_dir=vdir)
        textos.update(t)
        erros += e
        for pl in pls:
            perguntas[pl] = perg
            mp4_por_pl[pl] = mp4d
            versao_por_pl[pl] = vlabel
    if erros:
        raise SystemExit("texto reprovado: " + "; ".join(erros[:5]))
    data = _quando(a.when)
    reg_p = _registro_path(c, a.clip)
    reg = json.loads(reg_p.read_text(encoding="utf-8")) if reg_p.exists() else {"clip": a.clip.upper(), "posts": []}
    ja = {p["integracao"] for p in reg["posts"]}
    if ja & set(canais) and not getattr(a, "again", False):
        raise SystemExit(f"já postado em {sorted(ja & set(canais))}; use --again para repostar")
    vis = "private" if getattr(a, "private", False) else "public"      # decisão do usuário 2026-12-10: tudo público; `--private` só por pedido
    draft = bool(getattr(a, "draft", False))        # --draft: posts:create -t draft (rascunho); ortogonal a --private
    tipo_post = "draft" if draft else "schedule"
    avisos = list(canais_info.get("avisos") or [])
    if pf_erros and getattr(a, "ignore_preflight", False):
        for e in pf_erros:
            msg = f"preflight ERRO ignorado por decisão do usuário: {e[:160]}"
            avisos.append(msg)
            if emitir_avisos:
                print(f"[pré-voo ignorado por decisão do usuário] {e[:160]}")
    # detalhes por plataforma (na ordem de PLATAFORMAS, só as resolvidas)
    metodos = _metodos_rota(plats, a, c)
    # Índice de posts (estado primeiro): job+post-state+ledger CR — mesma fonte
    # do post-job; os drivers browser o leem ANTES do DOM (nunca reenvia).
    try:
        from factories.campaign.postjob import coletar_posts_publicados
        from core.settings import posting_profile as _posting_profile
        _perfil_idx = _posting_profile(getattr(c, "name", "") or str(getattr(c, "root", "") or "")) or {}
        _indice_posts = coletar_posts_publicados(Path(c.interno) / "post", _perfil_idx)
    except Exception:
        _indice_posts = []
    detalhes = []
    for iid, pl in canais.items():
        det = next((d for d in canais_info["detalhes"] if d["id"] == iid and d["plataforma"] == pl), {"id": iid, "plataforma": pl, "nome": "", "perfil": "", "username": ""})
        detalhes.append({**det, "integration_id": iid, "versao": versao_por_pl.get(pl, ""), "mp4": mp4_por_pl[pl], "texto": textos[pl], "pergunta": perguntas.get(pl, ""), "metodo": metodos.get(pl, "postiz")})
    return {
        "campanha": c,
        "clip_ref": clip_ref,
        "folder": folder,
        "grupo": canais_info["grupo"],
        "postiz_workspace": workspace_postiz_atual(),
        "tiktok_browser_cfg": _tiktok_browser_da_campanha(c),
        "x_browser_cfg": _x_browser_da_campanha(c),
        "x_browser_ativo": _x_browser_ativo(a, c),
        "instagram_browser_cfg": _instagram_browser_da_campanha(c),
        "instagram_browser_ativo": _instagram_browsers_ativo(a, c),
        "youtube_browser_cfg": _youtube_browser_da_campanha(c),
        "youtube_browser_ativo": _youtube_browsers_ativo(a, c),
        "facebook_browser_cfg": _facebook_browser_da_campanha(c),
        "facebook_browser_ativo": _facebook_browsers_ativo(a, c),
        "indice_posts": _indice_posts,
        "canais": canais,
        "plats": plats,
        "detalhes": detalhes,
        "textos": textos,
        "perguntas": perguntas,
        "mp4_por_pl": mp4_por_pl,
        "versao_por_pl": versao_por_pl,
        "data": data,
        "when_raw": str(getattr(a, "when", "+12m") or "+12m"),
        "vis": vis,
        "draft": draft,
        "tipo_post": tipo_post,
        "preflight_path": pf,
        "preflight_erros": pf_erros,
        "avisos": avisos,
        "registro_path": reg_p,
        "registro": reg,
        "ja_postado": sorted(ja & set(canais)),
        "metodo_por_plataforma": metodos,
        "promoted": promoted,
        "promoted_dir": promoted_dir,
    }


def _executar_postiz_corpo(plano: dict, a) -> None:
    """Executa o envio Postiz (API agrupada ou CLI por integração) de um plano ja resolvido.

    Chamado por `_executar_envio` com o plano já filtrado para as plataformas
    Postiz (sem TikTok quando a rota browser está ligada). Assume confirmacao explicita."""
    from core import atomicio
    c = plano["campanha"]
    clip_ref = plano["clip_ref"]
    canais = plano["canais"]
    plats = plano["plats"]
    textos = plano["textos"]
    perguntas = plano["perguntas"]
    mp4_por_pl = plano["mp4_por_pl"]
    data = plano["data"]
    vis = plano["vis"]
    draft = plano["draft"]
    tipo_post = plano["tipo_post"]
    pf_erros = plano["preflight_erros"]
    reg_p = plano["registro_path"]
    reg = plano["registro"]
    midias: dict = {}
    for pl in plats:                              # um upload por arquivo distinto (--versions pode variar por plataforma)
        if str(mp4_por_pl[pl]) not in midias:
            midias[str(mp4_por_pl[pl])] = _upload(mp4_por_pl[pl])
    resp_lista, via_usada = None, "cli"
    if VIA == "api" and not _api_creds()[1]:
        raise SystemExit("--via api sem credencial (POSTIZ_API_KEY ausente e ~/.postiz/credentials.json sem accessToken); use --via auto/cli")
    if VIA != "cli" and _api_creds()[1]:
        payload = _payload_api(canais, textos, perguntas, mp4_por_pl, midias, vis, tipo_post, data)
        resp_lista, erro_api, ambiguo = _cria_via_api(payload, data, canais, textos)
        if ambiguo:
            _e_amb = SystemExit(f"postiz_ambiguo: criação via API ambígua: {erro_api}")
            _e_amb.codigo = CODIGO_POSTIZ_AMBIGUO  # type: ignore[attr-defined]
            raise _e_amb
        if resp_lista:
            via_usada = "api"
            print(f"[postiz] post criado via API (1 chamada, {len(canais)} integração(ões), tipo={tipo_post})")
        else:
            print(f"[postiz] API recusou criar ({erro_api}); fallback CLI (1 posts:create por integração)")
    if resp_lista:
        por_int = {r["integration"]: r for r in resp_lista}
        for idx, (iid, pl) in enumerate(canais.items()):
            url = midias[str(mp4_por_pl[pl])][1]
            resp = por_int.get(iid) or (resp_lista[idx] if idx < len(resp_lista) else {})
            with _REG_LOCK:
                _ab = plano.get("_abandonada")
                if _ab is not None and _ab.is_set():
                    continue  # trilha abandonada (--parallel-timeout): sem registro tardio
                reg["posts"].append({"integracao": iid, "plataforma": pl, "data": data, "midia": url, "arquivo": mp4_por_pl[pl].name, "visibilidade": vis if pl == "youtube" else "", "resposta": resp, "via": via_usada, "metodo": "postiz", "url_post": _release_url(resp), "erro": "", "codigo": "", **({"estado": "draft"} if draft else {}), **({"preflight_ignorado": pf_erros, "ignorado_em": datetime.now().isoformat(timespec="seconds")} if pf_erros else {})})
                atomicio.write_json(reg_p, reg, indent=2)
            print(f"{'rascunho' if draft else 'agendado'} {pl} -> {reg_p}")
            try:
                pid = _grava_tracking(c, clip_ref, a.clip, pl, resp, draft, data)
                print(f"tracking {pl} vinculado (postiz_id={pid})")
            except Exception as e:  # noqa: BLE001 - tracking é espelho; nunca derruba o envio
                print(f"AVISO: tracking não atualizado para {pl} ({e}); registro interno preservado em {reg_p}")
        return
    _workspace_bloqueia_cli("posts:create")
    for iid, pl in canais.items():
        url = midias[str(mp4_por_pl[pl])][1]
        t = textos[pl]
        st = _settings(pl, t, vis)
        # -s é exigido pelo CLI postiz mesmo com -t draft: mantém a data resolvida (--when) como no agendamento.
        cmd = ["posts:create", "-c", t["texto"], "-m", url] \
            + (["-c", perguntas[pl]] if perguntas[pl] and pl in COMENTARIO_FIXADO else []) \
            + ["-i", iid, "-s", data, "-t", tipo_post] \
            + (["--settings", json.dumps(st)] if st else [])
        p = _postiz(*cmd)
        if p.returncode != 0:
            raise SystemExit(f"posts:create falhou em {pl}: {(p.stderr or p.stdout or '')[-300:]}")
        try:
            resp = _json(p.stdout or "")
        except (SystemExit, ValueError):
            resp = {}
        with _REG_LOCK:
            _ab = plano.get("_abandonada")
            if _ab is not None and _ab.is_set():
                continue  # trilha abandonada (--parallel-timeout): sem registro tardio
            reg["posts"].append({"integracao": iid, "plataforma": pl, "data": data, "midia": url, "arquivo": mp4_por_pl[pl].name, "visibilidade": vis if pl == "youtube" else "", "resposta": resp, "via": via_usada, "metodo": "postiz", "url_post": _release_url(resp), "erro": "", "codigo": "", **({"estado": "draft"} if draft else {}), **({"preflight_ignorado": pf_erros, "ignorado_em": datetime.now().isoformat(timespec="seconds")} if pf_erros else {})})
            atomicio.write_json(reg_p, reg, indent=2)
        print(f"{'rascunho' if draft else 'agendado'} {pl} -> {reg_p}")
        # Vínculo com o tracking DEPOIS do registro interno: falha aqui vira AVISO
        # (o post já existe no servidor e o registro .clippia/postiz está gravado).
        try:
            pid = _grava_tracking(c, clip_ref, a.clip, pl, resp, draft, data)
            print(f"tracking {pl} vinculado (postiz_id={pid})")
        except Exception as e:  # noqa: BLE001 - tracking é espelho; nunca derruba o envio
            print(f"AVISO: tracking não atualizado para {pl} ({e}); registro interno preservado em {reg_p}")


# Rota browser (método 2): seams de teste; None = browserpost real (Edge pessoal via browse).
BROWSERPOST_TIKTOK = None    # callable(mp4, caption, **kw) -> {"url": ...}
BROWSERPOST_X = None         # callable(mp4, caption, **kw) -> {"url": ...}
BROWSERPOST_INSTAGRAM = None  # callable(mp4, caption, **kw) -> {"url": ...}
BROWSERPOST_YOUTUBE = None    # callable(mp4, caption, titulo=..., **kw) -> {"url": ...}
BROWSERPOST_FACEBOOK = None   # callable(mp4, caption, **kw) -> {"url": ...}
BROWSER_FALLBACK = None      # callable(plataforma, mp4, texto, titulo, **kw) -> {"url": ...}
X_BROWSERS_ATIVOS = None     # callable(campanha) -> bool; None = consulta o settings (x_browsers)
INSTAGRAM_BROWSERS_ATIVOS = None  # callable(campanha) -> bool; None = consulta o settings
YOUTUBE_BROWSERS_ATIVOS = None    # callable(campanha) -> bool; None = consulta o settings
FACEBOOK_BROWSERS_ATIVOS = None   # callable(campanha) -> bool; None = consulta o settings


def _tiktok_browser_ativo(a) -> bool:
    return not getattr(a, "no_tiktok_browser", False)


def _x_browser_ativo(a, campanha=None) -> bool:
    """X browser-first só quando o grupo DECLARA x_browsers (settings) e sem
    `--no-x-browser`. Seam X_BROWSERS_ATIVOS (testes) sobrepõe a leitura real."""
    if getattr(a, "no_x_browser", False):
        return False
    if X_BROWSERS_ATIVOS is not None:
        try:
            return bool(X_BROWSERS_ATIVOS(campanha))
        except Exception:
            pass
    if campanha is None:
        return False
    return bool(_x_browser_da_campanha(campanha).get("browser"))


def _instagram_browsers_ativo(a, campanha=None) -> bool:
    """Instagram browser-first só quando o grupo/campanha DECLARA o browser
    (`instagram_browsers.<grupo>` ou `posting_profiles.<campanha>` no settings)
    e sem `--no-instagram-browser`. Seam INSTAGRAM_BROWSERS_ATIVOS (testes)."""
    if getattr(a, "no_instagram_browser", False):
        return False
    if INSTAGRAM_BROWSERS_ATIVOS is not None:
        try:
            return bool(INSTAGRAM_BROWSERS_ATIVOS(campanha))
        except Exception:
            pass
    if campanha is None:
        return False
    return bool(_instagram_browser_da_campanha(campanha).get("browser"))


def _youtube_browsers_ativo(a, campanha=None) -> bool:
    """YouTube browser-first só quando o grupo/campanha DECLARA o browser
    (`youtube_browsers.<grupo>` ou `posting_profiles.<campanha>` no settings)
    e sem `--no-youtube-browser`. Seam YOUTUBE_BROWSERS_ATIVOS (testes)."""
    if getattr(a, "no_youtube_browser", False):
        return False
    if YOUTUBE_BROWSERS_ATIVOS is not None:
        try:
            return bool(YOUTUBE_BROWSERS_ATIVOS(campanha))
        except Exception:
            pass
    if campanha is None:
        return False
    return bool(_youtube_browser_da_campanha(campanha).get("browser"))


def _facebook_browsers_ativo(a, campanha=None) -> bool:
    """Facebook browser-first só quando o grupo/campanha DECLARA o browser
    (`facebook_browsers.<grupo>` ou `posting_profiles.<campanha>` no settings)
    e sem `--no-facebook-browser`. Seam FACEBOOK_BROWSERS_ATIVOS (testes)."""
    if getattr(a, "no_facebook_browser", False):
        return False
    if FACEBOOK_BROWSERS_ATIVOS is not None:
        try:
            return bool(FACEBOOK_BROWSERS_ATIVOS(campanha))
        except Exception:
            pass
    if campanha is None:
        return False
    return bool(_facebook_browser_da_campanha(campanha).get("browser"))


def _metodos_rota(plats, a, campanha=None) -> dict:
    from factories.campaign.browserpost import montar_plano_rota
    camp = campanha if campanha is not None else getattr(a, "_campanha_rota", None)
    return montar_plano_rota(plats, tiktok_browser=_tiktok_browser_ativo(a),
                             x_browser=_x_browser_ativo(a, camp),
                             instagram_browser=_instagram_browsers_ativo(a, camp),
                             youtube_browser=_youtube_browsers_ativo(a, camp),
                             facebook_browser=_facebook_browsers_ativo(a, camp))


def _eh_ambiguo_postiz(e) -> bool:
    """Criação AMBÍGUA no Postiz (pode ter criado): NUNCA repetir via Postiz nem
    via browser. Marcações: codigo postiz_ambiguo/ambigu*, attrs ambiguo, ou
    texto (ambígua/não repetida/pode ter criado) — mesma regra de browserpost."""
    if getattr(e, "ambiguo", False) is True:
        return True
    codigo = str(getattr(e, "codigo", "") or "").lower()
    if "ambigu" in codigo or codigo == CODIGO_POSTIZ_AMBIGUO:
        return True
    texto = str(e or "").lower()
    return any(m in texto for m in ("ambígua", "ambigua", "ambiguo", "não repetida",
                                    "nao repetida", "não repetir", "nao repetir",
                                    "pode ter criado", "pode ter publicado"))


def _codigo_de(e) -> str:
    return str(getattr(e, "codigo", "") or "")


def _registra_falha(plano: dict, pl: str, metodo_tentado: str, erro: str, codigo: str = "",
                    erro_postiz: str = "") -> None:
    """Ledger de falhas no MESMO registro (chave nova ``falhas``; ``posts`` fica
    só de publicações — dedupe/coletor intactos). Falha de escrita aqui não pode
    derrubar o fluxo: vira aviso impresso."""
    from core import atomicio
    reg, reg_p = plano["registro"], plano["registro_path"]
    try:
        with _REG_LOCK:
            reg.setdefault("falhas", []).append({
                "plataforma": pl, "metodo": metodo_tentado, "via": metodo_tentado,
                "erro": str(erro)[:400], "codigo": str(codigo or ""),
                **({"erro_postiz": str(erro_postiz)[:400]} if erro_postiz else {}),
                "em": datetime.now().isoformat(timespec="seconds")})
            atomicio.write_json(reg_p, reg, indent=2)
    except Exception as fe:  # noqa: BLE001 - ledger de falha é diagnóstico, não o envio
        print(f"AVISO: não consegui gravar falha de {pl} em {reg_p} ({fe})")


def _paralelo_ativo(a, browser_plats, postiz_plats) -> bool:
    return bool(browser_plats and postiz_plats and not getattr(a, "no_parallel", False))


def _texto_rota_paralelo(plats, metodos: dict, a) -> list:
    """Linhas do plano de execução (dry-run fiel): trilhas, paralelismo e fallback previstos."""
    browser_plats = [p for p in plats if metodos.get(p) == "browser"]
    postiz_plats = [p for p in plats if metodos.get(p) != "browser"]
    timeout_s = float(getattr(a, "parallel_timeout", 0) or 0)
    linhas = []
    if browser_plats and postiz_plats and not getattr(a, "no_parallel", False):
        linhas.append(f"paralelo: browser({','.join(browser_plats)}) ∥ postiz({','.join(postiz_plats)}) "
                      f"em trilhas independentes (threads/futures, sem sessão compartilhada; "
                      f"timeout={timeout_s:.0f}s se --parallel-timeout>0, senão sem timeout extra)")
    elif browser_plats and postiz_plats:
        linhas.append(f"sequencial (--no-parallel): browser({','.join(browser_plats)}) "
                      f"depois postiz({','.join(postiz_plats)})")
    else:
        linhas.append("paralelo: (uma trilha só) "
                      + (f"browser({','.join(browser_plats)})" if browser_plats else f"postiz({','.join(postiz_plats)})"))
    if getattr(a, "no_browser_fallback", False):
        linhas.append("fallback previsto: desligado (--no-browser-fallback); falha clara do Postiz = erro, sem browser")
    elif postiz_plats:
        linhas.append(f"fallback previsto: {','.join(postiz_plats)} -> browser 1x só nas não publicadas e só em "
                      "recusa/falha CLARA do Postiz; ambíguo (postiz_ambiguo) = sem retry; "
                      "sem driver browser = browser_fallback_nao_implementado:<plataforma>")
    ws = workspace_postiz_atual()
    if ws:
        linhas.append(f"workspace: {ws.get('email', '?')} (chave via env {ws.get('api_key_env', '?')}; "
                      f"TikTok no perfil do grupo"
                      + (f", trava @{ws['tiktok_username']}" if ws.get("tiktok_username") else ", sem trava de conta")
                      + ")")
    return linhas


def _publicar_via_browser(pl: str, mp4, texto: str, titulo: str, a, clip_label: str = "",
                          workspace=None, comentario_fixo: str = "", tiktok_browser_cfg=None,
                          x_browser_cfg=None, instagram_browser_cfg=None,
                          youtube_browser_cfg=None, facebook_browser_cfg=None,
                          indice_posts=None) -> dict:
    """Publica 1 plataforma pelo navegador (Edge/browse). Devolve {'url', ...}.

    Com workspace do grupo, o TikTok recebe a trava de conta (`conta_esperada`) e a origem
    do perfil; `workspace` vem explícito do plano (a trilha roda em thread, sem o ContextVar).
    Browser browse do grupo (`tiktok_browser_cfg` do plano, resolvido de
    `postiz_workspaces.<grupo>.tiktok_browser`/`tiktok_browsers.<grupo>`): vira
    `browser_id` explícito do driver — browser configurado ausente/desconectado é
    `browser_errado` ANTES do upload, NUNCA fallback p/ o browser padrão.
    Sem workspace e sem browser declarado, comportamento atual (seams de teste
    não recebem kwargs novos).
    `comentario_fixo` (cta/pergunta do plano) vai ao driver do TikTok: ele NÃO posta o
    comentário, só registra o pendente nomeado até Privacidade=Todos."""
    ws = dict(workspace) if workspace is not None else workspace_postiz_atual()
    cfg = dict(tiktok_browser_cfg or {})
    if ws.get("tiktok_browser") and not cfg.get("browser"):
        cfg["browser"] = ws["tiktok_browser"]
        if ws.get("tiktok_username"):
            cfg.setdefault("tiktok_username", ws["tiktok_username"])
    kw: dict = {}
    if pl == "tiktok" and comentario_fixo:
        kw["comentario_fixo"] = comentario_fixo
    if pl == "tiktok" and cfg.get("browser"):
        kw["browser_id"] = cfg["browser"]
    if ws and pl == "tiktok":
        if ws.get("tiktok_username"):
            kw["conta_esperada"] = ws["tiktok_username"]
            sufixo = f" (browser {cfg['browser']})" if cfg.get("browser") else ""
            kw["origem"] = f"perfil {ws.get('email', '?')} via browse{sufixo}"
        elif cfg.get("tiktok_username"):
            kw["conta_esperada"] = cfg["tiktok_username"]
            kw["origem"] = (f"perfil {ws.get('email', '?')} via browse"
                            + (f" (browser {cfg['browser']})" if cfg.get("browser") else ""))
        else:  # sem trava declarada, não inventar "perfil do grupo": sai na conta logada (legado) com aviso
            print(f"[postiz] AVISO: workspace {ws.get('email', '?')} sem tiktok_username — TikTok sai na conta "
                  "logada no Edge, sem trava de conta")
    elif pl == "tiktok" and cfg.get("tiktok_username"):
        kw["conta_esperada"] = cfg["tiktok_username"]
        kw["origem"] = ("via browse" + (f" (browser {cfg['browser']})" if cfg.get("browser") else ""))
    elif pl == "tiktok" and cfg.get("browser"):
        print(f"[postiz] AVISO: browser {cfg['browser']} declarado sem tiktok_username — TikTok sai na conta "
              "logada nesse browser, sem trava de conta")
    if pl == "x":
        xcfg = dict(x_browser_cfg or {})
        if xcfg.get("browser"):
            kw["browser_id"] = xcfg["browser"]
        if xcfg.get("x_username"):
            kw["conta_esperada"] = xcfg["x_username"]
            kw["origem"] = ("via browse" + (f" (browser {xcfg['browser']})" if xcfg.get("browser") else ""))
        elif xcfg.get("browser"):
            print(f"[postiz] AVISO: browser {xcfg['browser']} declarado sem x_username — X sai na conta "
                  "logada nesse browser, sem trava de conta")
        if BROWSERPOST_X is not None:
            r = BROWSERPOST_X(mp4, texto, clip_label=clip_label, **kw)
            return {"url": str((r or {}).get("url") or ""), **(r or {})} if isinstance(r, dict) else {"url": str(r or "")}
    if pl == "instagram":
        icfg = dict(instagram_browser_cfg or {})
        if icfg.get("browser"):
            kw["browser_id"] = icfg["browser"]
        if icfg.get("instagram_username"):
            kw["conta_esperada"] = icfg["instagram_username"]
            kw["origem"] = ("via browse" + (f" (browser {icfg['browser']})" if icfg.get("browser") else ""))
        elif icfg.get("browser"):
            print(f"[postiz] AVISO: browser {icfg['browser']} declarado sem instagram_username — Instagram sai na conta "
                  "logada nesse browser, sem trava de conta")
        if BROWSERPOST_INSTAGRAM is not None:
            r = BROWSERPOST_INSTAGRAM(mp4, texto, clip_label=clip_label, **kw)
            return {"url": str((r or {}).get("url") or ""), **(r or {})} if isinstance(r, dict) else {"url": str(r or "")}
    if pl == "youtube":
        ycfg = dict(youtube_browser_cfg or {})
        if ycfg.get("browser"):
            kw["browser_id"] = ycfg["browser"]
        canal_yt = ycfg.get("youtube_channel") or ycfg.get("channel") or ycfg.get("handle") or ""
        if canal_yt:
            kw["conta_esperada"] = canal_yt
            kw["origem"] = ("via browse" + (f" (browser {ycfg['browser']})" if ycfg.get("browser") else ""))
        elif ycfg.get("browser"):
            print(f"[postiz] AVISO: browser {ycfg['browser']} declarado sem youtube_channel — YouTube sai na conta "
                  "logada nesse browser, sem trava de canal")
        if BROWSERPOST_YOUTUBE is not None:
            r = BROWSERPOST_YOUTUBE(mp4, texto, titulo=titulo, clip_label=clip_label, **kw)
            return {"url": str((r or {}).get("url") or ""), **(r or {})} if isinstance(r, dict) else {"url": str(r or "")}
    if pl == "facebook":
        fcfg = dict(facebook_browser_cfg or {})
        if fcfg.get("browser"):
            kw["browser_id"] = fcfg["browser"]
        conta_fb = fcfg.get("facebook_account") or fcfg.get("account") or fcfg.get("handle") or ""
        if conta_fb:
            kw["conta_esperada"] = conta_fb
            kw["origem"] = ("via browse" + (f" (browser {fcfg['browser']})" if fcfg.get("browser") else ""))
        elif fcfg.get("browser"):
            print(f"[postiz] AVISO: browser {fcfg['browser']} declarado sem facebook_account — Facebook sai na conta "
                  "logada nesse browser, sem trava de conta")
        kw["indice_posts"] = indice_posts or []
        if BROWSERPOST_FACEBOOK is not None:
            r = BROWSERPOST_FACEBOOK(mp4, texto, clip_label=clip_label, **kw)
            return {"url": str((r or {}).get("url") or ""), **(r or {})} if isinstance(r, dict) else {"url": str(r or "")}
    if indice_posts:
        kw.setdefault("indice_posts", indice_posts)
    if pl == "tiktok" and BROWSERPOST_TIKTOK is not None:
        r = BROWSERPOST_TIKTOK(mp4, texto, clip_label=clip_label, **kw)
        return {"url": str((r or {}).get("url") or ""), **(r or {})} if isinstance(r, dict) else {"url": str(r or "")}
    if BROWSER_FALLBACK is not None:
        r = BROWSER_FALLBACK(pl, mp4, texto, titulo, clip_label=clip_label)
        return {"url": str((r or {}).get("url") or ""), **(r or {})} if isinstance(r, dict) else {"url": str(r or "")}
    from factories.campaign import browserpost
    grupo = f"tiktok-{clip_label or 'clip'}" if pl == "tiktok" else f"browser-{pl}-{clip_label or 'clip'}"
    return browserpost.publicar_por_browser(pl, mp4, legenda=texto, titulo=titulo, grupo=grupo,
                                            clip_label=clip_label, **kw)


def _registra_publicacao_browser(plano, a, pl: str, iid: str, resultado: dict, metodo: str,
                                 erro_postiz: str = "") -> None:
    """Registro interno da publicação browser (mesmo arquivo do Postiz; via/metodo
    nomeados, url_post/releaseURL, erro/codigo e origem Edge pessoal/browse)."""
    from core import atomicio
    reg, reg_p, mp4 = plano["registro"], plano["registro_path"], plano["mp4_por_pl"][pl]
    pf_erros = plano.get("preflight_erros") or []
    url = str((resultado or {}).get("url") or (resultado or {}).get("url_post")
              or (resultado or {}).get("releaseURL") or "")
    # Estado pós-publicação do driver (TikTok: "em_analise_somente_eu"/"Todos" +
    # comentário fixo pendente nomeado) — vai ao registro sem derrubar o post.
    extra_browser: dict = {}
    for _k in ("estado_publicacao", "privacidade", "sob_analise", "verificacoes",
               "anti_duplicata", "comentario_fixo", "modal_publicar_agora_clicks", "browser"):
        if isinstance(resultado, dict) and _k in resultado:
            extra_browser[_k] = resultado[_k]
    with _REG_LOCK:
        if plano.get("_abandonada") is not None and plano["_abandonada"].is_set():
            return  # trilha abandonada (--parallel-timeout): nada de registro tardio
        reg["posts"].append({
            "integracao": iid, "plataforma": pl, "data": plano["data"], "midia": url,
            "arquivo": Path(mp4).name, "visibilidade": "", "resposta": {"releaseURL": url},
            "via": "browser" if metodo == "browser" else "browser_fallback", "metodo": metodo,
            "url_post": url, "releaseURL": url, "erro": "", "codigo": "",
            "origem": str((resultado or {}).get("origem") or "Edge pessoal via extensão browse"),
            **extra_browser,
            **({"erro_postiz": str(erro_postiz)[:400]} if erro_postiz else {}),
            **({"estado": "draft"} if plano.get("draft") else {}),
            **({"preflight_ignorado": pf_erros, "ignorado_em": datetime.now().isoformat(timespec="seconds")} if pf_erros else {})})
        atomicio.write_json(reg_p, reg, indent=2)


def _fallback_browser_restantes(plano, a, postiz_plats, erro_postiz) -> None:
    """Fallback browser EXATAMENTE 1x por plataforma ainda NÃO publicada (dedupe
    pelo registro). Só para falha CLARA do Postiz — chamador barra ambíguo antes.
    Plataforma sem driver: ``browser_fallback_nao_implementado:<pl>`` nomeado,
    nunca finge sucesso. Levanta SystemExit se alguma restante falhar."""
    registrados = {str(p.get("plataforma") or "") for p in (plano["registro"].get("posts") or [])}
    restantes = [pl for pl in postiz_plats if pl not in registrados]
    if not restantes:
        raise erro_postiz if isinstance(erro_postiz, BaseException) else SystemExit(str(erro_postiz))
    falhas = []
    for pl in restantes:
        try:
            iid = next((i for i, p in plano["canais"].items() if p == pl), "")
            t = plano["textos"][pl]
            res = _publicar_via_browser(pl, plano["mp4_por_pl"][pl], t["texto"], t.get("titulo", ""), a,
                                        clip_label=str(getattr(a, "clip", "") or ""),
                                        workspace=plano.get("postiz_workspace"),
                                        comentario_fixo=(plano.get("perguntas") or {}).get(pl, ""),
                                        tiktok_browser_cfg=plano.get("tiktok_browser_cfg"),
                                        x_browser_cfg=plano.get("x_browser_cfg"),
                                        instagram_browser_cfg=plano.get("instagram_browser_cfg"),
                                        youtube_browser_cfg=plano.get("youtube_browser_cfg"),
                                        facebook_browser_cfg=plano.get("facebook_browser_cfg"),
                                        indice_posts=plano.get("indice_posts"))
            _registra_publicacao_browser(plano, a, pl, iid, res, "browser_fallback",
                                         erro_postiz=str(erro_postiz))
            print(f"publicado {pl} via browser_fallback ({res.get('origem') or 'Edge pessoal/browse'}; Postiz falhou: {str(erro_postiz)[:120]}) -> {res.get('url', '')}")
        except Exception as fe:  # noqa: BLE001 - nomeia e segue para a próxima plataforma
            codigo = _codigo_de(fe) or ("browser_fallback_nao_implementado"
                                         if "browser_fallback_nao_implementado" in str(fe) else "")
            msg = str(fe)
            if codigo.startswith("browser_fallback_nao_implementado") and f":{pl}" not in msg:
                msg = f"browser_fallback_nao_implementado:{pl}: {msg}"
            _registra_falha(plano, pl, "browser_fallback", msg, codigo, erro_postiz=str(erro_postiz))
            falhas.append(f"{pl}: {msg}")
    if falhas:
        raise SystemExit(f"{erro_postiz}; fallback browser falhou: {'; '.join(falhas)}")
    print(f"[rota] Postiz falhou ({str(erro_postiz)[:120]}); restantes publicadas via browser_fallback: {', '.join(restantes)}")


def _executar_envio(plano: dict, a) -> None:
    """Roteia por plataforma com trilhas independentes em paralelo (futures):

    - TikTok (browser-first) ∥ bloco Postiz (YouTube/Instagram/Facebook/X):
      cada trilha roda sem sessão mutável compartilhada (sessão browse é criada
      por chamada em `browserpost`; o registro é serializado por `_REG_LOCK`).
      ``--no-parallel`` volta ao sequencial; ``--parallel-timeout <s>`` =
      timeout das trilhas (0 = sem timeout extra; subprocessos já têm os seus).
      Timeout NOMEADO (``paralelo_timeout``) é resultado ambíguo: sem retry.
    - Demais: Postiz primeiro; ok => browser NÃO toca naquela plataforma
      (dedupe estrito). Falha/recusa CLARA => fallback browser 1x só nas não
      publicadas. Falha AMBÍGUA (``postiz_ambiguo``) => NUNCA repetir via
      browser nem Postiz — erro nomeado, sem fallback.
    """
    metodos = plano.get("metodo_por_plataforma") or _metodos_rota(plano["plats"], a)
    browser_plats = [pl for pl in plano["plats"] if metodos.get(pl) == "browser"]
    postiz_plats = [pl for pl in plano["plats"] if metodos.get(pl) != "browser"]
    timeout_s = float(getattr(a, "parallel_timeout", 0) or 0)
    # trilha abandonada por --parallel-timeout: o evento (por execução, em AMBAS as
    # cópias do plano) barra qualquer escrita tardia no registro de quem terminar depois
    abandonada = threading.Event()
    plano["_abandonada"] = abandonada
    if timeout_s < 0:
        raise SystemExit("--parallel-timeout: use >= 0 segundos (0 = sem timeout extra)")

    def _trilha_browser():
        definir_workspace_postiz(plano.get("postiz_workspace") or None)  # thread não herda ContextVar da main
        for pl in browser_plats:
            iid = next((i for i, p in plano["canais"].items() if p == pl), "")
            t = plano["textos"][pl]
            res = _publicar_via_browser(pl, plano["mp4_por_pl"][pl], t["texto"], t.get("titulo", ""), a,
                                        clip_label=str(getattr(a, "clip", "") or ""),
                                        workspace=plano.get("postiz_workspace"),
                                        comentario_fixo=(plano.get("perguntas") or {}).get(pl, ""),
                                        tiktok_browser_cfg=plano.get("tiktok_browser_cfg"),
                                        x_browser_cfg=plano.get("x_browser_cfg"),
                                        instagram_browser_cfg=plano.get("instagram_browser_cfg"),
                                        youtube_browser_cfg=plano.get("youtube_browser_cfg"),
                                        facebook_browser_cfg=plano.get("facebook_browser_cfg"),
                                        indice_posts=plano.get("indice_posts"))
            _registra_publicacao_browser(plano, a, pl, iid, res, "browser")
            print(f"publicado {pl} via browser ({res.get('origem') or 'Edge pessoal/browse'}) -> {res.get('url', '')} ({plano['registro_path']})")
            _cf = res.get("comentario_fixo") if isinstance(res, dict) else None
            if isinstance(_cf, dict) and _cf.get("status") == "pendente":
                print(f"  comentario_fixo PENDENTE ({_cf.get('codigo', '')}): {_cf.get('motivo', '')}")

    plano_p = dict(plano)  # shallow: "_abandonada" (mesmo Event) e "registro" (dict) são compartilhados
    plano_p["canais"] = {i: p for i, p in plano["canais"].items() if p in postiz_plats}
    plano_p["plats"] = postiz_plats
    plano_p["metodo_por_plataforma"] = metodos

    def _trilha_postiz():
        definir_workspace_postiz(plano.get("postiz_workspace") or None)  # idem: chave/bloqueio CLI certos na thread
        _executar_postiz_corpo(plano_p, a)

    erro_browser = erro_postiz = None
    if _paralelo_ativo(a, browser_plats, postiz_plats):
        print(f"[paralelo] trilhas: browser({','.join(browser_plats)}) ∥ postiz({','.join(postiz_plats)})"
              + (f" timeout={timeout_s:.0f}s" if timeout_s > 0 else ""))
        from factories.campaign.browserpost import _executor_daemon  # threads daemon: trilha abandonada não trava o exit
        ex = _executor_daemon(2, "clippia-post")
        fut_b = ex.submit(_trilha_browser)
        fut_p = ex.submit(_trilha_postiz)
        fim = (time.monotonic() + timeout_s) if timeout_s > 0 else None
        rotulos = ((fut_b, "browser"), (fut_p, "postiz"))
        try:
            for fut, nome in rotulos:
                restante = None if fim is None else max(0.0, fim - time.monotonic())
                try:
                    fut.result(timeout=restante)
                except concurrent.futures.TimeoutError:
                    abandonada.set()  # trilha abandonada não grava mais nada no registro
                    e_to = SystemExit(
                        f"paralelo_timeout:{nome}: trilha {nome} não concluiu em {timeout_s:.0f}s; "
                        f"resultado ambíguo — confira o registro/Edge/Postiz antes de repetir "
                        f"(nenhum retry automático; registro={plano['registro_path']})")
                    e_to.codigo = CODIGO_PARALELO_TIMEOUT  # type: ignore[attr-defined]
                    for pl in (browser_plats if nome == "browser" else postiz_plats):
                        _registra_falha(plano, pl, nome, str(e_to), CODIGO_PARALELO_TIMEOUT)
                    raise e_to
                except BaseException as e:  # noqa: BLE001 - coletado e tratado na thread principal
                    if nome == "browser":
                        if erro_browser is None:
                            erro_browser = e
                    elif erro_postiz is None:
                        erro_postiz = e
        finally:
            ex.shutdown(wait=False, cancel_futures=True)
    else:
        if browser_plats:
            try:
                _trilha_browser()
            except BaseException as e:  # noqa: BLE001 - mesma semântica do paralelo: não perde o Postiz já decidido
                erro_browser = e
        if postiz_plats:
            try:
                _trilha_postiz()
            except BaseException as e:  # noqa: BLE001
                erro_postiz = e

    if erro_postiz is not None:
        if _eh_ambiguo_postiz(erro_postiz):
            for pl in postiz_plats:
                _registra_falha(plano, pl, "postiz", str(erro_postiz), CODIGO_POSTIZ_AMBIGUO)
            msg_amb = str(erro_postiz)
            if not msg_amb.startswith(CODIGO_POSTIZ_AMBIGUO):
                msg_amb = f"{CODIGO_POSTIZ_AMBIGUO}: {msg_amb}"
            e_amb = SystemExit(msg_amb)
            e_amb.codigo = CODIGO_POSTIZ_AMBIGUO  # type: ignore[attr-defined]
            if erro_browser is not None:
                e_amb = SystemExit(f"{msg_amb}; browser também falhou: {erro_browser}")
                e_amb.codigo = CODIGO_POSTIZ_AMBIGUO  # type: ignore[attr-defined]
            raise e_amb
        if getattr(a, "no_browser_fallback", False):
            for pl in postiz_plats:
                _registra_falha(plano, pl, "postiz", str(erro_postiz), _codigo_de(erro_postiz))
            raise erro_postiz if isinstance(erro_postiz, BaseException) else SystemExit(str(erro_postiz))
        # Falha clara: fallback 1x só nas não publicadas (inclui o caso de só
        # algumas registradas antes da falha na trilha Postiz).
        if erro_browser is not None:
            for pl in browser_plats:
                _registra_falha(plano, pl, "browser", str(erro_browser), _codigo_de(erro_browser))
        try:
            _fallback_browser_restantes(plano, a, postiz_plats, erro_postiz)
        except BaseException:
            if erro_browser is not None:
                raise SystemExit(f"{erro_postiz}; browser (trilha primária) também falhou: {erro_browser}")
            raise
        if erro_browser is not None:
            raise SystemExit(f"browser falhou: {erro_browser}; Postiz falhou e o fallback cobriu as demais "
                             f"(confira o registro {plano['registro_path']})")
        return
    if erro_browser is not None:
        for pl in browser_plats:
            _registra_falha(plano, pl, "browser", str(erro_browser), _codigo_de(erro_browser))
        raise erro_browser if isinstance(erro_browser, BaseException) else SystemExit(str(erro_browser))


def cmd_post_send(a, campanha=None) -> dict:
    global VIA
    definir_workspace_postiz(None)  # contexto limpo; resolver_plano define o da campanha
    try:
        plano = resolver_plano(a, campanha)
    except SystemExit as exc:
        _msg = str(exc)
        if "episode" in _msg and "obrigat" in _msg:
            print(f"ERRO episodio_obrigatorio: {_msg.splitlines()[0][:200]}. "
                  f"rode: clippia post-send --campaign {getattr(a, 'campaign', '<campanha>')} "
                  f"--clip {getattr(a, 'clip', '<C##>')} --episode <id-da-lista>")
        raise
    canais = plano["canais"]
    plats = plano["plats"]
    textos = plano["textos"]
    perguntas = plano["perguntas"]
    mp4_por_pl = plano["mp4_por_pl"]
    data = plano["data"]
    vis = plano["vis"]
    draft = plano["draft"]
    tipo_post = plano["tipo_post"]
    metodos = plano.get("metodo_por_plataforma") or _metodos_rota(plats, a)
    for iid, pl in canais.items():
        t = textos[pl]
        extra = f" título={t['titulo'][:100]!r} visibilidade={vis}" if pl == "youtube" else ""
        if draft:
            extra += " tipo=draft"
        origem_metodo = " (Edge pessoal/browse)" if metodos.get(pl) == "browser" else ""
        print(f"[{'POSTAR' if a.confirm else 'DRY-RUN'}] {pl} id={iid} metodo={metodos.get(pl, 'postiz')}{origem_metodo} data={data}{extra}\n  arquivo: {mp4_por_pl[pl]}\n  texto: {t['texto']}\n  comentário fixado: {perguntas[pl]}")
    print("rota: " + ", ".join(f"{pl}->{metodos.get(pl, 'postiz')}" for pl in plats)
          + " (youtube/instagram/facebook/x: Postiz primeiro, browser só em fallback, salvo declaração da campanha;"
          + (" tiktok: browser (Edge pessoal/browse), Postiz fora da rota" if metodos.get("tiktok") == "browser" else " tiktok: Postiz (--no-tiktok-browser)")
          + ("; x: browser (grupo com x_browsers), Postiz fora da rota" if (plano.get("x_browser_ativo") or metodos.get("x") == "browser") else "; x: Postiz (--no-x-browser ou sem x_browsers)")
          + ("; instagram: browser (grupo/campanha com browser declarado), Postiz fora da rota" if (plano.get("instagram_browser_ativo") or metodos.get("instagram") == "browser") else "; instagram: Postiz (--no-instagram-browser ou sem browser declarado)")
          + ("; youtube: browser (grupo/campanha com browser declarado), Postiz fora da rota" if (plano.get("youtube_browser_ativo") or metodos.get("youtube") == "browser") else "; youtube: Postiz (--no-youtube-browser ou sem browser declarado)")
          + ("; facebook: browser (grupo/campanha com browser declarado), Postiz fora da rota" if (plano.get("facebook_browser_ativo") or metodos.get("facebook") == "browser") else "; facebook: Postiz (--no-facebook-browser ou sem browser declarado)")
          + ")")
    for _linha in _texto_rota_paralelo(plats, metodos, a):
        print(_linha)
    def _confirm_cmd_ps() -> str:
        """Molde `_confirm_cmd` do post-upload (:2225): comando exato com
        --confirm, preservando as flags desta chamada."""
        parts = ["clippia", "post-send", "--campaign", str(getattr(a, "campaign", "") or ""),
                 "--clip", str(getattr(a, "clip", "") or "")]
        for k in ("episode", "platforms", "versions", "integration"):
            v = str(getattr(a, k, "") or "").strip()
            if v:
                parts += [f"--{k}", v]
        when = str(getattr(a, "when", "+12m") or "+12m").strip()
        if when and when != "+12m":
            parts += ["--when", when]
        via = str(getattr(a, "via", "auto") or "auto").strip()
        if via and via != "auto":
            parts += ["--via", via]
        for k in ("public", "private", "draft", "again", "ignore_preflight",
                  "no_tiktok_browser", "no_x_browser", "no_instagram_browser",
                  "no_youtube_browser", "no_facebook_browser", "no_browser_fallback"):
            if getattr(a, k, False):
                parts += [f"--{k.replace('_', '-')}"]
        if getattr(a, "no_parallel", False):
            parts.append("--no-parallel")
        _pto = float(getattr(a, "parallel_timeout", 0) or 0)
        if _pto > 0:
            parts += ["--parallel-timeout", str(_pto)]
        parts.append("--confirm")
        return " ".join(parts)

    if not a.confirm:
        if VIA != "cli" and _api_creds()[1]:
            print(f"payload API: POST /public/v1/posts tipo={tipo_post} data={data} integrações={len(canais)} (1 chamada agrupada; mídia sobe só com --confirm)")
        print("DRY-RUN: nada enviado. Use --confirm para postar.")
        _prox = _confirm_cmd_ps()
        _dados = {"proximo_passo": _prox}
        from factories.campaign import nextstep as NS
        NS.imprimir_proximo_passo(_prox, None, dados=_dados,
                                  resultado={"texto": _prox, "comando": _prox,
                                             "estado": "pendente_confirm"})
        return _dados
    _executar_envio(plano, a)
    # Pós-envio: aponta coleta+submit no molde `_cmd_submit` do
    # contentrewards-links (:1956); retorno dict mínimo (callers ignoram o
    # retorno hoje — conferido: só CLI/testes chamam cmd_post_send).
    _prox = ("clippia contentrewards-links --campaign "
             f"{str(getattr(a, 'campaign', '') or '')} --clip "
             f"{str(getattr(a, 'clip', '') or '')} --submit")
    _dados = {"proximo_passo": _prox}
    from factories.campaign import nextstep as NS
    NS.imprimir_proximo_passo(_prox, None, dados=_dados,
                              resultado={"texto": _prox, "comando": _prox,
                                         "estado": "pos_envio"})
    return _dados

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
    """Perfil do modo profile legado opt-in (padrão = Edge pessoal via browse)."""
    return _CRN.perfil_padrao(str(getattr(a, "cr_profile", "") or ""))


def _cr_cdp(a) -> str:
    """CDP de navegador JÁ aberto p/ anexar (aba nova temporária): --cr-cdp-url ou env CLIPPIA_CR_CDP_URL.
    Aceita também "auto"/"browser"/"own" (porta padrão 9222) para usar o navegador real do usuário."""
    return str(getattr(a, "cr_cdp_url", "") or os.environ.get("CLIPPIA_CR_CDP_URL", "") or "").strip()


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
    """Resolução do id: --campaign-id > documentos/campanha.yaml (external_id/url) > campanha.json.
    Flag divergente do YAML recusa (campaign_id_conflitante), nunca vence em silêncio."""
    flag = str(getattr(a, "campaign_id", "") or "").strip()
    root = getattr(c, "root", None)
    if root is not None:
        return _CRN.resolver_campaign_id(Path(root), flag, campanha_json=_campanha_cfg(c))
    return _CRN._id_final(flag, _cr_id_yaml(c), _campanha_cfg(c))


def _cr_destino(a, c) -> dict:
    """Destino da submissão (--submit/--login): Content Rewards vs Whop/Reach, decidido pela
    campanha (host da url/source em campanha.yaml/campanha.json); ver `destino_submissao`."""
    flag = str(getattr(a, "campaign_id", "") or "").strip()
    root = getattr(c, "root", None)
    if root is not None:
        return _CRN.destino_submissao(Path(root), flag, campanha_json=_campanha_cfg(c))
    return _CRN.destino_submissao(None, flag or _cr_id_yaml(c), campanha_json=_campanha_cfg(c))


def _cr_nome_destino(destino) -> str:
    return "Whop/Reach" if isinstance(destino, dict) and destino.get("tipo") == "whop" else "Content Rewards"


_cr_dt = _CRN.parse_dt
_cr_deadline = _CRN.prazo_de
_cr_post_id = _CRN.post_id
_cr_url = _CRN.url_publica


def _cr_missing_url(post_id: str):
    """Fallback somente-leitura: `posts:missing` (conteúdo do provedor para post sem
    release ID). Devolve a 1ª URL http encontrada na resposta, ou None."""
    if not post_id:
        return None
    if workspace_postiz_atual():
        return None  # CLI global lê outro workspace; sem equivalente aqui, o coletor segue pelos campos da lista API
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
    if workspace_postiz_atual():  # lista via API do workspace (CLI global é outro workspace)
        fmt = lambda d: d.strftime("%Y-%m-%dT%H:%M:%S.000Z")  # noqa: E731
        if datas:
            ini, fim = fmt(min(datas) - timedelta(days=2)), fmt(max(datas) + timedelta(days=2))
        else:
            agora = datetime.now(timezone.utc)
            ini, fim = fmt(agora - timedelta(days=7)), fmt(agora + timedelta(days=1))
        status, dados, erro = _api("GET", f"/posts?startDate={ini}&endDate={fim}", leitura=True)
        if status not in (200, 201):
            raise RuntimeError(f"posts:list via API do workspace falhou (HTTP {status}): {erro}")
        posts = dados.get("posts") if isinstance(dados, dict) else dados
        return [i for i in posts if isinstance(i, dict)] if isinstance(posts, list) else []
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
    _definir_workspace_da_campanha(c)  # coleta lê o workspace do grupo (não o global)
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
        destino_login = _cr_destino(a, c)
        cid_login = destino_login["campaign_id"]
        nome_login = _cr_nome_destino(destino_login)
        cdp_url = _cr_cdp(a)
        browser_modo = str(getattr(a, "browser", "auto") or "auto").strip().lower()
        sessao_factory = None
        modo_resolvido = browser_modo
        if CR_LOGIN is None:
            from factories.campaign import crsubmit
            sessao_factory, modo_resolvido = crsubmit.criar_sessao_factory(
                browser=browser_modo, perfil=_cr_perfil(a), headless=False, cdp_url=cdp_url,
                browser_id=str(getattr(a, "browser_id", "") or ""))
        elif cdp_url:
            modo_resolvido = "cdp"
        elif browser_modo in ("extension", "browse"):
            modo_resolvido = "extension"
        elif browser_modo in ("cdp", "profile"):
            modo_resolvido = browser_modo
        else:
            modo_resolvido = "profile"
        if CR_LOGIN is None and modo_resolvido == "extension":
            dados_login = {
                "schema": "contentrewards/1", "clip": str(a.clip).upper(), "login": False,
                "campaign_id": cid_login, "destino": destino_login, "modo_browser": modo_resolvido,
                "erro": "login_manual_no_browser_real",
                "instrucao": (f"Faça login no {nome_login} ({destino_login['origem']}) no navegador real "
                              "conectado à extensão browse e rode --submit de novo."),
            }
            print("ERRO: modo extension (browser real via browse): não há perfil dedicado para abrir. "
                  f"Faça login no {nome_login} ({destino_login['origem']}) no navegador real conectado à extensão browse e rode --submit de novo.")
            e = SystemExit(1)
            e.dados = dados_login
            raise e
        login_kw = dict(transporte=CR_LOGIN, perfil=_cr_perfil(a),
                        timeout_s=float(getattr(a, "login_timeout", 180) or 180))
        if sessao_factory is not None:
            login_kw["sessao_factory"] = sessao_factory
        elif cdp_url:
            login_kw["cdp_url"] = cdp_url
        ok_login = bool(_CRN.login(cid_login, destino=destino_login, **login_kw))
        dados_login = {"schema": "contentrewards/1", "clip": str(a.clip).upper(), "login": ok_login,
                       "campaign_id": cid_login, "destino": destino_login,
                       "perfil": str(_cr_perfil(a)), "cdp_url": cdp_url,
                       "modo_browser": modo_resolvido}
        if ok_login:
            if modo_resolvido == "cdp":
                alvo = f"navegador anexado via CDP ({cdp_url or 'porta padrão 9222'})"
            else:
                alvo = f"perfil dedicado {_cr_perfil(a)}"
            print(f"OK: sessão do {nome_login} logada no {alvo} (campanha {cid_login} em {destino_login['origem']}); "
                  "a submissão automática (--submit) está liberada")
            return dados_login
        if modo_resolvido == "cdp":
            print(f"ERRO: login não concluído dentro do prazo; confirme que está logado no {nome_login} ({destino_login['origem']}) no navegador anexado e rode --login/--submit de novo")
        else:
            print(f"ERRO: login não concluído dentro do prazo; refaça --login e entre no {nome_login} no navegador que abriu (página: {destino_login['url_campanha']})")
        e = SystemExit(1)
        e.dados = dados_login
        raise e
    tiktok_url = str(getattr(a, "tiktok_url", "") or "")
    coletado = _CRN.coletar(reg_posts, consultar=_cr_listar, wait_s=wait_s, intervalo_s=intervalo_s,
                             tiktok_url=tiktok_url, dormir=SLEEP, missing_url=_cr_missing_url)
    plataformas, pendentes, links = coletado["plataformas"], coletado["pendentes"], coletado["links"]
    prazo = {k: coletado[k] for k in ("envio_utc", "envio_local", "deadline_utc", "deadline_local") if k in coletado}
    try:   # destino é obrigatório só no --submit; na coleta pura é best-effort (nunca derruba os links)
        destino_info = _cr_destino(a, c)
    except SystemExit:
        destino_info = None
    nome_destino = _cr_nome_destino(destino_info)
    dados = {"schema": "contentrewards/1", "clip": clip_id, "campanha": str(getattr(c, "name", "") or ""),
             "registro": str(reg_p), **prazo, "deadline": prazo.get("deadline_utc", ""),
             "plataformas": plataformas, "links": links, "pendentes": pendentes,
             "estado": {p: s.get("status", "") for p, s in plataformas.items()}}
    if destino_info is not None:
        dados["destino"] = destino_info
    print(f"contentrewards {clip_id}: envio={prazo.get('envio_local', '?')} deadline(envio+30min)={prazo.get('deadline_local', '?')} ({prazo.get('deadline_utc', '?')})")
    for pl in sorted(plataformas):
        s = plataformas[pl]
        if s.get("url"):
            print(f"  {pl}: {s['url']}")
        else:
            print(f"  {pl}: PENDENTE {pendentes.get(pl, '')}")
    if links:
        print(f"links para colar no {nome_destino}:")
        for pl in sorted(links):
            print(f"  {pl} {links[pl]}")
    # Fase 3 (PRD postagem §5): plano CR automático após a coleta — monta/expõe o plano
    # (dedupe só pelo ledger local, sem rede) SEM submeter; submissão real só com
    # --submit (confirmação explícita). Sem ela, o plano vira pendência nomeada.
    from factories.campaign import crsubmit as _crs_auto
    _ledger_norm_auto = {_crs_auto.normalizar_url(x.get("url", ""))
                         for x in (reg.get("contentrewards_submissoes") or [])
                         if isinstance(x, dict) and x.get("ok") and x.get("url")}
    dados["plano_cr"] = []
    for _item in _CRN.montar_plano(coletado, ""):
        _ja = _crs_auto.normalizar_url(_item["url"]) in _ledger_norm_auto
        dados["plano_cr"].append({"plataforma": _item["platform"], "url": _item["url"],
                                  "acao": "pular" if _ja else "submeter",
                                  "motivo": "ja_cadastrado" if _ja else ""})
    _cmd_submit = " ".join(p for p in [
        "clippia contentrewards-links --campaign", str(a.campaign), "--clip", clip_id,
        *(["--tiktok-url", tiktok_url] if tiktok_url else []),
        *(["--campaign-id", str(getattr(a, "campaign_id", "") or "")]
          if str(getattr(a, "campaign_id", "") or "").strip() else []),
        "--submit"] if p)
    if not getattr(a, "submit", False) and any(i["acao"] == "submeter" for i in dados["plano_cr"]):
        dados["cr_status"] = "PENDENTE"
        dados["cr_motivo"] = "cr_dry_run" if getattr(a, "dry_run", False) else "cr_nao_submetido"
        dados["cr_proximo_passo"] = _cmd_submit
        print(f"PENDENTE {dados['cr_motivo']}: plano CR pronto ({len(dados['plano_cr'])} item(ns), "
              f"deadline {prazo.get('deadline_local', '?')}); submissão só com confirmação explícita")
        print(f"proximo passo: {_cmd_submit}")
    submit = bool(getattr(a, "submit", False) or getattr(a, "dry_run", False))
    falhas_submit = []
    if submit:
        from factories.campaign import crsubmit
        try:
            destino = destino_info if destino_info is not None else _cr_destino(a, c)
        except SystemExit as exc:
            cod = getattr(exc, "codigo", "") or "destino_desconhecido"
            dados["erro_submissao"] = cod
            dados["erro_submissao_codigo"] = cod
            print(f"ERRO submissão: {cod}: {exc} (nada submetido)")
            print(f"ERRO destino_nao_resolvido: {str(exc).splitlines()[0][:200]} (nada submetido). "
                  f"rode: clippia contentrewards-links --campaign {a.campaign} --clip {clip_id} "
                  "--submit --campaign-id <uuid-do-destino> "
                  "(ou configure external_id/url em documentos/campanha.yaml)")
            e = SystemExit(1)
            e.dados = dados
            raise e
        nome_destino = _cr_nome_destino(destino)
        cid = destino["campaign_id"]
        dados["destino"] = destino
        dados["campaign_id"] = cid
        ledger = reg.get("contentrewards_submissoes") or []
        # Dedupe por campanha: submissão ok registrada em OUTRA campaign_id não pula
        # esta (incidente C16: ok na jake-paul bloqueava o reenvio à patrick-bet-david).
        # Registro sem campaign_id (legado) conta como desta campanha.
        ledger_norm = {crsubmit.normalizar_url(x.get("url", "")) for x in ledger
                       if isinstance(x, dict) and x.get("ok") and x.get("url")
                       and str(x.get("campaign_id") or "") in ("", cid)}
        itens = _CRN.montar_plano(coletado, cid, tiktok_url=tiktok_url)
        itens_tuplas = [(i["platform"], i["url"]) for i in itens]   # crsubmit.planejar fala tuplas, como sempre
        browser_modo = str(getattr(a, "browser", "auto") or "auto").strip().lower()
        sessao_factory = None
        modo_resolvido = browser_modo
        cdp_url = _cr_cdp(a)
        if CR_SUBMIT is None and not getattr(a, "dry_run", False):
            sessao_factory, modo_resolvido = crsubmit.criar_sessao_factory(
                browser=browser_modo, perfil=_cr_perfil(a),
                headless=bool(getattr(a, "headless", False)), cdp_url=cdp_url,
                browser_id=str(getattr(a, "browser_id", "") or ""))
        elif cdp_url:
            modo_resolvido = "cdp"
        elif browser_modo in ("extension", "browse"):
            modo_resolvido = "extension"
        elif browser_modo in ("cdp", "profile"):
            modo_resolvido = browser_modo
        else:
            modo_resolvido = browser_modo  # auto não resolvido (dry-run/seam)
        dados["modo_browser"] = modo_resolvido
        if getattr(a, "dry_run", False):
            dados["modo_submissao"] = "dry-run"
            if destino.get("tipo") == "whop":
                from factories.campaign import whopsubmit
                plano = whopsubmit.planejar_whop(itens_tuplas, cid, destino["url_campanha"], ledger_norm=ledger_norm)
                dados["submissoes"] = [{**{k: i[k] for k in ("plataforma", "url", "acao", "motivo")},
                                        "destino": "whop", "pagina": i["pagina"], "acoes": i["acoes"]} for i in plano]
                for i in plano:
                    if i["acao"] == "submeter":
                        print(f"[DRY-RUN submit] Whop DOM pagina={destino['url_campanha']} plataforma={i['plataforma']} url={i['url']} acoes={' > '.join(i['acoes'])}")
                    else:
                        print(f"[DRY-RUN submit] PULAR ja_cadastrado {i['plataforma']} {i['url']} pagina={destino['url_campanha']}")
            else:
                plano = crsubmit.planejar(itens_tuplas, cid, ledger_norm=ledger_norm)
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
                submit_kw = dict(transporte=CR_SUBMIT, perfil=_cr_perfil(a), destino=destino,
                                 headless=bool(getattr(a, "headless", False)), ledger_norm=ledger_norm)
                if destino.get("tipo") == "whop":
                    # ledger por plataforma DURANTE o loop DOM: se o processo morrer
                    # depois de um Enviar, o OK já está gravado (não só no retorno).
                    def _ledger_agora(r, _ledger=ledger, _reg=reg, _reg_p=reg_p, _cid=cid, _destino=destino):
                        if not (r.get("ok") and r.get("acao") == "submeter"):
                            return
                        chave = (r.get("plataforma"), crsubmit.normalizar_url(r.get("url", "")))
                        if chave in {(x.get("plataforma"), crsubmit.normalizar_url(x.get("url", "")))
                                     for x in _ledger if isinstance(x, dict) and x.get("url")}:
                            return
                        _ledger.append({"plataforma": r["plataforma"], "url": r["url"], "ok": True,
                                        "submission_id": r.get("submission_id", ""), "http": r.get("http", 0),
                                        "campaign_id": _cid, "destino": _destino.get("tipo", ""),
                                        "em": datetime.now(timezone.utc).isoformat(timespec="seconds")})
                        _reg["contentrewards_submissoes"] = _ledger
                        from core import atomicio
                        atomicio.write_json(_reg_p, _reg, indent=2)
                    submit_kw["on_result"] = _ledger_agora
                if sessao_factory is not None:
                    submit_kw["sessao_factory"] = sessao_factory
                elif cdp_url:
                    submit_kw["cdp_url"] = cdp_url
                saida = _CRN.submeter(cid, itens, **submit_kw)
            except Exception as exc:
                eh_login = type(exc).__name__ == "LoginNecessario" or getattr(exc, "codigo", "") == "login_necessario"
                dados["submissoes"] = []
                dados["erro_submissao"] = "login_necessario" if eh_login else str(exc)[:300]
                dados["erro_submissao_codigo"] = "login_necessario" if eh_login else str(getattr(exc, "codigo", "") or "")
                dados["erro_submissao_status"] = getattr(exc, "status", None)
                dados["erro_submissao_corpo"] = str(getattr(exc, "corpo", "") or "")[:300]
                if eh_login and modo_resolvido == "extension":
                    dica = f" Faça login no {nome_destino} ({destino['origem']}) no navegador real conectado à extensão browse e rode --submit de novo."
                elif eh_login:
                    dica = f" Rode `clippia contentrewards-links --campaign <c> --clip <C##> --login` uma vez (login no {nome_destino} em {destino['origem']}) e tente de novo."
                else:
                    dica = ""
                print(f"ERRO submissão: {exc}" + dica)
                e = SystemExit(1)
                e.dados = dados
                raise e
            submissoes = saida.get("resultados") or []
            dados["submissoes"] = submissoes
            for r in submissoes:
                if r.get("acao") == "pular":
                    print(f"  submit PULAR ja_cadastrado {r['plataforma']}: {r['url']}")
                elif r.get("ok"):
                    ev = r.get("evidencia") or r.get("confirmacao") or ""
                    print(f"  submit OK {r['plataforma']}: id={r.get('submission_id') or '?'} http={r.get('http')}" + (f" evidencia={ev}" if ev else "") + f" {r['url']}")
                else:
                    print(f"  submit FALHOU {r['plataforma']}: http={r.get('http')} erro={r.get('erro', '')} {r['url']}")
                    falhas_submit.append(r)
            ja_ledger = {(x.get("plataforma"), crsubmit.normalizar_url(x.get("url", "")))
                         for x in ledger if isinstance(x, dict) and x.get("url")}
            n_ledger = len(ledger)
            falhas_reg = reg.get("contentrewards_falhas") or []
            n_falhas = len(falhas_reg)
            for r in submissoes:
                chave_ledger = (r.get("plataforma"), crsubmit.normalizar_url(r.get("url", "")))
                if r.get("ok") and r.get("acao") == "submeter" and chave_ledger not in ja_ledger:
                    ledger.append({"plataforma": r["plataforma"], "url": r["url"], "ok": True,
                                   "submission_id": r.get("submission_id", ""), "http": r.get("http", 0),
                                   "campaign_id": cid, "destino": destino.get("tipo", ""),
                                   "em": datetime.now(timezone.utc).isoformat(timespec="seconds")})
                    ja_ledger.add(chave_ledger)
                elif not r.get("ok") and r.get("acao") == "submeter":
                    # Evidência da falha gravada (Fase 3): sem isto, falha parcial só
                    # existia em stdout/dados em memória. Não entra no ledger de dedupe
                    # (ledger_norm só lê ok) — re-rodar --submit retenta só o que falhou.
                    falhas_reg.append({"plataforma": r.get("plataforma", ""), "url": r.get("url", ""),
                                       "ok": False, "http": r.get("http", 0), "erro": r.get("erro", ""),
                                       "campaign_id": cid, "em": datetime.now(timezone.utc).isoformat(timespec="seconds")})
            if len(ledger) != n_ledger or len(falhas_reg) != n_falhas:
                reg["contentrewards_submissoes"] = ledger
                reg["contentrewards_falhas"] = falhas_reg
                from core import atomicio
                atomicio.write_json(reg_p, reg, indent=2)
            if not falhas_submit:
                dados["cr_status"] = "OK"
    if falhas_submit:
        dados["cr_status"] = "ERRO"
        dados["cr_motivo"] = "cr_submit_falhou"
        dados["cr_proximo_passo"] = _cmd_submit
        print(f"ERRO: submissão falhou em {', '.join(r['plataforma'] for r in falhas_submit)} "
              f"(comprovantes e falhas gravados em {reg_p})")
        print(f"proximo passo: {_cmd_submit}  (re-rodar retenta só o que falhou; já cadastrado pula pelo ledger — não reenviar cego)")
        e = SystemExit(1)
        e.dados = dados
        raise e
    if pendentes:
        print(f"ERRO: pendente(s) ao fim do wait: {', '.join(sorted(pendentes))} — cadastre os links acima até {prazo.get('deadline_local', '?')} e trate o restante (--tiktok-url para TikTok manual)")
        for _pl in sorted(pendentes):
            print(f"  pendente {_pl}: {pendentes[_pl]}")
        prox_pend = (f"rode de novo `clippia contentrewards-links --campaign <c> --clip {clip_id} --wait 0` "
                     "quando publicar no Postiz (YT/IG vêm do posts:list); TikTok fora do Postiz: "
                     f"`--tiktok-url <url>`; depois --submit --dry-run p/ conferir o plano")
        print(f"proximo passo: {prox_pend}")
        dados["proximo_passo"] = prox_pend
        e = SystemExit(1)
        e.dados = dados  # cli/output.py preserva em `dados` mesmo com exit !=0
        raise e
    if submit and not getattr(a, "dry_run", False):
        print(f"OK: links coletados e submetidos ao {nome_destino} ({dados.get('destino', {}).get('origem', '')}) (comprovantes em dados.submissoes); deadline era {prazo.get('deadline_local', '?')}")
    elif submit:
        print(f"OK: dry-run montou as submissões no {nome_destino}; rode sem --dry-run até {prazo.get('deadline_local', '?')}")
    else:
        print(f"OK: todos os links coletados; cadastre no {nome_destino} até {prazo.get('deadline_local', '?')} (ou rode com --submit)")
    # Última linha (bônus): dono único imprime; comando do molde `_cmd_submit`
    # quando ainda há o que submeter, texto de conclusão quando não há.
    from factories.campaign import nextstep as NS
    if (submit and getattr(a, "dry_run", False)) or \
            (not submit and any(i["acao"] == "submeter" for i in dados["plano_cr"])):
        _res = {"texto": _cmd_submit, "comando": _cmd_submit, "estado": "pendente_submit"}
    elif submit:
        _res = {"texto": f"links coletados e submetidos ao {nome_destino}; nada a coletar/submeter para {clip_id}",
                "comando": "", "estado": "concluido"}
    else:
        _res = {"texto": f"todos os links já cadastrados no {nome_destino} para {clip_id}; nada a submeter",
                "comando": "", "estado": "concluido"}
    NS.imprimir_proximo_passo(a.campaign, None, dados=dados, resultado=_res)
    return dados


def _linha_integracao(i: dict) -> str:
    estado = "off" if i.get("disabled") else "on "
    return f"    [{estado}] {str(i.get('identifier', '?')):10} {i.get('name', '')} <{i.get('profile', '')}> id={i.get('id')}"


def _resumo_plataforma(det: dict) -> str:
    t = det.get("texto") or {}
    titulo = str(t.get("titulo") or "").strip()
    texto = str(t.get("texto") or "").strip()
    comentario = str(det.get("pergunta") or "").strip()
    mp4 = det.get("mp4")
    mp4_nome = Path(mp4).name if mp4 else "(sem mp4)"
    conta = det.get("nome") or det.get("perfil") or det.get("username") or det.get("integration_id") or "?"
    perfil = det.get("perfil") or det.get("username") or ""
    conta_fmt = f"{conta}" + (f" <{perfil}>" if perfil and perfil != conta else "")
    linhas = [
        f"  - {det.get('plataforma')}: conta={conta_fmt} (id={det.get('integration_id')}) metodo={det.get('metodo') or 'postiz'}",
        f"      versao: {det.get('versao') or '?'}",
        f"      arquivo: {mp4} ({mp4_nome})",
        f"      titulo: {titulo}",
        f"      texto: {texto}",
        f"      comentario_fixado: {comentario or '(nenhum)'}",
    ]
    return "\n".join(linhas)


def cmd_post_upload(a, campanha=None) -> dict:
    """Fase 1 (cola guiada): post-check + dry-run completo e PARA. Nada enviado.
    Fase 2 (--confirm): encadeia send real -> coleta releaseURL com wait limitado."""
    from core.cliplayout import parse_clip_ref
    from core.policy import FilePolicy
    from factories.edit.api import post_io

    if campanha is None:
        from core.paths import Campaign
        campanha = Campaign.find(a.campaign)
    c = campanha
    clip_ref = parse_clip_ref(c.root, a.clip)
    folder = clip_ref.folder
    clip_label = f"C{clip_ref.number:03d}"
    wait_s = int(getattr(a, "wait", CR_ESPERA_PADRAO_S) or 0)
    intervalo_s = int(getattr(a, "interval", CR_INTERVALO_PADRAO_S) or 1)
    if wait_s < 0 or intervalo_s < 1:
        raise SystemExit("--wait/--interval: use --wait >=0 e --interval >=1 (segundos)")

    print("=== post-upload (cola de postagem) ===")
    print(f"clip: {clip_label} ({folder.name})")
    print(f"campanha: {getattr(c, 'name', a.campaign)}")

    # 1) Check bloqueante (post.yaml + post.md x politica/spec vigente)
    policy = FilePolicy().load(c)
    achados = post_io.check_post(folder, policy)
    erros = [f for f in achados if f.get("nivel") == "ERRO"]
    avisos_check = [f for f in achados if f.get("nivel") == "AVISO"]
    print("")
    print("[check] post-check (post.yaml + post.md x politica/spec vigente)")
    if not achados:
        print("  OK: sem achados")
    else:
        for f in achados:
            print(f"  {f.get('nivel', '')}: [{f.get('codigo', 'post')}] {f.get('msg', '')}")
        if not erros:
            print("  OK: sem ERRO (há avisos)")
    if erros:
        codigos = {f.get("codigo") for f in erros}
        ep = str(getattr(a, "episode", "") or "").strip()
        ep_flag = f" --episode {ep}" if ep else ""
        if codigos & {"post_ausente", "post_stale", "post_md_divergente", "sem_versao_vigente"}:
            prox = f"clippia post-build --campaign {a.campaign}{ep_flag} --clip {clip_label}"
        else:
            prox = f"corrigir {post_io.post_path(folder)} e rodar novamente"
        print("")
        print(f"ERRO check: {len(erros)} ERRO(s) no post-check; nada enviado")
        print(f"proximo passo: {prox}")
        raise SystemExit(f"post-upload: post-check com ERRO ({', '.join(sorted(codigos - {None}))}); nada enviado")

    def _confirm_cmd(*, force_again: bool = False) -> str:
        parts = ["clippia", "post-upload", "--campaign", str(a.campaign), "--clip", clip_label]
        for k in ("episode", "platforms", "versions", "integration"):
            v = str(getattr(a, k, "") or "").strip()
            if v:
                parts += [f"--{k}", v]
        when = str(getattr(a, "when", "+12m") or "+12m").strip()
        if when and when != "+12m":
            parts += ["--when", when]
        via = str(getattr(a, "via", "auto") or "auto").strip()
        if via and via != "auto":
            parts += ["--via", via]
        wait_s = int(getattr(a, "wait", CR_ESPERA_PADRAO_S) or 0)
        intervalo_s = int(getattr(a, "interval", CR_INTERVALO_PADRAO_S) or 1)
        if wait_s != CR_ESPERA_PADRAO_S:
            parts += ["--wait", str(wait_s)]
        if intervalo_s != CR_INTERVALO_PADRAO_S:
            parts += ["--interval", str(intervalo_s)]
        tiktok_url = str(getattr(a, "tiktok_url", "") or "").strip()
        if tiktok_url:
            parts += ["--tiktok-url", tiktok_url]
        for k in ("private", "draft", "again", "ignore_preflight", "no_tiktok_browser", "no_x_browser", "no_instagram_browser", "no_youtube_browser", "no_facebook_browser", "no_browser_fallback"):
            if getattr(a, k, False) or (k == "again" and force_again):
                parts += [f"--{k.replace('_', '-')}"]
        if getattr(a, "no_parallel", False):
            parts.append("--no-parallel")
        _pto = float(getattr(a, "parallel_timeout", 0) or 0)
        if _pto > 0:
            parts += ["--parallel-timeout", str(_pto)]
        parts.append("--confirm")
        return " ".join(parts)

    # 2) Dry-run completo (resolve conta/arquivo/texto/when; nada enviado)
    try:
        plano = resolver_plano(a, campanha=c, emitir_avisos=False)
    except SystemExit as e:
        print("")
        print(f"ERRO dry-run: {e}")
        msg = str(e)
        ep = str(getattr(a, "episode", "") or "").strip()
        ep_flag = f" --episode {ep}" if ep else ""
        if "post_stale" in msg or "post.yaml" in msg:
            prox = f"clippia post-build --campaign {a.campaign}{ep_flag} --clip {clip_label}"
        elif "sem mp4" in msg:
            prox = f"renderizar o clipe {clip_label} (sem mp4); use clippia render --campaign {a.campaign} --spec <_fontes/<v>/clip.yaml> --recipe <receita>"
        elif "pré-voo com ERRO" in msg or "pre-voo com ERRO" in msg:
            prox = f"corrigir o preflight do clipe e rodar novamente"
        elif "já postado" in msg:
            prox = _confirm_cmd(force_again=True) + "  (somente com decisao explicita de repostar)"
        else:
            prox = "corrigir o erro acima e rodar novamente"
        print(f"proximo passo: {prox}")
        raise

    grupo = plano.get("grupo") or {}
    print(f"grupo: {grupo.get('name') or '?'} ({grupo.get('id') or 'sem-id'})")
    print("")
    print("[plano] dry-run completo (nada enviado)")
    print(f"  when: {plano['data']} (entrada: {plano.get('when_raw') or '+12m'})")
    print(f"  visibilidade: {plano['vis']}" + ("  tipo=draft" if plano.get('draft') else ""))
    print(f"  registro: {plano['registro_path']}")
    if plano.get("preflight_path"):
        print(f"  preflight: {plano['preflight_path']}" + (" (com ERROs ignorados)" if plano.get('preflight_erros') else " (sem ERRO)"))
    else:
        print("  preflight: (nenhum preflight.md encontrado)")
    print("  plataformas:")
    for det in plano.get("detalhes") or []:
        print(_resumo_plataforma(det))
    _metodos_pu = plano.get("metodo_por_plataforma") or _metodos_rota(plano["plats"], a)
    for _linha in _texto_rota_paralelo(plano["plats"], _metodos_pu, a):
        print(f"  {_linha}")

    avisos = list(avisos_check) + [{"codigo": "aviso", "msg": m} for m in (plano.get("avisos") or [])]
    # avisos de stale/preflight já entram via check/plano; listar restantes explicitamente
    print("")
    print("[avisos]")
    if avisos:
        for av in avisos:
            if isinstance(av, dict):
                cod = av.get("codigo", "aviso")
                msg = av.get("msg", "")
                print(f"  - [{cod}] {msg}")
            else:
                print(f"  - {av}")
    else:
        print("  - (nenhum)")

    print("")
    confirm = bool(getattr(a, "confirm", False))
    if not confirm:
        print("PENDENTE confirmacao humana")
        print("motivo: check OK e dry-run completo; nada enviado")
        print(f"artefato: {plano['registro_path']}")
        confirm_cmd = _confirm_cmd()
        print(f"proximo passo: {confirm_cmd}")
        return {
            "status": "PENDENTE",
            "motivo": "check OK e dry-run completo; nada enviado",
            "clip": clip_label,
            "campanha": getattr(c, "name", a.campaign),
            "grupo": grupo,
            "when": plano["data"],
            "visibilidade": plano["vis"],
            "draft": bool(plano.get("draft")),
            "preflight": str(plano.get("preflight_path") or ""),
            "registro": str(plano["registro_path"]),
            "plataformas": [
                {
                    "plataforma": d.get("plataforma"),
                    "metodo": d.get("metodo") or (plano.get("metodo_por_plataforma") or {}).get(d.get("plataforma"), "postiz"),
                    "integration_id": d.get("integration_id"),
                    "conta": d.get("nome") or d.get("perfil") or d.get("username") or "",
                    "versao": d.get("versao"),
                    "arquivo": str(d.get("mp4") or ""),
                    "titulo": (d.get("texto") or {}).get("titulo", ""),
                    "comentario_fixado": d.get("pergunta") or "",
                }
                for d in (plano.get("detalhes") or [])
            ],
            "avisos": [av.get("msg") if isinstance(av, dict) else str(av) for av in avisos],
            "proximo_passo": confirm_cmd,
        }

    # 3) Send real (confirmado explicitamente)
    print("[confirmado] envio explicito (--confirm); executando post-send real")

    def _report_envio_falho(reg_p: Path, err: BaseException) -> None:
        reg_atual = {}
        try:
            reg_atual = json.loads(reg_p.read_text(encoding="utf-8")) if reg_p.exists() else {}
        except (OSError, ValueError):
            reg_atual = {}
        enviados = [p for p in (reg_atual.get("posts") or []) if isinstance(p, dict)]
        print("")
        print(f"ERRO envio: {err}")
        if enviados:
            pls = ", ".join(str(p.get("plataforma", "?")) for p in enviados)
            print(f"estado parcial: {len(enviados)} plataforma(s) ja registradas no envio ({pls})")
            print(f"artefato: {reg_p}")
            print("proximo passo: confira o registro e o estado no Postiz; NAO reenvie cego (reenvio so com decisao explicita e --again/--platforms conforme o caso)")
        else:
            print(f"estado parcial: nenhuma plataforma registrada como enviada; registro: {reg_p}")
            print("proximo passo: corrija o erro acima e rode novamente o post-upload --confirm")

    try:
        _executar_envio(plano, a)
    except SystemExit as e:
        _report_envio_falho(Path(plano["registro_path"]), e)
        raise
    except Exception as e:
        _report_envio_falho(Path(plano["registro_path"]), e)
        raise SystemExit(str(e)) from e

    # 4) Coleta releaseURL com wait limitado (somente leitura)
    reg_p = Path(plano["registro_path"])
    print("")
    print("[coleta] releaseURL pos-envio (somente leitura, wait limitado)")
    tiktok_url = str(getattr(a, "tiktok_url", "") or "")
    try:
        reg_atual = json.loads(reg_p.read_text(encoding="utf-8")) if reg_p.exists() else {}
    except (OSError, ValueError) as e:
        print(f"ERRO coleta: registro pos-envio ilegivel em {reg_p}: {e}")
        prox = f"clippia contentrewards-links --campaign {a.campaign} --clip {clip_label}"
        print(f"proximo passo: {prox} (coleta read-only; envio ja registrado; NAO reenviar)")
        raise SystemExit(f"post-upload: envio feito mas coleta falhou ao ler registro ({e}); registro={reg_p}")
    enviados_ids = set(plano["canais"].keys())
    por_int = {}
    for p in (reg_atual.get("posts") or []):
        if isinstance(p, dict) and p.get("plataforma") and p.get("integracao") in enviados_ids:
            por_int[p["integracao"]] = p  # ultimo vence (again)
    reg_posts = list(por_int.values())
    if not tiktok_url:   # TikTok publicado pelo driver browser: o link dele resolve a coleta
        for p in reg_posts:
            if p.get("plataforma") == "tiktok" and p.get("via") in ("browser", "browser_fallback") and p.get("url_post"):
                tiktok_url = str(p["url_post"])
                break
    if not reg_posts:
        prox = f"clippia contentrewards-links --campaign {a.campaign} --clip {clip_label}"
        print(f"ERRO coleta: registro sem posts para coletar em {reg_p}")
        print(f"proximo passo: {prox} (NAO reenviar)")
        raise SystemExit(f"post-upload: envio feito mas registro sem posts para coletar ({reg_p})")

    try:
        datas = [d for d in (_CRN.parse_dt(p.get("data")) for p in reg_posts) if d is not None]
        prazo = _CRN.prazo_de(min(datas).isoformat() if datas else "")
    except Exception:
        prazo = {}

    try:  # destino p/ as mensagens da coleta (Whop/Reach x Content Rewards); best-effort, nunca derruba o fluxo
        destino_upload = _cr_destino(a, c)
    except (SystemExit, Exception):
        destino_upload = None
    nome_destino_upload = _cr_nome_destino(destino_upload)

    try:
        coletado = _CRN.coletar(reg_posts, consultar=_cr_listar, wait_s=wait_s, intervalo_s=intervalo_s,
                                 tiktok_url=tiktok_url, dormir=SLEEP, missing_url=_cr_missing_url)
    except Exception as e:
        prox = f"clippia contentrewards-links --campaign {a.campaign} --clip {clip_label}"
        print("")
        print(f"ERRO coleta pos-envio: {e}")
        print(f"estado: envio confirmado e registro gravado; coleta releaseURL falhou")
        print(f"artefato: {reg_p}")
        if prazo.get("deadline_local"):
            print(f"deadline {nome_destino_upload} (envio+30min): {prazo.get('deadline_local', '?')} ({prazo.get('deadline_utc', '?')})")
        print(f"proximo passo: {prox} (coleta read-only; NAO reenviar)")
        raise SystemExit(f"post-upload: envio feito mas coleta falhou ({e}); registro={reg_p}")
    plataformas, pendentes, links = coletado["plataformas"], coletado["pendentes"], coletado["links"]
    prazo = {k: coletado[k] for k in ("envio_utc", "envio_local", "deadline_utc", "deadline_local") if k in coletado}
    print("")
    print(f"[{nome_destino_upload}] deadline (envio+30min): {prazo.get('deadline_local', '?')} ({prazo.get('deadline_utc', '?')})")
    for pl in sorted(plataformas):
        st = plataformas[pl]
        if st.get("url"):
            print(f"  {pl}: {st['url']}")
        else:
            print(f"  {pl}: PENDENTE {pendentes.get(pl, '')}")
    if links:
        print(f"links para colar no {nome_destino_upload}:")
        for pl in sorted(links):
            print(f"  {pl} {links[pl]}")

    dados = {
        "status": "OK" if not pendentes else "PENDENTE",
        "clip": clip_label,
        "campanha": getattr(c, "name", a.campaign),
        "registro": str(reg_p),
        "envio": {
            "confirmado": True,
            "when": plano["data"],
            "visibilidade": plano["vis"],
            "draft": bool(plano.get("draft")),
            "plataformas": [str(p.get("plataforma") or "") for p in reg_posts],
        },
        "coleta": {
            "links": links,
            "pendentes": pendentes,
            "deadline_utc": prazo.get("deadline_utc", ""),
            "deadline_local": prazo.get("deadline_local", ""),
            "wait_s": wait_s,
            "interval_s": intervalo_s,
        },
    }
    if destino_upload is not None:
        dados["destino"] = destino_upload

    if pendentes:
        prox = f"clippia contentrewards-links --campaign {a.campaign} --clip {clip_label}"
        motivo = f"envio confirmado e registro gravado; releaseURL/link pendente ({', '.join(sorted(pendentes))}); wait limitado {wait_s}s"
        print("")
        print(f"PENDENTE coleta: {', '.join(sorted(pendentes))}")
        print(f"motivo: {motivo}")
        print(f"artefato: {reg_p}")
        print(f"deadline {nome_destino_upload} (envio+30min): {prazo.get('deadline_local', '?')} ({prazo.get('deadline_utc', '?')})")
        print(f"proximo passo: {prox} (coleta read-only; NAO reenviar)")
        dados["motivo"] = motivo
        dados["proximo_passo"] = prox
        return dados

    motivo = f"envio confirmado, links coletados; cadastre no {nome_destino_upload} ate {prazo.get('deadline_local', '?')}"
    print("")
    print(f"OK: {motivo}")
    print(f"artefato: {reg_p}")
    print(f"proximo passo: cadastrar no {nome_destino_upload} ate {prazo.get('deadline_local', '?')} (submissao so com confirmacao explicita; Fase 3)")
    dados["motivo"] = motivo
    dados["proximo_passo"] = f"cadastrar no {nome_destino_upload} ate {prazo.get('deadline_local', '?')}"
    return dados


def cmd_postiz_accounts(a, campanha=None) -> None:
    """Inventário SOMENTE LEITURA: grupos do Postiz e, com --campaign, as contas do grupo resolvido da campanha."""
    global VIA
    VIA = ""
    definir_workspace_postiz(None)  # sem campanha = global; com campanha, _grupo_resolvido define o dela
    if a.campaign:
        from core.paths import Campaign
        c = campanha if campanha is not None else Campaign.find(a.campaign)
        # _grupo_resolvido já lista os grupos 1x e devolve id+nome (antes o cmd
        # chamava _customer_id + _grupos de novo só p/ recuperar o nome: 2 GETs).
        gid, gname, _fonte = _grupo_resolvido(c)
        lista = _lista_integracoes(gid)
        print(f"campanha: {c.name} (influenciador: {c.influenciador or '-'})")
        print(f"grupo postiz: {gname} ({gid})")
        for i in lista:
            print(_linha_integracao(i))
        if not lista:
            print("  (nenhuma integração neste grupo)")
        return
    print("grupos do Postiz:")
    for g in _grupos():
        lista = _lista_integracoes(g["id"])
        print(f"  {g['name']} ({g['id']}): {len(lista)} integração(ões)")
        for i in lista:
            print(_linha_integracao(i))


def add_parser(sub) -> None:
    u = sub.add_parser("post-upload", help="cola de postagem (Fase 1/2): check+dry-run; sem --confirm para e nada envia; com --confirm envia (TikTok via browser Edge pessoal/browse ∥ demais via Postiz, fallback browser 1x em falha clara) e coleta releaseURL (wait limitado)")
    u.add_argument("--campaign", required=True)
    u.add_argument("--clip", required=True, help="ex.: C005, 005 ou 5")
    u.add_argument("--episode", default="")
    u.add_argument("--platforms", default="", help="override: plataformas (vazio = campanha/todas conectadas)")
    u.add_argument("--versions", default="", help="override: mapa plataforma=versão (vazio = promovida)")
    u.add_argument("--integration", default="", help="override: ids de integração (pula grupo)")
    u.add_argument("--when", default="+12m", help="+Nm/+Nh ou ISO 8601 (default: +12m)")
    u.add_argument("--private", action="store_true", help="YouTube privado")
    u.add_argument("--draft", action="store_true", help="rascunho no Postiz (dry-run mostra tipo=draft)")
    u.add_argument("--again", action="store_true", help="permite replanejar clipe já postado (não reenvia)")
    u.add_argument("--ignore-preflight", action="store_true", help="ignora ERRO de preflight só com decisão explícita do usuário")
    u.add_argument("--via", choices=("auto", "api", "cli"), default="auto", help="resolução de canais: auto/api/cli")
    u.add_argument("--confirm", action="store_true", help="confirmação explícita: executa envio real e depois coleta releaseURL (wait limitado)")
    u.add_argument("--wait", type=int, default=CR_ESPERA_PADRAO_S, help=f"segundos de polling da coleta pós-envio (padrão {CR_ESPERA_PADRAO_S}; 0 = uma consulta)")
    u.add_argument("--interval", type=int, default=CR_INTERVALO_PADRAO_S, help=f"intervalo do polling em segundos (padrão {CR_INTERVALO_PADRAO_S})")
    u.add_argument("--tiktok-url", default="", help="link manual do TikTok publicado fora do Postiz (resolve pendência tiktok na coleta)")
    u.add_argument("--no-tiktok-browser", action="store_true", help="desliga a rota browser do TikTok (Edge pessoal/browse) e volta o TikTok ao Postiz")
    u.add_argument("--no-x-browser", action="store_true", help="desliga a rota browser do X (Edge pessoal/browse, grupo com x_browsers) e volta o X ao Postiz")
    u.add_argument("--no-instagram-browser", action="store_true", help="desliga a rota browser do Instagram (Edge pessoal/browse, grupo/campanha com instagram_browsers/posting_profiles) e volta o IG ao Postiz")
    u.add_argument("--no-youtube-browser", action="store_true", help="desliga a rota browser do YouTube (Edge pessoal/browse, grupo/campanha com youtube_browsers/posting_profiles) e volta o YouTube ao Postiz")
    u.add_argument("--no-facebook-browser", action="store_true", help="desliga a rota browser do Facebook (Edge pessoal/browse, grupo/campanha com facebook_browsers/posting_profiles) e volta o Facebook ao Postiz")
    u.add_argument("--no-browser-fallback", action="store_true", help="desliga o fallback browser 1x das plataformas via Postiz (youtube/instagram/facebook/x) em falha clara do Postiz")
    u.add_argument("--no-parallel", action="store_true", help="executa TikTok(browser) e bloco Postiz em sequência em vez de trilhas paralelas")
    u.add_argument("--parallel-timeout", type=float, default=0.0, help="segundos máximos das trilhas paralelas (0 = sem timeout extra); estouro = paralelo_timeout nomeado, sem retry (resultado ambíguo)")
    u.set_defaults(fn=cmd_post_upload)

    p = sub.add_parser("post-send", help="publica o clipe: TikTok via browser (Edge pessoal/browse) ∥ demais via Postiz com fallback browser 1x em falha clara (DRY-RUN sem --confirm)")
    p.add_argument("--campaign", required=True)
    p.add_argument("--clip", required=True)
    p.add_argument("--episode", default="")
    p.add_argument("--platforms", default="", help=f"vírgula: {','.join(PLATAFORMAS)}; vazio = postiz.platforms da campanha ou todas as suportadas conectadas no grupo")
    p.add_argument("--versions", default="", help="mapa plataforma=versão do clipe, ex. youtube=n,tiktok=o,facebook=n (MP4+texto de _fontes/<letra>/); plataforma fora do mapa usa a promovida; sem a flag, tudo na promovida")
    p.add_argument("--integration", default="", help="ids de integração separados por vírgula (pula a resolução de grupo)")
    p.add_argument("--when", default="+12m", help="+Nm/+Nh a partir de agora ou ISO 8601 (default: +12m)")
    p.add_argument("--public", action="store_true", help="(padrão desde 2026-12-10; mantido por compatibilidade)")
    p.add_argument("--private", action="store_true", help="YouTube privado (ortogonal a --draft: vale quando o rascunho for publicado)")
    p.add_argument("--draft", action="store_true", help="cria rascunho no Postiz (-t draft) em vez de agendar; -s continua exigido pelo CLI (usa --when); sem --confirm é dry-run")
    p.add_argument("--confirm", action="store_true")
    p.add_argument("--again", action="store_true")
    p.add_argument("--ignore-preflight", action="store_true", help="posta mesmo com ERRO no pré-voo (só por decisão explícita do usuário; fica registrado)")
    p.add_argument("--via", choices=("auto", "api", "cli"), default="auto", help="auto (padrão): API 1 chamada agrupada, CLI só em recusa; api: exige API; cli: caminho antigo 1 posts:create por integração")
    p.add_argument("--no-tiktok-browser", action="store_true", help="desliga a rota browser do TikTok (Edge pessoal/browse) e volta o TikTok ao Postiz")
    p.add_argument("--no-x-browser", action="store_true", help="desliga a rota browser do X (Edge pessoal/browse, grupo com x_browsers) e volta o X ao Postiz")
    p.add_argument("--no-instagram-browser", action="store_true", help="desliga a rota browser do Instagram (Edge pessoal/browse, grupo/campanha com instagram_browsers/posting_profiles) e volta o IG ao Postiz")
    p.add_argument("--no-youtube-browser", action="store_true", help="desliga a rota browser do YouTube (Edge pessoal/browse, grupo/campanha com youtube_browsers/posting_profiles) e volta o YouTube ao Postiz")
    p.add_argument("--no-facebook-browser", action="store_true", help="desliga a rota browser do Facebook (Edge pessoal/browse, grupo/campanha com facebook_browsers/posting_profiles) e volta o Facebook ao Postiz")
    p.add_argument("--no-browser-fallback", action="store_true", help="desliga o fallback browser 1x das plataformas via Postiz (youtube/instagram/facebook/x) em falha clara do Postiz")
    p.add_argument("--no-parallel", action="store_true", help="executa TikTok(browser) e bloco Postiz em sequência em vez de trilhas paralelas")
    p.add_argument("--parallel-timeout", type=float, default=0.0, help="segundos máximos das trilhas paralelas (0 = sem timeout extra); estouro = paralelo_timeout nomeado, sem retry (resultado ambíguo)")
    p.set_defaults(fn=cmd_post_send)
    q = sub.add_parser("postiz-accounts", help="lista grupos e contas conectadas do Postiz (somente leitura)")
    q.add_argument("--campaign", default="", help="com campanha: resolve o grupo dela e lista as contas; sem: lista todos os grupos")
    q.set_defaults(fn=cmd_postiz_accounts)
    for nome_cr in ("contentrewards-links", "contentrewards"):
        r = sub.add_parser(nome_cr, help="coleta os links públicos pós-envio (somente leitura) para cadastrar no destino da campanha (Content Rewards ou Whop/Reach) em até 30min")
        r.add_argument("--campaign", required=True)
        r.add_argument("--clip", required=True, help="ex.: C005, 005 ou 5 (lê .clippia/postiz/C##.json da campanha)")
        r.add_argument("--wait", type=int, default=CR_ESPERA_PADRAO_S, help=f"segundos de polling até publicar (padrão {CR_ESPERA_PADRAO_S}; 0 = uma consulta)")
        r.add_argument("--interval", type=int, default=CR_INTERVALO_PADRAO_S, help=f"intervalo do polling em segundos (padrão {CR_INTERVALO_PADRAO_S})")
        r.add_argument("--tiktok-url", default="", help="link manual do TikTok publicado fora do Postiz (TikTok Studio) — resolve a pendência tiktok")
        r.add_argument("--browser", choices=("auto", "extension", "cdp", "profile"), default="auto",
                       help="sessão do browser: auto (padrão, prefere o Edge pessoal via extensão browse conectada; se --cr-cdp-url/env, usa CDP; senão profile legado opt-in) | extension (Edge pessoal via browse) | cdp (anexa via CDP) | profile (perfil legado opt-in)")
        r.add_argument("--browser-id", default="", help="browser browse EXPLÍCITO do submit (id/nome do `browse status`, ex.: personal) — fail-closed sem fallback p/ o default quando declarado; vazio = padrão do browse (só modo extension)")
        r.add_argument("--submit", action="store_true", help="após coletar, submete cada link publicado no destino da campanha (roteado por url/source em campanha.yaml/campanha.json): Content Rewards via API na página logada; Whop/Reach via DOM (Enviar clipe) na página da campanha (sessão do browser; sem IA no loop)")
        r.add_argument("--dry-run", action="store_true", help="com --submit (ou sozinho): só monta e imprime o que seria enviado (POSTs no Content Rewards; ações DOM no Whop), sem submeter")
        r.add_argument("--campaign-id", default="", help="id da campanha no destino (UUID no Content Rewards; prod_... no Whop/Reach) — ou documentos/campanha.yaml (external_id/url/source) ou contentrewards.*/whop.* em campanha.json")
        r.add_argument("--login", action="store_true", help="login ÚNICO manual NO SITE DO DESTINO (Content Rewards ou Whop/Reach; modo profile/cdp: abre o navegador e espera você entrar; modo extension: mostra instrução para logar no navegador real — sem perfil dedicado)")
        r.add_argument("--login-timeout", type=int, default=180, help="segundos esperando o login manual (padrão 180; profile/cdp)")
        r.add_argument("--headless", action="store_true", help="submissão sem janela visível (exige login já feito no perfil; só profile/cdp)")
        r.add_argument("--cr-profile", default="", help="(modo profile/cdp legado opt-in) perfil do navegador. Padrão: .clippia/edge-cr-profile do repo; exige login separado. Prefira --browser extension (Edge pessoal via browse).")
        r.add_argument("--cr-cdp-url", nargs="?", const="auto", default="",
                       help="usar navegador já logado via CDP (attach): anexa e abre UMA ABA NOVA temporária. Passe a porta (ex.: 9222) ou use sem valor/'auto'. Exige browser iniciado com --remote-debugging-port=9222. Env: CLIPPIA_CR_CDP_URL. Em --browser auto, cdp_url explícito seleciona modo cdp.")
        r.set_defaults(fn=cmd_contentrewards)

    # delete-post: exclusão desacoplada por (clipe, plataforma) — dono do
    # fluxo é factories.campaign.postdelete (drivers + fases + ledger);
    # aqui só o registro fino do parser, no mesmo padrão post-upload/post-send.
    from factories.campaign.postdelete import _add_args as _del_add_args
    dp = sub.add_parser("delete-post", help="exclusão de post publicado por URL+ID exatos (fases discover->confirm->delete->verify->cr_remove); sem --confirm --confirm-url só registra o plano, zero cliques")
    _del_add_args(dp)
    dp.set_defaults(fn=_cmd_delete_post)

    # submit-queue: fila desacoplada do submit CR/Whop — dono do fluxo é
    # factories.campaign.submitqueue (estado em disco, sem guia esperando);
    # aqui só o registro fino do parser, mesmo padrão do delete-post.
    # NOTA (escopo): --submit-delay-min NÃO foi exposto no post-send/post-upload:
    # o atraso não muda a publicação (post-send segue publicando como hoje);
    # ele só agenda o submit (submit_at no post-job) — flag mora no post-job
    # (e o perfil vem de posting_profiles.submit_delay_min).
    from factories.campaign.submitqueue import _add_args as _sq_add_args
    sq = sub.add_parser("submit-queue", help="fila desacoplada de submit CR/Whop: atraso é só submit_at em disco (nenhuma guia espera); sem --submit só lista due/scheduled/expired (zero escrita); com --submit submete só os due com evidência real (idempotente, adota ledger sem reenviar)",
                        description="Fluxo: lista/submete a fila de submit CR/Whop pelo "
                                    "submit_at em disco (nenhuma guia espera); próximo comando "
                                    "típico: siga a última linha `proximo passo:` impressa "
                                    "(due -> com --submit; scheduled -> rode de novo após o "
                                    "submit_at). NÃO faça: não submeta antes do submit_at e "
                                    "não force expired sem OK explícito (--force-expired).")
    _sq_add_args(sq)
    sq.set_defaults(fn=_cmd_submit_queue)


def _cmd_delete_post(a, campanha=None) -> dict:
    """Ponte fina p/ `factories.campaign.postdelete.cmd_delete_post` (import
    preguiçoso: postdelete não entra no caminho de envio)."""
    from factories.campaign.postdelete import cmd_delete_post
    return cmd_delete_post(a, campanha)


def _cmd_submit_queue(a, campanha=None) -> dict:
    """Ponte fina p/ `factories.campaign.submitqueue.cmd_submit_queue` (import
    preguiçoso, mesmo padrão do delete-post)."""
    from factories.campaign.submitqueue import cmd_submit_queue
    return cmd_submit_queue(a, campanha)
