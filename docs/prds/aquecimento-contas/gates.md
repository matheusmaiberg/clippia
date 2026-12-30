# Gates — Aquecimento de contas (motor do scraper)

**PRD:** `docs/prds/aquecimento-contas/prd.md` · **Plano:** `docs/prds/aquecimento-contas/plano-implementacao.md`
Cada gate é objetivo: comando ou contagem, com critério de passa/falha. Uma fase só fecha com todos os itens em PASSA. Comandos: `clippia <comando>`.

## GG — globais (todas as fases)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| GG1 | Suíte verde | `clippia test` (ou `py -3.12 -m pytest -q` em `app/`) | 0 falhas |
| GG2 | Tick do CR intacto | testes `test_scraper*` focalizados | verdes, sem alteração de contadores do tick |
| GG3 | Grafo atualizado | `graphify update .` | exit 0 |
| GG4 | Nenhuma flag muda diretório | revisão dos subcomandos `warmup` | saídas só sob `data/warmup/` (de `settings/paths.yaml`/default do scraper), nunca flag |

## G0 — baseline

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G0.1 | Baseline do scraper verde antes de mexer | focalizados `test_scraper_config`, `test_tick` | 0 falhas |

## G1 — F1 (plano sem executor)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G1.1 | `plan` não escreve nem navega | hash de `data/warmup/` antes/depois + spy de sessão nos testes | idênticos; 0 instâncias de sessão |
| G1.2 | Plano determinístico por seed, tempos variam entre seeds | teste: mesma seed = sha1 igual; 2 seeds = dwells diferentes | PASSA nos dois |
| G1.3 | 80/20 e restrições RF3/RF4 valem em todo plano gerado | varredura nos testes (≥200 seeds) | 0 plano com ativa 1ª/colada, alvo repetido ou %passivo < config |
| G1.4 | Nenhum plano contém comentário | tipos de ação do plano | conjunto ⊆ {passivas, `like`, `follow`} |
| G1.5 | Config inválida = erro nomeado por campo | testes de loader (faixa invertida, conta sem trava, campo desconhecido) | `ScraperConfigError` nomeando o campo, 0 segredo ecoado |
| G1.6 | `status` responde sem browser | `clippia scraper warmup status --account kazlic-tiktok` com browse desconectado | imprime próximo horário/tetos/cooldowns, exit 0 |

## G2 — F2 (executor)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G2.1 | Conta errada/não exposta = 0 cliques | testes com fake (identidade divergente, zero candidatos, ambígua) | nenhum `click` registrado; erro nomeado |
| G2.2 | Anti-repetição | testes: alvo em cooldown fora do plano; já curtido/seguindo relido = pulado sem reclique | 0 recliques; motivo no log |
| G2.3 | `run` exige `--confirm` do plano lido | sem `--confirm`, sha1 errado, plano de outro dia | recusa nomeada, 0 navegação social |
| G2.4 | Parada no meio grava parcial | teste: fake levanta `sessao_bloqueada` na 3ª ação | run logado com 2 concluídas + parada nomeada; estado só com as 2 |
| G2.5 | Kill switch | `warmup.enabled: false` (e por conta) | `plan` recusa com `conta_desativada`/`warmup_desativado`, mostra no dry-run |
| G2.6 | ≥3 sessões reais limpas na 1ª conta | logs `warmup-run/1` (status ok, 0 `conta_errada` executada, 0 parada) | 3 runs `ok` consecutivos antes de habilitar a 2ª conta |

## G2b — F2b (comentários aprovados)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G2b.1 | Desligado por default | config real + `plan` sem flag | `comentarios.enabled: false`; plano sem tipo `comment` |
| G2b.2 | Sem aprovação, nunca digita | testes com fake: sem rascunho, pendente, rejeitado, expirado | 0 `type`/envio de comentário; slot vira passiva |
| G2b.3 | Hash é a trava do texto | teste: aprovar texto A, adulterar draft → `texto_sha1` diverge | executor recusa com `rascunho_divergente`, 0 envio |
| G2b.4 | Tetos de comentário | testes de planner/executor (2ª sessão/dia, cooldown de alvo) | máx. 1/sessão e 1/dia/conta; alvo em cooldown fora |
| G2b.5 | Reply restrito | teste: alvo é comentário comum (não criador/pinado) | ação pulada com motivo; reply em criador/pinado segue |
| G2b.6 | Contexto suficiente e saneado | pacote `warmup-comment-context/1` de fixture | contém legenda+comentários visíveis truncados; 0 cookie/segredo/URL token-like; sem contexto → `contexto_insuficiente`, sem rascunho |
| G2b.7 | Sem reenvio em dúvida | teste: fake não confirma o envio | exatamente 1 tentativa; run para com `confirmacao_duvidosa` |
| G2b.8 | OK explícito antes de ligar | registro no PRD (revisão) | OK anotado; sem OK, `enabled` segue `false` |

## G3 — F3 (cadência, condicional)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G3.1 | OK explícito do usuário antes de agendar/subir teto | registro no PRD (revisão) | OK anotado; sem OK, defaults da F2 intactos |
| G3.2 | Distribuição real de dwell/gap conferida | relatório do `status` sobre os logs | faixas novas justificadas pelos logs, nunca chutadas |
| G3.3 | Nenhum `conta_errada` executado desde a F2 | contagem nos logs | 0; qualquer ocorrência volta pra G2.6 |
