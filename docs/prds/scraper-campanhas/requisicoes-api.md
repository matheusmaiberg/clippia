# Requisições de API do Content Rewards (coleta autenticada, sem scraping)

Fonte: recon no perfil real logado (2026-12-18) + código citado. Todas rodam
**dentro da página logada** via `fetch` com credenciais da sessão do navegador
real (extensão `browse`); nenhum cookie/token é lido, impresso ou gravado.
Nunca HTML/DOM como fonte: o payload **não vem embutido no HTML da página
atual** (a página não chama a API de detalhe — o detalhe chega via RSC sem
queryKey; embutido ficam só queries companheiras).

## Sessão / transporte (comum a todos)

| Item | Valor |
|---|---|
| Origem | `https://contentrewards.com` (fetch só roda nessa origem; o provider navega para ela se a aba estiver fora) |
| Quem transporta | `BrowseExtensionProvider.fetch_json` — `app/scraper/sources/browser_browse.py:210` |
| Montagem da sessão | `construir_provider_browse` — `browser_browse.py:268` (recusa nomeada `provider_indisponivel` sem abrir aba se a extensão `browse` estiver desconectada; probe em `browse_conectado`, `crsubmit.py:518`) |
| Aba | `BrowseSessao` (`tabs new`/`navigate`/`eval`/`tabs close`) — `app/factories/campaign/crsubmit.py:533` |
| Respostas grandes | O CLI `browse` trunca resultado de `eval` em ~100k caracteres: `fetch_json` remonta o corpo em fatias de 60k code points na página (`_fetch_em_fatias`, `browser_browse.py:163`; unwrap de string JSON em `:236`) — já tratado, não reimplementar |
| Erros HTTP/JSON | viram erro nomeado com o código (`browser_http_<status>`, `browser_json_invalido`); o corpo da resposta nunca entra na mensagem (`browser_browse.py:258`) |

## 1. Detalhe da campanha (sempre)

- **Método+URL:** `GET https://contentrewards.com/api/campaign/campaigns/{campaignId}`
- **Query params:** nenhum.
- **Shape:** `{success, data:{...}}`; `data` tem o shape da query
  `campaigns/detail` (`configuration`, `metrics`, `payoutModel`,
  `referenceMaterial`, `banner`, `id`, … dentro de `data`). Recon:
  `progresso.md` ~L811-819.
- **Exemplo mínimo:**

  ```json
  {"success": true, "data": {"id": "<uuid>", "configuration": {"...": "..."}, "metrics": {"...": "..."}}}
  ```

- **Quem consome:** `app/scraper/sources/contentrewards.py:269` (collector —
  guarda `_detalhe_api_valido` em `:149`: `configuration`+`metrics` não-vazios
  e `id` casando o alvo) e `app/scraper/campanha_api.py` (script desta coleta;
  monta `queries = {"campaigns/detail": [data]}` para `parse_campaign`,
  `app/scraper/parse/campaign.py:365`, e projeta via
  `projecao_campanha`, `app/scraper/shelf.py:70`).

## 2. Envios do usuário por aba (atrás de flag no script; default ligado)

- **Método+URL:**
  `GET /api/submission/submissions?limit=100&creatorView=true&retainer=false&status=<pending|approved|rejected>`
- **Query params:** `limit=100` (teto: `limit=500` → HTTP 422),
  `creatorView=true`, `retainer=false`, `status` ∈ {pending, approved, rejected}.
  **`deleted` não é status válido nesta query** (só existe como status
  canônico de registro já extraído).
- **Shape:** `{data: [entries]}`; cada entry traz `id`, `campaignId`,
  `status`/`reviewStatus`, `cpmTerms`, `socialMediaPost`, … (shape completo em
  `app/scraper/sources/submissions.py:10`). Recon: `progresso.md:464` +
  docstring de `_extracao_via_api` (`submissions_sync.py:259`).
- **Exemplo mínimo:**

  ```json
  {"data": [{"id": "<submission>", "campaignId": "<uuid>", "status": "pending"}]}
  ```

- **Quem consome:** `app/scraper/submissions_sync.py:259`
  (`_extracao_via_api`, URL montada em `:274`) e `app/scraper/campanha_api.py`
  (filtra as entries cruas por `campaignId`; falha de uma aba vira warning
  `envios_falhou:<aba>:<code>`, sem derrubar o YAML).

## 3. Pool do usuário (atrás de flag no script; default ligado)

- **Método+URL:** `GET /api/submission/pools/{campaignId}/me`
- **Query params:** nenhum.
- **Shape:** `{success, data}` (recon observado 2026-12-18 em captura manual).
  **Nenhum helper no código do repo antes desta coleta** — não há consumidor
  prévio nem shape pinado em teste; só o embrulho `success`/`data` é assumido.
- **Quem consome:** apenas `app/scraper/campanha_api.py` (seção `_bruto_api.pool`
  com `--completo`; falha vira warning `pool_falhou:<code>`).

## 4. Candidate videos (NÃO usado nesta coleta)

- **Método+URL:** `GET /api/submission/submissions/candidate-videos?campaignId=<uuid>`
- **Shape:** lista de vídeos `{platform, url, postId, state, ...}`;
  `state=submitted_here` = já cadastrado nesta campanha (`crsubmit.py:4`).
- **Quem consome:** o fluxo de **submissão** (`crsubmit.py:43`, uso em `:681`) —
  dedupe pré-POST. **Decisão:** não entra na coleta de campanha porque o YAML
  `campaign/1` não tem campo para candidatos e o dedupe de envios já é pelo
  `id` das entries do endpoint 2.

## Notas

- `parse_campaign` recebe `inner_text=""` e `links=()` nesta coleta (sem ler a
  página): `locale_missing`/`launched_text` vazio são a consequência aceita —
  warnings nomeados no YAML, nunca texto inventado.
- Bug conhecido do parser (não reproduzido nem corrigido aqui): ausência de
  CPM/payout vira `0`/vazio na projeção (campanha pool) com warning
  `payout_missing` — não inventar taxa.
- Script: `app/scraper/campanha_api.py` (sem pasta `scripts/` na raiz do repo;
  módulo vizinho do parser/provider, invocável como arquivo solto).
