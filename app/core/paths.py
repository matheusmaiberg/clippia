"""Layout de pastas da campanha. Fonte única: ``settings/*.yaml``.

Nada aqui aceita caminho livre da linha de comando: ``--campaign`` é um
apelido (ou sufixo) resolvido dentro das raízes configuradas. Nada aqui
escreve em ``raw/``/``bruto/``.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from core.settings import PROJECT_ROOT, load as _settings

# Compatibilidade com quem importa a constante. A fonte real é settings/paths.yaml.
CAMPAIGNS_ROOT = _settings().paths.raiz_saida
# Biblioteca global de assets: não é dado de vídeo, continua no projeto.
ASSETS_ROOT = PROJECT_ROOT / "content" / "assets"


def roots() -> tuple[Path, ...]:
    """Raízes de campanha, na ordem de preferência (nova primeiro, legada depois)."""
    s = _settings()
    return (s.paths.raiz_saida, s.paths.raiz_legado)


def _e_campanha(d: Path, s) -> bool:
    if not d.is_dir():
        return False
    nomes = {p.name.lower() for p in d.iterdir() if p.is_dir()}
    mark = {s.paths.pastas[k].lower() for k in ("bruto", "cortes", "transcricao", "documentos")}
    mark |= {s.paths.interno.lower(), "raw", "cuts", "clips"}
    return bool(nomes & mark)


@dataclass(frozen=True)
class Campaign:
    root: Path

    @classmethod
    def find(cls, name: str) -> "Campaign":
        """Apelido de ``settings/campaigns.yaml`` ou sufixo de caminho dentro das raízes.

        Caminho absoluto e ``..`` são ERRO: a CLI não pode redirecionar saídas.
        Nome ambíguo também é erro, nunca escolha silenciosa.
        """
        s = _settings()
        raw = str(name).strip()
        p = Path(raw)
        if p.is_absolute() or p.drive or ".." in p.parts:
            raise SystemExit(f"--campaign não aceita caminho ({raw!r}); use um apelido de settings/campaigns.yaml")
        chave = raw.replace("\\", "/").strip("/").lower()
        rel = s.campaigns.aliases.get(chave, chave).replace("\\", "/").strip("/")
        if Path(rel).is_absolute() or ".." in Path(rel).parts:
            raise SystemExit(f"apelido de campanha inválido em settings/campaigns.yaml: {chave!r} -> {rel!r}")

        hits: list[Path] = []
        for root in roots():
            cand = root / rel
            if _e_campanha(cand, s):
                hits.append(cand)
        if not hits:
            sufixo = "/" + rel.lower()
            for root in roots():
                if not root.is_dir():
                    continue
                for d in root.rglob("*"):
                    path = "/" + d.relative_to(root).as_posix().lower()
                    if path.endswith(sufixo) and _e_campanha(d, s):
                        hits.append(d)
        unicos = list(dict.fromkeys(hits))
        if len(unicos) != 1:
            lista = "".join(f"\n  - {h}" for h in unicos)
            raise SystemExit(f"campanha '{name}': {len(unicos)} resultados{lista}")
        # Validar que o caminho está dentro de uma das raízes configuradas
        root_paths = roots()
        chosen = unicos[0]
        if not any(chosen.is_relative_to(r) for r in root_paths):
            raise SystemExit(f"campanha '{name}': caminho {chosen} não está dentro das raízes configuradas {root_paths}")
        return cls(chosen)

    @property
    def name(self) -> str:
        return self.root.name

    def _existente(self, novo: str, *antigos: str) -> Path:
        for nome in (novo, *antigos):
            p = self.root / nome
            if p.exists():
                return p
        return self.root / novo

    def _interna(self, chave: str, antigo: str) -> Path:
        s = _settings()
        cand = self.interno / s.paths.internas[chave]
        if cand.exists():
            return cand
        velho = self.root / antigo
        return velho if velho.exists() else cand

    @property
    def bruto(self) -> Path:
        """Vídeos-fonte. SOMENTE LEITURA."""
        return self._existente(_settings().paths.pastas["bruto"], "raw")

    @property
    def raw(self) -> Path:
        """Alias legado de ``bruto``."""
        return self.bruto

    @property
    def cortes(self) -> Path:
        """Único destino de clipes gerados."""
        return self._existente(_settings().paths.pastas["cortes"], "cuts")

    @property
    def transcricao(self) -> Path:
        return self._existente(_settings().paths.pastas["transcricao"])

    @property
    def documentos(self) -> Path:
        """REGRAS.md e fontes.yaml (na raiz nas campanhas legadas)."""
        return self._existente(_settings().paths.pastas["documentos"], "")

    def documento(self, nome: str) -> Path:
        return self.documentos / nome

    def config(self, nome: str) -> Path:
        """campanha.json/exclusoes.json: na pasta oculta, ou na raiz no legado."""
        p = self.interno / nome
        return p if p.exists() else self.root / nome

    @property
    def interno(self) -> Path:
        return self._existente(_settings().paths.interno)

    @property
    def runs(self) -> Path:
        return self._interna("runs", "runs")

    @property
    def avaliacao(self) -> Path:
        return self._interna("avaliacao", "avaliacao")

    @property
    def cameras(self) -> Path:
        return self._interna("cameras", "cameras")

    @property
    def identidade(self) -> Path:
        return self._interna("identidade", "identidade")

    @property
    def cache_dir(self) -> Path:
        cand = self.interno / _settings().paths.internas["cache"]
        if cand.exists():
            return cand
        velho = self.root / ".cache"
        return velho if velho.exists() else cand

    @property
    def cache(self) -> Path:
        return self.cache_dir / "stages"

    @property
    def registro(self) -> Path:
        return self.runs / "registro.jsonl"

    @property
    def rotulos(self) -> Path:
        return self.avaliacao / "rotulos.jsonl"

    def transcript(self, episode: str = "episodio") -> Path:
        return self.transcricao / f"{episode}.json"

    @property
    def tracking_path(self) -> Path:
        """Caminho do tracking.md: <campanha>/documentos/tracking.md"""
        return self.documentos / "tracking.md"

    def new_run_dir(self, label: str) -> Path:
        run_id = f"{datetime.now():%Y%m%d-%H%M%S}_{label}"
        d = self.runs / run_id
        d.mkdir(parents=True, exist_ok=False)
        return d
