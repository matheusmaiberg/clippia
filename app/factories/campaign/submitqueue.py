"""`clippia submit-queue`: fila DESACOPLADA do submit CR/Whop.

O atraso publicar->submeter é SÓ estado em disco (`submit_at` gravado no
job pelo postjob a partir de `published_at + submit_delay_min`): nenhuma
guia, sessão ou processo fica aberta esperando o relógio. Publicar termina
e a guia fecha normalmente; ~20min depois (ainda dentro da janela de
30min do CR) esta fila submete — descorrelacionada do momento do publish.

A fila é stateless/recuperável: cada run relê `job.json` (via donos únicos
`postjob.load_job`/`coletar_posts_publicados`) + ledger CR e re-deriva
due/scheduled/expired do relógio. Matar o processo, fechar a guia ou
reiniciar entre runs não perde nem duplica nada: o próximo run retoma
exatamente do estado em disco.

Crash-safety do submit (evidence-first, idempotente):
- antes de qualquer ação CR/Whop, o estado é relido: submit já done =
  pular com zero chamadas externas;
- dedupe antes de reenviar: submission_id/evidência já existente no job,
  no índice ou no ledger CR (`_submissoes_cr`) é ADOTADO no job (mark done
  com essa evidência real) em vez de submeter de novo;
- submit só é marcado done com evidência real lida de volta (confirmação
  do CR/Whop ou http/submission_id da API): seam que levanta ou volta sem
  evidência deixa o item due p/ a próxima run — nunca half-marked, nunca
  sucesso fingido;
- isolamento por item: a escrita de cada item aprovado é atômica
  (`core.atomicio` via `save_job`) logo após a sua evidência, antes do
  próximo item; um item que quebra não bloqueia nem desfaz os outros;
- no máximo 1 tentativa por item por run (sem retry automático); expired
  nunca submete sem `--force-expired` (aceite registrado no job);
  scheduled nunca submete NEM é adotado/marcado done (gate
  `submit_agendado` do postjob; adoção só após o submit_at da run seguinte).
- adoção exige URL de evidência não-vazia e igual (normalizada) à do item
  (ledger sub.url/url_post ou url do job c/ submission_id); sem isso o
  item segue o fluxo normal e pode submeter quando due.

- instância única cross-processo: com `--submit` (e `submit_lock`
  não-False no perfil), a fila segura `<state_dir>/submit-queue.lock`
  (lock de SO não-bloqueante, uma tentativa sem polling; a morte do
  processo libera sozinho, sem PID/stale) e, sem a trava, levanta
  SystemExit nomeado antes de qualquer envio. Listagem nunca trava.
- intent/outbox: após o gate aprovado e antes da única chamada externa,
  persiste `submit_intent`+incrementa `tentativas` (save atômico); falha
  mantém o intent, sucesso/adoção o limpa (preservando tentativas). Com
  `tentativas >= submit_max_attempts` (default 3) o item é
  `bloqueado_stuck` com zero chamadas — adoção por URL continua primeiro.

`--all-campaigns` (mutuamente exclusivo com `--campaign`): fila ÚNICA de
todas as campanhas com `posting_profiles` declarado — loop sequencial
isolado por campanha (lock/intent/teto/adoção de cada uma intactos, perfil
Edge de submit = `cr_browser` do perfil dela), ordenado pelo deadline do
CR; sem nenhum due, com `--submit` = idle barato (zero browser, zero
escrita). É o alvo do agendador único.

Sem `--submit`: só LISTA a fila — zero escrita, zero rede.
O submit real (seam None) reutiliza o dono único
`contentrewards.submeter` (roteia p/ crsubmit ou whopsubmit conforme o
destino resolvido por `destino_submissao`); destino não resolvido =
SystemExit nomeado, nunca sucesso silencioso.
"""
from __future__ import annotations

import copy
import os
import re
from pathlib import Path

from factories.campaign import postflow as PF
from factories.campaign import postjob as PJ

# Seam injetável de submit: callable(clip, plataforma, url, evidencia) ->
# dict/bool. dict com evidencia/confirmacao lida ("" = sem prova) e
# submission_id real quando houver; None = caminho real (contentrewards).
SUBMIT_FN = None

PLATAFORMAS = ("youtube", "instagram", "x", "tiktok", "facebook")


def _norm_url(url: str) -> str:
    """Chave de igualdade de URL p/ adoção/dedupe: dono único
    `crsubmit.normalizar_url` (trim, '/' final, watch?v= -> shorts/) +
    query/fragment descartados e scheme/host minúsculos (I1)."""
    try:
        from factories.campaign.crsubmit import normalizar_url
        u = str(normalizar_url(url) or "")
    except Exception:
        u = str(url or "").strip()
    u = u.split("#", 1)[0].split("?", 1)[0].strip()
    m = re.match(r"^([A-Za-z][A-Za-z0-9+.-]*)://([^/]+)(.*)$", u)
    if m:
        return f"{m.group(1).lower()}://{m.group(2).lower()}{m.group(3).rstrip('/')}"
    return u.rstrip("/")


def _agora_iso(at: str = "") -> str:
    txt = str(at or "").strip()
    if txt and PJ._parse_iso(txt) is None:
        raise SystemExit(f"--at inválido: {at!r} (use ISO 8601, ex.: 2026-12-29T10:25:00+00:00)")
    return PF._agora(txt)


def _clip_filtro(raw: str) -> str:
    txt = str(raw or "").strip().upper()
    if not txt:
        return ""
    m = re.fullmatch(r"C?(\d+)", txt)
    if not m:
        raise SystemExit(f"--clip inválido: {raw!r} (ex.: C001)")
    return f"C{int(m.group(1)):03d}"


def classificar_item(published_at: str, submit_at: str, agora_iso: str) -> dict:
    """invalido PRIMEIRO (submit_at presente mas ilegível OU published_at
    ausente/ilegível: listing nunca promete enviável; o gate do postjob
    bloqueia nomeado) / expired (agora > published+30min) / scheduled
    (agora < submit_at, mostra faltam) / due (agora >= submit_at e dentro
    da janela)."""
    rest = PF.restantes_s(published_at, agora_iso) if published_at else None
    faltam = PF.faltam_s(submit_at, agora_iso) if submit_at else None
    if (submit_at and faltam is None) or PF._dt(published_at) is None:
        estado = "invalido"
    elif rest is not None and rest < 0:
        estado = "expired"
    elif faltam is not None and faltam > 0:
        estado = "scheduled"
    else:
        estado = "due"
    return {"estado": estado, "faltam_s": faltam, "restantes_s": rest}


def _fonte_adocao(clip: str, platform: str, url: str, plat: dict, ledger: dict):
    """(submission_id, fonte, em_iso) de evidência JÁ existente p/ adoção
    sem reenvio — I1 ESTRITO: exige URL de evidência NÃO-VAZIA e igual
    (normalizada) à URL do item. Ledger: sub.url/sub.url_post. Job:
    url_post/submitted_url/submission_url ou o próprio url do job quando
    há submission_id. Evidência sem URL ou com URL divergente NÃO adota
    (o item segue o fluxo due/scheduled/expired normal).
    ("", "", "") = nada para adotar."""
    alvo = _norm_url(url)
    if not alvo:
        return "", "", ""
    sub = ledger.get((clip, platform), {}) or {}
    if sub and sub.get("ok") is not False:
        sub_url = str(sub.get("url") or sub.get("url_post") or "").strip()
        if sub_url and _norm_url(sub_url) == alvo:
            sid = str(sub.get("submission_id") or "").strip()
            if sid or sub.get("ok") is True:
                return sid, "ledger CR/Whop (contentrewards_submissoes)", \
                    str(sub.get("em") or sub.get("submitted_at") or "")
    sid_job = str((plat or {}).get("submission_id") or "").strip()
    if sid_job:
        ev_url = str((plat or {}).get("url_post") or (plat or {}).get("submitted_url")
                     or (plat or {}).get("submission_url") or (plat or {}).get("url") or "").strip()
        if ev_url and _norm_url(ev_url) == alvo:
            return sid_job, "submission_id ja registrado no job/indice", ""
    return "", "", ""


def listar_fila(state_dir, perfil, agora_iso: str, clip_filtro: str = "",
                platform_filtro: str = "") -> list[dict]:
    """Candidatos da fila: verify done + URL viva + submit pendente (status
    != submitted/deleted, fase submit != done). Leitura pura (zero escrita)
    via donos únicos: `coletar_posts_publicados` + `load_job` + ledger."""
    base = Path(state_dir)
    rows = PJ.coletar_posts_publicados(base, perfil or {})
    ledger = PJ._submissoes_cr(base)
    cache_job: dict[str, dict | None] = {}

    def _job_de(clip):
        if clip not in cache_job:
            cache_job[clip] = PJ.load_job(base, clip) \
                if PJ.job_path(base, clip).is_file() else None
        return cache_job[clip]

    fila = []
    for row in rows:
        clip, pl = row["clip"], row["platform"]
        if clip_filtro and clip != clip_filtro:
            continue
        if platform_filtro and pl != platform_filtro:
            continue
        job = _job_de(clip)
        if job is None:
            continue  # sem job.json não há verify provado: fora da fila
        plat = (job.get("platforms") or {}).get(pl) or {}
        if str(plat.get("status") or "") in ("submitted", "deleted"):
            continue
        if PJ.phase_done(job, pl, "submit") or not PJ.phase_done(job, pl, "verify"):
            continue
        url = str(plat.get("url") or row.get("url") or "")
        if not url:
            continue
        published_at = str(plat.get("published_at") or plat.get("uploaded_at")
                           or row.get("published_at") or "")
        submit_at = str(plat.get("submit_at") or row.get("submit_at") or "")
        cls = classificar_item(published_at, submit_at, agora_iso)
        sid_ex, fonte_ex, em_ex = _fonte_adocao(clip, pl, url, plat, ledger)
        fila.append({
            "clip": clip, "platform": pl, "url": url,
            "published_at": published_at, "submit_at": submit_at,
            "deadline": PF.deadline_de(published_at) if published_at else "",
            "estado": cls["estado"], "faltam_s": cls["faltam_s"],
            "restantes_s": cls["restantes_s"],
            "submission_id_existente": sid_ex, "adocao_fonte": fonte_ex,
            "adocao_em": em_ex, "resultado": "", "nota": "",
        })
    return fila


def _extrair_resultado(res):
    """Seam -> (ok, evidencia, submission_id, erro). M5 ESTRITO: prova real
    = texto de confirmação explícito do resultado OU submission_id lido do
    resultado. http sozinho e acao=pular sem sid/evidência NÃO viram texto
    fabricado: evidencia volta "" e quem chama bloqueia `sem_evidencia`."""
    if res is True:
        return True, "", "", ""
    if res is False or res is None:
        return False, "", "", "seam retornou sem sucesso"
    if isinstance(res, str):
        return True, res.strip(), "", ""
    if isinstance(res, dict):
        ev = str(res.get("evidencia") or res.get("confirmacao")
                 or res.get("evidence") or "").strip()
        sid = str(res.get("submission_id") or "").strip()
        if not ev and sid:
            ev = f"submission_id={sid} (lido do resultado do destino)"
        ok = res.get("ok")
        if ok is None:
            ok = bool(ev or sid)
        return bool(ok), ev, sid, str(res.get("erro") or "")
    return False, "", "", f"retorno de seam inesperado: {type(res).__name__}"


def _submeter_real(a, campanha, state_dir, clip: str, platform: str, url: str,
                   perfil=None) -> dict:
    """Caminho REAL pelo dono único: destino_submissao -> contentrewards.
    submeter (crsubmit p/ CR, whopsubmit p/ Whop/Reach). Destino não
    resolvido levanta SystemExit nomeado (nada é submetido).

    Perfil Edge do submit = `posting_profiles.<campanha>.cr_browser` (outro
    perfil, sempre o da campanha dona do item): sem --browser-id explícito
    ele manda; --browser-id divergente do perfil = `browser_divergente`
    nomeado antes de qualquer sessão."""
    _cr_perfil = str((perfil or {}).get("cr_browser") or "").strip() \
        if isinstance(perfil, dict) else ""
    _browser_cli = str(getattr(a, "browser_id", "") or "").strip()
    if _browser_cli and _cr_perfil and _browser_cli != _cr_perfil:
        raise SystemExit(
            f"browser_divergente: --browser-id {_browser_cli!r} != "
            f"posting_profiles.cr_browser {_cr_perfil!r} da campanha; "
            "nada enviado (sem --browser-id o perfil manda)")
    _browser_id_final = _browser_cli or _cr_perfil
    from factories.campaign.contentrewards import (
        destino_submissao, perfil_padrao, submeter as cr_submeter)
    root = Path(campanha.root) if getattr(campanha, "root", None) else None
    # campanha_json trivial da raiz (.clippia/campanha.json) quando existir;
    # --campaign-id da fila segue estacionado (sem flag nova nesta task).
    campanha_json = None
    if root is not None:
        try:
            import json as _json
            _p = root / ".clippia" / "campanha.json"
            if _p.is_file():
                _d = _json.loads(_p.read_text(encoding="utf-8"))
                campanha_json = _d if isinstance(_d, dict) else None
        except Exception:
            campanha_json = None
    destino = destino_submissao(root, campanha_json=campanha_json)
    cid = destino["campaign_id"]
    from factories.campaign.crsubmit import criar_sessao_factory, normalizar_url
    # CDP env fallback, molde _cr_cdp do postsend (flag > env CLIPPIA_CR_CDP_URL)
    _cdp = str(getattr(a, "cr_cdp_url", "") or os.environ.get("CLIPPIA_CR_CDP_URL", "") or "").strip()
    sessao_factory, _modo = criar_sessao_factory(
        browser=str(getattr(a, "browser", "auto") or "auto"),
        perfil=perfil_padrao(str(getattr(a, "cr_profile", "") or "")),
        headless=bool(getattr(a, "headless", False)),
        cdp_url=_cdp,
        browser_id=_browser_id_final)
    # ledger_norm espelhando o postsend: só ok, só desta campaign_id (legado sem id conta)
    ledger_norm = {normalizar_url(s.get("url", ""))
                   for s in PJ._submissoes_cr(state_dir).values()
                   if isinstance(s, dict) and s.get("ok") and s.get("url")
                   and str(s.get("campaign_id") or "") in ("", cid)}
    saida = cr_submeter(cid, [{"platform": platform, "url": url}], destino=destino,
                        sessao_factory=sessao_factory, ledger_norm=ledger_norm)
    resultados = (saida or {}).get("resultados") or []
    # match ESTRITO por plataforma + URL normalizada igual (M2/I1)
    match = next((r for r in resultados
                  if str(r.get("plataforma") or r.get("platform") or "").lower() == platform
                  and r.get("url") and _norm_url(str(r["url"])) == _norm_url(url)),
                 None)
    if match is None:
        return {"ok": False, "erro": "sem_resultado_da_submissao: destino nao retornou resultado com a url do item"}
    return {"ok": bool(match.get("ok")), "acao": str(match.get("acao") or ""),
            "erro": str(match.get("erro") or ""),
            "evidencia": str(match.get("evidencia") or match.get("confirmacao") or ""),
            "submission_id": str(match.get("submission_id") or ""),
            "http": match.get("http", 0)}


def _nota_listagem(e: dict) -> str:
    if e["estado"] == "invalido":
        if PF._dt(e.get("published_at")) is None:
            return (f"published_at_invalido: {e.get('published_at')!r} nao e ISO legivel "
                    "(gate bloqueia nomeado; corrija o estado — listing nunca promete enviavel)")
        return (f"submit_at_invalido: {e['submit_at']!r} nao e ISO legivel "
                "(gate bloqueia nomeado; corrija o estado — listing nunca promete enviavel)")
    if e["estado"] == "scheduled":
        return (f"submit_agendado_para {e['submit_at']} "
                f"(faltam {e['faltam_s']}s; estado em disco — rode de novo depois, nada fica aberto esperando)")
    if e["estado"] == "expired":
        return "janela do CR expirada (published+30min); nada submetido sem aceite explícito (--force-expired)"
    if e.get("adocao_fonte"):
        return f"due; envio ja evidenciado ({e['adocao_fonte']}) — com --submit a fila adota, sem reenviar"
    return "due: dentro da janela e no horario agendado; submeta com --submit"


def _max_tentativas_submit(perfil) -> int:
    """Teto `submit_max_attempts` do perfil (loader valida 1..10 no YAML;
    ausente/direto inválido = default 3)."""
    v = perfil.get("submit_max_attempts", 3) if isinstance(perfil, dict) else 3
    return v if type(v) is int and v >= 1 else 3


def _limpar_submit_intent(job: dict, platform: str) -> None:
    """Limpa o intent (None) preservando `tentativas` — chamar ANTES do
    save_job final do caminho que marca done (sucesso ou adoção)."""
    plat = (job.get("platforms") or {}).get(platform)
    if isinstance(plat, dict):
        plat["submit_intent"] = None


def _adotar(state_dir, perfil, clip: str, platform: str, sid: str, fonte: str,
            em_iso: str, agora_iso: str):
    """Marca submit done a partir da evidência já existente (ledger/job),
    com ZERO chamadas externas. Via _run_submit com o relógio do envio
    real (em) quando legível; se o gate de janela ainda bloquear um fato
    já evidenciado, registra o fato direto (sem novo envio)."""
    job = PJ.load_job(state_dir, clip)
    plat = (job.get("platforms") or {}).get(platform) or {}
    ev = (f"adotado_sem_reenvio: submission_id={sid} ({fonte})" if sid
          else f"adotado_sem_reenvio: envio ja cadastrado ({fonte})")
    at = em_iso if em_iso and PF._dt(em_iso) else agora_iso
    ctx = PJ.JobContext(job=job, platform=platform, perfil=perfil or {}, mp4=None,
                        evidencia=ev, at=at, submission_id=sid)
    r = PJ.run_phase(ctx, "submit")
    if r.state == "done":
        _limpar_submit_intent(job, platform)
        PJ.save_job(state_dir, job)
        return True, r.note + " [adotado_sem_reenvio]"
    if r.state == "skipped":
        return True, r.note + " [adotado_sem_reenvio]"
    if "expirada" not in r.note:
        # I2: bloqueio cedo (submit_agendado) NUNCA registra — item scheduled
        # não é marcado done por adoção nesta run.
        return False, r.note
    # fato já evidenciado fora da janela atual: registra sem novo envio
    plat = job["platforms"][platform]
    pub = str(plat.get("published_at") or plat.get("uploaded_at") or "")
    dentro = PF.dentro_janela(pub, at) if pub else False
    plat.update(submitted_at=at, evidencia=ev, dentro_janela=bool(dentro),
                submit_atrasado=not bool(dentro), submit_adotado=True,
                submit_intent=None)
    if sid:
        plat["submission_id"] = sid
    PJ.mark_phase(job, platform, "submit", state="done",
                  note=f"{ev}; registro de fato ja evidenciado (gate atual: {r.note[:160]})")
    job["platforms"][platform]["status"] = "submitted"
    PJ.save_job(state_dir, job)
    return True, f"adotado_sem_reenvio (registro direto do fato evidenciado; gate: {r.note[:160]})"


def _lock_path(state_dir) -> Path:
    return Path(state_dir) / "submit-queue.lock"


def _adquirir_lock_fila(state_dir):
    """Trava cross-processo NÃO-bloqueante da fila (instância única):
    `<state_dir>/submit-queue.lock` com `msvcrt.locking` LK_NBLCK no
    Windows / `fcntl.flock` LOCK_EX|LOCK_NB no POSIX — uma tentativa, sem
    polling/sleep. Retorna o handle segurado (liberar em
    `_liberar_lock_fila`); indisponível = SystemExit nomeado ANTES de
    qualquer envio. A morte do processo libera o lock de SO sozinho —
    sem lógica de PID/stale."""
    path = _lock_path(state_dir)
    fh = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fh = open(path, "a+b")
        fh.seek(0)
        if not fh.read(1):
            fh.write(b"\0")
            fh.flush()
        fh.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        if fh is not None:
            try:
                fh.close()
            except OSError:
                pass
        raise SystemExit(
            f"submit_queue_lock: lock indisponivel em {path} "
            f"(outra instancia do submit-queue ativa); nada enviado [{exc}]") from exc
    return fh


def _liberar_lock_fila(fh) -> None:
    """Unlock + close da trava da fila (chamar sempre em `finally`)."""
    if fh is None:
        return
    try:
        try:
            fh.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
    finally:
        try:
            fh.close()
        except OSError:
            pass


def _resolver_contexto_submit_queue(a, campanha, perfil, state_dir):
    """(campanha, state_p, perfil_r) da fila — resolução única usada pela
    trava (wrapper) e pelo corpo, p/ os dois olharem o mesmo estado/perfil."""
    if campanha is None:
        from core.paths import Campaign
        campanha = Campaign.find(a.campaign)
    c = campanha
    _sd = str(state_dir) if state_dir else str(getattr(a, "state_dir", "") or "").strip()
    if _sd:
        state_p = Path(_sd)
    elif getattr(c, "interno", None):
        state_p = Path(c.interno) / "post"
    else:
        state_p = Path(c.root) / ".clippia" / "post"
    perfil_r = perfil
    if perfil_r is None:
        try:
            from factories.campaign.postflow import resolver_perfil
            perfil_r = resolver_perfil(a, c) or {}
        except Exception:
            perfil_r = {}
    return c, state_p, perfil_r


def cmd_submit_queue(a, campanha=None, *, submit_fn=None, state_dir=None,
                     perfil=None, posts_path=None, resolver_todas=None,
                     imprimir=True) -> dict:
    """Lista a fila (default) ou submete só os due (com --submit).

    Stateless: relê todo o estado a cada run. Sem --submit: zero escrita,
    zero rede. Com --submit: no máximo 1 tentativa por item por run,
    isolamento por item (crash de um não afeta os outros nem desfaz o que
    já foi provado e salvo), evidência real obrigatória p/ marcar done.

    Instância única: com --submit e `submit_lock` não-False no perfil
    resolvido (default True quando ausente, ex.: perfil {} de teste),
    segura a trava cross-processo ANTES de qualquer leitura/envio;
    indisponível = SystemExit nomeado (`submit_queue_lock: ...; nada
    enviado`), sem polling. Listagem nunca trava nem escreve o lock."""
    _todas = bool(getattr(a, "all_campaigns", False))
    _camp_raw = str(getattr(a, "campaign", "") or "").strip()
    if _todas and _camp_raw:
        raise SystemExit("--campaign e --all-campaigns são mutuamente "
                         "exclusivos (escolha um alvo; nada enviado)")
    if _todas:
        return _cmd_submit_queue_todas(a, submit_fn=submit_fn,
                                       resolver_todas=resolver_todas)
    if not _camp_raw and campanha is None:
        raise SystemExit("--campaign obrigatório sem --all-campaigns "
                         "(ou declare --all-campaigns; nada enviado)")
    c_r, state_r, perfil_r = _resolver_contexto_submit_queue(
        a, campanha, perfil, state_dir)
    lock_on = (perfil_r.get("submit_lock", True) is not False
               if isinstance(perfil_r, dict) else True)
    lock_fh = None
    if bool(getattr(a, "submit", False)) and lock_on:
        try:
            lock_fh = _adquirir_lock_fila(state_r)
        except SystemExit as exc:
            _causa = str(exc).splitlines()[0][:200] if str(exc) else "lock indisponível"
            if _causa.startswith("submit_queue_lock:"):
                _causa = _causa[len("submit_queue_lock:"):].strip()
            if imprimir:
                print(f"ERRO submit_queue_lock: {_causa}. "
                      f"rode: clippia submit-queue --campaign {getattr(a, 'campaign', '<campanha>')} "
                      "--submit (aguarde a run atual terminar; nada foi enviado)")
            raise
    try:
        return _cmd_submit_queue_corpo(
            a, c_r, submit_fn=submit_fn, state_dir=state_r, perfil=perfil_r,
            posts_path=posts_path, imprimir=imprimir)
    finally:
        _liberar_lock_fila(lock_fh)


def _cmd_submit_queue_corpo(a, campanha, *, submit_fn=None, state_dir=None,
                            perfil=None, posts_path=None, imprimir=True) -> dict:
    """Corpo de `cmd_submit_queue` (chamado já com a trava adquirida quando
    aplicável; a resolução abaixo é idempotente p/ valores já resolvidos)."""
    c, state_p, perfil_r = _resolver_contexto_submit_queue(
        a, campanha, perfil, state_dir)
    agora = _agora_iso(str(getattr(a, "at", "") or ""))
    clip_f = _clip_filtro(str(getattr(a, "clip", "") or ""))
    plat_f = str(getattr(a, "platform", "") or "").strip().lower()
    if plat_f and plat_f not in PLATAFORMAS:
        _clip_part = f" --clip {clip_f}" if clip_f else ""
        _sub_part = " --submit" if bool(getattr(a, "submit", False)) else ""
        print(f"ERRO plataforma_invalida: {plat_f!r} não é {', '.join(PLATAFORMAS)}. "
              f"rode: clippia submit-queue --campaign {getattr(a, 'campaign', '<campanha>')}"
              f"{_clip_part} --platform youtube{_sub_part}")
        raise SystemExit(f"--platform inválido: {plat_f!r} (use {', '.join(PLATAFORMAS)})")
    submit = bool(getattr(a, "submit", False))
    force = bool(getattr(a, "force_expired", False))
    fn = submit_fn if submit_fn is not None else SUBMIT_FN

    fila = listar_fila(state_p, perfil_r, agora, clip_f, plat_f)
    indice_p = None
    teve_ok = False
    falhas_destino: list[str] = []  # M3: SystemExit de destino por item, agregado no fim

    if not submit:
        for e in fila:
            e["resultado"] = "listado"
            e["nota"] = _nota_listagem(e)
    else:
        for e in fila:
            clip, pl = e["clip"], e["platform"]
            try:
                job = PJ.load_job(state_p, clip)  # relê antes de qualquer ação
                plat = (job.get("platforms") or {}).get(pl) or {}
                if PJ.phase_done(job, pl, "submit") or plat.get("status") == "submitted":
                    e["resultado"] = "ja_submetido_pulado"
                    e["nota"] = "submit ja provado no estado relido; zero chamadas externas"
                    continue
                if plat.get("status") == "deleted":
                    e["resultado"] = "pulado_deletado"
                    e["nota"] = "status deleted no estado relido; nada submetido"
                    continue
                url = str(plat.get("url") or e["url"])
                e["url"] = url
                # I2: scheduled NUNCA é marcado done nesta run — nem por
                # adoção. Pula adoção inteira; run depois do submit_at adota.
                if e["estado"] == "scheduled":
                    e["resultado"] = "pulado_agendado"
                    e["nota"] = (f"submit_agendado_para {e['submit_at']} (faltam {e['faltam_s']}s; "
                                 "nada enviado nem adotado)")
                    continue
                # invalido PRIMEIRO: nunca adota nem submete nesta run — nem
                # com --force-expired (force só levanta o gate "expirada").
                if e["estado"] == "invalido":
                    e["resultado"] = "bloqueado"
                    e["nota"] = _nota_listagem(e)
                    continue
                # Dedupe (due/expired): fato já evidenciado com URL igual é
                # adotado com zero chamadas — registrar envio real passado
                # não é envio novo; force-expired não se aplica à adoção.
                ledger = PJ._submissoes_cr(state_p)
                sid_ex, fonte_ex, em_ex = _fonte_adocao(clip, pl, url, plat, ledger)
                if fonte_ex:
                    ok_ad, nota_ad = _adotar(state_p, perfil_r, clip, pl, sid_ex,
                                             fonte_ex, em_ex, agora)
                    e["resultado"] = "adotado" if ok_ad else "bloqueado"
                    e["nota"] = nota_ad
                    teve_ok = teve_ok or ok_ad
                    continue
                if e["estado"] == "expired" and not force:
                    e["resultado"] = "bloqueado_expirado"
                    e["nota"] = ("janela do CR expirada (published+30min); nada submetido — "
                                 "aceite explícito com --force-expired exigido")
                    continue
                gate = PJ.submit_gate(job, pl, now_ts=PJ._parse_iso(agora))
                if gate and not (force and e["estado"] == "expired" and "expirada" in gate):
                    e["resultado"] = "bloqueado"
                    e["nota"] = gate
                    continue
                # Intent/outbox + teto de tentativas (gate já aprovado):
                # relê o job, barra stuck ANTES de qualquer chamada externa
                # e, senão, persiste intent+tentativas ANTES de chamar —
                # falha/sem-evidência mantém o intent em disco (prova da
                # janela de tentativa); na próxima run a adoção por URL
                # continua primeiro e, sem evidência, tenta de novo até o teto.
                job = PJ.load_job(state_p, clip)
                plat = PJ._platform(job, pl)
                try:
                    tentativas = int(plat.get("tentativas") or 0)
                except (TypeError, ValueError):
                    tentativas = 0
                max_tent = _max_tentativas_submit(perfil_r)
                if tentativas >= max_tent:
                    e["resultado"] = "bloqueado_stuck"
                    e["nota"] = (f"bloqueado_stuck: tentativas={tentativas} >= "
                                 f"submit_max_attempts={max_tent} (teto atingido; "
                                 "nada enviado — adoção por URL com evidência "
                                 "continua sendo tentada antes deste bloqueio)")
                    continue
                url = str(plat.get("url") or url)
                e["url"] = url
                plat["submit_intent"] = {"clip": clip, "platform": pl, "url": url,
                                         "at": agora, "attempt": tentativas + 1}
                plat["tentativas"] = tentativas + 1
                hist = plat.get("historico")
                if not isinstance(hist, list):
                    hist = []
                    plat["historico"] = hist
                hist.append({"em": agora, "evento": "submit_intent",
                             "detalhe": f"tentativa {tentativas + 1}/{max_tent} url={url}"})
                PJ.save_job(state_p, job)
                # exatamente 1 tentativa externa neste run p/ este item
                if fn is not None:
                    res = fn(clip, pl, url, "")
                else:
                    res = _submeter_real(a, c, state_p, clip, pl, url,
                                         perfil=perfil_r)
                ok, ev, sid, erro = _extrair_resultado(res)
                if not ok:
                    e["resultado"] = "falhou"
                    e["nota"] = f"submit_falhou: {erro or 'sem ok do destino'}"
                    continue
                if not ev.strip():
                    e["resultado"] = "bloqueado"
                    e["nota"] = ("sem_evidencia: submit nao provado sem confirmacao lida; "
                                 "nada marcado (item segue due p/ a proxima run)")
                    continue
                ctx = PJ.JobContext(
                    job=job, platform=pl, perfil=perfil_r or {}, mp4=None,
                    evidencia=ev, at=agora, submission_id=sid,
                    submit_force_expired=bool(force and e["estado"] == "expired"))
                r = PJ.run_phase(ctx, "submit")
                if r.state == "done":
                    _limpar_submit_intent(job, pl)
                    PJ.save_job(state_p, job)  # persiste este item antes do próximo
                    e["resultado"] = "done"
                    e["nota"] = r.note
                    teve_ok = True
                elif r.state == "skipped":
                    e["resultado"] = "ja_submetido_pulado"
                    e["nota"] = r.note
                else:
                    # blocked em memória NÃO é salvo: disco segue due (nunca half-marked)
                    e["resultado"] = "bloqueado"
                    e["nota"] = r.note
            except SystemExit as exc:
                # M3: destino/config nomeado marca SÓ este item bloqueado e
                # segue os demais; índice regenera ao fim e a run agrega a
                # falha nomeada no final (fail-closed overall, nada half-marked).
                e["resultado"] = "bloqueado"
                e["nota"] = f"destino_falhou: {exc}"
                falhas_destino.append(f"{clip}/{pl}: {exc}")
                continue
            except Exception as exc:  # isolamento por item: crash de um não derruba os outros
                e["resultado"] = "falhou"
                e["nota"] = f"{type(exc).__name__}: {str(exc)[:300]}"
                continue
        if teve_ok:
            if posts_path is not None:
                destino_idx = Path(posts_path)
            else:
                doc = getattr(c, "documentos", None)
                destino_idx = (Path(doc) if doc else Path(c.root) / "documentos") / "posts.yaml"
            indice_p = PJ.atualizar_indice_posts(state_p, perfil_r, destino_idx)

    if imprimir:
        print(f"=== submit-queue campanha={getattr(a, 'campaign', '')} agora={agora} "
              f"submit={submit} force_expired={force} ===")
        for e in fila:
            print(f"  {e['clip']} {e['platform']} estado={e['estado']} resultado={e['resultado']} "
                  f"url={e['url'] or '-'} published_at={e['published_at'] or '-'} "
                  f"submit_at={e['submit_at'] or '-'} faltam_s={e['faltam_s'] if e['faltam_s'] is not None else '-'} "
                  f"restantes_s={e['restantes_s'] if e['restantes_s'] is not None else '-'} — {e['nota']}")
        if not fila:
            print("  (fila vazia: nenhum (clipe, plataforma) com verify done, URL viva e submit pendente)")
        if indice_p is not None:
            print(f"  indice_posts: {indice_p}")
    dados = {"fila": fila, "agora": agora, "state_dir": str(state_p),
             "submit": submit, "force_expired": force,
             "indice_path": str(indice_p) if indice_p is not None else None,
             "falhas_destino": list(falhas_destino),
             "campanha": str(getattr(a, "campaign", "") or getattr(c, "name", "") or "")}
    if falhas_destino and imprimir:
        _primeira = str(falhas_destino[0]).splitlines()[0][:200]
        print(f"ERRO destino_falhou: {_primeira} (nada marcado nos itens nomeados). "
              f"rode: clippia submit-queue --campaign {dados['campanha']} "
              "(corrija o destino/campaign_id e rode de novo; já cadastrado pula pelo ledger)")
    # Dono único (preguiçoso: nextstep importa este módulo): última linha —
    # também no raise agregado abaixo — e dados["proximo_passo"].
    # Modo quieto (--all-campaigns): quem imprime o resumo é o loop, 1x só.
    if imprimir:
        from factories.campaign import nextstep as NS
        NS.imprimir_proximo_passo(dados["campanha"] or c, state_p,
                                  clip=clip_f or None, platform=plat_f or None,
                                  agora_iso=agora, dados=dados, perfil=perfil_r)
    else:
        dados["proximo_passo"] = None
    if falhas_destino and imprimir:
        # M3 fail-closed overall DEPOIS de processar todos + regenerar índice.
        exc = SystemExit("submit-queue destino falhou em "
                         f"{len(falhas_destino)} item(ns): " + "; ".join(falhas_destino)
                         + " (itens nomeados nao marcados; demais itens processados)")
        exc.dados = dados  # molde postsend: cli preserva dados no exit != 0
        raise exc
    return dados


def _resolver_todas():
    """(resolvidas, falhas) do modo --all-campaigns: 1 entrada
    (apelido, campanha, state_p, perfil) por RAIZ de campanha com
    `posting_profiles` declarado no settings — sem perfil = fora da fila
    única (nunca adivinha campanha). Alias duplicado p/ a mesma raiz conta
    1x. Falha de resolução de UMA campanha vira string nomeada em falhas,
    nunca derruba as demais."""
    try:
        from core.settings import load as _load_settings
        perfis = dict(_load_settings().campaigns.posting_profiles or {})
    except SystemExit:
        raise
    except Exception as exc:
        raise SystemExit(f"sem_posting_profiles: settings ilegível "
                         f"({type(exc).__name__}: {exc}); nada enviado")
    resolvidas, falhas, seen = [], [], set()
    for alias in sorted(perfis.keys()):
        try:
            from core.paths import Campaign
            c = Campaign.find(alias)
            chave = str(Path(getattr(c, "root", "") or alias)).lower()
            if chave in seen:
                continue
            seen.add(chave)
            state_p = Path(c.interno) / "post" if getattr(c, "interno", None) \
                else Path(c.root) / ".clippia" / "post"
            resolvidas.append((alias, c, state_p, dict(perfis.get(alias) or {})))
        except SystemExit as exc:
            falhas.append(f"{alias}: {exc}")
        except Exception as exc:
            falhas.append(f"{alias}: {type(exc).__name__}: {exc}")
    return resolvidas, falhas


def _cmd_submit_queue_todas(a, *, submit_fn=None, resolver_todas=None) -> dict:
    """Fila ÚNICA de todas as campanhas com posting_profile: loop sequencial
    isolado por campanha reusando `cmd_submit_queue` quieto (lock/intent/
    teto/adoção de cada uma intactos; perfil Edge de submit = cr_browser
    do perfil dela). Fase barata primeiro: listar todas e ordenar pelo
    deadline (menor restantes_s entre os due); com --submit e ZERO due
    (nem expired com force) nada abre browser nem entra no loop — idle
    = zero escrita. Falha de 1 campanha = nomeada no agregado, as outras
    rodam; resumo único impresso 1x no fim."""
    agora = _agora_iso(str(getattr(a, "at", "") or ""))
    clip_f = _clip_filtro(str(getattr(a, "clip", "") or ""))
    plat_f = str(getattr(a, "platform", "") or "").strip().lower()
    if plat_f and plat_f not in PLATAFORMAS:
        raise SystemExit(f"--platform inválido: {plat_f!r} "
                         f"(use {', '.join(PLATAFORMAS)})")
    submit = bool(getattr(a, "submit", False))
    force = bool(getattr(a, "force_expired", False))
    resolvidas, falhas_resolucao = (resolver_todas() if resolver_todas
                                    else _resolver_todas())
    dedup, seen = [], set()
    for alias, c, state_p, perfil in resolvidas:
        chave = str(Path(getattr(c, "root", "") or alias)).lower()
        if chave in seen:
            continue
        seen.add(chave)
        dedup.append((alias, c, state_p, perfil))
    resolvidas = dedup

    def _resumo(alias, fila_c):
        return {"campanha": alias, "itens": len(fila_c),
                "due": sum(1 for e in fila_c if e["estado"] == "due"),
                "scheduled": sum(1 for e in fila_c if e["estado"] == "scheduled"),
                "expired": sum(1 for e in fila_c if e["estado"] == "expired"),
                "invalido": sum(1 for e in fila_c if e["estado"] == "invalido"),
                "done": sum(1 for e in fila_c
                            if e.get("resultado") in ("done", "adotado"))}

    def _imprimir_resumo(fila_all, camp_resumos, falhas_all):
        print(f"=== submit-queue TODAS campanhas={len(camp_resumos)} "
              f"agora={agora} submit={submit} force_expired={force} ===")
        for cr in camp_resumos:
            print(f"  campanha={cr['campanha']} due={cr['due']} "
                  f"scheduled={cr['scheduled']} expired={cr['expired']} "
                  f"invalido={cr['invalido']} done={cr['done']}")
        for e in fila_all:
            print(f"  {e.get('campanha', '')} {e['clip']} {e['platform']} "
                  f"estado={e['estado']} resultado={e.get('resultado', '')} "
                  f"url={e['url'] or '-'} submit_at={e['submit_at'] or '-'} "
                  f"restantes_s={e['restantes_s'] if e['restantes_s'] is not None else '-'} "
                  f"— {e.get('nota', '')}")
        if not fila_all:
            print("  (fila vazia em todas as campanhas: nenhum item devido)")
        pendente_due = any(e["estado"] == "due" and e.get("resultado") in
                           ("falhou", "bloqueado", "bloqueado_stuck")
                           for e in fila_all)
        agendados = [e["submit_at"] for e in fila_all
                     if e["estado"] == "scheduled" and e["submit_at"]]
        if falhas_all or pendente_due:
            print("proximo passo: corrija o item nomeado e rode de novo: "
                  "clippia submit-queue --all-campaigns --submit "
                  "(intent/tentativas em disco; adoção por URL evita duplicar)")
        elif agendados:
            print(f"proximo passo: aguarde até {min(agendados)} e rode: "
                  "clippia submit-queue --all-campaigns --submit")
        else:
            print("proximo passo: nada devido agora; rode de novo após "
                  "publicar: clippia submit-queue --all-campaigns --submit")

    def _dados(fila_all, camp_resumos, falhas_all, falhas_destino_all):
        return {"fila": fila_all, "campanhas": camp_resumos, "agora": agora,
                "submit": submit, "force_expired": force,
                "falhas": list(falhas_all),
                "falhas_destino": list(falhas_destino_all),
                "falhas_resolucao": list(falhas_resolucao)}

    def _raise_agregado(dados, falhas_all):
        exc = SystemExit("submit-queue --all-campaigns falhou: "
                         + "; ".join(falhas_all)
                         + " (demais campanhas/itens processados)")
        exc.dados = dados
        raise exc

    if not resolvidas:
        _imprimir_resumo([], [], list(falhas_resolucao))
        dados = _dados([], [], list(falhas_resolucao), [])
        _raise_agregado(
            dados,
            [f"sem_posting_profiles: --all-campaigns sem campanha "
             f"resolvível ({'; '.join(falhas_resolucao)}); nada enviado"])

    # Fase barata (só JSON em disco): pré-lista tudo e ordena por deadline.
    pre, ordem = {}, []
    por_alias = {}
    for alias, c, state_p, perfil in resolvidas:
        fila_c = listar_fila(state_p, perfil, agora, clip_f, plat_f)
        pre[alias] = fila_c
        por_alias[alias] = (c, state_p, perfil)
        dues = [e["restantes_s"] for e in fila_c
                if e["estado"] == "due" and e["restantes_s"] is not None]
        ordem.append((min(dues) if dues else float("inf"), alias))
    ordenadas = [alias for _chave, alias in sorted(ordem)]

    falhas_all = list(falhas_resolucao)
    if submit:
        acionavel = any(e["estado"] == "due" for f in pre.values() for e in f) or \
            (force and any(e["estado"] == "expired"
                           for f in pre.values() for e in f))
        if not acionavel:
            # Idle do agendador: nenhum browser abre, nenhum lock/loop entra.
            fila_all, camp_resumos = [], []
            for alias in ordenadas:
                for e in pre[alias]:
                    e2 = dict(e)
                    e2["campanha"] = alias
                    e2["resultado"] = "listado"
                    e2["nota"] = _nota_listagem(e)
                    fila_all.append(e2)
                camp_resumos.append(_resumo(alias, pre[alias]))
            _imprimir_resumo(fila_all, camp_resumos, falhas_all)
            dados = _dados(fila_all, camp_resumos, falhas_all, [])
            if falhas_all:
                _raise_agregado(dados, falhas_all)
            return dados

    fila_all, camp_resumos, falhas_destino_all = [], [], []
    for alias in ordenadas:
        c, state_p, perfil = por_alias[alias]
        a2 = copy.copy(a)
        a2.campaign = alias
        a2.all_campaigns = False
        try:
            dados_c = cmd_submit_queue(a2, campanha=c, submit_fn=submit_fn,
                                       state_dir=state_p, perfil=perfil,
                                       imprimir=False)
        except SystemExit as exc:
            dados_c = getattr(exc, "dados", None)
            if dados_c is None:
                falhas_all.append(f"{alias}: {exc}")
                camp_resumos.append(_resumo(alias, []))
                continue
        for e in dados_c.get("fila", []):
            e2 = dict(e)
            e2["campanha"] = alias
            fila_all.append(e2)
        camp_resumos.append(_resumo(alias, dados_c.get("fila", [])))
        falhas_destino_all.extend(f"{alias}/{f}"
                                  for f in dados_c.get("falhas_destino") or [])
    falhas_all.extend(falhas_destino_all)
    _imprimir_resumo(fila_all, camp_resumos, falhas_all)
    dados = _dados(fila_all, camp_resumos, falhas_all, falhas_destino_all)
    if falhas_all:
        _raise_agregado(dados, falhas_all)
    return dados


def _add_args(p) -> None:
    """Flags do submit-queue (uma definição só: CLI registrada + standalone)."""
    p.add_argument("--campaign", default="", help="apelido de settings/campaigns.yaml (ex.: kazlic); obrigatório sem --all-campaigns")
    p.add_argument("--all-campaigns", action="store_true",
                   help="fila ÚNICA: todas as campanhas com posting_profiles declarado (loop sequencial isolado por campanha, perfil Edge cr_browser de cada uma; mutuamente exclusivo com --campaign)")
    p.add_argument("--clip", default="", help="filtro opcional: ex.: C001 (vazio = todos os clipes)")
    p.add_argument("--platform", default="", help="filtro opcional: youtube|instagram|x|tiktok|facebook")
    p.add_argument("--submit", action="store_true",
                   help="submete SÓ os itens due (evidência real obrigatória); sem esta flag só lista, zero escrita")
    p.add_argument("--force-expired", action="store_true",
                   help="aceite explícito p/ submeter item fora da janela de 30min (registrado no job como submit_force_expired)")
    p.add_argument("--at", default="", help="ISO 8601 do agora (default: relógio real) — relógio injetado p/ testes")
    p.add_argument("--state-dir", default="", help="override de testes (default: <campanha>/.clippia/post)")
    p.add_argument("--browser", choices=("auto", "extension", "cdp", "profile"), default="auto",
                   help="só p/ submit real (seam None): sessão do browser, molde contentrewards-links (default auto)")
    p.add_argument("--browser-id", default="", help="browser browse explícito do submit real (sem fallback silencioso)")
    p.add_argument("--headless", action="store_true", help="submit real sem janela visível (exige login já feito)")
    p.add_argument("--cr-cdp-url", nargs="?", const="auto", default="",
                   help="submit real via CDP em navegador já aberto (porta, 'auto' ou vazio)")
    p.set_defaults(fn=cmd_submit_queue)


def add_parser(sub) -> None:
    p = sub.add_parser("submit-queue",
                       help="fila desacoplada de submit CR/Whop: atraso é só "
                            "submit_at em disco (nenhuma guia espera); sem --submit só "
                            "lista due/scheduled/expired (zero escrita); com --submit "
                            "submete só os due com evidência real (idempotente, adotando ledger)",
                       description="Fluxo: lista/submete a fila de submit CR/Whop pelo "
                                   "submit_at em disco (nenhuma guia espera); próximo comando "
                                   "típico: siga a última linha `proximo passo:` impressa "
                                   "(due -> com --submit; scheduled -> rode de novo após o "
                                   "submit_at). NÃO faça: não submeta antes do submit_at e "
                                   "não force expired sem OK explícito (--force-expired).")
    _add_args(p)


def main(argv=None) -> int:
    """Standalone (`python -m factories.campaign.submitqueue ...`): as MESMAS
    flags do comando. Os testes chamam direto."""
    import argparse
    ap = argparse.ArgumentParser(prog="clippia submit-queue")
    _add_args(ap)
    args = ap.parse_args(argv)
    args.fn(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
