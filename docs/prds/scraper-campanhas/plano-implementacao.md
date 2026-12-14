# Plano de implementação — Scraper de campanhas (`app/scraper/`)

**PRD:** `docs/prds/scraper-campanhas/prd.md` · **Gates:** `docs/prds/scraper-campanhas/gates.md`
**Regra de execução:** o Opus planeja e revisa (só leitura); o Sonnet executa. Uma fase = um commit (ou poucos), com testes verdes e gate aprovado antes da próxima. Depois de fase que toca código: `graphify update .`.
**Estimativa relativa:** P (≤ meia sessão), M (1 sessão), G (2+ sessões).

## Global Constraints (valem para todas as fases)

- Caminhos de saída só em `settings/*.yaml`; nenhuma flag muda diretório; comandos sempre `clippia <comando>`.
- `bruto/`/`content/` somente leitura por esta factory; escrita em `Cortes/` só nos stages previstos (F5 download opt-in, F11 promoção/expurgo) com o protocolo de dados do usuário.
- Dinheiro em centavos inteiros (`*_cents`), nunca float; JSON canônico determinístico (sort_keys) no vault.
- `app/scraper/` não importa `factories/*`; browser só pela porta `BrowserProvider` (v1 browse/Edge, D13); segredo só via `CredentialProvider` em memória — nunca em snapshot, log ou código.
- Escrita atômica (`.tmp` + rename); coleta educada: 1 aba, esperas por condição, handoff em bot-check/2FA, nunca retry em loop.
- `decisao.yaml` é do usuário: nenhum writer do automático o sobrescreve; o tick nunca baixa vídeo nem escreve em `Cortes/`.

## Review Focus (falhas que os testes de tarefa precisam pinar)

- Card agrupado (`?group&match`): números do grupo tratados como da campanha distorcem filtro/criação — fixture agrupada no teste da F10.
- Payload/status parcial rotula campanha viva como encerrada: purge exige 2 observações OK + mapeamento canônico (testes F2/F11).
- Sessão/browser indisponível no tick marca pasta como morta ou recria promovida: run `skipped` + dedupe `promovidas.jsonl` (testes F10/F11).
- Card pt-BR (`$1,25`, `$10,1K`) parseado errado derruba o piso de CPM do filtro: valores crus+normalizados com teste nos dois locales (F2/F10).
- `external_id` patológico (`../`, separadores) escapando da raiz da prateleira: validação de nome de pasta (F1 já tem `test_id_nao_pode_ser_caminho`; F10 repete na criação de pasta).
<!-- Marque as fases: [dados do usuário] quando movem arquivos em Cortes\; [muda comportamento] quando mudam saída/validação de algo existente. -->

## Linha do tempo e dependências

| Ordem | Fase | Depende de | Pode correr junto com |
|---|---|---|---|
| 1 | F0 rede de proteção + fixture golden | — | — |
| 2 | F1 ports, modelo `campaign/1`, vault | F0 | — |
| 3 | F2 collector CR (browse) + parser v1 | F1 | F8 (credenciais, após F1) |
| 4 | F3 writers (campanha.json/fontes) + projeções + CLI | F2 | — |
| 5 | F4 briefs (Google Doc) + parser de episódios | F1, F3 (vault/writers) | — |
| 6 | F6 canais Postiz sugeridos + arte do Windows | F3 | F4, F5 |
| 7 | F5 download YouTube/Drive [dados do usuário] | F4 | F6 |
| 8 | F9 envios/métricas (página Envios + print) | F2, F3 | F5, F6 |
| 9 | F7 Trilha B ICM (fatias até ~22 docs) | F0 (mapa) | qualquer fase (docs) |
| 10 | F10 prateleira `data/campaigns/` + tick horário (descobre+filtra+atualiza) (rev. 2) | F2, F3 | — |
| 11 | F11 promoção (mover) + expurgo/tombstone [dados do usuário] (rev. 2) | F10, F3 | — |

A fatia 1 da Trilha B (receitas → `arquitetura/19-…`) foi executada junto da criação deste PRD, como prova do mecanismo; o restante da F7 segue o mapa.

---

## F0 — Rede de proteção · P · Sonnet
Entregáveis: fixture golden da campanha Ryan Serhant (innerText/links/imagens coletados em 2026-12-14, sem segredos) em `app/tests/golden/scraper/`; leitura do `test_arquitetura` e exceção explícita para `app/scraper/` se necessário (Q6/R7); baseline verde de `indice_check.py` + `links.py --graph` registrada.
Arquivos: `app/tests/…`, `docs/planejamento/arquitetura/README.md` (catálogo vazio), `docs/planejamento/00_contexto/mapa-arquitetura.md`.
Rollback: apagar a fixture; nada de dados do usuário tocado.
Gate: G0.

## F1 — Ports, modelo e vault · M · Sonnet
Entregáveis: `ports.py` (BrowserProvider/Fetcher/PostizReader/CredentialProvider/CampaignLocator/SnapshotStore), `models.py` com o contrato `campaign/1` do §7.3, `vault.py` (snapshot imutável + `historico.jsonl` + `runs`, escrita atômica).
Arquivos: `app/scraper/{ports,models,vault}.py`.
Testes: round-trip do modelo; vault append-only (segundo snapshot não altera o primeiro); replay determinístico da fixture (mesmo `atual.json` ×2).
Rollback: remover `app/scraper/` (nada consumindo ainda).
Gate: G1.

## F2 — Collector Content Rewards + parser v1 · G · Sonnet
Entregáveis: `sources/contentrewards.py` sobre o `BrowserProvider` (adaptador browse para estudo/teste manual; sessão Edge logada, esperas por condição); `parse/` com números pt-BR/en, faixas, "até", Tier 1; coleta read-only da campanha-teste + 1 campanha não-participante para comparar materiais bloqueados; warnings de grupo/match e locale.
Arquivos: `app/scraper/sources/contentrewards.py`, `app/scraper/parse/…`, testes com a fixture.
Testes: parser offline contra a fixture (100% dos campos do exemplo §7.3); live read-only sem escrita fora do vault de teste.
Rollback: desligar o estágio; `atual.json` anterior continua válido.
Gate: G2.

## F3 — Writers de mescla + projeções + CLI · M · Sonnet [muda comportamento]
Entregáveis: `writers/campanha_json.py` (merge `hashtags_base`; `postiz` intocado), `writers/fontes.py` (merge por id de vídeo), `writers/regras_md.py` (`campanha.md` + `REGRAS.md` com guarda `Gerado:`/arquivo ao lado), registro do comando `clippia scraper` (dry-run por padrão no relatório de diff).
Arquivos: `app/scraper/writers/…`, `app/cli/…` (registro), testes de mescla idempotente.
Rollback: `--rollback` do run (diário com mapa inverso dos arquivos tocados); campanha-teste volta ao manual.
Gate: G3.

## F4 — Briefs externos + episódios · M · Sonnet
Entregáveis: `sources/gdoc.py` (export do Doc → texto no vault; spike do endpoint primeiro, R3), leitura de páginas de regras citadas, `parse/episodes.py` (YouTube/Drive a partir do brief) populando `episodes[]` com `origin`.
Arquivos: `app/scraper/sources/gdoc.py`, `app/scraper/parse/episodes.py`.
Testes: fixture do texto do brief da campanha-teste → `video_id 5nNJtvwZYPo` detectado; nenhum episódio inventado quando o texto não traz link (warning).
Rollback: desligar o estágio (episódios manuais do `fontes.yaml` continuam valendo).
Gate: G4.

## F5 — Download dos episódios · G · Sonnet [dados do usuário]
Entregáveis: `download/youtube.py` (porta do `download-episode`) e `download/drive.py`; stage opt-in `--download` com dry-run, skip se o arquivo já existe (sha1 registrado), diário por episódio.
Arquivos: `app/scraper/download/…`.
Rollback: `--rollback` apaga só arquivos criados pelo run (listados no diário); pré-existentes nunca entram no rollback.
Gate: G5 (inclui os 4 itens obrigatórios de migração do template).

## F6 — Canais Postiz sugeridos + arte do Windows · M · Sonnet
Entregáveis: leitura Postiz (grupos/integrações) via porta → `channels.suggested` no relatório (sem escrever `postiz` — Q5); `writers/windows_folder.py` (capa em `identidade/`, `folder.ico`, `desktop.ini` na raiz, desligável).
Arquivos: `app/scraper/writers/windows_folder.py`, estágio de canais no pipeline.
Testes: fixture Postiz (resposta gravada) → sugestão correta p/ a campanha-teste; ícone gerado abre e tem 256px.
Rollback: remover `folder.ico`/`desktop.ini`/`capa.*` listados no diário do run.
Gate: G6.

## F7 — Trilha B: desacoplar o monolito no ICM · G (fatia a fatia) · Sonnet
Entregáveis: pasta `docs/planejamento/arquitetura/` com ~22 documentos (`NN-<tema>.md` + `README.md`), um por tema do índice; cada fatia: conteúdo nasce na pasta, monolito vira ponteiro com o mesmo título, `architecture.indice.md` regenerado + checks no mesmo passo; ao final (mapa 100%), monolito físico → `docs/planejamento/_legacy/` e ponteiros por nome passam a apontar para a pasta.
Arquivos: `docs/planejamento/arquitetura/*.md`, `app/ARCHITECTURE.md` (ponteiros), `docs/planejamento/00_contexto/{mapa-arquitetura,architecture.indice}.md`, `AGENTS.md` raiz/`docs/planejamento/AGENTS.md` quando a fatia tocar referência direta.
Rollback: por fatia — restaurar a seção no monolito (o texto saiu íntegro) e remover o doc novo.
Gate: G7 (por fatia).

## F8 — Credenciais Bitwarden · M · Sonnet
Entregáveis: `credentials.py` — `CredentialProvider` com `BitwardenCliProvider` (`bw get item/totp`, sessão só no ambiente do processo) e fallback `HandoffProvider`; ids de item em config local (não versionada com valores); nenhum segredo em snapshot/run/relatório.
Arquivos: `app/scraper/credentials.py`, config em `settings/` só com ids/origem (sem valores).
Testes: fixture com segredo fake → grep nos artefatos = 0; vault travado → handoff sinalizado, 0 tentativas de login.
Rollback: desligar o provider (volta o login manual/handoff de hoje).
Gate: G8.

## F9 — Envios e métricas · G · Sonnet
Entregáveis: `sources/submissions.py` (página Envios do CR via BrowserProvider; extração do DOM e, se existir, do JSON embutido do gráfico); `envios.jsonl` + `metricas/<clip>.jsonl` com MVR/engajamento; intake de print (RF16) copiando para `cortes/C##/metricas/`; relatório por campanha (faltando print? MVR hit?).
Arquivos: `app/scraper/sources/submissions.py`, writers de jsonl, CLI `scraper metrics`.
Testes: fixture da página Envios (a inspecionar na fase) → linhas corretas; print de fixture → evidência arquivada + coleta `origin: print` sem OCR.
Rollback: apagar as linhas geradas do run (jsonl é append-only por run-id; rollback filtra por run).
Gate: G9.

## F10 — Prateleira + tick horário · G · Sonnet [muda comportamento]
Entregáveis: `roots.prateleira` em `settings/paths.yaml` + `settings/scraper.yaml` (buscas/filtros/limiares do §7.12.1) + `data/campaigns/` no `.gitignore`; layout por pasta RF18 (incl. `decisao.yaml` preservado); `sources/discover.py` (cards da listagem CR); estágios do tick (§7.12.2: cadeado, sessão, descoberta+dedupe tombstone, filtro RF20 com motivo, criação de pasta detalhe+brief+capa, refresh de candidatas, writers/index.py do RF21); comandos `clippia scraper tick [--dry-run]`; instrução manual de registro da tarefa horária do Windows no `app/scraper/README.md` (nada de auto-registro). Browser da v1 = adaptador browse/Edge (pré-condição aberta/pareada/logada, D13); adaptador standalone de perfil dedicado fica para fase futura própria, fora da F10. Spike inicial obrigatório: campos do payload do card sustentam o filtro sem detalhe? (senão vale o fallback RF20) e tolerância da sessão à cadência (R12).
Arquivos: `settings/{paths,scraper}.yaml`, `.gitignore`, `app/scraper/{tick.py,sources/discover.py,writers/index.py}`, registro em `app/cli/…`, fixtures de cards em `app/tests/golden/scraper/`.
Testes: tick sintético 2× (sem pasta duplicada, motivos de filtro estáveis); cadeado vivo pula; sessão indisponível = skipped sem tocar pastas; índice derivado == pastas vivas; 0 mp4 escrito em qualquer run.
Rollback: remover a tarefa do Windows + desligar o tick (pastas e config ficam inertes; reverter config é o rollback).
Gate: G10.

## F11 — Promoção (mover) + expurgo/tombstone · G · Sonnet [dados do usuário]
Entregáveis: `writers/promote.py` — `clippia scraper promote <external_id>` com o protocolo completo (dry-run, `--confirm <sha1>`, diário com mapa inverso, transformação §7.12.4, verificação sha1 pós-move, remoção da pasta da prateleira só após verificar); `purge.py` — validação de raiz/schema/id, gatilhos do §7.12.5 (rejeitada do usuário; encerrada em 2 observações OK), `descartadas.jsonl` e regra de ressurreição RF23; tick passa a aplicar os expurgos (respeitando `--dry-run`).
Arquivos: `app/scraper/writers/{promote,purge}.py`, integração no `tick.py` (F10), testes com pastas fixture sintéticas (nunca campanha real no teste).
Testes: promoção dry-run não escreve; confirm errado recusa; promote+rollback = árvore idêntica; purge recusa caminho fora da raiz e pasta `aprovada`; tombstone impede recriação no tick seguinte; ressurreição só com orçamento maior.
Rollback: promoção via diário (`--rollback`); expurgo é **irreversível por desenho** (D12) — mitigação é validação+dry-run+fixture, nunca restore automático.
Gate: G11.

---

## Resumo

| Fase | Tamanho | Executa | Toca dados do usuário? | Muda comportamento? | Gate |
|---|---|---|---|---|---|
| F0 | P | Sonnet | não | não | G0 |
| F1 | M | Sonnet | não | não | G1 |
| F2 | G | Sonnet | vault de teste | não | G2 |
| F3 | M | Sonnet | sim (mescla, com rollback) | sim | G3 |
| F4 | M | Sonnet | vault | não | G4 |
| F5 | G | Sonnet | sim, opt-in `--download` | sim | G5 |
| F6 | M | Sonnet | sim (ícone/capa) | não | G6 |
| F7 | G | Sonnet | não (docs) | não | G7 |
| F8 | M | Sonnet | não (segredo nunca grava) | não | G8 |
| F9 | G | Sonnet | sim (prints/jsonl) | não | G9 |
| F10 | G | Sonnet | sim (pastas na prateleira) | sim | G10 |
| F11 | G | Sonnet | sim (move p/ Cortes + expurgo) | sim | G11 |

Fora do plano, de propósito: login automático sem Bitwarden/handoff; postar; OCR de print; API oficial de plataforma; outras fontes além do CR; mover o monolito inteiro antes do mapa fechar (F7).
