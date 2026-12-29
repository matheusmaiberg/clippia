# 25 — Bot Discord e servidor de consulta (read-only sobre a prateleira)

**Status:** aprovado (2026-12-29) — PRD em `docs/prds/bot-discord/prd.md` (v2 reconciliado após crítica do Gemini; Q5 resolvida: 3 grátis completas com links). T1–T3 implementados e testados (`app/factories/scraper/server/{shelf,db,bot}.py`, branch `feat/bot-discord-mvp`): `--check` local lê a prateleira real (59 campanhas, 47 com clips em 2026-12-29), 9 testes verdes. Pendentes: conexão real ao Discord (token/guild/carteira do usuário, Q1/Q2), T4 (sync/heartbeat) e T5 (Docker/Coolify). **Arquitetura desacoplada completa** (core puro + portas `ShelfStore/LedgerStore/DiscordOut/Clock`, contrato `index.json`, `payment_id` curto, **14 camadas transversais** Dados/Avisos/Log/Fila/Mensagens/Config/Erros/Validação/Cache/Retry/Guard/i18n/Codec/Scheduler — §3A, mesmo mocks sem uso inicial) em análise: `docs/prds/bot-discord/desacoplamento.md`; porta TS/Cloudflare (`/server`) pausada parcial até a decisão de runtime (Q6 do PRD).

**Dono/relacionamento:** tema novo de distribuição/serving. A coleta continua toda no donos existentes — `22-scraper-e-descoberta-de-campanha.md` (bootstrap/scrape) e `23-manual-operacional-agente.md` §1 (collect/decide/promote/project, tick, sessão). Este doc cobre só o que vai **da prateleira publicada para o Discord**; não muda contrato do scraper.

## Desenho (resumo factual)

- **Coleta (intacta, Windows):** o tick do scraper segue como está (`settings/scraper.yaml`: tetos 10 novas/20 detalhes/30 refresh, stale 3h, perfil em `data/browser-profile`) escrevendo a prateleira local `data/campaigns/<slug>/` (`campanha.yaml` + `.clippia/scraper/atual.json` + snapshots).
- **Publicação:** `sync.py` roda no Windows e copia **só** `atual.json` + `campanha.yaml` para a VPS via OpenSSH/SCP nativo do Windows, com troca atômica (temporário + rename), para usuário restrito que só grava na pasta de publish. `heartbeat.json` `{ts, browser_ok, total_campanhas}` é atualizado **por último**, só após todos os `atual.json` publicados.
- **Servidor (1 processo):** VPS Linux com Coolify gerindo **1 container Docker** `python:3.12-slim` (discord.py + SQLite WAL). Prateleira montada **`:ro`**; banco em volume **`:rw`**. O servidor nunca roda fetcher, nunca guarda sessão/perfil do CR e nunca escreve na prateleira.
- **Leitura:** `shelf.py` constrói índice em memória por slug a partir da cópia `:ro` (loader defensivo: JSON inválido/campo ausente → ignora snapshot, mantém anterior, alerta no canal do operador). Busca sempre por slug/id no índice — nunca montar path com input do usuário.
- **Bot:** painel fixo no `#comprar` (Persistent Views, custom_id fixo, registrados no `setup_hook`); select paginado (≤25/página) de campanhas com clips ≥1; resultado em thread privada do usuário (`users.thread_id` salvo no SQLite, auto-archive 24–48h) com paginação (estado no custom_id) e select de plataforma; canal privado do operador para alertas e aprovação de pagamentos. Permissões mínimas: Create Private Threads, Send Messages in Threads, Manage Threads, Embed Links, Read Message History — **sem** privileged intent Message Content.
- **Dinheiro:** SQLite WAL (`users`, `payments` com `tx_hash UNIQUE`, `queries_log`); débito atômico condicional; aprovação de pagamento idempotente (`UPDATE ... WHERE status='pending'`); cripto **manual** (USDT/USDC rede barata) com o operador aprovando em 1 clique após checagem on-chain — o bot não credita sozinho no MVP.

## Regras que o servidor deve ao dado (herdadas da medição real)

- Payload do CR é imperfeito (medido 2026-12-29, 62 `atual.json`: 1 com 10 clips, 12 com zero, 49 aviso top10 indisponível, 29 `episodes_missing`, 28 `hashtags_missing`): o bot mostra clips disponíveis + "atualizada há Xh" + avisos do snapshot; **nunca** promete "top 10".
- Débito só com `clips_count ≥ 1`; zero/erro de leitura não debita; `episodes_missing`/`hashtags_missing` são aviso, não isenção.
- Dead-man's switch é do **coletor** (heartbeat >3h/`browser_ok=false` → banner + alerta ao operador); stale por campanha é só selo no card.

## Ops

- Segredos só em `.env` no servidor (token do bot, IDs de canal/cargo); perfil do CR nunca sai da máquina do operador.
- Backup do SQLite via `.backup` (nunca `cp` solto em WAL); `restart: unless-stopped`; SIGINT/SIGTERM fecham o SQLite limpo; healthcheck no container.
- Teste de fogo obrigatório pós-deploy: reiniciar o container e clicar no painel (botão quebrado pós-restart = reprovado).

## Fora deste tema (YAGNI no PRD §3)

Fetcher na VPS/proxies, gateway cripto automático, Stripe, Postgres/Redis/fila, API REST/dashboard, coleta sob demanda por link colado, reescrita do monolito do scraper.

## Arquivos previstos (confirmar na implementação)

`app/factories/scraper/server/` (`bot.py`, `db.py`, `shelf.py`, `sync.py`, `Dockerfile`) — desenho detalhado, regras e aceite no PRD `bot-discord` (§§5/7/9).
