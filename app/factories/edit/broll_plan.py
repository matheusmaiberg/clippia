"""Plano de B-roll por clipe (`_fontes/<v>/broll.md`): parse, render e consumo. Puro (só lê o próprio `.md`; a existência de arquivo vem de `existe`).

Formato (PRD swarm-simplificacao §7.6): cabeçalho livre + UMA tabela fixa de 9 colunas. O código lê só a tabela.
`início`/`fim` em segundos do clipe FINAL (2 casas); `arquivo` = nome em `cortes/<clipe>/assets/` ou `asset:<sha12>` (biblioteca); `—` = vazio;
`status` ∈ pendente | ok | sem_material. Linha fora do formato = `PlanoInvalido` com o número da linha.
"""
from __future__ import annotations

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


_TIPOS_SCHEMA = {"pessoa": "pessoa", "pessoa?": "pessoa", "evento": "evento", "palavra": "generico", "generico": "generico"}


def to_items(rows: list[dict], existe: Callable[[str], bool] | None = None) -> list[dict]:
    """Itens `broll[]` do clip.json: só `status ok` com arquivo existente (`existe(nome)`; padrão: confia na linha).
    RF6 (PRD-2): emite também `t_palavra`/`tipo`/`consulta` quando a linha os tem (linhas vindas do `.md`
    não os têm — o formato não mudou; consumidores antigos ignoram os campos novos)."""
    out = []
    for r in rows:
        if r["status"] != "ok" or not r.get("arquivo"):
            continue
        if existe is not None and not existe(r["arquivo"]):
            continue
        it = {"file": r["arquivo"], "start": round(r["inicio"], 4), "end": round(r["fim"], 4),
              "src_start": float(r["src_start"] or 0.0), "termo": r["palavra"] if r["palavra"] != VAZIO else ""}
        if r.get("t_palavra") is not None:
            it["t_palavra"] = round(float(r["t_palavra"]), 4)
        tipo = _TIPOS_SCHEMA.get(str(r.get("tipo") or ""))
        if tipo:
            it["tipo"] = tipo
        if r.get("consulta"):
            it["consulta"] = str(r["consulta"])
        out.append(it)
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


# ------------------------------------------------------------------ pontos: dono é `broll_planner` (F2); aqui só o shim de compatibilidade.
from .broll_planner import planejar as _planejar  # noqa: E402


def pontos(words: list[dict], tl, recipe: dict | None, spec: dict | None = None, registry: dict | None = None, lex: dict | None = None,
           gatilhos=None, sufixo: str = "", convidado: str = "") -> dict:
    """Compat: delega ao planejador único (`broll_planner.planejar`, matriz §7.2)."""
    return _planejar(words, tl, recipe, spec, registry, lex=lex, gatilhos=gatilhos, sufixo=sufixo, convidado=convidado)


def linhas(pts: list[dict], textos: dict[int, dict] | None = None, sem_ia: bool = False, sufixo: str = "") -> list[dict]:
    """Linhas `pendente` do plano. `textos[k]` = {mostrar, busca} da IA (k = índice do ponto). Ponto sem texto da IA (ou `sem_ia`) fica com a busca do código
    ou com a palavra-âncora, e `mostrar` leva a marca `[sem_ia]`."""
    rows = []
    for k, pt in enumerate(pts):
        tx = (textos or {}).get(k) or {}
        busca = tx.get("busca") or pt.get("busca_codigo") or f"{pt['palavra']} {sufixo}".strip()
        mostrar = tx.get("mostrar") or f"[sem_ia] «{pt['palavra']}»: {pt['contexto']}"[:110]
        row = {"n": k + 1, "inicio": pt["inicio"], "fim": pt["fim"], "palavra": pt["palavra"], "mostrar": mostrar, "busca": busca,
               "arquivo": None, "src_start": None, "status": "pendente"}
        if pt.get("t_palavra") is not None or pt.get("t") is not None:      # RF6: viaja na linha (o `.md` não grava; `render` ignora)
            row["t_palavra"] = pt.get("t_palavra") if pt.get("t_palavra") is not None else pt.get("t")
        if pt.get("tipo"):
            row["tipo"] = pt["tipo"]
        if pt.get("busca_codigo"):
            row["consulta"] = pt["busca_codigo"]
        rows.append(row)
    return rows


def _arquivo_valido(arquivo, indice) -> bool:
    """RF4: o arquivo da linha `ok` ainda valida pela porta do PRD-1 (`broll_reuse._promovivel`) no índice.
    Casa preferindo o `arquivo` exato e, sem ele, por nome/base (a linha pode guardar só o nome, o
    índice o `asset:<sha>`): com `nome` duplicado no índice, basta UM match promovível (I2).
    Sem índice (`None`, compat p/ chamador direto sem biblioteca) confia na linha, como antes —
    o `montar` sempre passa o índice real."""
    if not arquivo:
        return False
    if indice is None:
        return True
    from pathlib import PurePath
    from . import broll_reuse as RU
    exatos = [it for it in indice if str(it.get("arquivo", "")) == str(arquivo)]
    if exatos:
        return any(RU._promovivel(it) for it in exatos)
    base = PurePath(str(arquivo)).name
    por_nome = [it for it in indice if str(it.get("nome", "")) == str(arquivo) or PurePath(str(it.get("arquivo", ""))).name == base]
    return any(RU._promovivel(it) for it in por_nome)


def mesclar(novas: list[dict], antigas: list[dict], tol_s: float = 0.05, indice=None, avisos: list[str] | None = None) -> list[dict]:
    """Re-execução (RF4): linha `ok`/`sem_material` só sobrevive com a mesma palavra e o mesmo início/fim (±tol)
    e — para `ok` — o arquivo ainda válido no índice; o resto volta a `pendente` COM aviso nomeado em `avisos`."""
    out = []
    for r in novas:
        velha = next((o for o in antigas if o["status"] in ("ok", "sem_material") and o["palavra"] == r["palavra"] and abs(o["inicio"] - r["inicio"]) <= tol_s), None)
        if velha is None:
            out.append(r)
            continue
        if abs(float(velha["fim"]) - float(r["fim"])) > tol_s:
            motivo = f"`fim` mudou ({float(velha['fim']):.2f}s → {float(r['fim']):.2f}s)"
        elif velha["status"] == "ok" and not _arquivo_valido(velha.get("arquivo"), indice):
            motivo = f"o arquivo {velha.get('arquivo')!r} não valida mais na biblioteca (porta do PRD-1)"
        else:
            out.append({**velha, "n": r["n"]})
            continue
        if avisos is not None:
            avisos.append(f"linha {velha['status']} não preservada em {float(r['inicio']):.2f}s («{r['palavra']}»): {motivo}; volta para `pendente`")
        out.append(r)
    return out


def _repr_gatilhos(gatilhos) -> str:
    if gatilhos is None:
        return ""
    if isinstance(gatilhos, dict):
        import json
        return json.dumps(gatilhos, sort_keys=True, default=str)
    partes = [str(getattr(gatilhos, "busca_sufixo", "") or ""),
              ",".join(sorted(str(x) for x in (getattr(gatilhos, "broll_eventos", None) or []))),
              ",".join(sorted(str(x) for x in (getattr(gatilhos, "stoplist", None) or [])))]
    for pe in getattr(gatilhos, "pessoas", None) or []:
        partes.append(f"{pe.get('nome', '')}:{'|'.join(str(x) for x in (pe.get('alias') or []))}")
    return ";".join(partes)


def sha_linha_do_tempo(spec: dict, speed: float, recipe: dict | None = None, gatilhos=None) -> str:
    """Identidade do plano (RF3): trechos + velocidade + parâmetros relevantes da receita + hash dos gatilhos
    + hook efetivo (receita + `phases[hook]`). Se mudou, o plano antigo não é reaproveitado como `igual`."""
    import hashlib
    import json
    payload: dict = {"segments": [[round(float(a), 3), round(float(b), 3)] for a, b in spec.get("segments", [])], "speed": speed}
    hook = 0.0
    for ph in spec.get("phases") or []:
        if ph.get("role") == "hook":
            hook = max(hook, float(ph.get("end", 0.0)))
    if recipe is not None:
        from . import broll_slots as BS
        payload["params"] = BS.params(recipe)
        hook = max(hook, BS.hook_guard_end(recipe))  # guarda de abertura; headline persistente não bloqueia B-roll
    payload["hook_s"] = round(hook, 3)
    payload["gatilhos"] = hashlib.sha1(_repr_gatilhos(gatilhos).encode()).hexdigest()[:12]
    return hashlib.sha1(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()[:12]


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


# Textos de IA: dono atual é `broll_texts` (F1); re-export mantém os imports antigos (`BP.textos_do_plano`).
from .broll_texts import textos_do_plano  # noqa: E402,F401


_AUTO = object()      # sentinela RF7: dependência não injetada → resolvida da campanha (comportamento atual)


def montar_plano_broll(c, textos_fn, spec: dict, recipe: dict, words: list[dict], md: Path, *, cid: str, mid: str, titulo: str, versao: str, numero: int, receita: str = "podcasts/cheio/limpa",
                       indice: list[dict] | None = None, gatilhos=_AUTO, registro=_AUTO) -> dict:
    """Gera/atualiza `_fontes/<v>/broll.md`. Pontos e tempos pelo código (`broll_plan.pontos`); 1 chamada de LLM (`textos_fn`, injetada: o swarm passa `textos_do_plano(ctx.ask, pontos)`) só para `mostrar`/`busca`;
    biblioteca reaproveitada por palavra-chave (`broll_reuse`, só leitura). Re-execução: linha `ok`/`sem_material` fica; a linha do tempo igual não chama a IA de novo.
    RF7: `indice` (biblioteca PRD-1), `gatilhos` (objeto) e `registro` (pessoas) são injetáveis; sem injeção, vêm da campanha como antes."""
    from core.atomicio import write_text
    from . import broll_reuse as RU, broll_slots as BS, people
    from .timeline import Timeline
    from factories.effects.core.triggers import carregar_gatilhos
    tl = Timeline([tuple(s) for s in spec["segments"]], recipe["speed"])
    if gatilhos is _AUTO:
        gatilhos = carregar_gatilhos(c.documento("gatilhos.yaml"))
    reg = people.registro_efetivo(c)[0] if registro is _AUTO else (registro or {})
    sha_tl = sha_linha_do_tempo(spec, recipe["speed"], recipe, gatilhos)      # RF3: receita+gatilhos+hook entram na identidade
    antigo_header, antigas = "", []
    if md.is_file():
        try:
            antigo_header, antigas = parse_doc(md.read_text(encoding="utf-8"))
        except PlanoInvalido as e:
            raise SystemExit(f"{e}; corrija ou apague {md} (o swarm make não sobrescreve plano que não consegue ler)")
    igual = bool(antigas) and f"linha do tempo: {sha_tl}" in antigo_header
    sufixo = getattr(gatilhos, "busca_sufixo", "") if gatilhos else ""
    convidado = gatilhos.pessoas[0]["nome"] if (gatilhos and getattr(gatilhos, "pessoas", None)) else ""
    from .broll_planner import planejar
    pl = planejar(words, tl, recipe, spec, reg, gatilhos=gatilhos, sufixo=sufixo, convidado=convidado)
    indice = RU.build_index(c.root) if indice is None else indice
    avisos_mescla: list[str] = []
    res = {"requisicoes_llm": 0, "modelo": "", "sem_ia": False, "avisos": list(pl["avisos"]), "regerado": not igual}
    if igual:                                                       # mesma linha do tempo: o plano do usuário manda; só completa o que a biblioteca já tem
        rows = antigas
        res["sem_ia"] = "sem_ia" in antigo_header
    else:
        _r = textos_fn(pl["pontos"]) if pl["pontos"] else ({}, "", None, 0)
        textos, modelo, erro = _r[:3]
        res["requisicoes_llm"] = int(_r[3]) if len(_r) > 3 else (1 if pl["pontos"] else 0)   # F3: lotes executados; fakes de 3-tupla = 1 chamada
        res["sem_ia"] = erro is not None or len(textos) < len(pl["pontos"])
        res["modelo"], res["erro_llm"] = modelo, erro
        rows = mesclar(linhas(pl["pontos"], textos, sem_ia=res["sem_ia"], sufixo=sufixo), antigas, indice=indice, avisos=avisos_mescla)
        res["avisos"] += avisos_mescla
    antes = sum(1 for r in rows if r["status"] == "ok")
    RU.preencher(rows, indice)
    res["reuso"] = sum(1 for r in rows if r["status"] == "ok") - antes
    res["sugestoes"] = {r["n"]: r["sugestao"] for r in rows if r.get("sugestao")}   # RF8: candidatos no retorno, nunca no `.md`
    header = antigo_header if igual else cabecalho_broll(titulo=titulo, cid=cid, mid=mid, versao=versao, dur=tl.final_dur, gancho=pl["gancho_s"], cada=BS.params(recipe)["gap_max_s"],
                                                          max_s=BS.params(recipe)["max_s"], modelo=res["modelo"], sha_tl=sha_tl, receita=receita, avisos=res["avisos"], sem_ia=res["sem_ia"],
                                                          pontos=len(rows), camp=c.name, numero=numero)
    write_text(md, render(rows, header))
    res.update(arquivo=str(md), pontos=len(rows), ok=sum(1 for r in rows if r["status"] == "ok"), pendentes=sum(1 for r in rows if r["status"] == "pendente"),
               sem_material=sum(1 for r in rows if r["status"] == "sem_material"))
    return res
