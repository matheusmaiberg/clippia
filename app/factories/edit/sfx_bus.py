"""Sons do nível avançado: biblioteca sintetizada por DSP do ffmpeg (não é IA) + bus único com todos os eventos (um WAV só, uma entrada no ffmpeg).
Licença: própria; `ia_gerado: false`. Tempos em segundos do vídeo FINAL; cada som entra 0,03 s antes do evento (o ouvido aceita som adiantado, não atrasado)."""
from __future__ import annotations

import json
import subprocess
import wave
from pathlib import Path

import numpy as np

from core.paths import ASSETS_ROOT
from core.settings import PROJECT_ROOT, load as settings
from factories.assets import manifest as assets_manifest

SR = 48000
LEAD_S = 0.03


def _default_synth_cache() -> Path:
    """`.clippia/cache/sons/_synth_cache` na raiz do projeto (regenerável; fora da biblioteca de assets)."""
    s = settings()
    return PROJECT_ROOT / s.paths.interno / s.paths.internas["cache"] / "sons" / "_synth_cache"
LIB = {   # nome -> argumentos lavfi (sem vírgula dentro de expressão aevalsrc)
    "thud": "aevalsrc=0.9*sin(2*PI*(55+140*exp(-t*28))*t)*exp(-t*13):d=0.32:s=48000",
    "pop": "aevalsrc=0.8*sin(2*PI*(420+900*exp(-t*70))*t)*exp(-t*38):d=0.14:s=48000",
    "slot_tick": "aevalsrc=0.5*sin(2*PI*3200*t)*exp(-t*140):d=0.05:s=48000",
    "type_key": "anoisesrc=d=0.04:c=white:seed=7:a=0.5,highpass=f=1500,afade=t=out:st=0.005:d=0.035",
    "tape_rip": "anoisesrc=d=0.18:c=white:seed=1:a=0.6,highpass=f=1800,lowpass=f=9000,afade=t=in:d=0.01,afade=t=out:st=0.06:d=0.12",
    "paper_slide": "anoisesrc=d=0.22:c=pink:seed=2:a=0.5,bandpass=f=2500:w=1800,afade=t=in:d=0.05,afade=t=out:st=0.10:d=0.12",
    "marker": "anoisesrc=d=0.2:c=brown:seed=3:a=0.7,bandpass=f=1200:w=900,tremolo=f=28:d=0.7",
    "flutter": "anoisesrc=d=0.3:c=pink:seed=11:a=0.4,bandpass=f=3000:w=2500,tremolo=f=18:d=0.9,afade=t=out:st=0.15:d=0.15",
    "whoosh_curto": "anoisesrc=d=0.25:c=white:seed=5:a=0.6,bandpass=f=1800:w=1500,afade=t=in:d=0.12,afade=t=out:st=0.12:d=0.13",
    "whoosh_longo": "anoisesrc=d=0.6:c=pink:seed=9:a=0.6,bandpass=f=1200:w=1400,afade=t=in:d=0.3,afade=t=out:st=0.3:d=0.3",
}
DB = {"tape_rip": -14, "pop": -16, "type_key": -22, "marker": -18, "thud": -6, "whoosh_curto": -14, "whoosh_longo": -12, "paper_slide": -16, "slot_tick": -20, "flutter": -18}


def synth_library(dest: Path) -> dict[str, Path]:
    """Gera biblioteca de sons sintetizados no destino especificado (para compatibilidade legada).
    O novo fluxo usa `resolve_sounds_from_manifest()` que usa o manifesto global."""
    dest.mkdir(parents=True, exist_ok=True)
    out = {}
    for name, expr in LIB.items():
        f = dest / f"{name}.wav"
        if not f.exists():
            r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", expr, "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", str(f)],
                               capture_output=True, text=True)
            if r.returncode != 0:
                raise RuntimeError(f"síntese de {name} falhou: {r.stderr[-200:]}")
            (dest / f"{name}.meta.json").write_text(json.dumps({"licenca": "propria", "ia_gerado": False, "fonte": f"ffmpeg lavfi: {expr}"}, indent=1), encoding="utf-8")
        out[name] = f
    return out


def resolve_sounds_from_manifest(sound_ids: list[str], *, cache_dir: Path | None = None) -> tuple[dict[str, Path], list[dict]]:
    """Resolve sons do manifesto global (content/assets/manifesto.json).
    - Sons sintetizados: fonte começa com "synth:" -> sintetiza on-demand em cache local (fora da biblioteca)
    - Outros sons: usa o arquivo do manifesto
    `sound_ids` aceita id completo (`synth:nome`, `asset:sha1`) ou nome legado sem prefixo.
    Retorna (dict {nome_som: Path}, findings_list).
    Findings: se som não encontrado -> {"nivel": "AVISO", "codigo": "fx_som_desconhecido", "msg": ..., "valor": <id completo>}.
    A identidade é o id completo: `synth:zz` e `asset:zz` são sons distintos, mesmo com o mesmo sufixo."""
    out = {}
    findings: list[dict] = []
    itens = assets_manifest.load(ASSETS_ROOT)

    # Cache local para sons sintetizados (evita re-síntese). Nunca dentro de ASSETS_ROOT: o diretório só nasce no ramo que sintetiza.
    synth_cache = cache_dir or _default_synth_cache()

    for sound_id in sound_ids:
        name = sound_id.split(":", 1)[1] if ":" in sound_id else sound_id
        # Procurar no manifesto
        found = None
        for item in itens.values():
            if item.get("tipo") == "sons" and (item.get("nome") == f"{name}.wav" or item.get("fonte", "").endswith(f":{name}") or item.get("fonte") == f"synth:{name}"):
                found = item
                break
        
        if found:
            # Verificar se arquivo existe no caminho do manifesto
            rel_path = found.get("path", "")
            if rel_path:
                abs_path = ASSETS_ROOT / rel_path
                if abs_path.exists():
                    out[name] = abs_path
                    continue
            
            # Se é som sintetizado (fonte synth:), sintetizar no cache
            if found.get("fonte", "").startswith("synth:"):
                synth_name = found["fonte"].split(":", 1)[1]
                if synth_name in LIB:
                    f = synth_cache / f"{synth_name}.wav"
                    if not f.exists():
                        synth_cache.mkdir(parents=True, exist_ok=True)
                        expr = LIB[synth_name]
                        r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", expr, "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", str(f)],
                                           capture_output=True, text=True)
                        if r.returncode != 0:
                            findings.append({
                                "nivel": "AVISO", "codigo": "fx_som_desconhecido",
                                "msg": f"falha ao sintetizar som '{sound_id}': {r.stderr[-200:]}",
                                "campo": "sound", "valor": sound_id,
                            })
                            continue
                    out[name] = f
                    continue
        
        # Fallback: se não encontrado no manifesto, tentar sintetizar se for som conhecido
        if name in LIB:
            f = synth_cache / f"{name}.wav"
            if not f.exists():
                synth_cache.mkdir(parents=True, exist_ok=True)
                expr = LIB[name]
                r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", expr, "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", str(f)],
                                   capture_output=True, text=True)
                if r.returncode != 0:
                    findings.append({
                        "nivel": "AVISO", "codigo": "fx_som_desconhecido",
                        "msg": f"falha ao sintetizar som '{sound_id}': {r.stderr[-200:]}",
                        "campo": "sound", "valor": sound_id,
                    })
                    continue
            out[name] = f
        else:
            findings.append({
                "nivel": "AVISO", "codigo": "fx_som_desconhecido",
                "msg": f"som '{sound_id}' não encontrado no manifesto nem na biblioteca sintetizada",
                "campo": "sound", "valor": sound_id,
            })
    
    return out, findings


def _read(f: Path) -> np.ndarray:
    with wave.open(str(f)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0


def build_bus(events: list[dict], dur_final: float, lib: dict[str, Path], out: Path, peak_db: float = -12.0) -> dict:
    n = int((dur_final + 0.5) * SR)
    bus = np.zeros(n, dtype=np.float32)
    for e in events:
        if e["som"] not in lib:
            continue
        x = _read(lib[e["som"]]) * (10 ** ((DB.get(e["som"], -16) + e.get("ganho_db", 0)) / 20))
        i = max(int((e["t"] - LEAD_S) * SR), 0)
        m = min(len(x), n - i)
        if m > 0:
            bus[i:i + m] += x[:m]
    peak = float(np.max(np.abs(bus))) or 1.0
    bus *= (10 ** (peak_db / 20)) / peak if peak > 10 ** (peak_db / 20) else 1.0
    out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(bus, -1, 1) * 32767).astype(np.int16).tobytes())
    return {"file": str(out), "eventos": len(events), "peak_dbfs": round(20 * float(np.log10(float(np.max(np.abs(bus))) or 1e-9)), 1)}
