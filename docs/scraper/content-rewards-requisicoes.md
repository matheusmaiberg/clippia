# Content Rewards — mapa de requisições (onde ficam + o que retornam)

> Documento vivo de mapeamento de rede do CR. Método: `browse.network` no Edge logado (só requisições,
> sem DOM/snapshot/eval para dados) + leitura dos chunks públicos `/_next/static/chunks/*` para achar as bases.
> Campanha de referência: `43c7d7af-dc09-44cd-a88a-72dfc9d61a30` (Dr. Guillaume Dulude - Psychology Clipping,
> Clipping Culture `a581a2a2-b79c-5f3c-b374-bab179ed49dc`). Requisitos operacionais da campanha vivem em
> `documentos/REGRAS.md` da campanha; auditoria de gaps: `docs/prds/guillaume-dulude-fluxo-01/requisicao-gap.md`;
> uso do scraper: `app/scraper/README.md`; desenho: `docs/prds/scraper-campanhas/prd.md`.
> Nota: o browse redige cookies/segredos e alguns booleanos `true` como `"[redacted]"` — campo assim marcado é incerto
> (exceção resolvida via snapshot: `requirement.oauthRequired=true`, ver `requisicao-gap.md:46`).

## Como as requisições se organizam

O front é Next.js (basePath `/c/`) + cliente RPC estilo Hono. As bases nascem assim (chunk
`3mybsj2-je75l.js`, módulo `449911`): `baseUrl = /api/${serviço}` com factories c.q/c.c/c._/c.F/c.D/c.K/c.b/c.d/c.i/c.o/c.r.
O mesmo factory é instanciado por serviço — o *setter* usado define a base real (ex.: `getMyPoolStanding`
via singleton `submission` → `/api/submission/pools/<id>/me`).

| Serviço | Base | Onde aparece |
|---|---|---|
| campaign | `/api/campaign` | detalhe/discover de campanhas (`campaigns["/:\id"]`, `campaigns.discover.top-clips`) |
| submission | `/api/submission` | pool/me, submissões, auto-track, payout-terms |
| platform | `/api/platform` | chats, support-threads |
| user, payments, analytics, application, ledger, organization, partner | `/api/<nome>` | outras superfícies (não mapeadas aqui) |
| (Next route handlers) | `/c/api/*` | `app-version`, `identity/<id>`, `discover-pages/claim` |

Dados da página da campanha ficam em **duas camadas**:
1. **Queries embutidas no HTML/flight** de `GET /c/campaigns/<id>` — é o que o scraper já extrai
   (`app/scraper/parse/embedded.py`, allowlist; ex.: `configuration.rules.caption.platformScopes`,
   `submissions/summary/campaign`). Contém a versão **pública/completa** de `metrics` (topClips etc.).
2. **APIs JSON** `/api/campaign/*` e `/api/submission/*` — detalhe resumido + pool/payout do usuário logado.

## Endpoints verificados (200)

### Página da campanha `43c7d7af-…`

| Requisição | O que retorna (resumo) |
|---|---|
| `GET /c/campaigns/<id>` (documento, público s/ login) | Flight do Next: `metrics.topClips[]` (8 itens na captura), `topEarners:[]`, `exampleClips:[]`, `chartPoints` (31 buckets), `metricsUpdatedAt`. Item de topClip: `rank, username, userId, title, platform, postUrl, totalViews, submissionId, avatarUrl, thumbnailUrl, videoUrl` (mp4 `cdn.contentrewards.com/downloaded-videos/<uuid>/youtube_<videoid>.mp4`). Extrair: desescapar os `self.__next_f.push([1,"…"])` e parsear o array após `"topClips":`. |
| `GET /api/campaign/campaigns/<id>` | `{data}` resumido: `id,name,description,status,private,type:"pool",budget:1050000 (¢),launch/endDate,metrics{approvedSubmissionCount,budgetProgressBps,budgetSpentCents,creatorCount,paidOutCents,poolSplit{creatorCount,otherShareBps,sharingCreatorCount,topShareBps[],final},totalViews},configuration{...requisitos...},organization{...},access{canSubmit},...` — **sem** topClips/topEarners. |
| `GET /api/submission/pools/<id>/me` | `{data:{campaignId,countedViews,creatorCount,holdDays:3,minClipViews:1000,minCreatorViews:10000,status:"running",me:{clips[{countedViews,eligible,grossCents,meetsCreatorMinimum,minClipViews,status,submissionId}],countedViews,grossCents,netCents,pendingCountedViews,qualifies,shareBps,unpaidCents}}}` |
| `GET /api/submission/submissions/auto-track?campaignId=<id>` | `{data:{accounts:[],enabled:false,platforms:[tiktok,instagram],today:{added:0,limit:10},recent:[]}}` |
| `GET /api/submission/campaigns/<id>/my-payout-terms` | `{data:{campaignId,model:"pool",overridden:false,reviewHours:72,terms:[],timing:{ended:false,hold:{duration:{unit:"days",value:3},startsAt:"pool_end"},model:"pool",scope:"campaign"}}}` |
| `GET /c/api/app-version` | `{"version":"2.1.543"}` |

### Globais / discover

| Requisição | O que retorna |
|---|---|
| `GET /api/campaign/campaigns/discover/top-clips` | `{data:[cards de campanha]}` — 8 campanhas globais na captura (a de referência **não** estava); cada card tem `metrics` rico (chartPoints etc.) |
| `GET /api/platform/chats/summary?scope=creator`, `GET /api/platform/support-threads/entry?projection=open`, `GET /api/platform/support-threads/availability?organizationId=<org>` | Shell de suporte/chat (sem dado de campanha relevante) |
| `GET /api/platform/chats/events` | SSE (`text/event-stream`); sem body JSON p/ mapear |

Outros getters RPC existentes nos chunks (não chamados aqui): `getDiscoverGtaLeaderboard` →
`/api/campaign/campaigns/discover/gta/leaderboard`; `getBrandTopClips` → `/api/campaign/brand-accounts/:slug/top-clips`;
`getAnalyticsCreatorLeaderboard` → `stats` (serviço analytics).

## Requisitos da campanha de referência (de `configuration` + pool/me + payout-terms)

- Pool US$ 10.500 (`budget:1050000`), `feeSchedule:"standard"`, `fee:800`; payout TikTok/Instagram/YouTube;
  `status:"active"`, `private:false`, `requiresApplication:false`, `maxSubmissionsPerUser:100`;
  janela `2026-12-14T18:14:48Z` → `2027-01-14T04:00:00Z`. Material: Google Doc `1h4F6oiKDAcCO1HdhDBS-UBUjI_h1YRt2fbnugB1qi9w`.
- Mínimos: `minClipViews:1000`, `minCreatorViews:10000`, `holdDays:3`, `reviewHours:72` (hold pós-`pool_end`).
- Conteúdo: clipes do Dr. Guillaume Dulude (psicologia), 1 ideia/clipe, TikTok/IG Reels/YT Shorts;
  categorias `entertainment/clipping`, creator type `clipper`.
- Legenda obrigatória por plataforma: TikTok `@dr.guillaume.dulude`, IG `@guillaume.dulude`, YouTube `@DrGuillaumeDulude`;
  guideline "No explicit content" (`rules.content.noExplicit` redigido, provável true).
- Flags: `requirement{brandLogo:false, draftCaptionRequired:false, faceOnCamera:false, linkInBio:false, preApproval:false,
  oauthRequired:true (via snapshot)}`; rules demais false (`clearSpeech`, `logoRequired`, `keepOriginalAudio`,
  `mustUseProvided` som/fonte, `wellLit`, `faceOnCamera`).
- Pool split (projeção, `final:false`): `creatorCount:132, sharingCreatorCount:24, otherShareBps:5338,
  topShareBps:[1591,989,862,632,588]`; `paidOutCents:0, budgetSpentCents:0, approvedSubmissionCount:335`.
- Meu standing (captura): 23 clips, `countedViews:2245`, 2 aprovados >1k, `qualifies:false`, ganhos 0; auto-track desligado.

## Top clips públicos (snapshot 2026-12-18, ~20:07–20:29 UTC) — 8 itens, todos YouTube

1. **rioview** 33.388 — "Mike Tyson didn't have to throw a Punch to Win" — `watch?v=p4UVpnqnnNc`
2. **johnwick0188** 28.792 — "The Psychology Behind Tom Cruise's Laugh" — `watch?v=7-Dotu3M9Pw`
3. **jeromeclippingc0** 27.450 — "How to tell if someone is actually listening 👀" — `watch?v=pxusDci483E`
4. **mandomo** 25.455 — "Tom Cruise's Laugh Isn't What You Think" — `watch?v=OeRpupBdwJQ`
5. **drlequak** 25.425 — "Is It Just Me, or Does Tom Cruise Laugh Differently?" — `watch?v=8MntjpLhkn4`
6. **deepak-wu4y** 25.048 — "@dr.guillaume.dulude on tom cruise laugh fake" — `watch?v=7XEfMFLWJIw`
7. **obinnatrust25** 24.926 — "The context of the hair flip by women" — `watch?v=Bc0MBS76_-g`
8. **cartwrightjane** 23.517 — "How Tom Cruise's fake laugh breaks the rules of respect" — `watch?v=nQEoJ15deCA`

Tema dominante: 6/8 sobre a risada do Tom Cruise. Views/split mudam com o tempo — tratar como snapshot datado.

## Rotas sondadas e descartadas (404)

`Route not found` (rota inexistente na base): `/api/submission/campaigns/<id>`,
`/api/submission/pools/<id>/leaderboard|clips|top-clips`, `/api/platform/campaigns/<id>`,
`/api/submission/campaigns/<id>/requirements`, `/api/campaign/campaigns/<id>/my-payout-terms` (base certa: submission),
`/api/campaigns/<id>` (HTML 404 do Next). `/api/campaign/campaigns/<id>/requirements` **existe**, mas devolve
`{"message":"Campaign not found"}` para o UUID — requisitos operacionais vêm do `configuration` (acima).

## Submissões não aprovadas / de concorrentes (sondado 2026-12-18, Edge logado)

**Veredito: o CR não expõe vídeos rejeitados (nem detalhes) de outros criadores para uma conta creator.**
O que existe é só o recorte **público aprovado** (`metrics.topClips`, acima) + agregados da campanha.

| Tentativa | Resultado |
|---|---|
| `GET /api/submission/submissions?campaignIds=<id>&limit=100` | 200, 22 itens, `distinctUsers=1` → **só as minhas** (pending 20, approved 2; `reviewStatus`: tracking 20/approved 2; `brandRejected=0, flagged=0, isDeleted=0`, sem campo de motivo) |
| `GET /api/submission/submissions/<id-de-topClip-de-concorrente>` (rank 1 público) | **403** `{"message":"Unable to view submission!"}` |
| `GET /api/submission/pools/<id>/standings` | **403** `{"message":"Unable to view this pool!"}` |
| `GET /api/submission/submissions/counts?campaignIds=<id>` (±`projection=reviewHistory`) | 200, mas **escopo do dono**: `{all:22, approved:2, pending:20, rejected:0, deleted:0, coversRequestedScope:false}` = exatamente a minha lista; com `creatorView=true` → 422 "Review history requires one campaign and no filters" |
| `GET /api/submission/admin/pools/<id>` | **401** `{"message":"Requires service API key"}` (rota existe; exige chave de serviço, não sessão creator) |
| `GET /api/submission/submissions/campaign-summary?...` | 200 `[]` (superfície brand-side; sem linhas p/ creator) |
| `GET /api/submission/submissions/intake?campaignIds=<id>` | 200: `{almostFull:false, creatorMaxReached:false, held:false, intake:"open", joinRequired:false, postsLeft:78}` (78 = 100 − minhas 22) |
| Flight público da campanha | zero ocorrências de `rejected/pending/deleted` — só `topClips/topEarners/exampleClips/chartPoints` |

O que dá para aprender dos concorrentes sem violar o escopo:
- **Aprovados públicos** (`topClips`): 8 clips, todos YouTube; 6/8 sobre a risada do Tom Cruise; títulos com `@DrGuillaumeDulude`/tema pesquisável.
- **Agregados**: `approvedSubmissionCount:335`, criadores 105 (metrics) / 132 (poolSplit), `sharingCreatorCount:24` — a maioria está com share 0/`final:false`.
- **Causas de rejeição documentadas no brief** (gdoc no snapshot do scraper): off-tone/memes/piadas/edições humorísticas rejeitados; Guillaume em câmera ou falando em todo clip; audiência US/UK/AU; menção obrigatória na legenda; sem fatos inventados.
- **Minhas**: rejeitados = 0 (`brandRejected/flagged` também 0) — meus 20 pendentes estão em `reviewStatus:"tracking"`, não são erros.

## O que mais dá para extrair (sondado 2026-12-18)

### Já extraído nesta rodada

| Fonte | O que rendeu |
|---|---|
| `metrics.chartPoints` (flight público) | Série diária (31 buckets; zeros pré-launch): 14/dez 21.780 views/0 aprovados · 15/dez 312.334/29 · 16/dez 367.366/218 · 17/dez 233.642/88 · 18/dez (parcial) 46.173/0. Soma aprovados = 335 ✓ |
| `GET /api/campaign/campaigns/discover/top-clips` (completo) | 8 campanhas globais, cada uma com `topClips` (**10**) + `topEarners` (**3**, `earnedCents/totalViews/approvedSubmissionCount/username/whopUsername`). Ex.: HealthMeter paga `fylarfuf` US$ 3.081,65 (4,9M views, 51 aprovados) |
| `GET /api/submission/submissions/candidate-videos?campaignId=<id>` | `{accounts[12], videos[43], fetchedAt, maxAgeMinutes:30, submitMarginSeconds:60}`. Contas: IG/TT `ok`, YouTube `unavailable` (3), FB/X `platform_not_accepted`, `newCount:0` em todas. Vídeos: `submitted_here:13, used_elsewhere:28, too_old:2` (nenhum elegível não-submetido no momento; `submitBy` = publicado+30min) |
| `GET /api/campaign/campaigns/discover/gta/leaderboard` | 200 histórico (contest GTA encerrado): `creatorCount:3352`, `rows:50`, `since:2026-11-18`, `until:2026-12-10`, `doubleSince:2026-11-22`, `rulesUrl:/gta6-contest-rules` |
| Snapshot local do scraper (`.clippia/scraper/snapshots/2026-12-15T031845_43c7d7af.json`) | Keys presentes: `campaigns/detail`, `organizations/public-profile`, `campaign-intake/status`, `campaign-disclaimer`, `submissions/summary/campaign=[null]` (defeito já conhecido — sem dado novo) |

### Bloqueado ou não confirmado (evidência)

| Tentativa | Resultado |
|---|---|
| `GET /api/submission/pools/<id>/end-preview` | **403** `{"message":"Unable to end this pool!"}` (ação de marca) |
| `GET /api/submission/submissions/<minha>/audience` | **403** `{"message":"This credential cannot call this route."}` |
| `GET /api/submission/submissions/<minha>/platform-analytics` | **404** `{"message":"Submission not found"}` — rota existe, mas o id esperado não é o da submissão (shape não confirmado) |
| `GET /api/analytics/stats/creator-leaderboard?organizations=<org>&start=<ISO>&end=<ISO>` | Schema exige `organizations/start/end` (ISO datetime). Com UUID da org: **422** "Selection requires at least one organization or campaign" (escopo de marca — conta creator não seleciona a org); com slug: **422** "Invalid value" |

### Ainda extraível sob demanda (rotas GET conhecidas, não chamadas)

`auto-track/history` (histórico dos meus auto-tracks), `appeals/clip-states` (estado de apelação das minhas),
`judge-feedback/summary`, `insights-audience/-engagement` (contas próprias), `discover/top-searched?range=`,
`discover/facets`, `organizations/public-profile` (via snapshot), e o flight público de **qualquer** campanha
(mesmo método do topClips) para benchmark cross-campanha.

## Mapa completo + candidatas a bounty (sondado 2026-12-18, só GETs de leitura)

### Inventário de rotas (clientes RPC nos chunks públicos)

Factory **F** (serviço `campaign`, chunk `3mybsj2-je75l.js`, slice `"F",0,function(a)` → `"K",0`):
**225 rotas** extraídas por regex `b.<cadeia>.$<método>` — por segmento: `campaigns` 90, `admin` 62,
`brand-accounts` 37, `organizations` 9, `delegated` 9, `campaign-groups` 7, `brand-setup-links` 5,
`brand-invites` 2, `invite-links` 2, `listed-campaigns` 1, `sounds` 1.
As factories dos demais serviços (`submission`, `platform`, `user`, `payments`, `analytics`, `application`,
`ledger`, `organization`, `partner`) têm subconjuntos próprios — as de `submission` (pools/submissions/appeals/
candidate-videos/auto-track) foram mapeadas nas seções acima. Total real do cliente ≈ centenas de rotas;
este documento cobre as verificadas por requisição real.

### Fronteiras de autenticação verificadas (evidência)

| Superfície | Sem auth (fetch direto) | Sessão creator (Edge) |
|---|---|---|
| `/api/submission/pools/<id>/me`, `/api/submission/submissions?...` | **401** `Authentication required` | 200 (dono) |
| `/api/campaign/campaigns/<id>`, `.../discover/top-clips`, `.../facets` (111 categorias), `.../top-searched?range=7d` (15), `.../gta/leaderboard` | **200** (campanha pública `private:false`; por design) | 200 |
| Admin: `/api/campaign/admin/discover/clips`, `/admin/fronts`, `/admin/snapshot/<id>`, `/admin/campaigns/<id>/fee`, `.../creator-fee`, `.../feature-flags`, `.../report-setup`, `.../api-access`, `/admin/organizations/<org>/fraud-case`; `/api/submission/admin/pools/<id>` | — | **401** `Requires service API key` (todas) |
| Dono/IDOR: detalhe de submissão de concorrente; `pools/<id>/standings`; `<id>/audience`; `<id>/platform-analytics` | — | **403** `Unable to view submission!` / `Unable to view this pool!` / `This credential cannot call this route.` / **404** scoped |
| Injeção de filtro: `submissions?userId=<concorrente>`, `counts?userId=<concorrente>` | — | parâmetro **ignorado** — volta só o dono (22 itens, `distinctUsers=1`; `coversRequestedScope:false`) |
| `appeals/clip-states?subjectIds=<id>` | — | concorrente → `{filed:[],unfiled:[]}` (omitido); meu id → listado em `unfiled` com `eligible:false` |
| Filtros: `submissions?status=rejected` | — | honrado (len 0 = meus rejeitados reais) |

### Candidatas a bounty (ranqueadas)

1. **[Baixa–média] MP4s re-hospedados sem auth nem assinatura.** `GET cdn.contentrewards.com/downloaded-videos/<uuid>/<platform>_<postid>.mp4`
   → **206** `video/mp4` com `Range` honrado (ex.: rank 1 público = 963.194 bytes). As URLs vazam no payload público
   (`metrics.topClips[].videoUrl`) → qualquer pessoa baixa o arquivo-fonte de todos os top clips (scraping em massa,
   custo de banda, reuso fora da plataforma). Sugestão de relatório: signed URLs expiráveis.
2. **[Baixa] Detalhe público sem auth expõe `configuration` completa** (regras, link do gdoc de referência, `poolSplit` corrente, ids de organização).
   Por design para `private:false`; **antes de afirmar**: testar uma campanha `private:true` (não coberto nesta sondagem).
3. **[Baixa/oráculo] Erros de validação enumeram o contrato**: 422 lista campos/tipos (`subjectIds`, `organizations/start/end` ISO);
   `appeals/clip-states` distingue id próprio (listado) de terceiro (omitido). Impacto mínimo (ids de topClips já são públicos).
4. **[Processo] `/.well-known/security.txt` → 404.** Confirmar o canal/scope oficial da bounty antes de submeter qualquer item.
5. **[Não testado de propósito — POSTs/PUTs mutáveis]** Superfície de maior valor p/ verificar, **somente dentro do scope da bounty
   e com contas/org de teste próprias**: `createCampaignAsActor`, `fundCampaignAsActor`, `updateCampaignAsActor`,
   `approveSubmissionAsActor`, `createSubmissionAsActor`, `backfillCampaignAsActor`, `payout-override` (POST/DELETE),
   `setCampaignFee/setCampaignCreatorFee` (PUT), `adminMarkCampaignFrontPaid`, `submissions/exports` (POST),
   `check-results/:id/adjudicate`. Pergunta central: o endpoint valida que o ator pode agir naquela org/campanha?
   **Nunca** testar em campanha/criador real de terceiros.

**Veredito:** nenhum IDOR reproduzido em GET somente-leitura. Os controles estão consistentes — owner-scope forçado
(ignorando `userId` injetado), admin atrás de service key nas duas bases (`campaign` e `submission`), e 401 sem sessão
nas superfícies de `submission`. O achado reportável mais concreto até aqui é o item 1 (mídia crua pública).

### Inventário completo por factory (chunk `3mybsj2-je75l.js`)

Contagem de definições `getter -> MÉTODO <cadeia>` por factory exportada (união com sobreposição entre serviços;
a rota só existe na base do serviço que a registra — as demais respondem `Route not found`):

| Factory | Serviço (base) | Rotas | Superfície notável |
|---|---|---|---|
| `F` | campaign `/api/campaign` | 225 | campaigns 90, **admin 62**, brand-accounts 37 |
| `o` | submission `/api/submission` | 145 | submissions 53, appeals 17, campaigns 21, **admin 13**, pools 4 |
| `d` | payments `/api/payments` | 93 | payout-accounts 25, **admin 26** (financeiro), deposits 12 |
| `i` | platform `/api/platform` | 90 | support-threads 22, **admin 23**, chats 8, webhook-endpoints 7 |
| `K` | organization `/api/organization` | 60 | organizations 29, **admin 15** (feature-flags, ban-history), members 10 |
| `b` | partner `/api/partner` | 49 | **admin 31** (adjustments/memberships/attributions), me 17 |
| `r` | user `/api/user` | 48 | social-media-accounts 13, **admin 15** (ban, impersonation-candidates), account-deletion 6 |
| `q` | analytics `/api/analytics` | 45 | stats 35, experiments 4, audit 3 |
| `_` | auth `/api/auth` | 32 | authenticate 24, authorize 3 (**impersonation**), oauth 2 |
| `D` | ledger `/api/ledger` | 7 | accounts 5, admin 1 (`transactions`) |
| `c` | application `/api/application` | 4 | application-forms |

Total: **798 definições** no cliente (com sobreposição; ~225 só na factory campaign já contada antes).

### Sondagens GET restantes (2026-12-18, sessão creator)

- **Admin campaign (10 rotas `discover/*`)**: `brain`, `brain/ranges`, `brain/suggestions`, `boosts`, `hero`,
  `hero/settings`, `gta-lineup`, `search-insights`, `section-pins`, `signals/status` → **todas 401** `Requires service API key`.
  Somadas às 8 anteriores, são **18 GETs admin só na base campaign**, todos 401.
- **Payments admin**: `creator-payout-accounts/<eu>`, `creator-payout-accounts/<concorrente>`, `organization-bank-payouts/waiting` → **401** (PII financeira atrás de service key, inclusive para o próprio id).
- **User**: `users/impersonation-candidates` → **403** `You do not have permission to search users.`; `admin/users`, `admin/users/<concorrente>/social-accounts` → **401**.
- **Auth**: `GET /api/auth/authorize/impersonation` → 200 `{allowed:false, readonly:[redacted], scope:"listed"}` (sem vazamento além dos booleanos).
- **Organization**: `admin/organizations`, `admin/organizations/<org>/members` → **401**; `organizations/<org>/payout-businesses` → **403** `Missing required permission`.
- **Partner/Ledger**: `admin/credits/held-totals`, `admin/transactions` → **401**.
- **Overrides na base certa**: `GET /api/submission/campaigns/<id>/creator-overrides` e `.../group-overrides` → **403**
  `Only the campaign's managers can change its payout terms` (na base campaign davam 404 — a factory F é superconjunto genérico).
- `GET /api/campaign/organizations/<org>/community-candidates` → **404** `Organization not found` (sem dado; lookup escopado).

### Rascunho de submissão (bug bounty)

**Título:** arquivos de mídia re-hospedados acessíveis sem autenticação via CDN (URLs expostas no payload público).
**Severidade sugerida:** baixa–média (info disclosure / abuso de banda).
**Repro:** (1) abrir o payload público de qualquer campanha via `GET /c/campaigns/<id>` e ler `metrics.topClips[].videoUrl`;
(2) `curl -H "Range: bytes=0-99" https://cdn.contentrewards.com/downloaded-videos/<uuid>/youtube_<postid>.mp4` sem cookies →
**206 Partial Content**, `video/mp4`, `Content-Range` com o tamanho total. Nenhuma assinatura/expiração.
**Impacto:** download em massa dos arquivos-fonte de todos os clips públicos (e dos próprios clips via lista do dono),
reuso fora da plataforma e custo de banda/egresso para o operador.
**Correção sugerida:** URLs assinadas de curta duração (ou servir via rota autenticada com redirect temporário), principalmente para mídia não pública.

**Negativos verificados (não são achados — controles OK):** IDOR em submissões/standings/audience (403/404 escopado),
injeção `userId` ignorada, admin atrás de service key nas bases campaign/submission/payments/organization/user/partner/ledger,
impersonation negada por permissão (403) e `authorize/impersonation` com `allowed:false`, overrides de payout atrás de manager (403).

**Não testado (exige scope + contas de teste próprias):** POST/PUT mutáveis `*AsActor`
(`create/fund/update_campaign`, `approve/createSubmissionAsActor`, `backfill`), `payout-override`, setters de fee,
`mark-paid`, `submissions/exports`, `adjudicate`, fluxos de token do serviço auth (`one-time-token`, `connect-link`, `payout-change`).

### Contato/scope da bounty

Não confirmado a partir daqui: `contentrewards.com/.well-known/security.txt` → 404; `www.` → 301 p/ apex (404);
`/security` e `/bug-bounty` → 404 (SPA); `whop.com/.well-known/security.txt` → 404. Busca web indisponível nesta sessão (402).
**Pendente do usuário:** link do programa (HackerOne/Bugcrowd/self-hosted) para confirmar scope antes de submeter.

### Taxonomia de erros (sondado 2026-12-18: sem auth × autenticado, id real × aleatório)

Códigos visíveis via fetch sem auth (o browse redacta `error.code` na sessão autenticada):
`NOT_AUTHORIZED` (401) e `INVALID_API_KEY` (401). Mensagens autenticadas abaixo são literais das respostas.

| Família | Status/code | Quando | O que revela |
|---|---|---|---|
| AuthN primeiro | 401 `NOT_AUTHORIZED` "Authentication required" | rotas submission/auth **sem sessão** (detail, standings, audience, counts, overrides, impersonation, id aleatório) | precedência correta: nada vaza pré-login |
| Service-key primeiro | 401 `INVALID_API_KEY` "Requires service API key" | **admin em todas as bases — inclusive sem sessão** | precedência invertida: anonimo enumera a superfície admin + o esquema (sessão é ignorada ali) |
| Prefixo inexistente | 404 `text/html` (SPA do Next) | `/api/discover/...`, `/api/stats/...`, `/api/campaigns/...` | enumeração de prefixos de serviço registrados (HTML ≠ JSON) |
| Rota inexistente | 404 JSON `Route not found` | path errado dentro de serviço registrado | idem, camada serviço |
| Recurso escopado | 404 JSON "Submission not found" / "Campaign not found" / "Organization not found" | lookup por chave errada ou fora do escopo | uniforme por rota (sem oráculo — ver testes) |
| Dono/permissão (uniforme) | 403 "Unable to view submission!", "Unable to view this pool!", "Only the campaign's managers can change its payout terms", "This credential cannot call this route.", "Missing required permission", "You do not have permission to search users." | autenticado sem direito | **pré-lookup**: id real de concorrente e UUID aleatório recebem a *mesma* resposta |
| Validação | 422 "Invalid request data" + `fields{...}` | id curto (`123`), params faltantes/tipos errados (pós-auth) | schema da API (campos, tipos, regras como "Review history requires one campaign and no filters", "Selection requires at least one organization or campaign") |
| Negado-mas-200 | 200 `{allowed:false, scope:"listed"}` (impersonation), counts zerados p/ campanha aleatória, lista ignorando `?userId=` | bordas de autorização | sem dado; escopo silencioso do dono |

**Testes de oráculo de existência (UUID real de concorrente × `11111111-2222-4333-8444-555555555555`):**
- `GET /api/submission/submissions/<id>` → **403 idêntico** nos dois casos (sem oráculo).
- `GET /api/submission/pools/<id>/standings` → **403 idêntico** (sem oráculo).
- `GET /api/submission/campaigns/<id>/creator-overrides` → **403 idêntico** (sem oráculo).
- `GET .../<id>/platform-analytics` → **404 idêntico** nos dois casos (sem oráculo; família difere do detail — fingerprint, não vazamento).
- `GET /api/campaign/campaigns/<id>` (rota pública) → 404 "Campaign not found" p/ aleatório × 200 p/ real: oráculo de existência de campanha, mas ids de campanha são públicos por design (impacto desprezível; voltaria a importar se um id `private` vazasse).

**Veredito sobre a sensação de vulnerabilidade:** as mensagens diferentes são, em sua maioria, camadas de middleware distintas
(authN → service-key → permissão → dono → validação), e os pontos consequentes estão corretos (403 uniforme pré-lookup = sem IDOR/oráculo).
Os smells reais são de hardening/consistência, severidade baixa:
1. admin responde `INVALID_API_KEY` **antes** de qualquer authN (anonimo mapeia a superfície admin inteira);
2. enumeração de prefixos via 404 HTML × JSON;
3. 422 pós-auth expõe schema/contrato (facilita montar payloads mutáveis válidos);
4. mensagens 403 heterogêneas funcionam como fingerprint de família de rota/permissão;
5. inconsistência detail(403 uniforme) × platform-analytics(404 uniforme) — sem vazamento, mas denuncia implementações distintas.
Recomendação p/ relatório: um único item consolidado de *error-handling consistency* (severidade baixa), não achados separados.

### Elicitação — 10 ângulos novos testados/eliminados (2026-12-18)

Métodos: Red Team (1, 4, 5), Identify Risks (2, 3, 6, 7), Stakeholder Round Table (8), Hindsight (9), Tree of Thoughts (10).

| # | Ângulo / hipótese | Teste (só leitura) | Veredicto |
|---|---|---|---|
| 1 | Timing oracle: 403 uniforme, mas tempo↔existência | detail ×3 concorrente (332/312/340ms) ×3 aleatório (261/360/248ms) | **Eliminado** — faixas sobrepostas, sem sinal |
| 2 | Flight RSC vaza queries extras (`topEarners`, `submissions/summary`) | `GET /c/campaigns/<id>?_rsc=` sem auth → 200 `text/x-component` 83KB, `topEarners:[]`, 0× "rejected" | **Eliminado** (ressalva: RSC autenticado não é inspecionável — body omitido pelo browse) |
| 3 | CORS reflete `Origin` em endpoint público | `Origin: https://evil.example` no detalhe → sem `Access-Control-Allow-Origin` | **Eliminado** |
| 4 | Preview de token auth (`connect-link`) sem auth vaza dados | sem auth → 422 `VALIDATION` "token ≥40 chars" (pré-lookup) | **Eliminado** — só schema leak já catalogado |
| 5 | Analytics aceita org estrangeira no `creator-leaderboard` | org TROLLHEIM (`f30ae1b6…`) → 422 "Selection requires at least one organization or campaign" | **Eliminado** — escopo server-side por orgs gerenciadas |
| 6 | Method confusion: GET executa ação de rota POST-only | `GET /submissions/exports` → 422 `Invalid UUID` (cai na rota `:id`, validação primeiro) | **Eliminado** |
| 7 | `webhook-endpoints` (platform) lista sem escopo | `GET /api/platform/webhook-endpoints` bare → 404 `Route not found` | **Eliminado** |
| 8 | `organizations/public-profile` expõe stats sensíveis | payload do snapshot: `profile{handle,links,verified:true}` + `stats{campaignsLaunched:259}` — tudo público; guesses de rota nas bases campaign/organization → 404 | **Eliminado** |
| 9 | Rate-limit ausente em endpoints públicos | — | **Eliminado por decisão** — não martelar produção; só com autorização do programa |
| 10 | POST `creator-page` aceita filtro cross-creator | Autorizado pelo usuário e executado (somente-leitura, sessão Edge): schema do 422 = todos os campos string (`campaignIds`, `organizationIds`, `userIds`, `limit`). Baseline `userIds=<eu>` → 200, 1 item meu. Variante `userIds=<concorrente>` → 200, **1 item meu** (`firstIsMine:true`, `firstIsComp:false`, `distinctUsers:1`) — filtro ignorado, escopo de dono forçado no servidor também no POST | **Eliminado** — sem vazamento cross-creator (rodada encerrada) |

Saldo: **rodada encerrada — 9 ângulos eliminados com evidência + 1 eliminado por decisão de segurança (rate-limit, nº 9).** Nenhum achado novo além dos já catalogados (MP4 CDN, taxonomia de erros). Pendências restantes são externas à elicitação: scope/contato da bounty, campanha privada p/ teste e POSTs mutáveis (`*AsActor` etc.) — ver Pendências.

### Versões instaladas + env pública (sondado 2026-12-18)

**Alvo (contentrewards.com):**

| Componente | Versão / sinal | Fonte |
|---|---|---|
| App (cliente) | **2.1.543** | `GET /c/api/app-version` |
| Next.js | presente (`X-Powered-By: Next.js`), App Router (sem `__NEXT_DATA__`/buildId), **Turbopack** (`turbopack-398c0bzikdw6z.js`) → Next 15+; string de versão do Next não exposta nos chunks | headers + HTML |
| React / ReactDOM | **19.3.0-canary-89d7b2b4-20261123** (build canary embutida no bundle) | string `version=` nos chunks |
| Sentry | release `067a26e32a88` (header `baggage`); env cai p/ `"production"` fora da Vercel | runtime |
| PostHog | ingest `ver=1.393.4`; 1 chave `phc_…` nos chunks (pública por design) | chamadas `/c/ingest/e/` |
| GA4 / GTM | `G-JBCN43Y2HQ` / `GTM-TPZG265Q` | chunks/página |
| Intercom | widget `hxlovrdw` (`widget.intercom.io/widget/hxlovrdw`) | headers/cookies |
| Infra | **CloudFront** (`Server`/`Via`), HSTS `max-age=86400` (1 dia — curto), sem CSP visível na resposta amostrada | headers |
| CDN de mídia | `crusercontent.com` (image resizing `/cdn-cgi/image/`) + `cdn.contentrewards.com` (mp4) | payloads |

**Env pública (nomes referenciados nos 80 chunks, ~3,79 MB):**
`NEXT_PUBLIC_WHOP_APP_ID` (SDK Whop; erro no código se ausente), `NEXT_PUBLIC_VERCEL_ENV` (lida pelo Sentry),
`NEXT_PUBLIC_GT_PROJECT_ID` e `NEXT_PUBLIC_GT_DEV_API_KEY` (gt-i18n; lidas como `env.NEXT_PUBLIC_…` com fallback p/ `GT_*`).
**Nenhum valor literal** encontrado: sem atribuições em texto puro (HTML/flight/chunks), nenhum `apiKey=` literal e nenhum
padrão secret-like (`AKIA…`, `sk-…`, `ghp_…`, `xox…`) — os valores vivem no shim de runtime `env.*`, não vazados no bundle.

**Exposição acidental:** `/.env` → 404 (página SPA), `/.git/HEAD` → 404, `/c/.env` → 200 **é só o fallback SPA** (HTML do app, não env).

**Máquina local (repo/ferramentas):** Python **3.12.10** · Node **v24.22.3** · FFmpeg **9.1-full_build** (gyan.dev) ·
yt-dlp **2026.11.23** · clippia **0.1.0**.

### Spikes pedidos (approve sem autorização; saque crypto) — mapeados, exploração NÃO executada

> Limite adotado: nenhum POST mutável executado e nenhuma tentativa de saque/manipulação. Aprovar clipe de terceiro ou
> drenar saldo em produção seria fraude, e o scope da bounty ainda não está confirmado. Abaixo só o que foi verificado
> por leitura (previews/GETs na sessão do usuário) + o plano de teste seguro para quando houver scope e contas de teste.

**AP-1 — Aprovar clipes sem autorização**
- Superfície (factory `o`/submission): `POST /submissions/:id/approve` (`approveSubmissionAsActor`),
  `POST /submissions/create-as-actor`, `POST /campaigns/:campaignId/backfill-as-actor`,
  `PUT /submissions/:id/payout-override`, `PUT .../creator-overrides/:userId`, `POST /check-results/:id/adjudicate`.
- Leituras verificadas: preview `GET /campaigns/<id>/backfill-as-actor` → **403** "This credential cannot call this route.";
  `GET /submissions/<concorrente>/payout-override` → **403** managers; `GET .../creator-overrides/<concorrente>` → **403** managers.
- Plano seguro (scope confirmado + org de teste onde o usuário é manager + 2ª conta creator de teste): enviar clipe de teste
  próprio (pendente) e tentar aprovar (a) como creator comum, (b) como outro creator, (c) sem sessão — esperado 403/401.
  Nunca em submissão real de terceiro.

**CR-1 — Saque com crypto ("money draw")**
- Cliente: **0** literais `crypto/usdc/bitcoin/ethereum/solana`; `wallet` só em `wallet-checkout` (depósito entrando).
  O catálogo é do servidor: `GET /api/payments/creator-payout-accounts/supported-methods` → **200, 21 métodos**, incluindo
  PIX BRASIL, Bank Wire, PayPal e **USDT0 on Plasma** (`deliveryType:"cryptocurrency"`, ids `podst_*`).
- Fluxo legítimo (factory `d`/payments): `POST .../methods` (adicionar método) → `POST .../withdrawals/quotes` →
  `POST .../withdrawals/code` (código por e-mail) → `POST .../withdrawals`. Conta atual: `setup:"ready"`,
  `identityStatus:"approved"`, `methods:[]` → `state:"method_needed"` (bloqueado até configurar método); `/withdrawals` → `[]`.
- Manipulação (adulterar valor, race/double-submit, trocar `methodId`, pular o código) **não executada**; plano seguro =
  conta de teste + saldo de teste próprio + scope confirmado + valores mínimos, observando idempotency/estados.

## Apêndice A — inventário completo de requisições do cliente (gerado dos chunks)

Gerado em 2026-12-18 a partir do chunk `3mybsj2-je75l.js` (factories por `baseUrl`): **798 definições** em 11 factories. Caminhos são templates (`:param`) relativos à base de cada serviço. `GET leitura` = leitura (escopo dono/público a confirmar caso a caso); `GET admin` = leitura restrita a service key; `mutante` = POST/PUT/PATCH/DELETE — **não disparar** sem scope da bounty + contas de teste próprias. As requisições de página/flight/RSC verificadas à mão estão nas seções acima. Limitação: factories que usam proxy `T(b)` (auth) podem ter cadeias não capturadas por este regex.

#### Factory `D` — serviço `ledger` (`/api/ledger`) — 7 rotas

| Método | Caminho | Getter | Uso |
|---|---|---|---|
| POST | `/api/ledger/accounts/batch-balances` | `getAccountBalances` | mutante |
| POST | `/api/ledger/accounts/campaign-last-spend` | `getCampaignLastSpend` | mutante |
| POST | `/api/ledger/accounts/history` | `getAccountHistory` | mutante |
| GET | `/api/ledger/accounts/my-activity` | `getMyBalanceActivity` | GET leitura |
| POST | `/api/ledger/accounts/my-payout-credits` | `getMyPayoutCredits` | mutante |
| GET | `/api/ledger/admin/transactions` | `listTransactions` | GET admin |
| GET | `/api/ledger/delegated/self/balance` | `getDelegatedBalance` | GET leitura |

#### Factory `F` — serviço `campaign` (`/api/campaign`) — 225 rotas

| Método | Caminho | Getter | Uso |
|---|---|---|---|
| GET | `/api/campaign/admin/brand-accounts` | `listAdminBrandAccounts` | GET admin |
| GET | `/api/campaign/admin/brand-accounts/:id` | `getAdminBrandAccount` | GET admin |
| GET | `/api/campaign/admin/brand-accounts/:id/feature-flags` | `getBrandFlagOverrides` | GET admin |
| PUT | `/api/campaign/admin/brand-accounts/:id/feature-flags/:flagKey` | `setBrandFeatureFlag` | mutante |
| POST | `/api/campaign/admin/brand-accounts/:id/members` | `addPreviewMember` | mutante |
| PUT | `/api/campaign/admin/brand-accounts/:id/preview-campaigns` | `setPreviewCampaigns` | mutante |
| POST | `/api/campaign/admin/brand-accounts/preview` | `createPreviewBrand` | mutante |
| POST | `/api/campaign/admin/campaign-api-access` | `setCampaignApiAccess` | mutante |
| POST | `/api/campaign/admin/campaign-report-data` | `getCampaignReportData` | mutante |
| GET | `/api/campaign/admin/campaigns/:id/api-access` | `getCampaignApiAccess` | GET admin |
| GET | `/api/campaign/admin/campaigns/:id/creator-fee` | `getCampaignCreatorFee` | GET admin |
| PUT | `/api/campaign/admin/campaigns/:id/creator-fee` | `setCampaignCreatorFee` | mutante |
| GET | `/api/campaign/admin/campaigns/:id/feature-flags` | `getCampaignFlagOverrides` | GET admin |
| PUT | `/api/campaign/admin/campaigns/:id/feature-flags/:flagKey` | `setCampaignFeatureFlag` | mutante |
| GET | `/api/campaign/admin/campaigns/:id/fee` | `getCampaignFee` | GET admin |
| PUT | `/api/campaign/admin/campaigns/:id/fee` | `setCampaignFee` | mutante |
| DELETE | `/api/campaign/admin/campaigns/:id/report-import` | `clearCampaignReportImport` | mutante |
| PUT | `/api/campaign/admin/campaigns/:id/report-import` | `replaceCampaignReportImport` | mutante |
| DELETE | `/api/campaign/admin/campaigns/:id/report-label` | `clearCampaignReportLabel` | mutante |
| PUT | `/api/campaign/admin/campaigns/:id/report-label` | `setCampaignReportLabel` | mutante |
| GET | `/api/campaign/admin/campaigns/:id/report-setup` | `getCampaignReportSetup` | GET admin |
| DELETE | `/api/campaign/admin/campaigns/:id/review-hold` | `clearCampaignReviewHold` | mutante |
| PUT | `/api/campaign/admin/campaigns/:id/review-hold` | `setCampaignReviewHold` | mutante |
| GET | `/api/campaign/admin/discover/boosts` | `adminDecideDiscoverBrainSuggestion` | GET admin |
| PUT | `/api/campaign/admin/discover/boosts` | `adminSetDiscoverBoosts` | mutante |
| GET | `/api/campaign/admin/discover/brain` | `adminDiscoverBrain` | GET admin |
| GET | `/api/campaign/admin/discover/brain/ranges` | `adminDiscoverBrain` | GET admin |
| GET | `/api/campaign/admin/discover/brain/suggestions` | `adminDiscoverBrain` | GET admin |
| POST | `/api/campaign/admin/discover/brain/suggestions/:id/decision` | `adminDecideDiscoverBrainSuggestion` | mutante |
| GET | `/api/campaign/admin/discover/clips` | `adminDiscoverClipModeration` | GET admin |
| DELETE | `/api/campaign/admin/discover/clips/exclusions` | `adminRestoreDiscoverClip` | mutante |
| POST | `/api/campaign/admin/discover/clips/exclusions` | `adminExcludeDiscoverClip` | mutante |
| GET | `/api/campaign/admin/discover/gta-lineup` | `adminDiscoverClipModeration` | GET admin |
| PUT | `/api/campaign/admin/discover/gta-row` | `adminSetDiscoverGtaRow` | mutante |
| GET | `/api/campaign/admin/discover/hero` | `?` | GET admin |
| PUT | `/api/campaign/admin/discover/hero` | `setDiscoverHero` | mutante |
| GET | `/api/campaign/admin/discover/hero/settings` | `?` | GET admin |
| PUT | `/api/campaign/admin/discover/hero/settings` | `adminSetDiscoverHeroSettings` | mutante |
| GET | `/api/campaign/admin/discover/pace` | `?` | GET admin |
| PUT | `/api/campaign/admin/discover/pace/:campaignId` | `adminSetDiscoverPace` | mutante |
| GET | `/api/campaign/admin/discover/search-insights` | `adminDiscoverSearchInsights` | GET admin |
| GET | `/api/campaign/admin/discover/section-pins` | `adminDiscoverSectionPins` | GET admin |
| PUT | `/api/campaign/admin/discover/section-pins` | `adminSetDiscoverSectionPins` | mutante |
| GET | `/api/campaign/admin/discover/signals/status` | `adminDiscoverSectionPins` | GET admin |
| POST | `/api/campaign/admin/fraud-cases` | `openFraudCase` | mutante |
| GET | `/api/campaign/admin/fraud-cases/:id` | `getFraudCase` | GET admin |
| POST | `/api/campaign/admin/fraud-cases/:id/advance` | `advanceFraudCase` | mutante |
| POST | `/api/campaign/admin/fraud-cases/:id/return` | `returnFraudCaseFunds` | mutante |
| POST | `/api/campaign/admin/fraud-cases/dispute-links` | `getFraudCaseDisputeLinks` | mutante |
| POST | `/api/campaign/admin/fraud-cases/preview` | `previewFraudCase` | mutante |
| GET | `/api/campaign/admin/fronts` | `adminListCampaignFronts` | GET admin |
| POST | `/api/campaign/admin/fronts` | `adminCreateCampaignFront` | mutante |
| POST | `/api/campaign/admin/fronts/:id/close` | `adminCloseCampaignFront` | mutante |
| GET | `/api/campaign/admin/fronts/:id/documents` | `adminListCampaignFrontDocuments` | GET admin |
| POST | `/api/campaign/admin/fronts/:id/documents` | `adminAttachCampaignFrontDocument` | mutante |
| DELETE | `/api/campaign/admin/fronts/:id/documents/:documentId` | `adminRemoveCampaignFrontDocument` | mutante |
| POST | `/api/campaign/admin/fronts/:id/mark-paid` | `adminMarkCampaignFrontPaid` | mutante |
| PATCH | `/api/campaign/admin/fronts/:id/payment` | `adminUpdateCampaignFrontPayment` | mutante |
| POST | `/api/campaign/admin/fronts/documents/uploads` | `adminPresignCampaignFrontDocument` | mutante |
| GET | `/api/campaign/admin/organizations/:organizationId/fraud-case` | `getOrganizationFraudCase` | GET admin |
| GET | `/api/campaign/admin/snapshot/:campaignId` | `getCampaignSnapshot` | GET admin |
| POST | `/api/campaign/admin/snapshots` | `getCampaignSnapshots` | mutante |
| GET | `/api/campaign/brand-accounts` | `edCampaigns` | GET leitura |
| DELETE | `/api/campaign/brand-accounts/:slug` | `deleteBrandAccount` | mutante |
| GET | `/api/campaign/brand-accounts/:slug` | `getBrandAccount` | GET leitura |
| PATCH | `/api/campaign/brand-accounts/:slug` | `updateBrandAccount` | mutante |
| GET | `/api/campaign/brand-accounts/:slug/agencies` | `listBrandAgencies` | GET leitura |
| GET | `/api/campaign/brand-accounts/:slug/campaign-page` | `getBrandCampaignPage` | GET leitura |
| GET | `/api/campaign/brand-accounts/:slug/campaigns` | `listBrandCampaigns` | GET leitura |
| GET | `/api/campaign/brand-accounts/:slug/campaigns/:campaignId` | `getBrandCampaign` | GET leitura |
| GET | `/api/campaign/brand-accounts/:slug/campaigns/:campaignId/accounts` | `getBrandCampaignAccounts` | GET leitura |
| GET | `/api/campaign/brand-accounts/:slug/campaigns/:campaignId/audience` | `getBrandCampaignAudience` | GET leitura |
| GET | `/api/campaign/brand-accounts/:slug/campaigns/:campaignId/budget` | `getBrandCampaignBudget` | GET leitura |
| GET | `/api/campaign/brand-accounts/:slug/campaigns/:campaignId/clips` | `listBrandCampaignClips` | GET leitura |
| GET | `/api/campaign/brand-accounts/:slug/campaigns/:campaignId/clips/:submissionId/views` | `getBrandClipViews` | GET leitura |
| GET | `/api/campaign/brand-accounts/:slug/campaigns/:campaignId/creators` | `listBrandCampaignCreators` | GET leitura |
| GET | `/api/campaign/brand-accounts/:slug/campaigns/:campaignId/sentiment` | `getBrandCampaignSentiment` | GET leitura |
| GET | `/api/campaign/brand-accounts/:slug/campaigns/:campaignId/summary` | `getBrandCampaignHeader` | GET leitura |
| GET | `/api/campaign/brand-accounts/:slug/campaigns/:campaignId/totals` | `getBrandCampaignMetrics` | GET leitura |
| GET | `/api/campaign/brand-accounts/:slug/campaigns/:campaignId/transactions` | `listBrandCampaignTransactions` | GET leitura |
| POST | `/api/campaign/brand-accounts/:slug/invites` | `createBrandInvite` | mutante |
| DELETE | `/api/campaign/brand-accounts/:slug/invites/:inviteId` | `revokeBrandInvite` | mutante |
| POST | `/api/campaign/brand-accounts/:slug/invites/:inviteId/resend` | `resendBrandInvite` | mutante |
| GET | `/api/campaign/brand-accounts/:slug/join-requests` | `listBrandJoinRequests` | GET leitura |
| POST | `/api/campaign/brand-accounts/:slug/join-requests/:requestId/approve` | `approveBrandJoinRequest` | mutante |
| POST | `/api/campaign/brand-accounts/:slug/join-requests/:requestId/decline` | `declineBrandJoinRequest` | mutante |
| GET | `/api/campaign/brand-accounts/:slug/library/campaigns` | `listBrandLibraryCampaigns` | GET leitura |
| GET | `/api/campaign/brand-accounts/:slug/library/clips` | `listBrandLibraryClips` | GET leitura |
| POST | `/api/campaign/brand-accounts/:slug/logo-uploads` | `presignBrandAccountLogoUpload` | mutante |
| DELETE | `/api/campaign/brand-accounts/:slug/members/:userId` | `removeBrandMember` | mutante |
| PATCH | `/api/campaign/brand-accounts/:slug/members/:userId` | `setBrandMemberRole` | mutante |
| GET | `/api/campaign/brand-accounts/:slug/overview` | `getBrandOverview` | GET leitura |
| GET | `/api/campaign/brand-accounts/:slug/payment-links` | `listBrandPaymentLinks` | GET leitura |
| POST | `/api/campaign/brand-accounts/:slug/profile-photo-adoptions` | `adoptBrandProfilePhoto` | mutante |
| POST | `/api/campaign/brand-accounts/:slug/profile-photo-uploads` | `presignBrandProfilePhotoUpload` | mutante |
| GET | `/api/campaign/brand-accounts/:slug/report` | `getBrandReport` | GET leitura |
| GET | `/api/campaign/brand-accounts/:slug/team` | `getBrandTeam` | GET leitura |
| GET | `/api/campaign/brand-accounts/:slug/top-clips` | `getBrandTopClips` | GET leitura |
| GET | `/api/campaign/brand-accounts/:slug/top-creators` | `getBrandTopCreators` | GET leitura |
| GET | `/api/campaign/brand-invites/:token` | `resolveBrandInvite` | GET leitura |
| POST | `/api/campaign/brand-invites/accept` | `acceptBrandInvite` | mutante |
| GET | `/api/campaign/brand-setup-links/:token` | `resolveBrandSetupLink` | GET leitura |
| POST | `/api/campaign/brand-setup-links/claim` | `claimBrandSetupLink` | mutante |
| POST | `/api/campaign/brand-setup-links/join` | `joinBrandAccount` | mutante |
| POST | `/api/campaign/brand-setup-links/logo-uploads` | `presignBrandLogoUpload` | mutante |
| POST | `/api/campaign/brand-setup-links/website-logo` | `findBrandLogoOnWebsite` | mutante |
| GET | `/api/campaign/campaign-groups` | `listCampaignGroups` | GET leitura |
| POST | `/api/campaign/campaign-groups` | `createCampaignGroup` | mutante |
| DELETE | `/api/campaign/campaign-groups/:id` | `deleteCampaignGroup` | mutante |
| GET | `/api/campaign/campaign-groups/:id` | `getCampaignGroup` | GET leitura |
| PATCH | `/api/campaign/campaign-groups/:id` | `updateCampaignGroup` | mutante |
| POST | `/api/campaign/campaign-groups/:id/report` | `prepareCampaignGroupReport` | mutante |
| GET | `/api/campaign/campaign-groups/for-campaign/:campaignId` | `getCampaignGroupForCampaign` | GET leitura |
| POST | `/api/campaign/campaigns` | `createCampaign` | mutante |
| DELETE | `/api/campaign/campaigns/:campaignId/creators/:userId` | `removeCampaignCreator` | mutante |
| GET | `/api/campaign/campaigns/:campaignId/disclaimers` | `listCampaignDisclaimers` | GET leitura |
| POST | `/api/campaign/campaigns/:campaignId/disclaimers` | `publishCampaignDisclaimer` | mutante |
| POST | `/api/campaign/campaigns/:campaignId/disclaimers/:version/confirmation` | `confirmCampaignDisclaimer` | mutante |
| DELETE | `/api/campaign/campaigns/:campaignId/disclaimers/live` | `removeCampaignDisclaimer` | mutante |
| GET | `/api/campaign/campaigns/:campaignId/disclaimers/live` | `getLiveCampaignDisclaimer` | GET leitura |
| GET | `/api/campaign/campaigns/:campaignId/invite-links` | `listCampaignInviteLinks` | GET leitura |
| POST | `/api/campaign/campaigns/:campaignId/invite-links` | `createCampaignInviteLink` | mutante |
| DELETE | `/api/campaign/campaigns/:campaignId/invite-links/:linkId` | `revokeCampaignInviteLink` | mutante |
| GET | `/api/campaign/campaigns/:campaignId/invites` | `listCampaignInvites` | GET leitura |
| POST | `/api/campaign/campaigns/:campaignId/invites` | `inviteCreators` | mutante |
| DELETE | `/api/campaign/campaigns/:campaignId/invites/:userId` | `revokeCampaignInvite` | mutante |
| GET | `/api/campaign/campaigns/:campaignId/requirements` | `getCampaignRequirements` | GET leitura |
| POST | `/api/campaign/campaigns/:campaignId/requirements/confirm` | `confirmCampaignRequirements` | mutante |
| POST | `/api/campaign/campaigns/:campaignId/requirements/import` | `importCampaignRequirements` | mutante |
| DELETE | `/api/campaign/campaigns/:id` | `deleteCampaign` | mutante |
| GET | `/api/campaign/campaigns/:id` | `getCampaign` | GET leitura |
| PATCH | `/api/campaign/campaigns/:id` | `updateCampaign` | mutante |
| GET | `/api/campaign/campaigns/:id/applications` | `listCampaignApplications` | GET leitura |
| GET | `/api/campaign/campaigns/:id/applications/:applicationId/social-accounts` | `listCampaignApplicationSocialAccounts` | GET leitura |
| POST | `/api/campaign/campaigns/:id/apply` | `applyToCampaign` | mutante |
| POST | `/api/campaign/campaigns/:id/apply/accounts` | `addApplicationAccounts` | mutante |
| GET | `/api/campaign/campaigns/:id/budget-return` | `getCampaignBudgetReturn` | GET leitura |
| POST | `/api/campaign/campaigns/:id/budget-return/dismiss` | `dismissCampaignBudgetReturn` | mutante |
| POST | `/api/campaign/campaigns/:id/budget-return/restore` | `restoreCampaignBudgetReturn` | mutante |
| POST | `/api/campaign/campaigns/:id/creator-accounts` | `listCampaignCreatorAccounts` | mutante |
| GET | `/api/campaign/campaigns/:id/daily-history` | `getCampaignDailyHistory` | GET leitura |
| GET | `/api/campaign/campaigns/:id/deposits/:depositId/funding` | `getDepositFunding` | GET leitura |
| POST | `/api/campaign/campaigns/:id/fund` | `fundCampaign` | mutante |
| POST | `/api/campaign/campaigns/:id/fund-as-actor` | `fundCampaignAsActor` | mutante |
| DELETE | `/api/campaign/campaigns/:id/join` | `leaveCampaign` | mutante |
| POST | `/api/campaign/campaigns/:id/join` | `joinCampaign` | mutante |
| GET | `/api/campaign/campaigns/:id/joins` | `listCampaignJoins` | GET leitura |
| POST | `/api/campaign/campaigns/:id/manage` | `performCampaignAction` | mutante |
| GET | `/api/campaign/campaigns/:id/move` | `getCampaignMove` | GET leitura |
| POST | `/api/campaign/campaigns/:id/move` | `moveCampaign` | mutante |
| GET | `/api/campaign/campaigns/:id/move-preview` | `getCampaignMovePreview` | GET leitura |
| GET | `/api/campaign/campaigns/:id/resources` | `listCampaignResources` | GET leitura |
| POST | `/api/campaign/campaigns/:id/resources` | `addCampaignResource` | mutante |
| DELETE | `/api/campaign/campaigns/:id/resources/:resourceId` | `removeCampaignResource` | mutante |
| PATCH | `/api/campaign/campaigns/:id/resources/:resourceId` | `moveCampaignResource` | mutante |
| GET | `/api/campaign/campaigns/:id/settings-history` | `getCampaignSettingsHistory` | GET leitura |
| POST | `/api/campaign/campaigns/:id/update-as-actor` | `updateCampaignAsActor` | mutante |
| POST | `/api/campaign/campaigns/applications/batch` | `listCampaignApplicationsBatch` | mutante |
| GET | `/api/campaign/campaigns/applications/me` | `listListedCampaigns` | GET leitura |
| GET | `/api/campaign/campaigns/applications/organization` | `listOrganizationApplications` | GET leitura |
| GET | `/api/campaign/campaigns/applications/organization/:applicationId` | `retrieveOrganizationApplication` | GET leitura |
| POST | `/api/campaign/campaigns/applications/review-account-requests` | `listApplicationAccountRequests` | mutante |
| POST | `/api/campaign/campaigns/applications/review-counts` | `getApplicationReviewCounts` | mutante |
| POST | `/api/campaign/campaigns/applications/review-facets` | `listApplicationReviewFacets` | mutante |
| POST | `/api/campaign/campaigns/applications/review-page` | `listApplicationReviewPage` | mutante |
| POST | `/api/campaign/campaigns/applications/review-queue` | `listApplicationReviewQueue` | mutante |
| GET | `/api/campaign/campaigns/budget-blocks` | `getCampaignBudgetBlocks` | GET leitura |
| GET | `/api/campaign/campaigns/budget-returns` | `listBudgetReturns` | GET leitura |
| POST | `/api/campaign/campaigns/create-as-actor` | `createCampaignAsActor` | mutante |
| GET | `/api/campaign/campaigns/discover` | `listDiscover` | GET leitura |
| GET | `/api/campaign/campaigns/discover/:campaignId/join-url` | `getDiscoverJoinUrl` | GET leitura |
| DELETE | `/api/campaign/campaigns/discover/:campaignId/not-interested` | `restoreDiscoverCampaign` | mutante |
| PUT | `/api/campaign/campaigns/discover/:campaignId/not-interested` | `dismissDiscoverCampaign` | mutante |
| GET | `/api/campaign/campaigns/discover/:campaignId/quiet-gate` | `getDiscoverQuietGate` | GET leitura |
| DELETE | `/api/campaign/campaigns/discover/:campaignId/save` | `unsaveDiscoverCampaign` | mutante |
| PUT | `/api/campaign/campaigns/discover/:campaignId/save` | `saveDiscoverCampaign` | mutante |
| GET | `/api/campaign/campaigns/discover/activity` | `getDepositFunding` | GET leitura |
| GET | `/api/campaign/campaigns/discover/beginner` | `getDiscoverBeginnerRow` | GET leitura |
| GET | `/api/campaign/campaigns/discover/category-views` | `getDiscoverCard` | GET leitura |
| GET | `/api/campaign/campaigns/discover/facets` | `getDiscoverFacets` | GET leitura |
| GET | `/api/campaign/campaigns/discover/gta` | `getDiscoverGtaRow` | GET leitura |
| GET | `/api/campaign/campaigns/discover/gta/leaderboard` | `getDiscoverGtaLeaderboard` | GET leitura |
| GET | `/api/campaign/campaigns/discover/hero` | `listDiscoverHero` | GET leitura |
| GET | `/api/campaign/campaigns/discover/home` | `getDiscoverHome` | GET leitura |
| POST | `/api/campaign/campaigns/discover/home/refresh` | `redeemInviteLink` | mutante |
| GET | `/api/campaign/campaigns/discover/home/rows/:key` | `getDiscoverHomeRow` | GET leitura |
| POST | `/api/campaign/campaigns/discover/labels` | `listDiscoverLabels` | mutante |
| GET | `/api/campaign/campaigns/discover/organizations/:organizationId/catalogue` | `getDiscoverOrganizationCatalogue` | GET leitura |
| GET | `/api/campaign/campaigns/discover/public-home` | `getDiscoverPublicHome` | GET leitura |
| GET | `/api/campaign/campaigns/discover/saved` | `listOrganizationFronts` | GET leitura |
| POST | `/api/campaign/campaigns/discover/search` | `searchDiscover` | mutante |
| GET | `/api/campaign/campaigns/discover/search/status` | `getDiscoverQuietGate` | GET leitura |
| POST | `/api/campaign/campaigns/discover/session` | `recordDiscoverSession` | mutante |
| GET | `/api/campaign/campaigns/discover/top-clips` | `listDiscoverLabels` | GET leitura |
| GET | `/api/campaign/campaigns/discover/top-searched` | `listDiscoverTopSearched` | GET leitura |
| GET | `/api/campaign/campaigns/footage/drive-folder` | `listDriveFolderVideos` | GET leitura |
| GET | `/api/campaign/campaigns/footage/link-preview` | `previewFootageLink` | GET leitura |
| GET | `/api/campaign/campaigns/fronts` | `listOrganizationFronts` | GET leitura |
| GET | `/api/campaign/campaigns/geo-rate-history` | `getGeoRateHistory` | GET leitura |
| POST | `/api/campaign/campaigns/periods` | `getCampaignPeriods` | mutante |
| POST | `/api/campaign/campaigns/requirement-imports` | `startDraftRulesImport` | mutante |
| GET | `/api/campaign/campaigns/requirement-imports/:jobId` | `getDraftRulesImport` | GET leitura |
| GET | `/api/campaign/campaigns/submissions/:submissionId/daily-history` | `getSubmissionDailyHistory` | GET leitura |
| GET | `/api/campaign/delegated/brand-accounts/:brandAccountId/campaigns` | `listDelegatedBrandCampaigns` | GET leitura |
| GET | `/api/campaign/delegated/brand-accounts/:brandAccountId/campaigns/:campaignId` | `retrieveDelegatedBrandCampaign` | GET leitura |
| GET | `/api/campaign/delegated/brand-accounts/:brandAccountId/campaigns/:campaignId/budget` | `retrieveDelegatedBrandCampaignBudget` | GET leitura |
| GET | `/api/campaign/delegated/brand-accounts/:brandAccountId/campaigns/:campaignId/creators` | `listDelegatedBrandCreators` | GET leitura |
| GET | `/api/campaign/delegated/brand-accounts/:brandAccountId/campaigns/:campaignId/history` | `retrieveDelegatedBrandCampaignHistory` | GET leitura |
| GET | `/api/campaign/delegated/brand-accounts/:brandAccountId/campaigns/:campaignId/submissions` | `listDelegatedBrandSubmissions` | GET leitura |
| GET | `/api/campaign/delegated/brand-accounts/:brandAccountId/campaigns/:campaignId/submissions/:submissionId/history` | `retrieveDelegatedBrandSubmissionHistory` | GET leitura |
| GET | `/api/campaign/delegated/self/brand-accounts` | `listDelegatedBrandAccounts` | GET leitura |
| GET | `/api/campaign/delegated/self/campaigns` | `listDelegatedCampaigns` | GET leitura |
| GET | `/api/campaign/invite-links/:token` | `previewInviteLink` | GET leitura |
| POST | `/api/campaign/invite-links/:token/redeem` | `redeemInviteLink` | mutante |
| GET | `/api/campaign/listed-campaigns` | `listListedCampaigns` | GET leitura |
| GET | `/api/campaign/organizations/:organizationId/brand-connections` | `listBrandConnections` | GET leitura |
| POST | `/api/campaign/organizations/:organizationId/brand-connections/:brandAccountId/campaigns` | `addBrandCampaigns` | mutante |
| GET | `/api/campaign/organizations/:organizationId/brand-setup-links` | `listBrandSetupLinks` | GET leitura |
| POST | `/api/campaign/organizations/:organizationId/brand-setup-links` | `createBrandSetupLink` | mutante |
| DELETE | `/api/campaign/organizations/:organizationId/brand-setup-links/:linkId` | `revokeBrandSetupLink` | mutante |
| POST | `/api/campaign/organizations/:organizationId/brand-setup-links/:linkId/resend` | `resendBrandSetupLink` | mutante |
| GET | `/api/campaign/organizations/:organizationId/campaign-brand-links` | `listCampaignBrandLinks` | GET leitura |
| PUT | `/api/campaign/organizations/:organizationId/campaigns/:campaignId/brand-account` | `setCampaignBrandAccount` | mutante |
| GET | `/api/campaign/organizations/:organizationId/community-candidates` | `listCommunityCandidates` | GET leitura |
| POST | `/api/campaign/sounds/resolve` | `resolveSound` | mutante |

#### Factory `K` — serviço `organization` (`/api/organization`) — 60 rotas

| Método | Caminho | Getter | Uso |
|---|---|---|---|
| GET | `/api/organization/admin/feature-flags` | `listFlagHolders` | GET admin |
| GET | `/api/organization/admin/feature-flags/:flagKey/config` | `getFlagConfig` | GET admin |
| PUT | `/api/organization/admin/feature-flags/:flagKey/config` | `setFlagConfig` | mutante |
| GET | `/api/organization/admin/feature-flags/:flagKey/holders` | `listFlagHolders` | GET admin |
| DELETE | `/api/organization/admin/feature-flags/:flagKey/organizations/:organizationId` | `clearOrganizationFeatureFlag` | mutante |
| POST | `/api/organization/admin/feature-flags/:flagKey/preview` | `previewFlag` | mutante |
| DELETE | `/api/organization/admin/feature-flags/:flagKey/users/:userId` | `clearUserFeatureFlag` | mutante |
| POST | `/api/organization/admin/members/ban-history` | `getBrandBanHistory` | mutante |
| GET | `/api/organization/admin/organizations` | `listPlatformOrganizations` | GET admin |
| GET | `/api/organization/admin/organizations/:organizationId/feature-flags` | `getOrganizationFlagStates` | GET admin |
| GET | `/api/organization/admin/organizations/:organizationId/members` | `listPlatformOrganizationMembers` | GET admin |
| PATCH | `/api/organization/admin/organizations/:organizationId/profile` | `moderateOrganizationProfile` | mutante |
| GET | `/api/organization/admin/users/:userId/feature-flags` | `getUserFlagStates` | GET admin |
| PATCH | `/api/organization/admin/users/:userId/flags/:flagKey` | `setUserFeatureFlag` | mutante |
| GET | `/api/organization/admin/users/:userId/memberships` | `listPlatformUserMemberships` | GET admin |
| GET | `/api/organization/capabilities/me` | `getMyCapabilities` | GET leitura |
| GET | `/api/organization/delegated/self/organizations` | `listDelegatedOrganizations` | GET leitura |
| POST | `/api/organization/discord/servers` | `listDiscordAutoJoinServers` | mutante |
| POST | `/api/organization/discord/servers/join` | `joinDiscordServers` | mutante |
| GET | `/api/organization/members/:organizationId` | `listMembers` | GET leitura |
| POST | `/api/organization/members/:organizationId` | `memberAction` | mutante |
| POST | `/api/organization/members/:organizationId/ban-reason-checks` | `checkBanReason` | mutante |
| GET | `/api/organization/members/:organizationId/banned-ids` | `listBannedMemberIds` | GET leitura |
| GET | `/api/organization/members/:organizationId/banned-teammates` | `listBannedTeammates` | GET leitura |
| GET | `/api/organization/members/:organizationId/bans/:userId` | `getMemberBan` | GET leitura |
| POST | `/api/organization/members/:organizationId/community` | `addCommunityMembers` | mutante |
| POST | `/api/organization/members/:organizationId/invites` | `inviteTeamMembers` | mutante |
| GET | `/api/organization/members/:organizationId/me` | `getMyMembership` | GET leitura |
| GET | `/api/organization/members/me/community-standing` | `listMyCommunityStandings` | GET leitura |
| GET | `/api/organization/organization-invite-links/:token` | `previewOrganizationInviteLink` | GET leitura |
| POST | `/api/organization/organization-invite-links/:token/redeem` | `redeemOrganizationInviteLink` | mutante |
| GET | `/api/organization/organizations` | `listOrganizations` | GET leitura |
| POST | `/api/organization/organizations` | `createOrganization` | mutante |
| GET | `/api/organization/organizations/:organizationId` | `getOrganization` | GET leitura |
| PATCH | `/api/organization/organizations/:organizationId` | `updateOrganization` | mutante |
| GET | `/api/organization/organizations/:organizationId/capabilities/me` | `getMyOrganizationCapabilities` | GET leitura |
| PATCH | `/api/organization/organizations/:organizationId/flags/:flagKey` | `setOrganizationFeatureFlag` | mutante |
| GET | `/api/organization/organizations/:organizationId/invite-links` | `listOrganizationInviteLinks` | GET leitura |
| POST | `/api/organization/organizations/:organizationId/invite-links` | `createOrganizationInviteLink` | mutante |
| DELETE | `/api/organization/organizations/:organizationId/invite-links/:linkId` | `revokeOrganizationInviteLink` | mutante |
| PUT | `/api/organization/organizations/:organizationId/payout-business` | `setOrganizationPayoutBusiness` | mutante |
| POST | `/api/organization/organizations/:organizationId/payout-business/connect` | `connectOrganizationWhopBusiness` | mutante |
| GET | `/api/organization/organizations/:organizationId/payout-businesses` | `getOrganizationPayoutBusinesses` | GET leitura |
| GET | `/api/organization/organizations/:organizationId/permissions/me` | `getMyOrganizationPermissions` | GET leitura |
| PATCH | `/api/organization/organizations/:organizationId/privacy` | `setOrganizationPrivacy` | mutante |
| GET | `/api/organization/organizations/:organizationId/profile` | `getOrganizationProfile` | GET leitura |
| GET | `/api/organization/organizations/:organizationId/profile/discord` | `getOrganizationDiscord` | GET leitura |
| GET | `/api/organization/organizations/:organizationId/profile/discord-connection` | `getOrganizationDiscordConnection` | GET leitura |
| POST | `/api/organization/organizations/:organizationId/profile/discord-connection` | `startOrganizationDiscordConnection` | mutante |
| POST | `/api/organization/organizations/:organizationId/profile/discord/join` | `joinOrganizationDiscord` | mutante |
| PUT | `/api/organization/organizations/:organizationId/profile/handle` | `setOrganizationProfileHandle` | mutante |
| DELETE | `/api/organization/organizations/:organizationId/profile/links/:kind` | `removeOrganizationProfileLink` | mutante |
| PUT | `/api/organization/organizations/:organizationId/profile/links/discord` | `setOrganizationDiscordLink` | mutante |
| PUT | `/api/organization/organizations/:organizationId/profile/links/whop` | `setOrganizationWhopLink` | mutante |
| PATCH | `/api/organization/organizations/:organizationId/verified` | `setOrganizationVerified` | mutante |
| POST | `/api/organization/organizations/:organizationId/whop` | `provisionBrandWhop` | mutante |
| GET | `/api/organization/organizations/:organizationId/withdrawal-destination` | `getOrganizationWithdrawalDestination` | GET leitura |
| GET | `/api/organization/organizations/acting` | `joinOrganizationDiscord` | GET leitura |
| POST | `/api/organization/organizations/lookup` | `lookupOrganizations` | mutante |
| GET | `/api/organization/organizations/profiles/:key` | `getPublicOrganizationProfile` | GET leitura |

#### Factory `_` — serviço `auth` (`/api/auth`) — 32 rotas

| Método | Caminho | Getter | Uso |
|---|---|---|---|
| GET | `/api/auth/authenticate/accounts/link-outcome` | `?` | GET leitura |
| POST | `/api/auth/authenticate/accounts/unlink` | `unlinkAccount` | mutante |
| POST | `/api/auth/authenticate/accounts/whop-unlink` | `unlinkWhop` | mutante |
| POST | `/api/auth/authenticate/browser-handoff` | `mintBrowserHandoff` | mutante |
| POST | `/api/auth/authenticate/browser-handoff/redeem` | `redeemBrowserHandoff` | mutante |
| DELETE | `/api/auth/authenticate/connect-link` | `revokeBrandApiKey` | mutante |
| GET | `/api/auth/authenticate/connect-link` | `denyOauthInteraction` | GET leitura |
| POST | `/api/auth/authenticate/connect-link` | `createBrandApiKey` | mutante |
| GET | `/api/auth/authenticate/connect-link/:token` | `previewConnectLink` | GET leitura |
| POST | `/api/auth/authenticate/connect-link/:token/start` | `startConnectLink` | mutante |
| POST | `/api/auth/authenticate/link-social` | `linkSocial` | mutante |
| POST | `/api/auth/authenticate/payout-change/code` | `sendPayoutChangeCode` | mutante |
| POST | `/api/auth/authenticate/payout-change/sign-in-ref` | `mintBrowserHandoff` | mutante |
| GET | `/api/auth/authenticate/session` | `getOauthInteraction` | GET leitura |
| POST | `/api/auth/authenticate/sign-in` | `signIn` | mutante |
| POST | `/api/auth/authenticate/sign-in/apple` | `signInWithApple` | mutante |
| POST | `/api/auth/authenticate/sign-in/google` | `startGoogleSignIn` | mutante |
| POST | `/api/auth/authenticate/sign-in/nonce` | `getOauthInteraction` | mutante |
| POST | `/api/auth/authenticate/sign-in/one-time-token` | `signInWithOneTimeToken` | mutante |
| POST | `/api/auth/authenticate/sign-in/one-time-token/preview` | `previewOneTimeToken` | mutante |
| POST | `/api/auth/authenticate/sign-out` | `signInWithOneTimeToken` | mutante |
| POST | `/api/auth/authenticate/sign-up` | `signUp` | mutante |
| GET | `/api/auth/authenticate/whop-business/outcome` | `whopBusinessOutcome` | GET leitura |
| POST | `/api/auth/authenticate/whop-business/start` | `startWhopBusinessConnect` | mutante |
| GET | `/api/auth/authorize/impersonation` | `getOauthInteraction` | GET leitura |
| POST | `/api/auth/authorize/impersonation` | `startImpersonation` | mutante |
| POST | `/api/auth/authorize/resolve` | `createOrganizationApiKey` | mutante |
| GET | `/api/auth/brand-accounts/:brandAccountId/api-keys` | `listBrandApiKeys` | GET leitura |
| POST | `/api/auth/brand-accounts/:brandAccountId/api-keys` | `createBrandApiKey` | mutante |
| POST | `/api/auth/brand-accounts/:brandAccountId/api-keys/:keyId/revoke` | `revokeBrandApiKey` | mutante |
| GET | `/api/auth/oauth/grants` | `listBrandApiKeys` | GET leitura |
| POST | `/api/auth/oauth/grants/:grantId/revoke` | `revokeMyAppGrant` | mutante |

#### Factory `b` — serviço `partner` (`/api/partner`) — 49 rotas

| Método | Caminho | Getter | Uso |
|---|---|---|---|
| POST | `/api/partner/admin/adjustments` | `recordAdjustment` | mutante |
| POST | `/api/partner/admin/adjustments/:adjustmentId/approve` | `approveAdjustment` | mutante |
| GET | `/api/partner/admin/applications` | `listApplications` | GET admin |
| GET | `/api/partner/admin/attributions` | `listAttributions` | GET admin |
| POST | `/api/partner/admin/attributions/:attributionId/confirm` | `confirmAttribution` | mutante |
| POST | `/api/partner/admin/attributions/:attributionId/dispute` | `disputeAttribution` | mutante |
| POST | `/api/partner/admin/attributions/:attributionId/end` | `endAttribution` | mutante |
| GET | `/api/partner/admin/campaign-decisions` | `listCampaignDecisions` | GET admin |
| POST | `/api/partner/admin/campaign-decisions/:campaignId` | `decideCampaign` | mutante |
| POST | `/api/partner/admin/codes/reserve` | `reserveCodes` | mutante |
| GET | `/api/partner/admin/credits` | `listCredits` | GET admin |
| GET | `/api/partner/admin/credits/held-totals` | `getHeldTotals` | GET admin |
| POST | `/api/partner/admin/credits/reject` | `rejectCredits` | mutante |
| POST | `/api/partner/admin/credits/release` | `releaseCredits` | mutante |
| POST | `/api/partner/admin/credits/release-preview` | `previewRelease` | mutante |
| POST | `/api/partner/admin/holds/:holdId/release` | `releaseHold` | mutante |
| GET | `/api/partner/admin/introductions` | `listIntroductions` | GET admin |
| POST | `/api/partner/admin/introductions` | `createIntroduction` | mutante |
| PATCH | `/api/partner/admin/introductions/:introductionId` | `updateIntroduction` | mutante |
| POST | `/api/partner/admin/introductions/:introductionId/link` | `linkIntroduction` | mutante |
| POST | `/api/partner/admin/introductions/:introductionId/unlink` | `unlinkIntroduction` | mutante |
| POST | `/api/partner/admin/memberships/:membershipId/approve` | `approveMembership` | mutante |
| POST | `/api/partner/admin/memberships/:membershipId/decline` | `declineMembership` | mutante |
| POST | `/api/partner/admin/memberships/:membershipId/end` | `endMembership` | mutante |
| POST | `/api/partner/admin/memberships/:membershipId/rate` | `changeRate` | mutante |
| GET | `/api/partner/admin/partners` | `listPartners` | GET admin |
| POST | `/api/partner/admin/partners` | `createPartner` | mutante |
| GET | `/api/partner/admin/partners/:partnerId` | `getPartner` | GET admin |
| POST | `/api/partner/admin/partners/:partnerId/holds` | `placeHold` | mutante |
| GET | `/api/partner/admin/reconciliation` | `getPartner` | GET admin |
| GET | `/api/partner/admin/releases` | `listReleases` | GET admin |
| GET | `/api/partner/me` | `getHeldTotals` | GET leitura |
| GET | `/api/partner/me/agencies/:key` | `getAgency` | GET leitura |
| POST | `/api/partner/me/agencies/:key/link` | `createAgencyLink` | mutante |
| POST | `/api/partner/me/claim` | `changeRate` | mutante |
| GET | `/api/partner/me/codes` | `listIntroductions` | GET leitura |
| POST | `/api/partner/me/codes` | `createCode` | mutante |
| PATCH | `/api/partner/me/codes/:codeId` | `setCodeLanding` | mutante |
| GET | `/api/partner/me/creators` | `listMyReferredCreators` | GET leitura |
| GET | `/api/partner/me/creators/:attributionId` | `getMyReferredCreator` | GET leitura |
| GET | `/api/partner/me/credits` | `listMyCredits` | GET leitura |
| GET | `/api/partner/me/introductions` | `listMyIntroductions` | GET leitura |
| POST | `/api/partner/me/introductions` | `introduceBusiness` | mutante |
| GET | `/api/partner/me/introductions/:introductionId` | `getMyIntroduction` | GET leitura |
| PATCH | `/api/partner/me/introductions/:introductionId` | `editMyIntroduction` | mutante |
| POST | `/api/partner/me/memberships/:track/accept-terms` | `acceptTerms` | mutante |
| POST | `/api/partner/me/memberships/:track/apply` | `apply` | mutante |
| GET | `/api/partner/me/releases` | `listMyReleases` | GET leitura |
| GET | `/api/partner/organizations/:organizationId/affiliates` | `listOrganizationAffiliates` | GET leitura |

#### Factory `c` — serviço `application` (`/api/application`) — 4 rotas

| Método | Caminho | Getter | Uso |
|---|---|---|---|
| GET | `/api/application/application-forms` | `listApplicationForms` | GET leitura |
| POST | `/api/application/application-forms` | `createApplicationForm` | mutante |
| DELETE | `/api/application/application-forms/:id` | `deleteApplicationForm` | mutante |
| PUT | `/api/application/application-forms/:id` | `updateApplicationForm` | mutante |

#### Factory `d` — serviço `payments` (`/api/payments`) — 93 rotas

| Método | Caminho | Getter | Uso |
|---|---|---|---|
| POST | `/api/payments/admin/creator-bank-withdrawals/:id/close-last-mile` | `adminCloseCreatorBankLastMile` | mutante |
| POST | `/api/payments/admin/creator-bank-withdrawals/:id/resend-last-mile` | `adminResendCreatorBankLastMile` | mutante |
| GET | `/api/payments/admin/creator-bank-withdrawals/waiting` | `adminListWaitingCreatorBankPayouts` | GET admin |
| GET | `/api/payments/admin/creator-payout-accounts/:userId` | `adminGetCreatorPayoutAccount` | GET admin |
| GET | `/api/payments/admin/creator-payout-accounts/:userId/finance` | `adminReadCreatorFinance` | GET admin |
| POST | `/api/payments/admin/creator-payout-accounts/:userId/replace` | `adminReplaceCreatorPayoutAccount` | mutante |
| POST | `/api/payments/admin/creator-payout-accounts/:userId/reset` | `adminResetCreatorPayoutAccount` | mutante |
| GET | `/api/payments/admin/creator-payout-accounts/:userId/whop` | `adminReadCreatorPayoutAccountAtWhop` | GET admin |
| GET | `/api/payments/admin/creator-payout-accounts/:userId/withdrawals/:id/tracking` | `adminReadCreatorBankWithdrawalTracking` | GET admin |
| POST | `/api/payments/admin/creator-payout-accounts/provision` | `adminProvisionCreatorPayoutAccount` | mutante |
| GET | `/api/payments/admin/disputes` | `listInitiatorDisputes` | GET admin |
| GET | `/api/payments/admin/fraud/disputes` | `listDisputes` | GET admin |
| POST | `/api/payments/admin/fraud/disputes/return-check` | `chargePayLinkDeposit` | mutante |
| GET | `/api/payments/admin/fraud/pre-funding` | `listPrefundingSignals` | GET admin |
| PUT | `/api/payments/admin/fraud/reviews` | `updateFraudReview` | mutante |
| POST | `/api/payments/admin/fraud/reviews/lookup` | `listFraudReviews` | mutante |
| POST | `/api/payments/admin/organization-bank-payouts/:payoutId/cancel` | `cancelOrganizationBankPayout` | mutante |
| POST | `/api/payments/admin/organization-bank-payouts/:payoutId/close` | `closeOrganizationBankPayout` | mutante |
| GET | `/api/payments/admin/organization-bank-payouts/lookup` | `adminLookUpBrandBankPayout` | GET admin |
| GET | `/api/payments/admin/organization-bank-payouts/waiting` | `adminListBrandBankPayoutsWaiting` | GET admin |
| GET | `/api/payments/admin/organization-payout-accounts/:organizationId` | `getAdminOrganizationPayoutAccount` | GET admin |
| POST | `/api/payments/admin/organization-payout-accounts/:organizationId/retire` | `retireOrganizationPayoutAccount` | mutante |
| GET | `/api/payments/admin/refund-requests` | `listAdminRefundRequests` | GET admin |
| POST | `/api/payments/admin/refund-requests/:id/cancel` | `adminCancelRefundRequest` | mutante |
| POST | `/api/payments/admin/refund-requests/:id/review` | `reviewRefundRequest` | mutante |
| POST | `/api/payments/admin/refund-requests/search` | `searchAdminRefundRequests` | mutante |
| GET | `/api/payments/creator-payout-accounts` | `getCreatorPayoutAccount` | GET leitura |
| POST | `/api/payments/creator-payout-accounts/methods` | `addCreatorBankMethod` | mutante |
| DELETE | `/api/payments/creator-payout-accounts/methods/:id` | `removeCreatorBankMethod` | mutante |
| POST | `/api/payments/creator-payout-accounts/methods/:id/default` | `makeDefaultCreatorBankMethod` | mutante |
| POST | `/api/payments/creator-payout-accounts/payout-email` | `setCreatorPayoutEmail` | mutante |
| POST | `/api/payments/creator-payout-accounts/payout-email/code` | `sendCreatorPayoutEmailCode` | mutante |
| POST | `/api/payments/creator-payout-accounts/portal` | `mintCreatorPayoutsPortal` | mutante |
| GET | `/api/payments/creator-payout-accounts/supported-methods` | `listCreatorSupportedBankMethods` | GET leitura |
| GET | `/api/payments/creator-payout-accounts/withdraw-card` | `getCreatorPayoutAccount` | GET leitura |
| POST | `/api/payments/creator-payout-accounts/withdrawals` | `requestCreatorBankWithdrawal` | mutante |
| POST | `/api/payments/creator-payout-accounts/withdrawals/:id/retry-payout` | `retryCreatorBankLastMile` | mutante |
| GET | `/api/payments/creator-payout-accounts/withdrawals/:id/tracking` | `readCreatorBankWithdrawalTracking` | GET leitura |
| POST | `/api/payments/creator-payout-accounts/withdrawals/code` | `sendCreatorPayoutCode` | mutante |
| POST | `/api/payments/creator-payout-accounts/withdrawals/quotes` | `quoteCreatorBankWithdrawal` | mutante |
| GET | `/api/payments/deposits` | `listDeposits` | GET leitura |
| POST | `/api/payments/deposits` | `createDeposit` | mutante |
| GET | `/api/payments/deposits/:id` | `getDeposit` | GET leitura |
| GET | `/api/payments/deposits/:id/clearing` | `getDepositClearing` | GET leitura |
| POST | `/api/payments/deposits/:id/confirm` | `confirmDeposit` | mutante |
| POST | `/api/payments/deposits/:id/events` | `recordFundCheckoutStep` | mutante |
| POST | `/api/payments/deposits/checkout` | `createDepositCheckout` | mutante |
| POST | `/api/payments/deposits/elements` | `createElementsDeposit` | mutante |
| POST | `/api/payments/deposits/group-checkout` | `createGroupDepositCheckout` | mutante |
| POST | `/api/payments/deposits/group-elements` | `createGroupElementsDeposit` | mutante |
| POST | `/api/payments/deposits/quote` | `quoteDeposit` | mutante |
| POST | `/api/payments/deposits/wallet-checkout` | `createWalletCheckout` | mutante |
| GET | `/api/payments/disputes` | `listDisputes` | GET leitura |
| GET | `/api/payments/organization-payout-accounts/:organizationId` | `getOrganizationPayoutState` | GET leitura |
| POST | `/api/payments/organization-payout-accounts/:organizationId` | `setUpOrganizationPayoutAccount` | mutante |
| POST | `/api/payments/organization-payout-accounts/:organizationId/methods` | `addOrganizationBank` | mutante |
| DELETE | `/api/payments/organization-payout-accounts/:organizationId/methods/:methodId` | `removeOrganizationBank` | mutante |
| GET | `/api/payments/organization-payout-accounts/:organizationId/methods/supported` | `listOrganizationSupportedPayoutMethods` | GET leitura |
| POST | `/api/payments/organization-payout-accounts/:organizationId/quote` | `quoteOrganizationBankWithdrawal` | mutante |
| PATCH | `/api/payments/organization-payout-accounts/:organizationId/verification` | `answerOrganizationVerification` | mutante |
| POST | `/api/payments/organization-payout-accounts/:organizationId/verification/session` | `openOrganizationVerificationSession` | mutante |
| POST | `/api/payments/organization-payout-accounts/:organizationId/withdrawals` | `requestOrganizationBankWithdrawal` | mutante |
| POST | `/api/payments/organization-payout-accounts/:organizationId/withdrawals/:withdrawalId/resend` | `resendOrganizationBankWithdrawal` | mutante |
| POST | `/api/payments/organization-payout-accounts/:organizationId/withdrawals/code` | `sendOrganizationWithdrawalCode` | mutante |
| GET | `/api/payments/organization-withdrawals/:organizationId` | `listOrganizationWithdrawals` | GET leitura |
| POST | `/api/payments/organization-withdrawals/:organizationId` | `requestOrganizationWithdrawal` | mutante |
| GET | `/api/payments/organizations/:organizationId/bulk-payouts` | `listBulkPayouts` | GET leitura |
| POST | `/api/payments/organizations/:organizationId/bulk-payouts` | `payBulkPayout` | mutante |
| POST | `/api/payments/organizations/:organizationId/bulk-payouts/preview` | `previewBulkPayout` | mutante |
| GET | `/api/payments/pay/:token` | `resolvePayLink` | GET leitura |
| POST | `/api/payments/pay/:token/deposits` | `createPayLinkDeposit` | mutante |
| GET | `/api/payments/pay/:token/deposits/:depositId` | `getPayLinkDeposit` | GET leitura |
| POST | `/api/payments/pay/:token/deposits/:depositId/charge` | `chargePayLinkDeposit` | mutante |
| GET | `/api/payments/payment-links` | `listPaymentLinks` | GET leitura |
| POST | `/api/payments/payment-links` | `createPaymentLink` | mutante |
| DELETE | `/api/payments/payment-links/:id` | `revokePaymentLink` | mutante |
| POST | `/api/payments/payment-links/:id/resend` | `resendPaymentLink` | mutante |
| GET | `/api/payments/payment-links/settings` | `getPayLinkDeposit` | GET leitura |
| GET | `/api/payments/payment-methods` | `listPaymentMethods` | GET leitura |
| DELETE | `/api/payments/payment-methods/:id` | `removePaymentMethod` | mutante |
| PATCH | `/api/payments/payment-methods/:id/primary` | `setPrimaryPaymentMethod` | mutante |
| GET | `/api/payments/payment-methods/elements-config` | `getElementsSetupConfig` | GET leitura |
| POST | `/api/payments/payment-methods/elements-setup` | `startElementsSetup` | mutante |
| GET | `/api/payments/payment-methods/elements-setup/:setupIntentId` | `getElementsSetup` | GET leitura |
| POST | `/api/payments/payment-methods/setup` | `setupPaymentMethod` | mutante |
| GET | `/api/payments/received-payments` | `listReceivedPayments` | GET leitura |
| POST | `/api/payments/received-payments/totals` | `getReceivedPaymentTotals` | mutante |
| GET | `/api/payments/refund-requests` | `listRefundRequests` | GET leitura |
| POST | `/api/payments/refund-requests` | `createRefundRequest` | mutante |
| POST | `/api/payments/refund-requests/:id/cancel` | `cancelRefundRequest` | mutante |
| POST | `/api/payments/refund-requests/status` | `listRefundStatuses` | mutante |
| GET | `/api/payments/withdrawals` | `listWithdrawals` | GET leitura |
| POST | `/api/payments/withdrawals` | `requestWithdrawal` | mutante |

#### Factory `i` — serviço `platform` (`/api/platform`) — 90 rotas

| Método | Caminho | Getter | Uso |
|---|---|---|---|
| GET | `/api/platform/admin/audit-log` | `listAdminAuditLog` | GET admin |
| POST | `/api/platform/admin/audit-log` | `recordAdminAudit` | mutante |
| GET | `/api/platform/admin/chats` | `listStaffChats` | GET admin |
| GET | `/api/platform/admin/chats/:chatId/messages` | `listStaffChatMessages` | GET admin |
| GET | `/api/platform/admin/deals` | `listAdminDeals` | GET admin |
| POST | `/api/platform/admin/deals` | `createDeal` | mutante |
| GET | `/api/platform/admin/deals/:dealId` | `getAdminDeal` | GET admin |
| POST | `/api/platform/admin/deals/:dealId/close` | `closeDeal` | mutante |
| POST | `/api/platform/admin/deals/:dealId/recipients` | `sendDeal` | mutante |
| GET | `/api/platform/admin/event-hub/deliveries/:id` | `getEventHubDelivery` | GET admin |
| GET | `/api/platform/admin/event-hub/events` | `lookupEventHubEvent` | GET admin |
| GET | `/api/platform/admin/event-hub/subscribers` | `listEventHubDeliveries` | GET admin |
| POST | `/api/platform/admin/event-hub/subscribers` | `createEventHubSubscriber` | mutante |
| DELETE | `/api/platform/admin/event-hub/subscribers/:id` | `deleteEventHubSubscriber` | mutante |
| GET | `/api/platform/admin/event-hub/subscribers/:id` | `getEventHubSubscriber` | GET admin |
| PATCH | `/api/platform/admin/event-hub/subscribers/:id` | `updateEventHubSubscriber` | mutante |
| GET | `/api/platform/admin/event-hub/subscribers/:id/deliveries` | `listEventHubDeliveries` | GET admin |
| POST | `/api/platform/admin/event-hub/subscribers/:id/disable` | `disableEventHubSubscriber` | mutante |
| POST | `/api/platform/admin/event-hub/subscribers/:id/enable` | `enableEventHubSubscriber` | mutante |
| POST | `/api/platform/admin/event-hub/subscribers/:id/replay` | `replayEventHubEvents` | mutante |
| POST | `/api/platform/admin/event-hub/subscribers/:id/rotate-secret` | `rotateEventHubSecret` | mutante |
| POST | `/api/platform/admin/platform-messages` | `sendPlatformMessages` | mutante |
| POST | `/api/platform/admin/support-threads/close` | `closeSupportThreads` | mutante |
| POST | `/api/platform/assets/presign` | `presignAssetUpload` | mutante |
| GET | `/api/platform/blocks` | `listSupportThreads` | GET leitura |
| DELETE | `/api/platform/blocks/:type/:id` | `unblockParty` | mutante |
| PUT | `/api/platform/blocks/:type/:id` | `blockParty` | mutante |
| GET | `/api/platform/channels/:channelId` | `getChannel` | GET leitura |
| POST | `/api/platform/channels/:channelId/attachment-urls` | `signChannelAttachments` | mutante |
| GET | `/api/platform/chats` | `listChats` | GET leitura |
| POST | `/api/platform/chats/:chatId/attachments` | `presignChatAttachment` | mutante |
| GET | `/api/platform/chats/:chatId/messages` | `listChatMessages` | GET leitura |
| POST | `/api/platform/chats/:chatId/messages` | `sendChatMessage` | mutante |
| POST | `/api/platform/chats/:chatId/read` | `markChatRead` | mutante |
| POST | `/api/platform/chats/direct` | `openDirectChat` | mutante |
| GET | `/api/platform/chats/summary` | `getChatSummary` | GET leitura |
| GET | `/api/platform/chats/sync` | `syncChats` | GET leitura |
| GET | `/api/platform/configuration` | `getChatSummary` | GET leitura |
| GET | `/api/platform/deals` | `listDeals` | GET leitura |
| POST | `/api/platform/deals/:dealId/answer` | `answerDeal` | mutante |
| GET | `/api/platform/deals/summary` | `dealsSummary` | GET leitura |
| POST | `/api/platform/delegated/self/feedback` | `createDelegatedFeedback` | mutante |
| GET | `/api/platform/feedback` | `listFeedback` | GET leitura |
| POST | `/api/platform/feedback` | `createFeedback` | mutante |
| PATCH | `/api/platform/feedback/:feedbackId` | `updateFeedbackStatus` | mutante |
| POST | `/api/platform/feedback/api` | `createApiFeedback` | mutante |
| POST | `/api/platform/feedback/content-reports` | `createContentReport` | mutante |
| POST | `/api/platform/feedback/reports` | `createFeedbackReport` | mutante |
| POST | `/api/platform/feedback/transcribe` | `transcribeFeedback` | mutante |
| GET | `/api/platform/intercom/identity` | `getIntercomIdentity` | GET leitura |
| GET | `/api/platform/messages` | `listMessages` | GET leitura |
| POST | `/api/platform/messages` | `createMessage` | mutante |
| PATCH | `/api/platform/messages/:messageId` | `updateMessage` | mutante |
| GET | `/api/platform/platform-messages` | `listPlatformMessages` | GET leitura |
| POST | `/api/platform/platform-messages/read` | `markPlatformMessagesRead` | mutante |
| POST | `/api/platform/referrals/attributions` | `createReferralAttribution` | mutante |
| POST | `/api/platform/referrals/clicks` | `createReferralClick` | mutante |
| POST | `/api/platform/referrals/codes` | `createReferralCode` | mutante |
| GET | `/api/platform/referrals/me` | `getIntercomIdentity` | GET leitura |
| GET | `/api/platform/support-threads` | `listSupportThreads` | GET leitura |
| PUT | `/api/platform/support-threads` | `openSupportThread` | mutante |
| GET | `/api/platform/support-threads/:threadId` | `getSupportThread` | GET leitura |
| POST | `/api/platform/support-threads/:threadId/files` | `stageSupportThreadFile` | mutante |
| GET | `/api/platform/support-threads/:threadId/history` | `getSupportThreadHistory` | GET leitura |
| POST | `/api/platform/support-threads/:threadId/message-checks` | `checkSupportThreadMessage` | mutante |
| GET | `/api/platform/support-threads/:threadId/messages` | `listSupportThreadMessages` | GET leitura |
| POST | `/api/platform/support-threads/:threadId/messages` | `postSupportThreadMessage` | mutante |
| DELETE | `/api/platform/support-threads/:threadId/messages/:messageId` | `deleteSupportThreadMessage` | mutante |
| PATCH | `/api/platform/support-threads/:threadId/messages/:messageId` | `editSupportThreadMessage` | mutante |
| GET | `/api/platform/support-threads/:threadId/messages/:messageId/files/:fileId/url` | `getSupportThreadFileUrl` | GET leitura |
| POST | `/api/platform/support-threads/:threadId/read` | `markSupportThreadRead` | mutante |
| POST | `/api/platform/support-threads/:threadId/spam/delete` | `deleteSupportThreadSpam` | mutante |
| POST | `/api/platform/support-threads/:threadId/spam/inbox` | `moveSupportThreadToInbox` | mutante |
| POST | `/api/platform/support-threads/:threadId/status` | `setSupportThreadStatus` | mutante |
| GET | `/api/platform/support-threads/availability` | `getSupportThreadAvailability` | GET leitura |
| GET | `/api/platform/support-threads/creator-unread` | `getChatSummary` | GET leitura |
| GET | `/api/platform/support-threads/filter-options` | `supportThreadFilterOptions` | GET leitura |
| POST | `/api/platform/support-threads/message-checks` | `checkSupportThreadOpener` | mutante |
| GET | `/api/platform/support-threads/subject` | `findSupportThreadForSubject` | GET leitura |
| GET | `/api/platform/support-threads/tab-counts` | `supportThreadTabCounts` | GET leitura |
| GET | `/api/platform/support-threads/unread-count` | `supportThreadUnreadCount` | GET leitura |
| POST | `/api/platform/uploads/avatar` | `adoptUserAvatar` | mutante |
| POST | `/api/platform/uploads/presign` | `presignUserUpload` | mutante |
| GET | `/api/platform/webhook-endpoints` | `listWebhookEndpoints` | GET leitura |
| POST | `/api/platform/webhook-endpoints` | `createWebhookEndpoint` | mutante |
| DELETE | `/api/platform/webhook-endpoints/:id` | `deleteWebhookEndpoint` | mutante |
| GET | `/api/platform/webhook-endpoints/:id` | `getWebhookEndpoint` | GET leitura |
| PATCH | `/api/platform/webhook-endpoints/:id` | `updateWebhookEndpoint` | mutante |
| POST | `/api/platform/webhook-endpoints/:id/rotate-secret` | `rotateWebhookEndpointSecret` | mutante |
| POST | `/api/platform/webhook-endpoints/:id/test` | `testWebhookEndpoint` | mutante |

#### Factory `o` — serviço `submission` (`/api/submission`) — 145 rotas

| Método | Caminho | Getter | Uso |
|---|---|---|---|
| DELETE | `/api/submission/admin/campaigns/:campaignId/creator-post-caps/:userId` | `clearCreatorPostCap` | mutante |
| GET | `/api/submission/admin/campaigns/:campaignId/creator-post-caps/:userId` | `getCreatorPostCap` | GET admin |
| PUT | `/api/submission/admin/campaigns/:campaignId/creator-post-caps/:userId` | `setCreatorPostCap` | mutante |
| GET | `/api/submission/admin/campaigns/:campaignId/share-group` | `getCampaignShareGroup` | GET admin |
| PUT | `/api/submission/admin/campaigns/:campaignId/share-group` | `setCampaignShareGroup` | mutante |
| GET | `/api/submission/admin/creator-clip-limits` | `getClipPickerAvailability` | GET admin |
| PUT | `/api/submission/admin/creator-clip-limits` | `setCreatorClipLimits` | mutante |
| POST | `/api/submission/admin/creator-clip-limits/preview` | `previewCreatorClipLimits` | mutante |
| GET | `/api/submission/admin/fraud/payout-signals` | `listMyPayoutTerms` | GET admin |
| GET | `/api/submission/admin/platform-reads` | `getOrganizationSubmissionAudience` | GET admin |
| GET | `/api/submission/admin/pools/:campaignId` | `getAdminPoolState` | GET admin |
| POST | `/api/submission/admin/social-media-accounts/bot-scores` | `listAccountBotScores` | mutante |
| POST | `/api/submission/admin/social-media-accounts/clip-history` | `getAccountClipHistory` | mutante |
| GET | `/api/submission/appeals` | `listAppeals` | GET leitura |
| POST | `/api/submission/appeals` | `fileAppeal` | mutante |
| GET | `/api/submission/appeals/:id` | `getAppeal` | GET leitura |
| GET | `/api/submission/appeals/:id/ban-reversal` | `getBanReversal` | GET leitura |
| POST | `/api/submission/appeals/:id/ban-reversal` | `retryBanReversal` | mutante |
| GET | `/api/submission/appeals/:id/ban-reversal/preview` | `getBanReversalPreview` | GET leitura |
| POST | `/api/submission/appeals/:id/decision` | `decideAppeal` | mutante |
| GET | `/api/submission/appeals/:id/evidence/:fileId/url` | `getAppealEvidenceUrl` | GET leitura |
| GET | `/api/submission/appeals/:id/messages` | `listAppealMessages` | GET leitura |
| POST | `/api/submission/appeals/:id/messages` | `postAppealMessage` | mutante |
| POST | `/api/submission/appeals/:id/seen` | `markAppealSeen` | mutante |
| POST | `/api/submission/appeals/:id/seen-through` | `markAppealSeenThrough` | mutante |
| GET | `/api/submission/appeals/availability` | `getAppealAvailability` | GET leitura |
| GET | `/api/submission/appeals/cases` | `listAppealCases` | GET leitura |
| GET | `/api/submission/appeals/clip-states` | `getClipAppealStates` | GET leitura |
| GET | `/api/submission/appeals/eligibility` | `getAppealEligibility` | GET leitura |
| GET | `/api/submission/appeals/standing` | `getAppealStanding` | GET leitura |
| GET | `/api/submission/botting-responses` | `listBottingResponses` | GET leitura |
| PATCH | `/api/submission/botting-responses/:id` | `setBottingResponseStatus` | mutante |
| GET | `/api/submission/campaigns/:campaignId/backfill-as-actor` | `previewCampaignBackfillAsActor` | GET leitura |
| POST | `/api/submission/campaigns/:campaignId/backfill-as-actor` | `backfillCampaignAsActor` | mutante |
| GET | `/api/submission/campaigns/:campaignId/creator-overrides` | `listCampaignCreatorOverrides` | GET leitura |
| DELETE | `/api/submission/campaigns/:campaignId/creator-overrides/:userId` | `clearCampaignCreatorOverride` | mutante |
| GET | `/api/submission/campaigns/:campaignId/creator-overrides/:userId` | `getCampaignCreatorOverride` | GET leitura |
| PUT | `/api/submission/campaigns/:campaignId/creator-overrides/:userId` | `setCampaignCreatorOverride` | mutante |
| POST | `/api/submission/campaigns/:campaignId/creator-overrides/:userId/earlier-clips` | `applyCreatorRateToEarlierClips` | mutante |
| POST | `/api/submission/campaigns/:campaignId/creator-overrides/:userId/earlier-clips/preview` | `previewCreatorEarlierClips` | mutante |
| GET | `/api/submission/campaigns/:campaignId/group-overrides` | `listCampaignGroupOverrides` | GET leitura |
| DELETE | `/api/submission/campaigns/:campaignId/group-overrides/:group` | `clearCampaignGroupOverride` | mutante |
| PUT | `/api/submission/campaigns/:campaignId/group-overrides/:group` | `setCampaignGroupOverride` | mutante |
| GET | `/api/submission/campaigns/:campaignId/my-payout-terms` | `getMyPayoutTerms` | GET leitura |
| GET | `/api/submission/campaigns/:campaignId/organization-creator-terms` | `listCreatorTermsAsActor` | GET leitura |
| DELETE | `/api/submission/campaigns/:campaignId/organization-creator-terms/:userId` | `removeCreatorTermsAsActor` | mutante |
| GET | `/api/submission/campaigns/:campaignId/organization-creator-terms/:userId` | `getCreatorTermsAsActor` | GET leitura |
| PUT | `/api/submission/campaigns/:campaignId/organization-creator-terms/:userId` | `setCreatorTermsAsActor` | mutante |
| GET | `/api/submission/campaigns/:campaignId/refund-rejections` | `listRefundRejections` | GET leitura |
| GET | `/api/submission/campaigns/group-overrides-status` | `getFlag` | GET leitura |
| POST | `/api/submission/campaigns/my-creator-fees` | `listMyCreatorFees` | mutante |
| GET | `/api/submission/campaigns/my-custom-rates` | `listMyCreatorFees` | GET leitura |
| POST | `/api/submission/campaigns/my-payout-terms` | `listMyPayoutTerms` | mutante |
| GET | `/api/submission/check-results` | `listCheckResults` | GET leitura |
| POST | `/api/submission/check-results/:id/adjudicate` | `adjudicateCheckResult` | mutante |
| GET | `/api/submission/check-results/stats` | `getCampaignShareGroup` | GET leitura |
| GET | `/api/submission/delegated/self/payouts` | `listDelegatedPayouts` | GET leitura |
| GET | `/api/submission/delegated/self/submissions` | `listDelegatedSubmissions` | GET leitura |
| POST | `/api/submission/delegated/self/submissions` | `createDelegatedSubmission` | mutante |
| GET | `/api/submission/delegated/self/submissions/:id` | `getDelegatedSubmission` | GET leitura |
| GET | `/api/submission/flags` | `listFlags` | GET leitura |
| GET | `/api/submission/flags/:id` | `getFlag` | GET leitura |
| POST | `/api/submission/flags/:id/manage` | `manageFlag` | mutante |
| GET | `/api/submission/judge-feedback` | `listJudgeFeedback` | GET leitura |
| GET | `/api/submission/judge-feedback/summary` | `getInsightsEngagement` | GET leitura |
| GET | `/api/submission/payouts` | `listCheckResults` | GET leitura |
| GET | `/api/submission/payouts/campaign-finance-summary` | `summarizeCampaignFinance` | GET leitura |
| GET | `/api/submission/payouts/campaign-resume-preview` | `summarizeCampaignResume` | GET leitura |
| GET | `/api/submission/payouts/campaign-summary` | `summarizeCampaignPayouts` | GET leitura |
| GET | `/api/submission/payouts/creator-history` | `getMyPayoutHistory` | GET leitura |
| POST | `/api/submission/payouts/creator-page` | `listCheckResults` | mutante |
| GET | `/api/submission/payouts/received-summary` | `summarizeReceivedPayouts` | GET leitura |
| POST | `/api/submission/pools/:campaignId/end` | `endPool` | mutante |
| GET | `/api/submission/pools/:campaignId/end-preview` | `getPoolEndPreview` | GET leitura |
| GET | `/api/submission/pools/:campaignId/me` | `getMyPoolStanding` | GET leitura |
| GET | `/api/submission/pools/:campaignId/standings` | `getPoolStandings` | GET leitura |
| GET | `/api/submission/retainer-contracts` | `ckResults` | GET leitura |
| POST | `/api/submission/retainer-contracts/:contractId/end` | `endRetainerContract` | mutante |
| PUT | `/api/submission/retainer-contracts/:contractId/terms` | `setRetainerContractTerms` | mutante |
| POST | `/api/submission/retainer-contracts/creator-page` | `?` | mutante |
| GET | `/api/submission/submission-drafts` | `listSubmissionDrafts` | GET leitura |
| POST | `/api/submission/submission-drafts` | `createSubmissionDraft` | mutante |
| GET | `/api/submission/submission-drafts/:id` | `getSubmissionDraft` | GET leitura |
| PATCH | `/api/submission/submission-drafts/:id` | `patchSubmissionDraft` | mutante |
| POST | `/api/submission/submission-drafts/:id/review` | `reviewSubmissionDraft` | mutante |
| GET | `/api/submission/submission-drafts/campaign-summary` | `listCampaignDraftSummaries` | GET leitura |
| GET | `/api/submission/submission-drafts/counts` | `getSubmissionDraftCounts` | GET leitura |
| GET | `/api/submission/submission-drafts/creator-activity` | `PickerAvailability` | GET leitura |
| GET | `/api/submission/submission-drafts/creator-tasks` | `listSubmissionDraftTasks` | GET leitura |
| GET | `/api/submission/submission-drafts/creator-tiles` | `listSubmissionDraftTiles` | GET leitura |
| POST | `/api/submission/submission-drafts/presign` | `presignSubmissionDraft` | mutante |
| POST | `/api/submission/submission-drafts/presign/slides` | `presignSubmissionDraftSlides` | mutante |
| GET | `/api/submission/submissions` | `listCreatorRoster` | GET leitura |
| POST | `/api/submission/submissions` | `createSubmission` | mutante |
| DELETE | `/api/submission/submissions/:id` | `deleteSubmission` | mutante |
| GET | `/api/submission/submissions/:id` | `getSubmission` | GET leitura |
| POST | `/api/submission/submissions/:id/appeal` | `appealSubmission` | mutante |
| POST | `/api/submission/submissions/:id/approve` | `approveSubmissionAsActor` | mutante |
| GET | `/api/submission/submissions/:id/audience` | `getOrganizationSubmissionAudience` | GET leitura |
| POST | `/api/submission/submissions/:id/botting/overturn` | `overturnBottingReject` | mutante |
| POST | `/api/submission/submissions/:id/botting/review-request-checks` | `checkBottingReviewNote` | mutante |
| POST | `/api/submission/submissions/:id/botting/review-requests` | `requestBottingReview` | mutante |
| DELETE | `/api/submission/submissions/:id/judge-feedback/:checkKey` | `deleteJudgeFeedback` | mutante |
| PUT | `/api/submission/submissions/:id/judge-feedback/:checkKey` | `saveJudgeFeedback` | mutante |
| DELETE | `/api/submission/submissions/:id/own` | `deleteOwnSubmission` | mutante |
| DELETE | `/api/submission/submissions/:id/payout-override` | `clearSubmissionPayoutOverride` | mutante |
| GET | `/api/submission/submissions/:id/payout-override` | `getSubmissionPayoutOverride` | GET leitura |
| PUT | `/api/submission/submissions/:id/payout-override` | `setSubmissionPayoutOverride` | mutante |
| GET | `/api/submission/submissions/:id/platform-analytics` | `getSubmissionPlatformAnalytics` | GET leitura |
| POST | `/api/submission/submissions/:id/reject` | `rejectSubmissionAsActor` | mutante |
| POST | `/api/submission/submissions/:id/rejection-reason-checks` | `checkRejectionReason` | mutante |
| POST | `/api/submission/submissions/:id/review` | `reviewSubmission` | mutante |
| POST | `/api/submission/submissions/:id/unblock` | `unblockSubmission` | mutante |
| POST | `/api/submission/submissions/:id/views` | `setSubmissionViews` | mutante |
| GET | `/api/submission/submissions/auto-track` | `getAutoTrackStatus` | GET leitura |
| GET | `/api/submission/submissions/auto-track/history` | `listAutoTrackHistory` | GET leitura |
| GET | `/api/submission/submissions/budget-returns/clips` | `listBudgetReturnClips` | GET leitura |
| GET | `/api/submission/submissions/campaign-audience` | `getCampaignAudience` | GET leitura |
| GET | `/api/submission/submissions/campaign-sentiment` | `getCampaignSentiment` | GET leitura |
| GET | `/api/submission/submissions/campaign-summary` | `listCampaignSubmissionSummaries` | GET leitura |
| GET | `/api/submission/submissions/candidate-videos` | `listCandidateVideos` | GET leitura |
| GET | `/api/submission/submissions/candidate-videos/availability` | `getClipPickerAvailability` | GET leitura |
| GET | `/api/submission/submissions/counts` | `countSubmissions` | GET leitura |
| POST | `/api/submission/submissions/create-as-actor` | `createSubmissionAsActor` | mutante |
| GET | `/api/submission/submissions/created-series` | `countSubmissionsCreated` | GET leitura |
| POST | `/api/submission/submissions/creator-page` | `listCreatorRoster` | mutante |
| POST | `/api/submission/submissions/creator-roster` | `listCreatorRoster` | mutante |
| POST | `/api/submission/submissions/creator-summary` | `listCampaignCreatorSummaries` | mutante |
| POST | `/api/submission/submissions/exports` | `createSubmissionExport` | mutante |
| GET | `/api/submission/submissions/exports/:id` | `getSubmissionExport` | GET leitura |
| GET | `/api/submission/submissions/insights-audience` | `getInsightsAudience` | GET leitura |
| GET | `/api/submission/submissions/insights-engagement` | `getInsightsEngagement` | GET leitura |
| GET | `/api/submission/submissions/insights-videos` | `listInsightsVideos` | GET leitura |
| GET | `/api/submission/submissions/intake` | `listCampaignIntake` | GET leitura |
| GET | `/api/submission/submissions/judge-suggestions` | `listJudgeSuggestions` | GET leitura |
| POST | `/api/submission/submissions/manual-submit` | `manualSubmit` | mutante |
| POST | `/api/submission/submissions/manual-submit/post-cap` | `checkManualSubmitPostCap` | mutante |
| POST | `/api/submission/submissions/moderation` | `listSubmissionModeration` | mutante |
| POST | `/api/submission/submissions/payout-counts` | `countPayoutSubmissions` | mutante |
| POST | `/api/submission/submissions/payout-page` | `listPayoutSubmissions` | mutante |
| POST | `/api/submission/submissions/refill` | `refillCampaign` | mutante |
| GET | `/api/submission/submissions/refill-plan` | `getRefillPlan` | GET leitura |
| POST | `/api/submission/submissions/report-metadata` | `getReportMetadata` | mutante |
| GET | `/api/submission/submissions/review-exposure` | `listReviewExposure` | GET leitura |
| POST | `/api/submission/submissions/timelines` | `listSubmissionTimelines` | mutante |

#### Factory `q` — serviço `analytics` (`/api/analytics`) — 45 rotas

| Método | Caminho | Getter | Uso |
|---|---|---|---|
| POST | `/api/analytics/api-usage/requests` | `listApiRequests` | mutante |
| POST | `/api/analytics/api-usage/summary` | `getApiUsageSummary` | mutante |
| GET | `/api/analytics/audit/events` | `listAuditEvents` | GET leitura |
| GET | `/api/analytics/audit/events/:id` | `getAuditEvent` | GET leitura |
| GET | `/api/analytics/audit/health` | `getAuditHealth` | GET leitura |
| POST | `/api/analytics/erasure/telemetry` | `eraseTelemetry` | mutante |
| GET | `/api/analytics/experiments/app-signup-funnel` | `getAppSignupFunnel` | GET leitura |
| GET | `/api/analytics/experiments/onboarding-funnel` | `getOnboardingFunnel` | GET leitura |
| GET | `/api/analytics/experiments/overview` | `getExperimentOverview` | GET leitura |
| GET | `/api/analytics/experiments/readout` | `getExperimentReadout` | GET leitura |
| POST | `/api/analytics/stats/brand-creator-counts` | `getBrandCreatorCounts` | mutante |
| POST | `/api/analytics/stats/brand-creator-groups` | `getBrandCreatorGroups` | mutante |
| POST | `/api/analytics/stats/brand-history` | `getBrandHistory` | mutante |
| POST | `/api/analytics/stats/brand-posting-accounts` | `getBrandPostingAccounts` | mutante |
| POST | `/api/analytics/stats/brand-report-totals` | `getBrandReportTotals` | mutante |
| POST | `/api/analytics/stats/brand-rows` | `getBrandRows` | mutante |
| POST | `/api/analytics/stats/brand-stats` | `getBrandStats` | mutante |
| POST | `/api/analytics/stats/brand-top-creators` | `getBrandTopCreators` | mutante |
| POST | `/api/analytics/stats/brand-windows` | `getBrandWindows` | mutante |
| GET | `/api/analytics/stats/campaigns/:campaignId` | `getCampaignStats` | GET leitura |
| POST | `/api/analytics/stats/clip-totals` | `getClipTotals` | mutante |
| POST | `/api/analytics/stats/creator-submissions` | `getCreatorSubmissionMetricsBatch` | mutante |
| GET | `/api/analytics/stats/creators/:creatorId` | `getCreatorStats` | GET leitura |
| GET | `/api/analytics/stats/creators/:creatorId/chart` | `getCreatorChart` | GET leitura |
| GET | `/api/analytics/stats/creators/:creatorId/credits` | `getCreatorCredits` | GET leitura |
| GET | `/api/analytics/stats/creators/:creatorId/submissions` | `getCreatorSubmissionMetrics` | GET leitura |
| GET | `/api/analytics/stats/discover/brain` | `getDiscoverBrain` | GET leitura |
| GET | `/api/analytics/stats/discover/brain/ranges` | `getDiscoverBrainRanges` | GET leitura |
| GET | `/api/analytics/stats/discover/campaign-marts` | `getDiscoverCampaignMarts` | GET leitura |
| GET | `/api/analytics/stats/discover/creator-behavior` | `getCreatorDiscoverBehavior` | GET leitura |
| GET | `/api/analytics/stats/discover/creator-submissions` | `getCreatorDiscoverSubmissions` | GET leitura |
| POST | `/api/analytics/stats/discover/earners-board` | `getDiscoverEarnersBoard` | mutante |
| GET | `/api/analytics/stats/discover/health/overview` | `getDiscoverHealthOverview` | GET leitura |
| GET | `/api/analytics/stats/discover/ranker/active` | `getActiveDiscoverRanker` | GET leitura |
| GET | `/api/analytics/stats/discover/ranker/models` | `listDiscoverRankerModels` | GET leitura |
| POST | `/api/analytics/stats/discover/ranker/promote` | `promoteDiscoverRanker` | mutante |
| POST | `/api/analytics/stats/discover/served-campaigns` | `getDiscoverServedCampaigns` | mutante |
| POST | `/api/analytics/stats/money` | `getAnalyticsMoney` | mutante |
| GET | `/api/analytics/stats/organizations/:organizationId` | `getOrganizationStats` | GET leitura |
| GET | `/api/analytics/stats/paid-views` | `getAnalyticsPaidViews` | GET leitura |
| GET | `/api/analytics/stats/posting-times` | `getAnalyticsPostingTimes` | GET leitura |
| GET | `/api/analytics/stats/report-payments` | `getAnalyticsReportPayments` | GET leitura |
| GET | `/api/analytics/stats/submissions/:submissionId` | `getSubmissionStats` | GET leitura |
| GET | `/api/analytics/stats/submissions/:submissionId/series` | `getSubmissionSeries` | GET leitura |
| GET | `/api/analytics/stats/summary` | `getAnalyticsSummary` | GET leitura |

#### Factory `r` — serviço `user` (`/api/user`) — 48 rotas

| Método | Caminho | Getter | Uso |
|---|---|---|---|
| GET | `/api/user/account-deletion` | `getAccountDeletionState` | GET leitura |
| POST | `/api/user/account-deletion/cancel` | `batchUsers` | mutante |
| POST | `/api/user/account-deletion/confirm` | `confirmAccountDeletion` | mutante |
| POST | `/api/user/account-deletion/request` | `requestAccountDeletion` | mutante |
| POST | `/api/user/account-deletion/signed-out/confirm` | `confirmAccountDeletionWithoutSession` | mutante |
| POST | `/api/user/account-deletion/signed-out/request` | `requestAccountDeletionWithoutSession` | mutante |
| GET | `/api/user/admin/account-deletions` | `getUser` | GET admin |
| GET | `/api/user/admin/account-deletions/:id` | `getAccountDeletionRequest` | GET admin |
| POST | `/api/user/admin/account-deletions/:id/stop` | `stopAccountDeletionRequest` | mutante |
| POST | `/api/user/admin/ban` | `banUser` | mutante |
| GET | `/api/user/admin/direct-booking-applications` | `adminListDirectBookingApplications` | GET admin |
| GET | `/api/user/admin/direct-booking-applications/:id` | `adminGetDirectBookingApplication` | GET admin |
| POST | `/api/user/admin/direct-booking-applications/:id/decide` | `adminDecideDirectBookingApplication` | mutante |
| POST | `/api/user/admin/direct-booking-applications/:id/start-review` | `adminStartDirectBookingReview` | mutante |
| GET | `/api/user/admin/social-media-accounts/:id/history` | `getSocialAccountHistory` | GET admin |
| GET | `/api/user/admin/social-media-accounts/handoffs` | `listAccountHandoffs` | GET admin |
| POST | `/api/user/admin/unban` | `unbanUser` | mutante |
| GET | `/api/user/admin/users` | `listAdminUsers` | GET admin |
| PUT | `/api/user/admin/users/:id/exclusive-creator` | `setExclusiveCreator` | mutante |
| PUT | `/api/user/admin/users/:id/handle` | `setUserHandle` | mutante |
| GET | `/api/user/admin/users/:userId/social-accounts` | `listUserSocialAccountsForAdmin` | GET admin |
| GET | `/api/user/direct-booking-applications/me` | `?` | GET leitura |
| PUT | `/api/user/direct-booking-applications/me` | `submitDirectBookingApplication` | mutante |
| POST | `/api/user/direct-booking-applications/me/withdraw` | `vouchSocialAccount` | mutante |
| POST | `/api/user/email-preferences/by-token` | `setEmailPreferenceByToken` | mutante |
| GET | `/api/user/email-preferences/me` | `?` | GET leitura |
| PATCH | `/api/user/email-preferences/me` | `updateMyEmailPreferences` | mutante |
| DELETE | `/api/user/social-media-accounts` | `deleteSocialMediaAccounts` | mutante |
| GET | `/api/user/social-media-accounts` | `listSocialMediaAccounts` | GET leitura |
| DELETE | `/api/user/social-media-accounts/pending/:id` | `cancelSocialMediaVerification` | mutante |
| POST | `/api/user/social-media-accounts/prepare` | `generateSocialMediaAccountVerificationCode` | mutante |
| POST | `/api/user/social-media-accounts/verify` | `verifySocialMediaAccounts` | mutante |
| GET | `/api/user/social-media-accounts/vouched` | `listVouchedSocialAccounts` | GET leitura |
| POST | `/api/user/social-media-accounts/vouched` | `vouchSocialAccount` | mutante |
| GET | `/api/user/social-media-accounts/vouched-creators` | `listVouchedCreators` | GET leitura |
| POST | `/api/user/social-media-accounts/vouched-creators` | `vouchCreator` | mutante |
| DELETE | `/api/user/social-media-accounts/vouched-creators/:userId` | `removeVouchedCreator` | mutante |
| DELETE | `/api/user/social-media-accounts/vouched/:id` | `removeVouchedSocialAccount` | mutante |
| GET | `/api/user/social-media-accounts/vouchers` | `listMyVouchers` | GET leitura |
| DELETE | `/api/user/social-media-accounts/vouchers/:organizationId` | `removeMyVoucher` | mutante |
| GET | `/api/user/ui/user/summary` | `?` | GET leitura |
| GET | `/api/user/users` | `listUsers` | GET leitura |
| GET | `/api/user/users/:id` | `getUser` | GET leitura |
| PATCH | `/api/user/users/:id` | `updateUser` | mutante |
| POST | `/api/user/users/batch-users` | `batchUsers` | mutante |
| GET | `/api/user/users/impersonation-candidates` | `listImpersonationCandidates` | GET leitura |
| GET | `/api/user/users/me` | `getAccountDeletionState` | GET leitura |
| POST | `/api/user/users/platform-bans` | `getPlatformBans` | mutante |

## Apêndice B — requisições fora das factories (literais, página/RSC, terceiros)

Varredura de 93 chunks (80 do HTML anônimo + 13 extras vistos na sessão logada, todos 200): fora do cliente RPC restam só estes literais.

| Requisição | Origem/uso |
|---|---|
| `GET /c/api/identity/<id>` (`fetch`, cache no-store) | identidade/ sessão no borda (chunk 3821kdmuk4yf_) |
| `POST /c/api/discover-pages/claim` (`fetch`) | claim de página do discover (chunk 2ukei0nlw4b9d_) |
| `/api/${a}` (template) | builder das bases das factories (`e._(serviço)`) — é o que monta `/api/campaign`, `/api/submission` etc. |
| `/api/geo` | geo do SDK (gt-i18n) |
| `/api/share/report/` | share/report |
| `/api/product_tours/?token=`, `/api/surveys/?token=`, `/api/web_experiments/?token=`, `/api/early_access_features/?token=` | paths do SDK PostHog (contra o host de ingest proxied em `/c/ingest`) |

**Página / RSC (Next, basePath `/c/`):**
- `GET /c/campaigns/<id>` — documento HTML + flight embutido (fonte do `topClips` público; versão logada inclui dehydrated queries extras).
- `GET /c/campaigns/<id>?_rsc=…` (+ header `RSC:1`) — flight puro (`text/x-component`, 83KB sem auth), sem `topClips` extras nem rejeitados.
- Prefetches RSC da navegação principal: `/c/home`, `/c/discover`, `/c/campaigns`, `/c/analytics`, `/c/drafts`, `/c/submissions`, `/c/settings`, `/c/finance`, `/c/earnings`, `/c/support` (todos com `?_rsc=`).
- Assets: `/c/_next/static/chunks/*.js`, `*.css`, `/c/_next/static/media/*` (fontes), imagens via `crusercontent.com/cdn-cgi/image/…`.

**Handlers Next / tempo-real observados em rede:**
- `GET /c/api/app-version` → `{"version":"2.1.543"}`; `POST /api/beacon` → 200 (beacon genérico).
- `GET /api/platform/chats/events` — **SSE** (`text/event-stream`); URL montada em runtime (sem literal nos chunks varridos).

**Terceiros (observados nas capturas de rede):**
- Google: `googletagmanager.com/gtm.js` (GTM-TPZG265Q), `gtag/js`, `google-analytics.com/g/collect` (GA4 G-JBCN43Y2HQ).
- PostHog (proxy próprio): `/c/ingest/e/`, `/c/ingest/static/{exception-autocapture,dead-clicks-autocapture,surveys}.js`, `/c/ingest/array/<key>/config.js`.
- Sentry: tunnel `/c/monitoring?o=<org>&p=<project>&r=us`; release `067a26e32a88` nos headers `baggage`/`sentry-trace`.
- Intercom: `widget.intercom.io/widget/hxlovrdw`, `api-iam.intercom.io/messenger/web/{metrics,ping}`, `js.intercomcdn.com/*`.
- Ahrefs: `analytics.ahrefs.com/analytics.js` + `POST /api/event`.
- CDN de imagens: `crusercontent.com/cdn-cgi/image/width=…,quality=75,format=auto,onerror=redirect/<path>` (thumbnails de campanhas, avatares, logos).

**Cobertura/limitações:** Apêndice A (factories, 798) + este Apêndice B (literais/página/terceiros) = todas as requisições
encontráveis nos chunks públicos atuais e nas capturas de rede da sessão. **Cobertura (atualizada pelos Apêndices C/D):** páginas autenticadas de navegação varridas (164 chunks) e modais interativos exercitados — payout em `/c/finance` e envio de clipe na campanha, cancelados sem submeter; chunks lazy adicionais, se houve, já entraram no delta do Apêndice D. Resíduo: fluxos atrás de estados específicos (confirmações de approve/payout, papéis admin/brand) não exercitados.

## Apêndice C — delta das páginas autenticadas (chunks só-logado + cadeias `T(b)`)

Varridos em 2026-12-18 os chunks carregados por 7 páginas autenticadas no Edge (`/c/submissions`, `/c/analytics`, `/c/finance`, `/c/settings`, `/c/earnings`, `/c/drafts`, `/c/support`): 164 chunks únicos, 163 baixados com sucesso. Delta = rotas/literais **não** presentes nos Apêndices A/B (comparação por sufixo de caminho). Cadeias `T(b)` da factory auth (`/api/auth`, params via objeto de parâmetros, sem placeholder no caminho) entram aqui.

- Rotas factory-style novas (regex `b.<cadeia>.$método` fora do chunk principal): **0**
- Cadeias proxy `T(b)` novas (sufixo fora do Apêndice A): **14**
  - DELETE `…/approval-request` — `withdrawOauthAppApproval` via `T(b)` no chunk `3mybsj2-je75l.js` (factory auth → base `/api/auth` quando aplicável)
  - DELETE `…/testers/:userId` — `removeOauthAppTester` via `T(b)` no chunk `3mybsj2-je75l.js` (factory auth → base `/api/auth` quando aplicável)
  - GET `…/oauth-apps` — `listOauthApps` via `S(b)` no chunk `3mybsj2-je75l.js` (factory auth → base `/api/auth` quando aplicável)
  - GET `…/service-accounts` — `listOrganizationServiceAccounts` via `S(b)` no chunk `3mybsj2-je75l.js` (factory auth → base `/api/auth` quando aplicável)
  - POST `…/api-keys` — `createOrganizationApiKey` via `S(b)` no chunk `3mybsj2-je75l.js` (factory auth → base `/api/auth` quando aplicável)
  - POST `…/api-keys/step-up` — `startOrganizationApiKeyStepUp` via `S(b)` no chunk `3mybsj2-je75l.js` (factory auth → base `/api/auth` quando aplicável)
  - POST `…/approval-request` — `requestOauthAppApproval` via `T(b)` no chunk `3mybsj2-je75l.js` (factory auth → base `/api/auth` quando aplicável)
  - POST `…/approve` — `approveOauthInteraction` via `R(b)` no chunk `3mybsj2-je75l.js` (factory auth → base `/api/auth` quando aplicável)
  - POST `…/deny` — `denyOauthInteraction` via `R(b)` no chunk `3mybsj2-je75l.js` (factory auth → base `/api/auth` quando aplicável)
  - POST `…/oauth-apps` — `createOauthApp` via `S(b)` no chunk `3mybsj2-je75l.js` (factory auth → base `/api/auth` quando aplicável)
  - POST `…/service-accounts/:serviceAccountId/keys/:keyId/revoke` — `revokeOrganizationApiKey` via `S(b)` no chunk `3mybsj2-je75l.js` (factory auth → base `/api/auth` quando aplicável)
  - POST `…/testers` — `addOauthAppTester` via `T(b)` no chunk `3mybsj2-je75l.js` (factory auth → base `/api/auth` quando aplicável)
  - PUT `…/branding` — `setOauthAppBranding` via `T(b)` no chunk `3mybsj2-je75l.js` (factory auth → base `/api/auth` quando aplicável)
  - PUT `…/callbacks` — `setOauthAppCallbacks` via `T(b)` no chunk `3mybsj2-je75l.js` (factory auth → base `/api/auth` quando aplicável)
- Literais `/api/` ou `fetch()` novos: **1**
  - `/c/api/identity/${a}`

## Apêndice D — delta dos fluxos interativos (modais payout/envio) + chunk faltante do Apêndice C

Varrido em 2026-12-18 na sessão autenticada do Edge, cancelando sem submeter nada:
- Modal **“Enviar clipe”** (página da campanha, botão aberto e fechado com Escape): 4 chunks lazy novos —
  `1ntoy9otm7l9q.js`, `3px4b12nt_4p8.js`, `3-ak1nhzu4f64.js`, `2786me7srxe1z.js`.
- Modal **“Adicionar banco”** (`/c/finance`, aberto e fechado com Escape): **0 chunks novos** além do conjunto da página.
- Chunk faltante do Apêndice C identificado: **`1jp70sm-3ll28.js`** (omitido na transcrição da lista de 164; os outros 163 retornam 200) — rebaixado e incluído nesta varredura.

- Chunks varridos nesta rodada: **5/5** (`1ntoy9otm7l9q.js, 3px4b12nt_4p8.js, 3-ak1nhzu4f64.js, 2786me7srxe1z.js, 1jp70sm-3ll28.js`).
- Rotas factory-style novas: **0**
- Cadeias proxy novas: **0**
- Literais `/api/` ou `fetch()` novos: **0**

### Apêndice E — passos profundos dos modais (sem submeter/save)

Exercitado em 2026-12-18 na sessão do usuário, cancelando com Escape — nenhum formulário preenchido, nenhum botão final clicado:

| Fluxo | Passo exercitado | Chunks novos | Observação |
|---|---|---|---|
| Enviar clipe | Abertura do modal (passo único: campo "Link do clipe" + checkbox de requisitos + Enviar desabilitado) | os 4 já catalogados no Apêndice D | — |
| Enviar clipe | Lista "43 posts não podem ser enviados" aberta: seções Contas (motivos: YouTube "não está carregando agora. Cole o link", Facebook/X "não faz parte desta campanha") e Clipes recentes (41 itens, ex. "Já enviado aqui") | **0** | Botões "Colar link" por conta visíveis; não clicados a fundo |
| Enviar clipe | Checkbox "Li os requisitos…" localizado no snapshot (pronto p/ habilitar o Enviar) | **0** (clique não confirmado na passada) | Botão **Enviar não clicado** em nenhuma passada |
| Payout | "Adicionar banco" → seletor de método (PIX/PayPal/Bank Wire/USDC/USDT/Bitcoin/…) → USDC → rede **Arbitrum** → formulário "USDC on Arbitrum" (textbox de endereço + "Salvar conta") | **0** em todos os passos | Endereço **não preenchido**, "Salvar conta" **não clicado**; nenhuma aba externa abriu |

**Delta de rotas/literais: 0** — nenhum arquivo JS novo além do universo já varrido (Apêndices A–D); o código desses
passos já estava nos chunks das páginas `/c/campaigns/<id>` e `/c/finance`.

**Resíduo atualizado:** restam apenas os passos que exigem formulário válido/dados reais — validação ao digitar o link,
submit de clipe, salvar método de payout (ambos os botões finais **não clicados**) — e fluxos de papéis admin/brand.
Esses só com scope da bounty confirmado + contas/org de teste próprias.

## Pendências

- **Campanha privada sem auth**: não verificável com os assets atuais — discover (2 rotações observadas) só lista campanhas
  `private:false`, e o `organizations/public-profile` do snapshot só tem `profile+stats` (sem lista de campanhas).
  Precisa de um id de campanha `private:true` (org de marca do próprio usuário ou asset do programa).
- **Contato/scope oficial da bounty**: pendente do usuário (ver acima) — não submeter antes de confirmar.
- POSTs mutáveis (`*AsActor`, fee setters, payout-override, exports): só com scope confirmado + duas contas/org de teste próprias.
- `judge-feedback/summary`: rota não localizada em nenhuma base sondada (submission/campaign/platform → 404).
- `platform-analytics`: 404 com o id da submissão — shape do id esperado não confirmado.
- Booleanos redigidos pelo browse (`noExplicit`, `verified`, `showInSearch/showOnDiscover`, `canSubmit`, `joined`): confirmar no snapshot quando conveniente.
- Atualizar este mapa a cada campanha nova: bases são estáveis; só `<id>`/org mudam.
