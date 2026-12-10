"""Renderers **puros** do `context/1` (PRD §7.9): 4 `.md` a partir do dict.

Sem I/O, sem `core.paths`, sem `leitores`: entrada = dict, saída = `str` (LF).
Mesma entrada -> mesma string (bytes), sempre: nada de relógio aqui.
"""
from __future__ import annotations

from typing import Any

LIMITE_MOMENTOS = 30
LIMITE_CLIPES_CHECKLIST = 10
LIMITE_AVISOS_CHECKLIST = 8
LIMIAR_DEDUP = 0.6


def _cabecalho(m: dict[str, Any]) -> str:
    return (
        "<!-- GERADO por clippia context (context/1) — "
        f"entradas={str(m.get('entradas_sha1', ''))[:12]} — "
        f"dados_ate={m.get('dados_ate', '')} — "
        f"NÃO EDITE: rode `clippia context --campaign {m.get('campanha', '')}` -->"
    )


def _num(v: Any, casas: int = 1) -> str:
    try:
        return f"{float(v):.{casas}f}"
    except (TypeError, ValueError):
        return "-"


def _t(v: Any) -> str:
    return "—" if v is None or v == "" else str(v)


def _etiqueta_quem(quem: str) -> str:
    return "[usuário]" if quem == "usuario" else "[ia]"


def _estado_legivel(status: str) -> str:
    return {"ok": "ok", "falta": "falta", "?": "?", "na": "n/a"}.get(status, status)


def _nome_clipe(pasta: str) -> str:
    """`001 Clipe Um` -> `Clipe Um` (o número já está na coluna)."""
    nome = str(pasta)
    if len(nome) > 4 and nome[:3].isdigit() and nome[3] == " ":
        return nome[4:]
    return nome


def checklist(m: dict[str, Any]) -> str:
    """Checklist: próximo comando, avisos e estado por etapa/clipe."""
    linhas: list[str] = [_cabecalho(m), ""]
    prox = m.get("proximo") or {}
    linhas.append(f"# Checklist — {m.get('campanha', '')}")
    if prox.get("comando"):
        linhas.append(f"Próximo: `{prox['comando']}`")
        linhas.append(f"Quem: {_etiqueta_quem(str(prox.get('quem', '')))}")
    if prox.get("motivo"):
        linhas.append(f"Motivo: {prox['motivo']}")
    linhas.append("")

    avisos = list(m.get("avisos") or ())
    linhas.append(f"## Avisos ({len(avisos)})")
    if not avisos:
        linhas.append("- nenhum")
    else:
        for a in avisos[:LIMITE_AVISOS_CHECKLIST]:
            alvo = f" (alvo: {a['alvo']})" if a.get("alvo") else ""
            linhas.append(f"- {a['nivel']} {a['codigo']}: {a.get('msg', '')}{alvo}")
        if len(avisos) > LIMITE_AVISOS_CHECKLIST:
            linhas.append(f"- … (+{len(avisos) - LIMITE_AVISOS_CHECKLIST} avisos)")
    linhas.append("")

    for ep in m.get("episodios") or ():
        etapas = ep.get("etapas") or {}
        comandos = ep.get("comandos") or {}
        linhas.append(f"## Episódio {ep.get('id', '')}")
        linhas.append("")
        linhas.append("| Etapa | Estado | Próximo |")
        linhas.append("|---|---|---|")
        for etapa, status in etapas.items():
            comando = comandos.get(etapa) or ""
            prox_txt = f"`{comando}`" if comando and status != "ok" else ""
            linhas.append(f"| {etapa} | {_estado_legivel(str(status))} | {prox_txt} |")
        runs = ep.get("runs") or {}
        por_classe = runs.get("por_classe") or {}
        resumo = ", ".join(f"{k}: {v}" for k, v in por_classe.items())
        linhas.append("")
        linhas.append(f"Runs: {runs.get('total', 0)} ({resumo})")
        linhas.append("")

    clipes = list(m.get("clipes") or ())
    linhas.append(f"## Clipes ({len(clipes)})")
    if not clipes:
        linhas.append("- nenhum")
        linhas.append("")
    else:
        linhas.append("| Clipe | Momento | Estado | Review | Post | Postado | Próximo |")
        linhas.append("|---|---|---|---|---|---|---|")
        for c in clipes[:LIMITE_CLIPES_CHECKLIST]:
            momento = (c.get("momento") or {}).get("m") or "—"
            review = (c.get("review") or {}).get("estado") or "—"
            prox_c = (c.get("proximo") or {}).get("comando") or ""
            prox_txt = f"`{prox_c}` {_etiqueta_quem(str((c.get('proximo') or {}).get('quem', '')))}" if prox_c else ""
            linhas.append(
                f"| {c.get('n', 0):03d} {_nome_clipe(c.get('pasta', ''))} | {momento} | {c.get('estado', '')} | "
                f"{review} | {c.get('post', '')} | {'sim' if c.get('postado') else 'não'} | {prox_txt} |"
            )
        if len(clipes) > LIMITE_CLIPES_CHECKLIST:
            linhas.append(f"| … (+{len(clipes) - LIMITE_CLIPES_CHECKLIST} clipes) | | | | | | |")
        linhas.append("")

    momentos = m.get("momentos") or {}
    linhas.append(
        f"## Momentos ({momentos.get('unicos', 0)} únicos de {momentos.get('registros', 0)} registros, "
        f"{momentos.get('livres', 0)} livres)"
    )
    return "\n".join(linhas) + "\n"


def moments(m: dict[str, Any]) -> str:
    """Momentos: top 30 (livres primeiro), com o id canônico ao lado do apelido."""
    momentos = m.get("momentos") or {}
    itens = list(momentos.get("itens") or ())
    linhas: list[str] = [_cabecalho(m), ""]
    linhas.append(f"# Momentos — {m.get('campanha', '')} — {momentos.get('unicos', 0)} únicos de {momentos.get('registros', 0)} registros")
    linhas.append(
        f"Limiar: sobreposição ≥ {_num(LIMIAR_DEDUP, 1)} em segundos (ligação completa). "
        f"Detalhe: `clippia moment show M01 --campaign {m.get('campanha', '')}`."
    )
    velhos = [i for i in itens if i.get("transcricao_velha")]
    if velhos:
        linhas.append(
            f"⚠ {len(velhos)} momento(s) em transcrição velha: use `--segs INI-FIM` (segundos), não `--moment`."
        )
    linhas.append("")
    linhas.append("| M | Início–fim (s) | Título | Votos | Runs | Estado | Id canônico |")
    linhas.append("|---|---|---|---|---|---|---|")
    for i in itens[:LIMITE_MOMENTOS]:
        estado = str(i.get("estado", ""))
        clipes = i.get("clipes") or ()
        if estado == "usado" and clipes:
            estado = "usado: " + ", ".join(clipes)
        linhas.append(
            f"| {i.get('m', '')} | {_num(i.get('start'))}–{_num(i.get('end'))} | {i.get('titulo', '')} | "
            f"{i.get('votos', 0)} | {i.get('runs', 0)} | {estado} | {i.get('id', '')} |"
        )
    if len(itens) > LIMITE_MOMENTOS:
        linhas.append(f"| … (+{len(itens) - LIMITE_MOMENTOS} momentos) | | | | | | |")
    return "\n".join(linhas) + "\n"


def clips(m: dict[str, Any]) -> str:
    """Uma seção por clipe: versão final, momento, pré-voo, review, post e assets."""
    linhas: list[str] = [_cabecalho(m), ""]
    linhas.append(f"# Clipes — {m.get('campanha', '')} — {len(m.get('clipes') or ())}")
    linhas.append("")
    for c in m.get("clipes") or ():
        final = c.get("final") or {}
        momento = c.get("momento") or {}
        review = c.get("review") or {}
        pre = c.get("preflight") or {}
        linhas.append(f"## {c.get('n', 0):03d} {_nome_clipe(c.get('pasta', ''))}")
        linhas.append(f"- layout: {c.get('layout', '')}")
        versoes = ", ".join(c.get("versoes") or ()) or "—"
        linhas.append(f"- versões: {versoes}")
        if final:
            linhas.append(
                f"- final: {final.get('versao', '')} ({final.get('mp4', '')}; regra {final.get('regra', '')})"
            )
        else:
            linhas.append("- final: —")
        if momento:
            linhas.append(
                f"- momento: {momento.get('m', '')} ({momento.get('id', '')}; cobertura {_num(momento.get('cobertura'), 2)})"
            )
        else:
            linhas.append("- momento: —")
        codigos = ", ".join(pre.get("codigos") or ()) or "—"
        linhas.append(f"- pré-voo: {pre.get('erro', 0)} erro(s), {pre.get('aviso', 0)} aviso(s) [{codigos}]")
        linhas.append(f"- score: {'sim' if c.get('score') else 'não'}")
        sha = str(review.get("mp4_sha1") or "")
        linhas.append(
            f"- review: {review.get('estado', '—')}"
            + (f" (sha {sha[:8]})" if sha else "")
        )
        linhas.append(f"- post: {c.get('post', '—')}")
        plataformas = ", ".join(c.get("postado_plataformas") or ()) or "—"
        linhas.append(f"- postado: {plataformas}")
        assets = ", ".join(c.get("assets") or ()) or "—"
        linhas.append(f"- assets: {assets}")
        prox_c = (c.get("proximo") or {}).get("comando") or ""
        if prox_c:
            linhas.append(f"- próximo: `{prox_c}` {_etiqueta_quem(str((c.get('proximo') or {}).get('quem', '')))}")
        linhas.append("")
    return "\n".join(linhas) + "\n"


def assets(m: dict[str, Any]) -> str:
    """Uma linha por item do manifesto + divergências de `usado_em`."""
    itens = list(m.get("assets") or ())
    linhas: list[str] = [_cabecalho(m), ""]
    linhas.append(f"# Assets — {m.get('campanha', '')} — {len(itens)}")
    linhas.append("")
    linhas.append("| Asset | Arquivo | Ação | Logos | IA | Usado no manifesto | Usado nos clipes |")
    linhas.append("|---|---|---|---|---|---|---|")
    for a in itens:
        acao = a.get("acao") or "sem meta.json"
        logos = ", ".join(a.get("logos") or ()) or "não revisado"
        manifesto = ", ".join(a.get("usado_em_manifesto") or ()) or "—"
        nos_clipes = ", ".join(a.get("usado_em_clip_json") or ()) or "—"
        linhas.append(
            f"| {a.get('id', '')} | {a.get('arquivo', '')} | {acao} | {logos} | "
            f"{'sim' if a.get('ia_gerado') else 'não'} | {manifesto} | {nos_clipes} |"
        )
    divergentes = [
        a
        for a in itens
        if (a.get("usado_em_manifesto") or []) and not (a.get("usado_em_clip_json") or [])
    ]
    if divergentes:
        linhas.append("")
        linhas.append(
            f"⚠ {len(divergentes)} asset(s) citados no manifesto e em nenhum clip.json: "
            + ", ".join(str(a.get("id", "")) for a in divergentes)
        )
    return "\n".join(linhas) + "\n"


RENDERERS = {
    "checklist.md": checklist,
    "moments.md": moments,
    "clips.md": clips,
    "assets.md": assets,
}
