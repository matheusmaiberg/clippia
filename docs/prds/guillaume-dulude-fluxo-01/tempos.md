# Tempos — fluxo completo Guillaume Dulude até o clipe 01

Campanha: `guillaume-dulude` (`podcast/guillaume-dulude/dr-guillaume-dulude`)
External_id: `43c7d7af-dc09-44cd-a88a-72dfc9d61a30`
Receita alvo: `podcasts/janela-elegante` · Canal alvo: grupo `business` do Postiz self-hosted (dry-run até OK do usuário)

## Linha do tempo conhecida (sessão principal, 2026-12-15 -03:00)

| Fase | Início | Fim | Duração | Evidência |
|---|---|---|---|---|
| Verificar se o scraper pegou a campanha | ~03:12 | ~03:16 | ~4 min | `data/campaigns/index.yaml` sem o ID; sem pasta na prateleira; Edge 9222 desligado; `data/browser-profile` ausente |
| Subir Edge pareado (CDP 9222) logado | ~03:17 | ~03:17 | <1 min | `/json/list` título "Dr. Guillaume Dulude - Psychology Clipping" |
| Coleta forçada da URL avulsa (collector → prateleira) | ~03:18 | 03:18:45 | ~1 min | snapshot `2026-12-15T031845_43c7d7af.json`; CPM=0 (parser), budget $10.500, 0% gasto |
| Espera de cadeado do tick concorrente | 03:20:38 | 03:21:21 | ~43 s+ | tick `20261215T031801` (refresh 21, discovered 128, created 10) |
| `scraper decide aprovar --destino podcast/guillaume-dulude/dr-guillaume-dulude` | 03:21:42 | 03:21:42 | segundos | `decisao.yaml changed=True` |
| `scraper promote` (plano + confirm `1445788b…`) | ~03:22:00 | 03:22:03 | ~1 min | `Cortes/podcast/guillaume-dulude/dr-guillaume-dulude` |
| Alias em `settings/campaigns.yaml` | ~03:22 | ~03:23 | ~1 min | alias+domínio `entertainment` |
| `scraper project` (fontes/REGRAS/campanha.json) | 03:23:51 | 03:23:51 | segundos | +fontes ep1/ep2; snapshot precisou cópia sem `[null]` em `submissions/summary/campaign` |
| `scraper download` plano | ~03:24 | ~03:24 | segundos | `plan_sha1 924a9192…` |
| Download ep1+ep2 (yt-dlp, em andamento) | 03:24:59 | — | — | PID 77200/72800; `bruto/raw.mp4` (nFxbiWD0lpY) e `bruto/EeSQL7M7Ps0.mp4` |
| Transcribe / units / episode_map | — | — | — | workflow status: artefato ausente (ep1 e ep2) |
| Momento do clipe 01 + spec elegante + pré-voo | — | — | — | pendente (subagente executor) |
| Render C01 + clip-score | — | — | — | pendente |
| Postiz business (dry-run) | — | — | — | pendente; post live exige OK do usuário |

## Fechamento (executor + sessão principal)

| Fase | Tempo | Evidência |
|---|---|---|
| Download ep1 | 160 s (557,7 MB) | journal `20261215T032501`; ep2 `failed:yt_dlp_falhou` (sem stderr no log) |
| Limpeza de 1.045 daemons `git fsmonitor--daemon` órfãos (43,6 GB de commit; sistema 61,0/63,8 GB) | ~3,5 min | transcrição falhou 4× `mkl_malloc` antes; commit → 21,6 GB |
| Transcribe ep1 (medium.en) | 3.583 s (~60 min) | 1.955 segmentos |
| Units | ~1 s | 1.463 unidades |
| Swarm (105 momentos) | 382 s | run `20261215-043330_swarm`, ~49 chamadas |
| Spec C01 + pré-voo limpo (0 ERRO, 3 AVISOs) | ~2 min | momento m152, 33,4 s |
| Portão marca d'água | — | `campanha.json` sem `marca_dagua` ⇒ default `arquivo`; sessão principal gravou `"nenhuma"` (brief: sem logos/watermarks) |
| Portão SFX riser | — | asset ausente em `content/assets` (catálogo stale `missing:false`); restaurado do CDN Pixabay com sha1 idêntico ao catálogo (`d34542a3…`, 162.168 B) |
| Portão tracking (2,3 s plano aberto) | — | `faces`/`track` não resolvem spec sem `saida.json` (beco circular); gate lê `spec.cameras`. Janelas medidas nos frames gravadas no spec: `[2012.5–2018.3, cx=1530]`, `[2018.3–2047.7, cx=1130]` |
| Render C01 | 24,6 s | `cortes/001 Respect is a science/janela-elegante-b.mp4` (7.586.267 B, sha1 `b4705ce1…`, 33,5 s, 1080×1920) |
| Clip-score | ~4 s | ok; AVISOs `visual_gap_max_s=25,74` (b-roll off na receita), `hook_features_min=0` |
| Bug post-send × schema | corrigido | `post-1.schema.json` exigia `*.json`; spec novo é `clip.yaml`. Fix: pattern aceita `json|yaml|yml` + teste `test_clip_yaml_valida` (117/117 em test_post_json.py) |
| Post-send dry-run (business) | ~20 s (após 2 falhas transitórias `postiz não devolveu JSON`) | YouTube público + TikTok + Facebook agendados no plano; Instagram ausente do grupo business; NADA enviado |

Total ativo dominante: transcrição (~60 min de ~75 min de processamento). Relógio de parede inclui esperas de decisão do usuário entre retomadas.

## Política de canais (decisão do usuário, 2026-12-15)

- **Postar sempre em todos os canais conectados**, mesmo fora do payout do Content Rewards (Facebook e TikTok têm monetização própria).
- Gravado em `.clippia/campanha.json` da campanha: `postiz.platforms = [youtube, tiktok, instagram, facebook, x]`, `postiz.group = business`.
- C01: YouTube **publicado** — https://www.youtube.com/watch?v=Ay5X9bWvgks (Postiz `cmxp0s4x0001uqpb29ii8seb8`, título elicitado “Dr. Guillaume Dulude on Knowing When It's Safe to Cross the Line”) e **submetido no Content Rewards** (pendente, verificado em Envios). Facebook **publicado** — https://www.facebook.com/reel/1055597107572555 (fora do CR). TikTok via Postiz = `ERROR App not approved for public posting`; post direto no TikTok Studio (browser) **publicado** — https://www.tiktok.com/@menthalithy/video/7719614844508343570 — e **submetido no CR** (“Clipe enviado”).

## Notas para o PRD de melhorias

- O tick de descoberta filtraria esta campanha: CPM=0 pós-parse conta como `cpm_abaixo_piso`; categoria `Entertainment` fora dos termos `podcast/gaming/business` pode nem aparecer no discover.
- Não existe CLI de coleta por URL avulsa: a coleta foi feita com script único usando `ContentRewardsCollector` + vault da prateleira (bypassa RF20 por decisão do usuário).
- `scraper project` rejeitou o snapshot cru: `submissions/summary/campaign = [null]`.
- Último tick antes do Edge subir falhou com `browser_cdp_erro` em refresh+discover (21 falhas); com Edge pareado no ar, o tick seguinte rodou limpo.

## Atualização do observador — 2026-12-15 03:27:52 -03:00 (leitura, sem rodar workflow)

Fontes relidas nesta rodada: `.cache/clippia/*.jsonl`, `.cache/clippia/ultimas-1000.log`,
`data/campaigns/runs/*.json`, `data/campaigns/index.yaml`, mtimes em
`C:\Users\mathe\Videos\Cortes\podcast\guillaume-dulude\dr-guillaume-dulude\`,
snapshot `.clippia/scraper/snapshots/2026-12-15T031845_43c7d7af.json` e o `.out` do download.

| Fase | Início | Fim | Duração | Evidência (fonte) |
|---|---|---|---|---|
| Tick 02:59:34 com Edge fora do ar | 02:59:34 | ~03:01:17 (mtime do run) | ~1m43s até gravar | `data/campaigns/runs/20261215T025934-327912a0.json`: `refresh_failed=19`, `discovered=0`, `refreshed=2`, warnings `browser_cdp_erro` ×19 refresh + `discover:browser_cdp_erro` |
| Tick 03:18:01 com Edge no ar | 03:18:01 | 03:21:21 (mtime run; coincide com fim da espera do cadeado) | ~3m20s | `data/campaigns/runs/20261215T031801-fe0342d5.json`: `refresh_fetches=21 refreshed=21`, `discovered=128`, `created=10`, `cpm_abaixo_piso=3`, `orcamento_total_fora_da_faixa=22`, `teto_novas_pastas_excedido=65`; o ID `43c7d7af…` **não** está na lista `created` (sem evidência per-ID de `cpm_abaixo_piso` neste run) |
| Coleta avulsa — snapshot | — | 03:18:45 (`captured_at`) | ~1 min (sessão principal) | Snapshot: `fee=800`, `budget=1050000` (centavos = $10.500), `budgetSpentCents=0`, `contentCategories=[{id:"entertainment",name:"Entertainment"}]`, `queries."submissions/summary/campaign"=[null]`, `warnings=["locale_ptbr","hashtags_missing"]` |
| `scraper decide` bloqueado pelo cadeado | 03:20:38 | 03:20:38 | 0,164 s (falha rápida) | `.cache/clippia/scraper-20261215-032038-16119974.jsonl` (`status=erro`, `wall_s=0.164`) + `ultimas-1000.log`: `tick_em_execucao: cadeado runs/.tick.lock fresco…; nada foi escrito` |
| `scraper decide aprovar` (pós-cadeado) | 03:21:42 | 03:21:42 | 0,164 s | `.cache/clippia/scraper-20261215-032142-b047b6d9.jsonl` + `ultimas-1000.log` (`decisao.yaml changed=True`, destino `podcast/guillaume-dulude/dr-guillaume-dulude`) |
| `scraper project` 1ª tentativa | 03:23:06 | 03:23:06 | 0,061 s, **erro** | `.cache/clippia/scraper-20261215-032306-701672a3.jsonl` (`status=erro`) — compatível com a rejeição ao snapshot cru `[null]` relatada pela sessão principal |
| `scraper project` ok (snapshot limpo) | 03:23:51 | 03:23:51 | 0,109 s | `.cache/clippia/scraper-20261215-032351-b28ff8d2.jsonl`; mtimes 03:23:51: `documentos/fontes.yaml`, `REGRAS.md`, `campanha.md`, `.clippia/campanha.json` |
| `workflow status` ep1 / ep2 | 03:24:42 / 03:24:44 | idem | 0,027 s / 0,015 s | `workflow-20261215-032442-a17af20f.jsonl`, `workflow-20261215-032444-8f947147.jsonl` + `ultimas-1000.log`: 2 lives ⇒ `--episode` obrigatório; `transcribe/units/episode_map/pool/medidas/nota/moments = [falta]`; próximo passo = `download-episode` (manual) |
| Download ep1 (`scraper download`, yt-dlp) | 03:25:01 | 03:27:41 | **160,119 s** (`wall_s`) | `.cache/clippia/scraper-20261215-032501-2458042e.jsonl` (`ts=2026-12-15T03:27:41.656`, `status=ok`); `bruto/raw.mp4` 557.723.157 bytes, mtime 03:27:40; parciais `dl.f399.mp4` (03:27:04) e `dl.f251-20.webm` (03:27:30) em `bruto/.yt-dlp-5e22930b94dc/` |
| Download ep2 (`EeSQL7M7Ps0.mp4`) | — | — | — | **sem evidência no log** até 03:27:52: nenhum `EeSQL7M7Ps0.mp4` em `bruto/` (só `raw.mp4`) |
| `recipe list` (sondagem do executor) | 03:26:58 e 03:27:14 | idem | segundos | `ultimas-1000.log`: `receita 'list' não encontrada em …\app\factories\edit\recipes` (×2); jsonl `recipe-20261215-032658-19403ba6.jsonl` / `recipe-20261215-032714-e3be086e.jsonl` |
| Transcribe / units / momento / pré-voo / render / clip-score / post-send dry-run | — | — | — | **sem evidência no log** até 03:27:52: nenhum `.jsonl` de `transcribe*`/`units*`/`clip*`/`render*`/`post-send*` da campanha após 03:24:44; pasta `transcricao/` e `cortes/` sem artefato novo (mtimes param em 03:27:41, só `bruto/raw.mp4` + manifesto do download) |

### Totais parciais evidenciáveis (até o download do ep1)

- Verificação inicial (~03:12, sessão principal) → `raw.mp4` pronto 03:27:40: **~15–16 min** (início exato sem evidência em log; âncora é a nota da sessão principal).
- Snapshot coletado 03:18:45 → `raw.mp4` 03:27:40: **8m55s**.
- `promote`/`project` 03:22:03–03:23:51 → `raw.mp4` 03:27:40: **~4–5,5 min** (o miolo é espera de cadeado 03:20:38→03:21:21 + download 160 s).
- Download ep1 isolado: **160,119 s** para 557,7 MB (≈3,5 MB/s efetivo; inclui merge dos streams).

### Divergências/achados novos desta leitura

1. `data/campaigns/index.yaml`: grep por `43c7d7af` e por `guillaume` em 03:27:52 = **nenhum match**, mesmo após coleta+promote+project. A campanha vive na pasta promovida, mas o índice da prateleira não a referencia — quem lê só o index (Studio/tick) continua sem vê-la.
2. Arquivo `.out` do download (`sh_27860300d0018OlpWziaYKRUCR.out`): 0 bytes, mtime 03:24:59 — **não é evidência útil** do progresso; a evidência real é o `.jsonl` do `scraper` + mtimes em `bruto/`.
3. Tick 03:18:01 (Edge no ar) criou 10 e **não** incluiu `43c7d7af…`; `cpm_abaixo_piso=3` no mesmo run — consistente com "esta campanha seria filtrada", mas **sem prova per-ID** no JSON do run.
4. `scraper` em modo erro/sucesso grava `.jsonl` de 1 linha só com `FIM` (eventos=0) nas chamadas curtas — o detalhe útil está em `ultimas-1000.log`, não no jsonl.

### A preencher quando o executor terminar (não inventar)

- [ ] Download ep2: início/fim/duração e tamanho (hoje: sem evidência).
- [ ] Transcribe ep1/ep2: início/fim/duração (`transcribe*.jsonl` + mtime em `transcricao/`).
- [ ] Units/episode_map e momento C01 escolhido (id, trecho, hook).
- [ ] Pré-voo: veredito lido de `cortes/C01/_fontes/<v>/preflight.md` (não do exit code).
- [ ] Render + clip-score: duração e nota.
- [ ] Post-send dry-run no grupo `business`: comando, id do draft/agendamento, divergências.
- [ ] Tempo total campanha-no-ar (lançamento 2026-12-14T18:14:48Z, do snapshot) → primeiro clipe postável.
