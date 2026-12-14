# PRD — Algoritmo de boas campanhas (`metrics.yaml` de scoring)

**Arquivo:** `docs/prds/campaign-metrics/prd.md`
**Status:** proposto, aguardando OK
**Data:** 2026-12-14
**Documentos irmãos:** `plano-implementacao.md`, `gates.md`, `elicitacao-log.md`
**Relação com PRDs anteriores:** filho do `docs/prds/scraper-campanhas/prd.md` (rev. 2): consome o `campaign/1` (§7.3 dele), a prateleira e o tick (§7.12), o índice RF21 e o `historico.jsonl` RF11. **Não redesenha** o filtro RF20 (critérios `cpm_max_min_cents`, `budget_remaining_min_cents`, `budget_progress_max_bps`, `status_in` do pai §7.12.1) — este PRD **ranqueia o que já passou** no filtro. Não toca `app/factories/*` nem o swarm.

Legenda: **[V]** verificado no repositório (arquivo:linha ou comando) · **[H]** hipótese a confirmar.

---

## 1. Problema

A prateleira do scraper (pai §7.12) acumula candidatas que passaram no filtro RF20, mas **não existe nenhuma ordem de qualidade entre elas**: o índice RF21 lista CPM/restante/progresso crus e a decisão de promover nasce de ler pasta por pasta no Explorer. Com 10–30 candidatas vivas, a pergunta "qual eu promovo primeiro, e por quê?" não tem resposta reproduzível — depende do humor do dia e de reler YAMLs.

### 1.1 Estado atual

| Peça | Onde mora | Evidência |
|---|---|---|
| Filtro RF20 (piso CPM 100¢, restante ≥ $500, progresso ≤ 90%, `status_in [active]`) | `settings/scraper.yaml` (proposto no pai §7.12.1, l.334-338); avaliação em §7.12.2 passo 6 (l.368) | [V] pai `prd.md` l.138, l.334-355 |
| Índice comparável RF21 (linha por pasta viva, ordenação fixa) | `data/campaigns/index.yaml` derivado | [V] pai l.139, l.342 |
| Contrato `campaign/1` canônico | `app/scraper/models.py` `Campaign` l.251-276: `agency.campaigns_launched` (l.124), `payout[]` com `by_country` (l.140-144), `budget` em centavos (l.153-164), `episodes[]` (l.187-193), `channels` (l.204-207), `locked` (l.211-213), `participants`, `launched_text`, `status` | [V] |
| Anexo parseado (não persistido no `campaign/1`) | `ParsedCampaign` em `app/scraper/parse/campaign.py:47-53`: `budget_progress_bps`, `cpm_max_rate_cents` (l.51; função l.291), `submissions_summary`, `metrics` (totais) | [V] |
| Campos ricos de payload (projeção humana) | `payload_exact` nos goldens `app/tests/golden/scraper/campanha.yaml` (Ryan) e `sean-campanha.yaml`: `launch_date`, `metrics{total_views, approved_submission_count, creator_count, budget_progress_bps}`, `top_clips[]`, `daily_buckets_31d` (só Ryan), `brief_rules{mvr}`, `requirement{oauth_required,...}`, `rules{...}` | [V] goldens lidos 2026-12-14 |
| Série temporal | `historico.jsonl` 1 linha/colecta OK (pai RF11 l.129; vault em `app/scraper/vault.py:145`) | [V] desenho; **ausente** nas campanhas promovidas Ryan/Sean (só `snapshots/` em `.clippia/scraper/`) |
| Audiência do canal/show (inscritos/seguidores por plataforma) | **não existe** nos YAMLs atuais: goldens Ryan/Sean/Gurudev não têm follower counts (só `member_count` de Discord da agência: Ryan 11.653, Gurudev 82.349 — outra entidade, não pontua) | [V] goldens lidos 2026-12-14; dimensão nova desenhada em §7.2 (`audiencia_canal`), ausente no exemplo §7.5 |
| Scoring/ranking de campanhas | **não existe** — `graphify query "CampaignPolicy banda_dur configuracao campanha"` devolve a banda de duração de clipe (`app/core/campaign_cfg.py:87`), que é outra coisa (duração do vídeo, não qualidade da campanha) | [V] graphify 2026-12-14 |
| `sort` do índice hoje | regra de ordenação fixa do RF21 (pai l.139), sem score | [V] |

### 1.2 Defeitos

| # | Defeito | Evidência |
|---|---|---|
| P1 | Sem ordem de qualidade: promover = escolher no olho entre 10–30 pastas | [V] RF21 lista campos crus, sem score (pai l.139) |
| P2 | Campos decisivos **não estão no `campaign/1` canônico**: `launch_date` (só `launched_text`), `total_views`, aprovadas, `top_clips`, buckets diários, flags de regra e MVR vivem no anexo `ParsedCampaign`/payload. Qualquer scoring que leia só `atual.json` nasce capenga | [V] `models.py:251-276` vs goldens |
| P3 | CPM máximo sozinho engana: CPM de tier-1 inalcançável ou MVR impossível faz a campanha parecer boa pagando $0 | [V] Sean: CPM 75¢, MVR 10.000 views, min $7,50 (golden Sean l.65, l.111); Ryan: `rate_cents: 0` base em tiktok/youtube, paga só no tier-1 (golden Ryan l.162-166) |
| P4 | Janela de lançamento distorce tração: Sean tem 2,58 dias de vida; `views/dia` de estreia não é regime | [V] launch 2026-12-11T17:04:41Z → captura 2026-12-14 (golden Sean l.98) |
| P5 | `historico.jsonl` ainda não existe nas 2 campanhas reais promovidas → velocidade de gasto/participantes hoje é **ausente**, não zero | [V] `.clippia/scraper/` de Ryan/Sean só com `snapshots/` |
| P6 | Audiência do canal/show não é coletada em lugar nenhum — alcance (inscritos/seguidores) hoje exigiria abrir 4 perfis por campanha na mão | [V] §1.1; nenhum dos 3 goldens tem follower count por plataforma |

Consequência do P2 (decisão D2): este PRD define os **inputs por métrica com fonte declarada** (`campaign/1`, anexo parseado/payload, `historico.jsonl`, projeção `documentos/campanha.yaml`). A calculadora M1 consome um *bundle* montado dessas fontes (fixtures = goldens). Persistir o anexo ao lado do `atual.json` na prateleira é entregável da M2 (§7.6), não redesign silencioso do `campaign/1`.

## 2. Objetivos

| ID | Objetivo | Medida (detalhe em `gates.md`) |
|---|---|---|
| O1 | Ranquear candidatas da prateleira por um score 0–100 reproduzível, com subscores por métrica auditáveis | Exemplo Ryan/Sean/Gurudev (§7.5) reproduzido pela calculadora com tolerância ±0,15 (GM1) |
| O2 | Separar veto de qualidade: gates duros rebaixam independente do score, sem mexer no filtro RF20 | Fixtures de gate (status, orçamento, piso de CPM, fonte) todas com `gated: true` (GM1) |
| O3 | Nunca inventar dado: métrica ausente sai do denominador com warning; cobertura do score é reportada | 3 casos ausentes testados (Sean/Gurudev/Ryan §7.5); cobertura < 40 → `score: null` |
| O4 | Pesos e âncoras são config versionada revisável, não constante escondida no código | `settings/metrics.yaml` valida soma de pesos = 100 e rejeita config inválida (GM1) |
| O5 | Decisão de pesos fica com o usuário; sensibilidade documentada antes de qualquer ajuste | Relatório M3 com inversão do peso maior (GM3) |

## 3. Não-objetivos (YAGNI explícito)

- **Não** redesenha o filtro RF20 nem muda pisos de descoberta (pai §7.12.2 passo 6 intacto).
- **Não** aprova/rejeita/purge nada: score ordena a prateleira; `decisao.yaml` continua manual (pai §7.12.3).
- **Não** é ML nem modelo treinado: fórmula fechada, log-linear, auditável à mão (§7.5 existe para isso).
- **Não** detecta view comprada/bot (Red Team aceita o risco, §9/R1): só sinaliza outliers grosseiros.
- **Não** pontua por marca/influenciador nem lê `REGRAS.md` em texto livre: só flags estruturadas; regra em texto vira warning, nunca subscore inventado.
- **Não** substitui o pré-voo/`clip-review` humano de campanha escolhida (AGENTS §2-3): ranqueia onde olhar primeiro.

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Usuário | Ver a prateleira já ordenada "promova estas primeiro", com o porquê em subscores | Ter o score como aprovação automática (promover continua sendo seu `decisao.yaml` + `scraper promote`) |
| IA/agentes | Ler `<prateleira>/<id>/metrics.yaml` gerado, sem recalcular nem reler a página | Editar `metrics.yaml` calculado à mão (é derivado, igual ao índice RF21) |
| Tick (M2) | Recalcular scores na manutenção local, sem sessão de browser | Baixar vídeo, escrever em `Cortes/`, mudar `decisao.yaml` |

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito |
|---|---|
| RF1 | **Config versionada** `settings/metrics.yaml`, schema `clippia/scraper/metrics-config/1`: definição de cada métrica (id, fórmula em pseudocódigo exato, inputs com fonte, unidade, direção, `on_missing: null` obrigatório), âncoras de normalização, peso por métrica (dimensões somando 100 — validação dura), hard gates. Raiz só via `settings/` (AGENTS §2: nenhuma flag muda diretório) |
| RF2 | **Valores por campanha** `<prateleira>/<id>/metrics.yaml`, schema `clippia/scraper/campaign-metrics/1`, **gerado** (cabeçalho `Gerado: ... scraper`, nunca editado à mão): métricas cruas, subscores, score total, `coverage` (Σ pesos presentes), `gated` + `gate_flags[]`, `warnings[]` (dado ausente nomeado, coorte pequena, janela curta), `cohort_size`, `config_sha` (hash da config usada) |
| RF3 | **Score ponderado absoluto** (escolha §6): subscore 0–100 por métrica via âncoras log-lineares fixas na config; total = `Σ_presentes(peso·sub) / Σ_presentes(peso)` (média ponderada dos presentes — a própria renormalização §7.3), arredondado half-up em 1 casa só na saída |
| RF4 | **Null ≠ zero (contrato global, vale p/ toda métrica):** valor ausente/não coletado é `null` no YAML calculado — nunca preenchido com 0, nunca convertido. `0` é só "medido e é zero" (ex.: canal existe com 0 seguidores). Métrica derivada de input `null` → `null`; dimensão sem nenhum dado → subscore `null` e seu peso sai do denominador (renormalização proporcional §7.3); entra em `warnings[]` como `ausente:<metric_id>`; cobertura < 40 → `score: null` + flag `score_insuficiente`. Na config, toda métrica declara `on_missing: null` (valor `zero` no schema é rejeitado na validação da M1). Por plataforma (audiência): sem conta/sem coleta = `null` naquela plataforma; percentis (sombra) só entre campanhas com valor naquela plataforma; cobertura parcial registrada (`audience_coverage: "2/4"`) + warning, **sem penalidade numérica** embutida — penalidade por cobertura, se um dia houver, é gate/config explícito com default desligado (Q8) |
| RF5 | **Hard gates** (§7.4) rebaixam para o grupo `gated` (abaixo de qualquer não-gated), com o score ainda calculado para transparência — exceto `score_insuficiente`, que anula o score |
| RF6 | **Percentil de coorte é sombra, não ranking** (v1): campo `percentile_cohort` calculado quando coorte ≥ 5, `null` + `small_cohort` caso contrário; nunca entra no sort (decisão D3, reserva para M3) |
| RF7 | **Determinismo**: mesmo bundle + mesma config → `metrics.yaml` byte-idêntico (gate de 2 execuções, mesmo sha256) |
| RF8 | (M2) Tick regenera os `metrics.yaml` na manutenção local e o `index.yaml` (RF21) ganha `score`, `gated`, `coverage`; sort do índice: `(gated, -score, external_id)` — desempate estável |
| RF9 | (M2) `scraper promote` preserva o `metrics.yaml` (vai para `.clippia/scraper/metrics.yaml` no destino, igual ao `historico.jsonl` do mapa do pai §7.12.4); recálculo pós-promoção continua possível offline |

### 5.2 Não funcionais

- Biblioteca pura em `app/scraper/` (mesma regra do pai: sem import de `factories/*`); calculadora offline de CPU trivial (log sobre ≤ 20 métricas × pastas da prateleira).
- Escrita atômica `.tmp` + rename; `metrics.yaml` nunca sobrescreve `decisao.yaml`.
- Dinheiro sempre em centavos inteiros na entrada/saída crua; float só dentro do log, com arredondamento único na saída (RF3).
- Config inválida (peso ≠ 100, âncora `lo ≥ hi`, métrica sem fórmula, gate referenciando piso inexistente) = erro nomeado, zero escrita.

## 6. Alternativas e escolha

Critérios com peso: comparabilidade no tempo (5) · funciona com coorte < 5 (5) · auditável à mão (4) · não punir campanha que não mudou quando a prateleira muda (4) · resistência a gaming (3).

| Critério | A: ponderado absoluto (âncoras log fixas) | B: percentil na coorte da prateleira | C: lexicográfico/gates puros |
|---|---|---|---|
| Comparabilidade no tempo (5) | sim: âncora é do mundo, não da prateleira | não: mesmo card muda de nota se entrar campanha nova | sim |
| Coorte < 5 (5) | sim (exemplo §7.5 tem 3) | degrada: com 3, views/dia vira 100/50/0 descartando magnitude — Ryan 267.520/d e Sean 259.555/d virariam 100 e 50 | sim |
| Auditável à mão (4) | sim: tabela métrica→valor→subscore (§7.5) | parcial: exige a coorte inteira aberta | sim |
| Estabilidade (4) | total | ruim: prateleira já é **filtrada** pelo RF20 → percentis comprimidos num funil | cliffs: CPM 101¢ ganha de 100¢ em tudo |
| Trade-offs (CPM alto × fôlego curto) | expressa (pesos) | expressa | não expressa |
| Gaming (3) | CPM-headline inflado por tier inalcançável — mitigado por esforço/geo (§7.2) | encher a prateleira de campanha ruim derruba o percentil alheio | otimizar só o 1º critério |

**Escolhida: A + camada de veto de C + B como sombra diagnóstica.** Gates (C) só vetam (§7.4); o ranking é A; percentil (B) é reportado quando coorte ≥ 5 e só vira ranking se a M3 provar âncoras saturadas (gatilho em D3). Justificativa registrada no `elicitacao-log.md` (Tree of Thoughts + Red/Blue).

## 7. Solução escolhida

### 7.1 Dois papéis, dois schemas

```text
settings/metrics.yaml            # RF1 — config VERSIONADA, editada pelo usuário (revisão = decisão dele, ver Q3)
  schema: clippia/scraper/metrics-config/1
  dimensions: {remuneracao: 25, folego: 20, tracao: 20, alcance: 10, operabilidade: 15, risco: 10}   # soma 100
  metrics: [ {id, dimension, weight, unit, direction, inputs[{source,path}], formula, anchors{lo,hi}, on_missing} ]
  gates:   [ {id, when, flag} ]    # §7.4
  cohort:  {min_size: 5}           # p/ percentil-sombra

<prateleira>/<id>/metrics.yaml   # RF2 — VALORES GERADOS, nunca à mão
  schema: clippia/scraper/campaign-metrics/1
  external_id, captured_at, config_sha, cohort_size
  score: 78.5 | null · coverage: 90 · gated: false · gate_flags: []
  metrics: [{id, value, unit, subscore|null, weight, source}]
  warnings: [ausente:dias_folego, ...]
```

Na M1 (calculadora offline) o bundle de entrada é montado dos goldens/projeções; na M2 o tick monta o bundle de `atual.json` + anexo persistido + `historico.jsonl` (§7.6) — a fórmula não muda, só a fonte.

### 7.2 Catálogo de métricas (sobreviventes do YAGNI)

Notação: `L(x; lo, hi) = clamp(100·(ln x − ln lo)/(ln hi − ln lo), 0, 100)` (maior-melhor); `Li(x; lo, hi) = clamp(100·(ln hi − ln x)/(ln hi − ln lo), 0, 100)` (menor-melhor). Subscore final arredonda half-up em 1 casa (RF3).

| id (dimensão, peso) | Fórmula exata | Inputs (fonte) | Unidade · direção · âncoras |
|---|---|---|---|
| `cpm_max_cents` (remuneração, 15) | `max(rate_cents)` sobre `payout[]` incl. overrides de tier-1 — mesma definição canônica de `cpm_max_rate_cents` do parser (pai §7.12.2) | `campaign/1 payout[]` ou anexo | ¢/1K · maior · `L(x; 25, 400)` |
| `esforco_primeiro_payout` (remuneração, 10) | `views_necessarias / views_tipicas`. `views_necessarias = ceil(min_payout_cents_da_plataforma ∘ / cpm_cents ∘ × 1000)` onde `∘` = plataforma do `cpm_max` (empate → menor `min_payout`). **Proxy MVR:** se `brief_rules.mvr_min_views`/`min_valid_views` existir, `views_necessarias = max(mvr, fórmula)` e payout@MVR < min implica subir para a fórmula. `views_tipicas` = mediana de `top_clips[].views` (≥3 itens); fallback `total_views / approved_submission_count`; sem nenhum dos dois → ausente | anexo/payload (`brief_rules`, `top_clips`, `metrics`), `campaign/1 payout[]` | adimensional · menor · `Li(x; 0,25, 20)` |
| `restante_log` (fôlego, 8) | `remaining_cents = total_cents − spent_cents` | `campaign/1 budget` | ¢ · maior · `L(x; 10_000, 1_000_000)` |
| `dias_folego` (fôlego, 8) | `velocity = (spent_último − spent_primeiro)/Δdias` sobre `historico.jsonl` janela ≤14d; `dias = remaining_cents / velocity`. Exige ≥2 pontos com Δ ≥ 12h e velocity > 0; senão **ausente** (média-desde-launch é só diagnóstico `gasto_dia_launch_avg`, não pontua) | `historico` + `campaign/1 budget` | dias · maior · `L(x; 3, 90)` |
| `restante_por_criador` (fôlego, 4) | `remaining_cents / max(1, creator_count)` — fatia restante por concorrente (substitui "participantes" bruto, de sinal ambíguo) | anexo `metrics.creator_count` ou `campaign/1 participants` | ¢/criador · maior · `L(x; 100, 50_000)` |
| `views_dia` (tração, 12) | `total_views / max(Δdias_launch→captured, 1.0)`. Δ < 7d → warning `launch_janela_curta` (não muda a fórmula) | anexo (`launch_date`, `metrics.total_views`) | views/dia · maior · `L(x; 1_000, 500_000)` |
| `slope_recente` (tração, 8) | Com `daily_buckets` (exclui dia corrente parcial): `(média últimos 3d completos − média primeiros 3d)/média primeiros 3d`. Com `historico` (cumulativo): taxa Δviews/Δt do intervalo recente (≤3d) vs inicial. Base inicial 0 ou <4 dias completos → ausente | payload buckets ou `historico` | fração · maior · `clamp(100·(s+0,5)/1,5)` (−50%→0, +100%→100) |
| `audiencia_canal` (alcance, 10) | **Entidade = canal/show** dono do conteúdo (ex.: Double Coverage), nunca o convidado. Por plataforma `p ∈ {youtube, tiktok, instagram, twitch}` disponível: `sub_p = L(followers_p; lo_p, hi_p)` com âncoras **por plataforma** (escalas diferem: inscritos ≠ seguidores). Subscore da métrica = **média de `sub_p` sobre as plataformas disponíveis** (plataforma sem conta/sem coleta = `null` naquela plataforma, fora da média — nunca 0). Sem nenhuma plataforma → subscore `null`, dimensão inteira fora do denominador (§7.3), warning `audience_missing`. Reporta `audience_coverage: "n/4"` + `audience_missing:<p>` por plataforma esperada (`paid_platforms ∩ {4}`) sem dado. Âncoras default **[H]** (calibrar na M3): youtube lo 10⁴ hi 5·10⁶ · tiktok/instagram lo 10⁴ hi 10⁷ · twitch lo 10³ hi 2·10⁶. Forma escolhida entre candidatas — soma bruta em log, mediana entre plataformas, maior plataforma, percentil por plataforma e razão audiência/top-clips avaliadas uma a uma no `elicitacao-log.md` §Alcance (soma/mediana/maior viram diagnóstico report-only; percentil é a reserva D3; razão é report-only por direção ambígua) | anexo `audience_channels` (abaixo): `followers`+`captured_at`+`source` por plataforma; handles em config manual/anexo — hoje **ausente** nos goldens | pontos 0–100 · maior · média de `L_p` (sem log único) |
| `operabilidade_fonte` (operabilidade, 7) | Tabela: **100** `episodes[]` com `kind=youtube` + `video_id`; **85** arquivo direto Drive/Dropbox (`rules.source.links`); **60** link de episódio/playlist sem id direto; **40** só canal do programa ou página de regras c/ resources; **20** só brief texto, nenhum link de conteúdo; **0** `locked.rules>0` e sem episódio, ou nada | `campaign/1 episodes/materials/locked` + anexo | pontos · maior · direto (sem log) |
| `carga_regras` (operabilidade, 4) | `sub = clamp(100 − 25·n, 0, 100)`, n = flags verdadeiras entre: `oauth_required`; `must_use_provided` (source ou sound, conta 1); `logo_required`/`brand_logo`; `face_on_camera`; `pre_approval`/`reviewer_only` (quando o campo existir). Sem bloco estruturado → ausente (texto livre nunca pontua) | anexo `requirement`/`rules` | pontos · maior · direto |
| `geo_paga_frac` (operabilidade, 4) | `#{plataformas com cpm base >0 ou tier-1 >0} / #{plataformas em payout[]}`. Sem nenhum `by_country`/override → ausente. Warning `geo_outros_zero` se países não-tier-1 pagam 0 | `campaign/1 payout[].by_country` | fração · maior · `100·x` |
| `concentracao_top1` (risco, 5) | `top_clips[0].views / total_views` (share do maior clip) | anexo `top_clips` + `metrics` | fração · menor · linear `(0,80−x)/0,75·100` clamp |
| `track_record_org` (risco, 5) | `agency.campaigns_launched` | `campaign/1 agency` | nº · maior · `L(x; 1, 300)` |

**Report-only (saem do score, ficam no `metrics.yaml` como diagnóstico):** `budget_progress_bps` (vira gate em 100% e resto é redundante com `restante_log` — total difere entre campanhas), `aprovacoes_dia` (denominador miúdo nos primeiros dias; `views_dia` já captura demanda), `participantes` bruto (sinal ambíguo: prova social × saturação — o operável é `restante_por_criador`), `velocidade_participantes` e `gasto_dia_launch_avg` (exigem histórico que ainda não existe; viram candidatas na M3). De audiência: soma bruta de seguidores, mediana e máximo entre plataformas, `guest_audience` do convidado (entidade separada, §7.2 `audiencia_canal`) e `audiencia_razao_topclip = audience_max / views_mediana_top_clips` (direção ambígua: potencial de descoberta × não-conversão — report-only até a M3 medir o sinal). Detalhe dos cortes no `elicitacao-log.md` §YAGNI/§Alcance.

**Entrada de audiência (anexo, não `campaign/1`):** `audience_channels: {entity: {name, kind: show|channel}, platforms: {<p>: {handle, followers, followers_captured_at, source: profile-page|manual}}}` + `guest_channels` opcional mesmo formato, **nunca somado** no principal. Handle vem de config manual/anexo ou referência estruturada da campanha — nunca chutado de título de material. Manual é aceito (com `captured_at`+`source: manual`); dado >90d gera warning `audiencia_stale` (não zera nem exclui). Convidado só vira métrica se um dia houver decisão própria — na v1 é campo separado report-only.

Pesos por dimensão: remuneração 25 · fôlego 20 · tração 20 · alcance 10 · operabilidade 15 · risco 10 = **100** (default proposto → Q1). Renormalização (vale p/ qualquer dimensão/métrica `null`, §7.3): pesos presentes são reescalados proporcionalmente `w'_i = w_i × 100 / Σ_presentes w_j` — equivalentemente, a fórmula do RF3 (§5.1) já é essa renormalização em uma linha.

### 7.3 Normalização, ausente e coorte

- **Principal: A (absoluto log, §6). Reserva: B (percentil)** — só sombra (RF6) até a M3 mostrar saturação de âncoras (gatilho D3).
- Coorte = conjunto de pastas vivas da prateleira no mesmo cálculo (para o percentil-sombra e `cohort_size`). Coorte < 5 → `percentile_cohort: null` + warning `small_cohort`; o score absoluto **não muda** (é o ponto de A sobre B).
- Ausente: RF4 (null ≠ zero). Nunca imputar 0, nunca mediana da coorte como substituto silencioso.
- **Renormalização (fórmula registrada):** sejam `P` o conjunto de métricas com subscore não-`null` (subscores já em 0–100). `score = Σ_{i∈P} w_i·sub_i / Σ_{i∈P} w_i` (RF3). Forma equivalente por dimensão: pesos presentes reescalados `w'_d = w_d × 100 / Σ_{d presente} w_d` e o total é a média ponderada com `w'`. Dimensão `null` (ex.: alcance sem nenhuma plataforma) **não** entra como nota zero nem puxa o total para baixo — ela simplesmente não existe no cálculo daquela campanha; o custo dela é só a perda de informação, visível em `coverage`. Audiência parcial (1–3 plataformas) idem por plataforma: entra na média só o que foi medido, com `audience_coverage: "n/4"` no output.
- Empates no sort (M2): `-score`, depois `external_id` (estável, igual ao espírito do RF21).

### 7.4 Hard gates (veto independente do score) × filtro RF20

| Gate | Condição (campos canônicos) | Flag |
|---|---|---|
| status | `status != active` (mapeado pelo parser, pai §7.12.2) | `gate_status_inativo` |
| orçamento | `remaining_cents <= 0` **ou** `budget_progress_bps >= 10000` | `gate_orcamento_zerado` |
| piso de CPM | `cpm_max_cents < gates.cpm_min_cents` (config deste PRD; default proposto 100¢ copiando o filtro — Q4) | `gate_cpm_abaixo_piso` |
| fonte | `operabilidade_fonte == 0` | `gate_fonte_indisponivel` |
| cobertura | Σ pesos presentes < 40 | `gate_cobertura_baixa` (score `null`) |

Separação de papéis: o RF20 decide **quem ganha pasta** (descoberta); os gates decidem **quem pode ser ranqueado no topo** (ex.: campanha promovida manualmente ou que caiu abaixo do piso depois do refresh continua visível, mas `gated`).

### 7.5 Exemplo calculado à mão (gate M1: expected values independentes)

Fontes: goldens Ryan (`campanha.yaml`), Sean (`sean-campanha.yaml`), Gurudev (`gurudev-2026-12-14_queries.json`). Subscores com as fórmulas de §7.2, arredondados a 1 casa **para exibição**; o total usa os valores não-arredondados (tolerância do gate ±0,15). `—` = ausente (excluída do denominador, RF4).

**Ryan Serhant** (captura 2026-12-14T00:43:11-03:00; launch 2026-12-03T19:14:33Z → 10,35d; CPM 125¢; restante 500000−335489=164511¢; views 2.769.696; aprovadas 222; criadores 120; org ClipUp=19)

| Métrica | Valor | Subscore |
|---|---|---|
| cpm_max_cents | 125 | 58,0 |
| esforco_primeiro_payout | 2000 / mediana top_clips 45.303 = 0,044 (MVR 2.000 × 125¢ = 250¢ = min_payout) | 100,0 |
| restante_log | 164511¢ | 60,8 |
| dias_folego | — (sem `historico.jsonl`) | — |
| restante_por_criador | 164511/120 = 1371¢ | 42,1 |
| views_dia | 2769696/10,353 = 267.520 | 89,9 |
| slope_recente | buckets: média últimos 3d completos 299.505 vs primeiros 3d 42.184 → +610% | 100,0 |
| operabilidade_fonte | episódio YouTube `5nNJtvwZYPo` | 100,0 |
| carga_regras | 1 flag (oauth) → 75 | 75,0 |
| geo_paga_frac | 3/3 plataformas (tier-1 paga; warning `geo_outros_zero`) | 100,0 |
| concentracao_top1 | 299641/2769696 = 10,8% | 92,2 |
| track_record_org | 19 | 51,6 |
| audiencia_canal | `null` ⚠ `audience_missing` (nenhum follower count nos YAMLs; só Discord da agência) | `null` |

→ `score 79,6` · coverage 82 (faltam `dias_folego` 8 + alcance 10, renormalizado §7.3 — **não** nota zero) · sem gates.

**Sean O'Malley** (captura 2026-12-14T04:05:46-03:00; launch 2026-12-11T17:04:41Z → 2,58d ⚠ `launch_janela_curta`; CPM 75¢; restante 445795¢; views 670.713; aprovadas 21; criadores 13; org Reach=125)

| Métrica | Valor | Subscore |
|---|---|---|
| cpm_max_cents | 75 | 39,6 |
| esforco_primeiro_payout | 10000 / mediana top_clips 32.210 = 0,310 (MVR 10.000 × 75¢ = 750¢ = min) | 95,1 |
| restante_log | 445795¢ | 82,5 |
| dias_folego | — | — |
| restante_por_criador | 445795/13 = 34.292¢ | 93,9 |
| views_dia | 670713/2,584 = 259.555 | 89,4 |
| slope_recente | — (sem buckets/histórico) | — |
| operabilidade_fonte | só canal + página de regras, URL do episódio não extraída | 40,0 |
| carga_regras | — (regras só em texto livre) | — |
| geo_paga_frac | — (sem `by_country`) | — |
| concentracao_top1 | 136047/670713 = 20,3% | 79,6 |
| track_record_org | 125 | 84,7 |
| audiencia_canal | `null` ⚠ `audience_missing` (canal Double Coverage sem contagens coletadas; convidado Sean **não** somado — entidade separada) | `null` |

→ `score 72,0` · coverage 66 · **`gated: gate_cpm_abaixo_piso`** (75¢ < 100¢) — demonstrativo: score decente, grupo rebaixado até o piso mudar (Q4).

**Gurudev** (captura 2026-12-14T04:11:00-03:00; launch 2026-12-09T13:54:01Z → 4,72d ⚠ janela curta; CPM 125¢; budget 960000¢; restante 910715¢; views 378.204; aprovadas 88; criadores 52; org Clip Farm=304)

| Métrica | Valor | Subscore |
|---|---|---|
| cpm_max_cents | 125 | 58,0 |
| esforco_primeiro_payout | sem MVR declarado → proxy min_payout: 1000 views nec. / (378204/88=4.298 fallback média-por-aprovado) = 0,233 (warnings `mvr_ausente_proxy_min_payout`, `views_tipicas_fallback_media`) | 100,0 |
| restante_log | 910715¢ | 98,0 |
| dias_folego | — | — |
| restante_por_criador | 910715/52 = 17.514¢ | 83,1 |
| views_dia | 378204/4,720 = 80.126 | 70,5 |
| slope_recente | — | — |
| operabilidade_fonte | 3 arquivos Dropbox diretos em `rules.source.links` | 85,0 |
| carga_regras | 2 flags (oauth + must_use_provided) → 50 | 50,0 |
| geo_paga_frac | — | — |
| concentracao_top1 | — (sem `top_clips`) | — |
| track_record_org | 304 | 100,0 |
| audiencia_canal | `null` ⚠ `audience_missing` | `null` |

→ `score 78,9` · coverage 65 · sem gates.

**Fórmula de audiência aplicada — placeholder ILUSTRATIVO (não é dado de nenhuma campanha):** canal fictício com YouTube 250.000 inscritos, TikTok 1.200.000, Instagram 800.000, Twitch `null` → `sub_yt = L(250k; 10⁴, 5·10⁶) = 51,8`; `sub_tt = L(1,2M; 10⁴, 10⁷) = 69,3`; `sub_ig = L(800k; 10⁴, 10⁷) = 63,4`; média dos disponíveis = **61,5**, `audience_coverage: "3/4"`, warning `audience_missing:twitch`, sem penalidade. Se as 4 fossem `null`, subscore `null` e a dimensão inteira sairia do denominador (caso Ryan/Sean/Gurudev acima).

**Ranking do exemplo:** Ryan 79,6 > Gurudev 78,9 > Sean 72,0 (e Sean ainda `gated`). O percentil-sombra com coorte=3 seria `null`+`small_cohort` (RF6) — e se fosse calculado, views_dia daria 100/50/0 para Ryan/Sean/Gurudev, jogando fora que Ryan≈Sean em magnitude: é a falha de B em miniatura (§6).

### 7.6 Fluxo na prateleira (M2, sem redesenhar o pai)

```text
tick local (sem browser): p/ cada pasta viva → monta bundle
  (atual.json campaign/1 + anexo persistido + historico.jsonl + projeção)
  → calculator → <id>/metrics.yaml → index.yaml (RF21) ganha score/gated/coverage
scraper decide/promote: inalterados; promote leva metrics.yaml p/ .clippia/scraper/ (RF9)
```

Pré-requisito M2 (do P2): o snapshot da prateleira persiste o anexo do `ParsedCampaign` (`metrics`, `cpm_max_rate_cents`, `budget_progress_bps`, `submissions_summary`, e o payload rico `launch_date/top_clips/buckets/requirement` quando coletado) num arquivo irmão ao `atual.json` — extensão do vault do pai, não novo schema de campanha. Sem anexo, as métricas dele dependentes nascem `ausente` (RF4) e o score degrada com honestidade. O mesmo anexo carrega `audience_channels` (§7.2): coleta automática na criação da pasta + refresh semanal com teto próprio (R9/Q9), ou entrada manual com `captured_at`+`source`; plataforma sem coleta fica `null` naquela plataforma (nunca 0), `audience_coverage` registrada.

## 8. Métricas de sucesso

| Métrica | Alvo | Fase |
|---|---|---|
| Exemplo §7.5 reproduzido (3 campanhas) | scores 79,6 / 72,0 / 78,9 ±0,15; Sean `gated`; `audiencia_canal: null` + `audience_missing` nas 3 (nunca subscore 0) | M1 |
| Determinismo | 2 execuções → sha256 idêntico do `metrics.yaml` | M1, M2 |
| Config inválida rejeitada | peso soma ≠100 e âncora `lo≥hi` → erro, 0 escrita | M1 |
| RF20 intacto | suíte do pai verde; filtro não lê `metrics.yaml` | M2 |
| Sensibilidade documentada | relatório com inversão do peso maior + saturação por métrica | M3 |

## 9. Riscos (S e P de 1 a 5)

| # | Risco | S | P | S×P | Mitigação | Status (V/H) |
|---|---|---|---|---|---|---|
| R1 | Views compradas/bottadas inflam `views_dia`, `slope`, `top_clips` (agência/clipper gaming) | 4 | 3 | 12 | mediana de top_clips (não média) no esforço; `concentracao_top1` pune dependência; sinalizar `views_por_aprovado` outlier no diagnóstico. Detecção real está **fora** (não-objetivo) | [H] sem caso real observado |
| R2 | Pico de lançamento infla `views_dia` (Sean: 2,58d) | 3 | 4 | 12 | warning `launch_janela_curta` <7d; `slope_recente` contrapesa quando houver série; M3 mede viés por idade | [V] §7.5 Sean |
| R3 | CPM de vitrine: tier-1 inalcançável ou MVR impossível com CPM bonitinho | 4 | 3 | 12 | `esforco_primeiro_payout` exige views reais até o mínimo; `geo_paga_frac` + warnings (`cpm_so_tier1`/`geo_outros_zero`) expõem o caso Ryan-tiktok | [V] goldens |
| R4 | Coorte pequena/enviesada (prateleira já filtrada) contamina percentil | 3 | 4 | 12 | percentil é sombra (D3); `<5` → `null`+`small_cohort`; score absoluto independe da coorte | [V] desenho |
| R5 | Âncoras mal calibradas saturam subscore em 0/100 e o ranking perde sinal | 3 | 3 | 9 | M3: relatório de saturação por métrica; gatilho D3 p/ trocar normalização; âncoras são config, não código | [H] |
| R6 | Anexo parseado não persistido (P2) → metade das métricas `ausente` na prateleira real | 4 | 4 | 16 | M2 persiste anexo ao lado do `atual.json` (§7.6); cobertura exposta no índice; <40 anula score em vez de chutar | [V] P2/P5 |
| R7 | Mexer peso vira política sem registro (quem pode, quando vale) | 2 | 3 | 6 | `config_sha` gravado em cada `metrics.yaml`; mudança de peso = edição de `settings/metrics.yaml` revisada (Q3) | [H] |
| R8 | `historico.jsonl` esparso torna `dias_folego`/`slope` ausentes por semanas | 3 | 4 | 12 | ausência é tratada (RF4); diagnóstico `gasto_dia_launch_avg` report-only dá leitura imediata sem pontuar | [V] P5 |
| R9 | Coletar seguidores por plataforma no tick (F10) multiplica fetches (até 4/campanha) × tetos do pai §7.12.2, com risco de bot-check e de roubar teto de descoberta/refresh | 3 | 4 | 12 | audiência com teto próprio `max_audience_fetches_per_run` (default proposto 10) e refresh ≤1×/semana/campanha (stale 7d), **fora** dos tetos de descoberta; fora do teto → `null`+warning, nunca trava o tick (Q9) | [H] custo real a medir na M2 |
| R10 | Handle errado/manual desatualizado (ou convidado somado ao show) distorce `audiencia_canal` | 3 | 3 | 9 | entidade travada no desenho (show principal, convidado separado nunca somado); `source`+`captured_at` obrigatórios; >90d → `audiencia_stale`; handle nunca inferido de título de material | [V] desenho §7.2 |

## 10. Decisões e alternativas descartadas

| # | Decisão | Descartado | Por quê |
|---|---|---|---|
| D1 | Score absoluto ponderado (A) + veto lexicográfico (gates) + percentil-sombra (B), §6 | Percentil como ranking; gates puros | Coorte filtrada/pequena quebra B; C não expressa trade-off. Evidência: views_dia 100/50/0 com coorte 3 (§7.5) |
| D2 | Inputs declarados por fonte; calculadora consome **bundle** (campaign/1 + anexo + histórico), sem exigir novo `campaign/2` agora | Estender `campaign/1` já, neste PRD | [V] P2: campos vivem no anexo `ParsedCampaign:47-53`; mexer no contrato canônico é do pai. M2 persiste o anexo (§7.6) |
| D3 | Percentil só vira ranking se M3 mostrar saturação (ex.: >80% das campanhas com subscore 0 ou 100 numa métrica) **e** coorte ≥10 sustentada — decisão sua (Q2) | Percentil desde o dia 1 | Estabilidade/comparabilidade (§6) |
| D4 | Ausente exclui do denominador; cobertura <40 anula o score | Ausente = 0; imputar mediana | 0 puniria campanha nova sem coleta; imputação inventa dado (O3) |
| D5 | `progresso_bps` não pontua (gate em 100% + diagnóstico); pontua `restante_log` | Pontuar progresso baixo como "frescor" | Progresso ignora o total ($9,6k a 5% ≫ $5k a 90% em oportunidade) e duplica o restante |
| D6 | Esforço usa mediana de `top_clips`, fallback média-por-aprovado com warning | Média de top_clips; exigir top_clips sempre | Mediana resiste a 1 viral comprado (R1); fallback mantém Gurudev calculável (§7.5) |
| D7 | `dias_folego` só com `historico` (≥2 pontos); média-desde-launch é report-only | Fallback launch-average pontuando | Média desde o pico de lançamento superestima gasto corrente (R2); M3 revisita com dados |
| D8 | Gates separados do RF20; piso de CPM do gate mora nesta config (default 100¢) | Reusar piso do filtro dentro do scoring | Campanha fora da descoberta (manual/promovida) precisa do veto sem reabrir o filtro do pai (Q4) |
| D9 | Pesos default: remuneração 25/fôlego 20/tração 20/alcance 10/operabilidade 15/risco 10 (§7.2) | Pesos iguais por métrica | Dinheiro-tempo-e-esforço decidem promoção; alcance desempata sem dominar. Sensibilidade M3 (Q1) |
| D10 | Audiência pontua como **média de subscores log por plataforma disponível** (âncoras próprias por plataforma); soma bruta/mediana/máximo entre plataformas ficam report-only | Soma bruta em log como métrica principal | [V] avaliação no `elicitacao-log.md` §Alcance: soma conta a mesma pessoa 4×, é dominada pela maior plataforma e pune quem tem plataforma não coletada (soma menor); média de logs por plataforma trata escala, `null` sai da média sem penalidade e amplitude só ajuda se vier com força |
| D11 | Entidade da audiência = canal/show; convidado é campo separado report-only, nunca somado | Somar show+convidado (Sean inflaria a campanha Double Coverage) | O conteúdo comprado é o do show; alcance do convidado não é replicável por episódio e distorce a comparação entre campanhas do mesmo canal |

## 11. Perguntas em aberto (de verdade)

| # | Pergunta | Default proposto (vale até responder) |
|---|---|---|
| Q1 | Pesos default de §7.2 (dimensões 25/20/20/10/15/10 e internos)? Aprova como ponto de partida para a M3 calibrar? | Valem como proposta; M3 traz sensibilidade antes de virar definitivo |
| Q2 | Coorte do percentil-sombra: pastas vivas da prateleira (pós-filtro) ou todas as descobertas incl. filtradas pelo RF20? | Prateleira viva (é o que existe em disco); incluir filtradas exigiria persistir cards reprovados — custo sem uso na v1 |
| Q3 | Quem aprova mudança de peso/âncora em `settings/metrics.yaml`? | Só você, com registro em commit; `config_sha` nos outputs torna explícito qual config gerou cada score |
| Q4 | Piso do gate de CPM: igual ao do filtro RF20 (100¢) ou mais baixo (ex.: 50¢, só veto de lixo)? | 100¢ copiando o filtro; com isso o Sean do exemplo nasce `gated` — se você preferir ranquear 75¢, baixe para ≤75 |
| Q5 | `dias_folego` pode ganhar fallback pontuável (média desde launch) depois que houver histórico real, ou fica histórico-only? | Histórico-only na v1 (D7); M3 mede quanta cobertura se perde |
| Q6 | O sort `(gated, -score, external_id)` no `index.yaml` substitui a ordenação atual do RF21 ou só adiciona colunas ao lado? | Substitui a ordem exibida; colunas cruas do RF21 permanecem |
| Q7 | `score: null` por cobertura <40 deve aparecer no índice como linha `sem_score` ou a pasta some do índice? | Linha visível `sem_score` no fim — pasta viva nunca some do índice (RF21: 1 linha por pasta viva) |
| Q8 | Âncoras de audiência por plataforma (§7.2, chute **[H]**) e peso 10 da dimensão alcance: publica assim p/ M3 calibrar com dados reais? E penalidade por cobertura parcial (`audience_coverage "2/4"` além do warning)? | Âncoras como proposta calibrável; **sem** penalidade por cobertura na v1 (default desligado — penalidade só como gate/config explícito futuro) |
| Q9 | Coleta automática de seguidores no tick (teto próprio + refresh semanal, R9) entra na M2, ou v1 da audiência é manual-only até medir o custo? | Automática com teto `max_audience_fetches_per_run: 10` e stale 7d na M2; se o custo estourar, cai p/ manual sem mudar a fórmula |

## Não verificado

- Se `historico.jsonl` da prateleira grava `total_views` cumulativo por linha (necessário p/ `slope_recente` via histórico, §7.2) — pai RF11 diz "budget gasto/total, status, participantes"; views entra pela F9 do pai. Confirmar na M2.
- `reviewer_only` como campo estruturado no payload (hoje só texto em briefs) — `carga_regras` o conta *quando existir*; frequência real a medir na M2/M3.
- Âncoras `hi` (ex.: CPM 400¢, views/dia 500k) são chute calibrável — a M3 existe para substituí-los por dados da prateleira real.
