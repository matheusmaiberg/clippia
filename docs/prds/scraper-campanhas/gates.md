# Gates — Scraper de campanhas (`app/scraper/`)

**PRD:** `docs/prds/scraper-campanhas/prd.md` · **Plano:** `docs/prds/scraper-campanhas/plano-implementacao.md`
Cada gate é objetivo: comando ou contagem, com critério de passa/falha. Uma fase só fecha com todos os itens em PASSA. Comandos: `clippia <comando>`.

## GG — globais (todas as fases)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| GG1 | Suíte verde | `clippia test` | 0 falhas e 0 erros |
| GG2 | Nada escrito fora do lugar | hash da árvore de `bruto/` e `content/` antes/depois | idênticos (exceto F5 com `--download`, só arquivos do diário) |
| GG3 | Grafo atualizado | `graphify update .` | exit 0 |
| GG4 | Nenhuma flag muda diretório | revisão dos comandos novos | caminhos só de `settings/*.yaml` + `Campaign.find` |
| GG5 | Segredo fora de artefato | grep do valor (fake nos testes) nos arquivos gerados | 0 ocorrências |
| GG6 | Docs/ICM coerentes | `python -I docs/planejamento/_tools/indice_check.py` + `links.py --graph` | ambos exit 0 |

## G0 — rede de proteção

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G0.1 | Fixture golden presente e sem segredo | `scraper/` nos goldens + grep de padrões de sessão | ≥1 snapshot da campanha-teste; 0 segredos |
| G0.2 | Decisão sobre `test_arquitetura` registrada | leitura do teste + exceção nomeada (ou passa direto) | Q6 respondida com evidência |

## G1 — ports/modelo/vault

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G1.1 | Replay determinístico | rodar o parser 2× sobre a fixture | `atual.json` byte-idêntico (mesmo sha1) |
| G1.2 | Vault append-only | 2 escritas no mesmo id | snapshot 1 com sha1 inalterado |

## G2 — collector + parser CR

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G2.1 | Campos do exemplo do PRD §7.3 | parse offline da fixture | payout/budget/hashtags/materiais/capa preenchidos e iguais à página |
| G2.2 | Warnings nomeados | casos grupo/match e locale pt-BR nos testes | `warnings[]` contém os códigos esperados |

## G3 — writers + CLI

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G3.1 | Mescla idempotente | rodar o writer 2× na campanha-teste (cópia) | `campanha.json`/`fontes.yaml` iguais no sha1 da 2ª execução (fora `atualizado_em` documentado) |
| G3.2 | Não sobrescreve curado | `REGRAS.md` sem cabeçalho `Gerado:` | sai `REGRAS.scraper.md` + aviso; original intacto |
| G3.3 | Dry-run não escreve | hash da campanha antes/depois de `--dry-run` | idênticos |

## G4 — briefs/episódios

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G4.1 | Episódio da campanha-teste detectado | fixture do brief | `video_id` = o do `REGRAS.md` manual |
| G4.2 | Sem invenção | texto sem link nos testes | `episodes: []` + warning, 0 episódio fantasma |

## G5 — download [dados do usuário]

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G5.1 | Dry-run não escreve | hash antes/depois | idênticos |
| G5.2 | Dry-run idempotente | 2 execuções | mesmo sha1 de plano nos 2 diários |
| G5.3 | Aplicação exige o plano lido | `--apply` sem/`--confirm` errado | recusa, 0 escrita |
| G5.4 | Nenhum arquivo perdido | contagem + sha1 antes/depois | iguais, exceto arquivos novos do plano |
| G5.5 | Reversível | `--rollback` + reaplicar | árvore volta à anterior; reaplicação gera o mesmo plano |
| G5.6 | Falha no meio não duplica | download interrompido simulado | retomada pula o que já baixou (sha1 confere) |

## G6 — canais + arte do Windows

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G6.1 | Sugestão de canais sem escrever `postiz` | fixture Postiz → relatório | `channels.suggested` correto; `campanha.json` sem chave `postiz` nova |
| G6.2 | Ícone gerado | abrir `folder.ico` | múltiplos tamanhos, maior = 256px; `desktop.ini` presente na raiz |
| G6.3 | Capa baixada em alta | dimensões do arquivo | largura ≥ 640px e sha1 registrado no run |

## G7 — Trilha B (ICM), por fatia

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G7.1 | Fatia íntegra | diff do texto movido vs. original | 100% das linhas da seção no doc novo; monolito só com ponteiro |
| G7.2 | Índice/links verdes | GG6 | exit 0 nos dois |
| G7.3 | Roteador aponta pro lar novo | grep da seção nos `AGENTS.md` | 0 ponteiro primário pro monolito na fatia movida |

## G8 — credenciais Bitwarden

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G8.1 | Segredo fake não vaza | teste com valor sentinela; grep nos artefatos | 0 ocorrências (GG5) |
| G8.2 | Travado ⇒ handoff | simular `bw` sem sessão | outcome = handoff sinalizado; 0 tentativas de login com senha |

## G9 — envios/métricas

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G9.1 | Coleta da página Envios | fixture → jsonl | linhas com views/status/`origin` corretos |
| G9.2 | Print arquivado como evidência | intake de fixture | png copiado p/ `cortes/C##/metricas/` + coleta `origin: print`; 0 OCR |
| G9.3 | MVR/engajamento calculados | fixture com valores conhecidos | `mvr_hit` e `engagement_pct` batem com o cálculo manual |

## G10 — prateleira + tick (F10)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G10.1 | Tick idempotente | 2 ticks sintéticos seguidos sobre a mesma listagem | mesmas pastas, mesmos motivos de filtro, `index.yaml` com sha1 estável |
| G10.2 | Cadeado e sessão | lock vivo + provider indisponível (fixtures) | run `skipped_*` registrado, 0 pasta tocada/morta |
| G10.3 | Filtro antes da pasta | listagem fixture com card abaixo do piso | 0 pasta criada; motivo contado no run |
| G10.4 | Nada de vídeo no tick | varredura de mp4 em `data/campaigns/` pós-run | 0 arquivos de vídeo |
| G10.5 | Índice derivado consistente | conferência índice × pastas vivas | 1 linha por pasta `candidata`/`pronta_para_promover`, campos do RF21 |

## G11 — promoção + expurgo (F11) [dados do usuário]

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G11.1 | Dry-run não escreve (promote e purge) | hash das árvores antes/depois | idênticos nos dois |
| G11.2 | Aplicação exige o plano lido | sem/errado `--confirm` | recusa, 0 escrita |
| G11.3 | Promoção sem perda | sha1 de cada arquivo origem×destino | todos conferem; pasta da prateleira removida só após conferir |
| G11.4 | Reversível (promoção) | `--rollback` + reaplicar | árvore idêntica à inicial; mesmo plano |
| G11.5 | Expurgo só do alvo certo | fixtures: rejeitada, encerrada 2×, aprovada, fora da raiz | apaga só as 2 primeiras, com tombstone; aprovada/fora intactas |
| G11.6 | Tombstone deduplica e ressuscita certo | tick seguinte à descoberta do mesmo id | sem orçamento maior: 0 pasta; com orçamento maior: pasta `resurrected` |
