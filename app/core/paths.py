"""Layout de pastas do projeto e de uma campanha (ver AGENTS.md). Nada aqui escreve em raw/."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CAMPAIGNS_ROOT = PROJECT_ROOT / "content"                 # dados locais (gitignored): Campanhas, assets e referencias
ASSETS_ROOT = PROJECT_ROOT / "content" / "assets"         # biblioteca global de elementos (ver assets/manifest.py)


@dataclass(frozen=True)
class Campaign:
    root: Path

    @classmethod
    def find(cls, name: str) -> "Campaign":
        """Aceita caminho absoluto, ou nome/sufixo do caminho (ex.: 'shannon-briggs' ou 'double-coverage/campanhas/shannon-briggs').

        Campanha = pasta com raw/ ou transcricao/ dentro de CAMPAIGNS_ROOT, em qualquer profundidade (o layout
        pode mudar sem quebrar o app). Nome ambíguo é erro, nunca escolha silenciosa.
        """
        direct = Path(name)
        if direct.is_absolute() and direct.is_dir():
            return cls(direct)
        suffix = "/" + name.replace("\\", "/").strip("/").lower()
        hits = [p for p in CAMPAIGNS_ROOT.rglob("*")
                if p.is_dir() and ("/" + p.relative_to(CAMPAIGNS_ROOT).as_posix().lower()).endswith(suffix)
                and ((p / "raw").is_dir() or (p / "transcricao").is_dir())]
        if len(hits) != 1:
            lista = "".join(f"\n  - {h}" for h in hits)
            raise SystemExit(f"campanha '{name}': {len(hits)} resultados em {CAMPAIGNS_ROOT}{lista}")
        return cls(hits[0])

    @property
    def name(self) -> str:
        return self.root.name

    @property
    def raw(self) -> Path:
        return self.root / "raw"            # SOMENTE LEITURA

    @property
    def transcricao(self) -> Path:
        return self.root / "transcricao"

    @property
    def cache_dir(self) -> Path:
        return self.root / ".cache"                     # tudo que é regenerável: stages, align, blocos do whisper

    @property
    def cache(self) -> Path:
        return self.cache_dir / "stages"

    @property
    def runs(self) -> Path:
        return self.root / "runs"

    @property
    def avaliacao(self) -> Path:
        return self.root / "avaliacao"

    @property
    def registro(self) -> Path:
        return self.runs / "registro.jsonl"

    @property
    def rotulos(self) -> Path:
        return self.avaliacao / "rotulos.jsonl"

    def transcript(self, episode: str = "episodio") -> Path:
        return self.transcricao / f"{episode}.json"

    def new_run_dir(self, label: str) -> Path:
        run_id = f"{datetime.now():%Y%m%d-%H%M%S}_{label}"
        d = self.runs / run_id
        d.mkdir(parents=True, exist_ok=False)
        return d
