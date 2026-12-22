"""Contexto e utilitários comuns dos agentes do swarm. Prompt SEMPRE de app/prompts/ (prompt_store); a IA só devolve IDs, nunca segundos."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from core import campaign_cfg, prompt_store
from core.contracts import UnitIndex
from core.paths import Campaign

from factories.agents.models import router


RISK_CODES = ("referente_ambiguo", "pronome_sem_referente", "contexto_faltando", "sem_payoff", "imagem_negativa",
              "marca_no_texto", "patrocinio", "emenda_brusca", "abertura_host_cta", "logo_no_quadro", "apresentador_ausente", "duracao_fora", "nao_renderizavel",
              "fala_perdida", "legenda_corrompida", "credito_bumper", "gancho_fora_da_janela", "gancho_duplicado",
              "preflight_nao_medida", "retencao_nao_medida", "outro")


IMG_NEG_PADRAO = ("só conta como imagem negativa o que o PRÓPRIO clipe usa para humilhar, difamar ou acusar sem lastro o convidado, o apresentador ou o programa "
                  "(ofensa grave, vulgaridade, droga). O convidado contando a própria história, inclusive como vítima ou em uma briga, NÃO é imagem negativa")


REGRAS_CAPACIDADES = frozenset({"critic_cold_viewer"})      # única capacidade que recebe o REGRAS.md da campanha (a nota)


@dataclass
class Ctx:
    c: Campaign
    idx: UnitIndex
    units_key: str
    episode: str
    client: object
    catalog: dict
    routing: dict
    params: dict                                   # params globais do swarm.json + os da fase
    inputs: dict = field(default_factory=dict)     # fase anterior -> seu `data`
    calls: list = field(default_factory=list)      # [{task, prompt, prompt_sha1, model, trail}]
    models: list = field(default_factory=list)     # modelos que de fato responderam
    run_dir: Path | None = None                    # pasta runs/<data>_swarm (artefatos extras das fases)
    _words: list | None = None

    def words(self) -> list[dict]:
        """Palavras alinhadas do episódio (mesmos índices w0/w1 das unidades); carga preguiçosa, 0 requisição."""
        if self._words is None:
            from factories.edit.api import resolve
            self._words = resolve.load_words(self.c, self.episode)
        return self._words

    def ranked(self, capability: str, exclude=()) -> list[str]:
        provider = "openrouter" if getattr(self.client, "only_free", True) else "nvidia"
        r = router.ranked(capability, self.catalog, exclude, self.routing, provider=provider)
        if not r:
            raise SystemExit(f"nenhum modelo gratuito serve a capacidade {capability!r}")
        return r

    def ask(self, capability: str, prompt_id: str, user: str, validate, models: list[str] | None = None, task: str = "", images: list[bytes] | None = None, **vars):
        """Uma chamada com cadeia de fallback entre modelos free (cache por sha1: repetir = 0 requisição). -> LLMResult."""
        p = prompt_store.load(prompt_id)
        cfg = campaign_cfg.load(self.c)                # prompts v3 são genéricos: perfil e critério de imagem negativa vêm da CAMPANHA (campanha.json)
        vars = {"PERFIL": cfg["perfil"] or "(a campanha não descreve o canal: não presuma esporte, programa ou convidado)",
                "CRITERIO_IMAGEM_NEGATIVA": cfg["imagem_negativa_criterio"] or IMG_NEG_PADRAO, **vars}
        regras = campaign_cfg.regras_text(self.c) if capability in REGRAS_CAPACIDADES else ""   # REGRAS.md só na capacidade da nota (anota riscos); o resto não a recebe
        if regras:
            user = ("# CONTEXTO DA CAMPANHA — MANDA sobre qualquer exemplo, nome ou regra de OUTRO programa/campanha citado nas instruções abaixo "
                    "(ex.: exemplos de outro programa/campanha NÃO se aplicam aqui; `CampaignPolicy` + REGRAS.md mandam). ATENÇÃO: estas regras servem para você ANOTAR riscos de postagem; "
                    "na SELEÇÃO os melhores cortes por retenção vêm primeiro: nunca deixe de propor ou aprovar um corte só por causa delas (o usuário decide no fim)\n\n" + regras + "\n\n---\n\n" + user)
        cap = self.routing["capabilities"][capability]
        from .. import dimensionamento
        mt = dimensionamento.of(getattr(self, "params", None))["max_tokens"].get(capability)         # `--set max_tokens.<capacidade>=N` manda sobre o routing.json
        params = {"temperature": cap.get("temperature", 0.2), "max_tokens": mt or cap.get("max_tokens", 8000),
                  "reasoning": cap.get("reasoning", "default")}
        chain = models or self.ranked(capability)
        res, trail = self.client.complete_chain(chain, prompt_id=f"{p.id}_v{p.version}", prompt_sha1=p.sha1,
                                                system=p.render(c=self.c, **vars), user=user, params=params, validate=validate, images=images)
        self.calls.append({"task": task or prompt_id, "prompt": f"{p.id}_v{p.version}", "prompt_sha1": p.sha1, "model": res.model,
                           "served_by": res.served_by, "cache": res.cached, "cache_origin": res.cache_origin,
                           "cache_latency_s": res.cache_latency_s, "latency_s": res.latency_s, "trail": trail})
        if res.model not in self.models:
            self.models.append(res.model)
        return res


def uid_ok(idx: UnitIndex, u) -> bool:
    return isinstance(u, str) and u in idx.pos


def played(idx: UnitIndex, m: dict) -> list[int]:
    """Índices das unidades realmente tocadas, na ordem de reprodução (partes) ou contíguas."""
    from core.contracts import part_indices
    if m.get("parts"):
        return [k for p in m["parts"] for k in part_indices(idx, p)]
    i, j = idx.span(m["u_start"], m["u_end"])
    return list(range(i, j + 1))


def script_lines(idx: UnitIndex, m: dict, with_time: bool = False, tags: dict | None = None) -> list[str]:
    """Roteiro do momento, na ordem de reprodução, com o papel de cada parte."""
    from core.contracts import part_indices
    out = []
    parts = m.get("parts") or [{"role": "clip", "u_start": m["u_start"], "u_end": m["u_end"]}]
    for p in parts:
        for k in part_indices(idx, p):
            u = idx.units[k]
            out.append(f"{p['role'].upper():8} [{u.uid}{' | %.0fs' % u.start if with_time else ''}]{(' ' + tags[u.uid]) if tags and u.uid in tags else ''} {u.text}")
    return out
