"""Configuração por campanha (`<campanha>/campanha.json`): o que muda de uma campanha para outra sem tocar no código.

  hashtags_base     hashtags fixas do post (sem '#'); [] = nenhuma. Padrão SEM arquivo: [] (nunca assumir a de outra campanha)
  marcas_bloqueadas marcas EXTRAS proibidas na tela, somadas a docs/estilo/marcas_bloqueadas.json (global do projeto)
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
"""
from __future__ import annotations

from core.atomicio import read_json

DEFAULTS = {"hashtags_base": [], "marcas_bloqueadas": [], "injetar_regras": False, "perfil": "", "episodio_url": "", "seo_foco": [],
            "t_min": None, "imagem_negativa_criterio": "", "speaker_aliases": {}, "exige_apresentador": False, "apresentador": "", "apresentador_min_share": 0.2,
            "peso_60s": None, "swarm": {}, "marca_dagua": "arquivo", "checklist": [], "falantes": [], "fontes": {}}


def load(c) -> dict:
    """Compat: dict para o swarm. Os campos novos vêm do `PolicyProvider`, fonte única."""
    from core.policy import FilePolicy

    f = c.root / "campanha.json"
    cfg = {**DEFAULTS, **(read_json(f) if f.exists() else {})}
    p = FilePolicy().load(c)
    cfg.update({"marca_dagua": p.marca_dagua, "checklist": list(p.checklist),
                "falantes": list(p.falantes), "fontes": dict(p.fontes)})
    return cfg


def regras_text(c) -> str:
    """REGRAS.md da campanha, se `injetar_regras`; '' caso contrário."""
    from core.policy import FilePolicy

    return FilePolicy().load(c).regras_text if load(c)["injetar_regras"] else ""


def _merge(a: dict, b: dict) -> dict:
    out = dict(a)
    for k, v in b.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def swarm_params(c, base: dict) -> dict:
    """params do swarm.json + o que a CAMPANHA sobrescreve (t_min, speaker_aliases, peso_60s -> retention.dur_weight, bloco `swarm`). Cada campanha é independente."""
    cfg = load(c)
    over: dict = dict(cfg.get("swarm") or {})
    if cfg.get("t_min") is not None:
        over["t_min"] = float(cfg["t_min"])
    if cfg.get("speaker_aliases"):
        over["speaker_aliases"] = dict(cfg["speaker_aliases"])
    over["_campanha"] = {k: cfg[k] for k in ("perfil", "imagem_negativa_criterio", "exige_apresentador", "apresentador", "apresentador_min_share")}      # entra no fingerprint das fases
    over.setdefault("retention", {})
    over["retention"] = {**over["retention"], "dur_weight": float(cfg["peso_60s"] or 0.0)}
    return _merge(base, over)
