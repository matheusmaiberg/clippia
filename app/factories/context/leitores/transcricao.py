"""Porta `transcricao`: transcrição, áudio, alinhamento, saúde e caches de units (só leitura)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from core.hashing import sha1_file
from core.paths import Campaign

from .base import Aviso, Leitura, aviso, falha, ler_json, ok

SCHEMAS = ("transcript_health/1",)


@dataclass(frozen=True)
class TranscricaoValor:
    episode: str
    tem_json: bool
    tem_wav: bool
    tem_alinhado: bool
    health: dict | None
    health_status: str
    units_atual_source_sha1: str | None
    units_por_run: tuple[tuple[str, str], ...]

    def source_de(self, units_sha1: str) -> str | None:
        for chave, fonte in self.units_por_run:
            if chave == units_sha1:
                return fonte
        return None


def _health_path(campanha: Campaign, episodio: str) -> Path:
    return campanha.interno / "transcript_health" / f"{episodio}.json"


def _units_por_run(campanha: Campaign) -> tuple[tuple[str, str], ...]:
    """(units_sha1, source_sha1) de cada cache `stages/units/<k16>.json` (só leitura)."""
    raiz = campanha.cache / "units"
    if not raiz.is_dir():
        return ()
    pares: list[tuple[str, str]] = []
    for p in sorted(raiz.glob("*.json")):
        leitura = ler_json(p, ("units/1",))
        if not leitura.ok:
            continue
        dados = leitura.valor or {}
        stage = dados.get("_stage") or {}
        chave = str(stage.get("key") or p.stem)
        fonte = str(dados.get("source_sha1") or "")
        if fonte:
            pares.append((chave, fonte))
    return tuple(pares)


def ler(campanha: Campaign, episodio: str) -> Leitura[TranscricaoValor]:
    t = campanha.transcricao
    p_json = t / f"{episodio}.json"
    p_wav = t / "audio" / f"{episodio}.wav"
    p_wav_raiz = t / f"{episodio}.wav"
    p_alinhado = t / f"{episodio}.aligned.json"

    atual: str | None = None
    avisos: list[Aviso] = []
    if p_json.is_file():
        try:
            atual = sha1_file(p_json)
        except OSError as e:
            avisos.append(aviso("json_ilegivel", p_json, str(e)))

    p_health = _health_path(campanha, episodio)
    health_leitura = ler_json(p_health, SCHEMAS)
    if p_health.is_file() and not health_leitura.ok and any(a.codigo == "formato_desconhecido" for a in health_leitura.avisos):
        return Leitura(False, None, health_leitura.schemas_vistos, health_leitura.avisos)
    health = health_leitura.valor if health_leitura.ok else None
    if p_health.exists() and not health_leitura.ok:
        avisos.extend(health_leitura.avisos)
    status = str((health or {}).get("status") or "")

    valor = TranscricaoValor(
        episode=episodio,
        tem_json=p_json.is_file(),
        tem_wav=p_wav.is_file() or p_wav_raiz.is_file(),
        tem_alinhado=p_alinhado.is_file(),
        health=health,
        health_status=status,
        units_atual_source_sha1=atual,
        units_por_run=_units_por_run(campanha),
    )
    if not p_json.is_file():
        return falha("ausente", p_json, "transcrição não existe", health_leitura.schemas_vistos)
    return ok(valor, health_leitura.schemas_vistos, avisos)
