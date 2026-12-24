"""Comandos da factory download: download-episode (fonte da campanha em bruto/) e download-asset (B-roll do episódio do clipe em <campanha>/assets/<ep>/broll/, metadados no manifesto e folha em assets/<ep>/_manifest/).
Ambos usam a mesma porta `ytdlp.Downloader`; o destino nunca vem de flag de pasta (só de settings/*.yaml)."""
from __future__ import annotations


def cmd_download_episode(a) -> None:
    from core.paths import Campaign
    from .episode import download_episode
    r = download_episode(Campaign.find(a.campaign), a.url, a.arquivo, max_res=a.max_res)
    print(f"episódio baixado: {r['arquivo']}\n  título: {r['titulo']} | canal: {r['canal']} | id: {r['id']}")
    if r.get("meta"):
        print(f"  meta: {r['meta']} | capítulos: {r['capitulos']}")
    elif r.get("meta_erro"):
        print(f"  AVISO: yt_meta.json não gravado: {r['meta_erro']}")
    print(f"  declare em documentos/fontes.yaml:  fontes:\n    <id>:\n      arquivo: {r['arquivo'].name}\n      offset_s: 0\n      tipo: download")


def cmd_download_asset(a) -> None:
    from core.paths import Campaign
    from .asset import download_asset
    r = download_asset(Campaign.find(a.campaign), a.clip, a.url, a.start, a.dur, a.note, describe=not a.no_describe)
    print(f"asset baixado: {r['arquivo']} ({r['dur_s']} s)\n  referência no clip.json (broll[].file): {r['asset_id']}")
    print(f"  folha de quadros: {r['sheet']}\n  manifesto: {r['manifest']}")
    if r.get("aviso"):
        print(f"  AVISO: {r['aviso']}")
    elif r.get("descrito"):
        print("  folha lida pela visão: visual preenchido em inglês no manifesto (visual.read_by = modelo + data)")
    print("  PRÓXIMO PASSO (IA): a folha de quadros já é lida pela visão automaticamente (visual preenchido em inglês no manifesto, schema episode-assets/2); "
          "defaults.ai_generated já nasce false (download = footage real). O HUMANO revisa visual.sensitive/visual.read_by e a licença; depois usar no clip.json em `broll` com file = \"asset:<sha12>\" (os 12 primeiros chars do sha1 do manifesto assets/<ep>/_manifest/manifesto.json; caminho absoluto também vale), src_start, start, end <= 2 s.")


def register(sub) -> None:
    sp = sub.add_parser("download-episode", help="baixa o episódio da campanha para bruto/ (pedido explícito do usuário)")
    sp.add_argument("--campaign", required=True)
    sp.add_argument("--url", required=True)
    sp.add_argument("--arquivo", default="", help="só o NOME do arquivo (padrão: settings/naming.yaml fontes.download)")
    sp.add_argument("--max-res", type=int, default=1080, help="lado menor máximo em px (vertical 1080x1920 = 1080)")
    sp.set_defaults(fn=cmd_download_episode)
    sp = sub.add_parser("download-asset", help="baixa o trecho de um vídeo como B-roll do episódio do clipe: assets/<ep>/broll/ (+ metadados no manifesto e folha de quadros em assets/<ep>/_manifest/)")
    sp.add_argument("--campaign", required=True)
    sp.add_argument("--clip", required=True)
    sp.add_argument("--url", required=True)
    sp.add_argument("--start", type=float, required=True)
    sp.add_argument("--dur", type=float, required=True)
    sp.add_argument("--note", default="", help="o que aparece no trecho (nota do operador; NÃO vira descrição — pendente fica com visual vazio)")
    sp.add_argument("--no-describe", action="store_true",
                    help="bypass explícito: NÃO descrever a folha com o modelo de visão; o item fica pendente explícito (describe_status=pending, visual sem read_by/tags) e o comando sucede. Sem esta flag a visão é obrigatória e falha = erro")
    sp.set_defaults(fn=cmd_download_asset)
