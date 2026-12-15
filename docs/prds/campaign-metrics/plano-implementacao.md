# Plano de implementação — Algoritmo de boas campanhas (`metrics.yaml`)

**PRD:** `docs/prds/campaign-metrics/prd.md` · **Gates:** `docs/prds/campaign-metrics/gates.md`
**Regra de execução:** o Opus planeja e revisa (só leitura); o Sonnet executa. Uma fase = um commit (ou poucos), com testes verdes e gate aprovado antes da próxima. Depois de fase que toca código: `graphify update .`.
**Estimativa relativa:** P (≤ meia sessão), M (1 sessão), G (2+ sessões).
**Estado:** proposto — nenhuma fase começa sem o OK do usuário no PRD (Q1–Q7; defaults valem até lá). Este plano **não** foi executado junto do PRD.

Convenções herdadas (AGENTS do projeto): comandos sempre `clippia <comando>`; caminhos só de `settings/*.yaml`; escrita atômica; `bruto/`/`content/` intocados; nenhuma fase aqui move dados em `Cortes\` (a promoção continua sendo a F11 do pai).

## Linha do tempo e dependências

| Ordem | Fase | Depende de | Pode correr junto com |
|---|---|---|---|
| 1 | M1 — calculadora offline + config | PRD aprovado | — |
| 2 | M2 — integração prateleira/índice (F10 do pai) | M1; F10 do pai (`settings/scraper.yaml`, tick, índice RF21) | — |
| 3 | M3 — backtest e sensibilidade | M2 rodando ≥1–2 semanas de ticks com histórico | — |

M1 não espera a prateleira existir (fixtures = goldens). M2 espera a F10 do pai porque escreve no mesmo `index.yaml`/tick. M3 é propositalmente por último: sem histórico real, backtest é teatro.

---

## M1 — Calculadora offline pura · M · Sonnet

Entregáveis:
1. `settings/metrics.yaml` (schema `clippia/scraper/metrics-config/1`) com as 13 métricas de §7.2 do PRD (fórmulas, âncoras — incluindo `audiencia_canal` com âncora por plataforma —, pesos 25/20/20/10/15/10, `on_missing: null` em toda métrica), os 5 gates de §7.4 e `cohort.min_size: 5`. É config nova — não altera `settings/scraper.yaml` nem o filtro RF20.
2. Módulo `app/scraper/metrics.py` (novo, biblioteca pura, sem import de `factories/*`):
   - `load_config(path) -> MetricsConfig` — valida soma de pesos = 100, `lo < hi` em toda âncora, ids únicos, toda métrica com fórmula/input/fonte declarados; config inválida → erro nomeado, zero escrita.
   - `compute(bundle, config, cohort_values) -> dict` — bundle = `{campaign/1, anexo_parseado, historico[]}` montado pelo chamador; aplica §7.2–7.4 do PRD (ausente exclui do denominador, cobertura <40 → `score: null`, gates, warnings nomeados, `percentile_cohort` sombra).
   - `render_yaml(result) -> str` — saída determinística schema `clippia/scraper/campaign-metrics/1` com cabeçalho `Gerado: ... scraper` e `config_sha`.
3. Testes `app/tests/test_scraper_metrics.py`:
   - **Expected values do §7.5 do PRD** (tabela conferida à mão): Ryan 79,6 (cov. 82), Sean 72,0 (cov. 66, `gated: gate_cpm_abaixo_piso`), Gurudev 78,9 (cov. 65) — tolerância ±0,15; fixtures derivadas dos goldens `campanha.yaml`/`sean-campanha.yaml`/queries Gurudev. Nas 3: `audiencia_canal: null` + warning `audience_missing` (nenhum golden tem seguidores) e o total **renormalizado sem a dimensão** — assert explícito de que subscore de audiência é `null`, nunca 0, e de que zerar a dimensão mudaria o score (teste do contrato null≠zero).
   - **Placeholder de audiência:** fixture fictícia marcada ILUSTRATIVO (YT 250k/TT 1,2M/IG 800k/Twitch null → subscore 61,5, `audience_coverage: "3/4"`, sem penalidade) — nunca dado de campanha real.
   - Determinismo: 2× `compute`+`render_yaml` → sha256 idêntico.
   - Ausente: remover `top_clips` do Sean → esforço cai p/ fallback média-por-aprovado **com warning**; remover também `total_views` → esforço ausente e denominador encolhe (sem virar 0).
   - Gates: fixtures sintéticas 1 por gate (status `ended`, restante 0, CPM 50¢, fonte locked, cobertura <40) → `gated: true` com a flag certa; CPM 100¢ exato **não** gatea (comparação estrita `<`).
   - Config inválida: pesos somando 99 → erro; âncora `lo >= hi` → erro; `on_missing: zero` (ou ausente) → erro (RF4).
   - Null ≠ zero: campanha com audiência `null` em tudo → dimensão fora do denominador e **mesmo rank** que a fixture-irmã sem o campo (só muda `coverage`); plataforma única presente → média é o subscore dela, `audience_coverage: "1/4"`.
4. Nenhuma integração com tick/CLI nesta fase (offline puro; comando `clippia scraper metrics` é M2 se o usuário quiser avaliar bundle avulso).

Arquivos: `settings/metrics.yaml` (novo), `app/scraper/metrics.py` (novo), `app/tests/test_scraper_metrics.py` (novo). Não tocar: `app/scraper/models.py`, parser, writers, `settings/scraper.yaml`, `settings/paths.yaml`.
Rollback: apagar os 3 arquivos novos; nada existente foi alterado.
Gate: GM1.

## M2 — Integração prateleira (tick + índice) · M · Sonnet [muda comportamento]

Depende da F10 do pai (prateleira/tick/índice RF21 existindo).

Entregáveis:
1. **Persistir o anexo parseado** ao lado do `atual.json` na pasta da prateleira (ex.: `.clippia/scraper/anexo.json` com `metrics`, `cpm_max_rate_cents`, `budget_progress_bps`, `submissions_summary` + campos ricos do payload quando coletados: `launch_date`, `top_clips`, `daily_buckets_31d`, `requirement`, `rules`, `brief_rules`). Extensão do writer do snapshot do pai — **não** muda o schema `campaign/1`. Sem anexo (coleta antiga) → métricas dependentes nascem `ausente` (honesto, RF4 do PRD).
   - **Audiência no anexo:** campo `audience_channels` (§7.2 do PRD) com coleta automática (página de perfil via browse) na criação da pasta + refresh ≤1×/semana/campanha, sob teto **próprio** `max_audience_fetches_per_run` (default proposto 10, fora dos tetos de descoberta/refresh do pai) — medir o custo real aqui (R9/Q9); fora do teto/sem sessão → plataforma `null` + warning, tick continua. Entrada manual (`source: manual` + `captured_at`) tem precedência se mais recente; >90d → warning `audiencia_stale` (valor continua pontuando). `guest_channels` separado, nunca somado.
2. No passo de manutenção local do tick (pai §7.12.2 passo 2/8, sem browser): para cada pasta viva, montar bundle (`atual.json` + anexo + `historico.jsonl`), `compute`, escrever `<id>/metrics.yaml` atômico (só se o conteúdo mudou — evita churn horário no índice/gitignore é local de qualquer forma), e regenerar `index.yaml` com colunas `score`, `gated`, `coverage`, `sem_score` quando `score: null` (Q7), ordenado `(gated, -score, external_id)` (Q6). O filtro RF20 **não lê** `metrics.yaml` (regressão coberta por teste).
3. `scraper promote` (pai §7.12.4): mapa de transformação ganha linha `metrics.yaml → .clippia/scraper/metrics.yaml` no destino; promoção continua dry-run + `--confirm <sha1>` + diário do pai (este PRD não cria protocolo novo).
4. Verificar o campo `total_views` por linha do `historico.jsonl` (Não verificado do PRD): se a F9 do pai não gravar views cumulativo, `slope_recente` via histórico fica `ausente` e só buckets pontuam — registrar a limitação no run, não inventar.
5. `graphify update .` ao fim (módulo novo no grafo).

Arquivos: `app/scraper/metrics.py` (reusa M1), writer do tick/índice do pai (arquivos da F10), `app/scraper/promoção` onde o pai implementar o mapa §7.12.4, testes `app/tests/test_scraper_metrics.py` (+ teste de tick sintético com 3 pastas ordenando pelo score).
Rollback: desligar por flag na config do tick (`metrics.enabled: false` em `settings/metrics.yaml`) → tick volta ao comportamento da F10; `metrics.yaml` órfãos são derivados e ignorados. Nenhuma pasta é apagada por este PRD (expurgo continua sendo o do pai).
Gate: GM2.

## M3 — Backtest, sensibilidade e calibração · M · Sonnet + OK do usuário

Entregáveis:
1. Relatório (arquivo em `docs/prds/campaign-metrics/` ou saída do comando, a decidir na fase — default: relatório gerado em `.clippia/scraper/metrics-relatorio.md` da prateleira + resumo no run) sobre o histórico real de ≥1–2 semanas de ticks:
   - **Saturação por métrica:** % de campanhas com subscore em 0 ou 100 (sinal de âncora morta → gatilho D3 do PRD).
   - **Cobertura por métrica:** quantas nascem `ausente` (insumo p/ Q5: `dias_folego` histórico-only segura?; p/ audiência: distribuição de `audience_coverage "n/4"` e custo medido dos fetches de perfil vs teto — insumo p/ Q8/Q9).
   - **Âncoras de audiência por plataforma:** saturação de `sub_p` por plataforma (se TikTok satura em 100 p/ todo mundo, a âncora `hi` está errada — recalibrar por plataforma, nunca juntar as escalas).
   - **Sensibilidade:** recalcular o ranking (a) com o peso maior (remuneração 25) partido ao meio, (b) com pesos iguais por métrica, (c) com a dimensão alcance zerada/removida. Referência conferida à mão nas 3 campanhas do PRD §7.5 (alcance `null` nas 3): (a) mantém Ryan > Gurudev > Sean; (b) **inverte o topo** (Gurudev 80,6 > Ryan 79,1) — ou seja, o ranking do exemplo é sensível à escolha de pesos, e é exatamente isso que a coorte real precisa arbitrar antes de qualquer ajuste.
   - **Percentil-sombra × absoluto:** correlação dos ranks e casos discordantes nomeados (insumo p/ Q2/D3).
   - **Idade × views_dia:** viés de janela curta (R2) medido: mediana de `views_dia` por faixa de idade da campanha.
2. Proposta de ajuste de âncoras/pesos **somente como diff de `settings/metrics.yaml`** para OK do usuário (Q1/Q3) — nada de auto-calibração silenciosa: o score não pode mudar de significado sem revisão registrada.
3. Se a saturação estourar o gatilho D3, abrir revisão do PRD (percentil como ranking) em vez de remendo na M3.

Arquivos: relatório gerado + (eventual) diff de config aprovado; testes novos só se uma fórmula mudar (expected values do §7.5 recalculados e registrados como revisão do PRD).
Rollback: config antiga volta por git (pesos/âncoras são versionados); scores antigos permanecem válidos sob o `config_sha` deles.
Gate: GM3.

---

## Resumo

| Fase | Tamanho | Executa | Toca dados do usuário? | Muda comportamento? | Gate |
|---|---|---|---|---|---|
| M1 calculadora offline + config | M | Sonnet | não | não (nada integrado ainda) | GM1 |
| M2 prateleira/índice/promote | M | Sonnet | não (só escreve derivado na prateleira; promote segue protocolo do pai) | sim (ordem do índice) | GM2 |
| M3 backtest/sensibilidade | M | Sonnet + OK do usuário | não | não (propõe diff de config) | GM3 |

Fora do plano, de propósito: mudar o filtro RF20 ou os pisos do pai; persistir `campaign/2`; detector de views compradas; comando `decide` (continua edição manual de `decisao.yaml`); auto-calibração de pesos; UI além do índice/`metrics.yaml`. Ver Não-objetivos no PRD §3.
