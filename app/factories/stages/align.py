"""Alinhamento forçado das palavras (wav2vec2 + CTC, torchaudio): refina o tempo de cada palavra do Whisper para ~20 ms.

Por quê: o Whisper cola as palavras (82% das fronteiras com intervalo zero) e erra ±50–100 ms; cortar no tempo dele deixava a emenda em
cima de fala. Aqui cada segmento do Whisper é realinhado contra o áudio com o texto que o próprio Whisper transcreveu.
Saída: transcricao/<ep>.aligned.json = MESMA estrutura e MESMA ordem de palavras do <ep>.json (os índices w0/w1 das unidades continuam
valendo), com `s`/`e` refinados e `ws`/`we` guardando o tempo original. O <ep>.json NÃO muda (os IDs das unidades dependem dele).
Retomável: um bloco por segmento em transcricao/align_blocks/. Roda em CPU (modelo base de 95 M de parâmetros).
"""
from __future__ import annotations

import json
import re
import time
import wave
from pathlib import Path

import numpy as np

SR = 16000
FRAME = 0.02            # o wav2vec2 emite 1 quadro a cada 20 ms
PAD = 0.3               # folga de áudio antes/depois do segmento


def say_number(n: int) -> str:
    ones = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
    tens = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
    if n < 20:
        return ones[n]
    if n < 100:
        return tens[n // 10] + ("" if n % 10 == 0 else " " + ones[n % 10])
    if n < 1000:
        return ones[n // 100] + " hundred" + ("" if n % 100 == 0 else " " + say_number(n % 100))
    if n < 10000:
        if 1100 <= n <= 1999 and n % 100 != 0:
            return say_number(n // 100) + " " + say_number(n % 100)          # 1996 -> nineteen ninety six
        return ones[n // 1000] + " thousand" + ("" if n % 1000 == 0 else " " + say_number(n % 1000))
    return str(n)


def spoken(word: str) -> str:
    """Texto que a pessoa fala, só letras e apóstrofo, maiúsculas; números viram palavras. '' se não houver nada alinhável."""
    w = word.strip()
    w = re.sub(r"(\d+)", lambda m: " " + say_number(int(m.group(1))) + " ", w.replace(",", "")) if re.search(r"\d", w) else w
    w = re.sub(r"[^A-Za-z' ]", "", w).upper().strip("'").strip()
    return " ".join(w.split())


def load_wav(path: Path) -> np.ndarray:
    with wave.open(str(path)) as w:
        if w.getframerate() != SR or w.getnchannels() != 1:
            raise ValueError("esperado wav 16 kHz mono")
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0


class Aligner:
    def __init__(self):
        import torch
        from torchaudio.pipelines import WAV2VEC2_ASR_BASE_960H as B
        self.torch = torch
        self.model = B.get_model().eval()
        self.dict = {c: i for i, c in enumerate(B.get_labels())}
        torch.set_num_threads(4)

    def align_segment(self, audio: np.ndarray, t0: float, words: list[dict]) -> list[dict | None]:
        """words = palavras do segmento do Whisper; -> lista paralela [{s, e} | None] em segundos absolutos."""
        import torchaudio.functional as F
        torch = self.torch
        toks, owner = [], []                           # tokens-alvo e a qual palavra cada um pertence (-1 = separador)
        sp = [spoken(w["w"]) for w in words]
        first = True
        for k, text in enumerate(sp):
            if not text:
                continue
            if not first:
                toks.append(self.dict["|"]); owner.append(-1)
            first = False
            for ch in text.replace(" ", "|"):
                if ch in self.dict:
                    toks.append(self.dict[ch]); owner.append(k if ch != "|" else -1)
        if not toks:
            return [None] * len(words)
        with torch.inference_mode():
            emission, _ = self.model(torch.from_numpy(audio)[None])
            emission = torch.log_softmax(emission, dim=-1)
        T = emission.shape[1]
        if T < len(toks):
            return [None] * len(words)
        targets = torch.tensor([toks], dtype=torch.int32)
        ali, scores = F.forced_align(emission, targets, blank=0)
        spans = F.merge_tokens(ali[0], scores[0].exp())
        if len(spans) != len(toks):
            return [None] * len(words)
        ratio = (len(audio) / SR) / T
        out: list[dict | None] = [None] * len(words)
        for span, k in zip(spans, owner):
            if k < 0:
                continue
            s, e = t0 + span.start * ratio, t0 + span.end * ratio
            cur = out[k]
            out[k] = {"s": s, "e": e} if cur is None else {"s": min(cur["s"], s), "e": max(cur["e"], e)}
        return out


def run(wav: Path, src_json: Path, out_json: Path, blocks: Path, limit_segments: int = 0, log=print) -> dict:
    """Alinha todos os segmentos (retomável) e grava <ep>.aligned.json. Devolve estatísticas."""
    doc = json.loads(src_json.read_text(encoding="utf-8-sig"))
    audio = load_wav(wav)
    blocks.mkdir(parents=True, exist_ok=True)
    al = Aligner()
    t_start = time.time()
    segs = doc["segments"][: limit_segments or None]
    n_words = n_ok = 0
    for si, sg in enumerate(segs):
        fp = blocks / f"seg_{si:04d}.json"
        if fp.exists():
            res = json.loads(fp.read_text(encoding="utf-8"))
        else:
            a0, a1 = max(sg["start"] - PAD, 0.0), min(sg["end"] + PAD, len(audio) / SR)
            res = al.align_segment(audio[int(a0 * SR): int(a1 * SR)], a0, sg["words"])
            tmp = fp.with_name(fp.name + ".tmp")
            tmp.write_text(json.dumps(res), encoding="utf-8")
            tmp.replace(fp)
        for w, r in zip(sg["words"], res):
            n_words += 1
            w["ws"], w["we"] = w["s"], w["e"]
            if r and abs(r["s"] - w["ws"]) <= 1.0 and r["e"] >= r["s"]:             # alinhamento absurdo (>1 s de diferença) = falhou: fica o do Whisper
                w["s"], w["e"] = round(r["s"], 3), round(r["e"], 3)
                n_ok += 1
        if si % 5 == 0 or si == len(segs) - 1:
            el = time.time() - t_start
            log(f"[{si + 1}/{len(segs)}] {el:5.0f}s | ETA {el / (si + 1) * (len(segs) - si - 1):5.0f}s")
    # palavras sem alinhamento (números soltos, símbolos): mantêm o tempo do Whisper, mas nunca invadem a vizinha
    flat = [w for sg in segs for w in sg["words"]]
    for a, b in zip(flat, flat[1:]):
        if a["e"] > b["s"] + 1e-6 and a["e"] - b["s"] < 0.5:
            a["e"] = b["s"]
    doc["segments"] = segs
    doc["aligned"] = {"model": "WAV2VEC2_ASR_BASE_960H", "palavras": n_words, "alinhadas": n_ok}
    tmp = out_json.with_name(out_json.name + ".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    tmp.replace(out_json)
    return {"palavras": n_words, "alinhadas": n_ok, "wall_s": round(time.time() - t_start)}
