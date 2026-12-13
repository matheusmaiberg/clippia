# Gates — Eficiência do workflow (rev. 6)

**PRD:** `docs/prds/workflow-eficiencia/prd.md` · **Plano:** `plano-implementacao.md` · **Plano vivo:** `workflow-vivo.md`
Cada fase fecha só com todos os itens **decididos** em PASSA. Comandos: `clippia <comando>`. Teste focado: `cd app; py -3.12 -X utf8 -m unittest discover -s tests -p "<arquivo>"`.
Rev. 4: sai o antigo G5 (`--preparar N`); entram G1 (caminho único até moments) e G2 (`make <ids>` + status pronto). Numeração acompanha as fases do plano rev. 4.
**Rev. 5 (correção de consistência):** (a) `gatilhos-draft` fora do `workflow run` — G1.6/G3.2 reescritos para valer também depois da F3; (b) gates dependentes de pergunta aberta são **condicionais** e marcados `[Qn]`: até a resposta ficam "pendente de decisão" e **não reprovam a fase** (G1.2-A/B ← Q9; G2.6-Q4 ← Q4; G1.7 ← Q10; G7 ← Q6); (c) G8.1 e G8.3 são proxies **[E]** informativos, não reprovam a F8; (d) novo G0.4 para o `--fases` do RF2/RF6 e tabela de cobertura RF↔gate no fim, com lacunas explícitas. **Rev. 6 (Q4/Q9/Q11 decididas):** G1.2-A (Q9=A) e G2.6-Q4 (Q4=sim) deixam de ser condicionais e **reprovam a fase**; G1.2-B (`--url` no `workflow run`) é **descartado** (não se aplica); Q11 decide a base (topo da pilha) e a ordem de merge #1→#2→#3→#4 — sem gate novo. Seguem condicionais: G1.7 ← Q10 e G7 ← Q6.

## GG — globais (toda fase)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| GG1 | Suíte verde | `clippia test` | 0 falhas, 0 erros; nº de testes ≥ baseline F0.1 |
| GG2 | Nada escrito fora do lugar | listar `bruto/`, `content/`, `documentos/` da campanha de teste antes/depois | 0 alteração (exceção: arquivo da fonte criado pelo `download-episode` pedido pelo usuário; `documentos/moments.md` pelo swarm) |
| GG3 | Grafo atualizado | `graphify update .` | exit 0 |
| GG4 | Testes sem rede/ffmpeg/LLM | revisão dos testes novos | 0 chamada real |
| GG5 | Travas humanas intactas | Grep em `app/` (sem `tests/`) por chamadas que **executem** `clip-review`, `gatilhos-approve`, `post-send --confirm`; `BLOQUEADOS` em `workflow/cli.py` | 0 execução; `BLOQUEADOS` com os 3 itens |
| GG6 | Caminhos travados | Grep por `add_argument("--out`/`"--dir`/`"--output` novos | 0 novos |
| GG7 | Sem segredo em log | Grep em `.cache/clippia/*.jsonl` novos por padrões de chave (`sk-`, `nvapi-`) | 0 |
| GG8 | Plano vivo atualizado | `workflow-vivo.md` | todo bug tocado na fase com status e teste que cobre |

## G0 — medir

| ID | Critério | Passa se |
|---|---|---|
| G0.1 | Baseline registrado | `progresso.md` com nº de testes e tabelas do `lead_time.py` (comandos e sessões) |
| G0.2 | `FIM` de erro com motivo | teste `TestFimComMotivo` passa; 1 comando real com erro (ex.: `clippia --compact clip-score --campaign sean-omalley --clip X99`) gera `FIM` com `motivo` e `argv` |
| G0.3 | Sessões medidas | `lead_time.py --sessoes` mostra a sessão de 2026-12-12 ~21:35–23:24 com 88 comandos e 42 erros |
| G0.4 | Minutos de máquina por fase (RF2/RF6) | `lead_time.py --fases` roda sem erro; **antes** da F1.4 pode imprimir tabela vazia (não reprova); **depois** da F1.4 lista as fases `workflow-fase` com `wall_s`>0 soma coerente |

## G1 — caminho único até moments (prioridade 1)

| ID | Critério | Passa se |
|---|---|---|
| G1.0 | Espaço no `workflow/` | `test_workflow.py` verde sem mudar asserts de comportamento; cada `workflow/*.py` ≤ 150 linhas e sem classes |
| G1.1 | WAV automático | WAV ausente + vídeo -> runner 1x com `-ac 1 -ar 16000`, escrita atômica; falha -> 0 `<ep>.wav` e 0 `.tmp`; WAV presente -> 0x; mensagem cita o episódio efetivo |
| G1.2 | Download sem `<URL>` — **núcleo decidido** (vale p/ Q9=A ou B) | sem URL resolvida -> erro acionável (nada de `<URL>` literal); arquivo existente -> 0 download |
| G1.2-A | `url:` em `fontes.yaml` **[DECIDIDA — Q9 = opção A, rev. 6]** | `url` em `fontes.yaml` -> Downloader recebe a URL e o nome da fonte |
| G1.2-B | `workflow run --url` **[DESCARTADO — Q9 = A decidida na rev. 6; não se aplica]** | — (sem flag `--url` no `workflow run`) |
| G1.3 | Fases por episódio, sem fantasma | `status` nunca sugere `units`; arquivo novo de outra live em `bruto/` não desatualiza a transcrição; swarm não pronto = **1** subprocesso; `--until pool` respeitado |
| G1.4 | Progresso e cronômetro | 1 `STEP workflow-fase` com `wall_s` e `rc` por execução; `_env()` com `PYTHONUNBUFFERED=1` |
| G1.5 | `--campaign` obrigatório | parser sem `--campaign` -> erro do argparse |
| G1.6 | Campanha do zero em 1 comando | `TestCaminhoAteMoments`: 1 `cmd_run` -> `moments.md` existe, 3 subprocessos na ordem download/transcribe/swarm; 2ª chamada -> 0 subprocesso. Vale também depois da F3: `gatilhos-draft` não é fase do run (G3.2), logo não há subprocesso de checagem escondido. Fixture conforme a Q9 decidida (opção A: `url:` em `fontes.yaml`) |
| G1.7 | Prova real **[condicional — campanha escolhida pelo usuário, Q10]** | 1 campanha real de `fontes.yaml` até `moments.md` com **1** comando digitado; bugs achados registrados e fechados em `workflow-vivo.md`; tempos na tabela de cronômetro |

## G2 — `workflow make <ids>` + status com comando pronto (prioridade 2)

| ID | Critério | Passa se |
|---|---|---|
| G2.1 | Prova depois de pré-voo limpo | `proof_fn` 1x, `render_fn` 0x, status `aguardando_prova_visual` |
| G2.2 | Sem prova com ERRO | `proof_fn` 0x |
| G2.3 | `--render` ignora prova | `proof_fn` 0x, `render_fn` 1x |
| G2.4 | `make <ids>` | posicional e `--ids` dão o mesmo argv, com `--contact-sheet` e sem `--render`; `--render` sem `--contact-sheet`; sem ids -> erro |
| G2.5 | Próximo comando preenchido | depois de `moments`: `clippia workflow make --campaign <nome resolvido> --episode <ep> <ids>` + linha com os 8 primeiros ids na ordem do `moments.md`; nenhum `<URL>` |
| G2.6 | Gatilhos com `--run` preenchido — **núcleo decidido** | linha pendente/`próximo` com `--run <rascunho mais recente>` (nunca sem `--run`); `_seguro` recusa `gatilhos-approve` |
| G2.6-Q4 | Gatilhos não bloqueiam **[DECIDIDA — Q4 = sim, rev. 6]** | linha pendente não bloqueante; nunca é o `próximo`; `run`/`make` seguem sem `gatilhos.yaml` aprovado |
| G2.7 | Fases por clipe resumidas | `status` mostra uma linha `clipes: ...` em vez de estados por glob da campanha |

## G3 — gatilhos dentro das fases

| ID | Critério | Passa se |
|---|---|---|
| G3.1 | `gatilhos-draft` robusto | `--if-needed` com aprovado ou pendente: 0 LLM, 0 run novo; YAML inválido: 0 run novo; modelo fora do catálogo: erro antes de `complete`; `reasoning: off` no payload (teste com transporte falso) |
| G3.2 | Draft fora do run, aprovação humana | nenhuma fase `gatilhos_draft` no `fases.json`; `run` com `moments.md` pronta e sem `gatilhos.yaml` -> 0 `gatilhos-draft`, 0 `gatilhos-approve`, para na escolha de ids; 2ª chamada -> 0 subprocesso (compõe com G1.6) |

## G4 — pacote de revisão

| ID | Critério | Passa se |
|---|---|---|
| G4.1 | Ordem por risco | ERRO > falhou > AVISO/score > ok |
| G4.2 | Comandos só para o usuário | `--render` só com ids sem ERRO; `clip-review` com `<aprovado|rejeitado>` literal; nenhum `--estado aprovado` pronto; nenhum `--confirm` |
| G4.3 | Sem revisão repetida | `review.json` com mesmo `mp4_sha1` -> seção "Já revisados", sem comando |
| G4.4 | Gatilhos pendentes visíveis | sem `gatilhos.yaml` -> aviso no topo com o comando de aprovação |
| G4.5 | Status/make apontam o pacote | `cmd_status(...)["pacote"]` = `RESULTADO.md` mais recente do episódio |
| G4.6 | `clip-audit` dentro do make | render ok -> `audit_fn` 1x; sem render -> 0x; falha do audit não muda o status do clipe |

## G5 — cache do `make_ids`

| ID | Critério | Passa se |
|---|---|---|
| G5.1 | No-op não custa | 2ª execução: 0 `spec_fn`, 0 plano de B-roll, 0 `preflight_fn`, 0 `proof_fn`, 0 `render_fn`, 0 `score_fn` |
| G5.2 | Edição invalida | `clip.json` editado -> `preflight_fn` de novo |
| G5.3 | Falha não é cacheada | render falhou -> tentado de novo |

## G6 — assets

| ID | Critério | Passa se |
|---|---|---|
| G6.1 | Sem download repetido | URL equivalente + trecho ±tolerância + visual lido -> `fetch` 0x, `reutilizado: true` |
| G6.2 | Sem falso reúso | visual vazio ou start a 1 s -> baixa |
| G6.3 | Índice lê formato novo | `item.visual` sem sidecar -> termos no índice |
| G6.4 | Legado intacto | sidecar sem `item.visual` -> igual ao golden |

## G7 — transcrição (**condicional [Q6]** — sem o OK do usuário, fica "pendente de decisão" e não reprova nada)

| ID | Critério | Passa se |
|---|---|---|
| G7.1 | Benchmark isolado | só `transcricao/blocks_bench_*` criado; `transcricao/<ep>.*` inalterado (mtime) |
| G7.2 | Vencedor justificado | tabela com parede, x tempo real, similaridade ≥ 0,97 e nomes ≥ baseline |
| G7.3 | Troca segura | só com OK registrado; `fp` muda quando muda o modelo |

## G8 — fechamento

| ID | Critério | Passa se |
|---|---|---|
| G8.1 | Proxy de sessão **[E] — informativo, NÃO reprova a F8** | registrar `lead_time.py --sessoes`: duração da sessão e nº de comandos com erro por clipe aprovado. Referência (proxy honesto, não critério binário): ≤ 30 min e ≤ 5 erros. Desvio gera investigação registrada, não FAIL — a baseline ~109 min é soma [E] de janelas (§1.1 do PRD), não medida direta |
| G8.2 | Comandos digitados | de `fontes.yaml` até `moments.md`: 1 comando; de `moments.md` até MP4 revisável: 2 (`make <ids>`, `make <ids> --render`) + os do humano (`clip-review`, `gatilhos-approve` 1x por campanha) |
| G8.3 | Cronômetro humano **[E] — informativo, NÃO reprova a F8** | tabela de `workflow-vivo.md` preenchida pelo usuário (auto-reportada). Referência: ≤ 25 min por vídeo (≤ 15 em lote de 5). Se não preencher ou não bater, registrar "não medido"/onde ficou o tempo — sem reprovar a fase |

**Cobertura RF ↔ gate (rev. 6):**

| RF | Gates | Lacuna explícita |
|---|---|---|
| RF1 | G0.2 | — |
| RF2 | G0.1, G0.3; `--fases` em G0.4 | `--fases` só tem eventos reais depois da F1.4; antes disso G0.4 aceita tabela vazia (não reprova) |
| RF3 | G1.3, G1.6, G1.7 [Q10] | — |
| RF4 | G1.1 | — |
| RF5 | G1.2 (núcleo) + G1.2-A (Q9=A decidida, rev. 6) | G1.2-B descartado (sem `--url` no `workflow run`) |
| RF6 | G1.4; leitura em G0.4 | **parcial:** o teste cobre o evento `STEP` e o `_env()`, mas "progresso visível durante a transcrição real" só se confirma na prova real G1.7 [E] |
| RF7/RF8 | G2.1–G2.4 | — |
| RF9 | G2.5, G2.7; núcleo em G2.6; não bloqueio em G2.6-Q4 (Q4=sim decidida, rev. 6) | — |
| RF10 | G3.1, G3.2 | — (draft fora do run; sem fase a tolerar falha) |
| RF11 | G4.1–G4.6 | — |
| RF12 | G5.1–G5.3 | — |
| RF13 | G6.1–G6.4 | — |
| RF14 | G7.1–G7.3 [Q6] | inteiro condicional ao OK da Q6 |

Hotwords (ex-Q12/WV-13): **sem RF e sem gate** — fora de escopo (PRD §3/D12, rev. 5).
