# app/prompts

Prompts versionados e centralizados (um arquivo por prompt e versão: `<nome>_v<N>.md`). Prompt novo = arquivo novo aqui, nunca string inline no código.
Carga única por `core/prompt_store.py`: `load(id)` devolve texto + sha1 da **maior versão** (`load(id, N)` pede uma específica); `render(VAR=...)` troca `{VAR}`.
Frontmatter simples no topo (`---` / `id`, `version`, `task`, `inputs` separados por vírgula, `output_schema` / `---`); `moments_v1.md` não pode mudar um byte, então os metadados dele moram em `index.json`.
`clippia prompts-check` valida frontmatter, placeholders e prompt embutido em código. Versão antiga sem leitor vai para `_archive/` (histórico; `prompts-check` não a lê).

**Variáveis globais:** `{DUR_MIN}`, `{DUR_MAX}`, `{HOOK_MAX}` e `{DUR_RULE}` valem em qualquer prompt sem constar em `inputs`; vêm de `core/contracts.py` via `prompt_store` (nunca hardcode de duração nos `.md`).
`{DUR_RULE}` = `dur_rule_v2.md` (parágrafo único). Mudou a janela ou a regra: `globals_fingerprint()` faz as fases do swarm rodarem de novo.
**Genéricos entre campanhas:** `{PERFIL}` e `{CRITERIO_IMAGEM_NEGATIVA}` vêm de `campanha.json` (`Ctx.ask`); sem esporte nem exemplo de campanha nos textos. O `REGRAS.md` da campanha só é injetado na nota (`common.REGRAS_CAPACIDADES`).

## Prompts em uso (id -> capacidade do `routing.json`)

| Prompt | Capacidade | Quem chama | Para quê |
|---|---|---|---|
| `episode_map_v3` | `episode_map` | `swarm run` (fase `episode_map`) | mapa do episódio inteiro: capítulos, pessoas, marcas, tom, candidatos e fichas (`stories`, opcional) |
| `moment_finder_v4` | `moments_window` | fase `pool` (só as LACUNAS: 1 chamada por capítulo sem momento) | momentos do texto do capítulo; contrato `moments/1`; os IDs voltam, o código valida |
| `nota_v1` | `critic_cold_viewer` | fase `nota` | espectador frio: `{id, nota_viral 0-10, motivo, riscos[]}` em lotes de 10; sem veredito; recebe o `REGRAS.md` |
| `broll_plan_v1` | `broll_plan` | `swarm make --ids` | o que mostrar e o que buscar em cada ponto de B-roll (os tempos vêm do código); 1 chamada por clipe |
| `creator_v3` | `creator` | `swarm post` | pacote de postagem: 3 títulos, `caption_short`, `youtube_description`, `keywords`, `hashtags`, `cta_question`; modo só postagem; validado por `agentes/seo.py` |
| `visual_planner_v1` | `visual_plan` | `swarm visual-plan` | plano `visual_plan/1` da receita `advanced-papel`; vocabulário do motor e exemplos entram pela mensagem do usuário |
| `interlude_planner_v1`, `interlude_designer_v1`, `interlude_critic_v1` | `interlude_plan`, `interlude_design`, `interlude_critic` | `swarm interludes` | planejador, designer (template `interlude-template/1`) e crítica de visão dos interlúdios com tipos novos |
| `visual_check_v1` | `vision_check` | `swarm visual`, `swarm make --visual` | ~10 quadros JPEG de um clipe renderizado a um modelo com visão |
| `fx_selector_v1` | (cliente direto) | `clippia swarm-fx` (camada de intenção de efeitos) | escolhe efeitos por clipe |
| `dur_rule_v2` | (trecho compartilhado) | `prompt_store` | regra de duração única (`{DUR_RULE}`) |
| `moments_v1` | (método LLM manual) | `clippia llm-prepare` (`factories/moments/llm.py`) | seleção de momentos fora do swarm; placeholder `{T_MIN}` |
| `ping_v1`, `smoke_v1` | `ping`, `smoke` | `llm-ping`, `llm-task-smoke` | verificações de conexão e de modelo |

Regra de saída: a IA devolve IDs de unidade e frases `say` literais, nunca segundos; o código resolve os tempos e valida tudo.
`_archive/`: `episode_map_v1/v2`, `moment_finder_v1/v2/v3`, `critic_v1/v2/v3`, `arbiter_v1/v2/v3`, `creator_v1/v2`, `dur_rule_v1` (substituídos ou sem leitor depois do swarm v4).
