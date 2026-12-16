# PRD — Scraper de campanhas desacoplado (`app/scraper/`) + bootstrap automático de campanha

**Arquivo:** `docs/prds/scraper-campanhas/prd.md`
**Status:** aprovado — revisão 1 + rev. 2 aprovadas pelo usuário em 2026-12-14 (F0/F1: esqueleto implementado, 12/12 testes verificados pelo controlador, aguardando review formal + commit por fase; demais fases pelo `plano-implementacao.md`)
**Data:** 2026-12-14
**Documentos irmãos:** `plano-implementacao.md`, `gates.md`, `elicitacao-log.md`
**Relação com PRDs anteriores:**
- **Respeita** `workflow-desacoplado/prd.md`: estágios só conversam por JSON versionado; caminhos de saída só em `settings/*.yaml`; nenhuma flag muda diretório; `bruto/` e `content/` somente leitura por esta factory (o download é stage próprio, §7.6).
- **Respeita** `campaign-context/prd.md`: `documentos/` derivados são gerados por comando explícito com cabeçalho `Gerado: ... <produtor>`; este PRD não toca `documentos/moments.md` (dono é o swarm) e não resolve o conflito RF8 de lá (Q10 dele continua aberta lá).
- **Reusa** `post-json/prd.md`: hashtags obrigatórias entram no fluxo existente (`CampaignPolicy.hashtags_base` → validação do `post.json`), não viram campo paralelo.
- **Reusa** `asset-library-catalog/prd.md`: a capa/identidade da campanha mora na pasta da campanha (viaja com ela), não na biblioteca global; assets baixados como B-roll continuam no catálogo por sha1.
- **Continua** `icm-economia-tokens-prd.md` e `unified-reformulation-prd.md`: a Trilha B (§7.8) desacopla `app/ARCHITECTURE.md` para o ICM por estágio e conserta o roteamento `AGENTS.md` → ICM, que hoje não é seguido na prática (§1.2, P7–P9).
- **Não contradiz** o swarm: `fontes.yaml` continua sendo o contrato de episódios; o scraper só o mescla (RF7).
- **Reusa** `campaign-tracking-prd.md` (`tracking/1`): envios e métricas por clipe já têm schema (`PlatformPost` em `app/factories/campaign/models.py:29-39`); o scraper produz snapshots de métricas e **não** edita `documentos/tracking.md` por conta própria (§7.10).

Legenda: **[V]** verificado no repositório (arquivo:linha ou comando) · **[H]** hipótese a confirmar.

### Mudanças da revisão 1 (2026-12-14)

| Origem | Decisão | Onde entrou |
|---|---|---|
| Usuário, nesta conversa | Código em **`app/scraper/`** (top-level, não factory) e tudo desacoplado em camadas | §6 (alternativa A), §7.2, D1 |
| Usuário, nesta conversa | Primeira campanha real: **The Inside Deal × Ryan Serhant** (`0c325871-…`), já existente em `Videos/Cortes/podcast/inside-deal/ryan-serhant/` | §1.1 (evidência), F0 (fixture golden) |
| Usuário, nesta conversa | **Foto da campanha na pasta** (ícone do Windows) para localizar fácil no Explorer | RF9, §7.7 |
| Usuário, nesta conversa | Integrar **quais canais serão postados** (Postiz) | RF8, §7.5 |
| Usuário, nesta conversa | Automatizar até o **download do vídeo-fonte**, hashtags e links de Drive | RF5–RF7, §7.6 |
| Usuário, nesta conversa | Começar a **desacoplar `ARCHITECTURE.md` no ICM** e consertar o uso do `AGENTS.md` roteador | Trilha B §7.8, F7 do plano |
| Usuário, nesta conversa | **Login guardado no Bitwarden** (self-hosted, extensão + API) puxável pelo agente; **acompanhar métricas e upload**, começando por print e/ou extração do JS | RF13–RF16, §7.9–§7.10, F8–F9 do plano |

### Mudanças da revisão 2 (2026-12-14) — prateleira multi-campanhas

| Origem | Decisão | Onde entrou |
|---|---|---|
| Usuário, brainstorm nesta conversa | **Prateleira em `data/campaigns/<external_id>/`** (raiz nova no `settings/paths.yaml`), 1 pasta por campanha scrapada, fora de `Cortes/` | RF17–RF18, §7.12, D10 |
| Usuário, brainstorm nesta conversa | **Tick horário descobre + atualiza** (escolha explícita do modo mais pesado, sobre a recomendação de descobrir 1×/dia) | RF19, §7.12, D11, R12 |
| Usuário, brainstorm nesta conversa | **Filtro antes da pasta**: card passa por critérios configuráveis antes de ganhar pasta+detalhe+brief | RF20, §7.12 |
| Usuário, brainstorm nesta conversa | **Aprovar = mover** a pasta da prateleira pra `Cortes/<tipo>/<influenciador>/<campanha>/` como campanha real | RF22, §7.12.4 |
| Usuário, brainstorm nesta conversa | **Rejeitar/encerrar = apagar a pasta** (escolha explícita, contra a recomendação de preservar); rastro mínimo no log `descartadas.jsonl` pra dedupe/ressurreição | RF22, §7.12.5, D12 |
| Usuário, brainstorm (builder-check Q12) | **Sessão do tick: Edge/browse agora, standalone depois** — v1 pressupõe Edge aberto/pareado/logado; adaptador standalone (perfil dedicado) é fase futura atrás da mesma porta | §7.12.2, D13 |

---

## 1. Problema

Bootstrap de campanha nova é manual e invisível: alguém abre o Content Rewards, lê a página e o brief, e transcreve à mão `REGRAS.md`, `fontes.yaml`, `campanha.json` e baixa o episódio. Cada transcrição é um ponto de erro que **reprova pagamento** (hashtag faltando, episódio errado, canal errado).

### 1.1 Estado atual

| Onde mora hoje | O que é | Evidência |
|---|---|---|
| Página da campanha no Content Rewards | Payout, orçamento, materiais, briefing com hashtags | [V] `0c325871-…` visitada logado via browse/Edge em 2026-12-14: TikTok/IG/YT até $1,25/1K (mín $2,50, máx $400/clipe), Tier 1 CA/US/AU/UK, orçamento $3.352/$5.000, briefing "Caption must include #TheInsideDeal, #SamSchneider", Google Doc do brief + 3 imagens de marca |
| `documentos/REGRAS.md` da campanha | Brief resumido à mão + regras do projeto | [V] `Videos/Cortes/podcast/inside-deal/ryan-serhant/documentos/REGRAS.md` (8 seções, "Fonte: brief da campanha (Google Doc)") |
| `documentos/fontes.yaml` | Episódios declarados à mão | [V] mesmo caminho, `fontes.yaml`: `ep1 → raw.mp4`, YouTube `5nNJtvwZYPo` (51:14) — escrito no comentário, à mão |
| `.clippia/campanha.json` (`CampaignPolicy`) | Hashtags, falantes, checklist, `episodio_url` | [V] `app/core/policy.py:83-114` (`FilePolicy.load`); arquivo da campanha com `hashtags_base: [TheInsideDeal, SamSchneider]`, `episodio_url` |
| `bruto/raw.mp4` | Episódio baixado à mão | [V] pasta da campanha; `settings/paths.yaml:17` (`bruto` = vídeos-fonte) |
| Canais de postagem (Postiz) | `postiz.group`/`postiz.platforms` em `campanha.json`; **ausente** na campanha-teste → fallback | [V] `app/factories/campaign/postsend.py:133-182` (`_customer_id` cai pro nome do influenciador; `_canais` com vazio = todas as conectadas) |
| Documentação de arquitetura | `app/ARCHITECTURE.md` monolito (~89 KB) + índice manual | [V] `docs/planejamento/00_contexto/architecture.indice.md:1-4`; roteador `docs/planejamento/AGENTS.md` |

### 1.2 Defeitos

| # | Defeito | Evidência |
|---|---|---|
| P1 | Bootstrap 100% manual: página + Google Doc → 4 arquivos transcritos à mão | [V] §1.1; `REGRAS.md:3` ("resumido aqui") |
| P2 | Fatos voláteis (orçamento, status "quase cheia") só existem olhando o site; nada é snapshotted | [V] página em 2026-12-14: $3.352/$5.000 |
| P3 | Hashtag obrigatória vive em 3 lugares manuais (briefing da página, `REGRAS.md`, `campanha.json`) — divergência reprova o clipe | [V] `postsend.py:121-122` valida `hashtags_base` na caption; `policy.py:103` |
| P4 | Download do episódio-fonte não é ligado à campanha: link de Drive/YouTube por e-mail/brief, download e renomeio manuais | [V] `fontes.yaml` comentário; `00_contexto/CONTEXT.md:6` cita o download como input manual |
| P5 | Canais de postagem implícitos: sem `postiz.platforms`, posta em **todas** as plataformas conectadas do grupo (fallback silencioso) | [V] `postsend.py:169-170` |
| P6 | Sem foto da campanha na pasta: localizar campanha no Explorer é por nome digitado | [V] pasta da campanha sem capa (`identidade/` só tem watermarks) |
| P7 | ICM subutilizado: o roteador `docs/planejamento/AGENTS.md` não tem linha para "descobrir campanha nova / scrapar / baixar fonte" — a tarefa cai no `ARCHITECTURE.md` direto | [V] tabela "Por Tarefa" do roteador (sem essa linha) |
| P8 | ICM com fatos vencidos: caminho de campanha sem o segmento `<tipo>`; tamanho do `ARCHITECTURE.md` divergente entre docs | [V] `00_contexto/CONTEXT.md:12` (`Cortes\<influenciador>\<campanha>`) vs `settings/paths.yaml:6-7` + raiz `Cortes/<tipo>/<influenciador>/<campanha>/`; `AGENTS.md` do planejamento diz 82 KB, o índice diz 89,3 KB |
| P9 | `AGENTS.md` raiz aponta seções do monolito ("Receitas de podcast", "Regras de receita") em vez dos estágios do ICM | [V] `AGENTS.md` §3; as seções vivem em `app/ARCHITECTURE.md:567-594` |
| P10 | Credenciais (login Content Rewards/Google) não têm onde o agente buscar: hoje é login manual na aba ou handoff | [V] página `/login`: código de 6 dígitos por e-mail ou "Continue with Google"; `bw` CLI 2026.10.1 presente na máquina, `BW_SESSION` não definida |
| P11 | Métricas/envios por clipe são manuais e sem histórico: o `tracking/1` guarda **um** valor de views por post, sem série temporal nem evidência | [V] `app/factories/campaign/models.py:29-39` (`PlatformPost.views/earnings` escalares); `REGRAS.md:39` exige print de analytics do IG no envio |
| P12 | Sem prateleira multi-campanhas: descobrir/comparar/decidir é 1 campanha por vez, na mão, e fato volátil (orçamento) já mudou entre 2 coletas da mesma campanha no mesmo dia | [V] busca `podcast` achou 32 campanhas coletadas à mão em 2026-12-14; orçamento Ryan Serhant $3.354,89 → $3.362,30 entre coletas |

## 2. Objetivos

| ID | Objetivo | Medida (detalhe em `gates.md`) |
|---|---|---|
| O1 | Bootstrap de campanha a partir da URL: snapshot bruto → `documentos/campanha.md` + merges em `campanha.json`/`fontes.yaml` sem transcrição manual | Campanha-teste (Ryan Serhant) re-bootstrapada do zero na fixture: 0 campos obrigatórios vazios, diff contra o manual só em campos marcados `manual` |
| O2 | Replay offline: re-parsear qualquer coleta sem revisitar o site | Mesmo snapshot → `atual.json` byte-idêntico em 2 runs (parser determinístico) |
| O3 | Hashtags/episódio/canais com uma única fonte escrita pelo sistema | `hashtags_base` e `episodio_url` iguais ao snapshot; `postiz.platforms` explícito (nunca fallback silencioso na campanha nova) |
| O4 | Download do vídeo-fonte automático e idempotente (YouTube/Drive), sem tocar no que já existe | `raw.mp4` presente → 0 bytes escritos; ausente → arquivo + sha1 registrados no run |
| O5 | Pasta da campanha localizável no Windows pela foto | `identidade/capa.*` + `folder.ico`/`desktop.ini` gerados; ícone visível no Explorer (verificação manual fotografada) |
| O6 | Começar o desacoplamento ICM: mapa seção→estágio, 1ª fatia movida, roteador corrigido | `mapa-arquitetura.md` cobrindo 100% das seções do índice; `indice_check.py` e `links.py --graph` exit 0 |
| O7 | Login via Bitwarden self-hosted sem segredo em código, snapshot ou log | Item buscado por id, senha só em memória do processo; busca nos artefatos gerados = 0 ocorrências do segredo (gate com segredo fake) |
| O8 | Acompanhar upload/envios e métricas por clipe (views no tempo, MVR, engajamento) | Cada envio com `posted_at`/`link_submitted_at`, série de views em jsonl e print de analytics arquivado quando houver |
| O9 | Prateleira multi-campanhas em `data/campaigns/<external_id>/` (fora de `Cortes/`), 1 pasta por campanha, com índice comparável gerado | `index.yaml` derivado bate com as pastas candidatas; decisão do usuário em `decisao.yaml` por pasta |
| O10 | Tick horário autônomo (descobre + atualiza candidatas), sem baixar vídeo e sem decisão automática de entrar/não entrar | Run horário serial com cadeado registra descobertas/filtros/atualizações; 0 mp4 baixado no tick |
| O11 | Promoção por **mover** (aprovada vira campanha real em `Cortes/`) e expurgo de rejeitada/encerrada (apaga pasta + tombstone), ambos com diário | Move reversível por journal; expurgo só com validação de caminho + dry-run (G11) |

## 3. Não-objetivos (YAGNI explícito)

- **Participar da campanha pelo robô** (clicar "Participar da campanha", aceitar termos): fora. Materiais bloqueados pré-join viram `locked`, nunca contornados.
- **Postar automaticamente**: canais são *sugeridos/registrados*; o envio continua no `post-send` existente, com o usuário no comando.
- **Outras plataformas v1** (Whop etc.): só Content Rewards; as outras entram como `sources/` novas reusando o resto (prova do desacoplamento, não escopo).
- **LLM decidindo regra de campanha**: parsing determinístico. Classificação por IA, se um dia entrar, é rascunho com pré-voo e OK — mesmo padrão do swarm.
- **Guardar senha própria**: o segredo mora no Bitwarden do usuário; o scraper só pede emprestado por sessão (§7.9). Nada de `.env` novo com senha, nada em snapshot/log/`runs`.
- **OCR de print como verdade**: print é evidência; número que vale sai da extração (CR/plataforma) ou é confirmado pelo usuário (§7.10).
- **APIs oficiais das plataformas** (YouTube Data, IG Graph): fora da v1; a porta fica aberta, o custo não.
- **Tick baixar vídeo ou virar campanha sozinho**: o tick só descobre/filtra/atualiza a prateleira; download continua opt-in pós-promoção (D6/RF12) e entrar numa campanha é decisão do usuário no `decisao.yaml`.
- **Daemon residente próprio**: a cadência horária é do Agendador de Tarefas do Windows chamando `clippia scraper tick` (comando finito e idempotente); nenhum processo nosso fica acordado entre runs.
- **Reescrever `ARCHITECTURE.md` inteiro** nesta rodada: Trilha B move fatia a fatia (§7.8); o resto continua válido como ponteiro.

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Usuário | Campanha nova pronta (regras, fonte baixada, canais, capa) a partir do link | Ver `bruto/` sobrescrito; ver `REGRAS.md` curado apagado sem aviso |
| IA/agentes | Ler `atual.json` sem revisitar site; saber hashtags/canais/episódios sem garimpar brief | Gastar tokens relendo página; inventar regra que não está no snapshot |
| Swarm/render (consumidores) | `fontes.yaml` e `campanha.json` no formato de hoje | Quebrar contrato (`fontes/1`, `CampaignPolicy`) |

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito |
|---|---|
| RF1 | **Snapshot vault**: toda coleta grava snapshot imutável em `<campanha>/.clippia/scraper/snapshots/<ts>_<external_id>.json` (innerText, links, imagens, título, locale, `captured_at`, status HTTP) + diário `runs/<run-id>.json`; escrita atômica (`.tmp` + rename) |
| RF2 | **Coleta CR via porta**: `BrowserProvider` (navigate/innerText/links/wait_for) — implementação v1 = browse (Edge logado); o collector não conhece browse nem Playwright |
| RF3 | **Parser versionado e tolerante**: snapshot → modelo canônico `campaign/1` (§7.3) com `warnings[]` explícitos (grupo/match, locale pt-BR, campo bloqueado) em vez de falha silenciosa; números crus guardados junto do normalizado |
| RF4 | **Fontes externas de material**: adaptador Google Doc (export `txt/docx` → texto no vault, [H] endpoint a confirmar na F4) e páginas de regras citadas ("Read the rules…: <url>") como texto cru no vault |
| RF5 | **Episódios-fonte**: do texto do brief + descrição, extrair refs de episódio (YouTube id/URL, arquivo/pasta Drive) — função pura e testável offline (`parse/episodes`) |
| RF6 | **Hashtags obrigatórias**: do briefing da página (e do brief, com precedência página > brief) → merge em `.clippia/campanha.json:hashtags_base` (união, nunca remove hashtag existente sem diff no relatório) |
| RF7 | **Mescla em `fontes.yaml`**: por id de vídeo/arquivo; episódio novo entra, existente intacto; schema `clippia/fontes/1` preservado byte-compatível |
| RF8 | **Canais de postagem**: plataformas pagas do snapshot ∩ integrações Postiz do grupo (leitura via porta, nunca postar) → `canais_sugeridos` no relatório; confirmação grava `postiz:{group,platforms}` em `campanha.json` — chave manual: scraper **não sobrescreve** `postiz` existente, só sugere |
| RF9 | **Arte do Windows**: capa oficial em `identidade/capa.*` (download do thumbnail `crusercontent` em alta), `folder.ico` (256px) + `desktop.ini` na raiz da campanha — writer separado, desligável por config |
| RF10 | **Projeções humanas derivadas**: `documentos/campanha.md` (resumo da coleta) e `documentos/REGRAS.md` (template do brief + bloco de regras do projeto) com cabeçalho `Gerado: ... scraper`; arquivo sem esse cabeçalho **não é sobrescrito** — gera `REGRAS.scraper.md` + aviso (lição do `moments.md`) |
| RF11 | **Histórico**: cada coleta anexa linha em `.clippia/scraper/historico.jsonl` (budget gasto/total, status, participantes, `captured_at`) — série temporal do orçamento |
| RF12 | **CLI fina**: `clippia scraper <url|id> [--campaign X] [--download] [--dry-run]` — dry-run não escreve nada fora do vault de teste; `--download` é o opt-in explícito para escrever em `bruto/` |
| RF13 | **Credenciais via Bitwarden (self-hosted)**: porta `CredentialProvider` com implementação `bw` CLI (`bw get item <id>`, `bw get totp <id>`) usando a sessão já desbloqueada pelo usuário (`BW_SESSION` só no ambiente do processo); vault travado = handoff, nunca senha digitada no chat/log. Itens por serviço (Content Rewards, Google da conta-SSO); ids dos itens em config, **valores nunca** |
| RF14 | **Envios (upload) rastreados**: por clipe × plataforma, registro de envio em `.clippia/scraper/envios.jsonl` (`posted_at`, `link_submitted_at`, url do post, canal/integração Postiz, status CR: pending/approved/rejected) — alimenta o `tracking/1` existente, não o substitui |
| RF15 | **Métricas por coleta**: stage `metrics sync` que lê a página **Envios** do CR (`/c/submissions`) via `BrowserProvider` (extração do DOM/JS da página logada) e, quando exposto, o JSON embutido do gráfico da campanha; cada coleta anexa em `.clippia/scraper/metricas/<clip>.jsonl` (views, likes/comments quando houver, `captured_at`, `origin: cr-dom|cr-chart`) e calcula MVR (limite da campanha, ex.: 2.000 views) e engajamento (likes+comentários÷views; regra de rejeição do brief tem piso [V] `REGRAS.md:31`) |
| RF16 | **Print de métricas como evidência**: `clippia scraper metrics --clip C## --print <png>` copia o print para `cortes/C##/metricas/<ts>.png` (exigência de envio do IG, [V] `REGRAS.md:39`) e registra a coleta com `origin: print`, valores confirmados pelo usuário; print nunca é parseado por OCR como verdade na v1 |
| RF17 | **Raiz da prateleira só em config**: `roots.prateleira: "data/campaigns"` em `settings/paths.yaml` (relativo = raiz do repo; absoluto se configurado) + `settings/scraper.yaml` (`clippia/scraper-config/1`) com buscas, filtros e limites do tick; `data/campaigns/` entra no `.gitignore` (dado local regenerável, nunca versionado com snapshot pessoal) |
| RF18 | **Pasta por campanha na prateleira**: `data/campaigns/<external_id>/` com `campanha.yaml` canônico (`campaign/1`), `snapshots/`, `historico.jsonl`, `capa.*`, `brief.txt` (quando houver) e `decisao.yaml` do usuário (`status`, `destino`, `decided_at`, `reason`) — o automático **nunca sobrescreve** `decisao.yaml` |
| RF19 | **Tick horário** `clippia scraper tick`: descobre por buscas configuráveis, atualiza candidatas conhecidas e regenera o índice; serial com cadeado anti-sobreposição, tetos por run separados (descoberta vs. refresh); fases locais (expurgo de rejeitada, índice) rodam mesmo sem sessão de browser, que indisponível pula só a coleta e nunca marca pasta como morta |
| RF20 | **Filtro antes da pasta**: card avaliado pelos critérios configuráveis (`cpm_max_min_cents`, `budget_remaining_min_cents`, `budget_progress_max_bps`, `status_in`); sem pasta quem não passa, com motivo no log da rodada; campo ausente no card = 1 fetch de detalhe (dentro do teto) pra decidir, nunca chute |
| RF21 | **Índice comparável derivado**: `data/campaigns/index.yaml` (cabeçalho `Gerado: ... scraper`, nunca editado à mão) com 1 linha por pasta viva: título, agência, categoria, CPM máx (¢), orçamento restante (¢), progresso (bps), participantes, status, decisão, `captured_at`/`last_ok_at`; regra de ordenação fixa e testada |
| RF22 | **Ciclo de vida**: aprovar = **mover** a pasta pra `Cortes/<tipo>/<influenciador>/<campanha>/` via comando de promoção com dry-run + `--confirm <sha1>` + diário/rollback (transformação do §7.12.4); rejeitar (decisão do usuário) ou encerrar (status/orçamento-zero observados em fetch OK) = **apagar a pasta** + linha em `data/campaigns/descartadas.jsonl` (tombstone pra dedupe); automação nunca apaga fora da raiz da prateleira nem pasta aprovada/movida |
| RF23 | **Ressurreição por novo orçamento**: id presente no tombstone só volta a ganhar pasta se o orçamento total observado superar o do tombstone (novo funding) — nasce marcada `resurrected: true`; caso contrário a descoberta registra `skip_tombstone` e não recria nada |

### 5.2 Não funcionais

- Camadas: `app/scraper/` é biblioteca top-level (decisão do usuário, D1) com ports próprias; **nenhum import** de `factories/*` — consome só `core` (paths/settings/policy por leitura) e seus próprios módulos. `test_arquitetura` precisa conhecer a exceção explicitamente (F0).
- Determinismo: mesmo snapshot + mesma versão do parser → `atual.json` byte-idêntico.
- Sem caminho de saída em flag: raiz resolvida por `settings/paths.yaml` + `Campaign.find` (port `CampaignLocator`).
- `bruto/`/`content/`: escrita somente no stage de download (RF12 `--download`), nunca sobrescreve arquivo existente; fase que move dados do usuário segue o protocolo do template (dry-run, `--confirm <sha1>`, diário, rollback) quando aplicável.
- Coleta educada: 1 aba, esperas por condição ("Orçamento"), pausa entre páginas; bot-check/2FA → handoff para o usuário, nunca retry em loop.

## 6. Alternativas e escolha

| Critério (peso) | A: `app/scraper/` Python com ports (escolhida) | B: serviço Node/TS separado | C: comandos dentro de `factories/campaign` | D: só agente browse, sem código |
|---|---|---|---|---|
| Desacoplamento (5) | ports + estágios independentes; fonte nova = 1 módulo | desacoplado, mas fora do repo/processo | acopla no `Campaign` e na factory existente | nenhum: depende do agente vivo |
| Encaixe no repo (5) | `core`/`settings`/testes existentes | segunda toolchain (só `website/` é JS) | alto | — |
| Replay/teste offline (4) | snapshot vault + parser puro | sim, se desenhar igual | sim | não |
| Esforço v1 (3) | médio | alto | baixo | zero (e frágil) |

**Escolhida: A.** B só volta se a F4 provar que o payload da página (RSC/DOM) exige JS — spike descartável, decisão com evidência. C foi recusada pelo usuário ("desacopladíssimo") e porque downloads/canais têm donos próprios (`download`, `postsend`) que o scraper deve consumir por porta, não morar dentro.

## 7. Solução escolhida

### 7.1 Fluxo (estágios independentes)

```text
URL/ID ─▶ [collect] ─▶ snapshot vault ─▶ [parse CR] ─▶ campaign/1 (atual.json)
                                                        │
              ┌──────────────────┬──────────────────────┼───────────────────┐
        [briefs] gdoc/regras   [episodes]           [channels]        [art]
              └────────┬───────┴──┬───────────────────┴───┬────────────┘
                       ▼          ▼                       ▼
                 [download]   [writers]            [writers]      [writers]
                 (opt-in)     campanha.json          postiz       capa.ico
                              fontes.yaml            (sugerido)   desktop.ini
                              REGRAS.md / campanha.md
```

Cada estágio lê do vault/modelo e escreve seu artefato; qualquer um roda sozinho (inclusive offline, do snapshot).

### 7.2 Layout do código

```text
app/scraper/
├── ports.py            # BrowserProvider · Fetcher · PostizReader · CampaignLocator · SnapshotStore
├── models.py           # contrato campaign/1 (dataclasses) + warnings
├── sources/
│   ├── contentrewards.py   # ÚNICO módulo que conhece URL/DOM/filtros do CR
│   ├── submissions.py      # página Envios do CR → envios/métricas (RF14/RF15) [H layout na F9]
│   └── gdoc.py             # Google Doc → texto cru (export); [H] variante por endpoint
├── credentials.py          # CredentialProvider: BitwardenCli (bw) + fallback handoff (RF13, §7.9)
├── parse/
│   ├── _números.py         # "$1,25", "$10,1K", faixas e "até" (pt-BR/en) — puro
│   └── episodes.py         # texto → refs de episódio (YouTube/Drive) — puro
├── download/
│   ├── youtube.py          # adaptador yt-dlp (reusa a porta do download-episode)
│   └── drive.py            # arquivo/pasta Drive → bruto/ ou identidade/
├── writers/
│   ├── campanha_json.py    # merge em .clippia/campanha.json (hashtags_base; postiz só sugerido)
│   ├── fontes.py           # merge em documentos/fontes.yaml
│   ├── regras_md.py        # projeção REGRAS.md/campanha.md (template + guarda anti-sobrescrita)
│   └── windows_folder.py   # capa.* + folder.ico + desktop.ini
├── vault.py            # snapshots imutáveis + historico.jsonl + runs (atômico)
└── pipeline.py         # compõe estágios; CLI fina em app/cli (registro no F3)
```

### 7.3 Contrato `campaign/1` (exemplo real, Ryan Serhant, 2026-12-14)

```json
{
  "schema": "clippia/scraper/campaign/1",
  "source": "contentrewards",
  "external_id": "0c325871-d6b5-48e5-a19b-1f8f75a4839c",
  "url": "https://contentrewards.com/c/campaigns/0c325871-d6b5-48e5-a19b-1f8f75a4839c",
  "title": "Theinsidedeal X Ryan Serhant Clipping",
  "agency": {"name": "ClipUp Official", "slug": "clipup-official", "campaigns_launched": 19},
  "status": "aceitando", "category": "Business Podcast", "participants": 120,
  "launched_text": "Lançada há 1 semana",
  "payout": [
    {"platform": "tiktok", "cpm_usd": 1.25, "cpm_mode": "ate", "min_clip_usd": 2.50, "max_clip_usd": 400.00,
     "by_country": [{"tier": "Tier 1", "countries": ["CA", "US", "AU", "UK"], "cpm_usd": 1.25}, {"tier": "outros", "cpm_usd": 0}]}
  ],
  "budget": {"spent_usd": 3352, "total_usd": 5000, "remaining_usd": 1648},
  "briefing": {"description": "Get paid clipping…", "caption_hashtags": ["TheInsideDeal", "SamSchneider"]},
  "materials": [
    {"type": "gdoc", "title": "Google Doc", "url": "https://docs.google.com/document/d/1jxwAkUt…/edit"},
    {"type": "image", "title": "YouTube-The-Inside-Deal", "url": "https://crusercontent.com/…/refs/assets/…webp"}
  ],
  "cover": {"url": "https://crusercontent.com/…/campaigns/thumbnails/21fee8c8-….webp", "path": "identidade/capa.webp"},
  "episodes": [{"kind": "youtube", "video_id": "5nNJtvwZYPo", "title": "How Ryan Serhant Converts…", "duration_text": "51:14", "file": "raw.mp4", "origin": "gdoc"}],
  "channels": {"paid_platforms": ["tiktok", "instagram", "youtube"],
               "suggested": [{"platform": "tiktok", "integration_id": "…", "origin": "postiz:groups"}],
               "confirmed": null},
  "locked": {"materials": 0, "rules": 0},
  "warnings": [],
  "raw_ref": ".clippia/scraper/snapshots/2026-12-14T…_0c325871.json",
  "captured_at": "2026-12-14T12:00:00-03:00", "locale": "pt-BR", "parser_version": 1
}
```

Campos que a página não entrega (episódio) vêm do brief (RF4/RF5) com `origin` declarado — nunca inferência silenciosa.

### 7.4 Onde cada artefato mora

```text
<Campanha>/                                  # resolvida por settings/paths.yaml + Campaign.find
├── desktop.ini · folder.ico                 # RF9 (writer desligável)
├── documentos/
│   ├── campanha.md                          # derivado (cabeçalho Gerado: … scraper)
│   ├── REGRAS.md  (ou REGRAS.scraper.md)    # RF10, com guarda anti-sobrescrita
│   └── fontes.yaml                          # mesclado (RF7)
├── identidade/capa.webp                     # RF9
├── .clippia/
│   ├── campanha.json                        # mesclado: hashtags_base (RF6); postiz só com confirmação (RF8)
│   └── scraper/
│       ├── atual.json                       # campaign/1 mais recente (máquina)
│       ├── historico.jsonl                  # RF11
│       ├── snapshots/<ts>_<id>.json         # RF1 (imutável)
│       └── runs/<run-id>.json
└── bruto/raw.mp4                            # só RF12 --download; existente = intocado
```

### 7.5 Canais de postagem

O snapshot lista as plataformas **pagas**; um `PostizReader` (leitura, via CLI Postiz existente) lista grupos/integrações; o estágio produz `channels.suggested` = interseção com handle/grupo resolvido no mesmo espírito de `postsend._canais` [V] (`postsend.py:155-182`) — sem duplicar a resolução: futuro refactor pode extrair a resolução para `core` e os dois consomem. Confirmação do usuário grava `postiz:{group,platforms}`; sem confirmação, o relatório mostra o que aconteceria (incluindo o fallback atual de "todas conectadas", P5).

### 7.6 Download do vídeo-fonte

Estágio próprio, opt-in (`--download`): para cada `episodes[]`, roteia por `kind` — YouTube (yt-dlp pela porta do `download-episode`, [V] `00_contexto/CONTEXT.md:6`) ou Drive (arquivo/pasta). Regras: arquivo-alvo existe → pula e registra sha1; nunca sobrescreve; falha de um episódio não derruba os outros; tudo no `runs/<id>.json`. Fase que escreve em `Cortes\` segue o protocolo de dados do usuário do template deste repo.

### 7.7 Arte do Windows

Writer isolado: baixa a capa em alta para `identidade/capa.webp`; gera `folder.ico` (múltiplos tamanhos até 256px) a partir dela; escreve `desktop.ini` (`[.ShellClassInfo] IconResource=folder.ico`) com atributos hidden+system na raiz da campanha. Se o Explorer não aplicar (cache de ícones), o fallback é a capa em `identidade/` — o writer não insiste nem mexe em mais nada.

### 7.9 Credenciais — Bitwarden self-hosted

```text
usuário desbloqueia o vault (extensão ou `bw unlock`, sessão no ambiente)
        │
CredentialProvider.get(item_id) ──▶ bw get item/totp ──▶ campo em memória do processo
        │                                                    │
        └─ travado/sem sessão ─▶ handoff (usuário loga na aba)   └─▶ login via BrowserProvider
```

- `bw` CLI 2026.10.1 já está na máquina [V]; servidor self-hosted é config do próprio `bw` na máquina do usuário — o scraper não conhece URL de servidor nem senha-mestra.
- O login do CR é código por e-mail ou Google ([V] `/login`): o item do Bitwarden útil é o da **conta Google** do SSO (e o item CR, se um dia houver senha). TOTP, quando houver, sai de `bw get totp` direto no campo — nunca passa por log.
- Gate de vazamento: fixture com segredo fake roda collect/metrics e grep nos artefatos = 0 ocorrências; `runs/*.json` só guarda `credential_item_id` e `origin: bitwarden|handoff`.
- Extensão do Bitwarden no Edge é o caminho manual do usuário; a API/CLI é o caminho do agente. Mesma porta, dois adaptadores possíveis.

### 7.10 Envios e métricas — JS primeiro, print como evidência

Ordem de fontes (da mais confiável/estruturada para a mais manual):

1. **Página Envios do CR logada** (`origin: cr-dom`): tabela de envios por clipe (status, views aprovadas) extraída do DOM via `BrowserProvider` — é a fonte que a plataforma usa para pagar [H: layout a mapear na F9, página ainda não inspecionada].
2. **Gráfico/JSON embutido da página da campanha** (`origin: cr-chart`): a série "visualizações de todos os clipes aprovados" por data já aparece renderizada na página [V] 2026-12-14; se o JSON estiver no payload da página, a série sai exata sem OCR.
3. **Print do usuário** (`origin: print`): analytics de plataforma (IG exige print no envio [V] `REGRAS.md:39`); o comando RF16 arquiva o arquivo e registra os valores que o usuário confirmar no ato.

Saída: `metricas/<clip>.jsonl` (append-only; 1 linha por coleta: views/engajamento/MVR atingido?) + `envios.jsonl` (RF14). O `tracking/1` continua sendo a visão humana por campanha; quem o atualiza a partir do jsonl é decisão da F9 (writer no scraper × ingestão no `campaign-tracking`) — default proposto: scraper escreve só o jsonl; nada de duas escritas no mesmo arquivo.

Exemplo de linha (RF15):

```json
{"ts": "2026-12-20T09:00:00-03:00", "clip": "C##", "platform": "instagram",
 "url_post": "https://instagram.com/reel/…", "views": 15234, "likes": 180, "comments": 12,
 "mvr_threshold": 2000, "mvr_hit": true, "engagement_pct": 1.26, "origin": "cr-dom",
 "evidence": "cortes/C##/metricas/2026-12-20.png"}
```

### 7.11 Trilha B — desacoplar `ARCHITECTURE.md` no ICM e consertar o roteamento

- **Destino final: pasta `docs/planejamento/arquitetura/` com ~20+ documentos** (um por tema, numeração `NN-<tema>.md` + `README.md` catálogo), agrupando as ~40 linhas do índice atual. Os estágios ICM (`04_edicao`, `06_swarm`, …) apontam para a pasta; o conteúdo normativo mora numa coisa só.
- `docs/planejamento/00_contexto/mapa-arquitetura.md`: tabela seção (do índice) → documento da pasta `arquitetura/` → status (`mapa` → `espelhado` → `movido` → `ponteiro`).
- Regra de mudança de lar: a fatia nasce em `arquitetura/NN-*.md`, o monolito vira **ponteiro** com o mesmo título de seção (links antigos por nome continuam resolvendo); `architecture.indice.md` é regenerado no mesmo passo (check `indice_check.py`).
- **Monolito em modo legado**: `app/ARCHITECTURE.md` ganha banner LEGADO (fonte histórica durante a transição, fora do caminho de leitura para fato novo) e só é **movido fisicamente** para `docs/planejamento/_legacy/` quando o mapa chegar a 100% `movido` — mover antes quebra `indice_check`/links de uma vez.
- **Primeira fatia (já executada com a criação deste PRD):** "Receitas de podcast" + "Regras de receita e decisões fixas" → `docs/planejamento/arquitetura/19-receitas-podcast-e-regras.md`; monolito guarda só os ponteiros; `04_edicao/CONTEXT.md` aponta para o lar novo.
- Correções de config do ICM no mesmo passo: caminho com `<tipo>` em `00_contexto/CONTEXT.md`, KB real do monolito nos digests, e linha no roteador para "descobrir campanha nova / scrapar / baixar fonte" → [`scraper-campanhas`](../../prds/scraper-campanhas/prd.md) + `00_contexto`.
- Próximas fatias sugeridas pelo mapa: IA/swarm → `06_swarm`, workflow/princípios → `10_workflow` + `00_contexto`, layout de pastas → `00_contexto` (já vigente) removendo o LEGADO do caminho de leitura.

### 7.12 Prateleira multi-campanhas (`data/campaigns/`) + tick horário (rev. 2)

Origem: brainstorm de 2026-12-14 (§11 Q9–Q11). Decisão já tomada em conversa; esta seção é o desenho a aprovar — nenhum código dela entra antes do OK neste PRD (fases F10/F11 no plano).

#### 7.12.1 Layout e configuração

```text
settings/paths.yaml        roots.prateleira: "data/campaigns"   # relativo = raiz do repo; entra no .gitignore
settings/scraper.yaml      schema: clippia/scraper-config/1
  discover:
    searches:
      - term: podcast            # v1: termos de busca; Problema [H]: filtros de categoria/plataforma da UI a sondar na F10
    max_new_folders_per_run: 10
    max_detail_fetches_per_run: 20      # só descoberta/resolução de grupo/tombstone (ver §7.12.2)
    max_refresh_fetches_per_run: 30     # só refresh de candidatas conhecidas; a mais stale primeiro
  filters:                        # folha de card primeiro (§7.12.2); valores default propostos (Q9)
    cpm_max_min_cents: 100
    budget_total_min_cents: 500000
    budget_total_max_cents: 10000000
    budget_remaining_min_cents: 50000
    budget_progress_max_bps: 9000
    status_in: [active]
  tick:
    stale_after_hours: 3
data/campaigns/
  index.yaml                      # RF21 derivado (Gerado: ... scraper)
  descartadas.jsonl               # tombstones RF22/RF23 (append-only)
  promovidas.jsonl                # registro append-only das promovidas p/ MOVER p/ Cortes (dedupe anti-recriação)
  runs/<run-id>.json              # log do tick (contadores por motivo)
  <external_id>/
    campanha.yaml                 # projeção humana derivada (Gerado: ... scraper) do campaign/1
    decisao.yaml                  # RF18 manual: status/destino/decided_at/reason
    capa.jpg                      # thumbnail oficial (extensão pelo conteúdo real, como na F6)
    brief.txt                     # texto do Google Doc quando público (RF4); ausente = campo locked, não erro
    .clippia/scraper/
      atual.json                  # campaign/1 canônico da máquina (JSON determinístico da F1) — fonte única
      historico.jsonl             # 1 linha por coleta OK (budget¢/views/participantes/status/ts)
      snapshots/<ts>.json         # payload bruto da coleta (queries da §7.9/allowlist)
```

A pasta da prateleira é tratada pelo vault como uma raiz de campanha comum (a porta recebe a raiz; o `SnapshotStore` da F1 grava `.clippia/scraper/atual.json` determinístico dentro dela — **não** se refatora a F1 pra YAML). `campanha.yaml` na raiz da pasta é **projeção derivada** desse `atual.json` (regenerada a cada coleta OK, cabeçalho `Gerado: … scraper`, nunca lida de volta como verdade) — serve pra você ler/comparar no Explorer sem abrir JSON. Pós-promoção vale o mesmo: a fonte da máquina continua sendo `.clippia/scraper/atual.json` (D4 intacta) e `documentos/campanha.yaml` é a projeção humana arquivada, não segunda fonte.

#### 7.12.2 Tick (`clippia scraper tick`, chamado pelo Agendador de Tarefas do Windows de hora em hora)

O código não fica residente e não registra a tarefa do SO sozinho (efeito fora do repo = passo manual documentado na F10). **Adaptador de browser da v1 (D13):** o browse no Edge do usuário — aberto, pareado e logado — é pré-condição aceita do tick com coleta; o adaptador standalone (perfil dedicado via CDP/Playwright, login único via Bitwarden §7.9) é fase futura atrás da mesma porta `BrowserProvider`, sem mudar o tick. Cada run:

1. **Cadeado**: se `data/campaigns/runs/.tick.lock` está fresco, registra `skipped_locked` e sai 0. Lock velho (> teto configurado) pode ser assumido e o fato vai pro run.
2. **Manutenção local (sempre, mesmo sem sessão)**: valida as pastas e aplica o expurgo de `decisao.status == rejeitada` (§7.12.5, respeitando `--dry-run`). Nada disto precisa de browser — decisão sua nunca fica pendente por sessão caída.
3. **Sessão**: sem `BrowserProvider` navegável, a run termina após o passo 2 (com `skipped_browser_unavailable` nos contadores e índice regenerado se o passo 2 mexeu em algo) — nenhuma pasta é marcada morta por falha de coleta.
4. **Refresh de candidatas** (teto próprio `max_refresh_fetches_per_run`, a mais stale primeiro — `last_ok_at` mais antigo): refaz o detalhe, atualiza o canônico + projeção `campanha.yaml`, anexa `historico.jsonl` e troca a capa só se o banner mudar; brief só se link/id do Doc mudou (sha256 guardado). Falha isolada mantém o último estado bom e marca `stale` no índice. Teto separado do de descoberta: nenhum dos dois morre de fome pelo outro.
5. **Descoberta**: para cada `searches[].term`, lê os cards (payload leve). Identidade = UUID do segmento de caminho da URL do card; dedupe contra pastas vivas + `descartadas.jsonl` + `promovidas.jsonl` (promovida nunca recria pasta — `skip_promovida`). Card com `?group&match` é **agrupado**: seus números são do grupo, não da campanha — nunca filtra nem ressuscita por eles; exige fetch de detalhe (conta no teto de descoberta) e gera warning `group_match_divergente` (R2). Id tombstoned só prossegue pelo RF23.
6. **Filtro (RF20) sobre campos canônicos** (não sobre texto da tela): CPM = `cpm_max_rate_cents`; restante = `budget_cents − spent_cents`; progresso = bps do payload ou calculado, com total ausente/zero = motivo `budget_missing` (falha o filtro, nunca tratado como 0); status canônico mapeado pelo parser a partir do raw (`active` → `active`; demais → `paused|ended|unknown`, tabela na F2). Campo faltando no card autoriza 1 fetch de detalhe dentro do teto de descoberta; detalhe também sem o campo = motivo de descarte nomeado. Passou → cria pasta (detalhe + brief txt + capa) com `decisao.yaml` `status: candidata`. Não passou → só contador de motivo no run.
7. **Ciclo de vida dependente de coleta (§7.12.3)**: expurgo de encerrada observada (§7.12.5).
8. **Índice (RF21)**: regenera `index.yaml` sempre que qualquer passo (local ou de coleta) mexeu em pastas; run totalmente pulada sem mudança local não reescreve o índice.

O tick **nunca** baixa vídeo, nunca escreve em `Cortes/`/`bruto/` e nunca muda `decisao.yaml` que o usuário escreveu.

#### 7.12.3 Estados e decisões

`decisao.yaml` (editado à mão pelo usuário na v1; comando `decide` é evolução, não v1):

```yaml
status: candidata        # candidata | aprovada | rejeitada
destino: null            # p/ aprovada: {tipo: podcast, influenciador: inside-deal, campanha: ryan-serhant}
decided_at: null
reason: null
```

- `candidata`: tick atualiza de hora em hora.
- `aprovada` (+ `destino` preenchido): sai da fila de atualização; o índice a marca `pronta_para_promover`; a **promoção é um passo explícito separado** (§7.12.4), nunca automática no tick.
- `rejeitada`: o próximo tick apaga a pasta (§7.12.5).
- Sem edição manual do usuário, nenhuma pasta é aprovada/rejeitada pelo automático.

#### 7.12.4 Promoção (mover pra campanha real)

Comando `clippia scraper promote <external_id>` (F11), seguindo o protocolo de fase com dados do usuário (dry-run sem escrever → `--confirm <sha1 do plano>` → diário com mapa inverso → verificação por sha1 → rollback). Destino resolvido de `decisao.destino` sob `roots.saida`; destino não-vazio existente = recusa (merge manual fora de escopo). Mapa de transformação:

| Origem (prateleira) | Destino (campanha real) |
|---|---|
| `campanha.yaml` (projeção) | `documentos/campanha.yaml` (+ bloco `shelf_decision` com origem/datas) |
| `.clippia/scraper/` (`atual.json`, `snapshots/`, `historico.jsonl`) | `.clippia/scraper/` (mesmo lugar, sem transformação) |
| `brief.txt` | `brief.txt` (raiz do destino, verbatim); o brief da coleta também vive em `snapshot.briefs` nos snapshots de `.clippia/scraper/snapshots/` (verbatim) |
| `capa.jpg` | `identidade/capa.<ext-real>` |
| `decisao.yaml` | `.clippia/scraper/decisao.yaml` (arquivo da decisão) |
| (writers F3 existentes) | não projetados na promoção; `documentos/fontes.yaml`, `documentos/REGRAS.md` e `.clippia/campanha.json` nascem no `scraper project` pós-promoção, do snapshot copiado verbatim |

A pasta da prateleira sai do disco **só depois** da verificação pós-move (sha1 de cada arquivo conferido); em falha, o diário desfaz pro estado anterior. No sucesso, o promote anexa a linha em `promovidas.jsonl` (`{external_id, destino_relativo, ts, run_id}` — é o que impede a descoberta de recriar a pasta) e regenera o `index.yaml` na hora (operação local, não depende de sessão/tick).

#### 7.12.5 Expurgo (apagar pasta) + tombstone + ressurreição

- Gatilhos: `decisao.status == rejeitada` (usuário) **ou** encerrada observada em fetch OK — status fora de `active` ou orçamento zerado/progresso ≥ 10000 bps **em 2 observações OK consecutivas** (proteção contra payload parcial).
- Antes de apagar: valida que o caminho está estritamente sob a raiz da prateleira, que `.clippia/scraper/atual.json` (a fonte canônica) parseia e que o `external_id` dele bate com o nome da pasta; qualquer divergência = não apaga, registra `purge_refused` no run. Expurgo por `rejeitada` é fase local (passo 2 do tick, roda sem sessão); expurgo por encerrada exige as 2 observações de coleta OK.
- Apagar = remover a pasta inteira (decisão D12: sem quarentena) e anexar em `descartadas.jsonl`: `{external_id, source, reason: rejeitada_usuario|encerrada_sem_orcamento|encerrada_status, budget_total_cents, budget_spent_cents, ts, run_id}`.
- Ressurreição (RF23): id tombstoned volta a competir só com orçamento total **do detalhe** maior que o do tombstone (total de card agrupado não vale — passo 5); vindo de card simples, o total do card decide a elegibilidade e o detalhe da criação confirma; igual/menor = `skip_tombstone` no run. Pasta recriada nasce com `resurrected_from: <ts>` na projeção.
- `--dry-run` do tick relata os expurgos que fariam, sem apagar nada (mesmo espírito do RF12).

## 8. Métricas de sucesso

| Métrica | Alvo | Fase |
|---|---|---|
| Bootstrap da campanha-teste só com URL (fixture offline) | 0 transcrição manual de hashtags/episódio/payout | F3 |
| Replay determinístico do snapshot | `atual.json` byte-idêntico ×2 | F2 |
| Escrita fora do lugar | `bruto/`+`content/` com hash igual antes/depois nas fases sem `--download` | todas (GG2) |
| Ícone da pasta no Explorer | foto visível (verificação manual) | F6 |
| ICM: índice/links | `indice_check.py` + `links.py --graph` exit 0 | F0 e cada fatia F7 |
| Vazamento de segredo | grep do valor fake nos artefatos da fixture = 0 | F8 |
| Métricas por envio | 1 linha jsonl por coleta com origin+evidência; MVR/engajamento calculados | F9 |
| Tick horário íntegro | run sintética: descobertas filtradas com motivo, 0 pasta duplicada em 2 ticks seguidos, `index.yaml` == pastas vivas | F10 |
| Promoção/expurgo seguros | dry-run não escreve; move com rollback volta à árvore idêntica; purge só em fixture rejeitada/encerrada com tombstone | F11 |

## 9. Riscos (S e P de 1 a 5)

| # | Risco | S | P | S×P | Mitigação | Status (V/H) |
|---|---|---|---|---|---|---|
| R1 | Sessão Edge expira / bot-check no meio da coleta | 4 | 3 | 12 | handoff ao usuário; snapshot parcial nunca vira `atual.json` | [V] login é código e-mail/Google (página `/login`) |
| R2 | Card agrupado `?group&match` com números diferentes do detalhe | 3 | 4 | 12 | `external_id` canônico do detalhe; warning `group_match_divergente` quando houver query group | [V] caso Double Coverage em 2026-12-14 |
| R3 | Brief do Google Doc não exporta sem auth (DOM do editor só expõe índice) | 4 | 4 | 16 | Spike da F4 **feito em 2026-12-14**: `GET /export?format=txt` sem auth → 200, texto completo (72 linhas) do Doc compartilhado por link; fallback = sessão logada/docx. Falha vira `locked`/warning, nunca trava o resto | [V] fetch dentro da página falhou (TypeError) mas o GET simples funcionou; txt confirmou episódio `5nNJtvwZYPo` (duração local 3074s = 51:14) |
| R4 | Locale pt-BR quebra parse de moeda ("$10,1K") | 3 | 4 | 12 | parser guarda bruto + normalizado; testes com os dois locales | [V] cards em pt-BR |
| R5 | Sobrescrever `REGRAS.md`/`campanha.json` curados | 5 | 2 | 10 | cabeçalho `Gerado:` + arquivo alternativo + merge só de chaves próprias (RF6/RF8/RF10) | [V] padrão do `moments.md` |
| R6 | Escrever em `bruto/` viola regra dura sem confirmação | 5 | 2 | 10 | download é stage opt-in separado; existente intocado; protocolo de dados do usuário | [V] `AGENTS.md` §2 |
| R7 | Teste de arquitetura reprova `app/scraper/` fora de `factories/` | 2 | 3 | 6 | F0 inclui a exceção explícita no guarda (D1) | [H] `test_arquitetura.py` a confirmar na F0 |
| R8 | `desktop.ini` ignorado pelo Explorer (cache) | 1 | 3 | 3 | fallback = capa em `identidade/`; writer desligável | [H] |
| R9 | Segredo do Bitwarden vaza em snapshot/log/relatório | 5 | 2 | 10 | segredo só em memória; gate com fake (O7); `runs` guarda só item_id+origin | [V] desenho; teste na F8 |
| R10 | Vault travado/sessão expirada no meio da coleta de métricas | 3 | 4 | 12 | handoff; coleta parcial não vira verdade (snapshot sem `atual` novo) | [V] `BW_SESSION` ausente por padrão |
| R11 | Print de analytics ilegível ou valor de OCR errado vira métrica oficial | 4 | 3 | 12 | print = evidência com `origin: print` e valores confirmados (RF16); oficial = CR/plataforma | [V] exigência de print no IG (`REGRAS.md:39`) |
| R12 | Tick horário com sessão logada vira martelada/antibot ou concorre com uso manual do Edge | 4 | 3 | 12 | cadeado anti-sobreposição, tetos por run, cards antes de detalhe, run pulado quando indisponível; nunca retry-loop (§7.12.2) | [H] comportamento do CR sob cadência horária a observar na F10 |
| R13 | Expurgo apaga pasta errada (caminho/id divergente, payload parcial dizendo "encerrada") | 5 | 2 | 10 | validação de raiz+schema+id antes de apagar, 2 observações p/ encerrada, dry-run relata, tombstone auditável (D12 aceita a perda da pasta) | [V] desenho rev. 2; risco aceito pelo usuário em 2026-12-14 |
| R14 | Filtro (RF20) esconde campanha boa por campo de card incompleto ou limiar mal calibrado | 3 | 4 | 12 | motivo por descarte no run, fetch de detalhe p/ campo faltante, limiares em config editável (Q9) | [H] campos do card a confirmar na F10 |
| R15 | Tombstone impede ressurreição legítima ou dedupe falha e recria rejeitada toda hora | 2 | 3 | 6 | regra RF23 por orçamento total + testes de tick duplo (G10) | [V] desenho rev. 2 |

## 10. Decisões e alternativas descartadas

| # | Decisão | Descartado | Por quê |
|---|---|---|---|
| D1 | Código em `app/scraper/` top-level com ports próprias (decisão do usuário) | `factories/scraper/` | O usuário pediu desacoplamento máximo e `app/scraper/`; o custo é tratar a exceção no `test_arquitetura` (R7). Registrado, não escondido. |
| D2 | Python no núcleo; browser atrás de `BrowserProvider` | Node/Playwright JS | Encaixe no repo (§6); JS só se a F4/R3 provar necessidade |
| D3 | Snapshot vault primeiro, parse depois (replay offline) | Raspar e escrever direto no destino | Replay/teste/detecção de drift de layout sem revisitar o site |
| D4 | Hashtags/canais mesclam nos arquivos que já mandam (`campanha.json`), sem registro paralelo | `documentos/campanha.yaml` como fonte de hashtags | Duplicaria `CampaignPolicy.hashtags_base` e o `postiz` — P3 pioraria |
| D5 | `REGRAS.md` gerado só com cabeçalho `Gerado:`; sem ele, arquivo ao lado | Template sobrescrevendo sempre | `REGRAS.md` atual é curado (brief + regras do projeto) [V] |
| D6 | Download opt-in e idempotente, stage separado | Baixar durante a coleta | `bruto/` é somente-leitura por regra dura; coleta boa não pode depender de download grande |
| D7 | Credencial só via `CredentialProvider` (Bitwarden CLI self-hosted); senha-mestra nunca entra no processo do scraper | `.env` com senha; sessão de browser copiada | Segredo mora no vault do usuário; o agente recebe sessão já desbloqueada ou cai no handoff (§7.9) |
| D8 | Métricas: CR (Envios/chart) é a fonte oficial; print é evidência anexada, não parseada | OCR de print como verdade; API oficial das plataformas v1 | CR é quem paga/aprova; print cobre o caso IG, que exige a imagem no envio (§7.10) |
| D9 | Scraper não escreve `documentos/tracking.md` na v1: escreve `metricas/*.jsonl`/`envios.jsonl` | Writer direto no tracking | Uma escrita por arquivo; a ingestão no `tracking/1` é do dono dele (F9 decide o ponto exato) |
| D10 | Prateleira física em `data/campaigns/<external_id>/` via `roots.prateleira` (rev. 2, escolha do usuário) | Pastas direto em `Cortes/`; só relatório único sem pastas | Candidata não é campanha real: pasta por id no Explorer + índice derivado dá o comparável sem poluir `Cortes/` |
| D11 | Tick horário descobre **e** atualiza (escolha do usuário sobre a recomendação 1h/1×dia) | Descobrir 1×/dia; daemon residente | Usuário preferiu prateleira sempre fresca pagando o custo — mitigado por tetos/cadeado/cards-first (§7.12.2); scheduler externo, não daemon |
| D12 | Rejeitada/encerrada: pasta **apagada** + tombstone (escolha explícita do usuário sobre preservar) | Preservar pasta parada; quarentena/lixeira temporária | Prateleira enxuta por desenho; custo aceito = perder histórico da pasta (resta o tombstone) — mitigado por validação/dry-run/2 observações (R13) |
| D13 | Sessão do tick desassistido: **Edge/browse aberto agora, standalone depois** (escolha do usuário no Q12 do builder-check) | Só perfil standalone dedicado desde o início | Reusa a sessão real já provada (sem cópia de login nem perfil pra manter); o standalone entra como segundo adaptador `BrowserProvider` em fase própria, sem tocar o tick |

## 11. Perguntas em aberto (de verdade)

| # | Pergunta | Default proposto (vale até responder) |
|---|---|---|
| Q1 | `REGRAS.md` existente e curado: o gerador passa a ser o dono (com template versionado) ou continua nascendo `REGRAS.scraper.md`? | Nasce ao lado (RF10); migrar a campanha-teste só após diff revisado |
| Q2 | `desktop.ini` + `folder.ico` escondidos na raiz da campanha: ok? | Sim, writer desligável por config do scraper |
| Q3 | Download automático a cada coleta nova ou só com `--download` explícito? | Só com `--download` (D6) |
| Q4 | Imagens de marca dos materiais viram `identidade/watermark-<plataforma>.png` sozinhas ou ficam em quarentena para aprovação? | Quarentena em `assets/scraper/` com sugestão de destino no relatório |
| Q5 | Canais: a confirmação grava `postiz` na hora, ou o scraper só relata e a gravação é um passo manual em `campanha.json`? | Só relata (RF8); gravação é edição manual sua, 1 linha |
| Q6 | A exceção `app/scraper/` fora de `factories/` está confirmada mesmo com o custo no `test_arquitetura`? | Sim (D1) — confirmar na F0 antes de codar |
| Q7 | Quais itens do Bitwarden (ids/nomes) para Content Rewards e para a conta Google do SSO? Tem TOTP em algum? | Você cria/renomeia os itens; o scraper só guarda os ids em config local |
| Q8 | Cadência do `metrics sync` (manual, diário?) e quem confirma os valores do print? | Manual por comando na v1; valores do print confirmados por você no ato (RF16) |
| Q9 | Limiares default do filtro (rev. 2): CPM máx ≥ 100¢, restante ≥ $500, progresso ≤ 90%? E os termos de busca iniciais além de `podcast`? | Defaults do §7.12.1 valem como proposta; ajustar em `settings/scraper.yaml` é o caminho normal |
| Q10 | Destino da promoção (`tipo/influenciador/campanha`) sai de regra automática (agência/título) ou você preenche por aprovação? | Você preenche no `decisao.yaml` por aprovação (§7.12.3) — slug é posse sua, igual ao resto do layout |
| Q11 | Expurgo de rejeitada acontece no tick seguinte à decisão, ou só em comando manual? | Tick seguinte, com `--dry-run` relatando antes se você rodar (§7.12.5) |

## Não verificado

- Endpoint de export do Google Doc do brief (R3) — spike na F4.
- Se o `test_arquitetura` hoje reprova pacote fora de `factories/`/`core` (R7) — leitura na F0.
- Se "Participando" na campanha-teste muda materiais visíveis vs. não-participante (só 1 coleta pré-join foi observada) — F2 coleta uma campanha não-participante para comparar.
- Comportamento do ícone de pasta via `desktop.ini` nesta máquina (R8) — F6.
- Layout/dados da página **Envios** do CR (`/c/submissions`) e se a série do gráfico vem em JSON embutido — primeira inspeção na F9 (seed: página da campanha logada).[H]
- Export `txt` do Google Doc **privado** (sem link público): só foi provado o caso compartilhado por link; Doc só-logado cai no fallback de sessão (F4).
- Campos do **card** da listagem (discover) bastam pro filtro RF20 sem fetch de detalhe? [H] — sondar payload da listagem na F10 antes de fechar os limiares.
- A cadência horária de descoberta (D11) é tolerada pelo CR/sessão logada sem bloqueio? [H] — observar runs reais na F10; se bloquear, o teto/cadeado do §7.12.2 é a válvula.
