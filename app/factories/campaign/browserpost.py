"""Postagem automática pelo navegador real (método 2, independente do Postiz).

Origem o Edge do usuário via extensão browse (Bridge/relay, CLI ``browse``):
perfil pessoal ou o perfil do grupo (`origem`/`conta_esperada` do workspace Postiz;
browser browse explícito via `browser_id`/`tiktok_browser`/`tiktok_browsers` do
settings quando o grupo declara um — NUNCA fallback silencioso p/ o browser
padrão: browser configurado ausente/desconectado ou aba em outro browser é
erro `browser_errado` antes de qualquer upload);
abre aba nova em grupo próprio, age só nela e fecha só ela.
Nenhum cookie/segredo é lido ou impresso; login/2FA é do usuário no navegador.

TikTok (driver completo, fluxo validado em `referencias/tiktok.md`): aba no
grupo ``tiktok-<clip>`` em ``tiktokstudio/upload``; snapshot/upload do MP4
(cópia em Temp; >50MB vira cópia reencodada <50MB, original intacto, SHA256
da cópia = a enviada); card "Enviado"; Descrição = ``legenda_curta`` (fill +
innerText exato + Escape); capa via "Editar capa" (thumb externa indicada e
existente, senão "Frame preview" num frame bom — limitação registrada);
Configurações Agora/Todos/som original/verificações; Publicar (+ modal
"Publicar agora" quando aparece); redirect p/ Studio/content + linha no topo;
URL pública ``@conta/video/<id>`` e estado pós-publicação ("Somente eu"/sob
análise x "Todos") + comentário fixo como pendente nomeado (nunca falha o post).
Anti-duplicata antes do upload: busca ("Pesquise a descrição") no Studio por
fragmento da caption; sem campo de busca, varre a lista de Publicações.

Verificações (decisão 2026-12-27, caso C16): a "verificação de conteúdo simples"
pode ficar "em andamento" por ~10min e NÃO liberou mesmo assim — publicar foi
validado (vídeo entra "sob análise/Somente eu"). Logo o gate NÃO bloqueia por
conteúdo simples pendente: espera só o teto ``config_timeout_s`` (graça p/ os
sinais limparem) e publica registrando ``verificacoes.conteudo_pendente``;
só direitos autorais pendente ao fim da graça bloqueia
(``verificacao_pendente`` nomeado, nada publicado).

X (driver completo, fluxo validado em sonda 2026-12-28): aba no grupo
``x-<clip>`` em ``x.com/compose/post`` (modal Create post); login/conta travados
no browser declarado (`x_browsers` do settings, ex.: double-coverage logado
no @maildoublecov; link de perfil ``/<handle>`` é o dono da sessão); rascunho
prévio no composer é DESCARTADO (Close -> "Save post?" -> Discard) antes de
qualquer upload; upload do MP4 pelo botão "Add media" (input file aceita
.mp4/.mov); texto no textarea ``What's happening?`` (fill + readback exato;
a caixa inline da home é fantasma escondida no DOM — o alvo é o do modal);
"Post" do modal só quando o upload termina (vídeo no dialog + botão
habilitado); URL pública ``x.com/<handle>/status/<id>`` confirmada por
polling (compara o id novo contra o snapshot pré-post).

Instagram (driver completo, fluxo validado manualmente no C03 em 2026-12-29):
aba no grupo ``instagram-<clip>`` no feed logado; conta travada no browser
declarado (link "Foto do perfil de <user>" da home); anti-duplicata varrendo os
Reels do perfil pelo fragmento da legenda; "Criar novo" -> "Postar" -> upload
da cópia em Temp ("Selecionar do computador") -> Avançar (Cortar) -> Avançar
(Editar) -> legenda (fill + readback exato) -> "Compartilhar" -> URL viva
``/reel/<id>/`` confirmada contra o snapshot pré-post de Reels do perfil.
``instagram_browser=True`` declara o browser-first (grupo kazlic); sem a flag,
o Postiz segue primeiro.

YouTube (driver completo, fluxo validado manualmente no C03 em 2026-12-29):
aba no grupo ``youtube-<clip>`` no Studio do canal declarado; conta travada por
id de canal UC.../handle (URL do Studio) no browser declarado; anti-duplicata
varrendo os títulos da lista de conteúdo (aba Shorts) pelo fragmento do título;
"Enviar vídeos" -> upload da cópia em Temp ("Selecionar arquivos") -> detalhes
(título = ``legenda_curta`` sem a descrição, descrição = legenda completa;
fill + readback exato dos dois) -> "Não é conteúdo para crianças" -> Verificações
("Verificações concluídas" antes de publicar) -> Visibilidade "Público" ->
"Publicar" -> "Vídeo publicado" -> URL viva ``/shorts/<id>`` confirmada contra o
snapshot pré-upload de ids da lista. ``youtube_browser=True`` declara o
browser-first (grupo kazlic via `posting_profiles`); sem a flag, o Postiz segue
primeiro e o driver é o fallback 1x em falha clara.

Facebook (driver completo, fluxo validado em sonda 2026-12-29): aba no grupo
``facebook-<clip>`` na home logada; conta travada pelo nome de exibição lido no
chrome logado (``aria-label`` do menu da conta / ``<title>``; vazio ou divergente
= ``conta_errada`` fail-closed); anti-duplicata pelo índice da campanha
(estado primeiro) + snapshot de posts/reels ``/reel/<id>/`` da home pelo
fragmento da legenda; "Photo/video" -> upload da cópia em Temp pelo
``input[type=file]`` -> editor com legenda (fill + readback exato) -> "Post" ->
URL viva ``/reel/<id>/`` (ou ``/watch/?v=<id>``) nova contra o snapshot.
``facebook_browser=True`` declara o browser-first (grupo/campanha com
``facebook_browsers``/``posting_profiles``); sem a flag, o Postiz segue primeiro
e o driver é o fallback 1x em falha clara.

Erros nomeados: ``login_necessario``, ``upload_nao_confirmado``,
``caption_divergente``, ``verificacao_pendente``, ``publicacao_sem_evidencia``,
``duplicado_encontrado``, ``conta_errada``, ``browser_errado``. Testabilidade: sessão/fake injetável de snapshot/
upload/fill/click/press/avaliar (sem navegador real nos testes).
"""
from __future__ import annotations

import concurrent.futures
import hashlib
import threading
import json
import re
import shutil
import subprocess
import tempfile
import time
import urllib.parse as urllib_parse
from pathlib import Path

from factories.campaign.crsubmit import BrowseSessao

SLEEP = time.sleep
RUN_FFMPEG = subprocess.run
ORIGEM = "Edge pessoal via extensão browse"
TIKTOK_UPLOAD_URL = "https://www.tiktok.com/tiktokstudio/upload"
TIKTOK_CONTENT_URL = "https://www.tiktok.com/tiktokstudio/content"
X_COMPOSE_URL = "https://x.com/compose/post"
X_STATUS_RE = re.compile(r"https://x\.com/([A-Za-z0-9_]{1,15})/status/(\d+)")
YOUTUBE_STUDIO_URL = "https://studio.youtube.com/"
FACEBOOK_HOME_URL = "https://www.facebook.com/"
FACEBOOK_REEL_RE = re.compile(r"https://(?:www\.)?facebook\.com/reel/(\d+)/?")
FACEBOOK_WATCH_RE = re.compile(r"https://(?:www\.)?facebook\.com/watch/\?[^#]*\bv=(\d+)")
YOUTUBE_SHORTS_RE = re.compile(r"https://(?:www\.)?youtube\.com/shorts/([\w-]+)/?")
YOUTUBE_WATCH_RE = re.compile(r"https://(?:www\.)?youtube\.com/watch\?[^#]*\bv=([\w-]+)")
LIMITE_COPIA_BYTES = 50 * 1024 * 1024
PLATAFORMAS_FALLBACK = ("youtube", "instagram", "facebook")
_URL_PUBLICA_RE = re.compile(r"https://www\.tiktok\.com/@[\w.]+\/video/\d+")

_JS_LOGIN = """/*clippia-tiktok-post:login*/ (() => {
  const h = location.href || '';
  const loginPage = /\\/login|signin/i.test(h) || !!document.querySelector('input[type="password"]');
  return {login: loginPage, href: h};
})()"""

_JS_DUP = """/*clippia-tiktok-post:dup*/ (() => {
  const f = %s;
  return [...document.querySelectorAll('a[href]')]
    .map(a => ({href: a.href, text: (a.innerText || '').trim()}))
    .filter(x => x.text.includes(f) || x.href.includes(f)).slice(0, 5);
})()"""

_JS_ENVIADO = """/*clippia-tiktok-post:enviado*/ (() => {
  const t = document.body?.innerText || '';
  return /Enviado|Uploaded/.test(t);
})()"""

_JS_LER_DESCRICAO = """/*clippia-tiktok-post:ler-descricao*/ (() => {
  const eds = [...document.querySelectorAll('[contenteditable="true"]')];
  if (!eds.length) return '';
  return eds.map(e => e.innerText || '').sort((a, b) => b.length - a.length)[0] || '';
})()"""

_JS_CAPA_OK = """/*clippia-tiktok-post:capa-ok*/ (() => {
  const t = document.body?.innerText || '';
  return /Capa|Cover/.test(t);
})()"""

_JS_FRAME = """/*clippia-tiktok-post:frame*/ (() => {
  const dlg = document.querySelector('[role="dialog"]') || document;
  const frames = [...dlg.querySelectorAll('img, [role="button"]')]
    .filter(e => e.offsetParent !== null);
  const alvo = frames[1] || frames[0];
  if (!alvo) return -1;
  alvo.click();
  return frames.indexOf(alvo);
})()"""

# Status por verificação: rótulo <80 chars -> sobe ancestrais procurando o texto
# de status da MESMA linha (pendente x "Nenhum problema"), p/ separar direitos
# autorais (bloqueante) de conteúdo simples (não bloqueante; ver docstring).
_JS_STATUS_VERIF = """
  const statusDe = (re) => {
    const rot = [...document.querySelectorAll('span, div, label, p')]
      .find(e => { const t = (e.innerText || '').trim(); return t && t.length < 80 && re.test(t); });
    if (!rot) return '';
    let el = rot;
    for (let i = 0; i < 5 && el; i++) {
      const t = el.innerText || '';
      if (/em andamento|checking|in progress|nenhum problema|no issues/i.test(t)) return t;
      el = el.parentElement;
    }
    return '';
  };
  const sd = statusDe(/direitos autorais|copyright/i);
  const sc = statusDe(/conteúdo simples|simple content|content check/i);
  const pend = (s) => /em andamento|checking|in progress/i.test(s);
  const ok = (s) => /nenhum problema|no issues/i.test(s);
"""

_JS_CONFIG = """/*clippia-tiktok-post:config*/ (() => {
  const t = document.body?.innerText || '';
""" + _JS_STATUS_VERIF + """  return {
    agora: /Agora|Post now/i.test(t),
    todos: /Todos|Everyone/i.test(t),
    som_original: /Som original|Original sound/i.test(t),
    direitos_pendente: pend(sd), direitos_ok: ok(sd),
    conteudo_pendente: pend(sc), conteudo_ok: ok(sc),
    verificacao_pendente: pend(sd) || pend(sc),
    verificacoes_ok: ok(sd) && ok(sc),
  };
})()"""

_JS_GARANTIR_CONFIG = """/*clippia-tiktok-post:config-garantir*/ (() => {
  const clica = (re) => {
    const el = [...document.querySelectorAll('button, [role="radio"], label, [role="option"]')]
      .find(e => re.test(((e.innerText || '') + ' ' + (e.getAttribute('aria-label') || '')).trim()));
    if (el) el.click();
    return !!el;
  };
  clica(/^(Agora|Post now)$/i);
  clica(/^(Todos|Everyone)$/i);
  const t = document.body?.innerText || '';
""" + _JS_STATUS_VERIF + """  return {
    agora: /Agora|Post now/i.test(t),
    todos: /Todos|Everyone/i.test(t),
    som_original: /Som original|Original sound/i.test(t),
    direitos_pendente: pend(sd), direitos_ok: ok(sd),
    conteudo_pendente: pend(sc), conteudo_ok: ok(sc),
    verificacao_pendente: pend(sd) || pend(sc),
    verificacoes_ok: ok(sd) && ok(sc),
  };
})()"""

# Modal de confirmação pós-"Publicar" ("Publicar agora"); clicar Publicar não
# basta quando ele aparece (caso C16). Só botão (radio "Post now" é config).
_JS_MODAL_PUBLICAR = """/*clippia-tiktok-post:modal-publicar*/ (() => {
  const botoes = [...document.querySelectorAll('button, [role="button"]')]
    .filter(e => e.offsetParent !== null);
  if (botoes.some(e => /^(Publicar agora|Post now)$/i.test(((e.innerText || '') + ' ' + (e.getAttribute('aria-label') || '')).trim()))) return true;
  const dlg = document.querySelector('[role="dialog"]');
  return !!dlg && /publicar agora|post now/i.test(dlg.innerText || '');
})()"""

# Estado pós-publicação da linha do post (sob análise/Somente eu x Todos).
_JS_ESTADO_POS = """/*clippia-tiktok-post:estado-pos*/ (() => {
  const f = %s;
  const a = [...document.querySelectorAll('a[href]')]
    .find(x => (x.href || '').includes(f) || (x.innerText || '').includes(f));
  let txt = '';
  if (a) {
    let el = a;
    for (let i = 0; i < 6 && el; i++) {
      el = el.parentElement;
      if (el && (el.innerText || '').length > 10) { txt = el.innerText; break; }
    }
  }
  if (!txt) txt = document.body?.innerText || '';
  return {
    sob_analise: /sob análise|sob analise|under review|being reviewed|content under review/i.test(txt),
    somente_eu: /somente eu|only me/i.test(txt),
    todos: /\\bTodos\\b|everyone/i.test(txt),
    texto: txt.slice(0, 300),
  };
})()"""

_JS_CONTA = """/*clippia-tiktok-post:conta*/ (() => {
  const links = [...document.querySelectorAll('a[href]')].map(a => a.href || '');
  // 1ª passada: link-raiz de perfil (/ @user /) — é o dono da sessão, não um @ qualquer do feed.
  const perfil = links.map(h => h.match(/tiktok\\.com\\/@([\\w.]+)\\/?(?:[?#].*)?$/) || h.match(/^\\/@([\\w.]+)\\/?(?:[?#].*)?$/)).find(Boolean);
  if (perfil) return perfil[1];
  // 2ª passada: qualquer @ fora de link de vídeo.
  for (const h of links) {
    const m = h.match(/@([\\w.]+)/);
    if (m && !/\\/video\\//.test(h)) return m[1];
  }
  // 3ª passada (diagnose C16 2026-12-27): nas páginas do Studio (content/upload)
  // os ÚNICOS links com @ são os vídeos do PRÓPRIO canal (/ @user /video/<id>) —
  // sem esta passada a trava lia vazio e bloqueava até a conta certa. Vale SÓ
  // quando todos os @ da página apontam p/ a MESMA conta (dono da sessão);
  // feed misto/ambíguo segue vazio = fail-closed no Python.
  const donos = new Set();
  for (const h of links) {
    const m = h.match(/tiktok\\.com\\/@([\\w.]+)\\/video\\//) || h.match(/^\\/@([\\w.]+)\\/video\\//);
    if (m) donos.add(m[1].toLowerCase());
  }
  if (donos.size === 1) return [...donos][0];
  return '';
})()"""

_JS_URL_PUBLICA = """/*clippia-tiktok-post:url-publica*/ (() => {
  const f = %s;
  const hits = [...document.querySelectorAll('a[href]')]
    .map(a => a.href)
    .filter(h => /@[^/]+\\/video\\/\\d+/.test(h));
  return hits.find(h => h.includes(f)) || hits[0] || '';
})()"""


class BrowserPostError(RuntimeError):
    codigo = "browser_post_falhou"


class LoginNecessarioTikTok(BrowserPostError):
    codigo = "login_necessario"


def _erro(mensagem: str, codigo: str) -> BrowserPostError:
    exc = BrowserPostError(mensagem)
    exc.codigo = codigo
    return exc


def mensagem_login_tiktok() -> str:
    return ("login_necessario: sessão não logada no TikTok (TikTok Studio) no Edge pessoal "
            "via extensão browse, no browser configurado do grupo (se houver "
            "`tiktok_browser`/`tiktok_browsers` no settings); faça login no TikTok nesse "
            "browser e rode a postagem de novo (nada foi enviado; sem fallback p/ outro browser)")


class BrowserFallbackNaoImplementado(BrowserPostError):
    codigo = "browser_fallback_nao_implementado"

    def __init__(self, plataforma: str):
        self.plataforma = str(plataforma or "")
        super().__init__(
            f"browser_fallback_nao_implementado:{self.plataforma}: driver browser para "
            f"{self.plataforma or '?'} ainda não implementado; o fallback por navegador "
            "não posta nada nesta plataforma (Postiz é o caminho; confira o erro do Postiz)")


# ---------------------------------------------------------------- JS do X
_JS_X_LOGIN = """/*clippia-x-post:x-login*/ (() => {
  const h = location.href || '';
  const loginPage = /\\/i\\/flow\\/login|\\/login|signin/i.test(h)
    || !!document.querySelector('input[type="password"]');
  return {login: loginPage, href: h};
})()"""

# Dono da sessão (validado na sonda 2026-12-28): a sidebar tem o link de perfil
# do DONO com texto "Profile" no item de navegação (href=/<handle>); todos os
# outros handles-raiz são do FEED (/elonmusk, /CNN...) — ler "qualquer raiz"
# devolve ambíguo e bloqueia a conta certa. Ordem: 1) link <a> com texto
# "Profile" (item de nav); 2) @handle no AccountSwitcher (data-testid conhecido
# pode mudar; se não existir, ignora); 3) vazio = fail-closed no Python.
# Se houver DOIS links "Profile" com handles diferentes, devolve o 1º mas o
# Python confere contra a esperada — divergente bloqueia (conta_errada).
_JS_X_CONTA = """/*clippia-x-post:x-conta*/ (() => {
  const perfil = [...document.querySelectorAll('a[href]')]
    .find(a => /^profile$/i.test((a.innerText || '').trim()));
  if (perfil) {
    const h = (perfil.getAttribute('href') || perfil.href || '').replace(/^\\//, '').split(/[/?#]/)[0];
    if (/^[A-Za-z0-9_]{1,15}$/.test(h)) return h.toLowerCase();
  }
  const menu = document.querySelector('[data-testid="SideNav_AccountSwitcher_Button"]');
  if (menu) {
    const t = [...menu.querySelectorAll('span, div')].map(s => (s.innerText || '').trim())
      .find(s => /^@[A-Za-z0-9_]+$/.test(s));
    if (t) return t.slice(1).toLowerCase();
  }
  return '';
})()"""

# Texto atual do composer do modal (textarea visível do dialog; o foca-vazio da
# home é textarea "What's happening?" mas FORA do dialog).
_JS_X_LER_TEXTO = """/*clippia-x-post:x-ler-texto*/ (() => {
  const dlg = document.querySelector('[role="dialog"]') || document;
  const tas = [...dlg.querySelectorAll('textarea')]
    .filter(t => t.offsetParent !== null && (t.getAttribute('aria-label') || '') === "What's happening?");
  if (!tas.length) return '';
  return tas[tas.length - 1].value || '';
})()"""

# Upload pronto: vídeo visível no dialog (o <video> só aparece após o upload) ou,
# em mídias estáticas, sufixo de preview. Falha = nunca_postou.
_JS_X_MEDIA_PRONTA = """/*clippia-x-post:x-media-pronta*/ (() => {
  const dlg = document.querySelector('[role="dialog"]') || document;
  return !!dlg.querySelector('video');
})()"""

# Botão Post do MODAL habilitado (o da home inline fica disabled no DOM).
_JS_X_POST_PRONTO = """/*clippia-x-post:x-post-pronto*/ (() => {
  const dlg = document.querySelector('[role="dialog"]') || document;
  const b = [...dlg.querySelectorAll('button')].find(x => /^Post$/i.test((x.innerText || '').trim()));
  return !!(b && !b.disabled);
})()"""

# Composer fechou = post saiu (o modal some e volta p/ o feed). Sem isso, o
# polling de URL lia item novo do FEED como evidência (C016: /NickHarrisFWST/...).
_JS_X_COMPOSE_FECHADO = """/*clippia-x-post:x-compose-fechado*/ (() => {
  const dlg = document.querySelector('[role="dialog"]');
  if (!dlg) return true;
  const txt = dlg.innerText || '';
  return !/create post/i.test(txt);
})()"""

# IDs de status já existentes na página ANTES do post (snapshot p/ o diff pós-post).
_JS_X_IDS_ANTERIORES = """/*clippia-x-post:x-ids-antes*/ (() => {
  const ids = [...document.querySelectorAll('a[href]')].map(a => a.href || '')
    .filter(h => /x\\.com\\/[A-Za-z0-9_]{1,15}\\/status\\/\\d+/.test(h));
  return [...new Set(ids.map(h => { const m = h.match(/status\\/(\\d+)/); return m ? m[1] : ''; }).filter(Boolean))].slice(0, 50);
})()"""

# URL pública nova: status FORA do snapshot anterior E do handle esperado.
# Sem o handle, qualquer item novo do feed (ex.: /NickHarrisFWST/status/...)
# passava como "evidência" e registrava sucesso sem post nosso (C016 2026-12-28).
_JS_X_URL_PUBLICA = """/*clippia-x-post:x-url-publica*/ (() => {
  const antes = new Set(%s);
  const handle = %s;
  const hrefs = [...document.querySelectorAll('a[href]')].map(a => a.href || '')
    .filter(h => /x\\.com\\/[A-Za-z0-9_]{1,15}\\/status\\/\\d+/.test(h));
  for (const h of hrefs) {
    const m = h.match(/x\\.com\\/([A-Za-z0-9_]{1,15})\\/status\\/(\\d+)/);
    if (!m || antes.has(m[2])) continue;
    if (handle && m[1].toLowerCase() !== handle) continue;
    return h;
  }
  return '';
})()"""

# Anti-duplicata: busca do X por fragmento da legenda (search/top). DOM leve.
_JS_X_DUP = """/*clippia-x-post:x-dup*/ (() => {
  const f = %s;
  const arts = [...document.querySelectorAll('article')];
  return arts.map(a => ({href: (a.querySelector('a[href*="/status/"]') || {}).href || '', text: (a.innerText || '').slice(0, 200)}))
    .filter(x => x.text.includes(f)).slice(0, 3);
})()"""


# ---------------------------------------------------------------- sessão Bridge
class BrowseBridgeSessao(BrowseSessao):
    """BrowseSessao + snapshot/upload/fill/click/press via CLI ``browse``.

    Mesma aba/grupo do contrato: abre aba nova no grupo e fecha só ela.
    Flags seguem o ``browse <tool> --help`` (upload/snapshot/fill/click/press).
    """

    def __init__(self, grupo: str = "agent-contentrewards", browse_cmd=None, timeout_s: float = 60.0,
                 run=None, browser_id: str = ""):
        # browser_id declarado (id/nome do `browse status`): o pai confere o
        # browser conectado e abre a aba com `--browser` — sem ele, o padrão do browse.
        from factories.campaign.crsubmit import BROWSE_CMD
        super().__init__(grupo=grupo, browse_cmd=browse_cmd or BROWSE_CMD,
                         timeout_s=timeout_s, run=run, browser_id=browser_id)

    def _tab_id(self) -> str:
        if self._tab is None:
            raise BrowserPostError("browse (extensão): aba não está aberta")
        return str(self._tab)

    def snapshot(self, find: str = "", timeout: float = 30.0):
        args = ["snapshot", "--tab", self._tab_id(), "--maxItems", "200", "--timeout", str(int(timeout * 1000))]
        if find:
            args += ["--find", str(find)]
        return self._chamar(*args, timeout=timeout)

    def upload(self, ref: str | None = None, selector: str | None = None, path: str = "", timeout_ms: int = 120_000):
        if not path:
            raise BrowserPostError("upload browser sem arquivo")
        args = ["upload", "--tab", self._tab_id(), "--files", json.dumps([str(path)]),
                "--timeout", str(int(timeout_ms))]
        if ref:
            args += ["--ref", str(ref)]
        elif selector:
            args += ["--selector", str(selector)]
        return self._chamar(*args, timeout=max(30.0, timeout_ms / 1000.0 + 10))

    def fill(self, ref: str | None = None, selector: str | None = None, value: str = "", force: bool = False):
        args = ["fill", "--tab", self._tab_id(), "--value", str(value)]
        if ref:
            args += ["--ref", str(ref)]
        elif selector:
            args += ["--selector", str(selector)]
        if force:
            args += ["--force"]
        return self._chamar(*args, timeout=60)

    def click(self, ref: str | None = None, selector: str | None = None, force: bool = False):
        args = ["click", "--tab", self._tab_id()]
        if ref:
            args += ["--ref", str(ref)]
        elif selector:
            args += ["--selector", str(selector)]
        if force:
            args += ["--force"]
        try:
            return self._chamar(*args, timeout=60)
        except Exception as e:
            # Página de upload do TikTok Studio instala um handler de
            # beforeunload (rascunho não salvo): a extensão exige responder
            # o diálogo antes de qualquer clique — sem isso o Publicar morria
            # com "A beforeunload dialog is open" (C16, 2026-12-27). Aceitar
            # (o beforeunload da extensão é sempre aceito) e repetir o clique
            # UMA vez; qualquer outra falha segue como erro nomeado.
            if "beforeunload" not in str(e).lower():
                raise
            try:
                self._chamar("dialog", "--tab", self._tab_id(), "--action", "accept", timeout=15)
            except Exception:
                raise e
            return self._chamar(*args, timeout=60)

    def press(self, key: str = "Escape"):
        return self._chamar("press", "--tab", self._tab_id(), "--key", str(key), timeout=30)

    def type(self, ref: str | None = None, selector: str | None = None, text: str = ""):
        args = ["type", "--tab", self._tab_id(), "--text", str(text)]
        if ref:
            args += ["--ref", str(ref)]
        elif selector:
            args += ["--selector", str(selector)]
        return self._chamar(*args, timeout=60)


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for bloco in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloco)
    return h.hexdigest()


def _slug(texto: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "-", str(texto or "").strip().lower()).strip("-")
    return (s or "clip")[:60]


def _temp_dir(temp_root, slug: str) -> Path:
    base = Path(temp_root) if temp_root else Path(tempfile.gettempdir()) / "clippia-tiktok"
    d = base / _slug(slug)
    d.mkdir(parents=True, exist_ok=True)
    return d


def preparar_mp4(mp4, *, temp_root=None, ffmpeg_runner=None, limite_bytes: int = LIMITE_COPIA_BYTES,
                 sufixo_reencode: str = "tiktok49") -> dict:
    """Cópia em Temp do MP4 a enviar (o browse só aceita file roots em Temp).

    <= limite: cópia simples. > limite: reencode ffmpeg libx264 15M + áudio
    copy na cópia (original intacto). SHA256 devolvido é o da cópia enviada.
    """
    src = Path(mp4)
    if not src.is_file():
        raise _erro(f"mp4 ausente para postagem browser: {src}", "mp4_ausente")
    tamanho = src.stat().st_size
    dest_dir = _temp_dir(temp_root, src.stem)
    if tamanho <= limite_bytes:
        dst = dest_dir / src.name
        if dst.resolve() != src.resolve():
            shutil.copy2(src, dst)
        reencodado = False
    else:
        dst = dest_dir / (src.stem + "-" + (sufixo_reencode or "tiktok49") + ".mp4")
        run = ffmpeg_runner or RUN_FFMPEG
        ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
        cmd = [ffmpeg, "-y", "-i", str(src), "-c:v", "libx264", "-b:v", "15M",
               "-pix_fmt", "yuv420p", "-c:a", "copy", str(dst)]
        p = run(cmd, capture_output=True, text=True, timeout=1800)
        if getattr(p, "returncode", 1) != 0 or not dst.is_file() or dst.stat().st_size == 0:
            raise _erro("reencode do MP4 p/ <50MB falhou (ffmpeg libx264 15M + áudio copy); "
                        "original intacto, nada enviado", "reencode_falhou")
        if dst.stat().st_size > limite_bytes:
            raise _erro(f"cópia reencodada segue >50MB ({dst.stat().st_size} bytes); nada enviado",
                        "mp4_acima_do_limite")
        reencodado = True
    return {"path": dst, "sha256": _sha256(dst), "bytes": dst.stat().st_size,
            "reencodado": reencodado, "original": src, "original_bytes": tamanho}


def _preparar_thumb(thumb, temp_root=None) -> Path:
    src = Path(thumb)
    dst = _temp_dir(temp_root, src.stem) / src.name
    if dst.resolve() != src.resolve():
        shutil.copy2(src, dst)
    return dst


def _rotulo_da_linha(linha: str) -> str:
    """Rótulo acessível da linha do snapshot: texto entre aspas após o papel
    (`- button "Salvar rascunho" …` -> `Salvar rascunho`); "" se não houver."""
    m = re.search(r'\b(?:button|link|textbox|generic|heading|tab|radio|checkbox|combobox|menuitem|option)\s+"([^"]*)"', linha)
    return m.group(1).strip().lower() if m else ""


def _ref_por_rotulo(snapshot, rotulos) -> str:
    texto = snapshot if isinstance(snapshot, str) else json.dumps(snapshot, ensure_ascii=False)
    baixos = [str(r).lower() for r in rotulos]
    linhas = str(texto or "").splitlines()
    # 1º passe: rótulo EXATO — evita casar "Salvar rascunho" (botão oculto do
    # editor) quando o alvo é o "Salvar" do diálogo de capa; e, havendo DUAS
    # linhas com o mesmo rótulo exato (oculto + visível — o snapshot do editor
    # traz o "Publicar" duplicado), fica a ÚLTIMA: é a visível no fim do
    # snapshot (caso real C16 2026-12-27: "Ref ... (button Publicar) is hidden"
    # na 1ª; o "Salvar" do diálogo vem depois do "Salvar rascunho" oculto).
    exatos = []
    for linha in linhas:
        if _rotulo_da_linha(linha) in baixos:
            m = re.search(r"\[ref=([^\s\]]+)\]", linha) or re.search(r"ref=(\S+)", linha)
            if m:
                exatos.append(m.group(1).strip().strip('"'))
    if exatos:
        return exatos[-1]
    # 2º passe (legado): substring na linha inteira, na ordem do snapshot.
    for linha in linhas:
        if any(r in linha.lower() for r in baixos):
            m = re.search(r"\[ref=([^\s\]]+)\]", linha) or re.search(r"ref=(\S+)", linha)
            if m:
                return m.group(1).strip().strip('"')
    return ""


def _checar_login(sessao) -> None:
    try:
        href = str(sessao.href() or "")
    except Exception:
        href = ""
    if "/login" in href.lower() or "signin" in href.lower():
        raise LoginNecessarioTikTok(mensagem_login_tiktok())
    try:
        res = sessao.avaliar(_JS_LOGIN, timeout=15)
    except Exception:
        return
    if isinstance(res, dict) and res.get("login"):
        raise LoginNecessarioTikTok(mensagem_login_tiktok())


def _checar_conta(sessao, conta_esperada: str, *, tentativas: int = 6, dormir=None,
                  espera_s: float = 0.5) -> None:
    """Trava do workspace: a conta TikTok LOGADA tem que ser a do grupo (fail-closed).

    Username é lido da página (link de perfil/@ na UI; ver 3ª passada de `_JS_CONTA`),
    nunca de cookie/segredo. Página do Studio ainda carregando pode devolver vazio
    nas primeiras leituras (diagnose C16: conta só aparece ~2s após o navigate):
    vazio repete até `tentativas` vezes; conta LIDA diferente barra na hora e
    vazio ao fim das tentativas segue `conta_errada` (fail-closed)."""
    esperada = str(conta_esperada or "").strip().lstrip("@").lower()
    if not esperada:
        return
    dormir = dormir or SLEEP
    lida = ""
    for i in range(max(1, int(tentativas))):
        try:
            lida = str(sessao.avaliar(_JS_CONTA, timeout=15) or "").strip().lstrip("@").lower()
        except Exception:
            lida = ""
        if lida:
            break
        if i + 1 < max(1, int(tentativas)):
            dormir(max(0.01, float(espera_s or 0.5)))
    if lida != esperada:
        raise _erro(f"conta_errada: TikTok logado é @{lida or '?'} mas o workspace espera "
                    f"@{esperada}; nada enviado (troque o perfil logado no navegador)", "conta_errada")


def _clicar_por_rotulo(sessao, rotulos, *, selector_fallback: str = "") -> bool:
    ref = _ref_por_rotulo(sessao.snapshot(), rotulos)
    if ref:
        sessao.click(ref=ref)
        return True
    if selector_fallback:
        sessao.click(selector=selector_fallback)
        return True
    return False


def _esperar(sessao, js: str, *, timeout_s: float, poll_s: float, dormir, rotulo: str,
             checar_auth=None) -> object:
    fim = time.monotonic() + max(0.0, float(timeout_s or 0))
    checar = checar_auth or _checar_login
    while True:
        checar(sessao)
        val = sessao.avaliar(js, timeout=15)
        if val:
            return val
        if time.monotonic() >= fim:
            return val
        dormir(max(0.01, float(poll_s or 0.5)))


def _esperar_x(sessao, js: str, *, timeout_s: float, poll_s: float, dormir, rotulo: str,
               checar_auth=None) -> object:
    """Espera do X: mesmo laço, com a auth DO X (nunca a do TikTok)."""
    fim = time.monotonic() + max(0.0, float(timeout_s or 0))
    checar = checar_auth or _checar_login_x
    while True:
        checar(sessao)
        val = sessao.avaliar(js, timeout=15)
        if val:
            return val
        if time.monotonic() >= fim:
            return val
        dormir(max(0.01, float(poll_s or 0.5)))


# ---------------------------------------------------------------- driver TikTok
def publicar_tiktok(mp4, legenda_curta: str, *, thumb=None, sessao=None, sessao_factory=None,
                    grupo: str = "", clip_label: str = "", conta_esperada: str = "", origem: str = "",
                    comentario_fixo: str = "", browser_id: str = "",
                    upload_timeout_s: float = 180.0,
                    config_timeout_s: float = 60.0, verify_timeout_s: float = 120.0,
                    poll_s: float = 1.0, dormir=None, temp_root=None, ffmpeg_runner=None) -> dict:
    """Publica um MP4 no TikTok Studio via browse (Edge pessoal). Ver docstring do módulo."""
    legenda = str(legenda_curta or "")
    if not legenda.strip():
        raise _erro("caption vazia (legenda_curta do post.yaml) para o TikTok; nada enviado", "caption_vazia")
    dormir = dormir or SLEEP
    prep = preparar_mp4(mp4, temp_root=temp_root, ffmpeg_runner=ffmpeg_runner)
    thumb_path = None
    thumb_limitacao = ""
    if thumb:
        tp = Path(thumb)
        if tp.is_file():
            thumb_path = _preparar_thumb(tp, temp_root=temp_root)
        else:
            thumb_limitacao = f"thumb externa indicada ausente no disco ({tp}); capa por frame do vídeo"
    browser_id = str(browser_id or "").strip()
    if sessao is None and sessao_factory is None:
        g = grupo or f"tiktok-{_slug(clip_label or prep['original'].stem)}"
        sessao_factory = lambda: BrowseBridgeSessao(grupo=g, browser_id=browser_id)
    if sessao is not None:
        s = sessao
        # Sessão injetada com browser declarado divergente do pedido: fail-closed
        # (fake sem o atributo não é barrado — o caminho real via CLI sempre o tem).
        da_sessao = str(getattr(s, "browser_id", "") or "").strip()
        if browser_id and da_sessao and da_sessao.lower() != browser_id.lower():
            raise _erro(f"browser_errado: sessão aberta no browser {da_sessao!r}, não no "
                        f"configurado {browser_id!r}; nada enviado", "browser_errado")
    else:
        try:
            s = sessao_factory()
        except Exception as e:
            # A sessão browse nomeia `browser_errado` (configurado ausente/desconectado
            # ou aba em outro browser) ANTES de abrir a aba: traduz p/ o erro deste módulo.
            if str(getattr(e, "codigo", "") or "") == "browser_errado" or "browser_errado" in str(e):
                raise _erro(str(e)[:400], "browser_errado") from e
            raise
    fragmento = legenda.strip()[:40]
    with s:
        # --- anti-duplicata no Studio/content (antes de subir qualquer coisa) ---
        # tiktok.md §1.3: busca "Pesquise a descrição da publicação" de verdade
        # (só varrer a 1ª página da lista perdia duplicata antiga). Sem o campo
        # de busca na UI, cai p/ a varredura da lista (nomeado no resultado).
        s.navegar(TIKTOK_CONTENT_URL)
        _checar_login(s)
        _checar_conta(s, conta_esperada, dormir=dormir)
        anti_dup_metodo = "lista_studio_content"
        try:
            ref_busca = _ref_por_rotulo(s.snapshot(), (
                "Pesquise a descrição da publicação", "Pesquise a descrição",
                "Search the description of the publication", "Search description"))
            if ref_busca:
                s.fill(ref=ref_busca, value=fragmento)
                s.press("Enter")
                anti_dup_metodo = "busca_studio_content"
                dormir(max(0.01, float(poll_s or 0.5)))  # SPA filtrando a lista
        except Exception:
            pass  # busca indisponível: a varredura abaixo segue como rede
        dup = []
        for _tent_dup in range(3):
            dup = s.avaliar(_JS_DUP % json.dumps(fragmento, ensure_ascii=False), timeout=20)
            if isinstance(dup, list) and dup:
                break
            if _tent_dup < 2:
                dormir(max(0.01, float(poll_s or 0.5)))
        if isinstance(dup, list) and dup:
            url_dup = str((dup[0] or {}).get("href") or "") if isinstance(dup[0], dict) else ""
            raise _erro(f"duplicado_encontrado: já existe publicação com fragmento da caption "
                        f"({fragmento!r}) no TikTok Studio{': ' + url_dup if url_dup else ''}; nada enviado",
                        "duplicado_encontrado")

        # --- upload na tela de upload ---
        # Conta já provada no Studio/content logo acima (mesma sessão/aba, sem
        # troca de perfil no meio do fluxo): NÃO rechecar aqui. A página de
        # upload não expõe @ nenhum (só 2 links, sem perfil/vídeo) — reler a
        # trava nela devolvia vazio e bloqueava até a conta certa (C16
        # 2026-12-27, 2ª rodada: conta_errada @? após passar no content).
        s.navegar(TIKTOK_UPLOAD_URL)
        _checar_login(s)
        snap = s.snapshot()
        _checar_login(s)
        ref_upload = _ref_por_rotulo(snap, ("Selecionar vídeo", "Select video", "Selecione o vídeo"))
        s.upload(ref=ref_upload or None,
                 selector=None if ref_upload else 'button:has-text("Selecionar vídeo")',
                 path=str(prep["path"]))
        if not _esperar(s, _JS_ENVIADO, timeout_s=upload_timeout_s, poll_s=poll_s,
                        dormir=dormir, rotulo="upload"):
            _checar_login(s)
            raise _erro("upload_nao_confirmado: card do arquivo não mostrou 'Enviado' após o upload; "
                        "não publiquei (confira a tela antes de repetir)", "upload_nao_confirmado")

        # --- caption: fill no ref fresco, Escape, innerText exato ---
        caption_ok = False
        for _tent in range(2):
            snap = s.snapshot()
            ref_desc = _ref_por_rotulo(snap, ("Descrição", "Description", "Caption"))
            s.fill(ref=ref_desc or None,
                   selector=None if ref_desc else '[contenteditable="true"]',
                   value=legenda)
            s.press("Escape")
            lido = s.avaliar(_JS_LER_DESCRICAO, timeout=15)
            if str(lido or "").strip() == legenda.strip():
                caption_ok = True
                break
        if not caption_ok:
            raise _erro("caption_divergente: Descrição preenchida difere da legenda_curta "
                        f"(esperado={legenda[:120]!r}); não publiquei", "caption_divergente")

        # --- capa: Editar capa -> thumb externa (se indicada/existente) ou Frame preview ---
        thumbnail = {"metodo": "", "aplicada": False, "frame": None, "limitacao": thumb_limitacao}
        if _clicar_por_rotulo(s, ("Editar capa", "Edit cover"), selector_fallback="text=Editar capa"):
            capa_feita = False
            if thumb_path is not None:
                try:
                    snap = s.snapshot()
                    ref_up = _ref_por_rotulo(snap, ("Upload cover image",))
                    s.upload(ref=ref_up or None,
                             selector=None if ref_up else "text=Upload cover image",
                             path=str(thumb_path))
                    capa_feita = bool(s.avaliar(_JS_CAPA_OK, timeout=15))
                    if capa_feita:
                        thumbnail.update(metodo="upload_externa", aplicada=True)
                except Exception:
                    capa_feita = False
            if not capa_feita:
                frame_idx = -1
                try:
                    if _clicar_por_rotulo(s, ("Frame preview",), selector_fallback="text=Frame preview"):
                        frame_idx = s.avaliar(_JS_FRAME, timeout=20)
                except Exception:
                    frame_idx = -1
                frame_idx = int(frame_idx) if isinstance(frame_idx, (int, float)) and frame_idx is not None else -1
                thumbnail.update(
                    metodo="frame_preview", aplicada=frame_idx >= 1, frame=frame_idx if frame_idx >= 0 else None,
                    limitacao=(thumb_limitacao
                               or "thumb externa não aplicada (sem thumb indicada); frame do vídeo usado como capa"
                               if frame_idx >= 1 else
                               "capa não confirmada na UI (frame preview sem frame utilizável)"))
            _clicar_por_rotulo(s, ("Salvar", "Save"), selector_fallback='button:has-text("Salvar")')

        # --- configurações: Agora/Todos/som original + verificações ---
        # Teto `config_timeout_s` = graça p/ os sinais limparem. Conteúdo simples
        # pendente ao fim da graça NÃO bloqueia (caso C16: ~10min sem liberar e a
        # publicação manual entrou em análise): publica registrando o aviso.
        # Só direitos autorais pendente bloqueia. Sinal legado combinado
        # (sem campos separados) vale como conteúdo simples.
        def _sinais_verif(d: dict) -> dict:
            direitos_pend = bool(d.get("direitos_pendente")) if "direitos_pendente" in d else False
            conteudo_pend = (bool(d.get("conteudo_pendente")) if "conteudo_pendente" in d
                             else bool(d.get("verificacao_pendente")) and not direitos_pend)
            return {"direitos_pendente": direitos_pend,
                    "direitos_ok": bool(d.get("direitos_ok")) if "direitos_ok" in d else bool(d.get("verificacoes_ok")),
                    "conteudo_pendente": conteudo_pend,
                    "conteudo_ok": bool(d.get("conteudo_ok")) if "conteudo_ok" in d else bool(d.get("verificacoes_ok"))}

        verif = {"direitos_pendente": False, "direitos_ok": False,
                 "conteudo_pendente": False, "conteudo_ok": False}
        cfg = None
        fim_cfg = time.monotonic() + max(0.0, float(config_timeout_s or 0))
        while True:
            _checar_login(s)
            cfg = s.avaliar(_JS_GARANTIR_CONFIG, timeout=20)
            if isinstance(cfg, dict):
                verif = _sinais_verif(cfg)
                if (cfg.get("agora") and cfg.get("todos") and not verif["direitos_pendente"]
                        and not verif["conteudo_pendente"]):
                    break
            if time.monotonic() >= fim_cfg:
                if isinstance(cfg, dict) and verif["direitos_pendente"]:
                    raise _erro("verificacao_pendente: verificação de direitos autorais de música "
                                f"não liberou em {config_timeout_s:.0f}s; não publiquei "
                                "(próximo passo: confira a tela de Configurações no TikTok Studio e rode "
                                "a postagem de novo; nada foi publicado)", "verificacao_pendente")
                break
            dormir(max(0.01, float(poll_s or 0.5)))
        if not isinstance(cfg, dict) or not (cfg.get("agora") and cfg.get("todos")):
            raise _erro("configuracao_divergente: 'Agora'/'Todos' não confirmados após garantir "
                        "configurações; não publiquei", "configuracao_divergente")

        # --- publicar 1x (+ modal "Publicar agora") e comprovar redirect+URL ---
        _clicar_por_rotulo(s, ("Publicar", "Post"), selector_fallback='button:has-text("Publicar")')
        url_publica = ""
        modal_clicks = 0
        fim_pub = time.monotonic() + max(0.0, float(verify_timeout_s or 0))
        while True:
            _checar_login(s)
            try:
                href = str(s.href() or "")
            except Exception:
                href = ""
            cand = s.avaliar(_JS_URL_PUBLICA % json.dumps(fragmento, ensure_ascii=False), timeout=15)
            cand = str(cand or "")
            if "tiktokstudio/content" in href and _URL_PUBLICA_RE.search(cand):
                url_publica = _URL_PUBLICA_RE.search(cand).group(0)
                break
            if modal_clicks < 3:  # clicar "Publicar" sozinho não basta: modal confirma
                try:
                    modal_aberto = bool(s.avaliar(_JS_MODAL_PUBLICAR, timeout=15))
                except Exception:
                    modal_aberto = False
                if modal_aberto:
                    try:
                        if _clicar_por_rotulo(s, ("Publicar agora", "Post now"),
                                              selector_fallback='button:has-text("Publicar agora")'):
                            modal_clicks += 1
                    except Exception:
                        pass
            if time.monotonic() >= fim_pub:
                break
            dormir(max(0.01, float(poll_s or 0.5)))
        if not url_publica:
            raise _erro("publicacao_sem_evidencia: sem redirect p/ Studio/content com URL pública "
                        "após Publicar/Publicar agora; confira o TikTok Studio antes de repetir "
                        "(risco de duplicar)", "publicacao_sem_evidencia")

        # --- estado pós-publicação + comentário fixo pendente (nunca falha o post) ---
        estado_pos: dict = {}
        try:
            bruto = s.avaliar(_JS_ESTADO_POS % json.dumps(fragmento, ensure_ascii=False), timeout=15)
            if isinstance(bruto, dict):
                estado_pos = bruto
        except Exception:
            estado_pos = {}
        sob_analise = bool(estado_pos.get("sob_analise") or estado_pos.get("somente_eu"))
        if sob_analise:
            privacidade, estado_publicacao = "Somente eu", "em_analise_somente_eu"
            cf_codigo = "comentario_fixo_pendente_privacidade"
            cf_motivo = ("comentario_fixo_pendente_privacidade: vídeo publicado sob análise/Somente eu; "
                         "postar o comentário somente após Privacidade=Todos no TikTok Studio (tiktok.md §7)")
        elif estado_pos.get("todos"):
            privacidade, estado_publicacao = "Todos", "publicado"
            cf_codigo = "comentario_fixo_nao_automatizado"
            cf_motivo = ("comentario_fixo_pendente: driver browser publica o vídeo mas não posta o "
                         "comentário fixo; postar após Privacidade=Todos pela página pública do vídeo "
                         "(tiktok.md §7)")
        else:
            privacidade, estado_publicacao = "", "publicado"
            cf_codigo = "comentario_fixo_nao_automatizado"
            cf_motivo = ("comentario_fixo_pendente: estado de privacidade não lido no Studio após publicar; "
                         "comentário fixo só após confirmar Privacidade=Todos (tiktok.md §7)")
        if not str(comentario_fixo or "").strip():
            cf_motivo += "; texto não fornecido para este clip"
        comentario_fixo_out = {"status": "pendente", "codigo": cf_codigo, "motivo": cf_motivo,
                               "texto": str(comentario_fixo or "")}

    return {
        "plataforma": "tiktok",
        "url": url_publica,
        "metodo": "browser",
        "origem": origem or ORIGEM,
        "browser": browser_id or str(getattr(s, "browser_id", "") or ""),
        "caption": legenda,
        "mp4_original": str(prep["original"]),
        "mp4_enviado": str(prep["path"]),
        "sha256_copia": prep["sha256"],
        "bytes_copia": prep["bytes"],
        "reencodado": prep["reencodado"],
        "thumbnail": thumbnail,
        "estado_publicacao": estado_publicacao,
        "privacidade": privacidade,
        "sob_analise": sob_analise,
        "verificacoes": verif,
        "anti_duplicata": {"metodo": anti_dup_metodo, "fragmento": fragmento},
        "modal_publicar_agora_clicks": modal_clicks,
        "comentario_fixo": comentario_fixo_out,
    }


# ---------------------------------------------------------------- driver X
class LoginNecessarioX(BrowserPostError):
    codigo = "login_necessario"


def mensagem_login_x() -> str:
    return ("login_necessario: sessão não logada no X no Edge pessoal via extensão browse, "
            "no browser configurado do grupo (se houver `x_browsers` no settings); faça login no X nesse "
            "browser e rode a postagem de novo (nada foi enviado; sem fallback p/ outro browser)")


def _checar_login_x(sessao) -> None:
    try:
        href = str(sessao.href() or "")
    except Exception:
        href = ""
    if "/i/flow/login" in href.lower() or "signin" in href.lower():
        raise LoginNecessarioX(mensagem_login_x())
    try:
        res = sessao.avaliar(_JS_X_LOGIN, timeout=15)
    except Exception:
        return
    if isinstance(res, dict) and res.get("login"):
        raise LoginNecessarioX(mensagem_login_x())
    if res is True:
        raise LoginNecessarioX(mensagem_login_x())
    # res None/outro = não confirmado (fail-closed é só no dict/login real)


def _checar_conta_x(sessao, conta_esperada: str, *, tentativas: int = 6, dormir=None,
                    espera_s: float = 0.5) -> None:
    """Trava do workspace no X: a conta LOGADA tem que ser a do grupo (fail-closed).
    Vazio repete até `tentativas` (SPA carregando); lida diferente ou vazio ao fim
    = `conta_errada` (fail-closed, nada enviado)."""
    esperada = str(conta_esperada or "").strip().lstrip("@").lower()
    if not esperada:
        return
    dormir = dormir or SLEEP
    lida = ""
    for i in range(max(1, int(tentativas))):
        try:
            lida = str(sessao.avaliar(_JS_X_CONTA, timeout=15) or "").strip().lstrip("@").lower()
        except Exception:
            lida = ""
        if lida:
            break
        if i + 1 < max(1, int(tentativas)):
            dormir(max(0.01, float(espera_s or 0.5)))
    if lida != esperada:
        raise _erro(f"conta_errada: X logado é @{lida or '?'} mas o workspace espera "
                    f"@{esperada}; nada enviado (troque o perfil logado no navegador)", "conta_errada")


def _descartar_rascunho_x(sessao, dormir, poll_s: float) -> None:
    """Descarta rascunho prévio do composer (validado na sonda): Close abre o
    diálogo "Save post?" — clicar Discard limpa. Sem rascunho, NÃO clica Close
    (o composer /compose/post já nasce limpo; fechar/reabrir só custa tempo)."""
    try:
        # rascunho = texto já digitado ou mídia anexada no composer agora.
        if not str(sessao.avaliar(_JS_X_LER_TEXTO, timeout=15) or "").strip():
            if not bool(sessao.avaliar(_JS_X_MEDIA_PRONTA, timeout=15)):
                return
    except Exception:
        return
    try:
        _clicar_por_rotulo(sessao, ("Close", "Fechar"))
    except Exception:
        return
    dormir(max(0.01, float(poll_s or 0.5)))
    try:
        snap = sessao.snapshot()
    except Exception:
        snap = ""
    if snap and _ref_por_rotulo(snap, ("Discard", "Descartar")):
        _clicar_por_rotulo(sessao, ("Discard", "Descartar"))
        dormir(max(0.01, float(poll_s or 0.5)))


def publicar_x(mp4, legenda_curta: str, *, sessao=None, sessao_factory=None,
               grupo: str = "", clip_label: str = "", conta_esperada: str = "", origem: str = "",
               browser_id: str = "", busca_url: str = "",
               upload_timeout_s: float = 180.0, verify_timeout_s: float = 120.0,
               poll_s: float = 1.0, dormir=None, temp_root=None, ffmpeg_runner=None,
               checar_auth=None) -> dict:
    # auth do loop de espera: default = login do X; testes injetam no-op rápido.
    # None = login do X (produção); callable = usar o injetado.
    # None -> login do X (produção). Callable -> usado no _esperar (testes rápidos).
    _checar = _checar_login_x if checar_auth is None else checar_auth
    """Publica um MP4 no X via browse (Edge pessoal). Ver docstring do módulo/X."""
    legenda = str(legenda_curta or "")
    if not legenda.strip():
        raise _erro("caption vazia (legenda_curta do post.yaml) para o X; nada enviado", "caption_vazia")
    dormir = dormir or SLEEP
    prep = preparar_mp4(mp4, temp_root=temp_root, ffmpeg_runner=ffmpeg_runner,
                        sufixo_reencode="x49")
    browser_id = str(browser_id or "").strip()
    if sessao is None and sessao_factory is None:
        g = grupo or f"x-{_slug(clip_label or prep['original'].stem)}"
        sessao_factory = lambda: BrowseBridgeSessao(grupo=g, browser_id=browser_id)
    if sessao is not None:
        s = sessao
        da_sessao = str(getattr(s, "browser_id", "") or "").strip()
        if browser_id and da_sessao and da_sessao.lower() != browser_id.lower():
            raise _erro(f"browser_errado: sessão aberta no browser {da_sessao!r}, não no "
                        f"configurado {browser_id!r}; nada enviado", "browser_errado")
    else:
        try:
            s = sessao_factory()
        except Exception as e:
            if str(getattr(e, "codigo", "") or "") == "browser_errado" or "browser_errado" in str(e):
                raise _erro(str(e)[:400], "browser_errado") from e
            raise
    fragmento = legenda.strip()[:60]
    with s:
        s.navegar(X_COMPOSE_URL)
        _checar_login_x(s)
        _checar_conta_x(s, conta_esperada, dormir=dormir)

        # --- rascunho prévio FORA do caminho: Close -> Save post? -> Discard ---
        _descartar_rascunho_x(s, dormir, poll_s)
        _checar_login_x(s)

        # --- anti-duplicata antes de subir (busca do X por fragmento) ---
        # URL da busca pode vir pronta (quote) ou nasce do fragmento da legenda.
        url_busca = str(busca_url or "").strip()
        if not url_busca:
            q = urllib_parse.quote(fragmento, safe="")
            url_busca = f"https://x.com/search?q={q}&src=typed_query&f=live"
        s.navegar(url_busca)
        _checar_login_x(s)
        dup = s.avaliar(_JS_X_DUP % json.dumps(fragmento, ensure_ascii=False), timeout=20)
        if isinstance(dup, list) and dup:
            url_dup = str((dup[0] or {}).get("href") or "") if isinstance(dup[0], dict) else ""
            raise _erro(f"duplicado_encontrado: já existe post com fragmento da legenda "
                        f"({fragmento!r}) no X{': ' + url_dup if url_dup else ''}; nada enviado",
                        "duplicado_encontrado")

        # volta ao composer (sempre limpo depois de subir o MP4)
        s.navegar(X_COMPOSE_URL)
        _checar_login_x(s)
        antes = s.avaliar(_JS_X_IDS_ANTERIORES, timeout=15)
        ids_antes = [str(x) for x in antes] if isinstance(antes, list) else []

        # --- upload pelo "Add media" do modal ---
        snap = s.snapshot()
        _checar_login_x(s)
        ref_media = _ref_por_rotulo(snap, ("Add media", "Adicionar mídia"))
        s.upload(ref=ref_media or None,
                 selector=None if ref_media else 'input[type="file"][accept*=".mp4"]',
                 path=str(prep["path"]))
        if not _esperar_x(s, _JS_X_MEDIA_PRONTA, timeout_s=upload_timeout_s, poll_s=poll_s,
                          dormir=dormir, rotulo="upload", checar_auth=_checar):
            _checar(s)
            raise _erro("upload_nao_confirmado: mídia não apareceu no composer após o upload; "
                        "não publiquei (confira a tela antes de repetir)", "upload_nao_confirmado")

        # --- legenda: foco no textarea do modal, fill, readback exato ---
        # O textarea só troca o valor pelo caminho de digitação do browse; o fill
        # direto no ref do snapshot falha em textarea React (validado na sonda).
        caption_ok = False
        for _tent in range(2):
            snap = s.snapshot()
            ref_desc = _ref_por_rotulo(snap, ("What's happening?", "O que está acontecendo?"))
            if ref_desc:
                try:
                    s.click(ref=ref_desc)
                except Exception:
                    pass
            try:
                s.fill(ref=ref_desc or None,
                       selector=None if ref_desc else 'textarea[aria-label="What\'s happening?"]',
                       value=legenda, force=True)
            except Exception:
                pass
            lido = s.avaliar(_JS_X_LER_TEXTO, timeout=15)
            if str(lido or "").strip() == legenda.strip():
                caption_ok = True
                break
            # caminho de digitação (fallback, como na sonda: foco + type real)
            if ref_desc:
                try:
                    s.click(ref=ref_desc)
                    s.type(ref=ref_desc, text=legenda)
                except Exception:
                    pass
            lido = s.avaliar(_JS_X_LER_TEXTO, timeout=15)
            if str(lido or "").strip() == legenda.strip():
                caption_ok = True
                break
        if not caption_ok:
            raise _erro("caption_divergente: texto preenchido difere da legenda_curta "
                        f"(esperado={legenda[:120]!r}); não publiquei", "caption_divergente")

        # --- publicar 1x (botão habilitado após o upload) e comprovar a URL ---
        if not _esperar_x(s, _JS_X_POST_PRONTO, timeout_s=upload_timeout_s, poll_s=poll_s,
                          dormir=dormir, rotulo="post-pronto", checar_auth=_checar):
            _checar(s)
            raise _erro("upload_nao_confirmado: botão Post do composer não habilitou após o upload; "
                        "não publiquei (confira a tela antes de repetir)", "upload_nao_confirmado")
        _clicar_por_rotulo(s, ("Post", "Publicar"), selector_fallback='button:has-text("Post")')
        handle_url = str(conta_esperada or "").strip().lstrip("@").lower()
        url_publica = ""
        fim_pub = time.monotonic() + max(0.0, float(verify_timeout_s or 0))
        while True:
            _checar_login_x(s)
            fechado = bool(s.avaliar(_JS_X_COMPOSE_FECHADO, timeout=15))
            cand = s.avaliar(
                _JS_X_URL_PUBLICA % (json.dumps(ids_antes, ensure_ascii=False),
                                     json.dumps(handle_url, ensure_ascii=False)),
                timeout=15)
            cand = str(cand or "")
            m = X_STATUS_RE.search(cand)
            if fechado and m and (not handle_url or m.group(1).lower() == handle_url):
                url_publica = m.group(0)
                break
            if time.monotonic() >= fim_pub:
                break
            dormir(max(0.01, float(poll_s or 0.5)))
        if not url_publica:
            raise _erro("publicacao_sem_evidencia: sem URL pública x.com/<handle>/status/<id> após o Post; "
                        "confira o X antes de repetir (risco de duplicar)", "publicacao_sem_evidencia")

    return {
        "plataforma": "x",
        "url": url_publica,
        "metodo": "browser",
        "origem": origem or ORIGEM,
        "browser": browser_id or str(getattr(s, "browser_id", "") or ""),
        "caption": legenda,
        "mp4_original": str(prep["original"]),
        "mp4_enviado": str(prep["path"]),
        "sha256_copia": prep["sha256"],
        "bytes_copia": prep["bytes"],
        "reencodado": prep["reencodado"],
        "anti_duplicata": {"metodo": "busca_x", "fragmento": fragmento},
    }


INSTAGRAM_HOME_URL = "https://www.instagram.com/"
INSTAGRAM_REEL_RE = re.compile(r"https://www\.instagram\.com/(?:[\w.]+/)?reel/([\w-]+)/?")

# ---------------------------------------------------------------- JS do Instagram
_JS_IG_LOGIN = """/*clippia-ig-login:login*/ (() => {
  const h = location.href || '';
  const loginPage = /\\/accounts\\/login|\\/login/i.test(h)
    || !!document.querySelector('input[name="password"], input[name="username"]');
  return {login: loginPage, href: h};
})()"""

# Dono da sessão IG: o header do perfil próprio mostra o username no link
# "Foto do perfil de <user>" da sidebar/header logado; sem isso, vazio =
# fail-closed no Python.
_JS_IG_CONTA = """/*clippia-ig-conta:conta*/ (() => {
  // Conta DONA da sessão: o link "Foto do perfil de <user>" DENTRO do contêiner
  // da navegação lateral (o que contém o link Explorar). Fora dele, as
  // sugestões têm o mesmo alt e dariam falso positivo (validado ao vivo).
  const navA = [...document.querySelectorAll('a[href]')]
    .find(a => /instagram\\.com\\/explore\\/?$/.test((a.href || '').split('?')[0]));
  if (navA) {
    let scope = navA;
    for (let i = 0; i < 5 && scope.parentElement; i++) scope = scope.parentElement;
    for (const a of scope.querySelectorAll('a[href]')) {
      const img = a.querySelector('img[alt]');
      const m = img ? (img.alt || '').match(/Foto do perfil de ([\\w.]+)/i) : null;
      if (m) return m[1].toLowerCase();
    }
  }
  const els = [...document.querySelectorAll('a[aria-label], button[aria-label], [role="link"][aria-label]')];
  for (const el of els) {
    const m = (el.getAttribute('aria-label') || '').match(/Foto do perfil de ([\\w.]+)/i);
    if (m) return m[1].toLowerCase();
  }
  return '';
})()"""

# Diálogo de criação aberto (o "Criar novo post" com o input de arquivo).
_JS_IG_DIALOGO = """/*clippia-ig-post:dialogo*/ (() => {
  const d = document.querySelector('[role="dialog"]');
  if (!d) return false;
  return !!d.querySelector('input[type="file"]') || /criar novo post|create new post/i.test(d.innerText || '');
})()"""

# Passo pós-upload pronto: o diálogo avança para "Cortar" (e depois "Editar"
# com a legenda) — qualquer um dos dois prova a mídia carregada (validado ao
# vivo no diag-ig-upload: texto do diálogo = "Cortar Avançar").
_JS_IG_EDITAR = """/*clippia-ig-post:editar*/ (() => {
  const d = document.querySelector('[role="dialog"]');
  if (!d) return false;
  return /cortar|editar|edit|trim/i.test(d.innerText || '');
})()"""

# Botão Share habilitado (o passo final acende o Share após upload+legenda).
# O "Compartilhar" do passo final é div[role="button"] (não <button>) —
# validado ao vivo no diag-ig-share2 (snapshot expõe button "Compartilhar").
_JS_IG_SHARE_PRONTO = """/*clippia-ig-post:share-pronto*/ (() => {
  const d = document.querySelector('[role="dialog"]') || document;
  const b = [...d.querySelectorAll('button, [role="button"]')].find(x => /^(share|compartilhar)$/i.test((x.innerText || x.getAttribute('aria-label') || '').trim()));
  return !!(b && !b.disabled && b.getAttribute('aria-disabled') !== 'true');
})()"""

# Legenda atual do textbox (contenteditable/textarea) — readback exato.
_JS_IG_LER_LEGENDA = """/*clippia-ig-post:ler-legenda*/ (() => {
  const dlg = document.querySelector('[role="dialog"]') || document;
  const el = dlg.querySelector('textarea[aria-label*="legenda" i], [contenteditable="true"][aria-label*="legenda" i], textarea[placeholder*="legenda" i], [contenteditable="true"][placeholder*="legenda" i]');
  if (!el) return '';
  return (el.value ?? el.innerText ?? '').trim();
})()"""

# Reels já existentes na página do perfil (antes do post: snapshot do diff).
_JS_IG_REELS_ANTES = """/*clippia-ig-post:reels-antes*/ (() => {
  const hrefs = [...document.querySelectorAll('main a[href]')].map(a => a.href || '')
    .filter(h => /instagram\\.com\\/(?:[\\w.]+\\/)?reel\\/[\\w-]+/.test(h));
  return [...new Set(hrefs.map(h => h.split('?')[0]))].slice(0, 50);
})()"""

# URL pública nova de Reel: href FORA do snapshot anterior E do handle esperado.
_JS_IG_URL_PUBLICA = """/*clippia-ig-post:url-publica*/ (() => {
  const antes = new Set(%s);
  const handle = %s;
  const hrefs = [...document.querySelectorAll('a[href]')].map(a => a.href || '')
    .filter(h => /instagram\\.com\\/(?:[\\w.]+\\/)?reel\\/[\\w-]+/.test(h));
  for (const h of hrefs) {
    const clean = h.split('?')[0];
    if (antes.has(clean)) continue;
    const m = clean.match(/instagram\\.com\\/([\\w.]+)\\/reel\\//);
    if (handle && m && m[1].toLowerCase() !== handle) continue;
    return clean;
  }
  return '';
})()"""

# URL pública via canônica/página atual (segundo sinal pós-Share): quando a
# grade não expõe a[href] do Reel novo, a página do post traz
# link[rel=canonical] /reel/<id>/ (e o href atual pode já ser o do Reel).
_JS_IG_URL_CANONICA = """/*clippia-ig-post:url-canonica*/ (() => {
  const antes = new Set(%s);
  const handle = %s;
  const cands = [];
  const canon = (document.querySelector('link[rel="canonical"]') || {}).href || '';
  if (canon) cands.push(canon);
  if (location.href) cands.push(location.href);
  const metas = [...document.querySelectorAll('meta[property="og:url"], meta[name="twitter:url"]')]
    .map(m => m.getAttribute('content') || '');
  cands.push(...metas);
  for (const h of cands) {
    const clean = (h || '').split('?')[0];
    if (!clean || antes.has(clean)) continue;
    const m = clean.match(/instagram\\.com\\/([\\w.]+)\\/reel\\//);
    if (handle && m && m[1].toLowerCase() !== handle) continue;
    if (m) return clean + '/';
  }
  return '';
})()"""

# ---------------------------------------------------------------- JS do Facebook
_JS_FB_LOGIN = """/*clippia-fb-login:login*/ (() => {
  const h = location.href || '';
  const loginPage = /\\/login|checkpoint/i.test(h)
    || !!document.querySelector('input[name="email"], input[name="pass"], input[type="password"]');
  return {login: loginPage, href: h};
})()"""

# Dono da sessão FB: nome de exibição logado. Chrome logado traz
# aria-label="Account, your profile" (snapshot) — o nome vem do <title> ou do
# aria-label do botão/links de menu da conta ("Kazlic Mindset" na home).
# Só sinais NOMEADOS da conta própria (nunca o nome de outro autor do feed).
_JS_FB_CONTA = """/*clippia-fb-conta:conta*/ (() => {
  const t = (document.querySelector('title') || {}).textContent || '';
  const tt = t.replace(/\\s*\\|.*$/, '').trim();
  if (tt && !/facebook/i.test(tt)) return tt;
  const els = [...document.querySelectorAll('[aria-label], a[href]')];
  for (const el of els) {
    const al = (el.getAttribute('aria-label') || '').trim();
    const m = al.match(/Account, your profile|Conta, seu perfil/i)
      ? (al.replace(/^(account|conta)[^:]*:\\s*/i, '').trim()) : '';
    if (m && !/profile|perfil/i.test(m)) return m;
  }
  for (const el of document.querySelectorAll('a[href]')) {
    const href = el.getAttribute('href') || '';
    if (/me\\.php|profile\\.php|\\/profile\\/|\\/people\\//i.test(href)) {
      const txt = (el.innerText || el.getAttribute('aria-label') || '').trim().split('\\n')[0];
      if (txt && txt.length < 60) return txt;
    }
  }
  return '';
})()"""

# Composer aberto (caixa "What's on your mind" clicável/contenteditable presente).
_JS_FB_COMPOSER = """/*clippia-fb-composer:composer*/ (() => {
  const eds = [...document.querySelectorAll('[contenteditable="true"]')];
  if (eds.some(e => /what's on your mind|no que você está pensando|em que você está pensando/i.test(e.getAttribute('aria-label') || ''))) return true;
  const btns = [...document.querySelectorAll('button, [role="button"]')];
  return btns.some(b => /what's on your mind|no que você está pensando/i.test(b.getAttribute('aria-label') || b.innerText || ''));
})()"""

# Editor com a mídia anexada (upload concluído): input de arquivo usado ou
# preview de vídeo/imagem dentro do composer.
_JS_FB_EDITOR = """/*clippia-fb-editor:editor*/ (() => {
  const dlg = document.querySelector('[role="dialog"]') || document;
  return !!dlg.querySelector('video, img[src*="blob:"]');
})()"""

# Legenda atual do contenteditable do composer — readback exato.
_JS_FB_LER_LEGENDA = """/*clippia-fb-ler-legenda:ler-legenda*/ (() => {
  const dlg = document.querySelector('[role="dialog"]') || document.body || document;
  const eds = [...dlg.querySelectorAll('[contenteditable="true"]')];
  const el = eds.find(e => /what's on your mind|no que você está pensando|em que você está pensando/i.test(e.getAttribute('aria-label') || ''))
    || eds.sort((a, b) => ((b.innerText || '').length) - ((a.innerText || '').length))[0];
  return el ? (el.innerText || '').trim() : '';
})()"""

# Publicação confirmada na UI (composer fecha / toast), antes da URL.
_JS_FB_PUBLICADO = """/*clippia-fb-publicado:publicado*/ (() => {
  const t = document.body ? (document.body.innerText || '') : '';
  return /your post is now published|seu post foi publicado|post publicado/i.test(t);
})()"""

# Posts/reels já visíveis na página (antes do post: snapshot do diff).
# Chave canônica por ID (watch/?v=<id> distingue ids — path sozinho colapsa).
_JS_FB_POSTS_ANTES = """/*clippia-fb-posts-antes:posts-antes*/ (() => {
  const chave = (h) => {
    const rm = (h || '').match(/facebook\\.com\\/reel\\/(\\d+)/);
    if (rm) return 'reel/' + rm[1];
    const wm = (h || '').match(/[?&]v=(\\d+)/);
    if (wm && /facebook\\.com\\/watch\\//.test(h)) return 'watch/' + wm[1];
    return ((h || '').split('?')[0] || '');
  };
  const hrefs = [...document.querySelectorAll('a[href]')].map(a => a.href || '')
    .filter(h => /facebook\\.com\\/(reel\\/\\d+|watch\\/|permalink\\/|posts\\/)/.test(h));
  return [...new Set(hrefs.map(chave).filter(Boolean))].slice(0, 50);
})()"""

# URL pública nova: id FORA do snapshot anterior (reel ou watch?v=).
_JS_FB_URL_PUBLICA = """/*clippia-fb-url-publica:url-publica*/ (() => {
  const antes = new Set(%s);
  const hrefs = [...document.querySelectorAll('a[href]')].map(a => a.href || '')
    .filter(h => /facebook\\.com\\/(reel\\/\\d+|watch\\/|permalink\\/|posts\\/)/.test(h));
  for (const h of hrefs) {
    const rm = h.match(/facebook\\.com\\/reel\\/(\\d+)/);
    if (rm) {
      const k = 'reel/' + rm[1];
      if (!antes.has(k)) return h.split('?')[0];
      continue;
    }
    const wm = h.match(/[?&]v=(\\d+)/);
    if (wm && /facebook\\.com\\/watch\\//.test(h)) {
      const k = 'watch/' + wm[1];
      if (!antes.has(k)) return h.split('#')[0];
    }
  }
  return '';
})()"""

# Anti-duplicata: varre os posts visíveis procurando o fragmento da legenda.
_JS_FB_DUP = """/*clippia-fb-dup:dup*/ (() => {
  const f = %s;
  const links = [...document.querySelectorAll('a[href*="/reel/"], a[href*="/watch"], a[href*="permalink"], a[href*="/posts/"]')];
  return links.map(a => ({href: (a.href || '').split('?')[0], text: (a.innerText || a.getAttribute('aria-label') || '').slice(0, 200)}))
    .filter(x => (x.text || '').toLowerCase().includes(f.toLowerCase())).slice(0, 3);
})()"""


# Anti-duplicata: varre os Reels do perfil procurando a legenda/fragmento
# já publicado (o perfil do IG novo tem poucos posts; sem busca textual no DOM web).
_JS_IG_DUP = """/*clippia-ig-post:dup*/ (() => {
  const f = %s;
  const links = [...document.querySelectorAll('main a[href*="/reel/"]')];
  return links.map(a => ({href: (a.href || '').split('?')[0], label: (a.getAttribute('aria-label') || a.innerText || '').slice(0, 200)}))
    .filter(x => (x.label || '').includes(f)).slice(0, 3);
})()"""


def _norm_conta_facebook(txt: str) -> str:
    """Normaliza nome/handle p/ comparar dono da conta FB: minúsculo, só [a-z0-9].

    Facebook não tem username público estável p/ conta pessoal (nome de
    exibição); "@KazliccMindset"/"Kazlic Mindset"/"kazlicmindset" são a MESMA
    trava. Comparação curta (handle) casa se o nome lido COMEÇA com os tokens."""
    n = re.sub(r"[^a-z0-9]", "", str(txt or "").lower())
    # "kazlicmindset" vs "kazlicmindset" (nome com espaço) são o mesmo dono.
    return n


def mensagem_login_facebook() -> str:
    return ("login_necessario: sessão não logada no Facebook no Edge pessoal via extensão browse, "
            "no browser configurado do grupo (se houver `browser` no settings); faça login no Facebook "
            "nesse browser e rode a postagem de novo (nada foi enviado; sem fallback p/ outro browser)")


def _checar_login_facebook(sessao) -> None:
    try:
        href = str(sessao.href() or "")
    except Exception:
        href = ""
    if "/login" in href.lower() or "checkpoint" in href.lower():
        raise _erro(mensagem_login_facebook(), "login_necessario")
    try:
        res = sessao.avaliar(_JS_FB_LOGIN, timeout=15)
    except Exception:
        return
    if isinstance(res, dict) and res.get("login"):
        raise _erro(mensagem_login_facebook(), "login_necessario")
    if res is True:
        raise _erro(mensagem_login_facebook(), "login_necessario")


def _checar_conta_facebook(sessao, conta_esperada: str, *, tentativas: int = 6, dormir=None,
                           espera_s: float = 0.5) -> None:
    """Trava do workspace no FB: nome de exibição LOGADO tem que ser o esperado (fail-closed)."""
    esperada = _norm_conta_facebook(str(conta_esperada or "").strip().lstrip("@"))
    if not esperada:
        return
    dormir = dormir or SLEEP
    lida = ""
    for i in range(max(1, int(tentativas))):
        try:
            lida = str(sessao.avaliar(_JS_FB_CONTA, timeout=15) or "").strip()
        except Exception:
            lida = ""
        if lida:
            break
        if i + 1 < max(1, int(tentativas)):
            dormir(max(0.01, float(espera_s or 0.5)))
    n_lida = _norm_conta_facebook(lida)
    # Nome de exibição com tokens extras ("Kazlic Mindset (Oficial)") ou
    # handle curto ("kazlicmindset") casam se um contém o outro — mas o
    # inverso (esperado LONGO contido num nome curto de terceiro) não passa:
    # exige que a lida contenha a esperada OU comece igual por tokens.
    ok = bool(n_lida) and (n_lida == esperada or n_lida.startswith(esperada))
    if not ok:
        raise _erro(f"conta_errada: Facebook logado é {lida or '?'} mas o workspace espera "
                    f"{conta_esperada!r}; nada enviado (troque o perfil logado no navegador)", "conta_errada")


def _esperar_facebook(sessao, js: str, *, timeout_s: float, poll_s: float, dormir, rotulo: str,
                      checar_auth=None) -> object:
    """Espera do Facebook: mesmo laço, com a auth DO Facebook."""
    fim = time.monotonic() + max(0.0, float(timeout_s or 0))
    checar = checar_auth or _checar_login_facebook
    while True:
        checar(sessao)
        val = sessao.avaliar(js, timeout=15)
        if val:
            return val
        if time.monotonic() >= fim:
            return val
        dormir(max(0.01, float(poll_s or 0.5)))


def mensagem_login_instagram() -> str:
    return ("login_necessario: sessão não logada no Instagram no Edge pessoal via extensão browse, "
            "no browser configurado do grupo (se houver `browser` no settings); faça login no Instagram "
            "nesse browser e rode a postagem de novo (nada foi enviado; sem fallback p/ outro browser)")


def _checar_login_instagram(sessao) -> None:
    try:
        href = str(sessao.href() or "")
    except Exception:
        href = ""
    if "/accounts/login" in href.lower() or "/login" in href.lower():
        raise _erro(mensagem_login_instagram(), "login_necessario")
    try:
        res = sessao.avaliar(_JS_IG_LOGIN, timeout=15)
    except Exception:
        return
    if isinstance(res, dict) and res.get("login"):
        raise _erro(mensagem_login_instagram(), "login_necessario")
    if res is True:
        raise _erro(mensagem_login_instagram(), "login_necessario")


def _checar_conta_instagram(sessao, conta_esperada: str, *, tentativas: int = 6, dormir=None,
                            espera_s: float = 0.5) -> None:
    """Trava do workspace no IG: a conta LOGADA tem que ser a do grupo (fail-closed)."""
    esperada = str(conta_esperada or "").strip().lstrip("@").lower()
    if not esperada:
        return
    dormir = dormir or SLEEP
    lida = ""
    for i in range(max(1, int(tentativas))):
        try:
            lida = str(sessao.avaliar(_JS_IG_CONTA, timeout=15) or "").strip().lstrip("@").lower()
        except Exception:
            lida = ""
        if lida:
            break
        if i + 1 < max(1, int(tentativas)):
            dormir(max(0.01, float(espera_s or 0.5)))
    if lida != esperada:
        raise _erro(f"conta_errada: Instagram logado é @{lida or '?'} mas o workspace espera "
                    f"@{esperada}; nada enviado (troque o perfil logado no navegador)", "conta_errada")


def _esperar_ig(sessao, js: str, *, timeout_s: float, poll_s: float, dormir, rotulo: str,
                checar_auth=None) -> object:
    """Espera do Instagram: mesmo laço, com a auth DO Instagram."""
    fim = time.monotonic() + max(0.0, float(timeout_s or 0))
    checar = checar_auth or _checar_login_instagram
    while True:
        checar(sessao)
        val = sessao.avaliar(js, timeout=15)
        if val:
            return val
        if time.monotonic() >= fim:
            return val
        dormir(max(0.01, float(poll_s or 0.5)))


def publicar_facebook(mp4, legenda_curta: str, *, sessao=None, sessao_factory=None,
                      grupo: str = "", clip_label: str = "", conta_esperada: str = "", origem: str = "",
                      browser_id: str = "", titulo: str = "", indice_posts=None,
                      upload_timeout_s: float = 180.0, verify_timeout_s: float = 120.0,
                      poll_s: float = 1.0, dormir=None, temp_root=None, ffmpeg_runner=None,
                      checar_auth=None) -> dict:
    """Publica um MP4 no Facebook via browse (Edge pessoal).

    Fluxo (validado em sonda 2026-12-29): home logada -> "Photo/video" ->
    upload da cópia em Temp pelo ``input[type=file]`` -> editor com legenda
    (fill + readback exato) -> "Post" -> URL viva ``/reel/<id>/`` (ou
    ``/watch/?v=<id>``) nova contra o snapshot pré-post. Anti-duplicata antes
    do upload: índice da campanha (estado primeiro) + varredura dos posts
    visíveis pelo fragmento da legenda (DOM só confirma).
    """
    _checar = _checar_login_facebook if checar_auth is None else checar_auth
    legenda = str(legenda_curta or titulo or "")
    if not legenda.strip():
        raise _erro("caption vazia (legenda_curta do post.yaml) para o Facebook; nada enviado", "caption_vazia")
    dormir = dormir or SLEEP
    prep = preparar_mp4(mp4, temp_root=temp_root, ffmpeg_runner=ffmpeg_runner,
                        sufixo_reencode="fb49")
    browser_id = str(browser_id or "").strip()
    if sessao is None and sessao_factory is None:
        g = grupo or f"facebook-{_slug(clip_label or prep['original'].stem)}"
        sessao_factory = lambda: BrowseBridgeSessao(grupo=g, browser_id=browser_id)
    if sessao is not None:
        s = sessao
        da_sessao = str(getattr(s, "browser_id", "") or "").strip()
        if browser_id and da_sessao and da_sessao.lower() != browser_id.lower():
            raise _erro(f"browser_errado: sessão aberta no browser {da_sessao!r}, não no "
                        f"configurado {browser_id!r}; nada enviado", "browser_errado")
    else:
        try:
            s = sessao_factory()
        except Exception as e:
            if str(getattr(e, "codigo", "") or "") == "browser_errado" or "browser_errado" in str(e):
                raise _erro(str(e)[:400], "browser_errado") from e
            raise
    fragmento = legenda.strip()[:60]
    conta_norm = _norm_conta_facebook(str(conta_esperada or "").strip().lstrip("@"))
    # Request/estado primeiro: o índice da campanha (posts.yaml: job +
    # post-state + ledger CR) barra a repostagem por legenda/ID ANTES de
    # qualquer leitura de DOM; o DOM da home segue como confirmação.
    posts_indice: list[str] = []
    if indice_posts:
        def _norm_txt(x):
            return re.sub(r"\s+", " ", str(x or "").strip().lower())
        frag_norm = _norm_txt(fragmento)
        for row in indice_posts:
            if not isinstance(row, dict):
                continue
            if str(row.get("platform") or "").strip().lower() != "facebook":
                continue
            url_row = str(row.get("url") or "")
            if url_row:
                posts_indice.append(url_row)
            titulo_row = _norm_txt(row.get("title") or row.get("caption") or row.get("legenda") or "")
            if titulo_row and frag_norm and titulo_row.startswith(frag_norm[:40]):
                raise _erro(f"duplicado_encontrado: índice já tem post com a mesma legenda "
                            f"({fragmento!r}){': ' + url_row if url_row else ''}; nada enviado",
                            "duplicado_encontrado")
    with s:
        s.navegar(FACEBOOK_HOME_URL)
        _checar_login_facebook(s)
        _checar_conta_facebook(s, conta_esperada, dormir=dormir)

        # --- home: snapshot de posts existentes (anti-duplicata + diff pós-post) ---
        dup = s.avaliar(_JS_FB_DUP % json.dumps(fragmento, ensure_ascii=False), timeout=20)
        if isinstance(dup, list) and dup:
            url_dup = str((dup[0] or {}).get("href") or "") if isinstance(dup[0], dict) else ""
            raise _erro(f"duplicado_encontrado: já existe post com fragmento da legenda "
                        f"({fragmento!r}) na home{': ' + url_dup if url_dup else ''}; nada enviado",
                        "duplicado_encontrado")
        antes = s.avaliar(_JS_FB_POSTS_ANTES, timeout=15)
        posts_antes = [str(x) for x in antes] if isinstance(antes, list) else []
        # Diff reforçado: snapshot vivo + índice (estado) — URL nova tem
        # que estar fora dos DOIS (captura pós-post sem depender só do DOM).
        def _chave_fb_id(u: str) -> str:
            m = FACEBOOK_REEL_RE.search(str(u or ""))
            if m:
                return f"reel/{m.group(1)}"
            m = FACEBOOK_WATCH_RE.search(str(u or ""))
            if m:
                return f"watch/{m.group(1)}"
            return str(u or "").split("?")[0]

        for u in posts_indice:
            chave = _chave_fb_id(u)
            if chave and chave not in posts_antes:
                posts_antes.append(chave)

        # --- composer: "Photo/video" (ou a caixa "What's on your mind...") ---
        snap = s.snapshot(find="Photo/video")
        _checar_login_facebook(s)
        ref_pv = _ref_por_rotulo(snap, ("Photo/video", "Foto/vídeo"))
        if ref_pv:
            s.click(ref=ref_pv)
        else:
            ref_caixa = _ref_por_rotulo(s.snapshot(), ("What's on your mind", "No que você está pensando"))
            if ref_caixa:
                s.click(ref=ref_caixa)
            else:
                raise _erro("composer_nao_encontrado: 'Photo/video' não apareceu na home logada do Facebook; "
                            "nada enviado (confira a tela)", "composer_nao_encontrado")
        if not _esperar_facebook(s, _JS_FB_COMPOSER, timeout_s=upload_timeout_s, poll_s=poll_s,
                                 dormir=dormir, rotulo="composer", checar_auth=_checar):
            _checar(s)
            raise _erro("composer_nao_abriu: editor do Facebook não apareceu após 'Photo/video'; "
                        "nada enviado (confira a tela antes de repetir)", "composer_nao_abriu")

        # --- upload pelo input de arquivo do composer (cópia em Temp) ---
        snap = s.snapshot()
        _checar_login_facebook(s)
        ref_sel = _ref_por_rotulo(snap, ("Add photos/videos", "Adicionar fotos/vídeos", "Add photo/video"))
        # O seletor do input (provado na sonda) é o caminho principal: o
        # botão "Add photos/videos" pode não existir quando o upload já vem
        # direto do "Photo/video"; ref só quando o snapshot o expõe.
        try:
            s.upload(ref=None, selector='input[type="file"]', path=str(prep["path"]))
        except Exception:
            if not ref_sel:
                raise
            s.upload(ref=ref_sel, selector=None, path=str(prep["path"]))
        if not _esperar_facebook(s, _JS_FB_EDITOR, timeout_s=upload_timeout_s, poll_s=poll_s,
                                 dormir=dormir, rotulo="editor", checar_auth=_checar):
            _checar(s)
            raise _erro("upload_nao_confirmado: editor com a mídia não apareceu após o upload; "
                        "não publiquei (confira a tela antes de repetir)", "upload_nao_confirmado")

        # --- legenda: fill + readback exato (2 tentativas; fallback type real) ---
        caption_ok = False
        for _tent in range(2):
            snap = s.snapshot()
            ref_desc = _ref_por_rotulo(snap, ("What's on your mind", "No que você está pensando"))
            try:
                if ref_desc:
                    s.click(ref=ref_desc)
                s.fill(ref=ref_desc or None,
                       selector=None if ref_desc else '[contenteditable="true"][aria-label*="mind" i], [contenteditable="true"]',
                       value=legenda, force=True)
            except Exception:
                pass
            lido = s.avaliar(_JS_FB_LER_LEGENDA, timeout=15)
            if str(lido or "").strip() == legenda.strip():
                caption_ok = True
                break
            if ref_desc:
                try:
                    s.click(ref=ref_desc)
                    s.type(ref=ref_desc, text=legenda)
                except Exception:
                    pass
            lido = s.avaliar(_JS_FB_LER_LEGENDA, timeout=15)
            if str(lido or "").strip() == legenda.strip():
                caption_ok = True
                break
        if not caption_ok:
            raise _erro("caption_divergente: texto preenchido difere da legenda_curta "
                        f"(esperado={legenda[:120]!r}); não publiquei", "caption_divergente")

        # --- publicar 1x ("Post") e comprovar a URL viva nova ---
        # O snapshot escopado (<main>) não expõe o portal do dialog: o ref
        # pode não existir (provado ao vivo). Fallback: JS exato no dialog
        # ("Post"/"Publicar" sozinho, habilitado) — nunca substring do feed.
        snap = s.snapshot()
        ref_post = _ref_por_rotulo(snap, ("Post", "Publicar"))
        if ref_post:
            s.click(ref=ref_post)
        else:
            clicou = s.avaliar(
                """/*clippia-fb-postar:postar*/ (() => {
  const dlg = document.querySelector('[role="dialog"]') || document;
  const b = [...dlg.querySelectorAll('button, [role="button"]')]
    .find(x => /^(post|publicar)$/i.test((x.innerText || x.getAttribute('aria-label') || '').trim()));
  if (!b || b.disabled || b.getAttribute('aria-disabled') === 'true') return false;
  b.click();
  return true;
})()""", timeout=15)
            if not clicou:
                raise _erro("postar_nao_encontrado: botão 'Post' do composer não habilitou/encontrado; "
                            "não publiquei (confira a tela antes de repetir)", "postar_nao_encontrado")
        url_publica = ""

        def _match_fb_url(u: str):
            m = FACEBOOK_REEL_RE.search(u or "")
            if m:
                return m.group(1), (u.split("?")[0].rstrip("/") + "/")
            m = FACEBOOK_WATCH_RE.search(u or "")
            if m:
                return m.group(1), u.split("#")[0]
            return None, ""

        fim_pub = time.monotonic() + max(0.0, float(verify_timeout_s or 0))
        while True:
            _checar_login_facebook(s)
            cand = str(s.avaliar(
                _JS_FB_URL_PUBLICA % json.dumps(posts_antes, ensure_ascii=False),
                timeout=15) or "")
            _vid, _url = _match_fb_url(cand)
            if _vid:
                url_publica = _url
                break
            if time.monotonic() >= fim_pub:
                break
            dormir(max(0.01, float(poll_s or 0.5)))
        if not url_publica:
            # botão Postou/compôs e fechou: a URL nova na home/perfil é a prova
            try:
                _esperar_facebook(s, _JS_FB_PUBLICADO, timeout_s=min(15.0, float(verify_timeout_s or 0)),
                                  poll_s=poll_s, dormir=dormir, rotulo="publicado", checar_auth=_checar)
            except Exception:
                pass
            cand = str(s.avaliar(
                _JS_FB_URL_PUBLICA % json.dumps(posts_antes, ensure_ascii=False),
                timeout=15) or "")
            _vid, _url = _match_fb_url(cand)
            if _vid:
                url_publica = _url
        if not url_publica:
            raise _erro("publicacao_sem_evidencia: sem URL pública /reel/<id>/ (ou /watch/?v=) nova após o Post; "
                        "confira o Facebook antes de repetir (risco de duplicar)", "publicacao_sem_evidencia")
        video_id, url_publica = _match_fb_url(url_publica)

    return {
        "plataforma": "facebook",
        "url": url_publica,
        "video_id": video_id,
        "metodo": "browser",
        "origem": origem or ORIGEM,
        "browser": browser_id or str(getattr(s, "browser_id", "") or ""),
        "caption": legenda,
        "mp4_original": str(prep["original"]),
        "mp4_enviado": str(prep["path"]),
        "sha256_copia": prep["sha256"],
        "bytes_copia": prep["bytes"],
        "reencodado": prep["reencodado"],
        "anti_duplicata": {"metodo": "home_posts", "fragmento": fragmento},
    }


def publicar_instagram(mp4, legenda_curta: str, *, sessao=None, sessao_factory=None,
                       grupo: str = "", clip_label: str = "", conta_esperada: str = "", origem: str = "",
                       browser_id: str = "", titulo: str = "", indice_posts=None,
                       upload_timeout_s: float = 180.0, verify_timeout_s: float = 120.0,
                       poll_s: float = 1.0, dormir=None, temp_root=None, ffmpeg_runner=None,
                       checar_auth=None) -> dict:
    """Publica um MP4 como Reel no Instagram via browse (Edge pessoal).

    Fluxo (validado manualmente no C03, 2026-12-29): home logada -> "Criar novo"
    -> "Selecionar do computador" (upload da cópia em Temp) -> "Avançar" (Cortar)
    -> "Avançar" (Editar) -> legenda (fill + readback exato) -> "Compartilhar" ->
    "Reel compartilhado" -> URL viva ``/reel/<id>/`` conferida na página do post.
    Anti-duplicata antes do upload: varre os Reels do perfil pelo fragmento da legenda.
    """
    _checar = _checar_login_instagram if checar_auth is None else checar_auth
    legenda = str(legenda_curta or titulo or "")
    if not legenda.strip():
        raise _erro("caption vazia (legenda_curta do post.yaml) para o Instagram; nada enviado", "caption_vazia")
    dormir = dormir or SLEEP
    prep = preparar_mp4(mp4, temp_root=temp_root, ffmpeg_runner=ffmpeg_runner,
                        sufixo_reencode="ig49")
    browser_id = str(browser_id or "").strip()
    if sessao is None and sessao_factory is None:
        g = grupo or f"instagram-{_slug(clip_label or prep['original'].stem)}"
        sessao_factory = lambda: BrowseBridgeSessao(grupo=g, browser_id=browser_id)
    if sessao is not None:
        s = sessao
        da_sessao = str(getattr(s, "browser_id", "") or "").strip()
        if browser_id and da_sessao and da_sessao.lower() != browser_id.lower():
            raise _erro(f"browser_errado: sessão aberta no browser {da_sessao!r}, não no "
                        f"configurado {browser_id!r}; nada enviado", "browser_errado")
    else:
        try:
            s = sessao_factory()
        except Exception as e:
            if str(getattr(e, "codigo", "") or "") == "browser_errado" or "browser_errado" in str(e):
                raise _erro(str(e)[:400], "browser_errado") from e
            raise
    fragmento = legenda.strip()[:60]
    handle = str(conta_esperada or "").strip().lstrip("@").lower()
    # Request/estado primeiro: o índice da campanha (posts.yaml: job +
    # post-state + ledger CR) barra a repostagem por legenda/ID ANTES de
    # qualquer leitura de DOM; o DOM do perfil segue como confirmação.
    reels_indice: list[str] = []
    if indice_posts:
        def _norm_txt(x):
            return re.sub(r"\s+", " ", str(x or "").strip().lower())
        frag_norm = _norm_txt(fragmento)
        for row in indice_posts:
            if not isinstance(row, dict):
                continue
            if str(row.get("platform") or "").strip().lower() != "instagram":
                continue
            url_row = str(row.get("url") or "")
            if url_row:
                reels_indice.append(url_row)
            titulo_row = _norm_txt(row.get("title") or row.get("caption") or row.get("legenda") or "")
            if titulo_row and frag_norm and titulo_row.startswith(frag_norm[:40]):
                raise _erro(f"duplicado_encontrado: índice já tem Reel com a mesma legenda "
                            f"({fragmento!r}){': ' + url_row if url_row else ''}; nada enviado",
                            "duplicado_encontrado")
    with s:
        s.navegar(INSTAGRAM_HOME_URL)
        _checar_login_instagram(s)
        _checar_conta_instagram(s, handle, dormir=dormir)

        # --- perfil: snapshot de Reels existentes (anti-duplicata + diff pós-post) ---
        perfil_url = f"https://www.instagram.com/{handle}/" if handle else INSTAGRAM_HOME_URL
        if handle:
            s.navegar(perfil_url)
            _checar_login_instagram(s)
            dup = s.avaliar(_JS_IG_DUP % json.dumps(fragmento, ensure_ascii=False), timeout=20)
            if isinstance(dup, list) and dup:
                url_dup = str((dup[0] or {}).get("href") or "") if isinstance(dup[0], dict) else ""
                raise _erro(f"duplicado_encontrado: já existe Reel com fragmento da legenda "
                            f"({fragmento!r}) no perfil{': ' + url_dup if url_dup else ''}; nada enviado",
                            "duplicado_encontrado")
            antes = s.avaliar(_JS_IG_REELS_ANTES, timeout=15)
            reels_antes = [str(x) for x in antes] if isinstance(antes, list) else []
            # Diff reforçado: snapshot vivo + índice (estado) — URL nova tem
            # que estar fora dos DOIS (captura pós-post sem depender só do DOM).
            for u in reels_indice:
                limpa = u.split("?")[0]
                if limpa and limpa not in reels_antes:
                    reels_antes.append(limpa)
        else:
            reels_antes = list(reels_indice)

        # volta à home e abre o diálogo de criação ("Criar novo" -> "Postar")
        s.navegar(INSTAGRAM_HOME_URL)
        _checar_login_instagram(s)
        snap = s.snapshot(find="Postar")
        _checar_login_instagram(s)
        # A nave lateral logada expõe "Postar" (ícone SVG, sem texto "Criar novo"
        # no DOM; validado ao vivo): clica nele e o diálogo abre direto. RÓTULO
        # EXATO aqui é obrigatório: o passe substring de _ref_por_rotulo casa
        # "Re**postar**" do feed (provado ao vivo no diag-ig-flow) e clicaria no
        # botão errado. O "Criar novo" textual (menu) entra como fallback exato.
        def _ref_exato(texto_snap, rotulos):
            baixos = [str(r).lower() for r in rotulos]
            achados = []
            for linha in str(texto_snap or "").splitlines():
                if _rotulo_da_linha(linha) in baixos:
                    m = re.search(r"\[ref=([^\s\]]+)\]", linha) or re.search(r"ref=(\S+)", linha)
                    if m:
                        achados.append(m.group(1).strip().strip('"'))
            return achados[-1] if achados else ""

        ref_criar = (_ref_exato(snap, ("Postar", "Post"))
                     or _ref_exato(snap, ("Criar novo", "Create new"))
                     or _ref_por_rotulo(snap, ("Criar novo", "Create new")))
        # A nave lateral é ícone SVG (aria-label Postar/Post) sem texto no DOM:
        # o snapshot escopado em <main> nem sempre a expõe. Seletor CSS ancorado
        # no ícone é o caminho provado ao vivo (diag-ig-postar); snapshot é o
        # fallback quando o ref existe.
        if ref_criar:
            s.click(ref=ref_criar)
        else:
            clicou = False
            for sel_postar in ('a:has(svg[aria-label="Postar"])', 'a:has(svg[aria-label="Post"])'):
                try:
                    s.click(selector=sel_postar)
                    clicou = True
                    break
                except Exception:
                    continue
            if not clicou:
                raise _erro("criar_nao_encontrado: botão 'Postar'/'Criar novo' não apareceu na home logada do Instagram; "
                            "nada enviado (confira a tela)", "criar_nao_encontrado")
        snap = s.snapshot()
        ref_postar = _ref_exato(snap, ("Postar", "Post"))
        if ref_postar:
            s.click(ref=ref_postar)
        if not _esperar_ig(s, _JS_IG_DIALOGO, timeout_s=upload_timeout_s, poll_s=poll_s,
                           dormir=dormir, rotulo="dialogo", checar_auth=_checar):
            _checar(s)
            raise _erro("dialogo_nao_abriu: seletor de mídia do Instagram não apareceu após 'Criar novo'; "
                        "nada enviado (confira a tela antes de repetir)", "dialogo_nao_abriu")

        # --- upload pelo "Selecionar do computador" do diálogo ---
        snap = s.snapshot()
        _checar_login_instagram(s)
        ref_sel = _ref_por_rotulo(snap, ("Selecionar do computador", "Select from computer"))
        s.upload(ref=ref_sel or None,
                 selector=None if ref_sel else 'input[type="file"][accept*="video"]',
                 path=str(prep["path"]))
        if not _esperar_ig(s, _JS_IG_EDITAR, timeout_s=upload_timeout_s, poll_s=poll_s,
                           dormir=dormir, rotulo="editar", checar_auth=_checar):
            _checar(s)
            raise _erro("upload_nao_confirmado: tela de edição do Reel não apareceu após o upload; "
                        "não publiquei (confira a tela antes de repetir)", "upload_nao_confirmado")

        # Cortar -> Editar -> Editar -> Novo reel (Avançar até a legenda;
        # validado ao vivo: 3 cliques até "Novo reel" — laço com folga)
        for _passo in range(5):
            snap = s.snapshot()
            ref_avancar = _ref_por_rotulo(snap, ("Avançar", "Next"))
            ref_legenda = _ref_por_rotulo(snap, ("Adicione uma legenda", "Add a caption"))
            if ref_legenda:
                break
            if not ref_avancar:
                raise _erro("avancar_nao_encontrado: botão 'Avançar' sumiu antes da legenda; "
                            "não publiquei (confira a tela)", "avancar_nao_encontrado")
            s.click(ref=ref_avancar)
            dormir(max(0.01, float(poll_s or 0.5)))
        else:
            raise _erro("legenda_nao_encontrada: campo de legenda não apareceu após os avanços; "
                        "não publiquei (confira a tela)", "legenda_nao_encontrada")

        # --- legenda: fill + readback exato (2 tentativas; fallback type real) ---
        caption_ok = False
        for _tent in range(2):
            snap = s.snapshot()
            ref_desc = _ref_por_rotulo(snap, ("Adicione uma legenda", "Add a caption"))
            try:
                if ref_desc:
                    s.click(ref=ref_desc)
                s.fill(ref=ref_desc or None,
                       selector=None if ref_desc else '[contenteditable="true"][aria-label*="legenda" i]',
                       value=legenda, force=True)
            except Exception:
                pass
            lido = s.avaliar(_JS_IG_LER_LEGENDA, timeout=15)
            if str(lido or "").strip() == legenda.strip():
                caption_ok = True
                break
            if ref_desc:
                try:
                    s.click(ref=ref_desc)
                    s.type(ref=ref_desc, text=legenda)
                except Exception:
                    pass
            lido = s.avaliar(_JS_IG_LER_LEGENDA, timeout=15)
            if str(lido or "").strip() == legenda.strip():
                caption_ok = True
                break
        if not caption_ok:
            raise _erro("caption_divergente: texto preenchido difere da legenda_curta "
                        f"(esperado={legenda[:120]!r}); não publiquei", "caption_divergente")

        # --- compartilhar 1x e comprovar a URL viva na página do Reel ---
        if not _esperar_ig(s, _JS_IG_SHARE_PRONTO, timeout_s=upload_timeout_s, poll_s=poll_s,
                           dormir=dormir, rotulo="share-pronto", checar_auth=_checar):
            _checar(s)
            raise _erro("upload_nao_confirmado: botão Compartilhar não habilitou após o upload; "
                        "não publiquei (confira a tela antes de repetir)", "upload_nao_confirmado")
        _clicar_por_rotulo(s, ("Compartilhar", "Share"))
        url_publica = ""
        fim_pub = time.monotonic() + max(0.0, float(verify_timeout_s or 0))
        def _url_canonica():
            return str(s.avaliar(
                _JS_IG_URL_CANONICA % (json.dumps(reels_antes, ensure_ascii=False),
                                       json.dumps(handle, ensure_ascii=False)),
                timeout=15) or "")

        while True:
            _checar_login_instagram(s)
            cand = str(s.avaliar(
                _JS_IG_URL_PUBLICA % (json.dumps(reels_antes, ensure_ascii=False),
                                      json.dumps(handle, ensure_ascii=False)),
                timeout=15) or "")
            if not INSTAGRAM_REEL_RE.search(cand):
                cand = _url_canonica()
            m = INSTAGRAM_REEL_RE.search(cand)
            if m:
                url_publica = cand.split("?")[0]
                break
            if time.monotonic() >= fim_pub:
                break
            dormir(max(0.01, float(poll_s or 0.5)))
        if not url_publica:
            # o diálogo fecha e a página do Reel é a prova mais confiável
            if handle and INSTAGRAM_REEL_RE.search(url_publica or "") is None:
                s.navegar(perfil_url)
                _checar_login_instagram(s)
                cand = str(s.avaliar(
                    _JS_IG_URL_PUBLICA % (json.dumps(reels_antes, ensure_ascii=False),
                                          json.dumps(handle, ensure_ascii=False)),
                    timeout=15) or "")
                if not INSTAGRAM_REEL_RE.search(cand):
                    cand = _url_canonica()
                if INSTAGRAM_REEL_RE.search(cand):
                    url_publica = cand.split("?")[0]
        if not url_publica:
            raise _erro("publicacao_sem_evidencia: sem URL pública /reel/<id>/ após o Compartilhar; "
                        "confira o Instagram antes de repetir (risco de duplicar)", "publicacao_sem_evidencia")
        video_id = INSTAGRAM_REEL_RE.search(url_publica).group(1)

    return {
        "plataforma": "instagram",
        "url": url_publica,
        "video_id": video_id,
        "metodo": "browser",
        "origem": origem or ORIGEM,
        "browser": browser_id or str(getattr(s, "browser_id", "") or ""),
        "caption": legenda,
        "mp4_original": str(prep["original"]),
        "mp4_enviado": str(prep["path"]),
        "sha256_copia": prep["sha256"],
        "bytes_copia": prep["bytes"],
        "reencodado": prep["reencodado"],
        "anti_duplicata": {"metodo": "perfil_reels", "fragmento": fragmento},
    }


# ---------------------------------------------------------------- JS do YouTube
_JS_YT_LOGIN = """/*clippia-yt-login:login*/ (() => {
  const h = location.href || '';
  const loginPage = /\\/accounts\\.|\\/signin|\\/login/i.test(h)
    || !!document.querySelector('input[type="password"]');
  return {login: loginPage, href: h};
})()"""

# Canal logado: id UC... da URL do Studio (canal/<id>) ou, fora dele, o handle
# do link de perfil. Sem os dois = '' (fail-closed no Python). NUNCA o id de
# outro canal da página (recomendações não têm /channel/UC na URL principal).
_JS_YT_CONTA = """/*clippia-yt-conta:conta*/ (() => {
  const m = location.href.match(/\\/channel\\/(UC[\\w-]+)/);
  if (m) return m[1];
  const h = (document.querySelector('link[rel="canonical"]') || {}).href || '';
  const cm = h.match(/\\/channel\\/(UC[\\w-]+)/);
  if (cm) return cm[1];
  const hm = h.match(/youtube\\.com\\/@([\\w.-]+)/);
  if (hm) return hm[1].toLowerCase();
  return '';
})()"""

# Diálogo de envio aberto ("Arraste e solte os arquivos..." + input de arquivo).
_JS_YT_DIALOGO = """/*clippia-yt-dialogo:dialogo*/ (() => {
  const d = document.querySelector('[role="dialog"]');
  if (!d) return false;
  if (d.querySelector('input[type="file"]')) return true;
  const deep = (sel, root, depth) => { root = root || document; depth = depth || 0; if (depth > 8) return []; let out = []; try { out = [...root.querySelectorAll(sel)]; } catch (e) {} if (root.shadowRoot) out.push(...deep(sel, root.shadowRoot, depth + 1)); for (const el of root.querySelectorAll('*')) { if (el.shadowRoot) out.push(...deep(sel, el.shadowRoot, depth + 1)); } return out; };
  if (deep('input[type="file"]', d).length > 0) return true;
  return !!document.querySelector('input[type="file"]');
})()"""

# Tela de detalhes pronta (título editável presente após o upload iniciar).
# O wizard vive em shadow DOM (ytcp-uploads-dialog): busca profunda a partir
# do diálogo (fallback: documento inteiro).
_JS_YT_DETALHES = """/*clippia-yt-detalhes:detalhes*/ (() => {
  const deep = (sel, root, depth) => { root = root || document; depth = depth || 0; if (depth > 8) return []; let out = []; try { out = [...root.querySelectorAll(sel)]; } catch (e) {} if (root.shadowRoot) out.push(...deep(sel, root.shadowRoot, depth + 1)); for (const el of root.querySelectorAll('*')) { if (el.shadowRoot) out.push(...deep(sel, el.shadowRoot, depth + 1)); } return out; };
  const raiz = document;
  return deep('#textbox[aria-label*="título" i], [aria-label*="título que descreva" i]', raiz).length > 0;
})()"""

# Título atual do textbox (contenteditable) — readback exato.
_JS_YT_LER_TITULO = """/*clippia-yt-ler-titulo:ler-titulo*/ (() => {
  const deep = (sel, root, depth) => { root = root || document; depth = depth || 0; if (depth > 8) return []; let out = []; try { out = [...root.querySelectorAll(sel)]; } catch (e) {} if (root.shadowRoot) out.push(...deep(sel, root.shadowRoot, depth + 1)); for (const el of root.querySelectorAll('*')) { if (el.shadowRoot) out.push(...deep(sel, el.shadowRoot, depth + 1)); } return out; };
  const raiz = document;
  const el = deep('[aria-label*="título que descreva" i]', raiz)[0];
  if (!el) return '';
  return (el.value ?? el.innerText ?? '').trim();
})()"""

# Descrição atual — readback exato.
_JS_YT_LER_DESCRICAO = """/*clippia-yt-ler-descricao:ler-descricao*/ (() => {
  const deep = (sel, root, depth) => { root = root || document; depth = depth || 0; if (depth > 8) return []; let out = []; try { out = [...root.querySelectorAll(sel)]; } catch (e) {} if (root.shadowRoot) out.push(...deep(sel, root.shadowRoot, depth + 1)); for (const el of root.querySelectorAll('*')) { if (el.shadowRoot) out.push(...deep(sel, el.shadowRoot, depth + 1)); } return out; };
  const raiz = document;
  const el = deep('[aria-label*="Fale sobre seu vídeo" i]', raiz)[0]
    || deep('ytcp-mention-textbox[aria-label*="descri" i], #textbox[aria-label*="descri" i], div[aria-label*="Fale sobre" i]', raiz)[0];
  if (!el) return '';
  return (el.value ?? el.innerText ?? '').trim();
})()"""

# Rádio "Não é conteúdo para crianças" marcado (checked).
_JS_YT_KIDS = """/*clippia-yt-kids:kids*/ (() => {
  const deep = (sel, root, depth) => { root = root || document; depth = depth || 0; if (depth > 8) return []; let out = []; try { out = [...root.querySelectorAll(sel)]; } catch (e) {} if (root.shadowRoot) out.push(...deep(sel, root.shadowRoot, depth + 1)); for (const el of root.querySelectorAll('*')) { if (el.shadowRoot) out.push(...deep(sel, el.shadowRoot, depth + 1)); } return out; };
  const raiz = document;
  const radios = deep('ytd-radio-button, input[type="radio"], [role="radio"]', raiz);
  const nao = radios.find(r => /não é conteúdo para crianças|not made for kids/i.test((r.getAttribute('aria-label') || r.innerText || '')));
  if (!nao) return '';
  return (nao.checked || nao.getAttribute('aria-checked') === 'true' || (nao.firstElementChild && nao.firstElementChild.getAttribute && nao.firstElementChild.getAttribute('aria-checked') === 'true')) ? 'nao' : '';
})()"""

# Verificações concluídas (aba Verificações do wizard).
_JS_YT_CHECKS_OK = """/*clippia-yt-checks-ok:checks-ok*/ (() => {
  const t = document.body.innerText || '';
  return /verificações concluídas|checks complete/i.test(t);
})()"""

# "Vídeo publicado" visível (confirmação do wizard após Publicar).
_JS_YT_PUBLICADO = """/*clippia-yt-publicado:publicado*/ (() => {
  const t = document.body.innerText || '';
  return /vídeo publicado|video published/i.test(t);
})()"""

# Títulos já existentes na lista de conteúdo (aba Shorts/Vídeos) — anti-duplicata.
# A lista do Studio é web-component (ytcp-video-row em shadow DOM): travessia
# profunda de shadow roots, senão o anti-duplicata enxerga lista vazia.
_JS_YT_TITULOS = """/*clippia-yt-titulos:titulos*/ (() => {
  const deep = (sel, root, depth) => { root = root || document; depth = depth || 0; if (depth > 8) return []; let out = []; try { out = [...root.querySelectorAll(sel)]; } catch (e) {} if (root.shadowRoot) out.push(...deep(sel, root.shadowRoot, depth + 1)); for (const el of root.querySelectorAll('*')) { if (el.shadowRoot) out.push(...deep(sel, el.shadowRoot, depth + 1)); } return out; };
  const rows = deep('ytcp-video-row, tr, [role="row"]');
  const out = [];
  for (const r of rows) {
    const txt = (r.innerText || '').replace(/\\s+/g, ' ').trim();
    if (txt) out.push(txt.slice(0, 220));
  }
  return out.slice(0, 50);
})()"""

# Anti-duplicata: busca o fragmento do título nos títulos já listados (shadow DOM incluso).
_JS_YT_DUP = """/*clippia-yt-dup:dup*/ (() => {
  const f = %s;
  const deep = (sel, root, depth) => { root = root || document; depth = depth || 0; if (depth > 8) return []; let out = []; try { out = [...root.querySelectorAll(sel)]; } catch (e) {} if (root.shadowRoot) out.push(...deep(sel, root.shadowRoot, depth + 1)); for (const el of root.querySelectorAll('*')) { if (el.shadowRoot) out.push(...deep(sel, el.shadowRoot, depth + 1)); } return out; };
  const rows = deep('ytcp-video-row, tr, [role="row"]');
  const hits = rows.map(r => {
    const as = deep('a[href]', r).map(a => a.href || '');
    const href = as.find(h => /\\/video\\/[\\w-]+\\/edit|\\/shorts\\/[\\w-]+|watch\\?v=[\\w-]+/.test(h)) || as[0] || '';
    return {href: href, text: ((r.innerText || '') + '').replace(/\\s+/g, ' ').slice(0, 220)};
  }).filter(x => x.text.includes(f)).slice(0, 3);
  return hits;
})()"""

# IDs de vídeos já existentes na lista ANTES do upload (snapshot p/ o diff pós-post).
# Na lista, o id vem dos links /video/<id>/edit|comments dentro das linhas (shadow DOM).
_JS_YT_IDS_ANTES = """/*clippia-yt-ids-antes:ids-antes*/ (() => {
  const deep = (sel, root, depth) => { root = root || document; depth = depth || 0; if (depth > 8) return []; let out = []; try { out = [...root.querySelectorAll(sel)]; } catch (e) {} if (root.shadowRoot) out.push(...deep(sel, root.shadowRoot, depth + 1)); for (const el of root.querySelectorAll('*')) { if (el.shadowRoot) out.push(...deep(sel, el.shadowRoot, depth + 1)); } return out; };
  const hrefs = deep('a[href]').map(a => a.href || '')
    .filter(h => /\\/video\\/[\\w-]+\\/(edit|comments)|\\/shorts\\/[\\w-]+|watch\\?[^#]*v=[\\w-]+/.test(h));
  const ids = hrefs.map(h => { const m = h.match(/\\/video\\/([\\w-]+)\\//) || h.match(/shorts\\/([\\w-]+)/) || h.match(/v=([\\w-]+)/); return m ? m[1] : ''; }).filter(Boolean);
  return [...new Set(ids)].slice(0, 50);
})()"""

# URL pública nova: /shorts/<id> (ou watch?v=<id>) FORA do snapshot anterior.
_JS_YT_URL_PUBLICA = """/*clippia-yt-url-publica:url-publica*/ (() => {
  const antes = new Set(%s);
  const deep = (sel, root, depth) => { root = root || document; depth = depth || 0; if (depth > 8) return []; let out = []; try { out = [...root.querySelectorAll(sel)]; } catch (e) {} if (root.shadowRoot) out.push(...deep(sel, root.shadowRoot, depth + 1)); for (const el of root.querySelectorAll('*')) { if (el.shadowRoot) out.push(...deep(sel, el.shadowRoot, depth + 1)); } return out; };
  const hrefs = deep('a[href]').map(a => a.href || '')
    .filter(h => /youtube\\.com\\/(shorts\\/[\\w-]+|watch\\?[^#]*v=[\\w-]+)/.test(h));
  for (const h of hrefs) {
    const clean = h.split('?')[0].split('&')[0];
    const m = clean.match(/shorts\\/([\\w-]+)/) || clean.match(/v=([\\w-]+)/);
    if (!m || antes.has(m[1])) continue;
    return h.split('?feature=share')[0].split('&')[0];
  }
  return '';
})()"""


def mensagem_login_youtube() -> str:
    return ("login_necessario: sessão não logada no YouTube Studio no Edge pessoal via "
            "extensão browse, no browser configurado do grupo (se houver `youtube_browsers`/"
            "`posting_profiles` no settings); faça login no YouTube Studio nesse browser e rode "
            "a postagem de novo (nada foi enviado; sem fallback p/ outro browser)")


def _checar_login_youtube(sessao) -> None:
    try:
        href = str(sessao.href() or "")
    except Exception:
        href = ""
    if "/accounts." in href.lower() or "signin" in href.lower() or "/login" in href.lower():
        raise _erro(mensagem_login_youtube(), "login_necessario")
    try:
        res = sessao.avaliar(_JS_YT_LOGIN, timeout=15)
    except Exception:
        return
    if isinstance(res, dict) and res.get("login"):
        raise _erro(mensagem_login_youtube(), "login_necessario")
    if res is True:
        raise _erro(mensagem_login_youtube(), "login_necessario")


def _checar_conta_youtube(sessao, conta_esperada: str, *, tentativas: int = 6, dormir=None,
                          espera_s: float = 0.5) -> None:
    """Trava do workspace no YT: canal LOGADO tem que ser o do grupo (fail-closed).

    Compara normalizado: id UC... (case-sensitive) ou @handle (case-insensitive).
    Vazio repete até `tentativas` (SPA carregando); lido diferente ou vazio ao fim
    = `conta_errada` (fail-closed, nada enviado)."""
    esperada = str(conta_esperada or "").strip().lstrip("@")
    if not esperada:
        return
    dormir = dormir or SLEEP
    lida = ""
    for i in range(max(1, int(tentativas))):
        try:
            lida = str(sessao.avaliar(_JS_YT_CONTA, timeout=15) or "").strip()
        except Exception:
            lida = ""
        if lida:
            break
        if i + 1 < max(1, int(tentativas)):
            dormir(max(0.01, float(espera_s or 0.5)))
    def _norm(v: str) -> str:
        v = str(v or "").strip().lstrip("@")
        return v.lower() if not v.startswith("UC") else v
    if _norm(lida) == _norm(esperada):
        return
    # Handle declarado (handles.youtube) x ID UC... lido no Studio (ou o
    # inverso): resolve o handle na página pública do canal (canonical traz
    # /channel/UC...) e compara por ID. Sem resolução batendo = fail-closed.
    def _resolver_handle(handle: str) -> str:
        try:
            sessao.navegar(f"https://www.youtube.com/@{handle.lstrip('@')}")
            return str(sessao.avaliar(_JS_YT_CONTA, timeout=15) or "").strip()
        except Exception:
            return ""
    resolvida_lida = _resolver_handle(lida) if lida and not lida.startswith("UC") else lida
    resolvida_esperada = (_resolver_handle(esperada)
                          if esperada and not esperada.startswith("UC") else esperada)
    if (resolvida_lida and resolvida_esperada
            and (resolvida_lida.startswith("UC") or resolvida_esperada.startswith("UC"))
            and _norm(resolvida_lida) == _norm(resolvida_esperada)):
        return
    raise _erro(f"conta_errada: canal YouTube logado é {lida or '?'} mas o workspace espera "
                f"{esperada}; nada enviado (troque o perfil logado no navegador)", "conta_errada")


def _esperar_yt(sessao, js: str, *, timeout_s: float, poll_s: float, dormir, rotulo: str,
                checar_auth=None) -> object:
    """Espera do YouTube: mesmo laço, com a auth DO YouTube."""
    fim = time.monotonic() + max(0.0, float(timeout_s or 0))
    checar = checar_auth or _checar_login_youtube
    while True:
        checar(sessao)
        val = sessao.avaliar(js, timeout=15)
        if val:
            return val
        if time.monotonic() >= fim:
            return val
        dormir(max(0.01, float(poll_s or 0.5)))


def publicar_youtube(mp4, legenda_curta: str, *, titulo: str = "", sessao=None, sessao_factory=None,
                     grupo: str = "", clip_label: str = "", conta_esperada: str = "", origem: str = "",
                     browser_id: str = "", studio_url: str = "",
                     upload_timeout_s: float = 300.0, verify_timeout_s: float = 180.0,
                     poll_s: float = 1.0, dormir=None, temp_root=None, ffmpeg_runner=None,
                     checar_auth=None) -> dict:
    """Publica um MP4 no YouTube (Shorts quando vertical/curto) via Studio/browse.

    Fluxo (validado manualmente no C03, 2026-12-29): lista de conteúdo do canal
    declarado -> "Enviar vídeos" -> "Selecionar arquivos" (upload da cópia em
    Temp) -> detalhes (título + descrição com readback exato dos dois) ->
    "Não é conteúdo para crianças" -> Verificações concluídas -> Visibilidade
    "Público" -> "Publicar" -> "Vídeo publicado" -> URL viva
    ``youtube.com/shorts/<id>`` confirmada contra o snapshot pré-upload de ids.
    Título default = primeira linha da legenda (<=100 chars); sem título válido,
    falha fechada ANTES de qualquer upload (o Studio exige título).
    """
    _checar = _checar_login_youtube if checar_auth is None else checar_auth
    legenda = str(legenda_curta or "")
    if not legenda.strip():
        raise _erro("caption vazia (legenda_curta do post.yaml) para o YouTube; nada enviado", "caption_vazia")
    titulo_final = str(titulo or "").strip() or legenda.strip().splitlines()[0][:100].strip()
    if not titulo_final:
        raise _erro("titulo vazio para o YouTube (sem titulo nem primeira linha da legenda); nada enviado", "titulo_vazio")
    dormir = dormir or SLEEP
    prep = preparar_mp4(mp4, temp_root=temp_root, ffmpeg_runner=ffmpeg_runner,
                        sufixo_reencode="yt49")
    browser_id = str(browser_id or "").strip()
    if sessao is None and sessao_factory is None:
        g = grupo or f"youtube-{_slug(clip_label or prep['original'].stem)}"
        sessao_factory = lambda: BrowseBridgeSessao(grupo=g, browser_id=browser_id)
    if sessao is not None:
        s = sessao
        da_sessao = str(getattr(s, "browser_id", "") or "").strip()
        if browser_id and da_sessao and da_sessao.lower() != browser_id.lower():
            raise _erro(f"browser_errado: sessão aberta no browser {da_sessao!r}, não no "
                        f"configurado {browser_id!r}; nada enviado", "browser_errado")
    else:
        try:
            s = sessao_factory()
        except Exception as e:
            if str(getattr(e, "codigo", "") or "") == "browser_errado" or "browser_errado" in str(e):
                raise _erro(str(e)[:400], "browser_errado") from e
            raise
    fragmento = titulo_final.strip()[:60]
    canal = str(conta_esperada or "").strip().lstrip("@")
    studio = str(studio_url or "").strip() or (
        f"https://studio.youtube.com/channel/{canal}/videos/upload" if canal.startswith("UC")
        else "https://studio.youtube.com/")
    with s:
        s.navegar(studio)
        _checar_login_youtube(s)
        _checar_conta_youtube(s, canal, dormir=dormir)

        # --- lista de conteúdo: snapshot de ids + anti-duplicata por título ---
        s.navegar(studio)
        _checar_login_youtube(s)
        dup = s.avaliar(_JS_YT_DUP % json.dumps(fragmento, ensure_ascii=False), timeout=20)
        if isinstance(dup, list) and dup:
            url_dup = str((dup[0] or {}).get("href") or "") if isinstance(dup[0], dict) else ""
            raise _erro(f"duplicado_encontrado: já existe vídeo/Short com fragmento do título "
                        f"({fragmento!r}) no canal{': ' + url_dup if url_dup else ''}; nada enviado",
                        "duplicado_encontrado")
        antes = s.avaliar(_JS_YT_IDS_ANTES, timeout=15)
        ids_antes = [str(x) for x in antes] if isinstance(antes, list) else []

        # --- "Enviar vídeos" -> diálogo -> upload da cópia ---
        snap = s.snapshot()
        _checar_login_youtube(s)
        ref_enviar = _ref_por_rotulo(snap, ("Enviar vídeos", "Upload videos"))
        if not ref_enviar:
            raise _erro("enviar_nao_encontrado: botão 'Enviar vídeos' não apareceu na lista de conteúdo; "
                        "nada enviado (confira a tela)", "enviar_nao_encontrado")
        s.click(ref=ref_enviar)
        if not _esperar_yt(s, _JS_YT_DIALOGO, timeout_s=upload_timeout_s, poll_s=poll_s,
                           dormir=dormir, rotulo="dialogo", checar_auth=_checar):
            _checar(s)
            raise _erro("dialogo_nao_abriu: seletor de arquivos do Studio não apareceu após 'Enviar vídeos'; "
                        "nada enviado (confira a tela antes de repetir)", "dialogo_nao_abriu")
        snap = s.snapshot()
        _checar_login_youtube(s)
        ref_sel = _ref_por_rotulo(snap, ("Selecionar arquivos", "Select files"))
        s.upload(ref=ref_sel or None,
                 selector=None if ref_sel else 'input[type="file"]',
                 path=str(prep["path"]))
        detalhes_ok = bool(_esperar_yt(s, _JS_YT_DETALHES, timeout_s=upload_timeout_s, poll_s=poll_s,
                                       dormir=dormir, rotulo="detalhes", checar_auth=_checar))
        if not detalhes_ok:
            # Fallback pelo snapshot (árvore acessível enxerga o textbox mesmo
            # quando o seletor JS não casa no web-component).
            try:
                snap_txt = str(s.snapshot() or "")
            except Exception:
                snap_txt = ""
            detalhes_ok = ("Adicione um título" in snap_txt or "Add a title" in snap_txt)
        if not detalhes_ok:
            _checar(s)
            raise _erro("upload_nao_confirmado: tela de detalhes do Studio não apareceu após o upload; "
                        "não publiquei (confira a tela antes de repetir)", "upload_nao_confirmado")

        # --- título + descrição: fill + readback exato dos dois ---
        def _preencher(rotulo: str, valor: str, ref_key: str) -> bool:
            snap = s.snapshot()
            ref = _ref_por_rotulo(snap, (rotulo,))
            try:
                if ref:
                    s.click(ref=ref)
                s.fill(ref=ref or None, selector=None,
                       value=valor, force=True)
            except Exception:
                pass
            lido = s.avaliar(_JS_YT_LER_TITULO if ref_key == "titulo" else _JS_YT_LER_DESCRICAO,
                             timeout=15)
            if str(lido or "").strip() == valor.strip():
                return True
            if ref:
                try:
                    s.click(ref=ref)
                    s.type(ref=ref, text=valor)
                except Exception:
                    pass
            lido = s.avaliar(_JS_YT_LER_TITULO if ref_key == "titulo" else _JS_YT_LER_DESCRICAO,
                             timeout=15)
            return str(lido or "").strip() == valor.strip()

        ok_titulo = _preencher(
            "Adicione um título que descreva o conteúdo do vídeo (insira uma @ para mencionar um canal)",
            titulo_final, "titulo")
        ok_desc = _preencher(
            "Fale sobre seu vídeo para os espectadores (mencione canais usando @)",
            legenda, "descricao")
        if not (ok_titulo and ok_desc):
            raise _erro("caption_divergente: título/descrição preenchidos diferem do esperado "
                        f"(titulo_ok={ok_titulo} descricao_ok={ok_desc}); não publiquei",
                        "caption_divergente")

        # --- público infantil: "Não é conteúdo para crianças" (família) ---
        snap = s.snapshot()
        ref_kids = _ref_por_rotulo(snap, ("Não é conteúdo para crianças", "No, it's not made for kids"))
        if ref_kids:
            s.click(ref=ref_kids)
        if str(s.avaliar(_JS_YT_KIDS, timeout=15) or "") != "nao":
            raise _erro("kids_nao_confirmado: rádio 'Não é conteúdo para crianças' não ficou marcado; "
                        "não publiquei (confira a tela)", "kids_nao_confirmado")

        # --- verificações: Avançar p/ a aba Verificações e esperar concluir
        # (gate fail-closed; o texto só aparece nesse passo do wizard) ---
        _clicar_por_rotulo(s, ("Avançar", "Next"))
        checks_ok = False
        fim_checks = time.monotonic() + max(0.0, float(verify_timeout_s or 0))
        while True:
            _checar(s)
            if s.avaliar(_JS_YT_CHECKS_OK, timeout=15):
                checks_ok = True
                break
            try:
                snap_txt = str(s.snapshot() or "")
            except Exception:
                snap_txt = ""
            if "Verificações concluídas" in snap_txt or "Checks complete" in snap_txt:
                checks_ok = True
                break
            if time.monotonic() >= fim_checks:
                break
            dormir(max(0.01, float(poll_s or 0.5)))
        if not checks_ok:
            _checar(s)
            raise _erro("verificacao_pendente: checks do Studio não concluíram no prazo; "
                        "não publiquei (confira a aba Verificações antes de repetir)",
                        "verificacao_pendente")

        # --- visibilidade pública + publicar 1x ---
        _clicar_por_rotulo(s, ("Avançar", "Next"))
        snap = s.snapshot()
        ref_vis = _ref_por_rotulo(snap, ("Visibilidade", "Visibility"))
        if ref_vis:
            s.click(ref=ref_vis)
            dormant = 0
            while dormant < 20:
                snap = s.snapshot()
                ref_pub_radio = _ref_por_rotulo(snap, ("Público", "Public"))
                if ref_pub_radio:
                    s.click(ref=ref_pub_radio)
                    break
                dormir(max(0.01, float(poll_s or 0.5)))
                dormant += 1
        _clicar_por_rotulo(s, ("Publicar", "Publish"))
        url_publica = ""
        video_id = ""
        fim_pub = time.monotonic() + max(0.0, float(verify_timeout_s or 0))
        while True:
            _checar_login_youtube(s)
            try:
                snap_pub = str(s.snapshot() or "")
            except Exception:
                snap_pub = ""
            publicado = (bool(s.avaliar(_JS_YT_PUBLICADO, timeout=15))
                         or "Vídeo publicado" in snap_pub or "Video published" in snap_pub)
            cand = str(s.avaliar(
                _JS_YT_URL_PUBLICA % json.dumps(ids_antes, ensure_ascii=False),
                timeout=15) or "")
            m = YOUTUBE_SHORTS_RE.search(cand) or YOUTUBE_WATCH_RE.search(cand)
            if publicado and m:
                # Fail-closed: se o snapshot da tela de conclusão expõe algum
                # link /shorts|watch, o ID aceito tem que ser um deles (um link
                # novo qualquer na página não vira evidência do nosso post).
                ids_snap = {mm.group(1) for mm in YOUTUBE_SHORTS_RE.finditer(snap_pub)}
                ids_snap |= {mm.group(1) for mm in YOUTUBE_WATCH_RE.finditer(snap_pub)}
                if ids_snap and m.group(1) not in ids_snap:
                    if time.monotonic() >= fim_pub:
                        break
                    dormir(max(0.01, float(poll_s or 0.5)))
                    continue
                video_id = m.group(1)
                url_publica = f"https://youtube.com/shorts/{video_id}" if "/shorts/" in cand else cand.split("?")[0]
                break
            if time.monotonic() >= fim_pub:
                break
            dormir(max(0.01, float(poll_s or 0.5)))
        if not url_publica:
            raise _erro("publicacao_sem_evidencia: sem URL pública /shorts/<id> (ou watch?v=<id>) "
                        "após o Publicar; confira o Studio antes de repetir (risco de duplicar)",
                        "publicacao_sem_evidencia")

    return {
        "plataforma": "youtube",
        "url": url_publica,
        "video_id": video_id,
        "metodo": "browser",
        "origem": origem or ORIGEM,
        "browser": browser_id or str(getattr(s, "browser_id", "") or ""),
        "caption": legenda,
        "titulo": titulo_final,
        "mp4_original": str(prep["original"]),
        "mp4_enviado": str(prep["path"]),
        "sha256_copia": prep["sha256"],
        "bytes_copia": prep["bytes"],
        "reencodado": prep["reencodado"],
        "anti_duplicata": {"metodo": "lista_conteudo_titulo", "fragmento": fragmento},
    }


def publicar_por_browser(plataforma: str, mp4, *, legenda: str = "", titulo: str = "", **kw) -> dict:
    """Interface genérica por plataforma. TikTok/X/Instagram/YouTube/Facebook implementados; demais = fallback nomeado."""
    pl = str(plataforma or "").strip().lower()
    if pl == "tiktok":
        return publicar_tiktok(mp4, legenda or titulo, **kw)
    if pl == "x":
        return publicar_x(mp4, legenda or titulo, **kw)
    if pl == "instagram":
        return publicar_instagram(mp4, legenda or titulo, **kw)
    if pl == "youtube":
        return publicar_youtube(mp4, legenda or titulo, titulo=titulo, **kw)
    if pl == "facebook":
        return publicar_facebook(mp4, legenda or titulo, **kw)
    raise BrowserFallbackNaoImplementado(pl)


# ---------------------------------------------------------------- roteamento
CODIGO_POSTIZ_AMBIGUO = "postiz_ambiguo"
_MARCAS_AMBIGUO = ("ambígua", "ambigua", "ambiguo", "não repetida", "nao repetida",
                   "não repetir", "nao repetir", "pode ter criado", "pode ter publicado")


def eh_ambiguo(resultado_ou_erro) -> bool:
    """True se o Postiz falhou de forma AMBÍGUA (pode ter criado): nunca repetir
    nem via Postiz nem via browser. Vale para exceção (codigo/mensagem) e para
    dict de resultado ({ok: False, ambiguo/codigo})."""
    codigo = str(getattr(resultado_ou_erro, "codigo", "") or "").lower()
    if "ambigu" in codigo or codigo == CODIGO_POSTIZ_AMBIGUO:
        return True
    if isinstance(resultado_ou_erro, dict):
        if resultado_ou_erro.get("ambiguo") is True:
            return True
        codigo = str(resultado_ou_erro.get("codigo") or "").lower()
        if "ambigu" in codigo:
            return True
        texto = f"{resultado_ou_erro.get('erro') or ''} {resultado_ou_erro.get('error') or ''}".lower()
    else:
        texto = str(resultado_ou_erro or "").lower()
    return bool(texto) and any(m in texto for m in _MARCAS_AMBIGUO)


def montar_plano_rota(plataformas, *, tiktok_browser: bool = True,
                      x_browser: bool = False, no_x_browser: bool = False,
                      instagram_browser: bool = False,
                      youtube_browser: bool = False,
                      facebook_browser: bool = False) -> dict:
    """plataforma -> método primário. TikTok vai ao browser (app Postiz não
    aprovado); X, Instagram, YouTube e Facebook vão ao browser SOMENTE com a
    flag ligada (grupo/campanha declara `x_browsers`/`instagram_browsers`/
    `youtube_browsers`/`facebook_browsers` ou `posting_profiles` no settings)
    e sem `--no-*-browser`; sem a flag, Postiz primeiro (browser só em
    fallback 1x em falha clara)."""
    def _metodo(pl: str) -> str:
        pl = str(pl)
        if pl == "tiktok" and tiktok_browser:
            return "browser"
        if pl == "x" and x_browser and not no_x_browser:
            return "browser"
        if pl == "instagram" and instagram_browser:
            return "browser"
        if pl == "youtube" and youtube_browser:
            return "browser"
        if pl == "facebook" and facebook_browser:
            return "browser"
        return "postiz"
    return {str(pl): _metodo(pl) for pl in (plataformas or [])}


def _normalizar_resultado(r, metodo: str) -> dict:
    if isinstance(r, dict):
        ok = r.get("ok", True) if "ok" in r else bool(r.get("url") or r.get("url_post") or r.get("releaseURL"))
        if eh_ambiguo(r):
            ok = False
        url = str(r.get("url") or r.get("url_post") or r.get("releaseURL") or "")
        out = {"metodo": metodo, "via": metodo, "ok": bool(ok), "url": url, "url_post": url,
               "erro": str(r.get("erro") or ""), "codigo": str(r.get("codigo") or ""),
               "origem": str(r.get("origem") or (ORIGEM if metodo.startswith("browser") else "")),
               "ambiguo": bool(eh_ambiguo(r)), "dados": r}
        return out
    return {"metodo": metodo, "via": metodo, "ok": r is not False, "url": "", "url_post": "",
            "erro": "", "codigo": "", "origem": ORIGEM if metodo.startswith("browser") else "",
            "ambiguo": False, "dados": r}


def _resultado_falha(metodo: str, erro: str, codigo: str = "", **extra) -> dict:
    return {"metodo": metodo, "via": metodo, "ok": False, "url": "", "url_post": "",
            "erro": str(erro)[:400], "codigo": str(codigo or ""),
            "origem": ORIGEM if metodo.startswith("browser") or metodo == "postiz_ambiguo" else "",
            **extra}


def _executar_uma(pl: str, *, postiz_fn, browser_fn, tiktok_browser: bool,
                  x_browser: bool = False, no_x_browser: bool = False,
                  instagram_browser: bool = False,
                  youtube_browser: bool = False,
                  facebook_browser: bool = False) -> dict:
    """Uma plataforma, dedupe estrito. Falha AMBÍGUA do Postiz => sem retry
    (nem Postiz, nem browser), resultado ``postiz_ambiguo`` nomeado."""
    pl = str(pl)
    if (pl == "tiktok" and tiktok_browser) or (pl == "x" and x_browser and not no_x_browser) \
            or (pl == "instagram" and instagram_browser) \
            or (pl == "youtube" and youtube_browser) \
            or (pl == "facebook" and facebook_browser):
        try:
            return _normalizar_resultado(browser_fn(pl), "browser")
        except Exception as e:
            return _resultado_falha("browser", str(e)[:300], getattr(e, "codigo", ""))
    falha_postiz, codigo_postiz = "", ""
    try:
        r = postiz_fn(pl)
        if eh_ambiguo(r):
            return _resultado_falha(
                CODIGO_POSTIZ_AMBIGUO,
                f"postiz_ambiguo:{pl}: criação ambígua no Postiz (pode ter criado); "
                f"NÃO repetida via Postiz nem via browser — confira o Postiz antes de re-rodar",
                CODIGO_POSTIZ_AMBIGUO)
        res = _normalizar_resultado(r, "postiz")
        if res["ok"]:
            return res
        falha_postiz = res["erro"] or "postiz recusou/falhou"
        codigo_postiz = res["codigo"]
    except Exception as e:
        if eh_ambiguo(e):
            return _resultado_falha(
                CODIGO_POSTIZ_AMBIGUO,
                f"postiz_ambiguo:{pl}: {str(e)[:200]}; NÃO repetida via Postiz nem via browser",
                CODIGO_POSTIZ_AMBIGUO)
        falha_postiz, codigo_postiz = str(e)[:300], str(getattr(e, "codigo", "") or "")
    try:
        res_fb = _normalizar_resultado(browser_fn(pl), "browser_fallback")
        if res_fb["ok"]:
            res_fb["erro_postiz"] = falha_postiz
            res_fb["codigo_postiz"] = codigo_postiz
            return res_fb
        return _resultado_falha(
            "postiz_falhou",
            f"postiz: {falha_postiz}; browser_fallback: {res_fb['erro']}",
            res_fb["codigo"], erro_postiz=falha_postiz)
    except Exception as e:
        return _resultado_falha(
            "postiz_falhou",
            f"postiz: {falha_postiz}; browser_fallback: {e}"[:400],
            str(getattr(e, "codigo", "") or ""), erro_postiz=falha_postiz)


class _ExDaemon:
    """Executor mínimo com workers DAEMON criados sob demanda (só o que o uso
    precisa: submit -> Future, result com timeout, shutdown).

    Uma trilha abandonada por --parallel-timeout NÃO pode segurar o processo no
    exit: o ThreadPoolExecutor padrão usa threads não-daemon (e o daemon não
    pode ser ligado depois que a thread sobe) — seu shutdown(wait=False) não
    encerra o processo enquanto a trilha abandonada ainda roda.
    """

    def __init__(self, workers: int, prefixo: str = "clippia-rota"):
        self._max = max(1, int(workers))
        self._prefixo = prefixo
        self._threads: list = []
        self._fila: list = []
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._shutdown = False

    def _worker(self):
        while True:
            with self._cond:
                while not self._shutdown and not self._fila:
                    self._cond.wait(timeout=0.5)
                if self._shutdown and not self._fila:
                    return
                if not self._fila:
                    continue
                fut, fn, args, kw = self._fila.pop(0)
            if not fut.set_running_or_notify_cancel():
                continue
            try:
                fut.set_result(fn(*args, **kw))
            except BaseException as exc:  # noqa: BLE001 - replica a semântica do Future
                fut.set_exception(exc)

    def submit(self, fn, *args, **kw):
        fut = concurrent.futures.Future()
        with self._cond:
            if self._shutdown:
                raise RuntimeError("cannot schedule new futures after shutdown")
            self._fila.append((fut, fn, args, kw))
            if len(self._threads) < self._max:
                t = threading.Thread(target=self._worker, daemon=True,
                                     name=f"{self._prefixo}-{len(self._threads)}")
                t.start()
                self._threads.append(t)
            self._cond.notify()
        return fut

    def shutdown(self, wait: bool = True, cancel_futures: bool = False):
        with self._cond:
            self._shutdown = True
            if cancel_futures:
                pendentes, self._fila = self._fila, []
            else:
                pendentes = []
            self._cond.notify_all()
        for fut, _fn, _args, _kw in pendentes:
            fut.cancel()
        if wait:
            for t in self._threads:
                t.join()


def _executor_daemon(workers: int, prefixo: str = "clippia-rota") -> _ExDaemon:
    return _ExDaemon(workers, prefixo)


def executar_rota(plataformas, *, postiz_fn, browser_fn, tiktok_browser: bool = True,
                  x_browser: bool = False, no_x_browser: bool = False,
                  instagram_browser: bool = False,
                  youtube_browser: bool = False,
                  facebook_browser: bool = False,
                  parallel: bool = True, timeout_s: float = 0.0) -> dict:
    """Rota por plataforma com dedupe estrito (nunca duplica a mesma plataforma).

    - tiktok (browser ligado): browser 1x; Postiz nunca é chamado.
    - demais: Postiz primeiro; ok -> browser NÃO roda. Falha/recusa CLARA ->
      browser 1x (fallback); driver inexistente nomeia
      ``browser_fallback_nao_implementado:<plataforma>``. Falha AMBÍGUA do
      Postiz (``postiz_ambiguo``) => nenhum retry, nem Postiz nem browser.
    - ``parallel=True`` (padrão): TikTok(browser) ∥ demais(Postiz/fallback) em
      threads independentes (sem sessão compartilhada); ``timeout_s>0`` =>
      ``paralelo_timeout`` nomeado na plataforma estourada, sem retry.
      ``parallel=False`` = sequencial (mesma semântica, determinística).

    Retorna {plataforma: {metodo, via, ok, url, url_post, erro, codigo[, origem]}}.
    """
    plats = [str(p) for p in (plataformas or [])]
    if not parallel or len(plats) < 2:
        return {pl: _executar_uma(pl, postiz_fn=postiz_fn, browser_fn=browser_fn,
                                  tiktok_browser=tiktok_browser, x_browser=x_browser,
                                  no_x_browser=no_x_browser,
                                  instagram_browser=instagram_browser,
                                  youtube_browser=youtube_browser,
                                  facebook_browser=facebook_browser) for pl in plats}
    resultados: dict = {}
    ex = _executor_daemon(min(4, len(plats)), "clippia-rota")
    futs = {pl: ex.submit(_executar_uma, pl, postiz_fn=postiz_fn, browser_fn=browser_fn,
                          tiktok_browser=tiktok_browser, x_browser=x_browser,
                          no_x_browser=no_x_browser,
                          instagram_browser=instagram_browser,
                          youtube_browser=youtube_browser,
                          facebook_browser=facebook_browser) for pl in plats}
    try:
        import time as _time
        fim = (_time.monotonic() + float(timeout_s)) if timeout_s and float(timeout_s) > 0 else None
        for pl in plats:
            restante = None if fim is None else max(0.0, fim - _time.monotonic())
            try:
                resultados[pl] = futs[pl].result(timeout=restante)
            except concurrent.futures.TimeoutError:
                resultados[pl] = _resultado_falha(
                    "paralelo_timeout",
                    f"paralelo_timeout:{pl}: trilha não concluiu em {timeout_s:.0f}s; "
                    "resultado ambíguo — confira antes de repetir (nenhum retry automático)",
                    "paralelo_timeout")
    finally:
        ex.shutdown(wait=False, cancel_futures=True)
    return {pl: resultados[pl] for pl in plats}


__all__ = [
    "SLEEP", "RUN_FFMPEG", "ORIGEM", "TIKTOK_UPLOAD_URL", "TIKTOK_CONTENT_URL",
    "X_COMPOSE_URL", "INSTAGRAM_HOME_URL", "YOUTUBE_STUDIO_URL", "FACEBOOK_HOME_URL",
    "FACEBOOK_REEL_RE", "FACEBOOK_WATCH_RE", "LIMITE_COPIA_BYTES", "PLATAFORMAS_FALLBACK",
    "BrowserPostError", "LoginNecessarioTikTok", "LoginNecessarioX",
    "BrowserFallbackNaoImplementado",
    "mensagem_login_tiktok", "mensagem_login_x", "mensagem_login_instagram", "mensagem_login_youtube",
    "mensagem_login_facebook", "BrowseBridgeSessao",
    "preparar_mp4", "publicar_tiktok", "publicar_x", "publicar_instagram", "publicar_youtube",
    "publicar_facebook", "publicar_por_browser",
    "montar_plano_rota", "executar_rota", "eh_ambiguo", "CODIGO_POSTIZ_AMBIGUO",
]
