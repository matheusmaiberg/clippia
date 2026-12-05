"""Comandos da factory eval: eval (gabarito prata), blind (julgamento cego), score (notas do cego)."""
from __future__ import annotations

import time

from core.atomicio import read_json
from core.cliargs import add_campaign_args
from core.paths import Campaign
from core.units_index import units_for
from factories import stages  # noqa: F401  (registra o estágio units, usado por units_for)
from ..sources import llc
from . import blind, metrics, silver


def cmd_eval(a) -> None:
    c = Campaign.find(a.campaign)
    _, idx = units_for(c, a.episode)
    cuts = llc.read_cuts(llc.find_llc(c.bruto)) if llc.find_llc(c.bruto) else []
    for rid in a.runs:
        doc = read_json(c.runs / rid / "moments.json")
        t_min = doc["method"]["params"].get("t_min", 0.0)
        sil = silver.load(c.avaliacao / "prata.json", t_min)
        h = metrics.hit_at_k(doc["moments"], sil, a.k)
        be = metrics.border_error(doc["moments"], cuts)
        print(f"{rid} [{doc['method']['name']}]  prata hit@{a.k}: {h['acertos']}/{h['total']}  {h['por_item']}  | borda vs cortes manuais: {be}")


def cmd_blind(a) -> None:
    c = Campaign.find(a.campaign)
    _, idx = units_for(c, a.episode)
    runs = {rid: read_json(c.runs / rid / "moments.json") for rid in a.runs}
    out = c.runs / f"blind_{time.strftime('%Y%m%d-%H%M%S')}"
    n = blind.build(idx, runs, a.top, out)
    print(f"{n} itens únicos -> {out / 'julgamento_cego.md'} (notas em julgamento_cego.csv)")


def cmd_score(a) -> None:
    c = Campaign.find(a.campaign)
    res = blind.score(c.runs / a.blind, c.rotulos, c.transcript(a.episode).stem)
    for m, r in res.items():
        print(m, r)


def register(sub) -> None:
    sp = sub.add_parser("eval"); add_campaign_args(sp); sp.set_defaults(fn=cmd_eval)
    sp.add_argument("runs", nargs="+"); sp.add_argument("--k", type=int, default=10)
    sp = sub.add_parser("blind"); add_campaign_args(sp); sp.set_defaults(fn=cmd_blind)
    sp.add_argument("runs", nargs="+"); sp.add_argument("--top", type=int, default=10)
    sp = sub.add_parser("score"); add_campaign_args(sp); sp.set_defaults(fn=cmd_score)
    sp.add_argument("--blind", required=True)
