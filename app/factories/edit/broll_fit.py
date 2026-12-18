"""Confirmação humana + encaixe determinístico de B-roll num slot (Task 3).

Etapa 1 (`confirmar_asset`): o operador confere folha/`credit` e grava o marcador
`human_reviewed` {by, at} no item do manifesto do episódio — nunca inventa licença/`ai_generated`.
Etapa 2 (`encaixar`): só com o gate todo verde (`motivo_encaixe` = None) grava SOMENTE
`arquivo`/`src_start`/`status` da linha do slot no `broll.md` (atômico). Nunca toca
`segments`/`parts`/timing/receita/paths.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from core.asset_schema import normalize_human_reviewed
from core.atomicio import write_text
from core.cliplayout import (episode_assets_dir, load_episode_manifest,
                             save_episode_manifest, version_dir)
from . import broll_diag
from . import broll_plan as BP


def _num(v: Any) -> float | None:
    return broll_diag._num(v)


def motivo_encaixe(item: dict | None, arquivo_existe: bool, janela_s: float) -> str | None:
    """Motivo nomeado que barra o encaixe, ou None = encaixável. Ordem fixa do gate:
    arquivo_ausente -> sem_manifesto -> nao_confirmado -> ia -> sensivel ->
    licenca_desconhecida -> duracao_incoerente. Duração desconhecida não afirma
    incoerência (mesma leitura de `broll_diag._coerencia_src`); `ai_generated` None
    (não confirmado como não-IA) barra como `ia`."""
    if not arquivo_existe:
        return "arquivo_ausente"
    if not isinstance(item, dict) or not item:
        return "sem_manifesto"
    hr = item.get("human_reviewed")
    confirmado = hr is True or normalize_human_reviewed(hr) is not None or broll_diag._logo_confirmado(item)
    if not confirmado:
        return "nao_confirmado"
    defaults = item.get("defaults") if isinstance(item.get("defaults"), dict) else {}
    if defaults.get("ai_generated") is not False:
        return "ia"
    visual = item.get("visual") if isinstance(item.get("visual"), dict) else {}
    if str(visual.get("sensitive") or "").strip():
        return "sensivel"
    if defaults.get("license") in (None, "", "unknown"):
        return "licenca_desconhecida"
    janela = _num(janela_s)
    if janela is None or janela <= 0:
        return "duracao_incoerente"
    dur_item = broll_diag._duracao_item(item)
    if dur_item is not None and janela > dur_item + 0.05:
        return "duracao_incoerente"
    return None


def confirmar_asset(campaign_root: Path, episode: str, sha1: str, by: str) -> dict:
    """Grava `human_reviewed={"by": by, "at": iso}` no item do manifesto (via
    `save_episode_manifest`, que normaliza). Não toca licença/`ai_generated`.
    -> item confirmado (dict). Sha1/prefixo `asset:` e `by` vazio recusados."""
    sha = str(sha1 or "").replace("asset:", "").strip().lower()
    if not sha:
        raise SystemExit("confirmar_asset: sha1 vazio")
    if not str(by or "").strip():
        raise SystemExit("confirmar_asset: by vazio (quem confirmou é obrigatório)")
    man = load_episode_manifest(Path(campaign_root), episode)
    itens = man.get("items") or {}
    alvo = next((k for k in itens if str(k).lower() == sha), None)
    if alvo is None:
        raise SystemExit(f"confirmar_asset: item {sha[:12]} não está no manifesto de {episode} (sem_manifesto)")
    itens[alvo]["human_reviewed"] = {"by": str(by).strip(), "at": datetime.now().isoformat(timespec="seconds")}
    save_episode_manifest(Path(campaign_root), episode, man)
    return itens[alvo]


def encaixar(c, out_dir: Path, version: str, n_slot: int, sha1: str, episode: str = "",
             src_start: float | None = None) -> dict:
    """Encaixa `sha1` (prefixo `asset:<sha12>` aceito) na linha `n_slot` do `broll.md`
    de `out_dir`/versão: grava só `arquivo`/`src_start`/`status=ok`, atômico, cabeçalho
    preservado. Recusa com o motivo do gate sem escrever nada.

    `src_start=None` = 0.0 (início do asset; o gate de duração usa a janela do slot).
    -> {"ok": True, "arquivo": nome, "src_start": float, "n": n_slot, "sha1": sha}"""
    sha = str(sha1 or "").replace("asset:", "").strip().lower()
    if not sha:
        raise SystemExit("encaixar: sha1 vazio")
    md = Path(out_dir) / BP.NOME if version is None else version_dir(Path(out_dir), version) / BP.NOME
    if not md.is_file():
        raise SystemExit(f"encaixar: broll.md não encontrado: {md}")
    try:
        header, rows = BP.parse_doc(md.read_text(encoding="utf-8"))
    except BP.PlanoInvalido as e:
        raise SystemExit(f"encaixar: broll.md ilegível: {e}") from e
    row = next((r for r in rows if r.get("n") == n_slot), None)
    if row is None:
        raise SystemExit(f"encaixar: slot n={n_slot} não existe no broll.md")
    if row.get("status") == "ok" and row.get("arquivo"):
        raise SystemExit(f"encaixar: slot n={n_slot} já está ok ({row.get('arquivo')!r}); não sobrescrevo")
    man = load_episode_manifest(Path(c.root), episode) if episode else {"items": {}}
    itens = man.get("items") or {}
    chave = next((k for k in itens if str(k).lower() == sha or str(k).lower().startswith(sha)), None)
    item = itens.get(chave) if chave else None
    nome = str((item or {}).get("file") or "")
    arquivo_existe = bool(nome) and (episode_assets_dir(Path(c.root), episode) / "broll" / nome).is_file()
    janela = float(row["fim"]) - float(row["inicio"])
    motivo = motivo_encaixe(item, arquivo_existe, janela)
    if motivo is not None:
        raise SystemExit(f"encaixar: recusado ({motivo}) — slot n={n_slot}, sha1 {sha[:12]}")
    novo_src = 0.0 if src_start is None else float(src_start)
    if novo_src < 0 or motivo_encaixe(item, arquivo_existe, janela + novo_src) is not None:
        raise SystemExit(
            f"encaixar: recusado (duracao_incoerente) — src_start {novo_src:g} + janela {janela:g}s "
            f"não cabe no asset")
    row["arquivo"] = nome
    row["src_start"] = novo_src
    row["status"] = "ok"
    write_text(md, BP.render(rows, header))
    return {"ok": True, "arquivo": nome, "src_start": novo_src, "n": n_slot, "sha1": str(chave)}
