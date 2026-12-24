"""Dimensionamento central do swarm (PRD swarm-simplificacao rev. 6): quantos momentos/fichas/janelas/lotes cada prompt recebe, SEM mexer em código.
Fonte: `params.dimensionamento` do `swarm.json` (defaults), sobrescrito pelo bloco `swarm.dimensionamento` do `campanha.json` e por `swarm run --set chave=valor` (ex.: `--set lote_nota=5 --set max_tokens.episode_fichas=1800`).
`resolve` valida tudo ANTES da rede (erro claro: `SystemExit`) e devolve o dict completo que o runner grava em `run.json` e no fingerprint das fases (mudou = a fase roda de novo).
`estimate` (zero rede) conta chamadas e tokens (~4 caracteres por token) por fase para a configuração atual: é o que `swarm run --estimar` imprime, para dimensionar o `--session-limit`.
`max_momentos_prompt` é o teto GLOBAL de momentos por prompt: o excedente vai em lotes extras (nota) ou vira pedido menor (fichas); nada é cortado nem descartado.
"""
from __future__ import annotations

import math

DEFAULTS: dict = {
    "capitulos_min": 6, "capitulos_max": 14,      # mapa (estágio 1): quantos capítulos pedir
    "fichas_min": 2, "fichas_max": 4,             # fichas por janela (estágio 2)
    "janela_min_s": 240, "janela_max_s": 360,     # tamanho da janela de fichas (capítulos curtos agrupados; maior é partido)
    "sobreposicao_s": 30,                         # texto extra de cada lado da janela
    "lote_nota": 10,                              # momentos por chamada da nota
    "concorrencia": 3,                            # chamadas em paralelo (fichas, lacunas, nota)
    "max_momentos_prompt": 10,                    # teto global de momentos injetados num prompt
    "max_tokens": {},                             # {capacidade: teto de saída}; vazio = o do routing.json
    "medidas": ["loop"],                          # computo interno da nota (só código, 0 requisição; sem fase própria): quais medidas rodar; [] = nenhuma (nota/moments.md saem como sem as medidas)
    "loop_abre_max_s": 5.0,                       # HIPÓTESE: tensão abre em até 5 s
    "loop_vao_min_s": 8.0,                        # HIPÓTESE: vão entre abrir e fechar com pelo menos 8 s ...
    "loop_vao_max_s": 40.0,                       # ... e no máximo 40 s (a calibrar com retenção real)
}
FLOAT_RANGES: dict[str, tuple[float, float]] = {"loop_abre_max_s": (0.5, 30.0), "loop_vao_min_s": (1.0, 120.0), "loop_vao_max_s": (2.0, 300.0)}
RANGES: dict[str, tuple[int, int]] = {
    "capitulos_min": (1, 40), "capitulos_max": (1, 60), "fichas_min": (0, 20), "fichas_max": (1, 30),
    "janela_min_s": (30, 1800), "janela_max_s": (60, 3600), "sobreposicao_s": (0, 300),
    "lote_nota": (1, 50), "concorrencia": (1, 8), "max_momentos_prompt": (1, 50),
}
CAPACIDADES_MAX_TOKENS = ("episode_map", "episode_fichas", "moments_window", "critic_cold_viewer")
MAX_TOKENS_RANGE = (200, 64000)

# constantes da ESTIMATIVA (heurísticas medidas no replay do Benavidez; só dimensionam o orçamento, não decidem nada)
BRIEF_TOK = 700            # mapa (pessoas, tom, capítulos) injetado em cada chamada de fichas/nota
FICHA_OUT_TOK = 260        # saída por ficha
MAPA_OUT_TOK = 1200
MOMENTO_IN_TOK = 420       # um momento (roteiro + metadados) no prompt da nota
MOMENTO_OUT_TOK = 90
LACUNA_OUT_TOK = 700
FRACAO_LACUNAS = 0.1       # capítulos sem momento depois das fichas (replay: 2 de 20)
FRACAO_FUSAO = 0.56        # momentos que sobram depois da fusão (replay: 23 de 41)
MARGEM = 1.15              # a estimativa erra para CIMA (orçamento: melhor sobrar do que abortar)


def _int(chave: str, v) -> int:
    try:
        if isinstance(v, bool) or (isinstance(v, float) and v != int(v)):
            raise ValueError
        return int(str(v).strip()) if isinstance(v, str) else int(v)
    except (ValueError, TypeError):
        raise SystemExit(f"dimensionamento: {chave} precisa ser inteiro (recebi {v!r})")


def _num(chave: str, v) -> float:
    try:
        if isinstance(v, bool):
            raise ValueError
        return float(str(v).strip().replace(",", ".")) if isinstance(v, str) else float(v)
    except (ValueError, TypeError):
        raise SystemExit(f"dimensionamento: {chave} precisa ser número (recebi {v!r})")


def _medidas(v) -> list[str]:
    """`["loop"]`, `"loop,x"` ou `"nenhuma"` (--set medidas=nenhuma) -> lista validada contra o registro (`agentes/medidas`)."""
    from .agentes import medidas as reg
    if isinstance(v, str):
        v = [] if v.strip().lower() in ("nenhuma", "nenhum", "-", "[]") else [x.strip() for x in v.split(",") if x.strip()]
    if not isinstance(v, (list, tuple)):
        raise SystemExit("dimensionamento: medidas precisa ser lista de nomes (ex.: [\"loop\"]) ou 'nenhuma'")
    ruins = [x for x in v if x not in reg.REGISTRO]
    if ruins:
        raise SystemExit(f"dimensionamento: medida desconhecida {ruins}; válidas: {', '.join(reg.REGISTRO)}")
    return list(dict.fromkeys(v))


def parse_set(itens: list[str] | tuple | None) -> dict[str, str]:
    """`['lote_nota=5', 'max_tokens.episode_fichas=1800']` -> {chave: valor-texto}. Sem `=` ou chave vazia = erro claro."""
    out: dict[str, str] = {}
    for it in itens or []:
        if "=" not in str(it):
            raise SystemExit(f"--set {it!r}: use chave=valor (ex.: --set lote_nota=5)")
        k, v = str(it).split("=", 1)
        k = k.strip()
        if not k or not v.strip():
            raise SystemExit(f"--set {it!r}: chave e valor não podem ser vazios")
        out[k] = v.strip()
    return out


def resolve(raw: dict | None = None, set_: dict | None = None) -> dict:
    """Defaults + `raw` (swarm.json/campanha) + `set_` (--set) -> dict COMPLETO e validado. Idempotente (resolver o resultado dá o mesmo)."""
    dim = {k: (dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v) for k, v in DEFAULTS.items()}
    for k, v in (raw or {}).items():
        if k not in DEFAULTS:
            raise SystemExit(f"dimensionamento: chave desconhecida {k!r}; válidas: {', '.join(sorted(DEFAULTS))}")
        dim[k] = dict(v) if k == "max_tokens" else (list(v) if isinstance(v, (list, tuple)) else v)
    if not isinstance(dim["max_tokens"], dict):
        raise SystemExit("dimensionamento: max_tokens precisa ser {capacidade: inteiro}")
    for k, v in (set_ or {}).items():
        if k.startswith("max_tokens."):
            dim["max_tokens"][k.split(".", 1)[1]] = v
        elif k in DEFAULTS and k != "max_tokens":
            dim[k] = v
        else:
            raise SystemExit(f"--set {k!r}: chave desconhecida; válidas: {', '.join(k for k in sorted(DEFAULTS) if k != 'max_tokens')}, max_tokens.<capacidade>")
    for k, (lo, hi) in RANGES.items():
        dim[k] = _int(k, dim[k])
        if not lo <= dim[k] <= hi:
            raise SystemExit(f"dimensionamento: {k}={dim[k]} fora do intervalo {lo}..{hi}")
    for k, (lo, hi) in FLOAT_RANGES.items():
        dim[k] = _num(k, dim[k])
        if not lo <= dim[k] <= hi:
            raise SystemExit(f"dimensionamento: {k}={dim[k]:g} fora do intervalo {lo:g}..{hi:g}")
    if dim["loop_vao_min_s"] > dim["loop_vao_max_s"]:
        raise SystemExit(f"dimensionamento: loop_vao_min_s={dim['loop_vao_min_s']:g} não pode passar de loop_vao_max_s={dim['loop_vao_max_s']:g}")
    dim["medidas"] = _medidas(dim["medidas"])
    for lo_k, hi_k in (("capitulos_min", "capitulos_max"), ("fichas_min", "fichas_max"), ("janela_min_s", "janela_max_s")):
        if dim[lo_k] > dim[hi_k]:
            raise SystemExit(f"dimensionamento: {lo_k}={dim[lo_k]} não pode passar de {hi_k}={dim[hi_k]}")
    mt = {}
    for cap, v in dim["max_tokens"].items():
        if cap not in CAPACIDADES_MAX_TOKENS:
            raise SystemExit(f"dimensionamento: max_tokens.{cap}: capacidade desconhecida; válidas: {', '.join(CAPACIDADES_MAX_TOKENS)}")
        n = _int(f"max_tokens.{cap}", v)
        if not MAX_TOKENS_RANGE[0] <= n <= MAX_TOKENS_RANGE[1]:
            raise SystemExit(f"dimensionamento: max_tokens.{cap}={n} fora do intervalo {MAX_TOKENS_RANGE[0]}..{MAX_TOKENS_RANGE[1]}")
        mt[cap] = n
    dim["max_tokens"] = mt
    return dim


def of(params: dict | None) -> dict:
    """Dimensionamento efetivo dos params de uma fase (sem ele nos params = defaults)."""
    return resolve((params or {}).get("dimensionamento"))


def lote_nota(dim: dict) -> int:
    """Momentos por chamada da nota: `lote_nota`, limitado pelo teto global (o excedente vira lote extra)."""
    return min(dim["lote_nota"], dim["max_momentos_prompt"])


def fichas_faixa(dim: dict) -> tuple[int, int]:
    """(min, max) de fichas pedidas por janela, com o max limitado pelo teto global."""
    mx = min(dim["fichas_max"], dim["max_momentos_prompt"])
    return min(dim["fichas_min"], mx), mx


def max_tokens(dim: dict, capability: str, routing: dict | None = None) -> int | None:
    """Teto de saída efetivo: `--set max_tokens.<cap>` > routing.json."""
    if capability in dim["max_tokens"]:
        return dim["max_tokens"][capability]
    cap = ((routing or {}).get("capabilities") or {}).get(capability) or {}
    return cap.get("max_tokens")


# ------------------------------------------------------------------------------------------------ estimativa (zero rede)
def _tok(s: str) -> int:
    return max(1, len(s) // 4)


def estimate(c, idx, episode: str, graph: dict, routing: dict, t_min: float | None = None, set_: dict | None = None) -> dict:
    """Chamadas e tokens (entrada/saída) por fase para a configuração atual, SEM rede. As janelas das fichas vêm dos capítulos sem LLM (YouTube -> mapa antigo -> 120 s):
    no run real vêm do mapa do estágio 1, então o número pode variar. Lacunas e nota dependem do que as fases anteriores listarem (frações medidas no replay).
    BANDA: a janela da CAMPANHA (`campaign_cfg.banda_dur`, fonte única) entra na conta do prompt de sistema: com banda configurada, o prompt é o RENDERIZADO
    (DUR_MIN/DUR_MAX/DUR_RULE com os números da campanha); sem banda, o texto cru de sempre — a estimativa não muda (RF26/D19)."""
    from core import campaign_cfg, prompt_store
    from . import runner
    from .agentes import episode_map as em, evidence, pool
    from .agentes.common import IMG_NEG_PADRAO, Ctx
    phase = graph["phases"][0]
    params = runner._params(graph, phase, c, t_min, set_)
    dim = params["dimensionamento"]
    tm = float(params.get("t_min", 0.0))
    ctx = Ctx(c, idx, "", episode, None, {}, routing, params)
    cfg = campaign_cfg.load(c)
    b_min, b_max, b_alvo = campaign_cfg.banda_dur(c)       # a banda da campanha (fonte única; nomes à parte: o laço abaixo usa `lo`/`hi`)
    com_banda = campaign_cfg.banda_configurada(c)            # a campanha DECLARA uma janela?
    base = {"PERFIL": cfg["perfil"] or "(a campanha não descreve o canal)", "CRITERIO_IMAGEM_NEGATIVA": cfg["imagem_negativa_criterio"] or IMG_NEG_PADRAO, "T_MIN": f"{tm:g}"}
    fases: list[dict] = []

    def sys_tok(prompt_id: str) -> int:
        """Tokens do prompt de sistema. Com banda da campanha: o prompt RENDERIZADO (a janela da campanha
        entra na conta). Sem banda: o texto cru de sempre (a estimativa fica byte a byte igual à de hoje)."""
        p = prompt_store.load(prompt_id)
        return _tok(p.render(c=c) if com_banda else p.text)

    def fase(nome, cap, chamadas, entrada, saida_est, obs=""):
        mx = max_tokens(dim, cap, routing)
        fases.append({"fase": nome, "capacidade": cap, "chamadas": chamadas, "entrada_tok_por_chamada": int(entrada),
                      "saida_tok_por_chamada_est": int(min(saida_est, mx or saida_est)), "saida_tok_max": mx, "obs": obs})

    # estágio 1: mapa
    sys_m = prompt_store.load("episode_map").render(c=c, **base, **em.map_vars(dim))
    fase("episode_map/mapa", "episode_map", 1, _tok(sys_m) + _tok(em.mapa_user(ctx)), MAPA_OUT_TOK)
    # estágio 2: fichas (janelas dos capítulos sem LLM)
    wins = em.plan_windows(em._hint_chapters(ctx), idx.units[-1].end if len(idx) else None, dim)
    fmin, fmax = fichas_faixa(dim)
    sys_f = prompt_store.load("fichas").render(c=c, **base, **em.fichas_vars(dim, 0, 0))
    excl = em.blocked_ranges(ctx)
    n_fichas = 0.0
    ent = []
    for w in wins:
        lo, hi = max(0.0, w["a"] - dim["sobreposicao_s"]), w["b"] + dim["sobreposicao_s"]
        texto = evidence.annotated_units(c, idx, tm, excl, episode, t_from=lo, t_to=hi)
        if texto.strip():
            ent.append(_tok(sys_f) + BRIEF_TOK + _tok(texto) + 60)
            n_fichas += (fmin + fmax) / 2
    n_jan = len(ent)
    fase("episode_map/fichas", "episode_fichas", n_jan, sum(ent) / max(n_jan, 1), (fmin + fmax) / 2 * FICHA_OUT_TOK + 80, f"{n_jan} janelas (estimadas dos capítulos sem LLM), ~{n_fichas:.0f} fichas")
    # pool: lacunas (capítulos sem momento) + nota
    chs = pool.chapters_of(ctx)
    n_lac = round(FRACAO_LACUNAS * len(chs))
    total_txt = _tok(pool._units_text(idx, 0.0, idx.units[-1].end, tm)) if len(idx) else 0
    sys_l = sys_tok("moment_finder")
    fase("pool/lacunas", "moments_window", n_lac, sys_l + BRIEF_TOK + total_txt / max(len(chs), 1), LACUNA_OUT_TOK, f"~{FRACAO_LACUNAS:.0%} dos {len(chs)} capítulos ficam sem momento (0 a {len(chs)})")
    k_heur = max(1, math.ceil(pool._speech_minutes(idx, tm)))
    n_mom = math.ceil(FRACAO_FUSAO * (n_fichas + k_heur) * MARGEM)
    lote = lote_nota(dim)
    n_nota = math.ceil(n_mom / lote) if n_mom else 0
    sys_n = sys_tok("nota")
    fase("nota", "critic_cold_viewer", n_nota, sys_n + BRIEF_TOK + lote * MOMENTO_IN_TOK, lote * MOMENTO_OUT_TOK + 100, f"~{n_mom} momentos em lotes de {lote}")
    chamadas = sum(f["chamadas"] for f in fases)
    ent_tot = sum(f["chamadas"] * f["entrada_tok_por_chamada"] for f in fases)
    sai_tot = sum(f["chamadas"] * f["saida_tok_por_chamada_est"] for f in fases)
    est = {"schema": "swarm_estimativa/1", "dimensionamento": dim, "fases": fases,
           "total": {"chamadas": chamadas, "entrada_tok": int(ent_tot), "saida_tok_est": int(sai_tot), "session_limit_minimo": math.ceil(chamadas * 1.5) + 2,
                     "obs": "tokens ~4 caracteres cada; saída é estimativa (o teto é saida_tok_max); session-limit = 1,5x chamadas + 2 (reparos de JSON e escalada de max_tokens gastam requisições extras)"}}
    if com_banda:
        # a campanha DECLARA a janela: a estimativa mostra qual foi usada (sem config, o documento é o de sempre, byte a byte)
        est["banda"] = {"min": b_min, "max": b_max, "alvo": b_alvo}
    return est


def report(est: dict) -> str:
    """Texto do `swarm run --estimar`."""
    L = ["Estimativa do swarm (zero rede) para a configuração atual:", "  dimensionamento: " + ", ".join(f"{k}={v}" for k, v in est["dimensionamento"].items() if k != "max_tokens")
         + (" | max_tokens: " + ", ".join(f"{k}={v}" for k, v in est["dimensionamento"]["max_tokens"].items()) if est["dimensionamento"]["max_tokens"] else ""), ""]
    b = est.get("banda")
    if b:
        L.append(f"  banda de duração: {b['min']:g}–{b['max']:g} s (alvo {b['alvo']:g} s)")
        L.append("")
    L.append(f"  {'fase':20} {'chamadas':>8} {'entrada/chamada':>16} {'saída est./teto':>16}")
    for f in est["fases"]:
        L.append(f"  {f['fase']:20} {f['chamadas']:>8} {f['entrada_tok_por_chamada']:>16} {str(f['saida_tok_por_chamada_est']) + '/' + str(f['saida_tok_max']):>16}   {f['obs']}")
    t = est["total"]
    L += ["", f"  TOTAL: {t['chamadas']} chamadas | entrada ~{t['entrada_tok']} tok | saída ~{t['saida_tok_est']} tok | --session-limit mínimo recomendado: {t['session_limit_minimo']}", f"  ({t['obs']})"]
    return "\n".join(L)
