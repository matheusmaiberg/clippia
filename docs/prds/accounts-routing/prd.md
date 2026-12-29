# PRD — Roteamento browser+conta no submit (Whop/Content Rewards) e identidade esperada

**Arquivo:** `docs/prds/accounts-routing/prd.md`
**Status:** proposto, aguardando OK
**Data:** 2026-12-27
**Documentos irmãos:** `prompt-implementacao.md` (neste diretório; prompt autocontido p/ outra sessão implementar a Fase 1)
**Relação com PRDs anteriores:** continua o desenho de `postiz_workspaces`/`tiktok_browsers` (settings/campaigns.yaml, ver §1.1) e o roteamento por destino de `docs/planejamento/arquitetura/21-seo-postagem.md` (nó do graphify: "Submissão pós-envio (≤30 min) roteada por destino", `app/factories/campaign/contentrewards.py`). Não substitui nenhum deles.

Legenda: **[V]** verificado no repositório (arquivo:linha ou comando graphify) · **[H]** hipótese a confirmar na implementação.

---

## 1. Problema

O submit de recompensas (Whop/Reach e Content Rewards) roda no browser **padrão implícito** do browse e só confere "há sessão logada?", nunca **qual** conta está logada. Se outro perfil estiver logado no browser padrão, o link é submetido na conta errada sem nenhum erro. O TikTok já resolveu isso (browser declarado + trava de conta fail-closed); Whop/CR não.

### 1.1 Estado atual

| Peça | Estado | Evidência |
|---|---|---|
| Inventário de contas | `settings/accounts.yaml` existe, schema `accounts-inventory/1`, atualizado 2026-12-27T18:59-03:00, e se declara **NÃO operacional** no cabeçalho | `settings/accounts.yaml:1-5` |
| Inventário — `personal` (default) | TikTok `logged_out`; Whop `logged_in @maibergs` (menu "Matheus Almeida / @maibergs · Creator"); CR `logged_in maibergs` (header); Postiz `unknown`; `email_hint: unknown` | `settings/accounts.yaml:7-35` |
| Inventário — `double-coverage` | TikTok `logged_in @therealcastclipps`; Whop/CR `logged_out`; Postiz `unknown`; e-mail user-provided | `settings/accounts.yaml:36-63` |
| Config operacional hoje | `postiz_workspaces` próprio **comentado** (legado = credencial Postiz global); única trava é `tiktok_browsers.double-coverage = {browser: double-coverage, tiktok_username: "@therealcastclipps"}` | `settings/campaigns.yaml:50-72` |
| Parser settings (TikTok) | `CampaignsCfg.tiktok_browsers` + `_tiktok_browsers_campanhas()` (valida campos, normaliza grupo case-insensível) + `tiktok_browser_do_grupo()`; validadores reutilizáveis `_browser_browse_valido` e `_username_tiktok_valido` | `app/core/settings.py:81-94`, `:292-338`, `:359-368` |
| Resolução TikTok por campanha | `_tiktok_browser_da_campanha()` tenta, nesta ordem, `postiz_workspaces.<grupo>.tiktok_browser` e `tiktok_browsers.<grupo>`, pelos candidatos grupo-configurado → grupo-settings → influenciador | `app/factories/campaign/postsend.py:103-126` |
| Driver TikTok (modelo a copiar) | `BrowseBridgeSessao(BrowseSessao)` aceita `browser_id`; `_checar_conta()` fail-closed com retries (vazio após retries = `conta_errada`); `_JS_CONTA` em 3 passadas, ambíguo → vazio → falha | `app/factories/campaign/browserpost.py:194-216`, `:260-273`, `:447-472` |
| Plumb TikTok | `_publicar_via_browser()` converte cfg do grupo em `browser_id`/`conta_esperada` do driver; browser declarado sem username apenas avisa | `app/factories/campaign/postsend.py:1113-1165` |
| Infra fail-closed do browser | `BrowseSessao(browser_id="")`; declarado → `_checar_browser_configurado()` (`browser_errado` antes da aba, sem fallback) + `_checar_tab_no_browser_configurado()`; `--browser` só entra no `tabs new` se houver id | `app/factories/campaign/crsubmit.py:129-132`, `:590-600`, `:641-666` |
| Modo `auto` da sessão | `criar_sessao_factory(browser="auto")`: com `cdp_url` → cdp; browse conectado → extension; senão → **profile legado** (não passa `browser_id` p/ esse ramo) | `app/factories/campaign/crsubmit.py:731-763` |
| Submit Content Rewards | `submeter()`: navega, confere só login (`_eh_login` via status/href), depois POSTs — **nenhuma checagem de qual conta** | `app/factories/campaign/crsubmit.py:783-812` |
| Submit Whop | `submeter_whop()`: navega, confere só login (`eh_login_whop`), depois DOM por link — **nenhuma checagem de qual conta**; `_sessao_padrao()` chama `criar_sessao_factory(browser="auto")` sem `browser_id` | `app/factories/campaign/whopsubmit.py:417-463`, `:466-470` |
| Dispatcher por destino | `contentrewards.submeter()` roteia Whop×CR e repassa `**kw` (`sessao_factory`/`perfil`…) ao transporte | `app/factories/campaign/contentrewards.py:580-602` |
| CLI do submit | `cmd_contentrewards()`: cria `sessao_factory` via `criar_sessao_factory(browser=…, perfil=…, cdp_url=…)` **sem `browser_id`** (login e submit); captura `codigo` da exceção em `dados` | `app/factories/campaign/postsend.py:1595-1626`, `:1695-1702`, `:1736-1777` |
| Outro chamador implícito | `scraper/cli.py` (submit do scraper) constrói `BrowseSessao()` sem args | `app/factories/scraper/cli.py:1171-1173` |
| Postiz IG/YT | `_lista_integracoes()` lê API `/integrations?group=` (fallback CLI); `_canais_detalhados()` já extrai `name`/`profile`/`username` por integração e exige exatamente 1 canal/plataforma (senão `SystemExit`) | `app/factories/campaign/postsend.py:538-547`, `:583-646` |
| Testes existentes | `app/tests/test_crsubmit.py`, `test_browserpost.py`, `test_post_send.py`, `test_contentrewards.py`, `test_whopsubmit.py`, `test_settings.py` (inclui teste do YAML real declarando double-coverage, `app/tests/test_settings.py:257` via graphify) | graphify query de testes (§1.3) |

### 1.2 Defeitos

| # | Defeito | Evidência |
|---|---|---|
| P0-1 | Submit Whop/CR não declara browser esperado: `browser_id=""` → `--browser` omitido → browser preferred/default do browse decide a conta | `app/factories/campaign/crsubmit.py:590-591`, `:658-659`; chamadores em `postsend.py:1597-1598`, `:1700-1702`; `whopsubmit.py:466-470` |
| P0-2 | Whop/CR não validam **qual** conta está logada (só existência de sessão): submit na conta errada passa | `crsubmit.py:798-799`; `whopsubmit.py:434-435` |
| P0-3 | Risco de "plumbar e cair no profile": com `browser_id` declarado e modo `auto`, se o browse não estiver conectado a factory resolve p/ `profile` legado silenciosamente | `app/factories/campaign/crsubmit.py:739-745` |
| P0-4 | E-mail do perfil `personal` é `unknown` e o do `double-coverage` é user-provided — e-mail **não** pode virar chave de roteamento (nenhuma página o expõe de forma confiável) | `settings/accounts.yaml:12-13`, `:41-42` |
| P1-1 | Postiz/IG/YT fora do mapa por perfil: `post-send` resolve integrações do grupo em runtime, mas não há trava de handle esperado | `postsend.py:538-547`, `:636-642` |
| P1-2 | `verified_at`/`source` existem por célula do inventário, mas sem semântica (quando reconferir); `browse_id` sem `aliases[]` p/ re-pair/rename do browser | `settings/accounts.yaml:15-63`; `crsubmit.py:631-639` (casa por id **ou** nome) |
| P1-3 | Segundo chamador com default implícito: `scraper/cli.py` abre `BrowseSessao()` sem browser | `app/factories/scraper/cli.py:1173` |

### 1.3 Consultas graphify rodadas (evidência)

| Consulta | O que revelou |
|---|---|
| `graphify query "como o submit Whop/Content Rewards escolhe o browser browse e o que acontece quando browser_id está vazio"` | Nós `BrowseSessao` (`crsubmit.py:582`), `whopsubmit.py`, `browserpost.py`, `publicar_por_browser()` — o submit e o autoposter compartilham a mesma sessão |
| `graphify query "como o autoposter TikTok seleciona browser e valida a conta logada fail-closed"` | `_tiktok_browser_da_campanha()` (`postsend.py:103`), `_checar_browser_configurado()` (`crsubmit.py:641`), `_erro_browser_errado()` (`crsubmit.py:129`) — a infra fail-closed já existe |
| `graphify query "onde settings campaigns.yaml tiktok_browsers e postiz_workspaces são lidos"` | `_postiz_workspaces_campanhas()` (`settings.py:243`), `_tiktok_browsers_campanhas()` (`:307`), `tiktok_browser_do_grupo()` (`:359`) |
| `graphify explain "BrowseSessao"` / `"tiktok_browser_do_grupo"` | Chamadores: `scraper/cli.py:1162` importa `BrowseSessao`; `BrowseBridgeSessao` herda dela (`browserpost.py:260`); teste `test_tiktok_browsers_parseia_e_normaliza` (`test_settings.py:234`) |
| `graphify query "test_crsubmit test_browserpost test_post_send test_contentrewards browser_errado conta_errada"` | Fakes existentes (`BrowseSessaoMock` `test_crsubmit.py:202`, `FakeSessao` `test_browserpost.py:26`, `DryRunPostsend` `test_whopsubmit.py:337`) e `_checar_conta` (`browserpost.py:441`) |
| `graphify path "_tiktok_browser_da_campanha" "publicar_tiktok"` | Caminho de 3 hops — confirma o plumb grupo→driver que o submit deve espelhar |
| `graphify explain "_lista_integracoes"` / `"cmd_contentrewards"` | `_lista_integracoes` (`postsend.py:538`) alimenta `_canais_detalhados` e `cmd_postiz_accounts`; `cmd_contentrewards` chama `criar_sessao_factory` (`:1597`) e `submeter` (`:1760`) |
| `graphify explain "_JS_CONTA"` | **Não encontrado** — constantes JS em string não viram nó; localizado por leitura dirigida em `browserpost.py:194` |

Não-óbvio principal: o gap é **só declaração+plumbing+identidade** — transporte, fail-closed de browser e padrão de trava de conta já existem e estão testados no caminho TikTok. O segundo achado é o downgrade silencioso do modo `auto` p/ `profile` (P0-3), que anularia o plumb se não for tratado.

## 2. Objetivos

| ID | Objetivo | Medida |
|---|---|---|
| O1 | Submit Whop e CR abrirem aba **só** no browser declarado p/ o destino, sem fallback p/ o padrão | Teste: browser declarado desconectado → `browser_errado`, zero POST/DOM |
| O2 | Submit abortar antes de qualquer envio se a conta logada ≠ esperada ou se a identidade não for exposta pela página | Teste: conta diferente / página sem identidade → erro nomeado, zero POST/preenchimento |
| O3 | Dry-run mostrar a rota resolvida (destino, browser, conta, fonte) ou o aviso de legado sem declaração | Teste/`dados` do `cmd_contentrewards` |
| O4 | Nenhuma regressão nos caminhos existentes (TikTok, Postiz, modos cdp/profile explícitos, seams de teste) | Suíte focalizada verde (§9) |

## 3. Não-objetivos (YAGNI explícito)

- Scrape de e-mail do perfil do Chrome (inacessível via browse) — e-mail continua hint/metadado no inventário, nunca chave (P0-4).
- `postiz_integrations` (grupo → integration_id → handle) na Fase 1 — só Fase 2, e só com fonte confiável do handle (§7.7).
- Virar `accounts.yaml` em fonte operacional na Fase 1 (§7.1).
- Tocar o chamador do scraper (`scraper/cli.py:1173`) nesta fatia — fica como pendência nomeada P1-3 p/ a Fase 2.
- Mudar `tiktok_browsers`/`postiz_workspaces` (comportamento atual preservado).
- Qualquer postagem/submissão real durante desenvolvimento e testes (só fakes/seams).

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Operador (Matheus) | Submeter clipes de qualquer campanha no Whop/CR do `personal` (`@maibergs`) com certeza de browser+conta | Depender de lembrar qual browser está como padrão no browse |
| Grupo `double-coverage` | Que submit Whop/CR **não** rode no browser dele (lá está `logged_out` nos dois) | Receber submit silencioso na conta/default errada |

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito | Fase |
|---|---|---|
| RF1 | Nova seção operacional `submit_browsers:` em `settings/campaigns.yaml`, por **destino** (`whop`, `contentrewards`), cada entrada `{browser, username}` obrigatórios e validados como os campos TikTok (`_browser_browse_valido`, username sem `@`/minúsculo) | 1 |
| RF2 | Resolver `submit_browser(destino)` em `app/core/settings.py` (espelho de `tiktok_browser_do_grupo`) + `_submit_browser_da_campanha(destino)` em `postsend.py` (espelho de `_tiktok_browser_da_campanha`, retornando também `fonte`) | 1 |
| RF3 | `cmd_contentrewards` resolve a cfg **antes** de criar a `sessao_factory` e passa `browser_id=cfg.browser` a `criar_sessao_factory` (login e submit) e `conta_esperada=cfg.username` ao transporte; `dados["submit_rota"]` + linha no dry-run (os dois ramos, Whop e CR) | 1 |
| RF4 | Com `browser_id` declarado e modo `auto` (sem `cdp_url` explícita), `criar_sessao_factory` resolve **extension** — nunca downgrade p/ `profile`; `browser_id` + `cdp_url` explícita juntos = erro nomeado (conflito), sem precedência silenciosa | 1 |
| RF5 | `whopsubmit._sessao_padrao()` e `garantir_login_whop()` aceitam/repassam `browser_id` (hoje o caminho direto descarta) | 1 |
| RF6 | Checagem de identidade pré-envio nos dois destinos, no padrão de `_checar_conta` do TikTok (retries p/ página carregando; normaliza `@`/case; vazio ao fim = falha): CR em `crsubmit.submeter` após o check de login e antes de `planejar`/`executar`; Whop em `submeter_whop` após navegar+login e antes de qualquer `_submeter_um` | 1 |
| RF7 | Extrator de identidade por destino só de superfícies específicas (§7.4); candidato único → compara; zero ou ambíguo → `identidade_nao_exposta:<destino>`; diferente → `conta_errada` | 1 |
| RF8 | Sem entrada em `submit_browsers` p/ o destino: comportamento legado (browser padrão, sem trava) **com aviso nomeado no dry-run** — transição da Fase 1; tornar obrigatório é gate da Fase 3 (§8) | 1 (aviso), 3 (gate) |
| RF9 | Códigos de erro novos/existentes fluem p/ `dados`/`erro_submissao_codigo` no `cmd_contentrewards` sem virar traceback | 1 |
| RF10 | Validador de paridade `campaigns.yaml` (operacional) × `accounts.yaml` (inventário): browser/username declarados batem com a célula do perfil correspondente | 2 |
| RF11 | Semântica de frescor do inventário no dry-run: célula `unknown`/`logged_out` p/ destino declarado → mensagem de login/reconferir; `verified_at` > 30 dias → aviso "reconfirmar" (a checagem viva RF6 continua mandando) | 2 |
| RF12 | `aliases[]` de `browse_id` (re-pair/rename): lista opcional validada no parser; `_browser_configurado` casa id principal, nome **ou** qualquer alias | 2 |
| RF13 | `postiz_integrations` (handle esperado IG/YT por grupo) **somente se** uma captura real do payload de integrações confirmar qual campo carrega o handle por plataforma; senão permanece fora (§7.7) | 2 (condicional) |
| RF14 | `scraper/cli.py` (submit do scraper) passa a usar a mesma rota declarada do destino CR, ou fica nomeado como exceção documentada com o porquê | 2 |

### 5.2 Não funcionais

- Fail-closed sem fallback silencioso p/ browser padrão **quando houver declaração** (regra dura do projeto); erros nomeados `browser_errado`, `conta_errada`, `login_necessario`, `identidade_nao_exposta:<destino>`.
- Nunca imprimir segredos/env; username/browser são dados de tela pública, ok exibir.
- Não editar `.clippia/` à mão; saídas só via `settings/*.yaml`; escrita atômica onde já existe.
- Camadas do projeto: `settings.py` (core) lê YAML; `postsend.py` (adapter CLI) resolve e plumba; `crsubmit`/`whopsubmit` (factories) executam a checagem. Sem import cruzado novo além dos já existentes (`whopsubmit` já importa de `crsubmit`, `whopsubmit.py:33-39`).
- Testes sem navegador real e sem rede (fakes/seams existentes).

## 6. Alternativas e escolha

### 6.1 Fonte da verdade (decisão central)

| Critério | A. `campaigns.yaml` operacional já; `accounts.yaml` vira operacional depois (escolhida) | B. Virar `accounts.yaml` operacional já | C. `campaigns.yaml` para sempre; inventário é só doc |
|---|---|---|---|
| Risco de quebra | Baixo: parser espelha o de `tiktok_browsers`, já testado | Alto: exige parser tipado novo, mapa grupo→perfil inexistente e migração dos dois mapas atuais de uma vez | Baixo no curto prazo |
| Duas fontes divergentes | Não: só uma operacional por vez; paridade vira validador (RF10) antes do flip | Não, se o flip for completo — mas flip completo agora é big-bang | Sim, para sempre: inventário apodrece sem ninguém conferir |
| Evidência por célula (`source`/`verified_at`) | Preservada no inventário e ganha semântica na Fase 2 | Preservada, mas ninguém validou o schema ainda | Congela |
| Custo | 1 seção nova + validador de paridade | Parser + migração + remoção de campos + testes de tudo | Zero agora, dívida permanente |

**Escolha: A.** O cabeçalho de `accounts.yaml:1-3` já declara o desenho ("NÃO é config operacional: `campaigns.yaml` continua a fonte que o autoposter lê") — a Fase 1 só estende esse contrato ao submit. O flip (Fase 3) só acontece depois que o validador de paridade (RF10) rodar um ciclo limpo, com leitura dupla `accounts > campaigns` por um ciclo e remoção dos campos duplicados ao final. Chave de roteamento em `campaigns.yaml` é por **destino**, não por grupo: hoje só o `personal` está logado em Whop/CR (`settings/accounts.yaml:20-30`) e a conta de recompensas é a do operador, igual para toda campanha — declarar por grupo duplicaria `@maibergs` em N grupos. Override por grupo, se um dia precisar, entra como campo opcional sem quebrar o schema (o resolver já recebe o destino).

### 6.2 Onde mora a checagem de identidade

| Critério | A. Helper em `crsubmit.py`, importado pelo `whopsubmit` (escolhida) | B. Duplicar `_checar_conta` em cada módulo | C. Módulo novo `conta.py` |
|---|---|---|---|
| Reuso do padrão TikTok | `whopsubmit` já importa `criar_sessao_factory`/`perfil_padrao` de `crsubmit`; `BrowseSessao` já é a base comum | Duplica retries/normalização | Mais um arquivo p/ 2 chamadores |
| Testabilidade | Fakes de sessão existentes dos dois módulos servem | Idem, em dobro | Idem |

**Escolha: A** — função pura de normalização/decisão + JS por destino morando junto de quem navega.

## 7. Solução escolhida

### 7.1 Schema operacional (Fase 1)

```yaml
# Rota do submit por DESTINO (fail-closed): a aba abre SÓ neste browser
# e a conta logada tem que ser a declarada; ausente/desconectado = browser_errado,
# conta diferente ou identidade não exposta = conta_errada/identidade_nao_exposta.
# username aceita "@maibergs" ou "maibergs" (normalizado sem @, minúsculo).
submit_browsers:
  whop:
    browser: personal
    username: "@maibergs"
  contentrewards:
    browser: personal
    username: "maibergs"
```

`accounts.yaml` continua inventário/evidência (header ganha uma linha apontando `submit_browsers` como contraparte operacional). Nenhum campo de e-mail aqui (P0-4/RF1).

### 7.2 Parser e resolver (`app/core/settings.py`)

- `CampaignsCfg.submit_browsers: dict[str, dict]` (junto de `tiktok_browsers`, `:91-94`) + leitura em `load()` (`:153-156`).
- `_submit_browsers_campanhas()`: espelho de `_tiktok_browsers_campanhas()` (`:307-338`) com duas diferenças intencionais: destino fora de `{whop, contentrewards}` = `SystemExit` nomeado; `username` **obrigatório** (mais estrito que o TikTok — submit de recompensa sem trava de conta recreia o P0-2). Reusa `_browser_browse_valido()` (`:292-297`) e `_username_tiktok_valido()` (`:300-304`, lógica genérica apesar do nome).
- `submit_browser(destino)`: espelho de `tiktok_browser_do_grupo()` (`:359-368`), chave normalizada minúscula.

### 7.3 Plumbing

1. `postsend._submit_browser_da_campanha(destino)` (espelho de `:103-126`): devolve `{browser, username, destino, fonte: "settings/campaigns.yaml:submit_browsers"}` ou `{}` sem declaração.
2. `cmd_contentrewards` (login `:1597-1598` e submit `:1700-1702`): resolve a cfg pelo destino já resolvido (`_cr_destino`, `:1456-1463`) antes de `criar_sessao_factory(..., browser_id=cfg.get("browser", ""))`; no submit, `submit_kw["conta_esperada"] = cfg["username"]` quando houver (`:1736-1760`). O dispatcher `contentrewards.submeter()` (`contentrewards.py:580-602`) já repassa `**kw` — só garantir que os dois transportes aceitam o kwarg.
3. `dados["submit_rota"] = {destino, browser, username, fonte}` + linha impressa no dry-run dos dois ramos (`:1712-1732`); sem declaração, a linha é o aviso nomeado de legado (RF8).
4. `whopsubmit._sessao_padrao(perfil, headless, cdp_url, browser_id="")` repassa a `criar_sessao_factory` (`whopsubmit.py:466-470`); `submeter_whop(..., browser_id="", conta_esperada="")` e `garantir_login_whop(..., browser_id="")` idem.
5. `crsubmit.criar_sessao_factory()`: `browser_id` não-vazio + `browser="auto"` sem `cdp_url` → força `extension` (mata o P0-3); `browser_id` + `cdp_url_norm` não-vazio → `CRSubmitError` nomeado de conflito. `cdp`/`profile` **explícitos** seguem como hoje (a trava de browser não se aplica; a de conta, RF6, sim).

### 7.4 Identidade esperada por destino

O JS de cada destino devolve a **lista de candidatos** coletada só de superfícies específicas; o Python decide (padrão da 3ª passada de `_JS_CONTA`, `browserpost.py:204-216`): exatamente 1 distinto → identidade lida; 0 ou >1 → não exposta/ambígua.

| Destino | Superfície conhecida [V] | Extrator proposto |
|---|---|---|
| Whop/Reach | Menu da conta exibiu "Matheus Almeida / @maibergs · Creator" (`settings/accounts.yaml:24`) | Links `href` casando `/@<handle>` (raiz de perfil whop/reachclipping) + nós com `aria-label`/`title`/texto batendo `@<handle> · Creator`; **não** clicar menu desconhecido na Fase 1 |
| Content Rewards | Header da home exibiu `maibergs` ao lado de "Account menu", sem e-mail (`settings/accounts.yaml:29`) | Texto/aria-labels de elementos do header/nav adjacentes ao "Account menu" + links-raiz `/@<handle>`; ignorar corpo da página (feed/briefs têm @ de terceiros) |

JS com marcador único por destino (ex.: `/*clippia-cr-submit:conta*/`, `/*clippia-whop-submit:conta*/`) p/ os fakes despacharem como já fazem. Retries: repetir a leitura até `tentativas` (molde `_checar_conta(tentativas=6, espera_s=0.5)`, `browserpost.py:447-472`) porque a página pode carregar sem a identidade na primeira leitura. Se a Fase 1 mostrar em teste manual assistido que a superfície Whop exige abrir o menu, isso vira ajuste do extrator com clique guardado num botão de conta identificável — nunca clique genérico.

### 7.5 Erros nomeados e fail-closed

| Código | Quando | Efeito |
|---|---|---|
| `browser_errado` (existe) | Browser declarado ausente/desconectado, ou aba aberta em outro browser | Antes da aba/envio; sem fallback (`crsubmit.py:641-666`) |
| `conta_errada` (novo no submit; existe no TikTok `browserpost.py:470-472`) | Identidade lida ≠ `username` declarado | Nada submetido (CR: zero POST; Whop: zero preenchimento/envio) |
| `identidade_nao_exposta:<destino>` (novo) | Zero ou >1 candidatos após retries | Nada submetido; mensagem manda conferir a superfície/login no browser declarado |
| `login_necessario` (existe) | Página de login / 401-403 (checagem atual, vem antes da identidade) | Comportamento atual preservado |
| `submit_sem_rota_declarada` | (Fase 3) `--submit` real sem entrada em `submit_browsers` | Bloqueia; dry-run segue mostrando o aviso |

Em `crsubmit`, `_erro_conta_errada(...)` espelha `_erro_browser_errado()` (`:129-132`); no Whop, `_erro_whop(msg, codigo)` (`whopsubmit.py:127-130`) — `WhopSubmitError` já herda de `CRSubmitError` (`:123-124`), então `codigo` flui igual p/ `cmd_contentrewards` (`postsend.py:1761-1777`).

### 7.6 E-mail do perfil (P0-3)

`email_hint`/`email_source` ficam só no inventário, como metadado de conferência humana. Nenhum campo de e-mail em `submit_browsers`; nenhum scrape de perfil do Chrome; e-mail nunca é chave de roteamento nem de comparação (o do `personal` é `unknown`).

### 7.7 Postiz/IG/YT (P1-1, condicional)

O runtime já resolve, por grupo, as integrações e seus `name`/`profile`/`username` (`postsend.py:595-597`, `:640-642`) e barra ambiguidade de canal (`:636-637`) — fonte confiável **do id**, mas não se sabe, sem uma captura, qual campo carrega o handle esperado em cada plataforma (IG `username`? YT `name`/`profile`?). Fase 2: capturar um payload real de `integrations:list` (dry-run, sem chave impressa); só então declarar `postiz_integrations: {grupo: {instagram: "@…", youtube: "…"}}` e asserts em `_canais_detalhados` com `conta_errada` em mismatch. Sem confirmação do campo → fica fora, explicitamente.

### 7.8 Frescor e aliases (P1-2)

- Frescor (Fase 2, RF11): `verified_at` é evidência, não sessão — a checagem viva (RF6) manda sempre. Regra simples: `logged_out`/`unknown` no destino declarado → dry-run manda reconferir/login; `verified_at` ausente/ilegível ou > 30 dias → aviso "inventário stale". Nada disso bloqueia sozinho sem a checagem viva falhar.
- Aliases (Fase 2, RF12): `browser_aliases: [antigo-id]` opcional nas entradas; `_browser_configurado` (`crsubmit.py:631-639`) passa a casar principal OU nome OU alias. Parser valida cada alias com `_browser_browse_valido`.

## 8. Rollout em fases

| Fase | Entrega | Critério de saída |
|---|---|---|
| 1 — Rota+identidade do submit | RF1–RF9 (schema, parser, resolver, plumbing login+submit, checagem de identidade Whop/CR, dry-run com rota, testes §9) | Testes verdes; dry-run de uma campanha real (sem `--submit`) mostra `submit_rota` com `personal`/`maibergs` |
| 2 — Paridade, frescor, aliases, Postiz condicional, scraper | RF10–RF14 | Validador de paridade limpo no YAML real; avisos de frescor no dry-run; decisão registrada sobre RF13/RF14 |
| 3 — Gate + flip da fonte | Declaração obrigatória no `--submit` real (`submit_sem_rota_declarada`); `accounts.yaml` operacional com leitura dupla por um ciclo e remoção da duplicação em `campaigns.yaml` | OK explícito do usuário (gate muda comportamento atual) |

## 9. Testes

Existentes a rodar (focalizados): `app/tests/test_settings.py`, `test_crsubmit.py`, `test_whopsubmit.py`, `test_contentrewards.py`, `test_browserpost.py`, `test_post_send.py` — CI roda `python -m pytest -q` (`.github/workflows/ci.yml:85`); nesta fatia, rodada focalizada basta, suíte completa fica p/ fechamento.

Novos casos (fakes/seams existentes, sem navegador):

| Arquivo | Caso |
|---|---|
| `test_settings.py` | `submit_browsers` válido normaliza `@`/case; destino desconhecido, campo desconhecido, `username` ausente e browser inválido → `SystemExit` nomeado; YAML real declara `whop`+`contentrewards` em `personal` (molde do teste de `:257`) |
| `test_crsubmit.py` | `auto` + `browser_id` com browse desconectado resolve `extension` (nunca `profile`); `browser_id`+`cdp_url` → erro nomeado; `submeter(conta_esperada=…)`: identidade igual → POSTs ocorrem; diferente → `conta_errada` e **zero** POST; zero/ambíguo após retries → `identidade_nao_exposta:contentrewards` e zero POST; sem `conta_esperada` → legado intacto |
| `test_whopsubmit.py` | `submeter_whop(conta_esperada=…)`: diferente → `conta_errada`, nenhum `_submeter_um`/fill; igual → fluxo segue; `_sessao_padrao` repassa `browser_id` (spy na factory) |
| `test_contentrewards.py` | Dispatcher repassa `conta_esperada`/`browser_id` ao transporte CR e ao Whop (spy de kwargs) |
| `test_post_send.py` | Dry-run com `submit_browsers` declarado expõe `dados["submit_rota"]` (molde `DryRunPostsend`, `test_whopsubmit.py:337`); sem declaração, dry-run mostra o aviso de legado e nada é enviado |

## 10. Riscos

| # | Risco | S | P | S×P | Mitigação | Status |
|---|---|---|---|---|---|---|
| R1 | Superfície de identidade do Whop só aparece com o menu aberto → falso `identidade_nao_exposta` | 4 | 3 | 12 | Extrator multi-superfície (§7.4) + retries; confirmar em sessão assistida antes de ligar em campanha real; erro nomeado distingue "não expôs" de "conta errada" | [H] |
| R2 | DOM do header do CR mudar e o extrator casar @ de terceiro | 5 | 2 | 10 | Coletar só do header/nav; ambíguo >1 → falha fechada, nunca chuta | [H] |
| R3 | Declaração obrigatória errada trava submit legítimo | 4 | 2 | 8 | Fase 1 sem gate (RF8); gate só na Fase 3 com OK do usuário | [V] desenho |
| R4 | Modo `auto` continuar caindo p/ `profile` com `browser_id` | 5 | 2 | 10 | RF4 + teste dedicado em `test_crsubmit.py` | [V] risco localizado `crsubmit.py:739-745` |
| R5 | Divergência `campaigns.yaml` × `accounts.yaml` ao longo do tempo | 3 | 4 | 12 | Validador de paridade na Fase 2 (RF10) antes de qualquer flip | [V] desenho |

## 11. Critérios de aceite (Fase 1)

1. `settings/campaigns.yaml` declara `submit_browsers.whop` e `.contentrewards` com `browser: personal`; parser rejeita destino/campo desconhecido e entrada sem `username` com `SystemExit` nomeado (testes novos verdes).
2. `clippia contentrewards-links … --submit --dry-run` (campanha Whop e uma CR) imprime `submit_rota` com destino/browser/conta/fonte e **não envia nada**.
3. Com browser `personal` desconectado, o submit real falha com `browser_errado` antes de qualquer POST/preenchimento (teste com fake; nada de browser real).
4. Conta logada diferente da declarada, ou página sem identidade exposta, aborta com `conta_errada` / `identidade_nao_exposta:<destino>` e zero envios (testes nos dois destinos).
5. `auto` + `browser_id` nunca resolve `profile`; `cdp_url` + `browser_id` é erro nomeado (testes).
6. Rodada focalizada dos seis arquivos de teste do §9 verde; caminhos TikTok/Postiz sem alteração de comportamento (testes existentes intactos).
7. `scraper/cli.py:1173` permanece **sem** alteração nesta fatia, registrado como pendência P1-3 no relatório final da implementação.

## 12. Decisões e perguntas em aberto

Decisões tomadas neste PRD (delegadas pela elicitação): fonte da verdade em fases (§6.1/A); chave por destino, não por grupo (§6.1); helper de identidade em `crsubmit` (§6.2); `username` obrigatório em `submit_browsers` (§7.2); dois códigos (`conta_errada` × `identidade_nao_exposta`) em vez de um só (§7.5).

Perguntas em aberto (só o que depende do usuário/observação):

1. A superfície de identidade do Whop é legível com o menu fechado? [H — confirmar em sessão assistida; não bloqueia implementar com fakes]
2. Limiar de stale do inventário: 30 dias (§7.8) é arbitrário — ajustar quando o validador da Fase 2 existir.
3. Fase 3 (gate `submit_sem_rota_declarada` + flip de fonte) exige OK explícito — não adiantar.
