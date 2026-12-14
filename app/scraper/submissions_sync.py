"""Stage F9 de envios/métricas: sync do CR, intake de print (RF16) e resumo.

Três saídas, sempre sob a raiz da campanha resolvida pelo chamador:

- ``<root>/.clippia/scraper/envios.jsonl`` — append-only; 1 linha por
  registro novo ou com mudança de ``(status, views, likes, comments)`` vs.
  última linha do mesmo submission (RF14);
- ``<root>/.clippia/scraper/metricas/<submission_id>.jsonl`` — append-only;
  1 linha por coleta com mudança nessa mesma chave (RF15), com
  ``mvr_threshold``/``mvr_hit``/``engagement_pct`` calculados aqui;
- print (RF16): cópia em ``<root>/cortes/<clip_ref>/metricas/<ts>.<ext>``
  + linha ``origin: "print"`` — **sem OCR**: os valores são os do chamador
  já confirmados (``confirmed=True`` obrigatório), e o print é evidência
  (``evidence`` relativa), nunca verdade parseada (PRD §7.10/D8).

Guarda de extração vazia: se a página vier sem registros mas ``counts``
total > 0, **nada é escrito** (histórico intacto) e o resultado traz o
warning nomeado ``extracao_vazia_counts_positivos`` — coleta parcial não
vira verdade (lição F2 ``payload_ausente``).

O append JSONL é escrita única ``O_APPEND`` sob o lock interprocesso do
vault (mesmo padrão de ``SnapshotVault.append_history``), sem reler nem
reescrever o histórico.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any, Callable, Mapping

from .sources.contentrewards import DEFAULT_BASE_URL
from .sources.submissions import (
    SubmissionCounts,
    SubmissionRecord,
    canonical_status,
    parse_submissions,
)
from .vault import _interprocess_lock

ORIGIN_EMBEDDED = "cr-embedded"
_ID_SEGURO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,199}$")
_CLIP_REF_RE = re.compile(r"^C\d+$", re.IGNORECASE)


class SubmissionsError(RuntimeError):
    """Falha nomeada do sync; ``code`` é estável para log/testes."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


class PrintMetricError(ValueError):
    """Falha nomeada do intake de print; ``code`` nomeado e zero escrita."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


@dataclass
class SyncResult:
    campaign_id: str
    ts: str
    records_extracted: int = 0
    records_filtered: int = 0
    envios_appended: int = 0
    metricas_appended: int = 0
    counts: SubmissionCounts | None = None
    pagination_partial: bool = False
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "campaign_id": self.campaign_id,
            "ts": self.ts,
            "records_extracted": self.records_extracted,
            "records_filtered": self.records_filtered,
            "envios_appended": self.envios_appended,
            "metricas_appended": self.metricas_appended,
            "counts": self.counts.to_dict() if self.counts else None,
            "pagination_partial": self.pagination_partial,
            "warnings": list(self.warnings),
        }


@dataclass
class PrintMetricResult:
    evidence: str  # caminho relativo (posix) sob a raiz da campanha
    path: Path  # destino do print copiado
    metricas_path: Path
    line: dict[str, Any]


@dataclass
class CampaignMetricsSummary:
    """Resumo derivado de envios.jsonl + metricas/*.jsonl (leitura pura)."""

    counts_by_status: dict[str, int] = field(default_factory=dict)
    latest_views: dict[str, int | None] = field(default_factory=dict)
    latest_metrics: dict[str, dict[str, Any]] = field(default_factory=dict)
    mvr_hits: list[str] = field(default_factory=list)
    missing_print: list[str] = field(default_factory=list)
    submissions_total: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "counts_by_status": dict(self.counts_by_status),
            "latest_views": dict(self.latest_views),
            "latest_metrics": {k: dict(v) for k, v in self.latest_metrics.items()},
            "mvr_hits": list(self.mvr_hits),
            "missing_print": list(self.missing_print),
            "submissions_total": self.submissions_total,
        }


# --------------------------------------------------------------------------
# Helpers de cálculo/IO
# --------------------------------------------------------------------------

def _momento(clock: Callable[[], datetime] | None) -> datetime:
    moment = clock() if clock is not None else datetime.now().astimezone()
    if moment.tzinfo is None:
        moment = moment.astimezone()
    return moment


def engagement_pct(views: int | None, likes: int | None, comments: int | None) -> float | None:
    """``(likes+comments)/views*100`` half-up em 2 casas; senão ``None``.

    ``views`` 0/``None`` ou qualquer contador ``None`` (não observado)
    → ``None``: engajamento com dado faltando não é 0, é desconhecido.
    """
    if not views or likes is None or comments is None:
        return None
    value = (Decimal(likes + comments) * 100 / Decimal(views)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return float(value)


def _mvr_hit(views: int | None, threshold: int | None) -> bool | None:
    """True/False observado; threshold ou views ``None`` → ``None`` (sem chute)."""
    if views is None or threshold is None:
        return None
    return views >= threshold


def _id_seguro(value: str) -> bool:
    """Id de submission como nome de arquivo: nunca caminho (anti-traversal)."""
    return bool(_ID_SEGURO.fullmatch(value)) and ".." not in value


def _append_jsonl(path: Path, obj: Mapping[str, Any]) -> None:
    """Append de 1 linha: escrita única ``O_APPEND`` + fsync, sob lock do vault."""
    path.parent.mkdir(parents=True, exist_ok=True)
    line = (
        json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")
    with _interprocess_lock(path.with_name(path.name + ".lock")):
        fd = os.open(
            path,
            os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_BINARY", 0),
            0o666,
        )
        try:
            written = os.write(fd, line)
            if written != len(line):
                raise OSError(f"escrita parcial em {path}: {written}/{len(line)} bytes")
            os.fsync(fd)
        finally:
            os.close(fd)


def _linhas_jsonl(path: Path) -> list[dict[str, Any]]:
    """Linhas dict parseáveis; malformada é pulada na leitura (nunca apagada)."""
    if not path.is_file():
        return []
    out: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        try:
            parsed = json.loads(line)
        except ValueError:
            continue
        if isinstance(parsed, dict):
            out.append(parsed)
    return out


def _ultima_por_submission(path: Path) -> dict[str, dict[str, Any]]:
    ultimos: dict[str, dict[str, Any]] = {}
    for line in _linhas_jsonl(path):
        sid = line.get("submission_id")
        if isinstance(sid, str) and sid:
            ultimos[sid] = line
    return ultimos


def _ultima_linha(path: Path) -> dict[str, Any] | None:
    linhas = _linhas_jsonl(path)
    return linhas[-1] if linhas else None


def _chave_metrics(views, status, likes, comments):
    return (views, status, likes, comments)


def _linha_metrics(ts: str, record: SubmissionRecord) -> dict[str, Any]:
    threshold = record.cpm_terms.views_to_minimum
    return {
        "ts": ts,
        "submission_id": record.submission_id,
        "platform": record.platform,
        "post_url": record.post_url,
        "views": record.views,
        "likes": record.likes,
        "comments": record.comments,
        "mvr_threshold": threshold,
        "mvr_hit": _mvr_hit(record.views, threshold),
        "engagement_pct": engagement_pct(record.views, record.likes, record.comments),
        "origin": ORIGIN_EMBEDDED,
        "status": record.status,
    }


def _linha_envio(ts: str, record: SubmissionRecord) -> dict[str, Any]:
    return {
        "ts": ts,
        "submission_id": record.submission_id,
        "campaign_id": record.campaign_id,
        "campaign_name": record.campaign_name,
        "platform": record.platform,
        "post_id": record.post_id,
        "post_url": record.post_url,
        "posted_at": record.posted_at,
        "created_at": record.created_at,
        "status": record.status,
        "status_raw": record.status_raw,
        "views": record.views,
        "likes": record.likes,
        "comments": record.comments,
        "shares": record.shares,
        "duration_seconds": record.duration_seconds,
        "mvr_threshold": record.cpm_terms.views_to_minimum,
        "origin": ORIGIN_EMBEDDED,
    }


# --------------------------------------------------------------------------
# Sync (RF14/RF15)
# --------------------------------------------------------------------------

def sync_submissions(
    provider,
    root: Path | str,
    *,
    campaign_id: str,
    clock: Callable[[], datetime] | None = None,
    base_url: str = DEFAULT_BASE_URL,
    timeout_ms: int = 30_000,
) -> SyncResult:
    """Navega ``/c/submissions``, extrai, filtra pela campanha e anexa JSONL.

    ``provider`` é a porta ``BrowserProvider`` (mesma do collector F2);
    ``root`` é a raiz da campanha. Nada é escrito quando a extração vem
    vazia com counts > 0 ou quando a condição de página não é atingida.
    """
    raiz = Path(root)
    campaign_id = (campaign_id or "").strip()
    if not campaign_id:
        raise SubmissionsError("campaign_id_vazio", "campaign_id é obrigatório no sync")
    ts = _momento(clock).isoformat(timespec="seconds")
    url = f"{base_url.rstrip('/')}/c/submissions"

    sp_dir = raiz / ".clippia" / "scraper"
    envios_path = sp_dir / "envios.jsonl"
    metricas_dir = sp_dir / "metricas"

    provider.navigate(url, timeout_ms=timeout_ms)
    provider.wait_for("body", timeout_ms=timeout_ms)
    try:
        provider.wait_for_text(("Submissions", "Envios"), timeout_ms=timeout_ms)
    except TimeoutError:
        probe = provider.html()
        if "submissions" not in probe.lower() and "counts" not in probe.lower():
            raise SubmissionsError(
                "condicao_nao_atingida",
                f"página sem 'Submissions'/'Envios' no texto nem payload de "
                f"submissions no HTML (sessão/bot-check?): {url}",
            ) from None

    extraction = parse_submissions(provider.html())
    warnings = list(extraction.warnings)
    counts_total = extraction.counts.total if extraction.counts else None
    resultado = SyncResult(
        campaign_id=campaign_id,
        ts=ts,
        records_extracted=len(extraction.records),
        counts=extraction.counts,
        pagination_partial=extraction.pagination_partial,
        warnings=warnings,
    )

    # Guarda anti-parcial: counts dizem que há envios, a extração não achou
    # nenhum — escrever nada e preservar o histórico é a única saída honesta.
    if not extraction.records and counts_total and counts_total > 0:
        warnings.append("extracao_vazia_counts_positivos")
        return resultado

    filtrados = [r for r in extraction.records if r.campaign_id == campaign_id]
    resultado.records_filtered = len(filtrados)
    ultimos_envios = _ultima_por_submission(envios_path)

    for record in filtrados:
        if not _id_seguro(record.submission_id):
            warnings.append("submission_id_invalido")
            continue
        chave = _chave_metrics(record.views, record.status, record.likes, record.comments)

        ultimo_envio = ultimos_envios.get(record.submission_id)
        chave_envio = (
            _chave_metrics(
                ultimo_envio.get("views"), ultimo_envio.get("status"),
                ultimo_envio.get("likes"), ultimo_envio.get("comments"),
            )
            if ultimo_envio is not None
            else None
        )
        if chave_envio != chave:
            linha_envio = _linha_envio(ts, record)
            _append_jsonl(envios_path, linha_envio)
            ultimos_envios[record.submission_id] = linha_envio
            resultado.envios_appended += 1

        metricas_path = metricas_dir / f"{record.submission_id}.jsonl"
        ultima = _ultima_linha(metricas_path)
        chave_metrica = (
            _chave_metrics(
                ultima.get("views"), ultima.get("status"),
                ultima.get("likes"), ultima.get("comments"),
            )
            if ultima is not None
            else None
        )
        if chave_metrica != chave:
            _append_jsonl(metricas_path, _linha_metrics(ts, record))
            resultado.metricas_appended += 1

    return resultado


# --------------------------------------------------------------------------
# Intake de print (RF16) — sem OCR, valores confirmados pelo chamador
# --------------------------------------------------------------------------

# Formatos aceitos, por magic (extensão de destino sai do magic, como na F6):
# png/jpeg/webp/gif. Sufixo da origem também precisa ser de imagem conhecida
# e consistente com o magic — arquivo de texto renomeado .png morre no magic.
_EXT_POR_MAGIC: list[tuple[str, Callable[[bytes], bool]]] = [
    ("png", lambda d: d[:8] == b"\x89PNG\r\n\x1a\n"),
    ("jpg", lambda d: d[:3] == b"\xff\xd8\xff"),
    ("webp", lambda d: d[:4] == b"RIFF" and d[8:12] == b"WEBP"),
    ("gif", lambda d: d[:6] in (b"GIF87a", b"GIF89a")),
]
_EXT_POR_SUFIXO = {".png": "png", ".jpg": "jpg", ".jpeg": "jpg", ".webp": "webp", ".gif": "gif"}


def _ext_por_magic(data: bytes) -> str | None:
    for ext, teste in _EXT_POR_MAGIC:
        if teste(data):
            return ext
    return None


def _validar_clip_ref(clip_ref: str) -> str:
    texto = (clip_ref or "").strip()
    if not _CLIP_REF_RE.fullmatch(texto):
        raise PrintMetricError(
            "clip_ref_invalido", f"clip_ref deve ser C<numero> (sem caminho): {clip_ref!r}"
        )
    return texto.upper()


def _contagem(valor: int | None, nome: str) -> int | None:
    if valor is None:
        return None
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 0:
        raise PrintMetricError(
            "print_valor_invalido", f"{nome} deve ser inteiro >= 0 ou None: {valor!r}"
        )
    return valor


def register_print_metric(
    root: Path | str,
    clip_ref: str,
    print_path: Path | str,
    *,
    views: int | None,
    likes: int | None,
    comments: int | None,
    status: str,
    confirmed: bool,
    submission_id: str | None = None,
    platform: str | None = None,
    post_url: str = "",
    clock: Callable[[], datetime] | None = None,
) -> PrintMetricResult:
    """Arquiva o print como evidência e anexa a coleta ``origin: "print"``.

    Valida tudo antes de escrever um byte: ``clip_ref`` sem traversal,
    ``confirmed`` obrigatório (print não vira verdade sem confirmação do
    chamador), imagem por magic+sufixo consistentes. A linha vai para
    ``metricas/<submission_id>.jsonl`` quando há ``submission_id`` (é o que
    tira o submission do ``missing_print``) e, sem ele, para
    ``metricas/<clip_ref>.jsonl``.
    """
    raiz = Path(root)
    ref = _validar_clip_ref(clip_ref)
    if confirmed is not True:
        raise PrintMetricError(
            "print_nao_confirmado",
            "valores de print só entram confirmados pelo chamador (confirmed=True)",
        )
    origem = Path(print_path)
    if not origem.is_file():
        raise PrintMetricError("print_inexistente", f"print não encontrado: {origem}")
    try:
        dados = origem.read_bytes()
    except OSError as exc:
        raise PrintMetricError("print_ilegivel", f"print ilegível ({origem}): {exc}") from exc
    ext_magic = _ext_por_magic(dados)
    ext_sufixo = _EXT_POR_SUFIXO.get(origem.suffix.lower())
    if ext_magic is None or ext_sufixo is None:
        raise PrintMetricError(
            "print_nao_imagem", "print não é png/jpeg/webp/gif (magic/sufixo não reconhecido)"
        )
    if ext_magic != ext_sufixo:
        raise PrintMetricError(
            "print_extensao_divergente",
            f"sufixo {origem.suffix!r} diverge do magic ({ext_magic})",
        )

    views_ok = _contagem(views, "views")
    likes_ok = _contagem(likes, "likes")
    comments_ok = _contagem(comments, "comments")
    status_canonico = canonical_status(status)
    if status_canonico == "unknown":
        raise PrintMetricError(
            "print_status_invalido",
            f"status deve ser pending|approved|rejected|deleted: {status!r}",
        )
    sid = (submission_id or "").strip() or None
    if sid is not None and not _id_seguro(sid):
        raise PrintMetricError("submission_id_invalido", f"submission_id inválido: {sid!r}")

    moment = _momento(clock)
    ts = moment.isoformat(timespec="seconds")
    stamp = moment.strftime("%Y%m%dT%H%M%S")

    dest_dir = raiz / "cortes" / ref / "metricas"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{stamp}.{ext_magic}"
    sufixo_n = 2
    while dest.exists() and dest.read_bytes() != dados:
        dest = dest_dir / f"{stamp}-{sufixo_n}.{ext_magic}"
        sufixo_n += 1
    if not dest.exists():
        from .vault import _atomic_write

        _atomic_write(dest, dados, replace=False)
    evidence = dest.relative_to(raiz).as_posix()

    metricas_path = raiz / ".clippia" / "scraper" / "metricas" / f"{sid or ref}.jsonl"
    line: dict[str, Any] = {
        "ts": ts,
        "submission_id": sid,
        "clip_ref": ref,
        "platform": (platform or "").strip().lower(),
        "post_url": post_url or "",
        "views": views_ok,
        "likes": likes_ok,
        "comments": comments_ok,
        "mvr_threshold": None,
        "mvr_hit": None,
        "engagement_pct": engagement_pct(views_ok, likes_ok, comments_ok),
        "origin": "print",
        "status": status_canonico,
        "evidence": evidence,
    }
    _append_jsonl(metricas_path, line)
    return PrintMetricResult(
        evidence=evidence, path=dest, metricas_path=metricas_path, line=line
    )


# --------------------------------------------------------------------------
# Resumo por campanha (leitura de envios/metricas)
# --------------------------------------------------------------------------

def summarize_campaign_metrics(root: Path | str) -> CampaignMetricsSummary:
    """Deriva contagens/views/MVR/prints faltantes do que já está no disco.

    - ``counts_by_status``: última linha de ``envios.jsonl`` por submission;
    - ``latest_views``/``mvr_hits``: última linha **não-print** de
      ``metricas/<submission_id>.jsonl`` (fix round 1: um print anexado por
      último não pode apagar o hit/views do CR — a linha de print tem
      ``mvr_hit=None`` por desenho);
    - ``latest_metrics``: última linha qualquer (o print continua visível
      aqui, com ``origin`` nomeado);
    - ``missing_print``: submissions ``instagram`` (não-deleted) sem
      nenhuma linha ``origin: "print"`` em suas métricas — tiktok/youtube
      não exigem print de envio IG, e deleted não precisa mais de evidência.
    """
    raiz = Path(root)
    sp_dir = raiz / ".clippia" / "scraper"
    envios = _ultima_por_submission(sp_dir / "envios.jsonl")

    metricas_dir = sp_dir / "metricas"
    latest: dict[str, dict[str, Any]] = {}
    latest_cr: dict[str, dict[str, Any] | None] = {}
    ids_com_print: set[str] = set()
    if metricas_dir.is_dir():
        for path in sorted(metricas_dir.glob("*.jsonl")):
            linhas = _linhas_jsonl(path)
            for linha in linhas:
                if linha.get("origin") == "print":
                    sid_print = linha.get("submission_id")
                    if isinstance(sid_print, str) and sid_print:
                        ids_com_print.add(sid_print)
            if _CLIP_REF_RE.fullmatch(path.stem):
                continue  # fallback de print sem submission_id: não é submission
            sid = linhas[-1].get("submission_id") if linhas else None
            sid = sid if isinstance(sid, str) and sid else path.stem
            if linhas:
                latest[sid] = linhas[-1]
                nao_print = [l for l in linhas if l.get("origin") != "print"]
                latest_cr[sid] = nao_print[-1] if nao_print else None

    counts: dict[str, int] = {}
    for linha in envios.values():
        status = linha.get("status")
        chave = status if isinstance(status, str) and status else "unknown"
        counts[chave] = counts.get(chave, 0) + 1

    universo = sorted(set(envios) | set(latest))
    latest_views: dict[str, int | None] = {}
    for sid in universo:
        # Fix round 1 (Important 1): views/hit vêm da última linha não-print;
        # print sozinho (sem CR nem envios) não inventa views.
        linha_cr = latest_cr.get(sid)
        if linha_cr is not None:
            views = linha_cr.get("views")
        elif sid in envios:
            views = envios[sid].get("views")
        else:
            views = None
        latest_views[sid] = views if isinstance(views, int) and not isinstance(views, bool) else None

    mvr_hits = sorted(
        sid for sid, linha in latest_cr.items() if linha is not None and linha.get("mvr_hit") is True
    )

    missing: list[str] = []
    for sid in universo:
        base = envios.get(sid) or latest.get(sid) or {}
        platform = str(base.get("platform") or "").strip().lower()
        status = str(base.get("status") or "").strip().lower()
        if platform == "instagram" and status != "deleted" and sid not in ids_com_print:
            missing.append(sid)

    return CampaignMetricsSummary(
        counts_by_status=counts,
        latest_views=latest_views,
        latest_metrics={sid: latest[sid] for sid in sorted(latest)},
        mvr_hits=mvr_hits,
        missing_print=sorted(missing),
        submissions_total=len(universo),
    )
