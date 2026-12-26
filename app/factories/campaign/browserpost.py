"""Postagem automática pelo navegador real (método 2, independente do Postiz).

Origem o Edge do usuário via extensão browse (Bridge/relay, CLI ``browse``):
perfil pessoal ou o perfil do grupo (`origem`/`conta_esperada` do workspace Postiz);
abre aba nova em grupo próprio, age só nela e fecha só ela.
Nenhum cookie/segredo é lido ou impresso; login/2FA é do usuário no navegador.

TikTok (driver completo, fluxo validado em `referencias/tiktok.md`): aba no
grupo ``tiktok-<clip>`` em ``tiktokstudio/upload``; snapshot/upload do MP4
(cópia em Temp; >50MB vira cópia reencodada <50MB, original intacto, SHA256
da cópia = a enviada); card "Enviado"; Descrição = ``legenda_curta`` (fill +
innerText exato + Escape); capa via "Editar capa" (thumb externa indicada e
existente, senão "Frame preview" num frame bom — limitação registrada);
Configurações Agora/Todos/som original/verificações; Publicar; redirect p/
Studio/content + linha no topo; URL pública ``@conta/video/<id>``.
Anti-duplicata antes do upload: busca no Studio por fragmento da caption.

YouTube/Instagram/Facebook: Postiz primeiro (ver `postsend`); este módulo é
só o fallback quando o Postiz recusa/falha de forma clara. Driver browser
para essas plataformas ainda não implementado -> erro nomeado
``browser_fallback_nao_implementado:<plataforma>`` (nunca posta às cegas).

Erros nomeados: ``login_necessario``, ``upload_nao_confirmado``,
``caption_divergente``, ``verificacao_pendente``, ``publicacao_sem_evidencia``,
``duplicado_encontrado``. Testabilidade: sessão/fake injetável de snapshot/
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
from pathlib import Path

from factories.campaign.crsubmit import BrowseSessao

SLEEP = time.sleep
RUN_FFMPEG = subprocess.run
ORIGEM = "Edge pessoal via extensão browse"
TIKTOK_UPLOAD_URL = "https://www.tiktok.com/tiktokstudio/upload"
TIKTOK_CONTENT_URL = "https://www.tiktok.com/tiktokstudio/content"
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

_JS_CONFIG = """/*clippia-tiktok-post:config*/ (() => {
  const t = document.body?.innerText || '';
  return {
    agora: /Agora|Post now/i.test(t),
    todos: /Todos|Everyone/i.test(t),
    som_original: /Som original|Original sound/i.test(t),
    verificacao_pendente: /Verificação em andamento|Checking/i.test(t),
    verificacoes_ok: /Nenhum problema encontrado|No issues found/i.test(t),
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
  return {
    agora: /Agora|Post now/i.test(t),
    todos: /Todos|Everyone/i.test(t),
    som_original: /Som original|Original sound/i.test(t),
    verificacao_pendente: /Verificação em andamento|Checking/i.test(t),
    verificacoes_ok: /Nenhum problema encontrado|No issues found/i.test(t),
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
            "via extensão browse; faça login no TikTok (perfil do grupo, se houver workspace) no "
            "navegador real conectado à extensão browse e rode a postagem de novo (nada foi enviado)")


class BrowserFallbackNaoImplementado(BrowserPostError):
    codigo = "browser_fallback_nao_implementado"

    def __init__(self, plataforma: str):
        self.plataforma = str(plataforma or "")
        super().__init__(
            f"browser_fallback_nao_implementado:{self.plataforma}: driver browser para "
            f"{self.plataforma or '?'} ainda não implementado; o fallback por navegador "
            "não posta nada nesta plataforma (Postiz é o caminho; confira o erro do Postiz)")


# ---------------------------------------------------------------- sessão Bridge
class BrowseBridgeSessao(BrowseSessao):
    """BrowseSessao + snapshot/upload/fill/click/press via CLI ``browse``.

    Mesma aba/grupo do contrato: abre aba nova no grupo e fecha só ela.
    Flags seguem o ``browse <tool> --help`` (upload/snapshot/fill/click/press).
    """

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
        return self._chamar(*args, timeout=60)

    def press(self, key: str = "Escape"):
        return self._chamar("press", "--tab", self._tab_id(), "--key", str(key), timeout=30)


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


def preparar_mp4(mp4, *, temp_root=None, ffmpeg_runner=None, limite_bytes: int = LIMITE_COPIA_BYTES) -> dict:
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
        dst = dest_dir / (src.stem + "-tiktok49.mp4")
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


def _ref_por_rotulo(snapshot, rotulos) -> str:
    texto = snapshot if isinstance(snapshot, str) else json.dumps(snapshot, ensure_ascii=False)
    baixos = [str(r).lower() for r in rotulos]
    for linha in str(texto or "").splitlines():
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


def _checar_conta(sessao, conta_esperada: str) -> None:
    """Trava do workspace: a conta TikTok LOGADA tem que ser a do grupo (fail-closed).

    Username é lido da página (link de perfil/@ na UI), nunca de cookie/segredo."""
    esperada = str(conta_esperada or "").strip().lstrip("@").lower()
    if not esperada:
        return
    try:
        lida = str(sessao.avaliar(_JS_CONTA, timeout=15) or "").strip().lstrip("@").lower()
    except Exception:
        lida = ""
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


def _esperar(sessao, js: str, *, timeout_s: float, poll_s: float, dormir, rotulo: str) -> object:
    fim = time.monotonic() + max(0.0, float(timeout_s or 0))
    while True:
        _checar_login(sessao)
        val = sessao.avaliar(js, timeout=15)
        if val:
            return val
        if time.monotonic() >= fim:
            return val
        dormir(max(0.01, float(poll_s or 0.5)))


# ---------------------------------------------------------------- driver TikTok
def publicar_tiktok(mp4, legenda_curta: str, *, thumb=None, sessao=None, sessao_factory=None,
                    grupo: str = "", clip_label: str = "", conta_esperada: str = "", origem: str = "",
                    upload_timeout_s: float = 180.0,
                    config_timeout_s: float = 60.0, verify_timeout_s: float = 60.0,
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
    if sessao is None and sessao_factory is None:
        g = grupo or f"tiktok-{_slug(clip_label or prep['original'].stem)}"
        sessao_factory = lambda: BrowseBridgeSessao(grupo=g)
    s = sessao if sessao is not None else sessao_factory()
    fragmento = legenda.strip()[:40]
    with s:
        # --- anti-duplicata no Studio/content (antes de subir qualquer coisa) ---
        s.navegar(TIKTOK_CONTENT_URL)
        _checar_login(s)
        _checar_conta(s, conta_esperada)
        dup = s.avaliar(_JS_DUP % json.dumps(fragmento, ensure_ascii=False), timeout=20)
        if isinstance(dup, list) and dup:
            url_dup = str((dup[0] or {}).get("href") or "") if isinstance(dup[0], dict) else ""
            raise _erro(f"duplicado_encontrado: já existe publicação com fragmento da caption "
                        f"({fragmento!r}) no TikTok Studio{': ' + url_dup if url_dup else ''}; nada enviado",
                        "duplicado_encontrado")

        # --- upload na tela de upload ---
        s.navegar(TIKTOK_UPLOAD_URL)
        _checar_login(s)
        _checar_conta(s, conta_esperada)  # recheca na página de upload, antes de subir o arquivo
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

        # --- configurações: Agora/Todos/som original + verificações liberadas ---
        cfg = None
        fim_cfg = time.monotonic() + max(0.0, float(config_timeout_s or 0))
        while True:
            _checar_login(s)
            cfg = s.avaliar(_JS_GARANTIR_CONFIG, timeout=20)
            if isinstance(cfg, dict) and cfg.get("verificacoes_ok") and not cfg.get("verificacao_pendente"):
                break
            if time.monotonic() >= fim_cfg:
                raise _erro("verificacao_pendente: verificações do TikTok não liberaram "
                            f"em {config_timeout_s:.0f}s; não publiquei", "verificacao_pendente")
            dormir(max(0.01, float(poll_s or 0.5)))
        if isinstance(cfg, dict) and not (cfg.get("agora") and cfg.get("todos")):
            raise _erro("configuracao_divergente: 'Agora'/'Todos' não confirmados após garantir "
                        "configurações; não publiquei", "configuracao_divergente")

        # --- publicar 1x e comprovar redirect + linha no topo ---
        _clicar_por_rotulo(s, ("Publicar", "Post"), selector_fallback='button:has-text("Publicar")')
        url_publica = ""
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
            if time.monotonic() >= fim_pub:
                break
            dormir(max(0.01, float(poll_s or 0.5)))
        if not url_publica:
            raise _erro("publicacao_sem_evidencia: sem redirect p/ Studio/content com URL pública "
                        "após Publicar; confira o TikTok Studio antes de repetir (risco de duplicar)",
                        "publicacao_sem_evidencia")

    return {
        "plataforma": "tiktok",
        "url": url_publica,
        "metodo": "browser",
        "origem": origem or ORIGEM,
        "caption": legenda,
        "mp4_original": str(prep["original"]),
        "mp4_enviado": str(prep["path"]),
        "sha256_copia": prep["sha256"],
        "bytes_copia": prep["bytes"],
        "reencodado": prep["reencodado"],
        "thumbnail": thumbnail,
    }


def publicar_por_browser(plataforma: str, mp4, *, legenda: str = "", titulo: str = "", **kw) -> dict:
    """Interface genérica por plataforma. TikTok implementado; demais = fallback nomeado."""
    pl = str(plataforma or "").strip().lower()
    if pl == "tiktok":
        return publicar_tiktok(mp4, legenda or titulo, **kw)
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


def montar_plano_rota(plataformas, *, tiktok_browser: bool = True) -> dict:
    """plataforma -> método primário. TikTok vai ao browser (app Postiz não
    aprovado); YouTube/IG/FB vão ao Postiz primeiro (browser só em fallback)."""
    return {str(pl): ("browser" if str(pl) == "tiktok" and tiktok_browser else "postiz")
            for pl in (plataformas or [])}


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


def _executar_uma(pl: str, *, postiz_fn, browser_fn, tiktok_browser: bool) -> dict:
    """Uma plataforma, dedupe estrito. Falha AMBÍGUA do Postiz => sem retry
    (nem Postiz, nem browser), resultado ``postiz_ambiguo`` nomeado."""
    pl = str(pl)
    if pl == "tiktok" and tiktok_browser:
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
                                  tiktok_browser=tiktok_browser) for pl in plats}
    resultados: dict = {}
    ex = _executor_daemon(min(4, len(plats)), "clippia-rota")
    futs = {pl: ex.submit(_executar_uma, pl, postiz_fn=postiz_fn, browser_fn=browser_fn,
                          tiktok_browser=tiktok_browser) for pl in plats}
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
    "LIMITE_COPIA_BYTES", "PLATAFORMAS_FALLBACK",
    "BrowserPostError", "LoginNecessarioTikTok", "BrowserFallbackNaoImplementado",
    "mensagem_login_tiktok", "BrowseBridgeSessao",
    "preparar_mp4", "publicar_tiktok", "publicar_por_browser",
    "montar_plano_rota", "executar_rota", "eh_ambiguo", "CODIGO_POSTIZ_AMBIGUO",
]
