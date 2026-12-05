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


def resolve_paths(a) -> tuple[Path, Path, Path | None, str]:
    """Argumentos -> (wav, pasta de saída, pasta de blocos ou None, nome-base). Puro: não toca em disco."""
    from core.paths import Campaign
    c = Campaign.find(a.campaign)
    ep = _validar_nome(a.episode, "--episode")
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


def cmd_transcribe(a) -> None:
    from . import transcribe as T
    wav, out, bdir, name = resolve_paths(a)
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
    return {"entrada": str(wav), "saida": str(out), "nome": name,
            "segmentos": r["segments"], "duracao_s": round(r["duration"], 2)}


def register(sub) -> None:
    sp = sub.add_parser("transcribe", help="transcrição faster-whisper em blocos retomáveis")
    sp.add_argument("wav", nargs="?", help="WAV de ENTRADA 16 kHz mono (omita para usar transcricao/audio/<episode>.wav)")
    sp.add_argument("--campaign", default=""); sp.add_argument("--episode", default="episodio")
    sp.add_argument("--name", default="", help="nome-base dos arquivos de saída (padrão: o episódio)")
    sp.add_argument("--model", default="medium.en"); sp.add_argument("--threads", type=int, default=4)
    sp.add_argument("--batched", action="store_true")
    sp.add_argument("--limit", type=float, default=0, help="só os N primeiros segundos (teste; não sobrescreve o episodio.*)")
    sp.add_argument("--hotwords", default="", help="nomes do episódio (initial_prompt/hotwords do Whisper)")
    sp.add_argument("--block", type=float, default=300, help="tamanho do bloco em s")
    sp.add_argument("--tag", default="", help="experimento: grava só os blocos em blocks_<tag>/, sem merge")
    sp.set_defaults(fn=cmd_transcribe)
