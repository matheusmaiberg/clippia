"""Reaproveitamento da biblioteca de B-roll (PRD swarm-simplificacao §7.6.1). Índice SÓ LEITURA, em memória; não baixa nada.

`build_index(campaign_root)` varre `assets/<ep>/_manifest/` (manifesto + sidecars) e `cortes/*/assets/_manifest/*.meta.json`.
`rank(ponto, indice, usados)` ordena por palavra-chave e escolhe `src_start` por janela livre do arquivo. O mesmo arquivo serve a vários clipes
(sem penalidade entre clipes); repetir o mesmo trecho DENTRO do mesmo clipe é penalizado. Asset marcado como IA ou sem arquivo é ignorado.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

from factories.assets import api

AS = api.schema  # core.asset_schema sai inteiro pela porta da factory assets

LIMIAR = 2.0
PENALIDADE_REPETICAO = 3.0
_STOP = frozenset("the and for with from that this his her was are you your but not out off into over about they them have has had its "
                  "que com para uma uns por dos das nos nas como mais mas foi sao ele ela video clip broll mp4 webm short".split())


def tokens(txt: str) -> list[str]:
    """Termos de busca (minúsculas, sem acento). Dígitos: token só-número comum sai, mas ano
    (4 dígitos, ex.: `2012`) fica — senão "luta de 2012" ≈ "luta de 2024" no ranking (RF4/P4)."""
    s = unicodedata.normalize("NFKD", str(txt or "").lower())
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return [t for t in re.findall(r"[a-z0-9]+", s)
            if len(t) >= 3 and t not in _STOP and not (t.isdigit() and len(t) != 4)]


def _jl(p: Path) -> dict:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _termos_do_meta(meta: dict, extra: list[str]) -> dict[str, float]:
    """Termo -> peso: tags/objects/people 2, resto 1 (campos do sidecar em inglês, v2)."""
    v = AS.normalize_visual((meta or {}).get("visual"))
    out: dict[str, float] = {}
    forte = list(v.get("tags") or []) + list(v.get("objects") or []) + list(v.get("people") or [])
    fraco = [v.get("description", ""), v.get("scene", ""), v.get("framing", "")] + extra
    for fonte, peso in ((fraco, 1.0), (forte, 2.0)):
        for s in fonte:
            for t in tokens(s):
                out[t] = max(out.get(t, 0.0), peso)
    return out


def _flags(meta: dict) -> dict:
    """Proveniência do item para o gate único de promoção (RF2/RF3): revisado = `visual.read_by`
    preenchido; sensitive = `visual.sensitive` não-vazio; resto vem de `defaults`."""
    norm = AS.normalize_video_meta(meta)
    df = norm.get("defaults") or {}
    v = norm.get("visual") or {}
    return {"revisado": bool(str(v.get("read_by") or "").strip()),
            "sensitive": bool(str(v.get("sensitive") or "").strip()),
            "ai_generated": df.get("ai_generated"),
            "licenca": df.get("license")}


def _promovivel(item: dict) -> bool:
    """RF3: só promove a `ok` quem passa em `usable()` (licença conhecida + não-IA confirmado)
    E está revisado E não é sensitive. Item sem flags (montado à mão fora de `_item`) = não promove."""
    flags = item.get("flags") if isinstance(item, dict) else None
    if not flags:
        return False
    if api.usable({"license": flags.get("licenca"), "ai_generated": flags.get("ai_generated"),
                   "missing": False}):
        return False
    return bool(flags.get("revisado")) and not flags.get("sensitive")


def _item(arquivo: Path, sha1: str, dur, meta: dict, extra: list[str], origem: str) -> dict | None:
    if not arquivo.is_file() or (AS.normalize_video_meta(meta).get("defaults") or {}).get("ai_generated") is True:
        return None
    ref = f"asset:{sha1[:12]}" if sha1 else str(arquivo)
    termos = _termos_do_meta(meta, extra + [arquivo.stem])
    try:
        d = float(dur) if dur is not None else None
    except (TypeError, ValueError):
        d = None
    return {"arquivo": ref, "nome": arquivo.name, "dur_s": d, "termos": termos, "origem": origem,
            "flags": _flags(meta)}


def build_index(campaign_root: Path, domain: str | None = None) -> list[dict]:
    """Lista `{arquivo (asset:<sha12> ou caminho), nome, dur_s, termos{termo: peso}, origem}`. Duplicatas (mesmo sha) contam uma vez.

    `domain`: filtro de domínio (PRD asset-library-catalog F3) aplicado na montagem do índice — None =
    resolve pela campanha dona de `campaign_root` (settings/campaigns.yaml `domains:`); fora das raízes ou
    sem declaração = 'general' = sem filtro. Asset com `not_for` no domínio ativo é descartado; asset sem
    `domains` (não classificado) serve pra tudo."""
    from core.settings import domain_da_campanha
    from core.settings import load as settings
    s = settings()
    if domain is None:
        domain = domain_da_campanha(campaign_root)
    manif = s.naming.clipes["manifesto"]
    out: list[dict] = []
    vistos: set[str] = set()

    def add(it: dict | None) -> None:
        if it and it["arquivo"] not in vistos:
            vistos.add(it["arquivo"])
            out.append(it)

    assets = campaign_root / s.paths.pastas["assets"]
    if assets.is_dir():
        for ep in sorted(d for d in assets.iterdir() if d.is_dir()):
            mdir = ep / manif
            itens = AS.normalize_episode_manifest(_jl(mdir / "manifesto.json")).get("items") or {}
            for sha, it in itens.items():
                arq = (it or {}).get("file")
                if not arq:
                    continue
                f = ep / "broll" / arq
                # Formato novo: visual/defaults embutidos no item do manifesto (sem sidecar).
                # Fallback ao .meta.json legado para assets ainda não migrados.
                if (it or {}).get("visual") or (it or {}).get("defaults"):
                    meta = {"visual": (it or {}).get("visual") or {},
                            "defaults": (it or {}).get("defaults") or {},
                            "technical": {"duration_s": (it or {}).get("duration_s"),
                                          "width": (it or {}).get("width"), "height": (it or {}).get("height"),
                                          "sha1": str(sha)}}
                else:
                    meta = _jl(mdir / f"{arq}.meta.json")
                if not AS.domain_ok({**(it or {}), "visual": AS.normalize_video_meta(meta).get("visual")}, domain):
                    continue
                tech = AS.normalize_video_meta(meta).get("technical") or {}
                add(_item(f, str(sha), it.get("duration_s") or tech.get("duration_s"), meta,
                          [it.get("note", ""), it.get("title", "")], f"assets/{ep.name}"))
            for sc in sorted(mdir.glob("*.meta.json")) if mdir.is_dir() else []:
                meta = AS.normalize_video_meta(_jl(sc))
                if not AS.domain_ok({"visual": meta.get("visual")}, domain):
                    continue
                f = ep / "broll" / sc.name[:-len(".meta.json")]
                tech = meta.get("technical") or {}
                add(_item(f, str(tech.get("sha1") or ""), tech.get("duration_s"), meta, [], f"assets/{ep.name}"))
    cortes = campaign_root / s.paths.pastas["cortes"]
    if cortes.is_dir():
        for clip in sorted(d for d in cortes.iterdir() if d.is_dir()):
            mdir = clip / s.naming.clipes["assets"] / manif
            for sc in sorted(mdir.glob("*.meta.json")) if mdir.is_dir() else []:
                meta = AS.normalize_video_meta(_jl(sc))
                if not AS.domain_ok({"visual": meta.get("visual")}, domain):
                    continue
                tech = meta.get("technical") or {}
                add(_item(clip / s.naming.clipes["assets"] / sc.name[:-len(".meta.json")], str(tech.get("sha1") or ""), tech.get("duration_s"), meta, [], f"cortes/{clip.name}"))
    return out


def _janela(item: dict, need: float, usados: list[dict]) -> tuple[float, bool]:
    """-> (src_start, livre). Primeira janela [s, s+need] do arquivo que não cruza trecho já usado DESTE clipe com o mesmo arquivo."""
    d = item["dur_s"]
    ocupadas = [(float(u["src_start"]), float(u["src_start"]) + float(u["dur"])) for u in usados if u["arquivo"] == item["arquivo"]]
    limite = max(0.0, (d if d else need) - need)
    s = 0.0
    while s <= limite + 1e-6:
        if not any(s < b and a < s + need for a, b in ocupadas):
            return round(s, 2), True
        s += need
    return 0.0, False


def rank(ponto: dict, indice: list[dict], usados: list[dict] | None = None, limiar: float = LIMIAR, top: int = 3) -> list[dict]:
    """Candidatos `{arquivo, src_start, score, origem, nome}` (melhor primeiro) para `ponto` = {palavra, mostrar, busca, inicio, fim}.
    Só entra arquivo com `dur_s` >= duração do ponto (desconhecida = aceita) e nota >= `limiar`. `usados` = itens já escolhidos NESTE clipe."""
    need = max(0.1, float(ponto["fim"]) - float(ponto["inicio"]))
    # RF4: score = `busca` (EN) + palavra-âncora; `mostrar` (PT, texto de tela) NÃO entra.
    q = {t: (2.0 if t in tokens(ponto.get("palavra", "")) else 1.0) for t in tokens(" ".join(str(ponto.get(k, "")) for k in ("palavra", "busca")))}
    out = []
    for it in indice:
        if it["dur_s"] is not None and it["dur_s"] + 1e-6 < need:
            continue
        sc = sum(w * it["termos"][t] / 2.0 for t, w in q.items() if t in it["termos"])
        if sc < limiar:
            continue
        src, livre = _janela(it, need, usados or [])
        if not livre:
            sc -= PENALIDADE_REPETICAO
        if sc < limiar:
            continue
        out.append({"arquivo": it["arquivo"], "src_start": src, "score": round(sc, 2), "origem": it["origem"], "nome": it["nome"], "livre": livre,
                    "flags": it.get("flags")})
    out.sort(key=lambda c: (-c["score"], c["arquivo"]))
    return out[:top]


def preencher(rows: list[dict], indice: list[dict], limiar: float = LIMIAR) -> int:
    """Preenche linhas `pendente` (sem arquivo) com o melhor candidato da biblioteca; devolve quantas PROMOVEU a `ok`.
    Linhas `ok`/`sem_material` não mudam, mas as `ok` contam como já usadas no clipe.

    RF3 (gate único): só promove quem passa em `_promovivel` (usable() + revisado + não-sensitive),
    preferindo o melhor candidato promovível mesmo se um não-revisado pontuar mais. Sem promovível,
    a linha segue `pendente` e o melhor candidato vira `row["sugestao"]` (score/origem/flags no retorno,
    nunca gravado no `.md` — o `render` de broll_plan só conhece as colunas da tabela)."""
    usados = [{"arquivo": r["arquivo"], "src_start": r["src_start"] or 0.0, "dur": r["fim"] - r["inicio"]} for r in rows if r["status"] == "ok" and r.get("arquivo")]
    por_arquivo = {it["arquivo"]: it for it in indice}
    n = 0
    for r in rows:
        if r["status"] != "pendente" or r.get("arquivo"):
            continue
        cands = rank(r, indice, usados, limiar, top=max(3, len(indice)))
        if not cands:
            continue
        c = next((c for c in cands if _promovivel(por_arquivo.get(c["arquivo"]) or {})), None)
        if c is None:
            r["sugestao"] = {k: cands[0].get(k) for k in ("arquivo", "src_start", "score", "origem", "nome", "flags")}
            continue
        r.pop("sugestao", None)
        r["arquivo"], r["src_start"], r["status"] = c["arquivo"], c["src_start"], "ok"
        usados.append({"arquivo": c["arquivo"], "src_start": c["src_start"], "dur": r["fim"] - r["inicio"]})
        n += 1
    return n
