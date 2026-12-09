# Gates — Biblioteca de efeitos, caminhos e aprovação

**PRD:** `docs/prds/effects-library/prd.md` · **Plano:** `docs/prds/effects-library/plano-implementacao.md`
Cada gate é objetivo: um comando ou uma contagem, com critério de passa/falha. Uma fase só fecha com todos os itens em PASSA. Os gates GG valem em todas as fases.
Comandos: sempre `clippia <comando>` (nunca `py -3.12 ... app/run.py`). "Revisão Opus" = leitura do diff por revisor sem escrita. "Confirmação do usuário" = o usuário digita o comando com `--confirm`, ou dá o OK por escrito na sessão; nunca o agente sozinho.

## GG — globais

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| GG1 | Suíte verde | `clippia test` | 0 falhas e 0 erros; `skip` só os congelados na F0 |
| GG2 | Golden das receitas intacto (até a F8) | `test_render_snapshots` | byte-idêntico; nenhum arquivo de `app/tests/golden/recipes/` mudou, exceto os criados na F0 |
| GG3 | Camadas | `test_arquitetura.py` | `effects` não importa `factories.edit`, `factories.motion` nem `cli`; `core/cliplayout.py` não importa `factories` |
| GG4 | Nada escrito fora do lugar | `git status` + listagem de `bruto/` e `content/` antes/depois | 0 arquivo novo ou alterado em `bruto/` e `content/` |
| GG5 | Sem conversão de tempo no efeito | `rg -n "speed" app/factories/effects/lib --glob "build.py"` | 0 |
| GG6 | Sem exceção engolida | `rg -n "except Exception" app/factories/effects app/core/cliplayout.py` | 0 |
| GG7 | Grafo atualizado | `graphify update .` | exit 0 |
| GG8 | Nenhuma flag muda diretório | `rg -n "\-\-(out|dir|dest)\b" app/factories app/cli` nos comandos novos | 0 nos comandos novos; caminhos só de `settings/*.yaml` |

| Requisito / objetivo | Fase | Gate |
|---|---|---|
| RF15 / O9 — receita genérica sem dado de campanha | F0 | G0.6 |
| RF14 / O10 — assets por episódio | P2 (escrita) + P4 (consolidação) | GP2.5, GP4.1-GP4.5 |
| RF17 / O12 — layout de clipe e porta única | P1 (leitura) + P2 (escrita) | GP1.1-GP1.6, GP2.1-GP2.4 |
| RF18 / O12 — migração reversível | P3 | GP3.1-GP3.10 |
| RF16 / O11 — registro de aprovação | R1 | GR.1-GR.7 |

G4.5 e G8.6 usam o id canônico (--clip C01/C23), não o caminho cortes/C01; depois da P3 a pasta é 001 Título e o parser resolve.

## G0 — Rede de proteção

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G0.1 | Toda receita tem golden | contagem de `*.filter.txt` × `recipe.json` | iguais (hoje 13) |
| G0.2 | Golden novo revisado | diff do `plus-hook-first` | OK do usuário no commit |
| G0.3 | Fixtures de estresse | 4 arquivos `_stress__*` | existem e comparam |
| G0.4 | Determinismo | 2 chamadas de `graph.build` | iguais |
| G0.5 | Cobertura de `graph.py` | `coverage` [H: instalado?] ou contagem manual de ramos | ≥ 90% das linhas; o resto listado |
| G0.6 | **Receita genérica sem dado de campanha** | `test_recipes_sem_campanha.py`: para toda receita **sem** `campanha`, `post.base_tags` vazio e nenhuma string (em qualquer campo) igual a um apelido de `settings/campaigns.yaml`, a uma hashtag conhecida (`#?fortnitecreative`, `#?uefn` e outras de campanha) ou a uma marca de `docs/planejamento/03_estilo/marcas_bloqueadas.json`; receita **com** `campanha` precisa ter apelido existente | 0 violações; o teste falha hoje em `podcasts/simple` (prova de que pega) e passa depois da correção |
| G0.7 | Correção não muda o filtro | GG2 | byte-idêntico |
| G0.8 | Falhas de base fechadas | `clippia test` + os 6 testes de `progresso.md` | 0 falhas/erros; exceção só com OK do usuário e registrada no `progresso.md` |

Nenhuma fase desta trilha roda em Cortes\ sem dry-run lido e --confirm do usuário; nada é apagado; toda operação tem diário e rollback.

## GP1 — Porta única de caminhos

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| GP1.1 | Parser | `test_cliplayout.py` | `C01`, `c1`, `1`, `001`, `001 X`, caminho absoluto da pasta e pasta legada `C01` resolvem para o mesmo clipe; 2 pastas com o mesmo número = ERRO `clipe_ambiguo`; pasta sem prefixo = ignorada com AVISO. `001 Título` e `001` resolvem para o mesmo n; o gerador nunca emite hífen. |
| GP1.2 | Nenhum caminho montado à mão | `rg -n "\.cortes /\|re\.fullmatch\(r\"C\\\\d\+\"\)" app/factories app/core` fora de `core/cliplayout.py` | 0 |
| GP1.3 | Os dois layouts | fixture com 1 clipe legado + 1 novo nos testes de `render --dry`, `clip-score`, `swarm-post`, `clip-audit`, `track`, `moments`, `status`, `download-asset`, pré-voo | todos passam nos dois |
| GP1.4 | `safe_title` | casos: `Benavidez: Why Train At 3 AM?`, `CON`, título de 200 caracteres, emoji, acento, ponto final | nomes válidos no Windows, ≤ 60 no título, sem `<>:"/\|?*`, sem ponto/espaço final, reservado com `_` |
| GP1.5 | Orçamento de caminho | caminho previsto do maior artefato com a raiz real mais longa de `settings/campaigns.yaml` | ≤ 240 |
| GP1.6 | Comportamento legado intacto | GG2 + suíte | idêntico |

## GP2 — Escrita nova

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| GP2.1 | Clipe novo no layout novo | `render` numa fixture | pasta `NNN Título`, `_fontes/a/` com os nomes fixos e `saida.json`; raiz com `<receita>.mp4`, `.md`, `post.md` |
| GP2.2 | Letra única por clipe | renders de 2 receitas no mesmo clipe | letras diferentes; nenhum arquivo sobrescrito |
| GP2.3 | Promoção | render novo sem aprovação | a nova vai para a raiz; a anterior volta para `_fontes/<v>/` com sha1 igual |
| GP2.4 | Pasta congela | mudar `title` e renderizar de novo | o nome da pasta não muda |
| GP2.5 | Asset por episódio | `download-asset` numa fixture | arquivo em `assets/<ep>/broll/`, sidecar e folha em `_manifest/`, id `asset:<sha1[:12]>` no manifesto |
| GP2.6 | Sons importados | `assets-check` | os 19 do media-use com `licenca: livre`, `fonte` preenchida; `ia_gerado: null` bloqueia até revisão |

## GP3 — Migração dos clipes **[dados do usuário]**

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| GP3.1 | Dry-run não escreve | hash de todos os arquivos de `Cortes\<campanha>` e `.clippia/` antes e depois | idênticos |
| GP3.2 | Dry-run idempotente | 2 dry-runs seguidos | mesmo sha1 de plano |
| GP3.3 | Aplicação exige o plano lido | `--apply` sem `--confirm` ou com sha1 diferente | recusa, 0 escrita |
| GP3.4 | Nenhum arquivo perdido | contagem e sha1 por clipe, antes × depois (diário) | mesma contagem; todo sha1 de antes aparece depois (exceto JSON reescrito, cujo original está em `.clippia/migracoes/<ts>/originais/` com o sha1 de antes) |
| GP3.5 | Reversível | `--rollback <ts>` na fixture e depois um `--apply` de novo | depois do rollback, árvore e sha1 idênticos ao original; reaplicar dá o mesmo plano |
| GP3.6 | Nenhum caminho velho em JSON | `rg` por `cortes[\\/]C\d+[\\/]` nos JSONs da campanha migrada | 0 (os que apontam para fora do clipe não contam) |
| GP3.7 | Órfãos preservados | arquivos fora do mapa | todos em `_fontes/_nao-classificados/` com o caminho relativo original |
| GP3.8 | Falha no meio | fixture com arquivo travado (handle aberto) | para no clipe, diário consistente, rodar de novo termina sem duplicar |
| GP3.9 | O usuário abre as pastas | depois da migração real, `clippia status --campaign C` e o pré-voo de 1 clipe por campanha | todas as pastas resolvem; `preflight.md` gerado no lugar novo; 0 ERRO novo de caminho |
| GP3.10 | Confirmação por campanha | registro do comando com `--confirm` | 1 confirmação do usuário por campanha migrada |

## GP4 — Assets por episódio **[dados do usuário]**

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| GP4.1 | Dry-run/idempotência/confirm/rollback | os mesmos testes de GP3.1-3.5 aplicados ao `assets-migrate` | passam |
| GP4.2 | Vínculo preservado | todo `clip.json` (inclusive as versões congeladas) resolve cada B-roll | 0 `fx_asset_ausente` |
| GP4.3 | Sem duplicata | sha1 repetido dentro da campanha | 0 em `assets/`; as cópias extras em `_fontes/_nao-classificados/` |
| GP4.4 | Sem vazamento | resolução de um id que só existe em outra campanha | ERRO `fx_asset_outra_campanha` |
| GP4.5 | Revisão reaproveitada | asset usado em 2 clipes | 1 sidecar, `usado_em` com os 2 |

## GP5 — Remoção do legado

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| GP5.1 | Nada no legado | `cortes-migrate --check` e `assets-migrate --check` [H: comando a definir; o PRD só nomeia cortes-migrate --check] em todas as campanhas | 0 |
| GP5.2 | Tempo de transição | log de render | ≥ 2 semanas sem escrita no legado |
| GP5.3 | Código legado removido | `rg` pelos ramos `layout_of == "legado"` | 0; data registrada no `ARCHITECTURE.md` |

## GR — Registro de aprovação

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| GR.1 | Preso ao sha1 | re-render depois da aprovação | o estado vira `desatualizado` |
| GR.2 | Motivo obrigatório | `--estado rejeitado` sem `--motivo` | recusa |
| GR.3 | Postado derivado | saída com `status: posted` no `tracking.md` | `status` mostra `postado`; o `review.json` não tem o campo |
| GR.4 | Índice derivado | apagar `revisoes.jsonl` (fixture) e rodar `--reindex` | arquivo igual ao anterior |
| GR.5 | Rótulos para avaliação | fixture com aprovado, rejeitado por efeito, rejeitado por gancho e `faltou` | positivos, negativos difíceis, falsos negativos e exclusões conforme PRD §12.4 |
| GR.6 | Promoção ao aprovar | aprovar uma versão não promovida | ela vai para a raiz; a anterior volta para `_fontes/<v>/` |
| GR.7 | A IA não aprova | revisão Opus do diff e dos logs da sessão | nenhum `clip-review`/`gatilhos-approve` rodado por agente; a regra proposta para o `AGENTS.md` está no PR, aguardando o OK |

## G1-G8 — Efeitos

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G1.1 | Registro imutável | atribuição em `registry.effects[...]` | `TypeError` |
| G1.2 | Overlay de sessão não vaza | 2 instâncias | o tipo de sessão só aparece em uma |
| G1.3 | `slots.json` = ordem atual | teste com a sequência de `graph.py:291-375` | iguais |
| G1.4 | `expr.py` movido sem mudança | GG2 | idêntico |
| G2.1 | loudnorm nos 3 modos | golden gerado antes com a função antiga | iguais |
| G2.2 | `audio_plan` | golden da F0 | igual |
| G2.3 | `graph.py` sem `loudnorm=` | `rg` | 0 |
| G3.1 | Zoom com e sem `amount` | GG2 | idêntico |
| G3.2 | Otimização do split | fixture `amount == 0` | `crop=` antes de `scale=` em `[vtop]` |
| G3.3 | Modifier sem host | instância isolada | `fx_modifier_sem_host` |
| G4.1 | Áudio idêntico | GG2 + `audio_plan` | idêntico |
| G4.2 | Sons por id | os 10 `synth:` com o mesmo `DB` de `sfx_bus` | iguais |
| G4.3 | Som desconhecido **visível** | falha plantada `{"som": "boom_inexistente"}` | AVISO `fx_som_desconhecido` em `info.warnings` (D13, até a F7) |
| G4.4 | Varredura real | `clippia effects validate --sounds --scan-clips` em todas as campanhas | relatório gerado; a contagem entra no G7.6 |
| G4.5 | Volume final igual | render real do --clip C01 (id canônico) `simple-plus` antes/depois (só com OK do usuário) | \|ΔI\| ≤ 0,05 LU e \|ΔTP\| ≤ 0,05 dB |
| G5.1 | B-roll idêntico | `_stress__speed115_broll_music_sfx` + `simple/plus` | idêntico (inclui a posição do swoosh no `amix`) |
| G5.2 | Regras fora do motor | `rg "2.0 \+ 0.05\|só no layout standard"` em `graph.py`/`render.py` | 0 |
| G5.3 | Mesmos códigos no pré-voo | testes existentes de pré-voo | mesmos códigos e níveis |
| G5.4 | Alocador | instâncias embaralhadas | `inputs` idênticos |
| G6.1 | Catálogo válido | `clippia effects validate --all --json` | `erros == 0` |
| G6.2 | Semântica completa | código `fx_sem_semantica` | 0; todo `ai_selectable` com `intent`, `llm_summary`, `use_when` ≥ 2, `avoid_when` ≥ 2, `examples` ≥ 2, `counter_examples` ≥ 1, `typical_dur_s`, `density`, `triggers.detectors` ≥ 1 |
| G6.3 | Gatilho só por tipo | `effect.json` com lista de termos em `triggers` | 0 (detector desconhecido = `fx_detector`) |
| G6.4 | Sem drift | validação cruzada | 0 `fx_semantica_divergente` |
| G6.5 | Índice barato | `clippia effects index --check` | ≤ 6.000 caracteres, ≤ 160 por linha, ≤ 40 linhas |
| G6.6 | Detalhe barato | `effects show <id> --llm` | ≤ 2.500 caracteres cada |
| G6.7 | Índice fresco | teste | versionado = gerado |
| G6.8 | Exemplos sem problema de compliance | `core.compliance.text_findings` em `examples[].fala` | 0 |
| G6.9 | Schemas aceitam `effects[]` | `clippia validate` em todos os `clip.json` reais (nos dois layouts) | 0 ERRO novo |
| G7.1 | `simple/plus` via macro | GG2 | idêntico |
| G7.2 | Três macros com golden | `golden/effects/macro.*` | passam |
| G7.3 | Falhas plantadas | ciclo, profundidade 3, B-roll sobreposto, punch sob B-roll, 2 punch-ins a < 6 s, `when` inválido | código e nível esperados |
| G7.4 | Rastreabilidade | achado de filho | traz `origin.macro` |
| G7.5 | **Overlay duplo bloqueado (D14)** | receita sintética com `overlay.engine` + `interludes`; clipe com interlúdios numa receita com overlay próprio | ERRO `fx_overlay_duplo` no `recipe.load` e no pré-voo; nenhum render |
| G7.6 | **Som desconhecido vira ERRO (D13)** | varredura G4.4 | 0 desconhecidos em todas as campanhas → o nível passa a ERRO e o teste da falha plantada espera ERRO; se > 0, o gate **não** fecha até corrigir |
| G7.7 | Custo somado | `effects explain-order --recipe podcasts/simple/plus` | pilha e soma impressas; AVISO acima de 3 overlays simultâneos |
| G8.1 | Goldens idênticos | GG2 | sim |
| G8.2 | `graph.build` enxuto | linhas de `def build` | ≤ 40 |
| G8.3 | Efeito novo sem tocar `graph.py` | exercício com `video.overlay.vignette` (removido depois) | o diff não toca `graph.py` |
| G8.4 | Ponte motion coerente | `effect.json.params` × `CATALOG[tipo].meta.params` | 0 divergências nos 9 tipos |
| G8.5 | Catálogo não mutado | `rg "MI\.CATALOG\[.*\] =\|MI\.CATALOG\.pop" app/factories/agents` | 0 |
| G8.6 | HTML do advanced inalterado | sha1 do --clip C23 (id canônico) (`bcef3e5b...`) | igual |

## G9 — Intenção e gatilhos por campanha

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G9.1 | **Sem gatilhos, nada dispara** | campanha sintética sem `documentos/gatilhos.yaml` | 0 candidatos semânticos; `fx_sem_gatilhos` no pré-voo; nenhuma busca com "boxing" ou "Benavidez" |
| G9.2 | **Nenhum dado de campanha em `app/`** | `rg -n "Benavidez\|boxing\|hyperbaric" app/factories app/core --glob "!tests/**"` e ausência de `broll_lexico.json` | 0 |
| G9.3 | Gatilhos só por comando do usuário | `gatilhos-draft` escreve só em `.clippia/runs/`; `gatilhos-approve` sem `--replace` não sobrescreve | verificado por teste |
| G9.4 | Migração do léxico legado | `gatilhos-draft --from-legacy` para `david-benavidez` | rascunho com os 24 eventos, a stoplist e o convidado; aprovado pelo usuário antes de apagar o arquivo do `app/` |
| G9.5 | A IA nunca devolve segundos | resposta com tempo numérico | rejeitada (`fx_segundos`) |
| G9.6 | Alucinação após validação | `effects eval` | 0 |
| G9.7 | Alucinação antes da validação | `effects eval` | ≤ 5% |
| G9.8 | Rascunho passa pelo pré-voo | `swarm-fx` | `preflight.md` gravado; render não chamado |
| G9.9 | Só `:free` | config do agente | todo id termina em `:free` |
| G9.10 | Custo por clipe | log | ≤ 2 requisições (+1 reparo); passo 1 ≤ 1.500 tokens (PRD §9.4) e índice ≤ 6.000 caracteres (G6.5); passo 2 ≤ 2.500 caracteres [H: contador do OpenRouter] |
| G9.11 | Replay determinístico | resposta gravada | mesmo `clip-ai-draft.json` |

## G10 — Avaliação

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G10.1 | Conjunto representativo | rótulos de `clip-review/1` + conjunto cego | ≥ 60 clipes, ≥ 3 campanhas, nenhuma > 50%, ≥ 20 trechos cegos anotados do zero |
| G10.2 | Precisão (B-roll) | `effects eval` | ≥ 0,80 |
| G10.3 | Cobertura (B-roll) | idem | ≥ 0,60 |
| G10.4 | LLM melhor que só detectores | F1 do LLM − F1 da linha de base | ≥ +0,05 sem queda de precisão |
| G10.5 | Por campanha | métricas separadas | nenhuma campanha < 0,65 de precisão |
| G10.6 | Conjunto cego separado | teste de sobreposição de texto entre o conjunto cego e `semantics.examples`/prompt | 0 sobreposição |
| G10.7 | Pré-voo dos rascunhos | 20 rascunhos reais | ≤ 10% com ERRO `fx_*` |
| G10.8 | Keep rate | `review.json` + diff rascunho × final | ≥ 0,60 (recalibrar após 20 clipes) |
| G10.9 | Decisão de LAB | usuário | sai de `lab` só com OK explícito; postagem segue a regra da Reach |

## G-H — Gates globais das fases H0–H6 (protocolo de orquestração)

Valem para toda fase, além dos gates específicos dela. O orquestrador executa; o subagente não se autoaprova.

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G-LIMPO | Checkout limpo | `git status --porcelain` + `git worktree add` temporário do HEAD e suíte completa lá (PYTHONUTF8=1) | árvore limpa (só exceções justificadas por escrito); 0 failed/0 errors; única falha ambiental aceitável: `test_assets_migrate::test_check_asset_in_other_campaigns` |
| G-COMPORTA | Comportamento medido | todo efeito/mudança de áudio ou vídeo tem teste que executa ffmpeg em sinal sintético (lavfi) e mede com ffprobe/astats/volumedetect/frame hash | som no tempo e ganho certos, voz intacta, overlay nos quadros esperados; validar só a sintaxe do grafo não conta |
| G-INDEP | Revisor independente | subagente Opus, prompt novo, só leitura, sem o relato do implementador; veredito por achado | todos OK/OK com ressalva justificada; NÃO RESOLVE ou REGRESSÃO bloqueia a fase |
| G-FONTE | Fonte única | teste que prova que pré-voo e render (ou duas camadas) leem o mesmo dado e obtêm o mesmo resultado | mesmo resultado nas duas camadas |
| G-GIT | Git íntegro | branch no repositório principal; `git status` limpo; sem worktree solto do opencode | merge/push/remoção só com OK explícito do usuário |
