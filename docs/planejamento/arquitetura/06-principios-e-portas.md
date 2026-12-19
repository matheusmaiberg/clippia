> Fonte original: `app/ARCHITECTURE.md` (seções "Princípios (valem para tudo que entrar aqui)"), movido em 2026-12-14 na Trilha B do PRD `docs/prds/scraper-campanhas/prd.md` (ver `../00_contexto/mapa-arquitetura.md`). Lar canônico a partir daqui; o monolito guarda só ponteiros.

## Princípios (valem para tudo que entrar aqui)
1. **Contratos em arquivo.** Estágios só conversam por JSON versionado (`schema: "x/1"`). Nenhum estágio importa outro estágio.
2. **IDs, nunca segundos.** Métodos de descoberta devolvem IDs de unidade; o código calcula os segundos (`core/contracts.py`).
3. **Determinístico e cacheado.** Chave = sha1(estágio, versão, sha1 das entradas, parâmetros). Mudou o código? Suba a `version`.
4. **Escrita atômica** (`.tmp` + rename); nada em `raw/`; nada apagado sem o usuário confirmar.
5. **Todo experimento é registrado** em `<campanha>/runs/registro.jsonl` com sha1 do script (o projeto não tem git). Caminhos novos
   são relativos à campanha; as linhas antigas (caminho absoluto de antes da mudança de pastas) ficam como histórico.
6. **Um avaliador só** para todos os métodos; o julgamento cego do usuário manda, o gabarito prata é só alarme.
7. **Performance:** CPU fraca (4 núcleos, sem GPU). Estágios baratos rodam em ms; os caros (transcrição, ffmpeg) são
   cacheados, retomáveis em blocos e nunca competem entre si (rodar em sequência, não em paralelo).
8. **O app não depende da profundidade das pastas.** `Campaign.find` acha a campanha pelo nome (ou sufixo do caminho) em qualquer
   nível sob `content/`; nome ambíguo é erro, nunca escolha silenciosa.
9. **Nome de artefato tem um dono (P2, PRD `workflow-desacoplado`).** Wrapper de fase do swarm = `<id>.phase.json` (`swarm_phase/2`); documento de domínio = nome do schema (`moments.json`, `moments/1`). Nunca coincidem; um `_files` que termina em `.phase.json` falha antes de gravar. Leitura: `core.atomicio.read_phase` (tenta `.phase.json`, depois `_fase.json`, depois o `.json` se parecer wrapper). Artefato derivado por versão: `_fontes/<v>/PENDENCIAS.md` (`pendencias/1` lógico, gerado no fim de `swarm make --ids` e regenerável por `clippia clip-pendencias --campaign <c> --clip <C##> [--version <v>] [--dry-run|--apply]` (Fase 2: 1 passada mecânica whitelist broll/camera/hook_payoff, dry-run antes de escrever; não renderiza, não decide câmera sozinho, hook só com sidecar autorizado); derivado de spec efetivo + broll.md + preflight/achados + receita/campanha + post; nunca fonte de verdade).
10. **Porta `factories/edit/api.py` para o swarm.** O swarm importa de `factories.edit` só `api` (reexporta `Timeline` e os módulos `advanced, broll_plan, camera, montar, people, post, preflight, recipe, render, resolve, scorecard`; sem `def`/`class`, ≤ 40 linhas; guarda em `test_arquitetura`). A regra vale só swarm -> edit; as 65 violações de "factory só importa `api`/`contracts`" em outras factories (assets, audit, vision, status, effects.core, moments, motion, sources, transcribe...) ficam fora do escopo.

### Orquestrador `clippia workflow` (`factories/workflow/`)
Entrada única do fluxo; só chama `clippia <cmd>` por subprocesso (não importa outra factory). `fases.json` (dado) lista 15 fases com `precisa`/`gera`/`manual`; pronta = todo `gera` existe e não é mais velho que o `precisa` (fases do swarm só contam o run cujo `run.json` tem o MESMO `episode`).
- `workflow status`: pronta/falta/manual por fase e o próximo comando exato. `workflow run [--until FASE]`: executa as não prontas e não manuais; para na primeira manual ou falha. `workflow phase <nome>`. `workflow make --ids m101,m203 [--render]` (`swarm make`; render só com `--render`).
- Fases MANUAIS (só imprimem o comando): download (precisa da URL), gatilhos, clip_json/broll/preflight (escolha de ids), render, review, post. `clip-review`, `gatilhos-approve` e render sem `--render` são recusados no código (`BLOQUEADOS`).
- OCULTOS da `--help` (`OCULTOS` em `cli/main.py`; seguem registrados e funcionam): `download-episode, transcribe, units, align, clip, render`.

### Fontes de config (nenhuma flag muda caminho)
| O quê | Onde | Observação |
|---|---|---|
| Caminhos e nomes de pastas/arquivos | `settings/paths.yaml`, `naming.yaml`, `campaigns.yaml` | única forma de mudar um caminho é editar o YAML |
| Dimensionamento do swarm (fases, limites, capability) | `factories/agents/swarm/swarm.json` | schema `swarm/1` |
| Modelos por tarefa | `factories/agents/models/routing.json` | gerado/atualizado por `llm-models-refresh` |
| Formato visual do clipe | `factories/edit/recipes/**/recipe.json` | clip.json = conteúdo; receita = formato |
| Chaves de API | `.env` (nunca lido/impresso por agente) | provedor NVIDIA direto |
Exceção conhecida (decidida em 2026-12-10, ficam como estão, não tocam `runs/`): `campaign` `--output` (default `campaign.ics`, `factories/campaign/cli.py`) e `effects` `--output` (índice compacto, `factories/effects/cli.py`).
