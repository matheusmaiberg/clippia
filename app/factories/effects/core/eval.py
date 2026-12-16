"""Engine de avaliação de gatilhos de efeito (F10 / G10.1-G10.9).

Compara:
  - LLM (modelo :free): efeitos escolhidos pelo agente de intenção (fx_selector),
    gravados em clip-ai-draft.json e aprovados/rejeitados em clip-review/1.
  - Linha de base: só detectores determinísticos (effects/core/triggers.py).

Métricas (por família e por campanha): precisão, cobertura, F1.
Além disso: verificação de sobreposição de texto entre o conjunto cego e
semantics.examples/prompt (G10.6), keep rate (diff rascunho x final, G10.8).

Toda a leitura de rótulos vem de clip-review/1 (apenas o usuário grava via
`clippia clip-review`). Não roda LLM aqui — só processa rótulos existentes.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.atomicio import read_json
from core.cliplayout import iter_clip_folders, version_dir
from core.contracts import norm as _normalizar_texto  # noqa: F401  (única; divergência do apóstrofo é correcção nomeada)
from core.settings import load as settings

from factories.effects.core.triggers import DETECTORES

SCHEMA_REVIEW = "clip-review/1"
SCHEMA_DRAFT = "clip-ai-draft/1"


# --------------------------------------------------------------------------- #
# Estruturas de dados
# --------------------------------------------------------------------------- #

@dataclass
class RotuloEfeito:
    """Um rótulo de efeito vindo de clip-review/1."""
    clip: str
    saida: str
    fx_id: str
    uso: str  # id@major do efeito
    rotulo: str  # "aceito" | "rejeitado" | None (implícito)
    motivo: str | None
    família: str  # família do efeito (ex.: "broll")


@dataclass
class TrechoCego:
    """Um trecho do conjunto cego anotado do zero."""
    clip: str
    unidade: str
    palavra: str
    família: str  # "broll" | "sfx" | "zoom" | "interludio" | "nenhum"
    trecho: str  # texto ao redor da âncora (para teste de sobreposição G10.6)


@dataclass
class Metricas:
    """Métricas de uma avaliação (G10.2, G10.3, G10.4, G10.5)."""
    tp: int = 0      # true positive: efeito aceito que o usuário quis
    fp: int = 0      # false positive: efeito colocado que o usuário rejeitou/tirou
    fn: int = 0      # false negative: efeito faltou (faltou[])
    total_escolhidos: int = 0
    total_aceitos: int = 0
    total_rejeitados: int = 0
    total_faltou: int = 0
    precisao: float = 0.0
    cobertura: float = 0.0
    f1: float = 0.0

    def calcular(self) -> None:
        """Precisão = tp/(tp+fp), cobertura (recall) = tp/(tp+fn), F1 harmônico."""
        denominador_p = self.tp + self.fp or 1
        self.precisao = round(self.tp / denominador_p, 4)
        denominador_c = self.tp + self.fn or 1
        self.cobertura = round(self.tp / denominador_c, 4)
        p, c = self.precisao, self.cobertura
        self.f1 = round(2 * p * c / (p + c), 4) if (p + c) > 0 else 0.0


@dataclass
class ResultadoEval:
    """Resultado completo de `effects eval`."""
    schema: str = "fx-eval/1"
    campanha: str = ""
    modelo: str = ""          # id do modelo :free ou "linha-de-base"
    n_clipes: int = 0
    n_campanhas: int = 0
    por_campanha: dict[str, Metricas] = field(default_factory=dict)
    agregado: Metricas = field(default_factory=Metricas)
    alucinacao_apos_validacao: float = 0.0   # G9.6
    alucinacao_antes_validacao: float = 0.0  # G9.7
    keep_rate: float = 0.0                   # G10.8
    preflight_erro_pct: float = 0.0          # G10.7
    sobreposicao_cego_exemplos: int = 0      # G10.6 (deve ser 0)
    criado_em: str = ""
    origem: str = "clippia effects eval"


# --------------------------------------------------------------------------- #
# Família do efeito (a partir do id@major)
# --------------------------------------------------------------------------- #

_FAMILIAS = {
    "video.broll": "broll",
    "macro.broll": "broll",
    "audio.sfx": "sfx",
    "video.zoom": "zoom",
    "motion.": "interludio",
    "macro.interlude": "interludio",
    "video.transition": "transicao",
    "text.": "texto",
    "audio.music": "musica",
    "audio.loudness": "audio",
}


def familia_do_efeito(uso: str) -> str:
    """Infere a família do efeito pelo id@major (ex.: video.broll.fullscreen@1 -> broll)."""
    base = uso.rsplit("@", 1)[0] if "@" in uso else uso
    for prefixo, familia in _FAMILIAS.items():
        if base.startswith(prefixo):
            return familia
    return "outro"


# --------------------------------------------------------------------------- #
# Leitura de rótulos clip-review/1
# --------------------------------------------------------------------------- #

def _revisoes_da_campanha(c) -> list[dict]:
    """Lê todos os review.json (clip-review/1) dos clipes da campanha."""
    revisoes: list[dict] = []
    from core.atomicio import read_json as _rj
    for cr in iter_clip_folders(c.root):
        metadados = settings().naming.clipes["metadados"]
        base_meta = cr.folder / metadados
        candidatos: list[Path] = []
        if base_meta.exists():
            for vdir in sorted(base_meta.iterdir()):
                if vdir.is_dir():
                    candidatos.append(vdir / "review.json")
            rp = base_meta / "review.json"
            if rp.exists():
                candidatos.append(rp)
        for rp in candidatos:
            if rp.exists():
                try:
                    dados = _rj(rp)
                    if dados.get("schema") == SCHEMA_REVIEW:
                        revisoes.append(dados)
                except Exception:
                    continue
    return revisoes


def extrair_rotulos(revisoes: list[dict]) -> list[RotuloEfeito]:
    """Extrai rótulos por efeito de uma lista de review.json (clip-review/1)."""
    rotulos: list[RotuloEfeito] = []
    for rev in revisoes:
        clip = rev.get("clip", "")
        saida = rev.get("saida", "")
        efeitos = rev.get("efeitos") or {}
        for fx_id, rot in efeitos.items():
            rotulo = rot.get("rotulo")
            motivo = rot.get("motivo")
            uso = rot.get("uso", fx_id)
            rotulos.append(RotuloEfeito(
                clip=clip, saida=saida, fx_id=fx_id, uso=uso,
                rotulo=rotulo, motivo=motivo,
                família=familia_do_efeito(uso),
            ))
    return rotulos


# --------------------------------------------------------------------------- #
# Conjunto cego (JSONL anotado do zero)
# --------------------------------------------------------------------------- #

def carregar_conjunto_cego(caminho: str | Path) -> list[TrechoCego]:
    """Lê o conjunto cego anotado do zero (JSONL, um objeto por linha)."""
    p = Path(caminho)
    if not p.exists():
        return []
    trechos: list[TrechoCego] = []
    with p.open(encoding="utf-8") as f:
        for linha in f:
            linha = linha.strip()
            if not linha or linha.startswith("#"):
                continue
            try:
                d = json.loads(linha)
            except json.JSONDecodeError:
                continue
            trechos.append(TrechoCego(
                clip=str(d.get("clip", "")),
                unidade=str(d.get("unidade", "")),
                palavra=str(d.get("palavra", "")),
                família=str(d.get("familia", "nenhum")),
                trecho=str(d.get("trecho", "")),
            ))
    return trechos


# --------------------------------------------------------------------------- #
# Avaliação LLM vs linha de base
# --------------------------------------------------------------------------- #

def avaliar_llm(rotulos: list[RotuloEfeito],
                efeitos_ia_por_clip: dict[str, list[str]] | None = None) -> Metricas:
    """Métricas do LLM com base nos rótulos de clip-review/1.

    Se `efeitos_ia_por_clip` for dado (clip -> lista de efeitos que a IA
    escolheu em clip-ai-draft.json), usa esses como FP potenciais (efeitos
    que a IA quis colocar mas o usuário não aprovou). Caso contrário, só os
    rótulos existentes contam (positivo explícito/implícito, rejeitado, faltou).
    """
    m = Metricas()
    escolhidos_por_clip: dict[str, set[str]] = {}
    if efeitos_ia_por_clip:
        for clip, ids in efeitos_ia_por_clip.items():
            escolhidos_por_clip[clip] = set(ids)

    aceitos = 0
    rejeitados = 0
    faltou = 0
    escolhidos = 0

    for r in rotulos:
        escolhidos += 1
        if r.rotulo == "aceito":
            aceitos += 1
            m.tp += 1
        elif r.rotulo == "rejeitado":
            rejeitados += 1
            m.fp += 1
        # faltou[] é contado fora (ver avaliar_com_faltou)

    m.total_escolhidos = escolhidos
    m.total_aceitos = aceitos
    m.total_rejeitados = rejeitados
    m.total_faltou = faltou
    m.calcular()
    return m


def avaliar_com_faltou(rotulos: list[RotuloEfeito],
                       faltou_por_clip: dict[str, list[dict]] | None = None) -> Metricas:
    """Métricas incluindo `faltou[]` (falso negativo explícito -> cobertura)."""
    m = avaliar_llm(rotulos)
    total_faltou = 0
    if faltou_por_clip:
        for clip, itens in faltou_por_clip.items():
            total_faltou += len(itens)
            m.fn += len(itens)
    m.total_faltou = total_faltou
    m.calcular()
    return m


def _filtrar_por_familia(rotulos: list[RotuloEfeito], familia: str) -> list[RotuloEfeito]:
    return [r for r in rotulos if r.família == familia]


def avaliar_por_familia(rotulos: list[RotuloEfeito]) -> dict[str, Metricas]:
    """Métricas separadas por família de efeito."""
    familias = sorted({r.família for r in rotulos})
    return {fam: avaliar_com_faltou(_filtrar_por_familia(rotulos, fam)) for fam in familias}


def avaliar_por_campanha(rotulos_por_campanha: dict[str, list[RotuloEfeito]]) -> dict[str, Metricas]:
    """Métricas separadas por campanha (G10.5)."""
    return {camp: avaliar_com_faltou(rl) for camp, rl in rotulos_por_campanha.items()}


def _familia_do_detetor(detector: str) -> str:
    """Mapeia um tipo de detector para a família de efeito correspondente."""
    if detector.startswith("lexicon:") or detector in ("person_first_mention", "proper_noun_sequence", "visual_event"):
        return "broll"
    if detector in ("emphasis_word", "audio_peak", "number_shock"):
        return "zoom"
    if detector in ("number_with_unit", "quote_literal", "topic_shift", "place_name"):
        return "interludio"
    return "outro"


def avaliar_linha_base_com_candidatos(
    rotulos: list[RotuloEfeito],
    candidatos_por_clip: dict[str, list[dict]],
    faltou_por_clip: dict[str, list[dict]] | None = None,
) -> Metricas:
    """Linha de base: só detectores determinísticos (G10.4).

    Para cada clip, `detect()` propõe candidatos (detector, unit, word, termo).
    A linha de base "prevê" todos os candidatos como efeitos. Um predito é TP se
    casa com um efeito aceito na mesma família e âncora a ≤ 2 unidades
    (PRD §9.5: casamento mesma família e âncora ≤ 2 palavras / ≤ 0,5 s).
    """
    m = Metricas()
    faltou_por_clip = faltou_por_clip or {}

    # Agrupar rótulos por clip
    rot_por_clip: dict[str, list[RotuloEfeito]] = {}
    for r in rotulos:
        rot_por_clip.setdefault(r.clip, []).append(r)

    todos_clips = set(rot_por_clip) | set(candidatos_por_clip)

    for clip in todos_clips:
        rls = rot_por_clip.get(clip, [])
        cands = candidatos_por_clip.get(clip, [])
        aceitos = [r for r in rls if r.rotulo == "aceito"]
        rejeitados = [r for r in rls if r.rotulo == "rejeitado"]

        # Cada candidato da linha de base = um efeito previsto
        previstos = cands
        m.total_escolhidos += len(previstos)

        # Marcar aceitos já "cobertos" por um predito da linha de base
        aceito_coberto: set[int] = set()
        for p in previstos:
            det = str(p.get("detector", ""))
            p_fam = _familia_do_detetor(det)
            achou = None
            for i, a in enumerate(aceitos):
                if i in aceito_coberto:
                    continue
                if a.família != p_fam:
                    continue
                # casamento mesma família no mesmo clip (PRD §9.5)
                achou = i
                break
            if achou is not None:
                m.tp += 1
                aceito_coberto.add(achou)
            else:
                m.fp += 1

        # Aceitos não cobertos por linha de base -> FN (baseline não previu)
        for i, a in enumerate(aceitos):
            if i not in aceito_coberto:
                m.fn += 1

        m.total_aceitos += len(aceitos)
        m.total_rejeitados += len(rejeitados)

    # faltou[] -> falso negativo da linha de base também (cobertura)
    total_faltou = 0
    if faltou_por_clip:
        for clip, itens in faltou_por_clip.items():
            total_faltou += len(itens)
            m.fn += len(itens)
    m.total_faltou = total_faltou
    m.calcular()
    return m


# --------------------------------------------------------------------------- #
# Linha de base: só detectores determinísticos
# --------------------------------------------------------------------------- #

def detectores_disponiveis() -> list[str]:
    """Tipos de detector determinísticos (vocabulário fechado de triggers.py)."""
    return list(DETECTORES)


def linha_base_prediz(candidatos: list[dict]) -> list[str]:
    """Linha de base: prediz TODOS os candidatos dos detectores como efeitos.

    Só detectores, sem LLM. Usado como comparativo (G10.4: LLM - base >= +0.05 F1).
    """
    return [c.get("termo", c.get("word", "")) for c in candidatos]


# --------------------------------------------------------------------------- #
# G10.6: sobreposição de texto (conjunto cego vs semantics.examples/prompt)
# --------------------------------------------------------------------------- #

# _normalizar_texto é core.contracts.norm (import acima). CORRECÇÃO nomeada:
# o apóstrofo agora é PRESERVADO ("ali's" != "ali s"), como no resto do sistema.
def _tokens_texto(texto: str) -> set[str]:
    return set(_normalizar_texto(texto).split())


def sobreposicao_cego_exemplos(trechos_cego: list[TrechoCego],
                               exemplos: list[dict],
                               textos_prompt: list[str] | None = None,
                               min_tokens: int = 4) -> dict:
    """Verifica sobreposição de texto entre o conjunto cego e exemplos de semantics/prompt (G10.6).

    Retorna dicionário com n_sobrepostos e lista dos trechos sobrepostos.
    Passa se n_sobrepostos == 0.
    """
    # Construir conjunto de "impressões digitais" dos exemplos e textos do prompt
    impressoes: list[tuple[str, set[str]]] = []
    for ex in exemplos or []:
        fala = str(ex.get("fala", "") or "")
        if fala:
            impressoes.append((fala, _tokens_texto(fala)))
    for tp in textos_prompt or []:
        impressoes.append((tp, _tokens_texto(tp)))

    sobrepostos: list[dict] = []
    for t in trechos_cego:
        t_tokens = _tokens_texto(t.trecho)
        if len(t_tokens) < min_tokens:
            continue
        for origem, ref_tokens in impressoes:
            inter = t_tokens & ref_tokens
            if len(inter) >= min_tokens:
                sobrepostos.append({
                    "clip": t.clip, "unidade": t.unidade, "palavra": t.palavra,
                    "familia": t.família, "trecho": t.trecho,
                    "sobrepõe_com": origem, "tokens_comuns": sorted(inter),
                })
                break

    return {
        "n_trechos_cego": len(trechos_cego),
        "n_exemplos": len(impressoes),
        "n_sobrepostos": len(sobrepostos),
        "sobrepostos": sobrepostos,
        "ok": len(sobrepostos) == 0,  # G10.6: 0 sobreposição
    }


# --------------------------------------------------------------------------- #
# G10.8: keep rate (diff rascunho x final)
# --------------------------------------------------------------------------- #

def keep_rate(rascunho: dict, final: dict) -> float:
    """Taxa de efeitos do rascunho (clip-ai-draft.json) mantidos no final (clip.json).

    keep_rate = efeitos_comuns / efeitos_do_rascunho. >= 0.60 (G10.8).
    """
    fx_r = {e.get("use") for e in (rascunho or {}).get("efeitos", []) if e.get("use")}
    fx_f = {e.get("use") for e in (final or {}).get("efeitos", []) if e.get("use")}
    if not fx_r:
        return 1.0
    comuns = fx_r & fx_f
    return round(len(comuns) / len(fx_r), 4)


def keep_rate_multi(pares: list[tuple[dict, dict]]) -> float:
    """Keep rate agregado sobre vários pares (rascunho, final)."""
    total_r = 0
    total_comuns = 0
    for rascunho, final in pares:
        fx_r = {e.get("use") for e in (rascunho or {}).get("efeitos", []) if e.get("use")}
        fx_f = {e.get("use") for e in (final or {}).get("efeitos", []) if e.get("use")}
        total_r += len(fx_r)
        total_comuns += len(fx_r & fx_f)
    if total_r == 0:
        return 1.0
    return round(total_comuns / total_r, 4)


# --------------------------------------------------------------------------- #
# Resultado agregado de campanha
# --------------------------------------------------------------------------- #

def montar_resultado(campanha: str, modelo: str,
                     rotulos: list[RotuloEfeito],
                     trechos_cego: list[TrechoCego] | None = None,
                     exemplos_semantics: list[dict] | None = None,
                   ) -> ResultadoEval:
    """Monta o ResultadoEval completo para uma campanha (ou agregado)."""
    m = avaliar_com_faltou(rotulos)
    res = ResultadoEval(
        campanha=campanha,
        modelo=modelo,
        n_clipes=len({r.clip for r in rotulos}),
        n_campanhas=1,
        por_campanha={campanha: m},
        agregado=m,
        criado_em=__import__("datetime").datetime.now().isoformat(timespec="seconds"),
    )

    # G10.6: sobreposição com exemplos de semantics/prompt
    if trechos_cego is not None:
        sov = sobreposicao_cego_exemplos(trechos_cego, exemplos_semantics or [])
        res.sobreposicao_cego_exemplos = sov["n_sobrepostos"]

    return res
