"""Regra: quando um famoso é NOMEADO pela primeira vez no vídeo, a foto dele desliza para a tela (o pop da receita).

Tudo determinístico: busca as frases de `content/assets/imagens/pessoas/_pessoas.json` nas palavras que REALMENTE tocam, na ordem de
reprodução; pega a 1ª ocorrência de cada pessoa; escolhe o melhor recorte PNG liberado pelo manifesto (licença/IA/sensível);
evita pops sobrepostos (adia até `max_shift_s` ou descarta com aviso). Famoso sem foto só gera aviso ("lista de compras").
"""
from __future__ import annotations

import re
from pathlib import Path

from core.atomicio import read_json
from core.paths import ASSETS_ROOT
from core.settings import domain_da_campanha
from core.texttokens import tok  # noqa: F401  (nome público histórico people.tok)
from factories.assets import api

# Nomes patcháveis pelos testes legados: a importação continua pela PORTA (api), e os módulos saem dela.
AS = api.schema  # people.AS == core.asset_schema (sai inteiro pela porta)
AM = api         # people.AM.load == api.load (manifest.load)
AMeta = api.meta  # people.AMeta.load == meta.load

REGISTRY = ASSETS_ROOT / "imagens" / "pessoas" / "_pessoas.json"


def dominio_da_campanha(c) -> str:
    """Domínio ativo da campanha do contexto do clipe (settings/campaigns.yaml `domains:`); sem campanha
    declarada = 'general' = sem filtro (Q5). Usado no filtro de domínio do pick de fotos/pops do split."""
    try:
        return domain_da_campanha(c.root)
    except (AttributeError, TypeError):
        return "general"


def filtrar_itens_dominio(itens: dict[str, dict], root: Path = ASSETS_ROOT, domain: str = "general") -> dict[str, dict]:
    """Filtra os itens do manifesto pelo domínio ativo (PRD asset-library-catalog F3): usa o índice do
    catálogo (sha1 -> domains/not_for, sem abrir sidecar) quando válido e `root` é a biblioteca global;
    item fora do índice cai no sidecar. `domain` ''/'general' = sem filtro (devolve `itens` sem copiar)."""
    if not domain or domain == "general":
        return itens
    index = api.catalog.load_index() if Path(root) == Path(api.catalog.ASSETS_ROOT) else None
    idx = api.catalog.itens_biblioteca(index) if index is not None else {}
    out: dict[str, dict] = {}
    for sha, it in itens.items():
        rec = idx.get(str(sha))
        if rec is None:
            m = AMeta.load(root / it["path"]) if it.get("path") else None
            rec = {**it, "visual": (m or {}).get("visual")}
        if AS.domain_ok(rec, domain):
            out[sha] = it
    return out


def load_registry(path: Path = REGISTRY) -> dict[str, dict]:
    return read_json(path)["pessoas"] if path.exists() else {}


def registro_efetivo(c) -> tuple[dict[str, dict], list[dict] | None]:
    """FONTE ÚNICA das pessoas de uma campanha, usada pelo pré-voo e pelo render: (registro filtrado pelos gatilhos, pessoas dos gatilhos).
    Sem `documentos/gatilhos.yaml` (ou sem pessoas) o registro vem completo e `pessoas_campanha` fica None/vazio (sem filtro)."""
    from factories.effects.api import carregar_gatilhos
    gatilhos = carregar_gatilhos(c.documento("gatilhos.yaml"))
    pessoas_campanha = gatilhos.pessoas if gatilhos else None
    base = load_registry()
    reg = filtrar_registro_por_pessoas(base, pessoas_campanha) if pessoas_campanha else base
    if pessoas_campanha:
        # Pessoa declarada nos gatilhos sem entrada no registro global (ex.: campanha nova,
        # registro ainda vazio) ganha entrada SINTÉTICA {nomes: [nome, *alias], pasta: None}:
        # o pré-voo passa a reconhecer nome falado/alias/overlay dessa pessoa (pop continua
        # sem foto, com aviso); sem isto, "Peter" falado nunca contava como referente.
        reg = dict(reg)
        conhecidos = {str(n).lower() for p in reg.values() for n in (p.get("nomes") or [])}
        for pe in pessoas_campanha:
            nome = str(pe.get("nome", "") or "").strip()
            aliases = [str(x).strip() for x in (pe.get("alias") or []) if str(x).strip()]
            if not nome or nome.lower() in conhecidos or any(al.lower() in conhecidos for al in aliases):
                continue
            pid = re.sub(r"[^a-z0-9]+", "-", nome.lower()).strip("-") or "pessoa"
            reg.setdefault(pid, {"nomes": [nome] + aliases, "pasta": None})
    return reg, pessoas_campanha


def pop_image(person: dict, itens: dict[str, dict], root: Path = ASSETS_ROOT, domain: str = "general") -> str | None:
    """Caminho relativo (a content/assets/) do recorte liberado da pessoa; None se não houver.
    `domain`: filtro de domínio (''/'general' = sem filtro): asset com `not_for` no domínio ativo é descartado."""
    if not person.get("pasta"):
        return None
    prefix = person["pasta"].rstrip("/") + "/recortes/"
    cands = []
    for it in itens.values():
        if AS.type_of(it) != "image" or not it["path"].startswith(prefix) or AM.usable(it):
            continue
        m = AMeta.load(root / it["path"])
        if m and AS.normalize_visual((m.get("visual") or {})).get("sensitive"):
            continue
        if domain and not AS.domain_ok({**it, "visual": (m or {}).get("visual")}, domain):
            continue
        cands.append(it["path"])
    return sorted(cands)[0] if cands else None


def pessoas_da_campanha(pessoas_campanha: list[dict] | None) -> set[str]:
    """Conjunto de nomes/apelidos declarados nos gatilhos da campanha (quem conta como pessoa)."""
    nomes: set[str] = set()
    if not pessoas_campanha:
        return nomes
    for pe in pessoas_campanha:
        nome = str(pe.get("nome", "") or "").strip()
        if nome:
            nomes.add(nome.lower())
        for al in pe.get("alias") or []:
            al = str(al).strip()
            if al:
                nomes.add(al.lower())
    return nomes


def filtrar_registro_por_pessoas(registry: dict[str, dict], pessoas_campanha: list[dict] | None) -> dict[str, dict]:
    """Filtra o registro de fotos para apenas as pessoas declaradas nos gatilhos da campanha."""
    alvos = pessoas_da_campanha(pessoas_campanha)
    if not alvos:
        return registry
    out: dict[str, dict] = {}
    for pid, p in registry.items():
        for n in p.get("nomes", []):
            if n.lower() in alvos:
                out[pid] = p
                break
    return out


def first_mentions(words: list[dict], segments: list[tuple[float, float]], registry: dict[str, dict]) -> list[tuple[float, str, str]]:
    """[(tempo de origem, id da pessoa, frase que bateu)] na ordem de reprodução, só a 1ª ocorrência de cada pessoa."""
    played = [w for a, b in segments for w in words if w["s"] >= a - 0.02 and w["e"] <= b + 0.1]
    toks = [tok(w["w"])[0] if tok(w["w"]) else "" for w in played]
    phrases = sorted(((tok(n), pid, n) for pid, p in registry.items() for n in p["nomes"]), key=lambda x: -len(x[0]))
    seen: dict[str, tuple[int, float, str, str]] = {}
    for k in range(len(played)):
        for ptoks, pid, name in phrases:
            if pid not in seen and ptoks and toks[k:k + len(ptoks)] == ptoks:
                seen[pid] = (k, played[k]["s"], pid, name)
    return [(t, pid, name) for _, t, pid, name in sorted(seen.values())]


def overlay_mentions(overlay: list[str], registry: dict[str, dict]) -> list[tuple[str, str]]:
    """Pessoas nomeadas no texto da tela (hook): contam como a 1ª aparição, antes da fala."""
    toks = tok(" ".join(overlay))
    out = []
    for pid, p in registry.items():
        for n in sorted(p["nomes"], key=lambda x: -len(tok(x))):
            nt = tok(n)
            if any(toks[k:k + len(nt)] == nt for k in range(len(toks))):
                out.append((pid, n))
                break
    return out


_HONORIFICOS = {"mr", "mrs", "ms", "miss", "dr", "doctor", "coach", "the", "st", "sir"}


def nomeado_na_fala(pid: str, falado: str, registry: dict[str, dict]) -> bool:
    """True se a fala nomeia `pid`: frase completa/alias como sequência de tokens, OU o
    primeiro nome ÚNICO no registro ("LeBron" sozinho nomeia LeBron James; dois "Paulo", não).
    Honorífico não é primeiro nome. Mesma régua do pronome no pré-voo — usada também pelo
    detector `tela_cita_quem_ninguem_fala`, que antes só casava o nome completo."""
    pessoa = registry.get(pid) or {}
    falado_toks = tok(falado)
    if not falado_toks:
        return False
    for n in pessoa.get("nomes") or []:
        nt = tok(str(n))
        if nt and any(falado_toks[k:k + len(nt)] == nt for k in range(len(falado_toks) - len(nt) + 1)):
            return True
    primeiros: dict[str, set[str]] = {}
    for outro_pid, p in registry.items():
        for n in p.get("nomes") or []:
            nt = tok(str(n))
            if len(nt) > 1 and nt[0] not in _HONORIFICOS:
                primeiros.setdefault(nt[0], set()).add(outro_pid)
    for n in pessoa.get("nomes") or []:
        nt = tok(str(n))
        if len(nt) > 1 and nt[0] not in _HONORIFICOS and nt[0] in falado_toks and primeiros.get(nt[0]) == {pid}:
            return True
    return False


def all_mentions(words: list[dict], segments: list[tuple[float, float]], registry: dict[str, dict]) -> list[tuple[float, str, str]]:
    """TODAS as vezes que um famoso é nomeado (ordem de reprodução), sem repetir a mesma pessoa em seguida: o split mostra a foto de quem
    está sendo falado naquele momento."""
    played = [w for a, b in segments for w in words if w["s"] >= a - 0.02 and w["e"] <= b + 0.1]
    toks = [tok(w["w"])[0] if tok(w["w"]) else "" for w in played]
    phrases = sorted(((tok(n), pid, n) for pid, p in registry.items() for n in p["nomes"]), key=lambda x: -len(x[0]))
    out, k = [], 0
    while k < len(played):
        hit = next(((len(pt), pid, n) for pt, pid, n in phrases if pt and toks[k:k + len(pt)] == pt), None)
        if hit:
            if not out or out[-1][1] != hit[1]:
                out.append((played[k]["s"], hit[1], hit[2]))
            k += hit[0]
        else:
            k += 1
    return out


def plan_pops(words: list[dict], tl, registry: dict[str, dict], itens: dict[str, dict], pop_cfg: dict,
              skip_files: set[str] = frozenset(), busy: list[tuple[float, float]] = (), max_shift_s: float = 1.0,
              overlay: list[str] = (), pessoas_campanha: list[dict] | None = None, domain: str = "general") -> tuple[list[dict], list[str]]:
    """Pops automáticos (tempos em segundos do vídeo FINAL) e avisos. `skip_files`: arquivos que já têm pop manual;
    `busy`: janelas (início, fim) já ocupadas por pops manuais.
    `pessoas_campanha`: nomes/declarações de pessoas dos gatilhos da campanha (sem arquivo -> AVISO, sem pop novo).
    `domain`: filtro de domínio do pick (''/'general' = sem filtro)."""
    pops, warns = [], []
    taken = list(busy)
    if pessoas_campanha is not None:
        antes = len(registry)
        registry = filtrar_registro_por_pessoas(registry, pessoas_campanha)
        if not registry and antes:
            warns.append("fx_sem_gatilhos: campanha sem fotos das pessoas declaradas nos gatilhos; sem pop de pessoa novo")
    ov = overlay_mentions(list(overlay), registry) if overlay else []
    events = [(0.7, pid, name) for pid, name in ov]                       # nome no texto da tela: aparece em ~0,7 s
    events += [(fin, pid, name) for src_t, pid, name in first_mentions(words, tl.segments, registry)
               if pid not in {p for p, _ in ov} and (fin := tl.to_final(src_t)) is not None]
    for fin, pid, name in events:
        rel = pop_image(registry[pid], itens, domain=domain)
        if rel is None:
            warns.append(f"famoso '{name}' ({pid}) citado em {fin:.1f}s sem foto liberada: sem pop (baixar/recortar uma)")
            continue
        if rel in skip_files:
            continue
        at, dur = max(0.0, fin - pop_cfg["lead_s"]), pop_cfg["duration_s"]
        clash = next((b for b in sorted(taken) if at < b[1] and b[0] < at + dur), None)
        if clash:
            if clash[1] + 0.15 - at > max_shift_s:
                warns.append(f"famoso '{name}' em {fin:.1f}s: outro pop ainda na tela, descartado")
                continue
            at = clash[1] + 0.15
        taken.append((at, at + dur))
        pops.append({"file": "{assets}/" + rel, "at": round(at, 3), "duration": pop_cfg["duration_s"], "side": pop_cfg["side"],
                     "height": pop_cfg["height"], "y": pop_cfg["y"], "person": pid, "said": name})
    return pops, warns


def plan_pops_da_campanha(c, words: list[dict], tl, pop_cfg: dict, skip_files: set[str] = frozenset(),
                          busy: list[tuple[float, float]] = (), overlay: list[str] = ()) -> tuple[list[dict], list[str]]:
    """`plan_pops` com o registro e as pessoas da campanha (mesma fonte do pré-voo), com os itens do
    manifesto já filtrados pelo domínio da campanha do contexto do clipe. Usado pelo render."""
    reg, pc = registro_efetivo(c)
    dom = dominio_da_campanha(c)
    itens = filtrar_itens_dominio(AM.load(ASSETS_ROOT), ASSETS_ROOT, dom)
    return plan_pops(words, tl, reg, itens, pop_cfg, skip_files, busy, overlay=overlay, pessoas_campanha=pc)


def plan_photos_da_campanha(c, words: list[dict], tl, layout: dict, overlay: list[str] = ()) -> tuple[list[dict], list[str]]:
    """`plan_photos` com o registro e as pessoas da campanha, com os itens do manifesto já filtrados pelo
    domínio da campanha do contexto do clipe. Usado pelo pré-voo E pelo render (mesmo plano)."""
    reg, pc = registro_efetivo(c)
    dom = dominio_da_campanha(c)
    itens = filtrar_itens_dominio(AM.load(ASSETS_ROOT), ASSETS_ROOT, dom)
    return plan_photos(words, tl, reg, itens, layout, overlay, root=ASSETS_ROOT, pessoas_campanha=pc)


def famosos_nao_declarados(c, words: list[dict], tl, overlay: list[str] = ()) -> list[str]:
    """Ids de famosos do registro geral que são NOMEADOS (fala que toca ou texto de tela) mas não estão nos gatilhos da campanha:
    o plano não lhes dá foto/pop (a campanha manda em quem conta como pessoa), então o pré-voo os aponta para a regra
    "famoso nomeado ganha foto" não falhar em silêncio. Sem gatilhos declarados, nada a apontar."""
    efetivo, pc = registro_efetivo(c)
    if not pc:
        return []
    base = load_registry()
    citados = {pid for _, pid, _ in all_mentions(words, tl.segments, base)} | {pid for pid, _ in overlay_mentions(list(overlay), base)}
    return sorted(citados - set(efetivo))


def cover_images(person: dict, itens: dict[str, dict], root: Path = ASSETS_ROOT, domain: str = "general") -> list[str]:
    """Fotos inteiras (não recortes) liberadas da pessoa para a metade de baixo do split, melhores primeiro:
    manifesto visual preenchido, sem sensível, <= 2 pessoas, sem multidão; retrato/rosto antes de cena.
    `domain`: filtro de domínio (''/'general' = sem filtro)."""
    if not person.get("pasta"):
        return []
    prefix = person["pasta"].rstrip("/") + "/"
    scored = []
    for it in itens.values():
        if AS.type_of(it) != "image" or not it["path"].startswith(prefix) or "/recortes/" in it["path"] or AM.usable(it):
            continue
        m = AMeta.load(root / it["path"])
        v = AS.normalize_visual((m or {}).get("visual")) if m else {}
        if not v or v.get("sensitive") or (v.get("people_count") if isinstance(v.get("people_count"), int) else 9) > 2 or {"crowd", "group", "drawing"} & set(v.get("tags", [])):
            continue
        if domain and not AS.domain_ok({**it, "visual": v}, domain):
            continue
        rank = (0 if "portrait" in v["tags"] else 1, 0 if v.get("people_count") == 1 else 1, it["path"])
        scored.append((rank, it["path"]))
    return [p for _, p in sorted(scored)]


def _entry(rel: str, root: Path, start: float, end: float, person: str, why: str) -> dict:
    v = AS.normalize_visual(AMeta.load(root / rel)["visual"])
    return {"file": "{assets}/" + rel, "fit": "cover", "focus_x": v["focus"]["x"], "focus_y": v["focus"]["y"],
            "start": round(start, 3), "end": round(end, 3), "person": person, "why": why}


def plan_photos(words: list[dict], tl, registry: dict[str, dict], itens: dict[str, dict], layout: dict, overlay: list[str] = (),
                root: Path = ASSETS_ROOT, pessoas_campanha: list[dict] | None = None, domain: str = "general") -> tuple[list[dict], list[str]]:
    """Fotos da metade de baixo do split, determinístico: a foto de cada famoso entra quando ele é NOMEADO (texto de tela = desde o 0 s),
    a 1ª ocupa o início, cada foto fica >= min_hold_s e, se passar de max_hold_s, troca por outra foto da mesma pessoa.
    `pessoas_campanha`: nomes das pessoas dos gatilhos da campanha (sem arquivo -> AVISO, sem foto nova).
    `domain`: filtro de domínio do pick (''/'general' = sem filtro).
    Sem famoso com foto: foto genérica de boxe (tags de `fallback_q`) com aviso. Devolve (entradas em segundos FINAIS, avisos)."""
    warns: list[str] = []
    if pessoas_campanha is not None:
        antes = len(registry)
        registry = filtrar_registro_por_pessoas(registry, pessoas_campanha)
        if not registry and antes:
            warns.append("fx_sem_gatilhos: campanha sem fotos das pessoas declaradas nos gatilhos; sem foto de pessoa nova")
    events = [(0.0, pid, n) for pid, n in overlay_mentions(list(overlay), registry)]
    for src_t, pid, n in all_mentions(words, tl.segments, registry):
        fin = tl.to_final(src_t)
        if fin is not None:
            events.append((fin, pid, n))
    events.sort()
    dedup: list[tuple[float, str, str]] = []
    for e in events:                                           # mesma pessoa em sequência não troca de foto
        if not dedup or dedup[-1][1] != e[1]:
            dedup.append(e)
    events = dedup
    usable_ev = []
    warned: set[str] = set()
    for fin, pid, n in events:
        imgs = cover_images(registry[pid], itens, root, domain=domain)
        if imgs:
            usable_ev.append((fin, pid, imgs))
        elif pid not in warned:
            warned.add(pid)
            warns.append(f"famoso '{n}' ({pid}) sem foto inteira liberada para o split")
    dur = tl.final_dur
    out: list[dict] = []
    if not usable_ev:
        q = AMeta.terms(" ".join(layout.get("fallback_q", ["fight", "ring"])))
        max_hold = layout.get("max_hold_s", 8.0)
        n = max(1, int(-(-dur // max_hold)))
        res = [r for r in AMeta.find(root, itens, q, folder="imagens/pessoas", exclude=set(), limit=n, domain=domain) if r[0] > 0]
        if not res:
            return [], warns + ["nenhum famoso com foto e nenhuma foto genérica de boxe: use a receita standard"]
        warns.append(f"nenhum famoso citado com foto: {len(res)} foto(s) GENÉRICA(S) de boxe; relevância fraca")
        step = dur / len(res)
        return [_entry(r[1], root, k * step, (k + 1) * step, "generica", "fallback") for k, r in enumerate(res)], warns
    min_hold, max_hold = layout["min_hold_s"], layout.get("max_hold_s", 8.0)
    spans: list[tuple[float, float, str, list[str]]] = []
    for k, (fin, pid, imgs) in enumerate(usable_ev):
        start = 0.0 if k == 0 else fin
        end = usable_ev[k + 1][0] if k + 1 < len(usable_ev) else dur
        if spans and start - spans[-1][0] < min_hold:                 # a foto anterior ficaria curta demais: absorve
            warns.append(f"foto de {pid} em {start:.1f}s ficaria < {min_hold}s: descartada")
            spans[-1] = (spans[-1][0], end, spans[-1][2], spans[-1][3])
            continue
        spans.append((start, end, pid, imgs))
    for k, (a, b, pid, imgs) in enumerate(spans):
        spans[k] = (a, b, pid, imgs)
    for a, b, pid, imgs in spans:
        n_chunks = max(1, int(-(-(b - a) // max_hold))) if len(imgs) > 1 else 1
        step = (b - a) / n_chunks
        for c in range(n_chunks):
            out.append(_entry(imgs[c % len(imgs)], root, a + c * step, a + (c + 1) * step, pid, "nomeado" if c == 0 else "rodizio"))
    return out, warns
