"""Fontes de vídeo (lives) da campanha — fonte única em ``documentos/fontes.yaml``.

Regra de duas lives: com 2+ entradas, ``--episode`` é OBRIGATÓRIO. Sem seleção
o comando para e lista os ids — nunca escolhe um arquivo automaticamente.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from core.atomicio import read_json
from core.settings import load as _settings


@dataclass(frozen=True)
class Fonte:
    id: str
    arquivo: Path
    offset_s: float
    tipo: str
    url: str = ""


def _dados(c) -> dict[str, Any]:
    p = c.documento(_settings().naming.documentos["fontes"])
    if not p.is_file():
        return {}
    dados = yaml.safe_load(p.read_text(encoding="utf-8"))
    return dados if isinstance(dados, dict) else {}


def load(c) -> tuple[Fonte, ...]:
    """Lê fontes.yaml; se não houver, usa campanha.json das campanhas legadas."""
    encontradas: dict[str, Fonte] = {}
    dados = _dados(c)
    bruto = c.bruto
    if isinstance(dados.get("fontes"), dict):
        for key, raw in dados["fontes"].items():
            if not isinstance(raw, dict):
                raise SystemExit(f"fontes.yaml: entrada {key!r} deve ser um mapa")
            nome = str(raw.get("arquivo") or "").strip()
            if not nome or Path(nome).name != nome or ".." in Path(nome).parts:
                raise SystemExit(f"fontes.yaml: {key!r}.arquivo deve ser só o nome do arquivo dentro de bruto/ ({nome!r})")
            try:
                offset = float(raw.get("offset_s", 0) or 0)
            except (TypeError, ValueError):
                raise SystemExit(f"fontes.yaml: {key!r}.offset_s deve ser número")
            if offset < 0:
                raise SystemExit(f"fontes.yaml: {key!r}.offset_s não pode ser negativo")
            tipo = str(raw.get("tipo") or "").strip().lower()
            canonico = _settings().naming.fontes.get(tipo)
            if canonico and nome != canonico:
                raise SystemExit(
                    f"fontes.yaml: {key!r} é '{tipo}', então o arquivo deve se chamar {canonico} "
                    f"(veja settings/naming.yaml); veio {nome!r}"
                )
            encontradas[str(key)] = Fonte(str(key), bruto / nome, offset, tipo,
                                          url=str(raw.get("url") or "").strip())
    else:
        cfg_p = c.config("campanha.json")
        cfg = read_json(cfg_p) if cfg_p.is_file() else {}
        offsets = cfg.get("fontes_offset_s") or {}
        for key, valor in (cfg.get("fontes") or {}).items():
            p = Path(str(valor))
            arquivo = p if p.is_absolute() else c.root / p
            if not arquivo.is_relative_to(c.bruto):
                raise SystemExit(f"fonte {key!r} de campanha.json fora de bruto/: {arquivo}")
            try:
                off = float(offsets.get(key, 0) or 0)
            except (TypeError, ValueError):
                off = 0.0
            encontradas[str(key)] = Fonte(str(key), arquivo, off, "")

    if not encontradas:
        # Sem declaração, os nomes canônicos valem por si (naming.yaml).
        for nome in _settings().naming.fontes.values():
            p = c.bruto / nome
            if p.is_file():
                encontradas[p.stem] = Fonte(p.stem, p, 0.0, p.stem)

    return tuple(encontradas.values())


def ids(c) -> tuple[str, ...]:
    return tuple(f.id for f in load(c))


def escolher(c, episode: str = "") -> Fonte:
    fontes = load(c)
    if not fontes:
        raise SystemExit(
            f"nenhuma live declarada. Crie {c.documento(_settings().naming.documentos['fontes'])} "
            "com `fontes:` (ex.: raw.mp4 = download, edited.mp4 = exportado)."
        )
    # Se episode não foi passado ou é o default "episodio" e há apenas 1 fonte,
    # usa o id dessa fonte como episódio (resolve o problema de transcript procurar "episodio.json")
    from core.cliargs import DEFAULT_EPISODE
    if not episode or episode == DEFAULT_EPISODE:
        if len(fontes) == 1:
            return fontes[0]
        # Múltiplas fontes: exigir --episode explícito (validado abaixo)
    if episode:
        achados = [f for f in fontes if f.id.lower() == episode.lower()]
        if len(achados) != 1:
            raise SystemExit(f"episódio {episode!r} não declarado. Opções: {', '.join(ids(c))}")
        return achados[0]
    if len(fontes) > 1:
        raise SystemExit(
            f"{len(fontes)} lives nesta campanha; --episode é obrigatório. "
            f"Opções: {', '.join(ids(c))}"
        )
    return fontes[0]


def caminho(c, episode: str = "") -> Path:
    return escolher(c, episode).arquivo


def offset(c, episode: str = "") -> float:
    return escolher(c, episode).offset_s


def policy_fontes(c) -> tuple[dict[str, str], dict[str, float]]:
    """Converte para o formato antigo (caminho relativo ao root + offsets) sem duplicar leitura."""
    caminhos: dict[str, str] = {}
    offsets: dict[str, float] = {}
    for f in load(c):
        try:
            rel = f.arquivo.relative_to(c.root).as_posix()
        except ValueError:
            rel = str(f.arquivo)
        caminhos[f.id] = rel
        offsets[f.id] = f.offset_s
    return caminhos, offsets
