#!/usr/bin/env python3
"""Inventario completo de uma timeline do Concat a partir do project.concat.

Uso (Windows/PowerShell, a partir da raiz do repo Clippia):
  py -3.12 .claude/skills/clipper/concat/scripts/inventario_timeline.py `
    "C:\\Users\\mathe\\Desktop\\Concat\\DC 002\\project.concat" --timeline tl2723
  py -3.12 .claude/skills/clipper/concat/scripts/inventario_timeline.py `
    "...\\project.concat" --timeline "C11c" --at 17.111 --delta 3.8 --format csv --out inventario.csv

Sem --timeline usa a timeline ativa (view.showing). Com --at/--delta classifica
cada clip para uma insercao em P com ripple +delta:
  KEEP (termina antes/depois sem cruzar), MOVE (comeca em/depois de P),
  FULLSPAN_EXTEND_OR_SPLIT (span inteiro 0..fim: estender ou splitar),
  CROSSING_SPLIT_OR_EXTEND (atravessa P: decidir split ou extend).
Tempos do documento sao ticks; TPS padrao 705600000 (validado no DC 002:
clips de 3.351s = 2364465600 ticks). So stdlib; nao escreve no projeto.
"""
import argparse
import csv
import io
import json
import sys

TPS_DEFAULT = 705600000


def media_id_of(content):
    if not isinstance(content, dict):
        return ""
    m = content.get("media")
    if isinstance(m, str):
        return m
    if isinstance(m, dict):
        return m.get("media") or ""
    return ""


def kind_of(item, media):
    content = item.get("content") or {}
    if not isinstance(content, dict):
        return "?"
    if "media" in content:
        mid = media_id_of(content)
        minfo = media.get(mid or "", {})
        if minfo.get("kind"):
            return minfo["kind"]
        if minfo.get("video_codec") or minfo.get("size"):
            return "video"
        return "audio"
    for key in ("title", "shape", "layer", "effect", "transition", "text"):
        if key in content:
            return "text" if key == "title" else key
    return next(iter(content), "?")


def display_name(item, media):
    if item.get("name"):
        return item["name"]
    content = item.get("content") or {}
    if not isinstance(content, dict):
        return ""
    if "title" in content:
        return (content.get("title") or {}).get("content", "")
    mid = media_id_of(content)
    if mid and mid in media:
        return media[mid].get("name", mid)
    return ""


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Inventario de timeline do Concat (project.concat)")
    ap.add_argument("project", nargs="?", default="project.concat",
                    help="caminho do project.concat (padrao: ./project.concat)")
    ap.add_argument("--timeline", default=None,
                    help="id ou substring do nome (padrao: timeline ativa view.showing)")
    ap.add_argument("--at", type=float, default=None, help="ponto de insercao P (s) p/ classificar impacto")
    ap.add_argument("--delta", type=float, default=0.0, help="ripple delta (s) aplicado apos P")
    ap.add_argument("--tps", type=int, default=TPS_DEFAULT, help="ticks por segundo (padrao 705600000)")
    ap.add_argument("--format", choices=["md", "csv", "json"], default="md")
    ap.add_argument("--out", default=None, help="arquivo de saida (padrao: stdout)")
    args = ap.parse_args()

    with open(args.project, encoding="utf-8") as f:
        doc = json.load(f)

    sequences = doc.get("sequences") or {}
    lanes = doc.get("lanes") or {}
    items = doc.get("items") or {}
    media = doc.get("media") or {}
    tps = float(args.tps)

    if args.timeline:
        want = args.timeline.lower()
        hits = [tid for tid, s in sequences.items()
                if tid.lower() == want or want in (s.get("name") or "").lower()]
        if len(hits) != 1:
            avail = ", ".join(f"{t} ({sequences[t].get('name')})" for t in sorted(sequences))
            print(f"ERRO: --timeline '{args.timeline}' casou {len(hits)} timelines. Disponiveis: {avail}",
                  file=sys.stderr)
            return 2
        tid = hits[0]
    else:
        tid = (doc.get("view") or {}).get("showing")
        if tid not in sequences:
            print("ERRO: sem --timeline e sem view.showing valido no documento.", file=sys.stderr)
            return 2

    seq_name = sequences[tid].get("name", "")
    seq_lanes = {lid: l for lid, l in lanes.items() if l.get("sequence") == tid}

    rows = []
    for cid, item in items.items():
        lane_id = item.get("lane")
        if lane_id not in seq_lanes:
            continue
        start = (item.get("start") or 0) / tps
        length = (item.get("len") or 0) / tps
        src = (item.get("offset") or 0) / tps
        content = item.get("content") or {}
        if not isinstance(content, dict):
            content = {}
        mid = media_id_of(content)
        rows.append({
            "timeline_id": tid, "timeline": seq_name, "lane": lane_id,
            "lane_order": seq_lanes[lane_id].get("order", ""),
            "clip_id": cid, "kind": kind_of(item, media),
            "name": display_name(item, media)[:60],
            "start_s": round(start, 3), "end_s": round(start + length, 3),
            "dur_s": round(length, 3), "sourceStart_s": round(src, 3),
            "media_id": mid, "media": (media.get(mid) or {}).get("name", "") if mid else "",
            "action": "",
        })
    rows.sort(key=lambda r: (r["lane_order"], r["start_s"], r["clip_id"]))

    total = max((r["end_s"] for r in rows), default=0.0)
    if args.at is not None:
        eps = 0.001
        for r in rows:
            s, e = r["start_s"], r["end_s"]
            if abs(s) < eps and abs(e - total) < 0.05:
                r["action"] = "FULLSPAN_EXTEND_OR_SPLIT"
            elif e <= args.at + eps:
                r["action"] = "KEEP"
            elif s >= args.at - eps:
                r["action"] = "MOVE"
            else:
                r["action"] = "CROSSING_SPLIT_OR_EXTEND"

    fields = ["clip_id", "kind", "lane", "name", "start_s", "end_s", "dur_s",
              "sourceStart_s", "media_id", "media"] + (["action"] if args.at is not None else [])

    if args.format == "json":
        out = json.dumps({"timeline_id": tid, "timeline": seq_name,
                          "duration_s": round(total, 3), "total_clips": len(rows),
                          "rows": rows}, ensure_ascii=False, indent=1)
    elif args.format == "csv":
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
        out = buf.getvalue()
    else:
        lines = [f"# {seq_name} ({tid}) — {len(rows)} clips, {total:.3f}s", "",
                 "| clip | kind | lane | start | end | dur | srcStart | nome |" +
                 (" ação |" if args.at is not None else ""),
                 "|" + "---|" * (len(fields) - 1) + ("---|" if args.at is not None else "")]
        # cabecalho md usa nome curto das colunas
        if args.at is not None:
            lines[2] = "| clip | kind | lane | start | end | dur | srcStart | nome | ação |"
            lines[3] = "|" + "---|" * 9
        for r in rows:
            cells = [r["clip_id"], r["kind"], r["lane"], f"{r['start_s']:.3f}", f"{r['end_s']:.3f}",
                     f"{r['dur_s']:.3f}", f"{r['sourceStart_s']:.3f}",
                     r["name"].replace("|", "/")]
            if args.at is not None:
                cells.append(r["action"])
            lines.append("| " + " | ".join(cells) + " |")
        if args.at is not None:
            counts = {}
            for r in rows:
                counts[r["action"]] = counts.get(r["action"], 0) + 1
            lines += ["", "## Impacto em P=" + f"{args.at:.3f}" + f" delta={args.delta:.3f}"]
            lines.append("Contagens: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
            lines.append(f"Nova duracao estimada: {total + args.delta:.3f}s")
        out = "\n".join(lines)

    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="") as f:
            f.write(out + "\n")
        print(f"wrote {args.out} ({len(rows)} clips, {seq_name})")
    else:
        print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
