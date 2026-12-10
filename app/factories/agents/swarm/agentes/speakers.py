"""Quem fala por unidade, SEM LLM: a câmera ativa no meio da unidade (mesma técnica do pré-voo: `edit/camera.classify` contra os frames de
referência de `<campanha>/cameras/cameras.json`; o podcast corta para quem fala). Usado para CONFERIR o `narrator` das fichas do episode_map.
Custo: 1 frame (~0,2 s de ffmpeg) por unidade amostrada; cache em .cache/swarm/speakers_<units_sha1>.json (regenerável). Sem vídeo/ffmpeg/cameras.json
=> devolve {} e o chamador marca "não verificado" (nunca inventa). Câmera de anúncio e plano aberto não contam como falante.
"""
from __future__ import annotations

from core.atomicio import read_json, write_json

NOT_SPEAKERS = ("WIDE", "AD")


def _source(c, episode: str = ""):
    """Live declarada em fontes.yaml — nunca glob solto em bruto/."""
    from core import sources
    return sources.caminho(c, episode)


def _cache_path(c, units_key: str):
    return c.cache_dir / "swarm" / f"speakers_{units_key[:16]}.json"


def sample_uids(idx, u_start: str, u_end: str, n: int = 14) -> list[str]:
    """Até n unidades espalhadas na faixa [u_start, u_end] (as extremidades entram)."""
    i, j = idx.span(u_start, u_end)
    ks = list(range(i, j + 1))
    if len(ks) > n:
        ks = [ks[round(x * (len(ks) - 1) / (n - 1))] for x in range(n)]
    return [idx.units[k].uid for k in ks]


def speaker_track(c, idx, units_key: str, uids: list[str], log=None, episode: str = "") -> dict[str, str]:
    """{uid: BRIGGS|ZACH|WIDE|AD|?}. Só calcula o que falta no cache. {} se não há como medir."""
    cams = c.cameras / "cameras.json"
    src = _source(c, episode)
    if not cams.exists() or src is None:
        return {}
    cache = _cache_path(c, units_key)
    have = read_json(cache) if cache.exists() else {}
    todo = [u for u in dict.fromkeys(uids) if u not in have]
    if todo:
        try:
            from factories.edit.api import camera
            cfg = read_json(cams)
            refs = camera.load_refs(c.cameras)
            for u in todo:
                un = idx.units[idx.pos[u]]
                try:
                    cid, _ = camera.classify(camera.thumb_for(src, (un.start + un.end) / 2, refs), refs)
                except RuntimeError:
                    cid = None
                have[u] = "?" if cid is None else ("AD" if cfg.get(cid, {}).get("kind") == "ad" else cfg.get(cid, {}).get("speaker", cid).upper())
            write_json(cache, have)
        except Exception as e:                          # ffmpeg/numpy ausente: o mapa segue sem a checagem
            if log:
                log(f"  speakers: indisponível ({type(e).__name__}: {str(e)[:120]})")
            return {u: have[u] for u in uids if u in have}
    return {u: have[u] for u in uids if u in have}


def shares(idx, track: dict[str, str], uids: list[str]) -> dict[str, float]:
    """Participação de cada falante entre as unidades amostradas com falante conhecido (peso = duração da unidade)."""
    tot: dict[str, float] = {}
    for u in uids:
        s = track.get(u)
        if s and s not in NOT_SPEAKERS and s != "?":
            tot[s] = tot.get(s, 0.0) + idx.units[idx.pos[u]].dur
    z = sum(tot.values())
    return {k: round(v / z, 3) for k, v in sorted(tot.items(), key=lambda kv: -kv[1])} if z else {}


def narrator_to_speaker(name: str, aliases: dict[str, str]) -> str | None:
    n = (name or "").lower()
    return next((v for k, v in aliases.items() if k in n), None)


def check_narrator(idx, track: dict[str, str], uids: list[str], narrator: str, aliases: dict[str, str]) -> dict:
    """-> {status: ok|inconsistente|nao_verificado, claimed, dominant, shares}. Inconsistente: quem a câmera mostra falando a maior parte da
    faixa (>= 55% das unidades com falante) não é o narrador declarado e o declarado tem < 35%."""
    sh = shares(idx, track, uids)
    claimed = narrator_to_speaker(narrator, aliases)
    if not sh:
        return {"status": "nao_verificado", "claimed": claimed, "dominant": None, "shares": {}, "motivo": "sem câmera/vídeo para medir"}
    dom = next(iter(sh))
    if claimed is None:
        return {"status": "nao_verificado", "claimed": None, "dominant": dom, "shares": sh, "motivo": f"narrador «{narrator}» não é Briggs/Zach; câmera mostra {dom}"}
    if dom != claimed and sh.get(dom, 0) >= 0.55 and sh.get(claimed, 0) < 0.35:
        return {"status": "inconsistente", "claimed": claimed, "dominant": dom, "shares": sh,
                "motivo": f"ficha diz que {claimed} narra, mas a câmera mostra {dom} falando {sh[dom]:.0%} da história"}
    return {"status": "ok", "claimed": claimed, "dominant": dom, "shares": sh}


# ---------------------------------------------------------------- câmera por unidade (pré-portão: logo no quadro e apresentador em quadro)
def camera_track(c, idx, units_key: str, uids: list[str], log=None, episode: str = "") -> dict[str, str]:
    """{uid: id da câmera em cameras.json | '?'} pela câmera ativa no meio da unidade (mesma técnica de `speaker_track`; cache próprio cams_<units_sha1>.json). {} se não há como medir."""
    cams = c.cameras / "cameras.json"
    src = _source(c, episode)
    if not cams.exists() or src is None:
        return {}
    cache = c.cache_dir / "swarm" / f"cams_{units_key[:16]}.json"
    have = read_json(cache) if cache.exists() else {}
    todo = [u for u in dict.fromkeys(uids) if u not in have]
    if todo:
        try:
            from factories.edit.api import camera
            refs = camera.load_refs(c.cameras)
            for u in todo:
                un = idx.units[idx.pos[u]]
                try:
                    cid, _ = camera.classify(camera.thumb_for(src, (un.start + un.end) / 2, refs), refs)
                except RuntimeError:
                    cid = None
                have[u] = "?" if cid is None else cid
            write_json(cache, have)
        except Exception as e:
            if log:
                log(f"  camera_track: indisponível ({type(e).__name__}: {str(e)[:120]})")
    return {u: have[u] for u in uids if u in have}


def speaker_of(cid: str, cams_cfg: dict) -> str:
    """Rótulo de quem fala na câmera `cid` (AD/WIDE/?/nome em maiúsculas), a mesma regra de `speaker_track`."""
    if cid == "?" or cid not in cams_cfg:
        return "?"
    cfg = cams_cfg[cid]
    return "AD" if cfg.get("kind") == "ad" else str(cfg.get("speaker", cid)).upper()
