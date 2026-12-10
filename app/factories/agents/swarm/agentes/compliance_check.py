"""Agente compliance_check v1: fase única de validações de compliance (0 requisição, só código) após `fit` e antes de `creator`.
Elimina validações duplicadas em `pregate`, `critic`, `creator`, `visual_check`.

Roda, para CADA candidato da lista de trabalho (aprovado/ajustar do critic):
  1. preflight.findings no roteiro tocado (script final do clipe) — ERRO/AVISO determinísticos
  2. compliance.text_findings nos campos de tela (overlay, title, hook_text) — ERRO: IA/japonês/marca bloqueada

Saída compartilhada com fases downstream via context: `compliance_check` com achados por candidato.

Entradas: episode_map, fit, moment_finder (para pegar referents dos clusters)
"""
from __future__ import annotations

from core import compliance
from factories.edit import preflight, people

from . import episode_map
from .common import Ctx, played, script_lines


VERSION = "1"
PROMPTS: list[str] = []


def _build_registry(stories: list[dict], people_list: list[dict] | None = None, idx=None, words=None, m=None) -> dict[str, dict]:
    """Constrói registry para preflight.findings a partir das fichas do episode_map.
    Formato esperado: {pid: {"nomes": [nome1, nome2, ...], "speaker": "NOME_CAMERA"}}
    Adiciona informações de quem está falando para desambiguar pronomes."""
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
    # Adiciona pessoas do mapa (campo "people") com speaker da câmera se disponível
    if people_list:
        for p in people_list:
            pid = p.get("name")
            if not pid:
                continue
            if pid not in registry:
                registry[pid] = {"nomes": []}
            # Adiciona variações do nome
            for tok in p.get("name", "").split():
                if tok and tok not in registry[pid]["nomes"]:
                    registry[pid]["nomes"].append(tok)
            if p.get("name") not in registry[pid]["nomes"]:
                registry[pid]["nomes"].append(p.get("name"))
            # Se temos idx, words, m, tenta inferir quem fala no momento
            if idx and words and m:
                try:
                    from factories.agents.swarm.agentes import speakers
                    # Usa speaker_track para saber quem narra esta história
                    uids = speakers.sample_uids(idx, m["u_start"], m["u_end"])
                    track = speakers.speaker_track(None, idx, "", uids)  # Sem c/episode - só retorna cache se houver
                    if track:
                        # Pega o falante dominante
                        from collections import Counter
                        cnt = Counter(v for v in track.values() if v not in ("?", "WIDE", "AD"))
                        if cnt:
                            dominant = cnt.most_common(1)[0][0]
                            registry[pid]["speaker"] = dominant
                except Exception:
                    pass
    return registry


def _build_script(idx, m: dict, words, ctx_c=None, episode="") -> list[dict]:
    """Constrói o script tocado (mesmo formato que preflight.findings espera).
    Inclui informações de speaker usando speaker_track se disponível."""
    from factories.edit import resolve as RS
    from factories.edit.timeline import Timeline

    # Config padrão para resolve (necessário para segments_from_units/parts)
    default_cr = {
        "filler_max_words": 5,
        "filler_regex": [
            "^(you know what i'?m saying)\\??$",
            "^(you know)\\??$",
            "^(right)\\??$",
            "^(yeah)\\.?$",
            "^(man)\\.?$",
            "^(uh+|um+)\\.?$"
        ],
        "lead_trim_max_words": 3,
        "lead_trim_regex": [
            "^(let's go|all right|alright|okay|ok|yeah|yes|so|well|man|look|listen|oh|wow|damn)$"
        ],
        "lead_trim_words": ["so", "well"],
        "pad_start_s": 0.08,
        "pad_end_s": 0.15,
        "neighbor_gap_s": 0.02,
    }

    if m.get("parts"):
        segs = RS.segments_from_parts(idx, words, m["parts"], default_cr)
    else:
        i, j = idx.span(m["u_start"], m["u_end"])
        segs = RS.segments_from_units(idx, words, i, j, default_cr)

    # Timeline dummy para preflight.build_script (usa os segmentos já resolvidos)
    class _TL:
        def __init__(self, segs):
            self.segments = segs
        def to_final(self, t):
            return t

    tl = _TL(segs)
    
    # Tenta obter speaker_track para as unidades do momento
    cameras_spec = {"cameras": []}
    if ctx_c:
        try:
            from factories.agents.swarm.agentes import speakers
            # Amostra unidades do momento
            uids = speakers.sample_uids(idx, m["u_start"], m["u_end"], n=20)
            # Obtém track do cache (sem c/episode - só lê cache)
            track = speakers.speaker_track(None, idx, "", uids)
            if track:
                # Converte track para formato de câmeras esperado por speaker_at
                # speaker_at espera [(a, b, speaker), ...] em segundos de origem
                cams_list = []
                for uid, spk in track.items():
                    if spk not in ("?", "WIDE", "AD"):
                        un = idx.units[idx.pos[uid]]
                        cams_list.append([un.start, un.end, spk])
                if cams_list:
                    cameras_spec = {"cameras": cams_list}
        except Exception:
            pass
    
    return preflight.build_script(cameras_spec, words, tl)


def _get_moment_referents(moment: dict, clusters: list[dict], stories: list[dict], idx) -> list[str]:
    """Obtém os referents (person_ids) do momento a partir das stories do episode_map.
    
    Usa as u_start/u_end do momento FINAL (após ajustes de fit/critic) para achar
    a story correspondente no episode_map, que é a fonte da verdade para referents.
    Os clusters do moment_finder usam uids originais (antes dos ajustes) e podem
    não corresponder ao momento final.
    """
    u_start, u_end = moment.get("u_start"), moment.get("u_end")
    if u_start is None or u_end is None:
        return []
    
    # Converte uids para posições numéricas
    try:
        m_start_pos = idx.pos[u_start]
        m_end_pos = idx.pos[u_end]
    except (KeyError, AttributeError):
        return []
    
    # PRIMEIRO: tenta achar a story correspondente no episode_map (fonte da verdade)
    # A story é definida por u_start/u_end e tem referents explícitos
    best_story = None
    best_overlap = 0
    
    for story in stories:
        s_start, s_end = story.get("u_start"), story.get("u_end")
        if s_start is None or s_end is None:
            continue
        try:
            s_start_pos = idx.pos[s_start]
            s_end_pos = idx.pos[s_end]
        except (KeyError, AttributeError):
            continue
        
        overlap_start = max(m_start_pos, s_start_pos)
        overlap_end = min(m_end_pos, s_end_pos)
        overlap = max(0, overlap_end - overlap_start + 1)
        
        if overlap > best_overlap:
            best_overlap = overlap
            best_story = story
    
    if best_story is not None and best_overlap > 0:
        # Extrai person_ids dos referents desta story
        referents = []
        for r in best_story.get("referents") or []:
            pid = r.get("refers_to")
            if pid:
                referents.append(str(pid))
        return list(set(referents))
    
    # FALLBACK: se não achou story, tenta clusters do moment_finder
    # (pode acontecer se o momento não sobrepõe nenhuma story definida)
    best_cluster = None
    best_overlap = 0
    
    for cluster in clusters:
        m = cluster.get("moment", {})
        c_start, c_end = m.get("u_start"), m.get("u_end")
        if c_start is None or c_end is None:
            continue
        try:
            c_start_pos = idx.pos[c_start]
            c_end_pos = idx.pos[c_end]
        except (KeyError, AttributeError):
            continue
        
        overlap_start = max(m_start_pos, c_start_pos)
        overlap_end = min(m_end_pos, c_end_pos)
        overlap = max(0, overlap_end - overlap_start + 1)
        
        if overlap > best_overlap:
            best_overlap = overlap
            best_cluster = cluster
    
    if best_cluster is not None and best_overlap > 0:
        return best_cluster.get("referents", [])
    
    return []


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
    
    # Pega clusters do candidate_pool (ou moment_finder legado) para mapear referents
    mf = ctx.inputs.get("pool") or ctx.inputs.get("candidate_pool") or ctx.inputs.get("moment_finder") or {}
    clusters = mf.get("clusters") or []
    
    # Constrói registry combinado (assets + episode_map referents + people com speaker)
    mp = ctx.inputs.get("episode_map") or {}
    people_list = mp.get("people") or []
    registry = _build_registry(stories, people_list, idx, words, cands[0]["moment"] if cands else None)

    # Carrega marcas bloqueadas da campanha
    brands = compliance.load_brands(campaign=ctx.c)

    out = []
    for c in cands:
        m = c["moment"]
        script = _build_script(idx, m, words, ctx.c, ctx.episode)

        # Obtém referents do momento (person_ids do episode_map)
        moment_referents = _get_moment_referents(m, clusters, stories, idx)

        # 1. preflight.findings no roteiro tocado - AGORA COM moment_referents
        overlay = m.get("overlay") or []
        pf_findings = preflight.findings(script, overlay, registry, policy=None, moment_referents=moment_referents)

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

        # 3. Validar phases obrigatório para cortes estendidos (≥4 trechos e ≥40s)
        # Mesmo check do preflight.narrative_findings
        if m.get("parts"):
            from core.contracts import part_indices, parts_duration
            segs_count = len(m["parts"])
            dur = parts_duration(idx, m["parts"])
            if segs_count >= 4 and dur >= 40.0:
                preflight_results.append({
                    "code": "fases_obrigatorias",
                    "level": "ERRO",
                    "t": 0.0,
                    "msg": f"corte estendido ({segs_count} trechos, {dur:.0f}s) sem 'phases': declare hook/setup/tension/[twist]/payoff em segundos do clipe final"
                })

        # 4. compliance.text_findings nos campos de tela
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

        # 5. Combina e categoriza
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