# Elicitação — campanha Emiru / Fortnite Creative (UEFN)

Data: 2026-12-02. Status: **aprovado pelo usuário** para execução em etapas pequenas, cada ajuste com commit próprio.

Objetivo: abrir uma campanha nova a partir das streams de 29/11 (Emiru e ExtraEmily), chegar ao primeiro corte de cada uma **sem OpenRouter e sem modelos free**, e montar a arquitetura ports-and-adapters em volta do que já existe — sem quebrar comandos nem goldens.

## Métodos aplicados

Três subagentes independentes, cada um com lentes da skill `/elicitacao`:

1. **Risco:** Red Team vs Blue Team, Identify Risks, Stakeholder Round Table.
2. **Fluxo:** Hindsight ("if only..."), Self-Consistency (3 caminhos), Escape Room.
3. **Arquitetura:** Analyze Logical Flow and Dependencies, YAGNI, Persona-Pattern Hybrid (Architect + Risk).

Todos rodaram `graphify query` antes de ler código. Nenhum comando LLM/OpenRouter foi executado.

## Problemas consolidados

**V** = verificado com arquivo:linha; **H** = hipótese.

| ID | Problema | Evidência | Tipo | Impacto |
|---|---|---|---|---|
| P1 | Dois MP4s em um `raw/` travam o render (`find_source` exige 1, mas já aceita `spec["source"]`) | `app/factories/edit/render.py:42-48` | V | G |
| P2 | `#DoubleCoverage` e checklist "exibir logo" vazam no `.md` lido pelo Reach | `app/factories/edit/post.py:88-93` | V | G |
| P3 | Receita copiada traz `fallback_q: fight/ring/boxing`, `sfx` e tags de boxe | `app/factories/edit/recipes/podcasts/split/recipe.json:51-59,109-111,126-130` | V | G |
| P4 | `REGRAS.md`, `exclusoes.json` e `t_min` da campanha são ignorados no caminho manual | `app/core/campaign_cfg.py:32-36,50`; `app/factories/moments/cli.py:51,148`; `app/factories/agents/swarm/agentes/evidence.py:36` | V | G |
| P5 | Render exige watermark e o briefing proíbe qualquer logo; PNG 1×1 pode virar quadro opaco | `app/factories/edit/render.py:405-407`; `app/factories/edit/graph.py:140-143` | V | G |
| P6 | Sem `cameras.json`, gate de logo não checa nada; rótulos de falante são `BRIGGS/ZACH` | `app/factories/edit/camera.py:125-126`; `app/factories/edit/preflight.py:30,136-140`; `app/factories/edit/scorecard.py:22` | V | G |
| P7 | Defaults de Briggs: `--campaign shannon-briggs`, `--t-min 434`, `--tags boxing`, `--recipe standard` | `app/core/cliargs.py:4`; `app/factories/moments/cli.py:148`; `app/factories/edit/cli.py:163,169` | V | M |
| P8 | Cache de Whisper por índice de bloco; `--tag` não isola o episódio dentro da campanha | `app/factories/transcribe/transcribe.py:128,147-153`; `app/factories/transcribe/cli.py:23` | V | M |
| P9 | `gaming/split` gera `split.mp4` e colide com a receita de podcast no mesmo `C##` | `app/core/naming.py:19-21,35-36` | V | M |
| P10 | Trava de render não reconhece `clippia`; dois renders paralelos competem em 4 núcleos | `app/factories/agents/swarm/make.py:206-214`; `app/factories/transcribe/cli.py:49` | V | G |
| P11 | Base de tempo congelada: Emily começa 30 s antes do capítulo Fortnite, Emiru 201 s depois | `yt-dlp --dump-single-json`: 15.071 s e 20.042 s | V | M |
| P12 | `clip-score` aplica metas de podcast esportivo (WPM 160–330, 20–45 s) | `docs/estilo/metas.json:13,15` | V | M |
| P13 | MVR 10k e prazo de 30 min não têm artefato de registro | ausente em `app/` e `content/` | H | G |

## Soluções (80/20)

1. **Um `PolicyProvider` em `core/`** — o único port novo. A arquitetura já é ports-and-adapters por acidente (`Store` = `core/atomicio.py`, `StageCache` = `core/stage.py`, `Transcriber` = `factories/transcribe`, `Finder` = `factories/moments/heuristic.py`, `Renderer` = `factories/edit/render.py`, `RecipeSource` = `factories/edit/recipe.py`). `core/paths.py` é value object/finder, **não** é Store.
2. **Uma campanha com `source` explícito** por clipe (decisão do usuário), um `raw/` com os dois VODs, episódios com nomes distintos e offsets congelados.
3. **`gaming/split-uefn`**: cópia parametrizada do `split`, sem `fallback_q` de boxe, sem `sfx` herdado, `base_tags` vazio, `marca_dagua: "nenhuma"` (sem gambiarra de pixel opaco).
4. **`post.md` e pré-voo movidos a dados da campanha**: checklist, hashtags, regras, faixas proibidas e falantes vêm da policy.
5. **Cache de blocos por fingerprint** (wav + modelo + hotwords + bloco) e **isolamento por episódio**; renders serializados.

## Plano ordenado (1 commit por ajuste)

| # | Ajuste | Arquivo | Commit |
|---|---|---|---|
| 1 | Registro da elicitação | `docs/planejamento/elicitacao-campanha-emiru.md` | `docs: ...` |
| 2 | Pastas e regras da campanha (local, gitignored) | `content/streams/Emiru/campanhas/fortnite-creative/` | nenhum |
| 3 | Testes de caracterização dos defaults | `app/tests/test_campaign_policy.py` | `test: ...` |
| 4 | `core/policy.py` + delegates | `app/core/policy.py`, `campaign_cfg.py`, `compliance.py` | `feat(core): ...` |
| 5 | `find` com `t_min` da policy | `app/factories/moments/cli.py` | `fix(moments): ...` |
| 6 | `post.md`/hashtags/checklist por policy | `app/factories/edit/post.py` | `fix(edit): ...` |
| 7 | `marca_dagua="nenhuma"` no render | `app/factories/edit/render.py` | `fix(edit): ...` |
| 8 | Pré-voo lê regras/faixas/falantes da campanha | `app/factories/edit/helpers.py`, `preflight.py` | `fix(preflight): ...` |
| 9 | Cache de blocos por fingerprint + `--source` no clip | `app/factories/transcribe/`, `app/factories/edit/cli.py` | `fix: ...` |
| 10 | Receita `gaming/split-uefn` | `app/factories/edit/recipes/gaming/split-uefn/recipe.json` | `feat(recipes): ...` |
| 11 | Dois cortes manuais (sem LLM), pré-voo, render serial, score | `content/.../cuts/C01, C02/` | nenhum |
| 12 | Artefato MVR/30 min | `docs/planejamento/` | `docs: ...` |

Decisões do usuário: janela de ~2h por criadora em blocos de 30 min; uma pasta só com `source` explícito; aprovação do plano completo.

## Ficou de fora (YAGNI)

Factory nova/comando `campanha-init`, `policy.json` separado, port unificado `Finder` (contratos incompatíveis com swarm), port `Selector`, fake `Store`, port de watermark isolado, injeção de `LLMClient`, packs de estilo, mudança de `DEFAULT_CAMPAIGN` (quebraria todos os comandos existentes).

## Riscos de execução

- `core/` não pode importar `factories` (guarda em `app/tests/test_arquitetura.py:99-105`).
- `moments_v1.md` e `gsap.min.js` têm sha1 travado — não tocar.
- `post.make_md` tem dois chamadores (`edit/render.py:512`, `swarm/postpack.py:122`): parâmetro novo deve ser keyword-only com default.
- `render.render` e `helpers._preflight` também são chamados pelo swarm: mesmas regras de assinatura.
- Nunca apagar nada em `raw/`; mudanças de cache só em `.cache/`.
- Suas mudanças pendentes em `app/factories/motion/` e `docs/` não entram nestes commits.
