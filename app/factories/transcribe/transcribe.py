"""Transcrição em blocos retomáveis com faster-whisper (fase F0 do pipeline).

Grava <blocks_dir>/blk_XXXX.json (atômico, um por bloco de ~5 min; bloco pronto é pulado ao retomar) e, no fim, o merge
<out>/<nome>.json (fonte da verdade: palavras com tempo), .srt e .txt.

O wav é carregado em numpy e o ARRAY vai ao faster-whisper: o decode via PyAV está quebrado nesta máquina
(`TypeError: open() got an unexpected keyword argument 'metadata_errors'`). Funções puras (blocos, merge, SRT) não
importam faster-whisper: os testes rodam sem baixar modelo.
"""
from __future__ import annotations

import json
import os
import time
import wave
from pathlib import Path

from core.atomicio import write_text

SR = 16000


# ---------------------------------------------------------------- funções puras
def load_wav(path: Path, limit: float = 0.0):
    """wav 16 kHz mono PCM16 -> float32 em [-1, 1]; `limit` (s) corta o início (teste curto)."""
    import numpy as np
    with wave.open(str(path)) as w:
        if w.getframerate() != SR or w.getnchannels() != 1:
            raise SystemExit(f"{path}: precisa ser wav {SR} Hz mono (veio {w.getframerate()} Hz, {w.getnchannels()} canal(is))")
        audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    return audio[: int(limit * SR)] if limit else audio


def quiet_point(audio, target: float, total: float, sr: int = SR) -> float:
    """Ponto de menor energia (janelas de 0,5 s, passo 0,25 s) em +-20 s de `target`: onde o bloco é cortado sem partir palavra."""
    lo, hi = int(max(0, target - 20) * sr), int(min(total, target + 20) * sr)
    win = sr // 2
    best, bi = 9.0, lo
    for i in range(lo, max(lo + 1, hi - win), win // 2):
        e = float(abs(audio[i:i + win]).mean())
        if e < best:
            best, bi = e, i
    return bi / sr


def block_cuts(audio, block: float = 300.0, sr: int = SR) -> list[float]:
    """Pontos de corte [0, c1, ..., total]. O último bloco absorve a sobra (até 1,15x o tamanho do bloco)."""
    total = len(audio) / sr
    cuts = [0.0]
    while cuts[-1] + block * 1.15 < total:
        cuts.append(quiet_point(audio, cuts[-1] + block, total, sr))
    cuts.append(total)
    return cuts


def srt_ts(t: float) -> str:
    h, r = divmod(t, 3600)
    m, s = divmod(r, 60)
    return f"{int(h):02}:{int(m):02}:{s:06.3f}".replace(".", ",")


def seg_to_dict(sg, offset: float) -> dict:
    """Segmento do faster-whisper (tempo relativo ao bloco) -> dict com tempo absoluto (mesmo formato do episodio.json)."""
    return {"start": round(sg.start + offset, 3), "end": round(sg.end + offset, 3), "text": sg.text.strip(),
            "words": [{"w": x.word, "s": round(x.start + offset, 3), "e": round(x.end + offset, 3), "p": round(x.probability, 3)}
                      for x in (sg.words or [])]}


def render_srt(segs: list[dict]) -> str:
    return "".join(f"{sg['id'] + 1}\n{srt_ts(sg['start'])} --> {srt_ts(sg['end'])}\n{sg['text']}\n\n" for sg in segs)


def render_txt(segs: list[dict]) -> str:
    return "".join(f"[{sg['id']}|{sg['start']:.1f}] {sg['text']}\n" for sg in segs)


def merge_blocks(blocks_dir: Path) -> list[dict]:
    """Junta blk_*.json em ordem e numera os segmentos (id = posição, o que as unidades e o alinhamento consomem)."""
    segs: list[dict] = []
    for fn in sorted(os.listdir(blocks_dir)):
        if fn.startswith("blk_") and fn.endswith(".json"):
            segs += json.loads((Path(blocks_dir) / fn).read_text(encoding="utf-8"))["segments"]
    for i, sg in enumerate(segs):
        sg["id"] = i
    return segs


def write_atomic(path: Path, text: str) -> None:
    write_text(path, text)


def write_outputs(out: Path, name: str, segs: list[dict], duration: float) -> None:
    """<name>.json (Whisper, fonte da verdade) + .srt + .txt, cada um por escrita atômica."""
    write_atomic(Path(out) / f"{name}.json", json.dumps({"duration": duration, "segments": segs}, ensure_ascii=False))
    write_atomic(Path(out) / f"{name}.srt", render_srt(segs))
    write_atomic(Path(out) / f"{name}.txt", render_txt(segs))


# ---------------------------------------------------------------- execução
def _mem() -> str:
    """Memória residente do processo (psutil, se existir); '' se não der."""
    try:
        import psutil
        return f" | RAM {psutil.Process().memory_info().rss / 1e6:.0f} MB"
    except Exception:
        return ""


def _progress(out: Path, name: str, total: float, done: float, t0: float, bi: int, nblocks: int, words: int, threads: int, cpu0: float) -> None:
    """progress.json (escrita atômica): o que um monitor precisa ler sem varrer o log."""
    el = max(time.time() - t0, 1e-6)
    rate = max(done, 1e-6) / el
    write_atomic(Path(out) / f"{name}.progress.json", json.dumps({
        "atualizado": time.strftime("%Y-%m-%d %H:%M:%S"), "pct": round(done / total * 100, 1), "audio_feito_s": round(done, 1), "audio_total_s": round(total, 1),
        "bloco": bi, "blocos": nblocks, "decorrido_s": round(el), "x_tempo_real": round(rate, 2), "eta_s": round((total - done) / rate),
        "termina_por_volta": time.strftime("%H:%M", time.localtime(time.time() + (total - done) / rate)), "palavras": words, "cpu_threads": threads,
        "nucleos_em_media": round((time.process_time() - cpu0) / el, 1)}, ensure_ascii=False))


def run(wav: Path, out: Path, *, blocks_dir: Path | None = None, name: str = "episodio", model: str = "medium.en", threads: int = 4,
        batched: bool = False, limit: float = 0.0, hotwords: str = "", block: float = 300.0, tag: str = "",
        beam_size: int = 1, language: str = "en", vad: bool = True, fp: str = "") -> dict:
    """Transcreve `wav` em blocos. `tag` grava só os blocos (experimento: sem merge). Devolve um resumo."""
    audio = load_wav(wav, limit)
    total = len(audio) / SR
    cuts = block_cuts(audio, block)
    bdir = Path(blocks_dir) if blocks_dir else Path(out) / ("blocks" + ("_" + tag if tag else ""))
    if fp:
        bdir = bdir.with_name(bdir.name + "_" + fp[:16])
    bdir.mkdir(parents=True, exist_ok=True)

    from faster_whisper import BatchedInferencePipeline, WhisperModel
    wm = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=threads)
    pipe = BatchedInferencePipeline(wm) if batched else None
    kw = dict(language=language, beam_size=beam_size, word_timestamps=True, vad_filter=vad, initial_prompt=hotwords or None)
    if hotwords and not batched:
        kw["hotwords"] = hotwords
    if batched:
        kw["batch_size"] = 8

    t0 = time.time()
    done_audio = 0.0
    nblocks = len(cuts) - 1
    cpu0 = time.process_time()
    print(f"== INÍCIO {time.strftime('%Y-%m-%d %H:%M:%S')} | áudio {total:.0f}s ({total / 60:.1f} min) em {nblocks} blocos de ~{block:.0f}s | modelo={model} int8 "
          f"| cpu_threads={threads} (máquina: {os.cpu_count()} lógicos) | beam={beam_size} | vad={vad} | batched={batched} | hotwords={hotwords or '-'}", flush=True)
    words_total, last_prog = 0, 0.0
    for bi in range(nblocks):
        s, e = cuts[bi], cuts[bi + 1]
        fp = bdir / f"blk_{bi:04d}.json"
        if fp.exists():
            print(f"[bloco {bi + 1}/{nblocks}] pronto, pulando", flush=True)
            done_audio += e - s
            continue
        tb, cb = time.time(), time.process_time()
        print(f"-- bloco {bi + 1}/{nblocks} ({s:.0f}-{e:.0f}s do áudio) começou às {time.strftime('%H:%M:%S')}", flush=True)
        segs, _ = (pipe or wm).transcribe(audio[int(s * SR): int(e * SR)], **kw)
        res, blk_words = [], 0
        for sg in segs:
            res.append(seg_to_dict(sg, s))
            blk_words += len(sg.text.split())
            print(f"[{sg.start + s:8.1f}] {sg.text.strip()}", flush=True)
            if time.time() - last_prog > 20:                              # progress.json também DENTRO do bloco (monitor em tempo real)
                _progress(out, name, total, done_audio + max(sg.end, 0.0), t0, bi, nblocks, words_total + blk_words, threads, cpu0)
                last_prog = time.time()
        write_atomic(fp, json.dumps({"block": bi, "start": s, "end": e, "segments": res}, ensure_ascii=False))
        done_audio += e - s
        words_total += blk_words
        el = max(time.time() - t0, 1e-6)
        wall_b, cpu_b = max(time.time() - tb, 1e-6), time.process_time() - cb
        rate = done_audio / el
        eta = (total - done_audio) / max(rate, 1e-6)
        print(f"== {done_audio / total * 100:5.1f}% | bloco {bi + 1}/{nblocks}: {wall_b:.0f}s ({(e - s) / wall_b:.2f}x), {blk_words} palavras, "
              f"{cpu_b / wall_b:.1f} núcleos em média | total {el:.0f}s decorridos | {rate:.2f}x tempo real | ETA {eta:.0f}s (~{time.strftime('%H:%M', time.localtime(time.time() + eta))}) "
              f"| {words_total} palavras ({words_total / max(done_audio / 60, 1e-6):.0f}/min){_mem()}", flush=True)
        _progress(out, name, total, done_audio, t0, bi + 1, nblocks, words_total, threads, cpu0)
        last_prog = time.time()

    n = 0
    if not tag:
        segs = merge_blocks(bdir)
        write_outputs(Path(out), name, segs, total)
        n = len(segs)
        print("MERGE OK", n, "segmentos", flush=True)
    print(f"TOTAL {time.time() - t0:.0f}s para {total:.0f}s de áudio", flush=True)
    return {"segments": n, "duration": total, "blocks": len(cuts) - 1, "blocks_dir": str(bdir)}


def transcribe_audio_words(wav: Path, model: str = "medium.en", threads: int = 4, beam_size: int = 5) -> dict:
    """Uma passada em áudio curto (trecho de B-roll) com palavras POR SEGMENTO no formato do
    episodio.json (`seg_to_dict`, com `p`). Devolve {language, model, segments:[{start,end,text,
    words:[{w,s,e,p}]}]} com tempos relativos ao início do wav. Quem chama extrai o wav 16 kHz mono
    do vídeo (download de asset); o Whisper é o mesmo de `run`/`transcribe_words` (load_wav antes do
    modelo: wav inválido falha sem baixar modelo)."""
    from faster_whisper import WhisperModel
    audio = load_wav(wav)
    m = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=threads)
    segs, info = m.transcribe(audio, beam_size=beam_size, word_timestamps=True)
    return {"language": info.language, "model": model,
            "segments": [seg_to_dict(sg, 0.0) for sg in segs]}


def transcribe_words(wav: Path, model: str = "small", beam_size: int = 5, threads: int = 8) -> dict:
    """Transcrição simples de um áudio curto (referências de estilo): uma passada, sem blocos nem VAD, com palavras.
    Devolve {language, model, segments:[{s,e,text}], words:[{w,s,e}]} (usado por reference.py)."""
    from faster_whisper import WhisperModel
    audio = load_wav(wav)
    m = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=threads)
    segs, info = m.transcribe(audio, beam_size=beam_size, word_timestamps=True)
    words, lines = [], []
    for s in segs:
        lines.append({"s": round(s.start, 2), "e": round(s.end, 2), "text": s.text.strip()})
        words += [{"w": x.word.strip(), "s": round(x.start, 2), "e": round(x.end, 2)} for x in (s.words or [])]
    return {"language": info.language, "model": model, "segments": lines, "words": words}
