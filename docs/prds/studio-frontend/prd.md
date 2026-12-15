# PRD — Studio Frontend (desktop inspirado no LaunchVFX Studio)

**Arquivo:** `docs/prds/studio-frontend/prd.md`
**Status:** aprovado — em implementação (F0/F2, 2026-12-14)
**Data:** 2026-12-14
**Documentos irmãos:** `plano-implementacao.md`, `gates.md`, `elicitacao-log.md`
**Relação com PRDs anteriores:** continua `docs/prds/scraper-campanhas/prd.md` (prateleira, tick, decisao.yaml) e consome o backend existente sem alterá-lo fora das fases explícitas deste plano. Não substitui nenhum PRD; não toca `website/` (site público Astro).
**Origem:** consolidação das Fases 1–2 (inventário LaunchVFX Studio + evidências do Clippia) em `elicitacao-log.md`.

Legenda: **[V]** verificado no repositório (arquivo:linha ou comando) · **[H]** hipótese a confirmar.

> **Divergência de evidência registrada (não reabre D3):** a Fase 2 relatou "F11 inteira não implementada (promote/purge/decide)". Verificação em 2026-12-14 mostra `app/scraper/writers/promote.py` e `purge.py` implementados e o comando `clippia scraper promote` registrado **[V]** (`clippia scraper --help`). O que **não** existe é o comando `decide` **[V]** (nenhum `decide` em `app/factories/scraper/cli.py`; `decisao.yaml` hoje só nasce via `garantir_decisao` **[V]** `app/scraper/shelf.py:159`). A decisão D3 continua valendo para a **UI v1** (Promote fora, desabilitado), mas o PRD não afirma que o backend F11 não existe.

---

## 1. Problema

O usuário revisa campanhas Content Rewards em arquivos (`data/campaigns/<id>/`, `index.yaml`, `runs/*.json`) sem nenhuma tela: para saber o que entrou na prateleira, quais são candidatas e qual foi o último tick, precisa abrir pastas e YAML/JSON na mão. Falta uma primeira tela local, honesta com o estado real do backend, que mostre a prateleira e deixe **coleta ao vivo** funcionar de verdade quando o Edge pareado do usuário estiver disponível.

### 1.1 Estado atual

| Peça | Onde mora | Evidência |
|---|---|---|
| Porta `BrowserProvider` (contrato, sem adaptador) | `app/scraper/ports.py:12` | **[V]** `ports.py` L12–52: `navigate`, `fetch_json`, `wait_for_text` etc.; docstring L1 "somente contratos, sem adaptadores" |
| Tick da prateleira (`run_tick`) | `app/scraper/tick.py:685` | **[V]** sem provider: manutenção local + `skipped_browser_unavailable` (L662–668); `skipped_locked` quando o lock está fresco (L648–653); dry-run zero escrita (docstring L18) |
| Coletor/descoberta Content Rewards | `app/scraper/sources/contentrewards.py`, `discover.py` | **[V]** existem; consomem `BrowserProvider`/`Fetcher` injetados |
| Writers da prateleira | `app/scraper/writers/` (`index.py`, `promote.py`, `purge.py`, `campanha_json.py`, `fontes.py`, `regras_md.py`, `windows_folder.py`) | **[V]** `index.yaml` derivado, `campanha.yaml` projeção, promote/purge implementados |
| Decisão por pasta | `decisao.yaml` (manual) | **[V]** nasce candidata em `shelf.py:159` (`garantir_decisao`, nunca sobrescreve); **não há comando `decide`** |
| CLI scraper | `app/factories/scraper/cli.py` | **[V]** `clippia scraper --help`: `project, download, credentials, metrics, promote, tick`; `cmd_tick` recebe `provider=None` por padrão (L716) → sem coleta live |
| Config RF20/busca | `settings/scraper.yaml` | **[V]** termo `podcast`, CPM mín 100¢, restante mín 50000¢, progresso máx 9000bps, `status_in: [active]` |
| Raiz da prateleira | `settings/paths.yaml:16` `prateleira: "data/campaigns"` | **[V]** `data/campaigns/` **não existe no disco** (Test-Path = False) — estreia vazia por construção |
| Referência visual | LaunchVFX Studio (inventário Fase 1) | Screenshots em `C:\Users\mathe\AppData\Local\Temp\opencode\launchvfx\01..18` (17/18 = redirects autenticados, não landing/login) |

### 1.2 Defeitos

| # | Defeito | Evidência |
|---|---|---|
| P1 | Sem tela: prateleira só legível como YAML/JSON em pastas | **[V]** não existe app desktop/Tauri/Electron no repo (glob vazio); `data/campaigns/` nem criada |
| P2 | Tick sem provider finge pouco, mas sem UI o estado `skipped_browser_unavailable` é invisível p/ o usuário | **[V]** `tick.py:662` + `cli.py:716–724` |
| P3 | `decisao.yaml` só editável à mão; Approve/Reject numa tela seriam fictícios sem o comando `decide` (D2) | **[V]** grep `decide` em `cli.py` = 0; `shelf.py:159` só cria inicial |
| P4 | Vocabulário "profile" colide: recipes do Clippia ≈ "Profiles" do Studio ≠ `profiles/` (identidade/browser pareado) | Fase 2 (E10) |

## 2. Objetivos

| ID | Objetivo | Medida (detalhe em `gates.md`) |
|---|---|---|
| O1 | 1ª tela utilizável no dia 1 mesmo com prateleira vazia e sem sessão (estados honestos, nunca tela pelada) | Gate G3: skeleton/vazio/erro nomeado verificados |
| O2 | Coleta de campanhas de verdade na v1 via adaptador live do Edge pareado atrás da porta `BrowserProvider` (D1) | Gate G1: tick real cria/atualiza pasta sob `data/campaigns/` com sessão pareada |
| O3 | Approve/Reject reais via `clippia scraper decide` idempotente (D2) | Gate G4: sha1 de `decisao.yaml` antes/depois testados |
| O4 | Shell visual fiel ao Studio (sidebar 264px, tokens dark, Inter Tight/Inter) sem importar features inexistentes lá (campanhas/rewards são invenção nossa, não cópia) | G3 checklist visual aprovado pelo usuário |
| O5 | Zero escrita fora do lugar: UI nunca chama `clip-review`/`gatilhos-approve`, nunca pede senha, nunca muda diretório por flag | Gates GG + G5 (auditoria de comandos spawnados) |

## 3. Não-objetivos (YAGNI explícito)

- **Fora da v1:** Promote/Purge na UI (D3 — backend existe **[V]**, mas a tela só mostra o botão desabilitado); tick agendado/Agendador do Windows (D5 — futuro); editor de timeline embutido (edição fina continua LosslessCut/DaVinci); posting direto e calendário visual (posting segue `post-send` → Postiz); tela de Effects editável (só entrada futura na sidebar); créditos/planos/Team/Thumbnails/"Download app" do Studio; login próprio da UI; expandir o `website/` Astro público.
- **Nunca:** campo de senha/login na UI; a UI **detecta e sinaliza** a sessão do Edge pareado — quem loga é o usuário, no Edge dele (E5, decisão D13 do PRD do scraper).
- **Nunca:** Approve de **clipe** nesta tela. Approve/Reject aqui são de **campanha** (prateleira). Qualquer caminho que dispare `clip-review` a partir da UI está proibido (E9) — deixar impossível de confundir nos rótulos: "Approve campaign".
- Alternativas que alguém vai sugerir de novo e estão recusadas: servidor/API local novo (a ponte é spawn do CLI + leitura de arquivos, §6); reescrever o scraper em JS; tela de campanhas dentro do `website/`.

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Usuário único (dono da máquina, Windows, Edge pareado/logado) | Ver candidatas, números honestos, coletar sob demanda, decidir aprovar/rejeitar | — (é o único usuário; sem multiusuário na v1) |
| Clippia (backend) | Ser invocado como `clippia scraper ...` via spawn; nunca receber senha nem diretório por flag | Escrever em `bruto/`/`.llc`; ser contornado por escrita direta da UI nos arquivos de domínio |

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito |
|---|---|
| RF1 | Shell adaptada do Studio: sidebar fixa 264px recolhível + main; tokens dark (`--bg #141413`, `--card #191918`, `--raised #1f1f1e`, `--text #ededeb`, `--dim #9a9a97`, acento `--red #ff4122`); Inter Tight nos headings, Inter no corpo; toggle de tema local (persistido só na UI). CTA primário "Discover campaigns". |
| RF2 | Sidebar: WORKSPACE com Campaigns (ativa, badge com nº de candidatas), Clips, Effects (futuro, inerte), Settings; seção CAMPAIGNS (promovidas reais sob `Cortes/` + "Open shelf folder"); seção TICK HISTORY (últimos `runs/*.json`); rodapé com card de status da prateleira/sessão (substitui o card Credits) e perfil local mascarado (sem credencial). |
| RF3 | Ao abrir, a 1ª tela lê `index.yaml` (derivado) + último `runs/*.json` e monta a lista **sem spawnar nada**; funciona offline e sem sessão. |
| RF4 | Cada linha: capa, título, agência, CPM máx, restante + progresso, participantes, status, idade/`stale`, selo de decisão. Card agrupado exibe selo **"números do grupo — ver detalhe"** (E6) e nunca apresenta número de grupo como número da campanha. |
| RF5 | Busca por termo com default de `settings/scraper.yaml` (`discover.searches`) + chips RF20 **somente-leitura** (piso CPM, restante mín, progresso máx, status) com link que abre o arquivo de settings. Nenhuma flag/chip enviado à UI muda diretório (GG4). |
| RF6 | Pill de sessão com estados nomeados: Edge pareado · sem sessão · vault travado · tick em execução. **Nunca** campo de senha/login (E5). Estado "sem sessão"/"vault travado" mostra a próxima ação humana (abrir o Edge pareado / destravar o Bitwarden) e degrada p/ manutenção local. |
| RF7 | **Refresh now** (D5, único gatilho de tick na v1): roda `clippia scraper tick --dry-run`, mostra resumo (contadores) e pede confirmação; confirmado → tick real assíncrono com progresso lido de `runs/*.json` (+ `.jsonl` quando houver); botão desabilitado durante o run; `skipped_locked` vira estado nomeado com próxima ação, nunca spinner infinito. |
| RF8 | Estados obrigatórios da lista: skeleton carregando; **vazio de estreia** ("Nenhuma campanha na prateleira ainda" + botão "Run discovery dry-run" = RF7 em dry-run); erro nomeado do backend (`skipped_browser_unavailable`, `discover_indisponivel`, `vault_locked`) sempre com a próxima ação humana ao lado. |
| RF9 | **Approve campaign / Reject** por linha via `clippia scraper decide` (D2): escreve `decisao.yaml` **idempotente** (mesma decisão repetida = mesmo arquivo/`decided_at` preservado; decisão diferente atualiza `status`/`decided_at`, preserva o resto). Selo de decisão na lista reflete o arquivo. |
| RF10 | **Brief** (drawer lateral): mostra `brief.txt`/brief externo quando legível; materiais pré-join aparecem como **"bloqueado até entrar"** (nunca link quebrado fingindo acesso). Brief ilegível/ausente = estado nomeado, não drawer vazio mudo (E11). |
| RF11 | **Open folder** por linha (pasta da campanha na prateleira) e "Open shelf folder" na sidebar. Só abre o Explorer; não move/apaga nada. |
| RF12 | **Promote visível e DESABILITADO**, tooltip **"F11 pendente"** (D3), em toda linha aprovada. Clicar não spawnar nada. (O backend promote existe **[V]**; ligá-lo é fase futura fora da v1.) |
| RF13 | TICK HISTORY: últimos runs de `runs/*.json` com `status`, contadores-chave (`discovered`, `created`, `refreshed`, falhas) e `warnings[]`; clique mostra o run completo. |
| RF14 | `warnings[]` e `stale` do backend são exibidos verbatim (traduzidos só no rótulo), nunca engolidos: payload frágil pt-BR/SPA vira warning visível por campanha/run (E7). |
| RF15 | Saudação por horário no H1 da main (padrão Studio) + subtítulo curto sobre revisar campanhas Content Rewards. Texto de tela em inglês (regra do repo); comentários/estados internos podem ser pt-BR no log. |
| RF16 | População real pós-D1: com Edge pareado, Refresh now (RF7) coleta de verdade — descobre, filtra RF20, cria/atualiza pastas sob `data/campaigns/<id>/` e regenera `index.yaml`; sem sessão, o mesmo botão degrada honestamente p/ `skipped_browser_unavailable` (E1). |
| RF17 | Nenhum caminho da UI invoca `clip-review`, `gatilhos-approve`, `clip`, `render` ou `post-send` na v1; auditoria dos comandos spawnados é item de gate (E9). |
| RF18 | Rodapé/perfil: identidade local **mascarada** (ex.: iniciais/e-mail oculto); nenhuma credencial, cookie ou TOTP jamais chega à UI (RF13 do scraper: credencial só em memória no backend). |

### 5.2 Não funcionais

| ID | Requisito |
|---|---|
| RNF1 | Ponte UI→backend única: spawn de `clippia <comando>` (nunca `py -3.12 ... app/run.py`) + leitura de arquivos produzidos (`index.yaml`, `runs/*.json`, pastas da prateleira). Sem servidor/API local novo. |
| RNF2 | Caminhos só de `settings/*.yaml` (`paths.yaml: prateleira`, `scraper.yaml`); nenhuma flag de CLI da UI muda diretório — ambiguidade é erro (regra dura do repo). |
| RNF3 | `bruto/`, `raw/` legado e `.llc` somente leitura; a UI não escreve arquivo de domínio diretamente — escrita só via comandos do backend (`decide`, `tick`), com escrita atômica já garantida pelo backend. |
| RNF4 | Usuário único, Windows, uma máquina: instalador/atualização locais; sem telemetria; sem conta/senha do app. |
| RNF5 | Sessão do Edge é pré-condição externa (D13 do scraper): a UI detecta/sinaliza e faz handoff; timeouts do adaptador viram estados nomeados, nunca retry cego em loop nem trava da UI. |
| RNF6 | Desempenho modesto: lista vem de um YAML só; nenhum spawn em loop; polling de progresso de `runs/*.json` com intervalo ≥1s e parada ao fim do run. |

### 5.3 Critérios de aceite (1 por RF)

| RF | Aceite testável |
|---|---|
| RF1/RF2 | Abrir o app: sidebar 264px recolhe p/ ícones e volta; tokens conferem (amostrar computed style); Campaigns ativa; badge = nº de candidatas no `index.yaml`; toggle de tema persiste entre reinícios. |
| RF3 | Com `index.yaml` fixture e nenhum provider: lista monta só da leitura de arquivo (log de spawn vazio); matar a rede não muda nada. |
| RF4 | Fixture com card agrupado: selo "números do grupo — ver detalhe" visível e nenhum campo numérico sem o selo; `stale` bate com `stale_after_hours` de `settings/scraper.yaml`. |
| RF5 | Chips mostram p. ex. CPM mín `100¢` lidos de `settings/scraper.yaml` (não hardcoded: mudar o YAML muda o chip); termo default = `podcast`. |
| RF6 | Sem Edge pareado: pill = "sem sessão" + ação "abrir Edge pareado"; nenhuma tela/iframe pede senha (grep `type="password"` = 0). |
| RF7 | Refresh now: dry-run **zero escrita** (hash da prateleira antes/depois idêntico **[config F10]**); só confirma com resumo na tela; durante o run o botão fica desabilitado; fim do run reflete contadores do `runs/*.json`. |
| RF8 | Prateleira inexistente/vazia: empty state com os dois textos/botões literais; forçar `skipped_locked` (lock fresco fixture) mostra o estado nomeado, não hang. |
| RF9 | `decide aprovar X` 2× seguidas → `decisao.yaml` byte-idêntico; `decide rejeitar X` depois → `status` muda, `destino` preservado; suíte do scraper verde. |
| RF10 | Campanha fixture sem materiais pré-join: drawer mostra "bloqueado até entrar"; sem `brief.txt`: estado nomeado, não branco. |
| RF11/RF12 | Open folder abre a pasta certa no Explorer; Promote desabilitado, tooltip "F11 pendente", e clicar não gera spawn (log vazio). |
| RF13/RF14 | Últimos 5 runs listados com status/contadores; warning de fixture aparece verbatim na linha/run. |
| RF15 | H1 muda por horário (manhã/tarde/noite) — teste de relógio injetado ou unitário do componente de saudação. |
| RF16 | Com Edge pareado e sessão válida: 1 Refresh real cria/atualiza ≥1 pasta sob `data/campaigns/` e regenera `index.yaml`; sem sessão: mesmo fluxo termina em `skipped_browser_unavailable` com manutenção local aplicada (G1). |
| RF17 | Auditoria: log de comandos spawnados na sessão de teste não contém `clip-review|gatilhos-approve|clip |render|post-send`. |
| RF18 | Nenhum arquivo de log/snapshot da sessão de teste contém credencial/cookie/TOTP (grep dos padrões conhecidos = 0). |

## 6. Alternativas e escolha

### 6.1 Shell desktop: Tauri 2/Rust fixado (D4) — Electron avaliado e rejeitado

Critérios (pesos pensados p/ usuário único no Windows, spawn/streaming do CLI Python, sessão Edge pareada, empacotamento local):

| Critério | Tauri 2 | Electron |
|---|---|---|
| Spawn de `clippia` + streaming de saída | Via sidecar/`Command` do Rust; stdout por evento. Funciona, mas exige cola Rust (allowlist de comandos/args) | `child_process` nativo em JS; trivial e familiar |
| Leitura de `runs/*.json`/`.jsonl` p/ progresso | Plugin fs com escopo allowlistado; ou comandos Rust dedicados | `fs` direto, sem fricção |
| Detecção de Edge pareado/sessão | Mesma limitação dos dois: detectar processo/perfil é SO, não do framework; a UI só sinaliza (handoff) | idem |
| Tamanho/instalador | ~3–15MB; usa WebView2 (presente no Windows 11 e pressuposto do Edge pareado) | ~150MB+ (Chromium embutido) |
| Atualização local | Updater plugin (assinatura recomendada) | `electron-updater`, maduro |
| Superfície de segurança | Menor por padrão (sem Node no renderer) | Exige disciplina (`contextIsolation`, sem `nodeIntegration`) |
| Custo p/ este repo (Python, sem Rust hoje) | Alto na F0: curva Rust mínima só p/ spawn/fs/dialogs | Baixo: stack JS de ponta a ponta |
| Frontend reutilizável se trocar | React/Vite idêntico nos dois | idem |

**Escolha: Tauri 2 (Rust), fixada pelo usuário em 2026-12-14 — sem fallback Electron.** Justificativa curta: app de usuário único e local, WebView2 já é pré-condição do cenário (Edge pareado), binário pequeno e superfície menor; o frontend é React/Vite (shadcn-compatível). O Electron segue apenas como alternativa **avaliada e rejeitada** na tabela acima (não é plano B): se a cola Rust do spike F0 for trabalhosa (spawn+streaming de `runs/*.json` ou empacotamento do `clippia` como sidecar), a resposta é **reduzir o escopo da ponte** (allowlist mínima de comandos/leitura) dentro do Tauri — nunca trocar de casca.

> **Nota do spike F0 (2026-12-14, gate G0 parcial — pendência manual):** scaffold Tauri 2/Rust + React/Vite criado em `desktop/` (Q1 fechada) com a ponte reduzida à allowlist mínima — 1 spawn fixo (`clippia scraper tick --dry-run`, args no Rust, com `elapsed_ms`) + leitura allowlistada de `index.yaml`/`runs/*.json` (prateleira real se existir, senão fixtures em `desktop/fixtures/`). Toolchain instalada e verificada: Rust 1.100.1 (rustup oficial, escopo usuário) + MSVC Build Tools 2022 (14.44.35207) + WebView2; `cargo build` compilou `desktop/src-tauri/target/debug/clippia-studio.exe` (12,7 MB) e o binário abriu sem crash. **Parcial:** G0.1/G0.2/G0.3 aguardam o clique manual do usuário no protótipo (botão "Run tick dry-run" → linha `exit=/elapsed_ms=` + contadores; caixas de fixture renderizadas) — protocolo em `progresso.md`. Revisor do G0: APROVADO COM PENDÊNCIA MANUAL. Dificuldade registrada como redução de escopo da ponte, **sem trocar a casca** (D4).

**Framework da interface — Astro/Nuxt avaliados e rejeitados (2026-12-14, confirmado pelo usuário):** o Astro é framework de site de conteúdo (zero-JS por padrão, islands, MDX) — este app é 100% interativo (lista densa, polling de `runs/*.json`, drawer, atalhos de teclado), então o benefício do Astro desaparece e o restante vira fricção; ele permanece a escolha certa apenas para o `website/` público. O Nuxt é meta-framework Vue com SSR e servidor Nitro — SSR não tem uso em app local de usuário único sem SEO, e em modo SPA (`ssr:false`) sobra peso/convenção sem benefício; seu único ganho real aqui (rotas Nitro como API local fazendo spawn do `clippia` em Node) exigiria abandonar o desktop, trocando a arquitetura inteira da D4, não só o framework. Mantido **React/Vite como SPA dentro do Tauri 2 (Rust, fixado acima)**: casa com estado cliente/streams/polling, tem o maior ecossistema de tabelas/UI e é o template padrão do Tauri.

### 6.2 Ponte UI→backend

| Alternativa | Resultado |
|---|---|
| **Spawn de `clippia` + leitura de arquivos (`index.yaml`, `runs/*.json`)** — escolhida | Casa com o backend existente (tick já escreve run/índice; CLI já imprime contadores); zero servidor novo; escrita continua responsabilidade do backend com suas garantias atômicas |
| Servidor HTTP local novo (FastAPI/Node) servindo o scraper | Criaria uma segunda superfície de escrita e um contrato novo p/ manter; recusada p/ v1 (YAGNI) |
| UI escreve YAML/JSON direto (sem CLI) | Furaria RF20/lock/dry-run do tick e a regra RNF3; recusada |

## 7. Solução escolhida

### 7.1 Primeira tela (Campaigns) — layout

```
┌──────────────────────┬──────────────────────────────────────────────┐
│ [Discover campaigns] │ Bom dia        [🔍 termo: podcast    ] [pill]│
│ WORKSPACE            │ Revise as campanhas Content Rewards…         │
│  ▸ Campaigns  (3)    │ chips RF20: CPM ≥100¢ · restante ≥$500 · … ⚙ │
│  ▸ Clips             │ ┌ lista (de index.yaml) ───────────────────┐ │
│  ▸ Effects  (futuro) │ │ [capa] Título · agência      [candidata] │ │
│  ▸ Settings          │ │  CPM máx · restante+progresso · 👥 N    │ │
│ CAMPAIGNS            │ │  stale há 2h · selo grupo?              │ │
│  · promovida-a       │ │  [Approve campaign][Reject][Brief]…     │ │
│  · Open shelf folder │ │  [Open folder] [Promote 🔒]             │ │
│ TICK HISTORY         │ └──────────────────────────────────────────┘ │
│  · 14:02 ok  +3      │ drawer Brief (sobreposto, direita)           │
│  · 13:15 skipped_…   │                                              │
│ ┌ status prateleira┐ │                                              │
│ │ sessão/edge pill │ │                                              │
│ └──────────────────┘ │                                              │
│ ◯ perfil (mascarado) │                                              │
└──────────────────────┴──────────────────────────────────────────────┘
```

- **H1** saudação por horário + subtítulo; à direita, busca (termo default de `settings/scraper.yaml`, editável **só nesta sessão de UI** — divergir do YAML não persiste nem muda o tick; o tick real usa os termos do YAML) e pill de sessão (RF6).
- **Chips RF20** somente-leitura derivados de `settings/scraper.yaml` (RF5); ícone de engrenagem abre o arquivo.
- **Linha** com os campos de RF4 e as ações de RF9–RF12. `Approve campaign` (nunca só "Approve") p/ não confundir com clipe (E9).
- **Drawer Brief**: `brief.txt` quando houver; materiais pré-join = "bloqueado até entrar" (RF10).
- **Rodapé da sidebar**: card de status (prateleira: nº pastas/candidatas · sessão: pill resumida · último tick) substituindo Credits; perfil local mascarado (RF18).

### 7.2 Fluxos

1. **Abrir:** ler `index.yaml` + último `runs/*.json` (RF3) → lista ou empty state de estreia (RF8).
2. **Refresh now:** `clippia scraper tick --dry-run` → resumo de contadores → confirmação → `clippia scraper tick` → progresso por polling de `runs/*.json` (RNF6) → lista e TICK HISTORY atualizam. Sem sessão: fim honesto `skipped_browser_unavailable` com manutenção local (RF16/E1).
3. **Decidir:** Approve/Reject → `clippia scraper decide <id> aprovar|rejeitar` (D2) → selo reflete `decisao.yaml`; repetir a mesma decisão é no-op byte-idêntico.
4. **Brief / Open folder:** leitura local / Explorer (RF10/RF11).
5. **Promote:** desabilitado, tooltip "F11 pendente" (RF12/D3). Depois desta tela, o caminho continua o existente fora dela: `scraper project` → download → `clippia workflow status` (fora do escopo desta tela, §3).

### 7.3 Peças novas (contratos)

- **Adaptador live `BrowserProvider`** atrás da porta existente **[V]** `app/scraper/ports.py:12`: dirige o Edge **pareado do usuário** (sessão já logada; nunca importa cookie nem pede senha), implementa `navigate/fetch_json/wait_for_text/...`; falha de sessão = exceção nomeada que o tick já traduz p/ `skipped_browser_unavailable`/`coleta_falhou:...`. Injetado em `cmd_tick` (hoje `provider=None`, **[V]** `cli.py:716`).
- **`clippia scraper decide <external_id> aprovar|rejeitar [--destino tipo/influenciador/campanha]`** (D2): escreve `decisao.yaml` da pasta na prateleira (cria via `garantir_decisao` se ausente), idempotente por conteúdo (mesma decisão = arquivo inalterado), atômico via writer existente; **nunca** sobrescreve campos manuais fora de `status/decided_at` (+ `destino` quando passado).
- **Casca desktop** (Tauri 2, §6.1): frontend React/Vite; comandos allowlistados só de spawn `clippia scraper tick|decide` (+ `--dry-run`), leitura dos arquivos da prateleira, abertura de pasta/Explorer e de `settings/scraper.yaml`. Layout de pastas do app desktop: **fechado na F0 (2026-12-14) = pasta top-level `desktop/`** (irmã de `website/`; ver Q1 em §11).
- **Detecção de sessão** (RF6): sinalizar pareado/sem sessão/vault travado a partir de sinais locais nomeados (processo/perfil Edge pareado acessível, `runs/*.json` recentes, estado do `CredentialProvider`); sem login embutido. O mecanismo exato é da F5/F1 — **TBD-Q2**.

### 7.4 Telas futuras (só roadmap, sem desenho nesta v1)

Clips (lista de clipes recebidos, sem review embutido), Effects (consulta à biblioteca `effect/1` existente, sem edição), Settings (Account/Usage/Defaults/Appearance/Shortcuts do Studio **traduzidos** p/ o Clippia — nada de planos/créditos), Schedule/tick agendado (D5, fase futura). Nenhuma entra no plano de implementação além de entrada inerte na sidebar.

## 8. Métricas de sucesso

| Métrica | Alvo | Fase |
|---|---|---|
| Estreia honesta: app abre com prateleira vazia mostrando empty state útil (não erro nem tela branca) | 100% dos casos de teste G3 | F3 |
| Refresh now com Edge pareado produz pasta(s) real(is) sob `data/campaigns/` + `index.yaml` regenerado | ≥1 campanha da busca default (`podcast`) aprovada pelo RF20 ou contador de motivo nomeado por card | F1/F3 |
| Dry-run do Refresh now escreve 0 arquivos | hash da árvore da prateleira idêntico antes/depois | F3 |
| `decide` idempotente | 2 execuções iguais = sha1 idêntico; suíte scraper verde | F2 |
| Zero vazamento: senha/credencial/TOTP nos logs da UI | grep = 0 ocorrências | F5 |

## 9. Riscos (S e P de 1 a 5)

| # | Risco | S | P | S×P | Mitigação | Status (V/H) |
|---|---|---|---|---|---|---|
| E1 | Botão "coletar" que não coleta (sem adaptador live a UI fingiria descoberta) | 4 | 5 | 20 | D1 vira fase explícita F1 com gates próprios; antes dela, estados `skipped_browser_unavailable` honestos (RF8/RF16) | [V] `tick.py:662` |
| E2 | Aprovar sem backend (botão fictício) | 4 | 4 | 16 | D2: `decide` real na F2 antes de ligar os botões (F4); Promote fica D3 desabilitado | [V] sem comando `decide` hoje |
| E3 | Primeira tela vazia por construção (`data/campaigns/` não existe) | 3 | 5 | 15 | Empty state de estreia é requisito (RF8), não bug; dry-run vira a ação primária do vazio | [V] Test-Path=False |
| E4 | Ponte UI→backend inexistente (sem servidor/API no repo) | 4 | 4 | 16 | §6.2: spawn do CLI + leitura de arquivos; spike F0 valida antes de construir a tela | [V] |
| E5 | Sessão é do Edge do usuário; UI tentada a pedir login/senha | 5 | 3 | 15 | RF6/RNF5: pill detecta/sinaliza + handoff; grep `type=password`=0 é gate | [H] mecanismo (TBD-Q2) |
| E6 | Números de card agrupado enganosos | 4 | 4 | 16 | RF4: selo "números do grupo — ver detalhe"; detalhe obrigatório já é regra do tick (RF20) | [V] `tick.py` contador `group_match_divergente` |
| E7 | Payload frágil pt-BR/SPA quebra silenciosamente | 3 | 4 | 12 | RF14: `warnings[]`/`stale` visíveis verbatim por campanha/run | [V] `warnings` em `tick.py` |
| E8 | Schedule/tick horário vira requisito escondido | 2 | 3 | 6 | D5: só manual na v1; agendador é fase futura declarada (§7.4) | decisão |
| E9 | UI dispara review de clipe por engano (`clip-review` é só do usuário) | 5 | 2 | 10 | RF17 + rótulo "Approve campaign"; auditoria de spawns no gate G5 | [V] regra do repo |
| E10 | Colisão de vocabulário "profile" (recipes × profiles/ × plano Creator) | 2 | 4 | 8 | Não usar "profile" na UI v1; recipes, se aparecerem, chamam-se pelo nome próprio | [H] |
| E11 | Detalhe da campanha depende de brief externo legível | 3 | 3 | 9 | RF10: brief ilegível = estado nomeado no drawer, nunca drawer mudo | [H] |

## 10. Decisões e alternativas descartadas

| # | Decisão | Descartado | Por quê |
|---|---|---|---|
| D1 | **Adaptador browse live (Edge pareado) entra na v1** como fase explícita com gates próprios; antes de pronto a tela é honesta (`skipped_browser_unavailable` etc.) | Recomendação 80/20 da Fase 2 (read-only/dry-run primeiro) | Decisão do usuário (2026-12-14); inverte a recomendação — registrada aqui sem reabrir. Mitigação do risco E1: F1 tem gate próprio e a UI degrada nomeada |
| D2 | Comando `decide` mínimo no scraper, escreve `decisao.yaml` idempotente | Editar `decisao.yaml` à mão p/ sempre; UI escrevendo YAML direto | Approve/Reject precisam ser reais (E2); escrita continua no backend (RNF3) |
| D3 | Promote **visível desabilitado**, tooltip "F11 pendente"; promote/purge fora da UI v1 | Ocultar o botão; ligar o promote existente na v1 | Decisão do usuário. Nota de evidência §1: o backend promote/purge já existe **[V]** — a exclusão é de escopo de UI, não de existência; o tooltip literal é o exigido por D3 |
| D4 | **Desktop Tauri 2 (Rust) + React/Vite — fixado em 2026-12-14, sem fallback Electron**; não expandir `website/` Astro | Electron como primeira escolha; web no site público; PWA; Astro p/ o app; Nuxt como app web local (abandonaria o desktop) | Critérios §6.1: WebView2 pressuposto do Edge pareado, tamanho, superfície; dificuldade da cola Rust no spike F0 vira redução de escopo da ponte, não troca de casca; Astro/Nuxt avaliados e rejeitados p/ o app em 2026-12-14 (confirmado pelo usuário) |
| D5 | Tick só manual ("Refresh now") na v1 | Agendador do Windows/horário já na v1 | Decisão do usuário; agendador = fase futura (§7.4). O tick do backend já suporta manual via CLI |
| D6 | Ponte = spawn `clippia` + leitura de arquivos, sem servidor local novo | API HTTP local (§6.2) | Casa com run/índice que o tick já persiste; zero contrato novo |

## 11. Perguntas em aberto (de verdade)

Só o que é **não-bloqueante** p/ aprovar este PRD (bloqueante vira gate/fase, não pergunta):

| # | Pergunta | Dono | Quando responde |
|---|---|---|---|
| Q1 | Layout final do app desktop no repo (pasta-fonte Tauri, nome do binário, onde o ícone entra) | Executor na F0, OK do usuário | **Fechada na F0 (2026-12-14): pasta top-level `desktop/`** (irmã de `website/`, fora de `app/` Python); binário `clippia-studio` (`desktop/src-tauri/Cargo.toml`); ícones placeholder em `desktop/src-tauri/icons/` |
| Q2 | Mecanismo exato de detecção "Edge pareado/sem sessão/vault travado" (processo? perfil? arquivo de estado do pareamento?) | Executor na F1/F5 | Spike da F1 decide; pill já nasce com os 4 estados nomeados |
| Q3 | Termo de busca editável na UI persiste onde? (decisão atual: **não persiste** — só sessão de UI, RF/§7.1; tick real usa `settings/scraper.yaml`) | Usuário, se quiser persistir depois | Futura; v1 não persiste |
| Q4 | ~~Atualizar `docs/prds/prds.resumo.md` com este PRD~~ **Feito em 2026-12-14** (linha na tabela + mapa de seção; verificado no HEAD) | — | Encerrada |
| Q5 | Texto literal de H1–H3 das Fases 1–2 (citados no log como hipóteses) — recuperar da fonte ou aposentar os códigos | Consolidador das Fases 1–2 | Não bloqueia; ver `elicitacao-log.md` |
