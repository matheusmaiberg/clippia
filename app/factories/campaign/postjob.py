"""`clippia post-job`: UM comando, fases DESACOPLADAS por camada.

Fluxo por plataforma (ordem fixa):
  discover -> upload -> details -> checks -> publish -> verify -> submit

Cada camada é uma função `_run_<fase>(ctx) -> PhaseResult` NESTE módulo
(desacoplada das irmãs: só lê/escreve o job via helpers `phase_done`/
`mark_phase`/`_platform` e nunca chama outra camada) com contrato único
sobre o estado do job (JOB_SCHEMA='post-job/1', uma fonte de verdade por
clipe em `<campanha>/.clippia/post/<CLIP>/job.json`, escrita via
core.atomicio). Este módulo é o ORQUESTRADOR fino: monta o contexto,
despacha a camada, aplica os gates de confiabilidade e grava o estado —
nenhuma política de plataforma mora aqui.

Confiabilidade máxima (fail-closed, nomeada, nunca silenciosa):
- discover PRIMEIRO: casa rascunho/publicado existente por título+janela
  ANTES de qualquer upload; match = nunca reenvia (retoma de details em
  diante conforme o estado da plataforma).
- upload via ponte browse: o MP4 vai pra raiz permitida da ponte
  (%TEMP%/opencode) por cópia verificada (tamanho+hash) antes do
  files.upload; a ponte aceita arquivo local/copiado nesta máquina sem
  teto de 5MiB (validado no C03/IG, 6,48MiB) — acima do teto de cópia do
  `browserpost` (50MB) o driver reencoda a CÓPIA, nunca o original.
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
# Teto da cópia simples na ponte browse (mesmo valor de browserpost.LIMITE_COPIA_BYTES):
# acima dele o driver reencoda a cópia (original intacto) — NUNCA um bloqueio.
UPLOAD_LIMIT_BYTES = 50 * 1024 * 1024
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
            "published_at": "", "submitted_at": "", "submit_at": "",
            "submit_delay_min": None, "evidencia": "",
            "dentro_janela": None, "submit_atrasado": None, "tentativas": 0,
            "submit_intent": None,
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


POSTS_SCHEMA = "clippia/posts/1"


def _video_id_da_url(url: str, platform: str = "") -> str:
    pl = str(platform or "").strip().lower()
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
        m = re.search(r"(?:/reel/|watch\?v=)([\w-]+)", u)
        return m.group(1) if m else ""
    return ""


def _submissoes_cr(state_dir) -> dict[tuple, dict]:
    """Ledger CR/Whop do `contentrewards-links` (`.clippia/postiz/<CLIP>.json`,
    chave `contentrewards_submissoes`): (clip, plataforma) -> submissão.
    É o elo post<->envio; `submission_id` pode vir vazio quando o DOM não expõe."""
    out: dict[tuple, dict] = {}
    base = Path(state_dir)
    candidatos = [base.parent / "postiz", base / "postiz"]
    for d in candidatos:
        if not d.is_dir():
            continue
        for p in sorted(d.glob("*.json")):
            try:
                from core.atomicio import read_json
                reg = read_json(p)
            except Exception:
                continue
            if not isinstance(reg, dict):
                continue
            for sub in (reg.get("contentrewards_submissoes") or []):
                if not isinstance(sub, dict):
                    continue
                clip = str(reg.get("clip") or p.stem).upper()
                pl = str(sub.get("plataforma") or sub.get("platform") or "").strip().lower()
                if pl:
                    out[(clip, pl)] = sub
    return out


def coletar_posts_publicados(state_dir, perfil: dict | None = None) -> list[dict]:
    """Índice da campanha: 1 linha por (clipe, plataforma) COM url/video_id,
    agregada dos donos únicos de estado — `post-job/<CLIP>/job.json`, o
    `post-state` do `clippia post` (<CLIP>.json ao lado) e o ledger
    `contentrewards_submissoes` (`.clippia/postiz/<CLIP>.json`). Nunca inventa:
    linha sem URL viva não entra (rascunho sem prova não é evidência).
    Cada linha VINCULA post da plataforma <-> envio CR/Whop (`submission_id`,
    destino, url e dentro_janela do ledger; vazios quando o DOM não expôs).
    É a fonte do dup duplo (legenda+ID) no discover e da leitura humana."""
    base = Path(state_dir)
    handles = ((perfil or {}).get("handles") or {}) if perfil else {}
    submissoes = _submissoes_cr(base)
    por_chave: dict[tuple, dict] = {}
    try:
        arquivos = sorted(base.rglob("job.json")) if base.is_dir() else []
    except OSError:
        arquivos = []
    for p in arquivos:
        try:
            from core.atomicio import read_json
            job = read_json(p)
        except Exception:
            continue
        if not isinstance(job, dict) or job.get("schema") != JOB_SCHEMA:
            continue
        clip = str(job.get("clip") or p.parent.name).upper()
        for pl, plat in (job.get("platforms") or {}).items():
            if not isinstance(plat, dict):
                continue
            url = str(plat.get("url") or "").strip()
            vid = str(plat.get("video_id") or "").strip() or _video_id_da_url(url, pl)
            if not url and not vid:
                continue
            fase_submit = ((plat.get("phases") or {}).get("submit") or {}).get("state")
            sub = submissoes.get((clip, str(pl).lower()), {})
            por_chave[(clip, str(pl).lower())] = {
                "clip": clip, "platform": str(pl).lower(), "id": vid,
                "url": url or str(sub.get("url") or ""),
                "handle": handles.get(str(pl).lower(), ""),
                "status": str(plat.get("status") or ""),
                "published_at": str(plat.get("published_at") or plat.get("uploaded_at") or ""),
                "submit_at": str(plat.get("submit_at") or ""),
                "submitted_at": str(plat.get("submitted_at") or sub.get("em") or sub.get("submitted_at") or ""),
                "dentro_janela": plat.get("dentro_janela"),
                "fase_submit": str(fase_submit or ("done" if sub else "")),
                "submission_id": str(plat.get("submission_id") or sub.get("submission_id") or ""),
                "submit_destino": str(sub.get("destino") or sub.get("origem") or ""),
                "fonte": "post-job",
            }
    if base.is_dir():
        for p in sorted(base.glob("*.json")):
            if p.name == "job.json":
                continue
            try:
                from core.atomicio import read_json
                st = read_json(p)
            except Exception:
                continue
            if not isinstance(st, dict) or st.get("schema") != "post-state/1":
                continue
            clip = str(st.get("clip") or p.stem).upper()
            for pl, plat in (st.get("plataformas") or {}).items():
                if not isinstance(plat, dict):
                    continue
                url = str(plat.get("url") or "").strip()
                if not url and not str(plat.get("video_id") or plat.get("id") or "").strip():
                    continue
                chave = (clip, str(pl).lower())
                if chave in por_chave:
                    continue  # job.json (camadas) é a fonte mais rica
                vid = (str(plat.get("video_id") or plat.get("id") or "").strip()
                       or _video_id_da_url(url, pl))
                sub = submissoes.get(chave, {})
                por_chave[chave] = {
                    "clip": clip, "platform": str(pl).lower(), "id": vid,
                    "url": url or str(sub.get("url") or ""),
                    "handle": handles.get(str(pl).lower(), ""),
                    "status": str(plat.get("status") or ""),
                    "published_at": str(plat.get("uploaded_at") or ""),
                    "submitted_at": str(plat.get("submitted_at") or sub.get("em") or ""),
                    "dentro_janela": plat.get("dentro_janela"),
                    "fase_submit": "done" if sub else "",
                    "submission_id": str(sub.get("submission_id") or ""),
                    "submit_destino": str(sub.get("destino") or sub.get("origem") or ""),
                    "fonte": "post-state",
                }
    return [por_chave[k] for k in sorted(por_chave)]


def salvar_indice_posts(posts: list[dict], destino) -> Path:
    """Grava `documentos/posts.yaml` (JSON canônico, escrita atômica do
    atomicio) — arquivo LEGÍVEL e gerado; nunca editar à mão (a fonte são
    os estados em .clippia/post). O `campanha.yaml` do scraper fica intacto."""
    from core.atomicio import write_json
    p = Path(destino)
    write_json(p, {"schema": POSTS_SCHEMA, "posts": posts}, indent=2)
    return p


def atualizar_indice_posts(state_dir, perfil, destino) -> Path:
    return salvar_indice_posts(coletar_posts_publicados(state_dir, perfil), destino)


# ------------------------------------------------------------------ núcleo puro (sem ponte)
def discover_match(videos, expected_title: str, *, handle=None, now_ts=None,
                   window_seconds: int = 48 * 3600, video_id: str = "", indice=None):
    """Casa rascunho/publicado existente — DUP DUPLO, nesta ordem:
    1) por `video_id` no índice da campanha (posts.yaml: job/post-state) ou na
       própria listagem viva (ID já publicado nunca reenvia, mesmo se o título
       da grade divergir do esperado — ex.: IG mostra texto de tela);
    2) por título normalizado na janela (comportamento histórico).
    Retorna o match mais recente ou None. Handle, quando dado, é filtro
    adicional na checagem por título (nunca casa vídeo de outro canal)."""
    def norm(s):
        return re.sub(r"\s+", " ", str(s or "").strip().lower())
    vid_want = str(video_id or "").strip()
    if vid_want:
        for fonte in (indice or [], videos or []):
            for v in fonte:
                v_id = str(v.get("id") or v.get("video_id") or "").strip()
                if not v_id and v.get("url"):
                    v_id = _video_id_da_url(str(v.get("url") or ""),
                                            str(v.get("platform") or ""))
                else:
                    # id pode vir só dentro da URL (grade/listagem sem id próprio)
                    u_id = _video_id_da_url(str(v.get("url") or ""),
                                            str(v.get("platform") or ""))
                    if not v_id and u_id:
                        v_id = u_id
                if v_id and v_id.split("?")[0].rstrip("/") == vid_want.split("?")[0].rstrip("/"):
                    return v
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
    """Bloqueio nomeado de upload: só MP4 ausente. O teto de 5MiB não é o
    comportamento real da ponte nesta máquina (validado: 6,48MiB enviado no
    C03/IG); acima de UPLOAD_LIMIT_BYTES (50MB) o driver reencoda a cópia."""
    mp4 = Path(mp4) if mp4 else None
    if mp4 is None or not mp4.is_file():
        return f"mp4 ausente: {mp4}"
    return None


def submit_gate(job: dict, platform: str, *, now_ts=None) -> str | None:
    """None = liberado. Bloqueia sem verify, sem URL, com relógio publicado
    ausente/ilegível (published_at_invalido, PRIMEIRO — fail-closed), fora de
    30min, com submit_at ilegível, ou CEDO demais (agora < submit_at agendado).
    submit_at vazio/ausente (job legado) = sem bloqueio cedo (compat)."""
    p = _platform(job, platform)
    if not phase_done(job, platform, "verify"):
        return "verify não concluído: URL viva ainda não conferida (submit bloqueado)"
    if not p.get("url"):
        return "url viva ausente no estado (submit bloqueado)"
    raw = p.get("published_at") or p.get("uploaded_at")
    pub = _parse_iso(raw)
    if not raw or pub is None:
        return f"published_at_invalido: {raw!r} não é ISO legível (submit bloqueado; corrija o estado)"
    now = now_ts or _now_ts()
    if now - pub > SUBMIT_WINDOW_SECONDS:
        return (f"janela de {SUBMIT_WINDOW_SECONDS // 60}min do CR expirada "
                f"({int(now - pub)}s desde a publicação); submit bloqueado — aceite explícito exigido")
    sa = str(p.get("submit_at") or "").strip()
    if sa:
        alvo = _parse_iso(sa)
        if alvo is None:
            return f"submit_at_invalido: {sa!r} não é ISO legível (submit bloqueado; corrija o estado)"
        if now < alvo:
            faltam = int(alvo - now)
            mins = (faltam + 59) // 60
            return (f"submit_agendado_para {sa} (faltam {mins}min; nada enviado) — "
                    "submit só após o atraso agendado (estado em disco; nenhuma guia fica aberta esperando)")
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
    prova: str = ""                                      # texto lido na aba (details/checks)
    indice_posts: list = field(default_factory=list)     # documentos/posts.yaml (dup duplo)
    submission_id: str = ""                              # elo CR/Whop no submit (opcional)
    submit_delay_min: int | None = None                  # None = perfil.submit_delay_min; sem perfil = legado sem atraso
    submit_force_expired: bool = False                   # só fila com --force-expired: registra o aceite no job


def _gate_perfil(ctx: JobContext, rotulo: str) -> str | None:
    for b in ctx.bloqueios_perfil or []:
        if b.get("perfil") == rotulo:
            return f"perfil_{rotulo}: {b.get('motivo', '')} — {b.get('acao', '')}"
    return None


def _delay_resolvido(ctx: JobContext) -> int | None:
    """Atraso do submit: override do ctx vence; senão perfil.submit_delay_min;
    sem nenhum dos dois = None (legado sem atraso, submit_at fica vazio)."""
    v = getattr(ctx, "submit_delay_min", None)
    if type(v) is int:
        return v
    pv = (ctx.perfil or {}).get("submit_delay_min") if isinstance(ctx.perfil, dict) else None
    return pv if type(pv) is int else None


def _resolver_delay_cli(raw) -> int | None:
    """Valida --submit-delay-min da CLI: -1 = usa o perfil (None no ctx),
    0..25 = override (0 = imediato legado). Fora disso: SystemExit nomeado.
    Chamado no topo do cmd (fail-fast, antes de tocar campanha/estado)."""
    try:
        v = int(raw)
    except (TypeError, ValueError):
        raise SystemExit(f"--submit-delay-min inválido: {raw!r} (use -1 = perfil, ou 0..25)")
    if v < -1 or v > 25:
        raise SystemExit(f"--submit-delay-min inválido: {v} "
                         "(use -1 = usa perfil.submit_delay_min, ou 0..25; 0 = imediato legado)")
    return None if v < 0 else v


def _sincronizar_submit_at(ctx: JobContext, *, gravar: bool = False) -> None:
    """Grava submit_at = published_at + delay SÓ quando o published_at está
    nascendo nesta run (fields da fase) ou publish/verify transfere fresco
    (run_phase decide `gravar`) — mero toque em job legado verificado NÃO
    inventa submit_at retroativo (legado segue "" = sem bloqueio cedo).
    Estado em disco apenas; nenhuma guia fica aberta esperando o relógio.
    Idempotente: submit_at já gravado nunca é recalculado no resume."""
    if not gravar:
        return
    p = _platform(ctx.job, ctx.platform)
    if p.get("submit_at"):
        return
    pub = str(p.get("published_at") or "").strip()
    if not pub:
        return
    delay = _delay_resolvido(ctx)
    if delay is None:
        return
    from factories.campaign.postflow import submit_at_de
    sa = submit_at_de(pub, delay)
    if sa:
        p["submit_at"] = sa
        p["submit_delay_min"] = delay


def _sync_status(ctx: JobContext, *, gravar_submit_at: bool = False) -> None:
    """Espelha o status agregado da plataforma a partir das fases provadas."""
    _sincronizar_submit_at(ctx, gravar=gravar_submit_at)
    p = _platform(ctx.job, ctx.platform)
    if phase_done(ctx.job, ctx.platform, "submit"):
        p["status"] = "submitted"
    elif p.get("status") == "blocked" and any(
            (p.get("phases") or {}).get(ph, {}).get("state") == "blocked" for ph in PHASES):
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
    # idempotente só com match registrado: discover "done" sem video_id foi
    # não-casamento de UMA listagem (ex.: título esperado errado) — reavaliar
    # a listagem nova pode casar o rascunho existente (nunca reenviar).
    if phase_done(ctx.job, pl, "discover") and _platform(ctx.job, pl).get("video_id"):
        return PhaseResult("discover", pl, "skipped", note="discover já provado neste job (resume)")
    gate = _gate_perfil(ctx, "postagem")
    if gate:
        return PhaseResult("discover", pl, "blocked", note=gate)
    handle = (ctx.perfil.get("handles") or {}).get(pl, "")
    # Dup duplo: ID já registrado (job/perfil) contra índice+listagem viva;
    # falls back ao título. Match de índice já publicado nunca reenvia.
    plat = _platform(ctx.job, pl)
    vid_reg = str(plat.get("video_id") or ctx.video_id or "").strip()
    indice_pl = [row for row in (ctx.indice_posts or [])
                 if str(row.get("platform") or "").strip().lower() == pl]
    match = discover_match(ctx.videos, ctx.titulo, handle=handle or None,
                           video_id=vid_reg, indice=indice_pl)
    if match:
        vid_m = (str(match.get("id") or match.get("video_id") or "").strip()
                 or _video_id_da_url(str(match.get("url") or ""), pl))
        fields = {"video_id": vid_m}
        url = str(match.get("url") or "")
        if url:
            fields["url"] = url
        sub_m = str(match.get("submission_id") or "").strip()
        if sub_m:
            fields["submission_id"] = sub_m
        if str(match.get("status") or "").strip().lower() in ("published", "public", "publicado", "submitted", "uploaded"):
            fields["published_at"] = str(match.get("uploaded_at") or match.get("published_at") or ctx.at or _now_iso())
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
    passo = _fila_passo(ctx)
    vid = ctx.video_id or _platform(ctx.job, pl).get("video_id", "")
    if vid:
        # retomada/match: o arquivo já está na plataforma — nada sai pela ponte,
        # então o limite de 5MiB NÃO pode barrar a prova (nunca reenviar).
        return PhaseResult("upload", pl, "done",
                           note=f"upload provado video_id={vid} executor={passo.get('executor_postagem','browse_mcp_agente')}",
                           fields={"video_id": vid},
                           next_action="details")
    if ctx.mp4 is not None:
        blocker = upload_blocker(ctx.mp4)
        if blocker:
            _platform(ctx.job, pl)["status"] = "blocked"
            _platform(ctx.job, pl)["bloqueado_motivo"] = blocker
            return PhaseResult("upload", pl, "blocked", note=blocker)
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
    if not url:
        return PhaseResult("publish", pl, "pending",
                           note=f"publicar (visibilidade publica) via agente -> capturar URL viva; esperar_ate={_fila_passo(ctx).get('esperar_ate','')}",
                           next_action="agente MCP browse: publicar -> capturar URL viva -> --phase publish --url <URL_VIVA>")
    return PhaseResult("publish", pl, "done",
                       note=f"publicado; URL viva capturada: {url}",
                       fields={"url": url, "published_at": ctx.at or _now_iso()},
                       next_action="verify")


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
    force_expired = bool(getattr(ctx, "submit_force_expired", False))
    if gate and force_expired and "expirada" in gate:
        gate = None  # aceite explícito (--force-expired da fila): registrado nos fields abaixo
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
    # Elo post<->envio CR/Whop: submission_id vem da requisição/ledger (nunca
    # do DOM); vazio = fluxo DOM/manual sem ID exposto (registrado assim).
    sub_id = str(getattr(ctx, "submission_id", "") or p.get("submission_id") or "").strip()
    if sub_id:
        fields["submission_id"] = sub_id
    if p.get("submit_at"):
        fields["submit_at"] = p["submit_at"]
    if force_expired and not dentro:
        fields["submit_force_expired"] = True
    sa_txt = str(p.get("submit_at") or "-")
    delay_txt = p.get("submit_delay_min")
    return PhaseResult("submit", pl, "done",
                       note=(f"CR confirmado ({evidencia[:80]!r}); dentro_janela={dentro} "
                             f"(limite {JANELA_SUBMIT_MIN}min); submit_at={sa_txt} "
                             f"atraso_aplicado_min={delay_txt if delay_txt is not None else '-'}"
                             + ("; force_expired=True (aceite explícito registrado)" if fields.get("submit_force_expired") else "")),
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
    # dry-run: NUNCA grava prova — a camada só lê o job como está.
    if getattr(ctx, "dry_run", False):
        return r
    if r.state in ("blocked", "pending"):
        mark_phase(ctx.job, ctx.platform, phase, state=r.state, note=r.note)
    elif r.state == "done":
        for k, v in (r.fields or {}).items():
            set_platform_field(ctx.job, ctx.platform, k, v)
        mark_phase(ctx.job, ctx.platform, phase, state="done", note=r.note)
        if phase in ("upload", "publish") and not _platform(ctx.job, ctx.platform).get("uploaded_at"):
            set_platform_field(ctx.job, ctx.platform, "uploaded_at",
                               _platform(ctx.job, ctx.platform).get("published_at", "") or (ctx.at or _now_iso()))
    # submit_at só nasce quando published_at nasce/transfere NESTA run:
    # fields com published_at (discover-match publicado/publish) ou a
    # transição fresca de publish/verify. Skipped/blocked/outras fases = não.
    _gravar_sa = r.state == "done" and ("published_at" in (r.fields or {})
                                         or phase in ("publish", "verify"))
    _sync_status(ctx, gravar_submit_at=_gravar_sa)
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
    _delay_ctx = _resolver_delay_cli(getattr(a, "submit_delay_min", -1))  # fail-fast nomeado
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
    if platform not in ("youtube", "instagram", "x", "tiktok", "facebook"):
        print(f"ERRO plataforma_invalida: {platform!r} não é youtube|instagram|x|tiktok|facebook. "
              f"rode: clippia post-job --campaign {getattr(a, 'campaign', '')} "
              f"--clip {getattr(a, 'clip', '<C##>')} --platform youtube")
        raise SystemExit(f"--platform inválido: {platform!r} (use youtube, instagram, x, tiktok, facebook)")
    fila = montar_fila(perfil, None, [platform])
    # facebook: aceito na borda (mesma tupla do submitqueue), mas FORA da fila
    # paga — `montar_fila`/`ORDEM_PLATAFORMAS` devolvem [] de propósito e isso
    # NÃO é erro aqui (publica direto; o helper nunca o sugere como etapa paga).
    if not fila and platform != "facebook":
        _plats = [p for p in (perfil.get("platforms") or []) if p in ("youtube", "instagram", "x", "tiktok")]
        _corr = _plats[0] if _plats else "youtube"
        print(f"ERRO plataforma_invalida: {platform!r} fora da fila paga do perfil. "
              f"rode: clippia post-job --campaign {getattr(a, 'campaign', '')} "
              f"--clip {getattr(a, 'clip', '<C##>')} --platform {_corr}")
        raise SystemExit(f"plataforma {platform} fora da fila paga do perfil (platforms={perfil.get('platforms')})")
    dry = bool(getattr(a, "dry_run", False))
    ignore_pf = bool(getattr(a, "ignore_preflight", False))

    _sd = str(getattr(a, "state_dir", "") or "").strip()
    state_dir = Path(_sd) if _sd else (Path(c.interno) / "post")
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
    # Índice da campanha (requisição/estado primeiro; listagem viva é o
    # fallback do discover): job+post-state+ledger CR, SEM scraping de DOM.
    try:
        indice_posts = coletar_posts_publicados(state_dir, perfil)
    except Exception:
        indice_posts = []
    sub_cr = _submissoes_cr(state_dir).get((clip_label, platform), {})
    videos: list[dict] = []
    videos_json = str(getattr(a, "videos_json", "") or "").strip()
    if videos_json:
        import json as _json
        # PowerShell come aspas do inline: `@path` lê o arquivo da listagem.
        if videos_json.startswith("@") and Path(videos_json[1:]).is_file():
            videos = _json.loads(Path(videos_json[1:]).read_text(encoding="utf-8"))
        else:
            videos = _json.loads(videos_json)

    ctx = JobContext(
        job=job, platform=platform, perfil=perfil, mp4=mp4, dry_run=dry,
        videos=videos, titulo=titulo or legenda[:100], legenda=legenda,
        url=str(getattr(a, "url", "") or ""), video_id=str(getattr(a, "video_id", "") or ""),
        evidencia=str(getattr(a, "evidence", "") or ""), at=str(getattr(a, "at", "") or ""),
        bloqueios_perfil=bloqueios, preflight_erros=pf_erros,
        indice_posts=indice_posts,
        submission_id=str(getattr(a, "submission_id", "") or sub_cr.get("submission_id") or ""),
        submit_delay_min=_delay_ctx,
    )
    phase = str(getattr(a, "phase", "") or "").strip().lower() or next_phase(job, platform) or "status"
    # prova observada na aba (details/checks): texto lido pelo agente.
    # `@arquivo` lê a evidência de disco (PowerShell come aspas do inline).
    _ev = str(getattr(a, "evidence", "") or "").strip()
    if _ev.startswith("@") and Path(_ev[1:]).is_file():
        _ev = Path(_ev[1:]).read_text(encoding="utf-8").strip()
    ctx.prova = _ev if phase in ("details", "checks") else ""
    if phase == "submit" and _ev:
        ctx.evidencia = _ev
    if ctx.video_id and phase == "upload" and not dry:
        set_platform_field(job, platform, "video_id", ctx.video_id)
    resultado: PhaseResult | None = None
    indice_p = None
    if phase != "status":
        resultado = run_phase(ctx, phase)
        if not dry:
            save_job(state_dir, job)
            # documentos/posts.yaml: índice gerado (post<->envio CR/Whop),
            # regenerado da fonte de estado — nunca editado à mão.
            try:
                _doc = getattr(c, "documentos", None)
                doc_dir = Path(_doc) if _doc else (Path(c.root) / "documentos")
                indice_p = atualizar_indice_posts(state_dir, perfil, doc_dir / "posts.yaml")
            except Exception:
                indice_p = None

    estado_p = job_path(state_dir, clip_label)
    print(f"=== post-job {clip_label} plataforma={platform} fase={phase} "
          f"estado: {'done' if resultado and resultado.state == 'done' else (resultado.state if resultado else '-')} "
          f"(dry_run={dry}) ===")
    if resultado:
        print(f"  {resultado.phase}: {resultado.state} — {resultado.note}")
    if mp4 is not None:
        print(f"  mp4: {mp4}")
    held = upload_blocker(mp4) if (phase == "upload" and mp4 is not None
                                   and not (resultado and resultado.state == "done")) else None
    if held and phase == "upload":
        print(f"  upload_blocker: {held}")
    print(_fmt_job(job))
    print(f"  estado_path: {estado_p} (existe={estado_p.is_file()})")
    if indice_p is not None:
        print(f"  indice_posts: {indice_p}")
    dados = {"job": job, "phase": phase, "platform": platform,
             "result": resultado, "estado_path": str(estado_p),
             "indice_path": str(indice_p) if indice_p is not None else None}
    # Dono único (import preguiçoso: nextstep importa este módulo; sem ciclo
    # na importação): última linha + dados["proximo_passo"], em todo modo.
    from factories.campaign import nextstep as NS
    NS.imprimir_proximo_passo(getattr(a, "campaign", "") or c, state_dir,
                              clip=clip_label, platform=platform,
                              agora_iso=str(getattr(a, "at", "") or ""),
                              dados=dados, perfil=perfil)
    return dados


def _add_args(p) -> None:
    """Flags do post-job (uma definição só: CLI registrada + main standalone)."""
    p.add_argument("--campaign", required=True, help="apelido de settings/campaigns.yaml (ex.: kazlic)")
    p.add_argument("--clip", required=True, help="ex.: C003, 003 ou 3")
    p.add_argument("--phase", default="", choices=["", *PHASES, "status"],
                   help="fase a executar (vazio = próxima pendente da plataforma)")
    p.add_argument("--platform", default="youtube", help="youtube|instagram|x|tiktok|facebook")
    p.add_argument("--mp4", default="", help="nome do MP4 em cortes/<clipe>/ (vazio = promovido/mais recente)")
    p.add_argument("--caption", default="", help="legenda autoral (valida caption_requires)")
    p.add_argument("--title", default="", help="título (discover casa por ele)")
    p.add_argument("--url", default="", help="URL viva observada (publish/verify)")
    p.add_argument("--video-id", default="", help="id do vídeo/rascunho (discover/upload)")
    p.add_argument("--evidence", default="", help="confirmação lida no CR (submit; ex.: 'Clipe enviado')")
    p.add_argument("--videos-json", default="", help="listagem JSON do canal p/ o discover casar (agente; fallback do índice)")
    p.add_argument("--submission-id", default="", help="submission_id CR/Whop do envio (elo post<->submissão; vazio = lê do ledger)")
    p.add_argument("--submit-delay-min", type=int, default=-1,
                   help="atraso (só estado em disco) publicar->submeter no CR: -1 = perfil.submit_delay_min (default 20), 0 = imediato legado, 1..25 = override desta execução")
    p.add_argument("--at", default="", help="ISO 8601 do evento (default: agora) — relógio injetado")
    p.add_argument("--dry-run", action="store_true", help="plano + assert de perfis, sem escrever estado")
    p.add_argument("--ignore-preflight", action="store_true", help="aceite explícito do ERRO de pré-voo (registrado na camada publish)")
    p.add_argument("--state-dir", default="", help="override de testes (default: <campanha>/.clippia/post)")
    p.set_defaults(fn=cmd_post_job)


def add_parser(sub) -> None:
    p = sub.add_parser("post-job", help="UM comando, fases desacopladas por plataforma "
                                        "(discover->upload->details->checks->publish->verify->submit); "
                                        "sem --phase roda a próxima pendente (resume); --dry-run sem escrita",
                       description="Fluxo: publica fase a fase por plataforma "
                                   "(discover->upload->details->checks->publish->verify->submit) "
                                   "gravando o job em disco; próximo comando típico: siga a última "
                                   "linha `proximo passo:` impressa (sem --phase = resume da pendente). "
                                   "NÃO faça: não submeta antes do submit_at (quem submete é o "
                                   "submit-queue no horário) e não force expired sem OK explícito.")
    _add_args(p)


def main(argv=None) -> int:
    """Standalone (`python -m factories.campaign.postjob ...`): as MESMAS flags
    do comando, sem subcomando duplicado. Os testes chamam isto direto."""
    import argparse
    ap = argparse.ArgumentParser(prog="clippia post-job")
    _add_args(ap)
    args = ap.parse_args(argv)
    args.fn(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
