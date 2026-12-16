"""Projeções humanas derivadas: ``documentos/campanha.md`` e ``REGRAS.md`` (RF10).

As duas nascem com o cabeçalho ``<!-- Gerado: scraper campaign/1 <captured_at> -->``.
``campanha.md`` é sempre regenerável. ``REGRAS.md`` só é escrito pela
primeira vez ou quando já traz esse cabeçalho; um ``REGRAS.md`` curado sem o
cabeçalho nunca é tocado — a projeção sai em ``REGRAS.scraper.md`` com
warning. Escrita atômica e idempotente: o cabeçalho usa o ``captured_at`` do
snapshot, nunca o relógio, então a 2ª execução produz os mesmos bytes.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from ..models import Campaign
from ..vault import _atomic_write

GERADO_PREFIX = "<!-- Gerado: scraper campaign/1 "

_BLOCO_REGRAS_FIXO = """## Regras do projeto

- Texto na tela em inglês.
- Sem imagem, vídeo ou voz gerados por IA.
- Pré-voo (clip-preflight) antes de renderizar; ERRO do pré-voo bloqueia a renderização.
"""


def _cabecalho(campaign: Campaign) -> str:
    return f"<!-- Gerado: scraper campaign/1 {campaign.captured_at} -->"


def _usd(cents: int) -> str:
    sinal = "-" if cents < 0 else ""
    valor = abs(int(cents))
    return f"US$ {sinal}{valor // 100:,}.{valor % 100:02d}"


def _hashtags(campaign: Campaign) -> list[str]:
    out: list[str] = []
    for tag in campaign.briefing.caption_hashtags:
        limpa = str(tag).strip().lstrip("#").strip()
        if limpa and limpa not in out:
            out.append(limpa)
    return out


def _linhas_payout(campaign: Campaign) -> list[str]:
    if not campaign.payout:
        return ["- (sem payout no snapshot)"]
    linhas: list[str] = []
    for row in campaign.payout:
        if not row.cpm_cents and not row.min_clip_cents and not row.max_clip_cents:
            # Snapshot sem taxa (ex.: guillaume: `fee` sem semântica confirmada,
            # `payout-terms/mine` vazio): dizer "não confirmado", nunca US$ 0.00
            # como se fosse valor real — payout não se inventa.
            linhas.append(f"- {row.platform}: taxa não confirmada no snapshot (sem CPM/payout informado)")
            continue
        modo = "até" if row.cpm_mode == "ate" else "fixo"
        linhas.append(
            f"- {row.platform}: {_usd(row.cpm_cents)} por 1K ({modo}); "
            f"clip {_usd(row.min_clip_cents)}–{_usd(row.max_clip_cents)}"
        )
        for pais in row.by_country:
            lugares = ", ".join(pais.countries) if pais.countries else "demais países"
            linhas.append(f"  - {pais.tier} ({lugares}): {_usd(pais.cpm_cents)}")
    return linhas


def _linhas_materiais(campaign: Campaign) -> list[str]:
    if not campaign.materials:
        return ["- (sem materiais no snapshot)"]
    return [f"- [{m.type}] {m.title} — {m.url}" for m in campaign.materials]


def _linhas_hashtags(campaign: Campaign) -> list[str]:
    tags = _hashtags(campaign)
    if not tags:
        return ["- (nenhuma hashtag no snapshot)"]
    return [f"- #{tag}" for tag in tags]


def render_campanha_md(campaign: Campaign) -> str:
    """Resumo humano da coleta (título/status/orçamento/payout/hashtags/materiais/episódios/links)."""
    linhas = [
        _cabecalho(campaign),
        "",
        f"# {campaign.title or '(sem título)'}",
        "",
        f"- Status: {campaign.status or 'unknown'}",
        f"- Capturado em: {campaign.captured_at}",
        f"- Fonte: {campaign.url}",
    ]
    if campaign.agency.name:
        linhas.append(
            f"- Agência: {campaign.agency.name} ({campaign.agency.slug}); "
            f"campanhas lançadas: {campaign.agency.campaigns_launched}"
        )
    linhas.append(f"- Participantes: {campaign.participants}")
    linhas += [
        "",
        "## Orçamento",
        "",
        f"- Gasto: {_usd(campaign.budget.spent_cents)}",
        f"- Total: {_usd(campaign.budget.total_cents)}",
        f"- Restante: {_usd(campaign.budget.remaining_cents or 0)}",
        "",
        "## Payout",
        "",
        *_linhas_payout(campaign),
        "",
        "## Hashtags obrigatórias",
        "",
        *_linhas_hashtags(campaign),
        "",
        "## Materiais",
        "",
        *_linhas_materiais(campaign),
        "",
        "## Episódios",
        "",
    ]
    if campaign.episodes:
        for ep in campaign.episodes:
            arquivo = ep.file or "(sem arquivo)"
            titulo = ep.title or "(sem título)"
            linhas.append(f"- {ep.video_id} ({ep.kind}) {titulo} — {arquivo}")
    else:
        linhas.append("- (nenhum no snapshot)")
    linhas += ["", "## Links", "", f"- Fonte: {campaign.url}"]
    if campaign.cover.url:
        linhas.append(f"- Capa: {campaign.cover.url}")
    for material in campaign.materials:
        linhas.append(f"- {material.title}: {material.url}")
    linhas += ["", "## Warnings", ""]
    if campaign.warnings:
        linhas += [f"- {w}" for w in campaign.warnings]
    else:
        linhas.append("- (nenhum)")
    return "\n".join(linhas) + "\n"


def render_regras_md(campaign: Campaign, *, brief_text: str | None = None) -> str:
    """Template de regras: fonte, payout, hashtags, materiais, brief e bloco fixo."""
    if brief_text and brief_text.strip():
        brief = brief_text.strip()
    else:
        brief = (
            "Brief externo não incluído nesta projeção "
            f"(materiais bloqueados no snapshot: {campaign.locked.materials}; "
            f"regras bloqueadas: {campaign.locked.rules}). "
            "Ver a seção Materiais."
        )
    linhas = [
        _cabecalho(campaign),
        "",
        f"# REGRAS — {campaign.title or '(sem título)'}",
        "",
        "## Fonte",
        "",
        f"- URL: {campaign.url}",
        f"- Capturado em: {campaign.captured_at}",
        f"- Status: {campaign.status or 'unknown'}",
        "",
        "## Payout",
        "",
        *_linhas_payout(campaign),
        "",
        "## Hashtag obrigatória",
        "",
        *_linhas_hashtags(campaign),
        "",
        "## Materiais",
        "",
        *_linhas_materiais(campaign),
        "",
        "## Brief",
        "",
        brief,
        "",
        _BLOCO_REGRAS_FIXO.rstrip(),
        "",
    ]
    return "\n".join(linhas)


def _e_gerado(texto: str) -> bool:
    """True quando a primeira linha não vazia é o cabeçalho do scraper."""
    for linha in texto.splitlines():
        if linha.strip():
            return linha.lstrip("\ufeff").startswith(GERADO_PREFIX)
    return False


@dataclass(frozen=True)
class ProjectionsResult:
    campanha_path: Path
    campanha_changed: bool
    regras_path: Path
    regras_mode: str  # "created" | "updated" | "sidecar"
    regras_changed: bool
    warnings: list[str]


def _escrever(path: Path, texto: str, *, dry_run: bool) -> bool:
    """Escreve atomicamente se o conteúdo mudou; devolve se mudou (ou mudaria)."""
    dados = texto.encode("utf-8")
    if path.is_file() and path.read_bytes() == dados:
        return False
    if not dry_run:
        _atomic_write(path, dados, replace=True)
    return True


def _sidecar_livre(documentos: Path, conteudo: bytes) -> Path:
    """Destino do sidecar sem pisar em conteúdo divergente já existente (I1).

    ``REGRAS.scraper.md`` divergente do conteúdo gerado nunca é sobrescrito:
    o destino vira ``REGRAS.scraper-<sha1[:8] do conteúdo>.md`` (precisão
    crescente se esse nome também estiver ocupado por bytes outros).
    """
    base = documentos / "REGRAS.scraper.md"
    if not base.is_file() or base.read_bytes() == conteudo:
        return base
    sha1 = hashlib.sha1(conteudo).hexdigest()
    for tamanho in (8, 12, 16, 24, 32, 40):
        candidato = documentos / f"REGRAS.scraper-{sha1[:tamanho]}.md"
        if not candidato.is_file() or candidato.read_bytes() == conteudo:
            return candidato
    return documentos / f"REGRAS.scraper-{sha1}.md"


def write_projections(
    campaign_root: Path | str,
    campaign: Campaign,
    *,
    brief_text: str | None = None,
    dry_run: bool = False,
) -> ProjectionsResult:
    """Projeta ``campanha.md`` (sempre) e ``REGRAS.md``/``REGRAS.scraper.md`` (com guarda).

    Com ``dry_run=True`` nada é escrito (nem diretórios criados); os campos
    ``*_changed``/``regras_mode`` descrevem o plano.
    """
    root = Path(campaign_root)
    documentos = root / "documentos"
    campanha_path = documentos / "campanha.md"
    campanha_changed = _escrever(campanha_path, render_campanha_md(campaign), dry_run=dry_run)

    regras = render_regras_md(campaign, brief_text=brief_text)
    regras_path = documentos / "REGRAS.md"
    warnings: list[str] = []
    if not regras_path.is_file():
        mode = "created"
    elif _e_gerado(regras_path.read_text(encoding="utf-8-sig", errors="replace")):
        mode = "updated"
    else:
        mode = "sidecar"
        destino = _sidecar_livre(documentos, regras.encode("utf-8"))
        if destino.name != "REGRAS.scraper.md":
            warnings.append(
                "regras_sidecar_divergente: REGRAS.scraper.md existe com conteúdo "
                f"distinto do gerado e foi preservado; projeção escrita em {destino.name}"
            )
        regras_path = destino
        warnings.append(
            "regras_curado_preservado: REGRAS.md sem cabeçalho Gerado:; "
            f"projeção escrita em {destino.name}"
        )
    regras_changed = _escrever(regras_path, regras, dry_run=dry_run)
    if mode == "updated" and not regras_changed:
        mode = "updated"  # já estava idêntico; o dono continua sendo o scraper
    return ProjectionsResult(
        campanha_path=campanha_path,
        campanha_changed=campanha_changed,
        regras_path=regras_path,
        regras_mode=mode,
        regras_changed=regras_changed,
        warnings=warnings,
    )
