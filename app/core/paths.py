"""Layout de pastas da campanha. Fonte única: ``settings/*.yaml``.

Nada aqui aceita caminho livre da linha de comando: ``--campaign`` é um
apelido (ou sufixo) resolvido dentro das raízes configuradas. Nada aqui
escreve em ``raw/``/``bruto/``.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from core import settings as _settings_mod
from core.settings import PROJECT_ROOT, load as _settings

# Compatibilidade com quem importa a constante. A fonte real é settings/paths.yaml.
CAMPAIGNS_ROOT = _settings().paths.raiz_saida
# Biblioteca global de assets legada: não é dado de vídeo, continua no projeto (SOMENTE LEITURA).
# NÃO muda com roots.biblioteca: Leituras legadas continuam nele; só a raiz NOVA de escrita muda.
ASSETS_ROOT = PROJECT_ROOT / "content" / "assets"

# Nome da pasta do catálogo dentro da raiz da biblioteca.
CATALOGO_DIR = "_catalogo"


def biblioteca_root() -> Path:
    """Raiz da biblioteca global de assets NOVOS: ``roots.biblioteca`` (settings/paths.yaml) quando
    preenchida e não vazia; senão fallback = ASSETS_ROOT (content/assets, legado, somente leitura).

    Resolvida na hora da chamada (não no import): testes trocam SETTINGS_ROOT e recarregam settings.
    """
    s = _settings()
    b = s.paths.biblioteca
    return Path(b) if b else ASSETS_ROOT


# ── Raiz global de B-roll (decisão 2026-12-23): FONTE ÚNICA de caminho ──────────
# Originais de vídeo SOMENTE na raiz (`<sha12>-<nome-original>`); metadados ocultos
# em `.metadata/` (manifests/frames/sidecars/inventories/logs). Resumo da resolução:
#   1. env `BROLL_ROOT` (precedência total; testes isolam em tmp com ela);
#   2. `roots.broll` em settings/paths.yaml (configuração real);
#   3. `~/Videos/broll` SOMENTE com os settings reais do projeto (SETTINGS_ROOT
#      padrão) — fixture de teste com settings em tmp e sem broll configurado
#      devolve None (broll inativo: comportamento legado por episódio, sem tocar
#      a biblioteca real).
BROLL_METADATA_NOME = ".metadata"
BROLL_SUBPASTAS = ("manifests", "frames", "sidecars", "inventories", "logs")


def _settings_padrao() -> bool:
    """True quando SETTINGS_ROOT é o do projeto (não trocado por fixture de teste)."""
    try:
        return Path(_settings_mod.SETTINGS_ROOT) == (PROJECT_ROOT / "settings")
    except Exception:
        return False


def broll_root() -> Path | None:
    """Raiz global de B-roll configurada, ou None quando inativa (ver bloco acima)."""
    env = (os.environ.get("BROLL_ROOT") or "").strip()
    if env:
        return Path(env).expanduser()
    b = getattr(_settings().paths, "broll", None)
    if b:
        return Path(b)
    if _settings_padrao():
        return Path.home() / "Videos" / "broll"
    return None


def broll_metadata_dir(br: Path | None = None) -> Path | None:
    """`<broll>/.metadata` (br default = broll_root()); None quando broll inativo."""
    br = Path(br) if br is not None else broll_root()
    return (br / BROLL_METADATA_NOME) if br is not None else None


def broll_subdir(nome: str, br: Path | None = None) -> Path | None:
    """Subpasta de `.metadata/` (`manifests|frames|sidecars|inventories|logs`)."""
    md = broll_metadata_dir(br)
    return (md / nome) if md is not None else None


def broll_para_campanha(campaign_root: Path) -> Path | None:
    """Raiz de B-roll ATIVA para escrever/ler manifestos desta campanha, ou None.

    Ativa quando: env `BROLL_ROOT` explícita, ou campanha sob `roots.saida`/
    `roots.legado` dos settings vigentes com broll configurado. Campanha-fixture
    (tmp fora das raízes, sem env) fica no legado — o mesmo critério que já
    protegia a projeção do catálogo no download (`_atualiza_projecao`)."""
    br = broll_root()
    if br is None:
        return None
    if (os.environ.get("BROLL_ROOT") or "").strip():
        return br
    try:
        alvo = Path(campaign_root).resolve()
        s = _settings()
        for r in (s.paths.raiz_saida, s.paths.raiz_legado):
            if alvo.is_relative_to(Path(r).resolve()):
                return br
    except (OSError, RuntimeError, ValueError, AttributeError):
        return None
    return None


def slug_broll(texto: str) -> str:
    """Slug seguro para o nome do manifesto global `<campanha>-<episodio>.json`."""
    return (re.sub(r"[^\w\-]+", "-", str(texto or "").strip()).strip("-")
            or "campanha")


def prateleira_root() -> Path:
    """Raiz da prateleira do scraper (F10): ``roots.prateleira`` quando preenchida;
    senão default ``data/campaigns`` na raiz do repo (relativo = raiz do repo)."""
    s = _settings()
    return s.paths.prateleira or (PROJECT_ROOT / "data" / "campaigns")


def catalogo_root(create: bool = False) -> Path:
    """``<biblioteca_root()>/_catalogo`` — destino único do catálogo (asset/1 + index.json).

    Com ``create=True`` cria a pasta (mkdir parents), só quando ``roots.biblioteca`` está preenchida:
    nunca dentro de content/, bruto/ ou .llc (somente leitura).
    """
    root = biblioteca_root()
    d = root / CATALOGO_DIR
    if create:
        if root == ASSETS_ROOT:
            raise SystemExit("roots.biblioteca vazia em settings/paths.yaml: o catálogo não pode ser gravado "
                             "em content/ (somente leitura); preencha a raiz da biblioteca")
        d.mkdir(parents=True, exist_ok=True)
    return d


def __getattr__(name: str):
    # BIBLIOTECA_ROOT como constante de módulo, mas resolvida a cada acesso (testes monkeypatcham settings).
    if name == "BIBLIOTECA_ROOT":
        return biblioteca_root()
    if name == "BROLL_ROOT":
        return broll_root()
    raise AttributeError(f"module {__name__!r} não tem o atributo {name!r}")


def roots() -> tuple[Path, ...]:
    """Raízes de campanha, na ordem de preferência (nova primeiro, legada depois)."""
    s = _settings()
    return (s.paths.raiz_saida, s.paths.raiz_legado)


def sem_nivel_campanhas(rel: str) -> str:
    """Remove o nível `campanhas/` (layout antigo) de um caminho relativo, se houver."""
    partes = Path(str(rel)).parts
    if len(partes) <= 1:
        return str(rel)
    mantidas = [p for i, p in enumerate(partes) if not (p.lower() == "campanhas" and i < len(partes) - 1)]
    return "/".join(mantidas) if mantidas else str(rel)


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
        # Compatibilidade: o apelido pode trazer o nível antigo `campanhas/`
        # (<tipo>/<influenciador>/campanhas/<campanha>) e a campanha estar no layout novo.
        variantes = list(dict.fromkeys([rel, sem_nivel_campanhas(rel)]))
        for variante in variantes:
            for root in roots():
                cand = root / variante
                if _e_campanha(cand, s):
                    hits.append(cand)
        if not hits:
            for variante in variantes:
                sufixo = "/" + variante.lower()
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

    @property
    def influenciador(self) -> str:
        """Pasta do influenciador acima da campanha.

        Layout novo: `<tipo>/<influenciador>/<campanha>`. No layout antigo, o nível
        `campanhas/` fica entre os dois e é ignorado. Raiz com só `<influenciador>/<campanha>`
        também funciona; campanha solta na raiz devolve texto vazio.
        """
        rel = self.root
        for r in roots():
            if self.root.is_relative_to(r):
                rel = self.root.relative_to(r)
                break
        parts = rel.parts
        if len(parts) >= 3 and parts[-2].lower() == "campanhas":
            return parts[-3]
        return parts[-2] if len(parts) >= 2 else ""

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

    @property
    def retencao(self) -> Path:
        return self.avaliacao / "retencao.jsonl"

    def episode_id(self, episode: str = "") -> str:
        """Episódio EFETIVO: o default 'episodio' vira o id da única live de fontes.yaml.

        Com 2+ lives, ``--episode`` é obrigatório (nunca escolha silenciosa). Um id
        explícito é aceito como veio (compatível com campanhas legadas sem fontes.yaml).
        """
        from core import sources
        from core.cliargs import DEFAULT_EPISODE

        ep = str(episode or "").strip()
        fontes = sources.load(self)
        if ep and ep != DEFAULT_EPISODE:
            if fontes:
                achados = [f for f in fontes if f.id.lower() == ep.lower()]
                if len(achados) != 1:
                    raise SystemExit(f"episódio {ep!r} não declarado. Opções: {', '.join(f.id for f in fontes)}")
                return achados[0].id
            return ep
        if len(fontes) > 1:
            raise SystemExit(
                f"{len(fontes)} lives nesta campanha; --episode é obrigatório. "
                f"Opções: {', '.join(f.id for f in fontes)}"
            )
        return fontes[0].id if fontes else (ep or DEFAULT_EPISODE)

    def transcript(self, episode: str = "") -> Path:
        return self.transcricao / f"{self.episode_id(episode)}.json"

    def audio(self, episode: str = "") -> Path:
        """WAV 16 kHz mono do episódio efetivo (``transcricao/audio/<ep>.wav``)."""
        return self.transcricao / "audio" / f"{self.episode_id(episode)}.wav"

    def resolve_rel(self, raw) -> Path:
        """Resolve caminho gravado em artefato: relativo à campanha, absoluto atual ou
        absoluto de uma pasta que MUDOU de lugar (recupera pelo sufixo a partir de ``cortes/``).
        """
        p = Path(str(raw))
        if not p.is_absolute():
            q = self.root / p
            return q if q.exists() else q
        if p.exists():
            return p
        parts = p.parts
        for i, part in enumerate(parts):
            if part.lower() == self.cortes.name.lower():
                q = self.root.joinpath(*parts[i:])
                if q.exists():
                    return q
        return p

    @property
    def tracking_path(self) -> Path:
        """Caminho do tracking.md: <campanha>/documentos/tracking.md"""
        return self.documentos / "tracking.md"

    def new_run_dir(self, label: str) -> Path:
        """Cria um run novo; dois `--new` no mesmo segundo viram `...-2`, `...-3` (sem estourar)."""
        run_id = f"{datetime.now():%Y%m%d-%H%M%S}_{label}"
        for i in range(1, 100):
            d = self.runs / (run_id if i == 1 else f"{run_id}-{i}")
            try:
                d.mkdir(parents=True, exist_ok=False)
                return d
            except FileExistsError:
                continue
        raise SystemExit(f"não foi possível criar run novo em {self.runs} (100 colisões no mesmo segundo)")
