"""Comandos da factory assets: assets-scan, assets-check, assets-find, assets-fetch, assets-index (biblioteca global de elementos em content/assets/)."""
from __future__ import annotations

from pathlib import Path

from core.paths import ASSETS_ROOT, PROJECT_ROOT
from core.settings import load as settings
from . import manifest as assets_manifest
from . import meta as assets_meta


def _subdir(value: str, flag: str) -> Path:
    """Subpasta relativa da biblioteca content/assets/; nunca caminho absoluto nem '..'."""
    if not value:
        raise SystemExit(f"{flag} não pode ser vazio; informe uma subpasta de content/assets/")
    p = Path(value)
    if p.is_absolute() or p.drive or ".." in p.parts or "\\" in value:
        raise SystemExit(f"{flag} não aceita caminho ({value!r}); use uma subpasta relativa de content/assets/")
    dest = ASSETS_ROOT / p
    if not dest.is_relative_to(ASSETS_ROOT):
        raise SystemExit(f"{flag} sai de content/assets/: {value!r}")
    return dest


def cmd_assets_scan(a) -> None:
    """Scan da biblioteca global content/assets/ + importação opcional de sons do media-use e sons sintetizados."""
    # Scan normal da biblioteca
    r = assets_manifest.scan(ASSETS_ROOT, do_probe=not a.no_probe)
    print(f"assets: {r['total']} itens | novos {len(r['novos'])}, movidos {len(r['movidos'])}, ausentes {len(r['ausentes'])}, "
          f"duplicados {len(r['duplicados'])}, ignorados {len(r['ignorados'])}, na _entrada {len(r['na_entrada'])}")
    for k in ("novos", "ausentes", "duplicados", "na_entrada"):
        for x in r[k][:20]:
            print(f"  {k}: {x}")
    
    # Importar sons do media-use se solicitado
    if a.import_media_use:
        media_use_root = PROJECT_ROOT.parent / ".claude" / "skills" / "media-use"
        if not media_use_root.exists():
            print("  media-use não encontrado em ~/.claude/skills/media-use")
        else:
            print("\n--- Importando sons do media-use (Pixabay) ---")
            new_sounds = assets_manifest.scan_media_use_sounds(media_use_root)
            itens = assets_manifest.load(ASSETS_ROOT)
            added = 0
            for s in new_sounds:
                if s["id"] not in itens:
                    itens[s["id"]] = s
                    added += 1
                    print(f"  + {s['nome']} (sha1: {s['id'][:12]})")
            assets_manifest.save(ASSETS_ROOT, itens)
            print(f"  {added} sons novos adicionados (licenca=livre, ia_gerado=null até revisão)")
    
    # Importar sons sintetizados se solicitado
    if a.import_synth:
        print("\n--- Importando sons sintetizados (sfx_bus) ---")
        from factories.edit import sfx_bus
        synth_sounds = assets_manifest.scan_synthesized_sounds(sfx_bus)
        itens = assets_manifest.load(ASSETS_ROOT)
        added = 0
        for s in synth_sounds:
            if s["id"] not in itens:
                itens[s["id"]] = s
                added += 1
                print(f"  + {s['nome']} (sha1: {s['id'][:12]}, fonte: {s['fonte']})")
        assets_manifest.save(ASSETS_ROOT, itens)
        print(f"  {added} sons sintetizados adicionados (licenca=propria, ia_gerado=false)")


def cmd_assets_check(a) -> None:
    root = ASSETS_ROOT
    itens = assets_manifest.load(root)
    ok = 0
    for it in sorted(itens.values(), key=lambda x: x["path"]):
        why = assets_manifest.usable(it)
        ok += not why
        if why and not a.only_ok:
            print(f"  BLOQUEADO {it['path']}: {'; '.join(why)}")
        elif not why and a.only_ok:
            print(f"  ok {it['path']}")
    print(f"{ok}/{len(itens)} liberados para uso")
    for rel in assets_manifest.imgmeta.pending(root, itens):
        print(f"  SEM MANIFESTO VISUAL (ler a imagem e preencher 'visual'): {rel}")


def cmd_assets_find(a) -> None:
    """Busca determinística por palavra-chave nos manifestos visuais (só imagens liberadas, a menos que --blocked)."""
    itens = assets_manifest.load(ASSETS_ROOT)
    res = assets_meta.find(ASSETS_ROOT, itens, assets_meta.terms(" ".join(a.q)), folder=a.folder, allow_blocked=a.blocked, limit=a.limit)
    for sc, rel, m in res:
        v = m["visual"]
        print(f"  {sc:4.1f}  {rel}\n        {v['acao']}  [{', '.join(v['tags'][:6])}] foco=({v['foco']['x']},{v['foco']['y']})"
              + (f" logos={v['logos']}" if v["logos"] else ""))
    print(f"{len(res)} resultado(s)")


def cmd_assets_fetch(a) -> None:
    from ..assets import commons
    dest = _subdir(a.dest, "--dest")
    got = []
    for q in a.q:
        got += commons.fetch(q, dest, a.max - len(got), must=a.must, min_w=a.min_w, allow_by=a.allow_cc_by)
        if len(got) >= a.max:
            break
    for g in got:
        print("  baixada:", g.relative_to(ASSETS_ROOT).as_posix())
    print(f"{len(got)} imagens novas em {dest} (com .meta.json; descrever o bloco 'visual' e rodar assets-scan)")


def cmd_assets_index(a) -> None:
    """Gera/atualiza manifesto.json por episódio em assets/<ep>/_manifest/manifesto.json e lista duplicatas por sha1."""
    c_root = Path(a.campaign_root) if a.campaign_root else settings().paths.raiz_saida
    # Se campaign_root não for absoluto, assumir que é relativo à raiz de saída
    if not c_root.is_absolute():
        c_root = settings().paths.raiz_saida / c_root
    
    if not c_root.exists():
        raise SystemExit(f"raiz da campanha não encontrada: {c_root}")
    
    result = assets_manifest.assets_index(c_root)
    
    print(f"Campanha: {c_root}")
    print(f"Episódios com manifesto: {len(result['episodios'])}")
    for ep, manifest in result['episodios'].items():
        count = len(manifest.get('itens', {}))
        print(f"  {ep}: {count} assets")
    
    if result['duplicatas']:
        print(f"\nDuplicatas (mesmo SHA1 em episódios diferentes): {len(result['duplicatas'])}")
        for d in result['duplicatas']:
            print(f"  {d['sha1'][:12]}: {', '.join(d['episodios'])}")
    else:
        print("\nNenhuma duplicata encontrada.")
    
    return result


def register(sub) -> None:
    sp = sub.add_parser("assets-scan"); sp.set_defaults(fn=cmd_assets_scan)
    sp.add_argument("--no-probe", action="store_true")
    sp.add_argument("--import-media-use", action="store_true", help="importa 19 sons do media-use (Pixabay) para content/assets/sons/")
    sp.add_argument("--import-synth", action="store_true", help="importa sons sintetizados do sfx_bus (synth:<nome>) para content/assets/sons/")
    sp = sub.add_parser("assets-check"); sp.set_defaults(fn=cmd_assets_check)
    sp.add_argument("--only-ok", action="store_true")
    sp = sub.add_parser("assets-find"); sp.set_defaults(fn=cmd_assets_find)
    sp.add_argument("q", nargs="+"); sp.add_argument("--folder", default=""); sp.add_argument("--blocked", action="store_true"); sp.add_argument("--limit", type=int, default=8)
    sp = sub.add_parser("assets-fetch"); sp.set_defaults(fn=cmd_assets_fetch)
    sp.add_argument("--q", action="append", required=True, help="busca no Commons (repetível)")
    sp.add_argument("--dest", required=True, help="pasta relativa a content/assets/, ex.: imagens/pessoas/mike-tyson")
    sp.add_argument("--max", type=int, default=12); sp.add_argument("--must", default="", help="texto que o título do arquivo precisa conter")
    sp.add_argument("--min-w", type=int, default=700)
    sp.add_argument("--allow-cc-by", action="store_true", help="aceita CC BY (o crédito entra automático no .md do post)")
    sp = sub.add_parser("assets-index", help="gera/atualiza manifesto.json por episódio e lista duplicatas")
    sp.add_argument("--campaign-root", default="", help="raiz da campanha (padrão: settings/paths.yaml saida)")
    sp.set_defaults(fn=cmd_assets_index)
