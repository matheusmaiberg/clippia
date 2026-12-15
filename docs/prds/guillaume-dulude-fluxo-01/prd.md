# PRD — Velocidade até o clipe 01: campanha `guillaume-dulude` como prova

> Documento do subagente observador (só leitura). Tempos/fatos em `tempos.md` (mesma pasta),
> sempre com fonte. O que o executor ainda não tinha terminado até 2026-12-15 03:27:52 -03:00
> está marcado **A PREENCHER** — nada aqui inventa timestamp.

## 1. Objetivo e motivação

**Vantagem competitiva = tempo entre a campanha entrar no ar e o primeiro clipe postável.**
Quem está no pool de clipping (Content Rewards / Clipping Culture) compete por pool fixo
(nesta: **US$ 10.500**, `budget=1050000` centavos no snapshot, 0% gasto na coleta): quanto
mais tarde o primeiro clipe entra, menor a janela de views acumuladas (mínimo 1K/clipe e
10K totais p/ participar) e maior o risco de o pool fechar ou diluir.

Objetivo deste PRD: transformar o teste de fluxo completo da campanha
`guillaume-dulude` (`43c7d7af-dc09-44cd-a88a-72dfc9d61a30`, lançamento
2026-12-14T18:14:48Z) até o **clipe 01** — receita elegante `podcasts/janela-elegante`,
canal **business** do Postiz em dry-run — em um backlog priorizado de melhorias que
encurtem, de forma mensurável, o caminho URL → clipe postável nas próximas campanhas.

Contexto de negócio (usuário): ~1 mês sem faturar. O critério é **tempo-à-receita**,
não perfeição de processo. Toda proposta abaixo tem critério de aceite objetivo ligado a
minutos eliminados ou a campanhas que hoje nem são vistas.

## 2. Mapa do fluxo real medido (URL → download do ep1; resto A PREENCHER)

| # | Fase | Quando (evidência) | Duração | Onde o tempo foi gasto |
|---|---|---|---|---|
| 1 | Campanha no ar → alguém perceber | lançamento 2026-12-14T18:14:48Z (snapshot) → verificação ~03:12 de 15/12 (sessão principal) | **~9–21 h sem ninguém olhar** (sem evidência de monitoramento; o tick não a pegou — ver §3) | Descoberta passiva falhou: CPM=0 + categoria fora dos termos + Edge fora do ar na janela |
| 2 | Verificar se o scraper pegou | ~03:12→~03:16 | ~4 min | Conferir `index.yaml` (sem o ID), prateleira (sem pasta), Edge 9222 desligado, `data/browser-profile` ausente — tudo manual |
| 3 | Subir Edge pareado (CDP 9222) | ~03:17 | <1 min | Sessão do navegador é pré-requisito silencioso de tudo que segue |
| 4 | Coletar a URL avulsa | SMS até `captured_at` 03:18:45 | ~1 min + escrita do script único | **Sem CLI**: script ad-hoc com `ContentRewardsCollector` + vault (bypass RF20 por decisão do usuário) |
| 5 | Esperar o tick concorrente | 03:20:38 (`decide` barrado, 0,164 s) → 03:21:21 (fim do tick `20261215T031801`) | **~43 s de cadeado** (+ essa nova tentativa perdida) | `runs/.tick.lock` fresco bloqueia escrita de decisão alheia |
| 6 | `decide aprovar` → `promote` → alias | 03:21:42 → 03:22:03 (`decisao.yaml changed=True`) | segundos + ~1 min | Fases rápidas; promote grava pasta, snapshot, capa, `brief.txt` |
| 7 | `scraper project` | 03:23:06 erro (0,061 s) → 03:23:51 ok (0,109 s) | segundos de máquina, **minutos de humano** | Snapshot cru rejeitado (`submissions/summary/campaign=[null]`) ⇒ cópia limpa manual em Temp |
| 8 | `workflow status` ep1/ep2 | 03:24:42/03:24:44 (0,027 s/0,015 s) | ~0 | Confirma: 2 lives ⇒ `--episode` obrigatório; tudo `[falta]`; download é fase manual |
| 9 | Download ep1 (`raw.mp4`, nFxbiWD0lpY) | 03:25:01 → 03:27:41 | **160,119 s** / 557,7 MB (~3,5 MB/s) | yt-dlp serial (vídeo 433 MB + áudio 125 MB + merge); é o maior bloco de máquina até aqui |
| 10 | Download ep2 | — | — | **A PREENCHER** (sem evidência até 03:27:52; `EeSQL7M7Ps0.mp4` ausente) |
| 11 | Transcribe / units / episode_map | — | — | **A PREENCHER** |
| 12 | Momento C01 + spec elegante + pré-voo | — | — | **A PREENCHER** (pré-voo se lê no `preflight.md`, nunca no exit code) |
| 13 | Render + clip-score | — | — | **A PREENCHER** |
| 14 | Post-send dry-run (grupo business) | — | — | **A PREENCHER** |

**Totais evidenciáveis hoje:** verificação ~03:12 → ep1 baixado 03:27:40 = **~15–16 min**
(início aproximado, nota da sessão principal); snapshot 03:18:45 → ep1 = **8m55s**.
O gargalo temporal real **não** foi a máquina (decide/promote/project/status somam segundos):
foi (a) descoberta que nunca aconteceu sozinha, (b) espera de cadeado, (c) contorno manual
do snapshot, (d) download serial de 160 s — e tudo que ainda falta (transcribe→render) é
**A PREENCHER** quando o executor terminar.

## 3. Gargalos e bugs (com evidência)

### G1 — CPM=0 no parser filtra a campanha no discover · **ALTA**
Snapshot (03:18:45): `fee=800`, budget $10.500, 0 gasto — mas o CPM parseado foi **0**
(sessão principal). Com CPM=0, o tick classifica `cpm_abaixo_piso`. O tick 03:18:01
(Edge no ar) teve `cpm_abaixo_piso=3`, `created=10` **sem** o ID `43c7d7af…` na lista.
Prova per-ID de que foi este caso dos 3: **não há** (ausência de evidência ≠ prova contrária).
Impacto: campanhas boas somem silenciosamente da prateleira.

### G2 — Categoria `Entertainment` fora dos termos de discover · **ALTA**
Snapshot: `contentCategories=[{id:"entertainment",name:"Entertainment"}]`. Termos atuais
cobrem `podcast/gaming/business` (sessão principal): campanha de podcast classificada como
Entertainment pode nem entrar no conjunto descoberto. G1+G2 juntos explicam o "ninguém viu
por ~9–21 h".

### G3 — Sem CLI de coleta por URL avulsa · **ALTA**
A coleta exigiu script único com `ContentRewardsCollector` + vault da prateleira.
URL conhecida (link colado por humano) não tem caminho suportado; cada uso reinventa o
script e o bypass de RF20.

### G4 — `scraper project` rejeita snapshot com `[null]` · **MÉDIA**
Snapshot cru traz `queries."submissions/summary/campaign"=[null]` (confirmado no JSON).
Evidência: `scraper-20261215-032306-701672a3.jsonl` = `status=erro` 03:23:06; só passou
03:23:51 após cópia limpa em Temp feita na mão.

### G5 — Cadeado do tick bloqueia `decide` alheio · **MÉDIA**
03:20:38: `tick_em_execucao: cadeado runs/.tick.lock fresco…; nada foi escrito`
(`wall_s=0,164`). A decisão humana esperou o tick inteiro terminar (03:21:21) só para
gastar 0,164 s às 03:21:42. Cadeado protege a prateleira, mas não precisa bloquear decisão
(escrita pontual e idempotente).

### G6 — Edge/CDP fora do ar degrada o tick inteiro sem alarme · **ALTA**
Tick 02:59:34: `refresh_failed=19`, `discovered=0`, 20 warnings `browser_cdp_erro`.
`status=ok` no run mesmo assim. Sem sessão pareada saudável, descoberta+refresh = no-op
silencioso — exatamente a janela em que campanhas nascem.

### G7 — Campanha promovida não entra no `index.yaml` · **MÉDIA** (novo, desta rodada)
Grep `43c7d7af|guillaume` em `data/campaigns/index.yaml` às 03:27:52: **nenhum match**,
apesar de coleta+promote+project concluídos. Pasta existe; índice não. Quem consome só o
index (Studio, próximos ticks) continua enxergando a campanha como inexistente — e um
futuro tick pode tratá-la como nova/duplicada.

### G8 — Download serial por episódio; `.out` vazio não serve de telemetria · **BAIXA/MÉDIA**
Ep1 levou 160,119 s (557,7 MB); ep2 **A PREENCHER**. O `.out` do download está com 0 bytes
(mtime 03:24:59): o progresso real só aparece no `.jsonl` do `scraper` e nos mtimes de
`bruto/`. Sem paralelismo ep1/ep2 nem ep2+transcribe-ep1, o relógio soma tudo.

### G9 — Observabilidade curta dos comandos `scraper` · **BAIXA** (novo)
Chamadas curtas gravam `.jsonl` de 1 linha (`FIM`, eventos=0); o conteúdo útil vive em
`ultimas-1000.log`. Quem audita depois (este PRD) precisa cruzar 3 fontes para montar
15 min de timeline.

## 4. Propostas priorizadas (impacto × esforço; aceite objetivo)

### P1 — CPM com fallback (texto/geoRates) + nunca zerar silenciosamente · G1 · impacto ALTO, esforço BAIXO/MÉDIO
Quando o parser estruturado não achar CPM, cair para o texto da página (`inner_text`:
fee/pool) e geoRates; persistir `cpm_fonte=fallback` em vez de 0; CPM desconhecido ≠
abaixo-do-piso (classificar `cpm_desconhecido` e coletar o detalhe).
**Aceite:** replay do snapshot `2026-12-15T031845_43c7d7af.json` produz CPM > piso ou
`cpm_desconhecido` com contador próprio; nenhum `cpm_abaixo_piso` com CPM parseado = 0.
**Ganho:** campanhas como esta entram na prateleira sem humano colando URL.

### P2 — Termos de discover por categoria real (incluir `entertainment`) · G2 · impacto ALTO, esforço BAIXO
Adicionar `entertainment` ao conjunto de termos/mapeamento categoria→domínio, com o
domínio vindo do mapa `domains:` de `settings/campaigns.yaml` (já há domínio
`entertainment` no alias desta campanha).
**Aceite:** discover com a categoria retorna esta campanha; teste com fixture do snapshot.

### P3 — `scraper collect <url>` (coleta avulsa de 1ª classe) · G3+G7 · impacto ALTO, esforço MÉDIO
Comando que roda `ContentRewardsCollector` para uma URL, grava na prateleira **e**
atualiza `index.yaml` (fechando G7), com o bypass de RF20 explícito por flag/decisão
registrada — sem script único.
**Aceite:** reproduzir esta campanha do zero com um comando; `index.yaml` contém o ID;
`decide/promote/project` seguintes funcionam sem cópia manual de snapshot.

### P4 — Loader tolerante a nulls no snapshot (`project`) · G4 · impacto MÉDIO, esforço BAIXO
Normalizar `[null]`/ausências em `queries.*` na leitura (snapshot é evidência bruta;
o schema de domínio trata null como vazio), em vez de rejeitar o arquivo inteiro.
**Aceite:** `project` sobre o snapshot cru (como veio da coleta) conclui sem cópia em Temp;
teste de regressão com o fixture `[null]`.

### P5 — Alerta de sessão caída (Edge/CDP) + tick degrada visível · G6 · impacto ALTO, esforço BAIXO/MÉDIO
Health-check do CDP antes do tick: se `/json/list` não responde, emitir alerta único
(Studio/notificação) e marcar o run `status=degradado` em vez de `ok` com 20 warnings.
**Aceite:** derrubar o Edge pareado ⇒ próximo tick sinaliza degradação em ≤1 ciclo e o
Studio mostra "sessão caiu"; com Edge no ar, volta a `ok` sem intervenção.

### P6 — Cadeado granular: `decide` não espera o tick · G5 · impacto MÉDIO, esforço MÉDIO
Separar o lock de escrita da prateleira (tick) da decisão pontual: `decide` usa lock
próprio curto/fila, ou enfileira a decisão para aplicar no fim do tick com recibo imediato.
**Aceite:** com tick rodando, `decide` confirma em <5 s (aplicado ou enfileirado com id);
nesta rodada, os ~43 s de espera + tentativa perdida virariam 0.

### P7 — Paralelismo download/transcribe · G8 · impacto MÉDIO, esforço MÉDIO
Baixar ep1+ep2 em paralelo (ou ep2 enquanto ep1 transcreve); telemetria única por comando
o `.jsonl` com passos (o `.out` vazio sai de cena como fonte).
**Aceite:** download total dos 2 eps < soma serial; transcribe do ep1 começa antes do fim
do ep2 quando o arquivo já estiver fechado. (**A PREENCHER** a baseline do ep2.)

### P8 — Métrica pública "tempo-até-o-01" por campanha (index/Studio) · transversal · impacto MÉDIO, esforço BAIXO/MÉDIO
Gravar no index/snapshot da campanha: `lançamento`, `capturada_at`, `promovida_at`,
`primeiro_mp4_at`, `postavel_at` e derivar `tempo_ate_o_01`. É a meta que o pool enxerga
e que este PRD usa para cobrar P1–P7.
**Aceite:** para `guillaume-dulude`, o Studio mostra o tempo campanha-no-ar→download-ep1
hoje evidenciável (lançamento→03:27:40) e completa `postavel_at` quando o executor fechar
render+post dry-run — **A PREENCHER**.

## 5. Como medir a vantagem

**Baseline manual estimado vs. medido aqui**

| Marco | Estimativa manual típica (sem esta stack) | Medido aqui (evidência) |
|---|---|---|
| Perceber campanha nova no pool | abrir o site, garimpar, ~30–120 min (ou nunca) | ~9–21 h **sem** automação pegar (só entrou porque humano colou a URL) — é o buraco que P1+P2+P5 fecham |
| Coletar + decidir + promover + projetar | 15–30 min de cliques/cópias | 03:18:45→03:23:51 = **5m06s** de relógio, dos quais ~43 s cadeado (G5) e ~1 min contorno `[null]` (G4) |
| Baixar episódio(s) | download manual + renomear, ~10–20 min | ep1: **160,119 s** (557,7 MB); ep2 A PREENCHER |
| Transcribe→momento→pré-voo→render→post | horas de edição manual | **A PREENCHER** quando o executor terminar (não chutar) |
| **Total URL→episódio baixado** | — | snapshot→raw.mp4: **8m55s**; verificação→raw.mp4: **~15–16 min** |

**Meta para as próximas campanhas do pool (tempo-à-receita):**
- Descoberta sem humano: campanha com sessão saudável aparece na prateleira no próximo
  tick (P1+P2+P5) — eliminar a classe "9–21 h invisível".
- URL→episódios baixados: **≤10 min** com P3+P4+P6+P7 (hoje: 8m55s até o ep1 *com*
  contornos manuais; a meta é esse tempo sem contorno nenhum e com os 2 eps).
- Url→clipe 01 postável (dry-run business): teto a fixar quando o executor entregar o
  resto da timeline — **A PREENCHER** (transcribe/units/momento/pré-voo/render/post).
- Toda campanha do pool com `tempo_ate_o_01` visível no Studio (P8): o que não é medido
  não vira vantagem — e vantagem aqui é literalmente chegar antes dos outros clippers
  num pool fixo de US$ 10,5K.

## 6. A preencher quando o executor terminar

- [ ] Download ep2 (início/fim/duração/tamanho) — hoje sem evidência no log.
- [ ] Transcribe + units + episode_map ep1/ep2 (durações dos `.jsonl` correspondentes).
- [ ] Momento C01: id, trecho, hook (2 linhas), receita confirmada `podcasts/janela-elegante`.
- [ ] Pré-voo: veredito do `cortes/C01/_fontes/<v>/preflight.md` (ERRO bloqueia; exit code não manda).
- [ ] Render + clip-score (durations/nota) e caminhos dos artefatos.
- [ ] Post-send dry-run no grupo business (draft/agendamento, divergências).
- [ ] Fechar o total "campanha-no-ar → clipe 01 postável" e comparar com a meta do §5.

## 7. Rodada 2 — prevenção (2026-12-15)

Subagente de prevenção/melhoria sobre as falhas do fechamento (`tempos.md` §Fechamento):
transcrição quebrada por fsmonitor, snapshot `[null]`, beco `faces`/`track` sem
`saida.json`, SFX riser ausente só descoberto no render, `marca_dagua` default
bloqueando campanha sem watermark, momentos longos fora da banda no topo da nota,
`gancho_sem_sujeito`/`hook_features_min=0` e seed de post só com o título.

### 7.1 Implementado (com arquivo + teste)

| Item | Mudança | Teste que prova |
|---|---|---|
| (a) Loader tolerante a `null` (G4/P4) | `app/factories/scraper/cli.py::_carregar_snapshot` filtra entradas `None` das listas de `queries` (`[null]` → `[]`); escalar/não-dict não-`None` continua erro nomeado | `test_snapshot_lista_com_null_filtra_none` em `app/tests/test_scraper_writers.py` (o `test_i4_*` antigo segue verde) |
| (b) Beco spec-sem-render | `app/core/cliplayout.py::sole_version_spec` (única versão `_fontes/<v>/clip.yaml\|json` fora de `promoted_clip`); `app/factories/vision/cli.py` (`faces` e `track`) cai nela quando não há promovido | `SoleVersionSpecTests` em `app/tests/test_version_selection.py` (1 versão resolve; 2 sem promoção = `None`, nunca adivinha) |
| (c) SFX da receita no pré-voo | `app/factories/edit/render.py::audio_findings` resolve `sfx[].file` da receita e emite ERRO `sfx_ausente` nomeado (antes só `SystemExit` no render, linha ~898) | `TestSfxAusentePreflight` em `app/tests/test_render_merge_findings.py` (ausente = 1 ERRO com o nome; existente = sem achado) |
| (d) Doctor x fsmonitor | `app/factories/doctor/cli.py`: `avaliar_fsmonitor(n)` (puro) + contagem CIM de `git.exe fsmonitor--daemon`; AVISO se > 20. Verificado ao vivo: `clippia doctor` reportou 259 processos no momento da rodada | `app/tests/test_doctor_fsmonitor.py` (formato/limiar, sem depender da máquina) |
| (e) `marca_dagua` pelo brief | `app/scraper/writers/campanha_json.py::seed_marca_dagua`/`brief_proibe_marca` (regex PT/EN: proibição perto de watermark/logo/marca d'água/on screen) semeia `"nenhuma"` só se a chave estiver ausente, preservando as demais; ligado em `scraper project` (`app/factories/scraper/cli.py`, resultado `marca_dagua_semeada`). Limite honesto: o texto lido é `campaign.briefing.description` do snapshot — brief fora do snapshot não é varrido | `test_seed_marca_dagua_en_e_pt_preserva_chaves` em `app/tests/test_scraper_writers.py` |
| Handles p/ CTA do seed | `handles` opcional em `.clippia/campanha.json` (`app/core/policy.py::CampaignPolicy.handles`, `app/core/campaign_cfg.py`); `app/factories/edit/post.py::seed` monta "Follow @handle for more" SÓ quando falta `caption_short` | `test_handles_da_policy_entram_no_seed_sem_caption` em `app/tests/test_campaign_policy.py` |

Prompts (publicados como versão nova — os sha1 existentes são congelados, ver
`app/tests/test_moments_llm_banda.py::SHA1_EXISTENTES`; editar no lugar quebraria o cache):
- `app/prompts/nota_v3.md` (novo; `nota_v2` intacto): teto de nota 4 + riscos
  `fora_da_banda`/`faixa_excluida` quando duração está fora da banda da campanha ou o
  trecho cai em exclusão do brief/REGRAS (causa-raiz: m613 107 s e m153 88 s no topo).
- `app/prompts/moments_v3.md` (novo; v1/v2 intactos, entrada em `app/prompts/index.json`,
  leitor trocado em `app/factories/moments/llm.py`): regra 8 — banda/tom/exclusões do
  brief como corte, não como gosto; `overlay` nomeia o sujeito se a fala dos 3 s não nomeia.
- `app/prompts/creator_v4.md` (novo; `creator_v3` intacto): `hook_text` DEVE nomear a pessoa
  real na 1ª linha quando a fala inicial não nomeia (`gancho_sem_sujeito`); CTA/handle só
  entra literal quando o brief da campanha manda explicitamente.
- `app/tests/test_swarm_metrics_nota.py::PromptNotaV2Tests` atualizado p/ a versão corrente 3.

### 7.2 Resultado dos testes (sem inventar)

- Focados das áreas mexidas (`test_scraper_writers`, `test_version_selection`,
  `test_render_merge_findings`, `test_doctor_fsmonitor`, `test_campaign_policy`,
  `test_post_json`, `test_swarm_metrics_nota`, `test_moments_llm_banda`):
  **205 testes OK** (rodada em 2026-12-15, `python -X utf8 -m unittest ...`).
- `clippia prompts-check`: **20 prompts, 0 erros** (34 suspeitas de prompt inline pré-existentes).
- `clippia test` (suíte inteira, antes da publicação de versões novas dos prompts):
  1.865 testes, **5 falhas** — nenhuma das 5 era dos itens (a)–(e): eram 3 de sha1 de
  prompt (resolvidas pela publicação de versões novas acima), o golden de replay
  (`test_swarm_replay`) e o golden de medidas (`test_swarm_medidas`). Os dois goldens
  **seguem falhando e foram provados pré-existentes nesta árvore**: revertendo
  `nota_v2.md` ao original o replay falha igual (22 com nota/1 sem), e o pool/medidas
  não leem nenhum prompt desta rodada. A árvore já estava suja com mudanças da sessão
  principal (`settings.py`, `factories/campaign/*`, `postsend.py` etc.) — investigar
  esses dois goldens é pendência separada, não desta rodada; NÃO atualizar golden sem
  saber qual mudança de funil é a causa.

### 7.3 Propostas priorizadas que ficaram (impacto x esforço; aceite objetivo)

| # | Proposta | Origem | Impacto x esforço | Aceite |
|---|---|---|---|---|
| P1 | CPM fallback (texto/geoRates), `cpm_desconhecido` ≠ 0 | G1 (§4) | ALTO x BAIXO/MÉDIO | replay do snapshot 031845 sem nenhum `cpm_abaixo_piso` com CPM=0 |
| P2 | Termos de discover incluem `entertainment` | G2 (§4) | ALTO x BAIXO | discover retorna a campanha desta rodada com fixture do snapshot |
| P3 | `scraper collect <url>` de 1ª classe (+ `index.yaml`, G7) | G3/G7 (§4) | ALTO x MÉDIO | reproduzir esta campanha com um comando; index contém o ID |
| P5 | Alerta de sessão caída (Edge/CDP) no tick | G6 (§4) | ALTO x BAIXO/MÉDIO | derrubar o Edge ⇒ degradado visível em ≤1 ciclo |
| P6 | Cadeado granular p/ `decide` | G5 (§4) | MÉDIO x MÉDIO | `decide` confirma em <5 s com tick rodando |
| P9 | **Stale de catálogo de assets** (`missing:false` com arquivo ausente — foi o caso do riser) | fechamento | ALTO x BAIXO/MÉDIO | `assets-check`/catálogo marca `missing:true` quando o sha1/path não existe no disco; teste com fixture de catálogo adulterado |
| P10 | **Silhueta do fsmonitor**: doctor detecta (feito), falta o alarme recorrente + limpeza assistida | fechamento | ALTO x BAIXO | doctor/workflow status avisa >20 sem comando manual; opção `--stop` listando repos antes de parar qualquer daemon |
| P11 | Goldens de replay/medidas divergentes na árvore atual | §7.2 | MÉDIO x BAIXO (diagnóstico) | identificar a mudança de funil causadora (provável: alterações em voo da sessão principal) e só então atualizar golden de propósito, com o motivo registrado |
| P12 | Varredura do brief completo p/ `marca_dagua` (hoje só `briefing.description`) | §7.1(e) | MÉDIO x BAIXO | `scraper project` cobre também o texto que vira `REGRAS.md`/`brief_text` quando ele existir no snapshot |

Nota: P4 (loader `[null]`) saiu do backlog — implementado em (a). O beco
`faces`/`track` (§7.1b) também saiu do backlog de propostas.

## 8. Rodada 3 — YAML 100% + encode fast (2026-12-15)

Subagente de auditoria YAML + documentação. **Decisão do usuário:** “quero a yaml
100% implementada daqui pra frente e toda a documentação atualizada sobre a receita”
— receita declarativa no YAML mandando, código sem defaults mágicos divergentes,
docs refletindo isso. Divisão explícita de trabalho: **este subagente** ficou com
auditoria + correções fora do encode (`captions.py`) + documentação; o **subagente
de encode** (em paralelo) com preset `fast` nos `recipe.yaml`/defaults de encode.
Território respeitado: nenhum `recipe.yaml`, nenhum bloco/seção `encode` do schema
`recipe-1`, nenhum caminho de encode em `graph.py`/`render.py` foi editado aqui.

### 8.1 O que foi verificado (com evidência)

Auditoria knob a knob em 3 receitas (`podcasts/janela-elegante`, `podcasts/dividido`,
`gaming/gameplay`), cruzando `recipe.yaml` vivo × schema `recipe-1` × leitores em
`captions.py`/`graph.py`/`render.py`/`montar.py`/`track.py`/`recipe.py`. Tabela
completa (knob → onde mora → divergiu?) no lar canônico
`docs/planejamento/arquitetura/19-receitas-podcast-e-regras.md`, seção
“YAML 100%: quem declara o quê”. Achados, em resumo:

| Achado | Evidência | Estado |
|---|---|---|
| `line2_font` sem `line2_color` caía no amarelo `YEL` silencioso | `captions.py` (antigo `:126`) | **Corrigido** (erro nomeado) |
| `eyebrow_color`/`eyebrow_size` tinham defaults mágicos (`969696`/`28`) | `captions.py` (antigo `:113,120`) | **Corrigido** (exige declarar) |
| Cor do ponto do eyebrow tinha dourado `F8CD43` hardcoded como último fallback | `captions.py` (antigo `:114`) | **Corrigido** (cadeia só de declarados) |
| `captions.enabled` ausente: runtime default `True` vs `derive_layers` `bool(...)`=False | `captions.py:40` × `recipe.py:110`; `layers:` de `dividido`/`interludio` diz `false` | **Proposta Y1** (muda golden — não forçado) |
| `watermark.width` declarado sofre fator **0.9 fixo no código** (elegante: 410→369) | `graph.py:1019-1025` | **Proposta Y2** (território do grafo) |
| `tracking` sem preset = 14 parâmetros em `track.DEFAULTS`, invisíveis no YAML | `vision/track.py:25-35` | **Proposta Y3** |
| `steps[]` morto em `dividido`/`gameplay` (espelha knobs, declara `top-left` que o schema não aceita) | `recipe-1.schema.json:934-937` (`deprecated`) | **Proposta Y4** |
| `hook.fade_*` lido com `hk[...]` mas não exigido pelo schema (omitir = `KeyError`) | `captions.py:105` × schema `:434-440` | **Proposta Y5** |
| `framing.mask` nem é propriedade do schema (passa por `additionalProperties: true`) | `recipe-1.schema.json:193` | **Proposta Y5** |
| Resto (`speed`, loudnorm, sfx, `dead_air`, fontes via cadeia de required, `case`/`align`/`margin_r`/`back_alpha` documentados) confere: código obedece ao YAML | ver tabela no doc 19 | Sem divergência |

Camadas confirmadas no código: schema `recipe-1` → `recipe.yaml` vivo (+ presets
`captions`/`tracking` como base) → snapshot `_fontes/<v>/recipe.yaml`
(`core/cliplayout.py:178,219`) → `overrides:` do spec (`recipe.py:176-183`,
`render.py:849`) → `campanha.json` só p/ regra de campanha (`core/policy.py`).
Encode: na data desta auditoria as raízes já declaravam `preset: fast, crf: 20`
(trabalho do subagente de encode, em voo) e variantes herdam por `extends` —
política registrada no doc 19, sem este subagente tocar nos arquivos.

### 8.2 O que foi implementado aqui (só `captions.py` + testes)

| Mudança | Arquivo | Teste |
|---|---|---|
| Ramo elegante: eyebrow presente exige `eyebrow_color` + `eyebrow_size` declarados (erro nomeado `hook.<campo>`); saiu o cinza/tamanho mágico | `app/factories/edit/captions.py:112-118` | `test_eyebrow_sem_cor_ou_tamanho_eh_erro_nomeado` (2 subtests) |
| Cor do ponto: `eyebrow_dot_color` → `line2_color` → `eyebrow_color` (só declarados); saiu o `F8CD43` hardcoded | `app/factories/edit/captions.py:118` | `test_elegante_l2_georgia_dourada_sem_eyebrow` (existente, segue verde: a elegante declara o ponto) |
| `line2_font` declarado sem `line2_color` = `SystemExit` nomeado, nunca `YEL`; o `YEL` fica só no ramo simples/eyebrow-sem-line2_font (clássico documentado) | `app/factories/edit/captions.py:130-132` | `test_l2_font_sem_line2_color_eh_erro_nomeado` |

Resultado: `py -3.12 -m pytest app/tests/test_editing.py -q` → **17 passed**
(+2 subtests), 1 warning pré-existente de deprecação de alias. Nenhuma receita do
repo mudou de comportamento: só `janela-elegante` usa `line2_font`/`eyebrow` e
declara os três knobs (`recipe.yaml:107-121`).

### 8.3 Propostas priorizadas que ficaram (impacto × esforço; aceite)

| # | Proposta | Impacto × esforço | Aceite |
|---|---|---|---|
| Y1 | Semântica única p/ `captions.enabled` ausente: virar **required no schema** (receita declara true/false) e alinhar `derive_layers` ao runtime — hoje `dividido`/`interludio` omitem e as duas leituras divergem (`captions.py:40` vs `recipe.py:110`) | ALTO × MÉDIO (mexe em golden de `interludio` + em specs antigos em `Cortes\`) | `validate` acusa receita sem `enabled`; `test_editing` verde sem default escondido; wraps: nenhum clipe muda sem regenerar golden de propósito |
| Y2 | Fator 0.9 do watermark (`graph.py:1025,1031`) vira knob declarado (`watermark.scale` no YAML) ou é removido, com `width` valendo literal | MÉDIO × BAIXO | elegante declara 410 e o filtro sai com 410 (ou com o fator declarado); golden atualizado com motivo registrado |
| Y3 | `tracking` resolvido visível: `clippia recipe <nome>` (ou snapshot) mostrar os 14 valores efetivos de `track.DEFAULTS` mesclados, ou o preset `agil` virar o default declarado das receitas com tracking | MÉDIO × BAIXO | receita com tracking imprime a config efetiva completa; `track.json` inalterado |
| Y4 | Remover `steps[]` das receitas vivas (campo morto; schema já marca `deprecated`) + fixture de paridade antes | BAIXO × BAIXO | `grep steps` nas receitas = 0; filtros byte-idênticos; `clippia validate` sem AVISO `campo_obsoleto` |
| Y5 | Schema fecha os buracos: `fade_in/out_ms` em `required` do hook (o código já cobra) e `framing.mask` como propriedade declarada (hoje passa por `additionalProperties: true`) | BAIXO/MÉDIO × BAIXO | erro de carga nomeia `$.hook.fade_in_ms`/`$.framing.mask.*` em vez de `KeyError` no render / campo invisível |

### 8.4 Nota de divisão com o subagente de encode

Paralelo e **sem sobreposição de arquivo**: ele edita `recipe.yaml` (preset `fast`)
e defaults/bloco `encode`; aqui só `captions.py`, `test_editing.py` e docs.
Único ponto de contato: o doc 19 registra a política de encode (“`fast`, crf 20,
declarado por receita-raiz”) — se o valor final divergir (outro preset/CRF), a
correção é de 1 linha naquela política, sem tocar em código desta rodada. Risco
residual: a árvore já estava suja com as edições dele (15 `recipe.yaml`) quando
esta auditoria leu os valores — por isso o doc registra a **política**, não uma
tabela arquivo-a-arquivo de presets.

## 9. Rodada 5 — loop de perfeição do builder (2026-12-15)

Subagente de perfeição de processo (loop analisa→corrige→testa→repete) sobre os
atritos reais do C01/C02. Território: `factories/edit/*` (builder/montagem),
`core/cliplayout.py` (caminhos/validação de pasta) e o `--spec` de
`faces`/`track` (item 5). Fora do território e intocado: scraper/collect/CPM,
retry Postiz, stderr de download, doctor/fsmonitor, transcribe, `recipe.yaml`.

### 9.1 Tabela atrito → causa → correção → verificação

| # | Atrito | Causa | Correção (arquivo + teste) | Ciclo |
|---|---|---|---|---|
| 1 | Pasta vazia `002` envenena o id (`--id C002` falha: "pasta 002 não é um clipe válido") | `folder_name` sem título gera `002`, mas `layout_of` só reconhecia `NNN Título`; e `clip_dir` criava a pasta antes de validar (`_brolls_do_clip_existente` no montar + ordem em `cmd_clip`) | `core/cliplayout.py`: `layout_of` aceita `NNN` puro + `remove_empty_clip_folder` (rollback só sem nenhum arquivo e com nome de clipe); `montar.py`: `_brolls_do_clip_existente` não cria pasta (e lê `clip.yaml` via `spec_path`); `edit/cli.py#cmd_clip`: valida o spec ANTES de criar a pasta e faz rollback se a persistência falhar sem efeitos. Teste `PastaVaziaTests` em `test_builder_perfeicao.py` | focados ciclo 2 OK; prova 1a/1b VERDE |
| 2 | `--moment` de história contínua: 8 emendas, 3× `emenda_em_fala` | `segments_from_units` abria um span por filler cortado, sem teto de trechos | `resolve.py`: `MAX_SPANS=7` (6 emendas, o teto do `emendas_demais`) — acima disso junta os adjacentes de menor vão de origem (o filler curto do vão volta a tocar em vez de picotar a fala); `preflight.py#seam_findings`: ERRO de emenda ganha sugestão acionável com as palavras dos dois lados ("junte os trechos ou mova para a pausa entre «X» e «Y»"). Teste `AgrupamentoBuilderTests` | focados OK; prova C097 = 7 trechos |
| 3 | Snap come palavra na borda ("swimming."→"for", final truncado→`final_incompleto`) | `_word_in_range` só barrava palavra INTEIRA entre as bordas; candidato no interior da palavra passava e o vale mais fundo vencia | `seams.py`: `_inside_word` (nunca pousa no interior), janela expande até cobrir a palavra inteira + silêncio seguinte/anterior, e entre vales ≤ limiar prefere EXPANDIR (manter a palavra); `preflight.py#narrative_findings`: cauda de pausa real (≥0,6 s após a última palavra) não é mais `final_incompleto`. Testes `SnapPalavraTests` + `Seams` em `test_parts.py` atualizado para o novo contrato | ciclo 1: 2 falhas (preferência de vale/preferência de expansão) → corrigido; prova C096 fim fora da palavra, sem `final_incompleto` |
| 4 | `--segs`/`--units` exigem `phases` manual (ERRO `fases_obrigatorias`) | Builder só gerava `phases` para momento com `parts` | `resolve.py#phases_default` + `montar.py`: corte estendido (≥4 trechos e ≥40 s finais) sem parts ganha phases default na ordem de reprodução (1º=hook, último=payoff, miolo=setup/tension; se o 1º trecho passa do teto de gancho, hook é cortado em `HOOK_MAX_S` e o resto vira setup), validado por `core/phases.validate_phases` antes de gravar; ERRO segue só para spec montado à mão sem phases (mensagem atualizada). Teste `PhasesDefaultTests` | focados OK; prova C096 `phases=['hook','setup','tension','payoff']` |
| 5 | Janelas de câmera exigem medição manual; `faces --write` só resolve spec com versão única/promovida | Resolução por pasta não tinha bypass para a versão certa | `factories/vision/cli.py`: `spec_explicito()` + `--spec <clip.yaml\|json>` em `faces` e `track` (contorna a resolução por pasta; saídas `faceboxes.json`/`*.track.json` junto ao spec; `--clip` dispensável com `--spec`, obrigatório sem ele). Comportamento sem a flag intacto. Teste `VisionSpecTests` (helper + integração de `cmd_faces` com `--write` e pasta ambígua 2× nº1) | focados OK; `test_cli_registry` verde com os parsers novos |
| 6 | C02: `dur_s=45,3 > 45` e `pauses_ge_350ms=6` no clip-score | Não é defeito de gate: as metas já são `sev: aviso` (relatório, nunca trava) | **Decisão documentada, sem mudar número**: `dur_s` 20..45 é faixa genérica; a `janela-elegante` é desenhada para ~45 s (o 45,3 do C02 é desenho+padding, ver `segments`/`dead_air_report` da versão d), e pausas de 350–450 ms ficam abaixo do `min_gap_s=0,45` do `dead_air` da receita (pausa natural de fala, não tempo morto removível — no C02 o dead_air removeu só 0,595 s em 1 vão). Relaxar a meta ou apertar o dead_air sem mediana de referências do gênero seria perseguir o relatório. Registrado em `nota_dur_pausas` de `docs/planejamento/03_estilo/metas.json` | avaliação com evidência do spec real (leitura); nenhum código de score alterado |

### 9.2 Verificação (ciclos do loop)

- **Ciclo 1** (focados novos + `test_parts.Seams` + `ResolveTests`): 10 OK, 2 FAIL
  (preferência entre vales do snap; expectativa do teste antigo) e 1 ERROR de
  import no teste de visão → correções no snap (preferir expandir entre todos os
  vales ≤ limiar), no teste antigo (novo contrato: expandir até o fim da palavra)
  e no import (`factories.vision.face`).
- **Ciclo 2**: `test_builder_perfeicao + test_parts + test_editing + test_cliplayout
  + test_cliplayout_write` = **120 testes OK**.
- **Suíte das áreas mexidas**: os acima + `test_phases + test_scorecard_cards +
  test_cli_registry + test_render_merge_findings` = **179 testes OK**. Única
  falha ao incluir `test_version_selection`: erro **pré-existente fora deste
  território** (`test_post_seo_usa_spec_promovido...`: o mock local de
  `seo.compose` não aceita o kwarg `brands` que `post.py`/`post_io.py` — trabalho
  em voo de outra frente, arquivos não tocados aqui — passaram a passar). Não
  corrigido aqui para não invadir a frente paralela.
- **Prova barata do processo** (sem renderizar clipe real, sem escrever em
  `Cortes\` de campanha real): script em temp (`prova_rodada5.py`, fora do repo)
  montando campanha fake sintética (transcrição/unidades/wav gerados) e rodando
  o `cmd_clip --preflight-only` real em 3 cenários — **VERDE**: (1a) tentativa
  `--id C099 --units u9998-u9999` falha sem criar pasta; (1b) pasta vazia `098`
  pré-existente não envenena mais `--id C098`; (2) `--units` contínuo com fillers
  monta em 7 trechos; (3/4) `--segs` manual terminando no meio de "today."
  (4 trechos, ≥40 s finais) sai com fim expandido para fora da palavra, sem
  `final_incompleto`/`emenda_em_fala`/`fases_obrigatorias` no `preflight.md` e
  com `phases` default gravado. AVISOs restantes são de conteúdo sintético
  (gancho sem sujeito etc.), fora dos atritos desta rodada.

### 9.3 O que ficou de fora (e por quê)

- **Render real do processo novo**: instrução da rodada era provar sem renderizar
  clipe real; o render segue o mesmo caminho de sempre a partir do spec.
- **`KeyError` para unidade inexistente no montar** (`--units u9998-u9999` estoura
  traceback cru em `idx.span`): observado na prova, é atrito real mas fora da
  fila 1–6; vira pendência (converter para `SystemExit` nomeado em
  `resolve`/`montar`) em vez de correção silenciosa aqui.
- **Falha `test_version_selection` × `post_io` (`brands`)**: frente paralela em
  voo (`post.py`/`post_io.py` não são deste território); corrigir o mock é da
  frente dona do post.
- **Metas do scorecard (item 6)**: decisão de não ajustar — ver §9.1#6. Se o
  usuário quiser banda por receita (ex.: elegante 25..50 s), é uma entrada nova
  em `metas.json` por receita + `grade()` ciente da receita, com mediana de
  referências do gênero como evidência.
- Itens do outro subagente em paralelo (scraper collect/CPM, retry Postiz,
  stderr de download, doctor/fsmonitor, transcribe): intocados por partição.

## 9. Rodada 4 — erros, reparos e eficiência (2026-12-15)

Subagente único de análise de erros + reparos (itens A–G abaixo). Fontes relidas:
`tempos.md`, Rodadas 1–3 deste PRD, doc 19, `.cache/clippia/*.jsonl` recentes,
`data/campaigns/runs/*.json` e o snapshot real da campanha em
`Cortes/podcast/guillaume-dulude/dr-guillaume-dulude/.clippia/scraper/snapshots/2026-12-15T031845_43c7d7af.json`
(somente leitura). Fixes já entregues nas rodadas anteriores **não** foram refeitos.

### 9.1 Tabela erro → causa-raiz → veredito

| # | Erro (sessão guillaume) | Causa-raiz confirmada | Veredito |
|---|---|---|---|
| 1 | Tick não pegou a campanha (`cpm_abaixo_piso`); categoria Entertainment fora dos termos | **CPM não existe no payload real**: walk no snapshot `031845`: sem `cpmMaxRateCents`/`cpmRateCents`/`geoRates`/`rateCents`; `payout-terms/mine=[]`; `configuration.payoutModel` só lista plataformas; `configuration.fee=800` existe mas sem semântica confirmada de CPM (não virou fonte — chute proibido). Parser devolve `None` e `_motivo_filtro` tratava `None` como abaixo-do-piso | **CPM corrigido (D)**; termos de discover (P2) **seguem abertos** |
| 2 | Transcribe 3.583 s após 4 falhas `mkl_malloc` (1.176 daemons fsmonitor = 43,6 GB) | Daemons `git fsmonitor--daemon` destacam e acumulam; doctor já avisava (>20) mas a limpeza era manual (PowerShell na mão, ~3,5 min). Hoje: 7–9 processos (recorreu em escala menor) | **Limpeza de 1 comando (F)**; velocidade do transcribe medida (E, §9.3) |
| 3 | Download ep2 falhou (`yt_dlp_falhou`) sem stderr | O adapter **montava** a cauda do stderr na mensagem do `DownloadError`, mas `stage._aplicar_entrada` gravava só `failed:<code>` — a mensagem morria no catch | **Corrigido (C)** |
| 4 | Postiz 503/502 HTML → só “postiz não devolveu JSON”, sem retry; várias tentativas manuais | `_json` descartava a saída inteira quando não achava `{`/`[`; leituras (grupos/lista) sem retry | **Corrigido (B)** |
| 5 | Cadeado do tick bloqueou `scraper decide` por ~43 s | `decide` respeita `runs/.tick.lock` fresco (desenho F2) e não adquire lock próprio | **Segue proposta P6** — fora do escopo A–G desta rodada; o `collect` novo **não** adquire o cadeado do tick (escrita pontual atômica, ver risco §9.7) |
| 6 | TikTok via Postiz: `App not approved for public posting` | App TikTok do Postiz self-hosted sem aprovação de posting público; contorno foi upload direto no TikTok Studio (browser), sem runbook | **Runbook §9.4 (G)** |
| 7 | Janela de 30 min do Content Rewards p/ submeter pós-postagem | Regra da plataforma; nosso YouTube estourou a janela e o caminho manual “Colar link” aceitou | **Runbook §9.4 (G)** |
| 8 | Guarda de identidade não via mudança de código (captions) nem de encode | Encode já entrou no `content_hash` na sessão anterior (fix registrado, não refeito); captions segue fora — re-render pós-fix de captions ainda gera spec “igual” | **Parcial/pré-existente**: encode coberto; captions no hash = proposta nova R4-1 (§9.6) |

### 9.2 O que foi implementado (arquivo + teste)

| Item | Mudança | Teste que prova |
|---|---|---|
| **A — `scraper collect <url>` (P3)** | `app/scraper/tick.py::run_collect_url` + `external_id_do_target`: URL explícita coleta via `_Tick._coletar`/`_persistir_coleta` (vault snapshot/atual/histórico, projeção `campanha.yaml`, `decisao.yaml` candidata, brief, capa, `index.yaml` regenerado) **sem filtro RF20 nem teto de pastas**; pasta existente ⇒ `ja_existente` antes de navegar/montar provider (zero escrita). `app/factories/scraper/cli.py::cmd_collect` (espelha `cmd_tick`: `_construir_provider_live` + `HttpFetcher`; sem provider = `browser_indisponivel` nomeado, nunca finge coleta) + registro `collect` no parser | `app/tests/test_scraper_collect.py` (novo, 4 testes): pasta completa mesmo com CPM 10¢ < piso; 2ª coleta na mesma URL = `ja_existente` com árvore byte-idêntica e zero navegação; dedupe do CLI nem monta provider (factory explosiva); target sem UUID recusa sem escrever |
| **B — Postiz resiliente** | `app/factories/campaign/postsend.py`: `_trecho` (≤200 chars, `chave=valor` mascarado) entra em toda mensagem de `_json` (sem JSON e JSON ilegível); `_postiz_json` com retry curto (backoff 1 s/2 s via `SLEEP` injetável) só nas leituras (`_grupos`, `_canais`, `cmd_postiz_accounts`) — `posts:create`/`upload` fora (escrita não duplica); erro permanente sai intacto na 3ª tentativa | `PostizResilienteTests` em `app/tests/test_post_send.py`: trecho 502 na mensagem sem vazar segredo; 502→200 com 2 chamadas e `esperas=[1]`; 401 permanente nomeado após retries |
| **C — Download diagnosticável** | `app/scraper/download/stage.py`: `DownloadEntryResult.detalhe` (cauda ≤400 chars sanitizada da mensagem do `DownloadError`) vai ao manifesto do run; CLI imprime e devolve `detalhe` por entrada. Exceção genérica: **só o nome do tipo** (mensagem nunca vaza — garantia F5 preservada) | `DownloadDetalheTests` em `app/tests/test_scraper_download.py`: manifesto com “HTTP Error 403”, sem segredo; teste F5 pré-existente (`test_excecao_generica_...sem_vazar_mensagem`) segue verde |
| **D — CPM desconhecido (P1)** | `app/scraper/tick.py`: `_motivo_filtro` separa `cpm_desconhecido` (None/0, **após** passar restante/progresso) de `cpm_abaixo_piso` (CPM real < piso, continua barrando); contador `cpm_desconhecido` em `CONTADORES_INICIAIS` + impressão no `cmd_tick`; `_faltam_campos` trata CPM 0 como ausente (força detalhe). Campanha com CPM desconhecido entra como **candidata** (triagem humana), não some | `test_cpm_desconhecido_nao_eh_abaixo_do_piso` em `app/tests/test_scraper_tick.py`: None/0 ⇒ `cpm_desconhecido`; 50¢ ⇒ `cpm_abaixo_piso`; desconhecido + restante baixo ⇒ `orcamento_restante_baixo`; `_faltam_campos(0/None)=True` |
| **F — `doctor --fix`** | `app/factories/doctor/cli.py`: `selecionar_orfaos_fsmonitor` (pura: idade ≥ 1 h **e** pai morto/fora da lista) + `_listar_fsmonitor` (CIM→`{pid,ppid,criado_ts}`) + `--fix` dry-run por padrão, `--apply` para um `Stop-Process` por pid selecionado com erro isolado por pid. Verificado ao vivo: `clippia doctor --fix` listou 9 daemons, 0 selecionados (conservador), sem parar nada | `SelecaoOrfaosTests` em `app/tests/test_doctor_fsmonitor.py` (+ aviso do doctor agora aponta o `--fix`) |
| **E (parcial)** | `app/factories/transcribe/cli.py`: help de `--batched` documenta a medição e o “não é default”. **Nenhum default trocado** (ver §9.3) | — (medição, sem mudança de comportamento) |

Testes focados das áreas mexidas: **170 passed** (`test_scraper_collect`,
`test_scraper_tick`, `test_post_send`, `test_scraper_download`,
`test_doctor_fsmonitor`, `test_scraper_writers`, `test_scraper_parse`,
`test_workflow_doctor`) + **95 passed** nas vizinhas (`test_scraper_collector`,
`test_campaign_tracking_postiz`, `test_post_cli`, `test_scraper_promote`,
`test_scraper_decide`). Nenhum prompt tocado (`prompts-check` não aplicável).

### 9.3 Medição do transcribe (slice de 45 s, ep1 guillaume, saída em Temp)

Config atual: fsmonitor limpo, wav `transcricao/audio/ep1.wav`, `run(limit=45)`:

| Config | Bloco (45 s) | Total c/ load | Palavras | Texto |
|---|---|---|---|---|
| `medium.en`, threads=4 (**atual**) | **23 s** (1,97x) | 33,1 s | 143 | referência — 11 segmentos |
| `medium.en`, threads=8 | 25 s (1,77x) | 34,2 s | 143 | idêntico ao atual |
| `medium.en`, threads=4, `--batched` | **17 s** (2,57x) | 23,6 s | 143 | **diverge**: funde em 2 segmentos, perde “a” (“create relationship”) e muda timestamps |

Leitura: threads=8 não ganha (pior dentro do ruído); batched é ~26% mais
rápido no bloco, **mas muda o artefato** (segmentação + palavras), o que
quebra a premissa “transcrição é fonte da verdade” e exigiria revalidar
units/goldens — por isso **não** virou default em silêncio. Extrapolação
honesta: se um dia validado, 3.583 s → ~2.650 s (**−15 min/episódio**);
hoje o ganho seguro entregue é **0** (só a medição + help). Correção a uma
leitura anterior: o ep1 tem ~117 min de wav (225 MB a 16 kHz mono), não
~75 min — 3.583 s a ~1,97x fecha com ~117 min de áudio.

### 9.4 Runbook curto — TikTok direto + submissão no CR (G)

Enquanto o app TikTok do Postiz não for aprovado (`App not approved for
public posting`), o caminho é **direto no Studio**; o resto continua pelo Postiz:

1. **Postiz** (`clippia post-send --confirm`): YouTube/Facebook/Instagram/X do grupo
   da campanha, como hoje. O TikTok falha com erro nomeado — esperado, não retry.
   **Atualização Rodada 8 (§12):** o `post-send` agora cria UM post agrupado via API
   HTTP (`POST /public/v1/posts` com `posts[]`), com fallback CLI nomeado em recusa
   da API; a política de canais não muda (TikTok segue manual enquanto o app não for
   aprovado — a API não contorna a aprovação do provedor).
2. **TikTok Studio** (browser, conta da campanha): Upload → o MP4 da versão →
   legenda = `caption_short`/`titulo` do `post.yaml` da versão → Publicar.
   Exemplo trabalhado (C01 guillaume): https://www.tiktok.com/@menthalithy/video/7719614844508343570
3. **Content Rewards — submeter em < 30 min** da postagem em **cada** plataforma
   paga: abrir a campanha → Envios/Submeter → colar a URL do post. Estourou a
   janela? O caminho manual **“Colar link”** aceitou mesmo assim nesta campanha
   (YouTube `Ay5X9bWvgks` submetido assim) — usar sem pânico, mas mirar < 30 min.
4. Registrar a URL manual no tracking da campanha (`url_post`/postiz_id quando
   houver) p/ o `metrics`/submitter enxergarem os dois caminhos.

Exemplo C01 (2026-12-15): YouTube publicado via Postiz
(`cmxp0s4x0001uqpb29ii8seb8`) + submetido no CR; Facebook publicado (fora do CR);
TikTok direto no Studio + submetido no CR (“Clipe enviado”).

### 9.5 Ganho de eficiência por item (conta explícita)

| Item | Antes (medido/estimado) | Depois | Ganho por campanha |
|---|---|---|---|
| A `collect` | Script único ad-hoc (`ContentRewardsCollector`+vault na mão) + bypass manual de RF20: escrita+debug do script não cronometrados em `tempos.md`; coleta em si ~1 min | 1 comando (`clippia scraper collect <url>`), ~1 min de coleta | **~10–20 min** de retrabalho de script eliminados (estimativa declarada — o script desta sessão não foi cronometrado) |
| B Postiz | Dry-run custou ~20 s após 2 falhas + “várias tentativas manuais” na queda (sessão principal) | Retry automático 1 s/2 s absorve a queda curta; erro real visível na 1ª leitura | **~5–10 min** numa campanha com queda do Postiz (estimativa); erro diagnosticável sem re-rodar na mão |
| C Download | ep2 falhou mudo: diagnosticar = reler código/log e re-baixar no escuro (≥160 s/ciclo do ep1) | Manifesto do run já traz a cauda do stderr | **≥3–5 min** por falha de download (1 ciclo de re-download evitado) |
| D CPM | Campanha invisível por **~9–21 h** (lançamento→percepção humana) | Entra como candidata no próximo tick (com os demais filtros aprovando), sem humano colar URL | **Horas de latência** eliminadas na classe “CPM ausente” — é tempo de janela de pool, não de mão de obra |
| E Transcribe | 3.583 s/episódio (dominante: ~60 min de ~75+ min de processamento) | Sem mudança de default validada | **0 hoje**; −15 min/episódio **se** batched for validado (proposta R4-2) |
| F doctor --fix | Limpeza manual de 1.045 daemons: **~3,5 min** (cronometrado) + 4 tentativas de transcribe perdidas antes | `clippia doctor --fix` (lista) + `--apply`: segundos | **~3,5 min + as 4 tentativas** por incidente de acúmulo |
| G Runbook | Descoberta por tentativa (app não aprovado, janela CR) dentro da sessão | Passo a passo §9.4 | **~10–15 min** de tropeço eliminados na 1ª campanha com TikTok/CR (estimativa) |

Soma conservadora de mão de obra: **~25–45 min/campanha** (A+B+C+F+G) +
latência de descoberta (D) — contra um total medido de ~75 min de
processamento dominado pelo transcribe (E segue dono do relógio).

### 9.6 O que ficou pendente (propostas priorizadas com aceite)

| # | Proposta | Origem | Aceite |
|---|---|---|---|
| R4-1 | `captions` entra no `content_hash` de identidade (hoje só encode, fix da sessão anterior) | erro 8 | Mudar texto/cor de captions no spec ⇒ hash muda e re-render é detectado; teste unitário do hash |
| R4-2 | Validar `--batched` como perfil opt-in de campanha: comparar palavras/segmentos vs. não-batched em episódio real; se units/medidas tolerarem, virar flag documentada por campanha (nunca default global silencioso) | E §9.3 | Diferença de palavras ≤ limiar combinados + unidades estáveis; ganho ≥20% confirmado em slice ≥5 min |
| R4-3 | P2 (termos de discover com `entertainment`) e P5/P6/P7/P8 das rodadas 1–2 seguem abertos | §3/§4/§7.3 | Ver critérios originais das propostas |
| R4-4 | `fee=800` do payload: confirmar com a plataforma se `configuration.fee` é CPM em centavos antes de qualquer parse novo | D §9.1 | Evidência externa (doc/API) ou campanha com CPM conhecido batendo com `fee`; só então parser novo com teste de replay |

### 9.7 Risco de regressão das mudanças desta rodada

- **`collect` sem cadeado do tick**: escrita na prateleira concorre com um
  tick em curso; os arquivos são atômicos por unidade (vault/projeção/índice),
  então o pior caso é o índice do tick sobrescrever o do collect (regenerado
  no tick seguinte) — risco aceito e documentado no docstring; pasta parcial
  de collect falho é removida.
- **CPM desconhecido cria candidatas**: prateleira pode receber campanha sem
  CPM comprovado que um humano vai triar — é a troca deliberada do P1 (piso
  furado continua barrando; tetos por run continuam valendo).
- **Retry de leitura no Postiz**: +≤3 s de latência só em falha; escrita
  (`posts:create`) explicitamente fora do retry.
- **`doctor --fix --apply`**: só age em daemon ≥1 h com pai morto; daemon
  ativo de repo em uso pode ser encerrado se o pai já morreu (padrão
  `--detach`) — o git respawna na próxima operação, sem perda de dados.
- **`detalhe` no manifesto de download**: só `DownloadError` nomeado carrega
  cauda; exceção genérica segue sem mensagem (teste F5 verde).

## 10. Rodada 6 — inventário de músicas/SFX das receitas (2026-12-15)

Inventário completo (16 receitas, YAML resolvido via `clippia recipe`, arquivo conferido no
disco + licença no sidecar do catálogo) em [`musicas-receitas.md`](musicas-receitas.md).
Resumo: 12 receitas com som usam o mesmo riser (`free`/Pixabay inferido, arquivo presente —
o caso da `janela-elegante` está restaurado e confirmado); só 4 têm `music.file` de fato
(`limpa`, `limpa-hasta`, `janela-elegante`, `janela-escura` — sem sidecar, licença sem registro).
Pendências fora desse arquivo: o `broll.swoosh` declarado em 5 receitas está **AUSENTE** nos
roots (sidecar stale `missing:false`, classe P9) e `cheio/gancho` tem `music.enabled` sem `file`.

## 11. Rodada 7 — pipeline automático por clipe (2026-12-15)

Subagente de automação de pipeline. Reclamação do usuário: o processo manual por
clipe (ler frames p/ medir `cx`, editar `clip.yaml` à mão com
overrides/caption/câmeras, TikTok via browser manual, submit no CR manual) era
lento e cheio de comandos — "deveria rodar antes de gerar o vídeo
automaticamente. Se já temos, por que o agente não está usando?". Esta rodada
liga o que já existia (`faces --write`, specs reais de
`Cortes\...\cortes\00*\` como template do manual) no caminho `clip`/`render`.

### 11.1 Antes (manual) × depois (automático), por etapa

| Etapa | Antes (evidência) | Depois (esta rodada) |
|---|---|---|
| Câmeras (`cameras: [[t0,t1,cx]...]`) | Leitura manual de frames + edição das janelas no `clip.yaml` a cada versão (C01: janela medida `2012.5–2018.3 cx=1530`; C02/C03/C04 idem, specs `a`/`b`/`c` refeitos à mão) | `clip` e `render` rodam a MESMA detecção do `faces --write` (`vision.face.track`) antes do pré-voo quando a receita tem `tracking.enabled` e o spec está com `cameras: []` — zero leitura de frames. Falha/vazio = erro nomeado com o comando manual exato |
| eyebrow + watermark | `overrides.hook.eyebrow="• DR. GUILLAUME DULUDE"` + `overrides.watermark.file=null` digitados em cada `clip.yaml` | Bloco `"clip"` do `campanha.json` (§11.3) aplicado no build/render; explícito do autor sempre vence |
| caption/hashtags/keywords | `caption_short`/`description_yt`/`hashtags`/`keywords` authored por versão no spec | `hashtags`/`keywords`/`caption_short` (de `caption_tpl`) do molde quando o autor não declarou; `description_yt` segue authored (§11.4) |
| Pasta do clipe | `--id C004 --name "Focus on my eyes"` gerava `004` pelada (+ `clip-rename` depois, manual) | Pasta nova nasce `004 Focus on my eyes`; pasta existente (bare/legada) nunca é renomeada |
| Submit no CR | Browser manual: campanha → Enviar clipe → colar link → aceitar → enviar (janela de 30 min como armadilha) | `clippia scraper submit --campaign <alias> --url <link>`: 1 comando, confirmação "Clipe enviado" no DOM ou erro nomeado (`submit_janela_expirada`/`submit_conta_barrada`/`submit_sem_confirmacao`) |
| Cadeia build→render | `clip` já encadeava (build→pré-voo→render); o passo separado era o `faces` manual entre eles — some com o P0 | Idem + `--render` explícito no `clip` (padrão sem `--preflight-only`/`--spec-only`; conflito com essas flags = erro nomeado) |

### 11.2 Implementado (arquivo + teste que prova)

| Item | Mudança | Teste |
|---|---|---|
| P0 câmeras automáticas | Novo `app/factories/vision/autocam.py::detectar_janelas` (mesma chamada/parâmetros do `cmd_faces`: ROI/`source_w`/`src_h`/`default_cx` da receita, detector injetável). Ganchos: `montar.py` (após snap/dead_air, trechos finais, só tracking + `cameras` vazia + sem `--no-camera`) e `edit/cli.py::cmd_render` (antes do `_preflight`, regrava o spec `clip.yaml`/`clip.json` se mudou) | `AutocamTests` (cobertura dos trechos, falha nomeada com comando manual, nenhum-rosto) + `RenderDryCamerasETemplateTests::test_render_ganha_cameras...` (spec sintético em temp, `cmd_render` real com pré-voo/render patcheados) em `app/tests/test_pipeline_automatico.py` |
| P0 template de campanha | `core/policy.py::ClipTemplate` + `clip_template_de()` (bloco `"clip"` do `campanha.json`: `eyebrow`, `watermark` null/string/`{file}`, `hashtags`, `keywords`, `caption_tpl` com `{hook}`/`{title}`/`{name}`/`{cta}`) exposto em `CampaignPolicy.clip_template`; aplicado em `montar.py` e no início do `cmd_render` via `aplicar()` — só preenche chave ausente, explícito (inclusive `""`) vence | `TemplateCampanhaTests` (aplica tudo; explícito vence; sem bloco = no-op) + render dry acima |
| P1 pasta pelo `--name` | `edit/cli.py::_ref_pasta_build` (`C004` + nome → `"004 Focus on my eyes"`) usada na resolução da pasta E no rollback de pasta vazia do `cmd_clip`; resolução por número continua devolvendo pasta existente intacta (bare `004`/legada `C004`) | `PastaNomeadaTests` (nova nomeada, existente preservada, sem nome = atual) |
| P1 submit no CR | Novo `app/scraper/submit.py::run_submit` (provider injetável; interação pelo seam JS dos adaptadores live `evaluate`/`_avaliar` — a porta `BrowserProvider` é só-leitura) + `factories/scraper/cli.py::cmd_submit` (external_id de `documentos/campanha.yaml`, provider live do tick/collect via `_construir_provider_live`, erro `browser_indisponivel` nomeado sem provider) + parser `scraper submit --campaign --url` | `SubmitCRTests`: fluxo abrir→link→requisitos→enviar→"Clipe enviado", janela/conta barrada nomeados antes de clicar, botão ausente/sem confirmação nomeados, `cmd_submit` com campanha fake em temp |
| P2 `clip --render` | Flag explícita (costura fina: o encadeamento já era o padrão); conflito com `--preflight-only`/`--spec-only` = erro nomeado | `--help` conferido ao vivo; comportamento = caminho existente (testes de `cmd_clip` das suítes focadas verdes) |

Testes: `app/tests/test_pipeline_automatico.py` **18/18 OK**; suítes das áreas
mexidas **268 OK** (`test_builder_perfeicao`, `test_campaign_policy`,
`test_cliplayout(+_write)`, `test_vision`, `test_track`, `test_scraper_collect/tick/writers`,
`test_editing`, `test_parts`, `test_phases`) e **189 OK** (`test_cli_registry`,
`test_version_selection`, `test_make_ids_real`, `test_render_merge_findings`,
`test_post_json`, `test_campaign_tracking_postiz`, `test_swarm_metrics_nota`;
+ `test_swarm_make_simple_plus`/`test_swarm_pool`/`test_workflow_doctor`/
`test_clip_review` **20 OK**). Ajuste necessário: `test_make_ids_real` passou a
injetar `face.detect_center` fake (o fixture é um `raw.mp4` vazio; antes nada lia
o vídeo, agora o `montar_spec` real detecta câmeras — comentário no setUp).
Nenhum prompt tocado. Nenhum render/post real rodado; nenhuma escrita em `Cortes\`.

### 11.3 Template da guillaume-dulude (snippet pronto — NÃO aplicado)

Regra da rodada: não tocar em `Cortes\` real. O bloco equivalente ao manual
atual (specs `00*`), pronto p/ colar em
`C:\Users\mathe\Videos\Cortes\podcast\guillaume-dulude\dr-guillaume-dulude\.clippia\campanha.json`
(aprovação do usuário; 1 passo):

```json
"clip": {
  "eyebrow": "• DR. GUILLAUME DULUDE",
  "watermark": null,
  "hashtags": ["psychology", "communication"],
  "keywords": ["psychology", "communication", "Dr. Guillaume Dulude"],
  "caption_tpl": "{hook} Dr. Guillaume Dulude explains it. Follow for more psychology that actually helps."
}
```

`caption_short` authored do autor continua vencendo o `caption_tpl` (o molde é
fallback); `hashtags`/`keywords` do manual variavam por clipe — o molde fixa a
base e o autor sobrescreve no spec quando quiser.

### 11.4 O que segue manual (e por quê) + próximo corte estimado

- **Upload direto no TikTok** — manual por decisão/realidade: o app TikTok do
  Postiz self-hosted devolve `ERROR App not approved for public posting`
  (runbook §9.4). O submit do CR automatizado só aceita link já público.
- **`description_yt`** — authored por clipe (texto de busca do YouTube não sai
  de molde sem virar genérico); sem ele, o seed do post cai em título+hashtags.
- **Hosts de texto do submit** — os gatilhos (`Enviar clipe`, `Clipe enviado`,
  sinais de janela/conta) vêm da sessão real registrada em `tempos.md`/§9.4;
  layout bilíngue/trocado cai nos erros nomeados, nunca em falso sucesso.
- **Transcribe (~60 min/episódio)** — dominante e intocado nesta rodada (§9.3).

Estimativa de corte por clipe (declarada, não cronometrada): câmeras manuais
(~2–5 min de frames/edição por versão, vários ciclos nos specs reais) → ~10–30 s
de detecção; overrides/SEO repetidos (~2–3 min) → 0; pasta+rename (~1 min) → 0;
submit CR manual (~2–4 min de browser) → 1 comando. Total ≈ **5–10 min/clipe**
de mão de obra eliminados — o relógio restante é transcribe + render.

## 12. Rodada 9 — eficiência + qualidade + recursos, pós-C01–C06 (2026-12-15)

Subagente de eficiência/qualidade/recursos. Fontes: `tempos.md`, Rodadas 1–7
deste PRD, `docs/prds/cameras-desacopladas/plano.md` (HOLD respeitado — só o
aviso barato do item B) e `.cache/clippia/*20261215*.jsonl` (`wall_s` do evento
`FIM`, 2026-12-15; os jsonl do dia somam todas as campanhas operadas no dia —
usar como ordem de grandeza do loop do agente, não como custo exato por clipe
guillaume). Intocado: `Cortes\*\cortes\006*` (outra sessão fechando o post),
receitas/preset `fast`, plano de câmeras F0–F3, defaults de transcribe.

### 12.1 Diagnóstico com números — custo medido por etapa e onde está o desperdício

| Etapa | Custo medido hoje (evidência) | Desperdício observado em C01–C06 |
|---|---|---|
| Coleta/descoberta | Tick 03:18:01 ≈3m20s de máquina; coleta avulsa ~1 min; `decide` barrado 0,164 s ×2 | Campanha invisível ~9–21 h (CPM=0 + categoria); cadeado ~43 s; snapshot `[null]` (P1–P6 das rodadas 1–2, CPM/`collect` já corrigidos na Rodada 4) |
| Download | ep1 160,119 s/557,7 MB (~3,5 MB/s); `scraper` no dia: n=45, soma 1.974,9 s, med 0,15 s, máx 611 s | ep2 falhou mudo (`yt_dlp_falhou` sem stderr — corrigido Rodada 4-C); serial ep1→ep2 sem sobreposição c/ transcribe |
| Transcribe | ep1 **3.583 s** (~60 min, 1,97x); dia: n=7, soma 3.692,1 s, ok=1/erro=6 (4× `mkl_malloc` antes do fsmonitor limpar) | **Gargalo estrutural**: ~80% do relógio URL→postável. `--batched` −26% no slice mas diverge (Rodada 4 §9.3) — teto documentado em §12.3-D, default intacto |
| Swarm (momentos) | Run C01: 382 s, 105 momentos, ~49 chamadas LLM; dia: n=13, soma 399,9 s, med 5,82 s | Por campanha, não por clipe — amortiza. Custo de agente: reler `moments.md`/scores por clipe |
| Build (`clip`) | Dia: n=18, med 10,26 s, máx 47,5 s; C006 = 43,0 s (autocam + template dentro) | Specs a/b/c… repetidos: **26 diretórios `_fontes/<v>` em 6 clipes (4,3/clipe)** — cada letra = build+pré-voo (+render se passar). 15 são spec-sem-`saida.json` (§12-E) |
| Câmeras | `faces` dia: n=2, ambos erro (beco spec-sem-render, corrigido Rodada 2); manual C01–C04 ≈2–5 min/versão (estimativa Rodada 7) | Autocam `prefer` escolhe rosto errado em wide **com zero aviso** (medido plano B: `3000–3008 cx=420` pessoa errada; closes do trecho = outra pessoa ~1050–1110) → render desperdiçado inteiro + re-medição manual |
| Pré-voo | Dentro do `clip`/`render` (sem comando próprio no log) | ERRO lê-se no `preflight.md`, exit code não manda — agente que lê exit perde 1 ciclo |
| Render | Dia: n=27, soma 585,0 s, med 3,21 s (muitos dry/prova), ok=18/**erro=9 (33%)**; C01 24,6 s; C006 `luxury-f` 43,3 s (encode 26,5 s) | Renders repetidos por janela errada (acima) e guarda de identidade cega a fix de `captions.py` (só encode entrava no hash) |
| Post (`post-send`) | Dia: n=40, soma 748,4 s, med 10,08 s, ok=22/**erro=18 (45%)**; `postiz-accounts` n=8, erro=4 | **Maior taxa de erro do loop.** Bug C006 abaixo: 1 erro = 1 rodada inteira do agente (reler grupo/canais, montar `--platforms` na mão) ≈10 s máquina + ~1 min de relógio/comandos |
| Submit CR | Manual (browser) ≈2–4 min/clipe (Rodada 7) | Já automatizado na Rodada 7 (`scraper submit`); TikTok direto segue manual (app não aprovado, §9.4) |
| Score | `clip-score` dia: n=8, med 1,87 s | Barato — sem desperdício |
| Dev loop (não-produção) | `test` no dia: n=11, soma 1.795,1 s, med 124,28 s | Custo de sessão, não de clipe: suíte inteira rodada por subagente paga ~2 min/vez |

**Bug do post 006 (confirmado nesta sessão) — causa-raiz:** `post-send` sem
`--platforms` lia `postiz.platforms` da campanha (`[youtube,tiktok,instagram,
facebook,x]`, `campanha.json` da guillaume) como lista **obrigatória** e exigia
1 canal por plataforma no grupo: o grupo `business` resolvido não tem
instagram (registrado em `tempos.md`: "Instagram ausente do grupo business")
→ `instagram: 0 canais no grupo…` barrando o clipe inteiro, mesmo com
YouTube/TikTok/Facebook disponíveis. Hipótese "parâmetro `group` da API errado"
**refutada**: a doc pública (`GET /public/v1/integrations?group=<customer id>`,
docs.postiz.com) confirma o parâmetro e o shape (`id`/`identifier`/`disabled`/
`customer.id`) que o código já usa; o grupo resolvia certo — quem quebrava era
a interseção desejo×grupo.

### 12.2 Implementado nesta rodada (arquivo + teste; suítes focadas verdes)

| Item | Mudança | Prova |
|---|---|---|
| **A — post sem `--platforms`** | `app/factories/campaign/postsend.py::_canais`: plataforma vinda de `postiz.platforms` (campanha) sem canal no grupo vira AVISO nomeado + pula, em vez de barrar; `--platforms` explícito segue barrando (`0 canais`); se nenhuma da cfg tiver canal, erro nomeado único | `test_sem_platforms_cfg_com_plataforma_sem_canal_pula_nomeando` em `app/tests/test_post_send.py` (dry-run monta youtube + 2 AVISOs; explícito `instagram` → `instagram: 0 canais`) |
| **A2 — texto da versão promovida** | `postsend.py::_textos`: com `version_dir=None`, resolve `promoted_clip(folder)` e lê `post.json`/`clip.yaml` **da cópia em `_fontes/<v_promovida>/`**; nunca mais o 1º spec sob `_fontes/` (`spec_files[0]`/rglob). `post_io.vigente` já era promovida-primeiro (confirmado, sem mudança). Sem promovida, vale legado documentado | `test_textos_sem_version_dir_le_spec_da_promovida` (n = título editado, o = promovida → texto usa o) |
| **B — autocam wrong-person (aviso barato)** | `app/factories/vision/face.py`: `detect_center(..., multi=lista)` reporta 2+ rostos comparáveis (largura ≥60% do maior — régua do `track.py`); `face.track` emite 1 aviso por trecho `<t0>-<t1>s bloco multirosto (…): câmera escolheu rosto possivelmente errado — confira`, que já flui p/ `montar` (warns) e `render` (imprime). Detector injetado sem `multi` cai nos fallbacks antigos. **Plano de câmeras F0–F3 intocado (HOLD)** | `test_multirosto_vira_aviso_nomeado_sem_gate` em `app/tests/test_pipeline_automatico.py` (multi=True → aviso; assinatura curta → sem aviso, janelas iguais) |
| **C — marcador de motor no hash** | `app/core/cliplayout.py`: `engine_marker()` = sha1[:12] de `captions.py`+`graph.py` (cache por processo); `content_hash(..., engine=None)` inclui `engine` no material. Fix de captions/graph muda a identidade → guarda libera re-render em vez de barrar como idêntico. Custo inverso honesto: edição qualquer nesses 2 arquivos também invalida identidade de spec ainda não renderizado (pode permitir 1 render duplicado ~25–45 s — direção segura) | `test_engine_entra_no_hash` em `app/tests/test_cliplayout.py` (v1≠v2; default estável); marcador atual `14bb6970db96` |
| **E — candidatos a órfão (só listagem)** | `app/core/cliplayout.py::versoes_spec_sem_saida(clip_folder)`: `_fontes/<letra\|vN>` com spec e sem `saida.json`, excluindo o caso "spec único sem nenhuma renderizada" (`sole_version_spec`). **Nada apagado; sem CLI nova** — ver proposta §12.4 | `VersoesSpecSemSaidaTests` (2 testes: lista b/c ao lado de a renderizada; spec único pré-render não é candidato). Ao vivo (só leitura): **15 candidatos** nos 6 clipes guillaume (C001: a,c · C002: a,b,c · C003: a,b · C004: a · C005: a,b,c · C006: a–d) |

Testes: focadas das áreas mexidas **174 OK** (`test_post_send`,
`test_pipeline_automatico`, `test_cliplayout(+_write)`, `test_version_selection`,
`test_vision`, `test_track`) + **164 OK** vizinhas (`test_render_merge_findings`,
`test_builder_perfeicao`, `test_campaign_tracking_postiz`, `test_post_json`).
Nenhum prompt tocado (`prompts-check` não aplicável); nenhum render/post real;
nenhuma escrita em `Cortes\`.

### 12.3 D — transcribe: teto e ganho grátis (sem mudar default)

- **Teto estrutural medido:** 3.583 s/episódio a 1,97x (`medium.en`, threads=4);
  ~60 min de ~75+ min de processamento URL→postável. Threads=8 não ganha;
  `--batched` −26% no bloco **mas funde segmentos e perde palavra** (Rodada 4
  §9.3) — segue opt-in, nunca default.
- **Ganho grátis já entregue antes:** `doctor` avisa fsmonitor >20 antes do
  transcribe (Rodada 2) e `doctor --fix` limpa órfãos (Rodada 4-F) — as 4
  falhas `mkl_malloc`/6 erros do dia foram pré-`--fix`. Nada novo coube em
  ≤1 arquivo com segurança nesta rodada (chunk-resume tocaria o funil de
  blocos/units — proposta R5 abaixo, não implementada).

### 12.4 Economia estimada por clipe (conta explícita, premissas declaradas)

| Item | Antes | Depois | Ganho |
|---|---|---|---|
| A post | 1 erro `0 canais` + agente remontando `--platforms` na mão: ~10 s máquina + ~1 min relógio/comandos por clipe cuja cfg pede plataforma fora do grupo (**guillaume: sempre** — cfg pede instagram/x, grupo business sem ambos) | Dry-run direto com as plataformas conectadas do grupo + AVISO nomeado das puladas | **~1–1,5 min/clipe** (1 ciclo de erro eliminado; medido no dia: 18 erros/40 chamadas de post-send) |
| A2 texto | Risco de postar texto de spec não-promovido editado depois → refazer post (e possivelmente o clipe) | Texto sempre da cópia `_fontes/<v_promovida>/` | Condicional: evita 1 repost (~1–3 min) quando o ramo era atingido; frequência não medida |
| B multirosto | Render inteiro desperdiçado (build ~10–43 s + render ~25–45 s) + re-medição manual 2–5 min | Aviso nomeado no build/pré-voo, antes do encode; humano confere 1 janela em vez de re-renderizar | Condicional por clipe wide: nos samples do plano B, 1 de 3 trechos tinha janela errada → esperado ~**1–5 min nos clipes wide afetados**, 0 nos demais |
| C engine no hash | Fix de `captions.py` barrado pela guarda de identidade → retrabalho manual (apagar versão na mão) ~1 min+ | Hash muda com o motor; re-render liberado pela guarda | Condicional: ~1 min por fix de captions/graph por campanha; custo inverso ≤1 render redundante (~25–45 s) por spec repetido após edição nesses arquivos |

**Total recorrente conservador: ~1–1,5 min/clipe (A, sempre na guillaume) +
ganho condicional de B/C/A2.** O relógio continua dominado pelo transcribe
(~60 min/episódio, amortizado por todos os clipes do episódio) — nenhum corte
desta rodada muda esse teto, e é exatamente por isso que ele vira proposta,
não chute (§12.5 R5).

### 12.5 Pendências / propostas (com aceite)

| # | Proposta | Aceite |
|---|---|---|
| R5 (D) | Transcribe em chunks com resume por bloco (reaproveitando `blocks_dir`): crash/OOM não recomeça do zero; só com validação de que artefato final é byte-idêntico ao atual em episódio real | Matar o processo aos 50% e retomar termina com unidades idênticas; ganho ≥ tempo das 4 tentativas perdidas no incidente fsmonitor |
| R6 (E) | Comando `clippia fontes-clean --campaign <c> [--clip C##]` **dry-run por padrão** listando `versoes_spec_sem_saida()` (helper já existe); retenção: nunca tocar promovida/renderizada nem a mais recente sem-saida; `--apply` só com confirmação e só nos candidatos listados | Dry-run nos 6 clipes guillaume lista os mesmos 15 de hoje; `--apply` em fixture temp remove só os listados |
| R7 (B resto) | Gates do plano de câmeras (F2: wide resolvido com fonte nomeada; F3: identidade falante↔cluster) | Segue no plano `cameras-desacopladas` aguardando OK — esta rodada entregou só o aviso barato nomeado pelo usuário |
| R8 | Post: reduzir a taxa de erro 18/40 do dia — logar a causa do erro no `FIM` do post-send (hoje o jsonl só diz `erro`) | Toda chamada `post-send` erro carrega `motivo` curto no jsonl; auditoria futura não precisa reler o log rolante |

### 12.6 Risco de regressão desta rodada

- **A:** plataforma que a campanha *quer* mas o grupo não tem agora é pulada
  com AVISO em vez de barrar — se o usuário esperava o erro p/ perceber canal
  faltando, o aviso no stdout é o sinal; `--platforms` explícito mantém o erro.
- **B:** aviso novo em todo trecho multirosto (wide 2 pessoas = caso comum em
  podcast) — é AVISO, nunca gate; quem imprime (render) limita aos 5 primeiros.
- **C:** qualquer edição em `captions.py`/`graph.py` (inclusive comentário) muda
  o marcador e desidentifica specs repetidos ainda não renderizados — ver custo
  inverso em §12.2-C. Specs já renderizados continuam casando pelo
  `content_hash` guardado no `saida.json` (`find_identical_version`).
- **E:** helper é só listagem; nenhum caminho de build/render o chama.


