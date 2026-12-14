"""Leitura Postiz (grupos/integrações) via CLI `postiz` + sugestão de canais (F6, RF8).

Espelha a SEMÂNTICA de `factories/campaign/postsend.py` (`_grupos`,
`_customer_id`, `_canais`) sem importar factories: grupo por `postiz.group`
(id ou nome normalizado) ou fallback pelo nome do influenciador; integração
desabilitada fora; exatamente 1 candidata por plataforma paga vira sugestão.

Só leitura por desenho: este módulo nunca posta e nunca escreve config —
`channels.suggested` é sugestão no snapshot/relatório; gravar `postiz` em
`campanha.json` é edição manual do usuário (Q5). Toda falha do binário vira
``PostizUnavailable`` nomeado (``code`` estável), nunca traceback cru.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping

from ..models import Campaign, ChannelSuggestion
from ..ports import PostizReader

__all__ = [
    "ChannelSuggestionResult",
    "CliPostizReader",
    "PostizUnavailable",
    "suggest_channels",
]


class PostizUnavailable(RuntimeError):
    """Falha nomeada da leitura Postiz; ``code`` é estável para log/testes."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


def _norm(texto: object) -> str:
    """Mesma normalização do postsend: só [a-z0-9] minúsculo."""
    return re.sub(r"[^a-z0-9]", "", str(texto).lower())


def _comando(exe: str) -> list[str]:
    """No Windows o `postiz` é shim `.cmd` (pnpm): chama o `node` direto no index.js."""
    if exe.lower().endswith(".cmd") and Path(exe).is_file() and shutil.which("node"):
        m = re.search(r'"%~dp0[\\/]([^"]+index\.js)"', Path(exe).read_text(encoding="utf-8", errors="replace"))
        if m and (Path(exe).parent / m.group(1)).is_file():
            return [shutil.which("node"), str(Path(exe).parent / m.group(1))]
    return [exe]


Runner = Callable[..., Any]


class CliPostizReader:
    """``PostizReader`` real: subprocesso `postiz` injetável (testes usam fake).

    Comandos idênticos aos do postsend: `integrations:groups` e
    `integrations:list --group <id>`. A saída traz cabeçalho antes do JSON;
    a extração pega do primeiro ``{``/``[`` via ``raw_decode`` (tolera texto
    antes e depois do JSON).
    """

    def __init__(self, runner: Runner | None = None, *, exe: str = "postiz", timeout_s: int = 120):
        self._runner: Runner = runner or subprocess.run
        self._exe = exe
        self._timeout_s = timeout_s

    def _executar_lista(self, args: list[str]) -> list[dict[str, Any]]:
        exe = shutil.which(self._exe) or self._exe
        cmd = [*_comando(exe), *args]
        try:
            proc = self._runner(
                cmd, capture_output=True, text=True, encoding="utf-8", timeout=self._timeout_s
            )
        except FileNotFoundError as exc:
            raise PostizUnavailable(
                "postiz_binario_ausente", f"binário `postiz` não encontrado: {exe}"
            ) from exc
        except (TimeoutError, subprocess.TimeoutExpired) as exc:
            raise PostizUnavailable(
                "postiz_timeout", f"`postiz {' '.join(args)}` estourou {self._timeout_s}s"
            ) from exc
        except OSError as exc:
            raise PostizUnavailable(
                "postiz_falha_execucao", f"falha ao executar `postiz {' '.join(args)}`: {exc}"
            ) from exc
        rc = getattr(proc, "returncode", 1)
        if rc != 0:
            detalhe = (getattr(proc, "stderr", "") or getattr(proc, "stdout", "") or "")[-300:].strip()
            raise PostizUnavailable(f"postiz_falha_{rc}", f"`postiz {' '.join(args)}` rc={rc}: {detalhe}")
        bruto = getattr(proc, "stdout", "") or ""
        if isinstance(bruto, bytes):
            bruto = bruto.decode("utf-8", errors="replace")
        valor = self._extrair_json(str(bruto), args)
        if not isinstance(valor, list):
            raise PostizUnavailable(
                "postiz_saida_invalida", f"`postiz {' '.join(args)}` não devolveu uma lista JSON"
            )
        return [dict(item) for item in valor if isinstance(item, dict)]

    @staticmethod
    def _extrair_json(texto: str, args: list[str]) -> Any:
        candidatos = [k for k in (texto.find("{"), texto.find("[")) if k >= 0]
        if not candidatos:
            raise PostizUnavailable(
                "postiz_saida_invalida", f"`postiz {' '.join(args)}` não devolveu JSON"
            )
        try:
            valor, _ = json.JSONDecoder().raw_decode(texto[min(candidatos):])
        except ValueError as exc:
            raise PostizUnavailable(
                "postiz_saida_invalida", f"`postiz {' '.join(args)}` devolveu JSON ilegível: {exc}"
            ) from exc
        return valor

    def list_groups(self) -> list[dict[str, Any]]:
        """Grupos (customers), normalizados para ``{id: str, name: str}``."""
        return [
            {"id": str(g.get("id", "")), "name": str(g.get("name", ""))}
            for g in self._executar_lista(["integrations:groups"])
        ]

    def list_integrations(self, group_id: str | None = None) -> list[dict[str, Any]]:
        args = ["integrations:list"]
        if group_id:
            args += ["--group", str(group_id)]
        return self._executar_lista(args)


@dataclass(frozen=True)
class ChannelSuggestionResult:
    """Sugestões + warnings nomeados; ``group_id`` vazio quando nada resolveu."""

    suggestions: list[ChannelSuggestion] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    group_id: str = ""


def _bloco_postiz(campaign_cfg: Mapping[str, Any] | None) -> dict[str, Any]:
    """Bloco `postiz` de campanha.json; aceita o doc inteiro ou o bloco direto."""
    if not isinstance(campaign_cfg, Mapping):
        return {}
    bloco = campaign_cfg.get("postiz")
    if isinstance(bloco, Mapping):
        return dict(bloco)
    if "group" in campaign_cfg:
        return dict(campaign_cfg)
    return {}


def suggest_channels(
    campaign: Campaign,
    campaign_cfg: Mapping[str, Any] | None,
    reader: PostizReader,
    *,
    influenciador: str = "",
) -> ChannelSuggestionResult:
    """Interseção plataformas pagas ∩ integrações do grupo resolvido (RF8).

    Grupo: ``postiz.group`` (id exato ou nome normalizado) de `campaign_cfg`;
    sem ele, o nome do `influenciador`. Sem fonte, sem match ou match múltiplo
    = warning `canais_*` nomeado e zero sugestões — nunca chute (grupo errado
    postaria no canal errado). Por plataforma paga: exatamente 1 integração
    habilitada → sugestão (`origin="postiz:groups"`); 0 → `integracao_ausente`,
    >1 → `integracao_ambigua`. Função pura: não escreve nem muta nada; falha do
    reader propaga nomeada (quem chama decide degradar para warning).
    """
    paid: list[str] = []
    for bruta in getattr(getattr(campaign, "channels", None), "paid_platforms", []) or []:
        pl = str(bruta).strip().lower()
        if pl and pl not in paid:
            paid.append(pl)
    if not paid:
        return ChannelSuggestionResult([], [], "")

    grupo_cfg = str(_bloco_postiz(campaign_cfg).get("group") or "").strip()
    nome_fallback = str(influenciador or "").strip()
    if not grupo_cfg and not nome_fallback:
        return ChannelSuggestionResult([], ["canais_grupo_sem_fonte"], "")

    grupos = [
        {"id": str(g.get("id", "")), "name": str(g.get("name", ""))}
        for g in reader.list_groups()
        if isinstance(g, Mapping)
    ]
    if grupo_cfg:
        matches = [g for g in grupos if g["id"] == grupo_cfg or _norm(g["name"]) == _norm(grupo_cfg)]
    else:
        matches = [g for g in grupos if _norm(g["name"]) == _norm(nome_fallback)]
    if not matches:
        return ChannelSuggestionResult([], ["canais_grupo_nao_encontrado"], "")
    if len(matches) > 1:
        return ChannelSuggestionResult([], ["canais_grupo_ambiguo"], "")
    group_id = matches[0]["id"]
    if not group_id:
        return ChannelSuggestionResult([], ["canais_grupo_nao_encontrado"], "")

    integracoes = [i for i in reader.list_integrations(group_id) if isinstance(i, Mapping)]
    suggestions: list[ChannelSuggestion] = []
    warnings: list[str] = []
    for pl in paid:
        candidatas = [
            i
            for i in integracoes
            if not i.get("disabled")
            and str(i.get("identifier", "")).strip().lower() == pl
            and str(i.get("id", "")).strip()
        ]
        if len(candidatas) == 1:
            suggestions.append(
                ChannelSuggestion(
                    platform=pl,
                    integration_id=str(candidatas[0]["id"]),
                    origin="postiz:groups",
                )
            )
        elif not candidatas:
            warnings.append(f"integracao_ausente:{pl}")
        else:
            warnings.append(f"integracao_ambigua:{pl}")
    return ChannelSuggestionResult(suggestions, warnings, group_id)
