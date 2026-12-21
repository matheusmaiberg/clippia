"""Reaproveitamento da biblioteca de B-roll (PRD swarm-simplificacao §7.6.1 + PRD broll-biblioteca). Índice SÓ LEITURA, em memória; não baixa nada.

`build_index(campaign_root)` é adapter sobre a projeção do catálogo (`factories.assets.api.projection`, RF1):
varre `assets/<ep>/_manifest/` da campanha (manifesto lido pela porta única, RF6) + sidecars legados de
`cortes/*/assets/_manifest/*.meta.json` e soma os vídeos do catálogo/biblioteca que a varredura não vê (P1) —
o universo ranqueável passa a cobrir o resolvível. `rank(ponto, indice, usados)` ordena por `busca`+palavra-âncora
(RF4) e escolhe `src_start` por janela livre. O mesmo arquivo serve a vários clipes (sem penalidade entre clipes);
repetir o mesmo trecho DENTRO do mesmo clipe é penalizado. Asset marcado como IA ou sem arquivo é ignorado;
`preencher` só promove a `ok` quem tem proveniência revisada (RF3), o resto vira sugestão na linha.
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


def _visual_com_conteudo(v: dict) -> bool:
    """Visual NORMALIZADO com algo ranqueável (description/tags/objects/people não-vazios)."""
    return bool(str(v.get("description") or "").strip() or v.get("tags")
                or v.get("objects") or v.get("people"))


_LISTAS_VISUAL = ("tags", "objects", "people", "domains", "not_for", "pairs_with",
                  "hook_lines", "text_in_image", "tone")


def _merge_visuals(v_manif: dict, v_side: dict) -> dict:
    """Merge manifesto × sidecar legado (espelho de `catalog._merge_visual`/`_merge_sidecar_ep`):
    visual rico vence vazio, listas UNEM, escalares vazios do manifesto são preenchidos pelo
    sidecar — nunca first-wins cego (manifesto vazio sombreando sidecar rico era o bug P1)."""
    vm = AS.normalize_visual(v_manif or {})
    vs = AS.normalize_visual(v_side or {})
    if not _visual_com_conteudo(vm):
        return vs
    if not _visual_com_conteudo(vs):
        return vm
    out = dict(vm)
    for k in _LISTAS_VISUAL:
        uniao: list = []
        for x in list(vm.get(k) or []) + list(vs.get(k) or []):
            if x not in uniao:
                uniao.append(x)
        out[k] = uniao
    wins: list[dict] = []
    for w in list(vm.get("windows") or []) + list(vs.get("windows") or []):
        if w not in wins:
            wins.append(w)
    out["windows"] = wins
    for k, val in vs.items():
        if k in _LISTAS_VISUAL or k in ("windows", "focus", "people_count"):
            continue
        if out.get(k) in ("", None) and val not in ("", None):
            out[k] = val
    return out


def _merge_meta_episodio(meta_manif: dict, sidecar: dict) -> dict:
    """Meta do item de manifesto mesclada com o sidecar `.meta.json` legado (quando existe):
    visual via `_merge_visuals`; defaults por chave (manifesto vence quando presente —
    inclusive `ai_generated=False`); technical do manifesto, lacunas do sidecar."""
    sc = AS.normalize_video_meta(sidecar or {})
    visual = _merge_visuals((meta_manif or {}).get("visual") or {}, sc.get("visual") or {})
    defaults = dict(sc.get("defaults") or {})
    for k, v in ((meta_manif or {}).get("defaults") or {}).items():
        if v is not None:
            defaults[k] = v
    tech = dict(sc.get("technical") or {})
    for k, v in ((meta_manif or {}).get("technical") or {}).items():
        if v is not None:
            tech[k] = v
    return {"visual": visual, "defaults": defaults, "technical": tech}


def _flags(meta: dict) -> dict:
    """Proveniência do item para o gate único de promoção (RF2/RF3): revisado = `visual.read_by`
    no formato "<modelo> YYYY-MM-DD" válido (texto-livre forjável não promove — P2);
    sensitive = `visual.sensitive` não-vazio; resto vem de `defaults`."""
    norm = AS.normalize_video_meta(meta)
    df = norm.get("defaults") or {}
    v = norm.get("visual") or {}
    return {"revisado": AS.read_by_valido(v.get("read_by")),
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
    flags = _flags(meta)
    jan = (AS.normalize_video_meta(meta).get("visual") or {}).get("windows") or []
    if d is None:
        flags["dur_desconhecida"] = True   # R1 do PRD: sem duração o rank aceita, mas sinalizado
    try:
        caminho = str(arquivo.resolve())
    except (OSError, RuntimeError):
        caminho = str(arquivo)
    return {"arquivo": ref, "nome": arquivo.name, "dur_s": d, "termos": termos, "origem": origem,
            "flags": flags, "windows": jan, "_caminho": caminho}


def build_index(campaign_root: Path, domain: str | None = None, *, catalog_sources: dict | None = None) -> list[dict]:
    """Lista `{arquivo (asset:<sha12> ou caminho), nome, dur_s, termos{termo: peso}, origem, flags}`. Duplicatas (mesmo sha) contam uma vez.

    `domain`: filtro de domínio (PRD asset-library-catalog F3) aplicado na montagem do índice — None =
    resolve pela campanha dona de `campaign_root` (settings/campaigns.yaml `domains:`); fora das raízes ou
    sem declaração = 'general' = sem filtro. Asset com `not_for` no domínio ativo é descartado; asset sem
    `domains` (não classificado) serve pra tudo.

    Projeção do catálogo (RF1): além da varredura da campanha/sidecars legados, entra o resultado de
    `assets.api.projection` (catálogo global + biblioteca, com `duration_s` em memória). Sem
    `catalog_sources`, a projeção usa as fontes configuradas (settings) — mas só quando `campaign_root`
    está sob uma das raízes de campanha (`roots()`: saida + legado, o mesmo universo de `Campaign.find`);
    fixture tmp fora das raízes não puxa a biblioteca real do usuário e degrada COM AVISO nomeado.
    `catalog_sources` explícito (mesmo dict de `catalog.build`) força a projeção — e falha nomeada se ela quebrar."""
    from core.settings import domain_da_campanha
    from core.settings import load as settings
    s = settings()
    if domain is None:
        domain = domain_da_campanha(campaign_root)
    manif = s.naming.clipes["manifesto"]
    out: list[dict] = []
    vistos: set[str] = set()
    vistos_cam: set[str] = set()

    def add(it: dict | None) -> None:
        # Dedup por ref E por caminho resolvido: sidecar legado sem sha1 gera ref=caminho e o mesmo
        # arquivo pode reaparecer como `asset:<sha12>` pela projeção (M4 da revisão).
        if not it:
            return
        cam = str(it.get("_caminho") or "")
        if it["arquivo"] in vistos or (cam and cam in vistos_cam):
            return
        vistos.add(it["arquivo"])
        if cam:
            vistos_cam.add(cam)
        out.append(it)

    assets = campaign_root / s.paths.pastas["assets"]
    if assets.is_dir():
        for ep in sorted(d for d in assets.iterdir() if d.is_dir()):
            mdir = ep / manif
            itens = api.episode_manifest(mdir / "manifesto.json").get("items") or {}
            for sha, it in itens.items():
                arq = (it or {}).get("file")
                if not arq:
                    continue
                f = ep / "broll" / arq
                # Formato novo: visual/defaults embutidos no item do manifesto. O sidecar
                # .meta.json legado, quando existe, MESCLA (P1: rico vence vazio, listas unem —
                # manifesto vazio não sombreia sidecar rico, como em catalog._merge_sidecar_ep).
                meta_manif = {"visual": (it or {}).get("visual") or {},
                              "defaults": (it or {}).get("defaults") or {},
                              "technical": {"duration_s": (it or {}).get("duration_s"),
                                            "width": (it or {}).get("width"), "height": (it or {}).get("height"),
                                            "sha1": str(sha)}}
                meta = _merge_meta_episodio(meta_manif, _jl(mdir / f"{arq}.meta.json"))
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
    # Projeção do catálogo (RF1): vídeos da biblioteca global / de outras campanhas que a varredura
    # acima não vê mas a renderização resolve (P1). Dedup por sha já feita; ordem: campanha/sidecars
    # primeiro (meta mais rica no manifesto), projeção completa o resto.
    explicita = catalog_sources is not None
    usar_proj = explicita
    if not usar_proj:
        try:
            from core.paths import roots
            alvo = Path(campaign_root).resolve()
            usar_proj = any(alvo.is_relative_to(Path(r).resolve()) for r in roots())
        except (OSError, RuntimeError, ValueError, AttributeError) as e:
            print(f"aviso: projeção do catálogo ignorada — não deu para conferir roots() ({e}); "
                  "índice só da varredura da campanha")
            usar_proj = False
        else:
            if not usar_proj:
                print(f"aviso: projeção do catálogo ignorada — campanha fora de roots.saida/roots.legado "
                      f"({campaign_root}); índice só da varredura da campanha")
    if usar_proj:
        try:
            proj = api.projection(catalog_sources)
        except (OSError, ValueError, KeyError, SystemExit) as e:
            if explicita:
                raise SystemExit(f"projeção do catálogo falhou com catalog_sources explícito: {e}") from e
            print(f"aviso: projeção do catálogo falhou ({e}); índice segue só com a varredura da campanha")
            proj = []
        for p in proj:
            if not AS.domain_ok({"domains": p.get("domains"), "not_for": p.get("not_for"),
                                  "visual": p.get("visual")}, domain):
                continue
            meta = {"visual": p.get("visual") or {},
                    "defaults": {"license": p.get("license"), "ai_generated": p.get("ai_generated")},
                    "technical": {"duration_s": p.get("duration_s"), "sha1": p.get("sha1")}}
            add(_item(p["caminho"], str(p["sha1"]), p.get("duration_s"), meta,
                      list(p.get("tags") or []) + [p.get("notes") or ""], p.get("origem") or "biblioteca"))
    return out


def _janela(item: dict, need: float, usados: list[dict]) -> tuple[float, bool]:
    """-> (src_start, livre). Primeira janela [s, s+need] do arquivo que não cruza trecho já usado DESTE clipe com o mesmo arquivo.

    P5: com `visual.windows` no item, a PRIMEIRA janela declarada que caiba no trecho pedido
    e esteja livre vence (passos de `need` a partir do início da janela); sem janela cabível,
    cai no comportamento legado (varredura a partir de 0.0, byte a byte)."""
    d = item["dur_s"]
    ocupadas = [(float(u["src_start"]), float(u["src_start"]) + float(u["dur"])) for u in usados if u["arquivo"] == item["arquivo"]]
    for w in item.get("windows") or []:
        try:
            ws, we = float(w["start_s"]), float(w["end_s"])
        except (TypeError, ValueError, KeyError):
            continue
        if we - ws < need - 1e-6 or (d is not None and we > d + 1e-6):
            continue
        s = ws
        while s + need <= we + 1e-6:
            if not any(s < b and a < s + need for a, b in ocupadas):
                return round(s, 2), True
            s += need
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
