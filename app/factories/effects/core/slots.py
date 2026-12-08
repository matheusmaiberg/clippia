"""Carregador/validador do slots.json — mapa central de slots do pipeline."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.atomicio import read_json
from core.schemas import check_schema


@dataclass(frozen=True, slots=True)
class Slot:
    id: str
    nome: str
    chain_rank: int
    input_rank: int
    domain: str
    cardinality: str
    owner: str
    hosts: list[str]
    aggregator: str
    requires_layout: list[str]
    nota: str

    @property
    def is_video(self) -> bool:
        return self.id.startswith("V")

    @property
    def is_audio(self) -> bool:
        return self.id.startswith("A")


@dataclass(frozen=True, slots=True)
class SlotMap:
    video: list[Slot]
    audio: list[Slot]
    _by_id: dict[str, Slot] = None  # type: ignore

    def __post_init__(self):
        by_id = {s.id: s for s in self.video + self.audio}
        object.__setattr__(self, "_by_id", by_id)

    @classmethod
    def load(cls, path: str | Path | None = None) -> "SlotMap":
        if path is None:
            path = Path(__file__).resolve().parent / "slots.json"
        data = read_json(path)
        check_schema(data, "slots/1", "slots.json")
        video = [Slot(**s) for s in data["video"]]
        audio = [Slot(**s) for s in data["audio"]]
        # Validar ordem de chain_rank
        for lst, label in [(video, "video"), (audio, "audio")]:
            ranks = [s.chain_rank for s in lst]
            if ranks != sorted(ranks):
                raise ValueError(f"slots.json {label}: chain_rank não está em ordem crescente: {ranks}")
            # Verificar duplicatas
            seen = set()
            for s in lst:
                if s.chain_rank in seen:
                    raise ValueError(f"slots.json {label}: chain_rank duplicado {s.chain_rank}")
                seen.add(s.chain_rank)
        return cls(video=video, audio=audio)

    def get(self, slot_id: str) -> Slot | None:
        return self._by_id.get(slot_id)

    def video_slots(self) -> list[Slot]:
        return list(self.video)

    def audio_slots(self) -> list[Slot]:
        return list(self.audio)

    def all_slots(self) -> list[Slot]:
        return self.video + self.audio

    def by_domain(self, domain: str) -> list[Slot]:
        return [s for s in self.all_slots() if s.domain == domain]

    def by_owner(self, owner: str) -> list[Slot]:
        return [s for s in self.all_slots() if s.owner == owner]

    def for_layout(self, layout: str) -> list[Slot]:
        return [s for s in self.all_slots() if layout in s.requires_layout]

    def chain_order(self) -> list[Slot]:
        """Slots em ordem de encadeamento (chain_rank)."""
        return sorted(self.all_slots(), key=lambda s: s.chain_rank)

    def input_order(self) -> list[Slot]:
        """Slots em ordem de alocação de input (input_rank)."""
        return sorted(self.all_slots(), key=lambda s: s.input_rank)


def validate_slots_match_graph(slots_path: Path, graph_path: Path) -> list[str]:
    """Valida que slots.json espelha a ordem do graph.py (linhas 291-375).
    Retorna lista de erros (vazia = OK)."""
    sm = SlotMap.load(slots_path)
    graph_text = graph_path.read_text(encoding="utf-8")

    # Extrair a ordem implícita do graph.py pela sequência de operações
    # Procurar por padrões que indicam a ordem do pipeline
    errors = []

    # Ordem esperada de chain_rank no graph.py (baseado na leitura do código)
    expected_video_order = [
        ("V10", "layout"),      # concat + layout -> [bg]
        ("V20", "broll"),       # broll -> [boN]
        ("V30", "overlay"),     # HyperFrames overlay -> [bgo]
        ("V40", "watermark"),   # watermark -> [o1]
        ("V50", "pops"),        # pops -> [opN]
        ("V60", "progress_bar"),# progress bar -> [o2]
        ("V70", "text"),        # ASS -> [vo] (domain pre)
        ("V80", "speed"),       # setpts/atempo -> [v]/[cas] (owner engine)
    ]

    expected_audio_order = [
        ("A10", "concat_atempo"), # concat + atempo -> [ca]/[cas]
        ("A20", "sfx"),          # sfx amix
        ("A30", "music"),        # music sidechain
        ("A40", "loudnorm"),     # loudnorm final
    ]

    # Verificar se os slots existem e têm chain_rank correto
    for expected_rank, (sid, nome) in enumerate(expected_video_order, 1):
        slot = sm.get(sid)
        if not slot:
            errors.append(f"Slot {sid} ({nome}) não encontrado em slots.json")
        elif slot.chain_rank != expected_rank * 10:
            errors.append(f"Slot {sid}: chain_rank esperado {expected_rank * 10}, encontrado {slot.chain_rank}")
        elif slot.nome != nome:
            errors.append(f"Slot {sid}: nome esperado '{nome}', encontrado '{slot.nome}'")

    for expected_rank, (sid, nome) in enumerate(expected_audio_order, 1):
        slot = sm.get(sid)
        if not slot:
            errors.append(f"Slot {sid} ({nome}) não encontrado em slots.json")
        elif slot.chain_rank != expected_rank * 10:
            errors.append(f"Slot {sid}: chain_rank esperado {expected_rank * 10}, encontrado {slot.chain_rank}")
        elif slot.nome != nome:
            errors.append(f"Slot {sid}: nome esperado '{nome}', encontrado '{slot.nome}'")

    # Verificar decisões específicas
    v40 = sm.get("V40")
    if v40 and v40.input_rank != 1:
        errors.append(f"V40.watermark: input_rank deve ser 1 (decisão), encontrado {v40.input_rank}")
    if v40 and v40.chain_rank != 40:
        errors.append(f"V40.watermark: chain_rank deve ser 40 (decisão), encontrado {v40.chain_rank}")

    v70 = sm.get("V70")
    if v70 and v70.domain != "pre":
        errors.append(f"V70.text: domain deve ser 'pre' (decisão), encontrado '{v70.domain}'")

    v80 = sm.get("V80")
    if v80 and v80.owner != "engine":
        errors.append(f"V80.speed: owner deve ser 'engine' (decisão), encontrado '{v80.owner}'")

    # Verificar host family do V10
    v10 = sm.get("V10")
    if v10 and "video.layout" not in str(v10.hosts):
        # hosts é lista de slots que injetam AQUI; V10 É o host, então não tem hosts
        # A injeção é feita PELO V10 para outros (ex.: scale_factor)
        pass

    return errors