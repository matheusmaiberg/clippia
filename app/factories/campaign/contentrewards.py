"""Núcleo do Content Rewards pós-envio, desacoplado da CLI.

Só paths/valores/dicts e callables injetáveis: nada de argparse nem de objeto
Campaign. Quem chama (CLI em `factories/campaign/postsend.py`, ou o sistema de
processamento/app) monta o `consultar` (itens do Postiz), o `missing_url`
(fallback `posts:missing`) e o `dormir`, e recebe de `coletar` a mesma
estrutura que a CLI expõe em `dados` (links/estado/pendentes/deadline).

Transporte de submissão por destino (`destino_submissao`): Content Rewards continua em
`factories/campaign/crsubmit.py` (`submeter`/`garantir_login`, import lazy abaixo, sem
mudança — API inside da página logada); Whop/Reach vai a `factories/campaign/whopsubmit.py`
(DOM na página da campanha). O dedupe (ledger/`submitted_here`/`duplicate_post`) também
fica lá, sem mudança.
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core.ids import UUID_RE as _UUID_RE
from core.timeparse import parse_iso as _parse_iso

CR_PRAZO_MIN = 30                 # regra do usuário: clipe cadastrado no destino até envio+30min (qualquer destino)
CR_ESPERA_PADRAO_S = 180          # --wait padrão do coletor (polling curto, nunca infinito)
CR_INTERVALO_PADRAO_S = 15
CR_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{6,}$")
_CAMPANHA_URL_RE = re.compile(r"/campaigns/(" + _UUID_RE.pattern + r")")
ORIGEM_CR = "https://contentrewards.com"
ORIGEM_WHOP = "https://reachclipping.whop.site"
_TIPO_CR = "contentrewards"
_TIPO_WHOP = "whop"
_ERRO_ID = ("submissão automática exige o id da campanha (Content Rewards ou Whop/Reach): "
            "--campaign-id <uuid> (Content Rewards) ou --campaign-id prod_... (Whop), ou "
            "external_id/url em documentos/campanha.yaml ou contentrewards.campaign_id (ou .url) em campanha.json")


# ---------------------------------------------------------------- resolução do ID
_YAML_TOPO_RE = re.compile(
    r"(source|campaign_url|external_id|campaign_id|campaignId|url|id)\s*:\s*(.+?)\s*$")


def _yaml_topo_fallback(texto: str) -> dict:
    """Fallback do campanha.yaml INVÁLIDO: só chaves top-level (coluna 0) de
    destino/id. O YAML gerado pelo scraper pode vir inválido (ex.: dois-pontos
    sem aspas em `status_text:` — caso patrick-bet-david 2026-12-27) e o parse
    tolerante antigo descartava o arquivo inteiro, incluindo `source`/
    `external_id`/`url` válidos no topo -> destino_desconhecido no --submit."""
    out: dict = {}
    for linha in str(texto or "").splitlines():
        if not linha or linha[0] in " \t#":
            continue
        m = _YAML_TOPO_RE.match(linha)
        if m and m.group(1) not in out:
            v = m.group(2).strip().strip('"').strip("'")
            if v and not v.startswith(("[", "{")):
                out[m.group(1)] = v
    return out


def _campanha_yaml_dict(caminho) -> dict:
    """documentos/campanha.yaml como dict; ausente/ilegível/não-dict = {} (segue p/ o fallback).
    YAML inválido: extrai só source/url/id do topo (ver `_yaml_topo_fallback`)."""
    p = Path(caminho)
    if not p.is_file():
        return {}
    try:
        texto = p.read_text(encoding="utf-8-sig")
    except OSError:
        return {}
    try:
        import yaml

        dados = yaml.safe_load(texto)
    except Exception:
        return _yaml_topo_fallback(texto)
    return dados if isinstance(dados, dict) else {}


def _id_generico_de_url(url) -> str:
    """UUID no texto, senão o segmento após `/campaigns/` (Whop: `prod_...`); "" se não houver."""
    u = str(url or "").strip()
    if not u:
        return ""
    m = _UUID_RE.search(u)
    if m:
        return m.group(0)
    try:
        partes = [p for p in urllib.parse.urlsplit(u).path.split("/") if p]
    except ValueError:
        return ""
    for i, seg in enumerate(partes[:-1]):
        if seg.lower() == "campaigns" and partes[i + 1]:
            return partes[i + 1]
    return ""


def id_do_campanha_yaml(caminho) -> str:
    """`external_id` (id direto, preferido) ou id de `url` em documentos/campanha.yaml (UUID no
    Content Rewards; segmento `/campaigns/<id>` no Whop); ausente/ilegível/sem url = "" (segue p/ o próximo fallback)."""
    dados = _campanha_yaml_dict(caminho)
    for k in ("external_id", "campaign_id", "campaignId", "id"):
        v = str(dados.get(k) or "").strip()
        if v:
            m = _UUID_RE.search(v)
            return m.group(0) if m else v
    m = _CAMPANHA_URL_RE.search(str(dados.get("url") or ""))
    if m:
        return m.group(1)
    return _id_generico_de_url(dados.get("url"))


def _secao_json(cfg, nome: str) -> dict:
    sec = cfg.get(nome) if isinstance(cfg, dict) else None
    return sec if isinstance(sec, dict) else {}


def _id_de_secao(sec: dict) -> str:
    for k in ("campaign_id", "campaignId", "external_id", "id", "url"):
        v = str(sec.get(k) or "").strip()
        if not v:
            continue
        achado = _id_generico_de_url(v)
        if achado:
            return achado
        if k != "url":
            return v
    return ""


def _id_do_campanha_json(cfg) -> str:
    """Fallback de campanha.json: `contentrewards.*` primeiro (histórico), depois `whop.*`/`reach*`."""
    for nome in ("contentrewards", "whop", "reach", "reach-whop", "reach_whop"):
        achado = _id_de_secao(_secao_json(cfg, nome))
        if achado:
            return achado
    return ""


def _validar_flag_contra_yaml(flag: str, yaml_id: str) -> None:
    """Flag --campaign-id divergente do external_id/url de documentos/campanha.yaml =
    submissão pra campanha errada (incidente C16 patrick->jake-paul): recusa nomeada,
    nada submetido. Sem yaml_id (ou flag igual) segue a precedência histórica."""
    flag = str(flag or "").strip()
    yaml_id = str(yaml_id or "").strip()
    if flag and yaml_id and flag != yaml_id:
        raise _erro_nomeado(
            f"campaign_id_conflitante: --campaign-id {flag} != documentos/campanha.yaml ({yaml_id}); "
            "nada submetido — remova --campaign-id ou corrija documentos/campanha.yaml",
            "campaign_id_conflitante")


def _id_final(flag: str, yaml_id: str, campanha_json) -> str:
    """Ordem fixa: flag > documentos/campanha.yaml > contentrewards.* em campanha.json.
    Flag divergente do YAML recusa (campaign_id_conflitante) em vez de vencer."""
    _validar_flag_contra_yaml(flag, yaml_id)
    flag = str(flag or "").strip()
    if flag:
        return flag
    if yaml_id:
        return yaml_id
    achado = _id_do_campanha_json(campanha_json)
    if achado:
        return achado
    raise SystemExit(_ERRO_ID)


def resolver_campaign_id(campaign_root, campaign_id_flag: str = "", campanha_json: dict | None = None) -> str:
    """UUID da campanha no Content Rewards a partir da raiz da campanha (path puro).

    Ordem: `--campaign-id` (flag do chamador) > `documentos/campanha.yaml`
    (`external_id` direto, senão UUID de `url`; ausente/ilegível segue o
    fallback) > `contentrewards.*` em campanha.json. `campanha_json` é o dict
    já carregado por quem chama (a CLI lê via o layout legado de `Campaign`);
    se None, lê `<raiz>/.clippia/campanha.json` tolerante a ausente/ilegível.
    Sem nenhuma fonte: SystemExit com a mensagem histórica.
    """
    flag = str(campaign_id_flag or "").strip()
    root = Path(campaign_root)
    yaml_id = id_do_campanha_yaml(root / "documentos" / "campanha.yaml")
    _validar_flag_contra_yaml(flag, yaml_id)
    if flag:
        return flag
    if yaml_id:
        return yaml_id
    cfg = campanha_json
    if cfg is None:
        p = root / ".clippia" / "campanha.json"
        cfg = {}
        if p.is_file():
            try:
                cfg = json.loads(p.read_text(encoding="utf-8-sig"))
            except Exception:
                cfg = {}
    return _id_final("", "", cfg)


# ---------------------------------------------------------------- destino da submissão
def _tipo_por_host(url) -> str:
    """Host da URL da campanha -> 'contentrewards' | 'whop' | '' (não reconhecido)."""
    try:
        host = (urllib.parse.urlsplit(str(url or "")).hostname or "").lower()
    except ValueError:
        return ""
    if host == "contentrewards.com" or host.endswith(".contentrewards.com"):
        return _TIPO_CR
    if host in ("whop.site", "whop.com") or host.endswith(".whop.site") or host.endswith(".whop.com"):
        return _TIPO_WHOP
    return ""


def _eh_url_campanha(url) -> bool:
    """Tem `/campaigns/<id>` no path (sinal de destino); URL de regras/material não conta."""
    try:
        partes = [p for p in urllib.parse.urlsplit(str(url or "")).path.split("/") if p]
    except ValueError:
        return False
    return any(seg.lower() == "campaigns" for seg in partes[:-1])


def _tipo_por_source(valor) -> str:
    s = str(valor or "").strip().lower()
    if not s:
        return ""
    if "whop" in s or s in ("reach", "reach-whop", "reach_whop", "reach-clipping", "reach_clipping"):
        return _TIPO_WHOP
    if "contentrewards" in s or "content-rewards" in s or "content_rewards" in s:
        return _TIPO_CR
    return ""


def _carregar_campanha_json(root, cfg) -> dict:
    if cfg is not None:
        return cfg if isinstance(cfg, dict) else {}
    if root is None:
        return {}
    p = Path(root) / ".clippia" / "campanha.json"
    if not p.is_file():
        return {}
    try:
        dados = json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception:
        return {}
    return dados if isinstance(dados, dict) else {}


def _origem_de(url: str, padrao: str) -> str:
    try:
        p = urllib.parse.urlsplit(str(url or ""))
    except ValueError:
        return padrao
    if p.scheme in ("http", "https") and p.netloc:
        return f"{p.scheme}://{p.netloc}"
    return padrao


def _parece_id_whop(campaign_id: str) -> bool:
    return str(campaign_id or "").strip().lower().startswith("prod_")


def _erro_nomeado(mensagem: str, codigo: str) -> SystemExit:
    exc = SystemExit(mensagem)
    exc.codigo = codigo  # type: ignore[attr-defined]
    return exc


def destino_submissao(campaign_root=None, campaign_id_flag: str = "", campanha_json: dict | None = None, *, flag: str = "") -> dict:
    """Destino da submissão de UMA campanha: Content Rewards (API atual) ou Whop/Reach (DOM).

    Decisão (nesta ordem): host da `url` da campanha em documentos/campanha.yaml ou em
    campanha.json (`whop.*`/`reach*`/`contentrewards.*`/topo) -> `source` (`reach-whop`/
    `whop` -> Whop; `contentrewards` -> CR) -> presença da seção whop/reach ou
    contentrewards em campanha.json -> forma do id (legado: flag UUID/`campaign_id` sem
    nenhum sinal segue Content Rewards intacto; `prod_...` sem sinal é Whop).

    Retorna `{tipo, campaign_id, url_campanha, origem}`. `campaign_id` segue a precedência
    histórica (flag > yaml external/url > campanha.json). URL de campanha (`/campaigns/<id>`)
    com host não reconhecido, ou nenhum id em fonte alguma: SystemExit nomeado
    (`destino_desconhecido` / mensagem histórica de id) — quem chama não submete nada.
    """
    flag = str(flag or campaign_id_flag or "").strip()
    root = Path(campaign_root) if campaign_root else None
    yaml_dict = _campanha_yaml_dict(root / "documentos" / "campanha.yaml") if root is not None else {}
    cfg = _carregar_campanha_json(root, campanha_json)

    urls: list[str] = []
    for v in (yaml_dict.get("url"), yaml_dict.get("campaign_url"),
              _secao_json(cfg, "whop").get("url"), _secao_json(cfg, "reach").get("url"),
              _secao_json(cfg, "reach-whop").get("url"), _secao_json(cfg, "contentrewards").get("url"),
              cfg.get("url")):
        v = str(v or "").strip()
        if v and v not in urls:
            urls.append(v)

    tipo, url_reconhecida = "", ""
    for u in urls:
        t = _tipo_por_host(u)
        if t:
            tipo, url_reconhecida = t, u
            break
    if not tipo:
        for fonte in (yaml_dict.get("source"), cfg.get("source"),
                      _secao_json(cfg, "whop").get("source"), _secao_json(cfg, "contentrewards").get("source")):
            tipo = _tipo_por_source(fonte)
            if tipo:
                break
    if not tipo:
        if _secao_json(cfg, "whop") or _secao_json(cfg, "reach") or _secao_json(cfg, "reach-whop") or _secao_json(cfg, "reach_whop"):
            tipo = _TIPO_WHOP
        elif _secao_json(cfg, "contentrewards"):
            tipo = _TIPO_CR

    yaml_id = ""
    for k in ("external_id", "campaign_id", "campaignId", "id"):
        v = str(yaml_dict.get(k) or "").strip()
        if v:
            yaml_id = _id_generico_de_url(v) or v
            break
    if not yaml_id:
        for u in urls:
            achado = _id_generico_de_url(u)
            if achado:
                yaml_id = achado
                break
    _validar_flag_contra_yaml(flag, yaml_id)
    campaign_id = flag or yaml_id or _id_do_campanha_json(cfg)

    if not tipo and any(_eh_url_campanha(u) for u in urls):
        hosts = ", ".join(urls)
        raise _erro_nomeado(
            "destino_desconhecido: a url da campanha não está em contentrewards.com nem em "
            f"*.whop.site ({hosts}); configure a url/source em documentos/campanha.yaml ou "
            ".clippia/campanha.json (ou passe --campaign-id) — nada será submetido", "destino_desconhecido")
    if not campaign_id:
        raise _erro_nomeado(_ERRO_ID, "destino_desconhecido")
    if not tipo:
        tipo = _TIPO_WHOP if _parece_id_whop(campaign_id) else _TIPO_CR

    if tipo == _TIPO_WHOP:
        origem = _origem_de(url_reconhecida, ORIGEM_WHOP) if _tipo_por_host(url_reconhecida) == _TIPO_WHOP else ORIGEM_WHOP
        url_campanha = f"{origem}/campaigns/{campaign_id}"
    else:
        origem = _origem_de(url_reconhecida, ORIGEM_CR) if _tipo_por_host(url_reconhecida) == _TIPO_CR else ORIGEM_CR
        url_campanha = f"{origem}/c/campaigns/{campaign_id}"
    return {"tipo": tipo, "campaign_id": campaign_id, "url_campanha": url_campanha, "origem": origem}


def perfil_padrao(cr_profile: str = "") -> Path:
    """Perfil do modo profile legado opt-in ao Content Rewards (login único do usuário;
    o caminho padrão é a sessão do Edge pessoal via extensão browse).

    Sem override: `.clippia/edge-cr-profile` na RAIZ do repo (este módulo mora em
    `app/factories/campaign/`, parents[3] = raiz — conferir antes de mexer)."""
    override = str(cr_profile or "")
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[3] / ".clippia" / "edge-cr-profile"


# ---------------------------------------------------------------- datas / prazo
def parse_dt(raw):
    """ISO do registro/lista -> datetime ciente em UTC (None se vazio/inválido)."""
    if not raw:
        return None
    d = _parse_iso(raw if isinstance(raw, (str, datetime)) else str(raw), naive="utc")
    return d.astimezone(timezone.utc) if d is not None else None


def prazo_de(raw) -> dict:
    """Envio (posts[].data do post-send) + 30min, em UTC (Z) e horário local (com offset)."""
    d = parse_dt(raw)
    if d is None:
        return {}
    fim = d + timedelta(minutes=CR_PRAZO_MIN)
    return {"envio_utc": d.strftime("%Y-%m-%dT%H:%M:%SZ"), "envio_local": d.astimezone().isoformat(timespec="seconds"),
            "deadline_utc": fim.strftime("%Y-%m-%dT%H:%M:%SZ"), "deadline_local": fim.astimezone().isoformat(timespec="seconds")}


# ---------------------------------------------------------------- estado por plataforma (puro)
def post_id(entry: dict) -> str:
    """postId gravado pelo post-send em posts[].resposta ([{postId, integration}] ou {id})."""
    r = entry.get("resposta")
    itens = r if isinstance(r, list) else [r] if isinstance(r, dict) else []
    for it in itens:
        if isinstance(it, dict) and (it.get("integration") in (None, entry.get("integracao"))):
            pid = str(it.get("postId") or it.get("id") or "")
            if pid:
                return pid
    for it in itens:
        if isinstance(it, dict):
            pid = str(it.get("postId") or it.get("id") or "")
            if pid:
                return pid
    return ""


def url_publica(pl: str, item: dict) -> tuple:
    """(url pública|None, fonte) de um item PUBLISHED do posts:list. Só monta URL canônica
    quando o releaseId mapeia inequivocamente (YouTube Shorts/Facebook reel); Instagram
    (releaseId numérico != shortcode) e TikTok/X (precisam de username) viram pendente."""
    rel_url = str(item.get("releaseURL") or "")
    rid = str(item.get("releaseId") or "")
    if pl == "youtube" and CR_VIDEO_ID.match(rid):
        return f"https://www.youtube.com/shorts/{rid}", "canônica youtube.com/shorts/<releaseId>"
    if rel_url:
        return rel_url, "releaseURL do Postiz (posts:list)"
    if pl == "facebook" and rid.isdigit():
        return f"https://www.facebook.com/reel/{rid}", "canônica facebook.com/reel/<releaseId>"
    return None, ""


def item_correspondente(items: list, entry: dict):
    """Item do posts:list da entrada do registro: match por postId; fallback integração+data."""
    pid = post_id(entry)
    for it in items:
        if pid and str(it.get("id") or "") == pid:
            return it
    for it in items:      # sem postId no registro: casa integração + publishDate = data do envio
        integ = it.get("integration") or {}
        if str(integ.get("id") or "") == str(entry.get("integracao") or "") and str(it.get("publishDate") or "") == str(entry.get("data") or ""):
            return it
    return None


def estado_plataforma(entry: dict, item, tiktok_url: str = "", erro_consulta: str = "") -> dict:
    """Estado de UMA plataforma: link público (com fonte) ou pendência com motivo.
    `item` é o post do posts:list (match por postId; fallback integração+data)."""
    pl = str(entry.get("plataforma") or "?")
    _via = str(entry.get("via") or "")
    _metodo = str(entry.get("metodo") or (("browser_fallback" if _via == "browser_fallback" else "browser")
                                           if _via.startswith("browser") else "postiz"))
    out = {"plataforma": pl, "integracao": entry.get("integracao", ""), "post_id": post_id(entry),
           "state": "", "url": "", "release_id": "", "release_url": "", "fonte": "",
           "metodo": _metodo, "via": _via, "url_post": str(entry.get("url_post") or ""),
           "estado_publicacao": str(entry.get("estado_publicacao") or ""),
           "privacidade": str(entry.get("privacidade") or ""),
           "comentario_fixo": entry.get("comentario_fixo") if isinstance(entry.get("comentario_fixo"), dict) else {},
           "erro": str(entry.get("erro") or ""), "codigo": str(entry.get("codigo") or ""),
           "origem": str(entry.get("origem") or ("Edge pessoal via extensão browse" if _via.startswith("browser") else "")),
           "published_at": str(entry.get("data") or ""), "erro_postiz": "", "terminal": False, **prazo_de(entry.get("data"))}
    if entry.get("erro_postiz"):
        out["erro_postiz"] = str(entry["erro_postiz"])
    item = item if isinstance(item, dict) else None
    if item is not None:
        out["state"] = str(item.get("state") or "")
        out["release_id"] = str(item.get("releaseId") or "")
        out["release_url"] = str(item.get("releaseURL") or "")
        out["erro_postiz"] = str(item.get("error") or "")
        if item.get("publishDate"):
            out["published_at"] = str(item["publishDate"])
    if pl == "tiktok" and tiktok_url:      # override manual (--tiktok-url) continua válido; sem ele, via=browser do registro vale abaixo
        out.update(url=tiktok_url, fonte="manual (--tiktok-url)", status="publicado")
        return out
    url_browser = str(entry.get("url_post") or entry.get("releaseURL") or "")
    if not url_browser.startswith("http"):
        _resp = entry.get("resposta")
        _itens = _resp if isinstance(_resp, list) else [_resp] if isinstance(_resp, dict) else []
        for _it in _itens:
            if isinstance(_it, dict):
                for _k in ("releaseURL", "releaseUrl", "release_url", "url_post", "url"):
                    if str(_it.get(_k) or "").startswith("http"):
                        url_browser = str(_it[_k])
                        break
            if url_browser.startswith("http"):
                break
    # via browser* (browser/browser_fallback/browser-manual do registro manual
    # do C16 patrick-bet-david) com URL: publicado sem precisar do posts:list.
    if _via.startswith("browser") and url_browser.startswith("http"):
        out.update(url=url_browser, url_post=url_browser, release_url=url_browser,
                   fonte="browser (Edge pessoal via browse)", status="publicado")
        return out
    estado = out["state"].upper()
    if item is None:
        out.update(status="pendente", motivo=erro_consulta or f"post {out['post_id'] or '?'} ausente no posts:list")
        return out
    if estado == "ERROR":
        out.update(status="pendente", terminal=True,
                   motivo=f"{pl}: ERROR {out['erro_postiz']}".strip() if out["erro_postiz"] else f"{pl}: ERROR")
        return out
    if estado != "PUBLISHED":
        out.update(status="pendente", motivo=f"{pl}: state={out['state'] or '?'} (aguardando publicar; publishDate={entry.get('data')}); "
                                             "próximo passo: rode de novo `clippia contentrewards-links --campaign <c> --clip <C##> --wait 0` "
                                             "quando o Postiz publicar")
        return out
    url, fonte = url_publica(pl, item)
    if url:
        out.update(url=url, fonte=fonte, status="publicado")
        return out
    out.update(status="pendente",
               motivo=(f"{pl}: PUBLISHED sem releaseURL/link resolvível (releaseId={out['release_id']!r}); "
                       "link pendente de resolução — não montar URL no chute; próximo passo: confira o post "
                       "no Postiz e rode `clippia contentrewards-links --campaign <c> --clip <C##> --wait 0` "
                       "de novo (sem releaseURL na lista, o link não é derivável da releaseId)"))
    return out


# ---------------------------------------------------------------- coleta (polling)
def coletar(reg_posts: list, *, consultar, wait_s: int = CR_ESPERA_PADRAO_S, intervalo_s: int = CR_INTERVALO_PADRAO_S,
            tiktok_url: str = "", dormir=time.sleep, missing_url=None) -> dict:
    """Polling curto até publicar ou `wait_s` acabar (nunca infinito); ERROR é terminal e não queima o wait.

    `consultar(reg_posts) -> itens do Postiz` é injetável (na CLI, o adapter chama
    `postiz posts:list`); `missing_url(post_id) -> str|None` é o fallback
    `posts:missing` da CLI (None = sem fallback); `dormir` troca a espera.
    Retorna dict com `plataformas`/`links`/`estado` por plataforma, `pendentes`
    motivados e o prazo (`envio_*`/`deadline_*` + `deadline` = `deadline_utc`).
    """
    plataformas, pendentes, tentativas_missing = {}, {}, set()
    fim = time.monotonic() + max(0, wait_s)
    # Tudo resolvível só pelo registro (browser* com URL / --tiktok-url): NÃO
    # consulta o Postiz (posts:list é a chamada cara do caminho e a sessão do
    # C16 queimava o wait inteiro por causa do via=browser-manual não reconhecido).
    def _resolvido_no_registro(entry) -> bool:
        try:
            return estado_plataforma(entry, None, tiktok_url).get("status") == "publicado"
        except Exception:
            return False

    sem_consulta = bool(reg_posts) and all(_resolvido_no_registro(e) for e in reg_posts)
    n = 0
    while True:
        n += 1
        erro = ""
        if sem_consulta:
            items = []
        else:
            try:
                items = consultar(reg_posts)
            except (Exception, SystemExit) as e:  # consulta falhou (_json levanta SystemExit): pendência narrável, retenta até o wait
                items, erro = [], f"consulta ao Postiz falhou: {e}"
        plataformas, pendentes = {}, {}
        for entry in reg_posts:
            pl = str(entry.get("plataforma") or "?")
            st = estado_plataforma(entry, item_correspondente(items, entry), tiktok_url, erro)
            if (missing_url is not None and st["status"] == "pendente" and st["state"].upper() == "PUBLISHED"
                    and st["post_id"] and st["post_id"] not in tentativas_missing):
                tentativas_missing.add(st["post_id"])
                url = missing_url(st["post_id"])
                if url:
                    st.update(url=url, fonte="posts:missing (posts:list sem releaseURL)", status="publicado")
                    st.pop("motivo", None)
            plataformas[pl] = st
            if st["status"] == "pendente":
                pendentes[pl] = st["motivo"]
        if tiktok_url and "tiktok" not in plataformas:
            st = estado_plataforma({"plataforma": "tiktok"}, None, tiktok_url)
            plataformas["tiktok"] = st
        print(f"[contentrewards] tentativa {n}: publicados={sorted(p for p, s in plataformas.items() if s['status'] == 'publicado')} pendentes={sorted(pendentes)}")
        if not pendentes or all(plataformas[p].get("terminal") for p in pendentes):
            break
        restante = fim - time.monotonic()
        if restante <= 0:
            break
        dormir(min(max(1, intervalo_s), restante))
    links = {p: s["url"] for p, s in plataformas.items() if s.get("url")}
    datas = [d for d in (parse_dt(p.get("data")) for p in reg_posts) if d is not None]
    prazo = prazo_de(min(datas).isoformat() if datas else "")
    return {**prazo, "deadline": prazo.get("deadline_utc", ""), "plataformas": plataformas, "links": links,
            "pendentes": pendentes, "estado": {p: s.get("status", "") for p, s in plataformas.items()}}


# ---------------------------------------------------------------- plano / submissão
def montar_plano(coletado, campaign_id: str, tiktok_url: str = "") -> list:
    """Itens publicáveis `{platform, url}` sem pendentes, na ordem do registro.

    `coletado` é o dict de `coletar` (ou o dict `plataformas`, ou `dados` da CLI).
    O `campaign_id` só é usado pelo transporte (o corpo do POST e o dedupe
    ledger/servidor continuam em `crsubmit`); aqui ele só separa o publicável.
    `tiktok_url` sintetiza o item TikTok quando o registro Postiz não o tem
    (TikTok manual via Studio) — sem isso o link some do plano de submissão.
    """
    plataformas = coletado.get("plataformas") if isinstance(coletado, dict) else None
    if not isinstance(plataformas, dict):
        plataformas = coletado if isinstance(coletado, dict) else {}
    plano = [{"platform": pl, "url": str(st.get("url") or "")}
             for pl, st in plataformas.items() if isinstance(st, dict) and st.get("url")]
    if tiktok_url and not any(i["platform"] == "tiktok" for i in plano):
        plano.append({"platform": "tiktok", "url": str(tiktok_url)})
    return plano


def _normalizar_itens(itens) -> list:
    """Aceita `{platform|plataforma, url}` (de `montar_plano`) ou `(plataforma, url)` (legado/CLI) -> [(pl, url)]."""
    out = []
    for it in itens or []:
        if isinstance(it, dict):
            out.append((str(it.get("platform") or it.get("plataforma") or ""), str(it.get("url") or "")))
        else:
            pl, url = it
            out.append((str(pl), str(url)))
    return out


def submeter(campaign_id: str, itens, *, destino=None, transporte=None, perfil=None, **kw) -> dict:
    """Submete os itens publicáveis no destino resolvido (`destino_submissao`).

    Com `destino.tipo == "whop"` e sem transporte injetado: `whopsubmit.submeter_whop`
    (DOM na página Whop/Reach). Nos demais casos o comportamento histórico fica intacto:
    transporte default = `crsubmit.submeter` (import lazy); injetável p/ teste/app
    (transporte explícito sempre vence o destino). `**kw` (perfil/headless/ledger_norm/
    sessao_factory/...) vai direto ao transporte; sem `perfil`/`sessao_factory`, o default
    é `perfil_padrao()`. Itens dict ou tupla viram `[(plataforma, url)]` no transporte."""
    if perfil is not None:
        kw["perfil"] = perfil
    if transporte is None and isinstance(destino, dict) and destino.get("tipo") == _TIPO_WHOP:
        from factories.campaign import whopsubmit
        if "sessao_factory" not in kw:
            kw.setdefault("perfil", perfil_padrao())
        return whopsubmit.submeter_whop(campaign_id, _normalizar_itens(itens), destino=destino, **kw)
    if transporte is None:
        from factories.campaign import crsubmit
        transporte = crsubmit.submeter
        if "sessao_factory" not in kw:
            kw.setdefault("perfil", perfil_padrao())
    kw.pop("on_result", None)  # callback por plataforma é do DOM Whop; transporte CR não o aceita
    return transporte(campaign_id, _normalizar_itens(itens), **kw)


def login(campaign_id: str, *, destino=None, transporte=None, perfil=None, **kw) -> bool:
    """Login único manual no site do destino (Edge pessoal via browse por padrão, ou sessão injetada).
    Whop sem transporte injetado: `whopsubmit.garantir_login_whop`. Caso contrário o
    histórico `crsubmit.garantir_login` (import lazy); transporte injetável p/ teste/app.
    `**kw` (timeout_s/sessao_factory/...) vai direto ao transporte."""
    if perfil is not None:
        kw["perfil"] = perfil
    if transporte is None and isinstance(destino, dict) and destino.get("tipo") == _TIPO_WHOP:
        from factories.campaign import whopsubmit
        if "sessao_factory" not in kw:
            kw.setdefault("perfil", perfil_padrao())
        return whopsubmit.garantir_login_whop(campaign_id, destino=destino, **kw)
    if transporte is None:
        from factories.campaign import crsubmit
        transporte = crsubmit.garantir_login
        if "sessao_factory" not in kw:
            kw.setdefault("perfil", perfil_padrao())
    return transporte(campaign_id, **kw)


__all__ = [
    "CR_PRAZO_MIN", "CR_ESPERA_PADRAO_S", "CR_INTERVALO_PADRAO_S", "CR_VIDEO_ID",
    "ORIGEM_CR", "ORIGEM_WHOP",
    "resolver_campaign_id", "destino_submissao", "id_do_campanha_yaml", "perfil_padrao",
    "parse_dt", "prazo_de", "post_id", "url_publica", "item_correspondente", "estado_plataforma",
    "coletar", "montar_plano", "submeter", "login",
]
