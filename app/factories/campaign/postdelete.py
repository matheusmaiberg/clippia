"""`clippia delete-post`: exclusão de post publicado, DESACOPLADA por
(clipe, plataforma) — mesmo padrão de `browserpost` (drivers) + `postjob`
(fases). Nenhuma exclusão real roda sem plano + confirmação digitada.

Fluxo por plataforma: discover -> confirm -> delete -> verify -> cr_remove

Segurança (caso C1 errado x C01 correto — "muito cuidado pra nao excluir
outros posts"):
- discover resolve o alvo do ÍNDICE (``coletar_posts_publicados``) por URL
  + video_id EXATOS da plataforma. Caption/título NUNCA casa (a função nem
  recebe esses parâmetros): divergência = ``alvo_nao_encontrado``, zero
  cliques — um post correto de caption parecida jamais é apagado por
  similaridade de texto.
- confirm em DOIS passos: sem ``--confirm`` + ``--confirm-url <url exata>``
  (caractere a caractere) o comando só registra o plano (fase ``planned``)
  e nunca clica. Divergência = ``confirmacao_divergente``.
- delete navega à URL EXATA do post (nunca clique em grade/lista), prova a
  conta logada = esperada (``conta_esperada`` de handles/`*_browsers`/
  `posting_profiles`; divergente/vazia = ``conta_errada`` antes do menu),
  abre o menu DO PRÓPRIO post e clica o item de exclusão UMA vez, com
  rótulo EXATO (sem substring que pegue "Repostar"); o diálogo de
  confirmação da plataforma só é clicado com o rótulo exato dele.
- verify reabre a URL exata e prova que o post SUMIU; ainda presente =
  ``exclusao_sem_evidencia`` e o delete NUNCA é re-clicado no resume
  (``delete_clicked`` no ledger trava qualquer re-clique).
- cr_remove é fase separada e opcional (nunca bloqueia a exclusão na
  plataforma): sem `submission_id` evidenciado, pula sem inventar um; com
  id real mas sem caminho de remoção no coletor CR/Whop, registra
  ``skipped`` + ``submission_unlink_pending`` p/ revisão manual. Nunca
  chama endpoint chutado.

Estado: ledger DEDICADO ``.clippia/post-delete/<CLIP>-<plataforma>.json``
(schema ``post-delete/1``, escrita atômica via ``core.atomicio``) — o
``job.json`` do postjob NÃO é corrompido. Após verify provado, o postjob
só recebe ``status="deleted"`` + ``deleted_at`` na plataforma e
``documentos/posts.yaml`` é regenerado via ``atualizar_indice_posts``
(a linha continua no índice, marcada deleted — nunca some em silêncio).

Erros nomeados (fail-closed): ``alvo_nao_encontrado``, ``conta_errada``,
``browser_errado``, ``login_necessario``, ``confirmacao_divergente``,
``exclusao_sem_evidencia``, ``exclusao_nao_implementada:<plataforma>``.
Sessão/fake injetável (``sessao``/``sessao_factory``), mesmo contrato dos
fakes de `browserpost` (navegar/avaliar/snapshot/click), marcadores
``clippia-del-<pl>-login:``, ``-conta:``, ``-menu:``, ``-confirmar:``,
``-sumiu:``. Sem navegador real nos testes; nenhuma exclusão viva aqui.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from factories.campaign.browserpost import (
    BrowserPostError,
    BrowseBridgeSessao,
    _norm_conta_facebook,
    _rotulo_da_linha,
    _slug,
)
from factories.campaign.postjob import (
    POSTS_SCHEMA,
    coletar_posts_publicados,
    salvar_indice_posts,
)

PHASES = ("discover", "confirm", "delete", "verify", "cr_remove")
DELETE_SCHEMA = "post-delete/1"
SLEEP = time.sleep

ALIASES = {"ig": "instagram", "yt": "youtube", "fb": "facebook", "twitter": "x"}
PLATAFORMAS = ("instagram", "youtube", "x", "facebook", "tiktok")


def normalize_platform(pl) -> str:
    p = str(pl or "").strip().lower()
    return ALIASES.get(p, p)


class ExclusaoNaoImplementada(BrowserPostError):
    codigo = "exclusao_nao_implementada"

    def __init__(self, plataforma: str):
        self.plataforma = str(plataforma or "")
        super().__init__(
            f"exclusao_nao_implementada:{self.plataforma}: exclusão por navegador "
            f"para {self.plataforma or '?'} não implementada; nada foi excluído")


def _erro(mensagem: str, codigo: str) -> BrowserPostError:
    exc = BrowserPostError(mensagem)
    exc.codigo = codigo
    return exc


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ------------------------------------------------------------------ ids/urls
def extract_video_id(url: str, platform: str = "") -> str:
    """video_id da URL pública por plataforma (inclui FB reel/watch)."""
    pl = normalize_platform(platform)
    u = str(url or "")
    if pl == "instagram":
        m = re.search(r"/reel/([\w-]+)", u)
        return m.group(1) if m else ""
    if pl == "youtube":
        m = re.search(r"(?:/shorts/|watch\?v=)([\w-]+)", u)
        return m.group(1) if m else ""
    if pl == "x":
        m = re.search(r"/status/(\d+)", u)
        return m.group(1) if m else ""
    if pl == "tiktok":
        m = re.search(r"/video/(\d+)", u) or re.search(r"/video/([\w-]+)", u)
        return m.group(1) if m else ""
    if pl == "facebook":
        m = re.search(r"/reel/(\d+)", u)
        if m:
            return m.group(1)
        m = re.search(r"watch/\?[^#]*\bv=(\d+)", u) or re.search(r"[?&]v=(\d+)", u)
        return m.group(1) if m else ""
    return ""


def _norm_handle(txt: str) -> str:
    return str(txt or "").strip().lstrip("@").lower()


def _clip_label(raw: str) -> str:
    m = re.search(r"(\d+)", str(raw or ""))
    return f"C{int(m.group(1)):03d}" if m else str(raw or "").upper()


def descobrir_alvo(posts, platform: str, *, clip: str = "", url: str = "") -> dict:
    """Resolve o alvo SÓ por url+video_id EXATOS do índice (nunca caption).

    - Com ``url`` explícita: exige linha com url idêntica (caractere a
      caractere, após strip) cujo id declarado == id extraído da própria
      URL, e clip igual ao pedido (URL de outro clipe = não encontrada
      p/ este alvo: um post correto nunca é apagado com o clipe errado).
    - Sem ``url``: exige a linha única (clip, plataforma) COM url+id; o
      vínculo é o par (clipe, plataforma) do estado, nunca texto.
    Sem match exato = ``alvo_nao_encontrado`` (nada excluído)."""
    pl = normalize_platform(platform)
    clip_n = _clip_label(clip) if str(clip or "").strip() else ""
    linhas = [r for r in (posts or []) if isinstance(r, dict)
              and normalize_platform(r.get("platform") or r.get("plataforma") or "") == pl]
    url_want = str(url or "").strip()
    if url_want and not clip_n:
        raise _erro("alvo_nao_encontrado: --clip ausente com --url (alvo sem "
                    "vínculo de clipe); nada excluído", "alvo_nao_encontrado")
    if url_want:
        vid_want = extract_video_id(url_want, pl)
        for row in linhas:
            row_url = str(row.get("url") or "").strip()
            row_id = str(row.get("id") or row.get("video_id") or "").strip()
            row_clip = _clip_label(str(row.get("clip") or ""))
            if row_url != url_want:
                continue
            if not vid_want or row_id != vid_want:
                continue
            if clip_n and row_clip != clip_n:
                continue
            return dict(row)
        raise _erro(f"alvo_nao_encontrado: nenhum post {pl} no índice com url+id exatos "
                    f"de {url_want!r} p/ {clip_n or '?'}; nada excluído "
                    "(caption/título nunca casa)", "alvo_nao_encontrado")
    if not clip_n:
        raise _erro("alvo_nao_encontrado: --clip ausente (alvo sem clipe vínculo); "
                    "nada excluído", "alvo_nao_encontrado")
    matches = []
    for row in linhas:
        if _clip_label(str(row.get("clip") or "")) != clip_n:
            continue
        row_url = str(row.get("url") or "").strip()
        row_id = str(row.get("id") or row.get("video_id") or "").strip() \
            or extract_video_id(row_url, pl)
        if not row_url or not row_id:
            continue
        if extract_video_id(row_url, pl) and extract_video_id(row_url, pl) != row_id:
            continue  # índice inconsistente: nunca excluir por índice torto
        matches.append(row)
    if len(matches) != 1:
        raise _erro(f"alvo_nao_encontrado: índice tem {len(matches)} post(s) {pl} com "
                    f"url+id p/ {clip_n} (esperado exatamente 1); nada excluído",
                    "alvo_nao_encontrado")
    return dict(matches[0])


# ------------------------------------------------------------------ ledger
def ledger_path(delete_root, clip: str, platform: str) -> Path:
    return Path(delete_root) / f"{_clip_label(clip)}-{normalize_platform(platform)}.json"


def _ledger_new(clip: str, platform: str) -> dict:
    return {"schema": DELETE_SCHEMA, "clip": _clip_label(clip),
            "platform": normalize_platform(platform), "url": "", "video_id": "",
            "submission_id": "", "conta_esperada": "", "browser_id": "",
            "status": "pending", "plan": {}, "phases": {},
            "delete_clicked": False, "deleted_at": "", "evidencia": "",
            "submission_unlink_pending": False, "ja_deletado_indice": False,
            "created_at": _now_iso(), "atualizado_em": "", "historico": []}


def load_ledger(delete_root, clip: str, platform: str) -> dict:
    p = ledger_path(delete_root, clip, platform)
    if p.is_file():
        from core.atomicio import read_json
        led = read_json(p)
        if isinstance(led, dict) and led.get("schema") == DELETE_SCHEMA:
            led.setdefault("phases", {})
            return led
        raise ValueError(f"ledger inválido em {p} (esperado schema {DELETE_SCHEMA})")
    return _ledger_new(clip, platform)


def save_ledger(delete_root, ledger: dict) -> Path:
    from core.atomicio import write_json
    p = ledger_path(delete_root, ledger["clip"], ledger["platform"])
    write_json(p, ledger, indent=2)
    return p


def phase_state(ledger: dict, phase: str) -> str:
    return str(((ledger.get("phases") or {}).get(phase) or {}).get("state") or "")


def mark_phase(ledger: dict, phase: str, state: str = "done", note: str = "") -> dict:
    ledger.setdefault("phases", {})[phase] = {
        "state": state, "at": _now_iso(), "note": str(note)[:500]}
    ledger["atualizado_em"] = _now_iso()
    hist = ledger.setdefault("historico", [])
    hist.append({"phase": phase, "state": state, "at": ledger["atualizado_em"]})
    if len(hist) > 100:
        del hist[:-100]
    if phase_state(ledger, "verify") == "done":
        ledger["status"] = "deleted"
    elif ledger.get("delete_clicked"):
        ledger["status"] = "delete_clicked"
    elif phase_state(ledger, "confirm") == "done":
        ledger["status"] = "confirmed"
    elif phase_state(ledger, "discover") == "done":
        ledger["status"] = "planned"
    return ledger


def next_phase(ledger: dict) -> str | None:
    """Próxima fase pendente p/ resume. Delete já clicado NUNCA volta."""
    if phase_state(ledger, "discover") != "done":
        return "discover"
    if ledger.get("ja_deletado_indice") or ledger.get("delete_clicked"):
        # delete já clicado (ou post já deleted no índice): verify é a única
        # próxima fase — confirm/delete nunca voltam (IMPORTANT 1, defesa em
        # profundidade além da marcação em _run_delete).
        if phase_state(ledger, "verify") != "done":
            return "verify"
    elif phase_state(ledger, "confirm") != "done":
        return "confirm"
    elif not ledger.get("delete_clicked") and phase_state(ledger, "delete") != "done":
        return "delete"
    elif phase_state(ledger, "verify") != "done":
        return "verify"
    if phase_state(ledger, "cr_remove") not in ("done", "skipped", "blocked"):
        return "cr_remove"
    return None


# ------------------------------------------------------------------ JS (marcadores del)
def _js_login(pl: str) -> str:
    return ("/*clippia-del-" + pl + "-login:login*/ (() => {\n"
            "  const h = location.href || '';\n"
            "  const loginPage = /\\/login|signin|accounts\\/login|checkpoint/i.test(h)\n"
            "    || !!document.querySelector('input[type=\"password\"], input[name=\"password\"], input[name=\"pass\"]');\n"
            "  return {login: loginPage, href: h};\n"
            "})()")


_JS_CONTA_BASE = {
    "instagram": """(() => {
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
      for (const el of document.querySelectorAll('a[aria-label], button[aria-label], [role="link"][aria-label]')) {
        const m = (el.getAttribute('aria-label') || '').match(/Foto do perfil de ([\\w.]+)/i);
        if (m) return m[1].toLowerCase();
      }
      // SEM fallback pelo dono do post visto: só sinais da conta LOGADA
      // (nav/perfil próprio); vazio = fail-closed no Python.
      return '';
    })()""",
    "x": """(() => {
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
      // SEM fallback pela URL do post (dono ≠ sessão): vazio = fail-closed.
      return '';
    })()""",
    "facebook": """(() => {
      const t = (document.querySelector('title') || {}).textContent || '';
      const tt = t.replace(/\\s*\\|.*$/, '').trim();
      if (tt && !/facebook/i.test(tt)) return tt;
      for (const el of document.querySelectorAll('[aria-label], a[href]')) {
        const al = (el.getAttribute('aria-label') || '').trim();
        if (/Account, your profile|Conta, seu perfil/i.test(al)) {
          const m = al.replace(/^(account|conta)[^:]*:\\s*/i, '').trim();
          if (m && !/profile|perfil/i.test(m)) return m;
        }
      }
      return '';
    })()""",
    "youtube": """(() => {
      const m = location.href.match(/\\/channel\\/(UC[\\w-]+)/);
      if (m) return m[1];
      const h = (document.querySelector('link[rel="canonical"]') || {}).href || '';
      const cm = h.match(/\\/channel\\/(UC[\\w-]+)/);
      if (cm) return cm[1];
      const hm = h.match(/youtube\\.com\\/@([\\w.-]+)/);
      return hm ? hm[1].toLowerCase() : '';
    })()""",
    "tiktok": """(() => {
      const links = [...document.querySelectorAll('a[href]')].map(a => a.href || '');
      const perfil = links.map(h => h.match(/tiktok\\.com\\/@([\\w.]+)\\/?(?:[?#].*)?$/) || h.match(/^\\/@([\\w.]+)\\/?(?:[?#].*)?$/)).find(Boolean);
      if (perfil) return perfil[1].toLowerCase();
      // SEM fallback pelos links de vídeo da página (dono do post ≠ sessão;
      // na página do post só o dono aparece): vazio = fail-closed no Python.
      return '';
    })()""",
}


def _js_conta(pl: str) -> str:
    return f"/*clippia-del-{pl}-conta:conta*/ {_JS_CONTA_BASE[pl]}"


def _js_menu(pl: str) -> str:
    return ("/*clippia-del-" + pl + "-menu:menu*/ (() => {\n"
            "  const m = document.querySelector('[role=\"menu\"], [role=\"listbox\"]');\n"
            "  if (m && m.offsetParent !== null) return true;\n"
            "  const d = document.querySelector('[role=\"dialog\"]');\n"
            "  return !!d && /excluir|delete|lixeira|trash/i.test(d.innerText || '');\n"
            "})()")


def _js_confirmar(pl: str) -> str:
    return ("/*clippia-del-" + pl + "-confirmar:confirmar*/ (() => {\n"
            "  const d = document.querySelector('[role=\"dialog\"], [role=\"alertdialog\"]');\n"
            "  if (!d) return false;\n"
            "  return /excluir|delete|lixeira|trash|mover/i.test(d.innerText || '');\n"
            "})()")


def _js_sumiu(pl: str) -> str:
    return ("/*clippia-del-" + pl + "-sumiu:sumiu*/ (() => {\n"
            "  const vid = %s;\n"
            "  const h = location.href || '';\n"
            "  const t = document.body ? (document.body.innerText || '') : '';\n"
            "  if (/\\/404|not found|unavailable|não está disponível|nao esta disponivel|page isn.t available|esta página não está disponível|content isn.t available/i.test(h + ' ' + t)) return true;\n"
            "  if (vid && h.includes(vid) && !/404|unavailable/i.test(t)) {\n"
            "    const canon = (document.querySelector('link[rel=\"canonical\"]') || {}).href || '';\n"
            "    if (canon.includes(vid)) return false;\n"
            "  }\n"
            "  return /\\/404/i.test(h);\n"
            "})()")


def _js_linha_youtube() -> str:
    """Ids de vídeo das linhas do Studio (1 por linha, extraídos dos hrefs
    da PRÓPRIA linha em shadow DOM). Prova estrutural ANTES de qualquer
    clique de menu: o chamador exige o video_id alvo exatamente 1x."""
    return ("/*clippia-del-youtube-linha:linha*/ (() => {\n"
            "  const deep = (sel, root, depth) => { root = root || document; depth = depth || 0; if (depth > 8) return []; let out = []; try { out = [...root.querySelectorAll(sel)]; } catch (e) {} if (root.shadowRoot) out.push(...deep(sel, root.shadowRoot, depth + 1)); for (const el of root.querySelectorAll('*')) { if (el.shadowRoot) out.push(...deep(sel, el.shadowRoot, depth + 1)); } return out; };\n"
            "  const rows = deep('ytcp-video-row, tr, [role=\"row\"]');\n"
            "  const ids = [];\n"
            "  for (const r of rows) {\n"
            "    const hrefs = deep('a[href]', r).map(a => a.href || '');\n"
            "    const h = hrefs.find(x => /\\/video\\/[\\w-]+\\/(edit|comments)|\\/shorts\\/[\\w-]+|watch\\?[^#]*v=[\\w-]+/.test(x)) || '';\n"
            "    const m = h.match(/\\/video\\/([\\w-]+)\\//) || h.match(/shorts\\/([\\w-]+)/) || h.match(/v=([\\w-]+)/);\n"
            "    if (m) ids.push(m[1]);\n"
            "  }\n"
            "  return ids.slice(0, 100);\n"
            "})()")


DELETE_CONFIG = {
    "instagram": {"menu": ("Mais opções", "More options"),
                  "item": ("Excluir", "Delete"), "confirm": ("Excluir", "Delete")},
    "youtube": {"menu": ("Mais opções", "More options"),
                "item": ("Excluir para sempre", "Delete forever"),
                "confirm": ("Excluir para sempre", "Delete forever")},
    "x": {"menu": ("Mais opções", "More options", "..."),
          "item": ("Excluir", "Delete"), "confirm": ("Excluir", "Delete")},
    "facebook": {"menu": ("Mais opções", "More options", "..."),
                 "item": ("Mover para a lixeira", "Move to trash", "Excluir", "Delete"),
                 "confirm": ("Mover", "Move", "Excluir", "Delete")},
    "tiktok": {"menu": ("Mais opções", "More options", "..."),
               "item": ("Excluir", "Delete"), "confirm": ("Excluir", "Delete")},
}

# Seams (teste): callable(**kw de excluir_*) por plataforma; None = driver real.
EXCLUIR_INSTAGRAM = None
EXCLUIR_YOUTUBE = None
EXCLUIR_X = None
EXCLUIR_FACEBOOK = None
EXCLUIR_TIKTOK = None
_SEAMS = {"instagram": "EXCLUIR_INSTAGRAM", "youtube": "EXCLUIR_YOUTUBE",
          "x": "EXCLUIR_X", "facebook": "EXCLUIR_FACEBOOK", "tiktok": "EXCLUIR_TIKTOK"}


def _ref_exato(snapshot, rotulos) -> str:
    """Ref do rótulo EXATO (nunca substring): "Delete" não pode casar
    "Repostar"/outro item. Duplicado exato: fica a ÚLTIMA (visível)."""
    texto = snapshot if isinstance(snapshot, str) else json.dumps(snapshot, ensure_ascii=False)
    baixos = [str(r).lower() for r in rotulos]
    achados = []
    for linha in str(texto or "").splitlines():
        if _rotulo_da_linha(linha) in baixos:
            m = re.search(r"\[ref=([^\s\]]+)\]", linha) or re.search(r"ref=(\S+)", linha)
            if m:
                achados.append(m.group(1).strip().strip('"'))
    return achados[-1] if achados else ""


def _ref_menu_linha_youtube(snapshot, video_id: str, rotulos_menu) -> str:
    """Ref do menu DA LINHA do video_id exato no snapshot do Studio.

    Vínculo estrutural, nunca posicional/last-match: casa o bloco da linha
    cujo texto/href carrega o video_id como token, e dentro DELE o botão
    de menu por rótulo exato. Zero ou >1 bloco casando = "" (fail-closed).
    """
    vid = str(video_id or "")
    if not vid:
        return ""
    texto = snapshot if isinstance(snapshot, str) else json.dumps(snapshot, ensure_ascii=False)
    baixos = [str(r).lower() for r in rotulos_menu]
    linhas = str(texto or "").splitlines()
    padrao = re.compile(rf"(?<![\w-]){re.escape(vid)}(?![\w-])")
    achados: list[str] = []
    for i, linha in enumerate(linhas):
        if not padrao.search(linha) or _rotulo_da_linha(linha) in baixos:
            continue  # linha de conteúdo da linha (não é o próprio botão)
        for prox in linhas[i + 1:i + 4]:
            if _rotulo_da_linha(prox) in baixos:
                m = re.search(r"\[ref=([^\s\]]+)\]", prox) or re.search(r"ref=(\S+)", prox)
                if m:
                    achados.append(m.group(1).strip().strip('"'))
                break
            if padrao.search(prox):
                break  # próxima linha já é outra linha de conteúdo
    return achados[0] if len(achados) == 1 else ""


def _mensagem_login(pl: str) -> str:
    return (f"login_necessario: sessão não logada no {pl} no Edge pessoal via "
            "extensão browse, no browser configurado do grupo (se houver); faça "
            "login nesse browser e rode a exclusão de novo "
            "(nada foi excluído; sem fallback p/ outro browser)")


def _checar_login_del(sessao, pl: str) -> None:
    try:
        href = str(sessao.href() or "")
    except Exception:
        href = ""
    if re.search(r"/login|signin|accounts/login|checkpoint", href.lower()):
        raise _erro(_mensagem_login(pl), "login_necessario")
    try:
        res = sessao.avaliar(_js_login(pl), timeout=15)
    except Exception:
        return
    if isinstance(res, dict) and res.get("login"):
        raise _erro(_mensagem_login(pl), "login_necessario")
    if res is True:
        raise _erro(_mensagem_login(pl), "login_necessario")


def _conta_confere(pl: str, lida: str, esperada: str) -> bool:
    if pl == "facebook":
        n_lida = _norm_conta_facebook(lida)
        n_esp = _norm_conta_facebook(str(esperada or "").strip().lstrip("@"))
        return bool(n_lida) and (n_lida == n_esp or n_lida.startswith(n_esp))
    if pl == "youtube":
        esp = str(esperada or "").strip().lstrip("@")
        lid = str(lida or "").strip()
        def norm(v: str) -> str:
            return v if v.startswith("UC") else v.lower()
        return bool(lid) and norm(lid) == norm(esp)
    return _norm_handle(lida) == _norm_handle(esperada) and bool(_norm_handle(lida))


def _checar_conta_del(sessao, pl: str, conta_esperada: str, *, tentativas: int = 6,
                      dormir=None, espera_s: float = 0.5) -> None:
    esperada = str(conta_esperada or "").strip()
    if not esperada:
        return
    dormir = dormir or SLEEP
    lida = ""
    for i in range(max(1, int(tentativas))):
        try:
            lida = str(sessao.avaliar(_js_conta(pl), timeout=15) or "").strip()
        except Exception:
            lida = ""
        if lida:
            break
        if i + 1 < max(1, int(tentativas)):
            dormir(max(0.01, float(espera_s or 0.5)))
    if not _conta_confere(pl, lida, esperada):
        raise _erro(f"conta_errada: {pl} logado é {lida or '?'} mas o esperado é "
                    f"{esperada!r}; nada excluído (troque o perfil logado no navegador)",
                    "conta_errada")


def _handle_da_url(pl: str, url: str) -> str:
    u = str(url or "")
    if pl == "instagram":
        m = re.search(r"instagram\.com/([\w.]+)/reel/", u)
        return m.group(1) if m else ""
    if pl == "x":
        m = re.search(r"x\.com/([A-Za-z0-9_]{1,15})/status/", u)
        return m.group(1) if m else ""
    if pl == "tiktok":
        m = re.search(r"tiktok\.com/@([\w.]+)/video/", u)
        return m.group(1) if m else ""
    return ""


def _checar_browser(sessao, browser_id: str) -> None:
    """Browser esperado não-vazio exige igualdade EXATA com o da sessão —
    nos DOIS caminhos (sessão direta e factory). Ausente/vazio/divergente
    = `browser_errado` fail-closed (nunca fallback silencioso)."""
    esperado = str(browser_id or "").strip()
    if not esperado:
        return
    da = getattr(sessao, "browser_id", None)
    if da is None or str(da).strip().lower() != esperado.lower():
        raise _erro(f"browser_errado: sessão no browser {str(da or '?')!r}, não no "
                    f"configurado {esperado!r}; nada excluído", "browser_errado")


def _resolver_sessao(pl: str, *, sessao=None, sessao_factory=None, grupo: str = "",
                     clip_label: str = "", browser_id: str = ""):
    browser_id = str(browser_id or "").strip()
    if sessao is not None:
        _checar_browser(sessao, browser_id)
        return sessao
    if sessao_factory is None:
        g = grupo or f"delete-{pl}-{_slug(clip_label or 'clip')}"
        sessao_factory = lambda: BrowseBridgeSessao(grupo=g, browser_id=browser_id)
    try:
        s = sessao_factory()
    except Exception as e:
        if str(getattr(e, "codigo", "") or "") == "browser_errado" or "browser_errado" in str(e):
            raise _erro(str(e)[:400], "browser_errado") from e
        raise
    _checar_browser(s, browser_id)
    return s


def _studio_url_youtube(conta_esperada: str) -> str:
    canal = str(conta_esperada or "").strip().lstrip("@")
    if canal.startswith("UC"):
        return f"https://studio.youtube.com/channel/{canal}/videos/upload"
    return "https://studio.youtube.com/videos/upload"


def _excluir(pl: str, sessao, url: str, video_id: str, conta_esperada: str = "",
             browser_id: str = "", **kw) -> dict:
    cfg = DELETE_CONFIG[pl]
    dormir = kw.get("dormir") or SLEEP
    poll_s = float(kw.get("poll_s") or 0.5)
    estado = {"item_clicado": False}
    # Dono na própria URL (IG/X/TikTok): handle da URL != esperado barra ANTES
    # de navegar/clicar qualquer coisa (nunca excluir post de outra conta).
    handle_url = _handle_da_url(pl, str(url or ""))
    if handle_url and str(conta_esperada or "").strip() \
            and _norm_handle(handle_url) != _norm_handle(conta_esperada):
        raise _erro(f"conta_errada: URL é de @{handle_url} mas o esperado é "
                    f"{conta_esperada!r}; nada excluído", "conta_errada")
    s = _resolver_sessao(pl, sessao=sessao, sessao_factory=kw.get("sessao_factory"),
                         grupo=str(kw.get("grupo") or ""),
                         clip_label=str(kw.get("clip_label") or ""),
                         browser_id=browser_id)
    menu_clicks = item_clicks = confirm_clicks = 0
    try:
        with s:
            s.navegar(str(url))
            _checar_login_del(s, pl)
            _checar_conta_del(s, pl, conta_esperada, dormir=dormir)
            ref_menu = ""
            if pl == "youtube":
                # "Delete forever" mora no Studio (linha do conteúdo), nunca na
                # página pública do Short: prova a URL exata, depois o Studio.
                # CRÍTICO: a linha do video_id EXATO é localizada ANTES de
                # qualquer clique de menu (JS por linha + snapshot do bloco
                # da linha). Não-unique/ausente = linha_nao_encontrada,
                # zero cliques — NUNCA menu por last-match posicional.
                s.navegar(_studio_url_youtube(conta_esperada))
                _checar_login_del(s, pl)
                _checar_conta_del(s, pl, conta_esperada, dormir=dormir)
                try:
                    ids_lista = s.avaliar(_js_linha_youtube(), timeout=20)
                except Exception:
                    ids_lista = None
                ids = [str(x) for x in ids_lista] if isinstance(ids_lista, list) else []
                ocorrencias = [i for i in ids if i == str(video_id)]
                if len(ocorrencias) != 1:
                    raise _erro(f"linha_nao_encontrada: Studio tem "
                                f"{len(ocorrencias)} linha(s) com video_id={video_id} "
                                f"(esperado exatamente 1; lista={ids[:10]}); "
                                "nada excluído", "linha_nao_encontrada")
                ref_menu = _ref_menu_linha_youtube(s.snapshot(), str(video_id),
                                                   cfg["menu"])
                if not ref_menu:
                    raise _erro(f"linha_nao_encontrada: botão de menu da linha de "
                                f"video_id={video_id} não localizado de forma "
                                "unívoca no snapshot do Studio; nada excluído",
                                "linha_nao_encontrada")
            if not ref_menu:
                ref_menu = _ref_exato(s.snapshot(), cfg["menu"])
            if not ref_menu:
                raise _erro(f"exclusao_sem_evidencia: menu do post ({cfg['menu'][0]!r}) "
                            "não encontrado na página do post; nada excluído "
                            "(confira a tela)", "exclusao_sem_evidencia")
            s.click(ref=ref_menu)
            menu_clicks += 1
            # Prova de menu aberto (marcador -menu:) + item por rótulo exato.
            try:
                menu_aberto = s.avaliar(_js_menu(pl), timeout=15)
            except Exception:
                menu_aberto = None
            ref_item = _ref_exato(s.snapshot(), cfg["item"])
            if not ref_item:
                raise _erro(f"exclusao_sem_evidencia: item {cfg['item'][0]!r} não "
                            f"encontrado no menu do post (menu_aberto={menu_aberto}); "
                            "nada excluído", "exclusao_sem_evidencia")
            # Flag ANTES do clique: exceção durante o click não pode perder a
            # evidência de que o delete foi disparado (ledger nunca re-clica).
            estado["item_clicado"] = True
            s.click(ref=ref_item)  # UMA vez
            item_clicks += 1
            # diálogo de confirmação da plataforma: só com rótulo EXATO dele.
            for _tent in range(3):
                try:
                    aberto = s.avaliar(_js_confirmar(pl), timeout=15)
                except Exception:
                    aberto = None
                if aberto:
                    ref_c = _ref_exato(s.snapshot(), cfg["confirm"])
                    if ref_c:
                        s.click(ref=ref_c)  # UMA vez
                        confirm_clicks += 1
                    break
                if _tent < 2:
                    dormir(max(0.01, poll_s))
    except BrowserPostError as e:
        e.delete_clicado = bool(estado["item_clicado"])
        raise
    except Exception as e:
        exc = _erro(f"exclusao_sem_evidencia: falha ao excluir ({str(e)[:200]}); "
                    "confira a tela antes de repetir (nunca re-clicar às cegas)",
                    "exclusao_sem_evidencia")
        exc.delete_clicado = bool(estado["item_clicado"])
        raise exc from e
    return {"plataforma": pl, "url": str(url), "video_id": str(video_id),
            "metodo": "browser_delete", "excluido": True,
            "menu_clicks": menu_clicks, "item_clicks": item_clicks,
            "confirm_clicks": confirm_clicks,
            "browser": browser_id or str(getattr(s, "browser_id", "") or ""),
            "origem": "Edge pessoal via extensão browse"}


def excluir_instagram(sessao=None, url: str = "", video_id: str = "", *,
                      conta_esperada: str = "", browser_id: str = "", **kw) -> dict:
    seam = globals().get("EXCLUIR_INSTAGRAM")
    if seam is not None and sessao is None and kw.get("sessao_factory") is None:
        return seam(url=url, video_id=video_id, conta_esperada=conta_esperada,
                    browser_id=browser_id, **kw)
    return _excluir("instagram", sessao, url, video_id,
                    conta_esperada=conta_esperada, browser_id=browser_id, **kw)


def excluir_youtube(sessao=None, url: str = "", video_id: str = "", *,
                    conta_esperada: str = "", browser_id: str = "", **kw) -> dict:
    seam = globals().get("EXCLUIR_YOUTUBE")
    if seam is not None and sessao is None and kw.get("sessao_factory") is None:
        return seam(url=url, video_id=video_id, conta_esperada=conta_esperada,
                    browser_id=browser_id, **kw)
    return _excluir("youtube", sessao, url, video_id,
                    conta_esperada=conta_esperada, browser_id=browser_id, **kw)


def excluir_x(sessao=None, url: str = "", video_id: str = "", *,
              conta_esperada: str = "", browser_id: str = "", **kw) -> dict:
    seam = globals().get("EXCLUIR_X")
    if seam is not None and sessao is None and kw.get("sessao_factory") is None:
        return seam(url=url, video_id=video_id, conta_esperada=conta_esperada,
                    browser_id=browser_id, **kw)
    return _excluir("x", sessao, url, video_id,
                    conta_esperada=conta_esperada, browser_id=browser_id, **kw)


def excluir_facebook(sessao=None, url: str = "", video_id: str = "", *,
                     conta_esperada: str = "", browser_id: str = "", **kw) -> dict:
    seam = globals().get("EXCLUIR_FACEBOOK")
    if seam is not None and sessao is None and kw.get("sessao_factory") is None:
        return seam(url=url, video_id=video_id, conta_esperada=conta_esperada,
                    browser_id=browser_id, **kw)
    return _excluir("facebook", sessao, url, video_id,
                    conta_esperada=conta_esperada, browser_id=browser_id, **kw)


def excluir_tiktok(sessao=None, url: str = "", video_id: str = "", *,
                   conta_esperada: str = "", browser_id: str = "", **kw) -> dict:
    seam = globals().get("EXCLUIR_TIKTOK")
    if seam is not None and sessao is None and kw.get("sessao_factory") is None:
        return seam(url=url, video_id=video_id, conta_esperada=conta_esperada,
                    browser_id=browser_id, **kw)
    return _excluir("tiktok", sessao, url, video_id,
                    conta_esperada=conta_esperada, browser_id=browser_id, **kw)


_DISPATCH = {"instagram": excluir_instagram, "youtube": excluir_youtube,
             "x": excluir_x, "facebook": excluir_facebook, "tiktok": excluir_tiktok}


def excluir_por_browser(plataforma: str, url: str, video_id: str, **kw) -> dict:
    pl = normalize_platform(plataforma)
    fn = _DISPATCH.get(pl)
    if fn is None:
        raise ExclusaoNaoImplementada(pl)
    return fn(url=url, video_id=video_id, **kw)


def verificar_por_browser(plataforma: str, url: str, video_id: str, *,
                          sessao=None, sessao_factory=None, conta_esperada: str = "",
                          browser_id: str = "", dormir=None, **kw) -> dict:
    """Prova que o post SUMIU reabrindo a URL exata (zero cliques de menu)."""
    pl = normalize_platform(plataforma)
    if pl not in DELETE_CONFIG:
        raise ExclusaoNaoImplementada(pl)
    dormir = dormir or SLEEP
    s = _resolver_sessao(pl, sessao=sessao, sessao_factory=sessao_factory,
                         grupo=str(kw.get("grupo") or ""),
                         clip_label=str(kw.get("clip_label") or ""),
                         browser_id=browser_id)
    with s:
        s.navegar(str(url))
        _checar_login_del(s, pl)
        _checar_conta_del(s, pl, conta_esperada, dormir=dormir)
        val = s.avaliar(_js_sumiu(pl) % json.dumps(str(video_id)), timeout=15)
        excluido = val is True or (isinstance(val, dict)
                                   and bool(val.get("sumiu") or val.get("gone")))
        try:
            href = str(s.href() or "")
        except Exception:
            href = str(url)
        evidencia = f"url={href} sumiu={bool(excluido)} video_id={video_id}"
    return {"plataforma": pl, "url": str(url), "video_id": str(video_id),
            "excluido": bool(excluido), "evidencia": evidencia}


# ------------------------------------------------------------------ orquestrador (fases)
@dataclass
class PhaseResult:
    phase: str
    platform: str
    state: str  # done | planned | blocked | pending | skipped
    note: str = ""
    fields: dict = field(default_factory=dict)
    next_action: str = ""
    marcar: bool = False  # skipped terminal (cr_remove) também grava


@dataclass
class DeleteContext:
    ledger: dict
    platform: str
    clip: str
    delete_root: object = None
    indice_posts: list = field(default_factory=list)
    url_explicit: str = ""
    confirm: bool = False
    confirm_url: str = ""
    dry_run: bool = False
    conta_esperada: str = ""
    browser_id: str = ""
    sessao: object = None
    sessao_factory: object = None
    dormir: object = None
    at: str = ""
    # índice pós-verify (opcionais; None = não atualiza índice)
    state_dir: object = None
    perfil: dict = field(default_factory=dict)
    posts_path: object = None
    cr_remove_fn: object = None  # seam: callable(submission_id) -> dict/True


def _plano(ctx: DeleteContext) -> dict:
    led = ctx.ledger
    return {"clip": str(led.get("clip") or ctx.clip),
            "platform": str(led.get("platform") or ctx.platform),
            "url": str(led.get("url") or ""),
            "video_id": str(led.get("video_id") or ""),
            "submission_id": str(led.get("submission_id") or ""),
            "conta_esperada": str(led.get("conta_esperada") or ctx.conta_esperada or ""),
            "browser_id": str(led.get("browser_id") or ctx.browser_id or "")}


def _run_discover(ctx: DeleteContext) -> PhaseResult:
    led, pl = ctx.ledger, ctx.platform
    if phase_state(led, "discover") == "done" and led.get("url") and led.get("video_id"):
        return PhaseResult("discover", pl, "skipped",
                           note="discover já provado neste ledger (resume)")
    try:
        row = descobrir_alvo(ctx.indice_posts, pl, clip=ctx.clip,
                             url=ctx.url_explicit)
    except BrowserPostError as e:
        codigo = str(getattr(e, "codigo", "") or "alvo_nao_encontrado")
        return PhaseResult("discover", pl, "blocked", note=f"{codigo}: {e}")
    url = str(row.get("url") or "").strip()
    vid = str(row.get("id") or row.get("video_id") or "").strip() \
        or extract_video_id(url, pl)
    fields = {"url": url, "video_id": vid,
              "submission_id": str(row.get("submission_id") or ""),
              "conta_esperada": str(ctx.conta_esperada or row.get("handle") or ""),
              "browser_id": str(ctx.browser_id or led.get("browser_id") or ""),
              "ja_deletado_indice": str(row.get("status") or "").lower() == "deleted"}
    return PhaseResult("discover", pl, "done",
                       note=f"alvo exato url={url} video_id={vid} "
                            f"submission_id={fields['submission_id'] or '-'}",
                       fields=fields,
                       next_action="confirmar com --confirm --confirm-url <url exata>")


def _confirmar(ctx: DeleteContext) -> PhaseResult:
    led, pl = ctx.ledger, ctx.platform
    if phase_state(led, "discover") != "done":
        return PhaseResult("confirm", pl, "blocked",
                           note="discover não concluído: rode a fase discover antes")
    if phase_state(led, "confirm") == "done":
        return PhaseResult("confirm", pl, "skipped", note="confirm já provado (resume)")
    led["plan"] = _plano(ctx)
    url = str(led.get("url") or "")
    if ctx.dry_run:
        return PhaseResult("confirm", pl, "planned",
                           note="dry-run: plano registrado, zero cliques; exclusão exige "
                                "--confirm --confirm-url <url exata>",
                           fields={"plan": led["plan"]})
    if not ctx.confirm:
        return PhaseResult("confirm", pl, "planned",
                           note="plano registrado; exclusão exige --confirm "
                                "--confirm-url <url exata do plano>",
                           fields={"plan": led["plan"]})
    if str(ctx.confirm_url or "") != url:
        return PhaseResult("confirm", pl, "blocked",
                           note=f"confirmacao_divergente: --confirm-url "
                                f"{str(ctx.confirm_url or '')!r} != url do plano {url!r}; "
                                "nada excluído",
                           fields={"plan": led["plan"]})
    return PhaseResult("confirm", pl, "done",
                       note=f"confirmado url exata {url} (--confirm + --confirm-url)",
                       fields={"plan": led["plan"]},
                       next_action="delete")


def _run_confirm(ctx: DeleteContext) -> PhaseResult:
    return _confirmar(ctx)


def _run_delete(ctx: DeleteContext) -> PhaseResult:
    led, pl = ctx.ledger, ctx.platform
    if led.get("ja_deletado_indice"):
        return PhaseResult("delete", pl, "skipped",
                           note="post já marcado deleted no índice; delete pulado (verify prova)")
    if led.get("delete_clicked") or phase_state(led, "delete") == "done":
        return PhaseResult("delete", pl, "skipped",
                           note="delete já clicado neste ledger; NUNCA re-clicar "
                                "(resume vai para verify)")
    # Fail-closed de conta (orquestrador): sem conta esperada resolvível
    # (perfil/posting_profiles/*_browsers/índice/--conta-esperada), NADA é
    # clicado — a tolerância driver-level a esperado vazio NÃO vale aqui.
    if not str(led.get("conta_esperada") or ctx.conta_esperada or "").strip():
        return PhaseResult("delete", pl, "blocked",
                           note="conta_errada: nenhuma conta esperada resolvível "
                                "(perfil.handles/posting_profiles/*_browsers/handle "
                                "do índice/--conta-esperada); nada excluído")
    conf = _confirmar(ctx)
    if conf.state != "done":
        if conf.state == "skipped":
            pass
        else:
            return PhaseResult("delete", pl, "blocked",
                               note=conf.note if conf.note.startswith("confirmacao")
                               or "confirmacao_divergente" in conf.note
                               else f"confirmacao_divergente: {conf.note}")
    else:
        # IMPORTANT 1: --phase delete direto valida a confirmação aqui —
        # marca confirm done já, p/ next_phase ir a verify (não a confirm).
        for k, v in (conf.fields or {}).items():
            led[k] = v
        mark_phase(led, "confirm", state="done", note=conf.note)
    if ctx.dry_run:
        return PhaseResult("delete", pl, "pending",
                           note="dry-run: delete não executado (zero cliques)")
    try:
        r = excluir_por_browser(
            pl, str(led.get("url") or ""), str(led.get("video_id") or ""),
            sessao=ctx.sessao, sessao_factory=ctx.sessao_factory,
            conta_esperada=str(led.get("conta_esperada") or ctx.conta_esperada or ""),
            browser_id=str(led.get("browser_id") or ctx.browser_id or ""),
            clip_label=ctx.clip, dormir=ctx.dormir)
    except BrowserPostError as e:
        codigo = str(getattr(e, "codigo", "") or "exclusao_sem_evidencia")
        fields = {}
        if getattr(e, "delete_clicado", False):
            fields["delete_clicked"] = True
        return PhaseResult("delete", pl, "blocked",
                           note=f"{codigo}: {e}", fields=fields)
    return PhaseResult("delete", pl, "done",
                       note=f"exclusão clicada 1x (item={r.get('item_clicks')} "
                            f"confirm={r.get('confirm_clicks')}) url={led.get('url')}",
                       fields={"delete_clicked": True,
                               "evidencia": f"delete:{r.get('metodo')} clicks={r.get('item_clicks')}/{r.get('confirm_clicks')}"},
                       next_action="verify")


def _marcar_indice_deletado(ctx: DeleteContext) -> str:
    """Após verify: job do postjob só ganha status deleted na plataforma e
    posts.yaml é regenerado (linha mantida com deleted_at). Nunca apaga a
    linha; falha aqui não derruba a exclusão já provada (vira aviso)."""
    led = ctx.ledger
    deleted_at = str(led.get("deleted_at") or ctx.at or _now_iso())
    clip, pl = ctx.clip, ctx.platform
    if ctx.state_dir is not None:
        from factories.campaign import postjob as PJ
        job_p = PJ.job_path(ctx.state_dir, clip)
        if job_p.is_file():
            job = PJ.load_job(ctx.state_dir, clip)
            plat = PJ._platform(job, pl)
            plat["status"] = "deleted"
            plat["deleted_at"] = deleted_at
            PJ.save_job(ctx.state_dir, job)
    posts = None
    if ctx.state_dir is not None:
        posts = coletar_posts_publicados(ctx.state_dir, ctx.perfil or {})
    if posts is None:
        posts = [dict(r) for r in (ctx.indice_posts or [])]
        encontrado = any(_clip_label(str(r.get("clip") or "")) == clip
                         and normalize_platform(r.get("platform") or "") == pl
                         for r in posts)
        if not encontrado:
            posts.append({"clip": clip, "platform": pl, "id": led.get("video_id"),
                          "url": led.get("url"), "status": "deleted",
                          "deleted_at": deleted_at})
    for row in posts:
        if _clip_label(str(row.get("clip") or "")) == clip \
                and normalize_platform(row.get("platform") or row.get("plataforma") or "") == pl:
            row["status"] = "deleted"
            row["deleted_at"] = deleted_at
    if ctx.posts_path is not None:
        p = salvar_indice_posts(posts, ctx.posts_path)
        return str(p)
    return ""


def _run_verify(ctx: DeleteContext) -> PhaseResult:
    led, pl = ctx.ledger, ctx.platform
    if phase_state(led, "verify") == "done":
        return PhaseResult("verify", pl, "skipped",
                           note=f"verify já provado (resume): {led.get('evidencia') or '-'}")
    if not led.get("delete_clicked") and not led.get("ja_deletado_indice"):
        return PhaseResult("verify", pl, "blocked",
                           note="delete não clicado: verify exige a fase delete antes "
                                "(nunca presumir exclusão)")
    if not str(led.get("conta_esperada") or ctx.conta_esperada or "").strip():
        return PhaseResult("verify", pl, "blocked",
                           note="conta_errada: nenhuma conta esperada resolvível; "
                                "verify não executado sem trava de conta")
    if ctx.dry_run:
        return PhaseResult("verify", pl, "pending",
                           note="dry-run: verify não executado (zero navegações)")
    try:
        v = verificar_por_browser(
            pl, str(led.get("url") or ""), str(led.get("video_id") or ""),
            sessao=ctx.sessao, sessao_factory=ctx.sessao_factory,
            conta_esperada=str(led.get("conta_esperada") or ctx.conta_esperada or ""),
            browser_id=str(led.get("browser_id") or ctx.browser_id or ""),
            clip_label=ctx.clip, dormir=ctx.dormir)
    except BrowserPostError as e:
        codigo = str(getattr(e, "codigo", "") or "exclusao_sem_evidencia")
        return PhaseResult("verify", pl, "blocked", note=f"{codigo}: {e}")
    if not v.get("excluido"):
        return PhaseResult("verify", pl, "blocked",
                           note=f"exclusao_sem_evidencia: post ainda presente após o "
                                f"delete; evidência: {v.get('evidencia')}; re-rode SÓ a "
                                "fase verify (delete nunca é re-clicado)")
    deleted_at = ctx.at or _now_iso()
    fields = {"deleted_at": deleted_at, "evidencia": str(v.get("evidencia") or "")}
    nota_indice = ""
    try:
        indice_p = _marcar_indice_deletado(ctx)
        if indice_p:
            nota_indice = f"; indice atualizado: {indice_p}"
    except Exception as e:  # índice é espelho: exclusão provada não cai por ele
        nota_indice = f"; AVISO: indice nao atualizado ({e})"
    return PhaseResult("verify", pl, "done",
                       note=f"post sumiu ao reabrir a url exata: {v.get('evidencia')}"
                            + nota_indice,
                       fields=fields, next_action="cr_remove (opcional)")


def _caminho_cr_remove():
    """Callable REAL de remoção CR/Whop, se existir nos coletores.
    Nenhum endpoint é chutado: sem nome conhecido = None (skipped)."""
    nomes = ("remover_submissao", "remover_submission", "delete_submission",
             "remover_envio", "excluir_submissao")
    for mod_name in ("factories.campaign.crsubmit", "factories.campaign.whopsubmit",
                     "factories.campaign.contentrewards"):
        try:
            import importlib
            mod = importlib.import_module(mod_name)
        except Exception:
            continue
        for nome in nomes:
            fn = getattr(mod, nome, None)
            if callable(fn):
                return fn
    return None


def _run_cr_remove(ctx: DeleteContext) -> PhaseResult:
    led, pl = ctx.ledger, ctx.platform
    if phase_state(led, "cr_remove") in ("done", "skipped"):
        return PhaseResult("cr_remove", pl, "skipped", note="cr_remove já concluído (resume)")
    if phase_state(led, "verify") != "done":
        return PhaseResult("cr_remove", pl, "blocked",
                           note="verify não concluído: cr_remove só roda após a exclusão "
                                "provada (nunca bloqueia a exclusão na plataforma)",
                           marcar=False)
    sub_id = str(led.get("submission_id") or "").strip()
    if not sub_id:
        return PhaseResult("cr_remove", pl, "skipped",
                           note="sem submission_id evidenciado; nada inventado, CR intocado",
                           marcar=True)
    fn = ctx.cr_remove_fn or _caminho_cr_remove()
    if fn is None:
        return PhaseResult("cr_remove", pl, "skipped",
                           note="cr_remove sem caminho de remoção no coletor; envio "
                                "permanece no CR para revisão manual",
                           fields={"submission_unlink_pending": True}, marcar=True)
    try:
        # UMA chamada só: retry posicional cego poderia duplicar a remoção.
        fn(submission_id=sub_id)
    except TypeError as e:
        return PhaseResult("cr_remove", pl, "blocked",
                           note=f"cr_remove sem assinatura compatível ({e}); chamada "
                                "não repetida; revisão manual", marcar=True)
    except Exception as e:
        return PhaseResult("cr_remove", pl, "blocked",
                           note=f"cr_remove falhou ({e}); exclusão na plataforma já "
                                "provada e não é desfeita por isso", marcar=True)
    return PhaseResult("cr_remove", pl, "done",
                       note=f"submissão {sub_id} removida do CR/Whop",
                       fields={"submission_unlink_pending": False}, marcar=True)


LAYERS = {"discover": _run_discover, "confirm": _run_confirm, "delete": _run_delete,
          "verify": _run_verify, "cr_remove": _run_cr_remove}


def run_phase(ctx: DeleteContext, phase: str) -> PhaseResult:
    fn = LAYERS.get(phase)
    if fn is None:
        return PhaseResult(phase, ctx.platform, "blocked",
                           note=f"fase desconhecida: {phase!r}")
    r = fn(ctx)
    if getattr(ctx, "dry_run", False):
        return r  # dry-run: NUNCA grava prova (espelho do postjob)
    for k, v in (r.fields or {}).items():
        ctx.ledger[k] = v
    if r.state in ("done", "planned", "blocked") or r.marcar:
        mark_phase(ctx.ledger, phase, state=r.state, note=r.note)
    return r


def _executar_fase(ctx: DeleteContext, phase: str) -> PhaseResult:
    r = run_phase(ctx, phase)
    if not ctx.dry_run and ctx.delete_root is not None:
        save_ledger(ctx.delete_root, ctx.ledger)
    return r


# ------------------------------------------------------------------ CLI
def _indice_efetivo(state_dir, perfil, posts_path, injetado=None) -> list:
    if injetado is not None:
        return list(injetado)
    posts = []
    if state_dir is not None:
        try:
            posts = coletar_posts_publicados(state_dir, perfil or {})
        except Exception:
            posts = []
    if posts_path is not None and Path(posts_path).is_file():
        try:
            from core.atomicio import read_json
            bruto = read_json(Path(posts_path))
            linhas = bruto.get("posts") if isinstance(bruto, dict) else bruto
            chaves = {(str(r.get("clip") or "").upper(),
                       normalize_platform(r.get("platform") or ""),
                       str(r.get("url") or ""))
                      for r in posts if isinstance(r, dict)}
            for r in linhas or []:
                if isinstance(r, dict) and (str(r.get("clip") or "").upper(),
                                            normalize_platform(r.get("platform") or ""),
                                            str(r.get("url") or "")) not in chaves:
                    posts.append(dict(r))
        except Exception:
            pass
    return posts


def _resolver_conta_browser(a, c, platform: str, perfil: dict,
                            conta_kw: str = "", browser_kw: str = "") -> tuple[str, str]:
    conta = str(conta_kw or "").strip()
    browser = str(browser_kw or "").strip()
    handles = (perfil or {}).get("handles") or {}
    if not conta and handles.get(platform):
        conta = str(handles[platform]).strip()
    if not browser and (perfil or {}).get("browser"):
        browser = str(perfil["browser"]).strip()
    if conta and browser:
        return conta, browser
    try:
        from core import settings as _st
        nome = str(getattr(a, "campaign", "") or "")
        prof = _st.posting_profile(nome) if nome else {}
        if not conta:
            conta = str(((prof.get("handles") or {}).get(platform) or "")).strip()
        if not browser and prof.get("browser"):
            browser = str(prof["browser"]).strip()
        if not (conta and browser):
            grupo = str(getattr(c, "grupo", "") or getattr(c, "postiz_group", "")
                        or nome)
            loaders = {"tiktok": _st.tiktok_browser_do_grupo,
                       "x": _st.x_browser_do_grupo,
                       "instagram": _st.instagram_browser_do_grupo,
                       "youtube": _st.youtube_browser_do_grupo,
                       "facebook": _st.facebook_browser_do_grupo}
            campo = {"tiktok": "tiktok_username", "x": "x_username",
                     "instagram": "instagram_username",
                     "youtube": "youtube_channel", "facebook": "facebook_account"}
            loader = loaders.get(platform)
            if loader is not None and grupo:
                cfg = loader(grupo) or {}
                if not browser:
                    browser = str(cfg.get("browser") or "").strip()
                if not conta:
                    conta = str(cfg.get(campo[platform]) or "").strip()
    except BrowserPostError:
        raise
    except (Exception, SystemExit) as e:
        # Resolução de conta é trava de segurança deste comando: erro aqui
        # NUNCA é engolido em silêncio (fail-closed conta_errada no cmd).
        raise _erro(f"conta_errada: falha ao resolver conta/browser esperados "
                    f"({str(e)[:200]}); nada excluído", "conta_errada") from e
    return conta, browser


def _fmt_ledger(led: dict) -> str:
    linhas = [f"ledger {led.get('clip')} plataforma={led.get('platform')} "
              f"status={led.get('status')} url={led.get('url') or '-'} "
              f"video_id={led.get('video_id') or '-'} "
              f"submission_id={led.get('submission_id') or '-'} "
              f"delete_clicked={bool(led.get('delete_clicked'))}"]
    for ph in PHASES:
        st = (led.get("phases") or {}).get(ph)
        if st:
            linhas.append(f"  {ph}: {st.get('state')} ({str(st.get('note', ''))[:160]})")
    return "\n".join(linhas)


def cmd_delete_post(a, campanha=None, *, sessao_factory=None, sessao=None,
                    delete_root=None, state_dir=None, posts_path=None, perfil=None,
                    conta_esperada=None, browser_id=None, indice_posts=None,
                    cr_remove_fn=None, dormir=None) -> dict:
    """`clippia delete-post`: sem --phase roda da próxima fase pendente em
    diante (resume); sem --confirm/--confirm-url para no plano (zero cliques)."""
    if campanha is None:
        from core.paths import Campaign
        campanha = Campaign.find(a.campaign)
    c = campanha
    platform = normalize_platform(getattr(a, "platform", "") or "")
    if platform not in PLATAFORMAS:
        raise SystemExit(f"--platform inválido: {platform!r} "
                         f"(use {', '.join(PLATAFORMAS)})")
    clip = _clip_label(str(getattr(a, "clip", "") or ""))
    if not re.fullmatch(r"C\d+", clip):
        raise SystemExit(f"--clip inválido: {getattr(a, 'clip', '')!r} (ex.: C001)")
    interno = Path(getattr(c, "interno")) if getattr(c, "interno", None) \
        else Path(c.root) / ".clippia"
    _sd = str(getattr(a, "state_dir", "") or "").strip() or (str(state_dir) if state_dir else "")
    state_dir_p = Path(_sd) if _sd else interno / "post"
    delete_root_p = Path(delete_root) if delete_root is not None \
        else interno / "post-delete"
    doc = getattr(c, "documentos", None)
    posts_path_p = Path(posts_path) if posts_path is not None \
        else ((Path(doc) if doc else Path(c.root) / "documentos") / "posts.yaml")
    if perfil is None:
        try:
            from factories.campaign.postflow import resolver_perfil
            perfil = resolver_perfil(a, c) or {}
        except Exception:
            perfil = {}
    indice = _indice_efetivo(state_dir_p, perfil or {}, posts_path_p, indice_posts)
    ledger = load_ledger(delete_root_p, clip, platform)
    _phase_pre = str(getattr(a, "phase", "") or "").strip().lower()
    _dry_pre = bool(getattr(a, "dry_run", False))
    # conta/browser explícitos do CLI (args) vencem o resolvido, se dados
    _conta_kw = str(conta_esperada or getattr(a, "conta_esperada", "") or "").strip()
    _browser_kw = str(browser_id or getattr(a, "browser_id", "") or "").strip()
    try:
        conta_r, browser_r = _resolver_conta_browser(
            a, c, platform, perfil or {}, conta_kw=_conta_kw, browser_kw=_browser_kw)
    except BrowserPostError as e:
        if str(getattr(e, "codigo", "") or "") != "conta_errada":
            raise
        # Fail-closed: erro de resolução NUNCA é engolido; ledger registra o
        # bloqueio e nenhuma sessão/factory é criada.
        nota = f"conta_errada: {e}"
        resultado = PhaseResult("delete", platform, "blocked", note=nota)
        print(f"=== delete-post {clip} plataforma={platform} (resolucao de conta) ===")
        print(f"  delete: blocked — {nota}")
        print(f"  ledger_path: {ledger_path(delete_root_p, clip, platform)}")
        if not _dry_pre and _phase_pre != "status":
            mark_phase(ledger, "delete", state="blocked", note=nota)
            save_ledger(delete_root_p, ledger)
        return {"ledger": ledger, "phase": _phase_pre or "resume",
                "platform": platform, "clip": clip, "results": [resultado],
                "plan": ledger.get("plan") or {},
                "next_phase": next_phase(ledger),
                "ledger_path": str(ledger_path(delete_root_p, clip, platform))}
    ctx = DeleteContext(
        ledger=ledger, platform=platform, clip=clip, delete_root=delete_root_p,
        indice_posts=indice, url_explicit=str(getattr(a, "url", "") or ""),
        confirm=bool(getattr(a, "confirm", False)),
        confirm_url=str(getattr(a, "confirm_url", "") or ""),
        dry_run=bool(getattr(a, "dry_run", False)),
        conta_esperada=conta_r, browser_id=browser_r,
        sessao=sessao, sessao_factory=sessao_factory, dormir=dormir,
        at=str(getattr(a, "at", "") or ""),
        state_dir=state_dir_p, perfil=perfil or {}, posts_path=posts_path_p,
        cr_remove_fn=cr_remove_fn)
    phase_arg = str(getattr(a, "phase", "") or "").strip().lower()
    resultados: list[PhaseResult] = []
    if phase_arg == "status":
        print(_fmt_ledger(ledger))
        print(f"  ledger_path: {ledger_path(delete_root_p, clip, platform)}")
        print(f"  proxima_fase: {next_phase(ledger) or '-'}")
        _dados_status = {"ledger": ledger, "phase": "status", "platform": platform,
                         "clip": clip, "results": resultados, "plan": ledger.get("plan") or {},
                         "next_phase": next_phase(ledger),
                         "ledger_path": str(ledger_path(delete_root_p, clip, platform))}
        # Última linha (bônus): resume exato da próxima fase do ledger, via
        # impressora do dono único (import preguiçoso, molde do resume abaixo).
        _prox_status = next_phase(ledger)
        if _prox_status:
            _res_status = {"texto": (f"rode `clippia delete-post --campaign {a.campaign} "
                                     f"--clip {clip} --platform {platform} --phase {_prox_status}` (resume)"),
                           "comando": (f"clippia delete-post --campaign {a.campaign} "
                                       f"--clip {clip} --platform {platform} --phase {_prox_status}"),
                           "estado": "delete_pendente"}
        else:
            _res_status = {"texto": "exclusão concluída; nada a fazer",
                           "comando": "", "estado": "concluido"}
        from factories.campaign import nextstep as NS
        NS.imprimir_proximo_passo(a.campaign, None, dados=_dados_status, resultado=_res_status)
        return _dados_status
    if phase_arg:
        resultados.append(_executar_fase(ctx, phase_arg))
    elif ctx.dry_run:
        # dry-run: discover+confirm em memória (plano), nunca grava, zero cliques.
        # Os fields viram estado só em memória p/ a sequência do plano ler o
        # alvo — nenhum arquivo é escrito nesta branch.
        if phase_state(ledger, "discover") != "done":
            r_desc = run_phase(ctx, "discover")
            resultados.append(r_desc)
            for k, v in (r_desc.fields or {}).items():
                ledger[k] = v
            if r_desc.state == "done":
                mark_phase(ledger, "discover", state="done", note=r_desc.note)
            if r_desc.state == "blocked":
                mark_phase(ledger, "discover", state="blocked", note=r_desc.note)
        resultados.append(run_phase(ctx, "confirm"))
        ledger["plan"] = _plano(ctx)
    else:
        for _ in range(len(PHASES) + 2):
            nxt = next_phase(ledger)
            if nxt is None:
                break
            r = _executar_fase(ctx, nxt)
            resultados.append(r)
            if r.state in ("blocked", "planned", "pending"):
                break
    plan = ledger.get("plan") or _plano(ctx)
    if phase_state(ledger, "discover") == "done":
        plan = _plano(ctx)
        ledger["plan"] = plan
    prox = next_phase(ledger)
    print(f"=== delete-post {clip} plataforma={platform} "
          f"fase={phase_arg or 'resume'} (dry_run={ctx.dry_run}) ===")
    print(f"  plano: plataforma={plan.get('platform')} url={plan.get('url') or '-'} "
          f"video_id={plan.get('video_id') or '-'} clip={plan.get('clip')} "
          f"submission_id={plan.get('submission_id') or '-'} "
          f"conta={plan.get('conta_esperada') or '-'}")
    for r in resultados:
        print(f"  {r.phase}: {r.state} — {r.note}")
        if r.next_action:
            print(f"  próximo: {r.next_action}")
    print(f"  ledger_path: {ledger_path(delete_root_p, clip, platform)}")
    print(f"  proxima_fase: {prox or '-'}")
    if prox == "confirm" and not ctx.confirm:
        print("  próximo: rode com --confirm --confirm-url <url exata do plano> "
              "para excluir (sem isso, só o plano foi registrado)")
    elif prox:
        print(f"  próximo: rode `clippia delete-post --campaign {a.campaign} "
              f"--clip {clip} --platform {platform} --phase {prox}` (resume)")
    print(_fmt_ledger(ledger))
    return {"ledger": ledger, "phase": phase_arg or "resume", "platform": platform,
            "clip": clip, "results": resultados, "plan": plan,
            "next_phase": prox,
            "ledger_path": str(ledger_path(delete_root_p, clip, platform))}


def _add_args(p) -> None:
    """Flags do delete-post (uma definição só: CLI registrada + standalone)."""
    p.add_argument("--campaign", required=True, help="apelido de settings/campaigns.yaml")
    p.add_argument("--clip", required=True, help="ex.: C001, 001 ou 1")
    p.add_argument("--platform", required=True,
                   help="instagram|youtube|x|facebook|tiktok")
    p.add_argument("--url", default="",
                   help="URL EXATA do post a excluir (casa url+id do índice; "
                        "sem ela, vale a linha (clipe, plataforma) do índice)")
    p.add_argument("--phase", default="",
                   choices=["", *PHASES, "status"],
                   help="fase a executar (vazio = próxima pendente, resume)")
    p.add_argument("--confirm", action="store_true",
                   help="confirmação explícita do plano (com --confirm-url exata)")
    p.add_argument("--confirm-url", default="",
                   help="URL exata digitada p/ confirmar (caractere a caractere)")
    p.add_argument("--dry-run", action="store_true",
                   help="só plano (discover+confirm planejado), zero cliques, sem escrever ledger")
    p.add_argument("--conta-esperada", default="", dest="conta_esperada",
                   help="override da conta esperada (default: handles/*_browsers/posting_profiles)")
    p.add_argument("--browser-id", default="",
                   help="override do browser browse esperado (sem fallback silencioso)")
    p.add_argument("--at", default="", help="ISO 8601 do evento (default: agora)")
    p.add_argument("--state-dir", default="",
                   help="override de testes (default: <campanha>/.clippia/post)")
    p.set_defaults(fn=cmd_delete_post)


def add_parser(sub) -> None:
    p = sub.add_parser("delete-post",
                       help="exclusão de post publicado por URL+ID exatos (fases "
                            "discover->confirm->delete->verify->cr_remove); sem "
                            "--confirm só registra o plano, zero cliques")
    _add_args(p)


def main(argv=None) -> int:
    """Standalone (`python -m factories.campaign.postdelete ...`): as MESMAS
    flags do comando. Os testes chamam direto."""
    import argparse
    ap = argparse.ArgumentParser(prog="clippia delete-post")
    _add_args(ap)
    args = ap.parse_args(argv)
    args.fn(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
