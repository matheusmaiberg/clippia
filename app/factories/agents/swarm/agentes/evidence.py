"""Evidência do motor antigo (factories/moments), SEM reimplementar sinais: por unidade, as marcas de `heuristic.unit_features`
(exclamação, palavra forte, risada/reação no TEXTO, marcador de história, patrocínio), pausa antes da unidade (gap entre fim e início
do alinhamento do faster-whisper) e o capítulo do YouTube (yt_meta.json). O motor heurístico também vota (`heuristic_moments`).
Heatmap do YouTube ("mais reassistidos", yt_meta.heatmap, ~100 faixas): quando o vídeo tem, cada unidade ganha {calor pico|alto} (top 10% / top 25% das faixas do vídeo);
quando NÃO tem (ex.: o episódio do Briggs), nada é inventado. Loudness não existe nos artefatos.
"""
from __future__ import annotations

import re

from core.atomicio import read_json
from core.contracts import DUR_MAX, DUR_MIN

from factories.moments import heuristic

LEGENDA = ("Marcas entre chaves (do motor antigo, por regra de texto/tempo; podem errar): excl = exclamação; forte = palavra forte; "
           "risada = risada/reação escrita no texto; hist = marcador de história; PATROCINIO = trecho de patrocínio; pausa Ns = silêncio de N s antes da unidade. "
           "calor pico/alto = trecho entre os mais reassistidos do vídeo no YouTube (heatmap real; só aparece quando o vídeo tem heatmap). "
           "grito/reacao = reação ACÚSTICA medida no áudio (motor de eventos; só quando a campanha ativa `sinais`), com `pico +Nd B` = quanto o pico "
           "da unidade se ergue acima da base de fala do próprio episódio.")
PAUSE_MIN_S = 1.5
PICO_MARK_DB = 5.0
NOME = {"excl": "excl", "intense": "forte", "laugh": "risada", "story": "hist", "sponsor": "PATROCINIO"}


def chapter_list(c) -> list[tuple[str, float, float]]:
    p = c.transcricao / "yt_meta.json"
    if not p.exists():
        return []
    chs = read_json(p).get("chapters") or [] 
    return [(ch["title"], float(ch["start_time"]), float(chs[k + 1]["start_time"]) if k + 1 < len(chs) else 1e9) for k, ch in enumerate(chs)]


def exclude_ranges(c, pattern: str = "") -> list[tuple[float, float]]:
    """Faixas (s do episódio) fora da descoberta: capítulos cujo título casa `pattern` + `<campanha>/exclusoes.json`
    ({"chapter_patterns": [...], "ranges": [{"start", "end", "motivo"}]}), p.ex. barra com logos de terceiros que a campanha proíbe."""
    out = [(a, b) for t, a, b in chapter_list(c) if pattern and re.search(pattern, t, re.I)]
    f = c.config("exclusoes.json")
    if f.exists():
        cfg = read_json(f)
        out += [(a, b) for t, a, b in chapter_list(c) for pat in cfg.get("chapter_patterns", []) if re.search(pat, t, re.I)]
        out += [(float(r["start"]), float(r["end"])) for r in cfg.get("ranges", [])]
    return sorted(set(out))


def heat_levels(c) -> list[tuple[float, float, float]]:
    """Faixas (início, fim, valor 0-1) do heatmap do YouTube; [] quando o vídeo não tem."""
    p = c.transcricao / "yt_meta.json"
    hm = (read_json(p).get("heatmap") or []) if p.exists() else []
    return [(float(h["start_time"]), float(h["end_time"]), float(h["value"])) for h in hm]


def heat_of(hm: list[tuple[float, float, float]], t0: float, t1: float) -> float:
    """Calor médio (0-1) das faixas que tocam [t0, t1]; 0 sem heatmap."""
    vs = [v for a, b, v in hm if a < t1 and b > t0]
    return sum(vs) / len(vs) if vs else 0.0


def tags(idx, c=None, episode: str | None = None) -> dict[str, str]:
    out = {}
    hm = heat_levels(c) if c is not None else []
    vals = sorted((v for _, _, v in hm), reverse=True)
    p10, p25 = (vals[max(int(len(vals) * 0.10) - 1, 0)], vals[max(int(len(vals) * 0.25) - 1, 0)]) if vals else (2.0, 2.0)
    sig: dict[str, dict] = {}
    if c is not None and episode:
        try:
            from factories.moments import signals as S
            sig = S.marks(S.load(c, episode, idx))
        except Exception:
            sig = {}
    for k, u in enumerate(idx.units):
        t = [NOME[n] for n, v in heuristic.unit_features(u.text).items() if v and n in NOME]
        m = sig.get(u.uid)
        if m:
            if m.get("grito"):
                t.append("grito")
            elif m.get("reacao"):
                t.append("reacao")
            if m.get("pico_db", 0.0) >= PICO_MARK_DB:
                t.append(f"pico +{m['pico_db']:.0f}dB")
        if hm:
            h = heat_of(hm, u.start, u.end)
            if h >= p10:
                t.append("calor pico")
            elif h >= p25:
                t.append("calor alto")
        if k and u.start - idx.units[k - 1].end >= PAUSE_MIN_S:
            t.append(f"pausa {u.start - idx.units[k - 1].end:.0f}s")
        if t:
            out[u.uid] = "{" + ",".join(t) + "}"
    return out


def blocked(u, t_min: float, excl: list[tuple[float, float]]) -> str | None:
    """Motivo pelo qual a unidade não pode entrar na entrada dos agentes nem num clipe: antes do t_min da campanha ou dentro de faixa excluída (exclusoes.json)."""
    if u.start < t_min - 1e-6:
        return "antes_do_t_min"
    if any(u.start < b and u.end > a for a, b in excl):
        return "faixa_excluida"
    return None


def touches_blocked(idx, ks, t_min: float, excl: list[tuple[float, float]]) -> str | None:
    """Primeiro motivo de bloqueio entre as unidades de índice `ks` (None = nenhuma toca região bloqueada)."""
    for k in ks:
        r = blocked(idx.units[k], t_min, excl)
        if r:
            return r
    return None


def allowed_index(idx, t_min: float, excl: list[tuple[float, float]]):
    """UnitIndex só com as unidades permitidas (para montar a ENTRADA dos agentes sem o trecho antes do t_min nem as faixas excluídas)."""
    from core.contracts import UnitIndex
    return UnitIndex([u for u in idx.units if not blocked(u, t_min, excl)])


def exclusion_note(a: float, b: float, why: str = "") -> str:
    return f"[faixa excluída da campanha: {a:.0f}–{b:.0f} s{(' (' + why + ')') if why else ''}; nada daqui pode virar clipe]"


def annotated_units(c, idx, t_min: float = 0.0, excl: list[tuple[float, float]] | None = None,
                    episode: str | None = None) -> str:
    """Unidades `[uID | s] {marcas} texto`, com o capítulo do YouTube como cabeçalho quando muda. Unidades antes do `t_min` e em faixas excluídas SAEM da entrada
    (as faixas viram uma linha `[faixa excluída ...]`; o IDs restantes não mudam). `episode` liga as marcas acústicas (grito/reacao) quando a campanha as tem."""
    tg, chs, lines, cur = tags(idx, c, episode), chapter_list(c), [], None
    excl = excl or []
    gap_open = None
    for u in idx.units:
        why = blocked(u, t_min, excl)
        if why:
            if why == "faixa_excluida":
                rg = next((x for x in excl if u.start < x[1] and u.end > x[0]), (u.start, u.end))
                if gap_open != rg:
                    lines.append(exclusion_note(*rg))
                    gap_open = rg
            continue
        gap_open = None
        ch = next((t for t, a, b in chs if a <= u.start < b), None)
        if ch != cur:
            lines.append(f"### Capítulo do YouTube: {ch}")
            cur = ch
        lines.append(f"[{u.uid} | {u.start:.0f}]{(' ' + tg[u.uid]) if u.uid in tg else ''} {u.text}")
    return "\n".join(lines)


def heuristic_moments(c, idx, t_min: float, top: int = 10) -> list[dict]:
    """Voto determinístico do motor antigo (0 requisição): mesma chamada do `find --method heuristic`."""
    return heuristic.find_moments(idx, min_dur=DUR_MIN, max_dur=DUR_MAX, t_min=t_min, exclude=exclude_ranges(c), top=top)
