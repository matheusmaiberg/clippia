"""Comando `transcribe`: wav -> blocos retomáveis -> episodio.json/.srt/.txt.

Dois modos:
  campanha:  transcribe --campaign shannon-briggs [--episode episodio]   (wav em transcricao/audio/, saída em transcricao/, blocos em .cache/whisper_blocks/)
  explícito: transcribe WAV SAIDA_DIR                                    (blocos em SAIDA_DIR/blocks[_tag]/)
`--limit SEG` (teste curto) NUNCA sobrescreve o episodio.*: a saída vai para `teste_limit<SEG>.*` e os blocos para uma pasta própria.
"""
from __future__ import annotations

from pathlib import Path


def resolve_paths(a) -> tuple[Path, Path, Path | None, str]:
    """Argumentos -> (wav, pasta de saída, pasta de blocos ou None, nome-base). Puro: não toca em disco."""
    from core.paths import Campaign
    name = a.name or a.episode
    if a.wav:
        if not a.out:
            raise SystemExit("modo explícito: informe WAV e SAIDA_DIR")
        wav, out, bdir = Path(a.wav), Path(a.out), None
    else:
        c = Campaign.find(a.campaign)
        wav, out, bdir = c.transcricao / "audio" / f"{a.episode}.wav", c.transcricao, c.cache_dir / "whisper_blocks" / a.episode
    if a.limit:
        base = bdir or out / "blocks"
        bdir = base.with_name(f"{base.name}_limit{a.limit:g}")
        if not a.name:
            name = f"teste_limit{a.limit:g}"
    return wav, out, bdir, name


def cmd_transcribe(a) -> None:
    from . import transcribe as T
    wav, out, bdir, name = resolve_paths(a)
    if not wav.exists():
        raise SystemExit(f"wav não encontrado: {wav}")
    from core.hashing import sha1_file
    r = T.run(wav, out, blocks_dir=bdir, name=name, model=a.model, threads=a.threads, batched=a.batched, limit=a.limit,
              hotwords=a.hotwords, block=a.block, tag=a.tag, fp=sha1_file(wav) if wav.exists() else "")
    return {"entrada": str(wav), "saida": str(out), "nome": name,
            "segmentos": r["segments"], "duracao_s": round(r["duration"], 2)}


def register(sub) -> None:
    sp = sub.add_parser("transcribe", help="transcrição faster-whisper em blocos retomáveis")
    sp.add_argument("wav", nargs="?", help="wav 16 kHz mono (omita para usar --campaign/--episode)")
    sp.add_argument("out", nargs="?", help="pasta de saída (modo explícito)")
    sp.add_argument("--campaign", default="shannon-briggs"); sp.add_argument("--episode", default="episodio")
    sp.add_argument("--name", default="", help="nome-base dos arquivos de saída (padrão: o episódio)")
    sp.add_argument("--model", default="medium.en"); sp.add_argument("--threads", type=int, default=4)
    sp.add_argument("--batched", action="store_true")
    sp.add_argument("--limit", type=float, default=0, help="só os N primeiros segundos (teste; não sobrescreve o episodio.*)")
    sp.add_argument("--hotwords", default="", help="nomes do episódio (initial_prompt/hotwords do Whisper)")
    sp.add_argument("--block", type=float, default=300, help="tamanho do bloco em s")
    sp.add_argument("--tag", default="", help="experimento: grava só os blocos em blocks_<tag>/, sem merge")
    sp.set_defaults(fn=cmd_transcribe)
