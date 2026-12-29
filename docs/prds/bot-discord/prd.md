# PRD — Bot Discord de consulta a clipes (servidor read-only sobre a prateleira do scraper)

**Arquivo:** `docs/prds/bot-discord/prd.md`
**Status:** aprovado pelo usuário (2026-12-29), Q5 resolvida; T1–T3 Python implementados e testados (`server/shelf.py`, `db.py`, `bot.py` + `app/tests/test_bot_discord_server.py`); **arquitetura desacoplada em análise** — ver `desacoplamento.md` (core puro + 4 portas; TS/Cloudflare `/server` pausado parcial aguardando Q6); conexão real ao Discord aguarda Q1 (token/guild) e Q2 (carteira); T4/T5 pendentes
**Data:** 2026-12-29
**Documentos irmãos:** arquitetura `docs/planejamento/arquitetura/25-bot-discord-e-servidor-consulta.md` · desenho anterior absorvido: `docs/prds/accounts-routing/progresso.md`
**Relação com PRDs anteriores:** continua a elicitação interna (Red Team / Pre-mortem / Escape Room+Tree+YAGNI, 2026-12-29) e o chat do Gemini **"Bot de Clipes"** (conta pessoal, elicitações de 2026-12-29) sobre o scraper real; substitui o desenho genérico da primeira conversa (bot+API+workers+Redis+Postgres+gateway) pelo desenho híbrido abaixo. Relaciona com `docs/prds/scraper-campanhas/prd.md` (coleta que alimenta a prateleira) e `arquitetura/22-scraper-e-descoberta-de-campanha.md`.

Legenda: **[V]** verificado no repositório (arquivo:linha ou medição) · **[H]** hipótese a confirmar.

Modo de produção deste PRD (decisão do usuário, 2026-12-29): **o agente do repo escreve, o Gemini critica** — o Gemini não acessa o repo; recebe prompts consolidados com decisões+evidências e devolve red-team/sumário; o agente reconcilia aceitando/rejeitando com evidência e o usuário aprova a versão final.

### Mudanças da revisão Gemini (v1 → v2, 2026-12-29)

| Pergunta/apontamento do Gemini | Resolução | Onde entrou |
|---|---|---|
| Preview grátis sem links consumindo crédito gera atrito ("paguei com grátis e nem vi link") | **Resolvido pelo usuário (Q5): 3 grátis completas com links** | RF7, D9, §11 Q5 |
| rsync/SSH genérico no Windows = fricção + chave SSH ampla | Transporte fixado: **OpenSSH/SCP nativo do Windows**, usuário restrito na VPS (só grava no publish), heartbeat **por último** | RF8, D10 |
| Reuso de thread privada sem `thread_id` salvo = duplicada/estouro após restart | Coluna `users.thread_id` no SQLite | RF3, RF5 |
| Duplo clique em [Aprovar] credita em dobro | Aprovação idempotente `UPDATE ... WHERE tx_hash=? AND status='pending'` + desabilitar botão | RF4, RF5, R8 |
| Backup `cp` em WAL pode copiar inconsistente | Backup via `sqlite3 .backup` (API Python) | §5.2, T5 |
| Faltam permissões/intents, healthcheck e SIGTERM | Checklist explícito de permissões (sem Message Content), graceful shutdown | §5.2, T5 |
| "Você já tem VPS Contabo + Coolify" | Não verificado no repo → vira confirmação Q3, não fato | §11 Q3 |

---

## 1. Problema

O operador já coleta as melhores campanhas do Content Rewards (CR) com o scraper Clippia na própria máquina, mas esse ranking só existe para ele, em arquivos locais. Clippers pagariam por consultar "quais são os melhores clipes da campanha X" sem garimpar a plataforma — hoje não dá para vender isso porque não existe bot no Discord, banco de créditos, pagamento nem deploy em servidor.

### 1.1 Estado atual

| Coisa | Onde mora / como é hoje | Evidência |
|---|---|---|
| Coletor (fetcher) | CLI Python arquivo único (~1.743 linhas), roda na máquina Windows do operador; `cmd_collect`, `cmd_collect_org`, tick horário | [V] `app/factories/scraper/cli.py` (77,8 KB) |
| Tick e tetos | máx. 10 novas / 20 detalhes / 30 refresh por rodada; stale 3h; cadeado 2h | [V] `settings/scraper.yaml:10-12,28-29` |
| Sessão CR | perfil Playwright dedicado em disco, login manual assistido quando expira | [V] `settings/scraper.yaml:37` (`profile_dir: data/browser-profile`) |
| Prateleira | `data/campaigns/<slug>/` com `campanha.yaml` + `.clippia/scraper/atual.json` + snapshots/histórico | [V] medido: 57 pastas, 62 `atual.json` (2026-12-29) |
| Runtime | Python ≥3.12; **sem** `discord.py`, sem Playwright declarados | [V] `pyproject.toml:10`; grep `discord`/`playwright` = 0 hits |
| Deploy/bot/dinheiro | **não existe** Dockerfile/compose, bot Discord, fila, ledger de créditos nem gateway | [V] `Test-Path` = False p/ Dockerfile/compose; grep = 0 código de bot/billing |

### 1.2 Defeitos

| # | Defeito | Evidência |
|---|---|---|
| P1 | O payload real do CR é imperfeito: prometer "top 10" seria mentira. De 62 `atual.json`: só **1** tem 10 clips, **12 têm zero**, 49 trazem aviso de top10 indisponível, 29 `episodes_missing`, 28 `hashtags_missing`, 62/62 `locale_ptbr` | [V] medição local 2026-12-29 |
| P2 | Sem coleta sob demanda: tick horário com tetos (10/20/30) frente a 57 campanhas — campanha nova entra tarde; link colado pelo usuário tem chance alta de não estar na prateleira | [V] `settings/scraper.yaml:10-12` |
| P3 | Falha silenciosa de coleta: sem browser/sessão expirada o tick degrada servindo dado velho (exit 0), sem alerta externo | [V] elicitação interna 2026-12-29 (`cli.py` degradação; runs `skipped_browser_unavailable`) |
| P4 | Zero superfície de venda: sem bot, sem créditos, sem pagamento, sem servidor — o produto não pode ser entregue a ninguém | [V] §1.1 |

## 2. Objetivos

| ID | Objetivo | Medida |
|---|---|---|
| O1 | **Bot rodando o quanto antes**: painel no Discord respondendo consulta real contra a prateleira, primeiro local (máquina do operador), depois no servidor | Demonstração ao vivo no guild de teste; depois 1 container up no Coolify |
| O2 | Consulta honesta em 1 clique (botões/select, sem comando): select de campanhas com clips ≥1 como caminho principal; nunca prometer "top 10" | Embed mostra clips disponíveis + "Updated Xh ago" + avisos do snapshot (tudo EN, D17) |
| O3 | Crédito seguro: débito atômico, zero-clip/erro não debita, tx-hash único com aprovação manual do operador | Testes §9 (race, replay, clips=0) verdes |
| O4 | Baixa manutenção: coletor continua assistido na máquina do operador; servidor nunca roda fetcher nem guarda sessão CR | Servidor só lê cópia read-only; alerta único de heartbeat |

## 3. Não-objetivos (YAGNI explícito)

- **Fetcher na VPS** (Playwright/Edge headless + sessão CR + proxy residencial): maior risco (fingerprint/IP datacenter, login headed) e zero valor no MVP. Só com prova de login headless Linux.
- **Gateway cripto automático** (NOWPayments/BTCPay): entra quando o manual incomodar (~10–15 vendas/semana [H]); reconciliação/webhook não é o gargalo do dia 1.
- **Stripe/cartão**: incompatível com pack em cripto; adiciona KYC/chargeback.
- **Postgres, Redis, fila (Celery/BullMQ), API REST, dashboard web**: escala real é 62 campanhas e 1 processo; SQLite WAL + leitura de arquivo bastam.
- **Reescrever o monolito do scraper** (1.743 linhas que funcionam): congelado.
- **Comandos slash como UX principal**: só atalho, se um dia.
- **Coleta sob demanda por link colado** (scrapar na hora do clique): fora do modelo de lote com tetos; modal vira "pedir campanha" registrado em log.
- **rsync/WSL para sync**: transporte é OpenSSH/SCP nativo do Windows (D10); WSL só se aparecer necessidade concreta.

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Clipper (grátis) | Amostra real do valor em ≤2 cliques, sem decorar comando | Gastar consulta em campanha vazia (0 clips) |
| Clipper (pagante) | Lista completa com links, paginação/select de plataforma, saldo visível | Ter crédito debitado por resposta vazia/erro |
| Operador (usuário) | Aprovar pagamento com 1 botão, ser alertado quando a coleta morrer, não virar suporte 24h | Depender de acordar para o bot funcionar (dados velhos sinalizados) |
| Discord (plataforma) | Interações dentro dos limites (25 opções/select, 25 fields/embed) | Botões de painel persistentes quebrados após restart |

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito |
|---|---|
| RF1 | Canal público `#buy` com painel fixo (embed + Persistent Views `timeout=None`, custom_id fixo, re-registro no `setup_hook`): [View Plans] [Buy Credits] [Search Campaign] — produto **completamente EN** (D17) |
| RF2 | [Buscar campanha] abre **select paginado (≤25 opções/página)** das campanhas com `clips_count ≥ 1` na prateleira (caminho principal, entrega instantânea); modal "colar link CR" é secundário ("pedir outra campanha" → log no canal do operador, sem promessa de coleta na hora) |
| RF3 | Resultado entregue em **thread privada do usuário** (reusa a thread dele via `users.thread_id`; auto-archive 24–48h; se arquivada, reabre/recria e atualiza a coluna) ou DM: embed com clips, select de plataforma, botões Previous/Next, saldo, selo "Updated Xh ago" e avisos do snapshot; estado de paginação codificado no custom_id (`pg:<slug>:<page>:<user_id>`) |
| RF4 | [Comprar] → select de pacote (US$ 5=5, US$ 10=12, US$ 30=45 consultas) → endereço/QR + rede + instruções → [Já paguei] abre modal de tx-hash → `registerPayment` devolve **`payment_id` curto** (inteiro do banco; tx_hash só no banco/log) → mensagem no canal privado do operador com botão **[Aprovar +N créditos]** `approve:{payment_id}` (o bot **nunca** credita sozinho no MVP). Aprovação **idempotente**: `UPDATE payments SET status='approved' WHERE id=? AND status='pending'`; `rowcount==0` = já aprovado/não acredite; botão desabilitado após o clique. (Custom_id com tx_hash inteiro = frágil perto do limite de 100 — correção do Gemini, `desacoplamento.md` §3.5) |
| RF5 | Ledger SQLite WAL: `users(discord_id PK, credits, thread_id)`, `payments(tx_hash UNIQUE, discord_id, pack, credits, status pending/approved)`, `queries_log(discord_id, slug, debited, ts)`; débito atômico condicional (`UPDATE ... WHERE credits > 0`, `rowcount==0` aborta) + cooldown ~10s/usuário |
| RF6 | **Regra de débito**: debita 1 crédito (ou consome 1 das 3 grátis) **somente se `clips_count ≥ 1`**. `clips_count == 0` ou erro de leitura = não debita. `episodes_missing`/`hashtags_missing` = aviso visual, **não** isenção (correção do Gemini à elicitação interna: 47% do catálogo ficaria grátis) |
| RF7 | **3 consultas grátis completas, com links** (decisão Q5 do usuário): consome 1 grátis somente com clips ≥1 (RF6). Trava anti-farm **só nas grátis**: idade de conta ≥ `FREE_MIN_ACCOUNT_DAYS` (default 15) e cargo `FREE_REQUIRED_ROLE_ID` quando configurado + cooldown no consumo. Quem tem crédito pago nunca passa pela trava; conta nova/sem cargo **não** é bloqueada de comprar |
| RF8 | Publicador (máquina do operador, Windows) publica o **contrato de handoff** com escrita atômica e **ordem fixa**: (1) `shelf/<slug>/atual.json` de cada campanha, (2) **`shelf/index.json` pré-calculado** (slug, título, captured_at, clips_count, platforms, warnings, has_episodes — só campos derivados de chaves reais), (3) **`shelf/heartbeat.json` `{ts, browser_ok, total_campanhas}` por último**, só após tudo publicado. Transporte é adaptador (`ShelfWriter`): SCP p/ volume `:ro`, R2/S3 PUT ou HTTP POST. Contrato completo: `desacoplamento.md` §§3.2/4 |
| RF9 | `ShelfStore` (porta): `getIndex()` lê **só o `index.json`** (Select paginado sem listar N objetos por clique — correção do Gemini p/ Workers/R2), `getCampaign(slug)` lê o snapshot sob demanda, `getHeartbeat()`. Parse defensivo: JSON inválido/campo ausente = ignora snapshot, mantém anterior, alerta no log; **nunca** montar path com input do usuário (busca por slug/id no índice) |
| RF10 | Alertas no canal privado do operador: heartbeat >3h ou `browser_ok=false` (dead-man's switch **do coletor**, não por campanha); pedido de campanha fora da prateleira; pagamento pendente/divergente. Stale por campanha aparece só como selo no card do usuário |

### 5.2 Não funcionais

- **1 processo no servidor**: container único (bot + leitura de arquivo + SQLite); coleta fora, na máquina do operador (IP residencial + sessão assistida).
- **Permissões do bot no Discord (checklist T3/T5)**: Create Private Threads, Send Messages in Threads, Manage Threads, Embed Links, Read Message History (+ View Channel onde preciso). **Não** ligar o privileged intent Message Content — tudo é botão/select/modal.
- **Segredos**: token do bot e IDs só em `.env` no servidor (fora do repo, permissão restrita); sessão/perfil do CR **nunca** vai para o servidor nem para backup.
- **Escrita atômica** na publicação (arquivo temporário + rename) — mesmo padrão dos writers atuais do scraper.
- **Backup WAL seguro**: via `sqlite3 .backup` / API de backup do Python — nunca `cp` do `.db` solto com escrita concorrente.
- **Shutdown limpo**: tratar SIGINT/SIGTERM fechando a conexão SQLite (sem corromper o WAL); `restart: unless-stopped` + healthcheck no container.
- **Deploy**: Dockerfile `python:3.12-slim`, volumes `:ro` (prateleira) e `:rw` (SQLite), backup diário do `.db` via `.backup`.
- **Determinismo/testabilidade**: lógica de débito, loader e índice testável sem Discord (fakes); nenhum post/submit real nos testes.

## 6. Alternativas e escolha

| Critério | A. Híbrido (escolhida) | B. Tudo na VPS (fetcher lá) | C. API + workers + Postgres/Redis |
|---|---|---|---|
| Tempo até o bot rodar | **Rápido**: zero mudança no coletor que funciona | Lento: provar login headless Linux + anti-bot | Lento: 4 serviços + fila antes da 1ª consulta |
| Risco sessão/IP | Nulo no servidor (sem sessão CR lá) | Alto (fingerprint datacenter [H]) | Alto (idem B) |
| Manutenção | Operador já opera o tick local; servidor é 1 container | Modo de falha novo e opaco | Superfície operacional grande p/ dezenas de usuários [H] |
| Custo | VPS mínima + sync | + proxy residencial recorrente [H] | + Redis/Postgres gerenciados |

**Escolha: A** (elicitação interna + chat do Gemini convergiram). B só volta com prova; C é YAGNI até existir cliente web.

## 7. Solução escolhida

### 7.1 Stack

| Camada | Tecnologia | Papel |
|---|---|---|
| Deploy | **Coolify** em VPS Linux + **Docker** (1 container) | Painel, build, restart, logs |
| Runtime | **Python 3.12-slim** | Processo único do bot |
| Bot | **discord.py** | Painel persistente, select/modal, threads privadas, embeds |
| Banco | **SQLite WAL** (arquivo único, volume `:rw`) | Créditos/pagamentos/logs com débito atômico |
| Dados | **Prateleira read-only** (volume `:ro`) via **OpenSSH/SCP nativo do Windows** | `atual.json` + `campanha.yaml` publicados pelo Windows |
| Coleta (fora do servidor) | Clippia scraper atual + `sync.py` + `heartbeat.json` | Tick existente intocado; sync publica e sinaliza saúde |
| Pagamento MVP | **Cripto manual** (USDT/USDC rede barata) + aprovação do operador | Gateway automático só com volume |
| Ops | Backup diário do `.db` via `.backup`; segredos em `.env`; SIGTERM limpo | Recuperação simples |

### 7.2 Layout proposto (a confirmar na implementação)

```
app/factories/scraper/server/
  bot.py        # painel #buy, select/modal, thread privada, paginação, canal do operador
  db.py         # SQLite WAL: users(thread_id)/payments/queries_log, débito atômico, aprovação idempotente
  shelf.py      # loader defensivo da cópia :ro -> índice em memória por slug
  sync.py       # roda no Windows: publica prateleira via SCP (atômico, heartbeat por último)
  Dockerfile
settings: variáveis só via .env do servidor (DISCORD_TOKEN, ids de canal/cargo, caminho da prateleira)
```

### 7.3 Contratos

`heartbeat.json` (exemplo):
```json
{"ts": "2026-12-29T18:00:00Z", "browser_ok": true, "total_campanhas": 57}
```

Índice do bot (derivado, nunca escrito pelo bot): por slug → `{titulo, clips_count, top_clips[], warnings[], captured_at}` a partir de `atual.json`/`campanha.yaml` publicados. A chave exata de timestamp do `atual.json` real é **[H]** a confirmar na primeira tarefa de implementação (leitura dirigida do arquivo, sem supor).

### 7.4 Fluxos

1. **Consulta grátis/paga**: painel → select de campanha (clips ≥1) → thread privada → embed paginado. Débito só com clips ≥1 (RF6); grátis = 3 completas com links (RF7/Q5 resolvida).
2. **Compra**: painel → select de pacote → endereço/QR → [Já paguei] → modal tx-hash → canal do operador → operador confere no explorer e clica [Aprovar] (idempotente, RF4) → crédito lançado, confirmação na thread/DM.
3. **Saúde**: `sync.py` publica após o tick/atualização da prateleira, heartbeat por último; heartbeat >3h ou `browser_ok=false` → banner "coleta pausada" no painel + alerta no canal do operador.

### 7.5 Plano de implementação (ordem — bot visível antes do deploy)

| # | Entrega | Esforço | Aceite |
|---|---|---|---|
| T1 | `shelf.py`: loader defensivo + índice (confirmar schema real do `atual.json`) | P | Testes com fixtures reais/anonimizadas; JSON inválido não derruba |
| T2 | `db.py`: schema WAL + débito atômico + `tx_hash UNIQUE` + aprovação idempotente | P | Testes de race/replay/clips=0/duplo-clique |
| T3 | `bot.py` rodando **local** (guild de teste, permissões §5.2): painel, select, thread, compra manual | M | Usuário vê e usa o painel no Discord |
| T4 | `sync.py` (SCP) + heartbeat + banner/alerta de stale | P | Matar o tick local → banner/alerta disparam |
| T5 | Dockerfile/compose + subir no Coolify + backup `.backup` + SIGTERM/healthcheck | P | Restart do container mantém botões vivos ("This interaction failed" = reprovado) |

## 8. Métricas de sucesso

| Métrica | Alvo | Fase |
|---|---|---|
| Painel responde à 1ª consulta real | Sim, no guild de teste local | T3 |
| Débito indevido (0 clips/erro/race/replay) | 0 casos nos testes | T2/T3 |
| Crédito em dobro por duplo clique/reenvio | 0 casos (aprovação idempotente) | T2 |
| Botões sobrevivem ao restart do container | Sim (Persistent Views registradas) | T5 |
| Heartbeat parado >3h gera aviso visível | Banner + alerta ao operador | T4 |
| Consulta prometendo "top 10" | Nunca (selo + avisos do snapshot) | T3 |

## 9. Riscos (S e P de 1 a 5)

| # | Risco | S | P | S×P | Mitigação | Status (V/H) |
|---|---|---|---|---|---|---|
| R1 | Sessão CR expira / máquina dorme → prateleira congela calada | 4 | 4 | 16 | heartbeat + dead-man's switch do coletor + banner (RF10) | [V] degradação atual |
| R2 | Tx-hash falso/reciclado/token fake no fluxo manual | 4 | 3 | 12 | `UNIQUE`, aprovação manual com checagem on-chain (rede+contrato+valor) (RF4/RF5) | [H] nada implementado ainda |
| R3 | Farm das 3 grátis com contas alt | 3 | 4 | 12 | Trava só nas grátis (idade/cargo) + cooldown (RF5/RF7) | [H] |
| R4 | Payload do CR muda (chave renomeada/`clips: null`) | 4 | 2 | 8 | Loader defensivo: ignora snapshot ruim, mantém anterior, alerta (RF9) | [V] payload já imperfeito (P1) |
| R5 | Limites do Discord quebram a UX (25/select; threads; restart) | 3 | 3 | 9 | Select paginado, `thread_id` salvo + reuso/archive, Persistent Views (RF1–RF3, RF5) | [V] regras da API citadas na elicitação; thread_id = correção Gemini |
| R6 | Manual de cripto vira gargalo de suporte | 3 | 3 | 9 | SLA explícito no modal ("aprovação em até Xh/ou horário de operação"); gatilho ~10–15 vendas/semana p/ gateway | [H] |
| R7 | Link de campanha fora da prateleira frustra o usuário | 3 | 4 | 12 | Select com clips ≥1 é o caminho principal; modal secundário sem promessa (RF2) | [V] tetos do tick (P2) |
| R8 | Duplo clique/reenvio na aprovação credita em dobro | 4 | 2 | 8 | UPDATE idempotente por `status='pending'` + botão desabilitado (RF4) | [H] correção Gemini, a testar em T2 |

## 10. Decisões e alternativas descartadas

| # | Decisão | Descartado | Por quê |
|---|---|---|---|
| D1 | Botões + select + modal (painel fixo), não slash | Comandos `/buscar` etc. como UX principal | Fricção p/ clipper; decisão do usuário 2026-12-29 |
| D2 | 1 canal público de compra (`#buy`) + thread privada por usuário + canal privado do operador (`#operator-logs`) — nomes EN (D17) | Tudo no canal público / só DM | Público polui e vaza resultado pago; só DM tem descoberta pior |
| D3 | Não debita **só** com `clips_count==0`/erro; `episodes_missing` é aviso | Não debitar com `episodes_missing` (elicitação interna) | 29/62 sem episodes = ~47% do catálogo grátis de graça (correção do Gemini aceita) |
| D4 | Dead-man's switch no **heartbeat do coletor** >3h | Alerta por snapshot de campanha >3h | Com teto de 30 refresh/h, campanha normal passa de 3h → spam de alerta |
| D5 | Coletor no Windows, servidor read-only **(confirmada e detalhada em D25/§14: PROD-coleta só com critério de virada; nunca cookie da conta pessoal fora do perfil local)** | Fetcher na VPS | §6: risco/tempo/custo sem prova de login headless |
| D6 | SQLite WAL 1 arquivo (+ backup via `.backup`) | Postgres (+Redis); `cp` do `.db` | 1 processo, 62 campanhas; `cp` em WAL pode copiar inconsistente (Gemini) |
| D7 | Cripto manual c/ aprovação em 1 clique do operador | Gateway automático já no MVP; Stripe | Volume inicial desconhecido [H]; gatilho definido (R6) |
| D8 | Produção do PRD em 2 agentes: repo escreve, Gemini critica (1 rodada) | Gemini escreve; docs paralelos | Decisão do usuário 2026-12-29 (ver cabeçalho) |
| D9 | 3 grátis **completas com links** (decisão do usuário na Q5) | Preview sem links consumindo crédito (v1) ou preview ilimitado destravado por crédito | Gemini: misturar preview+crédito cria atrito; completo prova valor e converte (trava anti-farm compensa) |
| D10 | Sync via OpenSSH/SCP nativo do Windows, usuário restrito na VPS, heartbeat por último | rsync genérico/WSL; chave SSH ampla | Windows sem rsync nativo; menor superfície no PC de uso diário (Gemini) |
| D11 | `users.thread_id` + aprovação idempotente por status | Estado só em memória; aprovar sem trava | Restart/archive quebraria reuso; duplo clique = crédito duplicado (Gemini) |

| D12 | **Core puro + 4 portas** (`ShelfStore`, `LedgerStore`, `DiscordOut`, `Clock`), entrada normalizada `InteractionIntent` (`desacoplamento.md` §3) | Core misturado ao transporte (Gateway **ou** HTTP) | Gateway e HTTP/REST têm tempos de resposta e affordances diferentes; misturar = reescrever metade na troca de runtime (Gemini) |
| D13 | Publicador gera **`index.json` pré-calculado**; Select lê 1 objeto, detalhe lê o snapshot sob demanda | Servidor listar/ler todos os `atual.json` por clique | Em Workers/R2 estoura subrequests; em FS é desperdício (Gemini) |
| D14 | `approve:{payment_id}` curto; tx_hash só no banco/log | `approve:{tx_hash}` (v2 anterior, ≤100 chars raspando) | tx de 66 chars + prefixos futuros quebram o limite de custom_id (Gemini) |
| D15 | **Runtime ativo pendente (Q6)** — fechar contrato C1–C3 antes de retomar; TS/`/server` pausado parcial não é caminho canônico até lá | Continuar os dois runtimes pela metade | Um runtime ativo por vez (Gemini); Python já está testado, TS nem conectou |

| D16 | **14 camadas transversais separadas, mesmo mock/sem uso inicial** (Dados, Avisos, Log, Fila, Mensagens + Config, Erros, Validação, Cache, Retry/Idempotência, Guard, i18n, Codec, Scheduler — `desacoplamento.md` §3A) | Cortar camada "não usada ainda" por minimalismo | Decisão do usuário (2026-12-29): absolutamente tudo separado em camadas; adapter default é mock/inline, contrato é o que vale |

| D17 | **Produto completamente em inglês** (decisão do usuário, 2026-12-29): painel/botões/selects/modais/embeds, Avisos, canal do operador, erros ao usuário e SLA (com fuso UTC explícito) — tudo EN via i18n locale único `en` (`t(key, params, locale="en")`, sem pt-BR/fallback); eventos de domínio renomeados EN (`QueryCompleted`, `PaymentRegistered/Approved`, `PublishCompleted`); datas ISO UTC/"Updated Xh ago", números `$5.00`/`1,250 views`. Docs internos e prosa do PRD seguem PT (fora do produto) | pt-BR default, bilíngue PT/EN no lançamento | Público é clipper gringo e a regra comum da campanha já exige texto de tela em inglês; locale único EN mantém a camada i18n sem custo de tradução agora |

| D18 | **Subdesacoplamento por interface segregation** (`desacoplamento.md` §3B): ports grandes viram pequenas (`Index/Snapshot/HeartbeatReader`, `User/Credits/Payment/Thread/AuditStore`, `Responder/ModalSender/Sender/Editor/ThreadOps/InteractionVerifier`, `InstantClock`), core em `IntentParser→Router→Policy→Handlers→ViewModelMapper→Builders`, grafo DAG em 8 níveis anti-ciclo (Cache invalida via Subscription `PublishCompleted`, nunca via Publicador); mocks explícitos p/ AuditStore/Webhook/DLQ/Cache/Flags | Ports monolíticas do §7.2 v1; micro-fragmentação sem fronteira (ApprovalPolicy/Producer/ErrorCodes/MissingKeyPolicy separados) | Decisão do usuário (2026-12-29) + crítica do Gemini: fronteira real por subunidade, fundir o resto |

| D19 | **Extensão Telegram preparada, não implementada** (`desacoplamento.md` §9.1, discutido com Gemini): pré-requisitos = `accounts`+`platform_identities` (saldo unificável), prefixo `platform:` em cache/rate/cooldown/eventos/jobs, Codec ≤64B ou `ShortRefCodec`, `AccountSignalsProvider` (idade `null` no Telegram), `OperatorInboxPort`, `ConversationSessionStore`, DM-only p/ pago | Chave composta direta nas tabelas de saldo; `first_seen_at` como prova de idade | Composite impediria unificar saldo depois; first_seen é farmável em 15 dias |
| D20 | **Troca futura do scraper por ScraperAPI confinada à Coleta** (§9.2): `CollectorSourcePort` semântico + `ResponseNormalizer` com golden tests, `CostQuotaGuard`+`SourceCircuitBreaker`, flag `COLLECTOR_SOURCE` em shadow antes de virar; **cookie da sessão principal nunca a terceiros** (só público/burner) | `fetch(url)` cru como porta; fallback automático browser→API paga; injetar cookie logado no ScraperAPI | Interceptação/DOM do Playwright não cabe em fetch genérico; fallback cego queima cota à noite |

| D21 | **Pontos cegos incorporados** (`desacoplamento.md` §10, rodada Gemini 2026-12-29): conta CR dedicada só-leitura (nunca a pessoal) + disclaimer not-affiliated; `SystemStatusPort` MaintenanceMode (pausa vendas offline); contador "X campaigns with clips" no `#buy` antes da compra; sync com credencial write-only `shelf/` + bucket privado; aprovação só p/ `OPERATOR_IDS` fixo fail-closed; `WatermarkPolicy`, `PartialPaymentPolicy`, `SuppressionList`, retenção e backup externo do `.db` | Tratar como detalhe pós-MVP | São os riscos que quebram operação/dinheiro depois do código pronto (ban, bus factor, cripto irreversível) |

| D22 | Modelo por campanha **aprovado (Q7 resolvida)**: fórum-vitrine truncado (sem URLs/handles) editado 1x/campanha + `CampaignUnlockStore` (1 crédito = unlock, revisita grátis, clips=0 não debita) + Refresh lazy como caminho feliz (push proativo desligado); grátis = **1 campanha completa**, entitlement pago **enquanto active, teto 30d** — `desacoplamento.md` §11 | Por consulta (RF6 atual) / fórum único completo por cargo | Discussão Gemini: híbrido certo p/ crédito avulso; fórum único só vence virando assinatura 7/30d; decisão do usuário 2026-12-29 |
| D23 | **Config desacoplada em 2 fontes** (`desacoplamento.md` §12): **YAML** de produto versionado (`server/config.yaml`: planos Starter $5/5 · Pro $10/12 · Elite $30/45, `free.unlocks=1`, entitlement `while_active` teto 30d, paginação/staleness/plataformas/SLA/flags/retenção) × **ENV** só de ambiente (segredos, IDs de guild/canal/cargo, carteira+rede, `SHELF_PUBLIC_BASE_URL`, `OPERATOR_IDS`); ENV sobrescreve só override operacional (`FREE_MIN_ACCOUNT_DAYS`/`FREE_REQUIRED_ROLE_ID`), preço/crédito nunca via ENV; boot fail-fast | Constantes hardcoded no código / tudo em ENV | Mudar plano/preço/grátis sem código nem deploy de segredo; segredo nunca no arquivo versionado; decisão do usuário 2026-12-29 |

Decisões delegadas ao builder (não ao usuário): nomes internos de arquivo/função, comandos exatos de SCP/backup, libs além de discord.py — registrar no PRD quando tomadas.

## 11. Perguntas em aberto (de verdade)

| # | Pergunta (só o usuário responde) | Por que muda o que construir |
|---|---|---|
| Q1 | Qual guild/canal de teste e quem cria o app do bot no Developer Portal (token só no `.env`)? | Sem isso T3 não roda nem local |
| Q2 | Carteira/endereço de recebimento + rede (ex.: USDT-TRC20/Polygon) e texto de SLA de aprovação manual | Texto do fluxo de compra (RF4) e do modal |
| Q3 | Confirmar se já existe VPS (Gemini afirma Contabo+Coolify rodando — não verificado no repo) ou é contratação nova | T5: só compose+env vs. setup completo |
| Q4 | IDs/nomes finais dos canais (`#buy`, `#operator-logs`) e cargo de verificação p/ grátis | Config do bot — builder preenche no `.env`, mas o desenho dos canais é do usuário |
| Q5 | ~~Grátis: completas ou preview?~~ **RESOLVIDA (2026-12-29): 3 completas com links** | RF7/D9 ✅ |
| Q6 | **Runtime ativo após o contrato desacoplado (C1–C3)**: (a) terminar Python/VPS-Coolify p/ validar venda primeiro [recomendação do Gemini] ou (b) retomar TS/Cloudflare Workers (`/server` pausado) sobre o mesmo core/contrato? | D15: onde vai o próximo esforço de implementação; usuário analisa `desacoplamento.md` com as funções (§3) |
| Q7 | **Modelo por campanha (§11 do desacoplamento)**: aprovar híbrido (vitrine fórum + unlock 1 crédito/campanha + refresh lazy)? E o ajuste econômico do Gemini: grátis 3→1 campanha completa e entitlement só enquanto active (teto ~30d) em vez de vitalício? | D22/RF6: substitui cobrança por consulta; muda nº de grátis (D9) e duração do acesso — **RESOLVIDA 2026-12-29 (aprovar híbrido c/ ajuste; ver D22)** |
| D24 | **Segundo produto: Editor Pack $5** (`desacoplamento.md` §13, discussão Gemini 2026-12-29): `kind one_time_download` separado dos créditos — `products[]` no `config.yaml`, `product_entitlements` PK composta, `payments` generalizado (`item_kind/item_id`, trava de idempotência intacta), entrega por link assinado 24h do bucket privado separado (re-download livre), licença como texto na thread (sem zip por usuário no Workers), bônus automático ao aprovar **Elite** (`included_in_plans`), botão no `#buy` sem 2º fórum; só assets royalty-free/licença comercial | Virar 4º plano/bônus-only / zip personalizado / tabela `orders` | Entitlement binário ≠ saldo fungível; zip por usuário estoura Workers; Elite ganha valor percebido sem custo marginal |
| D25 | **Coleta LOCAL no MVP, PROD só na escala** (`desacoplamento.md` §14 + overhead ScraperAPI no §9.2, rodada Gemini 2026-12-29): scraper roda no Windows (perfil dedicado + login manual headed) e publica no R2; servidor TS só lê. PROD-coleta = VPS+Chromium (gatilho: receita recorrente paga com folga ou SLA <1h 24/7). ScraperAPI **não** entra p/ sessão autenticada (exige enviar cookie/token a terceiro, sessão efêmera ≠ perfil persistido; no teto ~38k ops/mês: $49 seco / $149–299 render / $250–500+ proxy vs $0 local) — só voltaria se endpoints ficarem públicos, com `CostQuotaGuard`+circuit breaker+shadow. Proibido: cookie da conta pessoal p/ VPS/terceiro, sessão em 2 IPs, perfil em Git/bucket público | SUBIR Chromium+cookie p/ VPS agora / ScraperAPI já | IP datacenter dispara WAF/ban na API logada; login local resolve em segundos; custo always-on/por-request sem demanda provada |
| D26 | **Tudo no ecossistema Cloudflare via Wrangler, staging × prod** (`desacoplamento.md` §15): Worker+D1+R2(shelf+products) 100% Cloudflare com `[env.staging]` (bindings/IDs/segredos por ambiente; produto só no `config.yaml`, igual nos dois) — coleta Windows (§14) só publica no R2 via credencial write-only, nunca roda em Worker | Misturar VPS/DB próprio no caminho do bot / staging=prod | Um único painel/CLI p/ deploy, migrations e segredos; staging valida no Discord de teste sem tocar saldo real |

## 12. Registro de implementação (2026-12-29)

| Data | O que entrou | Onde |
|---|---|---|
| 2026-12-29 | **Subrepo `clippia-bot`** criado (privado, `server/` aninhado com `.git` próprio; repo principal ignora `/server/` via `.gitignore` raiz) com core TS desacoplado: codec v1 ≤64B, catálogo de avisos + `mapNotices`, i18n EN, handlers unlock/refresh/fórum, portas pequenas, adapters em memória (ledger/unlocks/fórum/entitlements/delivery fake), `db.ts` D1, `discord.ts` REST/builders | `matheusmaiberg/clippia-bot` commit `ec53030` |
| 2026-12-29 | **Config desacoplada** (§12): `config.yaml` (planos Starter $5/5, Pro $10/12, Elite $30/45; `free.unlocks=1`; entitlement `while_active` teto 30d) × ENV de ambiente; precedência ENV>YAML só p/ override operacional; boot fail-fast | `server/src/core/config.ts`, `server/src/config/bundled.ts` |
| 2026-12-29 | **Aperto de tipagem das ENVs**: `role_env` validado no YAML (formato `^[A-Z][A-Z0-9_]*$` + unicidade entre planos) e leitura via `DeploymentEnv` com getters nomeados — cast mapa→tipado confinado no adaptador de entrada, zero índice por string no core | commit `771f89e` (testes: 15 verdes) |
| 2026-12-29 | **Migração npm → pnpm** (padrão do projeto): `pnpm-lock.yaml` pinado (`packageManager pnpm@10.28.2`), `package-lock.json` removido, `onlyBuiltDependencies [esbuild, workerd]` | commit `05c2cef` |
| 2026-12-29 | **Wrangler staging × prod** (§15): `[env.staging]` com bindings/IDs próprios; produto idêntico nos dois ambientes | `server/wrangler.toml` |
| 2026-12-29 | **Editor Pack** (§13): `products[]` no YAML, `product_entitlements` (migration `0003`), `payments.item_kind/item_id`, portas `ProductCatalog`/`DeliveryPort`/`LicenseIssuer`, bundle via `included_in_plans` | `server/migrations/0003_products.sql`, `test/product.test.ts` |

**Pendente estrutural:** `src/index.ts` (entrypoint HTTP Interactions) — core implementado/testado offline; D1/R2 reais e segredos entram via `wrangler`/`secret put` do usuário (Q1/Q2/Q4).
