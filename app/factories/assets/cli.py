"""Comandos da factory assets: assets-scan, assets-check, assets-find, assets-fetch, assets-index, assets-migrate."""
from __future__ import annotations

from pathlib import Path

from core.paths import ASSETS_ROOT, PROJECT_ROOT
from core.settings import load as settings
from . import manifest as assets_manifest
from . import meta as assets_meta
from . import migrate as assets_migrate
from core.paths import Campaign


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


def _validate_full_sha1_cli(sha1: str) -> str:
    """Valida SHA1 completo (40 chars hex) para CLI."""
    if not sha1:
        raise SystemExit("--confirm requer SHA1 completo (40 caracteres hex)")
    if len(sha1) != 40:
        raise SystemExit(f"--confirm exige SHA1 completo (40 chars); recebido {len(sha1)} chars: {sha1!r}")
    try:
        int(sha1, 16)
    except ValueError:
        raise SystemExit(f"--confirm exige SHA1 hex válido; recebido: {sha1!r}")
    return sha1.lower()


def cmd_assets_migrate(a) -> None:
    """Migra assets legados para estrutura por episódio (dry-run por padrão).
    
    Assets de <clipe>/assets/ e <clipe>/_fontes/_nao-classificados/assets/
    → assets/<ep>/broll/ com sidecar, manifesto, legado.json.
    
    Dry-run mostra o plano; --apply --confirm <sha1> aplica (SHA1 completo 40 chars).
    --rollback desfaz a última migração.
    """
    from core.paths import Campaign
    
    campaign = Campaign.find(a.campaign)
    
    if a.rollback:
        # Validar --confirm para rollback (deve ser True/flag, não SHA1)
        if not a.confirm:
            raise SystemExit("Rollback requer --confirm (flag)")
        result = assets_migrate.rollback_migration(campaign, confirm=True)
        print(f"Rollback: {result['status']}, revertidos: {result.get('rolled_back', 0)}")
        if result.get('errors'):
            for err in result['errors']:
                print(f"  ERRO: {err}")
        return
    
    # Dry-run / build plan
    report = assets_migrate.build_migration_plan(campaign, episode_filter=a.episode)
    
    # Mostrar plano
    print(f"\n=== PLANO DE MIGRAÇÃO (dry-run) ===")
    print(f"Campanha: {report.campaign}")
    print(f"Total de assets: {len(report.plans)}")
    print(f"Clipes sem episódio: {len(report.clips_without_episode)}")
    if report.clips_without_episode:
        for c in report.clips_without_episode[:10]:
            print(f"  - {c}")
        if len(report.clips_without_episode) > 10:
            print(f"  ... e mais {len(report.clips_without_episode) - 10}")
    
    if report.errors:
        print(f"\nErros durante o planejamento:")
        for e in report.errors:
            print(f"  - {e}")
    
    # Agrupar por episódio
    by_episode: dict[str, list] = {}
    for p in report.plans:
        if p.episode not in by_episode:
            by_episode[p.episode] = []
        by_episode[p.episode].append(p)
    
    print(f"\n--- Detalhes por episódio ---")
    for ep, plans in sorted(by_episode.items()):
        originals = [p for p in plans if not p.is_duplicate]
        duplicates = [p for p in plans if p.is_duplicate]
        print(f"\n  Episódio: {ep}")
        print(f"    Assets originais: {len(originals)}")
        print(f"    Duplicatas (vão para _nao-classificados/): {len(duplicates)}")
        for p in originals[:5]:
            dup_mark = " [DUP]" if p.is_duplicate else ""
            print(f"    - {p.old_path.name} → {p.new_path.name} (sha1: {p.sha1[:12]}){dup_mark}")
        if len(originals) > 5:
            print(f"    ... e mais {len(originals) - 5} originais")
        for p in duplicates[:3]:
            print(f"    - DUP: {p.old_path.name} (sha1: {p.sha1[:12]}, original: {p.duplicate_of[:12]})")
        if len(duplicates) > 3:
            print(f"    ... e mais {len(duplicates) - 3} duplicatas")
    
    # Verificar assets em outras campanhas (GP4.4)
    print(f"\n--- Verificação GP4.4 (asset em outra campanha) ---")
    sha1s_checked = set()
    for p in report.plans:
        if p.sha1 in sha1s_checked:
            continue
        sha1s_checked.add(p.sha1)
        other = assets_migrate.check_asset_in_other_campaigns(campaign, p.sha1)
        if other:
            print(f"  ERRO fx_asset_outra_campanha: sha1 {p.sha1[:12]} encontrado em: {', '.join(other)}")
            report.errors.append(f"fx_asset_outra_campanha: {p.sha1[:12]} em {other}")
    
    # Se dry-run apenas, parar aqui
    if not a.apply:
        print(f"\n⚠ DRY-RUN: Nenhuma alteração foi feita.")
        print(f"Para aplicar: clippia assets-migrate --campaign {a.campaign} --apply --confirm <sha1_completo_40_chars>")
        print(f"  (use --confirm com SHA1 COMPLETO 40 chars hex; omitir para aplicar todos)")
        return
    
    # Aplicar migração - validar SHA1 completo
    if not a.confirm:
        raise SystemExit("--confirm <sha1_completo_40_chars> é obrigatório com --apply")
    
    # Validar SHA1 completo aqui também (defesa em profundidade)
    confirm_sha1 = _validate_full_sha1_cli(a.confirm)
    
    print(f"\n=== APLICANDO MIGRAÇÃO ===")
    report = assets_migrate.apply_migration(campaign, report, confirm_sha1=confirm_sha1)
    
    print(f"Migração concluída:")
    print(f"  Assets movidos: {len([p for p in report.plans if not p.is_duplicate])}")
    print(f"  Duplicatas movidas para _nao-classificados/: {len([p for p in report.plans if p.is_duplicate])}")
    print(f"  Legados.json atualizados por episódio")
    
    # Validar (GP4.2)
    validation = assets_migrate.validate_migration(campaign)
    print(f"\n--- Validação GP4.2 (vínculo preservado) ---")
    print(f"  B-rolls resolvidos: {validation['resolved']}")
    print(f"  B-rolls ausentes (fx_asset_ausente): {validation['missing_count']}")
    if validation['missing']:
        for m in validation['missing'][:5]:
            print(f"    - {m['clip_ref']}: {m['missing_file']}")
    
    if validation['missing_count'] > 0:
        raise SystemExit("VALIDAÇÃO FALHOU: existem fx_asset_ausente")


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
    sp = sub.add_parser("assets-migrate", help="migra assets legados para estrutura por episódio (dry-run, --apply --confirm, --rollback)")
    sp.add_argument("--campaign", required=True, help="apelido da campanha (ex.: david-benavidez)")
    sp.add_argument("--episode", default="", help="filtrar por episódio específico")
    sp.add_argument("--apply", action="store_true", help="aplicar migração (requer --confirm)")
    sp.add_argument("--confirm", default="", help="SHA1 (curto ou longo) para confirmar; omitir para todos")
    sp.add_argument("--rollback", action="store_true", help="desfazer última migração (requer --confirm)")
    sp.set_defaults(fn=cmd_assets_migrate)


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
