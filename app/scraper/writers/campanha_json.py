"""Mescla de ``hashtags_base`` em ``<campanha>/.clippia/campanha.json`` (RF6).

A lista existente é preservada **verbatim** (ordem e grafia, inclusive um
eventual ``#``): candidatas novas do parsed são normalizadas (sem ``#``) e
deduplicadas só contra o conjunto normalizado das existentes. Sem novidade,
nada é reescrito — bytes intactos. Com novidade, a lista escrita é
existentes verbatim + novas ao final; nenhuma outra chave é tocada — em
particular ``postiz`` (RF8). Arquivo ausente nasce mínimo. JSON inválido ou
``hashtags_base`` que não seja lista de strings recusa a escrita em vez de
destruir conteúdo curado.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from ..vault import _atomic_write


@dataclass(frozen=True)
class HashtagMergeResult:
    path: Path
    added: list[str]
    hashtags: list[str]
    created: bool
    changed: bool


def _normalize(tag: object) -> str:
    if not isinstance(tag, str):
        raise ValueError(f"hashtags_base: item não é string: {tag!r}")
    return tag.strip().lstrip("#").strip()


def merge_hashtags(
    campaign_root: Path | str,
    hashtags: Sequence[str],
    *,
    dry_run: bool = False,
) -> HashtagMergeResult:
    """Mescla ``hashtags`` (com ou sem ``#``) em ``campanha.json:hashtags_base``.

    Existentes ficam verbatim; só candidatas novas entram (normalizadas,
    deduplicadas contra o conjunto normalizado das existentes). Sem
    novidade: ``changed=False`` e bytes intactos. Com ``dry_run=True``
    devolve o plano sem escrever nada — nem criar diretórios.
    """
    root = Path(campaign_root)
    path = root / ".clippia" / "campanha.json"
    created = not path.is_file()
    if created:
        dados: dict = {}
        existentes: list[str] = []
    else:
        try:
            dados = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            raise ValueError(f"campanha.json ilegível, nada foi escrito: {path}: {exc}") from exc
        if not isinstance(dados, dict):
            raise ValueError(f"campanha.json deve ser um objeto JSON: {path}")
        bruto = dados.get("hashtags_base", [])
        if not isinstance(bruto, list) or not all(isinstance(t, str) for t in bruto):
            raise ValueError(
                f"campanha.json: hashtags_base deve ser uma lista de strings: {bruto!r}"
            )
        existentes = list(bruto)  # verbatim: ordem e grafia preservadas

    normalizadas_existentes = {_normalize(t) for t in existentes} - {""}
    added: list[str] = []
    for bruta in hashtags:
        candidata = _normalize(bruta)
        if candidata and candidata not in normalizadas_existentes and candidata not in added:
            added.append(candidata)

    hashtags_finais = existentes + added
    changed = created or bool(added)
    if changed and not dry_run:
        dados["hashtags_base"] = hashtags_finais
        texto = json.dumps(dados, ensure_ascii=False, indent=2) + "\n"
        _atomic_write(path, texto.encode("utf-8"), replace=True)
    return HashtagMergeResult(
        path=path, added=added, hashtags=hashtags_finais, created=created, changed=changed
    )


# Rodada guillaume: brief que proíbe logo/marca d'água semeia "nenhuma" — sem
# isto o default "arquivo" do policy bloqueia o render da campanha inteira.
_PROIBE_MARCA = re.compile(
    r"(?:\b(?:no|without|never|do not|don't|sem|nunca|proibid\w*)\b[^.\n]{0,40}?"
    r"(?:watermark|logo|marca\s*d'?agua|on\s*screen|na\s*tela)"
    r"|(?:watermark|logo|marca\s*d'?agua)\s*(?:on\s*screen|na\s*tela|proibid\w*))",
    re.IGNORECASE,
)


def brief_proibe_marca(rules_text: str | None) -> bool:
    """True se o texto do brief manda NÃO usar logo/marca d'água na tela (PT/EN)."""
    return bool(rules_text and _PROIBE_MARCA.search(rules_text))


@dataclass(frozen=True)
class MarcaDaguaSeedResult:
    path: Path
    semeada: bool
    marca_dagua: str | None


def seed_marca_dagua(
    campaign_root: Path | str,
    rules_text: str | None,
    *,
    dry_run: bool = False,
) -> MarcaDaguaSeedResult:
    """Semeia `"marca_dagua": "nenhuma"` SÓ se o brief proibir e a chave estiver
    ausente/vazia. Nunca força por cima de valor curado; demais chaves intactas.
    Sem proibição no texto: não toca no arquivo (nem cria)."""
    root = Path(campaign_root)
    path = root / ".clippia" / "campanha.json"
    if not brief_proibe_marca(rules_text):
        atual = None
        if path.is_file():
            try:
                atual = json.loads(path.read_text(encoding="utf-8-sig")).get("marca_dagua")
            except (OSError, ValueError):
                atual = None
        return MarcaDaguaSeedResult(path=path, semeada=False, marca_dagua=atual)
    dados: dict = {}
    if path.is_file():
        try:
            dados = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            raise ValueError(f"campanha.json ilegível, nada foi escrito: {path}: {exc}") from exc
        if not isinstance(dados, dict):
            raise ValueError(f"campanha.json deve ser um objeto JSON: {path}")
    if dados.get("marca_dagua"):
        return MarcaDaguaSeedResult(path=path, semeada=False, marca_dagua=str(dados["marca_dagua"]))
    if not dry_run:
        dados["marca_dagua"] = "nenhuma"
        texto = json.dumps(dados, ensure_ascii=False, indent=2) + "\n"
        _atomic_write(path, texto.encode("utf-8"), replace=True)
    return MarcaDaguaSeedResult(path=path, semeada=True, marca_dagua="nenhuma")
