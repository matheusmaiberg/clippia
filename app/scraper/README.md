# Scraper desacoplado — esqueleto F0 parcial + F1

Decisão D1 do PRD `docs/prds/scraper-campanhas/prd.md`: este pacote fica em
`app/scraper/`, fora de `factories/`, e depende de portas injetadas. Não importa
`factories/*`, `core.paths`, browser, Playwright ou CLI. O `CampaignLocator` é o
dono externo da resolução da campanha; o vault só escreve sob
`<campanha>/.clippia/scraper/`.

**Q6/R7:** `app/tests/test_arquitetura.py` foi lido nesta fase. O guarda atual
não enumera nem reprova pacotes top-level; suas regras de imports percorrem
`core/` e `factories/`. Portanto nenhuma exceção no guarda foi necessária ainda.
Se o guarda passar a impor a árvore, a exceção D1 deve ser explícita.

## Limites desta entrega

- `models.py`: contrato `clippia/scraper/campaign/1`, dinheiro em centavos
  inteiros (`*_cents`) e JSON canônico (chaves ordenadas, sem espaços, UTF-8,
  sem `float`). A leitura aceita os nomes `*_usd` do exemplo do PRD §7.3 e os
  converte exatamente para centavos.
- `vault.py`: snapshots imutáveis, `atual.json`, histórico append-only e runs,
  todos publicados por escrita temporária + rename/link atômico.
- `parse/embedded.py`: extração offline de queries por âncora + brace-balance em
  janela limitada, com allowlist. Normaliza budget/payout/métricas dos formatos
  sintéticos do YAML e dos formatos reais (`configuration.budget`,
  `configuration.payoutModel`, `geoRates` e `terms`).
- Não há coletor ao vivo, adaptador browse, download, writers, CLI, Postiz ou
  Bitwarden concreto.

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
