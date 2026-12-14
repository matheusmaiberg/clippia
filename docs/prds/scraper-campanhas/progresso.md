# Progresso — scraper-campanhas (ledger SDD)

Plano: `plano-implementacao.md` · PRD: `prd.md` (rev. 2 aprovada 2026-12-14)

Task F1 (F0 parcial + esqueleto): review spec ✅, qualidade aprovada com ressalvas (2026-12-14, sem Critical)
Task F1: minor (deferred): `parse/embedded.py:182,246` nome fictício em falha + `extract_queries` descarta warnings — propagar warnings na API pública (triagem final/F2)
Task F1: minor (deferred): `models.py:59-64` campo monetário ausente vira 0 silencioso — exigir chave ou preservar None
Task F1: minor (deferred): golden `2026-12-14T004311_brief.txt:48` mantém `?si=` — remover parâmetro da cópia
Task F1: minor (deferred): `test_scraper_vault.py` leitura legada `*_usd` só cobre `cpm_usd` — parametrizar min/max/budget
Task F1: minor (deferred): `parse/embedded.py` fora do layout §7.2 original — alinhar nome/layout na F2 ou atualizar o PRD
Task F1: fix round 1/5 dispatched — `vault.py:84-100` append_history read-modify-write perde linha sob concorrência interprocesso (sessão implementador retomada no Ember; sem commit nesta rodada: arquivos da fase ainda untracked, commit só após re-review limpa)

## Fix round 1 — vault append_history

- Mudança: `app/scraper/vault.py:138-169` — `append_history` não lê nem reescreve mais o arquivo; cria o pai se preciso, abre `historico.jsonl` via `os.open(O_WRONLY|O_CREAT|O_APPEND|O_BINARY)`, faz uma única `os.write` da linha JSON UTF-8 + `\n`, `os.fsync` e fecha. Removidos o read-modify-write e o `threading.RLock` intra-processo.
- Lock interprocesso: `app/scraper/vault.py:56-107` — arquivo irmão `historico.jsonl.lock` com byte-range lock (`msvcrt.locking` no Windows, `fcntl.flock` nos demais), liberado ao fechar; protege só a escrita única. Motivo medido: em reprodução isolada neste Python/Windows, `O_APPEND` sozinho (com/sem `O_BINARY`) perdeu/corrompeu linhas sob 3 processos; o lock torna o append determinístico sem voltar ao rewrite.
- Teste novo: `VaultTests.test_historico_concorrencia_interprocesso_sem_perda` em `app/tests/test_scraper_vault.py` — 3 processos filhos × 20 appends com payloads únicos via `SnapshotVault.append_history` real, sobem juntos e são aguardados com `communicate()` (sem sleep de sincronização); ao final asserta 60 linhas parseáveis e conjunto de payloads igual ao esperado.
- Comando rodado: `py -3.12 -m unittest discover -s app/tests -p "test_scraper_vault.py" -v`
- Saída (resumo fiel): `Ran 8 tests in 0.353s — OK`, incluindo `test_historico_concorrencia_interprocesso_sem_perda ... ok`. A primeira execução do teste novo, antes do lock interprocesso, falhou com perda/corrupção de linhas; após o lock, verde.
- Concerns: fica o artefato interno `historico.jsonl.lock` ao lado do histórico; timeout de 30s no lock vira `TimeoutError`. Nenhum outro arquivo de produção tocado nesta rodada (só `vault.py`, o teste dele e este ledger).
- Re-review escopada (2026-12-14): finding Important **ADDRESSED** (`vault.py:138-169` escrita única sob lock interprocesso; teste focado re-executado pelo revisor OK). Sem Critical/Important novo.
- Task F1: fix round 1/5 (1 addressed, 0 open — append_history interprocesso; re-review limpa)
- Task F1: minor (deferred): lock do vault não-reentrante + timeout assimétrico Windows/POSIX (latente: sem chamador aninhado hoje; loop Windows captura OSError até o deadline)
- Task F1: minor (deferred): escrita parcial em `append_history` persiste bytes sem rollback (risco aceito do append de linha única)
- Task F1: minor (deferred, out-of-scope): `core/atomicio.append_jsonl` mantém o mesmo padrão RLock+rewrite — triagem na review final
- Task F1: complete (review clean; commit da fase F0/F1 neste HEAD — ver git log)

## F2 — collector + parser

Implementador único, sem subagentes, sem browser/Edge dirigido de dentro do Python (FakeProvider offline), sem commit nesta rodada. TDD por módulo (RED → GREEN): `numbers` → `campaign` → `collector`.

**Arquivos criados:** `app/scraper/parse/numbers.py`, `app/scraper/parse/campaign.py`, `app/scraper/sources/__init__.py`, `app/scraper/sources/contentrewards.py`, `app/tests/test_scraper_numbers.py` (9), `app/tests/test_scraper_campaign.py` (13), `app/tests/test_scraper_collector.py` (7), `app/tests/golden/scraper/sean-2026-12-14T040546_queries.json`, `app/tests/golden/scraper/sean-campanha.yaml` (cópias somente-leitura da origem Sean; grep `ouid`/segredo = 0).

**Arquivos alterados:** `app/scraper/ports.py` (porta nova, abaixo), `app/scraper/parse/embedded.py` (`normalize_queries` público; `parse_payload` refatorado sobre ele, comportamento inalterado — 5 testes F1 verdes), `app/scraper/parse/__init__.py` (exports), `app/scraper/README.md` (uso da F2), este ledger. Minors deferred da F1 **não** tocados.

**Interfaces criadas/alteradas (assinaturas exatas):**
- `ports.BrowserProvider.html(self, selector: str = "body") -> str` — **nova** (HTML/RSC).
- `ports.BrowserProvider.wait_for_text(self, text: str, *, timeout_ms: int = 30_000) -> None` — **nova** (timeout do adaptador = `TimeoutError`); o `wait_for(selector)` não expressa condição de texto.
- `parse.numbers.MoneyParseError(ValueError)` com `.code`; `MoneyValue(cents, raw, locale, mode="exact")`; `MoneyRange(min_cents, max_cents, mode, raw)`; `parse_money(text, *, locale=None) -> int`; `parse_money_detailed(text, *, locale=None) -> MoneyValue`; `parse_money_range(text, *, locale=None) -> MoneyRange`; `find_money_values(text, *, locale=None) -> list[MoneyValue]`.
- `parse.campaign.SubmissionsSummary(submission_count, approved_count, non_rejected_count)` (ints|None); `ParsedCampaign(campaign, budget_progress_bps, cpm_max_rate_cents, submissions_summary, metrics)`; `map_status(raw) -> str`; `cpm_max_rate_cents(detail_or_card, terms, payout_cpm) -> int | None`; `detect_locale(text) -> str | None`; `parse_campaign(queries, *, external_id=None, url=None, captured_at, raw_ref="", inner_text="", links=(), locale=None, group_match=False) -> ParsedCampaign`.
- `parse.embedded.normalize_queries(queries, *, warnings=None) -> ParsedPayload` — **nova pública** (reuso de budget/payout/metrics sem duplicar regra nem re-serializar HTML sintético).
- `sources.contentrewards.CollectionError(RuntimeError)` com `.code`; `CollectResult(campaign, snapshot_ref, snapshot_path, warnings, budget_progress_bps=None, cpm_max_rate_cents=None, submissions_summary=None)`; `DiscoverCard(external_id, url, title, grouped=False, match_id=None)`; `external_id_from_url(url) -> str | None`; `canonical_campaign_url(external_id, base_url="https://contentrewards.com") -> str`; `ContentRewardsCollector(browser, store, *, clock=None, base_url=..., timeout_ms=30_000)` com `.collect(campaign, target, *, timeout_ms=None) -> CollectResult` (grava snapshot+atual+histórico) e `.collect_discover(url, *, timeout_ms=None) -> list[DiscoverCard]`.

**Testes:** `py -3.12 -m unittest discover -s app/tests -p "test_scraper_*.py" -v` → `Ran 42 tests in 0.534s — OK` (numbers 9, campaign 13, collector 7, parse F1 5, vault F1 8). Extra: `test_arquitetura.py` → `Ran 17 tests — OK`; `graphify update .` → exit 0 (12337 nodes). Gate G2 offline: G2.1 Ryan (336230¢/500000¢, 120 participantes, IG 125¢ Tier 1, hashtags `TheInsideDeal/SamSchneider`, materiais relativos→`crusercontent.com`, capa do banner) e Sean (75¢×4 plataformas, mín 750¢, summary 7/0, hashtag via guidelines); G2.2 `group_match_divergente` + `locale_ptbr` testados. Cada módulo teve RED antes do GREEN (import ausente; depois 2 falhas intencionais da elicitação abaixo).

**Ficou para o smoke live do controlador:** adaptador browse real implementando `html()`/`wait_for_text()`; coleta read-only da Ryan conferindo o RSC real (formato do HTML ao vivo vs. fixtures); formato real do `campaigns/discover-card` da listagem (nas fixtures só há o fallback sintético/single); 1 campanha não-participante (materiais bloqueados, plano F2); custo do `wait_for_text("Orçamento")` em página en.

Ruling: `"$10,1K"` do dispatch (=1010¢) está aritmeticamente inconsistente — implementado US$ 10.100 = 1010000¢ (`K` multiplica dólares) — se o contexto era CPM "por 1K", o parser sem contexto não distingue; mitigação: payload em centavos tem precedência, texto é só fallback — custo se errado: número de card lido 1000× maior.
Ruling: porta ganhou `html()` **e** `wait_for_text()` (o dispatch só previa `html()`) — `wait_for` por seletor não expressa a condição "Orçamento" — custo: adaptador browse implementa 2 métodos novos.
Ruling: `embedded.normalize_queries` virou API pública em vez de importar privados ou duplicar payout/budget — custo: superfície pública maior; `parse_payload` inalterado e coberto pelos testes F1.
Ruling: progresso = bps do payload mesmo com total ausente (é observado, não inventado), **com** `budget_missing` simultâneo (§7.12.2: total ausente falha o filtro) — custo: consumidor que ler só o bps sem o warning trata progresso como bom sem budget conhecido.
Ruling: CPM de referência em 3 níveis (explícito → máx dos terms → máx do payout normalizado); o 3º nível só dispara sem terms (Sean) — custo baixo, já era o máx por plataforma do `embedded`.
Ruling: collector com `payload_ausente` **não grava nada** (nem snapshot) em vez de produzir Campaign esqueleto com warnings — custo: formato novo de HTML falha alto, que é o desejado para não sobrescrever um `atual.json` bom; o parse puro offline continua tolerante com warnings.
Ruling: snapshot **não** guarda HTML cru (só queries+innerText+links+`html_sha1`) — evita `ouid`/segredos do RSC no vault e mantém replay determinístico — custo: debug de formato novo exige recoleta.
Ruling: materiais = `referenceMaterial` do payload primeiro, links de hosts `crusercontent/docs.google/drive` mesclados com dedupe; capa = banner do payload ou link `thumbnails` — custo: material em host externo novo (ex.: página de regras do Sean) só entra via payload, não via links.

**Elicitação (Red/Blue + Challenge/YAGNI sobre este diff):**
- (a) Payload parcial: Blue = warnings nomeados (`detail_missing`, `payout_missing`, `*_missing`) no parse puro; **Red achou** esqueleto sobrescrevendo `atual.json` → **fix** `payload_ausente` sem escrita (`sources/contentrewards.py:171`) + teste `test_payload_ausente_nao_sobrescreve_atual`.
- (a) Card agrupado `group/match`: Blue = URL canônica sem query + `group_match_divergente`, discover com `grouped`/`match_id`/dedupe por UUID (`sources/contentrewards.py:232`, `parse/campaign.py` `_is_group_match`). Residual: detalhe live via URL grouped é smoke do controlador.
- (a) Campo monetário ausente/inexato: Blue = `MoneyParseError` nomeado, nunca arredondamento (`parse/numbers.py`), `budget_missing` + progresso nunca 0 (`parse/campaign.py:385-394`). Residual: total=0 do payload vira `Budget(0,0)`+warning (modelo F1 sem `None`); F10 deve olhar o warning.
- (a) HTML fora do formato: Blue = `condicao_nao_atingida` sem escrita (`sources/contentrewards.py:155`); probe por substring `"budgetCents"` pode passar com HTML inútil → segunda barreira `payload_ausente` cobre. **Red achou** `ouid` de viewer vazando via link para o snapshot → **fix** `_sanitize_links` (`sources/contentrewards.py:79,162`) + teste. Residual: `extract_queries` descarta warnings (minor F1 deferred intacto) — o collector não enxerga `query_json_invalido`.
- (b) YAGNI removidos do diff: alias `cpm_max_reference_cents` e `parse_campaign_html` (sem uso). Mantidos com justificativa: `find_money_values` (superfície do parser para cards F10, testada), fallback de budget do texto (dispatch: innerText→Campaign + `locale_ptbr`), `append_history` no collect (RF11), `title` do link no `DiscoverCard` (leitura mínima do card). Nada de F3+ (sem writer/CLI/download/Postiz).

**Concerns:** (1) `campaign/1` F1 não tem campos para `budget_progress_bps`/`cpm_max_rate_cents`/summary — vivem em `ParsedCampaign`/`CollectResult`; F10 consome dali ou estende o modelo em fase própria. (2) Re-coleta no mesmo segundo estoura `FileExistsError` do snapshot imutável (propaga, sem retry). (3) `wait_for_text("Orçamento")` em página en consome o timeout inteiro antes do probe (`sources/contentrewards.py:150`) — medir no smoke; candidata a evoluir a porta para "qualquer um destes textos". (4) Fixture Sean não traz banner/`referenceMaterial`/categorias → warnings verdadeiros; capa/materiais dependem dos links. (5) Árvore já estava suja na branch `fix/grade-por-cima-broll` (mudanças alheias pré-existentes) — nada disso foi tocado; sem commit conforme dispatch.
Queue (pedido do usuário, próximo dispatch após fechar a cadeia da F2): subagente brainstorming/elicitação — dossiê dos top clips do Sean/Double Coverage (`Cortes/podcast/double-coverage/sean-omalley/referencias/top-clips/`, corpus = 7 vídeos do payload, não 10) com frames, transcrição, filtros, cortes e duração por clip; veredito por vídeo (mesmo momento com edição nossa vs só o formato) e dossiê de b-rolls necessários, respeitando as regras da campanha em documentos/campanha.yaml

Task F2: review spec ✅ (G2 offline), qualidade aprovada com ressalvas, sem Critical (2026-12-14)
Task F2: minor (deferred): sanitize de links só remove `ouid`; demais params token-like e as `queries` cruas do snapshot sem varredura — estender drop-set + teste
Task F2: minor (deferred): dedupe discover first-wins deixa card agrupado/título-vazio bloquear o bom — merge preferindo plain/com título
Task F2: minor (deferred): warnings de extração (`embedded`) não chegam ao collector (minor F1 intacto)
Task F2: minor (deferred): total ausente mantém bps do payload com `remaining` negativo — explicitar no README/consumidor F10 que `budget_missing` falha o filtro antes de ler bps/restante
Task F2: minor (deferred): `numbers.py` condição K/M meio morta + `find_money_values` ignora inválido em silêncio
Task F2: minor (deferred): tabela de status no código maior que a do README — alinhar documentação
Task F2: fix round 1/5 dispatched — 3 Important do review (locale_missing/propagar detected_locale; pinar preservação de atual.json bom; wait_for_text qualquer-um Orçamento/Budget), retomando o implementador no Ember, sem commit nesta rodada
Task F2: fix round 1/5 (3 addressed, 0 open — re-review limpa, sem Critical/Important novo)
Task F2: minor (deferred): `ports.py:35` `str` é `Sequence[str]` — docstring do adaptador futuro deve mandar tratar `str` como candidato único antes de iterar (fake já guarda; smoke live é o primeiro adaptador real)
Task F2: smoke live do controlador em andamento (adapter browse qualquer-um; RSC real; campanha não-participante Gurudev p/ materiais bloqueados)
Task F2: smoke live PASSOU com observações (2026-12-14) — replay offline do payload real Gurudev (não-participante, joined=false) pelo parse_campaign: budget 49285¢/960000¢, 52 participantes, payout 125¢×3, hashtags e material (Google Doc) extraídos do payload mesmo com a UI marcando materiais como bloqueados; golden sanitizada (sem rlkey/st do Dropbox) em app/tests/golden/scraper/gurudev-2026-12-14_queries.json. Observações: summary entries[]→contadores None (honesto); locked=0/0 apesar do cadeado na UI; cpm_mode='ate' default sem geoRates/tier no payload; category_missing na fixture-condensada sem contentCategories (collector real lê detail+discover-card juntos)
Task F2: minor (deferred): contadores `locked` não derivados do cadeado da UI quando o payload entrega os materiais mesmo assim
Task F2: minor (deferred): `cpm_mode='ate'` default quando o payload não traz geoRates/tier — modo fixo vs teto só distinguível com tiers explícitos

## F2 fix round 1

Só os 3 Important; 6 minors deferred intactos; sem commit. TDD: testes RED primeiro (campaign: `125000 != 125` e `locale_missing` ausente; collector: waits `['Orçamento'] != [('Orçamento','Budget')]`), depois GREEN.

- **Important 1 (locale_missing + propagar locale):** `app/scraper/parse/campaign.py:250` `_budget_pair_from_text(text, *, locale=None)` passa `locale=` aos dois `parse_money` (`:268-269`); `parse_campaign` emite `locale_missing` quando `detected_locale is None` (`:368`, antes do fallback `pt-BR` do modelo) e chama o fallback com `locale=detected_locale` (`:386`). Testes: `test_locale_neutro_gera_locale_missing` (`test_scraper_campaign.py:229` — neutro ganha warning, sem `locale_ptbr`, default do modelo nomeado) e `test_fallback_de_texto_recebe_locale_detectado` (`:240` — en `$1.250`→125¢ vs 125000¢ sem propagar; pt `$10,100`→1010¢).
- **Important 2 (pin projetar atual bom):** produção inalterada (código já correto por construção); `test_payload_ausente_nao_sobrescreve_atual` (`test_scraper_collector.py:196`) reescrito: coleta boa real pré-popula `atual.json`, sha1 capturado, coleta `payload_ausente` em seguida e asserta sha1 intacto + contagem de snapshots inalterada (1).
- **Important 3 (wait qualquer-um):** `app/scraper/ports.py:35` `wait_for_text(self, text: str | Sequence[str], *, timeout_ms=30_000)` — sequência = qualquer um satisfaz; `app/scraper/sources/contentrewards.py:152` passa `("Orçamento", "Budget")` (probe de HTML segue só no `TimeoutError`); `app/scraper/README.md:46` atualizado. Testes: `test_pagina_en_budget_atinge_condicao_sem_probe` (`test_scraper_collector.py:224` — texto en com "Budget": uma única chamada qualquer-um, `html_calls == 1`, sem probe) + asserção do Sean atualizada para a tupla. Ruling: assinatura `str | Sequence[str]` em vez de método novo — `str` segue aceito, chamadores atuais não quebram; custo: o adaptador browse real precisa implementar a semântica qualquer-um (smoke live já pendente).

**Verificação:** `py -3.12 -m unittest discover -s app/tests -p "test_scraper_*.py" -v` → `Ran 45 tests in 0.499s — OK` (42+3); `test_arquitetura.py` (porta tocada) → `Ran 17 tests in 7.626s — OK`; `graphify update .` → exit 0 (12341 nodes).

**Concerns:** snapshot segue gravando `locale: None` quando neutro enquanto o `Campaign` cai no default `pt-BR` — agora nomeado por `locale_missing` nos warnings do Campaign (que o snapshot também carrega), sem inventar detecção nova. Semáforo de smoke live inalterado: adaptador browse real ainda precisa implementar `html()`/`wait_for_text` (agora com a semântica qualquer-um).
