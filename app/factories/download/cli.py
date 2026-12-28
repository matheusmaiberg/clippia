"""Comandos da factory download: download-episode (fonte da campanha em bruto/) e download-asset (B-roll: original na raiz global Videos/broll/<sha12>-<nome>, folha em .metadata/frames/ e item no manifesto global .metadata/manifests/<campanha>-<ep>.json; legado <campanha>/assets/<ep>/broll segue legível).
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


def _validate_download_asset_args(a) -> None:
    """Combinações válidas, nomeadas (antes do argparse required virar TypeError no núcleo)."""
    has_from = bool(getattr(a, "from_ref", ""))
    has_url = bool(getattr(a, "url", ""))
    has_start = getattr(a, "start", None) is not None
    has_dur = getattr(a, "dur", None) is not None
    if has_from and has_url:
        raise SystemExit("download-asset: --from e --url sao mutuamente exclusivos (use um ou outro)")
    if has_from:
        if has_start != has_dur:
            raise SystemExit("download-asset: com --from, --start e --dur vem juntos (os dois ou nenhum; "
                             "sem os dois, a janela vem do preview)")
    elif has_url:
        if not (has_start and has_dur):
            raise SystemExit("download-asset: --url exige --start e --dur (os dois)")
    else:
        raise SystemExit("download-asset: informe --url (com --start/--dur) ou --from clipcafe:<id>")
    if getattr(a, "concept", "") and not has_from:
        raise SystemExit("download-asset: --concept so vale com --from")
    if getattr(a, "skip_preview", False) and not has_from:
        raise SystemExit("download-asset: --skip-preview so vale com --from")


def cmd_download_asset(a) -> None:
    from core.paths import Campaign
    from .asset import download_asset, download_asset_from_candidate, _resolve_candidate
    _validate_download_asset_args(a)
    if getattr(a, "from_ref", ""):
        cand = _resolve_candidate(a.from_ref)
        override = None
        if a.start is not None and a.dur is not None:
            override = (a.start, a.start + a.dur)
        r = download_asset_from_candidate(
            Campaign.find(a.campaign), a.clip, cand, conceito=getattr(a, "concept", "") or "",
            note=a.note or "", override_window=override,
            skip_preview=bool(getattr(a, "skip_preview", False)),
            describe=not a.no_describe, with_audio=a.with_audio, refresh=a.refresh,
            transcribe=not bool(getattr(a, "no_transcribe", False)))
    else:
        r = download_asset(Campaign.find(a.campaign), a.clip, a.url, a.start, a.dur, a.note,
                           describe=not a.no_describe, with_audio=a.with_audio, refresh=a.refresh,
                           transcribe=not bool(getattr(a, "no_transcribe", False)))
    print(f"asset baixado: {r['arquivo']} ({r['dur_s']} s)\n  referência no clip.json (broll[].file): {r['asset_id']}")
    if r.get("has_audio"):
        print("  com áudio: technical.has_audio=True (o render usa o áudio do trecho)")
    elif getattr(a, "with_audio", False):
        print("  AVISO: --with-audio pedido, mas o trecho baixado NAO tem audio (technical.has_audio=False)")
    _tr = r.get("transcript") if isinstance(r.get("transcript"), dict) else None
    if _tr and _tr.get("status") == "ok":
        _nw = sum(len((s or {}).get("words") or []) for s in (_tr.get("segments") or []))
        print(f"  transcrição de palavras: transcript.status=ok ({_tr.get('model') or '?'}"
              f"{', ' + _tr['language'] if _tr.get('language') else ''}; "
              f"{len(_tr.get('segments') or [])} segmento(s), {_nw} palavra(s) no manifesto)")
    elif _tr and _tr.get("status") == "error" and getattr(a, "with_audio", False):
        print(f"  AVISO: transcrição do trecho falhou ({_tr.get('error')}); transcript.status=error no manifesto (download ok)")
    elif _tr and _tr.get("status") == "skipped" and getattr(a, "with_audio", False):
        print("  transcrição do trecho: transcript.status=skipped (trecho sem áudio)")
    if r.get("refresh"):
        print(f"  --refresh: arquivo substituído; referência antiga saiu do manifesto" +
              (f"; backup do anterior em {r['backup']}" if r.get("backup") else "; sem backup (primeiro download ou conteúdo idêntico)"))
    print(f"  folha de quadros: {r['sheet']}\n  manifesto: {r['manifest']}")
    if r.get("aviso"):
        print(f"  AVISO: {r['aviso']}")
    elif r.get("descrito"):
        print("  folha lida pela visão: visual preenchido em inglês no manifesto (visual.read_by = modelo + data)")
    print("  PRÓXIMO PASSO (IA): a folha de quadros já é lida pela visão automaticamente (visual preenchido em inglês no manifesto, schema episode-assets/2); "
          "defaults.ai_generated já nasce false (download = footage real). O HUMANO revisa visual.sensitive/visual.read_by e a licença; depois usar no clip.json em `broll` com file = \"asset:<sha12>\" (os 12 primeiros chars do sha1 do manifesto global .metadata/manifests/<campanha>-<ep>.json; caminho absoluto também vale), src_start, start, end <= 2 s.")


def register(sub) -> None:
    sp = sub.add_parser("download-episode", help="baixa o episódio da campanha para bruto/ (pedido explícito do usuário)")
    sp.add_argument("--campaign", required=True)
    sp.add_argument("--url", required=True)
    sp.add_argument("--arquivo", default="", help="só o NOME do arquivo (padrão: settings/naming.yaml fontes.download)")
    sp.add_argument("--max-res", type=int, default=1080, help="lado menor máximo em px (vertical 1080x1920 = 1080)")
    sp.set_defaults(fn=cmd_download_episode)
    sp = sub.add_parser("download-asset", help="baixa o trecho de um vídeo como B-roll do episódio do clipe: original na raiz global Videos/broll/<sha12>-<nome> (+ folha em .metadata/frames/ e item no manifesto .metadata/manifests/<campanha>-<ep>.json); com --from, baixa o candidato do asset-search (preview escolhe a janela)")
    sp.add_argument("--campaign", required=True)
    sp.add_argument("--clip", required=True)
    sp.add_argument("--from", dest="from_ref", default="", help="candidato externo: clipcafe:<clipID> (do asset-search; a janela vem do preview, salvo --start/--dur)")
    sp.add_argument("--concept", default="", help="com --from: o que o preview julga e grava na denylist (precedencia: esta flag > query da busca > --note)")
    sp.add_argument("--skip-preview", action="store_true", help="com --from: dispensa o preview SOMENTE junto de --start/--dur (bypass registrado no origin)")
    sp.add_argument("--url", required=False, default="")
    sp.add_argument("--start", type=float, required=False, default=None)
    sp.add_argument("--dur", type=float, required=False, default=None)
    sp.add_argument("--note", default="", help="o que aparece no trecho (nota do operador; NÃO vira descrição — pendente fica com visual vazio)")
    sp.add_argument("--no-describe", action="store_true",
                    help="bypass explícito: NÃO descrever a folha com o modelo de visão; o item fica pendente explícito (describe_status=pending, visual sem read_by/tags) e o comando sucede. Sem esta flag a visão é obrigatória e falha = erro")
    sp.add_argument("--with-audio", action="store_true",
                    help="baixa vídeo+áudio (bv*+ba/b) em vez de só vídeo; grava technical.has_audio=True e transcreve as palavras do trecho (Whisper word_timestamps) no item como transcript (status ok/error/skipped; tempos relativos ao início do arquivo). O reuso passa a exigir item que já tenha áudio; item com áudio sem transcript ganha backfill oportunístico")
    sp.add_argument("--no-transcribe", action="store_true",
                    help="com --with-audio: dispensa a transcrição de palavras do trecho (item novo fica sem transcript; reuso mantém o transcript já existente)")
    sp.add_argument("--refresh", action="store_true",
                    help="baixa de novo ignorando reuso e a trava 'já existe': preserva o arquivo antigo como <nome>.bak-<timestamp> ao lado, substitui e grava o item sob o novo sha1 (a referência asset:<sha12> muda)")
    sp.set_defaults(fn=cmd_download_asset)
