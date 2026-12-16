"""Integração spec × plano de B-roll num lugar só (PRD-3, RF2/RF4): precedência, resolução de
arquivos e cadência. Antes havia três resolvedores (helpers/render/efeito) com semânticas distintas.

Regra de precedência (Q1, default conservador §7.1): o `broll` manual presente no spec ATIVO vence o
plano do `broll.md` (AVISO `broll_plano_ignorado` no modo pré-voo). B-roll apenas PRESERVADO pelo
`montar_spec` a partir do clip anterior NÃO é manual: sem origem autoral declarada
(item com `origem="manual"`, campo do schema clip/1), o plano manda — o `montar_spec` nem o copia
(ver `itens_preservaveis`); quem chama com um spec preservado declara `origem="preservado"` aqui.

Dois modos, uma função (D2): pré-voo consome `findings` (nada levanta); render recebe os mesmos
achados e decide levantar/quantizar/overlap/swoosh no chamador. `params(recipe)` é re-exportado de
`broll_slots` (fonte única do planner desde o PRD-2) — nenhuma segunda cópia dos defaults.
"""
from __future__ import annotations

import re
from pathlib import Path

from core.paths import Campaign
from core.settings import load as settings

from . import broll_slots
from . import recipe as recipe_mod

params = broll_slots.params                # fonte única (planner/pré-voo/render), sem cópia


def cadencia(recipe: dict | None) -> tuple[float, float, float]:
    """(cada_s, max_s, spacing_s) de `params(recipe)`: cada = lacuna máxima de fala sem B-roll."""
    p = params(recipe)
    return float(p["gap_max_s"]), float(p["max_s"]), float(p["spacing_s"])


def eh_autoral(item: dict) -> bool:
    """Origem autoral declarada no item (`origem: manual` no schema clip/1)."""
    return isinstance(item, dict) and item.get("origem") == "manual"


def itens_preservaveis(items: list[dict] | None) -> list[dict]:
    """O que o `montar_spec` pode preservar do clip anterior: só itens com origem autoral declarada.
    Legado preservado sem origem volta a nascer do plano (Q2/P2) — não trunfa o `broll.md` novo."""
    return [b for b in (items or []) if eh_autoral(b)]


def spec_efetivo(spec: dict, plano_items: list[dict] | None = None, *, origem: str | None = None,
                 plano_detalhe: str = "") -> tuple[dict, list[dict]]:
    """Spec com o `broll` vencedor + achados da precedência. `plano_items=None` = sem plano (md ausente);
    lista (mesmo vazia) = plano existe. `origem`: None = spec ativo (o `broll` presente vence, compat
    com clip.yaml editado à mão); `"manual"` = autoral declarado; `"preservado"` = veio do clip anterior
    via montar — só vale com origem autoral nos itens, senão o plano manda."""
    spec_broll = list(spec.get("broll") or [])
    autoral = origem == "manual" or any(eh_autoral(b) for b in spec_broll)
    if spec_broll and plano_items is not None and (autoral or origem is None):
        achado = [{"nivel": "AVISO", "codigo": "broll_plano_ignorado", "t": 0.0,
                   "msg": f"o clip.json tem `broll` próprio: o broll.md{plano_detalhe} foi ignorado"}]
        return spec, achado
    if plano_items is not None and (origem == "preservado" or not spec_broll):
        return {**spec, "broll": list(plano_items)}, []
    return spec, []


def resolver(items: list[dict] | None, *, achados: list[dict] | None = None, resolve=None) -> tuple[list[dict], list[dict]]:
    """Modo único de resolução: devolve (itens, achados) sem levantar nunca.

    `resolve(nome) -> Path` (opcional): com ele, cada item sai com `file` absoluto; ref não resolvida
    ou arquivo ausente vira ERRO `broll_ausente` nos achados (o item fica como está — as demais
    checagens do pré-voo seguem falando dele). Sem `resolve`, só repassa achados (modo pré-voo).
    O modo render chama com `resolve` e levanta no primeiro ERRO; quantizar/teto/overlap/swoosh
    ficam no chamador (RF4)."""
    out: list[dict] = []
    findings: list[dict] = list(achados or [])
    for b in items or []:
        nb = dict(b)
        if resolve is not None:
            ref = str(nb.get("file") or "")
            try:
                p = resolve(ref)
            except SystemExit as e:
                findings.append({"nivel": "ERRO", "codigo": "broll_ausente", "t": float(nb.get("start", 0) or 0),
                                 "msg": f"B-roll {ref}: {e}"})
                out.append(nb)
                continue
            if not p.exists():
                findings.append({"nivel": "ERRO", "codigo": "broll_ausente", "t": float(nb.get("start", 0) or 0),
                                 "msg": f"B-roll ausente: {p}"})
                out.append(nb)
                continue
            nb["file"] = str(p)
        out.append(nb)
    return out, findings


def resolve_broll_file(name: str, c: Campaign, clip_dir: Path | None, episode: str = "") -> Path:
    """`asset:<sha12>` = manifesto do episódio (`cliplayout.resolve_asset`); nome simples (sem pasta, sem
    {chave}, sem drive) = `<clipe>/assets/<nome>`; absoluto e `{assets}`/`{identity}` seguem como estão.
    Sem fallback. (Migrado de `render.py`; `render.resolve_broll_file` segue como re-export.)"""
    if name.startswith("asset:"):
        from core.cliplayout import resolve_asset
        return resolve_asset(c.root, name, c.episode_id(episode))
    p = Path(name)
    if clip_dir is not None and p.name == name and "{" not in name:
        return clip_dir / settings().naming.clipes["assets"] / name
    return recipe_mod.resolve_path(name, c)


_DRIVE = re.compile(r"^[A-Za-z]:[\\/]")


def caminho_absoluto(ref: str) -> bool:
    """Absoluto em qualquer plataforma: drive Windows (`C:/…`, `C:\\…`), UNC ou POSIX (`/…`)."""
    ref = str(ref or "")
    return bool(_DRIVE.match(ref)) or ref.startswith(("/", "\\")) or Path(ref).is_absolute()


def erro_contrato_graph(file_ref: str) -> str | None:
    """Guarda RF5 do graph: ao desenho só chega `file` ABSOLUTO já resolvido. `asset:` cru ou path
    relativo (quebraria o split em `:` do efeito, ex. `C:/…`) ⇒ ERRO nomeado, nunca fallback."""
    ref = str(file_ref or "")
    if ref.startswith("asset:"):
        return (f"contrato do graph violado (broll): item chegou com `asset:` não resolvido ({ref!r}); "
                "resolva para o caminho absoluto antes da camada")
    if not caminho_absoluto(ref):
        return (f"contrato do graph violado (broll): item chegou com path relativo ({ref!r}); "
                "só `file` absoluto resolvido entra na camada de desenho")
    return None
