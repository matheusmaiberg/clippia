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
  dur_min / dur_max / dur_alvo
                    BANDA DE DURAÇÃO da campanha (segundos): mínimo, máximo e o ALVO (o pico da preferência).
                    Ausentes = contrato global (25, 60, alvo 60). `dur_alvo` ausente = `dur_max`.
                    Inválido (min >= max, alvo fora da faixa, valor não numérico) = ERRO CLARO na leitura
                    (`banda_dur`): nunca um valor silencioso. Ver `banda_dur`.
  swarm             sobrescritas de params do swarm.json (p.ex. {"fit": {"stretch": false}}), mescladas em profundidade
  sinais            motor de áudio (gritos/reações): {"ativado": true, "usar_no_pool", "perfil", "peso_reacao", "gs_db", "rc_db", ...}.
                    FALSO por padrão (só a campanha que opta muda o `find`); `usar_no_pool` (default false) só ativa desempate leve
                    no pool. `perfil` aplica preset conservador (podcast/stream/shorts). Ver factories/moments/signals.py
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from core.atomicio import read_json

if TYPE_CHECKING:
    from core.policy import CampaignPolicy

DEFAULTS = {"hashtags_base": [], "marcas_bloqueadas": [], "injetar_regras": False, "perfil": "", "episodio_url": "", "seo_foco": [],
            "t_min": None, "imagem_negativa_criterio": "", "speaker_aliases": {}, "exige_apresentador": False, "apresentador": "", "apresentador_min_share": 0.2,
            "peso_60s": None, "swarm": {}, "marca_dagua": "arquivo", "handles": [], "checklist": [], "falantes": [], "fontes": {}, "fontes_offset_s": {}, "sinais": {},
            "defaults": {}}


def load(c) -> dict:
    """Compat: dict para o swarm, composição explícita sobre a fonte canônica.

    Uma leitura só de `campanha.json`: o dict cru alimenta as chaves só-do-swarm
    (perfil, swarm, dur_*, sinais...) e é passado à `FilePolicy`, que normaliza
    os campos da `CampaignPolicy` por cima (`t_min` ausente vira 0.0 da policy,
    nunca 434; `resolve_t_min` resolve explícito vs policy). Não lê
    `c.root/campanha.json` direto: `Campaign.config` decide `.clippia/` ou legado.
    """
    from core.policy import CampaignPolicy, FilePolicy

    cfg_p = c.config("campanha.json")
    raw_cfg = read_json(cfg_p) if cfg_p.exists() else {}
    cfg = {**DEFAULTS, **raw_cfg}
    policy = FilePolicy().load(c, cfg=raw_cfg)
    cfg.update(_policy_as_dict(policy))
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
        "handles": list(policy.handles),
        "checklist": list(policy.checklist),
        "falantes": list(policy.falantes),
        "fontes": dict(policy.fontes),
        "fontes_offset_s": dict(policy.fontes_offset_s),
        "fontes_sha1": list(policy.fontes_sha1),
        "defaults": dict(policy.defaults),
    }


def regras_text(c) -> str:
    """REGRAS.md da campanha, se `injetar_regras`; '' caso contrário.

    Uma composição só: texto e flag vêm do mesmo `load(c)` (antes eram duas
    leituras da policy, que podiam divergir entre si).
    """
    cfg = load(c)
    return cfg["regras_text"] if cfg["injetar_regras"] else ""


def _merge(a: dict, b: dict) -> dict:
    out = dict(a)
    for k, v in b.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


# ------------------------------------------------------------------------------------------------ banda de duração
def banda_dur(c) -> tuple[float, float, float]:
    """BANDA DE DURAÇÃO da campanha: (min, max, alvo) em segundos. FONTE ÚNICA (RF23).

    Sem config (sem `dur_min`/`dur_max`/`dur_alvo`) → contrato global (25, 60, 60).
    Com config → o que a campanha pediu; `dur_alvo` ausente = `dur_max`.
    Valor inválido (min >= max, alvo fora de [min, max], não numérico) = SystemExit com mensagem clara.

    A validação mora AQUI, e não em `load`, para `load` continuar sendo uma LEITURA CRUA da config
    (quem chama decide o que fazer com a banda; o código NUNCA grava a config — ela é do usuário).
    """
    return _banda_de(load(c))


def banda_configurada(c) -> bool:
    """True se a campanha DECLARA a banda de duração (alguma das três chaves). Serve para quem tem
    um fallback próprio (ex.: a mineração por frase) saber se deve usar a banda da campanha."""
    cfg = load(c) or {}
    return any(cfg.get(k) is not None for k in ("dur_min", "dur_max", "dur_alvo"))


def _banda_de(cfg: dict) -> tuple[float, float, float]:
    """Banda a partir de um dict de config já lido (sem I/O)."""
    from core.contracts import DUR_MAX, DUR_MIN

    raw_min = (cfg or {}).get("dur_min")
    raw_max = (cfg or {}).get("dur_max")
    raw_alvo = (cfg or {}).get("dur_alvo")
    if raw_min is None and raw_max is None and raw_alvo is None:
        return (DUR_MIN, DUR_MAX, DUR_MAX)
    lo = _segundos("dur_min", raw_min, DUR_MIN)
    hi = _segundos("dur_max", raw_max, DUR_MAX)
    alvo = _segundos("dur_alvo", raw_alvo, hi)
    if lo >= hi:
        raise SystemExit(f"config inválida da campanha: dur_min ({lo:g}) tem de ser MENOR que dur_max ({hi:g})")
    if not (lo <= alvo <= hi):
        raise SystemExit(f"config inválida da campanha: dur_alvo ({alvo:g}) fora de [{lo:g}, {hi:g}]")
    return (lo, hi, alvo)


def _segundos(nome: str, valor, padrao: float) -> float:
    """Segundos da config: ausente = padrão; não numérico = erro claro (nunca valor silencioso)."""
    if valor is None:
        return float(padrao)
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise SystemExit(f"config inválida da campanha: {nome} tem de ser um número de segundos (veio {valor!r})")
    return float(valor)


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
