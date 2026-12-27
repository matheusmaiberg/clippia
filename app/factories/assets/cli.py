"""Comandos da factory assets: assets-scan, assets-check, assets-find, assets-fetch, assets-index, assets-migrate, assets-migrate-schema, assets-catalog, assets-stage, assets-adopt."""
from __future__ import annotations

import json
from pathlib import Path

from core.asset_schema import DOMAINS
from core.paths import ASSETS_ROOT, PROJECT_ROOT
from core.settings import campaign_domain
from core.settings import load as settings
from . import backfill as assets_backfill
from . import catalog as assets_catalog
from . import describe as assets_describe
from . import manifest as assets_manifest
from . import preview as assets_preview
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
                    print(f"  + {s['name']} (sha1: {s['id'][:12]})")
            assets_manifest.save(ASSETS_ROOT, itens)
            print(f"  {added} sons novos adicionados (license=free, ai_generated=null até revisão)")
    
    # Importar sons sintetizados se solicitado
    if a.import_synth:
        print("\n--- Importando sons sintetizados (sfx_bus) ---")
        from factories.edit import api as edit_api          # porta do edit (review #1: nada de módulo interno)
        synth_sounds = assets_manifest.scan_synthesized_sounds(edit_api)
        itens = assets_manifest.load(ASSETS_ROOT)
        added = 0
        for s in synth_sounds:
            if s["id"] not in itens:
                itens[s["id"]] = s
                added += 1
                print(f"  + {s['name']} (sha1: {s['id'][:12]}, source: {s['source']})")
        assets_manifest.save(ASSETS_ROOT, itens)
        print(f"  {added} sons sintetizados adicionados (license=own, ai_generated=false)")


def _dominio_ativo(a) -> str:
    """Domínio ativo do filtro de domínio (Q5): --all-domains ou 'general' = sem filtro; --domain vence;
    com --campaign usa o domínio declarado em settings/campaigns.yaml (domains:); senão 'general'."""
    if getattr(a, "all_domains", False):
        return "general"
    if getattr(a, "domain", ""):
        return a.domain
    if getattr(a, "campaign", ""):
        return campaign_domain(a.campaign)
    return "general"


def cmd_assets_check(a) -> None:
    root = ASSETS_ROOT
    idx = assets_catalog.load_index()
    itens = assets_catalog.itens_biblioteca(idx) if idx is not None else assets_manifest.load(root)
    ok = 0
    for it in sorted(itens.values(), key=lambda x: x["path"]):
        why = assets_manifest.usable(it)
        ok += not why
        if why and not a.only_ok:
            print(f"  BLOQUEADO {it['path']}: {'; '.join(why)}")
        elif not why and a.only_ok:
            print(f"  ok {it['path']}")
    print(f"{ok}/{len(itens)} liberados para uso" + ("  [via _catalogo/index.json]" if idx is not None else ""))
    for rel in assets_meta.pending(root, itens, index=idx):
        print(f"  SEM MANIFESTO VISUAL (ler a imagem e preencher 'visual'): {rel}")
    # P8: % ricos por episódio (manifesto de episódio) + divergência manifesto×catálogo
    for r in assets_catalog.resumo_episodios():
        print(f"  episódio {r['episode']}: {r['ricos']}/{r['total']} ricos ({r['pct_ricos']:.1f}%), "
              f"{r['magros']} pendente(s)/magro(s), {r['divergencias']} divergência(s) "
              f"manifesto-magro×catálogo-rico")


def _caminho_abs(it: dict) -> str:
    cam = it.get("caminho")
    if isinstance(cam, Path):
        return cam.as_posix()
    return str(cam or it.get("path") or "")


def cmd_assets_find(a) -> None:
    """Busca determinística por palavra-chave nos manifestos visuais (só imagens liberadas, a menos que --blocked).

    Lê `_catalogo/index.json` quando presente e válido (0 aberturas de sidecar); senão, manifesto + sidecars.
    Filtro de domínio (Q5): --domain X filtra; com --campaign usa o domínio da campanha (campaigns.yaml);
    sem os dois = general = sem filtro; --all-domains ignora o filtro.

    Com --video (RF5): busca sobre a projeção do catálogo (vídeos com arquivo existente),
    saída com caminho absoluto; --json imprime SOMENTE um array JSON; sem --limit explícito,
    sem corte (default 8 só no modo imagem). --campaign em item global (base broll) filtra
    pelo escopo campaign/used_in; legado, pelo segmento do path. Sem --video, o
    comportamento de imagem acima fica intocado."""
    if getattr(a, "video", False):
        dom = _dominio_ativo(a)
        # --video sem --limit explícito = sem corte (0); default 8 vale só p/ imagens.
        limite = getattr(a, "limit", None)
        res = assets_catalog.buscar_videos(
            assets_catalog.projection(), assets_meta.terms(" ".join(a.q)),
            dominio=dom, caminho_contem=(a.campaign or ""), folder=a.folder,
            limit=0 if limite is None else limite)
        if getattr(a, "json", False):
            out = [{"sha1": str(it.get("sha1") or ""), "name": str(it.get("name") or it.get("nome") or ""),
                    "path_abs": _caminho_abs(it), "duration_s": it.get("duration_s"),
                    "orientation": it.get("orientation") or "", "tags": list(it.get("tags") or []),
                    "license": it.get("license"), "ai_generated": it.get("ai_generated")}
                   for _sc, it in res]
            print(json.dumps(out, ensure_ascii=False))
            return
        for sc, it in res:
            extras: list[str] = []
            dur = it.get("duration_s")
            if isinstance(dur, (int, float)):
                extras.append(f"{float(dur):.1f}s")
            if it.get("orientation"):
                extras.append(str(it["orientation"]))
            tags = it.get("tags") or []
            if tags:
                extras.append(", ".join(str(t) for t in tags))
            linha = f"  {sc:4.1f}  {it.get('name') or it.get('nome') or ''}  {_caminho_abs(it)}"
            if extras:
                linha += f"  ({' | '.join(extras)})"
            print(linha)
        rotulo_v = f" | domínio {dom}" if dom and dom != "general" else ""
        if res:
            print(f"{len(res)} resultado(s){rotulo_v}")
        else:
            print(f"0 resultado(s): nenhum vídeo encontrado{rotulo_v}")
        return
    itens = assets_manifest.load(ASSETS_ROOT)
    dom = _dominio_ativo(a)
    res = assets_meta.find(ASSETS_ROOT, itens, assets_meta.terms(" ".join(a.q)), folder=a.folder, allow_blocked=a.blocked, limit=8 if getattr(a, "limit", None) is None else a.limit, domain=dom)
    for sc, rel, m in res:
        v = m["visual"]
        print(f"  {sc:4.1f}  {rel}\n        {v.get('description') or ''}  [{', '.join(v['tags'][:6])}] focus=({v['focus']['x']},{v['focus']['y']})")
    rotulo = f" | domínio {dom}" if dom and dom != "general" else ""
    print(f"{len(res)} resultado(s){rotulo}")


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
        count = len(manifest.get('items', {}))
        print(f"  {ep}: {count} assets")
    
    if result['duplicatas']:
        print(f"\nDuplicatas (mesmo SHA1 em episódios diferentes): {len(result['duplicatas'])}")
        for d in result['duplicatas']:
            print(f"  {d['sha1'][:12]}: {', '.join(d['episodios'])}")
    else:
        print("\nNenhuma duplicata encontrada.")
    
    return result


def cmd_assets_describe(a) -> None:
    """Descreve imagens de content/assets/imagens/ com modelo de visão e grava o bloco `visual` (v2) no sidecar."""
    client, _catalog, _key = assets_describe.make_client(a.model)
    print(f"modelo {a.model} | provedor nvidia | cache {client.cache_llm} | "
          f"requisições hoje {client.budget.used_today()}/{client.budget.daily_limit}")
    res = assets_describe.run(root=ASSETS_ROOT, folder=a.folder, pending_only=a.pending, force=a.force,
                              limit=a.limit, model=a.model, client=client)
    if res["erros"]:
        print(f"PARCIAL: {len(res['erros'])} imagem(ns) falharam (detalhe acima); rode de novo com --pending para tentar só elas")


def cmd_assets_describe_episode(a) -> None:
    """Backfill de visão em manifestos de EPISÓDIO (assets/<ep>/_manifest/manifesto.json):
    re-descreve itens magros/pendentes a partir da folha .frames.jpg via Nemotron
    (factories.assets.describe.describe_image, cache por sha1 da folha) e, com
    --adopt-orphans, adota vídeos órfãos da pasta do episódio (sem mover, sem inventar URL).
    Sem --episode: todos os episódios com manifesto da campanha. Nada é escrito em
    bruto/ nem em .clippia/; manifesto existente ganha backup datado antes da 1ª escrita."""
    camp = Campaign.find(a.campaign)
    from .backfill import _backup as _bf_backup, _dirs as _bf_dirs, _marca_pendente as _bf_pendente, eh_magro as _bf_magro
    from core.cliplayout import load_episode_manifest as _bf_load, save_episode_manifest as _bf_save
    if a.mark_pending_only:
        # Marca pendente explícito SEM chamar a visão (ex.: rota de imagem em 503 sistêmico):
        # visual vazio honesto nos magros, backup datado, 0 requisição. Não descreve nada.
        episodios_mp = [a.episode] if a.episode else assets_backfill.list_episodes(camp.root)
        for ep in episodios_mp:
            _bdir, mdir = _bf_dirs(camp.root, ep)
            man = _bf_load(camp.root, ep)
            marcados = 0
            for it in (man.get("items") or {}).values():
                if _bf_magro(it):
                    _bf_pendente(it, "marcado pendente sem redescrição (--mark-pending-only)")
                    marcados += 1
            if marcados:
                from core.cliplayout import episode_manifest_path as _bf_man_path
                bak = _bf_backup(_bf_man_path(camp.root, ep))
                _bf_save(camp.root, ep, man)
                print(f"episódio {ep}: {marcados} item(ns) marcado(s) pendente explícito "
                      f"(visual vazio, describe_status=pending); backup: {bak}")
            else:
                print(f"episódio {ep}: nenhum magro; nada escrito")
        return
    episodios = [a.episode] if a.episode else assets_backfill.list_episodes(camp.root)
    if not episodios:
        raise SystemExit(f"campanha {a.campaign}: nenhum episódio com manifesto em "
                         f"{camp.root}/assets/<ep>/_manifest/manifesto.json")
    erros_total = 0
    escreveu = False
    for ep in episodios:
        res = assets_backfill.backfill_episode(
            camp.root, ep, model=a.model, force=a.force, limit=a.limit, dry_run=a.dry_run)
        escreveu = escreveu or bool(res["descritas"] or res["erros"])
        erros_total += len(res["erros"])
        if res["parou_em_erro"]:
            print(f"PAROU no episódio {ep} (falha de visão/cota); episódios seguintes NÃO foram "
                  f"processados — rode de novo quando a visão responder")
            break
        if a.adopt_orphans:
            from core.cliplayout import episode_assets_dir
            from core.settings import load as settings
            assets_dir = camp.root / settings().paths.pastas.get("assets", "assets")
            if a.orphan_dir:
                # pasta legada plana explícita (ex.: jake-paul assets/001 Frank Sanchez.../):
                # só caminho RELATIVO sob a campanha, nunca bruto/ nem .clippia/
                rel = Path(a.orphan_dir)
                if rel.is_absolute() or rel.drive or ".." in rel.parts:
                    raise SystemExit(f"--orphan-dir não aceita caminho absoluto nem '..': {a.orphan_dir!r}")
                fonte = (camp.root / rel).resolve()
                if not fonte.is_relative_to(camp.root.resolve()):
                    raise SystemExit(f"--orphan-dir fora da campanha: {a.orphan_dir!r}")
                if any(p in (".clippia", "bruto") for p in fonte.parts):
                    raise SystemExit(f"--orphan-dir em pasta somente-leitura: {a.orphan_dir!r}")
            else:
                # layout oficial broll/ primeiro; pasta plana legada do episódio como fallback
                fonte = episode_assets_dir(camp.root, ep)
                if not fonte.is_dir():
                    fonte = assets_dir / ep
            r2 = assets_backfill.adotar_orfaos_episodio(
                camp.root, ep, fonte, model=a.model, limit=a.limit, dry_run=a.dry_run)
            escreveu = escreveu or bool(r2["adotados"] or r2["erros"])
            erros_total += len(r2["erros"])
            if r2["parou_em_erro"]:
                print(f"PAROU na adoção do episódio {ep} (falha de visão/cota)")
                break
    # P3: houve escrita (descrita/pendente/adotada) -> refresh do catálogo na mesma execução
    # (índice nunca fica stale silencioso); falha do refresh é aviso nomeado, não derruba o lote.
    if escreveu and not a.dry_run:
        try:
            assets_catalog.refresh_projection()
            print("projeção do catálogo atualizada (assets-catalog build)")
        except Exception as e:
            print(f"aviso: projeção do catálogo NÃO atualizada: {e}; rode `clippia assets-catalog build`")
    if erros_total:
        raise SystemExit(f"assets-describe-episode: {erros_total} erro(s) (detalhe acima); "
                         f"itens falhos ficam pendentes — rode de novo para tentar só eles")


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


def cmd_assets_migrate_schema(a) -> None:
    """Reescreve os sidecars `*.meta.json` da biblioteca de image-meta/1 (pt) para image-meta/2 (inglês).

    Dry-run por padrão (só lista); `--apply` grava. O manifesto global vira v2 no próximo `assets-scan`.
    Nada é apagado: `logos` do v1 é descartado e os valores (cena/energia/cor/licença) viram inglês.
    """
    import json
    from core.atomicio import write_json
    from . import schema as S
    IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
    mudados, iguais, pulados = [], 0, 0
    for f in sorted(ASSETS_ROOT.rglob("*.meta.json")):
        # só sidecar de IMAGEM (image-meta): sidecar de som (sons/sintetizados/*.wav.meta.json) tem formato flat próprio e não entra
        img = f.with_name(f.name[:-len(".meta.json")])
        if img.suffix.lower() not in IMG_EXTS:
            pulados += 1
            continue
        raw = json.loads(f.read_text(encoding="utf-8-sig"))
        novo = S.normalize_image_meta(raw)
        if json.dumps(novo, sort_keys=True, ensure_ascii=False) == json.dumps(raw, sort_keys=True, ensure_ascii=False):
            iguais += 1
            continue
        mudados.append(f.relative_to(ASSETS_ROOT).as_posix())
        if a.apply:
            write_json(f, novo, indent=1)
    for rel in mudados[:40]:
        print(f"  {'reescrito' if a.apply else 'reescreveria'}: {rel}")
    if len(mudados) > 40:
        print(f"  ... e mais {len(mudados) - 40}")
    print(f"{len(mudados)} sidecar(s) de imagem para v2, {iguais} já estavam em v2, {pulados} de som ignorados"
          + ("" if a.apply else "  (dry-run: use --apply para gravar)"))


def cmd_assets_catalog_build(a) -> None:
    """Gera/atualiza _catalogo/<sha1[:2]>/<sha1>.json + index.json a partir dos manifestos + sidecars (fonte)."""
    r = assets_catalog.build()
    print(f"catálogo: {r['itens']} asset(s) em {r['catalogo']} | índice {r['index']} | fontes {r['fontes']}")


def cmd_assets_catalog_check(a) -> None:
    """Valida o catálogo contra o disco: entradas, sha1, órfãos, sidecars pendentes de domains."""
    problemas = assets_catalog.check()
    erros = [p for p in problemas if p.startswith("ERRO")]
    pend_sem = [p for p in problemas if p.startswith("PENDENTE sem manifesto")]
    outros = [p for p in problemas if not p.startswith("ERRO") and not p.startswith("PENDENTE sem manifesto")]
    for p in erros + outros:
        print(f"  {p}")
    if pend_sem:                                    # RF8: seção própria, não erro nem invisível
        print("Pendentes (sem manifesto):")
        for p in pend_sem:
            print(f"  {p}")
    pend = len(problemas) - len(erros)
    print(f"{len(problemas)} problema(s): {len(erros)} erro(s), {pend} pendente(s)")
    if erros:
        raise SystemExit(1)


def cmd_assets_stage(a) -> dict:
    """RF6: copia mp4 (+ folha e sidecar de proveniência) do catálogo para a pasta do editor."""
    r = assets_catalog.stage(a.to, sha=getattr(a, "sha", ""), query=getattr(a, "query", ""))
    for p in r["copiados"]:
        print(f"  copiado: {p}")
    print(f"  {r['asset_id']} -> {r['destino']}")
    return r


def cmd_assets_adopt(a) -> dict:
    """RF7: registra arquivo fora de assets/ por sha1 (sem mover/copiar) e refresca o catálogo."""
    r = assets_catalog.adopt(a.arquivo, note=getattr(a, "note", "") or "")
    assets_catalog.build()
    print(f"  {r['sha1']}  {r['asset_id']}  {r['path_abs']}")
    print(f"  registro: {r['registro']}")
    return r


def cmd_assets_catalog_export(a) -> None:
    """Regenera assets/<ep>/_manifest/manifesto.json (episode-assets/2) da campanha a partir do catálogo + used_in."""
    r = assets_catalog.export(a.campaign)
    print(f"campanha {r['campaign']}: manifesto(s) de {len(r['episodios'])} episódio(s) regenerado(s) do catálogo")
    for ep, n in r["episodios"].items():
        print(f"  {ep}: {n} asset(s)")
    if r.get("journal"):
        print(f"  journal (backup dos originais): {r['journal']}")


def cmd_assets_catalog_migrate(a) -> None:
    """Migração dos manifestos legados/por episódio para o catálogo (regra de migração de dados do usuário).

    Dry-run imprime o plano + sha1 e NÃO escreve nada; ``--apply --confirm <sha1 do plano>`` aplica
    (backup + journal + verificação por sha1); ``--rollback <journal>`` restaura byte a byte.
    """
    if a.rollback:
        r = assets_catalog.migrate_rollback(a.rollback)
        print(f"rollback de {r['journal']}: {r['restaurados']} arquivo(s) restaurado(s) do backup, "
              f"{r['removidos']} criado(s) pelo apply removido(s), {len(r['erros'])} erro(s)")
        for e in r["erros"]:
            print(f"  ERRO: {e}")
        if r["erros"]:
            raise SystemExit(1)
        return
    plan = assets_catalog.migrate_plan()
    sha = assets_catalog.plan_sha1(plan)
    ent = plan["entradas"]
    criar = sum(1 for e in ent if e["acao"] == "criar")
    print(f"plano de migração (dry-run): {len(ent)} entrada(s) no catálogo ({criar} criar, "
          f"{len(ent) - criar} atualizar), {len(plan['exports'])} _manifest viram export")
    for e in plan["exports"]:
        print(f"  export: {e['manifesto']}  (escopo {e['escopo'] or '-'}, {e['itens']} item(ns))")
    for e in ent[:20]:
        print(f"  entrada {e['sha1'][:12]}: {e['acao']} used_in={e['used_in']}")
    if len(ent) > 20:
        print(f"  ... e mais {len(ent) - 20} entrada(s)")
    print(f"sha1 do plano: {sha}")
    if not a.apply:
        print("DRY-RUN: nada foi escrito.")
        print(f"para aplicar: clippia assets-catalog migrate --apply --confirm {sha}")
        return
    confirm = _validate_full_sha1_cli(a.confirm)
    if confirm != sha:
        raise SystemExit(f"--confirm errado: esperado {sha} (rode o dry-run de novo); nada foi escrito")
    r = assets_catalog.migrate_apply(confirm)
    v = r["verificacao"]
    print(f"apply concluído: {r['entradas']} entrada(s), {r['exports']} export(s), "
          f"{r['arquivos']} arquivo(s) no journal")
    print(f"  journal: {r['journal']}")
    print(f"  verificação: {len(v['falhas'])} falha(s) de sha1, {len(v['check_erros'])} ERRO(s) no check")
    for x in v["falhas"] + v["check_erros"]:
        print(f"    {x}")
    if v["falhas"] or v["check_erros"]:
        print(f"  para desfazer: clippia assets-catalog migrate --rollback {r['journal']}")
        raise SystemExit(1)


def cmd_assets_preview(a) -> dict:
    """Passo 0 do garimpo: excluido sai sem rede; inspecionado reaproveita a pasta;
    ID novo baixa so thumb + storyboard sb0 e monta cheat.jpg (nunca o video)."""
    r = assets_preview.inspecionar(a.alvo, conceito=getattr(a, "concept", "") or "")
    if r["veredito"] == "excluido":
        print(f"EXCLUIDO {r['video_id']}: {r['motivo']} (index.jsonl:{r['linha']})")
    else:
        print(r["pasta"])
        if r.get("cheat"):
            print(f"cheat: {r['cheat']}")
    return r


def cmd_assets_preview_exclude(a) -> dict:
    """Grava/atualiza a linha como excluido (motivo literal) e apaga a pasta do preview."""
    r = assets_preview.excluir(a.alvo, a.reason)
    if r.get("ja_excluido"):
        print(f"ja excluido {r['video_id']}: {r['motivo']}")
    else:
        print(f"EXCLUIDO {r['video_id']}: {r['motivo']}" + (" (pasta apagada)" if r.get("pasta_apagada") else ""))
    return r


def cmd_assets_preview_list(a) -> dict:
    """Lista o indice de previews (id, veredito, conceito, motivo); --json global devolve em dados."""
    entradas = assets_preview.listar(conceito=getattr(a, "concept", "") or "")
    for e in entradas:
        print(f"{e['video_id']}  {e['veredito']}  {e['conceito'] or '-'}  {e['motivo'] or '-'}")
    print(f"{len(entradas)} entrada(s) em {assets_preview.index_path()}")
    return {"entradas": entradas, "total": len(entradas)}


def _cmd_asset_search(a) -> dict:
    """`asset-search`: biblioteca + clip.cafe (ver factories/assets/search/cli.py)."""
    from .search import cmd_asset_search
    # --json global: o harness captura o retorno em `dados`; sem ele, o texto impresso basta.
    return cmd_asset_search(a)


def register(sub) -> None:
    sp = sub.add_parser("assets-catalog", help="catálogo único da biblioteca por sha1 (em roots.biblioteca): build | check | export --campaign C | migrate")
    ac = sp.add_subparsers(dest="acmd", required=True)
    b = ac.add_parser("build", help="gera _catalogo/<sha1[:2]>/<sha1>.json + index.json a partir de manifestos+sidecars (determinístico)")
    b.set_defaults(fn=cmd_assets_catalog_build)
    c = ac.add_parser("check", help="valida o catálogo contra o disco (entradas, sha1, órfãos, pendentes de domains)")
    c.set_defaults(fn=cmd_assets_catalog_check)
    e = ac.add_parser("export", help="regenera assets/<ep>/_manifest/manifesto.json (episode-assets/2) do catálogo + used_in")
    e.add_argument("--campaign", required=True, help="apelido da campanha (settings/campaigns.yaml)")
    e.set_defaults(fn=cmd_assets_catalog_export)
    m = ac.add_parser("migrate", help="migra manifestos legados/por episódio para o catálogo: dry-run imprime plano+sha1; --apply --confirm <sha1> aplica (journal+backup+verificação); --rollback <journal> restaura")
    m.add_argument("--apply", action="store_true", help="aplica o plano (exige --confirm <sha1 do plano>)")
    m.add_argument("--confirm", default="", help="SHA1 completo (40 hex) do plano do dry-run")
    m.add_argument("--rollback", default="", help="caminho do journal (em _catalogo/) para restaurar byte a byte")
    m.set_defaults(fn=cmd_assets_catalog_migrate)
    sp = sub.add_parser("assets-scan"); sp.set_defaults(fn=cmd_assets_scan)
    sp.add_argument("--no-probe", action="store_true")
    sp.add_argument("--import-media-use", action="store_true", help="importa 19 sons do media-use (Pixabay) para content/assets/sons/")
    sp.add_argument("--import-synth", action="store_true", help="importa sons sintetizados do sfx_bus (synth:<nome>) para content/assets/sons/")
    sp = sub.add_parser("assets-check"); sp.set_defaults(fn=cmd_assets_check)
    sp.add_argument("--only-ok", action="store_true")
    sp = sub.add_parser("assets-describe", help="descreve imagens de content/assets/imagens/ com modelo de visão (NVIDIA) e grava o bloco visual v2 no sidecar .meta.json")
    sp.add_argument("--folder", default="", help="subpasta de imagens/ (filtro por prefixo de path, ex.: pessoas/mike-tyson)")
    sp.add_argument("--pending", action="store_true", help="só imagens cujo visual está ausente/inválido no sidecar")
    sp.add_argument("--force", action="store_true", help="re-descreve mesmo as que já têm visual válido (cache: 0 requisição nova)")
    sp.add_argument("--limit", type=int, default=0, help="máx. de imagens processadas (0 = todas)")
    sp.add_argument("--model", default=assets_describe.DEFAULT_MODEL, help="modelo vision-language do catálogo NVIDIA")
    sp.set_defaults(fn=cmd_assets_describe)
    sp = sub.add_parser("assets-describe-episode", help="backfill de visão (Nemotron) nos manifestos de episódio assets/<ep>/_manifest/manifesto.json: re-descreve itens magros/pendentes a partir da folha .frames.jpg; --adopt-orphans adota vídeos órfãos da pasta do episódio sem mover nem inventar URL")
    sp.add_argument("--campaign", required=True, help="apelido/sufixo da campanha")
    sp.add_argument("--episode", default="", help="episódio (padrão: todos com manifesto na campanha)")
    sp.add_argument("--force", action="store_true", help="re-descreve também itens já ricos (cache por sha1 da folha: 0 requisição nova)")
    sp.add_argument("--limit", type=int, default=0, help="máx. de itens por episódio (0 = todos)")
    sp.add_argument("--dry-run", action="store_true", help="só lista os alvos; não escreve nada")
    sp.add_argument("--adopt-orphans", action="store_true", help="adota vídeos órfãos da pasta do episódio (folha+visão+item com origem_legada)")
    sp.add_argument("--mark-pending-only", action="store_true", dest="mark_pending_only", help="SEM chamar a visão: marca os magros como pendente explícito (visual vazio honesto, backup datado); p/ quando a rota de imagem está em 503")
    sp.add_argument("--orphan-dir", default="", help="com --adopt-orphans: pasta legada dos órfãos RELATIVA à campanha (ex.: 'assets/001 Frank Sanchez Hits Harder Than Anthony Joshua'); sem isso vale assets/<ep>/broll/")
    sp.add_argument("--model", default=assets_describe.DEFAULT_MODEL, help="modelo vision-language do catálogo NVIDIA")
    sp.set_defaults(fn=cmd_assets_describe_episode)
    sp = sub.add_parser("assets-find"); sp.set_defaults(fn=cmd_assets_find)
    sp.add_argument("q", nargs="+"); sp.add_argument("--folder", default=""); sp.add_argument("--blocked", action="store_true"); sp.add_argument("--limit", type=int, default=None, help="máx. de resultados (default: 8 imagens; --video sem --limit = sem corte; 0 = sem corte)")
    sp.add_argument("--campaign", default="", help="apelido da campanha (settings/campaigns.yaml): usa o domínio declarado em domains: por padrão; --video global (base broll) filtra pelo escopo campaign/used_in, legado pelo segmento do path")
    sp.add_argument("--domain", default="", choices=DOMAINS, help="domínio ativo do filtro (enum DOMAINS); default = domínio da campanha com --campaign, senão general (sem filtro)")
    sp.add_argument("--all-domains", action="store_true", help="ignora o filtro de domínio (mostra assets de todos os domínios)")
    sp.add_argument("--video", action="store_true", help="busca vídeos na projeção do catálogo (nome/nota/tags/descrição, caminho absoluto) em vez de imagens")
    sp.add_argument("--json", action="store_true", help="com --video: imprime somente um array JSON no stdout")
    sp = sub.add_parser("assets-stage", help="copia mp4 (+folha+sidecar) do catálogo para a pasta de projeto do editor; nunca sobrescreve")
    sp.add_argument("--to", required=True, help="pasta de destino do projeto (criada se não existir)")
    grupo_stage = sp.add_mutually_exclusive_group(required=True)
    grupo_stage.add_argument("--sha", default="", help="prefixo hex (>=8 chars) do sha1 do asset")
    grupo_stage.add_argument("--query", default="", help="texto livre (mesma busca de assets-find --video; empate no topo pede --sha)")
    sp.set_defaults(fn=cmd_assets_stage)
    sp = sub.add_parser("assets-adopt", help="registra arquivo fora de assets/ na biblioteca por sha1 (sem mover/copiar), como pendente sem manifesto")
    sp.add_argument("arquivo", help="arquivo de vídeo/imagem a registrar")
    sp.add_argument("--note", default="", help="nota livre do registro")
    sp.set_defaults(fn=cmd_assets_adopt)
    sp = sub.add_parser("assets-fetch"); sp.set_defaults(fn=cmd_assets_fetch)
    sp.add_argument("--q", action="append", required=True, help="busca no Commons (repetível)")
    sp.add_argument("--dest", required=True, help="pasta relativa a content/assets/, ex.: imagens/pessoas/mike-tyson")
    sp.add_argument("--max", type=int, default=12); sp.add_argument("--must", default="", help="texto que o título do arquivo precisa conter")
    sp.add_argument("--min-w", type=int, default=700)
    sp.add_argument("--allow-cc-by", action="store_true", help="aceita CC BY (o crédito entra automático no .md do post)")
    sp = sub.add_parser("assets-migrate-schema", help="reescreve sidecars .meta.json de image-meta/1 (pt) para image-meta/2 (inglês); dry-run, --apply grava")
    sp.add_argument("--apply", action="store_true", help="grava os sidecars convertidos (sem isso só lista)")
    sp.set_defaults(fn=cmd_assets_migrate_schema)
    sp = sub.add_parser("assets-index", help="gera/atualiza manifesto.json por episódio e lista duplicatas")
    sp.add_argument("--campaign-root", default="", help="raiz da campanha (padrão: settings/paths.yaml saida)")
    sp.set_defaults(fn=cmd_assets_index)
    sp = sub.add_parser("assets-preview", help="garimpo passo 0: consulta research-previews/index.jsonl; excluido sai sem rede, ID novo baixa so thumb+storyboard sb0 e monta cheat.jpg (nunca o video)")
    sp.add_argument("alvo", help="video_id ou URL do YouTube do candidato")
    sp.add_argument("--concept", default="", help="conceito do garimpo (gravado na linha pendente de ID novo)")
    sp.set_defaults(fn=cmd_assets_preview)
    sp = sub.add_parser("assets-preview-exclude", help="marca o video_id como excluido no indice (motivo literal) e apaga research-previews/<id>/ inteira; idempotente")
    sp.add_argument("alvo", help="video_id (ou URL) a excluir")
    sp.add_argument("--reason", required=True, help="motivo literal da exclusao (ex.: 'legenda amarela queimada')")
    sp.set_defaults(fn=cmd_assets_preview_exclude)
    sp = sub.add_parser("assets-preview-list", help="lista research-previews/index.jsonl (id, veredito, conceito, motivo); --json global devolve em dados")
    sp.add_argument("--concept", default="", help="filtra pelo conceito (substring, sem caixa)")
    sp.set_defaults(fn=cmd_assets_preview_list)
    sp = sub.add_parser("asset-search", help="busca de B-roll por conceito: biblioteca local + provedores externos (clip.cafe via requisicao JSON, sem DOM); --json devolve dados{library,external}")
    sp.add_argument("q", nargs="+", help="descricao do conceito em ingles (ex.: man walking away in the rain)")
    sp.add_argument("--scope", default="visual", choices=["visual", "dialog", "both"], help="escopo externo: visual (padrao, B-roll) | dialog | both")
    sp.add_argument("--provider", default="all", choices=["all", "clipcafe"], help="provedor externo (default all = todos os registrados)")
    sp.add_argument("--limit", type=int, default=8, help="max. de resultados por secao")
    sp.add_argument("--external-only", action="store_true", help="so a secao externa (clip.cafe)")
    sp.add_argument("--library-only", action="store_true", help="so a biblioteca local")
    sp.add_argument("--folder", default="")
    sp.add_argument("--campaign", default="", help="apelido da campanha (dominio + escopo, como assets-find)")
    sp.add_argument("--domain", default="", choices=DOMAINS, help="dominio da biblioteca (default: o da campanha, senao sem filtro)")
    sp.add_argument("--all-domains", action="store_true")
    sp.add_argument("--genre", default=""); sp.add_argument("--type", default="", choices=["", "movies", "tv"])
    sp.add_argument("--rated", default=""); sp.add_argument("--title", default="")
    sp.add_argument("--year-start", type=int, default=0); sp.add_argument("--year-end", type=int, default=0)
    sp.add_argument("--duration-min", type=int, default=0); sp.add_argument("--duration-max", type=int, default=0)
    sp.add_argument("--sort", default=""); sp.add_argument("--concept", default="", help="conceito do garimpo (gravado no preview ao inspecionar)")
    sp.set_defaults(fn=_cmd_asset_search)
    sp = sub.add_parser("assets-migrate", help="migra assets legados para estrutura por episódio (dry-run, --apply --confirm, --rollback)")
    sp.add_argument("--campaign", required=True, help="apelido da campanha (ex.: david-benavidez)")
    sp.add_argument("--episode", default="", help="filtrar por episódio específico")
    sp.add_argument("--apply", action="store_true", help="aplicar migração (requer --confirm)")
    sp.add_argument("--confirm", default="", help="SHA1 (curto ou longo) para confirmar; omitir para todos")
    sp.add_argument("--rollback", action="store_true", help="desfazer última migração (requer --confirm)")
    sp.set_defaults(fn=cmd_assets_migrate)
