"""Modelo `context/1`: as portas viram um dict plano, determinístico e serializável (PRD §7.8).

Sem relógio: `dados_ate` é o maior ISO **lido** das entradas (`created`, `at`,
`promoted_at`, `atual.em`), nunca `now`. `entradas_sha1` = sha1 da lista ordenada
de (caminho relativo, tamanho, sha1 do conteúdo para JSON/MD/YAML/JSONL/CSV;
tamanho+mtime para mídia).
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from core.hashing import sha1_file
from core.paths import Campaign

from . import avaliador as _avaliador
from . import momentos as _momentos
from .fatos import DESCONHECIDO, Fatos, coletar
from .leitores.base import iso_maior

SCHEMA = "context/1"
# Arquivos gerados por `clippia context`: não são entrada (evita retroalimentação).
GERADOS = ("checklist.md", "moments.md", "clips.md", "assets.md")
# Mídia bruta não muda o contexto e é pesada: fora das entradas.
IGNORADOS_DIRETORIOS = ("bruto",)
CONTEUDO = {".json", ".md", ".yaml", ".yml", ".jsonl", ".csv", ".txt", ".srt"}
# Códigos de aviso que não entram no modelo (§7.7: "ausente" é estado, não aviso).
AVISOS_IGNORADOS = {"ausente"}
# AVISO que a §7.3 pede mas a §7.7 não lista; mantido porque a porta o emite.
AVISOS_EXTRAS = {"sem_fontes_yaml"}
NIVEL_ERRO = {"runs_transcricao_velha"}
_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")


def _json_leniente(p: Path) -> dict:
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {}
    return d if isinstance(d, dict) else {}


def _entradas(campanha: Campaign) -> list[str]:
    """Lista ordenada de (caminho relativo, tamanho, digest) das entradas lidas."""
    linhas: list[str] = []
    root = campanha.root
    if not root.is_dir():
        return linhas
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        partes = rel.split("/")
        if any(parte in IGNORADOS_DIRETORIOS for parte in partes[:-1]):
            continue
        if p.name in GERADOS and partes[0] == "documentos":
            continue
        if p.suffix == ".tmp":
            continue
        try:
            stat = p.stat()
        except OSError:
            continue
        if p.suffix.lower() in CONTEUDO:
            try:
                digest = sha1_file(p)
            except OSError:
                digest = ""
            linhas.append(f"{rel}|{stat.st_size}|{digest}")
        else:
            linhas.append(f"{rel}|{stat.st_size}|mtime={stat.st_mtime_ns}")
    return linhas


def entradas_sha1(campanha: Campaign) -> str:
    h = hashlib.sha1()
    for linha in _entradas(campanha):
        h.update(linha.encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()


def _timestamps(campanha: Campaign) -> list[str]:
    """ISO lidos das entradas (`created`, `at`, `promoted_at`, `atual.em`)."""
    valores: list[str] = []
    runs = campanha.runs
    if runs.is_dir():
        for p in sorted(runs.rglob("*.json")):
            d = _json_leniente(p)
            for chave in ("created", "at", "generated_at", "timestamp"):
                v = d.get(chave)
                if isinstance(v, str) and _ISO_RE.match(v):
                    valores.append(v)
    if campanha.cortes.is_dir():
        for p in sorted(campanha.cortes.rglob("saida.json")):
            v = _json_leniente(p).get("promoted_at")
            if isinstance(v, str) and _ISO_RE.match(v):
                valores.append(v)
        reviews = sorted(campanha.cortes.rglob("review.json")) + sorted(campanha.cortes.rglob("*.review.json"))
        for p in reviews:
            atual = _json_leniente(p).get("atual")
            if isinstance(atual, dict):
                v = atual.get("em")
                if isinstance(v, str) and _ISO_RE.match(v):
                    valores.append(v)
    return valores


def _nivel(codigo: str) -> str:
    return "ERRO" if codigo in NIVEL_ERRO else "AVISO"


def _alvo_relativo(alvo: str, root: Path) -> str:
    """Caminho de aviso sempre relativo à campanha (goldens não carregam caminho de máquina)."""
    texto = str(alvo)
    try:
        p = Path(texto)
    except (TypeError, ValueError):
        return texto
    if p.is_absolute():
        try:
            return p.relative_to(root).as_posix()
        except ValueError:
            return texto
    return texto


def _avisos(f: Fatos, extras: list[tuple[str, str, str]], root: Path) -> list[dict[str, str]]:
    """Avisos do modelo: portas + derivados, ordenados por gravidade, código e alvo."""
    itens: list[tuple[str, str, str]] = []
    for a in f.avisos:
        if a.codigo in AVISOS_IGNORADOS:
            continue
        itens.append((a.codigo, _alvo_relativo(a.caminho, root), a.msg))
    itens.extend(extras)
    vistos: set[tuple[str, str]] = set()
    saida: list[dict[str, str]] = []
    for codigo, alvo, msg in sorted(set(itens), key=lambda t: (0 if _nivel(t[0]) == "ERRO" else 1, t[0], t[1])):
        if codigo in AVISOS_IGNORADOS:
            continue
        chave = (codigo, alvo)
        if chave in vistos:
            continue
        vistos.add(chave)
        saida.append({"codigo": codigo, "nivel": _nivel(codigo), "alvo": alvo, "msg": msg})
    return saida


def _momento_item(grupo, ligacoes, estado: str, atual_por_ep: dict[str, str]) -> dict[str, Any]:
    membros = len(grupo.membros)
    atual = atual_por_ep.get(grupo.episode, "")
    return {
        "m": grupo.apelido,
        "id": grupo.ancora,
        "ep": grupo.episode,
        "start": grupo.start,
        "end": grupo.end,
        "titulo": grupo.titulo,
        "votos": grupo.votos,
        "membros": membros,
        "runs": len(grupo.runs),
        "estado": estado,
        "clipes": [f"{c.numero:03d}" for c in ligacoes.de(grupo)],
        "transcricao_velha": bool(grupo.units_sha1 and atual and grupo.units_sha1 != atual),
        "cobertura": max((c.cobertura for c in ligacoes.de(grupo)), default=0.0),
    }


def _ordem_momentos(itens: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """§7.4.5: livres primeiro; dentro, votos máx desc, retention desc, start asc."""
    return sorted(
        itens,
        key=lambda i: (
            0 if i["estado"] == "livre" else 1,
            -i["votos"],
            -float(i.get("retention") or 0.0),
            float(i["start"]) if i["start"] is not None else 0.0,
            i["id"],
        ),
    )


def montar(
    campanha: Campaign,
    *,
    etapas: tuple[_avaliador.Etapa, ...] | None = None,
    episodios: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Monta o dict `context/1` da campanha (nada é escrito)."""
    f = coletar(campanha, episodios)
    etapas = etapas if etapas is not None else _avaliador.carregar()
    avaliacao = _avaliador.avaliar(etapas, f, campanha.name)

    def _valor(leitura) -> Any:
        return getattr(leitura, "valor", None) if leitura is not None else None

    valor_runs = _valor(f.leituras.get("runs"))
    valor_clipes = _valor(f.leituras.get("clipes"))
    valor_rej = _valor(f.leituras.get("rejeicoes"))
    reviews = getattr(_valor(f.leituras.get("review")), "reviews", None)
    posts = getattr(_valor(f.leituras.get("post")), "posts", None)
    publicados = getattr(_valor(f.leituras.get("tracking")), "posts", None)
    valor_assets = _valor(f.leituras.get("assets"))

    registros = getattr(valor_runs, "registros", ()) if valor_runs else ()
    grupos = _momentos.agrupar(registros)
    clipes = list(getattr(valor_clipes, "clipes", ()) if valor_clipes else ())
    ligacoes = _momentos.ligar_clipes(grupos, clipes)

    # units vigente por episódio (para o atributo `transcricao_velha`)
    atual_por_ep: dict[str, str] = {}
    for ep in f.episodios:
        leitura_t = f.leituras.get("transcricao", {}).get(ep) if isinstance(f.leituras.get("transcricao"), dict) else None
        valor_t = getattr(leitura_t, "valor", None)
        if valor_t and valor_t.units_atual_source_sha1:
            atual_por_ep[ep] = valor_t.units_atual_source_sha1
    ids_aprovados: dict[str, tuple[str, ...] | None] = {}
    portao: dict[str, bool] = {}
    for r in getattr(valor_runs, "runs", ()) if valor_runs else ():
        ids_aprovados[r.nome] = getattr(r, "ids_aprovados", None)
        portao[r.nome] = r.portao_aprovado

    itens: list[dict[str, Any]] = []
    for grupo in grupos:
        run_ancora = grupo.registro.run
        aprovacao = None
        if portao.get(run_ancora):
            ids = ids_aprovados.get(run_ancora)
            aprovacao = {"ids": list(ids) if ids is not None else None}
        estado = _momentos.estado(grupo, valor_rej, ligacoes.de(grupo), aprovacao=aprovacao)
        base = estado.split(":")[0]
        item = _momento_item(grupo, ligacoes, base, atual_por_ep)
        item["retention"] = grupo.retention or 0.0
        itens.append(item)
    itens = _ordem_momentos(itens)
    livres = sum(1 for i in itens if i["estado"] == "livre")

    # clipes
    momento_por_clipe = {n: g for g in grupos for n in (c.numero for c in ligacoes.de(g))}
    prox_por_clipe: dict[int, dict[str, str]] = {}
    for e in avaliacao.entradas:
        if e.nivel != "clipe" or not e.bloqueia or e.status not in ("falta", "?"):
            continue
        alvo = int(e.alvo) if e.alvo.isdigit() else 0
        prox_por_clipe.setdefault(alvo, {"comando": e.proximo, "quem": e.quem})
    itens_clipes: list[dict[str, Any]] = []
    for cl in clipes:
        final = None
        regra = ""
        if cl.final is not None:
            regra = "promovida" if cl.final.promovida else ("promoted_at" if cl.final.promoted_at else "review")
            final = {
                "versao": cl.final.version,
                "mp4": cl.final.mp4.name if cl.final.mp4 else "",
                "regra": regra,
            }
        elif cl.final_por_mtime:
            regra = "mtime"
            final = {"versao": "", "mp4": cl.mp4s[0].name if cl.mp4s else "", "regra": regra}
        review = None
        if reviews is not None:
            do_clipe = [r for r in reviews if r.clip_numero == cl.numero]
            if do_clipe:
                r = max(do_clipe, key=lambda x: (x.em, x.versao))
                review = {"estado": r.estado, "mp4_sha1": r.mp4_sha1}
        post_info = next((p for p in (posts or ()) if p.clip_numero == cl.numero), None)
        post = "ausente"
        if post_info is not None:
            post = "ok" if post_info.post_ok else ("legado" if post_info.post_md else "ausente")
        plataformas = sorted(
            {p.plataforma for p in (publicados or ()) if p.clip_id == f"C{cl.numero:02d}" and p.status == "posted"}
        )
        grupo = momento_por_clipe.get(cl.numero)
        momento = None
        if grupo is not None:
            lig = next((c for c in ligacoes.de(grupo) if c.numero == cl.numero), None)
            momento = {"m": grupo.apelido, "id": grupo.ancora, "cobertura": lig.cobertura if lig else 0.0}
        itens_clipes.append(
            {
                "n": cl.numero,
                "pasta": cl.pasta.name,
                "layout": cl.layout,
                "versoes": sorted({s.version for s in cl.saidas}),
                "final": final,
                "estado": cl.estado,
                "preflight": {
                    "erro": len(cl.preflight.erros) if cl.preflight else 0,
                    "aviso": len(cl.preflight.avisos) if cl.preflight else 0,
                    "codigos": list(cl.preflight.erros) + list(cl.preflight.avisos) if cl.preflight else [],
                },
                "score": cl.tem_score,
                "review": review,
                "post": post,
                "postado": bool(plataformas),
                "postado_plataformas": plataformas,
                "momento": momento,
                "assets": [],
                "proximo": prox_por_clipe.get(cl.numero),
            }
        )

    # assets citados nos clipes (recalculado pelo modelo)
    assets_por_clipe: dict[int, list[str]] = {}
    for cl in clipes:
        if cl.clip_json is not None:
            try:
                texto = cl.clip_json.read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                texto = ""
            for sha12 in re.findall(r"asset:([0-9a-f]{12})", texto):
                item_assets = assets_por_clipe.setdefault(cl.numero, [])
                if f"asset:{sha12}" not in item_assets:
                    item_assets.append(f"asset:{sha12}")
    for item in itens_clipes:
        item["assets"] = sorted(assets_por_clipe.get(item["n"], ()))

    itens_assets: list[dict[str, Any]] = []
    if valor_assets is not None:
        for a in valor_assets.assets:
            itens_assets.append(
                {
                    "id": a.id,
                    "ep": a.episode,
                    "arquivo": a.arquivo,
                    "acao": a.acao or None,
                    "logos": list(a.logos) or None,
                    "ia_gerado": a.ia_gerado,
                    "meta": a.tem_meta,
                    "usado_em_manifesto": list(a.usado_em_manifesto),
                    "usado_em_clip_json": [f"{n:03d}" for n in a.usado_em_clip],
                }
            )

    # avisos derivados
    extras: list[tuple[str, str, str]] = []
    if valor_runs:
        velhos = [r for r in valor_runs.runs if r.transcricao_velha is True]
        if velhos:
            extras.append(
                (
                    "runs_transcricao_velha",
                    f"{len(velhos)}/{len(valor_runs.runs)}",
                    f"{len(velhos)} runs usam a transcrição antiga; use `--segs` com os segundos, nunca `--moment`.",
                )
            )
        sem_momento = [r for r in valor_runs.runs if r.classe in ("vazio", "so_mapa", "sem_candidatos")]
        if sem_momento:
            extras.append(
                (
                    "run_vazio",
                    f"{len(sem_momento)}/{len(valor_runs.runs)}",
                    f"{len(sem_momento)} runs sem momento ({', '.join(sorted({r.classe for r in sem_momento}))}).",
                )
            )
        pendentes = [r for r in valor_runs.runs if r.classe == "no_portao"]
        if pendentes:
            extras.append(
                (
                    "portao_pendente",
                    pendentes[0].nome,
                    f"{len(pendentes)} run(s) com portão pendente.",
                )
            )
    for item in itens_clipes:
        if item["review"] and item["review"]["estado"] == "desatualizado":
            extras.append(("review_desatualizado", item["pasta"], "review desatualizado (sha1 do MP4 mudou)"))
        if item["post"] == "ausente" and item["final"] is not None:
            extras.append(("clipe_sem_post_json", item["pasta"], "clipe renderizado sem post.json"))
    for g in grupos:
        lig = ligacoes.de(g)
        if len(lig) >= 2:
            numeros = ", ".join(f"{c.numero:03d}" for c in lig)
            extras.append(("momento_em_2_clipes", g.ancora, f"{g.apelido} usado nos clipes {numeros}"))
    if valor_assets is not None:
        for a in valor_assets.assets:
            if not a.tem_meta:
                extras.append(("asset_sem_meta", a.id, "item do manifesto sem meta.json"))
        for a in valor_assets.assets:
            if a.usado_em_manifesto and not a.usado_em_clip:
                extras.append(("usado_em_divergente", a.id, "citado no manifesto e em nenhum clip.json"))
        for meta in valor_assets.metas_orfaos:
            extras.append(("meta_orfao", meta.name, "meta.json sem item no manifesto"))

    proximo = avaliacao.proximo
    modelo: dict[str, Any] = {
        "schema": SCHEMA,
        "campanha": campanha.name,
        "entradas_sha1": entradas_sha1(campanha),
        "dados_ate": iso_maior(_timestamps(campanha)),
        "proximo": {
            "comando": proximo.proximo if proximo else "",
            "quem": proximo.quem if proximo else "ia",
            "motivo": f"etapa {proximo.id} pendente" if proximo else "nada bloqueante",
        },
        "episodios": [],
        "momentos": {
            "registros": len(registros),
            "unicos": len(grupos),
            "livres": livres,
            "itens": itens,
        },
        "clipes": itens_clipes,
        "assets": itens_assets,
        "avisos": _avisos(f, extras, campanha.root),
        "arquivos": {"checklist.md": "escrito", "moments.md": "escrito", "clips.md": "escrito", "assets.md": "escrito"},
    }

    for ep in f.episodios:
        etapas_ep = {e.id: e.status for e in avaliacao.entradas if e.nivel == "episodio" and e.alvo == ep}
        comandos_ep = {e.id: e.proximo for e in avaliacao.entradas if e.nivel == "episodio" and e.alvo == ep}
        runs_ep = [r for r in (getattr(valor_runs, "runs", ()) if valor_runs else ()) if r.episode == ep]
        por_classe: dict[str, int] = {}
        for r in runs_ep:
            por_classe[r.classe] = por_classe.get(r.classe, 0) + 1
        modelo["episodios"].append(
            {
                "id": ep,
                "etapas": etapas_ep,
                "comandos": comandos_ep,
                "runs": {"total": len(runs_ep), "por_classe": dict(sorted(por_classe.items()))},
            }
        )
    return modelo
