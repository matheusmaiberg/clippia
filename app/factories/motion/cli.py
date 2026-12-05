"""Comando `interlude-list`: lista o catálogo de interlúdios (tipo, duração, parâmetros)."""
from __future__ import annotations


def cmd_list(a) -> None:
    from .interludes import CATALOG
    for name, t in CATALOG.items():
        lo, hi = t["meta"]["dur_s"]
        print(f"{name}@{t['meta']['version']}{' [IA]' if t['meta'].get('ai') else ''}  {lo}-{hi}s  parâmetros: {', '.join(t['meta']['params'])}")
        print(f"    {t['meta']['descricao']}")


def cmd_proof(a) -> None:
    """Renderiza a fixture de cada tipo (parâmetros diferentes dos do C14) e salva stills em <campanha>/.clippia/cache/interlude-proof/<tipo>/.
    Tipos de IA (interlude-template/1): também roda lint + sonda do JS + `hyperframes check` + medidas e imprime os achados (ERRO = o template não entra no catálogo)."""
    from core.paths import Campaign
    from . import ai_proof, ai_templates, interludes as MI
    c = Campaign.find(a.campaign)
    if a.file:
        import json
        from pathlib import Path
        tpl = json.loads(Path(a.file).read_text(encoding="utf-8"))
        items = [(tpl["name"], {"template": tpl})]
    else:
        items = CATALOG_ITEMS(a)
    for name, t in items:
        proj = c.cache_dir / "interlude-proof" / name
        if t.get("template"):
            brands = ai_proof.basic_brands(c)
            base = ai_proof.make_base(c, c.cache_dir / "interlude-proof" / "_base.png")
            wm = ai_proof.watermark_for(c)
            r = ai_proof.prove(t["template"], proj, brands=brands, norm=lambda s: s, text_findings=ai_proof.basic_text_findings, base=base, watermark=wm)
            print(f"{name}: {len(r['stills'])} stills em {proj / 'stills'} | check rc {r['check_rc']} | medidas {r['metricas']} | sheet {r['sheet']}")
            for f in r["erros"] + r["avisos"]:
                print(f"    [{f['nivel']}] {f['codigo']}: {f['msg']}")
            continue
        pr = t["proof"]
        win = {"id": "p", "type": f"{name}@1", "t0": 0.0, "t1": pr["dur"], "dur": pr["dur"], "params": pr["params"]}
        wins, assets, warns = MI.prepare_assets([win], episode_video(c, getattr(a, "episode", "") or ""), proj, face_boxes(c))
        html, _ = MI.build_html(wins, pr["dur"])
        MI.write_project(proj, html, assets)
        shots = MI.snapshot(proj, pr["at"], proj / "stills")
        print(f"{name}: {len(shots)} stills em {proj / 'stills'}" + "".join(f"\n    [AVISO] {w}" for w in warns))


def episode_video(c, episode: str = ""):
    """Live declarada em fontes.yaml (bruto/, SOMENTE leitura) para o recorte do photo-collage."""
    from core import sources
    return sources.caminho(c, episode)


def face_boxes(c) -> dict:
    """{ref: face_box} das câmeras da campanha (.clippia/cameras/cameras.json), para o recorte automático do rosto."""
    import json
    f = c.cameras / "cameras.json"
    if not f.exists():
        return {}
    return {k.lower(): v["face_box"] for k, v in json.loads(f.read_text(encoding="utf-8")).items() if isinstance(v, dict) and v.get("face_box")}


def CATALOG_ITEMS(a):
    from .interludes import CATALOG
    return [(n, t) for n, t in CATALOG.items() if not a.type or n == a.type]


def register(sub) -> None:
    sp = sub.add_parser("interlude-list", help="lista o catálogo de interlúdios de motion (tipos e parâmetros)")
    sp.set_defaults(fn=cmd_list)
    sp2 = sub.add_parser("interlude-proof", help="renderiza stills da fixture de cada tipo do catálogo, inclusive os de IA em catalog_ai/ (lint + sonda JS + hyperframes check + medidas)")
    sp2.add_argument("--campaign", default=""); sp2.add_argument("--type", default="")
    sp2.add_argument("--file", default="", help="template interlude-template/1 avulso (JSON) para provar sem registrar no catálogo")
    sp2.set_defaults(fn=cmd_proof)
