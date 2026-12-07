"""Configuração por campanha (`<campanha>/campanha.json`): o que muda de uma campanha para outra sem tocar no código.

  hashtags_base     hashtags fixas do post (sem '#'); [] = nenhuma. Padrão SEM arquivo: [] (nunca assumir a de outra campanha)
  marcas_bloqueadas marcas EXTRAS proibidas na tela, somadas a docs/planejamento/03_estilo/marcas_bloqueadas.json (global do projeto)
  injetar_regras    true: o REGRAS.md da campanha entra no INÍCIO de toda chamada do swarm (manda sobre exemplos de outro tema nos prompts)
  perfil            texto curto: que canal/show é (para os prompts não presumirem boxe/podcast específico)
  episodio_url      URL do episódio completo: única URL permitida na descrição do YouTube (creator v2); "" = nenhuma URL
  seo_foco          lista curta de tópicos/palavras-base de busca da campanha (entra no contexto do creator v2 e na evidência das keywords)
  t_min             segundo do episódio abaixo do qual o swarm não escolhe nada (0 = episódio inteiro); POR campanha (o Briggs usa 434: região de exemplos)
  imagem_negativa_criterio  o que conta como imagem negativa NESTA campanha (entra nos prompts v3 como {CRITERIO_IMAGEM_NEGATIVA}); risco é ALERTA, não veto
  speaker_aliases   {fragmento do nome do narrador (minúsculo): rótulo da câmera em cameras.json (speaker)}, p.ex. {"caleb": "CALEB"}
  exige_apresentador / apresentador / apresentador_min_share
                    true: o pré-portão do swarm descarta clipe em que o apresentador (rótulo de câmera em maiúsculas, p.ex. "CALEB") aparece falando em < min_share
                    (padrão 0,2) das unidades tocadas com falante conhecido (campanha "Caleb em quadro")
  peso_60s          peso (em votos) do bônus de duração perto de 60 s no ranking do swarm; ausente/0 = NEUTRO (padrão)
  swarm             sobrescritas de params do swarm.json (p.ex. {"fit": {"stretch": false}}), mescladas em profundidade
  sinais            motor de áudio (gritos/reações): {"ativado": true, "peso_reacao", "gs_db", "rc_db", ...}. FALSO por padrão
                    (só a campanha que opta muda o `find`); streams ligam, podcast fica no texto. Ver factories/moments/signals.py
"""
from __future__ import annotations

from core.atomicio import read_json

DEFAULTS = {"hashtags_base": [], "marcas_bloqueadas": [], "injetar_regras": False, "perfil": "", "episodio_url": "", "seo_foco": [],
            "t_min": None, "imagem_negativa_criterio": "", "speaker_aliases": {}, "exige_apresentador": False, "apresentador": "", "apresentador_min_share": 0.2,
            "peso_60s": None, "swarm": {}, "marca_dagua": "arquivo", "checklist": [], "falantes": [], "fontes": {}, "fontes_offset_s": {}, "sinais": {}}


def load(c) -> dict:
    """Compat: dict para o swarm, com fonte única `Campaign.config` + `FilePolicy`/`CampaignPolicy`.

    Não lê `c.root/campanha.json` direto: `Campaign.config` decide `.clippia/` ou legado.
    Todos os campos conhecidos da `CampaignPolicy` são mesclados, não só o subconjunto
    histórico do swarm.
    """
    from core.policy import CampaignPolicy, FilePolicy

    cfg_p = c.config("campanha.json")
    raw_cfg = read_json(cfg_p) if cfg_p.exists() else {}
    cfg = {**DEFAULTS, **raw_cfg}
    policy = FilePolicy().load(c)
    policy_cfg = _policy_as_dict(policy)
    cfg.update(policy_cfg)
    # `t_min` ausente não vira 434 nem inventa campanha; `resolve_t_min` resolve explicit vs policy.
    cfg["t_min"] = policy.t_min
    return cfg


def _policy_as_dict(policy: CampaignPolicy) -> dict:
    """Converte `CampaignPolicy` para o formato compat do swarm sem perder campos."""
    return {
        "name": policy.name,
        "t_min": float(policy.t_min),
        "hashtags_base": list(policy.hashtags_base),
        "marcas_bloqueadas": list(policy.marcas_bloqueadas),
        "regras_text": policy.regras_text,
        "exclusoes": [[a, b] for a, b in policy.exclusoes],
        "marca_dagua": policy.marca_dagua,
        "checklist": list(policy.checklist),
        "falantes": list(policy.falantes),
        "fontes": dict(policy.fontes),
        "fontes_offset_s": dict(policy.fontes_offset_s),
        "fontes_sha1": list(policy.fontes_sha1),
    }


def regras_text(c) -> str:
    """REGRAS.md da campanha, se `injetar_regras`; '' caso contrário."""
    from core.policy import FilePolicy

    return FilePolicy().load(c).regras_text if load(c)["injetar_regras"] else ""


def _merge(a: dict, b: dict) -> dict:
    out = dict(a)
    for k, v in b.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def swarm_params(c, base: dict, t_min: float | None = None) -> dict:
    """params do swarm.json + o que a CAMPANHA sobrescreve (t_min, speaker_aliases, peso_60s -> retention.dur_weight, bloco `swarm`). Cada campanha é independente."""
    cfg = load(c)
    over: dict = dict(cfg.get("swarm") or {})
    if t_min is not None:
        over["t_min"] = float(t_min)
    elif cfg.get("t_min") is not None:
        over["t_min"] = float(cfg["t_min"])
    if cfg.get("speaker_aliases"):
        over["speaker_aliases"] = dict(cfg["speaker_aliases"])
    over["_campanha"] = {k: cfg[k] for k in ("perfil", "imagem_negativa_criterio", "exige_apresentador", "apresentador", "apresentador_min_share")}      # entra no fingerprint das fases
    over.setdefault("retention", {})
    over["retention"] = {**over["retention"], "dur_weight": float(cfg["peso_60s"] or 0.0)}
    return _merge(base, over)
