# Plano de implementação — Studio Frontend

**PRD:** `docs/prds/studio-frontend/prd.md` · **Gates:** `docs/prds/studio-frontend/gates.md`
**Regra de execução:** o Opus planeja e revisa (só leitura); o Sonnet executa. Uma fase = um commit (ou poucos), com testes verdes e gate aprovado antes da próxima. Depois de fase que toca código: `graphify update .`.
**Estimativa relativa:** P (≤ meia sessão), M (1 sessão), G (2+ sessões).
<!-- Marque as fases: [dados do usuário] quando movem arquivos em Cortes\; [muda comportamento] quando mudam saída/validação de algo existente. -->

Ordem fixada pelas decisões D1–D5: o adaptador live (F1) e o `decide` (F2) são backend do scraper e vêm **antes** da tela completa; a tela nasce read-only honesta (F3) e só liga escrita depois (F4). Nenhuma fase escreve em `bruto/`/`.llc`; nenhuma fase roda `clip-review`/`gatilhos-approve` (só o usuário, fora do app).

## Linha do tempo e dependências

| Ordem | Fase | Depende de | Pode correr junto com |
|---|---|---|---|
| 0 | F0 spike Tauri 2/Rust + ponte pro CLI Python | — | — |
| 1 | F1 adaptador live Edge pareado (`BrowserProvider`) | F0 (só p/ saber como a UI o invocará) | F2 |
| 2 | F2 comando `decide` mínimo | — | F1 |
| 3 | F3 primeira tela read-only completa (estados + Refresh dry-run→confirm) | F0; F1 p/ o caminho live (sem F1, só degradação honesta) | — |
| 4 | F4 ligações Approve/Reject/Brief/Open folder | F2, F3 | — |
| 5 | F5 hardening (stale/warnings/lock/sessão) | F1, F3, F4 | — |

F1 e F2 são trilhas de backend independentes (arquivos diferentes: adaptador novo × `cli.py`/`shelf.py`) e podem correr em paralelo. F3 não começa antes do registro do spike F0 — ponte UI→backend não provada é o erro mais caro deste projeto (E4). F4 espera F2 porque botão sem backend é o defeito E2.

---

## F0 — Spike: casca desktop + ponte pro CLI Python · M · Sonnet
Entregáveis:
- Protótipo descartável (não é a tela do produto): janela abrindo, sidebar vazia, um botão que spawna `clippia scraper tick --dry-run` e imprime a saída; leitura de um `runs/*.json` fixture e de um `index.yaml` fixture renderizando contadores/nomes crus.
- Registro do spike da ponte Rust contra os critérios §6.1 do PRD, incluindo tempo gasto; casca fixada em Tauri 2/Rust (D4, 2026-12-14, sem fallback Electron): se o spawn/streaming ou o empacotamento do `clippia` estourar a caixa (≤2 sessões), reduzir o escopo da ponte (allowlist mínima) registrando a redução — nunca trocar de casca.
- Layout de pasta do app no repo decidido (fecha Q1 do PRD).

Arquivos: pasta nova do app desktop (nome decidido aqui, p. ex. `app/studio/` ou `desktop/` — Q1); nenhum arquivo existente tocado.
Testes: abrir o protótipo, rodar o dry-run pelo botão, conferir contadores na tela; `clippia test` intocado (regressão zero).
Rollback: apagar a pasta do protótipo; repo volta ao estado anterior.
NÃO fazer: construir a tela real; escrever servidor HTTP local; embutir Python dentro do binário sem provar o spawn via `clippia` instalado.
Gate: G0.

## F1 — Adaptador live do Edge pareado atrás de `BrowserProvider` · G · Sonnet · [muda comportamento]
Entregáveis:
- Adaptador concreto implementando `BrowserProvider` **[V]** `app/scraper/ports.py:12` (`navigate`, `inner_text`, `links`, `wait_for`, `html`, `fetch_json`, `wait_for_text`) dirigindo o Edge **pareado do usuário** com a sessão já logada por ele; nunca importar cookie, nunca pedir senha.
- Fiação em `cmd_tick` **[V]** `app/factories/scraper/cli.py:716`: o caminho normal (sem injeção de teste) passa a construir o adaptador; falhas de sessão viram os códigos nomeados que o tick já trata (`skipped_browser_unavailable`, `coleta_falhou:<id>:<code>`, `discover_indisponivel`).
- Smoke manual documentado: com Edge pareado, `clippia scraper tick` descobre/filtra RF20 e cria/atualiza pastas sob `roots.prateleira` (**[V]** `settings/paths.yaml:16`); sem Edge pareado, sai `skipped_browser_unavailable` com manutenção local.

Arquivos: adaptador novo sob `app/scraper/` (p. ex. `browser_edge.py` ao lado de `ports.py`); `app/scraper/sources/contentrewards.py` e `discover.py` **sem mudança de contrato** (só consomem a porta); `app/factories/scraper/cli.py` (fiação em `cmd_tick`); testes em `app/tests/` (padrão dos `test_scraper_*` existentes, com provider falso — nada de teste batendo na rede).
Testes: suíte scraper verde; tick `--dry-run` com provider falso = zero escrita (hash da árvore); tick sem provider continua `skipped_browser_unavailable` (comportamento atual preservado); smoke manual G1.
Rollback: desligar a construção do adaptador em `cmd_tick` (volta `provider=None`); pastas criadas pela coleta são dados da prateleira (não `Cortes/`), removíveis por pasta com confirmação.
NÃO fazer: login/senha/importação de cookie dentro do adaptador; retry cego em loop (a porta manda esperar por condição, `ports.py:27`); mudar RF20/dedupe do tick; escrever em `Cortes/`/`bruto/`.
Gate: G1 (inclui o gate humano "sessão Edge pareada pronta antes do live").

## F2 — Comando `decide` mínimo (D2) · P · Sonnet · [muda comportamento]
Entregáveis:
- `clippia scraper decide <external_id> aprovar|rejeitar [--destino tipo/influenciador/campanha]` escrevendo `decisao.yaml` da pasta na prateleira: cria via `garantir_decisao` **[V]** `app/scraper/shelf.py:159` se ausente; **idempotente** (mesma decisão = arquivo byte-idêntico, `decided_at` preservado); decisão nova atualiza `status`/`decided_at` e preserva os demais campos manuais (`destino`, `reason`); escrita atômica existente (`vault._atomic_write` **[V]** via writers).
- Validação de destino com as mesmas regras de segmento do promote (sem `/\../`-equivalentes) reutilizando o padrão de `cli.py` `_segmento_destino`.
- `--dry-run` do `decide`: mostra o que mudaria, zero escrita.

Arquivos: `app/factories/scraper/cli.py` (novo `cmd_decide` + registro no parser de `scraper`); escrita em `app/scraper/shelf.py` ao lado de `garantir_decisao` (ou writer novo em `app/scraper/writers/` se ficar grande); testes novos `app/tests/test_scraper_decide.py`.
Testes: idempotência por sha1 (2× = idêntico); troca aprovar→rejeitar preserva `destino`; pasta inexistente = erro nomeado, zero escrita; dry-run zero escrita; suíte verde.
Rollback: remover o subcomando; `decisao.yaml` escritos continuam válidos (formato não muda).
NÃO fazer: a UI escrever YAML direto; tocar `status` de pasta promovida; implementar purge/promote novo (já existem **[V]** `writers/promote.py`/`purge.py` — fora da UI v1 por D3).
Gate: G2.

## F3 — Primeira tela read-only completa + Refresh dry-run→confirm · G · Sonnet
Entregáveis:
- Casca (Tauri 2/Rust, ponte provada na F0) com sidebar 264px recolhível, tokens/Inter do PRD §7.1, toggle de tema, H1 de saudação (RF1/RF2/RF15).
- Leitura local de `index.yaml` + último `runs/*.json` (RF3); lista completa (RF4, selo de grupo, stale), chips RF20 de `settings/scraper.yaml` (RF5), pill de sessão com os 4 estados (RF6 — detecção pode nascer simples e ser endurecida na F5, nunca pedindo senha).
- Refresh now: dry-run → resumo → confirm → tick assíncrono (RF7/D5), com skeleton, empty state de estreia e erros nomeados sempre com próxima ação (RF8).
- TICK HISTORY na sidebar (RF13) e card de status + perfil mascarado no rodapé (RF2/RF18). Ações por linha **presentes mas inertes** nesta fase (Approve/Reject/Brief/Open folder/Promote), exceto Promote que nasce desabilitado p/ sempre na v1 (RF12).

Arquivos: pasta do app (F0); leitura da prateleira a partir de `roots.prateleira` resolvido por `clippia`paths (nenhum caminho hardcoded de `Cortes/`); nenhum arquivo de `app/scraper/` tocado.
Testes: checklist manual G3 com fixtures (vazio de estreia, card agrupado, lock fresco); dry-run zero escrita por hash; suíte do repo intocada (`clippia test`).
Rollback: descartar a pasta do app; backend não foi tocado.
NÃO fazer: ligar Approve/Promote; tick automático/agendador (D5); campo de senha; servidor local; tocar `website/`.
Gate: G3 (inclui aprovação visual do usuário da 1ª tela antes de F4).

## F4 — Ligações: Approve/Reject, Brief drawer, Open folder · M · Sonnet
Entregáveis:
- Approve/Reject chamam `clippia scraper decide` (F2) e atualizam o selo a partir de `decisao.yaml` relido (RF9). Rótulos "Approve campaign"/"Reject campaign" (E9).
- Drawer Brief (RF10) com "bloqueado até entrar" p/ materiais pré-join e estado nomeado sem brief.
- Open folder / Open shelf folder via Explorer (RF11). Promote continua desabilitado com tooltip "F11 pendente" (RF12/D3) — teste de não-spawn no clique.

Arquivos: pasta do app; nenhum backend novo (consome `decide` da F2 e `brief.txt` já escrito por `escrever_brief` **[V]** `app/scraper/shelf.py`).
Testes: ciclo aprovar→relê→selo muda; repetir aprovar = no-op (sha1); auditoria de spawns da sessão (RF17: nenhum `clip-review`/`gatilhos-approve`/`clip`/`render`/`post-send`); Promote sem spawn.
Rollback: desligar as ligações (volta ao estado inerte da F3); `decisao.yaml` escritos são estado válido do usuário, não se desfaz sozinho.
NÃO fazer: escrever `decisao.yaml` pela UI; ligar Promote; chamar qualquer comando de clipe/posting.
Gate: G4.

## F5 — Hardening: stale, warnings, lock, sessão · M · Sonnet
Entregáveis:
- `warnings[]` verbatim por linha/run (RF14/E7), `stale` destacado por idade vs `stale_after_hours` (E3/E6), `skipped_locked` com próxima ação e sem spinner eterno (RF7/RF8).
- Detecção de sessão endurecida (RF6/E5, fecha Q2): pill distingue pareado/sem sessão/vault travado/tick em execução por sinais locais nomeados, com handoff ("abrir Edge pareado", "destravar o Bitwarden") — nunca login embutido.
- Logs da UI limpos (RF18): nenhuma credencial/cookie/TOTP.

Arquivos: pasta do app; só se faltar um código nomeado no backend, ajuste mínimo em `app/scraper/tick.py`/`cli.py` com teste junto.
Testes: fixtures de lock fresco, run com `warnings`, sessão ausente, vault travado; grep de segredos = 0; suíte verde.
Rollback: ajustes de backend mínimos revertidos por commit; UI volta ao comportamento da F4.
NÃO fazer: engolir warning p/ "limpar" a tela; retry automático de sessão; pedir credencial "só desta vez".
Gate: G5.

---

## Resumo

| Fase | Tamanho | Executa | Toca dados do usuário? | Muda comportamento? | Gate |
|---|---|---|---|---|---|
| F0 spike casca+ponte | M | Sonnet | não | não | G0 |
| F1 adaptador live Edge | G | Sonnet | prateleira (`data/campaigns/`) | sim (tick passa a coletar) | G1 |
| F2 `decide` mínimo | P | Sonnet | prateleira (`decisao.yaml`) | sim (comando novo) | G2 |
| F3 1ª tela read-only + Refresh | G | Sonnet | não (só leitura + dry-run) | não | G3 |
| F4 ligações decide/brief/folder | M | Sonnet | prateleira (`decisao.yaml` via backend) | não (consome F2) | G4 |
| F5 hardening | M | Sonnet | não | não | G5 |

Fora do plano, de propósito: Promote/Purge na UI (D3 — backend já existe, tela futura), agendador de tick (D5), telas Clips/Effects/Settings além de entradas inertes, qualquer escrita em `Cortes/`/`bruto/`/`.llc`, servidor local, `website/`.
