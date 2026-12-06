"""Comando `campaign-tracking`: tracking de publicações por campanha.
Subcomandos: init, add, update, validate, summary, ics, missing.
"""
from __future__ import annotations

import argparse
from pathlib import Path


def register(sub: argparse._SubParsersAction) -> None:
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
    p_add.add_argument("--status", required=True, choices=("posted", "scheduled", "planned"))
    p_add.add_argument("--url", default="", help="URL do post (obrigatório para posted/scheduled)")
    p_add.add_argument("--datetime", default="", help="Data/hora ISO 8601 local (ex: 2026-12-03T22:00)")
    p_add.add_argument("--tz", default="", help="Timezone IANA (ex: America/Sao_Paulo)")
    p_add.add_argument("--views", type=int, default=0)
    p_add.add_argument("--earnings", type=float, default=0.0)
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
    p_update.set_defaults(fn=cmd_update)

    # validate
    p_validate = sub_cmd.add_parser("validate", help="Valida tracking.md")
    p_validate.add_argument("--campaign", required=True)
    p_validate.set_defaults(fn=cmd_validate)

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


# --- Implementações placeholder (fase CMP-1B implementará) ---

def _get_campaign(campaign_name: str):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from core.paths import Campaign
    return Campaign.find(campaign_name)


def cmd_init(a) -> None:
    c = _get_campaign(a.campaign)
    tracking_path = c.tracking_path
    if tracking_path.exists():
        raise SystemExit(f"tracking.md já existe: {tracking_path}")
    tracking_path.parent.mkdir(parents=True, exist_ok=True)
    from .models import GlobalConfig, TrackingData
    from datetime import datetime
    # Influenciador: pasta pai da pasta "campanhas" (ex: podcast/double-coverage/campanhas/shannon-briggs -> double-coverage)
    parts = c.root.parts
    influenciador = "unknown"
    for i, part in enumerate(parts):
        if part == "campanhas" and i > 0:
            influenciador = parts[i - 1]
            break
    gc = GlobalConfig(
        campanha=c.name,
        influenciador=influenciador,
        criado_em=datetime.now().date().isoformat(),
        atualizado_em=datetime.now().isoformat(timespec="seconds"),
        pasta_base=str(c.root),
    )
    data = TrackingData(global_config=gc)
    from .tracking import TrackingFile
    tf = TrackingFile(c)
    tf.data = data
    tf.save()
    print(f"tracking.md criado: {tracking_path}")


def cmd_add(a) -> None:
    c = _get_campaign(a.campaign)
    from .tracking import TrackingFile
    from .models import PlatformPost, ClipEntry
    from datetime import datetime
    import zoneinfo

    tf = TrackingFile(c)
    tf.load()

    # Se o clipe não existe, criar entrada básica
    clip_exists = any(clip.clip_id == a.clip for clip in tf.data.clips)
    if not clip_exists:
        # Tentar inferir título da pasta cortes/C##/
        titulo = a.clip
        corte_dir = c.cortes / a.clip
        if corte_dir.exists():
            # Procurar por arquivos .md ou .mp4 para inferir título
            for f in corte_dir.iterdir():
                if f.suffix in (".md", ".mp4"):
                    titulo = f.stem
                    break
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
        # Converter para ISO 8601 com offset
        tz = zoneinfo.ZoneInfo(a.tz)
        dt = datetime.fromisoformat(a.datetime).replace(tzinfo=tz)
        datetime_post = dt.isoformat()
    else:
        datetime_post = ""

    pub = PlatformPost(
        plataforma=a.platform,
        status=a.status,
        url_post=a.url,
        datetime_post=datetime_post,
        views=a.views,
        earnings=a.earnings,
        cloud_url=a.cloud_url,
        obs=a.obs,
    )
    tf.add_publicacao(a.clip, pub)
    print(f"Publicação adicionada: {a.clip} {a.platform} {a.status}")


def cmd_update(a) -> None:
    c = _get_campaign(a.campaign)
    from .tracking import TrackingFile
    tf = TrackingFile(c)
    tf.load()
    tf.update_metricas(a.clip, a.platform, a.views, a.earnings)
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


def cmd_summary(a) -> None:
    c = _get_campaign(a.campaign)
    from .tracking import TrackingFile
    tf = TrackingFile(c)
    tf.load()
    print(f"=== Resumo da campanha: {c.name} ===")
    for clip in tf.data.clips:
        print(f"\n{clip.clip_id} — {clip.titulo}")
        for pub in clip.publicacoes:
            print(f"  {pub.plataforma:12} {pub.status:10} views={pub.views:>8} earnings={pub.earnings:>7.2f} seq={pub.seq}")


def cmd_ics(a) -> None:
    raise SystemExit("ICS generator será implementado na fase CMP-1C")


def cmd_missing(a) -> None:
    raise SystemExit("Missing scanner será implementado na fase CMP-1C")