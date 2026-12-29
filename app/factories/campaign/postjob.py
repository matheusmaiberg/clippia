"""`clippia post-job`: UM comando, fases DESACOPLADAS por camada.

Fluxo por plataforma (ordem fixa):
  discover -> upload -> details -> checks -> publish -> verify -> submit

Cada camada é um módulo em `factories/campaign/layers/<fase>.py` com
contrato único `run(ctx) -> PhaseResult` e conhece SÓ o estado do job
(JOB_SCHEMA='post-job/1', uma fonte de verdade por clipe em
`<campanha>/.clippia/post/<CLIP>/job.json`, escrita via core.atomicio).
Este módulo é o ORQUESTRADOR fino: monta o contexto, despacha a camada,
aplica os gates de confiabilidade e grava o estado — nenhuma política de
plataforma mora aqui.

Confiabilidade máxima (fail-closed, nomeada, nunca silenciosa):
- discover PRIMEIRO: casa rascunho/publicado existente por título+janela
  ANTES de qualquer upload; match = nunca reenvia (retoma de details em
  diante conforme o estado da plataforma).
- upload via ponte browse: arquivo >5MiB (limite da ponte) = bloqueio
  nomeado; o MP4 vai pra raiz permitida (%TEMP%/opencode) por cópia
  verificada (tamanho+hash) antes do files.upload.
- details/checks/publish só avançam com prova registrada pela camada
  (a aba NÃO publica antes de checks concluir — processamento do vídeo).
- verify: URL pública viva validada (postflow.validar_url_publica) +
  handle da marca; sem verify, submit é bloqueado.
- submit: só com verify done E dentro da janela de 30min (relógio por
  plataforma); fora da janela = bloqueio nomeado (nada é submetido
  presumindo sucesso; evidência precisa ser lida).
- --dry-run: monta o plano, assert profiles (status read-only) e NÃO
  escreve estado nem chama a ponte de escrita.
- Resume idempotente: fase com prova (`done`) é pulada; URL divergente
  já registrada = erro nomeado `ja_postado:<plataforma>` (delegado ao
  postflow.aplicar_uploaded, dono único da regra).

O driving fino (snapshot/upload/fill/wait_for no Studio/Reel/composer)
roda no agente MCP browse com `browser:` explícito; cada camada declara
no PhaseResult o que o agente deve executar quando a prova não vem do
CLI (ex.: executor=browse_mcp_agente + acao/pagina/esperar_ate vindos do
postflow.montar_fila — fonte única da fila). Plataformas novas entram
por perfil (settings posting_profiles) + camada existente, sem tocar
neste orquestrador.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

PHASES = ("discover", "upload", "details", "checks", "publish", "verify", "submit")
JOB_SCHEMA = "post-job/1"
UPLOAD_LIMIT_BYTES = 5 * 1024 * 1024
SUBMIT_WINDOW_SECONDS = 30 * 60
VERIFY_STATES = ("done",)

# ------------------------------------------------------------------ relógio
def _now_ts() -> float:
    import time
    return time.time()


def _now_iso(ts=None) -> str:
    return datetime.fromtimestamp(ts or _now_ts(), tz=timezone.utc).isoformat(timespec="seconds")


def _parse_iso(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


# ------------------------------------------------------------------ estado do job
def job_path(state_dir, clip: str) -> Path:
    return Path(state_dir) / str(clip).upper().replace("/", "_") / "job.json"


def _platform_new() -> dict:
    return {"status": "pending", "url": "", "video_id": "", "uploaded_at": "",
            "published_at": "", "submitted_at": "", "evidencia": "",
            "dentro_janela": None, "submit_atrasado": None, "tentativas": 0,
            "verificacao_falhas": 0, "bloqueado_motivo": "", "atualizado_em": "",
            "phases": {}, "historico": []}


def load_job(state_dir, clip: str) -> dict:
    p = job_path(state_dir, clip)
    if p.is_file():
        from core.atomicio import read_json
        job = read_json(p)
        if isinstance(job, dict) and job.get("schema") == JOB_SCHEMA:
            job.setdefault("platforms", {})
            return job
        # arquivo estranho/schema antigo: nunca sobrescrever às cegas
        raise ValueError(f"job inválido em {p} (esperado schema {JOB_SCHEMA})")
    return {"schema": JOB_SCHEMA, "clip": str(clip).upper(),
            "created_at": _now_iso(), "platforms": {}}


def save_job(state_dir, job: dict) -> Path:
    from core.atomicio import write_json
    p = job_path(state_dir, job["clip"])
    write_json(p, job, indent=2)
    return p


def _platform(job: dict, platform: str) -> dict:
    pl = str(platform or "").strip().lower()
    return job.setdefault("platforms", {}).setdefault(pl, _platform_new())


def phase_done(job: dict, platform: str, phase: str) -> bool:
    return (_platform(job, platform).get("phases") or {}).get(phase, {}).get("state") in VERIFY_STATES


def mark_phase(job: dict, platform: str, phase: str, state: str = "done", note: str = "") -> dict:
    p = _platform(job, platform)
    p.setdefault("phases", {})[phase] = {"state": state, "at": _now_iso(), "note": str(note)[:500]}
    p["atualizado_em"] = _now_iso()
    return job


def set_platform_field(job: dict, platform: str, key: str, value) -> dict:
    _platform(job, platform)[key] = value
    return job


def next_phase(job: dict, platform: str) -> str | None:
    for ph in PHASES:
        if not phase_done(job, platform, ph):
            return ph
    return None


# ------------------------------------------------------------------ núcleo puro (sem ponte)
def discover_match(videos, expected_title: str, *, handle=None, now_ts=None,
                   window_seconds: int = 48 * 3600):
    """Casa rascunho/publicado existente por título (normalizado) na janela.
    Retorna o match mais recente ou None. Handle, quando dado, é filtro
    adicional (nunca casa vídeo de outro canal)."""
    def norm(s):
        return re.sub(r"\s+", " ", str(s or "").strip().lower())
    want = norm(expected_title)
    if not want:
        return None
    now = now_ts or _now_ts()
    matches = []
    for v in videos or []:
        if norm(v.get("title", "")) != want:
            continue
        if handle:
            h = norm(str(v.get("handle") or "").lstrip("@"))
            if h and h != norm(str(handle).lstrip("@")):
                continue
        up = _parse_iso(v.get("uploaded_at"))
        if up is not None and now - up > window_seconds:
            continue
        matches.append(v)
    if not matches:
        return None
    matches.sort(key=lambda v: _parse_iso(v.get("uploaded_at")) or 0, reverse=True)
    return matches[0]


def upload_blocker(mp4) -> str | None:
    """Bloqueio nomeado de upload: ausente ou > limite da ponte (5MiB)."""
    mp4 = Path(mp4) if mp4 else None
    if mp4 is None or not mp4.is_file():
        return f"mp4 ausente: {mp4}"
    size = mp4.stat().st_size
    if size > UPLOAD_LIMIT_BYTES:
        return (f"arquivo {size / (1024 * 1024):.1f}MiB excede o limite da ponte browse "
                f"({UPLOAD_LIMIT_BYTES // (1024 * 1024)}MiB): publicar via Postiz ou reduzir o arquivo; "
                f"nenhum upload tentado")
    return None


def submit_gate(job: dict, platform: str, *, now_ts=None) -> str | None:
    """None = liberado. Bloqueia sem verify, sem URL, ou fora de 30min."""
    p = _platform(job, platform)
    if not phase_done(job, platform, "verify"):
        return "verify não concluído: URL viva ainda não conferida (submit bloqueado)"
    if not p.get("url"):
        return "url viva ausente no estado (submit bloqueado)"
    pub = _parse_iso(p.get("published_at") or p.get("uploaded_at"))
    now = now_ts or _now_ts()
    if pub is not None and now - pub > SUBMIT_WINDOW_SECONDS:
        return (f"janela de {SUBMIT_WINDOW_SECONDS // 60}min do CR expirada "
                f"({int(now - pub)}s desde a publicação); submit bloqueado — aceite explícito exigido")
    return None


# ------------------------------------------------------------------ camadas (desacopladas)
@dataclass
class PhaseResult:
    phase: str
    platform: str
    state: str  # done | blocked | pending | skipped
    note: str = ""
    fields: dict = field(default_factory=dict)
    next_action: str = ""


@dataclass
class JobContext:
    job: dict
    platform: str
    perfil: dict
    mp4: Path | None
    dry_run: bool = False
    videos: list = field(default_factory=list)          # listagem do discover (agente)
    titulo: str = ""
    legenda: str = ""
    url: str = ""                                        # url viva observada (verify/publish)
    video_id: str = ""
    evidencia: str = ""                                  # confirmação lida (submit)
    at: str = ""                                         # relógio injetado (testes)
    bloqueios_perfil: list = field(default_factory=list)
    preflight_erros: tuple = ()                          # erros do pré-voo (gate)


def _gate_perfil(ctx: JobContext, rotulo: str) -> str | None:
    for b in ctx.bloqueios_perfil or []:
        if b.get("perfil") == rotulo:
            return f"perfil_{rotulo}: {b.get('motivo', '')} — {b.get('acao', '')}"
    return None


def _sync_status(ctx: JobContext) -> None:
    """Espelha o status agregado da plataforma a partir das fases provadas."""
    p = _platform(ctx.job, ctx.platform)
    if phase_done(ctx.job, ctx.platform, "submit"):
        p["status"] = "submitted"
    elif p.get("status") == "blocked":
        pass
    elif phase_done(ctx.job, ctx.platform, "verify") and p.get("url"):
        p["status"] = "uploaded"
    p["atualizado_em"] = ctx.at or _now_iso()


def _fila_passo(ctx: JobContext) -> dict:
    from factories.campaign.postflow import montar_fila
    fila = montar_fila(ctx.perfil, None, [ctx.platform])
    return fila[0] if fila else {}


# --- camada: discover -----------------------------------------------------------
def _run_discover(ctx: JobContext) -> PhaseResult:
    pl = ctx.platform
    # idempotente: já descoberto neste job -> prova existente, pula a listagem
    if phase_done(ctx.job, pl, "discover"):
        return PhaseResult("discover", pl, "skipped", note="discover já provado neste job (resume)")
    gate = _gate_perfil(ctx, "postagem")
    if gate:
        return PhaseResult("discover", pl, "blocked", note=gate)
    handle = (ctx.perfil.get("handles") or {}).get(pl, "")
    match = discover_match(ctx.videos, ctx.titulo, handle=handle or None)
    if match:
        fields = {"video_id": str(match.get("id") or match.get("video_id") or "")}
        url = str(match.get("url") or "")
        if url:
            fields["url"] = url
        if str(match.get("status") or "").strip().lower() in ("published", "public", "publicado"):
            fields["published_at"] = str(match.get("uploaded_at") or ctx.at or _now_iso())
        return PhaseResult("discover", pl, "done",
                           note=f"match existente id={fields.get('video_id') or '-'} url={url or '-'} (nunca reenviar)",
                           fields=fields,
                           next_action="retomar de details/checks/publish conforme o estado; match publicado -> verify")
    return PhaseResult("discover", pl, "done",
                       note="nenhum rascunho/publicado casado por título+janela; upload liberado",
                       next_action="upload")


# --- camada: upload -------------------------------------------------------------
def _run_upload(ctx: JobContext) -> PhaseResult:
    pl = ctx.platform
    if not phase_done(ctx.job, pl, "discover"):
        return PhaseResult("upload", pl, "blocked", note="discover não concluído: rode a fase discover antes (nunca enviar às cegas)")
    if phase_done(ctx.job, pl, "upload"):
        return PhaseResult("upload", pl, "skipped", note="upload já provado neste job (resume)")
    gate = _gate_perfil(ctx, "postagem")
    if gate:
        return PhaseResult("upload", pl, "blocked", note=gate)
    if ctx.mp4 is not None:
        blocker = upload_blocker(ctx.mp4)
        if blocker:
            _platform(ctx.job, pl)["status"] = "blocked"
            _platform(ctx.job, pl)["bloqueado_motivo"] = blocker
            return PhaseResult("upload", pl, "blocked", note=blocker)
    passo = _fila_passo(ctx)
    vid = ctx.video_id or _platform(ctx.job, pl).get("video_id", "")
    if vid:
        return PhaseResult("upload", pl, "done",
                           note=f"upload provado video_id={vid} executor={passo.get('executor_postagem','browse_mcp_agente')}",
                           fields={"video_id": vid},
                           next_action="details")
    return PhaseResult("upload", pl, "pending",
                       note=f"mp4_ok executor={passo.get('executor_postagem','browse_mcp_agente')} "
                            f"pagina={passo.get('pagina_postagem','')} (files.upload via agente; cópia p/ %TEMP% se fora da raiz)",
                       next_action=f"agente MCP browse (browser={ctx.perfil.get('browser','')}): upload -> registrar video_id/url com --video-id/--url na fase upload")


# --- camada: details ------------------------------------------------------------
def _run_details(ctx: JobContext) -> PhaseResult:
    pl = ctx.platform
    if phase_done(ctx.job, pl, "details"):
        return PhaseResult("details", pl, "skipped", note="details já provado neste job (resume)")
    if not phase_done(ctx.job, pl, "upload") and not _platform(ctx.job, pl).get("video_id"):
        return PhaseResult("details", pl, "blocked", note="sem upload/match: details exige video_id (upload ou discover com match)")
    gate = _gate_perfil(ctx, "postagem")
    if gate:
        return PhaseResult("details", pl, "blocked", note=gate)
    if getattr(ctx, "prova", ""):
        return PhaseResult("details", pl, "done",
                           note=f"titulo/legenda conferidos: {ctx.titulo[:60]!r} (prova: {ctx.prova})",
                           next_action="checks")
    return PhaseResult("details", pl, "pending",
                       note=f"preencher titulo/legenda ({ctx.titulo[:60]!r}) via agente; legenda validada por caption_requires no plano do post",
                       next_action='agente MCP browse: fill título/descrição -> registrar prova com --phase details --evidence "<texto lido na aba>"')


# --- camada: checks (processamento do vídeo) ------------------------------------
def _run_checks(ctx: JobContext) -> PhaseResult:
    pl = ctx.platform
    if phase_done(ctx.job, pl, "checks"):
        return PhaseResult("checks", pl, "skipped", note="checks já provado neste job (resume)")
    if not phase_done(ctx.job, pl, "details"):
        return PhaseResult("checks", pl, "blocked", note="details não concluído: checks só roda após título/legenda")
    passo = _fila_passo(ctx)
    if getattr(ctx, "prova", ""):
        return PhaseResult("checks", pl, "done",
                           note=f"processamento concluído (prova: {ctx.prova})",
                           next_action="publish")
    return PhaseResult("checks", pl, "pending",
                       note=f"esperar processamento concluir (wait_for por texto, nunca sleep fixo): {passo.get('esperar_ate','')}",
                       next_action='agente MCP browse: wait_for conclusão dos checks/processamento -> registrar prova com --phase checks --evidence "<texto lido>"')


# --- camada: publish --------------------------------------------------------------
def _run_publish(ctx: JobContext) -> PhaseResult:
    pl = ctx.platform
    p = _platform(ctx.job, pl)
    if phase_done(ctx.job, pl, "publish"):
        return PhaseResult("publish", pl, "skipped", note="publish já provado neste job (resume)")
    if not phase_done(ctx.job, pl, "checks"):
        return PhaseResult("publish", pl, "blocked", note="checks não concluído: a aba NÃO publica antes do processamento terminar")
    gate = _gate_perfil(ctx, "postagem")
    if gate:
        return PhaseResult("publish", pl, "blocked", note=gate)
    if ctx.preflight_erros:
        return PhaseResult("publish", pl, "blocked",
                           note="pré-voo com ERRO: " + "; ".join(ctx.preflight_erros[:3]) + " (corrija ou aceite explícito)")
    url = ctx.url or p.get("url", "")
    fields = {}
    if url:
        fields["url"] = url
        fields["published_at"] = ctx.at or _now_iso()
    return PhaseResult("publish", pl, "done" if url else "pending",
                       note=f"publicar (visibilidade pública) via agente -> capturar URL viva; executar_ate={_fila_passo(ctx).get('esperar_ate','')}",
                       fields=fields,
                       next_action="agente MCP browse: publicar -> capturar URL viva -> --phase publish --url <URL_VIVA>")


# --- camada: verify ---------------------------------------------------------------
def _run_verify(ctx: JobContext) -> PhaseResult:
    pl = ctx.platform
    p = _platform(ctx.job, pl)
    if phase_done(ctx.job, pl, "verify"):
        return PhaseResult("verify", pl, "skipped", note="verify já provado neste job (resume)")
    if not phase_done(ctx.job, pl, "publish"):
        return PhaseResult("verify", pl, "blocked", note="publish não concluído: verify exige publicação prévia")
    from factories.campaign.postflow import validar_url_publica
    handle = (ctx.perfil.get("handles") or {}).get(pl, "")
    url = ctx.url or p.get("url", "")
    if not url:
        return PhaseResult("verify", pl, "blocked", note="url viva ausente: capture a URL pública pós-publicação (Shorts/Reel/status)")
    if not validar_url_publica(pl, url, handle=handle):
        return PhaseResult("verify", pl, "blocked",
                           note=f"url_publica_invalida:{pl}: {url!r} não é a URL viva da plataforma/handle {handle or '-'}")
    fields = {"url": url}
    if not p.get("published_at"):
        fields["published_at"] = ctx.at or _now_iso()
    return PhaseResult("verify", pl, "done", note=f"URL viva conferida: {url} (handle {handle or '-'})",
                       fields=fields, next_action="submit (CR, <=30min)")


# --- camada: submit (Content Rewards) --------------------------------------------
def _run_submit(ctx: JobContext) -> PhaseResult:
    pl = ctx.platform
    p = _platform(ctx.job, pl)
    if phase_done(ctx.job, pl, "submit"):
        return PhaseResult("submit", pl, "skipped", note="submit já provado neste job (resume)")
    gate = submit_gate(ctx.job, pl, now_ts=_parse_iso(ctx.at) if ctx.at else None)
    if gate:
        return PhaseResult("submit", pl, "blocked", note=gate)
    gate_cr = _gate_perfil(ctx, "cr")
    if gate_cr:
        return PhaseResult("submit", pl, "blocked", note=gate_cr)
    evidencia = str(ctx.evidencia or "").strip()
    if not evidencia:
        return PhaseResult("submit", pl, "blocked",
                           note="sem_evidencia: submit só é provado com a confirmação lida no CR ('Clipe enviado')")
    from factories.campaign.postflow import dentro_janela, JANELA_SUBMIT_MIN
    pub = p.get("published_at") or p.get("uploaded_at", "")
    dentro = dentro_janela(pub, ctx.at or _now_iso()) if pub else False
    fields = {"submitted_at": ctx.at or _now_iso(), "evidencia": evidencia,
              "dentro_janela": bool(dentro), "submit_atrasado": not bool(dentro)}
    return PhaseResult("submit", pl, "done",
                       note=f"CR confirmado ({evidencia[:80]!r}); dentro_janela={dentro} (limite {JANELA_SUBMIT_MIN}min)",
                       fields=fields)


LAYERS = {
    "discover": _run_discover,
    "upload": _run_upload,
    "details": _run_details,
    "checks": _run_checks,
    "publish": _run_publish,
    "verify": _run_verify,
    "submit": _run_submit,
}


def run_phase(ctx: JobContext, phase: str) -> PhaseResult:
    """Despacha UMA camada. Aplica fields/prova ao job (exceto dry-run) e
    sincroniza o status agregado. Nunca chama a ponte de escrita: camadas
    retornam `pending` com next_action quando a prova é do agente MCP."""
    fn = LAYERS.get(phase)
    if fn is None:
        return PhaseResult(phase, ctx.platform, "blocked", note=f"fase desconhecida: {phase!r}")
    r = fn(ctx)
    if r.state in ("blocked", "pending"):
        mark_phase(ctx.job, ctx.platform, phase, state=r.state, note=r.note)
    elif r.state == "done":
        for k, v in (r.fields or {}).items():
            set_platform_field(ctx.job, ctx.platform, k, v)
        mark_phase(ctx.job, ctx.platform, phase, state="done", note=r.note)
        if phase == "publish" and not _platform(ctx.job, ctx.platform).get("uploaded_at"):
            set_platform_field(ctx.job, ctx.platform, "uploaded_at",
                               _platform(ctx.job, ctx.platform).get("published_at", ""))
    _sync_status(ctx)
    return r


# ------------------------------------------------------------------ CLI (orquestrador)
def _clip_id(raw: str) -> str:
    m = re.search(r"(\d+)", str(raw or ""))
    return f"C{int(m.group(1)):03d}" if m else str(raw or "").upper()


def _fmt_job(job: dict) -> str:
    lines = [f"job {job.get('clip')} ({job.get('schema')}) criado em {job.get('created_at')}"]
    for platform, p in sorted((job.get("platforms") or {}).items()):
        done = [ph for ph in PHASES if (p.get("phases") or {}).get(ph, {}).get("state") == "done"]
        pend = [ph for ph in PHASES if ph not in done]
        lines.append(f"{platform}: status={p.get('status','-')} url={p.get('url') or '-'} "
                     f"video_id={p.get('video_id') or '-'} feito={','.join(done) or '-'} pendente={','.join(pend) or '-'}")
        for ph in PHASES:
            st = (p.get("phases") or {}).get(ph)
            if st and st.get("state") != "done":
                lines.append(f"  {ph}: {st['state']} ({str(st.get('note',''))[:140]})")
    return "\n".join(lines)


def _resolve_mp4(campanha, folder, a) -> Path:
    from factories.campaign.postflow import _mp4_resolvido
    return _mp4_resolvido(folder, a)


def cmd_post_job(a, campanha=None) -> dict:
    """UM comando: --phase <fase> (default: próxima pendente) por plataforma.
    Sem --phase, roda a PRÓXIMA fase pendente da plataforma (resume)."""
    from core.cliplayout import parse_clip_ref
    if campanha is None:
        from core.paths import Campaign
        campanha = Campaign.find(a.campaign)
    c = campanha
    from factories.campaign.postflow import (resolver_perfil, montar_fila,
                                             assert_perfis, buscar_status_browse,
                                             _preflight, _textos_resolvidos, validar_legenda)
    perfil = resolver_perfil(a, c)
    if not perfil:
        raise SystemExit(f"sem_perfil_postagem: campanha {a.campaign!r} sem posting_profiles em "
                         "settings/campaigns.yaml; nada feito")
    clip_ref = parse_clip_ref(c.root, a.clip)
    folder = Path(clip_ref.folder)
    clip_label = f"C{clip_ref.number:03d}"
    platform = str(getattr(a, "platform", "") or "youtube").strip().lower()
    if platform not in ("youtube", "instagram", "x", "tiktok"):
        raise SystemExit(f"--platform inválido: {platform!r} (use youtube, instagram, x, tiktok)")
    fila = montar_fila(perfil, None, [platform])
    if not fila:
        raise SystemExit(f"plataforma {platform} fora da fila paga do perfil (platforms={perfil.get('platforms')})")
    dry = bool(getattr(a, "dry_run", False))
    ignore_pf = bool(getattr(a, "ignore_preflight", False))

    state_dir = Path(getattr(a, "state_dir", "") or "") or (Path(c.interno) / "post")
    job = load_job(state_dir, clip_label)

    # contexto: mp4/textos/pré-voo via donos únicos do postflow
    mp4 = None
    pf_path, pf_erros = _preflight(folder)
    if not ignore_pf and pf_erros:
        # ERRO de pré-voo bloqueia publish (camada), mas discover/status seguem legíveis
        pf_erros = tuple(pf_erros)
    else:
        pf_erros = ()
    try:
        mp4 = _resolve_mp4(c, folder, a)
    except SystemExit:
        mp4 = None
    textos, titulo, _origem, erro_texto = _textos_resolvidos(c, folder, [platform], a)
    legenda = str((textos or {}).get(platform) or getattr(a, "caption", "") or "")
    if getattr(a, "title", ""):
        titulo = str(a.title)
    if legenda:
        errs = validar_legenda({platform: legenda}, perfil)
        if errs:
            raise SystemExit("caption_requires violado: " + "; ".join(errs) + "; nada registrado")

    bloqueios = assert_perfis(buscar_status_browse(), perfil)
    videos: list[dict] = []
    videos_json = str(getattr(a, "videos_json", "") or "").strip()
    if videos_json:
        import json as _json
        videos = _json.loads(videos_json)

    ctx = JobContext(
        job=job, platform=platform, perfil=perfil, mp4=mp4, dry_run=dry,
        videos=videos, titulo=titulo or legenda[:100], legenda=legenda,
        url=str(getattr(a, "url", "") or ""), video_id=str(getattr(a, "video_id", "") or ""),
        evidencia=str(getattr(a, "evidence", "") or ""), at=str(getattr(a, "at", "") or ""),
        bloqueios_perfil=bloqueios, preflight_erros=pf_erros,
    )
    if ctx.video_id:
        set_platform_field(job, platform, "video_id", ctx.video_id)

    phase = str(getattr(a, "phase", "") or "").strip().lower() or next_phase(job, platform) or "status"
    resultado: PhaseResult | None = None
    if phase != "status":
        resultado = run_phase(ctx, phase)
        if not dry:
            save_job(state_dir, job)

    estado_p = job_path(state_dir, clip_label)
    print(f"=== post-job {clip_label} plataforma={platform} fase={phase} "
          f"estado: {'done' if resultado and resultado.state == 'done' else (resultado.state if resultado else '-')} "
          f"(dry_run={dry}) ===")
    if resultado:
        print(f"  {resultado.phase}: {resultado.state} — {resultado.note}")
        if resultado.next_action:
            print(f"  próximo: {resultado.next_action}")
    if mp4 is not None:
        print(f"  mp4: {mp4}")
    held = upload_blocker(mp4) if (phase == "upload" and mp4 is not None) else None
    if held and phase == "upload":
        print(f"  upload_blocker: {held}")
    print(_fmt_job(job))
    print(f"  estado_path: {estado_p} (existe={estado_p.is_file()})")
    return {"job": job, "phase": phase, "platform": platform,
            "result": resultado, "estado_path": str(estado_p)}


def add_parser(sub) -> None:
    p = sub.add_parser("post-job", help="UM comando, fases desacopladas por plataforma "
                                        "(discover->upload->details->checks->publish->verify->submit); "
                                        "sem --phase roda a próxima pendente (resume); --dry-run sem escrita")
    p.add_argument("--campaign", required=True, help="apelido de settings/campaigns.yaml (ex.: kazlic)")
    p.add_argument("--clip", required=True, help="ex.: C003, 003 ou 3")
    p.add_argument("--phase", default="", choices=["", *PHASES, "status"],
                   help="fase a executar (vazio = próxima pendente da plataforma)")
    p.add_argument("--platform", default="youtube", help="youtube|instagram|x|tiktok")
    p.add_argument("--mp4", default="", help="nome do MP4 em cortes/<clipe>/ (vazio = promovido/mais recente)")
    p.add_argument("--caption", default="", help="legenda autoral (valida caption_requires)")
    p.add_argument("--title", default="", help="título (discover casa por ele)")
    p.add_argument("--url", default="", help="URL viva observada (publish/verify)")
    p.add_argument("--video-id", default="", help="id do vídeo/rascunho (discover/upload)")
    p.add_argument("--evidence", default="", help="confirmação lida no CR (submit; ex.: 'Clipe enviado')")
    p.add_argument("--videos-json", default="", help="listagem JSON do canal p/ o discover casar (agente)")
    p.add_argument("--at", default="", help="ISO 8601 do evento (default: agora) — relógio injetado")
    p.add_argument("--dry-run", action="store_true", help="plano + assert de perfis, sem escrever estado")
    p.add_argument("--ignore-preflight", action="store_true", help="aceite explícito do ERRO de pré-voo (registrado na camada publish)")
    p.add_argument("--state-dir", default="", help="override de testes (default: <campanha>/.clippia/post)")
    p.set_defaults(fn=cmd_post_job)


def main(argv=None) -> int:
    """Standalone (`python -m factories.campaign.postjob ...`): parseia e despacha."""
    import argparse
    ap = argparse.ArgumentParser(prog="clippia post-job")
    add_parser(ap.add_subparsers(dest="cmd"))
    args = ap.parse_args(argv)
    if not hasattr(args, "fn"):
        ap.print_help()
        return 2
    args.fn(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
