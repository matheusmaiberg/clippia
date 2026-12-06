"""Agente compliance_check v1: fase única de validações de compliance (0 requisição, só código) após `fit` e antes de `creator`.
Elimina validações duplicadas em `pregate`, `critic`, `creator`, `visual_check`.

Roda, para CADA candidato da lista de trabalho (aprovado/ajustar do critic):
  1. preflight.findings no roteiro tocado (script final do clipe) — ERRO/AVISO determinísticos
  2. compliance.text_findings nos campos de tela (overlay, title, hook_text) — ERRO: IA/japonês/marca bloqueada

Saída compartilhada com fases downstream via context: `compliance_check` com achados por candidato.
"""
from __future__ import annotations

from core import compliance
from factories.edit import preflight, people

from . import episode_map
from .common import Ctx, played, script_lines


VERSION = "1"
PROMPTS: list[str] = []


def _build_registry(stories: list[dict]) -> dict[str, dict]:
    """Constrói registry para preflight.findings a partir das fichas do episode_map.
    Formato esperado: {pid: {"nomes": [nome1, nome2, ...]}}"""
    registry = {}
    # Carrega registry base do assets (pessoas conhecidas com fotos)
    try:
        base_registry = people.load_registry()
        registry.update(base_registry)
    except Exception:
        pass
    # Adiciona referentes das fichas do episode_map
    for s in stories:
        for r in s.get("referents") or []:
            pid = r.get("refers_to")
            if not pid:
                continue
            nome = str(pid).strip()
            if pid not in registry:
                registry[pid] = {"nomes": []}
            if nome and nome not in registry[pid]["nomes"]:
                registry[pid]["nomes"].append(nome)
            # Também adiciona o pronome como referência
            pron = r.get("pronoun")
            if pron and pron not in registry[pid]["nomes"]:
                registry[pid]["nomes"].append(pron)
    return registry


def _build_script(idx, m: dict, words) -> list[dict]:
    """Constrói o script tocado (mesmo formato que preflight.findings espera)."""
    from factories.edit import resolve as RS
    from factories.edit.timeline import Timeline

    if m.get("parts"):
        segs = RS.segments_from_parts(idx, words, m["parts"], {})
    else:
        i, j = idx.span(m["u_start"], m["u_end"])
        segs = RS.segments_from_units(idx, words, i, j, {})

    # Timeline dummy para preflight.build_script (usa os segmentos já resolvidos)
    class _TL:
        def __init__(self, segs):
            self.segments = segs
        def to_final(self, t):
            return t

    tl = _TL(segs)
    return preflight.build_script({"cameras": []}, words, tl)


def run(ctx: Ctx) -> dict:
    import time
    from core import log as clog
    clog.step("iniciando compliance_check")
    t0 = time.perf_counter()

    fitd = ctx.inputs["fit"]
    cands = fitd["candidates"]
    words = ctx.words()
    idx = ctx.idx
    mp = ctx.inputs.get("episode_map") or {}
    stories = mp.get("stories") or []
    
    # Constrói registry combinado (assets + episode_map referents)
    registry = _build_registry(stories)

    # Carrega marcas bloqueadas da campanha
    brands = compliance.load_brands(campaign=ctx.c)

    out = []
    for c in cands:
        m = c["moment"]
        script = _build_script(idx, m, words)

        # 1. preflight.findings no roteiro tocado
        overlay = m.get("overlay") or []
        pf_findings = preflight.findings(script, overlay, registry, policy=None)

        # Filtra só ERRO e AVISO do pré-voo (códigos conhecidos)
        pf_codes = {
            "pronome_sem_referente", "referente_ambiguo", "patrocinio",
            "comeca_no_meio", "tela_cita_quem_ninguem_fala",
            "referencia_interna", "palavrao", "logo_no_quadro",
            "gancho_fraco", "gancho_sem_sujeito",
            "fases_obrigatorias", "sem_fases", "sem_cold_open",
            "final_incompleto", "fases_invalidas", "contexto_antes_do_gancho",
            "sem_janela_camera", "emenda_sem_pausa", "emenda_em_fala",
            "ressalva_cortada", "marcador_orfao", "corte_em_palavra_incerta",
            "emendas_demais", "split_sem_foto", "foto_generica", "foto_parada_demais",
            "split_sem_video", "video_terceiros", "split_comeca_sem_video",
            "video_logo_no_crop", "video_curto", "video_longo",
            "video_sem_evidencia", "imagem_negativa", "video_r9_nao_revisado",
            "video_ampliado", "cobre_marca_dagua", "elemento_cobre_rosto",
            "podcast_visivel_min", "podcast_visivel"
        }
        preflight_results = [
            {"code": f["codigo"], "level": f["nivel"], "t": f["t"], "msg": f["msg"]}
            for f in pf_findings
            if f["codigo"] in pf_codes
        ]

        # 2. compliance.text_findings nos campos de tela
        # Campos que aparecem na tela: overlay, title, hook_text
        screen_fields = {}
        if overlay:
            screen_fields["overlay"] = " / ".join(overlay)
        if m.get("title"):
            screen_fields["title"] = m["title"]
        if m.get("hook"):
            screen_fields["hook"] = m["hook"]

        text_findings_raw = compliance.text_findings(screen_fields, set(screen_fields.keys()), brands)
        text_findings = [
            {"code": f["codigo"], "level": f["nivel"], "t": 0.0, "msg": f["msg"]}
            for f in text_findings_raw
        ]

        # 3. Combina e categoriza
        all_findings = preflight_results + text_findings
        erros = [f for f in all_findings if f["level"] == "ERRO"]
        avisos = [f for f in all_findings if f["level"] == "AVISO"]

        out.append({
            "id": c["id"],
            "verdict": c["verdict"],
            "preflight": preflight_results,
            "text_findings": text_findings,
            "erros": erros,
            "avisos": avisos,
            "tem_erro": bool(erros),
        })

    dt = time.perf_counter() - t0
    clog.step(f"compliance_check concluído: {len(cands)} candidatos, {sum(1 for x in out if x['tem_erro'])} com ERRO")
    clog.metric("phase_duration_s", round(dt, 3), phase="compliance_check", candidatos=len(cands), com_erro=sum(1 for x in out if x["tem_erro"]))

    return {"schema": "compliance_check/1", "n_candidatos": len(cands), "candidates": out}