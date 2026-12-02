"""Julgamento cego (itens C01, C02...; o id do item é o id do clipe, se virar corte): junta o top-N de vários métodos, embaralha, esconde a origem e coleta notas 0/1/2.

Notas: 0 = não cortaria, 1 = talvez, 2 = cortaria. A chave (item -> métodos) fica em chave.json e só é
lida em `score`. As notas viram rótulos acumulados em avaliacao/rotulos.jsonl (o gabarito que cresce).
"""
from __future__ import annotations

import csv
import random
from datetime import datetime
from pathlib import Path

from core.atomicio import append_jsonl, read_json, write_json, write_text
from core.contracts import UnitIndex
from .metrics import iou


def build(idx: UnitIndex, runs: dict[str, dict], top: int, out_dir: Path, seed: int = 7) -> int:
    """runs: {run_id: moments_doc}. Itens com IoU >= 0,5 entre métodos viram um só."""
    items: list[dict] = []
    for run_id, doc in runs.items():
        method = doc["method"]["name"]
        for m in sorted(doc["moments"], key=lambda x: x["rank"])[:top]:
            for it in items:
                if iou((it["start"], it["end"]), (m["start"], m["end"])) >= 0.5:
                    it["origens"].append({"run": run_id, "method": method, "rank": m["rank"]})
                    break
            else:
                items.append({"start": m["start"], "end": m["end"], "u_start": m["u_start"], "u_end": m["u_end"],
                              "origens": [{"run": run_id, "method": method, "rank": m["rank"]}]})
    random.Random(seed).shuffle(items)
    out_dir.mkdir(parents=True, exist_ok=True)
    key = {}
    md = ["# Julgamento cego", "",
          "Dê nota a cada trecho em `julgamento_cego.csv` (coluna `nota`): **2** = eu cortaria, **1** = talvez, **0** = não.",
          "O texto está aqui; para ver o vídeo, abra o tempo indicado no LosslessCut.", ""]
    rows = []
    for n, it in enumerate(items, start=1):
        iid = f"C{n:02d}"      # mesmo id do clipe em cuts/C##
        i, j = idx.span(it["u_start"], it["u_end"])
        key[iid] = it
        rows.append({"item": iid, "inicio": f"{it['start'] // 60:.0f}:{it['start'] % 60:04.1f}",
                     "fim": f"{it['end'] // 60:.0f}:{it['end'] % 60:04.1f}", "dur_s": f"{it['end'] - it['start']:.0f}", "nota": ""})
        md += [f"## {iid} · {rows[-1]['inicio']} → {rows[-1]['fim']} ({rows[-1]['dur_s']} s)", "", idx.text(i, j), ""]
    with (out_dir / "julgamento_cego.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["item", "inicio", "fim", "dur_s", "nota"])
        w.writeheader()
        w.writerows(rows)
    write_text(out_dir / "julgamento_cego.md", "\n".join(md))
    write_json(out_dir / "chave.json", {"top": top, "seed": seed, "runs": list(runs), "itens": key}, indent=1)
    return len(items)


def score(blind_dir: Path, rotulos: Path, episode: str) -> dict:
    key = read_json(blind_dir / "chave.json")
    with (blind_dir / "julgamento_cego.csv").open(encoding="utf-8", newline="") as f:
        notas = {r["item"]: r["nota"].strip() for r in csv.DictReader(f)}
    missing = [k for k, v in notas.items() if v not in ("0", "1", "2")]
    if missing:
        raise SystemExit(f"faltam notas (0/1/2) em: {', '.join(missing)}")
    per_method: dict[str, list[int]] = {}
    now = datetime.now().isoformat(timespec="seconds")
    for iid, it in key["itens"].items():
        nota = int(notas[iid])
        for o in it["origens"]:
            per_method.setdefault(o["method"], []).append(nota)
        append_jsonl(rotulos, {"episode": episode, "start": it["start"], "end": it["end"], "nota": nota,
                               "origens": it["origens"], "blind": blind_dir.name, "date": now})
    return {m: {"n": len(v), f"P@{key['top']}": round(sum(x >= 1 for x in v) / len(v), 3),
                "cortaria(2)": round(sum(x == 2 for x in v) / len(v), 3), "nota_media": round(sum(v) / len(v), 2)}
            for m, v in per_method.items()}
