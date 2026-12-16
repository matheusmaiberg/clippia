# Scraper desacoplado — F0 parcial + F1 + F2 (collector/parser CR)

Decisão D1 do PRD `docs/prds/scraper-campanhas/prd.md`: este pacote fica em
`app/scraper/`, fora de `factories/`, e depende de portas injetadas. Não importa
`factories/*`, `core.paths` ou CLI; o pacote `playwright` só é importado
(lazy) dentro do launcher do adaptador standalone (F12, abaixo) — importar o
módulo nunca exige o pacote instalado. O `CampaignLocator` é o
dono externo da resolução da campanha; o vault só escreve sob
`<campanha>/.clippia/scraper/`.

**Q6/R7:** `app/tests/test_arquitetura.py` foi lido nesta fase. O guarda atual
não enumera nem reprova pacotes top-level; suas regras de imports percorrem
`core/` e `factories/`. Portanto nenhuma exceção no guarda foi necessária ainda.
Se o guarda passar a impor a árvore, a exceção D1 deve ser explícita.

## O que é cada peça

- `models.py`: contrato `clippia/scraper/campaign/1`, dinheiro em centavos
  inteiros (`*_cents`) e JSON canônico (chaves ordenadas, sem espaços, UTF-8,
  sem `float`). A leitura aceita os nomes `*_usd` do exemplo do PRD §7.3 e os
  converte exatamente para centavos.
- `vault.py`: snapshots imutáveis, `atual.json`, histórico append-only e runs,
  todos publicados por escrita temporária + rename/link atômico.
- `parse/embedded.py`: extração offline de queries por âncora + brace-balance em
  janela limitada, com allowlist. Normaliza budget/payout/métricas dos formatos
  sintéticos do YAML e dos formatos reais (`configuration.budget`,
  `configuration.payoutModel`, `geoRates` e `terms`). Desde a F2 expõe também
  `normalize_queries(queries, *, warnings=None)` para reuso sobre queries já
  extraídas (mesma semântica de `parse_payload`).
- `parse/numbers.py`: parser puro de texto monetário pt-BR/en (detalhes abaixo).
- `parse/campaign.py`: normaliza queries extraídas + innerText/links para
  `models.Campaign` (`campaign/1`) com warnings nomeados.
- `sources/contentrewards.py`: `ContentRewardsCollector` sobre o
  `BrowserProvider` — monta a URL canônica por id, espera a condição, lê
  HTML/texto/links, extrai as queries, grava snapshot + `atual.json` +
  histórico no `SnapshotStore` injetado e devolve o resultado normalizado.
  Também lê a listagem discover em cards leves (sem criar `Campaign`).
  Com `fetcher=` opcional (F4), busca os briefs externos dos materiais
  (Doc → `origin="gdoc"`; página citada como regras → `origin="rules_page"`),
  extrai os episódios (`Campaign.episodes` com `file` planejado) e devolve
  os briefs em `CollectResult.briefs` (`FetchedBrief(origin, source_url,
  text, sha256)`, texto já sanitizado); o snapshot grava os mesmos briefs
  em `briefs[]` (padrão do `inner_text` completo). Falha de brief = warning
  `brief_fetch_failed:<host>` sem derrubar a coleta; brief sem nenhuma
  referência = `episodes_missing`. Sem `fetcher`, comportamento F2/F3 intacto.
- `sources/gdoc.py` + `sources/webtext.py` (F4): briefs externos pela porta
  `Fetcher` — export txt do Google Doc (`/document/d/<id>/export?format=txt`,
  sem auth p/ Doc compartilhado por link) e strip HTML→texto de página de
  regras (`html.parser`, ignora script/style/head, mantém href de link).
  Falha vira erro nomeado (`GdocUnavailable`/`WebtextUnavailable` com
  `code`), nunca texto inventado. A porta `Fetcher.get -> FetchResponse`
  já expunha fetch de URL/texto — nenhuma mudança de porta na F4.
- `parse/episodes.py` (F4): função pura texto→refs de episódio — YouTube
  (`watch?v=`/`youtu.be/`/`shorts/`, id de 11 chars sem truncar), arquivo
  Drive (`/file/d/<id>/`; pasta `/drive/folders/` excluída) e Dropbox
  `/scl/fi/<id>/<arquivo>` (`kind="dropbox"`, título do arquivo limpo).
  Dedupe `(kind, video_id)` na ordem do texto; `file` = `raw.mp4` no
  primeiro, `<video_id>.mp4` nos demais. Parâmetros token-like (`rlkey`,
  `st`, `si`, `ouid`) são removidos das URLs guardadas via
  `sanitize_url`/`sanitize_urls_in_text`. `parse_campaign` aceita
  `episodes=` opcional (comportamento F2/F3 sem o parâmetro).
- `writers/` (F3): mesclas cirúrgicas e idempotentes — `campanha_json.py`
  (união de `hashtags_base` em `.clippia/campanha.json`, sem tocar `postiz`),
  `fontes.py` (episódios novos em `documentos/fontes.yaml` por id de vídeo) e
  `regras_md.py` (projeções `campanha.md`/`REGRAS.md` com cabeçalho
  `Gerado: scraper campaign/1`; `REGRAS.md` curado sem o cabeçalho nunca é
  tocado — sai `REGRAS.scraper.md` + warning). Uso pela CLI:
  `clippia scraper project --campaign <alias> --snapshot <queries.json> [--dry-run]`
  (shim fino em `factories/scraper/cli.py`, que resolve a pasta via
  `Campaign.find` e roda `parse_campaign` + os 3 writers; `--dry-run` não
  escreve nada na campanha).
- `download/` (F5): porta `Downloader.download(ref, dest_tmp) ->
  DownloadResult(bytes, sha1)` em `ports.py` + adaptadores sem importar
  `factories/*` nem `core` — `youtube.py` (subprocesso `yt-dlp` injetável,
  formato mp4), `drive.py` (`uc?export=download&id=` + confirmação de vírus
  grande, HTTP stdlib injetável) e `dropbox.py` (URL de origem saneada com
  `dl=1`; sem URL, erro `sem_url`). O stage (`stage.py`) planeja
  deterministicamente (`plan_sha1`), exige `--confirm`, nunca sobrescreve
  existente (skip com sha1), journaliza em `.clippia/scraper/runs/<run_id>/`
  antes de baixar e desfaz com rollback cirúrgico. Uso:
  `clippia scraper download --campaign <alias> --snapshot <json>` (só o
  plano) e `--confirm <plan_sha1>` para baixar; `--rollback <run_id>` desfaz.
  `Episode.url` guarda a URL de origem sanitizada (exigida pelo Dropbox).
- `credentials.py` (F8, RF13/§7.9): `BitwardenCliProvider` implementa a porta
  `CredentialProvider` (`get(item_id) -> Credential` como Mapping
  username/password; `get_totp(item_id) -> str`) via `bw get item|totp <id>`
  (argv list, runner injetável). Sessão só por `BW_SESSION` herdada do
  ambiente: ausente/travada = `CredentialUnavailable(code="vault_locked")`
  com 0 chamadas ao runner e zero tentativa de login; `HandoffProvider`
  sinaliza `code="handoff"` sem dado algum. `Credential` é Mapping com
  repr/str redigidos (username parcial, password `***`); exceções carregam
  só código (+rc), nunca stdout/stderr/segredo. Ids por serviço vivem em
  `settings/credentials.yaml` (só `item_id`, gitignored; chave de segredo na
  config é recusada sem ecoar o valor). Uso: `clippia scraper credentials
  check --service google` imprime só o status (ok mascarado/vault_locked/
  nao_configurado/código). Login automático no CR/Google é fase futura
  (adaptador standalone, fora da F8).
- `sources/submissions.py` + `submissions_sync.py` (F9, RF14–RF16): página
  `/c/submissions` do CR via `BrowserProvider` — extração **só** das queries
  embutidas `submissions/counts/clip` e `submissions/feed/pending/newest/clip`
  pelo extractor F1/F2 (allowlist de `parse/embedded.py` ganhou as duas keys),
  normalização para `SubmissionRecord` (status canônico `pending|approved|
  rejected|deleted|unknown` com `isDeleted` prevalecendo e desconhecido
  nunca virando `pending`; contadores string vazia = `None`, nunca 0; ids
  pessoais `authorId/userId/organizationId/referenceId` nunca persistidos).
  O sync filtra pela campanha e anexa em `.clippia/scraper/envios.jsonl` e
  `metricas/<submission_id>.jsonl` **só** quando
  `(views, status, likes, comments)` muda, com `mvr_threshold`/`mvr_hit`/
  `engagement_pct` (half-up, 2 casas) e `origin: cr-embedded`; paginação
  parcial é nomeada (`pagination_partial` quando pendings extraídos <
  `counts.pending`; sem `counts.pending`, warning `counts_pending_ausente`
  e flag False — o feed embutido é só o de pending) e
  extração vazia com counts > 0 não escreve nada. Intake de print sem OCR:
  `register_print_metric` exige `confirmed=True`, valida imagem por
  magic+sufixo e `clip_ref` sem traversal, copia para
  `cortes/<clip_ref>/metricas/<ts>.<ext-do-magic>` e anexa a linha
  `origin: print` com `evidence` relativa. `summarize_campaign_metrics`
  deriva contagens por status, views mais recentes, MVR hits e
  `missing_print` (instagram sem linha print). Uso pela CLI (shim em
  `factories/scraper/cli.py`):
  `clippia scraper metrics --campaign <alias> [--campaign-id <uuid>]`
  (id de `documentos/campanha.yaml:external_id` quando existe; sem provider
  live injetado o sync recusa sem escrever) e
  `clippia scraper metrics --campaign <alias> --print <png> --clip-ref C001
  --views N --likes N --comments N --status approved --confirmed`.
- `config.py` + `shelf.py` + `sources/discover.py` + `tick.py` +
  `writers/index.py` (F10, RF17–RF23/§7.12): a prateleira multi-campanhas em
  `roots.prateleira` (`settings/paths.yaml`, default `data/campaigns`,
  gitignored) com 1 pasta por campanha — `campanha.yaml` (projeção derivada
  `Gerado:`), `decisao.yaml` (do usuário; o tick nunca sobrescreve,
  aprovada sai da fila de refresh e rejeitada é expurgada no tick seguinte —
  ver F11 abaixo),
  `capa.<ext-do-magic>`, `brief.txt` e `.clippia/scraper/` do vault. A lista
  discover (`/c/discover?q=<term>`) casa TODOS os `campaigns/discover-card`
  com os links (identidade/grouped do link); card agrupado nunca é filtrado
  pelos números do grupo — exige detalhe. O tick horário lê
  `settings/scraper.yaml` (`clippia/scraper-config/1`; ausente = defaults do
  §7.12.1 no código), com cadeado `runs/.tick.lock`, manutenção local sempre
  (valida pastas e regenera `index.yaml` RF21 — candidatas, aprovadas
  `pronta_para_promover`, rejeitadas; restante/CPM desc, teto de detalhe e
  teto de refresh separados, refresh da mais stale primeiro), dedupe contra
  pastas vivas + `descartadas.jsonl` (tombstone RF23: ressuscita só com
  orçamento total maior, nasce `resurrected_from`) + `promovidas.jsonl`
  (`skip_promovida`), filtro RF20 (incl. orçamento total $5k–$100k inclusivo,
  só descoberta/criação) com motivo contado no log do run e
  `--dry-run` com zero escrita (coleta simulada em memória; card reprovado
  pelo detalhe não deixa pasta). Sem provider live, só a parte local roda
  (`skipped_browser_unavailable`). Uso: `clippia scraper tick [--dry-run]`.
  A tarefa horária do Windows é manual (nada se auto-registra):
  Agendador de Tarefas → criar tarefa "Clippia Scraper Tick" com gatilho
  *Diariamente, repetir a cada 1 hora* e ação *Iniciar um programa*
  `clippia` com argumentos `scraper tick`, começando na raiz do repo
  (ex.: `schtasks /Create /TN ClippiaScraperTick /SC HOURLY /TR "clippia scraper tick"`).
- `writers/promote.py` + `writers/purge.py` (F11, RF22/§7.12.4–5): ciclo de
  vida das pastas. Promoção é passo explícito separado —
  `clippia scraper promote <external_id>` imprime o plano + `plan_sha1`
  (sha1 do JSON canônico das entradas origem→destino+sha1 dos bytes) com
  zero escrita; `--confirm <plan_sha1>` move a pasta aprovada p/
  `roots.saida/<tipo>/<influenciador>/<campanha>` (do `decisao.yaml`) com
  journal em `runs/promote-<run_id>/` (backup dos bytes-fonte antes de
  mover; `--rollback <run_id>` restaura byte a byte e remove o destino
  criado). Mapa: `.clippia/scraper/**` verbatim, `campanha.yaml` →
  `documentos/campanha.yaml` (+ bloco `shelf_decision`), `capa.<ext>` →
  `identidade/`, `decisao.yaml` → `.clippia/scraper/decisao.yaml`,
  `metrics.yaml` → `.clippia/scraper/metrics.yaml`, resto verbatim na raiz.
  A pasta da prateleira só sai após verificar o sha1 de cada destino;
  sucesso anexa `promovidas.jsonl` e regenera o índice. Expurgo (no tick,
  manutenção local, respeitando `--dry-run`): `rejeitada` do usuário ou
  encerrada em 2 observações consecutivas (atual + histórico) — validado
  por completo antes do 1º delete (divergência = `purge_refused` nomeado,
  nada apagado), manifesto pré-delete em `runs/purge-<run_id>.json` e
  tombstone em `descartadas.jsonl`. Aprovada nunca é expurgada; expurgo é
  irreversível por desenho (D12), sem rollback.
  **Pós-promoção (passo obrigatório):** a promoção **não** projeta
  `documentos/fontes.yaml`, `documentos/REGRAS.md` nem `.clippia/campanha.json`
  — ela só copia verbatim o vault (incl. os snapshots em
  `.clippia/scraper/snapshots/`). Para gerar os três arquivos, rode em seguida
  `clippia scraper project --campaign <alias> --snapshot <campanha promovida>/.clippia/scraper/snapshots/<último snapshot>.json`
  (o snapshot que a própria promoção copiou verbatim); sem esse passo a
  campanha promovida fica sem fontes/REGRAS/campanha.json.
- `browser_edge.py` + `sources/browser_playwright.py` + `sources/http.py`
  (F12, D13): os dois adaptadores concretos atrás da porta `BrowserProvider`
  e o fetcher HTTP concreto, detalhados na seção "Adaptador live de browser
  (F12)" abaixo. A forma por URL do comando `scraper` (RF12) depende desse
  adaptador live e ficou fora da F3.

## Adaptador live de browser (F12)

Dois adaptadores implementam a porta inteira (`navigate`/`inner_text`/
`links`/`wait_for`/`html`/`fetch_json`/`wait_for_text` + `close`):

- `sources/browser_playwright.py` — `PlaywrightBrowserProvider(profile_dir,
  *, headless=True, channel="msedge", launcher=None)`: standalone de perfil
  dedicado via `launch_persistent_context(user_data_dir=profile_dir,
  channel=channel, headless=headless)`, página única reutilizada, abertura
  lazy e `close()` idempotente (+ context manager). `navigate` = `goto`
  com `wait_until="commit"`; `wait_for_text` faz poll no `innerText` até o
  timeout (`TimeoutError`); `html()` = `page.content()` para `body`;
  `links()` = evaluate de `a[href]` com href absoluto. `fetch_json` roda
  `fetch` com `credentials: "include"` (GET, ou POST JSON quando `payload`
  não é `None`) e antes garante a origem: página fora de
  `contentrewards.com` navega uma vez p/ a home do site. Não-2xx vira
  `browser_http_<status>` e JSON inválido vira `browser_json_invalido` —
  sempre sem o corpo na mensagem. O import do `playwright` é lazy (só no
  launcher default): pacote ausente = `PlaywrightProviderError`
  `provider_indisponivel:<detalhe sem segredo>` na primeira uso, nunca no
  import do módulo; falha de abertura (perfil travado por instância
  anterior, canal ausente) usa o mesmo código, sem retry.
- `browser_edge.py` — Edge pareado do usuário via CDP (adaptador F1
  pré-existente, preservado): attach em alvo novo ou launch com
  `--user-data-dir` do perfil pareado; nunca usa o perfil principal.
- `sources/http.py` — `HttpFetcher(opener=...)` da porta `Fetcher` via
  urllib: GET com UA browser-like e headers do chamador, devolvendo
  `FetchResponse` (`status`/`body`/`headers` + `text(encoding)` da porta).
  Host privado/loopback literal (`localhost`, `*.localhost`, IPs
  loopback/privados/link-local — incl. `169.254.0.0/16` metadata,
  `fe80::/10`, `fc00::/7`) é recusado nomeado (`http_host_privado`) antes
  da rede, com formas numéricas alternativas normalizadas via
  `socket.inet_aton` (`2130706433`, `127.1`, hex). Cada redirect do opener
  default é revalidado pelo `_RedirectGuardHandler` — salto p/ privado =
  recusa nomeada sem seguir. A lista é espelho documentado da seleção F4
  (`_host_privado` em `contentrewards.py`, privado — sem import de privado
  entre módulos). Briefs/capa do tick live usam este fetcher.

Config (`settings/scraper.yaml`, bloco `browser:` — campos F12 convivem com
os do Edge pareado; ausente = defaults em `config.py`): `profile_dir:
"data/browser-profile"` (relativo resolve contra a **raiz do repo** via
`resolver_profile_dir` — nunca o CWD; `"."`/raiz do repo/CWD/perfil
principal do Edge são recusados nomeados antes de lançar; gitignored —
contém a sessão/cookies, nunca versionar), `channel: "msedge"`,
`headless: true`.
Tipo/faixa inválidos (channel vazio/não-texto, headless não-booleano,
profile_dir não-texto) são `ScraperConfigError` nomeando `browser.<campo>`.

### Instalação

```powershell
py -3.12 -m pip install playwright
```

Sem `playwright install`: o canal `msedge` usa o Edge já instalado nesta
máquina (o install de browser do Playwright só seria necessário p/ o
Chromium bundled, fora desta fatia). Sem o pacote, o tick degrada p/ o Edge
pareado ou só local (abaixo) e o `login` recusa nomeado.

### Primeiro login

```powershell
clippia scraper login
```

Abre o contexto **headed** (`headless=False`, qualquer que seja o
`browser.headless` do tick) no perfil dedicado em
`https://contentrewards.com/login` e espera o Enter no terminal: você loga
na janela, o comando nunca digita credencial nem lê cookie; ao fechar, a
sessão fica só no perfil dedicado. É o único passo manual — depois disso o
tick roda desassistido headless. Sessão expirada depois disso aparece como
falha nomeada no run (ver abaixo); logar de novo é rodar este comando outra
vez.

### Tick live e tarefa horária

```powershell
clippia scraper tick            # ou --dry-run (zero escrita)
```

O tick monta o provider nesta ordem: (1) Playwright dedicado, quando
`profile_dir` existe em disco **e** o pacote é importável — a factory sonda
a abertura com `garantir_contexto()` (probe que mantém o contexto aberto
p/ reuso; falha na probe descarta, declara o fallback no relatório e cai
p/ o próximo); (2) Edge via CDP (F1): anexa à instância já aberta na porta
ou sobe a dedicada com `--user-data-dir` = `user_data_dir` explícito ou o
`profile_dir` (encerrada no fim do run; sessão persiste no diretório);
(3) nenhum dos dois → só a manutenção local roda, com
`skipped_browser_unavailable` no relatório e exit 0. Sessão expirada **no meio** do run segue sem failover (handoff). Live, o tick recebe o
`HttpFetcher` concreto p/ briefs/capa. Nada de retry cego em nenhum dos
adaptadores: sessão expirada/bot-check e perfil travado viram erro nomeado
por run — rodar o `login` de novo é a recuperação, não um loop.

A tarefa horária do Windows **não** é registrada pelo código (efeito fora do
repo = passo manual, §7.12.2); registro manual de exemplo, uma vez só:

```powershell
schtasks /Create /TN ClippiaScraperTick /SC HOURLY /TR "clippia scraper tick" /F
```

(Equivalente no Agendador de Tarefas: gatilho repetindo a cada 1 hora, ação
`clippia` com argumentos `scraper tick`, começando na raiz do repo.)

## Porta `BrowserProvider` (F2)

A porta ganhou dois métodos na F2 (registrado no relatório da fase):

- `html(selector: str = "body") -> str` — HTML renderizado, incluindo o
  payload RSC/React Query embutido (o `inner_text` não alcança scripts).
- `wait_for_text(text: str | Sequence[str], *, timeout_ms: int = 30_000) -> None`
  — espera o texto ficar visível levantando `TimeoutError` no timeout (o
  `wait_for` por seletor CSS não expressa "Orçamento no texto"). Sequência =
  qualquer um satisfaz (fix round 1: condição bilíngue
  `("Orçamento", "Budget")` sem queimar o timeout no outro locale); `str`
  continua aceito.

## Uso da F2

```python
from scraper.sources.contentrewards import ContentRewardsCollector
from scraper.vault import SnapshotVault  # ou qualquer SnapshotStore

collector = ContentRewardsCollector(browser, store)  # browser = adaptador da porta
result = collector.collect("ryan-serhant", "https://contentrewards.com/c/campaigns/<uuid>")
# result.campaign        -> Campaign (campaign/1), já com raw_ref do snapshot
# result.snapshot_ref    -> ".clippia/scraper/snapshots/<ts>_<id8>.json"
# result.snapshot_path   -> Path gravado pelo store
# result.warnings        -> mesmos códigos de result.campaign.warnings
# result.budget_progress_bps / result.cpm_max_rate_cents / result.submissions_summary

cards = collector.collect_discover("https://contentrewards.com/discover?search=podcast")
# DiscoverCard(external_id, url, title, grouped, match_id) — identidade = UUID do
# caminho; `match` ignorado no dedupe, grouped=True com match_id guardado.
```

Semântica canônica (PRD §7.12.2): dinheiro em centavos dos payloads; CPM de
referência = `cpmMaxRateCents` ou máximo dos terms (fallback: máximo do payout
já normalizado); restante = total − gasto; progresso = bps do payload ou
`gasto * 10000 // total` (total ausente/zero = `budget_missing`, nunca 0);
status mapeado do raw (`active`→`active`; `paused|pause|suspended|hold|on_hold`
→`paused`; `ended|completed|closed|finished|expired|inactive|cancelled`→`ended`;
demais/ausente→`unknown` + warning). Material com URL relativa ganha host
`https://crusercontent.com/`. Hashtags vêm de `rules.caption.hashtags` com
fallback para as hashtags do `guidelines`. `detail` ausente cai para o
discover-card da mesma página com warning `detail_missing` (a listagem discover
nunca cria `Campaign`).

Warnings principais: `group_match_divergente` (URL com `group`/`match`),
`locale_ptbr` (texto pt-BR parseado), `detail_missing`, `budget_missing`,
`budget_spent_missing`, `budget_from_text`, `status_missing`, `status_unknown`,
`category_missing`, `participants_missing`, `agency_missing`, `title_missing`,
`description_missing`, `hashtags_missing`, `materials_missing`, `cover_missing`,
`payout_missing`, além dos propagados de `embedded.py` (ex.:
`campaign_detail_ausente_usando_discover_card`, `budget_incompleto`,
`payout_ausente`). Campo sem fonte fica vazio/zero no modelo **com** warning —
nunca valor fictício.

Falhas nomeadas do collector (nada é gravado): `CollectionError` com
`code="target_invalido"` (target sem UUID), `code="condicao_nao_atingida"`
(sem "Orçamento" no texto nem budget no HTML — ex.: sessão caída/bot-check) e
`code="payload_ausente"` (nenhum `campaigns/detail`/`discover-card` extraível
do HTML; um `atual.json` bom anterior continua válido). Links têm o parâmetro
`ouid` removido antes de snapshot/parse.

## `parse/numbers.py`

- `parse_money(text, *, locale=None) -> int` — centavos.
- `parse_money_detailed(...) -> MoneyValue(cents, raw, locale, mode)` —
  `mode` é `"ate"` para `Até $…`/`Up to $…`, senão `"exact"`.
- `parse_money_range(...) -> MoneyRange(min_cents, max_cents, mode, raw)` —
  faixa (`$0,75–$2`, `$0,75-$2,00`, `$0,75 a $2,00`) → `mode="range"`;
  `Até $1,25` → `(None, 125, "ate")`.
- `find_money_values(text, *, locale=None) -> list[MoneyValue]` — todos os
  valores monetários do texto, em ordem.
- Inválido levanta `MoneyParseError` (com `.code`: `money_invalid`,
  `money_cent_exato`, `money_range_invertido`) — nunca chute/arredondamento.
- Separador único com 1–2 dígitos depois é decimal (`$1,25`/`$1.25` = 125);
  com 3 dígitos é milhar (pt-BR ponto: `$3.352` = 335200; en vírgula:
  `$5,000` = 500000), salvo `locale` explícito. Com os dois separadores, o
  último é o decimal. Sufixo `K`/`M` multiplica em dólares (`$10,1K` =
  US$ 10.100 = 1010000 centavos; ver Ruling no relatório da F2).

## Fixtures

As fixtures de `app/tests/golden/scraper/` vieram da coleta real de 2026-12-14.
Na cópia, identificadores pessoais de viewer (`ouid=`) foram removidos das URLs
compartilhadas; o snapshot-fonte em `.clippia/` não foi alterado.

`2026-12-14T021114_queries.json` estava inválido na origem (faltava fechar
`campaigns/detail` antes da vírgula separadora e faltava fechar a raiz). A cópia
golden corrige só esses fechamentos, normaliza a chave extraída
`payout-terms/mine2` para a allowlist `payout-terms/mine` e foi validada com
`json.loads`. O HTML completo da campanha não foi salvo; os testes envolvem os
dados reais dessa fixture em objetos React Query mínimos.

Na F2 entraram as cópias do Sean (`sean-2026-12-14T040546_queries.json` e
`sean-campanha.yaml`) vindas de
`Cortes/podcast/double-coverage/sean-omalley/` (queries + campanha.yaml, sem
`ouid`/segredos, conferido com grep=0).
