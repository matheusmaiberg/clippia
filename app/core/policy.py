"""Política determinística da campanha — o único port novo do caminho manual.

Hoje a política de uma campanha está espalhada em quatro leitores (`campaign_cfg`,
`compliance`, `evidence`, `post`), e três deles só são chamados pelo swarm — proibido
nesta campanha. Aqui ela vira UM objeto, lido de `campanha.json`, `REGRAS.md` e
`exclusoes.json`, com precedência explícita e sem LLM.

Este módulo é `core`: NÃO importa `factories` nem `cli` (guarda em test_arquitetura).
"""
from __future__ import annotations

from dataclasses import dataclass, field
import copy
import re
from typing import Any, Protocol

from core import sources
from core.atomicio import read_json
from core.hashing import sha1_file
from core.settings import load as _settings


@dataclass(frozen=True)
class ClipTemplate:
    """Template de clipe da campanha (bloco `"clip"` de `.clippia/campanha.json`).

    Substitui os overrides/campos SEO que o autor editava à mão em cada
    `clip.yaml` (rodada guillaume): eyebrow fixo, watermark desligado, hashtags/
    keywords base e legenda montada de um molde. Ausente = template vazio =
    nada aplicado. `eyebrow=None` = molde sem eyebrow ("" é eyebrow vazio
    explícito); `tem_watermark=False` = molde não mexe no watermark
    (`watermark_file=None` com `tem_watermark=True` = desligar: file null).
    Explícito do autor SEMPRE vence: `aplicar` só preenche o que falta no spec.
    """

    eyebrow: str | None = None
    tem_watermark: bool = False
    watermark_file: str | None = None
    hashtags: tuple[str, ...] = ()
    keywords: tuple[str, ...] = ()
    caption_tpl: str = ""
    # Legenda por plataforma (ex.: instagram/tiktok com o @ certo de cada uma):
    # pares (plataforma minúscula, template com os mesmos placeholders do
    # `caption_tpl`). Plataforma sem par cai para `caption_tpl`; sem nenhum
    # dos dois, quem deriva é o comportamento atual do seed.
    caption_by_platform: tuple[tuple[str, str], ...] = ()
    description_yt_tpl: str = ""          # molde da descrição do YouTube ({hook}/{title}/...)

    def vazio(self) -> bool:
        return (self.eyebrow is None and not self.tem_watermark and not self.hashtags
                and not self.keywords and not self.caption_tpl
                and not self.caption_by_platform and not self.description_yt_tpl)

    def caption_tpl_for(self, plataforma: str | None = None) -> str:
        """Template da plataforma; sem chave declarada, o genérico `caption_tpl`."""
        if plataforma:
            alvo = str(plataforma).strip().lower()
            for nome, tpl in self.caption_by_platform:
                if nome == alvo and tpl:
                    return tpl
        return self.caption_tpl

    def caption_map(self) -> dict[str, str]:
        """`caption_by_platform` como dict (plataforma -> template declarado)."""
        return {nome: tpl for nome, tpl in self.caption_by_platform if tpl}

    @staticmethod
    def _valores(spec: dict) -> dict[str, str]:
        return {
            "hook": " ".join(str(h) for h in (spec.get("hook") or []) if str(h).strip()),
            "title": str(spec.get("title") or ""),
            "name": str(spec.get("nome") or ""),
            "nome": str(spec.get("nome") or ""),
            "cta": str(spec.get("cta_question") or ""),
        }

    def render_tpl(self, tpl: str, spec: dict) -> str:
        """Substitui `{hook}`/`{title}`/`{name}`/`{nome}`/`{cta}` pelos valores do spec."""
        valores = self._valores(spec)
        return re.sub(r"\{(\w+)\}", lambda m: valores.get(m.group(1), m.group(0)), tpl or "")

    def caption_for(self, spec: dict, plataforma: str | None = None) -> str | None:
        """Legenda renderizada da plataforma (declarada ou genérica); None sem molde."""
        tpl = self.caption_tpl_for(plataforma)
        return self.render_tpl(tpl, spec) if tpl else None

    def description_yt_for(self, spec: dict) -> str | None:
        """Descrição do YouTube renderizada do molde; None sem molde declarado."""
        return self.render_tpl(self.description_yt_tpl, spec) if self.description_yt_tpl else None

    def aplicar(self, spec: dict) -> list[str]:
        """Preenche no spec o que o molde declara e o autor NÃO declarou.
        Devolve os campos aplicados (p/ log/teste). Não toca em campo explícito
        (nem que seja ""/[] declarado à mão — presença da chave manda)."""
        aplicados: list[str] = []
        if self.eyebrow is not None:
            ov = spec.setdefault("overrides", {})
            hook = ov.setdefault("hook", {})
            if "eyebrow" not in hook:
                hook["eyebrow"] = self.eyebrow
                aplicados.append("overrides.hook.eyebrow")
        if self.tem_watermark:
            ov = spec.setdefault("overrides", {})
            wm = ov.setdefault("watermark", {})
            if isinstance(wm, dict) and "file" not in wm:
                wm["file"] = self.watermark_file
                aplicados.append("overrides.watermark.file")
        if self.hashtags and not spec.get("hashtags"):
            spec["hashtags"] = list(self.hashtags)
            aplicados.append("hashtags")
        if self.keywords and not spec.get("keywords"):
            spec["keywords"] = list(self.keywords)
            aplicados.append("keywords")
        if self.caption_tpl and not spec.get("caption_short"):
            spec["caption_short"] = self.render_tpl(self.caption_tpl, spec)
            aplicados.append("caption_short")
        if self.description_yt_tpl and not spec.get("description_yt"):
            spec["description_yt"] = self.render_tpl(self.description_yt_tpl, spec)
            aplicados.append("description_yt")
        return aplicados


def _deep_merge(base: dict, over: dict) -> dict:
    """Merge profundo (dict+dict recursivo; listas/escalares substituem). Cópia defensiva."""
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def merge_recipe_overrides(defaults: dict | None, spec_overrides: dict | None) -> dict:
    """Precedência: recipe < campaign defaults < spec.overrides.

    Retorna o dict de overrides a passar para `recipe.load()` (defaults já mesclados
    com overrides explícitos do spec, onde o spec vence).
    """
    return _deep_merge(defaults or {}, spec_overrides or {})


def campaign_defaults(c) -> dict:
    """Defaults de receita da campanha (campanha.json `defaults`), {} quando ausente."""
    return copy.deepcopy(FilePolicy().load(c).defaults)


def clip_template_de(cfg: dict) -> ClipTemplate:
    """Bloco `"clip"` do campanha.json -> ClipTemplate (ausente/ilegível = vazio)."""
    bloco = (cfg or {}).get("clip")
    if not isinstance(bloco, dict):
        return ClipTemplate()
    wm = bloco.get("watermark", None)
    tem_wm = "watermark" in bloco
    wm_file = wm.get("file") if isinstance(wm, dict) else wm
    if wm_file is not None and not isinstance(wm_file, str):
        wm_file = str(wm_file)
    return ClipTemplate(
        eyebrow=str(bloco["eyebrow"]) if isinstance(bloco.get("eyebrow"), str) else None,
        tem_watermark=tem_wm,
        watermark_file=wm_file,
        hashtags=tuple(t.strip().lstrip("#") for t in (bloco.get("hashtags") or []) if str(t).strip()),
        keywords=tuple(str(k) for k in (bloco.get("keywords") or []) if str(k).strip()),
        caption_tpl=str(bloco.get("caption_tpl") or ""),
        caption_by_platform=_caption_by_platform_de(bloco.get("caption_by_platform")),
        description_yt_tpl=str(bloco.get("description_yt_tpl") or ""),
    )


def _caption_by_platform_de(bruto) -> tuple[tuple[str, str], ...]:
    """Mapa plataforma->template do bloco `clip`; ausente/não-dict = (). Entrada
    inválida (chave vazia, valor não-string ou vazio) é ignorada — nunca quebra
    campanha existente, que pode nem declarar a chave nova."""
    if not isinstance(bruto, dict):
        return ()
    pares = []
    for nome, tpl in bruto.items():
        nome = str(nome).strip().lower()
        if nome and isinstance(tpl, str) and tpl.strip():
            pares.append((nome, tpl))
    return tuple(pares)


@dataclass(frozen=True)
class CampaignPolicy:
    """Dados da campanha. Defaults preservam o comportamento legado das campanhas antigas."""

    name: str = ""
    t_min: float = 0.0
    hashtags_base: tuple[str, ...] = ()
    marcas_bloqueadas: tuple[str, ...] = ()
    regras_text: str = ""
    exclusoes: tuple[tuple[float, float], ...] = ()
    marca_dagua: str = "arquivo"          # "arquivo" (legado) | "nenhuma" (campanha sem logo)
    handles: tuple[str, ...] = ()         # @handles da campanha p/ CTA no seed sem caption_short; ausente = nenhum
    checklist: tuple[str, ...] = ()        # vazio = nenhum item; sem checklist legado global
    falantes: tuple[str, ...] = ()         # rótulos na ordem das câmeras; vazio = legado/cameras.json
    fontes: tuple[tuple[str, str], ...] = ()   # (episódio, caminho relativo ao root da campanha)
    fontes_offset_s: tuple[tuple[str, float], ...] = ()
    fontes_sha1: tuple[str, ...] = field(default_factory=tuple)
    preroll_tts_max_s: float = 0.0       # 0 = proibido; exceção explícita no REGRAS.md, com teto absoluto de 5 s
    clip_template: ClipTemplate = field(default_factory=ClipTemplate)  # bloco "clip" do campanha.json; vazio = legado
    defaults: dict[str, Any] = field(default_factory=dict)  # overrides default da campanha (mesma forma de spec.overrides); vazio = legado

    def fonte(self, episode: str) -> str:
        for ep, path in self.fontes:
            if ep == episode:
                return path
        return ""

    def offset(self, episode: str) -> float:
        for ep, valor in self.fontes_offset_s:
            if ep == episode:
                return valor
        return 0.0

    def bloqueia(self, start: float, end: float) -> bool:
        return any(start < b and end > a for a, b in self.exclusoes)


def resolve_t_min(explicit: float | None, policy) -> float:
    """`--t-min` explícito é soberano; sem ele vale `CampaignPolicy.t_min`; nunca legado 434."""
    if explicit is not None:
        return float(explicit)
    return float(getattr(policy, "t_min", 0.0) or 0.0)


class PolicyProvider(Protocol):
    def load(self, c) -> CampaignPolicy: ...


def preroll_tts_limit(regras_text: str) -> float:
    """Lê só a exceção explícita ``TTS de pré-roll permitido`` + duração máxima.

    Sem as duas declarações na mesma regra, TTS continua proibido. O teto de 5 s
    vale mesmo se um texto de campanha declarar uma exceção mais permissiva.
    """
    for line in (regras_text or "").splitlines():
        low = line.lower()
        if "tts de pré-roll permitido" not in low:
            continue
        m = re.search(r"duração máxima de\s*(\d+(?:[.,]\d+)?)\s*s\b", low)
        if m:
            return min(float(m.group(1).replace(",", ".")), 5.0)
    return 0.0


def exclusoes_de(c) -> dict:
    """Único leitor de `exclusoes.json`: devolve o dict cru ({} se ausente).

    Fase 3 do PRD de avisos: `CampaignPolicy.exclusoes` e o `evidence` do swarm
    liam o mesmo arquivo por conta própria. Aqui a leitura é uma só — mas NADA é
    convertido aqui: ranges só viram tuplas em `ranges_de`, invocado por cada
    consumidor na mesma posição em que convertia antes, e `chapter_patterns` nem
    é tocado neste leitor. Config inválida editada à mão é no-op por contrato:
    a FilePolicy sempre ignorou `chapter_patterns` (null/int inofensivos) e o
    evidence só o iterava preguiçosamente por capítulo (zero capítulos = valor
    nunca tocado; pattern ruim estoura antes de range ruim). Converter eager
    aqui quebrava as duas semânticas.
    """
    exc_p = c.config("exclusoes.json")
    if not exc_p.exists():
        return {}
    return read_json(exc_p)


def ranges_de(exc) -> tuple[tuple[float, float], ...]:
    """Ranges de um `exclusoes.json` cru -> tuplas (float, float), na ordem do arquivo.

    Conversão única compartilhada pelos dois consumidores, chamada por cada um
    na posição antiga: FilePolicy logo após ler o arquivo; evidence só depois
    do loop de patterns.
    """
    return tuple((float(r["start"]), float(r["end"])) for r in exc.get("ranges", []))


class FilePolicy:
    """Adapter filesystem: lê os três arquivos da campanha, se existirem."""

    def load(self, c, cfg=None) -> CampaignPolicy:
        """`cfg` = `campanha.json` já lido pelo chamador (composição de leitura
        única em `campaign_cfg.load`); None = lê aqui, como sempre."""
        nomes = _settings().naming.documentos
        cfg_p = c.config("campanha.json")
        regras_p = c.documento(nomes["regras"])
        exc_p = c.config("exclusoes.json")
        fontes_p = c.documento(nomes["fontes"])
        if cfg is None:
            cfg = read_json(cfg_p) if cfg_p.exists() else {}
        regras = regras_p.read_text(encoding="utf-8-sig") if regras_p.exists() else ""
        ranges = ranges_de(exclusoes_de(c))
        mapa_fontes, mapa_offsets = sources.policy_fontes(c)
        fontes = tuple((k, v) for k, v in mapa_fontes.items())
        offsets = tuple((k, v) for k, v in mapa_offsets.items())
        hashes = tuple(sha1_file(p) for p in (cfg_p, regras_p, exc_p, fontes_p) if p.exists())
        defaults = cfg.get("defaults")
        defaults = copy.deepcopy(defaults) if isinstance(defaults, dict) else {}
        return CampaignPolicy(
            name=c.name,
            t_min=float(cfg.get("t_min", 0.0) or 0.0),
            hashtags_base=tuple(t.strip().lstrip("#") for t in (cfg.get("hashtags_base") or []) if str(t).strip()),
            marcas_bloqueadas=tuple(str(b) for b in (cfg.get("marcas_bloqueadas") or [])),
            regras_text=regras,
            exclusoes=ranges,
            marca_dagua=str(cfg.get("marca_dagua") or "arquivo"),
            handles=tuple(str(h).strip().lstrip("@") for h in (
                (cfg.get("handles") or []) if isinstance(cfg.get("handles"), list)
                else ([cfg.get("handle")] if cfg.get("handle") else [])
            ) if str(h).strip()),
            checklist=tuple(str(x) for x in (cfg.get("checklist") or [])),
            falantes=tuple(str(x).upper() for x in (cfg.get("falantes") or [])),
            fontes=fontes,
            fontes_offset_s=offsets,
            fontes_sha1=hashes,
            preroll_tts_max_s=preroll_tts_limit(regras),
            clip_template=clip_template_de(cfg),
            defaults=defaults,
        )
