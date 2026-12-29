"""Comandos `campaign-init` (estrutura da campanha) e `campaign-tracking` (publicações).
Subcomandos de tracking: init, add, update, validate, summary, ics, missing.
"""
from __future__ import annotations

import argparse
from pathlib import Path


def register(sub: argparse._SubParsersAction) -> None:
    from .postsend import add_parser as _post_send
    _post_send(sub)
    from .postflow import add_parser as _post_flow
    _post_flow(sub)
    from .postjob import add_parser as _post_job
    _post_job(sub)
    p_new = sub.add_parser("campaign-init", help="Cria a estrutura padrão de uma campanha nova (pastas de settings/paths.yaml, .clippia, identidade)")
    p_new.add_argument("--campaign", required=True, help="Apelido de settings/campaigns.yaml ou caminho relativo (ex.: podcast/inside-deal/ryan-serhant)")
    p_new.set_defaults(fn=cmd_init_campaign)
    p = sub.add_parser("campaign-tracking", help="Tracking de publicações da campanha")
    sub_cmd = p.add_subparsers(dest="tracking_cmd", required=True)

    # init
    p_init = sub_cmd.add_parser("init", help="Inicializa tracking.md da campanha")
    p_init.add_argument("--campaign", required=True, help="Apelido da campanha (settings/campaigns.yaml)")
    p_init.set_defaults(fn=cmd_init)

    # add
    p_add = sub_cmd.add_parser("add", help="Adiciona/atualiza publicação")
    p_add.add_argument("--campaign", required=True)
    p_add.add_argument("--clip", required=True, help="ID do clipe (ex: C14)")
    p_add.add_argument("--platform", required=True, choices=("tiktok", "instagram", "youtube", "x", "facebook"))
    p_add.add_argument("--status", required=True, choices=("posted", "scheduled", "planned", "draft"))
    p_add.add_argument("--url", default="", help="URL do post (obrigatório para posted/scheduled)")
    p_add.add_argument("--datetime", default="", help="Data/hora ISO 8601 local (ex: 2026-12-03T22:00)")
    p_add.add_argument("--tz", default="", help="Timezone IANA (ex: America/Sao_Paulo)")
    p_add.add_argument("--views", type=int, default=0)
    p_add.add_argument("--earnings", type=float, default=0.0)
    p_add.add_argument("--postiz-id", default="", dest="postiz_id", help="Id do post no servidor Postiz (vínculo p/ releaseURL/CR futuro)")
    p_add.add_argument("--cloud-url", default="", dest="cloud_url")
    p_add.add_argument("--obs", default="")
    p_add.set_defaults(fn=cmd_add)

    # update
    p_update = sub_cmd.add_parser("update", help="Atualiza métricas de publicação existente")
    p_update.add_argument("--campaign", required=True)
    p_update.add_argument("--clip", required=True)
    p_update.add_argument("--platform", required=True, choices=("tiktok", "instagram", "youtube", "x", "facebook"))
    p_update.add_argument("--views", type=int)
    p_update.add_argument("--earnings", type=float)
    p_update.add_argument("--postiz-id", default=None, dest="postiz_id", help="Id do post no Postiz (vínculo; casa a linha exata quando já gravado)")
    p_update.add_argument("--url", default=None, help="URL pública (releaseURL do Postiz entra aqui na publicação)")
    p_update.add_argument("--status", default=None, choices=("posted", "scheduled", "planned", "draft"))
    p_update.add_argument("--datetime", default=None, help="Data/hora ISO 8601 do post")
    p_update.set_defaults(fn=cmd_update)

    # validate
    p_validate = sub_cmd.add_parser("validate", help="Valida tracking.md")
    p_validate.add_argument("--campaign", required=True)
    p_validate.set_defaults(fn=cmd_validate)

    # ics-validate
    p_ics_validate = sub_cmd.add_parser("ics-validate", help="Valida arquivo ICS (RFC 5545)")
    p_ics_validate.add_argument("--campaign", required=True)
    p_ics_validate.add_argument("--input", default="campaign.ics", help="Arquivo ICS (padrão: campaign.ics na pasta documentos)")
    p_ics_validate.set_defaults(fn=cmd_ics_validate)

    # summary
    p_summary = sub_cmd.add_parser("summary", help="Resumo da campanha")
    p_summary.add_argument("--campaign", required=True)
    p_summary.set_defaults(fn=cmd_summary)

    # ics
    p_ics = sub_cmd.add_parser("ics", help="Gera ICS da campanha")
    p_ics.add_argument("--campaign", required=True)
    p_ics.add_argument("--output", default="campaign.ics")
    p_ics.set_defaults(fn=cmd_ics)

    # missing
    p_missing = sub_cmd.add_parser("missing", help="Lista clipes sem postagem na plataforma")
    p_missing.add_argument("--campaign", required=True)
    p_missing.add_argument("--platform", required=True, choices=("tiktok", "instagram", "youtube", "x", "facebook"))
    p_missing.set_defaults(fn=cmd_missing)


def _get_campaign(campaign_name: str):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from core.paths import Campaign
    return Campaign.find(campaign_name)


def cmd_init_campaign(a) -> dict:
    """Cria a estrutura padrão da campanha: as pastas visíveis de `settings/paths.yaml`
    (`assets/` entra mesmo se o YAML não listar), `identidade/` (nome em `paths.internas`)
    e `.clippia/` com `campanha.json` mínimo. Idempotente: nunca apaga nem sobrescreve
    arquivo existente. `--campaign` é apelido ou caminho relativo à raiz de saída
    (absoluto e `..` são ERRO, como no resto da CLI)."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from core.atomicio import write_json
    from core.paths import sem_nivel_campanhas
    from core.settings import load as settings

    s = settings()
    entrada = str(a.campaign).strip()
    # Valida a entrada ANTES de remover as barras: `.strip("/")` transformava
    # "/tmp/.../campanha" (absoluto) em relativo e deixava passar no POSIX.
    cru = Path(entrada.replace("\\", "/"))
    if not entrada.strip("/") or cru.is_absolute() or cru.drive or ".." in cru.parts:
        raise SystemExit(f"--campaign inválido (absoluto, com '..' ou vazio): {a.campaign!r}")
    raw = entrada.replace("\\", "/").strip("/")
    rel = s.campaigns.aliases.get(raw.lower(), raw).replace("\\", "/").strip("/")
    p = Path(rel)
    if p.is_absolute() or p.drive or ".." in p.parts or not rel:
        raise SystemExit(f"--campaign inválido (absoluto, com '..' ou vazio): {a.campaign!r}")
    # Campanha nova segue o layout atual, mesmo que o apelido/caminho traga o nível antigo.
    rel = sem_nivel_campanhas(rel)
    root = s.paths.raiz_saida / rel
    if not root.is_relative_to(s.paths.raiz_saida):
        raise SystemExit(f"campanha fora da raiz de saída ({root}); ajuste settings/paths.yaml")

    nomes = [*s.paths.pastas.values(), s.paths.pastas.get("assets", "assets")]
    alvos = list(dict.fromkeys(
        [root / nome for nome in nomes]
        + [root / s.paths.internas["identidade"], root / s.paths.interno]
    ))
    criadas, existentes = [], []
    for d in alvos:
        if d.is_dir():
            existentes.append(str(d))
        else:
            d.mkdir(parents=True, exist_ok=True)
            criadas.append(str(d))

    cfg = root / s.paths.interno / "campanha.json"
    if cfg.exists():
        existentes.append(str(cfg))
    else:
        write_json(cfg, {"nome": root.name}, indent=2)
        criadas.append(str(cfg))

    print(f"campanha: {root}")
    for c in criadas:
        print(f"  criada: {c}")
    for e in existentes:
        print(f"  já existia: {e}")
    print(f"OK: estrutura pronta ({len(criadas)} criada(s), {len(existentes)} já existia(m))")
    return {"campanha": str(root), "criadas": criadas, "existentes": existentes}


def cmd_init(a) -> None:
    c = _get_campaign(a.campaign)
    tracking_path = c.tracking_path
    if tracking_path.exists():
        raise SystemExit(f"tracking.md já existe: {tracking_path}")
    # Defaults do front-matter moram em TrackingFile.create (fonte única,
    # reusada pela escrita automática do post-send quando o arquivo não existe).
    from .tracking import TrackingFile
    TrackingFile.create(c)
    print(f"tracking.md criado: {tracking_path}")


def _datetime_post(raw: str, tz_name: str) -> str:
    """ISO do --datetime -> ISO com offset.

    CORRECÇÃO: offset já presente na entrada é PRESERVADO; o tz do --tz só
    entra quando a entrada é naive (o antigo `.replace(tzinfo=tz)` sobrescrevia).
    """
    from core.timeparse import parse_iso

    dt = parse_iso(raw, naive="reject")  # ciente: preserva o offset, sem carregar o tz
    if dt is not None:
        return dt.isoformat()
    if parse_iso(raw, naive="utc") is None:
        raise ValueError(f"datetime inválido: {raw!r}")
    import zoneinfo

    return parse_iso(raw, naive=zoneinfo.ZoneInfo(tz_name)).isoformat()


def cmd_add(a) -> None:
    c = _get_campaign(a.campaign)
    from .tracking import TrackingFile
    from .models import PlatformPost, ClipEntry
    from core.cliplayout import clip_dir, parse_clip_ref

    tf = TrackingFile(c)
    tf.load()

    # Se o clipe não existe, criar entrada básica (casa também por número:
    # "C002", "002" e o C002 já gravado são o mesmo clipe)
    import re
    def _num(ref):
        m = re.fullmatch(r"[Cc]?(\d+)", str(ref).strip())
        return int(m.group(1)) if m else None
    clip_entry = next((clip for clip in tf.data.clips
                       if _num(clip.clip_id) is not None and _num(clip.clip_id) == _num(a.clip)), None)
    if clip_entry is None:
        # Título: sufixo da pasta cortes/<NNN Título>/ (parse_clip_ref.title);
        # sem título na pasta, cai no stem do primeiro .md/.mp4 (legado).
        titulo = a.clip
        try:
            cr = parse_clip_ref(c.root, a.clip)
            titulo = cr.title or titulo
            if not cr.title:
                corte_dir = clip_dir(c, cr.folder.name)
                if corte_dir.exists():
                    for f in corte_dir.iterdir():
                        if f.suffix in (".md", ".mp4"):
                            titulo = f.stem
                            break
        except SystemExit:
            pass
        clip_entry = ClipEntry(clip_id=a.clip, titulo=titulo)
        tf.data.clips.append(clip_entry)

    # Validar datetime/tz para posted/scheduled
    if a.status in ("posted", "scheduled"):
        if not a.datetime:
            raise SystemExit("--datetime obrigatório para status posted/scheduled")
        if not a.tz:
            raise SystemExit("--tz obrigatório para status posted/scheduled")
        if not a.url:
            raise SystemExit("--url obrigatório para status posted/scheduled")
        # Converter para ISO 8601 com offset (preserva offset existente)
        datetime_post = _datetime_post(a.datetime, a.tz)
    elif a.datetime:
        # planned/draft: datetime opcional; com tz anexa, com offset no valor usa como está
        datetime_post = _datetime_post(a.datetime, a.tz or "UTC")
    else:
        datetime_post = ""

    pub = PlatformPost(
        plataforma=a.platform,
        status=a.status,
        postiz_id=getattr(a, "postiz_id", "") or "",
        url_post=a.url,
        datetime_post=datetime_post,
        views=a.views,
        earnings=a.earnings,
        cloud_url=a.cloud_url,
        obs=a.obs,
    )
    tf.add_publicacao(clip_entry.clip_id, pub)
    print(f"Publicação adicionada: {a.clip} {a.platform} {a.status}")


def cmd_update(a) -> None:
    c = _get_campaign(a.campaign)
    from .tracking import TrackingFile
    tf = TrackingFile(c)
    tf.load()
    tf.update_metricas(a.clip, a.platform, a.views, a.earnings,
                       postiz_id=getattr(a, "postiz_id", None), url_post=getattr(a, "url", None),
                       status=getattr(a, "status", None), datetime_post=getattr(a, "datetime", None))
    print(f"Métricas atualizadas: {a.clip} {a.platform}")


def cmd_validate(a) -> None:
    c = _get_campaign(a.campaign)
    from .tracking import TrackingFile
    tf = TrackingFile(c)
    tf.load()
    errors = tf.validate()
    if errors:
        for e in errors:
            print(f"ERRO: {e}")
        raise SystemExit(1)
    print("OK: tracking.md válido")


def cmd_ics_validate(a) -> None:
    c = _get_campaign(a.campaign)
    from .ics_generator import validate_ics_file
    from pathlib import Path
    
    ics_path = Path(a.input)
    if not ics_path.is_absolute():
        # Se não for absoluto, procurar na pasta documentos
        ics_path = c.documentos / a.input
    
    if not ics_path.exists():
        raise SystemExit(f"Arquivo ICS não encontrado: {ics_path}")
    
    errors = validate_ics_file(ics_path)
    if errors:
        for e in errors:
            print(f"ERRO ICS: {e}")
        raise SystemExit(1)
    print(f"OK: {ics_path} válido (RFC 5545)")


def cmd_summary(a) -> None:
    c = _get_campaign(a.campaign)
    from .tracking import TrackingFile
    tf = TrackingFile(c)
    tf.load()

    # Totais por plataforma
    platform_totals: dict[str, dict] = {}
    total_clips = len(tf.data.clips)
    clips_with_posts = 0
    total_views = 0
    total_earnings = 0.0

    for clip in tf.data.clips:
        clip_has_posted = False
        for pub in clip.publicacoes:
            if pub.status in ("posted", "scheduled"):
                clip_has_posted = True
                p = platform_totals.setdefault(pub.plataforma, {"views": 0, "earnings": 0.0, "posts": 0})
                p["views"] += pub.views
                p["earnings"] += pub.earnings
                p["posts"] += 1
                total_views += pub.views
                total_earnings += pub.earnings
        if clip_has_posted:
            clips_with_posts += 1

    # Melhor plataforma (por earnings, depois views)
    best_platform = ""
    best_earnings = -1.0
    best_views = -1
    for platform, totals in platform_totals.items():
        if totals["earnings"] > best_earnings or (totals["earnings"] == best_earnings and totals["views"] > best_views):
            best_earnings = totals["earnings"]
            best_views = totals["views"]
            best_platform = platform

    print(f"=== Resumo da campanha: {c.name} ===")
    print(f"Total de clipes: {total_clips}")
    print(f"Clipe(s) com postagem: {clips_with_posts}")
    print(f"Total de views: {total_views:,}")
    print(f"Total de earnings: ${total_earnings:.2f}")
    if best_platform:
        print(f"Melhor plataforma: {best_platform} (${best_earnings:.2f}, {best_views:,} views)")

    print("\n--- Por plataforma ---")
    for platform in ("tiktok", "instagram", "youtube", "x", "facebook"):
        if platform in platform_totals:
            t = platform_totals[platform]
            print(f"  {platform:12} posts={t['posts']:>3} views={t['views']:>10,} earnings=${t['earnings']:>8.2f}")
        else:
            print(f"  {platform:12} posts=  0 views=          0 earnings=$      0.00")

    print("\n--- Detalhe por clipe ---")
    for clip in tf.data.clips:
        print(f"\n{clip.clip_id} — {clip.titulo}")
        if not clip.publicacoes:
            print("  (sem publicações)")
        for pub in clip.publicacoes:
            extra = f" postiz_id={pub.postiz_id}" if pub.postiz_id else ""
            print(f"  {pub.plataforma:12} {pub.status:10} views={pub.views:>8} earnings={pub.earnings:>7.2f} seq={pub.seq}{extra}")


def cmd_ics(a) -> None:
    c = _get_campaign(a.campaign)
    from .tracking import TrackingFile
    from .ics_generator import generate_ics
    from core import atomicio

    tf = TrackingFile(c)
    tf.load()

    ics_content = generate_ics(tf.data, c.name)

    output_path = Path(a.output)
    if output_path == Path("campaign.ics"):
        # Default: salvar na pasta documentos da campanha
        output_path = c.documentos / "campaign.ics"

    atomicio.write_text(output_path, ics_content)
    print(f"ICS gerado: {output_path}")


def cmd_missing(a) -> None:
    c = _get_campaign(a.campaign)
    from .tracking import TrackingFile
    from .clip_registry import scan_cortes

    tf = TrackingFile(c)
    tf.load()

    all_clips = scan_cortes(c)
    platform = a.platform

    # Clipes que têm publicação nessa plataforma com status posted/scheduled.
    # Compara por NÚMERO do clipe: scan_cortes emite C02 e o tracking pode ter
    # C002 (mesmo clipe) — draft/planned não contam (continuam faltando).
    import re as _re
    def _num(ref):
        m = _re.fullmatch(r"[Cc]?(\d+)", str(ref).strip())
        return int(m.group(1)) if m else None
    nums_with_platform = set()
    clips_with_platform = set()
    for clip in tf.data.clips:
        for pub in clip.publicacoes:
            if pub.plataforma == platform and pub.status in ("posted", "scheduled"):
                clips_with_platform.add(clip.clip_id)
                n = _num(clip.clip_id)
                if n is not None:
                    nums_with_platform.add(n)
                break

    missing = [clip_id for clip_id in all_clips if _num(clip_id) not in nums_with_platform]

    print(f"=== Clipes sem postagem em {platform} ({c.name}) ===")
    print(f"Total de clipes em cortes/: {len(all_clips)}")
    print(f"Clipe(s) já postados: {len(clips_with_platform)}")
    print(f"Clipe(s) faltando: {len(missing)}")

    if missing:
        print("\nFaltando:")
        for clip_id in missing:
            print(f"  {clip_id}")
    else:
        print("\nTodos os clipes já têm postagem nesta plataforma.")