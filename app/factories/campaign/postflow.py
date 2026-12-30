"""`clippia post`: fila de postagem da MARCA plataforma a plataforma, com o relógio
do Content Rewards embutido — postar (perfil browse da marca) -> capturar a URL
pública viva -> submeter no CR (OUTRO perfil browse) em <=30min -> repetir.

Arquitetura honesta (o que existe de verdade no ambiente, sem HTTP inventado):

- O driving fino de upload (Studio/Reel/composer) é do AGENTE via ferramentas MCP
  `browse` na sessão dele (snapshot -> upload -> fill -> wait_for por texto ->
  publish -> ler a URL), SEMPRE com `browser: "<perfil.browser>"` explícito.
  Não há driver Python de YouTube/Instagram (o `browserpost` só tem TikTok/X);
  esta CLI gera/valida o plano passo a passo e registra o estado — não finge
  um cliente HTTP que não existe.
- Python chama o que já existe: `browse status --json` (subprocesso, mesmo seam
  de `crsubmit.BrowseSessao`) p/ asserar os DOIS perfis conectados antes de
  qualquer passo; TikTok/X podem reusar `browserpost.publicar_*` (existentes);
  o submit no CR segue `contentrewards-links --submit` (agora com `--browser-id`
  p/ fixar o perfil do CR) ou o passo MCP/manual lendo "Clipe enviado".
- Postiz é adapter OPCIONAL atrás de `posting_profiles.<camp>.postiz.enabled`
  (default desligado = ponte browse); ligado, o executor da fila vira o
  `post-send` existente — este módulo não reimplementa o Postiz.

Estado persistente por clipe/plataforma (idempotente, retomável):
`<campanha>/.clippia/post/<CLIP>.json`, schema `post-state/1`, escrita atômica
(`core.atomicio`). Status por plataforma: pending -> uploaded (url viva +
uploaded_at) -> submitted (submitted_at + dentro_janela) | blocked (motivo).
Quem já tem URL registrada NUNCA é repostado: a retomada manda só o submit no CR.

Receita do agente por plataforma (browser MCP, refs de snapshot expiram a cada
navegação — snapshot novo antes de agir; upload via ferramenta de arquivo, com
cópia do MP4 em %TEMP% quando fora dos file roots):
  1. navigate(pagina, browser=browser_postagem, group="post-<clip>")
  2. snapshot -> upload(ref do botão/input) -> snapshot de novo
  3. fill legenda -> wait_for(texto de conclusão, nunca sleep fixo)
  4. publicar -> confirmar página/linha pública -> capturar URL viva
  5. registrar: clippia post --mark-uploaded <pl> --url <url viva>
     e IMEDIATAMENTE (<=30min do uploaded_at) submeter no CR no browser_cr,
     ler a confirmação ("Clipe enviado"/"In review") e registrar:
     clippia post --mark-submitted <pl> --evidence "<confirmação lida>"
"""
from __future__ import annotations

import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA_ESTADO = "post-state/1"
ORDEM_PLATAFORMAS = ("youtube", "instagram", "x", "tiktok")
JANELA_SUBMIT_MIN = 30
MAX_FALHAS_VERIFICACAO = 3

PAGINA_POSTAGEM = {
    "youtube": "https://studio.youtube.com/",
    "instagram": "https://www.instagram.com/",
    "x": "https://x.com/compose/post",
    "tiktok": "https://www.tiktok.com/tiktokstudio/upload",
}
ESPERAR_ATE = {
    "youtube": "checks/visibility concluídos (wait_for por texto)",
    "instagram": "botão Share habilitado após o upload (wait_for por texto)",
    "x": "upload pronto (vídeo no dialog) + botão Post habilitado + composer fechado",
    "tiktok": "card 'Enviado' + linha pública no Studio/content",
}

_URL_RES = {
    "youtube": re.compile(r"^https://(?:www\.)?youtube\.com/(shorts/[\w-]+|watch\?[^#]*\bv=[\w-]+)"),
    "instagram": re.compile(r"^https://(?:www\.)?instagram\.com/(?:[\w.]+/)?(reel|p)/[\w-]+/?(?:[?#].*)?$"),
    "x": re.compile(r"^https://x\.com/([A-Za-z0-9_]{1,15})/status/\d+"),
    "tiktok": re.compile(r"^https://(?:www\.)?tiktok\.com/@([\w.]+)/video/\d+"),
    "facebook": re.compile(r"^https://(?:www\.)?facebook\.com/(?:reel/[\w-]+/?(?:[?#].*)?|watch\?[^#]*\bv=[\w-]+)"),
}

# Seam de teste: callable() -> dict do `browse status --json`; None = subprocesso real.
BROWSE_STATUS_FN = None


# ------------------------------------------------------------------ babel/relogio
def _dt(txt) -> datetime | None:
    t = str(txt or "").strip()
    if not t:
        return None
    try:
        d = datetime.fromisoformat(t.replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _iso(d: datetime) -> str:
    return d.astimezone(timezone.utc).isoformat(timespec="seconds")


def _agora(em: str = "") -> str:
    return _iso(_dt(em) or datetime.now(timezone.utc))


def deadline_de(uploaded_at_iso: str) -> str:
    d = _dt(uploaded_at_iso)
    return _iso(d + timedelta(minutes=JANELA_SUBMIT_MIN)) if d else ""


def dentro_janela(uploaded_at_iso: str, alvo_iso: str, limite_min: int = JANELA_SUBMIT_MIN) -> bool:
    ini, fim = _dt(uploaded_at_iso), _dt(alvo_iso)
    if ini is None or fim is None:
        return False
    return timedelta(0) <= (fim - ini) <= timedelta(minutes=limite_min)


def restantes_s(uploaded_at_iso: str, agora_iso: str) -> int | None:
    ini, fim = _dt(uploaded_at_iso), _dt(agora_iso)
    if ini is None or fim is None:
        return None
    return int((ini + timedelta(minutes=JANELA_SUBMIT_MIN) - fim).total_seconds())


# --- submit atrasado: atraso é SÓ estado em disco (submit_at), nunca espera em
# guia/sessão/processo. Helpers puros, donos únicos da aritmética do relógio.
def submit_at_de(published_at_iso: str, delay_min) -> str:
    """`published_at + delay_min` em ISO UTC. "" se published_at inválido/ausente
    ou delay_min é None (legado sem atraso = sem submit_at)."""
    if delay_min is None:
        return ""
    d = _dt(published_at_iso)
    if d is None:
        return ""
    try:
        return _iso(d + timedelta(minutes=int(delay_min)))
    except (TypeError, ValueError):
        return ""


def faltam_s(submit_at_iso: str, agora_iso: str) -> int | None:
    """Segundos até o submit_at (negativo = já vencido/agendado passado)."""
    alvo, agora = _dt(submit_at_iso), _dt(agora_iso)
    if alvo is None or agora is None:
        return None
    return int((alvo - agora).total_seconds())


def vencido(submit_at_iso: str, agora_iso: str) -> bool:
    """True quando agora >= submit_at (a fila pode submeter)."""
    f = faltam_s(submit_at_iso, agora_iso)
    return f is not None and f <= 0


def validar_url_publica(plataforma: str, url: str, handle: str = "") -> bool:
    """URL pública VIVA da plataforma (nunca a página de upload/Studio). x/tiktok
    conferem o handle da marca quando declarado."""
    m = _URL_RES.get(str(plataforma or "").strip().lower())
    if m is None:
        return False
    mm = m.match(str(url or "").strip())
    if not mm:
        return False
    if handle and plataforma in ("x", "tiktok") and mm.groups() and mm.group(1):
        return mm.group(1).lower() == str(handle).strip().lstrip("@").lower()
    return True


# ------------------------------------------------------------------ estado (post-state/1)
def caminho_estado(interno, clip_label: str) -> Path:
    return Path(interno) / "post" / f"{str(clip_label).upper()}.json"


def _plataforma_nova() -> dict:
    return {"status": "pending", "url": "", "uploaded_at": "", "submitted_at": "",
            "evidencia": "", "dentro_janela": None, "submit_atrasado": None,
            "tentativas": 0, "verificacao_falhas": 0, "bloqueado_motivo": "",
            "atualizado_em": "", "historico": []}


def estado_novo(clip_label: str, plataformas, perfil_nome: str = "") -> dict:
    agora = _agora()
    return {"schema": SCHEMA_ESTADO, "clip": str(clip_label).upper(), "perfil": perfil_nome,
            "criado_em": agora, "atualizado_em": agora, "mp4": "", "legenda": {},
            "preflight_ignorado": None,
            "plataformas": {pl: _plataforma_nova() for pl in plataformas}}


def carregar_estado(path: Path) -> dict | None:
    if not Path(path).is_file():
        return None
    from core.atomicio import read_json
    est = read_json(Path(path))
    if not isinstance(est, dict) or not str(est.get("schema", "")).startswith("post-state/"):
        raise ValueError(f"estado de postagem inválido em {path} (esperado schema {SCHEMA_ESTADO})")
    est.setdefault("plataformas", {})
    return est


def salvar_estado(path: Path, estado: dict) -> None:
    from core.atomicio import write_json
    estado["atualizado_em"] = _agora()
    write_json(Path(path), estado, indent=2)


def _entrada(estado: dict, plataforma: str) -> dict:
    pl = str(plataforma or "").strip().lower()
    try:
        return estado["plataformas"][pl]
    except (KeyError, TypeError):
        raise ValueError(f"plataforma {pl!r} fora do estado do clipe (plataformas: {sorted((estado.get('plataformas') or {}).keys())})")


def _historico(entrada: dict, em: str, evento: str, detalhe: str = "") -> None:
    entrada["historico"].append({"em": em, "evento": evento, "detalhe": detalhe})
    entrada["atualizado_em"] = em


def aplicar_uploaded(estado: dict, plataforma: str, url: str, em_iso: str = "", handle: str = "") -> dict:
    """Registra a URL pública viva capturada pós-publicação. Idempotente: mesma
    URL = ja_registrado (sem tocar o relógio); URL diferente com uma já gravada
    = erro nomeado `ja_postado` (nunca reposta em silêncio)."""
    pl = str(plataforma or "").strip().lower()
    e = _entrada(estado, pl)
    url = str(url or "").strip()
    if e["url"]:
        if e["url"] == url:
            return {"acao": "ja_registrado", "plataforma": pl, "url": url,
                    "uploaded_at": e["uploaded_at"], "deadline": deadline_de(e["uploaded_at"])}
        raise ValueError(f"ja_postado:{pl}: URL já registrada {e['url']}; recusando {url} "
                         "(retomada submete no CR, não reposta; correção manual = editar o estado com o usuário)")
    if e["status"] == "blocked":
        raise ValueError(f"bloqueado:{pl}: {e['bloqueado_motivo']} (registre --mark-blocked só após resolver, ou novo estado)")
    if not validar_url_publica(pl, url, handle=handle):
        raise ValueError(f"url_publica_invalida:{pl}: {url!r} não é a URL pública viva da plataforma "
                         "(capture Shorts/Reel/status/video/<id> depois de publicar; nunca a URL do Studio/upload)")
    em = _agora(em_iso)
    e.update(status="uploaded", url=url, uploaded_at=em)
    _historico(e, em, "uploaded", url)
    return {"acao": "uploaded", "plataforma": pl, "url": url, "uploaded_at": em, "deadline": deadline_de(em)}


def aplicar_submitted(estado: dict, plataforma: str, em_iso: str = "", evidencia: str = "") -> dict:
    """Registra o submit no destino com a confirmação LIDA na tela (nunca presumida).
    Fora da janela de 30min o registro fica com submit_atrasado=true (evidência
    honesta de submit manual tardio, sem apagar o fato)."""
    pl = str(plataforma or "").strip().lower()
    e = _entrada(estado, pl)
    if e["status"] == "submitted":
        return {"acao": "ja_submetido", "plataforma": pl, "url": e["url"],
                "dentro_janela": bool(e["dentro_janela"]), "submit_atrasado": bool(e["submit_atrasado"])}
    if not e["url"]:
        raise ValueError(f"sem_url_publica:{pl}: submeter no CR exige a URL viva registrada (--mark-uploaded antes)")
    if not str(evidencia or "").strip():
        raise ValueError(f"sem_evidencia:{pl}: o submit só é registrado com a confirmação lida na tela "
                         "('Clipe enviado'/'In review'); passe --evidence \"<texto lido>\"")
    em = _agora(em_iso)
    dentro = dentro_janela(e["uploaded_at"], em)
    e.update(status="submitted", submitted_at=em, evidencia=str(evidencia).strip(),
             dentro_janela=dentro, submit_atrasado=not dentro)
    _historico(e, em, "submitted", str(evidencia).strip())
    return {"acao": "submitted", "plataforma": pl, "url": e["url"], "submitted_at": em,
            "dentro_janela": dentro, "submit_atrasado": not dentro}


def aplicar_falha(estado: dict, plataforma: str, motivo: str, kind: str = "", em_iso: str = "") -> dict:
    """Falha repetida de verificação (ex.: código do TikTok 'expirado' de novo e
    de novo) bloqueia após MAX_FALHAS_VERIFICACAO — registrado, nunca loop infinito."""
    pl = str(plataforma or "").strip().lower()
    e = _entrada(estado, pl)
    if e["status"] == "submitted":
        raise ValueError(f"ja_submetido:{pl}: plataforma já submetida; falha não derruba o registro")
    em = _agora(em_iso)
    e["tentativas"] = int(e.get("tentativas") or 0) + 1
    if str(kind or "").startswith("verificacao"):
        e["verificacao_falhas"] = int(e.get("verificacao_falhas") or 0) + 1
    _historico(e, em, f"falha:{kind or 'geral'}", str(motivo or "")[:300])
    if int(e.get("verificacao_falhas") or 0) >= MAX_FALHAS_VERIFICACAO:
        e["status"] = "blocked"
        e["bloqueado_motivo"] = (f"verificacao:{motivo} (falhas de verificação={e['verificacao_falhas']}; "
                                 f"limite {MAX_FALHAS_VERIFICACAO} — parar e seguir as outras plataformas)")
        _historico(e, em, "blocked", e["bloqueado_motivo"])
    elif e["status"] == "blocked":
        pass  # já bloqueada segue bloqueada (sem ressuscitar por falha nova)
    return {"plataforma": pl, "status": e["status"], "tentativas": e["tentativas"],
            "verificacao_falhas": e["verificacao_falhas"], "bloqueado_motivo": e["bloqueado_motivo"]}


def aplicar_bloqueio(estado: dict, plataforma: str, motivo: str, em_iso: str = "") -> dict:
    pl = str(plataforma or "").strip().lower()
    e = _entrada(estado, pl)
    if e["status"] == "submitted":
        raise ValueError(f"ja_submetido:{pl}: não bloqueia plataforma já submetida")
    em = _agora(em_iso)
    e.update(status="blocked", bloqueado_motivo=str(motivo or "bloqueado")[:300])
    _historico(e, em, "blocked", e["bloqueado_motivo"])
    return {"plataforma": pl, "status": "blocked", "bloqueado_motivo": e["bloqueado_motivo"]}


# ------------------------------------------------------------------ fila + perfis
def _executor(perfil: dict, plataforma: str) -> str:
    if (perfil.get("postiz") or {}).get("enabled"):
        return "postiz"
    if plataforma in ("x", "tiktok"):
        return "browserpost_existente_ou_browse_mcp"
    return "browse_mcp_agente"


def montar_fila(perfil: dict, estado: dict | None = None, plataformas_override=()) -> list[dict]:
    """Fila plataforma a plataforma: postar -> URL viva -> submeter no CR (outro
    perfil). TikTok só entra com conta existente (`tiktok_exists`) ou pedido
    explícito via override. Plataforma uploaded = próxima ação é o submit no CR
    (retomada nunca reposta); submitted = pular; blocked = listada, não executável."""
    desejadas = [str(p).strip().lower() for p in (plataformas_override or perfil.get("platforms") or [])]
    plats = [p for p in ORDEM_PLATAFORMAS if p in desejadas]
    if perfil.get("tiktok_exists") and "tiktok" not in plats:
        plats = [p for p in ORDEM_PLATAFORMAS if p in set(plats) | {"tiktok"}]
    plats = [p for p in ORDEM_PLATAFORMAS if p in plats]
    por_pl = (estado or {}).get("plataformas") or {}
    handles = perfil.get("handles") or {}
    passos = []
    for i, pl in enumerate(plats, 1):
        e = por_pl.get(pl) or {}
        status = e.get("status") or "pending"
        if status == "submitted":
            acao = "pular_ja_submetido"
        elif status == "blocked":
            acao = "bloqueado"
        elif e.get("url"):
            acao = "submeter_cr"
        else:
            acao = "postar"
        passos.append({
            "ordem": i, "plataforma": pl, "handle": handles.get(pl, ""),
            "browser_postagem": perfil.get("browser", ""), "browser_cr": perfil.get("cr_browser", ""),
            "executor_postagem": _executor(perfil, pl), "pagina_postagem": PAGINA_POSTAGEM.get(pl, ""),
            "esperar_ate": ESPERAR_ATE.get(pl, ""), "acao": acao, "status": status,
            "url": e.get("url", ""), "uploaded_at": e.get("uploaded_at", ""),
            "deadline": deadline_de(e["uploaded_at"]) if e.get("uploaded_at") else "",
            "motivo": e.get("bloqueado_motivo", ""),
            "submit_cr": f"browser {perfil.get('cr_browser', '?')} em <={JANELA_SUBMIT_MIN}min após a URL viva",
        })
    return passos


def assert_perfis(status: dict, perfil: dict) -> list[dict]:
    """Asserta os DOIS browsers do `browse status` conectados (postagem e CR).
    O browser DEFAULT nunca é presumido como o da marca: perfil não listado/
    desconectado = bloqueio nomeado com pedido de handoff — nada é postado."""
    from factories.campaign.crsubmit import BrowseSessao
    browsers = BrowseSessao._browsers_do_status(status or {})
    conectados = [str(b.get("id") or b.get("name") or "?") for b in browsers
                  if isinstance(b, dict) and b.get("connected")]
    bloqueios = []
    for rotulo, bid in (("postagem", perfil.get("browser", "")), ("cr", perfil.get("cr_browser", ""))):
        bid = str(bid or "").strip()
        if not bid:
            continue
        alvo = bid.lower()
        entrada = next((b for b in browsers if isinstance(b, dict) and alvo in (
            str(b.get("id") or "").strip().lower(), str(b.get("name") or "").strip().lower())), None)
        if entrada is None or not entrada.get("connected"):
            bloqueios.append({
                "perfil": rotulo, "browser_id": bid, "conectados": conectados,
                "motivo": (f"perfil de {rotulo} {bid!r} NÃO conectado no browse status "
                           f"(conectados: {', '.join(conectados) or 'nenhum'})"),
                "acao": (f"handoff: conecte o perfil {bid} na extensão browse e rode "
                         "`clippia post --check-profiles` de novo; nunca poste/submeta pelo "
                         "browser default sem este assert"),
            })
    return bloqueios


def buscar_status_browse() -> dict:
    """`browse status --json` real (subprocesso); {} se indisponível (assert bloqueia)."""
    if BROWSE_STATUS_FN is not None:
        try:
            dados = BROWSE_STATUS_FN()
        except Exception:
            return {}
        return dados if isinstance(dados, dict) else {}
    try:
        from factories.campaign.crsubmit import BROWSE_CMD, BROWSE_RUN, _extrair_json_saida, _run_browse_texto
        p = _run_browse_texto(BROWSE_RUN, [BROWSE_CMD, "status", "--json"], timeout=15)
        if getattr(p, "returncode", 1) != 0:
            return {}
        dados = _extrair_json_saida(getattr(p, "stdout", ""))
        return dados if isinstance(dados, dict) else {}
    except Exception:
        return {}


def resolver_perfil(a, campanha) -> dict:
    """Perfil de postagem da campanha (settings posting_profiles): apelido da CLI,
    senão o nome da pasta da campanha. {} = sem declaração."""
    from core.settings import posting_profile
    candidatos = [str(getattr(a, "campaign", "") or "")]
    root = getattr(campanha, "root", None)
    if root is not None:
        candidatos.append(Path(root).name)
    for cand in candidatos:
        if cand:
            p = posting_profile(cand)
            if p:
                return p
    return {}


def validar_legenda(textos: dict, perfil: dict) -> list[str]:
    """Tokens obrigatórios da marca (ex.: Kazlic + #Kazlic) em TODA plataforma da fila.
    Token sem '#' exige a palavra fora de hashtag ('#Kazlic' sozinho NÃO cumpre 'Kazlic')."""
    erros = []
    for token in perfil.get("caption_requires") or []:
        tok = str(token)
        for pl, txt in (textos or {}).items():
            texto = str(txt or "")
            if tok.startswith("#"):
                ok = tok.lower() in texto.lower()
            else:
                ok = re.search(r"(?<![\w#])" + re.escape(tok) + r"(?![\w])", texto, re.I) is not None
            if not ok:
                erros.append(f"caption_requires: {pl} sem {tok!r} na legenda proposta")
    return erros


# ------------------------------------------------------------------ resolução (campanha/clipe)
def _clip_label(number: int) -> str:
    return f"C{number:03d}"


def _mp4_resolvido(folder: Path, a) -> Path:
    if str(getattr(a, "mp4", "") or "").strip():
        p = folder / Path(str(a.mp4)).name
        if not p.is_file():
            raise SystemExit(f"sem_mp4: {p} não existe na pasta do clipe {folder} (--mp4 é só o nome do arquivo)")
        return p
    from core.cliplayout import promoted_clip
    prom = promoted_clip(folder)
    if prom is not None and len(prom) > 2 and prom[2] is not None:
        return Path(prom[2])
    mp4s = sorted(folder.glob("*.mp4"), key=lambda m: m.stat().st_mtime)
    if not mp4s:
        raise SystemExit(f"sem_mp4: nenhum .mp4 em {folder} (renderize/exporte o clipe antes)")
    return mp4s[-1]


def _preflight(folder: Path):
    """(path|None, [erros]) do preflight.md da versão promovida ou o mais recente."""
    prom_dir = None
    try:
        from core.cliplayout import promoted_clip
        prom = promoted_clip(folder)
        if prom is not None:
            prom_dir = Path(prom[0]).parent
    except Exception:
        prom_dir = None
    pf = prom_dir / "preflight.md" if prom_dir and (prom_dir / "preflight.md").is_file() else None
    if pf is None:
        achados = sorted(folder.rglob("preflight.md"), key=lambda f: f.stat().st_mtime, reverse=True) if folder.is_dir() else []
        pf = achados[0] if achados else None
    if pf is None:
        return None, []
    from core.findings import preflight_errors_from_md
    return pf, preflight_errors_from_md(pf.read_text(encoding="utf-8"))


def _textos_resolvidos(c, folder: Path, plats, a):
    """-> (textos {pl: str}, titulo, origem, erro|None). --caption autoral vence;
    senão a fonte canônica `_fontes/post.yaml` via `postsend._textos` (mesma
    validação/stale do caminho Postiz)."""
    if str(getattr(a, "caption", "") or "").strip():
        caption = str(a.caption).strip()
        titulo = str(getattr(a, "title", "") or "").strip() or caption[:100]
        return {pl: caption for pl in plats}, titulo, "cli_caption", None
    try:
        from factories.campaign import postsend as PS
        textos_d, _perg, erros = PS._textos(c, folder, plats)
        if erros:
            return {}, "", "post", "texto reprovado: " + "; ".join(erros[:3])
        return ({pl: (textos_d.get(pl) or {}).get("texto", "") for pl in plats},
                str((textos_d.get("youtube") or {}).get("titulo", "")), "post_yaml", None)
    except SystemExit as exc:
        return {}, "", "", str(exc)


# ------------------------------------------------------------------ CLI
def _imprimir_plano(dados: dict, passos: list, bloqueios: list) -> None:
    print("=== post (fila da marca: postar -> URL viva -> CR em <=30min) ===")
    print(f"campanha: {dados['campanha']}  clip: {dados['clip']}")
    print(f"mp4: {dados['mp4']} (destino {dados['destino_rel']})")
    perfis = dados["perfis"]
    for rotulo in ("postagem", "cr"):
        info = perfis[rotulo]
        marca = "OK" if info["ok"] else f"BLOQUEADO: {info['motivo']}"
        print(f"perfil {rotulo}: {info['browser_id']} [{marca}]")
    pf = dados["preflight"]
    if pf["path"]:
        print(f"preflight: {pf['path']} ({'com ERRO: ' + '; '.join(pf['erros']) if pf['erros'] else 'sem ERRO'})")
    else:
        print("preflight: (nenhum preflight.md encontrado — AVISO, rode o pré-voo antes de postar)")
    if dados.get("legenda"):
        print("legenda proposta:")
        for pl in [p for p in ORDEM_PLATAFORMAS if p in dados["legenda"]] or list(dados["legenda"]):
            print(f"  {pl}: {dados['legenda'][pl]}")
    print(f"fila (postar -> URL viva -> submeter no CR em <={JANELA_SUBMIT_MIN}min, plataforma a plataforma):")
    for s in passos:
        extra = f" url={s['url']}" if s["url"] else ""
        extra += f" deadline={s['deadline']}" if s["deadline"] else ""
        extra += f" motivo={s['motivo']}" if s["motivo"] else ""
        print(f"  {s['ordem']}. {s['plataforma']} handle={s['handle'] or '?'} "
              f"browser_postagem={s['browser_postagem']} executor={s['executor_postagem']} "
              f"pagina={s['pagina_postagem']} acao={s['acao']}{extra}")
        print(f"     CR: browser_cr={s['browser_cr']} ({s['submit_cr']}); esperar até: {s['esperar_ate']}")
    if bloqueios:
        print("bloqueios:")
        for b in bloqueios:
            print(f"  - [{b.get('tipo', 'perfil')}] {b.get('msg') or b.get('motivo', '')}")
    if dados.get("proximo_passo"):
        print(f"proximo passo: {dados['proximo_passo']}")


def cmd_post(a, campanha=None) -> dict:
    """Máquina de estados da postagem da marca. Sem ação = dry-run (plano completo,
    zero escrita, zero navegador além do `browse status` somente-leitura)."""
    from core.cliplayout import parse_clip_ref
    if campanha is None:
        from core.paths import Campaign
        campanha = Campaign.find(a.campaign)
    c = campanha
    perfil = resolver_perfil(a, c)
    if not perfil:
        raise SystemExit(f"sem_perfil_postagem: campanha {a.campaign!r} sem posting_profiles em "
                         "settings/campaigns.yaml (declare browser/cr_browser/handles); nada feito")
    clip_ref = parse_clip_ref(c.root, a.clip)
    folder = Path(clip_ref.folder)
    clip_label = _clip_label(clip_ref.number)
    mp4 = _mp4_resolvido(folder, a)

    acoes = {
        "dry_run": bool(getattr(a, "dry_run", False)), "init": bool(getattr(a, "init", False)),
        "status": bool(getattr(a, "status", False)), "next": bool(getattr(a, "next", False)),
        "check_profiles": bool(getattr(a, "check_profiles", False)),
        "mark_uploaded": bool(str(getattr(a, "mark_uploaded", "") or "").strip()),
        "mark_submitted": bool(str(getattr(a, "mark_submitted", "") or "").strip()),
        "record_failure": bool(str(getattr(a, "record_failure", "") or "").strip()),
        "mark_blocked": bool(str(getattr(a, "mark_blocked", "") or "").strip()),
    }
    ligadas = [k for k, v in acoes.items() if v]
    if len(ligadas) > 1:
        raise SystemExit(f"ações mutuamente exclusivas: {ligadas} — rode uma por vez "
                         "(plano -> --init -> --mark-uploaded -> --mark-submitted)")
    modo = ligadas[0] if ligadas else "dry_run"

    estado_p = caminho_estado(c.interno, clip_label)
    estado = carregar_estado(estado_p)

    override = [p.strip().lower() for p in str(getattr(a, "platforms", "") or "").split(",") if p.strip()]
    if override:
        ruins = [p for p in override if p not in ORDEM_PLATAFORMAS]
        if ruins:
            print(f"ERRO plataforma_invalida: {ruins} fora da fila paga {ORDEM_PLATAFORMAS}. "
                  f"rode: clippia post --campaign {a.campaign} --clip {clip_label} --platforms youtube")
            raise SystemExit(f"--platforms: {ruins} fora da fila paga {ORDEM_PLATAFORMAS} "
                             "(facebook fora do payout não entra na fila do CR)")
    plataformas_fila = [s["plataforma"] for s in montar_fila(perfil, estado, override)]

    # textos: obrigatórios p/ init/dry-run sem estado; com estado, retomada/marks
    # não dependem de re-resolver a legenda (o estado já a registrou).
    textos, titulo, origem_texto, erro_texto = _textos_resolvidos(c, folder, plataformas_fila, a)
    erros_legenda = validar_legenda(textos, perfil) if textos else []

    pf_path, pf_erros = _preflight(folder)
    ignorar_pf = bool(getattr(a, "ignore_preflight", False))

    status_browse = buscar_status_browse()
    bloqueios_perfil = assert_perfis(status_browse, perfil)
    bloqueios = [{"tipo": "perfil_" + b["perfil"], "msg": b["motivo"], **b} for b in bloqueios_perfil]
    if erro_texto and modo in ("init", "dry_run") and estado is None:
        bloqueios.append({"tipo": "sem_legenda", "msg": erro_texto})
    for e in erros_legenda:
        bloqueios.append({"tipo": "caption_requires", "msg": e})
    if pf_erros and not ignorar_pf:
        bloqueios.append({"tipo": "preflight", "msg": f"preflight com ERRO em {pf_path}: {'; '.join(pf_erros[:3])}"})

    dados = {
        "schema": "clippia-post/1", "comando": "post", "modo": modo,
        "campanha": str(getattr(a, "campaign", "") or ""), "clip": clip_label,
        "mp4": str(mp4), "destino_rel": f"cortes/{folder.name}/{mp4.name}",
        "estado_path": str(estado_p), "estado_existe": estado is not None,
        "perfil": {"browser": perfil.get("browser", ""), "cr_browser": perfil.get("cr_browser", ""),
                   "handles": perfil.get("handles") or {},
                   "postiz_enabled": bool((perfil.get("postiz") or {}).get("enabled"))},
        "perfis": {
            "postagem": {"browser_id": perfil.get("browser", ""),
                         "ok": not any(b["perfil"] == "postagem" for b in bloqueios_perfil),
                         "motivo": next((b["motivo"] for b in bloqueios_perfil if b["perfil"] == "postagem"), "")},
            "cr": {"browser_id": perfil.get("cr_browser", ""),
                   "ok": not any(b["perfil"] == "cr" for b in bloqueios_perfil),
                   "motivo": next((b["motivo"] for b in bloqueios_perfil if b["perfil"] == "cr"), "")},
        },
        "perfis_ok": not bloqueios_perfil,
        "bloqueios": bloqueios,
        "preflight": {"path": str(pf_path or ""), "erros": pf_erros, "ignorado": bool(ignorar_pf and pf_erros)},
        "titulo": titulo, "legenda_origem": origem_texto,
        "legenda": textos if textos else dict((estado or {}).get("legenda") or {}),
        "proximo_passo": "", "proxima_acao": "", "proximo_passo_plataforma": "",
    }

    if modo == "check_profiles":
        print(f"perfil postagem: {perfil.get('browser')} / perfil CR: {perfil.get('cr_browser')}")
        if bloqueios_perfil:
            for b in bloqueios_perfil:
                print(f"BLOQUEADO [{b['perfil']}]: {b['motivo']} — {b['acao']}")
            print(f"ERRO perfil_bloqueado: {bloqueios_perfil[0]['perfil']} não conectado "
                  f"({bloqueios_perfil[0]['motivo']}). "
                  f"rode: clippia post --campaign {a.campaign} --clip {clip_label} "
                  "--check-profiles (de novo, após conectar o perfil no browse)")
            raise SystemExit(f"check_profiles: {bloqueios_perfil[0]['perfil']} BLOQUEADO: "
                             f"{bloqueios_perfil[0]['motivo']} (conectados: "
                             f"{', '.join(bloqueios_perfil[0]['conectados']) or 'nenhum'}); nada postado/submetido")
        print("OK: os dois perfis (postagem e CR) estão conectados no browse status")
        # O helper (job/índice) não cobre o assert de perfis: imprime o
        # fallback do próprio cálculo (:698) pela impressora do dono único.
        dados["proximo_passo"] = (f"rode `clippia post --campaign {a.campaign} --clip {clip_label} --dry-run` "
                                  "e siga a fila (postar -> URL viva -> CR em <=30min)")
        from factories.campaign import nextstep as NS
        NS.imprimir_proximo_passo(a.campaign, None, dados=dados,
                                  resultado={"texto": dados["proximo_passo"], "comando": "",
                                             "estado": "check_profiles"})
        return dados

    def _garantir_estado() -> dict:
        nonlocal estado
        if estado is None:
            estado = estado_novo(clip_label, plataformas_fila, perfil_nome=str(getattr(a, "campaign", "") or ""))
        else:
            for pl in plataformas_fila:
                estado["plataformas"].setdefault(pl, _plataforma_nova())
        return estado

    if modo == "init":
        duros = [b for b in bloqueios if b["tipo"] in ("caption_requires", "sem_legenda")]
        if any(b["tipo"] == "sem_legenda" for b in duros):
            d0 = duros[0]
            raise SystemExit(f"sem_legenda: {d0['msg']} (rode `clippia post-build --campaign {a.campaign} "
                             f"--clip {clip_label}` ou passe --caption \"... #Kazlic\")")
        if duros:
            raise SystemExit("caption_requires violado: " + "; ".join(b["msg"] for b in duros) + "; nada registrado")
        if pf_erros and not ignorar_pf:
            raise SystemExit(f"preflight com ERRO em {pf_path}: {'; '.join(pf_erros[:3])} "
                             "(corrija o clipe ou registre o aceite com --ignore-preflight --por <quem>)")
        est = _garantir_estado()
        est["mp4"] = str(mp4)
        if textos:
            est["legenda"] = dict(textos)
        est["perfil"] = {"browser": perfil.get("browser", ""), "cr_browser": perfil.get("cr_browser", ""),
                         "handles": perfil.get("handles") or {}}
        if pf_erros and ignorar_pf:
            est["preflight_ignorado"] = {"por": str(getattr(a, "por", "") or "usuario (--ignore-preflight)"),
                                         "em": _agora(getattr(a, "at", "")), "erros": list(pf_erros)}
        salvar_estado(estado_p, est)
        print(f"estado criado/atualizado: {estado_p} (retomada preserva URLs já registradas)")

    if modo in ("mark_uploaded", "mark_submitted", "record_failure", "mark_blocked"):
        pl_alvo = str(getattr(a, "platform", "") or getattr(a, modo, "") or "").strip().lower()
        if pl_alvo not in ORDEM_PLATAFORMAS:
            print(f"ERRO plataforma_invalida: {pl_alvo!r} não é {ORDEM_PLATAFORMAS}. "
                  f"rode: clippia post --campaign {a.campaign} --clip {clip_label} "
                  f"--{modo.replace('_', '-')} youtube")
            raise SystemExit(f"--platform/--{modo.replace('_', '-')} inválido: {pl_alvo!r} (use {ORDEM_PLATAFORMAS})")
        est = _garantir_estado()
        handle = (perfil.get("handles") or {}).get(pl_alvo, "")
        try:
            if modo == "mark_uploaded":
                r = aplicar_uploaded(est, pl_alvo, str(getattr(a, "url", "") or ""), getattr(a, "at", ""), handle=handle)
                salvar_estado(estado_p, est)
                print(f"uploaded {pl_alvo}: {r['url']} em {r['uploaded_at']} — deadline CR (browser "
                      f"{perfil.get('cr_browser')}): {r['deadline']} (<=30min); submeta AGORA e rode --mark-submitted")
            elif modo == "mark_submitted":
                r = aplicar_submitted(est, pl_alvo, getattr(a, "at", ""), str(getattr(a, "evidence", "") or ""))
                salvar_estado(estado_p, est)
                print(f"submitted {pl_alvo}: dentro_janela={r['dentro_janela']} submit_atrasado={r['submit_atrasado']} "
                      f"evidencia={str(getattr(a, 'evidence', ''))[:120]!r}")
            elif modo == "record_failure":
                r = aplicar_falha(est, pl_alvo, str(getattr(a, "reason", "") or "falha registrada"),
                                  kind=str(getattr(a, "kind", "") or ""), em_iso=getattr(a, "at", ""))
                salvar_estado(estado_p, est)
                print(f"falha {pl_alvo}: tentativas={r['tentativas']} verificacao_falhas={r['verificacao_falhas']} status={r['status']}"
                      + (f" — BLOQUEADO: {r['bloqueado_motivo']}" if r["status"] == "blocked" else ""))
            else:
                r = aplicar_bloqueio(est, pl_alvo, str(getattr(a, "reason", "") or "bloqueado manualmente"),
                                     em_iso=getattr(a, "at", ""))
                salvar_estado(estado_p, est)
                print(f"bloqueado {pl_alvo}: {r['bloqueado_motivo']}")
        except ValueError as exc:
            raise SystemExit(str(exc))
        dados["resultado"] = r
        dados["estado"] = est

    passos = montar_fila(perfil, estado, override)
    dados["fila"] = [s["plataforma"] for s in passos]
    dados["passos"] = passos
    proximo = next((s for s in passos if s["acao"] in ("postar", "submeter_cr")), None)
    if proximo is not None:
        dados["proxima_acao"] = proximo["acao"]
        dados["proximo_passo_plataforma"] = proximo["plataforma"]
        if proximo["acao"] == "postar":
            dados["proximo_passo"] = (
                f"agente (MCP browse, browser={proximo['browser_postagem']}): postar {proximo['plataforma']} "
                f"em {proximo['pagina_postagem']} -> capturar URL viva -> "
                f"`clippia post --campaign {a.campaign} --clip {clip_label} --mark-uploaded {proximo['plataforma']} --url <URL_VIVA>`")
        else:
            dados["proximo_passo"] = (
                f"submeter {proximo['plataforma']} no CR (browser={proximo['browser_cr']}, deadline "
                f"{proximo['deadline']}) lendo a confirmação -> "
                f"`clippia post --campaign {a.campaign} --clip {clip_label} --mark-submitted {proximo['plataforma']} "
                f"--evidence \"<confirmação lida>\"`")
    elif passos and all(s["acao"] == "pular_ja_submetido" for s in passos):
        dados["proxima_acao"] = "concluido"
        dados["proximo_passo"] = "todas as plataformas da fila já submetidas; nada a postar/submeter"
    elif passos and all(s["acao"] == "bloqueado" for s in passos):
        dados["proxima_acao"] = "bloqueado"
        dados["proximo_passo"] = "todas as plataformas bloqueadas (ver motivos); resolva o bloqueio do usuário e rode --init de novo"
    else:
        dados["proximo_passo"] = (f"rode `clippia post --campaign {a.campaign} --clip {clip_label} --dry-run` "
                                  "e siga a fila (postar -> URL viva -> CR em <=30min)")

    if modo == "status" and estado is not None:
        agora_iso = _agora(getattr(a, "at", ""))
        print(f"=== post status {clip_label} (agora {agora_iso}) — estado: {estado_p} ===")
        for s in passos:
            e = estado["plataformas"].get(s["plataforma"]) or {}
            rest = restantes_s(e.get("uploaded_at", ""), agora_iso) if e.get("uploaded_at") else None
            print(f"  {s['plataforma']}: status={s['status']} acao={s['acao']} url={e.get('url', '') or '-'} "
                  f"deadline={s['deadline'] or '-'} restantes_s={rest if rest is not None else '-'}"
                  + (f" motivo={s['motivo']}" if s["motivo"] else ""))
        dados["estado"] = estado
        # Última linha reusando o cálculo acima (:676-699) via impressora do
        # dono único — o helper job/índice não cobre o post-state daqui.
        from factories.campaign import nextstep as NS
        NS.imprimir_proximo_passo(a.campaign, None, dados=dados,
                                  resultado={"texto": dados["proximo_passo"], "comando": "",
                                             "estado": "post_status"})
    elif modo in ("dry_run", "init", "next", "status"):
        _imprimir_plano(dados, passos, bloqueios)
    elif modo in ("mark_uploaded", "mark_submitted", "record_failure", "mark_blocked"):
        from factories.campaign import nextstep as NS
        NS.imprimir_proximo_passo(a.campaign, None, dados=dados,
                                  resultado={"texto": dados["proximo_passo"], "comando": "",
                                             "estado": "post_mark"})
    return dados


def add_parser(sub) -> None:
    p = sub.add_parser("post", help="fila de postagem da marca (browse): YT->CR, IG->CR, X->CR "
                         "plataforma a plataforma (<=30min por plataforma, perfis asserados); sem ação = dry-run")
    p.add_argument("--campaign", required=True, help="apelido de settings/campaigns.yaml (ex.: kazlic)")
    p.add_argument("--clip", required=True, help="ex.: C002, 002 ou 2")
    p.add_argument("--episode", default="", help="aceito por paridade com os demais comandos de post (a fila é por clipe)")
    p.add_argument("--platforms", default="", help="override da fila paga (ex.: youtube,instagram); vazio = posting_profiles")
    p.add_argument("--mp4", default="", help="nome do MP4 dentro de cortes/<clipe>/ (vazio = promovido/mais recente)")
    p.add_argument("--caption", default="", help="legenda autoral manual (vence o post.yaml; valida caption_requires)")
    p.add_argument("--title", default="", help="título (YouTube) quando --caption manual é usado")
    p.add_argument("--dry-run", action="store_true", help="plano completo sem escrever estado (default sem ação)")
    p.add_argument("--init", action="store_true", help="cria/atualiza .clippia/post/<CLIP>.json preservando o já postado")
    p.add_argument("--status", action="store_true", help="estado por plataforma + tempo restante p/ o deadline do CR")
    p.add_argument("--next", action="store_true", help="próximo passo executável da fila (retomada idempotente)")
    p.add_argument("--check-profiles", action="store_true", help="asserata postagem+CR conectados no browse status (exit≠0 se faltar)")
    p.add_argument("--mark-uploaded", default="", metavar="PLATAFORMA", help="registra a URL pública viva pós-publicação (inicia o relógio de 30min)")
    p.add_argument("--mark-submitted", default="", metavar="PLATAFORMA", help="registra o submit no CR com --evidence (confirmação lida)")
    p.add_argument("--record-failure", default="", metavar="PLATAFORMA", help="registra uma falha (--kind verificacao_* bloqueia após 3)")
    p.add_argument("--mark-blocked", default="", metavar="PLATAFORMA", help="bloqueia a plataforma com --reason (handoff, perfil, etc.)")
    p.add_argument("--platform", default="", help="plataforma dos --mark-* quando o valor da flag não a carrega")
    p.add_argument("--url", default="", help="URL pública viva (--mark-uploaded)")
    p.add_argument("--evidence", default="", help="confirmação lida na tela do CR (--mark-submitted; ex.: 'Clipe enviado')")
    p.add_argument("--reason", default="", help="motivo (--record-failure/--mark-blocked)")
    p.add_argument("--kind", default="", help="tipo da falha (verificacao_email = código repetido que expira)")
    p.add_argument("--at", default="", help="ISO 8601 do evento (default: agora) — relógio do agente/teste")
    p.add_argument("--ignore-preflight", action="store_true", help="aceite explícito: ignora ERRO de pré-voo e REGISTRA o aceite no estado")
    p.add_argument("--por", default="", help="quem aceitou ignorar o pré-voo (--ignore-preflight; gravado no estado)")
    p.set_defaults(fn=cmd_post)
