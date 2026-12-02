"""Métricas sobre moments.json. Um avaliador só, para todo método.

Um momento 'acerta' um item de gabarito se IoU >= 0,3 ou se a interseção cobre >= 50% do menor dos dois
(item de gabarito aproximado + momento curto: a cobertura evita punir bordas diferentes).
"""
from __future__ import annotations

Interval = tuple[float, float]


def inter(a: Interval, b: Interval) -> float:
    return max(0.0, min(a[1], b[1]) - max(a[0], b[0]))


def iou(a: Interval, b: Interval) -> float:
    i = inter(a, b)
    u = (a[1] - a[0]) + (b[1] - b[0]) - i
    return i / u if u > 0 else 0.0


def matches(sil: Interval, mom: Interval, iou_min: float = 0.3, cov_min: float = 0.5) -> bool:
    smaller = min(sil[1] - sil[0], mom[1] - mom[0])
    return iou(sil, mom) >= iou_min or (smaller > 0 and inter(sil, mom) / smaller >= cov_min)


def hit_at_k(moments: list[dict], silver: list[dict], k: int) -> dict:
    top = sorted(moments, key=lambda m: m["rank"])[:k]
    per = {}
    for s in silver:
        hit = next((m["rank"] for m in top if matches((s["start"], s["end"]), (m["start"], m["end"]))), None)
        per[s["id"]] = hit
    got = sum(v is not None for v in per.values())
    return {"k": k, "acertos": got, "total": len(silver), "por_item": per}


def border_error(moments: list[dict], cuts: list[Interval]) -> dict | None:
    """Mediana de |Δinício| e |Δfim| contra o corte manual de maior IoU (só momentos que cruzam algum corte)."""
    ds, de = [], []
    for m in moments:
        best = max(cuts, key=lambda c: iou(c, (m["start"], m["end"])), default=None)
        if best and iou(best, (m["start"], m["end"])) > 0:
            ds.append(abs(m["start"] - best[0]))
            de.append(abs(m["end"] - best[1]))
    if not ds:
        return None
    med = lambda xs: sorted(xs)[len(xs) // 2]
    return {"n": len(ds), "mediana_inicio_s": round(med(ds), 2), "mediana_fim_s": round(med(de), 2)}
