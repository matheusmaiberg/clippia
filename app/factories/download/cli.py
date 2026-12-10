"""Comandos da factory download: download-episode (fonte da campanha em bruto/) e download-asset (B-roll do episódio do clipe em <campanha>/assets/<ep>/broll/, sidecar e folha em assets/<ep>/_manifest/).
Ambos usam a mesma porta `ytdlp.Downloader`; o destino nunca vem de flag de pasta (só de settings/*.yaml)."""
from __future__ import annotations


def cmd_download_episode(a) -> None:
    from core.paths import Campaign
    from .episode import download_episode
    r = download_episode(Campaign.find(a.campaign), a.url, a.arquivo, max_res=a.max_res)
    print(f"episódio baixado: {r['arquivo']}\n  título: {r['titulo']} | canal: {r['canal']} | id: {r['id']}")
    print(f"  declare em documentos/fontes.yaml:  fontes:\n    <id>:\n      arquivo: {r['arquivo'].name}\n      offset_s: 0\n      tipo: download")


def cmd_download_asset(a) -> None:
    from core.paths import Campaign
    from .asset import download_asset
    r = download_asset(Campaign.find(a.campaign), a.clip, a.url, a.start, a.dur, a.note)
    print(f"asset baixado: {r['arquivo']} ({r['dur_s']} s)\n  referência no clip.json (broll[].file): {r['asset_id']}")
    print(f"  folha de quadros: {r['sheet']}\n  sidecar: {r['sidecar']}")
    print("  PRÓXIMO PASSO (IA): ler a folha de quadros e preencher no sidecar visual.logos (lista; [] se não há logo), visual.tags, visual.acao, "
          "defaults.ia_gerado (false/true) e visual.lido_por; depois usar no clip.json em `broll` com file = \"asset:<sha12>\" (os 12 primeiros chars do sha1 do manifesto assets/<ep>/_manifest/manifesto.json; caminho absoluto também vale), src_start, start, end <= 2 s.")


def register(sub) -> None:
    sp = sub.add_parser("download-episode", help="baixa o episódio da campanha para bruto/ (pedido explícito do usuário)")
    sp.add_argument("--campaign", required=True)
    sp.add_argument("--url", required=True)
    sp.add_argument("--arquivo", default="", help="só o NOME do arquivo (padrão: settings/naming.yaml fontes.download)")
    sp.add_argument("--max-res", type=int, default=1080, help="lado menor máximo em px (vertical 1080x1920 = 1080)")
    sp.set_defaults(fn=cmd_download_episode)
    sp = sub.add_parser("download-asset", help="baixa o trecho de um vídeo como B-roll do episódio do clipe: assets/<ep>/broll/ (+ sidecar e folha de quadros em assets/<ep>/_manifest/)")
    sp.add_argument("--campaign", required=True)
    sp.add_argument("--clip", required=True)
    sp.add_argument("--url", required=True)
    sp.add_argument("--start", type=float, required=True)
    sp.add_argument("--dur", type=float, required=True)
    sp.add_argument("--note", default="", help="o que aparece no trecho (rascunho de visual.acao)")
    sp.set_defaults(fn=cmd_download_asset)
