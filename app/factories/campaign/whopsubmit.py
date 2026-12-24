"""Submissão determinística no Whop/Reach via DOM na página logada (sem IA no loop).

Fatos observados (campanha jake-paul, `prod_L3yjvp6j0ykxe`):
- A campanha mora em https://reachclipping.whop.site/campaigns/<id> (e /submissions);
  o login é via whop.com/oauth (reachclipping.whop.site/api/auth/callback) — deslogado,
  a página redireciona p/ whop.com/login.
- Submissão manual na UI: "Enviar clipe" -> colar o link -> "Li os requisitos" ->
  conferir "Clipe enviado"/"In review" por plataforma.

Não há contrato de API de submissão confirmado p/ este host (o POST do
contentrewards.com NÃO serve aqui), então o envio é DOM, reaproveitando o contrato de
sessão do `crsubmit` (CdpSessao/BrowseSessao: navegar/avaliar/href) e as receitas de JS
do submit manual do scraper (`app/scraper/submit.py`), tolerantes PT/EN. Uma varredura
somente-leitura dos recursos da página pode achar um endpoint de submissões p/ dedupe
(fetch same-origin GET); nunca se adivinha um POST.

Ordem por link: abrir a página -> (deslogado? `login_necessario` sem preencher nada) ->
dedupe (link já listado na página ou ledger) -> "Enviar clipe" -> colar link -> marcar
requisitos -> enviar -> evidência na página (link listado / "Clipe enviado" /
"In review" novo). Falha de um link não impede os outros; login no meio aborta tudo.

Testabilidade: `sessao_factory` injetável e SLEEP trocável — os testes rodam sem rede e
sem navegador real (FakeSessao despacha pelos marcadores `clippia-whop-submit:*`).
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
from pathlib import Path

from factories.campaign.crsubmit import (
    CRSubmitError,
    LoginNecessario,
    criar_sessao_factory,
    normalizar_url,
    perfil_padrao,
)

SLEEP = time.sleep
ORIGEM = "https://reachclipping.whop.site"
CAMPANHA_PATH = "/campaigns/{cid}"
CONFIRMACOES = ("clipe enviado", "in review", "clip submitted", "submitted")
_URL_RE = re.compile(r"https?://[^\s\"'<>`)\]]+")

_JS_COLETAR_LINKS = """/*clippia-whop-submit:coletar-links*/ (() => {
  return [...document.querySelectorAll('a[href]')].map(a => a.href);
})()"""

_JS_DESCOBRIR_API = """/*clippia-whop-submit:descobrir-api*/ (() => {
  try {
    return performance.getEntriesByType('resource')
      .map(e => e.name).filter(u => /submission/i.test(u));
  } catch (e) { return []; }
})()"""

_JS_ABRIR = """/*clippia-whop-submit:abrir*/ (() => {
  const els = [...document.querySelectorAll('button, a, [role="button"]')];
  const alvo = els.find(e => /enviar clipe|submit[^"]*clip|enviar v[ií]deo|submit video/i
    .test(((e.innerText || '') + ' ' + (e.getAttribute('aria-label') || '')).trim()));
  if (!alvo) return false;
  alvo.click(); return true;
})()"""

_JS_PASTE = """/*clippia-whop-submit:paste*/ (() => {
  const els = [...document.querySelectorAll('button, a, [role="button"]')];
  const alvo = els.find(e => /paste a link|colar[^"]*link|colar link/i
    .test(((e.innerText || '') + ' ' + (e.getAttribute('aria-label') || '')).trim()));
  if (!alvo) return false;
  alvo.click(); return true;
})()"""

_JS_LINK = """/*clippia-whop-submit:link*/ (() => {
  const valor = %s;
  const dlg = document.querySelector('[role="dialog"]') || document;
  const inp = dlg.querySelector('input[type="url"]')
    || dlg.querySelector('input[placeholder*="link" i]')
    || dlg.querySelector('input[name*="url" i]')
    || dlg.querySelector('input[aria-label*="link" i]')
    || dlg.querySelector('input[aria-label*="url" i]')
    || dlg.querySelector('textarea[placeholder*="link" i]');
  if (!inp) return false;
  inp.focus();
  const proto = inp.tagName === 'TEXTAREA' ? window.HTMLTextAreaElement.prototype
                                          : window.HTMLInputElement.prototype;
  const setter = Object.getOwnPropertyDescriptor(proto, 'value').set;
  setter.call(inp, valor);
  inp.dispatchEvent(new Event('input', {bubbles: true}));
  inp.dispatchEvent(new Event('change', {bubbles: true}));
  return inp.value === valor;
})()"""

_JS_REQUISITOS = """/*clippia-whop-submit:requisitos*/ (() => {
  const dlg = document.querySelector('[role="dialog"]') || document;
  const boxes = [...dlg.querySelectorAll('input[type="checkbox"]')]
    .filter(b => !b.disabled);
  if (!boxes.length) return 'sem-checkbox';
  boxes.filter(b => !b.checked).forEach(b => b.click());
  return boxes.every(b => b.checked) ? 'ok' : 'parcial';
})()"""

_JS_ENVIAR = """/*clippia-whop-submit:enviar*/ (() => {
  const els = [...document.querySelectorAll('button, [role="button"]')]
    .filter(e => !e.disabled
      && /^(enviar|submit)( clipe| clip| v[ií]deo| video)?$/i
        .test(((e.innerText || '') + ' ' + (e.getAttribute('aria-label') || '')).trim()));
  if (!els.length) return false;
  els[els.length - 1].click(); return true;
})()"""

_JS_LINK_READY = """/*clippia-whop-submit:link-ready*/ (() => {
  const t = document.body?.innerText || '';
  return /link ready|pronto para enviar|ready to submit/i.test(t);
})()"""

_JS_SUBMIT_DONE = """/*clippia-whop-submit:submit-done*/ (() => {
  const t = document.body?.innerText || '';
  return /clip submitted|clipe enviado|submitted!/i.test(t);
})()"""


class WhopSubmitError(CRSubmitError):
    codigo = "whop_submit_falhou"


def _erro_whop(mensagem: str, codigo: str) -> WhopSubmitError:
    exc = WhopSubmitError(mensagem)
    exc.codigo = codigo
    return exc


# ---------------------------------------------------------------- plano (puro)
def url_campanha_whop(campaign_id: str, origem: str = ORIGEM) -> str:
    return f"{str(origem or ORIGEM).rstrip('/')}{CAMPANHA_PATH.format(cid=campaign_id)}"


def _pagina_de(destino, campaign_id: str) -> str:
    if isinstance(destino, dict):
        if destino.get("url_campanha"):
            return str(destino["url_campanha"])
        if destino.get("origem"):
            return url_campanha_whop(campaign_id, str(destino["origem"]))
    return url_campanha_whop(campaign_id)


def _normalizar_itens_whop(itens) -> list:
    out = []
    for it in itens or []:
        if isinstance(it, dict):
            out.append((str(it.get("platform") or it.get("plataforma") or ""), str(it.get("url") or "")))
        else:
            pl, url = it
            out.append((str(pl), str(url)))
    return out


def planejar_whop(itens, campaign_id, pagina, servidor_norm=frozenset(), ledger_norm=frozenset()):
    """Plano DOM por link, sem rede/navegador. Pular = já listado na página (servidor) ou no ledger local."""
    plano = []
    vistos = set()
    for pl, url in _normalizar_itens_whop(itens):
        chave = normalizar_url(url)
        ja = chave in servidor_norm or chave in ledger_norm or (bool(chave) and chave in vistos)
        if not ja and chave:
            vistos.add(chave)
        plano.append({
            "plataforma": pl, "url": url,
            "acao": "pular" if ja else "submeter",
            "motivo": "ja_cadastrado" if ja else "",
            "destino": "whop", "pagina": pagina,
            "acoes": [] if ja else [
                f"abrir {pagina}",
                "clicar 'Enviar clipe'",
                f"preencher link {url}",
                "marcar checkbox 'Li os requisitos'",
                "enviar",
                "confirmar evidencia na pagina (link listada / 'Clipe enviado' / 'In review')",
            ],
        })
    return plano


# ---------------------------------------------------------------- página / login (puro + sessão)
def eh_login_whop(href: str) -> bool:
    """Redirect de login do Whop (whop.com/oauth) na URL atual."""
    h = str(href or "").lower()
    return ("whop.com/login" in h or "whop.com/oauth" in h or "/login" in h
            or "signin" in h or "/oauth" in h)


def mensagem_login_whop(sessao=None, cdp_url: str = "") -> str:
    """Mensagem de login apontando o Whop/Reach (nunca o contentrewards.com)."""
    msg = getattr(sessao, "mensagem_login_necessario", None)
    if callable(msg):
        try:
            texto = str(msg() or "")
        except Exception:
            texto = ""
        if "whop" in texto.lower():
            return texto
    modo = str(getattr(sessao, "modo", "") or "")
    if modo == "extension":
        return (f"sessão não logada no Whop/Reach ({ORIGEM}, via whop.com) no Edge pessoal "
                "conectado à extensão browse; faça login lá e rode o --submit de novo")
    if modo == "cdp" or cdp_url:
        return (f"sessão não logada no Whop/Reach (navegador anexado via CDP, {ORIGEM}); "
                "faça login no navegador aberto e rode o --submit de novo")
    return (f"sessão não logada no Whop/Reach (modo profile legado opt-in, {ORIGEM}); rode uma vez "
            "`clippia contentrewards-links --campaign <c> --clip <C##> --login` e faça login "
            "na página da campanha Whop no navegador que abriu "
            "(o caminho padrão é o Edge pessoal via extensão browse)")


def _login_necessario(sessao, cdp_url: str = ""):
    raise LoginNecessario(mensagem_login_whop(sessao, cdp_url=cdp_url))


def _href(sessao) -> str:
    try:
        href = sessao.href()
    except Exception:
        href = sessao.avaliar("location.href", timeout=15)
    return str(href or "")


def _texto_pagina(sessao) -> str:
    fn = getattr(sessao, "inner_text", None)
    if callable(fn):
        try:
            return str(fn() or "")
        except Exception:
            pass
    val = sessao.avaliar("(document.body?.innerText || '')", timeout=15)
    return val if isinstance(val, str) else ""


def _urls_normalizadas(texto: str) -> set:
    out = set()
    for achada in _URL_RE.findall(str(texto or "")):
        limpa = achada.rstrip(".,;")
        if limpa:
            out.add(normalizar_url(limpa))
    return out


def _coletar_hrefs(sessao) -> list:
    val = sessao.avaliar(_JS_COLETAR_LINKS, timeout=15)
    return [str(h) for h in val] if isinstance(val, list) else []


def _urls_na_pagina(sessao) -> set:
    """Links já submetidos visíveis na página (âncoras + URLs no texto), normalizados p/ dedupe."""
    out = {normalizar_url(h) for h in _coletar_hrefs(sessao) if h}
    out |= _urls_normalizadas(_texto_pagina(sessao))
    return out


def _urls_de_corpo(body) -> set:
    out = set()

    def visita(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k.lower() in ("url", "href", "link", "permalink") and isinstance(v, str) and v.startswith("http"):
                    out.add(normalizar_url(v))
                else:
                    visita(v)
        elif isinstance(x, list):
            for v in x:
                visita(v)

    visita(body)
    return out


def _descobrir_urls_api(sessao) -> set:
    """Endpoint de submissões descoberto nos recursos da página: só GET same-origin p/ dedupe.

    Qualquer falha (sem fetch_api, 404, corpo estranho) = conjunto vazio e o fluxo DOM segue;
    nenhum POST é adivinhado a partir da descoberta.
    """
    fetch_api = getattr(sessao, "fetch_api", None)
    if not callable(fetch_api):
        return set()
    try:
        recursos = sessao.avaliar(_JS_DESCOBRIR_API, timeout=15)
    except Exception:
        return set()
    if not isinstance(recursos, list):
        return set()
    out = set()
    for rec in recursos[:3]:
        rec = str(rec or "")
        if not rec.startswith(("http://", "https://", "/")):
            continue
        try:
            p = urllib.parse.urlsplit(rec)
            path = p.path + (f"?{p.query}" if p.query else "")
        except ValueError:
            continue
        if not p.path.startswith("/"):
            continue
        try:
            status, body, _t = fetch_api("GET", path, timeout=20)
        except Exception:
            continue
        if status == 200:
            out |= _urls_de_corpo(body)
    return out


def evidencia_pagina(texto: str, hrefs_norm, url: str, texto_antes: str = "") -> str:
    """Evidência de aceite na página: link listado, ou marcador de confirmação NOVO (não estava antes)."""
    alvo = normalizar_url(url)
    if alvo and (alvo in hrefs_norm or alvo in _urls_normalizadas(texto)):
        return "link_na_pagina"
    baixo, antes = str(texto or "").lower(), str(texto_antes or "").lower()
    for m in CONFIRMACOES:
        if m in baixo and m not in antes:
            return m
    return ""


# ---------------------------------------------------------------- orquestração
def _esperar_js(sessao, js: str, *, timeout_s: float, dormir=SLEEP) -> bool:
    """Poll avaliando a receita até verdade/estourar; login no meio vira LoginNecessario."""
    fim = time.monotonic() + max(0.0, float(timeout_s or 0))
    tentativas = 0
    while tentativas < 40:
        tentativas += 1
        if eh_login_whop(_href(sessao)):
            _login_necessario(sessao)
        try:
            if sessao.avaliar(js, timeout=15):
                return True
        except Exception:
            pass
        if time.monotonic() >= fim:
            return False
        dormir(0.5)
    return False


def _submeter_um(sessao, item, *, timeout_s: float = 60.0, verify_timeout_s: float | None = None) -> str:
    """Um link pelo DOM; devolve a evidência. Login no meio aborta (LoginNecessario).

    Fluxo real (validado ao vivo 2026-12-22): Submit clip -> "Or paste a link" ->
    textbox "Clip link 1" (+ "link ready") -> checkbox I've read... -> Submit ->
    "Clip submitted!" ("In review"). Aceita PT/EN em todos os rótulos.
    """
    url = item["url"]
    if eh_login_whop(_href(sessao)):
        _login_necessario(sessao)
    texto_antes = _texto_pagina(sessao)
    try:  # marcador "Clip submitted!" pré-existente (diálogo reaproveitado) não confirma ESTE link
        done_antes = bool(sessao.avaliar(_JS_SUBMIT_DONE, timeout=15))
    except Exception:
        done_antes = False
    if not sessao.avaliar(_JS_ABRIR, timeout=timeout_s):
        raise _erro_whop("botão 'Enviar clipe' não encontrado na página da campanha Whop "
                         "(sessão caiu ou layout mudou); nada foi enviado p/ este link",
                         "submit_botao_nao_encontrado")
    # o campo de link só surge após "Or paste a link"/"colar link"
    if not _esperar_js(sessao, _JS_PASTE, timeout_s=timeout_s):
        raise _erro_whop("botão 'Or paste a link' não encontrado no formulário Whop "
                         "(layout mudou?); nada foi enviado p/ este link",
                         "submit_paste_nao_encontrado")
    # o clique em paste retorna na hora, mas o input renderiza depois (React):
    # poll até o campo existir em vez de uma única avaliação (corrida paste->link)
    if not _esperar_js(sessao, _JS_LINK % json.dumps(url), timeout_s=timeout_s):
        raise _erro_whop("campo do link não encontrado após abrir 'Enviar clipe'; "
                         "nada foi enviado p/ este link", "submit_campo_link_nao_encontrado")
    _esperar_js(sessao, _JS_LINK_READY, timeout_s=timeout_s)
    req = sessao.avaliar(_JS_REQUISITOS, timeout=timeout_s)
    if req != "ok":
        raise _erro_whop(f"checkbox de requisitos não marcado ({req}); nada foi enviado p/ este link",
                         "submit_requisitos_nao_marcados")
    if not sessao.avaliar(_JS_ENVIAR, timeout=timeout_s):
        raise _erro_whop("botão de envio não encontrado no formulário Whop; "
                         "nada foi enviado p/ este link", "submit_botao_enviar_nao_encontrado")
    espera = float(verify_timeout_s) if verify_timeout_s else max(float(timeout_s or 15), 60.0)
    fim = time.monotonic() + espera
    texto, hrefs_norm = "", set()
    while True:
        if eh_login_whop(_href(sessao)):
            _login_necessario(sessao)
        try:
            if not done_antes and sessao.avaliar(_JS_SUBMIT_DONE, timeout=15):
                return "clip submitted"
        except Exception:
            pass
        texto = _texto_pagina(sessao)
        hrefs_norm = {normalizar_url(h) for h in _coletar_hrefs(sessao) if h}
        ev = evidencia_pagina(texto, hrefs_norm, url, texto_antes)
        if ev:
            return ev
        if time.monotonic() >= fim:
            break
        SLEEP(0.5)
    raise _erro_whop("sem evidência na página Whop após enviar (link listado / 'Clipe enviado' / "
                     "'In review'); confira manual se o clipe entrou antes de repetir "
                     f"(done_antes={done_antes}, hrefs={len(hrefs_norm)}, trecho_final={texto[-160:]!r})",
                     "submit_sem_confirmacao")


def _notificar_resultado(on_result, resultado) -> None:
    """Callback por plataforma (ex.: ledger imediato no postsend): falha dele nunca aborta o envio."""
    if on_result is None:
        return
    try:
        on_result(resultado)
    except Exception:
        pass


def submeter_whop(campaign_id: str, itens, *, destino=None, perfil: Path | None = None, headless: bool = False,
                  ledger_norm=frozenset(), timeout_s: float = 60.0, cdp_url: str = "",
                  sessao_factory=None, verify_timeout_s: float | None = None, on_result=None) -> dict:
    """Fluxo real Whop: página da campanha -> login? -> dedupe -> DOM por link -> evidência.

    Levanta LoginNecessario sem tentar preencher/enviar se deslogado. Resultados espelham o
    formato do crsubmit (`plataforma/url/acao/ok/http/submission_id/erro`; aqui http=0 e
    submission_id="" porque o DOM não expõe status — a prova é `evidencia`).
    """
    pagina = _pagina_de(destino, campaign_id)
    norm = _normalizar_itens_whop(itens)
    if sessao_factory is None:
        if perfil is None:
            perfil = perfil_padrao()
        sessao_factory = lambda: _sessao_padrao(Path(perfil), headless=headless, cdp_url=cdp_url)
    with sessao_factory() as s:
        s.navegar(pagina)
        if eh_login_whop(_href(s)):
            _login_necessario(s, cdp_url=cdp_url)
        servidor = _urls_na_pagina(s) | _descobrir_urls_api(s)
        plano = planejar_whop(norm, campaign_id, pagina, servidor_norm=servidor, ledger_norm=ledger_norm)
        resultados = []
        for item in plano:
            r = {"plataforma": item["plataforma"], "url": item["url"], "acao": item["acao"],
                 "ok": item["acao"] == "pular", "http": 0, "submission_id": "",
                 "erro": item.get("motivo", ""), "evidencia": "", "pagina": pagina}
            if item["acao"] == "pular":
                resultados.append(r)
                _notificar_resultado(on_result, r)
                continue
            try:
                # estado limpo por link: re-navega p/ não reaproveitar diálogo/marcador de envio anterior
                s.navegar(pagina)
                if eh_login_whop(_href(s)):
                    _login_necessario(s, cdp_url=cdp_url)
                ev = _submeter_um(s, item, timeout_s=timeout_s, verify_timeout_s=verify_timeout_s)
                r.update(ok=True, erro="", evidencia=ev)
            except LoginNecessario:
                raise
            except Exception as e:  # um link falhar não impede os outros
                r.update(erro=str(e)[:300], codigo=str(getattr(e, "codigo", "") or ""))
            resultados.append(r)
            _notificar_resultado(on_result, r)
    return {"plano": plano, "resultados": resultados, "servidor_ja_cadastrados": len(servidor),
            "destino": {"tipo": "whop", "campaign_id": campaign_id, "url_campanha": pagina,
                        "origem": urllib.parse.urlsplit(pagina).scheme + "://" + urllib.parse.urlsplit(pagina).netloc
                        if urllib.parse.urlsplit(pagina).netloc else ORIGEM}}


def _sessao_padrao(perfil: Path, *, headless: bool = False, cdp_url: str = ""):
    # default = origem Edge pessoal/browse (auto: cdp_url explícita -> cdp; browse conectado -> extension; senão profile legado)
    factory, _modo = criar_sessao_factory(browser="auto",
                                          perfil=perfil, headless=headless, cdp_url=cdp_url)
    return factory()


def garantir_login_whop(campaign_id: str, *, destino=None, perfil: Path | None = None, timeout_s: float = 180.0,
                        cdp_url: str = "", sessao_factory=None) -> bool:
    """Login ÚNICO manual no Whop: abre a página da campanha e espera sair do redirect de login."""
    pagina = _pagina_de(destino, campaign_id)
    if sessao_factory is None:
        if perfil is None:
            perfil = perfil_padrao()
        sessao_factory = lambda: _sessao_padrao(Path(perfil), headless=False, cdp_url=cdp_url)
    with sessao_factory() as s:
        s.navegar(pagina)
        fim = time.monotonic() + float(timeout_s or 0)
        while True:
            if not eh_login_whop(_href(s)):
                return True
            if time.monotonic() >= fim:
                return False
            SLEEP(5)


# Aliases compatíveis com o contrato do crsubmit.
submeter = submeter_whop
garantir_login = garantir_login_whop

__all__ = [
    "ORIGEM", "CAMPANHA_PATH", "CONFIRMACOES", "SLEEP",
    "LoginNecessario", "WhopSubmitError",
    "url_campanha_whop", "planejar_whop", "eh_login_whop", "mensagem_login_whop",
    "evidencia_pagina", "submeter_whop", "garantir_login_whop", "submeter", "garantir_login",
]
