"""Submit de UM link público no Content Rewards (rodada guillaume, P1).

Fluxo manual substituído por uma chamada: abre a página da campanha pelo
``external_id``, clica "Enviar clipe", cola o link, aceita os requisitos,
envia e só confirma com "Clipe enviado" visível no DOM.

A porta `BrowserProvider` (ports.py) é só de leitura; a interação usa o
seam de avaliação JS que os dois adaptadores live já expõem
(`evaluate` público quando existir, senão `_avaliar` do Playwright/Edge CDP).
Provider sem nenhum dos dois = erro nomeado, nunca clique fingido.

Bloqueios nomeados (texto visível da página): janela de 30 min estourada
(`submit_janela_expirada`) e conta/app barrado (`submit_conta_barrada`).
Upload direto no TikTok segue MANUAL (app do Postiz não aprovado) — este
módulo só submete link já público, nunca publica nada.
"""
from __future__ import annotations

import json

from .sources.discover import DEFAULT_BASE_URL, canonical_campaign_url

CONFIRMACAO = "Clipe enviado"

# Semântica de bloqueio (não basta mencionar "30 min" — a página instrui isso).
_MARCAS_JANELA = (
    "janela expirada", "prazo expirado", "submission window closed",
    "window expired", "too late to submit", "envio encerrado",
)
_MARCAS_CONTA = (
    "app not approved", "not approved for public posting",
    "conta barrada", "conta bloqueada", "conta suspensa",
    "account blocked", "account suspended", "não aprovado", "nao aprovado",
)

_JS_ABRIR = """/*clippia-submit:abrir*/ (() => {
  const els = [...document.querySelectorAll('button, a, [role="button"]')];
  const alvo = els.find(e => /enviar clipe|submit clip|enviar v[ií]deo|submit video/i
    .test((e.innerText || '').trim()));
  if (!alvo) return false;
  alvo.click(); return true;
})()"""

_JS_LINK = """/*clippia-submit:link*/ (() => {
  const valor = %s;
  const inp = document.querySelector('input[type="url"]')
    || document.querySelector('input[placeholder*="link" i]')
    || document.querySelector('input[name*="url" i]')
    || document.querySelector('input[type="text"]');
  if (!inp) return false;
  const setter = Object.getOwnPropertyDescriptor(
    window.HTMLInputElement.prototype, 'value').set;
  setter.call(inp, valor);
  inp.dispatchEvent(new Event('input', {bubbles: true}));
  inp.dispatchEvent(new Event('change', {bubbles: true}));
  return inp.value === valor;
})()"""

_JS_REQUISITOS = """/*clippia-submit:requisitos*/ (() => {
  const boxes = [...document.querySelectorAll('input[type="checkbox"]')]
    .filter(b => !b.disabled && !b.checked);
  if (!boxes.length) return 'sem-checkbox';
  boxes.forEach(b => b.click());
  return boxes.every(b => b.checked) ? 'ok' : 'parcial';
})()"""

_JS_ENVIAR = """/*clippia-submit:enviar*/ (() => {
  const els = [...document.querySelectorAll('button, [role="button"]')]
    .filter(e => !e.disabled
      && /^(enviar|submit)( clipe| v[ií]deo)?$/i.test((e.innerText || '').trim()));
  if (!els.length) return false;
  els[els.length - 1].click(); return true;
})()"""


class SubmitError(RuntimeError):
    """Falha nomeada do submit; ``code`` é estável p/ CLI/teste."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


def erro_de_bloqueio(texto: str) -> str | None:
    """Código de bloqueio pelo texto visível da página, ou None."""
    baixo = (texto or "").lower()
    if any(m in baixo for m in _MARCAS_JANELA):
        return "submit_janela_expirada"
    if any(m in baixo for m in _MARCAS_CONTA):
        return "submit_conta_barrada"
    return None


def _avaliador(provider):
    """JS avaliável do provider live (evaluate público ou _avaliar dos adaptadores)."""
    fn = getattr(provider, "evaluate", None) or getattr(provider, "_avaliar", None)
    if fn is None or not callable(fn):
        raise SubmitError(
            "submit_sem_interacao",
            "provider sem evaluate/_avaliar: submit exige provider live "
            "(Playwright/Edge) p/ clicar e colar; nada foi enviado")
    return fn


def _bloqueio_ou_erro(texto: str) -> None:
    codigo = erro_de_bloqueio(texto)
    if codigo == "submit_janela_expirada":
        raise SubmitError(codigo,
                          "página indica a janela de submissão (30 min pós-postagem) "
                          "estourada; submeta manual pelo caminho \"Colar link\"")
    if codigo == "submit_conta_barrada":
        raise SubmitError(codigo,
                          "página indica conta/app barrado ou não aprovado p/ este envio; "
                          "verifique a conta logada no perfil do browser")


def run_submit(provider, external_id: str, url_post: str, *,
               base_url: str = DEFAULT_BASE_URL, timeout_ms: int = 30_000) -> dict:
    """Submete `url_post` (link público) na campanha `external_id` via provider.

    Sequência: navegar -> checar bloqueio -> "Enviar clipe" -> colar link ->
    aceitar requisitos -> enviar -> confirmar "Clipe enviado" no DOM.
    Qualquer passo que não aconteça vira `SubmitError` nomeado — sucesso sem
    confirmação visível nunca é devolvido.
    """
    avaliar = _avaliador(provider)
    pagina = canonical_campaign_url(external_id, base_url)
    provider.navigate(pagina, timeout_ms=timeout_ms)
    _bloqueio_ou_erro(provider.inner_text())
    if not avaliar(_JS_ABRIR):
        raise SubmitError("submit_botao_nao_encontrado",
                          "botão \"Enviar clipe\" não achado na página da campanha "
                          "(sessão caiu ou layout mudou); nada foi enviado")
    if not avaliar(_JS_LINK % json.dumps(url_post)):
        raise SubmitError("submit_campo_link_nao_encontrado",
                          "campo do link do post não achado após abrir \"Enviar clipe\"; "
                          "nada foi enviado")
    requisitos = avaliar(_JS_REQUISITOS)
    _bloqueio_ou_erro(provider.inner_text())
    if not avaliar(_JS_ENVIAR):
        raise SubmitError("submit_botao_enviar_nao_encontrado",
                          "botão de confirmação do envio não achado; nada foi enviado")
    try:
        provider.wait_for_text(CONFIRMACAO, timeout_ms=timeout_ms)
    except TimeoutError as exc:
        _bloqueio_ou_erro(provider.inner_text())
        raise SubmitError("submit_sem_confirmacao",
                          f"\"{CONFIRMACAO}\" não apareceu após enviar; "
                          "confira manual se o clipe entrou antes de repetir") from exc
    return {
        "status": "enviado",
        "external_id": external_id,
        "url": url_post,
        "pagina": pagina,
        "confirmacao": CONFIRMACAO,
        "requisitos": requisitos,
    }
