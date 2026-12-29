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

YouTube/Instagram/Facebook: Postiz primeiro (ver `postsend`); este módulo é
só o fallback quando o Postiz recusa/falha de forma clara. Driver browser
para essas plataformas ainda não implementado -> erro nomeado
``browser_fallback_nao_implementado:<plataforma>`` (nunca posta às cegas).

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


def publicar_por_browser(plataforma: str, mp4, *, legenda: str = "", titulo: str = "", **kw) -> dict:
    """Interface genérica por plataforma. TikTok/X implementados; demais = fallback nomeado."""
    pl = str(plataforma or "").strip().lower()
    if pl == "tiktok":
        return publicar_tiktok(mp4, legenda or titulo, **kw)
    if pl == "x":
        return publicar_x(mp4, legenda or titulo, **kw)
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
                      x_browser: bool = False, no_x_browser: bool = False) -> dict:
    """plataforma -> método primário. TikTok vai ao browser (app Postiz não
    aprovado); X vai ao browser SOMENTE com `x_browser` ligado (grupo declara
    `x_browsers` no settings) e sem `--no-x-browser`; YouTube/IG/FB vão ao
    Postiz primeiro (browser só em fallback)."""
    def _metodo(pl: str) -> str:
        pl = str(pl)
        if pl == "tiktok" and tiktok_browser:
            return "browser"
        if pl == "x" and x_browser and not no_x_browser:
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
                  x_browser: bool = False, no_x_browser: bool = False) -> dict:
    """Uma plataforma, dedupe estrito. Falha AMBÍGUA do Postiz => sem retry
    (nem Postiz, nem browser), resultado ``postiz_ambiguo`` nomeado."""
    pl = str(pl)
    if (pl == "tiktok" and tiktok_browser) or (pl == "x" and x_browser and not no_x_browser):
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
                                  no_x_browser=no_x_browser) for pl in plats}
    resultados: dict = {}
    ex = _executor_daemon(min(4, len(plats)), "clippia-rota")
    futs = {pl: ex.submit(_executar_uma, pl, postiz_fn=postiz_fn, browser_fn=browser_fn,
                          tiktok_browser=tiktok_browser, x_browser=x_browser,
                          no_x_browser=no_x_browser) for pl in plats}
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
    "X_COMPOSE_URL", "LIMITE_COPIA_BYTES", "PLATAFORMAS_FALLBACK",
    "BrowserPostError", "LoginNecessarioTikTok", "LoginNecessarioX",
    "BrowserFallbackNaoImplementado",
    "mensagem_login_tiktok", "mensagem_login_x", "BrowseBridgeSessao",
    "preparar_mp4", "publicar_tiktok", "publicar_x", "publicar_por_browser",
    "montar_plano_rota", "executar_rota", "eh_ambiguo", "CODIGO_POSTIZ_AMBIGUO",
]
