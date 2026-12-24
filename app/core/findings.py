"""Contrato interno leve de achados (Fase 1 PRD avisos-regras-desacoplamento).

No-op: só define shape/adapters/registro de metadados. Nenhuma regra de negócio
muda de lugar; detectores/decisores existentes continuam donos do comportamento.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


SEVERITY_ERRO = "ERRO"
SEVERITY_AVISO = "AVISO"
SEVERITY_INFO = "INFO"

BLOCK_HARD = "hard"
BLOCK_OVERRIDABLE = "overridable"
BLOCK_NEVER = "never"


@dataclass
class Finding:
    """Achado canônico interno. Adapters preservam os formatos legados nas bordas."""

    code: str
    severity: str
    message: str
    domain: str = ""
    rule_id: str = ""
    source: str = "codigo"
    blocking: str = ""
    path: str | None = None
    t: float | None = None
    categoria: str = ""
    evidence: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.rule_id:
            self.rule_id = f"{self.domain}.{self.code}" if self.domain else self.code


# ---------------------------------------------------------------------------
# Registry de metadados (só mapeamento; NÃO move lógica nem decide bloqueio).
# Campos: domain, severity, blocking, categoria (quando aplicável).
# ---------------------------------------------------------------------------

_RULES: dict[str, dict[str, str]] = {
    # preflight (detector: factories.edit.preflight / helpers)
    "pronome_sem_referente": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "factual"},
    "referente_ambiguo": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "factual"},
    "palavrao": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "patrocinio": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "factual"},
    "referencia_interna": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "comeca_no_meio": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "tela_cita_quem_ninguem_fala": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "logo_no_quadro": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "factual"},
    "foto_split": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "material_pendente"},
    "split_sem_foto": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "factual"},
    "foto_generica": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "foto_parada_demais": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "split_sem_video": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "factual"},
    "video_terceiros": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "split_comeca_sem_video": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "factual"},
    "video_logo_no_crop": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "factual"},
    "video_curto": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "video_longo": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "video_sem_evidencia": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "imagem_negativa": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "factual"},
    "video_r9_nao_revisado": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "video_ampliado": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "gancho_fraco": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "gancho_sem_sujeito": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "gancho_sem_payoff": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "ressalva_cortada": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "factual"},
    "emenda_em_fala": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_OVERRIDABLE, "categoria": "factual"},
    "emenda_sem_pausa": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "marcador_orfao": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "corte_em_palavra_incerta": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "emendas_demais": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "filler_candidato": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "sem_janela_camera": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "estrutural"},
    "camera_refs_faltantes": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_HARD, "categoria": "estrutural"},
    "final_incompleto": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "factual"},
    "fases_invalidas": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "estrutural"},
    "contexto_antes_do_gancho": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "factual"},
    "fases_obrigatorias": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "factual"},
    "sem_fases": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "sem_cold_open": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "titulo_sem_lastro": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "sem_cta": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "cta_invalida": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "factual"},
    "famoso_nao_declarado": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "factual"},
    "card_duracao": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "estrutural"},
    "preroll_ausente": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "material_pendente"},
    "preroll_curto": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "material_pendente"},
    "preroll_voz_cortada": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "material_pendente"},
    "preroll_voz_ia": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "material_pendente"},
    "preroll_longo": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "elemento_cobre_rosto": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "factual"},
    "cobre_marca_dagua": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "factual"},
    "podcast_visivel_min": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "factual"},
    "podcast_visivel": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "factual"},
    "faixa_excluida": {"domain": "campaign", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "factual"},
    # B-roll (trava especial: ignore_broll)
    "broll_receita_sem_suporte": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "material_pendente"},
    "broll_obrigatorio": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "material_pendente"},
    "broll_lacuna": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "material_pendente"},
    "broll_longo": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "material_pendente"},
    "broll_no_gancho": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "material_pendente"},
    "broll_na_emenda": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "material_pendente"},
    "broll_proximo": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "material_pendente"},
    "broll_desalinhado": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "material_pendente"},
    "broll_ausente": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "material_pendente"},
    "broll_ia": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "material_pendente"},
    "broll_sem_manifesto": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "material_pendente"},
    "broll_nao_revisado": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "material_pendente"},
    "broll_sensivel": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "material_pendente"},
    "broll_pendente": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "material_pendente"},
    "broll_plano_invalido": {"domain": "preflight", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE, "categoria": "material_pendente"},
    "broll_plano_ignorado": {"domain": "preflight", "severity": "AVISO", "blocking": BLOCK_NEVER, "categoria": "material_pendente"},
    # post / compliance
    "post_stale": {"domain": "post", "severity": "ERRO", "blocking": BLOCK_HARD},
    "post_stale_trechos": {"domain": "post", "severity": "AVISO", "blocking": BLOCK_NEVER},
    "post_stale_base": {"domain": "post", "severity": "AVISO", "blocking": BLOCK_NEVER},
    "hashtag_obrigatoria": {"domain": "post", "severity": "ERRO", "blocking": BLOCK_HARD},
    "menciona_ia": {"domain": "compliance", "severity": "ERRO", "blocking": BLOCK_HARD},
    "japones": {"domain": "compliance", "severity": "ERRO", "blocking": BLOCK_HARD},
    "nao_ingles": {"domain": "compliance", "severity": "AVISO", "blocking": BLOCK_NEVER},
    "marca_bloqueada": {"domain": "compliance", "severity": "ERRO", "blocking": BLOCK_HARD},
    "marca_no_texto": {"domain": "compliance", "severity": "ERRO", "blocking": BLOCK_OVERRIDABLE},
    "homoglifo": {"domain": "post", "severity": "ERRO", "blocking": BLOCK_HARD},
    "cta": {"domain": "post", "severity": "ERRO", "blocking": BLOCK_HARD},
    "credito_ausente": {"domain": "post", "severity": "ERRO", "blocking": BLOCK_HARD},
    "yt_caractere_proibido": {"domain": "post", "severity": "ERRO", "blocking": BLOCK_HARD},
    "tags_yt_500": {"domain": "post", "severity": "ERRO", "blocking": BLOCK_HARD},
    "x_280": {"domain": "post", "severity": "ERRO", "blocking": BLOCK_HARD},
    "hashtags_ig_30": {"domain": "post", "severity": "ERRO", "blocking": BLOCK_HARD},
    "caractere_cr": {"domain": "post", "severity": "ERRO", "blocking": BLOCK_HARD},
    "casa_legenda": {"domain": "post", "severity": "AVISO", "blocking": BLOCK_NEVER},
    "casa_descricao": {"domain": "post", "severity": "AVISO", "blocking": BLOCK_NEVER},
    "casa_hashtags": {"domain": "post", "severity": "AVISO", "blocking": BLOCK_NEVER},
    "checklist_desatualizado": {"domain": "post", "severity": "AVISO", "blocking": BLOCK_NEVER},
    "post_invalido": {"domain": "post", "severity": "ERRO", "blocking": BLOCK_HARD},
    "post_md_divergente": {"domain": "post", "severity": "AVISO", "blocking": BLOCK_NEVER},
    "post_json_editado": {"domain": "post", "severity": "AVISO", "blocking": BLOCK_NEVER},
    "post_ausente": {"domain": "post", "severity": "ERRO", "blocking": BLOCK_HARD},
    "sem_versao_vigente": {"domain": "post", "severity": "ERRO", "blocking": BLOCK_HARD},
    # swarm
    "pronome_sem_dono": {"domain": "swarm", "severity": "AVISO", "blocking": BLOCK_NEVER},
    "abertura_host_cta": {"domain": "swarm", "severity": "AVISO", "blocking": BLOCK_NEVER},
    "apresentador_ausente": {"domain": "swarm", "severity": "AVISO", "blocking": BLOCK_NEVER},
    "anuncio_inteiro": {"domain": "swarm", "severity": "ERRO", "blocking": BLOCK_HARD},
    "nao_renderizavel": {"domain": "swarm", "severity": "AVISO", "blocking": BLOCK_NEVER},
    "duracao_fora": {"domain": "swarm", "severity": "AVISO", "blocking": BLOCK_NEVER},
    "gancho_duplicado": {"domain": "swarm", "severity": "AVISO", "blocking": BLOCK_NEVER},
    "fala_perdida": {"domain": "swarm", "severity": "AVISO", "blocking": BLOCK_NEVER},
    "credito_bumper": {"domain": "swarm", "severity": "AVISO", "blocking": BLOCK_NEVER},
    "legenda_corrompida": {"domain": "swarm", "severity": "AVISO", "blocking": BLOCK_NEVER},
    "gancho_fora_da_janela": {"domain": "swarm", "severity": "AVISO", "blocking": BLOCK_NEVER},
    "contexto_faltando": {"domain": "swarm", "severity": "AVISO", "blocking": BLOCK_NEVER},
    "sem_payoff": {"domain": "swarm", "severity": "AVISO", "blocking": BLOCK_NEVER},
    "emenda_brusca": {"domain": "swarm", "severity": "AVISO", "blocking": BLOCK_NEVER},
    "outro": {"domain": "swarm", "severity": "AVISO", "blocking": BLOCK_NEVER},
    # render / assets
    "sfx_ausente": {"domain": "render", "severity": "ERRO", "blocking": BLOCK_HARD},
    "fx_asset_ausente": {"domain": "render", "severity": "AVISO", "blocking": BLOCK_NEVER},
    "fx_audio_invalido": {"domain": "render", "severity": "ERRO", "blocking": BLOCK_HARD},
}


def rule_meta(code: str, domain: str = "") -> dict[str, str]:
    """Metadados do registro; fallback seguro (não inventa bloqueio)."""
    meta = dict(_RULES.get(code, {}))
    if domain and not meta.get("domain"):
        meta["domain"] = domain
    return meta


def rule_id_for(code: str, domain: str = "") -> str:
    d = domain or rule_meta(code).get("domain", "")
    return f"{d}.{code}" if d else code


# ---------------------------------------------------------------------------
# Adapters (bordas). Round-trip preserva o formato legado.
# ---------------------------------------------------------------------------

def from_preflight_dict(d: dict[str, Any], *, domain: str = "preflight") -> Finding:
    code = str(d.get("codigo") or "")
    meta = rule_meta(code, domain)
    raw_t = d.get("t")
    try:
        t = float(raw_t) if raw_t is not None else None
    except (TypeError, ValueError):
        t = None
    return Finding(
        code=code,
        severity=str(d.get("nivel") or meta.get("severity") or SEVERITY_AVISO),
        message=str(d.get("msg") or ""),
        domain=meta.get("domain") or domain,
        rule_id=rule_id_for(code, meta.get("domain") or domain),
        source=str(d.get("source") or "codigo"),
        blocking=meta.get("blocking") or "",
        t=t,
        categoria=str(d.get("categoria") or ""),
        evidence={k: v for k, v in d.items() if k not in {"nivel", "codigo", "msg", "t", "categoria", "source"}},
    )


def to_preflight_dict(f: Finding) -> dict[str, Any]:
    out: dict[str, Any] = {
        "nivel": f.severity,
        "codigo": f.code,
        "t": 0.0 if f.t is None else f.t,
        "msg": f.message,
    }
    if f.categoria:
        out["categoria"] = f.categoria
    if f.evidence:
        for k, v in f.evidence.items():
            out.setdefault(k, v)
    return out


def from_post_dict(d: dict[str, Any], *, domain: str = "post") -> Finding:
    code = str(d.get("codigo") or "")
    meta = rule_meta(code, domain)
    return Finding(
        code=code,
        severity=str(d.get("nivel") or meta.get("severity") or SEVERITY_AVISO),
        message=str(d.get("msg") or ""),
        domain=meta.get("domain") or domain,
        rule_id=rule_id_for(code, meta.get("domain") or domain),
        source=str(d.get("source") or "codigo"),
        blocking=meta.get("blocking") or "",
        path=(str(d["caminho"]) if d.get("caminho") is not None else None),
        evidence={k: v for k, v in d.items() if k not in {"nivel", "codigo", "msg", "caminho", "source"}},
    )


def to_post_dict(f: Finding) -> dict[str, Any]:
    out: dict[str, Any] = {
        "nivel": f.severity,
        "codigo": f.code,
        "caminho": f.path or "",
        "msg": f.message,
    }
    if f.evidence:
        for k, v in f.evidence.items():
            out.setdefault(k, v)
    return out


def from_swarm_risk(d: dict[str, Any], *, domain: str = "swarm") -> Finding:
    code = str(d.get("code") or "")
    meta = rule_meta(code, domain)
    return Finding(
        code=code,
        severity=str(d.get("severity") or meta.get("severity") or SEVERITY_AVISO),
        message=str(d.get("detail") or d.get("msg") or ""),
        domain=meta.get("domain") or domain,
        rule_id=rule_id_for(code, meta.get("domain") or domain),
        source=str(d.get("source") or "codigo"),
        blocking=meta.get("blocking") or BLOCK_NEVER,
        evidence={k: v for k, v in d.items() if k not in {"code", "detail", "msg", "source", "severity"}},
    )


def to_swarm_risk(f: Finding) -> dict[str, Any]:
    return {"code": f.code, "detail": f.message, "source": f.source or "codigo"}

# ---------------------------------------------------------------------------
# Fase 2: política de bloqueio central (no-op) + DecisionReport
# ---------------------------------------------------------------------------

BROLL_TRAVA = frozenset({
    "broll_obrigatorio", "broll_lacuna", "broll_longo", "broll_no_gancho",
    "broll_na_emenda", "broll_receita_sem_suporte", "broll_pendente",
    "broll_plano_invalido",
})  # só --ignore-broll libera; logo/IA/arquivo ausente seguem --ignore-preflight


def preflight_line_text(d: dict[str, Any]) -> str:
    """Texto equivalente ao capturado por postsend do markdown (após '**ERRO** ')."""
    t = float(d.get("t") or 0.0)
    cat = f" [{d['categoria']}]" if d.get("categoria") else ""
    return f"`{d.get('codigo', '')}`{cat} ({t:.1f}s): {d.get('msg', '')}"


@dataclass
class DecisionReport:
    findings: list[Finding]
    errors: list[Finding]
    warnings: list[Finding]
    infos: list[Finding]
    blocking_findings: list[Finding]
    camera_bloqueada: bool = False
    camera_refs_faltantes: list[str] = field(default_factory=list)
    mode: str = ""
    overrides: list[str] = field(default_factory=list)

    @property
    def blocked(self) -> bool:
        if self.mode == "preflight_only":
            return bool(self.blocking_findings)
        # camera_bloqueada é gate de render (helpers._preflight); outros modos não bloqueiam por câmera.
        return bool(self.blocking_findings) or (self.camera_bloqueada and self.mode in ("render", "clip", ""))

    @property
    def exit_code(self) -> int:
        # preflight_only: 1 só quando strict+erros (blocking_findings já reflete isso)
        return 1 if self.blocked else 0

    def to_preflight_dict(self) -> dict[str, Any]:
        """Dict máquina (preflight.json ao lado do preflight.md)."""
        return {
            "schema": "preflight_decision/1",
            "mode": self.mode,
            "overrides": list(self.overrides),
            "camera_bloqueada": self.camera_bloqueada,
            "camera_refs_faltantes": list(self.camera_refs_faltantes),
            "erros": len(self.errors),
            "avisos": len(self.warnings),
            "bloqueantes": len(self.blocking_findings),
            "blocked": self.blocked,
            "blocking_codes": [f.code for f in self.blocking_findings],
            "findings": [to_preflight_dict(f) for f in self.findings],
        }


def _as_finding(item: Finding | dict[str, Any], *, domain: str = "") -> Finding:
    if isinstance(item, Finding):
        return item
    if domain == "post":
        return from_post_dict(item, domain=domain)
    if domain and domain != "post":
        # domínio explícito (preflight/swarm/render/campaign/...) usa o shape preflight
        return from_preflight_dict(item, domain=domain)
    # sem domínio: infere pelo shape
    if "caminho" in item and "nivel" in item and "codigo" in item:
        return from_post_dict(item, domain="post")
    return from_preflight_dict(item, domain="preflight")


def _is_overridden(code: str, *, mode: str, overrides: set[str]) -> bool:
    if mode == "post_send":
        # postsend: --ignore-preflight ignora QUALQUER ERRO (comportamento legado preservado)
        return "ignore_preflight" in overrides
    # render/clip (default): BROLL_TRAVA s? cai com --ignore-broll; demais com --ignore-preflight
    if code in BROLL_TRAVA:
        return "ignore_broll" in overrides
    return "ignore_preflight" in overrides


def decide(
    findings: list[Finding | dict[str, Any]],
    *,
    mode: str = "render",
    overrides: set[str] | None = None,
    camera_bloqueada: bool = False,
    camera_refs_faltantes: list[str] | None = None,
    strict: bool = False,
    domain: str = "preflight",
) -> DecisionReport:
    """Política de bloqueio central (no-op). Não move regra de domínio; só decide."""
    ov = set(overrides or [])
    cams = list(camera_refs_faltantes or [])
    normalized = [_as_finding(f, domain=domain) for f in findings]
    errors = [f for f in normalized if f.severity == SEVERITY_ERRO]
    warnings = [f for f in normalized if f.severity == SEVERITY_AVISO]
    infos = [f for f in normalized if f.severity == SEVERITY_INFO]

    if mode == "preflight_only":
        # preflight-only sai antes do gate de câmera e ignora overrides (comportamento legado)
        blocking = list(errors) if strict else []
    elif mode in ("post_build", "post_check", "post_validate"):
        blocking = list(errors)
    elif mode == "post_send":
        blocking = [f for f in errors if not _is_overridden(f.code, mode=mode, overrides=ov)]
    else:
        # render/clip default
        blocking = [f for f in errors if not _is_overridden(f.code, mode=mode, overrides=ov)]

    return DecisionReport(
        findings=normalized,
        errors=errors,
        warnings=warnings,
        infos=infos,
        blocking_findings=blocking,
        camera_bloqueada=bool(camera_bloqueada),
        camera_refs_faltantes=cams,
        mode=mode,
        overrides=sorted(ov),
    )


def preflight_errors_from_md(text: str) -> list[str]:
    """Fallback legado: extrai mensagens ERRO do preflight.md (regex)."""
    import re
    return re.findall(r"^- \*\*ERRO\*\* (.+)$", text, re.M)
