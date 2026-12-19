"""Núcleo do Content Rewards pós-envio, desacoplado da CLI.

Só paths/valores/dicts e callables injetáveis: nada de argparse nem de objeto
Campaign. Quem chama (CLI em `factories/campaign/postsend.py`, ou o sistema de
processamento/app) monta o `consultar` (itens do Postiz), o `missing_url`
(fallback `posts:missing`) e o `dormir`, e recebe de `coletar` a mesma
estrutura que a CLI expõe em `dados` (links/estado/pendentes/deadline).

Transporte de submissão continua em `factories/campaign/crsubmit.py`
(`submeter`/`garantir_login`, import lazy abaixo); o dedupe
(ledger/`submitted_here`/`duplicate_post`) também fica lá, sem mudança.
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core.ids import UUID_RE as _UUID_RE
from core.timeparse import parse_iso as _parse_iso

CR_PRAZO_MIN = 30                 # regra do usuário: clipe cadastrado no Content Rewards até envio+30min
CR_ESPERA_PADRAO_S = 180          # --wait padrão do coletor (polling curto, nunca infinito)
CR_INTERVALO_PADRAO_S = 15
CR_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{6,}$")
_CAMPANHA_URL_RE = re.compile(r"/campaigns/(" + _UUID_RE.pattern + r")")
_ERRO_ID = ("submissão automática exige o id da campanha do Content Rewards: "
            "--campaign-id <uuid> ou external_id/url em documentos/campanha.yaml "
            "ou contentrewards.campaign_id (ou .url) em campanha.json")


# ---------------------------------------------------------------- resolução do ID
def id_do_campanha_yaml(caminho) -> str:
    """`external_id` (id direto, preferido) ou UUID de `url` em documentos/campanha.yaml; ausente/ilegível/sem url = "" (segue p/ o próximo fallback)."""
    p = Path(caminho)
    if not p.is_file():
        return ""
    try:
        import yaml

        dados = yaml.safe_load(p.read_text(encoding="utf-8-sig"))
    except Exception:
        return ""
    if not isinstance(dados, dict):
        return ""
    for k in ("external_id", "campaign_id", "campaignId", "id"):
        v = str(dados.get(k) or "").strip()
        if v:
            m = _UUID_RE.search(v)
            return m.group(0) if m else v
    m = _CAMPANHA_URL_RE.search(str(dados.get("url") or ""))
    return m.group(1) if m else ""


def _id_do_campanha_json(cfg) -> str:
    """Fallback `contentrewards.*` de campanha.json (dict já carregado pelo chamador)."""
    cr = cfg.get("contentrewards") if isinstance(cfg, dict) else None
    cr = cr if isinstance(cr, dict) else {}
    for k in ("campaign_id", "campaignId", "id", "url"):
        v = str(cr.get(k) or "").strip()
        m = _UUID_RE.search(v)
        if m:
            return m.group(0)
        if v and k != "url":
            return v
    return ""


def _id_final(flag: str, yaml_id: str, campanha_json) -> str:
    """Ordem fixa: flag > documentos/campanha.yaml > contentrewards.* em campanha.json."""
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
    if flag:
        return flag
    root = Path(campaign_root)
    yaml_id = id_do_campanha_yaml(root / "documentos" / "campanha.yaml")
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


def perfil_padrao(cr_profile: str = "") -> Path:
    """Perfil persistente do Edge dedicado ao Content Rewards (login único do usuário).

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
    out = {"plataforma": pl, "integracao": entry.get("integracao", ""), "post_id": post_id(entry),
           "state": "", "url": "", "release_id": "", "release_url": "", "fonte": "",
           "published_at": str(entry.get("data") or ""), "erro_postiz": "", "terminal": False, **prazo_de(entry.get("data"))}
    item = item if isinstance(item, dict) else None
    if item is not None:
        out["state"] = str(item.get("state") or "")
        out["release_id"] = str(item.get("releaseId") or "")
        out["release_url"] = str(item.get("releaseURL") or "")
        out["erro_postiz"] = str(item.get("error") or "")
        if item.get("publishDate"):
            out["published_at"] = str(item["publishDate"])
    if pl == "tiktok" and tiktok_url:      # TikTok manual (TikTok Studio) enquanto o app não é aprovado no Postiz
        out.update(url=tiktok_url, fonte="manual (--tiktok-url)", status="publicado")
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
        out.update(status="pendente", motivo=f"{pl}: state={out['state'] or '?'} (aguardando publicar; publishDate={entry.get('data')})")
        return out
    url, fonte = url_publica(pl, item)
    if url:
        out.update(url=url, fonte=fonte, status="publicado")
        return out
    out.update(status="pendente",
               motivo=(f"{pl}: PUBLISHED sem releaseURL/link resolvível (releaseId={out['release_id']!r}); "
                       "link pendente de resolução — não montar URL no chute"))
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
    n = 0
    while True:
        n += 1
        erro = ""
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
def montar_plano(coletado, campaign_id: str) -> list:
    """Itens publicáveis `{platform, url}` sem pendentes, na ordem do registro.

    `coletado` é o dict de `coletar` (ou o dict `plataformas`, ou `dados` da CLI).
    O `campaign_id` só é usado pelo transporte (o corpo do POST e o dedupe
    ledger/servidor continuam em `crsubmit`); aqui ele só separa o publicável.
    """
    plataformas = coletado.get("plataformas") if isinstance(coletado, dict) else None
    if not isinstance(plataformas, dict):
        plataformas = coletado if isinstance(coletado, dict) else {}
    return [{"platform": pl, "url": str(st.get("url") or "")}
            for pl, st in plataformas.items() if isinstance(st, dict) and st.get("url")]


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


def submeter(campaign_id: str, itens, *, transporte=None, perfil=None, **kw) -> dict:
    """Submete os itens publicáveis. Transporte default = `crsubmit.submeter` (import lazy,
    como sempre foi); injetável p/ teste/app. `**kw` (perfil/headless/ledger_norm/sessao_factory/...)
    vai direto ao transporte; sem `perfil`/`sessao_factory`, o default é `perfil_padrao()`.
    Itens dict ou tupla viram `[(plataforma, url)]` no transporte."""
    if perfil is not None:
        kw["perfil"] = perfil
    if transporte is None:
        from factories.campaign import crsubmit
        transporte = crsubmit.submeter
        if "sessao_factory" not in kw:
            kw.setdefault("perfil", perfil_padrao())
    return transporte(campaign_id, _normalizar_itens(itens), **kw)


def login(campaign_id: str, *, transporte=None, perfil=None, **kw) -> bool:
    """Login único manual no perfil dedicado (ou sessão injetada). Transporte default =
    `crsubmit.garantir_login` (import lazy); injetável p/ teste/app. `**kw` (timeout_s/
    sessao_factory/...) vai direto ao transporte."""
    if perfil is not None:
        kw["perfil"] = perfil
    if transporte is None:
        from factories.campaign import crsubmit
        transporte = crsubmit.garantir_login
        if "sessao_factory" not in kw:
            kw.setdefault("perfil", perfil_padrao())
    return transporte(campaign_id, **kw)


__all__ = [
    "CR_PRAZO_MIN", "CR_ESPERA_PADRAO_S", "CR_INTERVALO_PADRAO_S", "CR_VIDEO_ID",
    "resolver_campaign_id", "id_do_campanha_yaml", "perfil_padrao",
    "parse_dt", "prazo_de", "post_id", "url_publica", "item_correspondente", "estado_plataforma",
    "coletar", "montar_plano", "submeter", "login",
]
