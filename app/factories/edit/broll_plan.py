"""Plano de B-roll por clipe (`_fontes/<v>/broll.md`): parse, render e consumo. Puro (só lê o próprio `.md`; a existência de arquivo vem de `existe`).

Formato (PRD swarm-simplificacao §7.6): cabeçalho livre + UMA tabela fixa de 9 colunas. O código lê só a tabela.
`início`/`fim` em segundos do clipe FINAL (2 casas); `arquivo` = nome em `cortes/<clipe>/assets/` ou `asset:<sha12>` (biblioteca); `—` = vazio;
`status` ∈ pendente | ok | sem_material. Linha fora do formato = `PlanoInvalido` com o número da linha.
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Callable

COLUNAS = ("n", "início", "fim", "palavra", "o que mostrar", "busca", "arquivo", "src_start", "status")
STATUS = ("pendente", "ok", "sem_material")
VAZIO = "—"
NOME = "broll.md"


class PlanoInvalido(ValueError):
    """`broll.md` ilegível. `linha` é o número (1-based) da linha do arquivo."""

    def __init__(self, msg: str, linha: int):
        super().__init__(f"{NOME} linha {linha}: {msg}")
        self.linha = linha


def path(clip_folder: Path, version: str) -> Path:
    """`_fontes/<v>/broll.md` (porta única de caminhos: `cliplayout.artifact`)."""
    from core.cliplayout import artifact
    return artifact(clip_folder, "", version, NOME)


def _cells(line: str) -> list[str]:
    s = line.strip()
    s = s[1:] if s.startswith("|") else s
    s = s[:-1] if s.endswith("|") else s
    return [c.strip() for c in s.split("|")]


def _num(txt: str, campo: str, linha: int, vazio_ok: bool = False) -> float | None:
    if txt == VAZIO and vazio_ok:
        return None
    try:
        v = float(txt)
    except ValueError:
        raise PlanoInvalido(f"`{campo}` = {txt!r} não é número", linha) from None
    if v != v or v in (float("inf"), float("-inf")) or v < 0:
        raise PlanoInvalido(f"`{campo}` = {txt!r} fora do intervalo", linha)
    return v


def parse_doc(text: str) -> tuple[str, list[dict]]:
    """-> (cabeçalho livre, linhas). Sem tabela = `PlanoInvalido`."""
    lines = text.replace("\r\n", "\n").split("\n")
    ini = next((i for i, ln in enumerate(lines) if ln.lstrip().startswith("|")), None)
    if ini is None:
        raise PlanoInvalido("sem a tabela de pontos (cabeçalho `| n | início | fim | ...`)", 1)
    if tuple(_cells(lines[ini])) != COLUNAS:
        raise PlanoInvalido(f"cabeçalho da tabela deve ser {' | '.join(COLUNAS)}", ini + 1)
    if ini + 1 >= len(lines) or not set(lines[ini + 1].replace("|", "").strip()) <= set("-: ") or "-" not in lines[ini + 1]:
        raise PlanoInvalido("falta a linha separadora (`|---|---|...`)", ini + 2)
    rows: list[dict] = []
    for k in range(ini + 2, len(lines)):
        ln = lines[k]
        if not ln.strip():
            if any(x.lstrip().startswith("|") for x in lines[k + 1:]):
                raise PlanoInvalido("linha em branco no meio da tabela", k + 1)
            continue
        if not ln.lstrip().startswith("|"):
            raise PlanoInvalido("texto solto dentro da tabela (só linhas `| ... |`)", k + 1)
        c = _cells(ln)
        if len(c) != len(COLUNAS):
            raise PlanoInvalido(f"{len(c)} colunas; esperava {len(COLUNAS)}", k + 1)
        n_txt, ini_txt, fim_txt, palavra, mostrar, busca, arq, src, status = c
        if not n_txt.isdigit():
            raise PlanoInvalido(f"`n` = {n_txt!r} não é inteiro", k + 1)
        if status not in STATUS:
            raise PlanoInvalido(f"`status` = {status!r}; use {' | '.join(STATUS)}", k + 1)
        t0, t1 = _num(ini_txt, "início", k + 1), _num(fim_txt, "fim", k + 1)
        if t1 <= t0:
            raise PlanoInvalido(f"`fim` ({t1:g}) deve ser maior que `início` ({t0:g})", k + 1)
        s0 = _num(src, "src_start", k + 1, vazio_ok=True)
        arquivo = None if arq in ("", VAZIO) else arq
        if status == "ok" and (arquivo is None or s0 is None):
            raise PlanoInvalido("status `ok` exige `arquivo` e `src_start`", k + 1)
        rows.append({"n": int(n_txt), "inicio": t0, "fim": t1, "palavra": palavra, "mostrar": mostrar, "busca": busca,
                     "arquivo": arquivo, "src_start": s0, "status": status, "linha": k + 1})
    if not rows:
        raise PlanoInvalido("tabela sem nenhum ponto", ini + 3)
    return "\n".join(lines[:ini]).rstrip("\n"), rows


def parse(text: str) -> list[dict]:
    return parse_doc(text)[1]


def _cel(x: str) -> str:
    x = " ".join(str(x or "").replace("|", "/").split())
    return x or VAZIO


def render(rows: list[dict], header: str = "") -> str:
    """Tabela fixa (+ cabeçalho livre). `parse_doc(render(...))` devolve as mesmas linhas e o mesmo cabeçalho; `render` é idempotente."""
    out = [header.rstrip("\n"), ""] if header.strip() else []
    out.append("| " + " | ".join(COLUNAS) + " |")
    out.append("|" + "---|" * len(COLUNAS))
    for i, r in enumerate(rows, 1):
        out.append("| " + " | ".join([
            str(int(r.get("n") or i)), f"{float(r['inicio']):.2f}", f"{float(r['fim']):.2f}", _cel(r.get("palavra")),
            _cel(r.get("mostrar")), _cel(r.get("busca")), _cel(r.get("arquivo")),
            VAZIO if r.get("src_start") is None else f"{float(r['src_start']):.2f}", r.get("status") or "pendente"]) + " |")
    return "\n".join(out) + "\n"


def to_items(rows: list[dict], existe: Callable[[str], bool] | None = None) -> list[dict]:
    """Itens `broll[]` do clip.json: só `status ok` com arquivo existente (`existe(nome)`; padrão: confia na linha)."""
    out = []
    for r in rows:
        if r["status"] != "ok" or not r.get("arquivo"):
            continue
        if existe is not None and not existe(r["arquivo"]):
            continue
        out.append({"file": r["arquivo"], "start": round(r["inicio"], 4), "end": round(r["fim"], 4),
                    "src_start": float(r["src_start"] or 0.0), "termo": r["palavra"] if r["palavra"] != VAZIO else ""})
    return sorted(out, key=lambda b: b["start"])


def carregar(p: Path | None, existe: Callable[[str], bool] | None = None) -> dict:
    """Lê o `broll.md`: {"existe", "rows", "items", "achados"}. Achados no formato do pré-voo (`nivel`, `codigo`, `t`, `msg`):
    `broll_plano_invalido` (ilegível), `broll_pendente` (linha `pendente` ou `ok` sem arquivo). `sem_material` não gera achado aqui (a lacuna acusa)."""
    res = {"existe": False, "rows": [], "items": [], "achados": []}
    if p is None or not Path(p).is_file():
        return res
    res["existe"] = True
    try:
        _, rows = parse_doc(Path(p).read_text(encoding="utf-8"))
    except PlanoInvalido as e:
        res["achados"].append({"nivel": "ERRO", "codigo": "broll_plano_invalido", "t": 0.0, "msg": str(e)})
        return res
    res["rows"] = rows
    res["items"] = to_items(rows, existe)
    ok_nomes = {b["start"] for b in res["items"]}
    for r in rows:
        if r["status"] == "pendente":
            res["achados"].append({"nivel": "ERRO", "codigo": "broll_pendente", "t": r["inicio"],
                                   "msg": f"ponto {r['n']} ({r['inicio']:.2f}-{r['fim']:.2f}s, «{r['palavra']}») sem B-roll: baixe e preencha `arquivo`/`src_start`/`status ok`; busca sugerida: \"{r['busca']}\""})
        elif r["status"] == "ok" and round(r["inicio"], 4) not in ok_nomes:
            res["achados"].append({"nivel": "ERRO", "codigo": "broll_pendente", "t": r["inicio"],
                                   "msg": f"ponto {r['n']} ({r['inicio']:.2f}s): status ok mas o arquivo {r['arquivo']!r} não existe; busca sugerida: \"{r['busca']}\""})
    return res


# ------------------------------------------------------------------ pontos (tempo pelo código; PRD D10)
_FUNC = frozenset("""about above after again also always another because been before being both can could does doing done down each even ever every from
gonna gotta have here into just keep kind know like made make many maybe more most much must never only other over really right said same
should since some still such take than that their them then there these they thing things think this those through today very want well were
what when where which while will with would yeah your you're don't it's that's i'm i've""".split())


def _txt(w: dict) -> str:
    return str(w.get("w", "")).strip(" ,.?!;:\"'()[]")


def _pontuar(pw: list[dict], i: int) -> float:
    """Quão concreta/filmável é a palavra `i` (0 = não serve de âncora)."""
    k, txt = pw[i].get("k", ""), _txt(pw[i])
    if len(k) < 4 or k in _FUNC or not txt:
        return 0.0
    s = 1.0 + min(len(k), 10) / 10.0
    inicio_frase = i == 0 or str(pw[i - 1].get("w", "")).rstrip().endswith((".", "?", "!"))
    if txt[:1].isupper() and not inicio_frase:
        s += 2.0
    if any(ch.isdigit() for ch in txt):
        s += 1.0
    return s


def pontos(words: list[dict], tl, recipe: dict | None, spec: dict | None = None, registry: dict | None = None, lex: dict | None = None,
           gatilhos=None, sufixo: str = "", convidado: str = "") -> dict:
    """Pontos do plano de B-roll em tempo FINAL, na cadência da receita: no máximo `cada_s` de fala entre o fim de um B-roll e o início do próximo
    (>= `spacing_s`), até `max_s` cada, fora do gancho, das emendas e do último 1 s, cada um ancorado numa palavra concreta (`broll_slots.fit`).
    Pessoa/evento reconhecido mantém a consulta do código. -> {"pontos": [{inicio, fim, palavra, t, contexto, busca_codigo, tipo}], "avisos": [...], "gancho_s": float}.
    Determinístico: sem IA, sem rede."""
    from . import broll_slots as BS
    if gatilhos is not None:
        lex = BS.lex_do_gatilhos(gatilhos)
    p, lex = BS.params(recipe), lex or BS.load_lexico()
    cada, folga = float(p["gap_max_s"]), 0.05
    dur = tl.final_dur
    gancho = BS.hook_end(recipe)
    for ph in (spec or {}).get("phases") or []:                      # o gancho do momento (cold open) também é zona proibida
        if ph.get("role") == "hook":
            gancho = max(gancho, float(ph.get("end", 0.0)))
    avisos: list[str] = []
    teto_gancho = cada - p["min_s"] - 0.1                            # gancho maior que isso impede cumprir a cadência: o pré-voo acusará a lacuna
    if gancho > teto_gancho:
        avisos.append(f"gancho até {gancho:.1f}s deixa o 1º B-roll depois de {cada:g}s: a lacuna inicial é inevitável")
        gancho = teto_gancho
    zs = BS.zones(tl, dur, p, gancho)
    pw = BS.played_words(words, tl)
    cands_reg = {round(c["t"], 2): c for c in BS.candidates(pw, registry or {}, zs, dur, p, lex, sufixo=sufixo, convidado=convidado)}
    cand = []
    for i, w in enumerate(pw):
        base = _pontuar(pw, i)
        reg = cands_reg.get(round(w["t"], 2))
        janela = BS.fit(w["t"], zs, dur, p)
        if janela is None or not w.get("k"):
            continue
        cand.append({"t": w["t"], "janela": janela, "score": base + (reg["score"] if reg else 0.0), "i": i, "reg": reg, "fraca": base <= 0 and reg is None})
    chosen: list[dict] = []
    fim_ant = 0.0
    for _ in range(400):
        if dur - fim_ant <= cada - folga:
            break
        lo = (fim_ant + p["spacing_s"]) if chosen else 0.0
        hi = fim_ant + cada - folga
        pool = [c for c in cand if lo - 1e-6 <= c["janela"][0] <= hi]
        fortes = [c for c in pool if not c["fraca"]]
        if fortes:
            pool = fortes
        elif pool:                                                   # nenhuma palavra concreta na janela: a mais longa serve de âncora (o usuário troca a busca)
            avisos.append(f"âncora fraca em {max(pool, key=lambda c: len(pw[c['i']]['k']))['t']:.1f}s (sem palavra concreta entre {lo:.1f}s e {hi:.1f}s)")
            pool = [max(pool, key=lambda c: (len(pw[c["i"]]["k"]), -c["janela"][0]))]
        if not pool:
            avisos.append(f"sem palavra concreta viável entre {fim_ant:.1f}s e {hi:.1f}s: lacuna de B-roll (o pré-voo acusa)")
            fim_ant = hi
            continue
        pick = max(pool, key=lambda c: (round(c["score"], 3), -c["janela"][0]))
        chosen.append(pick)
        fim_ant = pick["janela"][1]
    out = []
    for c in chosen:
        i = c["i"]
        ctx_words = " ".join(_txt(x) for x in pw[max(0, i - 7):i + 8])
        out.append({"inicio": round(c["janela"][0], 2), "fim": round(c["janela"][1], 2), "palavra": _txt(pw[i]), "t": round(c["t"], 2), "contexto": ctx_words,
                    "busca_codigo": (c["reg"] or {}).get("consulta", ""), "tipo": (c["reg"] or {}).get("tipo", "palavra")})
    return {"pontos": out, "avisos": avisos, "gancho_s": round(gancho, 2)}


def linhas(pts: list[dict], textos: dict[int, dict] | None = None, sem_ia: bool = False, sufixo: str = "") -> list[dict]:
    """Linhas `pendente` do plano. `textos[k]` = {mostrar, busca} da IA (k = índice do ponto). Ponto sem texto da IA (ou `sem_ia`) fica com a busca do código
    ou com a palavra-âncora, e `mostrar` leva a marca `[sem_ia]`."""
    rows = []
    for k, pt in enumerate(pts):
        tx = (textos or {}).get(k) or {}
        busca = tx.get("busca") or pt.get("busca_codigo") or f"{pt['palavra']} {sufixo}".strip()
        mostrar = tx.get("mostrar") or f"[sem_ia] «{pt['palavra']}»: {pt['contexto']}"[:110]
        rows.append({"n": k + 1, "inicio": pt["inicio"], "fim": pt["fim"], "palavra": pt["palavra"], "mostrar": mostrar, "busca": busca,
                     "arquivo": None, "src_start": None, "status": "pendente"})
    return rows


def mesclar(novas: list[dict], antigas: list[dict], tol_s: float = 0.05) -> list[dict]:
    """Re-execução: linha `ok`/`sem_material` do plano anterior com a mesma palavra e o mesmo início (±tol) substitui a nova; o resto vem das novas."""
    out = []
    for r in novas:
        velha = next((o for o in antigas if o["status"] in ("ok", "sem_material") and o["palavra"] == r["palavra"] and abs(o["inicio"] - r["inicio"]) <= tol_s), None)
        out.append({**velha, "n": r["n"]} if velha else r)
    return out


def sha_linha_do_tempo(spec: dict, speed: float) -> str:
    """Identidade da linha do tempo da versão (trechos + velocidade): se mudou, o plano antigo não vale mais."""
    import hashlib
    import json
    raw = json.dumps({"segments": [[round(float(a), 3), round(float(b), 3)] for a, b in spec.get("segments", [])], "speed": speed}, sort_keys=True)
    return hashlib.sha1(raw.encode()).hexdigest()[:12]


def cabecalho_broll(*, titulo: str, cid: str, mid: str, versao: str, dur: float, gancho: float, cada: float, max_s: float, modelo: str, sha_tl: str, receita: str,
                    avisos: list[str], sem_ia: bool, pontos: int, camp: str, numero: int) -> str:
    L = [f"# Plano de B-roll — {titulo} (versão {versao})",
         f"Clipe: {mid} ({cid}) · receita {receita} · duração final {dur:.1f} s · gancho até {gancho:.1f} s · cadência: até {cada:g} s de fala entre B-rolls (máx. {max_s:g} s cada) · {pontos} pontos",
         f"Gerado: {datetime.now():%Y-%m-%d %H:%M} por swarm make ({modelo or 'sem IA'}) · linha do tempo: {sha_tl} · não editar `início`/`fim` sem rodar o pré-voo de novo"]
    if sem_ia:
        L.append("AVISO sem_ia: a chamada do plano falhou; `o que mostrar` vem das palavras-âncora e `busca` do código. Edite à vontade.")
    L += [f"AVISO plano: {x}" for x in avisos]
    L += [f"Preencher: `clippia download-asset --campaign {camp} --clip {numero:03d} --url <link> --start <s> --dur <s> --note \"<o que aparece>\"`, "
          "depois escrever `asset:<sha12>` (ou o nome do arquivo em assets/) em `arquivo`, o `src_start` e mudar `status` para `ok`. Sem material: `sem_material`."]
    return "\n".join(L)


def _check_plano(pontos_n: int):
    def check(d) -> str | None:
        if not isinstance(d, dict) or not isinstance(d.get("pontos"), list):
            return "campo 'pontos' (lista) ausente"
        ids = [str(x.get("id")) for x in d["pontos"] if isinstance(x, dict)]
        falta = [f"p{k + 1}" for k in range(pontos_n) if f"p{k + 1}" not in ids]
        if falta:
            return f"ids sem resposta: {', '.join(falta[:5])}"
        for x in d["pontos"]:
            if not isinstance(x, dict) or not str(x.get("mostrar", "")).strip() or not str(x.get("busca", "")).strip():
                return f"ponto {x.get('id') if isinstance(x, dict) else x!r}: `mostrar` e `busca` são obrigatórios"
        return None
    return check


def textos_do_plano(ask, pts: list[dict]) -> tuple[dict[int, dict], str, str | None]:
    """1 chamada `broll_plan` por clipe: o que mostrar + busca de cada ponto (a IA nunca vê nem escreve segundos). -> (textos por índice, modelo, erro)."""
    from core.llm_budget import BudgetExceeded
    linhas = [f"- p{k + 1}: palavra «{p['palavra']}» · em volta: {p['contexto']}" + (f" · busca_do_codigo: {p['busca_codigo']}" if p.get("busca_codigo") else "")
              for k, p in enumerate(pts)]
    user = "# Pontos de B-roll do clipe\n" + "\n".join(linhas) + "\n"
    try:
        res = ask("broll_plan", "broll_plan", user, _check_plano(len(pts)), task="broll_plan")
    except BudgetExceeded:
        raise
    except Exception as e:
        return {}, "", f"{type(e).__name__}: {str(e)[:200]}"
    out: dict[int, dict] = {}
    for x in res.data.get("pontos", []):
        m = re.fullmatch(r"p(\d+)", str(x.get("id", "")))
        if m and 1 <= int(m.group(1)) <= len(pts):
            out[int(m.group(1)) - 1] = {"mostrar": " ".join(str(x["mostrar"]).split())[:110], "busca": " ".join(str(x["busca"]).split())[:80]}
    return out, res.model, None


def montar_plano_broll(c, textos_fn, spec: dict, recipe: dict, words: list[dict], md: Path, *, cid: str, mid: str, titulo: str, versao: str, numero: int, receita: str = "podcasts/cheio/limpa",
                       indice: list[dict] | None = None) -> dict:
    """Gera/atualiza `_fontes/<v>/broll.md`. Pontos e tempos pelo código (`broll_plan.pontos`); 1 chamada de LLM (`textos_fn`, injetada: o swarm passa `textos_do_plano(ctx.ask, pontos)`) só para `mostrar`/`busca`;
    biblioteca reaproveitada por palavra-chave (`broll_reuse`, só leitura). Re-execução: linha `ok`/`sem_material` fica; a linha do tempo igual não chama a IA de novo."""
    from core.atomicio import write_text
    from . import broll_reuse as RU, broll_slots as BS, people
    from .timeline import Timeline
    from factories.effects.core.triggers import carregar_gatilhos
    tl = Timeline([tuple(s) for s in spec["segments"]], recipe["speed"])
    sha_tl = sha_linha_do_tempo(spec, recipe["speed"])
    antigo_header, antigas = "", []
    if md.is_file():
        try:
            antigo_header, antigas = parse_doc(md.read_text(encoding="utf-8"))
        except PlanoInvalido as e:
            raise SystemExit(f"{e}; corrija ou apague {md} (o swarm make não sobrescreve plano que não consegue ler)")
    igual = bool(antigas) and f"linha do tempo: {sha_tl}" in antigo_header
    gatilhos = carregar_gatilhos(c.documento("gatilhos.yaml"))
    reg, _ = people.registro_efetivo(c)
    sufixo = gatilhos.busca_sufixo if gatilhos else ""
    convidado = gatilhos.pessoas[0]["nome"] if (gatilhos and gatilhos.pessoas) else ""
    pl = pontos(words, tl, recipe, spec, reg, gatilhos=gatilhos, sufixo=sufixo, convidado=convidado)
    res = {"requisicoes_llm": 0, "modelo": "", "sem_ia": False, "avisos": pl["avisos"], "regerado": not igual}
    if igual:                                                       # mesma linha do tempo: o plano do usuário manda; só completa o que a biblioteca já tem
        rows = antigas
        res["sem_ia"] = "sem_ia" in antigo_header
    else:
        textos, modelo, erro = textos_fn(pl["pontos"]) if pl["pontos"] else ({}, "", None)
        res["requisicoes_llm"] = 1 if pl["pontos"] else 0
        res["sem_ia"] = erro is not None or len(textos) < len(pl["pontos"])
        res["modelo"], res["erro_llm"] = modelo, erro
        rows = mesclar(linhas(pl["pontos"], textos, sem_ia=res["sem_ia"], sufixo=sufixo), antigas)
    antes = sum(1 for r in rows if r["status"] == "ok")
    indice = RU.build_index(c.root) if indice is None else indice
    RU.preencher(rows, indice)
    res["reuso"] = sum(1 for r in rows if r["status"] == "ok") - antes
    header = antigo_header if igual else cabecalho_broll(titulo=titulo, cid=cid, mid=mid, versao=versao, dur=tl.final_dur, gancho=pl["gancho_s"], cada=BS.params(recipe)["gap_max_s"],
                                                          max_s=BS.params(recipe)["max_s"], modelo=res["modelo"], sha_tl=sha_tl, receita=receita, avisos=pl["avisos"], sem_ia=res["sem_ia"],
                                                          pontos=len(rows), camp=c.name, numero=numero)
    write_text(md, render(rows, header))
    res.update(arquivo=str(md), pontos=len(rows), ok=sum(1 for r in rows if r["status"] == "ok"), pendentes=sum(1 for r in rows if r["status"] == "pendente"),
               sem_material=sum(1 for r in rows if r["status"] == "sem_material"))
    return res
