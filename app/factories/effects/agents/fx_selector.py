"""Agente de seleção de efeito (camada de intenção, PRD §9 / G9).

Dois passos:
  - passo 1: escolhe efeito + âncora (unit + word) a partir dos candidatos e do índice compacto.
  - passo 2: preenche parâmetros do efeito escolhido.

Regras:
  - IA só `:free` (G9.9); modelo configurado fora desta classe.
  - Devolve IDs (nunca segundos): âncora = {unit, word} (G9.5).
  - Índice compacto ≤ 6.000 chars (G6.5 / G9.10); passo 1 ≤ ~1.500 tokens; passo 2 ≤ 2.500 chars.
  - 1 reparo se a validação falhar; depois descarte o item.
  - Replay determinístico: mesma resposta gravada -> mesmo clip-ai-draft.json (G9.11).

A classe recebe um `client` injetável (protocolo: complete(system, user) -> str).
Em produção, passe um adapter sobre core.llm_client.LLMClient com provider="openrouter" (only_free=True).
Em teste, passe um cliente falso que devolva a resposta gravada (replay).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from factories.effects.core.registry import Registry

# Campos de tempo que a IA NÃO deve preencher (são definidos pelo snap unit->tempo).
CAMPOS_TEMPO_PROIBIDOS = {"at", "start", "end", "seconds", "t", "dur_s"}

COD_SEGUNDOS = "fx_segundos"
COD_DESCARTE = "fx_descartado"


@dataclass
class _LLMCall:
    passo: int
    system: str
    user: str
    resposta: str | None = None
    erro: str | None = None


@dataclass
class Decisao:
    """Uma escolha de efeito pronta para ir ao clip-ai-draft.json."""
    id: str
    use: str
    anchor: dict[str, str]
    params: dict[str, Any]
    porque: str
    origem: str = "ia"


class _ClienteFixo:
    """Cliente de teste/replay: devolve respostas gravadas em ordem (G9.11).

    Quando esgota as respostas, repete a última, de modo que uma única resposta
    gravada basta para determinar todo o fluxo (determinismo).
    """

    def __init__(self, respostas: list[str]):
        self.respostas = list(respostas) or ["{}"]
        self._idx = 0
        self.chamadas: list[tuple[str, str]] = []

    def complete(self, system: str, user: str) -> str:
        self.chamadas.append((system, user))
        resp = self.respostas[min(self._idx, len(self.respostas) - 1)]
        self._idx += 1
        return resp


class Selecionador:
    """Agente de 2 passos + 1 reparo + descarte."""

    def __init__(
        self,
        registry: Registry | None = None,
        index_texto: str = "",
        client: Any = None,
        max_reparo: int = 1,
    ):
        self.registry = registry or Registry.discover()
        self.index_texto = index_texto or ""
        self.client = client
        self.max_reparo = max_reparo
        self.chamadas_llm: list[_LLMCall] = []
        self.tokens_passo1 = 0

    # ------------------------------------------------------------------ passo 1

    def _monta_passo1(self, candidatos: list[dict], unidades: dict[str, str]) -> tuple[str, str]:
        """Monta system/user do passo 1. Índice ≤ 6.000 chars (G6.5/G9.10)."""
        index = self.index_texto[:6000]
        sistema = (
            "Você é um modelo pequeno (:free) que escolhe efeitos para um clipe de podcast. "
            "REGRAS: devolve apenas IDs de efeito (id@major) e âncora por unidade (unit + word). "
            "Nunca devolva segundos, nunca at/start/end. Âncora = {\"unit\": \"<UID>\", \"word\": \"<palavra>\"}. "
            "Escolha apenas efeitos da lista do índice compacto. Cada efeito precisa de um candidato correspondente. "
            "avoid_when é obrigatório: não ancore no gancho, na última 1 s, nem em palavra abstrata. "
            "Responda SOMENTE com um objeto JSON válido."
        )
        unidades_txt = "\n".join(f"  {u} -> {t}" for u, t in list(unidades.items())[:60])
        cands_txt = "\n".join(
            f"  - {c.get('detector')} | unit={c.get('unit')} | word={c.get('word')!r} | termo={c.get('termo')} | forca={c.get('forca')}"
            for c in candidatos[:60]
        ) or "  (nenhum candidato)"
        usuario = (
            "# Índice compacto de efeitos (id@major | resumo)\n" + index + "\n\n"
            "# Candidatos de intenção (detectores + gatilhos da campanha)\n" + cands_txt + "\n\n"
            "# Unidades disponíveis (id -> trecho)\n" + unidades_txt + "\n\n"
            "PASSO 1: escolha quais efeitos aplicar e a âncora (unit + word) de cada um, com 'porque'. "
            "Descarte candidatos que não gerem efeito útil. "
            'Saída: {"escolhas": [{"use": "<id@major>", "anchor": {"unit": "<UID>", "word": "<palavra>"}, "porque": "..."}], "descartes": [{"candidato": {...}, "motivo": "..."}]}'
        )
        return sistema, usuario

    def _executa(self, passo: int, sistema: str, usuario: str) -> str:
        """Chama o LLM (ou replay) e registra a chamada."""
        if self.client is None:
            raise RuntimeError("fx_selector: cliente LLM não configurado")
        resposta = self.client.complete(sistema, usuario)
        self.chamadas_llm.append(_LLMCall(passo=passo, system=sistema, user=usuario, resposta=resposta))
        return resposta

    # ------------------------------------------------------------------ validação

    def _tem_segundos(self, texto: str) -> bool:
        """Detecta tempo numérico na resposta (G9.5).

        Pega `at: 2.5`, `"at": 2.5`, `at=2.5`, `at 2.5`, `start: 1.2`, etc.
        """
        if re.search(r"\bat\b[^\d]{0,6}[0-9]", texto, re.I):
            return True
        if re.search(r"\b(start|end|seconds?|dur_s)\s*[:=]\s*[0-9]", texto, re.I):
            return True
        return False

    def _valida_escolha(self, escolha: dict, passo: int) -> str | None:
        """Valida uma escolha. Retorna mensagem de erro ou None."""
        if not isinstance(escolha, dict):
            return "escolha não é um objeto"
        use = escolha.get("use")
        if not isinstance(use, str) or not use:
            return "use ausente"
        if "@" not in use:
            return f"use {use!r} sem major (esperado id@major)"
        base_id = use.rsplit("@", 1)[0]
        eff = self.registry.get(use)
        if eff is None:
            # tentar base_id (maior major)
            if not any(e.base_id == base_id for e in self.registry.effects.values()):
                return f"efeito {use!r} não está no índice compacto"
        anchor = escolha.get("anchor")
        if not isinstance(anchor, dict):
            return "anchor ausente"
        unit = anchor.get("unit")
        word = anchor.get("word")
        if not isinstance(unit, str) or not unit:
            return "anchor.unit ausente"
        if not isinstance(word, str) or not word:
            return "anchor.word ausente"
        # anchor não pode trazer tempo
        for campo in CAMPOS_TEMPO_PROIBIDOS:
            if campo in anchor:
                return f"anchor contém campo de tempo proibido: {campo}"
        # passo 2 não deve trazer parâmetros de tempo definidos pela IA
        if passo == 2:
            params = escolha.get("params") or {}
            for campo in CAMPOS_TEMPO_PROIBIDOS:
                if campo in params:
                    return f"params contém campo de tempo definido pela IA: {campo}"
        return None

    def _parse_json(self, texto: str, passo: int) -> tuple[Any, str | None]:
        """Extrai JSON da resposta e rejeita segundos (G9.5)."""
        if self._tem_segundos(texto):
            return None, COD_SEGUNDOS
        try:
            data = json.loads(texto)
        except ValueError:
            # tentar extrair o maior {...}
            a, b = texto.find("{"), texto.rfind("}")
            if a >= 0 and b > a:
                try:
                    data = json.loads(texto[a : b + 1])
                except ValueError:
                    return None, "JSON ilegível"
            else:
                return None, "JSON ilegível"
        return data, None

    # ------------------------------------------------------------------ fluxo principal

    def selecionar(self, candidatos: list[dict], unidades: dict[str, str],
                   resposta_gravada: str | None = None) -> dict:
        """Executa passo 1 + passo 2 com 1 reparo e descarte.

        Retorna {"escolhas": [Decisao...], "descartes": [...], "reparo": n, "descartado": [..]}.
        Se `resposta_gravada` for dada, usa-a nos dois passos (replay, G9.11).
        """
        gravadas = [resposta_gravada] if resposta_gravada else None
        client = self.client
        if gravadas:
            client = _ClienteFixo(gravadas)
        if client is None:
            raise RuntimeError("fx_selector: cliente LLM não configurado")

        sistema1, usuario1 = self._monta_passo1(candidatos, unidades)
        texto1 = self._executa(1, sistema1, usuario1)
        self.tokens_passo1 = max(1, round(len((sistema1 + usuario1 + texto1)) / 4))

        data1, erro1 = self._parse_json(texto1, 1)
        reparo = 0
        if erro1 or not isinstance(data1, dict) or not isinstance(data1.get("escolhas"), list):
            # 1 reparo
            reparo += 1
            texto1 = self._executa(1, sistema1, usuario1 + f"\n\nERRO na resposta anterior: {erro1 or 'formato inválido'}. Corrija e devolva apenas o JSON.")
            data1, erro1 = self._parse_json(texto1, 1)

        escolhas: list[Decisao] = []
        descartes: list[dict] = []
        if erro1:
            # descarte total do passo 1
            return {"escolhas": [], "descartes": [], "reparo": reparo, "descartado": [{"motivo": erro1, "passo": 1}],
                    "tokens_passo1": self.tokens_passo1}

        unidades_idx = {u: w for u, w in unidades.items()}
        for c in candidatos:
            descartes.append({"candidato": c, "motivo": "não escolhido no passo 1"})

        for esc in data1.get("escolhas", []):
            err = self._valida_escolha(esc, 1)
            if err:
                # 1 reparo desta escolha
                reparo += 1
                texto_r = self._executa(1, sistema1,
                                        usuario1 + f"\n\nERRO na escolha {esc.get('use')}: {err}. Corrija apenas esta escolha, devolva o JSON completo.")
                data_r, erro_r = self._parse_json(texto_r, 1)
                if erro_r:
                    descartes.append({"escolha": esc, "motivo": erro_r, "passo": 1})
                    continue
                esc = (data_r.get("escolhas") or [data_r])[0] if isinstance(data_r, dict) else esc
                err = self._valida_escolha(esc, 1)
                if err:
                    descartes.append({"escolha": esc, "motivo": err, "passo": 1})
                    continue

            use = esc["use"]
            anchor = esc["anchor"]
            # passo 2: parâmetros
            eff = self.registry.get(use)
            detalhe = ""
            if eff is not None:
                sem = eff.semantics or {}
                detalhe = (
                    f"use={use}\n"
                    f"intent: {sem.get('intent', '')}\n"
                    f"avoid_when: {' | '.join(sem.get('avoid_when') or [])}\n"
                    f"params obrigatórios: {[p for p, d in (eff.params or {}).items() if d.default is None]}\n"
                    f"defaults: { {k: d.default for k, d in (eff.params or {}).items() if d.default is not None} }"
                )
            if len(detalhe) > 2500:
                detalhe = detalhe[:2499] + "…"

            sistema2 = (
                "PASSO 2: preencha os parâmetros do efeito escolhido. Valores que não venham do roteiro usam o default do efeito. "
                "NÃO defina at/start/end/dur_s (snap faz unit->tempo). Responda SOMENTE com JSON."
            )
            usuario2 = (
                f"Efeito: {detalhe}\n"
                f"Âncora: unit={anchor['unit']}, word={anchor['word']}\n"
                f"Porque: {esc.get('porque', '')}\n"
                'Saída: {"use": "<id@major>", "anchor": {"unit": "<UID>", "word": "<palavra>"}, "params": {<parâmetros>}, "porque": "..."}'
            )
            texto2 = self._executa(2, sistema2, usuario2)
            data2, erro2 = self._parse_json(texto2, 2)
            if erro2:
                reparo += 1
                texto2 = self._executa(2, sistema2, usuario2 + f"\n\nERRO: {erro2}. Corrija e devolva apenas o JSON.")
                data2, erro2 = self._parse_json(texto2, 2)
            if erro2 or not isinstance(data2, dict):
                descartes.append({"escolha": esc, "motivo": erro2 or "passo 2 inválido", "passo": 2})
                continue
            err2 = self._valida_escolha(data2, 2)
            if err2:
                descartes.append({"escolha": esc, "motivo": err2, "passo": 2})
                continue
            # remove descarte deste candidato (foi escolhido)
            descartes = [d for d in descartes if d.get("candidato") is not None
                         and not (d["candidato"].get("unit") == anchor["unit"] and d["candidato"].get("word") == anchor["word"])]
            escolhas.append(Decisao(
                id=f"fx{len(escolhas)+1:03d}",
                use=use,
                anchor={"unit": anchor["unit"], "word": anchor["word"]},
                params=data2.get("params") or {},
                porque=data2.get("porque") or esc.get("porque", ""),
            ))

        return {
            "escolhas": [self._to_dict(d) for d in escolhas],
            "descartes": descartes,
            "reparo": reparo,
            "descartado_total": [],
            "tokens_passo1": self.tokens_passo1,
            "chamadas_llm": len(self.chamadas_llm),
        }

    @staticmethod
    def _to_dict(d: Decisao) -> dict:
        return {"id": d.id, "use": d.use, "anchor": d.anchor, "params": d.params,
                "porque": d.porque, "origem": d.origem}


def selecionar_simples(candidatos: list[dict], unidades: dict[str, str],
                       client: Any, index_texto: str = "",
                       resposta_gravada: str | None = None) -> dict:
    """Ponto de entrada funcional (atalho)."""
    sel = Selecionador(index_texto=index_texto, client=client)
    return sel.selecionar(candidatos, unidades, resposta_gravada=resposta_gravada)
