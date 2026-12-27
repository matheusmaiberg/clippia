"""Comando `transcribe`: wav -> blocos retomáveis -> episodio.json/.srt/.txt.

Saída ÚNICA: <campanha>/transcricao/ (nome vem de settings/paths.yaml). O WAV é
uma ENTRADA opcional: `transcribe WAV` usa esse arquivo; sem WAV, usa
transcricao/audio/<episode>.wav. Nenhuma flag escolhe diretório de saída.
`--limit SEG` (teste curto) NUNCA sobrescreve o episodio.*: a saída vai para `teste_limit<SEG>.*` e os blocos para uma pasta própria.
"""
from __future__ import annotations

from pathlib import Path


def _validar_nome(valor: str, flag: str) -> str:
    """--episode/--name/--tag são NOMES: barram separadores de pasta e '..'."""
    v = str(valor or "").strip()
    if not v or v in (".", "..") or ".." in Path(v).parts or Path(v).name != v or "\\" in v or "/" in v:
        raise SystemExit(f"{flag} {valor!r} inválido: use só o nome (sem separadores de pasta e sem '..')")
    return v


def _hook_contexto_pos_transcribe(a, *, reason: str = "pos-transcricao") -> None:
    """Gera contexto-<ep>.md (best-effort). Nunca levanta: falha s? avisa."""
    try:
        from core.paths import Campaign
        from factories.context.context import run_best_effort
        c = Campaign.find(a.campaign)
        ep = getattr(a, "episode", "episodio")
        run_best_effort(c, ep, reason=reason, log=print)
    except SystemExit as e:
        print(f"[context] aviso: hook {reason} ignorado: {e}")
    except Exception as e:
        print(f"[context] aviso: hook {reason} ignorado: {type(e).__name__}: {e}")


def resolve_paths(a) -> tuple[Path, Path, Path | None, str]:
    """Argumentos -> (wav, pasta de saída, pasta de blocos ou None, nome-base). Puro: não toca em disco."""
    from core.paths import Campaign
    c = Campaign.find(a.campaign)
    ep = _validar_nome(c.episode_id(getattr(a, "episode", "")), "--episode")
    name = _validar_nome(a.name, "--name") if a.name else ep
    if a.tag:
        _validar_nome(a.tag, "--tag")
    out = c.transcricao                              # único destino: settings/paths.yaml
    if a.wav:
        wav, bdir = Path(a.wav), None                 # WAV é só ENTRADA; blocos ficam em transcricao/blocks/
    else:
        wav, bdir = c.transcricao / "audio" / f"{ep}.wav", c.cache_dir / "whisper_blocks" / ep
    if a.limit:
        base = bdir or out / "blocks"
        bdir = base.with_name(f"{base.name}_limit{a.limit:g}")
        if not a.name:
            name = f"teste_limit{a.limit:g}"
    return wav, out, bdir, name


def _resolver_defaults_engines(a) -> None:
    """Precedência dos defaults de engine: flag explícita > settings/engines.yaml > default atual.

    O argparse usa sentinela None para --model/--threads/--block: sem sentinela,
    "igual ao default" seria indistinguível de "não informado" e a flag nunca
    venceria o settings.
    """
    from core.settings import load as _load_settings
    eng = _load_settings().engines
    if getattr(a, "model", None) is None:
        a.model = eng.whisper_model
    if getattr(a, "threads", None) is None:
        a.threads = eng.whisper_threads
    if getattr(a, "block", None) is None:
        a.block = eng.whisper_block_s


def _extrair_wav_do_episodio(a, wav: Path) -> bool:
    """Wav ausente: extrai o áudio da fonte declarada (fontes.yaml) via ffmpeg.

    EP novo automático: o wav era passo manual informal; sem isto o item 1
    (transcrição automática de todo EP novo) morre no primeiro EP fresco.
    Não achou fonte ou o ffmpeg falhou -> False e o chamador mantém o erro
    nomeado original (nunca escolhe vídeo por conta própria).
    """
    import subprocess

    from core import sources
    from core.paths import Campaign
    try:
        c = Campaign.find(a.campaign)
        fonte = sources.escolher(c, c.episode_id(getattr(a, "episode", "")))
    except (Exception, SystemExit):
        return False
    if fonte is None or not Path(fonte.arquivo).is_file():
        return False
    wav.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(fonte.arquivo),
                        "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)],
                       capture_output=True, text=True)
    if r.returncode or not wav.is_file():
        print(f"[transcribe] ffmpeg não extraiu o wav de {fonte.arquivo}: {(r.stderr or '').strip()[:200]}")
        return False
    print(f"[transcribe] wav extraído da fonte declarada: {wav}")
    return True


def cmd_transcribe(a) -> None:
    from . import transcribe as T
    _resolver_defaults_engines(a)
    wav, out, bdir, name = resolve_paths(a)
    if getattr(a, "apply", False) and not getattr(a, "repair_gaps", False):
        raise SystemExit("--apply só existe com --repair-gaps")
    if getattr(a, "repair_gaps", False):
        if a.limit or a.tag:
            raise SystemExit("--repair-gaps não combina com --limit/--tag")
        if not wav.exists():
            raise SystemExit(f"wav não encontrado: {wav}")
        from . import repair
        from core.paths import Campaign
        r = repair.run(Campaign.find(a.campaign), wav, out, name, model=a.model, threads=a.threads,
                       hotwords=a.hotwords, apply=bool(a.apply))
        if not r["windows"]:
            print(f"nada a reparar: {r['mensagem']}")
            return r
        for w in r["per_window"]:
            print(f"\n[{w['start']:.1f}–{w['end']:.1f} s | {w['dur']:.1f} s]")
            print(f"  antes  ({w['old_words']:4d} palavras): {w['old_text'][:300] or '(sem texto)'}")
            print(f"  depois ({w['new_words']:4d} palavras): {w['new_text'][:600] or '(sem texto)'}")
        b, d = r["antes"], r["depois"]
        print(f"\n{r['windows']} janela(s) | fala perdida {r['fala_perdida_s']:.1f} s | "
              f"recuperado {r['recuperado_s']:.1f} s ({r['recuperado_ratio']:.0%}) com >= 2,3 palavras/s")
        print(f"gate: {b['status']} -> {d['status']} | repetições: {b['repeticoes']} -> {d['repeticoes']} | {r['elapsed_s']:.0f} s")
        print(f"preview: {r['preview']}")
        if not a.apply:
            print(f"nada foi escrito na transcrição. Depois do OK do usuário: repita com --apply "
                  f"(backup em {name}.v1.json).")
        else:
            print(f"APLICADO: backup {r['backup']}; transcrição reescrita. O units será regenerado pelo sha1.")
            _hook_contexto_pos_transcribe(a, reason="pos-repair-gaps")
        return r
    if not wav.exists() and not a.wav:
        _extrair_wav_do_episodio(a, wav)   # EP novo: o wav nasce da fonte declarada (fontes.yaml)
    if not wav.exists():
        raise SystemExit(
            f"wav não encontrado: {wav}\n"
            f"  coloque o áudio em {out / 'audio' / (a.episode + '.wav')} e rode "
            f"`clippia transcribe --campaign {a.campaign} --episode {a.episode}`, "
            "ou passe um WAV de entrada existente"
        )
    from core.hashing import sha1_file
    r = T.run(wav, out, blocks_dir=bdir, name=name, model=a.model, threads=a.threads, batched=a.batched, limit=a.limit,
              hotwords=a.hotwords, block=a.block, tag=a.tag, fp=sha1_file(wav))
    if not a.tag and not a.limit:
        _hook_contexto_pos_transcribe(a, reason="pos-transcricao")
    return {"entrada": str(wav), "saida": str(out), "nome": name,
            "segmentos": r["segments"], "duracao_s": round(r["duration"], 2)}


def register(sub) -> None:
    sp = sub.add_parser("transcribe", help="transcrição faster-whisper em blocos retomáveis")
    sp.add_argument("wav", nargs="?", help="WAV de ENTRADA 16 kHz mono (omita para usar transcricao/audio/<episode>.wav)")
    sp.add_argument("--campaign", default=""); sp.add_argument("--episode", default="episodio")
    sp.add_argument("--name", default="", help="nome-base dos arquivos de saída (padrão: o episódio)")
    sp.add_argument("--model", default=None, help="modelo do Whisper (default: settings/engines.yaml whisper.model, hoje medium.en)")
    sp.add_argument("--threads", type=int, default=None, help="threads do Whisper (default: settings/engines.yaml whisper.threads, hoje 4)")
    sp.add_argument("--batched", action="store_true",
                    help="pipeline batched (~26%% mais rápido no slice de 45s da rodada guillaume: 17s vs 23s de bloco), "
                         "MAS funde segmentos e muda palavras — NÃO é o default; use só em experimento (--tag)")
    sp.add_argument("--limit", type=float, default=0, help="só os N primeiros segundos (teste; não sobrescreve o episodio.*)")
    sp.add_argument("--hotwords", default="", help="nomes do episódio (initial_prompt/hotwords do Whisper)")
    sp.add_argument("--block", type=float, default=None, help="tamanho do bloco em s (default: settings/engines.yaml whisper.block_s, hoje 300)")
    sp.add_argument("--tag", default="", help="experimento: grava só os blocos em blocks_<tag>/, sem merge")
    sp.add_argument("--repair-gaps", action="store_true",
                    help="re-transcreve só as lacunas de fala perdida (sem VAD, beam 5); sem --apply só preview")
    sp.add_argument("--apply", action="store_true",
                    help="com --repair-gaps: grava a transcrição reparada (backup .v1.json) — só depois do OK do usuário")
    sp.set_defaults(fn=cmd_transcribe)
