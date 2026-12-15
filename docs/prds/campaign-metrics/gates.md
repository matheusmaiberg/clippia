# Gates — Algoritmo de boas campanhas (`metrics.yaml`)

**PRD:** `docs/prds/campaign-metrics/prd.md` · **Plano:** `docs/prds/campaign-metrics/plano-implementacao.md`
Cada gate é objetivo: comando ou contagem, com critério de passa/falha. Uma fase só fecha com todos os itens em PASSA. Comandos: `clippia <comando>`.

## GG — globais (todas as fases)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| GG1 | Suíte verde | `clippia test` | 0 falhas e 0 erros |
| GG2 | Nada escrito fora do lugar | listagem de `bruto/` e `content/` antes/depois | 0 alteração |
| GG3 | Grafo atualizado | `graphify update .` | exit 0 |
| GG4 | Nenhuma flag muda diretório | revisão dos comandos novos | caminhos só de `settings/*.yaml` |
| GG5 | Null ≠ zero | grep nos outputs dos testes: nenhum `subscore: 0` vindo de input ausente | ausente sempre aparece como `null` + warning nomeado (ver GM1.5/GM1.6) |

## GM1 — calculadora offline (M1)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| GM1.1 | Expected values do PRD §7.5 | `clippia test` (fixtures Ryan/Sean/Gurudev dos goldens) | Ryan 79,6 (cov. 82), Sean 72,0 (cov. 66), Gurudev 78,9 (cov. 65), cada um ±0,15; Sean com `gated: true` + `gate_cpm_abaixo_piso` |
| GM1.2 | Determinismo | rodar `compute`+`render_yaml` 2× sobre o mesmo bundle e comparar sha256 | sha256 idêntico nas 2 execuções |
| GM1.3 | Soma de pesos validada | config com pesos somando 99 (fixture) ao `load_config` | erro nomeado, exit ≠ 0, 0 arquivos escritos |
| GM1.4 | Âncoras e `on_missing` validados | config com `lo >= hi`; config com `on_missing: zero`/ausente | ambas rejeitadas com erro nomeado, 0 escrita |
| GM1.5 | Null ≠ zero (audiência) | fixtures §7.5 (audiência ausente nas 3) | `audiencia_canal: null` + `audience_missing` nas 3; nenhum subscore 0 derivado de ausência; totais batem com a dimensão **fora** do denominador (renormalizada) |
| GM1.6 | Null ≠ zero (plataforma parcial) | fixture placeholder ILUSTRATIVO YT250k/TikTok1,2M/IG800k/Twitch null | subscore 61,5 ±0,15; `audience_coverage: "3/4"`; warning `audience_missing:twitch`; Twitch `null` (não 0) no detalhe por plataforma |
| GM1.7 | Gates unitários | 1 fixture sintética por gate (status, restante 0/progresso 10000, CPM 50¢, fonte locked, cobertura <40) | cada uma `gated: true` com a flag certa; CPM = 100¢ exato **não** gatea |
| GM1.8 | Placeholder nunca vira dado | grep da fixture ILUSTRATIVO nos goldens/outputs reais | valores do placeholder só existem no teste marcado ILUSTRATIVO; 0 ocorrências em `settings/` e em qualquer `metrics.yaml` de campanha real |
| GM1.9 | Ausente renorm. (geral) | remover `top_clips`+`total_views` do Sean (fixture) | `esforco_primeiro_payout: null`, denominador encolhe, warning `ausente:esforco_primeiro_payout`; score ≠ score-com-esforço-zero |

## GM2 — integração prateleira (M2)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| GM2.1 | `metrics.yaml` gerado por pasta viva | tick sintético com 3 pastas (sem browser) | 3 `<id>/metrics.yaml` com schema `campaign-metrics/1`, cabeçalho `Gerado: ... scraper`, `config_sha` presente; 2º tick sem mudança → arquivos byte-idênticos (sem churn) |
| GM2.2 | Índice ordenado pelo score | `index.yaml` do tick sintético | ordem `(gated, -score, external_id)`; pasta com `score: null` aparece como `sem_score` no fim, nunca some do índice |
| GM2.3 | RF20 intacto | suíte do pai + teste: filtro não lê `metrics.yaml` (remover pasta `metrics.yaml` não muda nenhuma decisão do filtro) | 0 falhas; decisões do filtro idênticas com/sem metrics |
| GM2.4 | Audiência sem travar o tick | tick com teto `max_audience_fetches_per_run` estourado (fixture) e sem sessão | run termina exit 0; plataformas fora do teto = `null` + `audience_missing:<p>`; contadores do run nomeiam o motivo |
| GM2.5 | Promote preserva o artefato | promote em fixture (protocolo do pai: dry-run → `--confirm` → verificação sha1) | `metrics.yaml` presente em `.clippia/scraper/metrics.yaml` no destino, sha1 confere; rollback volta à árvore idêntica |
| GM2.6 | Manual não é pisado | `decisao.yaml` editado à mão antes/depois de 2 ticks | byte-idêntico (o automático nunca escreve nele — pai RF18) |

## GM3 — backtest/sensibilidade (M3)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| GM3.1 | Relatório existe com contagens reais | arquivo de relatório da fase sobre ≥1–2 semanas de ticks | traz, por métrica: n calculadas, n `null`, % com subscore 0 e % com 100; por plataforma de audiência: distribuição de `audience_coverage` |
| GM3.2 | Sensibilidade documentada | recomputar ranking real sob (a) peso maior partido, (b) pesos iguais, (c) alcance removido | relatório lista os 3 rankings e quantas campanhas trocam de posição vs baseline; referência de bancada (§7.5, alcance null): (a) mantém a ordem, (b) inverte Ryan×Gurudev no topo — reportar o sinal real mesmo se contrariar a referência |
| GM3.3 | Nenhum ajuste silencioso | `git diff settings/metrics.yaml` na M3 | diff só entra com OK registrado do usuário (Q1/Q3); sem OK, config intocada e relatório vira proposta |
| GM3.4 | Gatilho D3 avaliado | % de saturação (0/100) por métrica no relatório | se alguma métrica >80% saturada **e** coorte ≥10: relatório recomenda explicitamente revisar D3 (percentil) em vez de recalibrar calado |
