# PRD — ICM para economia de tokens (fechamento da reestruturação parcial)

**Arquivo:** `docs/prds/icm-economia-tokens-prd.md`
**Status:** F0-F5 executadas em 2026-12-06 (sem commit). Resultado: sessão 11.808 → 9.715 B; "renderizar clipe" 29.330 → 30.387 B (índice e seção nova de regras; 89.645 B antes do ICM); `links.py` 0 quebrados; `indice_check.py` OK; walk test (a)-(d) em ≤2 leituras após a entrada. Pendências em §11.
**Rodada 2 (2026-12-09):** `AGENTS.md` raiz 5.604 -> 2.827 B (alvo <= 3,5 KB); sessão do projeto (`CLAUDE.md` 586 + `AGENTS.md`) 6.190 -> 3.413 B. Cortado: §0/§4 duplicados das skills `/clippia` e `/clip-preflight` (ficou 1 linha + ponteiro), detalhe de §5 e variantes (lar: `app/ARCHITECTURE.md` "Regras de receita e decisões fixas", que ganhou o bullet "Regras comuns de receita": LUFS, Reach, foto, marca, clip-score). Adicionada a regra "IA nunca roda `clip-review`/`gatilhos-approve`". Roteador ganhou a linha da biblioteca de efeitos. `links.py` 0 quebrados; `indice_check.py` OK (572 linhas, índice regenerado); walk test: "renderizar clipe" = AGENTS -> roteador -> `04_edicao/CONTEXT.md`; "criar efeito" = AGENTS -> roteador -> `prd.resumo.md`.
**Objetivo:** todo agente frio chega ao arquivo certo lendo pouco: entrada pequena e estável, um lar por fato, números de linha que não envelhecem sem alguém perceber.
**Método:** ICM / skill `icm-architect` (github.com/RinDig/icm-architect, modo *Restructure*), aplicado sem mover a árvore.

## 1. Problema
1. `AGENTS.md` raiz (7,5 KB) é carregado em TODA sessão (via `CLAUDE.md`) e carrega conteúdo que não é roteamento: lista de variantes de receita, trava de B-roll, legado `content/`, decisões de LosslessCut/CapCut/atempo.
2. Fatos com dois lares: PRD unificado duplicado byte a byte (`docs/prds/` e `00_contexto/`); duração do clipe com 3 valores (20-45, 20-60, 25-60 s); destino `cuts/` antigo em `app/ARCHITECTURE.md` contra `cortes/` vigente.
3. `architecture.indice.md` aponta linhas do `ARCHITECTURE.md` (82 KB) à mão: a primeira edição no original desloca tudo e ninguém percebe.
4. Status de PRD defasado (face tracking "proposto", mas `track/1` está no código).

## 2. Baseline medido (2026-12-06, bytes de arquivo; tokens ≈ bytes/3,5 para PT-BR)
| Medida | Bytes | ~Tokens |
|---|---|---|
| Carregado em toda sessão: `CLAUDE.md` 584 + `AGENTS.md` 7.521 + `~/.claude/CLAUDE.md` 2.617 + `MEMORY.md` 1.086 | 11.808 | 3.400 |
| Tarefa "renderizar clipe" antes do ICM parcial (AGENTS + `ARCHITECTURE.md` inteiro) | 89.645 | 25.600 |
| Mesma tarefa com ICM parcial (AGENTS + roteador 5.169 + `04_edicao/CONTEXT.md` 4.164 + índice 5.817 + 3 seções 6.659) | 29.330 | 8.400 |
| Roteador `docs/planejamento/AGENTS.md` | 5.169 (58 linhas) | 1.500 |
| `links.py` (docs/planejamento) | 60 links, 0 quebrados | — |

Skills do projeto (só leitura, não editadas): `clippia` 8,1 KB, `clip-preflight` 6,2 KB, `estudo-de-referencia` 2,7 KB, `graphify` 53 KB (SKILL.md; 105 KB com referências). Só a descrição entra em toda sessão; o corpo, quando invocada.

## 3. Princípios do icm-architect aplicados
- **Invariante 2 — entrada pequena e estável:** `AGENTS.md` roteia e não guarda conteúdo (alvo ~60 linhas / ≤ ~5 KB). Aqui ele também carrega regras duras (§3/§4), que ficam: são o contrato de segurança do projeto (quebra deliberada, escrita aqui).
- **Invariante 8 / regra da biblioteca — um lar por fato, link vence cópia:** duplicata vira `git rm` + link; duração tem uma fonte (código).
- **Invariante 9 — índice gerado/checado por script, nunca confiado à mão:** o índice de linhas ganha um check que falha.
- **Invariante 7 — carregar só o que o passo precisa (< ~8k tokens por passo):** resumo/índice antes do original, `Read offset/limit`.
- **Restructure passo 4 — achar quem aponta antes de mover:** grep de referências antes do `git rm`; nada mais é movido.
- **Classificação catalog/contract/factory/product/dead** (§5) e **walk test** (§7) como critério de pronto.

## 4. Requisitos
- **R1** Uma cópia do PRD unificado: manter `docs/prds/unified-reformulation-prd.md`; `git rm` de `docs/planejamento/00_contexto/unified-reformulation-prd.md` só após hash idêntico; todo link/ponteiro vivo atualizado.
- **R2** `_archive/nome-prd.md` e `_inventory/ICM-1B-proposal.md` (e `ICM-1A-inventory.md`) ficam onde estão, marcados como histórico no roteador e no índice; nenhum caminho de tarefa passa por eles.
- **R3** `app/ARCHITECTURE.md`: cada `cuts/` avaliado no contexto — destino vigente vira `cortes/C##/`; prova histórica (C14/C22/C23, que de fato estão em `content/.../cuts/`) fica com marca "legado"; layouts antigos ganham aviso de legado.
- **R4** Status do PRD de face tracking reflete o código (v0+v1 feitos, v2 pendente), no próprio PRD e em `prds.resumo.md`.
- **R5** Duração oficial = código (`app/core/contracts.py::DUR_MIN/DUR_MAX`); docs vivos alinhados; inconsistência dentro do código vira risco, sem tocar código.
- **R6** `AGENTS.md` raiz ≤ ~5 KB; §3 e §4 intactos; §5 vira poucas regras duras + ponteiro; detalhes de §2 (legado `content/`) e §7 (LosslessCut/CapCut, atempo) movidos para `app/ARCHITECTURE.md`; nenhuma regra dura perdida.
- **R7** Script sem dependências em `docs/planejamento/_tools/` que falha (exit 1) se as faixas de linha do `architecture.indice.md` não batem com os cabeçalhos do `ARCHITECTURE.md`.
- **R8** Números de linha do `ARCHITECTURE.md` só no índice (um lar); roteador e `CONTEXT.md` citam a seção por nome.
- **R9** Roteador ≤ 60 linhas; `links.py` com 0 quebrados ao fim de cada fase.

## 5. Classificação (papéis ICM) dos arquivos tocados
| Arquivo | Papel | Ação |
|---|---|---|
| `AGENTS.md` raiz, `CLAUDE.md` | catalog (L0) | enxugar; `CLAUDE.md` já é ponteiro `@AGENTS.md` |
| `docs/planejamento/AGENTS.md` | catalog (L1) | registrar PRD, histórico, tirar números de linha |
| `00_contexto/architecture.indice.md`, `docs/prds/prds.resumo.md` | catalog (índice) | regenerar linhas; registrar PRD; status |
| `*/CONTEXT.md` (00, 01, 04) | contract (L2) | ponteiro do PRD; duração |
| `app/ARCHITECTURE.md` | factory (L3, referência estável) | `cuts/`→`cortes/` vigente; receber detalhes da raiz |
| `docs/prds/*.md` vigentes | factory (decisão) | status face tracking |
| `00_contexto/unified-reformulation-prd.md` | dead (duplicata) | `git rm` (R1) |
| `_archive/nome-prd.md`, `_inventory/ICM-1*.md` | dead/histórico | ficar; marcar (R2) |
| `docs/prds/face-tracking-99-plano.md`, `edit/title_overlay.py` | fora do escopo (de outro trabalho) | não tocar |

## 6. Fases (cada uma termina num check)
| Fase | Entrega | Check |
|---|---|---|
| F0 | este PRD + registro em `prds.resumo.md` e roteador | roteador ≤ 60 linhas; `links.py` 0 quebrados |
| F1 | R1 (dedupe PRD) | hash igual antes; `git grep` sem caminho antigo fora de histórico; `links.py` 0 |
| F2 | R2 (histórico marcado) | roteador e índice citam os 3 arquivos como histórico; nenhuma linha "Por Tarefa" aponta para eles |
| F3 | R3 + R4 + R7 + R8 (ARCHITECTURE, face tracking, script, índice) | `indice_check.py` exit 0; `cuts/` restante só em legado/histórico |
| F4 | R5 (duração) | `grep` por `20.?45`/`20.?60` nos docs vivos só sobra meta de estilo e histórico |
| F5 | R6 (AGENTS raiz) | ≤ ~5 KB; checklist regra-a-regra (§3, §4, §6 e as regras de §5) presente; `links.py` 0; walk test |

## 7. Métricas e walk test
- **Bytes/tokens por tarefa:** sessão (sempre carregado) e "renderizar clipe" (entrada → roteador → CONTEXT → índice → seções). Antes: §2. Depois: relatório final.
- **Walk test (agente frio):** (a) "renderizar clipe", (b) "extrair cortes", (c) "criar receita", (d) "rodar swarm": entrada + no máx. 2 leituras chegam ao contrato certo; nenhum passo lê arquivo > 40 KB inteiro; nenhuma rota passa por `_archive/`/`_inventory/`.
- **Saúde:** `links.py` 0 quebrados; `indice_check.py` exit 0.

## 8. Manutenção anti-envelhecimento
- `python -I docs/planejamento/_tools/indice_check.py`: confere (1) total de linhas do cabeçalho do índice; (2) faixas contíguas cobrindo 1..N; (3) cada início de faixa é um `## ` do original e todo `## ` abre uma faixa; (4) toda referência `l.N` dentro da tabela cai num cabeçalho; (5) faixas de "Leitura por tarefa" começam e terminam em limites de faixa. Falha imprime os cabeçalhos atuais (linha, KB) para regenerar.
- Regra: editou `app/ARCHITECTURE.md` → rodar `indice_check.py` no mesmo passo; se falhar, regenerar as linhas do índice. Número de linha só no índice (R8).
- Ao criar/arquivar PRD: atualizar `prds.resumo.md` no mesmo passo.

## 9. Riscos (encontrados nesta rodada; código NÃO alterado)
- **Caminhos quebrados no código após o ICM-1** (movimento `docs/estilo/` → `docs/planejamento/03_estilo/`): `app/factories/edit/cli.py:214` (`clip-score` lê `docs/estilo/metas.json`, que não existe), `app/factories/motion/ai_proof.py:31` (`marcas_bloqueadas.json`), `app/factories/reference/reference.py:24` (`guia-de-estilo.md`); `app/core/compliance.py:16` já usa o caminho novo. Risco alto para `clip-score`.
- **Duração inconsistente no código:** `core/contracts.py` 25-60 s; `factories/moments/mining.py:43` usa `DUR_MIN = 22.0`; `moments/cli.py` e `moments/heuristic.py` repetem 25.0/60.0 literais em vez de importar; meta de estilo `03_estilo/metas.json` `dur_s` 20-45 (só aviso).
- Strings de ajuda com `cuts/` no código (`agents/swarm/cli.py:570`) e nas skills (`clip-preflight` cita `cuts/C##`; `estudo-de-referencia` cita `docs/estilo/`).
- Redundância nas skills: `clippia/SKILL.md` §"Regras duras" repete AGENTS §2/§3 (dois lares); `graphify/SKILL.md` 53 KB é pesado quando invocado.
- `links.py` só valida links `[x](y)`, não caminhos em crase; referências em crase podem quebrar sem alarme.

## 10. Decisões
- **D1 Duração oficial = 25-60 s** (`core/contracts.py::DUR_MIN/DUR_MAX`, 60 s com prioridade). 20-45 s é meta de estilo do `clip-score` (aviso), não janela de corte.
- **D2** PRD unificado mora em `docs/prds/` (onde os PRDs moram; o próprio arquivo declara esse caminho).
- **D3** Regras duras ficam na entrada mesmo pesando bytes (segurança > economia).
- **D4** Histórico não se move (R2); só sai do caminho de leitura.

## 11. Pendências (fora deste escopo; pedem OK)
- Corrigir os caminhos `docs/estilo/` no código e unificar `DUR_MIN` (`mining.py`) — mudança de código.
- Atualizar skills `clip-preflight`/`estudo-de-referencia`/`clippia` (`cuts/`, `docs/estilo/`, regras repetidas).
- Estender `links.py` para caminhos em crase; ligar `indice_check.py` a um hook/CI.
- Skills (fora do escopo, sem permissão): `clippia/SKILL.md` §"Regras duras" e "Fluxo de uso" ainda repetem AGENTS (`content/.../raw`, `cuts/`); propor trocar por 1 linha + ponteiro para `AGENTS.md`. `clip-preflight` pode ganhar a regra "IA não roda clip-review/gatilhos-approve".
