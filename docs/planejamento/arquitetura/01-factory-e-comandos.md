> Fonte original: `app/ARCHITECTURE.md` (seções "Abertura" e "Convenção de factory (desacoplagem em 3 passos: TODOS FEITOS)"), movido em 2026-12-14 na Trilha B do PRD `docs/prds/scraper-campanhas/prd.md` (ver `../00_contexto/mapa-arquitetura.md`). Lar canônico a partir daqui; o monolito guarda só ponteiros.

# app — arquitetura

> **LEGADO EM USO (2026-12-14):** este monolito está sendo quebrado em documentos por tema em `docs/planejamento/arquitetura/` (Trilha B do PRD `scraper-campanhas`). Use-o enquanto a quebra não fecha; fato novo nasce no lar novo e aqui fica só o ponteiro. Mapa: `docs/planejamento/00_contexto/mapa-arquitetura.md`.

Fábrica de clipes reutilizável entre campanhas. **O `app/` é a casa de tudo**: não existe `scripts/`. Ferramenta nova nasce aqui como
**factory** (`app/factories/<nome>/` com `factory.json` contrato `factory/1` + `cli.py` com `register(sub)` + código) e vira comando do `app/run.py` sozinha (descoberta automática).
Primeira rodada (2026-11-30): descoberta de momentos **só por texto**, sem edição.

## Convenção de factory (desacoplagem em 3 passos: TODOS FEITOS)
- **Factory** = pasta `app/factories/<nome>/` com `factory.json` (contrato `factory/1`, definido e validado em `cli/factory_contract.py`), `cli.py` com
  `def register(sub)` e o código. Funções puras separadas da E/S, para testar sem modelo/rede.
  Campos de `factory.json`: `schema:"factory/1"`, `nome` (= nome da pasta), `camada`, `descricao`, `entradas`, `saidas`, `versao` e `comandos` (os subcomandos que o `register` cria).
- **Passo 1 (FEITO):** `scripts/` eliminado; `transcribe`, `cutout` e `words` viraram factories; `make_clip.py`/`rank_candidates.py` apagados.
- **Passo 2 (FEITO):** `run.py` fino -> `cli/main.py`; `cli/registry.py` DESCOBRE `factories/*/cli.py` (lista as pastas com `factory.json`, importa
  `factories.<nome>.cli`, chama `register(sub)`). Sem lista manual. Falha com mensagem clara se: pasta com `cli.py` sem `factory.json` (ou o inverso), JSON fora do
  contrato, dois comandos com o mesmo nome (o erro diz as duas factories), ou `register` criar comandos diferentes dos declarados em `comandos`.
  O antigo `factories/cli.py` de 600 linhas foi quebrado: cada `cmd_*` e seu subparser moraram na factory dona, sem mudar nome, argumento nem saída.
- **Passo 3 (FEITO):** `factories/core/` virou `app/core/`; os pacotes `editing/` e `factories/clipping/` viraram UMA factory, `factories/edit/` (motor + comandos + `recipes/` + `styles/`);
  `factories/moments/prompts/` virou `app/prompts/`. Shims removidos (`factories/cli.py`, reexport de `factories/reference/__init__.py`); não há mais caminho antigo.
  Prova: o `--help` de cada subcomando ficou byte-idêntico; só a ORDEM dos comandos no `--help` geral mudou (a pasta `clipping` virou `edit`, e a ordem é alfabética por factory:
  `cutout` agora vem antes de `clip`). `clip-score`, `words` e `render --preflight-only` deram o mesmo resultado; receitas, vendor do GSAP e o prompt têm sha1 idêntico ao de antes.
- **Dependências entre camadas (a lei):** `cli -> factories -> core`. O `core/` não importa `factories` nem `cli`; uma factory nunca importa o `cli.py` de outra (nem a camada `cli/`);
  importar código de domínio de outra factory (ex.: `factories.assets.manifest`) é permitido. Guardado por `tests/test_arquitetura.py` (varre os imports por AST, inclusive os preguiçosos).
  Consequência: `core.units_index.units_for` exige o estágio `units` já registrado; quem chama faz `from factories import stages  # noqa` (a CLI já importa todas as factories antes).
- **Adicionar uma factory nova (3 passos):** (1) criar `app/factories/<nome>/` (+ `__init__.py` se tiver código); (2) `factory.json` com os campos acima e a lista de `comandos`;
  (3) `cli.py` com `register(sub)` criando os subparsers (`sub.add_parser("comando")`; `core.cliargs.add_campaign_args(sp)` dá `--campaign/--episode`) e
  `sp.set_defaults(fn=cmd_x)`. Nada mais: o comando aparece em `app/run.py --help`.
- **Helpers compartilhados:** `core/units_index.units_for(c, episode)` (unidades cacheadas do episódio, usado por moments, eval, stages e edit) e `core/cliargs.add_campaign_args`.
  Ficam no `core/` para que nenhuma factory dependa da camada de CLI. `test` é comando do núcleo (`cli/main.py`).
- **Decisão `units`/`align`:** continuam na factory `stages/` (que guarda o código dos dois estágios); `stages/cli.py` registra os 2 comandos.
- **Onde vivem os dados:** prompts em `app/prompts/` (`<nome>_v<N>.md`; o método LLM manual usa `moments_v2.md`, carregado por `factories/moments/llm.py`; o `moments_v1.md` está congelado e só é lido para runs antigos); receitas em
  `app/factories/edit/recipes/<tipo>/<nome>/recipe.json`; estilos visuais e o GSAP embutido em `app/factories/motion/styles/` (`_vendor/gsap.min.js`); goldens de teste em `app/tests/golden/`.
- **Fase feita (swarm de IA, provedor padrão NVIDIA direto; hoje descrito em "Swarm v4" abaixo; `docs/planejamento/06_swarm/plano-openrouter-multifase.md`):** cada agente entra como factory em `app/factories/agents/<nome>/`
  (mesmo contrato `factory/1`) e seus prompts em `app/prompts/` (o `prompt_store` nasce lá). Nenhum prompt inline no código.

### Comandos por factory
| factory | comandos | código |
|---|---|---|
| `moments` | find, llm-prepare, llm-ingest, signals | `moments/cli.py` (+ `signals.py`: motor de áudio) |
| `eval` | eval, blind, score | `eval/cli.py` |
| `stages` | units, align | `stages/cli.py` |
| `assets` / `download` | assets-scan, assets-check, assets-find, assets-fetch / download-episode, download-asset | `assets/cli.py` / `download/` (porta `Downloader` + adaptador yt-dlp; episódio em `bruto/`, asset em `cortes/C##/assets/` com sidecar `video-meta/1` e folha de quadros) |
| `reference` | ref-add, ref-analyze, ref-style | `reference/cli.py` + `reference/reference.py` |
| `edit` | clip, render, seams, clip-score, clip-variants (`--init` gera template do spec vigente com payoff/1ºs pré-preenchidos; sem flag gera spec+preflight; `--render <id>`/`--promote <id>` explícitos, slot teste não promovido / versão canônica nova), post-build, post-check, post-seo (alias) | `edit/cli.py` (+ `helpers.py`: pré-voo e scorecard; o motor e os dados na mesma pasta) |
| `audit` | clip-audit | `audit/cli.py` + `audit/audit.py` (agrega pré-voo/score/spec em `errors/1`) |
| `transcribe` / `cutout` / `inspecao` | transcribe / cutout / words | `<nome>/cli.py` |
| `agents/models` | llm-models-refresh, llm-ping, prompts-check, llm-budget, llm-task-smoke | `factories/agents/models/` (grupo `agents`: subpasta = factory, módulo `factories.agents.<nome>`) |
| `agents/swarm` | swarm (run, status, approve, make, post, visual, visual-plan, replay, metrics, doctor) | `factories/agents/swarm/` (runner de fases, `swarm.json`, agentes em `agentes/`) |
| núcleo (`cli/main.py`) | test | sem factory |
