"""Comando `context`: estado da campanha em 4 `.md` gerados (PRD §7.1, §7.10).

Única peça da factory com I/O de escrita. Regras:
- calcula as 4 strings -> compara bytes -> escreve só as diferentes (atômico);
- RF3: campanha fora de `roots.saida` (legado) => **não escreve**, avisa e imprime;
- RF4: arquivo existente sem o marcador na 1ª linha => não sobrescreve, avisa;
- `--check`: não escreve nada; exit 1 se algum `.md` divergir do que seria escrito;
- `--no-write`: calcula e imprime, sem tocar no disco.
"""
from __future__ import annotations

import sys
from pathlib import Path

from core.atomicio import write_text
from core.paths import Campaign
from core.settings import load as _settings

from . import modelo as _modelo
from . import render as _render

ARQUIVOS = ("checklist.md", "moments.md", "clips.md", "assets.md")
MARCADOR = "GERADO por clippia context"


def _campanha(nome: str) -> Campaign:
    return Campaign.find(nome)


def _sobrevive(campanha: Campaign) -> bool:
    """RF3: só campanha sob `roots.saida` recebe escrita."""
    try:
        raiz = _settings().paths.raiz_saida
    except Exception:
        return False
    try:
        return campanha.root.is_relative_to(raiz)
    except (AttributeError, ValueError):
        return False


def _tem_marcador(p: Path) -> bool:
    try:
        primeira = p.read_text(encoding="utf-8-sig", errors="replace").splitlines()[:1]
    except OSError:
        return False
    return bool(primeira) and MARCADOR in primeira[0]


def _escrever(campanha: Campaign, textos: dict[str, str], *, escrever: bool) -> tuple[dict[str, str], list[str], bool]:
    """Compara e (se der) escreve os 4 `.md`. Devolve (status por arquivo, avisos, falhou)."""
    status: dict[str, str] = {}
    avisos: list[str] = []
    for nome in ARQUIVOS:
        p = campanha.documento(nome)
        novo = textos[nome].encode("utf-8")
        if p.is_file():
            if not _tem_marcador(p):
                status[nome] = "humano"
                avisos.append(f"arquivo_humano: {nome} não tem o marcador; não sobrescrito")
                continue
            if p.read_bytes() == novo:
                status[nome] = "igual"
                continue
        if not escrever:
            status[nome] = "diferente"
            continue
        try:
            write_text(p, textos[nome])
        except OSError as e:
            tmp = p.with_name(p.name + ".tmp")
            try:
                if tmp.exists():
                    tmp.unlink()
            except OSError:
                pass
            status[nome] = "erro"
            avisos.append(f"falha ao escrever {nome}: {e}")
            return status, avisos, True
        status[nome] = "escrito"
    return status, avisos, False


def cmd_context(args) -> dict:
    """`clippia context --campaign C [--episode E] [--no-write] [--check]`."""
    campanha = _campanha(args.campaign)
    episodios = (args.episode,) if getattr(args, "episode", "") else ()
    m = _modelo.montar(campanha, episodios=episodios)
    textos = {nome: _render.RENDERERS[nome](m) for nome in ARQUIVOS}

    legado = not _sobrevive(campanha)
    check = bool(getattr(args, "check", False))
    no_write = bool(getattr(args, "no_write", False))
    escrever = not (check or no_write or legado)

    avisos: list[str] = []
    if legado:
        avisos.append("legado_somente_leitura: campanha fora de roots.saida; nada foi escrito")

    status, avisos_escrita, falhou = _escrever(campanha, textos, escrever=escrever)
    avisos.extend(avisos_escrita)
    m["arquivos"] = status

    prox = m.get("proximo") or {}
    quem = "[usuário]" if prox.get("quem") == "usuario" else "[ia]"
    print(f"context: {campanha.name}")
    if prox.get("comando"):
        print(f"próximo: {prox['comando']} {quem}")
    if prox.get("motivo"):
        print(f"motivo: {prox['motivo']}")
    for a in m.get("avisos") or ():
        print(f"{a['nivel']} {a['codigo']}: {a.get('msg', '')}" + (f" (alvo: {a['alvo']})" if a.get("alvo") else ""))
    for a in avisos:
        print(f"AVISO {a}")
    print("arquivos: " + ", ".join(f"{k}={v}" for k, v in status.items()))
    if legado:
        print("")
        print(textos["checklist.md"])

    if check and any(v != "igual" for v in status.values()):
        raise SystemExit(1)
    if falhou:
        raise SystemExit(1)
    return m


def _stub(_args) -> None:
    print("moment: em construção (F6)", file=sys.stderr)
    raise SystemExit(2)


def register(sub) -> None:
    p = sub.add_parser("context", help="estado da campanha e próximos comandos")
    p.add_argument("--campaign", required=True)
    p.add_argument("--episode", default="")
    p.add_argument("--no-write", action="store_true", help="calcula e imprime, sem escrever")
    p.add_argument("--check", action="store_true", help="não escreve; sai 1 se algum .md divergir")
    p.set_defaults(fn=cmd_context)

    m = sub.add_parser("moment", help="detalhe de um momento (em construção)")
    ms = m.add_subparsers(dest="acao")
    show = ms.add_parser("show")
    show.add_argument("momento")
    show.add_argument("--campaign", required=True)
    show.add_argument("--episode", default="")
    show.set_defaults(fn=_stub)
