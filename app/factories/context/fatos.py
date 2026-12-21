"""Fatos: `Leitura` das portas -> dict plano de fatos (PRD §7.3).

O **catálogo** é a lista declarada de fatos (nome com `{e}`/`{n}`, tipo, porta):
é o que o avaliador usa para validar o `etapas.yaml`. Fato novo = campo novo de
porta (código), de propósito: fato tem schema.

Porta que levanta não derruba a leitura (G-DEGRADA): a exceção vira aviso
`leitor_falhou` e todos os fatos daquela porta ficam `desconhecido`.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from core.paths import Campaign

from .leitores import assets, clipes, config, fontes, post, rejeicoes, review, runs, tracking, transcricao
from .leitores.base import Aviso, Leitura, aviso

DESCONHECIDO = "desconhecido"


@dataclass(frozen=True)
class Fato:
    nome: str
    tipo: str  # bool | str | int | lista
    porta: str


def _f(nome: str, tipo: str, porta: str) -> Fato:
    return Fato(nome, tipo, porta)


CATALOGO: dict[str, Fato] = {
    f.nome: f
    for f in (
        _f("campanha.nome", "str", "config"),
        _f("ep.lista", "lista", "fontes"),
        _f("ep.{e}.fonte_declarada", "bool", "fontes"),
        _f("ep.{e}.fonte_arquivo", "str", "fontes"),
        _f("ep.{e}.download", "bool", "fontes"),
        _f("ep.{e}.transcricao", "bool", "transcricao"),
        _f("ep.{e}.wav", "bool", "transcricao"),
        _f("ep.{e}.alinhado", "bool", "transcricao"),
        _f("ep.{e}.saude", "str", "transcricao"),
        _f("ep.{e}.units_atual_sha1", "str", "transcricao"),
        _f("ep.{e}.sinais_ligado", "bool", "config"),
        _f("ep.{e}.sinais", "bool", "config"),
        _f("ep.{e}.runs_total", "int", "runs"),
        _f("ep.{e}.runs_velhos", "bool", "runs"),
        _f("ep.{e}.momento_pronto", "bool", "runs"),
        _f("ep.{e}.portao_aprovado", "bool", "runs"),
        _f("clipe.{n}.spec", "bool", "clipes"),
        _f("clipe.{n}.rascunho_ia", "bool", "clipes"),
        _f("clipe.{n}.estado", "str", "clipes"),
        _f("clipe.{n}.saida", "str", "clipes"),
        _f("clipe.{n}.mp4", "bool", "clipes"),
        _f("clipe.{n}.score", "bool", "clipes"),
        _f("clipe.{n}.preflight_ok", "bool", "clipes"),
        _f("clipe.{n}.preflight_erros", "int", "clipes"),
        _f("clipe.{n}.review", "str", "review"),
        _f("clipe.{n}.post_ok", "bool", "post"),
        _f("clipe.{n}.post", "str", "post"),
        _f("clipe.{n}.postado", "bool", "tracking"),
        _f("assets.total", "int", "assets"),
        _f("rejeicoes.total", "int", "rejeicoes"),
    )
}


@dataclass(frozen=True)
class Fatos:
    valores: dict[str, Any]
    episodios: tuple[str, ...]
    numeros_clipes: tuple[int, ...]
    avisos: tuple[Aviso, ...]
    leituras: dict[str, Any]

    def get(self, nome: str) -> Any:
        return self.valores.get(nome, DESCONHECIDO)


def _chamar(nome: str, fn: Callable[[], Leitura], avisos: list[Aviso]) -> Leitura | None:
    """Uma porta nunca derruba as outras: exceção vira `leitor_falhou`."""
    try:
        leitura = fn()
    except Exception as e:  # G-DEGRADA: degrada, não aborta
        avisos.append(aviso("leitor_falhou", nome, f"{type(e).__name__}: {e}"))
        return None
    avisos.extend(leitura.avisos)
    return leitura


def _sinais_em_cache(campanha: Campaign) -> bool:
    """Cache `audio_signals/*.json` (`signals/1`). [H] por campanha, não por episódio."""
    raiz = campanha.cache_dir / "audio_signals"
    try:
        return raiz.is_dir() and any(raiz.glob("*.json"))
    except OSError:
        return False


def coletar(campanha: Campaign, episodios: tuple[str, ...] = ()) -> Fatos:
    avisos: list[Aviso] = []
    leituras: dict[str, Any] = {}

    leituras["fontes"] = _chamar("fontes", lambda: fontes.ler(campanha), avisos)
    leituras["config"] = _chamar("config", lambda: config.ler(campanha), avisos)
    leituras["runs"] = None  # preenchido depois de conhecer os episódios
    leituras["clipes"] = _chamar("clipes", lambda: clipes.ler(campanha), avisos)
    leituras["review"] = _chamar("review", lambda: review.ler(campanha), avisos)
    leituras["post"] = _chamar("post", lambda: post.ler(campanha), avisos)
    leituras["tracking"] = _chamar("tracking", lambda: tracking.ler(campanha), avisos)
    leituras["assets"] = _chamar("assets", lambda: assets.ler(campanha), avisos)
    leituras["rejeicoes"] = _chamar("rejeicoes", lambda: rejeicoes.ler(campanha), avisos)

    valor_fontes = getattr(leituras["fontes"], "valor", None)
    ids = tuple(episodios) or (valor_fontes.ids if valor_fontes else ())
    if not ids:
        ids = (campanha.episode_id(),)

    leituras["runs"] = _chamar("runs", lambda: runs.ler(campanha, ids), avisos)
    leituras["transcricao"] = {
        ep: _chamar("transcricao", lambda ep=ep: transcricao.ler(campanha, ep), avisos) for ep in ids
    }

    valores: dict[str, Any] = {"campanha.nome": campanha.name, "ep.lista": list(ids)}
    valores["assets.total"] = len(getattr(getattr(leituras["assets"], "valor", None), "assets", ()))
    valor_rej = getattr(leituras["rejeicoes"], "valor", None)
    valores["rejeicoes.total"] = (
        len(valor_rej.rotulos) + len(valor_rej.erros) + len(valor_rej.exclusoes) if valor_rej else DESCONHECIDO
    )

    cfg = getattr(leituras["config"], "valor", None)
    valor_runs = getattr(leituras["runs"], "valor", None)

    for ep in ids:
        base = f"ep.{ep}."
        if leituras["fontes"] is None:
            valores[base + "fonte_declarada"] = DESCONHECIDO
            valores[base + "fonte_arquivo"] = DESCONHECIDO
            valores[base + "download"] = DESCONHECIDO
        else:
            declarada = bool(valor_fontes and valor_fontes.tem_fontes_yaml and ep in valor_fontes.ids)
            valores[base + "fonte_declarada"] = declarada
            info = next((f for f in (valor_fontes.fontes if valor_fontes else ()) if f.id == ep), None)
            valores[base + "fonte_arquivo"] = info.arquivo.name if info else DESCONHECIDO
            valores[base + "download"] = bool(info and info.existe)

        leitura_t = leituras["transcricao"][ep]
        valor_t = getattr(leitura_t, "valor", None) if leitura_t else None
        if leitura_t is None:
            for chave in ("transcricao", "wav", "alinhado", "saude", "units_atual_sha1"):
                valores[base + chave] = DESCONHECIDO
        else:
            valores[base + "transcricao"] = bool(valor_t and valor_t.tem_json)
            valores[base + "wav"] = bool(valor_t and valor_t.tem_wav)
            valores[base + "alinhado"] = bool(valor_t and valor_t.tem_alinhado)
            valores[base + "saude"] = (valor_t.health_status if valor_t else "") or DESCONHECIDO
            valores[base + "units_atual_sha1"] = (valor_t.units_atual_source_sha1 if valor_t else "") or DESCONHECIDO

        valores[base + "sinais_ligado"] = bool(cfg and cfg.sinais_ativado) if cfg else DESCONHECIDO
        valores[base + "sinais"] = _sinais_em_cache(campanha) if cfg else DESCONHECIDO

        if valor_runs is None:
            for chave in ("runs_total", "runs_velhos", "momento_pronto", "portao_aprovado"):
                valores[base + chave] = DESCONHECIDO
        else:
            do_ep = [r for r in valor_runs.runs if r.episode == ep]
            valores[base + "runs_total"] = len(do_ep)
            valores[base + "runs_velhos"] = bool(do_ep) and all(r.transcricao_velha is True for r in do_ep)
            valores[base + "momento_pronto"] = any(
                r.classe in ("aprovado", "no_portao") and r.transcricao_velha is False for r in do_ep
            )
            valores[base + "portao_aprovado"] = any(r.portao_aprovado for r in do_ep)

    valor_clipes = getattr(leituras["clipes"], "valor", None)
    numeros = tuple(c.numero for c in (valor_clipes.clipes if valor_clipes else ()))
    reviews = getattr(getattr(leituras["review"], "valor", None), "reviews", None)
    posts = getattr(getattr(leituras["post"], "valor", None), "posts", None)
    posts_tracking = getattr(getattr(leituras["tracking"], "valor", None), "posts", None)

    for n in numeros:
        base = f"clipe.{n:03d}."
        cl = next(c for c in valor_clipes.clipes if c.numero == n)
        valores[base + "spec"] = cl.clip_json is not None
        valores[base + "rascunho_ia"] = cl.estado == "rascunho_ia"
        valores[base + "estado"] = cl.estado
        valores[base + "saida"] = cl.final.recipe if cl.final else ""
        valores[base + "mp4"] = bool(cl.mp4s)
        valores[base + "score"] = cl.tem_score
        valores[base + "preflight_ok"] = bool(cl.preflight and not cl.preflight.ilegivel and not cl.preflight.erros)
        valores[base + "preflight_erros"] = len(cl.preflight.erros) if cl.preflight else 0

        if reviews is None:
            valores[base + "review"] = DESCONHECIDO
        else:
            do_clipe = [r for r in reviews if r.clip_numero == n]
            mais_recente = max(do_clipe, key=lambda r: (r.em, r.versao)) if do_clipe else None
            valores[base + "review"] = mais_recente.estado if mais_recente else ""

        if posts is None:
            valores[base + "post_ok"] = DESCONHECIDO
            valores[base + "post"] = DESCONHECIDO
        else:
            info = next((p for p in posts if p.clip_numero == n), None)
            valores[base + "post_ok"] = bool(info and info.post_ok)
            valores[base + "post"] = "ok" if info and info.post_ok else ("legado" if info and info.post_md else "ausente")

        if posts_tracking is None:
            valores[base + "postado"] = DESCONHECIDO
        else:
            clip_id = f"C{n:02d}"
            valores[base + "postado"] = any(p.clip_id == clip_id and p.status == "posted" for p in posts_tracking)

    return Fatos(
        valores=valores,
        episodios=ids,
        numeros_clipes=numeros,
        avisos=tuple(avisos),
        leituras=leituras,
    )
